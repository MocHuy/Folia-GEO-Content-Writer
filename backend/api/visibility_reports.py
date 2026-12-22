"""Saved UC07 reports: one model call per worker step, so a restart continues where it stopped.

The agent first reads through its own tools, then writes; both halves live in one saved row.
"""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from .errors import ApiError
from ..agent import skill_registry
from ..contracts.llm_contracts import ProviderError
from ..domains.brand import visibility_report as report, visibility_report_agent as reader
from ..domains.brand.visibility import single_call
from ..domains.brand.visibility_analysis import failed_round
from backend.storage.publication_repository import encode
from ..shared.crypto_utils import now

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS visibility_reports (
        id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES visibility_jobs(id), owner TEXT NOT NULL,
        request_id TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL,
        ready_at REAL NOT NULL DEFAULT 0, lease_until REAL NOT NULL DEFAULT 0, data TEXT NOT NULL,
        UNIQUE(owner, request_id))""",
    # Which worker holds a report right now. Kept apart so newsrooms created earlier need no migration.
    """CREATE TABLE IF NOT EXISTS visibility_report_leases (
        report_id TEXT PRIMARY KEY REFERENCES visibility_reports(id), lease TEXT NOT NULL)""",
)
MAX_RETRIES = 3


def failure_cause(call):
    """Why the last call of a report gave nothing, in words for the page; None when the model did reply."""
    code, status = call.get("error") or "", call.get("http_status")
    if status in (401, 403):
        return f"Nhà cung cấp model từ chối yêu cầu (HTTP {status}). Kiểm tra khóa API và quyền dùng model rồi tạo lại báo cáo."
    if status == 429:
        return "Nhà cung cấp model đang giới hạn lượt gọi (HTTP 429). Chờ ít phút rồi tạo lại báo cáo."
    if code == "provider_http":
        return f"Nhà cung cấp model báo lỗi HTTP {status}. Thử tạo lại báo cáo sau." if status else None
    if code == "connection":
        return "Không kết nối được nhà cung cấp model. Kiểm tra mạng rồi tạo lại báo cáo."
    if code.startswith("timeout"):
        return "Model không trả lời kịp sau nhiều lần thử. Tạo lại báo cáo sau ít phút."
    return None


class VisibilityReports:
    def __init__(self, jobs):
        self.jobs, self.store = jobs, jobs.store
        self.tool_limits = {}  # Tests shorten the wait of a failing tool here.
        self.recounted = {}  # (report, state of its runs) to the note, as counting a run again takes about a second.

    @staticmethod
    def same_measurement(left, right):
        """Two runs compare only when questions, both corpora, repeats and model are the same."""
        def key(config):
            return (config["prompt_set"], config["prompt_ids"], config["repeats"], config["model"], config["brand_profile"],
                    [config["corpora"][phase]["content_sha256"] for phase in ("before", "after")])
        return key(left) == key(right)

    def comparable(self, db, job_id):
        current = db.execute("SELECT data FROM visibility_jobs WHERE id=?", (job_id,)).fetchone()
        if not current:
            raise ApiError(404, "Không tìm thấy lần đo trong tòa soạn.")
        config, rows = json.loads(current[0])["config"], []
        for other, stamp, raw in db.execute("SELECT id,created_at,data FROM visibility_jobs WHERE state='completed' ORDER BY created_at DESC,id DESC"):
            if other == job_id:
                continue
            saved = json.loads(raw)["config"]
            if self.same_measurement(config, saved):
                rows.append({"id": other, "created_at": stamp, "retrieval_version": saved["retrieval"]["implementation"]["version"],
                             "prompt_version": saved["system_prompt"]["reference"]["version"]})
        return rows

    @staticmethod
    def outdated(db, job_id, created_at, data):
        """Why a frozen report no longer matches its run: more answers came in after it was written."""
        def moved(key):
            raw = db.execute("SELECT data FROM visibility_jobs WHERE id=?", (key,)).fetchone()[0]
            # Runs resumed before the stamp existed still show it in their later calls.
            called = db.execute("SELECT MAX(started_at) FROM visibility_attempts WHERE job_id=?", (key,)).fetchone()[0]
            return created_at < max(json.loads(raw).get("resumed_at") or "", called or "")
        if moved(job_id):
            return report.outdated_note(data["facts"]["status"])
        return report.OUTDATED_COMPARISON if data["compare_with"] and moved(data["compare_with"]) else None

    def recount(self, job_id, written):
        """The note of each report whose figures, reading rules or evidence changed although its run did not go on."""
        if not written:
            return {}
        with self.store.connect() as db:
            def state(key):
                return key and tuple(db.execute("SELECT COUNT(*),MAX(started_at),MAX(finished_at) FROM visibility_attempts WHERE job_id=?", (key,)).fetchone())
            keys = {key: (key, state(job_id), state(data["compare_with"])) for key, data in written.items()}
        details, article = {}, None
        for key, data in written.items():
            if keys[key] in self.recounted:
                continue
            for job in filter(None, (job_id, data["compare_with"])):
                if job not in details:
                    details[job] = self.jobs.detail(job)
            article = self.jobs.article_text(job_id) if article is None else article
            current = report.facts(details[job_id], article, details.get(data["compare_with"]))
            self.recounted[keys[key]] = report.recounted_note(data["facts"], current)
        return {key: self.recounted[keys[key]] for key in written}

    def list(self, job_id):
        with self.store.connect() as db:
            comparable = self.comparable(db, job_id)
            rows = [(row[0], row[1], row[2], json.loads(row[3])) for row in list(db.execute(
                "SELECT id,state,created_at,data FROM visibility_reports WHERE job_id=? ORDER BY created_at DESC,id DESC", (job_id,)))]
            outdated = {key: self.outdated(db, job_id, stamp, data) for key, _, stamp, data in rows}
        outdated.update(self.recount(job_id, {key: data for key, _, _, data in rows if data.get("output") and not outdated[key]}))
        return {"comparable": comparable, "formula_note": report.FORMULA_NOTE, "suggestion_note": report.SUGGESTION_NOTE,
                "formulas": [{"label": report.METRIC_NAMES[key], "text": text} for key, text in report.FORMULAS], "reports": [{
            "id": key, "state": state, "created_at": stamp, "compare_with": data["compare_with"], "review": data.get("review"), "dropped": data.get("dropped", []), "outdated": outdated[key],
            "output": data.get("output"), "gaps": data["facts"].get("gaps", []), "gaps_left": data["facts"].get("gaps_left", "0"), "signals": data["facts"].get("signals"), "error": data.get("error"),
            "examples": data["facts"]["examples"] if data.get("output") else None,
            "changed": (data["facts"]["previous_run"] or {}).get("changed", []),
            "trace": {"rounds": [{"issues": item["issues"]} for item in data["rounds"]], "calls": data["calls"],
                      "agent": reader.trace(data["agent"], data.get("review")) if data.get("agent") else None, "usage": self.usage(data)}}
            for key, state, stamp, data in rows]}

    def usage(self, data):
        """Tokens, model time and cost of one report. A call that lost its usage makes the sum unknown, never zero."""
        def total(values):
            return None if None in values else sum(values)
        spent = {f"{key}_tokens": total([call.get(f"{key}_tokens") for call in data["calls"]]) for key in ("input", "output")}
        seconds = [(datetime.fromisoformat(call["finished_at"].replace("Z", "+00:00")) - datetime.fromisoformat(call["started_at"].replace("Z", "+00:00"))).total_seconds()
                   for call in data["calls"] if call["finished_at"]]
        price = getattr(self.jobs.client, "unit_price", None)
        from .visibility_jobs import task_cost
        priced = isinstance(price, dict) and price["model"] == data["model"]["name"]
        return {"calls": len(data["calls"]), **spent, "seconds": round(sum(seconds), 1), "cost": task_cost(price, spent) if priced else None}

    def tools(self, job_id, data):
        """What the reading tools may touch: the frozen figures, the measured article and this run's own answers."""
        def read_answer(prompt_id, repeat, corpus):
            with self.store.connect() as db:
                for _, raw in db.execute("SELECT position,data FROM visibility_tasks WHERE job_id=? ORDER BY position", (job_id,)):
                    task = json.loads(raw)
                    if (task["prompt_id"], task["repeat"], task["phase"]) == (prompt_id, repeat, corpus) and task.get("artifact"):
                        return task["artifact"]["response"]["text"]
            return None
        return SimpleNamespace(facts=data["facts"], article=self.jobs.article_text(job_id), skill=data["skill"], skill_root=skill_registry.SKILLS,
                               catalog=data["agent"]["catalog"], read_answer=read_answer)

    def pdf(self, job_id, report_id):
        with self.store.connect() as db:
            row = db.execute("SELECT created_at,data FROM visibility_reports WHERE id=? AND job_id=?", (report_id, job_id)).fetchone()
            data = json.loads(row[1]) if row else {}
            outdated = self.outdated(db, job_id, row[0], data) if row else None
        if not data.get("output"):
            raise ApiError(404, "Không tìm thấy báo cáo đã viết xong.")
        outdated = outdated or self.recount(job_id, {report_id: data})[report_id]
        try:
            from ..domains.brand.visibility_report_pdf import render
            written = datetime.fromisoformat(row[0].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=7)))
            return render(report.document(data["output"], data["facts"], f"{written:%d/%m/%Y %H:%M}", data.get("review") or (), outdated))
        except ModuleNotFoundError as missing:
            raise ApiError(503, "Backend chưa có thư viện tạo PDF. Dựng lại image backend rồi thử lại.") from missing

    def create(self, job_id, body, user, *, read_by_agent=True):
        """read_by_agent=False hands the agent every figure in one prompt, the way before 13/12/2026; only the regression trial uses it."""
        if body.get("confirm_provider") is not True:
            raise ApiError(400, "Cần xác nhận gửi kết quả đo đến model.")
        token, other = body.get("request_id"), body.get("compare_with")
        from .visibility_jobs import REQUEST_ID
        if not isinstance(token, str) or not REQUEST_ID.fullmatch(token) or (other is not None and not isinstance(other, str)):
            raise ApiError(400, "Thiếu mã yêu cầu tạo báo cáo.")
        if self.jobs.client is None:
            raise ApiError(503, "Chưa cấu hình model ở backend.")
        skill = report.load_skill()
        if skill is None:
            raise ApiError(503, "Backend chưa có skill visibility-report. Dựng lại image backend rồi thử lại.")
        owner = user["username"]
        detail = self.jobs.detail(job_id)
        if detail["result"]["status"] not in ("completed", "partial"):
            raise ApiError(409, "Chờ lần đo dừng hẳn rồi tạo báo cáo.")
        if not detail["details"]:
            raise ApiError(409, "Lần đo chưa có câu trả lời nào để báo cáo.")
        if detail["result"]["status"] != "completed" and other:
            raise ApiError(409, "Chỉ so sánh được khi lần đo này đã xong đủ lượt.")
        previous = self.jobs.detail(other) if other else None
        facts = report.facts(detail, self.jobs.article_text(job_id), previous)
        data = {"compare_with": other, "facts": facts, "skill": skill, "model": self.jobs.model(), "rounds": [], "calls": [], "attempts": 0}
        if read_by_agent:
            data["agent"] = reader.begin(skill_registry.catalog())
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if other and other not in {row["id"] for row in self.comparable(db, job_id)}:
                raise ApiError(409, "Hai lần đo khác câu hỏi, nguồn, bài viết hoặc model nên không so sánh được.")
            prior = db.execute("SELECT id,job_id,data FROM visibility_reports WHERE owner=? AND request_id=?", (owner, token)).fetchone()
            if prior:
                if prior[1] != job_id or json.loads(prior[2])["compare_with"] != other:
                    raise ApiError(409, "Mã yêu cầu đã được dùng cho một báo cáo khác.")
                return {"id": prior[0]}
            if db.execute("SELECT 1 FROM visibility_reports WHERE job_id=? AND state='pending'", (job_id,)).fetchone():
                raise ApiError(409, "Đang có một báo cáo được viết cho lần đo này.")
            key = str(uuid4())
            db.execute("INSERT INTO visibility_reports (id,job_id,owner,request_id,state,created_at,data) VALUES (?,?,?,?,?,?,?)",
                       (key, job_id, owner, token, "pending", now(), encode(data)))
        return {"id": key}

    @staticmethod
    def prompt(data, reading):
        """The next call. A report whose agent read for itself is written from those reads only."""
        agent = data.get("agent")
        if reading:
            return reader.request(agent, data["facts"])
        if not agent:
            return report.request(data["facts"], data["skill"], data["rounds"])
        measurement, handover = reader.evidence(agent, data["facts"])
        return report.request(measurement, data["skill"], data["rounds"], handover, reader.HANDOVER)

    @staticmethod
    def given(data):
        """Facts the writer can be held to. A part its tools never delivered is not demanded back; the review names it instead."""
        agent = data.get("agent")
        if not agent:
            return data["facts"]
        received = reader.evidence(agent, data["facts"])[0]
        lost = ("examples", "gaps", "gaps_left", "previous_run") if agent.get("unread") else ()
        return {**data["facts"], **{key: received[key] for key in ("answers_read", *lost)}}

    def read(self, job_id, data, output, failed):
        """Run the tools this turn asked for. They only read, so a turn cut short by a restart is simply asked again."""
        agent, tools = data["agent"], self.tools(job_id, data)
        if failed:
            reader.unreadable(agent, tools, failed["issues"], **self.tool_limits)
        else:
            reader.act(agent, tools, output, **self.tool_limits)

    @staticmethod
    def charged(call):
        """What a call counts for against a limit: its receipt, or the whole reservation when the receipt is missing."""
        return call.get("charged_tokens") or call["reserved_tokens"]

    @staticmethod
    def receipt(usage):
        """Tokens as reported. A missing or zero count is unknown, never free."""
        from .visibility_jobs import count_usage
        spent = {key: count_usage(usage.get(name)) for key, name in (("input_tokens", "inputTokens"), ("output_tokens", "outputTokens"), ("total", "totalTokens"))}
        total = spent.pop("total") or (None if None in spent.values() else sum(spent.values()))
        return spent, total

    @staticmethod
    def owns(db, key, lease):
        return bool(db.execute("SELECT 1 FROM visibility_report_leases WHERE report_id=? AND lease=?", (key, lease)).fetchone())

    def step(self):
        """Make one model call of one pending report. Returns False when nothing is waiting."""
        clock, lease = self.jobs.clock(), str(uuid4())
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id,data,job_id FROM visibility_reports WHERE state='pending' AND ready_at<=? AND lease_until<=? "
                             "ORDER BY created_at,id LIMIT 1", (clock, clock)).fetchone()
            if not row:
                return False
            key, data, job_id = row[0], json.loads(row[1]), row[2]
            agent = data.get("agent")
            reading = bool(agent) and agent["phase"] == "read"
            if self.jobs.model() != data["model"]:
                self.close(db, key, data, "failed", "Model đã đổi. Tạo báo cáo mới để viết lại.")
                return True
            if agent and not reading and (lost := reader.lost_core(agent)):
                self.close(db, key, data, "failed", f"Chưa đọc được {', '.join(lost)} sau nhiều lần thử nên không viết báo cáo. Hãy tạo lại.")
                return True
            if data["attempts"] > MAX_RETRIES:
                self.finish(db, key, data, "Model không trả lời sau nhiều lần thử.")
                return True
            for earlier in data["calls"]:
                if earlier["status"] == "in_flight":
                    earlier["status"] = "interrupted"
            system, user = self.prompt(data, reading)
            reserved = (reader if reading else report).reservation(system, user)
            # Checked before every read call, so retries and a restart cannot slip past the limit either.
            full = reading and sum(map(self.charged, data["calls"])) + reserved > reader.MAX_TOKENS
            call = None
            if not full:
                data["attempts"] += 1
                call = {"stage": "read" if reading else "write", "round": agent["turns"] + 1 if reading else len(data["rounds"]) + 1,
                        "started_at": now(), "finished_at": None, "status": "in_flight", "reserved_tokens": reserved, "charged_tokens": reserved}
                data["calls"].append(call)
            db.execute("UPDATE visibility_reports SET data=?,lease_until=? WHERE id=?",
                       (encode(data), clock + self.jobs.lease_seconds, key))
            db.execute("INSERT INTO visibility_report_leases (report_id,lease) VALUES (?,?) ON CONFLICT(report_id) DO UPDATE SET lease=excluded.lease", (key, lease))
        with self.jobs.heartbeat("UPDATE visibility_reports SET lease_until=? WHERE id=? AND EXISTS "
                                 "(SELECT 1 FROM visibility_report_leases l WHERE l.report_id=visibility_reports.id AND l.lease=?)", key, lease):
            if call:
                self.call(key, job_id, data, lease, call, reading, system, user)
            else:
                reader.finish_reading(agent, self.tools(job_id, data), "Bước đọc chạm trần token.", **self.tool_limits)
                self.save(key, data, lease)
        return True

    def save(self, key, data, lease):
        """Store progress, unless another worker took the report over meanwhile."""
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if self.owns(db, key, lease):
                db.execute("UPDATE visibility_reports SET data=?,lease_until=0 WHERE id=?", (encode(data), key))

    def call(self, key, job_id, data, lease, call, reading, system, user):
        agent = data.get("agent")
        output, usage, code, status, retryable, refused, failed = None, {}, None, None, False, False, None
        try:
            if reading:
                schema, name, limit = reader.SCHEMA, "visibility_report_read", reader.MAX_OUTPUT
            else:
                schema, name, limit = report.SCHEMA, "visibility_report", report.MAX_OUTPUT
            result = self.jobs.client.json(system, user, schema, name, maxTokens=limit, **single_call(self.jobs.client))
            output, usage = result["data"], result.get("usage", {})
            if not reading:
                output = report.without_repeats(report.without_earlier_run(report.without_units(output), self.given(data)))
            if not reading and agent:
                output = reader.plain(output)
            checked = None if reading else report.review(output, self.given(data))
        except ProviderError as error:
            output, code, status, retryable, refused = None, error.code, error.http_status, self.jobs.retryable(error), self.jobs.refused(error)
            failed = failed_round(code, error)
        except Exception:
            output, code = None, "invalid_report"
            failed = failed_round(code)
        spent, total = self.receipt(usage)
        call.update(status="failed" if code else "succeeded", error=code, finished_at=now(), **spent, charged_tokens=total or call["reserved_tokens"],
                    **({"http_status": status} if status else {}))
        if reading and not retryable and not refused:
            self.read(job_id, data, output, failed)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self.owns(db, key, lease):
                return
            if refused:
                self.finish(db, key, data, "")
                return
            if retryable:
                db.execute("UPDATE visibility_reports SET data=?,ready_at=?,lease_until=0 WHERE id=?",
                           (encode(data), self.jobs.clock() + 2 ** (data["attempts"] - 1), key))
                return
            data["attempts"] = 0
            if reading:
                db.execute("UPDATE visibility_reports SET data=?,lease_until=0 WHERE id=?", (encode(data), key))
                return
            data["rounds"].append(failed or {"output": output, **checked})
            if report.finished(data["rounds"]):
                self.finish(db, key, data, "Model không trả được báo cáo đọc được.")
            else:
                db.execute("UPDATE visibility_reports SET data=?,lease_until=0 WHERE id=?", (encode(data), key))

    def finish(self, db, key, data, error):
        """Keep the newest readable report. Without one the report failed, for the reason of its last call when that is known."""
        error = (failure_cause(data["calls"][-1]) if data["calls"] else None) or error
        readable = [item for item in data["rounds"] if item["output"]]
        if not readable:
            self.close(db, key, data, "failed", error)
            return
        last = readable[-1]
        # What the agent did not settle in its repairs is taken out sentence by sentence; only the rest is left to a person.
        output = {**report.without(last["output"], last.get("drop", ())), "scope": report.scope_text(data["facts"])}
        data.update(output=output, dropped=last.get("dropped", []), review=[*last.get("left", last["issues"]), *reader.lost_evidence(data.get("agent"))])
        try:
            report.document(output, data["facts"])
        except Exception:
            self.close(db, key, data, "failed", error)
            return
        self.close(db, key, data, "completed")

    @staticmethod
    def close(db, key, data, state, error=None):
        data["error"] = error
        db.execute("UPDATE visibility_reports SET state=?,data=?,lease_until=0 WHERE id=?", (state, encode(data), key))
