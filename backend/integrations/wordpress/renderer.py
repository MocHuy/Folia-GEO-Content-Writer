"""Render the approved snapshot. Theme owns H1, typography and site chrome."""
from collections import defaultdict
import html
import re
import unicodedata
from urllib.parse import urlsplit

from backend.agent.article_text import body_words
from backend.domains.editorial.readability import near_duplicate
from backend.domains.publishing.schema import script

_MARKER = re.compile(r'\[([1-9][0-9]*)\]')


def safe_url(value, *, https_only=False):
    if (not isinstance(value, str) or not value or '\\' in value
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value)):
        return None
    try:
        url = urlsplit(value)
        if (url.scheme in ({'https'} if https_only else {'http', 'https'})
                and url.hostname and url.username is None and url.password is None
                and url.port in (None, 443 if url.scheme == 'https' else 80)):
            return value
    except ValueError:
        pass
    return None


def anchor_base(text):
    text = unicodedata.normalize('NFKD', text.casefold().replace('đ', 'd'))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', text).strip('-')[:72].rstrip('-') or 'muc'


class References:
    def __init__(self, article):
        self.sources = {s['id']: s for s in article.get('evidenceSources', [])}
        self.order = {sid: i for i, sid in reversed(list(enumerate(article.get('sourceIds', []), 1)))}
        self.bindings = defaultdict(dict)
        self.used = {}
        chunks = {(s['id'], c['id']) for s in self.sources.values() for c in s.get('chunks', [])
                  if not (c.get('security') or {}).get('suspicious')}
        for ref in article.get('citations', []):
            sid = ref.get('sourceId')
            if sid in self.order and (sid, ref.get('chunkId')) in chunks:
                self.bindings[ref.get('location')][str(self.order[sid])] = sid

    def text(self, value, path):
        by_number = self.bindings.get(path, {})

        def link(match):
            number = match[1]
            sid = by_number.get(number)
            if sid is None:
                return match[0]
            self.used[int(number)] = self.sources[sid]
            return f'<sup><a href="#ref-{number}">{match[0]}</a></sup>'

        return _MARKER.sub(link, html.escape(value))

    def render(self):
        if not self.used:
            return []
        rows = []
        for number, source in sorted(self.used.items()):
            url = safe_url(source.get('originalUrl'))
            label = html.escape(source.get('title') or url or 'Chưa có tên nguồn')
            entry = f'<a href="{html.escape(url)}">{label}</a>' if url else label + ' (không có URL hợp lệ)'
            # Use each verified number as list value, including gaps in approved citation IDs.
            rows.append(f'<li id="ref-{number}" value="{number}">{entry}</li>')
        return ['<h2>Nguồn tham khảo</h2>', '<ol>', *rows, '</ol>']


def render(article, jsonld, *, embed_jsonld=True, links=()):
    esc = html.escape
    sections = article['content']
    refs = References(article)
    headings = {}
    used = set()
    has_h2 = False
    faq = {(f['question'], f['answer']) for f in article.get('faq', [])}
    for i, section in enumerate(sections):
        text = section.get('heading', '')
        if not text.strip():
            continue
        is_faq = any((text, p) in faq for p in section.get('paragraphs', []))
        tag = 'h3' if has_h2 and (section.get('level') == 3 or is_faq) else 'h2'
        has_h2 = True
        base = 'folio-' + anchor_base(text)
        anchor, n = base, 2
        while anchor in used:
            anchor, n = f'{base}-{n}', n + 1
        used.add(anchor)
        headings[i] = (tag, anchor, text)

    parts = []
    excerpt = article.get('excerpt') or ''
    opening = next((section['paragraphs'][0] for section in sections if section.get('paragraphs')), '')
    # Suppress the extra copy of metadata, never a reviewed paragraph or its sources.
    if excerpt.strip() and (_MARKER.search(excerpt) or not near_duplicate(excerpt, opening)):
        parts.append('<p>' + refs.text(excerpt, 'excerpt') + '</p>')
    toc = [(anchor, text) for tag, anchor, text in headings.values() if tag == 'h2']
    if len(toc) >= 3 and len(body_words(article)) >= 600:
        parts += ['<nav aria-label="Mục lục">', '<p><strong>Mục lục</strong></p>', '<ul>']
        parts += [f'<li><a href="#{anchor}">{esc(text)}</a></li>' for anchor, text in toc]
        parts += ['</ul>', '</nav>']

    for i, section in enumerate(sections):
        path = f'content.{i}'
        if i in headings:
            tag, anchor, text = headings[i]
            parts.append(f'<{tag} id="{anchor}">' + refs.text(text, path + '.heading') + f'</{tag}>')
        for j, value in enumerate(section.get('paragraphs', [])):
            parts.append('<p>' + refs.text(value, f'{path}.paragraphs.{j}') + '</p>')
        if section.get('list'):
            tag = 'ol' if section.get('format') == 'steps' else 'ul'
            parts += [f'<{tag}>', *('<li>' + refs.text(v, f'{path}.list.{j}') + '</li>'
                                     for j, v in enumerate(section['list'])), f'</{tag}>']
        if section.get('table'):
            rows = section['table']
            parts += ['<figure class="wp-block-table">', '<table>',
                      '<thead><tr>' + ''.join('<th scope="col">' + refs.text(c, f'{path}.table.0.{k}') + '</th>'
                                             for k, c in enumerate(rows[0])) + '</tr></thead>']
            if rows[1:]:
                parts += ['<tbody>', *('<tr>' + ''.join('<td>' + refs.text(c, f'{path}.table.{j}.{k}') + '</td>'
                                                       for k, c in enumerate(row)) + '</tr>'
                                       for j, row in enumerate(rows[1:], 1)), '</tbody>']
            parts += ['</table>', '</figure>']

    related = [(item['title'], url) for item in links if (url := safe_url(item['url'], https_only=True))]
    if related:
        parts += ['<h2>Đọc thêm</h2>', '<ul>', *(f'<li><a href="{esc(url)}">{esc(title)}</a></li>'
                                                for title, url in related), '</ul>']
    parts += refs.render()
    parts += ['<p><small>Nội dung có AI hỗ trợ, được người dùng kiểm duyệt.' +
              (' Dữ liệu mẫu; chưa gọi LLM.' if article.get('engine') != 'ai' else '') + '</small></p>']
    if embed_jsonld:
        parts.append(script(jsonld))
    return '\n'.join(parts)
