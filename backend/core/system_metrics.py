"""Lightweight zero-dependency system, CPU, RAM, and HTTP endpoint telemetry.

Reads Linux `/proc` counters directly so Azure 2 vCPU / 8 GB VMs can inspect
CPU, memory, disk, PostgreSQL pool, AI queue, and per-route latency/bandwidth
without running external monitoring stacks like Prometheus/Grafana.
"""

from __future__ import annotations

import collections
import os
import threading
import time
from typing import Any, Deque, Dict, List, Optional, Tuple

try:
    import resource
except ImportError:  # Unix only; on Windows the figures that need it are left out.
    resource = None


def _read_proc_host_cpu() -> Optional[Tuple[int, int]]:
    """Return (total_jiffies, idle_jiffies) from /proc/stat, or None if unavailable."""
    try:
        with open("/proc/stat", "r", encoding="utf-8") as fh:
            first = fh.readline().strip().split()
        if not first or first[0] != "cpu":
            return None
        nums = [int(x) for x in first[1:]]
        idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
        return sum(nums), idle
    except OSError:
        return None


def _read_proc_meminfo() -> Dict[str, float]:
    out: Dict[str, int] = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) >= 2 and parts[0].endswith(":"):
                    key = parts[0][:-1]
                    if key in ("MemTotal", "MemAvailable", "MemFree", "Buffers", "Cached"):
                        out[key] = int(parts[1])
    except OSError:
        return {}
    total_kb = out.get("MemTotal", 0)
    avail_kb = out.get("MemAvailable", out.get("MemFree", 0))
    if not total_kb:
        return {}
    used_kb = max(0, total_kb - avail_kb)
    return {
        "totalMb": round(total_kb / 1024.0, 1),
        "usedMb": round(used_kb / 1024.0, 1),
        "availableMb": round(avail_kb / 1024.0, 1),
        "usedPct": round((used_kb / total_kb) * 100.0, 1),
    }


def _read_process_rss_mb() -> float:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return round(int(parts[1]) / 1024.0, 1)
    except OSError:
        pass
    # Fallback via ru_maxrss (KB on Linux)
    try:
        rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(rss_kb / 1024.0, 1)
    except Exception:
        return 0.0


def _read_disk_usage() -> Dict[str, float]:
    try:
        st = os.statvfs("/")
        total = st.f_blocks * st.f_frsize
        free = st.f_bavail * st.f_frsize
        used = max(0, total - free)
        return {
            "totalGb": round(total / (1024 ** 3), 2),
            "freeGb": round(free / (1024 ** 3), 2),
            "usedPct": round((used / total) * 100.0, 1) if total else 0.0,
        }
    except (OSError, AttributeError):  # os.statvfs is Unix only
        return {}


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


class _RouteStats:
    __slots__ = ("count", "errors", "status_304", "status_429", "total_ms", "max_ms", "total_bytes", "samples")

    def __init__(self) -> None:
        self.count = 0
        self.errors = 0
        self.status_304 = 0
        self.status_429 = 0
        self.total_ms = 0.0
        self.max_ms = 0.0
        self.total_bytes = 0
        self.samples: Deque[float] = collections.deque(maxlen=200)

    def record(self, status: int, elapsed_ms: float, resp_bytes: int) -> None:
        self.count += 1
        if status >= 500:
            self.errors += 1
        if status == 304:
            self.status_304 += 1
        if status == 429:
            self.status_429 += 1
        self.total_ms += elapsed_ms
        if elapsed_ms > self.max_ms:
            self.max_ms = elapsed_ms
        self.total_bytes += max(0, resp_bytes)
        self.samples.append(elapsed_ms)

    def to_dict(self, route: str) -> Dict[str, Any]:
        sample_list = list(self.samples)
        return {
            "route": route,
            "requests": self.count,
            "errors": self.errors,
            "notModified304": self.status_304,
            "rateLimited429": self.status_429,
            "avgMs": round(self.total_ms / self.count, 2) if self.count else 0.0,
            "p50Ms": _percentile(sample_list, 50),
            "p95Ms": _percentile(sample_list, 95),
            "maxMs": round(self.max_ms, 2),
            "totalKb": round(self.total_bytes / 1024.0, 1),
            "avgKb": round((self.total_bytes / self.count) / 1024.0, 2) if self.count else 0.0,
        }


