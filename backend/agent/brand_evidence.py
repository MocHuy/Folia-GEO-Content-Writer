"""The brand profile as evidence, for descriptive sentences about the brand's own product only.

It is the brand's self-declared text, not an outside source. It never counts toward the Tier A/B
rule for numbers and never backs a benefit or function claim, so the reader sees it labelled.
"""
import re
from urllib.parse import urlparse

from ..shared.crypto_utils import clean, digest
from .retrieval import inspect_text

ORIGIN = 'article_brand_snapshot'
LABEL = 'Theo hồ sơ thương hiệu'
BRAND_WEBSITE_LABEL = 'Theo website chính thức của thương hiệu'
# Narrow positive scope. A general marketing statement is not a product description.
CONTENTS = re.compile(r'\b(?:bao gồm|gồm|có kèm|đi kèm|kèm theo|làm từ|đóng gói trong|có)\s+')
QUANTITY = re.compile(r'\d|\b(?:phần trăm|phần nghìn|một nửa|gấp đôi|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|trăm|nghìn|triệu)\b')
WORD_QUANTITY = re.compile(r'\b(?:phần trăm|phần nghìn|một nửa|gấp đôi|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|trăm|nghìn|triệu)\b')
BENEFIT_CLAUSE = re.compile(r'\b(?:để|nhằm|có thể|có khả năng|dùng cho|dùng làm|ngừa|diệt|ngăn ngừa|duy trì|cho phép|điều hòa|không cần|nhờ đó)\b')
PRODUCT = re.compile(r'\b(?:bộ|sản phẩm|mẫu|bình|hộp|gói|túi|chậu|trà)\b')
BRAND_WEB_DISALLOWED = re.compile(
    r'(?<!\w)(?:chữa|điều\s+trị|ngăn\s+ngừa|phòng\s+ngừa|phòng\s+chống|ung\s+thư|bệnh|'
    r'độc\s+hại|tác\s+dụng\s+phụ|lâm\s+sàng|chứng\s+nhận|kiểm\s+định|iso|fda|'
    r'hiệu\s+quả\s+hơn|tốt\s+nhất|rẻ\s+nhất|an\s+toàn\s+tuyệt\s+đối|cam\s+kết|đảm\s+bảo|'
    r'giảm\s+cân|huyết\s+áp|tiểu\s+đường|tim\s+mạch|kháng\s+sinh|kháng\s+viêm|thuốc)(?!\w)',
    re.IGNORECASE,
)


def _normalize_host(url_or_domain):
    raw = str(url_or_domain or '').strip().lower()
    if not raw:
        return ''
    if '://' in raw:
        host = (urlparse(raw).hostname or '').lower()
    else:
        host = raw.split('/', 1)[0].split(':', 1)[0].lower()
    return host[4:] if host.startswith('www.') else host


def is_brand_website_chunk(chunk, article):
    """True when a web chunk comes from the newsroom brand's own declared website."""
    if not isinstance(chunk, dict) or not isinstance(article, dict) or is_brand_chunk(chunk):
        return False
    brand = article.get('brandSnapshot') or {}
    brand_host = _normalize_host(brand.get('website'))
    if not brand_host:
        return False
    chunk_host = _normalize_host(chunk.get('domain') or chunk.get('originalUrl') or (chunk.get('metadata') or {}).get('domain'))
    if not chunk_host:
        return False
    return chunk_host == brand_host or chunk_host.endswith('.' + brand_host)


def brand_website_claim_eligible(claim):
    """Official brand website can back the brand's own product/signature details, never health/comparative claims."""
    text = clean((claim or {}).get('text') or '')
    return bool(text) and not BRAND_WEB_DISALLOWED.search(text)

def folded(text):
    return ' '.join(re.findall(r'\w+', clean(text).casefold()))


def brand_subject(subject, brand, chunk):
    # Do not transfer a detail to another product from the same brand.
    name = folded(brand.get('name', ''))
    bare = subject
    if name and subject.endswith(' ' + name):
        bare = subject.removesuffix(' ' + name).removesuffix(' của')
    if chunk['productName']:
        return subject == folded(chunk['productName']) or bare == folded(chunk['productName'])
    quote = ' ' + folded(chunk['quote']) + ' '
    return (bare != subject and PRODUCT.match(bare) is not None and ' ' + bare + ' ' in quote
            and ' ' + name + ' ' in quote)


_DESC_STOPWORDS = frozenset({
    'là', 'của', 'và', 'với', 'cho', 'để', 'từ', 'đến', 'về', 'ở', 'tại', 'trong',
    'có', 'một', 'các', 'những', 'như', 'hay', 'hoặc', 'rất', 'cũng', 'này', 'đó',
})
_DESC_CAPABILITY = re.compile(
    r'\b(?:có\s+khả\s+năng|ngừa|diệt|ngăn\s+ngừa|duy\s+trì|cho\s+phép|điều\s+hòa|nhờ\s+đó|không\s+cần)\b',
    re.IGNORECASE,
)


