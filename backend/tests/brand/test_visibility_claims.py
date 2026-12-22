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


@pytest.mark.parametrize("text,wrong", [
    ("Chỉ có 2 lượt đo ở kho Trước và 3 lượt ở kho Sau trong nhóm đã đo.", True),  # Two real reports of 22/12/2026.
    ("Chưa có độ lệch chuẩn vì chỉ có 2 lượt đo ở kho Sau và 1 lượt ở kho Trước.", True),
    ("Chỉ có 1 lượt đo ở kho Trước và 1 lượt ở kho Sau.", False), ("Chỉ có số ở 1/3 lượt lặp của phép đo tại kho Trước và 1/3 tại kho Sau.", False),
    ("Mỗi câu hỏi có 3 lượt đo ở kho Trước.", False)])
def test_the_rounds_of_an_unfinished_run_are_counted_per_store(text, wrong):
    data = figures()
    data["scope"]["repeats"] = "3"
    names = [report.METRIC_NAMES[row["metric"]] for row in data["metrics"]]
    data["signals"]["few_observations"] = [f"{name}: có số ở 1/3 lượt lặp của phép đo tại kho Trước, 1/3 tại kho Sau" for name in names]
    assert [code for code, _ in claims.figure_claims([text], data) if code == "count_unit"] == ["count_unit"] * wrong
    # Only one metric is thin: the other four were seen in all three rounds.
    data["signals"]["few_observations"] = data["signals"]["few_observations"][:1]
    assert claims.figure_claims(["Chỉ có 3 lượt đo ở kho Trước và 3 lượt ở kho Sau."], data) == []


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


# --- prose: a difference, a missing figure, the pages of the store (real model reports 22/12/2026) ---------------

def small_run():
    """Shares 25 to 31,56 with a spread of 3,08, mentions 2 to 1,39 with 0,19, no citation, a store of one page of our own."""
    rows = (("brand_mentions", "2", "1,39", "-0,61", "0", "0,19"), ("citation", *["Chưa có"] * 5), ("share_of_voice", "25", "31,56", "+6,56", "0", "3,08"),
            ("sentiment", "0", "0", "0", "0", "0"), ("prominence", "1", "0,89", "-0,11", "0", "0,19"))
    tone = {phase: {"positive": "0", "neutral": count, "negative": "0", "unrated": "0", "rated": count} for phase, count in (("before", "36"), ("after", "25"))}
    return {"status": {"succeeded": "36", "total": "36", "failed": "0", "pending": "0"}, "signals": {"tone": tone},
            "scope": {"repeats": "3", "questions": "6", "pages": "1", "self_written_pages": "1", "other_pages": "0"},
            "metrics": [dict(zip(("metric", "before", "after", "delta", "std_before", "std_after"), row)) for row in rows]}


def claim_codes(sentence):
    data = small_run()
    return [code for code, _ in (*claims.figure_claims([sentence], data), *claims.direction_claims([sentence], data))]


@pytest.mark.parametrize("sentence,code", [
    ("Kho nguồn có 1 trang tự soạn, số trang thật là 1.", "page_count"), ("Kho nguồn không có trang tự soạn.", "page_count"), ("Kho có 3 trang thu thập.", "page_count"), ("Số trang thật bằng 2.", "page_count"),
    ("Trích dẫn website thương hiệu và độ nổi bật chưa có dữ liệu ở cả hai kho.", "missing_claim"), ("Sắc thái không có số liệu ở kho Sau.", "missing_claim"),
    ("Chênh lệch tỷ trọng là 25% ở kho Trước và 31,56% ở kho Sau.", "level_as_difference"),
    ("Chênh lệch lượt nhắc nhỏ hơn độ lệch chuẩn, nên đọc là giảm trong độ dao động.", "spread_claim"),
    ("Chênh lệch độ nổi bật lớn hơn độ lệch chuẩn.", "spread_claim"),
    # A figure between the name and the comparison hid the next ones (real report 22/12/2026: "+1 nhỏ hơn 0,58").
    ("Chênh lệch tỷ trọng lượt nhắc (+6,56) nhỏ hơn độ lệch chuẩn kho Sau (3,08), nên chỉ là tăng trong độ dao động.", "spread_claim"),
    ("Chênh lệch lượt nhắc thương hiệu là -0,61, nằm trong độ dao động.", "spread_claim"), ("Lượt nhắc giảm từ 2 xuống 1,39, chênh lệch nằm trong độ dao động.", "spread_claim"),
    ("Chênh lệch lượt nhắc thương hiệu là -0,72.", "figure_mismatch"), ("Tỷ trọng lượt nhắc chỉ tăng trong độ dao động.", "spread_claim"), ("Độ nổi bật không giảm trong độ dao động.", "spread_claim"),
    ("Số lượt nhắc giảm từ 36 xuống 20.", "figure_mismatch")])
