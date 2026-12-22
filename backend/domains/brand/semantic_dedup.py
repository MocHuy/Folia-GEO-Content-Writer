"""B04: stable embedding/cosine filtering with bounded candidate replenishment.

No SDK, provider construction, secrets, storage or fixture fallback. The caller
injects an authorized embedding client and (only if needed) a B03 JSON client.
"""
import copy
import math
import re

from ...contracts.brand_visibility import ContractError, validate_contract
from .prompt_diversity import product_phrases, same_task_other_product
from .prompt_generation import (MAX_PROMPTS, PromptGenerationError, check_prompt_set,
                                normalized, prepare_inputs)
from .prompt_refill import plan_refill, generate_refill_candidates
from .prompt_review import review_candidates, CRITERIA
from .prompt_pair_review import shortlist_pairs, review_pairs, MAX_CALLS_PER_ROUND, PAIR_THRESHOLD

THRESHOLD = 0.9  # Acceptance invariant: every retained pair must be strictly below it.
# Two review tiers below THRESHOLD: pairs from REVIEW_THRESHOLD (or the same purchase pattern)
# are reported as suggested review pairs; the model pair review then shortlists every pair
# from PAIR_THRESHOLD (0.8), suggested ones included. Neither tier waives THRESHOLD.
REVIEW_THRESHOLD = 0.85
MAX_REVIEW_PAIRS = 12
MAX_REFILLS = 3
PURCHASE_PATTERNS = {
    'commercial': re.compile(r'\b(?:nơi nào bán|mua .+? ở đâu|chỗ nào bán)\b'),
    'transactional': re.compile(r'\b(?:mua|đặt(?: hàng| mua)?)\b.*\bgiao (?:hàng|tận nơi|tới nhà)\b'),
}


def same_purchase_pattern(left, right):
    pattern = PURCHASE_PATTERNS.get(left.get('intent'))
    if not pattern or left.get('intent') != right.get('intent') or left.get('topic') != right.get('topic'):
        return False
    first, second = (normalized(row['text']) for row in (left, right))
    if not (pattern.search(first) and pattern.search(second)):
        return False
    words = re.findall(r'\w+', first)
    return any(re.search(r'(?<!\w)' + re.escape(' '.join(words[i:i + 3])) + r'(?!\w)', second)
               for i in range(len(words) - 2))
REPAIRABLE_RULES = {'too_few_prompts', 'intent_below_minimum', 'brand_ratio_exceeded', 'duplicate_text'}


class DedupError(ValueError):
    def __init__(self, code, path='/embedding'):
        self.issue = dict(code=code, path=path)
        super().__init__('Không hoàn tất B04; xem code/path an toàn trong báo cáo.')


def unit_vectors(vectors, count, dimension=None):
    """Reject invalid vectors; scale before norm to avoid overflow/underflow."""
    if not isinstance(vectors, list) or len(vectors) != count:
        raise DedupError('embedding_count_mismatch')
    result = []
    for index, vector in enumerate(vectors):
        path = f'/embedding/vectors/{index}'
        if not isinstance(vector, list) or not vector:
            raise DedupError('invalid_embedding_vector', path)
        if dimension is None:
            dimension = len(vector)
        if len(vector) != dimension:
            raise DedupError('embedding_dimension_mismatch', path)
        try:
            valid = all(type(x) in (int, float) and math.isfinite(x) for x in vector)
        except (OverflowError, ValueError):
            valid = False
        if not valid:
            raise DedupError('non_finite_or_non_numeric_embedding', path)
        scale = max(abs(x) for x in vector)
        if scale == 0:
            raise DedupError('zero_embedding_vector', path)
        scaled = [x / scale for x in vector]
        norm = math.sqrt(math.fsum(x * x for x in scaled))
        result.append([x / norm for x in scaled])
    return result, dimension


