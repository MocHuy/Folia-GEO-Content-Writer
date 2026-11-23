"""Compatibility facade for :mod:`backend.domains.brand.semantic_dedup`.

Keep both import paths bound to the same module so existing callers and patches
share the implementation's globals. Business logic lives in the domain.
"""
import sys
from .domains.brand import semantic_dedup as _implementation

sys.modules[__name__] = _implementation
