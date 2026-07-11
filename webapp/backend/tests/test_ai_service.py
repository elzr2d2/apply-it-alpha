"""Unit tests for the services.ai seam (A2). NO real network call, NO real `anthropic` import —
a fake module is injected into sys.modules so this suite runs green even with the SDK
uninstalled (mirrors CI/mock-mode)."""
import sys
import types

import pytest

from app.services import ai


@pytest.fixture(autouse=True)
def _reset_ai_client_cache():
    """Every test in this module installs its own fake `anthropic` module; without this, a
    client cached from an earlier test (Task 5's `_get_client`) would leak into a later test
    and silently serve stale responses instead of the freshly-installed fake."""
    ai._reset_client_cache()
    yield
    ai._reset_client_cache()


class _FakeBlock:
    def __init__(self, text: str) -> None:
        self.type = "text"
        self.text = text


class _FakeResponse:
    def __init__(self, text: str, stop_reason: str = "end_turn") -> None:
        self.content = [_FakeBlock(text)]
        self.stop_reason = stop_reason


class _CallLog(list):
    """List of kwargs captured from every `messages.create(...)` call, plus construction
    bookkeeping (`constructed` count, `last_init_kwargs`) so tests can also assert on
    `Anthropic(...)` client-reuse behavior."""

    def __init__(self) -> None:
        super().__init__()
        self.constructed = 0
        self.last_init_kwargs: dict = {}


def _install_fake_anthropic(monkeypatch, response: _FakeResponse) -> _CallLog:
    """Injects a fake `anthropic` module into sys.modules and returns a `_CallLog` of kwargs
    captured from every `messages.create(...)` call, so tests can assert no `tools=` was ever
    passed. Also counts `Anthropic(...)` constructions and records the last init kwargs, so
    client-caching (one construction reused across many `complete()` calls) is observable."""
    calls = _CallLog()

    class _FakeMessages:
        def create(self, **kwargs):
            calls.append(kwargs)
            return response

    class _FakeAnthropic:
        def __init__(self, **kwargs):
            calls.constructed += 1
            calls.last_init_kwargs = kwargs
            self.api_key = kwargs.get("api_key")
            self.messages = _FakeMessages()

    fake_module = types.ModuleType("anthropic")
    fake_module.Anthropic = _FakeAnthropic
    monkeypatch.setitem(sys.modules, "anthropic", fake_module)
    return calls


def _install_fake_anthropic_that_raises(monkeypatch, exc: BaseException) -> None:
    """Injects a fake `anthropic` module whose `messages.create(...)` raises `exc` -- simulates
    the real SDK raising (e.g. AuthenticationError, APIConnectionError, ...) on the live call."""

    class _FakeMessages:
        def create(self, **kwargs):
            raise exc

    class _FakeAnthropic:
        def __init__(self, **kwargs):
            self.api_key = kwargs.get("api_key")
            self.messages = _FakeMessages()

    fake_module = types.ModuleType("anthropic")
    fake_module.Anthropic = _FakeAnthropic
    monkeypatch.setitem(sys.modules, "anthropic", fake_module)


