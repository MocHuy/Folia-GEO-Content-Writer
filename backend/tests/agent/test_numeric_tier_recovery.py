"""Regression tests for multi-location numeric_tier collection, Bé Lứt targeted rescue, and calendar isolation."""

from __future__ import annotations

import copy

import pytest

from backend.agent.run_budget import DEFAULT_RUN_CALLS, STAGE_LIMITS
from backend.agent.workflow import advance
from backend.agent.writer_contracts import forbidden_numeric_summary, validate_numeric_repair
from backend.api.errors import ApiError
from backend.contracts.llm_contracts import ProviderError
from backend.domains.editorial.content_calendar import queue_next
from backend.storage.workspace import Store


def _tier_b_source():
    return {
        "id": "src-1",
        "title": "Hướng dẫn bù nước sau tập",
        "domain": "suckhoe.example.vn",
        "trustTier": "B",
        "effectiveTrustTier": "B",
        "chunks": [
            {
                "id": "c1",
                "quote": "Khi tập luyện cường độ cao kéo dài, cơ thể cần bổ sung nước và điện giải hợp lý.",
            }
        ],
    }


def _unsupported_numeric_claims():
    return [
        {
            "id": "c-excerpt",
            "text": "Chỉ khi tập cường độ cao kéo dài hơn 90 phút thì mới cần đồ uống thể thao.",
            "verdict": "unverifiable",
            "abstainReason": "tier_insufficient",
            "location": {"path": "excerpt.sentence.0"},
        },
        {
            "id": "c-body",
            "text": "Nước dừa tươi 240 ml chứa khoảng 60 calo giúp bù khoáng tự nhiên.",
            "verdict": "unverifiable",
            "abstainReason": "tier_insufficient",
            "location": {"path": "content.0.paragraphs.0.sentence.0"},
        },
    ]


def test_validate_numeric_repair_reports_all_violating_paths_in_one_error():
    sources = [_tier_b_source()]
    claims = _unsupported_numeric_claims()
    draft = {
        "excerpt": {
            "text": "Chỉ khi tập cường độ cao kéo dài hơn 90 phút thì mới cần đồ uống thể thao.",
            "citations": [{"sourceId": "src-1", "chunkId": "c1"}],
        },
        "sections": {
            "s1": {
                "heading": "Lựa chọn đồ uống",
                "answer_first": {"text": "Ưu tiên nước lọc hoặc đồ uống ít đường.", "citations": [{"sourceId": "src-1", "chunkId": "c1"}]},
                "paragraphs": [
                    {
                        "text": "Nước dừa tươi 240 ml chứa khoảng 60 calo giúp bù khoáng tự nhiên.",
                        "citations": [{"sourceId": "src-1", "chunkId": "c1"}],
                    }
                ],
                "list": [],
                "table": None,
            }
        },
        "faq": {
            "faq-1": {
                "question": "Khi nào cần đồ uống thể thao?",
                "text": "Chỉ khi tập cường độ cao kéo dài hơn 90 phút thì mới cần đồ uống thể thao.",
                "citations": [{"sourceId": "src-1", "chunkId": "c1"}],
            }
        },
    }

    with pytest.raises(ProviderError) as exc:
        validate_numeric_repair(draft, sources, claims)

    assert exc.value.code == "invalid_output"
    paths = [d["path"] for d in exc.value.details]
    assert "excerpt.text" in paths
    assert "sections.s1.paragraphs.0.text" in paths
    assert "faq.faq-1.text" in paths
    assert all(d["rule"] == "numeric_tier" for d in exc.value.details)
    summary = forbidden_numeric_summary(claims)
    assert any(any("90" in n for n in item["numbers"]) for item in summary)
    assert any(any("240" in n for n in item["numbers"]) and any("60" in n for n in item["numbers"]) for item in summary)


