#!/usr/bin/env python3
"""Export a public working tree: allowlist copy -> demo-data injection -> denylist/secret scan.

Deterministic and rerunnable, no AI calls, no network, no submission side effects. The scan is a
hard fail-safe: the tree is built in a temp staging directory first, scanned in full, and
promoted to --out ONLY when zero findings are collected. A tainted staging tree is discarded and
NEVER written to --out.

Usage:
    py scripts/export_public.py --out <dir> [--denylist path/to/export_denylist.txt] [--force]
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# --- allowlist ---------------------------------------------------------------------------------

# Top-level paths (relative to ROOT) copied verbatim into the export. Anything not listed here is
# excluded by omission — real profile/, data/, jobs/, .planning/, .codex/, .agents/ are simply
# never on this list.
INCLUDE_TOP = [
    ".claude/agents",
    ".claude/skills",
    ".claude/commands",
    ".claude/hooks",
    ".claude/settings.json",
    "scripts",
    "tests",
    "docs/adr",
    "dashboard",
    "pyproject.toml",
    ".gitignore",
]

# Names/patterns skipped wherever they occur inside a copied INCLUDE_TOP tree (matched by
# shutil.ignore_patterns against each directory's basenames, at every depth).
EXCLUDE_WITHIN = [
    "test_codex_hooks.py",
    "oracle",
    # tests/learning holds frozen artifacts of REAL truth-auditor failures (real CV fixtures,
    # cases keyed to real job ids) and harnesses coupled to the excluded oracle fixtures — it
    # cannot run in public and its fixtures are personal data. Dropped wholesale, like oracle.
    "learning",
    # top-level test files whose *only* job is to drive the excluded oracle/ and learning/
    # directories above — without their fixtures they fail (missing file / empty glob), not skip,
    # so they must be dropped alongside the directories they exercise or a standalone `pytest` run
    # on the export is red by construction (verified in S6-C fresh-clone boot check).
    "test_learning_regression.py",
    "test_positioning_memory_firewall.py",
    "__pycache__",
    "*.pyc",
    "*.egg-info",
    ".env",
    "export_denylist.txt",
    # gitignored local-only skill (large third-party font/asset data, never committed) — the
    # export ships committed content only; an untracked dir should never reach a public export
    # regardless of what it happens to contain.
    "ui-ux-pro-max",
]

# webapp/ tree ships alongside the agent product (S6). Own scoped exclude set (not the global
# EXCLUDE_WITHIN list, which is scoped to the plain-Python INCLUDE_TOP trees) so JS/TS-specific
# ignorables (node_modules, dist, .vite, tsbuildinfo) and the webapp's own default data root
# (webapp/data/) never get pulled in via an imprecise global basename exclude.
WEBAPP_ROOT = "webapp"
WEBAPP_EXCLUDE_WITHIN = [
    "node_modules",
    "dist",
    ".vite",
    "data",
    ".webapp",
    "__pycache__",
    "*.pyc",
    "*.egg-info",
    "*.tsbuildinfo",
    ".env",
]

# Demo-pack files injected at their canonical public paths (source relative to ROOT -> dest
# relative to the staged tree). Confirmed against demo/ and tests/test_demo_pack.py.
DEMO_FILE_INJECTIONS = [
    ("demo/profile/cv_master.example.md", "profile/cv_master.example.md"),
    ("demo/profile/preferences.example.yaml", "profile/preferences.example.yaml"),
    ("demo/profile/cover_letter_voice.example.md", "profile/cover_letter_voice.example.md"),
    ("demo/data/jobs.json", "data/jobs.json"),
]
# every subdirectory under demo/jobs/ is copied to jobs/<same-name>/
DEMO_JOBS_SRC = "demo/jobs"

# Public docs authored under demo/public/ (slice 6), injected+renamed to their canonical public
# root paths. Same non-fatal, scanned mechanism as DEMO_FILE_INJECTIONS: a missing source only
# warns, never fails the export; whatever lands here is still scanned by scan_tree below, same as
# every other file in the staged tree — public docs are never a trusted exception to the scan.
PUBLIC_DOC_INJECTIONS = [
    ("demo/public/README.md", "README.md"),
    ("demo/public/CLAUDE.md", "CLAUDE.md"),
    ("demo/public/LICENSE", "LICENSE"),
    ("demo/public/memory_README.md", "memory/README.md"),
]

# The webapp's own --demo flag (app/config.py data_root()) resolves `demo/` relative to REPO_ROOT
# (the export root itself) — a *directory* it expects to exist on disk, independent of the
# individual file injections above (which only cherry-pick a few canonical files out of it for the
# agent product's top-level profile//data//jobs/ paths). Ship demo/ itself, wholesale, so a
# standalone export's `--demo` boot has real sample data to point at. `.webapp` is the runtime
# sqlite dir a prior demo run leaves behind locally — never shipped.
DEMO_ROOT = "demo"
DEMO_ROOT_EXCLUDE_WITHIN = [".webapp", "__pycache__", "*.pyc"]

# Optional files copied if present, non-fatal (warning only) if not — their absence must never
# fail an otherwise-clean export. memory/README.md moved to PUBLIC_DOC_INJECTIONS above (slice 6)
# so it has exactly one writer.
OPTIONAL_INJECTIONS = [
    (".env.example", ".env.example"),
]

# --- secret / PII scan ---------------------------------------------------------------------------

# The 7 shapes from .claude/hooks/guardrails.py plus a Google API key pattern.
SECRET_PATTERNS = [
    (r"AKIA[0-9A-Z]{16}", "AWS access key id"),
    (r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "private key"),
    (r"sk-[A-Za-z0-9]{20,}", "OpenAI-style secret key"),
    (r"sk-ant-[A-Za-z0-9_\-]{20,}", "Anthropic API key"),
    (r"gh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"xox[baprs]-[A-Za-z0-9-]{10,}", "Slack token"),
    (r"(?i)(?:password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]",
     "hardcoded credential"),
    (r"AIza[0-9A-Za-z_\-]{20,}", "Google API key"),
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@(?P<domain>[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
# RFC 6761 reserves example.com/.org/.net AND the whole `.example` TLD for documentation/fiction;
# any address under them is by definition not a real person's, so it never trips the scan.
EMAIL_WHITELIST_DOMAINS = {"example.com", "example.org", "example.net"}

# Matches dashed phone shapes such as +1-555-0100 (3-digit exchange, 4-digit number, optional
# leading country code) without tripping on dates (YYYY-MM-DD) or job ids, which never have a
# 3-digit middle group.
PHONE_RE = re.compile(r"\+?\d{1,4}-(?P<exchange>\d{3})-(?P<number>\d{4})\b")
# reserved-for-fiction range (RFC-ish convention used throughout the demo pack)
WHITELISTED_PHONE_EXCHANGE = "555"


def _is_whitelisted_email(match: re.Match) -> bool:
    domain = match.group("domain").lower()
    return domain in EMAIL_WHITELIST_DOMAINS or domain == "example" or domain.endswith(".example")


def _is_whitelisted_phone(match: re.Match) -> bool:
    return match.group("exchange") == WHITELISTED_PHONE_EXCHANGE and \
        match.group("number").startswith("01")


def load_denylist(path: Path) -> list[str]:
    """Literal deny terms, one per line. '#' comments and blank lines are ignored."""
    if not path.exists():
        return []
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        terms.append(line)
    return terms


def _scan_text(text: str, deny_terms: list[str]) -> list[str]:
    """All finding reasons for one file's text (no filename attached here)."""
    findings = []
    for pattern, label in SECRET_PATTERNS:
        if re.search(pattern, text):
            findings.append(label)
    for match in EMAIL_RE.finditer(text):
        if not _is_whitelisted_email(match):
            findings.append(f"email address ({match.group(0)})")
    for match in PHONE_RE.finditer(text):
        if not _is_whitelisted_phone(match):
            findings.append(f"phone number ({match.group(0)})")
    lowered = text.lower()
    for term in deny_terms:
        if term.lower() in lowered:
            findings.append(f"denylisted term ({term!r})")
    return findings


