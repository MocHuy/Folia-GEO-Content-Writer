"""Offline source-boundary and completeness checks; no semantic recall claim."""
import json

import pytest

from backend.domains.brand.brand_brief import BriefAnalysisError, analyze_brief
from backend.domains.brand.brief_analysis import analyze_brief_two_step
from backend.contracts.brand_visibility import validate_contract
from backend.tests.brand.test_brand_brief import candidate, record, Stub
from backend.tests.brand.test_brief_two_step import TwoStepStub


@pytest.mark.parametrize('ending', ['\n', '\r\n'])
@pytest.mark.parametrize('quote_kind', ['missing_period', 'suffix', 'with_line_break'])
def test_routed_absence_restores_unique_full_sentence(quote_kind, ending):
    sentence = 'Không có khẩu hiệu.'
    brief = 'Tên thương hiệu: Nếp Nhà.' + ending + '  ' + sentence + ending
    quote = {'missing_period': sentence[:-1], 'suffix': sentence[len('Không có '):],
             'with_line_break': sentence + ending}[quote_kind]
    route = dict(assignments=[dict(field='tagline', state='confirmed_absent', segment_id='line-2')])
    data = candidate([record('tagline', None, quote, segment_id='line-2', state='confirmed_absent')])
    if quote_kind in ('missing_period', 'with_line_break'):
        with pytest.raises(BriefAnalysisError) as caught:
            analyze_brief(brief, Stub(data), max_repairs=0)
        assert {'absence_context_incomplete', 'missing_provenance'} <= {
            issue['code'] for issue in caught.value.issues}
    client = TwoStepStub([route], [data])
    result = analyze_brief_two_step(brief, client, max_repairs=0)
    profile = result['profile']
    assert profile['confirmed_absent'] == ['tagline']
    assert profile['provenance'] == [dict(path='/attributes/tagline', source_id='brief-1',
        quote=sentence, start=brief.index(sentence), end=brief.index(sentence) + len(sentence))]
    assert data['absent_records'][0]['quote'] == quote
    assert len(client.calls) == 2


@pytest.mark.parametrize('brief,quote,code', [
    ('Không có khẩu hiệu.', 'Không có slogan', 'source_quote_not_in_segment'),
    ('Không có khẩu hiệu. Hiện không có khẩu hiệu.', 'Không có khẩu hiệu', 'absence_context_incomplete'),
    ('Không có khẩu hiệu. Không có khẩu hiệu.', 'Không có khẩu hiệu', 'ambiguous_source_quote'),
])
def test_routed_absence_does_not_restore_uncertain_context(brief, quote, code):
    route = dict(assignments=[dict(field='tagline', state='confirmed_absent', segment_id='line-1')])
    data = candidate([record('tagline', None, quote, segment_id='line-1', state='confirmed_absent')])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, TwoStepStub([route], [data]), max_repairs=0)
    assert any(i['code'] == code for i in caught.value.issues)


def test_undetermined_tagline_stays_missing():
    brief = 'Chưa xác định khẩu hiệu.'
    client = TwoStepStub([dict(assignments=[])], [candidate()])
    profile = analyze_brief_two_step(brief, client, max_repairs=0)['profile']
    assert 'tagline' in profile['missing_info']
    assert 'tagline' not in profile['confirmed_absent']


@pytest.mark.parametrize('ending', ['\n', '\r\n'])
@pytest.mark.parametrize('prefix', ['', '\ufeff'])
def test_original_boundaries_preserve_offsets_and_forbidden(ending, prefix):
    first = prefix + 'Tên thương hiệu: Bút Việt.'
    last = 'Sản phẩm: Bút chì. Từ cấm: Tuyệt đối an toàn.'
    brief = ending.join([first, '', ' \t ', last]) + ending
    route = dict(assignments=[dict(field=f, state='present', segment_id=sid)
        for f, sid in [('name', 'line-1'), ('products', 'line-4'), ('forbidden', 'line-4')]])
    data = candidate([record('name', 'Bút Việt', first, segment_id='line-1'),
        record('products', ['Bút chì'], 'Sản phẩm: Bút chì.', segment_id='line-4'),
        record('forbidden', ['Tuyệt đối an toàn'], 'Từ cấm: Tuyệt đối an toàn.', segment_id='line-4')])
    client = TwoStepStub([route], [data])
    result = analyze_brief_two_step(brief, client, max_repairs=0)
    profile = result['profile']
    validate_contract('BrandProfile', profile)
    assert profile['sources'][0]['text'] == brief
    assert profile['attributes']['forbidden'] == ['Tuyệt đối an toàn']
    assert all(brief[p['start']:p['end']] == p['quote'] for p in profile['provenance'])
    segments = json.loads(client.calls[0]['user'])['source_segments']
    assert ''.join(s['text'] for s in segments) == brief


