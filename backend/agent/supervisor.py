"""Bé Lứt: event-driven hybrid supervisor for Folia's 6-agent editorial workflow.

Rule-based logic handles deterministic monitoring, recovery, citation repair,
budget/stagnation checks, and approval readiness with zero extra LLM calls.
An LLM consultation is invoked only when multi-option judgment is needed and
is strictly bounded, schema-validated, and server-enforced.
"""
import copy
import re
import time
from urllib.parse import urlsplit

from backend.contracts.llm_contracts import ProviderError, validate
from .content import clean, content_hash, evidence_hash, now
from .events import log
from .schemas import STR, STRINGS, obj
from .writer_contracts import META_DESCRIPTION, validate_outline

# Centralized, server-owned supervisor policy limits. Never mutable by LLM output.
MAX_AUTO_REVISIONS = 3
MAX_SUPERVISOR_LLM_CALLS = 2
MAX_OUTLINE_REPAIRS = 2
MAX_RESEARCH_RECOVERIES = 1
MAX_TECHNICAL_RETRIES = 2

SUPERVISOR_ACTIONS = (
    'retry_stage',
    'repair_outline',
    'request_research',
    'repair_citations',
    'revise_content',
    'reverify',
    'reevaluate_editor',
    'continue_workflow',
    'request_human_decision',
    'finish',
)
SUPERVISOR_TARGETS = ('research', 'curator', 'outline', 'writer', 'check', 'editor', 'human', 'none')

# Every allowed supervisor action must pair with a matching target agent.
ACTION_ALLOWED_TARGETS = {
    'retry_stage': frozenset({'research', 'curator', 'outline', 'writer', 'check', 'editor'}),
    'repair_outline': frozenset({'outline'}),
    'request_research': frozenset({'research'}),
    'repair_citations': frozenset({'check', 'writer'}),
    'revise_content': frozenset({'writer'}),
    'reverify': frozenset({'check'}),
    'reevaluate_editor': frozenset({'editor'}),
    'continue_workflow': frozenset({'editor', 'check', 'writer', 'none'}),
    'request_human_decision': frozenset({'human'}),
    'finish': frozenset({'none'}),
}

SUPERVISOR_DECISION_SCHEMA = obj({
    'action': {'type': 'string', 'enum': list(SUPERVISOR_ACTIONS)},
    'target_agent': {'type': 'string', 'enum': list(SUPERVISOR_TARGETS)},
    'reason': {**STR, 'maxLength': 400},
    'affected_claim_ids': {'type': 'array', 'maxItems': 50, 'items': STR},
    'affected_sections': {'type': 'array', 'maxItems': 20, 'items': STR},
    'instructions': {'type': 'string', 'maxLength': 1200},
    'expected_improvement': {'type': 'string', 'maxLength': 400},
})

SUPERVISOR_SYSTEM_PROMPT = (
    'Bạn là Bé Lứt, Supervisor Agent giám sát chất lượng và điều phối phục hồi cho tòa soạn Folia. '
    'Bạn chỉ chọn MỘT hành động tiếp theo hợp lệ từ danh sách allowed_actions dựa trên tóm tắt có cấu trúc.\n'
    'Nguyên tắc bắt buộc:\n'
    '- Không tự đổi verdict của khẳng định thành supported.\n'
    '- Không bịa nguồn, số liệu, trích dẫn hay liên kết nội bộ.\n'
    '- Không hạ tiêu chuẩn Tier A/B cho số liệu và không bỏ qua khẳng định mâu thuẫn.\n'
    '- Không xóa hàng loạt nội dung làm mất câu hỏi mục tiêu (target_prompts).\n'
    '- Không tự phê duyệt bài viết hoặc tự đăng WordPress.\n'
    '- Không yêu cầu tăng ngân sách hay sửa chính sách kiểm chứng.\n'
    'Ưu tiên xử lý nhóm vấn đề cùng nguyên nhân:\n'
    '1. Nếu thiếu bằng chứng cho thông tin quan trọng và được phép tìm nguồn -> chọn request_research (target_agent=research).\n'
    '2. Nếu nguồn không có con số hoặc chi tiết quá hẹp nhưng hỗ trợ ý rộng hơn -> chọn revise_content (target_agent=writer) '
    'và ghi rõ hướng dẫn thu hẹp khẳng định về đúng phạm vi nguồn hỗ trợ hoặc bỏ chi tiết phụ không làm mất giá trị bài. '
    'Đặc biệt, khi auto_revisions == 0 (Bé Gạo chưa sửa bài lần nào) và contradicted == 0, LUÔN ưu tiên chọn revise_content '
    'nếu các khẳng định thiếu căn cứ là số liệu thiếu chuẩn Tier A/B (tier_insufficient như nhiệt độ, thời gian, số lần dùng) '
    'hoặc chi tiết có thể diễn đạt lại định tính theo nguồn hiện có để bài tiếp tục sang Bé Đậu và Bé Cám.\n'
    '3. Nếu nhận xét của Bé Cám về cấu trúc dàn ý không thể sửa cục bộ -> repair_outline (target_agent=outline).\n'
    '4. Chỉ chọn request_human_decision (target_agent=human) khi khẳng định cốt lõi không thể thu hẹp mà không phá vỡ bài viết '
    '(ví dụ chứng nhận lâm sàng, số liệu kiểm định độc quyền) hoặc khi đã thử tự sửa mà vẫn còn mâu thuẫn/lỗi không giảm.\n'
    'Viết reason, instructions và expected_improvement bằng tiếng Việt tự nhiên, ngắn gọn, không dùng ký tự em dash hay en dash. '
    'Trả duy nhất JSON đúng schema.'
)

RETRYABLE_TECHNICAL_CODES = frozenset({
    'timeout', 'timeout_read', 'timeout_connect', 'timeout_write', 'timeout_pool',
    'connection', 'invalid_response',
})
RETRYABLE_HTTP_STATUSES = frozenset({429, 500, 502, 503, 504})
NON_RETRYABLE_CODES = frozenset({
    'user_stopped', 'run_budget', 'model_unavailable', 'search_unconfigured',
    'missing_sources', 'stale_verification', 'verification_context_oversized',
})
NON_RETRYABLE_HTTP_STATUSES = frozenset({400, 401, 403, 404, 422})
NON_RETRYABLE_DIAGNOSTIC_CODES = frozenset({
    'invalid_api_key', 'api_key_is_blocked', 'api_key_is_not_allowed',
    'data_residency_region_mismatch', 'model_not_found',
})

MANDATORY_EDITOR_RULES = frozenset({'geo-direct-answer', 'geo-prompt-quality', 'brand-claims'})
DATA_GAP_PATTERN = re.compile(
    r'thiếu\s+(?:nguồn|dữ\s+liệu|bằng\s+chứng|thông\s+tin)|bổ\s+sung\s+(?:nguồn|dữ\s+liệu|thông\s+tin)',
    re.IGNORECASE,
)


def supervisor_limits(article):
    """Return effective bounded limits; caller config can only narrow or configure centrally."""
    custom = article.get('supervisorConfig') if isinstance(article.get('supervisorConfig'), dict) else {}
    return {
        'maxAutoRevisions': max(1, min(5, int(custom.get('maxAutoRevisions', MAX_AUTO_REVISIONS)))),
        'maxLlmCalls': max(0, min(4, int(custom.get('maxLlmCalls', MAX_SUPERVISOR_LLM_CALLS)))),
        'maxOutlineRepairs': max(0, min(3, int(custom.get('maxOutlineRepairs', MAX_OUTLINE_REPAIRS)))),
        'maxResearchRecoveries': max(0, min(2, int(custom.get('maxResearchRecoveries', MAX_RESEARCH_RECOVERIES)))),
        'maxTechnicalRetries': max(0, min(3, int(custom.get('maxTechnicalRetries', MAX_TECHNICAL_RETRIES)))),
    }


def ensure_supervisor(article):
    limits = supervisor_limits(article)
    sup = article.get('supervisor')
    if not isinstance(sup, dict):
        sup = {
            'state': 'watching',
            'llmCalls': 0,
            'maxLlmCalls': limits['maxLlmCalls'],
            'autoRevisions': 0,
            'maxAutoRevisions': limits['maxAutoRevisions'],
            'technicalRetries': 0,
            'researchRecoveries': 0,
            'outlineRepairs': 0,
            'interventions': 0,
            'lastSummary': '',
            'lastDecision': None,
            'evidenceSummary': None,
            'history': [],
            'stateContentHash': content_hash(article),
            'stateEvidenceHash': evidence_hash(article),
            'stateContentVersion': article.get('contentVersion', 0),
            'metrics': {'totalLlmMs': 0, 'inputTokens': 0, 'outputTokens': 0, 'failedLlmCalls': 0},
        }
        article['supervisor'] = sup
    else:
        sup.setdefault('state', 'watching')
        sup.setdefault('llmCalls', 0)
        sup['maxLlmCalls'] = limits['maxLlmCalls']
        sup.setdefault('autoRevisions', 0)
        sup['maxAutoRevisions'] = limits['maxAutoRevisions']
        sup.setdefault('technicalRetries', 0)
        sup.setdefault('researchRecoveries', 0)
        sup.setdefault('outlineRepairs', 0)
        sup.setdefault('interventions', 0)
        sup.setdefault('lastSummary', '')
        sup.setdefault('lastDecision', None)
        sup.setdefault('evidenceSummary', None)
        sup.setdefault('history', [])
        sup.setdefault('stateContentHash', content_hash(article))
        sup.setdefault('stateEvidenceHash', evidence_hash(article))
        sup.setdefault('stateContentVersion', article.get('contentVersion', 0))
        metrics = sup.setdefault('metrics', {'totalLlmMs': 0, 'inputTokens': 0, 'outputTokens': 0, 'failedLlmCalls': 0})
        metrics.setdefault('failedLlmCalls', 0)
    return sup


def reset_supervisor(article):
    for key in ('supervisor', 'supervisorGuidance', 'lastCitationRepairKey', 'outlineRepairRequest', 'outlineRepairedBySupervisor'):
        article.pop(key, None)


def invalidate_supervisor_state(article):
    """Invalidate stale readiness state without resetting budgets or intervention history."""
    article.pop('lastCitationRepairKey', None)
    sup = article.get('supervisor')
    if not isinstance(sup, dict):
        return
    if sup.get('state') in {'ready', 'escalated'}:
        sup['state'] = 'stale'
        sup['lastSummary'] = 'Nội dung hoặc nguồn đã thay đổi; cần kiểm chứng và đánh giá lại trước khi gửi duyệt.'
        sup['stateContentHash'] = content_hash(article)
        sup['stateEvidenceHash'] = evidence_hash(article)
        sup['stateContentVersion'] = article.get('contentVersion', 0)


def supervisor_public_view(article):
    sup = article.get('supervisor')
    if not isinstance(sup, dict):
        return None
    state = sup.get('state', 'watching')
    last_summary = sup.get('lastSummary', '')
    if state == 'ready':
        from .content import can_approve
        hashes_match = (
            sup.get('stateContentHash') == content_hash(article)
            and sup.get('stateEvidenceHash') == evidence_hash(article)
            and sup.get('stateContentVersion') == article.get('contentVersion', 0)
        )
        if not hashes_match or article.get('status') != 'review' or can_approve(article):
            state = 'stale'
            last_summary = 'Nội dung hoặc nguồn đã thay đổi; cần kiểm chứng và đánh giá lại trước khi gửi duyệt.'
    return {
        'state': state,
        'llmCalls': sup.get('llmCalls', 0),
        'maxLlmCalls': sup.get('maxLlmCalls', MAX_SUPERVISOR_LLM_CALLS),
        'autoRevisions': sup.get('autoRevisions', 0),
        'maxAutoRevisions': sup.get('maxAutoRevisions', MAX_AUTO_REVISIONS),
        'interventions': sup.get('interventions', 0),
        'lastSummary': last_summary,
        'evidenceSummary': copy.deepcopy(sup.get('evidenceSummary')),
        'metrics': copy.deepcopy(sup.get('metrics', {'totalLlmMs': 0, 'inputTokens': 0, 'outputTokens': 0, 'failedLlmCalls': 0})),
    }


def _emit_supervisor_state(article, state, message=None, *, observe=None):
    sup = ensure_supervisor(article)
    sup['state'] = state
    sup['stateContentHash'] = content_hash(article)
    sup['stateEvidenceHash'] = evidence_hash(article)
    sup['stateContentVersion'] = article.get('contentVersion', 0)
    if message:
        sup['lastSummary'] = message
    if observe:
        observe({
            'node': 'supervisor',
            'supervisorState': state,
            'message': message or {
                'watching': 'Đang theo dõi tiến độ tạo bài.',
                'analyzing': 'Đang phân tích kết quả kiểm tra và chọn hướng xử lý.',
                'coordinating': 'Đang điều phối các bé xử lý vấn đề.',
                'escalated': 'Cần bạn xem xét và quyết định.',
                'ready': 'Bài viết đã đủ điều kiện gửi duyệt.',
                'stale': 'Nội dung hoặc nguồn đã thay đổi; cần kiểm chứng lại.',
            }.get(state, 'Đang theo dõi.'),
            'at': now(),
        })


def _record_decision(article, *, trigger, mode, action, target_agent, reason, metrics=None):
    sup = ensure_supervisor(article)
    entry = {
        'at': now(),
        'trigger': trigger,
        'mode': mode,
        'action': action,
        'targetAgent': target_agent,
        'reason': reason[:300],
        'contentHash': content_hash(article),
        'evidenceHash': evidence_hash(article),
        'metrics': copy.deepcopy(metrics or {}),
    }
    sup['history'].append(entry)
    # Bound persisted history per article.
    if len(sup['history']) > 20:
        sup['history'] = sup['history'][-20:]
    sup['lastDecision'] = {
        'action': action,
        'targetAgent': target_agent,
        'mode': mode,
        'reason': reason[:300],
        'at': entry['at'],
    }
    if action not in {'continue_workflow', 'finish'}:
        sup['interventions'] = sup.get('interventions', 0) + 1
    return entry


def is_retryable_technical_error(error):
    """Return True only for bounded transient transport/provider failures."""
    if not isinstance(error, ProviderError):
        return False
    if error.code in NON_RETRYABLE_CODES:
        return False
    diag_code = (error.diagnostics or {}).get('code')
    diag_type = (error.diagnostics or {}).get('type')
    if diag_code in NON_RETRYABLE_DIAGNOSTIC_CODES or diag_type in {'authentication_error', 'permission_error'}:
        return False
    if error.http_status in NON_RETRYABLE_HTTP_STATUSES:
        return False
    if error.code in RETRYABLE_TECHNICAL_CODES:
        return True
    if error.code == 'provider_http' and (error.http_status in RETRYABLE_HTTP_STATUSES or error.http_status is None):
        return True
    return False


# ---------------------------------------------------------------------------
# 1. Outline field-level self-recovery (Section 4.1)
# ---------------------------------------------------------------------------

OUTLINE_FIELD_LABELS = {
    'title': 'tiêu đề',
    'sections.0.heading': 'H2 đầu',
    'meta_description': 'mô tả SEO',
}


