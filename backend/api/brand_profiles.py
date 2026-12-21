"""N5 persistence/HTTP adapter for the pinned N2 B01/B02 contracts.

Analysis saves a candidate, never activates a brand. Activation is a separate
admin decision with optimistic concurrency and no network I/O.
"""
import copy
import re

from fastapi.responses import JSONResponse

from backend.agent.content import invalidate
from backend.agent.retrieval import digest
from backend.api.errors import ApiError
from backend.domains.brand.brand_brief import BriefAnalysisError, validate_brief
from backend.domains.brand.brief_analysis import analyze_brief_two_step
from backend.domains.brand.profile_edit import edit_profile
from backend.domains.brand.workspace_profile import workspace_profile
from backend.domains.brand.website_enrichment import (EXCERPTS, MAX_WEBSITE_PAGES, apply_website,
                                               carry_website_sources, discover_website, read_website, suggest_website)
from backend.contracts.llm_contracts import ProviderError, validate
from backend.domains.brand import (
    BrandDomainError, REQUIRED_BRAND_FIELDS, sanitize_incoming_profile,
    evaluate_brand_projection, missing_writer_fields,
)

ID = r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}'
REQUIRED = REQUIRED_BRAND_FIELDS  # Compatibility export; domain owns the rules.


def version_number(value, allow_zero=False):
    if type(value) is not int or value < (0 if allow_zero else 1):
        raise ApiError(400, 'Version phải là số nguyên hợp lệ.')
    return value


def profile_source(profile):
    """A newsroom shows two profiles: the one typed for the newsroom and the latest one read from a brief."""
    return 'brief' if any(source['kind'] == 'brief' for source in profile['sources']) else 'newsroom'


def checked_profile(value):
    """Compatibility HTTP boundary: map domain validation to the existing 400."""
    try:
        return sanitize_incoming_profile(value)
    except BrandDomainError as error:
        raise ApiError(400, error.message) from None


def projection(record):
    """Compatibility entry point for the domain's lossless workspace view."""
    brand, blockers = evaluate_brand_projection(record)
    snapshot = (record.get('analysis') or {}).get('workspaceBrand')
    if snapshot is not None:
        # A snapshot reuses existing product details and publishing metadata.
        brand = {**copy.deepcopy(snapshot), **brand, 'products': copy.deepcopy(snapshot.get('products', [])),
                 'approvedClaims': copy.deepcopy(snapshot.get('approvedClaims', []))}
    return brand, blockers


