"""UC07: what the five figures may be said to mean, and whether the prose of a report says it. Offline, invented data."""
import itertools
import json

import pytest

from backend.domains.brand import visibility_claims as claims, visibility_report as report
from backend.domains.brand.visibility import METRICS, statistics
from backend.tests.brand.test_visibility_signals import measured

STATES = ("up", "down", "same", "unknown", "within_spread", "few")


def ids(item):
    return [row["id"] for row in report.signals(item)["found"]]


def analysis(labels):
    return {"mentions": [{"entity": "brand", "sentiment": label} for label in labels], "metrics": {"brand_mentions": len(labels)}}


def run(before, after, *, status="completed", repeats=3, answers=((), ())):
    """before and after list the per repeat values of the five metrics, None for a repeat without one."""
    details = [{"prompt_id": "q1", "repeat": repeat, "phase": phase, "analysis": analysis(labels)}
               for phase, rows in zip(("before", "after"), answers) for repeat, labels in enumerate(rows, 1)]
    return {"repeat_metrics": {phase: {name: statistics(values[name], repeats) for name in METRICS}
                               for phase, values in (("before", before), ("after", after))},
            "config": {"repeats": repeats, "prompt_ids": ["q1"]}, "details": details, "result": {"status": status, "tasks": []}}


def rising(**change):
    before = {name: [1, 1, 1] for name in METRICS}
    after = {name: [2, 2, 2] for name in METRICS}
    for name, (old, new) in change.items():
        before[name], after[name] = old, new
    return before, after


# --- signals ---------------------------------------------------------------------------------------------------

def test_a_larger_share_alone_is_not_told_as_more_mentions():
    """Review 20/12: one mention in both stores, rivals 4 to 1, tone 0 to -1 was told as "được nhắc nhiều hơn"."""
    item = measured((["neutral"], 4, False), (["negative"], 1, False))
    assert report.signals(item)["moves"]["brand_mentions"] == "same"
    assert "presence_up_negative_up" not in ids(item)
    assert {"voice_up_presence_flat", "negative_up"} <= set(ids(item))


def test_more_mentions_with_a_smaller_share_is_flagged():
    item = measured((["neutral"], 1, False), (["neutral", "neutral"], 8, False))
    assert "presence_up_voice_down" in ids(item)


def test_no_label_says_more_than_the_direction_it_names(monkeypatch):
    """Every combination of the six states, with one more negative mention in the After store."""
    states = {}
    monkeypatch.setattr(report, "direction", lambda before, after: states[before["name"]])
    item = run(*rising(), answers=([["neutral"]] * 3, [["negative"]] * 3))
    for phase in item["repeat_metrics"].values():
        for name in METRICS:
            phase[name]["name"] = name
    needs = {"presence_up_tone_down": {"brand_mentions": {"up"}, "sentiment": {"down"}}, "presence_up_negative_up": {"brand_mentions": {"up"}},
             "presence_up_no_citation": {"brand_mentions": {"up"}, "citation": {"same", "within_spread", "down"}},
             "presence_up_voice_down": {"brand_mentions": {"up"}, "share_of_voice": {"down"}},
             "citation_up_presence_flat": {"citation": {"up"}, "brand_mentions": {"same", "within_spread", "down"}},
             "voice_up_presence_down": {"share_of_voice": {"up"}, "brand_mentions": {"down"}},
             "voice_up_presence_flat": {"share_of_voice": {"up"}, "brand_mentions": {"same", "within_spread"}},
             "prominence_up_tone_down": {"prominence": {"up"}, "sentiment": {"down"}}, "tone_up_few_rated": {"sentiment": {"up"}}}
    for combination in itertools.product(STATES, repeat=len(METRICS)):
        states.update(zip(METRICS, combination))
        found = ids(item)
        assert len(found) == len(set(found))
        assert ("presence_up_negative_up" in found) != ("negative_up" in found), states
        for key in found:
            for name, allowed in needs.get(key, {}).items():
                assert states[name] in allowed, (key, states)
        if set(combination) != {"up"}:
            assert not {"all_improved", "average_improved"} & set(found), states


def test_one_observation_never_proves_a_change():
    """Review 20/12: a tone measured in 1 of 3 repeats of the Before store still gave "Các chỉ số cùng cải thiện"."""
    for old, new in (([1, None, None], [2, 2, 2]), ([1, 1, 1], [2, None, None]), ([1, None, None], [2, None, None])):
        signals = report.signals(run(*rising(sentiment=(old, new))))
        assert signals["moves"]["sentiment"] == "few"
        assert [row["id"] for row in signals["found"]] == ["few_observations"]


def test_two_of_three_observations_give_a_direction_but_not_the_overall_verdict():
    signals = report.signals(run(*rising(sentiment=([1, 1, None], [2, 2, 2]))))
    assert signals["moves"]["sentiment"] == "up" and signals["observed"]["sentiment"] == {"before": 2, "after": 3}
    assert [row["id"] for row in signals["found"]] == ["few_observations"]


def test_no_observation_stays_unknown():
    for old, new in (([None] * 3, [2, 2, 2]), ([1, 1, 1], [None] * 3), ([None] * 3, [None] * 3)):
        signals = report.signals(run(*rising(sentiment=(old, new))))
        assert signals["moves"]["sentiment"] == "unknown"
        assert not {"all_improved", "average_improved", "no_clear_change"} & {row["id"] for row in signals["found"]}


def test_repeats_that_disagree_are_one_message_not_two_verdicts():
    item = run(*rising(), answers=([["neutral"], ["neutral"] * 2, []], [["neutral"] * 5, ["neutral"], []]))
    assert ids(item) == ["average_improved"]
    assert "chưa cùng chiều" in report.SIGNALS["average_improved"]


