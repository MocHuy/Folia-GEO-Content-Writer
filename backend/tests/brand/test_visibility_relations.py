"""UC07: counts written in words and comparisons of the two stores, read against the measured figures.

Every sentence is added to a report that passes, so the issue found can only come from it. Offline, invented data."""
import copy
import itertools

import pytest

from backend.domains.brand import number_words, visibility_claims as claims, visibility_relations as relations, visibility_report as report
from backend.tests.brand.test_visibility_reports import Reporter, faithful, measured, printed, write
from backend.tools.trials.uc07_report_simulated_trial import measure

FELL = " Tỷ lệ tiêu cực giảm."


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """Simulated run: 2 of 9 rated mentions negative Before, 3 of 27 After; 2 and 3 answers of 18 hold them."""
    _, jobs, job, _ = measure(tmp_path_factory.mktemp("relations"), "more_negative_lower_rate", 6)
    data = report.facts(jobs.detail(job), "Nội dung bài viết.")
    draft = faithful(data)
    draft["readings"][0]["meaning"] += FELL
    assert report.verify(draft, data) == []
    return data, draft


def add(draft, text, field="conclusion"):
    """The passing draft with one more sentence in a field a person reads."""
    value = copy.deepcopy(draft)
    if field in ("limitations", "next_steps"):
        value[field].append(text)
    elif field in ("meaning", "cause", "action"):
        value["readings"][0][field] += " " + text
    elif field == "comment":
        value["improved"][0]["comment"] += ". " + text
    else:
        value[field] += " " + text
    return value


def issues(run, text, field="conclusion"):
    data, draft = run
    return report.verify(add(draft, text, field), data)


WRONG_COUNTS = {
    "Kho Trước có ba câu trả lời tiêu cực.": "2 ở kho Trước", "Kho Trước có ba lượt nhắc tiêu cực.": "2 ở kho Trước",
    "Kho Sau có hai câu trả lời tiêu cực.": "3 ở kho Sau", "Kho Sau ghi nhận hai lượt nhắc tiêu cực.": "3 ở kho Sau",
    "Kho Trước có hai mươi bảy lượt nhắc đã được đánh giá.": "9 ở kho Trước", "Kho Sau có chín lượt nhắc đã được đánh giá.": "27 ở kho Sau",
    "Kho Trước có 2 câu trả lời tiêu cực, kho Sau có hai câu trả lời tiêu cực.": "3 ở kho Sau",
    "Số lượt nhắc tiêu cực tăng từ hai lên bốn.": "kho Sau là 3", "Ở kho Sau, ba trên chín lượt nhắc mang giọng tiêu cực.": "9",
    "Số câu trả lời tiêu cực ở kho Trước là ba.": "kho Trước là 2", "Mỗi câu hỏi có mười tám lượt đo.": "3 lượt đo",
    "Phép đo có mười tám tác vụ.": "36", "KHO TRƯỚC CÓ BA CÂU TRẢ LỜI TIÊU CỰC.": "2 ở kho Trước"}
RIGHT_COUNTS = [
    "Kho Trước có hai câu trả lời tiêu cực.", "Kho Sau có ba câu trả lời tiêu cực.", "Kho Trước có hai lượt nhắc tiêu cực.", "Kho Sau có ba lượt nhắc tiêu cực.",
    "Kho Trước có chín lượt nhắc đã được đánh giá.", "Kho Sau có hai mươi bảy lượt nhắc đã được đánh giá.", "Kho Trước có 2 câu trả lời tiêu cực, kho Sau có ba câu trả lời tiêu cực.",
    "Số lượt nhắc tiêu cực tăng từ hai lên ba.", "Phép đo có ba mươi sáu tác vụ.", "Mỗi câu hỏi có ba lượt đo ở mỗi kho.",
    # Words that look like counts and are none.
    "Một số câu trả lời tiêu cực cần đọc kỹ hơn.", "Một vài trường hợp chưa rõ.", "Bài chỉ là một phần nguyên nhân có thể có.", "Cần đọc kết quả một cách thận trọng.",
    "Bài được viết trong năm nay.", "Không thể kết luận về danh tiếng.", "Không đủ dữ liệu về trích dẫn.", "Hai kho dùng cùng bộ câu hỏi.", "Có ba bước cải thiện.",
    "Cả hai câu trả lời tiêu cực này đều nói giao chậm.", "Một câu trả lời tiêu cực có thể nhắc thương hiệu nhiều lần."]


