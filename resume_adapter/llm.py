"""Minimal Anthropic Messages API client using only the standard library."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from . import net

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
DEFAULT_MODEL = "claude-sonnet-5-5"


class LLMError(RuntimeError):
    pass


def call_claude(system: str, user: str, model: str = DEFAULT_MODEL,
                max_tokens: int = 4096, timeout: int = 120) -> str:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise LLMError("ANTHROPIC_API_KEY is not set. Export it first.")
    body = json.dumps({
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=body,
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": API_VERSION,
        },
        method="POST",
    )
    try:
        with net.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        raise LLMError(f"API error {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        if net.is_cert_error(e):
            raise LLMError(net.friendly_ssl_message(req)) from e
        raise LLMError(f"Network error: {e.reason}") from e
    parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
    if not parts:
        raise LLMError("API returned no text content.")
    return "".join(parts)


def parse_json_object(text: str) -> dict:
    """Parse a JSON object from model output, tolerating stray fences or prose."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("Model output did not contain a JSON object.")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"Could not parse model JSON: {e}") from e
