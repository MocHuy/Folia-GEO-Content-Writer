"""Newsroom discovery candidates and evidence-backed decisions in workspace JSONB.

Discovery search never authorizes research. Only a reviewed assessment can do so.
"""
import copy
import json
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import httpx

from backend.agent.content import now
from backend.api.errors import ApiError
from backend.provider import ProviderError
from .research_fetch import PageFetcher, permitted_url, public_addresses, domain_list
from .source_retrieval import POLICY

TOPICS = 'sức_khỏe công_nghệ tài_chính giáo_dục khoa_học kinh_doanh nông_nghiệp môi_trường pháp_luật lối_sống giải_trí ẩm_thực du_lịch làm_đẹp_thời_trang thể_thao trò_chơi_điện_tử tin_tức_chính_trị việc_làm_sự_nghiệp tình_cảm_gia_đình nhà_cửa_làm_vườn ô_tô_xe_máy văn_hóa_lịch_sử thú_cưng_động_vật tôn_giáo_tâm_linh khác'.split()
TYPES = ['government', 'industry_organization', 'news_media', 'technical_documentation', 'blog', 'forum', 'unknown']
TIERS = dict(government='A', industry_organization='A', news_media='B', technical_documentation='B', blog='C', forum='C')


def normalize_url(value):
    try:
        if not isinstance(value, str) or len(value) > 2000:
            raise ValueError()
        if '\\' in value or any(ord(c) < 32 for c in value):
            raise ValueError()
        parts = urlsplit(value.strip())
        host = (parts.hostname or '').encode('idna').decode('ascii').lower().rstrip('.')
        domain_list([host])
        if parts.username or parts.password or parts.port not in (None, 443) or not host:
            raise ValueError()
        return permitted_url(urlunsplit((parts.scheme, host, parts.path, parts.query, '')), [host])
    except (ValueError, UnicodeError, AttributeError):
        raise ProviderError('blocked_url', 'URL HTTPS không hợp lệ.') from None


class SafeBrowsing:
    def __init__(self, key='', transport=None):
        self.key, self.transport = key, transport

    def check(self, url):
        if not self.key:
            raise ProviderError('safety_unconfigured', 'Chưa cấu hình GOOGLE_SAFE_BROWSING_API_KEY.')
        try:
            with httpx.Client(transport=self.transport, timeout=10, trust_env=False) as client:
                response = client.post('https://safebrowsing.googleapis.com/v4/threatMatches:find',
                    params={'key': self.key}, json={'client': {'clientId': 'folia', 'clientVersion': '1.0'},
                    'threatInfo': {'threatTypes': ['MALWARE', 'SOCIAL_ENGINEERING', 'UNWANTED_SOFTWARE'],
                    'platformTypes': ['ANY_PLATFORM'], 'threatEntryTypes': ['URL'], 'threatEntries': [{'url': url}]}})
            if response.status_code != 200:
                raise ProviderError('safety_unavailable', 'Không hoàn tất kiểm tra Safe Browsing.', response.status_code)
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get('matches', []), list):
                raise ValueError()
            if any(not isinstance(m, dict) or not isinstance(m.get('threatType'), str)
                   or not isinstance(m.get('threat'), dict) or not m['threat'].get('url') for m in data.get('matches', [])):
                raise ValueError()
            return {'url': url, 'checkedAt': now(), 'matches': data.get('matches', []), 'provider': 'Google Safe Browsing'}
        except (httpx.HTTPError, ValueError) as error:
            if isinstance(error, ProviderError):
                raise
            raise ProviderError('safety_unavailable', 'Không hoàn tất kiểm tra Safe Browsing.') from None


