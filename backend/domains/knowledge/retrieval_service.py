from ...shared.crypto_utils import digest, clean
from .source_retrieval import inspect_text


class KnowledgeDomainError(Exception):
    def __init__(self, message: str, code: str = "knowledge_error"):
        super().__init__(message)
        self.message = message
        self.code = code


def filter_safe_sources(sources: list[dict]) -> list[dict]:
    """Exclude quarantined snapshots from retrieval.

    A fetched page is retained for audit even when its injection scanner flags
    it, but neither Writer nor Fact-checker may retrieve it. Runtime sources
    deliberately do not carry eval-only oracle fields such as ``flagged`` or
    ``kind=trap``.
    """
    safe = []
    for s in sources:
        security = s.get("security") if isinstance(s.get("security"), dict) else {}
        inspected = inspect_text(s.get("content", "")) if "suspicious" not in security else security
        if not inspected.get("suspicious", False):
            safe.append(s)
    return safe


def calculate_source_fingerprint(source: dict) -> str:
    return digest({
        "url": source.get("url") or source.get("originalUrl"),
        "title": clean(source.get("title", "")),
        "content_len": len(source.get("content", "")),
    })
