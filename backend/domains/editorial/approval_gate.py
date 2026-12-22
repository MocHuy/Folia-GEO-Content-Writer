import copy
import re
from ...shared.crypto_utils import content_hash, evidence_hash, now
from .units import units

POLICY_VERSION = "grounding-python-v2"


def invalidate(a):
    prev = a.get("verification")
    from .verification_cache import remember
    remember(a, prev)
    if prev and prev.get("complete"):
        hist = a.setdefault("verificationHistory", [])
        if not any(h.get("id") == prev.get("id") for h in hist):
            hist.append(copy.deepcopy(prev))
    a.update(verification=None, approval=None, approvedAt=None)
    for key in ("schemaResult", "editorReview", "writerValidation", "n5SubmissionId", "n5ApprovalId"):
        a.pop(key, None)
    from ...agent.supervisor import invalidate_supervisor_state
    invalidate_supervisor_state(a)


def touch(a):
    h = content_hash(a)
    if a.get("contentHash") != h:
        a["contentVersion"] = a.get("contentVersion", 0) + 1
        a["contentHash"] = h
        invalidate(a)
        a["contentModifiedAt"] = now()
    return h


def reasons(a):
    r = a.get("verification")
    if not r:
        return ["Chưa có kiểm chứng cho phiên bản hiện tại."]
    if not isinstance(r, dict) or not isinstance(r.get('claims'), list):
        return ['Báo cáo kiểm chứng sai cấu trúc.']
    if 'summary' in r and 'adapterVersion' not in r:
        return ['ClaimReport cần được gắn qua attach_claim_report để kiểm tra snapshot và coverage.']
    errors = []
    if r.get("policyVersion") != POLICY_VERSION:
        errors.append("Chính sách kiểm chứng đã đổi; cần kiểm lại.")
    if r.get("contentHash") != content_hash(a) or r.get("contentVersion") != a.get("contentVersion"):
        errors.append("Nội dung đã đổi sau khi kiểm chứng.")
    if r.get("evidenceHash") != evidence_hash(a):
        errors.append("Bằng chứng đã đổi sau khi kiểm chứng.")
    if not r.get("complete") or r.get("phase") != "complete":
        errors.append(r.get("uncheckedReason", "Chưa kiểm đủ tất cả batch."))
    if a.get("engine") == "ai":
        expected = units(a)
        if r.get("mode") != "ai" or expected != r.get("units"):
            errors.append("Kế hoạch kiểm chứng không khớp nội dung.")
        if any((u["id"] not in r.get("classifications", {}) for u in expected)):
            errors.append("Còn đơn vị nội dung chưa được xét.")
        planned = [cid for v in r.get("classifications", {}).values() for cid in v["claimIds"]]
        if any((not any((c["id"] == cid and c.get("checked") for c in r["claims"])) for cid in planned)):
            errors.append("Còn claim chưa kiểm.")
    from ...agent.supervisor import claim_resolved
    if not r["claims"] or any((not claim_resolved(c, r["claims"]) for c in r["claims"])):
        errors.append("Còn khẳng định chưa đủ nguồn, mâu thuẫn hoặc chưa kiểm.")
    if r["claims"] != a.get("claims"):
        errors.append("Claim hiển thị không khớp báo cáo.")
    bank = {c["id"]: c for s in a.get("evidenceSources", []) for c in s.get("chunks", [])}
    from ...agent.brand_evidence import brand_chunks
    bank.update({p['id']: p for p in brand_chunks(a)})
    for c in r["claims"]:
        if c.get("verdict") != "supported":
            continue
        ids = c.get("evidenceIds", [])
        if not ids or any((i not in bank or bank[i]["security"]["suspicious"] for i in ids)):
            errors.append("Thiếu đoạn bằng chứng hợp lệ.")
            break
        if c["quote"] != "\n".join((bank[i]["quote"] for i in ids)) or c.get("sourceId") != bank[ids[0]]["sourceId"]:
            errors.append("Quote/source không khớp snapshot.")
            break
    from backend.domains.knowledge.claim_report_boundary import grounding_errors
    errors += grounding_errors(a, r.get('claims', []))
    return list(dict.fromkeys(errors))


def can_approve(a):
    errors = []
    if (a.get('researchConsent') or {}).get('status') == 'pending':
        errors.append('Đang chờ quyết định tìm nguồn bổ sung.')
    if a["status"] != "review":
        errors.append("Bài chưa ở trạng thái chờ duyệt.")
    if not a.get("aiDisclosure"):
        errors.append("Thiếu nhãn nội dung có AI hỗ trợ.")
    if not a.get("content"):
        errors.append("Bài chưa có nội dung.")
    if a.get("engine") == "ai":
        errors += a.get("validationIssues", [])
        if a.get("writerContractVersion"):
            from ...agent.supervisor import editor_report_status
            ed_status, ed_reason = editor_report_status(a)
            if ed_status != "valid_pass":
                errors.append(ed_reason or "Editor toàn bài chưa đạt cho phiên bản hiện tại.")
        unresolved_nums = [
            c["text"]
            for c in a.get("claims", [])
            if (c.get("claimType") == "numerical" or bool(re.search(r"\d", c.get("text", ""))))
            and c.get("verdict") != "supported"
        ]
        if unresolved_nums:
            errors.append("Còn khẳng định số liệu chưa đủ nguồn hoặc mâu thuẫn sau vòng sửa. Cần người biên tập quyết định.")
    return errors + reasons(a)


def approve(a, actor="local-editor"):
    if reasons(a):
        raise ValueError(" ".join(reasons(a)))
    r = a["verification"]
    a["approval"] = {
        "contentHash": content_hash(a),
        "contentVersion": a["contentVersion"],
        "verificationId": r["id"],
        "evidenceHash": r["evidenceHash"],
        "at": now(),
        "actor": actor,
    }
    a["approvedAt"] = a["approval"]["at"]


def approval_current(a):
    p = a.get("approval")
    r = a.get("verification")
    return bool(
        p
        and r
        and (p["contentHash"] == content_hash(a))
        and (p["contentVersion"] == a.get("contentVersion"))
        and (p["verificationId"] == r["id"])
        and (p["evidenceHash"] == evidence_hash(a))
        and (not reasons(a))
    )
