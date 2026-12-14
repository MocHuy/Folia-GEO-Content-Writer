"""Bounded public-page fetcher: allowlist, pinned DNS, robots and plain text."""
import ipaddress
import json
from pathlib import Path
import codecs
import re
import socket
import threading
import time
from xml.etree import ElementTree
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
from uuid import uuid4

import httpx

from backend.domains.knowledge.source_retrieval import digest
from backend.contracts.llm_contracts import ProviderError
from backend.domains.knowledge.source_repository import normalized_content_hash, save_raw_html

USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 FolioResearch/1.0'
MAX_BYTES = 1_500_000
# Compatibility constant, sourced from the same JSON used by runtime policy.
DEFAULT_DOMAINS = tuple(entry['domain'] for entry in json.loads(
    (Path(__file__).resolve().parents[3] / 'config/allowlist.json').read_text(encoding='utf-8'))['domains'])


def failure(code, message, http_status=None):
    return ProviderError(code, message, http_status=http_status)


def domain_list(value):
    domains = []
    for item in value:
        host = item.strip().lower().rstrip('.')
        if not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}', host):
            raise ValueError('Danh sách domain nghiên cứu không hợp lệ.')
        if host not in domains:
            domains.append(host)
    return tuple(domains)


def permitted_url(url, domains):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or '').lower().rstrip('.')
        if (parts.scheme != 'https' or parts.username or parts.password or parts.port not in (None, 443)
                or '\\' in url or any(ord(c) < 32 for c in url)):
            raise ValueError()
        if host not in domains:
            raise failure('blocked_url', f'Domain {host} chưa thuộc allowlist hiện tại của newsroom. HTTPS hợp lệ nhưng chưa được phép tải nội dung.')
        return urlunsplit(('https', host, parts.path or '/', parts.query, ''))
    except (ValueError, TypeError):
        raise failure('blocked_url', 'URL không hợp lệ: cần HTTPS, không chứa tài khoản và chỉ dùng cổng 443.') from None


def public_addresses(host):
    try:
        addresses = list(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except OSError:
        raise failure('fetch_dns', 'Không phân giải được địa chỉ trang nguồn.') from None
    if not addresses:
        raise failure('fetch_dns', 'Không phân giải được địa chỉ trang nguồn.')
    if any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise failure('blocked_address', 'Trang nguồn trỏ tới địa chỉ mạng nội bộ hoặc không công khai.')
    return addresses


def decode_page(body, content_type):
    """Honor BOM, HTTP charset, then HTML charset; never silently replace bytes."""
    match = re.search(r'charset\s*=\s*[\"\']?([\w.-]+)', content_type, re.I)
    meta = re.search(br'<meta\b[^>]*charset\s*=\s*[\"\']?([\w.-]+)', body[:8192], re.I)
    encoding = ('utf-8-sig' if body.startswith(codecs.BOM_UTF8) else
                'utf-16' if body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) else
                match.group(1) if match else meta.group(1).decode('ascii') if meta else 'utf-8')
    try:
        text = body.decode(encoding, errors='strict')
    except (LookupError, UnicodeError):
        raise failure('fetch_charset', 'Không giải mã được trang nguồn theo charset; không lưu văn bản bị lỗi.') from None
    if '\ufffd' in text or re.search(r'(?:Ã.|Â.|â€){3,}', text):
        raise failure('fetch_charset', 'Trang nguồn có dấu hiệu lỗi mã hóa văn bản.')
    return text, encoding