class SystemMetrics:
    """In-process telemetry collector with bounded memory footprint."""

    def __init__(self, *, history_len: int = 60) -> None:
        self._lock = threading.Lock()
        self._started_at = time.time()
        self._cpu_count = os.cpu_count() or 1
        self._prev_wall = time.monotonic()
        self._prev_proc_cpu = time.process_time()
        self._prev_host_cpu = _read_proc_host_cpu()
        self._last_cpu_snapshot = {"processCpuPct": 0.0, "hostCpuPct": None}
        self._history: Deque[Dict[str, Any]] = collections.deque(maxlen=history_len)
        self._routes: Dict[str, _RouteStats] = {}
        self._total_requests = 0
        self._total_errors = 0
        self._total_bytes = 0

    def record_request(self, route: str, status: int, elapsed_ms: float, resp_bytes: int = 0) -> None:
        with self._lock:
            self._total_requests += 1
            if status >= 500:
                self._total_errors += 1
            self._total_bytes += max(0, resp_bytes)
            bucket = self._routes.get(route)
            if bucket is None:
                if len(self._routes) >= 120:
                    route = "OTHER"
                    bucket = self._routes.setdefault(route, _RouteStats())
                else:
                    bucket = _RouteStats()
                    self._routes[route] = bucket
            bucket.record(status, elapsed_ms, resp_bytes)

    def _sample_cpu_locked(self) -> Dict[str, Any]:
        now_wall = time.monotonic()
        elapsed = now_wall - self._prev_wall
        if elapsed < 0.25:
            return dict(self._last_cpu_snapshot)
        now_proc = time.process_time()
        proc_delta = max(0.0, now_proc - self._prev_proc_cpu)
        # Percentage normalized to host total CPU capacity (0..100%) and single-core equivalent
        proc_core_pct = round((proc_delta / elapsed) * 100.0, 1)
        proc_total_pct = round(proc_core_pct / self._cpu_count, 1)

        host_pct: Optional[float] = None
        now_host = _read_proc_host_cpu()
        if now_host and self._prev_host_cpu:
            total_diff = now_host[0] - self._prev_host_cpu[0]
            idle_diff = now_host[1] - self._prev_host_cpu[1]
            if total_diff > 0:
                host_pct = round((1.0 - (idle_diff / total_diff)) * 100.0, 1)

        self._prev_wall = now_wall
        self._prev_proc_cpu = now_proc
        self._prev_host_cpu = now_host
        self._last_cpu_snapshot = {
            "processCpuPct": proc_total_pct,
            "processSingleCorePct": proc_core_pct,
            "hostCpuPct": host_pct,
        }
        return dict(self._last_cpu_snapshot)

    def sample_history(self) -> Dict[str, Any]:
        """Record one time-series point for CPU/RAM trend tracking."""
        with self._lock:
            cpu = self._sample_cpu_locked()
            mem = _read_proc_meminfo()
            rss_mb = _read_process_rss_mb()
            point = {
                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "processCpuPct": cpu["processCpuPct"],
                "hostCpuPct": cpu["hostCpuPct"],
                "processRssMb": rss_mb,
                "hostMemUsedPct": mem.get("usedPct"),
                "requests": self._total_requests,
            }
            self._history.append(point)
            return point

    def snapshot(
        self,
        *,
        pg_pool: Optional[Dict[str, Any]] = None,
        ai_queue: Optional[Dict[str, Any]] = None,
        rate_limit: Optional[Dict[str, Any]] = None,
        embedding_cache: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            cpu = self._sample_cpu_locked()
            routes = [stats.to_dict(name) for name, stats in self._routes.items()]
            routes.sort(key=lambda r: (-(r["avgMs"] * r["requests"]), -r["requests"]))
            total_req = self._total_requests
            total_err = self._total_errors
            total_bytes = self._total_bytes
            history = list(self._history)

        load_avg = None
        try:
            la = os.getloadavg()
            load_avg = {"m1": round(la[0], 2), "m5": round(la[1], 2), "m15": round(la[2], 2)}
        except (OSError, AttributeError):
            pass

        mem = _read_proc_meminfo()
        rss_mb = _read_process_rss_mb()
        disk = _read_disk_usage()

        return {
            "uptimeSeconds": round(time.time() - self._started_at, 1),
            "cpu": {
                "cores": self._cpu_count,
                "processCpuPct": cpu["processCpuPct"],
                "processSingleCorePct": cpu.get("processSingleCorePct", cpu["processCpuPct"]),
                "hostCpuPct": cpu["hostCpuPct"],
                "loadAvg": load_avg,
            },
            "memory": {
                "processRssMb": rss_mb,
                **mem,
            },
            "disk": disk,
            "http": {
                "totalRequests": total_req,
                "totalErrors": total_err,
                "errorRatePct": round((total_err / total_req) * 100.0, 2) if total_req else 0.0,
                "totalMb": round(total_bytes / (1024.0 * 1024.0), 2),
                "topEndpoints": routes[:20],
            },
            "pgPool": pg_pool or {},
            "aiQueue": ai_queue or {},
            "rateLimit": rate_limit or {},
            "embeddingCache": embedding_cache or {},
            "history": history,
        }
