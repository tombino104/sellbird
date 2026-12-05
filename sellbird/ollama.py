"""Ollama as Sellbird's brain: Ollama Cloud (pay as you go), a local Ollama,
or another endpoint with an OpenAI-compatible ``/chat/completions``.

Added by this fork. Each call is one text-only request: no ``tools`` field is
ever sent, and an answer that asks for a tool is refused, so an instruction
injected through a scraped page or a reply has nothing to act with. There is
never a fallback to another provider.

The API key comes from ``OLLAMA_API_KEY`` and is sent only to the configured
``brain.base_url``.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

from sellbird.paths import PROJECT_ROOT

DEFAULT_BASE_URL = "https://ollama.com/v1"
SUGGESTED_MODEL = "gpt-oss:120b"
KEY_ENV = "OLLAMA_API_KEY"
CLOUD_HOST = "ollama.com"
# Ollama asks for no more than one balance or usage poll a minute or so.
SPEND_CACHE_SECONDS = 60.0


class OllamaError(Exception):
    """``kind``: "setup" or "auth" (waits for the operator), "usage_limit"
    (rate limit or no credit left) or "transient" (worth retrying)."""

    def __init__(self, message: str, kind: str = "transient"):
        super().__init__(message)
        self.kind = kind

    @property
    def retryable(self) -> bool:
        return self.kind == "transient"


@dataclass
class OllamaResult:
    text: str
    model: str
    duration_ms: int
    usage: dict = field(default_factory=dict)


class OllamaClient:
    def __init__(self, model: str = "", base_url: str = "",
                 transport: httpx.AsyncBaseTransport | None = None):
        self.model = model or SUGGESTED_MODEL
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._transport = transport
        self._spent: float | None = None
        self._spent_at = float("-inf")
        # The home folder's .env, where the other keys live too; a variable
        # already set in the environment wins.
        load_dotenv(PROJECT_ROOT / ".env")

    @property
    def is_cloud(self) -> bool:
        """Ollama's own cloud: it needs a key and reports what was spent."""
        parts = urlsplit(self.base_url)
        return parts.scheme == "https" and parts.hostname == CLOUD_HOST

    @staticmethod
    def api_key() -> str:
        return os.getenv(KEY_ENV, "").strip()

    def fingerprint(self) -> tuple:
        digest = hashlib.sha256(self.api_key().encode()).hexdigest()
        return (self.base_url, self.model, digest)

    def _client(self, timeout: float) -> httpx.AsyncClient:
        key = self.api_key()
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        extra = {"transport": self._transport} if self._transport is not None else {}
        # Redirects are not followed: the key goes to the configured host only.
        return httpx.AsyncClient(timeout=timeout, headers=headers, **extra)

    def _require_key(self) -> None:
        if self.is_cloud and not self.api_key():
            raise OllamaError(
                f"{KEY_ENV} is not set. Create a key at https://ollama.com/settings/keys "
                "and set it where Sellbird runs.", "setup")

    @staticmethod
    def _check(response: httpx.Response) -> None:
        status = response.status_code
        if status == 200:
            return
        try:
            detail = response.json().get("error")
            if isinstance(detail, dict):
                detail = detail.get("message")
        except (ValueError, AttributeError):
            detail = ""
        detail = str(detail or "")[:200]
        suffix = f": {detail}" if detail else "."
        if status in (401, 403):
            raise OllamaError(f"Ollama refused the API key (HTTP {status}){suffix}", "auth")
        if status in (402, 429):
            raise OllamaError(
                f"Ollama's rate limit or credit is used up (HTTP {status}){suffix}",
                "usage_limit")
        if status == 404:
            raise OllamaError(
                f"Ollama didn't find that model or address (HTTP 404){suffix} Check "
                "brain.model and brain.base_url.", "setup")
        if status >= 500:
            raise OllamaError(f"Ollama server error (HTTP {status}){suffix}")
        raise OllamaError(f"Ollama rejected the request (HTTP {status}){suffix}", "setup")

    async def _get(self, url: str) -> httpx.Response:
        try:
            async with self._client(15.0) as http:
                return await http.get(url)
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            raise OllamaError(f"Can't reach Ollama ({type(e).__name__}).") from None

    async def preflight(self) -> None:
        """Key and address checked without sending a prompt."""
        self._require_key()
        if self.is_cloud:
            response = await self._get(f"https://{CLOUD_HOST}/api/balance")
            if response.status_code == 429:
                return  # polled too often: says nothing about the key
        else:
            response = await self._get(f"{self.base_url}/models")
        self._check(response)

    async def spent_last_day(self) -> float | None:
        """US dollars the ACCOUNT spent in about the last 24 hours, as Ollama
        reports it (other programs using the same account count too). None
        when unknown: not Ollama Cloud, or the usage couldn't be read."""
        if not self.is_cloud or not self.api_key():
            return None
        now = time.monotonic()
        if now - self._spent_at < SPEND_CACHE_SECONDS:
            return self._spent
        try:
            response = await self._get(f"https://{CLOUD_HOST}/api/usage?range=24h")
            self._check(response)
            spent = float(response.json()["totals"]["usage_usd"])
        except (OllamaError, ValueError, KeyError, TypeError):
            spent = None
        self._spent, self._spent_at = spent, now
        return spent

    async def run(self, prompt: str, *, timeout: float) -> OllamaResult:
        self._require_key()
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "user", "content": prompt}]}
        started = time.monotonic()
        try:
            async with self._client(timeout) as http:
                response = await http.post(f"{self.base_url}/chat/completions", json=body)
        except httpx.TimeoutException:
            raise OllamaError(f"Ollama didn't answer within {timeout:.0f}s.") from None
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            raise OllamaError(f"Can't reach Ollama ({type(e).__name__}).") from None
        self._check(response)
        # This call cost something: the next spend check must read it again.
        self._spent_at = min(self._spent_at, time.monotonic() - SPEND_CACHE_SECONDS / 2)
        try:
            data = response.json()
            message = data["choices"][0]["message"]
            if message.get("tool_calls") or message.get("function_call"):
                raise OllamaError("The model asked to use a tool; the answer was refused.")
            text = str(message.get("content") or "").strip()
            usage = data.get("usage") or {}
            tokens = {"input_tokens": int(usage.get("prompt_tokens") or 0),
                      "output_tokens": int(usage.get("completion_tokens") or 0)}
            model = str(data.get("model") or self.model)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise OllamaError("Ollama's answer wasn't in the expected format.") from None
        if not text:
            raise OllamaError("Ollama returned an empty answer.")
        return OllamaResult(text=text, model=model, usage=tokens,
                            duration_ms=int((time.monotonic() - started) * 1000))
