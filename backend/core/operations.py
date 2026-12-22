"""Bounded operational journal, separate from drafts and approval evidence.

Writers enqueue small allowlisted records. A periodic flush appends them in one
short transaction. No prompts, provider bodies, secrets or source content enter
this store. SQLite and PostgreSQL share the same portable tables.
"""
import json
import logging
import re
import threading
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import uuid4
from urllib.parse import urlsplit, urlunsplit

from backend.shared.crypto_utils import now

logger = logging.getLogger(__name__)
DECISIONS = {'search_irrelevant', 'search_non_article', 'not_selected', 'domain_limit',
             'domain_blocked', 'domain_review_required', 'outside_effective_policy', 'out_of_scope'}
AGENTS = {'writer': 'writer', 'outline': 'outline', 'editor': 'editor',
          'fact-check': 'check', 'claim-extraction': 'check', 'source-curation': 'curator',
          'research-relevance': 'curator', 'research-answer': 'curator', 'kb-search': 'curator',
          'source-moderation': 'curator', 'research-query': 'research', 'web-search': 'research'}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def safe_text(value, length=400):
    text = str(value or '')
    text = re.sub(r'https?://[^\s<>"\)]+', lambda m: safe_url(m[0]), text)
    text = re.sub(r'(?i)(bearer\s+|(?:api[_-]?key|token|password|secret)\s*[:=]\s*)[^\s,;]+', r'\1[ẩn]', text)
    text = re.sub(r'\bsk-[A-Za-z0-9_-]+', '[ẩn]', text)
    return text[:length]


def clip(value, length):
    """Redact, then shorten at a word boundary and say so."""
    text = safe_text(value, 20000)
    if len(text) <= length:
        return text
    head = text[:length - 1]
    return (head.rsplit(' ', 1)[0] if ' ' in head else head).rstrip(' ,;:') + '…'


def safe_url(value):
    try:
        p = urlsplit(value)
        return urlunsplit((p.scheme, p.hostname or '', p.path, '', ''))
    except ValueError:
        return '[URL]'


def origin(code):
    if code.startswith('search_') or code.startswith('provider_') or code.startswith('timeout') or code == 'connection':
        return 'dependency'
    if code.startswith('invalid_') or code in {'token_limit', 'relevance_response'}:
        return 'output_contract'
    if code in {'run_budget', 'assessment_budget'}:
        return 'budget'
    return 'workflow'


def run_key(article, room):
    identity = article.get('activityId') or article.get('runId') or 'legacy'
    return f'{room}:{article["id"]}:{identity}'