def scan_tree(tree: Path, deny_terms: list[str]) -> list[str]:
    """Scan every text file under tree for secrets/PII/denylist hits. Binary files (decode
    failures) are skipped. Collects ALL findings — never stops at the first one."""
    findings = []
    for path in sorted(tree.rglob("*")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(tree).as_posix()
        for reason in _scan_text(text, deny_terms):
            findings.append(f"{rel}: {reason}")
    return findings


# --- build ---------------------------------------------------------------------------------------

def _is_symlink_or_unresolvable(path: Path) -> bool:
    """True for real symlinks AND for reparse points/junctions that Windows Python's
    Path.is_symlink() may not classify as a symlink but that .exists() (which follows the link)
    reports as broken. Either way it must never be followed into a public export."""
    return path.is_symlink() or not path.exists()


def _make_ignore_excluded_and_symlinks(exclude_patterns: list[str]):
    """Build a shutil.copytree ignore callback for the given exclude patterns, plus every
    symlink/junction (dangling or not). A public export must only ever contain this repo's own
    committed content — a symlink can point anywhere on the host machine (e.g. a sibling private
    repo), so it is never followed, matching 'explicit over implicit'."""
    def _ignore(directory: str, names: list[str]) -> set[str]:
        skip = set(shutil.ignore_patterns(*exclude_patterns)(directory, names))
        for name in names:
            full = Path(directory) / name
            if _is_symlink_or_unresolvable(full):
                print(f"warning: skipping symlink/unresolvable path (never followed): {full}",
                      file=sys.stderr)
                skip.add(name)
        return skip
    return _ignore


_ignore_excluded_and_symlinks = _make_ignore_excluded_and_symlinks(EXCLUDE_WITHIN)


def _copy_allowlist(src: Path, staging: Path) -> None:
    for rel in INCLUDE_TOP:
        source_path = src / rel
        if source_path.is_symlink():
            print(f"warning: skipping symlink (never followed): {source_path}", file=sys.stderr)
            continue
        if not source_path.exists():
            # covers both "genuinely absent" and "unresolvable reparse point/junction"
            print(f"warning: allowlisted path missing, skipping: {rel}", file=sys.stderr)
            continue
        dest_path = staging / rel
        if source_path.is_dir():
            shutil.copytree(source_path, dest_path, ignore=_ignore_excluded_and_symlinks)
        else:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, dest_path)


