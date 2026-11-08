"""Regression reproductions of observed corruption; never runtime inputs."""
import json
import io
from copy import deepcopy

import httpx
import pytest
from jsonschema import Draft202012Validator

from backend.prompt_generation import CANDIDATE_SCHEMA, generate_prompts, PromptGenerationError
from backend.prompt_generation_demo import demo_brand, demo_candidate
from backend.provider_output_debug import InvalidOutputRecorder
from backend.provider import Client
from backend.prompt_trial import main

TOPICS = ['Bảo quản trà tại nhà']


def observed():
    return dict(brand_profile={'id': 'brand-moc-tra', 'version': 1}, topics=TOPICS.copy(), prompts=[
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
        assert schema['properties']['topics']['const'] == TOPICS
        fields = schema['properties']['prompts']['items']['properties']
        assert 'câu hỏi' in fields['text']['description']
        assert 'ký tự' in fields['keywords']['description']
        assert 'nguyên văn' in fields['topic']['description']
        if len(calls) == 1:
            return reply(json.dumps(bad))
        if len(calls) == 2:
            return reply(malformed)
        # Explicit stub output for the successful repair; not model-quality evidence.
        good = demo_candidate()
        good['topics'] = TOPICS.copy()
        for row in good['prompts']:
            row['topic'] = TOPICS[0]
        return reply(json.dumps(good))

    result = generate_prompts(demo_brand(), TOPICS, Client('private-key', transport=httpx.MockTransport(handler),
                              invalid_output_observer=recorder), max_repairs=2)
    assert result['attempts'] == 3 and result['repairs'] == 2
    assert json.loads(calls[1]['messages'][1]['content'])['repair_issues'] == [
        dict(code='schema_uniqueItems', path='/prompts/0/keywords', keyword='uniqueItems')]
    assert json.loads(calls[2]['messages'][1]['content'])['repair_issues'] == [dict(code='invalid_json', path='/')]
    files = recorder.summary()['files']
    assert len(files) == 2
    first, second = [json.loads((tmp_path / path).read_text(encoding='utf-8')) for path in files]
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
        generate_prompts(demo_brand(), TOPICS, Client('private-key', transport=httpx.MockTransport(handler),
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
        generate_prompts(demo_brand(), TOPICS, Client('key', transport=httpx.MockTransport(lambda r: reply('{')),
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
    assert main(['--enable-provider', '--brand-file', str(path), '--topic', TOPICS[0],
                 '--max-repairs', '1', '--debug-invalid-output'],
                environ={'UPSTAGE_API_KEY': 'private-key'}, client_factory=factory, output=out) == 1
    value = json.loads(out.getvalue())
    assert value['attempts'] == 2 and len(calls) == 3
    assert value['output_debug']['status'] == 'saved' and len(value['output_debug']['files']) == 2
    assert [json.loads((tmp_path / file).read_text(encoding='utf-8'))['attempt']
            for file in value['output_debug']['files']] == [1, 2]
    assert 'private-key' not in out.getvalue() and 'parse_position' not in out.getvalue()