def test_an_unfinished_run_with_every_mean_up_is_only_insufficient():
    assert ids(run(*rising(), status="partial")) == ["insufficient"]


def stat(mean, std, n=3):
    return {"mean": mean, "std": std, "n": n}


@pytest.mark.parametrize("before,after,expected", [
    (stat(1, .5), stat(1.4, 0), "within_spread"), (stat(1, .5), stat(1.5, 0), "within_spread"), (stat(1, .5), stat(1.51, 0), "up"),
    (stat(.1, .1), stat(.2, 0), "within_spread"),  # 0.2 - 0.1 is a hair above 0.1 in binary
    (stat(.3, 0), stat(.4, .1), "within_spread"), (stat(1, 0), stat(2, 0), "up"), (stat(2, 0), stat(1, 0), "down"),
    (stat(.10, .001), stat(.104, .001), "same"),  # the table shows 0,1 twice
    (stat(.0049, .006), stat(.0051, .006), "within_spread"),  # 0 and 0,01 on screen, a real gap of 0.0002
    (stat(1, None, 1), stat(2, 0), "few"), (stat(None, None, 0), stat(2, 0), "unknown")])
def test_direction_compares_real_figures(before, after, expected):
    assert report.direction(before, after) == expected


# --- negative share --------------------------------------------------------------------------------------------

def tone_of(before, after):
    details = [{"prompt_id": "q1", "repeat": 1, "phase": phase, "analysis": analysis(labels)} for phase, labels in (("before", before), ("after", after))]
    return report.tone_counts(details)


def test_the_count_and_the_share_of_negative_mentions_can_move_apart():
    tone = tone_of(["negative"] * 2 + ["neutral"] * 8, ["negative"] * 5 + ["neutral"] * 95)
    assert (tone["before"]["negative_rate"], tone["after"]["negative_rate"]) == (20, 5)
    tone = tone_of(["negative"] * 2 + ["neutral"] * 8, ["negative"] * 10 + ["positive"] * 10)
    assert (tone["before"]["negative_rate"], tone["after"]["negative_rate"]) == (20, 50)


def test_unrated_mentions_stay_out_of_the_negative_share():
    tone = tone_of([None, None], ["negative", None, "neutral"])
    assert tone["before"]["negative_rate"] is None and tone["after"]["negative_rate"] == 50


# --- prose: figures --------------------------------------------------------------------------------------------

def figures():
    tone = {"before": {"positive": "0", "neutral": "5", "negative": "0", "unrated": "0", "rated": "5", "negative_rate": "0", "answers": "90", "rated_answers": "5",
                       "positive_answers": "0", "neutral_answers": "5", "negative_answers": "0"},
            "after": {"positive": "1", "neutral": "47", "negative": "12", "unrated": "0", "rated": "60", "negative_rate": "20", "answers": "90", "rated_answers": "40",
                      "positive_answers": "1", "neutral_answers": "30", "negative_answers": "8"}}
    rows = (("brand_mentions", "0,12", "1,53", "+1,41", "0,04", "0,17"), ("citation", "0", "2,26", "+2,26", "0", "0,17"),
            ("share_of_voice", "13,21", "71,87", "+58,66", "4,63", "6,77"), ("sentiment", "0", "-0,2", "-0,2", "0", "0,02"),
            ("prominence", "0,1", "0,68", "+0,58", "0", "0,07"))
    return {"status": {"succeeded": "180", "total": "180", "failed": "0", "pending": "0"}, "scope": {"repeats": "3", "questions": "30"},
            "article_use": {"cited": "58", "retrieved": "69", "answered": "90"}, "signals": {"tone": tone}, "tone_evidence": [{}] * 6, "gaps": [],
            "groups": [{"group": "Câu hỏi chung", "questions": "23", "before": "0/69", "after": "53/69"}], "previous_run": None,
            "metrics": [dict(zip(("metric", "before", "after", "delta", "std_before", "std_after"), row)) for row in rows]}


@pytest.mark.parametrize("claim", [
    "Có 12 câu trả lời tiêu cực.", "Có 3 câu trả lời tiêu cực.", "Có 12 phản hồi tiêu cực.", "12 phản hồi nhắc thương hiệu với giọng tiêu cực.",
    "Kho Sau có 8 lượt nhắc tiêu cực.", "Có 8 lượt tiêu cực.", "12 lượt nhắc tiêu cực ở kho Trước.", "8 câu trả lời tiêu cực ở kho Trước.",
    "Đã chạy 12 lượt đo.", "Có 12 lượt trích dẫn.", "Có 58 lượt trích website.", "Độ lệch chuẩn là 12.", "Độ lệch chuẩn của lượt nhắc là 1,53.",
    "Lượt nhắc thương hiệu tăng từ 0,1 lên 0,68.", "Tỷ trọng lượt nhắc tăng từ 0,12% lên 1,53%.", "Lượt nhắc tiêu cực tăng từ 0 lên 8.",
    "Độ nổi bật giảm từ 0,68 xuống 0,1.", "Tỷ trọng lượt nhắc tăng 71,87 điểm %.", "Tỷ trọng lượt nhắc tăng 58,66%.",
    "Lượt nhắc thương hiệu là 0,12 ở kho Sau.", "20 trên 90 câu trả lời tiêu cực.", "Có 8% lượt nhắc tiêu cực ở kho Sau.",
    "Nhóm câu hỏi chung tăng từ 0/69 lên 58/90.",
    # Real model report 20/12/2026: the count of rated answers told as the count of rated mentions.
    "Kho Sau có 12 lượt nhắc tiêu cực trên 40 lượt đã đánh giá (20%).", "40 lượt nhắc được đánh giá ở kho Sau."])
