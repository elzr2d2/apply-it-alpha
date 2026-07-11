import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { FinalActionsProps } from "../contracts";
import { ConfirmModal } from "./ConfirmModal";

export function FinalActions({ job, onChanged }: FinalActionsProps) {
  const [message, setMessage] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [cancelConfirmOpen, setCancelConfirmOpen] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timerRef.current) clearTimeout(timerRef.current);
  }, []);

  const toast = (text: string) => {
    setMessage(text);
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => setMessage(null), 2500);
  };

  const handleOpenUrl = async () => {
    try {
      const { url } = await api.openUrl(job.id);
      if (url) window.open(url, "_blank");
      else toast("No URL on file");
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err));
    }
  };

  const handleSaveLater = async () => {
    try {
      const res = await api.saveLater(job.id);
      onChanged();
      toast(`Saved for later (${res.status})`);
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err));
    }
  };

  const handleCancel = async () => {
    try {
      const res = await api.cancel(job.id);
      onChanged();
      toast(`Cancelled (${res.status})`);
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err));
    }
  };

  const handleMarkSubmittedConfirmed = async () => {
    setConfirmOpen(false);
    try {
      await api.markSubmitted(job.id);
      onChanged();
      toast("Recorded as applied");
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err));
    }
  };

  const handleRender = async () => {
    try {
      const res = await api.render(job.id);
      toast(`Rendered: ${res.docx}`);
    } catch (err) {
      toast(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="panel">
      <h2>Final actions</h2>
      <p className="muted">
        apply-it never submits for you. &quot;Mark as submitted&quot; records a human-attested status
        change; you submit on the official site yourself.
      </p>
      <div className="chips" style={{ marginBottom: 12 }}>
        <span className="chip" title="Current status">{job.status}</span>
      </div>
      <div className="row-actions">
        <button type="button" className="btn" onClick={handleOpenUrl}>
          Open application page
        </button>
        <button type="button" className="btn" onClick={handleSaveLater}>
          Save for later
        </button>
        <button type="button" className="btn btn-danger" onClick={() => setCancelConfirmOpen(true)}>
          Cancel
        </button>
        <button type="button" className="btn btn-primary" onClick={() => setConfirmOpen(true)}>
          Mark as submitted
        </button>
        <button type="button" className="btn" onClick={handleRender}>
          Render CV (docx + pdf)
        </button>
      </div>
      {message && <div className="toast" role="status" aria-live="polite">{message}</div>}
      <ConfirmModal
        open={confirmOpen}
        title="Confirm you have already submitted this application yourself?"
        body="apply-it never submits for you. This only records a human-attested status change."
        confirmLabel="Yes, mark as submitted"
        cancelLabel="Cancel"
        onConfirm={handleMarkSubmittedConfirmed}
        onCancel={() => setConfirmOpen(false)}
      />
      <ConfirmModal
        open={cancelConfirmOpen}
        title="Cancel this application?"
        body="This records a status change; you are not withdrawing anything on the employer's site."
        confirmLabel="Yes, cancel"
        danger
        onConfirm={() => {
          setCancelConfirmOpen(false);
          handleCancel();
        }}
        onCancel={() => setCancelConfirmOpen(false)}
      />
    </div>
  );
}
