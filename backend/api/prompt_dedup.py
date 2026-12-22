"""B04 workspace boundary: authenticated callers, immutable snapshots, idempotent runs."""
import copy
import hashlib
import json
import logging
import re
from uuid import uuid4
from .errors import ApiError
from ..contracts.brand_visibility import validate_contract
from ..domains.brand.prompt_generation import prepare_inputs, check_prompt_set, describe_rule_issues, detects_brand
from ..domains.brand.semantic_dedup import deduplicate_prompt_set, MAX_REFILLS, cosine
from ..domains.brand.prompt_review import review_candidates
from ..domains.brand.prompt_refill import plan_refill
from ..domains.brand.prompt_conflict_repair import auto_drop_ready
from backend.llm.embeddings import MODEL

LOGGER = logging.getLogger(__name__)
SET_ID = re.compile(r'[A-Za-z0-9_-]{1,128}')
SET_NAME_LIMIT = 80


def topic_group(data):
    """One saved set per brand profile version and topic combination."""
    ps = data['prompt_set']
    profile = ps.get('brand_profile') or data.get('brand') or {}
    topics = sorted({' '.join(str(topic).split()).casefold() for topic in ps.get('topics', [])})
    return profile.get('id'), profile.get('version'), tuple(topics)


def set_meta(db, *, input_rows=None, run_rows=None):
    """User names and hidden marks of prompt sets, keyed by prompt_set.id.

    Inputs and runs stay immutable; deleting a set only hides it from lists so
    saved measurements that used it keep their snapshots. A newer set with the
    same topics replaces the older ones the same way (`replaced`), so each
    topic combination shows a single set; an older name carries over.
    """
    try:
        rows = list(db.execute('SELECT set_id,name,deleted FROM b04_set_meta'))
    except Exception:  # Stores created before this table have no names yet.
        rows = []
    meta = {set_id: dict(name=name, deleted=bool(deleted), replaced=False) for set_id, name, deleted in rows}
    if input_rows is None:
        parsed_inputs = [json.loads(raw) for (raw,) in db.execute('SELECT data FROM b04_inputs ORDER BY rowid DESC')]
    else:
        parsed_inputs = list(input_rows)
    needed_run_ids = sorted({data['review_of'] for data in parsed_inputs if data.get('review_of')})
    # A review saves its result under a new set id that points back through review_of;
    # every such set follows the set the user created (its root).
    run_sets = {}
    if needed_run_ids:
        if run_rows is not None:
            needed_set = set(needed_run_ids)
            for run_id, data in run_rows:
                if run_id in needed_set:
                    run_sets[run_id] = ((data.get('input') or {}).get('prompt_set') or {}).get('id')
        else:
            placeholders = ','.join('?' for _ in needed_run_ids)
            query = f'SELECT id,data FROM b04_runs WHERE id IN ({placeholders})'
            for run_id, raw in db.execute(query, tuple(needed_run_ids)):
                data = json.loads(raw)
                run_sets[run_id] = ((data.get('input') or {}).get('prompt_set') or {}).get('id')
    parent, roots_newest_first = {}, []
    for data in parsed_inputs:
        set_id = data['prompt_set']['id']
        if data['prompt_set'].get('version') != 1 or set_id in parent:
            continue
        source = run_sets.get(data.get('review_of')) if data.get('review_of') else None
        parent[set_id] = source if source and source != set_id else None
        if parent[set_id] is None:
            roots_newest_first.append((set_id, data))

    def root(set_id):
        seen = set()
        while parent.get(set_id) and set_id not in seen:
            seen.add(set_id)
            set_id = parent[set_id]
        return set_id

    blank = lambda: dict(name=None, deleted=False, replaced=False)
    newest = {}
    for set_id, data in roots_newest_first:
        group = topic_group(data)
        if group not in newest:
            newest[group] = set_id
            continue
        info = meta.setdefault(set_id, blank())
        info.update(deleted=True, replaced=True)
        latest = meta.setdefault(newest[group], blank())
        if not latest['name'] and info['name']:
            latest['name'] = info['name']
    for set_id in parent:
        origin = root(set_id)
        if origin != set_id:
            meta[set_id] = dict(meta.get(origin, blank()), root=origin)
    for set_id, info in meta.items():
        info.setdefault('root', set_id)
    return meta


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