def test_a_wrong_difference_gap_or_page_count_is_caught(sentence, code):
    assert code in claim_codes(sentence)


@pytest.mark.parametrize("sentence", [
    # The first was refused on 22/12/2026, and the repair turned a right sentence into a wrong one.
    "Chênh lệch tỷ trọng lớn hơn độ lệch chuẩn của kho Sau (3,08), nên hệ thống đọc là tăng.", "Chênh lệch độ nổi bật nằm trong độ dao động giữa các lượt.",
    "Chênh lệch tỷ trọng (+6,56) lớn hơn độ lệch chuẩn kho Sau (3,08), nên là tăng.", "Độ nổi bật giảm từ 1 xuống 0,89 nhưng đổi trong độ dao động.",
    "Độ nổi bật gần như không đổi vì chênh lệch 0,11 nằm trong độ dao động giữa các lượt.", "Tỷ trọng tăng từ 25% lên 31,56%, không phải tăng trong độ dao động.",
    "Chênh lệch lượt nhắc thương hiệu là -0,61.", "Lượt nhắc giảm và tỷ trọng tăng, độ nổi bật đổi trong độ dao động.", "Chênh lệch được đọc theo quy ước của hệ thống (lớn hơn độ lệch chuẩn), không phải kiểm định thống kê.",
    "Số lượt nhắc giảm từ 36 xuống 25.", "Tỷ trọng là 25% ở kho Trước và 31,56% ở kho Sau, chênh lệch 6,56 điểm %.",
    "Trích dẫn website thương hiệu chưa có dữ liệu ở cả hai kho.", "Sắc thái chưa có dữ liệu để so với lần khác.",
    "Kho nguồn chỉ có 1 trang tự soạn, không có trang thật.", "Lần sau nên thêm 5 trang thật."])
def test_a_right_difference_gap_or_page_count_passes(sentence):
    assert claim_codes(sentence) == []


def test_a_change_named_in_the_sentence_before_is_read_against_its_own_spread():
    """Real report 22/12/2026: "... giảm từ 2 xuống 1,39. Mức giảm này nhỏ hơn độ lệch chuẩn 0,19 ở kho Sau" for a change of 0,61."""
    told = "Lượt nhắc thương hiệu trung bình mỗi câu trả lời giảm từ 2 xuống 1,39. Mức giảm này {} độ lệch chuẩn 0,19 ở kho Sau."
    assert "spread_claim" in claim_codes(told.format("nhỏ hơn")) and claim_codes(told.format("lớn hơn")) == []
    # Nothing says which metric is meant.
    assert claim_codes("Mức giảm này nhỏ hơn độ lệch chuẩn.") == [] and "spread_claim" not in claim_codes("Lượt nhắc giảm, tỷ trọng tăng. Mức giảm này nhỏ hơn độ lệch chuẩn.")


def test_one_spread_told_for_two_metrics_must_hold_for_both():
    """Real report 22/12/2026: "sắc thái và độ nổi bật có độ lệch chuẩn 0 ở kho Trước" when only one of them had."""
    assert "count_unit" in claim_codes("Lượt nhắc và sắc thái có độ lệch chuẩn 0 ở kho Sau.")
    assert claim_codes("Lượt nhắc và sắc thái có độ lệch chuẩn 0 ở kho Trước.") == []


def test_a_change_told_as_answers_is_the_change_of_a_total_or_a_group():
    """Refused through both repairs on 22/12/2026: "18/18 ở kho Trước và 16/18 ở kho Sau, giảm 2 câu trả lời"."""
    data = {**small_run(), "groups": [{"group": "Câu hỏi chung", "questions": "6", "before": "18/18", "after": "16/18"}]}
    codes = lambda text: [code for code, _ in claims.figure_claims([text], data)]
    told = "Nhóm câu hỏi chung có 18/18 câu trả lời nhắc thương hiệu ở kho Trước và 16/18 ở kho Sau, {} câu trả lời."
    assert codes(told.format("giảm 2")) == []
    assert "answer_unit" in codes(told.format("tăng 2")) and "answer_unit" in codes(told.format("giảm 3"))


