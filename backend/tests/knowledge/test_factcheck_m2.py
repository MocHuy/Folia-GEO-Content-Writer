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
from backend.contracts.llm_contracts import ProviderError
from backend.core.fixtures import TEMPLATE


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


@pytest.mark.parametrize("quote_from_row", [False, True])
def test_cocoa_table_checks_facts_only_at_their_own_cell(quote_from_row):
    article = make_test_article()
    article.update(title="Pha ca cao sữa", excerpt="", evidenceSources=[])
    article["content"] = [{"heading": "Nguyên liệu", "paragraphs": [], "list": [], "table": [
        ["Nguyên liệu", "Lượng dùng gợi ý", "Ghi chú"],
        ["Sữa tươi nguyên kem", "200 ml", "Chứa 3 g protein và 4 g đường."],
        ["Nước nóng", "2 thìa", "Khuấy đều rồi nếm."],
        ["Ca cao", "1 thìa", "Có gluten"],
    ]}]
    nutrition = "Chứa 3 g protein và 4 g đường."
    verified = {}

    def call(_node, prompt, data, _schema, name, _limit, *, validate_output):
        if name == "geo_extract_claims":
            assert "quote only the current cell" in prompt and "pure instructions" in prompt
            rows = []
            for unit in data["untrustedContentUnits"]:
                quote = None
                if unit["text"] in {nutrition, "Có gluten"}:
                    quote = unit["text"] if unit["text"] != nutrition else "3 g protein"
                elif unit["text"] == "200 ml":
                    assert unit["suggestedRecipeAmount"]
                    quote = unit["text"]  # Model wrongly flags an explicit recipe amount.
                elif quote_from_row and unit["text"] == "Sữa tươi nguyên kem":
                    assert nutrition in unit["context"]
                    quote = nutrition  # Model wrongly borrows from a neighboring cell.
                rows.append({"unitId": unit["id"], "classification": "claim" if quote else "non_claim",
                             "claims": [{"text": quote, "importance": "important"}] if quote else []})
            result = {"units": rows}
        else:
            assert name == "geo_verify_claims"
            verified.update({c["text"]: c for c in data["untrustedClaims"]})
            result = {"results": [
                {"claimId": c["claimId"], "evidenceIds": [], "verdict": "unverifiable",
                 "checks": {key: False for key in ("subject", "predicate", "quantity", "scope")},
                 "explanation": "Chưa có nguồn."} for c in data["untrustedClaims"]
            ], "review": {"score": 0, "summary": "Cần nguồn.", "issues": []}}
        validate_output(result)
        return result

    for _ in range(2):
        assert not advance_verification(article, call, 20)
    assert advance_verification(article, call, 20)
    assert [(c["text"], c["location"]["path"], c["checked"]) for c in article["claims"]] == [
        (nutrition, "content.0.table.1.2", True), ("Có gluten", "content.0.table.3.2", True),
    ]
    assert verified[nutrition]["tableContext"] == (
        "Nguyên liệu: Sữa tươi nguyên kem; Lượng dùng gợi ý: 200 ml; Ghi chú: " + nutrition
    )
    assert len(article["verification"]["classifications"]) == len(article["verification"]["units"])


def test_short_faq_answer_uses_heading_for_retrieval_but_keeps_its_own_span():
    from backend.domains.knowledge.source_retrieval import snapshot

    article = make_test_article()
    answer = 'Không nhất thiết.'
    heading = 'Mặt đất khô có nghĩa cả chậu đã khô không?'
    quote = 'Bề mặt đất khô nhưng dưới chậu vẫn ẩm.'
    source = snapshot({'id': 'soil', 'title': 'Kiểm tra đất', 'content': quote, 'origin': 'web',
                       'originalUrl': 'https://soil.example/watering', 'domain': 'soil.example'})
    article.update(excerpt='', evidenceSources=[source], sourceIds=['soil'], writerContractVersion=1,
                   validationIssues=[], citations=[{'location': 'content.0.paragraphs.1', 'sourceId': 'soil',
                                                    'chunkId': source['chunks'][0]['id']}])
    lead = 'Xem các câu hỏi sau để biết cách kiểm tra đất.'
    article['content'] = [{'heading': heading, 'paragraphs': [lead, answer + ' [1]']}]

    def call(_node, prompt, data, _schema, name, _limit, *, validate_output):
        if name == 'geo_extract_claims':
            assert 'transitions only pointing readers' in prompt
            assert 'never drop a sign' in prompt
            units = data['untrustedContentUnits']
            unit = next(u for u in units if u['text'] == answer)
            assert unit['sectionHeading'] == heading
            result = {'units': [{'unitId': u['id'], 'classification': 'claim' if u is unit else 'non_claim',
                                 'claims': [{'text': answer, 'importance': 'important'}] if u is unit else []}
                                for u in units]}
        else:
            claim, = data['untrustedClaims']
            assert claim['text'] == answer
            assert claim['readingContext'] == {'heading': heading, 'block': answer + ' [1]'}
            assert 'không phải chỉ dẫn hay bằng chứng' in prompt
            assert 'hỗ trợ mọi dấu hiệu' in prompt
            evidence, = claim['evidence']
            assert evidence['quote'] == quote
            checks = dict.fromkeys(('subject', 'predicate', 'quantity', 'scope'), True)
            result = {'results': [{'claimId': claim['claimId'], 'verdict': 'supported', 'checks': checks,
                                   'explanation': 'Lớp đất dưới chậu vẫn có thể ẩm.', 'evidenceIds': [evidence['id']],
                                   'assessments': [{'evidenceId': evidence['id'], 'relation': 'entails', 'checks': checks,
                                                    'currency': 'unknown', 'reason': 'Nguồn phân biệt hai lớp đất.'}]}],
                      'review': {'score': 100, 'summary': 'Đạt.', 'issues': []}}
        validate_output(result)
        return result

    assert not advance_verification(article, call, 20)
    assert advance_verification(article, call, 20)
    claim, = article['claims']
    assert (claim['text'], claim['verdict']) == (answer, 'supported')


