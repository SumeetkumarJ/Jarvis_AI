"""Availability and inference for the local Ollama service."""

import httpx
from django.conf import settings


def model_status():
    """A cheap check that never loads a model, downloads weights or sends chat data."""
    try:
        response = httpx.get(settings.OLLAMA_URL + "/api/tags", timeout=2, trust_env=False)
        response.raise_for_status()
        names = {model["name"].removesuffix(":latest") for model in response.json()["models"]}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError):
        return "offline"
    return "ready" if settings.OLLAMA_MODEL.removesuffix(":latest") in names else "missing"


def chat(prompt, messages):
    payload = {
        "model": settings.OLLAMA_MODEL,
        "messages": [{"role": "system", "content": prompt}, *messages],
        "stream": False,
        "keep_alive": "10m",
        "options": {"num_ctx": 8192, "num_predict": 1024, "temperature": 0.4},
    }
    if settings.OLLAMA_MODEL.startswith(("qwen3.5:", "qwen3:")):
        payload["think"] = False
    response = httpx.post(
        settings.OLLAMA_URL + "/api/chat",
        json=payload,
        trust_env=False,
        timeout=httpx.Timeout(180, connect=3),
    )
    response.raise_for_status()
    result = response.json()
    content = result["message"]["content"].strip()
    if content and result.get("done_reason") == "length":
        content += "\n\nI reached the reply limit. Ask me to continue."
    return content
