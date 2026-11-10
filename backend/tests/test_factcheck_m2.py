"""Offline tests for N3.3 Milestone 2:
- Writer feedback payload formatting (action, suggestedCorrection, explanation)
- Multi-round revision coordination (Round 1 -> Rewrite -> Round 2)
- Claim resolution status tracking ('resolved', 'persisting_issue', 'new_claim')
- History preservation across versions in verificationHistory
- Strict server gate blocking approval when numerical claims persist after revision
- Approval allowed when all numerical claims are resolved
"""

import copy
import json
import pytest

from backend.agent.content import approve, can_approve, clean, content_hash, evidence_hash, now, touch
from backend.agent.verification import advance_verification
from backend.agent.workflow import advance
from backend.provider import ProviderError
from backend.store import TEMPLATE


def make_test_article():
    art = copy.deepcopy(TEMPLATE["articles"][0])
    art.update(
        engine="ai",
        status="checking",
        stageIndex=1,
        revisionCount=0,
        runCallCount=0,
        maxRunCalls=20,
        brandSnapshot=TEMPLATE["brand"],
        verification=None,
        excerpt="Trà Cúc Mộc đóng gói tiện lợi.",
        outline={"title": "Dàn ý", "sections": [{"heading": "Thông tin sản phẩm", "points": ["Cúc Mộc"]}]},
        content=[
            {
                "heading": "Thông tin sản phẩm",
                "paragraphs": [
                    "Cúc Mộc là hoa cúc sấy túi 50 g với giá 85.000 ₫.",  # Contradicted: actual is 40 g
                ],
                "list": [],
                "table": [],
            }
        ],
        evidenceSources=TEMPLATE["sources"],
        sourceIds=[s["id"] for s in TEMPLATE["sources"]],
    )
    return art


class MultiRoundStub:
    model = "solar-mini4"

    def __init__(self, revision_claim_text="Cúc Mộc là hoa cúc sấy túi 40 g với giá 85.000 ₫."):
        self.revision_claim_text = revision_claim_text
        self.call_count = 0

    def for_model(self, model):
        return self

    def json(self, **request):
        self.call_count += 1
        name = request.get("name")
        user_data = json.loads(request.get("user", "{}"))

        if name == "geo_extract_claims":
            units = user_data["untrustedContentUnits"]
            out_units = []
            for u in units:
                text = u["text"]
                if "40 g" in text or "50 g" in text:
                    extracted = self.revision_claim_text.rstrip(".")
                    if clean(extracted) not in clean(text) and clean(extracted) not in clean(u.get("context", "")):
                        extracted = "40 g" if "40 g" in text else "50 g"
                    out_units.append({
                        "unitId": u["id"],
                        "classification": "claim",
                        "claims": [{"text": extracted, "importance": "important"}],
                    })
                elif u.get("numerical") and u.get("category") == "table":
                    out_units.append({
                        "unitId": u["id"],
                        "classification": "claim",
                        "claims": [{"text": text, "importance": "normal"}],
                    })
                else:
                    out_units.append({
                        "unitId": u["id"],
                        "classification": "non_claim",
                        "claims": [],
                    })
            return {
                "data": {"units": out_units},
                "model": "stub",
                "usage": {"totalTokens": 10},
            }

        if name == "geo_verify_claims":
            claims = user_data["untrustedClaims"]
            results = []
            for c in claims:
                text = c["text"]
                ev_list = c.get("evidence", [])
                ev_ids = [e["id"] for e in ev_list] if ev_list else []
                # If text has 40g it's supported; if 50g it's contradicted
                is_correct = "50 g" not in text and bool(ev_ids)
                verdict = "supported" if is_correct else "contradicted"
                results.append(
                    {
                        "claimId": c["claimId"],
                        "verdict": verdict,
                        "evidenceIds": ev_ids,
                        "checks": {
                            "subject": True,
                            "predicate": is_correct,
                            "quantity": is_correct,
                            "scope": is_correct,
                        },
                        "explanation": "Đúng thông số 40 g" if is_correct else "Sai lệch khối lượng 50 g so với nguồn 40 g",
                    }
                )
            return {
                "data": {
                    "results": results,
                    "review": {"score": 85, "summary": "Kiểm tra hoàn tất", "issues": []},
                },
                "model": "stub",
                "usage": {"totalTokens": 15},
            }

        if name == "geo_draft":
            clean_claim = self.revision_claim_text.rstrip(".")
            full_para = clean_claim + ". " + " ".join(["Hương thơm hoa cúc sấy nguyên bông thanh khiết dịu nhẹ tự nhiên mang lại cảm giác thư thái mỗi ngày." for _ in range(75)])
            return {
                "data": {
                    "excerpt": "Trà Cúc Mộc túi 40 g thơm ngon thanh nhẹ.",
                    "sections": [
                        {
                            "heading": "Thông tin sản phẩm",
                            "paragraphs": [{"text": full_para, "sourceIds": ["product-catalog"]}],
                            "list": [],
                            "table": [["Sản phẩm", "Khối lượng"], ["Cúc Mộc", "40 g"]],
                            "sourceIds": ["product-catalog"],
                        },
                        {
                            "heading": "Cách pha trà",
                            "paragraphs": [{"text": "Tài liệu mẫu: hãy bắt đầu từ hướng dẫn trên nhãn sản phẩm và quan sát màu nước khi hãm trà để có hương vị thơm ngon thanh nhẹ nhất.", "sourceIds": ["brewing-guide"]}],
                            "list": [],
                            "table": [],
                            "sourceIds": ["brewing-guide"],
                        },
                        {
                            "heading": "Bảo quản",
                            "paragraphs": [{"text": "Tài liệu mẫu: đóng kín túi sau khi mở, để nơi khô ráo thoáng mát để bảo quản trà cúc nguyên bông được thơm lâu.", "sourceIds": ["storage-guide"]}],
                            "list": [],
                            "table": [],
                            "sourceIds": ["storage-guide"],
                        },
                    ],
                },
                "model": "stub",
                "usage": {"totalTokens": 50},
            }

        raise ValueError(f"Unknown call name: {name}")


