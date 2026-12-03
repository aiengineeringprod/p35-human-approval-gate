import { describe, expect, it } from "vitest";
import {
  activeStepIndex, canCancel, canDecide, canEscalate, canExecute, canSeniorDecide, diffCounts, flowSteps,
  formatCountdown, isHex64, parsePayload, secondsLeft, validateTask,
} from "./logic";
import type { ActionView } from "./types";

const base: ActionView = {
  id: "a1", tenant_id: "t1", requester_id: "agent-1", purpose: "Pay invoice", action_type: "transfer_funds",
  payload: { amount_cents: 150000 }, payload_hash: "a".repeat(64), diff: [], risk_tier: "medium", rule_codes: [],
  route: "approval", status: "pending_approval", approver_id: null, approved_hash: null, decision_reason: null,
  escalated: false, expires_at: "2026-01-01T12:30:00Z", decided_at: null, executed_at: null, execution_attempts: 0,
  execution_outcome: null, error_code: null, deadline_seconds: 5, policy_version: "v1", request_id: "r",
  trace_id: "0".repeat(32), version: 1, created_at: "2026-01-01T12:00:00Z", updated_at: "2026-01-01T12:00:00Z",
};
const view = (patch: Partial<ActionView>) => ({ ...base, ...patch });

describe("separation of duties (display mirror of the server)", () => {
  it("lets an approver decide someone else's request", () => {
    expect(canDecide("approver", "approver-1", "agent-1")).toBe(true);
  });
  it("blocks self-approval even when the role is approver", () => {
    expect(canDecide("approver", "alice", "alice")).toBe(false);
  });
  it("never lets a requester or auditor decide", () => {
    expect(canDecide("requester", "agent-1", "agent-2")).toBe(false);
    expect(canDecide("auditor", "auditor-1", "agent-1")).toBe(false);
  });
  it("requires a senior approver once escalated or critical", () => {
    expect(canSeniorDecide("approver", view({ escalated: true }))).toBe(false);
    expect(canSeniorDecide("senior_approver", view({ escalated: true }))).toBe(true);
    expect(canSeniorDecide("approver", view({ risk_tier: "critical" }))).toBe(false);
    expect(canSeniorDecide("approver", view({ risk_tier: "high" }))).toBe(true);
  });
  it("lets only a non-requesting approver escalate a pending request", () => {
    expect(canEscalate("approver", "approver-1", base)).toBe(true);
    expect(canEscalate("approver", "agent-1", base)).toBe(false);
    expect(canEscalate("approver", "approver-1", view({ status: "escalated" }))).toBe(false);
  });
  it("lets only the requester cancel while awaiting and execute once approved", () => {
    expect(canCancel("requester", "agent-1", base)).toBe(true);
    expect(canCancel("requester", "agent-2", base)).toBe(false);
    expect(canExecute("requester", "agent-1", view({ status: "approved" }))).toBe(true);
    expect(canExecute("requester", "agent-1", base)).toBe(false);
  });
});

describe("countdown and formatting", () => {
  it("counts whole seconds and clamps at zero", () => {
    const now = Date.parse("2026-01-01T12:00:00Z");
    expect(secondsLeft("2026-01-01T12:05:00Z", now)).toBe(300);
    expect(secondsLeft("2026-01-01T11:00:00Z", now)).toBe(0);
    expect(secondsLeft(null, now)).toBeNull();
  });
  it("formats mm:ss and expiry", () => {
    expect(formatCountdown(65)).toBe("1:05 left");
    expect(formatCountdown(0)).toBe("expired");
    expect(formatCountdown(null)).toBe("no expiry");
  });
});

describe("payload diff and binding helpers", () => {
  it("counts added, removed and changed paths", () => {
    expect(
      diffCounts([
        { path: "a", change: "added", before: null, after: 1 },
        { path: "b", change: "removed", before: 1, after: null },
        { path: "c", change: "changed", before: 1, after: 2 },
        { path: "d", change: "changed", before: 1, after: 3 },
      ]),
    ).toEqual({ added: 1, removed: 1, changed: 2 });
  });
  it("recognises a valid SHA-256 hex digest only", () => {
    expect(isHex64("a".repeat(64))).toBe(true);
    expect(isHex64("A".repeat(64))).toBe(false);
    expect(isHex64("a".repeat(63))).toBe(false);
  });
  it("parses reference payloads and rejects arrays and invalid JSON", () => {
    expect(parsePayload('{"amount_cents": 5}').value).toEqual({ amount_cents: 5 });
    expect(parsePayload("[1]").error).toMatch(/object/);
    expect(parsePayload("{oops").error).toMatch(/not valid JSON/);
    expect(parsePayload("   ").value).toBeNull();
  });
  it("validates task length boundaries", () => {
    expect(validateTask("abcd")).not.toBeNull();
    expect(validateTask("abcde")).toBeNull();
    expect(validateTask("x".repeat(1001))).not.toBeNull();
  });
});

describe("lifecycle flow", () => {
  it("marks the human decision as the active step while awaiting", () => {
    const steps = flowSteps(view({ status: "pending_approval" }));
    expect(steps.map((s) => s.state)).toEqual(["done", "done", "active", "pending", "pending"]);
    expect(activeStepIndex(steps)).toBe(2);
  });
  it("skips the human steps for auto-approved low-risk actions", () => {
    const steps = flowSteps(view({ route: "auto", risk_tier: "low", status: "executed" }));
    expect(steps[2].state).toBe("skipped");
    expect(steps[4].state).toBe("done");
  });
  it("shows a revoked approval as blocked at the binding step", () => {
    const steps = flowSteps(view({ status: "revoked" }));
    expect(steps[3].state).toBe("blocked");
    expect(steps[4].state).toBe("blocked");
  });
  it("shows a blocked action as never queued", () => {
    const steps = flowSteps(view({ route: "blocked", status: "blocked", risk_tier: "blocked" }));
    expect(steps[2].state).toBe("skipped");
    expect(steps[4].state).toBe("blocked");
  });
  it("returns the pending skeleton without a record", () => {
    expect(flowSteps(null).every((s) => s.state === "pending")).toBe(true);
  });
});
