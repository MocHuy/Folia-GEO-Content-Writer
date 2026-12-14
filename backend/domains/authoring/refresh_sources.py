"""Explicit, snapshot-pinned sources for an unpublished refresh proposal."""
import copy

from ...api.errors import ApiError
from ...domains.knowledge.article_sources import attach, sources_for_article
from ...domains.knowledge.research import real_sources
from ...domains.knowledge.source_retrieval import snapshot
from ...shared.crypto_utils import digest
from backend.contracts.llm_contracts import ProviderError


def membership_hash(article):
    return digest(article.get('articleSources'), sort_keys=True)


def permitted_sources(store, sources):
    from backend.domains.newsroom.scope import scoped_sources
    sources = scoped_sources(sources, getattr(store, 'newsroom_id', 'default'))
    sources = [s for s in sources if real_sources([s])]
    research = getattr(store, 'research_client', None)
    if research:
        sources, _ = research.eligible_sources(sources)
    return [s for s in sources if not s.get('security', {}).get('suspicious')
            and any(c.get('quote') and not c.get('security', {}).get('suspicious') for c in s.get('chunks', []))]


def saved_bank(store, article):
    from backend.domains.newsroom.scope import scoped_sources
    values = [*store.state.get('sources', []), *sources_for_article(article, store.state)]
    return {s['id']: s for s in scoped_sources(values, getattr(store, 'newsroom_id', 'default'))}


def source_options(store, article):
    return {'sources': [dict(sourceId=s['id'], snapshotId=s['snapshotId'], title=s['title'],
                             originalUrl=s.get('originalUrl'))
                        for s in permitted_sources(store, list(saved_bank(store, article).values()))
                        if s.get('snapshotId')]}


def saved_selections(store, article, body):
    selections = body.get('savedSources', [])
    urls = body.get('sourceUrls', [])
    if (not isinstance(selections, list) or not isinstance(urls, list)
            or len(selections) + len(urls) > 8 or len(urls) > 5
            or any(not isinstance(url, str) or not 1 <= len(url) <= 2000 for url in urls)):
        raise ApiError(400, 'Chọn tối đa 8 nguồn, trong đó tối đa 5 URL mới.')
    bank = saved_bank(store, article)
    selected = []
    for item in selections:
        if (not isinstance(item, dict) or set(item) != {'sourceId', 'snapshotId'}
                or not all(isinstance(v, str) and v for v in item.values())):
            raise ApiError(400, 'Nguồn đã lưu cần mã tài liệu và snapshot hợp lệ.')
        current = bank.get(item['sourceId'])
        pinned = store.source_repo.get_snapshot(item['snapshotId']) if current and item['snapshotId'] not in current.get('deletedSnapshotIds', []) else None
        if not pinned or pinned['sourceId'] != current['id']:
            raise ApiError(409, 'Nguồn không thuộc tòa soạn hoặc snapshot không còn tồn tại.')
        source = snapshot({**current, **pinned, 'id': current['id']})
        if not permitted_sources(store, [source]):
            raise ApiError(409, 'Nguồn đã chọn không còn được phép sử dụng hoặc thiếu bằng chứng an toàn.')
        selected.append(source)
    if len({s['id'] for s in selected}) != len(selected) or len(set(urls)) != len(urls):
        raise ApiError(400, 'Không chọn trùng tài liệu hoặc URL.')
    return selected, urls


def fetch_sources(store, urls):
    research = getattr(store, 'research_client', None)
    if urls and not research:
        raise ApiError(503, 'Chưa cấu hình công cụ đọc URL.')
    result = []
    for url in urls:
        # ResearchService enforces domain, URL, redirect and robots policy.
        try:
            source = snapshot(research.fetch(url, refresh=True)['source'])
        except ProviderError:
            raise ApiError(400, 'Không đọc được nguồn mới. Kiểm tra URL và quyền sử dụng tên miền trong kho tri thức.') from None
        except (ValueError, KeyError, TypeError):
            raise ApiError(502, 'Nguồn mới trả về dữ liệu không hợp lệ. Bài hiện tại được giữ nguyên.') from None
        if not permitted_sources(store, [source]):
            raise ApiError(400, 'URL không có bằng chứng an toàn hoặc không được phép dùng.')
        result.append(source)
    return result


def apply_sources(article, sources):
    """Apply to a candidate copy only; retain old snapshots for unchanged citations."""
    history = article.setdefault('evidenceHistory', [])
    for source in sources:
        old = next((s for s in article.get('evidenceSources', []) if s['id'] == source['id']), None)
        if old and old.get('snapshotId') != source.get('snapshotId'):
            if not any(s.get('snapshotId') == old.get('snapshotId') for s in history):
                history.append(copy.deepcopy(old))
            for member in article.get('articleSources', []):
                if member.get('sourceId') == source['id']:
                    # attach normally stages a candidate. Here the reviewer has approved it.
                    member['removedAt'] = 'refresh-approved'
        attach(article, copy.deepcopy(source), kind=source.get('sourceKind', 'external_source'))
