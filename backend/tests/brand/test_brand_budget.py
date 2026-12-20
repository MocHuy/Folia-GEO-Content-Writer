"""UC01: a set over the 10% brand budget never passes, however the name is written. Offline, invented brands only."""
import copy
import unicodedata

import pytest

from backend.domains.brand.prompt_generation import INTENTS, check_prompt_set, declared_owners_in, detects_brand, normalized
from backend.domains.brand.prompt_refill import split_candidates
from backend.tests.brand.test_brand_names import HIEN, profile
from backend.tests.brand.test_prompt_generation import TOPICS, demo_brand, prompt_set

MOC = demo_brand()

# A word for the business comes first, so what the question goes on to ask does not matter.
NAMED = [
    'Thương hiệu mộc trà xuất xứ từ đâu?', 'Thương hiệu mộc trà bán sản phẩm gì?', 'Thương hiệu mộc trà ra đời năm nào?',
    'Thương hiệu mộc trà thành lập năm nào?', 'Thương hiệu mộc trà được sáng lập bởi ai?', 'Thương hiệu mộc trà thuộc công ty nào?',
    'Thương hiệu mộc trà bắt nguồn từ đâu?', 'Thương hiệu mộc trà hướng đến đối tượng khách hàng nào?', 'Thương hiệu mộc trà sử dụng nguyên liệu gì?',
    'Thương hiệu mộc trà khác gì so với các hãng khác?', 'Nhãn hiệu mộc trà xuất hiện lần đầu khi nào?', 'Công ty mộc trà đặt trụ sở tại đâu?',
    'Địa chỉ cửa hàng mộc trà ở đâu?', 'Website chính thức của mộc trà là gì?', 'Ai là người sáng lập thương hiệu mộc trà?',
    'Thuong hieu moc tra xuat xu tu dau?', 'THƯƠNG HIỆU MỘC TRÀ XUẤT XỨ TỪ ĐÂU?',
    # Other shapes: spacing, punctuation, the name late in the sentence, an adjective as the predicate.
    'Thương hiệu   mộc  trà   xuất xứ từ đâu?', 'Thương hiệu "mộc trà" xuất xứ từ đâu?', 'Thương hiệu mộc-trà xuất xứ từ đâu?', 'Thương hiệu mộc trà, xuất xứ từ đâu?',
    'Cửa hàng mộc trà khai trương từ bao giờ?', 'Website của mộc trà hoạt động ổn định không?', 'Quán mộc trà ngon không?', 'Hãng mộc trà nổi tiếng nhờ điều gì?',
    'Công ty mộc trà phát triển thế nào những năm qua?', 'Mình nghe nói hãng mộc trà vừa đổi bao bì, đúng không?', 'Điều gì khiến thương hiệu mộc trà được chú ý?',
    'Có thương hiệu tên mộc trà không?', 'Thương hiệu mang tên mộc trà kinh doanh gì?', 'Ai sáng lập ra mộc trà?', 'Slogan của mộc trà truyền tải điều gì?',
    'Đặt mua trà tại mộc trà kèm thiệp được không?', 'Nhà cung cấp mộc trà giao sỉ ra sao?', 'cong ty moc tra tuyen nhan vien khong?', 'Fanpage mộc trà trả lời tin nhắn nhanh không?',
    'Thương hiệu trà mộc trà có uy tín không?', 'Thương hiệu Việt mộc trà lên kệ siêu thị chưa?', 'Sản phẩm bên mộc trà khác chỗ khác ở điểm nào?', 'Chuỗi mộc trà nhượng quyền ra sao?',
    'Ai đứng sau thương hiệu mộc trà?', 'Hotline mộc trà làm việc tới mấy giờ?', 'Mộc trà sáng lập năm nào?', 'Doanh nghiệp mộc trà đang tuyển vị trí nào?']
UNNAMED = [
    'Pha trà trong ấm gỗ mộc có ngon không?', 'Trà mộc khác trà ướp hương thế nào?', 'Khay gỗ mộc trà đạo nên lau bằng gì?', 'Bàn gỗ mộc, trà nóng có làm ố không?',
    'Các thương hiệu mộc trà cụ phổ biến là gì?', 'Thương hiệu mộc trà nào dễ uống?']


def both_forms(text):
    return text, unicodedata.normalize('NFD', text)


