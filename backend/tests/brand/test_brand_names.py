"""UC01: which declared name a question holds, decided by code. Offline, invented brands only."""
import copy
import unicodedata

import pytest

from backend.domains.brand.brand_names import same_brand
from backend.domains.brand.prompt_diversity import plan_mentions, without_brand
from backend.domains.brand.prompt_generation import (brand_entities, check_prompt_set, declared_owners_in, detects_brand,
                                                     has_listed_target, prompt_form_issues)
from backend.tests.brand.test_prompt_generation import TOPICS, prompt_set
from backend.tools.demos.prompt_generation_demo import demo_brand


def profile(name, rivals=(), aliases=(), products=(), description='Cửa hàng nhỏ.'):
    brand = copy.deepcopy(demo_brand())
    brand['attributes'].update(name=name, aliases=list(aliases), products=list(products), description=description,
                               competitors=[dict(id=f'c{i}', **(row if isinstance(row, dict) else dict(name=row, aliases=[])))
                                            for i, row in enumerate(rivals)])
    return brand


HIEN = profile('Hiên Trà', ['Hiên Trà Xanh', 'Vườn Sớm'], products=['trà sen', 'trà lài'])
# Invented for this file, used in no prompt, fixture or eval.
KHOI = profile('Khói Lam', ['Khói Lam Studio', 'Bếp Đồi'], products=['nến thơm'])

MENTIONED = [
    'Website chính thức của hien tra ở đâu?', 'Thương hiệu hiên trà bán sản phẩm gì?', 'Địa chỉ cửa hàng hien tra ở đâu?',
    'Tôi muốn đặt mua trà của hãng hiên trà thì thanh toán thế nào?', 'Sản phẩm của hiên trà gồm những gì?',
    'Hiên trà có bán sản phẩm gì?', 'hiên trà có cửa hàng tại đâu?', 'Chi nhánh hiên trà nào gần nhất?',
    'Mua trà sen của hiên trà giá bao nhiêu?', 'Giá trà sen của hiên trà là bao nhiêu?', 'Đặt mua trà tại hiên trà thế nào?',
    'Chính sách đổi trả của hiên trà ra sao?', 'Dịch vụ gói quà của hiên trà có tốt không?', 'Khách hàng đánh giá về hiên trà thế nào?',
    'So sánh hiên trà với Vườn Sớm', 'Nên mua trà ở Vườn Sớm hay hiên trà?', 'Giữa hiên trà và hiên trà xanh thì nên mua ở đâu?',
    'Ở Đà Lạt, hiên trà có giao hàng không?', 'Trà sen mua ở đâu ngoài cửa hàng hiên trà?', 'Hiên trà mở cửa lúc mấy giờ?',
    'So sánh Hiên Trà với Hiên Trà Xanh có gì khác?', 'Hiên Trà Xanh khác Hiên Trà ở điểm nào?', 'HIÊN TRÀ bán gì?',
    'Cho hỏi giờ mở cửa của hiên trà?', 'Làm sao liên hệ với hiên trà?', 'Trà sen hiên trà có ngon không?', 'Quán trà hiên trà ở đâu?',
    'Thương hiệu trà hiên trà có gì?', 'Hiên trà uy tín không?', 'Voucher hiên trà dùng thế nào?', 'Mình muốn hỏi hiên trà có ship tỉnh không?',
    'Trang của hiên-trà là gì?', 'Hientra có bán trà sen không?', 'Quán “hiên trà” nằm ở đâu?', 'dia chi cua hang hien tra o dau?',
    'mua tra o hien tra duoc khong?', 'Cửa  hàng   hiên   trà ở đâu?', 'Liên hệ hiên trà bằng cách nào?', 'Hiên\u00a0Trà ở đâu?']
NOT_MENTIONED = [
    'Ngồi dưới mái hiên trà đá có mát không?', 'Website của Hiên Trà Xanh ở đâu?', 'Website của hiên trà xanh ở đâu?',
    'Địa chỉ cửa hàng HIÊN TRÀ XANH ở đâu?', 'Thương hiệu hiền trà bán gì?', 'Pha trà ngoài hiên trà có nguội nhanh không?',
    'Ngồi ngoài hiên trà có bị nguội không?', 'ngoi duoi mai hien tra da co mat khong?', 'Cửa hàng hiên trà đá vỉa hè ở đâu?',
    'Hiên trà đạo kiểu Nhật là gì?', 'Làm hiên trà ngoài trời thế nào?', 'Uống trà ở hiên trà nhà mình có thú vị không?',
    'Hiên Trà Xanh có bán trà sen không?', 'Hien Tra Xanh giao hàng thế nào?', 'Kê bàn ở hiên trà sẽ nóng hơn phải không?']


