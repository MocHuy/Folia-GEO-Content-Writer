"""UC07: does a sentence of the report say what the measured figure is, and no more than the data shows?

A figure that exists somewhere in the run is not enough. Every number is read as a claim with a key (the quantity,
the store, the statistic, the unit, the whole it is a part of) and compared with the one figure that has the same key:
12 negative mentions are not 12 answers, 8 answers After are not 8 Before, the spread of one metric is not that of
another, and three repeats are not 180 tasks. Causes and verdicts are read clause by clause, so a doubt about one
thing never excuses a certainty about another.

Patterns read wording, not meaning; a sentence they do not recognise is left to the person who reads the report.
"""
import re
import unicodedata

from .number_words import spelled

TONES = {"tích cực": "positive", "trung tính": "neutral", "tiêu cực": "negative"}
WORDS = {key: word for word, key in TONES.items()}
TONE = r"(?:tích cực|trung tính|tiêu cực)"
INTEGER = r"\d+(?:\.\d{3})*"
NUM = r"(?<![\w/.,])([+-]?\d+(?:\.\d{3})*(?:,\d+)?)(?!\d|[.,]\d)"  # Never half of a number.
SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n")
PHASES = ("before", "after")
KHO = {"before": "kho Trước", "after": "kho Sau"}


def whole(text):
    return int(text.replace(".", ""))


def plain(number):
    return f"{number:,}".replace(",", ".")


def real(text):
    """The number behind a displayed figure, None for "Chưa có"."""
    try:
        return float(text.replace(".", "").replace(",", "."))
    except (AttributeError, ValueError):
        return None


def shown(number):
    return f"{number:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def unsigned(text):
    return text.lstrip("+-")


class Line(str):
    """A sentence, with its counts in figures; written keeps the words the report used."""
    written = ""


def lines(text):
    """(sentence, the same in lower case), in composed Unicode and with counts written in words as figures."""
    result = []
    for written in SENTENCE.split(unicodedata.normalize("NFC", text)):
        line = Line(spelled(written)[0])
        line.written = written
        result.append((line, line.lower()))
    return result


def clean(line):
    """The sentence as the report has it, short enough to quote back."""
    return getattr(line, "written", line).strip().rstrip(".")[:160]


def told(parts):
    """(sentence, lower case, whether an earlier sentence of the same part spoke of negative mentions)."""
    for part in parts:
        seen = False
        for line, lower in lines(part):
            yield line, lower, seen
            seen = seen or "tiêu cực" in lower


def tones(data):
    return (data.get("signals") or {}).get("tone") or {}


def tone_pair(data, key):
    """(before, after) of one tone figure, or None for a report whose facts do not hold it."""
    pair = tuple(tones(data).get(phase, {}).get(key) for phase in PHASES)
    return None if None in pair else pair


# --- which store a number belongs to ----------------------------------------------------------------------------

_STORES = (r"(?:kho (?P<one>trước|sau)|(?:ở|tại|bản|phía) (?P<short>trước|sau)(?! (?:khi|đó|này))|(?P<both>(?:cả )?hai kho)"
           r"|(?P<when>trước|sau)(?: khi| lúc)? (?:có|thêm|đưa|bổ sung|đăng|viết)(?: \w+){0,2}? bài"
           r"|(?P<each>(?:mỗi|từng) kho)|(?P<first>trước đó|ban đầu))\b")
STORE_AFTER = re.compile(r"\b" + _STORES)
# "so với kho Trước" names the other side of a comparison, not the place of the count.
STORE_LEFT = re.compile(r"(?<!so với )(?<!so với ở )(?<!hơn )(?<!khác )(?<!như )\b" + _STORES)
# Where the words belonging to a count stop.
STOP = re.compile(r"[,;:()\d]|\.(?!\d)|\b(?:và|nhưng|trong khi|còn|gồm|so với|dù|song)\b")


def tail(text, end):
    """The words that still describe a count: "8 câu trả lời [ở kho Sau có lượt nhắc tiêu cực]"."""
    rest = text[end:end + 90]
    stop = STOP.search(rest)
    return rest[:stop.start()] if stop else rest


def store_of(sentence, start, end):
    """before, after, each or both; None when the sentence names no store for the count at start:end.

    The store right after the count ("8 câu trả lời tiêu cực ở kho Sau") goes first, then the last one named before
    it ("Kho Trước có 0 và kho Sau có 8 ...")."""
    left = list(STORE_LEFT.finditer(sentence, 0, start))
    found = STORE_AFTER.search(tail(sentence, end))
    # "(tỷ lệ 44,44% ở kho Sau, trước là 0%)": the word alone, right before the figure.
    if not found and (alone := re.search(r"[,;(] ?(?:còn |và )?(trước|sau)(?: đó| đây)? (?:(?:là|chỉ|còn|ở mức) )*$", sentence[:start])):
        return "before" if alone[1] == "trước" else "after"
    found = found or (left[-1] if left else None)
    # "Cao hơn kho Trước là 0 trên 18 lượt": the store just named, unless the words after the count name one.
    if (beside := re.search(r"\b(?:hơn|so với)(?: ở)? kho (trước|sau) (?:(?:là|có|chỉ|với) )+$", sentence[:start])) and not STORE_AFTER.search(tail(sentence, end)):
        return "before" if beside[1] == "trước" else "after"
    if not found:
        return None
    if side := found["one"] or found["short"] or found["when"]:
        return "before" if side == "trước" else "after"
    return "both" if found["both"] else "each" if found["each"] else "before"


def phases(store):
    return (store,) if store in PHASES else PHASES


def at(pair, store):
    """The figures of a (before, after) pair that the store named may mean."""
    return {pair[PHASES.index(phase)] for phase in phases(store)}


# --- the counts of the run, by key ------------------------------------------------------------------------------

def _number(value):
    return whole(value) if isinstance(value, str) and re.fullmatch(INTEGER, value) else None


def _fraction(text):
    found = re.fullmatch(rf"({INTEGER})/({INTEGER})", str(text or ""))
    return (whole(found[1]), whole(found[2])) if found else None


OBSERVED = re.compile(r"(\d+)/\d+")


class Facts:
    """Counts of the run by quantity and store. One the saved facts do not hold is None and is not checked."""

    def __init__(self, data):
        self.data, status = data, data.get("status") or {}
        scope, use = data.get("scope") or {}, data.get("article_use") or {}
        self.repeats = _number(scope.get("repeats"))
        self.status = {key: _number(status.get(key)) for key in ("succeeded", "total", "failed", "pending")}
        self.states = set(self.status.values()) - {None}
        self.calls = _number((data.get("cost") or {}).get("calls"))
        self.tone = {phase: {key: _number(value) for key, value in tones(data).get(phase, {}).items() if key != "negative_rate"} for phase in PHASES}
        self.groups = {phase: [pair for row in data.get("groups", []) if (pair := _fraction(row.get(phase)))] for phase in PHASES}
        self.use = {key: _number(use.get(key)) for key in ("cited", "retrieved", "answered")}
        self.read = len(data.get("tone_evidence") or [])
        # Repeats that gave a figure, per store. Listed only for the metrics that lack some; the others had them all.
        few = [OBSERVED.findall(row) for row in (data.get("signals") or {}).get("few_observations", [])]
        rest = {self.repeats} if len(few) < len(data.get("metrics") or []) else set()
        self.observed = {phase: {whole(row[side]) for row in few if len(row) == 2} | rest for side, phase in enumerate(PHASES)} if few else {}
        # Counts about one question, the analysis agent, the whole run or the earlier one: they name no store of this run.
        earlier = [row[key] for row in (data.get("previous_run") or {}).get("groups_after", []) for key in ("previous", "current")]
        self.loose_pairs = {pair for text in (*(row.get("named") for row in data.get("gaps", [])), *earlier) if (pair := _fraction(text))}
        self.loose_pairs |= {(done, self.status["total"]) for done in self.states}
        self.loose = {part for pair in self.loose_pairs for part in pair} | self.states | {self.repeats}
        self.loose |= {whole(n) for n in re.findall(INTEGER, str(data.get("analysis_agent") or ""))}

    def pair(self, key):
        """(before, after) of one tone count, or None."""
        values = tuple(self.tone[phase].get(key) for phase in PHASES)
        return None if None in values else values

    def answers(self, phase):
        return self.tone[phase].get("answers") or (self.use["answered"] if phase == "after" else None) or sum(row[1] for row in self.groups[phase]) or None

    def named(self, phase):
        """Answers that name the brand."""
        return sum(row[0] for row in self.groups[phase]) if self.groups[phase] else None

    def mentions(self):
        kinds = [self.pair(key) for key in (*TONES.values(), "unrated")]
        return None if None in kinds else tuple(map(sum, zip(*kinds)))

    def answer_counts(self, phase):
        """Every count of answers of one store, whatever it counts."""
        counts = {value for key, value in self.tone[phase].items() if key == "answers" or key.endswith("_answers")}
        counts |= {self.answers(phase), self.named(phase), *(part for row in self.groups[phase] for part in row)}
        return (counts | (set(self.use.values()) if phase == "after" else set())) - {None}

    def wholes(self, phase):
        """What a share of the answers of one store may be out of."""
        found = {self.answers(phase), self.tone[phase].get("rated_answers"), self.named(phase), *(row[1] for row in self.groups[phase])}
        return (found | ({self.use["retrieved"], self.use["answered"]} if phase == "after" else set())) - {None, 0}


CHANGE = re.compile(r"\b(?:thêm|tăng|giảm|bớt|nhiều hơn|ít hơn|hơn|chênh(?: lệch)?)(?: thêm| khoảng| đúng| tới| là)*\s*$")


def fits(value, pair, store, told_before):
    """The count belongs to the store named. With no store either one may be meant; a difference must be told as one."""
    apart = re.search(r"\b(?:hơn|so với)(?: ở)? kho (?:trước|sau) là $", told_before)
    if value == abs(pair[1] - pair[0]) and (apart or CHANGE.search(told_before) and store != "before"):
        return True
    if store == "each":
        return value == pair[0] == pair[1]
    return value == sum(pair) if store == "both" else value in at(pair, store)


# --- counts with a unit -----------------------------------------------------------------------------------------