class ArticleHTML(HTMLParser):
    """Extract text without executing HTML; preserve hierarchy, tables, lists, captions, and detect loss."""
    hidden = {'script', 'style', 'noscript', 'nav', 'footer', 'header', 'aside', 'form', 'svg', 'iframe', 'template'}
    void = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
    blocks = {'p', 'div', 'li', 'dt', 'dd', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'table', 'section', 'article', 'main', 'br', 'blockquote', 'figcaption', 'caption'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.text = []
        self.main = []
        self.article_body = []
        self.article_roots = []
        self.list_items = []
        self.found_article_body = False
        self.is_ojs = False
        self.article_scope = 'extracted-article'
        self.article_counts = dict(tables=0, headings=0, lists=0, captions=0)
        self.article_table_rows = 0
        self.title = []
        self.published = None
        self.author = None
        self.modified = None
        self.raw_tables = 0
        self.raw_headings = 0
        self.raw_lists = 0
        self.raw_images = 0
        self.raw_captions = 0
        self.raw_text_chars = 0
        self._in_row = False
        self.table_rows = 0
        self.main_table_rows = 0
        self._cell_in_row_count = 0
        self._in_caption = False
        self.incomplete_reasons = []
        self.visible_counts = dict(tables=0, headings=0, lists=0, captions=0)
        self.main_counts = dict(self.visible_counts)

    def _append(self, s):
        self.text.append(s)
        if self.article_roots:
            self.article_body.append(s)
        if any(tag in {'main', 'article'} for tag, _ in self.stack):
            self.main.append(s)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == 'meta' and attrs.get('name', '').lower() == 'generator' and 'open journal systems' in attrs.get('content', '').lower():
            self.is_ojs = True
        if tag == 'meta' and attrs.get('name', '').lower() == 'robots' and 'noarchive' in attrs.get('content', '').lower():
            self.incomplete_reasons.append('storage_restricted')
        if attrs.get('class') and re.search(r'(?:^|[\s_-])(?:paywall|subscription-wall)(?:$|[\s_-])', attrs['class'], re.I):
            self.incomplete_reasons.append('paywall')
        inherited = self.stack[-1][1] if self.stack else False
        attr_class = attrs.get('class') or ''
        attr_id = attrs.get('id') or ''
        classes = set(attr_class.lower().split())
        # MediaWiki wraps language menus and page tools inside <main>. Prefer
        # its actual article body, also supporting schema.org article bodies.
        abstract_root = self.is_ojs and 'abstract' in classes
        article_root = (abstract_root or 'mw-parser-output' in classes
                        or attr_id.lower() == 'maincontent'
                        or bool(classes & {'maincontent', 'article-content', 'article__body', 'detail-content'})
                        or 'articleBody' in (attrs.get('itemprop') or '').split())
        if article_root and not inherited and tag not in self.void:
            self.article_roots.append(len(self.stack))
            self.found_article_body = True
            if abstract_root:
                self.article_scope = 'article-abstract'
        chrome = (attrs.get('role', '').lower() in {'navigation', 'menu', 'menubar', 'search', 'banner', 'contentinfo'}
                  or attrs.get('data-vnnembedtype') == 'article'
                  or all(key in attrs for key in ('data-url', 'data-title', 'data-avatar'))
                  or bool(classes & {'mw-editsection', 'mw-jump-link', 'mw-portlet', 'mw-indicators',
                                     'vector-page-toolbar', 'vector-page-tools', 'vector-toc',
                                     'vector-language-dropdown', 'navbox', 'vertical-navbox',
                                     'sistersitebox', 'printfooter', 'catlinks'})
                  or attr_id.lower() in {'p-lang', 'p-lang-btn', 'p-navigation', 'p-tb',
                                         'toc', 'catlinks', 'mw-navigation'})
        ad_marker = re.search(r'(?:^|[\s_-])(ad|ads|advertisement|advertising|sponsored)(?:$|[\s_-])', attr_class + ' ' + attr_id, re.I)
        attr_style = attrs.get('style') or ''
        in_main = any(t in {'main', 'article'} for t, _ in self.stack)
        footnotes = attrs.get('role') in {'doc-endnotes', 'doc-footnote'} or re.search(r'\b(?:footnotes?|endnotes?)\b', attr_class + ' ' + attr_id)
        is_hidden_tag = tag in self.hidden and not (in_main and (tag == 'header' or (tag == 'aside' and footnotes)))
        hidden = chrome or bool(ad_marker) or inherited or is_hidden_tag or 'hidden' in attrs or attrs.get('aria-hidden') == 'true' or bool(re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', attr_style, re.I))
        if tag == 'li' and not hidden:
            self.list_items.append({'depth': len(self.stack), 'counted': False,
                                    'main': in_main, 'article': bool(self.article_roots)})

        # Structural counts from the original HTML
        kind = ('tables' if tag == 'table' else 'headings' if tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
                else 'captions' if tag in {'caption', 'figcaption'} else None)
        if kind and not hidden:
            if self.article_roots:
                self.article_counts[kind] += 1
            self.visible_counts[kind] += 1
            if in_main:
                self.main_counts[kind] += 1
        if tag == 'table':
            self.raw_tables += 1
        elif tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
            self.raw_headings += 1
        elif tag in {'ul', 'ol'}:
            self.raw_lists += 1
        elif tag == 'img':
            self.raw_images += 1
        elif tag in {'caption', 'figcaption'}:
            self.raw_captions += 1

        if tag == 'meta' and attrs.get('property') == 'article:published_time':
            self.published = attrs.get('content', '')[:80] or None
        if tag == 'meta' and attrs.get('property') == 'article:modified_time':
            self.modified = attrs.get('content', '')[:80] or None
        if tag == 'meta' and attrs.get('name', '').lower() == 'author':
            self.author = attrs.get('content', '')[:300] or None

        if not hidden:
            if tag in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
                level = int(tag[1])
                self._append(f"\n{'#' * level} ")
            elif tag == 'tr':
                self._in_row = True
                self._cell_in_row_count = 0
                self._append('\n')
            elif tag in {'td', 'th'}:
                if self._in_row and self._cell_in_row_count > 0:
                    self._append(' | ')
                self._cell_in_row_count += 1
            elif tag == 'li':
                self._append('\n• ')
            elif tag in {'caption', 'figcaption'}:
                self._in_caption = True
                self._append('\n[Chú thích: ')
            elif tag in self.blocks:
                if not self._in_caption:
                    self._append('\n')

        if tag not in self.void:
            self.stack.append((tag, hidden))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        hidden = self.stack[-1][1] if self.stack else False
        in_main = any(t in {'main', 'article'} for t, _ in self.stack)
        if tag == 'tr' and not hidden and self._cell_in_row_count:
            if self.article_roots:
                self.article_table_rows += 1
            self.table_rows += 1
            if in_main:
                self.main_table_rows += 1
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                self.article_roots = [depth for depth in self.article_roots if depth < len(self.stack)]
                self.list_items = [item for item in self.list_items if item['depth'] < len(self.stack)]
                break

        if hidden:
            return

        if tag == 'tr':
            self._in_row = False
            self._cell_in_row_count = 0
            self._append('\n')
        elif tag in {'caption', 'figcaption'}:
            self._in_caption = False
            self._append(']\n')
        elif tag in self.blocks:
            if not self._in_caption:
                self._append('\n')

    def handle_data(self, data):
        if any(tag == 'title' for tag, _ in self.stack) and any(tag == 'head' for tag, _ in self.stack) and not self.stack[-1][1]:
            self.title.append(data)
            return
        if (self.stack and self.stack[-1][1]) or any(tag == 'head' for tag, _ in self.stack):
            return
        # Empty recommendation placeholders are not lost article lists. Count
        # only list items with visible text, in the same extraction scope.
        if data.strip():
            for item in self.list_items:
                if not item['counted']:
                    item['counted'] = True
                    self.visible_counts['lists'] += 1
                    if item['main']:
                        self.main_counts['lists'] += 1
                    if item['article']:
                        self.article_counts['lists'] += 1
        self.raw_text_chars += len(data.strip())
        # HTML line wrapping is whitespace inside a paragraph. Structural tags
        # already insert paragraph boundaries.
        self._append(data if any(tag == 'pre' for tag, _ in self.stack)
                     else re.sub(r'\s+', ' ', data))

    def result(self):
        def clean(parts):
            out = []
            for raw in ''.join(parts).splitlines():
                line = re.sub(r'\s+', ' ', raw).strip()
                if not line:
                    continue
                # Drop empty markdown headings (e.g. "###") or bare caption brackets.
                if re.fullmatch(r'#{1,6}', line) or line in ('[Chú thích:', ']'):
                    continue
                out.append(line)
            return '\n'.join(out)
        main_content = clean(self.main)
        article_content = clean(self.article_body)
        whole_content = clean(self.text)
        # A short article inside a large page must not fall back to menu/sidebar text.
        used_main = self.found_article_body or bool(main_content)
        content = article_content if self.found_article_body else main_content if used_main else whole_content
        if len(content.strip()) < 80:
            self.incomplete_reasons.append('short_body')
        if self.article_roots or any(tag in {'main', 'article', 'table'} for tag, _ in self.stack):
            self.incomplete_reasons.append('unclosed_article_structure')

        lines = content.splitlines()
        extracted_headings = sum(1 for line in lines if re.match(r'^#{1,6}\s+.+', line))
        extracted_tables = self.article_table_rows if self.found_article_body else self.main_table_rows if used_main else self.table_rows
        # Block children (e.g. li > p) put the bullet on its own line.
        # The text is preserved on the next line; this is not extraction loss.
        extracted_lists = sum(1 for line in lines if re.match(r'^[•\-*](?:\s+.*)?$', line))
        extracted_captions = sum(1 for line in lines if '[Chú thích:' in line or '[Caption:' in line)

        loss_warnings = []
        eligible = self.article_counts if self.found_article_body else self.main_counts if used_main else self.visible_counts
        if eligible['tables'] > 0 and extracted_tables == 0:
            loss_warnings.append('tables_lost')
        if eligible['headings'] > 0 and extracted_headings == 0:
            loss_warnings.append('headings_lost')
        if eligible['lists'] > 0 and extracted_lists == 0:
            loss_warnings.append('lists_lost')
        if eligible['captions'] > 0 and extracted_captions == 0:
            loss_warnings.append('captions_lost')

        warnings = []
        if not used_main:
            warnings.append('fallback_whole_body')
        text_ratio = len(content) / max(self.raw_text_chars, 1)
        if text_ratio < 0.05 and self.raw_text_chars > 200:
            warnings.append('low_text_ratio')
            if len(content) < 400:
                self.incomplete_reasons.append('suspected_teaser')

        raw_counts = {
            'tables': self.raw_tables,
            'headings': self.raw_headings,
            'lists': self.raw_lists,
            'images': self.raw_images,
        }
        extracted_counts = {
            'tables': extracted_tables,
            'headings': extracted_headings,
            'lists': extracted_lists,
            'captions': extracted_captions,
        }

        extraction_quality = {
            'status': 'incomplete' if self.incomplete_reasons or loss_warnings else 'extracted',
            'reasons': list(dict.fromkeys(self.incomplete_reasons + loss_warnings)),
            'textScope': self.article_scope if used_main else 'extracted-body',
            'rawCounts': raw_counts,
            'extractedCounts': extracted_counts,
            'textChars': len(content),
            'textRatio': round(text_ratio, 4),
            'usedMainContent': used_main,
            'warnings': warnings,
            'lossWarnings': loss_warnings,
        }

        title = re.sub(r'\s+', ' ', ''.join(self.title)).strip()
        return {
            'title': title,
            'content': content,
            'publishedAt': self.published,
            'author': self.author,
            'sourceUpdatedAt': self.modified,
            'extraction': extraction_quality,
            'rawCounts': raw_counts,
            'extractedCounts': extracted_counts,
            'extractionWarnings': warnings + loss_warnings,
        }


class PageFetcher:
    def __init__(self, domains=DEFAULT_DOMAINS, transport=None, resolver=public_addresses, log_attempt=None):
        self.domains = domain_list(domains)
        self.transport = transport
        self.resolver = resolver
        self.log_attempt = log_attempt
        self.save_raw_html = save_raw_html
        self.pacing_lock = threading.Lock()
        self.next_request = {}
        self.dns_lock = threading.Lock()
        self.resolved_targets = {}
        self.crawl_context = threading.local()

    def _get(self, url, deadline):
        url = permitted_url(url, self.domains)
        if getattr(self, 'before_get', None):
            self.before_get(url)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise failure('fetch_timeout', 'Trang nguồn phản hồi quá thời gian cho phép.')
        host = urlsplit(url).hostname
        # Pin one validated DNS answer for this bounded crawl (robots, page and
        # same-host redirects). Repeating slow VPN DNS for every request can
        # exhaust the crawl budget before the page GET even starts.
        key = (host, deadline, getattr(self.crawl_context, 'token', None))
        with self.dns_lock:
            addresses = self.resolved_targets.get(key)
        if addresses is None:
            addresses = self.resolver(host)
        if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise failure('blocked_address', 'Trang nguồn trỏ tới địa chỉ mạng nội bộ hoặc không công khai.')
        with self.dns_lock:
            self.resolved_targets = {k: v for k, v in self.resolved_targets.items() if k[1] > time.monotonic()}
            self.resolved_targets[key] = addresses
        target = httpx.URL(url).copy_with(host=addresses[0])
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise failure('fetch_timeout', 'Trang nguồn phản hồi quá thời gian cho phép.')
        try:
            with httpx.Client(transport=self.transport, trust_env=False, timeout=min(remaining, 15), follow_redirects=False) as client:
                with client.stream('GET', target, headers={'Host': host, 'User-Agent': USER_AGENT,
                     'Accept': 'text/html,application/xhtml+xml,text/plain;q=0.9',
                     'Accept-Language': 'vi-VN,vi;q=0.9,en;q=0.8',
                     'Referer': f'https://{host}/', 'Accept-Encoding': 'identity'},
                     extensions={'sni_hostname': host}) as response:
                    chunks = []
                    size = 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise failure('fetch_size', 'Trang nguồn vượt giới hạn tải 1,5 MB.')
                        if time.monotonic() >= deadline:
                            raise failure('fetch_timeout', 'Trang nguồn phản hồi quá thời gian cho phép.')
                        chunks.append(chunk)
                    if time.monotonic() >= deadline:
                        raise failure('fetch_timeout', 'Trang nguồn phản hồi quá thời gian cho phép.')
                    body = b''.join(chunks)
                    length = response.headers.get('content-length', '')
                    if length.isdigit() and not response.headers.get('content-encoding') and int(length) != len(body):
                        raise failure('fetch_incomplete', 'HTTP body không khớp Content-Length; không lưu nguồn bị cắt.')
                    return response.status_code, dict(response.headers), body
        except httpx.TimeoutException:
            raise failure('fetch_timeout', 'Trang nguồn phản hồi quá thời gian cho phép.') from None
        except httpx.HTTPError:
            raise failure('fetch_connection', 'Không tải được trang nguồn; trang có thể chặn trình thu thập.') from None

    def _robots(self, url, deadline):
        parts = urlsplit(url)
        robots_url = urlunsplit((parts.scheme, parts.netloc, '/robots.txt', '', ''))
        for _ in range(4):
            status, headers, body = self._get(robots_url, deadline)
            if status in (301, 302, 303, 307, 308):
                target = permitted_url(urljoin(robots_url, headers.get('location', '')), self.domains)
                if urlsplit(target).hostname != parts.hostname:
                    raise failure('robots_blocked', 'robots.txt chuyển sang domain khác; chưa tải trang nguồn.')
                robots_url = target
                continue
            if status == 404:
                return
            if status != 200:
                raise failure('robots_unavailable', 'Không xác nhận được quyền thu thập theo robots.txt của trang.')
            parser = RobotFileParser()
            parser.parse(body.decode('utf-8', errors='replace').splitlines())
            if not parser.can_fetch(USER_AGENT, url):
                entry = next((e for e in parser.entries if e.applies_to(USER_AGENT)), parser.default_entry)
                if entry and entry.rulelines and all(not r.allowance for r in entry.rulelines) and any(r.path == '/' for r in entry.rulelines):
                    raise failure('robots_domain_blocked', 'robots.txt cấm trình thu thập trên toàn domain.')
                raise failure('robots_blocked', 'robots.txt không cho phép trình thu thập này tải trang ngay lúc này.')
            rate = parser.request_rate(USER_AGENT)
            return max(parser.crawl_delay(USER_AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
        raise failure('fetch_redirect', 'Trang chuyển hướng quá nhiều lần.')

    def sitemap_pages(self, url):
        """Read bounded sitemap metadata through the same pinned HTTPS transport."""
        self.crawl_context.token = object()
        root = permitted_url(url, self.domains)
        deadline = time.monotonic() + 10
        robots = urljoin(root, '/robots.txt')
        default_sitemap = urljoin(root, '/sitemap.xml')
        locations = []
        try:
            status, _, body = self._get(robots, deadline)
            if status == 200:
                for line in body.decode('utf-8', errors='replace').splitlines():
                    if line.lower().startswith('sitemap:'):
                        locations.append(line.split(':', 1)[1].strip())
        except ProviderError:
            pass

        pending = list(dict.fromkeys([*locations, default_sitemap]))
        visited, pages = set(), []
        for _ in range(2):
            while pending:
                try:
                    sitemap = permitted_url(pending.pop(0), self.domains)
                except ProviderError:
                    continue
                if sitemap not in visited:
                    break
            else:
                break
            visited.add(sitemap)
            try:
                status, _, body = self._get(sitemap, deadline)
                if status != 200:
                    continue
                xml = body.decode('utf-8-sig')
                if '<!doctype' in xml.lower() or '<!entity' in xml.lower():
                    continue
                tree = ElementTree.fromstring(xml)
            except (ProviderError, UnicodeError, ElementTree.ParseError):
                continue
            entries = [element.text.strip() for element in tree.findall('./*/{*}loc') if element.text]
            if tree.tag.rsplit('}', 1)[-1] == 'sitemapindex':
                entries.sort(key=lambda entry: not re.search(r'product|page|collection', entry, re.I))
                pending[:0] = entries
            elif tree.tag.rsplit('}', 1)[-1] == 'urlset':
                pages.extend(entries)
        return pages

    def discover_links(self, url, limit=20, *, sitemap=False):
        """Bounded same-host discovery using the same network and robots boundary."""
        self.crawl_context.token = object()
        from html.parser import HTMLParser
        links = []
        class Links(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag == 'a':
                    href = dict(attrs).get('href')
                    if href:
                        links.append(href)
        deadline = time.monotonic() + 45
        host = urlsplit(permitted_url(url, self.domains)).hostname
        for _ in range(4):
            url = permitted_url(url, (host,))
            delay = self._robots(url, deadline) or 0
            if delay:
                with self.pacing_lock:
                    clock = time.monotonic()
                    wait = max(0, self.next_request.get(host, clock + delay) - clock)
                    if clock + wait >= deadline:
                        raise failure('robots_delay', 'Thời gian chờ vượt ngân sách khám phá website.')
                    self.next_request[host] = clock + wait + delay
                if wait:
                    time.sleep(wait)
            status, headers, body = self._get(url, deadline)
            if status in (301, 302, 303, 307, 308):
                url = urljoin(url, headers.get('location', ''))
                continue
            if sitemap and status == 200:
                from xml.etree import ElementTree
                try:
                    root = ElementTree.fromstring(body)
                except ElementTree.ParseError:
                    return []
                # Index files are returned for bounded expansion by the collector.
                result = []
                for node in root.iter():
                    if node.tag.split('}')[-1] != 'loc' or not node.text:
                        continue
                    try:
                        target = permitted_url(node.text.strip(), (host,))
                    except ProviderError:
                        continue
                    if target not in result:
                        result.append(target)
                    if len(result) >= limit:
                        break
                return result
            if status != 200 or 'text/html' not in headers.get('content-type', '').lower():
                raise failure('fetch_type', 'Không đọc được danh sách bài viết trên website.')
            parser = Links()
            parser.feed(decode_page(body, headers.get('content-type', ''))[0])
            result = []
            for href in links:
                try:
                    target = permitted_url(urljoin(url, href).split('#')[0], (host,))
                except ProviderError:
                    continue
                path = urlsplit(target).path.lower()
                if (target == url or path in ('', '/') or target in result
                        or path.endswith(('.jpg', '.png', '.pdf', '.svg', '.zip', '.mp4'))):
                    continue
                result.append(target)
                if len(result) >= limit:
                    break
            return result
        raise failure('fetch_redirect', 'Website chuyển hướng quá nhiều lần.')

    def fetch(self, url, fetch_call_id=None):
        self.crawl_context.token = object()
        fetch_call_id = fetch_call_id or f"fetch:{uuid4()}"
        requested_url = url
        # Safe Browsing, robots and public DNS checks share this crawl budget.
        # Each HTTP request remains limited to 15 seconds.
        deadline = time.monotonic() + 45
        max_attempts = 3
        attempt = 0

        while attempt < max_attempts:
            attempt += 1
            t0 = time.monotonic()
            host = None
            target_url = requested_url
            redirects = []
            result = None
            stage = "policy"
            try:
                target_url = permitted_url(requested_url, self.domains)
                # Every redirect is a new target: validate policy, robots and pacing BEFORE GET.
                for _ in range(4):
                    target_url = permitted_url(target_url, self.domains)
                    host = urlsplit(target_url).hostname
                    stage = "robots"
                    delay = self._robots(target_url, deadline) or 0
                    if delay:
                        with self.pacing_lock:
                            clock = time.monotonic()
                            wait = max(0, self.next_request.get(host, clock + delay) - clock)
                            if clock + wait >= deadline:
                                raise failure('robots_delay', 'Thời gian chờ theo robots.txt vượt ngân sách tải trang 15 giây.')
                            self.next_request[host] = clock + wait + delay
                        if wait:
                            time.sleep(wait)
                    stage = "fetch"
                    status, headers, body = self._get(target_url, deadline)
                    if status in (301, 302, 303, 307, 308):
                        redirects.append({'url': target_url, 'httpStatus': status,
                                          'location': urljoin(target_url, headers.get('location', ''))})
                        target_url = redirects[-1]['location']
                        stage = "policy"
                        continue
                    break
                else:
                    raise failure('fetch_redirect', 'Trang chuyển hướng quá nhiều lần.')

                if status != 200:
                    raise ProviderError('fetch_http', f'Trang nguồn không cho tải nội dung (HTTP {status}).', http_status=status)

                stage = "parse"
                content_type = headers.get('content-type', '').lower()
                if not any(kind in content_type for kind in ('text/html', 'text/plain')):
                    raise failure('fetch_type', 'Chỉ hỗ trợ trang HTML hoặc văn bản công khai; chưa đọc PDF hoặc trang cần JavaScript.')
                text, encoding = decode_page(body, content_type)
                if 'text/html' in content_type:
                    parser = ArticleHTML()
                    parser.feed(text)
                    parser.close()
                    result = parser.result()
                elif 'text/plain' in content_type:
                    result = {
                        'title': urlsplit(target_url).hostname,
                        'content': text,
                        'publishedAt': None,
                        'extraction': {
                            'rawCounts': {'tables': 0, 'headings': 0, 'lists': 0, 'images': 0},
                            'extractedCounts': {'tables': 0, 'headings': 0, 'lists': 0, 'captions': 0},
                            'textChars': len(text),
                            'textRatio': 1.0,
                            'usedMainContent': False,
                            'warnings': [],
                            'lossWarnings': [],
                        },
                        'rawCounts': {'tables': 0, 'headings': 0, 'lists': 0, 'images': 0},
                        'extractedCounts': {'tables': 0, 'headings': 0, 'lists': 0, 'captions': 0},
                        'extractionWarnings': [],
                    }
                else:
                    raise failure('fetch_type', 'Chỉ hỗ trợ trang HTML hoặc văn bản công khai; chưa đọc PDF hoặc trang cần JavaScript.')

                if len(result['content'].strip()) < 80:
                    raise failure('fetch_empty', 'Trang chưa có đủ văn bản để làm nguồn; không dùng snippet thay nội dung trang.')

                quality = result['extraction']
                quality.setdefault('status', 'extracted')
                quality.setdefault('reasons', [])
                quality.setdefault('textScope', 'plain-text')
                quality['charset'] = encoding
                # A shell/teaser cannot be accepted as the article, even with >80 chars.
                if re.search(r'enable javascript|please turn on javascript|bật javascript|subscribe to (?:continue|read)|đăng ký để (?:đọc|tiếp tục)', result['content'], re.I):
                    quality['reasons'].append('paywall_or_js_shell')
                if quality['reasons']:
                    quality['status'] = 'incomplete'
                    raise failure('fetch_incomplete', 'Nội dung nguồn chưa đầy đủ: ' + ', '.join(quality['reasons']))
                result['title'] = result['title'] or urlsplit(target_url).hostname
                final_host = urlsplit(target_url).hostname
                duration_ms = int((time.monotonic() - t0) * 1000)

                source_id = 'web:' + digest(target_url)[:24]
                snapshot_id = 'sha256:' + digest({'id': source_id, 'url': target_url, 'content': result['content']})
                raw_meta = self.save_raw_html(snapshot_id, body)
                content_hash = normalized_content_hash(result['content'])

                if self.log_attempt:
                    self.log_attempt({
                        'fetchCallId': fetch_call_id,
                        'url': target_url,
                        'requestedUrl': requested_url,
                        'finalUrl': target_url,
                        'redirects': redirects,
                        'domain': final_host,
                        'attempt': attempt,
                        'outcome': 'success',
                        'httpStatus': 200,
                        'errorCode': None,
                        'errorMessage': None,
                        'failureStage': None,
                        'retryable': False,
                        'durationMs': duration_ms,
                        'cacheHit': False,
                        'snapshotId': snapshot_id,
                        'contentHash': content_hash,
                        'extraction': quality,
                    })

                return {
                    **result,
                    'originalUrl': target_url,
                    'requestedUrl': requested_url,
                    'finalUrl': target_url,
                    'domain': final_host,
                    'fetchCallId': fetch_call_id,
                    'rawHtml': {**raw_meta, 'kind': 'http-response-body', 'contentType': content_type} if raw_meta else None,
                    'textScope': quality['textScope'],
                    'snapshotId': snapshot_id,
                    'contentHash': content_hash,
                }

            except ProviderError as error:
                duration_ms = int((time.monotonic() - t0) * 1000)
                if 'robots' in error.code:
                    stage = 'robots'
                elif 'dns' in error.code:
                    stage = 'dns'
                elif 'blocked' in error.code:
                    stage = 'policy'
                elif error.code in ('fetch_type', 'fetch_empty', 'fetch_charset', 'fetch_incomplete'):
                    stage = 'parse'

                http_status = getattr(error, 'http_status', None)
                retryable = (error.code in ('fetch_timeout', 'fetch_connection') or http_status in (502, 503, 504))

                if self.log_attempt:
                    try:
                        failure_host = urlsplit(target_url).hostname or host
                    except (TypeError, ValueError):
                        failure_host = host
                    self.log_attempt({
                        'fetchCallId': fetch_call_id,
                        'url': target_url,
                        'requestedUrl': requested_url,
                        'finalUrl': target_url,
                        'redirects': redirects,
                        'domain': failure_host,
                        'attempt': attempt,
                        'outcome': 'failure',
                        'httpStatus': http_status,
                        'errorCode': error.code,
                        'errorMessage': str(error),
                        'failureStage': stage,
                        'retryable': retryable,
                        'durationMs': duration_ms,
                        'cacheHit': False,
                        'snapshotId': None,
                        'contentHash': None,
                        'extraction': (result['extraction'] if result else
                                       {'status': 'rejected', 'reasons': [error.code]}) if stage == 'parse' else None,
                    })

                if retryable and attempt < max_attempts and (deadline - time.monotonic()) >= 2.0:
                    time.sleep(0.5)
                    continue
                raise
