"""The only file that talks to a model provider.

Three modes, set by LLM_MODE in .env (or in the app's AI settings box):
  - "gemini": calls the Google Gemini API (needs GEMINI_API_KEY; has a free tier)
  - "openai": calls the OpenAI API (needs OPENAI_API_KEY)
  - "mock":   no API calls; callers fall back to safe defaults. Lets anyone run
              the app and the tests without a key.

A key typed in the app wins; if it is empty, the key from .env is used. On Streamlit
Community Cloud, top-level Secrets are environment variables, so the same fallback works there.

Every call is logged to data/logs/llm_calls.jsonl with token usage, so we can
report cost per decision later.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
import time
from contextvars import ContextVar
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

LOG_PATH = Path(__file__).resolve().parent.parent / "data" / "logs" / "llm_calls.jsonl"
_settings = ContextVar("llm_settings", default=None)


def configure(provider: str, api_key: str, model: str) -> None:
    """Set credentials for this execution context, without changing process env."""
    _settings.set((provider, api_key.strip(), model.strip()))


def env_mode() -> str:
    """The mode from .env / Secrets, ignoring anything chosen in the app."""
    m = os.getenv("LLM_MODE", "").strip().lower()
    if m in {"openai", "gemini", "mock"}:
        return m
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    return "gemini" if os.getenv("GEMINI_API_KEY") else "mock"


def env_key(provider: str) -> str:
    """The API key for this provider from .env / Secrets ("" if none)."""
    name = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY"}.get(provider)
    return os.getenv(name, "").strip() if name else ""


def default_model(provider: str) -> str:
    if provider == "gemini":
        return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    return os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def mode() -> str:
    if _settings.get() is not None:
        return _settings.get()[0]
    return env_mode()


def model_name() -> str:
    settings = _settings.get()
    if settings is not None and settings[2]:
        return settings[2]
    return default_model(mode())


def _log(record: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _reserve_call() -> None:
    """Atomically reserve one provider attempt against a UTC-day deployment limit."""
    limit = int(os.getenv("C4M_DAILY_CALL_LIMIT", "300"))
    if limit < 1:
        raise RuntimeError("AI usage limit reached.")
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(LOG_PATH.parent / "quota.sqlite3", timeout=30)
    try:
        with conn:
            conn.execute("CREATE TABLE IF NOT EXISTS quota (day TEXT PRIMARY KEY, calls INTEGER NOT NULL)")
            day = datetime.now(timezone.utc).date().isoformat()
            conn.execute("INSERT OR IGNORE INTO quota VALUES (?, 0)", (day,))
            updated = conn.execute("UPDATE quota SET calls=calls+1 WHERE day=? AND calls<?", (day, limit))
            if updated.rowcount != 1:
                raise RuntimeError("AI usage limit reached.")
    finally:
        conn.close()


def parse_json_object(content: str) -> dict:
    """Parse a model reply into one JSON object, tolerating common format slips.

    Handles code fences (```json ... ```), raw newlines inside strings, and a single
    object wrapped in a list ([{...}]). Raises ValueError if no object can be read.
    """
    text = (content or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0].strip()
    result = json.loads(text, strict=False)
    if isinstance(result, list):
        result = next((x for x in result if isinstance(x, dict)), None)
    if not isinstance(result, dict):
        raise ValueError("Model returned JSON that is not an object.")
    return result


def call_json(system: str, user: str, task: str, retries: int = 1,
              images: list[str] | None = None, schema: dict | None = None) -> dict | None:
    """Ask the model for a JSON object. Returns None in mock mode or on failure.

    `images` are data: URLs (or https URLs) sent with the user message; needs a vision model.
    `schema` (Gemini only) is a responseSchema that forces the reply's shape.
    Callers MUST handle None (fall back to 'not_stated' / 'taste' etc.).
    """
    if mode() == "mock":
        return None

    settings = _settings.get()
    key = (settings[1] if settings is not None else "") or env_key(mode())
    if not key:
        raise ValueError("Enter your API key in the server configuration before analyzing a product.")
    if mode() == "gemini":
        import requests
        import re
        model = model_name().removeprefix("models/")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", model):
            raise ValueError("Choose a valid Gemini model name.")
        parts = [{"text": user}]
        for url in images or []:
            if not url.startswith("data:image/") or ";base64," not in url:
                raise ValueError("Gemini screenshot input requires an inline image.")
            prefix, data = url.split(",", 1)
            parts.append({"inlineData": {"mimeType": prefix[5:].split(";")[0], "data": data}})
        config = {"temperature": 0, "responseMimeType": "application/json"}
        if schema:
            config["responseSchema"] = schema
        if task == "check_must_haves" and not schema:
            config["responseSchema"] = {
                "type": "OBJECT",
                "properties": {"checks": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "must_have_id": {"type": "STRING"},
                            "requirement_type": {"type": "STRING", "enum": ["subjective", "observable", "factual", "mixed", "unknown"]},
                            "status": {"type": "STRING", "enum": ["met", "not_met", "not_stated"]},
                            "basis": {"type": "STRING", "enum": ["text", "visual"]},
                            "evidence": {"type": "STRING", "nullable": True},
                            "visual_evidence": {"type": "STRING", "nullable": True},
                            "note": {"type": "STRING"},
                        },
                        "required": ["must_have_id", "requirement_type", "status", "basis", "evidence", "visual_evidence", "note"],
                    },
                }},
                "required": ["checks"],
            }
        for attempt in range(retries + 1):
            finish = None
            try:
                _reserve_call()
                logging.warning("Gemini request: task=%s model=%s attempt=%s", task, model, attempt)
                response = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": key}, timeout=60,
                    json={"systemInstruction": {"parts": [{"text": system}]},
                          "contents": [{"role": "user", "parts": parts}],
                          "generationConfig": config})
                logging.warning("Gemini response: task=%s HTTP=%s", task, response.status_code)
                if response.status_code in {500, 502, 503, 504} and attempt < retries:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                body = response.json()
                if response.status_code != 200:
                    error = body.get("error", {})
                    logging.warning("Gemini error status: %s", str(error.get("status", "unknown"))[:80])
                    message = str(error.get("message", "Request failed")).replace(key, "[redacted]")[:500]
                    raise RuntimeError(f"Gemini HTTP {response.status_code}: {message}")
                usage = body.get("usageMetadata", {})
                _log({"task": task, "provider": "gemini", "model": model, "attempt": attempt,
                      "prompt_tokens": usage.get("promptTokenCount"),
                      "completion_tokens": usage.get("candidatesTokenCount"),
                      "thinking_tokens": usage.get("thoughtsTokenCount", 0),
                      "cached_tokens": usage.get("cachedContentTokenCount", 0),
                      "total_tokens": usage.get("totalTokenCount"),
                      "billable_output_tokens": (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0) if usage else None})
                candidate = (body.get("candidates") or [{}])[0]
                finish = candidate.get("finishReason") or (body.get("promptFeedback") or {}).get("blockReason")
                parts_out = (candidate.get("content") or {}).get("parts") or []
                content = "".join(p.get("text", "") for p in parts_out if not p.get("thought"))
                # Safe diagnostics only: no prompt, image or reply text is logged.
                logging.warning("Gemini reply: task=%s finish=%s chars=%s", task, finish, len(content))
                if finish and finish != "STOP":
                    raise ValueError("Incomplete or blocked model output")
                if not content.strip():
                    raise ValueError(f"empty reply (finish={finish})")
                try:
                    return parse_json_object(content)
                except json.JSONDecodeError as exc:
                    logging.warning("Gemini JSON parse: task=%s position=%s line=%s column=%s", task, exc.pos, exc.lineno, exc.colno)
                    raise
            except RuntimeError:
                raise
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
                logging.warning("Gemini failure: task=%s type=%s finish=%s",
                                task, type(exc).__name__, finish)
                if attempt == retries:
                    if isinstance(exc, requests.RequestException):
                        raise RuntimeError("Gemini could not be reached. Check connectivity or try again.") from None
                    raise RuntimeError(f"Gemini returned a reply the app could not read (finish={finish}). "
                                       "Please try again.") from None
                time.sleep(min(2 ** attempt, 8))
    from openai import OpenAI
    options = dict(api_key=key, timeout=60, max_retries=0)
    if mode() == "gemini":
        options["base_url"] = "https://generativelanguage.googleapis.com/v1beta/openai/"
    client = OpenAI(**options)
    user_content = user
    if images:
        user_content = [{"type": "text", "text": user}] + [
            {"type": "image_url", "image_url": {"url": url, "detail": "high"}} for url in images]
    for attempt in range(retries + 1):
        _reserve_call()
        t0 = time.time()
        try:
            resp = client.chat.completions.create(
                model=model_name(),
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_content},
                ],
            )
            content = resp.choices[0].message.content or "{}"
            usage = resp.usage
            _log({
                "task": task, "model": model_name(), "attempt": attempt,
                "latency_s": round(time.time() - t0, 2),
                "prompt_tokens": getattr(usage, "prompt_tokens", None),
                "completion_tokens": getattr(usage, "completion_tokens", None),
                "total_tokens": getattr(usage, "total_tokens", None),
                "cached_tokens": getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None),
                "thinking_tokens": getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None),
            })
            return parse_json_object(content)
        except Exception as e:  # network error, bad JSON, rate limit...
            # Avoid writing provider error bodies or credentials to disk.
            _log({"task": task, "model": model_name(), "attempt": attempt, "error": type(e).__name__})
            if mode() == "gemini" and attempt == retries:
                detail = getattr(e, "message", "")
                detail = str(detail).replace(key, "[redacted]")[:600]
                raise RuntimeError(f"Gemini request failed ({type(e).__name__}): {detail}") from None
    raise RuntimeError("AI request failed. Please try again.")


def grounded_exchange_rate(base: str, target: str) -> dict | None:
    """Fetch a grounded indicative FX rate; never send shopper data."""
    import re
    import requests
    if mode() != "gemini" or not all(re.fullmatch(r"[A-Z]{3}", x) for x in (base, target)):
        return None
    settings = _settings.get()
    key = (settings[1] if settings else "") or env_key("gemini")
    model = model_name().removeprefix("models/")
    if not key or not re.fullmatch(r"[A-Za-z0-9_.-]+", model):
        return None
    today = datetime.now(timezone.utc).date().isoformat()
    prompt = (f"Use Google Search to find the latest published indicative exchange rate "
              f"for 1 {base} in {target} as of {today}. Prefer central banks or established "
              f"financial data providers. Return a plain JSON object with keys base, target, "
              f"rate (number), date (YYYY-MM-DD of observed rate). If no reliable dated rate "
              f"is found, return null. Do not estimate from memory.")
    try:
        _reserve_call()
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key}, timeout=25,
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "tools": [{"google_search": {}}],
                  "generationConfig": {"temperature": 0}})
        logging.warning("Gemini FX response: HTTP=%s", response.status_code)
        if response.status_code != 200:
            return None
        body = response.json()
        usage = body.get("usageMetadata", {})
        _log({"task": "exchange_rate", "provider": "gemini", "model": model,
              "prompt_tokens": usage.get("promptTokenCount"),
              "completion_tokens": usage.get("candidatesTokenCount"),
              "thinking_tokens": usage.get("thoughtsTokenCount"),
              "total_tokens": usage.get("totalTokenCount")})
        candidate = body["candidates"][0]
        metadata = candidate.get("groundingMetadata", {})
        if not metadata.get("groundingSupports"):
            return None
        chunks = metadata.get("groundingChunks", [])
        sources = []
        for support in metadata["groundingSupports"]:
            segment = support.get("segment", {}).get("text", "")
            for idx in support.get("groundingChunkIndices", []):
                if isinstance(idx, int) and 0 <= idx < len(chunks):
                    web = chunks[idx].get("web", {})
                    if web.get("uri", "").startswith("https://"):
                        sources.append({"title": web.get("title", ""), "uri": web["uri"], "segment": segment})
        if not sources:
            return None
        content = "".join(p.get("text", "") for p in candidate["content"]["parts"] if not p.get("thought"))
        match = re.search(r"\{[^{}]*\}", content)
        result = json.loads(match.group()) if match else None
        if not isinstance(result, dict):
            return None
        result["sources"] = sources
        return result
    except (requests.RequestException, RuntimeError, ValueError, TypeError, KeyError, IndexError, OSError):
        return None