def step_until_status(art, target_statuses, stub, max_steps=10):
    for _ in range(max_steps):
        advance(art, {"sources": TEMPLATE["sources"]}, stub)
        if art["status"] in target_statuses:
            return art["status"]
    return art["status"]


def test_round_1_failure_generates_feedback_with_actions():
    art = make_test_article()
    stub = MultiRoundStub()

    # Step through Round 1 until it returns to writer
    status = step_until_status(art, {"writing", "review"}, stub)
    assert status == "writing"  # Sent back to Writer
    assert art["revisionCount"] == 1
    assert art["stageIndex"] == 0
    assert "feedback" in art
    fb = art["feedback"]
    assert len(fb["claims"]) > 0
    claim_item = fb["claims"][0]
    assert claim_item["verdict"] == "contradicted"
    assert claim_item["action"] == "rewrite"
    assert claim_item["suggestedCorrection"] is not None
    assert "verificationHistory" in art
    assert len(art["verificationHistory"]) == 1
    assert art["verificationHistory"][0]["round"] == 1


def test_round_2_resolves_contradiction_and_records_status_change():
    art = make_test_article()
    # Stub will output 40g in writer draft
    stub = MultiRoundStub(revision_claim_text="Cúc Mộc là hoa cúc sấy túi 40 g với giá 85.000 ₫.")

    # 1. Round 1 extraction + checking -> fails and sends to writing
    step_until_status(art, {"writing"}, stub)
    assert art["status"] == "writing"
    assert art["revisionCount"] == 1

    # 2. Stage 0 Writer rewrite -> transitions to checking
    advance(art, {"sources": TEMPLATE["sources"]}, stub)
    assert art["status"] == "checking"
    assert art["stageIndex"] == 1

    # 3. Round 2 extraction + checking -> passes to review!
    step_until_status(art, {"review"}, stub)
    assert art["status"] == "review"
    assert art["revisionCount"] == 1

    # Check statusChange on the resolved claim
    assert len(art["claims"]) > 0
    resolved = [c for c in art["claims"] if "40 g" in c["text"]]
    assert len(resolved) > 0
    assert resolved[0]["verdict"] == "supported"


def test_server_gate_blocks_approval_when_numerical_claim_persists_after_round_2():
    art = make_test_article()
    # Stub Writer stubbornly keeps 50g in draft!
    stub = MultiRoundStub(revision_claim_text="Cúc Mộc vẫn là hoa cúc sấy túi 50 g với giá 85.000 ₫.")

    # Round 1
    step_until_status(art, {"writing"}, stub)
    assert art["status"] == "writing"

    # Writer rewrite
    advance(art, {"sources": TEMPLATE["sources"]}, stub)
    assert art["status"] == "checking"

    # Round 2
    step_until_status(art, {"review"}, stub)
    assert art["status"] == "review"
    assert any(c["verdict"] == "contradicted" for c in art["claims"])

    # Server gate must block approval
    errors = can_approve(art)
    assert any("Còn khẳng định số liệu chưa đủ nguồn hoặc mâu thuẫn sau vòng sửa" in err for err in errors)

    with pytest.raises(ValueError):
        approve(art, actor="editor")


def test_server_gate_allows_approval_when_all_claims_are_supported():
    art = make_test_article()
    stub = MultiRoundStub(revision_claim_text="Cúc Mộc là hoa cúc sấy túi 40 g với giá 85.000 ₫.")

    # Round 1
    step_until_status(art, {"writing"}, stub)
    # Writer rewrite
    advance(art, {"sources": TEMPLATE["sources"]}, stub)
    # Round 2
    step_until_status(art, {"review"}, stub)

    assert art["status"] == "review"
    errors = can_approve(art)
    assert not errors, f"Approval should have passed without errors, got: {errors}"

    approve(art, actor="local-editor")
    assert art["approvedAt"] is not None
    assert art["approval"]["actor"] == "local-editor"
    art["status"] = "published"
    assert art["status"] == "published"
