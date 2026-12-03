import { BookOpen, Layers, ShieldCheck } from "lucide-react";
import { glossary, tools } from "./knowledge-data";

export const CODE_TABS: [string, string][] = [
  ["service", "The gate service: the only place that combines rules, transitions, persistence and execution"],
  ["submit", "Creation: routing a classified action to auto-approval, human review or a block"],
  ["approve", "Approval: role, self-approval, senior requirement, expiry and payload binding"],
  ["escalate", "Escalation: moving a pending request to a senior approver"],
  ["execute", "Execution: exact-payload check, then a bounded, deadline-limited executor call"],
  ["expire", "Expiry: the TTL check used on every decision and by the sweep"],
  ["revoke", "Revocation: an approved payload that changed can never be used again"],
  ["state-machine", "The legal transition table that the unit tests check against each module"],
  ["guards", "Shared guards: self-approval, senior requirement and expiry boundaries"],
  ["rules-engine", "Risk engine: the highest verdict across the catalog and rules wins"],
  ["rule-financial", "Risk rule: transfer thresholds with inclusive boundaries"],
  ["rule-destructive", "Risk rule: broad-scope delete or grant is CRITICAL"],
  ["rule-external", "Risk rule: email outside the allowlist is HIGH"],
  ["canonical", "Canonical JSON and the SHA-256 payload hash that every approval binds to"],
  ["executor", "Executor port: retry budget, deadline and the unknown-outcome rule"],
  ["store-sql", "PostgreSQL repository with optimistic concurrency and an audit table"],
  ["proposer", "Proposals: model output validated against a strict schema before use"],
  ["routes", "HTTP routes, role checks and the error envelope"],
  ["api", "FastAPI application: middleware, exception handlers and OpenAPI metadata"],
];

const lanes = [
  { tier: "Low", title: "Auto-approved", caption: "Policy approves, then the executor runs", cls: "low" },
  { tier: "Medium", title: "One approver", caption: "Window of 30 minutes", cls: "medium" },
  { tier: "High", title: "One approver", caption: "Window of 10 minutes", cls: "high" },
  { tier: "Critical", title: "Senior only", caption: "Window of 5 minutes", cls: "critical" },
];

/** Inline SVG: four risk tiers, each with its approver rule and expiry window. */
export function TierInfographic() {
  return (
    <figure className="infographic" aria-label="Risk tiers and who may decide">
      <svg viewBox="0 0 900 200" role="img" aria-labelledby="tier-title">
        <title id="tier-title">Four risk tiers, each with its decision rule</title>
        {lanes.map((lane, index) => {
          const x = 20 + index * 222;
          return (
            <g key={lane.tier} className="infographic-node" style={{ animationDelay: `${index * 0.12}s` }}>
              <rect x={x} y="24" width="200" height="152" rx="14" className={`tier-box tier-${lane.cls}`} />
              <text x={x + 18} y="56" className="svg-kicker">{lane.tier.toUpperCase()}</text>
              <text x={x + 18} y="92" className="svg-title">{lane.title}</text>
              <text x={x + 18} y="124" className="svg-caption">{lane.caption}</text>
            </g>
          );
        })}
        <text x="20" y="194" className="svg-caption">Blocked (not in the catalog) is refused outright and is never queued.</text>
      </svg>
      <figcaption>The highest verdict wins. A rule can raise a tier but never lower it.</figcaption>
    </figure>
  );
}

/** Inline SVG: how an approval is bound to the exact payload, and what a change does. */
export function BindingInfographic() {
  return (
    <figure className="infographic" aria-label="Payload binding flow">
      <svg viewBox="0 0 900 220" role="img" aria-labelledby="binding-title">
        <title id="binding-title">Payload is hashed, the approval records the hash, and a changed payload revokes it</title>
        <g className="infographic-node">
          <rect x="20" y="30" width="180" height="60" rx="12" className="tier-box tier-low" />
          <text x="110" y="66" className="svg-title" textAnchor="middle">Payload</text>
        </g>
        <path d="M200 60 H290" className="flow-line" />
        <g className="infographic-node" style={{ animationDelay: "0.2s" }}>
          <rect x="290" y="30" width="200" height="60" rx="12" className="tier-box tier-medium" />
          <text x="390" y="58" className="svg-title" textAnchor="middle">SHA-256</text>
          <text x="390" y="78" className="svg-caption" textAnchor="middle">64 hex characters</text>
        </g>
        <path d="M490 60 H580" className="flow-line" />
        <g className="infographic-node" style={{ animationDelay: "0.4s" }}>
          <rect x="580" y="30" width="300" height="60" rx="12" className="tier-box tier-high" />
          <text x="730" y="58" className="svg-title" textAnchor="middle">Approval stores the hash</text>
          <text x="730" y="78" className="svg-caption" textAnchor="middle">execute must match it</text>
        </g>
        <path d="M110 90 V150 H390" className="flow-line flow-line-alert" />
        <g className="infographic-node" style={{ animationDelay: "0.6s" }}>
          <rect x="290" y="150" width="400" height="52" rx="12" className="tier-box tier-critical" />
          <text x="490" y="182" className="svg-title" textAnchor="middle">Changed payload: different hash, approval revoked</text>
        </g>
      </svg>
      <figcaption>Changing one byte after approval produces a different digest, so the old approval cannot be used.</figcaption>
    </figure>
  );
}

