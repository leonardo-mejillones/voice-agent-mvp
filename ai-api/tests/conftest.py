"""Fixtures compartidas.

Regla de la suite: los tests NO cargan los modelos reales (Whisper pesa
~460 MB y Piper ~63 MB). Se mockean las fronteras externas y se usan WAVs
pequeños de `tests/fixtures/`, generados con Piper una sola vez.
"""

import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_RATE = 16000
FRAME_BYTES = 640  # webrtcvad: 20 ms a 16 kHz mono 16-bit


# --------------------------------------------------------------------------
# Audio
# --------------------------------------------------------------------------

def read_wav_pcm(path: Path) -> bytes:
    """PCM crudo (sin header) de un WAV mono 16-bit."""
    with wave.open(str(path), "rb") as wf:
        assert wf.getnchannels() == 1, "los fixtures deben ser mono"
        assert wf.getsampwidth() == 2, "los fixtures deben ser 16-bit"
        assert wf.getframerate() == SAMPLE_RATE, "los fixtures deben estar a 16 kHz"
        return wf.readframes(wf.getnframes())


@pytest.fixture
def speech_pcm() -> bytes:
    """"Hola, que hora es?" sintetizado con Piper, a 16 kHz mono."""
    return read_wav_pcm(FIXTURES / "hola_que_hora_es.wav")


@pytest.fixture
def silence_pcm() -> bytes:
    """1 s de silencio a 16 kHz mono."""
    return read_wav_pcm(FIXTURES / "silencio_1s.wav")


@pytest.fixture
def feed(speech_pcm, silence_pcm):
    """Alimenta un VAD con audio en chunks de 20 ms y devuelve el turno.

    Replica lo que hace el navegador: chunks de `chunk_bytes`bytes seguidos
    de silencio suficiente para disparar `speech_end`.
    """
    def _feed(vad, audio: bytes, chunk_bytes: int = FRAME_BYTES, tail_silence: bytes = None):
        tail = silence_pcm if tail_silence is None else tail_silence
        payload = audio + tail
        for i in range(0, len(payload), chunk_bytes):
            result = vad.process(payload[i : i + chunk_bytes])
            if result["event"] == "speech_end":
                return result["audio"]
        return None

    return _feed


# --------------------------------------------------------------------------
# Mocks del LLM
# --------------------------------------------------------------------------

def make_tool_call(name: str, arguments: str, call_id: str = "call_1"):
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def make_response(content=None, tool_calls=None):
    """Construye un objeto con la misma forma que devuelve el SDK de OpenAI."""
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content, tool_calls=tool_calls)
            )
        ]
    )


@pytest.fixture
def mock_openai(monkeypatch):
    """Parchea AsyncOpenAI. Usar `mock_openai.create` como AsyncMock.

    Ejemplo:
        mock_openai.create.side_effect = [make_response("hola")]
    """
    create = AsyncMock()
    client = MagicMock()
    client.chat.completions.create = create
    monkeypatch.setattr("pipeline.llm.AsyncOpenAI", MagicMock(return_value=client))
    return SimpleNamespace(create=create, client=client)


# --------------------------------------------------------------------------
# Mocks de STT
# --------------------------------------------------------------------------

@pytest.fixture
def mock_whisper(monkeypatch):
    """Parchea WhisperModel. `mock_whisper.transcribe` devuelve el texto."""
    transcribe = MagicMock(return_value=([], SimpleNamespace()))
    model = MagicMock()
    model.transcribe = transcribe
    load = MagicMock(return_value=model)
    monkeypatch.setattr("pipeline.stt.WhisperModel", load)
    return SimpleNamespace(load=load, model=model, transcribe=transcribe)


# --------------------------------------------------------------------------
# Mocks de TTS
# --------------------------------------------------------------------------

@pytest.fixture
def mock_piper(monkeypatch, tmp_path):
    """Parchea PiperVoice. Escribe un WAV real para poder parsearlo."""
    model = tmp_path / "voz_test.onnx"
    model.write_bytes(b"fake")

    class FakeVoice:
        def __init__(self):
            self.config = SimpleNamespace(sample_rate=22050)
            self.calls = []

        def synthesize_wav(self, text, wave_file):
            self.calls.append(text)
            wave_file.setnchannels(1)
            wave_file.setsampwidth(2)
            wave_file.setframerate(22050)
            # 1 s de audio, suficiente para que el WAV sea válido
            wave_file.writeframes(b"\x00\x01" * 22050)

    voice = FakeVoice()
    monkeypatch.setattr("pipeline.tts.PiperVoice", SimpleNamespace(load=MagicMock(return_value=voice)))
    return SimpleNamespace(model_path=model, voice=voice, load=MagicMock())
