#!/usr/bin/env python3
"""Render dashboard/index.html (the command center) from data/jobs.json.
No external deps, no AI calls. Single self-contained HTML file."""
import json
from datetime import date
from pathlib import Path

import discovery

ROOT = Path(__file__).resolve().parent.parent
COLUMNS = ["found","to_apply","applied","waiting","hr_contacted",
           "interview","offer","follow_up_needed","rejected","skipped"]
ACTIVE = {"applied","waiting","hr_contacted","follow_up_needed"}

PREVIEW_CHAR_CAP = 20000
PREVIEW_TRUNCATE_MARKER = "...[truncated]"


def _read_preview_text(path):
    """Read a preview file relative to ROOT. None on any missing/unreadable file."""
    try:
        if not path.exists() or not path.is_file():
            return None
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    except UnicodeDecodeError:
        return None
    if len(text) > PREVIEW_CHAR_CAP:
        text = text[:PREVIEW_CHAR_CAP] + PREVIEW_TRUNCATE_MARKER
    return text


def _resolve_pane(job, keys, conventional_rel):
    """Resolve one preview pane: try declared files[key] candidates in order,
    then fall back to the conventional jobs/<id>/<name>.md path."""
    files = job.get("files") or {}
    for key in keys:
        rel = files.get(key)
        if rel:
            text = _read_preview_text(ROOT / rel)
            if text is not None:
                return text
    return _read_preview_text(ROOT / conventional_rel)


def _read_truth_audit(job_id):
    """Read jobs/<job_id>/meta.json's truth_audit verdict, or None if the file is
    missing/unreadable or the field is absent (server.py's contract: absent means
    "not yet passed", never guessed)."""
    meta_path = ROOT / "jobs" / job_id / "meta.json"
    try:
        if not meta_path.exists():
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return meta.get("truth_audit")


def _build_truth_audit(jobs):
    """{job_id: verdict} for every job with a recorded truth_audit — a SEPARATE
    top-level payload key, never merged into jobs[] (tests assert jobs[] equals
    the raw tracker seed verbatim)."""
    verdicts = {}
    for job in jobs:
        job_id = job.get("id")
        if not job_id:
            continue
        verdict = _read_truth_audit(job_id)
        if verdict is not None:
            verdicts[job_id] = verdict
    return verdicts


def _build_previews(jobs):
    previews = {}
    for job in jobs:
        job_id = job.get("id")
        if not job_id:
            continue
        previews[job_id] = {
            "analysis": _resolve_pane(job, ["analysis"], f"jobs/{job_id}/analysis.md"),
            "cv_tailored": _resolve_pane(job, ["cv_tailored", "cv_tailored_audit"],
                                         f"jobs/{job_id}/cv_tailored.md"),
            "cover_letter": _resolve_pane(job, ["cover_letter"], f"jobs/{job_id}/cover_letter.md"),
        }
    return previews


def _build_redacted_previews(jobs):
    """Return the preview payload shape without embedding generated private artifacts."""
    previews = {}
    for job in jobs:
        job_id = job.get("id")
        if not job_id:
            continue
        previews[job_id] = {
            "analysis": None,
            "cv_tailored": None,
            "cover_letter": None,
        }
    return previews


def _load_jobs(root):
    p = root / "data" / "jobs.json"
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8").strip()
    return json.loads(text) if text else []


def build_payload(include_private: bool = False) -> dict:
    """Build the dashboard data payload.

    The generated file defaults to a redacted payload so tracked dashboard output never embeds
    profile inputs or per-job generated drafts. The loopback server can request the private
    payload and serve it from memory without writing it to dashboard/index.html.
    """
    jobs = _load_jobs(ROOT)
    today = date.today().isoformat()
    if include_private:
        previews = _build_previews(jobs)
        truth_audit = _build_truth_audit(jobs)
        cv_master = _read_preview_text(ROOT / "profile" / "cv_master.md")
        preferences = _read_preview_text(ROOT / "profile" / "preferences.yaml")
        cover_letter_voice = _read_preview_text(ROOT / "profile" / "cover_letter_voice.md")
    else:
        previews = _build_redacted_previews(jobs)
        truth_audit = {}
        cv_master = None
        preferences = None
        cover_letter_voice = None
    return {"jobs": jobs, "today": today, "columns": COLUMNS,
            "active": sorted(ACTIVE), "previews": previews,
            "truth_audit": truth_audit,
            "cv_master": cv_master, "preferences": preferences,
            "cover_letter_voice": cover_letter_voice,
            "discovery_modes": sorted(discovery.MODE_KEYWORDS),
            "discovery_geos": sorted(discovery.GEO)}


def render_html(include_private: bool = False) -> str:
    payload = json.dumps(build_payload(include_private=include_private))
    return TEMPLATE.replace("/*DATA*/null", payload)


def main():
    jobs = _load_jobs(ROOT)
    html = render_html(include_private=False)
    out = ROOT / "dashboard" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"dashboard rebuilt: {out}  ({len(jobs)} jobs)")

TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>apply-it — Pipeline Console</title>
<link rel="icon" type="image/png" href="data:image/png;base64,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">
<style>
@property --v{syntax:'<number>';inherits:true;initial-value:0}
:root{
  --font-display:"Segoe UI Variable Display","Segoe UI Variable Text",system-ui,-apple-system,"SF Pro Display",Roboto,sans-serif;
  --font-sans:"Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,Roboto,"Helvetica Neue",Arial,sans-serif;
  --font-mono:"Cascadia Code","Cascadia Mono",ui-monospace,"SF Mono",Consolas,"Roboto Mono",monospace;

  --pass:#3DDC97;--active:#C6A0FF;--attention:#F4B740;--fail:#FF6B6B;--info:#6EA0FF;
  /* text-safe ink variants — dark reuses base (>=6.5:1) */
  --pass-ink:#3DDC97;--fail-ink:#FF6B6B;--attention-ink:#F4B740;--info-ink:#6EA0FF;

  --bg:#0E1626;--surface:#14203A;--raised:#1B2C4D;--line:#2A3F66;--text:#E6ECF7;--muted:#8CA0C2;--grid:transparent;

  --text-2xs:11px;--text-xs:12px;--text-sm:13px;--text-base:14px;--text-lg:16px;--text-xl:20px;

  --rail-w:260px;--ticker-h:40px;--tabstrip-h:40px;--dock-h-collapsed:48px;--dock-h-expanded:320px;
  --z-dock:30;--z-drawer:40;--z-scrim:39;

  --radius-lg:10px;--radius-md:7px;--radius-pill:999px;
  --space-1:4px;--space-2:8px;--space-3:12px;--space-4:16px;--space-6:24px;
  --shadow-rest:0 1px 2px rgb(0 0 0/.05);
  --shadow-hover:0 6px 20px -6px color-mix(in oklch, CanvasText 25%, transparent);
}
[data-theme="light"]{
  --bg:#EEF1F6;--surface:#FFFFFF;--raised:#F5F7FB;--line:#D4DBE8;--text:#16203A;--muted:#5A6B88;--grid:#E2E7F0;
  --active:#7C3AED;
  --pass-ink:#0B7A4F;--fail-ink:#C4342F;--attention-ink:#8A5A0C;--info-ink:#1D4ED8;
}
*{box-sizing:border-box}
*{scrollbar-width:thin}
h1,h2,h3{text-wrap:balance}
:focus-visible{outline:2px solid var(--active);outline-offset:2px}
::placeholder{color:var(--muted);opacity:1}
@media (prefers-reduced-motion: reduce){
  *,*::before,*::after{animation:none!important;transition:none!important}
}
body{margin:0;font:14px/1.5 var(--font-sans);color:var(--text);
  background-color:var(--bg);
  background-image:
    repeating-linear-gradient(0deg, var(--grid) 0 1px, transparent 1px 26px),
    repeating-linear-gradient(90deg, var(--grid) 0 1px, transparent 1px 26px);
}
a{color:var(--active);text-decoration:none}
a:hover{text-decoration:underline}
.icon{width:16px;height:16px;stroke:currentColor;flex:none;vertical-align:-3px;margin-right:5px}
.iconLg{width:20px;height:20px;margin-right:0}
svg[aria-hidden="true"]:not(.icon):not(.iconLg){position:absolute;width:0;height:0;overflow:hidden}
.brandLogo{height:44px;width:auto;display:block;flex:none}

header{display:flex;align-items:center;gap:var(--space-4);padding:14px 24px;
  background:color-mix(in oklch, var(--surface) 82%, transparent);
  backdrop-filter:saturate(140%) blur(10px);-webkit-backdrop-filter:saturate(140%) blur(10px);
  border-bottom:1px solid var(--line);position:sticky;top:0;z-index:20;color:var(--active)}
header h1{font:600 16px/1.25 var(--font-display);letter-spacing:-.02em;margin:0;color:var(--text)}
header h1 .hSub{font-weight:400;color:var(--muted)}
.stats{display:flex;gap:8px;margin-left:auto;flex-wrap:wrap}
.statChip{display:inline-flex;align-items:center;gap:6px;font:600 12px/1 var(--font-mono);
  font-variant-numeric:tabular-nums;padding:6px 10px;border-radius:var(--radius-pill);
  background:var(--raised);border:1px solid var(--line);color:var(--muted)}
.statChip b{color:var(--text);font-size:13px}
.iconBtn{background:var(--raised);color:var(--text);border:1px solid var(--line);
  border-radius:var(--radius-md);width:32px;height:32px;display:inline-flex;align-items:center;
  justify-content:center;cursor:pointer;transition:transform 150ms ease-out,background 150ms ease-out}
.iconBtn .icon{margin-right:0}
.iconBtn:hover{background:var(--line)}
.iconBtn:active{transform:translateY(1px)}

.tabs{display:flex;gap:2px;padding:12px 24px 0;flex-wrap:wrap}
.tab{display:inline-flex;align-items:center;padding:8px 14px;border-radius:var(--radius-md);
  cursor:pointer;color:var(--muted);font:500 13px/1 var(--font-sans);background:none;border:1px solid transparent}
.tab:hover{color:var(--text);background:var(--raised)}
.tab.active{background:var(--surface);color:var(--text);border-color:var(--line);box-shadow:var(--shadow-rest)}
.tab.active .icon{color:var(--active)}

main{padding:20px 24px}
.view{display:none}.view.active{display:block}

.board{display:flex;gap:var(--space-3);overflow-x:auto;padding-bottom:8px}
.col{min-width:230px;background:var(--surface);border:1px solid var(--line);border-radius:var(--radius-lg);padding:10px}
.col h3{font:600 11px/1 var(--font-sans);text-transform:uppercase;letter-spacing:.05em;color:var(--muted);
  margin:6px 4px 10px;display:flex;align-items:center;justify-content:space-between}
.col h3 .n{background:var(--raised);border-radius:var(--radius-pill);padding:2px 9px;
  font-family:var(--font-mono);font-variant-numeric:tabular-nums;color:var(--text)}

.card{--i:0;background:var(--raised);border:1px solid var(--line);border-left:3px solid transparent;
  border-radius:var(--radius-md);padding:12px;margin:8px 0;font-size:13px;position:relative;
  box-shadow:var(--shadow-rest);translate:0;opacity:1;
  transition:translate 220ms ease-out calc(var(--i)*30ms),opacity 220ms ease-out calc(var(--i)*30ms),
    transform 180ms ease-out,box-shadow 180ms ease-out}
@starting-style{.card{translate:0 8px;opacity:0}}
.card:hover{transform:translateY(-2px);box-shadow:var(--shadow-hover)}
.card.state-run{border-left-color:var(--active)}
.card.state-win{border-left-color:var(--pass)}
.card.state-due{border-left-color:var(--attention)}
.card.state-rejected{border-left-color:var(--fail)}
.card.state-skipped{border-left-color:var(--muted);opacity:.7}
.cardHead{display:flex;align-items:flex-start;gap:10px}
.cardTitle{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
.cardTitle b{font:600 14px/1.3 var(--font-display);letter-spacing:-.02em;color:var(--text)}
.cardTitle small{color:var(--muted);font-size:12px}
.cardMeta{color:var(--muted);font-size:12px;margin-top:8px}
.cardMeta small{color:inherit}
.dueTag{color:var(--attention-ink);font-weight:600;display:inline-flex;align-items:center;margin-left:6px}
.emptyCol{display:flex;flex-direction:column;align-items:center;gap:6px;color:var(--muted);
  padding:26px 8px;font-size:12px;text-align:center}
.emptyCol .icon{width:20px;height:20px;margin:0;opacity:.6}

#kanbanCols{display:grid;grid-template-columns:repeat(6,minmax(190px,1fr));gap:var(--space-3);overflow-x:auto;padding-bottom:8px}
#kanbanCols .col{min-width:190px}
#kanbanCols .cardTitle b,#kanbanCols .cardTitle small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#kanbanClosed{margin-top:var(--space-4);background:var(--surface);border:1px solid var(--line);border-radius:var(--radius-lg)}
#kanbanClosed>summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:8px;padding:10px 14px;
  font:600 12px/1 var(--font-sans);text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}
