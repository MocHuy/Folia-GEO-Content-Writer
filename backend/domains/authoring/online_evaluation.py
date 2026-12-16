"""Model-backed UC08 benchmark; answer keys are isolated from model inputs."""
import copy
import json
import re
from threading import Lock
from uuid import uuid4
from ...api.errors import ApiError
from ...paths import ROOT
from ...shared.crypto_utils import content_hash, digest, now
from ...agent.article_text import blocks
from ..knowledge.source_retrieval import snapshot
from .ai_refresh import generate_refresh

ONLINE_IDS = {'uc08-date': 'uc08-stale', 'uc08-keep': 'uc08-keep', 'uc08-scope': 'uc08-selected', 'uc08-all': 'uc08-all'}
LOGIC_CASES = {
    'uc08-link': 'Liên kết lỗi theo metadata', 'uc08-writer': 'Quyền gửi và duyệt của writer',
    'uc08-approve': 'Duyệt và lưu phiên bản', 'uc08-reject': 'Từ chối, giữ bài',
    'uc08-conflict': 'Chặn đề xuất lỗi thời', 'uc08-invalid': 'Chặn đầu ra giả lập sai cấu trúc',
    'uc08-no-evidence': 'Chặn khi thiếu bằng chứng', 'uc08-source-approve': 'Duyệt snapshot nguồn mới',
    'uc08-source-reject': 'Từ chối snapshot nguồn mới',
}


def automatic_logic_cases():
    # Admin evaluator only: never imported by runtime Writer/retriever.
    from ...tools.evaluations.eval_authoring import evaluate_refresh
    results = {row['id']: row for row in evaluate_refresh()['cases']}
    return [dict(id=key, title=title, mode='offline-logic', passed=bool(results[key]['passed']),
                 expected=results[key]['expected'], actual=results[key]['actual']) for key, title in LOGIC_CASES.items()]


def dataset_version(inputs, expected):
    return digest({'suite': 'uc08-hybrid-13-v1', 'inputs': inputs, 'expected': expected}, sort_keys=True)


def score_proposal(article, proposal, case, expected):
    changes = proposal['changes']
    changed = {item['location'] for item in changes}
    output = {**dict(blocks(article)), **{c['location']: c['after'] for c in changes}}
    text = '\n'.join(output.values())
    wanted = set(expected['mustChange'])
    checks = dict(targetedChanges=wanted <= changed, preserveCorrectParts=changed <= wanted,
        scope=case['scope'] == 'all' or changed <= set(case['selected']),
        requiredFacts=all(re.search(p, text, re.I) is not None for p in expected['required']),
        removedWrongFacts=not any(re.search(p, text, re.I) for p in expected['forbidden']),
        citations=all(bool(c.get('citations')) for c in changes),
        keep=proposal['decision'] == 'keep' if not wanted else bool(changes))
    return dict(passed=all(checks.values()), checks=checks, changedLocations=sorted(changed),
        expectedLocations=sorted(wanted), detected=len(wanted & changed), expectedChanges=len(wanted), proposedChanges=len(changed))


