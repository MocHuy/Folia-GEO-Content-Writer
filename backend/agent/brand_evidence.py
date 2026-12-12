"""The brand profile as evidence, for descriptive sentences about the brand's own product only.

It is the brand's self-declared text, not an outside source. It never counts toward the Tier A/B
rule for numbers and never backs a benefit or function claim, so the reader sees it labelled.
"""
import re

from ..shared.crypto_utils import clean, digest
from .retrieval import inspect_text

ORIGIN = 'article_brand_snapshot'
LABEL = 'Theo hồ sơ thương hiệu'
# Narrow positive scope. A general marketing statement is not a product description.
CONTENTS = re.compile(r'\b(?:bao gồm|gồm|có kèm|đi kèm|kèm theo|làm từ|đóng gói trong|có)\s+')
QUANTITY = re.compile(r'\d|\b(?:phần trăm|phần nghìn|một nửa|gấp đôi|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|trăm|nghìn|triệu)\b')
BENEFIT_CLAUSE = re.compile(r'\b(?:để|nhằm|có thể|có khả năng|dùng cho|dùng làm|ngừa|diệt|ngăn ngừa|duy trì|cho phép|điều hòa|không cần|nhờ đó)\b')
PRODUCT = re.compile(r'\b(?:bộ|sản phẩm|mẫu|bình|hộp|gói|túi|chậu|trà)\b')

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


def matches_profile(claim, article, chunk):
    if not descriptive_claim(claim):
        return False
    brand = article.get('brandSnapshot') or {}
    text = clean(claim['text']).casefold().removeprefix(LABEL.casefold()).lstrip(' ,:')
    match = CONTENTS.search(text)
    if not match or not brand_subject(folded(text[:match.start()]), brand, chunk):
        return False
    # Every listed component must actually occur in this profile passage; resemblance alone is insufficient.
    parts = re.split(r'\s*(?:[,;]|\bvà\b|\bkèm(?: theo)?\b)\s*', text[match.end():])
    quote = ' ' + folded(chunk['quote']) + ' '
    items = [folded(p) for p in parts if folded(p)]
    return bool(items) and all(' ' + p + ' ' in quote for p in items)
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
