"""Offline regressions for the N6.1 profile domain and compatibility facades."""
import copy
import io

import pytest

from backend.domains.brand import brand_brief
from backend.domains.brand import brief_analysis
from backend.api import brand_profiles
from backend.api.errors import ApiError
from backend.tools.demos.brand_brief_demo import DEMO_BRIEF, DemoBriefClient
from backend.tools.trials.brief_trial import main as brief_trial
from backend.contracts.brand_visibility import validate_contract
from backend.domains.brand import (
    BrandDomainError, evaluate_brand_projection, sanitize_incoming_profile,
)
from backend.domains.brand import brand_brief as extraction
from backend.domains.brand import brief_analysis as two_step
from backend.tests.brand.test_brand_profile_api import complete_profile, make_client, save, activate


def rich_profile():
    profile = complete_profile()
    values = {
        'aliases': ['Moc Tea'], 'products': ['Trà hoa cúc', 'Ấm pha trà'],
        'forbidden': ['chữa bệnh'], 'website_domains': ['moc.example'],
        'competitors': [{'id': 'other', 'name': 'Trà Khác', 'aliases': ['Other Tea']}],
        'claims': [{'text': 'Sản xuất tại Việt Nam', 'status': 'supported',
                    'evidence_refs': ['evidence-user-supplied']}],
    }
    for field, value in values.items():
        profile['attributes'][field] = value
        profile['missing_info'].remove(field)
    profile['clarification_questions'] = [
        q for q in profile['clarification_questions'] if q['field'] not in values
    ]

    def leaves(value, path):
        if isinstance(value, dict):
            for key, item in value.items():
                if key not in ('id', 'status', 'evidence_refs'):
                    yield from leaves(item, path + '/' + key)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                yield from leaves(item, path + '/' + str(index))
        else:
            yield path, value

    facts = list(leaves(values, '/attributes'))
    text = '\n'.join(value for _, value in facts)
    profile['sources'].append(dict(id='details', kind='clarification',
                                   reference='fixture:details', text=text))
    for path, quote in facts:
        start = text.index(quote)
        profile['provenance'].append(dict(path=path, source_id='details', quote=quote,
                                          start=start, end=start + len(quote)))
    validate_contract('BrandProfile', profile)
    return profile


def test_legacy_modules_share_domain_globals(monkeypatch):
    assert brand_brief is extraction
    assert brief_analysis is two_step
    assert brand_profiles.analyze_brief_two_step is two_step.analyze_brief_two_step
    assert two_step.extract_records is extraction.analyze_brief
    sentinel = object()
    monkeypatch.setattr(brand_brief, 'assemble_records', sentinel)
    assert extraction.assemble_records is sentinel


def test_sanitize_preserves_source_states_and_downgrades_claims():
    profile = rich_profile()
    before = copy.deepcopy(profile)
    result = sanitize_incoming_profile(profile)
    expected = copy.deepcopy(profile)
    expected['attributes']['claims'][0].update(status='unverified', evidence_refs=[])
    assert result == expected
    assert profile == before
    assert brand_profiles.checked_profile(profile) == expected
    result['attributes']['products'].append('Changed')
    assert profile == before


def test_projection_preserves_all_runtime_fields_without_aliasing():
    profile = sanitize_incoming_profile(rich_profile())
    record = dict(profile=profile, origin='user')
    before = copy.deepcopy(record)
    brand, blockers = evaluate_brand_projection(record)
    attrs = profile['attributes']
    assert blockers == []
    assert brand == {
        'name': attrs['name'], 'tagline': '', 'description': attrs['description'],
        'audience': attrs['audience'], 'voice': attrs['voice'],
        'forbidden': 'chữa bệnh', 'forbiddenTerms': ['chữa bệnh'],
        'products': [{'name': 'Trà hoa cúc', 'detail': 'Trà hoa cúc', 'price': ''},
                     {'name': 'Ấm pha trà', 'detail': 'Ấm pha trà', 'price': ''}],
        'personas': attrs['personas'], 'competitors': attrs['competitors'],
        'aliases': ['Moc Tea'], 'websiteDomains': ['moc.example'],
        'approvedClaims': [], 'unverifiedClaims': attrs['claims'],
        'profileRef': {'id': profile['id'], 'version': profile['version']},
        'profileMissingInfo': profile['missing_info'],
        'profileConfirmedAbsent': profile['confirmed_absent'], 'profileOrigin': 'user',
    }
    assert brand_profiles.projection(record) == (brand, blockers)
    brand['personas'][0]['name'] = 'Changed'
    brand['competitors'][0]['aliases'].append('Changed')
    brand['unverifiedClaims'][0]['text'] = 'Changed'
    brand['forbiddenTerms'].clear()
    assert record == before


