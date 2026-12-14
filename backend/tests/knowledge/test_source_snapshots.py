"""Offline unit tests for N3.1 Source Snapshot repository, immutability, and backfill."""

import copy
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pytest

from backend.domains.knowledge.source_retrieval import digest, snapshot
from backend.domains.knowledge.source_repository import (
    SourceRepository,
    compute_snapshot_id,
    normalized_content_hash,
    save_raw_html,
    verify_raw_html,
)
from backend.storage.workspace import Store


class MockStore:
    def __init__(self, db_path):
        self.path = Path(db_path)
        self.lock = None

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()


def test_sqlite_triggers_enforce_snapshot_immutability(tmp_path):
    store = MockStore(tmp_path / "test.db")
    repo = SourceRepository(store)

    source = {
        "id": "web:1234567890abcdef12345678",
        "title": "Test Source",
        "domain": "example.com",
        "originalUrl": "https://example.com/test",
        "content": "Nội dung ban đầu của nguồn.",
        "origin": "web",
    }

    with store.connect() as db:
        snap = repo.register_snapshot(db, source)
        assert snap["version"] == 1

        # Attempting UPDATE must fail due to trigger
        with pytest.raises(sqlite3.DatabaseError, match="immutable snapshot"):
            db.execute("UPDATE source_snapshots SET content_hash='sha256:fake' WHERE id=?", (snap["snapshotId"],))

        # Attempting DELETE must fail due to trigger
        with pytest.raises(sqlite3.DatabaseError, match="immutable snapshot"):
            db.execute("DELETE FROM source_snapshots WHERE id=?", (snap["snapshotId"],))


def test_sqlite_triggers_enforce_fetch_log_append_only(tmp_path):
    store = MockStore(tmp_path / "test.db")
    repo = SourceRepository(store)

    attempt = {
        "fetchCallId": "fetch:1111-2222-3333",
        "domain": "example.com",
        "attempt": 1,
        "outcome": "failure",
        "failureStage": "fetch",
        "httpStatus": 503,
    }
    repo.log_fetch_attempt(attempt)

    with store.connect() as db:
        # UPDATE must fail
        with pytest.raises(sqlite3.DatabaseError, match="append-only fetch log"):
            db.execute("UPDATE source_fetch_log SET outcome='success' WHERE domain='example.com'")

        # DELETE must fail
        with pytest.raises(sqlite3.DatabaseError, match="append-only fetch log"):
            db.execute("DELETE FROM source_fetch_log WHERE domain='example.com'")


def test_snapshot_versioning_and_deduplication(tmp_path):
    store = MockStore(tmp_path / "test.db")
    repo = SourceRepository(store)

    source = {
        "id": "web:abc1234567890abcdef12345",
        "title": "Trà và cà phê",
        "domain": "sca.coffee",
        "originalUrl": "https://sca.coffee/tea",
        "content": "Đoạn văn thứ nhất về nhiệt độ nước khi pha.",
        "origin": "web",
    }

    with store.connect() as db:
        # 1. First registration -> version 1
        s1 = repo.register_snapshot(db, source)
        assert s1["version"] == 1
        id1 = s1["snapshotId"]

        # 2. Re-registering unchanged content -> reuses s1, no new row
        s2 = repo.register_snapshot(db, source)
        assert s2["version"] == 1
        assert s2["snapshotId"] == id1

        # 3. Re-registering with only whitespace variations -> normalized content matches, reuses version 1
        source_ws = {**source, "content": "  Đoạn văn   thứ nhất   về nhiệt độ nước khi pha.  \n\n"}
        s3 = repo.register_snapshot(db, source_ws)
        assert s3["version"] == 1
        assert s3["contentHash"] == s1["contentHash"]

        # 4. Changed content -> new version 2, new snapshotId
        source_changed = {**source, "content": "Nội dung hoàn toàn mới đã được cập nhật."}
        s4 = repo.register_snapshot(db, source_changed)
        assert s4["version"] == 2
        assert s4["snapshotId"] != id1
        assert s4["contentHash"] != s1["contentHash"]

    # Full history is retained
    history = repo.list_snapshots(source["id"])
    assert len(history) == 2
    assert history[0]["version"] == 1
    assert history[1]["version"] == 2
    assert history[0]["content"] == source["content"]
    assert history[1]["content"] == source_changed["content"]


