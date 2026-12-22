"""Versioned N4 Editor boundary. Browser users cannot manufacture reviews."""
import copy
import math
import re

from jsonschema import Draft202012Validator

from backend.api.errors import ApiError
from backend.agent.content import content_hash
from backend.storage.publication_repository import revision_data

TEXT = {'type': 'string', 'minLength': 1, 'maxLength': 2000}
PUBLICATION_POLICY = 'n5-content-then-schema-v3'
GROUPS = {'seo': 'seo', 'geo': 'geo', 'brand': 'brand', 'compliance': 'compliance',
          'SEO': 'seo', 'GEO': 'geo', 'Thương hiệu': 'brand', 'Tuân thủ': 'compliance'}
BASE = {
    'id': TEXT, 'revisionId': TEXT, 'contentHash': TEXT,
    'score': {'type': 'number', 'minimum': 0, 'maximum': 100},
    'rubricVersion': TEXT, 'compliance': {'type': 'boolean'},
    'issues': {'type': 'array', 'items': {'type': 'string'}},
}
ITEM = {
    'type': 'object', 'required': ['rule_id', 'group', 'passed', 'method', 'location', 'message', 'suggestion'],
    'properties': {'rule_id': TEXT, 'group': {'enum': list(GROUPS)}, 'passed': {'type': 'boolean'},
                   'method': {'enum': ['rule', 'llm']}, 'location': TEXT,
                   'message': {'type': 'string', 'maxLength': 2000},
                   'suggestion': {'type': 'string', 'maxLength': 2000}},
    'additionalProperties': False,
}
LEGACY_EDITOR_SCHEMA = {
    'type': 'object', 'required': list(BASE) + ['verdict', 'method'],
    'properties': {**BASE, 'contractVersion': {'const': 1}, 'verdict': {'enum': ['pass', 'fail']},
                   'method': {'enum': ['rules', 'llm', 'fixture']}},
    'additionalProperties': False,
}
FULL_EDITOR_SCHEMA = {
    'type': 'object', 'required': ['id', 'revisionId', 'contentHash', 'score', 'verdict', 'rubricVersion', 'items'],
    'properties': {**BASE, 'contractVersion': {'const': 2},
                   'verdict': {'enum': ['pass', 'revise', 'fail']},
                   'method': {'enum': ['rule', 'rules', 'llm', 'mixed', 'fixture']},
                   'items': {'type': 'array', 'minItems': 15, 'maxItems': 100, 'items': ITEM}},
    'additionalProperties': False,
}
EDITOR_SCHEMA = {'oneOf': [LEGACY_EDITOR_SCHEMA, FULL_EDITOR_SCHEMA]}


def normalize_editor_review(report, article=None):
    """Keep checklist detail; derive gate fields instead of trusting declarations."""
    if list(Draft202012Validator(EDITOR_SCHEMA).iter_errors(report)):
        raise ApiError(400, 'EditorReview sai contract: cần ≥15 items đủ group/method/location/message/suggestion cho v2.')
    if not math.isfinite(report['score']):
        raise ApiError(400, 'Điểm Editor phải hữu hạn.')
    result = copy.deepcopy(report)
    if 'items' not in report:
        result['contractVersion'] = 1
        return result
    items = report['items']
    if len({item['rule_id'] for item in items}) != len(items):
        raise ApiError(400, 'Editor rule_id bị trùng.')
    if {GROUPS[item['group']] for item in items} != {'seo', 'geo', 'brand', 'compliance'}:
        raise ApiError(400, 'Editor cần đủ bốn nhóm seo/geo/brand/compliance.')
    if {item['method'] for item in items} != {'rule', 'llm'}:
        raise ApiError(400, 'Editor cần tách tiêu chí rule và tiêu chí llm theo rubric.')
    for item in items:
        if not item['passed'] and (not item['message'].strip() or not item['suggestion'].strip()):
            raise ApiError(400, 'Finding chưa đạt cần message và suggestion cụ thể.')
        if article is not None:
            location = item['location']
            valid = location in {'article', 'title', 'excerpt', 'metaDescription'}
            match = re.fullmatch(r'content\.(\d+)\.(heading|paragraphs|list|table)(?:\.(\d+))?(?:\.(\d+))?', location)
            if match:
                try:
                    section, field, row, cell = match.groups()
                    if (field == 'heading' and row is not None
                            or field != 'table' and cell is not None
                            or cell is not None and row is None):
                        raise IndexError('Invalid location depth')
                    value = article['content'][int(section)][field]
                    if row is not None:
                        value = value[int(row)]
                    if cell is not None:
                        value = value[int(cell)]
                    valid = isinstance(value, (str, list))
                except (IndexError, KeyError, TypeError):
                    valid = False
            if not valid:
                raise ApiError(400, 'Editor location không thuộc nội dung revision hiện tại.')
    compliance = all(item['passed'] for item in items if GROUPS[item['group']] == 'compliance')
    if 'compliance' in report and report['compliance'] != compliance:
        raise ApiError(400, 'Editor compliance không khớp checklist.')
    if report['verdict'] == 'pass' and (report['score'] < 80 or not compliance):
        raise ApiError(400, 'Editor không được pass khi điểm <80 hoặc trượt tuân thủ.')
    result.update(contractVersion=2, compliance=compliance,
                  method='fixture' if report.get('method') == 'fixture' else 'mixed')
    result['issues'] = list(dict.fromkeys(report.get('issues', []) + [
        f"{item['rule_id']} ({item['location']}): {item['message']} {item['suggestion']}".strip()
        for item in items if not item['passed']]))
    return result