def cosine(a, b):
    # Normalization has FP residuals; use the full cosine quotient, no epsilon.
    norm_a = math.sqrt(math.fsum(x * x for x in a))
    norm_b = math.sqrt(math.fsum(x * x for x in b))
    return min(1.0, max(-1.0, math.fsum(x * y for x, y in zip(a, b)) / (norm_a * norm_b)))


def same_task_pairs(brand):
    """Whether two questions to learn from ask one thing about two products of the brand (see same_task_other_product)."""
    phrases = product_phrases(brand['attributes'].get('products') or [])
    return lambda left, right: (left['intent'] == right['intent'] == 'informational' and left['topic'] == right['topic']
                                and same_task_other_product(left['text'], right['text'], left['topic'], phrases))


def filter_vectors(rows, vectors, reuse_ids=frozenset()):
    """Greedy in immutable input order; first retained conflicting row wins.

    This is deliberately not transitive clustering: A~B and B~C do not imply A~C.
    No rounding or epsilon is applied to the >=0.9 removal decision.
    """
    kept, kept_vectors, removed = [], [], []
    for row, vector in zip(rows, vectors):
        conflicts = [(old, cosine(old_vector, vector)) for old, old_vector in zip(kept, kept_vectors)]
        conflict = next(((old, score) for old, score in conflicts if score >= THRESHOLD and not {old['id'], row['id']} <= reuse_ids), None)
        if conflict is not None:
            old, score = conflict
            removed.append(dict(kept_id=old['id'], dropped_id=row['id'], similarity=score))
        else:
            kept.append(row)
            kept_vectors.append(vector)
    # Independently scan ALL retained pairs, rather than infer success from removals.
    scores, review_pairs, reuse_conflicts = [], [], []
    for i, left in enumerate(kept):
        for j in range(i + 1, len(kept)):
            score = cosine(kept_vectors[i], kept_vectors[j])
            scores.append(score)
            right = kept[j]
            if score >= THRESHOLD:
                if not {left['id'], right['id']} <= reuse_ids:
                    raise DedupError('retained_pair_above_threshold', '/prompts')
                reuse_conflicts.append(dict(left_id=left['id'], right_id=right['id'], similarity=score,
                    verdict='uncertain', reason='Hai câu cũ đều được chọn giữ. Hãy sửa hoặc bỏ một câu trước khi lưu.'))
            same_purchase = same_purchase_pattern(left, right)
            if score >= REVIEW_THRESHOLD or same_purchase:
                review_pairs.append(dict(left_id=left['id'], right_id=right['id'], similarity=score,
                                         reason='similar_purchase_request' if same_purchase else 'near_cosine_threshold'))
    review_pairs.sort(key=lambda pair: (pair['reason'] != 'similar_purchase_request', -pair['similarity']))
    pair_report = dict(checked_pairs=len(scores), max_similarity=max(scores) if scores else None,
                       all_pairs_below_threshold=all(score < THRESHOLD for score in scores))
    if review_pairs:
        pair_report.update(review_pairs=review_pairs[:MAX_REVIEW_PAIRS], review_pair_count=len(review_pairs))
    if reuse_conflicts:
        pair_report['reuse_conflicts'] = reuse_conflicts
    return kept, removed, pair_report


def remember_rejected(entry, rejected, removed_by_id, excluded_texts, reserved_ids):
    if not isinstance(rejected, list) or not rejected:
        return
    entry['rejected_candidates'] = copy.deepcopy(rejected)
    for row in rejected:
        removed_by_id[row['id']] = copy.deepcopy(row)
        excluded_texts.add(normalized(row['text']))
        reserved_ids.add(row['id'])


def repeat_feedback(candidate_id, held):
    """What a refused repeat tells the next refill: the id alone does not say which question it repeated."""
    return dict(id=candidate_id, failed_checks=['distinct_meaning'], uncertain_checks=[],
                **({'repeats': dict(id=held['id'], text=held['text'])} if held else {}))