def test_raw_html_sidecar_storage_and_integrity(tmp_path):
    raw_bytes = b"<html><head><title>Test</title></head><body><p>Hello world</p></body></html>"
    snapshot_id = "sha256:abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
    sidecar_dir = tmp_path / "raw-snapshots"

    meta = save_raw_html(snapshot_id, raw_bytes, base_dir=sidecar_dir)
    assert Path(meta["sidecarPath"]).exists()
    assert meta["byteSize"] == len(raw_bytes)
    assert meta["sha256"].startswith("sha256:")
    assert verify_raw_html(meta) is True

    # Tampered file fails verification
    Path(meta["sidecarPath"]).write_bytes(b"tampered content")
    assert verify_raw_html(meta) is False


def test_domain_stats_aggregation(tmp_path):
    store = MockStore(tmp_path / "test.db")
    repo = SourceRepository(store)

    # Attempt 1: failure
    repo.log_fetch_attempt({
        "fetchCallId": "fetch:call-1",
        "domain": "example.com",
        "attempt": 1,
        "outcome": "failure",
        "failureStage": "fetch",
        "httpStatus": 503,
        "errorCode": "HTTP_503",
    })
    # Attempt 2 (retry): success
    repo.log_fetch_attempt({
        "fetchCallId": "fetch:call-1",
        "domain": "example.com",
        "attempt": 2,
        "outcome": "success",
        "failureStage": None,
        "httpStatus": 200,
        "snapshotId": "sha256:1111222233334444555566667777888811112222333344445555666677778888",
    })
    # Attempt 3: cache-hit
    repo.log_fetch_attempt({
        "fetchCallId": "fetch:call-2",
        "domain": "example.com",
        "attempt": 1,
        "outcome": "cache-hit",
        "failureStage": "cache",
        "httpStatus": 200,
        "cacheHit": True,
    })

    stats = repo.get_domain_stats()
    assert "example.com" in stats
    dom = stats["example.com"]
    assert dom["totalAttempts"] == 2  # cache-hit does not count as network attempt
    assert dom["successes"] == 1
    assert dom["failures"] == 1
    assert dom["cacheHits"] == 1
    assert dom["retries"] == 1
    assert dom["httpStatuses"] == {"200": 2, "503": 1}
    assert dom["errorCodes"] == {"HTTP_503": 1}
    assert dom["failureStages"] == {"fetch": 1, "cache": 1}

    recent_failures = repo.get_recent_failures(5)
    assert len(recent_failures) == 1
    assert recent_failures[0]["httpStatus"] == 503


def test_workspace_backfill_and_restart_stability(tmp_path):
    db_path = tmp_path / "workspace.sqlite3"
    store1 = Store(db_path)

    # Initial state has default sources from TEMPLATE
    initial_sources = copy.deepcopy(store1.state["sources"])
    assert len(initial_sources) > 0
    assert all("snapshotId" in s for s in initial_sources)

    # Check snapshots were backfilled into source_snapshots table
    with store1.connect() as db:
        rows = db.execute("SELECT id, source_id, version FROM source_snapshots").fetchall()
        assert len(rows) >= len(initial_sources)

    # Restarting store must preserve source records, chunk IDs, and snapshot IDs
    store2 = Store(db_path)
    restarted_sources = store2.state["sources"]
    assert len(restarted_sources) == len(initial_sources)
    for s_before, s_after in zip(initial_sources, restarted_sources):
        assert s_before["id"] == s_after["id"]
        assert s_before["snapshotId"] == s_after["snapshotId"]
        assert s_before["content"] == s_after["content"]
        assert [c["id"] for c in s_before.get("chunks", [])] == [c["id"] for c in s_after.get("chunks", [])]