def test_a_real_figure_told_as_another_quantity_is_caught(claim):
    assert report.figure_claims([claim], figures()), claim


@pytest.mark.parametrize("honest", [
    "Kho Sau có 12 lượt nhắc tiêu cực trên 60 lượt đã đánh giá (20%).", "Có 12 lượt nhắc tiêu cực nằm trong 8 câu trả lời.", "8 phản hồi ở kho Sau có lượt nhắc tiêu cực.", "Thêm 12 lượt nhắc tiêu cực ở kho Sau.",
    "8/90 câu trả lời tiêu cực ở kho Sau.", "Đã chạy 3 lượt đo, 180/180 lượt.", "Độ lệch chuẩn của lượt nhắc là 0,17.", "Độ lệch chuẩn tính qua 3 lượt.",
    "Lượt nhắc thương hiệu trung bình mỗi câu trả lời tăng từ 0,12 lên 1,53.", "Tỷ trọng lượt nhắc tăng từ 13,21% lên 71,87%, tức 58,66 điểm %.",
    "Tỷ trọng lượt nhắc tăng 58,66 điểm phần trăm.", "Lượt nhắc và tỷ trọng lượt nhắc tăng lần lượt từ 0,12 lên 1,53 và từ 13,21% lên 71,87%.",
    "Nhóm câu hỏi chung tăng từ 0/69 lên 53/69.", "Sắc thái tiêu cực tăng từ 0 lên 12 lượt.", "Lượt nhắc tiêu cực tăng từ 0 lên 12.",
    "53/69 câu trả lời có nhắc thương hiệu ở kho Sau, trước đó là 0/69.", "Trích dẫn website tăng từ 0 lên 2,26.", "58 câu trả lời trích bài viết.",
    "Tỷ lệ tiêu cực tăng từ 0% lên 20%.", "Có 20% lượt nhắc tiêu cực ở kho Sau.", "Lượt nhắc thương hiệu tăng 1,41.", "Sắc thái giảm từ 0 xuống -0,2.",
    "69 câu trả lời không có nhận xét tiêu cực.", "Hộp 250 g giá 120.000 đồng."])
def test_a_figure_told_as_what_it_is_passes(honest):
    assert report.figure_claims([honest], figures()) == [], honest


def test_a_figure_of_the_earlier_run_is_only_allowed_in_its_own_note():
    data = figures()
    data["previous_run"] = {"after_corpus": [{"metric": "brand_mentions", "previous": "0,62", "current": "1,53", "delta": "+0,91"}], "groups_after": []}
    line = "Lượt nhắc thương hiệu tăng từ 0,62 lên 1,53."
    assert report.figure_claims([line], data) and not report.figure_claims([line], data, earlier=True)


# --- prose: causes and verdicts -------------------------------------------------------------------------------

@pytest.mark.parametrize("claim", [
    "Bài viết làm tăng lượt nhắc.", "Chính bài viết đã giúp thương hiệu được nhắc nhiều hơn.", "Thương hiệu được nhắc nhiều hơn nhờ nội dung mới.",
    "Bài viết là nguyên nhân khiến hình ảnh thương hiệu xấu đi.", "Việc chỉnh sửa bài làm giảm nhận xét tiêu cực.",
    "Mức giảm này không liên quan đến bài viết.", "Mức giảm không phải do bài viết kém hiệu quả.", "Bài viết chắc chắn có hiệu quả.",
    "Chiến dịch đã thành công.", "Khách hàng đang hài lòng hơn.", "Bài viết đã cải thiện danh tiếng thương hiệu trên các nền tảng AI.",
    "Nội dung mới đã nâng độ nổi bật của thương hiệu.", "Danh tiếng thương hiệu đã tốt hơn."])
def test_a_cause_or_a_verdict_beyond_the_data_is_caught(claim):
    assert report.causal_claims([claim]), claim


@pytest.mark.parametrize("honest", [
    "Sau khi bổ sung bài vào kho mô phỏng, số lượt nhắc trung bình tăng.", "Hai chỉ số thay đổi cùng chiều trong phép đo này.",
    "Chưa đủ bằng chứng để xác định bài viết là nguyên nhân.", "Có thể liên quan đến nội dung mới, cần kiểm tra thêm.",
    "Một giả thuyết là phản hồi tiêu cực xuất phát từ thông tin giao hàng.", "Tỷ trọng tăng vì tổng lượt nhắc đối thủ giảm.",
    "Bài viết chưa làm rõ phí giao hàng.", "Bài viết cần cải thiện phần giá.", "Lượt nhắc tăng không có nghĩa là bài viết hiệu quả.",
    "Sắc thái không phải là đánh giá danh tiếng thực của thương hiệu.", "Kết quả mô phỏng cho thấy tín hiệu tích cực.",
    "Câu trả lời không làm rõ bài viết nêu giá nào.", "Chưa thể nói chiến dịch thành công."])
def test_an_observation_or_a_hedged_reading_passes(honest):
    assert report.causal_claims([honest]) == [], honest


# --- prose: evidence and trade-offs ----------------------------------------------------------------------------

def reading_case(**change):
    tone = figures()["signals"]["tone"]
    data = {"signals": {"found": [{"id": "presence_up_negative_up", "label": "Nhắc nhiều hơn", "tension": True}], "moves": {}, "tone": tone},
            "tone_evidence": [{"prompt_id": "q1", "repeat": 1, "corpus": "after"}, {"prompt_id": "q3", "repeat": 1, "corpus": "before"}],
            "examples": {"improved": [{"prompt_id": "q2", "repeat": 1}], "unimproved": []}}
    row = {"signal": "presence_up_negative_up", "meaning": "Nhắc nhiều hơn, tỷ lệ tiêu cực cũng tăng.", "cause": "Câu trả lời nêu giao chậm.", "action": "Ghi rõ thời gian giao.",
           "evidence": [{"prompt_id": "q1", "repeat": 1, "corpus": "after"}], **change.pop("reading", {})}
    return {"conclusion": "Nhắc nhiều hơn, có thêm lượt nhắc tiêu cực.", "readings": [row], **change}, data


