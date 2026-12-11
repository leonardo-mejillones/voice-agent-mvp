"""Tests de pipeline/llm.py against a mocked OpenAI-compatible LLM client.

No real LLM is called: lo que importa acá es el loop de tool calling,
el manejo del historial y el recorte.
"""

from pipeline.llm import MAX_HISTORY, SYSTEM_PROMPT, VoiceLLM

from conftest import make_response, make_tool_call


class TestConfiguracion:
    def test_usa_el_endpoint_llm(self, mock_openai, monkeypatch):
        monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
        VoiceLLM()
        assert mock_openai.client  # el mock se construyó

    def test_historial_arranca_con_el_system_prompt(self, mock_openai):
        llm = VoiceLLM()
        assert llm.history[0] == {"role": "system", "content": SYSTEM_PROMPT}


class TestRespuestaSimple:
    async def test_devuelve_el_contenido(self, mock_openai):
        mock_openai.create.return_value = make_response("Hola, son las tres.")
        assert await VoiceLLM().respond("¿qué hora es?") == "Hola, son las tres."

    async def test_elimina_espacios(self, mock_openai):
        mock_openai.create.return_value = make_response("  con espacios  \n")
        assert await VoiceLLM().respond("hola") == "con espacios"

    async def test_content_none_devuelve_vacio(self, mock_openai):
        mock_openai.create.return_value = make_response(None)
        assert await VoiceLLM().respond("hola") == ""

    async def test_pasa_el_system_prompt_al_modelo(self, mock_openai):
        # llm.py pasa `self.history` por referencia, así que hay que copiarlo
        # en el momento de la llamada: después el historial crece.
        vistos = []

        async def _record(**kwargs):
            vistos.append([dict(m) for m in kwargs["messages"]])
            return make_response("ok")

        mock_openai.create.side_effect = _record
        await VoiceLLM().respond("hola")
        assert vistos[0][0]["role"] == "system"
        assert vistos[0][-1] == {"role": "user", "content": "hola"}

    async def test_pasa_herramientas(self, mock_openai):
        mock_openai.create.return_value = make_response("ok")
        await VoiceLLM().respond("hola")
        assert len(mock_openai.create.call_args.kwargs["tools"]) == 2


class TestToolCalling:
    async def test_ejecuta_la_tool_y_vuelve_a_consultar(self, mock_openai):
        mock_openai.create.side_effect = [
            make_response(tool_calls=[make_tool_call("get_current_time", "{}")]),
            make_response("Son las 15:00."),
        ]
        r = await VoiceLLM().respond("¿qué hora es?")
        assert r == "Son las 15:00."
        assert mock_openai.create.await_count == 2

    async def test_pasa_el_resultado_de_la_tool_al_modelo(self, mock_openai):
        mock_openai.create.side_effect = [
            make_response(tool_calls=[make_tool_call("get_current_time", "{}")]),
            make_response("Son las 15:00."),
        ]
        await VoiceLLM().respond("¿qué hora es?")
        mensajes = mock_openai.create.call_args.kwargs["messages"]
        tool_msgs = [m for m in mensajes if m["role"] == "tool"]
        assert len(tool_msgs) == 1
        assert tool_msgs[0]["tool_call_id"] == "call_1"

    async def test_guardia_de_3_iteraciones(self, mock_openai):
        """Un modelo que pide tools en bucle no debe colgarse."""
        mock_openai.create.return_value = make_response(
            tool_calls=[make_tool_call("get_current_time", "{}")]
        )
        r = await VoiceLLM().respond("bucle")
        assert r == "Sorry, I couldn't process that."
        assert mock_openai.create.await_count == 3

    async def test_varias_tools_en_un_turno(self, mock_openai):
        mock_openai.create.side_effect = [
            make_response(tool_calls=[
                make_tool_call("get_current_time", "{}", "c1"),
                make_tool_call("get_current_time", "{}", "c2"),
            ]),
            make_response("Listo."),
        ]
        r = await VoiceLLM().respond("schedule something")
        assert r == "Listo."
        mensajes = mock_openai.create.call_args.kwargs["messages"]
        assert len([m for m in mensajes if m["role"] == "tool"]) == 2

    async def test_tool_desconocida_no_revienta(self, mock_openai):
        mock_openai.create.side_effect = [
            make_response(tool_calls=[make_tool_call("inexistente", "{}")]),
            make_response("No pude hacer eso."),
        ]
        assert await VoiceLLM().respond("x") == "No pude hacer eso."


class TestHistorial:
    async def test_acumula_user_y_assistant(self, mock_openai):
        mock_openai.create.return_value = make_response("ok")
        llm = VoiceLLM()
        await llm.respond("hola")
        assert [m["role"] for m in llm.history] == ["system", "user", "assistant"]

    async def test_recorta_a_max_history(self, mock_openai):
        mock_openai.create.return_value = make_response("ok")
        llm = VoiceLLM()
        for i in range(20):
            await llm.respond(f"mensaje {i}")
        assert len(llm.history) <= MAX_HISTORY + 1

    async def test_el_recorte_conserva_el_system_prompt(self, mock_openai):
        mock_openai.create.return_value = make_response("ok")
        llm = VoiceLLM()
        for i in range(20):
            await llm.respond(f"mensaje {i}")
        assert llm.history[0]["role"] == "system"
        assert llm.history[0]["content"] == SYSTEM_PROMPT

    async def test_el_historial_crece_entre_turnos(self, mock_openai):
        mock_openai.create.side_effect = [
            make_response("uno"),
            make_response("dos"),
        ]
        llm = VoiceLLM()
        await llm.respond("a")
        await llm.respond("b")
        contenidos = [m.get("content") for m in llm.history]
        assert "a" in contenidos and "dos" in contenidos
