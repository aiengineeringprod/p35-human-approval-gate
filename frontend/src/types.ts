export type Role = "requester" | "approver" | "senior_approver" | "auditor";
export type RiskTier = "low" | "medium" | "high" | "critical" | "blocked";
export type Route = "auto" | "approval" | "blocked";
export type Simulation = "none" | "transient_once" | "always_transient" | "slow";

export type GateStatus =
  | "pending_approval"
  | "escalated"
  | "approved"
  | "denied"
  | "cancelled"
  | "expired"
  | "revoked"
  | "executed"
  | "unknown_outcome"
  | "failed"
  | "blocked";

export interface Session {
  tenant_id: string;
  caller_id: string;
  role: Role;
  provider: "fixture" | "azure";
  policy_version: string;
  fault_injection: boolean;
  catalog: Record<string, RiskTier>;
  rules: { rule_id: string; description: string }[];
  ttl_seconds: Record<string, number>;
}

export interface DiffChange {
  path: string;
  change: "added" | "removed" | "changed";
  before: unknown;
  after: unknown;
}

export interface ActionView {
  id: string;
  tenant_id: string;
  requester_id: string;
  purpose: string;
  action_type: string;
  payload: Record<string, unknown>;
  payload_hash: string;
  diff: DiffChange[];
  risk_tier: RiskTier;
  rule_codes: string[];
  route: Route;
  status: GateStatus;
  approver_id: string | null;
  approved_hash: string | null;
  decision_reason: string | null;
  escalated: boolean;
  expires_at: string | null;
  decided_at: string | null;
  executed_at: string | null;
  execution_attempts: number;
  execution_outcome: string | null;
  error_code: string | null;
  deadline_seconds: number;
  policy_version: string;
  request_id: string;
  trace_id: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface EventView {
  id: number;
  step: string;
  action: string;
  actor: string;
  outcome: string;
  policy_version: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface ProposalView {
  action_type: string;
  purpose: string;
  payload: Record<string, unknown>;
  rationale: string;
  source: "fixture" | "azure";
}

export type FlowState = "done" | "active" | "pending" | "skipped" | "blocked";
export interface FlowStep {
  label: string;
  state: FlowState;
}

export interface ApiOperation {
  path: string;
  method: string;
  summary: string;
}
