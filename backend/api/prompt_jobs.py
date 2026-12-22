"""Run B03 generation, saving and B04 dedup as one server job per newsroom.

Before 12/12/2026 the browser held this chain: it waited for the 30 questions, then asked the server
to save and filter them. A reload lost the questions after the tokens were spent. The job now lives
in a thread here and its state in the workspace database, so any page can read it back.
"""
import copy
import json
from collections import Counter
import logging
import threading
from datetime import datetime, timezone
from uuid import uuid4

from .errors import ApiError
from ..domains.brand.prompt_generation import (
    INTENTS, PromptGenerationError, check_prompt_set, content_failure, generate_prompts, normalized, off_topic_buying,
    prepare_inputs, waived_criteria,
)
from ..domains.brand.prompt_intent import review_intents
from ..domains.brand.prompt_refill import generate_refill_candidates, plan_refill
from ..domains.brand.prompt_review import CRITERIA, review_candidates

LOGGER = logging.getLogger(__name__)
RUNNING = ('activating', 'generating', 'deduping')
# A set that fails its checks is written again from a new plan before the job gives up (13/12/2026: 3 of 6
# trial sets stopped). The checks are the same. Only content that fell short counts (content_failure): a reply
# that breaks its schema gets two corrections and is then reported, as the assignment asks.
RESTARTS = 1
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
        if not {'topics'} <= set(body) <= {'topics', 'activate', 'reuse'} or not isinstance(body.get('activate', False), bool):
            raise ApiError(400, 'Chỉ nhận danh sách chủ đề cho phiên bản hồ sơ đã lưu.')
        topics = body['topics']
        if (not isinstance(topics, list) or not 1 <= len(topics) <= 3
                or not all(isinstance(t, str) and t.strip() and len(t) <= 160 for t in topics)):
            raise ApiError(400, 'Nhập 1 đến 3 chủ đề, mỗi chủ đề tối đa 160 ký tự.')
        topics = [' '.join(topic.split()) for topic in topics]
        if len({topic.casefold() for topic in topics}) != len(topics):
            raise ApiError(400, 'Các chủ đề được chọn phải khác nhau.')
        path = f'brand-profiles/{profile_id}/versions/{version}'
        record = self.brand_profiles.dispatch(path, 'GET', {}, user)
        with self.lock:
            current = self.latest()
            if current and current['phase'] in RUNNING:
                # A second click or tab follows the same run instead of paying for another one.
                return current
            reuse = body.get('reuse')
            kept = self.load_reusable(reuse, record['profile'], topics, user) if reuse is not None else []
            job = dict(id=uuid4().hex, phase='activating' if body.get('activate') else 'generating',
                       topics=topics, profile=dict(id=profile_id, version=version),
                       startedBy=user['username'], startedAt=now(), updatedAt=now())
            if kept:
                job['reuse'] = reuse
            with self.store.connect() as db:
                db.execute('INSERT INTO prompt_jobs (id,phase,data) VALUES (?,?,?)',
                           (job['id'], job['phase'], json.dumps(job, ensure_ascii=False)))
            self.active = job['id']
            answer = dict(job)
            self.thread = threading.Thread(target=self.run, args=(job, record['profile'], path, user, kept), daemon=True)
            self.thread.start()
            return answer

    def load_reusable(self, reuse, profile, topics, user):
        if (not isinstance(reuse, dict) or set(reuse) != {'sourceKey', 'promptIds'}
                or not isinstance(reuse['sourceKey'], str) or len(reuse['sourceKey']) != 64
                or not isinstance(reuse['promptIds'], list) or not 1 <= len(reuse['promptIds']) <= 30
                or not all(isinstance(key, str) and 1 <= len(key) <= 128 for key in reuse['promptIds'])
                or len(set(reuse['promptIds'])) != len(reuse['promptIds'])):
            raise ApiError(400, 'Danh sách câu hỏi cũ không hợp lệ.')
        source = next((row for row in self.b04.dispatch('b04/inputs', 'GET', {}, user)
                       if row['key'] == reuse['sourceKey']), None)
        ref = dict(id=profile['id'], version=profile['version'])
        if (not source or source['prompt_set']['brand_profile'] != ref
                or source['prompt_set']['version'] <= 1
                or not any(run.get('output_key') == source['key'] and run.get('status') == 'passed'
                           for run in self.b04.dispatch('b04/runs', 'GET', {}, user))):
            raise ApiError(400, 'Bộ câu hỏi cũ phải đã lọc trùng và thuộc hồ sơ hiện tại.')
        ids = set(reuse['promptIds'])
        kept = [copy.deepcopy(row) for row in source['prompt_set']['prompts'] if row['id'] in ids]
        names = {topic.casefold(): topic for topic in topics}
        for row in kept:
            topic = names.get(' '.join(row['topic'].split()).casefold())
            if topic is None:
                raise ApiError(400, 'Câu hỏi cũ phải thuộc một chủ đề đang chọn.')
            row['topic'] = topic
        if ids != {row['id'] for row in kept}:
            raise ApiError(400, 'Có câu hỏi không thuộc bộ cũ đã chọn.')
        missing_topics = set(topics) - {row['topic'] for row in kept}
        counts = Counter(row['intent'] for row in kept)
        shortfall = sum(max(0, 5 - counts[intent]) for intent in INTENTS)
        if max(len(missing_topics), shortfall) > 30 - len(kept):
            raise ApiError(400, 'Bỏ chọn bớt câu cũ để đủ chỗ cho các chủ đề và ý định còn thiếu.')
        return kept

    def generate_reused(self, job, profile, kept):
        topics = job['topics']
        saved = dict(schema_version='1.0.0', id='prompts-' + job['id'], version=1,
                     brand_profile=job['profile'], topics=topics, errors=[], prompts=kept)
        count = 30 - len(kept)
        rules = check_prompt_set(saved, profile, topics)
        if not count and rules['passed']:
            return dict(prompt_set=saved, report=rules)
        plan = first_plan = plan_refill(kept, rules)
        if not plan or plan['count'] != count:
            raise ApiError(400, 'Không thể giữ các câu đã chọn trong bộ 30 câu đạt quy tắc. Hãy bỏ chọn bớt.')
        client = self.client()
        # New questions that passed every check stay while the next try writes the ones still missing.
        fresh, issues, feedback, turned_down = [], [], [], {}
        reserved = {row['id'] for row in kept}
        for _ in range(3):
            rows = [*kept, *fresh]
            try:
                batch = generate_refill_candidates(profile, topics, rows, client, count=plan['count'], deficits=plan,
                    reserved_ids=reserved, removed_prompts=list(turned_down.values()), previous_issues=issues,
                    review_feedback=feedback)
            except PromptGenerationError as error:
                issues, feedback = error.issues, []
                refused = getattr(error, 'rejected', None) or []
                turned_down.update({row['id']: row for row in refused})
                reserved |= {row['id'] for row in refused}
                continue
            refused = batch.get('rejected') or []
            turned_down.update({row['id']: row for row in refused})
            reserved |= {row['id'] for row in [*batch['prompts'], *refused]}
            seen = {normalized(row['text']) for row in [*rows, *turned_down.values()]}
            new = []
            for row in batch['prompts']:
                if normalized(row['text']) in seen:
                    turned_down[row['id']] = row
                else:
                    seen.add(normalized(row['text']))
                    new.append(row)
            accepted, feedback = self.review_new(profile, topics, rows, new, client)
            turned_down.update({row['id']: row for row in new if row not in accepted})
            fresh += accepted
            merged = dict(saved, prompts=[*kept, *fresh])
            rules = check_prompt_set(merged, profile, topics)
            missing_topics = set(topics) - {row['topic'] for row in merged['prompts']}
            if rules['passed'] and len(merged['prompts']) == 30 and not missing_topics:
                return dict(prompt_set=merged, report=rules)
            issues = [*batch.get('issues', []), *rules['issues']]
            following = plan_refill(merged['prompts'], rules)
            if following and following['target_total'] == 30:
                plan = following
            else:  # These new questions cannot complete a valid set of 30, so write all of them again.
                fresh, plan = [], first_plan
        raise ApiError(502, 'Chưa sinh đủ câu mới đạt quy tắc, ý định và chất lượng. Các câu trong bộ cũ vẫn nguyên vẹn.')

    @staticmethod
    def review_new(profile, topics, rows, new, client):
        """The intent and quality readings B03 gives every question. Returns the accepted ones and feedback on the rest."""
        if not new:
            return [], []
        batch_sz = 10 if getattr(client, 'base_url', None) else None
        intents = review_intents(new, client, {}, batch_size=batch_sz)
        if intents['error']:
            raise ApiError(502, 'Chưa kiểm tra được ý định của câu mới. Các câu trong bộ cũ vẫn nguyên vẹn.')
        feedback = [dict(id=new[row['index']]['id'], failed_checks=['intent'], uncertain_checks=[])
                    for row in intents['judgments'] if row['observed_intent'] != row['expected_intent']]
        wrong = {row['id'] for row in feedback}
        batch = [row for row in new if row['id'] not in wrong]
        if not batch:
            return [], feedback
        review = review_candidates(dict(attributes=prepare_inputs(profile, topics)), rows, batch, client, batch_size=batch_sz)
        if review['error']:
            raise ApiError(502, 'Chưa kiểm tra được chất lượng của câu mới. Các câu trong bộ cũ vẫn nguyên vẹn.')
        judged = {row['id']: row for row in review['judgments']}
        accepted = [row for row in batch if row['id'] in review['accepted_ids']
                    or waived_criteria(row, judged[row['id']], profile, topics)]
        feedback += [dict(id=row['id'], failed_checks=[key for key in CRITERIA if judged[row['id']][key] == 'fail'],
                          uncertain_checks=[key for key in CRITERIA if judged[row['id']][key] == 'uncertain'])
                     for row in batch if row not in accepted]
        return accepted, feedback

    def run(self, job, profile, path, user, kept=None):
        try:
            if job['phase'] == 'activating':
                self.activate(path, user)
                self.update(job, phase='generating')
            result = self.generate_reused(job, profile, kept) if kept else self.generate(job, profile)
            if not kept:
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

    def generate(self, job, profile):
        avoid = []
        while True:
            try:
                client = self.client()
                fast = bool(getattr(client, 'base_url', None))
                return generate_prompts(
                    profile, job['topics'], client,
                    plan_with_model=True, review_quality=True,
                    avoid_buying=avoid, parallel_reviews=True,
                    fast_mode=fast,
                    on_stage=lambda stage, pct, label: self.update(
                        job, subStage=stage, progress=pct, statusLabel=label
                    ),
                )
            except PromptGenerationError as error:
                failure = error.as_dict()
                if not content_failure(failure) or job.get('restarts', 0) >= RESTARTS:
                    raise
                # The new plan keeps buying questions away from topics that could not hold them.
                avoid = off_topic_buying(failure)
                self.keep_plan(job, failure)
                self.update(job, restarts=job.get('restarts', 0) + 1)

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
        payload = dict(brand=profile, prompt_set=result['prompt_set'], origin='user_supplied',
                       **(dict(set_name=name) if name else {}))
        reuse_ids = (job.get('reuse') or {}).get('promptIds', [])
        saved = (self.b04.import_input(payload, reuse_ids=reuse_ids) if reuse_ids else
                 self.b04.dispatch('b04/inputs', 'POST', payload, user))
        self.update(job, phase='deduping', inputKey=saved['key'], promptCount=len(prompts))
        run = self.b04.run(dict(
            input_key=saved['key'], request_id='job-' + job['id'], max_refills=3, refill_policy='automatic',
            confirm_provider=True), user, fresh=True)
        self.update(job, phase='done' if run['status'] == 'passed' else 'needs_review')

    def keep_plan(self, job, result):
        if self.save_plan:
            self.save_plan(job['profile']['id'], job['profile']['version'], job['topics'], result)
