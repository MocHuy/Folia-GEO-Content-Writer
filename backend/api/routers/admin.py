"""Global administration endpoints, gated by the application middleware."""
import json
import asyncio
import os
from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Request

from ..errors import ApiError
from ...paths import EVAL_REPORT, ROOT
from ...llm.usage_log import CALL_STATUSES, RANGES, parse_cursor

router = APIRouter(prefix="/api/admin", tags=["admin"])
CASE_FIELDS = {
    "retrieval": {"id": str, "hit": bool},
    "claims": {"id": str, "gold": str, "predicted": str},
    "injection": {"id": str, "expected": bool, "predicted": bool},
    "writer": {"id": str, "passed": bool, "found": list},
}
EDITORIAL_CASE_FIELDS = {"id": str, "title": str, "excerpt": str, "expectedVerdict": str,
                         "passed": bool, "expectedRules": list, "foundRules": list, "seededFindings": list}
CALENDAR_CASE_FIELDS = {"id": str, "title": str, "passed": bool}
CALENDAR_CHECK_FIELDS = {"label": str, "expected": str, "actual": str, "passed": bool}
CALENDAR_COMPARISON_FIELDS = ("label", "before", "after")
PROMPT_CASE_FIELDS = {"id": str, "title": str, "passed": bool, "input": dict, "sample": dict,
                      "total": int, "intentCounts": dict, "brandMentions": int, "issues": list,
                      "expected": dict, "rubric": list}
RECORDED_PROMPT_FIELDS = {
    "id": str, "title": str, "source": str, "topic": str, "persona": str,
    "attempts": int, "repairs": int, "automaticPassed": bool, "total": int,
    "intentCounts": dict, "brandMentions": int, "questions": list, "manualReview": dict,
}
PUBLISHING_CASE_FIELDS = {"id": str, "title": str, "passed": bool, "expected": str, "actual": str}
OPTIONAL_CASE_FIELDS = {
    "editorial": EDITORIAL_CASE_FIELDS, "calendar": CALENDAR_CASE_FIELDS,
    "refresh": PUBLISHING_CASE_FIELDS,
    **dict.fromkeys(("schema", "wordpress", "mcp"), PUBLISHING_CASE_FIELDS),
}
EDITORIAL_FINDING_FIELDS = ("rule_id", "method", "location", "reason", "excerpt")


@router.get("/users")
def users(request: Request):
    return request.app.state.auth.users()


@router.post("/users/{username}/revoke-sessions")
def revoke_sessions(username: str, request: Request):
    return {"revoked": request.app.state.auth.revoke_user_sessions(username)}


@router.get("/errors")
def errors(request: Request):
    return list(request.app.state.error_log.copy())


@router.post('/users/{username}/recovery-code')
async def issue_recovery(username: str, request: Request):
    from .dependencies import parse_body
    body = await parse_body(request, max_size=4096)
    code = await asyncio.to_thread(request.app.state.auth.admin_recovery, request.state.user['username'],
                                  body.get('password'), username, request.client.host if request.client else 'local')
    return {'recoveryCode': code, 'expiresIn': 900}


def _usage_offset(window: str, tz: str) -> int:
    try:
        digits = tz[1:] if tz.startswith(("+", "-")) else tz
        if window not in RANGES or not digits.isascii() or not digits.isdecimal() or not -720 <= int(tz) <= 840:
            raise ValueError
    except ValueError:
        raise ApiError(400, "Khoảng thời gian hoặc múi giờ không hợp lệ.") from None
    return int(tz)


@router.get("/usage")
def usage(request: Request, range: str = "24h", tz: str = "0"):
    return request.app.state.usage_log.report(range, _usage_offset(range, tz))


@router.get("/usage/calls")
def usage_calls(request: Request, range: str = "24h", tz: str = "0", status: str = "all", q: str = "", before: str | None = None):
    offset = _usage_offset(range, tz)
    if status not in CALL_STATUSES or len(q) > 100 or "\x00" in q:
        raise ApiError(400, "Bộ lọc nhật ký không hợp lệ.")
    try:
        cursor = parse_cursor(before) if before is not None else None
    except ValueError:
        raise ApiError(400, "Mốc phân trang không hợp lệ.") from None
    return request.app.state.usage_log.calls(range, offset, status, q.strip(), cursor)


@router.get("/agents")
def agents(request: Request):
    state = request.app.state
    client = state.ai_client
    running = Counter()
    for services in [state, *state.newsroom_services.active()]:
        store = services.store
        with store.lock:
            running.update(event['node'] for event in getattr(store, 'live_activity', {}).values() if event and 'node' in event)
    return {
        'defaultModel': client.model if client else None,
        'models': list(getattr(client, 'models', [client.model])) if client else [],
        'provider': getattr(client, 'provider', None) if client else None,
        'webSearchConfigured': bool(getattr(state.store.research_client, 'key', '')),
        'runningByNode': running,
        'failuresByNode': Counter(item['stage'] for item in state.error_log.copy() if item['kind'] == 'workflow'),
    }