def repeated_rows(rows, decisions, reviewed, *, replace_uncertain=True, reuse_ids=frozenset()):
    """The later question of each reviewed pair that is, or may be, one answer; strongest pair first.

    No person wrote these rows, so a doubtful one is replaced as well: another question costs one refill
    and the set keeps the same checks. A pair the reviewer never saw is not a reason to drop anything."""
    position = {row['id']: index for index, row in enumerate(rows)}
    gone, repeats = set(), []
    eligible = ('same_answer', 'uncertain') if replace_uncertain else ('same_answer',)
    open_pairs = [j for j in decisions if j['verdict'] in eligible
                  and (j['left_id'], j['right_id']) in reviewed and {j['left_id'], j['right_id']} <= set(position)]
    for pair in sorted(open_pairs, key=lambda j: -j['similarity']):
        if gone & {pair['left_id'], pair['right_id']}:
            continue
        if {pair['left_id'], pair['right_id']} <= reuse_ids:
            continue
        kept, dropped = sorted((pair['left_id'], pair['right_id']),
                               key=lambda key: (key not in reuse_ids, position[key]))
        gone.add(dropped)
        judged = reviewed[pair['left_id'], pair['right_id']]
        repeats.append(dict(kept_id=kept, dropped_id=dropped, similarity=pair['similarity'], reason=pair['verdict'],
                            **({'explanation': judged['reason']} if judged.get('reason') else {})))
    return repeats