def test_complete_returns_text_on_normal_stop(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hello world"))

    result = ai.complete("say hi")

    assert result == "hello world"
    assert len(calls) == 1
    assert "tools" not in calls[0]  # invariant: never function-calling
    assert calls[0]["messages"] == [{"role": "user", "content": "say hi"}]


def test_complete_raises_on_refusal(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    _install_fake_anthropic(monkeypatch, _FakeResponse("", stop_reason="refusal"))

    with pytest.raises(ai.AiError):
        ai.complete("say hi")


def test_complete_raises_on_max_tokens_truncation_and_still_reports_usage(monkeypatch):
    """A draft cut off by the token limit must never flow onward as if complete (S4 live catch:
    1024-token default truncated real CV drafts mid-sentence and the audit still PASSed them).
    The usage sink must still fire — the tokens were spent even though the call failed."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    _install_fake_anthropic(monkeypatch, _FakeResponse("partial dra", stop_reason="max_tokens"))
    sunk: list = []

    with pytest.raises(ai.AiError) as excinfo:
        ai.complete("draft a cv", usage_sink=sunk.append)

    assert "max_tokens" in str(excinfo.value)
    assert len(sunk) == 1
    assert sunk[0]["stop_reason"] == "max_tokens"


def test_complete_raises_when_key_missing(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(ai.AiError):
        ai.complete("say hi")


def test_complete_wraps_generic_sdk_exception_as_ai_error(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    _install_fake_anthropic_that_raises(monkeypatch, RuntimeError("boom"))

    with pytest.raises(ai.AiError):
        ai.complete("say hi")


def test_complete_wraps_authlike_sdk_exception_and_excludes_key_material(monkeypatch):
    secret_key = "sk-ant-super-secret-value"
    monkeypatch.setenv("ANTHROPIC_API_KEY", secret_key)

    class _FakeAuthenticationError(Exception):
        """Mirrors anthropic.AuthenticationError's shape without importing the real SDK."""

    _install_fake_anthropic_that_raises(
        monkeypatch, _FakeAuthenticationError("401: invalid x-api-key header")
    )

    with pytest.raises(ai.AiError) as excinfo:
        ai.complete("say hi")

    message = str(excinfo.value)
    assert "_FakeAuthenticationError" in message
    assert "invalid x-api-key header" in message
    assert secret_key not in message


def test_complete_chains_original_sdk_exception(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    original = ConnectionError("connection reset")
    _install_fake_anthropic_that_raises(monkeypatch, original)

    with pytest.raises(ai.AiError) as excinfo:
        ai.complete("say hi")

    assert excinfo.value.__cause__ is original


def test_complete_model_override_wins(monkeypatch):
    """complete(model=...) must use the explicit model, not config.anthropic_model()."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hi"))

    ai.complete("hi", model="claude-haiku-4-5-20251001")

    assert calls[0]["model"] == "claude-haiku-4-5-20251001"


def test_complete_default_model_unchanged(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    monkeypatch.setenv("APPLYIT_AI_MODEL", "main-model")
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hi"))

    ai.complete("hi")

    assert calls[0]["model"] == "main-model"


def test_complete_passes_system_blocks_through(monkeypatch):
    """A list `system` (structured blocks, used for cache_control prompt caching) must pass
    through to the SDK call verbatim -- this seam stays text-only either way."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hi"))
    blocks = [{"type": "text", "text": "rubric"},
              {"type": "text", "text": "cv", "cache_control": {"type": "ephemeral"}}]

    ai.complete("draft", system=blocks)

    assert calls[0]["system"] == blocks


def test_client_reused_across_calls(monkeypatch):
    """The Anthropic client must be constructed once and reused across calls (one TLS
    handshake/httpx pool per run, not one per call), with an explicit timeout."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hi"))

    ai.complete("one")
    ai.complete("two")

    assert calls.constructed == 1
    assert calls.last_init_kwargs["timeout"] == 180.0


def test_client_rebuilt_when_api_key_changes(monkeypatch):
    """A different api key must not reuse a client cached under the old key."""
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hi"))

    monkeypatch.setenv("ANTHROPIC_API_KEY", "key-one")
    ai.complete("one")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key-two")
    ai.complete("two")

    assert calls.constructed == 2


def test_client_timeout_override_via_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-test-key")
    monkeypatch.setenv("APPLYIT_AI_TIMEOUT_S", "30")
    calls = _install_fake_anthropic(monkeypatch, _FakeResponse("hi"))

    ai.complete("hi")

    assert calls.last_init_kwargs["timeout"] == 30.0


def test_ai_module_imports_without_anthropic_installed(monkeypatch):
    # Simulate the SDK being absent: remove it from sys.modules and block re-import.
    monkeypatch.setitem(sys.modules, "anthropic", None)
    import importlib

    import app.services.ai as ai_module
    importlib.reload(ai_module)  # module-level import must not touch `anthropic`