#kanbanClosed>summary::-webkit-details-marker{display:none}
#kanbanClosed>summary .n{background:var(--raised);border-radius:var(--radius-pill);padding:2px 9px;
  font-family:var(--font-mono);font-variant-numeric:tabular-nums;color:var(--text);margin-left:auto}
#kanbanClosed[open]>summary{border-bottom:1px solid var(--line)}
#kanbanClosedBody{padding:10px 14px;max-height:var(--dock-h-expanded);overflow:auto}
#kanbanClosedBody .row{cursor:pointer}
.card[draggable="true"]{cursor:grab}
.card.dragging,.card.dragging:hover{opacity:.45;cursor:grabbing;box-shadow:none;transform:scale(.98);transition-delay:0ms}
.col.drag-over{background:color-mix(in oklch, var(--active) 10%, var(--surface));
  border-color:color-mix(in oklch, var(--active) 45%, transparent);
  box-shadow:inset 0 0 0 2px color-mix(in oklch, var(--active) 35%, transparent);
  transition:background-color 120ms ease-out,border-color 120ms ease-out,box-shadow 120ms ease-out}
@keyframes revertFlash{0%{box-shadow:0 0 0 3px color-mix(in oklch, var(--fail) 45%, transparent)}100%{box-shadow:var(--shadow-rest)}}
.card.revert-flash{animation:revertFlash 600ms ease-out}
@media (prefers-reduced-motion: reduce){
  .card.revert-flash{animation:none;box-shadow:0 0 0 2px color-mix(in oklch, var(--fail) 45%, transparent)}
}

.monogram{display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;
  border-radius:8px;flex:0 0 28px;font:600 13px/1 var(--font-display);
  background:color-mix(in oklch, oklch(0.72 0.14 var(--hue)) 35%, var(--surface));
  color:oklch(0.32 0.13 var(--hue))}

.ring{--v:0;--ring-color:var(--pass);width:38px;height:38px;border-radius:50%;flex:0 0 38px;
  display:grid;place-items:center;font:600 11px/1 var(--font-mono);font-variant-numeric:tabular-nums;
  color:var(--text);transition:--v 600ms ease-out;
  background:
    radial-gradient(closest-side, var(--raised) 64%, transparent 65% 100%),
    conic-gradient(var(--ring-color) calc(var(--v)*1%), color-mix(in oklch, var(--line) 70%, transparent) 0)}
.ring.pass{--ring-color:var(--pass)}
.ring.attention{--ring-color:var(--attention)}
.ring.fail{--ring-color:var(--fail)}
#pkgScoreRing:empty{display:none}

.chip{display:inline-flex;align-items:center;gap:4px;font:600 var(--text-2xs)/1.4 var(--font-sans);
  text-transform:uppercase;letter-spacing:.05em;padding:4px 10px;border-radius:var(--radius-pill);
  background:color-mix(in oklch, var(--chip-c) 14%, transparent);
  border:1px solid color-mix(in oklch, var(--chip-c) 30%, transparent)}
.chip-violet{--chip-c:var(--active);color:var(--active)}
.chip-blue{--chip-c:var(--info);color:var(--info-ink)}
.chip-amber{--chip-c:var(--attention);color:var(--attention-ink)}
.chip-mint{--chip-c:var(--pass);color:var(--pass-ink)}
.chip-coral{--chip-c:var(--fail);color:var(--fail-ink)}
.chip-gray{--chip-c:var(--muted);color:var(--muted)}

.row{background:var(--surface);border:1px solid var(--line);border-left:3px solid transparent;
  border-radius:var(--radius-lg);padding:12px 14px;margin:8px 0;display:flex;gap:14px;align-items:center}
.row .grow{flex:1;min-width:0}
.row.overdue{border-left-color:var(--fail)}
.pill{font-size:11px;padding:3px 9px;border-radius:var(--radius-pill);background:var(--raised);color:var(--muted)}
.empty{color:var(--muted);padding:30px;text-align:center}

.cmd{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:var(--space-3)}
.cmdcard{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius-lg);padding:14px}
.cmdcard h3{margin:0 0 6px;font:600 14px/1.3 var(--font-display)}
.cmdcard p{margin:0 0 10px;color:var(--muted);font-size:12px;line-height:1.5}
.copy{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
code{background:var(--bg);border:1px solid var(--line);border-radius:var(--radius-md);padding:6px 10px;
  font:12px/1.4 var(--font-mono);flex:1;overflow:auto;white-space:nowrap}
button{background:var(--active);color:var(--bg);border:0;border-radius:var(--radius-md);padding:7px 12px;
  font:600 12px/1 var(--font-sans);cursor:pointer;display:inline-flex;align-items:center;
  transition:transform 150ms ease-out,box-shadow 150ms ease-out}
button:hover{box-shadow:var(--shadow-hover)}
button:active{transform:translateY(1px)}
button:disabled{opacity:.5;cursor:default;box-shadow:none}
button .icon{color:inherit}
select,input[type="text"],input:not([type]),input[type="file"]{background:var(--raised);color:var(--text);
  border:1px solid var(--line);border-radius:var(--radius-md);padding:7px 10px;font:12px/1.3 var(--font-sans)}

.steps{display:flex;flex-direction:column;gap:8px;max-width:640px}
.step{background:var(--surface);border:1px solid var(--line);border-left:3px solid var(--muted);
  border-radius:var(--radius-md);padding:10px 12px;font-size:13px}
.step.running{border-left-color:var(--active)}
.step.done{border-left-color:var(--pass)}
.step.failed{border-left-color:var(--fail)}
.step b{font-size:13px}.step .msg{color:var(--muted);font-size:12px;margin-top:2px}
.note{color:var(--muted);font-size:12px;margin:10px 0}
.note[data-kind="success"]{color:var(--pass-ink)}
.note[data-kind="error"]{color:var(--fail-ink)}
.addStatus[data-kind="success"]{color:var(--pass-ink)}
.addStatus[data-kind="error"]{color:var(--fail-ink)}
#previewBody{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius-md);
  padding:14px;white-space:pre-wrap;word-break:break-word;max-height:70vh;overflow:auto;
  font:12px/1.5 var(--font-mono)}

.appShell{display:grid;min-height:100vh;
  grid-template-columns:var(--rail-w) 1fr;
  grid-template-rows:auto auto auto 1fr auto;
  grid-template-areas:
    "header header"
    "rail   ticker"
    "rail   tabstrip"
    "rail   main"
    "dock   dock"}
header{grid-area:header}
#profileRail{grid-area:rail;background:var(--surface);border-right:1px solid var(--line);
  padding:16px;position:sticky;top:61px;align-self:start;max-height:calc(100vh - 61px);overflow:auto}
#ticker{grid-area:ticker}
.tabs{grid-area:tabstrip}
main{grid-area:main}
#consoleDock{grid-area:dock}
.skipLink{position:absolute;left:-9999px;top:0;z-index:100;background:var(--surface);color:var(--text);
  padding:10px 16px;border-radius:0 0 var(--radius-md) 0;border:1px solid var(--line)}
.skipLink:focus{left:0}

#ticker{display:flex;align-items:center;gap:10px;padding:0 24px;min-height:var(--ticker-h);
  background:color-mix(in oklch, var(--attention) 8%, var(--surface));
  border-bottom:1px solid var(--line);font-size:var(--text-xs)}
#ticker .tickerLabel{font:600 var(--text-2xs)/1 var(--font-sans);text-transform:uppercase;
  letter-spacing:.05em;color:var(--attention-ink);flex:none}
#ticker .tickerBody{color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#ticker.empty .tickerBody{color:var(--muted)}

#consoleDock{background:var(--surface);border-top:1px solid var(--line);z-index:var(--z-dock)}
#consoleDock .dockHead{display:flex;align-items:center;gap:10px;padding:0 24px;height:var(--dock-h-collapsed);cursor:pointer}
#consoleDock .dockHead b{font:600 var(--text-sm)/1 var(--font-sans)}
#consoleDock .dockHead .note{margin:0;flex:1}
#consoleDock .dockBody{display:none;padding:0 24px 20px}
#consoleDock.open .dockBody{display:block}
#consoleDock .dockChevron{transition:transform 150ms ease-out}
#consoleDock.open .dockChevron{transform:rotate(180deg)}
#modePill.pillStub{background:color-mix(in oklch, var(--info) 16%, transparent);color:var(--info-ink)}
#modePill.pillLive{background:color-mix(in oklch, var(--attention) 16%, transparent);color:var(--attention-ink)}

.dockDivider{border:0;border-top:1px solid var(--line);margin:var(--space-4) 0}
.chatFeed{display:flex;flex-direction:column;gap:6px;max-height:200px;overflow-y:auto;
  padding:10px 12px;margin-bottom:10px;background:var(--raised);border:1px solid var(--line);
  border-radius:var(--radius-md)}
.chatLine{font-size:var(--text-sm);line-height:1.45;word-break:break-word}
.chatLine[data-kind="user"]{font:600 var(--text-sm)/1.45 var(--font-mono);color:var(--text)}
.chatLine[data-kind="user"]::before{content:"› ";color:var(--muted);font-weight:400}
.chatLine[data-kind="system"]{color:var(--muted)}
.chatLine[data-kind="system"][data-tone="success"]{color:var(--pass-ink)}
.chatLine[data-kind="error"]{color:var(--fail-ink);font-weight:600}
.chatLine[data-kind="suggestion"]{color:var(--info-ink);font-style:italic}
.chatLine[data-kind="suggestion"] .chatSuggestionFill{background:none;border:0;padding:0;
  color:var(--info-ink);text-decoration:underline;font:inherit;font-style:normal;cursor:pointer}
.chatLine[data-kind="agent-step"]{margin-left:var(--space-4);padding-left:10px;
  border-left:3px solid var(--muted);font-size:var(--text-xs);color:var(--muted)}
.chatLine[data-kind="agent-step"][data-status="running"]{border-left-color:var(--active);color:var(--text)}
.chatLine[data-kind="agent-step"][data-status="done"]{border-left-color:var(--pass);color:var(--text)}
.chatLine[data-kind="agent-step"][data-status="failed"]{border-left-color:var(--fail);color:var(--fail-ink);font-weight:600}
#chatInput:disabled,#chatSend:disabled{opacity:.6}

@media (max-width:900px){
  .appShell{grid-template-columns:1fr;
    grid-template-areas:
      "header"
      "ticker"
      "tabstrip"
      "main"
      "rail"
      "dock"}
  #profileRail{position:static;max-height:none;border-right:0;border-top:1px solid var(--line)}
}
.railTitle{font:600 12px/1 var(--font-sans);text-transform:uppercase;letter-spacing:.05em;
  color:var(--muted);margin:0 0 10px}
.railSection{margin-bottom:18px;border-bottom:1px solid var(--line);padding-bottom:16px}
.railSection:last-child{border-bottom:0}
.railLabel{font-size:12px;color:var(--muted);margin-bottom:6px;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.railPreview{background:var(--raised);border:1px solid var(--line);border-radius:var(--radius-md);padding:8px;
  white-space:pre-wrap;word-break:break-word;max-height:180px;overflow:auto;font:11px/1.5 var(--font-mono);margin:0}
.badge{display:inline-flex;align-items:center;font-size:var(--text-2xs);padding:4px 10px;border-radius:var(--radius-pill);margin-bottom:8px}
.badge.lock{background:color-mix(in oklch, var(--pass) 14%, transparent);color:var(--pass-ink);
  border:1px solid color-mix(in oklch, var(--pass) 30%, transparent)}
.gatedTag{font:600 var(--text-2xs)/1.4 var(--font-sans);text-transform:uppercase;letter-spacing:.04em;
  background:color-mix(in oklch, var(--attention) 18%, transparent);color:var(--attention-ink);
  border:1px solid color-mix(in oklch, var(--attention) 35%, transparent);border-radius:var(--radius-pill);padding:2px 8px}
#cvReplaceZone{width:100%;min-height:70px;background:var(--raised);color:var(--text);
  border:1px solid var(--line);border-radius:var(--radius-md);font:11px/1.4 var(--font-mono);padding:8px;resize:vertical}
.integration{background:var(--raised);border:1px solid var(--line);border-radius:var(--radius-md);padding:9px 10px;margin-bottom:8px}
.integration b{font-size:12px}
.integration .pill{display:block;margin-top:5px;width:fit-content}
#discoverBox{margin-top:16px}
.triageCard{background:var(--raised);border:1px solid var(--line);border-radius:var(--radius-md);padding:10px;margin:8px 0;font-size:12px}
.triageCard .query{font-family:var(--font-mono);font-size:11px;color:var(--muted);margin-bottom:6px;word-break:break-word}
.addRow{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;align-items:flex-end}
.addRow .fieldLabel{flex:1;min-width:110px}
.addRow .fieldLabel input{width:100%}
.fieldLabel{display:flex;flex-direction:column;gap:3px;font:600 var(--text-2xs)/1.4 var(--font-sans);color:var(--muted)}
.addStatus{color:var(--muted);font-size:11px}
.banner{border-radius:var(--radius-lg);padding:12px 14px;margin-bottom:16px;font-size:13px;display:flex;align-items:center}
.banner.lock{background:color-mix(in oklch, var(--pass) 10%, transparent);
  border:1px solid color-mix(in oklch, var(--pass) 30%, transparent);color:var(--pass-ink)}
.pkgGrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:var(--space-3);margin:12px 0}
.pkgGrid h3{margin:0 0 6px;font:600 13px/1.3 var(--font-display)}

.card{cursor:pointer}
.card:focus-visible{outline:2px solid var(--active);outline-offset:2px}

.scrim{position:fixed;inset:0;background:rgb(0 0 0/.5);z-index:var(--z-scrim);opacity:0;pointer-events:none;
  transition:opacity 150ms ease-out}
.scrim.open{opacity:1;pointer-events:auto}
#drawer{position:fixed;top:0;right:0;bottom:0;width:min(440px,92vw);background:var(--surface);
  border-left:1px solid var(--line);z-index:var(--z-drawer);transform:translateX(100%);
  transition:transform 200ms ease-out;display:flex;flex-direction:column;box-shadow:var(--shadow-hover)}
#drawer.open{transform:translateX(0)}
.drawerHead{display:flex;align-items:flex-start;gap:10px;padding:16px;border-bottom:1px solid var(--line)}
.drawerHead .cardTitle{flex:1;min-width:0}
.drawerStatusBar{padding:12px 16px;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:6px}
.statusMore{display:inline-block}
.statusMore summary{cursor:pointer;color:var(--muted);font-size:var(--text-xs);list-style:none}
.statusMore summary::-webkit-details-marker{display:none}
.drawerTabs{display:flex;gap:2px;padding:8px 16px 0;border-bottom:1px solid var(--line);flex-wrap:wrap}
.drawerBody{flex:1;overflow:auto;padding:16px}
.drawerPane{display:none}
.drawerPane.active{display:block}
.timelineItem{border-left:2px solid var(--line);padding:4px 0 4px 12px;margin:0 0 4px 4px;font-size:var(--text-xs);color:var(--muted)}
.timelineItem b{color:var(--text)}
</style></head><body>
<a class="skipLink" href="#mainContent">Skip to main content</a>
<svg aria-hidden="true" style="display:none">
<symbol id="i-briefcase" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/><path d="M2 13h20"/></symbol>
<symbol id="i-layers" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></symbol>
<symbol id="i-search" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></symbol>
<symbol id="i-sparkles" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/></symbol>
<symbol id="i-lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></symbol>
<symbol id="i-calendar" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></symbol>
<symbol id="i-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></symbol>
<symbol id="i-clock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 16 14"/></symbol>
<symbol id="i-external-link" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></symbol>
<symbol id="i-upload" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></symbol>
<symbol id="i-file-text" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="16" y2="17"/></symbol>
<symbol id="i-zap" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></symbol>
<symbol id="i-alert-triangle" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></symbol>
<symbol id="i-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></symbol>
<symbol id="i-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></symbol>
<symbol id="i-message" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></symbol>
<symbol id="i-x" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></symbol>
<symbol id="i-minus" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"/></symbol>
</svg>
<header>
  <img class="brandLogo" alt="apply-it" src="data:image/png;base64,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">
  <h1>apply-it <span class="hSub">— Pipeline Console</span></h1>
  <div class="stats" id="stats"></div>
  <button id="themeToggle" type="button" class="iconBtn" aria-label="toggle dark/light theme" aria-pressed="false"><svg class="icon" aria-hidden="true"><use id="themeIcon" href="#i-moon"/></svg></button>
</header>
<div class="appShell">
<div id="ticker" aria-live="polite"></div>
<aside id="profileRail">
  <h2 class="railTitle">Profile</h2>
  <div class="railSection">
    <div class="badge lock"><svg class="icon" aria-hidden="true"><use href="#i-lock"/></svg>🔒 truth-locked · source of truth</div>
    <div class="railLabel">cv_master.md</div>
    <pre id="railCvMaster" class="railPreview"></pre>
  </div>
  <div class="railSection">
    <div class="railLabel">Replace master CV <span class="gatedTag">SOURCE OF TRUTH — gated</span></div>
    <input type="file" id="cvReplaceFile" accept=".md,.txt" aria-label="upload replacement CV file">
    <textarea id="cvReplaceZone" placeholder="…or paste replacement CV markdown here, then Stage"
      aria-label="replacement CV markdown content"></textarea>
    <div class="copy">
      <button id="cvStageBtn" type="button">Stage</button>
      <button id="cvCommitBtn" type="button" disabled>Confirm commit — replace cv_master.md</button>
    </div>
    <div class="note" id="cvReplaceStatus" aria-live="polite" data-kind=""></div>
  </div>
  <div class="railSection">
    <details><summary>preferences.yaml</summary><pre id="railPrefs" class="railPreview"></pre></details>
    <details><summary>cover_letter_voice.md</summary><pre id="railVoice" class="railPreview"></pre></details>
  </div>
  <div class="railSection">
    <div class="railLabel">Integrations</div>
    <div class="integration" data-integration="gmail"><b>Gmail</b>
      <span class="pill">optional · frozen · not connected</span>
      <p class="note">resume = one auth command + Allow click</p></div>
    <div class="integration" data-integration="calendar"><b>Calendar</b>
      <span class="pill">optional · planned</span></div>
    <div class="integration" data-integration="drive"><b>Drive</b>
      <span class="pill">optional · planned</span></div>
  </div>
</aside>
<nav class="tabs" role="tablist" aria-label="dashboard views">
  <button type="button" class="tab active" id="tab-board" data-v="board" role="tab" aria-selected="true" aria-controls="board" tabindex="0"><svg class="icon" aria-hidden="true"><use href="#i-layers"/></svg>Board</button>
  <button type="button" class="tab" id="tab-kanban" data-v="kanban" role="tab" aria-selected="false" aria-controls="kanban" tabindex="-1"><svg class="icon" aria-hidden="true"><use href="#i-briefcase"/></svg>Kanban</button>
  <button type="button" class="tab" id="tab-followups" data-v="followups" role="tab" aria-selected="false" aria-controls="followups" tabindex="-1"><svg class="icon" aria-hidden="true"><use href="#i-clock"/></svg>Follow-ups</button>
  <button type="button" class="tab" id="tab-agenda" data-v="agenda" role="tab" aria-selected="false" aria-controls="agenda" tabindex="-1"><svg class="icon" aria-hidden="true"><use href="#i-calendar"/></svg>Agenda</button>
  <button type="button" class="tab" id="tab-preview" data-v="preview" role="tab" aria-selected="false" aria-controls="preview" tabindex="-1"><svg class="icon" aria-hidden="true"><use href="#i-file-text"/></svg>Preview</button>
  <button type="button" class="tab" id="tab-actions" data-v="actions" role="tab" aria-selected="false" aria-controls="actions" tabindex="-1"><svg class="icon" aria-hidden="true"><use href="#i-sparkles"/></svg>Actions &amp; Prompts</button>
</nav>
<main id="mainContent">
  <section class="view active" id="board" role="tabpanel" aria-labelledby="tab-board">
    <h2>Board</h2>
    <div class="board" id="boardCols"></div>
  </section>
  <section class="view" id="kanban" role="tabpanel" aria-labelledby="tab-kanban">
    <h2>Kanban</h2>
    <p class="note">Drag cards between columns, or open a card and use its status buttons.</p>
    <div id="kanbanCols"></div>
    <div class="note" id="kanbanNote" aria-live="polite" data-kind=""></div>
    <details id="kanbanClosed">
      <summary>Closed<span class="n" id="kanbanClosedCount">0</span></summary>
      <div id="kanbanClosedBody"></div>
    </details>
  </section>
  <section class="view" id="followups" role="tabpanel" aria-labelledby="tab-followups">
    <h2>Follow-ups</h2>
    <div id="fuList"></div>
    <p class="note">All jobs with a next action, earliest date first.</p>
    <div id="fuTable"></div>
  </section>
  <section class="view" id="agenda" role="tabpanel" aria-labelledby="tab-agenda">
    <h2>Agenda</h2>
    <div id="agendaList"></div>
  </section>
  <section class="view" id="preview" role="tabpanel" aria-labelledby="tab-preview">
    <h2>Preview</h2>
    <div class="copy">
      <select id="previewJob" aria-label="job for preview"></select>
      <select id="previewPane" aria-label="preview pane">
        <option value="cv_master">Master CV</option>
        <option value="cv_tailored">Tailored CV</option>
        <option value="analysis">Analysis</option>
        <option value="cover_letter">Cover letter</option>
      </select>
    </div>
    <section id="previewPanes"><pre id="previewBody"></pre></section>
  </section>
  <section class="view" id="actions" role="tabpanel" aria-labelledby="tab-actions">
    <h2>Actions &amp; Prompts</h2>
    <div class="cmd" id="cmds"></div>
  </section>
</main>
<div id="consoleDock">
  <div class="dockHead" id="dockToggle" role="button" tabindex="0" aria-expanded="false" aria-controls="dockBody">
    <svg class="icon" aria-hidden="true"><use href="#i-zap"/></svg>
    <b>Console</b>
    <p class="note" id="consoleSubtitle">drives the pipeline · drafts only</p>
    <span class="pill" id="modePill" hidden></span>
    <svg class="icon dockChevron" aria-hidden="true"><use href="#i-clock"/></svg>
  </div>
  <div class="dockBody" id="dockBody">
    <p class="note">Streams the apply pipeline (analyst → tailor → auditor → letter) for the
      selected job. Drafts only — nothing here submits an application; the human always submits.</p>
    <div class="copy">
      <select id="pipelineJob" aria-label="job for pipeline run"></select>
      <button id="pipelineRun" type="button"><svg class="icon" aria-hidden="true"><use href="#i-zap"/></svg>Run pipeline</button>
    </div>
    <p class="note" id="pipelineEcho"></p>
    <p class="note" id="pipelineOfflineNote" data-kind="error"></p>
    <div class="steps" id="pipelineSteps" aria-live="polite"></div>
    <div id="discoverBox">
      <p class="note">Job search: builds Google-dork query links only — nothing is fetched or
        scraped automatically. Open a link yourself, then add whatever you find to the pipeline.</p>
      <div class="copy">
        <label class="fieldLabel">Mode<select id="discoverMode" aria-label="discovery mode"></select></label>
        <label class="fieldLabel">Geography<select id="discoverGeo" aria-label="discovery geography"></select></label>
        <label class="fieldLabel">Company (optional)<input id="discoverCompany" placeholder="company (optional)"></label>
        <button id="discoverRun" type="button"><svg class="icon" aria-hidden="true"><use href="#i-search"/></svg>Build search links</button>
      </div>
      <p class="note" id="discoverOfflineNote" data-kind="error"></p>
      <div id="triageResults" aria-live="polite"></div>
    </div>
    <hr class="dockDivider" aria-hidden="true">
    <div id="chatBox">
      <p class="note">Command palette — <code>/help</code> lists all 8 commands. Unknown input never
        runs; you get a suggestion instead.</p>
      <div id="chatFeed" class="chatFeed" role="log" aria-live="polite" aria-label="chat command feed" tabindex="0"></div>
      <div class="copy">
        <label class="fieldLabel">Command<input id="chatInput" type="text" autocomplete="off"
          placeholder="/help for commands"></label>
        <button id="chatSend" type="button"><svg class="icon" aria-hidden="true"><use href="#i-message"/></svg>Send</button>
      </div>
    </div>
  </div>