/** Inline SVG: the request lifecycle with its terminal branches. */
export function LifecycleInfographic() {
  const nodes: [string, number, number][] = [
    ["Submitted", 20, 90], ["Classified", 180, 90], ["Pending", 340, 90], ["Approved", 500, 90], ["Executed", 660, 90],
  ];
  return (
    <figure className="infographic" aria-label="Gate lifecycle">
      <svg viewBox="0 0 900 230" role="img" aria-labelledby="life-title">
        <title id="life-title">Gate lifecycle from submission to settlement, with denied, expired and revoked branches</title>
        {nodes.map(([label, x, y], index) => (
          <g key={label} className="infographic-node" style={{ animationDelay: `${index * 0.1}s` }}>
            <rect x={x} y={y} width="130" height="50" rx="12" className="tier-box tier-low" />
            <text x={x + 65} y={y + 31} className="svg-title" textAnchor="middle">{label}</text>
          </g>
        ))}
        <path d="M150 115 H180 M310 115 H340 M470 115 H500 M630 115 H660" className="flow-line" />
        <g className="infographic-node" style={{ animationDelay: "0.6s" }}>
          <rect x="340" y="20" width="130" height="44" rx="12" className="tier-box tier-high" />
          <text x="405" y="47" className="svg-title" textAnchor="middle">Denied</text>
          <rect x="340" y="176" width="130" height="44" rx="12" className="tier-box tier-critical" />
          <text x="405" y="203" className="svg-title" textAnchor="middle">Expired</text>
          <rect x="500" y="176" width="130" height="44" rx="12" className="tier-box tier-critical" />
          <text x="565" y="203" className="svg-title" textAnchor="middle">Revoked</text>
        </g>
        <path d="M405 90 V64" className="flow-line flow-line-alert" />
        <path d="M405 140 V176" className="flow-line flow-line-alert" />
        <path d="M565 140 V176" className="flow-line flow-line-alert" />
      </svg>
      <figcaption>Every terminal state is recorded with the policy version and the actor. Nothing is silently reopened.</figcaption>
    </figure>
  );
}

function Architecture() {
  return (
    <figure className="infographic" aria-label="Request path">
      <svg viewBox="0 0 900 120" role="img" aria-labelledby="arch-title">
        <title id="arch-title">Requester, gate API, risk engine, reviewer, executor and audit trail</title>
        {["Agent", "Gate API", "Risk engine", "Reviewer", "Executor", "Audit"].map((label, index) => (
          <g key={label} className="infographic-node" style={{ animationDelay: `${index * 0.1}s` }}>
            <rect x={20 + index * 150} y="30" width="120" height="56" rx="12" className="tier-box tier-medium" />
            <text x={80 + index * 150} y="63" className="svg-title" textAnchor="middle">{label}</text>
          </g>
        ))}
      </svg>
      <figcaption>Authentication and tenant scope are established at the Gate API before any rule runs.</figcaption>
    </figure>
  );
}

export default function Knowledge({
  page, module, setModule, source,
}: { page: string; module: string; setModule: (value: string) => void; source: string }) {
  if (page === "About this Project") {
    return (
      <section className="fade-in knowledge">
        <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE</span>
          <h1>About this Project</h1>
          <p>P35 is a human approval gate for agent actions: risk tiers decide which actions need a person, approvals are bound to the exact payload, and every decision is recorded.</p></div>
        <div className="card-grid">
          <article className="card"><ShieldCheck size={20} /><h3>What it proves</h3>
            <p>A changed payload cannot ride an old approval. A requester cannot approve their own request. Approvals expire and can be escalated. Retries are bounded and timeouts are never retried blindly.</p></article>
          <article className="card"><Layers size={20} /><h3>What it deliberately leaves out</h3>
            <p>No real payment or email is sent. Azure is not called in this build. Retention schedules, rate limiting at the edge and key rotation are documented as deferred.</p></article>
        </div>
        <h2>Risk tiers</h2><TierInfographic />
        <h2>Payload binding</h2><BindingInfographic />
        <h2>Lifecycle</h2><LifecycleInfographic />
        <h2>Request path</h2><Architecture />
      </section>
    );
  }
  if (page === "Code Explained") {
    return (
      <section className="fade-in knowledge">
        <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE</span>
          <h1>Code Explained</h1>
          <p>The project's own source, read through an allowlisted endpoint. Only the modules listed here are readable.</p></div>
        <div className="tabs code-tabs" aria-label="Code modules">
          {CODE_TABS.map(([name]) => (
            <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}</button>
          ))}
        </div>
        <p className="muted">{CODE_TABS.find(([name]) => name === module)?.[1]}</p>
        <pre className="code-block" aria-label="Source code"><code>{source || "Loading the module from the API..."}</code></pre>
      </section>
    );
  }
  if (page === "Tools & Frameworks") {
    return (
      <section className="fade-in knowledge">
        <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE</span>
          <h1>Tools &amp; Frameworks</h1><p>What each technology does here and why it was chosen.</p></div>
        <div className="card-grid">{tools.map(([name, why, where]) => (
          <article className="card" key={name}><BookOpen size={18} /><h3>{name}</h3><p>{why}</p><code className="path">{where}</code></article>
        ))}</div>
      </section>
    );
  }
  return (
    <section className="fade-in knowledge">
      <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE</span>
        <h1>Term Glossary</h1><p>Words used in the gate, the API and the approval queue.</p></div>
      <dl className="glossary">{glossary.map(([term, meaning]) => (
        <div key={term}><dt>{term}</dt><dd>{meaning}</dd></div>
      ))}</dl>
    </section>
  );
}
