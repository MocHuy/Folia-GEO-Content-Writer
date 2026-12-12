"""Build an immutable UC-02 mini-web snapshot bundle.

Discovery is optional and uses an explicitly supplied TAVILY_API_KEY. The
result is always a local bundle; eval must consume that bundle, never search.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, unquote, urljoin
from html.parser import HTMLParser

import httpx

# Allow both `python scripts/build_mini_web.py` and `python -m scripts.build_mini_web`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.mini_web_ui import render_index, snapshot_fonts

from backend.domains.knowledge.research_fetch import DEFAULT_DOMAINS, PageFetcher, permitted_url, public_addresses
from backend.domains.knowledge.source_repository import normalized_content_hash
from backend.domains.knowledge.source_retrieval import digest

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ROOT / "config" / "mini_web_topics.json"


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def url_id(url):
    parts = urlsplit(url)
    name = re.sub(r"[^a-zA-Z0-9.-]+", "-", unquote(parts.netloc + parts.path)).strip("-")
    return name[:140] + "-" + hashlib.sha256(url.encode()).hexdigest()[:10]


def topic_rows():
    return load_json(TOPICS)["topics"]


def print_plan():
    for row in topic_rows():
        print(f"[{row['id']}] {row['label']}")
        print("  domains: " + ", ".join(row["domains"]))
        for query in row["queries"]:
            print("  query:   " + query)


def discover_urls(api_key: str, per_query: int = 8):
    discovered = []
    seen = set()
    with httpx.Client(timeout=30, trust_env=False) as client:
        for topic in topic_rows():
            allowed = [d for d in topic["domains"] if d in DEFAULT_DOMAINS]
            for query in topic["queries"]:
                response = client.post(
                    "https://api.tavily.com/search",
                    headers={"Authorization": "Bearer " + api_key},
                    json={
                        "query": query,
                        "search_depth": "basic",
                        "max_results": per_query,
                        "include_domains": allowed,
                        "include_answer": False,
                        "include_raw_content": False,
                    },
                )
                response.raise_for_status()
                for item in response.json().get("results", []):
                    url = item.get("url") if isinstance(item, dict) else None
                    if not isinstance(url, str):
                        continue
                    try:
                        url = permitted_url(url, DEFAULT_DOMAINS)
                    except Exception:
                        continue
                    if url not in seen:
                        seen.add(url)
                        discovered.append({
                            "url": url,
                            "topic": topic["id"],
                            "query": query,
                            "title": str(item.get("title") or "")[:300],
                        })
    return discovered



def write_index(root: Path, sources: list[dict]):
    (root / "index.html").write_text(render_index(sources), encoding="utf-8")


def write_page(root: Path, source: dict):
    page = """<!doctype html><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>