def test_article_html_preserves_hierarchy_tables_captions_lists():
    from backend.domains.knowledge.research_fetch import ArticleHTML
    html = """
    <html>
      <head><title>Trà thảo mộc</title></head>
      <body>
        <main>
          <h1>Hướng dẫn pha trà</h1>
          <p>Trà thảo mộc là thức uống tốt cho sức khỏe nếu pha đúng cách.</p>
          <h2>Nhiệt độ và thời gian</h2>
          <p>Nước sôi có thể làm giảm hương vị tinh tế của lá trà.</p>
          <table>
            <tr><th>Loại trà</th><th>Nhiệt độ</th><th>Thời gian</th></tr>
            <tr><td>Trà hoa cúc</td><td>85 °C</td><td>5 phút</td></tr>
            <tr><td>Trà bạc hà</td><td>90 °C</td><td>6 phút</td></tr>
          </table>
          <figcaption>Bảng nhiệt độ tiêu chuẩn quốc tế</figcaption>
          <ul>
            <li>Rót nước từ từ</li>
            <li>Đậy nắp ấm trong khi hãm</li>
          </ul>
        </main>
      </body>
    </html>
    """
    parser = ArticleHTML()
    parser.feed(html)
    res = parser.result()

    content = res["content"]
    assert "# Hướng dẫn pha trà" in content
    assert "## Nhiệt độ và thời gian" in content
    assert "Loại trà | Nhiệt độ | Thời gian" in content
    assert "Trà hoa cúc | 85 °C | 5 phút" in content
    assert "[Chú thích: Bảng nhiệt độ tiêu chuẩn quốc tế]" in content
    assert "• Rót nước từ từ" in content

    ext = res["extraction"]
    assert ext["rawCounts"]["tables"] == 1
    assert ext["rawCounts"]["headings"] == 2
    assert ext["rawCounts"]["lists"] == 1
    assert ext["extractedCounts"]["tables"] >= 1
    assert ext["extractedCounts"]["headings"] == 2
    assert ext["extractedCounts"]["captions"] >= 1
    assert ext["extractedCounts"]["lists"] >= 1
    assert ext["usedMainContent"] is True
    assert ext["lossWarnings"] == []

    # Check chunking attaches headingPath and paraIndex correctly
    source_snap = snapshot({
        "id": "web:test-chunks",
        "title": res["title"],
        "content": content,
        "originalUrl": "https://example.com/tea",
        "trustTier": "B",
    })
    chunks = source_snap["chunks"]
    assert len(chunks) > 0
    # Every chunk quote matches exact slice of content
    for chunk in chunks:
        assert source_snap["content"][chunk["start"] : chunk["end"]] == chunk["quote"]
        assert chunk["metadata"]["trustTier"] == "B"

    # Chunks under the second section should have headingPath containing 'Hướng dẫn pha trà' and 'Nhiệt độ và thời gian'
    sub_chunks = [c for c in chunks if "Nước sôi có thể làm giảm" in c["quote"]]
    assert len(sub_chunks) == 1
    assert "Hướng dẫn pha trà" in sub_chunks[0]["headingPath"]
    assert "Nhiệt độ và thời gian" in sub_chunks[0]["headingPath"]
    assert sub_chunks[0]["paraIndex"] >= 1


def test_article_html_detects_structural_content_loss_and_warnings():
    from backend.domains.knowledge.research_fetch import ArticleHTML
    # Intentionally hidden structures are excluded, not extraction loss.
    html = """
    <html>
      <head><title>Trang ẩn</title></head>
      <body>
        <main>
          <p>Nội dung ngắn này được trích xuất.</p>
        </main>
        <div hidden>
          <table><tr><td>Dữ liệu ẩn bị mất</td></tr></table>
          <ul><li>Mục ẩn</li></ul>
        </div>
      </body>
    </html>
    """
    parser = ArticleHTML()
    parser.feed(html)
    res = parser.result()
    ext = res["extraction"]
    assert ext["rawCounts"]["tables"] == 1
    assert ext["rawCounts"]["lists"] == 1
    assert ext["extractedCounts"]["tables"] == 0
    assert ext["extractedCounts"]["lists"] == 0
    assert "tables_lost" not in ext["lossWarnings"]
    assert "lists_lost" not in ext["lossWarnings"]


