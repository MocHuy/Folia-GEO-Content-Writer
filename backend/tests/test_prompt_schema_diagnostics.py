"""Schema diagnostics/debug: offline only, no env or actual provider calls."""
import io
import json
from copy import deepcopy
import httpx
import pytest
from backend.provider import Client, ProviderError, validate
from backend.prompt_generation import CANDIDATE_SCHEMA, generate_prompts, PromptGenerationError
from backend.prompt_generation_demo import demo_candidate, demo_brand, TOPICS
from backend.prompt_trial import main
from backend.provider_output_debug import InvalidOutputRecorder
from backend.provider import inspect_http_error
from backend.provider_http_debug import HttpErrorRecorder
from jsonschema import Draft202012Validator

def response(data):
    return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {
        'content': json.dumps(data)}}]})


def invalid(kind):
    data = demo_candidate()
    if kind == 'type':
        data['prompts'][0]['keywords'] = 'private-value'
    elif kind == 'required':
        del data['prompts'][0]['text']
    else:
        data['prompts'][0]['keywords'] = ['private-value', 'private-value']
    return data


@pytest.mark.parametrize('kind,path', [('type', '/prompts/0/keywords'),
                                     ('required', '/prompts/0'), ('uniqueItems', '/prompts/0/keywords')])
def test_schema_details_flow_to_report_trace_and_repair_without_values(kind, path):
    before = deepcopy(CANDIDATE_SCHEMA)
    requests = []
    expected = dict(code='schema_' + kind, keyword=kind, path=path)
    def handler(request):
        requests.append(json.loads(request.content))
        return response(invalid(kind) if len(requests) == 1 else demo_candidate())
    client = Client('private-key', transport=httpx.MockTransport(handler))
    result = generate_prompts(demo_brand(), TOPICS, client, max_repairs=1)
    assert result['attempts'] == 2 and result['repairs'] == 1
    assert result['trace'][1]['issues'] == [expected]
    repair = json.loads(requests[1]['messages'][1]['content'])['repair_issues']
    assert repair == [expected] and 'private-' not in json.dumps(repair)
    assert CANDIDATE_SCHEMA == before

    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(), TOPICS, Client('private-key', transport=httpx.MockTransport(
            lambda request: response(invalid(kind)))), max_repairs=0)
    value = error.value.as_dict()
    assert value['error']['issues'] == value['report']['issues'] == [expected]
    assert value['error']['http_status'] == 200
    assert value['error']['provider_diagnostic_status']['state'] == 'response_received'
    assert 'private-' not in json.dumps(value)


def test_no_http_metadata_is_different_from_no_response():
    with pytest.raises(ProviderError) as error:
        validate(CANDIDATE_SCHEMA, invalid('type'))
    assert error.value.diagnostic_status['state'] == 'metadata_unavailable'
    assert ProviderError('timeout_read', 'fixed').diagnostic_status['state'] == 'no_http_response'
    assert ProviderError('invalid_output', 'fixed').diagnostic_status['state'] == 'metadata_unavailable'


@pytest.mark.parametrize('content', [None, 'not JSON'])
def test_post_http_parse_failures_do_not_claim_no_response(content):
    body = {} if content is None else {'choices': [{'message': {'content': content}}]}
    with pytest.raises(ProviderError) as error:
        Client('key', transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body))).json(
            '', '', CANDIDATE_SCHEMA, 'test')
    assert error.value.http_status == 200
    assert error.value.diagnostic_status['state'] == 'response_received'


def test_unknown_instance_keys_are_masked_and_pointer_names_escaped():
    schema = {'type': 'object', 'properties': {'a/b~c': {'type': 'integer'}},
              'additionalProperties': {'type': 'integer'}}
    with pytest.raises(ProviderError) as error:
        validate(schema, {'a/b~c': 'private-value', 'private-key': 'private-value', '0912345678': 'private-value'})
    assert {i['path'] for i in error.value.schema_issues} == {'/a~1b~0c', '/*'}
    assert 'private-' not in json.dumps(error.value.schema_issues)
    assert '0912345678' not in json.dumps(error.value.schema_issues)


def test_diagnostic_count_is_bounded_without_changing_rejection():
    schema = {'type': 'array', 'items': {'type': 'integer'}}
    with pytest.raises(ProviderError) as error:
        validate(schema, ['private-value'] * 100)
    assert len(error.value.schema_issues) == 50