PART = NUM + rf"(?:\s*/\s*({INTEGER})|\s+(?:trên|trong)(?: tổng)?(?: số)?\s+({INTEGER}))?\s+"
ANSWERS = re.compile(PART + rf"(?:câu trả lời|phản hồi|lượt trả lời|câu(?= {TONE}))(?!\w)")
TONED = re.compile(PART + rf"(?:lượt|lần)(?: nhắc)?(?: thương hiệu)?(?: có giọng)? ({TONE})")
RATED = re.compile(PART + r"lượt(?: nhắc)?(?: thương hiệu)? (?:đã |được )+đánh giá")
NAMING = re.compile(NUM + r"\s+lượt (?:trả lời )?(?:có|được) nhắc(?: đến| tới| tên| của)? thương hiệu\b(?! (?:của )?đối thủ)")
MENTIONS = re.compile(PART + rf"lượt nhắc(?: thương hiệu)?(?! (?:có giọng )?{TONE}| (?:đã |được )+đánh giá|(?: của)?(?: các)? đối thủ| của)(?!\w)")
CITED = re.compile(NUM + r"\s+(?:lượt|lần) trích\b")
MENTION_RATE = re.compile(NUM + r"\s?%\s+(?:số )?lượt(?: nhắc)?(?: thương hiệu)? tiêu cực")
RUNS = re.compile(NUM + r"\s+(lượt đo|lần đo|lượt lặp|lần lặp|lượt chạy|lần chạy|tác vụ|lượt|lần)\b"
                  rf"(?! (?:trả lời|nhắc|trích|gọi|{TONE}|được nhắc|có nhắc|đã đánh giá|được đánh giá))")
CALLS = re.compile(NUM + r"\s+(?:lần|lượt|lời) gọi (?:model|mô hình|api)\b")
# "Chỉ có 2 lượt đo ở kho Trước và 3 lượt ở kho Sau" (real reports 22/12/2026, when each store had one).
ONLY_RUNS = re.compile(NUM + r" lượt(?: đo| lặp)? (?:ở |tại )+kho (trước|sau)\b")
PER_QUESTION = re.compile(r"\b(?:mỗi|một|từng) câu(?: hỏi)?\b(?! trả lời)")
ADVICE = re.compile(r"\b(?:nên|cần|hãy|lần (?:đo )?sau|đề xuất|khuyến nghị|có thể (?:tăng|thêm|đo))\b")
# One answer or one question: its counts are not counts of a store.
ONE_CASE = re.compile(r"\b(?:câu (?:hỏi |trả lời )?(?:này|đó)|cùng câu|q\d+|ví dụ)\b")
NONE_OF = re.compile(r"\b(?:không|chưa)(?: hề| còn)?(?: có| thấy| ghi nhận| xuất hiện| phát sinh)+(?: thêm)?(?: bất kỳ| một)*"
                     rf" (câu trả lời|phản hồi|lượt(?: nhắc)?|nhận xét|lời nhắc)(?: thương hiệu)?(?: nào)?(?: có giọng| mang giọng)? ({TONE})")
TRAILING = re.compile(rf"^[^,;.:()\d]{{0,45}}?\b(?:trên|trong)(?: tổng)?(?: số)?\s+({INTEGER})(?![\d.,/]*\d)(?!\s*(?:%|lượt|lần|câu|phản hồi|trang|kho|đoạn|tác vụ))")
# What an answer is counted for: the words after the count, and the figure with that meaning.
COUNTED_FOR = ((re.compile(r"\b(?:trích|dẫn)(?: dẫn)?(?: lại)?(?: từ)?(?: được)? bài\b"), "cited"),
               (re.compile(r"\b(?:đọc|truy hồi|tìm)(?: được| thấy)*(?: nội dung)? bài\b"), "retrieved"),
               (re.compile(r"\bnhắc(?: đến| tới| tên)* thương hiệu\b(?! đối thủ)"), "named"))


def _both_stores(pair):
    return f"{plain(pair[0])} ở kho Trước và {plain(pair[1])} ở kho Sau"


def _as_written(line, issues):
    """Issues that quote a count in figures also quote the sentence that had it in words, so the agent finds it."""
    if getattr(line, "written", line) == line:
        return issues
    return [(code, message if clean(line) in message else f"{message} Câu trong báo cáo: \"{clean(line)}\".") for code, message in issues]


def answer_units(text, data):
    """Each number told with a unit must be the count of that thing, in that store, out of that whole."""
    if "status" not in data or "scope" not in data:
        return []
    facts = Facts(data)
    return [issue for line, lower in lines(text) for check in (_answers, _none_of, _mentions, _runs) for issue in _as_written(line, check(line, lower, facts))]


def _counts(pattern, lower):
    """(match, value) of every whole number told with this unit; an average has a comma and is the metrics' affair."""
    return [(found, whole(unsigned(found[1]))) for found in pattern.finditer(lower) if "," not in found[1]]


def _share_problem(value, out_of):
    if out_of == 0:
        return "không có tỷ số nào trên 0"
    return f"{plain(value)} không thể là một phần của {plain(out_of)}" if value > out_of else None


def _out_of(found, lower):
    """The whole the count is said to be part of: "8/90", "8 trên 90 câu trả lời", "8 câu trả lời tiêu cực trên 90"."""
    if inner := found[2] or found[3]:
        return whole(inner)
    trailing = TRAILING.match(lower[found.end():])
    return whole(trailing[1]) if trailing else None


def _answers(line, lower, facts):
    issues, negative = [], facts.pair("negative_answers")
    for found, value in _counts(ANSWERS, lower):
        out_of, words, before = _out_of(found, lower), tail(lower, found.end()), lower[:found.start()]
        store = store_of(lower, found.start(), found.end())
        tone = next((key for word, key in TONES.items() if re.search(rf"\b{word}\b", words)), None)
        counted = next((key for pattern, key in COUNTED_FOR if pattern.search(words)), None)
        if PER_QUESTION.search(before):
            if facts.repeats:
                most = 2 * facts.repeats
                counts = {most} if store == "both" else {facts.repeats} if store else {facts.repeats, most}
                if value > most if tone or counted or out_of else value not in counts:
                    issues.append(("count_unit", f"\"{found[0]}\" không đúng: mỗi câu hỏi có {facts.repeats} câu trả lời ở mỗi kho, {most} trên cả hai kho."))
            continue
        problem = _share_problem(value, out_of) if out_of is not None else None
        # "2/3 câu trả lời" of one question: the facts hold no total for it.
        one_case = facts.repeats and (ONE_CASE.search(lower) or out_of in (facts.repeats, 2 * facts.repeats) and not tone)
        if not problem and not one_case:
            problem = _answer_problem(value, out_of, store, tone, counted, words, before, facts)
            # "Có 5 câu trả lời nhắc thương hiệu tiêu cực, trong đó 3 câu ở kho Sau": first both stores, then one of them.
            if problem and store is None and re.match(r"[^.;]*\btrong đó\b", lower[found.end():]):
                problem = _answer_problem(value, out_of, "both", tone, counted, words, before, facts) and problem
        if not problem:
            continue
        hint = ""
        mentioned = {number for key in (*TONES.values(), "rated") if (pair := facts.pair(key)) for number in at(pair, store)} | at(facts.mentions() or (None, None), store)
        if taken := {value, out_of} & (mentioned - {None, 0}):
            hint = f" {', '.join(map(plain, sorted(taken)))} là số lượt nhắc; một câu trả lời có thể nhắc thương hiệu nhiều lần."
        if negative and (hint or tone == "negative"):
            hint += f" Số câu trả lời có lượt nhắc tiêu cực là {_both_stores(negative)}."
        near = clean(line) if line != line.written else line[max(0, found.start() - 40):found.end()].strip()
        issues.append(("answer_unit", f"Đoạn \"{near}\" không khớp số câu trả lời của lần đo: {problem}.{hint}"))
    return issues


def _answer_problem(value, out_of, store, tone, counted, words, before, facts):
    """Why this count of answers is not one the run holds under the same key, or None."""
    sides, place = phases(store), f" ở {KHO[store]}" if store in PHASES else ""
    # "90 câu trả lời không có lượt nhắc tiêu cực" counts the rest of them.
    # Said after the tone, a "không" is about something else ("nhắc thương hiệu tiêu cực kèm một nguồn không thuộc website").
    denied = re.search(r"\b(?:không|chưa)\b", words[:re.search(rf"\b{WORDS[tone]}\b", words).start()] if tone else words)
    if out_of is not None and (value, out_of) not in facts.loose_pairs and not any(out_of in facts.wholes(side) for side in sides):
        return f"không có tổng {plain(out_of)} câu trả lời{place}"
    if tone:
        pair = facts.pair(f"{tone}_answers")
        if pair is None or tone == "negative" and value == facts.read and re.search(r"\b(?:đọc|xem|mẫu|dẫn|trích)\b", before):
            return None  # The list of negative answers is cut short, so its length may be told as what was read.
        if denied:
            rest = {total - pair[PHASES.index(side)] for side in sides for total in facts.wholes(side)}
            return None if value in rest else f"số câu trả lời không có lượt nhắc {WORDS[tone]}{place} không phải {plain(value)}"
        return None if fits(value, pair, store, before) else f"số câu trả lời có lượt nhắc {WORDS[tone]}{place} không phải {plain(value)}"
    if counted == "named" and facts.groups["before"] and facts.groups["after"]:
        rows = {side: [(facts.named(side), facts.answers(side)), *facts.groups[side]] for side in sides}
        rows[None] = list(facts.loose_pairs)
        good = {(total or 0) - part if denied else part for pairs in rows.values() for part, total in pairs}
        good |= set() if denied else {facts.tone[side].get("rated_answers") for side in sides}
        changed = not denied and fits(value, (facts.named("before"), facts.named("after")), store, before)
        return None if value in good or changed else f"số câu trả lời {'không ' if denied else ''}nhắc thương hiệu{place} không phải {plain(value)}"
    if counted in ("cited", "retrieved") and (count := facts.use[counted]) is not None:
        good = {total - count for total in (facts.use["answered"], facts.use["retrieved"]) if total} if denied else {count}
        return None if value in good and store != "before" else f"số câu trả lời {'trích' if counted == 'cited' else 'đọc được'} bài viết là {plain(count)} ở kho Sau"
    # "18/18 ở kho Trước và 16/18 ở kho Sau, giảm 2 câu trả lời": the change of a total or of one group, told in its direction.
    if (way := CHANGE.search(before)) and store != "before" and not denied:
        fewer = bool(re.search(r"giảm|bớt|ít hơn", way[0]))
        shares = [(facts.named("before"), facts.named("after")), *((left[0], right[0]) for left, right in zip(facts.groups["before"], facts.groups["after"]))]
        if any(None not in pair and value == (pair[0] - pair[1] if fewer else pair[1] - pair[0]) for pair in shares):
            return None
    held = [facts.answer_counts(side) for side in sides]
    if store in PHASES or store == "each":
        good = set.intersection(*held)
    else:
        good = set().union(*held) | facts.loose | {facts.read} | ({sum(filter(None, map(facts.answers, PHASES)))} if store == "both" else set())
    return None if value in good or (value, out_of) in facts.loose_pairs else f"không có số câu trả lời nào là {plain(value)}{place}"