class PromptDedupAPI:
    def __init__(self,store,embedding_factory=None,chat=None):
        self.store,self.embedding_factory,self.chat=store,embedding_factory,chat
        if getattr(store, "managed_schema", False):
            return
        with store.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS b04_inputs (
                    key TEXT PRIMARY KEY, set_id TEXT NOT NULL, version INTEGER NOT NULL,
                    data TEXT NOT NULL, UNIQUE(set_id,version));
                CREATE TABLE IF NOT EXISTS b04_runs (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, token TEXT NOT NULL,
                    fingerprint TEXT NOT NULL UNIQUE, input_key TEXT NOT NULL,
                    status TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(owner,token));
                CREATE TABLE IF NOT EXISTS b04_set_meta (
                    set_id TEXT PRIMARY KEY, name TEXT, deleted INTEGER NOT NULL DEFAULT 0);
            ''')

    def config(self):
        return dict(configured=bool(self.embedding_factory),chat_configured=bool(self.chat),
            embedding_model=MODEL,chat_model=getattr(self.chat,'model',None),threshold=0.9,pair_review_threshold=0.8,semantic_duplicate_action='human_review',
            max_refills=MAX_REFILLS,max_generation_calls=MAX_REFILLS,max_review_calls=MAX_REFILLS,max_pair_review_calls=12,
            refill_candidate_reserve=2,
            review_tokens_per_call=4000,generation_tokens_per_call=12000,
            embedding_timeout_seconds=60,chat_timeout_seconds=dict(connect=120,read=getattr(self.chat,'read_timeout',120),write=120,pool=120),
            embedding_retries=0,chat_retry=dict(max_retries=2,statuses=[429,502,503,504],backoff_seconds=[1,2]),
            review='model_assisted_not_certification', retained_pair_report_version=9, refill_id_policy_version=1,
            workflow_revision='uc01-intents-v2')

    def dispatch(self,path,method,b,user):
        if not user:
            raise ApiError(401,'Vui lòng đăng nhập.')
        if method in ('POST','PATCH','DELETE') and user['role'] not in ('writer','admin','owner'):
            raise ApiError(403,'Chỉ writer/admin được nhập và chạy B04.')
        if path=='b04/config' and method=='GET': return dict(self.config(), automatic_pair_review=True)
        if path=='b04/inputs' and method=='GET':
            with self.store.connect() as db:
                raw_rows = [(k, json.loads(d)) for k, d in db.execute('SELECT key,data FROM b04_inputs ORDER BY rowid DESC')]
                meta = set_meta(db, input_rows=[data for _, data in raw_rows])
            summary_only = isinstance(b, dict) and b.get('view') == 'summary'
            listed = []
            for key, data in raw_rows:
                ps = data['prompt_set']
                set_id = ps['id']
                info = meta.get(set_id)
                if info and info['deleted']:
                    continue
                if summary_only:
                    entry = dict(key=key, set_id=set_id, version=ps.get('version'))
                else:
                    entry = dict(key=key, **data)
                if info and info['name']:
                    entry['set_name'] = info['name']
                if info and info['root'] != set_id:
                    entry['set_root'] = info['root']
                listed.append(entry)
            return listed
        if path=='b04/runs' and method=='GET':
            with self.store.connect() as db:
                raw_runs = [(rid, json.loads(d)) for rid, d in db.execute('SELECT id,data FROM b04_runs ORDER BY rowid DESC')]
                meta = set_meta(db, run_rows=raw_runs)
            return [row for _, row in raw_runs
                    if not meta.get(((row.get('input') or {}).get('prompt_set') or {}).get('id'), {}).get('deleted')]
        if path.startswith('b04/sets/') and method in ('PATCH','DELETE'):
            return self.update_set(path.removeprefix('b04/sets/'), method, b)
        if path=='b04/inputs' and method=='POST': return self.import_input(b)
        if path=='b04/runs' and method=='POST':
            if 'auto_review_of' in b:
                return self.auto_review(b, user)
            return self.run(b,user)
        raise ApiError(404,'Không tìm thấy thao tác B04.')

    def update_set(self, set_id, method, body):
        """Rename a prompt set, or hide it from every list (its snapshots stay)."""
        if not SET_ID.fullmatch(set_id):
            raise ApiError(404, 'Không tìm thấy bộ câu hỏi.')
        name = None
        if method == 'PATCH':
            name = (body or {}).get('name')
            if name is not None and not isinstance(name, str):
                raise ApiError(400, 'Tên bộ câu hỏi không hợp lệ.')
            name = ' '.join((name or '').split()) or None
            if name and len(name) > SET_NAME_LIMIT:
                raise ApiError(400, f'Tên bộ câu hỏi tối đa {SET_NAME_LIMIT} ký tự.')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            exists = db.execute('SELECT 1 FROM b04_inputs WHERE set_id=? LIMIT 1', (set_id,)).fetchone()
            if not exists or set_meta(db).get(set_id, {}).get('deleted'):
                raise ApiError(404, 'Không tìm thấy bộ câu hỏi.')
            if method == 'DELETE':
                db.execute('INSERT INTO b04_set_meta (set_id,name,deleted) VALUES (?,NULL,1) '
                           'ON CONFLICT (set_id) DO UPDATE SET deleted=1', (set_id,))
                return dict(id=set_id, deleted=True)
            db.execute('INSERT INTO b04_set_meta (set_id,name,deleted) VALUES (?,?,0) '
                       'ON CONFLICT (set_id) DO UPDATE SET name=excluded.name', (set_id, name))
        return dict(id=set_id, name=name)

    def auto_review(self, body, user):
        run_id = body.get('auto_review_of')
        if not isinstance(run_id, str) or body.get('confirm_provider') is not True:
            raise ApiError(400, 'Cần lượt lọc trùng và xác nhận dùng AI.')
        if not self.embedding_factory or not self.chat:
            raise ApiError(503, 'Chưa cấu hình đủ embedding/chat backend.')
        with self.store.connect() as db:
            raw = db.execute('SELECT data FROM b04_runs WHERE id=?', (run_id,)).fetchone()
            run = json.loads(raw[0]) if raw else None
            if not run or set_meta(db).get(run['input']['prompt_set']['id'], {}).get('deleted'):
                raise ApiError(404, 'Không tìm thấy lượt lọc trùng.')

        source = run['input']
        result = run.get('result') or {}
        # A saved human edit or a previous automatic repair must get its own review.
        if (run['status'] != 'needs_review' or run.get('origin') != 'provider'
                or source.get('origin') != 'user_supplied' or source.get('review_of')
                or source.get('manual_ids') or source.get('pair_decisions')):
            return run
        spent = source.get('refills_used', 0) + result.get('report', {}).get('generator_calls', 0)
        if spent >= MAX_REFILLS:
            return run
        if not auto_drop_ready(result):
            return run

        saved = self.review_input({'review_of': run_id, 'choices': {}}, auto_review=True)
        return self.run(dict(input_key=saved['key'], max_refills=MAX_REFILLS,
                             request_id='auto-' + run_id, confirm_provider=True), user)

    def review_input(self, body, *, auto_review=False):
        run_id, choices = body.get('review_of'), body.get('choices')
        addition = body.get('addition')
        apply_policy = body.get('apply_policy') is True
        distinct_pairs = body.get('distinct_pairs', [])
        if not isinstance(distinct_pairs, list) or len(distinct_pairs) > 36:
            raise ApiError(400, 'Danh sách cặp xác nhận không hợp lệ.')
        if not isinstance(run_id, str) or not isinstance(choices, dict) or (
                not choices and addition is None and not distinct_pairs and not apply_policy and not auto_review):
            raise ApiError(400, 'Cần lượt B04 và các thay đổi đã chọn.')
        with self.store.connect() as db:
            raw = db.execute('SELECT data FROM b04_runs WHERE id=?', (run_id,)).fetchone()
        run = json.loads(raw[0]) if raw else None
        result = run and run.get('result')
        if not result or not result.get('candidate_prompts'):
            raise ApiError(404, 'Không tìm thấy kết quả B04 để rà soát.')
        prompts = copy.deepcopy(run['input']['prompt_set'])
        brand = run['input']['brand']
        rows = {row['id']: row for row in (result.get('comparison_prompts') or []) + result['candidate_prompts']}
        if any(key not in rows or (value is not None and
               (not isinstance(value, str) or not value.strip() or len(value) > 1000))
               for key, value in choices.items()):
            raise ApiError(400, 'Câu hỏi hoặc nội dung thay thế không hợp lệ.')
        kept = {row['id'] for row in result['candidate_prompts']}
        if apply_policy:
            if run.get('config', {}).get('retained_pair_report_version') not in (6, 7, 8):
                raise ApiError(400, 'Lượt này đã dùng luồng lọc hiện tại.')
            explicitly_excluded = {row['id'] for row in run['input'].get('excluded', [])}
            kept.update(pair['dropped_id'] for round_ in result['report']['rounds'] for pair in round_['removed']
                        if pair['similarity'] < 0.9 and pair['dropped_id'] not in explicitly_excluded)

        revised = []
        for key, row in rows.items():
            if key in choices:
                text = choices[key]
                if text is not None:
                    revised.append(dict(row, text=text.strip(), mentions_brand=detects_brand(text, brand),
                                        keywords=row['keywords'] if text.strip() == row['text'] else [row['topic']]))
            elif key in kept:
                revised.append(row)
        revised_rows = {row['id']: row for row in revised}
        observed_pairs = {tuple(sorted((pair['left_id'], pair['right_id'])))
                          for review in result['report'].get('pair_reviews', [])
                          for pair in review['judgments']}
        final_pairs = result['report'].get('final_pairs') or {}
        for name in ('protected_pairs', 'review_pairs', 'semantic_decisions'):
            observed_pairs.update(tuple(sorted((pair['left_id'], pair['right_id'])))
                                  for pair in final_pairs.get(name, []))
        observed_pairs.update(tuple(sorted((pair['kept_id'], pair['dropped_id'])))
                              for round_ in result['report']['rounds'] for pair in round_['removed'])
        decisions = {}
        for decision in run['input'].get('pair_decisions', []):
            left, right = decision['left'], decision['right']
            if revised_rows.get(left['id']) == left and revised_rows.get(right['id']) == right:
                decisions[tuple(sorted((left['id'], right['id'])))] = decision
        for pair in distinct_pairs:
            if (not isinstance(pair, list) or len(pair) != 2 or any(not isinstance(i, str) for i in pair)
                    or pair[0] == pair[1] or tuple(sorted(pair)) not in observed_pairs
                    or any(i not in revised_rows or revised_rows[i] != rows[i] for i in pair)):
                raise ApiError(400, 'Chỉ xác nhận cặp đã rà và giữ nguyên nội dung cả hai câu.')
            matching = [p for review in result['report'].get('pair_reviews', []) for p in review['judgments']
                        if {p['left_id'], p['right_id']} == set(pair)]
            matching += [p for name in ('protected_pairs', 'review_pairs', 'semantic_decisions')
                         for p in final_pairs.get(name, []) if {p['left_id'], p['right_id']} == set(pair)]
            matching += [p for round_ in result['report']['rounds'] for p in round_['removed']
                         if {p['kept_id'], p['dropped_id']} == set(pair)]
            if any(p['similarity'] >= 0.9 for p in matching):
                raise ApiError(400, 'Cặp cosine từ 0,9 phải bỏ hoặc sửa một câu rồi kiểm tra lại; không thể xác nhận giữ cả hai.')
            left, right = sorted(pair)
            decisions[left, right] = dict(left=copy.deepcopy(revised_rows[left]),
                                         right=copy.deepcopy(revised_rows[right]), origin='human_review')
        decisions = list(decisions.values())
        # Only reuse judgments for unchanged rows. Explicit human decisions take precedence.
        cache = {}
        for review in result['report'].get('pair_reviews', []):
            for pair in review['judgments']:
                ids = pair['left_id'], pair['right_id']
                if all(i in revised_rows and revised_rows[i] == rows[i] for i in ids):
                    if auto_review and pair['verdict'] == 'same_answer' and pair.get('policy_revision') != 2:
                        continue  # Older same-answer judgments must be checked again by the current policy.
                    cache[ids] = copy.deepcopy(pair)
        manual_ids = [row['id'] for row in revised
                      if row['id'].startswith('manual-') and row['id'] in choices]
        if addition is not None:
            personas = {p['id'] for p in brand['attributes']['personas']}
            if (not isinstance(addition, dict) or set(addition) != {'text', 'topic', 'intent', 'persona'}
                    or not isinstance(addition['text'], str) or not 1 <= len(addition['text'].strip()) <= 1000
                    or not isinstance(addition['topic'], str) or addition['topic'] not in prompts['topics']
                    or not isinstance(addition['persona'], str) or addition['persona'] not in personas
                    or addition['intent'] not in ('informational', 'navigational', 'commercial', 'transactional')):
                raise ApiError(400, 'Chọn chủ đề, chân dung, ý định và nhập câu hỏi tối đa 1.000 ký tự.')
            text = addition['text'].strip()
            key = 'manual-' + hashlib.sha256(encode([run_id, addition]).encode()).hexdigest()[:20]
            manual_ids.append(key)
            revised.append(dict(addition, id=key, text=text, keywords=[addition['topic']],
                                mentions_brand=detects_brand(text, brand)))
        prompts['prompts'] = revised
        report = check_prompt_set(prompts, brand, prompts['topics'])
        if not report['passed'] and (not revised or plan_refill(revised, report) is None):
            raise ApiError(400, 'Tập đang rà chưa đạt quy tắc B03: ' + describe_rule_issues(report['issues']) + '.')
        excluded = [rows[key] for key in rows if key in choices and choices[key] is None]
        if auto_review:
            excluded = [row for key, row in rows.items() if key not in revised_rows]
        identity = [run_id, revised, excluded, decisions]
        if auto_review:
            identity.append('automatic_pair_review')
        revision_key = hashlib.sha256(encode(identity).encode()).hexdigest()[:32]
        prompts.update(id='prompts-' + revision_key, version=1)
        return self.import_input(dict(brand=brand, prompt_set=prompts, origin='user_supplied'),
                                 review_of=run_id, excluded=excluded, manual_ids=manual_ids,
                                 pair_decisions=decisions, reviewed_pair_cache=list(cache.values()), auto_review=auto_review,
                                 reuse_ids=[key for key in run['input'].get('reuse_ids', [])
                                            if key in revised_rows and revised_rows[key] == rows[key]],
                                 refills_used=min(MAX_REFILLS, run['input'].get('refills_used', 0) + result['report'].get('generator_calls', 0)))

    def import_input(self,b, *, review_of=None, excluded=(), manual_ids=(), pair_decisions=(), reviewed_pair_cache=(), refills_used=0, auto_review=False, reuse_ids=()):
        if 'review_of' in b:
            return self.review_input(b)
        try:
            brand,ps=b['brand'],b['prompt_set']
            validate_contract('BrandProfile',brand)
            validate_contract('PromptSet',ps,brand=brand)
            prepare_inputs(brand,ps['topics'])
            rules = check_prompt_set(ps, brand, ps['topics'])
            if not rules['passed'] and (not review_of or plan_refill(ps['prompts'], rules) is None):
                raise ValueError()
            if b.get('origin') not in ('authored_fixture','user_supplied'): raise ValueError()
        except Exception:
            raise ApiError(400,'JSON không hợp lệ B01/B03 hoặc thiếu nhãn nguồn dữ liệu.') from None
        raw_set_name = b.get('set_name')
        initial_name = None
        if raw_set_name is not None:
            if not isinstance(raw_set_name, str):
                raise ApiError(400, 'Tên bộ câu hỏi không hợp lệ.')
            initial_name = ' '.join(raw_set_name.split()) or None
            if initial_name and len(initial_name) > SET_NAME_LIMIT:
                initial_name = initial_name[:SET_NAME_LIMIT].rstrip()
        data=dict(brand=brand,prompt_set=ps,origin=b['origin'])
        if reuse_ids:
            data['reuse_ids'] = list(reuse_ids)
        if review_of:
            data['review_of'] = review_of
            if auto_review:
                data['automatic_pair_review'] = True
            if refills_used:
                data['refills_used'] = refills_used
            if pair_decisions:
                data['pair_decisions'] = list(pair_decisions)
            if reviewed_pair_cache:
                data['reviewed_pair_cache'] = list(reviewed_pair_cache)
            if manual_ids:
                data['manual_ids'] = list(manual_ids)
            if excluded:
                data['excluded'] = [{'id': row['id'], 'text': row['text']} for row in excluded]
            if not rules['passed']:
                data['review_issues'] = rules['issues']
        key=hashlib.sha256(encode(data).encode()).hexdigest()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT key,data FROM b04_inputs WHERE set_id=? AND version=?',(ps['id'],ps['version'])).fetchone()
            if old:
                if json.loads(old[1])!=data: raise ApiError(409,'ID/version đã có dữ liệu khác; không ghi đè.')
                if initial_name:
                    db.execute('INSERT INTO b04_set_meta (set_id,name,deleted) VALUES (?,?,0) '
                               'ON CONFLICT (set_id) DO UPDATE SET name=COALESCE(b04_set_meta.name, excluded.name)',
                               (ps['id'], initial_name))
                out = dict(key=old[0],**data)
                if initial_name:
                    out['set_name'] = initial_name
                return out
            # A BrandProfile version cannot silently acquire different content either.
            for (raw,) in db.execute('SELECT data FROM b04_inputs'):
                other=json.loads(raw)['brand']
                if (other['id'],other['version'])==(brand['id'],brand['version']) and other!=brand:
                    raise ApiError(409,'BrandProfile ID/version đã có nội dung khác.')
            inserted = db.execute(
                'INSERT INTO b04_inputs (key,set_id,version,data) VALUES (?,?,?,?) ON CONFLICT DO NOTHING',
                (key, ps['id'], ps['version'], encode(data)),
            )
            if not inserted.rowcount:
                raise ApiError(409, 'Phiên bản đã được lưu; tải lại danh sách.')
            if initial_name:
                db.execute('INSERT INTO b04_set_meta (set_id,name,deleted) VALUES (?,?,0) '
                           'ON CONFLICT (set_id) DO UPDATE SET name=COALESCE(b04_set_meta.name, excluded.name)',
                           (ps['id'], initial_name))
        out = dict(key=key,**data)
        if initial_name:
            out['set_name'] = initial_name
        return out

    def interrupt(self, token):
        """Close the pending run of a job whose server stopped, so the set can be filtered again."""
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            for run_id, raw in list(db.execute("SELECT id,data FROM b04_runs WHERE token=? AND status='pending'", (token,))):
                run = dict(json.loads(raw), status='failed', error=dict(code='worker_interrupted'))
                db.execute("UPDATE b04_runs SET status='failed',data=? WHERE id=?", (encode(run), run_id))

    def run(self,b,user,*,fresh=False):
        """`fresh` is set by the generation job only, never read from the request: its questions were
        written a moment ago, so a repeated one is replaced instead of waiting for the user to choose."""
        budget=b.get('max_refills',0)
        token=b.get('request_id','')
        if (type(budget) is not int or not 0<=budget<=MAX_REFILLS or not isinstance(token,str)
            or not re.fullmatch(r'[A-Za-z0-9-]{8,80}',token) or b.get('confirm_provider') is not True):
            raise ApiError(400,'Cần xác nhận chạy provider, request_id và giới hạn 0-3.')
        if b.get('refill_policy') not in (None, 'automatic'):
            raise ApiError(400, 'Chính sách bổ sung không hợp lệ.')
        if b.get('workflow_revision') not in (None, self.config()['workflow_revision']):
            raise ApiError(409, 'Giao diện khác phiên bản backend. Tải lại trang trước khi chạy.')
        if b.get('refill_policy') == 'automatic':
            budget = MAX_REFILLS
        if not self.embedding_factory or (budget and not self.chat):
            raise ApiError(503,'Chưa cấu hình đủ embedding/chat backend.')
        key=b.get('input_key')
        if not isinstance(key,str): raise ApiError(400,'Chọn phiên bản đầu vào.')
        resume_id = b.get('resume_of')
        if resume_id is not None and not isinstance(resume_id, str):
            raise ApiError(400, 'Lượt cần tiếp tục không hợp lệ.')
        fingerprint=hashlib.sha256(encode([key,budget,self.config()] + ([resume_id] if resume_id else [])).encode()).hexdigest()
        resume_checkpoint, pair_cache_seed = None, []
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if resume_id:
                resume_owner = db.execute('SELECT owner FROM b04_runs WHERE id=?', (resume_id,)).fetchone()
                if not resume_owner or resume_owner[0] != user['username']:
                    raise ApiError(403, 'Chỉ người chạy lượt gốc được tiếp tục lượt rà cặp.')
            prior=db.execute('SELECT fingerprint,data FROM b04_runs WHERE owner=? AND token=?',(user['username'],token)).fetchone()
            if prior:
                if prior[0].split(':', 1)[0] != fingerprint:
                    raise ApiError(409,'request_id đã dùng cho yêu cầu khác.')
                return json.loads(prior[1])
            old = db.execute(
                'SELECT data FROM b04_runs WHERE fingerprint=? OR fingerprint LIKE ? ORDER BY rowid DESC LIMIT 1',
                (fingerprint, fingerprint + ':%'),
            ).fetchone()
            if old:
                previous = json.loads(old[0])
                issues = (previous.get('result') or {}).get('report', {}).get('issues', [])
                cut = (previous.get('error') or {}).get('code') == 'worker_interrupted'
                if previous['status'] != 'failed' or not (cut or any(i['code'] == 'embedding_failed' for i in issues)):
                    return previous
                # A new click may retry an embedding failure. Replaying the same token
                # still returns its original run and pending attempts still coalesce.
                fingerprint += ':' + hashlib.sha256(encode([user['username'], token]).encode()).hexdigest()
            raw=db.execute('SELECT data FROM b04_inputs WHERE key=?',(key,)).fetchone()
            if not raw: raise ApiError(404,'Không tìm thấy phiên bản đầu vào.')
            source=json.loads(raw[0])
            budget = min(budget, MAX_REFILLS - source.get('refills_used', 0))
            if resume_id:
                prior_run = db.execute('SELECT owner,data FROM b04_runs WHERE id=?', (resume_id,)).fetchone()
                previous = json.loads(prior_run[1]) if prior_run else None
                resume_config = dict(previous.get('config', {})) if previous else {}
                if resume_config.get('retained_pair_report_version') in (6, 7, 8):
                    prior_report = (previous.get('result') or {}).get('report', {})
                    prior_reviews = prior_report.get('pair_reviews', [])
                    if prior_reviews and prior_reviews[-1]['round'] == 0:
                        resume_config.update(retained_pair_report_version=9, pair_review_threshold=0.8,
                                             semantic_duplicate_action='human_review')
                if (not previous or prior_run[0] != user['username'] or previous['input_key'] != key
                        or previous['max_refills'] != budget or resume_config != self.config()):
                    raise ApiError(409, 'Chỉ tiếp tục cùng đầu vào, model, cấu hình và người chạy.')
                prior_report = (previous.get('result') or {}).get('report', {})
                reviews = prior_report.get('pair_reviews', [])
                if (previous['status'] != 'needs_review' or not reviews
                        or reviews[-1]['status'] not in ('failed', 'unavailable')):
                    raise ApiError(400, 'Lượt này không có nhóm rà cặp thất bại để tiếp tục.')
                resume_checkpoint = prior_report.get('resume_checkpoint')
                if not resume_checkpoint and reviews[-1]['round'] != 0:
                    raise ApiError(409, 'Lượt cũ thiếu checkpoint; không thể tiếp tục an toàn.')
                pair_cache_seed = [row for review in reviews for row in review['judgments']]
            if source.get('manual_ids') and (budget != 0 or not self.chat):
                raise ApiError(400, 'Câu nhập thêm cần model kiểm tra và không chạy lại bổ sung tự động.')
            run=dict(id=str(uuid4()),status='pending',input_key=key,input=source,
                     config=self.config(),max_refills=budget,result=None,output_key=None,
                     **({'resumed_from': resume_id} if resume_id else {}),
                     origin='provider',created_by=user['username'])
            db.execute('INSERT INTO b04_runs (id,owner,token,fingerprint,input_key,status,data) VALUES (?,?,?,?,?,?,?)',
                (run['id'],user['username'],token,fingerprint,key,'pending',encode(run)))
        # Release the transaction and workspace lock before calling providers.
        embedding=None
        try:
            embedding=self.embedding_factory()
            manual_ids = set(source.get('manual_ids', ()))
            rows = source['prompt_set']['prompts']
            batch = [row for row in rows if row['id'] in manual_ids]
            retained = [row for row in rows if row['id'] not in manual_ids]
            manual_review = review_candidates(source['brand'], retained, batch, self.chat) if batch else None
            nearest = []
            def observe(round_index, observed, vectors):
                for row, vector in zip(observed, vectors):
                    if row['id'] in manual_ids:
                        nearest.extend(sorted([
                            dict(id=other['id'], text=other['text'], similarity=cosine(vector, other_vector))
                            for other, other_vector in zip(observed, vectors) if other['id'] not in manual_ids
                        ], key=lambda item: -item['similarity'])[:3])
            result=deduplicate_prompt_set(source['prompt_set'],source['brand'],embedding,
                embedding_model=embedding.model,generation_client=self.chat,
                review_client=self.chat if not manual_review or manual_review['status'] == 'accepted' else None,
                max_refills=budget,
                excluded_prompts=source.get('excluded', ()), refill_reserve=0 if source.get('reuse_ids') else 2,
                pair_observer=observe, reuse_ids=source.get('reuse_ids', ()),
                resume_checkpoint=resume_checkpoint,
                pair_cache_seed=pair_cache_seed or source.get('reviewed_pair_cache', ()),
                pair_decisions=source.get('pair_decisions', ()),
                replace_repeats=(fresh or source.get('automatic_pair_review', False)) and not manual_ids,
                replace_uncertain=fresh and not source.get('reuse_ids'),
                rescue_refill=fresh and not (manual_ids or source.get('reuse_ids')))
            if manual_review:
                accepted = (manual_review['status'] == 'accepted' and not manual_review['error']
                            and manual_ids.issubset(result['report']['kept_ids']))
                result['report']['manual_check'] = dict(accepted=accepted, nearest=nearest, **manual_review)
                result['report']['review_calls'] += manual_review['calls']
                if not accepted:
                    result.update(status='needs_review' if manual_review['status'] == 'needs_review' else 'not_passed',
                                  prompt_set=None, candidate_prompts=copy.deepcopy(retained))
                    result['report']['kept_ids'] = [row['id'] for row in retained]
                    restored = dict(source['prompt_set'], prompts=retained)
                    result['report']['rules'] = check_prompt_set(restored, source['brand'], restored['topics'])
                    result['report']['issues'].append(dict(code='manual_candidate_not_accepted', path='/addition'))
            run.update(status=result['status'],result=result,
                       embedding_requests=copy.deepcopy(getattr(embedding,'requests',[])),
                       origin='fixture' if getattr(embedding,'origin',None)=='fixture' else 'provider')
        except Exception as error:
            # Keep the cause for diagnosis; the class name carries no provider text or secrets.
            LOGGER.exception('B04 run %s failed', run.get('id'))
            run.update(status='failed',error={'code':'b04_execution_failed','exception':type(error).__name__})
        finally:
            if embedding is not None and hasattr(embedding,'close'): embedding.close()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if run['status']=='passed':
                ps=run['result']['prompt_set']
                data=dict(brand=source['brand'],prompt_set=ps,origin=run['origin'])
                used = source.get('refills_used', 0) + result['report'].get('generator_calls', 0)
                if used:
                    data['refills_used'] = min(MAX_REFILLS, used)
                if source.get('review_of'):
                    data['review_of'] = source['review_of']
                if source.get('pair_decisions'):
                    data['pair_decisions'] = source['pair_decisions']
                output_key=hashlib.sha256(encode(data).encode()).hexdigest()
                inserted = db.execute(
                    'INSERT INTO b04_inputs (key,set_id,version,data) VALUES (?,?,?,?) ON CONFLICT DO NOTHING',
                    (output_key,ps['id'],ps['version'],encode(data)),
                )
                if inserted.rowcount:
                    run['output_key']=output_key
                else:
                    run.update(status='needs_review',error={'code':'output_version_conflict'})
                    run['result'].update(status='needs_review',prompt_set=None)
            db.execute("UPDATE b04_runs SET status=?,data=? WHERE id=? AND status='pending'",
                       (run['status'],encode(run),run['id']))
        return run