@pytest.mark.parametrize('enabled', [False, True])
def test_cli_debug_is_opt_in_local_only_and_redacted(tmp_path, monkeypatch, enabled):
    path = tmp_path / 'brand.json'
    path.write_text(json.dumps(demo_brand()), encoding='utf-8')
    def recorder_factory(key):
        return InvalidOutputRecorder(key, root=tmp_path)
    monkeypatch.setattr('backend.provider_output_debug.InvalidOutputRecorder', recorder_factory)
    data = invalid('type')
    data['prompts'][0]['keywords'] = 'private-local-content private-key'
    data['headers'] = {'Authorization': 'private-key'}
    calls = []
    def handler(request):
        calls.append(request)
        return response(data)
    def factory(*args, **kwargs):
        client = Client(*args, transport=httpx.MockTransport(handler), **kwargs)
        assert client.for_model('solar-mini4').invalid_output_observer is client.invalid_output_observer
        return client
    argv = ['--enable-provider', '--brand-file', str(path), '--topic', TOPICS[0]]
    if enabled:
        argv.append('--debug-invalid-output')
    out = io.StringIO()
    assert main(argv, environ={'UPSTAGE_API_KEY': 'private-key'}, client_factory=factory, output=out) == 1
    value = json.loads(out.getvalue())
    assert len(calls) == 1 and value['diagnostic_status']['state'] == 'response_received'
    assert 'private-' not in out.getvalue() and 'Authorization' not in out.getvalue()
    if enabled:
        assert value['output_debug']['status'] == 'saved'
        file = tmp_path / value['output_debug']['files'][0]
        assert file.parent == tmp_path / '.local' / 'prompt-output-debug'
        raw = file.read_text(encoding='utf-8')
        assert 'private-local-content' in raw and 'private-key' not in raw
        assert 'headers' not in raw and 'Authorization' not in raw
    else:
        assert value['output_debug']['status'] == 'disabled'
        assert not (tmp_path / '.local').exists()


def test_debug_flag_alone_does_not_read_env_or_create_client():
    class NoEnvironment:
        def get(self, *args):
            raise AssertionError('No environment access')
    def no_client(*args, **kwargs):
        raise AssertionError('No client')
    out = io.StringIO()
    assert main(['--debug-invalid-output'], environ=NoEnvironment(), client_factory=no_client, output=out) == 0
    assert json.loads(out.getvalue())['output_debug']['enabled'] is False


def test_debug_recorder_success_size_and_failure_do_not_change_validation(tmp_path):
    recorder = InvalidOutputRecorder('private-key', root=tmp_path)
    client = Client('private-key', transport=httpx.MockTransport(lambda request: response(demo_candidate())),
                    invalid_output_observer=recorder)
    generate_prompts(demo_brand(), TOPICS, client, max_repairs=0)
    assert recorder.status == 'not_triggered' and not (tmp_path / '.local').exists()
    recorder('x' * 1_048_577)
    assert recorder.status == 'omitted_too_large' and not (tmp_path / '.local').exists()
    (tmp_path / '.local').write_text('blocking file', encoding='utf-8')
    with pytest.raises(ProviderError) as error:
        validate(CANDIDATE_SCHEMA, invalid('type'), invalid_output_observer=recorder)
    assert recorder.status == 'write_failed' and error.value.code == 'invalid_output'


# Prompt http debug.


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


# Prompt observed output.


OBSERVED_TOPICS = ['Bảo quản trà tại nhà']


def observed():
    return dict(brand_profile={'id': 'brand-moc-tra', 'version': 1}, topics=OBSERVED_TOPICS.copy(), prompts=[
        dict(id='p1', intent='informational', keywords=list('baoqungtràtainhànhành'),
             mentions_brand=False, persona='home', text='L', topic='B')])


def reply(content):
    return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]})


def test_observed_schema_failure_and_invalid_json_have_separate_attempt_files_and_repairs(tmp_path):
    bad = observed()
    before = deepcopy(bad)
    internal = deepcopy(CANDIDATE_SCHEMA)
    recorder = InvalidOutputRecorder('private-key', root=tmp_path)
    malformed = '{\n "prompts": [}'
    calls = []
    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        schema = body['response_format']['json_schema']['schema']
        # This corrupt output satisfies the current wire constraints after uniqueItems removal.
        assert list(Draft202012Validator(schema).iter_errors(bad)) == []
        assert schema['properties']['prompts']['minItems'] == 1
        assert schema['properties']['topics']['const'] == OBSERVED_TOPICS
        fields = schema['properties']['prompts']['items']['properties']
        assert 'câu hỏi' in fields['text']['description']
        assert 'ký tự' in fields['keywords']['description']
        assert 'nguyên văn' in fields['topic']['description']
        if len(calls) == 1:
            return reply(json.dumps(bad))
        if len(calls) in (2, 3):
            # The first unreadable reply is resent once without using a repair (12/12/2026).
            return reply(malformed)
        # Explicit stub output for the successful repair; not model-quality evidence.
        good = demo_candidate()
        good['topics'] = OBSERVED_TOPICS.copy()
        for row in good['prompts']:
            row['topic'] = OBSERVED_TOPICS[0]
        return reply(json.dumps(good))

    result = generate_prompts(demo_brand(), OBSERVED_TOPICS, Client('private-key', transport=httpx.MockTransport(handler),
                              invalid_output_observer=recorder), max_repairs=2)
    assert result['attempts'] == 3 and result['repairs'] == 2
    assert json.loads(calls[1]['messages'][1]['content'])['repair_issues'] == [
        dict(code='schema_uniqueItems', path='/prompts/0/keywords', keyword='uniqueItems')]
    assert calls[2]['messages'] == calls[1]['messages']
    assert json.loads(calls[3]['messages'][1]['content'])['repair_issues'] == [dict(code='invalid_json', path='/')]
    files = recorder.summary()['files']
    assert len(files) == 3
    first, second, resent = [json.loads((tmp_path / path).read_text(encoding='utf-8')) for path in files]
    # Debug files count client calls, so the resent reply is file 3.
    assert resent['attempt'] == 3 and resent['reason'] == 'invalid_json'
    assert 'invalid_output-attempt-1-' in files[0] and 'invalid_json-attempt-2-' in files[1]
    assert first == dict(attempt=1, reason='invalid_output', output=bad)
    assert second['attempt'] == 2 and second['reason'] == 'invalid_json' and second['content'] == malformed
    try:
        json.loads(malformed)
    except json.JSONDecodeError as error:
        assert second['parse_position'] == dict(line=error.lineno, column=error.colno, position=error.pos)
    assert bad == before and CANDIDATE_SCHEMA == internal  # No automatic data repair or schema relaxation.