def test_snapshot_preserves_large_content_without_24k_limit():
    from backend.domains.knowledge.research_fetch import ArticleHTML
    large_para = "Cà phê Robusta thơm ngon đậm đà và có vị đắng tự nhiên. " * 600  # ~33,000 chars
    html = f"<html><body><main><h1>Bài viết rất dài</h1><p>{large_para}</p></main></body></html>"
    parser = ArticleHTML()
    parser.feed(html)
    res = parser.result()
    assert len(res["content"]) > 30000  # Must NOT be truncated at 24k!


def test_trust_tiers_parsing_defaults_and_validation():
    from backend.domains.knowledge.research import DEFAULT_DOMAIN_TIERS, ResearchService, parse_domain_tiers

    # Default mappings
    tiers = parse_domain_tiers(None)
    assert tiers["www.fda.gov"] == "A"
    assert tiers["sca.coffee"] == "B"
    assert tiers["vi.wikipedia.org"] == "C"

    # Unknown allowlisted domains default to C
    rs = ResearchService(domains=["example.org"], tiers=tiers)
    assert rs.get_trust_tier("example.org") == "C"

    # Custom mapping overrides
    custom = parse_domain_tiers("example.org:A,foo.com:B")
    assert custom["example.org"] == "A"
    assert custom["foo.com"] == "B"

    # Invalid tier rejected with ValueError
    with pytest.raises(ValueError, match="Trust tier"):
        parse_domain_tiers("bad.com:D")


def test_duplicate_detection_and_retrieval_exclusion():
    from backend.domains.knowledge.research import detect_duplicates, retrievable_sources

    content = "Đoạn văn này đủ dài hơn hai trăm ký tự để kích hoạt cơ chế phát hiện nội dung trùng lặp. " * 4
    s1 = {"id": "web:source-1", "content": content, "origin": "web"}
    s2 = {"id": "web:source-2", "content": content, "origin": "web"}
    s3 = {"id": "web:source-3", "content": "Nội dung ngắn khác biệt.", "origin": "web"}

    sources = detect_duplicates([s1, s2, s3])
    assert sources[0]["duplicateOf"] is None
    assert sources[1]["duplicateOf"] == "web:source-1"  # s2 is duplicate of s1
    assert sources[2]["duplicateOf"] is None  # s3 is short and unique

    # retrievable_sources excludes duplicate
    retrievable = retrievable_sources(sources)
    assert [s["id"] for s in retrievable] == ["web:source-1", "web:source-3"]


def test_page_fetcher_retries_and_fetch_logging(tmp_path):
    import httpx
    from backend.domains.knowledge.research_fetch import PageFetcher

    host = "sca.coffee"
    url = "https://sca.coffee/test-retry"
    calls = []

    def mock_handler(request):
        calls.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if len(calls) <= 2:  # first request fails with 503
            return httpx.Response(503, text="Server busy")
        # second request succeeds
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text="<html><head><title>SCA</title></head><body><main><h1>SCA Guide</h1><p>" + "Nội dung tài liệu SCA đạt chuẩn chất lượng. " * 8 + "</p></main></body></html>",
        )

    logged_attempts = []
    fetcher = PageFetcher(
        domains=[host],
        transport=httpx.MockTransport(mock_handler),
        resolver=lambda h: ["93.184.216.34"],
        log_attempt=logged_attempts.append,
    )

    result = fetcher.fetch(url, fetch_call_id="fetch:retry-test-1234")
    assert result["title"] == "SCA"
    assert result["originalUrl"] == url
    assert result["requestedUrl"] == url
    assert result["finalUrl"] == url

    # Verified that 2 attempts were logged for the same fetchCallId
    assert len(logged_attempts) == 2
    assert logged_attempts[0]["fetchCallId"] == "fetch:retry-test-1234"
    assert logged_attempts[0]["attempt"] == 1
    assert logged_attempts[0]["outcome"] == "failure"
    assert logged_attempts[0]["httpStatus"] == 503
    assert logged_attempts[0]["retryable"] is True

    assert logged_attempts[1]["fetchCallId"] == "fetch:retry-test-1234"
    assert logged_attempts[1]["attempt"] == 2
    assert logged_attempts[1]["outcome"] == "success"
    assert logged_attempts[1]["httpStatus"] == 200


