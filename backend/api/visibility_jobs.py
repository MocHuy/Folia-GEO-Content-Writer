"""Newsroom-scoped UC-07 snapshots, call ledger, and resumable batch execution."""
import json
import math
import re
import time
from urllib.parse import urlsplit
from uuid import uuid4

from .errors import ApiError
from ..agent.article_text import blocks
from ..contracts.brand_visibility import ref, validate_contract
from ..contracts.llm_contracts import ProviderError
from ..domains.brand.visibility import (
    ANALYSIS_VERSION, MAX_OUTPUT, PHASES, SYSTEM_HASH, TOP_K, RETRIEVAL_VERSION, AnswerEngine,
    corpus_entry, host, summarize, recount_artifact, metric_explanations,
)
from ..n5_repository import encode, revision_data
from .prompt_dedup import set_meta
from ..runtime import ACTIVE
from ..shared.crypto_utils import digest, now
from ..source_repository import normalized_content_hash

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS visibility_jobs (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, request_id TEXT NOT NULL,
        state TEXT NOT NULL, created_at TEXT NOT NULL, lease_until REAL NOT NULL DEFAULT 0,
        lease TEXT, data TEXT NOT NULL, UNIQUE(owner, request_id))""",
    """CREATE TABLE IF NOT EXISTS visibility_tasks (
        job_id TEXT NOT NULL REFERENCES visibility_jobs(id), position INTEGER NOT NULL,
        state TEXT NOT NULL, ready_at REAL NOT NULL DEFAULT 0, cache_key TEXT NOT NULL,
        data TEXT NOT NULL, PRIMARY KEY(job_id, position))""",
    """CREATE TABLE IF NOT EXISTS visibility_attempts (
        id TEXT PRIMARY KEY, job_id TEXT NOT NULL, position INTEGER NOT NULL,
        started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL,
        reserved INTEGER NOT NULL, charged INTEGER NOT NULL, code TEXT,
        FOREIGN KEY(job_id, position) REFERENCES visibility_tasks(job_id, position))""",
    """CREATE TABLE IF NOT EXISTS visibility_cache (
        key TEXT PRIMARY KEY, attempt_id TEXT NOT NULL, data TEXT NOT NULL)""",
    """CREATE INDEX IF NOT EXISTS visibility_ready ON visibility_jobs(state, lease_until, created_at)""",
    """CREATE INDEX IF NOT EXISTS visibility_attempt_task ON visibility_attempts(job_id, position)""",
)
REPEATS = 3
MAX_RETRIES = 3
MAX_PROMPTS = 100
MAX_CALLS = MAX_PROMPTS * REPEATS * len(PHASES) * (MAX_RETRIES + 1)
MAX_TOKENS = 40_000_000
RETRY_AFTER = 1
REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,80}")


def budgets(body):
    calls, tokens = body.get("max_calls"), body.get("max_tokens")
    if type(calls) is not int or not 1 <= calls <= MAX_CALLS:
        raise ApiError(400, f"Số lời gọi phải từ 1 đến {MAX_CALLS}.")
    if type(tokens) is not int or not 1 <= tokens <= MAX_TOKENS:
        raise ApiError(400, f"Ngân sách token phải từ 1 đến {MAX_TOKENS}.")
    return {"max_calls": calls, "max_tokens": tokens, "max_cost": None, "currency": "USD"}


def url_identity(url):
    domain = host(url)
    if not domain:
        return None
    parsed = urlsplit(url)
    return (domain, parsed.path.rstrip("/"), parsed.query)


def source_manifest(entry):
    url = entry.get("originalUrl")
    return {
        "id": entry["id"], "title": entry["title"], "url": url if host(url) else None,
        "origin": entry["origin"], "snapshot_id": entry.get("source_snapshot"),
        "version": entry.get("source_version"),
    }


def article_body(article):
    """Project a stored article revision into the text indexed for measurement."""
    content = article.get("content")
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    sections, rows = [], {}
    for path, value in blocks(article):
        if not path.startswith("content.") or not isinstance(value, str) or not value.strip():
            continue
        parts = path.split(".")
        if parts[2] == "table":
            # Keep a table row on one line, labelled by its header cells: one cell per line
            # is too short for evidence_chunks, so the figures would never reach the model.
            # The header row is then only repeated labels, so it is not emitted on its own.
            if parts[3] == "0" and len(article["content"][int(parts[1])].get("table") or []) > 1:
                continue
            row = rows.setdefault((parts[1], parts[3]), [])
            if not row:
                sections.append((path, row))
            row.append((int(parts[4]), value.strip()))
        elif parts[2] == "heading":
            # Mark section headings like web snapshots: the evidence filter skips them as
            # stand-alone quotes, and retrieval v3 ranks the paragraphs under them.
            level = article["content"][int(parts[1])].get("level")
            level = level if type(level) is int and 1 <= level <= 6 else 2
            sections.append((path, "#" * level + " " + value.strip()))
        else:
            sections.append((path, value.strip()))
    if not any(not path.endswith(".heading") for path, _ in sections):
        return ""
    return "\n".join(value if isinstance(value, str) else table_row(article, path, value)
                     for path, value in sections)


def table_row(article, path, cells):
    _, section, _, row, _ = path.split(".")
    table = article["content"][int(section)].get("table") or []
    header = table[0] if int(row) > 0 and table else []
    return "; ".join(
        f"{header[k].strip()}: {text}" if k < len(header) and isinstance(header[k], str) and header[k].strip() else text
        for k, text in cells)


def count_usage(value):
    return value if type(value) is int and value > 0 else None


class VisibilityJobs:
    def __init__(self, store, client, *, clock=time.time):
        self.store = store
        self.client = client
        self.engine = AnswerEngine(client)
        self.clock = clock
        self.lease_seconds = max(240, 4 * getattr(client, "read_timeout", 120) + 60)
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for query in SCHEMA:
                db.execute(query)

    def model(self):
        if self.client is None:
            return None
        provider = re.sub(r"[^a-z0-9._-]", "-", self.client.provider_label.lower())
        return {
            "provider": provider, "name": self.client.model,
            "revision": getattr(self.client, "revision", None) or self.client.model,
            "temperature": 0.3, "top_p": 1, "max_output_tokens": MAX_OUTPUT, "seed": None,
        }

    @staticmethod
    def passed_input(db, run_id):
        row = db.execute("SELECT data FROM b04_runs WHERE id=? AND status='passed'", (run_id,)).fetchone()
        if row:
            run = json.loads(row[0])
            key = run.get("output_key")
            if key:
                saved = db.execute("SELECT data FROM b04_inputs WHERE key=?", (key,)).fetchone()
                if saved:
                    source = json.loads(saved[0])
                    pairs = (run.get('result') or {}).get('report', {}).get('final_pairs') or {}
                    maximum = pairs.get('max_similarity')
                    strict_pairs = (pairs.get('all_pairs_below_threshold') is True and
                                    (type(maximum) in (int, float) and math.isfinite(maximum) and maximum < 0.9))
                    if strict_pairs and source["prompt_set"] == (run.get("result") or {}).get("prompt_set"):
                        return run, source
        raise ApiError(409, "Cần tập câu hỏi đã lọc trùng và lưu kết quả B04.")

    def articles(self):
        with self.store.lock:
            return [
                (article, revision_data(article, self.store.state["brand"]))
                for article in self.store.state["articles"]
                if article.get("status") not in ACTIVE and article.get("title") and article_body(article)
            ]

    def base_corpus(self, db, article_revision=None):
        # Brand material is shared; external evidence must be selected by this article.
        from ..domains.knowledge.source_scope import is_brand_material
        selected_ids = set((article_revision or {}).get('sourceIds', []))
        selected_ids.update(s['id'] for s in (article_revision or {}).get('evidenceSources', []))
        selected_snapshots = {s['id']: s['snapshotId'] for s in (article_revision or {}).get('evidenceSources', []) if s.get('snapshotId')}
        if article_revision:
            from ..domains.knowledge.source_management import source_bank
            current = next((a for a in self.store.state['articles'] if a['id'] == article_revision.get('id')), {})
            bank = source_bank(current, self.store.state['sources'])
            for citation in article_revision.get('citations', []):
                source = next((s for s in bank.values() if s['id'] == citation.get('sourceId')
                    and any(c['id'] == citation.get('chunkId') for c in s.get('chunks', []))), None)
                if source:
                    selected_ids.add(source['id'])
                    selected_snapshots[source['id']] = source['snapshotId']
        sources = db.execute("SELECT data FROM sources ORDER BY position")
        entries = {}
        workspace_articles = [json.loads(raw) for (raw,) in db.execute("SELECT data FROM n5_revisions")]
        if article_revision:
            workspace_articles.append(article_revision)
        article_hashes = {normalized_content_hash(body) for article in workspace_articles
                          if (body := article_body(article))}
        article_urls = {url_identity(item["result"].get("url")) for item in self.publication_jobs(db)}
        article_urls.discard(None)
        for (raw,) in sources:
            source = self.store.source_repo.unpack(json.loads(raw))
            if source['id'] not in selected_ids and not is_brand_material(source, self.store.state.get('brand', {})):
                continue
            if source.get("duplicateOf") or not source.get("title") or not (source.get("content") or "").strip():
                continue
            if source['id'] in selected_snapshots:
                snapshot_row = db.execute('SELECT data FROM source_snapshots WHERE id=? AND source_id=?',
                    (selected_snapshots[source['id']], source['id'])).fetchone()
            else:
                snapshot_row = db.execute(
                    "SELECT data FROM source_snapshots WHERE source_id=? ORDER BY version DESC LIMIT 1", (source["id"],),
                ).fetchone()
            if not snapshot_row:
                continue
            saved = self.store.source_repo.get_snapshot(json.loads(snapshot_row[0])['snapshotId'])
            if not saved:
                continue
            from ..domains.knowledge.source_retrieval import requires_reextraction
            if requires_reextraction({**saved, 'origin': source.get('origin')}):
                continue
            if saved["contentHash"] not in article_hashes and url_identity(saved.get("originalUrl")) not in article_urls:
                data = corpus_entry(dict(saved, id=saved["sourceId"]))
                entries[data["id"]] = dict(data, source_snapshot=saved["snapshotId"], source_version=saved["version"],
                                           origin=source.get("origin", "local"))
        return [entries[key] for key in sorted(entries)]

    @staticmethod
    def uses_input(run, input_key, runs):
        visited = set()
        while run and run["id"] not in visited:
            if run["input_key"] == input_key:
                return True
            visited.add(run["id"])
            run = runs.get(run.get("input", {}).get("review_of"))
        return False

    def options(self, input_key=None, profile_id=None, profile_version=None):
        if profile_version is not None and not str(profile_version).isdigit():
            raise ApiError(400, "Phiên bản hồ sơ không hợp lệ.")
        chosen = None
        with self.store.connect() as db:
            if not profile_id and not input_key:
                current = db.execute(
                    "SELECT id,version FROM n5_brand_profiles ORDER BY rowid DESC LIMIT 1"
                ).fetchone()
                if current:
                    profile_id, profile_version = current
            # Offer sources attached to measurable articles as well as shared
            # brand material. create() still enforces the chosen article scope.
            offered = {item['id']: item for item in self.base_corpus(db)}
            for _, revision in self.articles():
                for item in self.base_corpus(db, revision):
                    offered[item['id']] = item
            corpora = list(offered.values())
            runs = {run["id"]: run for (raw,) in db.execute(
                "SELECT data FROM b04_runs ORDER BY rowid DESC"
            ) for run in (json.loads(raw),)}
            # Every passed B04 result of the profile, newest first, one entry per prompt set:
            # the user picks which set to measure. The input_key choice stays the default.
            available, seen, lineage_of = [], set(), {}
            meta = set_meta(db)
            for row in runs.values():
                if row["status"] != "passed":
                    continue
                try:
                    run, source = self.passed_input(db, row["id"])
                except ApiError:
                    continue
                brand, prompts = source["brand"], source["prompt_set"]
                info = meta.get(prompts["id"], {})
                if info.get("deleted"):
                    continue
                if profile_id and (brand["id"] != profile_id or
                                   (profile_version is not None and str(brand["version"]) != str(profile_version))):
                    continue
                entry = {"run_id": run["id"], "name": brand["attributes"]["name"],
                         "brand": ref(brand), "prompt_set": ref(prompts), "topics": prompts["topics"],
                         "label": info.get("name"), "prompts": [{"id": row["id"], "text": row["text"]} for row in prompts["prompts"]]}
                if input_key and chosen is None and self.uses_input(row, input_key, runs):
                    chosen = entry
                # One entry per set the user created: reviewed versions share their root.
                lineage = info.get("root", prompts["id"])
                lineage_of[run["id"]] = lineage
                if lineage not in seen:
                    seen.add(lineage)
                    available.append(entry)
            if chosen is None and not input_key and available:
                chosen = available[0]
            if chosen is not None and all(item["run_id"] != chosen["run_id"] for item in available):
                # The requested run stands for its set, in place of a newer run of that same set.
                same = [i for i, item in enumerate(available) if lineage_of.get(item["run_id"]) == lineage_of.get(chosen["run_id"])]
                if same:
                    available[same[0]] = chosen
                else:
                    available.insert(0, chosen)
        return {"model": self.model(), "prompt_input": chosen, "prompt_inputs": available,
                "sources": [source_manifest(item) for item in corpora],
                "source_count": len(corpora), "sample_source_count": sum(
                    item["origin"] == "self-authored-fixture" for item in corpora),
                "articles": [{"id": article["id"], "title": article["title"],
                              "status": article["status"], "revision_id": version["revisionId"]}
                             for article, version in self.articles()],
                "repeats": REPEATS}

    def create(self, body, user):
        if body.get("confirm_provider") is not True:
            raise ApiError(400, "Cần xác nhận gửi câu hỏi và đoạn nguồn đến model.")
        token, run_id, revision_id = (body.get(key) for key in ("request_id", "run_id", "revision_id"))
        if (not isinstance(token, str) or not REQUEST_ID.fullmatch(token)
                or not isinstance(run_id, str) or not isinstance(revision_id, str)):
            raise ApiError(400, "Thiếu lượt B04, phiên bản bài viết hoặc mã yêu cầu.")
        budget = budgets(body)
        owner = user["username"]
        signature = digest(body, sort_keys=True)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT id,data FROM visibility_jobs WHERE owner=? AND request_id=?",
                               (owner, token)).fetchone()
            if prior:
                if json.loads(prior[1])["request_hash"] != signature:
                    raise ApiError(409, "Mã yêu cầu đã được dùng cho một cấu hình khác.")
                return {"id": prior[0]}
            model = self.model()
            if model is None:
                raise ApiError(503, "Chưa cấu hình model trả lời ở backend.")
            run, source = self.passed_input(db, run_id)
            brand, prompts = source["brand"], source["prompt_set"]
            if set_meta(db).get(prompts["id"], {}).get("deleted"):
                raise ApiError(409, "Bộ câu hỏi này đã bị xóa. Hãy chọn bộ khác.")
            valid_ids = [row["id"] for row in prompts["prompts"]]
            selected = body.get("prompt_ids", valid_ids)
            if (not isinstance(selected, list) or not 1 <= len(selected) <= MAX_PROMPTS
                    or any(not isinstance(key, str) or key not in valid_ids for key in selected)
                    or len(set(selected)) != len(selected)):
                raise ApiError(400, "Hãy chọn các câu hỏi hợp lệ trong kết quả B04.")
            selected = [key for key in valid_ids if key in selected]
            record = db.execute("SELECT data FROM n5_revisions WHERE id=?", (revision_id,)).fetchone()
            if not record:
                raise ApiError(404, "Không tìm thấy phiên bản bài viết trong tòa soạn.")
            article = json.loads(record[0])
            content = article_body(article)
            if not content:
                raise ApiError(409, "Phiên bản bài viết chưa có nội dung để đo.")
            article_url = self.article_url(db, revision_id)
            baseline = self.base_corpus(db, article)
            if not baseline:
                raise ApiError(409, "Chưa có nguồn nền. Hãy chọn nguồn riêng cho bài hoặc thu thập tài liệu thương hiệu.")
            if "source_snapshot_ids" in body:
                requested = body["source_snapshot_ids"]
                if (not isinstance(requested, list) or not requested
                        or any(not isinstance(key, str) or not key for key in requested)
                        or len(set(requested)) != len(requested)):
                    raise ApiError(400, "Hãy chọn ít nhất một phiên bản nguồn hợp lệ cho kho Trước.")
                requested_ids = set(requested)
                baseline = [entry for entry in baseline if entry["source_snapshot"] in requested_ids]
                if len(baseline) != len(requested):
                    raise ApiError(409, "Nguồn đã thay đổi hoặc không thể dùng cho kho Trước. Tải lại cấu hình để chọn nguồn.")
            article_source = {"id": revision_id, "title": article["title"], "content": content,
                              "originalUrl": article_url, "origin": "article_revision"}
            corpus = {"before": baseline, "after": [*baseline, article_source]}
            job_id, stamp = str(uuid4()), now()
            article_ref = {"id": revision_id, "version": max(1, article.get("contentVersion", 1))}
            hashes = {phase: digest(value, sort_keys=True) for phase, value in corpus.items()}
            config = {
                "id": job_id, "version": 1, "schema_version": "1.0.0",
                "brand_profile": ref(brand), "prompt_set": ref(prompts), "prompt_ids": selected,
                "mode": "mini_web_llm_retrieval", "model": model,
                "system_prompt": {"reference": {"id": "visibility-answer", "version": 1}, "content_sha256": SYSTEM_HASH},
                "retrieval": {"implementation": {"id": "bm25", "version": RETRIEVAL_VERSION}, "top_k": TOP_K,
                              "chunker": {"id": "source-snapshot", "version": 1}, "embedding_model": None},
                "corpora": {phase: {
                    "snapshot": {"id": hashes[phase], "version": 1}, "content_sha256": hashes[phase],
                    "index": {"id": "bm25-" + hashes[phase], "version": RETRIEVAL_VERSION},
                    "article_revisions": [article_ref] if phase == "after" else [],
                } for phase in PHASES},
                "repeats": REPEATS, "analysis_policy": {"id": "visibility-analysis", "version": ANALYSIS_VERSION},
                "budget": budget, "retry": {"max_retries": MAX_RETRIES, "backoff_seconds": RETRY_AFTER},
            }
            validate_contract("MeasurementConfig", config, brand=brand, prompts=prompts)
            snapshot_data = {"config": config, "limits": budget, "request_hash": signature, "corpus": corpus,
                             "brand": brand, "prompt_set": prompts, "run_id": run["id"],
                             "article_title": article["title"], "article_revision": revision_id,
                             "stopped_reason": None,
                             "origin": "fixture" if getattr(self.client, "origin", None) == "fixture" else "provider"}
            db.execute("INSERT INTO visibility_jobs (id,owner,request_id,state,created_at,data) VALUES (?,?,?,?,?,?)",
                       (job_id, owner, token, "pending", stamp, encode(snapshot_data)))
            shared_key = digest([model, config["system_prompt"], config["retrieval"], config["analysis_policy"],
                                 brand, prompts, snapshot_data["origin"]], sort_keys=True)
            rows = []
            for repeat in range(1, REPEATS + 1):
                for prompt_id in selected:
                    for phase in PHASES:
                        task = {"prompt_id": prompt_id, "phase": phase, "repeat": repeat}
                        key = digest([shared_key, hashes[phase], task], sort_keys=True)
                        rows.append((job_id, len(rows), "pending", key, encode(task)))
            db.executemany("INSERT INTO visibility_tasks (job_id,position,state,cache_key,data) VALUES (?,?,?,?,?)", rows)
        return {"id": job_id}

    @staticmethod
    def publication_jobs(db):
        for (raw,) in db.execute("SELECT data FROM n5_jobs WHERE kind='wordpress' AND state='succeeded' ORDER BY rowid DESC"):
            item = json.loads(raw)
            if item.get("result"):
                yield item

    def article_url(self, db, revision_id):
        for item in self.publication_jobs(db):
            result = item["result"]
            if item.get("payload", {}).get("revisionId") == revision_id:
                return result["url"] if result.get("status") == "publish" and host(result.get("url")) else None
        return None

    def list_jobs(self):
        with self.store.connect() as db:
            return [{"id": row[0], "status": row[1], "created_at": row[2],
                     "article_title": data["article_title"], "brand_name": data["brand"]["attributes"]["name"],
                     "topics": data["prompt_set"]["topics"]}
                    for row in db.execute("SELECT id,state,created_at,data FROM visibility_jobs ORDER BY created_at DESC,id DESC LIMIT 100")
                    for data in (json.loads(row[3]),)]

    def detail(self, job_id):
        with self.store.connect() as db:
            db.execute("BEGIN")
            job = db.execute("SELECT state,created_at,data FROM visibility_jobs WHERE id=?", (job_id,)).fetchone()
            if not job:
                raise ApiError(404, "Không tìm thấy lần đo trong tòa soạn.")
            status, stamp, raw = job
            data = json.loads(raw)
            rows = [(state, json.loads(task)) for state, task in db.execute(
                "SELECT state,data FROM visibility_tasks WHERE job_id=? ORDER BY position", (job_id,))]
            attempt_rows = list(db.execute(
                "SELECT id,position,status,code,started_at,finished_at,reserved,charged FROM visibility_attempts "
                "WHERE job_id=? ORDER BY started_at,id", (job_id,)))
        logs = [{"attempt_id": row[0], "position": row[1], "status": row[2], "error": row[3],
                 "started_at": row[4], "finished_at": row[5], "reserved_tokens": row[6],
                 "charged_tokens": row[7]} for row in attempt_rows]
        for entry in logs:
            entry.update({k: rows[entry["position"]][1][k] for k in ("prompt_id", "phase", "repeat")})
        config, brand, prompts = (data[key] for key in ("config", "brand", "prompt_set"))
        rows = [(state, dict(item, artifact=recount_artifact(item['artifact'], brand)))
                if item.get('artifact') else (state, item) for state, item in rows]
        total = len(rows)
        tasks, details, missing = [], [], []
        for state, item in rows:
            base = {key: item[key] for key in ("prompt_id", "phase", "repeat")}
            if state not in ("succeeded", "failed"):
                missing.append(base)
                continue
            artifact, cached = item.get("artifact"), item.get("cache_attempt")
            task = dict(base, status=state, attempts=max(1, item.get("attempts", 0)),
                        response=artifact["response"] if artifact else None,
                        analysis_reference=digest(artifact['analysis'], sort_keys=True) if artifact else item.get("analysis_reference"),
                        usage=item["usage"], errors=item.get("errors", []))
            tasks.append(task)
            details.append(dict(base, analysis=artifact["analysis"] if artifact else None, cache_attempt=cached))
        terminal_artifacts = [(item, item.get("artifact")) for _, item in rows]
        metrics, repeat_metrics, deltas, matched_voice = summarize(terminal_artifacts, config["prompt_ids"], config["repeats"])
        usage = {"currency": "USD"}
        for key in ("provider_calls", "cache_hits", "input_tokens", "output_tokens", "cost"):
            parts = [task["usage"][key] for task in tasks]
            usage[key] = None if None in parts else sum(parts)
        stopped = data["stopped_reason"]
        result = {"id": job_id, "version": 1, "schema_version": "1.0.0",
                  "config": ref(config), "created_at": stamp, "status": status,
                  "origin": data["origin"],
                  "progress": {"total": total, "succeeded": sum(t["status"] == "succeeded" for t in tasks),
                               "failed": sum(t["status"] == "failed" for t in tasks), "pending": len(missing)},
                  "tasks": tasks, "metrics": metrics, "usage": usage, "errors": []}
        return {"config": config, "result": result, "details": details, "missing": missing,
                "analysis_revision": ANALYSIS_VERSION,
                "metric_explanations": {phase: metric_explanations(
                    brand, [entry["analysis"] for entry in details
                            if entry["phase"] == phase and entry["analysis"]],
                    len(config["prompt_ids"]) * config["repeats"]) for phase in PHASES},
                "attempt_log": logs, "repeat_metrics": repeat_metrics, "delta_metrics": deltas,
                "matched_share_of_voice": matched_voice, "stop_reason": stopped, "limits": data["limits"],
                "calls": len(logs), "charged_tokens": sum(item["charged_tokens"] for item in logs),
                "article_title": data["article_title"], "brand_name": brand["attributes"]["name"],
                "corpus_manifest": {phase: [source_manifest(item) for item in data["corpus"][phase]] for phase in PHASES},
                "source_count": len(data["corpus"]["before"]),
                "sample_source_count": sum(item["origin"] == "self-authored-fixture" for item in data["corpus"]["before"]),
                "questions": {row["id"]: row["text"] for row in prompts["prompts"]},
                "topics": prompts["topics"]}

    def resume(self, job_id, body):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state,data FROM visibility_jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise ApiError(404, "Không tìm thấy lần đo trong tòa soạn.")
            state, raw = row
            if state in ("running", "pending"):
                return {"id": job_id}
            data = json.loads(raw)
            if state != "partial" or data["stopped_reason"] not in ("budget", "model_changed"):
                raise ApiError(409, "Lần đo này đã xử lý hết các tác vụ.")
            if not self.configuration_current(data):
                raise ApiError(409, "Cấu hình lại model ban đầu để chạy tiếp.")
            if data["stopped_reason"] == "budget":
                limits = budgets(body)
                existing = data["limits"]
                if (any(limits[key] < existing[key] for key in ("max_calls", "max_tokens"))
                        or limits == existing):
                    raise ApiError(400, "Tăng ít nhất một giới hạn và giữ nguyên hoặc tăng giới hạn còn lại.")
                data["limits"] = limits
            data["stopped_reason"] = None
            db.execute("UPDATE visibility_jobs SET state='running',data=? WHERE id=?", (encode(data), job_id))
        return {"id": job_id}

    def configuration_current(self, data):
        config = data["config"]
        current_origin = "fixture" if getattr(self.client, "origin", None) == "fixture" else "provider"
        return (current_origin == data["origin"] and self.model() == config["model"] and SYSTEM_HASH == config["system_prompt"]["content_sha256"]
                and config["analysis_policy"]["version"] in range(1, ANALYSIS_VERSION + 1))

    def step(self):
        """Process at most one call; lease + short transactions fence late responses."""
        timestamp = self.clock()
        lease = str(uuid4())
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT j.id,j.data,t.position,t.cache_key,t.data FROM visibility_jobs j "
                "JOIN visibility_tasks t ON t.job_id=j.id WHERE j.state IN ('pending','running') "
                "AND j.lease_until<=? AND t.state='pending' AND t.ready_at<=? "
                "AND NOT EXISTS (SELECT 1 FROM visibility_jobs active WHERE active.lease_until>?) "
                "ORDER BY j.created_at,j.id,t.position LIMIT 1", (timestamp, timestamp, timestamp),
            ).fetchone()
            if not row:
                return
            job_id, raw, position, cache_key, task_raw = row
            data, task = json.loads(raw), json.loads(task_raw)
            db.execute("UPDATE visibility_attempts SET status='interrupted',code='worker_interrupted',finished_at=? "
                       "WHERE job_id=? AND status='in_flight'", (now(), job_id))
            cache = db.execute("SELECT attempt_id,data FROM visibility_cache WHERE key=?", (cache_key,)).fetchone()
            if cache:
                self.finish_task(db, job_id, position, task, artifact=json.loads(cache[1]), cache_attempt=cache[0])
                self.release(db, job_id, data)
                return
            if not self.configuration_current(data):
                self.release(db, job_id, data, "model_changed")
                return
            if task.get("attempts", 0) >= 1 + MAX_RETRIES:
                self.finish_task(db, job_id, position, task, code="interrupted_retry_limit")
                self.release(db, job_id, data)
                return
            db.execute("UPDATE visibility_jobs SET state='running',lease=?,lease_until=? WHERE id=?",
                       (lease, timestamp + self.lease_seconds, job_id))
        provider_id = str(uuid4())
        usage, artifact, code, retryable = {}, None, None, False
        try:
            question = next(row["text"] for row in data["prompt_set"]["prompts"] if row["id"] == task["prompt_id"])
            chunks, user, reservation = self.engine.prepare(question, data["corpus"][task["phase"]],
                retrieval_version=data['config']['retrieval']['implementation']['version'])
        except Exception:
            code = "retrieval_failed"
        if code is None:
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if not self.owns(db, job_id, lease):
                    return
                calls, charged = db.execute(
                    "SELECT COUNT(*),COALESCE(SUM(charged),0) FROM visibility_attempts WHERE job_id=?", (job_id,),
                ).fetchone()
                if calls >= data["limits"]["max_calls"] or charged + reservation > data["limits"]["max_tokens"]:
                    self.release(db, job_id, data, "budget")
                    return
                task["attempts"] = task.get("attempts", 0) + 1
                db.execute("UPDATE visibility_tasks SET data=? WHERE job_id=? AND position=?",
                           (encode(task), job_id, position))
                db.execute("INSERT INTO visibility_attempts (id,job_id,position,started_at,status,reserved,charged) "
                           "VALUES (?,?,?,?,?,?,?)", (provider_id, job_id, position, now(), "in_flight", reservation, reservation))
            try:
                artifact, usage = self.engine.answer(user, chunks, data["brand"])
            except ProviderError as error:
                code = error.code
                retryable = error.http_status == 429 or error.code.startswith("timeout")
            except Exception:
                code = "provider_failed"
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self.owns(db, job_id, lease):
                return
            if code != "retrieval_failed":
                charge = count_usage(usage.get("totalTokens")) or reservation
                db.execute("UPDATE visibility_attempts SET status=?,code=?,charged=?,finished_at=? WHERE id=?",
                           ("failed" if code else "succeeded", code, charge, now(), provider_id))
            if retryable and task["attempts"] <= MAX_RETRIES:
                db.execute("UPDATE visibility_tasks SET ready_at=? WHERE job_id=? AND position=?",
                           (self.clock() + RETRY_AFTER * (2 ** (task["attempts"] - 1)), job_id, position))
            else:
                if artifact:
                    db.execute("INSERT INTO visibility_cache (key,attempt_id,data) VALUES (?,?,?) ON CONFLICT DO NOTHING",
                               (cache_key, provider_id, encode(artifact)))
                self.finish_task(db, job_id, position, task, artifact=artifact, code=code, usage=usage)
            self.release(db, job_id, data)

    @staticmethod
    def owns(db, job_id, lease):
        return bool(db.execute("SELECT 1 FROM visibility_jobs WHERE id=? AND lease=?", (job_id, lease)).fetchone())

    @staticmethod
    def finish_task(db, job_id, position, task, *, artifact=None, code=None, usage=None, cache_attempt=None):
        logs = [row[0] for row in db.execute(
            "SELECT status FROM visibility_attempts WHERE job_id=? AND position=?", (job_id, position))]
        usage = usage or {}
        task["usage"] = {
            "provider_calls": len(logs), "cache_hits": int(cache_attempt is not None), "currency": "USD",
            "input_tokens": 0 if not logs else count_usage(usage.get("inputTokens")) if logs == ["succeeded"] else None,
            "output_tokens": 0 if not logs else count_usage(usage.get("outputTokens")) if logs == ["succeeded"] else None,
            "cost": None,
        }
        if artifact:
            task["artifact"] = artifact
            task["analysis_reference"] = digest(artifact["analysis"], sort_keys=True)
            task["cache_attempt"] = cache_attempt
        else:
            stage = "retrieval" if code == "retrieval_failed" else "provider"
            task["errors"] = [{"code": code or "provider_failed", "stage": stage,
                               "message": "Không lấy được câu trả lời cho tác vụ này.", "retryable": False}]
        db.execute("UPDATE visibility_tasks SET state=?,data=? WHERE job_id=? AND position=?",
                   ("succeeded" if artifact else "failed", encode(task), job_id, position))

    @staticmethod
    def release(db, job_id, data, reason=None):
        counts = dict(db.execute("SELECT state,COUNT(*) FROM visibility_tasks WHERE job_id=? GROUP BY state", (job_id,)))
        if reason:
            state = "partial"
        elif counts.get("pending"):
            state = "running"
        elif counts.get("failed"):
            state = "partial" if counts.get("succeeded") else "failed"
            reason = "task_errors"
        else:
            state = "completed"
        data["stopped_reason"] = reason
        db.execute("UPDATE visibility_jobs SET state=?,lease=NULL,lease_until=0,data=? WHERE id=?",
                   (state, encode(data), job_id))
