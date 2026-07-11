// Typed API client. All calls hit the loopback FastAPI backend via the Vite /api proxy.
import type {
  AdjustResponse, BoardJob, DiffResult, IntakeFilter, ReviewPayload, Revision, RunEvent, Suggestion,
} from "./types";

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* ignore */ }
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

const post = (p: string, body?: unknown) =>
  fetch(p, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });

export const api = {
  health: () => fetch("/api/health").then((r) => j<{ status: string; data_root: string; live: boolean }>(r)),

  listJobs: () => fetch("/api/jobs").then((r) => j<BoardJob[]>(r)),
  setStatus: (id: string, status: string, next = "", date: string | null = null) =>
    post(`/api/jobs/${id}/status`, { status, next, date }).then((r) => j<BoardJob>(r)),
  createJob: (body: { company: string; role: string; url?: string; jd_text?: string; location?: string }) =>
    post("/api/jobs", body).then((r) => j<{ job_id: string; status: string }>(r)),

  review: (id: string) => fetch(`/api/jobs/${id}/review`).then((r) => j<ReviewPayload>(r)),

  revisions: (id: string, kind = "cv") =>
    fetch(`/api/jobs/${id}/revisions?kind=${kind}`).then((r) => j<Revision[]>(r)),
  diff: (id: string, kind = "cv", from?: number, to?: number) => {
    const q = new URLSearchParams({ kind });
    if (from) q.set("from_rev", String(from));
    if (to) q.set("to_rev", String(to));
    return fetch(`/api/jobs/${id}/diff?${q}`).then((r) => j<DiffResult>(r));
  },
  adjust: (id: string, message: string, kind = "cv") =>
    post(`/api/jobs/${id}/adjust?kind=${kind}`, { message }).then((r) => j<AdjustResponse>(r)),
  applyRevision: (id: string, revId: number) =>
    post(`/api/jobs/${id}/revisions/${revId}/apply`).then((r) =>
      j<{ applied: boolean; rev_no: number; truth_audit: string }>(r)),

  intakeParse: (text: string) => post("/api/intake/parse", { text }).then((r) => j<IntakeFilter>(r)),
  intakeSuggest: (filter: IntakeFilter) =>
    post("/api/intake/suggest", { filter }).then((r) => j<Suggestion[]>(r)),
  discover: (mode: string, geo = "Israel") =>
    fetch(`/api/discover?mode=${encodeURIComponent(mode)}&geo=${encodeURIComponent(geo)}`)
      .then((r) => j<{ mode: string; queries: string[]; links: string[] }>(r)),

  profile: (which: "preferences" | "voice" | "cv-master") =>
    fetch(`/api/profile/${which}`).then((r) => j<{ content: string }>(r)),
  stageMaster: (content: string) =>
    post("/api/profile/cv-master/stage", { content }).then((r) =>
      j<{ ok: boolean; headings: string[]; diff: DiffResult }>(r)),
  commitMaster: (confirmed: boolean) =>
    post("/api/profile/cv-master/commit", { confirmed }).then((r) => j<{ ok: boolean }>(r)),

  openUrl: (id: string) => fetch(`/api/jobs/${id}/open-url`).then((r) => j<{ url: string }>(r)),
  markSubmitted: (id: string) => post(`/api/jobs/${id}/mark-submitted`).then((r) => j<{ status: string }>(r)),
  saveLater: (id: string) => post(`/api/jobs/${id}/save-later`).then((r) => j<{ status: string }>(r)),
  cancel: (id: string) => post(`/api/jobs/${id}/cancel`).then((r) => j<{ status: string }>(r)),
  render: (id: string) => post(`/api/jobs/${id}/render`).then((r) => j<{ docx: string; pdf: string }>(r)),
};

// SSE helper for pipeline stage runs (POST /api/jobs/{id}/run/{stage}, see
// webapp/backend/app/routers/chat.py + services/pipeline.py:run_stage_events). This helper only
// relays backend-streamed {step, agent, status, message} frames verbatim to `onEvent` — it never
// synthesizes CV/cover text, never asserts a verdict itself, and never writes or applies anything;
// runs only propose (truthfulness law / invariant 1).
function parseFrame(frame: string, onEvent: (e: RunEvent) => void): void {
  const line = frame.split("\n").find((l) => l.startsWith("data:"));
  if (line) onEvent(JSON.parse(line.slice(5).trim()) as RunEvent);
}

export function runStage(id: string, stage: string, onEvent: (e: RunEvent) => void): () => void {
  // POST-initiated SSE isn't EventSource-friendly; stream via fetch + reader.
  const ctrl = new AbortController();
  fetch(`/api/jobs/${id}/run/${stage}`, { method: "POST", signal: ctrl.signal })
    .then(async (res) => {
      if (!res.ok || !res.body) {
        let detail = res.statusText;
        try { detail = (await res.json()).detail ?? detail; } catch { /* ignore */ }
        onEvent({ step: 0, agent: stage, status: "failed", message: `${res.status}: ${detail}` });
        return;
      }
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const frames = buf.split("\n\n");
        buf = frames.pop() ?? "";
        for (const f of frames) parseFrame(f, onEvent);
      }
      // A final frame may not be followed by a trailing blank line before the stream closes.
      if (buf.trim()) parseFrame(buf, onEvent);
    })
    .catch((err: unknown) => {
      if (err instanceof DOMException && err.name === "AbortError") return; // intentional cleanup
      onEvent({ step: 0, agent: stage, status: "failed", message: err instanceof Error ? err.message : String(err) });
    });
  return () => ctrl.abort();
}
