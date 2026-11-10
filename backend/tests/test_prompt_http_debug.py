"""Offline diagnostics states and CLI-only local opt-in capture; no network/env."""
import io
import json
import httpx
import pytest

from backend.provider import Client, inspect_http_error, ProviderError
from backend.prompt_trial import main
from backend.provider_http_debug import HttpErrorRecorder
from backend.prompt_generation import generate_prompts, PromptGenerationError
from backend.prompt_generation_demo import demo_brand, TOPICS, demo_candidate


@pytest.mark.parametrize('content,state', [
    (b'<html>private</html>','not_json'), (b'{broken','not_json'),
    (b'[]','error_object_missing'), (b'{}','error_object_missing'),
    (b'{"error":null}','error_object_missing'), (b'{"error":"private"}','error_object_missing'),
    (b'{"detail":"private"}','error_object_missing'), (b'{"error":{}}','fields_missing'),
    (b'{"error":{"code":null,"type":"","param":" "}}','fields_missing'),
    (b'{"error":{"code":"private-code","param":{"private":"data"}}}','fields_filtered'),
    (b'{"error":{"code":"invalid_request_body","type":"private-type"}}','partial'),
    (b'{"error":{"code":"invalid_request_body","type":"invalid_request_error","param":"model"}}','available'),
    (b'x'*65_537,'body_too_large'),
], ids=['html','broken-json','array','empty','null-error','string-error','nonstandard-envelope','no-fields',
        'null-empty-fields','filtered','partial','available','oversized'])
def test_states_explain_empty_identifiers_without_private_values(content,state):
    result = inspect_http_error(httpx.Response(400,content=content))
    assert result['status']['state'] == state
    assert 'private' not in json.dumps(result)


def test_field_level_reasons_are_explicit():
    result = inspect_http_error(httpx.Response(400,json={'error':{'code':'private-code','type':None}}))
    assert result['identifiers'] == {}
    assert result['status']['fields'] == dict(code='filtered',type='null',param='missing')


def test_b03_always_serializes_http_diagnostic_status_and_empty_identifiers():
    def handler(request): return httpx.Response(400,content=b'not-json-private')
    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(),TOPICS,Client('stub-key',transport=httpx.MockTransport(handler)),max_repairs=0)
    value = error.value.as_dict()['error']
    assert value['provider_diagnostics'] == {} and value['provider_diagnostic_status']['state'] == 'not_json'
    assert 'not-json-private' not in json.dumps(value)


@pytest.mark.parametrize('value', [{'state':['private']},{'state':'private'},{'state':'available','fields':{'private':'private','code':'retained'}}])
def test_status_cannot_smuggle_dynamic_values(value):
    error = ProviderError('provider_http','Application message',400,diagnostic_status=value)
    assert 'private' not in json.dumps(error.diagnostic_status)


def test_debug_recorder_only_saves_minimized_response_and_redacts_key(tmp_path):
    recorder = HttpErrorRecorder('private-api-key',root=tmp_path)
    body = {'error':{'message':'private-provider-message private-api-key','code':'new-provider-code'},
            'request':{'brief':'private-request'}, 'headers':{'Authorization':'private-header'},
            'nested':{'api_key':'private-api-key','messages':['private-request']}}
    recorder(400,json.dumps(body).encode())
    summary = recorder.summary()
    assert summary['status']=='saved' and len(summary['files'])==1
    path = tmp_path/summary['files'][0]
    assert path.resolve().is_relative_to((tmp_path/'.local').resolve())
    raw = path.read_text(encoding='utf-8'); value = json.loads(raw)
    assert value['response']['error']['code']=='new-provider-code'  # Unknown codes visible locally only.
    assert 'private-provider-message' in raw
    assert not any(s in raw for s in ('private-api-key','private-request','private-header','Authorization'))
    assert 'private-provider-message' not in json.dumps(summary)


@pytest.mark.parametrize('body', [b'<html>gateway error</html>',b'{"request": "private-request"',b'Authorization: private-key'])
def test_non_json_local_debug_redaction(tmp_path,body):
    recorder = HttpErrorRecorder('private-key',root=tmp_path); recorder(400,body)
    raw = (tmp_path/recorder.files[0]).read_text(encoding='utf-8')
    assert 'private-key' not in raw and 'private-request' not in raw


