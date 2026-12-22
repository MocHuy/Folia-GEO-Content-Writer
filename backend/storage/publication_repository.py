"""Durable N5 contracts. All writes use short SQLite transactions, never network I/O."""
import copy
import hashlib
import json
import time
from uuid import uuid4

from backend.agent.content import content_hash, now
from backend.agent.retrieval import digest
from backend.api.errors import ApiError
from backend.domains.editorial.revisions import is_completed_draft


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def revision_data(article, brand):
    fields = ('id', 'title', 'excerpt', 'keyword', 'intent', 'content', 'faq', 'steps',
              'aiDisclosure', 'engine', 'model', 'createdBy', 'contentVersion',
              'createdAt', 'contentModifiedAt', 'legacyImported', 'legacyContentHash',
              'metaDescription', 'secondaryKeywords', 'targetPrompts', 'citations', 'outline', 'writerMissingInfo',
              'evidenceSources', 'sourceIds', 'articleSources', 'evidenceHistory')
    data = {key: copy.deepcopy(article[key]) for key in fields if key in article}
    data['contentHash'] = content_hash(article)
    data['brand'] = copy.deepcopy(brand)
    # JSONB does not preserve object key order across reloads.
    data['brandHash'] = digest(brand, sort_keys=True)
    data['revisionId'] = 'rev-' + digest({
        'articleId': article['id'], 'version': article.get('contentVersion', 0),
        'contentHash': data['contentHash'], 'brandHash': data['brandHash'],
    })
    return data


