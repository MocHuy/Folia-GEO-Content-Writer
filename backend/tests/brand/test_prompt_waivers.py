"""When B03 may accept a question the quality review failed. Offline: rows marked "stored" are real
review replies from saved runs (05/12 to 12/12/2026); the others are written counterexamples."""
import copy
import json

import pytest

from backend.domains.brand.prompt_diversity import minor_plan_issues, with_owner, without_brand
from backend.domains.brand.prompt_generation import (PromptGenerationError, detects_brand, generate_prompts, off_topic_fix,
                                                     repair_goal, waived_criteria)
from backend.domains.brand.prompt_review import CRITERIA
from backend.tools.demos.prompt_generation_demo import TOPICS, demo_brand
from backend.tests.brand.test_generation_targeted_repairs import setup_case
from backend.tests.brand.test_prompt_diversity import IntentStub

CHOOSE, BREW = 'Chọn hạt cà phê rang cho người mới.', 'Pha cà phê phin tại nhà.'
NOTEBOOK = 'Chọn sổ ghi bài và lên lịch học.'


def brand(name, products, competitors=()):
    return dict(attributes=dict(name=name, aliases=[], products=list(products), description=None, personas=[],
                                competitors=[dict(name=item, aliases=[]) for item in competitors]))


COFFEE = brand('Mây Rang', ['hạt Robusta rang mộc 250 g 95000 đồng', 'cà phê xay sẵn'], ['Hạt Nâu', 'Rang Xưa', 'Phin Sớm'])
NOTES = brand('Nếp Giấy', ['sổ A5 kẻ dòng 40000 đồng', 'sổ bìa cứng'], ['Sổ Mây', 'Góc Vở', 'Trang Nhỏ'])
REPAIR_SHOP = brand('Bánh Xe', ['thay lốp 120000 đồng', 'sửa phanh', 'vệ sinh xích'], ['Xe Nhanh'])
BUTTONS = brand('Nút Gốm', ['nút tròn 2 lỗ', 'nút dẹt', 'nút phủ men'])
INFORMATION = brand('Góc Nghề', [], ['Sổ Nghề'])
BULLETIN = brand('Góc Nghề', ['bản tin nghề gốm'])


def judged(text, intent, topic, owner, failing, reason, topics=None, observed=None):
    judgment = dict(id='p1', observed_intent=observed or intent, reason=reason, **{key: 'pass' for key in CRITERIA})
    judgment.update({key: 'fail' for key in failing})
    return waived_criteria(dict(id='p1', text=text, intent=intent, topic=topic), judgment, owner, topics or [topic])


G, U, I = 'grounded_presuppositions', 'useful_on_topic', 'intent'


@pytest.mark.parametrize('text, topic, owner, failing, reason', [
    # Stored, waived before 13/12/2026 although the reviewer said the competitor was fine and the topic was not.
    ('Trang hướng dẫn pha cà phê phin tại nhà của Hạt Nâu ở đâu?', CHOOSE, COFFEE, [U],
     "Hỏi trang của đối thủ 'Hạt Nâu' là hợp lệ, nhưng nội dung cần tìm là 'trang hướng dẫn pha phin' thuộc topic "
     "'Pha cà phê phin tại nhà', không phải 'Chọn hạt cà phê rang cho người mới' đã gán."),
    ('Trang giới thiệu các loại hạt cà phê rang của Rang Xưa ở đâu?', BREW, COFFEE, [U],
     "Hỏi trang của đối thủ 'Rang Xưa' là hợp lệ, nhưng nội dung cần tìm thuộc topic chọn hạt."),
    ('Trang chính sách đổi trả của Hạt Nâu ở đâu?', CHOOSE, COFFEE, [U],
     "Câu hỏi trang chính sách đổi trả của đối thủ Hạt Nâu, không thuộc topic 'Chọn hạt cà phê rang cho người mới'."),
    # Counterexamples: naming our brand in the reason does not put the page on the topic.
    ('Trang tuyển dụng của Hạt Nâu ở đâu?', CHOOSE, COFFEE, [U], 'Trang tuyển dụng lệch topic chọn hạt của Mây Rang.'),
    ('Trang hướng dẫn pha cà phê phin của Hạt Nâu ở đâu?', CHOOSE, COFFEE, [U], 'Lệch topic chọn hạt của Mây Rang.'),
    # Counterexamples: a presupposition nobody has shown, with or without a word about the website.
    ('Trang đổi sổ cũ lấy sổ mới miễn phí của Sổ Mây ở đâu?', NOTEBOOK, NOTES, [G], 'Chưa có căn cứ Sổ Mây có chương trình đổi sổ miễn phí.'),
    ('Trang đổi sổ cũ lấy sổ mới miễn phí của Sổ Mây ở đâu?', NOTEBOOK, NOTES, [I, G],
     'Không nêu website của Sổ Mây, và chương trình đổi sổ không có căn cứ.'),
    ('Trang chọn sổ của Sổ Mây ở đâu?', NOTEBOOK, NOTES, [G], ''),
    ('Trang chọn sổ của Sổ Mây ở đâu?', NOTEBOOK, NOTES, ['natural_clear', G], 'Không nêu website của Sổ Mây.'),
])
def test_a_competitor_name_does_not_excuse_a_real_fault(text, topic, owner, failing, reason):
    assert judged(text, 'navigational', topic, owner, failing, reason, [CHOOSE, BREW] if owner is COFFEE else None) == []