def compact_article_diagnostics(article):
    """Legacy debug payloads must not become an unbounded second log store."""
    fields = ('runId', 'node', 'attempt', 'at', 'schema', 'model', 'error', 'message', 'usage')
    article['writerTrace'] = [{k: e[k] for k in fields if k in e} for e in article.get('writerTrace', [])[-30:]]
    events = article.get('trace', [])
    important = {i for i, e in enumerate(events) if e.get('kind') in {'handoff', 'warning', 'error', 'chat-reply'} or e.get('node') == 'start'}
    chosen, used = [], 0
    for i in sorted(range(len(events)), key=lambda i: (i in important, i), reverse=True):
        e = events[i]
        # Conversation summaries keep decisions; full source text stays in its
        # immutable repository. Retain compact event fields and bounded points.
        value = {k: e[k] for k in ('id', 'at', 'node', 'kind', 'actor', 'activityId', 'recipient', 'model', 'code', 'operation', 'supplementalRound', 'taskId', 'attempt', 'durationMs', 'location', 'sectionIds', 'revising', 'batchCount', 'subject', 'criterion', 'contentVersion', 'contentHash', 'requestId') if k in e}
        if e.get('tool') == 'kb_search':
            value.update({k: safe_text(e[k], 100) for k in ('tool', 'mcpRequestId', 'mcpRunId') if k in e})
        value['message'] = safe_text(e.get('message'), 600)
        if e.get('points'):
            value['points'] = [clip(p, 1200) for p in e['points'][:4]]
        if e.get('researchEvent'):
            r = e['researchEvent']
            value['researchEvent'] = {k: r[k] for k in ('researchStage', 'phase', 'scope', 'status', 'check', 'domain', 'code', 'coverage', 'stopReason', 'trustTier', 'sourceType', 'targetDomains', 'maxAssessments') if k in r}
            for k in ('sourceId', 'elapsedMs', 'remainingMs', 'searched', 'maxSearches', 'timeBudgetSeconds',
                      'selectedSources', 'selectedDomains', 'pendingUrls', 'assessmentCounts'):
                if k in r:
                    value['researchEvent'][k] = r[k]
            # Server-generated bounded assessments and scores, without source bodies.
            if r.get('sourceCredibility'):
                value['researchEvent']['sourceCredibility'] = r['sourceCredibility']
            if r.get('diagnostics'):
                value['researchEvent']['diagnostics'] = {**r['diagnostics'], 'chunks': r['diagnostics'].get('chunks', [])[:32]}
            value['researchEvent']['message'] = safe_text(r.get('message'))
            for k in ('query', 'url', 'title', 'reason', 'organization'):
                if k in r:
                    value['researchEvent'][k] = safe_text(r[k], 300)
            if r.get('queries'):
                value['researchEvent']['queries'] = [safe_text(q, 300) for q in r['queries'][:6]]
            for k in ('domains', 'categories'):
                if r.get(k):
                    value['researchEvent'][k] = [safe_text(v, 100) for v in r[k][:20]]
            if r.get('candidates'):
                value['researchEvent']['candidates'] = [{k: safe_text(c[k], 240) for k in ('url', 'domain', 'title') if k in c} for c in r['candidates'][:10]]
        size = len(compact(value).encode())
        if len(chosen) < 200 and used + size <= 256 * 1024:
            chosen.append((i, value))
            used += size
    if len(chosen) < len(events):
        article['diagnosticEventsTrimmed'] = article.get('diagnosticEventsTrimmed', 0) + len(events) - len(chosen)
    article['trace'] = [e for _, e in sorted(chosen)]


