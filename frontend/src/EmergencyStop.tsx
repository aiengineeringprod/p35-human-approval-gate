import { useEffect, useState } from "react";

export interface StopState {
  tenant_id: string;
  active: boolean;
  version: number;
  reason: string | null;
  changed_by: string | null;
  updated_at: string | null;
}

export interface StopEvent extends StopState {
  id: number;
}

interface Props {
  state: StopState | null;
  role: string;
  busy: boolean;
  loadEvents: () => Promise<StopEvent[]>;
  onChange: (active: boolean, reason: string) => void;
  onError: (message: string) => void;
}

export default function EmergencyStop({ state, role, busy, loadEvents, onChange, onError }: Props) {
  const [reason, setReason] = useState("");
  const [events, setEvents] = useState<StopEvent[]>([]);
  useEffect(() => {
    let current = true;
    loadEvents().then((values) => { if (current) setEvents(values); })
      .catch((error: unknown) => {
        if (current) onError(error instanceof Error ? error.message : "Could not load stop history.");
      });
    return () => { current = false; };
  }, [loadEvents, state?.version, onError]);

  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">EXECUTION SAFETY</span>
      <h1>Emergency stop</h1>
      <p>Every automatic or approved executor attempt, including retries, rechecks this tenant gate.</p>
    </div>
    <div className="card form-card">
      <svg width="100" height="100" viewBox="0 0 100 100" role="img"
        aria-label={!state ? "Loading execution gate" : state.active ? "Execution stopped" : "Execution enabled"}>
        <circle cx="50" cy="50" r="38" fill="none" stroke={state?.active ? "#b54708" : "#087f73"} strokeWidth="12" />
        <rect x="35" y="35" width="30" height="30" rx="5" fill={state?.active ? "#b54708" : "#087f73"} />
      </svg>
      <h2>{state ? (state.active ? "Execution stopped" : "Execution enabled") : "Loading execution gate..."}</h2>
      <p>Version {state?.version ?? "-"} · Changed by {state?.changed_by ?? "No change yet"}</p>
      <p>{state?.reason ?? "New tenants start with execution enabled."}</p>
      <p className="muted">Already admitted calls may finish; this does not cancel remote side effects.
        Approvals keep their original hash and expiry. Resuming requires an explicit senior decision.</p>
      {role === "senior_approver" ? <>
        <label>Reason for stop or resume
          <textarea value={reason} minLength={5} maxLength={300}
            onChange={(event) => setReason(event.target.value)} />
        </label>
        <button className="primary" disabled={!state || busy || reason.trim().length < 5}
          onClick={() => { if (state) onChange(!state.active, reason.trim()); }}>
          {state?.active ? "Resume execution" : "Activate emergency stop"}
        </button>
      </> : <p>Only a senior approver can stop or resume execution.</p>}
    </div>
    <h2>Stop / resume audit history</h2>
    <div style={{ overflowX: "auto" }}><table className="audit">
      <thead><tr><th>Version</th><th>State</th><th>Actor</th><th>Reason</th><th>Time</th></tr></thead>
      <tbody>{events.map((event) => <tr key={event.id}>
        <td>{event.version}</td><td>{event.active ? "Stopped" : "Enabled"}</td>
        <td>{event.changed_by}</td><td>{event.reason}</td><td>{event.updated_at}</td>
      </tr>)}</tbody>
    </table></div>
  </section>;
}
