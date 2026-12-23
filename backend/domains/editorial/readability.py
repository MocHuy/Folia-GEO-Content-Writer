"""Pre-approval readability checks. Never rewrite approved copy."""
from difflib import SequenceMatcher

from backend.agent.article_text import words


def near_duplicate(left, right):
    a, b = words(left), words(right)
    return bool(a and b and (a == b or (
        min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b, autojunk=False).ratio() >= .87
    )))


def opening_findings(article):
    sections = article.get('content', [])
    if not sections:
        return []
    first = sections[0]
    findings = []
    if near_duplicate(article.get('title', ''), first.get('heading', '')):
        findings.append(('content.0.heading', 'Heading mở đầu gần trùng tiêu đề. Đặt heading nêu ý riêng của mục.'))
    paragraphs = first.get('paragraphs', [])
    if paragraphs and near_duplicate(article.get('excerpt', ''), paragraphs[0]):
        findings.append(('excerpt', 'Tóm tắt gần trùng đoạn mở đầu. Viết tóm tắt ngắn, không chép lại đoạn mở đầu.'))
    return findings