def classify_outline_repair(error):
    """Identify targeted outline fields that can be patched without rewriting the whole plan."""
    if not isinstance(error, ProviderError) or error.code != 'invalid_output':
        return None
    output = error.output
    if not isinstance(output, dict):
        return None
    if not isinstance(output.get('sections'), list) or not output['sections']:
        return None
    if not isinstance(output.get('primary_keyword'), str) or not output['primary_keyword'].strip():
        return None

    details = error.details or []
    fields = []
    keyword_fields = []
    meta_length_issue = False
    title_length_issue = False
    for detail in details:
        path = detail.get('path')
        rule = detail.get('rule')
        if path in OUTLINE_FIELD_LABELS:
            if path not in fields:
                fields.append(path)
            if rule == 'keyword' and path not in keyword_fields:
                keyword_fields.append(path)
            if path == 'title' and rule in {'minLength', 'maxLength', 'seo_title_length'}:
                title_length_issue = True
            if path == 'meta_description' and rule in {'minLength', 'maxLength'}:
                meta_length_issue = True

    if not fields:
        # Check keyword presence and length constraints directly on the returned outline.
        keyword = output['primary_keyword'].strip().casefold()
        for path, text in (
            ('title', output.get('title', '')),
            ('sections.0.heading', output['sections'][0].get('heading', '') if isinstance(output['sections'][0], dict) else ''),
            ('meta_description', output.get('meta_description', '')),
        ):
            if isinstance(text, str) and keyword not in text.casefold():
                fields.append(path)
                keyword_fields.append(path)
        title_val = output.get('title', '')
        if isinstance(title_val, str) and not (8 <= len(title_val.strip()) <= 70):
            if 'title' not in fields:
                fields.append('title')
            title_length_issue = True
        meta = output.get('meta_description', '')
        if isinstance(meta, str) and not (META_DESCRIPTION['minLength'] <= len(meta) <= META_DESCRIPTION['maxLength']):
            if 'meta_description' not in fields:
                fields.append('meta_description')
            meta_length_issue = True

    if not fields:
        return None

    schema_props = {}
    current_values = {'primary_keyword': output['primary_keyword']}
    if 'title' in fields:
        schema_props['title'] = {'type': 'string', 'minLength': 8, 'maxLength': 70}
        current_values['title'] = output.get('title', '')
    if 'sections.0.heading' in fields:
        schema_props['first_h2_heading'] = {'type': 'string', 'minLength': 4, 'maxLength': 180}
        current_values['first_h2_heading'] = output['sections'][0].get('heading', '')
    if 'meta_description' in fields:
        schema_props['meta_description'] = copy.deepcopy(META_DESCRIPTION)
        current_values['meta_description'] = output.get('meta_description', '')

    labels = [OUTLINE_FIELD_LABELS[path] for path in fields]
    label_text = ', '.join(labels[:-1]) + ' và ' + labels[-1] if len(labels) > 1 else labels[0]
    if keyword_fields:
        reason = f'Bài viết còn thiếu từ khóa chính trong {label_text}.'
    elif title_length_issue:
        reason = 'Tiêu đề dàn ý chưa đúng độ dài 8 đến 70 ký tự.'
    elif meta_length_issue:
        reason = 'Mô tả SEO trong dàn ý chưa đúng độ dài 50 đến 160 ký tự.'
    else:
        reason = f'Dàn ý cần chỉnh lại {label_text}.'

    return {
        'fields': fields,
        'keyword_fields': keyword_fields,
        'schema': obj(schema_props),
        'current_values': current_values,
        'reason': reason,
        'labels': labels,
    }


def attempt_outline_field_repair(article, call, error, prompts, *, observe=None):
    """Ask Bé Mè to fix only the invalid outline fields while preserving valid sections and FAQ."""
    sup = ensure_supervisor(article)
    limits = supervisor_limits(article)
    if sup.get('outlineRepairs', 0) >= limits['maxOutlineRepairs']:
        return None
    spec = classify_outline_repair(error)
    if not spec:
        return None

    sup['outlineRepairs'] = sup.get('outlineRepairs', 0) + 1
    _emit_supervisor_state(article, 'coordinating', spec['reason'], observe=observe)
    log(
        article,
        'supervisor',
        f"{spec['reason']} Mình đã nhờ Bé Mè chỉnh lại đúng phần còn thiếu trong dàn ý.",
        'handoff',
        recipient='outline',
    )
    _record_decision(
        article,
        trigger='outline_validation_error',
        mode='rule',
        action='repair_outline',
        target_agent='outline',
        reason=spec['reason'],
        metrics={'fields': spec['fields']},
    )

    preserved = copy.deepcopy(error.output)
    keyword = preserved['primary_keyword'].strip()
    instruction = (
        f'Chỉ sửa đúng các trường được yêu cầu trong JSON để đáp ứng quy tắc dàn ý, giữ nguyên ý nghĩa chủ đề. '
        f'Từ khóa chính "{keyword}" PHẢI xuất hiện nguyên cụm liền nhau (không phân biệt hoa thường) trong mọi trường được yêu cầu sửa. '
        'Nếu sửa title: dài 8 đến 70 ký tự. '
        'Nếu sửa meta_description: dài 50 đến 160 ký tự, nhắm khoảng 110 đến 145 ký tự. '
        'Không dùng em dash (U+2014) hoặc en dash (U+2013). Không bịa thêm dữ kiện hay số liệu.'
    )

    def _trim_title_preserving_keyword(title_text, kw):
        cleaned = ' '.join(str(title_text or '').split()).strip()
        if len(cleaned) <= 70:
            return cleaned
        kw_low = kw.casefold()
        idx = cleaned.casefold().find(kw_low)
        if idx >= 0:
            end_kw = idx + len(kw)
            if end_kw <= 70:
                trimmed = cleaned[:70].rsplit(' ', 1)[0].rstrip(' ,;:-–—?')
                if len(trimmed) >= end_kw and kw_low in trimmed.casefold():
                    return trimmed
            # Keyword starts late in the long title; anchor around the keyword span.
            window = cleaned[idx:idx + 70]
            if len(window) == 70 and idx + 70 < len(cleaned) and cleaned[idx + 70] != ' ':
                window = window.rsplit(' ', 1)[0]
            window = window.rstrip(' ,;:-–—?')
            if 8 <= len(window) <= 70 and kw_low in window.casefold():
                return window[0].upper() + window[1:]
        return cleaned[:70].rsplit(' ', 1)[0].rstrip(' ,;:-–—?')

    def _merge_and_validate(patch):
        merged = copy.deepcopy(preserved)
        if 'title' in patch:
            merged['title'] = _trim_title_preserving_keyword(patch['title'], keyword)
        if 'first_h2_heading' in patch:
            merged['sections'][0]['heading'] = patch['first_h2_heading']
        if 'meta_description' in patch:
            merged['meta_description'] = patch['meta_description']
        return validate_outline(merged, prompts)

    # Relax schema maxLength on title slightly so slightly-over-70 LLM repairs can be cleanly
    # trimmed at a word boundary preserving primary_keyword instead of failing JSON validation.
    repair_schema = copy.deepcopy(spec['schema'])
    if 'title' in repair_schema.get('properties', {}):
        repair_schema['properties']['title']['maxLength'] = 120

    try:
        patch = call(
            'outline',
            instruction,
            {
                'topic': article.get('requestedTopic') or article.get('title', ''),
                'primary_keyword': keyword,
                'fields_to_repair': spec['fields'],
                'current_values': spec['current_values'],
                'validation_error': str(error),
            },
            repair_schema,
            'geo_outline_field_repair',
            1200,
            validate_output=_merge_and_validate,
        )
        merged = _merge_and_validate(patch)
    except ProviderError:
        # Deterministic last-resort trim when the only remaining outline defect is title > 70 chars.
        if spec['fields'] == ['title'] and keyword.casefold() in str(preserved.get('title', '')).casefold():
            candidate = copy.deepcopy(preserved)
            candidate['title'] = _trim_title_preserving_keyword(candidate['title'], keyword)
            merged = validate_outline(candidate, prompts)
        else:
            raise
    _emit_supervisor_state(article, 'watching', 'Bé Mè đã chỉnh lại dàn ý hợp lệ.', observe=observe)
    return merged


# ---------------------------------------------------------------------------
# 2. Research diagnostics & recovery (Section 4.2)
# ---------------------------------------------------------------------------

def format_research_stop_summary(web_research):
    """Report accurate phase timing and real search counts instead of misleading 0/20 messages."""
    if not isinstance(web_research, dict):
        return ''
    budget = web_research.get('budget') or {}
    stop_reason = web_research.get('stopReason')
    timings = web_research.get('phaseTimings') or {}
    reason_label = {
        'time_budget_exhausted': 'hết thời gian tìm kiếm',
        'search_budget_exhausted': 'hết lượt tìm kiếm',
        'url_budget_exhausted': 'đã xét hết số URL cho lần chạy này',
        'search_plan_exhausted': 'đã thử hết truy vấn trong kế hoạch',
    }.get(stop_reason)
    if not reason_label:
        return ''

    allowlist_searches = budget.get('searches', 0)
    discovery_searches = budget.get('discoverySearches', 0)
    max_searches = budget.get('maxSearches', 0)
    total_searches = allowlist_searches + discovery_searches

    if stop_reason == 'url_budget_exhausted':
        usage = f"{budget.get('urlsFound', 0)}/{budget.get('maxUrls', 0)} URL"
    elif discovery_searches and allowlist_searches == 0:
        usage = f"{discovery_searches} lượt khám phá nguồn, {allowlist_searches}/{max_searches} lượt tìm trong nguồn tin cậy"
    elif discovery_searches:
        usage = f"{total_searches} lượt tìm ({discovery_searches} khám phá, {allowlist_searches}/{max_searches} nguồn tin cậy)"
    else:
        usage = f"{allowlist_searches}/{max_searches} lượt tìm"

    phase_note = ''
    if timings:
        top_phase, top_ms = max(timings.items(), key=lambda kv: kv[1] or 0)
        if top_ms and top_ms >= 500:
            phase_names = {
                'discoveryMs': 'khám phá và đánh giá tên miền',
                'searchFetchMs': 'tìm và tải trang nguồn',
                'retrievalMs': 'đánh giá và chọn đoạn bằng chứng',
                'followupMs': 'tìm bổ sung theo khoảng trống',
            }
            phase_label = phase_names.get(top_phase)
            if phase_label:
                secs = round(top_ms / 1000, 1)
                phase_note = f"; tốn thời gian nhất ở khâu {phase_label} ({secs}s)"

    return f"Dừng nghiên cứu: {reason_label} ({usage}{phase_note})."


def can_attempt_research_recovery(article, research, web_research, *, remaining_calls):
    sup = ensure_supervisor(article)
    limits = supervisor_limits(article)
    if sup.get('researchRecoveries', 0) >= limits['maxResearchRecoveries']:
        return False
    if remaining_calls < 2:
        return False
    if article.get('researchMode') != 'web':
        return False
    if (article.get('researchConsent') or {}).get('status') == 'declined':
        return False
    if not web_research:
        return False
    stop_reason = web_research.get('stopReason')
    discovery_status = web_research.get('discoveryStatus')
    coverage = (research or {}).get('coverage')
    if article.get('sourceIds') and coverage == 'sufficient':
        return False
    zero_sources = not article.get('sourceIds')
    partial_with_gaps = (
        coverage == 'partial'
        and bool((research or {}).get('missingQuestions'))
    )
    # Recover after abnormal interruption (timeout or incomplete fetch),
    # OR when zero usable sources or partial coverage with explicit missing questions
    # exhausted the initial URL/query plan while search budget still remains.
    recoverable_stop = (
        stop_reason == 'time_budget_exhausted'
        or discovery_status == 'incomplete_fetch'
        or ((zero_sources or partial_with_gaps) and stop_reason in {'url_budget_exhausted', 'search_plan_exhausted'})
    )
    if not recoverable_stop:
        return False
    budget = web_research.get('budget') or {}
    searches_used = budget.get('searches', 0)
    max_searches = budget.get('maxSearches', 20)
    if searches_used >= max_searches:
        return False
    return True


def build_recovery_queries(article, topic, missing_questions, attempted_queries, call):
    """Build distinct, focused Vietnamese and English queries for research recovery."""
    attempted_norm = {clean(q).casefold() for q in attempted_queries if isinstance(q, str) and q.strip()}
    zero_sources = not article.get('sourceIds')
    fallback_candidates = []
    for q in (missing_questions or []):
        text = clean(q)
        if 3 <= len(text) <= 220 and text.casefold() not in attempted_norm:
            fallback_candidates.append(text)
    llm_candidates = []
    instruction = (
        'Các truy vấn trước chưa tìm được nguồn web phù hợp (0 nguồn được chọn), thường do truy vấn quá hẹp, gắn tên thương hiệu nhỏ hoặc con số gói cụ thể (ví dụ "12 vị"). '
        'Hãy tạo 2 truy vấn tiếng Việt tự nhiên (lược bỏ tên thương hiệu nhỏ và số lượng gói cụ thể để tìm bài hướng dẫn/phân loại thực tế về đúng nhóm sản phẩm) '
        'và 1 truy vấn tiếng Anh TỰ NHIÊN theo đúng thuật ngữ ngành (4-10 từ, TUYỆT ĐỐI KHÔNG dịch từng chữ kiểu "12-taste trial box" hay "warming taste"; '
        'ví dụ dùng "tea sampler assortment box floral herbal spiced guide"), chưa trùng với attempted_queries. Không thêm khẳng định mới.'
        if zero_sources else
        'Tạo 2 đến 3 truy vấn tìm kiếm ngắn, cụ thể hơn và chưa trùng với attempted_queries để tìm bằng chứng trực tiếp cho chủ đề và các câu hỏi còn thiếu. '
        'Bổ sung ít nhất 1 truy vấn tiếng Việt và 1 truy vấn tiếng Anh tương đương giữ nguyên phạm vi và chủ thể. Không thêm khẳng định mới.'
    )
    try:
        variants = call(
            'research-query',
            instruction,
            {
                'topic': topic[:240],
                'missing_questions': list(missing_questions or [])[:4],
                'attempted_queries': list(attempted_queries or [])[:8],
            },
            obj({
                'vietnameseQueries': {'type': 'array', 'minItems': 1, 'maxItems': 2, 'items': {**STR, 'minLength': 3, 'maxLength': 180}},
                'englishQuery': {'type': 'string', 'minLength': 3, 'maxLength': 180, 'pattern': '^[ -~]+$'},
            }),
            'geo_research_recovery_queries',
            500,
        )
        for q in [*variants.get('vietnameseQueries', []), variants.get('englishQuery', '')]:
            text = clean(q)
            if 3 <= len(text) <= 180 and text.casefold() not in attempted_norm and text not in llm_candidates:
                llm_candidates.append(text)
    except ProviderError:
        pass
    ordered = (llm_candidates + fallback_candidates) if zero_sources else (fallback_candidates + llm_candidates)
    deduped = []
    for q in ordered:
        if q not in deduped:
            deduped.append(q)
    return deduped[:3]


