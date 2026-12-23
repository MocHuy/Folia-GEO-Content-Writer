"""N5 backend boundary. Network calls are deliberately outside the workspace lock."""
import copy
import html
import re

from backend.security.auth import account_matches, can_publish_wordpress, require_wordpress_publisher
from backend.agent.article_text import has_phrase
from backend.agent.content import content_hash, evidence_hash, invalidate, now, reasons, touch
from backend.domains.editorial.approval_gate import approve as approve_local
from backend.agent.retrieval import digest
from backend.api.errors import ApiError, text
from backend.storage.publication_repository import revision_data
from backend.domains.editorial.revisions import completed_revisions
from backend.domains.publishing.schema import generate, generate_with_client, profile, structure_errors, validate
from backend.domains.publishing.related_links import link_candidates
from backend.integrations.wordpress.posts import WordPressPosts, UncertainWrite, metadata_id, remote_fingerprint
from backend.integrations.wordpress.renderer import render
from backend.domains.publishing.contracts import PUBLICATION_POLICY, editor_gate_errors


def require(user, *roles):
    if not user or (user.get('role') != 'owner' and user.get('role') not in roles):
        raise ApiError(403, 'Tài khoản không có quyền thực hiện thao tác N5 này.')


from backend.domains.publishing.publishing_service import (
    calculate_report_binding as report_binding,
    evaluate_publication_gate as publication_reasons,
)
from backend.domains.publishing.publishing_service import content_binding, content_warnings, evaluate_content_gate


