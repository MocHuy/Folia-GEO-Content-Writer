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