# ---------------------------------------------------------------------------
# 2b. Valid Inference / Logical Reasoning Acceptance by Bé Đậu (Server-Guarded)
# ---------------------------------------------------------------------------

MAX_OBVIOUS_ACCEPT_RATIO = 0.20
MIN_SUPPORTED_RATIO_FOR_OBVIOUS = 0.80

_HIGH_RISK_CLAIM_RE = re.compile(
    r'(?<!\w)(?:'
    r'chữa|điều\s+trị|ngăn\s+ngừa|phòng\s+ngừa|phòng\s+chống|chống\s+ung\s+thư|ung\s+thư|'
    r'bệnh|độc\s+hại|tác\s+dụng\s+phụ|dị\s+ứng|bà\s+bầu|mang\s+thai|thai\s+nhi|trẻ\s+em|trẻ\s+nhỏ|'
    r'chứng\s+nhận|kiểm\s+định|lâm\s+sàng|iso|fda|tiêu\s+chuẩn|'
    r'hiệu\s+quả\s+hơn|tốt\s+nhất|rẻ\s+nhất|an\s+toàn\s+tuyệt\s+đối|độc\s+quyền|cam\s+kết|đảm\s+bảo|'
    r'giảm\s+cân|huyết\s+áp|tiểu\s+đường|tim\s+mạch|caffeine|kháng\s+sinh|kháng\s+viêm|thuốc|'
    r'giá|vnđ|vnd|đồng|usd|phần\s+trăm|độ\s*c|gram|ml|lít'
    r')(?!\w)|%',
    re.IGNORECASE,
)

_DETERMINISTIC_OBVIOUS_PATTERNS = (
    (re.compile(r'(?:bảng|danh\s+sách|phần|mục)\s+dưới\s+đây|dưới\s+đây\s+là\s+(?:gợi\s+ý|các\s+bước|tóm\s+tắt)', re.IGNORECASE),
     'Câu dẫn cấu trúc giới thiệu bảng/mục trong bài, không phải khẳng định cần trích nguồn.'),
    (re.compile(r'(?:tùy|theo)\s+(?:khẩu\s+vị|sở\s+thích|nhu\s+cầu|gu|nhịp\s+của\s+mình)|điều\s+chỉnh\s+theo\s+(?:khẩu\s+vị|độ\s+đậm\s+nhẹ|sở\s+thích)|tỷ\s+lệ\s+pha\s+có\s+thể\s+linh\s+hoạt', re.IGNORECASE),
     'Gợi ý điều chỉnh linh hoạt theo khẩu vị cá nhân, không phải thông số cần trích nguồn.'),
    (re.compile(r'nếu\s+(?:bạn\s+)?thích\s+.{2,40}(?:có\s+thể\s+(?:thử|chọn)|hãy\s+(?:thử|chọn))|thử\s+nhiều\s+vị\s+.{0,40}tìm\s+hương', re.IGNORECASE),
     'Gợi ý lựa chọn hương vị theo sở thích cá nhân, hiển nhiên không cần nguồn độc lập.'),
    (re.compile(r'^(?:một\s+lượng\s+vừa|vừa\s+đủ|tùy\s+chọn|không\s+bắt\s+buộc|nhưng\s+không\s+phải\s+lúc\s+nào\s+cũng\s+bắt\s+buộc)\.?$', re.IGNORECASE),
     'Cụm định lượng ước lệ/tùy chọn hiển nhiên, không mang dữ kiện thực tế cần dẫn nguồn.'),
    (re.compile(r'quen\s+thuộc\s+với\s+người\s+uống|dễ\s+(?:hình\s+dung|thưởng\s+thức\s+tại\s+nhà)|không\s+cần\s+quá\s+nhiều\s+dụng\s+cụ|theo\s+cách\s+riêng\s+của\s+mình', re.IGNORECASE),
     'Diễn đạt trải nghiệm đời thường mang tính hiển nhiên, không cần dẫn nguồn chuyên môn.'),
    (re.compile(r'^(?:nên\s+|hãy\s+|có\s+thể\s+)?bảo\s+quản\b.{0,80}\b(?:nơi\s+khô\s+ráo|khô\s+mát|hũ\s+kín|hộp\s+kín|túi\s+kín|đậy\s+kín|tránh\s+(?:ánh\s+nắng|độ\s+ẩm|ẩm|mùi))', re.IGNORECASE),
     'Lời khuyên bảo quản đời thường (khô ráo, kín, tránh nắng hoặc ẩm), hiển nhiên không cần dẫn nguồn riêng.'),
    (re.compile(r'(?:thưởng\s+thức|dùng|uống)\s+(?:nguyên\s+tách\s+)?(?:khi\s+còn\s+nóng|nóng)\b|(?:đóng|đậy)\s+kín\s+(?:hộp|hũ|túi)', re.IGNORECASE),
     'Gợi ý cách thưởng thức hoặc thao tác đời thường, hiển nhiên không cần dẫn nguồn.'),
    (re.compile(r'(?:tìm\s+hiểu|khám\s+phá|xem|đọc)\s+thêm\b.{0,90}(?:bộ\s+sưu\s+tập|website|trang|cửa\s+hàng|danh\s+mục|sản\s+phẩm)', re.IGNORECASE),
     'Gợi ý đọc tiếp hoặc khám phá thêm trong chính thương hiệu, không phải khẳng định cần dẫn nguồn.'),
    (re.compile(r'nếu\s+(?:bạn\s+)?(?:thích|muốn)\s+.{2,60}(?:cân\s+nhắc|lựa\s+chọn|chọn|thử)', re.IGNORECASE),
     'Gợi ý lựa chọn theo sở thích cá nhân, hiển nhiên không cần dẫn nguồn.'),
)

OBVIOUS_TRIAGE_SCHEMA = obj({
    'decisions': {
        'type': 'array',
        'items': obj({
            'id': STR,
            'acceptable': {'type': 'boolean'},
            'reason': {**STR, 'maxLength': 280},
            'premiseEvidenceIds': {'type': 'array', 'maxItems': 3, 'items': STR},
            'suggestedCorrection': {'type': 'string', 'maxLength': 320},
        }),
    },
})


_NAVIGATIONAL_RE = re.compile(
    r'(?:tìm\s+hiểu|khám\s+phá|xem|đọc)\s+thêm\b.{0,90}(?:bộ\s+sưu\s+tập|website|trang|cửa\s+hàng|danh\s+mục|sản\s+phẩm)',
    re.IGNORECASE,
)


def is_claim_eligible_obvious(claim):
    """Hard server-side eligibility filter: only low-risk qualitative no_relevant_sources claims."""
    if not isinstance(claim, dict) or not claim.get('checked'):
        return False
    if claim.get('verdict') != 'unverifiable':
        return False
    if claim.get('abstainReason') != 'no_relevant_sources':
        return False
    text = clean(claim.get('text') or '')
    navigational = bool(_NAVIGATIONAL_RE.search(text))
    if claim.get('claimType') in {'numerical', 'quantitative'} and not navigational:
        return False
    if not text or len(text) > 260 or (re.search(r'\d', text) and not navigational):
        return False
    if _HIGH_RISK_CLAIM_RE.search(text):
        return False
    return True


def is_valid_supervisor_accepted_claim(claim, all_claims=()):
    """Server-side gate verifying a Bé Lứt obvious-claim exemption is valid and within safe bounds."""
    if not isinstance(claim, dict) or claim.get('supervisorAccepted') is not True:
        return False
    if not clean(claim.get('supervisorAcceptReason') or ''):
        return False
    if not is_claim_eligible_obvious(claim):
        return False
    claims = list(all_claims or ())
    if claims:
        total = len(claims)
        if any(c.get('checked') and c.get('verdict') == 'contradicted' for c in claims):
            return False
        supported = sum(1 for c in claims if c.get('checked') and c.get('verdict') == 'supported')
        accepted = sum(
            1 for c in claims
            if c.get('supervisorAccepted') is True and is_claim_eligible_obvious(c) and clean(c.get('supervisorAcceptReason') or '')
        )
        if supported / total < MIN_SUPPORTED_RATIO_FOR_OBVIOUS:
            return False
        if accepted / total > MAX_OBVIOUS_ACCEPT_RATIO:
            return False
    return True


def claim_resolved(claim, all_claims=()):
    """True when a claim is verified supported OR validly exempted as obvious by Bé Lứt."""
    if not isinstance(claim, dict) or not claim.get('checked'):
        return False
    if claim.get('verdict') == 'supported':
        return True
    return is_valid_supervisor_accepted_claim(claim, all_claims)


def _sync_verification_claims(article):
    ver = article.get('verification')
    if isinstance(ver, dict) and isinstance(ver.get('claims'), list) and len(ver['claims']) == len(article.get('claims', [])):
        ver['claims'] = copy.deepcopy(article['claims'])


def accept_obvious_claims(article, call=None, *, observe=None, allow_llm=True):
    """Bé Đậu evaluates remaining low-risk unverifiable claims via grounded logical inference.

    - Never changes Bé Đậu's base `verdict` (stays 'unverifiable'); adds transparent `supervisorAccepted`
      metadata, Bé Đậu's reasoning note, and optional premise evidence citations from existing sources.
    - When a claim is not directly acceptable as valid inference but can be narrowed to fit source
      premises, Bé Đậu attaches `suggestedCorrection` for Bé Lứt to hand off to Bé Gạo.
    - Enforces hard server guardrails: 0 contradictions, >= 80% genuinely supported, <= 20% accepted,
      0 digits, 0 high-risk medical/safety/certification/price/comparative claims.
    Returns count of newly accepted claims.
    """
    claims = article.get('claims') or []
    total = len(claims)
    if total == 0:
        return 0
    if any(c.get('checked') and c.get('verdict') == 'contradicted' for c in claims):
        return 0
    supported = sum(1 for c in claims if c.get('checked') and c.get('verdict') == 'supported')
    if supported / total < MIN_SUPPORTED_RATIO_FOR_OBVIOUS:
        return 0
    max_accepted = int(total * MAX_OBVIOUS_ACCEPT_RATIO)
    if max_accepted <= 0:
        return 0
    already_accepted = sum(
        1 for c in claims
        if c.get('supervisorAccepted') is True and is_claim_eligible_obvious(c) and clean(c.get('supervisorAcceptReason') or '')
    )
    remaining_slots = max_accepted - already_accepted
    if remaining_slots <= 0:
        return 0

    candidates = [c for c in claims if not c.get('supervisorAccepted') and is_claim_eligible_obvious(c)]
    if not candidates:
        return 0

    newly_accepted = []
    still_pending = []
    for c in candidates:
        matched_reason = None
        for pattern, reason in _DETERMINISTIC_OBVIOUS_PATTERNS:
            if pattern.search(c['text']):
                matched_reason = reason
                break
        if matched_reason and len(newly_accepted) < remaining_slots:
            c['supervisorAccepted'] = True
            c['acceptedBy'] = 'check'
            c['supervisorAcceptReason'] = matched_reason
            c['supervisorAcceptedAt'] = now()
            newly_accepted.append(c)
        else:
            still_pending.append(c)

    # Bounded LLM reasoning pass executed by Bé Đậu (fact-check) using existing source chunks as premises
    # (at most once per content version; separate from Bé Lứt's strategic LLM call cap).
    sup = ensure_supervisor(article)
    cur_hash = content_hash(article)
    remaining_slots = max_accepted - (already_accepted + len(newly_accepted))
    suggested_updates = []
    if (allow_llm and call is not None and still_pending and remaining_slots > 0
            and article.get('engine') == 'ai' and article.get('writerContractVersion')
            and total >= 4
            and sup.get('obviousTriageContentHash') != cur_hash):
        from .verification import checking_candidates
        sup['obviousTriageContentHash'] = cur_hash
        batch = still_pending[:min(12, remaining_slots + 4)]
        by_id = {c['id']: c for c in batch}
        bank = [
            {
                **chunk,
                'sourceId': src['id'],
                'sourceTitle': src.get('title', ''),
                **{k: src[k] for k in ('domain', 'origin', 'snapshotId', 'effectiveTrustTier', 'trustTier') if k in src},
            }
            for src in article.get('evidenceSources', [])
            for chunk in src.get('chunks', [])
            if not chunk.get('security', {}).get('suspicious')
        ]
        premises_by_claim = {
            c['id']: checking_candidates(c['text'], bank, limit=3)
            for c in batch
        }
        try:
            raw = call(
                'fact-check',
                'Bạn là Bé Đậu, tác tử kiểm chứng bằng chứng của Folia. Đánh giá từng khẳng định chưa có trích dẫn '
                'trực tiếp dưới đây dựa trên các đoạn nguồn tiền đề (premiseCandidates) và kiến thức đời thường phổ quát.\n'
                '- Đặt acceptable=true (Suy luận hợp lệ) KHI VÀ CHỈ KHI câu có thể suy luận hợp lý, chắc chắn từ các '
                'đoạn nguồn tiền đề (ví dụ nguồn nêu lá trà nở ở nước nóng trên 80 độ, kết hợp nước sôi ~100 độ -> suy ra '
                'nước sôi làm nở trà) HOẶC là gợi ý khẩu vị/trải nghiệm đời thường hiển nhiên không cần nguồn độc lập.\n'
                '- Nếu suy luận dựa vào đoạn nguồn tiền đề nào trong premiseCandidates, ghi đúng id của đoạn đó vào '
                'premiseEvidenceIds (chỉ chọn id có trong premiseCandidates của chính câu đó, nếu không dùng thì trả []).\n'
                '- BẮT BUỘC đặt acceptable=false nếu câu nêu cơ chế kỹ thuật chuyên sâu, công dụng sức khỏe/y tế, '
                'so sánh hơn kém, số liệu hoặc thông tin thương hiệu chưa có căn cứ.\n'
                '- Khi acceptable=false nhưng có thể điều chỉnh nhẹ câu văn để khớp phạm vi nguồn tiền đề, viết câu '
                'đề xuất sửa ngắn gọn, tự nhiên vào suggestedCorrection (để Bé Gạo sửa và Bé Đậu kiểm lại); nếu thiếu '
                'nguồn hoàn toàn hoặc acceptable=true thì để suggestedCorrection là chuỗi rỗng "".\n'
                '- reason viết 1-2 câu tiếng Việt ngắn gọn, rõ ràng (không dùng em/en dash). Trả đủ mọi id đã cung cấp.',
                {
                    'topic': article.get('title', ''),
                    'candidates': [
                        {
                            'id': c['id'],
                            'text': c['text'][:240],
                            'heading': (c.get('location') or {}).get('heading', ''),
                            'premiseCandidates': [
                                {
                                    'evidenceId': p['id'],
                                    'sourceTitle': p.get('sourceTitle', '')[:120],
                                    'quote': p.get('quote', '')[:320],
                                }
                                for p in premises_by_claim[c['id']]
                            ],
                        }
                        for c in batch
                    ],
                },
                OBVIOUS_TRIAGE_SCHEMA,
                'geo_verify_reasoning',
                1400,
            )
            for item in (raw.get('decisions') or []):
                cid = item.get('id')
                if cid not in by_id:
                    continue
                target = by_id[cid]
                if item.get('acceptable') is True and clean(item.get('reason') or ''):
                    if already_accepted + len(newly_accepted) >= max_accepted:
                        continue
                    if not target.get('supervisorAccepted') and is_claim_eligible_obvious(target):
                        target['supervisorAccepted'] = True
                        target['acceptedBy'] = 'check'
                        target['supervisorAcceptReason'] = clean(item['reason'])[:280]
                        target['supervisorAcceptedAt'] = now()
                        allowed_premises = {p['id']: p for p in premises_by_claim.get(cid, [])}
                        valid_ids = [
                            eid for eid in dict.fromkeys(item.get('premiseEvidenceIds') or [])
                            if eid in allowed_premises
                        ][:3]
                        if valid_ids:
                            target['evidenceIds'] = valid_ids
                            target['evidence'] = [
                                {
                                    'sourceId': allowed_premises[eid]['sourceId'],
                                    'chunkId': eid,
                                    'quote': allowed_premises[eid]['quote'],
                                    **{
                                        k: allowed_premises[eid][k]
                                        for k in ('trustTier', 'effectiveTrustTier', 'domain', 'origin')
                                        if k in allowed_premises[eid]
                                    },
                                }
                                for eid in valid_ids
                            ]
                            target['sourceId'] = allowed_premises[valid_ids[0]]['sourceId']
                        newly_accepted.append(target)
                else:
                    proposal = clean(item.get('suggestedCorrection') or '')[:320]
                    if proposal and not target.get('supervisorAccepted'):
                        target['suggestedCorrection'] = proposal
                        target['action'] = 'rewrite'
                        suggested_updates.append(target)
        except ProviderError as err:
            if err.code == 'user_stopped':
                raise
        except Exception:
            pass

    if newly_accepted or suggested_updates:
        _sync_verification_claims(article)
    if newly_accepted:
        msg = (
            f'Mình đã suy luận từ nguồn tiền đề và kiến thức phổ quát để chấp nhận '
            f'{len(newly_accepted)} khẳng định thuộc mục Suy luận hợp lệ (kèm lý do và căn cứ đối chiếu).'
        )
        log(article, 'fact-check', msg, 'info')
        _emit_supervisor_state(article, 'watching', msg, observe=observe)
    if suggested_updates:
        sug_msg = (
            f'Mình đề xuất chỉnh lại câu chữ cho {len(suggested_updates)} khẳng định để khớp phạm vi nguồn; '
            'gửi Bé Lứt điều phối Bé Gạo cập nhật rồi mình sẽ kiểm chứng lại.'
        )
        log(article, 'fact-check', sug_msg, 'handoff', recipient='supervisor')
    return len(newly_accepted)


