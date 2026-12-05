import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { BookOpen, Braces, FileText, GraduationCap, ListChecks, LogOut, Send, ShieldCheck, History } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import ApiExplorer from "./ApiExplorer";
import ApprovalQueue from "./ApprovalQueue";
import EmergencyStop from "./EmergencyStop";
import type { StopEvent, StopState } from "./EmergencyStop";
import Flow from "./Flow";
import Knowledge, { CODE_TABS } from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import { formatStatus, parsePayload, validateTask } from "./logic";
import type { ActionView, EventView, ProposalView, Session, Simulation } from "./types";

const WORK_PAGES = ["Approval Queue", "Submit Action", "Audit Trail", "Emergency Stop"] as const;
const KNOWLEDGE_PAGES = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"] as const;
const ICONS: Record<string, LucideIcon> = {
  "Approval Queue": ListChecks, "Submit Action": Send, "Audit Trail": History,
  "Emergency Stop": ShieldCheck,
  "About this Project": BookOpen, "Code Explained": Braces, "Tools & Frameworks": ShieldCheck,
  "Term Glossary": FileText, "API Explorer": Braces,
};
const SIMULATIONS: Simulation[] = ["none", "transient_once", "always_transient", "slow"];
const message = (failure: unknown, fallback: string) => (failure instanceof Error ? failure.message : fallback);

async function api<T>(path: string, key: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-API-Key", key);
  if (init.body) headers.set("Content-Type", "application/json");
  const response = await fetch(path, { ...init, headers });
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const envelope = data as { error?: { message?: string; code?: string } } | null;
    throw new Error(envelope?.error?.message ?? `Request failed (${response.status})`);
  }
  return data as T;
}

const newKey = () => (crypto.randomUUID ? crypto.randomUUID().replaceAll("-", "") : `${Date.now()}${Math.random()}`.replace(/\D/g, "").padEnd(16, "0"));

function Badge({ status }: { status: string }) {
  return <span className={`status status-${status}`}><span />{formatStatus(status)}</span>;
}