class OperationJournal:
    retention = {'summariesDays': 90, 'eventsDays': 30, 'samplesDays': 7,
                 'maxRunBytes': 100 * 1024, 'maxRoomBytes': 20 * 1024 * 1024,
                 'maxTotalBytes': 200 * 1024 * 1024, 'maxEventsPerRun': 200,
                 'maxRunsPerRoom': 1000, 'maxRuns': 10000}

    def __init__(self, store, *, limits=None, clock=now):
        self.store, self.clock = store, clock
        self.limits = {**self.retention, **(limits or {})}
        self.lock, self.flush_lock = threading.RLock(), threading.RLock()
        self.pending = deque(maxlen=2000)
        self.summaries = {}
        self.imported = set()
        self.last_purge = ''
        with store.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS operation_runs (id TEXT PRIMARY KEY, newsroom_id TEXT NOT NULL, article_id TEXT, updated_at TEXT NOT NULL, data TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS operation_events (id TEXT PRIMARY KEY, run_id TEXT NOT NULL, at TEXT NOT NULL, level TEXT NOT NULL, code TEXT NOT NULL, stage TEXT NOT NULL, data TEXT NOT NULL, sample TEXT, stored_bytes BIGINT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS operation_room_time ON operation_runs(newsroom_id, updated_at)')
            db.execute('CREATE INDEX IF NOT EXISTS operation_event_run ON operation_events(run_id, at)')
            db.execute('CREATE INDEX IF NOT EXISTS operation_event_time ON operation_events(at)')
        self.flush(force_purge=True)

    def summary(self, article, room, *, historical=False):
        key = run_key(article, room)
        claims = article.get('claims', [])
        reasons = {}
        for c in claims:
            if c.get('verdict') != 'supported':
                reason = safe_text(c.get('abstainReason') or 'unchecked', 80)
                if len(reasons) >= 20 and reason not in reasons:
                    reason = 'other'
                reasons[reason] = reasons.get(reason, 0) + 1
        metrics = article.get('pipelineMetrics') or {}
        budgets = article.get('stageBudgets') or {}
        row = {'id': key, 'newsroomId': room, 'articleId': article['id'],
               'title': safe_text(article.get('title'), 180), 'runId': article.get('runId'),
               'activityId': article.get('activityId'), 'status': article.get('status'),
               'model': safe_text(article.get('model'), 80), 'engine': article.get('engine'),
               'updatedAt': self.clock(), 'historical': historical,
               'activeMs': metrics.get('activeMs', 0), 'sourceCount': len(article.get('evidenceSources', [])),
               'claimCount': len(claims), 'unresolved': sum(reasons.values()), 'reasons': reasons,
               'verificationCalls': (budgets.get('verification') or {}).get('calls', 0),
               'verificationLimit': (budgets.get('verification') or {}).get('limit', 60),
               'calls': article.get('runCallCount', 0),
               'reuse': (article.get('verification') or {}).get('reuse', {}),
               'coverage': (article.get('webResearch') or {}).get('coverage'),
               'stopReason': (article.get('webResearch') or {}).get('stopReason')}
        with self.lock:
            if len(self.summaries) >= 1000 and key not in self.summaries:
                self.summaries.pop(next(iter(self.summaries)))
            self.summaries[key] = row
        return key

    def event(self, key, event):
        kind = event.get('kind', 'info')
        if kind == 'focus':
            return
        research = event.get('researchEvent') or {}
        code = safe_text(event.get('code') or research.get('code'), 80)
        level = 'error' if code or kind in {'error', 'failed'} else 'warning' if kind == 'warning' else 'info'
        if code in DECISIONS:
            level = 'info'
        elif code in {'run_budget', 'assessment_budget', 'time_budget'}:
            level = 'warning'
        operation = safe_text(event.get('operation') or event.get('schema') or research.get('phase'), 80)
        node = safe_text(event.get('node') or event.get('stage') or 'workflow', 80)
        agent = ('curator' if operation in {'source_identity', 'source_topics', 'source_usage'} else AGENTS.get(node))
        row = {'id': safe_text(event.get('id') or str(uuid4()), 200), 'runId': key,
               'at': event.get('at') or self.clock(), 'kind': kind, 'level': level,
               'stage': node, 'operation': operation, 'agent': agent,
               'reporter': AGENTS.get(node), 'origin': 'policy' if code in DECISIONS else origin(code) if code else None,
               'code': code, 'message': safe_text(event.get('message')),
               'taskId': event.get('taskId'), 'parentTaskId': event.get('parentTaskId'),
               'contentVersion': event.get('contentVersion'), 'contentHash': event.get('contentHash'),
               'model': safe_text(event.get('model'), 80)}
        row['httpStatus'] = event.get('httpStatus') if isinstance(event.get('httpStatus'), int) else None
        for field in ('attempt', 'durationMs', 'inputTokens', 'outputTokens', 'requestCount', 'supplementalRound', 'httpStatus'):
            if isinstance(event.get(field), (int, float)):
                row[field] = event[field]
        if research:
            row['decision'] = {k: safe_text(research[k], 240) for k in ('phase', 'status', 'check', 'domain', 'reason') if k in research}
            if research.get('url'):
                row['decision']['url'] = safe_url(research['url'])[:400]
        sample = None
        if event.get('schemaErrors') and level != 'info':
            sample_items = [{
                k: ([safe_text(v, 100) for v in item[k][:12]] if isinstance(item[k], list) else safe_text(item[k], 180))
                for k in ('path', 'rule', 'expectedIds', 'actualIds') if k in item}
                for item in event['schemaErrors'][:8]]
            while sample_items and len(compact(sample_items).encode()) > 4000:
                sample_items.pop()
            sample = compact(sample_items)
        with self.lock:
            self.pending.append((key, row, sample))

    def error(self, failure):
        room = failure.get('newsroomId') or 'system'
        key = failure.get('journalRunId') or f'system:{room}:{self.clock()[:10]}'
        with self.lock:
            if key not in self.summaries:
                self.summaries[key] = {'id': key, 'newsroomId': room, 'articleId': failure.get('articleId'),
                                       'title': 'Sự kiện hệ thống', 'status': 'error', 'updatedAt': self.clock()}
        self.event(key, {**failure, 'kind': 'error', 'message': failure.get('message') or failure.get('code'),
                         'id': str(uuid4()), 'at': failure.get('at') or self.clock(),
                         'operation': failure.get('kind', 'workflow')})

    def import_article(self, article, room):
        key = run_key(article, room)
        with self.lock:
            if key in self.imported:
                return
            if len(self.imported) >= 10000:
                self.imported.clear()
            self.imported.add(key)
        with self.store.connect() as db:
            if db.execute('SELECT id FROM operation_runs WHERE id=?', (key,)).fetchone():
                return
        self.summary(article, room, historical=True)
        events = [e for e in article.get('trace', []) if not article.get('activityId') or e.get('activityId') == article['activityId']]
        # Reserve room for failures, including errors caught by research helpers.
        for e in events[-150:]:
            self.event(key, e)
        for i, r in enumerate(article.get('supplementalResearch', {}).get('rounds', [])):
            if r.get('errorCode'):
                self.event(key, {'id': key + ':supplement:' + str(i), 'at': r.get('at'), 'node': 'source-curation',
                                 'operation': 'supplemental_research', 'code': r['errorCode'],
                                 'message': r.get('summary'), 'supplementalRound': i + 1})

    @contextmanager
    def discard_room(self, room):
        """Commit room metadata and journal deletion without a concurrent flush."""
        prefixes = (f'{room}:', f'system:{room}:')
        with self.flush_lock, self.lock:
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                yield db
                db.execute('''DELETE FROM operation_events WHERE run_id LIKE ? OR run_id LIKE ?
                              OR run_id IN (SELECT id FROM operation_runs WHERE newsroom_id=?)''',
                           (*(prefix + '%' for prefix in prefixes), room))
                db.execute('DELETE FROM operation_runs WHERE newsroom_id=?', (room,))
            self.summaries = {key: row for key, row in self.summaries.items() if row['newsroomId'] != room}
            self.pending = deque((item for item in self.pending if not item[0].startswith(prefixes)), maxlen=2000)
            self.imported = {key for key in self.imported if not key.startswith(prefixes)}

    def flush(self, *, force_purge=False):
        with self.flush_lock:
            with self.lock:
                summaries, events = self.summaries, list(self.pending)
                self.summaries, self.pending = {}, deque(maxlen=2000)
            if not events and not summaries and not force_purge and self.last_purge and self.clock()[:13] == self.last_purge[:13]:
                return
            try:
                with self.store.connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    for key, row in summaries.items():
                        # Agent counters are incremented from uniquely inserted events.
                        prior = db.execute('SELECT data FROM operation_runs WHERE id=?', (key,)).fetchone()
                        previous = json.loads(prior[0]) if prior else {}
                        row = {**previous, **row}
                        db.execute('INSERT INTO operation_runs VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at, data=excluded.data',
                                   (key, row['newsroomId'], row.get('articleId'), row['updatedAt'], compact(row)))
                    counts, known, aggregates = {}, {}, {}
                    for key, row, sample in events:
                        if key not in counts:
                            saved = db.execute('SELECT id,stored_bytes FROM operation_events WHERE run_id=?', (key,)).fetchall()
                            counts[key] = [len(saved), sum(r[1] for r in saved)]
                            known[key] = {r[0] for r in saved}
                        payload = compact(row)
                        size = len(payload.encode()) + len((sample or '').encode())
                        if row['id'] in known[key]:
                            continue
                        while counts[key][0] >= self.limits['maxEventsPerRun'] or counts[key][1] + size > self.limits['maxRunBytes']:
                            # Preserve a later failure by removing an earlier informational event.
                            disposable = db.execute("SELECT id,stored_bytes FROM operation_events WHERE run_id=? AND level='info' ORDER BY at LIMIT 1", (key,)).fetchone() if row['level'] != 'info' else None
                            if not disposable:
                                self._dropped(db, key)
                                break
                            db.execute('DELETE FROM operation_events WHERE id=?', (disposable[0],))
                            counts[key][0] -= 1
                            counts[key][1] -= disposable[1]
                        if counts[key][0] >= self.limits['maxEventsPerRun'] or counts[key][1] + size > self.limits['maxRunBytes']:
                            continue
                        db.execute('INSERT INTO operation_events VALUES (?,?,?,?,?,?,?,?,?)',
                                   (row['id'], key, row['at'], row['level'], row['code'], row['stage'], payload, sample, size))
                        counts[key][0] += 1
                        counts[key][1] += size
                        known[key].add(row['id'])
                        agent = aggregates.setdefault(key, {}).setdefault(row['agent'] or 'system', {'completed': 0, 'errors': 0, 'durationMs': 0})
                        agent['completed'] += int(row['kind'] == 'completed')
                        agent['errors'] += int(row['level'] == 'error')
                        agent['durationMs'] += row.get('durationMs', 0)
                    for key, agents in aggregates.items():
                        stored = db.execute('SELECT data FROM operation_runs WHERE id=?', (key,)).fetchone()
                        if stored:
                            summary = json.loads(stored[0])
                            for name, values in agents.items():
                                target = summary.setdefault('agents', {}).setdefault(name, {'completed': 0, 'errors': 0, 'durationMs': 0})
                                for field, value in values.items():
                                    target[field] += value
                                summary['errorCount'] = summary.get('errorCount', 0) + values['errors']
                            db.execute('UPDATE operation_runs SET data=? WHERE id=?', (compact(summary), key))
                    # Size caps are enforced on every flush, even during large bursts.
                    self._purge(db)
            except Exception:
                with self.lock:
                    self.summaries = {**summaries, **self.summaries}
                    for item in reversed(events):
                        self.pending.appendleft(item)
                logger.error('Operational journal flush failed; buffered records retained', exc_info=False)

    def _dropped(self, db, key):
        stored = db.execute('SELECT data FROM operation_runs WHERE id=?', (key,)).fetchone()
        if stored:
            row = json.loads(stored[0])
            row['droppedEvents'] = row.get('droppedEvents', 0) + 1
            db.execute('UPDATE operation_runs SET data=? WHERE id=?', (compact(row), key))

    def _purge(self, db):
        current = datetime.fromisoformat(self.clock().replace('Z', '+00:00'))
        cutoff = lambda days: (current - timedelta(days=days)).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
        db.execute('DELETE FROM operation_events WHERE at<?', (cutoff(self.limits['eventsDays']),))
        samples = db.execute('SELECT id,data FROM operation_events WHERE sample IS NOT NULL AND at<?', (cutoff(self.limits['samplesDays']),)).fetchall()
        for eid, data in samples:
            db.execute('UPDATE operation_events SET sample=NULL,stored_bytes=? WHERE id=?', (len(data.encode()), eid))
        rows = db.execute('SELECT r.id,r.newsroom_id,r.updated_at,r.data,COALESCE(s.size,0) FROM operation_runs r LEFT JOIN (SELECT run_id,SUM(stored_bytes) AS size FROM operation_events GROUP BY run_id) s ON s.run_id=r.id ORDER BY r.updated_at DESC,r.id DESC').fetchall()
        room_count, room_bytes, total = {}, {}, 0
        for i, (key, room, at, data, event_bytes) in enumerate(rows):
            size = len(data.encode()) + event_bytes
            room_count[room] = room_count.get(room, 0) + 1
            room_bytes[room] = room_bytes.get(room, 0) + size
            total += size
            if (at < cutoff(self.limits['summariesDays']) or i >= self.limits['maxRuns'] or room_count[room] > self.limits['maxRunsPerRoom']
                    or room_bytes[room] > self.limits['maxRoomBytes'] or total > self.limits['maxTotalBytes']):
                db.execute('DELETE FROM operation_events WHERE run_id=?', (key,))
                db.execute('DELETE FROM operation_runs WHERE id=?', (key,))
                room_bytes[room] -= size
                total -= size
        self.last_purge = self.clock()

    def runs(self, rooms, *, limit=50, offset=0, room=None, problem=False, agent='', since='', until='', q=''):
        self.flush()
        if room:
            rooms = [r for r in rooms if r == room]
        if not rooms:
            return {'runs': [], 'hasMore': False, 'retention': self.limits, 'lastCleanupAt': self.last_purge}
        placeholders = ','.join('?' for _ in rooms)
        with self.store.connect() as db:
            rows = db.execute(f'SELECT data FROM operation_runs WHERE newsroom_id IN ({placeholders}) ORDER BY updated_at DESC,id DESC', tuple(rooms)).fetchall()
        values = [json.loads(r[0]) for r in rows]
        values = [r for r in values if (not since or r['updatedAt'][:10] >= since)
                  and (not until or r['updatedAt'][:10] <= until) and (not q or q.casefold() in r.get('title', '').casefold())
                  and (not agent or agent in r.get('agents', {}))]
        if problem:
            values = [r for r in values if r.get('errorCount') or r.get('unresolved') or r.get('status') in {'failed', 'paused_by_budget'}]
        return {'runs': values[offset:offset + limit], 'hasMore': len(values) > offset + limit,
                'retention': self.limits, 'lastCleanupAt': self.last_purge}

    def detail(self, key, rooms, *, agent=None, level=None):
        self.flush()
        with self.store.connect() as db:
            row = db.execute('SELECT newsroom_id,data FROM operation_runs WHERE id=?', (key,)).fetchone()
            if not row or row[0] not in rooms:
                return None
            events = db.execute('SELECT data,sample FROM operation_events WHERE run_id=? ORDER BY at,id', (key,)).fetchall()
        values = [{**json.loads(data), **({'sample': json.loads(sample)} if sample else {})} for data, sample in events]
        values = [v for v in values if (not agent or v['agent'] == agent) and (not level or v['level'] == level)]
        return {'run': json.loads(row[1]), 'events': values}

    def errors(self):
        self.flush()
        with self.store.connect() as db:
            rows = db.execute("SELECT e.data,r.data FROM operation_events e JOIN operation_runs r ON r.id=e.run_id WHERE e.level='error' ORDER BY e.at DESC LIMIT 200").fetchall()
        return [{**json.loads(e), 'kind': 'api' if json.loads(e)['operation'] == 'api' else 'workflow',
                 'articleId': json.loads(r).get('articleId'), 'newsroomId': json.loads(r)['newsroomId']} for e, r in rows]

    def rooms(self):
        self.flush()
        with self.store.connect() as db:
            return [r[0] for r in db.execute('SELECT DISTINCT newsroom_id FROM operation_runs')]


class ErrorLogView:
    """Compatibility view for existing admin consumers, backed by the journal."""
    def __init__(self, journal): self.journal = journal
    def appendleft(self, value): self.journal.error(value)
    def copy(self): return self.journal.errors()
