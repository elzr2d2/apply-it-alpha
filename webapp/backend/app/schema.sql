-- apply-it web app SQLite schema (ADR-0006 §4). Idempotent: safe to run on every startup.
-- Mirror tables track the file source of truth; the rest is net-new state.

CREATE TABLE IF NOT EXISTS job (
  id                     TEXT PRIMARY KEY,
  company                TEXT,
  role                   TEXT,
  location               TEXT,            -- NET-NEW field
  source                 TEXT,
  url                    TEXT,
  date_found             TEXT,
  match_score            INTEGER,
  decision               TEXT,
  status                 TEXT,
  positioning_mode       TEXT,
  positioning_confidence REAL,
  positioning_runner_up  TEXT,
  positioning_why        TEXT,
  next_action            TEXT,
  next_action_date       TEXT,
  notes                  TEXT,
  files_json             TEXT,
  status_history_json    TEXT,
  truth_audit            TEXT,            -- NET-NEW structured: PASS|FAIL|null
  cv_score_before        INTEGER,         -- NET-NEW 0-100 heuristic coverage
  cv_score_after         INTEGER,         -- NET-NEW 0-100 heuristic coverage
  company_score          INTEGER,         -- NET-NEW 0-100 when source-backed, else null
  updated_at             TEXT
);

-- artifact revisions (NET-NEW)
CREATE TABLE IF NOT EXISTS revision (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id     TEXT NOT NULL,
  kind       TEXT NOT NULL,               -- cv | cover_letter | personal_letter
  rev_no     INTEGER NOT NULL,
  content_md TEXT,
  created_at TEXT,
  origin     TEXT,                         -- pipeline | adjustment_chat | manual
  truth_audit TEXT,                        -- PASS | FAIL | pending
  applied    INTEGER DEFAULT 0,            -- 0=proposed 1=applied to file
  UNIQUE(job_id, kind, rev_no)
);

-- structured diff between two revisions (NET-NEW; difflib output)
CREATE TABLE IF NOT EXISTS diff (
  id       INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id   TEXT NOT NULL,
  kind     TEXT NOT NULL,
  from_rev INTEGER,
  to_rev   INTEGER,
  ops_json TEXT
);

-- source/evidence claims for the review page (NET-NEW)
CREATE TABLE IF NOT EXISTS claim (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id         TEXT NOT NULL,
  claim_text     TEXT,
  master_cv_lines TEXT,
  verdict        TEXT                      -- supported | unsupported
);

-- adjustment chat + intake chat transcript (NET-NEW)
CREATE TABLE IF NOT EXISTS chat_msg (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  scope        TEXT,                        -- intake | job
  job_id       TEXT,
  role         TEXT,                        -- user | assistant
  text         TEXT,
  created_at   TEXT,
  produced_rev INTEGER
);

-- parsed discovery filters from intake chat (NET-NEW)
CREATE TABLE IF NOT EXISTS intake_filter (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  title         TEXT,
  city          TEXT,
  region        TEXT,
  country       TEXT,
  remote        TEXT,
  min_score     INTEGER,
  keywords_json TEXT,
  dealbreakers_json TEXT,
  created_at    TEXT
);