class N5Repository:
    def __init__(self, store):
        self.store = store
        if getattr(store, "managed_schema", False):
            return
        with store.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS n5_meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
                INSERT OR IGNORE INTO n5_meta VALUES ('generation', 0);
                CREATE TABLE IF NOT EXISTS n5_revisions (
                    id TEXT PRIMARY KEY, article_id TEXT NOT NULL, version INTEGER NOT NULL,
                    created_at TEXT NOT NULL, data TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS n5_revision_article ON n5_revisions(article_id, version);
                CREATE TABLE IF NOT EXISTS n5_records (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, article_id TEXT NOT NULL,
                    created_at TEXT NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS n5_jobs (
                    id TEXT PRIMARY KEY, kind TEXT NOT NULL, scope TEXT NOT NULL,
                    state TEXT NOT NULL, lease_until REAL NOT NULL DEFAULT 0,
                    data TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS n5_job_scope ON n5_jobs(scope, state);
                CREATE TABLE IF NOT EXISTS n5_attempts (
                    id TEXT PRIMARY KEY, job_id TEXT NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS n5_audit (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS n5_brand_profiles (
                    id TEXT NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY(id,version));
                CREATE TRIGGER IF NOT EXISTS n5_brand_no_update BEFORE UPDATE ON n5_brand_profiles
                    BEGIN SELECT RAISE(ABORT, 'immutable brand profile'); END;
                CREATE TRIGGER IF NOT EXISTS n5_brand_no_delete BEFORE DELETE ON n5_brand_profiles
                    BEGIN SELECT RAISE(ABORT, 'immutable brand profile'); END;
                CREATE TRIGGER IF NOT EXISTS n5_revision_no_update BEFORE UPDATE ON n5_revisions
                    BEGIN SELECT RAISE(ABORT, 'immutable revision'); END;
                CREATE TRIGGER IF NOT EXISTS n5_revision_no_delete BEFORE DELETE ON n5_revisions
                    BEGIN SELECT RAISE(ABORT, 'immutable revision'); END;
                CREATE TRIGGER IF NOT EXISTS n5_record_no_update BEFORE UPDATE ON n5_records
                    BEGIN SELECT RAISE(ABORT, 'immutable record'); END;
                CREATE TRIGGER IF NOT EXISTS n5_record_no_delete BEFORE DELETE ON n5_records
                    BEGIN SELECT RAISE(ABORT, 'immutable record'); END;
                CREATE TRIGGER IF NOT EXISTS n5_audit_no_update BEFORE UPDATE ON n5_audit
                    BEGIN SELECT RAISE(ABORT, 'append-only audit'); END;
                CREATE TRIGGER IF NOT EXISTS n5_audit_no_delete BEFORE DELETE ON n5_audit
                    BEGIN SELECT RAISE(ABORT, 'append-only audit'); END;
            ''')

    def capture(self, db, article, brand):
        revision = revision_data(article, brand)
        db.execute('INSERT INTO n5_revisions (id, article_id, version, created_at, data) VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO NOTHING',
                   (revision['revisionId'], article['id'], article.get('contentVersion', 0), now(), encode(revision)))
        if is_completed_draft(article):
            completed = {'id': 'draft-completed:' + revision['revisionId'], 'at': now(),
                         'revisionId': revision['revisionId']}
            db.execute('INSERT INTO n5_records (id, kind, article_id, created_at, data) VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO NOTHING',
                       (completed['id'], 'draft-completed', article['id'], completed['at'], encode(completed)))
        return revision

    def revisions(self, article_id):
        with self.store.connect() as db:
            return [json.loads(row[0]) for row in db.execute(
                'SELECT data FROM n5_revisions WHERE article_id=? ORDER BY rowid', (article_id,))]

    def revision(self, revision_id):
        with self.store.connect() as db:
            row = db.execute('SELECT data FROM n5_revisions WHERE id=?', (revision_id,)).fetchone()
        if not row:
            raise ApiError(404, 'Không tìm thấy phiên bản.')
        return json.loads(row[0])

    def record(self, kind, article_id, value, db=None):
        result = {'id': str(uuid4()), 'at': now(), **copy.deepcopy(value)}
        if db is None:
            with self.store.connect() as conn:
                return self.record(kind, article_id, result, conn)
        db.execute('INSERT INTO n5_records (id,kind,article_id,created_at,data) VALUES (?, ?, ?, ?, ?)',
                   (result['id'], kind, article_id, result['at'], encode(result)))
        return result

    def records(self, kind, article_id):
        with self.store.connect() as db:
            return [json.loads(row[0]) for row in db.execute(
                'SELECT data FROM n5_records WHERE kind=? AND article_id=? ORDER BY rowid', (kind, article_id))]

    def records_by_kinds(self, kinds, article_id, *, db=None):
        result = {kind: [] for kind in kinds}
        if not kinds:
            return result
        if db is None:
            with self.store.connect() as conn:
                return self.records_by_kinds(kinds, article_id, db=conn)
        placeholders = ','.join('?' for _ in kinds)
        for kind, raw in db.execute(
            f'SELECT kind, data FROM n5_records WHERE article_id=? AND kind IN ({placeholders}) ORDER BY rowid',
            (article_id, *kinds),
        ):
            result[kind].append(json.loads(raw))
        return result

    def audit(self, actor, action, decision, db=None, **fields):
        item = {'at': now(), 'actor': actor, 'action': action, 'decision': decision, **fields}
        if db is None:
            with self.store.connect() as conn:
                return self.audit(actor, action, decision, conn, **fields)
        db.execute('INSERT INTO n5_audit(at,data) VALUES (?,?)', (item['at'], encode(item)))
        return item

    def audits(self, article_id=None):
        with self.store.connect() as db:
            rows = [json.loads(row[0]) for row in db.execute('SELECT data FROM n5_audit ORDER BY seq')]
        return [item for item in rows if not article_id or item.get('articleId') == article_id]

    @staticmethod
    def _read_job(db, job_id):
        row = db.execute('SELECT data FROM n5_jobs WHERE id=?', (job_id,)).fetchone()
        if not row:
            raise ApiError(404, 'Không tìm thấy job.')
        return json.loads(row[0])

    @staticmethod
    def _write_job(db, job):
        db.execute('UPDATE n5_jobs SET state=?,lease_until=?,data=? WHERE id=?',
                   (job['state'], job.get('leaseUntil', 0), encode(job), job['id']))

    def job(self, job_id):
        with self.store.connect() as db:
            return self._read_job(db, job_id)

    def jobs(self, kind, article_id=None, *, db=None):
        if db is None:
            with self.store.connect() as conn:
                return self.jobs(kind, article_id, db=conn)
        items = [json.loads(row[0]) for row in db.execute(
            'SELECT data FROM n5_jobs WHERE kind=? ORDER BY rowid', (kind,))]
        return [item for item in items if not article_id or item['payload'].get('articleId') == article_id]

    def enqueue(self, *, kind, scope, key, payload, actor, approved=False, db=None):
        """Same key must have the same input. Caller chooses a new key for a new task."""
        if db is None:
            with self.store.connect() as conn:
                conn.execute('BEGIN IMMEDIATE')
                return self.enqueue(kind=kind, scope=scope, key=key, payload=payload,
                                    actor=actor, approved=approved, db=conn)
        job_id = 'job-' + digest({'kind': kind, 'key': key})
        row = db.execute('SELECT data FROM n5_jobs WHERE id=?', (job_id,)).fetchone()
        if row:
            job = json.loads(row[0])
            if job['payloadHash'] != digest(payload) or job['scope'] != scope:
                raise ApiError(409, 'Khóa job đã dùng cho đầu vào khác.')
            return job
        job = {'id': job_id, 'kind': kind, 'scope': scope, 'payload': copy.deepcopy(payload),
               'payloadHash': digest(payload), 'state': 'queued' if approved else 'awaiting_approval',
               'createdBy': actor, 'createdAt': now(), 'attempt': 0, 'checkpoint': None,
               'result': None, 'error': None, 'leaseUntil': 0}
        db.execute('INSERT INTO n5_jobs (id,kind,scope,state,lease_until,data) VALUES (?,?,?,?,?,?)',
                   (job_id, kind, scope, job['state'], 0, encode(job)))
        self.audit(actor, 'enqueue', job['state'], db, jobId=job_id,
                   articleId=payload.get('articleId'), revisionId=payload.get('revisionId'))
        return job

    def transition(self, job_id, expected, state, *, actor, updates=None, db=None):
        if db is None:
            with self.store.connect() as conn:
                conn.execute('BEGIN IMMEDIATE')
                return self.transition(job_id, expected, state, actor=actor, updates=updates, db=conn)
        job = self._read_job(db, job_id)
        if job['state'] not in expected:
            raise ApiError(409, 'Job đã đổi trạng thái; tải lại trước khi thao tác.')
        # Payload and scope cannot be changed after a decision.
        if set(updates or {}) - {'approval', 'result', 'error', 'checkpoint', 'leaseUntil'}:
            raise ValueError('Invalid job update')
        job.update(updates or {}, state=state)
        self._write_job(db, job)
        self.audit(actor, 'job-state', state, db, jobId=job_id,
                   articleId=job['payload'].get('articleId'), revisionId=job['payload'].get('revisionId'),
                   site=job['payload'].get('site'), actionType=job['payload'].get('action'),
                   url=(job.get('result') or {}).get('url') if isinstance(job.get('result'), dict) else None)
        return job

    def claim(self, job_id, worker, lease_seconds=60, clock=None):
        timestamp = time.time() if clock is None else clock
        if not 1 <= lease_seconds <= 3600:
            raise ValueError('lease_seconds must be 1..3600')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            job = self._read_job(db, job_id)
            if job['state'] != 'queued':
                raise ApiError(409, 'Job chưa sẵn sàng hoặc đang được xử lý.')
            busy = db.execute("SELECT id FROM n5_jobs WHERE scope=? AND id<>? AND state IN ('running','uncertain')",
                              (job['scope'], job_id)).fetchone()
            if busy:
                raise ApiError(409, 'Đích này có job đang chạy hoặc chưa rõ kết quả.')
            token = str(uuid4())
            job.update(state='running', leaseUntil=timestamp + lease_seconds, leaseToken=token,
                       worker=worker, attempt=job['attempt'] + 1)
            self._write_job(db, job)
            db.execute('INSERT INTO n5_attempts (id,job_id,data) VALUES (?,?,?)',
                       (token, job_id, encode({'number': job['attempt'], 'worker': worker, 'startedAt': now()})))
            self.audit(worker, 'claim', 'running', db, jobId=job_id,
                       articleId=job['payload'].get('articleId'))
            return job

    def finish(self, job_id, token, *, state='succeeded', result=None, error=None, checkpoint=None, clock=None):
        timestamp = time.time() if clock is None else clock
        if state not in {'succeeded', 'failed', 'uncertain', 'queued'}:
            raise ValueError('Invalid result state')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            job = self._read_job(db, job_id)
            if job['state'] != 'running' or job.get('leaseToken') != token or job['leaseUntil'] <= timestamp:
                raise ApiError(409, 'Lease đã hết hạn hoặc kết quả thuộc lần chạy cũ.')
            job.update(state=state, result=result, error=error, checkpoint=checkpoint, leaseUntil=0)
            self._write_job(db, job)
            started = json.loads(db.execute('SELECT data FROM n5_attempts WHERE id=?', (token,)).fetchone()[0])
            db.execute('UPDATE n5_attempts SET data=? WHERE id=?',
                       (encode({**started, 'finishedAt': now(), 'state': state, 'result': result,
                                'error': error, 'checkpoint': checkpoint}), token))
            self.audit(job['worker'], 'finish', state, db, jobId=job_id,
                       articleId=job['payload'].get('articleId'), revisionId=job['payload'].get('revisionId'),
                       site=job['payload'].get('site'), actionType=job['payload'].get('action'),
                       remoteId=(result or {}).get('remoteId') if isinstance(result, dict) else None,
                       url=(result or {}).get('url') if isinstance(result, dict) else None)
            return job

    def recover(self, clock=None):
        timestamp = time.time() if clock is None else clock
        recovered = []
        with self.store.connect() as db:
            # Fast read-only precheck avoids taking a write lock when no lease has expired.
            if not db.execute("SELECT 1 FROM n5_jobs WHERE state='running' AND lease_until<=? LIMIT 1", (timestamp,)).fetchone():
                return recovered
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute("SELECT data FROM n5_jobs WHERE state='running' AND lease_until<=?", (timestamp,)).fetchall()
            for row in rows:
                job = json.loads(row[0])
                job.update(state='uncertain' if job['kind'] == 'wordpress' else 'queued', leaseUntil=0,
                           error='Worker lease expired; reconcile before resending.' if job['kind'] == 'wordpress' else 'Worker lease expired.')
                self._write_job(db, job)
                attempt = db.execute('SELECT data FROM n5_attempts WHERE id=?', (job.get('leaseToken'),)).fetchone()
                if attempt:
                    db.execute('UPDATE n5_attempts SET data=? WHERE id=?',
                               (encode({**json.loads(attempt[0]), 'state': 'expired', 'finishedAt': now()}), job['leaseToken']))
                self.audit('recovery', 'lease-expired', job['state'], db, jobId=job['id'],
                           articleId=job['payload'].get('articleId'))
                recovered.append(job)
        return recovered

    def heartbeat(self, job_id, token, *, checkpoint=None, lease_seconds=60, clock=None):
        """N2 may persist progress/usage and extend its lease during long batches."""
        timestamp = time.time() if clock is None else clock
        if not 1 <= lease_seconds <= 3600:
            raise ValueError('lease_seconds must be 1..3600')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            job = self._read_job(db, job_id)
            if job['state'] != 'running' or job.get('leaseToken') != token or job['leaseUntil'] <= timestamp:
                raise ApiError(409, 'Không gia hạn lease đã hết hạn hoặc thuộc worker khác.')
            job.update(leaseUntil=timestamp + lease_seconds, checkpoint=copy.deepcopy(checkpoint))
            self._write_job(db, job)
            return job

    def attempts(self, job_id):
        with self.store.connect() as db:
            return [json.loads(row[0]) for row in db.execute('SELECT data FROM n5_attempts WHERE job_id=? ORDER BY rowid', (job_id,))]

    def brand_versions(self, profile_id=None):
        with self.store.connect() as db:
            if profile_id:
                rows = db.execute('SELECT data FROM n5_brand_profiles WHERE id=? ORDER BY version', (profile_id,))
            else:
                rows = db.execute('SELECT data FROM n5_brand_profiles ORDER BY rowid')
            return [json.loads(row[0]) for row in rows]

    def brand_profile(self, profile_id, version, db=None):
        if db is None:
            with self.store.connect() as conn:
                return self.brand_profile(profile_id, version, conn)
        row = db.execute('SELECT data FROM n5_brand_profiles WHERE id=? AND version=?', (profile_id, version)).fetchone()
        if not row:
            raise ApiError(404, 'Không tìm thấy phiên bản BrandProfile.')
        return json.loads(row[0])

    def save_brand_profile(self, profile, *, expected_version, actor, origin, analysis=None, submitted=None):
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            latest = db.execute('SELECT COALESCE(MAX(version),0) FROM n5_brand_profiles WHERE id=?', (profile['id'],)).fetchone()[0]
            if latest != expected_version or profile['version'] != latest + 1:
                raise ApiError(409, 'BrandProfile đã đổi phiên bản; tải lại trước khi lưu.')
            item = {'profile': copy.deepcopy(profile), 'profileHash': hashlib.sha256(encode(profile).encode('utf-8')).hexdigest(),
                    'createdBy': actor, 'createdAt': now(), 'origin': origin,
                    'analysis': copy.deepcopy(analysis), 'submittedProfile': copy.deepcopy(submitted)}
            db.execute('INSERT INTO n5_brand_profiles (id,version,data) VALUES (?,?,?)', (profile['id'], profile['version'], encode(item)))
            self.audit(actor, 'brand-profile-save', 'candidate', db,
                       profileRef={'id': profile['id'], 'version': profile['version']}, origin=origin)
            return item