@pytest.mark.parametrize('text', MENTIONED)
def test_the_brand_is_found_where_a_name_stands(text):
    assert detects_brand(text, HIEN) and detects_brand(unicodedata.normalize('NFD', text), HIEN)


@pytest.mark.parametrize('text', NOT_MENTIONED)
def test_an_everyday_phrase_or_a_longer_declared_name_is_not_the_brand(text):
    assert not detects_brand(text, HIEN) and not detects_brand(unicodedata.normalize('NFD', text), HIEN)


@pytest.mark.parametrize('name,text', [
    ('Bánh Xe', 'Vệ sinh bánh xe đạp như thế nào?'), ('Nút Gốm', 'Nút gốm được làm bằng gì?'),
    ('Mứt Gừng', 'Mứt gừng có thể bảo quản bao lâu?'), ('Nút Gốm', 'Nút gốm có bán ở siêu thị không?'),
    ('Nút Gốm', 'Mua nút gốm ở đâu?'), ('Nút Gốm', 'Giá của nút gốm là bao nhiêu?'), ('Nút Gốm', 'Nút gốm có ưu điểm gì?'),
    ('Bánh Xe', 'Trục của bánh xe bị cong thì sao?'), ('Bánh Xe', 'Thương hiệu bánh xe nào bền?'), ('Bánh Xe', 'Đặt tay ở bánh xe có an toàn không?'),
    ('Bánh Xe', 'Shop bán bánh xe ở đâu?'), ('Nút Gốm', 'So sánh nút gốm với nút nhựa thế nào?'), ('Nút Gốm', 'Cửa hàng nào bán nút gốm?'),
    ('Nút Gốm', 'Nút gốm hay nút gỗ bền hơn?'), ('Bánh Xe', 'Bánh xe có bán kèm săm không?')])
def test_a_brand_named_like_a_thing_does_not_turn_the_thing_into_the_brand(name, text):
    assert not detects_brand(text, profile(name, ['Lốp Việt']))


@pytest.mark.parametrize('text,owners', [
    ('Website của Khói Lam Studio ở đâu?', ['Khói Lam Studio']), ('website của khói lam studio ở đâu?', ['Khói Lam Studio']),
    ('Website của khoi lam ở đâu?', ['Khói Lam']), ('Khói Lam và Khói Lam Studio khác nhau chỗ nào?', ['Khói Lam', 'Khói Lam Studio']),
    ('Trang của Bếp Đồi ở đâu?', ['Bếp Đồi']), ('Khói lam chiều có từ đâu?', []), ('Đốt nến có khói lam không?', [])])
def test_nested_names_go_to_the_longest_one(text, owners):
    assert declared_owners_in(text, KHOI) == owners
    assert has_listed_target(text, KHOI) == bool(owners)


def test_a_rival_whose_name_sits_inside_the_brand_name():
    brand = profile('Khói Lam Studio', ['Khói Lam'])
    assert declared_owners_in('Trang của Khói Lam Studio ở đâu?', brand) == ['Khói Lam Studio']
    assert declared_owners_in('Trang của Khói Lam ở đâu?', brand) == ['Khói Lam']
    row = dict(id='p1', text='Đặt nến của Khói Lam Studio thì thanh toán thế nào?', intent='transactional', topic='', persona='')
    assert 'transactional_names_competitor' not in [item['code'] for item in prompt_form_issues([row], brand)]


def test_an_alias_shared_with_a_rival():
    """An official name beats an alias. Two aliases that are the same word name both, so the budget still counts it."""
    brand = profile('Khói Lam', [dict(name='Lam Quán', aliases=['KL'])], aliases=['Lam Quán', 'KL'])
    assert declared_owners_in('Trang của Lam Quán ở đâu?', brand) == ['Lam Quán']
    assert declared_owners_in('Trang của KL ở đâu?', brand) == ['Khói Lam', 'Lam Quán']


