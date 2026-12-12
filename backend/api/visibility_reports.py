"""Saved UC07 reports: one model round per worker step, so a restart continues where it stopped."""
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .errors import ApiError
from ..contracts.llm_contracts import ProviderError
from ..domains.brand import visibility_report as report
from ..domains.brand.visibility import single_call
from ..domains.brand.visibility_analysis import failed_round
from ..n5_repository import encode
from ..shared.crypto_utils import now

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS visibility_reports (
        id TEXT PRIMARY KEY, job_id TEXT NOT NULL REFERENCES visibility_jobs(id), owner TEXT NOT NULL,
        request_id TEXT NOT NULL, state TEXT NOT NULL, created_at TEXT NOT NULL,
        ready_at REAL NOT NULL DEFAULT 0, lease_until REAL NOT NULL DEFAULT 0, data TEXT NOT NULL,
        UNIQUE(owner, request_id))""",
)
MAX_RETRIES = 3


class VisibilityReports:
    def __init__(self, jobs):
        self.jobs, self.store = jobs, jobs.store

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

    def list(self, job_id):
        with self.store.connect() as db:
            comparable = self.comparable(db, job_id)
            rows = [(row[0], row[1], row[2], json.loads(row[3])) for row in db.execute(
                "SELECT id,state,created_at,data FROM visibility_reports WHERE job_id=? ORDER BY created_at DESC,id DESC", (job_id,))]
        return {"comparable": comparable, "formula_note": report.FORMULA_NOTE, "suggestion_note": report.SUGGESTION_NOTE,
                "formulas": [{"label": report.METRIC_NAMES[key], "text": text} for key, text in report.FORMULAS], "reports": [{
            "id": key, "state": state, "created_at": stamp, "compare_with": data["compare_with"], "review": data.get("review"),
            "output": data.get("output"), "gaps": data["facts"].get("gaps", []), "gaps_left": data["facts"].get("gaps_left", "0"), "error": data.get("error"),
            "examples": data["facts"]["examples"] if data.get("output") else None,
            "changed": (data["facts"]["previous_run"] or {}).get("changed", []),
            "trace": {"rounds": [{"issues": item["issues"]} for item in data["rounds"]], "calls": data["calls"]}}
            for key, state, stamp, data in rows]}

    def pdf(self, job_id, report_id):
        with self.store.connect() as db:
            row = db.execute("SELECT created_at,data FROM visibility_reports WHERE id=? AND job_id=?", (report_id, job_id)).fetchone()
        data = json.loads(row[1]) if row else {}
        if not data.get("output"):
            raise ApiError(404, "Không tìm thấy báo cáo đã viết xong.")
        try:
            from ..domains.brand.visibility_report_pdf import render
            written = datetime.fromisoformat(row[0].replace("Z", "+00:00")).astimezone(timezone(timedelta(hours=7)))
            return render(report.document(data["output"], data["facts"], f"{written:%d/%m/%Y %H:%M}", data.get("review") or ()))
        except ModuleNotFoundError as missing:
            raise ApiError(503, "Backend chưa có thư viện tạo PDF. Dựng lại image backend rồi thử lại.") from missing

    def create(self, job_id, body, user):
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

    def step(self):
        """Run one round of one pending report. Returns False when nothing is waiting."""
        clock = self.jobs.clock()
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id,data FROM visibility_reports WHERE state='pending' AND ready_at<=? AND lease_until<=? "
                             "ORDER BY created_at,id LIMIT 1", (clock, clock)).fetchone()
            if not row:
                return False
            key, data = row[0], json.loads(row[1])
            if self.jobs.model() != data["model"]:
                self.close(db, key, data, "failed", "Model đã đổi. Tạo báo cáo mới để viết lại.")
                return True
            if data["attempts"] > MAX_RETRIES:
                self.finish(db, key, data, "Model không trả lời sau nhiều lần thử.")
                return True
            for earlier in data["calls"]:
                if earlier["status"] == "in_flight":
                    earlier["status"] = "interrupted"
            data["attempts"] += 1
            call = {"round": len(data["rounds"]) + 1, "started_at": now(), "finished_at": None, "status": "in_flight",
                    "reserved_tokens": report.reservation(data["facts"], data["skill"], data["rounds"])}
            data["calls"].append(call)
            db.execute("UPDATE visibility_reports SET data=?,lease_until=? WHERE id=?",
                       (encode(data), clock + self.jobs.lease_seconds, key))
        output, usage, code, retryable, failed = None, {}, None, False, None
        try:
            system, user = report.request(data["facts"], data["skill"], data["rounds"])
            result = self.jobs.client.json(system, user, report.SCHEMA, "visibility_report", maxTokens=report.MAX_OUTPUT, **single_call(self.jobs.client))
            output, usage = result["data"], result.get("usage", {})
            issues = report.verify(output, data["facts"])
        except ProviderError as error:
            output, code, retryable = None, error.code, self.jobs.retryable(error)
            failed = failed_round(code, error)
        except Exception:
            output, code = None, "invalid_report"
            failed = failed_round(code)
        call.update(status="failed" if code else "succeeded", error=code, finished_at=now(),
                    input_tokens=usage.get("inputTokens"), output_tokens=usage.get("outputTokens"),
                    charged_tokens=usage.get("totalTokens") or call["reserved_tokens"])
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if retryable:
                db.execute("UPDATE visibility_reports SET data=?,ready_at=?,lease_until=0 WHERE id=?",
                           (encode(data), self.jobs.clock() + 2 ** (data["attempts"] - 1), key))
                return True
            data["attempts"] = 0
            data["rounds"].append(failed or {"output": output, "issues": issues})
            if report.finished(data["rounds"]):
                self.finish(db, key, data, "Model không trả được báo cáo đọc được.")
            else:
                db.execute("UPDATE visibility_reports SET data=?,lease_until=0 WHERE id=?", (encode(data), key))
        return True

    def finish(self, db, key, data, error):
        """Keep the newest readable report. Without one the report failed."""
        readable = [item for item in data["rounds"] if item["output"]]
        if not readable:
            self.close(db, key, data, "failed", error)
            return
        output = {**readable[-1]["output"], "scope": report.scope_text(data["facts"])}
        data.update(output=output, review=readable[-1]["issues"])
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
