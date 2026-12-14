"""Workflow integration tests: explicitly require B02/B03 modules."""
import json
import httpx
import pytest
from backend.domains.brand.brand_brief import analyze_brief
from backend.tools.demos.brand_brief_demo import DEMO_BRIEF, demo_candidate as brief_candidate
from backend.domains.brand.prompt_generation import generate_prompts, PromptGenerationError
from backend.tools.demos.prompt_generation_demo import TOPICS, demo_brand, demo_candidate
from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError, http_error_diagnostics



@pytest.mark.parametrize('param', ['model','reasoning_effort','max_tokens','response_format',
                                  'response_format.json_schema.schema'])
def test_b03_http_diagnostics_keep_safe_code_type_param(param):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(400,json={'error':dict(code='invalid_request_body',type='invalid_request_error',
            param=param,message='private-brief private-api-key')},headers={'x-private':'private-header'})
    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(),TOPICS,Client('private-api-key',transport=httpx.MockTransport(handler)),max_repairs=2)
    value = error.value.as_dict()
    assert value['error']['provider_code'] == 'provider_http' and value['error']['http_status'] == 400
    assert value['error']['provider_diagnostics'] == dict(code='invalid_request_body',type='invalid_request_error',param=param)
    assert len(calls) == value['attempts'] == 1
    serialized = json.dumps(value)
    assert not any(s in serialized for s in ('private-brief','private-api-key','private-header','Authorization'))


def test_real_b03_schema_capture_and_validator_still_enforced():
    calls = []
    def handler(request):
        body = json.loads(request.content); calls.append(body)
        assert request.url == 'https://api.upstage.ai/v1/chat/completions'
        assert body['model'] == 'solar-mini4' and body['reasoning_effort'] == 'none'
        assert body['max_tokens'] == 12000
        fmt = body['response_format']; assert fmt['type']=='json_schema' and fmt['json_schema']['strict'] is True
        schema = fmt['json_schema']['schema']
        assert schema['type'] == 'object'
        assert schema['properties']['brand_profile']['const'] == dict(id='brand-moc-tra',version=1)
        assert schema['properties']['topics']['const'] == TOPICS
        def walk(value):
            if isinstance(value, dict):
                if value.get('type') == 'object':
                    assert value['additionalProperties'] is False
                    assert set(value['required']) == set(value['properties'])
                for child in value.values(): walk(child)
            elif isinstance(value,list):
                for child in value: walk(child)
        walk(schema)
        # Schema-valid result but too few prompts: B03 rules must still reject it.
        candidate = demo_candidate(); candidate['prompts'] = candidate['prompts'][:20]
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(candidate)},'finish_reason':'stop'}]})
    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(),TOPICS,Client('stub-key',transport=httpx.MockTransport(handler)),max_repairs=0)
    assert any(i['code']=='too_few_prompts' for i in error.value.report['issues']) and len(calls)==1


def test_mocked_400_is_diagnostic_evidence_not_a_claim_about_real_root_cause():
    def handler(request):
        return httpx.Response(400,json={'error':{'code':'invalid_json_schema','type':'invalid_request_error',
            'param':'response_format.json_schema.schema','message':'private schema explanation'}})
    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(),TOPICS,Client('stub-key',transport=httpx.MockTransport(handler)),max_repairs=0)
    assert error.value.provider_diagnostics['code']=='invalid_json_schema'
    assert 'private schema explanation' not in json.dumps(error.value.as_dict())


def test_b02_success_through_shared_adapter_remains_compatible():
    def handler(request):
        body = json.loads(request.content)
        assert body['model']=='solar-mini4' and body['max_tokens']==7000
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(brief_candidate())},'finish_reason':'stop'}]})
    value = analyze_brief(DEMO_BRIEF,Client('stub-key',transport=httpx.MockTransport(handler)))
    assert value['profile']['attributes']['name']=='Mộc Trà' and value['attempts']==1
