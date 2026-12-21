"""UC01: a set over the 10% brand budget never passes, however the name is written. Offline, invented brands only."""
import copy
import time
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
# The word for the business and the name are in different clauses, or the name is told of among businesses.
ACROSS = [
    'Trong các thương hiệu, mộc trà đứng thứ mấy?', 'Trong số các thương hiệu trà Việt Nam, mộc trà được thành lập khi nào?', 'Thương hiệu: mộc trà có xuất xứ từ đâu?',
    # Other punctuation, spacing and accents.
    'Trong các thương hiệu; mộc trà đứng thứ mấy?', 'Trong các thương hiệu – mộc trà đứng thứ mấy?', 'Trong các thương hiệu,mộc trà đứng thứ mấy?', 'Trong các thương hiệu ,  mộc   trà  đứng thứ mấy?',
    'trong cac thuong hieu, moc tra dung thu may?', 'Thuong hieu: moc tra co xuat xu tu dau?', 'TRONG CÁC THƯƠNG HIỆU, MỘC TRÀ ĐỨNG THỨ MẤY?', 'Trong các thương hiệu，mộc trà đứng thứ mấy？',
    'Thương hiệu (mộc trà) có xuất xứ từ đâu?', 'Thương hiệu - mộc trà - có xuất xứ từ đâu?', 'Thương hiệu [mộc trà] của nước nào?', 'Thương hiệu “trà mộc trà” ra đời khi nào?', 'Thương hiệu:\u00a0mộc\u00a0trà xuất xứ từ đâu?',
    'Cửa hàng: mộc trà nằm ở đâu?', 'Tên thương hiệu: mộc trà. Xuất xứ từ đâu?', 'Tôi đang tìm hiểu một thương hiệu trà. mộc trà ra đời năm nào?',
    # Other sentences.
    'Trong các thương hiệu thì mộc trà đứng thứ mấy?', 'Trong số những thương hiệu trà thảo mộc ở Việt Nam, liệu mộc trà có nổi bật không?', 'Nói về thương hiệu trà Việt, mộc trà có gì đặc biệt?',
    'Khi nhắc đến các hãng trà, mộc trà được biết đến nhờ điều gì?', 'Với các thương hiệu trà hiện nay, mộc trà đang ở vị trí nào?', 'So với các thương hiệu khác, mộc trà có gì nổi bật?',
    'Trong các cửa hàng trà ở Đà Lạt, mộc trà có gì đặc biệt?', 'Mộc trà đứng thứ mấy trong các thương hiệu trà?', 'Mộc trà có phải thương hiệu Việt không?', 'Mộc trà có gì khác so với các thương hiệu khác?',
    'Các thương hiệu như mộc trà có đáng thử không?', 'Trong các thương hiệu trà Việt Nam mộc trà xếp hạng mấy?', 'Thương hiệu trà thảo mộc Việt Nam mộc trà ra đời khi nào?', 'Trong các thương hiệu trà, có nên chọn mộc trà không?',
    'Thương hiệu trà Việt, mộc trà, ra đời khi nào?', 'Trong danh sách thương hiệu trà uy tín có mộc trà không?', 'Nếu muốn mua trà của thương hiệu Việt, mộc trà có đáng thử không?',
    # Own counterexamples, written after the first version of the fix.
    'Mộc trà, thương hiệu trà Việt, ra đời năm nào?', 'Mộc trà (thương hiệu trà) xuất xứ từ đâu?', 'Mộc trà: thương hiệu này của nước nào?', 'Mộc trà thuộc nhóm thương hiệu nào?', 'Về mộc trà, thương hiệu này ra đời khi nào?',
    'Bạn biết gì về các thương hiệu trà, nhất là mộc trà?', 'Các thương hiệu trà Việt, trong đó có mộc trà, ra đời khi nào?', 'Trong các thương hiệu, trà của mộc trà có ngon không?', 'Trong số thương hiệu trà, đâu là điểm mạnh của mộc trà?',
    'Khi mua trà thương hiệu Việt, mộc trà có phù hợp không?', 'Trong các thương hiệu trà, tôi nên mua mộc trà hay không?', 'Trong số các đối thủ, mộc trà đứng thứ mấy?', 'Đơn vị sản xuất trà, mộc trà, có trụ sở ở đâu?',
    'Thương hiệu/mộc trà xuất xứ từ đâu?', 'Thương hiệu... mộc trà xuất xứ từ đâu?', 'Thương hiệu\nmộc trà xuất xứ từ đâu?', 'Ai cũng nói mộc trà là thương hiệu tốt, có thật không?', 'Nhắc tới các hãng trà thảo mộc là nhắc tới mộc trà, đúng không?', 'mộc trà\u200b đứng thứ mấy trong các thương hiệu?',
    'Trong các thương hiệu, mộc-trà đứng thứ mấy?', 'trong cac cong ty tra viet nam, moc tra thanh lap khi nao?',
    'Giữa hàng loạt thương hiệu trà, điều gì làm mộc trà khác biệt?', 'Trong các thương hiệu trà, có mộc trà không?', 'Thương hiệu nào đứng đầu, có phải mộc trà không?', 'Trong các thương hiệu kể trên, chỉ mộc trà có trà gừng phải không?',
    'Mộc trà được xếp vào hàng thương hiệu nào?', 'Mộc trà lọt top thương hiệu nào?', 'Cửa hàng trà (mộc trà) đóng cửa lúc mấy giờ?', 'Trong các thương hiệu trà, người ta xếp mộc trà ở đâu?']