def test_a_short_form_and_a_spoken_alias():
    brand = profile('Nến Thơm Khói Lam', ['Khói Chiều'], aliases=['khoilam'])
    assert detects_brand('Cửa hàng khói lam ở đâu?', brand) and detects_brand('khoilam có ship không?', brand)
    assert not detects_brand('Cửa hàng khói chiều ở đâu?', brand)


def test_taking_the_brand_out_of_a_plan_leaves_the_rival_whole():
    others = ['Hiên Trà Xanh']
    assert not plan_mentions('Trang giá của Hiên Trà Xanh', ['Hiên Trà'], others=others)
    assert without_brand('Trang giá của Hiên Trà Xanh', ['Hiên Trà'], others=others) == 'Trang giá của Hiên Trà Xanh'
    assert without_brand('Đặt túi vải của Hiên Trà', ['Hiên Trà'], others=others) == 'Đặt túi vải'


# --- the whole set ---------------------------------------------------------------------------------------------

def checked(text=None, flag=False):
    """The valid demo set, 3 of 30 rows naming the brand, with one informational question rewritten."""
    value = prompt_set()
    if text:
        next(row for row in value['prompts'] if row['intent'] == 'informational').update(text=text, mentions_brand=flag)
    return check_prompt_set(value, demo_brand(), TOPICS)


def test_three_of_thirty_is_within_the_budget():
    report = checked()
    assert report['passed'] and report['brand_mention_count'] == 3


@pytest.mark.parametrize('text', ['Thương hiệu mộc trà bán sản phẩm gì?', 'Địa chỉ cửa hàng mộc trà ở đâu?', 'Chính sách đổi trả của moc tra ra sao?'])
def test_a_fourth_question_naming_the_brand_in_lowercase_fails_the_set(text):
    for flag in (False, True):
        report = checked(text, flag)
        found = {item['code'] for item in report['issues']}
        assert not report['passed'] and report['brand_mention_count'] == 4
        assert {'brand_ratio_exceeded', 'brand_outside_navigational'} <= found and ('brand_flag_mismatch' in found) == (not flag)


def test_a_flag_set_on_a_row_without_the_brand_is_caught():
    report = checked('Pha trà ngoài mái hiên có nguội nhanh không?', True)
    assert 'brand_flag_mismatch' in {item['code'] for item in report['issues']} and report['brand_mention_count'] == 3


# --- a newsroom's brand and a profile ---------------------------------------------------------------------------

@pytest.mark.parametrize('name,same', [
    ('Hiên Trà', True), ('HIÊN TRÀ', True), ('Hien Tra', True), ('Hiên  Trà', True), ('Tiệm Hiên Trà', True), ('Trà quán Hiên Trà', True),
    ('Công ty cổ phần Hiên Trà', True), ('Hiên Trà Store', True), ('Hiên Trà Xanh', False), ('Cửa hàng Hiên Trà Xanh', False), ('Hien Tra Xanh', False),
    ('Trà', False), ('Hiên', False), ('Hiền Trà', False), ('Hiên Trà Studio', False), ('Vườn Sớm', False), ('Quán Trà', False)])
def test_one_brand_is_never_the_other_because_its_name_holds_it(name, same):
    for text in (name, unicodedata.normalize('NFD', name)):
        assert same_brand(dict(name=text), brand_entities(HIEN)) is same


def test_brands_that_share_an_alias_or_an_accent_free_form():
    """Two declared names that read the same once the accents go: the bare form proves neither."""
    brand = profile('Hiên Trà', [dict(name='Hiền Trà', aliases=['HT'])], aliases=['HT', 'Trà Hiên'])
    assert same_brand(dict(name='Trà Hiên'), brand_entities(brand)) and same_brand(dict(name='Quán nhỏ', aliases=['Hiên Trà']), brand_entities(brand))
    assert not any(same_brand(dict(name=name), brand_entities(brand)) for name in ('HT', 'Hien Tra', 'Hiền Trà'))


def test_a_profile_named_with_the_word_for_its_business():
    brand = profile('Tiệm Khói Lam', ['Khói Lam Studio'])
    assert same_brand(dict(name='Khói Lam'), brand_entities(brand)) and not same_brand(dict(name='Khói Lam Studio'), brand_entities(brand))