# ---------------------------------------------------------------------------
# 3. Evidence grouping, editor classification & stagnation detection
# ---------------------------------------------------------------------------

def group_unresolved_claims(article):
    """Group non-supported (and non-exempted) claims by root cause and section for batch handling."""
    claims = article.get('claims', [])
    groups = {
        'citation_mismatch': [],
        'contradicted': [],
        'tier_insufficient': [],
        'evidence_conflict': [],
        'missing_source': [],
    }
    by_section = {}
    for claim in claims:
        if claim_resolved(claim, claims):
            continue
        abstain = claim.get('abstainReason')
        if claim.get('verdict') == 'contradicted':
            groups['contradicted'].append(claim)
        elif abstain == 'citation_mismatch':
            groups['citation_mismatch'].append(claim)
        elif abstain == 'tier_insufficient':
            groups['tier_insufficient'].append(claim)
        elif abstain == 'evidence_conflict':
            groups['evidence_conflict'].append(claim)
        else:
            groups['missing_source'].append(claim)
        loc = (claim.get('location') or {}).get('heading') or 'Toàn bài'
        by_section.setdefault(loc, []).append(claim)
    return {'byCause': groups, 'bySection': by_section}


_VI_STOPWORDS = frozenset({
    'của', 'và', 'là', 'có', 'trong', 'cho', 'với', 'khi', 'được', 'để', 'từ', 'các', 'một',
    'những', 'này', 'nên', 'cần', 'bạn', 'mình', 'trên', 'dưới', 'theo', 'tại', 'về', 'như',
    'hoặc', 'nhưng', 'vẫn', 'còn', 'chưa', 'không', 'hơn', 'nhất', 'mức', 'mục', 'câu', 'bài',
})


def _claim_cause(claim):
    if claim.get('verdict') == 'contradicted':
        return 'contradicted'
    abstain = claim.get('abstainReason')
    if abstain in {'citation_mismatch', 'tier_insufficient', 'evidence_conflict', 'time_scope_mismatch'}:
        return abstain
    return 'missing_source'


def _claim_info_type(claim):
    ctype = claim.get('claimType')
    if ctype in {'numerical', 'quantitative', 'comparative', 'qualitative'}:
        return 'numerical' if ctype == 'quantitative' else ctype
    return 'numerical' if re.search(r'\d', claim.get('text', '')) else 'qualitative'


def _claim_topic_tokens(text):
    words = re.findall(r'[0-9A-Za-zÀ-ỹ]{2,}', clean(text).casefold())
    return {w for w in words if w not in _VI_STOPWORDS and not w.isdigit()}


def _section_scope(claim):
    loc = claim.get('location') or {}
    path = loc.get('path') or 'article'
    heading = clean(loc.get('heading') or '')
    if path.startswith('content.') and len(path.split('.')) > 1:
        key = 'content.' + path.split('.')[1]
    elif path in {'title', 'excerpt', 'metaDescription'}:
        key = path
    else:
        key = 'article'
    return key, path, heading


def _synthesize_group_query(cluster):
    """Build one concise neutral search query representing multiple related claims."""
    first = cluster[0]
    _, _, heading = _section_scope(first)
    rep_texts = []
    seen_norm = set()
    for c in cluster:
        t = clean(c.get('text', ''))
        if t and t.casefold() not in seen_norm:
            seen_norm.add(t.casefold())
            rep_texts.append(t)
        if len(rep_texts) >= 2:
            break
    if not rep_texts:
        return ''
    if len(cluster) == 1:
        return rep_texts[0][:300]
    # Combine heading + shared keywords/representative assertions without exceeding 300 chars.
    prefix = f'{heading}: ' if heading and heading.casefold() not in rep_texts[0].casefold() else ''
    combined = prefix + rep_texts[0]
    if len(rep_texts) > 1 and len(combined) + len(rep_texts[1]) + 3 <= 300:
        combined = f'{combined}; {rep_texts[1]}'
    return combined[:300]


def build_grouped_research_requests(unresolved, seen=(), max_items=3, covered_claim_ids=()):
    """Cluster unresolved claims deterministically by section, cause, type, and topic tokens.

    Guarantees cross-section diversity first (round-robin across sections/topics),
    represents multiple related claims per search request, and tracks claimIds so
    remaining uncovered groups are picked up on subsequent rounds while budget lasts.
    """
    seen_set = {s.casefold() for s in seen if isinstance(s, str)}
    covered_set = {cid for cid in covered_claim_ids if isinstance(cid, str)}

    eligible = []
    for claim in unresolved:
        text = clean(claim.get('text', ''))[:300]
        cid = claim.get('id')
        if not text:
            continue
        if text.casefold() in seen_set or (cid and cid in covered_set):
            continue
        eligible.append(claim)
    if not eligible:
        return []

    # 1. Deterministic clustering by (section_key, cause, info_type) + topic-token overlap.
    clusters = []
    for claim in eligible:
        sec_key, sec_path, heading = _section_scope(claim)
        cause = _claim_cause(claim)
        info_type = _claim_info_type(claim)
        toks = _claim_topic_tokens(claim.get('text', ''))
        placed = False
        for cluster in clusters:
            if cluster['sectionKey'] == sec_key and cluster['cause'] == cause and cluster['claimType'] == info_type:
                # Merge if tokens overlap OR same section/cause/type (keeps groups compact).
                union_len = len(cluster['tokens'] | toks) or 1
                overlap = len(cluster['tokens'] & toks) / union_len
                if overlap >= 0.15 or len(cluster['claims']) < 6:
                    cluster['claims'].append(claim)
                    cluster['tokens'] |= toks
                    placed = True
                    break
        if not placed:
            clusters.append({
                'sectionKey': sec_key,
                'sectionPath': sec_path,
                'sectionHeading': heading,
                'cause': cause,
                'claimType': info_type,
                'tokens': set(toks),
                'claims': [claim],
            })

    # 2. Rank claims inside each cluster and score each cluster.
    def _claim_rank(c):
        return (
            0 if c.get('verdict') == 'contradicted' else 1,
            0 if c.get('importance') == 'important' else 1,
            0 if _claim_info_type(c) == 'numerical' else 1,
        )

    for cluster in clusters:
        cluster['claims'].sort(key=_claim_rank)
        has_contra = any(c.get('verdict') == 'contradicted' for c in cluster['claims'])
        imp_count = sum(1 for c in cluster['claims'] if c.get('importance') == 'important')
        num_count = sum(1 for c in cluster['claims'] if _claim_info_type(c) == 'numerical')
        cluster['score'] = (
            (100 if has_contra else 0)
            + imp_count * 12
            + num_count * 4
            + len(cluster['claims']) * 3
        )

    clusters.sort(key=lambda cl: (-cl['score'], cl['sectionKey'], cl['cause']))

    # 3. Section-diverse selection: round-robin pick top cluster per distinct section first.
    selected = []
    selected_ids = set()
    by_section = {}
    for idx, cl in enumerate(clusters):
        by_section.setdefault(cl['sectionKey'], []).append((idx, cl))
    section_order = sorted(
        by_section.keys(),
        key=lambda sk: (-by_section[sk][0][1]['score'], sk),
    )
    depth = 0
    while len(selected) < max_items:
        added_in_pass = False
        for sk in section_order:
            bucket = by_section[sk]
            if depth < len(bucket):
                idx, cl = bucket[depth]
                if idx not in selected_ids:
                    selected.append(cl)
                    selected_ids.add(idx)
                    added_in_pass = True
                    if len(selected) >= max_items:
                        break
        if not added_in_pass:
            break
        depth += 1

    # 4. Build structured research requests carrying full claim traceability.
    requests = []
    for cl in selected:
        query_text = _synthesize_group_query(cl['claims'])
        if not query_text or query_text.casefold() in seen_set:
            continue
        claim_ids = [c['id'] for c in cl['claims'] if c.get('id')]
        reason = clean(cl['claims'][0].get('explanation') or f"Cần bằng chứng cho nhóm {len(cl['claims'])} khẳng định liên quan.")[:500]
        if len(cl['claims']) > 1 and str(len(cl['claims'])) not in reason:
            reason = f"Nhóm {len(cl['claims'])} khẳng định ({cl['cause']}): {reason}"[:500]
        requests.append({
            'text': query_text,
            'reason': reason,
            'section_id': cl['sectionPath'][:100],
            'claimIds': claim_ids,
            'groupKey': f"{cl['sectionKey']}:{cl['cause']}:{cl['claimType']}",
            'cause': cl['cause'],
            'claimType': cl['claimType'],
            'sectionHeading': cl['sectionHeading'] or cl['sectionKey'],
            'coveredCount': len(cl['claims']),
        })
    return requests


def check_core_preservation(article, validation=None):
    """Ensure narrowing or removing unsupported details never hollows out core target prompts."""
    issues = []
    prompts = article.get('targetPrompts') or []
    content = article.get('content') or []
    expected_ids = {p['id'] for p in prompts if p.get('id')}
    if expected_ids:
        mapped_ids = set()
        for sec in content:
            if sec.get('level', 2) == 2 or str(sec.get('id', '')).startswith('faq-'):
                body_text = ' '.join(sec.get('paragraphs') or [])
                if len(re.findall(r'[0-9A-Za-zÀ-ỹ]+', clean(body_text))) >= 5:
                    mapped_ids.update(sec.get('targetPromptIds') or [])
        missing = sorted(expected_ids - mapped_ids)
        if missing:
            issues.append(f'Mất câu trả lời thực chất cho câu hỏi mục tiêu: {", ".join(missing)}.')
    if validation and any(i.get('rule_id') == 'geo-coverage' and i.get('severity') == 'error' for i in validation.get('issues', [])):
        issues.append('Độ phủ target prompts chưa đạt sau khi chỉnh sửa.')
    claims = article.get('claims', [])
    prev_history = article.get('verificationHistory') or []
    prev_had_claims = any(len(h.get('claims') or []) > 0 for h in prev_history)
    if prev_had_claims and len(claims) == 0:
        issues.append('Toàn bộ khẳng định thực tế đã bị xóa sạch sau vòng sửa; không coi báo cáo rỗng là đạt.')
    return {'preserved': not issues, 'issues': issues}


def summarize_evidence_progress(article, validation=None):
    """Track claim counts and distinguish sourced/resolved, obvious-accepted, modified, removed, and open claims."""
    claims = article.get('claims', [])
    total = len(claims)
    supported = sum(1 for c in claims if c.get('checked') and c.get('verdict') == 'supported')
    accepted_obvious = sum(
        1 for c in claims
        if c.get('checked') and c.get('verdict') != 'supported' and is_valid_supervisor_accepted_claim(c, claims)
    )
    contradicted = sum(1 for c in claims if c.get('checked') and c.get('verdict') == 'contradicted')
    unverifiable = sum(
        1 for c in claims
        if not claim_resolved(c, claims) and c.get('verdict') != 'contradicted'
    )
    citation_mismatch = sum(
        1 for c in claims
        if not claim_resolved(c, claims) and c.get('verdict') == 'unverifiable' and c.get('abstainReason') == 'citation_mismatch'
    )
    resolved_from_prev = sum(1 for c in claims if c.get('statusChange') == 'resolved')
    prev_history = article.get('verificationHistory') or []
    prev_total = len(prev_history[-2].get('claims', [])) if len(prev_history) >= 2 else (
        len(prev_history[-1].get('claims', [])) if prev_history and prev_history[-1].get('contentHash') != content_hash(article) else total
    )
    removed_delta = max(0, prev_total - total)
    core_check = check_core_preservation(article, validation)
    summary = {
        'total': total,
        'supported': supported,
        'acceptedObvious': accepted_obvious,
        'unverifiable': unverifiable,
        'contradicted': contradicted,
        'citationMismatch': citation_mismatch,
        'resolvedFromPrevious': resolved_from_prev,
        'removedDelta': removed_delta,
        'corePreserved': core_check['preserved'],
        **({'corePreservationIssues': core_check['issues']} if core_check['issues'] else {}),
    }
    ensure_supervisor(article)['evidenceSummary'] = summary
    return summary


def find_real_internal_links(article, related_articles=(), limit=4):
    """Return only real existing articles from the same newsroom scope. Never invent links."""
    current_id = article.get('id')
    topic_words = set(re.findall(r'[0-9A-Za-zÀ-ỹ]+', (article.get('title', '') + ' ' + article.get('keyword', '')).casefold()))
    candidates = []
    for other in related_articles or ():
        oid = other.get('id')
        title = (other.get('title') or '').strip()
        if not oid or oid == current_id or not title:
            continue
        other_words = set(re.findall(r'[0-9A-Za-zÀ-ỹ]+', title.casefold()))
        overlap = len(topic_words & other_words)
        candidates.append((overlap, oid, title))
    candidates.sort(key=lambda row: (-row[0], row[2]))
    return [{'id': oid, 'title': title, 'path': f'/articles/{oid}'} for _, oid, title in candidates[:limit]]


