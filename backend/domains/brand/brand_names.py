"""UC01: which declared names (the brand, its competitors) a question holds.

Reviews on 18 and 20/12/2026 each found questions that named the brand and were not counted, so a set
over the 10% budget passed. The check now works in three steps instead of one pattern for each wording:

1. Every declared name is looked for, whatever its case, accents or hyphens.
2. Names that overlap are settled by length: "Hiên Trà Xanh" is the rival, never "Hiên Trà" plus a word.
3. A form with capitals is the name. A lowercase form can be an everyday phrase ("mái hiên trà đá",
   "vệ sinh bánh xe đạp"), so it counts only where a name stands: after a word for a business or its page,
   as the seller of a purchase, as the subject of something only a business does, or next to another
   declared name.

How much the words after the name matter depends on the words before it. After "thương hiệu", "cửa hàng" or
"website của" the name is settled, so anything may follow ("xuất xứ từ đâu", "khai trương khi nào") except a word
that makes it a kind of thing ("bánh xe đạp", "thương hiệu bánh xe nào"). Review 21/12/2026: a list of allowed
words was applied there too, and "Thương hiệu mộc trà xuất xứ từ đâu?" was not counted. With weaker words before
it the name must be followed by a word that shows it has ended.

Limits: "cửa hàng bánh xe ở đâu?" can mean the shop Bánh Xe or a shop selling wheels. It is counted, since a
missed mention breaks the budget while a wrong one only costs a rewording. A name the profile itself uses
as a product word ("nút gốm") needs capitals, except after "thương hiệu", "hãng" or "công ty". A lowercase name
with no such word at all ("mộc trà ra đời năm nào?") reads like the thing and is not counted.
"""
import re
import unicodedata
from typing import NamedTuple


