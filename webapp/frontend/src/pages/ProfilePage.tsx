import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api } from "../api";
import type { DiffResult } from "../types";
import { DiffView } from "../components/DiffView";
import { ConfirmModal } from "../components/ConfirmModal";
import { PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";

interface StagedResult {
  headings: string[];
  diff: DiffResult;
}

export function ProfilePage() {
  const [preferences, setPreferences] = useState("");
  const [voice, setVoice] = useState("");
  const [cvMaster, setCvMaster] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [draft, setDraft] = useState("");
  const [staged, setStaged] = useState(false);
  const [stagedResult, setStagedResult] = useState<StagedResult | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 4000);
  };

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [pref, v, cv] = await Promise.all([
        api.profile("preferences"),
        api.profile("voice"),
        api.profile("cv-master"),
      ]);
      setPreferences(pref.content);
      setVoice(v.content);
      setCvMaster(cv.content);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const reloadCvMaster = async () => {
    try {
      const cv = await api.profile("cv-master");
      setCvMaster(cv.content);
    } catch (e) {
      showToast(e instanceof Error ? e.message : String(e));
    }
  };

  const handleStage = async () => {
    try {
      const res = await api.stageMaster(draft);
      setStagedResult({ headings: res.headings, diff: res.diff });
      setStaged(true);
    } catch (e) {
      showToast(e instanceof Error ? e.message : String(e));
    }
  };

  const handleCommitConfirmed = async () => {
    setConfirmOpen(false);
    try {
      await api.commitMaster(true);
      showToast("Master CV updated");
      setStaged(false);
      setStagedResult(null);
      await reloadCvMaster();
    } catch (e) {
      showToast(e instanceof Error ? e.message : String(e));
    }
  };

  if (loading) {
    return (
      <div>
        <div className="panel"><Skeleton lines={4} /></div>
        <div className="panel"><Skeleton lines={3} /></div>
        <div className="panel"><Skeleton lines={6} /></div>
      </div>
    );
  }

  if (error) {
    return (
      <div>
        <div className="error-line" role="alert">
          <span>Failed to load profile: {error}</span>
          <button type="button" className="btn" onClick={loadAll}>Retry</button>
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader title="Profile" subtitle="Preferences, voice, and the human-owned master CV" />
      <div className="panel">
        <h2>Preferences</h2>
        <pre className="md">{preferences || "—"}</pre>
      </div>

      <div className="panel">
        <h2>Cover-letter voice</h2>
        <pre className="md">{voice || "—"}</pre>
      </div>

      <div className="panel">
        <h2>Master CV (read-only)</h2>
        <pre className="md">{cvMaster || "—"}</pre>
      </div>

      <div className="panel">
        <h2>Replace master CV (gated, two-step)</h2>
        <p className="muted">
          Staging validates and previews a diff; nothing is written to the master until you Commit.
        </p>
        <div className="field">
          <label htmlFor="profile-draft">Draft content</label>
          <textarea
            id="profile-draft"
            value={draft}
            onChange={(e) => {
              setDraft(e.target.value);
              setStaged(false);
              setStagedResult(null);
            }}
            placeholder="Paste the replacement CV content here…"
          />
        </div>
        <div className="row-actions">
          <button type="button" className="btn" onClick={handleStage}>
            Stage
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!staged}
            onClick={() => setConfirmOpen(true)}
          >
            Commit
          </button>
        </div>

        {stagedResult && (
          <div style={{ marginTop: 12 }}>
            <div className="chips" style={{ marginBottom: 8 }}>
              {stagedResult.headings.map((h) => (
                <span key={h} className="chip">{h}</span>
              ))}
            </div>
            <DiffView diff={stagedResult.diff} />
          </div>
        )}
      </div>

      {toast && (
        <div className="toast" role="status" aria-live="polite">
          {toast}
          <button type="button" className="toast-close" aria-label="Dismiss notification" onClick={() => setToast(null)}>
            <X size={14} aria-hidden />
          </button>
        </div>
      )}
      <ConfirmModal
        open={confirmOpen}
        title="Overwrite the master CV with the staged content?"
        body="profile/cv_master.md is human-owned; this write still goes through the server-side approval hook."
        confirmLabel="Yes, overwrite"
        cancelLabel="Cancel"
        onConfirm={handleCommitConfirmed}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
