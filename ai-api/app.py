from contextlib import asynccontextmanager
import asyncio
import os
import time

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from orchestrator import VoiceAgent
from pipeline.llm import VoiceLLM
from pipeline.vad import VADProcessor
from security import (
    SlidingWindowRateLimiter,
    env_bool,
    env_float,
    env_int,
    get_cors_origins,
    origin_allowed,
    session_limits,
    token_key,
    ws_authenticated,
)

agent = VoiceAgent()
ws_rate_limiter = SlidingWindowRateLimiter()
llm_rate_limiter = SlidingWindowRateLimiter()
_active_sessions = 0
_processing_semaphore: asyncio.Semaphore | None = None


def processing_semaphore() -> asyncio.Semaphore:
    global _processing_semaphore
    if _processing_semaphore is None:
        _processing_semaphore = asyncio.Semaphore(env_int("AI_MAX_CONCURRENT_PROCESSING", 1, 1, 32))
    return _processing_semaphore


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Whisper and Piper load heavy weights: do it at server startup,
    # not on the first conversation turn.
    await agent.warmup()
    print("[APP] Local models ready")
    yield


app = FastAPI(
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Core-Api-Key", "Sec-WebSocket-Protocol"],
    max_age=600,
)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "media-src 'self' blob:; "
        "connect-src 'self' ws: wss:; "
        "font-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'; "
        "worker-src 'self'; "
        "upgrade-insecure-requests"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=(), payment=(), usb=(), fullscreen=(self)"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-XSS-Protection"] = "0"
    return response


@app.get("/health")
async def health():
    # Public minimal health; no secrets/model/provider details.
    return {"status": "UP"}


