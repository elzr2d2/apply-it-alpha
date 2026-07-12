import { useCallback, useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import logoBanner from "../assets/logo-banner.png";
import type { BoardJob, RunEvent } from "../types";
import type { BoardPageProps } from "../contracts";
import { COLUMN_STATUS } from "../contracts";
import { KanbanBoard } from "../components/KanbanBoard";
import { PageHeader } from "../components/PageHeader";
import { RunConsole } from "../components/RunConsole";
import { Skeleton } from "../components/Skeleton";
import { api, runStage } from "../api";
import { navigate } from "../router";

export function BoardPage({ onOpen }: BoardPageProps) {
  const [jobs, setJobs] = useState<BoardJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const prevJobsRef = useRef<BoardJob[]>([]);
  const [runJobId, setRunJobId] = useState<string | null>(null);
  const [runEvents, setRunEvents] = useState<RunEvent[]>([]);
  const [running, setRunning] = useState(false);
  const stopRunRef = useRef<(() => void) | null>(null);
  // Set for the duration of an optimistic move's server round-trip; drives the Card's syncing cue.
  const [syncingId, setSyncingId] = useState<string | null>(null);

  const load = useCallback(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api.listJobs()
      .then((data) => {
        if (cancelled) return;
        setJobs(data);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (cancelled) return;
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => load(), [load]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(t);
  }, [toast]);

  // Stop any in-flight analyze run on unmount.
  useEffect(() => () => stopRunRef.current?.(), []);

  const handleRun = useCallback((id: string) => {
    stopRunRef.current?.();
    setRunJobId(id);
    setRunEvents([]);
    setRunning(true);
    stopRunRef.current = runStage(id, "analyze", (e) => {
      setRunEvents((prev) => [...prev, e]);
      if (e.status !== "running") {
        setRunning(false);
        load(); // run/analyze only PROPOSES artifacts; reload re-reads the board as-is
      }
    });
  }, [load]);

  function handleMove(id: string, column: string) {
    const newStatus = COLUMN_STATUS[column];
    if (!newStatus) return;

    prevJobsRef.current = jobs;
    setJobs((prev) =>
      prev.map((j) => (j.id === id ? { ...j, status: newStatus, column } : j)));
    setSyncingId(id);

    api.setStatus(id, newStatus)
      .then((updated) => {
        setJobs((prev) => prev.map((j) => (j.id === id ? updated : j)));
      })
      .catch((err: unknown) => {
        setJobs(prevJobsRef.current);
        setToast(err instanceof Error ? err.message : String(err));
      })
      .finally(() => setSyncingId(null));
  }

  return (
    <div>
      <PageHeader title="Board" subtitle={`${jobs.length} job${jobs.length === 1 ? "" : "s"}`} />
      {loading && <Skeleton lines={4} height={60} />}
      {!loading && error && (
        <div className="error-line" role="alert">
          <span>{error}</span>
          <button type="button" className="btn" onClick={load}>Retry</button>
        </div>
      )}
      {!loading && !error && jobs.length === 0 && (
        <div className="empty-state">
          <img className="empty-state-banner" src={logoBanner} alt="apply-it" />
          <p>No jobs yet — paste a JD in Intake</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => navigate("/intake")}
          >
            Go to Intake
          </button>
        </div>
      )}
      {(running || (runJobId && runEvents.length > 0)) && (
        <div className="panel">
          <h2>Analyzing {jobs.find((j) => j.id === runJobId)?.role ?? runJobId}</h2>
          <RunConsole events={runEvents} running={running} />
        </div>
      )}
      {!loading && !error && jobs.length > 0 && (
        <KanbanBoard
          jobs={jobs} onOpen={onOpen} onMove={handleMove} onRun={handleRun} syncingId={syncingId}
        />
      )}
      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
          <button type="button" className="toast-close" aria-label="Dismiss notification" onClick={() => setToast(null)}>
            <X size={14} aria-hidden />
          </button>
        </div>
      )}
    </div>
  );
}