</div>
</div>
<div class="scrim" id="drawerScrim"></div>
<aside id="drawer" role="dialog" aria-modal="true" aria-labelledby="drawerTitle" aria-hidden="true">
  <div class="drawerHead">
    <span id="drawerMonogram"></span>
    <div class="cardTitle"><b id="drawerTitle"></b><small id="drawerSub"></small></div>
    <span id="drawerRing"></span>
    <button type="button" class="iconBtn" id="drawerClose" aria-label="close job details"><svg class="icon" aria-hidden="true"><use href="#i-external-link"/></svg></button>
  </div>
  <div class="drawerStatusBar" id="drawerStatusBar"></div>
  <nav class="drawerTabs" role="tablist" aria-label="job detail">
    <button type="button" class="tab active" id="dtab-analysis" data-dt="analysis" role="tab" aria-selected="true" aria-controls="dpAnalysis" tabindex="0">Analysis</button>
    <button type="button" class="tab" id="dtab-timeline" data-dt="timeline" role="tab" aria-selected="false" aria-controls="dpTimeline" tabindex="-1">Timeline</button>
    <button type="button" class="tab" id="dtab-artifacts" data-dt="artifacts" role="tab" aria-selected="false" aria-controls="dpArtifacts" tabindex="-1">Artifacts</button>
    <button type="button" class="tab" id="dtab-package" data-dt="package" role="tab" aria-selected="false" aria-controls="dpPackage" tabindex="-1">Package</button>
  </nav>
  <div class="drawerBody">
    <div class="drawerPane active" id="dpAnalysis" role="tabpanel" aria-labelledby="dtab-analysis"><pre id="drawerAnalysis" class="railPreview" style="max-height:none"></pre></div>
    <div class="drawerPane" id="dpTimeline" role="tabpanel" aria-labelledby="dtab-timeline"><div id="drawerTimeline"></div></div>
    <div class="drawerPane" id="dpArtifacts" role="tabpanel" aria-labelledby="dtab-artifacts">
      <div class="pkgGrid">
        <div><h3>Tailored CV</h3><pre id="drawerCv" class="railPreview" style="max-height:none"></pre></div>
        <div><h3>Cover letter</h3><pre id="drawerCover" class="railPreview" style="max-height:none"></pre></div>
      </div>
    </div>
    <div class="drawerPane" id="dpPackage" role="tabpanel" aria-labelledby="dtab-package">
      <div class="banner lock"><svg class="icon" aria-hidden="true"><use href="#i-lock"/></svg>🔒 Drafts only — the assistant never submits.</div>
      <div class="copy">
        <span id="pkgScoreRing"></span>
        <button id="pkgExport" type="button"><svg class="icon" aria-hidden="true"><use href="#i-upload"/></svg>Export (render)</button>
        <a id="pkgOpenJob" href="#" target="_blank" rel="noopener"><svg class="icon" aria-hidden="true"><use href="#i-external-link"/></svg>Open job page to submit</a>
      </div>
      <div class="note" id="pkgExportStatus" aria-live="polite"></div>
      <div class="copy" id="pkgExportPaths"></div>
      <div class="pkgGrid">
        <div><h3>Analysis</h3><pre id="pkgAnalysis" class="railPreview" style="max-height:none"></pre></div>
        <div><h3>Tailored CV</h3><pre id="pkgCv" class="railPreview" style="max-height:none"></pre></div>
        <div><h3>Cover letter</h3><pre id="pkgCover" class="railPreview" style="max-height:none"></pre></div>
      </div>
    </div>
  </div>
</aside>
<script>
const D = /*DATA*/null;
const jobs = D.jobs, today = D.today;
const scoreClass = s => s==null?'':(s>=70?'pass':s>=50?'attention':'fail');

// deterministic company-name -> hue hash, used to tint the monogram tile. Locked to a fixed set
// of pre-verified hues (rather than any of 360) so every monogram tint keeps the same
// text/background contrast at the tile's fixed OKLCH lightness pair (0.72 bg / 0.32 text).
const MONOGRAM_HUES = [15, 45, 80, 140, 180, 220, 260, 300, 330];
function hashHue(str){
  let h = 0;
  for (let i=0;i<str.length;i++){ h = (h*31 + str.charCodeAt(i)) >>> 0; }
  return MONOGRAM_HUES[h % MONOGRAM_HUES.length];
}
function monogram(company){
  const name = (company||'').trim();
  const initial = name ? name[0].toUpperCase() : '?';
  const hue = hashHue(name || '?');
  return `<span class="monogram" style="--hue:${hue}" aria-hidden="true">${initial}</span>`;
}

// score gauge ring: conic-gradient donut, --v animated on load (see animateRings). Reduced-motion
// safe: the global prefers-reduced-motion rule disables the --v transition, so it jumps straight
// to its final value instead of sweeping.
function ring(score, extraAttrs){
  if (score == null) return '';
  const band = scoreClass(score);
  return `<div class="ring ${band}" style="--v:0" data-target="${score}" role="img" ` +
    `aria-label="match score ${score} out of 100" ${extraAttrs||''}><span>${score}</span></div>`;
}
function animateRings(root){
  const els = (root || document).querySelectorAll('.ring[data-target]:not([data-animated])');
  requestAnimationFrame(()=>requestAnimationFrame(()=>{
    els.forEach(el=>{ el.style.setProperty('--v', el.dataset.target); el.setAttribute('data-animated','1'); });
  }));
}

// status -> {chip color family, icon, label} — three independent signals per badge (color alone
// is never the only cue), per visual-review.md's 10-status badge table.
const STATUS_META = {
  found:            {chip:'violet', icon:'i-search',          label:'found'},
  to_apply:         {chip:'violet', icon:'i-file-text',       label:'to apply'},
  applied:          {chip:'blue',   icon:'i-upload',          label:'applied'},
  waiting:          {chip:'blue',   icon:'i-clock',           label:'waiting'},
  hr_contacted:     {chip:'amber',  icon:'i-message',         label:'hr contacted'},
  interview:        {chip:'mint',   icon:'i-calendar',        label:'interview'},
  offer:            {chip:'mint',   icon:'i-check',           label:'offer'},
  rejected:         {chip:'coral',  icon:'i-x',               label:'rejected'},
  follow_up_needed: {chip:'amber',  icon:'i-alert-triangle',  label:'follow up needed'},
  skipped:          {chip:'gray',   icon:'i-minus',           label:'skipped'},
};
function statusChip(status){
  const meta = STATUS_META[status] || {chip:'gray', icon:'i-minus', label:(status||'').replace(/_/g,' ')};
  return `<span class="chip chip-${meta.chip}"><svg class="icon" aria-hidden="true" ` +
    `style="width:12px;height:12px;margin-right:3px"><use href="#${meta.icon}"/></svg>${meta.label}</span>`;
}

// theme toggle: dark (default) <-> light "graph-paper" theme, persisted in localStorage.
// Fails soft if localStorage is unavailable (e.g. file:// with storage disabled).
const THEME_STORAGE_KEY = 'apply-it-theme';
const themeToggleBtn = document.getElementById('themeToggle');
const themeIconUse = document.getElementById('themeIcon');
function applyTheme(theme){
  if (theme === 'light') { document.documentElement.setAttribute('data-theme', 'light'); }
  else { document.documentElement.removeAttribute('data-theme'); }
  themeToggleBtn.setAttribute('aria-pressed', theme === 'light' ? 'true' : 'false');
  themeIconUse.setAttribute('href', theme === 'light' ? '#i-sun' : '#i-moon');
}
let storedTheme = 'dark';
try { storedTheme = localStorage.getItem(THEME_STORAGE_KEY) || 'dark'; } catch (e) { /* storage unavailable */ }
applyTheme(storedTheme);
themeToggleBtn.onclick = () => {
  const next = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
  try { localStorage.setItem(THEME_STORAGE_KEY, next); } catch (e) { /* storage unavailable */ }
  applyTheme(next);
};

// same-origin fetch helper shared by every mutating control below. Fails soft (never throws)
// so the dashboard stays usable when opened as file:// or without `py scripts/server.py` running.
const NO_SERVER_NOTE = 'requires local server: py scripts/server.py';
async function postJSON(path, body){
  try {
    const res = await fetch(path, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body || {}),
    });
    let data = null;
    try { data = await res.json(); } catch (e) { /* no JSON body */ }
    return {ok: res.ok, status: res.status, data};
  } catch (err) {
    return {ok: false, status: 0, data: null, offline: true};
  }
}

// disable + aria-busy a button for the duration of an async action, restoring its prior disabled
// state after — prevents duplicate submissions from a double-click while a postJSON() call is in
// flight. `fn` can set button.dataset.stayDisabled = '1' before returning to keep the button
// disabled afterward (e.g. a completed one-shot action like "+ add to pipeline" -> "added").
async function withBusy(button, fn){
  const wasDisabled = button.disabled;
  button.disabled = true;
  button.setAttribute('aria-busy', 'true');
  try {
    return await fn();
  } finally {
    button.removeAttribute('aria-busy');
    button.disabled = button.dataset.stayDisabled === '1' ? true : wasDisabled;
  }
}

// stats
const active = jobs.filter(j=>D.active.includes(j.status)).length;
const due = jobs.filter(j=>j.next_action_date && j.next_action_date<=today && D.active.includes(j.status));
document.getElementById('stats').innerHTML =
  `<span class="statChip"><b>${jobs.length}</b> jobs</span><span class="statChip"><b>${active}</b> active</span>`+
  `<span class="statChip"><b>${due.length}</b> due today</span>`;

// ticker: single most-due item across the embedded jobs list (earliest next_action_date wins;
// overdue counts as most-due). Read-only, no network — same in file:// and served modes.
const tickerEl = document.getElementById('ticker');
const dueCandidates = jobs.filter(j=>j.next_action_date && D.active.includes(j.status))
  .slice().sort((a,b)=>a.next_action_date.localeCompare(b.next_action_date));
if (!dueCandidates.length) {
  tickerEl.classList.add('empty');
  tickerEl.innerHTML = '<span class="tickerLabel">Next action</span><span class="tickerBody">nothing due</span>';
} else {
  const tj = dueCandidates[0];
  const overdue = tj.next_action_date < today;
  const dueLabel = tj.next_action_date === today ? 'due today' : (overdue ? `overdue since ${tj.next_action_date}` : `due ${tj.next_action_date}`);
  tickerEl.innerHTML = `<span class="tickerLabel">Next action</span><span class="tickerBody">`+
    `${monogram(tj.company)} <b>${tj.company||''}</b> · ${tj.role||''} · ${tj.next_action||'follow up'} · ${dueLabel}</span>`;
}

// console dock: collapsed by default, persistent (never fully hidden), toggled by click/Enter/Space
const dockEl = document.getElementById('consoleDock');
const dockToggleEl = document.getElementById('dockToggle');
function setDockOpen(open){
  dockEl.classList.toggle('open', open);
  dockToggleEl.setAttribute('aria-expanded', open ? 'true' : 'false');
}
dockToggleEl.addEventListener('click', () => setDockOpen(!dockEl.classList.contains('open')));
dockToggleEl.addEventListener('keydown', (ev) => {
  if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); setDockOpen(!dockEl.classList.contains('open')); }
});

// board
function cardStateClass(job, isDue){
  if (isDue) return 'state-due';
  if (job.status === 'interview' || job.status === 'offer') return 'state-win';
  if (job.status === 'rejected') return 'state-rejected';
  if (job.status === 'skipped') return 'state-skipped';
  if (D.active.includes(job.status)) return 'state-run';
  return '';
}
function renderBoard(){
  const byCol = {}; D.columns.forEach(c=>byCol[c]=[]);
  jobs.forEach(j=>{(byCol[j.status]=byCol[j.status]||[]).push(j)});
  document.getElementById('boardCols').innerHTML = D.columns.map(col=>{
    const items = byCol[col]||[];
    const cards = items.map((j,i)=>{
      const isDue = !!(j.next_action_date && j.next_action_date<=today);
      const stateClass = cardStateClass(j, isDue);
      const link = j.url?` · <a href="${j.url}" target="_blank">link</a>`:'';
      const na = j.next_action?`<br><small>↳ ${j.next_action} ${j.next_action_date||''}</small>`:'';
      // "due today" gets its own icon+ink cue, not just the card's amber left-border — the
      // border alone collides visually with the hr_contacted/follow_up_needed amber chips.
      const dueTag = isDue ? `<span class="dueTag"><svg class="icon" aria-hidden="true" ` +
        `style="width:12px;height:12px;margin-right:3px"><use href="#i-clock"/></svg>due today</span>` : '';
      const label = `Open ${j.company||'job'} — ${j.role||''} details`.trim();
      return `<div class="card ${stateClass}" style="--i:${i}" data-job="${j.id}"
          role="button" tabindex="0" aria-haspopup="dialog" aria-label="${label.replace(/"/g,'&quot;')}">
        <div class="cardHead">${monogram(j.company)}
          <div class="cardTitle"><b>${j.company||''}</b><small>${j.role||''}</small></div>
          ${ring(j.match_score)}
        </div>
        <div class="cardMeta"><small>${j.source||''}${link}</small>${na}${dueTag}${j.positioning_mode?`<span class="pill">${j.positioning_mode}${j.positioning_confidence!=null?` ${j.positioning_confidence}`:''}</span>`:''}</div>
      </div>`;
    }).join('') || `<div class="emptyCol"><svg class="icon" aria-hidden="true"><use href="#i-layers"/></svg><span>No jobs here yet</span></div>`;
    return `<div class="col"><h3>${col.replace(/_/g,' ')}<span class="n">${items.length}</span></h3>${cards}</div>`;
  }).join('');
  animateRings(document.getElementById('boardCols'));
}
renderBoard();
const boardColsEl = document.getElementById('boardCols');
boardColsEl.addEventListener('click', (ev) => {
  const card = ev.target.closest('.card[data-job]');
  if (card) openDrawer(card.dataset.job);
});
boardColsEl.addEventListener('keydown', (ev) => {
  if (ev.key !== 'Enter' && ev.key !== ' ') return;
  const card = ev.target.closest('.card[data-job]');
  if (!card) return;
  ev.preventDefault();
  openDrawer(card.dataset.job);
});

