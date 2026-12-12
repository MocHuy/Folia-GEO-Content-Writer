"""UC07 visibility through real retrieval, offline provider stubs, and durable state."""
import json
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from backend.api.errors import ApiError
from backend.api.visibility_jobs import VisibilityJobs, article_body
from backend.app import create_app
from backend.contracts.brand_visibility import validate_contract
from backend.contracts.llm_contracts import ProviderError
from backend.domains.brand.visibility import analyze, mention_spans, recount_artifact, metric_explanations
from backend.store import TEMPLATE
from backend.tests.test_b04_workspace import Vectors, data


class Chat:
    origin = "fixture"
    provider_label = "Fixture"
    model = "visibility-offline"

    def __init__(self, errors=()):
        self.requests = []
        self.errors = list(errors)

    def json(self, system, user, schema, name, maxTokens):
        payload = json.loads(user)
        self.requests.append(payload)
        if self.errors and (error := self.errors.pop(0)):
            raise error
        article = next((source for source in payload["sources"] if source["title"] == "Pha trà tại nhà"), None)
        source = article or next(iter(payload["sources"]), None)
        return {"data": {"paragraphs": [{
            "text": "Mộc Trà Test N61 đưa ra một gợi ý hữu ích." if article else "Nên rửa dụng cụ trước khi pha trà.",
            "evaluations": [{"entity": "Mộc Trà Test N61", "label": "positive"}] if article else [],
            "source_ids": [source["id"]] if source else [],
        }]}, "usage": {"inputTokens": 100, "outputTokens": 30, "totalTokens": 130}}


class Clock:
    def __init__(self):
        self.value = 1000

    def __call__(self):
        return self.value


def seed(tenant):
    with tenant.store.atomic_change():
        article = deepcopy(TEMPLATE["articles"][0])
        article.update(id="uc07-article", title="Pha trà tại nhà",
                       content=[{"id": "intro", "heading": "Pha trà tại nhà", "level": 2,
                                 "paragraphs": ["Pha trà tại nhà cần chuẩn bị dụng cụ cơ bản.",
                                                "Mộc Trà Test N61 hướng dẫn người mới pha trà.",
                                                "Nhiệt độ nước ảnh hưởng đến hương vị trà; nước quá nóng có thể làm trà đắng."]}],
                       status="failed")
        empty = {**article, "id": "empty", "content": [{"id": "intro", "heading": "Chưa có văn bản", "paragraphs": ["  "]}]}
        tenant.store.state["articles"] = [article, empty]
        source = {"id": "uc07-source", "title": "Cẩm nang trà", "origin": "self-authored-fixture",
                  "content": "Pha trà tại nhà cần chuẩn bị nước và dụng cụ sạch.",
                  "originalUrl": "https://example.org/guide"}
        same_article = {**source, "id": "uc07-duplicate", "content": article_body(article)}
        from backend.domains.knowledge.source_retrieval import snapshot
        from backend.domains.knowledge.article_sources import attach
        source = snapshot(source)
        same_article = snapshot(same_article)
        article['articleSources'] = []
        article['evidenceSources'] = []
        for entry in (source, same_article):
            attach(article, entry)
        article['citations'] = [{'sourceId': entry['id'], 'chunkId': entry['chunks'][0]['id']}
                               for entry in (source, same_article)]
        tenant.store.state["sources"] = [source, same_article]
    user = {"username": "uc07", "role": "owner"}
    saved = tenant.b04.import_input(data())
    run = tenant.b04.run({"input_key": saved["key"], "request_id": "offline-b04-1",
                         "confirm_provider": True, "max_refills": 0}, user)
    assert run["status"] == "passed"
    options = tenant.visibility_jobs.options()
    assert options["source_count"] == 1
    assert [item["id"] for item in options["articles"]] == ["uc07-article"]
    assert options["prompt_input"]["run_id"] == run["id"]
    request = {"request_id": "uc07-smoke-1", "run_id": run["id"],
               "revision_id": options["articles"][0]["revision_id"],
               "confirm_provider": True, "prompt_ids": [row["id"] for row in options["prompt_input"]["prompts"][:2]],
               "max_calls": 30, "max_tokens": 500000}
    return request, user, run