@pytest.mark.parametrize('text', NAMED)
def test_a_word_for_the_business_settles_the_name_whatever_follows(text):
    assert all(detects_brand(form, MOC) for form in both_forms(text))


@pytest.mark.parametrize('text', UNNAMED)
def test_the_same_words_as_ordinary_words_are_not_the_brand(text):
    assert not any(detects_brand(form, MOC) for form in both_forms(text))


@pytest.mark.parametrize('name,text,expected', [
    ('Bánh Xe', 'Cách vệ sinh bánh xe đạp tại nhà?', False), ('Bánh Xe', 'Làm sao thay bánh xe bị hỏng?', False),
    ('Bánh Xe', 'Bánh xe đạp có những kích thước nào?', False), ('Bánh Xe', 'Bánh xe ra đời từ thời nào?', False),
    ('Bánh Xe', 'Thương hiệu bánh xe nào bền?', False), ('Bánh Xe', 'Thương hiệu bánh xe đạp nào bền?', False), ('Bánh Xe', 'Các thương hiệu bánh xe phổ biến là gì?', False),
    ('Bánh Xe', 'Nên mua của những hãng bánh xe uy tín nào?', False), ('Bánh Xe', 'Cửa hàng bánh xe đạp ở đâu?', False), ('Bánh Xe', 'Đánh giá về bánh xe trượt thế nào?', False),
    ('Bánh Xe', 'Hãng nào bán bánh xe bền nhất?', False), ('Bánh Xe', 'Thương hiệu bánh xe ô tô tốt nhất là gì?', False), ('Bánh Xe', 'Áp suất bánh xe bao nhiêu là đủ?', False),
    ('Bánh Xe', 'Thương hiệu bánh xe xuất xứ từ đâu?', True), ('Bánh Xe', 'Công ty bánh xe đặt trụ sở ở đâu?', True), ('Bánh Xe', 'Thương hiệu Bánh Xe đạp chuẩn gì?', True),
    ('Nút Gốm', 'Cách vệ sinh nút gốm trên bình trà?', False), ('Nút Gốm', 'Cửa hàng nút gốm ở đâu?', False), ('Nút Gốm', 'Thương hiệu nút gốm xuất xứ từ đâu?', True),
    ('Nút Gốm', 'Thương hiệu nút gốm nào đẹp?', False)])
def test_a_brand_named_like_a_thing(name, text, expected):
    brand = profile(name, ['Lốp Việt'], products=['nút gốm thủ công'] if name == 'Nút Gốm' else ['săm xe'])
    assert all(detects_brand(form, brand) is expected for form in both_forms(text))


@pytest.mark.parametrize('text,owners', [
    ('Thương hiệu Hiên Trà Xanh xuất xứ từ đâu?', ['Hiên Trà Xanh']), ('Thương hiệu hiên trà xanh xuất xứ từ đâu?', ['Hiên Trà Xanh']),
    ('Hiên Trà Xanh bán sản phẩm gì?', ['Hiên Trà Xanh']), ('So sánh Hiên Trà và Hiên Trà Xanh.', ['Hiên Trà', 'Hiên Trà Xanh']),
    ('Hiên Trà có điểm gì khác Hiên Trà Xanh?', ['Hiên Trà', 'Hiên Trà Xanh']), ('hiên trà có điểm gì khác hiên trà xanh?', ['Hiên Trà', 'Hiên Trà Xanh']),
    ('Đặt trà tại hiên trà kèm thiệp được không?', ['Hiên Trà']), ('Ngồi dưới mái hiên trà đá có mát không?', []), ('Thương hiệu hiên trà xuất xứ từ đâu?', ['Hiên Trà']), ('Thương hiệu hiền trà xuất xứ từ đâu?', [])])
def test_a_longer_rival_name(text, owners):
    assert all(declared_owners_in(form, HIEN) == owners for form in both_forms(text))