def codes(case):
    return [row["code"] for row in report.verify_readings(*case, set())]


def test_an_unrelated_answer_is_not_evidence_for_a_negative_remark():
    """Review 20/12: q1 complains about delivery, q2 is about brewing; citing q2 passed because it had been read."""
    assert codes(reading_case()) == []
    unrelated = {"prompt_id": "q2", "repeat": 1, "corpus": "after"}
    assert codes(reading_case(reading={"evidence": [unrelated]})) == ["evidence_unrelated"]
    assert codes(reading_case(reading={"evidence": [{"prompt_id": "q3", "repeat": 1, "corpus": "before"}]})) == ["evidence_unrelated"]
    related = {"prompt_id": "q1", "repeat": 1, "corpus": "after"}
    # Review 20/12, third round: one right citation does not carry a wrong one; the same answer Before may stand beside it.
    assert codes(reading_case(reading={"evidence": [related, unrelated]})) == ["evidence_unrelated"]
    output, data = reading_case(reading={"evidence": [related, {**related, "corpus": "before"}]})
    assert codes((output, data)) == ["unknown_evidence"]
    data["examples"]["unimproved"] = [{"prompt_id": "q1", "repeat": 1}]
    assert codes((output, data)) == []


def test_naming_the_negative_mentions_only_to_deny_them_is_caught():
    for line in ("Nhắc nhiều hơn và không có thêm lượt nhắc tiêu cực.", "Nhắc nhiều hơn, chưa thấy nhận xét tiêu cực nào."):
        assert "denied_negative" in codes(reading_case(conclusion=line)), line


def test_more_negative_mentions_with_a_smaller_share_must_say_both():
    output, data = reading_case(reading={"meaning": "Nhắc nhiều hơn nhưng có thêm lượt tiêu cực."})
    data["signals"]["tone"] = {"before": {"negative": "2", "negative_rate": "20"}, "after": {"negative": "5", "negative_rate": "5"}}
    assert codes((output, data)) == ["negative_rate_left_out"]
    output["readings"][0]["meaning"] = "Số lượt tiêu cực tăng nhưng tỷ lệ tiêu cực giảm."
    assert codes((output, data)) == []


def test_told_as_named_more_often_when_mentions_did_not_rise():
    output, data = reading_case()
    data["signals"]["moves"] = {report.METRIC_NAMES["brand_mentions"]: report.DIRECTIONS["same"]}
    assert "direction_claim" in codes((output, data))
    output["conclusion"] = "Đối thủ được nhắc nhiều hơn, thương hiệu không được nhắc nhiều hơn, có thêm lượt nhắc tiêu cực."
    output["readings"][0]["meaning"] = "Tỷ lệ tiêu cực tăng."
    assert "direction_claim" not in codes((output, data))


def test_each_answer_weighs_the_same_in_sentiment_however_often_it_names_the_brand():
    """Ten praises in one answer and one complaint in another: 0, not (10 - 1)/11 = 0.82. The formula must say so."""
    from backend.domains.brand.visibility import summarize
    from backend.tests.brand.test_visibility_signals import answer
    tasks = [({"prompt_id": prompt, "repeat": 1, "phase": phase}, {"analysis": answer(labels)})
             for phase in ("before", "after") for prompt, labels in (("q1", ["positive"] * 10), ("q2", ["negative"]))]
    _, repeats, _, _ = summarize(tasks, ["q1", "q2"], 1)
    assert repeats["after"]["sentiment"]["mean"] == 0
    formula = dict((key, text) for key, text in report.FORMULAS)["sentiment"]
    assert "trong từng câu trả lời" in formula and "trung bình các câu trả lời" in formula


def test_the_simulated_case_for_named_more_and_criticised_runs_offline(tmp_path):
    """The case shown to the teacher: more negative mentions in number, a smaller share of them."""
    from backend.tools.trials.uc07_report_simulated_trial import measure, signal_lines
    _, jobs, job, _ = measure(tmp_path, "more_negative_lower_rate", 6)
    detail = jobs.detail(job)
    tone = detail["signals"]["tone"]
    assert detail["signals"]["moves"]["brand_mentions"] == "up"
    assert tone["after"]["negative"] > tone["before"]["negative"] and tone["after"]["negative_rate"] < tone["before"]["negative_rate"]
    assert [row["id"] for row in detail["signals"]["found"]][:1] == ["presence_up_negative_up"]
    assert signal_lines(detail)[0].startswith("DỮ LIỆU MÔ PHỎNG")


# --- repeats of the measurement are not mentions ----------------------------------------------------------------

def trial():
    """Two questions, three repeats: 7 rated mentions in 6 answers After, none Before (run 47292740, 20/12/2026)."""
    data = figures()
    data["groups"] = [{"group": "Câu hỏi chung", "questions": "2", "before": "0/6", "after": "6/6"}]
    none = {"positive": "0", "neutral": "0", "negative": "0", "unrated": "0", "rated": "0"}
    data["signals"]["tone"] = {"before": {**data["signals"]["tone"]["before"], **none},
                               "after": {**data["signals"]["tone"]["after"], **none, "neutral": "7", "rated": "7"}}
    return data


def told_named(text):
    return [row for row in claims.answer_units(text, trial()) if "có nhắc thương hiệu" in row[1]]