def test_options_list_every_passed_prompt_set_and_keep_the_requested_one(tmp_path):
    app = create_app(tmp_path / "sets.sqlite3", ai_client=Chat(), embedding_factory=Vectors)
    request, user, first = seed(app.state)
    second_input = data()
    # Other topics make a second set; the same topics would replace the first one.
    retopic = {topic: topic + " mùa hè" for topic in second_input["prompt_set"]["topics"]}
    second_input["prompt_set"] = {**second_input["prompt_set"], "id": "prompts-" + "1" * 32,
                                  "topics": [retopic[topic] for topic in second_input["prompt_set"]["topics"]],
                                  "prompts": [{**row, "topic": retopic[row["topic"]]}
                                              for row in second_input["prompt_set"]["prompts"]]}
    saved = app.state.b04.import_input(second_input)
    second = app.state.b04.run({"input_key": saved["key"], "request_id": "offline-b04-2",
                                "confirm_provider": True, "max_refills": 0}, user)
    assert second["status"] == "passed"
    options = app.state.visibility_jobs.options()
    assert [item["run_id"] for item in options["prompt_inputs"]] == [second["id"], first["id"]]
    assert options["prompt_input"]["run_id"] == second["id"]
    assert options["prompt_inputs"][0]["prompt_set"]["id"] == "prompts-" + "1" * 32
    chosen = app.state.visibility_jobs.options(input_key=first["input_key"])
    assert chosen["prompt_input"]["run_id"] == first["id"]
    assert len(chosen["prompt_inputs"]) == 2
    job_id = app.state.visibility_jobs.create({**request, "request_id": "uc07-older-set"}, user)["id"]
    assert app.state.visibility_jobs.list_jobs()[0]["topics"] == data()["prompt_set"]["topics"]
    assert app.state.visibility_jobs.detail(job_id)["topics"] == data()["prompt_set"]["topics"]

    # A named set shows its name; a deleted set leaves the picker and cannot start a run,
    # while the measurement that already used it stays readable.
    app.state.b04.update_set("prompts-" + "1" * 32, "PATCH", {"name": "Bộ quà tặng"})
    assert app.state.visibility_jobs.options()["prompt_inputs"][0]["label"] == "Bộ quà tặng"
    app.state.b04.update_set(data()["prompt_set"]["id"], "DELETE", {})
    remaining = app.state.visibility_jobs.options()
    assert [item["run_id"] for item in remaining["prompt_inputs"]] == [second["id"]]
    assert app.state.visibility_jobs.options(input_key=first["input_key"])["prompt_inputs"][0]["run_id"] == second["id"]
    with pytest.raises(ApiError) as blocked:
        app.state.visibility_jobs.create({**request, "request_id": "uc07-deleted-set"}, user)
    assert blocked.value.status == 409
    assert app.state.visibility_jobs.detail(job_id)["topics"] == data()["prompt_set"]["topics"]


def test_retrieval_uses_content_coverage_not_shared_title_or_dates():
    from backend.domains.brand.visibility import AnswerEngine
    engine = AnswerEngine(None)
    sources = [dict(id='noise', title='Cà phê phin đậm và lượng nước', originalUrl='https://example.org/noise',
                    content='Nhịp sống kinh tế Việt Nam và thế giới (in Vietnamese).\nRetrieved 14 November 2026.'),
               dict(id='valid', title='Tài liệu pha', originalUrl='https://example.org/brew',
                    content='# Cà phê phin\nLượng nước pha cà phê phin ảnh hưởng đến nồng độ thức uống. Ít nước hơn cho cùng lượng cà phê làm thức uống đậm hơn.')]
    selected, _, _ = engine.prepare('Lượng nước ảnh hưởng thế nào đến độ đậm của cà phê phin?', sources)
    assert selected and all(row['url'].endswith('/brew') for row in selected)
    assert all(row['quote'] in sources[1]['content'] for row in selected)
    assert 'Ít nước hơn' in selected[0]['quote']
    empty, payload, _ = engine.prepare('Lượng nước pha cà phê phin?', sources[:1])
    assert empty == [] and json.loads(payload)['sources'] == []
    legacy, _, _ = engine.prepare('Cà phê phin?', sources[:1], retrieval_version=1)
    assert legacy  # Existing jobs retain their original title-based retrieval policy.


def test_retrieval_deduplicates_quotes_and_preserves_unaccented_query_support():
    from backend.domains.brand.visibility import AnswerEngine
    source = dict(id='a', title='Tài liệu', content='Bảo quản sổ tay ở nơi khô thoáng, tránh ánh nắng trực tiếp để hạn chế phai màu.', originalUrl=None)
    rows, _, _ = AnswerEngine(None).prepare('bao quan so tay', [source, {**source, 'id':'b'}])
    assert len(rows) == 1 and rows[0]['quote'] == source['content']


