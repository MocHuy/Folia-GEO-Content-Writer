"""Authored conversion/regression cases; not repaired historical provider output."""
import json
from copy import deepcopy

import pytest

from backend.brand_brief import analyze_brief, BriefAnalysisError
from backend.contracts.brand_visibility import validate_contract
from backend.tests.test_brand_brief import Stub, minimal, record, candidate, add_record


def profile(brief, rows, suggestions=None):
    return analyze_brief(brief, Stub(candidate(rows, suggestions or [])), max_repairs=0)['profile']


def issues(brief, rows):
    with pytest.raises(BriefAnalysisError) as error:
        profile(brief, rows)
    assert 'profile' not in error.value.as_dict()
    return error.value.issues


@pytest.mark.parametrize('newline', ['\n', '\r\n'])
def test_observed_four_sections_come_from_same_sourced_records(newline):
    # Recreated public statements from the capture. This is new protocol stub
    # data, NOT a modified old candidate or a successful real model rerun.
    rows = [record('name','Mộc Trà','Tên thương hiệu: Mộc Trà.',segment_id='line-1'),
            record('voice','gần gũi, rõ ràng','Giọng thương hiệu: gần gũi, rõ ràng.',segment_id='line-2'),
            record('products',['Trà hoa cúc 50 g'],'Sản phẩm: Trà hoa cúc 50 g.',segment_id='line-3'),
            record('audience','Người mới pha trà tại nhà','Khách hàng mục tiêu: Người mới pha trà tại nhà.',segment_id='line-4'),
            record('aliases',[],'Không có tên gọi khác.',state='confirmed_absent',segment_id='line-5')]
    brief = newline.join(r['quote'] for r in rows)
    before = deepcopy(rows)
    p = profile(brief, rows)
    validate_contract('BrandProfile', p)
    assert rows == before and p['sources'][0]['text'] == brief
    assert p['attributes']['name'] == 'Mộc Trà' and p['attributes']['products'] == ['Trà hoa cúc 50 g']
    assert p['attributes']['description'] is None and p['attributes']['personas'] == [] and p['attributes']['claims'] == []
    assert p['confirmed_absent'] == ['aliases']
    assert set(p['missing_info']) == {'tagline','description','forbidden','website_domains','personas','competitors','claims'}
    assert {q['field'] for q in p['clarification_questions']} == set(p['missing_info'])
    assert len(p['provenance']) == 5
    for source in p['provenance']:
        assert brief[source['start']:source['end']] == source['quote']
    assert p['provenance'][-1]['path'] == '/attributes/aliases'
    assert p['provenance'][-1]['quote'] == 'Không có tên gọi khác.'


@pytest.mark.parametrize('kind', ['voice_claim','absence_claim','product_description'])
def test_observed_misclassified_values_are_rejected(kind):
    voice = 'Giọng thương hiệu: gần gũi, rõ ràng.'
    absence = 'Không có tên gọi khác.'
    product = 'Sản phẩm: Trà hoa cúc 50 g.'
    row = {'voice_claim':record('claims',[voice],voice),
           'absence_claim':record('claims',[absence],absence),
           'product_description':record('description',product,product)}[kind]
    actual = issues('\n'.join((voice,absence,product)), [row])
    assert any(i['code'] == ('source_field_mismatch' if kind == 'product_description' else 'invalid_claim_kind') for i in actual)


def test_old_attributes_provenance_candidate_not_auto_migrated():
    legacy = dict(attributes={'name':'Mộc Trà','description':'Sản phẩm: Trà hoa cúc 50 g.',
                             'claims':[{'text':'Không có tên gọi khác.'}]},
                  provenance=[], confirmed_absent=[], missing_info=[], suggestions=[])
    before = deepcopy(legacy)
    with pytest.raises(BriefAnalysisError) as error:
        analyze_brief('Mộc Trà', Stub(legacy), max_repairs=0)
    assert any(i['keyword'] == 'required' for i in error.value.issues)
    assert legacy == before


@pytest.mark.parametrize('field,first,second,code', [
    ('name','Mộc Trà','Mộc Trà','duplicate_record'), ('name','Mộc Trà','Sen An','conflicting_record_value'),
    ('products',['Trà sen'],['Trà sen'],'duplicate_record'),
    ('personas',[{'name':'Người pha trà','need':'Học pha trà'}],[{'name':'Người pha trà','need':'Mua trà'}],'conflicting_record_value'),
    ('competitors',[{'name':'Sen An','aliases':[]}],[{'name':'Sen An','aliases':['Sen']}],'conflicting_record_value'),
])
def test_duplicates_and_conflicts_never_overwrite(field,first,second,code):
    rows = [record(field,first,'Mộc Trà'), record(field,second,'Mộc Trà')]
    before = deepcopy(rows)
    assert any(i['code'] == code for i in issues('Mộc Trà', rows))
    assert rows == before


@pytest.mark.parametrize('reverse', [False,True])
def test_present_and_absent_conflict_in_both_orders(reverse):
    rows = [record('aliases',['Moc Tra'],'Tên gọi khác: Moc Tra.'),
            record('aliases',[],'Không có tên gọi khác.',state='confirmed_absent')]
    if reverse: rows.reverse()
    assert any(i['code'] == 'conflicting_record_state' for i in issues('Tên gọi khác: Moc Tra.\nKhông có tên gọi khác.',rows))