class RefreshOnlineEvaluation:
    def __init__(self, client, store=None, report_dir=None, input_path=None, expected_path=None):
        self.client = client
        self.directory = report_dir or ROOT / '.local/refresh-online-benchmark'
        self.input_path = input_path or ROOT / 'data/runtime/uc08-evaluation-inputs.json'
        self.expected_path = expected_path or ROOT / 'evals/authoring/uc08-expected.json'
        self.lock, self.progress, self.save_error = Lock(), None, False

    def dataset(self):
        try:
            inputs = json.loads(self.input_path.read_text(encoding='utf-8'))
            expected = json.loads(self.expected_path.read_text(encoding='utf-8'))
            if inputs['version'] != expected['version'] or {c['id'] for c in inputs['cases']} != set(expected['cases']):
                raise ValueError()
            return inputs, expected
        except (OSError, ValueError, KeyError, TypeError):
            raise ApiError(503, 'Không đọc được bộ ca chuẩn UC08.') from None

    def status(self):
        inputs, expected = self.dataset()
        version = dataset_version(inputs, expected)
        with self.lock:
            paths = sorted(self.directory.glob('*.json'))
            try:
                report = json.loads(paths[-1].read_text(encoding='utf-8')) if paths else None
            except (OSError, ValueError):
                raise ApiError(503, 'Không đọc được báo cáo UC08.') from None
            return dict(progress=copy.deepcopy(self.progress), report=report, datasetVersion=version,
                staleReport=bool(report and report.get('datasetVersion') != version),
                cases=[dict(id=key,title=title,scope='logic',mode='offline-logic') for key,title in LOGIC_CASES.items()] +
                      [dict(id=ONLINE_IDS[c['id']],title=c['title'],scope=c['scope'],mode='online-model') for c in inputs['cases']],
                label=inputs['label'], source=inputs['source'],
                unavailable=None if self.client else 'Chưa cấu hình model trên máy chủ.',
                error='Không lưu được báo cáo vừa chạy.' if self.save_error else None)

    def reserve(self, body, actor):
        if not isinstance(body, dict) or body:
            raise ApiError(400, 'Bộ ca cố định không nhận bài hoặc đáp án từ trình duyệt.')
        inputs, expected = self.dataset()
        with self.lock:
            if self.progress:
                raise ApiError(409, 'Một lượt đánh giá UC08 đang chạy.')
            if not self.client:
                raise ApiError(503, 'Chưa cấu hình model trên máy chủ.')
            run = dict(id=uuid4().hex, actor=actor, startedAt=now(), inputs=inputs, expected=expected)
            self.progress = dict(id=run['id'], completed=0, total=13, stage='Kiểm tra logic tự động')
            self.save_error = False
            return run

    def run(self, run):
        inputs, expected = run['inputs'], run['expected']
        report = dict(id=run['id'], actor=run['actor'], startedAt=run['startedAt'], model=self.client.model,
            mode='hybrid-logic-model', reviewStatus=expected['reviewStatus'],
            datasetVersion=dataset_version(inputs, expected), source=inputs['source'], cases=[], total=13)
        try:
            try:
                report['cases'] = automatic_logic_cases()
            except Exception:
                report['cases'] = [dict(id=k,title=v,mode='offline-logic',passed=False,error='Không hoàn tất kiểm logic.') for k,v in LOGIC_CASES.items()]
            with self.lock:
                self.progress['completed'] = len(report['cases'])
            source = snapshot(inputs['source'])
            for case in inputs['cases']:
                with self.lock:
                    self.progress.update(stage=case['title'])
                article = dict(id=case['id'], status='published', contentVersion=1, title='Lịch sử WHO', excerpt='Thông tin lịch sử WHO cần đối chiếu.',
                    content=[dict(heading='Thông tin lịch sử', paragraphs=case['paragraphs'])], sourceIds=[source['id']], citations=[], versions=[])
                article['contentHash'] = content_hash(article)
                original = copy.deepcopy(article)
                row = dict(id=ONLINE_IDS[case['id']], title=case['title'], mode='online-model', scope=case['scope'], passed=False, input=copy.deepcopy(article))
                try:
                    # Never send run, expected or oracle fields to the runtime generator.
                    proposal = generate_refresh(article, [source], {}, self.client, scope=case['scope'], selected=case['selected'], instruction=case['instruction'])
                    row.update(score_proposal(original, proposal, case, expected['cases'][case['id']]))
                    row.update(changes=proposal['changes'], proposalDecision=proposal['decision'], modelCalls=proposal['modelCalls'])
                    row['checks']['unchangedWhilePending'] = article == original
                    row['passed'] = all(row['checks'].values())
                except Exception as error:
                    row.update(error='Không hoàn tất ca. Kiểm tra model hoặc cấu trúc đầu ra.', errorCode=getattr(error,'code',type(error).__name__))
                report['cases'].append(row)
                with self.lock:
                    self.progress['completed'] += 1
        except Exception:
            report['error'] = 'Không hoàn tất bộ ca UC08.'
        finally:
            report.update(finishedAt=now(), passed=sum(c['passed'] for c in report['cases']))
            online = [c for c in report['cases'] if c.get('mode') == 'online-model']
            logic = [c for c in report['cases'] if c.get('mode') == 'offline-logic']
            judged = [c for c in online if 'checks' in c]
            report['metrics'] = dict(completed=len(judged), failedCalls=len(online)-len(judged), onlineTotal=len(inputs['cases']),
                onlinePassed=sum(c['passed'] for c in online),logicTotal=len(LOGIC_CASES),logicPassed=sum(c['passed'] for c in logic),
                detected=sum(c['detected'] for c in judged), expectedChanges=sum(len(v['mustChange']) for v in expected['cases'].values()),
                proposedChanges=sum(c['proposedChanges'] for c in judged))
            try:
                self.directory.mkdir(parents=True, exist_ok=True)
                target = self.directory / (run['startedAt'].replace(':','-')+'-'+run['id']+'.json')
                temp = target.with_suffix('.tmp')
                temp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                temp.replace(target)
            except OSError:
                self.save_error = True
            finally:
                with self.lock:
                    self.progress = None