class DiscoveryService:
    def __init__(self, store, research, client):
        self.store, self.research, self.client = store, research, client
        self.safety = getattr(research, 'safety', None) or SafeBrowsing()

    def view(self):
        with self.store.lock:
            result = copy.deepcopy({key: self.store.state.get(key, []) for key in ('discoveryCandidates', 'domainAssessments', 'sourceDomains')})
            counts = {}
            for article in self.store.state.get('articles', []):
                for citation in article.get('citations', []):
                    sid = citation.get('sourceId')
                    source = next((s for s in article.get('evidenceSources', []) if s['id'] == sid), None)
                    if not source or citation.get('chunkId') not in {c['id'] for c in source.get('chunks', [])}:
                        continue
                    entry = counts.setdefault(sid, {'sourceId': sid, 'articleIds': set(), 'citationLocations': set()})
                    entry['articleIds'].add(article['id'])
                    entry['citationLocations'].add((article['id'], citation.get('location')))
            result['usage'] = [{'sourceId': sid, 'articleCount': len(c['articleIds']), 'citationCount': len(c['citationLocations'])}
                               for sid, c in counts.items()]
            return result

    def search(self, query):
        if not isinstance(query, str) or not 3 <= len(query.strip()) <= 300:
            raise ApiError(400, 'Từ khóa phải dài 3-300 ký tự.')
        if not self.research.key:
            raise ProviderError('search_unconfigured', 'Chưa cấu hình Tavily.')
        try:
            with httpx.Client(transport=self.research.transport, timeout=15, trust_env=False) as client:
                response = client.post('https://api.tavily.com/search',
                    headers={'Authorization': 'Bearer ' + self.research.key},
                    json={'query': query, 'max_results': 10, 'include_answer': False, 'include_raw_content': False})
            if response.status_code != 200:
                raise ProviderError('search_http', 'Không tìm kiếm được ứng viên nguồn.', response.status_code)
            results = response.json()['results']
            if not isinstance(results, list):
                raise ValueError()
        except (httpx.HTTPError, ValueError, KeyError):
            raise ProviderError('search_response', 'Không nhận được kết quả tìm kiếm hợp lệ.') from None
        candidates = []
        for result in results[:10]:
            try:
                url = normalize_url(result.get('url'))
            except (ProviderError, AttributeError):
                continue
            candidates.append({'id': str(uuid4()), 'url': url, 'domain': urlsplit(url).hostname,
                'title': str(result.get('title', ''))[:300], 'excerpt': str(result.get('content', ''))[:1800],
                'query': query, 'discoveredAt': now(), 'evidenceKind': 'search_snippet'})
        with self.store.atomic_change():
            self.store.state.setdefault('discoveryCandidates', []).extend(candidates)
        return {'candidates': candidates}

    def assess(self, value, reassess=False, terms_url=None):
        url = normalize_url(value)
        host = urlsplit(url).hostname
        with self.store.lock:
            previous = next((d for d in self.store.state.get('sourceDomains', []) if d['domain'] == host), None)
            if previous and not reassess:
                return {'decision': copy.deepcopy(previous), 'reused': True}
        attempt = {'id': str(uuid4()), 'domain': host, 'url': url, 'checkedAt': now(),
                   'outcome': 'incomplete', 'checks': {}, 'evidence': [], 'organization': None,
                   'sourceType': None, 'trustTier': None, 'categories': []}
        try:
            attempt['stage'] = 'security'
            public_addresses(host)
            check = self.safety.check(url)
            attempt['checks']['safeBrowsing'] = check
            if check['matches']:
                # A matched path is not proof that every path on this host is malicious.
                attempt.update(outcome='unsafe_url', reason='Safe Browsing phát hiện URL nguy hiểm.')
                if urlsplit(url).path in ('', '/') and not urlsplit(url).query:
                    attempt['domainProhibition'] = True
                return self._save(attempt)
            fetcher = PageFetcher([host], transport=self.research.transport)
            fetcher.before_get = lambda target: self.check_url(target)
            fetcher.save_raw_html = self.research.fetcher.save_raw_html
            attempt['stage'] = 'crawl'
            page = fetcher.fetch(url)
            attempt['checks']['crawl'] = {'url': url, 'allowed': True, 'checkedAt': now()}
            attempt['evidence'].append({'id': 'page', 'url': page['originalUrl'], 'excerpt': page['content'][:6000], 'kind': 'fetched_content'})
            attempt['stage'] = 'evidence'
            independent = self.search(host + ' organization about publisher')
            for item in independent['candidates']:
                attempt['evidence'].append({'id': item['id'], 'url': item['url'], 'excerpt': item['excerpt'], 'kind': 'search_snippet'})
            # Actual About/Terms links, not guessed paths. All use the same network boundary.
            links = fetcher.discover_links(url, limit=40)
            if terms_url:
                terms_url = permitted_url(normalize_url(terms_url), [host])
                links.insert(0, terms_url)
            for link in [x for x in links if x == terms_url or any(term in urlsplit(x).path.lower() for term in ('about', 'gioi-thieu', 'terms', 'dieu-khoan'))][:4]:
                try:
                    extra = fetcher.fetch(link)
                    attempt['evidence'].append({'id': str(uuid4()), 'url': link, 'excerpt': extra['content'][:6000], 'kind': 'fetched_content',
                        'purpose': 'usage_terms' if link == terms_url or any(t in link for t in ('terms', 'dieu-khoan')) else 'about'})
                except ProviderError as error:
                    attempt.setdefault('evidenceErrors', []).append({'url': link, 'code': error.code})
            attempt['stage'] = 'usage'
            if not self.client:
                raise ProviderError('llm_unconfigured', 'Chưa cấu hình LLM.')
            terms = [e for e in attempt['evidence'] if e.get('purpose') == 'usage_terms']
            if not terms:
                raise ProviderError('usage_unconfirmed', 'Chưa tìm được điều khoản sử dụng. Bổ sung URL điều khoản rồi đánh giá lại.')
            usage = self.client.json(system=POLICY + ' Read only explicit crawl/storage/research-use restrictions in the supplied terms. '
                'Return allowed only if the intended retrieval and storage for research are explicitly permitted. '
                'Return prohibited only for an explicit prohibition, and domain scope only if it covers the whole website. '
                'Ambiguous or missing permission is unknown. Quote verbatim evidence, never invent permission. This is a proposal for human review.',
                user=json.dumps(terms, ensure_ascii=False), name='source_usage', maxTokens=900,
                schema={'type': 'object', 'additionalProperties': False, 'required': ['outcome', 'scope', 'evidenceId', 'quote'],
                    'properties': {'outcome': {'enum': ['allowed', 'prohibited', 'unknown']}, 'scope': {'enum': ['url', 'domain', 'unknown']},
                        'evidenceId': {'enum': [e['id'] for e in terms]}, 'quote': {'type': 'string'}}})['data']
            selected = next((e for e in terms if e['id'] == usage['evidenceId']), None)
            if usage['outcome'] != 'unknown' and (not selected or not usage['quote'] or usage['quote'] not in selected['excerpt']):
                raise ProviderError('invalid_output', 'Kết luận quyền sử dụng thiếu trích đoạn hợp lệ.')
            attempt['checks']['usage'] = usage
            if usage['outcome'] == 'prohibited':
                attempt.update(outcome='prohibited', reason='Điều khoản được thu thập cấm việc sử dụng này.',
                               domainProhibition=usage['scope'] == 'domain')
                return self._save(attempt)
            if usage['outcome'] != 'allowed':
                raise ProviderError('usage_unconfirmed', 'Chưa xác nhận được quyền thu thập và lưu nội dung từ điều khoản.')
            attempt['stage'] = 'classification'
            evidence_ids = [e['id'] for e in attempt['evidence']]
            refs = {'type': 'array', 'items': {'type': 'string', 'enum': evidence_ids}, 'uniqueItems': True}
            identity = self.client.json(system=POLICY + ' Identify the publishing organization and source type only from supplied evidence. '
                'Organization is the entity responsible for publishing. Use null and unknown when insufficient. '
                'Government means public agencies; industry_organization means industry associations. '
                'Every non-unknown assertion requires evidenceIds. Do not assign trust or policy.',
                user=json.dumps(attempt['evidence'], ensure_ascii=False), name='source_identity', maxTokens=900,
                schema={'type': 'object', 'additionalProperties': False, 'required': ['organization', 'sourceType', 'evidenceIds'],
                'properties': {'organization': {'type': ['string', 'null']}, 'sourceType': {'enum': TYPES}, 'evidenceIds': refs}})['data']
            if (identity['organization'] or identity['sourceType'] != 'unknown') and not identity['evidenceIds']:
                raise ProviderError('invalid_output', 'Nhận diện nguồn thiếu bằng chứng.')
            categories = self.client.json(system=POLICY + ' Classify representative page content into supported topics. '
                'Return multiple supported labels with evidenceIds. Use khác only when no specific label applies. Never infer topics from the domain name alone.',
                user=json.dumps(attempt['evidence'], ensure_ascii=False), name='source_topics', maxTokens=900,
                schema={'type': 'object', 'additionalProperties': False, 'required': ['categories', 'evidenceIds'], 'properties': {
                    'categories': {'type': 'array', 'minItems': 1, 'uniqueItems': True, 'items': {'enum': TOPICS}}, 'evidenceIds': refs}})['data']
            if not categories['evidenceIds']:
                raise ProviderError('invalid_output', 'Phân loại chủ đề thiếu bằng chứng.')
            attempt.update(identity, categories=categories['categories'], categoryEvidenceIds=categories['evidenceIds'],
                           trustTier=TIERS.get(identity['sourceType']), outcome='review_required', stage='usage_review')
        except ProviderError as error:
            attempt.update(errorCode=error.code, reason=str(error))
            if error.code == 'robots_domain_blocked':
                attempt.update(domainProhibition=True, outcome='prohibited')
        return self._save(attempt)

    def _save(self, attempt):
        with self.store.atomic_change():
            self.store.state.setdefault('domainAssessments', []).append(attempt)
            if attempt.get('domainProhibition'):
                previous = next((d for d in self.store.state.get('sourceDomains', []) if d['domain'] == attempt['domain']), {})
                record = {k: copy.deepcopy(attempt[k]) for k in ('domain', 'checks', 'evidence', 'checkedAt')}
                record.update({k: previous[k] for k in ('registeredAt', 'archivedAt') if k in previous})
                if not previous:
                    record['registeredAt'] = now()
                record.update(newsroomId=getattr(self.store, 'newsroom_id', 'default'), assessmentId=attempt['id'],
                    policyStatus='blocklist', organization=None, sourceType=None, trustTier=None, categories=[],
                    decisionReason=attempt['reason'], decidedAt=now(), actor='source-discovery')
                self.store.state['sourceDomains'] = [d for d in self.store.state.get('sourceDomains', []) if d['domain'] != record['domain']] + [record]
                self.store.state.setdefault('domainDecisionHistory', []).append(copy.deepcopy(record))
                from .source_management import warning, memberships
                for article in self.store.state['articles']:
                    if any(m.get('domain') == record['domain'] for m in memberships(article)):
                        warning(article, record['domain'], record['decisionReason'])
        return {'assessment': attempt}

    def check_url(self, url):
        result = self.safety.check(url)
        if result['matches']:
            raise ProviderError('unsafe_url', 'Safe Browsing phát hiện URL nguy hiểm.')
        return result

    def decide(self, body, user):
        if not user or not user.get('newsroomId') or user.get('newsroomRole', user.get('role')) not in ('owner', 'editor_in_chief'):
            raise ApiError(403, 'Chỉ chủ tòa soạn và biên tập trưởng được duyệt nguồn.')
        status, reason = body.get('policyStatus'), str(body.get('reason', '')).strip()
        if status not in ('allowlist', 'blocklist') or not reason:
            raise ApiError(400, 'Cần quyết định và lý do xét duyệt.')
        with self.store.atomic_change():
            attempt = next((a for a in self.store.state.get('domainAssessments', []) if a['id'] == body.get('assessmentId')), None)
            if not attempt:
                raise ApiError(404, 'Không tìm thấy lần đánh giá.')
            latest = next(a for a in reversed(self.store.state['domainAssessments']) if a['domain'] == attempt['domain'])
            if latest['id'] != attempt['id']:
                raise ApiError(409, 'Đã có lần đánh giá mới hơn.')
            usage = body.get('usageEvidence') or {}
            if status == 'allowlist':
                if attempt['outcome'] != 'review_required':
                    raise ApiError(409, 'Kiểm tra chưa hoàn tất hoặc URL không an toàn.')
                checked = datetime.fromisoformat(attempt['checkedAt'].replace('Z', '+00:00'))
                if (datetime.now(timezone.utc) - checked).total_seconds() > 1800:
                    raise ApiError(409, 'Kết quả kiểm tra đã quá 30 phút; đánh giá lại trước khi duyệt.')
                evidence = next((e for e in attempt['evidence'] if e['id'] == usage.get('evidenceId') and e.get('purpose') == 'usage_terms'), None)
                if not evidence or not usage.get('quote') or usage['quote'] not in evidence['excerpt']:
                    raise ApiError(400, 'Cần trích đoạn điều kiện sử dụng từ nội dung đã thu thập.')
            record = {k: copy.deepcopy(attempt[k]) for k in ('domain', 'organization', 'sourceType', 'trustTier', 'categories', 'checks', 'evidence', 'checkedAt')}
            previous = next((d for d in self.store.state.get('sourceDomains', []) if d['domain'] == attempt['domain']), {})
            if status == 'allowlist' and previous.get('archivedAt'):
                raise ApiError(409, 'Khôi phục tên miền trong danh sách trước khi xét duyệt cho phép.')
            record.update({k: previous[k] for k in ('registeredAt', 'archivedAt') if k in previous})
            if not previous:
                record['registeredAt'] = now()
            if previous:
                from .source_management import SourceManagement
                impact = SourceManagement(self.store).impact(attempt['domain'])
                if body.get('impactToken') != impact['token']:
                    raise ApiError(409, 'Xem lại các bài bị ảnh hưởng trước khi thay đổi quyền truy cập.')
            record.update(newsroomId=user['newsroomId'], assessmentId=attempt['id'], policyStatus=status,
                          decisionReason=reason, decidedAt=now(), actor=user['username'], usageEvidence=usage)
            self.store.state['sourceDomains'] = [d for d in self.store.state.get('sourceDomains', []) if d['domain'] != record['domain']] + [record]
            self.store.state.setdefault('domainDecisionHistory', []).append(copy.deepcopy(record))
            from .source_management import warning, memberships
            for article in self.store.state['articles']:
                if any(m.get('domain') == record['domain'] for m in memberships(article)):
                    warning(article, record['domain'], reason)
        return {'decision': record}