// kanban: 6 workflow columns (waiting + hr_contacted merge into "In Process") + a collapsible
// Closed rail for the 3 branch/terminal statuses. Dragging a card to another column persists the
// new status via the same /api/status endpoint the drawer's status buttons use (applyStatusChange,
// below) — optimistic update, revert-on-failure. Closed rail is drag-out only: it carries no
// data-col, so it is never wired as a drop target and the browser's native no-drop cursor applies.
const KANBAN_COLUMNS = [
  {key:'found',      label:'Found',      statuses:['found']},
  {key:'to_apply',   label:'To Apply',   statuses:['to_apply']},
  {key:'applied',    label:'Applied',    statuses:['applied']},
  {key:'in_process', label:'In Process', statuses:['waiting','hr_contacted']},
  {key:'interview',  label:'Interview',  statuses:['interview']},
  {key:'offer',      label:'Offer',      statuses:['offer']},
];
const CLOSED_STATUSES = ['rejected','skipped','follow_up_needed'];
// in_process drops land on 'waiting' (the entry state of applied -> waiting -> hr_contacted):
// hr_contacted asserts a real-world event a human should record explicitly, not infer from a drag.
const COLUMN_DROP_STATUS = {
  found:'found', to_apply:'to_apply', applied:'applied',
  in_process:'waiting', interview:'interview', offer:'offer'
};
function kanbanColumnKeyForStatus(status){
  const col = KANBAN_COLUMNS.find(c=>c.statuses.includes(status));
  return col ? col.key : null;
}
function renderKanban(){
  const byCol = {}; KANBAN_COLUMNS.forEach(c=>byCol[c.key]=[]);
  const closedItems = [];
  jobs.forEach(j=>{
    const col = KANBAN_COLUMNS.find(c=>c.statuses.includes(j.status));
    if (col) byCol[col.key].push(j);
    else if (CLOSED_STATUSES.includes(j.status)) closedItems.push(j);
  });
  document.getElementById('kanbanCols').innerHTML = KANBAN_COLUMNS.map(col=>{
    const items = byCol[col.key]||[];
    const cards = items.map((j,i)=>{
      const isDue = !!(j.next_action_date && j.next_action_date<=today);
      const stateClass = cardStateClass(j, isDue);
      const na = j.next_action?`<br><small>↳ ${j.next_action} ${j.next_action_date||''}</small>`:'';
      const dueTag = isDue ? `<span class="dueTag"><svg class="icon" aria-hidden="true" ` +
        `style="width:12px;height:12px;margin-right:3px"><use href="#i-clock"/></svg>due today</span>` : '';
      const label = `Open ${j.company||'job'} — ${j.role||''} details`.trim();
      return `<div class="card ${stateClass}" style="--i:${i}" data-job="${j.id}" data-status="${j.status}"
          draggable="true" role="button" tabindex="0" aria-haspopup="dialog"
          aria-roledescription="draggable card — open for keyboard status controls"
          aria-label="${label.replace(/"/g,'&quot;')}">
        <div class="cardHead">${monogram(j.company)}
          <div class="cardTitle"><b>${j.company||''}</b><small>${j.role||''}</small></div>
          ${ring(j.match_score)}
        </div>
        <div class="cardMeta"><small>${na}</small>${dueTag}${j.positioning_mode?`<span class="pill">${j.positioning_mode}${j.positioning_confidence!=null?` ${j.positioning_confidence}`:''}</span>`:''}</div>
      </div>`;
    }).join('') || `<div class="emptyCol"><svg class="icon" aria-hidden="true"><use href="#i-layers"/></svg><span>No jobs here yet</span></div>`;
    return `<div class="col" data-col="${col.key}"><h3>${col.label}<span class="n">${items.length}</span></h3>${cards}</div>`;
  }).join('');
  document.getElementById('kanbanClosedCount').textContent = closedItems.length;
  document.getElementById('kanbanClosedBody').innerHTML = closedItems.map(j=>{
    const label = `Open ${j.company||'job'} — ${j.role||''} details`.trim();
    return `<div class="row" data-job="${j.id}" draggable="true"
        role="button" tabindex="0" aria-haspopup="dialog" aria-label="${label.replace(/"/g,'&quot;')}">${statusChip(j.status)}
      <div class="grow">${monogram(j.company)} <b>${j.company||''}</b> — ${j.role||''}</div>
    </div>`;
  }).join('') || `<div class="empty">No closed jobs</div>`;
  animateRings(document.getElementById('kanbanCols'));
}
renderKanban();
const kanbanColsEl = document.getElementById('kanbanCols');
const kanbanClosedBodyEl = document.getElementById('kanbanClosedBody');
kanbanColsEl.addEventListener('click', (ev) => {
  const card = ev.target.closest('.card[data-job]');
  if (card) openDrawer(card.dataset.job);
});
kanbanColsEl.addEventListener('keydown', (ev) => {
  if (ev.key !== 'Enter' && ev.key !== ' ') return;
  const card = ev.target.closest('.card[data-job]');
  if (!card) return;
  ev.preventDefault();
  openDrawer(card.dataset.job);
});
kanbanClosedBodyEl.addEventListener('click', (ev) => {
  const row = ev.target.closest('.row[data-job]');
  if (row) openDrawer(row.dataset.job);
});
kanbanClosedBodyEl.addEventListener('keydown', (ev) => {
  if (ev.key !== 'Enter' && ev.key !== ' ') return;
  const row = ev.target.closest('.row[data-job]');
  if (!row) return;
  ev.preventDefault();
  openDrawer(row.dataset.job);
});

// drag-drop: module-scoped id survives the drag (dataTransfer is also set, for reliability across
// drop targets that read it directly) — cleared in dragend, which always fires after drop.
let draggedJobId = null;
function kanbanDragStart(ev){
  const el = ev.target.closest('[data-job]');
  if (!el) return;
  draggedJobId = el.dataset.job;
  try { ev.dataTransfer.setData('text/plain', draggedJobId); } catch (e) { /* not all targets support it */ }
  ev.dataTransfer.effectAllowed = 'move';
  el.classList.add('dragging');
}
function kanbanDragEnd(ev){
  const el = ev.target.closest('[data-job]');
  if (el) el.classList.remove('dragging');
  draggedJobId = null;
  kanbanColsEl.querySelectorAll('.col.drag-over').forEach(c=>c.classList.remove('drag-over'));
}
kanbanColsEl.addEventListener('dragstart', kanbanDragStart);
kanbanColsEl.addEventListener('dragend', kanbanDragEnd);
kanbanClosedBodyEl.addEventListener('dragstart', kanbanDragStart);
kanbanClosedBodyEl.addEventListener('dragend', kanbanDragEnd);
// #kanbanClosed intentionally gets no dragover/drop listener here: with no listener calling
// preventDefault() on dragover, the browser's default no-drop behavior applies natively (finding 5).
kanbanColsEl.addEventListener('dragover', (ev) => {
  const colEl = ev.target.closest('.col[data-col]');
  if (!colEl) return;
  ev.preventDefault();
  kanbanColsEl.querySelectorAll('.col.drag-over').forEach(c=>{ if (c!==colEl) c.classList.remove('drag-over'); });
  colEl.classList.add('drag-over');
});
kanbanColsEl.addEventListener('dragleave', (ev) => {
  const colEl = ev.target.closest('.col[data-col]');
  if (!colEl) return;
  if (!colEl.contains(ev.relatedTarget)) colEl.classList.remove('drag-over');
});
kanbanColsEl.addEventListener('drop', (ev) => {
  const colEl = ev.target.closest('.col[data-col]');
  if (!colEl) return;
  ev.preventDefault();
  colEl.classList.remove('drag-over');
  const jobId = draggedJobId || (ev.dataTransfer && ev.dataTransfer.getData('text/plain'));
  if (!jobId) return;
  const job = jobs.find(j=>j.id===jobId);
  if (!job) return;
  const targetCol = colEl.dataset.col;
  const sourceCol = kanbanColumnKeyForStatus(job.status);
  if (sourceCol === targetCol) return; // dropped back on its own column: no-op, no network call
  const newStatus = COLUMN_DROP_STATUS[targetCol];
  if (!newStatus) return;
  applyStatusChange(jobId, newStatus);
});

// re-renders both status-grouped views (Board's 10 raw-status columns, Kanban's 6 workflow
// columns + Closed rail) so a status change from either tab — drawer buttons or kanban drag —
// keeps both in sync.
function rerenderBoards(){
  renderBoard();
  renderKanban();
}
// explicit revert cue on the kanban card after a failed drag-drop persists and the card snaps
// back — reduced-motion sets animation:none (static box-shadow, see CSS), so 'animationend' never
// fires there; the timeout is the fallback that still clears the class in that case.
function flashRevert(jobId){
  const card = document.querySelector(`#kanbanCols .card[data-job="${jobId}"]`);
  if (!card) return;
  card.classList.add('revert-flash');
  const clear = () => card.classList.remove('revert-flash');
  card.addEventListener('animationend', clear, {once: true});
  setTimeout(clear, 650);
}

// follow-ups
const fu = document.getElementById('fuList');
if(!due.length){ fu.innerHTML='<div class="empty">Nothing due today. 🎉</div>'; }
else fu.innerHTML = due.sort((a,b)=>(a.next_action_date||'').localeCompare(b.next_action_date||''))
  .map(j=>`<div class="row">${statusChip(j.status)}
    <div class="grow">${monogram(j.company)} <b>${j.company}</b> — ${j.role}<br>
    <small style="color:var(--muted)">↳ ${j.next_action||'follow up'} · due ${j.next_action_date}</small></div>
    ${j.url?`<a href="${j.url}" target="_blank">open</a>`:''}</div>`).join('');

// agenda (F2-lite): jobs with a next_action_date, chronological ascending
const agendaJobs = jobs.filter(j=>j.next_action_date)
  .slice().sort((a,b)=>a.next_action_date.localeCompare(b.next_action_date));
const agendaEl = document.getElementById('agendaList');
if(!agendaJobs.length){ agendaEl.innerHTML = '<div class="empty">no upcoming dates</div>'; }
else agendaEl.innerHTML = agendaJobs.map(j=>{
  const isToday = j.next_action_date === today;
  const isPast = j.next_action_date < today;
  const flag = isPast ? ' <b>OVERDUE</b>' : (isToday ? ' <b>TODAY</b>' : '');
  return `<div class="row"><span class="pill">${j.next_action_date}</span>
    <div class="grow">${monogram(j.company)} <b>${j.company||''}</b> - ${j.role||''}<br>
    <small style="color:var(--muted)">${j.next_action||'follow up'}</small></div>${flag}</div>`;
}).join('');

// shared job-select option builder — reused by the Preview pane picker and the Console pipeline
// picker, and re-run (refreshJobSelects) after an optimistic triage-add so both stay in sync
// with the in-memory `jobs` array without a page reload.
function jobOptionsHTML(sep){
  return jobs.map(j=>`<option value="${j.id}">${j.company||''} ${sep} ${j.role||''}</option>`).join('')
    || '<option value="">(no jobs yet)</option>';
}
function refreshJobSelects(){
  const prevPreview = previewJobSel.value, prevPipeline = jobSelect.value;
  previewJobSel.innerHTML = jobOptionsHTML('-');
  jobSelect.innerHTML = jobOptionsHTML('—');
  if (jobs.some(j=>j.id===prevPreview)) previewJobSel.value = prevPreview;
  if (jobs.some(j=>j.id===prevPipeline)) jobSelect.value = prevPipeline;
}

// preview panes (F4): read-only, embedded payload only, no fetch/network
const previewJobSel = document.getElementById('previewJob');
previewJobSel.innerHTML = jobOptionsHTML('-');
const previewPaneSel = document.getElementById('previewPane');
const previewBody = document.getElementById('previewBody');
const PREVIEW_PLACEHOLDER = '(not generated yet)';
function renderPreview(){
  const jobId = previewJobSel.value;
  const pane = previewPaneSel.value;
  let text = null;
  if (pane === 'cv_master') {
    text = D.cv_master;
  } else if (D.previews && D.previews[jobId]) {
    text = D.previews[jobId][pane];
  }
  previewBody.textContent = text == null ? PREVIEW_PLACEHOLDER : text;
  previewBody.style.color = text == null ? 'var(--muted)' : '';
}
previewJobSel.onchange = renderPreview;
previewPaneSel.onchange = renderPreview;
renderPreview();

// profile rail: read-only previews of the embedded payload, plus the gated master-CV replace flow
document.getElementById('railCvMaster').textContent = D.cv_master == null ? PREVIEW_PLACEHOLDER : D.cv_master;
document.getElementById('railPrefs').textContent = D.preferences == null ? PREVIEW_PLACEHOLDER : D.preferences;
document.getElementById('railVoice').textContent = D.cover_letter_voice == null ? PREVIEW_PLACEHOLDER : D.cover_letter_voice;