NAMED += ACROSS
UNNAMED = [
    'Pha trà trong ấm gỗ mộc có ngon không?', 'Trà mộc khác trà ướp hương thế nào?', 'Khay gỗ mộc trà đạo nên lau bằng gì?', 'Bàn gỗ mộc, trà nóng có làm ố không?',
    'Các thương hiệu mộc trà cụ phổ biến là gì?', 'Thương hiệu mộc trà nào dễ uống?',
    'Trong các thương hiệu, mộc trà nào dễ uống?', 'Trong các thương hiệu, mộc trà cụ gồm những gì?', 'Trong các thương hiệu gỗ, trà đạo dùng gỗ mộc trà cụ nào?',
    'Thương hiệu nào dùng gỗ mộc, trà của họ có thơm không?', 'Trong các thương hiệu, trà mộc đứng thứ mấy?', 'Thương hiệu: trà mộc xuất xứ từ đâu?',
    'Trong các thương hiệu, mộc, trà sen hay trà lài ngon hơn?', 'Trong các thương hiệu, mộc trạ đứng thứ mấy?', 'Trong các loại trà, mộc trà có vị thế nào?', 'Khay gỗ, mộc trà cụ và ấm nên mua ở cửa hàng nào?']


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
    ('Nút Gốm', 'Thương hiệu nút gốm nào đẹp?', False),
    # The business in another clause: the name as a member of it, then the thing that is sold, fitted or asked for.
    ('Bánh Xe', 'Trong các thương hiệu, bánh xe đứng thứ mấy?', True), ('Bánh Xe', 'Thương hiệu: bánh xe có xuất xứ từ đâu?', True), ('Nút Gốm', 'Trong các thương hiệu, nút gốm đứng thứ mấy?', True), ('Nút Gốm', 'Thương hiệu: nút gốm có xuất xứ từ đâu?', True),
    ('Bánh Xe', 'Trong các thương hiệu, bánh xe nào bền nhất?', False), ('Bánh Xe', 'Trong các thương hiệu, bánh xe của hãng nào bền?', False), ('Bánh Xe', 'Trong các thương hiệu xe, bánh xe loại nào bền?', False),
    ('Bánh Xe', 'Khi chọn hãng lốp, bánh xe có cần thay cùng lúc không?', False), ('Bánh Xe', 'Ở các cửa hàng, bánh xe có giá bao nhiêu?', False), ('Bánh Xe', 'Nếu mua chính hãng, bánh xe được bảo hành bao lâu?', False),
    ('Bánh Xe', 'Trong các cửa hàng, bánh xe thường được bày ở đâu?', False), ('Bánh Xe', 'Trong các thương hiệu, hãng nào bán bánh xe bền nhất?', False), ('Bánh Xe', 'Thương hiệu lốp, bánh xe đạp nào bền?', False),
    ('Bánh Xe', 'Bánh xe mua ở cửa hàng nào rẻ?', False), ('Bánh Xe', 'Neu mua hang online, banh xe co duoc doi tra khong?', False), ('Bánh Xe', 'Bánh xe khác nhau thế nào giữa các hãng?', False),
    ('Bánh Xe', 'Khi ghé cửa hàng, bánh xe nên được kiểm tra thế nào?', False), ('Nút Gốm', 'Trong các thương hiệu bình trà, nút gốm có bền không?', False), ('Bánh Xe', 'Bánh xe của hãng này khác gì so với các hãng khác?', False),
    ('Bánh Xe', 'Trong các hãng, thay bánh xe ở đâu rẻ?', False), ('Bánh Xe', 'Hãng nào có lốp tốt, bánh xe nhẹ?', False), ('Bánh Xe', 'Trong các thương hiệu xe đạp, đường kính bánh xe là bao nhiêu?', False),
    ('Bánh Xe', 'Các hãng như bánh xe có giao hàng không?', True), ('Bánh Xe', 'Bánh xe có phải là hãng của Việt Nam không?', True), ('Bánh Xe', 'Tôi mua xe của hãng lớn, bánh xe bị mòn nhanh thì sao?', False),
    ('Bánh Xe', 'Cửa hàng sửa xe, thay bánh xe hết bao nhiêu?', False), ('Bánh Xe', 'Trong các cửa hàng phụ tùng, bánh xe được phân loại ra sao?', False), ('Bánh Xe', 'So với các hãng khác, bánh xe đạp bền không?', False),
    ('Bánh Xe', 'Bánh xe bị mòn thì mang tới cửa hàng được không?', False), ('Nút Gốm', 'Trong các cửa hàng, nút gốm giá bao nhiêu?', False), ('Nút Gốm', 'Trong số thương hiệu, nút gốm thành lập khi nào?', True)])