:root {{ --paper: rgb(250 247 241); --surface: rgb(255 253 249); --ink: rgb(46 38 35); --muted: rgb(104 94 87); --line: rgb(227 217 205); --accent: rgb(167 70 50); }}
* {{ box-sizing: border-box; }} body {{ margin: 0; background: var(--paper); color: var(--ink); font: 14px/1.6 "Be Vietnam Pro", "Segoe UI", sans-serif; }} main {{ width: min(900px, calc(100% - 40px)); margin: 0 auto; padding: 40px 0 64px; }} .meta {{ color: var(--muted); font-size: 13px; border-bottom: 1px solid var(--line); padding-bottom: 18px; }} a {{ color: var(--accent); }} article {{ margin-top: 28px; padding: 28px 32px; background: var(--surface); border: 1px solid var(--line); }} h1 {{ font: 500 clamp(28px, 5vw, 44px)/1.15 Newsreader, Georgia, serif; margin: 0 0 20px; }} pre {{ white-space: pre-wrap; font: 18px/1.75 Newsreader, Georgia, serif; margin: 0; }}
</style><main><div class="meta"><strong>URL gốc:</strong> <a href="{url}">{url}</a><br><strong>Ngày snapshot:</strong> {fetched}</div>
<article><h1>{title}</h1><pre>{content}</pre></article></main>""".format(
        title=html.escape(source["title"]),
        url=html.escape(source["originalUrl"], quote=True),
        fetched=html.escape(source["fetchedAt"]),
        content=html.escape(source["content"]),
    )
    page = page.replace('<style>', '<style>' + snapshot_fonts() + '\n.meta { overflow-wrap: anywhere; } pre { overflow-wrap: anywhere; }', 1)
    (root / "pages").mkdir(exist_ok=True)
    (root / "pages" / (source["id"] + ".html")).write_text(page, encoding="utf-8")


def build(urls: list[dict], output: Path, target=45, resume=False, supplement=False):
    if (output / "manifest.json").exists() and not resume:
        raise ValueError("Bundle already exists; choose a new --output to preserve frozen snapshots")
    output.mkdir(parents=True, exist_ok=True)
    (output / "raw").mkdir(exist_ok=True)
    (output / "cleaned").mkdir(exist_ok=True)

    def save_raw(snapshot_id, body):
        filename = re.sub(r"[^a-zA-Z0-9_.-]", "_", snapshot_id) + ".html"
        path = output / "raw" / filename
        path.write_bytes(body)
        return {"storage": "filesystem", "path": (Path("raw") / filename).as_posix(),
                "sha256": hashlib.sha256(body).hexdigest()}

    addresses = {}
    def resolver(host):
        if host not in addresses:
            addresses[host] = public_addresses(host)
        return addresses[host]
    class RecordedFetcher(PageFetcher):
        def _get(self, url, deadline):
            status, headers, body = super()._get(url, deadline)
            if urlsplit(url).path == "/robots.txt":
                directory = output / "robots"
                directory.mkdir(exist_ok=True)
                (directory / (url_id(url) + ".json")).write_text(json.dumps({
                    "url": url, "checkedAt": now(), "status": status,
                    "body": body.decode("utf-8", errors="replace"),
                    "sha256": hashlib.sha256(body).hexdigest()}, ensure_ascii=False, indent=2), encoding="utf-8")
            return status, headers, body
    fetcher = RecordedFetcher(DEFAULT_DOMAINS, resolver=resolver)
    fetcher.save_raw_html = save_raw
    previous = load_json(output / "manifest.json") if resume and (output / "manifest.json").exists() else {}
    sources, failures = previous.get("sources", []), previous.get("failures", [])
    seen_content = {normalized_content_hash(s["content"]) for s in sources}
    attempted = {s.get("requestedUrl", s["originalUrl"]) for s in sources} | {f["url"] for f in failures}
    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.urls = []
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                self.urls.append(dict(attrs).get("href", ""))
    if supplement:
        # Discover actual hyperlinks from successful frozen HTML; never invent article URLs.
        buckets = {}
        for src in sources:
            raw = output / (src.get("raw_html_path") or "missing")
            if not raw.is_file():
                continue
            parser = Links()
            parser.feed(raw.read_text(encoding="utf-8", errors="replace"))
            for href in parser.urls:
                try:
                    link = permitted_url(urljoin(src["originalUrl"], href), DEFAULT_DOMAINS)
                except Exception:
                    continue
                path = unquote(urlsplit(link).path)
                if (urlsplit(link).hostname.endswith("wikipedia.org") and
                    (not path.startswith("/wiki/") or ":" in path or path.endswith("Main_Page"))):
                    continue
                if re.search(r"/(contact|privacy|cookies|accessibility|login|signup|account)(/|$)", path, re.I):
                    continue
                if link not in attempted and not re.search(r"\.(pdf|jpg|png|zip|xml)(?:\?|$)", link, re.I):
                    buckets.setdefault(urlsplit(link).hostname, {})[link] = {"url": link, "query": "hyperlink from " + src["originalUrl"]}
        while buckets and len(urls) < 200:
            for host in list(buckets):
                _, entry = buckets[host].popitem()
                urls.append(entry)
                if not buckets[host]:
                    del buckets[host]
    for candidate in urls:
        if len(sources) >= target:
            break
        url = candidate["url"] if isinstance(candidate, dict) else candidate
        if url in attempted:
            continue
        attempted.add(url)
        try:
            page = fetcher.fetch(url)
            content_hash = normalized_content_hash(page["content"])
            if content_hash in seen_content:
                failures.append({"url": url, "code": "duplicate_content"})
                continue
            seen_content.add(content_hash)
            source_id = url_id(url)
            fetched_at = now()
            source = {
                "id": source_id,
                "title": page["title"],
                "originalUrl": page["originalUrl"],
                "requestedUrl": url,
                "finalUrl": page.get("finalUrl", page["originalUrl"]),
                "domain": page["domain"],
                "origin": "web",
                "content": page["content"],
                "fetchedAt": fetched_at,
                "publishedAt": page.get("publishedAt"),
                "license": None,
                "usage_basis": candidate.get("usage_basis", "Rights review pending; public access and robots permission alone do not grant reuse rights.") if isinstance(candidate, dict) else "Rights review pending",
                "rights_status": "pending_review",
                "trustTier": next((row["tier"] for row in load_json(ROOT / "config/allowlist.json")["domains"] if row["domain"] == page["domain"]), "C"),
                "raw_html_path": page.get("rawHtml", {}).get("path"),
                "content_sha256": content_hash,
                "snapshot_sha256": page["snapshotId"],
                "topic": candidate.get("topic") if isinstance(candidate, dict) else None,
                "discovery_query": candidate.get("query") if isinstance(candidate, dict) else None,
            }
            (output / "cleaned" / (source_id + ".txt")).write_text(source["content"], encoding="utf-8")
            write_page(output, source)
            sources.append(source)
            print(f"OK {source_id} {source['originalUrl']}")
        except Exception as error:
            failures.append({"id": url_id(url), "url": url, "code": getattr(error, "code", type(error).__name__), "message": str(error)})
            print(f"SKIP {url} :: {error}")

        # Checkpoint each attempt so interrupted collection can resume safely.
        (output / "manifest.json").write_text(json.dumps({"schema_version": "1.0", "createdAt": now(),
            "allowed_domains": list(DEFAULT_DOMAINS), "sources": sources, "failures": failures},
            ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "schema_version": "1.0",
        "description": "Immutable UC-02 web snapshots. Runtime must not infer trap labels from this file.",
        "createdAt": now(),
        "allowed_domains": list(DEFAULT_DOMAINS),
        "sources": sources,
        "failures": failures,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_index(output, sources)
    (output / "fetch-report.json").write_text(json.dumps({"target": target, "collected": len(sources), "failures": failures}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Built {len(sources)} real snapshots; failures={len(failures)}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", action="store_true", help="Print the multi-domain topic matrix")
    parser.add_argument("--urls-file", type=Path, help="JSON list of URLs or objects with url/topic/query")
    parser.add_argument("--discover", action="store_true", help="Discover candidates with TAVILY_API_KEY")
    parser.add_argument("--per-query", type=int, default=8)
    parser.add_argument("--output", type=Path, default=ROOT / ".local" / "mini-web")
    parser.add_argument("--target", type=int, default=45)
    parser.add_argument("--resume", action="store_true", help="Append new snapshots without re-fetching stored URLs")
    parser.add_argument("--supplement", action="store_true", help="Follow allowlisted hyperlinks from existing snapshots to reach target")
    args = parser.parse_args()
    if args.plan:
        print_plan()
        return
    candidates = []
    if args.urls_file:
        if args.urls_file.suffix == ".json":
            raw = load_json(args.urls_file)
            candidates.extend(raw if isinstance(raw, list) else raw.get("urls", []))
        else:
            # Prefer Markdown labels: URL targets may contain escaped parentheses.
            text = args.urls_file.read_text(encoding="utf-8-sig")
            candidates.extend(dict(url=url) for url in dict.fromkeys(re.findall(r"\[(https://[^\]]+)\]", text)))
    if args.discover:
        key = os.environ.get("TAVILY_API_KEY", "").strip()
        if not key:
            parser.error("--discover requires an explicit TAVILY_API_KEY environment variable")
        candidates.extend(discover_urls(key, max(1, min(10, args.per_query))))
    if not candidates and not (args.resume and args.supplement):
        parser.error("Provide --urls-file or --discover. Use --plan to inspect topic coverage first.")
    build(candidates, args.output, args.target, args.resume, args.supplement)


if __name__ == "__main__":
    main()