@router.get("/system-metrics")
def system_metrics(request: Request):
    """Live CPU, RAM, disk, Supabase pool, AI queue, rate-limit, and per-route latency snapshot."""
    from backend.domains.knowledge.retrieval.provider import embedding_cache_stats
    from backend.storage.pg_pool import pg_pool_metrics

    state = request.app.state
    ai_queue_stats = state.ai_queue.stats() if getattr(state, "ai_queue", None) else {}
    rate_stats = state.rate_limiter.stats() if getattr(state, "rate_limiter", None) else {}
    return state.system_metrics.snapshot(
        pg_pool=pg_pool_metrics(),
        ai_queue=ai_queue_stats,
        rate_limit=rate_stats,
        embedding_cache=embedding_cache_stats(),
    )


@router.get("/evaluations/editorial-model")
def editorial_status(request: Request):
    return request.app.state.editorial_evaluation.status()


@router.get('/evaluations/refresh-online')
def refresh_online_status(request: Request):
    return request.app.state.refresh_online_evaluation.status()


@router.post('/evaluations/refresh-online', status_code=202)
async def start_refresh_online(request: Request, background_tasks: BackgroundTasks):
    from .dependencies import parse_body
    body = await parse_body(request, max_size=12000)
    job = request.app.state.refresh_online_evaluation
    run = job.reserve(body, request.state.user['username'])
    background_tasks.add_task(job.run, run)
    return {'started': True, 'runId': run['id']}


@router.post("/evaluations/editorial-model", status_code=202)
def start_editorial_evaluation(request: Request, background_tasks: BackgroundTasks):
    job = request.app.state.editorial_evaluation
    dataset = job.reserve()
    background_tasks.add_task(job.run, dataset)
    return {"started": True}


@router.get("/evaluations/editorial-cases")
def editorial_cases(request: Request):
    return request.app.state.editorial_evaluation.case_list()


@router.get("/evaluations/editorial-cases/{case_id}")
def editorial_case(case_id: str, request: Request):
    return request.app.state.editorial_evaluation.inspect_case(case_id)


@router.post("/evaluations/editorial-cases/{case_id}", status_code=202)
def start_editorial_case(case_id: str, request: Request, background_tasks: BackgroundTasks):
    job = request.app.state.editorial_evaluation
    dataset = job.reserve(case_id)
    background_tasks.add_task(job.run, dataset, case_id)
    return {"started": True}


@router.get("/evaluations/calendar-model")
def calendar_model_status(request: Request):
    return request.app.state.calendar_model_evaluation.status()


@router.post("/evaluations/calendar-model", status_code=202)
def start_calendar_model_evaluation(request: Request, background_tasks: BackgroundTasks):
    job = request.app.state.calendar_model_evaluation
    dataset = job.reserve()
    background_tasks.add_task(job.run, dataset)
    return {"started": True}


def publishing_reference():
    """Saved evaluator output for display only, never an agent/retriever input."""
    try:
        saved = json.loads((ROOT / 'evals/publishing/recorded-offline.json').read_text(encoding='utf-8'))
        datetime.fromisoformat(saved['recordedAt'])
        if saved['mode'] != 'recorded-offline-fixture' or saved['providerCalls'] != 0:
            raise ValueError('Invalid reference mode')
        suites = {}
        for name in ('schema', 'wordpress', 'mcp'):
            rows = saved['suites'][name]['cases']
            if not isinstance(rows, list) or not rows or not all(
                isinstance(row, dict) and all(isinstance(row.get(key), kind)
                    for key, kind in PUBLISHING_CASE_FIELDS.items()) for row in rows
            ):
                raise ValueError('Invalid reference cases')
            suites[name] = {'cases': [{key: row[key] for key in PUBLISHING_CASE_FIELDS} for row in rows]}
        return {'recordedAt': saved['recordedAt'], 'suites': suites}
    except (OSError, ValueError, KeyError, TypeError):
        raise ApiError(503, 'Chưa đọc được bản kiểm thử offline đã lưu.') from None