def test_a_brand_named_like_a_thing(name, text, expected):
    brand = profile(name, ['Lốp Việt'], products=['nút gốm thủ công'] if name == 'Nút Gốm' else ['săm xe'])
    assert all(detects_brand(form, brand) is expected for form in both_forms(text))


@pytest.mark.parametrize('text,owners', [
    ('Thương hiệu Hiên Trà Xanh xuất xứ từ đâu?', ['Hiên Trà Xanh']), ('Thương hiệu hiên trà xanh xuất xứ từ đâu?', ['Hiên Trà Xanh']),
    ('Hiên Trà Xanh bán sản phẩm gì?', ['Hiên Trà Xanh']), ('So sánh Hiên Trà và Hiên Trà Xanh.', ['Hiên Trà', 'Hiên Trà Xanh']),
    ('Hiên Trà có điểm gì khác Hiên Trà Xanh?', ['Hiên Trà', 'Hiên Trà Xanh']), ('hiên trà có điểm gì khác hiên trà xanh?', ['Hiên Trà', 'Hiên Trà Xanh']),
    ('Đặt trà tại hiên trà kèm thiệp được không?', ['Hiên Trà']), ('Ngồi dưới mái hiên trà đá có mát không?', []), ('Thương hiệu hiên trà xuất xứ từ đâu?', ['Hiên Trà']), ('Thương hiệu hiền trà xuất xứ từ đâu?', []),
    ('Trong các thương hiệu, hiên trà đứng thứ mấy?', ['Hiên Trà']), ('Trong các thương hiệu, hiên trà xanh đứng thứ mấy?', ['Hiên Trà Xanh']), ('Thương hiệu: hiên trà xanh có xuất xứ từ đâu?', ['Hiên Trà Xanh']),
    ('Trong các thương hiệu, hiên trà xanh và Vườn Sớm bên nào lâu đời?', ['Hiên Trà Xanh', 'Vườn Sớm']), ('Quán có sân, hiên trà ngoài trời có che mưa không?', []),
    ('Trong các thương hiệu, hiên trà và hiên trà xanh bên nào lâu đời hơn?', ['Hiên Trà', 'Hiên Trà Xanh']), ('Trong các thương hiệu, hiền trà đứng thứ mấy?', []), ('Khi tới cửa hàng, hiên trà có mát không?', [])])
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


def test_a_long_question_is_read_quickly():
    """The patterns must not backtrack for long on words that repeat."""
    started = time.perf_counter()
    for text in ('mộc trà ' + 'có thể ' * 400, 'trong các thương hiệu ' * 100 + ', mộc trà', 'như ' * 400 + 'mộc trà'):
        detects_brand(text, MOC)
    assert time.perf_counter() - started < 5
