"""WordPress REST adapter supporting both WordPress.com OAuth and self-hosted WP REST v2.

No retries after a write. A timeout/5xx/invalid response is an uncertain result,
which must be reconciled by reading WordPress before any subsequent write.
"""
import html
import re
from urllib.parse import urlsplit

import httpx

from backend.api.errors import ApiError
from backend.agent.retrieval import digest
from backend.contracts.llm_contracts import ProviderError
from backend.domains.knowledge.research_fetch import public_addresses
from backend.domains.publishing.schema import script
from backend.integrations.wordpress.connection import API, site_origin


class UncertainWrite(Exception):
    pass


_WP_FONT = 'Times New Roman,Times,Georgia,serif'
_WP_WRAP_STYLE = (
    f'font-family:{_WP_FONT};font-size:18px;line-height:1.75;'
    'color:#2b241d;max-width:740px;margin:0 auto;text-align:left'
)
_WP_LEAD_STYLE = (
    f'font-family:{_WP_FONT};font-size:17px;font-style:italic;line-height:1.72;'
    'color:#4a3f35;margin:0 0 22px;padding:12px 16px;'
    'border-left:3px solid #9c4a2d;background-color:#faf6f0'
)
_WP_H2_STYLE = (
    f'font-family:{_WP_FONT};font-size:24px;font-weight:700;line-height:1.35;'
    'color:#1f1914;margin:28px 0 12px;padding-bottom:6px;border-bottom:1px solid #e6ddd0'
)
_WP_H3_STYLE = (
    f'font-family:{_WP_FONT};font-size:19px;font-weight:700;line-height:1.4;'
    'color:#2b241d;margin:20px 0 8px'
)
_WP_P_STYLE = f'font-family:{_WP_FONT};font-size:17px;line-height:1.78;color:#2b241d;margin:0 0 14px'
_WP_LIST_STYLE = (
    f'font-family:{_WP_FONT};font-size:17px;line-height:1.75;'
    'color:#2b241d;margin:0 0 16px;padding-left:24px'
)
_WP_LI_STYLE = 'margin:0 0 6px'
_WP_TABLE_STYLE = (
    f'width:100%;border-collapse:collapse;margin:18px 0 22px;'
    f'font-family:{_WP_FONT};font-size:15px;line-height:1.55;color:#2b241d'
)
_WP_TH_STYLE = (
    'text-align:left;padding:10px 12px;border:1px solid #d8cfc2;'
    'background-color:#f4ede3;font-weight:700;color:#1f1914'
)
_WP_TD_STYLE = 'text-align:left;padding:9px 12px;border:1px solid #e2dad0;vertical-align:top'
_WP_DISCLOSURE_STYLE = (
    f'font-family:{_WP_FONT};font-size:14px;font-style:italic;line-height:1.6;'
    'color:#6e6256;margin:28px 0 0;padding-top:14px;border-top:1px solid #e6ddd0'
)
_STYLE_ATTR_RE = re.compile(r'style="([^"]*)"', re.IGNORECASE)


def _norm_text(value):
    return ' '.join(str(value or '').split()).strip().casefold()


def _canonical_wp_html(raw):
    text = str(raw or '').replace('\r\n', '\n').replace('\r', '\n').strip()

    def _norm_style(match):
        declarations = []
        for item in html.unescape(match.group(1)).split(';'):
            if ':' not in item:
                continue
            prop, val = item.split(':', 1)
            prop = prop.strip().lower()
            val = re.sub(r'\s+', ' ', val.replace("'", '').replace('"', '')).strip()
            val = re.sub(r'\s*,\s*', ',', val)
            if prop and val:
                declarations.append(f'{prop}:{val}')
        return 'style="' + ';'.join(declarations) + '"'

    return _STYLE_ATTR_RE.sub(_norm_style, text)


