import { useEffect, useState } from "react";
import { X } from "lucide-react";
import type { IntakeFilter, Suggestion } from "../types";
import type { IntakePageProps } from "../contracts";
import { api } from "../api";
import { PageHeader } from "../components/PageHeader";

type ErrorScope = "parse" | "suggest" | "create" | "discover" | null;

export function IntakePage({ onOpen }: IntakePageProps) {
  const [error, setError] = useState<string | null>(null);
  const [errorScope, setErrorScope] = useState<ErrorScope>(null);

  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => {
      setError(null);
      setErrorScope(null);
    }, 4000);
    return () => clearTimeout(t);
  }, [error]);

  // --- panel 1: parse & suggest -------------------------------------------
  const [text, setText] = useState("");
  const [filter, setFilter] = useState<IntakeFilter | null>(null);
  const [parsing, setParsing] = useState(false);
  const [suggestions, setSuggestions] = useState<Suggestion[] | null>(null);
  const [suggesting, setSuggesting] = useState(false);

  async function handleParse() {
    setError(null);
    setParsing(true);
    try {
      const parsed = await api.intakeParse(text);
      setFilter(parsed);
      setSuggestions(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setErrorScope("parse");
    } finally {
      setParsing(false);
    }
  }

  async function handleSuggest() {
    if (!filter) return;
    setError(null);
    setSuggesting(true);
    try {
      const res = await api.intakeSuggest(filter);
      setSuggestions(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setErrorScope("suggest");
    } finally {
      setSuggesting(false);
    }
  }

  // --- panel 2: add job from pasted JD ------------------------------------
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [url, setUrl] = useState("");
  const [location, setLocation] = useState("");
  const [jdText, setJdText] = useState("");
  const [creating, setCreating] = useState(false);

  async function handleCreateJob() {
    setError(null);
    setCreating(true);
    try {
      const resp = await api.createJob({ company, role, url, location, jd_text: jdText });
      onOpen(resp.job_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setErrorScope("create");
    } finally {
      setCreating(false);
    }
  }

  // --- panel 3: discovery queries ------------------------------------------
  const [mode, setMode] = useState("AI SDLC / DevTools");
  const [links, setLinks] = useState<string[] | null>(null);
  const [discovering, setDiscovering] = useState(false);

  async function handleDiscover() {
    setError(null);
    setDiscovering(true);
    try {
      const res = await api.discover(mode);
      setLinks(res.links);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setErrorScope("discover");
    } finally {
      setDiscovering(false);
    }
  }

  return (
    <div>
      <PageHeader title="Intake" subtitle="Find, paste, and track new roles" />
      <div className="panel">
        <h2>What are you looking for?</h2>
        <div className="field">
          <label htmlFor="intake-text">Describe the role you want</label>
          <textarea
            id="intake-text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="e.g. Senior backend engineer, remote, Israel, Python, no on-call"
          />
        </div>
        <div className="row-actions">
          <button className="btn btn-primary" onClick={handleParse} disabled={parsing || !text.trim()}>
            {parsing ? "Parsing…" : "Parse"}
          </button>
        </div>
        {errorScope === "parse" && error && (
          <div className="error-line" role="alert">{error}</div>
        )}

        {filter && (
          <div style={{ marginTop: 16 }}>
            <h3>Parsed filter</h3>
            <div className="chips" style={{ marginBottom: 8 }}>
              <span className="chip">title: {filter.title ?? "—"}</span>
              <span className="chip">city: {filter.city ?? "—"}</span>
              <span className="chip">country: {filter.country ?? "—"}</span>
              <span className="chip">remote: {filter.remote ?? "—"}</span>
              <span className="chip">min score: {filter.min_score ?? "—"}</span>
            </div>
            <div className="chips" style={{ marginBottom: 8 }}>
              {filter.keywords.length === 0 && <span className="muted">no keywords</span>}
              {filter.keywords.map((k) => (
                <span key={k} className="chip on">{k}</span>
              ))}
            </div>
            <div className="chips" style={{ marginBottom: 12 }}>
              {filter.dealbreakers.length === 0 && <span className="muted">no dealbreakers</span>}
              {filter.dealbreakers.map((d) => (
                <span key={d} className="chip off">{d}</span>
              ))}
            </div>
            <div className="row-actions">
              <button className="btn btn-primary" onClick={handleSuggest} disabled={!filter || suggesting}>
                {suggesting ? "Suggesting…" : "Suggest matches"}
              </button>
            </div>
            {errorScope === "suggest" && error && (
              <div className="error-line" role="alert">{error}</div>
            )}
          </div>
        )}

        {suggestions && (
          <div style={{ marginTop: 16 }}>
            <h3>Suggestions</h3>
            {suggestions.length === 0 && <div className="muted">No matches found.</div>}
            {suggestions.map((s) => (
              <div
                key={s.id}
                className="card"
                role="button"
                tabIndex={0}
                onClick={() => onOpen(s.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpen(s.id); }
                }}
              >
                <div className="card-title">{s.company} · {s.role}</div>
                <div className="card-row">
                  <span className="score">{s.match_score ?? "—"}</span>
                  <span className="chip">rank {s.rank_score}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="panel">
        <h2>Add a job from a pasted JD</h2>
        <p className="muted">No scraping — paste the JD text yourself.</p>
        <div className="field">
          <label htmlFor="intake-company">
            Company <span className="req" aria-hidden="true">*</span>
          </label>
          <input id="intake-company" type="text" required value={company} onChange={(e) => setCompany(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="intake-role">
            Role <span className="req" aria-hidden="true">*</span>
          </label>
          <input id="intake-role" type="text" required value={role} onChange={(e) => setRole(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="intake-url">URL</label>
          <input id="intake-url" type="text" value={url} onChange={(e) => setUrl(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="intake-location">Location</label>
          <input id="intake-location" type="text" value={location} onChange={(e) => setLocation(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="intake-jd-text">Job description text</label>
          <textarea id="intake-jd-text" value={jdText} onChange={(e) => setJdText(e.target.value)} />
        </div>
        <div className="row-actions">
          <button
            className="btn btn-primary"
            onClick={handleCreateJob}
            disabled={creating || !company.trim() || !role.trim()}
          >
            {creating ? "Creating…" : "Create job"}
          </button>
        </div>
        {errorScope === "create" && error && (
          <div className="error-line" role="alert">{error}</div>
        )}
      </div>

      <div className="panel">
        <h2>Discovery queries</h2>
        <div className="field">
          <label htmlFor="intake-mode">Mode</label>
          <input id="intake-mode" type="text" value={mode} onChange={(e) => setMode(e.target.value)} />
        </div>
        <div className="row-actions">
          <button className="btn btn-primary" onClick={handleDiscover} disabled={discovering || !mode.trim()}>
            {discovering ? "Building…" : "Build queries"}
          </button>
        </div>
        {errorScope === "discover" && error && (
          <div className="error-line" role="alert">{error}</div>
        )}
        <p className="muted" style={{ marginTop: 12 }}>
          Opens Google in your browser; the app never scrapes.
        </p>
        {links && (
          <ul className="list-clean">
            {links.map((l) => (
              <li key={l}>
                <a href={l} target="_blank" rel="noreferrer">{l}</a>
              </li>
            ))}
          </ul>
        )}
      </div>

      {error && (
        <div className="toast" role="status" aria-live="polite">
          {error}
          <button type="button" className="toast-close" aria-label="Dismiss notification" onClick={() => { setError(null); setErrorScope(null); }}>
            <X size={14} aria-hidden />
          </button>
        </div>
      )}
    </div>
  );
}