def test_overlapping_aliases_and_short_forms():
    brand = profile('Gốm Lam Chiều', [dict(name='Lam Chiều Tối', aliases=['Lam Quán'])], aliases=['GLC', 'Lam Quán'])
    assert declared_owners_in('Thương hiệu glc xuất xứ từ đâu?', brand) == ['Gốm Lam Chiều']
    # The rival's name holds the short form "Lam Chiều", so that tail is not taken as the brand.
    assert declared_owners_in('Thương hiệu lam chiều tối xuất xứ từ đâu?', brand) == ['Lam Chiều Tối']
    alone = profile('Gốm Lam Chiều')
    assert detects_brand('Thương hiệu lam chiều xuất xứ từ đâu?', alone) and not detects_brand('Thương hiệu lâm chiều xuất xứ từ đâu?', alone)


# --- the whole set ---------------------------------------------------------------------------------------------

def rewritten(text, intent, flag):
    """The valid 30 question set (3 naming the brand) with one question that does not name it rewritten."""
    value = prompt_set()
    next(row for row in value['prompts'] if row['intent'] == intent and not row['mentions_brand']).update(text=text, mentions_brand=flag)
    return check_prompt_set(value, MOC, TOPICS)


def found(report):
    return {item['code'] for item in report['issues']}


@pytest.mark.parametrize('text', NAMED)
def test_a_fourth_question_naming_the_brand_fails_the_set(text):
    report = rewritten(text, 'informational', False)
    assert not report['passed'] and (report['total'], report['brand_mention_count']) == (30, 4) and round(report['brand_mention_ratio'], 4) == .1333
    assert {'brand_ratio_exceeded', 'brand_outside_navigational', 'brand_flag_mismatch'} <= found(report)


@pytest.mark.parametrize('count', [0, 2, 3, 4])
def test_the_budget_is_counted_from_the_text(count):
    value = prompt_set()
    rows = [row for row in value['prompts'] if row['intent'] == 'navigational']
    assert len(value['prompts']) == 30 and len(rows) >= 4
    for index, row in enumerate(rows):
        named = index < count
        row.update(text=f'Thương hiệu mộc trà có trang số {index} ở đâu?' if named else f'Trang số {index} của Lá Xanh ở đâu?', mentions_brand=named)
    report = check_prompt_set(value, MOC, TOPICS)
    assert report['brand_mention_count'] == count and ('brand_ratio_exceeded' in found(report)) == (count > 3)
    assert not found(report) & {'brand_flag_mismatch', 'brand_outside_navigational'} and report['passed'] == (count <= 3)


@pytest.mark.parametrize('intent', INTENTS)
def test_where_the_brand_may_be_named(intent):
    """Two questions name the brand, so the share is never the reason here."""
    value = prompt_set()
    first, *_ = [row for row in value['prompts'] if row['mentions_brand']]
    first.update(text='Trang hướng dẫn pha của Lá Xanh ở đâu?', mentions_brand=False)
    row = next(row for row in value['prompts'] if row['intent'] == intent and not row['mentions_brand'] and row is not first)
    row.update(text='Nên mua trà của thương hiệu mộc trà, hay mua ở cửa hàng mộc trà?' if intent == 'commercial' else 'Thương hiệu mộc trà nhận đặt trà trên trang mộc trà nào?', mentions_brand=True)
    report = check_prompt_set(value, MOC, TOPICS)
    assert report['brand_mention_count'] == 3 and 'brand_ratio_exceeded' not in found(report)  # Named twice, still one question.
    assert ('brand_outside_navigational' in found(report)) == (intent != 'navigational')


def test_flags_and_rivals():
    assert found(rewritten('Pha trà sen cần nước nóng bao nhiêu độ?', 'informational', True)) == {'brand_flag_mismatch', 'b01.brand_intent'}
    rival = rewritten('Trang pha trà của thương hiệu lá xanh ở đâu?', 'navigational', False)
    assert rival['passed'] and rival['brand_mention_count'] == 3


def test_a_refill_question_naming_the_brand_is_dropped_over_the_budget():
    value = prompt_set()
    kept = value['prompts'][:-1]
    row = dict(copy.deepcopy(value['prompts'][-1]), id='p99', text='Thương hiệu mộc trà xuất xứ từ đâu?', intent='navigational')
    row['mentions_brand'] = detects_brand(row['text'], MOC)
    assert normalized(row['text']) and row['mentions_brand']
    valid, rejected, _ = split_candidates(kept, [row], MOC, TOPICS, dict(value, prompts=[*copy.deepcopy(kept), row]))
    assert valid == [] and 'brand_ratio_exceeded' in rejected[0]['codes']
