"""Shared cryptographic, hashing and text cleaning utilities.

Used across storage, retrieval, workflow and publishing layers.
Zero internal dependencies to prevent circular imports.
"""
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any, Dict


def digest(value: Any, *, sort_keys: bool = False) -> str:
    """Deterministic SHA-256 digest of a JSON-serializable value."""
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=sort_keys).encode('utf-8')
    ).hexdigest()


def now() -> str:
    """ISO 8601 UTC timestamp with millisecond precision."""
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def clean(text: str) -> str:
    """Strip bracketed citations and collapse repeated whitespace."""
    if not isinstance(text, str):
        return ""
    return re.sub(r'\s+', ' ', re.sub(r'\[\d+\]', '', text)).strip()


def content_hash(article: Dict[str, Any]) -> str:
    """Calculate deterministic content hash of an article snapshot."""
    fields = ('title', 'excerpt', 'keyword', 'intent', 'aiDisclosure', 'content')
    core = {k: article.get(k) for k in fields}
    extras = {
        k: article[k]
        for k in (
            'faq', 'steps', 'metaDescription', 'secondaryKeywords',
            'targetPrompts', 'citations', 'outline', 'writerMissingInfo'
        )
        if k in article
    }
    # PostgreSQL JSONB can reorder object keys when a draft is reloaded.
    return digest({**core, **extras}, sort_keys=True)


def evidence_hash(article: Dict[str, Any]) -> str:
    """Calculate deterministic hash of article evidence sources."""
    return digest(article.get('evidenceSources', []), sort_keys=True)