@pytest.mark.parametrize('text, topic, owner, failing, reason', [
    # Stored: the reviewer itself read the question as navigational and only missed the owner's website.
    ('Trang sản phẩm của Sổ Mây nằm ở đâu?', NOTEBOOK, NOTES, [I, G],
     "Hỏi 'nằm ở đâu' nhưng không nêu website của Sổ Mây; tiền giả định thiếu đích điều hướng cụ thể."),
    ('Trang hướng dẫn pha cà phê phin của Phin Sớm ở đâu trên website?', BREW, COFFEE, [I, G],
     'Hỏi trang hướng dẫn của Phin Sớm nhưng không nêu website của ai, không xác định được đích điều hướng cụ thể.'),
    ('Trang thông tin sản phẩm sổ của Góc Vở nằm ở đâu?', NOTEBOOK, NOTES, [I], 'Navigational nhưng không nêu website của ai.'),
    # The confusion the waiver exists for: the page is on topic and only its owner is not us.
    ('Trang hướng dẫn chọn sổ của Góc Vở ở đâu?', NOTEBOOK, NOTES, [U], 'Câu lệch topic vì trang không thuộc Nếp Giấy.'),
    ('Trang hướng dẫn chọn sổ của Góc Vở ở đâu?', NOTEBOOK, NOTES, [U, G], 'Trang không thuộc Nếp Giấy.'),
])
def test_a_reviewer_confused_about_the_owner_is_still_overruled(text, topic, owner, failing, reason):
    assert judged(text, 'navigational', topic, owner, failing, reason) == [key for key in CRITERIA if key in failing]


SELLER = 'Không nêu nhà bán hay đơn cụ thể, nên không thể xác định ngữ cảnh giao dịch.'


@pytest.mark.parametrize('text, owner, failing, reason', [
    # Stored, waived before 13/12/2026: orders already placed, which the review policy rejects.
    ('Làm sao gửi yêu cầu đổi trả nút màu mộc đã mua?', BUTTONS, [I, G], SELLER),
    ('Làm sao hủy đơn đặt nút dẹt đã tạo?', BUTTONS, [I, G], SELLER),
    ('Làm sao kiểm tra trạng thái đơn đặt nút phủ men?', BUTTONS, [I, G], SELLER),
    # Nothing in the profile is for sale, or the goods are not the brand's.
    ('Đặt mua tài liệu nghề gốm rồi trả tiền khi nhận hàng thế nào?', INFORMATION, [G], SELLER),
    ('Đặt mua tài liệu nghề gốm rồi trả tiền khi nhận hàng thế nào?', BULLETIN, [G],
     'Không nêu người bán; tổ chức chỉ phát hành thông tin, không bán hàng.'),
    ('Làm sao đặt mua bút máy online?', NOTES, [G], 'Không nêu người bán.'),
    # A service has no delivery, cash on delivery or returns.
    ('Thay lốp xe thì trả tiền khi nhận hàng thế nào?', REPAIR_SHOP, [G], 'Không nêu người bán.'),
    ('Làm sao đặt giao nhanh lốp xe trong ngày?', REPAIR_SHOP, [G], 'Không nêu người bán.'),
    ('Làm sao gửi yêu cầu đổi trả sau khi sửa phanh?', REPAIR_SHOP, [I, G], 'Không nêu người bán.'),
    ('Làm sao đặt lịch hẹn mua sổ A5?', NOTES, [G], 'Không nêu người bán.'),
    # The reviewer doubts the offer itself, not the missing name.
    ('Làm sao áp mã giảm giá khi đặt sổ bìa cứng?', NOTES, [G],
     "Không rõ hệ thống có mã giảm giá hay không; tiền giả định 'áp mã giảm giá' chưa có căn cứ trong hồ sơ."),  # Stored.
    ('Làm sao đặt mua sổ bìa cứng online?', NOTES, [G], ''),
])
def test_a_purchase_that_does_not_fit_the_brand_is_not_waived(text, owner, failing, reason):
    assert judged(text, 'transactional', 'Chọn sản phẩm.', owner, failing, reason) == []


