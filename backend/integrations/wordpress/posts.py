"""WordPress.com REST adapter; target is pinned to an explicitly configured site.

No retries after a write. A timeout/5xx/invalid response is an uncertain result,
which must be reconciled by reading WordPress before any subsequent write.
"""
import html
import re
from urllib.parse import urlsplit

import httpx

from backend.api.errors import ApiError
from backend.agent.retrieval import digest
from backend.domains.publishing.schema import script
from backend.integrations.wordpress.connection import API, site_origin


class UncertainWrite(Exception):
    pass


def render(article, jsonld, *, embed_jsonld=True):
    esc = html.escape
    parts = ['<p>' + esc(article.get('excerpt', '')) + '</p>']
    for section in article['content']:
        heading = 'h3' if section.get('level') == 3 else 'h2'
        parts.append('<' + heading + '>' + esc(section['heading']) + '</' + heading + '>')
        parts += ['<p>' + esc(value) + '</p>' for value in section.get('paragraphs', [])]
        if section.get('list'):
            tag = 'ol' if section.get('format') == 'steps' else 'ul'
            parts.append('<' + tag + '>' + ''.join('<li>' + esc(v) + '</li>' for v in section['list']) + '</' + tag + '>')
        if section.get('table'):
            parts.append('<table>' + ''.join('<tr>' + ''.join('<td>' + esc(c) + '</td>' for c in row) + '</tr>' for row in section['table']) + '</table>')
    parts.append('<p>Nội dung có AI hỗ trợ, được người dùng kiểm duyệt.' +
                 (' Dữ liệu mẫu; chưa gọi LLM.' if article.get('engine') != 'ai' else '') + '</p>')
    if embed_jsonld:
        parts.append(script(jsonld))
    return '\n'.join(parts)


def remote_fingerprint(post):
    return digest({key: post.get(key) for key in ('ID', 'status', 'modified', 'slug', 'title', 'content')})


class WordPressPosts:
    def __init__(self, connection):
        self.connection = connection

    def target(self):
        connection = self.connection
        with connection.lock:
            config, site, token = connection.config, connection._site, connection._token
            configured_id = str(config.publish_site_id)
            if not configured_id.isdecimal() or int(configured_id) <= 0 or not config.publish_site_url:
                raise ApiError(503, 'Cần cấu hình WORDPRESS_PUBLISH_SITE_ID và WORDPRESS_PUBLISH_SITE_URL.')
            origin = site_origin(config.publish_site_url)
            if not site or not token:
                if not config.configured:
                    raise ApiError(503, 'Cần cấu hình ứng dụng và callback WordPress.com trước khi kết nối.')
                raise ApiError(503, 'Cần kết nối lại WordPress sau khi khởi động backend.')
            if site['id'] != configured_id or site_origin(site['url']) != origin:
                raise ApiError(403, 'Website đã kết nối không thuộc allowlist xuất bản.')
            return {'id': configured_id, 'url': origin}

    def _request(self, method, target, suffix, body=None, write=False):
        # Hold the connection lock only while copying credentials, never over I/O.
        with self.connection.lock:
            if self.target() != target:
                raise ApiError(409, 'Website đã thay đổi; cần quyết định xuất bản mới.')
            token = self.connection._token
        try:
            with httpx.Client(transport=self.connection.transport, timeout=20,
                              trust_env=False, follow_redirects=False) as client:
                response = client.request(method, API + f"/rest/v1.1/sites/{target['id']}/posts/{suffix}",
                                          headers={'Authorization': 'Bearer ' + token},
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

    def read(self, target, post_id=None, slug=None):
        if post_id is not None:
            if not re.fullmatch(r'[1-9][0-9]*', str(post_id)):
                raise ApiError(400, 'remoteId không hợp lệ.')
            suffix = str(post_id)
        else:
            if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,100}', slug):
                raise ApiError(400, 'Slug không hợp lệ.')
            suffix = 'slug:' + slug
        return self._request('GET', target, suffix)

    def write(self, payload):
        remote_id = payload.get('remoteId')
        suffix = str(remote_id) if remote_id else 'new'
        if payload['action'] == 'delete':
            suffix += '/delete'  # WordPress.com moves the post to trash.
        return self._request('POST', payload['site'], suffix, payload['body'], write=True)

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
                if post.get('slug') != body['slug']:
                    return None, 'slug'
                content = post.get('content')
                if not isinstance(content, str):
                    return None, 'content'
                if payload['marker'] not in content:
                    return None, 'marker'
                if payload.get('jsonldEmbedded', True) and 'application/ld+json' not in content:
                    return None, 'markup'
                if content.strip() != body['content'].strip():
                    return None, 'content'
                title = post.get('title')
                if not isinstance(title, str) or html.unescape(title) != html.unescape(body['title']):
                    return None, 'title'
            return {'remoteId': remote_id, 'url': url, 'status': post['status'],
                    'slug': post.get('slug'), 'fingerprint': remote_fingerprint(post)}, None
        except (KeyError, ValueError, TypeError):
            return None, 'response'