def classify_editor_findings(article, report, validation):
    """Separate mandatory blocking items, warnings, research gaps, structure issues, and content issues."""
    items = (report or {}).get('items', [])
    val_issues = (validation or {}).get('issues', [])
    warning_rule_ids = {i['rule_id'] for i in val_issues if i.get('severity') == 'warning'}
    error_rule_ids = {i['rule_id'] for i in val_issues if i.get('severity') == 'error'}

    mandatory = []
    warnings = []
    research_gaps = []
    structure_issues = []
    content_issues = []

    for item in items:
        if item.get('passed'):
            continue
        rid = item.get('rule_id', '')
        group = item.get('group', '')
        text_blob = f"{item.get('message', '')} {item.get('suggestion', '')}"
        is_mandatory = (
            rid in error_rule_ids
            or group == 'compliance'
            or rid in MANDATORY_EDITOR_RULES
            or (rid not in warning_rule_ids and (report or {}).get('verdict') != 'pass')
        )
        if is_mandatory:
            mandatory.append(item)
        else:
            warnings.append(item)

        if rid == 'geo-prompt-quality' and DATA_GAP_PATTERN.search(text_blob):
            research_gaps.append(item)
        elif rid in {'seo-headings', 'geo-coverage', 'geo-table', 'geo-faq'}:
            structure_issues.append(item)
        elif is_mandatory:
            content_issues.append(item)

    # Also detect empty cells in any table so Bé Gạo can clean or populate them from sources.
    empty_table_locations = []
    for idx, section in enumerate(article.get('content', [])):
        for r_idx, row in enumerate(section.get('table') or []):
            for c_idx, cell in enumerate(row):
                if not clean(str(cell)):
                    empty_table_locations.append(f'content.{idx}.table.{r_idx}.{c_idx}')

    return {
        'mandatory': mandatory,
        'warnings': warnings,
        'researchGaps': research_gaps,
        'structureIssues': structure_issues,
        'contentIssues': content_issues,
        'emptyTableLocations': empty_table_locations,
    }


def editor_report_status(article):
    """Distinguish missing, stale, malformed, failed-gate, and valid-pass EditorReview."""
    report = article.get('editorReview')
    if not report:
        return 'missing', 'Chưa có báo cáo đánh giá biên tập cho phiên bản hiện tại.'
    if not isinstance(report, dict):
        return 'invalid_schema', 'Báo cáo biên tập sai cấu trúc; cần Bé Cám đánh giá lại.'
    if report.get('contentHash') != content_hash(article):
        return 'stale', 'Báo cáo biên tập đã hết hiệu lực sau khi nội dung thay đổi; cần Bé Cám đánh giá lại.'
    from backend.domains.publishing.contracts import normalize_editor_review
    from backend.api.errors import ApiError
    try:
        checked = normalize_editor_review(report, article)
    except ApiError as error:
        return 'invalid_schema', f'Báo cáo biên tập sai cấu trúc ({error.message}); cần Bé Cám đánh giá lại.'
    if checked.get('verdict') != 'pass':
        return 'failed_gate', 'Đánh giá biên tập toàn bài chưa đạt các tiêu chí bắt buộc.'
    return 'valid_pass', ''


def has_made_progress(article, current_metrics):
    """Compare current quality metrics & hashes against prior history to detect stagnation or oscillation."""
    sup = ensure_supervisor(article)
    prior_entries = [
        entry for entry in sup.get('history', [])
        if entry.get('action') in {'revise_content', 'repair_outline', 'request_research'}
        and isinstance(entry.get('metrics'), dict)
        and 'unverifiable' in entry['metrics']
    ]
    if not prior_entries:
        return True
    curr_c_hash = content_hash(article)
    curr_e_hash = evidence_hash(article)
    # Detect both direct stagnation and A->B->A oscillation against ANY prior revision state.
    if any(e.get('contentHash') == curr_c_hash and e.get('evidenceHash') == curr_e_hash for e in prior_entries):
        return False
    prev = prior_entries[-1]
    prev_m = prev['metrics']
    prev_total_issues = (
        prev_m.get('unverifiable', 0)
        + prev_m.get('contradicted', 0)
        + prev_m.get('mandatoryEditorErrors', 0)
    )
    curr_total_issues = (
        current_metrics.get('unverifiable', 0)
        + current_metrics.get('contradicted', 0)
        + current_metrics.get('mandatoryEditorErrors', 0)
    )
    if curr_total_issues < prev_total_issues:
        return True
    if current_metrics.get('contradicted', 0) < prev_m.get('contradicted', 0):
        return True
    if current_metrics.get('mandatoryEditorErrors', 0) < prev_m.get('mandatoryEditorErrors', 0):
        return True
    if current_metrics.get('supported', 0) > prev_m.get('supported', 0):
        return True
    # New evidence counts as progress only if this evidenceHash was not already tried with equal/fewer issues.
    if prev.get('evidenceHash') != curr_e_hash and not any(
        e.get('evidenceHash') == curr_e_hash for e in prior_entries
    ):
        return True
    return False


# ---------------------------------------------------------------------------
# 4. Bounded LLM Consultation with Strict Server Validation (Section 3 & 9)
# ---------------------------------------------------------------------------

def validate_supervisor_decision(decision, article, allowed_actions, *, expected_content_hash, expected_evidence_hash):
    """Server-side gate enforcing schema, allowed transitions, action/target consistency, real IDs, and freshness."""
    validated = validate(SUPERVISOR_DECISION_SCHEMA, decision, 'SupervisorDecision')
    if content_hash(article) != expected_content_hash or evidence_hash(article) != expected_evidence_hash:
        raise ProviderError('stale_decision', 'Nội dung hoặc nguồn đã thay đổi trong lúc Bé Lứt phân tích.')
    action = validated['action']
    target_agent = validated['target_agent']
    if action not in allowed_actions:
        raise ProviderError(
            'invalid_supervisor_action',
            f'Hành động {action} không được phép trong trạng thái hiện tại.',
            details=[{'path': 'action', 'rule': 'allowed_actions', 'expected': sorted(allowed_actions)}],
            output=decision,
        )
    allowed_targets = ACTION_ALLOWED_TARGETS.get(action, frozenset())
    if target_agent not in allowed_targets:
        raise ProviderError(
            'invalid_supervisor_action',
            f'Hành động {action} không khớp với target_agent {target_agent}.',
            details=[{'path': 'target_agent', 'rule': 'action_target_match', 'expected': sorted(allowed_targets)}],
            output=decision,
        )
    valid_claim_ids = {c['id'] for c in article.get('claims', []) if c.get('id')}
    valid_section_ids = {s['id'] for s in (article.get('outline') or {}).get('sections', []) if s.get('id')}
    validated = copy.deepcopy(validated)
    validated['affected_claim_ids'] = [cid for cid in validated.get('affected_claim_ids', []) if cid in valid_claim_ids]
    validated['affected_sections'] = [sid for sid in validated.get('affected_sections', []) if sid in valid_section_ids]
    return validated


def consult_supervisor_llm(article, call, *, trigger, summary_payload, allowed_actions, observe=None):
    """Invoke Bé Lứt's LLM only for genuine multi-option choices within strict call limits."""
    sup = ensure_supervisor(article)
    limits = supervisor_limits(article)
    if sup.get('llmCalls', 0) >= limits['maxLlmCalls']:
        return None
    if not allowed_actions:
        return None

    snap_content_hash = content_hash(article)
    snap_evidence_hash = evidence_hash(article)
    _emit_supervisor_state(article, 'analyzing', 'Bé Lứt đang phân tích phương án xử lý phù hợp nhất.', observe=observe)

    compact_input = {
        'trigger': trigger,
        'allowed_actions': sorted(allowed_actions),
        'allowed_action_targets': {act: sorted(ACTION_ALLOWED_TARGETS[act]) for act in sorted(allowed_actions) if act in ACTION_ALLOWED_TARGETS},
        'topic': article.get('requestedTopic') or article.get('title', ''),
        'target_prompts': [p.get('text', '')[:160] for p in article.get('targetPrompts', [])[:8]],
        'budget': {
            'autoRevisionsUsed': sup.get('autoRevisions', 0),
            'maxAutoRevisions': limits['maxAutoRevisions'],
            'supervisorLlmCallsUsed': sup.get('llmCalls', 0),
            'maxSupervisorLlmCalls': limits['maxLlmCalls'],
        },
        'recent_decisions': [
            {'action': h.get('action'), 'target': h.get('targetAgent'), 'metrics': h.get('metrics')}
            for h in sup.get('history', [])[-4:]
        ],
        **summary_payload,
    }

    before_calls = len(article.get('llmCalls', []))
    started = time.monotonic()
    succeeded = False
    try:
        sup['llmCalls'] = sup.get('llmCalls', 0) + 1
        decision = call(
            'supervisor',
            SUPERVISOR_SYSTEM_PROMPT,
            compact_input,
            SUPERVISOR_DECISION_SCHEMA,
            'geo_supervisor_decision',
            900,
            validate_output=lambda raw: validate_supervisor_decision(
                raw,
                article,
                set(allowed_actions),
                expected_content_hash=snap_content_hash,
                expected_evidence_hash=snap_evidence_hash,
            ),
        )
        decision = validate_supervisor_decision(
            decision,
            article,
            set(allowed_actions),
            expected_content_hash=snap_content_hash,
            expected_evidence_hash=snap_evidence_hash,
        )
        succeeded = True
        return decision
    except ProviderError as error:
        if error.code == 'user_stopped':
            raise
        log(
            article,
            'supervisor',
            'Bé Lứt chưa nhận được quyết định tự động hợp lệ từ mô hình; chuyển sang xử lý an toàn theo quy tắc.',
            'warning',
            code=error.code,
        )
        _emit_supervisor_state(article, 'watching', observe=observe)
        return None
    except ValueError:
        log(
            article,
            'supervisor',
            'Nội dung đã thay đổi trong lúc Bé Lứt phân tích; bỏ qua quyết định cũ để giữ dữ liệu an toàn.',
            'warning',
        )
        _emit_supervisor_state(article, 'watching', observe=observe)
        return None
    finally:
        elapsed_ms = round((time.monotonic() - started) * 1000)
        new_calls = article.get('llmCalls', [])[before_calls:]
        if new_calls:
            for usage in new_calls:
                sup['metrics']['totalLlmMs'] += usage.get('latencyMs', 0) or 0
                sup['metrics']['inputTokens'] += usage.get('promptTokens', usage.get('inputTokens', 0)) or 0
                sup['metrics']['outputTokens'] += usage.get('completionTokens', usage.get('outputTokens', 0)) or 0
        else:
            sup['metrics']['totalLlmMs'] += elapsed_ms
        if not succeeded:
            sup['metrics']['failedLlmCalls'] = sup['metrics'].get('failedLlmCalls', 0) + 1


# ---------------------------------------------------------------------------
# 5. Stage 1 Orchestration: Evidence Completion (Section 5)
# ---------------------------------------------------------------------------

def build_claim_guidance(article, *, instructions='', affected_claim_ids=None, affected_sections=None, internal_links=None):
    """Build compact, actionable claim-narrowing and preservation instructions for Bé Gạo."""
    groups = group_unresolved_claims(article)['byCause']
    guidance = {
        'summary': instructions or 'Điều chỉnh các khẳng định chưa đủ căn cứ về đúng phạm vi nguồn hỗ trợ.',
        'affected_sections': list(affected_sections or []),
        'affected_claim_ids': list(affected_claim_ids or []),
        'preserve_target_prompts': [p.get('text', '') for p in article.get('targetPrompts', [])],
        'groups': {
            'narrow_or_qualify': [
                {
                    'id': c['id'],
                    'text': c['text'][:240],
                    'location': (c.get('location') or {}).get('path', 'article'),
                    'reason': c.get('explanation', '')[:200],
                    **(
                        {'action': 'BỎ HẲN các con số, nhiệt độ, thời gian hoặc mức giá trong câu này (chỉ có 1 nguồn Tier B); viết lại hoàn toàn định tính theo đúng ý nguồn hỗ trợ.'}
                        if c.get('abstainReason') == 'tier_insufficient' else {}
                    ),
                }
                for c in (groups['tier_insufficient'] + groups['evidence_conflict'])[:12]
            ],
            'rewrite_contradicted': [
                {'id': c['id'], 'text': c['text'][:240], 'location': (c.get('location') or {}).get('path', 'article'),
                 'suggestion': c.get('suggestedCorrection', '')[:240]}
                for c in groups['contradicted'][:8]
            ],
            'missing_source_claims': [
                {'id': c['id'], 'text': c['text'][:240], 'importance': c.get('importance', 'minor'),
                 'location': (c.get('location') or {}).get('path', 'article'),
                 **({'suggestion': c['suggestedCorrection'][:280]} if c.get('suggestedCorrection') else {})}
                for c in groups['missing_source'][:15]
            ],
        },
        'rules': [
            'Ưu tiên điều chỉnh khẳng định quá cụ thể về đúng phạm vi mà nguồn hiện có thực sự hỗ trợ.',
            *(
                ['Với mọi mục trong narrow_or_qualify bị tier_insufficient (chỉ có 1 nguồn Tier B cho số liệu, nhiệt độ, thời gian hoặc giá bán): BẮT BUỘC XÓA HẲN con số/mức giá đó và chuyển hoàn toàn sang diễn đạt định tính được nguồn hỗ trợ; tuyệt đối không giữ lại chữ số cũ.']
                if groups['tier_insufficient'] else []
            ),
            'Chỉ bỏ các chi tiết phụ không có nguồn khi việc bỏ không làm mất nội dung cốt lõi hoặc câu hỏi mục tiêu.',
            'Giữ đủ các đề mục, bảng, FAQ và trả lời trọn vẹn mọi câu hỏi trong target_prompts.',
            'Không bịa nguồn, số liệu hay liên kết nội bộ.',
        ],
    }
    if internal_links:
        guidance['real_internal_links'] = internal_links
    return guidance


def _allows_autonomous_web_expansion(article):
    """Return True when the user already authorized bounded web expansion for Bé Lứt."""
    if article.get('researchMode') != 'web':
        return False
    if (article.get('researchConsent') or {}).get('status') == 'declined':
        return False
    return article.get('webExpansionPolicy') == 'autonomous'


