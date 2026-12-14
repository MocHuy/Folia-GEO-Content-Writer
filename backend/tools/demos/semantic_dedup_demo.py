"""Exact-input synthetic-vector demonstration, not real semantic measurements."""
import json
import copy
from pathlib import Path

from backend.domains.brand.semantic_dedup import deduplicate_prompt_set
from backend.domains.brand.prompt_generation import prepare_inputs

MODEL = dict(provider='fixture', name='synthetic-orthogonal-fixture', revision='mechanism-only-v1')


class FixtureReview:
    """Written judgments for mechanism demo only; not language assessment."""
    origin = 'fixture'

    def json(self, **kwargs):
        from backend.domains.brand.prompt_review import CRITERIA
        if kwargs['name'] == 'prompt_pair_review':
            pairs = json.loads(kwargs['user'])['pairs']
            return dict(data={'judgments': [dict(pair_id=p['pair_id'], verdict='different_answers',
                reason='Nhãn mô phỏng kiểm thử cơ chế.') for p in pairs]}, usage=None)
        rows = json.loads(kwargs['user'])['candidates']
        return dict(data={'judgments':[dict(id=p['id'], observed_intent=p['intent'], **{k:'pass' for k in CRITERIA}) for p in rows]},usage=None)


class MechanismVectors:
    origin = 'fixture'

    def __init__(self, expected_texts, force_pair):
        self.expected_texts, self.force_pair = expected_texts, force_pair

    def embed(self, texts):
        if texts != self.expected_texts:
            raise ValueError('Fixture supports only its exact labelled input.')
        vectors = []
        for index in range(len(texts)):
            vector = [0.0] * len(texts)
            vector[0 if self.force_pair and index == 1 else index] = 1.0
            vectors.append(vector)
        return dict(model=MODEL.copy(), vectors=vectors, usage=None)


class DemoRefillClient:
    """Authored batch for the exact demo, not a provider or arbitrary generator."""
    origin = 'fixture'

    def __init__(self, initial, brand):
        self.initial, self.brand = initial, brand
        self.kept = initial['prompts'][:1] + initial['prompts'][2:]
        self.batch = [copy.deepcopy(initial['prompts'][1])]
        self.batch[0]['id'] = 'supplement-p02'
        self.batch[0]['text'] = 'Làm sao chọn vị trí đặt ấm trà để pha thuận tiện tại nhà?'

    def json(self, *, user, **kwargs):
        data = json.loads(user)
        context = data
        if (data['brand_profile'] != self.initial['brand_profile'] or data['topics'] != self.initial['topics']
                or data['attributes'] != prepare_inputs(self.brand, data['topics'])
                or data.get('count') != 1 or context.get('retained_prompts') != self.kept
                or context.get('reserved_prompt_ids') != sorted(p['id'] for p in self.initial['prompts'])):
            raise ValueError('Refill fixture supports only its exact labelled input.')
        return dict(data=dict(prompts=copy.deepcopy(self.batch)), usage=None)


class RefillMechanismVectors:
    origin = 'fixture'

    def __init__(self, initial, refill):
        texts = [p['text'] for p in initial['prompts']]
        self.indices = {text:i for i,text in enumerate(texts)}
        self.indices[texts[1]] = 0  # Same forced pair as the no-refill failure demo.
        self.indices[refill.batch[0]['text']] = len(texts)
        self.dimension = len(texts) + 1
        self.expected = [texts, [p['text'] for p in refill.kept + refill.batch]]
        self.calls = 0

    def embed(self, texts):
        if self.calls >= len(self.expected) or texts != self.expected[self.calls]:
            raise ValueError('Vector fixture supports only the exact two demo batches.')
        self.calls += 1
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimension
            vector[self.indices[text]] = 1.0
            vectors.append(vector)
        return dict(model=MODEL.copy(), vectors=vectors, usage=None)


def run_demo():
    from backend.paths import ROOT
    root = ROOT
    source = json.loads((root/'data/runtime/prompt-generation-demo.json').read_text(encoding='utf-8'))
    initial = source['result']['prompt_set']
    texts = [p['text'] for p in initial['prompts']]
    cases = {name: deduplicate_prompt_set(initial, source['brand_profile'], MechanismVectors(texts, force),
                                          embedding_model=MODEL, max_refills=0)
             for name, force in [('orthogonal', False), ('forced_pair', True)]}
    refill = DemoRefillClient(initial, source['brand_profile'])
    cases['refill_success'] = deduplicate_prompt_set(initial, source['brand_profile'], RefillMechanismVectors(initial, refill),
                                                     embedding_model=MODEL, generation_client=refill, max_refills=1, review_client=FixtureReview())
    return dict(label='Fixture vector tổng hợp và client bổ sung giả: chỉ minh họa cơ chế, không chứng minh ngữ nghĩa. '
                      'Ca forced_pair ép hai vector bằng nhau; không phải kết luận hai câu trùng nghĩa.',
                origin='fixture', provider_calls=0, input_ref=dict(id=initial['id'],version=initial['version']),
                cases=cases)


if __name__ == '__main__':
    print(json.dumps(run_demo(), ensure_ascii=False, indent=2))
