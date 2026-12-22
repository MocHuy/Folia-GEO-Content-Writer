"""UC07: is a comparison of the two stores true? "Tỷ lệ tiêu cực ở kho Sau gấp đôi kho Trước" holds no figure to look up.

Each comparison is read as a claim: which quantity, which store is compared with which, and the ratio it states. The ratio
is then worked out from the measured figures. Review 21/12/2026: a share that fell from 22,22% to 11,11% was told as
doubled and passed, as only figures and the words "tăng", "giảm" were read.

A ratio over zero, over a missing figure, or of the tone (which may be negative) is never a true claim. Wording this module
does not know is left to the person who reads the report.
"""
import re

from .number_words import WORD, value_of
from .visibility_claims import (BREAK, KHO, NAMED, OF_A_RUN, ONE_CASE, PERCENT, PHASES, TONES, WAY, Facts, Table, clean, finding, holds, key_at, pairs_of, plain, real, shown, sides,
                                store_of, told, way_of)

NUMBER = r"\d+(?:\.\d{3})*(?:,\d+)?"
ABOUT = r"(?:(?P<{0}>khoảng|xấp xỉ|chừng|gần|hơn|quá) )?"
HALF = r"(?:một nửa|phân nửa|nửa|1/2)(?! (?:số|trong|trên|câu|lượt))"
PART = rf"(?:{HALF}|1/\d+(?!\d)|một phần (?:ba|tư|năm|sáu|mười))"
UP, DOWN = r"(?:tăng|cao hơn|nhiều hơn|lớn hơn|hơn)", r"(?:giảm|thấp hơn|ít hơn|nhỏ hơn|kém)"
FILL = r"(?: (?:chỉ|có|thêm|lên|đi|tới|đến|đúng|mất))*"
STORE = r"(?:ở |tại )?(?:kho )?(?:trước|sau)\b"
RELATIONS = (
    # gấp đôi, tăng gần gấp ba, cao gấp 2,5 lần, nhân đôi
    ("times", re.compile(rf"\b{ABOUT.format('near')}(?:gấp|nhân(?: lên)?(?= (?:đôi|ba|bốn|{NUMBER} lần)\b)) {ABOUT.format('about')}(?:đúng )?(?P<times>đôi|rưỡi|{NUMBER}(?! ?(?:đến|tới|-) ?\d)|{WORD})(?: lần)?\b")),
    ("more_times", re.compile(rf"\b{UP}{FILL} {ABOUT.format('about')}(?P<times>{NUMBER}) lần\b")),
    ("fewer_times", re.compile(rf"\b{DOWN}{FILL} {ABOUT.format('about')}(?P<times>{NUMBER}) lần\b")),
    # bằng một nửa, chỉ còn 1/3, giảm còn một nửa
    ("part", re.compile(rf"\b(?:bằng|còn)(?: chỉ| lại| đúng)* {ABOUT.format('about')}(?P<part>{PART})")),
    ("less_part", re.compile(rf"\b{DOWN}{FILL} {ABOUT.format('about')}(?P<part>{PART})")),
    ("more_part", re.compile(rf"\b{UP}{FILL} {ABOUT.format('about')}(?P<part>{PART})")),
    ("more_percent", re.compile(rf"\b{UP}{FILL} {ABOUT.format('about')}(?P<percent>{NUMBER}) ?(?:%|phần trăm)")),
    ("less_percent", re.compile(rf"\b{DOWN}{FILL} {ABOUT.format('about')}(?P<percent>{NUMBER}) ?(?:%|phần trăm)")),
    ("percent_of", re.compile(rf"\bbằng {ABOUT.format('about')}(?P<percent>{NUMBER}) ?%(?= (?:của |so với |mức )*{STORE})")),
    ("same", re.compile(r"\b(?:bằng nhau|như nhau|ngang nhau|ngang bằng|tương đương|không khác(?: nhau| biệt)?|không chênh lệch|bằng (?:với )?(?=(?:ở |tại )?kho (?:trước|sau)\b))")),
)
# "Một nửa số lượt nhắc ở kho Sau là tiêu cực", "phần lớn câu trả lời mang giọng tích cực": a share with no figure.
SHARE_OF = re.compile(rf"\b(?:(?P<most>phần lớn|đa số|hầu hết)|{ABOUT.format('about')}(?P<part>một nửa|phân nửa|nửa|1/\d+|một phần (?:ba|tư|năm|sáu|mười)))(?: tổng)?(?: số)? "
                      rf"(?:(?P<mentions>lượt(?: nhắc)?)|câu trả lời|phản hồi)(?: thương hiệu)?(?P<rest>(?:(?!\b(?:không|chưa|đối thủ)\b)[^,;.]){{0,45}}?) (?P<tone>tích cực|trung tính|tiêu cực)\b")