def deduplicate_prompt_set(prompt_set, brand, embedding_client, *, embedding_model,
                           generation_client=None, max_refills=MAX_REFILLS, pair_observer=None, review_client=None,
                           excluded_prompts=(), refill_reserve=0, resume_checkpoint=None, pair_cache_seed=(), pair_decisions=(),
                           replace_repeats=False, replace_uncertain=True, reuse_ids=(), rescue_refill=False):
    """Return passed + a new immutable version, or failed/not_passed + no PromptSet.

    replace_repeats is for a set generated a moment ago, with no question a person wrote or kept: a pair
    the reviewer judged one answer, or could not tell apart, loses the later question and the normal
    refills fill the gap. Pairs still open when the refills run out wait for a person.

    Each refill uses one JSON call. For a fresh set the final round can change
    strategy within the same refill budget, without weakening validation.
    The caller must account for earlier B02/B03 work in the UC budget.
    """
    report = dict(threshold=THRESHOLD, comparison='similarity >= threshold => drop',
                  retention='input order, first retained conflict wins', embedding_model=None,
                  embedding_origin='fixture' if getattr(embedding_client, 'origin', None) == 'fixture' else 'client',
                  rounds=[], generation=[], reviews=[], review_calls=0, pair_reviews=[], pair_review_calls=0,
                  embedding_calls=0, generator_calls=0,
                  limits=dict(max_refills=max_refills, max_generator_repairs_per_refill=0,
                              max_pair_review_calls=0),
                  kept_ids=[], issues=[], rules=None, final_pairs=None,
                  compared_count=0,
                  semantic_quality='not_evaluated', semantic_dedup='not_run')
    result = dict(status='failed', prompt_set=None, input_ref=None, proposed_ref=None,
                  candidate_prompts=[], comparison_prompts=[], report=report)
    try:
        if type(max_refills) is not int or not 0 <= max_refills <= MAX_REFILLS:
            raise DedupError('invalid_refill_limit', '/max_refills')
        if type(refill_reserve) is not int or not 0 <= refill_reserve <= 2:
            raise DedupError('invalid_refill_reserve', '/refill_reserve')
        report['limits']['max_pair_review_calls'] = MAX_CALLS_PER_ROUND * (max_refills + 1)
        if (not isinstance(embedding_model, dict) or set(embedding_model) != {'provider', 'name', 'revision'}
                or any(not isinstance(embedding_model[k], str) or not embedding_model[k].strip() or len(embedding_model[k]) > 200 for k in ('provider', 'name'))
                or (embedding_model['revision'] is not None and (not isinstance(embedding_model['revision'], str) or not embedding_model['revision'].strip() or len(embedding_model['revision']) > 200))):
            raise DedupError('invalid_embedding_model', '/embedding_model')
        model = copy.deepcopy(embedding_model)
        report['embedding_model'] = model
        prompt_set, brand = copy.deepcopy(prompt_set), copy.deepcopy(brand)
        validate_contract('PromptSet', prompt_set, brand=brand)
        prepare_inputs(brand, prompt_set['topics'])
        initial = check_prompt_set(prompt_set, brand, prompt_set['topics'])
        report['rules'] = initial
        if any(i['code'] not in REPAIRABLE_RULES for i in initial['issues']):
            report['issues'] = initial['issues']
            return result
        if embedding_client is None:
            raise DedupError('embedding_client_unavailable')
        result['input_ref'] = dict(id=prompt_set['id'], version=prompt_set['version'])
        result['proposed_ref'] = dict(id=prompt_set['id'], version=prompt_set['version'] + 1)
        working = copy.deepcopy(prompt_set)
        working['version'] += 1
        reuse_ids = frozenset(reuse_ids)
        rows, dimension = sorted(working['prompts'], key=lambda row: row['id'] not in reuse_ids), None
        compared = {}
        reserved_ids = {row['id'] for row in rows} | {row['id'] for row in excluded_prompts}
        excluded_texts = {normalized(row['text']) for row in excluded_prompts}
        removed_by_id = {row['id']: copy.deepcopy(row) for row in excluded_prompts}
        pair_cache = {(row['left_id'], row['right_id']): copy.deepcopy(row) for row in pair_cache_seed}
        confirmed_distinct = set()
        current_rows = {row['id']: row for row in rows}
        valid_decisions = [decision for decision in pair_decisions
                           if all(current_rows.get(decision[side]['id']) == decision[side] for side in ('left', 'right'))]
        for decision in valid_decisions:
            left, right = decision['left']['id'], decision['right']['id']
            confirmed_distinct.add(frozenset((left, right)))
            for a, b in ((left, right), (right, left)):
                pair_cache[a, b] = dict(left_id=a, right_id=b, verdict='different_answers',
                                       reason='Người dùng xác nhận hai câu cần câu trả lời khác nhau.', origin='human_review')
        if valid_decisions:
            report['human_pair_decisions'] = copy.deepcopy(valid_decisions)
        review_feedback = []
        start_round = 0
        if resume_checkpoint:
            rows = copy.deepcopy(resume_checkpoint['rows'])
            start_round = resume_checkpoint['round']
            compared = copy.deepcopy(resume_checkpoint['compared'])
            removed_by_id = copy.deepcopy(resume_checkpoint['removed_by_id'])
            reserved_ids = set(resume_checkpoint['reserved_ids'])
            excluded_texts = set(resume_checkpoint['excluded_texts'])
            review_feedback = copy.deepcopy(resume_checkpoint['review_feedback'])
            report.clear()
            report.update(copy.deepcopy(resume_checkpoint['report']))
        for round_index in range(start_round, max_refills + 1):
            rescuing = rescue_refill and round_index >= 2 and round_index == max_refills and any(
                issue['code'] in ('too_few_prompts', 'intent_below_minimum') for issue in report['rules']['issues'])
            if round_index and not (resume_checkpoint and round_index == start_round):
                if generation_client is None:
                    report['issues'].append(dict(code='generator_unavailable', path='/generation'))
                    break
                plan = plan_refill(rows, report['rules'], reserve=0 if rescuing else refill_reserve)
                if plan is None:
                    report['issues'].append(dict(code='refill_plan_infeasible', path='/generation'))
                    break
                report['generator_calls'] += 1
                try:
                    generated = generate_refill_candidates(brand, working['topics'], rows, generation_client,
                        count=plan['count'], deficits=plan, reserved_ids=reserved_ids,
                        removed_prompts=list(removed_by_id.values()), previous_issues=report['issues'],
                        review_feedback=review_feedback, **({'recovery': True} if rescuing else {}))
                except PromptGenerationError as error:
                    report['generation'].append(dict(round=round_index, status='failed', code=error.code,
                        issues=[dict(code=i['code'], path=i['path']) for i in error.issues], usage=error.usage, plan=plan))
                    # Rejected texts are kept for diagnosis and so the next round avoids them
                    # (web B04, 06/12/2026: only codes were stored).
                    remember_rejected(report['generation'][-1], getattr(error, 'rejected', None),
                                      removed_by_id, excluded_texts, reserved_ids)
                    report['issues'].extend(error.issues)
                    report['issues'].append(dict(code='refill_generation_failed', path='/generation'))
                    continue
                batch = generated['prompts']
                collision = any(row['id'] in reserved_ids for row in batch)
                reserved_ids.update(row['id'] for row in batch)
                report['generation'].append(dict(round=round_index, status='rejected' if collision else 'generated',
                                                  attempts=generated['attempts'], usage=generated['usage'], origin=generated['origin'], plan=plan))
                if generated['reassigned_ids']:
                    report['generation'][-1]['reassigned_ids'] = generated['reassigned_ids']
                if generated.get('rejected'):
                    report['generation'][-1]['status'] = 'partially_generated'
                    remember_rejected(report['generation'][-1], generated['rejected'],
                                      removed_by_id, excluded_texts, reserved_ids)
                if collision:
                    report['issues'].append(dict(code='refill_id_collision', path='/generation/prompts'))
                    continue
                reused = [row['id'] for row in batch if normalized(row['text']) in excluded_texts]
                if reused:
                    report['generation'][-1]['reused_ids'] = reused
                    batch = [row for row in batch if row['id'] not in reused]
                # A question copied word for word needs no reviewer and no embedding to be refused;
                # the next round is told which question it copied.
                held, copied = {normalized(row['text']): row for row in rows}, {}
                for row in batch:
                    copied_from = held.setdefault(normalized(row['text']), row)
                    if copied_from is not row:
                        copied[row['id']] = copied_from
                        removed_by_id[row['id']] = copy.deepcopy(row)
                if copied:
                    report['generation'][-1]['copied'] = {key: row['id'] for key, row in copied.items()}
                    batch = [row for row in batch if row['id'] not in copied]
                    review_feedback = [repeat_feedback(key, row) for key, row in copied.items()]
                if not batch:
                    report['generation'][-1]['status'] = 'rejected'
                    report['issues'].append(dict(code='refill_reuses_removed_prompt', path='/generation/prompts'))
                    continue
                review = review_candidates(brand, rows, batch, review_client)
                report['reviews'].append(dict(round=round_index, candidates=copy.deepcopy(batch), **review))
                report['reviews'][-1].update(quality_accepted_ids=list(review['accepted_ids']),
                                            quality_status=review['status'],
                                            status='pending_pair_review' if review['accepted_ids'] else review['status'],
                                            accepted_ids=[], duplicate_ids=[], novelty_status='pending_pair_review')
                report['review_calls'] += review['calls']
                review_feedback = [dict(id=row['id'], failed_checks=[key for key in CRITERIA if row[key] == 'fail'],
                    uncertain_checks=[key for key in CRITERIA if row[key] == 'uncertain'])
                    for row in review['judgments'] if row['id'] not in review['accepted_ids']
                    ] + [repeat_feedback(key, row) for key, row in copied.items()]
                approved = set(review['accepted_ids']) if not review['error'] else set()
                for row in batch:
                    if row['id'] not in approved:
                        removed_by_id[row['id']] = copy.deepcopy(row)
                        excluded_texts.add(normalized(row['text']))
                batch = [row for row in batch if row['id'] in approved]
                if not batch:
                    report['issues'].append(dict(code='candidate_' + review['status'], path='/generation'))
                    continue
                if len(rows) + len(batch) > MAX_PROMPTS:
                    report['issues'].append(dict(code='candidate_limit_exceeded', path='/generation/prompts'))
                    continue
                rows = rows + copy.deepcopy(batch)
            checkpoint = dict(round=round_index, rows=copy.deepcopy(rows), compared=copy.deepcopy(compared),
                removed_by_id=copy.deepcopy(removed_by_id), reserved_ids=list(reserved_ids),
                excluded_texts=list(excluded_texts), review_feedback=copy.deepcopy(review_feedback),
                report=copy.deepcopy(report))
            report['embedding_calls'] += 1
            try:
                response = embedding_client.embed([row['text'] for row in rows])
            except Exception:
                raise DedupError('embedding_failed') from None
            if not isinstance(response, dict) or 'vectors' not in response or 'model' not in response:
                raise DedupError('invalid_embedding_response')
            if response['model'] != model:
                raise DedupError('embedding_model_mismatch', '/embedding/model')
            vectors, dimension = unit_vectors(response['vectors'], len(rows), dimension)
            if pair_observer is not None:
                pair_observer(round_index, copy.deepcopy(rows), copy.deepcopy(vectors))
            # Distinct IDs actually embedded successfully; do not count re-embedding
            # retained rows twice or label an unembedded batch as filtered.
            for row in rows:
                compared.setdefault(row['id'], copy.deepcopy(row))
            result['comparison_prompts'] = list(compared.values())
            report['compared_count'] = len(compared)
            before = len(rows)
            embedded = {row['id']: vector for row, vector in zip(rows, vectors)}
            rows, removed, pairs = filter_vectors(rows, vectors, reuse_ids)
            reserve_ids = []
            if round_index and report['reviews'] and report['reviews'][-1]['round'] == round_index:
                generated_ids = set(report['reviews'][-1]['quality_accepted_ids'])
                for row in list(reversed(rows)):
                    if row['id'] not in generated_ids or len(rows) <= 30:
                        continue
                    trial = [item for item in rows if item['id'] != row['id']]
                    if check_prompt_set(dict(working, prompts=trial), brand, working['topics'])['passed']:
                        rows = trial
                        reserve_ids.append(row['id'])
                if reserve_ids:
                    rows, _, pairs = filter_vectors(rows, [embedded[row['id']] for row in rows], reuse_ids)
                if reserve_ids:
                    report['reviews'][-1]['reserve_not_selected_ids'] = reserve_ids
            unresolved_pairs, dropped_for = False, {}
            selected, total_pairs = shortlist_pairs(rows, [embedded[row['id']] for row in rows],
                cosine, pairs.get('review_pairs', []), pair_cache, same_task_pairs(brand))
            if selected:
                review = review_pairs(rows, selected, review_client, pair_cache,
                                      personas=brand['attributes']['personas'], brand=brand,
                                      parallel=bool(getattr(review_client, 'base_url', None)))
                report['pair_reviews'].append(dict(round=round_index, shortlisted_count=total_pairs, **review))
                report['pair_review_calls'] += review['calls']
                report['semantic_quality'] = 'model_assisted_bounded_review'
                unresolved_pairs = review['status'] != 'reviewed' or any(
                    judgment['verdict'] in ('same_answer', 'uncertain') for judgment in review['judgments'])
                # Only cosine >= 0.9 removes a row here. Model judgments below that
                # threshold never mutate a set a person works on: the person decides. A freshly generated
                # set (replace_repeats, used by the web and the UC01 evaluation) loses the repeated one.
                pairs['semantic_decisions'] = copy.deepcopy(review['judgments'])
                selected_keys = {frozenset((pair['left_id'], pair['right_id'])) for pair in selected}
                pending = []
                for i, left in enumerate(rows):
                    for right in rows[i + 1:]:
                        key = frozenset((left['id'], right['id']))
                        score = cosine(embedded[left['id']], embedded[right['id']])
                        if score >= PAIR_THRESHOLD and key not in selected_keys and key not in confirmed_distinct:
                            pending.append(dict(left_id=left['id'], right_id=right['id'], similarity=score,
                                                verdict='uncertain', reason='Chưa rà tự động trong giới hạn lượt này; cần bạn xác nhận.'))
                pairs['semantic_decisions'].extend(pending)
                pairs['unreviewed_pair_count'] = len(pending)
                unresolved_pairs = unresolved_pairs or bool(pending)
                if replace_repeats and unresolved_pairs and review['status'] == 'reviewed':
                    repeats = repeated_rows(rows, pairs['semantic_decisions'], pair_cache,
                                            replace_uncertain=replace_uncertain, reuse_ids=reuse_ids)
                    gone = {pair['dropped_id'] for pair in repeats}
                    kept = [row for row in rows if row['id'] not in gone]
                    # With no refill left, a person decides unless the set is still complete without them.
                    if repeats and (round_index < max_refills
                                    or check_prompt_set(dict(working, prompts=kept), brand, working['topics'])['passed']):
                        rows = kept
                        removed = removed + repeats
                        # The full judgments stay in pair_reviews; only pairs still open are left here.
                        pairs['semantic_decisions'] = [j for j in pairs['semantic_decisions']
                                                       if not gone & {j['left_id'], j['right_id']}]
                        pairs['review_pairs'] = [j for j in pairs.get('review_pairs', [])
                                                 if not gone & {j['left_id'], j['right_id']}]
                        unresolved_pairs = any(j['verdict'] in ('same_answer', 'uncertain')
                                               for j in pairs['semantic_decisions'])
                # A refill row the reviewer judged one answer with an older row is ours, not the
                # user's: drop it and refill again while rounds remain (web B04 10/12/2026: p-34
                # repeated p-07 and p-19 and the user had to choose). Uncertain pairs still wait.
                if unresolved_pairs and round_index and round_index < max_refills \
                        and review['status'] == 'reviewed' and report['reviews'] \
                        and report['reviews'][-1]['round'] == round_index:
                    fresh = set(report['reviews'][-1]['quality_accepted_ids'])
                    open_pairs = [j for j in pairs['semantic_decisions'] if j['verdict'] in ('same_answer', 'uncertain')]
                    # The intent guard turns same_answer into uncertain to protect a person's row;
                    # a fresh refill row is not one, so the model's own verdict counts here.
                    if open_pairs and all(j.get('model_verdict', j['verdict']) == 'same_answer'
                                          and len(fresh & {j['left_id'], j['right_id']}) == 1 for j in open_pairs):
                        dropped_for = {j['left_id'] if j['left_id'] in fresh else j['right_id']:
                                       j['right_id'] if j['left_id'] in fresh else j['left_id'] for j in open_pairs}
                        drop = set(dropped_for)
                        for row in rows:
                            if row['id'] in drop:
                                removed_by_id[row['id']] = copy.deepcopy(row)
                                excluded_texts.add(normalized(row['text']))
                        rows = [row for row in rows if row['id'] not in drop]
                        report['reviews'][-1]['repeats_retained_ids'] = sorted(drop)
                        unresolved_pairs = False
                for pair in pairs.get('review_pairs', []):
                    decision = pair_cache.get((pair['left_id'], pair['right_id']))
                    if decision:
                        pair.update(semantic_verdict=decision['verdict'], explanation=decision['reason'])
            if pairs.get('reuse_conflicts'):
                forced = {(row['left_id'], row['right_id']): row for row in pairs['reuse_conflicts']}
                decisions = {(row['left_id'], row['right_id']): row for row in pairs.get('semantic_decisions', [])}
                pairs['semantic_decisions'] = list({**decisions, **forced}.values())
                unresolved_pairs = True
            for pair in removed:
                removed_by_id[pair['dropped_id']] = copy.deepcopy(compared[pair['dropped_id']])
                excluded_texts.add(normalized(compared[pair['dropped_id']]['text']))
            working['prompts'] = copy.deepcopy(rows)
            if round_index and report['reviews'] and report['reviews'][-1]['round'] == round_index:
                batch_report = report['reviews'][-1]
                final_ids = {row['id'] for row in rows}
                quality_ids = set(batch_report['quality_accepted_ids'])
                duplicates = [row['id'] for row in batch_report['candidates']
                              if row['id'] in quality_ids and row['id'] not in final_ids and row['id'] not in reserve_ids]
                final_accepted = [row['id'] for row in rows if row['id'] in quality_ids]
                batch_report.update(accepted_ids=[] if unresolved_pairs else final_accepted,
                                    pending_ids=final_accepted if unresolved_pairs else [],
                                    duplicate_ids=duplicates,
                                    status='needs_review' if unresolved_pairs else
                                        'accepted' if len(final_accepted) == len(batch_report['candidates']) else
                                        'partially_accepted' if final_accepted else 'rejected',
                                    novelty_status='needs_review' if unresolved_pairs else 'reviewed')
                repeats_of = {pair['dropped_id']: pair['kept_id'] for pair in removed} | dropped_for
                review_feedback.extend(repeat_feedback(key, compared.get(repeats_of.get(key))) for key in duplicates)
            rules = check_prompt_set(working, brand, working['topics'])
            report['rounds'].append(dict(round=round_index, input_count=before, kept_ids=[r['id'] for r in rows],
                                          removed=removed, pairs=pairs, usage=copy.deepcopy(response.get('usage')),
                                          rule_issues=copy.deepcopy(rules['issues'])))
            report.update(kept_ids=[r['id'] for r in rows], rules=rules, final_pairs=pairs,
                          issues=copy.deepcopy(rules['issues']), semantic_dedup='computed_from_injected_embeddings')
            result['candidate_prompts'] = copy.deepcopy(rows)
            # Pairs left over by the limit are read next round. Stopping for them while questions are missing would leave
            # every refill unused (food run 20/12/2026). A set without refills left, or one a person works on, still waits.
            waiting = [j for j in pairs.get('semantic_decisions', []) if j['verdict'] in ('same_answer', 'uncertain')]
            if (unresolved_pairs and replace_repeats and not rules['passed'] and round_index < max_refills and generation_client is not None
                    and report['pair_reviews'][-1]['status'] == 'reviewed' and len(waiting) == pairs.get('unreviewed_pair_count')
                    and not pairs.get('reuse_conflicts')):
                continue
            if unresolved_pairs:
                if report['pair_reviews'][-1]['status'] in ('failed', 'unavailable'):
                    report['resume_checkpoint'] = checkpoint
                result['status'] = 'needs_review'
                report['issues'].append(dict(code='semantic_pairs_need_review', path='/prompts'))
                return result
            if rules['passed'] and not pairs['all_pairs_below_threshold']:
                result['status'] = 'needs_review'
                report['issues'].append(dict(code='retained_pair_above_threshold', path='/prompts'))
                return result
            if rules['passed']:
                validate_contract('PromptSet', working, brand=brand)
                result.update(status='passed', prompt_set=copy.deepcopy(working))
                return result
        result['status'] = ('needs_review' if report['reviews'] and
                            report['reviews'][-1]['status']=='needs_review' else 'not_passed')
        report['issues'].append(dict(code='refill_limit_exhausted', path='/generation'))
    except DedupError as error:
        report['issues'].append(error.issue)
    except ContractError as error:
        report['issues'].extend(error.issues)
    except PromptGenerationError as error:
        report['issues'].extend(error.issues or [dict(code=error.code, path='/input')])
    return result
