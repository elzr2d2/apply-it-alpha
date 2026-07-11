import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { DiffView } from "../components/DiffView";
import { PageHeader } from "../components/PageHeader";
import { EvidencePanel } from "../components/EvidencePanel";
import { ChatDock } from "../components/ChatDock";
import { RevisionsPanel } from "../components/RevisionsPanel";
import { FinalActions } from "../components/FinalActions";
import { RunConsole } from "../components/RunConsole";
import { Skeleton } from "../components/Skeleton";
import { api, runStage } from "../api";
import type { ReviewPayload, DiffResult, Revision, RunEvent } from "../types";
import type { ReviewPageProps } from "../contracts";

export function ReviewPage({ jobId, onBack }: ReviewPageProps) {
  const [review, setReview] = useState<ReviewPayload | null>(null);
  const [diff, setDiff] = useState<DiffResult | null>(null);
  const [revs, setRevs] = useState<Revision[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [runEvents, setRunEvents] = useState<RunEvent[]>([]);
  const [running, setRunning] = useState(false);
  const stopRunRef = useRef<(() => void) | null>(null);

  const reloadDiffAndRevs = useCallback(async () => {
    try {
      const d = await api.diff(jobId, "cv");
      setDiff(d);
    } catch {
      setDiff(null);
    }
    try {
      const r = await api.revisions(jobId, "cv");
      setRevs(r);
    } catch {
      setRevs([]);
    }
  }, [jobId]);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const r = await api.review(jobId);
      setReview(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : "failed to load review");
    }
    await reloadDiffAndRevs();
  }, [jobId, reloadDiffAndRevs]);

  const load = useCallback(() => {
    let active = true;
    setLoading(true);
    setReview(null);
    setDiff(null);
    setRevs([]);
    setError(null);
    (async () => {
      try {
        const r = await api.review(jobId);
        if (active) setReview(r);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "failed to load review");
      }
      try {
        const d = await api.diff(jobId, "cv");
        if (active) setDiff(d);
      } catch {
        if (active) setDiff(null);
      }
      try {
        const rv = await api.revisions(jobId, "cv");
        if (active) setRevs(rv);
      } catch {
        if (active) setRevs([]);
      }
      if (active) setLoading(false);
    })();
    return () => { active = false; };
  }, [jobId]);

  useEffect(() => load(), [load]);

  // Stop any in-flight run if the page unmounts or the job changes underneath us.
  useEffect(() => () => stopRunRef.current?.(), [jobId]);

  const handleRunPipeline = useCallback(() => {
    stopRunRef.current?.();
    setRunEvents([]);
    setRunning(true);
    stopRunRef.current = runStage(jobId, "full", (e) => {
      setRunEvents((prev) => [...prev, e]);
      if (e.status !== "running") {
        setRunning(false);
        refresh(); // run/full only PROPOSES revisions; refresh re-reads the review payload as-is
      }
    });
  }, [jobId, refresh]);

  const audit = review?.truth_audit ?? null;
  const auditClass = audit === "PASS" ? "pass" : audit === "FAIL" ? "fail" : "pending";

  return (
    <div>
      <button className="back-link" onClick={onBack}>← Board</button>

      {loading && <Skeleton lines={5} height={18} />}
      {!loading && error && (
        <div className="error-line" role="alert">
          <span>Not found: {error}</span>
          <button type="button" className="btn" onClick={load}>Retry</button>
        </div>
      )}

      {!loading && !error && review && (
        <>
          <PageHeader
            title={review.role}
            subtitle={`${review.company}${review.location ? ` · ${review.location}` : ""}`}
          >
            <span className="chip">{review.status}</span>
            <span className={`badge ${auditClass}`}>{audit ?? "pending"}</span>
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleRunPipeline}
              disabled={running}
            >
              {running ? "Running…" : "Run pipeline"}
            </button>
          </PageHeader>

          {(running || runEvents.length > 0) && (
            <div className="panel">
              <h2>Pipeline run</h2>
              <RunConsole events={runEvents} running={running} />
            </div>
          )}

          <div className="review-grid">
            <div>
              <div className="panel">
                <h2>Scores</h2>
                <div className="metrics">
                  <div className="metric">
                    <div className="v">{review.match_score ?? "—"}</div>
                    <div className="l">Match</div>
                  </div>
                  <div className="metric">
                    <div className="v">
                      {review.cv_score_before ?? "—"} → {review.cv_score_after ?? "—"}
                    </div>
                    <div className="l">CV coverage</div>
                  </div>
                  {review.company_score != null && (
                    <div className="metric">
                      <div className="v">{review.company_score}</div>
                      <div className="l">Company</div>
                    </div>
                  )}
                </div>
              </div>

              <div className="panel">
                <h2>Why this role</h2>
                {review.positioning_mode && <span className="chip">{review.positioning_mode}</span>}
                <p className={review.job_summary ? "" : "muted"} style={{ marginTop: 8 }}>
                  {review.job_summary || "no summary available"}
                </p>
              </div>

              <div className="panel">
                <h2>Matches</h2>
                {review.matches.length > 0
                  ? <ul className="list-clean">{review.matches.map((m, i) => <li key={i}>{m}</li>)}</ul>
                  : <span className="muted">none listed</span>}
              </div>

              <div className="panel">
                <h2>Gaps</h2>
                {review.lacking.length > 0
                  ? <ul className="list-clean">{review.lacking.map((g, i) => <li key={i}>{g}</li>)}</ul>
                  : <span className="muted">none listed</span>}
              </div>

              <div className="panel">
                <h2>Tailored CV</h2>
                {review.artifacts.cv
                  ? <div className="md-doc"><ReactMarkdown>{review.artifacts.cv}</ReactMarkdown></div>
                  : <span className="muted">no CV drafted yet</span>}
              </div>

              <div className="panel">
                <h2>Changes (master → tailored)</h2>
                {diff ? <DiffView diff={diff} /> : <span className="muted">no diff</span>}
              </div>
            </div>

            <div className="review-side">
              <EvidencePanel claims={review.claims} />

              <div className="panel">
                <h2>Adjust CV</h2>
                <ChatDock jobId={jobId} kind="cv" onRevision={reloadDiffAndRevs} />
              </div>

              <RevisionsPanel jobId={jobId} revisions={revs} onApplied={refresh} />

              <FinalActions job={review} onChanged={refresh} />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