const cvFileInput = document.getElementById('cvReplaceFile');
const cvZone = document.getElementById('cvReplaceZone');
const cvStageBtn = document.getElementById('cvStageBtn');
const cvCommitBtn = document.getElementById('cvCommitBtn');
const cvStatus = document.getElementById('cvReplaceStatus');
let cvStaged = false;
function countHeadings(text){
  return (text || '').split('\n').filter(l=>/^#{1,2}\s/.test(l)).length;
}
cvFileInput.onchange = () => {
  const file = cvFileInput.files && cvFileInput.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => { cvZone.value = String(reader.result || ''); };
  reader.readAsText(file);
};
cvStageBtn.onclick = () => withBusy(cvStageBtn, async () => {
  const content = cvZone.value;
  if (!content.trim()) { cvStatus.dataset.kind = 'error'; cvStatus.textContent = 'paste or drop CV content first'; return; }
  cvCommitBtn.disabled = true;
  cvStaged = false;
  cvStatus.dataset.kind = ''; cvStatus.textContent = 'staging…';
  const {ok, status, data, offline} = await postJSON('/api/cv-master/stage', {content});
  if (offline) { cvStatus.dataset.kind = 'error'; cvStatus.textContent = NO_SERVER_NOTE; return; }
  if (ok) {
    cvStaged = true;
    cvCommitBtn.disabled = false;
    const headings = (data && data.headings) || [];
    const currentN = countHeadings(D.cv_master);
    cvStatus.dataset.kind = 'success';
    cvStatus.textContent = `Staged. Detected sections: ${headings.join(', ') || '(none)'}. ` +
      `Replacing profile/cv_master.md (current: ${currentN} headings) with the staged version ` +
      `(${headings.length} headings). The current file will be backed up automatically before ` +
      `anything is overwritten. Review below, then confirm.`;
  } else {
    cvStatus.dataset.kind = 'error';
    cvStatus.textContent = `stage failed (${status}): ${(data && data.error) || 'unknown error'}`;
  }
});
cvCommitBtn.onclick = () => withBusy(cvCommitBtn, async () => {
  if (!cvStaged) return;
  delete cvCommitBtn.dataset.stayDisabled;
  cvStatus.dataset.kind = ''; cvStatus.textContent = 'committing…';
  const stagedContent = cvZone.value;
  const {ok, status, data, offline} = await postJSON('/api/cv-master/commit', {confirmed: true});
  if (offline) { cvStatus.dataset.kind = 'error'; cvStatus.textContent = NO_SERVER_NOTE; return; }
  if (ok) {
    const backupLine = (data && data.backup)
      ? `Committed. Backed up previous master to ${data.backup}.`
      : 'Committed. No previous master existed — nothing to back up.';
    const whenLine = (data && data.replaced_at) ? ` (${data.replaced_at})` : '';
    cvStatus.dataset.kind = 'success';
    cvStatus.textContent = backupLine + whenLine;
    cvStaged = false;
    cvCommitBtn.dataset.stayDisabled = '1';
    document.getElementById('railCvMaster').textContent = stagedContent;
  } else {
    cvStatus.dataset.kind = 'error';
    cvStatus.textContent = `commit failed (${status}): ${(data && data.error) || 'unknown error'}`;
  }
});

// follow-up table (F1): every job with a next_action or next_action_date,
// sorted by date ascending, dateless rows last
const fuAll = jobs.filter(j=>j.next_action || j.next_action_date);
const fuSorted = fuAll.slice().sort((a,b)=>{
  if(!a.next_action_date && !b.next_action_date) return 0;
  if(!a.next_action_date) return 1;
  if(!b.next_action_date) return -1;
  return a.next_action_date.localeCompare(b.next_action_date);
});
const fuTableEl = document.getElementById('fuTable');
if(!fuSorted.length){ fuTableEl.innerHTML = '<div class="empty">No follow-ups tracked.</div>'; }
else fuTableEl.innerHTML = fuSorted.map(j=>{
  const overdue = !!(j.next_action_date && j.next_action_date<today && D.active.includes(j.status));
  const datePill = j.next_action_date ? j.next_action_date : 'no date';
  return `<div class="row${overdue?' overdue':''}">${statusChip(j.status)}
    <div class="grow">${monogram(j.company)} <b>${j.company||''}</b> - ${j.role||''}<br>
    <small style="color:var(--muted)">${j.next_action||'follow up'} &middot; <span class="pill">${datePill}</span></small></div>
    ${j.url?`<a href="${j.url}" target="_blank">open</a>`:''}</div>`;
}).join('');

// actions & prompts (copy-to-clipboard command center)
const cmds = [
 ['Apply to a job','Run the full pipeline: analyze → tailor CV → audit → cover letter.',
  '/apply Acme | QA Automation Architect | https://job-url'],
 ['Update status','Move a job along the pipeline (logs history + date).',
  '/status 2026-06-29__acme__qa-automation-architect applied'],
 ['Show the board','Rebuild this dashboard and summarize each column.','/board'],
 ['What needs follow-up','List everything due today with a suggested next step.','/followups'],
 ['Analyze only','Just score fit + go/no-go without tailoring anything.',
  'Use the job-analyst subagent on jobs/<id>/jd.txt'],
 ['Re-tailor a CV','Regenerate the tailored CV, then audit it for truthfulness.',
  'Use cv-tailor then truth-auditor on jobs/<id>'],
];
document.getElementById('cmds').innerHTML = cmds.map(([t,d,c])=>
  `<div class="cmdcard"><h3>${t}</h3><p>${d}</p>
   <div class="copy"><code>${c.replace(/</g,'&lt;')}</code>
   <button type="button" onclick="navigator.clipboard.writeText(this.previousElementSibling.textContent).then(()=>{this.innerHTML='<svg class=&quot;icon&quot; aria-hidden=&quot;true&quot;><use href=&quot;#i-check&quot;/></svg>copied'})"><svg class="icon" aria-hidden="true"><use href="#i-file-text"/></svg>copy</button></div></div>`
).join('');

// console: streams /api/pipeline (GET, SSE) for a chosen job. Read-only —
// picks an existing job id and watches agent steps; no form posts anywhere.
// PIPELINE_STEP_COUNT mirrors server.py's fixed PIPELINE_AGENTS list (job-analyst, cv-tailor,
// truth-auditor, cover-letter-writer) — used only to tell a clean "all steps seen" completion
// apart from an early/dropped connection; not read from any payload.
const PIPELINE_STEP_COUNT = 4;
const jobSelect = document.getElementById('pipelineJob');
jobSelect.innerHTML = jobOptionsHTML('—');
const runBtn = document.getElementById('pipelineRun');
const stepsEl = document.getElementById('pipelineSteps');
const pipelineEchoEl = document.getElementById('pipelineEcho');
function updatePipelineEcho(){
  const job = jobs.find(j=>j.id===jobSelect.value);
  pipelineEchoEl.innerHTML = job ? `Run the pipeline for <b>${job.company||''} — ${job.role||''}</b>` : '';
}
jobSelect.addEventListener('change', updatePipelineEcho);
updatePipelineEcho();
// PIPELINE_OFFLINE_NOTE / PIPELINE_DONE_NOTE are the two terminal wordings a stream can end
// with — shared verbatim by the Console "Run pipeline" button and the chat /apply, /analyze
// commands (streamPipelineInto below) so both surfaces report identically.
const PIPELINE_DONE_NOTE = '✓ pipeline complete — see Package tab';
const PIPELINE_OFFLINE_NOTE = '⚠ connection lost / server not running — check the terminal';

// Single SSE implementation shared by the Console "Run pipeline" button and the chat /apply,
// /analyze commands: opens /api/pipeline for jobId, calls onStep(step) for every agent-step
// frame, and onFinish(complete) exactly once when the stream ends (complete = every
// PIPELINE_STEP_COUNT step was seen with no failure) or errors out. Returns the live
// EventSource so a caller can .close() it early (e.g. a second run started before this one
// finished).
function streamPipelineInto(jobId, onStep, onFinish){
  const seenSteps = new Set();
  let anyFailed = false;
  let opened = false;
  const source = new EventSource(`/api/pipeline?job_id=${encodeURIComponent(jobId)}`);
  source.onopen = () => { opened = true; };
  source.addEventListener('agent-step', (ev) => {
    opened = true;
    const step = JSON.parse(ev.data);
    seenSteps.add(step.step);
    if (step.status === 'failed') anyFailed = true;
    onStep(step);
  });
  source.onerror = () => {
    source.close();
    onFinish(opened && seenSteps.size >= PIPELINE_STEP_COUNT && !anyFailed);
  };
  return source;
}

let pipelineSource = null;
runBtn.onclick = () => {
  const jobId = jobSelect.value;
  if (!jobId) return;
  if (pipelineSource) pipelineSource.close();
  stepsEl.innerHTML = '';
  runBtn.disabled = true;
  runBtn.setAttribute('aria-busy', 'true');
  pipelineSource = streamPipelineInto(jobId, (step) => {
    const mark = step.status === 'failed' ? '✗' : '✓';
    const div = document.createElement('div');
    div.className = `step ${step.status||''}`;
    div.innerHTML = `<b>▸ ${step.agent} … ${mark}</b><div class="msg">${step.message||''}</div>`;
    stepsEl.appendChild(div);
  }, (complete) => {
    runBtn.removeAttribute('aria-busy');
    runBtn.disabled = serverOffline;
    pipelineSource = null;
    const terminal = document.createElement('div');
    terminal.className = 'note';
    terminal.dataset.kind = complete ? 'success' : 'error';
    terminal.textContent = complete ? PIPELINE_DONE_NOTE : PIPELINE_OFFLINE_NOTE;
    stepsEl.appendChild(terminal);
  });
};

// discover box: GET /api/discover builds query links only (never executes a search); each
// result renders as a triage card with a "+ add to pipeline" mini-row that POSTs /api/triage.
const discoverModeSel = document.getElementById('discoverMode');
const discoverGeoSel = document.getElementById('discoverGeo');
discoverModeSel.innerHTML = (D.discovery_modes || []).map(m=>`<option value="${m}">${m}</option>`).join('');
discoverGeoSel.innerHTML = (D.discovery_geos || []).map(g=>`<option value="${g}">${g}</option>`).join('')
  + '<option value="none">none</option>';
const discoverCompanyInput = document.getElementById('discoverCompany');
const discoverRunBtn = document.getElementById('discoverRun');
const triageResultsEl = document.getElementById('triageResults');

function renderTriageCards(data){
  const queries = data.queries || [], links = data.links || [];
  if (!queries.length) { triageResultsEl.innerHTML = '<div class="note">no queries</div>'; return; }
  triageResultsEl.innerHTML = queries.map((q, i) => `
    <div class="triageCard" data-idx="${i}">
      <div class="query">${q.replace(/</g,'&lt;')}</div>
      <a href="${links[i]}" target="_blank" rel="noopener">open search</a>
      <div class="addRow">
        <label class="fieldLabel">Company<input class="addCompany" placeholder="company"></label>
        <label class="fieldLabel">Role<input class="addRole" placeholder="role"></label>
        <label class="fieldLabel">Job URL<input class="addUrl" placeholder="job URL" value="${links[i] || ''}"></label>
        <button type="button" class="addBtn">+ add to pipeline</button>
        <span class="addStatus" aria-live="polite"></span>
      </div>
    </div>`).join('');
  triageResultsEl.querySelectorAll('.triageCard').forEach(card => {
    const addBtn = card.querySelector('.addBtn');
    addBtn.onclick = () => withBusy(addBtn, async () => {
      const company = card.querySelector('.addCompany').value.trim();
      const role = card.querySelector('.addRole').value.trim();
      const url = card.querySelector('.addUrl').value.trim();
      const statusEl = card.querySelector('.addStatus');
      if (!company || !role) { statusEl.dataset.kind = 'error'; statusEl.textContent = 'company + role required'; return; }
      statusEl.dataset.kind = ''; statusEl.textContent = 'adding…';
      const {ok, status, data: resp, offline} = await postJSON('/api/triage', {company, role, url});
      if (offline) { statusEl.dataset.kind = 'error'; statusEl.textContent = NO_SERVER_NOTE; return; }
      if (ok) {
        // optimistic: land the new job in the in-memory board immediately — no reload needed,
        // since a standalone server-side write never fires the Edit/Write dashboard-rebuild hook.
        jobs.push({
          id: resp.job_id, status: resp.status, company, role, url, source: 'discover',
        });
        renderBoard();
        refreshJobSelects();
        statusEl.dataset.kind = 'success';
        statusEl.textContent = `added as ${resp.job_id}`;
        addBtn.textContent = '✓ added';
        addBtn.dataset.stayDisabled = '1';
      } else {
        statusEl.dataset.kind = 'error';
        statusEl.textContent = `failed (${status}): ${(resp && resp.error) || 'unknown error'}`;
      }
    });
  });
}

discoverRunBtn.onclick = () => withBusy(discoverRunBtn, async () => {
  const mode = discoverModeSel.value;
  if (!mode) return;
  const geo = discoverGeoSel.value;
  const company = discoverCompanyInput.value.trim();
  const params = new URLSearchParams({mode});
  if (geo) params.set('geo', geo);
  if (company) params.set('company', company);
  triageResultsEl.innerHTML = '<div class="note">generating…</div>';
  try {
    const res = await fetch(`/api/discover?${params.toString()}`);
    const data = await res.json();
    if (!res.ok) {
      triageResultsEl.innerHTML = `<div class="note" data-kind="error">error: ${(data && data.error) || res.status}</div>`;
      return;
    }
    renderTriageCards(data);
  } catch (err) {
    triageResultsEl.innerHTML = `<div class="note" data-kind="error">${NO_SERVER_NOTE}</div>`;
  }
});

// ---- Chat dock: constrained command palette (Slice 3, Q7-locked set of exactly 8 commands) ----
// CHAT_COMMANDS is the single source of truth for the palette: the parser only ever dispatches
// when the first token is an exact key of this object — no dynamic lookup on the global object
// keyed by raw input, no eval of any kind; every non-`/help` entry's `route` is an existing server route
// (server.ROUTES / server.POST_ROUTES) — proven by tests/test_dashboard.py + the charter's
// route-target guard (tests/test_charter.py:132-146). No submit/send/mail command exists here
// or ever will (CLAUDE.md rule 2).
const CHAT_COMMANDS = {
  '/help':     {kind: 'client'},
  '/add':      {kind: 'post',   route: '/api/add'},
  '/triage':   {kind: 'post',   route: '/api/triage'},
  '/status':   {kind: 'status', route: '/api/status'},
  '/render':   {kind: 'post',   route: '/api/render'},
  '/discover': {kind: 'get',    route: '/api/discover'},
  '/apply':    {kind: 'stream', route: '/api/pipeline'},
  '/analyze':  {kind: 'stream', route: '/api/pipeline'},
};
const CHAT_HELP_LINES = [
  '/help — list all 8 commands',
  '/add Company | Role | URL — add a job directly (lands as found)',
  '/triage Company | Role | URL — land a discovered lead (lands as found)',
  '/status <job_id> <status> — move a job (terminal statuses need a confirm token)',
  '/render <job_id> — export the tailored CV to docx/pdf (needs a passed truth audit)',
  '/discover <mode> [geo] [company] — build job-search links (nothing is fetched)',
  '/apply <job_id> — run the full pipeline (analyze → tailor → audit → letter)',
  '/analyze <job_id> — run the pipeline (demo: same stub run as /apply)',
];

const chatFeedEl = document.getElementById('chatFeed');
const chatInputEl = document.getElementById('chatInput');
const chatSendEl = document.getElementById('chatSend');

function appendChatLine(kind, text, opts){
  opts = opts || {};
  const div = document.createElement('div');
  div.className = 'chatLine';
  div.dataset.kind = kind;
  if (opts.tone) div.dataset.tone = opts.tone;
  if (opts.status) div.dataset.status = opts.status;
  div.textContent = text;
  chatFeedEl.appendChild(div);
  chatFeedEl.scrollTop = chatFeedEl.scrollHeight;
  return div;
}

// nearest-command fuzzy match (plain Levenshtein edit distance over the 8 registry keys) — text
// only, never executed. Clicking the rendered suggestion only prefills + focuses the input.
function levenshtein(a, b){
  const dp = Array.from({length: a.length + 1}, (_, i) => [i, ...new Array(b.length).fill(0)]);
  for (let j = 0; j <= b.length; j++) dp[0][j] = j;
  for (let i = 1; i <= a.length; i++){
    for (let j = 1; j <= b.length; j++){
      dp[i][j] = a[i-1] === b[j-1] ? dp[i-1][j-1]
        : 1 + Math.min(dp[i-1][j], dp[i][j-1], dp[i-1][j-1]);
    }
  }
  return dp[a.length][b.length];
}
function nearestChatCommand(token){
  const keys = Object.keys(CHAT_COMMANDS);
  return keys.reduce((best, key) =>
    levenshtein(token, key) < levenshtein(token, best) ? key : best, keys[0]);
}
function suggestOnly(raw){
  const token = (raw.trim().split(/\s+/)[0] || raw).toLowerCase();
  const suggested = nearestChatCommand(token);
  const div = document.createElement('div');
  div.className = 'chatLine';
  div.dataset.kind = 'suggestion';
  div.append('Unknown command. Did you mean ');
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'chatSuggestionFill';
  btn.dataset.cmd = suggested;
  btn.textContent = suggested;
  btn.onclick = () => { chatInputEl.value = suggested + ' '; chatInputEl.focus(); };
  div.append(btn);
  div.append('? Type /help for the full list.');
  chatFeedEl.appendChild(div);
  chatFeedEl.scrollTop = chatFeedEl.scrollHeight;
}

function chatHelp(){
  appendChatLine('system', 'Commands:');
  CHAT_HELP_LINES.forEach(line => appendChatLine('system', line));
}

async function chatAdd(rest, route){
  const [company, role, url] = rest.split('|').map(s => (s || '').trim());
  if (!company || !role) { appendChatLine('error', 'usage: /add Company | Role | URL (company and role are required)'); return; }
  const {ok, status, data, offline} = await postJSON(route, {company, role, url: url || ''});
  if (offline) { appendChatLine('error', NO_SERVER_NOTE); return; }
  if (ok) {
    jobs.push({id: data.job_id, status: data.status, company, role, url: url || '', source: 'chat'});
    rerenderBoards();
    refreshJobSelects();
    appendChatLine('system', `added ${company} — ${role} as ${data.job_id} (${data.status})`, {tone: 'success'});
  } else {
    appendChatLine('error', `add failed (${status}): ${(data && data.error) || 'unknown error'}`);
  }
}

async function chatTriage(rest, route){
  const [company, role, url] = rest.split('|').map(s => (s || '').trim());
  if (!company || !role) { appendChatLine('error', 'usage: /triage Company | Role | URL (company and role are required)'); return; }
  const {ok, status, data, offline} = await postJSON(route, {company, role, url: url || '', source: 'chat'});
  if (offline) { appendChatLine('error', NO_SERVER_NOTE); return; }
  if (ok) {
    jobs.push({id: data.job_id, status: data.status, company, role, url: url || '', source: 'chat'});
    rerenderBoards();
    refreshJobSelects();
    appendChatLine('system', `triaged ${company} — ${role} as ${data.job_id} (${data.status})`, {tone: 'success'});
  } else {
    appendChatLine('error', `triage failed (${status}): ${(data && data.error) || 'unknown error'}`);
  }
}

async function chatStatus(rest){
  const [jobId, targetStatus, confirmToken] = rest.split(/\s+/).filter(Boolean);
  if (!jobId || !targetStatus) { appendChatLine('error', 'usage: /status <job_id> <status> (see /help)'); return; }
  if (!STATUS_META[targetStatus]) {
    appendChatLine('error', `unknown status ${targetStatus}. Known: ${Object.keys(STATUS_META).join(', ')}`);
    return;
  }
  if (!jobs.some(j => j.id === jobId)) { appendChatLine('error', `unknown job id ${jobId}`); return; }
  if (STATUS_TERMINAL_CONFIRM.has(targetStatus) && confirmToken !== 'confirm') {
    appendChatLine('system', `${targetStatus} is a terminal status — re-issue as: /status ${jobId} ${targetStatus} confirm`);
    return;
  }
  await applyStatusChange(jobId, targetStatus);
  const job = jobs.find(j => j.id === jobId);
  if (job && job.status === targetStatus) {
    appendChatLine('system', `moved ${jobId} to ${targetStatus}`, {tone: 'success'});
  } else {
    appendChatLine('error', `failed to move ${jobId} to ${targetStatus} — reverted`);
  }
}

async function chatRender(rest, route){
  const jobId = rest.trim();
  if (!jobId) { appendChatLine('error', 'usage: /render <job_id>'); return; }
  const {ok, status, data, offline} = await postJSON(route, {job_id: jobId});
  if (offline) { appendChatLine('error', NO_SERVER_NOTE); return; }
  if (status === 409) { appendChatLine('error', "truth audit hasn't passed — run the pipeline first"); return; }
  if (ok) {
    const paths = [data && data.docx, data && data.pdf].filter(Boolean);
    appendChatLine('system', `rendered: ${paths.join(', ')}`, {tone: 'success'});
  } else {
    appendChatLine('error', `render failed (${status}): ${(data && data.error) || 'unknown error'}`);
  }
}

async function chatDiscover(rest, route){
  const [mode, geo, ...companyParts] = rest.split(/\s+/).filter(Boolean);
  if (!mode) { appendChatLine('error', 'usage: /discover <mode> [geo] [company]'); return; }
  const params = new URLSearchParams({mode});
  if (geo) params.set('geo', geo);
  const company = companyParts.join(' ');
  if (company) params.set('company', company);
  try {
    const res = await fetch(`${route}?${params.toString()}`);
    let data = null;
    try { data = await res.json(); } catch (e) { /* no body */ }
    if (!res.ok) { appendChatLine('error', `discover failed (${res.status}): ${(data && data.error) || 'unknown error'}`); return; }
    const links = (data && data.links) || [];
    if (!links.length) { appendChatLine('system', 'no queries generated'); return; }
    links.forEach(link => appendChatLine('system', link));
  } catch (err) {
    appendChatLine('error', NO_SERVER_NOTE);
  }
}

async function chatPipeline(rest, label){
  const jobId = rest.trim();
  if (!jobId) { appendChatLine('error', `usage: /${label} <job_id>`); return; }
  if (!jobs.some(j => j.id === jobId)) { appendChatLine('error', `unknown job id ${jobId}`); return; }
  appendChatLine('system', `${label === 'apply' ? 'Running' : 'Analyzing'} pipeline for ${jobId}…`);
  await new Promise((resolve) => {
    streamPipelineInto(jobId, (step) => {
      appendChatLine('agent-step', `${step.agent} … ${step.message || ''}`, {status: step.status});
    }, (complete) => {
      if (complete) appendChatLine('system', PIPELINE_DONE_NOTE, {tone: 'success'});
      else appendChatLine('error', PIPELINE_OFFLINE_NOTE);
      resolve();
    });
  });
}

async function runChatCommand(token, entry, rest){
  switch (token) {
    case '/add': return chatAdd(rest, entry.route);
    case '/triage': return chatTriage(rest, entry.route);
    case '/status': return chatStatus(rest);
    case '/render': return chatRender(rest, entry.route);
    case '/discover': return chatDiscover(rest, entry.route);
    case '/apply': return chatPipeline(rest, 'apply');
    case '/analyze': return chatPipeline(rest, 'analyze');
  }
}

async function dispatchChat(raw){
  const trimmed = raw.trim();
  if (!trimmed) return;
  const token = trimmed.split(/\s+/)[0].toLowerCase();
  const isKnown = Object.hasOwn(CHAT_COMMANDS, token);
  if (!isKnown) { suggestOnly(trimmed); return; } // unknown command: never dispatched — suggestion only
  const entry = CHAT_COMMANDS[token];
  appendChatLine('user', trimmed);
  if (entry.kind === 'client') { chatHelp(); return; } // /help resolves synchronously, no busy state
  const rest = trimmed.slice(token.length).trim();
  chatInputEl.disabled = true;
  try {
    await withBusy(chatSendEl, () => runChatCommand(token, entry, rest));
  } finally {
    chatInputEl.disabled = false;
  }
}

function sendChat(){
  const raw = chatInputEl.value;
  if (!raw.trim()) return;
  chatInputEl.value = '';
  dispatchChat(raw);
}
chatSendEl.addEventListener('click', sendChat);
chatInputEl.addEventListener('keydown', (ev) => {
  if (ev.key === 'Enter') { ev.preventDefault(); sendChat(); }
});
// empty-feed hint as a real DOM node (not a CSS ::before) so the aria-live region announces it
appendChatLine('system', 'Type /help to see the 8 available commands.');

// detail drawer: single "focused job" surface, populated client-side from the already-embedded
// D.previews[jobId] + job.status_history — no network call, identical in file:// and served modes.
// Preview pane and Console pipeline-job pickers default to whichever job the drawer last opened.
let focusedJobId = null;
const drawerEl = document.getElementById('drawer');
const drawerScrimEl = document.getElementById('drawerScrim');
const pkgAnalysisEl = document.getElementById('pkgAnalysis');
const pkgCvEl = document.getElementById('pkgCv');
const pkgCoverEl = document.getElementById('pkgCover');
const pkgOpenJobEl = document.getElementById('pkgOpenJob');
const pkgExportStatus = document.getElementById('pkgExportStatus');
const pkgExportPathsEl = document.getElementById('pkgExportPaths');
const pkgScoreRingEl = document.getElementById('pkgScoreRing');
const pkgExportBtn = document.getElementById('pkgExport');

function truthAuditVerdict(jobId){
  return (D.truth_audit && D.truth_audit[jobId]) || null;
}

function renderDrawer(jobId){
  const job = jobs.find(j=>j.id===jobId);
  const p = (D.previews && D.previews[jobId]) || {};
  document.getElementById('drawerMonogram').innerHTML = monogram(job && job.company);
  document.getElementById('drawerTitle').textContent = job ? (job.company||'') : '';
  document.getElementById('drawerSub').textContent = job ? (job.role||'') : '';
  document.getElementById('drawerRing').innerHTML = job ? ring(job.match_score) : '';
  animateRings(document.getElementById('drawerRing'));
  document.getElementById('drawerAnalysis').textContent = p.analysis == null ? PREVIEW_PLACEHOLDER : p.analysis;
  document.getElementById('drawerCv').textContent = p.cv_tailored == null ? PREVIEW_PLACEHOLDER : p.cv_tailored;
  document.getElementById('drawerCover').textContent = p.cover_letter == null ? PREVIEW_PLACEHOLDER : p.cover_letter;
  const history = (job && job.status_history) || [];
  const timelineEl = document.getElementById('drawerTimeline');
  timelineEl.innerHTML = history.length
    ? history.map(h=>`<div class="timelineItem"><b>${(h.status||'').replace(/_/g,' ')}</b> — ${h.date||''}</div>`).join('')
    : '<div class="empty">no status history yet</div>';
  pkgAnalysisEl.textContent = p.analysis == null ? PREVIEW_PLACEHOLDER : p.analysis;
  pkgCvEl.textContent = p.cv_tailored == null ? PREVIEW_PLACEHOLDER : p.cv_tailored;
  pkgCoverEl.textContent = p.cover_letter == null ? PREVIEW_PLACEHOLDER : p.cover_letter;
  pkgScoreRingEl.innerHTML = job ? ring(job.match_score) : '';
  animateRings(pkgScoreRingEl);
  if (job && job.url) { pkgOpenJobEl.href = job.url; pkgOpenJobEl.style.display = ''; }
  else { pkgOpenJobEl.removeAttribute('href'); pkgOpenJobEl.style.display = 'none'; }
  pkgExportPathsEl.innerHTML = '';
  const passed = truthAuditVerdict(jobId) === 'PASS';
  pkgExportBtn.disabled = !passed || serverOffline;
  pkgExportStatus.dataset.kind = passed && !serverOffline ? '' : 'error';
  pkgExportStatus.textContent = serverOffline ? OFFLINE_REASON :
    (passed ? '' : "Export locked — truth audit hasn't passed yet. Run the pipeline (Console) to generate one.");
}

// per-job status changer (drawer): one prominent "Advance to <next>" forward move (per
// CLAUDE.md order) plus a "…more" disclosure for branches/backward moves. Optimistic update +
// re-render, roll back on failure. Terminal rejected/skipped require an inline confirm step.
const STATUS_FORWARD_ORDER = ['found','to_apply','applied','waiting','hr_contacted','interview','offer'];
const STATUS_TERMINAL_CONFIRM = new Set(['rejected','skipped']);
function computeNextStatus(current){
  const idx = STATUS_FORWARD_ORDER.indexOf(current);
  return (idx >= 0 && idx < STATUS_FORWARD_ORDER.length - 1) ? STATUS_FORWARD_ORDER[idx + 1] : null;
}
function statusMoreOptions(current){
  const primary = computeNextStatus(current);
  const all = [...STATUS_FORWARD_ORDER, 'rejected', 'follow_up_needed', 'skipped'];
  return all.filter(s => s !== current && s !== primary);
}
function renderDrawerStatus(jobId, confirmingStatus){
  const job = jobs.find(j=>j.id===jobId);
  const box = document.getElementById('drawerStatusBar');
  if (!job) { box.innerHTML = ''; return; }
  if (confirmingStatus) {
    box.innerHTML = `<div class="note" data-kind="error">Mark as ${confirmingStatus}? This removes it from active follow-ups.</div>
      <div class="copy">
        <button type="button" id="statusConfirmYes">Confirm</button>
        <button type="button" id="statusConfirmNo">Cancel</button>
      </div>`;
    document.getElementById('statusConfirmYes').onclick = () => applyStatusChange(jobId, confirmingStatus);
    document.getElementById('statusConfirmNo').onclick = () => renderDrawerStatus(jobId);
    return;
  }
  const next = computeNextStatus(job.status);
  const more = statusMoreOptions(job.status);
  box.innerHTML = `
    <div class="copy">
      ${statusChip(job.status)}
      ${next ? `<button type="button" class="statusBtn" data-status="${next}">Advance to ${next.replace(/_/g,' ')}</button>` : ''}
      ${more.length ? `<details class="statusMore"><summary>…more</summary>
        <div class="copy" style="margin-top:6px">
          ${more.map(s=>`<button type="button" class="statusBtn" data-status="${s}">${s.replace(/_/g,' ')}</button>`).join('')}
        </div>
      </details>` : ''}
    </div>
    <div class="note" id="drawerStatusNote" aria-live="polite" data-kind=""></div>`;
  box.querySelectorAll('.statusBtn').forEach(btn=>{
    btn.onclick = () => {
      const target = btn.dataset.status;
      if (STATUS_TERMINAL_CONFIRM.has(target)) { renderDrawerStatus(jobId, target); return; }
      withBusy(btn, () => applyStatusChange(jobId, target));
    };
  });
}
async function applyStatusChange(jobId, newStatus){
  const job = jobs.find(j=>j.id===jobId);
  if (!job) return;
  const prevStatus = job.status;
  const statusLabel = newStatus.replace(/_/g,' ');
  job.status = newStatus;
  rerenderBoards();
  renderDrawerStatus(jobId);
  const note = document.getElementById('drawerStatusNote');
  if (note) { note.dataset.kind = ''; note.textContent = 'updating…'; }
  const kanbanNote = document.getElementById('kanbanNote');
  if (kanbanNote) { kanbanNote.dataset.kind = ''; kanbanNote.textContent = 'updating…'; }
  const {ok, status, data, offline} = await postJSON('/api/status', {job_id: jobId, status: newStatus});
  if (offline || !ok) {
    job.status = prevStatus;
    rerenderBoards();
    renderDrawerStatus(jobId);
    flashRevert(jobId);
    const reason = offline ? NO_SERVER_NOTE : ((data && data.error) || 'unknown error');
    const failNote = document.getElementById('drawerStatusNote');
    if (failNote) {
      failNote.dataset.kind = 'error';
      failNote.textContent = offline ? NO_SERVER_NOTE : `failed (${status}): ${reason}`;
    }
    const kanbanFailNote = document.getElementById('kanbanNote');
    if (kanbanFailNote) {
      kanbanFailNote.dataset.kind = 'error';
      kanbanFailNote.textContent = `${job.company||'Job'} move to ${statusLabel} failed — reverted. ${reason}`;
    }
    return;
  }
  renderDrawerStatus(jobId);
  const okNote = document.getElementById('drawerStatusNote');
  if (okNote) {
    okNote.dataset.kind = 'success';
    okNote.textContent = `${job.company||'Job'} moved to ${statusLabel}`;
  }
  const kanbanOkNote = document.getElementById('kanbanNote');
  if (kanbanOkNote) {
    kanbanOkNote.dataset.kind = 'success';
    kanbanOkNote.textContent = `${job.company||'Job'} moved to ${statusLabel}`;
  }
}

function openDrawer(jobId){
  focusedJobId = jobId;
  renderDrawer(jobId);
  renderDrawerStatus(jobId);
  drawerEl.classList.add('open');
  drawerEl.setAttribute('aria-hidden', 'false');
  drawerScrimEl.classList.add('open');
  if (previewJobSel.querySelector(`option[value="${jobId}"]`)) { previewJobSel.value = jobId; renderPreview(); }
  if (jobSelect.querySelector(`option[value="${jobId}"]`)) { jobSelect.value = jobId; }
  document.getElementById('drawerClose').focus();
}
function closeDrawer(){
  drawerEl.classList.remove('open');
  drawerEl.setAttribute('aria-hidden', 'true');
  drawerScrimEl.classList.remove('open');
}
document.getElementById('drawerClose').onclick = closeDrawer;
drawerScrimEl.onclick = closeDrawer;
document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape' && drawerEl.classList.contains('open')) closeDrawer();
});
// arrow-key roving tabindex, shared by the top tab strip and the drawer's internal tabs:
// ArrowLeft/ArrowRight moves focus + activates the neighboring tab; only the active tab is
// in the Tab-key order (tabindex 0), the rest are -1.
function wireArrowKeyTabs(nav){
  if (!nav) return;
  nav.addEventListener('keydown', (ev) => {
    if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
    const tabs = Array.from(nav.querySelectorAll('.tab'));
    const idx = tabs.indexOf(document.activeElement);
    if (idx === -1) return;
    ev.preventDefault();
    const next = ev.key === 'ArrowRight' ? (idx + 1) % tabs.length : (idx - 1 + tabs.length) % tabs.length;
    tabs[next].focus();
    tabs[next].click();
  });
}
drawerEl.querySelectorAll('.drawerTabs .tab').forEach(t=>t.onclick=()=>{
  drawerEl.querySelectorAll('.drawerTabs .tab').forEach(x=>{x.classList.remove('active');x.setAttribute('aria-selected','false');x.setAttribute('tabindex','-1')});
  drawerEl.querySelectorAll('.drawerPane').forEach(x=>x.classList.remove('active'));
  t.classList.add('active'); t.setAttribute('aria-selected','true'); t.setAttribute('tabindex','0');
  document.getElementById('dp'+t.dataset.dt[0].toUpperCase()+t.dataset.dt.slice(1)).classList.add('active');
});
wireArrowKeyTabs(document.querySelector('.drawerTabs'));
pkgExportBtn.onclick = () => withBusy(pkgExportBtn, async () => {
  const jobId = focusedJobId;
  if (!jobId) return;
  pkgExportPathsEl.innerHTML = '';
  pkgExportStatus.dataset.kind = ''; pkgExportStatus.textContent = 'exporting…';
  const {ok, status, data, offline} = await postJSON('/api/render', {job_id: jobId});
  if (offline) { pkgExportStatus.dataset.kind = 'error'; pkgExportStatus.textContent = NO_SERVER_NOTE; return; }
  if (status === 409) {
    pkgExportStatus.dataset.kind = 'error';
    pkgExportStatus.textContent = "Truth audit hasn't passed — run the pipeline first.";
  } else if (ok) {
    pkgExportStatus.dataset.kind = 'success';
    pkgExportStatus.textContent = 'Exported:';
    const paths = [data && data.docx, data && data.pdf].filter(Boolean);
    pkgExportPathsEl.innerHTML = paths.map(pth =>
      `<code>${pth.replace(/</g,'&lt;')}</code>` +
      `<button type="button" onclick="navigator.clipboard.writeText(this.previousElementSibling.textContent)">` +
      `<svg class="icon" aria-hidden="true"><use href="#i-file-text"/></svg>copy</button>`
    ).join('');
  } else {
    pkgExportStatus.dataset.kind = 'error';
    pkgExportStatus.textContent = `export failed (${status}): ${(data && data.error) || 'unknown error'}`;
  }
});