@app.get("/")
async def index():
    with open("static/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    # Auth and Origin checks happen before accepting/consuming audio.
    if env_bool("AI_KILL_SWITCH", False) or env_bool("AI_DISABLE_LLM", False):
        await ws.close(code=1008)
        return
    if not ws_authenticated(ws):
        await ws.close(code=1008)
        return

    allowed_origins = get_cors_origins()
    origin = ws.headers.get("origin")
    if env_bool("AI_WS_REQUIRE_ORIGIN", True) and not origin_allowed(origin, allowed_origins):
        await ws.close(code=1008)
        return

    limits = session_limits()
    client_host = (ws.client.host if ws.client else "unknown") or "unknown"
    auth_token = (ws.headers.get("authorization") or "") + (ws.headers.get("sec-websocket-protocol") or "")
    rate_key = token_key(auth_token + ":" + client_host + ":" + str(origin or ""))

    if not await ws_rate_limiter.allow(
        "ws:" + rate_key,
        env_int("AI_RATE_LIMIT_PER_MINUTE", 30, 1, 10000),
        env_int("AI_DAILY_QUOTA", 500, 1, 1000000),
    ):
        await ws.close(code=1008)
        return
    if not await ws_rate_limiter.allow(
        "ws-global",
        env_int("AI_GLOBAL_RATE_LIMIT_PER_MINUTE", 300, 1, 100000),
        env_int("AI_GLOBAL_DAILY_QUOTA", 5000, 1, 10000000),
    ):
        await ws.close(code=1008)
        return

    global _active_sessions
    if _active_sessions >= env_int("AI_MAX_SESSIONS", 100, 1, 10000):
        await ws.close(code=1008)
        return

    _active_sessions += 1
    await ws.accept(subprotocol="voice-agent")

    vad = VADProcessor(aggressiveness=2, silence_ms=700)
    session_llm = VoiceLLM()
    session_llm.clear_history()
    session_llm.reset_budget()

    started_at = time.monotonic()
    last_activity = started_at
    turns = 0
    messages = 0
    received_bytes = 0
    max_received_bytes = env_int("AI_MAX_SESSION_BYTES", 50_000_000, 1024, 1_000_000_000)
    print("[WS] Client connected")

    try:
        while True:
            now = time.monotonic()
            if now - started_at > limits.max_session_seconds:
                await ws.close(code=1008)
                break
            if now - last_activity > limits.idle_seconds:
                await ws.close(code=1008)
                break

            timeout = min(limits.idle_seconds, max(1.0, limits.max_session_seconds - (now - started_at)))
            try:
                data = await asyncio.wait_for(ws.receive_bytes(), timeout=timeout)
            except asyncio.TimeoutError:
                await ws.close(code=1008)
                break

            last_activity = time.monotonic()
            messages += 1
            if messages > env_int("AI_MAX_MESSAGES_PER_SESSION", 5000, 1, 100000):
                await ws.close(code=1008)
                break
            if not await ws_rate_limiter.allow("ws-msg:" + rate_key, limits.max_messages_per_minute, None):
                await ws.close(code=1008)
                break

            if not isinstance(data, (bytes, bytearray, memoryview)):
                await ws.close(code=1003)
                break
            data = bytes(data)
            size = len(data)
            received_bytes += size
            if received_bytes > max_received_bytes:
                await ws.close(code=1008)
                break
            if size == 0 or size > limits.max_message_bytes or size > limits.max_pcm_chunk_bytes or size % 2 != 0:
                await ws.close(code=1003)
                break

            result = vad.process(data)

            if result["event"] == "speech_end" and result["audio"]:
                audio = result["audio"]
                max_utterance_bytes = min(
                    limits.max_utterance_bytes,
                    int(limits.max_utterance_seconds * 16000 * 2),
                    int(limits.max_speech_seconds * 16000 * 2),
                )
                if len(audio) == 0 or len(audio) > max_utterance_bytes or len(audio) % 2 != 0:
                    await ws.close(code=1003)
                    break

                if turns >= limits.max_turns:
                    await ws.close(code=1008)
                    break

                # Per-session LLM request cap and global per-process cap + daily quota.
                if not await llm_rate_limiter.allow(
                    "llm-session:" + rate_key + ":" + str(started_at),
                    env_int("AI_MAX_LLM_REQUESTS_PER_SESSION", 50, 1, 10000),
                    None,
                ):
                    await ws.close(code=1008)
                    break
                if not await llm_rate_limiter.allow(
                    "llm:" + rate_key,
                    env_int("AI_LLM_REQUESTS_PER_MINUTE", 10, 1, 10000),
                    env_int("AI_LLM_DAILY_REQUEST_CAP", 200, 1, 1000000),
                ):
                    await ws.close(code=1008)
                    break
                if not await llm_rate_limiter.allow(
                    "llm-global",
                    env_int("AI_LLM_GLOBAL_REQUESTS_PER_MINUTE", 60, 1, 100000),
                    env_int("AI_LLM_GLOBAL_DAILY_REQUEST_CAP", 1000, 1, 10000000),
                ):
                    await ws.close(code=1008)
                    break

                print(f"[VAD] speech_end ({len(audio)} bytes), processing...")
                try:
                    async with processing_semaphore():
                        user_text, reply_text, reply_audio = await asyncio.wait_for(
                            agent.handle_utterance(audio, llm=session_llm),
                            timeout=env_float("AI_PROCESSING_TIMEOUT_SECONDS", 30.0, 1.0, 120.0),
                        )
                except asyncio.TimeoutError:
                    await ws.close(code=1008)
                    break

                # Do not log user speech, transcript, LLM text, audio, tokens, or provider payloads.
                if user_text:
                    turns += 1
                    await ws.send_json({"type": "transcript", "user": user_text, "assistant": reply_text})
                    if reply_audio:
                        await ws.send_bytes(reply_audio)
    except WebSocketDisconnect:
        print("[WS] Client disconnected")
    except Exception as e:
        # No secrets/PII in logs; no provider/body details to client.
        print(f"[WS] Error: {type(e).__name__}")
        try:
            await ws.close(code=1011)
        except Exception:
            pass
    finally:
        _active_sessions = max(0, _active_sessions - 1)
        session_llm.clear_history()
        print("[WS] Session cleaned up")