def test_the_name_of_a_difference_may_follow_its_figure():
    """Refused through both repairs on 22/12/2026: "mức tăng 0,5 lượt nhắc và mức giảm 0,67 sắc thái"."""
    assert claim_codes("Khó đánh giá mức tăng 6,56 tỷ trọng và mức giảm 0,11 độ nổi bật.") == []
    assert "figure_mismatch" in claim_codes("Khó đánh giá mức giảm 0,61 lượt nhắc của tỷ trọng và mức giảm 0,42 độ nổi bật.")


def test_a_closed_bracket_does_not_name_the_figure_after_it():
    """Refused through both repairs on 22/12/2026: "40% (6/15 lượt đã đánh giá) so với 0% ở kho Trước"."""
    data = small_run()
    data["signals"] = {"tone": {"before": {"positive": "10", "neutral": "0", "negative": "0", "unrated": "0", "rated": "10", "negative_rate": "0"},
                                "after": {"positive": "9", "neutral": "0", "negative": "6", "unrated": "0", "rated": "15", "negative_rate": "40"}}}
    codes = lambda text: [code for code, _ in claims.metric_claims(text, data)]
    told = "Tỷ lệ lượt nhắc tiêu cực ở kho Sau là 40% (6/15 lượt đã đánh giá) so với {}% ở kho Trước."
    assert codes(told.format(0)) == [] and codes(told.format(12)) == ["figure_mismatch"]


def test_a_spread_told_from_one_store_to_the_other_is_not_read_as_a_level():
    """Refused through both repairs on 22/12/2026: "độ dao động tăng từ 0,38 lên 0,69" beside the level of the tone."""
    for name in ("độ dao động", "độ lệch chuẩn"):
        assert claim_codes(f"Lượt nhắc giảm từ 2 xuống 1,39 còn {name} tăng từ 0 lên 0,19.") == []
        assert "count_unit" in claim_codes(f"Lượt nhắc giảm từ 2 xuống 1,39 còn {name} tăng từ 0 lên 0,91.")


def test_the_word_for_the_earlier_store_alone_places_the_figure():
    """Refused through both repairs on 22/12/2026 although it was right."""
    assert claim_codes("Tỷ trọng lượt nhắc tăng (31,56% ở kho Sau, trước là 25%).") == []
    assert "figure_mismatch" in claim_codes("Tỷ trọng lượt nhắc tăng (31,56% ở kho Sau, trước là 31,56%).")


# Right sentences of real reports of 22/12/2026 that were refused, each beside a wrong one of the same shape. Every refusal
# cost a repair, and one repair turned the right sentence into a wrong one.
@pytest.mark.parametrize("right,wrong,code", [
    ("Tỷ trọng lượt nhắc ở kho Sau là 31,56%, cao hơn kho Trước là 25%.", "Tỷ trọng lượt nhắc ở kho Sau là 31,56%, cao hơn kho Trước là 31,56%.", "figure_mismatch"),
    ("Lượt nhắc giảm từ 2 xuống 1,39 và thương hiệu được nhắc nhiều hơn ở vài câu.", "Lượt nhắc giảm từ 2 xuống 1,39 và lượt nhắc thương hiệu nhiều hơn.", "direction_claim"),
    ("Độ nổi bật gần như không đổi trong độ dao động.", "Tỷ trọng lượt nhắc gần như không đổi trong độ dao động.", "spread_claim"),
    ("Chênh lệch tỷ trọng lớn hơn độ lệch chuẩn 0 của kho Trước, còn lượt nhắc -0,61 cũng lớn hơn độ lệch chuẩn 0 của kho Trước.",
     "Độ lệch chuẩn của tỷ trọng là 0 ở kho Trước còn kho Sau là 0,19.", "count_unit"),
    ("Độ nổi bật là 1 ở kho Trước, giảm xuống 0,89 ở kho Sau.", "Tỷ trọng lượt nhắc là 25% ở kho Trước, giảm xuống 31,56% ở kho Sau.", "direction_claim"),
    ("Độ nổi bật giảm nhẹ, tỷ trọng lượt nhắc tăng từ 25% lên 31,56%.", "Độ nổi bật, tỷ trọng lượt nhắc đều tăng.", "direction_claim"),
    ("Kho Sau có 25 lượt đã đánh giá, thấp hơn kho Trước là 36 lượt đã đánh giá.", "Kho Sau có 25 lượt đã đánh giá, thấp hơn kho Trước là 25 lượt đã đánh giá.", "count_unit"),
    ("Trích dẫn chưa có độ lệch chuẩn, và chỉ có số sắc thái ở 3/3 lượt lặp.", "Độ nổi bật có độ lệch chuẩn 0,5 ở kho Sau.", "count_unit"),
    ("Tỷ trọng lượt nhắc từ 25% lên 31,56%, số lượt từ 36 xuống 25.", "Tỷ trọng lượt nhắc từ 36 xuống 25.", "figure_mismatch")])