def decide_after_verification(article, state, call, research_client, *, limit, non_stage_calls_fn, observe=None):
    """Run Bé Lứt's Stage 1 post-verification orchestration.

    Returns True if Bé Lứt already transitioned/handled the article (caller returns),
    or False to let the normal handoff to Stage 2 (Bé Cám) proceed.
    """
    from .content import begin
    from .supplemental_research import request_sources, MAX_ROUNDS
    from ..domains.knowledge.factcheck_policy import requires_human_decision
    from ..domains.editorial.citation_repair import repair_citation_bindings

    sup = ensure_supervisor(article)
    ev_summary = summarize_evidence_progress(article)
    claims = article.get('claims', [])
    round_num = (article.get('verification') or {}).get('round', 0)

    # 1. Human decision gate for persistent contradictions (never bypassed).
    # If the immediately preceding verified version had 0 contradictions (so this contradiction was
    # newly introduced by Writer's latest edit and never had a fix attempt), allow ONE bounded
    # targeted self-correction pass before escalating persistent contradictions to the user.
    if requires_human_decision(round_num, claims):
        contradicted_count = ev_summary['contradicted']
        prior_history = article.get('verificationHistory') or []
        cur_hash = content_hash(article)
        last_prior = next((h for h in reversed(prior_history) if h.get('contentHash') != cur_hash), None)
        prior_had_contradiction = (
            True if last_prior is None
            else any(c.get('verdict') == 'contradicted' for c in (last_prior.get('claims') or []))
        )
        limits = supervisor_limits(article)
        auto_revisions = max(sup.get('autoRevisions', 0), article.get('editorRevisionCount', 0))
        if (not prior_had_contradiction
                and not sup.get('contradictionSelfFixUsed')
                and auto_revisions < limits['maxAutoRevisions']
                and non_stage_calls_fn(article) + 3 < limit):
            sup['contradictionSelfFixUsed'] = True
            contradicted_ids = [c['id'] for c in claims if c.get('verdict') == 'contradicted' and c.get('id')]
            article['supervisorGuidance'] = build_claim_guidance(
                article,
                instructions=(
                    f'Bản sửa gần nhất vừa phát sinh {contradicted_count} khẳng định mâu thuẫn với nguồn. '
                    'Sửa trực tiếp các câu trong rewrite_contradicted để khớp hoàn toàn với trích dẫn nguồn hoặc lược bỏ chi tiết sai lệch; giữ nguyên các phần đã đạt.'
                ),
                affected_claim_ids=contradicted_ids,
            )
            sup['autoRevisions'] = auto_revisions + 1
            article['editorRevisionCount'] = article.get('editorRevisionCount', 0) + 1
            article['revisionCount'] = article.get('revisionCount', 0) + 1
            article.pop('saveAfterRevision', None)
            article.update(stageIndex=0, status='writing', progress=45)
            msg = (
                f'Bản sửa vừa phát sinh {contradicted_count} câu mâu thuẫn mới với nguồn. '
                'Mình nhờ Bé Gạo chỉnh lại đúng vị trí mâu thuẫn rồi gửi Bé Đậu kiểm chứng lại.'
            )
            _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
            log(article, 'supervisor', msg, 'handoff', recipient='writer', action='revise_content', targetAgent='writer', decisionMode='rule')
            _record_decision(
                article,
                trigger='newly_introduced_contradiction',
                mode='rule',
                action='revise_content',
                target_agent='writer',
                reason=msg,
                metrics=ev_summary,
            )
            return True

        msg = (
            f'Vẫn còn {contradicted_count} khẳng định mâu thuẫn với nguồn sau giới hạn kiểm chứng tự động. '
            'Bạn có thể sửa và lưu bài, rồi chủ động kiểm chứng lại.'
        )
        _emit_supervisor_state(article, 'escalated', msg, observe=observe)
        log(article, 'supervisor', msg, 'warning')
        _record_decision(
            article,
            trigger='persistent_contradiction',
            mode='rule',
            action='request_human_decision',
            target_agent='human',
            reason=msg,
            metrics=ev_summary,
        )
        article.update(stageIndex=3, status='review', progress=100, approval=None)
        return True

    # 2. Delegate citation binding repair to Bé Đậu when evidence already supports claims (0 LLM calls).
    repair_key = f"{content_hash(article)}:{evidence_hash(article)}"
    explicit_repair = article.pop('repairCitationBindings', False)
    has_citation_mismatch = ev_summary['citationMismatch'] > 0
    if (explicit_repair or has_citation_mismatch) and article.get('lastCitationRepairKey') != repair_key:
        count = repair_citation_bindings(article)
        if count:
            article['lastCitationRepairKey'] = f"{content_hash(article)}:{evidence_hash(article)}"
            sup_msg = (
                f'Mình phát hiện {count} vị trí đã có bằng chứng hỗ trợ nhưng gắn thiếu trích dẫn. '
                'Nhờ Bé Đậu gắn lại trích dẫn đúng vị trí và kiểm chứng lại.'
            )
            _emit_supervisor_state(article, 'coordinating', sup_msg, observe=observe)
            log(article, 'supervisor', sup_msg, 'handoff', recipient='check')
            log(
                article,
                'fact-check',
                f'Mình đã gắn lại trích dẫn tại {count} vị trí từ nguồn hiện có và đối chiếu lại.',
                'info',
            )
            _record_decision(
                article,
                trigger='citation_mismatch',
                mode='rule',
                action='repair_citations',
                target_agent='check',
                reason=sup_msg,
                metrics=ev_summary,
            )
            begin(article)
            article.update(stageIndex=1, status='checking', progress=65)
            return True

    if not article.get('writerContractVersion'):
        return False

    # 2b. Bé Đậu grounded inference triage (server-guarded: 0 contradictions, >= 80% genuinely
    # supported, <= 20% accepted as Suy luận hợp lệ, 0 numbers, 0 high-risk terms).
    if accept_obvious_claims(article, call, observe=observe):
        ev_summary = summarize_evidence_progress(article)
        claims = article.get('claims', [])

    # 3. Manage supplemental research consent & grouped evidence completion.
    consent = article.get('researchConsent') or {}
    if consent.get('status') in {'pending', 'accepted'} and (
            consent.get('contentHash') != content_hash(article)
            or consent.get('evidenceHash') != evidence_hash(article)):
        consent['status'] = 'expired'

    if consent.get('status') == 'pending':
        _emit_supervisor_state(article, 'escalated', 'Đang chờ bạn chọn tìm thêm nguồn trên web hoặc sửa theo nguồn hiện có.', observe=observe)
        article.update(status='review', stageIndex=1)
        return True

    if consent.get('status') == 'accepted':
        consent['status'] = 'consumed'
        _emit_supervisor_state(article, 'coordinating', 'Đã nhận đồng ý mở rộng nguồn; đang nhờ Bé Tiêu tìm thêm bằng chứng.', observe=observe)
        log(article, 'supervisor', 'Bạn đã đồng ý tìm thêm trên web. Mình đã nhờ Bé Tiêu tìm tài liệu bổ sung và Bé Bắp đánh giá.', 'handoff', recipient='research')
        outcome = request_sources(
            article, state, call, research_client, consent['requests'],
            requester='check', observe=observe, expansion=True,
        )
        if outcome['added']:
            _record_decision(
                article,
                trigger='consent_research_found',
                mode='rule',
                action='reverify',
                target_agent='check',
                reason=f"Bổ sung được {len(outcome['added'])} nguồn mới sau khi người dùng đồng ý.",
                metrics=ev_summary,
            )
            article.update(stageIndex=1, status='checking', progress=65)
            log(article, 'supervisor', f"Đã bổ sung {len(outcome['added'])} nguồn mới. Mình nhờ Bé Đậu kiểm chứng lại bản hiện tại.", 'handoff', recipient='check')
            return True

    ledger = article.get('supplementalResearch', {})
    seen = ledger.get('seen', [])
    covered_ids = ledger.get('coveredClaimIds', [])
    unresolved = [
        c for c in claims
        if not claim_resolved(c, claims)
        and c.get('abstainReason') != 'citation_mismatch'
        and c['text'].casefold() not in seen
        and c.get('id') not in covered_ids
    ]

    # Step 3a: First bounded supplemental search inside existing/allowlist scope (Scope A, 0 Bé Lứt LLM calls).
    if (unresolved and not consent and len(ledger.get('rounds', [])) < MAX_ROUNDS
            and not any(r.get('requester') == 'check' for r in ledger.get('rounds', []))):
        grouped_requests = build_grouped_research_requests(
            unresolved, seen=seen, max_items=3, covered_claim_ids=covered_ids,
        )
        if grouped_requests:
            unverified_count = len(unresolved)
            covered_batch = sum(r.get('coveredCount', 1) for r in grouped_requests)
            msg = (
                f'Mình phát hiện {unverified_count} ý chưa đủ bằng chứng và gom thành {len(grouped_requests)} nhóm '
                f'(phủ {covered_batch} khẳng định). Mình đã nhờ Bé Tiêu tìm thêm tài liệu cho các nội dung còn thiếu.'
            )
            _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
            log(
                article, 'supervisor', msg, 'handoff', recipient='research',
                action='request_research', targetAgent='research', decisionMode='rule',
            )
            _record_decision(
                article,
                trigger='unresolved_claims_batch',
                mode='rule',
                action='request_research',
                target_agent='research',
                reason=msg,
                metrics=ev_summary,
            )
            outcome = request_sources(
                article, state, call, research_client, grouped_requests,
                requester='check', observe=observe,
            )
            if outcome['added']:
                article.update(stageIndex=1, status='checking', progress=65)
                log(
                    article,
                    'supervisor',
                    f"Bé Tiêu và Bé Bắp đã bổ sung {len(outcome['added'])} nguồn. Mình nhờ Bé Đậu kiểm chứng lại bài viết.",
                    'handoff',
                    recipient='check',
                    action='reverify',
                    targetAgent='check',
                    decisionMode='rule',
                )
                return True

    # Step 3b: Open-web expansion — let Bé Lứt handle autonomously when web expansion is authorized,
    # and only ask the user for manual consent when running in explicit ask mode (never bypass declined consent!).
    ledger = article.get('supplementalResearch', {})
    covered_ids = ledger.get('coveredClaimIds', [])
    unresolved_all = [
        c for c in claims
        if not claim_resolved(c, claims) and c.get('abstainReason') != 'citation_mismatch'
    ]
    web_budget = article.get('webResearch', {}).get('budget', {})
    searches_used = web_budget.get('searches', 0) + sum(r.get('searches', 0) for r in ledger.get('rounds', []))
    max_searches = web_budget.get('maxSearches', 20)
    can_expand_web = (
        unresolved_all and not consent and ledger.get('rounds')
        and len(ledger['rounds']) < MAX_ROUNDS
        and research_client and callable(getattr(research_client, 'search_topic', None))
        and searches_used < max_searches
        and non_stage_calls_fn(article) + 2 < limit
    )
    if can_expand_web and _allows_autonomous_web_expansion(article) and not sup.get('autoWebExpansionUsed'):
        grouped_requests = (
            build_grouped_research_requests(unresolved_all, seen=(), max_items=3, covered_claim_ids=covered_ids)
            or build_grouped_research_requests(unresolved_all, seen=(), max_items=3)
        )
        limits = supervisor_limits(article)
        auto_revisions = max(sup.get('autoRevisions', 0), article.get('editorRevisionCount', 0))
        important_unresolved = [c for c in unresolved_all if c.get('importance') == 'important']
        decision = None
        if (important_unresolved or len(unresolved_all) >= 3) and sup.get('llmCalls', 0) < limits['maxLlmCalls']:
            grouped = group_unresolved_claims(article)
            decision = consult_supervisor_llm(
                article,
                call,
                trigger='autonomous_web_expansion_choice',
                summary_payload={
                    'evidence_summary': ev_summary,
                    'auto_revisions': auto_revisions,
                    'max_auto_revisions': limits['maxAutoRevisions'],
                    'editor_review_completed': bool(article.get('editorReview')),
                    'remaining_search_budget': max(0, max_searches - searches_used),
                    'unresolved_count': len(unresolved_all),
                    'grouped_request_count': len(grouped_requests),
                    'unresolved_by_cause': {
                        k: [{'id': c['id'], 'text': c['text'][:160], 'importance': c.get('importance', 'minor'),
                             'location': (c.get('location') or {}).get('path', 'article')}
                            for c in v[:5]]
                        for k, v in grouped['byCause'].items() if v
                    },
                },
                allowed_actions={'request_research', 'revise_content', 'request_human_decision'},
                observe=observe,
            )
        chosen_action = decision['action'] if decision else 'request_research'
        decision_mode = 'llm' if decision else 'rule'

        if chosen_action == 'request_human_decision':
            msg = (
                f"Còn {len(unresolved_all)} ý quan trọng chưa đủ bằng chứng và không thể tự xử lý an toàn. "
                f"{decision['reason']} Bạn hãy xem tab Kiểm tra để bổ sung nguồn hoặc chỉnh sửa thủ công."
            )
            _emit_supervisor_state(article, 'escalated', msg, observe=observe)
            log(article, 'supervisor', msg, 'warning', action='request_human_decision', targetAgent='human', decisionMode=decision_mode)
            _record_decision(
                article,
                trigger='autonomous_web_expansion_choice',
                mode=decision_mode,
                action='request_human_decision',
                target_agent='human',
                reason=msg,
                metrics=ev_summary,
            )
            article.update(stageIndex=3, status='review', progress=100, approval=None)
            return True

        if chosen_action == 'revise_content' and auto_revisions < limits['maxAutoRevisions']:
            sup['autoWebExpansionUsed'] = True
            article['supervisorGuidance'] = build_claim_guidance(
                article,
                instructions=decision.get('instructions', '') if decision else '',
                affected_claim_ids=decision.get('affected_claim_ids', []) if decision else [],
                affected_sections=decision.get('affected_sections', []) if decision else [],
            )
            sup['autoRevisions'] = auto_revisions + 1
            article['editorRevisionCount'] = article.get('editorRevisionCount', 0) + 1
            article['revisionCount'] = article.get('revisionCount', 0) + 1
            article.pop('saveAfterRevision', None)
            article.update(stageIndex=0, status='writing', progress=45)
            msg = (
                f"Mình đã đánh giá {len(unresolved_all)} ý còn thiếu căn cứ và chọn điều chỉnh theo nguồn hiện có "
                "thay vì mở rộng tìm web. Mình đã nhờ Bé Gạo tinh chỉnh rồi gửi Bé Đậu kiểm chứng lại."
            )
            _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
            log(article, 'supervisor', msg, 'handoff', recipient='writer', action='revise_content', targetAgent='writer', decisionMode=decision_mode)
            _record_decision(
                article,
                trigger='autonomous_web_expansion_choice',
                mode=decision_mode,
                action='revise_content',
                target_agent='writer',
                reason=msg,
                metrics=ev_summary,
            )
            return True

        if grouped_requests:
            sup['autoWebExpansionUsed'] = True
            covered_batch = sum(r.get('coveredCount', 1) for r in grouped_requests)
            msg = (
                f"Còn {len(unresolved_all)} ý chưa đủ bằng chứng trong nguồn đã duyệt. "
                f"Mình tự động nhờ Bé Tiêu mở rộng tìm thêm trên web cho {len(grouped_requests)} nhóm trọng tâm "
                f"(phủ {covered_batch} khẳng định) và Bé Bắp đánh giá trong ngân sách cho phép."
            )
            _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
            log(
                article, 'supervisor', msg, 'handoff', recipient='research',
                action='request_research', targetAgent='research', decisionMode=decision_mode,
            )
            _record_decision(
                article,
                trigger='autonomous_web_expansion',
                mode=decision_mode,
                action='request_research',
                target_agent='research',
                reason=msg,
                metrics=ev_summary,
            )
            outcome = request_sources(
                article, state, call, research_client, grouped_requests,
                requester='check', observe=observe, expansion=True,
            )
            if outcome['added']:
                article.update(stageIndex=1, status='checking', progress=65)
                rev_msg = (
                    f"Bé Tiêu và Bé Bắp đã bổ sung {len(outcome['added'])} nguồn mới từ web. "
                    "Mình nhờ Bé Đậu kiểm chứng lại bài viết."
                )
                _emit_supervisor_state(article, 'coordinating', rev_msg, observe=observe)
                log(
                    article, 'supervisor', rev_msg, 'handoff', recipient='check',
                    action='reverify', targetAgent='check', decisionMode='rule',
                )
                _record_decision(
                    article,
                    trigger='autonomous_web_expansion_found',
                    mode='rule',
                    action='reverify',
                    target_agent='check',
                    reason=rev_msg,
                    metrics=ev_summary,
                )
                return True
            fallback_msg = (
                "Đã mở rộng tìm trên web nhưng chưa có thêm nguồn trực tiếp cho các ý còn thiếu. "
                "Mình chuyển sang điều chỉnh nội dung theo phạm vi nguồn hiện có."
            )
            log(article, 'supervisor', fallback_msg, 'info', action='continue_workflow', targetAgent='writer', decisionMode='rule')
    elif can_expand_web and not _allows_autonomous_web_expansion(article):
        # Explicit manual consent mode (or library-first): ask the user before free web expansion.
        grouped_requests = (
            build_grouped_research_requests(unresolved_all, seen=(), max_items=3, covered_claim_ids=covered_ids)
            or build_grouped_research_requests(unresolved_all, seen=(), max_items=3)
        )
        article['researchConsent'] = {
            'id': str(uuid4_str()),
            'status': 'pending',
            'contentHash': content_hash(article),
            'evidenceHash': evidence_hash(article),
            'requests': grouped_requests,
        }
        article.update(status='review', stageIndex=1)
        msg = (
            f'Còn {len(unresolved_all)} ý chưa đủ bằng chứng trong nguồn đã duyệt. '
            'Bạn hãy chọn cho phép tìm thêm trên web hoặc tiếp tục chỉnh sửa với nguồn hiện có.'
        )
        _emit_supervisor_state(article, 'escalated', msg, observe=observe)
        log(article, 'supervisor', msg, 'warning', action='request_human_decision', targetAgent='human', decisionMode='rule')
        _record_decision(
            article,
            trigger='needs_web_research_consent',
            mode='rule',
            action='request_human_decision',
            target_agent='human',
            reason=msg,
            metrics=ev_summary,
        )
        return True

    # Step 3c: If user declined web expansion OR supplemental search ran and unresolved claims remain,
    # record structured guidance for Bé Gạo (and consult Bé Lứt LLM only if important claims are unresolved
    # and we need to decide between narrowing content vs asking human decision).
    if unresolved_all and (consent.get('status') in {'declined', 'consumed'} or ledger.get('rounds')):
        important_unresolved = [c for c in unresolved_all if c.get('importance') == 'important']
        limits = supervisor_limits(article)
        auto_revisions = max(sup.get('autoRevisions', 0), article.get('editorRevisionCount', 0))
        making_progress = has_made_progress(article, ev_summary)
        can_revise_more = (
            auto_revisions < limits['maxAutoRevisions']
            and non_stage_calls_fn(article) + 3 < limit
            and (auto_revisions == 0 or making_progress)
        )
        if auto_revisions >= 1 and not making_progress:
            _stop_with_blockers(
                article,
                ev_summary,
                {'mandatory': []},
                reason='Vòng kiểm chứng gần nhất chưa giảm thêm khẳng định thiếu bằng chứng; dừng tự động để tránh lặp vô ích.',
                observe=observe,
            )
            return True
        # Fast rule path: when Writer has not had a single revision yet (auto_revisions == 0),
        # there are 0 contradictions, and every important unresolved claim is tier_insufficient
        # (e.g., exact numbers from Tier C sources that Writer can qualify cleanly), route directly
        # to Bé Gạo -> Bé Đậu -> Bé Cám without risking premature human escalation (0 Bé Lứt LLM calls).
        all_important_tier_only = (
            bool(important_unresolved)
            and ev_summary['contradicted'] == 0
            and all(c.get('abstainReason') == 'tier_insufficient' for c in important_unresolved)
        )
        if all_important_tier_only and auto_revisions == 0 and can_revise_more:
            article['supervisorGuidance'] = build_claim_guidance(
                article,
                instructions=(
                    f'Còn {len(unresolved_all)} khẳng định chưa đủ chuẩn Tier A/B cho số liệu cụ thể. '
                    'Hãy bỏ các con số thiếu nguồn Tier A/B (chuyển sang diễn đạt định tính đúng phạm vi nguồn hỗ trợ) '
                    'và lược bỏ chi tiết phụ không có nguồn để bài sang bước kiểm chứng lại và rà soát biên tập.'
                ),
                affected_claim_ids=[c['id'] for c in unresolved_all if c.get('id')][:20],
            )
            sup['autoRevisions'] = auto_revisions + 1
            article['editorRevisionCount'] = article.get('editorRevisionCount', 0) + 1
            article['revisionCount'] = article.get('revisionCount', 0) + 1
            article.pop('saveAfterRevision', None)
            article.update(stageIndex=0, status='writing', progress=45)
            msg = (
                f'Còn {len(unresolved_all)} ý chứa số liệu hoặc chi tiết chưa đủ chuẩn nguồn kiểm chứng. '
                'Mình đã nhờ Bé Gạo điều chỉnh về phạm vi định tính mà nguồn hỗ trợ rồi gửi Bé Đậu và Bé Cám rà soát.'
            )
            _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
            log(
                article, 'supervisor', msg, 'handoff', recipient='writer',
                action='revise_content', targetAgent='writer', decisionMode='rule',
            )
            _record_decision(
                article,
                trigger='tier_insufficient_first_revision',
                mode='rule',
                action='revise_content',
                target_agent='writer',
                reason=msg,
                metrics=ev_summary,
            )
            return True
        if important_unresolved and can_revise_more and sup.get('llmCalls', 0) < limits['maxLlmCalls']:
            allowed = {'revise_content', 'continue_workflow', 'request_human_decision'}
            grouped = group_unresolved_claims(article)
            decision = consult_supervisor_llm(
                article,
                call,
                trigger='unresolved_important_claims_after_research',
                summary_payload={
                    'evidence_summary': ev_summary,
                    'auto_revisions': auto_revisions,
                    'max_auto_revisions': limits['maxAutoRevisions'],
                    'editor_review_completed': bool(article.get('editorReview')),
                    'research_consent': consent.get('status') or 'none',
                    'unresolved_by_cause': {
                        k: [{'id': c['id'], 'text': c['text'][:180], 'importance': c.get('importance', 'minor'),
                             'location': (c.get('location') or {}).get('path', 'article')}
                            for c in v[:6]]
                        for k, v in grouped['byCause'].items() if v
                    },
                },
                allowed_actions=allowed,
                observe=observe,
            )
            if decision:
                _record_decision(
                    article,
                    trigger='unresolved_important_claims_after_research',
                    mode='llm',
                    action=decision['action'],
                    target_agent=decision['target_agent'],
                    reason=decision['reason'],
                    metrics=ev_summary,
                )
                if decision['action'] == 'request_human_decision':
                    msg = (
                        f"Còn {len(unresolved_all)} khẳng định quan trọng chưa đủ bằng chứng để xác minh an toàn. "
                        f"{decision['reason']} Bạn hãy xem tab Kiểm tra để bổ sung nguồn hoặc chỉnh sửa thủ công."
                    )
                    _emit_supervisor_state(article, 'escalated', msg, observe=observe)
                    log(article, 'supervisor', msg, 'warning', action='request_human_decision', targetAgent='human', decisionMode='llm')
                    article.update(stageIndex=3, status='review', progress=100, approval=None)
                    return True
                if decision['action'] == 'revise_content':
                    article['supervisorGuidance'] = build_claim_guidance(
                        article,
                        instructions=decision['instructions'],
                        affected_claim_ids=decision['affected_claim_ids'],
                        affected_sections=decision['affected_sections'],
                    )
                    sup['autoRevisions'] = auto_revisions + 1
                    article['editorRevisionCount'] = article.get('editorRevisionCount', 0) + 1
                    article['revisionCount'] = article.get('revisionCount', 0) + 1
                    article.pop('saveAfterRevision', None)
                    article.update(stageIndex=0, status='writing', progress=45)
                    msg = (
                        f"Đã rà soát {len(unresolved_all)} ý còn thiếu bằng chứng. "
                        "Mình đã nhờ Bé Gạo điều chỉnh các ý này dựa trên nguồn hiện có rồi gửi Bé Đậu kiểm chứng lại."
                    )
                    _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
                    log(
                        article, 'supervisor', msg, 'handoff', recipient='writer',
                        action='revise_content', targetAgent='writer', decisionMode='llm',
                    )
                    return True
        else:
            article['supervisorGuidance'] = build_claim_guidance(article)

    # Normal handoff to Stage 2 (Bé Cám): 0 Bé Lứt LLM calls on clean pass!
    _emit_supervisor_state(article, 'watching', observe=observe)
    return False


