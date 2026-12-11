import asyncio
import hashlib
import hmac
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int, minimum: int = 1, maximum: int | None = None) -> int:
    raw = os.getenv(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def env_float(name: str, default: float, minimum: float = 0.1, maximum: float | None = None) -> float:
    raw = os.getenv(name, "").strip()
    try:
        value = float(raw) if raw else default
    except ValueError:
        value = default
    value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def secure_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def token_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS") or os.getenv("PUBLIC_ORIGIN") or os.getenv("ALLOWED_ORIGINS") or ""
    origins = [x.strip() for x in raw.split(",") if x.strip()]
    if not origins:
        origins = ["http://localhost:8000", "http://127.0.0.1:8000"]
    # Never combine wildcard with credentials; no wildcard public cloud policy.
    if "*" in origins:
        origins = ["http://localhost:8000", "http://127.0.0.1:8000"]
    return origins


def origin_allowed(origin: str | None, allowed_origins: list[str]) -> bool:
    if not origin:
        return not env_bool("AI_WS_REQUIRE_ORIGIN", True)
    return origin in allowed_origins


def extract_ws_token(ws) -> str | None:
    # Authorization header for non-browser clients/proxy; Sec-WebSocket-Protocol for browsers.
    auth = ws.headers.get("authorization") or ws.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    protocols = ws.scope.get("subprotocols") or []
    raw = ws.headers.get("sec-websocket-protocol") or ws.headers.get("Sec-WebSocket-Protocol") or ""
    if raw and not protocols:
        protocols = [x.strip() for x in raw.split(",") if x.strip()]
    for proto in protocols:
        if proto.startswith("auth."):
            return proto[len("auth."):]
        if proto not in {"voice-agent", "voice-agent-auth"}:
            # Do not accept arbitrary secrets as protocol names except auth.*.
            pass
    if len(protocols) >= 2 and protocols[0] == "voice-agent":
        token = protocols[1]
        if token.startswith("auth."):
            return token[len("auth."):]
    return None


def ws_authenticated(ws) -> bool:
    if env_bool("AI_KILL_SWITCH", False) or env_bool("AI_DISABLE_LLM", False):
        return False
    if not env_bool("AI_REQUIRE_AUTH", True):
        return True
    expected = os.getenv("AI_API_AUTH_TOKEN", "").strip()
    provided = (extract_ws_token(ws) or "").strip()
    return bool(expected) and bool(provided) and secure_equals(provided, expected)


def sanitize_for_tts(text: str, max_chars: int | None = None) -> str:
    if not text:
        return ""
    import re

    # Remove markup/SSML/URLs/code-ish noise and emoji-ish control/symbol noise before TTS.
    cleaned = re.sub(r"<[^>]+>", "", text)
    cleaned = re.sub(r"https?://\S+|www\.\S+", "link", cleaned)
    cleaned = cleaned.replace("**", "").replace("__", "").replace("`", "").replace("*", "")
    cleaned = cleaned.replace("#", "").replace("[", "").replace("]", "").replace("{", "").replace("}", "")
    cleaned = cleaned.replace("<", "").replace(">", "").replace("&", "and")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    limit = max_chars if max_chars is not None else env_int("AI_MAX_OUTPUT_CHARS", 1200, 100, 5000)
    return cleaned[:limit]


@dataclass
class SessionLimits:
    max_message_bytes: int
    max_pcm_chunk_bytes: int
    max_utterance_bytes: int
    max_utterance_seconds: float
    max_speech_seconds: float
    max_turns: int
    max_session_seconds: float
    idle_seconds: float
    max_messages_per_minute: int
    max_concurrent_processing: int
    max_input_chars: int


def session_limits() -> SessionLimits:
    return SessionLimits(
        max_message_bytes=env_int("AI_MAX_WS_MESSAGE_BYTES", 256_000, 1024, 2_000_000),
        max_pcm_chunk_bytes=env_int("AI_MAX_PCM_CHUNK_BYTES", 16384, 640, 1_000_000),
        max_utterance_bytes=env_int("AI_MAX_UTTERANCE_BYTES", 1_000_000, 640, 5_000_000),
        max_utterance_seconds=env_float("AI_MAX_UTTERANCE_SECONDS", 15.0, 1.0, 60.0),
        max_speech_seconds=env_float("AI_MAX_SPEECH_SECONDS", 15.0, 1.0, 60.0),
        max_turns=env_int("AI_MAX_TURNS_PER_SESSION", 50, 1, 1000),
        max_session_seconds=env_float("AI_SESSION_MAX_SECONDS", 1800.0, 10.0, 86400.0),
        idle_seconds=env_float("AI_SESSION_IDLE_SECONDS", 120.0, 5.0, 3600.0),
        max_messages_per_minute=env_int("AI_MAX_MESSAGES_PER_MINUTE", 600, 10, 10000),
        max_concurrent_processing=env_int("AI_MAX_CONCURRENT_PROCESSING", 1, 1, 32),
        max_input_chars=env_int("AI_MAX_INPUT_CHARS", 4000, 100, 20000),
    )


class SlidingWindowRateLimiter:
    """In-memory per-process sliding window + daily cap. Not distributed across workers."""

    def __init__(self):
        self._windows: dict[str, Deque[float]] = defaultdict(deque)
        self._daily: dict[str, Deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def allow(self, key: str, limit_per_minute: int, daily_cap: int | None = None) -> bool:
        now = time.monotonic()
        day = time.strftime("%Y-%m-%d", time.gmtime())
        daily_key = key + ":" + day
        async with self._lock:
            window = self._windows[key]
            while window and now - window[0] > 60.0:
                window.popleft()
            daily = self._daily[daily_key]
            while daily and now - daily[0] > 86400.0:
                daily.popleft()
            if len(window) >= max(1, limit_per_minute):
                return False
            if daily_cap is not None and len(daily) >= max(1, daily_cap):
                return False
            window.append(now)
            daily.append(now)
            # Opportunistic memory cleanup.
            if len(self._windows) > 10000:
                self._windows.clear()
            if len(self._daily) > 10000:
                self._daily.clear()
            return True