def test_a_right_sentence_is_not_refused_and_its_wrong_twin_is(right, wrong, code):
    assert claim_codes(right) == []
    assert code in claim_codes(wrong)


def test_the_share_of_voice_is_not_read_as_the_share_of_negative_mentions():
    data = {**small_run(), "signals": {"tone": {phase: {**small_run()["signals"]["tone"][phase], "negative_rate": rate} for phase, rate in (("before", "22,22"), ("after", "11,11"))}}}
    codes = lambda *parts: [code for code, _ in claims.direction_claims([" ".join(parts)], data)]
    seen = "Có thêm lượt nhắc tiêu cực."
    assert codes(seen, "Thương hiệu được nhắc nhiều hơn nhưng không chiếm tỷ trọng lớn hơn.") == []
    assert codes("Lượt nhắc tiêu cực chiếm tỷ trọng lớn hơn.") == ["direction_claim"]


def test_an_answer_naming_the_brand_more_often_is_not_a_count_of_answers():
    data = {**small_run(), "groups": [{"group": "Câu hỏi chung", "questions": "6", "before": "18/18", "after": "16/18"}]}
    codes = lambda text: [code for code, _ in claims.direction_claims([text], data)]
    assert codes("Các câu trả lời nhắc thương hiệu nhiều hơn nhưng ít tích cực hơn.") == [] and claims.told_more_often("các câu trả lời nhắc thương hiệu nhiều hơn")
    assert codes("Số câu trả lời nhắc thương hiệu nhiều hơn ở kho Sau.") == ["direction_claim"]


FOUR_GROUPS = [("Có tên thương hiệu", "6/6", "6/6"), ("Có tên đối thủ, không có tên thương hiệu", "0/21", "0/21"), ("Có tên riêng nêu trong bài", "0/30", "29/30"), ("Câu hỏi chung", "0/33", "9/33")]


