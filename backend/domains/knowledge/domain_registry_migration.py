"""One-time transfer of saved web-source policy into the newsroom registry."""
from collections import defaultdict
from urllib.parse import urlsplit

from backend.agent.content import now
from backend.contracts.llm_contracts import ProviderError
from .discovery import normalize_url

MIGRATION_KEY = 'savedSourceDomainMigration'
MIGRATION_VERSION = 1


def saved_sources(state):
    yield from state.get('sources', [])
    for article in state.get('articles', []):
        yield from article.get('evidenceSources', [])
        yield from article.get('evidenceHistory', [])
        for member in article.get('articleSources', []):
            if member.get('removedAt') or member.get('sourceKind') == 'brand_material':
                continue
            selected = member.get('selectedSource')
            if selected:
                yield selected
            elif member.get('contentStatus') == 'ready':
                # Old memberships can carry URL/metadata without embedded content.
                yield {**member, **member.get('metadataOverrides', {})}


def migrate_saved_source_domains(store, base_policy=()):
    """Backfill once, atomically; discoveries after the cutoff still need review.

    Preserve every existing registry decision, including blocks and archives.
    Saved tier disagreements use the lowest tier; missing tiers use the old
    exact-host policy or C. No external calls or fabricated safety checks.
    """
    with store.lock:
        if store.state.get(MIGRATION_KEY, {}).get('version', 0) >= MIGRATION_VERSION:
            return []
        with store.atomic_change():
            known = {d['domain'] for d in store.state.get('sourceDomains', [])}
            grouped = defaultdict(list)
            for source in saved_sources(store.state):
                if source.get('origin') not in (None, 'web'):
                    continue
                urls = {source.get(k) for k in ('originalUrl', 'finalUrl', 'normalizedUrl', 'url')
                        if isinstance(source.get(k), str)}
                for raw in sorted(urls):
                    try:
                        url = normalize_url(raw)
                    except ProviderError:
                        continue
                    host = urlsplit(url).hostname
                    if host not in known:
                        grouped[host].append((url, source))
            fallback = {d['domain']: d for d in base_policy}
            timestamp = now()
            added = []
            for host, entries in sorted(grouped.items()):
                legacy = fallback.get(host, {})
                tiers = {s.get('trustTier') for _, s in entries} & {'A', 'B', 'C'}
                tier = max(tiers) if tiers else legacy.get('tier', 'C')
                categories = sorted({c for _, s in entries for c in (s.get('categories') or [])
                                     if isinstance(c, str)})
                organizations = {s['organization'] for _, s in entries if isinstance(s.get('organization'), str)}
                types = {s['sourceType'] for _, s in entries if isinstance(s.get('sourceType'), str)}
                record = {'domain': host, 'policyStatus': 'allowlist', 'trustTier': tier,
                    'categories': categories, 'organization': next(iter(organizations)) if len(organizations) == 1 else None,
                    'sourceType': next(iter(types)) if len(types) == 1 else 'unknown',
                    'newsroomId': getattr(store, 'newsroom_id', 'default'),
                    'registeredAt': timestamp, 'decidedAt': timestamp,
                    'actor': 'saved-source-domain-migration-v1',
                    'decisionReason': 'Giữ quyền truy cập của tên miền có URL đã lưu từ phiên bản cũ. Chưa đánh giá lại; độ tin cậy kế thừa dữ liệu cũ.',
                    'checks': {}, 'evidence': [], 'checkedAt': None,
                    'approvalBasis': {'kind': 'legacy_saved_sources',
                        'urls': sorted({url for url, _ in entries}),
                        'sourceIds': sorted({s['id'] for _, s in entries if isinstance(s.get('id'), str)}),
                        'tierBasis': 'saved_metadata' if tiers else 'legacy_policy' if legacy else 'default_C',
                        'observedTiers': sorted(tiers),
                        'usageMetadata': [
                            {'url': url, **{k: s[k] for k in ('license', 'usageBasis', 'fetchedAt') if s.get(k)}}
                            for url, s in entries if s.get('license') or s.get('usageBasis')]}}
                added.append(record)
            store.state.setdefault('sourceDomains', []).extend(added)
            store.state.setdefault('domainDecisionHistory', []).extend(added)
            store.state[MIGRATION_KEY] = {'version': MIGRATION_VERSION, 'completedAt': timestamp,
                                         'addedDomains': [d['domain'] for d in added]}
        return added
