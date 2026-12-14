"""The six UC07 cases inside the offline eval, replaying answers a model gave on 12/12/2026.

No provider is called. Retrieval, analysis, retry, cache and resume run as they are now;
only the model's words come from the recording. It measures the code, never the model.
"""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.domains.brand.evaluation.scenarios import run_uc07_answers, run_uc07_state
from backend.domains.brand.visibility import reader_paragraphs
from backend.paths import ROOT

RECORDING = ROOT / 'evals/brand/uc-07-replay.json'


def passage_key(source):
    return source['title'] + '|' + hashlib.sha256(source['quote'].encode('utf-8')).hexdigest()[:16]


def build_recording(calls):
    """Keep only what a replay needs from the saved calls of one real run."""
    rows = []
    for call in calls:
        payload = json.loads(call['user'])
        keys = {source['id']: passage_key(source) for source in payload['sources']}
        output = call['output']
        answer = reader_paragraphs(output) if 'coverage' in output else output['paragraphs']
        rows.append(dict(question=payload['question'], read=sorted(keys.values()), paragraphs=[
            dict(text=part['text'], evaluations=part['evaluations'], cited=[keys[key] for key in part['source_ids']])
            for part in answer]))
    return rows


class Replay:
    """Answers in recorded order. A question asked with and without the article keeps two queues."""
    origin, provider_label = 'fixture', 'Ghi lại'

    def __init__(self, recording, *, repeat=False):
        self.model, self.rows, self.repeat = recording['model'], list(recording['answers']), repeat
        self.missing_sources = self.calls = 0

    def json(self, system, user, schema, name, maxTokens=0, **_):
        self.calls += 1
        payload = json.loads(user)
        ids = {passage_key(source): source['id'] for source in payload['sources']}
        rows = [row for row in self.rows if row['question'] == payload['question']]
        if not rows:
            raise ValueError('Câu hỏi chưa có trong bản ghi.')
        # The recording read five passages, retrieval may read others now: take the closest set.
        row = max(rows, key=lambda item: len(set(item['read']) & set(ids)))
        if not self.repeat:
            self.rows.remove(row)
        cited = [key for part in row['paragraphs'] for key in part['cited']]
        self.missing_sources += sum(key not in ids for key in cited)
        return dict(data=dict(coverage='full', missing='', paragraphs=[dict(text=part['text'], evaluations=part['evaluations'],
            source_ids=[ids[key] for key in part['cited'] if key in ids]) for part in row['paragraphs']]), usage={})


def evaluate_visibility_replay(scratch):
    recording = json.loads(RECORDING.read_text(encoding='utf-8'))
    # Scenario files are named relative to the project, so the folder has to be inside it.
    with TemporaryDirectory(dir=scratch, prefix='uc07-replay-') as directory:
        folder = Path(directory).resolve()
        client = Replay(recording)
        records = run_uc07_answers(client, folder, mini_web=True)
        records.append(run_uc07_state(client, folder, mini_web=True))
        # The recorded 429 run kept eleven saved answers and asked again for one.
        records.append(run_uc07_state(Replay(recording, repeat=True), folder, mini_web=True, faults=True,
                                      reuse_cache_from=folder / 'uc07-restart-halfway.sqlite3'))
        cases = [dict(id=row['case_id'], passed=all(row['checks'].values()), checks=row['checks']) for row in records]
    return dict(mode='replay-of-recorded-answers', note=recording['note'], model=recording['model'], recordedAt=recording['recorded_at'],
                providerCalls=0, citedPassagesNotRetrieved=client.missing_sources,
                passed=sum(case['passed'] for case in cases), total=len(cases), cases=cases)
