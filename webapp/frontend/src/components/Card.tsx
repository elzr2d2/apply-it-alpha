import type { CardProps } from "../contracts";
import { BOARD_COLUMNS, DERIVED_COLUMNS } from "../contracts";

const READINESS: [keyof CardProps["job"]["readiness"], string, string][] = [
  ["analysis", "Analysis", "Analysis"],
  ["cv", "CV", "Tailored CV"],
  ["audit", "Audit", "Truth audit PASS"],
  ["letter", "Letter", "Cover letter"],
  ["approved", "Approved", "Approved for submit"],
];

export function Card({ job, onOpen, onMove, onRun, syncing }: CardProps) {
  const audit = job.truth_audit;
  const badgeClass = audit === "PASS" ? "pass" : audit === "FAIL" ? "fail" : "pending";
  // Analyze only makes sense before analysis exists — once it does, the backend derives the card
  // into "To Review" (see webapp/backend/app/routers/jobs.py:derive_column), so gating on the
  // column too is belt-and-suspenders against a stale/mismatched readiness snapshot.
  const showAnalyze = Boolean(onRun) && job.column === "Found" && !job.readiness.analysis;
  return (
    <div
      className={`card${syncing ? " syncing" : ""}`}
      role="button"
      tabIndex={0}
      onClick={() => onOpen(job.id)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpen(job.id); }
      }}
    >
      <div className="card-head">
        <span className="avatar" aria-hidden>{(job.company || "?").charAt(0).toUpperCase()}</span>
        <div>
          <div className="card-title">{job.role}</div>
          <div className="card-sub">
            {job.company}{job.location ? ` · ${job.location}` : ""}
          </div>
        </div>
      </div>
      <div className="card-row">
        <span className="score">{job.match_score ?? "—"}</span>
        {audit && <span className={`badge ${badgeClass}`}>{audit}</span>}
        {job.next_action && <span className="chip" title={job.next_action}>next</span>}
        {syncing && <span className="chip chip-syncing" title="Saving the move to the server">Syncing…</span>}
        {showAnalyze && (
          <button
            type="button"
            className="btn"
            onClick={(e) => {
              e.stopPropagation(); // don't also open the card
              onRun!(job.id);
            }}
          >
            Analyze
          </button>
        )}
      </div>
      <div className="chips" style={{ marginTop: 8 }}>
        {READINESS.map(([k, label, title]) => (
          <span key={k} className={`chip ${job.readiness[k] ? "on" : "off"}`} title={title}>
            {label}
          </span>
        ))}
      </div>
      {onMove && (
        // Keyboard/pointer-accessible alternative to drag (WCAG 2.1.1). Native <select> is fully
        // operable by keyboard, switch, and screen reader with zero extra deps. stopPropagation
        // keeps interacting with it from opening the card. Derived columns and the current column
        // are disabled — a drop there is a no-op on the drag path too (KanbanBoard onDragEnd).
        <select
          className="card-move"
          aria-label={`Move ${job.role} at ${job.company} to another column`}
          value=""
          onClick={(e) => e.stopPropagation()}
          onKeyDown={(e) => e.stopPropagation()}
          onChange={(e) => {
            const col = e.target.value;
            if (col) onMove(job.id, col);
          }}
        >
          <option value="" disabled>Move to…</option>
          {BOARD_COLUMNS.map((c) => (
            <option key={c} value={c} disabled={DERIVED_COLUMNS.has(c) || c === job.column}>
              {c}{DERIVED_COLUMNS.has(c) ? " (auto)" : ""}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
