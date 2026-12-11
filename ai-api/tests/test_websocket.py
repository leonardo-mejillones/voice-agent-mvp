"""Tests de integración del WebSocket: navegador -> VAD -> pipeline.

El agente va mockeado, así que estos tests verifican el *cableado* de
app.py (qué se envía, en qué orden, qué no se envía) sin cargar modelos.
"""

import io
import json
import queue
import threading
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

import app as app_module
from orchestrator import VoiceAgent
from pipeline.llm import VoiceLLM

from conftest import FRAME_BYTES, make_response

RECV_TIMEOUT = 5.0


@pytest.fixture
def client(monkeypatch):
    """TestClient con el agente mockeado (evita cargar Whisper y Piper)."""
    agent = MagicMock()
    agent.warmup = AsyncMock()
    agent.handle_utterance = AsyncMock(return_value=("hola", "son las tres", b"RIFFfake"))
    monkeypatch.setattr(app_module, "agent", agent)
    monkeypatch.setenv("AI_API_AUTH_TOKEN", "test-token")
    monkeypatch.setenv("AI_WS_REQUIRE_ORIGIN", "false")
    app_module.llm_rate_limiter._windows.clear()
    app_module.llm_rate_limiter._daily.clear()
    app_module.ws_rate_limiter._windows.clear()
    app_module.ws_rate_limiter._daily.clear()
    with TestClient(app_module.app) as c:
        c.agent = agent
        yield c


def stream(ws, audio, tail_silence=b"", chunk_bytes=FRAME_BYTES):
    payload = audio + tail_silence
    for i in range(0, len(payload), chunk_bytes):
        ws.send_bytes(payload[i : i + chunk_bytes])


def receive_within(ws, timeout=RECV_TIMEOUT):
    """Lee un mensaje con timeout. Devuelve None si el servidor no manda nada.

    `TestClient.receive()` bloquea para siempre cuando el servidor está en
    silencio, así que las aserciones negativas ("no llega nada") necesitan esto.
    Devuelve ("text", str) | ("bytes", bytes) | None.
    """
    box = queue.Queue(maxsize=1)

    def _read():
        try:
            box.put(ws.receive())
        except BaseException as exc:  # noqa: BLE001 - se re-emite al test
            box.put(exc)

    threading.Thread(target=_read, daemon=True).start()
    try:
        msg = box.get(timeout=timeout)
    except queue.Empty:
        return None
    if isinstance(msg, BaseException):
        raise msg
    if msg.get("type") != "websocket.send":
        return None  # cierre u otro frame
    if "text" in msg:
        return ("text", msg["text"])
    return ("bytes", msg["bytes"])


@pytest.mark.integration
class TestFlujoFeliz:
    def test_responde_json_luego_audio(self, client, speech_pcm, silence_pcm):
        with client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as ws:
            stream(ws, speech_pcm, silence_pcm)
            msg = ws.receive_json()
            audio = ws.receive_bytes()

        assert msg["type"] == "transcript"
        assert msg["user"] == "hola"
        assert msg["assistant"] == "son las tres"
        assert audio == b"RIFFfake"

    def test_el_json_llega_antes_que_el_audio(self, client, speech_pcm, silence_pcm):
        """El frontend necesita el texto para el log antes de sonar nada."""
        with client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as ws:
            stream(ws, speech_pcm, silence_pcm)
            primero = receive_within(ws)
        assert primero is not None
        assert primero[0] == "text", "el primer frame no fue el JSON"

    def test_entrega_el_turno_completo_al_agente(self, client, speech_pcm, silence_pcm):
        """Regresión: el VAD debe mandar todo el turno, no el último chunk."""
        with client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as ws:
            stream(ws, speech_pcm, silence_pcm)
            ws.receive_json()
            ws.receive_bytes()
        enviado = client.agent.handle_utterance.call_args[0][0]
        assert len(enviado) >= len(speech_pcm)