def spaced(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', value)).strip()


def plain(text):
    return ' '.join(unicodedata.normalize('NFC', text).casefold().split())


def folded(text):
    """Without accents or case: "Hiên" and "hien" compare equal, as do "Đồi" and "doi"."""
    text = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ''.join(c for c in text if not unicodedata.category(c).startswith('M'))


def same_word(written, name_word):
    """Same word, or the name's word typed without any accent ("Hien" for "Hiên"). Other accents make
    another word in Vietnamese ("Hiền" is not "Hiên"), so they never match."""
    written = unicodedata.normalize('NFC', written)
    return (written.casefold() == unicodedata.normalize('NFC', name_word).casefold()
            or written.casefold() == folded(written) and folded(written) == folded(name_word))


def proper_name(term):
    """A name the user wrote with capitals ("Bánh Xe"). Its lowercase form can be an everyday
    phrase ("vệ sinh bánh xe"): run 12/12/2026 blocks-r1a and r2a, the service brand Bánh Xe
    failed planning_brand_budget on plain aspects about wheels. A name without capitals is matched ignoring case."""
    return bool(term) and term != term.lower()


def short_names(name, others=()):
    """Trailing words of a capitalised name of three or more words ("Lam Chiều" for "Gốm Lam
    Chiều"). Run 18/12/2026 on the web: 25 of 30 questions said "chén Lam Chiều" and only the 3
    with the full name were counted, so the brand budget was never applied. A tail of one word,
    or one found inside another declared name, is not taken."""
    parts = spaced(name or '').split()
    if len(parts) < 3 or not all(p[0].isupper() for p in parts):
        return []
    taken = [plain(o) for o in others if o]
    return [tail for tail in (' '.join(parts[i:]) for i in range(1, len(parts) - 1))
            if not any(re.search(r'(?<!\w)' + re.escape(plain(tail)) + r'(?!\w)', o) for o in taken)]


def product_type_terms(terms, texts):
    """Brand terms whose lowercase form is used as a common noun in the user's own data
    (brief, products, description, topics). Terms without capitals cannot be told apart."""
    result = []
    for term in terms:
        lower = spaced(term).lower()
        if term and lower != spaced(term) and any(
                re.search(r'(?<!\w)' + re.escape(lower) + r'(?!\w)', spaced(t)) for t in texts if isinstance(t, str)):
            result.append(term)
    return result


# --- where a name stands ---------------------------------------------------------------------------------------
# Written with accents. A question typed without any accent is compared with the accent-free form of each pattern.

COMPANY = r'(?:thương hiệu|nhãn hiệu|nhãn hàng|hãng|công ty|doanh nghiệp)'
PLACE = r'(?:cửa hàng|cửa tiệm|tiệm|quán|shop|store|nhà hàng|xưởng|showroom|chuỗi|đại lý)'
PAGE = r'(?:website|web|trang chủ|trang|fanpage|facebook|instagram|tiktok|zalo|shopee|hotline|tổng đài|số điện thoại|email)'
OWNED = (r'(?:địa chỉ|chi nhánh|cơ sở|trụ sở|menu|thực đơn|bảng giá|sản phẩm|mặt hàng|dịch vụ|chính sách|chương trình|khuyến mãi|ưu đãi|đơn hàng'
         r'|nhân viên|chủ|không gian|đồ uống|món|bộ sưu tập|hộp quà|quà|voucher|ứng dụng|app|thông tin|giờ mở cửa|lịch sử thành lập)')
OF = r'(?:của|bên|tại|ở|từ|nhà)'
TRADE = r'(?:nhà cung cấp|nhà sản xuất|nhà phân phối|nhà bán lẻ|brand)'
CALLED = r'(?:(?:có|mang|với|lấy|đặt|là)\s+)?tên(?:\s+(?:là|gọi))?(?:\s+là)?'
BUY = (r'(?:mua|đặt (?:mua|hàng|trước|lịch|bàn|chỗ|món|đơn|online|quà|vé|phòng)|order|thanh toán|đổi trả|đổi hàng|trả hàng|bảo hành|giao dịch|hợp tác'
       r'|làm việc|khiếu nại)')
WORDS = r'(?:\s+[\w-]+){0,5}?'
FAME = r'(?:việt(?: nam)?|nội địa|trong nước|địa phương|nổi tiếng|quen thuộc|lâu đời)'
BEFORE = [rf'{COMPANY}(?:\s+{FAME})?(?:\s+{OF})?', rf'{PLACE}(?:\s+{OF})?', rf'{TRADE}(?:\s+{OF})?', rf'(?:{COMPANY}|{PLACE}|{TRADE})(?:\s+[\w-]+){{0,2}}?\s+{CALLED}',
          r'(?:sáng lập|thành lập)(?:\s+(?:ra|nên))?', r'(?:logo|slogan|khẩu hiệu|người sáng lập|giám đốc)(?:\s+của)?', rf'{PAGE}(?:\s+chính thức)?(?:\s+{OF})?', rf'{OWNED}{WORDS}\s+(?:của|bên)',
          r'(?:địa chỉ|chi nhánh|menu|thực đơn|bảng giá|giờ mở cửa|voucher|ứng dụng|app)', rf'{BUY}{WORDS}\s+(?:của|bên|tại|ở|từ|với)',
          r'(?:liên hệ(?: với)?|ghé|ghé thăm|đường (?:đi )?(?:đến|tới|ra)|đi (?:đến|tới)|chỉ đường (?:đến|tới))',
          r'giá(?:\s+[\w-]+){0,4}?\s+(?:bên|tại)']
ABOUT = r'(?:đánh giá|nhận xét|phản hồi|review|ý kiến|cảm nhận|khiếu nại)(?:\s+[\w-]+){0,3}?\s+về'
# "Các hãng bánh xe": several businesses of one kind, so what follows is the kind.
SEVERAL = rf'(?:các|những|nhiều|mấy|vài|một số|mọi|top \d+)\s+(?:{COMPANY}|{TRADE})'
# A word that goes on naming a kind of thing. An adjective that answers "... không?" speaks of the name instead.
KIND = (r'(?:đá|đạp|đạo|cụ|sữa|xanh|đen|trắng|đỏ|vàng|gỗ|nhựa|sứ|sắt|thép|inox|nhôm|đồng|cao su|hơi|đặc|tròn|vuông|to|lớn|nhỏ|mini|tay|máy|điện|lăn|trượt|đẩy|ngoài trời|nhà mình|vỉa hè'
        r'|xe|ô tô|trẻ em|em bé|thủ công|handmade|truyền thống|cao cấp|bình dân|giá rẻ|rẻ|đẹp|bền|tốt|ngon|cũ|mới|chất lượng|chính hãng|nhập khẩu|khô|tươi|nóng|lạnh)')
# What may follow a name that is complete, where the words before it settle nothing.
AFTER = (r'(?:$|(?:ở|là|có|nằm|tại|trên|và|để|cho|thì|được|không|đâu|hiện|mở|đóng|giao|bán|ghi|đăng|với|hay|hoặc|so|khác|cùng|đang|đã|sẽ|còn|như|thế|ra|bao|gồm'
         r'|những|khi|từ|gần|trong|ngoài|vào|cách|nhận|hỗ trợ|chuyên|cung cấp|sản xuất|kinh doanh|phục vụ|thanh toán|ship|tính|mấy|về|đến|tới|do|của|thuộc|sáng lập|được sáng lập|đặt trụ sở|nhượng quyền|khai trương|vậy|nhé|ạ|à|nhỉ'
         r'|chưa|nữa|bị|lên|theo|nếu|mà|vì|rồi|qua|bằng|thành lập|làm|cần|phải|chấp nhận|yêu cầu|mua|dùng|uy tín|online|giá(?! (?:rẻ|tốt|sỉ|cao|bình dân))|tốt hơn|ngon hơn|hãng|bên|nơi|chỗ)(?!\w))')
EXTENDS = rf'^(?:(?:nào|gì)(?!\w)|(?!{AFTER}|lúc |ngày |năm |loại )[\w-]+\s+nào(?!\w)|{KIND}(?!\w)(?!(?:\s+[\w-]+)?\s+(?:không|ko|chứ|hơn|chưa)(?!\w)))'
# Something only a business does or has. "có bán ở siêu thị" and "có bán kèm" say where a thing is sold.
DOES = (r'(?:(?:hiện|đang|đã|sẽ|còn|có|có thể|cũng|vẫn|hiện đang)\s+)*(?:bán(?! (?:ở|tại|trong|trên|không|chạy|đầy|theo|với|sẵn|lẻ|kèm|rộng|được))(?=\s+\w)|giao (?:hàng|tận|đến|tới|trà|trong)|ship|mở cửa|đóng cửa'
        r'|nhận (?:đặt|đơn|thanh toán|giao|gói|làm|đổi|thẻ|ship|hàng)|hỗ trợ|phục vụ|cung cấp|kinh doanh|sản xuất|tuyển|thành lập|(?:được )?sáng lập|đặt trụ sở|nhượng quyền|khai trương|chuyên|chấp nhận|chuyển địa chỉ|nằm ở|thuộc công ty|thuộc tập đoàn|uy tín)(?!\w)'
        r'|(?:hiện |đang )?có (?:những |các |mấy |bao nhiêu |thêm )?(?:cửa hàng|chi nhánh|cơ sở|showroom|website|web|fanpage|hotline|chương trình|chính sách|dịch vụ|menu|app|ứng dụng|trụ sở|địa chỉ|khuyến mãi|sản phẩm|uy tín)(?!\w)'
        r'|là (?:của ai|ai|thương hiệu|hãng|công ty|cửa hàng|quán|tiệm|shop)(?!\w)|(?:nằm )?ở đâu$|của (?:nước nào|ai)(?!\w)')
SUBJECT = r'(?:^|(?:^|\s)(?:thì|là|khi|nếu|rằng|hỏi|liệu|mà|vì sao|tại sao|sao|bên|nhà|và|hay|hoặc|lúc nào|bao giờ))$'
COMPARED = r'^(?:so )?(?:với|và|hay|hoặc) (?:các |những |một |vài )?(?:thương hiệu|nhãn hàng|hãng|quán|tiệm|cửa hàng|shop|bên|đối thủ)(?!\w)'
JOINED = r'^(?:[\w-]+\s+){0,3}?(?:khác(?: gì)?|với|và|hay|hoặc|hơn|so với|từ|ở|,)(?:\s+(?:mua|chọn|đặt))?(?:\s+(?:ở|tại|của|bên|từ))?' rf'(?:\s+(?:{COMPANY}|{PLACE}))?$'


def _both(pattern):
    """The pattern as written, and for text typed without accents."""
    return re.compile(pattern), re.compile(folded(pattern))


_BEFORE = _both(r'(?<!\w)(?:' + '|'.join(BEFORE) + r')$')
_COMPANY = _both(rf'(?<!\w){COMPANY}(?:\s+{OF})?$')
_BRANCH = _both(r'(?<!\w)chi nhánh(?:\s+của)?$')
_ABOUT, _SEVERAL = (_both(rf'(?<!\w){p}$') for p in (ABOUT, SEVERAL))
_EXTENDS, _AFTER, _DOES, _SUBJECT, _COMPARED, _JOINED = (_both(p) for p in (EXTENDS, '^' + AFTER, r'^(?:' + DOES + ')', SUBJECT, COMPARED, JOINED))
BREAK = re.compile(r'[.?!;:,()\n]')
QUOTES = {'"': '"', '“': '”', "'": "'", '‘': '’', '«': '»'}


class Entity(NamedTuple):
    id: str
    official: str
    terms: tuple
    product_terms: tuple = ()
    goods: tuple = ()
    any_case: bool = False  # Competitors: a lowercase form still names the page the user looks for.


class Span(NamedTuple):
    entity: Entity
    term: str
    start: int
    end: int
    clear: bool  # Written with capitals, or a name that has none.


def _written(text, window, term):
    words = [t.group() for t in window]
    if not proper_name(term) or spaced(text[window[0].start():window[-1].end()]) == spaced(term):
        return True
    capitals = all(w == w.upper() for w in words) and any(w != w.lower() for w in words)
    # In a question typed all in capitals they say nothing about the word.
    shouted = len(words) > 1 and sum(c.isalpha() for c in text) > sum(len(w) for w in words) and text == text.upper()
    return capitals and not shouted or any(w[0].isupper() for w in words[1:]) and not shouted


def _term_spans(text, entity, term):
    if not term or not any(c.isalnum() for c in term):
        return
    term = unicodedata.normalize('NFC', term)
    words = list(re.finditer(r'\w+', term))
    # A separator the name itself uses ("M.T.", "Phở 24/7") is accepted between the same words.
    own_gaps = [term[a.end():b.start()].strip() for a, b in zip(words, words[1:])]
    tokens = list(re.finditer(r'\w+', text))
    joined = ''.join(w.group() for w in words)
    for start, token in enumerate(tokens):
        # "Hientra", "banhxe": no everyday word is spelled that way. "hientra.vn" is the address rule's.
        if len(words) > 1 and len(joined) >= 6 and same_word(token.group(), joined) and not re.match(r'\.\w', text[token.end():]):
            yield Span(entity, term, token.start(), token.end(), True)
        window = tokens[start:start + len(words)]
        if len(window) < len(words) or not all(same_word(t.group(), w.group()) for t, w in zip(window, words)):
            continue
        gaps = [text[a.end():b.start()] for a, b in zip(window, window[1:])]
        if all(re.fullmatch(r'\s*-\s*|\s+|\.', gap) or own and gap.strip() == own for gap, own in zip(gaps, own_gaps)):
            yield Span(entity, term, window[0].start(), window[-1].end(), _written(text, window, term))


def _stands_as_name(text, span, spans):
    """The lowercase form at span is used as a name (step 3 above)."""
    if QUOTES.get(text[span.start - 1:span.start]) == text[span.end:span.end + 1] != '':
        return True
    which = int(text.casefold() == folded(text))

    def says(pattern, part):
        return bool(pattern[which].search(part))
    before = ' '.join(BREAK.split(text[:span.start].casefold())[-1].split())
    after = ' '.join(BREAK.split(text[span.end:].casefold())[0].split())
    if says(_BRANCH, before):
        return True
    business = not says(_EXTENDS, after) and not says(_SEVERAL, before)
    if span.term in span.entity.product_terms:
        return business and says(_COMPANY, before)
    # "Đặt trà tại mộc trà": what is ordered is one of the profile's own products, so the place is the seller.
    goods = [words for phrase in span.entity.goods if (words := (folded(phrase) if which else plain(phrase)).split())]
    ordered = any(re.search(rf'(?<!\w){folded("đặt") if which else "đặt"}\s+{re.escape(words[0])}(?:\s+[\w-]+){{0,4}}?\s+{folded(OF) if which else OF}$', before) for words in goods)
    # "Thương hiệu trà mộc trà": the kind of goods between the word for the business and the name.
    kinds = {folded(word) if which else plain(word) for word in (*(words[0] for words in goods), span.term.split()[-1])}
    ordered = ordered or any(says(_COMPANY, before[:-len(kind)].rstrip()) for kind in kinds if before.endswith(' ' + kind))
    if business and (ordered or says(_BEFORE, before)):
        return True
    if not says(_AFTER, after):
        return False
    if says(_ABOUT, before) or says(_SUBJECT, before) and says(_DOES, after) or says(_COMPARED, after):
        return True
    for words in goods:
        item, kind, of = re.escape(' '.join(words)), re.escape(words[0]), folded(OF) if which else OF
        seller = folded(f'(?:{COMPANY}|{PLACE})') if which else f'(?:{COMPANY}|{PLACE})'
        # "trà sen của hiên trà", "trà sen hiên trà", "trà của hiên trà", "quán trà hiên trà".
        if re.search(rf'(?<!\w)(?:{item}(?:(?:\s+[\w-]+){{0,3}}?\s+{of})?|{kind}\s+của|{seller}\s+{kind})$', before):
            return True
    for other in spans:
        if other.entity is not span.entity:
            between = text[other.end:span.start] if other.end <= span.start else text[span.end:other.start]
            if says(_JOINED, ' '.join(between.casefold().split())):
                return True
    return False


def names_in(text, entities):
    """Spans of the declared names in text, the longest name first where they overlap."""
    text = re.sub('[\u200b-\u200d\u2060\ufeff]', '', unicodedata.normalize('NFC', text))
    found = [span for entity in entities for term in dict.fromkeys(entity.terms) for span in _term_spans(text, entity, term)]
    # The same words declared twice: an official name beats another entity's alias.
    official = {(span.start, span.end): span.entity.id for span in found if same_name(span.term, span.entity.official)}
    found = [span for span in found if official.get((span.start, span.end), span.entity.id) == span.entity.id or same_name(span.term, span.entity.official)]
    kept = []
    for span in sorted(found, key=lambda s: (s.start - s.end, not s.clear, s.start)):
        if all(span.end <= other.start or span.start >= other.end or (span.start, span.end) == (other.start, other.end) and span.entity is not other.entity
               for other in kept):
            kept.append(span)
    return sorted((span for span in kept if span.clear or span.entity.any_case or _stands_as_name(text, span, kept)), key=lambda s: s.start)


def same_name(left, right):
    return plain(left) == plain(right or '')


def named(text, entities):
    """Ids of the entities named in text, in the order the entities were given."""
    present = {span.entity.id for span in names_in(text, entities)}
    return [entity.id for entity in entities if entity.id in present]


# --- two names of one brand ------------------------------------------------------------------------------------

# "Trà quán Mộc Trà", "Công ty TNHH Mộc Trà", "Mộc Trà Shop": words that describe the business, not its name.
PREFIX = re.compile(rf'^(?:(?:trà|cà phê|cafe)\s+quán|(?:{COMPANY}|{PLACE})(?:\s+(?:tnhh|cổ phần|cp|trách nhiệm hữu hạn))?)\s+(?=\w)')
SUFFIX = re.compile(r'(?<=\w)\s+(?:shop|store|official)$')


def _cores(name):
    """The name's words, as given and without the words that describe the business."""
    words = ' '.join(re.findall(r'\w+', plain(name or '')))
    return {core for core in (words, PREFIX.sub('', words), SUFFIX.sub('', words), SUFFIX.sub('', PREFIX.sub('', words))) if core}


def _same_core(left, right):
    return any(len(a.split()) == len(b.split()) and all(same_word(x, y) or same_word(y, x) for x, y in zip(a.split(), b.split()))
               for a in _cores(left) for b in _cores(right))


def same_brand(brand, entities):
    """Whether a newsroom's brand ({name, aliases}) is the first of the profile's entities. The two records share no ID,
    so the names decide: equal whole, never one inside the other ("Hiên Trà Xanh", "Trà" are not "Hiên Trà"). A name that
    also fits a competitor, or that only loses its accents to fit, is refused: the wrong article is worse than a question back."""
    own, *rivals = entities
    if same_name(brand['name'], own.official):
        return True
    if any(_same_core(brand['name'], term) for rival in rivals for term in rival.terms):
        return False
    return any(_same_core(name, term) for name in (brand['name'], *(brand.get('aliases') or [])) for term in own.terms
               if not any(_same_core(name, other) for rival in rivals for other in rival.terms))