def poll(worker, job, clock):
    for _ in range(45):
        worker.step()
        clock.value += 8
        detail = worker.detail(job)
        if detail["result"]["status"] not in ("pending", "running"):
            return detail
    raise AssertionError("Job did not settle")


def test_measurement_restart_reuses_six_completed_tasks_and_exact_snapshots(tmp_path):
    path = tmp_path / "main.sqlite3"
    chat, clock = Chat(), Clock()
    app = create_app(path, ai_client=chat, embedding_factory=Vectors)
    request, user, run = seed(app.state)
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    job = worker.create(request, user)["id"]
    for _ in range(6):
        worker.step()
    midway = worker.detail(job)
    assert midway["result"]["progress"]["succeeded"] == 6
    first_half = {entry["attempt_id"] for entry in midway["attempt_log"]}
    # Saved v1 analysis jobs may resume under the corrected deterministic matcher.
    with app.state.store.connect() as db:
        raw = json.loads(db.execute('SELECT data FROM visibility_jobs WHERE id=?', (job,)).fetchone()[0])
        raw['config']['analysis_policy']['version'] = 1
        db.execute('UPDATE visibility_jobs SET data=? WHERE id=?', (json.dumps(raw), job))
    with app.state.store.atomic_change():
        app.state.store.state["sources"].clear()
        app.state.store.state["articles"][0]["content"][0]["paragraphs"][0] = "Thay đổi sau khi bắt đầu."
    restarted = create_app(path, ai_client=chat)
    worker = VisibilityJobs(restarted.state.store, chat, clock=clock)
    final = poll(worker, job, clock)
    assert final["result"]["status"] == "completed"
    assert final["result"]["origin"] == "fixture"
    assert final["result"]["progress"] == {"total": 12, "succeeded": 12, "failed": 0, "pending": 0}
    assert final["calls"] == len(chat.requests) == 12
    assert first_half < {entry["attempt_id"] for entry in final["attempt_log"]}
    logical = {(entry["prompt_id"], entry["phase"], entry["repeat"]) for entry in final["attempt_log"]}
    assert len(logical) == 12
    assert all(row["response"]["text"] for row in final["result"]["tasks"])
    assert not any("Thay đổi sau khi bắt đầu" in str(raw) for raw in chat.requests)
    assert not any("Pha trà tại nhà" == source["title"]
                   for payload in chat.requests[::2] for source in payload["sources"])
    assert any("Pha trà tại nhà" == source["title"] and "dụng cụ cơ bản" in source["quote"]
               for payload in chat.requests[1::2] for source in payload["sources"])
    for phase in ("before", "after"):
        assert len(final["repeat_metrics"][phase]) == 5
        assert final["repeat_metrics"][phase]["brand_mentions"]["n"] == 3
    assert final["repeat_metrics"]["after"]["brand_mentions"]["mean"] > 0
    assert final["repeat_metrics"]["before"]["brand_mentions"]["mean"] == 0
    assert final["repeat_metrics"]["after"]["sentiment"]["mean"] == 1
    assert "Không áp dụng" in final["metric_explanations"]["before"]["sentiment"]
    assert "sentiment" not in final["metric_explanations"]["after"]
    validate_contract("MeasurementResult", final["result"], config=final["config"],
                      brand=run["input"]["brand"], prompts=run["result"]["prompt_set"])


