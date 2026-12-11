"""Tests de orchestrator.py: el ensamblado del turno completo."""

import io
import wave
from unittest.mock import AsyncMock, MagicMock

import orchestrator
from orchestrator import SAMPLE_RATE, VoiceAgent, pcm_to_wav


class TestPcmToWav:
    def test_header_correcto(self):
        data = pcm_to_wav(b"\x00\x01" * 100)
        with wave.open(io.BytesIO(data)) as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == SAMPLE_RATE

    def test_conserva_los_samples(self):
        pcm = b"\x01\x02\x03\x04" * 50
        data = pcm_to_wav(pcm)
        with wave.open(io.BytesIO(data)) as wf:
            assert wf.readframes(wf.getnframes()) == pcm

    def test_audio_vacio(self):
        data = pcm_to_wav(b"")
        with wave.open(io.BytesIO(data)) as wf:
            assert wf.getnframes() == 0


def build_agent():
    """Agente con las tres etapas mockeadas.

    Se salta __init__ (VoiceAgent.__new__) para no crear un cliente OpenAI real.
    """
    ag = VoiceAgent.__new__(VoiceAgent)
    ag.stt = MagicMock(
        transcribe=AsyncMock(return_value="hola"),
        warmup=AsyncMock(),
    )
    ag.llm = MagicMock(respond=AsyncMock(return_value="respuesta"))
    ag.tts = MagicMock(
        synthesize=AsyncMock(return_value=b"RIFFfake"),
        warmup=AsyncMock(),
    )
    return ag


class TestHandleUtterance:
    async def test_devuelve_tres_campos(self):
        ag = build_agent()
        user, reply, audio = await ag.handle_utterance(b"\x00\x00" * 1000)
        assert (user, reply, audio) == ("hola", "respuesta", b"RIFFfake")

    async def test_pasa_wav_al_stt(self):
        ag = build_agent()
        await ag.handle_utterance(b"\x00\x00" * 1000)
        enviado = ag.stt.transcribe.call_args[0][0]
        with wave.open(io.BytesIO(enviado)) as wf:
            assert wf.getframerate() == SAMPLE_RATE

    async def test_cadena_stt_llm_tts(self):
        ag = build_agent()
        await ag.handle_utterance(b"\x00\x00" * 100)
        assert ag.stt.transcribe.await_count == 1
        ag.llm.respond.assert_awaited_once_with("hola")
        ag.tts.synthesize.assert_awaited_once_with("respuesta")

    async def test_transcripcion_vacia_corta_la_cadena(self):
        """Sin texto no hay respuesta: no debe llamar al LLM ni al TTS."""
        ag = build_agent()
        ag.stt.transcribe = AsyncMock(return_value="")
        assert await ag.handle_utterance(b"\x00\x00" * 100) == ("", "", b"")
        ag.llm.respond.assert_not_awaited()
        ag.tts.synthesize.assert_not_awaited()

    async def test_transcripcion_con_solo_espacios_corta(self):
        ag = build_agent()
        ag.stt.transcribe = AsyncMock(return_value="   \n ")
        assert await ag.handle_utterance(b"\x00\x00" * 100) == ("", "", b"")
        ag.llm.respond.assert_not_awaited()

    async def test_audio_de_respuesta_vacio_no_falla(self):
        ag = build_agent()
        ag.tts.synthesize = AsyncMock(return_value=b"")
        user, reply, audio = await ag.handle_utterance(b"\x00\x00" * 100)
        assert audio == b"" and user == "hola"


class TestWarmup:
    async def test_prepara_stt_y_tts(self):
        ag = build_agent()
        await ag.warmup()
        ag.stt.warmup.assert_awaited_once()
        ag.tts.warmup.assert_awaited_once()
