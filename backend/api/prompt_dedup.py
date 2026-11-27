"""B04 workspace boundary: authenticated callers, immutable snapshots, idempotent runs."""
import copy
import hashlib
import json
import re
from uuid import uuid4
from .errors import ApiError
from ..contracts.brand_visibility import validate_contract
from ..domains.brand.prompt_generation import prepare_inputs, check_prompt_set, detects_brand
from ..domains.brand.semantic_dedup import deduplicate_prompt_set
from ..domains.brand.prompt_refill import plan_refill
from ..embedding_provider import MODEL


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
            ''')

    def config(self):
        return dict(configured=bool(self.embedding_factory),chat_configured=bool(self.chat),
            embedding_model=MODEL,chat_model=getattr(self.chat,'model',None),threshold=0.9,
            max_refills=2,max_generation_calls=2,max_review_calls=2,
            review_tokens_per_call=4000,generation_tokens_per_call=12000,
            embedding_timeout_seconds=60,chat_timeout_seconds=dict(connect=120,read=getattr(self.chat,'read_timeout',120),write=120,pool=120),
            embedding_retries=0,chat_retry=dict(max_retries=2,statuses=[429,502,503,504],backoff_seconds=[1,2]),
            review='model_assisted_not_certification', retained_pair_report_version=2, refill_id_policy_version=1)

    def dispatch(self,path,method,b,user):
        if not user:
            raise ApiError(401,'Vui lòng đăng nhập.')
        if method=='POST' and user['role'] not in ('writer','admin','owner'):
            raise ApiError(403,'Chỉ writer/admin được nhập và chạy B04.')
        if path=='b04/config' and method=='GET': return self.config()
        if path=='b04/inputs' and method=='GET':
            with self.store.connect() as db:
                return [dict(key=k,**json.loads(d)) for k,d in db.execute('SELECT key,data FROM b04_inputs ORDER BY rowid DESC')]
        if path=='b04/runs' and method=='GET':
            with self.store.connect() as db:
                return [json.loads(d) for (d,) in db.execute('SELECT data FROM b04_runs ORDER BY rowid DESC')]
        if path=='b04/inputs' and method=='POST': return self.import_input(b)
        if path=='b04/runs' and method=='POST': return self.run(b,user)
        raise ApiError(404,'Không tìm thấy thao tác B04.')

    def review_input(self, body):
        run_id, choices = body.get('review_of'), body.get('choices')
        if not isinstance(run_id, str) or not isinstance(choices, dict) or not choices:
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
        revised = []
        for key, row in rows.items():
            if key in choices:
                text = choices[key]
                if text is not None:
                    revised.append(dict(row, text=text.strip(), mentions_brand=detects_brand(text, brand),
                                        keywords=row['keywords'] if text.strip() == row['text'] else [row['topic']]))
            elif key in kept:
                revised.append(row)
        prompts['prompts'] = revised
        report = check_prompt_set(prompts, brand, prompts['topics'])
        if not report['passed'] and (not revised or plan_refill(revised, report) is None):
            codes = ', '.join(dict.fromkeys(issue['code'] for issue in report['issues']))
            raise ApiError(400, 'Tập đang rà chưa đạt quy tắc B03: ' + codes)
        excluded = [rows[key] for key in rows if key in choices and choices[key] is None]
        revision_key = hashlib.sha256(encode([run_id, revised, excluded]).encode()).hexdigest()[:32]
        prompts.update(id='prompts-' + revision_key, version=1)
        return self.import_input(dict(brand=brand, prompt_set=prompts, origin='user_supplied'),
                                 review_of=run_id, excluded=excluded)

    def import_input(self,b, *, review_of=None, excluded=()):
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
        data=dict(brand=brand,prompt_set=ps,origin=b['origin'])
        if review_of:
            data['review_of'] = review_of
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
                return dict(key=old[0],**data)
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
        return dict(key=key,**data)

    def run(self,b,user):
        budget=b.get('max_refills',0)
        token=b.get('request_id','')
        if (type(budget) is not int or not 0<=budget<=2 or not isinstance(token,str)
            or not re.fullmatch(r'[A-Za-z0-9-]{8,80}',token) or b.get('confirm_provider') is not True):
            raise ApiError(400,'Cần xác nhận chạy provider, request_id và giới hạn 0–2.')
        if not self.embedding_factory or (budget and not self.chat):
            raise ApiError(503,'Chưa cấu hình đủ embedding/chat backend.')
        key=b.get('input_key')
        if not isinstance(key,str): raise ApiError(400,'Chọn phiên bản đầu vào.')
        fingerprint=hashlib.sha256(encode([key,budget,self.config()]).encode()).hexdigest()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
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
                if previous['status'] != 'failed' or not any(i['code'] == 'embedding_failed' for i in issues):
                    return previous
                # A new click may retry an embedding failure. Replaying the same token
                # still returns its original run and pending attempts still coalesce.
                fingerprint += ':' + hashlib.sha256(encode([user['username'], token]).encode()).hexdigest()
            raw=db.execute('SELECT data FROM b04_inputs WHERE key=?',(key,)).fetchone()
            if not raw: raise ApiError(404,'Không tìm thấy phiên bản đầu vào.')
            source=json.loads(raw[0])
            run=dict(id=str(uuid4()),status='pending',input_key=key,input=source,
                     config=self.config(),max_refills=budget,result=None,output_key=None,
                     origin='provider',created_by=user['username'])
            db.execute('INSERT INTO b04_runs (id,owner,token,fingerprint,input_key,status,data) VALUES (?,?,?,?,?,?,?)',
                (run['id'],user['username'],token,fingerprint,key,'pending',encode(run)))
        # Release the transaction and workspace lock before calling providers.
        embedding=None
        try:
            embedding=self.embedding_factory()
            result=deduplicate_prompt_set(source['prompt_set'],source['brand'],embedding,
                embedding_model=embedding.model,generation_client=self.chat,review_client=self.chat,max_refills=budget,
                excluded_prompts=source.get('excluded', ()))
            run.update(status=result['status'],result=result,
                       embedding_requests=copy.deepcopy(getattr(embedding,'requests',[])),
                       origin='fixture' if getattr(embedding,'origin',None)=='fixture' else 'provider')
        except Exception:
            run.update(status='failed',error={'code':'b04_execution_failed'})
        finally:
            if embedding is not None and hasattr(embedding,'close'): embedding.close()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if run['status']=='passed':
                ps=run['result']['prompt_set']
                data=dict(brand=source['brand'],prompt_set=ps,origin=run['origin'])
                if source.get('review_of'):
                    data['review_of'] = source['review_of']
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
