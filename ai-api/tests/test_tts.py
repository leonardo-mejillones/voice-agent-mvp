"""Tests de pipeline/tts.py con PiperVoice simulado."""

import io
import wave

import pytest

from pipeline.tts import DEFAULT_VOICE, PiperTTS



def test_nombre_de_voz_resuelve_a_ruta(mock_piper, monkeypatch, tmp_path):
    """Un nombre sin .onnx se resuelve contra PIPER_VOICES_DIR."""
    monkeypatch.setenv("PIPER_VOICE", "es_ES-davefx-medium")
    monkeypatch.setenv("PIPER_VOICES_DIR", str(tmp_path))
    tts = PiperTTS()
    assert tts.voice_path.endswith("es_ES-davefx-medium.onnx")
    assert str(tmp_path) in tts.voice_path


def test_ruta_explicita_se_respeta(mock_piper, tmp_path):
    ruta = str(tmp_path / "custom.onnx")
    assert PiperTTS(voice_path=ruta).voice_path == ruta


def test_voz_por_defecto(mock_piper, monkeypatch):
    monkeypatch.delenv("PIPER_VOICE", raising=False)
    monkeypatch.delenv("PIPER_VOICES_DIR", raising=False)
    assert DEFAULT_VOICE in PiperTTS().voice_path


class TestSintesis:
    async def test_devuelve_wav_valido(self, mock_piper, tmp_path, monkeypatch):
        monkeypatch.setenv("PIPER_VOICE", str(tmp_path / "voz_test.onnx"))
        audio = await PiperTTS().synthesize("Hola")
        assert audio[:4] == b"RIFF"
        assert audio[8:12] == b"WAVE"
        with wave.open(io.BytesIO(audio)) as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2

    async def test_texto_vacio_no_sintetiza(self, mock_piper, tmp_path, monkeypatch):
        monkeypatch.setenv("PIPER_VOICE", str(tmp_path / "voz_test.onnx"))
        tts = PiperTTS()
        assert await tts.synthesize("") == b""
        assert await tts.synthesize("   ") == b""
        assert mock_piper.voice.calls == []

    async def test_pasa_el_texto_a_piper(self, mock_piper, tmp_path, monkeypatch):
        monkeypatch.setenv("PIPER_VOICE", str(tmp_path / "voz_test.onnx"))
        await PiperTTS().synthesize("Son las tres")
        assert mock_piper.voice.calls == ["Son las tres"]


class TestErrores:
    async def test_voz_inexistente_da_error_util(self, mock_piper, tmp_path, monkeypatch):
        """El mensaje debe decir cómo se arregla, no solo 'FileNotFoundError'."""
        monkeypatch.setenv("PIPER_VOICE", str(tmp_path / "no_existe.onnx"))
        with pytest.raises(FileNotFoundError) as exc:
            await PiperTTS().synthesize("hola")
        mensaje = str(exc.value)
        assert "no_existe" in mensaje
        assert "download_voices" in mensaje, "no explica cómo resolverlo"

    def test_no_carga_el_modelo_al_construir(self, mock_piper, tmp_path, monkeypatch):
        monkeypatch.setenv("PIPER_VOICE", str(tmp_path / "no_existe.onnx"))
        PiperTTS()  # no debe fallar todavía
        assert mock_piper.load.call_count == 0