class BrandProfilesAPI:
    def __init__(self, store, client=None):
        self.store, self.repo, self.client = store, store.n5, client
        if store.state.get('brandProfileRef'):
            from backend.domains.knowledge.brand_knowledge import sync_brand_knowledge
            with store.atomic_change():
                sync_brand_knowledge(store.state, getattr(store, 'newsroom_id', 'default'))

    @staticmethod
    def handles(path):
        return path == 'brand-profiles' or path.startswith('brand-profiles/')

    @staticmethod
    def admin(user):
        if not user or user.get('role') not in ('admin', 'owner'):
            raise ApiError(403, 'Chỉ admin được phân tích/lưu/kích hoạt hồ sơ thương hiệu.')

    def newest_version(self, profile):
        """Last stored version number; 409 when `profile` is no longer the current one of its source.

        Both sources share one version sequence, so saving one never overwrites the other."""
        versions = [record['profile'] for record in self.repo.brand_versions(profile['id'])]
        own = [item for item in versions if profile_source(item) == profile_source(profile)]
        if not own or own[-1]['version'] != profile['version']:
            raise ApiError(409, 'Hồ sơ đã đổi phiên bản. Hãy mở bản mới nhất.')
        return versions[-1]['version']

    def dispatch(self, path, method, body, user):
        if method != 'GET':
            self.admin(user)
        if path == 'brand-profiles/from-workspace':
            with self.store.lock:
                brand = copy.deepcopy(self.store.state['brand'])
                brand_hash = digest(brand)
                if method == 'GET':
                    return {'brand': brand, 'brandHash': brand_hash}
                if method != 'POST':
                    raise ApiError(405, 'Phương thức không hỗ trợ.')
                if not {'expectedBrandHash', 'personas'} <= set(body) or set(body) - {'expectedBrandHash', 'personas', 'competitors', 'topics', 'suggested'}:
                    raise ApiError(400, 'Cần expectedBrandHash và danh sách chân dung.')
                if body['expectedBrandHash'] != brand_hash or self.repo.brand_versions():
                    raise ApiError(409, 'Hồ sơ tòa soạn đã đổi. Hãy tải lại trước khi lưu.')
                from backend.api.errors import text
                personas = body['personas']
                if not isinstance(personas, list) or not 1 <= len(personas) <= 20:
                    raise ApiError(400, 'Cần từ 1 đến 20 chân dung khách hàng.')
                if any(not isinstance(row, dict) or set(row) != {'name', 'need'} for row in personas):
                    raise ApiError(400, 'Mỗi chân dung cần tên hoặc nhãn và nhu cầu.')
                brand['personas'] = [dict(name=text(row['name'], 'Tên hoặc nhãn chân dung', 1, 200),
                                           need=text(row['need'], 'Nhu cầu', 1, 2000)) for row in personas]
                if 'competitors' in body:
                    raw_competitors = body['competitors']
                    if not isinstance(raw_competitors, list) or len(raw_competitors) > 20:
                        raise ApiError(400, 'Danh sách đối thủ cần từ 0 đến 20 mục.')
                    parsed_competitors = []
                    for row in raw_competitors:
                        if isinstance(row, str):
                            c_name = text(row, 'Tên đối thủ', 1, 120)
                            c_aliases = []
                        elif isinstance(row, dict) and 'name' in row and set(row) <= {'name', 'aliases'}:
                            c_name = text(row['name'], 'Tên đối thủ', 1, 120)
                            raw_aliases = row.get('aliases') or []
                            if not isinstance(raw_aliases, list) or len(raw_aliases) > 10:
                                raise ApiError(400, 'Tên gọi khác của đối thủ không hợp lệ.')
                            c_aliases = [text(a, 'Tên gọi khác', 1, 120) for a in raw_aliases]
                        else:
                            raise ApiError(400, 'Mỗi đối thủ cần có tên hợp lệ.')
                        parsed_competitors.append(dict(name=c_name, aliases=c_aliases))
                    brand['competitors'] = parsed_competitors
                onboarding_topics = []
                if 'topics' in body:
                    raw_topics = body['topics']
                    if not isinstance(raw_topics, list) or len(raw_topics) > 3:
                        raise ApiError(400, 'Danh sách chủ đề cần từ 0 đến 3 mục.')
                    seen_topics = set()
                    for item in raw_topics:
                        topic_value = text(item, 'Chủ đề trọng tâm', 1, 160)
                        key = topic_value.lower()
                        if key not in seen_topics:
                            seen_topics.add(key)
                            onboarding_topics.append(topic_value)
                suggested = body.get('suggested') or {}
                if (not isinstance(suggested, dict) or set(suggested) - {'personas', 'competitors'}
                        or any(not isinstance(v, list) or len(v) > 20 or not all(isinstance(x, str) for x in v)
                               for v in suggested.values())):
                    raise ApiError(400, 'Danh sách gợi ý AI không hợp lệ.')
                document = checked_profile(workspace_profile(brand, suggested))
                analysis = {'workspaceBrand': brand}
                if onboarding_topics:
                    analysis['onboardingTopics'] = onboarding_topics
                record = self.repo.save_brand_profile(document, expected_version=0, actor=user['username'],
                    origin='user', analysis=analysis)
                return {'profile': document, 'saved': {'id': document['id'], 'version': 1,
                        'profileHash': record['profileHash']}, 'origin': 'user',
                        'attempts': 0, 'repairs': 0, 'suggestions': []}
        if path == 'brand-profiles' and method == 'GET':
            with self.store.lock:
                active = copy.deepcopy(self.store.state.get('brandProfileRef'))
                brand_hash = digest(self.store.state['brand'])
            return {'active': active, 'brandHash': brand_hash, 'items': [
                {'id': item['profile']['id'], 'version': item['profile']['version'],
                 'name': item['profile']['attributes']['name'], 'profileHash': item['profileHash'],
                 'source': profile_source(item['profile']), 'origin': item['origin'], 'createdBy': item['createdBy'], 'createdAt': item['createdAt']}
                for item in self.repo.brand_versions()]}
        if path == 'brand-profiles' and method == 'POST':
            if set(body) != {'profile', 'expectedVersion'}:
                raise ApiError(400, 'Cần profile và expectedVersion; không nhận dữ liệu activation trong thao tác lưu.')
            expected = version_number(body['expectedVersion'], allow_zero=True)
            document = checked_profile(body['profile'])
            return self.repo.save_brand_profile(document, expected_version=expected,
                                                actor=user['username'], origin='user', submitted=body['profile'])
        if path == 'brand-profiles/analyze' and method == 'POST':
            return self.analyze(body, user)
        match = re.fullmatch(rf'brand-profiles/({ID})/versions(?:/([1-9][0-9]*)(?:/(preview|activate|edit))?)?', path)
        if not match:
            raise ApiError(404, 'Không tìm thấy API BrandProfile.')
        profile_id, raw_version, action = match.groups()
        if not raw_version and method == 'GET':
            return {'items': self.repo.brand_versions(profile_id)}
        if not raw_version:
            raise ApiError(405, 'Cần phiên bản cụ thể.')
        version = int(raw_version)
        record = self.repo.brand_profile(profile_id, version)
        if method == 'GET' and action is None:
            return record
        if method == 'GET' and action == 'preview':
            candidate, blockers = projection(record)
            with self.store.lock:
                return {'profileRef': candidate['profileRef'], 'brandProjection': candidate,
                        'canActivate': not blockers, 'blockers': blockers,
                        'missingFields': missing_writer_fields(record['profile']),
                        'baseBrandHash': digest(self.store.state['brand'])}
        if method == 'POST' and action == 'activate':
            result = self.activate(record, body, user)
            if result.get('changed'):
                from backend.domains.knowledge.website_collection import collect_after_save
                result['websiteCrawl'] = collect_after_save(self.store, getattr(self.store, 'research_client', None))
            return result
        if method == 'POST' and action == 'edit':
            return self.edit(record, body, user)
        raise ApiError(405, 'Phương thức không hỗ trợ.')

    def edit(self, record, body, user):
        if set(body) - {'source'} != {'attributes'}:
            raise ApiError(400, 'Chỉ nhận các trường hồ sơ cần sửa.')
        previous = record['profile']
        newest = self.newest_version(previous)
        try:
            edited = edit_profile(previous, body['attributes'], body.get('source', 'edit'))
            document = checked_profile(dict(edited, version=newest + 1))
        except BrandDomainError as error:
            raise ApiError(400, error.message) from None
        snapshot = (record.get('analysis') or {}).get('workspaceBrand')
        analysis = {'manualEdit': True}
        if snapshot is not None:
            analysis['workspaceBrand'] = snapshot
        saved = self.repo.save_brand_profile(document, expected_version=newest,
                                            actor=user['username'], origin='user', analysis=analysis)
        return {'profile': document, 'saved': {'id': document['id'], 'version': document['version'],
                                                'profileHash': saved['profileHash']},
                'origin': 'user', 'manualEdit': True, 'attempts': 0, 'repairs': 0, 'suggestions': []}

    def analyze(self, body, user):
        if set(body) - {'brief', 'profileId', 'expectedVersion'} or 'brief' not in body:
            raise ApiError(400, 'Cần brief; chỉ nhận thêm profileId/expectedVersion khi tạo bản mới.')
        try:
            validate_brief(body['brief'])
        except BriefAnalysisError as error:
            raise ApiError(400, str(error)) from None
        existing_id = body.get('profileId')
        expected = version_number(body.get('expectedVersion', 0), allow_zero=True)
        if existing_id is not None:
            if not isinstance(existing_id, str) or not re.fullmatch(ID, existing_id) or expected < 1:
                raise ApiError(400, 'profileId/expectedVersion không hợp lệ.')
            viewed = next((record['profile'] for record in self.repo.brand_versions(existing_id)
                           if record['profile']['version'] == expected), None)
            if viewed is None:
                raise ApiError(409, 'BrandProfile đã đổi phiên bản trước khi phân tích.')
            expected = self.newest_version(viewed)
        elif expected:
            raise ApiError(400, 'Hồ sơ mới phải dùng expectedVersion=0.')
        if not self.client:
            raise ApiError(503, 'Chưa cấu hình AI để phân tích brief; không dùng fixture thay thế.')
        # No workspace/database lock is held over provider I/O.
        try:
            result = analyze_brief_two_step(body['brief'], self.client, keep_readable=True)
        except BriefAnalysisError as error:
            status = 400 if error.attempts == 0 else 502
            return JSONResponse({'error': str(error), 'code': error.code, 'attempts': error.attempts,
                                 'issues': error.issues, 'trace': error.trace}, status_code=status)
        document = checked_profile(result['profile'])
        if existing_id:
            document = checked_profile(carry_website_sources(document, viewed))
            document.update(id=existing_id, version=expected + 1)
        result = {**result, 'profile': document}
        record = self.repo.save_brand_profile(document, expected_version=expected, actor=user['username'],
                                             origin=result['origin'], analysis=result)
        # Return the B02 envelope intact for the existing BriefAnalysisPanel callback.
        return {**result, 'saved': {'id': document['id'], 'version': document['version'],
                                  'profileHash': record['profileHash']}, 'activated': False}

    def website(self, profile_id, version, body, user):
        self.admin(user)
        fields = set(body)
        if fields not in ({'url'}, {'url', 'selected'}, {'url', 'discover'}, {'selected_sources'}):
            raise ApiError(400, 'Cần URL hoặc URL và danh sách đoạn trích đã chọn.')
        profile = next((record['profile'] for record in self.repo.brand_versions(profile_id)
                        if record['profile']['version'] == version), None)
        if profile is None:
            raise ApiError(409, 'Hồ sơ đã đổi phiên bản. Hãy mở bản mới nhất.')
        newest = self.newest_version(profile)
        saving = 'selected' in body or 'selected_sources' in body
        if not saving and not self.client:
            raise ApiError(503, 'Chưa cấu hình AI để đọc thông tin từ website.')
        try:
            if body.get('discover') is True and isinstance(body.get('url'), str):
                lookup = getattr(getattr(self.store, 'research_client', None), 'discover_urls', None)
                return discover_website(profile, body['url'], self.client, lookup=lookup)
            if 'selected_sources' in body:
                selected_sources = body['selected_sources']
                if (not isinstance(selected_sources, dict) or not 1 <= len(selected_sources) <= MAX_WEBSITE_PAGES
                        or any(not isinstance(entries, list) for entries in selected_sources.values())):
                    raise ApiError(400, 'Danh sách nguồn đã chọn không hợp lệ.')
                combined = [entry for entries in selected_sources.values() for entry in entries]
                validate(EXCERPTS, combined)
                scalar_fields = [entry['field'] for entry in combined if entry['field'] != 'products']
                if len(scalar_fields) != len(set(scalar_fields)):
                    raise ApiError(400, 'Chỉ chọn một đoạn cho mỗi trường giới thiệu hoặc khẩu hiệu.')
                for url, entries in selected_sources.items():
                    validate(EXCERPTS, entries)
                    apply_website(profile, read_website(profile, url), entries)
                document = checked_profile(profile)
            else:
                if 'selected' in body:
                    validate(EXCERPTS, body['selected'])
                page = read_website(profile, body['url'])
                if not saving:
                    return {'url': page['url'], 'suggestions': suggest_website(profile, page, self.client)}
                document = checked_profile(apply_website(profile, page, body['selected']))
        except ProviderError as error:
            status = 400 if error.code == 'blocked_url' or saving and error.code == 'invalid_output' else 502
            raise ApiError(status, str(error)) from None
        except ValueError as error:
            raise ApiError(409, str(error)) from None
        document['version'] = newest + 1
        record = self.repo.save_brand_profile(document, expected_version=newest, actor=user['username'],
                                             origin='user')
        return {'profile': document, 'saved': {'id': document['id'], 'version': document['version'],
                                               'profileHash': record['profileHash']}}

    def activate(self, record, body, user):
        if set(body) != {'confirm', 'expectedBrandHash'} or body.get('confirm') is not True:
            raise ApiError(400, 'Cần confirm=true và expectedBrandHash từ preview.')
        candidate, blockers = projection(record)
        if blockers:
            raise ApiError(409, ' '.join(blockers))
        ref = candidate['profileRef']
        with self.store.atomic_change() as db:
            state = self.store.state
            if body['expectedBrandHash'] != digest(state['brand']):
                raise ApiError(409, 'Brand đang dùng đã đổi; xem preview rồi xác nhận lại.')
            if state.get('brandProfileRef') == ref:
                return {'active': ref, 'brand': copy.deepcopy(state['brand']), 'changed': False}
            state['brand'], state['brandProfileRef'] = candidate, copy.deepcopy(ref)
            from backend.domains.knowledge.brand_knowledge import sync_brand_knowledge
            sync_brand_knowledge(state, getattr(self.store, 'newsroom_id', 'default'))
            for article in state['articles']:
                invalidate(article)
                if article['status'] == 'published':
                    article['status'] = 'review'
                for claim in article.get('claims', []):
                    claim.update(checked=False, verdict='unverifiable', sourceId=None, quote='', evidenceIds=[], evidence=[])
            self.repo.audit(user['username'], 'brand-profile-activate', 'confirmed', db,
                            profileRef=ref, profileHash=record['profileHash'], origin=record['origin'])
        return {'active': ref, 'brand': copy.deepcopy(candidate), 'changed': True}