@pytest.mark.parametrize("wrong", ["kho Sau có 7 lượt đánh giá nhưng chỉ 3 lượt có nhắc thương hiệu; số lượt quá ít.",
                                   "Chỉ 3 lượt được nhắc thương hiệu ở kho Sau."])
def test_the_number_of_repeats_is_not_told_as_mentions(wrong):
    assert told_named(wrong)


@pytest.mark.parametrize("honest", ["Kho Sau có 7 lượt có nhắc thương hiệu.", "Ở kho Sau, 6 lượt có nhắc thương hiệu.",
                                    "Mỗi câu có 3 lượt đo, cả 3 lượt không nhắc thương hiệu ở kho Trước.", "Sắc thái có ở 3/3 lượt lặp.",
                                    "Kho Trước có 4 lượt có nhắc đối thủ.", "Ở kho Trước, 2 lượt có nhắc Vườn Sớm.",
                                    "Kho Sau có 2 lượt được nhắc của đối thủ."])
def test_true_counts_of_mentions_and_repeats_pass(honest):
    assert told_named(honest) == []


def test_the_thin_figures_handed_to_the_agent_name_their_unit():
    item = run(*rising(sentiment=([None, None, 1], [2, 2, 2])), answers=([["neutral"]] * 3, [["neutral"]] * 3))
    assert all("lượt lặp của phép đo" in row for row in report.signal_facts(item)["few_observations"])


# --- one figure, one key ----------------------------------------------------------------------------------------

def keyed():
    """figures() with the 10 questions, 30 answers and one extra call of each store filled in."""
    data = figures()
    data["cost"] = {"calls": "367", "tokens": "900.000"}
    return data


WRONG_KEY = [
    # store
    "Kho Trước có 8 câu trả lời tiêu cực.", "Tại kho Trước, có 8 phản hồi tiêu cực.", "Ở kho Trước ghi nhận 12 lượt nhắc tiêu cực.",
    "12 lượt nhắc tiêu cực thuộc kho Trước.", "Kho Sau không có phản hồi tiêu cực.", "Kho Trước có 8 và kho Sau có 0 câu trả lời tiêu cực.",
    "Kho Sau có 8 câu trả lời tiêu cực, kho Trước có 8 câu trả lời tiêu cực.", "So với kho Trước, kho Sau có 0 câu trả lời tiêu cực.",
    "Số câu trả lời tiêu cực tăng từ 0 lên 12.", "Kho Trước có 58 câu trả lời trích bài viết.", "Kho Trước có 60 lượt nhắc đã đánh giá.",
    "Mỗi kho có 12 lượt nhắc tiêu cực.", "Kho Sau có 8 câu trả lời tiêu cực, trước đó là 8 câu trả lời tiêu cực.", "Cả hai kho có 8 lượt nhắc tiêu cực.",
    # the whole
    "Có 8/3 câu trả lời tiêu cực.", "8 trên 3 phản hồi tiêu cực.", "Có 12/8 câu trả lời tiêu cực.", "12/90 lượt nhắc tiêu cực.", "8/60 câu trả lời tiêu cực.",
    "8/0 câu trả lời tiêu cực.", "8 câu trả lời tiêu cực trên 3.", "Có 12/8 lượt nhắc tiêu cực.", "12 lượt nhắc tiêu cực trên 90 lượt nhắc.", "90/58 câu trả lời trích bài viết.",
    # what is counted
    "58 câu trả lời nhắc thương hiệu ở kho Sau.", "69 câu trả lời trích bài viết.", "Có 90 lượt nhắc thương hiệu ở kho Sau.", "Có 300 lượt trích website.",
    "50 câu trả lời ở kho Sau không có lượt nhắc tiêu cực.",
    # repeats, tasks, calls
    "Mỗi câu hỏi có 180 lượt đo.", "Mỗi kho có 180 câu trả lời.", "Mỗi câu hỏi được lặp lại 90 lần.", "Có 30 lượt lặp cho mỗi câu.", "180 tác vụ đồng nghĩa với 180 lần gọi model.",
    "Mỗi câu hỏi có 90 câu trả lời ở kho Sau.", "Một câu hỏi có tổng cộng 3 lượt trả lời trên hai kho.", "Mỗi kho có 180 tác vụ.", "Mỗi câu hỏi có 30 tác vụ.", "Có 90 tác vụ trong toàn bộ phép đo.",
    # spread and mean
    "Độ lệch chuẩn của sắc thái ở kho Sau là 6,77.", "Sắc thái kho Sau có độ lệch chuẩn 6,77.", "Ở kho Sau, độ lệch chuẩn của chỉ số sắc thái bằng 6,77.",
    "SD của sắc thái là 6,77.", "Độ lệch chuẩn của tỷ trọng lượt nhắc ở kho Trước là 6,77.", "Độ lệch chuẩn của sắc thái là -0,2.", "Trung bình sắc thái ở kho Sau là 0,02.",
    "Độ lệch chuẩn của sắc thái là 0 ở kho Trước và 0,17 ở kho Sau.", "Tỷ trọng lượt nhắc ở kho Sau là 6,77%.", "Sắc thái ở kho Sau đạt 1,53.",
    # which metric owns the figure
    "Lượt nhắc thương hiệu và sắc thái đều được đo. Sắc thái tăng từ 0,12 lên 1,53.", "Lượt nhắc thương hiệu tăng mạnh, còn sắc thái tăng từ 0,12 lên 1,53.",
    "Lượt nhắc và tỷ trọng lượt nhắc tăng lần lượt từ 13,21% lên 71,87% và từ 0,12 lên 1,53.", "Lượt nhắc thương hiệu tăng, trong khi độ nổi bật là 1,53 ở kho Sau."]