export default function App() {
  const [page, setPage] = useState<string>("Approval Queue");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [actions, setActions] = useState<ActionView[]>([]);
  const [stop, setStop] = useState<StopState | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [events, setEvents] = useState<EventView[]>([]);
  const [simulation, setSimulation] = useState<Simulation>("none");
  const [task, setTask] = useState("Transfer 1500 dollars to vendor account 7781 for invoice 4411");
  const [proposal, setProposal] = useState<ProposalView | null>(null);
  const [reference, setReference] = useState("");
  const [module, setModule] = useState<string>(CODE_TABS[0][0]);
  const [source, setSource] = useState("");

  const selected = actions.find((row) => row.id === selectedId) ?? null;
  const queue = actions;

  const signIn = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      const next = await api<Session>("/api/v1/session", keyDraft);
      setKey(keyDraft);
      setSession(next);
    } catch (failure) {
      setError(message(failure, "Sign-in failed."));
    }
  };

  const refresh = useCallback(async () => {
    if (!key) return;
    try {
      // Open work is always listed, however old it is. Recent outcomes fill in the rest.
      const [recent, open, executionGate] = await Promise.all([
        api<ActionView[]>("/api/v1/actions?limit=100", key),
        api<ActionView[]>("/api/v1/actions?status=pending_approval,escalated,approved&limit=200", key),
        api<StopState>("/api/v1/emergency-stop", key),
      ]);
      setStop(executionGate);
      const merged = new Map<string, ActionView>();
      for (const row of [...open, ...recent]) merged.set(row.id, row);
      setActions([...merged.values()].sort((a, b) => b.created_at.localeCompare(a.created_at)));
    } catch (failure) {
      setError(message(failure, "Could not load requests."));
    }
  }, [key]);

  const loadStopEvents = useCallback(
    () => api<StopEvent[]>("/api/v1/emergency-stop/events", key), [key],
  );

  useEffect(() => {
    if (!key) return;
    void refresh();
    const timer = window.setInterval(() => void refresh(), 3000);
    return () => window.clearInterval(timer);
  }, [key, refresh]);

  useEffect(() => {
    if (!key || !selectedId) { setEvents([]); return; }
    api<EventView[]>(`/api/v1/actions/${selectedId}/events`, key).then(setEvents).catch(() => setEvents([]));
  }, [key, selectedId, selected?.version]);

  useEffect(() => {
    if (!key || page !== "Code Explained") return;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`, key)
      .then((result) => setSource(result.source))
      .catch((failure) => setSource(message(failure, "Could not load the module.")));
  }, [key, page, module]);

  const run = async (label: string, work: () => Promise<ActionView | void>) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await work();
      if (result) setSelectedId(result.id);
      setNotice(label);
      await refresh();
    } catch (failure) {
      setError(message(failure, "The request failed."));
      await refresh();
    } finally {
      setBusy(false);
    }
  };

  const approve = (view: ActionView) => run("Approved against the reviewed hash.", () =>
    api<ActionView>(`/api/v1/actions/${view.id}/approve`, key, {
      method: "POST", body: JSON.stringify({ payload_hash: view.payload_hash, reason: "Reviewed the diff and hash." }),
    }));
  const deny = (view: ActionView, reason: string) => run("Denied.", () =>
    api<ActionView>(`/api/v1/actions/${view.id}/deny`, key, { method: "POST", body: JSON.stringify({ reason }) }));
  const escalate = (view: ActionView, reason: string) => run("Escalated to a senior approver.", () =>
    api<ActionView>(`/api/v1/actions/${view.id}/escalate`, key, { method: "POST", body: JSON.stringify({ reason }) }));
  const cancel = (view: ActionView) => run("Withdrawn.", () =>
    api<ActionView>(`/api/v1/actions/${view.id}/cancel`, key, { method: "POST" }));
  const execute = (view: ActionView) => run("Executed the approved payload.", () =>
    api<ActionView>(`/api/v1/actions/${view.id}/execute`, key, {
      method: "POST", body: JSON.stringify({ payload: view.payload, simulate: simulation }),
    }));

  const sweep = () => run("Expired overdue requests.", async () => {
    await api<{ expired: number }>("/api/v1/actions/sweep-expired", key, { method: "POST" });
  });

  const propose = async () => {
    const problem = validateTask(task);
    if (problem) { setError(problem); return; }
    setBusy(true);
    setError("");
    try {
      setProposal(await api<ProposalView>("/api/v1/proposals", key, { method: "POST", body: JSON.stringify({ task }) }));
    } catch (failure) {
      setError(message(failure, "The proposal was rejected."));
    } finally {
      setBusy(false);
    }
  };

  const submitProposal = async () => {
    if (!proposal) return;
    const parsed = parsePayload(reference);
    if (parsed.error) { setError(parsed.error); return; }
    const body = {
      purpose: proposal.purpose.length >= 5 ? proposal.purpose : "Agent-proposed action",
      action_type: proposal.action_type,
      payload: proposal.payload,
      reference_payload: parsed.value ?? undefined,
    };
    await run("Submitted to the gate.", async () => {
      const created = await api<ActionView>("/api/v1/actions", key, {
        method: "POST", headers: { "Idempotency-Key": newKey() }, body: JSON.stringify(body),
      });
      setSelectedId(created.id);
      setPage("Approval Queue");
      return created;
    });
  };

  if (!session) {
    return (
      <main className="signin">
        <section className="card signin-card">
          <span className="eyebrow">P35 · HUMAN APPROVAL GATE</span>
          <h1>Sign in with an API key</h1>
          <p>Your key decides your tenant, your identity and your role. The UI cannot change them.</p>
          <form onSubmit={signIn}>
            <label>API key
              <input type="password" autoComplete="off" value={keyDraft} onChange={(e) => setKeyDraft(e.target.value)} />
            </label>
            <button className="primary" type="submit" disabled={keyDraft.length < 32}>Sign in</button>
          </form>
          {error && <p className="error" role="alert">{error}</p>}
          <p className="muted">Local keys are in your .env file. Roles: requester, approver, senior approver, auditor.</p>
        </section>
      </main>
    );
  }

  const menuItem = (name: string) => {
    const Icon = ICONS[name] ?? FileText;
    return (
      <button key={name} className={page === name ? "nav-item active" : "nav-item"} onClick={() => setPage(name)}>
        <Icon size={16} /> {name}
      </button>
    );
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><ShieldCheck size={22} /><div><strong>P35</strong><span>Approval gate</span></div></div>
        <nav aria-label="Primary">
          <span className="nav-group">Work</span>
          {WORK_PAGES.map(menuItem)}
          <span className="nav-group">Knowledge Base</span>
          {KNOWLEDGE_PAGES.map(menuItem)}
          <span className="nav-group">Learn</span>
          <button className={page === "Check My Understanding" ? "nav-item active" : "nav-item"} onClick={() => setPage("Check My Understanding")}>
            <GraduationCap size={16} /> Check My Understanding
          </button>
        </nav>
        <div className="who">
          <span>{session.caller_id}</span><span className="muted">{session.role} · {session.tenant_id}</span>
          <button className="link" onClick={() => { setKey(""); setSession(null); setActions([]); setSelectedId(""); setStop(null); }}>
            <LogOut size={14} /> Sign out
          </button>
        </div>
      </aside>

      <main className="content">
        {(page === "Approval Queue" || page === "Audit Trail" || page === "Submit Action") && (
          <div className="toolbar">
            <span className="muted">Policy {session.policy_version} · provider {session.provider} · faults {session.fault_injection ? "on" : "off"}</span>
            {session.role === "approver" || session.role === "senior_approver" ? (
              <button className="secondary" onClick={sweep} disabled={busy}>Expire overdue</button>
            ) : null}
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="notice" role="status">{notice}</p>}
        {stop?.tenant_id === session.tenant_id && stop.active &&
          <p className="error" role="status">Emergency stop active: new executor attempts are blocked.</p>}

        {page === "Emergency Stop" && <EmergencyStop
          state={stop?.tenant_id === session.tenant_id ? stop : null}
          role={session.role} busy={busy} loadEvents={loadStopEvents} onError={setError}
          onChange={(active, reason) => {
            if (!stop) { setError("Load the execution gate before changing it."); return; }
            void run(active ? "Execution stopped." : "Execution resumed.", async () => {
              setStop(await api<StopState>("/api/v1/emergency-stop", key, {
                method: "PUT", body: JSON.stringify({ active, reason, expected_version: stop.version }),
              }));
            });
          }}
        />}

        {page === "Approval Queue" && (
          <section className="fade-in">
            <div className="section-heading"><span className="eyebrow">WORK</span>
              <h1>Approval queue</h1>
              <p>Requests waiting for a decision, with risk tier, payload diff and controls. Refreshes every three seconds.</p></div>
            {session.role === "requester" && (
              <label className="inline-select">Executor behaviour (fixture)
                <select value={simulation} onChange={(e) => setSimulation(e.target.value as Simulation)}>
                  {SIMULATIONS.map((option) => <option key={option} value={option}>{option}</option>)}
                </select>
              </label>
            )}
            <ApprovalQueue
              items={queue}
              role={session.role}
              callerId={session.caller_id}
              selectedId={selectedId}
              onSelect={setSelectedId}
              busy={busy}
              actions={{ approve, deny, escalate, cancel, execute }}
            />
            {selected && (
              <div className="card flow-card">
                <h2>Lifecycle of {selected.id.slice(0, 8)}</h2>
                <Flow view={selected} />
                <Badge status={selected.status} />
              </div>
            )}
          </section>
        )}

        {page === "Submit Action" && (
          <section className="fade-in">
            <div className="section-heading"><span className="eyebrow">WORK</span>
              <h1>Submit an agent action</h1>
              <p>The proposal is schema-checked, then the gate classifies it. Nothing runs until the gate allows it.</p></div>
            <div className="card form-card">
              <label>Task for the agent
                <textarea rows={3} value={task} onChange={(e) => setTask(e.target.value)} />
              </label>
              <button className="secondary" onClick={propose} disabled={busy}><Send size={15} /> Propose action</button>
              {proposal && (
                <div className="proposal">
                  <p><strong>{proposal.action_type}</strong> · source {proposal.source}</p>
                  <pre>{JSON.stringify(proposal.payload, null, 2)}</pre>
                  <label>Reference payload (optional JSON, the last reviewed version, to show a diff)
                    <textarea rows={4} value={reference} onChange={(e) => setReference(e.target.value)} placeholder='{"amount_cents": 150000}' />
                  </label>
                  <button className="primary" onClick={submitProposal} disabled={busy}>Submit to the gate</button>
                </div>
              )}
            </div>
          </section>
        )}

        {page === "Audit Trail" && (
          <section className="fade-in">
            <div className="section-heading"><span className="eyebrow">WORK</span>
              <h1>Audit trail</h1><p>Step, actor, outcome and policy version. Payload values are never copied here.</p></div>
            <label className="inline-select">Request
              <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
                <option value="">Choose a request</option>
                {actions.map((row) => <option key={row.id} value={row.id}>{row.action_type} · {formatStatus(row.status)} · {row.id.slice(0, 8)}</option>)}
              </select>
            </label>
            <table className="audit">
              <thead><tr><th>Step</th><th>Actor</th><th>Outcome</th><th>Policy</th><th>Payload hash</th></tr></thead>
              <tbody>{events.map((event) => (
                <tr key={event.id}><td>{event.step}</td><td>{event.actor}</td><td>{formatStatus(event.outcome)}</td>
                  <td>{event.policy_version}</td><td><code>{String(event.detail.payload_hash ?? "").slice(0, 12)}</code></td></tr>
              ))}</tbody>
            </table>
          </section>
        )}

        {KNOWLEDGE_PAGES.includes(page as (typeof KNOWLEDGE_PAGES)[number]) && page !== "API Explorer" && (
          <Knowledge page={page} module={module} setModule={setModule} source={source} />
        )}
        {page === "API Explorer" && <ApiExplorer />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
      </main>
    </div>
  );
}