def render(article, jsonld, *, embed_jsonld=True):
    esc = html.escape
    title_norm = _norm_text(article.get('title'))
    excerpt = str(article.get('excerpt') or '').strip()
    excerpt_norm = _norm_text(excerpt)
    parts = [f'<div style="{_WP_WRAP_STYLE}">']
    if excerpt:
        parts.append(f'<p style="{_WP_LEAD_STYLE}">' + esc(excerpt) + '</p>')
    for index, section in enumerate(article['content']):
        heading_text = str(section.get('heading') or '').strip()
        if heading_text and not (index == 0 and _norm_text(heading_text) == title_norm):
            heading = 'h3' if section.get('level') == 3 else 'h2'
            heading_style = _WP_H3_STYLE if heading == 'h3' else _WP_H2_STYLE
            parts.append(f'<{heading} style="{heading_style}">' + esc(heading_text) + f'</{heading}>')
        for p_index, value in enumerate(section.get('paragraphs', [])):
            if index == 0 and p_index == 0 and excerpt_norm and _norm_text(value) == excerpt_norm:
                continue
            parts.append(f'<p style="{_WP_P_STYLE}">' + esc(value) + '</p>')
        if section.get('list'):
            tag = 'ol' if section.get('format') == 'steps' else 'ul'
            items_html = ''.join(f'<li style="{_WP_LI_STYLE}">' + esc(v) + '</li>' for v in section['list'])
            parts.append(f'<{tag} style="{_WP_LIST_STYLE}">' + items_html + f'</{tag}>')
        if section.get('table'):
            rows = section['table']
            header = '<thead><tr>' + ''.join(f'<th style="{_WP_TH_STYLE}">' + esc(c) + '</th>' for c in rows[0]) + '</tr></thead>'
            body_rows = ''.join(
                '<tr>' + ''.join(f'<td style="{_WP_TD_STYLE}">' + esc(c) + '</td>' for c in row) + '</tr>'
                for row in rows[1:]
            )
            tbody = f'<tbody>{body_rows}</tbody>' if body_rows else ''
            parts.append(f'<table style="{_WP_TABLE_STYLE}">' + header + tbody + '</table>')
    parts.append(
        f'<p style="{_WP_DISCLOSURE_STYLE}">Nội dung có AI hỗ trợ, được người dùng kiểm duyệt.' +
        (' Dữ liệu mẫu; chưa gọi LLM.' if article.get('engine') != 'ai' else '') + '</p>'
    )
    parts.append('</div>')
    if embed_jsonld:
        parts.append(script(jsonld))
    return '\n'.join(parts)


def remote_fingerprint(post):
    return digest({key: post.get(key) for key in ('ID', 'status', 'modified', 'slug', 'title', 'content')})


def _v2_text(field):
    if isinstance(field, dict):
        if isinstance(field.get('raw'), str):
            return field['raw']
        if isinstance(field.get('rendered'), str):
            return field['rendered']
    return field if isinstance(field, str) else ''


def _normalize_wp_v2_post(post):
    if not isinstance(post, dict):
        raise ValueError('Invalid post')
    return {
        'ID': post.get('id'),
        'URL': post.get('link', ''),
        'status': post.get('status', ''),
        'modified': post.get('modified_gmt') or post.get('modified') or '',
        'slug': post.get('slug', ''),
        'title': _v2_text(post.get('title')),
        'content': _v2_text(post.get('content')),
    }