@pytest.mark.parametrize('text, owner', [
    ('Làm sao đặt mua sổ bìa cứng online?', NOTES),
    ('Đặt sổ kẻ dòng thì trả tiền khi nhận hàng thế nào?', NOTES),
    ('Làm sao đặt lịch hẹn sửa phanh online?', REPAIR_SHOP),
    ('Tôi muốn đặt sổ bìa cứng làm quà thì điền thông tin nào?', NOTES),
])
def test_a_purchase_that_fits_the_brand_needs_no_named_seller(text, owner):
    assert judged(text, 'transactional', 'Chọn sản phẩm.', owner, [I, G], 'Không nêu người bán hay đơn hàng cụ thể.') == [I, G]


@pytest.mark.parametrize('text, description, accepted', [
    # A brief may leave the product list empty and name goods with their prices in the description.
    ('Làm sao đặt mua túi gừng sả online?', 'Lá Nhà bán trà đóng túi. Sản phẩm gồm Gừng Sả (túi 60 g, 78.000 đồng).', True),
    ('Làm sao đặt mua bút máy online?', 'Lá Nhà bán trà đóng túi. Sản phẩm gồm Gừng Sả (túi 60 g, 78.000 đồng).', False),
    ('Làm sao đặt mua túi gừng sả online?', 'Lá Nhà chia sẻ cách pha trà gừng sả tại nhà.', False),
    ('Làm sao hủy đơn túi gừng sả đã đặt?', 'Lá Nhà bán Gừng Sả giá 78.000 đồng.', False),
])
def test_goods_priced_in_the_description_count_when_the_product_list_is_empty(text, description, accepted):
    owner = brand('Lá Nhà', [])
    owner['attributes']['description'] = description
    assert judged(text, 'transactional', 'Chọn trà.', owner, [I, G], 'Không nêu người bán.') == ([I, G] if accepted else [])


@pytest.mark.parametrize('reason, accepted', [('Trang không thuộc Mộc Trà, không nêu website của Lá Xanh.', True),
                                              ('Chưa có căn cứ Lá Xanh có trang này.', False)])
def test_generation_and_rescue_apply_the_same_guard(reason, accepted):
    """p16 fails every review. The first pass, the repairs and the rescue must agree on it."""
    value, groups, labels = setup_case()
    candidate = copy.deepcopy({key: value[key] for key in ('brand_profile', 'topics', 'prompts')})
    page = 'Trang hướng dẫn pha trà của Lá Xanh ở đâu, bản {}?'
    texts = [page.format(number) for number in range(1, 12)]
    labels.update({text: 'navigational' for text in texts})

    class Reviewer(IntentStub):
        rescues, rounds = 0, 0

        def json(self, **kwargs):
            if kwargs['name'] == 'prompt_quality_review':
                rows = json.loads(kwargs['user'])['candidates']
                # Wording fails until the rescue, so an accepted row can only come from the rescue path.
                return dict(data=dict(judgments=[dict(id=row['id'], observed_intent=row['intent'], **{key: 'pass' for key in CRITERIA}) | (
                    dict(grounded_presuppositions='fail', natural_clear='pass' if self.rescues else 'fail', reason=reason)
                    if row['id'] == 'p16' else dict(reason='')) for row in rows]))
            if kwargs['name'] == 'brand_prompt_replacements':
                self.rounds += 1
                return dict(data=dict(replacements=[dict(text=texts[self.rounds], keywords=['trà'])]))
            if kwargs['name'] == 'brand_prompt_rescue':
                self.rescues += 1
                first = 4 * self.rescues - 1
                return dict(data=dict(rows=[dict(options=[dict(text=text, keywords=['trà']) for text in texts[first:first + 4]])]))
            return super().json(**kwargs)

    client = Reviewer(dict(groups=groups), candidate, labels=labels)
    if accepted:
        result = generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True, review_quality=True)
        assert client.rescues == 1 and result['quality_review']['waived_ids'] == result['quality_review']['rescued_ids'] == ['p16']
        assert next(row for row in result['quality_review']['judgments'] if row['id'] == 'p16')['waived'] == [G]
    else:
        with pytest.raises(PromptGenerationError) as failure:
            generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True, review_quality=True)
        assert client.rescues == 2 and any(item['code'] == 'prompt_quality_mismatch' for item in failure.value.issues)


