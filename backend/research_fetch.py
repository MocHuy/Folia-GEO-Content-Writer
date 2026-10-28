"""Bounded public-page fetcher: allowlist, pinned DNS, robots and plain text."""
import ipaddress
import re
import socket
import threading
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx

from .provider import ProviderError

USER_AGENT = 'FolioResearch/1.0'
MAX_BYTES = 1_500_000
MAX_TEXT = 24_000
DEFAULT_DOMAINS = ('vi.wikipedia.org', 'en.wikipedia.org', 'www.ncausa.org', 'www.aboutcoffee.org', 'coffeeassoc.com',
                   'sca.coffee', 'www.fda.gov', 'www.who.int', 'www.nhs.uk')


def failure(code, message):
    return ProviderError(code, message)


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
    """Extract text without executing HTML; prefer main/article over page chrome."""
    hidden = {'script', 'style', 'noscript', 'nav', 'footer', 'header', 'aside', 'form', 'svg', 'iframe', 'template'}
    void = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
    blocks = {'p', 'div', 'li', 'h1', 'h2', 'h3', 'h4', 'tr', 'section', 'article', 'main', 'br'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.text = []
        self.main = []
        self.title = []
        self.published = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        inherited = self.stack[-1][1] if self.stack else False
        hidden = inherited or tag in self.hidden or 'hidden' in attrs or attrs.get('aria-hidden') == 'true' or bool(re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', attrs.get('style', ''), re.I))
        if tag == 'meta' and attrs.get('property') == 'article:published_time':
            self.published = attrs.get('content', '')[:80] or None
        if tag in self.blocks and not hidden:
            self.text.append('\n'); self.main.append('\n')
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
        if tag in self.blocks:
            self.text.append('\n'); self.main.append('\n')

    def handle_data(self, data):
        if any(tag == 'title' for tag, _ in self.stack) and any(tag == 'head' for tag, _ in self.stack) and not self.stack[-1][1]:
            self.title.append(data)
            return
        if (self.stack and self.stack[-1][1]) or any(tag == 'head' for tag, _ in self.stack):
            return
        self.text.append(data)
        if any(tag in {'main', 'article'} for tag, _ in self.stack):
            self.main.append(data)

    def result(self):
        clean = lambda parts: '\n'.join(line for raw in ''.join(parts).splitlines() if (line := re.sub(r'\s+', ' ', raw).strip()))
        main = clean(self.main)
        return {'title': re.sub(r'\s+', ' ', ''.join(self.title)).strip()[:240],
                'content': (main if len(main) >= 80 else clean(self.text))[:MAX_TEXT], 'publishedAt': self.published}


class PageFetcher:
    def __init__(self, domains=DEFAULT_DOMAINS, transport=None, resolver=public_addresses):
        self.domains = domain_list(domains)
        self.transport = transport
        self.resolver = resolver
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
        # Connect to the checked IP, preserving the original TLS SNI/Host. A new
        # client per request prevents cross-host reuse of a pooled IP connection.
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
                # Do not apply another host's robots policy to the requested host.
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

    def fetch(self, url):
        url = permitted_url(url, self.domains)
        deadline = time.monotonic() + 15
        for _ in range(4):
            delay = self._robots(url, deadline) or 0
            if delay:
                host = urlsplit(url).hostname
                with self.pacing_lock:
                    clock = time.monotonic()
                    wait = max(0, self.next_request.get(host, clock + delay) - clock)
                    if clock + wait >= deadline:
                        raise failure('robots_delay', 'Thời gian chờ theo robots.txt vượt ngân sách tải trang 15 giây.')
                    self.next_request[host] = clock + wait + delay
                if wait:
                    time.sleep(wait)
            status, headers, body = self._get(url, deadline)
            if status in (301, 302, 303, 307, 308):
                url = permitted_url(urljoin(url, headers.get('location', '')), self.domains)
                continue
            if status != 200:
                raise failure('fetch_http', f'Trang nguồn không cho tải nội dung (HTTP {status}).')
            content_type = headers.get('content-type', '').lower()
            text = body.decode('utf-8', errors='replace')
            if 'text/html' in content_type:
                parser = ArticleHTML(); parser.feed(text)
                result = parser.result()
            elif 'text/plain' in content_type:
                result = {'title': urlsplit(url).hostname, 'content': text[:MAX_TEXT], 'publishedAt': None}
            else:
                raise failure('fetch_type', 'Chỉ hỗ trợ trang HTML hoặc văn bản công khai; chưa đọc PDF hoặc trang cần JavaScript.')
            if len(result['content'].strip()) < 80:
                raise failure('fetch_empty', 'Trang chưa có đủ văn bản để làm nguồn; không dùng snippet thay nội dung trang.')
            result['title'] = result['title'] or urlsplit(url).hostname
            return {**result, 'originalUrl': url, 'domain': urlsplit(url).hostname}
        raise failure('fetch_redirect', 'Trang chuyển hướng quá nhiều lần.')
