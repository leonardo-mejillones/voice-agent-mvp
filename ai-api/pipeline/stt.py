import os
import asyncio
import io

from faster_whisper import WhisperModel

# faster-whisper has no async support: release the GIL inside a thread
# to avoid blocking the FastAPI event loop while transcribing.
class LocalSTT:
    """
    Local transcription with faster-whisper (CTranslate2, CPU).
    Model loads once at startup; inference runs in a
    thread pool to avoid blocking the event loop.
    """

    def __init__(self, model_size: str | None = None, device: str = "cpu", compute_type: str = "int8"):
        self.model_size = model_size or os.getenv("WHISPER_MODEL", "small")
        self.language = os.getenv("WHISPER_LANGUAGE", "en")
        # int8 on CPU is fastest; on Apple Silicon 'auto'
        # resolves available Accelerate/NEON capabilities.
        self.device = device
        self.compute_type = compute_type
        self._model = None
        self._lock = asyncio.Lock()

    def _load(self) -> WhisperModel:
        if self._model is None:
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    async def warmup(self) -> None:
        await asyncio.to_thread(self._load)

    async def transcribe(self, wav_bytes: bytes) -> str:
        """
        Receives WAV (16k mono PCM) and returns transcribed text.
        """
        if not wav_bytes:
            return ""

        # Serialize: WhisperModel is not thread-safe for concurrent inference;
        # in an MVP VAD already serializes turns anyway.
        async with self._lock:
            def _run() -> str:
                model = self._load()
                segments, _info = model.transcribe(
                    io.BytesIO(wav_bytes),
                    language=self.language,
                    beam_size=1,
                    vad_filter=True,
                    condition_on_previous_text=False,
                )
                return " ".join(s.text for s in segments).strip()

            return await asyncio.to_thread(_run)