def test_a_row_failed_as_off_topic_is_repaired_without_its_planned_idea():
    """Web run 13/12/2026: the plan put brewing times under a gift topic. Both repairs got that idea back as
    their goal and wrote it again, so the set failed on three questions."""
    value, groups, labels = setup_case()
    candidate = copy.deepcopy({key: value[key] for key in ('brand_profile', 'topics', 'prompts')})
    texts = [f'Vì sao trà bị đắng khi pha kiểu {number}?' for number in range(1, 12)]
    labels.update({text: 'informational' for text in texts})
    failing = {'p01': 'useful_on_topic', 'p02': 'natural_clear'}
    goals, targets = [], []

    class Reviewer(IntentStub):
        used = 0

        def json(self, **kwargs):
            request = json.loads(kwargs['user'])
            if kwargs['name'] == 'prompt_quality_review':
                return dict(data=dict(judgments=[dict(id=row['id'], observed_intent=row['intent'], reason='', **{
                    key: 'fail' if not targets and failing.get(row['id']) == key else 'pass' for key in CRITERIA})
                    for row in request['candidates']]))
            if kwargs['name'] == 'brand_prompt_replacements':
                goals.append(list(zip(request['repair_goals'], request['repair_feedback'])))
                rows = [dict(text=texts[self.used + number], keywords=['trà']) for number in range(2)]
                self.used += 2
                return dict(data=dict(replacements=rows))
            if kwargs['name'] == 'brand_prompt_rescue':
                targets.extend(request['targets'])
                return dict(data=dict(rows=[dict(options=[dict(text=f'Pha trà lần {row}{option} bị nhạt là do đâu?', keywords=['trà'])
                                                          for option in range(4)]) for row in range(2)]))
            return super().json(**kwargs)

    labels.update({f'Pha trà lần {row}{option} bị nhạt là do đâu?': 'informational' for row in range(2) for option in range(4)})
    result = generate_prompts(demo_brand(), TOPICS, Reviewer(dict(groups=groups), candidate, labels=labels),
                              plan_with_model=True, review_quality=True)
    assert result['report']['passed'] and len(goals) == 2
    for (off_topic, feedback), (clumsy, other) in goals:
        assert 'aspect' not in off_topic and 'answer_goal' not in off_topic and off_topic['brand_name_allowed'] is False
        assert any(value['prompts'][0]['topic'] in fix for fix in feedback['fixes'])
        assert clumsy['aspect'] == 'Aspect 1 của Lá Xanh' and not any('lệch chủ đề' in fix for fix in other['fixes'])
    assert 'aspect' not in targets[0] and targets[1]['aspect'] == 'Aspect 1 của Lá Xanh'


def test_an_order_question_that_is_off_topic_stays_an_order_question():
    """Trial 13/12/2026: six order questions under a comparing topic were rewritten as comparisons."""
    slot = dict(intent='transactional', topic='So sánh trà túi lọc và trà rời', aspect='Mua bộ pha', answer_goal='Cách đặt',
                brand_name_allowed=False)
    failed = dict(useful_on_topic='fail')
    assert repair_goal(slot, failed) == dict(brand_name_allowed=False)
    assert 'không đổi thành câu so sánh' in off_topic_fix(slot) and slot['topic'] in off_topic_fix(slot)
    assert repair_goal(slot, dict(useful_on_topic='pass'))['aspect'] == 'Mua bộ pha'
    page = dict(slot, intent='navigational', owner='Lá Xanh')
    assert repair_goal(page, failed)['aspect'] == 'Mua bộ pha'


