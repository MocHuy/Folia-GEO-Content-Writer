"""Article membership pins immutable snapshots while sharing physical content."""
import copy
from uuid import uuid4
from urllib.parse import urlsplit
from backend.agent.content import now, invalidate
from backend.api.errors import ApiError
from backend.contracts.llm_contracts import ProviderError
from .discovery import normalize_url, TOPICS
from .research import upsert_sources
from .research_fetch import permitted_url


def attached_sources(article, library):
    if 'articleSources' not in article:
        # Preserve only explicit historical selections, never import the entire library.
        return list(filter(source_is_active(article), article.get('evidenceSources', [])))
    bank = {s.get('snapshotId'): s for s in [*library, *article.get('evidenceSources', [])]}
    result = []
    for membership in article['articleSources']:
        if membership.get('removedAt') or membership.get('contentStatus') != 'ready':
            continue
        selected = membership.get('selectedSource') or bank.get(membership.get('snapshotId'))
        if not selected:
            continue
        source = copy.deepcopy(selected)
        overrides = membership.get('metadataOverrides', {})
        source.update({k: v for k, v in overrides.items() if k in ('title', 'author', 'categories')})
        if 'trustTier' in overrides:
            source['effectiveTrustTier'] = overrides['trustTier']
            source['tierOverrideEvidence'] = overrides['tierEvidence']
        source['sourceKind'] = membership['sourceKind']
        result.append(source)
    return list(filter(source_is_active(article), result))


def source_is_active(article):
    """Filter automatic selection, including rediscovered URLs and shared brand material."""
    removed = [m for m in article.get('articleSources', []) if m.get('removedAt')]
    ids = {m.get('sourceId') for m in removed}
    urls = {m['normalizedUrl'] for m in removed}

    def allowed(source):
        if source.get('origin') == 'brand-profile' or source.get('domain') == 'brand.internal':
            return False
        if source['id'] in ids:
            return False
        if urls:
            for url in (source.get('originalUrl'), source.get('finalUrl')):
                if not url:
                    continue
                try:
                    url = normalize_url(url)
                except ProviderError:
                    pass
                if url in urls:
                    return False
        return True

    return allowed


def sources_for_article(article, state):
    from .source_scope import shared_brand_sources
    selected = attached_sources(article, state.get('sources', []))
    ids = {s['id'] for s in selected}
    allowed = source_is_active(article)
    return selected + [s for s in shared_brand_sources(state) if s['id'] not in ids and allowed(s)]


def remove_attachment(article, member):
    member['removedAt'] = now()
    source_id = member.get('sourceId')
    historical = [s for s in article.get('evidenceSources', []) if s['id'] == source_id]
    if historical:
        history = article.setdefault('evidenceHistory', [])
        for source in historical:
            if not any(s['id'] == source_id and s.get('snapshotId') == source.get('snapshotId') for s in history):
                history.append(copy.deepcopy(source))
        article['evidenceSources'] = [s for s in article['evidenceSources'] if s['id'] != source_id]
    # Keep sourceIds in their original order so existing numbered citations still resolve.
    for key in ('researchCheckpoint', 'researchAnswers', 'writerCheckpoint', 'domainRetryCheckpoint', 'editorialRequest'):
        article.pop(key, None)
    research = article.get('researchResult') or {}
    article['researchResult'] = {
        **{key: research[key] for key in ('questions', 'method') if key in research},
        'sources': [s for s in research.get('sources', []) if s['id'] != source_id],
        'chunks': [c for c in research.get('chunks', []) if c.get('sourceId') != source_id],
    }
    chunk_ids = {c['id'] for c in article['researchResult']['chunks']}
    article['researchResult']['relevanceTrace'] = [r for r in research.get('relevanceTrace', []) if r.get('chunkId') in chunk_ids]
    article.update(claims=[], score=None, review=None)


