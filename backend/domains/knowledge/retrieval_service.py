from ...shared.crypto_utils import digest, clean


class KnowledgeDomainError(Exception):
    def __init__(self, message: str, code: str = "knowledge_error"):
        super().__init__(message)
        self.message = message
        self.code = code


def filter_safe_sources(sources: list[dict]) -> list[dict]:
    safe = []
    for s in sources:
        if not s.get("flagged") and s.get("kind") != "trap":
            safe.append(s)
    return safe


def calculate_source_fingerprint(source: dict) -> str:
    return digest({
        "url": source.get("url") or source.get("originalUrl"),
        "title": clean(source.get("title", "")),
        "content_len": len(source.get("content", "")),
    })
