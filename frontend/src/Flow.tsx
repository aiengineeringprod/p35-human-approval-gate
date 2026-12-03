import type { ActionView } from "./types";
import { activeStepIndex, flowSteps } from "./logic";

const NODE_X = [90, 270, 450, 630, 810];

/** Animated five-step lifecycle derived from the stored record. The marker moves to the active step. */
export default function Flow({ view }: { view: ActionView | null }) {
  const steps = flowSteps(view);
  const active = activeStepIndex(steps);
  return (
    <svg className="flow" viewBox="0 0 900 120" role="img" aria-label={`Lifecycle: ${steps.map((s) => `${s.label} ${s.state}`).join(", ")}`}>
      <line x1="90" y1="50" x2="810" y2="50" className="flow-track" />
      <circle className="flow-marker" cx={NODE_X[active]} cy="50" r="11" />
      {steps.map((step, index) => (
        <g key={step.label} className={`flow-node flow-${step.state}`}>
          <circle cx={NODE_X[index]} cy="50" r="16" />
          <text x={NODE_X[index]} y="54" textAnchor="middle" className="flow-glyph">
            {step.state === "done" ? "✓" : step.state === "blocked" ? "✕" : step.state === "skipped" ? "–" : step.state === "active" ? "●" : "○"}
          </text>
          <text x={NODE_X[index]} y="98" textAnchor="middle" className="flow-label">{step.label}</text>
        </g>
      ))}
    </svg>
  );
}