class N5API:
    def __init__(self, store, connection, ai_client=None):
        self.store, self.repo = store, store.n5
        self.posts = WordPressPosts(connection)
        self.connection = connection
        self.ai_client = ai_client

    @staticmethod
    def handles(path):
        return path == 'brand/schema-profile' or path.startswith('publication-jobs/') or bool(re.fullmatch(
            r'articles/[^/]+/(revisions(?:/[^/]+)?|structure|schema|submission|submit|withdraw|decide|publication|publication-state|audit)', path))

    def article(self, article_id):
        article = next((a for a in self.store.state['articles'] if a['id'] == article_id), None)
        if not article:
            raise ApiError(404, 'Không tìm thấy bài.')
        return article

    def current(self, article):
        return revision_data(article, self.store.state['brand'])['revisionId']

    def gate(self, article, *, approval=None):
        return self.publication_gate(article, self.store.state['brand'], approval=approval)

    def publication_gate(self, article, brand, *, approval=None):
        revision = revision_data(article, brand)['revisionId']
        if approval is None:
            approval = self.matching_approval(article, brand)
        return publication_reasons(article, brand, revision, self.connection.config.allow_fixture_publish,
                                   editor_revision_id=approval['revisionId'] if approval else None)

    def _submission_view(self, article, user, *, db=None):
        article_id = article['id']
        grouped = self.repo.records_by_kinds(('submission', 'content-decision', 'approval-draft-error'), article_id, db=db)
        records = grouped['submission']
        approvals = grouped['content-decision']
        revision = self.current(article)
        brand = self.store.state['brand']
        binding = content_binding(article, brand)
        approved = self.matching_approval(article, brand, approvals=approvals, submissions=records)
        blockers = self.content_gate(article, approval=approved)
        # Keep older valid N5 approvals usable by the UC08 local-state gate.
        if approved and not blockers and article['status'] == 'review':
            with self.store.atomic_change():
                self.mark_content_approved(article, approved)
        submitted = next((item for item in records if item['id'] == article.get('n5SubmissionId')), None)
        current_submission = bool(submitted and submitted['revisionId'] == revision and submitted['binding'] == binding)
        internal = (self.internal_approval(approvals, article, revision, binding, blockers)
                    if article['status'] == 'review' and not article.get('n5ApprovalId') and blockers else None)
        draft_reports = grouped['approval-draft-error'] if approved and approved.get('draftSite') else []
        draft_error = next((r['error'] for r in reversed(draft_reports) if r['approvalId'] == approved['id']), None)
        return {'revisionId': revision, 'submissionId': article.get('n5SubmissionId'),
                'approvalId': article.get('n5ApprovalId'), 'contentApproved': bool(approved),
                'internalApprovalId': internal['id'] if internal else None,
                'canApproveInternally': bool(current_submission and blockers and not article.get('n5ApprovalId')
                                             and self.can_approve_internally(user, article)),
                'approvedDraftSite': approved.get('draftSite') if approved else None, 'draftError': draft_error,
                'contentGateReasons': blockers, 'contentWarnings': [] if blockers else content_warnings(article),
                'gateReasons': self.publication_gate(article, brand, approval=approved or False),
                'canSendDraftOnApproval': self.can_send_draft_on_approval(user),
                'submissions': records, 'decisions': approvals}

    def _config_view(self):
        try:
            target = self.posts.target()
            error = None
        except ApiError as issue:
            target, error = None, issue.message
        return {
            'site': target,
            'ready': target is not None,
            'error': error,
            'allowFixturePublish': self.connection.config.allow_fixture_publish,
            'embedJsonld': self.connection.config.embed_jsonld,
            'editorThreshold': 80,
            'humanConfirmation': ['publish', 'update', 'delete', 'slug'],
        }

    def content_gate(self, article, *, approval=None):
        return evaluate_content_gate(article, self.store.state['brand'], self.current(article),
                                     editor_revision_id=approval['revisionId'] if approval else None)

    @staticmethod
    def can_send_draft_on_approval(user):
        return bool(user and user.get('newsroomId') and can_publish_wordpress(user))

    @staticmethod
    def can_approve_internally(user, article):
        # editor_in_chief can have effective role=owner for ordinary review, not here.
        return bool(user and user.get('newsroomId') and user.get('newsroomRole') == 'owner'
                    and article['status'] == 'review' and article.get('content'))

    @staticmethod
    def internal_approval(decisions, article, revision, binding, blockers):
        return next((d for d in reversed(decisions) if d['decision'] == 'approve_internal'
                     and d['submissionId'] == article.get('n5SubmissionId')
                     and d['revisionId'] == revision and d['binding'] == binding
                     and d['blockers'] == blockers), None)

    def expect_revision(self, article, body):
        if body.get('revisionId') != self.current(article):
            raise ApiError(409, 'Phiên bản đã đổi hoặc thiếu revisionId; tải lại trước khi thao tác.')

    @staticmethod
    def mark_content_approved(article, decision):
        """Use the same version-bound approval for N5 and the UC08 entry gate.

        'published' is the local editorial state, not proof of a WordPress post.
        """
        approve_local(article, decision['actor'])
        article.update(status='published', updatedAt=article['approvedAt'])

    def dispatch(self, path, method, body, user):
        if path.startswith('publication-jobs/'):
            parts = path.split('/')
            job = self.repo.job(parts[1])
            if job['kind'] != 'wordpress':
                raise ApiError(404, 'Không tìm thấy publication job.')
            if len(parts) == 2 and method == 'GET':
                return {**job, 'attempts': self.repo.attempts(job['id'])}
            if method != 'POST' or len(parts) != 3:
                raise ApiError(405, 'Phương thức không hỗ trợ.')
            action = parts[2]
            if action in ('confirm', 'cancel'):
                return self.decide_job(job, action, body, user)
            if action == 'execute':
                require_wordpress_publisher(user)
                return self.execute(job, user)
            if action == 'reconcile':
                require_wordpress_publisher(user)
                return self.reconcile(job, user)
            raise ApiError(404, 'Không tìm thấy thao tác job.')
        with self.store.lock:
            if path == 'brand/schema-profile':
                if method == 'GET':
                    return self.store.state['brand'].get('schemaProfile', {})
                require(user, 'admin')
                if method != 'PUT':
                    raise ApiError(405, 'Dùng PUT để cập nhật schema profile.')
                brand = copy.deepcopy(self.store.state['brand'])
                brand['schemaProfile'] = body
                try:
                    profile(brand)
                except ValueError as error:
                    raise ApiError(400, str(error)) from None
                previous_brand = copy.deepcopy(self.store.state['brand'])
                previous_profile = previous_brand.get('schemaProfile')
                self.store.state['brand'] = brand
                if previous_profile != body:
                    # Schema profile only affects JSON-LD author/publisher metadata; never wipe
                    # content verification/editorReview or mutate currently running AI articles.
                    # Re-bind still-current editorReview revisionId so saving author/publisher
                    # metadata does not invalidate editorial review of unchanged article content.
                    for article in self.store.state['articles']:
                        if article.get('status') in {'researching', 'writing', 'checking'}:
                            continue
                        review = article.get('editorReview')
                        if (isinstance(review, dict)
                                and review.get('contentHash') == content_hash(article)
                                and review.get('revisionId') == revision_data(article, previous_brand)['revisionId']):
                            review['revisionId'] = revision_data(article, brand)['revisionId']
                        article.pop('schemaResult', None)
                self.store.save()
                self.repo.audit(user['username'], 'schema-profile', 'changed')
                return brand['schemaProfile']
            _, article_id, action, *tail = path.split('/')
            article = self.article(article_id)
            if method != 'GET' and article.get('archivedAt'):
                raise ApiError(409, 'Bài viết đang trong kho lưu trữ. Hãy bỏ lưu trữ trước khi tiếp tục thao tác.')
            if action == 'revisions' and method == 'GET':
                self.store.save()
                if tail:
                    revision = self.repo.revision(tail[0])
                    if revision['id'] != article_id:
                        raise ApiError(404, 'Phiên bản không thuộc bài này.')
                    return revision
                return {'currentRevisionId': self.current(article), 'items': completed_revisions(
                    self.repo.revisions(article_id), self.repo.records('draft-completed', article_id))}
            if action == 'audit' and method == 'GET':
                return self.repo.audits(article_id)
            if action == 'publication' and method == 'GET':
                items = self.repo.jobs('wordpress', article_id)
                if any(job.get('state') == 'running' for job in items):
                    self.repo.recover()
                    items = self.repo.jobs('wordpress', article_id)
                return {'items': items}
            if action == 'submission' and method == 'GET':
                return self._submission_view(article, user)
            if action == 'publication-state' and method == 'GET':
                with self.store.connect() as db:
                    submission = self._submission_view(article, user, db=db)
                    items = self.repo.jobs('wordpress', article_id, db=db)
                if any(job.get('state') == 'running' for job in items):
                    self.repo.recover()
                    items = self.repo.jobs('wordpress', article_id)
                config = self._config_view()
                connection = self.connection.status()
                schema = article.get('schemaResult') or {'valid': False, 'errors': ['Chưa sinh JSON-LD.']}
                profile_data = self.store.state['brand'].get('schemaProfile', {})
                return {
                    'submission': submission,
                    'config': config,
                    'schema': schema,
                    'previewHtml': render(article, None, embed_jsonld=False) if article.get('content') else '',
                    'jobs': items,
                    'profile': profile_data,
                    'connection': connection,
                }
            if action == 'schema' and method == 'GET':
                return article.get('schemaResult') or {'valid': False, 'errors': ['Chưa sinh JSON-LD.']}
            if action == 'schema' and method == 'POST' and body.get('mode') == 'ai':
                if not user.get('newsroomId') or not user.get('canPublish'):
                    require(user, 'writer')
                self.expect_revision(article, body)
                self.approved(article, self.store.state['brand'])
                if not self.ai_client:
                    raise ApiError(503, 'Chưa cấu hình AI; dùng mode=deterministic để sinh offline.')
                if article['status'] in {'researching', 'writing', 'checking'}:
                    raise ApiError(409, 'Chờ bài xử lý xong.')
                captured = copy.deepcopy(article)
                brand = copy.deepcopy(self.store.state['brand'])
            elif action == 'publication' and method == 'POST':
                if not user.get('newsroomId') or not user.get('canPublish'):
                    require(user, 'writer')
                self.expect_revision(article, body)
                captured = copy.deepcopy(article)
                brand = copy.deepcopy(self.store.state['brand'])
            elif action == 'decide' and method == 'POST' and 'draftSite' in body:
                require(user, 'reviewer')
                if not self.can_send_draft_on_approval(user):
                    raise ApiError(403, 'Tài khoản không có quyền gửi bản nháp WordPress trong tòa soạn này.')
                if body.get('decision') != 'approve':
                    raise ApiError(400, 'Chỉ gửi bản nháp cùng quyết định duyệt nội dung.')
                if body['draftSite'] != self.posts.target():
                    raise ApiError(409, 'Website đích đã đổi. Xem lại trước khi xác nhận.')
                if article['status'] in {'researching', 'writing', 'checking'}:
                    raise ApiError(409, 'Chờ bài xử lý xong trước khi duyệt.')
                # Commit the human decision first. Schema or transport failure must not undo it.
                decision = self.article_action(article, action, body, user)
                schema = self.article_action(article, 'schema', {'revisionId': body['revisionId']}, user)
                if not schema['valid']:
                    sp = (self.store.state['brand'].get('schemaProfile') or {})
                    msg = (
                        'Thiếu tên tác giả và đơn vị xuất bản. Hãy mở mục Tác giả và đơn vị xuất bản bên trái để lưu rồi gửi lại.'
                        if not sp.get('author') or not sp.get('publisher')
                        else 'JSON-LD chưa hợp lệ.'
                    )
                    return self.draft_failure(article_id, decision, msg)
                captured = copy.deepcopy(article)
                brand = copy.deepcopy(self.store.state['brand'])
                previous_draft = next((j for j in reversed(self.repo.jobs('wordpress', article_id))
                                       if j['state'] == 'succeeded' and j['payload']['site'] == body['draftSite']
                                       and (j.get('result') or {}).get('status') == 'draft'), None)
            else:
                if method != 'POST':
                    raise ApiError(405, 'Phương thức không hỗ trợ.')
                return self.article_action(article, action, body, user)
        # Fetching the remote expected state must not lock the local workspace.
        if action == 'schema':
            from backend.contracts.llm_contracts import ProviderError
            try:
                result = generate_with_client(captured, brand, body['revisionId'], self.ai_client)
            except ProviderError:
                raise ApiError(502, 'Provider sinh JSON-LD thất bại; không chuyển sang dữ liệu mẫu.') from None
            except (ValueError, TypeError, KeyError):
                raise ApiError(400, 'Thiếu/sai dữ kiện nguồn để sinh JSON-LD.') from None
            with self.store.lock:
                article = self.article(article_id)
                self.expect_revision(article, body)
                self.approved(article, self.store.state['brand'])
                if content_binding(article, self.store.state['brand']) != content_binding(captured, brand):
                    raise ApiError(409, 'Báo cáo đã đổi trong khi sinh JSON-LD; cần chạy lại.')
                article['schemaResult'] = result
                self.store.save()
                self.repo.record('schema', article_id, {'schemaResult': result})
                return result
        if action == 'decide':
            job = None
            try:
                job = self.propose(captured, brand, {
                    'action': 'draft', 'site': body['draftSite'],
                    'requestId': 'approved-draft-' + decision['id'],
                    **({'remoteId': previous_draft['result']['remoteId']} if previous_draft else {}),
                }, user, draft_approval_id=decision['id'], previous_draft=previous_draft)
                return {**decision, 'draft': {'job': self.execute(job, user)}}
            except ApiError as error:
                return self.draft_failure(article_id, decision, error.message, job)
        return self.propose(captured, brand, body, user)

    def draft_failure(self, article_id, decision, message, job=None):
        result = {'error': message, 'jobId': job['id'] if job else None}
        self.repo.record('approval-draft-error', article_id, {'approvalId': decision['id'], **result})
        return {**decision, 'draft': result}

    def article_action(self, article, action, body, user):
        self.expect_revision(article, body)
        article_id = article['id']
        if action == 'structure':
            require(user, 'writer')
            if article['status'] in {'researching', 'writing', 'checking', 'published'}:
                raise ApiError(409, 'Không đổi cấu trúc khi bài đang chạy/đã duyệt local.')
            if set(body) - {'revisionId', 'faq', 'steps'}:
                raise ApiError(400, 'Chỉ nhận faq/steps và revisionId.')
            candidate = {**article, 'faq': body.get('faq', []), 'steps': body.get('steps', [])}
            errors = structure_errors(candidate)
            if errors:
                raise ApiError(400, ' '.join(errors))
            article.update(faq=candidate['faq'], steps=candidate['steps'])
            touch(article)
            article.update(status='draft', updatedAt=now())
            self.store.save()
            return {'revisionId': self.current(article), 'article': article}
        if action == 'schema':
            if not user.get('newsroomId') or not user.get('canPublish'):
                require(user, 'writer')
            if body.get('mode', 'deterministic') != 'deterministic':
                raise ApiError(400, 'mode phải là deterministic/ai.')
            return self.generate_deterministic_schema(article, body.get('candidate'))
        if action == 'submit':
            require(user, 'writer')
            if not article.get('content') or article['status'] in {'researching', 'writing', 'checking'}:
                raise ApiError(409, 'Bài chưa sẵn sàng gửi duyệt.')
            self.store.save()
            snapshot = copy.deepcopy(article)
            for key in ('versions', 'trace', 'n5SubmissionId', 'n5ApprovalId'):
                snapshot.pop(key, None)
            submission = self.repo.record('submission', article_id, {
                'revisionId': self.current(article), 'binding': content_binding(article, self.store.state['brand']),
                'actor': user['username'], 'snapshot': snapshot,
                'brand': copy.deepcopy(self.store.state['brand'])})
            article.update(n5SubmissionId=submission['id'], status='review', approval=None, approvedAt=None)
            article.pop('n5ApprovalId', None)
            self.store.save()
            self.repo.audit(user['username'], 'submit', 'pending', articleId=article_id,
                            revisionId=self.current(article), submissionId=submission['id'])
            return {'submissionId': submission['id'], 'revisionId': self.current(article), 'gateReasons': self.content_gate(article)}
        if action == 'withdraw':
            require(user, 'writer')
            if not article.get('n5SubmissionId') or body.get('submissionId') != article['n5SubmissionId']:
                raise ApiError(409, 'Phiên gửi duyệt không còn hiện hành.')
            if user.get('role') != 'owner' and article.get('createdBy') and not account_matches(user, article['createdBy']):
                raise ApiError(403, 'Chỉ tác giả được rút bài.')
            if any(
                j.get('state') in {'awaiting_approval', 'queued', 'running', 'uncertain'}
                for j in self.repo.jobs('wordpress', article_id)
            ):
                raise ApiError(409, 'Hãy hủy hoặc đối soát yêu cầu WordPress đang mở trước khi rút duyệt.')
            article.pop('n5SubmissionId', None)
            article.pop('n5ApprovalId', None)
            article.update(status='draft')
            self.store.save()
            self.repo.audit(user['username'], 'withdraw', 'withdrawn', articleId=article_id,
                            revisionId=self.current(article), submissionId=body['submissionId'])
            return {'status': 'withdrawn'}
        if action == 'decide':
            require(user, 'reviewer')
            submission_id = article.get('n5SubmissionId')
            if not submission_id or body.get('submissionId') != submission_id:
                raise ApiError(409, 'Phiên duyệt đã đổi hoặc bị rút.')
            submissions = self.repo.records('submission', article_id)
            submission = next(item for item in submissions if item['id'] == submission_id)
            if article.get('n5ApprovalId'):
                raise ApiError(409, 'Phiên này đã có quyết định; gửi duyệt lại để thay đổi.')
            if (submission['revisionId'] != body['revisionId'] or
                    submission['binding'] != content_binding(article, self.store.state['brand'])):
                raise ApiError(409, 'Nội dung/báo cáo đã đổi sau khi gửi; cần gửi duyệt lại.')
            decision = body.get('decision')
            if decision not in {'approve', 'approve_internal', 'reject'}:
                raise ApiError(400, 'decision phải là approve/approve_internal/reject.')
            reason = text(body.get('reason'), 'Lý do', 5, 1000)
            details = {}
            if decision == 'approve_internal':
                if user.get('newsroomRole') != 'owner' or not user.get('newsroomId'):
                    raise ApiError(403, 'Chỉ chủ tòa soạn được duyệt nội bộ khi còn mục chặn.')
                if not self.can_approve_internally(user, article):
                    raise ApiError(409, 'Chỉ duyệt nội bộ bài có nội dung đang chờ duyệt.')
                blockers = self.content_gate(article)
                if not blockers or body.get('blockers') != blockers:
                    raise ApiError(409, 'Danh sách mục chặn đã đổi hoặc chưa được xác nhận. Kiểm tra lại trước khi duyệt.')
                decisions = self.repo.records('content-decision', article_id)
                if self.internal_approval(decisions, article, body['revisionId'], submission['binding'], blockers):
                    raise ApiError(409, 'Bản hiện tại đã được duyệt nội bộ với các mục chặn này.')
                details = {'blockers': blockers}
            if decision == 'approve':
                if user.get('role') != 'owner' and (account_matches(user, submission['actor']) or account_matches(user, article.get('createdBy'))):
                    raise ApiError(403, 'Không tự duyệt bài của chính mình.')
                errors = self.content_gate(article)
                if errors:
                    raise ApiError(409, ' '.join(errors))
            with self.store.atomic_change() as db:
                record = self.repo.record('content-decision', article_id, {
                    'revisionId': self.current(article), 'submissionId': submission_id,
                    'binding': submission['binding'], 'actor': user['username'], 'decision': decision,
                    'reason': reason, 'reportIds': {
                        'verification': (article.get('verification') or {}).get('id'),
                        'editor': (article.get('editorReview') or {}).get('id'),
                        'schema': (article.get('schemaResult') or {}).get('id')},
                    **details,
                    **({'draftSite': body['draftSite']} if 'draftSite' in body else {}),
                }, db=db)
                if decision != 'approve_internal':
                    article['n5ApprovalId'] = record['id']
                if decision == 'approve':
                    self.mark_content_approved(article, record)
                if decision == 'reject':
                    article.update(status='rejected', approval=None, approvedAt=None)
                self.repo.audit(user['username'], 'content-review', decision, db, articleId=article_id,
                                revisionId=self.current(article), submissionId=submission_id, reason=reason,
                                **details,
                                **({'site': body['draftSite'], 'actionType': 'draft'} if 'draftSite' in body else {}))
            return record
        raise ApiError(404, 'Không tìm thấy thao tác N5.')

    def generate_deterministic_schema(self, article, candidate=None):
        brand = self.store.state['brand']
        self.approved(article, brand)
        if article['status'] in {'researching', 'writing', 'checking'}:
            raise ApiError(409, 'Chờ bài xử lý xong trước khi sinh JSON-LD.')
        result = generate(article, brand, self.current(article), candidate)
        # Markup is checked after content approval. Content binding excludes it.
        with self.store.atomic_change() as db:
            article['schemaResult'] = result
            self.repo.record('schema', article['id'], {'schemaResult': result}, db=db)
        return result

    def matching_approval(self, article, brand, *, approvals=None, submissions=None):
        approval_id = article.get('n5ApprovalId')
        submission_id = article.get('n5SubmissionId')
        if not approval_id or not submission_id:
            return None
        if approvals is None:
            approvals = self.repo.records('content-decision', article['id'])
        approval = next((a for a in approvals if a['id'] == approval_id and a['decision'] == 'approve'
                         and a['submissionId'] == submission_id), None)
        if not approval:
            return None
        revision = revision_data(article, brand)['revisionId']
        binding = content_binding(article, brand)
        if approval['revisionId'] == revision and approval['binding'] == binding and not article.get('citations'):
            return approval

        # Citation numbers are positional in sourceIds, a field not in legacy
        # content/evidence hashes. Compare against the original approved snapshot.
        # Also support legacy hashes whose brand encoding depended on key order.
        if submissions is None:
            submissions = self.repo.records('submission', article['id'])
        submission = next((s for s in submissions if s['id'] == submission_id
                           and s['revisionId'] == approval['revisionId'] and s['binding'] == approval['binding']), None)
        if not submission:
            return None
        snapshot, saved_brand = submission.get('snapshot'), submission.get('brand')
        if not isinstance(snapshot, dict) or not isinstance(saved_brand, dict):
            return None
        if (snapshot.get('id') == article['id'] and revision_data(snapshot, saved_brand)['revisionId'] == revision
                and content_binding(snapshot, saved_brand) == binding
                and (not article.get('citations') or snapshot.get('sourceIds', []) == article.get('sourceIds', []))
                and not evaluate_content_gate(article, brand, revision, editor_revision_id=approval['revisionId'])):
            return approval
        return None

    def approved(self, article, brand):
        approval = self.matching_approval(article, brand)
        if not approval:
            raise ApiError(409, 'Cần duyệt nội dung đúng snapshot/báo cáo trước khi xuất bản.')
        return approval

    def wordpress_options(self, article_id, user, *, image_id=None, page=1):
        require_wordpress_publisher(user)
        with self.store.lock:
            article = copy.deepcopy(self.article(article_id))
            brand = copy.deepcopy(self.store.state['brand'])
        target = self.posts.target()
        if image_id is not None:
            return {'site': target, 'image': self.posts.image_option(target, image_id)}
        result = {'site': target, 'revisionId': revision_data(article, brand)['revisionId'],
                  'links': link_candidates(article, brand), 'errors': {}}
        topic = ' '.join(filter(None, (article.get('title'), article.get('keyword'), *article.get('secondaryKeywords', []))))
        for field in ('categories', 'tags'):
            try:
                result[field] = [{**term, 'suggested': has_phrase(topic, html.unescape(term['name']))}
                                 for term in self.posts.term_options(target, field, page=page)]
            except ApiError as error:
                result['errors'][field] = error.message
                result[field] = []
        return result

    def publication_options(self, raw, article, brand, target, action):
        if raw is None:
            return {}
        if (not isinstance(raw, dict) or set(raw) - {'imageId', 'categories', 'tags', 'linkIds', 'page'}
                or action not in {'publish', 'update'}):
            raise ApiError(400, 'Metadata tùy chọn chỉ áp dụng khi đăng hoặc cập nhật bài WordPress.')
        options = {}
        if 'imageId' in raw:
            options['image'] = self.posts.image_option(target, raw['imageId'])
        page = raw.get('page', 1)
        if type(page) is not int or not 1 <= page <= 100:
            raise ApiError(400, 'Trang chuyên mục/thẻ không hợp lệ.')
        for field in ('categories', 'tags'):
            values = raw.get(field, [])
            if not isinstance(values, list) or len(values) > 12 or any(metadata_id(v) is None for v in values):
                raise ApiError(400, 'Chọn tối đa 12 chuyên mục hoặc 12 thẻ có sẵn trên site.')
            if values:
                ids = list(dict.fromkeys(map(metadata_id, values)))
                valid = {item['id']: item for item in self.posts.term_options(target, field, page=page)}
                if any(i not in valid for i in ids):
                    raise ApiError(409, 'Chuyên mục/thẻ không còn khớp website đích. Tải lại danh sách.')
                options[field] = [valid[i] for i in ids]
        ids = raw.get('linkIds', [])
        if not isinstance(ids, list) or len(ids) > 3 or any(not isinstance(i, str) for i in ids):
            raise ApiError(400, 'Chọn tối đa ba liên kết nội bộ.')
        known = {item['id']: item for item in link_candidates(article, brand)}
        if any(i not in known for i in ids):
            raise ApiError(409, 'Liên kết không thuộc nguồn phù hợp của tòa soạn cho bản này.')
        if ids:
            options['links'] = [known[i] for i in dict.fromkeys(ids)]
        return options

    def propose(self, article, brand, body, user, *, draft_approval_id=None, previous_draft=None):
        action = body.get('action')
        if action not in {'draft', 'publish', 'update', 'delete', 'slug'}:
            raise ApiError(400, 'action phải là draft/publish/update/delete/slug.')
        request_id = text(body.get('requestId'), 'requestId', 8, 120)
        target = self.posts.target()
        if body.get('site') != target:
            raise ApiError(409, 'site phải khớp chính xác website allowlist đã kết nối.')
        remote_id = body.get('remoteId')
        if remote_id is not None:
            if not re.fullmatch(r'[1-9][0-9]*', str(remote_id)):
                raise ApiError(400, 'remoteId không hợp lệ.')
            remote_id = str(remote_id)
        if action in {'update', 'delete', 'slug'} and not remote_id:
            raise ApiError(400, 'Thao tác này cần remoteId.')
        errors = self.publication_gate(article, brand)
        if errors:
            raise ApiError(409, ' '.join(errors))
        requires_approval = action != 'draft' or bool(user.get('newsroomId'))
        approval = self.approved(article, brand) if requires_approval else None
        if draft_approval_id and approval['id'] != draft_approval_id:
            raise ApiError(409, 'Quyết định nội dung đã đổi. Chưa gửi bản nháp.')
        remote = self.posts.read(target, post_id=remote_id) if remote_id else None
        if remote_id and not remote:
            raise ApiError(409, 'Không tìm thấy bài WordPress đích.')
        if action == 'draft' and remote and remote.get('status') != 'draft':
            raise ApiError(409, 'Không dùng draft để sửa bài đang công khai.')
        if previous_draft and remote_fingerprint(remote) != previous_draft['result']['fingerprint']:
            raise ApiError(409, 'Bản nháp WordPress đã đổi bên ngoài Folia; không tự ghi đè.')
        if action in {'update', 'slug'} and remote.get('status') != 'publish':
            raise ApiError(409, 'update/slug yêu cầu bài đích đang publish.')
        if action == 'delete' and remote.get('status') == 'trash':
            raise ApiError(409, 'Bài đã ở thùng rác.')
        desired = 'draft' if action == 'draft' else 'trash' if action == 'delete' else 'publish'
        slug = body.get('slug') or (remote or {}).get('slug') or 'folio-' + digest({'site': target, 'articleId': article['id']})[:24]
        if remote and action != 'slug' and body.get('slug') not in (None, '', remote.get('slug')):
            raise ApiError(400, 'Giữ permalink hiện tại; đổi slug cần thao tác và xác nhận riêng.')
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,100}', slug):
            raise ApiError(400, 'Slug chỉ gồm chữ thường ASCII, số và dấu gạch ngang; tối đa 101 ký tự.')
        # A new create always uses a deterministic slug; arbitrary slugs are a separate approved action.
        if not remote_id and body.get('slug'):
            raise ApiError(400, 'Tạo mới dùng slug ổn định của Folia; đổi slug qua action=slug.')
        marker = '<!-- folio-action:' + digest({'request': request_id, 'articleId': article['id'], 'revision': revision_data(article, brand)['revisionId'], 'action': action, 'site': target}) + ' -->'
        embed_jsonld = action != 'delete' and self.connection.config.embed_jsonld
        options = self.publication_options(body.get('metadata'), article, brand, target, action)
        content = '' if action == 'delete' else (
            render(article, article['schemaResult']['jsonld'], embed_jsonld=embed_jsonld,
                   links=options.get('links', ())) + '\n' + marker
        )
        payload = {'articleId': article['id'], 'revisionId': revision_data(article, brand)['revisionId'],
                   'publicationPolicy': PUBLICATION_POLICY, 'jsonldEmbedded': embed_jsonld,
                   'binding': report_binding(article, brand),
                   'contentApprovalId': approval['id'] if approval else None,
                   'reportIds': {'verification': (article.get('verification') or {}).get('id'),
                                 'editor': (article.get('editorReview') or {}).get('id'),
                                 'schema': (article.get('schemaResult') or {}).get('id')},
                   'site': target, 'action': action, 'remoteId': remote_id,
                   'expectedRemote': remote_fingerprint(remote) if remote else None,
                   'targetUrl': remote.get('URL') if remote else target['url'] + '/?name=' + slug,
                   'expectedRemoteState': {key: remote.get(key) for key in ('ID', 'URL', 'status', 'modified', 'slug')} if remote else None,
                   'desiredStatus': desired, 'marker': marker,
                   **({'metadata': options} if options else {}),
                   'body': {} if action == 'delete' else {'title': article['title'], 'content': content,
                                                        'excerpt': html.escape(article.get('excerpt') or ''), 'status': desired, 'slug': slug}}
        # For delete/slug, the confirmed target is still bound to this reviewed content.
        with self.store.lock:
            current = self.article(article['id'])
            if report_binding(current, self.store.state['brand']) != payload['binding']:
                raise ApiError(409, 'Bài đã đổi trong khi đọc WordPress; lập yêu cầu mới.')
            if approval and self.approved(current, self.store.state['brand'])['id'] != approval['id']:
                raise ApiError(409, 'Quyết định nội dung đã đổi; lập yêu cầu mới.')
            # Conservative single-site serialization covers both create-by-slug and
            # later actions addressed by remote ID, including unresolved creates.
            scope = f"wordpress:{target['id']}"
            return self.repo.enqueue(kind='wordpress', scope=scope, key=request_id, payload=payload,
                                     actor=user['username'], approved=action == 'draft')

    def check_embed_policy(self, payload):
        if (payload['action'] != 'delete'
                and payload.get('jsonldEmbedded', True) != self.connection.config.embed_jsonld):
            raise ApiError(409, 'Cấu hình nhúng JSON-LD đã đổi. Lập yêu cầu WordPress mới.')

    def decide_job(self, job, action, body, user):
        require_wordpress_publisher(user)
        if body.get('payloadHash') != job['payloadHash']:
            raise ApiError(409, 'Thiếu/sai payloadHash; quyết định phải khớp payload đã xem.')
        reason = text(body.get('reason'), 'Lý do', 5, 1000)
        with self.store.lock:
            if action == 'confirm':
                if job['payload'].get('publicationPolicy') != PUBLICATION_POLICY:
                    raise ApiError(409, 'Job theo chính sách cũ; tạo và xác nhận yêu cầu mới với Editor v2.')
                if account_matches(user, job['createdBy']) and not user.get('canPublish'):
                    raise ApiError(403, 'Người tạo yêu cầu không tự xác nhận xuất bản.')
                article = self.article(job['payload']['articleId'])
                if self.current(article) != job['payload']['revisionId'] or report_binding(article, self.store.state['brand']) != job['payload']['binding']:
                    raise ApiError(409, 'Bài/báo cáo đã đổi; tạo yêu cầu mới để duyệt.')
                if self.gate(article):
                    raise ApiError(409, ' '.join(self.gate(article)))
                approved = self.approved(article, self.store.state['brand'])
                if approved['id'] != job['payload']['contentApprovalId'] or self.posts.target() != job['payload']['site']:
                    raise ApiError(409, 'Quyết định nội dung/website đã đổi.')
                self.check_embed_policy(job['payload'])
            stale_embed_uncertain = (
                action == 'cancel'
                and job.get('state') == 'uncertain'
                and job['payload'].get('action') != 'delete'
                and job['payload'].get('jsonldEmbedded', True) != self.connection.config.embed_jsonld
            )
            allowed_states = (
                {'awaiting_approval', 'queued', 'uncertain'} if stale_embed_uncertain
                else {'awaiting_approval', 'queued'} if action == 'cancel'
                else {'awaiting_approval'}
            )
            with self.store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                result = self.repo.transition(job['id'], allowed_states,
                                              'cancelled' if action == 'cancel' else 'queued', actor=user['username'],
                                              updates={'approval': {'actor': user['username'], 'at': now(), 'reason': reason,
                                                                    'payloadHash': job['payloadHash'], 'decision': action}}, db=db)
                self.repo.audit(user['username'], 'publication-decision', action, db,
                                articleId=job['payload']['articleId'], revisionId=job['payload']['revisionId'],
                                site=job['payload']['site'], actionType=job['payload']['action'],
                                remoteId=job['payload']['remoteId'], url=job['payload']['targetUrl'],
                                reportIds=job['payload']['reportIds'], payloadHash=job['payloadHash'], reason=reason)
                return result

    def check_current_publication(self, payload):
        article = self.article(payload['articleId'])
        brand = self.store.state['brand']
        if (self.current(article) != payload['revisionId'] or
                report_binding(article, brand) != payload['binding'] or
                self.approved(article, brand)['id'] != payload.get('contentApprovalId') or self.gate(article)):
            raise ApiError(409, 'Bài hoặc điều kiện duyệt đã đổi. Tạo yêu cầu xuất bản mới.')

    def execute(self, job, user):
        require_wordpress_publisher(user)
        job = self.repo.job(job['id'])
        if job['state'] == 'succeeded':
            return job
        payload = job['payload']
        if payload.get('publicationPolicy') != PUBLICATION_POLICY:
            raise ApiError(409, 'Job theo chính sách cũ; không tự gửi lại. Tạo yêu cầu mới hoặc đối soát nếu chưa rõ kết quả.')
        if payload['action'] != 'draft' and (job.get('approval') or {}).get('payloadHash') != job['payloadHash']:
            raise ApiError(409, 'Chưa có quyết định con người cho payload này.')
        if self.posts.target() != payload['site']:
            raise ApiError(409, 'Website không còn khớp quyết định.')
        self.check_embed_policy(payload)
        newsroom_draft = payload['action'] == 'draft' and bool(user.get('newsroomId'))
        with self.store.lock:
            if newsroom_draft:
                if not user.get('canPublish'):
                    raise ApiError(403, 'Tài khoản không có quyền gửi bản nháp WordPress.')
            if newsroom_draft or payload['action'] != 'draft':
                self.check_current_publication(payload)
            claimed = self.repo.claim(job['id'], user['username'], lease_seconds=120)
        token = claimed['leaseToken']
        try:
            if payload['remoteId']:
                remote = self.posts.read(payload['site'], post_id=payload['remoteId'])
                if not remote or remote_fingerprint(remote) != payload['expectedRemote']:
                    raise ApiError(409, 'Bài WordPress đã đổi sau khi xác nhận; cần yêu cầu mới.')
            else:
                remote = self.posts.read(payload['site'], slug=payload['body']['slug'])
                if remote:
                    # Never overwrite a pre-existing post or create another copy.
                    matched, _ = self.posts.verify_result(remote, payload)
                    if matched:
                        return self.repo.finish(job['id'], token, result=matched)
                    raise ApiError(409, 'Slug đã tồn tại với nội dung khác; không tạo trùng/ghi đè.')
            image = payload.get('metadata', {}).get('image')
            if image and self.posts.image_option(payload['site'], image['id']) != image:
                raise ApiError(409, 'Ảnh hoặc mô tả thay thế đã đổi sau khi xem trước. Tạo yêu cầu mới.')
            if newsroom_draft or payload['action'] != 'draft':
                with self.store.lock:
                    self.check_current_publication(payload)
            response = self.posts.write(payload)
            remote_id = str(response.get('ID', ''))
            try:
                stored = self.posts.read(payload['site'], post_id=remote_id)
            except (ApiError, UncertainWrite):
                raise UncertainWrite('Đã gửi nhưng chưa đọc lại được bài WordPress.') from None
            result, mismatch = self.posts.verify_result(stored, payload)
            if not result or result['remoteId'] != remote_id:
                raise UncertainWrite(f'Kết quả WordPress không khớp ở trường {mismatch or "ID"}. Cần đối soát.')
            return self.repo.finish(job['id'], token, result=result)
        except UncertainWrite as error:
            return self.repo.finish(job['id'], token, state='uncertain',
                                    error=str(error) + ' Chỉ đối soát, không gửi lại.')
        except ApiError as error:
            self.repo.finish(job['id'], token, state='failed', error=error.message)
            raise
        except Exception:
            # An unexpected exception might have occurred after the remote write.
            self.repo.finish(job['id'], token, state='uncertain', error='Lỗi sau khi nhận lease; cần đối soát.')
            raise ApiError(502, 'Chưa xác định kết quả WordPress; cần đối soát.') from None

    def reconcile(self, job, user):
        require_wordpress_publisher(user)
        self.repo.recover()
        job = self.repo.job(job['id'])
        if job['state'] == 'succeeded':
            return job
        if job['state'] != 'uncertain':
            raise ApiError(409, 'Chỉ đối soát job chưa rõ kết quả.')
        payload = job['payload']
        post = self.posts.read(payload['site'], post_id=payload['remoteId']) if payload['remoteId'] else self.posts.read(payload['site'], slug=payload['body']['slug'])
        result, mismatch = self.posts.verify_result(post, payload)
        if not result:
            # A 404 after timeout is not proof that the first request cannot arrive later.
            self.repo.audit(user['username'], 'reconcile', 'unresolved', jobId=job['id'],
                            articleId=payload['articleId'], revisionId=payload['revisionId'])
            reason = ('Chưa tìm thấy bài WordPress.' if mismatch == 'post'
                      else f'Kết quả WordPress không khớp ở trường {mismatch}.')
            return {**job, 'reconcileReason': reason + ' Giữ khóa đích, không tự tạo lại.'}
        return self.repo.transition(job['id'], {'uncertain'}, 'succeeded', actor=user['username'],
                                    updates={'result': result, 'error': None, 'leaseUntil': 0})
