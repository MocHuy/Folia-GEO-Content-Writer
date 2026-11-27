"""Typed-group regressions from observed failures; no capture reads or live calls."""
import io
import json
from copy import deepcopy

import httpx
import pytest
from jsonschema import Draft202012Validator

from backend import brand_brief
from backend.brand_brief import EXTRACTION_SCHEMA, analyze_brief, BriefAnalysisError, extraction_request_schema
from backend.brief_trial import main
from backend.contracts.brand_visibility import validate_contract, ID
from backend.provider import Client, provider_request_schema
from backend.tests.test_brand_brief import candidate, record, Stub

BRIEF = 'Khách hàng mục tiêu: Người mới pha trà tại nhà.'


def source():
    return dict(source_id='brief-1',segment_id='line-1',quote=BRIEF)


def audience(value):
    result = candidate()
    result['scalar_records'] = [dict(field='audience',value=value,**source())]
    return result


def reply(data):
    return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps(data)}}]})


def walk(schema):
    if isinstance(schema, dict):
        yield schema
        for child in schema.values(): yield from walk(child)
    elif isinstance(schema, list):
        for child in schema: yield from walk(child)


def test_schema_and_wire_reject_observed_audience_array_before_assembly(monkeypatch):
    bad = audience(['Người mới pha trà tại nhà'])
    before = deepcopy(bad)
    original_schema = deepcopy(EXTRACTION_SCHEMA)
    wire = provider_request_schema(extraction_request_schema())
    for schema in (EXTRACTION_SCHEMA, wire):
        Draft202012Validator.check_schema(schema)
        errors = list(Draft202012Validator(schema).iter_errors(bad))
        assert [(list(e.path),e.validator) for e in errors] == [(['scalar_records',0,'value'],'type')]
    called = []
    def forbidden(*args,**kwargs):
        called.append(1)
        raise AssertionError('Wrong basic type must fail before assembly')
    monkeypatch.setattr(brand_brief,'assemble_records',forbidden)
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief(BRIEF,Stub(bad),max_repairs=0)
    assert [{k:v for k,v in i.items() if k != 'explanation'} for i in error.value.issues] == [dict(code='schema_type',path='/scalar_records/0/value',keyword='type',expected_type='string',
        binding=dict(field='audience', state='present', segment_id='line-1'))]
    assert not called and bad == before and EXTRACTION_SCHEMA == original_schema


def test_final_request_schema_is_typed_closed_and_preserves_compatibility():
    before = deepcopy(EXTRACTION_SCHEMA)
    calls = []
    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        wire = payload['response_format']['json_schema']['schema']
        assert wire == provider_request_schema(extraction_request_schema())
        assert payload['max_tokens'] == 7000 and payload['response_format']['json_schema']['strict'] is True
        assert set(wire['required']) == set(wire['properties']) == {
            'scalar_records','string_list_records','persona_records','competitor_records','absent_records','suggestions'}
        assert not any('anyOf' in node or 'uniqueItems' in node or node.get('pattern') == r'\S' for node in walk(wire))
        for node in walk(wire):
            if node.get('type') == 'object':
                assert node['additionalProperties'] is False and set(node['required']) == set(node['properties'])
        scalar = wire['properties']['scalar_records']['items']['properties']
        assert scalar['value']['type'] == 'string' and scalar['value']['minLength'] == 1
        assert scalar['source_id']['pattern'] == ID['pattern']
        assert scalar['segment_id']['type'] == ['string','null']
        assert wire['properties']['string_list_records']['items']['properties']['value']['type'] == 'array'
        assert wire['properties']['persona_records']['items']['properties']['value']['type'] == 'object'
        assert wire['properties']['competitor_records']['items']['properties']['value']['type'] == 'object'
        assert 'value' not in wire['properties']['absent_records']['items']['properties']
        return reply(audience('Người mới pha trà tại nhà'))
    result = analyze_brief(BRIEF,Client('fake-key',transport=httpx.MockTransport(handler)),max_repairs=0)
    validate_contract('BrandProfile',result['profile'])
    assert len(calls) == 1 and EXTRACTION_SCHEMA == before


