"""Tests for scripts/sources/http_client.py — the stdlib urllib GET-JSON seam.

Mocks `urllib.request.urlopen` (the one real network call site) so no test ever opens a real
socket. Pins that `get_json` always passes an explicit `timeout` to `urlopen` — the module's own
docstring claims "callers own timeouts", and unlike a bare `urlopen(full_url)`, a stalled/
black-holed connection must not hang the calling process forever.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from sources import http_client


def _fake_response(payload: dict) -> MagicMock:
    response = MagicMock()
    response.read.return_value = json.dumps(payload).encode("utf-8")
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


def test_get_json_parses_the_response_body():
    with patch("sources.http_client.urlopen", return_value=_fake_response({"items": []})):
        result = http_client.get_json("https://example.com/search", {"q": "x"})
    assert result == {"items": []}


def test_get_json_passes_a_default_timeout_to_urlopen():
    with patch(
        "sources.http_client.urlopen", return_value=_fake_response({})
    ) as mock_urlopen:
        http_client.get_json("https://example.com/search", {"q": "x"})
    _, kwargs = mock_urlopen.call_args
    assert kwargs.get("timeout") == http_client.DEFAULT_TIMEOUT


def test_get_json_lets_a_caller_override_the_timeout():
    with patch(
        "sources.http_client.urlopen", return_value=_fake_response({})
    ) as mock_urlopen:
        http_client.get_json("https://example.com/search", {"q": "x"}, timeout=5)
    _, kwargs = mock_urlopen.call_args
    assert kwargs.get("timeout") == 5