BY_COUNT = re.compile(rf"\b(?:tăng|giảm|thêm|bớt|nhiều hơn|ít hơn){FILL} (?P<count>\d+) (?:lượt|câu trả lời|phản hồi)\b(?! (?:đo|lặp|chạy|gọi|trích|{'|'.join(TONES)}|nhắc))")
PART_OF = {"ba": 3, "tư": 4, "năm": 5, "sáu": 6, "mười": 10}
DENIED = re.compile(r"\b(?:không|chưa)(?: hề| phải| phải là| thể)?(?: tăng| giảm| cao| nhiều)?(?: đến| tới| lên)? $")


def _part(word):
    return 1 / max(int(word[2:]), 1) if word.startswith("1/") else 1 / PART_OF[word.split()[-1]] if word.startswith("một phần") else .5


def _shares(line, lower, facts):
    """A share of the mentions or of the answers told in words."""
    issues = []
    for found in SHARE_OF.finditer(lower):
        tone, store = TONES[found["tone"]], store_of(lower, found.start(), found.start("rest"))
        few = facts.pair(tone if found["mentions"] else f"{tone}_answers")
        wholes = [pair for key in (("rated",) if found["mentions"] else ("answers", "rated_answers")) if (pair := facts.pair(key))]
        if not few or not wholes or ONE_CASE.search(lower) or not finding(lower, found.start(), found.end()):
            continue
        sides_ = [PHASES.index(store)] if store in PHASES else [0, 1]
        ratios = [[few[side] / whole[side] for whole in wholes if whole[side]] for side in sides_]
        near = .075 if found["about"] else .025
        right = [any(ratio > .5 if found["most"] else abs(ratio - _part(found["part"])) <= near for ratio in side) for side in ratios]
        if not (any(right) if store is None else all(right)):
            told_ = ", ".join(f"{plain(few[side])} trong {plain(wholes[0][side])} ở {KHO[PHASES[side]]}" for side in (0, 1))
            issues.append(("relation_claim", f"Câu \"{clean(line)}\" nói sai phần chiếm: số {'lượt nhắc' if found['mentions'] else 'câu trả lời có lượt nhắc'} {found['tone']} là {told_}."))
    return issues


def _differences(line, lower, seen, table, facts, earlier):
    """"Số lượt nhắc tiêu cực tăng thêm 2 lượt": the difference of two counts."""
    issues = []
    for found in BY_COUNT.finditer(lower):
        key = key_at(lower, found.start(), seen)
        pairs = [pair for pair in pairs_of(key, table, facts, earlier) if pair[2] and None not in pair] if key in table.rows else []
        if pairs and finding(lower, found.start(), found.end()) and not ONE_CASE.search(lower) and all(abs(after - before) != int(found["count"]) for before, after, _ in pairs):
            issues.append(("relation_claim", f"Câu \"{clean(line)}\" nói sai mức chênh lệch: {_fact(key, pairs, table)}, chênh {shown(abs(pairs[0][1] - pairs[0][0]))}."))
    return issues