def test_oversized_body_is_not_partially_saved(tmp_path):
    recorder = HttpErrorRecorder('private-key',root=tmp_path); recorder(400,b'x'*65_537)
    value = json.loads((tmp_path/recorder.files[0]).read_text(encoding='utf-8'))
    assert value['body_format']=='omitted_too_large' and value['response'] is None


def test_debug_write_failure_does_not_leak_path(tmp_path):
    (tmp_path/'.local').write_text('file blocks directory',encoding='utf-8')
    recorder = HttpErrorRecorder('private-key',root=tmp_path); recorder(400,b'{}')
    assert recorder.summary()==dict(enabled=True,status='write_failed',files=[])


def test_adapter_without_observer_has_no_capture_and_bad_observer_does_not_change_error():
    calls = []
    def handler(request): calls.append(1); return httpx.Response(400,content=b'private-body')
    def broken(status,body): raise RuntimeError('private-observer-error')
    for observer in (None,broken):
        with pytest.raises(ProviderError) as error:
            Client('stub-key',transport=httpx.MockTransport(handler),http_error_observer=observer).json('', '', {'type':'object'}, 'test')
        assert error.value.http_status==400 and 'private' not in str(error.value)
    assert len(calls)==2


def test_observer_receives_only_terminal_status_body_without_headers_or_request(monkeypatch):
    captured = []
    monkeypatch.setattr('backend.provider.time.sleep',lambda _:None)
    def handler(request): return httpx.Response(429,content=b'body-only',headers={'x-private':'header-not-sent'})
    with pytest.raises(ProviderError):
        Client('stub-key',transport=httpx.MockTransport(handler),http_error_observer=lambda *args:captured.append(args)).json('', '', {'type':'object'}, 'test')
    assert captured==[(429,b'body-only')]


class UnreadableEnvironment:
    def get(self,*args): raise AssertionError('No config read')


def test_cli_debug_flag_without_provider_remains_inert():
    out = io.StringIO()
    def factory(*args,**kwargs): raise AssertionError('No client')
    assert main(['--debug-http-errors'],environ=UnreadableEnvironment(),client_factory=factory,output=out)==0
    value = json.loads(out.getvalue())
    assert value['http_debug']['enabled'] is False and value['diagnostic_status']['state']=='not_applicable'


@pytest.mark.parametrize('enabled', [False,True])
def test_cli_debug_opt_in_saves_local_only_without_exposing_body(tmp_path,monkeypatch,enabled):
    brand_file = tmp_path/'brand.json'; brand_file.write_text(json.dumps(demo_brand()),encoding='utf-8')
    def recorder_factory(key): return HttpErrorRecorder(key,root=tmp_path)
    monkeypatch.setattr('backend.provider_http_debug.HttpErrorRecorder',recorder_factory)
    def handler(request):
        return httpx.Response(400,json={'detail':'private-local-detail','api_key':'private-api-key'},headers={'x-private':'private-header'})
    def client_factory(key,model,base,**kwargs):
        return Client(key,model,base,transport=httpx.MockTransport(handler),**kwargs)
    argv = ['--enable-provider','--brand-file',str(brand_file),'--topic',TOPICS[0]]
    if enabled: argv.append('--debug-http-errors')
    out = io.StringIO()
    assert main(argv,environ={'UPSTAGE_API_KEY':'private-api-key'},client_factory=client_factory,output=out)==1
    value = json.loads(out.getvalue())
    assert value['diagnostic_status']['state']=='error_object_missing'
    assert 'private-local-detail' not in out.getvalue() and 'private-api-key' not in out.getvalue()
    if enabled:
        assert value['http_debug']['status']=='saved'
        raw = (tmp_path/value['http_debug']['files'][0]).read_text(encoding='utf-8')
        assert 'private-local-detail' in raw and 'private-api-key' not in raw and 'private-header' not in raw
    else:
        assert value['http_debug']['status']=='disabled' and not (tmp_path/'.local').exists()


def test_debug_enabled_success_does_not_write_any_response(tmp_path):
    recorder = HttpErrorRecorder('stub-key',root=tmp_path)
    def handler(request):
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(demo_candidate())},'finish_reason':'stop'}]})
    generate_prompts(demo_brand(),TOPICS,Client('stub-key',transport=httpx.MockTransport(handler),http_error_observer=recorder),max_repairs=0)
    assert recorder.summary()['status']=='not_triggered' and not (tmp_path/'.local').exists()