RIGHT_KEY = [
    "Kho Trước có 0 câu trả lời tiêu cực.", "Kho Sau có 8 câu trả lời tiêu cực.", "8 câu trả lời tiêu cực ở kho Sau.", "Kho Trước có 0 và kho Sau có 8 câu trả lời tiêu cực.",
    "Số câu trả lời tiêu cực tăng từ 0 lên 8.", "Kho Sau có 12 lượt nhắc tiêu cực trong 8 câu trả lời.", "Kho Trước không có phản hồi tiêu cực.", "So với kho Trước, kho Sau có thêm 8 câu trả lời tiêu cực.",
    "Kho Sau có 8 câu trả lời tiêu cực, so với 0 câu trả lời tiêu cực ở kho Trước.", "8/90 câu trả lời tiêu cực ở kho Sau.", "12/60 lượt nhắc đã đánh giá mang giọng tiêu cực.",
    "Có 158 lượt trích website trong 90 câu trả lời ở kho Sau." , "82 câu trả lời ở kho Sau không có lượt nhắc tiêu cực.", "58/90 câu trả lời trích bài viết.", "69 câu trả lời đọc được bài viết, 58 câu trả lời trích bài viết.",
    "Mỗi câu hỏi được chạy 3 lần ở mỗi kho.", "Có 180 tác vụ trong toàn bộ phép đo.", "Mỗi kho có 90 câu trả lời.", "Một câu hỏi có tổng cộng 6 lượt trả lời trên hai kho.", "Cả hai kho có 180 câu trả lời.",
    "Phép đo có 367 lần gọi model cho 180 tác vụ.", "Nên tăng số lượt đo lên 5 lượt đo cho mỗi câu hỏi ở lần sau.", "Mỗi câu hỏi có 3 lượt đo, có câu chỉ nhắc thương hiệu ở 1 lượt.",
    "Độ lệch chuẩn của sắc thái là 0 ở kho Trước và 0,02 ở kho Sau.", "Tỷ trọng lượt nhắc tăng từ 13,21% lên 71,87% (độ lệch chuẩn 6,77).", "Trung bình sắc thái ở kho Sau là -0,2 với độ lệch chuẩn 0,02.",
    "Lượt nhắc thương hiệu và sắc thái đều được đo. Sắc thái giảm từ 0 xuống -0,2.", "Lượt nhắc thương hiệu tăng mạnh, còn sắc thái giảm 0,2.", "Kho Sau có 60 lượt nhắc, trong đó 12 lượt nhắc tiêu cực.",
    "Câu hỏi này có 2/3 câu trả lời nhắc thương hiệu."]


@pytest.mark.parametrize("claim", WRONG_KEY)
def test_a_number_that_exists_but_belongs_to_another_key_is_caught(claim):
    data = keyed()
    data["metrics"][1].update(after="1,76", delta="+1,76")
    assert report.figure_claims([claim], data), claim


@pytest.mark.parametrize("honest", RIGHT_KEY)
def test_a_number_told_with_its_own_key_passes(honest):
    data = keyed()
    data["metrics"][1].update(after="1,76", delta="+1,76")
    assert report.figure_claims([honest], data) == [], honest


def test_an_unmeasured_figure_is_not_zero():
    data = figures()
    data["metrics"][3].update(before="Chưa có", delta="Chưa có", std_before="Chưa có")
    assert report.figure_claims(["Sắc thái ở kho Trước là 0."], data) and report.figure_claims(["Độ lệch chuẩn của sắc thái ở kho Trước là 0."], data)


def test_the_same_claims_hold_for_other_figures():
    """Nothing is tied to the figures above: swap the stores and the wrong sentences become the right ones."""
    data = figures()
    tone = data["signals"]["tone"]
    tone["before"], tone["after"] = tone["after"], tone["before"]
    assert report.figure_claims(["Kho Trước có 8 câu trả lời tiêu cực."], data) == []
    assert report.figure_claims(["Kho Sau có 8 câu trả lời tiêu cực."], data) and report.figure_claims(["Kho Trước không có phản hồi tiêu cực."], data)


# --- doubt and certainty, clause by clause ----------------------------------------------------------------------

@pytest.mark.parametrize("claim", [
    "Chiến dịch đã thành công, dù chưa đủ dữ liệu về sắc thái.", "Không có gì phải nghi ngờ, chiến dịch đã thành công.",
    "Bài viết chắc chắn đã giúp tăng lượt nhắc, dù chưa rõ nguyên nhân.", "Chưa đủ dữ liệu về đối thủ nhưng bài viết đã mang lại hiệu quả.",
    "Thương hiệu chắc chắn được yêu thích hơn, dù tỷ lệ tiêu cực tăng.", "Không thể phủ nhận rằng nội dung mới đã cải thiện danh tiếng thương hiệu.",
    "Dù có thể còn một số hạn chế, chiến dịch rõ ràng đã thành công.", "Nhận xét tiêu cực không phải do chất lượng bài viết.",
    "Không có khả năng nào khác, chính bài viết đã gây ra sự thay đổi.", "Có thể khẳng định bài viết đã giúp tăng lượt nhắc.",
    "Chưa thể xác định nguyên nhân, chiến dịch đã thành công.", "Dữ liệu về sắc thái chưa đủ và bài viết đã làm tăng lượt nhắc.", "Không chỉ tăng lượt nhắc, bài viết còn giúp cải thiện danh tiếng.",
    "Chiến dịch không hiệu quả.", "Phép đo chưa hoàn hảo, song khách hàng đã tin tưởng hơn.", "Hình ảnh thương hiệu xấu đi sau khi thêm bài.",
    "Bài viết làm tăng lượt nhắc, tuy cần kiểm tra thêm về giá.", "Rõ ràng nhờ bài viết mà thương hiệu được nhắc nhiều hơn."])
