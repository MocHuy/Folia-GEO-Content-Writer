"""Workflow integration tests: explicitly require B02/B03 modules."""
import json
from copy import deepcopy
import httpx
import pytest
from backend.domains.brand.brand_brief import EXTRACTION_SCHEMA, analyze_brief
from backend.tools.demos.brand_brief_demo import DEMO_BRIEF, demo_candidate as brief_candidate
from backend.domains.brand.prompt_generation import CANDIDATE_SCHEMA, generate_prompts
from backend.tools.demos.prompt_generation_demo import TOPICS, demo_brand, demo_candidate
from backend.llm.client import Client
from backend.contracts.llm_contracts import provider_request_schema
from backend.contracts.brand_visibility import TEXT, ID, HASH

def assert_no_unique_items(value):
    if isinstance(value, dict):
        assert 'uniqueItems' not in value
        for child in value.values():
            assert_no_unique_items(child)
    elif isinstance(value, list):
        for child in value:
            assert_no_unique_items(child)

def without_descriptions(value):
    if isinstance(value, dict):
        return {k: without_descriptions(v) for k, v in value.items() if k != 'description'}
    if isinstance(value, list):
        return [without_descriptions(v) for v in value]
    return value

@pytest.mark.parametrize('workflow', ['b02', 'b03'])
@pytest.mark.parametrize('duplicate', [False, True])
def test_real_workflow_wire_copy_and_original_validation(workflow, duplicate):
    original = EXTRACTION_SCHEMA if workflow == 'b02' else CANDIDATE_SCHEMA
    before = deepcopy(original)
    candidate = brief_candidate() if workflow == 'b02' else demo_candidate()
    if duplicate:
        if workflow == 'b02':
            candidate['string_list_records'][1]['value'] *= 2
        else:
            candidate['prompts'][0]['keywords'] *= 2
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        assert payload['stream'] is False
        wire = payload['response_format']['json_schema']['schema']
        calls.append(wire)
        assert_no_unique_items(wire)
        # Every other constraint (including dynamic consts) survives unchanged.
        field = 'prompts' if workflow == 'b03' else 'string_list_records'
        assert without_descriptions(wire['properties'][field]) == without_descriptions(
            provider_request_schema(original)['properties'][field])
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {
            'content': json.dumps(candidate)}}]})

    client = Client('offline-key', transport=httpx.MockTransport(handler))
    def run():
        if workflow == 'b02':
            return analyze_brief(DEMO_BRIEF, client, max_repairs=0)
        return generate_prompts(demo_brand(), TOPICS, client, max_repairs=0)

    if duplicate:
        with pytest.raises(ValueError) as error:
            run()
        assert error.value.code == 'invalid_output'
    else:
        run()
    assert len(calls) == 1
    assert original == before


@pytest.mark.parametrize('workflow', ['b02', 'b03'])
@pytest.mark.parametrize('whitespace', [' ', '\t\n'])
def test_backend_rejects_whitespace_after_wire_pattern_is_removed(workflow, whitespace):
    original = EXTRACTION_SCHEMA if workflow == 'b02' else CANDIDATE_SCHEMA
    before = deepcopy(original)
    candidate = brief_candidate() if workflow == 'b02' else demo_candidate()
    if workflow == 'b02':
        candidate['scalar_records'][0]['value'] = whitespace
        expected_path = '/scalar_records/0/value'
    else:
        candidate['prompts'][0]['text'] = whitespace
        expected_path = '/prompts/0/text'
    calls = []
    def handler(request):
        wire = json.loads(request.content)['response_format']['json_schema']['schema']
        field = (wire['properties']['scalar_records']['items']['properties']['value'] if workflow == 'b02' else
                 wire['properties']['prompts']['items']['properties']['text'])
        text_field = field['anyOf'][0] if 'anyOf' in field else field
        assert text_field['minLength'] == 1 and 'pattern' not in text_field
        calls.append(request)
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(candidate)}}]})
    client = Client('offline-key', transport=httpx.MockTransport(handler))
    with pytest.raises(ValueError) as error:
        if workflow == 'b02':
            analyze_brief(DEMO_BRIEF, client, max_repairs=0)
        else:
            generate_prompts(demo_brand(), TOPICS, client, max_repairs=0)
    assert error.value.code == 'invalid_output' and len(calls) == 1
    keyword = 'pattern'
    assert any(i['code'] == 'schema_' + keyword and i['path'] == expected_path and i['keyword'] == keyword
               for i in error.value.issues)
    assert original == before
