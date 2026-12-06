"""Compatibility path for main's fact-check policy with UC2 tenant tiers."""
from backend.agent.evidence_policy import *  # noqa: F401,F403
from backend.agent.evidence_policy import resolve_trust_tier as _resolve_trust_tier


def resolve_trust_tier(source, env_tiers=None):
    from .domain_policy import load_policy
    tiers = env_tiers if env_tiers is not None else {entry['domain']: entry['tier'] for entry in load_policy()}
    return _resolve_trust_tier(source, tiers)