def _copy_webapp(src: Path, staging: Path) -> None:
    """Copy webapp/ (backend + frontend + dev.py + README.md) into the staged tree, scoped by
    WEBAPP_EXCLUDE_WITHIN. Absence is non-fatal (warning only), matching the INCLUDE_TOP contract
    in _copy_allowlist — a public export missing the webapp entirely should still build."""
    source_path = src / WEBAPP_ROOT
    if source_path.is_symlink():
        print(f"warning: skipping symlink (never followed): {source_path}", file=sys.stderr)
        return
    if not source_path.exists():
        print(f"warning: webapp/ missing, skipping: {WEBAPP_ROOT}", file=sys.stderr)
        return
    dest_path = staging / WEBAPP_ROOT
    ignore = _make_ignore_excluded_and_symlinks(WEBAPP_EXCLUDE_WITHIN)
    shutil.copytree(source_path, dest_path, ignore=ignore)


def _copy_demo_root(src: Path, staging: Path) -> None:
    """Ship demo/ itself (see DEMO_ROOT comment above) so the webapp's --demo flag has a real
    directory to resolve. Non-fatal if demo/ is absent, same contract as the other injections."""
    source_path = src / DEMO_ROOT
    if source_path.is_symlink():
        print(f"warning: skipping symlink (never followed): {source_path}", file=sys.stderr)
        return
    if not source_path.exists():
        print(f"warning: demo/ missing, skipping: {DEMO_ROOT}", file=sys.stderr)
        return
    dest_path = staging / DEMO_ROOT
    ignore = _make_ignore_excluded_and_symlinks(DEMO_ROOT_EXCLUDE_WITHIN)
    shutil.copytree(source_path, dest_path, ignore=ignore)


