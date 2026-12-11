"""Tests de pipeline/stt.py con WhisperModel simulado.

Cargar el modelo real son ~460 MB, así que aquí se verifica la lógica
(ensamblado de segmentos, flags, audio vacío), no la transcripción.
"""

import io
import wave
from types import SimpleNamespace

from pipeline.stt import LocalSTT

from conftest import SAMPLE_RATE


def wav_bytes(seconds: float = 0.5, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * int(seconds * sample_rate))
    return buf.getvalue()


def segments(*texts):
    return [SimpleNamespace(text=t) for t in texts]


class TestCarga:
    def test_no_carga_al_construir(self, mock_whisper):
        """Construir no debe cargar pesos: lo hace warmup()."""
        LocalSTT()
        assert mock_whisper.model.transcribe.call_count == 0

    async def test_warmup_carga_el_modelo(self, mock_whisper):
        stt = LocalSTT()
        await stt.warmup()
        assert mock_whisper.load.call_count == 1

    async def test_carga_una_sola_vez(self, mock_whisper):
        stt = LocalSTT()
        await stt.warmup()
        await stt.transcribe(wav_bytes())
        await stt.transcribe(wav_bytes())
        assert mock_whisper.load.call_count == 1


class TestTranscripcion:
    async def test_une_los_segmentos(self, mock_whisper):
        mock_whisper.transcribe.return_value = (segments("Hola,", "qué hora es"), None)
        assert await LocalSTT().transcribe(wav_bytes()) == "Hola, qué hora es"

    async def test_unir_con_espacio_entre_segmentos(self, mock_whisper):
        mock_whisper.transcribe.return_value = (segments("uno", "dos", "tres"), None)
        assert await LocalSTT().transcribe(wav_bytes()) == "uno dos tres"

    async def test_quita_espacios_sobrantes(self, mock_whisper):
        mock_whisper.transcribe.return_value = (segments("  hola  "), None)
        assert await LocalSTT().transcribe(wav_bytes()) == "hola"

    async def test_audio_vacio_no_llama_al_modelo(self, mock_whisper):
        assert await LocalSTT().transcribe(b"") == ""
        assert mock_whisper.transcribe.call_count == 0

    async def test_sin_segmentos_devuelve_vacio(self, mock_whisper):
        mock_whisper.transcribe.return_value = ([], None)
        assert await LocalSTT().transcribe(wav_bytes()) == ""


class TestParametros:
    async def test_manda_el_idioma_configurado(self, mock_whisper, monkeypatch):
        monkeypatch.setenv("WHISPER_LANGUAGE", "es")
        mock_whisper.transcribe.return_value = (segments("x"), None)
        await LocalSTT().transcribe(wav_bytes())
        assert mock_whisper.transcribe.call_args.kwargs["language"] == "es"

    async def test_default_language_is_english(self, mock_whisper, monkeypatch):
        monkeypatch.delenv("WHISPER_LANGUAGE", raising=False)
        mock_whisper.transcribe.return_value = (segments("x"), None)
        await LocalSTT().transcribe(wav_bytes())
        assert mock_whisper.transcribe.call_args.kwargs["language"] == "en"

    async def test_usa_beam_size_1_para_baja_latencia(self, mock_whisper):
        mock_whisper.transcribe.return_value = (segments("x"), None)
        await LocalSTT().transcribe(wav_bytes())
        assert mock_whisper.transcribe.call_args.kwargs["beam_size"] == 1

    async def test_no_condiciona_al_texto_previo(self, mock_whisper):
        """condition_on_previous_text causaría bucles con audio repetitivo."""
        mock_whisper.transcribe.return_value = (segments("x"), None)
        await LocalSTT().transcribe(wav_bytes())
        assert mock_whisper.transcribe.call_args.kwargs["condition_on_previous_text"] is False