class WordPressPosts:
    def __init__(self, connection):
        self.connection = connection

    def target(self):
        connection = self.connection
        connection.ensure_loaded()
        with connection.lock:
            config, site, token = connection.config, connection._site, connection._token
            if config.allow_any_site:
                if not site or not token:
                    raise ApiError(503, 'Chưa kết nối website WordPress cho tòa soạn này.')
                return {'id': str(site['id']), 'url': site_origin(site['url'])}
            configured_id = str(config.publish_site_id)
            if not configured_id.isdecimal() or int(configured_id) <= 0 or not config.publish_site_url:
                raise ApiError(503, 'Cần cấu hình WORDPRESS_PUBLISH_SITE_ID và WORDPRESS_PUBLISH_SITE_URL.')
            origin = site_origin(config.publish_site_url)
            if not site or not token:
                if not config.configured:
                    raise ApiError(503, 'Cần cấu hình ứng dụng và callback WordPress.com trước khi kết nối.')
                raise ApiError(503, 'Cần kết nối lại WordPress sau khi khởi động backend.')
            if site.get('mode') == 'self_hosted':
                if site_origin(site['url']) != origin:
                    raise ApiError(403, 'Website đã kết nối không thuộc allowlist xuất bản.')
                return {'id': str(site['id']), 'url': origin}
            if site['id'] != configured_id or site_origin(site['url']) != origin:
                raise ApiError(403, 'Website đã kết nối không thuộc allowlist xuất bản.')
            return {'id': configured_id, 'url': origin}

    def _credentials(self, target):
        self.connection.ensure_loaded()
        with self.connection.lock:
            if self.target() != target:
                raise ApiError(409, 'Website đã thay đổi; cần quyết định xuất bản mới.')
            mode = (self.connection._site or {}).get('mode', 'wpcom')
            header = self.connection.auth_header()
            if not header:
                raise ApiError(503, 'Cần kết nối lại WordPress trước khi gửi thao tác.')
            return mode, header

    def _request_wpcom(self, method, target, suffix, auth_header, body=None, write=False):
        try:
            with httpx.Client(transport=self.connection.transport, timeout=20,
                              trust_env=False, follow_redirects=False) as client:
                response = client.request(method, API + f"/rest/v1.1/sites/{target['id']}/posts/{suffix}",
                                          headers={'Authorization': auth_header},
                                          data=body, params={'context': 'edit'})
                if method == 'GET' and response.status_code == 404:
                    return None
                if response.status_code >= 500:
                    raise UncertainWrite('WordPress chưa xác nhận kết quả. Cần đối soát.') if write else ApiError(502, 'Không đọc được WordPress.')
                if not 200 <= response.status_code < 300:
                    raise ApiError(502, 'WordPress từ chối thao tác; không trả thông tin nội bộ/secret.')
                result = response.json()
                if not isinstance(result, dict):
                    raise ValueError('Invalid post')
                return result
        except (httpx.HTTPError, ValueError, TypeError):
            if write:
                raise UncertainWrite('Mất xác nhận sau khi gửi. Cần đối soát; không tự gửi lại.') from None
            raise ApiError(502, 'Không đọc được trạng thái WordPress; hãy thử đối soát lại.') from None

    def _request_self_hosted(self, method, target, path_suffix, auth_header, *, params=None, json_body=None, write=False):
        hostname = urlsplit(target['url']).hostname or ''
        if self.connection.transport is None:
            try:
                public_addresses(hostname)
            except ProviderError as err:
                raise ApiError(403, err.message) from None
        url = target['url'] + '/wp-json/wp/v2/posts' + path_suffix
        query = {'context': 'edit', **(params or {})}
        try:
            with httpx.Client(transport=self.connection.transport, timeout=20,
                              trust_env=False, follow_redirects=False) as client:
                response = client.request(method, url,
                                          headers={'Authorization': auth_header, 'Accept': 'application/json'},
                                          params=query, json=json_body)
                if method == 'GET' and response.status_code == 404:
                    return None
                if response.status_code >= 500:
                    raise UncertainWrite('WordPress chưa xác nhận kết quả. Cần đối soát.') if write else ApiError(502, 'Không đọc được WordPress.')
                if not 200 <= response.status_code < 300:
                    raise ApiError(502, 'WordPress từ chối thao tác; kiểm tra lại quyền tài khoản hoặc cài đặt REST API.')
                return response.json()
        except (httpx.HTTPError, ValueError, TypeError):
            if write:
                raise UncertainWrite('Mất xác nhận sau khi gửi. Cần đối soát; không tự gửi lại.') from None
            raise ApiError(502, 'Không đọc được trạng thái WordPress; hãy thử đối soát lại.') from None

    def read(self, target, post_id=None, slug=None):
        mode, auth_header = self._credentials(target)
        if post_id is not None:
            if not re.fullmatch(r'[1-9][0-9]*', str(post_id)):
                raise ApiError(400, 'remoteId không hợp lệ.')
            if mode == 'self_hosted':
                data = self._request_self_hosted('GET', target, '/' + str(post_id), auth_header)
                return _normalize_wp_v2_post(data) if data is not None else None
            return self._request_wpcom('GET', target, str(post_id), auth_header)
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,100}', slug):
            raise ApiError(400, 'Slug không hợp lệ.')
        if mode == 'self_hosted':
            rows = self._request_self_hosted('GET', target, '', auth_header, params={'slug': slug, 'status': 'any'})
            if not isinstance(rows, list):
                return None
            match = next((row for row in rows if isinstance(row, dict) and row.get('slug') == slug), None)
            return _normalize_wp_v2_post(match) if match is not None else None
        return self._request_wpcom('GET', target, 'slug:' + slug, auth_header)

    def write(self, payload):
        target = payload['site']
        mode, auth_header = self._credentials(target)
        remote_id = payload.get('remoteId')
        if mode == 'self_hosted':
            if payload['action'] == 'delete':
                data = self._request_self_hosted('DELETE', target, '/' + str(remote_id), auth_header, write=True)
                return _normalize_wp_v2_post(data)
            body = payload['body']
            wp_body = {
                'title': body['title'],
                'content': body['content'],
                'excerpt': body.get('excerpt', ''),
                'status': body['status'],
                'slug': body['slug'],
            }
            suffix = '/' + str(remote_id) if remote_id else ''
            data = self._request_self_hosted('POST', target, suffix, auth_header, json_body=wp_body, write=True)
            return _normalize_wp_v2_post(data)
        suffix = str(remote_id) if remote_id else 'new'
        if payload['action'] == 'delete':
            suffix += '/delete'  # WordPress.com moves the post to trash.
        return self._request_wpcom('POST', target, suffix, auth_header, payload['body'], write=True)

    def verify_result(self, post, payload):
        """Return (result, mismatched field). Never return remote content in diagnostics."""
        if post is None:
            return None, 'post'
        try:
            remote_id = str(post.get('ID', ''))
            if (not re.fullmatch(r'[1-9][0-9]*', remote_id)
                    or (payload.get('remoteId') and remote_id != payload['remoteId'])):
                return None, 'ID'
            url = post.get('URL')
            if not isinstance(url, str):
                return None, 'URL'
            parsed = urlsplit(url)
            if (parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443)
                    or 'https://' + (parsed.hostname or '').lower() != payload['site']['url']):
                return None, 'URL'
            if post.get('status') != payload['desiredStatus']:
                return None, 'status'
            if payload['action'] != 'delete':
                body = payload['body']
                actual_slug = post.get('slug')
                expected_slug = body['slug']
                slug_ok = (
                    actual_slug == expected_slug
                    or (
                        payload['action'] != 'slug'
                        and isinstance(actual_slug, str)
                        and bool(re.fullmatch(re.escape(expected_slug) + r'-[2-9][0-9]*', actual_slug))
                    )
                )
                if not slug_ok:
                    return None, 'slug'
                content = post.get('content')
                if not isinstance(content, str):
                    return None, 'content'
                if payload['marker'] not in content:
                    return None, 'marker'
                if payload.get('jsonldEmbedded', True) and 'application/ld+json' not in content:
                    return None, 'markup'
                if _canonical_wp_html(content) != _canonical_wp_html(body['content']):
                    return None, 'content'
                title = post.get('title')
                if not isinstance(title, str) or html.unescape(title) != html.unescape(body['title']):
                    return None, 'title'
            return {'remoteId': remote_id, 'url': url, 'status': post['status'],
                    'slug': post.get('slug'), 'fingerprint': remote_fingerprint(post)}, None
        except (KeyError, ValueError, TypeError):
            return None, 'response'
