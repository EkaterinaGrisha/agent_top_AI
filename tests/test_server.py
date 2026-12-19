import asyncio
import importlib.util
from pathlib import Path

import pytest
import requests
from fastmcp import Client

spec = importlib.util.spec_from_file_location("mcp_server", Path(__file__).resolve().parent.parent / "mcp-server.py")
mcp_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp_server)

GEO_OK = {"results": [{"name": "Paris", "country": "France", "latitude": 48.85, "longitude": 2.35}]}
WEATHER_OK = {"current_weather": {"temperature": 11.6, "windspeed": 17.1}}


class FakeResponse:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Server Error")


def call(tool, **args):
    async def run():
        async with Client(mcp_server.server) as client:
            return await client.call_tool(tool, args, raise_on_error=False)

    result = asyncio.run(run())
    return result.is_error, result.content[0].text


def fake_get(monkeypatch, *responses):
    queue = iter(responses)

    def get(*args, **kwargs):
        item = next(queue)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(mcp_server.requests, "get", get)


@pytest.mark.parametrize("value, src, dst, expected", [
    (100, "C", "F", "212.0 °F"),
    (-40, "F", "C", "-40.0 °C"),
    (0, "K", "C", "-273.15 °C"),
    (36.6, "C", "K", "309.75 K"),
])
def test_convert_temperature(value, src, dst, expected):
    assert call("convert_temperature", value=value, from_unit=src, to_unit=dst) == (False, f"{float(value)} {mcp_server.UNIT_LABELS[src]} = {expected}")


def test_convert_below_absolute_zero():
    is_error, text = call("convert_temperature", value=-300, from_unit="C", to_unit="K")
    assert is_error and "абсолютного нуля" in text


def test_convert_unknown_unit():
    is_error, _ = call("convert_temperature", value=20, from_unit="celsius", to_unit="F")
    assert is_error


def test_weather_ok(monkeypatch):
    fake_get(monkeypatch, FakeResponse(GEO_OK), FakeResponse(WEATHER_OK))
    assert call("get_weather", city=" paris ") == (False, "Погода в Paris (France): 11.6°C, ветер 17.1 км/ч")


@pytest.mark.parametrize("city, message", [("", "Не указан город"), ("123", "не похоже на название")])
def test_weather_bad_input(city, message):
    is_error, text = call("get_weather", city=city)
    assert is_error and message in text


@pytest.mark.parametrize("responses, message", [
    ([FakeResponse({"generationtime_ms": 0.1})], "не найден"),
    ([requests.Timeout()], "не ответил"),
    ([requests.ConnectionError("нет сети")], "Ошибка запроса"),
    ([FakeResponse({}, status=500)], "500"),
    ([FakeResponse(GEO_OK), FakeResponse({"reason": "Latitude must be in range", "error": True})], "current_weather"),
])
def test_weather_api_errors(monkeypatch, responses, message):
    fake_get(monkeypatch, *responses)
    is_error, text = call("get_weather", city="Paris")
    assert is_error and message in text
