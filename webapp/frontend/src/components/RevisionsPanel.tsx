// Lists proposed/applied revisions for a job's artifact (cv) and lets a human apply a passing,
// not-yet-applied proposal. Applying is the human gate act itself — this is a plain button, not a
// confirm modal (unlike mark-submitted/cancel in FinalActions, which touch human-attested status).
// FAIL revisions never render an Apply button: the backend would 409 reject the apply anyway, and
// offering the action would only invite a doomed click.
import { useState } from "react";
import { api } from "../api";
import type { RevisionsPanelProps } from "../contracts";

export function RevisionsPanel({ jobId, revisions, onApplied }: RevisionsPanelProps) {
  const [applyingId, setApplyingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleApply = async (revId: number) => {
    setError(null);
    setApplyingId(revId);
    try {
      await api.applyRevision(jobId, revId);
      onApplied(); // parent re-reads review/diff/revisions verbatim; never synthesized here
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setApplyingId(null);
    }
  };

  return (
    <div className="panel">
      <h2>Revisions</h2>
      {revisions.length === 0 ? (
        <div className="muted">No proposed revisions yet.</div>
      ) : (
        <ul className="revision-list">
          {revisions.map((rev) => {
            const verdict = rev.truth_audit;
            const verdictClass = verdict === "PASS" ? "pass" : verdict === "FAIL" ? "fail" : "pending";
            const canApply = !rev.applied && verdict === "PASS";
            return (
              <li key={rev.id} className="revision-row">
                <span className="rev-no">Rev #{rev.rev_no}</span>
                <span className="chip">{rev.origin}</span>
                <span className={`badge ${verdictClass}`}>{verdict ?? "pending"}</span>
                {rev.applied ? (
                  <span className="chip on">applied</span>
                ) : canApply ? (
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={applyingId === rev.id}
                    onClick={() => void handleApply(rev.id)}
                  >
                    {applyingId === rev.id ? "Applying…" : "Apply"}
                  </button>
                ) : (
                  <span className="muted">not applied</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {error && (
        <div className="error-line" role="alert">
          <span>{error}</span>
        </div>
      )}
    </div>
  );
}
