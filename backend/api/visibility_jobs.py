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
    ANALYSIS_VERSION, MAX_OUTPUT, PHASES, SYSTEM_VERSION, TOP_K, RETRIEVAL_VERSION, RETRIEVAL_VERSIONS, AnswerEngine,
    corpus_entry, host, summarize, recount_artifact, article_use, metric_explanations, one_model, single_call, system_hash,
)
from ..domains.brand import visibility_analysis as agent
from ..domains.brand.brand_names import same_brand
from ..domains.brand.prompt_generation import brand_entities
from ..domains.brand.visibility_report import grouped, signals
from .visibility_reports import SCHEMA as REPORT_SCHEMA, VisibilityReports
from ..domains.brand.mini_web import geo_experiment_corpus, is_hientra_newsroom, mini_web_corpus, simulated_article_url
from backend.storage.publication_repository import encode, revision_data
from .prompt_dedup import set_meta
from backend.core.runtime import ACTIVE
from ..shared.crypto_utils import digest, now
from ..shared.heartbeat import Heartbeat
from backend.domains.knowledge.source_repository import normalized_content_hash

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
    # Large shared corpora are stored once by content hash; jobs keep page metadata only.
    """CREATE TABLE IF NOT EXISTS visibility_corpora (
        key TEXT PRIMARY KEY, data TEXT NOT NULL)""",
    # What each call was for, its tokens and what the verifier said. Older calls have no row.
    """CREATE TABLE IF NOT EXISTS visibility_traces (
        attempt_id TEXT PRIMARY KEY REFERENCES visibility_attempts(id), data TEXT NOT NULL)""",
    # Runs taken out of the newsroom's list. The run itself stays and can be listed again.
    """CREATE TABLE IF NOT EXISTS visibility_hidden (
        job_id TEXT PRIMARY KEY REFERENCES visibility_jobs(id), hidden_at TEXT NOT NULL)""",
    """CREATE INDEX IF NOT EXISTS visibility_ready ON visibility_jobs(state, lease_until, created_at)""",
    """CREATE INDEX IF NOT EXISTS visibility_attempt_task ON visibility_attempts(job_id, position)""",
)
REPEATS = 3
MAX_RETRIES = 3
# A live call renews its lease, so a killed worker blocks the queue for this long at most.
LEASE_SECONDS = 90
HEARTBEAT_SECONDS = 20
MAX_PROMPTS = 100
# One answer plus, with the analysis agent, a first analysis and its repairs.
MAX_CALLS = MAX_PROMPTS * REPEATS * len(PHASES) * (MAX_RETRIES + 1) * (2 + agent.MAX_REPAIRS)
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
        **({"simulated_url": True} if entry.get("simulated_url") else {}),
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
    # Readers see the opening paragraph above the first heading, so it is measured too.
    excerpt = article.get("excerpt")
    opening = [excerpt.strip()] if isinstance(excerpt, str) and excerpt.strip() else []
    return "\n".join(opening + [value if isinstance(value, str) else table_row(article, path, value)
                                for path, value in sections])


def table_row(article, path, cells):
    _, section, _, row, _ = path.split(".")
    table = article["content"][int(section)].get("table") or []
    header = table[0] if int(row) > 0 and table else []
    return "; ".join(
        f"{header[k].strip()}: {text}" if k < len(header) and isinstance(header[k], str) and header[k].strip() else text
        for k, text in cells)


def task_cost(price, usage):
    """USD for one task, or None when a call did not report its tokens. Prices are per million tokens."""
    if usage["input_tokens"] is None or usage["output_tokens"] is None:
        return None
    return (usage["input_tokens"] * price["input"] + usage["output_tokens"] * price["output"]) / 1_000_000


def count_usage(value):
    return value if type(value) is int and value > 0 else None


def article_verification_stats(article, *, published_url=None):
    """Word count and verification support metrics for controlled-experiment comparisons."""
    body = article_body(article)
    word_count = len(re.findall(r"\S+", body)) if body else 0
    verification = article.get("verification") if isinstance(article, dict) else None
    claims = verification.get("claims") if isinstance(verification, dict) and isinstance(verification.get("claims"), list) else []
    total_claims = len(claims)
    supported_claims = sum(1 for item in claims if isinstance(item, dict) and item.get("verdict") == "supported")
    accepted_claims = sum(1 for item in claims if isinstance(item, dict) and item.get("verdict") == "accepted")
    contradicted_claims = sum(1 for item in claims if isinstance(item, dict) and item.get("verdict") == "contradicted")
    evidence_rate = round(100.0 * supported_claims / total_claims, 1) if total_claims else None
    acceptable_rate = round(100.0 * (supported_claims + accepted_claims) / total_claims, 1) if total_claims else None
    return {
        "word_count": word_count,
        "total_claims": total_claims,
        "supported_claims": supported_claims,
        "accepted_claims": accepted_claims,
        "contradicted_claims": contradicted_claims,
        "evidence_rate": evidence_rate,
        "acceptable_rate": acceptable_rate,
        "published_url": published_url,
    }


