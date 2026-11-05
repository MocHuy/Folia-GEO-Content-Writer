"""Integration entry point for N4's independent Editor (not writable by browser users)."""
import copy

from jsonschema import Draft202012Validator

from .api.errors import ApiError
from .agent.content import content_hash
from .n5_repository import revision_data


EDITOR_SCHEMA = {
    'type': 'object', 'required': ['id', 'revisionId', 'contentHash', 'score', 'verdict',
                                 'compliance', 'rubricVersion', 'method', 'issues'],
    'properties': {
        'id': {'type': 'string', 'minLength': 1}, 'revisionId': {'type': 'string'},
        'contentHash': {'type': 'string'}, 'score': {'type': 'number', 'minimum': 0, 'maximum': 100},
        'verdict': {'enum': ['pass', 'fail']}, 'compliance': {'type': 'boolean'},
        'rubricVersion': {'type': 'string', 'minLength': 1},
        'method': {'enum': ['rules', 'llm', 'fixture']},
        'issues': {'type': 'array', 'items': {'type': 'string'}},
    },
    'additionalProperties': False,
}


def attach_editor_review(store, article_id, report):
    """N4 calls this after computation; stale results are rejected before commit."""
    if list(Draft202012Validator(EDITOR_SCHEMA).iter_errors(report)):
        raise ApiError(400, 'EditorReview không đúng contract N5.')
    with store.lock:
        article = next((a for a in store.state['articles'] if a['id'] == article_id), None)
        if not article:
            raise ApiError(404, 'Không tìm thấy bài.')
        revision = revision_data(article, store.state['brand'])
        if report['revisionId'] != revision['revisionId'] or report['contentHash'] != content_hash(article):
            raise ApiError(409, 'Kết quả Editor thuộc phiên bản cũ.')
        if report['method'] == 'fixture' and article.get('engine') == 'ai':
            raise ApiError(409, 'Không dùng Editor fixture cho bài AI.')
        article['editorReview'] = copy.deepcopy(report)
        article.pop('n5ApprovalId', None)
        article.pop('n5SubmissionId', None)
        store.save()
        store.n5.record('editor', article_id, {'editorReview': report})
    return report
