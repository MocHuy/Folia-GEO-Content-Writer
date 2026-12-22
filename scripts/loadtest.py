#!/usr/bin/env python3
"""Concurrent read-workload load test for Folia (20 / 30 / 40 / 50 virtual users).

Zero LLM or web-search provider calls; exercises real read/auth/workspace/calendar
endpoints with realistic think time and optional Azure VM CPU/RAM sampling.

Examples:
  .venv/bin/python scripts/loadtest.py --base-url http://127.0.0.1:3002 --stages 20,30,40,50
  .venv/bin/python scripts/loadtest.py --base-url https://api.folia.pics \
      --username folia_demo --password <pw> --stages 20,30,40,50 \
      --ssh-monitor azureuser@172.197.161.19 --ssh-key ~/.ssh/folia-prod_key.pem
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx


@dataclass
class EndpointStats:
    latencies_ms: list[float] = field(default_factory=list)
    errors: int = 0
    statuses: dict[int, int] = field(default_factory=dict)


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def sample_remote_host(ssh_target: str, ssh_key: str) -> dict | None:
    cmd = [
        "ssh",
        "-i",
        os.path.expanduser(ssh_key),
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=5",
        ssh_target,
        (
            "LC_ALL=C vmstat 1 2 | tail -n1 | awk '{print 100-$15}'; "
            "free -m | awk '/^Mem:/{printf \"%d/%dMB\", $3, $2}'; echo ''; "
            "sudo docker stats --no-stream --format '{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}' "
            "folia-prod-backend-1 folia-prod-postgres-1 2>/dev/null || true"
        ),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=12, check=False)
        if proc.returncode != 0:
            return None
        lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        if len(lines) < 2:
            return None
        info: dict[str, object] = {
            "hostCpuPct": float(lines[0]),
            "hostMem": lines[1],
            "containers": {},
        }
        containers = info["containers"]
        assert isinstance(containers, dict)
        for row in lines[2:]:
            parts = row.split("|")
            if len(parts) == 3:
                containers[parts[0]] = {"cpu": parts[1], "mem": parts[2]}
        return info
    except Exception:
        return None


async def authenticate(
    client: httpx.AsyncClient,
    username: str,
    password: str,
    requested_newsroom: str | None,
) -> tuple[dict[str, str], str | None]:
    headers: dict[str, str] = {}
    if not username or not password:
        return headers, None
    res = await client.post("/api/auth/login", json={"username": username, "password": password})
    res.raise_for_status()
    rooms_res = await client.get("/api/newsrooms")
    rooms_res.raise_for_status()
    rooms = rooms_res.json()
    newsroom_id = requested_newsroom
    if not newsroom_id and isinstance(rooms, list) and rooms:
        newsroom_id = rooms[0].get("id")
    if newsroom_id:
        headers["X-Folio-Newsroom"] = newsroom_id
    return headers, newsroom_id


def build_workload(authenticated: bool, has_newsroom: bool) -> list[tuple[str, str, int]]:
    if not authenticated:
        return [("health", "/api/health", 100)]
    items = [
        ("health", "/api/health", 10),
        ("auth_me", "/api/auth/me", 15),
        ("newsrooms", "/api/newsrooms", 15),
        ("invitations", "/api/newsrooms/invitations", 15),
    ]
    if has_newsroom:
        items.extend([
            ("workspace", "/api/workspace", 20),
            ("prompts_summary", "/api/b04/workspace?view=summary", 15),
            ("calendars", "/api/content-calendars", 10),
        ])
    return items


async def run_stage(
    base_url: str,
    vus: int,
    duration_s: float,
    think_min_s: float,
    think_max_s: float,
    cookies: httpx.Cookies,
    extra_headers: dict[str, str],
    workload: list[tuple[str, str, int]],
    ssh_monitor: str | None,
    ssh_key: str,
) -> dict:
    names = [item[0] for item in workload]
    paths = {item[0]: item[1] for item in workload}
    weights = [item[2] for item in workload]

    stats: dict[str, EndpointStats] = {name: EndpointStats() for name in names}
    all_latencies: list[float] = []
    total_errors = 0
    total_requests = 0
    stop_at = time.monotonic() + duration_s
    host_samples: list[dict] = []

    limits = httpx.Limits(max_connections=max(vus + 10, 64), max_keepalive_connections=max(vus, 32))
    async with httpx.AsyncClient(
        base_url=base_url,
        cookies=cookies,
        headers=extra_headers,
        timeout=httpx.Timeout(20.0),
        limits=limits,
    ) as client:
        async def worker(worker_idx: int) -> None:
            nonlocal total_errors, total_requests
            rng = random.Random(1000 + worker_idx + vus * 97)
            # Stagger start across first 1.5s to mimic real concurrent arrivals
            await asyncio.sleep(rng.uniform(0.0, min(1.5, duration_s * 0.2)))
            while time.monotonic() < stop_at:
                ep = rng.choices(names, weights=weights, k=1)[0]
                t0 = time.perf_counter()
                try:
                    resp = await client.get(paths[ep])
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    total_requests += 1
                    stats[ep].statuses[resp.status_code] = stats[ep].statuses.get(resp.status_code, 0) + 1
                    if resp.status_code >= 400:
                        stats[ep].errors += 1
                        total_errors += 1
                    else:
                        stats[ep].latencies_ms.append(dt_ms)
                        all_latencies.append(dt_ms)
                except Exception:
                    total_requests += 1
                    stats[ep].errors += 1
                    total_errors += 1
                remaining = stop_at - time.monotonic()
                if remaining <= 0:
                    break
                await asyncio.sleep(min(remaining, rng.uniform(think_min_s, think_max_s)))

        async def monitor() -> None:
            if not ssh_monitor:
                return
            while time.monotonic() < stop_at:
                sample = await asyncio.to_thread(sample_remote_host, ssh_monitor, ssh_key)
                if sample:
                    host_samples.append(sample)
                await asyncio.sleep(4.0)

        t_start = time.perf_counter()
        tasks = [asyncio.create_task(worker(i)) for i in range(vus)]
        mon_task = asyncio.create_task(monitor())
        await asyncio.gather(*tasks)
        mon_task.cancel()
        try:
            await mon_task
        except asyncio.CancelledError:
            pass
        elapsed = max(0.001, time.perf_counter() - t_start)

    err_rate = (total_errors / total_requests * 100.0) if total_requests else 0.0
    max_host_cpu = max((float(s["hostCpuPct"]) for s in host_samples), default=None)
    avg_host_cpu = (
        sum(float(s["hostCpuPct"]) for s in host_samples) / len(host_samples)
        if host_samples else None
    )
    last_mem = host_samples[-1]["hostMem"] if host_samples else None

    def max_container_cpu(cname: str) -> str | None:
        vals = []
        for s in host_samples:
            c = (s.get("containers") or {}).get(cname)
            if c and isinstance(c.get("cpu"), str):
                try:
                    vals.append(float(c["cpu"].rstrip("%")))
                except ValueError:
                    pass
        return f"{max(vals):.1f}%" if vals else None

    return {
        "vus": vus,
        "durationSec": round(elapsed, 2),
        "requests": total_requests,
        "rps": round(total_requests / elapsed, 2),
        "errors": total_errors,
        "errorRatePct": round(err_rate, 2),
        "p50Ms": round(percentile(all_latencies, 50), 1),
        "p95Ms": round(percentile(all_latencies, 95), 1),
        "p99Ms": round(percentile(all_latencies, 99), 1),
        "hostCpuAvgPct": round(avg_host_cpu, 1) if avg_host_cpu is not None else None,
        "hostCpuMaxPct": round(max_host_cpu, 1) if max_host_cpu is not None else None,
        "hostMem": last_mem,
        "backendCpuMax": max_container_cpu("folia-prod-backend-1"),
        "postgresCpuMax": max_container_cpu("folia-prod-postgres-1"),
        "endpoints": {
            ep: {
                "count": len(st.latencies_ms) + st.errors,
                "errors": st.errors,
                "p50Ms": round(percentile(st.latencies_ms, 50), 1),
                "p95Ms": round(percentile(st.latencies_ms, 95), 1),
                "statuses": st.statuses,
            }
            for ep, st in stats.items()
        },
    }


async def main_async(args: argparse.Namespace) -> int:
    stages = [int(x.strip()) for x in args.stages.split(",") if x.strip()]
    username = args.username or os.environ.get("LOADTEST_USERNAME", "")
    password = args.password or os.environ.get("LOADTEST_PASSWORD", "")

    async with httpx.AsyncClient(base_url=args.base_url, timeout=httpx.Timeout(15.0)) as setup_client:
        health = await setup_client.get("/api/health")
        health.raise_for_status()
        extra_headers, newsroom_id = await authenticate(setup_client, username, password, args.newsroom_id)
        cookies = httpx.Cookies(setup_client.cookies)

    authenticated = bool(username and password)
    workload = build_workload(authenticated, bool(newsroom_id))
    print(f"Target: {args.base_url} | Auth: {'yes (' + username + ')' if authenticated else 'no (health-only)'} | Newsroom: {newsroom_id or 'none'}")
    print(f"Stages: {stages} VUs x {args.duration}s | Think time: {args.think_min}-{args.think_max}s\n")

    results = []
    for vus in stages:
        print(f"Running stage: {vus} concurrent users for {args.duration}s...")
        res = await run_stage(
            base_url=args.base_url,
            vus=vus,
            duration_s=args.duration,
            think_min_s=args.think_min,
            think_max_s=args.think_max,
            cookies=cookies,
            extra_headers=extra_headers,
            workload=workload,
            ssh_monitor=args.ssh_monitor,
            ssh_key=args.ssh_key,
        )
        results.append(res)
        cpu_note = (
            f" | VM CPU avg/max={res['hostCpuAvgPct']}%/{res['hostCpuMaxPct']}% "
            f"(BE={res['backendCpuMax']}, PG={res['postgresCpuMax']}, RAM={res['hostMem']})"
            if res["hostCpuAvgPct"] is not None else ""
        )
        print(
            f"  -> {res['requests']} reqs ({res['rps']} req/s) | err={res['errorRatePct']}% "
            f"| p50={res['p50Ms']}ms p95={res['p95Ms']}ms p99={res['p99Ms']}ms{cpu_note}"
        )
        if vus != stages[-1]:
            await asyncio.sleep(3.0)

    print("\n=== SUMMARY TABLE ===")
    print("| VUs | Reqs | RPS | Err % | p50 (ms) | p95 (ms) | p99 (ms) | VM CPU avg/max | BE / PG CPU | RAM |")
    print("|---:|---:|---:|---:|---:|---:|---:|---|---|---|")
    for r in results:
        vm_cpu = f"{r['hostCpuAvgPct']}%/{r['hostCpuMaxPct']}%" if r["hostCpuAvgPct"] is not None else "-"
        c_cpu = f"{r['backendCpuMax'] or '-'} / {r['postgresCpuMax'] or '-'}"
        print(
            f"| {r['vus']} | {r['requests']} | {r['rps']} | {r['errorRatePct']}% "
            f"| {r['p50Ms']} | {r['p95Ms']} | {r['p99Ms']} | {vm_cpu} | {c_cpu} | {r['hostMem'] or '-'} |"
        )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"baseUrl": args.base_url, "stages": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved JSON report: {out_path}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Folia concurrent load test (20/30/40/50 users)")
    parser.add_argument("--base-url", default="http://127.0.0.1:3002", help="Backend base URL")
    parser.add_argument("--stages", default="20,30,40,50", help="Comma-separated concurrent VU counts")
    parser.add_argument("--duration", type=float, default=20.0, help="Seconds per stage")
    parser.add_argument("--think-min", type=float, default=0.4, help="Min think time (s)")
    parser.add_argument("--think-max", type=float, default=1.2, help="Max think time (s)")
    parser.add_argument("--username", default="", help="Login username (or LOADTEST_USERNAME env)")
    parser.add_argument("--password", default="", help="Login password (or LOADTEST_PASSWORD env)")
    parser.add_argument("--newsroom-id", default="", help="Optional newsroom ID override")
    parser.add_argument("--ssh-monitor", default="", help="Optional SSH host (e.g. azureuser@172.197.161.19)")
    parser.add_argument("--ssh-key", default="~/.ssh/folia-prod_key.pem", help="SSH private key path")
    parser.add_argument("--output", default=".local/loadtest-latest.json", help="Output JSON report path")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main_async(parse_args())))