def test_duplicate_absence_is_reported():
    row = record('aliases',[],'Không có tên gọi khác.',state='confirmed_absent')
    assert any(i['code'] == 'duplicate_record' for i in issues(row['quote'],[row,deepcopy(row)]))


def test_disjoint_list_records_get_stable_indices_and_own_sources():
    rows = [record('products',['Trà sen'],'Sản phẩm: Trà sen.'),record('products',['Trà cúc'],'Sản phẩm: Trà cúc.')]
    brief = '\n'.join(r['quote'] for r in rows)
    p = profile(brief,rows)
    assert p['attributes']['products'] == ['Trà sen','Trà cúc']
    assert [r['path'] for r in p['provenance']] == ['/attributes/products/0','/attributes/products/1']
    assert [r['quote'] for r in p['provenance']] == ['Trà sen','Trà cúc']


@pytest.mark.parametrize('row,code', [
    (record('aliases',[],'Chưa biết tên gọi khác.',state='confirmed_absent'),'absence_not_explicit'),
    (record('aliases',[],'Không có tên gọi khác.',state='present'),'schema_minItems'),
    (record('products','Trà sen','Sản phẩm: Trà sen.'),'schema_type'),
    (record('name',None,'Mộc Trà'),'schema_type'),
    (record('website_domains',['not-a-domain'],'Tên miền: not-a-domain'),'schema_pattern'),
])
def test_state_and_field_specific_value_types(row,code):
    assert any(i['code'] == code for i in issues(row['quote'],[row]))


@pytest.mark.parametrize('prefix', ['Không đúng khi nói rằng: ','Chưa xác nhận: '])
def test_absence_cannot_be_detached_from_uncertain_or_negated_context(prefix):
    row = record('aliases',[],'Không có tên gọi khác.',state='confirmed_absent')
    assert any(i['code'] == 'absence_context_incomplete' for i in issues(prefix + row['quote'],[row]))


def test_no_record_means_unknown_not_confirmed_absent():
    p = profile('Chưa cung cấp hồ sơ.',[])
    assert p['confirmed_absent'] == [] and set(p['missing_info']) == set(p['attributes'])


def test_audience_and_suggestions_never_create_persona_or_description():
    row = record('audience','Người mới pha trà','Khách hàng mục tiêu: Người mới pha trà.')
    c = candidate([row], [dict(field='personas',text='Gợi ý persona cần xác nhận')])
    result = analyze_brief(row['quote'],Stub(c),max_repairs=0)
    assert result['profile']['attributes']['personas'] == []
    assert result['profile']['attributes']['description'] is None
    assert result['suggestions'][0]['confirmed'] is False


def test_persona_requires_its_own_source_and_gets_server_id():
    row = record('personas',[dict(name='Người mới pha trà',need='Học pha trà')],
                 'Chân dung khách hàng: Người mới pha trà; nhu cầu Học pha trà.')
    p = profile(row['quote'],[row])
    assert p['attributes']['personas'] == [dict(id='persona-1',name='Người mới pha trà',need='Học pha trà')]
    assert {r['path'] for r in p['provenance']} == {'/attributes/personas/0/name','/attributes/personas/0/need'}
    row['quote'] = 'Khách hàng mục tiêu: Người mới pha trà; Học pha trà.'
    assert any(i['code'] == 'source_field_mismatch' for i in issues(row['quote'],[row]))


@pytest.mark.parametrize('quote,claim,code', [
    ('Tuyên bố: Trà số 1 Việt Nam.','Trà số 1','incomplete_claim'),
    ('Tuyên bố: Không có tên gọi khác.','Không có tên gọi khác.','invalid_claim_kind'),
])
def test_claim_requires_complete_assertion_not_fixed_label(quote,claim,code):
    assert any(i['code'] == code for i in issues(quote,[record('claims',[claim],quote)]))


def test_genuine_claim_stays_unverified_and_metadata_has_no_provenance_requirement():
    row = record('claims',['Trà số 1 Việt Nam'],'Tuyên bố: Trà số 1 Việt Nam.')
    p = profile(row['quote'],[row])
    assert p['attributes']['claims'] == [dict(text='Trà số 1 Việt Nam',status='unverified',evidence_refs=[])]
    assert [r['path'] for r in p['provenance']] == ['/attributes/claims/0/text']


def test_repair_gets_record_paths_without_values():
    bad = minimal(); add_record(bad, record('name','private-name','private-name'))
    client = Stub(bad,minimal())
    result = analyze_brief('Mộc Trà',client,max_repairs=1)
    repair = json.loads(client.calls[1]['user'])['repair_issues']
    assert any(i['code'] == 'conflicting_record_value' and i['path'] == '/scalar_records/1/value' for i in repair)
    assert any(i['code'] == 'source_quote_not_found' for i in repair)
    assert all(i['explanation'] for i in repair)
    assert 'private-name' not in json.dumps(repair) and result['attempts'] == 2