@pytest.mark.parametrize("text,fact", WRONG_COUNTS.items())
def test_a_wrong_count_in_words_is_caught_with_the_right_figure(run, text, fact):
    found = issues(run, text)
    assert found and any(fact in item["message"] for item in found), found


@pytest.mark.parametrize("text", RIGHT_COUNTS)
def test_a_right_count_in_words_passes(run, text):
    assert issues(run, text) == []


WRONG_RELATIONS = [
    "Tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước.", "Tỷ lệ tiêu cực ở kho Sau gấp 2 lần kho Trước.", "Tỷ lệ tiêu cực ở kho Sau gấp ba kho Trước.",
    "Tỷ lệ tiêu cực ở kho Trước bằng một nửa kho Sau.", "Tỷ lệ tiêu cực tăng 50%.", "Tỷ lệ tiêu cực giảm 90%.", "Tỷ lệ tiêu cực tăng từ 11,11% lên 22,22%.",
    "Số lượt nhắc tiêu cực giảm từ 3 xuống 2.", "Số lượt nhắc tiêu cực ở kho Sau gấp đôi kho Trước.", "Kho Sau có số lượt nhắc tiêu cực bằng một nửa kho Trước.",
    "Tỷ lệ tiêu cực không thay đổi.", "Tỷ lệ tiêu cực đã tăng mạnh.", "Tỷ lệ tiêu cực vẫn giữ nguyên.", "Tỷ lệ tiêu cực ở kho Sau cao hơn kho Trước.",
    # Other orders, other words, the claim after a doubt about something else.
    "So với kho Trước, tỷ lệ tiêu cực ở kho Sau cao gấp đôi.", "Kho Sau gấp đôi kho Trước về tỷ lệ tiêu cực.", "Tỷ lệ tiêu cực ở kho Trước thấp hơn kho Sau.",
    "Tỷ lệ tiêu cực ở hai kho bằng nhau.", "Chưa rõ nguyên nhân, nhưng tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước.", "Số lượt nhắc tiêu cực tăng gấp đôi.",
    "Điều cần lưu ý là tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước.", "Lượt nhắc tiêu cực tăng ít, còn tỷ lệ thì tăng gấp đôi.", "Số lượt nhắc tiêu cực tăng. Tỷ lệ này ở kho Sau gấp đôi kho Trước.",
    "Số lượt nhắc tiêu cực ở kho Sau cao hơn 50% so với kho Trước, còn tỷ lệ tiêu cực cao hơn 50%.", "Không có bằng chứng về giá và tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước.",
    "Lượt nhắc thương hiệu ở kho Sau gấp đôi kho Trước.", "Lượt nhắc thương hiệu tăng 100%.", "Sắc thái ở kho Sau gấp đôi kho Trước.", "Trích dẫn website tăng gấp đôi.",
    "Tỷ lệ tiêu cực chỉ còn một phần ba so với kho Trước.", "Kho Sau có tỷ lệ tiêu cực 22,22%.", "Tỷ lệ tiêu cực không giảm một nửa.", "Kho Sau có thêm bài nên tỷ lệ tiêu cực tăng gấp đôi.",
    # Own review of 21/12/2026.
    "Sau khi thêm bài, tỷ lệ tiêu cực nhích lên.", "Một nửa số lượt nhắc ở kho Sau là tiêu cực.", "Phần lớn câu trả lời ở kho Sau mang giọng tiêu cực.", "Lượt nhắc thương hiệu tăng gấp ba, từ chín lên hai mươi lượt.",
    "Số câu trả lời nhắc thương hiệu ở kho Sau gấp đôi kho Trước.", "Rõ ràng là tỷ lệ tiêu cực ở kho Sau không hề thấp hơn kho Trước.", "Độ nổi bật tăng 33%.", "Tỷ lệ tiêu cực giảm ba lần.",
    "Kho Trước có tỷ lệ tiêu cực thấp bằng một nửa kho Sau.", "Trong mười tám câu trả lời ở kho Sau, bốn câu tiêu cực.", "Số lượt nhắc tiêu cực hầu như không thay đổi.",
    "Số lượt nhắc tiêu cực tăng thêm hai lượt.", "Tỷ lệ tiêu cực giảm chỉ một phần tư.", "Mỗi câu hỏi được hỏi năm lần ở mỗi kho.", "Phép đo gồm chín câu hỏi.", "Kho Trước có nhiều lượt nhắc tiêu cực hơn kho Sau.",
    "Kho Sau có ít lượt nhắc thương hiệu hơn kho Trước.", "Kho Sau: tỷ lệ tiêu cực gấp đôi.", "Nhận xét tiêu cực gấp rưỡi và tỷ lệ cũng gấp rưỡi.",
    "Tỷ lệ tiêu cực đã nhân đôi.", "Lượt nhắc thương hiệu nhân đôi ở kho Sau.", "So với kho Trước, tỷ lệ tiêu cực ở kho Sau gấp hai lần."]
