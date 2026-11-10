import re
import unicodedata

from .content import clean


def words(text):
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', clean(text))
    text = re.sub(r'<[^>]*>', ' ', text)
    return re.findall(r'[^\W_]+(?:[.,][0-9]+)*', unicodedata.normalize('NFC', text).casefold())


def blocks(article):
    yield 'title', article.get('title', '')
    yield 'excerpt', article.get('excerpt', '')
    for i, section in enumerate(article.get('content', [])):
        yield f'content.{i}.heading', section['heading']
        for field in ['paragraphs', 'list']:
            for j, text in enumerate(section.get(field, [])):
                yield f'content.{i}.{field}.{j}', text
        for j, row in enumerate(section.get('table', [])):
            for k, text in enumerate(row):
                yield f'content.{i}.table.{j}.{k}', text


def body_words(article):
    return [word for _, text in blocks(article) for word in words(text)]


def has_phrase(text, phrase):
    haystack, needle = words(text), words(phrase)
    return bool(needle) and any(haystack[i:i + len(needle)] == needle for i in range(len(haystack) - len(needle) + 1))


def locations(article):
    return {'article', 'metaDescription', *(path for path, _ in blocks(article))}