def _brand_without_schema_profile(brand):
    if not isinstance(brand, dict):
        return None
    return {k: v for k, v in brand.items() if k != 'schemaProfile'}


def editor_gate_errors(report, article, revision_id, allow_fixture=False, *, brand=None):
    try:
        checked = normalize_editor_review(report, article)
    except ApiError as error:
        return [error.message]
    errors = []
    fixture = checked['method'] == 'fixture'
    if fixture and (article.get('engine') == 'ai' or not allow_fixture):
        errors.append('Không dùng Editor fixture cho bài AI/xuất bản thật.')
    if checked['contractVersion'] == 1 and not fixture:
        errors.append('Editor summary v1 chưa có checklist toàn bài; cần báo cáo v2.')
    valid_revisions = {revision_id}
    if isinstance(brand, dict):
        # schemaProfile only governs JSON-LD author/publisher metadata; configuring or updating it
        # must not invalidate a passing editorial review of unchanged article/editorial brand content.
        editorial_brand = _brand_without_schema_profile(brand)
        if 'schemaProfile' in brand:
            valid_revisions.add(revision_data(article, editorial_brand)['revisionId'])
        snapshot_brand = article.get('brandSnapshot')
        if (isinstance(snapshot_brand, dict)
                and _brand_without_schema_profile(snapshot_brand) == editorial_brand):
            valid_revisions.add(revision_data(article, snapshot_brand)['revisionId'])
    if (checked['revisionId'] not in valid_revisions or checked['contentHash'] != content_hash(article)
            or checked['verdict'] != 'pass' or checked['compliance'] is not True or checked['score'] < 80):
        errors.append('EditorReview chưa đạt hoặc không thuộc revision/hash hiện tại.')
    return errors


def attach_editor_review(store, article_id, report):
    """N4 calls this after computation; stale results are rejected before commit."""
    with store.lock:
        article = next((a for a in store.state['articles'] if a['id'] == article_id), None)
        if not article:
            raise ApiError(404, 'Không tìm thấy bài.')
        checked = normalize_editor_review(report, article)
        revision = revision_data(article, store.state['brand'])
        if checked['revisionId'] != revision['revisionId'] or checked['contentHash'] != content_hash(article):
            raise ApiError(409, 'Kết quả Editor thuộc phiên bản cũ.')
        if checked['method'] == 'fixture' and article.get('engine') == 'ai':
            raise ApiError(409, 'Không dùng Editor fixture cho bài AI.')
        article['editorReview'] = checked
        article.pop('n5ApprovalId', None)
        article.pop('n5SubmissionId', None)
        store.save()
        store.n5.record('editor', article_id, {'editorReview': checked, 'sourceReport': copy.deepcopy(report)})
    return checked
