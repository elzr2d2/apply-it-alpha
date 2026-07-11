// Streams pipeline-run progress (POST /api/jobs/{id}/run/{stage}, see src/api.ts:runStage).
// Renders ONLY the backend-streamed `message` text verbatim, one line per event, keyed on
// `status` — never synthesizes CV/cover text and never asserts a verdict itself (truthfulness
// law / invariant 1). Runs only propose; nothing here writes, applies, or submits anything.
import type { RunEvent } from "../types";

interface RunConsoleProps {
  events: RunEvent[];
  running?: boolean;
}

function marker(status: RunEvent["status"]): string {
  if (status === "done") return "✓";
  if (status === "failed") return "✗";
  return "…";
}

export function RunConsole({ events, running = false }: RunConsoleProps) {
  return (
    <div className="run-console" role="log" aria-live="polite" aria-busy={running}>
      {events.length === 0 && (
        <div className="muted">{running ? "starting…" : "not run yet"}</div>
      )}
      {events.map((e, i) => (
        <div key={i} className={`run-line run-${e.status}`}>
          <span aria-hidden="true">▸</span> {e.agent} … {marker(e.status)}
          {e.message && <span className="run-message"> — {e.message}</span>}
        </div>
      ))}
    </div>
  );
}
