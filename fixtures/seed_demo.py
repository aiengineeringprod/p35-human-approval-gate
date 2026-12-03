"""Seed the running gate with one request per outcome, through the public API only.

Usage (keys come from the environment, never from this file):
  P35_API=http://127.0.0.1:8235 P35_REQUESTER_KEY=... P35_APPROVER_KEY=... P35_SENIOR_KEY=... \
      python fixtures/seed_demo.py
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

API = os.environ.get("P35_API", "http://127.0.0.1:8235")
REQUESTER = os.environ["P35_REQUESTER_KEY"]
APPROVER = os.environ["P35_APPROVER_KEY"]
SENIOR = os.environ["P35_SENIOR_KEY"]
RUN = str(int(time.time()))
SCENARIOS = json.loads((Path(__file__).parent / "sample-requests.json").read_text())


def call(method: str, path: str, key: str, body: dict | None = None, idem: str | None = None) -> httpx.Response:
    headers = {"X-API-Key": key}
    if idem:
        headers["Idempotency-Key"] = idem
    return httpx.request(method, f"{API}{path}", headers=headers, json=body, timeout=15)


def main() -> None:
    for index, scenario in enumerate(SCENARIOS):
        idem = f"seed-{RUN}-{index:03d}-{scenario['name']}"
        created = call("POST", "/api/v1/actions", REQUESTER, scenario["submit"], idem=idem)
        if created.status_code not in (200, 201):
            print(f"{scenario['name']}: submit failed {created.status_code} {created.text[:120]}")
            continue
        view = created.json()
        for step in scenario.get("steps", []):
            kind = step["do"]
            if kind == "approve":
                key = APPROVER if step.get("role", "approver") == "approver" else SENIOR
                r = call("POST", f"/api/v1/actions/{view['id']}/approve", key,
                         {"payload_hash": view["payload_hash"], "reason": step.get("reason", "Reviewed.")})
            elif kind == "escalate":
                r = call("POST", f"/api/v1/actions/{view['id']}/escalate", APPROVER,
                         {"reason": step.get("reason", "Needs senior sign-off.")})
            elif kind == "execute":
                body = {"payload": step.get("payload", view["payload"]), "simulate": step.get("simulate", "none")}
                r = call("POST", f"/api/v1/actions/{view['id']}/execute", REQUESTER, body)
            else:
                continue
            if r.status_code < 300 or r.status_code in (409, 502, 504, 403):
                # Error responses carry only an envelope, so re-read the record to keep the true status.
                view = call("GET", f"/api/v1/actions/{view['id']}", REQUESTER).json()
            else:
                print(f"{scenario['name']}: {kind} failed {r.status_code} {r.text[:120]}")
                break
        print(f"{scenario['name']}: {view.get('status')} tier={view.get('risk_tier')}")


if __name__ == "__main__":
    main()