# ---------------------------------------------------------------------------
# 6. Stage 2 Orchestration: Editorial Review & Controlled Revision Loop
# ---------------------------------------------------------------------------

def decide_after_editor(article, state, call, research_client, *, limit, non_stage_calls_fn, report, validation, observe=None):
    """Run Bé Lứt's Stage 2 post-editor orchestration.

    - Zero LLM calls when article passes cleanly (can_approve == []).
    - Distinguishes mandatory findings vs non-blocking warnings.
    - Grants up to MAX_AUTO_REVISIONS (default 3) rounds ONLY when making real progress.
    - Never auto-approves or auto-publishes.
    """
    from .content import can_approve
    from .supplemental_research import request_sources, MAX_ROUNDS

    sup = ensure_supervisor(article)
    limits = supervisor_limits(article)
    # Give Bé Lứt one final server-guarded obvious-claim triage pass if editorial checks passed.
    if report.get('verdict') == 'pass':
        accept_obvious_claims(article, call, observe=observe)
    ev_summary = summarize_evidence_progress(article, validation)
    findings = classify_editor_findings(article, report, validation)

    unverified = ev_summary['unverifiable'] + ev_summary['contradicted']
    mandatory_editor = len(findings['mandatory'])
    has_empty_cells = len(findings['emptyTableLocations']) > 0
    report_failed = report.get('verdict') != 'pass'
    core_lost = not ev_summary.get('corePreserved', True)
    needs_work = report_failed or unverified > 0 or core_lost

    current_metrics = {
        **ev_summary,
        'mandatoryEditorErrors': mandatory_editor,
        'warnings': len(findings['warnings']),
        'emptyTableCells': len(findings['emptyTableLocations']),
        'score': report.get('score'),
    }

    # Happy path: everything passes! Check actual server approval gate (with status='review' simulated).
    if not needs_work:
        article.update(stageIndex=3, status='review', progress=100, approval=None)
        article.pop('supervisorGuidance', None)
        blockers = can_approve(article)
        if not blockers:
            accepted_n = ev_summary.get('acceptedObvious', 0)
            msg = (
                f'Bài viết đã đủ điều kiện gửi duyệt ({ev_summary["supported"]} ý có bằng chứng, '
                f'{accepted_n} ý hiển nhiên đã được chấp nhận không cần trích nguồn).'
                if accepted_n else 'Bài viết đã đủ điều kiện gửi duyệt.'
            )
            _emit_supervisor_state(article, 'ready', msg, observe=observe)
            log(article, 'supervisor', msg, 'info', action='finish', targetAgent='none', decisionMode='rule')
            _record_decision(
                article,
                trigger='editor_pass_ready',
                mode='rule',
                action='finish',
                target_agent='none',
                reason=msg,
                metrics=current_metrics,
            )
            return
        # Edge case: report passed & claims supported, yet another approval gate blocker exists (e.g. missing claims).
        msg = 'Bài viết chưa đủ điều kiện gửi duyệt: ' + ' '.join(blockers[:2])
        _emit_supervisor_state(article, 'escalated', msg, observe=observe)
        log(article, 'supervisor', msg, 'warning', action='request_human_decision', targetAgent='human', decisionMode='rule')
        _record_decision(
            article,
            trigger='approval_gate_blocked',
            mode='rule',
            action='request_human_decision',
            target_agent='human',
            reason=msg,
            metrics=current_metrics,
        )
        return

    # Check revision limits, budget, and stagnation before granting another automatic round.
    auto_revisions = max(sup.get('autoRevisions', 0), article.get('editorRevisionCount', 0))
    remaining_calls = limit - non_stage_calls_fn(article)
    making_progress = has_made_progress(article, current_metrics)

    # First automatic revision pass (auto_revisions == 0) is always allowed if budget allows.
    # Additional passes (up to maxAutoRevisions = 3) are granted by Bé Lứt only on real progress.
    if auto_revisions >= limits['maxAutoRevisions']:
        _stop_with_blockers(
            article, current_metrics, findings,
            reason=f'Đã hoàn thành tối đa {limits["maxAutoRevisions"]} vòng chỉnh sửa tự động nhưng vẫn còn mục cần biên tập viên xem xét.',
            observe=observe,
        )
        return

    if auto_revisions >= 1 and not making_progress:
        _stop_with_blockers(
            article, current_metrics, findings,
            reason='Vòng chỉnh sửa gần nhất chưa giảm thêm lỗi hoặc khẳng định thiếu nguồn; dừng tự động để tránh lặp vô ích.',
            observe=observe,
        )
        return

    if remaining_calls <= 2:
        _stop_with_blockers(
            article, current_metrics, findings,
            reason='Ngân sách lượt gọi AI còn lại không đủ cho thêm một vòng chỉnh sửa và kiểm chứng đầy đủ.',
            observe=observe,
        )
        return

    # Determine the best target agent (Tiêu vs Mè vs Gạo).
    ledger = article.get('supplementalResearch', {})
    consent = article.get('researchConsent') or {}
    can_search_more = (
        len(ledger.get('rounds', [])) < MAX_ROUNDS
        and consent.get('status') != 'declined'
        and remaining_calls >= 4
    )
    real_links = find_real_internal_links(article, state.get('articles', []))
    decision_mode = 'rule'
    chosen_action = 'revise_content'
    chosen_target = 'writer'
    chosen_instructions = ''
    affected_sections = []
    affected_claim_ids = []

    # Consult Bé Lứt's LLM only when there is genuine ambiguity (e.g., Cám flags research/structure gaps
    # alongside content issues, OR this is an extended revision pass >= 1 where strategy matters).
    ambiguous = bool(
        (findings['researchGaps'] and can_search_more)
        or (findings['structureIssues'] and findings['contentIssues'])
        or (auto_revisions >= 1 and (unverified > 0 or mandatory_editor > 0))
    )
    if ambiguous and sup.get('llmCalls', 0) < limits['maxLlmCalls'] and remaining_calls >= 4:
        allowed_actions = {'revise_content', 'request_human_decision'}
        if can_search_more and (findings['researchGaps'] or unverified > 0):
            allowed_actions.add('request_research')
        if findings['structureIssues']:
            allowed_actions.add('repair_outline')

        llm_decision = consult_supervisor_llm(
            article,
            call,
            trigger='editor_and_evidence_orchestration',
            summary_payload={
                'editor_score': report.get('score'),
                'editor_verdict': report.get('verdict'),
                'mandatory_findings': [
                    {'rule_id': i['rule_id'], 'location': i['location'], 'message': i['message'][:180], 'suggestion': i['suggestion'][:180]}
                    for i in findings['mandatory'][:8]
                ],
                'empty_table_cells': findings['emptyTableLocations'][:6],
                'evidence_summary': ev_summary,
                'has_real_internal_links': bool(real_links),
                'can_search_more': can_search_more,
            },
            allowed_actions=allowed_actions,
            observe=observe,
        )
        if llm_decision:
            decision_mode = 'llm'
            chosen_action = llm_decision['action']
            chosen_target = llm_decision['target_agent']
            chosen_instructions = llm_decision.get('instructions', '')
            affected_sections = llm_decision.get('affected_sections', [])
            affected_claim_ids = llm_decision.get('affected_claim_ids', [])

    # Execute validated decision safely. Every allowed action has an explicit, traceable path.
    if chosen_action == 'request_human_decision':
        _stop_with_blockers(
            article, current_metrics, findings,
            reason=chosen_instructions or 'Còn nội dung cần người biên tập xác nhận trước khi gửi duyệt.',
            mode=decision_mode,
            observe=observe,
        )
        return

    if chosen_action == 'repair_outline':
        article['outlineRepairRequest'] = {
            'findings': [
                {'rule_id': i['rule_id'], 'location': i['location'], 'message': i['message'], 'suggestion': i['suggestion']}
                for i in (findings['structureIssues'] or findings['mandatory'])[:6]
            ],
            'affected_sections': affected_sections,
            'instructions': chosen_instructions or 'Chỉnh lại cấu trúc dàn ý cho đúng cấp heading và độ phủ câu hỏi mục tiêu, giữ nguyên các phần hợp lệ.',
        }
        article['outlineRepairedBySupervisor'] = True
        article['writerFeedback'] = copy.deepcopy(report)
        article['supervisorGuidance'] = build_claim_guidance(
            article,
            instructions=chosen_instructions or 'Cập nhật các phần chịu ảnh hưởng theo dàn ý mới của Bé Mè, giữ nguyên nội dung hợp lệ.',
            affected_claim_ids=affected_claim_ids,
            affected_sections=affected_sections,
            internal_links=real_links if real_links else None,
        )
        sup['autoRevisions'] = auto_revisions + 1
        article['editorRevisionCount'] = article.get('editorRevisionCount', 0) + 1
        article['revisionCount'] = article.get('revisionCount', 0) + 1
        article.pop('saveAfterRevision', None)
        article.update(stageIndex=-2, status='writing', progress=35)
        msg = (
            f'Phát hiện vấn đề cấu trúc dàn ý (vòng sửa {sup["autoRevisions"]}/{limits["maxAutoRevisions"]}). '
            'Mình đã nhờ Bé Mè chỉnh lại dàn ý, giữ nguyên phần hợp lệ, sau đó Bé Gạo sẽ cập nhật phần bị ảnh hưởng để Bé Đậu và Bé Cám kiểm tra lại.'
        )
        _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
        log(
            article, 'supervisor', msg, 'handoff', recipient='outline',
            action='repair_outline', targetAgent='outline', decisionMode=decision_mode,
        )
        _record_decision(
            article,
            trigger='editor_outline_structure_repair',
            mode=decision_mode,
            action='repair_outline',
            target_agent='outline',
            reason=msg,
            metrics=current_metrics,
        )
        return

    if chosen_action == 'request_research' and can_search_more:
        requests = []
        for gap in findings['researchGaps'][:2]:
            requests.append({
                'text': clean(f"{article.get('title', '')}: {gap['message']}")[:300],
                'reason': clean(gap.get('suggestion') or gap['message'])[:500],
                'section_id': gap.get('location', 'article')[:100],
            })
        if not requests:
            all_claims = article.get('claims', [])
            unresolved = [c for c in all_claims if not claim_resolved(c, all_claims)]
            requests = build_grouped_research_requests(
                unresolved, seen=ledger.get('seen', []), max_items=3, covered_claim_ids=ledger.get('coveredClaimIds', ()),
            )
        if requests:
            msg = 'Nhận xét của Bé Cám chỉ ra còn thiếu dữ liệu thực tế. Mình đã nhờ Bé Tiêu tìm thêm nguồn bổ sung.'
            _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
            log(
                article, 'supervisor', msg, 'handoff', recipient='research',
                action='request_research', targetAgent='research', decisionMode=decision_mode,
            )
            _record_decision(
                article,
                trigger='editor_research_gap',
                mode=decision_mode,
                action='request_research',
                target_agent='research',
                reason=msg,
                metrics=current_metrics,
            )
            outcome = request_sources(
                article, state, call, research_client, requests,
                requester='check', observe=observe,
                expansion=(consent.get('status') == 'accepted' or _allows_autonomous_web_expansion(article)),
            )
            if outcome['added'] and not findings['mandatory']:
                # Only claims needed sources and no mandatory editor edits remain -> re-verify directly.
                from .content import begin
                begin(article)
                article.update(stageIndex=1, status='checking', progress=65)
                rev_msg = f"Đã bổ sung {len(outcome['added'])} nguồn mới. Mình nhờ Bé Đậu kiểm chứng lại bản hiện tại."
                _emit_supervisor_state(article, 'coordinating', rev_msg, observe=observe)
                log(
                    article, 'supervisor', rev_msg, 'handoff', recipient='check',
                    action='reverify', targetAgent='check', decisionMode='rule',
                )
                _record_decision(
                    article,
                    trigger='editor_research_found_reverify',
                    mode='rule',
                    action='reverify',
                    target_agent='check',
                    reason=rev_msg,
                    metrics=current_metrics,
                )
                return
            if outcome['added']:
                log(
                    article, 'supervisor',
                    f"Đã bổ sung {len(outcome['added'])} nguồn mới; chuyển sang Bé Gạo cập nhật bản thảo.",
                    'handoff', recipient='writer', action='revise_content', targetAgent='writer', decisionMode='rule',
                )

    # Default / Writer revision handoff (always followed by automatic Stage 1 Đậu + Stage 2 Cám!).
    extra_instructions = []
    if chosen_instructions:
        extra_instructions.append(chosen_instructions)
    if core_lost:
        extra_instructions.append(' '.join(ev_summary.get('corePreservationIssues', [])))
    if has_empty_cells:
        extra_instructions.append(
            f"Điền đầy đủ dữ liệu có nguồn vào các ô bảng đang trống ({', '.join(findings['emptyTableLocations'][:4])}) hoặc bỏ cột/hàng rỗng."
        )
    if any(i['rule_id'] == 'seo-internal-link' for i in findings['mandatory'] + findings['warnings']):
        if real_links:
            extra_instructions.append(
                'Nếu thêm liên kết nội bộ, CHỈ sử dụng các bài viết thật có trong real_internal_links, tuyệt đối không tự tạo đường dẫn mới.'
            )
        else:
            extra_instructions.append('Chưa có bài viết liên quan khác trong tòa soạn; tuyệt đối không tự bịa liên kết nội bộ.')
    if any(i['rule_id'] == 'seo-title' for i in findings['mandatory']):
        cur_title = article.get('title', '')
        cur_kw = article.get('keyword', '')
        extra_instructions.append(
            f'Tiêu đề hiện dài {len(cur_title)} ký tự (yêu cầu 8-70 ký tự). Hãy rút gọn tiêu đề còn dưới 70 ký tự và giữ nguyên cụm từ khóa chính "{cur_kw}".'
        )
    if any(i['rule_id'] == 'geo-duplicate-passages' for i in findings['mandatory']):
        extra_instructions.append('Xóa hoặc viết lại các câu bị lặp nguyên văn giữa các đoạn/danh sách mà vẫn giữ đủ dữ kiện có nguồn.')
    answer_first_locs = sorted({
        i.get('location') or 'H2'
        for i in findings['mandatory']
        if i.get('rule_id') == 'geo-answer-first'
    })[:6]
    if answer_first_locs:
        extra_instructions.append(
            f"Rút gọn đoạn answer_first đầu mỗi mục H2 tại {', '.join(answer_first_locs)} xuống còn 25-55 từ (tuyệt đối không vượt quá 60 từ), chuyển ý chi tiết xuống paragraphs phía dưới."
        )
    if any(i['rule_id'] == 'seo-headings' for i in findings['mandatory']):
        heading_locs = sorted({
            i.get('location') or 'heading'
            for i in findings['mandatory']
            if i.get('rule_id') == 'seo-headings'
        })[:6]
        extra_instructions.append(
            f"Đổi lại heading/câu hỏi FAQ bị trùng tại {', '.join(heading_locs)} để mọi tiêu đề H2 và câu hỏi H3 FAQ đều khác nhau hoàn toàn."
        )
    ui_dash_locs = sorted({
        i.get('location') or 'bài viết'
        for i in findings['mandatory']
        if i.get('rule_id') == 'ui-punctuation'
    })[:6]
    if ui_dash_locs:
        extra_instructions.append(
            f"Bỏ hoàn toàn mọi dấu gạch ngang dài (— hoặc –) tại {', '.join(ui_dash_locs)}; thay bằng dấu phẩy, dấu hai chấm hoặc tách câu."
        )
    if any(i['rule_id'] == 'compliance-similarity' for i in findings['mandatory']):
        sim_obj = (article.get('writerValidation') or {}).get('similarity') or {}
        failing_pairs = {
            (c.get('kind'), c.get('id'))
            for c in sim_obj.get('comparisons', [])
            if not c.get('passed', True)
        }
        sim_matches = [
            m for m in (sim_obj.get('matches') or [])
            if m.get('text') and (not failing_pairs or (m.get('kind'), m.get('id')) in failing_pairs)
        ]
        ranked_matches = sorted(
            sim_matches,
            key=lambda m: len(str(m.get('text', '')).split()),
            reverse=True,
        )
        seen_locs = set()
        snippets = []
        for m in ranked_matches:
            loc = m.get('location', 'article')
            if loc in seen_locs and len(snippets) >= 6:
                continue
            seen_locs.add(loc)
            snippets.append(f"{loc}: \"{str(m.get('text', ''))[:110]}\"")
            if len(snippets) >= 10:
                break
        if snippets:
            extra_instructions.append(
                f"Viết lại hoàn toàn cấu trúc câu và từ ngữ (không sao chép chuỗi >= 7 từ liên tiếp từ nguồn hay bài khác) cho toàn bộ các đoạn đang trùng 8-gram ({'; '.join(snippets)}) để tỷ lệ trùng dưới 5%."
            )
        else:
            extra_instructions.append('Viết lại cấu trúc các đoạn trùng 8-gram để tỷ lệ trùng dưới 5%.')
    if any(c.get('suggestedCorrection') and not claim_resolved(c, article.get('claims', [])) for c in article.get('claims', [])):
        extra_instructions.append(
            'Với các khẳng định đã có suggestedCorrection từ Bé Đậu, ưu tiên chỉnh sửa câu theo đúng đề xuất đó để bám sát nguồn rồi gửi Bé Đậu kiểm chứng lại.'
        )

    article['writerFeedback'] = copy.deepcopy(report)
    article['supervisorGuidance'] = build_claim_guidance(
        article,
        instructions=' '.join(extra_instructions) if extra_instructions else '',
        affected_claim_ids=affected_claim_ids,
        affected_sections=affected_sections,
        internal_links=real_links if real_links else None,
    )
    sup['autoRevisions'] = auto_revisions + 1
    article['editorRevisionCount'] = article.get('editorRevisionCount', 0) + 1
    article['revisionCount'] = article.get('revisionCount', 0) + 1
    # Supervisor-triggered revisions must NEVER stop at saveAfterRevision; they must re-verify & re-review!
    article.pop('saveAfterRevision', None)
    article.update(stageIndex=0, status='writing', progress=45)

    parts = []
    if unverified:
        parts.append(f'{unverified} khẳng định chưa đủ bằng chứng')
    if mandatory_editor:
        parts.append(f'{mandatory_editor} tiêu chí biên tập bắt buộc')
    if core_lost:
        parts.append('yêu cầu bảo toàn nội dung cốt lõi')
    summary_reason = ' và '.join(parts) if parts else 'các góp ý cần chỉnh'
    msg = (
        f'Bài viết còn {summary_reason} (vòng sửa {sup["autoRevisions"]}/{limits["maxAutoRevisions"]}). '
        'Mình đã nhờ Bé Gạo chỉnh sửa bản thảo rồi gửi Bé Đậu và Bé Cám kiểm tra lại.'
    )
    _emit_supervisor_state(article, 'coordinating', msg, observe=observe)
    log(
        article, 'supervisor', msg, 'handoff', recipient='writer',
        action='revise_content', targetAgent='writer', decisionMode=decision_mode,
    )
    _record_decision(
        article,
        trigger='editor_or_evidence_revision',
        mode=decision_mode,
        action='revise_content',
        target_agent='writer',
        reason=msg,
        metrics=current_metrics,
    )
    if unverified:
        log(article, 'fact-check', f'Có {unverified} khẳng định cần xử lý. Xem nguồn và đề xuất cho từng câu.', 'handoff', recipient='writer')
    if report_failed:
        log(article, 'editor', 'Mình đã gửi góp ý về cấu trúc và biên tập. Nhờ chỉnh những mục được đánh dấu.', 'handoff', recipient='writer')
    log(article, 'writer-revision', 'Mình sẽ sửa các mục đã đánh dấu rồi gửi bản mới để kiểm tra.', 'info')


def _stop_with_blockers(article, metrics, findings, *, reason, mode='rule', observe=None):
    article.update(stageIndex=3, status='review', progress=100, approval=None)
    details = []
    if metrics.get('contradicted'):
        details.append(f"{metrics['contradicted']} khẳng định mâu thuẫn")
    if metrics.get('unverifiable'):
        details.append(f"{metrics['unverifiable']} khẳng định chưa đủ bằng chứng")
    if metrics.get('mandatoryEditorErrors'):
        details.append(f"{metrics['mandatoryEditorErrors']} tiêu chí biên tập bắt buộc chưa đạt")
    issue_summary = (' Còn tồn tại: ' + ', '.join(details) + '.') if details else ''
    msg = f'{reason}{issue_summary} Bạn có thể mở tab Kiểm tra để sửa thủ công hoặc chọn Viết lại.'
    _emit_supervisor_state(article, 'escalated', msg, observe=observe)
    log(article, 'supervisor', msg, 'warning')
    _record_decision(
        article,
        trigger='stopped_with_remaining_blockers',
        mode=mode,
        action='request_human_decision',
        target_agent='human',
        reason=msg,
        metrics=metrics,
    )


def uuid4_str():
    from uuid import uuid4
    return str(uuid4())