RIGHT_RELATIONS = [
    "Tỷ lệ tiêu cực ở kho Trước gấp đôi kho Sau.", "Tỷ lệ tiêu cực ở kho Sau bằng một nửa kho Trước.", "Tỷ lệ tiêu cực giảm một nửa.", "Tỷ lệ tiêu cực giảm khoảng 50%.",
    "Tỷ lệ tiêu cực giảm 11,11 điểm phần trăm.", "Tỷ lệ tiêu cực giảm từ 22,22% xuống 11,11%.", "Số lượt nhắc tiêu cực tăng từ 2 lên 3.", "Số lượt nhắc tiêu cực tăng 50%.",
    "Số lượt nhắc tiêu cực ở kho Sau gấp rưỡi kho Trước.", "Tỷ lệ tiêu cực giảm dù số lượt nhắc tiêu cực tăng.",
    "So với kho Trước, tỷ lệ tiêu cực ở kho Sau chỉ bằng một nửa.", "Kho Trước gấp đôi kho Sau về tỷ lệ tiêu cực.", "Tỷ lệ tiêu cực ở kho Trước cao hơn kho Sau.",
    "Tỷ lệ tiêu cực ở kho Sau thấp hơn một nửa so với kho Trước.", "Lượt nhắc thương hiệu ở kho Sau gấp ba kho Trước.", "Lượt nhắc thương hiệu tăng gấp 3 lần.",
    "Số lượt nhắc tiêu cực tăng nhưng chiếm tỷ trọng thấp hơn trong tổng số lượt nhắc đã được đánh giá.", "Số lượt nhắc tiêu cực tăng, trong khi tỷ lệ tiêu cực giảm một nửa.",
    "Tỷ trọng lượt nhắc không thay đổi.", "Tỷ trọng lượt nhắc ở hai kho bằng nhau.", "Kho Sau có tỷ lệ tiêu cực 11,11%.", "Tỷ lệ tiêu cực ở kho Sau không gấp đôi kho Trước.",
    # An aim, a doubt, a condition or advice claims no result.
    "Mục tiêu tiếp theo là tăng gấp đôi lượt trích dẫn.", "Nên thử tăng số câu hỏi lên gấp đôi.", "Chưa thể kết luận tỷ lệ tiêu cực tăng gấp đôi.",
    "Không có bằng chứng cho thấy lượt nhắc tăng gấp đôi.", "Nếu tỷ lệ tiêu cực giảm một nửa thì cần kiểm tra lại.", "Một số câu trả lời chưa có đủ dữ liệu.",
    "Nên thực hiện thêm ba lần đo.", "Cần bổ sung hai nguồn đáng tin cậy.", "Có thể thử nghiệm thêm một phương án khác.", "Nếu tăng số câu hỏi, tỷ lệ tiêu cực có thể gấp đôi.",
    # Own review of 21/12/2026.
    "Ở kho Sau, cứ chín lượt nhắc thì có một lượt tiêu cực.", "Phần lớn lượt nhắc ở kho Sau là tích cực.", "Tỷ lệ tiêu cực của kho Trước cao gấp hai lần kho Sau.", "Dù tỷ lệ tiêu cực giảm, số lượt nhắc tiêu cực vẫn tăng gấp rưỡi.",
    "Độ nổi bật tăng từ 0,5 lên 0,83, tức tăng khoảng 66%.", "Tỷ lệ tiêu cực giảm hai lần.", "Trong mười tám câu trả lời ở kho Sau, ba câu tiêu cực.", "Theo dõi xem tỷ lệ tiêu cực có tăng gấp đôi không.",
    "Tỷ lệ tiêu cực tăng gấp đôi là điều chưa thể kết luận.", "Nên đặt mục tiêu tỷ lệ tiêu cực giảm thêm một nửa.", "Có năm câu trả lời tiêu cực trên cả hai kho.",
    "Số lượt nhắc tiêu cực tăng thêm một lượt.", "Kho Sau có nhiều lượt nhắc tiêu cực hơn kho Trước.", "Phép đo gồm sáu câu hỏi.", "Mỗi câu hỏi được hỏi ba lần ở mỗi kho.", "Giá tăng gấp đôi vào dịp Tết theo một câu trả lời.",
    "Nhận xét tiêu cực gấp rưỡi nhưng tỷ lệ chỉ bằng một nửa.", "Lượt nhắc tăng ba lần trong khi số câu hỏi giữ nguyên.", "Tỷ lệ tiêu cực ở kho Sau không bằng kho Trước.",
    "Lượt nhắc thương hiệu đã nhân ba.", "Chân dung nhân viên văn phòng chưa được hỏi đủ."]


