"""Tests de tools.py -- funciones que el LLM puede invocar."""

import json
from datetime import datetime

import pytest

import core_api_client
from tools import TOOLS_SPEC, execute_tool, get_current_time


class TestSpec:
    def test_tiene_las_tools_esperadas(self):
        names = {t["function"]["name"] for t in TOOLS_SPEC}
        assert names == {"get_current_time", "get_daily_sales_report"}

    def test_spec_en_formato_openai(self):
        for tool in TOOLS_SPEC:
            assert tool["type"] == "function"
            assert "name" in tool["function"]
            assert "description" in tool["function"]
            assert tool["function"]["parameters"]["type"] == "object"


    def test_daily_sales_declara_required(self):
        spec = next(t for t in TOOLS_SPEC if t["function"]["name"] == "get_daily_sales_report")
        assert spec["function"]["parameters"]["required"] == ["date"]


class TestFunciones:
    def test_get_current_time_devuelve_iso(self):
        valor = get_current_time()
        datetime.fromisoformat(valor)  # no debe lanzar



class TestExecuteTool:
    async def test_llamada_valida(self):
        r = await execute_tool("get_current_time", "{}")
        datetime.fromisoformat(r)

    async def test_argumentos_vacios_en_tool_sin_params(self):
        assert await execute_tool("get_current_time", "") != ""


    async def test_tool_inexistente_devuelve_error_no_revienta(self):
        assert (await execute_tool("no_existe", "{}")).startswith("Error")

    async def test_json_malformado_devuelve_error(self):
        r = await execute_tool("get_current_time", "{no es json")
        assert r.startswith("Error")

    @pytest.mark.parametrize("args", [
        json.dumps({}),                         # missing date
        json.dumps({"campo_inesperado": 1}),   # missing date
        json.dumps({"title": "x"}),             # missing date
    ])
    async def test_argumentos_invalidos_devuelve_error(self, args):
        r = await execute_tool("get_daily_sales_report", args)
        assert r.startswith("Error")

    async def test_error_por_excepcion_no_escapa(self):
        """Si una tool revienta, execute_tool la contiene."""
        import tools

        def explota():
            raise RuntimeError("boom")

        original = tools.TOOL_REGISTRY["get_current_time"]
        tools.TOOL_REGISTRY["get_current_time"] = explota
        try:
            r = await execute_tool("get_current_time", "{}")
            assert r.startswith("Error")
            assert r == "Error executing tool."
        finally:
            tools.TOOL_REGISTRY["get_current_time"] = original

    async def test_daily_sales_report_usa_core_api(self, monkeypatch):
        async def fake_get_daily_sales(date):
            assert date == "2026-08-22"
            return "Ventas del 2026-08-22: 3 transacciones, 5 unidades vendidas, total 1200."

        monkeypatch.setattr("tools.get_daily_sales", fake_get_daily_sales)
        r = await execute_tool("get_daily_sales_report", json.dumps({"date": "2026-08-22"}))
        assert "2026-08-22" in r
        assert "1200" in r


class TestCoreApiClient:
    def test_formatea_reporte_con_ventas(self):
        text = core_api_client.format_daily_sales_for_voice(
            {"date": "2026-08-22", "transactions": 2, "unitsSold": 3, "totalSales": 1500.5}
        )
        assert "2026-08-22" in text
        assert "2 transactions" in text
        assert "1500.5" in text

    def test_formatea_reporte_sin_ventas(self):
        text = core_api_client.format_daily_sales_for_voice(
            {"date": "2026-08-22", "transactions": 0, "unitsSold": 0, "totalSales": 0}
        )
        assert "No sales recorded" in text

    async def test_rechaza_fecha_invalida(self):
        text = await core_api_client.get_daily_sales("22/08/2026")
        assert "format" in text.lower()

    async def test_consulta_endpoint_correcto(self, monkeypatch):
        captured = {}

        class FakeResponse:
            content = b"{}"

            def raise_for_status(self):
                return None

            def json(self):
                return {"date": "2026-08-22", "transactions": 1, "unitsSold": 2, "totalSales": 99}

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def get(self, url, params=None, headers=None):
                captured["url"] = url
                captured["params"] = params
                return FakeResponse()

        monkeypatch.setenv("CORE_API_BASE_URL", "https://core-api.example.com/")
        monkeypatch.setattr(core_api_client.httpx, "AsyncClient", FakeAsyncClient)

        text = await core_api_client.get_daily_sales("2026-08-22")
        assert captured["url"] == "https://core-api.example.com/api/reports/sales/daily"
        assert captured["params"] == {"date": "2026-08-22"}
        assert "2026-08-22" in text

