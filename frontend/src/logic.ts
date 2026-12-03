import type { ActionView, DiffChange, FlowStep, FlowState, GateStatus, Role, RiskTier } from "./types";

export const FLOW_LABELS = ["Submitted", "Risk classified", "Human decision", "Payload bound", "Settled"] as const;
export const AWAITING: GateStatus[] = ["pending_approval", "escalated"];
export const OPEN: GateStatus[] = ["pending_approval", "escalated", "approved"];
export const TERMINAL: GateStatus[] = [
  "denied", "cancelled", "expired", "revoked", "executed", "unknown_outcome", "failed", "blocked",
];
export const TIER_RANK: RiskTier[] = ["low", "medium", "high", "critical", "blocked"];

export const isTerminal = (status: GateStatus) => TERMINAL.includes(status);
export const isAwaiting = (status: GateStatus) => AWAITING.includes(status);
export const formatStatus = (status: string) => status.replaceAll("_", " ");

export const TIER_TEXT: Record<RiskTier, string> = {
  low: "Low: auto-approved by policy",
  medium: "Medium: one approver",
  high: "High: one approver, short window",
  critical: "Critical: senior approver only",
  blocked: "Blocked: denied by default",
};

/** Mirrors the server rules for display only. The server still enforces every one of them. */
export function canDecide(role: Role | undefined, callerId: string | undefined, requesterId: string): boolean {
  return (role === "approver" || role === "senior_approver") && callerId !== undefined && callerId !== requesterId;
}

export function canSeniorDecide(role: Role | undefined, view: Pick<ActionView, "escalated" | "risk_tier">): boolean {
  if (!(view.escalated || view.risk_tier === "critical")) return true;
  return role === "senior_approver";
}

export function canEscalate(role: Role | undefined, callerId: string | undefined, view: ActionView): boolean {
  return role === "approver" && callerId !== view.requester_id && view.status === "pending_approval";
}

export function canCancel(role: Role | undefined, callerId: string | undefined, view: ActionView): boolean {
  return role === "requester" && callerId === view.requester_id && isAwaiting(view.status);
}

export function canExecute(role: Role | undefined, callerId: string | undefined, view: ActionView): boolean {
  return role === "requester" && callerId === view.requester_id && view.status === "approved";
}

export function secondsLeft(expiresAt: string | null, nowMs: number): number | null {
  if (!expiresAt) return null;
  return Math.max(0, Math.floor((Date.parse(expiresAt) - nowMs) / 1000));
}

export function formatCountdown(seconds: number | null): string {
  if (seconds === null) return "no expiry";
  if (seconds <= 0) return "expired";
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")} left`;
}

export function diffCounts(diff: DiffChange[]) {
  return {
    added: diff.filter((c) => c.change === "added").length,
    removed: diff.filter((c) => c.change === "removed").length,
    changed: diff.filter((c) => c.change === "changed").length,
  };
}

export function formatValue(value: unknown): string {
  if (value === undefined || value === null) return "none";
  return typeof value === "string" ? value : JSON.stringify(value);
}

/**
 * Five-step lifecycle derived only from the persisted record. Pure, so the UI shows what the server
 * recorded and nothing the client invented.
 */
export function flowSteps(view: Pick<ActionView, "status" | "route"> | null): FlowStep[] {
  const steps: FlowStep[] = FLOW_LABELS.map((label) => ({ label, state: "pending" as FlowState }));
  if (!view) return steps;
  const [submitted, classified, decision, bound, settled] = steps;
  submitted.state = "done";
  classified.state = "done";
  const status = view.status;

  if (view.route === "blocked") {
    decision.state = "skipped";
    bound.state = "skipped";
    settled.state = "blocked";
    return steps;
  }
  if (view.route === "auto") decision.state = "skipped";
  else if (isAwaiting(status)) decision.state = "active";
  else if (["denied", "cancelled", "expired"].includes(status)) decision.state = "blocked";
  else decision.state = "done";

  switch (status) {
    case "pending_approval":
    case "escalated":
      bound.state = "pending";
      settled.state = "pending";
      break;
    case "approved":
      bound.state = "active";
      settled.state = "pending";
      break;
    case "executed":
      bound.state = "done";
      settled.state = "done";
      break;
    case "unknown_outcome":
    case "failed":
      bound.state = "done";
      settled.state = "blocked";
      break;
    case "revoked":
      bound.state = "blocked";
      settled.state = "blocked";
      break;
    case "denied":
    case "cancelled":
      bound.state = "skipped";
      settled.state = "skipped";
      break;
    case "expired":
      bound.state = "skipped";
      settled.state = "blocked";
      break;
    default:
      break;
  }
  return steps;
}

/** Index of the step that should carry the moving marker. */
export function activeStepIndex(steps: FlowStep[]): number {
  const index = steps.findIndex((step) => step.state === "active");
  return index >= 0 ? index : steps.length - 1;
}

export function isHex64(value: string): boolean {
  return /^[a-f0-9]{64}$/.test(value);
}

export function validateTask(task: string): string | null {
  if (task.trim().length < 5) return "Describe the task in at least 5 characters.";
  if (task.length > 1000) return "Keep the task under 1000 characters.";
  return null;
}

export function parsePayload(text: string): { value: Record<string, unknown> | null; error: string | null } {
  if (!text.trim()) return { value: null, error: null };
  try {
    const parsed: unknown = JSON.parse(text);
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { value: null, error: "The reference payload must be a JSON object." };
    }
    return { value: parsed as Record<string, unknown>, error: null };
  } catch {
    return { value: null, error: "The reference payload is not valid JSON." };
  }
}
