import os
import sqlite3
from contextlib import contextmanager
import pytest
from backend.source_audit import validate_corpus
from backend.source_repository import SourceRepository, compute_snapshot_id, normalized_content_hash, save_raw_html
from backend.agent.retrieval import snapshot


class MockStore:
    def __init__(self, db_path: str):
        self.db_path = db_path

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.db_path)
        with conn:
            yield conn
        conn.close()


def test_audit_valid_sources(tmp_path):
    content1 = "# Ca phe phin\n\nCa phe phin la net van hoa dac trung cua nguoi Viet Nam.\n\nNuoc soi o muc 90 den 96 do C."
    sid1 = "web-valid-1"
    url1 = "https://vi.wikipedia.org/wiki/Ca_phe"
    snap_id1 = compute_snapshot_id(source_id=sid1, original_url=url1, content=content1)
    chash1 = normalized_content_hash(content1)

    content2 = "# Espresso\n\nEspresso duoc pha bang may duoi ap suat cao."
    sid2 = "web-valid-2"
    url2 = "https://www.ncausa.org/About-Coffee"
    snap_id2 = compute_snapshot_id(source_id=sid2, original_url=url2, content=content2)
    chash2 = normalized_content_hash(content2)

    sources = [
        {
            "id": sid1,
            "title": "Cà phê phin",
            "content": content1,
            "domain": "vi.wikipedia.org",
            "originalUrl": url1,
            "origin": "web",
            "trustTier": "C",
            "snapshotId": snap_id1,
            "contentHash": chash1,
        },
        {
            "id": sid2,
            "title": "Espresso",
            "content": content2,
            "domain": "www.ncausa.org",
            "originalUrl": url2,
            "origin": "web",
            "trustTier": "B",
            "snapshotId": snap_id2,
            "contentHash": chash2,
        },
    ]

    report = validate_corpus(
        sources,
        allowed_domains=["vi.wikipedia.org", "www.ncausa.org"],
    )

    assert report.valid is True
    assert len(report.errors) == 0
    assert report.source_count == 2
    assert report.retrievable_count == 2
    assert report.duplicate_count == 0
    assert report.chunk_count > 0


def test_audit_catches_content_hash_and_snapshot_id_mismatches():
    content = "Noi dung kiem thu hop le."
    sid = "test-1"
    url = "https://vi.wikipedia.org/wiki/Test"

    sources = [
        {
            "id": sid,
            "title": "Test mismatch",
            "content": content,
            "domain": "vi.wikipedia.org",
            "originalUrl": url,
            "origin": "web",
            "snapshotId": "sha256:wrongsnapshotid",
            "contentHash": "wrongcontenthash",
        }
    ]

    report = validate_corpus(sources)
    assert report.valid is False
    assert any("contentHash mismatch" in err for err in report.errors)
    assert any("snapshotId mismatch" in err for err in report.errors)


def test_audit_catches_unallowed_domain():
    sources = [
        {
            "id": "unauthorized-1",
            "title": "Unknown site",
            "content": "Noi dung khong ro nguon goc.",
            "domain": "malicious.com",
            "originalUrl": "https://malicious.com/article",
            "origin": "web",
        }
    ]

    report = validate_corpus(sources, allowed_domains=["vi.wikipedia.org"])
    assert report.valid is False
    assert any("not in allowed domains" in err for err in report.errors)


def test_audit_catches_duplicate_cycles_and_chains():
    sources = [
        {
            "id": "canonical",
            "title": "Nguồn gốc",
            "content": "Nội dung gốc dài và có ý nghĩa.",
            "origin": "web",
            "domain": "example.com",
        },
        {
            "id": "dup-1",
            "title": "Bản sao 1",
            "content": "Nội dung gốc dài và có ý nghĩa.",
            "origin": "web",
            "domain": "example.com",
            "duplicateOf": "canonical",
        },
        {
            "id": "dup-2",
            "title": "Bản sao của bản sao",
            "content": "Nội dung gốc dài và có ý nghĩa.",
            "origin": "web",
            "domain": "example.com",
            "duplicateOf": "dup-1",
        },
        {
            "id": "dup-cycle",
            "title": "Tự trỏ chính mình",
            "content": "Nội dung vòng lặp.",
            "origin": "web",
            "domain": "example.com",
            "duplicateOf": "dup-cycle",
        },
    ]

    report = validate_corpus(sources)
    assert report.valid is False
    assert any("Duplicate chain detected" in err for err in report.errors)
    assert any("circular duplicateOf" in err for err in report.errors)


def test_audit_catches_quote_offset_mismatch():
    content = "Cau mot. Cau hai. Cau ba."
    sid = "src-quote-test"
    sources = [
        {
            "id": sid,
            "title": "Quote test",
            "content": content,
            "origin": "web",
            "domain": "example.com",
        }
    ]

    # Tampered chunks
    bad_chunks = [
        {
            "id": "c1",
            "sourceId": sid,
            "snapshotId": "snap-1",
            "startOffset": 0,
            "endOffset": 7,
            "quote": "Sai roi!",  # actual slice is "Cau mot"
        },
        {
            "id": "c2",
            "sourceId": sid,
            "snapshotId": "snap-1",
            "startOffset": 20,
            "endOffset": 50,  # exceeds len(content)=25
            "quote": "Vuot qua do dai",
        },
    ]

    report = validate_corpus(sources, chunks=bad_chunks)
    assert report.valid is False
    assert any("quote offset mismatch" in err for err in report.errors)
    assert any("invalid offsets" in err for err in report.errors)


def test_audit_verifies_db_snapshots_and_raw_html(tmp_path):
    db_path = str(tmp_path / "test.db")
    store = MockStore(db_path)
    repo = SourceRepository(store)

    raw_dir = str(tmp_path / "raw")
    html_bytes = b"<html><body><h1>Xin chao</h1><p>Noi dung crawl thuc te.</p></body></html>"
    raw_info = save_raw_html("sha256:clean1", html_bytes, base_dir=raw_dir)
    raw_hash = raw_info["sha256"]
    raw_path = raw_info["sidecarPath"]

    cleaned_content = "Xin chao\n\nNoi dung crawl thuc te."
    sid = "db-source-1"
    url = "https://vi.wikipedia.org/wiki/Hello"

    source_record = {
        "id": sid,
        "title": "Xin chào",
        "content": cleaned_content,
        "domain": "vi.wikipedia.org",
        "originalUrl": url,
        "origin": "web",
        "trustTier": "C",
    }

    with store.connect() as db:
        snap = repo.register_snapshot(
            db,
            source_record,
            raw_html_meta={"hash": raw_hash, "path": raw_path, "bytes": len(html_bytes)},
            fetch_call_id="call-1",
        )

    source_record["snapshotId"] = snap["snapshotId"]
    source_record["contentHash"] = snap["contentHash"]

    report = validate_corpus([source_record], source_repo=repo)
    assert report.valid is True
    assert len(report.errors) == 0

    # Test tampering raw HTML sidecar
    with open(raw_path, "wb") as f:
        f.write(b"Tampered HTML content!")

    tampered_report = validate_corpus([source_record], source_repo=repo)
    assert tampered_report.valid is False
    assert any("Raw HTML sidecar hash mismatch" in err for err in tampered_report.errors)
