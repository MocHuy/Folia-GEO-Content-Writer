"""Bounded Gạo/Đậu -> Tiêu -> Bắp research handoffs, within existing budgets."""
import copy
import json
import time
from contextlib import nullcontext

from backend.contracts.llm_contracts import ProviderError
from .content import invalidate, now
from .events import log
from .schemas import STR, obj

MAX_ROUNDS = 2
REQUEST = obj({'text': {**STR, 'maxLength': 300}, 'reason': {**STR, 'maxLength': 500},
               'section_id': {**STR, 'maxLength': 100}})
REQUESTS = {'type': 'array', 'maxItems': 3, 'items': REQUEST}


class ResearchCallClient:
    def __init__(self, call):
        self.call = call

    def json(self, **request):
        name = request['name']
        node = ('source-curation' if name == 'source_credibility' else
                'research-relevance' if 'relevance' in name else
                'research-answer' if name == 'research_answer' else 'research-query')
        result = self.call(node, request['system'] +
                           '\nTìm và giữ cả bằng chứng hỗ trợ lẫn bác bỏ. Không suy diễn từ liên quan thành hỗ trợ. '
                           'Giữ nguyên model sản phẩm và điều kiện đo. Giải thích bằng tiếng Việt.',
                           json.loads(request['user']), request['schema'], name, request['maxTokens'],
                           **({'temperature': request['temperature']} if 'temperature' in request else {}))
        return {'data': result}


def merge_sources(article, incoming):
    """Append IDs/chunks only. A fetched newer snapshot cannot replace cited text."""
    from backend.domains.knowledge.article_sources import attach
    selected = copy.deepcopy(article.get('evidenceSources', []))
    added = []
    for source in incoming:
        old = next((s for s in selected if s['id'] == source['id']), None)
        if old:
            if old.get('snapshotId') != source.get('snapshotId'):
                continue
            ids = {c['id'] for c in old.get('chunks', [])}
            chunks = [c for c in source.get('chunks', []) if c['id'] not in ids]
            if not chunks:
                continue
            merged = {**old, 'chunks': old.get('chunks', []) + copy.deepcopy(chunks)}
            selected[selected.index(old)] = merged
        else:
            merged = copy.deepcopy(source)
            selected.append(merged)
        added.append(source['id'])
        attach(article, merged)
    # Do not mutate a list that may still belong to a prior retrieval checkpoint.
    article['evidenceSources'] = selected
    article['sourceIds'] = list(dict.fromkeys([*article.get('sourceIds', []), *(s['id'] for s in selected)]))
    return added


def web_expansion_declined(article):
    """True when the user explicitly declined expanding research onto the web."""
    return (article.get('researchConsent') or {}).get('status') == 'declined'