@router.get("/evaluations")
def evaluations():
    try:
        with EVAL_REPORT.open(encoding="utf-8") as report_file:
            report = json.load(report_file)
            modified = os.fstat(report_file.fileno()).st_mtime
    except FileNotFoundError:
        return {"report": None, "publishingReference": publishing_reference()}
    except (OSError, ValueError):
        raise ApiError(503, "Chưa đọc được báo cáo eval offline.") from None
    if not isinstance(report, dict) or report.get("providerCalls") != 0 or not all(
        isinstance(report.get(suite), dict) and isinstance(report[suite].get("cases"), list)
        for suite in CASE_FIELDS
    ):
        raise ApiError(503, "Báo cáo eval offline sai định dạng.")
    suites = dict(CASE_FIELDS)
    for suite, fields in {**OPTIONAL_CASE_FIELDS, "promptGeneration": PROMPT_CASE_FIELDS,
                          "promptGenerationRecorded": RECORDED_PROMPT_FIELDS}.items():
        if suite not in report:
            continue
        if not isinstance(report[suite], dict) or not isinstance(report[suite].get("cases"), list):
            raise ApiError(503, "Báo cáo eval offline sai định dạng.")
        suites[suite] = fields
    result = {}
    for suite, fields in suites.items():
        cases = []
        for row in report[suite]["cases"]:
            if not isinstance(row, dict) or any(not isinstance(row.get(key), kind) for key, kind in fields.items()):
                raise ApiError(503, "Báo cáo eval offline sai định dạng ca kiểm tra.")
            item = {key: row[key] for key in fields}
            if suite == "writer":
                expected = row.get("expected")
                if not all(isinstance(rule, str) for rule in row["found"]):
                    raise ApiError(503, "Báo cáo eval offline sai định dạng quy tắc.")
                if isinstance(expected, list) and all(isinstance(rule, str) for rule in expected):
                    item["expected"] = expected
            if suite == "editorial":
                if row["expectedVerdict"] not in {"pass", "revise"} or not all(
                    isinstance(rule, str) for rule in row["expectedRules"] + row["foundRules"]
                ) or not all(
                    isinstance(finding, dict)
                    and all(isinstance(finding.get(key), str) for key in EDITORIAL_FINDING_FIELDS)
                    and finding["method"] in {"rule", "llm"}
                    for finding in row["seededFindings"]
                ):
                    raise ApiError(503, "Báo cáo eval offline sai định dạng ca biên tập.")
                item["seededFindings"] = [
                    {key: finding[key] for key in EDITORIAL_FINDING_FIELDS} for finding in row["seededFindings"]
                ]
            if suite == "calendar" and ("checks" in row or "scenario" in row):
                checks = row.get("checks")
                if (not isinstance(row.get("scenario"), str) or not isinstance(checks, list) or not checks
                        or any(not isinstance(check, dict) or any(
                            not isinstance(check.get(key), kind) for key, kind in CALENDAR_CHECK_FIELDS.items()
                        ) for check in checks) or row["passed"] != all(check["passed"] for check in checks)):
                    raise ApiError(503, "Báo cáo eval offline sai định dạng ca kiểm lịch nội dung.")
                item["scenario"] = row["scenario"]
                item["checks"] = [{key: check[key] for key in CALENDAR_CHECK_FIELDS} for check in checks]
            if suite == "calendar" and "comparison" in row:
                comparison = row["comparison"]
                if not isinstance(comparison, list) or any(
                    not isinstance(entry, dict) or not all(isinstance(entry.get(key), str)
                                                          for key in CALENDAR_COMPARISON_FIELDS)
                    for entry in comparison
                ):
                    raise ApiError(503, "Báo cáo eval offline sai định dạng đối chiếu khi khởi động lại.")
                item["comparison"] = [{key: entry[key] for key in CALENDAR_COMPARISON_FIELDS}
                                      for entry in comparison]
            cases.append(item)
        result[suite] = {"cases": cases}
    denied = report["injection"].get("publishToolDenied")
    if not isinstance(denied, bool):
        raise ApiError(503, "Báo cáo eval offline thiếu kết quả kiểm quyền công cụ.")
    result["injection"]["publishToolDenied"] = denied
    # Scorer output is rebuilt from saved evidence, never copied from arbitrary offline JSON.
    from backend.domains.brand.evaluation.acceptance import saved_report
    try:
        result["brandAcceptance"] = saved_report()
    except (OSError, ValueError, KeyError, TypeError):
        raise ApiError(503, "Chưa đọc được minh chứng đánh giá UC01/UC07.") from None
    mentions = report.get('visibilityMentions')
    if isinstance(mentions, dict) and isinstance(mentions.get('cases'), list):
        rows = mentions['cases']
        if any(not isinstance(row, dict) or not isinstance(row.get('id'), str)
               or any(type(row.get(key)) is not int or row[key] < 0 for key in ('expected', 'detected'))
               for row in rows):
            raise ApiError(503, 'Báo cáo nhận diện thương hiệu sai định dạng.')
        result['visibilityMentions'] = {'cases': [dict(id=row['id'], expected=row['expected'],
            detected=row['detected'], passed=row['expected'] == row['detected']) for row in rows]}
    return {
        "updatedAt": datetime.fromtimestamp(modified, timezone.utc).isoformat(),
        "report": result,
        "publishingReference": publishing_reference(),
    }