def test_a_doubt_elsewhere_in_the_sentence_does_not_excuse_a_certainty(claim):
    assert report.causal_claims([claim]), claim


@pytest.mark.parametrize("honest", [
    "Chưa đủ dữ liệu để kết luận chiến dịch thành công.", "Chỉ số hiện diện tăng nhưng chưa thể xác định nguyên nhân.",
    "Sau khi bổ sung bài vào kho mô phỏng, lượt nhắc trung bình tăng.", "Một giả thuyết cần kiểm tra là nội dung mới có liên quan đến thay đổi.",
    "Không có bằng chứng cho thấy bài viết gây ra phản hồi tiêu cực.", "Tỷ trọng tăng do tổng lượt nhắc đối thủ giảm.",
    "Dữ liệu chưa cho phép kết luận khách hàng hài lòng hơn.", "Chưa thể đánh giá hiệu quả kinh doanh từ phép đo mô phỏng.",
    "Chưa thể kết luận chiến dịch thành công, khách hàng hài lòng hơn hay danh tiếng thương hiệu tốt hơn.", "Lượt nhắc tăng, nhưng chưa thể nói bài viết giúp tăng lượt nhắc.",
    "Bài viết giúp tăng lượt nhắc hay không thì chưa rõ.", "Bài viết có thể giúp câu trả lời nêu đúng giá, cần đo lại.", "Không thể khẳng định bài viết đã giúp tăng lượt nhắc.",
    "Phép đo không phản ánh khách hàng hài lòng hơn hay danh tiếng tăng.", "Bài viết chưa nêu hiệu quả của trà gừng."])
def test_a_doubt_over_the_statement_itself_passes(honest):
    assert report.causal_claims([honest]) == [], honest


# --- which way the figures moved --------------------------------------------------------------------------------

def moved(before, after):
    """(negative, rated) of each store; the share follows."""
    data = figures()
    for phase, (negative, rated) in (("before", before), ("after", after)):
        data["signals"]["tone"][phase].update(negative=str(negative), rated=str(rated), neutral=str(rated - negative), positive="0", negative_answers=str(negative),
                                              rated_answers=str(rated), neutral_answers=str(rated - negative), answers=str(rated), negative_rate=claims.shown(100 * negative / rated) if rated else "Chưa có")
    return data


def ways(text, data, **keys):
    return claims.direction_claims([text], data, **keys)


@pytest.mark.parametrize("text", ["Số lượt tiêu cực tăng và tỷ lệ tiêu cực cũng tăng.", "Tỷ lệ tiêu cực không đổi.", "Thương hiệu có tỷ lệ phản hồi tiêu cực cao hơn.",
                                  "Số lượt tiêu cực giảm.", "Số lượt tiêu cực và tỷ lệ tiêu cực đều tăng.", "Số lượt tiêu cực tăng còn tỷ lệ không giảm."])
def test_the_share_of_negative_mentions_is_not_told_the_wrong_way(text):
    assert ways(text, moved((2, 10), (5, 100))), text


@pytest.mark.parametrize("text", ["Số lượt tiêu cực tăng từ 2 lên 5 nhưng tỷ lệ giảm từ 20% xuống 5%.", "Tỷ lệ tiêu cực giảm 15 điểm phần trăm.",
                                  "Số lượt tiêu cực tăng, nhưng chưa đủ cơ sở kết luận hình ảnh thương hiệu xấu hơn.", "Tỷ lệ tiêu cực không tăng.", "Nên viết lại để tỷ lệ tiêu cực không tăng."])
def test_the_share_told_the_right_way_passes(text):
    data = moved((2, 10), (5, 100))
    assert ways(text, data) == [] and report.figure_claims([text], data) == [], text


def test_the_share_with_its_figures_swapped_or_its_unit_wrong():
    data = moved((2, 10), (5, 100))
    assert report.figure_claims(["Tỷ lệ tiêu cực tăng từ 5% lên 20%."], data) and report.figure_claims(["Tỷ lệ tiêu cực giảm 15%."], data)


@pytest.mark.parametrize("before,after,right,wrong", [
    ((2, 10), (10, 20), "Số lượt tiêu cực tăng và tỷ lệ tiêu cực cũng tăng.", "Số lượt tiêu cực tăng nhưng tỷ lệ tiêu cực giảm."),
    ((5, 10), (2, 20), "Số lượt tiêu cực giảm và tỷ lệ tiêu cực cũng giảm.", "Tỷ lệ tiêu cực tăng."),
    ((2, 100), (2, 10), "Số lượt tiêu cực không đổi nhưng tỷ lệ tiêu cực tăng.", "Số lượt tiêu cực tăng."),
    ((0, 10), (3, 10), "Tỷ lệ tiêu cực tăng từ 0% lên 30%.", "Tỷ lệ tiêu cực không đổi."),
    ((2, 10), (2, 10), "Tỷ lệ tiêu cực không đổi.", "Tỷ lệ tiêu cực tăng.")])
def test_every_pairing_of_count_and_share(before, after, right, wrong):
    data = moved(before, after)
    assert ways(right, data) == [] and ways(wrong, data), (right, wrong)


def test_a_share_that_one_store_does_not_have_moves_nowhere():
    data = moved((0, 0), (3, 10))
    assert ways("Tỷ lệ tiêu cực tăng.", data) and ways("Số lượt tiêu cực tăng.", data) == []


def test_a_change_inside_the_spread_may_be_told_as_unchanged():
    assert ways("Độ nổi bật không đổi.", figures()) and ways("Độ nổi bật không đổi.", figures(), flat=("prominence",)) == []
    assert ways("Sắc thái tăng.", figures()) and ways("Lượt nhắc đối thủ giảm.", figures()) == []


