"""Brand profile rules; HTTP, persistence and activation stay in adapters."""
import copy
from ...contracts.brand_visibility import validate_contract, ContractError
from .brand_brief import split_terms

REQUIRED_BRAND_FIELDS = {
    "name": (2, 80),
    "description": (10, 2000),
    "audience": (5, 1000),
    "voice": (5, 1000),
}


class BrandDomainError(Exception):
    def __init__(self, message: str, code: str = "brand_error"):
        super().__init__(message)
        self.message = message
        self.code = code


def sanitize_incoming_profile(value: dict) -> dict:
    try:
        validate_contract("BrandProfile", value)
        result = copy.deepcopy(value)
        for claim in result["attributes"]["claims"]:
            claim.update(status="unverified", evidence_refs=[])
        validate_contract("BrandProfile", result)
        return result
    except (ContractError, TypeError, KeyError, ValueError) as exc:
        raise BrandDomainError(
            "BrandProfile không đúng B01 hoặc provenance/quote/offset không hợp lệ.",
            code="invalid_profile_contract",
        ) from exc


def missing_writer_fields(document: dict) -> list[str]:
    """Fields the Writer needs that this profile lacks; the profile can still drive questions."""
    attrs = document['attributes']
    return [key for key, (lo, hi) in REQUIRED_BRAND_FIELDS.items()
            if not isinstance(attrs[key], str) or not lo <= len(attrs[key].strip()) <= hi or key in document['missing_info']]


def evaluate_brand_projection(record: dict) -> tuple[dict, list[str]]:
    """A compatibility view, not a replacement for the immutable source document."""
    document = record['profile']
    attrs = document['attributes']
    blockers = [f'Thiếu/chưa đủ {key} cho Writer ({REQUIRED_BRAND_FIELDS[key][0]} đến {REQUIRED_BRAND_FIELDS[key][1]} ký tự).'
                for key in missing_writer_fields(document)]
    if document['errors']:
        blockers.append('BrandProfile còn lỗi chưa xử lý.')
    brand = {key: attrs[key] or '' for key in ('name', 'tagline', 'description', 'audience', 'voice')}
    brand.update(
        # Profiles saved before split_forbidden_records may hold 'a, b' as one term.
        forbidden=', '.join(attrs['forbidden']),
        forbiddenTerms=list(dict.fromkeys(term for item in attrs['forbidden'] for term in split_terms(item))),
        products=[{'name': label, 'detail': label, 'price': ''} for label in attrs['products']],
        personas=copy.deepcopy(attrs['personas']), competitors=copy.deepcopy(attrs['competitors']),
        aliases=copy.deepcopy(attrs['aliases']), websiteDomains=copy.deepcopy(attrs['website_domains']),
        approvedClaims=[], unverifiedClaims=copy.deepcopy(attrs['claims']),
        profileRef={'id': document['id'], 'version': document['version']},
        profileMissingInfo=copy.deepcopy(document['missing_info']),
        profileConfirmedAbsent=copy.deepcopy(document['confirmed_absent']), profileOrigin=record['origin'])
    # No old product, author, publisher, price or approved claim is inherited.
    return brand, blockers