def _stated(kind, found):
    """(ratio of the store spoken of to the other one, how far off it may be, the word of doubt)."""
    groups = found.groupdict()
    about = groups.get("about") or groups.get("near")
    if kind == "same":
        return 1.0, .05 if found[0] == "tương đương" else 0.0, None
    if groups.get("times"):
        word = groups["times"]
        times = {"đôi": 2.0, "rưỡi": 1.5}.get(word) or real(word) or float(value_of(word))
        return (1 / times if times else 0.0, .025, about) if kind == "fewer_times" else (times, .05, about)
    if groups.get("part"):
        word = groups["part"]
        few = _part(word)
        rest = found[0].split(word)[0]
        if kind == "less_part":
            # "giảm còn 1/3" leaves a third, "giảm 1/3" takes one away. For a half both are the same.
            return (few if " còn " in rest else 1 - few), .025, about
        return (1 + few if kind == "more_part" else few), .025, about
    percent = real(groups["percent"])
    step = .05 if "," in groups["percent"] else .5
    ratio = {"more_percent": 1 + percent / 100, "less_percent": 1 - percent / 100, "percent_of": percent / 100}[kind]
    return ratio, step / 100, about


def _fact(key, pairs, table):
    """The two figures and what they are to each other, in words the agent can copy."""
    before, after, *_ = table.rows[key][0]
    unit = "%" if key in PERCENT else ""
    text = f"số đo là {before}{unit} ở kho Trước và {after}{unit} ở kho Sau"
    first, second, _ = pairs[0]
    if key == "sentiment":
        return text + ". Sắc thái có thể âm nên không nói gấp mấy lần hay tăng giảm bao nhiêu %, chỉ nêu hai số"
    if None in (first, second):
        return text + ", thiếu số nên không so được gấp mấy lần"
    if first == 0 or second == 0:
        return text + ("" if first == second else ", một bên bằng 0 nên không nói gấp mấy lần")
    ratio, change = second / first, 100 * (second / first - 1)
    moved = "" if first == second else f", {'tăng' if change > 0 else 'giảm'} {shown(abs(change))}% so với ban đầu"
    return text + f"; kho Sau bằng {shown(ratio)} lần kho Trước{moved}"


def _key(lower, found, seen):
    """The quantity compared: "... về tỷ lệ tiêu cực" right after, else the nearest name before, else the first after."""
    rest = lower[found.end():]
    if after := re.match(r"[^,;.()]{0,30}?\b(?:về|xét theo|tính theo)\s+(?:số )?", rest):
        if NAMED.match(rest, after.end()):
            return key_at(lower, found.end() + after.end() + 1, seen, inside=True)
    if (key := key_at(lower, found.start(), seen)) != "":
        return key
    named = NAMED.search(BREAK.split(rest)[0])
    return key_at(lower, found.end() + named.start() + 1, seen, inside=True) if named else None


OF_SPREAD = re.compile(r" (?:lần )?(?:của |so với )?(?:độ lệch chuẩn|độ dao động)\b")


def _times_spread(line, key, told_, data):
    """"Chênh lệch +1,56 cao hơn 9 lần độ lệch chuẩn" compares a change with its spread, not one store with the other."""
    def number(value):
        return float(value.replace(".", "").replace(",", ".").lstrip("+")) if value and re.fullmatch(r"[+-]?[\d.,]+", value) else None
    row = next((item for item in data["metrics"] if item["metric"] == key), {})
    change, spreads = number(row.get("delta")), [number(row.get(f"std_{side}")) for side in ("before", "after")]
    ratios = [abs(change) / spread for spread in spreads if change is not None and spread]
    if any(told_ in (int(ratio), round(ratio), int(ratio) - 1) or abs(told_ - ratio) < 0.06 for ratio in ratios):
        return []
    right = " và ".join(f"{ratio:.1f}".replace(".", ",") for ratio in ratios) or "không tính được"
    return [("relation_claim", f"Câu \"{clean(line)}\" nói sai chênh lệch gấp mấy lần độ lệch chuẩn. Đúng là: {right}. Bỏ phép so này hoặc chỉ ghi hai con số.")]