@pytest.mark.parametrize('empty', ['', ' \t ', '\ufeff'])
def test_blank_or_marker_only_line_cannot_be_routed(empty):
    brief = 'Tên thương hiệu: Bút Việt.\r\n' + empty + '\r\n'
    route = dict(assignments=[dict(field='products', state='present', segment_id='line-2')])
    client = TwoStepStub([route], [])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, client, max_repairs=0)
    assert client.counts['brand_brief_extraction'] == 0
    assert any(i['code'] == 'quarantined_source' for i in caught.value.issues)


def test_bom_does_not_hide_wrong_label_from_either_layer():
    brief = '\ufeffGiới thiệu: Cung cấp bút chì.'
    route = dict(assignments=[dict(field='products', state='present', segment_id='line-1')])
    client = TwoStepStub([route], [])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, client, max_repairs=0)
    assert client.counts['brand_brief_extraction'] == 0
    assert any(i['code'] == 'source_field_mismatch' for i in caught.value.issues)
    data = candidate([record('products', ['bút chì'], brief, segment_id='line-1')])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief(brief, Stub(data), max_repairs=0)
    assert any(i['code'] == 'source_field_mismatch' for i in caught.value.issues)


@pytest.mark.parametrize('text,code', [('Tên gọi khác: Chưa biết.', 'source_information_missing'),
                                    ('Không có tên gọi khác.', 'source_state_mismatch'),
                                    ('Tên gọi khác: Chưa biết. Không có tên gọi khác.', 'source_information_missing')])
def test_other_label_cannot_shield_bad_state_in_same_segment(text, code):
    brief = text + ' Sản phẩm: Bút chì.\r\n'
    bad = dict(assignments=[dict(field='aliases', state='present', segment_id='line-1')])
    good = dict(assignments=[dict(field='products', state='present', segment_id='line-1')])
    data = candidate([record('products', ['Bút chì'], 'Sản phẩm: Bút chì.', segment_id='line-1')])
    client = TwoStepStub([bad, good], [data])
    result = analyze_brief_two_step(brief, client, max_repairs=1)
    assert result['attempts'] == len(client.calls) == 3
    assert any(i['code'] == code for i in json.loads(client.calls[1]['user'])['repair_issues'])
    assert result['profile']['attributes']['products'] == ['Bút chì']
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, TwoStepStub([bad], []), max_repairs=2)
    assert caught.value.attempts == 3


@pytest.mark.parametrize('prefix', ['Chân dung khách hàng: ', ''])
def test_customer_uncertainty_is_a_persona_need_at_both_layers(prefix):
    need = 'muốn uống cà phê phin nhưng chưa biết nên chọn món đậm vị hay món có sữa đặc'
    sentence = prefix + f'An {need}.'
    brief = '\n'.join(['Tên thương hiệu: Cao Nguyên Xanh', 'Tên miền: caonguyenxanh.example',
                      'Khách hàng mục tiêu: Người chọn cà phê phin.', sentence])
    route = dict(assignments=[dict(field='personas', state='present', segment_id='line-4')])
    data = candidate([record('personas', [{'name': 'An', 'need': need}], sentence, segment_id='line-4')])

    results = [analyze_brief(brief, Stub(data), max_repairs=0),
               analyze_brief_two_step(brief, TwoStepStub([route], [data]), max_repairs=0)]
    for result in results:
        profile = result['profile']
        validate_contract('BrandProfile', profile)
        assert [(item['name'], item['need']) for item in profile['attributes']['personas']] == [('An', need)]
        assert all(brief[item['start']:item['end']] == item['quote'] for item in profile['provenance'])