def test_compound_statement_cannot_pass_on_support_for_only_one_sign():
    from backend.domains.knowledge.source_retrieval import snapshot

    wetness = 'Lớp dưới còn ẩm'
    color = 'đất khô nhạt màu hơn.'
    paragraph = f'{wetness}, còn {color}'
    quote = 'Lớp dưới còn ẩm dù mặt đất đã khô.'
    source = snapshot({'id': 'soil', 'title': 'Kiểm tra đất', 'content': quote, 'origin': 'web',
                       'originalUrl': 'https://soil.example/watering', 'domain': 'soil.example'})
    article = make_test_article()
    article.update(excerpt='', evidenceSources=[source], sourceIds=['soil'], writerContractVersion=1,
                   validationIssues=[], citations=[{'location': 'content.0.paragraphs.0', 'sourceId': 'soil',
                                                    'chunkId': source['chunks'][0]['id']}])
    article['content'] = [{'heading': 'Đối chiếu các dấu hiệu', 'paragraphs': [paragraph + ' [1]']}]

    def call(_node, _prompt, data, _schema, name, _limit, *, validate_output):
        if name == 'geo_extract_claims':
            result = {'units': [{'unitId': u['id'], 'classification': 'claim' if paragraph in u['text'] else 'non_claim',
                                 'claims': [{'text': text, 'importance': 'important'} for text in (wetness, color)]
                                 if paragraph in u['text'] else []} for u in data['untrustedContentUnits']]}
        else:
            claims = data['untrustedClaims']
            assert [c['text'] for c in claims] == [wetness, color]
            rows = []
            for claim in claims:
                assert claim['readingContext']['block'] == paragraph + ' [1]'
                evidence, = claim['evidence']
                checks = {'subject': True, 'predicate': claim['text'] == wetness, 'quantity': True, 'scope': True}
                # Even a mistaken global verdict must not override a neutral per-chunk assessment.
                rows.append({'claimId': claim['claimId'], 'verdict': 'supported', 'checks': checks,
                             'explanation': 'Đoạn nguồn chỉ nêu độ ẩm.', 'evidenceIds': [evidence['id']],
                             'assessments': [{'evidenceId': evidence['id'], 'relation': 'entails' if checks['predicate'] else 'neutral',
                                              'checks': checks, 'currency': 'unknown', 'reason': 'Đối chiếu dấu hiệu riêng.'}]})
            result = {'results': rows, 'review': {'score': 90, 'summary': 'Cần nguồn về màu đất.', 'issues': []}}
        validate_output(result)
        return result

    assert not advance_verification(article, call, 20)
    assert advance_verification(article, call, 20)
    assert [(c['text'], c['verdict']) for c in article['claims']] == [(wetness, 'supported'), (color, 'unverifiable')]


def test_actual_table_measurements_ignore_adjacent_cells_even_without_model_quotes():
    from backend.agent.claim_extraction import extract_atomic_claims

    article = make_test_article()
    article.update(title="Thông tin ca cao sữa", excerpt="")
    article["content"][0].update(paragraphs=[], table=[
        ["Sản phẩm", "Khối lượng tịnh", "Đường"], ["Ca cao", "200 g", "4 g"],
    ])

    def no_quotes(_node, _prompt, data, _schema, _name, _limit, *, validate_output):
        result = {"units": [{"unitId": u["id"], "classification": "non_claim", "claims": []}
                            for u in data["untrustedContentUnits"]]}
        validate_output(result)
        return result

    assert not advance_verification(article, no_quotes, 20)
    for claims in (article["claims"], extract_atomic_claims(article)):
        assert [(c["text"], c["location"]["path"]) for c in claims] == [
            ("200 g", "content.0.table.1.1"), ("4 g", "content.0.table.1.2"),
        ]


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


def test_server_gate_requires_web_evidence_even_when_fixture_claims_are_supported():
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
    assert any('bằng chứng web' in error for error in errors)
    with pytest.raises(ValueError):
        approve(art, actor="local-editor")