@pytest.mark.parametrize('debug', [False, True])
def test_invalid_json_remains_error_without_leaking_text_and_without_extra_calls(tmp_path, debug):
    recorder = InvalidOutputRecorder('private-key', root=tmp_path)
    calls = []
    def handler(request):
        calls.append(request)
        return reply('{"private-note": "private-key", broken')
    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(), OBSERVED_TOPICS, Client('private-key', transport=httpx.MockTransport(handler),
                         invalid_output_observer=recorder if debug else None), max_repairs=0)
    assert len(calls) == 1
    value = error.value.as_dict()
    assert value['error']['provider_code'] == 'invalid_json' and value['error']['http_status'] == 200
    assert value['error']['issues'] == [dict(code='invalid_json', path='/')]
    assert value['error']['provider_diagnostic_status']['state'] == 'response_received'
    assert 'private-' not in json.dumps(value)
    if debug:
        raw = (tmp_path / recorder.files[0]).read_text(encoding='utf-8')
        assert 'private-key' not in raw and 'private-note' in raw
    else:
        assert not (tmp_path / '.local').exists()


@pytest.mark.parametrize('text', ['{"headers": {"Authorization": "secret-value"}, broken',
                                '{"api_key": "secret-value", broken', 'request: secret-value'])
def test_malformed_credential_or_header_content_is_omitted_wholesale(tmp_path, text):
    recorder = InvalidOutputRecorder('known-key', root=tmp_path)
    recorder.record_invalid_json(text, attempt=1, parse_position=dict(line=1, column=1, position=0))
    raw = (tmp_path / recorder.files[0]).read_text(encoding='utf-8')
    assert 'secret-value' not in raw and 'Authorization' not in raw
    assert json.loads(raw)['content'] == '[OMITTED_POSSIBLE_CREDENTIALS_OR_HEADERS]'


def test_invalid_json_recorder_failure_does_not_replace_provider_error(tmp_path):
    (tmp_path / '.local').write_text('block directory', encoding='utf-8')
    recorder = InvalidOutputRecorder('key', root=tmp_path)
    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(), OBSERVED_TOPICS, Client('key', transport=httpx.MockTransport(lambda r: reply('{')),
                         invalid_output_observer=recorder), max_repairs=0)
    assert error.value.provider_code == 'invalid_json' and recorder.status == 'write_failed'


def test_cli_invalid_json_capture_and_transport_retry_do_not_confuse_attempts(tmp_path, monkeypatch):
    path = tmp_path / 'brand.json'
    path.write_text(json.dumps(demo_brand()), encoding='utf-8')
    recorder = InvalidOutputRecorder('private-key', root=tmp_path)
    monkeypatch.setattr('backend.provider_output_debug.InvalidOutputRecorder', lambda key: recorder)
    monkeypatch.setattr('backend.provider.time.sleep', lambda seconds: None)
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(429) if len(calls) == 1 else reply('{private-key')
    def factory(*args, **kwargs):
        return Client(*args, transport=httpx.MockTransport(handler), **kwargs)
    out = io.StringIO()
    assert main(['--enable-provider', '--brand-file', str(path), '--topic', OBSERVED_TOPICS[0],
                 '--max-repairs', '1', '--debug-invalid-output'],
                environ={'UPSTAGE_API_KEY': 'private-key'}, client_factory=factory, output=out) == 1
    value = json.loads(out.getvalue())
    # 429 retried by the client, then attempt 1, its one resend, and attempt 2.
    assert value['attempts'] == 2 and len(calls) == 4
    assert value['output_debug']['status'] == 'saved' and len(value['output_debug']['files']) == 3
    assert [json.loads((tmp_path / file).read_text(encoding='utf-8'))['attempt']
            for file in value['output_debug']['files']] == [1, 2, 3]  # client calls, not repairs
    assert 'private-key' not in out.getvalue() and 'parse_position' not in out.getvalue()
