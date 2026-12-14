"""Shared-adapter HTTP diagnostics: reviewed identifiers only; never live calls."""
import json

import httpx
import pytest

from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError, http_error_diagnostics




@pytest.mark.parametrize('envelope,expected', [
    ({'error':{'code':'invalid_request_body','type':'private-secret','param':'max_tokens'}},
     {'code':'invalid_request_body','param':'max_tokens'}),
    ({'error':{'code':'private-secret','type':['invalid_request_error'],'param':{'private-secret':'value'}}},{}),
    ({'error':{'code':None,'type':None,'param':None,'message':'private-secret'}},{}),
    ({'error':{'code':'invalid_json_schema','param':'response_format.json_schema.schema.properties.private-secret'}},
     {'code':'invalid_json_schema'}),
    ({'error':'private-secret'},{}), (['private-secret'],{}), ({'private-secret':'value'},{}),
])
def test_unknown_fields_values_and_dynamic_paths_are_not_forwarded(envelope,expected):
    assert http_error_diagnostics(httpx.Response(400,json=envelope)) == expected


@pytest.mark.parametrize('content', [b'<html>private-secret</html>', b'{broken',b'x'*65_537],
                         ids=['html','invalid-json','oversized'])
def test_non_json_and_oversized_bodies_have_no_diagnostics(content):
    response = httpx.Response(400,content=content)
    assert http_error_diagnostics(response) == {}
    def handler(request): return response
    with pytest.raises(ProviderError) as error:
        Client('private-key',transport=httpx.MockTransport(handler)).json('', '', {'type':'object'}, 'test')
    assert error.value.code == 'provider_http' and error.value.http_status == 400
    assert error.value.diagnostics == {} and 'private-' not in str(error.value)


def test_error_constructor_also_filters_diagnostics_from_injected_clients():
    error = ProviderError('provider_http','application-authored-message',400,
        diagnostics={'code':'invalid_request_body','message':'private-key','headers':{'Authorization':'private-key'}})
    assert error.diagnostics == {'code':'invalid_request_body'}








def test_diagnostics_do_not_alter_retry_or_model(monkeypatch):
    sleeps, bodies = [], []
    monkeypatch.setattr('backend.llm.client.time.sleep',sleeps.append)
    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(429,json={'error':{'code':'too_many_requests','type':'rate_limit_error','param':None,
                                               'message':'private payload'}})
    with pytest.raises(ProviderError) as error:
        Client('stub-key',transport=httpx.MockTransport(handler)).json('', '', {'type':'object'}, 'test')
    assert len(bodies)==3 and sleeps==[1,2] and all(b['model']=='solar-mini4' for b in bodies)
    assert error.value.diagnostics==dict(code='too_many_requests',type='rate_limit_error')