@pytest.mark.parametrize("text", WRONG_RELATIONS)
def test_a_wrong_relation_is_caught(run, text):
    found = issues(run, text)
    assert found and {item["code"] for item in found} <= {"relation_claim", "direction_claim", "figure_mismatch", "percent_unit", "answer_unit", "count_unit", "unknown_number", "question_count"}, found


@pytest.mark.parametrize("text", RIGHT_RELATIONS)
def test_a_right_relation_passes(run, text):
    assert issues(run, text) == []


@pytest.mark.parametrize("field", ["conclusion", "limitations", "next_steps", "meaning", "cause", "action", "comment"])
def test_every_field_a_person_reads_is_checked(run, field):
    wrong = ("Tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước.", "Kho Trước có ba câu trả lời tiêu cực.")
    for text in wrong:
        found = issues(run, text, field)
        assert len(found) == 1 and text.rstrip(".") in found[0]["message"], (field, found)
    for text in ("Tỷ lệ tiêu cực ở kho Sau bằng một nửa kho Trước.", "Kho Trước có hai câu trả lời tiêu cực."):
        assert issues(run, text, field) == [], field


def test_the_issue_gives_the_sentence_and_both_figures(run):
    [found] = issues(run, "Tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước.")
    assert found["code"] == "relation_claim" and "22,22% ở kho Trước" in found["message"] and "11,11% ở kho Sau" in found["message"] and "0,5 lần" in found["message"]


def test_words_quoted_from_an_answer_are_not_the_reports_own_claim(run):
    data, draft = run
    said = "tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước"
    told = add(draft, f"Một câu trả lời viết \"{said}\".")
    assert [item["code"] for item in report.verify(told, data)] == ["relation_claim"]  # Nothing read says so: it is the report's claim.
    read = copy.deepcopy(data)
    read["tone_evidence"][0]["sentences"].append(said.capitalize() + ".")
    assert report.verify(told, read) == []


