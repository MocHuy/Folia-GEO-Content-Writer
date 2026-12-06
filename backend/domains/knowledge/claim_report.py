"""Compatibility import for the canonical ClaimReport contract.

The contract is owned by :mod:`backend.contracts`; domain code imports it here
only to keep existing module paths stable during the migration.
"""

from backend.contracts.claim_report import (
    ClaimChecks,
    ClaimEvidenceItem,
    ClaimItem,
    ClaimLocation,
    ClaimReport,
    ClaimReportSummary,
)

__all__ = [
    "ClaimChecks",
    "ClaimEvidenceItem",
    "ClaimItem",
    "ClaimLocation",
    "ClaimReport",
    "ClaimReportSummary",
]