// top-level tab strip (scoped to .tabs so drawer-internal tabs, which also use class="tab", are
// switched separately above)
document.querySelectorAll('.tabs .tab').forEach(t=>t.onclick=()=>{
  document.querySelectorAll('.tabs .tab').forEach(x=>{x.classList.remove('active');x.setAttribute('aria-selected','false');x.setAttribute('tabindex','-1')});
  document.querySelectorAll('.view').forEach(x=>x.classList.remove('active'));
  t.classList.add('active'); t.setAttribute('aria-selected','true'); t.setAttribute('tabindex','0');
  document.getElementById(t.dataset.v).classList.add('active');
});
wireArrowKeyTabs(document.querySelector('.tabs'));

// one-time, non-blocking capability probe: file:// (or any unreachable server) proactively
// disables every server-dependent control up front, with a visible reason, instead of letting
// each one fail silently on first click. Reachable servers get a persistent STUB/LIVE badge from
// /health's (optional) `live` field — read defensively so this degrades to "stub" if a server
// build hasn't landed that field yet.
const OFFLINE_REASON = 'Static preview — start `py scripts/server.py` to enable this.';
let serverOffline = false;
let serverLive = false;
function renderModePill(){
  const pill = document.getElementById('modePill');
  if (serverOffline) { pill.hidden = true; return; }
  pill.hidden = false;
  pill.classList.remove('pillStub', 'pillLive');
  pill.classList.add(serverLive ? 'pillLive' : 'pillStub');
  pill.textContent = serverLive ? 'LIVE — real Claude Code agent run' : 'STUB MODE — sample steps only, no AI calls';
}
function applyOfflineState(){
  document.body.toggleAttribute('data-offline', serverOffline);
  runBtn.disabled = serverOffline;
  document.getElementById('pipelineOfflineNote').textContent = serverOffline ? OFFLINE_REASON : '';
  discoverRunBtn.disabled = serverOffline;
  document.getElementById('discoverOfflineNote').textContent = serverOffline ? OFFLINE_REASON : '';
  cvStageBtn.disabled = serverOffline;
  if (serverOffline) cvCommitBtn.disabled = true;
  if (serverOffline && !cvStaged) { cvStatus.dataset.kind = 'error'; cvStatus.textContent = OFFLINE_REASON; }
  document.querySelectorAll('.addBtn').forEach(b => { if (serverOffline) b.disabled = true; });
  if (focusedJobId) renderDrawer(focusedJobId);
  renderModePill();
}
async function probeHealth(){
  try {
    const res = await fetch('/health');
    if (!res.ok) throw new Error('bad status');
    const data = await res.json();
    serverOffline = false;
    serverLive = data && data.live === true; // defensive: missing field -> stub, not a crash
  } catch (e) {
    serverOffline = true;
  }
  applyOfflineState();
}
probeHealth();
</script></body></html>"""

if __name__ == "__main__":
    main()