def attach(article, source, original_url=None, kind='external_source'):
    if not source.get('snapshotId'):
        from .source_retrieval import snapshot
        source = snapshot(source)
    url = normalize_url(original_url or source['originalUrl']) if source.get('originalUrl') else 'brand:' + source['id']
    if 'articleSources' not in article:
        from .source_management import memberships
        article['articleSources'] = copy.deepcopy(memberships(article))
    rows = article['articleSources']
    row = next((m for m in rows if m['normalizedUrl'] == url), None)
    if row is None:
        row = {'id': str(uuid4()), 'articleId': article['id'], 'originalUrl': original_url or source.get('originalUrl'),
               'normalizedUrl': url, 'sourceKind': kind, 'tierMode': 'inherited', 'versions': []}
        rows.append(row)
    if source['snapshotId'] not in row['versions']:
        row['versions'].append(source['snapshotId'])
    row.setdefault('addedAt', now())
    row['lastFetchedAt'] = source.get('fetchedAt') or now()
    row['checkedAt'] = now()
    if row.get('snapshotId') and row['snapshotId'] != source['snapshotId'] and not row.get('removedAt'):
        if not row.get('selectedSource'):
            previous = next((s for s in article.get('evidenceSources', []) if s.get('snapshotId') == row['snapshotId']), None)
            if previous:
                row['selectedSource'] = copy.deepcopy(previous)
        row.update(candidateSource=copy.deepcopy(source), candidateSnapshotId=source['snapshotId'])
        # The pinned selectedSource and citations remain unchanged until the user explicitly adopts
        # the candidate snapshot; do not invalidate verification or raise a source-changed banner.
        return row
    row.pop('removedAt', None)
    row.pop('candidateSource', None)
    row.pop('candidateSnapshotId', None)
    row['selectedSource'] = copy.deepcopy(source)
    row.update(sourceId=source['id'], snapshotId=source['snapshotId'], domain=source.get('domain'),
               contentStatus='ready', fetchedAt=source.get('fetchedAt'), checkedAt=now())
    row['domainAssessmentId'] = (source.get('tierProvenance') or {}).get('assessmentId')
    selected = article.setdefault('evidenceSources', [])
    # Never mutate a list shared with a retrieval result/checkpoint.
    article['evidenceSources'] = [copy.deepcopy(source) if s['id'] == source['id'] else s for s in selected]
    if not any(s['id'] == source['id'] for s in selected):
        article['evidenceSources'].append(copy.deepcopy(source))
    article['sourceIds'] = list(dict.fromkeys([*article.get('sourceIds', []), *[s['id'] for s in article['evidenceSources']]]))
    return row