def test_repair_gets_schema_owned_expected_type_not_private_array():
    calls = []
    bad = audience(['private-invalid-value'])
    def handler(request):
        calls.append(json.loads(request.content))
        return reply(bad if len(calls)==1 else audience('Người mới pha trà tại nhà'))
    result = analyze_brief(BRIEF,Client('private-key',transport=httpx.MockTransport(handler)),max_repairs=1)
    repair = json.loads(calls[1]['messages'][1]['content'])['repair_issues']
    assert [{k:v for k,v in i.items() if k != 'explanation'} for i in repair] == [dict(code='schema_type',path='/scalar_records/0/value',keyword='type',expected_type='string',
        binding=dict(field='audience', state='present', segment_id='line-1'))]
    assert repair[0]['explanation']
    assert 'private-' not in json.dumps(repair)
    assert bad['scalar_records'][0]['value'] == ['private-invalid-value']
    assert result['profile']['attributes']['audience'] == 'Người mới pha trà tại nhà'
    assert result['attempts'] == 2  # Written stub repair, not successful historical provider output.


@pytest.mark.parametrize('group,row,keyword', [
    ('string_list_records',dict(field='audience',value=['Người mới pha trà tại nhà'],**source()),'enum'),
    ('string_list_records',dict(field='products',value='Trà hoa cúc 50 g',**source()),'type'),
    ('persona_records',dict(value=[{'name':'Người mới','need':'Học pha trà'}],**source()),'type'),
    ('competitor_records',dict(value={'name':'Sen An','aliases':'Sen'},**source()),'type'),
    ('absent_records',dict(field='aliases',value=[],**source()),'additionalProperties'),
    ('scalar_records',dict(field='audience',value='Người mới',state='present',**source()),'additionalProperties'),
])
def test_wrong_group_or_type_rejected_in_original_and_wire(group,row,keyword):
    data = candidate(); data[group] = [row]
    before = deepcopy(data)
    for schema in (EXTRACTION_SCHEMA,provider_request_schema(extraction_request_schema())):
        assert any(e.validator == keyword for e in Draft202012Validator(schema).iter_errors(data))
    with pytest.raises(BriefAnalysisError): analyze_brief(BRIEF,Stub(data),max_repairs=0)
    assert data == before


def test_legacy_captures_remain_failures_without_implicit_migration():
    # Shapes/values observed in saved 38735... (audience array) and 5a26...
    # (product string and tagline from voice). Authored copies, not file edits.
    old = dict(records=[record('audience',['Người mới pha trà tại nhà'],BRIEF)],suggestions=[])
    before = deepcopy(old)
    with pytest.raises(BriefAnalysisError) as error: analyze_brief(BRIEF,Stub(old),max_repairs=0)
    assert old == before and any(i['code'] == 'schema_required' for i in error.value.issues)
    wrong_tagline = candidate([record('tagline','gần gũi, rõ ràng','Giọng thương hiệu: gần gũi, rõ ràng.')])
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief('Giọng thương hiệu: gần gũi, rõ ràng.',Stub(wrong_tagline),max_repairs=0)
    assert any(i['code'] == 'source_field_mismatch' for i in error.value.issues)


def test_absent_groups_derive_typed_empty_values_and_still_require_source():
    brief = 'Không có tên gọi khác.\nKhông có khẩu hiệu.'
    data = candidate()
    data['absent_records'] = [dict(field='aliases',quote='Không có tên gọi khác.',source_id='brief-1',segment_id='line-1'),
                              dict(field='tagline',quote='Không có khẩu hiệu.',source_id='brief-1',segment_id='line-2')]
    profile = analyze_brief(brief,Stub(data),max_repairs=0)['profile']
    assert profile['attributes']['aliases'] == [] and profile['attributes']['tagline'] is None
    assert profile['confirmed_absent'] == ['aliases','tagline']
    data['absent_records'][0]['quote'] = 'Chưa biết tên gọi khác.'
    with pytest.raises(BriefAnalysisError): analyze_brief(brief,Stub(data),max_repairs=0)


def test_cli_keeps_expected_type_and_does_not_expose_invalid_value(tmp_path):
    path = tmp_path/'brief.txt'; path.write_text(BRIEF,encoding='utf-8')
    def factory(*args,**kwargs):
        def handler(request):
            if json.loads(request.content)['response_format']['json_schema']['name'] == 'brand_brief_routing':
                return reply(dict(assignments=[dict(field='audience',state='present',segment_id='line-1')]))
            return reply(audience(['private-value']))
        return Client(*args,transport=httpx.MockTransport(handler),**kwargs)
    out = io.StringIO()
    assert main(['--enable-provider','--brief-file',str(path)],environ={'UPSTAGE_API_KEY':'private-key'},client_factory=factory,output=out)==1
    value = json.loads(out.getvalue())
    assert value['error']['issues'][0]['expected_type'] == 'string'
    assert 'private-' not in out.getvalue() and 'Authorization' not in out.getvalue()