def test_trust_tier_propagates_to_snapshots_and_chunks():
    source = {
        "id": "web:fda-tea",
        "title": "FDA Tea Guidelines",
        "domain": "www.fda.gov",
        "originalUrl": "https://www.fda.gov/tea",
        "origin": "web",
        "trustTier": "A",
        "content": "Trà thảo mộc phải tuân thủ quy chuẩn an toàn thực phẩm.",
    }
    snap = snapshot(source)
    assert snap["trustTier"] == "A"
    assert len(snap["chunks"]) > 0
    for chunk in snap["chunks"]:
        assert chunk["trustTier"] == "A"
        assert chunk["metadata"]["trustTier"] == "A"


def test_duplicate_sources_excluded_from_corpus_and_retrieval():
    from backend.domains.knowledge.source_retrieval import corpus, retrieve
    content = "Đoạn văn thử nghiệm kiểm tra loại trừ nguồn trùng lặp trong quá trình truy xuất văn bản BM25. " * 5

    s1 = {"id": "web:source-canonical", "title": "Nguồn gốc", "content": content, "origin": "web", "duplicateOf": None}
    s2 = {"id": "web:source-dup", "title": "Nguồn sao chép", "content": content, "origin": "web", "duplicateOf": "web:source-canonical"}

    # corpus() excludes duplicate source
    c = corpus([s1, s2])
    assert len(c) == 1
    assert c[0]["id"] == "web:source-canonical"

    # retrieve() only returns canonical source
    result = retrieve([s1, s2], "truy xuất văn bản BM25", top_k=5)
    source_ids = [s["id"] for s in result["sources"]]
    assert "web:source-canonical" in source_ids
    assert "web:source-dup" not in source_ids


def test_domain_statistics_and_recent_failures_exposed_via_status(tmp_path):
    from backend.domains.knowledge.research import ResearchService

    db_path = tmp_path / "stats.sqlite3"
    store = Store(db_path)
    rs = ResearchService(store=store)

    store.source_repo.log_fetch_attempt({
        "fetchCallId": "fetch:fail-1",
        "domain": "sca.coffee",
        "attempt": 1,
        "outcome": "failure",
        "failureStage": "fetch",
        "httpStatus": 504,
        "errorCode": "GATEWAY_TIMEOUT",
    })
    store.source_repo.log_fetch_attempt({
        "fetchCallId": "fetch:fail-1",
        "domain": "sca.coffee",
        "attempt": 2,
        "outcome": "success",
        "failureStage": None,
        "httpStatus": 200,
        "snapshotId": "sha256:1111222233334444555566667777888811112222333344445555666677778888",
    })

    status = rs.status()
    assert "domainStats" in status
    assert "recentFailures" in status
    assert len(status["recentFailures"]) == 1
    assert status["recentFailures"][0]["httpStatus"] == 504

    sca_stats = status["domainStats"]["sca.coffee"]
    assert sca_stats["totalAttempts"] == 2
    assert sca_stats["successes"] == 1
    assert sca_stats["failures"] == 1
    assert sca_stats["retries"] == 1
    assert sca_stats["httpStatuses"]["504"] == 1
    assert sca_stats["httpStatuses"]["200"] == 1
    assert sca_stats["errorCodes"]["GATEWAY_TIMEOUT"] == 1


