import os
import io
import wave
import asyncio

from piper import PiperVoice

# Voices: en_US-lessac-medium, en_US-amy-medium, en_US-ryan-medium, etc.
DEFAULT_VOICE = "en_US-lessac-medium"


class PiperTTS:
    """
    Local TTS with Piper (ONNX Runtime, CPU). Returns complete WAV
    ready to send over WebSocket.
    """

    def __init__(self, voice_path: str | None = None):
        name = voice_path or os.getenv("PIPER_VOICE", DEFAULT_VOICE)
        # Accept both a name ("en_US-lessac-medium") and a .onnx path
        path = name if name.endswith(".onnx") else os.path.join(
            os.getenv("PIPER_VOICES_DIR", "venv/voices"), f"{name}.onnx"
        )
        self.voice_path = path
        self.sample_rate = 22050
        self._voice = None
        self._lock = asyncio.Lock()

    def _load(self) -> PiperVoice:
        if self._voice is None:
            if not os.path.exists(self.voice_path):
                raise FileNotFoundError(
                    f"Piper voice not found at {self.voice_path}. "
                    f"Download it with: python -m piper.download_voices "
                    f"{os.path.basename(self.voice_path)[:-5]} --data-dir "
                    f"{os.path.dirname(self.voice_path)}"
                )
            self._voice = PiperVoice.load(self.voice_path)
            self.sample_rate = self._voice.config.sample_rate
        return self._voice

    async def warmup(self) -> None:
        await asyncio.to_thread(self._load)

    async def synthesize(self, text: str) -> bytes:
        """
        Synthesizes text and returns WAV bytes (16-bit mono PCM).
        """
        if not text or not text.strip():
            return b""

        async with self._lock:
            def _run() -> bytes:
                voice = self._load()
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wf:
                    voice.synthesize_wav(text, wf)
                return buf.getvalue()

            return await asyncio.to_thread(_run)
