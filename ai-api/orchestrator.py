import asyncio
import io
import wave

from pipeline.stt import LocalSTT
from pipeline.llm import VoiceLLM
from pipeline.tts import PiperTTS
from security import env_float, env_int, sanitize_for_tts

SAMPLE_RATE = 16000


def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Converts 16-bit mono PCM to WAV for Whisper."""
    if len(pcm_bytes) % 2 != 0:
        return b""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class VoiceAgent:
    """Joins STT -> LLM -> TTS; VAD is handled at the WebSocket layer."""

    def __init__(self):
        self.stt = LocalSTT()
        self.llm = VoiceLLM()
        self.tts = PiperTTS()

    async def warmup(self) -> None:
        await self.stt.warmup()
        await self.tts.warmup()

    async def handle_utterance(self, pcm_audio: bytes, llm: VoiceLLM | None = None) -> tuple[str, str, bytes]:
        active_llm = llm or self.llm
        wav = pcm_to_wav(pcm_audio)
        if not wav:
            return "", "", b""

        stt_timeout = env_float("STT_TIMEOUT_SECONDS", 20.0, 1.0, 120.0)
        llm_timeout = env_float("LLM_TIMEOUT_SECONDS", 20.0, 1.0, 120.0)
        tts_timeout = env_float("TTS_TIMEOUT_SECONDS", 20.0, 1.0, 120.0)
        max_utterance_bytes = env_int("AI_MAX_UTTERANCE_BYTES", 1_000_000, 640, 5_000_000)
        max_output_chars = env_int("AI_MAX_OUTPUT_CHARS", 1200, 100, 5000)
        if len(pcm_audio) == 0 or len(pcm_audio) % 2 != 0 or len(pcm_audio) > max_utterance_bytes:
            return "", "", b""

        user_text = await asyncio.wait_for(self.stt.transcribe(wav), timeout=stt_timeout)
        user_text = (user_text or "").strip()[: env_int("AI_MAX_INPUT_CHARS", 4000, 100, 20000)]
        if not user_text:
            return "", "", b""

        reply_text = await asyncio.wait_for(active_llm.respond(user_text), timeout=llm_timeout)
        reply_text = sanitize_for_tts((reply_text or "").strip(), max_chars=max_output_chars)
        if not reply_text:
            return user_text, "", b""

        reply_audio = await asyncio.wait_for(self.tts.synthesize(reply_text), timeout=tts_timeout)
        return user_text, reply_text, reply_audio
