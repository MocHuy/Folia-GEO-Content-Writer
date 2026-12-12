import copy
import pytest

from fastapi.testclient import TestClient

from backend.agent.content import approve, stamp_demo, touch
from backend.app import create_app
from backend.domains.authoring import build_refresh_proposal, apply_refresh_proposal


@pytest.mark.parametrize("changed,total,decision", [(2, 5, "rewrite"), (3, 10, "patch"), (0, 5, "keep")])
def test_patch_threshold_counts_body_paragraphs(changed, total, decision):
    article = dict(status="published", id="test", contentVersion=1, content=[
        dict(heading="Tea", paragraphs=["BAN tea"] * changed + ["tea"] * (total - changed),
             table=[["cell"] * 10])])
    proposal = build_refresh_proposal(article, [{"id": "source"}], {"forbidden": "BAN"})
    assert proposal["changedBlockRatio"] == changed / total
    assert proposal["decision"] == decision


@pytest.mark.parametrize("field", ["title", "excerpt"])
def test_metadata_patch_applies_exact_reviewed_value(field):
    article = dict(status="published", id="test", contentVersion=1,
                   title="Tea", excerpt="Fresh tea", content=[dict(heading="Tea", paragraphs=["Fresh tea"])])
    article[field] = "BAN tea"
    proposal = build_refresh_proposal(article, [{"id": "source"}], {"forbidden": "BAN"})
    assert proposal["decision"] == "patch"
    apply_refresh_proposal(article, proposal)
    assert article[field] == proposal["changes"][0]["after"] == "tea"


def _published_fixture(tmp_path):
    app = create_app(tmp_path / "workspace.json", tick_seconds=100)
    article = next(item for item in app.state.store.state["articles"] if item["id"] == "a3")
    web_source = copy.deepcopy(next(item for item in app.state.store.state["sources"] if item["id"] == "tea-guide"))
    web_source.update(id="refresh-web", origin="web", originalUrl="https://example.org/tea-guide")
    from backend.domains.knowledge.source_retrieval import snapshot
    web_source = snapshot({k: v for k, v in web_source.items() if k not in ('snapshotId', 'chunks', 'contentHash')})
    app.state.store.state["sources"].append(web_source)
    for source in article.get("evidenceSources", []):
        source["updatedAt"] = "2024-01-01T00:00:00Z"
        source["publishedAt"] = "2024-01-01T00:00:00Z"
        for chunk in source.get("chunks", []):
            chunk["fetchedAt"] = "2024-01-01T00:00:00Z"
            chunk["publishedAt"] = "2024-01-01T00:00:00Z"
    article["content"][0]["paragraphs"][0] += " Năm 2020, tỷ lệ thử nghiệm là 42%."
    touch(article)
    stamp_demo(article)
    approve(article, "fixture-reviewer")
    article["status"] = "published"
    return app


def _login(client, username="user"):
    assert client.post("/api/auth/login", json={"username": username, "password": "123"}).status_code == 200


def test_refresh_creates_patch_and_requires_explicit_approval(tmp_path):
    app = _published_fixture(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        before = client.get("/api/articles/a3").json()
        response = client.post("/api/articles/a3/refresh", json={
            "contentVersion": before["contentVersion"],
            "contentHash": before["contentHash"],
        })
        assert response.status_code == 200
        proposal = response.json()["refreshProposal"]
        assert proposal["decision"] == "patch"
        assert proposal["status"] == "pending"
        assert client.get("/api/articles/a3").json()["status"] == "published"

        _login(client, "user2")
        for body, status in [({}, 409), ({"proposalId": proposal["id"], "content": []}, 400)]:
            assert client.post("/api/articles/a3/refresh-approve", json=body).status_code == status
        assert client.get("/api/articles/a3").json()["content"] == before["content"]
        approved = client.post("/api/articles/a3/refresh-approve", json={"proposalId": proposal["id"]})
        assert approved.status_code == 200
        result = approved.json()
        assert result["status"] == "review"
        assert result["refreshState"] == "applied_pending_review"
        assert len(result["versions"]) >= 1
        assert "Năm 2020" not in result["content"][0]["paragraphs"][0]

        _login(client)
        revisions = client.get("/api/articles/a3/revisions").json()
        old = next(item for item in revisions["items"] if item["contentVersion"] == before["contentVersion"]
                   and item["contentHash"] == before["contentHash"])
        restored = client.post("/api/articles/a3/refresh-restore", json={"revisionId": old["revisionId"]})
        assert restored.status_code == 200
        assert restored.json()["refreshState"] == "restored_pending_review"
        assert restored.json()["status"] == "review"
        assert restored.json()["content"] == before["content"]
        assert restored.json()["contentHash"] == old["contentHash"]
        assert restored.json()["contentVersion"] > result["contentVersion"]


def test_refresh_rewrite_stops_until_writer_supplies_content(tmp_path):
    app = _published_fixture(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        before = client.get("/api/articles/a3").json()
        response = client.post("/api/articles/a3/refresh", json={
            "contentVersion": before["contentVersion"],
            "contentHash": before["contentHash"],
            "targetPrompts": [{"id": "new", "text": "cách bảo quản trà lạnh"}],
        })
        proposal = response.json()["refreshProposal"]
        assert response.status_code == 200
        assert proposal["decision"] == "rewrite"
        assert proposal["requiresWriter"] is True

        _login(client, "user2")
        blocked = client.post("/api/articles/a3/refresh-approve", json={"proposalId": proposal["id"]})
        assert blocked.status_code == 409
        assert client.get("/api/articles/a3").json()["status"] == "published"

        _login(client)
        replacement = "Cách bảo quản trà lạnh cần được kiểm tra theo nguồn mới."
        staged = client.post("/api/articles/a3/refresh", json={
            "proposalId": proposal["id"], "edits": {"content.0.paragraphs.0": replacement},
            "reason": "Bổ sung câu trả lời cho prompt mới.",
        }).json()
        assert staged["content"] == before["content"]
        candidate = staged["refreshProposal"]
        assert candidate["id"] != proposal["id"]
        assert candidate["changes"][0]["after"] == replacement
        _login(client, "user2")
        assert client.post("/api/articles/a3/refresh-approve", json={"proposalId": proposal["id"]}).status_code == 409
        applied = client.post("/api/articles/a3/refresh-approve", json={
            "proposalId": candidate["id"],
        })
        assert applied.status_code == 200
        assert applied.json()["status"] == "review"
        assert applied.json()["content"][0]["paragraphs"][0] == replacement


def test_refresh_reject_keeps_published_article(tmp_path):
    app = _published_fixture(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        _login(client)
        before = client.get("/api/articles/a3").json()
        proposal = client.post("/api/articles/a3/refresh", json={
            "contentVersion": before["contentVersion"],
            "contentHash": before["contentHash"],
        }).json()["refreshProposal"]
        _login(client, "user2")
        rejected = client.post("/api/articles/a3/refresh-reject", json={
            "proposalId": proposal["id"],
            "reason": "Nguồn mới chưa đủ tin cậy",
        })
        assert rejected.status_code == 200
        result = rejected.json()
        assert result["status"] == "published"
        assert result["refreshProposal"]["status"] == "rejected"
        assert result["contentVersion"] == before["contentVersion"]