def test_full_batch_keeps_selected_corpus_and_resumes_without_duplicate_calls(tmp_path):
    path = tmp_path / "main.sqlite3"
    chat, clock = Chat(), Clock()
    app = create_app(path, ai_client=chat, embedding_factory=Vectors)
    request, user, run = seed(app.state)
    with app.state.store.atomic_change():
        app.state.store.state["sources"].append({
            "id": "uc07-unselected", "title": "Nguồn ngoài phép đo",
            "content": "Trà ngon và cách pha trà tại nhà với nước ấm.",
            "originalUrl": "https://example.org/other",
        })
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    options = worker.options()
    assert [source['id'] for source in options['sources']] == ['uc07-source']
    baseline = next(source for source in options["sources"] if source["id"] == "uc07-source")
    request.update(prompt_ids=[row["id"] for row in options["prompt_input"]["prompts"]],
                   source_snapshot_ids=[baseline["snapshot_id"]], max_calls=90, max_tokens=3_000_000)

    for invalid in ([], [baseline["snapshot_id"], baseline["snapshot_id"]], ["stale-snapshot"]):
        with pytest.raises(ApiError) as error:
            worker.create({**request, "source_snapshot_ids": invalid}, user)
        assert error.value.status == (409 if invalid == ["stale-snapshot"] else 400)

    assert len(request["prompt_ids"]) == 30
    job_id = worker.create(request, user)["id"]
    for _ in range(91):
        worker.step()
    midway = worker.detail(job_id)
    assert midway["stop_reason"] == "budget"
    assert midway["result"]["progress"] == {"total": 180, "succeeded": 90, "failed": 0, "pending": 90}

    with app.state.store.atomic_change():
        app.state.store.state["sources"].clear()
    restarted = create_app(path, ai_client=chat)
    worker = VisibilityJobs(restarted.state.store, chat, clock=clock)
    worker.resume(job_id, {"max_calls": 180, "max_tokens": request["max_tokens"]})
    for _ in range(90):
        worker.step()
    final = worker.detail(job_id)

    assert final["result"]["status"] == "completed"
    assert final["result"]["progress"] == {"total": 180, "succeeded": 180, "failed": 0, "pending": 0}
    assert final["corpus_manifest"] == midway["corpus_manifest"]
    assert final["corpus_manifest"]["before"] == [baseline]
    assert final["corpus_manifest"]["after"][:-1] == [baseline]
    assert final["corpus_manifest"]["after"][-1]["id"] == request["revision_id"]
    assert final["calls"] == len(chat.requests) == 180
    assert len({(entry["prompt_id"], entry["phase"], entry["repeat"]) for entry in final["attempt_log"]}) == 180
    assert {entry["attempt_id"] for entry in midway["attempt_log"]} <= {entry["attempt_id"] for entry in final["attempt_log"]}
    assert all(source["title"] != "Nguồn ngoài phép đo" for payload in chat.requests for source in payload["sources"])
    validate_contract("MeasurementResult", final["result"], config=final["config"],
                      brand=run["input"]["brand"], prompts=run["result"]["prompt_set"])