def test_bad_provenance_keeps_domain_error_and_http_400():
    profile = rich_profile()
    profile['provenance'][0]['quote'] = 'Not in source'
    with pytest.raises(BrandDomainError) as domain_error:
        sanitize_incoming_profile(profile)
    assert domain_error.value.code == 'invalid_profile_contract'
    with pytest.raises(ApiError) as http_error:
        brand_profiles.checked_profile(profile)
    assert http_error.value.status == 400
    assert str(http_error.value) == domain_error.value.message


def test_missing_and_confirmed_absent_remain_distinct_in_projection():
    profile = complete_profile()
    profile['missing_info'].remove('tagline')
    profile['clarification_questions'] = [
        q for q in profile['clarification_questions'] if q['field'] != 'tagline'
    ]
    profile['confirmed_absent'] = ['tagline']
    quote = 'Thương hiệu không có khẩu hiệu.'
    profile['sources'].append(dict(id='absence', kind='clarification',
                                   reference='fixture:absence', text=quote))
    profile['provenance'].append(dict(path='/attributes/tagline', source_id='absence',
                                      quote=quote, start=0, end=len(quote)))
    sanitized = sanitize_incoming_profile(profile)
    assert sanitized == profile
    brand, blockers = evaluate_brand_projection(dict(profile=sanitized, origin='user'))
    assert not blockers
    assert brand['profileConfirmedAbsent'] == ['tagline']
    assert 'tagline' not in brand['profileMissingInfo']
    assert 'products' in brand['profileMissingInfo']
    assert sanitized['provenance'][-1]['quote'] == quote


def test_api_save_preserves_rich_profile_and_requires_explicit_activation(tmp_path):
    app, client = make_client(tmp_path)
    original = copy.deepcopy(app.state.store.state['brand'])
    profile = rich_profile()
    record = save(client, profile)
    expected = sanitize_incoming_profile(profile)
    assert record['profile'] == expected
    assert app.state.store.state['brand'] == original
    assert client.get('/api/brand-profiles').json()['active'] is None
    response = activate(client, profile)
    assert response.status_code == 200
    assert response.json()['brand'] == evaluate_brand_projection(record)[0]


def test_api_and_cli_use_two_steps(tmp_path):
    class RecordingFixture(DemoBriefClient):
        def __init__(self):
            self.calls = []

        def json(self, **kwargs):
            self.calls.append(kwargs['name'])
            return super().json(**kwargs)

    api_fixture = RecordingFixture()
    app, client = make_client(tmp_path, api_fixture)
    before = copy.deepcopy(app.state.store.state['brand'])
    response = client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF})
    assert response.status_code == 200
    assert response.json()['activated'] is False
    assert app.state.store.state['brand'] == before
    assert api_fixture.calls == ['brand_brief_routing', 'brand_brief_extraction']

    brief_file = tmp_path / 'brief.txt'
    # The strict demo fixture binds to exact source text, including LF on Windows.
    brief_file.write_text(DEMO_BRIEF, encoding='utf-8', newline='\n')
    cli_fixture = RecordingFixture()
    code = brief_trial(
        ['--enable-provider', '--brief-file', str(brief_file), '--max-repairs', '0'],
        environ={'UPSTAGE_API_KEY': 'offline-stub-key'},
        client_factory=lambda *args, **kwargs: cli_fixture, output=io.StringIO(),
    )
    assert code == 0
    assert cli_fixture.calls == ['brand_brief_routing', 'brand_brief_extraction']
