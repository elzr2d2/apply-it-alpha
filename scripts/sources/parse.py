"""Pure parser for LinkedIn job-title snippets returned by Google Custom Search (CSE).

Google CSE surfaces a LinkedIn job page's `<title>` tag as `items[].title`, which for a live
job posting has the documented shape `{Job Title} - {Company} | LinkedIn`. This module extracts
`(title, company)` from that shape with a `parse_status` of `"ok"` when confident, or
`"needs_review"` (with best-effort partial fields, never fabricated) for anything that deviates:
missing the ` | LinkedIn` suffix, missing a ` - ` separator, a Google-truncated snippet (trailing
`"..."`), or an empty/whitespace string.

No I/O, no logging, never raises (plan risk R1 — the real CSE title shape is unverified until
`GOOGLE_CSE_KEY`/`GOOGLE_CSE_CX` land; the split/suffix rule lives in this one function so
re-tuning against a real response is a rule change, not a rewrite). Caller logs on
`parse_status == "needs_review"`; this module has no side effects.
"""
from __future__ import annotations

_SUFFIX = " | LinkedIn"
_SEPARATOR = " - "
_ELLIPSIS = "..."


def parse_linkedin_title(raw: str) -> tuple[str | None, str | None, str]:
    """Split a LinkedIn CSE title snippet into `(title, company, parse_status)`.

    `parse_status` is `"ok"` only when the ` | LinkedIn` suffix is present exactly once, the
    text before it isn't truncated (no trailing `"..."`), and the **last** ` - ` in that text
    yields a non-empty title and a non-empty company. A dashed job title (e.g.
    `"Senior Engineer - AI Platform - Acme | LinkedIn"`) keeps every dash before the final
    separator in the title, so `title="Senior Engineer - AI Platform"`, `company="Acme"`. A
    second, embedded ` | LinkedIn` earlier in the text (e.g. a company field that itself contains
    that literal string) downgrades to `"needs_review"` even though the outer shape looks clean —
    a well-formed LinkedIn title never legitimately contains its own suffix mid-string, so this
    is a signal the split isn't trustworthy, not a confident parse.

    No outer whitespace normalization is applied to `raw` before the suffix/separator check
    (only `raw.strip()` truthiness gates the empty/whitespace-only case) — the suffix is stripped
    (only the trailing occurrence) directly off `raw`, then split on `" - "`, and each resulting
    part is stripped only after the split. Normalizing the whole text's outer whitespace first
    would destroy separator information for edge cases like `" - Acme | LinkedIn"`, whose leading
    space is itself part of the `" - "` separator token: stripping it first leaves a bare
    `"- Acme"` with no recognizable separator (losing `company="Acme"`), instead of the correct
    title-less recovery.

    Anything else returns `"needs_review"` with whatever fields could be recovered from the raw
    text — missing fields are `None`, never guessed or fabricated. Never raises: an empty or
    whitespace-only `raw` returns `(None, None, "needs_review")`.
    """
    if raw is None or not raw.strip():
        return (None, None, "needs_review")

    has_suffix = raw.endswith(_SUFFIX)
    core = raw[: -len(_SUFFIX)] if has_suffix else raw
    core_check = core.strip()

    if not core_check:
        return (None, None, "needs_review")

    truncated = core_check.endswith(_ELLIPSIS)
    has_embedded_suffix = _SUFFIX in core

    if _SEPARATOR in core:
        title_part, company_part = core.rsplit(_SEPARATOR, 1)
        title = title_part.strip() or None
        company = company_part.strip() or None
    else:
        title = core_check
        company = None

    is_ok = (
        has_suffix
        and not truncated
        and not has_embedded_suffix
        and title is not None
        and company is not None
    )
    return (title, company, "ok" if is_ok else "needs_review")