@pytest.mark.parametrize("text,kept", [
    ("", True), ("Cần quan tâm đến tỷ lệ tiêu cực.", True), ("Nên theo dõi tỷ lệ trong lần đo sau.", True), ("Chưa rõ tỷ lệ tiêu cực có giảm hay không.", True),
    ("Tỷ lệ tiêu cực giảm.", False), ("Số lượt nhắc tiêu cực tăng từ 2 lên 3, nhưng tỷ lệ giảm từ 22,22% xuống 11,11%.", False),
    ("Lượt nhắc tiêu cực tăng, trong khi tỷ lệ tiêu cực giảm một nửa.", False), ("Tỷ lệ tiêu cực ở kho Sau bằng một nửa kho Trước.", False),
    ("Số lượt nhắc tiêu cực tăng nhưng chiếm tỷ trọng thấp hơn trong tổng số lượt nhắc đã được đánh giá.", False),
    ("Tỷ lệ tiêu cực ở kho Trước là 22,22%, ở kho Sau là 11,11%.", False),
    # Real report 22/12/2026: the doubt is about the brand's image, the rate is its stated reason.
    ("Chưa đủ bằng chứng để kết luận hình ảnh thương hiệu xấu hơn vì tỷ lệ tiêu cực giảm từ 22,22% xuống 11,11%.", False)])
def test_a_rate_that_fell_must_be_told_not_only_named(run, text, kept):
    data, draft = run
    value = copy.deepcopy(draft)
    value["readings"][0]["meaning"] = f"Hai chỉ số đi ngược chiều. {text}".strip()
    assert ("negative_rate_left_out" in {item["code"] for item in report.verify(value, data)}) is kept


# --- the arithmetic, over invented figures --------------------------------------------------------------------

def table(before, after):
    tone = {phase: {"positive": "0", "neutral": str(90 - count), "negative": str(count), "unrated": "4", "rated": "90", "answers": "90", "negative_answers": str(count),
                    "negative_rate": claims.shown(100 * count / 90)} if count is not None else {} for phase, count in (("before", before), ("after", after))}
    return {"metrics": [{"metric": "sentiment", "before": "-0,2", "after": "0,4", "delta": "+0,6", "std_before": "0", "std_after": "0"}], "signals": {"tone": tone}}


@pytest.mark.parametrize("before,after", list(itertools.product([0, 1, 2, 3, 30, 45, None], repeat=2)))
def test_every_pair_of_counts(before, after):
    """The right sentence passes and the others do not, whatever the two counts are; none is claimed over nothing."""
    data = table(before, after)

    def wrong(text):
        return bool(relations.relation_claims([text], data))
    if None in (before, after):
        return  # Facts without this figure: nothing to compare with, and nothing raises.
    name = "Số lượt nhắc tiêu cực ở kho Sau"
    assert wrong(f"{name} gấp đôi kho Trước.") == (before == 0 or after != 2 * before)
    assert wrong(f"{name} bằng một nửa kho Trước.") == (before == 0 or 2 * after != before)
    assert wrong(f"{name} bằng kho Trước.") == (before != after)
    assert wrong("Tỷ lệ tiêu cực ở kho Trước gấp đôi kho Sau.") == (after == 0 or before != 2 * after)
    assert wrong("Số lượt nhắc tiêu cực tăng 50%.") == (before == 0 or 2 * after != 3 * before)


def test_rounded_figures_and_how_they_are_told():
    def voice(before, after, text):
        row = {"metric": "share_of_voice", "before": before, "after": after, "delta": "0", "std_before": "0", "std_after": "0"}
        return bool(relations.relation_claims([text], {"metrics": [row]}))
    assert not voice("10,69", "35,06", "Tỷ trọng lượt nhắc tăng gấp 3,3 lần.") and voice("10,69", "35,06", "Tỷ trọng lượt nhắc tăng gấp ba.")
    assert not voice("10,69", "35,06", "Tỷ trọng lượt nhắc tăng hơn gấp ba.") and not voice("10", "19", "Tỷ trọng lượt nhắc tăng gần gấp đôi.")
    assert voice("10", "14", "Tỷ trọng lượt nhắc tăng gần gấp đôi.") and voice("10", "19", "Tỷ trọng lượt nhắc tăng gấp đôi.") and voice("10", "21", "Tỷ trọng lượt nhắc tăng gần gấp đôi.")
    assert voice("Chưa có", "35,06", "Tỷ trọng lượt nhắc tăng gấp đôi.") and voice("0", "35,06", "Tỷ trọng lượt nhắc tăng gấp đôi.")


