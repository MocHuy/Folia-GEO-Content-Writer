"""Wire-only Upstage compatibility; no network or environment configuration."""
import json
from copy import deepcopy

import httpx
import pytest

from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError, provider_request_schema
from backend.contracts.brand_visibility import TEXT, ID, HASH


@pytest.mark.parametrize('items,keyword', [(['same', 'same'], 'uniqueItems'), ([' '], 'pattern')])
def test_adapter_validates_original_with_self_contained_data(items, keyword):
    schema = {'type': 'array', 'items': deepcopy(TEXT), 'uniqueItems': True}
    before = deepcopy(schema)
    def handler(request):
        wire = json.loads(request.content)['response_format']['json_schema']['schema']
        assert 'uniqueItems' not in wire and 'pattern' not in wire['items']
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {
            'content': json.dumps(items)}}]})
    with pytest.raises(ProviderError) as error:
        Client('offline-key', transport=httpx.MockTransport(handler)).json('', '', schema, 'test')
    assert any(issue['keyword'] == keyword for issue in error.value.schema_issues)
    assert schema == before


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




def test_copy_visits_nested_schema_positions_preserving_literals_and_other_keywords():
    schema = {'type': 'object', 'properties': {
        'uniqueItems': {'type': 'array', 'uniqueItems': True, 'minItems': 1},
        'literal': {'const': {'uniqueItems': True}},
        'nested': {'anyOf': [{'items': {'type': 'array', 'uniqueItems': True}}]},
    }, '$defs': {'list': {'type': 'array', 'uniqueItems': False}},
        'required': ['uniqueItems', 'literal', 'nested'], 'additionalProperties': False}
    before = deepcopy(schema)
    wire = provider_request_schema(schema)
    assert wire is not schema and schema == before
    assert wire['properties']['uniqueItems'] == {'type': 'array', 'minItems': 1}
    assert wire['properties']['literal'] == {'const': {'uniqueItems': True}}
    assert wire['properties']['nested'] == {'anyOf': [{'items': {'type': 'array'}}]}
    assert wire['$defs']['list'] == {'type': 'array'}
    assert wire['required'] == schema['required'] and wire['additionalProperties'] is False
    wire['required'].append('changed')
    assert schema == before


def test_nested_wire_pattern_filter_keeps_min_length_other_regex_and_literals():
    schema = {'type': 'object', 'properties': {
        'names': {'type': 'array', 'uniqueItems': True, 'items': deepcopy(TEXT)},
        'id': deepcopy(ID), 'hash': deepcopy(HASH),
        'other': {'type': 'string', 'pattern': r'\S+'},
        'pattern': {'type': 'string'},
        'literal': {'const': {'pattern': r'\S', 'uniqueItems': True}},
        'choice': {'anyOf': [deepcopy(TEXT), {'type': 'null'}]},
    }, '$defs': {'text': deepcopy(TEXT)}, 'required': ['names', 'id', 'hash', 'other', 'pattern', 'literal', 'choice'],
        'additionalProperties': False}
    before = deepcopy(schema)
    data = dict(names=['Mộc Trà'], id='brand-1', hash='a' * 64, other='word',
                pattern='property name stays', literal={'pattern': r'\S', 'uniqueItems': True}, choice=None)
    def handler(request):
        wire = json.loads(request.content)['response_format']['json_schema']['schema']
        props = wire['properties']
        assert props['names'] == {'type': 'array', 'items': {'type': 'string', 'minLength': 1}}
        assert props['id'] == ID and props['hash'] == HASH
        assert props['other']['pattern'] == r'\S+'
        assert props['pattern'] == {'type': 'string'}
        assert props['literal'] == schema['properties']['literal']
        assert props['choice']['anyOf'][0] == {'type': 'string', 'minLength': 1}
        assert wire['$defs']['text'] == {'type': 'string', 'minLength': 1}
        return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(data)}}]})
    result = Client('offline-key', transport=httpx.MockTransport(handler)).json('', '', schema, 'test')
    assert result['data'] == data and schema == before