def _parse_iso_seconds(start, finish):
    if not start or not finish:
        return None
    try:
        from datetime import datetime
        t0 = datetime.fromisoformat(str(start).replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(str(finish).replace("Z", "+00:00"))
        delta = (t1 - t0).total_seconds()
        return delta if delta >= 0 else None
    except Exception:
        return None


class VisibilityJobs:
    has_traces = True  # False only for the read-only admin reader on a store not opened since traces exist.

    def __init__(self, store, client, *, clock=time.time):
        self.store = store
        self.client = client = one_model(client)
        self.engine = AnswerEngine(client)
        self.clock = clock
        self.reports = VisibilityReports(self)
        self.lease_seconds, self.heartbeat_seconds = LEASE_SECONDS, HEARTBEAT_SECONDS
        # No call may keep its lease longer than this, however long its thread stays alive.
        self.longest_call = max(240, 4 * getattr(client, "read_timeout", 120) + 60)
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for query in (*SCHEMA, *REPORT_SCHEMA):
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

    def newsroom_wp_url(self):
        try:
            with self.store.connect() as wp_db:
                row = wp_db.execute("SELECT site_json FROM wordpress_connection LIMIT 1").fetchone()
            if row and row[0]:
                payload = json.loads(row[0]) if isinstance(row[0], str) else row[0]
                if isinstance(payload, dict):
                    return payload.get("url") or payload.get("siteUrl") or payload.get("site_url")
        except Exception:
            return None
        return None

    def published_map(self, db):
        """Latest published WordPress URL per revision_id (newest first)."""
        by_rev = {}
        for item in self.publication_jobs(db):
            result = item.get("result") or {}
            if result.get("status") != "publish" or not host(result.get("url")):
                continue
            rev_id = (item.get("payload") or {}).get("revisionId")
            if rev_id and rev_id not in by_rev:
                by_rev[rev_id] = {
                    "url": result["url"],
                    "published_at": result.get("updatedAt") or item.get("completedAt") or item.get("updatedAt"),
                    "article_id": (item.get("payload") or {}).get("articleId"),
                }
        return by_rev

    def measurable_articles(self, db):
        """Current measurable articles plus any published revisions stored in n5_revisions."""
        pub_by_rev = self.published_map(db)
        current_pairs = self.articles()
        current_by_id = {article["id"]: article for article, _ in current_pairs}
        items = []
        seen_revs = set()

        # First include published WordPress revisions so users can always measure published posts directly.
        for rev_id, pub_info in pub_by_rev.items():
            row = db.execute("SELECT article_id, data FROM n5_revisions WHERE id=?", (rev_id,)).fetchone()
            if not row:
                continue
            art_id, raw = row
            rev = json.loads(raw) if isinstance(raw, str) else raw
            if not rev.get("title") or not article_body(rev):
                continue
            live_article = current_by_id.get(art_id)
            stats_source = live_article if (live_article and revision_data(live_article, self.store.state["brand"])["revisionId"] == rev_id) else rev
            stats = article_verification_stats(stats_source, published_url=pub_info["url"])
            items.append({
                "id": art_id,
                "title": rev["title"],
                "status": "published",
                "revision_id": rev_id,
                "published": True,
                "published_url": pub_info["url"],
                "published_at": pub_info.get("published_at"),
                "word_count": stats["word_count"],
                "evidence_rate": stats["evidence_rate"],
                "supported_claims": stats["supported_claims"],
                "total_claims": stats["total_claims"],
            })
            seen_revs.add(rev_id)

        # Then include current non-active workspace articles (marking status=='published' as published too).
        for article, version in current_pairs:
            rev_id = version["revisionId"]
            if rev_id in seen_revs:
                continue
            pub_info = pub_by_rev.get(rev_id)
            is_pub = bool(pub_info) or article.get("status") == "published"
            pub_url = pub_info["url"] if pub_info else None
            stats = article_verification_stats(article, published_url=pub_url)
            items.append({
                "id": article["id"],
                "title": article["title"],
                "status": article["status"],
                "revision_id": rev_id,
                "published": is_pub,
                "published_url": pub_url,
                "published_at": pub_info.get("published_at") if pub_info else article.get("publishedAt"),
                "word_count": stats["word_count"],
                "evidence_rate": stats["evidence_rate"],
                "supported_claims": stats["supported_claims"],
                "total_claims": stats["total_claims"],
            })
            seen_revs.add(rev_id)

        # Keep published items at the top while preserving order within each group.
        return [item for item in items if item["published"]] + [item for item in items if not item["published"]]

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
            articles_list = self.measurable_articles(db)
        wp_url = self.newsroom_wp_url()
        mini_web = mini_web_corpus()
        is_hientra = is_hientra_newsroom(self.store.state.get("brand"), wp_url=wp_url)
        geo = geo_experiment_corpus() if is_hientra else []
        return {"model": self.model(), "prompt_input": chosen, "prompt_inputs": available,
                "sources": [source_manifest(item) for item in corpora],
                "source_count": len(corpora), "sample_source_count": sum(
                    item["origin"] == "self-authored-fixture" for item in corpora),
                "articles": articles_list,
                "is_hientra": is_hientra,
                "mini_web": {"source_count": len(mini_web), "web_count": sum(
                    item["origin"] == "mini_web" for item in mini_web)} if mini_web else None,
                "mini_web_geo": {"source_count": len(geo), "site_count": len({
                    item.get("site") for item in geo if item.get("site")})} if geo else None,
                "repeats": REPEATS}

    def create(self, body, user):
        if body.get("confirm_provider") is not True:
            raise ApiError(400, "Cần xác nhận gửi câu hỏi và đoạn nguồn đến model.")
        token, run_id, revision_id = (body.get(key) for key in ("request_id", "run_id", "revision_id"))
        if (not isinstance(token, str) or not REQUEST_ID.fullmatch(token)
                or not isinstance(run_id, str) or not isinstance(revision_id, str)):
            raise ApiError(400, "Thiếu lượt B04, phiên bản bài viết hoặc mã yêu cầu.")
        budget = budgets(body)
        if body.get("analysis") not in (None, "agent"):
            raise ApiError(400, "Cách phân tích không hợp lệ.")
        use_agent = body.get("analysis") == "agent"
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
                live_match = next(
                    (a for a, v in self.articles() if v["revisionId"] == revision_id),
                    None,
                )
                if live_match:
                    self.store.n5.capture(db, live_match, self.store.state["brand"])
                    record = db.execute("SELECT data FROM n5_revisions WHERE id=?", (revision_id,)).fetchone()
            if not record:
                raise ApiError(404, "Không tìm thấy phiên bản bài viết trong tòa soạn.")
            article = json.loads(record[0])
            # The After corpus gets this article, so its brand must be the one the questions ask about.
            # Revisions saved without a brand are not checked.
            named = article.get("brand") or {}
            if named.get("name") and not same_brand(named, brand_entities(brand)):
                raise ApiError(409, f"Bài viết thuộc thương hiệu {named['name']}, còn bộ câu hỏi viết cho {brand['attributes']['name']}. Hãy chọn bài và bộ câu hỏi của cùng một thương hiệu.")
            content = article_body(article)
            if not content:
                raise ApiError(409, "Phiên bản bài viết chưa có nội dung để đo.")
            article_url = self.article_url(db, revision_id)
            corpus_kind = body.get("corpus") or "newsroom"
            if corpus_kind not in ("newsroom", "mini_web", "mini_web_geo") or (corpus_kind != "newsroom" and "source_snapshot_ids" in body):
                raise ApiError(400, "Kho nguồn không hợp lệ. Mini-web luôn được dùng trọn bộ.")
            use_frozen = corpus_kind in ("mini_web", "mini_web_geo")
            if corpus_kind == "mini_web_geo":
                baseline = geo_experiment_corpus()
            elif corpus_kind == "mini_web":
                baseline = mini_web_corpus()
            else:
                baseline = self.base_corpus(db, article)
            if use_frozen and not baseline:
                raise ApiError(409, "Chưa có gói mini-web trong dự án.")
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
            if use_frozen and not article_url and (simulated := simulated_article_url(brand, article["title"])):
                article_source.update(originalUrl=simulated, simulated_url=True)
            corpus = {"before": baseline, "after": [*baseline, article_source]}
            job_id, stamp = str(uuid4()), now()
            article_ref = {"id": revision_id, "version": max(1, article.get("contentVersion", 1))}
            hashes = {phase: digest(value, sort_keys=True) for phase, value in corpus.items()}
            config = {
                "id": job_id, "version": 1, "schema_version": "1.0.0",
                "brand_profile": ref(brand), "prompt_set": ref(prompts), "prompt_ids": selected,
                "mode": "mini_web_llm_retrieval", "model": model,
                "system_prompt": {"reference": {"id": "visibility-answer", "version": SYSTEM_VERSION}, "content_sha256": system_hash()},
                "retrieval": {"implementation": {"id": "bm25", "version": RETRIEVAL_VERSION}, "top_k": TOP_K,
                              "chunker": {"id": "source-snapshot", "version": 1}, "embedding_model": None},
                "corpora": {phase: {
                    "snapshot": {"id": hashes[phase], "version": 1}, "content_sha256": hashes[phase],
                    "index": {"id": "bm25-" + hashes[phase], "version": RETRIEVAL_VERSION},
                    "article_revisions": [article_ref] if phase == "after" else [],
                } for phase in PHASES},
                "repeats": REPEATS, "analysis_policy": dict(agent.AGENT) if use_agent else {"id": "visibility-analysis", "version": ANALYSIS_VERSION},
                "budget": budget, "retry": {"max_retries": MAX_RETRIES, "backoff_seconds": RETRY_AFTER},
            }
            validate_contract("MeasurementConfig", config, brand=brand, prompts=prompts)
            stored = {"corpus": corpus}
            if use_frozen:
                db.execute("INSERT INTO visibility_corpora (key,data) VALUES (?,?) ON CONFLICT DO NOTHING",
                           (hashes["before"], encode({entry["id"]: entry["content"] for entry in baseline})))
                light = [{key: value for key, value in entry.items() if key != "content"} for entry in baseline]
                stored = {"corpus": {"before": light, "after": [*light, article_source]},
                          "corpus_key": hashes["before"], "corpus_kind": corpus_kind}
            live_article = next((a for a in self.store.state.get("articles", []) if a.get("id") == article.get("id")), None)
            stats_target = live_article if (live_article and revision_data(live_article, self.store.state["brand"])["revisionId"] == revision_id) else article
            article_stats = article_verification_stats(stats_target, published_url=article_url)
            snapshot_data = {"config": config, "limits": budget, "request_hash": signature, **stored,
                             "brand": brand, "prompt_set": prompts, "run_id": run["id"],
                             "article_title": article["title"], "article_revision": revision_id,
                             "article_stats": article_stats,
                             "stopped_reason": None,
                             **({"agent_sha256": agent.AGENT_HASH} if use_agent else {}),
                             "origin": "fixture" if getattr(self.client, "origin", None) == "fixture" else "provider"}
            db.execute("INSERT INTO visibility_jobs (id,owner,request_id,state,created_at,data) VALUES (?,?,?,?,?,?)",
                       (job_id, owner, token, "pending", stamp, encode(snapshot_data)))
            # Answers do not depend on who analyses or counts them, so this part of the key stays fixed;
            # a cached answer is recounted when it is read, and analyses have their own cache key.
            answer_policy = {"id": "visibility-analysis", "version": 4}
            shared_key = digest([model, config["system_prompt"], config["retrieval"], answer_policy,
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
    def phase_corpus(db, data, phase):
        """Full entries for one phase; mini-web page texts come from the shared store."""
        entries = data["corpus"][phase]
        if not data.get("corpus_key"):
            return entries
        texts = json.loads(db.execute("SELECT data FROM visibility_corpora WHERE key=?", (data["corpus_key"],)).fetchone()[0])
        return [entry if "content" in entry else dict(entry, content=texts[entry["id"]]) for entry in entries]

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
            hidden = {row[0] for row in db.execute("SELECT job_id FROM visibility_hidden")}
            return [{"id": row[0], "status": row[1], "created_at": row[2], "hidden": row[0] in hidden,
                     "article_title": data["article_title"], "brand_name": data["brand"]["attributes"]["name"],
                     "topics": data["prompt_set"]["topics"],
                     "question_count": len(data["config"]["prompt_ids"]), "corpus_kind": data.get("corpus_kind", "newsroom"),
                     "published_url": (data.get("article_stats") or {}).get("published_url")}
                    for row in db.execute("SELECT id,state,created_at,data FROM visibility_jobs ORDER BY created_at DESC,id DESC LIMIT 100")
                    for data in (json.loads(row[3]),)]

    def set_hidden(self, job_id, body):
        if type(body.get("hidden")) is not bool:
            raise ApiError(400, "Chọn ẩn hoặc hiện lần đo.")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM visibility_jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise ApiError(404, "Không tìm thấy lần đo trong tòa soạn.")
            if body["hidden"] and row[0] in ("running", "pending"):
                raise ApiError(409, "Lần đo đang chạy. Chờ xong rồi ẩn.")
            db.execute("DELETE FROM visibility_hidden WHERE job_id=?", (job_id,))
            if body["hidden"]:
                db.execute("INSERT INTO visibility_hidden(job_id,hidden_at) VALUES(?,?)", (job_id, now()))
        return {"id": job_id, "hidden": body["hidden"]}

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
            retry = self.retry_counts(db, job_id) if status not in ("pending", "running") and self.configuration_current(data) else None
            trace, join = ("t.data", "LEFT JOIN visibility_traces t ON t.attempt_id=a.id ") if self.has_traces else ("NULL", "")
            attempt_rows = list(db.execute(
                f"SELECT a.id,a.position,a.status,a.code,a.started_at,a.finished_at,a.reserved,a.charged,{trace} "
                f"FROM visibility_attempts a {join}"
                "WHERE a.job_id=? ORDER BY a.started_at,a.id", (job_id,)))
        logs = [{"attempt_id": row[0], "position": row[1], "status": row[2], "error": row[3],
                 "started_at": row[4], "finished_at": row[5], "reserved_tokens": row[6],
                 "charged_tokens": row[7], "stage": "answer", **json.loads(row[8] or "{}")} for row in attempt_rows]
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
        pricing = self.pricing(config, tasks)
        if pricing:
            for task in tasks:
                task["usage"] = dict(task["usage"], cost=task_cost(pricing, task["usage"]))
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
        out = {"config": config, "result": result, "details": details, "missing": missing,
                "analysis_revision": ANALYSIS_VERSION,
                "metric_explanations": {phase: metric_explanations(
                    brand, [entry["analysis"] for entry in details
                            if entry["phase"] == phase and entry["analysis"]],
                    len(config["prompt_ids"]) * config["repeats"]) for phase in PHASES},
                "analysis_agent": self.agent_summary(data, details),
                "pricing": pricing,
                "question_groups": grouped(
                    {row["id"]: row["text"] for row in prompts["prompts"] if row["id"] in config["prompt_ids"]}, details, brand["attributes"],
                    next((item["content"] for item in data["corpus"]["after"] if item["origin"] == "article_revision"), "")),
                "attempt_log": logs, "repeat_metrics": repeat_metrics, "delta_metrics": deltas,
                "matched_share_of_voice": matched_voice, "stop_reason": stopped, "resumed_at": data.get("resumed_at"), "limits": data["limits"],
                "article_use": article_use(
                    terminal_artifacts,
                    next((item for item in data["corpus"]["after"] if item["origin"] == "article_revision"), None),
                    config["prompt_ids"], config["repeats"]),
                "retry": retry if retry and any(retry.values()) else None,
                "calls": len(logs), "charged_tokens": sum(item["charged_tokens"] for item in logs),
                "article_title": data["article_title"], "brand_name": brand["attributes"]["name"],
                "corpus_manifest": {phase: [source_manifest(item) for item in data["corpus"][phase]] for phase in PHASES},
                "source_count": len(data["corpus"]["before"]),
                "corpus_kind": data.get("corpus_kind", "newsroom"),
                "sample_source_count": sum(item["origin"] in ("self-authored-fixture", "synthetic") for item in data["corpus"]["before"]),
                "article_stats": data.get("article_stats"),
                "brand_mention_rate": {
                    phase: (round(100.0 * sum(1 for item in phase_items if item["analysis"]["mentions"] and any(m.get("entity") == "brand" for m in item["analysis"]["mentions"])) / len(phase_items), 1)
                            if phase_items else None)
                    for phase in PHASES
                    for phase_items in ([entry for entry in details if entry["phase"] == phase and entry["analysis"]],)
                },
                "duration_seconds": round(sum(
                    dur for entry in logs if entry["status"] == "succeeded"
                    if (dur := _parse_iso_seconds(entry.get("started_at"), entry.get("finished_at"))) is not None
                ), 1),
                "questions": {row["id"]: row["text"] for row in prompts["prompts"]},
                "topics": prompts["topics"]}
        out["signals"] = signals(out)
        return out

    def article_text(self, job_id):
        """The measured article revision, as the After corpus holds it."""
        with self.store.connect() as db:
            data = json.loads(db.execute("SELECT data FROM visibility_jobs WHERE id=?", (job_id,)).fetchone()[0])
        return next(item["content"] for item in data["corpus"]["after"] if item["origin"] == "article_revision")

    def pricing(self, config, tasks):
        """Cost at the unit price configured now, over the tasks whose tokens are all known."""
        price = getattr(self.client, "unit_price", None)
        if not isinstance(price, dict) or price["model"] != config["model"]["name"]:
            return None
        costs = [task_cost(price, task["usage"]) for task in tasks]
        known = [cost for cost in costs if cost is not None]
        return {**price, "currency": "USD", "cost": sum(known) if known else None, "covered": len(known), "total": len(costs)}

    @staticmethod
    def agent_summary(data, details):
        """How often the analysis agent agreed with the code, or None when the job does not use it."""
        if not data.get("agent_sha256"):
            return None
        traces = [item["analysis"]["agent"] for item in details if item["analysis"]]
        return {**data["config"]["analysis_policy"], "max_repairs": agent.MAX_REPAIRS, "analysed": len(traces),
                "verified": sum(item["status"] == "verified" for item in traces),
                "first_try": sum(item["status"] == "verified" and not item["repairs"] for item in traces),
                "needs_review": sum(item["status"] == "needs_review" for item in traces),
                "unavailable": sum(item["status"] == "unavailable" for item in traces)}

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
            stopped = state == "partial" and data["stopped_reason"] in ("budget", "model_changed", "provider_refused")
            if not stopped and not any(self.retry_counts(db, job_id).values()):
                raise ApiError(409, "Lần đo này đã xử lý hết các tác vụ.")
            if not self.configuration_current(data):
                raise ApiError(409, "Model hoặc phiên bản phép đo đã đổi nên chưa chạy tiếp được. Cấu hình lại model ban đầu, hoặc tạo lần đo mới.")
            if not stopped:
                self.reopen(db, job_id)
            elif data["stopped_reason"] == "budget":
                limits = budgets(body)
                existing = data["limits"]
                if (any(limits[key] < existing[key] for key in ("max_calls", "max_tokens"))
                        or limits == existing):
                    raise ApiError(400, "Tăng ít nhất một giới hạn và giữ nguyên hoặc tăng giới hạn còn lại.")
                data["limits"] = limits
            data["stopped_reason"] = None
            data["resumed_at"] = now()  # Reports written before this moment hold older figures.
            db.execute("UPDATE visibility_jobs SET state='running',data=? WHERE id=?", (encode(data), job_id))
        return {"id": job_id}

    @staticmethod
    def unread(task):
        """An answer whose analysis never came back readable; the code's own count stands in for it."""
        return ((task.get("artifact") or {}).get("analysis") or {}).get("agent", {}).get("status") == "unavailable"

    @classmethod
    def retry_counts(cls, db, job_id):
        """Finished tasks worth another try: answers that failed and analyses that could not be read."""
        rows = [(state, json.loads(raw)) for state, raw in db.execute(
            "SELECT state,data FROM visibility_tasks WHERE job_id=? AND state IN ('failed','succeeded')", (job_id,))]
        return {"answers": sum(state == "failed" for state, _ in rows), "analyses": sum(state == "succeeded" and cls.unread(task) for state, task in rows)}

    def reopen(self, db, job_id):
        """Queue only those tasks again. Saved answers, the cache, past calls and the limits stay as they are."""
        for position, state, raw in list(db.execute("SELECT position,state,data FROM visibility_tasks WHERE job_id=? AND state IN ('failed','succeeded')", (job_id,))):
            task = json.loads(raw)
            if state == "succeeded":
                if not self.unread(task):
                    continue
                # The answer is already paid for, so only its analysis runs again.
                artifact, cached = task.pop("artifact"), task.pop("cache_attempt", None)
                artifact["analysis"].pop("agent")
                task.update(draft=artifact, answer_attempts=0, cached=[cached] if cached else [])
            task.update(earlier_attempts=task.get("earlier_attempts", 0) + task.get("attempts", 0), attempts=0)
            task.pop("errors", None)
            db.execute("UPDATE visibility_tasks SET state='pending',ready_at=0,data=? WHERE job_id=? AND position=?", (encode(task), job_id, position))

    def configuration_current(self, data):
        config = data["config"]
        current_origin = "fixture" if getattr(self.client, "origin", None) == "fixture" else "provider"
        return (current_origin == data["origin"] and self.model() == config["model"]
                and system_hash(config["system_prompt"]["reference"]["version"]) == config["system_prompt"]["content_sha256"]
                and config["retrieval"]["implementation"]["version"] in RETRIEVAL_VERSIONS
                and data.get("agent_sha256") in (None, agent.AGENT_HASH)
                and config["analysis_policy"]["version"] in range(1, ANALYSIS_VERSION + 1))

    def step(self):
        """Process at most one call, a waiting report first: it is short and someone is waiting for it."""
        if not self.reports.step():
            self.measure_step()

    def measure_step(self):
        """One measurement call; lease + short transactions fence late responses."""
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
            analysing = "draft" in task
            if analysing:
                cache_key = self.analysis_key(data, task["draft"])
            cache = None if task.get("rounds") else db.execute(
                "SELECT attempt_id,data FROM visibility_cache WHERE key=?", (cache_key,)).fetchone()
            if cache:
                self.advance(db, job_id, position, data, task, recount_artifact(json.loads(cache[1]), data["brand"]), cache_attempt=cache[0])
                self.release(db, job_id, data)
                return
            if not self.configuration_current(data):
                self.release(db, job_id, data, "model_changed")
                return
            if task.get("attempts", 0) >= 1 + MAX_RETRIES:
                if analysing:  # The answer is already paid for: keep it with the code's own count.
                    self.close_analysis(db, job_id, position, data, task, "interrupted_retry_limit")
                else:
                    self.finish_task(db, job_id, position, task, code="interrupted_retry_limit")
                self.release(db, job_id, data)
                return
            db.execute("UPDATE visibility_jobs SET state='running',lease=?,lease_until=? WHERE id=?",
                       (lease, timestamp + self.lease_seconds, job_id))
        with self.heartbeat("UPDATE visibility_jobs SET lease_until=? WHERE id=? AND lease=?", job_id, lease):
            self.run_task(job_id, position, lease, data, task, cache_key, analysing)

    def heartbeat(self, query, key, lease):
        def renew():
            with self.store.connect() as db:
                return db.execute(query, (self.clock() + self.lease_seconds, key, lease)).rowcount > 0
        return Heartbeat(renew, self.heartbeat_seconds, self.longest_call)

    def run_task(self, job_id, position, lease, data, task, cache_key, analysing):
        provider_id = str(uuid4())
        usage, artifact, code, retryable, refused = {}, None, None, False, False
        if analysing:
            self.analyse(job_id, position, lease, provider_id, data, task, cache_key)
            return
        try:
            question = next(row["text"] for row in data["prompt_set"]["prompts"] if row["id"] == task["prompt_id"])
            with self.store.connect() as db:
                sources = self.phase_corpus(db, data, task["phase"])
            chunks, user, reservation = self.engine.prepare(question, sources,
                retrieval_version=data["config"]["retrieval"]["implementation"]["version"],
                system_version=data["config"]["system_prompt"]["reference"]["version"])
        except Exception:
            code = "retrieval_failed"
        if code is None:
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if not self.owns(db, job_id, lease):
                    return
                if not self.start_call(db, job_id, position, data, task, provider_id, reservation, {"stage": "answer"}):
                    return
            try:
                artifact, usage = self.engine.answer(
                    user, chunks, data["brand"], system_version=data["config"]["system_prompt"]["reference"]["version"])
            except ProviderError as error:
                code, refused = error.code, self.refused(error)
                # A badly formed answer is worth another try: the model rarely repeats it.
                retryable = self.retryable(error) or code in ("invalid_output", "invalid_json", "invalid_citation")
            except Exception:
                code = "provider_failed"
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self.owns(db, job_id, lease):
                return
            if code != "retrieval_failed":
                self.end_call(db, provider_id, reservation, usage, code, {"stage": "answer"})
            if refused:
                self.put_back(db, job_id, position, task)
            elif retryable and task["attempts"] <= MAX_RETRIES:
                self.back_off(db, job_id, position, task)
            else:
                if artifact:
                    db.execute("INSERT INTO visibility_cache (key,attempt_id,data) VALUES (?,?,?) ON CONFLICT DO NOTHING",
                               (cache_key, provider_id, encode(artifact)))
                self.advance(db, job_id, position, data, task, artifact, code=code)
            self.release(db, job_id, data, "provider_refused" if refused else None)

    @staticmethod
    def retryable(error):
        """Faults that pass by themselves: too many requests, no reply in time, no connection, a provider error."""
        return error.http_status == 429 or (error.http_status or 0) >= 500 or error.code.startswith("timeout") or error.code == "connection"

    @staticmethod
    def refused(error):
        """The key or the account may not use the model, so every later call would fail the same way."""
        return error.http_status in (401, 403)

    @staticmethod
    def put_back(db, job_id, position, task):
        """Keep the task waiting for when access is restored; the refused call does not use up one of its tries."""
        task.update(earlier_attempts=task.get("earlier_attempts", 0) + task["attempts"], attempts=0)
        db.execute("UPDATE visibility_tasks SET data=? WHERE job_id=? AND position=?", (encode(task), job_id, position))

    def start_call(self, db, job_id, position, data, task, attempt_id, reservation, trace):
        """Record a call before making it, or stop the job when it would pass a limit."""
        calls, charged = db.execute(
            "SELECT COUNT(*),COALESCE(SUM(charged),0) FROM visibility_attempts WHERE job_id=?", (job_id,),
        ).fetchone()
        if calls >= data["limits"]["max_calls"] or charged + reservation > data["limits"]["max_tokens"]:
            self.release(db, job_id, data, "budget")
            return False
        task["attempts"] = task.get("attempts", 0) + 1
        db.execute("UPDATE visibility_tasks SET data=? WHERE job_id=? AND position=?", (encode(task), job_id, position))
        db.execute("INSERT INTO visibility_attempts (id,job_id,position,started_at,status,reserved,charged) "
                   "VALUES (?,?,?,?,?,?,?)", (attempt_id, job_id, position, now(), "in_flight", reservation, reservation))
        db.execute("INSERT INTO visibility_traces (attempt_id,data) VALUES (?,?)", (attempt_id, encode(trace)))
        return True

    @staticmethod
    def end_call(db, attempt_id, reservation, usage, code, trace):
        db.execute("UPDATE visibility_attempts SET status=?,code=?,charged=?,finished_at=? WHERE id=?",
                   ("failed" if code else "succeeded", code, count_usage(usage.get("totalTokens")) or reservation, now(), attempt_id))
        db.execute("UPDATE visibility_traces SET data=? WHERE attempt_id=?", (encode(dict(
            trace, input_tokens=count_usage(usage.get("inputTokens")), output_tokens=count_usage(usage.get("outputTokens")))), attempt_id))

    def back_off(self, db, job_id, position, task):
        db.execute("UPDATE visibility_tasks SET ready_at=? WHERE job_id=? AND position=?",
                   (self.clock() + RETRY_AFTER * (2 ** (task["attempts"] - 1)), job_id, position))

    @staticmethod
    def analysis_key(data, draft):
        # chunk_id starts with the page snapshot, so the same text over other pages is analysed again.
        return digest(["analysis", data["agent_sha256"], data["config"]["model"], data["brand"], data["origin"],
                       draft["response"]["sha256"], draft["analysis"]["citations"], draft["analysis"]["mentions"]], sort_keys=True)

    def advance(self, db, job_id, position, data, task, artifact, *, code=None, cache_attempt=None):
        """An answer waits for the analysis agent when the job uses one; anything else is final."""
        analysing = "draft" in task
        if artifact and data.get("agent_sha256") and not analysing:
            task.update(draft=artifact, answer_attempts=task.get("attempts", 0), attempts=0, cached=[cache_attempt] if cache_attempt else [])
            db.execute("UPDATE visibility_tasks SET data=?,ready_at=0 WHERE job_id=? AND position=?", (encode(task), job_id, position))
            return
        if analysing:
            # Keep this job's own answer, and only take the analysis from the cache.
            artifact = dict(task["draft"], analysis=dict(artifact["analysis"], retrieved=task["draft"]["analysis"]["retrieved"]))
            cached = [*task.pop("cached", []), *([cache_attempt] if cache_attempt else [])]
            task["attempts"] = task.pop("answer_attempts", 0) + task.get("attempts", 0) + task.pop("earlier_attempts", 0)
            for key in ("draft", "rounds"):
                task.pop(key, None)
            self.finish_task(db, job_id, position, task, artifact=artifact, cache_attempt=cached[0] if cached else None, cache_hits=len(cached))
            return
        self.finish_task(db, job_id, position, task, artifact=artifact, code=code, cache_attempt=cache_attempt)

    def close_analysis(self, db, job_id, position, data, task, code):
        rounds = [*task.get("rounds", []), agent.failed_round(code)]
        self.advance(db, job_id, position, data, task, agent.merge(task["draft"], data["brand"], rounds))

    def analyse(self, job_id, position, lease, attempt_id, data, task, cache_key):
        """One round of the analysis agent. Every round is saved, so a restart continues from it."""
        draft, brand, rounds = task["draft"], data["brand"], task.get("rounds", [])
        trace = {"stage": "analysis", "round": len(rounds) + 1}
        reserved = agent.reservation(draft, brand, rounds)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self.owns(db, job_id, lease) or not self.start_call(db, job_id, position, data, task, attempt_id, reserved, trace):
                return
        output, usage, code, retryable, refused, issues, failed = None, {}, None, False, False, [], None
        try:
            output, usage = agent.ask(self.client, draft, brand, rounds, **single_call(self.client))
            issues = agent.verify(output, draft, brand)
        except ProviderError as error:
            output, code, retryable, refused = None, error.code, self.retryable(error), self.refused(error)
            failed = agent.failed_round(code, error)
        except Exception:
            output, code = None, "invalid_analysis"
            failed = agent.failed_round(code)
        if failed and not retryable:
            issues = failed["issues"]
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self.owns(db, job_id, lease):
                return
            self.end_call(db, attempt_id, reserved, usage, code, dict(trace, issues=issues))
            if refused:
                self.put_back(db, job_id, position, task)
            elif retryable and task["attempts"] <= MAX_RETRIES:
                self.back_off(db, job_id, position, task)
            elif retryable:
                self.close_analysis(db, job_id, position, data, task, code)
            else:
                rounds = [*rounds, failed or {"output": output, "issues": issues}]
                if agent.finished(rounds):
                    artifact = agent.merge(draft, brand, rounds)
                    if artifact["analysis"]["agent"]["status"] != "unavailable":
                        db.execute("INSERT INTO visibility_cache (key,attempt_id,data) VALUES (?,?,?) ON CONFLICT DO NOTHING",
                                   (cache_key, attempt_id, encode(artifact)))
                    self.advance(db, job_id, position, data, task, artifact)
                else:
                    task.update(rounds=rounds, earlier_attempts=task.get("earlier_attempts", 0) + task["attempts"], attempts=0)
                    db.execute("UPDATE visibility_tasks SET data=? WHERE job_id=? AND position=?", (encode(task), job_id, position))
            self.release(db, job_id, data, "provider_refused" if refused else None)

    @staticmethod
    def owns(db, job_id, lease):
        return bool(db.execute("SELECT 1 FROM visibility_jobs WHERE id=? AND lease=?", (job_id, lease)).fetchone())

    @staticmethod
    def failure_message(code):
        """What went wrong with one answer, in words for the answer page."""
        code = code or ""
        if code == "connection":
            cause = "không kết nối được nhà cung cấp model"
        elif code.startswith("timeout"):
            cause = "model không trả lời kịp"
        elif code == "provider_http":
            cause = "nhà cung cấp model báo lỗi"
        elif code in ("invalid_output", "invalid_json", "invalid_citation", "invalid_response", "token_limit"):
            cause = "câu trả lời của model không đọc được"
        else:
            return "Không lấy được câu trả lời cho tác vụ này."
        return f"Không lấy được câu trả lời vì {cause}."

    @staticmethod
    def finish_task(db, job_id, position, task, *, artifact=None, code=None, cache_attempt=None, cache_hits=None):
        task["attempts"] = task.get("attempts", 0) + task.pop("earlier_attempts", 0)
        # A call without reported tokens makes the task's total unknown, never zero.
        logs = [json.loads(row[0] or "{}") for row in db.execute(
            "SELECT t.data FROM visibility_attempts a LEFT JOIN visibility_traces t ON t.attempt_id=a.id "
            "WHERE a.job_id=? AND a.position=?", (job_id, position))]

        def total(key):
            parts = [row.get(key) for row in logs]
            return None if None in parts else sum(parts)

        task["usage"] = {
            "provider_calls": len(logs), "cache_hits": int(cache_attempt is not None) if cache_hits is None else cache_hits,
            "currency": "USD", "input_tokens": total("input_tokens"), "output_tokens": total("output_tokens"), "cost": None,
        }
        if artifact:
            task["artifact"] = artifact
            task["analysis_reference"] = digest(artifact["analysis"], sort_keys=True)
            task["cache_attempt"] = cache_attempt
        else:
            stage = "retrieval" if code == "retrieval_failed" else "provider"
            task["errors"] = [{"code": code or "provider_failed", "stage": stage,
                               "message": VisibilityJobs.failure_message(code), "retryable": False}]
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