def _none_of(line, lower, facts):
    """"Kho Sau không có phản hồi tiêu cực" is a count of zero."""
    issues = []
    for found in NONE_OF.finditer(lower):
        before = lower[:found.start()]
        # "82 câu trả lời không có nhận xét tiêu cực" is about those answers, checked above.
        if re.search(rf"{INTEGER}(?:/{INTEGER})? (?:câu|phản hồi|lượt)[^,;.]*$", before) or re.search(r"\b(?:nhóm|mỗi|lượt \d)\b", before) or ONE_CASE.search(lower):
            continue
        key, store = TONES[found[2]], store_of(lower, found.start(), found.end())
        answers = found[1] in ("câu trả lời", "phản hồi") and facts.pair(f"{key}_answers")
        pair = answers or facts.pair(key)
        if pair and (min if store is None else max)(at(pair, store)):
            issues.append(("answer_unit", f"\"{clean(line)}\" không đúng: số {'câu trả lời có lượt nhắc' if answers else 'lượt nhắc'} {found[2]} là {_both_stores(pair)}."))
    return issues


def _toned(found, value, lower, pair, share):
    if pair is None or ONE_CASE.search(lower):
        return []
    store = store_of(lower, found.start(), found.end())
    problem = share(value, found, store)
    if not problem and fits(value, pair, store, lower[:found.start()]):
        return []
    return [("answer_unit", f"\"{found[0]}\" không đúng dữ liệu: {problem + '. Số' if problem else 'số'} lượt nhắc {found[4]} là {_both_stores(pair)}. "
                            "Một câu trả lời có thể có nhiều lượt nhắc; nếu muốn nói số câu thì viết \"câu trả lời\".")]


def _mentions(line, lower, facts):
    issues, total, rated = [], facts.mentions(), facts.pair("rated")

    def share(value, found, store):
        """What is wrong with the whole of "12/60 lượt nhắc tiêu cực", or None."""
        out_of = _out_of(found, lower)
        if out_of is None:
            return None
        wholes = {count for pair in (total, rated) if pair for count in at(pair, store)}
        return _share_problem(value, out_of) or (f"không có tổng {plain(out_of)} lượt nhắc" if wholes and out_of not in wholes else None)

    def labelled(value, store):
        return any(value in at(pair, store) for key in (*TONES.values(), "unrated", "rated") if (pair := facts.pair(key)))
    issues += [issue for found, value in _counts(TONED, lower) for issue in _toned(found, value, lower, facts.pair(TONES[found[4]]), share)]
    for found in MENTION_RATE.finditer(lower):
        rate = tone_pair(facts.data, "negative_rate")
        if rate and found[1] not in at(rate, store_of(lower, found.start(), found.end())):
            issues.append(("count_unit", f"\"{found[0]}\" không đúng: tỷ lệ lượt nhắc tiêu cực là {rate[0]}% ở kho Trước và {rate[1]}% ở kho Sau."))
    for found, value in _counts(RATED, lower) if rated else ():
        store = store_of(lower, found.start(), found.end())
        part = found[2] or found[3]
        problem = share(value, found, store) if part else None
        if problem or not (labelled(value, store) if part else fits(value, rated, store, lower[:found.start()])):
            other = " Con số này là số câu trả lời." if value in facts.answer_counts("before") | facts.answer_counts("after") else ""
            issues.append(("count_unit", f"\"{found[0]}\" không đúng: số lượt nhắc đã đánh giá là {_both_stores(rated)}.{other}"))
    rows = {row["metric"]: row for row in facts.data.get("metrics", [])}
    if total:
        naming = tuple(facts.named(phase) or 0 for phase in PHASES)
        said = f"lượt có nhắc thương hiệu là {_both_stores(total)}, nằm trong {plain(naming[0])} và {plain(naming[1])} câu trả lời"
        for found, value in _counts(NAMING, lower):
            store, before = store_of(lower, found.start(), found.end()), lower[:found.start()]
            if not (fits(value, total, store, before) or fits(value, naming, store, before)):
                issues.append(("count_unit", f"\"{found[0]}\" không đúng: {said}. Số lượt lặp của phép đo ({facts.repeats}) là đại lượng khác."))
        average = rows.get("brand_mentions")
        for found, value in _counts(MENTIONS, lower):
            store, before = store_of(lower, found.start(), found.end()), lower[:found.start()]
            if ONE_CASE.search(lower) or average and unsigned(found[1]) in (average["before"], average["after"], unsigned(average["delta"])):
                continue
            # "12 lượt nhắc mang giọng tiêu cực" and "12/60 lượt nhắc" are a part of them.
            part = (_out_of(found, lower) is not None or re.search(TONE + "|nhãn", tail(lower, found.end()))) and labelled(value, store)
            if problem := share(value, found, store) or (None if part or fits(value, total, store, before) else f"không có {plain(value)} lượt nhắc như vậy"):
                issues.append(("count_unit", f"\"{found[0]}\" không đúng: {problem}; {said}."))
    if cited := rows.get("citation"):
        for found in CITED.finditer(lower):
            # The total is the average times the answers, as far as two decimals can tell.
            totals = [(real(cited[phase]), facts.answers(phase)) for phase in phases(store_of(lower, found.start(), found.end()))]
            if found[1] not in (cited["before"], cited["after"], unsigned(cited["delta"])) and not any(
                    mean and count and abs(real(found[1]) - mean * count) <= .005 * count + .5 for mean, count in totals):
                issues.append(("count_unit", f"\"{found[0]}\" không đúng: trích dẫn website trung bình mỗi câu trả lời là {cited['before']} ở kho Trước "
                                             f"và {cited['after']} ở kho Sau. Số câu trả lời có trích bài thì viết \"câu trả lời\"."))
    return issues