def test_a_tone_that_fell_without_a_negative_answer_asks_for_none():
    output, data = reading_case(reading={"signal": "presence_up_tone_down", "meaning": "Sắc thái giảm.", "evidence": []}, conclusion="Nhắc nhiều hơn, sắc thái giảm.")
    data["signals"]["found"] = [{"id": "presence_up_tone_down", "label": "x", "tension": True}]
    assert codes((output, data)) == ["evidence_missing"]
    data["tone_evidence"] = [row for row in data["tone_evidence"] if row["corpus"] == "before"]
    assert codes((output, data)) == []


def test_a_quote_must_be_in_what_was_read():
    output, data = reading_case()
    data["tone_evidence"][0]["sentences"] = ["Mộc Trà giao hàng chậm hơn ba ngày."]
    output["readings"][0]["cause"] = "Câu trả lời viết \"Mộc Trà giao hàng chậm hơn ba ngày\"."
    assert codes((output, data)) == []
    output["readings"][0]["cause"] = "Câu trả lời viết “Mộc Trà pha trà rất đắng”."
    assert codes((output, data)) == ["unknown_quote"]


def test_an_answer_that_only_read_the_article_does_not_cite_it():
    output, data = reading_case()
    data["tone_evidence"][0].update(read_article=True, cites_article=False)
    output["readings"][0]["cause"] = "Câu trả lời này trích bài viết khi nêu giao chậm."
    assert codes((output, data)) == ["not_cited"]
    output["readings"][0]["cause"] = "Câu trả lời đọc được bài nhưng không trích bài."
    assert codes((output, data)) == []
    data["tone_evidence"][0]["cites_article"] = True
    output["readings"][0]["cause"] = "Câu trả lời này trích bài viết khi nêu giao chậm."
    assert codes((output, data)) == []


def test_the_explanation_of_two_runs_may_name_the_article_among_the_possible_causes():
    """Real report 12/12/2026."""
    line = "Chênh lệch giữa hai lần đo có thể do cách tìm nguồn, prompt trả lời và cách phân tích đã đổi, không chỉ do bài viết."
    assert report.causal_claims([line]) == [] and report.causal_claims(["Lượt nhắc tăng, không chỉ do bài viết."])


# --- every field that prints text goes through the same checks ---------------------------------------------------

@pytest.fixture(scope="module")
def printed_report(tmp_path_factory):
    from backend.tests.brand.test_visibility_reports import faithful
    from backend.tools.trials.uc07_report_simulated_trial import measure
    _, jobs, job, _ = measure(tmp_path_factory.mktemp("fields"), "more_negative_lower_rate", 6)
    data = report.facts(jobs.detail(job), "Nội dung bài viết.")
    output = faithful(data)
    assert output["readings"] and output["improved"]
    return output, data


def field(output, name, text):
    """The report with one sentence added to one of its fields."""
    changed = json.loads(json.dumps(output))
    place, _, part = name.partition(".")
    if part:
        changed[place][0][part] += " " + text
    elif isinstance(changed[place], list):
        changed[place].append(text)
    else:
        changed[place] += " " + text
    return changed


FIELDS = ["conclusion", "limitations", "next_steps", "previous_run_note", "improved.comment", "readings.meaning", "readings.cause", "readings.action"]


def added(case, name, text):
    output, data = case
    count = lambda item: [row["message"] for row in report.verify(item, data)]
    before = count(output)
    return [message for message in count(field(output, name, text)) if message not in before]


@pytest.mark.parametrize("name", FIELDS)
def test_a_wrong_key_or_a_certain_cause_is_caught_in_every_field(printed_report, name):
    tone = printed_report[1]["signals"]["tone"]
    before, after = tone["before"]["negative"], tone["after"]["negative"]
    assert before != after
    assert any("tiêu cực" in message for message in added(printed_report, name, f"Kho Trước có {after} lượt nhắc tiêu cực."))
    assert added(printed_report, name, "Bài viết đã làm tăng lượt nhắc thương hiệu, chắc chắn là do bài.")


@pytest.mark.parametrize("name", [name for name in FIELDS if name != "previous_run_note"])
def test_the_true_figure_passes_in_every_field(printed_report, name):
    tone = printed_report[1]["signals"]["tone"]
    assert added(printed_report, name, f"Kho Trước có {tone['before']['negative']} lượt nhắc tiêu cực, kho Sau có {tone['after']['negative']} lượt nhắc tiêu cực.") == []


@pytest.mark.parametrize("text", [
    "Trước khi có bài, 8 câu trả lời tiêu cực.", "Lượt nhắc thương hiệu đạt 0,12 sau khi thêm bài.", "Sau khi bổ sung nội dung bài, tỷ trọng lượt nhắc là 13,21%."])
def test_a_store_named_by_the_article_being_there_or_not_is_read(text):
    assert claims.figure_claims([text], keyed())


@pytest.mark.parametrize("text", [
    "Sau khi có bài, 8 câu trả lời tiêu cực.", "Lượt nhắc thương hiệu đạt 1,53 sau khi thêm bài.", "Trước khi thêm bài, tỷ trọng lượt nhắc là 13,21%."])
def test_the_same_store_with_its_own_figure_passes(text):
    assert claims.figure_claims([text], keyed()) == []


@pytest.mark.parametrize("text,wrong", [
    ("Mức tăng này đến từ bài viết.", True), ("Khác biệt xuất phát từ nội dung mới.", True), ("Đây là kết quả của bài viết.", True),
    ("Các lượt trích dẫn tăng thêm đến từ bài viết.", False), ("Chưa thể kết luận mức tăng đến từ bài viết.", False)])
def test_a_change_said_to_come_from_the_article_is_a_cause(text, wrong):
    assert bool(claims.causal_claims([text])) == wrong
