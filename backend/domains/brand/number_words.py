"""Vietnamese counts written in words, read as figures only where a sentence counts something of the run.

"Kho Trước có ba câu trả lời tiêu cực" is a claim like "có 3 câu trả lời tiêu cực"; "một số câu trả lời", "ba bước",
"trong năm nay" and "hai câu trả lời này" are not. A number is read only next to the unit it counts."""
import re

DIGITS = {"không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "nhăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9}
_DIGIT = "(?:" + "|".join(DIGITS) + ")"
_TENS = rf"(?:mười(?: {_DIGIT})?|{_DIGIT} mươi(?: {_DIGIT})?)"
_UNDER_1000 = rf"(?:{_DIGIT} trăm(?: (?:{_TENS}|(?:lẻ|linh) {_DIGIT}))?|{_TENS}|{_DIGIT})"
WORD = rf"(?:{_UNDER_1000} (?:nghìn|ngàn)(?: {_UNDER_1000})?|{_UNDER_1000})"
_PART = rf"(?:{WORD}|\d+)"
TONE = r"(?:tích cực|trung tính|tiêu cực)"
LABEL = rf"(?: (?:của )?thương hiệu)?(?: có| mang)?(?: lượt nhắc| nhận xét| giọng| sắc thái)* {TONE}"
# What the run counts. A count of answers says what they were counted for, or which store they are in as a whole.
MEASURED = (rf"(?:câu trả lời|phản hồi|lượt trả lời|lượt(?: nhắc)?|lần nhắc|câu){LABEL}|lượt(?: nhắc)?(?: thương hiệu)? (?:đã |được |chưa )+đánh giá"
            r"|(?:câu trả lời|phản hồi|lượt trả lời)(?: có)? (?:nhắc|trích|dẫn|đọc|truy hồi)|lượt (?:có |được )?nhắc(?: đến| tới| tên)?(?: thương hiệu)?(?! (?:của )?đối thủ)"
            r"|lượt trích|tác vụ|(?:lần|lượt|lời) gọi (?:model|mô hình|api)|lượt (?:đo|lặp|chạy)|lần (?:đo|lặp|chạy)|phần trăm|điểm(?: phần trăm| %)|%")
_POINTED = r"(?:cả|các|những|trong số|thứ|lượt|lần|nhóm|câu|kho|bước|mục|từ ngữ)"  # "cả hai câu", "lượt hai": which ones, not how many.
_THESE = r"(?! [^.,;]{0,25}\b(?:này|đó|kia|trên đây|nêu trên|dưới đây|được dẫn|được trích dẫn|đã dẫn|làm bằng chứng|làm ví dụ)\b)"
COUNT = re.compile(rf"(?<![\w/])(?P<value>{WORD})(?P<of> (?:trên|trong)(?: tổng)?(?: số)? {_PART})? (?P<unit>(?:{MEASURED})(?![\w])){_THESE}")
# "từ hai lên ba", "là ba", "ba trên chín": a figure told after the name of what it counts.
CHANGE = re.compile(rf"\btừ (?P<old>{_PART})(?P<to> (?:lên|xuống|thành|đến|còn|sang) )(?P<new>{_PART})\b(?! (?:bước|ngày|tuần|tháng|kho))")
LEVEL = re.compile(rf"\b(?P<verb>là|đạt|bằng|còn|ở mức|lên đến|lên tới) (?P<value>{WORD})(?=$|[.,;)]| (?:ở|tại|trong) kho| và | so với| nhưng| còn)")
ASKED = re.compile(rf"\b(?P<verb>gồm|với|trên|đủ|tổng cộng|có) (?P<value>{WORD}) (?=câu hỏi\b(?! (?:này|đó|kia|trên|dưới|sau)\b))")
BY = re.compile(rf"\b(?P<verb>tăng|giảm|thêm|bớt|nhiều hơn|ít hơn)(?P<about>(?: thêm| đi| khoảng| đúng)*) (?P<value>{WORD}) (?=(?:lượt|câu trả lời|phản hồi)\b(?! (?:này|đó)\b))")
REPEATED = re.compile(rf"\b(?P<verb>hỏi|chạy|lặp|lặp lại|đo|trả lời)(?P<about>(?: lại| đúng| đủ)?) (?P<value>{WORD}) (?=lần\b)")
TIMES = re.compile(rf"\b(?P<verb>gấp|tăng|giảm|hơn|kém)(?P<about>(?: khoảng| gần| hơn| đúng| tới| đến)?) (?P<value>{WORD}) lần\b")
_LONE = {"một", "không"}


def value_of(words):
    """The number, or None for words that do not make one ("mười ba hai")."""
    if words.isdigit():
        return int(words)
    total, current, parts = 0, 0, words.split()
    for part in parts:
        if part in DIGITS:
            current += DIGITS[part]
        elif part == "mười":
            current += 10
        elif part == "mươi":
            current = current // 10 * 10 + current % 10 * 10
        elif part == "trăm":
            current *= 100
        elif part in ("nghìn", "ngàn"):
            total, current = total + current * 1000, 0
    return total + current


def shown(words):
    return f"{value_of(words):,}".replace(",", ".")


def spelled(text):
    """(text with those counts in digits, [(as written, as figures)]). Case is kept elsewhere; the caller compares in lower case."""
    changed = []

    def put(match, pieces):
        written = match[0]
        figures = re.sub("|".join(re.escape(piece) for piece in sorted(set(pieces), key=len, reverse=True)), lambda m: shown(m[0].lower()), written, count=len(pieces))
        if figures != written:
            changed.append((written, figures))
        return figures

    def count(match):
        words, before, text_ = match["value"].lower(), match.string[:match.start()].lower(), match["unit"].lower()
        # "Cứ chín lượt nhắc thì có một lượt tiêu cực" gives a rate, not two counts.
        if re.search(rf"\b{_POINTED} $|\bcứ\b", before):
            return match[0]
        # "một câu trả lời tiêu cực" is as often "an answer" as "one answer"; "không lượt nào" is read elsewhere.
        if words in _LONE and not (words == "một" and re.search(r"\b(?:có|chỉ|đúng|ghi nhận|là|thêm|tăng|giảm|còn)(?: đúng| chỉ| thêm)? $", before)
                                   and re.search(TONE + "|đánh giá|%|phần trăm|điểm", text_)):
            return match[0]
        whole = re.search(rf"{_PART}$", match["of"].lower())[0] if match["of"] else None
        if whole and not whole.isdigit():
            written, left = match[0], match["of"][:-len(whole)]
            figures = f"{shown(words)}{left}{shown(whole)} {match['unit']}"
            changed.append((written, figures))
            return figures
        return put(match, [match["value"]])

    def change(match):
        if match["old"].isdigit() and match["new"].isdigit():
            return match[0]
        figures = f"{match[0][:3]}{shown(match['old'].lower())}{match['to']}{shown(match['new'].lower())}"
        changed.append((match[0], figures))
        return figures

    def single(match):
        if match["value"].lower() == "một" and match["verb"].lower() != "gấp":
            return match[0]
        return put(match, [match["value"]])
    for pattern, replace in ((COUNT, count), (CHANGE, change), (TIMES, single), (BY, single), (REPEATED, single), (ASKED, single), (LEVEL, single)):
        text = re.compile(pattern.pattern, re.IGNORECASE).sub(replace, text)
    return text, changed