def _runs(line, lower, facts):
    """Repeats, tasks and model calls are three quantities; "mỗi câu hỏi" and "mỗi kho" say which total is meant."""
    issues, repeats = [], facts.repeats
    for found, value in _counts(CALLS, lower):
        if facts.calls is not None and value != facts.calls:
            issues.append(("count_unit", f"\"{found[0]}\" không đúng: lần đo này có {plain(facts.calls)} lời gọi model. Số tác vụ là đại lượng khác."))
    if not repeats or ADVICE.search(lower):
        return issues
    if facts.observed and (only := re.search(r"\bchỉ (?:mới )?có (?=\d+ lượt (?:đo|lặp))[^.;]*", lower)):
        for found, value in _counts(ONLY_RUNS, only[0]):
            if value not in facts.observed["before" if found[2] == "trước" else "after"]:
                most = [max(facts.observed[phase]) for phase in PHASES]
                return [*issues, ("count_unit", f"\"{found[0]}\" không đúng: các chỉ số có số ở {most[0]}/{repeats} lượt lặp của phép đo tại kho Trước, {most[1]}/{repeats} tại kho Sau.")]
    for found, value in _counts(RUNS, lower):
        unit, before, store = found[2], lower[:found.start()], store_of(lower, found.start(), found.end())
        around = BREAK.split(before)[-1]
        if PER_QUESTION.search(around) or PER_QUESTION.search(tail(lower, found.end())):
            both = 2 * repeats
            right = {both} if store == "both" or "tổng cộng" in around else {repeats, both} if unit == "tác vụ" and store is None else {repeats}
            # "có 1 lượt không nhắc": some of the repeats of a question.
            fine = value in right or unit in ("lượt", "lần") and value < repeats
            said = f"mỗi câu hỏi có {repeats} lượt đo ở mỗi kho, {both} trên cả hai kho"
        elif unit in ("lượt", "lần"):
            continue
        elif unit == "tác vụ":
            total = facts.status["total"] or 0
            fine = value in (facts.states if store in (None, "both") else {facts.answers(side) for side in phases(store)} | {total // 2})
            said = f"phép đo có {plain(total)} tác vụ trên cả hai kho"
        else:
            fine = value in (facts.states if store is None else set()) | set(range(1, repeats + 1))
            said = f"mỗi câu hỏi có {repeats} lượt đo ở mỗi kho"
        if not fine:
            issues.append(("count_unit", f"\"{found[0]}\" không đúng: {said}."))
    return issues


# --- a figure next to the name of a metric ----------------------------------------------------------------------

# Longest names first, so "lượt nhắc tiêu cực" is not read as "lượt nhắc".
NAMES = (
    ("negative_answer_rate", r"t[ỷỉ] lệ (?:câu trả lời|phản hồi)(?: có)?(?: lượt nhắc| nhận xét)? tiêu cực"),
    ("negative_rate", r"t[ỷỉ] (?:lệ|trọng) (?:lượt )?(?:nhắc )?(?:thương hiệu )?(?:nhận xét )?tiêu cực"),
    ("named_answers", r"(?:câu trả lời|phản hồi) (?:có )?nhắc(?: đến| tới| tên)? thương hiệu"),
    ("unrated", r"lượt(?: nhắc)?(?: thương hiệu)? chưa (?:được )?đánh giá"), ("rated", r"lượt(?: nhắc)?(?: thương hiệu)? (?:đã |được )+đánh giá"),
    *((f"{key}_answers", rf"(?:câu trả lời|phản hồi)(?: có)?(?: lượt nhắc| nhận xét| giọng)? {word}") for word, key in TONES.items()),
    *((key, rf"lượt(?: nhắc)?(?: thương hiệu)?(?: có giọng)? {word}") for word, key in TONES.items()),
    ("negative_any", r"(?:nhận xét|sắc thái) tiêu cực(?! hơn)"),
    # "Lượt nhắc tiêu cực tăng nhưng chiếm tỷ trọng thấp hơn" is about their share of the mentions, not the share of voice.
    ("rate", r"chiếm (?:một |phần )?t[ỷỉ] trọng"),
    ("share_of_voice", r"t[ỷỉ] trọng(?: lượt nhắc)?(?: thương hiệu)?"), ("citation", r"trích dẫn(?: website)?(?: thương hiệu)?"),
    ("sentiment", r"sắc thái"), ("prominence", r"độ nổi bật"),
    # Other quantities: a number after them is not a figure of the five metrics.
    (None, r"lượt nhắc (?:của )?(?:các )?đối thủ|(?<!so với )(?<!so với các )đối thủ|(?<!mỗi )câu trả lời|phản hồi|nhóm|câu hỏi|t[ỷỉ] lệ (?:trích|nhắc|truy hồi|câu)"),
    ("rate", r"t[ỷỉ] lệ"),
    # "Tỷ lệ tiêu cực từ 0% lên 44,44%, số lượt từ 0 lên 12": mentions of a kind told before, not the rate.
    (None, r"số lượt(?= ?$| (?:từ|tăng|giảm|là|cũng|chỉ|vẫn)\b)"),
    ("brand_mentions", r"lượt nhắc(?: thương hiệu)?"),
)
NAMED = re.compile("|".join(f"(?P<n{i}>\\b(?:{pattern})\\b)" for i, (_, pattern) in enumerate(NAMES)))
# "Lượt nhắc, độ nổi bật và tỷ trọng ...": one run of names sharing what comes after.
JOINED = re.compile(r"\s*(?:của thương hiệu )?(?:, và|,|và|cùng(?: với)?|lẫn|cũng như)\s*(?:cả )?(?:số )?")
ARROW = r"(?:\s+(?:lên|xuống|thành|đến|còn|sang)\s+|\s*(?:→|->)\s*)"
FROM_TO = re.compile(r"(?:\btừ\s+|\()" + NUM + r"\s?%?" + ARROW + NUM + r"(?!\s*(?:lượt|lần|câu)\b)(?!/)")
GROUP_FROM_TO = re.compile(r"\btừ\s+(\d+/\d+)" + ARROW + r"(\d+/\d+)")
BY = re.compile(r"\b(?:tăng|giảm)(?: thêm| khoảng)?\s+" + NUM + r"(\s?%|\s+phần trăm|\s+điểm)?(?!\s*(?:lượt|lần|câu)\b)(?!/)")
IN_STORE = re.compile(NUM + r"\s?%?\s+(?:ở|trong|của) kho (?:trước|sau)\b")
IS = re.compile(r"\b(?:là|đạt|bằng|ở mức|mức|còn|trung bình)\s+(?:khoảng |chỉ |chỉ còn )?" + NUM
                + r"\s?%?(?!\s*(?:lượt|lần|câu|phản hồi|trang|kho|đoạn|tác vụ|đồng|g|gam|điểm)\b)(?!/)(?!\s?%?" + ARROW + r"\d)")
# "Độ dao động" is the same statistic when a figure of its own follows ("độ dao động tăng từ 0,38 lên 0,69").
DEVIATION = re.compile(r"\b(?:độ lệch chuẩn|độ lệch|sd|std|độ dao động(?=(?: (?:cũng|là|tăng|giảm|nhẹ|mạnh|từ|ở kho (?:trước|sau)))*[ (]+\d))\b(?! (?:tính|qua))")
SPREAD_FROM_TO = re.compile(r"(?: (?:cũng|tăng|giảm|đổi|thay đổi|nhẹ|mạnh))* từ " + NUM + r"\s?%?" + ARROW + NUM)
SPREAD_FIGURE = re.compile(NUM + r"\s?%?(?!\s*(?:lượt|câu|lần)\b)")
# "Tỷ lệ tiêu cực 22,22%", "tỷ lệ tiêu cực ở kho Sau: 22,22%": a level with no verb.
BARE = re.compile(NUM + r"\s?%(?!\s*(?:lượt|câu|điểm))(?!\s?%?" + ARROW + r"\d)")
BARE_GAP = re.compile(r"\s*(?:(?:ở|tại|của|trong) (?:kho )?(?:trước|sau))?\s*:?\s*(?:khoảng )?")
PERCENT = {"share_of_voice", "negative_rate", "negative_answer_rate", "rate"}
# In a remark about one answer, only figures that belong to a whole run are read as claims about the run.
OF_A_RUN = {"share_of_voice", "negative_rate", "negative_answer_rate", *(f"{tone}_answers" for tone in TONES.values())}


WHOLE = re.compile(r"\b(?:trên|trong)(?: tổng)?(?: số)?(?: các)? $")


class Table:
    """The shown figures of each quantity: (before, after, difference), several when an earlier run is told beside this one."""

    def __init__(self, data, earlier=False):
        self.rows = {row["metric"]: [(row["before"], row["after"], row["delta"])] for row in data.get("metrics", [])}
        self.spread = {row["metric"]: (row.get("std_before"), row.get("std_after")) for row in data.get("metrics", [])}
        pairs = {key: tone_pair(data, key) for key in (*TONES.values(), *(f"{key}_answers" for key in TONES.values()), "rated", "unrated", "negative_rate")}
        naming = [[whole(row[phase].split("/")[0]) for row in data.get("groups", []) if _fraction(row.get(phase))] for phase in PHASES]
        pairs["named_answers"] = tuple(plain(sum(counts)) for counts in naming) if all(naming) else None
        for key, pair in pairs.items():
            if pair:
                values = [real(value) for value in pair]
                self.rows[key] = [(*pair, None if None in values else shown(abs(values[1] - values[0])))]
        part, shares = tone_pair(data, "negative_answers"), []
        for key in ("answers", "rated_answers"):
            if part and (total := tone_pair(data, key)) and all(real(count) for count in total):
                shares.append((*(shown(100 * real(few) / real(all_of)) for few, all_of in zip(part, total)), None))
        if "negative_rate" in self.rows:
            self.rows["rate"] = self.rows["negative_rate"]
            self.rows["negative_answer_rate"] = shares or self.rows["negative_rate"]
        if "negative" in self.rows:
            self.rows["negative_any"] = [*self.rows["negative"], *self.rows.get("negative_answers", [])]
        previous = (data.get("previous_run") or {}) if earlier else {}
        for row in previous.get("after_corpus", []):
            self.rows.setdefault(row["metric"], []).append((row["previous"], row["current"], row["delta"]))
        self.groups = {(row["before"], row["after"]) for row in data.get("groups", []) if "before" in row}
        self.groups |= {(row["previous"], row["current"]) for row in previous.get("groups_after", [])}


def _key(match):
    return NAMES[int(match.lastgroup[1:])][0]


def names_at(lower, position):
    """The quantities a figure at this point can belong to, and where their names end: the nearest name before it, or
    the run of names it closes ("lượt nhắc và tỷ trọng"). A name told earlier with a verb of its own never owns it."""
    # "... trong tổng số lượt nhắc đã đánh giá" names the whole a share is taken of, not what the figure is about.
    found = [match for match in NAMED.finditer(lower, 0, position) if not WHOLE.search(lower[:match.start()])]
    if not found:
        return [], 0
    run = [found[-1]]
    for match in reversed(found[:-1]):
        if not JOINED.fullmatch(lower[match.end():run[0].start()]):
            break
        run.insert(0, match)
    # Names with only a comma between are one list when "đều" follows; else the last has a clause of its own
    # ("có thêm lượt nhắc tiêu cực, tỷ lệ tiêu cực giảm từ ...").
    if len(run) > 1 and lower[run[-2].end():run[-1].start()].strip() == "," and not re.match(r"\s*(?:đều|cùng|lần lượt|cũng)\b", lower[run[-1].end():]):
        run = run[-1:]
    # "Số lượt tiêu cực tăng nhưng tỷ lệ giảm": a rate with no name is that of the negative mentions once they were named.
    return [None if _key(match) == "rate" and "tiêu cực" not in lower[:match.start()] else _key(match) for match in run], run[-1].end()


def key_at(lower, position, seen=False, inside=False):
    """The one quantity spoken of at this point: "" when none is named, None for one the run has no figure of.

    seen: an earlier sentence spoke of negative mentions, so a bare "tỷ lệ này" goes on about their share.
    inside: the position is in the name itself."""
    if inside:
        named = next(match for match in NAMED.finditer(lower) if match.start() < position <= match.end())
        key, before = _key(named), lower[:named.start()]
    else:
        keys, _ = names_at(lower, position)
        if not keys:
            return ""
        if keys[-1]:
            return keys[-1]
        named = [match for match in NAMED.finditer(lower, 0, position) if not WHOLE.search(lower[:match.start()])][-1]
        key, before = _key(named), lower[:named.start()]
    # "Không chiếm tỷ trọng lớn hơn" is about negative mentions only where its own sentence names them.
    return key if key != "rate" or seen and not named[0].startswith("chiếm") or "tiêu cực" in before else None


def owners(lower, found, pattern):
    """names_at, with the figures of a list handed out in order: "A và B tăng lần lượt từ ... và từ ..."."""
    keys, end = names_at(lower, found.start())
    if len(keys) < 2:
        return keys
    following = NAMED.search(lower, end)
    figures = [match.start() for match in pattern.finditer(lower, end, following.start() if following else len(lower))]
    return [keys[figures.index(found.start())]] if len(figures) == len(keys) and found.start() in figures else keys


def metric_claims(text, data, earlier=False, single=False):
    """earlier: the note on the previous run, the one place where its figures may be told.
    single: a remark about one answer, whose level is not the level of a store."""
    table, issues = Table(data, earlier), []
    if not data.get("metrics"):
        return []
    facts = Facts(data)
    total = facts.mentions()

    def check(line, lower, found, pattern, right):
        keys = owners(lower, found, pattern)
        known = [key for key in keys if key in table.rows]
        if not known or None in keys or any(right(*row) for key in known for row in table.rows[key]):
            return
        # "Số lượt nhắc tăng từ 18 lên 27" tells the mentions counted, not their average for an answer.
        if total and "brand_mentions" in known and right(*map(plain, total), plain(abs(total[1] - total[0]))):
            return
        before, after, delta = table.rows[known[-1]][0]
        sign = "%" if known[-1] in PERCENT else ""
        issues.append(("figure_mismatch", f"\"{found[0].strip(' (')}\" trong câu \"{clean(line)}\" chưa đúng đại lượng: ở đây kho Trước là {before}{sign}, "
                                          f"kho Sau là {after}{sign}" + (f", chênh lệch {delta}." if delta else ".")))

    for line, lower in lines(text):
        # What a closed bracket names is not what the figure after it is about.
        open_ = re.sub(r"\([^()]*\)", lambda part: " " * len(part[0]), lower)
        spreads = [moved.span() for item in DEVIATION.finditer(lower) if (moved := SPREAD_FROM_TO.match(lower, item.end()))]
        for found in FROM_TO.finditer(lower):
            if any(start <= found.start() < end for start, end in spreads):
                continue  # Two spreads, read by _spreads.
            check(line, lower, found, FROM_TO, lambda before, after, _, told=found: (told[1], told[2]) == (before, after))
        for found in BY.finditer(lower):
            # "Mức tăng 0,5 lượt nhắc và mức giảm 0,67 sắc thái": the name may follow the figure.
            if (after := NAMED.match(lower, found.end() + 1)) and any(row[2] and unsigned(row[2]) == unsigned(found[1]) for row in table.rows.get(_key(after), ())):
                continue
            keys = owners(lower, found, BY)
            if (found[2] or "").strip() in ("%", "phần trăm") and None not in keys:
                # "Giảm 50%" may be against the first figure. Of a count it can be nothing else, and the comparisons read it.
                ratio = 1 + (1 if found[0].startswith("tăng") else -1) * real(unsigned(found[1])) / 100
                off = (.05 if "," in found[1] else .5) / 100
                about = "khoảng" if "khoảng" in found[0] else None
                if not set(keys) & PERCENT or any(holds(*pair[:2], ratio, off, about, pair[2]) for key in keys for pair in pairs_of(key, table, facts, earlier)):
                    continue
            check(line, lower, found, BY, lambda before, after, delta, told=found: delta is None or unsigned(told[1]) == unsigned(delta))
            if set(owners(lower, found, BY)) & PERCENT and (found[2] or "").strip() in ("%", "phần trăm"):
                issues.append(("percent_unit", f"\"{found[0]}\": chênh lệch của hai tỷ lệ phần trăm ghi điểm %, không ghi %. Tăng 30 điểm % khác với tăng 30%."))
        for pattern in (IN_STORE, *(() if single else (IS,))):
            for found in pattern.finditer(lower):
                # The level of a store. A spread is another statistic and has its own check.
                if DEVIATION.search(re.split(r";|\.(?!\d)", lower[:found.start(1)])[-1]):
                    continue
                about = open_ if open_[found.start():found.end()] == lower[found.start():found.end()] and names_at(open_, found.start())[0] else lower
                store, gap = store_of(lower, found.start(1), found.end(1)), lower[names_at(about, found.start())[1]:found.start(1)]
                # "Chênh lệch lượt nhắc là -0,61": the word may come before the name as well as after it.
                clause = re.split(r"[;,.](?!\d)", lower[:found.start(1)])[-1]
                # "Cao hơn kho Trước là 0%": the level of the store just named, or how far apart the two are.
                beside = re.search(r"\b(?:hơn|so với)(?: ở)? kho (trước|sau) $", lower[:found.start()]) if pattern is IS else None
                store = store if not beside else "before" if beside[1] == "trước" else "after"
                changed = beside or store != "before" and (pattern is IN_STORE or re.search(r"chênh|hiệu số|tăng|giảm", gap) or re.search(r"chênh lệch|hiệu số", clause))
                check(line, about, found, pattern, lambda before, after, delta, told=found[1], store=store, changed=changed:
                      told in at((before, after), store) or changed and unsigned(told) == unsigned(delta or ""))
        for found in () if single else BARE.finditer(lower):
            keys, end = names_at(lower, found.start())
            if keys and keys[-1] in PERCENT and BARE_GAP.fullmatch(lower[end:found.start()]):
                store = store_of(lower, found.start(1), found.end(1))
                check(line, lower, found, BARE, lambda before, after, _, told=found[1], store=store: told in at((before, after), store))
        for found in GROUP_FROM_TO.finditer(lower):
            if table.groups and (found[1], found[2]) not in table.groups:
                issues.append(("figure_mismatch", f"\"{found[0]}\" không phải Trước và Sau của nhóm câu hỏi nào."))
        issues += _spreads(lower, table.spread)
    return issues


def _spreads(lower, spread):
    """A standard deviation belongs to one metric and one store."""
    issues = []
    for found in DEVIATION.finditer(lower):
        # "Chưa có độ lệch chuẩn, và chỉ có số sắc thái ở 1/3 lượt lặp": there is none, so no figure after it is one.
        if re.search(r"\b(?:chưa|không) có $", lower[:found.start()]):
            continue
        part = re.split(r"[;)]|\.(?!\d)|\b(?:tăng|giảm|nhưng|trong khi|trung bình|chênh lệch)\b|\bcòn (?!kho\b|ở\b|\d)", lower[found.end():])[0]
        named_before = [key for key in names_at(lower, found.start())[0] if key in spread]
        if moved := SPREAD_FROM_TO.match(lower, found.end()):
            keys = named_before or list(spread)
            if (moved[1], moved[2]) not in [spread[key] for key in keys]:
                issues.append(("count_unit", f"\"{lower[found.start():moved.end()]}\" không phải độ lệch chuẩn của kho Trước và kho Sau."
                                             + (f" Đúng là {spread[keys[0]][0]} và {spread[keys[0]][1]}." if len(keys) == 1 else "")))
            continue
        figures = list(SPREAD_FIGURE.finditer(part))
        for figure in figures:
            if figure.start() > 90 or re.search(r"\b(?:dưới|trên|hơn|quá|tối đa)\s*$", part[:figure.start()]):
                continue
            named = [key for match in NAMED.finditer(part, 0, figure.start()) if (key := _key(match)) in spread]
            keys = named[-1:] or named_before or list(spread)
            store = store_of(lower, found.end() + figure.start(1), found.end() + figure.end(1))
            # "Sắc thái và độ nổi bật có độ lệch chuẩn 0 ở kho Trước" says it of both; a list of figures is told in turn.
            every = len(figures) == 1 and len(named_before) > 1 and not named
            if (all if every else any)(figure[1] in at(spread[key], store) for key in keys):
                continue
            keys = [key for key in keys if figure[1] not in at(spread[key], store)] if every else keys
            right = f"; độ lệch chuẩn của chỉ số này là {spread[keys[0]][0]} ở kho Trước và {spread[keys[0]][1]} ở kho Sau" if len(keys) == 1 else ""
            issues.append(("count_unit", f"\"{lower[found.start():found.end() + figure.end()]}\": {figure[1]} không phải độ lệch chuẩn của chỉ số và kho đang nói{right}."))
    return issues


# --- a difference, a missing figure, the pages of the store ------------------------------------------------------

DIFFERENCE = r"(?:mức )?(?:chênh lệch|thay đổi|hiệu số)(?: của| về)?(?: chỉ số)?(?: số)? "
# "Chênh lệch tỷ trọng là 25% ở kho Trước và 31,56% ở kho Sau" (22/12/2026): two levels told as a difference.
LEVELS_AS_DIFFERENCE = re.compile(rf"\b{DIFFERENCE}(?P<name>[^,.;:()\d]{{3,40}}?) (?:là|:) ?{NUM}\s?%? (?:ở|tại|của|trong) kho (?:trước|sau)\b")
# "Chênh lệch lượt nhắc thương hiệu (+1) nhỏ hơn độ lệch chuẩn kho Sau (0,58)" (22/12/2026): the figure may stand between,
# and "sắc thái gần như không đổi, chênh lệch nằm trong độ dao động" leaves the name to the words before.
SIZE_OF_CHANGE = rf"(?:{DIFFERENCE}|(?:mức )?(?:tăng|giảm|chênh lệch|thay đổi)(?: này| đó)(?: chỉ| vẫn)? |mức (?:tăng|giảm)(?: của| về)? )"
AGAINST_SPREAD = re.compile(rf"\b{SIZE_OF_CHANGE}(?:(?P<name>(?!từ |là )[^,.;:()\d]{{3,40}}?) )??(?:(?:là |khoảng |từ )*\(?{NUM}\s?%?(?: (?:điểm %|điểm))?(?: (?:lên|xuống|còn|đến) {NUM}\s?%?)?\)?,? )?"
                            r"(?P<no>không |chưa )?(?:chỉ )?(?P<way>lớn hơn|cao hơn|vượt(?: quá)?|nhỏ hơn|thấp hơn|dưới|nằm trong) (?:mức )?(?:độ lệch chuẩn|độ dao động)\b")
WITHIN_SPREAD = re.compile(r"(?P<no>\b(?:không|chưa)(?: phải)?(?: là| chỉ)? )?\b(?:tăng|giảm|đổi|biến động|dao động) trong (?:mức |phạm vi |khoảng )?độ dao động\b")
NO_FIGURE = re.compile(r"\b(?:không|chưa)(?: hề)? có (?:dữ liệu|số liệu|số đo|số|giá trị)\b(?! (?:để|về|so|cho|lần|lượt|câu|trang|nào (?:để|về)))")
PAGES = {"other_pages": r"(?:thật|thu thập|thực tế)", "self_written_pages": r"tự soạn"}


def _metric_named(words, spread):
    named = NAMED.fullmatch(words.strip())
    return key if named and (key := _key(named)) in spread else None


def _differences(line, lower, table, before_it=None):
    """A difference is one figure, and it is larger or smaller than the spread as the figures say.

    before_it: the metric the sentence before was about, which "mức giảm này" goes on about."""
    issues = []
    for found in LEVELS_AS_DIFFERENCE.finditer(lower):
        if key := _metric_named(found["name"], table.spread):
            before, after, delta = table.rows[key][0]
            unit = "%" if key in PERCENT else ""
            issues.append(("level_as_difference", f"Câu \"{clean(line)}\" gọi mức của từng kho là chênh lệch. {found['name'].strip().capitalize()} là {before}{unit} ở kho Trước "
                                                  f"và {after}{unit} ở kho Sau; chênh lệch là {delta}{' điểm %' if unit else ''}."))
    compared = set()
    for pattern in (AGAINST_SPREAD, WITHIN_SPREAD):
        for found in pattern.finditer(lower):
            against = pattern is AGAINST_SPREAD
            if against and found["name"]:
                key = _metric_named(found["name"], table.spread)
            else:
                keys, _ = names_at(lower, found.start())
                key = (keys[0] if len(keys) == 1 and keys[0] in table.spread else None) if keys else before_it if against else None
            gap = real(unsigned(table.rows[key][0][2])) if key else None
            if gap is None or key in compared:
                continue
            # A change is read against the wider spread; a store that is named has its own.
            store = store_of(lower, found.start(), found.end()) if against else None
            spreads = [real(value) for value in at(table.spread[key], store if store in PHASES else None)]
            if None in spreads:
                continue
            # "Không đổi trong độ dao động" says the change is inside the spread, just as "đổi trong độ dao động" does.
            denied = found["no"] and not re.match(r"(?:không|chưa) đổi\b", found[0])
            larger = (against and found["way"].startswith(("lớn", "cao", "vượt"))) != bool(denied)
            if gap != max(spreads) and larger != (gap > max(spreads)):
                compared.add(key)
                name = next((match[0] for match in NAMED.finditer(lower) if _key(match) == key), "chỉ số ở câu trước")
                issues.append(("spread_claim", f"Câu \"{clean(line)}\" so sai với độ lệch chuẩn: chênh lệch của {name} là {unsigned(table.rows[key][0][2])}, "
                                               f"độ lệch chuẩn là {table.spread[key][0]} ở kho Trước và {table.spread[key][1]} ở kho Sau."))
    return issues


def _no_figure(line, lower, table):
    """"Độ nổi bật chưa có dữ liệu ở cả hai kho" for a metric that both stores have (22/12/2026)."""
    issues = []
    for found in NO_FIGURE.finditer(lower):
        keys, end = names_at(lower, found.start())
        if BREAK.search(lower[end:found.start()]) or not finding(lower, found.start()):
            continue
        store = store_of(lower, found.start(), found.end())
        for key in keys:
            if key not in table.spread:
                continue
            before, after, _ = table.rows[key][0]
            held = [real(value) is not None for value in at((before, after), store)]
            if any(held) if store in ("both", "each") else all(held):
                unit = "%" if key in PERCENT else ""
                name = next(match[0] for match in NAMED.finditer(lower) if _key(match) == key)
                issues.append(("missing_claim", f"Câu \"{clean(line)}\" nói {name} chưa có dữ liệu, nhưng chỉ số này là {before}{unit} ở kho Trước và {after}{unit} ở kho Sau."))
    return issues


def _pages(line, lower, data):
    """Pages collected and pages the newsroom wrote are two counts ("số trang thật là 1" for a store with none)."""
    scope, issues = data.get("scope") or {}, []
    if ADVICE.search(lower):
        return []
    for key, kind in PAGES.items():
        if (count := _number(scope.get(key))) is None:
            continue
        told_counts = [whole(found[1]) for found in re.finditer(rf"{NUM}\s+trang(?: web)? {kind}\b", lower) if re.fullmatch(INTEGER, found[1])]
        told_counts += [whole(found[1]) for found in re.finditer(rf"\bsố trang(?: web)? {kind} (?:là |chỉ là |bằng |: ?)?{NUM}", lower) if re.fullmatch(INTEGER, found[1])]
        told_counts += [0] * bool(re.search(rf"\bkhông có trang(?: web)?(?: nào)? {kind}\b", lower))
        if any(value != count for value in told_counts):
            issues.append(("page_count", f"Câu \"{clean(line)}\" sai số trang: kho nguồn có {scope.get('other_pages')} trang thu thập (trang thật) và {scope.get('self_written_pages')} trang tự soạn."))
    return issues


def scope_claims(text, data, earlier=False):
    """The note on the earlier run tells figures of two runs, so only its pages are read here."""
    table, issues, last = Table(data), [], None
    for line, lower in lines(text):
        if not earlier and data.get("metrics"):
            issues += [*_differences(line, lower, table, last), *_no_figure(line, lower, table)]
            keys = {_key(name) for name in NAMED.finditer(lower)}
            last = (next(iter(keys)) if len(keys) == 1 and keys <= set(table.spread) else None) if keys else last
        issues += _pages(line, lower, data)
    return issues


# --- the groups of questions -------------------------------------------------------------------------------------

# How a report names each group, told apart by the label code gave it.
GROUP_KINDS = (("rival", r"(?:(?:có|chứa|nhắc) )?(?:tên )?đối thủ(?:,? (?:và )?không có tên thương hiệu)?"), ("brand", r"(?:(?:có|chứa|nhắc) )?(?:tên )?thương hiệu"),
               ("article", r"(?:(?:có|chứa|nhắc) )?tên (?:riêng|sản phẩm)(?: (?:được )?nêu trong bài)?"), ("general", r"chung"))
GROUP_LABELS = {"Có tên thương hiệu": "brand", "Có tên đối thủ, không có tên thương hiệu": "rival", "Có tên riêng nêu trong bài": "article", "Câu hỏi chung": "general"}
GROUP_NAMED = re.compile(r"\b(?:nhóm (?:các )?(?:câu hỏi |câu )?|(?P<asked>\d+) câu (?:hỏi )?(?=(?:có|chứa) tên |chung\b))(?:" + "|".join(f"(?P<{kind}>{words})" for kind, words in GROUP_KINDS) + r")\b")
# Another group told without the word "nhóm" ends what is said of this one.
GROUP_NEXT = re.compile(r"\b(?:nhóm|câu hỏi chung|(?:có |chứa )?tên (?:đối thủ|riêng|sản phẩm))\b|;")
# "Mức tăng dồn vào nhóm câu hỏi chung: từ 10/10 lên 10/10" (real report 22/12/2026).
GAINED = re.compile(r"\bmức tăng\b[^.;:]*\b(?:dồn vào|tập trung (?:ở|vào)|đến từ|nằm ở) (?:các )?$")
NOT_RISEN = re.compile(r"\b(?:không|chưa) (?:hề )?(?:cải thiện|tăng)\b")
NOT_MOVED = re.compile(r"\b(?:giữ nguyên|không (?:thay )?đổi|vẫn (?:là |ở |giữ |giữ ở |ở mức )?(?=\d))")
SHARE_IN = re.compile(r"(?<![\d/.,])(\d+/\d+)(?: câu trả lời)?(?: có)?(?: nhắc(?: tên)? thương hiệu)? ở kho (trước|sau)\b")
NOT_NAMING = re.compile(r"\b(?:trích|dẫn|đọc|tìm thấy|tiêu cực|tích cực|trung tính|(?:không|chưa)(?: có)? nhắc)\b")


def question_counts(data):
    """Every number of questions the run holds: all of them, those of a group, those of a signal, those still silent."""
    held = {data["scope"].get("questions"), *(row.get("questions") for row in data["groups"]), *((data.get("signals") or {}).get("questions") or {}).values()} - {None}
    return held | {str(len(data.get("gaps", []))), data.get("gaps_left", "0")} if held else set()


# "Nhóm câu hỏi chung tăng từ 18/18 lên 18/18" (real report 22/12/2026): both shares are right, the word between them is not.
SHARE_MOVE = re.compile(r"(?<!không )(?<!chưa )\b(?P<way>tăng|giảm)(?: \w+){0,3}? từ (?P<first>\d+/\d+)(?: \w+){0,8}? (?:lên|xuống|thành|còn|đến|tới) (?P<last>\d+/\d+)(?![\d/])")


def group_claims(parts, data):
    """What is said of a group of questions: that the run has it, its two shares, and whether they moved.

    Real reports 22/12/2026: "nhóm câu hỏi có tên thương hiệu hoặc sản phẩm" or "3 câu có tên thương hiệu" for a run with
    only general questions, whose own group "không cải thiện, vẫn là 9/18" when it went from 9/18 to 15/18."""
    known = {GROUP_LABELS[row["group"]]: row for row in data.get("groups", []) if row.get("group") in GROUP_LABELS}
    shares = {kind: (row["before"], row["after"]) for kind, row in known.items()}
    if not shares or len(shares) != len(data["groups"]):
        return []
    held, issues = ", ".join(f"\"{row['group']}\"" for row in data["groups"]), []
    for line, lower in (pair for part in parts for pair in lines(part)):
        if ADVICE.search(lower):
            continue
        for found in GROUP_NAMED.finditer(lower):
            kind = found.lastgroup
            if re.search(r"\b(?:không|chưa)\b[^,;]{0,40}$", lower[:found.start()]):
                continue
            if kind not in shares:
                issues.append(("group_claim", f"Câu \"{clean(line)}\" nói về một nhóm câu hỏi không có trong lần đo. Lần đo này chỉ có nhóm: {held}."))
                continue
            stop = GROUP_NEXT.search(lower, found.end())
            said, (before, after) = lower[found.end():stop.start() if stop else len(lower)], shares[kind]
            if NOT_NAMING.search(said):
                continue
            start, end = (_fraction(share) for share in (before, after))
            moved = end[0] * start[1] - start[0] * end[1] if start and end else 0
            still = next((item for pattern, wrong in ((NOT_RISEN, moved > 0), (NOT_MOVED, moved != 0)) if wrong and (item := pattern.search(said))), None)
            other = {key for item in NAMED.finditer(said, 0, still.start()) if (key := _key(item)) != "named_answers"} if still else ()
            told = [share for share in re.findall(r"(?<![\d/.,])\d+/\d+(?![\d/])", said) if share not in (before, after)]
            told += [share for share, store in SHARE_IN.findall(said) if share != (before if store == "trước" else after)]
            size = known[kind].get("questions")
            # A number no group has is refused on its own (question_count).
            taken = size and found["asked"] and found["asked"] != size and found["asked"] in question_counts(data)
            gained = start and end and moved <= 0 and GAINED.search(lower[:found.start()])
            turned = start and end and any((item["first"], item["last"]) == (before, after) and (moved <= 0 if item["way"] == "tăng" else moved >= 0)
                                           for item in SHARE_MOVE.finditer(said))
            if told or still and not other or taken or gained or turned:
                issues.append(("group_claim", f"Câu \"{clean(line)}\" nói sai về nhóm câu hỏi: nhóm \"{known[kind]['group']}\"" + (f" gồm {size} câu hỏi," if size else "")
                               + f" có {before} câu trả lời nhắc thương hiệu ở kho Trước và {after} ở kho Sau."
                               + (" Nhóm này không tăng nên bỏ ý mức tăng nằm ở đây." if gained else "")
                               + (f" Viết là {'giữ nguyên' if not moved else 'tăng' if moved > 0 else 'giảm'}." if turned else "")))
    return list(dict.fromkeys(issues))


# --- which way a figure moved -----------------------------------------------------------------------------------

ADVERSATIVE = r"nhưng|tuy nhiên|tuy|dù|dẫu|song|trong khi|còn|bù lại"
# A comma or dot inside a figure ("0,01") does not end the clause.
BREAK = re.compile(rf"(?<!\d)[,.]|[,.](?!\d)|[;:!?()]|\b(?:{ADVERSATIVE})\b")
WAY = re.compile(r"\b(?:(?P<same>không (?:thay )?đổi|giữ nguyên|đi ngang|như cũ)|(?P<no>(?:không|chưa)(?: hề)? )?(?:(?P<up>tăng|cao hơn|nhiều hơn|lớn hơn|(?:đi|nhích|vọt|leo|nhảy) lên|nhiều lên)|(?P<down>giảm|thấp hơn|ít hơn|nhỏ hơn|(?:đi|hạ|tụt|rơi|lùi) xuống|ít đi)))\b")
# "Kho Trước có nhiều lượt nhắc tiêu cực hơn kho Sau".
MORE_OF = re.compile(r"(?<!không )(?<!chưa )\b(?P<way>nhiều|ít) (?P<name>(?:lượt|câu trả lời|phản hồi|nhận xét|trích dẫn)[^,.;:]{0,40}?) hơn\b")
PLACED = re.compile(r",? ?(?:so với )?(?:ở |tại |của )?kho (?:trước|sau),?")
# An aim, a condition or one group of questions says nothing about how the run as a whole moved.
NOT_A_FINDING = re.compile(r"\b(?:để|nhằm|cần|muốn|nếu|giúp|mục tiêu|hãy|theo dõi|nhóm|lượt \d|câu hỏi (?:này|đó|chung|về|có|nhắc|thương hiệu)|q\d+)\b"
                           # "có thêm bài nên tỷ lệ ..." draws a conclusion, "nên giữ ..." advises.
                           r"|\bnên\b(?! (?:số |các )?(?:t[ỷỉ] |lượt|sắc thái|trích|độ nổi|kho|thương hiệu|câu trả lời))|(?<!trước )(?<!sau )(?<!trong )\bkhi\b(?! (?:có|thêm|đưa|bổ sung|đăng|viết))")
PREAMBLE = re.compile(r"\b(?:cần|nên|phải|đáng|để)(?: được)? (?:chú ý|lưu ý|nhớ|nói rõ|nói thêm|biết|nhấn mạnh|nhắc|quan tâm|ý)\b")
CONDITION = re.compile(r"^\s*(?:nếu|giả sử|để|nhằm|muốn|mục tiêu)\b")


def finding(lower, start, end=None):
    """Whether the words at start state a result, not an aim, advice, a condition or a doubt about that very statement.

    A doubt joined by "và" is about its own half ("không có bằng chứng về giá và tỷ lệ ... gấp đôi"), unless it is one
    over statements ("chưa thể kết luận A và B")."""
    breaks = list(BREAK.finditer(lower, 0, start))
    clause = lower[breaks[-1].end() if breaks else 0:start]
    lead = lower[breaks[-2].end() if len(breaks) > 1 else 0:breaks[-1].start()] if breaks and breaks[-1][0] == "," else ""
    if CONDITION.search(lead) or NOT_A_FINDING.search(PREAMBLE.sub(" ", clause)):
        return False
    *others, own = re.split(r"\bvà\b", clause)
    if doubted(own) or any(STATING.search(CERTAIN.sub(" ", half)) for half in others):
        return False
    return end is None or not BEHIND.search(BREAK.split(lower[end:], maxsplit=1)[0])


# --- two stores compared ----------------------------------------------------------------------------------------

def _span(value, exact):
    """The figure a shown one may stand for: counts are exact, the rest are rounded to two decimals."""
    return (value, value) if exact else (max(value - .005, 0), value + .005)


def holds(before, after, ratio, off, about=None, exact=False):
    """Whether after/before is the ratio stated. Rounding is allowed for as far as the shown figures round."""
    if before == 0 or None in (before, after):
        return False
    (low, high), (least, most) = _span(after, exact), _span(before, exact)
    low, high = low / most, high / least if least else float("inf")
    if about in ("gần",):
        return high >= ratio * .85 and low < ratio
    if about in ("hơn", "quá"):
        return high > ratio and low <= ratio * 1.25
    wide = off + (.05 * ratio if about else 0)
    return low - wide - 1e-9 <= ratio <= high + wide + 1e-9


def pairs_of(key, table, facts, earlier):
    """[(before, after, exact)] of the quantity; the share of negative mentions is taken from its two counts."""
    rows = [(real(row[0]), real(row[1]), key not in table.spread and key not in PERCENT) for row in table.rows.get(key, [])]
    if key in ("negative_rate", "rate") and (few := facts.pair("negative")) and (rated := facts.pair("rated")):
        return [tuple(100 * part / whole if whole else None for part, whole in zip(few, rated)) + (True,)]
    if key == "brand_mentions" and not earlier and (total := facts.mentions()):
        rows.append((*map(float, total), True))
    return rows


def sides(lower, start, end, change, earlier=False):
    """(store spoken of, store it is compared with) for the comparison at start:end, After against Before when not said."""
    def side(found):
        word = found["one"] or found["short"] or found["when"] or ("trước" if found["first"] else None)
        return word and ("before" if word == "trước" else "after")
    if earlier and (runs := list(re.finditer(r"\blần (?:đo )?(trước|này)\b", lower))):
        left = [item for item in runs if item.end() <= start and not lower[:item.start()].endswith("so với ")]
        if left:
            return ("before", "after") if left[-1][1] == "trước" else ("after", "before")
        return "after", "before"
    other = {"before": "after", "after": "before"}
    against = [side(item) for item in re.finditer(r"so với (?:ở )?" + STORE_AFTER.pattern, lower[:start])]
    if against and against[-1]:
        return other[against[-1]], against[-1]
    left = [side(item) for item in STORE_LEFT.finditer(lower, 0, start)]
    rest = BREAK.split(lower[end:end + 70])[0]
    right = STORE_AFTER.search(rest)
    base = side(right) if right else None
    spoken = left[-1] if left else None
    # "gấp đôi ở kho Sau" with no store named before it speaks of that store.
    if not spoken and base and not change and re.search(r"^\s*(?:ở|tại) $", rest[:right.start()]):
        return base, other[base]
    # "18/18 ở kho Trước, giảm xuống 16/18 ở kho Sau": the store after the figure is where the change arrives.
    if change and base and re.match(r"\s*(?:xuống|lên|còn|thành|đến|tới)\b(?:[^,;]|,(?=\d))*$", rest[:right.start()]):
        return base, other[base]
    if change and not (spoken and base and spoken != base):
        return "after", "before"  # "kho Trước tăng" has no meaning of its own.
    if spoken:
        return spoken, other[spoken]
    return (other[base], base) if base else ("after", "before")


def way_of(lower, found):
    """up, down or same from Before to After. "Kho Trước cao hơn kho Sau" is a fall."""
    if found["same"]:
        return "same"
    change = bool(re.search("tăng|giảm| lên$| xuống$", found[0]))
    spoken, _ = sides(lower, found.start(), found.end(), change)
    return ("up" if found["up"] else "down") if spoken == "after" else ("down" if found["up"] else "up")


SIZED = re.compile(" " + NUM + r"(?:\s?%| điểm %| điểm phần trăm)? ")


def direction_claims(parts, data, flat=(), earlier=False, single=False, aims=False):
    """"Tỷ lệ tiêu cực cũng tăng" when the share fell. flat: metrics whose change lies inside the spread, which may be
    told as unchanged. single: remarks about one answer. aims: advice, read only where it names a store or says "đã"."""
    table, issues = Table(data, earlier), []
    for line, lower, seen in told(parts):
        if aims and not (ASSERTED.search(lower) or STORE_AFTER.search(lower)) or single and ONE_CASE.search(lower):
            continue
        for found in MORE_OF.finditer(lower):
            named = NAMED.fullmatch(found["name"])
            key = named and _key(named)
            spoken, _ = sides(lower, found.start(), found.end(), False)
            up = (found["way"] == "nhiều") == (spoken == "after")
            pairs = pairs_of(key, table, Facts(data), earlier) if key in table.rows and not (single and key not in OF_A_RUN) else []
            if pairs and finding(lower, found.start(), found.end()) and not any(None in pair or _moved(*pair[:2], "up" if up else "down", False) for pair in pairs):
                before, after, *_ = table.rows[key][0]
                issues.append(("direction_claim", f"Câu \"{clean(line)}\" nói sai chiều: {found['name']} là {before} ở kho Trước và {after} ở kho Sau."))
        for found in WAY.finditer(lower):
            keys, end = names_at(lower, found.start())
            # "Mức tăng 0,5 lượt nhắc và mức giảm 0,67 sắc thái": the name follows the figure.
            sized = SIZED.match(lower, found.end()) if lower[:found.start()].endswith("mức ") else None
            if after := sized and NAMED.match(lower, sized.end()):
                keys, end = [_key(after)], found.start()
            keys = [key or key_at(lower, found.start(), seen) for key in keys]
            # The stores compared may stand between the name and the verb, with commas of their own.
            gap = PLACED.sub(" ", lower[end:found.start()])
            # "Sắc thái giảm từ 1 xuống 0,33 và thương hiệu được nhắc nhiều hơn", "câu trả lời nhắc thương hiệu nhiều hơn":
            # the brand is what is named more often, not the tone and not the answers. told_more_often reads both.
            often = found[0] in ("nhiều hơn", "ít hơn")
            if often and (re.search(r"\bthương hiệu(?: \w+)? được nhắc(?: đến| tới| tên)? $", gap)
                          or keys == ["named_answers"] and not gap.strip() and not re.search(r"\bsố (?:lượng )?(?:câu trả lời|phản hồi)[^,;]*$", lower[:end])):
                continue
            if not keys or None in keys or BREAK.search(gap) or re.search(r"\b(?:khiến|làm|so với|kéo|vì|do)\b", gap) or not finding(lower, found.start(), found.end()):
                continue
            # "Chênh lệch tỷ trọng lớn hơn độ lệch chuẩn" sizes a difference; _differences reads it.
            if re.match(r" (?:mức )?(?:độ lệch chuẩn|độ dao động)", lower[found.end():]):
                continue
            way = way_of(lower, found) if not earlier else next(name for name in ("same", "up", "down") if found[name])
            softened = re.match(r" (?:đáng kể|rõ|nhiều)", lower[found.end():]) or "gần như" in gap
            for key in keys:
                if single and key not in OF_A_RUN:
                    continue
                rows = [(real(row[0]), real(row[1])) for row in table.rows.get(key, [])]
                # A metric one store lacks is read from the moves of the signals.
                if not rows or key in table.spread and any(None in row for row in rows) or (way == "same" or found["no"]) and (key in flat or softened) or any(_moved(*row, way, bool(found["no"])) for row in rows if None not in row):
                    continue
                before, after, *_ = table.rows[key][0]
                unit = "%" if key in PERCENT else ""
                issues.append(("direction_claim", f"Câu \"{clean(line)}\" nói sai chiều: {lower[:end].rsplit(',')[-1].strip()[-60:]} là {before}{unit} ở kho Trước và {after}{unit} ở kho Sau."))
    return list(dict.fromkeys(issues))


def _moved(before, after, way, denied):
    if way == "same":
        return before == after
    return (after > before if way == "up" else after < before) != denied


def figure_claims(parts, data, earlier=False, single=False):
    """Every check above on each part of the prose, kept apart so one part never lends its words to the next."""
    return [issue for part in parts for issue in (*answer_units(part, data), *metric_claims(part, data, earlier, single), *(() if single else scope_claims(part, data, earlier)))]


# --- causes and verdicts ----------------------------------------------------------------------------------------

# A cause stated as fact about the article or the change: "nhờ bài viết", "bài viết khiến", "không phải do bài viết kém".
# The data only shows figures moving together. Reasons read off the figures ("vì đối thủ được nhắc ít hơn") are not caught.
SUBJECT = r"(?:bài(?: viết)?|nội dung|thay đổi|chiến dịch|việc (?:chỉnh )?sửa(?: bài)?|việc (?:đăng|thêm|bổ sung) (?:bài|nội dung)|bản sửa)"
EFFECT = (r"(?:gây ra|khiến|dẫn đến|làm (?:cho|tăng|giảm|thay đổi|xấu|tốt)|giúp|là nguyên nhân|kéo theo|thúc đẩy|mang lại|tạo ra"
          r"|(?<!cần )(?<!nên )(?<!phải )(?<!để )(?<!chưa )(?:cải thiện|nâng))")
CAUSAL = re.compile(rf"\b(?:nhờ|do|bởi|(?<!thay )vì)\s+(?:(?:có|việc|chính|sự|những|các|chất lượng|cách viết|lỗi|từ)\s+)*{SUBJECT}\b"
                    rf"|\b{SUBJECT}\b[^,.;:]{{0,40}}\b{EFFECT}\b|\b(?<!nhận xét )không liên quan (?:gì )?(?:đến|tới)\s+(?:\w+\s+){{0,2}}?{SUBJECT}\b"
                    # "AI dùng thông tin từ bài để trả lời, dẫn đến lượt nhắc tăng" (22/12/2026): the effect after a comma.
                    rf"|\b{SUBJECT}\b[^.;:]{{0,60}}, (?:dẫn đến|khiến|làm cho|kéo theo)\b[^.;:]{{0,60}}\b(?:tăng|giảm|nhiều hơn|ít hơn)\b"
                    # A citation may come from the article; a change that does is a cause.
                    rf"|\b(?<!trích )(?<!trích dẫn )(?:tăng|giảm|cải thiện|thay đổi|khác biệt|chênh lệch|kết quả)\b(?:(?!\btrích)[^,.;:]){{0,40}}\bđến từ\s+(?:\w+\s+){{0,2}}?{SUBJECT}\b"
                    rf"|\b(?:xuất phát từ|bắt nguồn từ|là (?:kết quả|hệ quả|công|tác dụng) của)\s+(?:\w+\s+){{0,2}}?{SUBJECT}\b")
REPUTATION = r"(?:danh tiếng|uy tín|hình ảnh thương hiệu)"
# Success, satisfaction and reputation are not among the five figures. What an article says about them is not a verdict.
VERDICT = re.compile(rf"\b{SUBJECT}\b(?:(?!\b(?:nêu|viết về|ghi|nói|mô tả|trình bày|giải thích|đề cập)\b)[^,.;:]){{0,40}}\b(?:thành công|hiệu quả)\b"
                     r"|\b(?:khách hàng|người mua|người dùng)\b[^,.;:]{0,30}\b(?:hài lòng|tin tưởng|yêu thích|ưa chuộng|tin dùng)\b"
                     r"|\bthương hiệu\b[^,.;:]{0,25}\bđược (?:\w+ )?(?:yêu thích|yêu mến|tin tưởng|ưa chuộng|tin dùng)\b"
                     rf"|\b{REPUTATION}\b[^,.;:]{{0,40}}\b(?:tốt hơn|tốt lên|tăng|giảm|cải thiện|xấu đi|xấu hơn|đi xuống|đi lên)\b"
                     rf"|\b(?:cải thiện|nâng|làm xấu)\b[^,.;:]{{0,20}}\b{REPUTATION}\b")
# Words that sound like a doubt and state a certainty.
CERTAIN = re.compile(r"\b(?:không|chẳng|khó) (?:thể |có thể )?(?:phủ nhận|chối cãi|nghi ngờ)\b|\bkhông (?:có gì |còn gì |hề )?(?:phải |đáng )?nghi ngờ\b"
                     r"|\bkhông (?:có|còn) (?:khả năng|lý do|nguyên nhân|cách)(?: nào)? khác\b|\bkhông chỉ\b"
                     r"|(?<!không )(?<!chưa )\bcó thể (?:khẳng định|nói|kết luận|thấy|tin|chắc chắn)\b")
# A doubt that takes a whole statement as its object: "chưa đủ dữ liệu để kết luận ...", "không có bằng chứng cho thấy ...".
OVER = re.compile(r"\b(?:chưa|không|khó)(?: \w+){0,6}? (?:kết luận|khẳng định|xác định|nói|chứng minh|cho thấy|chứng tỏ|suy ra|đánh giá|quy)\b"
                  r"|\b(?:không|chưa) (?:có )?(?:đủ )?(?:bằng chứng|cơ sở|căn cứ)\b|\b(?:không|chưa) (?:có nghĩa|đồng nghĩa|đo|phản ánh|phải là)\b"
                  r"|\bdễ (?:bị )?hiểu (?:sai|nhầm|lầm)\b|\bgiả thuyết\b|\b(?:cần|phải) (?:kiểm tra|đo|xác minh)\b|(?<!dữ )\bliệu\b|\bcó phải\b")
# A doubt inside the statement itself: "bài viết có thể ...".
WITHIN = re.compile(r"\b(?:có thể|có lẽ|dường như|có khả năng|(?<!không )liên quan|cùng xuất hiện|chưa (?:chắc|rõ|chứng minh|đủ)|không chắc)\b")
# "... là điều chưa thể kết luận", right after the statement.
BEHIND = re.compile(r"^[^,;.:]{0,30}?\b(?:(?:chưa|không) (?:thể|đủ|chắc|rõ|được (?:chứng minh|xác định|kiểm chứng))|là (?:một )?giả thuyết|hay không)\b")
# A doubt over statements, so over each one that "và" joins.
STATING = re.compile(r"\b(?:chưa|không|khó)(?: \w+){0,6}? (?:kết luận|khẳng định|xác định|chứng minh|cho thấy|chứng tỏ|suy ra)\b")
ASSERTED = re.compile(r"\b(?:đã|chắc chắn|rõ ràng|thực sự|chính|hiển nhiên)\b")


def doubted(clause):
    clause = CERTAIN.sub(" ", clause)
    return bool(WITHIN.search(clause) or OVER.search(clause))


def _hedged(lower, found):
    """The statement at found is inside a doubt. A doubt in another clause is about something else.

    "Chưa đủ dữ liệu để kết luận chiến dịch thành công" holds one; "Chiến dịch đã thành công, dù chưa đủ dữ liệu",
    "Chưa đủ dữ liệu về đối thủ nhưng bài viết đã ..." and "Không có gì phải nghi ngờ, ..." do not."""
    start, sentence, claim = 0, 0, lower[:found.end()]
    for match in BREAK.finditer(lower, 0, found.start()):
        # A list under the same doubt goes on: "chưa thể kết luận bài viết tốt hơn, khách hàng hài lòng hơn hay ...".
        if match[0] != "," or ASSERTED.search(claim[match.end():]) or not OVER.search(CERTAIN.sub(" ", claim[start:match.start()])):
            start = match.end()
        if match[0] != ",":
            sentence = match.end()
    # "có thể do cách tìm nguồn đã đổi, không chỉ do bài viết": the same guess, with the article as one more part of it.
    carried = re.match(r"\s*(?:không chỉ|hoặc|hay|cũng|và)\b", claim[start:]) and not ASSERTED.search(claim[start:]) and WITHIN.search(CERTAIN.sub(" ", claim[sentence:start]))
    before, statement, after = CERTAIN.sub(" ", lower[start:found.start()]), CERTAIN.sub(" ", found[0]), lower[found.end():]
    # A light doubt reaches only its own half of "... và ...".
    return bool(carried or OVER.search(before) or WITHIN.search(re.split(r"\bvà\b", before)[-1]) or doubted(statement)
                or BEHIND.search(BREAK.split(after, maxsplit=1)[0]))


def causal_claims(parts, aims=False):
    """Sentences that give the article or the change as a cause, or declare a success, without saying it is unproven.

    aims: actions and next steps, which may say what a change is for; only what they state as done is read."""
    issues = []

    def stated(line, lower, pattern):
        """The words that state it, quoted apart from the sentence: a long sentence came back three times unchanged because
        its quote was cut before them (real report 22/12/2026)."""
        found = next((found for found in pattern.finditer(lower) if not _hedged(lower, found) and (not aims or ASSERTED.search(found[0]))), None)
        if not found:
            return None
        # "không phải do bài viết" is a statement about the cause too, and it is dropped whole.
        denied = re.search(r"\b(?:không|chẳng|chưa) (?:phải|hẳn)(?: là)? $", lower[:found.start()])
        return (line if len(line) == len(lower) else lower)[denied.start() if denied else found.start():found.end()].strip(" ,.;:")
    for line, lower in (pair for part in parts for pair in lines(part)):
        if words := stated(line, lower, CAUSAL):
            issues.append(f"Cụm \"{words}\" trong câu \"{line.strip()}\" khẳng định hoặc phủ nhận nguyên nhân, nhưng dữ liệu đo chỉ cho thấy các chỉ số cùng thay đổi. "
                          "Bỏ cụm đó, viết là có liên quan hoặc chưa xác định, và dẫn câu trả lời làm bằng chứng.")
        elif words := stated(line, lower, VERDICT):
            issues.append(f"Cụm \"{words}\" trong câu \"{line.strip()}\" kết luận điều phép đo không đo: thành công, hiệu quả, sự hài lòng hay danh tiếng. "
                          "Bỏ cụm đó, chỉ nói chỉ số nào tăng hoặc giảm trong phép đo mô phỏng này.")
    return issues


# "Không có thêm lượt nhắc tiêu cực" names the negative mentions only to deny them.
DENIED_NEGATIVE = re.compile(r"\b(?:không|chưa)\s+(?:(?:hề|còn|có|thấy|xuất hiện|phát sinh|ghi nhận|thêm)\s+)+(?:\w+\s+){0,4}?tiêu cực")
MORE_OFTEN = re.compile(r"\bnhắc(?: đến| tới| tên)?(?: thương hiệu)? nhiều hơn\b")


def told_more_often(text):
    """The clause that says the brand is named more often; one about rivals, or a denial, is not it."""
    for clause in BREAK.split(text):
        found = MORE_OFTEN.search(clause)
        if found and not re.search(r"đối thủ|\b(?:không|chưa|số câu trả lời)\b", clause[:found.end()]):
            return clause.strip()
    return None
