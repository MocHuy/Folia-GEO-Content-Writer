"""Run B03 generation, saving and B04 dedup as one server job per newsroom.

Before 12/12/2026 the browser held this chain: it waited for the 30 questions, then asked the server
to save and filter them. A reload lost the questions after the tokens were spent. The job now lives
in a thread here and its state in the workspace database, so any page can read it back.
"""
import json
import logging
import threading
from datetime import datetime, timezone
from uuid import uuid4

from .errors import ApiError
from ..domains.brand.prompt_generation import PromptGenerationError, generate_prompts

LOGGER = logging.getLogger(__name__)
RUNNING = ('activating', 'generating', 'deduping')
INTERRUPTED = 'Máy chủ khởi động lại khi đang sinh câu hỏi nên lượt này dừng giữa chừng. Bấm Thử lại để sinh lại.'


def now():
    return datetime.now(timezone.utc).isoformat()


class PromptJobs:
    """One running job at a time. `active` holds the job of this process; a running row that is not
    the active one belongs to a process that stopped, and is closed as interrupted when read."""

    def __init__(self, store, b04, brand_profiles, client, save_plan=None, suggest_name=None):
        self.store, self.b04, self.brand_profiles = store, b04, brand_profiles
        self.client, self.save_plan, self.suggest_name = client, save_plan, suggest_name
        self.lock = threading.RLock()
        self.active = None
        self.thread = None
        if getattr(store, 'managed_schema', False):
            return
        with store.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS prompt_jobs (id TEXT PRIMARY KEY, phase TEXT NOT NULL, data TEXT NOT NULL)')

    def latest(self):
        with self.lock:
            with self.store.connect() as db:
                row = db.execute('SELECT data FROM prompt_jobs ORDER BY rowid DESC LIMIT 1').fetchone()
            job = json.loads(row[0]) if row else None
            if job and job['phase'] in RUNNING and job['id'] != self.active:
                job = self.interrupt(job)
            return job

    def interrupt(self, job):
        if job.get('inputKey'):
            # The questions are saved; only the filtering stopped. Its run can be started again there.
            self.b04.interrupt('job-' + job['id'])
            return self.update(job, phase='needs_review')
        return self.update(job, phase='error', error=INTERRUPTED)

    def update(self, job, **fields):
        job.update(fields, updatedAt=now())
        with self.store.connect() as db:
            db.execute('UPDATE prompt_jobs SET phase=?,data=? WHERE id=?',
                       (job['phase'], json.dumps(job, ensure_ascii=False), job['id']))
        return job

    def start(self, profile_id, version, body, user):
        self.brand_profiles.admin(user)
        if not {'topics'} <= set(body) <= {'topics', 'activate'} or not isinstance(body.get('activate', False), bool):
            raise ApiError(400, 'Chỉ nhận danh sách chủ đề cho phiên bản hồ sơ đã lưu.')
        topics = body['topics']
        if (not isinstance(topics, list) or not 1 <= len(topics) <= 3
                or not all(isinstance(t, str) and t.strip() and len(t) <= 160 for t in topics)):
            raise ApiError(400, 'Nhập 1 đến 3 chủ đề, mỗi chủ đề tối đa 160 ký tự.')
        path = f'brand-profiles/{profile_id}/versions/{version}'
        record = self.brand_profiles.dispatch(path, 'GET', {}, user)
        with self.lock:
            current = self.latest()
            if current and current['phase'] in RUNNING:
                # A second click or tab follows the same run instead of paying for another one.
                return current
            job = dict(id=uuid4().hex, phase='activating' if body.get('activate') else 'generating',
                       topics=topics, profile=dict(id=profile_id, version=version),
                       startedBy=user['username'], startedAt=now(), updatedAt=now())
            with self.store.connect() as db:
                db.execute('INSERT INTO prompt_jobs (id,phase,data) VALUES (?,?,?)',
                           (job['id'], job['phase'], json.dumps(job, ensure_ascii=False)))
            self.active = job['id']
            answer = dict(job)
            self.thread = threading.Thread(target=self.run, args=(job, record['profile'], path, user), daemon=True)
            self.thread.start()
            return answer

    def run(self, job, profile, path, user):
        try:
            if job['phase'] == 'activating':
                self.activate(path, user)
                self.update(job, phase='generating')
            result = generate_prompts(profile, job['topics'], self.client(), plan_with_model=True, review_quality=True)
            self.keep_plan(job, result)
            self.finish(job, profile, result, user)
        except PromptGenerationError as error:
            failure = error.as_dict()
            self.keep_plan(job, failure)
            self.update(job, phase='error', error=failure['error']['message'], failure=failure)
        except Exception as error:
            if not isinstance(error, ApiError):
                LOGGER.exception('Prompt job %s failed', job['id'])
            message = error.message if isinstance(error, ApiError) else 'Chưa hoàn tất việc sinh bộ câu hỏi.'
            # Once the questions are saved, the questions page shows them and can filter them again.
            fields = dict(phase='needs_review') if job.get('inputKey') else dict(phase='error', error=message)
            try:
                self.update(job, **fields)
            except Exception:
                LOGGER.exception('Prompt job %s state not saved', job['id'])
        finally:
            with self.lock:
                if self.active == job['id']:
                    self.active = None

    def activate(self, path, user):
        try:
            preview = self.brand_profiles.dispatch(path + '/preview', 'GET', {}, user)
            if preview['canActivate']:
                self.brand_profiles.dispatch(path + '/activate', 'POST',
                                             dict(confirm=True, expectedBrandHash=preview['baseBrandHash']), user)
        except ApiError:
            pass  # The saved profile version is enough to generate questions.

    def finish(self, job, profile, result, user):
        prompts = (result.get('prompt_set') or {}).get('prompts') or []
        if not result['report']['passed'] or not prompts:
            raise ApiError(502, 'Bộ câu hỏi sinh ra chưa đạt đủ tiêu chí quy tắc. Bạn có thể thử lại.')
        name = self.suggest_name(job['topics'], (profile.get('attributes') or {}).get('name') or '', self.client()) \
            if self.suggest_name else None
        saved = self.b04.dispatch('b04/inputs', 'POST', dict(
            brand=profile, prompt_set=result['prompt_set'], origin='user_supplied',
            **(dict(set_name=name) if name else {})), user)
        self.update(job, phase='deduping', inputKey=saved['key'], promptCount=len(prompts))
        run = self.b04.dispatch('b04/runs', 'POST', dict(
            input_key=saved['key'], request_id='job-' + job['id'], max_refills=3, refill_policy='automatic',
            confirm_provider=True), user)
        self.update(job, phase='done' if run['status'] == 'passed' else 'needs_review')

    def keep_plan(self, job, result):
        if self.save_plan:
            self.save_plan(job['profile']['id'], job['profile']['version'], job['topics'], result)