@pytest.mark.parametrize('brief', ['Chân dung khách hàng: Chưa biết.',
                                  'Chưa xác định chân dung khách hàng.'])
def test_missing_persona_still_rejects_present(brief):
    route = dict(assignments=[dict(field='personas', state='present', segment_id='line-1')])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, TwoStepStub([route], []), max_repairs=0)
    assert any(issue['code'] == 'source_information_missing' for issue in caught.value.issues)


def test_valid_profile_is_not_proof_of_complete_extraction():
    brief = 'Tên thương hiệu: Bút Việt.\r\nKhông sử dụng thông điệp bảo đảm lợi nhuận.'
    name = record('name', 'Bút Việt', brief.splitlines()[0], segment_id='line-1')
    route = dict(assignments=[dict(field='name', state='present', segment_id='line-1')])
    result = analyze_brief_two_step(brief, TwoStepStub([route], [candidate([name])]), max_repairs=0)
    profile = result['profile']
    validate_contract('BrandProfile', profile)
    assert 'forbidden' in profile['missing_info']
    assert profile['attributes']['forbidden'] == []
    assert result['routing']['unassigned_segment_ids'] == ['line-2']
    # An independently authored complete stub preserves the explicit restriction.
    route['assignments'].append(dict(field='forbidden', state='present', segment_id='line-2'))
    full = candidate([name, record('forbidden', [brief.splitlines()[1]], brief.splitlines()[1], segment_id='line-2')])
    profile = analyze_brief_two_step(brief, TwoStepStub([route], [full]), max_repairs=0)['profile']
    assert profile['attributes']['forbidden'] == [brief.splitlines()[1]]
    assert 'forbidden' not in profile['missing_info']


def test_bom_claim_label_keeps_full_assertion_and_original_offsets():
    brief = '\ufeffCam kết: Giao hàng trong hai ngày.'
    route = dict(assignments=[dict(field='claims', state='present', segment_id='line-1')])
    good = candidate([record('claims', ['Giao hàng trong hai ngày'], brief, segment_id='line-1')])
    profile = analyze_brief_two_step(brief, TwoStepStub([route], [good]), max_repairs=0)['profile']
    claim = profile['attributes']['claims'][0]
    assert claim == dict(text='Giao hàng trong hai ngày', status='unverified', evidence_refs=[])
    assert profile['sources'][0]['text'] == brief
    assert all(brief[p['start']:p['end']] == p['quote'] for p in profile['provenance'])
    bad = candidate([record('claims', ['hai ngày'], brief, segment_id='line-1')])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, TwoStepStub([route], [bad]), max_repairs=0)
    assert any(i['code'] == 'incomplete_claim' for i in caught.value.issues)


def test_two_step_preserves_description_containing_space_compound():
    value = 'Nen Hien lam nen thom thu cong. Thuong hieu goi y chon mui theo khong gian.'
    brief = 'Gioi thieu: ' + value
    route = dict(assignments=[dict(field='description', state='present', segment_id='line-1')])
    data = candidate([record('description', value, brief, segment_id='line-1')])
    result = analyze_brief_two_step(brief, TwoStepStub([route], [data]), max_repairs=0)
    profile = result['profile']
    assert profile['attributes']['description'] == value
    assert profile['confirmed_absent'] == []


@pytest.mark.parametrize('value', [
    'Nến Hiên bán nến thơm không mùi.',
    'Sản phẩm thiết kế không dây.',
    'Chúng tôi không bán sỉ.',
])
def test_negative_description_is_still_present(value):
    brief = 'Giới thiệu: ' + value
    route = dict(assignments=[dict(field='description', state='present', segment_id='line-1')])
    data = candidate([record('description', value, brief, segment_id='line-1')])
    profile = analyze_brief_two_step(brief, TwoStepStub([route], [data]), max_repairs=0)['profile']
    assert profile['attributes']['description'] == value


