import copy
from ...shared.crypto_utils import digest
from ...contracts.brand_visibility import validate_contract, ContractError
from ...brand_brief import validate_brief, analyze_brief, BriefAnalysisError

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


def evaluate_brand_projection(record: dict) -> tuple[dict, list[str]]:
    document = record["profile"]
    attrs = document["attributes"]
    blockers = []
    for key, (lo, hi) in REQUIRED_BRAND_FIELDS.items():
        value = attrs[key]
        if not isinstance(value, str) or not lo <= len(value.strip()) <= hi or key in document["missing_info"]:
            blockers.append(f"Thiếu/chưa đủ {key} cho Writer ({lo}–{hi} ký tự).")
    if document["errors"]:
        blockers.append("BrandProfile còn lỗi chưa xử lý.")
    brand = {
        "name": attrs["name"],
        "tagline": attrs.get("tagline") or "",
        "description": attrs["description"],
        "audience": attrs["audience"],
        "voice": attrs["voice"],
        "forbidden": ", ".join(attrs.get("forbidden_terms", [])),
        "claimSummary": attrs.get("claims", []),
        "profileRef": {"id": document["id"], "version": document["version"]},
        "profileHash": record["profileHash"],
        "profileMissingInfo": list(document["missing_info"]),
        "profileConfirmedAbsent": copy.deepcopy(document["confirmed_absent"]),
        "profileOrigin": record["origin"],
    }
    return brand, blockers
