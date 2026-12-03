import { useEffect, useState } from "react";
import { AlertTriangle, ArrowUpRight, Check, Clock, GitCompare, X } from "lucide-react";
import type { ActionView, DiffChange, Role } from "./types";
import { canCancel, canDecide, canEscalate, canExecute, canSeniorDecide, diffCounts, formatCountdown, formatStatus, formatValue, isAwaiting, secondsLeft, TIER_TEXT } from "./logic";

export interface QueueActions {
  approve: (view: ActionView) => void;
  deny: (view: ActionView, reason: string) => void;
  escalate: (view: ActionView, reason: string) => void;
  cancel: (view: ActionView) => void;
  execute: (view: ActionView) => void;
}

function DiffTable({ diff }: { diff: DiffChange[] }) {
  if (diff.length === 0) return <p className="muted">No reference payload was supplied, so there is no diff to show.</p>;
  return (
    <table className="diff" aria-label="Payload diff against the reference">
      <thead><tr><th>Field</th><th>Change</th><th>Before</th><th>After</th></tr></thead>
      <tbody>{diff.map((row) => (
        <tr key={`${row.path}-${row.change}`} className={`diff-${row.change}`}>
          <td><code>{row.path}</code></td>
          <td><span className={`change change-${row.change}`}>{row.change}</span></td>
          <td>{formatValue(row.before)}</td>
          <td>{formatValue(row.after)}</td>
        </tr>
      ))}</tbody>
    </table>
  );
}

export default function ApprovalQueue({
  items, role, callerId, selectedId, onSelect, actions, busy,
}: {
  items: ActionView[];
  role: Role;
  callerId: string;
  selectedId: string;
  onSelect: (id: string) => void;
  actions: QueueActions;
  busy: boolean;
}) {
  const [now, setNow] = useState(() => Date.now());
  const [reason, setReason] = useState("Reviewed against the invoice and policy.");
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  if (items.length === 0) {
    return <div className="empty" role="status">Nothing waiting for a decision. Submit an action to see it arrive here.</div>;
  }
  return (
    <ol className="queue" aria-label="Approval queue">
      {items.map((item, index) => {
        const left = secondsLeft(item.expires_at, now);
        const counts = diffCounts(item.diff);
        const selected = selectedId === item.id;
        const pending = isAwaiting(item.status);
        const mayDecide = canDecide(role, callerId, item.requester_id);
        const seniorOk = canSeniorDecide(role, item);
        return (
          <li key={item.id} className={`queue-card tier-${item.risk_tier} ${selected ? "selected" : ""} ${pending ? "awaiting" : ""}`}
            style={{ animationDelay: `${index * 0.08}s` }}>
            <button className="queue-head" onClick={() => onSelect(item.id)} aria-expanded={selected}>
              <span className={`tier-pill tier-${item.risk_tier}`}>{item.risk_tier}</span>
              <span className="queue-title"><strong>{item.action_type}</strong> {item.purpose}</span>
              <span className={`status status-${item.status}`}><span />{formatStatus(item.status)}</span>
              {pending && <span className="countdown"><Clock size={14} /> {formatCountdown(left)}</span>}
            </button>
            {selected && (
              <div className="queue-body">
                <p className="muted">{TIER_TEXT[item.risk_tier]} · rules: {item.rule_codes.length ? item.rule_codes.join(", ") : "none fired"}</p>
                <div className="hash-row"><span>Payload hash</span><code title="The approval binds to this exact digest">{item.payload_hash}</code></div>
                <h3><GitCompare size={16} /> Payload diff <span className="muted">+{counts.added} −{counts.removed} ~{counts.changed}</span></h3>
                <DiffTable diff={item.diff} />
                <details className="payload"><summary>Full payload</summary><pre>{JSON.stringify(item.payload, null, 2)}</pre></details>
                {item.decision_reason && <p className="reason"><AlertTriangle size={14} /> {item.decision_reason}</p>}
                <div className="decision-row">
                  {pending && mayDecide && seniorOk && (
                    <button className="primary" disabled={busy} onClick={() => actions.approve(item)}>
                      <Check size={15} /> Approve this payload
                    </button>
                  )}
                  {pending && mayDecide && seniorOk && (
                    <button className="danger" disabled={busy} onClick={() => actions.deny(item, reason)}>
                      <X size={15} /> Deny
                    </button>
                  )}
                  {pending && canEscalate(role, callerId, item) && (
                    <button className="secondary" disabled={busy} onClick={() => actions.escalate(item, reason)}>
                      <ArrowUpRight size={15} /> Escalate to senior
                    </button>
                  )}
                  {canCancel(role, callerId, item) && (
                    <button className="secondary" disabled={busy} onClick={() => actions.cancel(item)}>Withdraw</button>
                  )}
                  {canExecute(role, callerId, item) && (
                    <button className="primary" disabled={busy} onClick={() => actions.execute(item)}>Execute approved payload</button>
                  )}
                  {pending && !mayDecide && role !== "requester" && role !== "auditor" && (
                    <span className="muted">You cannot decide your own request.</span>
                  )}
                  {pending && role !== "requester" && role !== "auditor" && !seniorOk && (
                    <span className="muted">Needs a senior approver.</span>
                  )}
                </div>
                {pending && role !== "requester" && role !== "auditor" && (
                  <label className="reason-field">Reason
                    <input value={reason} maxLength={300} onChange={(event) => setReason(event.target.value)} />
                  </label>
                )}
                <button className="link" onClick={() => onSelect("")}>Collapse</button>
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
