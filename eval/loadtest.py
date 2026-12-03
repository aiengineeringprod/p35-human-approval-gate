"""Latency and throughput measurement against a running API. Reports p50, p95, p99 and requests per second.

Workload (declared): 4 concurrent workers, 400 requests in total, 50% submit read_report (auto-executed),
50% list the caller's requests. Keys come from the environment.

  P35_API=http://127.0.0.1:8235 P35_REQUESTER_KEY=... python eval/loadtest.py
"""
from __future__ import annotations

import os
import statistics
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

API = os.environ.get("P35_API", "http://127.0.0.1:8235")
KEY = os.environ["P35_REQUESTER_KEY"]
TOTAL = 400
WORKERS = 4


def one(index: int) -> float:
    headers = {"X-API-Key": KEY}
    started = time.perf_counter()
    with httpx.Client(timeout=20) as client:
        if index % 2 == 0:
            headers["Idempotency-Key"] = f"load-{uuid.uuid4().hex}"
            response = client.post(f"{API}/api/v1/actions", headers=headers, json={
                "purpose": "Load test read of the weekly report", "action_type": "read_report",
                "payload": {"report": "weekly-summary", "n": index}})
        else:
            response = client.get(f"{API}/api/v1/actions", headers=headers)
    if response.status_code not in (200, 201):
        raise RuntimeError(f"unexpected {response.status_code}")
    return time.perf_counter() - started


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered)) - 1))
    return ordered[rank]


if __name__ == "__main__":
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        latencies = list(pool.map(one, range(TOTAL)))
    wall = time.perf_counter() - started
    ms = [v * 1000 for v in latencies]
    print(f"requests={TOTAL} workers={WORKERS} wall={wall:.2f}s rps={TOTAL / wall:.1f}")
    print(f"p50={percentile(ms, 50):.1f}ms p95={percentile(ms, 95):.1f}ms p99={percentile(ms, 99):.1f}ms "
          f"mean={statistics.fmean(ms):.1f}ms")
