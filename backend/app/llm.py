"""Minimal OpenAI client for Artha with a daily call budget.

The API key is read from the OPENAI_API_KEY environment variable of the backend process and is
never stored, logged or returned by any endpoint. Model can be overridden with ARTHA_LLM_MODEL.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import requests

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

USAGE_KEY = "llm_usage_v1"
DEFAULT_MODEL = "gpt-5.4-mini"
DAILY_CALL_CAP = int(os.environ.get("ARTHA_LLM_DAILY_CAP", "60"))
API_URL = "https://api.openai.com/v1/chat/completions"
_lock = threading.Lock()


class LlmUnavailable(RuntimeError):
    pass


def _ist_today() -> str:
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()


def _model() -> str:
    return os.environ.get("ARTHA_LLM_MODEL", DEFAULT_MODEL)


def _usage() -> dict[str, Any]:
    u = get_portfolio_state(USAGE_KEY) or {}
    if u.get("date") != _ist_today():
        u = {"date": _ist_today(), "calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "errors": 0}
    return u


def llm_status() -> dict[str, Any]:
    u = _usage()
    return {
        "configured": bool(os.environ.get("OPENAI_API_KEY")),
        "provider": "OpenAI",
        "model": _model(),
        "calls_today": u["calls"],
        "daily_cap": DAILY_CALL_CAP,
        "tokens_today": u["prompt_tokens"] + u["completion_tokens"],
        "errors_today": u.get("errors", 0),
    }


def chat_json(system: str, user: str, max_tokens: int = 900, timeout: int = 60) -> dict[str, Any]:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise LlmUnavailable("OPENAI_API_KEY is not set for the backend process")

    with _lock:
        u = _usage()
        if u["calls"] >= DAILY_CALL_CAP:
            raise LlmUnavailable(f"Daily AI call budget reached ({DAILY_CALL_CAP} calls). Resets tomorrow.")
        u["calls"] += 1
        save_portfolio_state(USAGE_KEY, u)

    body = {
        "model": _model(),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "max_completion_tokens": max_tokens,
    }
    try:
        r = requests.post(
            API_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=body,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        _record_error()
        raise LlmUnavailable(f"OpenAI request failed: {exc.__class__.__name__}") from exc

    if not r.ok:
        _record_error()
        try:
            msg = r.json().get("error", {}).get("message", "")[:200]
        except Exception:
            msg = r.text[:200]
        raise LlmUnavailable(f"OpenAI error {r.status_code}: {msg}")

    data = r.json()
    usage = data.get("usage") or {}
    with _lock:
        u = _usage()
        u["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        u["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        save_portfolio_state(USAGE_KEY, u)

    content: Optional[str] = (data.get("choices") or [{}])[0].get("message", {}).get("content")
    if not content:
        raise LlmUnavailable("OpenAI returned an empty response")
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise LlmUnavailable("OpenAI returned invalid JSON") from exc


def _record_error() -> None:
    with _lock:
        u = _usage()
        u["errors"] = int(u.get("errors", 0)) + 1
        save_portfolio_state(USAGE_KEY, u)
