"""Optional Gemini client (plain HTTPS via httpx — no SDK dependency).

Every caller has a deterministic fallback; if the key is missing, the call
times out, or the response is malformed, we return None and the pipeline
carries on without AI. Prompts and responses are never logged (they may
contain vendor data).
"""
from __future__ import annotations

import json
import logging

import httpx

from app.config import settings

log = logging.getLogger("vendorgate.llm")

_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def generate_json(prompt: str, *, temperature: float = 0.2) -> dict | None:
    if not settings.llm_enabled:
        return None
    try:
        resp = httpx.post(
            _URL.format(model=settings.gemini_model),
            headers={"x-goog-api-key": settings.gemini_api_key or "", "content-type": "application/json"},
            json={
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
            },
            timeout=settings.llm_timeout_s,
        )
        if resp.status_code != 200:
            log.warning("LLM call failed: HTTP %s", resp.status_code)
            return None
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
        log.warning("LLM call failed: %s", type(exc).__name__)
        return None