def _digits_subset_of_quote(text, quote):
    claim_digits = set(re.findall(r'\d+(?:[.,]\d+)?', clean(text)))
    if not claim_digits:
        return True
    quote_digits = set(re.findall(r'\d+(?:[.,]\d+)?', clean(quote)))
    return claim_digits <= quote_digits


def matches_profile(claim, article, chunk):
    brand = article.get('brandSnapshot') or {}
    text = clean(claim['text']).casefold().removeprefix(LABEL.casefold()).lstrip(' ,:')
    quote_raw = chunk.get('quote', '')
    allow_profile_digits = (
        not WORD_QUANTITY.search(text)
        and not BENEFIT.search(text)
        and not BENEFIT_CLAUSE.search(text)
        and not _DESC_CAPABILITY.search(text)
        and _digits_subset_of_quote(text, quote_raw)
    )
    if descriptive_claim(claim) or allow_profile_digits:
        match = CONTENTS.search(text)
        if match and brand_subject(folded(text[:match.start()]), brand, chunk):
            # Every listed component must actually occur in this profile passage; resemblance alone is insufficient.
            parts = re.split(r'\s*(?:[,;]|\bvà\b|\bkèm(?: theo)?\b)\s*', text[match.end():])
            quote = ' ' + folded(quote_raw) + ' '
            items = [folded(p) for p in parts if folded(p)]
            if bool(items) and all(' ' + p + ' ' in quote for p in items):
                return True

    # Secondary safe match for faithful brand self-introductions copied/paraphrased directly from
    # brandSnapshot.description (only digits already verbatim in profile, 0 benefit/efficacy/comparison
    # claims, explicit brand name or collection phrase, and >= 75% content-word lexical overlap).
    if chunk.get('profileField') != 'description':
        return False
    if WORD_QUANTITY.search(text) or BENEFIT.search(text) or _DESC_CAPABILITY.search(text):
        return False
    if not _digits_subset_of_quote(text, quote_raw):
        return False
    name = folded(brand.get('name', ''))
    claim_folded = folded(text)
    quote_folded = folded(quote_raw)
    has_brand_anchor = bool(name and f' {name} ' in f' {claim_folded} ' and f' {name} ' in f' {quote_folded} ')
    has_collection_anchor = (
        bool(re.search(r'\d', claim_folded))
        and any(p in claim_folded and p in quote_folded for p in ('bộ sưu tập', 'hộp thử', 'lựa chọn'))
    )
    if not (has_brand_anchor or has_collection_anchor):
        return False
    claim_tokens = [w for w in claim_folded.split() if w not in _DESC_STOPWORDS and len(w) > 1]
    quote_tokens = set(quote_folded.split())
    if len(claim_tokens) < 4:
        return False
    overlap = sum(1 for w in claim_tokens if w in quote_tokens) / len(claim_tokens)
    return overlap >= 0.75
# Words that turn a description into a benefit or function claim; the profile cannot back those.
BENEFIT = re.compile(
    r'(?<!\w)(giúp|hiệu quả|cải thiện|tốt hơn|hơn|tăng|giảm|ngăn|chống|bảo vệ|tiết kiệm|nhanh|an toàn|'
    r'giữ ẩm|giữ nước|đảm bảo|bảo đảm|cam kết|chắc chắn|tối ưu|lý tưởng|chữa)(?!\w)')


def brand_chunks(article):
    """Evidence chunks derived from the frozen brand snapshot: description sentences and product details."""
    brand = article.get('brandSnapshot') or {}
    entries = [('description', '', (brand.get('description') or '').strip())]
    for i, product in enumerate(brand.get('products') or []):
        if isinstance(product, dict) and clean(product.get('name')):
            entries.append((f'products.{i}.detail', clean(product['name']), (product.get('detail') or '').strip()))
    snapshot = 'profile:' + digest([brand.get('profileRef'), brand.get('name'), entries], sort_keys=True)
    source_id = 'article-' + snapshot
    return [{'id': f'{snapshot}:{field}', 'sourceId': source_id, 'snapshotId': snapshot,
             'origin': ORIGIN, 'profileField': field, 'productName': name, 'quote': quote,
             'startOffset': 0, 'endOffset': len(quote),
             'security': {'suspicious': False}} for field, name, quote in entries
            if quote and not inspect_text(quote)['suspicious']]


def is_brand_chunk(chunk):
    return chunk.get('origin') == ORIGIN


def descriptive_claim(claim):
    """Only a plain description of the product qualifies: no number, no benefit, no function."""
    text = clean(claim['text']).casefold()
    return (claim.get('claimType') in {None, 'qualitative'} and not QUANTITY.search(text)
            and not BENEFIT.search(text) and not BENEFIT_CLAUSE.search(text))