def relation_claims(parts, data, earlier=False, single=False, flat=()):
    """(code, message) of each comparison the figures do not bear out. single: remarks about one answer."""
    if not data.get("metrics"):
        return []
    table, facts, issues = Table(data, earlier), Facts(data), []
    for line, lower, seen in told(parts):
        taken = []
        issues += _shares(line, lower, facts) + (_differences(line, lower, seen, table, facts, earlier) if not single else [])
        for kind, pattern in RELATIONS:
            for found in pattern.finditer(lower):
                if any(found.start() < end and start < found.end() for start, end in taken):
                    continue
                taken.append(found.span())
                key = _key(lower, found, seen)
                if not key or key not in table.rows or not finding(lower, found.start(), found.end()) or single and (key not in OF_A_RUN or ONE_CASE.search(lower)):
                    continue
                if kind.endswith("_percent") and key in PERCENT and re.match("tăng|giảm", found[0]):
                    continue  # "giảm 11,11%" of a share is read with the difference in points.
                if kind in ("times", "more_times") and OF_SPREAD.match(lower, found.end()):
                    issues += _times_spread(line, key, _stated(kind, found)[0], data)
                    continue
                pairs = pairs_of(key, table, facts, earlier)
                spoken, _ = sides(lower, found.start(), found.end(), bool(re.search(r"\b(?:tăng|giảm)\b", lower[max(0, found.start() - 12):found.end()])), earlier)
                ratio, off, about = _stated(kind, found)
                if kind == "same" and (key in flat or re.search(r"gần như\s*$", lower[:found.start()])):
                    continue
                turned = [(a, b, exact) if spoken == "after" else (b, a, exact) for a, b, exact in pairs]
                true = any(a == b if kind == "same" and not off and None not in (a, b) else holds(a, b, ratio, off, about, exact)
                           or kind == "more_times" and holds(a, b, ratio + 1, off, about, exact) for a, b, exact in turned) and (key != "sentiment" or kind == "same")
                if DENIED.search(lower[:found.start()]):
                    true = not true or key == "sentiment" or any(None in pair for pair in pairs)
                if not true:
                    issues.append(("relation_claim", f"Câu \"{clean(line)}\" nói sai quan hệ giữa hai kho: {_fact(key, pairs, table)}."))
    return list(dict.fromkeys(issues))


def unread_text(text, data, earlier=False):
    """The text without the comparisons checked here: "giảm 50%" is worked out from two measured figures, so its number need
    not be among them. A comparison of something the run has no figure of keeps its number."""
    table, rest = Table(data, earlier), []
    for line, lower, seen in told([text]):
        cut = [found.span() for kind, pattern in RELATIONS for found in pattern.finditer(lower)
               if _key(lower, found, seen) in table.rows and finding(lower, found.start(), found.end())]
        rest.append("".join(" " if any(start <= index < end for start, end in cut) else letter for index, letter in enumerate(line)))
    return " ".join(rest)


def rate_told(text, data):
    """Whether the text says the share of negative mentions fell: a claim about it, not only its name."""
    table, facts = Table(data), Facts(data)
    pairs = pairs_of("negative_rate", table, facts, False)
    levels = {value for value in (table.rows.get("negative_rate") or [((), ())])[0][:2] if value}
    for _, lower, seen in told([text]):
        def stated(start, end=None):
            """"Chưa thể kết luận hình ảnh xấu đi vì tỷ lệ giảm": the doubt is about what stands before the reason."""
            because = lower.rfind(" vì ", 0, start)
            if finding(lower, start, end) or because < 0:
                return finding(lower, start, end)
            cut = because + len(" vì ")
            return finding(lower[cut:], start - cut, None if end is None else end - cut)

        def about(position):
            return key_at(lower, position, seen) in ("negative_rate", "rate") and stated(position)
        for found in WAY.finditer(lower):
            if about(found.start()) and stated(found.start(), found.end()) and not found["no"] and way_of(lower, found) == "down":
                return True
        for kind, pattern in RELATIONS:
            for found in pattern.finditer(lower):
                if kind != "same" and _key(lower, found, seen) in ("negative_rate", "rate") and stated(found.start(), found.end()):
                    spoken, _ = sides(lower, found.start(), found.end(), bool(re.match(r"tăng|giảm", found[0])))
                    if any(holds(*((a, b) if spoken == "after" else (b, a)), *_stated(kind, found), exact) for a, b, exact in pairs):
                        return True
        if len(levels) == 2 and levels <= {item[0] for item in re.finditer(NUMBER, lower) if about(item.start())}:
            return True
    return False