def test_a_repeated_question_on_the_last_attempt_still_reaches_the_rescue():
    """Trial 13/12/2026: one repeated row skipped both reviews and the rescue and lost the set."""
    value, groups, labels = setup_case()
    candidate = copy.deepcopy({key: value[key] for key in ('brand_profile', 'topics', 'prompts')})
    repeated = candidate['prompts'][0]['text']
    fresh = [f'Vì sao trà bị nhạt khi pha kiểu {number}?' for number in range(4)]
    labels.update({text: 'informational' for text in fresh})

    class Repeating(IntentStub):
        rescues = 0

        def json(self, **kwargs):
            if kwargs['name'] == 'prompt_quality_review':
                rows = json.loads(kwargs['user'])['candidates']
                return dict(data=dict(judgments=[dict(id=row['id'], observed_intent=row['intent'], reason='',
                                                      **{key: 'pass' for key in CRITERIA}) for row in rows]))
            if kwargs['name'] == 'brand_prompt_replacements':
                return dict(data=dict(replacements=[dict(text=repeated, keywords=['trà'])]))
            if kwargs['name'] == 'brand_prompt_rescue':
                self.rescues += 1
                return dict(data=dict(rows=[dict(options=[dict(text=text, keywords=['trà']) for text in fresh])]))
            return super().json(**kwargs)

    candidate['prompts'][1]['text'] = repeated
    client = Repeating(dict(groups=groups), candidate, labels=labels)
    result = generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True, review_quality=True)
    texts = [row['text'] for row in result['prompt_set']['prompts']]
    assert result['report']['passed'] and client.rescues == 1 and len(set(texts)) == len(texts) == 30


@pytest.mark.parametrize('text, cleaned', [
    ('Đặt mua túi Cúc Mộc của Hiên Trà', 'Đặt mua túi Cúc Mộc'),
    ('Trà của thương hiệu Hiên Trà, loại nào dễ pha', 'Trà, loại nào dễ pha'),
    # One side of a comparison, or nothing left: the model has to rewrite it.
    ('So sánh giá Hiên Trà và Vườn Sớm', 'So sánh giá Hiên Trà và Vườn Sớm'),
    ('Giá Vườn Sớm hay Hiên Trà', 'Giá Vườn Sớm hay Hiên Trà'),
    ('Hiên Trà', 'Hiên Trà'),
])
def test_the_code_removes_a_brand_name_from_a_planned_idea(text, cleaned):
    assert without_brand(text, ['Hiên Trà']) == cleaned


def test_a_page_idea_gets_the_owner_the_server_chose():
    others = ['Hiên Trà', 'Trà Mộc Thềm']
    assert with_owner('Trang hướng dẫn pha trà của Hiên Trà', 'Vườn Sớm', others) == 'Trang hướng dẫn pha trà của Vườn Sớm'
    assert with_owner('Trang hướng dẫn pha trà', 'Vườn Sớm', others) == 'Trang hướng dẫn pha trà của Vườn Sớm'
    assert with_owner('Trang giá của Vườn Sớm', 'Vườn Sớm', others) == 'Trang giá của Vườn Sớm'


@pytest.mark.parametrize('codes, minor', [
    (['intent_semantic_mismatch', 'planning_transactional_repeat'], True),
    (['planning_duplicate_goal', 'planning_brand_budget', 'intent_semantic_mismatch'], True),
    (['intent_semantic_mismatch'] * 4, False),
    (['planning_topic_mismatch'], False), (['planning_navigational_owner'], False), (['planning_empty_goal'], False),
])
def test_only_faults_the_question_step_checks_again_may_leave_the_plan(codes, minor):
    assert minor_plan_issues([dict(code=code, path=f'/slots/{index}/aspect') for index, code in enumerate(codes)]) is minor


def test_other_spellings_of_the_brand_count_once_the_profile_lists_them():
    """A missed mention lets a set past the brand budget ("Lam Chiều", 18/12/2026), so the name typed without
    any accent or with a hyphen counts. Other accents are another word ("Mấy Rang"). Lowercase counts where a
    name stands ("trang của ..."), and everywhere once declared as an alias."""
    profile = brand('Mây Rang', ['cà phê rang'])
    assert all(detects_brand(text, profile) for text in ['Trang của May Rang ở đâu?', 'Trang của Mây-Rang ở đâu?'])
    assert not any(detects_brand(text, profile) for text in ['Giỏ mây rang khô thế nào?', 'Trang của Mấy Rang ở đâu?'])
    assert detects_brand('Trang của may rang ở đâu?', profile) and not detects_brand('Ngày may rang nên mua gì?', profile)
    profile['attributes']['aliases'] = ['may rang']
    assert detects_brand('Trang của may rang ở đâu?', profile) and detects_brand('Ngày may rang nên mua gì?', profile)
    assert detects_brand('Trang của MÂY RANG ở đâu?', profile) and detects_brand('Trang của mây Rang ở đâu?', profile)
