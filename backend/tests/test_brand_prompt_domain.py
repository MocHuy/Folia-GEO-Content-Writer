"""B03/B04 integration uses authored clients and synthetic vectors, never a model."""
import copy
import importlib

import pytest

from backend.domains.brand.prompt_generation import generate_prompts, check_prompt_set
from backend.domains.brand.semantic_dedup import deduplicate_prompt_set
from backend.prompt_generation_demo import demo_brand, DemoPromptClient, TOPICS
from backend.semantic_dedup_demo import FixtureReview
from backend.tests.test_semantic_dedup import Vectors, Generator, MODEL


@pytest.mark.parametrize('name', [
    'prompt_generation', 'semantic_dedup', 'prompt_refill', 'prompt_review',
])
def test_legacy_import_shares_domain_module_and_globals(name, monkeypatch):
    legacy = importlib.import_module('backend.' + name)
    domain = importlib.import_module('backend.domains.brand.' + name)
    assert legacy is domain
    sentinel = object()
    monkeypatch.setattr(legacy, 'SYSTEM' if name != 'semantic_dedup' else 'THRESHOLD', sentinel)
    assert getattr(domain, 'SYSTEM' if name != 'semantic_dedup' else 'THRESHOLD') is sentinel


@pytest.mark.parametrize('case,refills,embedding_calls,status', [
    ('valid', 0, 1, 'passed'),
    ('refill', 1, 2, 'passed'),
    ('exhausted', 2, 3, 'not_passed'),
])
def test_generate_validate_dedup_refill_pipeline(case, refills, embedding_calls, status):
    brand = demo_brand()
    before_brand = copy.deepcopy(brand)
    generated = generate_prompts(brand, TOPICS, DemoPromptClient(), max_repairs=0)
    initial = generated['prompt_set']
    before = copy.deepcopy(initial)
    assert generated['origin'] == 'fixture'
    assert generated['attempts'] == 1
    assert len(initial['prompts']) == 30
    assert check_prompt_set(initial, brand, TOPICS)['passed']

    class SyntheticVectors(Vectors):
        def embed(self, texts):
            # Force every refill to collide again only in the exhausted case.
            if case == 'exhausted':
                for text in texts:
                    if '(fixture-refill' in text:
                        self.collisions[text] = initial['prompts'][0]['text']
            return super().embed(texts)

    collisions = {} if case == 'valid' else {
        initial['prompts'][13]['text']: initial['prompts'][12]['text'],
    }
    embedding, generator = SyntheticVectors(collisions), Generator()
    result = deduplicate_prompt_set(
        initial, brand, embedding, embedding_model=MODEL,
        generation_client=generator, review_client=FixtureReview(), max_refills=2,
    )
    assert result['status'] == status
    assert result['report']['generator_calls'] == len(generator.calls) == refills
    assert result['report']['review_calls'] == refills
    assert result['report']['embedding_calls'] == len(embedding.calls) == embedding_calls
    assert initial == before and brand == before_brand
    if case != 'valid':
        assert result['report']['rounds'][0]['removed'] == [
            dict(kept_id='p13', dropped_id='p14', similarity=1.0),
        ]
        # Drop the later row and preserve the original order and IDs of survivors.
        kept = [p['id'] for p in initial['prompts'] if p['id'] != 'p14']
        assert result['report']['rounds'][0]['kept_ids'] == kept
    if status == 'passed':
        final = result['prompt_set']
        assert final['id'] == initial['id']
        assert final['version'] == initial['version'] + 1
        rules = check_prompt_set(final, brand, TOPICS)
        assert rules['passed'] and rules['total'] >= 30
        assert all(ratio >= .15 for ratio in rules['intent_ratios'].values())
        assert rules['brand_mention_ratio'] <= .1
        assert all(not p['mentions_brand'] or p['intent'] == 'navigational'
                   for p in final['prompts'])
        assert result['report']['final_pairs']['all_pairs_below_threshold']
        assert result['report']['final_pairs']['max_similarity'] < .9
    else:
        assert result['prompt_set'] is None
        assert result['report']['rules']['total'] == 29
        assert any(issue['code'] == 'refill_limit_exhausted'
                   for issue in result['report']['issues'])