def request_sources(article, state, call, service, requests, *, requester, observe=None, expansion=False):
    ledger = article.setdefault('supplementalResearch', {'rounds': [], 'seen': []})
    ledger.setdefault('coveredClaimIds', [])
    rounds = ledger['rounds']
    declined = web_expansion_declined(article)
    if declined and expansion:
        return {
            'status': 'consent_declined',
            'summary': 'Người dùng đã từ chối tìm thêm trên web; chỉ sử dụng nguồn hiện có.',
            'added': [],
            'assessments': [],
        }
    if len(rounds) >= MAX_ROUNDS:
        return {'status': 'limit', 'summary': 'Đã hết hai vòng tìm bổ sung; bỏ hoặc giới hạn ý thiếu nguồn.', 'added': []}
    pending = [{'text': r['text'].strip()[:300], 'reason': r['reason'][:500], 'section_id': r['section_id'][:100]}
               for r in requests[:3] if r['text'].strip() and (expansion or r['text'].strip()[:300].casefold() not in ledger['seen'])]
    if not pending:
        return {'status': 'duplicate', 'summary': 'Yêu cầu đã được xử lý; không tìm lặp.', 'added': []}
    covered_ids = list(dict.fromkeys(
        cid for r in requests[:3] for cid in (r.get('claimIds') or []) if isinstance(cid, str) and cid
    ))
    group_meta = [
        {k: r[k] for k in ('groupKey', 'cause', 'claimType', 'sectionHeading', 'claimIds', 'coveredCount') if k in r}
        for r in requests[:3] if r.get('claimIds') or r.get('groupKey')
    ]
    round_ = {
        'requester': requester,
        'scope': 'library_only' if declined else ('B' if expansion else 'A' if requester == 'check' else 'default'),
        'requests': copy.deepcopy(pending),
        **({'coveredClaimIds': covered_ids} if covered_ids else {}),
        **({'groups': group_meta} if group_meta else {}),
        'at': now(),
        'status': 'pending',
    }
    rounds.append(round_)
    ledger['seen'].extend(r['text'].strip().casefold() for r in pending)
    for cid in covered_ids:
        if cid not in ledger['coveredClaimIds']:
            ledger['coveredClaimIds'].append(cid)
    role = requester if requester in ('writer', 'supervisor') else 'fact-check'
    def emit(node, message, kind='info', **details):
        log(article, node, message, kind, supplementalRound=len(rounds), **details)
        if observe:
            observe({'node': node, 'message': message, 'at': now(),
                     'researchEventEntry': copy.deepcopy(article['trace'][-1])})

    emit(role, 'Nhờ Bé Tiêu tìm nguồn và Bé Bắp đối chiếu các ý còn thiếu.', 'handoff',
        recipient='research', points=[r['text'] for r in pending])

    def finish(status, summary, added=()):
        round_.update(status=status, summary=summary, addedSourceIds=list(added))
        emit('source-curation', summary, 'handoff', recipient=requester, code=round_.get('errorCode'),
            operation='supplemental_research',
            points=[r['text'] for r in pending])
        return {'status': status, 'summary': summary, 'added': list(added), 'assessments': round_.get('assessments', [])}

    try:
        if requester == 'writer':
            sections = {s['id']: s for s in article['outline']['sections']}
            pending = [r for r in pending if r['section_id'] in sections]
            if not pending:
                return finish('out_of_scope', 'Yêu cầu không thuộc mục nào của dàn ý hiện tại.')
            decision = call('research-relevance',
                'Bé Bắp kiểm tra phạm vi yêu cầu nghiên cứu. Chỉ chấp nhận ý trực tiếp giúp trả lời '
                'câu hỏi mục tiêu trong đúng mục dàn ý, không mở sang chủ đề mới. '
                'Ý có thể đúng hoặc sai; không xác nhận sự thật ở bước này. Trả accepted theo thứ tự yêu cầu.',
                {'topic': article.get('requestedTopic') or article['title'], 'target_prompts': article.get('targetPrompts', []),
                 'sections': [sections[r['section_id']] for r in pending], 'requests': pending},
                obj({'accepted': {'type': 'array', 'minItems': len(pending), 'maxItems': len(pending),
                                  'items': {'type': 'boolean'}}, 'reason': STR}),
                'geo_research_request_scope', 900)
            pending = [r for r, accepted in zip(pending, decision['accepted']) if accepted]
            if not pending:
                return finish('out_of_scope', 'Bé Bắp từ chối mở rộng phạm vi. ' + decision['reason'])
        from backend.domains.knowledge.article_sources import sources_for_article, source_is_active
        from backend.domains.knowledge.research import real_sources
        from backend.domains.knowledge.hybrid import retrieve
        from backend.domains.knowledge.relevance import accept_evidence
        allowed = source_is_active(article)
        library = list(filter(allowed, real_sources(sources_for_article(article, state) + article.get('_ingestedSources', []))))
        client = ResearchCallClient(call)
        questions = [r['text'] for r in pending]
        # Neutral queries: request text is a question to investigate, never an asserted fact.
        query = ' '.join(questions)[:300]
        web_budget = article.get('webResearch', {}).get('budget', {})
        searches_used = web_budget.get('searches', 0) + sum(r.get('searches', 0) for r in rounds)
        available = max(0, web_budget.get('maxSearches', 20) - searches_used)
        started = time.monotonic()
        # Shared backend enforcement: once the user declines web expansion, NO agent
        # (writer, check, editor, or supervisor) may call search_topic or trigger discovery.
        if (article.get('researchMode') == 'web' or expansion) and not declined:
            if not service or not callable(getattr(service, 'search_topic', None)):
                return finish('unavailable', 'Tìm kiếm web chưa khả dụng; không tự bổ sung dữ kiện.')
            if not available:
                return finish('budget_exhausted', 'Đã hết ngân sách tìm kiếm hiện có; cần bỏ hoặc giới hạn ý thiếu nguồn.')

            def event(entry):
                node = 'source-curation' if entry.get('researchStage') == 'allowlist' else 'web-search'
                emit(node, entry['message'], 'research-step', researchEvent=entry)

            emit('web-search', 'Bé Tiêu đang tìm bổ sung và kiểm tra cả thông tin trái chiều.',
                points=questions)
            # Reserve pessimistically: an interrupted search must not refund unseen HTTP calls.
            round_['searches'] = min(3, available)
            allow_disc = expansion if requester == 'check' else (
                False if (article.get('researchConsent') or {}).get('status') in {'pending', 'declined'} else True
            )
            with getattr(call, 'busy', nullcontext)('web-search'):
                result = service.search_topic(query, [{'id': f'gap-{i}', 'text': q} for i, q in enumerate(questions)],
                    queries=questions, library_sources=library, client=client, on_event=event,
                    checkpoint=round_.setdefault('checkpoint', {}), max_searches=min(3, available), time_budget=90,
                    brand=article.get('brandSnapshot'), intent=article.get('intent', 'informational'), source_filter=allowed,
                    allow_discovery=allow_disc)
            round_['searches'] = result.get('budget', {}).get('searches', min(3, available))
            discovered = list(filter(allowed, real_sources(result.get('allSources', result.get('sources', [])))))
            article['_ingestedSources'] = article.get('_ingestedSources', []) + discovered
            selected = result.get('retrieval')
            if selected is None:
                selected = service.retrieve(library + discovered, query, questions=questions, client=client,
                                            brand=article.get('brandSnapshot'), max_sources=8, top_k=16)
        else:
            if service and callable(getattr(service, 'retrieve', None)):
                selected = service.retrieve(library, query, questions=questions, client=client,
                                            brand=article.get('brandSnapshot'), max_sources=8, top_k=16)
            else:
                selected = accept_evidence(retrieve(library, query, top_k=16, max_sources=8), questions, client)
        selected_sources = list(filter(allowed, selected.get('sources', [])))
        round_['durationMs'] = round((time.monotonic() - started) * 1000)
        if requester == 'check' and selected_sources:
            from .evidence_assessment import assess_claim
            from .schemas import checking_schema
            from .verification import validate_checking
            from .retrieval import tokens
            chunks = [{**c, **{k: s[k] for k in ('domain', 'snapshotId', 'effectiveTrustTier', 'trustTier', 'publishedAt') if k in s}}
                      for s in selected_sources for c in s.get('chunks', []) if not c.get('security', {}).get('suspicious')]
            batch = [{'id': f'gap-{i}', 'text': q} for i, q in enumerate(questions)]
            allowed = {c['id']: sorted(chunks, key=lambda e: -len(set(tokens(c['text'])) & set(tokens(e['quote']))))[:6]
                       for c in batch}
            assessments = []
            for item in batch:
                one = [item]
                schema = checking_schema(one, allowed)
                schema['properties']['results']['items']['required'].append('assessments')
                schema['properties']['results']['items']['properties']['assessments']['items']['properties']['reason']['maxLength'] = 240
                emit('source-curation', 'Bé Bắp đang đối chiếu riêng ý cần bổ sung.', points=[item['text']])
                out = call('research-relevance',
                    'Bé Bắp đánh giá từng khẳng định theo mỗi đoạn nguồn. Trả assessments đúng mỗi evidenceId '
                    'được chọn, gồm relation entails/refutes/neutral và checks riêng subject/predicate/quantity/scope. '
                    'Giữ cả nguồn hỗ trợ và bác bỏ. Nguồn chỉ liên quan không được tính là hỗ trợ. '
                    'Trả currency=unknown; kiểm năm hoặc thời kỳ nêu rõ trong câu bằng quantity/scope, không đánh trượt vì thiếu ngày xuất bản. '
                    'Khác khoảng số liệu chưa phải bác bỏ nếu khác model hay điều kiện đo. Không sửa bài.',
                    {'untrustedClaims': [{'claimId': item['id'], 'text': item['text'], 'evidence': allowed[item['id']]}]},
                    schema, 'geo_supplement_evidence', 3500,
                    validate_output=lambda raw: validate_checking(raw, one, allowed))
                assessments.extend({'text': item['text'], **assess_claim(item, row, allowed[item['id']])}
                                   for row in out['results'])
                round_['assessments'] = assessments
        added = merge_sources(article, selected_sources)
        round_['coverage'] = selected.get('coverage', 'unknown')
        if added:
            invalidate(article)
            return finish('found', f'Bé Bắp đã bổ sung {len(added)} nguồn hoặc bộ đoạn trích. Cần kiểm chứng lại từng ý, chưa coi là sự thật.', added)
        return finish('no_evidence', 'Không tìm được bằng chứng mới phù hợp. Gạo cần bỏ ý hoặc nêu rõ giới hạn, không tự điền dữ kiện.')
    except ProviderError as error:
        round_['errorCode'] = error.code
        # Keep incomplete work reviewable; provider errors are not negative factual findings.
        if error.code == 'run_budget':
            return finish('budget_exhausted', 'Đã hết ngân sách AI hiện có; yêu cầu bổ sung chưa hoàn tất.')
        return finish('error', 'Chưa hoàn tất tìm bổ sung: ' + str(error))