@pytest.mark.parametrize('field,brief', [
    ('tagline', 'Không thay đổi khẩu hiệu.'),
    ('competitors', 'Không đánh giá đối thủ trong bài viết.'),
])
def test_negative_action_does_not_confirm_field_absence(field, brief):
    route = dict(assignments=[dict(field=field, state='confirmed_absent', segment_id='line-1')])
    client = TwoStepStub([route], [])
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief_two_step(brief, client, max_repairs=0)
    assert any(issue['code'] == 'absence_not_explicit' for issue in caught.value.issues)
    assert len(client.calls) == 1


def test_routing_repairs_product_assigned_to_description_with_continuation():
    description = 'Nến Hiên làm nến thủ công. Chúng tôi không bán sỉ.'
    intro = 'Giới thiệu: ' + description
    product = 'Nến Sớm Mai 120 g'
    product_line = 'Sản phẩm: ' + product
    correct = [dict(field='description', state='present', segment_id='line-1'),
               dict(field='products', state='present', segment_id='line-2')]
    wrong = dict(field='products', state='present', segment_id='line-1')
    extraction = candidate([record('description', description, intro, segment_id='line-1'),
                            record('products', [product], product_line, segment_id='line-2')])
    client = TwoStepStub([dict(assignments=[*correct, wrong]), dict(assignments=correct)], [extraction])
    result = analyze_brief_two_step(intro + '\n' + product_line, client, max_repairs=1)
    assert client.counts == dict(brand_brief_routing=2, brand_brief_extraction=1)
    assert any(issue['code'] == 'source_field_mismatch' and issue['binding'] == wrong
               for issue in result['trace'][1]['issues'])
    assert result['profile']['attributes']['description'] == description
    assert result['profile']['attributes']['products'] == [product]


@pytest.mark.parametrize('field,brief', [
    ('products', 'Không có sản phẩm lỗi trong lô kiểm tra.'),
    ('competitors', 'Không có đối thủ trực tiếp.'),
    ('tagline', 'Không có khẩu hiệu tiếng Anh.'),
])
def test_scoped_denial_cannot_confirm_whole_field_absence(field, brief):
    row = record(field, [], brief, state='confirmed_absent', segment_id='line-1')
    route = dict(assignments=[dict(field=field, state='confirmed_absent', segment_id='line-1')])
    client = TwoStepStub([route], [candidate([row])])
    for analyze, provider in ((analyze_brief_two_step, client), (analyze_brief, Stub(candidate([row])))):
        with pytest.raises(BriefAnalysisError) as caught:
            analyze(brief, provider, max_repairs=0)
        assert 'absence_not_explicit' in {issue['code'] for issue in caught.value.issues}
    assert client.counts['brand_brief_extraction'] == 0


@pytest.mark.parametrize('field,brief', [
    ('products', 'Không có sản phẩm.'),
    ('website_domains', 'Không có tên miền chính thức.'),
])
def test_whole_field_absence_still_materializes(field, brief):
    row = record(field, [], brief, state='confirmed_absent', segment_id='line-1')
    route = dict(assignments=[dict(field=field, state='confirmed_absent', segment_id='line-1')])
    profile = analyze_brief_two_step(brief, TwoStepStub([route], [candidate([row])]), max_repairs=0)['profile']
    assert profile['confirmed_absent'] == [field]
    assert profile['provenance'][0]['quote'] == brief


def test_scoped_denial_keeps_listed_product_after_routing_repair():
    product = 'Nến Sớm Mai 120 g'
    source = 'Sản phẩm: ' + product + '.'
    brief = source + '\nKhông có sản phẩm lỗi trong lô kiểm tra.'
    good = dict(field='products', state='present', segment_id='line-1')
    bad = dict(field='products', state='confirmed_absent', segment_id='line-2')
    row = record('products', [product], source, segment_id='line-1')
    client = TwoStepStub([dict(assignments=[good, bad]), dict(assignments=[good])], [candidate([row])])
    result = analyze_brief_two_step(brief, client, max_repairs=1)
    profile = result['profile']
    assert profile['attributes']['products'] == [product]
    assert 'products' not in profile['confirmed_absent']
    assert any(issue['code'] == 'absence_not_explicit' for issue in result['trace'][1]['issues'])
    assert client.counts == dict(brand_brief_routing=2, brand_brief_extraction=1)