def ingest(store, research, body, user):
    from backend.core.runtime import ACTIVE
    ids = body.get('articleIds')
    if not isinstance(ids, list) or not 1 <= len(ids) <= 50 or any(not isinstance(i, str) for i in ids):
        raise ApiError(400, 'Chọn từ 1 đến 50 bài trong cùng tòa soạn.')
    if body.get('sourceKind', 'external_source') not in ('external_source', 'brand_material'):
        raise ApiError(400, 'Loại nguồn không hợp lệ.')
    if not user:
        raise ApiError(403, 'Đăng nhập trước khi gắn nguồn.')
    if user.get('newsroomRole', user.get('role')) not in ('owner', 'editor_in_chief', 'writer'):
        raise ApiError(403, 'Bạn không có quyền gắn nguồn vào bài.')
    if 'refresh' in body and type(body['refresh']) is not bool:
        raise ApiError(400, 'refresh phải là boolean.')
    overrides = body.get('metadataOverrides', {})
    if not isinstance(overrides, dict) or set(overrides) - {'title', 'author', 'categories', 'trustTier', 'tierEvidence'}:
        raise ApiError(400, 'Metadata override không hợp lệ.')
    for key in ('title', 'author'):
        if key in overrides and (not isinstance(overrides[key], str) or len(overrides[key]) > 300):
            raise ApiError(400, 'Tiêu đề hoặc tác giả không hợp lệ.')
    if 'categories' in overrides and (not isinstance(overrides['categories'], list) or not overrides['categories']
            or any(c not in TOPICS for c in overrides['categories'])):
        raise ApiError(400, 'Nhãn chủ đề không hợp lệ.')
    if 'trustTier' in overrides:
        if overrides['trustTier'] not in ('A', 'B', 'C') or not isinstance(overrides.get('tierEvidence'), dict):
            raise ApiError(400, 'Tier override cần hạng A/B/C và bằng chứng.')
        if user.get('newsroomRole', user.get('role')) not in ('owner', 'editor_in_chief'):
            raise ApiError(403, 'Chỉ người duyệt nguồn được thay đổi tier riêng của URL.')
    shared = None
    if body.get('sourceId'):
        with store.lock:
            shared = next((s for s in store.state['sources'] if s['id'] == body['sourceId']), None)
            if not shared:
                raise ApiError(404, 'Tài liệu không thuộc tòa soạn này.')
            snapshot_id = body.get('snapshotId') or shared.get('snapshotId')
            snap = store.source_repo.get_snapshot(snapshot_id)
            if not snap or snap['sourceId'] != shared['id']:
                raise ApiError(400, 'Phiên bản tài liệu không hợp lệ.')
            shared = {**shared, **snap, 'id': shared['id']}
    url = normalize_url(shared['originalUrl'] if shared and shared.get('originalUrl') else body.get('url')) if not shared or shared.get('originalUrl') else 'brand:' + shared['id']
    if body.get('sourceKind') == 'brand_material':
        from .source_scope import is_brand_material
        candidate = shared or {'origin': 'web', 'originalUrl': url}
        if not is_brand_material(candidate, store.state['brand']):
            raise ApiError(400, 'Tài liệu dùng chung phải thuộc website trong hồ sơ thương hiệu. Nguồn khác chỉ được gắn riêng vào bài.')
    results = []
    fetched = None
    for aid in dict.fromkeys(ids):
        with store.lock:
            articles = {a['id']: a for a in store.state['articles']}
            a = articles.get(aid)
            error = None
            if a is None:
                error = 'Bài không thuộc tòa soạn này.'
            elif a.get('status') == 'published' or a.get('status') in ACTIVE:
                error = 'Mở lại bài trước khi thay đổi nguồn.'
            elif a.get('assignment', {}).get('writer') not in (None, user['username']) and user.get('newsroomRole', user.get('role')) not in ('owner', 'editor_in_chief'):
                error = 'Bạn không được giao sửa bài này.'
            if error:
                results.append({'articleId': aid, 'outcome': 'failed', 'message': error})
                continue
            if 'articleSources' not in a:
                from .source_management import memberships
                a['articleSources'] = copy.deepcopy(memberships(a))
            existing = next((m for m in articles[aid].get('articleSources', []) if m['normalizedUrl'] == url), None)
            if existing and not existing.get('removedAt') and existing['contentStatus'] == 'ready' and not body.get('refresh') and not overrides and not body.get('snapshotId'):
                results.append({'articleId': aid, 'outcome': 'existing', 'source': copy.deepcopy(existing)})
                continue
        if existing is None:
            with store.atomic_change():
                rows = articles[aid].setdefault('articleSources', [])
                if not any(m['normalizedUrl'] == url for m in rows):
                    rows.append({'id': str(uuid4()), 'articleId': aid, 'addedAt': now(), 'originalUrl': body.get('url') or (shared or {}).get('originalUrl'),
                                 'normalizedUrl': url, 'domain': urlsplit(url).hostname,
                                 'contentStatus': 'not_fetched', 'versions': [], 'tierMode': 'inherited',
                                 'sourceKind': body.get('sourceKind', 'external_source')})
        try:
            if fetched is None:
                fetched = copy.deepcopy(shared) if shared else research.fetch(url, refresh=bool(body.get('refresh')))['source']
                if shared and shared.get('originalUrl'):
                    # Reusing a document still requires current URL permissions.
                    research.fetch(shared['originalUrl'], refresh=True)
            if body.get('sourceKind') == 'brand_material':
                from .source_scope import is_brand_material
                if not is_brand_material(fetched, store.state['brand']):
                    raise ApiError(400, 'Trang đích không thuộc website thương hiệu.')
            if 'trustTier' in overrides:
                evidence = overrides['tierEvidence']
                snap = store.source_repo.get_snapshot(evidence.get('snapshotId'))
                if not snap or not evidence.get('quote') or evidence['quote'] not in snap['content'] or not evidence.get('reason'):
                    raise ApiError(400, 'Bằng chứng override phải trích nguyên văn snapshot đã lưu và có lý do.')
            with store.atomic_change():
                current = next((a for a in store.state['articles'] if a['id'] == aid), None)
                if current is not articles[aid] or current.get('status') == 'published' or current.get('status') in ACTIVE:
                    raise ApiError(409, 'Bài đã thay đổi trong lúc tải nguồn; thử lại.')
                if fetched.get('originalUrl'):
                    permitted_url(url, research.domains)
                    permitted_url(fetched.get('finalUrl') or fetched['originalUrl'], research.domains)
                if not shared:
                    upsert_sources(store.state, [fetched])
                row = attach(articles[aid], fetched, body.get('url'), body.get('sourceKind', 'external_source'))
                row['metadataOverrides'] = copy.deepcopy(overrides or row.get('metadataOverrides', {}))
                row['tierMode'] = 'override' if 'trustTier' in row['metadataOverrides'] else 'inherited'
                domain = next((d for d in store.state.get('sourceDomains', []) if d['domain'] == fetched.get('domain')), None)
                row['domainAssessmentId'] = domain.get('assessmentId') if domain else None
                row['newsroomId'] = getattr(store, 'newsroom_id', 'default')
                invalidate(articles[aid])
            results.append({'articleId': aid, 'outcome': 'update_available' if row.get('candidateSnapshotId') else 'attached',
                            'source': {k: copy.deepcopy(v) for k, v in row.items() if k not in ('selectedSource', 'candidateSource')}})
        except (ProviderError, ApiError) as error:
            with store.atomic_change():
                current = next((a for a in store.state['articles'] if a['id'] == aid), None)
                if current is None:
                    results.append({'articleId': aid, 'outcome': 'failed', 'message': 'Bài đã bị xóa.'})
                    continue
                articles[aid] = current
                rows = current.setdefault('articleSources', [])
                row = next((m for m in rows if m['normalizedUrl'] == url), None)
                if row is None:
                    row = {'id': str(uuid4()), 'articleId': aid, 'originalUrl': body.get('url') or (shared or {}).get('originalUrl'), 'normalizedUrl': url,
                           'domain': urlsplit(url).hostname, 'contentStatus': 'fetch_failed', 'versions': [], 'tierMode': 'inherited',
                           'sourceKind': body.get('sourceKind', 'external_source')}
                    rows.append(row)
                row['lastFailure'] = {'code': getattr(error, 'code', 'attachment_rejected'), 'message': str(error), 'at': now()}
                if not row.get('snapshotId'):
                    row['contentStatus'] = 'fetch_failed'
            results.append({'articleId': aid, 'outcome': 'failed', 'code': getattr(error, 'code', 'attachment_rejected'), 'message': str(error)})
    return {'results': results}


def sync_usage(article):
    """Called in the same save as citations. Searches/fetches cannot create usage."""
    history = article.setdefault('sourceUsage', [])
    existing = {(u['contentVersion'], u['snapshotId'], u['chunkId'], u['location']) for u in history}
    sources = [*article.get('evidenceHistory', []), *article.get('evidenceSources', [])]
    sources.extend(m['selectedSource'] for m in article.get('articleSources', []) if m.get('selectedSource'))
    for citation in article.get('citations', []):
        source = next((s for s in sources if s['id'] == citation.get('sourceId')
                       and citation.get('chunkId') in {c['id'] for c in s.get('chunks', [])}), None)
        if not source or not source.get('snapshotId') or not citation.get('location'):
            continue
        if citation.get('chunkId') not in {c['id'] for c in source.get('chunks', [])}:
            continue
        key = (article.get('contentVersion', 0), source['snapshotId'], citation['chunkId'], citation['location'])
        if key not in existing:
            history.append(dict(articleId=article['id'], sourceId=source['id'], contentVersion=key[0],
                                snapshotId=key[1], chunkId=key[2], location=key[3], usedAt=now()))
            existing.add(key)