def _inject_demo_pack(src: Path, staging: Path) -> None:
    for rel_src, rel_dest in DEMO_FILE_INJECTIONS:
        source_path = src / rel_src
        if not source_path.exists():
            print(f"warning: demo injection source missing, skipping: {rel_src}", file=sys.stderr)
            continue
        dest_path = staging / rel_dest
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)

    demo_jobs_dir = src / DEMO_JOBS_SRC
    if demo_jobs_dir.is_dir():
        for job_dir in sorted(demo_jobs_dir.iterdir()):
            if job_dir.is_dir():
                shutil.copytree(job_dir, staging / "jobs" / job_dir.name)

    for rel_src, rel_dest in OPTIONAL_INJECTIONS:
        source_path = src / rel_src
        if not source_path.exists():
            print(f"note: optional file not present yet, skipping: {rel_src}", file=sys.stderr)
            continue
        dest_path = staging / rel_dest
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)


def _inject_public_docs(src: Path, staging: Path) -> None:
    """Copy the authored public docs (README/CLAUDE/LICENSE/memory-README) from demo/public/ to
    their canonical public root paths. A missing source only warns (non-fatal) — same contract as
    _inject_demo_pack's OPTIONAL_INJECTIONS — since these docs land in the staged tree BEFORE
    scan_tree runs, they are scanned like every other file, never trusted by construction."""
    for rel_src, rel_dest in PUBLIC_DOC_INJECTIONS:
        source_path = src / rel_src
        if not source_path.exists():
            print(f"warning: public doc source missing, skipping: {rel_src}", file=sys.stderr)
            continue
        dest_path = staging / rel_dest
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)


def _rebuild_dashboard(staging: Path) -> None:
    """Regenerate dashboard/index.html inside the staged tree from the injected demo
    data/jobs.json. The committed dashboard/index.html was rendered from the REAL private
    tracker (real name, contacts, employers, tracked companies), so it is overwritten here
    with a demo-only render before the scan ever sees it. Non-fatal if dashboard/ or the
    build module is absent — the demo data is still exported.

    build_dashboard resolves its own ROOT from its file location; scripts/ is this file's own
    directory and thus already on sys.path, so it imports cleanly. Its module ROOT is repointed
    at the staging tree for the duration of the render and restored afterwards."""
    if not (staging / "dashboard").is_dir():
        print("note: no dashboard/ in staged tree, skipping demo rebuild", file=sys.stderr)
        return
    import build_dashboard

    original_root = build_dashboard.ROOT
    try:
        build_dashboard.ROOT = staging
        build_dashboard.main()
    finally:
        build_dashboard.ROOT = original_root


def export(src: Path, out: Path, denylist: Path, force: bool = False) -> int:
    """Build the public tree from src into out. Returns the finding count (0 = clean).

    The tree is always assembled in a temp staging directory first; it is promoted to `out` only
    when the scan finds nothing. On any finding, each is printed to stderr and the staging
    directory is discarded — `out` is left untouched (never partially written).

    Raises FileExistsError if `out` already exists and `force` is False.
    """
    if out.exists():
        if not force:
            raise FileExistsError(f"{out} already exists (use --force to overwrite)")
        shutil.rmtree(out)

    deny_terms = load_denylist(denylist)

    with tempfile.TemporaryDirectory(prefix="apply-it-export-") as tmp:
        staging = Path(tmp) / "public"
        staging.mkdir()
        _copy_allowlist(src, staging)
        _copy_webapp(src, staging)
        _copy_demo_root(src, staging)
        _inject_demo_pack(src, staging)
        _inject_public_docs(src, staging)
        _rebuild_dashboard(staging)

        findings = scan_tree(staging, deny_terms)
        if findings:
            for finding in findings:
                print(f"FOUND: {finding}", file=sys.stderr)
            return len(findings)

        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(staging, out)

    return 0


# --- CLI -------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export a denylist/secret-scanned public working tree via allowlist copy + "
                    "demo-data injection. No AI, no network, no submission side effects.")
    parser.add_argument("--out", required=True, help="destination directory for the public tree")
    parser.add_argument(
        "--denylist", default=None,
        help="path to the literal deny-term list (default: ROOT/export_denylist.txt)")
    parser.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    args = parser.parse_args(argv)

    out = Path(args.out)
    denylist = Path(args.denylist) if args.denylist else ROOT / "export_denylist.txt"

    try:
        findings = export(ROOT, out, denylist, force=args.force)
    except FileExistsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if findings:
        print(f"export blocked: {findings} finding(s) above -- nothing written to {out}",
              file=sys.stderr)
        return 2

    print(f"public tree exported cleanly to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
