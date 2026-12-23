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
from backend.integrations.wordpress.connection import API, site_origin
from backend.integrations.wordpress.renderer import render, safe_url


class UncertainWrite(Exception):
    pass


_STYLE_ATTR_RE = re.compile(r'style="([^"]*)"', re.IGNORECASE)
_RAW_HTML = re.compile(r'(<!--.*?-->|<script\b[^>]*>.*?</script\s*>)', re.I | re.S)
_ENTITY = re.compile(r'&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]+);')
_STRUCTURAL_SPACE = re.compile(r'(</?(?:thead|tbody|tr|table)>)\s+(?=</?(?:thead|tbody|tr|table|th|td)\b)')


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

    # Normalize spellings, not markup. Never decode escaped delimiters into tags
    # and never normalize JSON-LD or comments as if their contents were HTML text.
    def normalize_entity(match):
        value = html.unescape(match[0])
        if len(value) != 1:
            return match[0]
        return html.escape(value) if value.isprintable() or value == '\xa0' else f'&#{ord(value)};'

    pieces = _RAW_HTML.split(text)
    for i in range(0, len(pieces), 2):
        part = _STRUCTURAL_SPACE.sub(r'\1', pieces[i])
        pieces[i] = _STYLE_ATTR_RE.sub(_norm_style, _ENTITY.sub(normalize_entity, part))
    return ''.join(pieces)


def metadata_id(value):
    if type(value) not in (str, int) or not re.fullmatch(r'[1-9][0-9]{0,14}', str(value)):
        return None
    return int(value)


def _term_ids(raw):
    if isinstance(raw, dict):
        raw = [item.get('ID') for item in raw.values() if isinstance(item, dict)]
    return {metadata_id(item) for item in raw} if isinstance(raw, list) else set()


def _metadata_mismatch(post, options):
    if 'image' in options:
        image = post.get('featured_media')
        if image is None and isinstance(post.get('post_thumbnail'), dict):
            image = post['post_thumbnail'].get('ID')
        if metadata_id(image) != options['image']['id']:
            return 'featured image'
    for field in ('categories', 'tags'):
        if field in options and _term_ids(post.get(field)) != {item['id'] for item in options[field]}:
            return field
    return None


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
        **{key: post[key] for key in ('featured_media', 'categories', 'tags') if key in post},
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

    def _request_wpcom(self, method, target, suffix, auth_header, body=None, write=False, *,
                       resource='posts', params=None):
        try:
            with httpx.Client(transport=self.connection.transport, timeout=20,
                              trust_env=False, follow_redirects=False) as client:
                path = f"/rest/v1.1/sites/{target['id']}/{resource}" + ('/' + suffix if suffix else '')
                response = client.request(method, API + path, headers={'Authorization': auth_header},
                                          data=body,
                                          params={'context': 'edit', **(params or {})})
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

    def _request_self_hosted(self, method, target, path_suffix, auth_header, *, params=None,
                             json_body=None, write=False, resource='posts'):
        hostname = urlsplit(target['url']).hostname or ''
        if self.connection.transport is None:
            try:
                public_addresses(hostname)
            except ProviderError as err:
                raise ApiError(403, err.message) from None
        url = target['url'] + '/wp-json/wp/v2/' + resource + path_suffix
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

    def _read_option(self, target, resource, identifier='', **params):
        mode, auth = self._credentials(target)
        try:
            if mode == 'self_hosted':
                return self._request_self_hosted('GET', target, '/' + identifier if identifier else '', auth,
                                                 resource=resource, params={'context': 'view', **params})
            return self._request_wpcom('GET', target, identifier, auth, resource=resource,
                                       params={'context': 'display', **params})
        except ApiError as error:
            raise ApiError(error.status, 'Không đọc được ảnh/chuyên mục/thẻ WordPress. Kiểm tra quyền và REST API.') from None

    def image_option(self, target, value):
        identifier = metadata_id(value)
        if identifier is None:
            raise ApiError(400, 'ID ảnh WordPress không hợp lệ.')
        row = self._read_option(target, 'media', str(identifier))
        if not isinstance(row, dict) or metadata_id(row.get('ID', row.get('id'))) != identifier:
            raise ApiError(409, 'Không tìm thấy ảnh trên website đã kết nối.')
        url = safe_url(row.get('URL', row.get('source_url')), https_only=True)
        alt = row.get('alt', row.get('alt_text'))
        if (not url or row.get('mime_type') not in {'image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/avif'}
                or not isinstance(alt, str) or not alt.strip()):
            raise ApiError(409, 'Chọn ảnh HTTPS có mô tả thay thế trong thư viện WordPress.')
        return {'id': identifier, 'url': url, 'alt': alt}

    def term_options(self, target, resource, *, page=1):
        mode, _ = self._credentials(target)
        params = {'per_page' if mode == 'self_hosted' else 'number': 100, 'page': page}
        rows = self._read_option(target, resource, **params)
        if isinstance(rows, dict):
            rows = rows.get(resource)
        if not isinstance(rows, list):
            raise ApiError(409, 'Website không cung cấp danh sách chuyên mục/thẻ.')
        return [{'id': identifier, 'name': row['name']} for row in rows if isinstance(row, dict)
                and (identifier := metadata_id(row.get('ID', row.get('id')))) is not None
                and isinstance(row.get('name'), str) and row['name'].strip()]

    def write(self, payload):
        target = payload['site']
        mode, auth_header = self._credentials(target)
        remote_id = payload.get('remoteId')
        options = payload.get('metadata', {})
        assignments = {field: [item['id'] for item in options[field]]
                       for field in ('categories', 'tags') if field in options}
        image = options.get('image')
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
                **assignments,
                **({'featured_media': image['id']} if image else {}),
            }
            suffix = '/' + str(remote_id) if remote_id else ''
            data = self._request_self_hosted('POST', target, suffix, auth_header, json_body=wp_body, write=True)
            return _normalize_wp_v2_post(data)
        suffix = str(remote_id) if remote_id else 'new'
        if payload['action'] == 'delete':
            suffix += '/delete'  # WordPress.com moves the post to trash.
            return self._request_wpcom('POST', target, suffix, auth_header, payload['body'], write=True)
        wp_body = {**payload['body'], 'publicize': 'false',
                   **{field: ','.join(map(str, ids)) for field, ids in assignments.items()},
                   **({'featured_image': str(image['id'])} if image else {})}
        return self._request_wpcom('POST', target, suffix, auth_header, wp_body, write=True)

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
                        and not payload.get('remoteId')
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
                if mismatch := _metadata_mismatch(post, payload.get('metadata', {})):
                    return None, mismatch
            return {'remoteId': remote_id, 'url': url, 'status': post['status'],
                    'slug': post.get('slug'), 'fingerprint': remote_fingerprint(post)}, None
        except (KeyError, ValueError, TypeError):
            return None, 'response'