def test_a_figure_that_may_be_negative_has_no_ratio():
    for text in ("Sắc thái ở kho Sau gấp đôi kho Trước.", "Sắc thái tăng 50%.", "Sắc thái giảm một nửa."):
        [(code, message)] = relations.relation_claims([text], table(2, 3))
        assert code == "relation_claim" and "điểm" not in message and "-0,2" in message


def test_numbers_in_words():
    for words, value in {"mười": 10, "mười một": 11, "mười lăm": 15, "hai mươi hai": 22, "hai mươi mốt": 21, "ba mươi tư": 34, "chín mươi": 90, "một trăm": 100,
                         "một trăm tám mươi": 180, "hai trăm linh năm": 205, "một nghìn hai trăm": 1200}.items():
        assert number_words.value_of(words) == value


def test_the_note_on_the_earlier_run_is_read_against_that_run(run):
    data = copy.deepcopy(run[0])
    data["previous_run"] = {"after_corpus": [{"metric": "brand_mentions", "previous": "3", "current": "1,5", "delta": "-1,5"}], "groups_after": []}
    note = "Lượt nhắc thương hiệu của lần này bằng một nửa lần trước."
    assert relations.relation_claims([note], data, earlier=True) == [] and relations.relation_claims([note], data)
    assert relations.relation_claims(["Lượt nhắc thương hiệu của lần này gấp đôi lần trước."], data, earlier=True)


# --- the report as it is written, sent back and saved, with a stub model ----------------------------------------

WRONG = " Lượt nhắc thương hiệu ở kho Sau gấp đôi kho Trước."


def test_a_wrong_relation_is_sent_back_once_and_repaired(tmp_path):
    client = Reporter([lambda out: {**out, "conclusion": out["conclusion"] + WRONG}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    [message] = client.prompts[1][1]["issues"]
    assert WRONG.strip(" .") in message and "0 ở kho Trước và 1 ở kho Sau" in message
    assert saved["review"] == [] and len(client.prompts) == 2 and "gấp đôi" not in str(printed(worker, job))


def test_a_relation_still_wrong_after_the_repairs_is_taken_out(tmp_path):
    client = Reporter([lambda out: {**out, "limitations": [*out["limitations"], WRONG.strip()]}] * 5)
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert [item["code"] for item in saved["trace"]["rounds"][-1]["issues"]] == ["relation_claim"] and len(client.prompts) == 1 + report.MAX_REPAIRS
    # The page and the PDF both go without the sentence, and the page names it.
    assert saved["review"] == [] and saved["dropped"] == [WRONG.strip()]
    assert WRONG.strip() not in str(printed(worker, job)) and WRONG.strip() not in saved["output"]["limitations"]


def test_a_run_that_stopped_is_read_the_same_way(tmp_path):
    _, jobs, job, _ = measure(tmp_path, "stopped", 6)
    data = report.facts(jobs.detail(job), "Nội dung bài viết.")
    draft = faithful(data)
    assert not data["status"]["complete"]
    before = {item["code"] for item in report.verify(draft, data)}
    for text in ("Tỷ lệ tiêu cực ở kho Trước gấp đôi kho Sau.", "Số lượt nhắc tiêu cực tăng gấp đôi."):
        assert {item["code"] for item in report.verify(add(draft, text), data)} - before == {"relation_claim"}


@pytest.mark.parametrize("times,right", [("cao hơn 9 lần", True), ("chỉ cao hơn 9 lần", True), ("gấp 9 lần", True), ("cao hơn 20 lần", False), ("gấp 3 lần", False)])
def test_a_change_told_in_spreads_is_checked_against_the_spread(times, right):
    """Real report 22/12/2026: 1,56 is over nine times 0,17, and the check read it as one store against the other."""
    data = dict(metrics=[dict(metric="brand_mentions", before="0,12", after="1,68", delta="+1,56", std_before="0,04", std_after="0,17")], groups=[])
    text = f"Độ lệch chuẩn lượt nhắc thương hiệu ở kho Sau là 0,17, chênh lệch +1,56 {times} độ lệch chuẩn."
    assert [code for code, _ in relations.relation_claims([text], data)] == ([] if right else ["relation_claim"])
