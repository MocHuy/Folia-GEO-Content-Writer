"""N5 persistence/HTTP adapter for the pinned N2 B01/B02 contracts.

Analysis saves a candidate, never activates a brand. Activation is a separate
admin decision with optimistic concurrency and no network I/O.
"""
import copy
import re

from fastapi.responses import JSONResponse

from .agent.content import invalidate
from .agent.retrieval import digest
from .api.errors import ApiError
from .brand_brief import BriefAnalysisError, analyze_brief, validate_brief
from .contracts.brand_visibility import ContractError, validate_contract

ID = r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}'
REQUIRED = {'name': (2, 80), 'description': (10, 2000), 'audience': (5, 1000), 'voice': (5, 1000)}


def version_number(value, allow_zero=False):
    if type(value) is not int or value < (0 if allow_zero else 1):
        raise ApiError(400, 'Version phải là số nguyên hợp lệ.')
    return value


def checked_profile(value):
    """An HTTP import cannot promote a user's claims into verified claims."""
    try:
        validate_contract('BrandProfile', value)
        result = copy.deepcopy(value)
        for claim in result['attributes']['claims']:
            claim.update(status='unverified', evidence_refs=[])
        validate_contract('BrandProfile', result)
        return result
    except (ContractError, TypeError, KeyError, ValueError):
        raise ApiError(400, 'BrandProfile không đúng B01 hoặc provenance/quote/offset không hợp lệ.') from None


def projection(record):
    """A compatibility view, not a replacement for the immutable source document."""
    document = record['profile']
    attrs = document['attributes']
    blockers = []
    for key, (lo, hi) in REQUIRED.items():
        value = attrs[key]
        if not isinstance(value, str) or not lo <= len(value.strip()) <= hi or key in document['missing_info']:
            blockers.append(f'Thiếu/chưa đủ {key} cho Writer ({lo}–{hi} ký tự).')
    if document['errors']:
        blockers.append('BrandProfile còn lỗi chưa xử lý.')
    brand = {key: attrs[key] or '' for key in ('name', 'tagline', 'description', 'audience', 'voice')}
    brand.update(
        forbidden=', '.join(attrs['forbidden']), forbiddenTerms=copy.deepcopy(attrs['forbidden']),
        products=[{'name': label, 'detail': label, 'price': ''} for label in attrs['products']],
        personas=copy.deepcopy(attrs['personas']), competitors=copy.deepcopy(attrs['competitors']),
        aliases=copy.deepcopy(attrs['aliases']), websiteDomains=copy.deepcopy(attrs['website_domains']),
        approvedClaims=[], unverifiedClaims=copy.deepcopy(attrs['claims']),
        profileRef={'id': document['id'], 'version': document['version']},
        profileMissingInfo=copy.deepcopy(document['missing_info']),
        profileConfirmedAbsent=copy.deepcopy(document['confirmed_absent']), profileOrigin=record['origin'])
    # No old product, author, publisher, price or approved claim is inherited.
    return brand, blockers


class BrandProfilesAPI:
    def __init__(self, store, client=None):
        self.store, self.repo, self.client = store, store.n5, client

    @staticmethod
    def handles(path):
        return path == 'brand-profiles' or path.startswith('brand-profiles/')

    @staticmethod
    def admin(user):
        if not user or user.get('role') not in ('admin', 'owner'):
            raise ApiError(403, 'Chỉ admin được phân tích/lưu/kích hoạt hồ sơ thương hiệu.')

    def dispatch(self, path, method, body, user):
        if method != 'GET':
            self.admin(user)
        if path == 'brand-profiles' and method == 'GET':
            with self.store.lock:
                active = copy.deepcopy(self.store.state.get('brandProfileRef'))
                brand_hash = digest(self.store.state['brand'])
            return {'active': active, 'brandHash': brand_hash, 'items': [
                {'id': item['profile']['id'], 'version': item['profile']['version'],
                 'name': item['profile']['attributes']['name'], 'profileHash': item['profileHash'],
                 'origin': item['origin'], 'createdBy': item['createdBy'], 'createdAt': item['createdAt']}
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
        match = re.fullmatch(rf'brand-profiles/({ID})/versions(?:/([1-9][0-9]*)(?:/(preview|activate))?)?', path)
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
                        'baseBrandHash': digest(self.store.state['brand'])}
        if method == 'POST' and action == 'activate':
            return self.activate(record, body, user)
        raise ApiError(405, 'Phương thức không hỗ trợ.')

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
            versions = self.repo.brand_versions(existing_id)
            if not versions or versions[-1]['profile']['version'] != expected:
                raise ApiError(409, 'BrandProfile đã đổi phiên bản trước khi phân tích.')
        elif expected:
            raise ApiError(400, 'Hồ sơ mới phải dùng expectedVersion=0.')
        if not self.client:
            raise ApiError(503, 'Chưa cấu hình AI để phân tích brief; không dùng fixture thay thế.')
        # No workspace/database lock is held over provider I/O.
        try:
            result = analyze_brief(body['brief'], self.client)
        except BriefAnalysisError as error:
            status = 400 if error.attempts == 0 else 502
            return JSONResponse({'error': str(error), 'code': error.code, 'attempts': error.attempts,
                                 'issues': error.issues, 'trace': error.trace}, status_code=status)
        document = checked_profile(result['profile'])
        if existing_id:
            document.update(id=existing_id, version=expected + 1)
        result = {**result, 'profile': document}
        record = self.repo.save_brand_profile(document, expected_version=expected, actor=user['username'],
                                             origin=result['origin'], analysis=result)
        # Return the B02 envelope intact for the existing BriefAnalysisPanel callback.
        return {**result, 'saved': {'id': document['id'], 'version': document['version'],
                                  'profileHash': record['profileHash']}, 'activated': False}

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
            for article in state['articles']:
                invalidate(article)
                if article['status'] == 'published':
                    article['status'] = 'review'
                for claim in article.get('claims', []):
                    claim.update(checked=False, verdict='unverifiable', sourceId=None, quote='', evidenceIds=[], evidence=[])
            self.repo.audit(user['username'], 'brand-profile-activate', 'confirmed', db,
                            profileRef=ref, profileHash=record['profileHash'], origin=record['origin'])
        return {'active': ref, 'brand': copy.deepcopy(candidate), 'changed': True}
