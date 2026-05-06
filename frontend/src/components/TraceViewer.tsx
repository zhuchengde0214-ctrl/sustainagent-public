import type { NodeEvent, TraceEntry } from "../types";

const NODE_ICONS: Record<string, string> = {
  context: "\ud83e\udde0",
  planner: "\ud83d\udccb",
  validator: "\u2705",
  executor: "\u2699\ufe0f",
  evaluator: "\ud83d\udd0d",
  memory: "\ud83d\udcbe",
};

/* ── Live pipeline progress (during streaming) ──────────────── */

export function PipelineProgress({ nodes, loading }: { nodes: NodeEvent[]; loading: boolean }) {
  if (nodes.length === 0 && !loading) return null;

  return (
    <div className="pipeline-progress">
      {nodes.map((n, i) => (
        <div key={i} className="pipeline-step">
          <span className="step-icon">{NODE_ICONS[n.key] ?? "\u25aa\ufe0f"}</span>
          <span className="step-label">{n.label}</span>
          <span className="step-detail">{formatNode(n)}</span>
        </div>
      ))}
      {loading && <div className="pipeline-loading">Processing...</div>}
    </div>
  );
}

function formatNode(n: NodeEvent): string {
  switch (n.key) {
    case "planner": {
      const skills = n.plan?.map((s) => s.skill).join(" \u2192 ") ?? "(empty)";
      const tag = (n.loop_count ?? 0) > 1 ? " \u27f3 re-plan" : "";
      return `${skills}${tag}`;
    }
    case "validator":
      if (n.forced_pass) return `Forced pass \u2014 ${n.force_reason}`;
      return n.passed ? "Passed" : `Failed (${n.errors?.length ?? 0} errors)`;
    case "executor":
      return n.steps?.map((s) => `${s.skill} ${s.success ? "\u2713" : "\u2717"}`).join(", ") ?? "";
    case "evaluator": {
      const tag = n.replan ? " \u21a9\ufe0f re-plan" : "";
      return `${n.result ?? "?"}${n.reason ? ` \u2014 ${n.reason}` : ""}${tag}`;
    }
    case "context":
      return n.doc_count ? `${n.doc_count} doc(s) retrieved` : "Memory resolved";
    case "memory":
      return "Session saved";
    default:
      return "";
  }
}

/* ── Full trace viewer (after completion) ───────────────────── */

export function TracePanel({ trace }: { trace: TraceEntry[] }) {
  if (trace.length === 0) return null;

  return (
    <div className="trace-panel">
      <h4>Execution Trace</h4>
      {trace.map((t, i) => (
        <div key={i} className="trace-entry">
          <div className="trace-header">
            <span className="trace-node">{t.node.replace("_node", "")}</span>
            <span className="trace-decision">{t.decision}</span>
            {t.loop_count != null && <span className="trace-loop">loop {t.loop_count}</span>}
          </div>
          {t.skills && t.skills.length > 0 && (
            <div className="trace-skills">Skills: {t.skills.join(", ")}</div>
          )}
          {t.reason && <div className="trace-reason">{t.reason}</div>}
          {t.errors && t.errors.length > 0 && (
            <div className="trace-errors">
              {t.errors.map((e, j) => <div key={j} className="trace-error">{e}</div>)}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