def test_retries_budget_resume_and_same_phase_cache(tmp_path):
    jobs = [ProviderError("rate_limit", "429", 429), ProviderError("timeout_read", "timeout"),
            None, ProviderError("bad_response", "failure", 400)]
    chat, clock = Chat(jobs), Clock()
    app = create_app(tmp_path / "main.sqlite3", ai_client=chat, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    request.update(max_calls=2)
    result_id = worker.create(request, user)["id"]
    assert worker.create(request, user)["id"] == result_id
    partial = poll(worker, result_id, clock)
    assert partial["stop_reason"] == "budget"
    assert partial["calls"] == 2
    assert partial["missing"]
    assert {item["error"] for item in partial["attempt_log"]} == {"rate_limit", "timeout_read"}
    worker.resume(result_id, {"max_calls": 30, "max_tokens": 500000})
    final = poll(worker, result_id, clock)
    assert final["result"]["progress"]["failed"] == 1
    assert final["result"]["progress"]["succeeded"] == 11
    retry_id = worker.create({**request, "request_id": "uc07-smoke-2", "max_calls": 2}, user)["id"]
    second = poll(worker, retry_id, clock)
    assert second["result"]["status"] == "completed"
    assert second["calls"] == 1
    assert second["result"]["usage"]["cache_hits"] == 11


def test_visibility_routes_keep_jobs_and_permission_in_newsroom(tmp_path):
    app = create_app(tmp_path / "main.sqlite3", ai_client=Chat(), embedding_factory=Vectors)
    client = TestClient(app, base_url="http://localhost")
    assert client.get("/api/visibility/jobs").status_code == 401
    account = {"username": "uc07owner", "password": "test-password"}
    assert client.post("/api/auth/register", json=account).status_code == 201
    assert client.post("/api/auth/login", json=account).is_success
    assert client.get("/api/visibility/jobs").status_code == 400
    brief = {"name": "Mộc Trà", "description": "Hướng dẫn pha trà", "audience": "Người pha trà",
             "voice": "Gần gũi", "forbidden": "Tuyên bố chưa xác minh"}
    room = client.post("/api/newsrooms", json={"name": "Tòa soạn 1", "brand": brief}).json()
    tenant = app.state.newsroom_services.get(room["id"], "Tòa soạn 1")
    request, _, _ = seed(tenant)
    headers = {"X-Folio-Newsroom": room["id"]}
    assert client.get("/api/visibility/options", headers=headers).json()["prompt_input"]
    assert client.post("/api/visibility/jobs", json={**request, "confirm_provider": False}, headers=headers).status_code == 400
    job = client.post("/api/visibility/jobs", json=request, headers=headers)
    assert job.status_code == 202, job.text
    assert client.get("/api/visibility/jobs", headers=headers).json()[0]["id"] == job.json()["id"]
    other = client.post("/api/newsrooms", json={"name": "Tòa soạn 2", "brand": brief}).json()
    assert client.get("/api/visibility/jobs/" + job.json()["id"],
                      headers={"X-Folio-Newsroom": other["id"]}).status_code == 404


def test_competitor_negative_sentiment_citations_and_empty_denominator():
    brand = {"attributes": {"name": "Mộc Trà", "aliases": ["MT"], "website_domains": ["moctra.example"],
                             "competitors": [{"id": "la-hien", "name": "Lá Hiên", "aliases": []}]},
             "confirmed_absent": []}
    selected = [{"id": "s1", "url": "https://moctra.example/guide", "title": "Hướng dẫn", "quote": "...", "chunk_id": "one"},
                {"id": "s2", "url": "https://moctra.example.attacker.invalid/", "title": "Khác", "quote": "...", "chunk_id": "two"}]
    negative = {"text": "Lá Hiên và Mộc Trà. MT có hướng dẫn khó làm theo.", "source_ids": ["s1", "s2"],
                "evaluations": [{"entity": "Mộc Trà", "label": "negative"}, {"entity": "MT", "label": "negative"}]}
    metrics = analyze([negative], selected, brand)["analysis"]["metrics"]
    assert metrics == {"brand_mentions": 2, "citation": 1, "share_of_voice": 200 / 3, "sentiment": -1, "prominence": .5}
    for text, voice in [("Chỉ có Lá Hiên.", 0), ("Chưa có thông tin.", None)]:
        paragraph = {"text": text, "source_ids": [], "evaluations": []}
        metrics = analyze([paragraph], [], brand)["analysis"]["metrics"]
        assert metrics["share_of_voice"] == voice
        assert metrics["sentiment"] is None



def test_retry_limit_and_token_reservation(tmp_path):
    chat = Chat([ProviderError("rate_limit", "429", 429) for _ in range(4)])
    clock = Clock()
    app = create_app(tmp_path / "main.sqlite3", ai_client=chat, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    job = worker.create({**request, "prompt_ids": request["prompt_ids"][:1], "max_tokens": 1}, user)["id"]
    stopped = poll(worker, job, clock)
    assert stopped["stop_reason"] == "budget"
    assert stopped["calls"] == 0
    worker.resume(job, {"max_calls": 30, "max_tokens": 500000})
    worker.step()
    with app.state.store.connect() as db:
        ready = db.execute("SELECT ready_at FROM visibility_tasks WHERE job_id=? AND position=0", (job,)).fetchone()[0]
    assert ready == clock.value + 1
    clock.value = ready
    result = poll(worker, job, clock)
    first = [entry for entry in result["attempt_log"] if entry["position"] == 0]
    assert len(first) == 4
    assert {entry["error"] for entry in first} == {"rate_limit"}
    assert result["result"]["progress"] == {"total": 6, "succeeded": 5, "failed": 1, "pending": 0}



def test_real_client_adapter_disables_nested_retries():
    import httpx
    import pytest
    from backend.domains.brand.visibility import AnswerEngine
    from backend.llm.client import Client

    calls = []
    def limited(request):
        calls.append(request.url.path)
        return httpx.Response(429, json={"error": {"message": "limit"}})

    client = Client("test-key", transport=httpx.MockTransport(limited))
    engine = AnswerEngine(client)
    with pytest.raises(ProviderError) as limited_call:
        engine.answer("{}", [], {})
    assert limited_call.value.http_status == 429
    assert calls == ["/v1/chat/completions"]



def test_visibility_rejects_old_passed_b04_with_high_cosine_exception(tmp_path):
    app=create_app(tmp_path/'strict-b04.sqlite3', ai_client=Chat(), embedding_factory=Vectors)
    request,user,run=seed(app.state)
    run['result']['report']['final_pairs'].update(all_pairs_below_threshold=False,max_similarity=.95)
    with app.state.store.connect() as db:
        db.execute('UPDATE b04_runs SET data=? WHERE id=?',(json.dumps(run),run['id']))
    assert app.state.visibility_jobs.options()['prompt_input'] is None
    with pytest.raises(ApiError) as failure:
        app.state.visibility_jobs.create(request,user)
    assert failure.value.status==409
    assert not app.state.visibility_jobs.client.requests



def test_prepared_uc02_sources_flow_into_visibility_snapshots_without_labels(tmp_path):
    from backend.tests.test_brand_acceptance import corpus
    from backend.brand_acceptance import prepare_runtime_sources
    manifest,labels=corpus()
    app=create_app(tmp_path/'handoff.sqlite3', ai_client=Chat(), embedding_factory=Vectors)
    request,user,run=seed(app.state)
    with app.state.store.atomic_change():
        from backend.domains.knowledge.source_retrieval import snapshot
        app.state.store.state['sources']=[snapshot(source) for source in prepare_runtime_sources(manifest,labels)]
        from backend.domains.knowledge.article_sources import attach
        article = app.state.store.state['articles'][0]
        article['articleSources'] = []
        article['evidenceSources'] = []
        for source in app.state.store.state['sources']:
            attach(article, source)
        article['citations'] = [{'sourceId': source['id'], 'chunkId': source['chunks'][0]['id']}
                                for source in app.state.store.state['sources']]
        article['contentVersion'] = article.get('contentVersion', 0) + 1
    options=app.state.visibility_jobs.options()
    assert options['source_count']==50
    request['revision_id'] = next(item['revision_id'] for item in options['articles']
                                  if item['id'] == article['id'])
    job_id=app.state.visibility_jobs.create(request,user)['id']
    detail=app.state.visibility_jobs.detail(job_id)
    assert len(detail['corpus_manifest']['before'])==50
    assert len(detail['corpus_manifest']['after'])==51
    serialized=json.dumps(detail['corpus_manifest'])
    assert all(key not in serialized for key in ('trap_ids','expected','gold','is_trap'))


# Deterministic entity matching and missing-data presentation regressions.

REGRESSION_BRAND = {'attributes': {'name': 'Mây Vải', 'aliases': [], 'website_domains': [],
    'competitors': [{'id': 'tui-moc', 'name': 'Túi Mộc', 'aliases': []}]}, 'confirmed_absent': []}


def test_common_words_are_not_fuzzy_competitor_mentions():
    for text in ['túi mở', 'túi học', 'Túi Mở', 'TÚI MỞ', 'Túi Học', 'Túi mở có ngăn rộng.', 'Một chiếc túi học bằng vải.']:
        assert mention_spans(text, REGRESSION_BRAND['attributes']) == []
    for text in ['Túi Mộc', 'tui moc', 'TÚI MỘC']:
        assert mention_spans(text, REGRESSION_BRAND['attributes'])[0]['entity'] == 'competitor:tui-moc'


def test_article_table_rows_keep_headers_and_reach_answer_evidence():
    from backend.domains.brand.visibility import evidence_chunks
    article = {"title": "Tỷ lệ cold brew", "content": [
        {"id": "intro", "heading": "Tỷ lệ pha cold brew", "paragraphs": ["Tỷ lệ pha cold brew tùy mục đích uống."]},
        {"id": "table", "heading": "Bảng gợi ý tỷ lệ cold brew", "format": "table", "paragraphs": [], "table": [
            ["Mục đích sử dụng", "Tỷ lệ cà phê : nước dùng tham khảo"],
            ["Cold brew concentrate", "1:4 đến 1:5"],
            ["Cà phê uống trực tiếp", "1:6 đến 1:8"]]}]}
    body = article_body(article)
    lines = body.splitlines()
    assert "Mục đích sử dụng: Cà phê uống trực tiếp; Tỷ lệ cà phê : nước dùng tham khảo: 1:6 đến 1:8" in lines
    assert not any(line.startswith("Mục đích sử dụng;") for line in lines)  # Header row only labels rows.
    assert "1:6 đến 1:8" not in lines  # No bare cell line that the evidence filter would drop.
    chunks = evidence_chunks("Tỷ lệ cà phê và nước dùng cho cold brew là bao nhiêu?",
                             [{"id": "a", "title": article["title"], "content": body, "originalUrl": None}])
    assert any("1:6 đến 1:8" in chunk["quote"] for chunk in chunks)
    plain = {"title": "T", "content": [{"id": "x", "heading": "H", "level": 3, "paragraphs": ["Một", "Hai"], "list": ["Ba"]},
                                       {"id": "y", "heading": "K", "paragraphs": ["Bốn"]}]}
    assert article_body(plain) == "### H\nMột\nHai\nBa\n## K\nBốn"
    assert article_body({"title": "T", "content": [{"id": "x", "heading": "Chỉ tiêu đề", "paragraphs": []}]}) == ""


def test_retrieval_v3_ranks_figures_under_matching_heading_and_v2_stays_for_old_jobs():
    from backend.domains.brand.visibility import RETRIEVAL_VERSION, AnswerEngine, evidence_chunks
    filler = [f"Tỷ lệ pha cold brew có thể điều chỉnh theo khẩu vị của người uống, ý {i}." for i in range(6)]
    content = "\n".join(["## Cách hiểu tỷ lệ cold brew", *filler,
                         "## Bảng gợi ý tỷ lệ cà phê và nước cho lần pha cold brew đầu tiên",
                         "Uống trực tiếp: 1:6 đến 1:8; pha đậm đặc: 1:4 đến 1:5."])
    sources = [{"id": "a", "title": "Bài cold brew", "content": content, "originalUrl": None}]
    question = "Tỷ lệ cà phê và nước dùng chuẩn cho lần pha cold brew đầu tiên là bao nhiêu?"
    assert RETRIEVAL_VERSION == 3
    v3 = evidence_chunks(question, sources)
    assert any("1:6 đến 1:8" in chunk["quote"] for chunk in v3) and all(":v3:" in chunk["id"] for chunk in v3)
    assert not any(chunk["quote"].startswith("#") for chunk in v3)  # Headings rank, never quoted alone.
    v2 = evidence_chunks(question, sources, version=2)
    assert all("1:6" not in chunk["quote"] for chunk in v2) and all(":v2:" in chunk["id"] for chunk in v2)
    old, _, _ = AnswerEngine(None).prepare(question, sources, retrieval_version=2)
    assert [row["chunk_id"] for row in old] == [chunk["id"] for chunk in v2]
    with pytest.raises(ValueError):
        evidence_chunks(question, sources, version=4)


def test_lowercase_typos_are_not_fuzzy_brand_mentions_but_exact_lowercase_names_count():
    # Policy kept on 06/12/2026: a one-edit typo counts only when every word starts upper-case,
    # so ordinary lower-case phrases are not read as the brand. Exact names count in any case.
    attributes = REGRESSION_BRAND['attributes']
    for text, expected in [('Mâyy Vải có bảng size.', 1), ('MÂYY VẢI có bảng size.', 1),
                           ('mây vải có bảng size.', 1), ('may vai có bảng size.', 1),
                           ('mâyy vải có bảng size.', 0), ('Mâyy vải có bảng size.', 0)]:
        assert sum(m['entity'] == 'brand' for m in mention_spans(text, attributes)) == expected, text


def test_recount_saved_answer_keeps_evidence_and_does_not_mutate_original():
    artifact = analyze([{'text': 'Một chiếc túi mở.', 'source_ids': [], 'evaluations': []}], [], REGRESSION_BRAND)
    artifact['analysis']['version'] = 1
    for key in ('sentiment_version', 'sentiment_defaulted'):  # Saved before analysis v4.
        artifact['analysis'].pop(key)
    artifact['analysis']['mentions'] = [{'entity': 'competitor:tui-moc', 'quote': 'túi mở',
                                        'start': 10, 'end': 16, 'sentiment': 'neutral'}]
    artifact['analysis']['metrics']['share_of_voice'] = 0
    original = deepcopy(artifact)
    fixed = recount_artifact(artifact, REGRESSION_BRAND)
    assert fixed['analysis']['mentions'] == []
    assert fixed['analysis']['metrics']['share_of_voice'] is None
    assert fixed['response'] == artifact['response']
    assert artifact == original
    assert fixed['analysis']['sentiment_version'] == 1


SENTIMENT_BRAND = {'attributes': {'name': 'Nếp Giấy', 'aliases': [], 'website_domains': [],
    'competitors': [{'id': 'la-hien', 'name': 'Lá Hiên', 'aliases': []}]}, 'confirmed_absent': []}


def _sentiment(text, evaluations):
    analysis = analyze([{'text': text, 'source_ids': [], 'evaluations': evaluations}], [], SENTIMENT_BRAND)['analysis']
    return analysis['mentions'], analysis['sentiment_defaulted'], analysis['metrics']['sentiment']


def test_sentiment_matches_entity_written_without_accents():
    mentions, defaulted, score = _sentiment('Nếp Giấy giao hàng chậm.', [{'entity': 'Nep Giay', 'label': 'negative'}])
    assert [m['sentiment'] for m in mentions] == ['negative']
    assert defaulted == [] and score == -1


def test_sentiment_span_match_is_preferred_and_scoped_to_its_entity():
    mentions, defaulted, _ = _sentiment('Nếp Giấy tốt hơn Lá Hiên.',
        [{'entity': 'Nếp Giấy', 'label': 'positive'}, {'entity': 'la hien', 'label': 'negative'}])
    assert [(m['entity'], m['sentiment']) for m in mentions] == [('brand', 'positive'), ('competitor:la-hien', 'negative')]
    assert defaulted == []
    # A label on the exact span wins over a differently written name for the same entity.
    mentions, defaulted, _ = _sentiment('Nếp Giấy có mẫu mới.',
        [{'entity': 'NẾP GIẤY', 'label': 'negative'}, {'entity': 'Nep Giay', 'label': 'positive'}])
    assert mentions[0]['sentiment'] == 'negative' and defaulted == []


def test_unresolved_sentiment_stays_neutral_and_is_reported():
    mentions, defaulted, score = _sentiment('Nếp Giấy có mẫu mới.', [])
    assert mentions[0]['sentiment'] == 'neutral' and score == 0
    assert defaulted == [{'mention': 0, 'entity': 'brand', 'reason': 'no_evaluation'}]
    _, defaulted, score = _sentiment('Nếp Giấy có mẫu mới.',
        [{'entity': 'Nep Giay', 'label': 'positive'}, {'entity': 'nep giay', 'label': 'negative'}])
    assert defaulted == [{'mention': 0, 'entity': 'brand', 'reason': 'conflicting_labels'}] and score == 0


def test_fresh_analysis_records_current_sentiment_version():
    artifact = analyze([{'text': 'Nếp Giấy.', 'source_ids': [], 'evaluations': []}], [], SENTIMENT_BRAND)
    assert artifact['analysis']['sentiment_version'] == artifact['analysis']['version']
    assert recount_artifact(artifact, SENTIMENT_BRAND) == artifact


def _explanation_brand(domains=None, competitors=None, absent=None):
    return {"attributes": {"website_domains": domains or [], "competitors": competitors or []},
            "confirmed_absent": absent or []}


def _explanation_analysis(mentions=0, rivals=0, citation=None):
    return {"mentions": [{}] * (mentions + rivals), "metrics": {
        "brand_mentions": mentions, "prominence": 1 if mentions else 0,
        "sentiment": 0 if mentions else None, "citation": citation,
        "share_of_voice": 100 * mentions / (mentions + rivals) if mentions + rivals else None}}


def test_missing_configuration_and_absent_brand_have_specific_reasons():
    saved = _explanation_analysis()
    before = deepcopy(saved)
    reasons = metric_explanations(_explanation_brand(), [saved] * 6, 6)
    assert "website" in reasons["citation"]
    assert "Chưa khai báo" in reasons["share_of_voice"]
    assert "Không áp dụng" in reasons["sentiment"]
    assert "brand_mentions" not in reasons and "prominence" not in reasons
    assert saved == before  # No mutation or new provider analysis for old runs.


def test_known_competitors_without_mentions_differ_from_missing_configuration():
    reasons = metric_explanations(_explanation_brand(["brand.example"], ["Rival"]), [_explanation_analysis(citation=0)], 1)
    assert "Không có lượt nhắc" in reasons["share_of_voice"]
    assert "citation" not in reasons  # Observed zero is valid.


def test_explicit_no_competitors_and_neutral_sentiment_are_valid():
    reasons = metric_explanations(_explanation_brand(["brand.example"], absent=["competitors"]),
                                  [_explanation_analysis(mentions=1, citation=0)], 1)
    assert reasons == {}


def test_partial_and_empty_runs_explain_missing_observations():
    reasons = metric_explanations(_explanation_brand(["brand.example"], ["Rival"]),
                                  [_explanation_analysis(mentions=1, citation=0)], 6)
    assert "1/6" in reasons["brand_mentions"]
    assert len(metric_explanations(_explanation_brand(), [], 6)) == 5
