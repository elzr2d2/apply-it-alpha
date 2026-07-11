"""Lazy Anthropic SDK wrapper (A2 seam; wired into `pipeline._api_run`'s generation stages in A4).

TEXT-ONLY, no tools / function-calling, ever. That is not just a style choice: it keeps the
truthfulness and no-autosubmit invariants structurally impossible for this call to violate — a
text-only response cannot invoke a tool, drive a browser, or send mail on its own.

`anthropic` is imported INSIDE `complete()`, never at module top level, so this module always
imports cleanly even when the `anthropic` package is not installed (e.g. mock-mode CI).
"""
from __future__ import annotations

import os
import time
from typing import Callable

from .. import config

DEFAULT_MAX_TOKENS = 1024


class AiError(RuntimeError):
    """Raised when an Anthropic call cannot be completed (missing key, refusal, ...)."""


_CLIENT = None
_CLIENT_KEY: str | None = None


def _reset_client_cache() -> None:
    """Drop the cached client (tests only, or an explicit forced reconnect)."""
    global _CLIENT, _CLIENT_KEY
    _CLIENT, _CLIENT_KEY = None, None


def _get_client(api_key: str):
    """One cached client per api key: reuses the httpx connection pool across the up-to-4 calls
    of a full run instead of a fresh TLS handshake per call. Import stays lazy (mock-mode CI has
    no anthropic installed). Timeout is explicit (APPLYIT_AI_TIMEOUT_S, default 180s)."""
    global _CLIENT, _CLIENT_KEY
    import anthropic  # lazy: keeps this module import-clean without the SDK installed

    if _CLIENT is None or _CLIENT_KEY != api_key:
        timeout = float(os.environ.get("APPLYIT_AI_TIMEOUT_S", "180"))
        _CLIENT = anthropic.Anthropic(api_key=api_key, timeout=timeout)
        _CLIENT_KEY = api_key
    return _CLIENT


def complete(
    prompt: str,
    *,
    system: str | list[dict] | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    usage_sink: Callable[[dict], None] | None = None,
    model: str | None = None,
) -> str:
    """Send one text-only prompt to the configured Anthropic model and return its text.

    `system` may be a plain string, or a list of structured system blocks (each a dict with at
    least `type`/`text`, optionally `cache_control`) -- a list is passed through verbatim as
    structured system blocks (used for `cache_control` prompt caching); this seam stays
    text-only either way.

    `model`, if given, overrides `config.anthropic_model()` for this call only -- used for
    per-stage routing (e.g. a cheaper model for the truth-audit classifier).

    Never passes `tools=`. Raises `AiError` if no API key is configured, if the model refuses
    the request (`stop_reason == "refusal"`), if the output was truncated by the token limit
    (`stop_reason == "max_tokens"` -- a partial draft must never flow onward as if complete), or
    if the underlying Anthropic SDK call itself raises (auth, not-found, connection, rate-limit,
    ...) -- every such SDK exception is caught at this one seam and re-raised as `AiError` (with
    the exception class name and message, which never contain the API key; the original exception
    is chained via `from exc`) so every caller can fail closed on a single exception type.

    `usage_sink`, if given, is called once with a metrics dict (model, token counts, latency_ms,
    stop_reason) after the model responds -- including before the truncation raise, so the spend
    on a truncated call is still visible to the caller. This module does not write telemetry
    itself and does not import the telemetry module; it only depends on a plain callable. A sink
    exception is swallowed and never changes this function's outcome.
    """
    api_key = config.anthropic_api_key()
    if not api_key:
        raise AiError("ANTHROPIC_API_KEY is not set; cannot make a live Anthropic API call.")

    client = _get_client(api_key)
    kwargs: dict = {
        "model": model or config.anthropic_model(),
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        kwargs["system"] = system

    t0 = time.monotonic()
    try:
        response = client.messages.create(**kwargs)  # no tools= — text-only by construction
    except Exception as exc:  # noqa: BLE001 — deliberately broad: this is THE seam that must
        # fail closed for every anthropic SDK exception (auth, not-found, connection, rate-limit,
        # ...); str(exc)/type name never contain api_key, so this is safe to surface to callers.
        raise AiError(f"Anthropic API call failed: {type(exc).__name__}: {exc}") from exc
    latency_ms = round((time.monotonic() - t0) * 1000)

    if getattr(response, "stop_reason", None) == "refusal":
        raise AiError("Model refused the request (stop_reason=refusal); no partial content returned.")

    text = "".join(
        block.text
        for block in getattr(response, "content", [])
        if getattr(block, "type", None) == "text"
    )

    if usage_sink is not None:
        try:
            usage = getattr(response, "usage", None)
            metrics = {
                "model": getattr(response, "model", None),
                "input_tokens": getattr(usage, "input_tokens", None),
                "output_tokens": getattr(usage, "output_tokens", None),
                "cache_creation_tokens": getattr(usage, "cache_creation_input_tokens", None),
                "cache_read_tokens": getattr(usage, "cache_read_input_tokens", None),
                "stop_reason": getattr(response, "stop_reason", None),
                "latency_ms": latency_ms,
            }
            usage_sink(metrics)
        except Exception:
            pass

    if getattr(response, "stop_reason", None) == "max_tokens":
        raise AiError(
            f"Model output truncated (stop_reason=max_tokens at max_tokens={max_tokens}); "
            "refusing partial content."
        )

    return text
