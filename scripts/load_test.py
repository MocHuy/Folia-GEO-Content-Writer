#!/usr/bin/env python3
"""Reproducible Folia load-test harness (mock/offline workload, zero external LLM calls).

Drives 5 -> 10 -> 20 -> 30 -> 50 -> 75 concurrent users exercising realistic Folia flows:
  1. Login session acquisition
  2. Initial compact workspace load (`GET /api/workspace` with `X-Folio-View: summary`)
  3. Conditional revalidation (`If-None-Match` -> `304 Not Modified`)
  4. Lazy full article detail fetch (`GET /api/articles/{id}`)
  5. Paginated article listing (`GET /api/articles?limit=20&offset=0`)
  6. Optional AI workflow queueing + lightweight `/progress` polling (against mock backend)

Reads live server telemetry from `GET /api/admin/system-metrics` after each tier.

Usage:
  .venv/bin/python scripts/load_test.py --base-url http://127.0.0.1:3109 --tiers 5,10,20,30,50,75
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


@dataclass
class TierResult:
    users: int
    duration_s: float = 0.0
    total_requests: int = 0
    errors: int = 0
    status_304: int = 0
    status_429: int = 0
    latencies_ms: List[float] = field(default_factory=list)
    login_latencies_ms: List[float] = field(default_factory=list)
    workspace_bytes: List[int] = field(default_factory=list)
    detail_bytes: List[int] = field(default_factory=list)
    server_metrics: Dict[str, Any] = field(default_factory=dict)

    def summary(self) -> Dict[str, Any]:
        rps = round(self.total_requests / max(0.001, self.duration_s), 2)
        err_pct = round((self.errors / max(1, self.total_requests)) * 100.0, 2)
        ws_kb = round((sum(self.workspace_bytes) / max(1, len(self.workspace_bytes))) / 1024.0, 2)
        det_kb = round((sum(self.detail_bytes) / max(1, len(self.detail_bytes))) / 1024.0, 2)
        cpu = self.server_metrics.get("cpu", {})
        mem = self.server_metrics.get("memory", {})
        pool = self.server_metrics.get("pgPool", {})
        queue = self.server_metrics.get("aiQueue", {})
        return {
            "users": self.users,
            "durationS": round(self.duration_s, 2),
            "requests": self.total_requests,
            "rps": rps,
            "errors": self.errors,
            "errorPct": err_pct,
            "status304": self.status_304,
            "status429": self.status_429,
            "p50Ms": percentile(self.latencies_ms, 50),
            "p95Ms": percentile(self.latencies_ms, 95),
            "loginP95Ms": percentile(self.login_latencies_ms, 95),
            "maxMs": round(max(self.latencies_ms) if self.latencies_ms else 0.0, 2),
            "avgWorkspaceKb": ws_kb,
            "avgDetailKb": det_kb,
            "processCpuPct": cpu.get("processCpuPct"),
            "hostCpuPct": cpu.get("hostCpuPct"),
            "processRssMb": mem.get("processRssMb"),
            "pgPoolCreated": pool.get("created"),
            "pgPoolMax": pool.get("maxSize"),
            "aiQueued": queue.get("queued"),
            "aiRunning": queue.get("running"),
        }


async def simulate_user(
    user_idx: int,
    base_url: str,
    username: str,
    password: str,
    newsroom_id: Optional[str],
    rounds: int,
    trigger_ai: bool,
    result: TierResult,
) -> None:
    limits = httpx.Limits(max_connections=4, max_keepalive_connections=2)
    async with httpx.AsyncClient(base_url=base_url, timeout=15.0, limits=limits) as client:
        # 1. Login
        t0 = time.monotonic()
        r = await client.post("/api/auth/login", json={"username": username, "password": password})
        result.total_requests += 1
        result.login_latencies_ms.append((time.monotonic() - t0) * 1000.0)
        if r.status_code != 200:
            result.errors += 1
            return

        headers: Dict[str, str] = {"X-Folio-View": "summary"}
        if newsroom_id:
            headers["X-Folio-Newsroom"] = newsroom_id

        etag: Optional[str] = None
        article_ids: List[str] = []

        for step in range(rounds):
            req_headers = dict(headers)
            if etag and step > 0:
                req_headers["If-None-Match"] = etag

            # 2. Compact workspace fetch (initial 200, subsequent 304)
            t0 = time.monotonic()
            rw = await client.get("/api/workspace", headers=req_headers)
            result.total_requests += 1
            result.latencies_ms.append((time.monotonic() - t0) * 1000.0)
            if rw.status_code == 304:
                result.status_304 += 1
            elif rw.status_code == 429:
                result.status_429 += 1
            elif rw.status_code == 200:
                result.workspace_bytes.append(len(rw.content))
                etag = rw.headers.get("etag") or etag
                if not article_ids:
                    try:
                        ws = rw.json()
                        article_ids = [a["id"] for a in ws.get("articles", []) if isinstance(a, dict) and a.get("id")]
                    except Exception:
                        pass
            else:
                result.errors += 1

            # 3. Paginated article list
            t0 = time.monotonic()
            rl = await client.get("/api/articles?limit=20&offset=0", headers=headers)
            result.total_requests += 1
            result.latencies_ms.append((time.monotonic() - t0) * 1000.0)
            if rl.status_code == 429:
                result.status_429 += 1
            elif rl.status_code != 200:
                result.errors += 1

            # 4. Lazy full article detail
            if article_ids:
                aid = article_ids[(user_idx + step) % len(article_ids)]
                t0 = time.monotonic()
                rd = await client.get(f"/api/articles/{aid}", headers=headers)
                result.total_requests += 1
                result.latencies_ms.append((time.monotonic() - t0) * 1000.0)
                if rd.status_code == 429:
                    result.status_429 += 1
                elif rd.status_code == 200:
                    result.detail_bytes.append(len(rd.content))
                else:
                    result.errors += 1

                # 5. Lightweight progress endpoint check
                t0 = time.monotonic()
                rp = await client.get(f"/api/articles/{aid}/progress", headers=headers)
                result.total_requests += 1
                result.latencies_ms.append((time.monotonic() - t0) * 1000.0)
                if rp.status_code == 429:
                    result.status_429 += 1
                elif rp.status_code != 200:
                    result.errors += 1

            # 6. Optional draft write for first 20% of users on round 0 (exercises PG write lock + merge)
            if trigger_ai and step == 0 and user_idx % 5 == 0:
                t0 = time.monotonic()
                rc = await client.post(
                    "/api/articles",
                    headers=headers,
                    json={
                        "title": f"Bai viet kiem thu tai so {user_idx + 1}",
                        "keyword": "tra thao moc",
                        "engine": "demo",
                        "researchMode": "library",
                        "run": False,
                    },
                )
                result.total_requests += 1
                result.latencies_ms.append((time.monotonic() - t0) * 1000.0)
                if rc.status_code == 429:
                    result.status_429 += 1
                elif rc.status_code not in (200, 201):
                    result.errors += 1

            await asyncio.sleep(0.05)


async def fetch_server_metrics(base_url: str, admin_user: str, admin_pass: str) -> Dict[str, Any]:
    async with httpx.AsyncClient(base_url=base_url, timeout=10.0) as client:
        login = await client.post("/api/auth/login", json={"username": admin_user, "password": admin_pass})
        if login.status_code != 200:
            return {}
        resp = await client.get("/api/admin/system-metrics")
        return resp.json() if resp.status_code == 200 else {}


async def run_tier(
    users: int,
    base_url: str,
    username: str,
    password: str,
    admin_user: str,
    admin_pass: str,
    newsroom_id: Optional[str],
    rounds: int,
    trigger_ai: bool,
) -> TierResult:
    result = TierResult(users=users)
    t0 = time.monotonic()
    await asyncio.gather(
        *(
            simulate_user(i, base_url, username, password, newsroom_id, rounds, trigger_ai, result)
            for i in range(users)
        )
    )
    result.duration_s = time.monotonic() - t0
    result.server_metrics = await fetch_server_metrics(base_url, admin_user, admin_pass)
    return result


def print_table(rows: List[Dict[str, Any]]) -> None:
    header = "| Users | Reqs | RPS | Err % | 304 | API p50 (ms) | API p95 (ms) | Login p95 (ms) | WS KB | Detail KB | Proc CPU % | RSS MB |"
    sep = "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    print(header)
    print(sep)
    for r in rows:
        print(
            f"| {r['users']} | {r['requests']} | {r['rps']} | {r['errorPct']}% | {r['status304']} | "
            f"{r['p50Ms']} | {r['p95Ms']} | {r['loginP95Ms']} | {r['avgWorkspaceKb']} | {r['avgDetailKb']} | "
            f"{r['processCpuPct']} | {r['processRssMb']} |"
        )


async def main() -> int:
    parser = argparse.ArgumentParser(description="Folia concurrent load test (mock/offline workload)")
    parser.add_argument("--base-url", default="http://127.0.0.1:3109")
    parser.add_argument("--tiers", default="5,10,20,30,50,75")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--username", default="user")
    parser.add_argument("--password", default="123")
    parser.add_argument("--admin-user", default="admin")
    parser.add_argument("--admin-pass", default="123")
    parser.add_argument("--newsroom-id", default=None)
    parser.add_argument("--trigger-ai", action="store_true")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()

    tiers = [int(x.strip()) for x in args.tiers.split(",") if x.strip()]
    summaries: List[Dict[str, Any]] = []
    for users in tiers:
        res = await run_tier(
            users,
            args.base_url.rstrip("/"),
            args.username,
            args.password,
            args.admin_user,
            args.admin_pass,
            args.newsroom_id,
            args.rounds,
            args.trigger_ai,
        )
        summaries.append(res.summary())

    print_table(summaries)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(summaries, fh, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