@pytest.mark.integration
class TestCasosSinRespuesta:
    """Cubre las ramas `if user_text:` y `if reply_audio:` de app.py:52-60."""

    def test_no_llega_nada_si_nadie_habla(self, client, silence_pcm):
        with client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as ws:
            stream(ws, b"", silence_pcm)
            assert receive_within(ws) is None
        assert client.agent.handle_utterance.await_count == 0

    def test_no_llega_nada_si_no_entendio(self, client, speech_pcm, silence_pcm):
        """Transcripción vacía: el server no debe mandar ni JSON ni audio."""
        client.agent.handle_utterance = AsyncMock(return_value=("", "", b""))
        with client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as ws:
            stream(ws, speech_pcm, silence_pcm)
            assert receive_within(ws) is None

    def test_manda_json_pero_no_audio_vacio(self, client, speech_pcm, silence_pcm):
        """Si el TTS no devolvió nada, solo viaja el JSON."""
        client.agent.handle_utterance = AsyncMock(return_value=("hola", "texto", b""))
        with client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as ws:
            stream(ws, speech_pcm, silence_pcm)
            primero = receive_within(ws)
            assert primero is not None and primero[0] == "text"
            assert json.loads(primero[1])["type"] == "transcript"
            assert receive_within(ws) is None, "mandó audio vacío como frame binario"


@pytest.mark.integration
class TestAislamiento:
    def test_cada_conexion_crea_su_vad(self, client, speech_pcm, silence_pcm):
        """Dos conexiones no deben compartir el estado del VAD.

        A recibe medio turno y nada de silencio: no debe cerrar turno.
        """
        with client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as a, client.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as b:
            stream(a, speech_pcm[: len(speech_pcm) // 2])  # sin silencio
            stream(b, speech_pcm, silence_pcm)
            b.receive_json()
            b.receive_bytes()
        assert client.agent.handle_utterance.await_count == 1

    def test_warmup_se_llama_al_arrancar(self, client):
        assert client.agent.warmup.await_count == 1


@pytest.fixture
def client_real_llm(monkeypatch, mock_openai):
    """Cliente con el VoiceLLM real (OpenAI mockeado) y STT/TTS mockeados.

    Necesario para observar el historial real; con un agente enteramente
    mockeado la fuga de datos sería invisible.
    """
    agent = VoiceAgent.__new__(VoiceAgent)
    agent.stt = MagicMock(
        transcribe=AsyncMock(return_value="hola"),
        warmup=AsyncMock(),
    )
    agent.llm = VoiceLLM()
    agent.tts = MagicMock(
        synthesize=AsyncMock(return_value=b"RIFFfake"),
        warmup=AsyncMock(),
    )
    mock_openai.create.return_value = make_response("Entendido.")
    monkeypatch.setattr(app_module, "agent", agent)
    monkeypatch.setenv("AI_API_AUTH_TOKEN", "test-token")
    monkeypatch.setenv("AI_WS_REQUIRE_ORIGIN", "false")
    app_module.llm_rate_limiter._windows.clear()
    app_module.llm_rate_limiter._daily.clear()
    app_module.ws_rate_limiter._windows.clear()
    app_module.ws_rate_limiter._daily.clear()
    with TestClient(app_module.app) as c:
        c.agent = agent
        yield c


@pytest.mark.integration
def test_historial_no_se_filtra_entre_conexiones(client_real_llm, speech_pcm, silence_pcm):
    """El historial es por conexión: lo que dijo A no puede llegarle al modelo de B."""
    c = client_real_llm
    # El mock_openai lo crea el fixture client_real_llm vía la cadena; accedemos al
    # AsyncOpenAI parcheado en pipeline.llm para inspeccionar los mensajes enviados.
    import pipeline.llm as llm_module

    create_mock = llm_module.AsyncOpenAI.return_value.chat.completions.create
    create_mock.reset_mock()
    create_mock.side_effect = [
        make_response("Entendido, Ana."),
        make_response("No sé cómo te llamas."),
    ]

    def stt_que_sigue_al_agente(frase):
        async def _t(wav):
            return frase
        return _t

    with c.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as a:
        c.agent.stt.transcribe = stt_que_sigue_al_agente("me llamo Ana")
        stream(a, speech_pcm, silence_pcm)
        a.receive_json()
        a.receive_bytes()

    with c.websocket_connect("/ws", subprotocols=["voice-agent", "auth.test-token"]) as b:
        c.agent.stt.transcribe = stt_que_sigue_al_agente("¿cómo me llamo?")
        stream(b, speech_pcm, silence_pcm)
        b.receive_json()
        b.receive_bytes()

    assert create_mock.await_count == 2
    mensajes_b = create_mock.call_args_list[1].kwargs["messages"]
    assert not any("Ana" in str(m.get("content", "")) for m in mensajes_b), (
        "el historial de la conexión A llegó a la B"
    )