def test_supervisor_rescues_writer_numeric_tier_via_targeted_field_repair():
    from backend.tests.agent.test_n4_writer import numeric_case

    data, bad_raw = numeric_case("C")
    bad_raw["excerpt"]["text"] = "Nên pha 250 ml nước ấm để cảm nhận trọn vị."
    bad_raw["sections"]["prepare"]["paragraphs"][0]["text"] = "Nên pha 250 ml nước ấm trong bước chuẩn bị."
    article = {
        "id": "art-numeric-rescue",
        "title": data["outline"]["title"],
        "requestedTopic": data["outline"]["title"],
        "keyword": data["outline"]["primary_keyword"],
        "intent": "informational",
        "engine": "ai",
        "model": "stub",
        "status": "writing",
        "stageIndex": 0,
        "progress": 25,
        "runCallCount": 1,
        "revisionCount": 1,
        "brandSnapshot": {"name": "Hiên Trà", "description": "Thương hiệu trà thảo mộc", "audience": "Người yêu trà", "voice": "Tự nhiên", "tagline": "", "forbidden": ""},
        "targetPrompts": copy.deepcopy(data["outline"]["target_prompts"]),
        "outline": copy.deepcopy(data["outline"]),
        "evidenceSources": copy.deepcopy(data["sources"]),
        "sourceIds": [s["id"] for s in data["sources"]],
        "content": [
            {"id": "prepare", "heading": data["outline"]["sections"][0]["heading"], "paragraphs": ["Nên pha 250 ml nước ấm."]},
        ],
        "excerpt": "Nên pha 250 ml nước ấm.",
        "claims": [
            {
                "id": "c-num-1",
                "text": "Nên pha 250 ml nước ấm.",
                "verdict": "unverifiable",
                "abstainReason": "tier_insufficient",
                "location": {"path": "excerpt.sentence.0"},
            },
            {
                "id": "c-num-2",
                "text": "Nên pha 250 ml nước ấm.",
                "verdict": "unverifiable",
                "abstainReason": "tier_insufficient",
                "location": {"path": "content.0.paragraphs.0.sentence.0"},
            },
        ],
        "writerBatchSize": 10,
        "trace": [],
    }

    calls = []

    class _StubClient:
        model = "stub"
        models = ["stub"]
        provider = "stub"

        def for_model(self, _model):
            return self

        def json(self, system, user, schema, name, maxTokens=1000, **kwargs):
            calls.append(name)
            if name == "geo_draft":
                return {"data": copy.deepcopy(bad_raw), "model": "stub", "usage": {"totalTokens": 100}}
            if name == "geo_draft_numeric_repair":
                # Only rewrite the exact offending string fields qualitatively without digits
                props = schema["properties"]
                assert "excerpt.text" in props
                assert "sections.prepare.paragraphs.0.text" in props
                repaired = {
                    "excerpt.text": "Pha trà với lượng nước ấm vừa đủ giúp cảm nhận trọn vị thảo mộc.",
                    "sections.prepare.paragraphs.0.text": "Dùng lượng nước ấm phù hợp theo khẩu vị ở bước chuẩn bị.",
                }
                return {"data": {k: repaired[k] for k in props}, "model": "stub", "usage": {"totalTokens": 40}}
            raise AssertionError(f"Unexpected LLM call: {name}")

    advance(article, {"articles": [article], "sources": data["sources"]}, _StubClient())

    assert calls == ["geo_draft", "geo_draft_numeric_repair"]
    assert article["status"] != "failed"
    assert article["stageIndex"] == 1
    assert "250" not in article["excerpt"]
    assert all("250" not in p for sec in article["content"] for p in sec.get("paragraphs", []))
    assert any(ev.get("node") == "supervisor" and ev.get("action") == "revise_content" for ev in article.get("trace", []))


def test_verification_stage_budget_supports_multi_round_supervisor_loop():
    assert STAGE_LIMITS["verification"] >= 120
    assert DEFAULT_RUN_CALLS >= 24


def test_content_calendar_queue_next_isolates_per_item_quota_errors(tmp_path):
    store = Store(str(tmp_path / "cal.sqlite3"))
    store.state["articles"] = []
    store.state["contentCalendars"] = [
        {
            "id": "cal-1",
            "status": "running",
            "engine": "ai",
            "startedBy": "folia_demo",
            "events": [],
            "items": [
                {
                    "id": "it-1",
                    "articleId": "art-cal-1",
                    "title": "Chủ đề lịch số một cho kiểm thử",
                    "keyword": "chủ đề một",
                    "intent": "informational",
                    "targetPrompt": {"id": "p1", "text": "Chủ đề lịch số một là gì?"},
                    "status": "todo",
                    "checkpoint": None,
                },
                {
                    "id": "it-2",
                    "articleId": "art-cal-2",
                    "title": "Chủ đề lịch số hai cho kiểm thử",
                    "keyword": "chủ đề hai",
                    "intent": "informational",
                    "targetPrompt": {"id": "p2", "text": "Chủ đề lịch số hai là gì?"},
                    "status": "todo",
                    "checkpoint": None,
                },
            ],
        }
    ]
    store.save()

    class _QuotaArticles:
        def __init__(self):
            self.calls = 0

        def prepare(self, payload, ai, user, *, article_id=None):
            self.calls += 1
            if self.calls == 2:
                raise ApiError(429, "Quota reached on second item")
            return {
                "id": article_id,
                "title": payload["title"],
                "status": "researching",
                "stageIndex": -1,
                "progress": 2,
                "runCallCount": 0,
            }

    class _FakeAI:
        model = "solar-pro4"
        models = ["solar-pro4"]

    queue_next(store, _QuotaArticles(), _FakeAI(), {"researching", "writing", "checking"})
    # Item 1 MUST remain committed even though item 2 hit 429!
    assert [a["id"] for a in store.state["articles"]] == ["art-cal-1"]
    assert store.state["contentCalendars"][0]["items"][0]["status"] != "todo"
    assert store.state["contentCalendars"][0]["items"][1]["status"] == "todo"
