"""HTTP contract tests on the real FastAPI app with the in-memory repository and a fake clock."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.helpers import make_settings, pad

TRANSFER = {"amount_cents": 150000, "currency": "USD", "to_account": "acct-7781"}


def hdr(key: str, idem: str | None = None) -> dict:
    headers = {"X-API-Key": pad(key)}
    if idem:
        headers["Idempotency-Key"] = idem
    return headers


def submit_body(amount=150000, action="transfer_funds", payload=None):
    return {"purpose": "Pay vendor invoice 4411", "action_type": action,
            "payload": payload if payload is not None else {**TRANSFER, "amount_cents": amount}}


@pytest.fixture
def api(clock):
    from app.gate.repository import MemoryApprovalRepository

    app = create_app(make_settings(), repo=MemoryApprovalRepository(), clock=clock)
    return TestClient(app)


def test_missing_key_is_401_with_error_envelope(api):
    r = api.get("/api/v1/actions")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert r.json()["request_id"]


def test_unknown_key_is_401(api):
    assert api.get("/api/v1/actions", headers=hdr("K-UNKNOWN-KEY-" + "x" * 20)).status_code == 401


def test_idempotency_key_is_required_on_submit(api):
    r = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_validation_errors_use_the_envelope_with_422(api):
    r = api.post("/api/v1/actions", json={"purpose": "x", "action_type": "Bad Name", "payload": {}},
                 headers=hdr("K-REQ-AGENT-1", "idem-val-0001"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unknown_fields_in_body_are_rejected(api):
    r = api.post("/api/v1/actions", json={**submit_body(), "tenant_id": "t2"},
                 headers=hdr("K-REQ-AGENT-1", "idem-val-0002"))
    assert r.status_code == 422


def test_request_id_is_echoed_and_generated(api):
    r = api.get("/health/live", headers={"X-Request-ID": "client-req-12345"})
    assert r.headers["X-Request-ID"] == "client-req-12345"
    assert api.get("/health/live", headers={"X-Request-ID": "bad id!"}).headers["X-Request-ID"] != "bad id!"


def test_submit_then_replay_returns_200_with_marker(api):
    first = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-rep-0001"))
    assert first.status_code == 201 and first.json()["status"] == "pending_approval"
    again = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-rep-0001"))
    assert again.status_code == 200 and again.headers["Idempotent-Replayed"] == "true"
    assert again.json()["id"] == first.json()["id"]


def test_full_approval_flow_over_http(api):
    rec = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-flow-0001")).json()
    ok = api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
                  headers=hdr("K-APPROVER-1"))
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    done = api.post(f"/api/v1/actions/{rec['id']}/execute", json={"payload": {**TRANSFER, "amount_cents": 150000}},
                    headers=hdr("K-REQ-AGENT-1"))
    assert done.status_code == 200 and done.json()["status"] == "executed"


def test_emergency_stop_http_blocks_approved_execution_and_audits_explicit_resume(api):
    rec = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "stop-http-001")).json()
    api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
             headers=hdr("K-APPROVER-1"))
    endpoint = "/api/v1/emergency-stop"
    initial = api.get(endpoint, headers=hdr("K-SENIOR-1")).json()
    assert initial["active"] is False and initial["version"] == 0
    stop = api.put(endpoint, headers=hdr("K-SENIOR-1"), json={
        "active": True, "reason": "Incident containment", "expected_version": 0,
    })
    assert stop.status_code == 200 and stop.json()["version"] == 1
    blocked = api.post(f"/api/v1/actions/{rec['id']}/execute", json={"payload": rec["payload"]},
                       headers=hdr("K-REQ-AGENT-1"))
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "EMERGENCY_STOP_ACTIVE"
    assert api.app.state.executor.side_effects == 0
    assert api.get(endpoint, headers=hdr("K-OTHER-REQ")).json()["active"] is False
    assert api.get(endpoint + "/events", headers=hdr("K-OTHER-REQ")).json() == []
    assert api.put(endpoint, headers=hdr("K-SENIOR-1"), json={
        "active": False, "reason": "Incident resolved", "expected_version": 1,
    }).status_code == 200
    assert api.post(f"/api/v1/actions/{rec['id']}/execute", json={"payload": rec["payload"]},
                    headers=hdr("K-REQ-AGENT-1")).json()["status"] == "executed"
    history = api.get(endpoint + "/events", headers=hdr("K-AUDITOR-1")).json()
    assert [event["active"] for event in history] == [False, True]


def test_emergency_stop_http_rejects_role_escalation_and_invalid_controls(api):
    endpoint = "/api/v1/emergency-stop"
    valid = {"active": True, "reason": "Incident containment", "expected_version": 0}
    assert api.get(endpoint).status_code == 401
    assert api.put(endpoint, json=valid, headers=hdr("K-APPROVER-1")).status_code == 403
    for invalid in ({"active": "false"}, {"reason": "x"}, {"expected_version": -1}, {"tenant_id": "t2"}):
        assert api.put(endpoint, json={**valid, **invalid}, headers=hdr("K-SENIOR-1")).status_code == 422
    assert api.get(endpoint + "/events", headers=hdr("K-SENIOR-1")).json() == []


def test_execute_with_changed_payload_is_409_and_revokes(api):
    rec = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-bind-0001")).json()
    api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
             headers=hdr("K-APPROVER-1"))
    r = api.post(f"/api/v1/actions/{rec['id']}/execute", json={"payload": {**TRANSFER, "amount_cents": 1}},
                 headers=hdr("K-REQ-AGENT-1"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "PAYLOAD_CHANGED_AFTER_APPROVAL"
    assert api.get(f"/api/v1/actions/{rec['id']}", headers=hdr("K-REQ-AGENT-1")).json()["status"] == "revoked"


def test_self_approval_over_http_is_403(api):
    rec = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-ALICE-REQ", "idem-self-0001")).json()
    r = api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
                 headers=hdr("K-ALICE-APP"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "SELF_APPROVAL_FORBIDDEN"


def test_expiry_over_http(api, clock):
    rec = api.post("/api/v1/actions", json=submit_body(250000), headers=hdr("K-REQ-AGENT-1", "idem-exp-00001")).json()
    clock.advance(601)
    r = api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
                 headers=hdr("K-APPROVER-1"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "APPROVAL_EXPIRED"


def test_escalation_over_http(api):
    rec = api.post("/api/v1/actions", json=submit_body(250000), headers=hdr("K-REQ-AGENT-1", "idem-esc-00001")).json()
    assert api.post(f"/api/v1/actions/{rec['id']}/escalate", json={"reason": "needs a senior"},
                    headers=hdr("K-APPROVER-1")).json()["status"] == "escalated"
    r = api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
                 headers=hdr("K-APPROVER-2"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "ESCALATION_REQUIRED"
    assert api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
                    headers=hdr("K-SENIOR-1")).status_code == 200


def test_execution_failure_maps_to_502_and_timeout_to_504(api):
    rec = api.post("/api/v1/actions", json=submit_body(250000), headers=hdr("K-REQ-AGENT-1", "idem-fail-0001")).json()
    api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
             headers=hdr("K-APPROVER-1"))
    failed = api.post(f"/api/v1/actions/{rec['id']}/execute",
                      json={"payload": {**TRANSFER, "amount_cents": 250000}, "simulate": "always_transient"},
                      headers=hdr("K-REQ-AGENT-1"))
    assert failed.status_code == 502 and failed.json()["error"]["code"] == "EXECUTOR_UNAVAILABLE"

    rec2 = api.post("/api/v1/actions", json=submit_body(250000), headers=hdr("K-REQ-AGENT-1", "idem-slow-0001")).json()
    api.post(f"/api/v1/actions/{rec2['id']}/approve", json={"payload_hash": rec2["payload_hash"]},
             headers=hdr("K-APPROVER-1"))
    slow = api.post(f"/api/v1/actions/{rec2['id']}/execute",
                    json={"payload": {**TRANSFER, "amount_cents": 250000}, "simulate": "slow"},
                    headers=hdr("K-REQ-AGENT-1"))
    assert slow.status_code == 504 and slow.json()["error"]["code"] == "DEPENDENCY_TIMEOUT"


def test_deadline_above_limit_is_rejected(api):
    body = {**submit_body(), "deadline_seconds": 999}
    assert api.post("/api/v1/actions", json=body, headers=hdr("K-REQ-AGENT-1", "idem-dl-00001")).status_code == 422


def test_requester_sees_only_own_requests_and_others_get_404(api):
    mine = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-own-00001")).json()
    assert [r["id"] for r in api.get("/api/v1/actions", headers=hdr("K-REQ-AGENT-2")).json()] == []
    assert api.get(f"/api/v1/actions/{mine['id']}", headers=hdr("K-REQ-AGENT-2")).status_code == 404
    assert [r["id"] for r in api.get("/api/v1/actions", headers=hdr("K-APPROVER-1")).json()] == [mine["id"]]


def test_auditor_is_read_only(api):
    rec = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-aud-00001")).json()
    assert api.get(f"/api/v1/actions/{rec['id']}/events", headers=hdr("K-AUDITOR-1")).status_code == 200
    r = api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
                 headers=hdr("K-AUDITOR-1"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "FORBIDDEN"


def test_tenant_isolation_hides_other_tenant_requests(api):
    mine = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-ten-00001")).json()
    assert api.get(f"/api/v1/actions/{mine['id']}", headers=hdr("K-OTHER-REQ")).status_code == 404
    assert api.post(f"/api/v1/actions/{mine['id']}/approve", json={"payload_hash": mine["payload_hash"]},
                    headers=hdr("K-OTHER-APP")).status_code == 404
    assert api.get("/api/v1/actions", headers=hdr("K-OTHER-APP")).json() == []


def test_blocked_action_returns_201_blocked_and_is_not_queued(api):
    r = api.post("/api/v1/actions", json=submit_body(action="format_disk", payload={"device": "sda"}),
                 headers=hdr("K-REQ-AGENT-1", "idem-blk-00001"))
    assert r.status_code == 201 and r.json()["status"] == "blocked"


def test_session_and_catalog_are_exposed(api):
    s = api.get("/api/v1/session", headers=hdr("K-AUDITOR-1")).json()
    assert s["role"] == "auditor" and s["catalog"]["transfer_funds"] == "medium"
    assert s["ttl_seconds"]["critical"] == 300


def test_code_explained_is_allowlisted(api):
    assert api.get("/api/v1/code/service", headers=hdr("K-AUDITOR-1")).status_code == 200
    assert api.get("/api/v1/code/..%2Fmain", headers=hdr("K-AUDITOR-1")).status_code == 404
    assert api.get("/api/v1/code/settings", headers=hdr("K-AUDITOR-1")).status_code == 404


def test_health_metrics_and_openapi_documentation(api):
    assert api.get("/health/live").json() == {"status": "ok"}
    assert api.get("/health/ready").json()["checks"]["database"] == "ok"
    metrics = api.get("/metrics").text
    assert "p35_gate_transitions_total" in metrics
    spec = api.get("/openapi.json").json()
    assert spec["info"]["title"] == "P35 Human Approval Gate"
    op = spec["paths"]["/api/v1/actions"]["post"]
    assert op["summary"] and op["description"] and op["tags"] == ["Approval gate"]
    assert "examples" in spec["components"]["schemas"]["ActionIn"]


def test_proposal_endpoint_validates_and_does_not_submit(api):
    r = api.post("/api/v1/proposals", json={"task": "Transfer 1500 dollars to vendor 7781"},
                 headers=hdr("K-REQ-AGENT-1"))
    assert r.status_code == 200 and r.json()["action_type"] == "transfer_funds" and r.json()["source"] == "fixture"
    assert api.get("/api/v1/actions", headers=hdr("K-REQ-AGENT-1")).json() == []


def test_role_limits_on_decisions(api):
    rec = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-role-00001")).json()
    assert api.post(f"/api/v1/actions/{rec['id']}/execute", json={"payload": TRANSFER},
                    headers=hdr("K-APPROVER-1")).status_code == 403
    assert api.post(f"/api/v1/actions/{rec['id']}/approve", json={"payload_hash": rec["payload_hash"]},
                    headers=hdr("K-REQ-AGENT-1")).status_code == 403


def test_list_filters_by_comma_separated_status_and_limit(api):
    first = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-list-00001")).json()
    second = api.post("/api/v1/actions", json=submit_body(), headers=hdr("K-REQ-AGENT-1", "idem-list-00002")).json()
    api.post(f"/api/v1/actions/{second['id']}/cancel", headers=hdr("K-REQ-AGENT-1"))
    listing = api.get("/api/v1/actions?status=pending_approval,escalated", headers=hdr("K-APPROVER-1")).json()
    open_ids = [r["id"] for r in listing]
    assert first["id"] in open_ids and second["id"] not in open_ids
    assert len(api.get("/api/v1/actions?limit=1", headers=hdr("K-APPROVER-1")).json()) == 1
    assert api.get("/api/v1/actions?limit=0", headers=hdr("K-APPROVER-1")).status_code == 422
