"""Bounded public-page fetcher: allowlist, pinned DNS, robots and plain text."""
import ipaddress
import re
import socket
import threading
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
from uuid import uuid4
from xml.etree import ElementTree

import httpx

from .agent.retrieval import digest
from .provider import ProviderError
from .source_repository import normalized_content_hash, save_raw_html

USER_AGENT = 'FolioResearch/1.0'
MAX_BYTES = 1_500_000
MAX_TEXT = 24_000
DEFAULT_DOMAINS = ('vi.wikipedia.org', 'en.wikipedia.org', 'www.ncausa.org', 'www.aboutcoffee.org', 'coffeeassoc.com',
                   'sca.coffee', 'www.fda.gov', 'www.who.int', 'www.nhs.uk')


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
                or host not in domains or '\\' in url or any(ord(c) < 32 for c in url)):
            raise ValueError()
        return urlunsplit(('https', host, parts.path or '/', parts.query, ''))
    except (ValueError, TypeError):
        raise failure('blocked_url', 'URL phải dùng HTTPS và thuộc danh sách domain nghiên cứu được cho phép.') from None


def public_addresses(host):
    try:
        addresses = list(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except OSError:
        raise failure('fetch_dns', 'Không phân giải được địa chỉ trang nguồn.') from None
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise failure('blocked_address', 'Trang nguồn trỏ tới địa chỉ mạng nội bộ hoặc không công khai.')
    return addresses


class ArticleHTML(HTMLParser):
    """Extract text without executing HTML; preserve hierarchy, tables, lists, captions, and detect loss."""
    hidden = {'script', 'style', 'noscript', 'nav', 'footer', 'header', 'aside', 'form', 'svg', 'iframe', 'template'}
    void = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
    blocks = {'p', 'div', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'table', 'section', 'article', 'main', 'br', 'blockquote', 'figcaption', 'caption'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.text = []
        self.main = []
        self.title = []
        self.published = None
        self.raw_tables = 0
        self.raw_headings = 0
        self.raw_lists = 0
        self.raw_images = 0
        self.raw_captions = 0
        self.raw_text_chars = 0
        self._in_row = False
        self._cell_in_row_count = 0

    def _append(self, s):
        self.text.append(s)
        if any(tag in {'main', 'article'} for tag, _ in self.stack):
            self.main.append(s)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        inherited = self.stack[-1][1] if self.stack else False
        hidden = inherited or tag in self.hidden or 'hidden' in attrs or attrs.get('aria-hidden') == 'true' or bool(re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', attrs.get('style', ''), re.I))

        # Structural counts from the original HTML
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
                self._append('\n[Chú thích: ')
            elif tag in self.blocks:
                self._append('\n')

        if tag not in self.void:
            self.stack.append((tag, hidden))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

        if tag == 'tr':
            self._in_row = False
            self._cell_in_row_count = 0
            self._append('\n')
        elif tag in {'caption', 'figcaption'}:
            self._append(']\n')
        elif tag in self.blocks:
            self._append('\n')

    def handle_data(self, data):
        if any(tag == 'title' for tag, _ in self.stack) and any(tag == 'head' for tag, _ in self.stack) and not self.stack[-1][1]:
            self.title.append(data)
            return
        if (self.stack and self.stack[-1][1]) or any(tag == 'head' for tag, _ in self.stack):
            return
        self.raw_text_chars += len(data.strip())
        self._append(data)

    def result(self):
        clean = lambda parts: '\n'.join(line for raw in ''.join(parts).splitlines() if (line := re.sub(r'\s+', ' ', raw).strip()))
        main_content = clean(self.main)
        used_main = len(main_content) >= 80
        content = main_content if used_main else clean(self.text)

        lines = content.splitlines()
        extracted_headings = sum(1 for line in lines if re.match(r'^#{1,6}\s+.+', line))
        extracted_tables = sum(1 for line in lines if ' | ' in line)
        extracted_lists = sum(1 for line in lines if re.match(r'^[•\-*]\s+.+', line))
        extracted_captions = sum(1 for line in lines if '[Chú thích:' in line or '[Caption:' in line)

        loss_warnings = []
        if self.raw_tables > 0 and extracted_tables == 0:
            loss_warnings.append('tables_lost')
        if self.raw_headings > 0 and extracted_headings == 0:
            loss_warnings.append('headings_lost')
        if self.raw_lists > 0 and extracted_lists == 0:
            loss_warnings.append('lists_lost')
        if self.raw_captions > 0 and extracted_captions == 0:
            loss_warnings.append('captions_lost')

        warnings = []
        if not used_main:
            warnings.append('fallback_whole_body')
        text_ratio = len(content) / max(self.raw_text_chars, 1)
        if text_ratio < 0.05 and self.raw_text_chars > 200:
            warnings.append('low_text_ratio')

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
            'rawCounts': raw_counts,
            'extractedCounts': extracted_counts,
            'textChars': len(content),
            'textRatio': round(text_ratio, 4),
            'usedMainContent': used_main,
            'warnings': warnings,
            'lossWarnings': loss_warnings,
        }

        title = re.sub(r'\s+', ' ', ''.join(self.title)).strip()[:240]
        return {
            'title': title,
            'content': content,
            'publishedAt': self.published,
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

    def _get(self, url, deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise failure('fetch_timeout', 'Trang nguồn phản hồi quá thời gian cho phép.')
        host = urlsplit(url).hostname
        addresses = self.resolver(host)
        if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise failure('blocked_address', 'Trang nguồn trỏ tới địa chỉ mạng nội bộ hoặc không công khai.')
        target = httpx.URL(url).copy_with(host=addresses[0])
        try:
            with httpx.Client(transport=self.transport, trust_env=False, timeout=min(remaining, 15), follow_redirects=False) as client:
                with client.stream('GET', target, headers={'Host': host, 'User-Agent': USER_AGENT,
                     'Accept': 'text/html,text/plain;q=0.9', 'Accept-Encoding': 'identity'},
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
                    return response.status_code, dict(response.headers), b''.join(chunks)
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
                raise failure('robots_blocked', 'Không xác nhận được quyền thu thập theo robots.txt của trang.')
            parser = RobotFileParser()
            parser.parse(body.decode('utf-8', errors='replace').splitlines())
            if not parser.can_fetch(USER_AGENT, url):
                raise failure('robots_blocked', 'robots.txt không cho phép trình thu thập này tải trang ngay lúc này.')
            rate = parser.request_rate(USER_AGENT)
            return max(parser.crawl_delay(USER_AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
        raise failure('fetch_redirect', 'Trang chuyển hướng quá nhiều lần.')

    def sitemap_pages(self, url):
        """Read bounded sitemap metadata through the same pinned HTTPS transport."""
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

    def fetch(self, url, fetch_call_id=None):
        fetch_call_id = fetch_call_id or f"fetch:{uuid4()}"
        requested_url = permitted_url(url, self.domains)
        deadline = time.monotonic() + 15
        max_attempts = 3
        attempt = 0
        current_url = requested_url

        while attempt < max_attempts:
            attempt += 1
            t0 = time.monotonic()
            host = urlsplit(current_url).hostname
            stage = "fetch"
            try:
                # Robots check
                stage = "robots"
                delay = self._robots(current_url, deadline) or 0
                if delay:
                    with self.pacing_lock:
                        clock = time.monotonic()
                        wait = max(0, self.next_request.get(host, clock + delay) - clock)
                        if clock + wait >= deadline:
                            raise failure('robots_delay', 'Thời gian chờ theo robots.txt vượt ngân sách tải trang 15 giây.')
                        self.next_request[host] = clock + wait + delay
                    if wait:
                        time.sleep(wait)

                # Fetch with redirect handling
                stage = "fetch"
                target_url = current_url
                for _ in range(4):
                    status, headers, body = self._get(target_url, deadline)
                    if status in (301, 302, 303, 307, 308):
                        stage = "policy"
                        target_url = permitted_url(urljoin(target_url, headers.get('location', '')), self.domains)
                        stage = "fetch"
                        continue
                    break
                else:
                    raise failure('fetch_redirect', 'Trang chuyển hướng quá nhiều lần.')

                if status != 200:
                    retryable = status in (502, 503, 504)
                    raise ProviderError('fetch_http', f'Trang nguồn không cho tải nội dung (HTTP {status}).', http_status=status)

                stage = "parse"
                content_type = headers.get('content-type', '').lower()
                text = body.decode('utf-8', errors='replace')
                if 'text/html' in content_type:
                    parser = ArticleHTML()
                    parser.feed(text)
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
                    })

                return {
                    **result,
                    'originalUrl': target_url,
                    'requestedUrl': requested_url,
                    'finalUrl': target_url,
                    'domain': final_host,
                    'fetchCallId': fetch_call_id,
                    'rawHtml': raw_meta,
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
                elif error.code in ('fetch_type', 'fetch_empty'):
                    stage = 'parse'
                else:
                    stage = 'fetch'

                http_status = getattr(error, 'http_status', None)
                retryable = (error.code in ('fetch_timeout', 'fetch_connection') or http_status in (502, 503, 504))

                if self.log_attempt:
                    self.log_attempt({
                        'fetchCallId': fetch_call_id,
                        'url': current_url,
                        'requestedUrl': requested_url,
                        'finalUrl': current_url if current_url != requested_url else None,
                        'domain': host,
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
                    })

                if retryable and attempt < max_attempts and (deadline - time.monotonic()) >= 2.0:
                    time.sleep(0.5)
                    continue
                raise