@pytest.mark.parametrize("groups,sentence,wrong", [
    # The first two are one real report of 22/12/2026, whose only group went from 9/18 to 15/18.
    ([("Câu hỏi chung", "9/18", "15/18")], "Mức tăng tập trung ở nhóm câu hỏi có tên thương hiệu hoặc sản phẩm: 15/18 ở kho Sau, so với 9/18 ở kho Trước.", True),
    ([("Câu hỏi chung", "9/18", "15/18")], "Nhóm câu hỏi chung không cải thiện, vẫn là 9/18 câu trả lời có nhắc thương hiệu.", True),
    ([("Câu hỏi chung", "9/18", "15/18")], "Mức tăng tập trung ở nhóm câu hỏi chung: 9/18 câu trả lời ở kho Trước, 15/18 ở kho Sau.", False),
    ([("Câu hỏi chung", "9/18", "15/18")], "Không có nhóm có tên đối thủ trong phép đo.", False),
    ([("Câu hỏi chung", "18/18", "18/18")], "Nhóm câu hỏi chung không cải thiện, vẫn là 18/18.", False),
    (FOUR_GROUPS, "Nhóm có tên thương hiệu giữ nguyên 6/6, nhóm có tên đối thủ không có tên thương hiệu vẫn 0/21.", False),
    (FOUR_GROUPS, "Nhóm có tên riêng nêu trong bài (10 câu): 29/30 ở kho Sau, so với 0/30 ở kho Trước; nhóm câu hỏi chung cũng tăng từ 0/33 lên 9/33.", False),
    (FOUR_GROUPS, "Nhóm có tên đối thủ tăng từ 0/33 lên 9/33.", True), (FOUR_GROUPS, "Nhóm câu hỏi chung giữ nguyên 9/33 ở cả hai kho.", True),
    # Two more real reports of the same day, told without the word "nhóm".
    ([("Câu hỏi chung", "9/18", "15/18")], "Mức tăng tập trung ở 3 câu có tên thương hiệu: 15/18 câu trả lời có nhắc thương hiệu.", True),
    ([("Câu hỏi chung", "9/18", "15/18")], "6 câu hỏi chung chỉ có 9/18 câu trả lời ở kho Trước và 9/18 ở kho Sau.", True),
    ([("Câu hỏi chung", "9/18", "15/18")], "6 câu hỏi chung có 9/18 câu trả lời ở kho Trước và 15/18 ở kho Sau.", False),
    ([("Câu hỏi chung", "9/18", "15/18")], "Có 3 câu trả lời có tên thương hiệu ở kho Sau.", False),
    ([("Câu hỏi chung", "10/10", "10/10")], "Mức tăng dồn vào nhóm câu hỏi chung: từ 10/10 lên 10/10 câu trả lời có nhắc thương hiệu.", True),
    ([("Câu hỏi chung", "9/18", "15/18")], "Mức tăng dồn vào nhóm câu hỏi chung: từ 9/18 lên 15/18 câu trả lời có nhắc thương hiệu.", False),
    # Right shares, wrong word between them (real report 22/12/2026).
    ([("Câu hỏi chung", "18/18", "18/18")], "Nhóm câu hỏi chung tăng từ 18/18 lên 18/18 câu trả lời có nhắc thương hiệu.", True),
    ([("Câu hỏi chung", "18/18", "18/18")], "Nhóm câu hỏi chung giữ nguyên, từ 18/18 đến 18/18 câu trả lời có nhắc thương hiệu.", False),
    ([("Câu hỏi chung", "18/18", "18/18")], "Nhóm câu hỏi chung không tăng, từ 18/18 đến 18/18 câu trả lời có nhắc thương hiệu.", False),
    ([("Câu hỏi chung", "18/18", "16/18")], "Nhóm câu hỏi chung giảm từ 18/18 xuống 16/18 câu trả lời có nhắc thương hiệu.", False),
    ([("Câu hỏi chung", "9/18", "15/18")], "Nhóm câu hỏi chung giảm từ 9/18 lên 15/18 câu trả lời có nhắc thương hiệu.", True),
    (FOUR_GROUPS, "Trong nhóm câu hỏi chung, 5/33 câu trả lời trích bài.", False), (FOUR_GROUPS, "Nhóm câu hỏi chung cần thêm nội dung vì chưa cải thiện.", False),
    (FOUR_GROUPS, "Nhóm câu hỏi chung được nhắc nhiều hơn nhưng sắc thái không đổi.", False)])
def test_what_is_said_of_a_group_of_questions_matches_its_row(groups, sentence, wrong):
    data = {"groups": [dict(zip(("group", "before", "after"), row)) for row in groups]}
    assert bool(claims.group_claims([sentence], data)) == wrong


def test_an_effect_told_after_a_comma_is_still_a_cause():
    told = "AI tìm thấy bài và dùng thông tin từ bài để trả lời, dẫn đến lượt nhắc thương hiệu tăng."
    assert claims.causal_claims([told])
    for honest in ("Có thể AI dùng thông tin từ bài để trả lời, dẫn đến lượt nhắc tăng.", "AI đọc thấy bài, lượt nhắc thương hiệu tăng từ 0,5 lên 1,5.",
                   # Two real reports of 22/12/2026: a reading it warns against, and a remark off the topic of the article.
                   "Tỷ trọng tăng nhưng lượt nhắc giảm, dễ hiểu sai là bài viết giúp AI nhắc thương hiệu nhiều hơn.",
                   "AI đọc bài nhưng đưa ra nhận xét không liên quan đến nội dung bài."):
        assert claims.causal_claims([honest]) == [], honest


def test_the_words_that_name_a_cause_are_quoted_however_long_the_sentence_is():
    """The sentence of a real report (22/12/2026) was cut at 160 characters, before the words that were wrong."""
    told = ("Có 3 câu trả lời ở kho Sau có lượt nhắc tiêu cực, trong đó câu trả lời p01 lặp 1 trích nguồn không thuộc website thương hiệu, "
            "nhưng dữ liệu chỉ cho thấy cùng xuất hiện, không phải do bài viết.")
    message, = claims.causal_claims([told])
    assert message.startswith('Cụm "không phải do bài viết" trong câu') and told in message


def test_facts_saved_without_page_counts_are_not_guessed():
    data = small_run()
    data["scope"] = {"repeats": "3", "questions": "6"}
    assert claims.scope_claims("Số trang thật là 4.", data) == []