@router.get('/evaluations/brand-model')
def brand_model_status(request: Request):
    return request.app.state.brand_model_evaluation.status()


@router.post('/evaluations/brand-model/{suite}', status_code=202)
async def start_brand_model(suite: str, request: Request, background_tasks: BackgroundTasks):
    try:
        body = await request.json()
    except ValueError:
        raise ApiError(400, 'Cần xác nhận trước khi chấm bằng model.') from None
    job = request.app.state.brand_model_evaluation
    if suite == 'intent' and isinstance(body,dict) and body.get('include_scenarios') is True:
        arguments=job.reserve_full(body.get('confirm_provider'),body.get('token_budget'))
        background_tasks.add_task(job.run_full,*arguments)
        return {'started':True}
    if suite == 'uc07':
        campaign = job.reserve_uc07(*((body.get('confirm_provider'), body.get('token_budget')) if isinstance(body, dict) else (False, None)))
        background_tasks.add_task(job.run_uc07, campaign)
        return {'started': True}
    arguments = job.reserve(suite, body.get('confirm_provider') if isinstance(body, dict) else False,
                            new_run=body.get('new_run') is True if isinstance(body,dict) else False)
    background_tasks.add_task(job.run, *arguments)
    return {'started': True}


@router.get('/evaluations/uc01/runs')
def uc01_runs():
    """Every saved UC01 scenario run with section 6.2 metrics. Reads files only."""
    from backend.domains.brand.evaluation.uc01_runs import list_runs
    return {'runs': list_runs()}


@router.get('/evaluations/uc01/runs/{run_id}')
def uc01_run(run_id: str):
    from backend.domains.brand.evaluation.uc01_runs import run_detail
    detail = run_detail(run_id)
    if detail is None:
        raise ApiError(404, 'Không có lượt chạy UC01 này.')
    return detail


@router.get('/evaluations/uc07/runs')
def uc07_runs():
    """Saved UC07 scenario runs. Reads files only."""
    from backend.domains.brand.evaluation.uc07_runs import list_scenario_runs
    return {'runs': list_scenario_runs()}


@router.get('/evaluations/uc07/measurements')
def uc07_measurements(request: Request):
    """Before/after measurements, recounted from the saved answers: slower, so apart from the runs."""
    from backend.domains.brand.evaluation.uc07_runs import list_measurements
    return list_measurements(store=request.app.state.store)


@router.get('/evaluations/uc07/runs/{run_id}')
def uc07_run(run_id: str):
    from backend.domains.brand.evaluation.uc07_runs import run_detail
    detail = run_detail(run_id)
    if detail is None:
        raise ApiError(404, 'Không có lượt chạy UC07 này.')
    return detail


@router.get('/evaluations/knowledge-model')
def knowledge_model_status(request: Request):
    return request.app.state.knowledge_model_evaluation.status(
        run_id=request.query_params.get('runId'), baseline_id=request.query_params.get('baselineId'))


@router.post('/evaluations/knowledge-model', status_code=202)
async def start_knowledge_model_evaluation(request: Request, background_tasks: BackgroundTasks):
    raw = await request.body()
    try:
        body = json.loads(raw) if raw else {}
    except ValueError:
        raise ApiError(400, 'Dữ liệu đánh giá UC-02 không hợp lệ.') from None
    if not isinstance(body, dict) or not isinstance(body.get('mode', 'representative'), str):
        raise ApiError(400, 'Chế độ đánh giá UC-02 không hợp lệ.')
    mode = body.get('mode', 'representative')
    job = request.app.state.knowledge_model_evaluation
    dataset = job.reserve(mode=mode)
    background_tasks.add_task(job.run, dataset)
    return {'started': True, 'mode': mode}




@router.get('/evaluations/factcheck')
def factcheck_status(request: Request):
    return request.app.state.factcheck_evaluation.status(run_id=request.query_params.get('runId'),
                                                        mode=request.query_params.get('mode'))


@router.post('/evaluations/factcheck', status_code=202)
async def start_factcheck_evaluation(request: Request, background_tasks: BackgroundTasks):
    raw = await request.body()
    try:
        body = json.loads(raw) if raw else {}
    except ValueError:
        raise ApiError(400, 'Dữ liệu đánh giá UC-04 không hợp lệ.') from None
    if not isinstance(body, dict) or not isinstance(body.get('mode', 'model_representative'), str):
        raise ApiError(400, 'Chế độ đánh giá UC-04 không hợp lệ.')
    mode = body.get('mode', 'model_representative')
    job = request.app.state.factcheck_evaluation
    dataset = job.reserve(mode=mode)
    background_tasks.add_task(job.run, dataset)
    return {'started': True, 'mode': mode}