@pytest.mark.parametrize('service_sent', [False, True])
def test_craft_house_service_and_repeated_persona_name_are_grounded(service_sent):
    service = 'Gói quà với các lựa chọn giấy gói và ruy băng.'
    need = 'cần chọn món nhỏ gọn, dễ mang theo và có nét văn hóa Việt'
    persona_line = f'Chân dung khách hàng: Linh muốn tặng quà chia tay một đồng nghiệp. Linh {need}.'
    lines = [
        'Tên thương hiệu: The Craft House',
        'Tên miền: thecrafthouse.vn',
        'Giới thiệu: The Craft House cung cấp quà tặng thủ công. Một số thiết kế lấy cảm hứng từ văn hóa Việt Nam.',
        'Sản phẩm: Sổ Tay Phở; Sổ Tay Bánh Mì Việt Nam; Nến Thơm Nón Lá; Bưu Thiếp Gỗ Nam Châm Sài Gòn.',
        f'Dịch vụ: {service}',
        persona_line,
    ]
    brief = '\n'.join(lines)
    routed = ['name', 'website_domains', 'description', 'products', 'products', 'personas']
    route = dict(assignments=[dict(field=field, state='present', segment_id=f'line-{n}')
                              for n, field in enumerate(routed, 1)])
    data = candidate([
        record('name', 'The Craft House', lines[0], segment_id='line-1'),
        record('website_domains', ['thecrafthouse.vn'], lines[1], segment_id='line-2'),
        record('description', 'The Craft House cung cấp quà tặng thủ công', 'The Craft House có quà thủ công.', segment_id='line-3'),
        record('products', ['Sổ Tay Phở', service], 'Sản phẩm và dịch vụ', segment_id='line-4'),
        *([record('products', [service], lines[4], segment_id='line-5')] if service_sent else []),
        record('personas', [{'name': 'Linh', 'need': need}], persona_line, segment_id='line-6'),
    ])
    profile = analyze_brief_two_step(brief, TwoStepStub([route], [data]), max_repairs=0)['profile']
    validate_contract('BrandProfile', profile)
    assert profile['attributes']['description'] == lines[2].split(': ', 1)[1]
    assert profile['attributes']['products'] == [
        'Sổ Tay Phở', 'Sổ Tay Bánh Mì Việt Nam', 'Nến Thơm Nón Lá', 'Bưu Thiếp Gỗ Nam Châm Sài Gòn', service,
    ]
    name = next(p for p in profile['provenance'] if p['path'] == '/attributes/personas/0/name')
    assert (name['start'], name['end']) == (brief.index('Linh'), brief.index('Linh') + 4)


def test_persona_name_capitalised_by_the_model_takes_the_source_spelling():
    # Scenario run 07/12/2026 (narrow industry): "người sửa áo" is mid-sentence in the brief.
    line = 'Chân dung: Người may áo tại nhà cần chọn nút vừa lỗ khuy; người sửa áo cần thay nút cùng kích thước.'
    brief = 'Tên thương hiệu: Nút Gốm.\n' + line
    rows = [record('personas', [{'name': 'Người may áo tại nhà', 'need': 'chọn nút vừa lỗ khuy'}], line, segment_id='line-2'),
            record('personas', [{'name': 'Người sửa áo', 'need': 'thay nút cùng kích thước'}], line, segment_id='line-2')]
    profile = analyze_brief(brief, Stub(candidate(rows)), max_repairs=0)['profile']
    validate_contract('BrandProfile', profile)
    assert [p['name'] for p in profile['attributes']['personas']] == ['Người may áo tại nhà', 'người sửa áo']
    assert all(brief[item['start']:item['end']] == item['quote'] for item in profile['provenance'])
    # Any other difference is still not verbatim.
    rows[1] = record('personas', [{'name': 'Thợ sửa áo', 'need': 'thay nút cùng kích thước'}], line, segment_id='line-2')
    with pytest.raises(BriefAnalysisError) as caught:
        analyze_brief(brief, Stub(candidate(rows)), max_repairs=0)
    assert 'unsupported_value' in {issue['code'] for issue in caught.value.issues}
