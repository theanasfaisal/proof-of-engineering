"""One thin model client. Works with any OpenAI-compatible endpoint; local Ollama by default."""
import json

import httpx
from openai import OpenAI

from . import config, tracing  # noqa: F401  (tracing must instrument the client first)

client = OpenAI(base_url=config.BASE_URL, api_key=config.API_KEY, timeout=180, max_retries=1)
_model = None


def model() -> str:
    """Ollama defaults to a 4k context, which silently cuts off tool results. Derive a copy with more."""
    global _model
    if _model is None:
        _model = config.MODEL
        if ":11434" in config.BASE_URL:
            name = "poe-" + config.MODEL.replace("/", "-")
            try:
                r = httpx.post(config.BASE_URL.replace("/v1", "") + "/api/create", timeout=120,
                               json={"model": name, "from": config.MODEL, "parameters": {"num_ctx": 12288}, "stream": False})
                if r.status_code == 200:
                    _model = name
            except httpx.HTTPError:
                pass
    return _model


def chat(messages, tools=None, schema=None, temperature=0.0):
    kw = {}
    if tools:
        kw["tools"] = tools
    if schema:
        kw["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}
    return client.chat.completions.create(model=model(), messages=messages, temperature=temperature, seed=7, max_tokens=1400, **kw).choices[0].message


def ask_json(messages, schema) -> dict:
    try:
        return json.loads(chat(messages, schema=schema).content or "{}")
    except ValueError:
        return {}


UNREACHABLE = f"The language model {config.MODEL} cannot be reached. Start Ollama, or set WM_BASE_URL in .env, and try again."


def is_down(e: Exception) -> bool:
    return type(e).__name__ in ("APIConnectionError", "APITimeoutError", "NotFoundError")


def health() -> dict:
    try:
        ids = [m.id for m in client.with_options(timeout=4, max_retries=0).models.list().data]
        return {"ok": any(config.MODEL in i for i in ids) or ":11434" not in config.BASE_URL, "model": config.MODEL,
                "local": "localhost" in config.BASE_URL or "127.0.0.1" in config.BASE_URL}
    except Exception:
        return {"ok": False, "model": config.MODEL, "local": True}
