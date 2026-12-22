"""The five UC01 cases inside the offline eval, replaying one real run, plus one
injected fault: every question reads like the others, so no set may be saved.

No provider is called. Brief checks, planning, rules, repairs and dedup run as they are now; only the
model's words come from the recording. It measures the code, never the model.

Embedding vectors were not saved, only the cosine of each pair the run looked at. Vectors are rebuilt to
give those cosines, and OTHER_PAIRS for every pair the run did not list, which is below the review line.

A recording made from 20/12/2026 on also holds fingerprints of the instructions, the schema, the review policy and
the model of each call, so a replay says which of them changed since. The kept recording, made on 22/12/2026, has them.
A call recorded without them is counted as "unverified", never as matching.

Rebuild the recording: python -m backend.tools.evaluations.eval_uc01_replay <run> <intent.json>
"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from backend.domains.brand.evaluation.acceptance import GOLD, read_json, score
from backend.domains.brand.evaluation.scenarios import uc01_case, uc01_run_order
from backend.domains.brand.prompt_diversity import PLAN_COUNTS
from backend.domains.brand.prompt_intent import INTENT_POLICY
from backend.domains.brand.prompt_pair_review import MAX_PAIRS, PAIR_THRESHOLD
from backend.domains.brand.semantic_dedup import MAX_REFILLS
from backend.paths import ROOT

RECORDING = ROOT / 'evals/brand/uc-01-replay.json'
# Every pair at 0.8 or more is listed, so all that is known of the others is that they are lower. The value sits just
# under the line because one far below it leaves no vectors for a narrow brief, whose questions are all close
# (22/12/2026, 22 listed pairs: no vectors exist with 0.6 or 0.72, they do from 0.75).
OTHER_PAIRS = 0.78
NEAR_COPIES = 0.95
DIMENSION = 128  # more than the questions of any round, and the same in every round
BRAND_ID = re.compile(r'brand-[0-9a-f]{32}')  # drawn at random for every profile


def text_key(text):
    """The same request or question gives the same key, whatever profile id it carries."""
    text = BRAND_ID.sub('brand-id', text)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]


def schema_key(schema):
    """The order of keys in a schema means nothing to the model; the order of a list may."""
    return text_key(json.dumps(schema, sort_keys=True, ensure_ascii=False))


def policy_key():
    """The limits of code around the model: they change what a run does without changing any request."""
    return text_key(json.dumps(dict(pair_threshold=PAIR_THRESHOLD, max_refills=MAX_REFILLS, max_pairs=MAX_PAIRS, plan=PLAN_COUNTS,
                                    intent_policy=INTENT_POLICY), sort_keys=True, ensure_ascii=False))


MATCHES = ('exact', 'system', 'schema', 'model', 'fallback', 'unverified')


class ReplayModel:
    """Same request, same answer. Each call is counted once in matches: exact, or the first part that differs from the
    recorded call (system, schema, model), fallback when its user message is another one, unverified when the recording
    holds no fingerprint to compare. A request the code now words differently takes the next answer of its kind.

    A stubborn model has nothing new to say: when its answers of a kind run out it gives the last one again."""
    origin, provider_label = 'fixture', 'Ghi lại'

    def __init__(self, model, calls, *, stubborn=False):
        self.model, self.calls, self.stubborn, self.last = model, list(calls), stubborn, {}
        self.matches, self.lock = dict.fromkeys(MATCHES, 0), Lock()  # question reviews run in two threads

    @property
    def reworded(self):
        return self.matches['fallback']

    def match(self, call, system, schema):
        if 'system' not in call or 'schema' not in call:
            return 'unverified'
        if call['system'] != text_key(system):
            return 'system'
        if call['schema'] != schema_key(schema):
            return 'schema'
        return 'exact' if call.get('model', self.model) == self.model else 'model'

    def json(self, system, user, schema, name, **_):
        with self.lock:
            waiting = [call for call in self.calls if call['name'] == name]
            if not waiting and self.stubborn and name in self.last:
                waiting = [self.last[name]]
                self.calls += waiting
            if not waiting:
                raise ValueError('Bản ghi không còn câu trả lời cho bước ' + name)
            same = [item for item in waiting if item['user'] == text_key(user)]
            # Two calls may share a user message under other instructions: take the one that matches whole, if any.
            call = next((item for item in same if self.match(item, system, schema) == 'exact'), same[0] if same else waiting[0])
            self.matches[self.match(call, system, schema) if same else 'fallback'] += 1
            self.calls.remove(call)
            self.last[name] = call
        output = json.dumps(call['output'])
        if '"brand-id"' in output:
            output = output.replace('"brand-id"', json.dumps(BRAND_ID.search(json.dumps(schema) + user).group()))
        return dict(data=json.loads(output), usage={})


class ReplayVectors:
    origin = 'fixture'
    model = dict(provider='replay', name='recorded-cosines', revision=None)

    def __init__(self, pairs, other_pairs=OTHER_PAIRS):
        self.cosines = {frozenset(pair['texts']): (pair['cosine'], pair.get('since', 0)) for pair in pairs}
        self.other_pairs, self.calls = other_pairs, 0

    def embed(self, texts):
        """Cholesky rows of the cosine table: the dot product of two rows is their recorded cosine."""
        keys = [text_key(text) for text in texts]
        rows = []
        for i, key in enumerate(keys):
            row = []
            for j in range(i):
                target, since = self.cosines.get(frozenset((key, keys[j])), (self.other_pairs, 0))
                if self.calls < since:
                    target = self.other_pairs
                row.append((target - math.fsum(a * b for a, b in zip(row, rows[j]))) / rows[j][j])
            rest = 1 - math.fsum(value * value for value in row)
            if rest <= 0:
                raise ValueError('Các độ giống đã ghi không dựng được thành vector.')
            rows.append(row + [math.sqrt(rest)])
        self.calls += 1
        return dict(vectors=[row + [0.0] * (DIMENSION - len(row)) for row in rows], model=self.model, usage=None)


def recorded_pairs(artifact, sent=()):
    """First cosine seen for each pair; a later round embeds again and moves the last digits.

    sent lists, per pair-review call of the run, its pairs in the order sent: the nearest pair of each question,
    highest cosine first, then the other close pairs, highest first again. So a later pair may be closer than an
    earlier one, and only a pair with a lower cosine bounds the missing value from below (run 22/12/2026, p08 and p23).
    A pair sent there can lack a decision, when one of its questions was dropped by another pair in the
    same round (UC01 injection run, 18/12/2026: p19 and p23). It gets a cosine between its neighbours,
    so the replay sends the same pairs in the same order; the value itself was never saved.

    since is the embedding call that first listed the pair. The provider moves the last digits from one call to the next,
    so a pair can be under the review line in one round and over it in a later one (run 22/12/2026, p19 and p22).
    """
    found, since, embedded = {}, {}, 0
    for attempt in artifact.get('dedup_attempts', []):
        result = attempt['result']
        report = result['report']
        texts = {row['id']: row['text'] for row in artifact['generation']['prompt_set']['prompts']}
        for review in report['reviews']:
            texts.update({row['id']: row['text'] for row in review['candidates']})
        for round_ in report['rounds']:
            removed = [(item['kept_id'], item['dropped_id'], item['similarity']) for item in round_['removed']]
            reviewed = [(item['left_id'], item['right_id'], item['similarity'])
                        for item in round_['pairs'].get('semantic_decisions', [])]
            for left, right, cosine in removed + reviewed:
                key = tuple(sorted((text_key(texts[left]), text_key(texts[right]))))
                found.setdefault(key, cosine)
                since.setdefault(key, embedded)
            embedded += 1
    for pairs in sent:
        for index, key in enumerate(pairs):
            if key not in found:
                above = next((found[other] for other in reversed(pairs[:index]) if other in found), None)
                below = next((found[other] for other in pairs[index + 1:]
                              if other in found and (above is None or found[other] < above)), PAIR_THRESHOLD)
                found[key] = (above + below) / 2 if above is not None else min(below + 0.005, (below + 1) / 2)
    return [dict(texts=list(key), cosine=value, **({'since': since[key]} if since.get(key) else {})) for key, value in found.items()]


def saved_calls(folder):
    rows = []
    for path in sorted((Path(folder) / 'calls').glob('call-*.json')):
        call = read_json(path)
        sent = json.loads(call['user']).get('pairs', []) if call['name'] == 'prompt_pair_review' else []
        # Fingerprints come from the saved request itself; a call saved without one stays without it.
        asked = {**({'system': text_key(call['system'])} if call.get('system') else {}), **({'schema': schema_key(call['schema'])} if call.get('schema') else {}),
                 **({'model': call['model']} if call.get('model') else {})}
        rows.append(dict(name=call['name'], user=text_key(call['user']), **asked,
                         reviewed=[tuple(sorted((text_key(pair['left']['text']), text_key(pair['right']['text'])))) for pair in sent],
                         output=json.loads(BRAND_ID.sub('brand-id', json.dumps(call['output']))),
                         # A routing repair carries the previous answer; only a first routing opens a case.
                         opens_case=call['name'] == 'brand_brief_routing' and 'previous_assignments' not in json.loads(call['user']),
                         started_at=call.get('started_at')))
    return rows


def build_recording(run, intents):
    """Each case starts with the call that sorts its brief into lines."""
    run = Path(run)
    groups, every_call = [], saved_calls(run)
    started = min((call.pop('started_at') or math.inf for call in every_call), default=math.inf)
    reviewed = []
    for call in every_call:
        if call.pop('opens_case'):
            groups.append([])
            reviewed.append([])
        sent = call.pop('reviewed')
        if groups:
            groups[-1].append(call)
            if sent:
                reviewed[-1].append(sent)
    plan = uc01_run_order([case for case in read_json(GOLD / 'acceptance-scenarios.json')['scenarios'] if case['uc'] == 'uc01'])
    if len(groups) != len(plan):
        raise ValueError('Lượt chạy không đủ năm ca.')
    cases = []
    for case, calls, sent in zip(plan, groups, reviewed):
        artifact = read_json(run / f"uc01-{case['id']}.json")
        cases.append(dict(id=case['id'], calls=calls, cosines=recorded_pairs(artifact, sent)))
    intent = read_json(intents)
    return dict(model=artifact['model'], policy=policy_key(), recorded_at=datetime.fromtimestamp(started, timezone.utc).date().isoformat(),
                note='Câu trả lời thật của model, ghi lại để chạy lại mã nguồn. Không đo chất lượng model. '
                     'Vector embedding dựng lại từ độ giống đã lưu của các cặp câu.',
                cases=cases, intents={key: intent[key] for key in ('measurement_kind', 'dataset_sha256', 'records')})


def replay(case, recorded, model, folder, vectors=None, **options):
    client = ReplayModel(model, recorded['calls'], **options)
    uc01_case(case, client, vectors or ReplayVectors(recorded['cosines']), folder)
    return read_json(folder / f"uc01-{case['id']}.json"), client.matches


def evaluate_uc01_replay(scratch):
    recording = read_json(RECORDING)
    plans = {case['id']: case for case in read_json(GOLD / 'acceptance-scenarios.json')['scenarios'] if case['uc'] == 'uc01'}
    cases, matches = [], Counter(dict.fromkeys(MATCHES, 0))
    # Scenario files are named relative to the project, so the folder has to be inside it.
    with TemporaryDirectory(dir=scratch, prefix='uc01-replay-') as directory:
        folder = Path(directory).resolve()
        for recorded in recording['cases']:
            artifact, changed = replay(plans[recorded['id']], recorded, recording['model'], folder)
            matches.update(changed)
            cases.append(dict(id=recorded['id'], passed=all(artifact['checks'].values()), checks=artifact['checks'],
                              **({'error': artifact['error_code']} if 'error_code' in artifact else {})))
        # The injected fault. The narrow brief is the one whose run asked for more questions.
        recorded = next(case for case in recording['cases'] if case['id'] == 'narrow-industry')
        (folder / 'fault').mkdir()
        artifact, _ = replay(plans[recorded['id']], recorded, recording['model'], folder / 'fault',
                             vectors=ReplayVectors([], NEAR_COPIES), stubborn=True)
        dedup = artifact['dedup']
        checks = dict(stopsAfterTheLastRefill=dedup['report']['generator_calls'] == MAX_REFILLS,
                      saysWhatIsWrong=bool(dedup['report']['issues']),
                      savesNoQuestions=dedup['status'] != 'passed' and dedup['prompt_set'] is None)
        cases.append(dict(id='near-copies-are-not-saved', passed=all(checks.values()), checks=checks, injected=True))
    intent = score(read_json(GOLD / 'uc-01-intents.json'), 'intent', recording['intents'])['metrics']['intent']
    return dict(mode='replay-of-recorded-answers', note=recording['note'], model=recording['model'],
                recordedAt=recording['recorded_at'], providerCalls=0, rewordedRequests=matches['fallback'], requestMatches=dict(matches),
                policyChanged=recording['policy'] != policy_key() if 'policy' in recording else None,
                cosineOfUnlistedPairs=OTHER_PAIRS, cosineReviewedFrom=PAIR_THRESHOLD,
                recordedIntents=dict(intent, threshold=0.8), passed=sum(case['passed'] for case in cases),
                total=len(cases), cases=cases)


if __name__ == '__main__':
    RECORDING.write_text(json.dumps(build_recording(*sys.argv[1:3]), ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
