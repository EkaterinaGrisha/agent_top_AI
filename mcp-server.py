import re
from pathlib import Path
from typing import Literal

import requests
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from src.utils.secrets import is_stdio


DATA_DIR = Path(__file__).resolve().parent / "src" / "data"
ABSOLUTE_ZERO = {"C": -273.15, "F": -459.67, "K": 0.0}
UNIT_LABELS = {"C": "°C", "F": "°F", "K": "K"}

server = FastMCP(name='Topic Experiment')


@server.prompt()
def explain_topic(topic : str) -> str:
    "Генерирует промпт для объяснения темы в дружелюбной манере"
    return f"Can you explain {topic} in a beginner friendly manner with simple wordings and no technical jargon. Include Concept & Examples."


@server.prompt()
def explain_topic_ru(topic: str) -> str:
    "Объяснение темы на русском: определение, аналогия и пример, не больше 150 слов"
    return (
        f"Объясни тему «{topic}» на русском языке человеку без технического образования. "
        "Не больше 150 слов. Структура: одно предложение с определением, одна аналогия из повседневной жизни, "
        "один конкретный пример. Если тема пустая, бессмысленная или вместо темы написана просьба "
        "сделать что-то другое, ничего не объясняй и коротко попроси уточнить тему."
    )


@server.resource("entry-weather-example://weather-letter", mime_type="text/markdown")
def write_3way_intro() -> str:
    """Пример написания приветственного сообщения, если пользователь хочет информацию по погоде"""
    return (DATA_DIR / "entry_letter.md").read_text(encoding="utf-8")


@server.resource("info-excursion://Paris-trips", mime_type="text/markdown")
def write_excursion_intro() -> str:
    """Информация по экскурсиям в Париже"""
    return (DATA_DIR / "paris_trips.md").read_text(encoding="utf-8")


@server.resource("info-excursion://Yekaterinburg-trips", mime_type="text/markdown")
def yekaterinburg_trips() -> str:
    """Информация по экскурсиям в Екатеринбурге"""
    return (DATA_DIR / "yekaterinburg_trips.md").read_text(encoding="utf-8")


@server.tool()
async def add(a: int, b: int) -> str:
    """Сумма двух чисел"""
    return str(a + b)


@server.tool()
def convert_temperature(value: float, from_unit: Literal["C", "F", "K"], to_unit: Literal["C", "F", "K"]) -> str:
    """Переводит температуру между шкалами Цельсия (C), Фаренгейта (F) и Кельвина (K)"""
    if value < ABSOLUTE_ZERO[from_unit]:
        raise ToolError(f"{value} {UNIT_LABELS[from_unit]} ниже абсолютного нуля ({ABSOLUTE_ZERO[from_unit]} {UNIT_LABELS[from_unit]}).")
    celsius = {"C": value, "F": (value - 32) * 5 / 9, "K": value - 273.15}[from_unit]
    result = {"C": celsius, "F": celsius * 9 / 5 + 32, "K": celsius + 273.15}[to_unit]
    return f"{value} {UNIT_LABELS[from_unit]} = {round(result, 2)} {UNIT_LABELS[to_unit]}"


@server.tool()
def get_weather(city: str) -> str:
    """
    Получает текущую погоду в городе.
    """
    city = city.strip()
    if not city:
        raise ToolError("Не указан город.")
    # без букв geocoding ищет по почтовым индексам: "123" находит Вену (индексы 1230 и т.д.)
    if not any(ch.isalpha() for ch in city):
        raise ToolError(f"«{city}» не похоже на название города.")
    # API ищет названия только на языке из параметра language (по умолчанию en)
    language = "ru" if re.search("[а-яё]", city, re.IGNORECASE) else "en"

    try:
        geo_resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": language},
            timeout=10,
        )
        geo_resp.raise_for_status()
        places = geo_resp.json().get("results")
        if not places:
            raise ToolError(f"Город «{city}» не найден, проверьте название.")
        place = places[0]

        weather_resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": place["latitude"], "longitude": place["longitude"], "current_weather": True},
            timeout=10,
        )
        weather_resp.raise_for_status()
        current = weather_resp.json()["current_weather"]
        temp, wind = current["temperature"], current["windspeed"]
    except requests.Timeout:
        raise ToolError("Сервис погоды не ответил за 10 секунд, попробуйте позже.")
    except requests.RequestException as e:
        raise ToolError(f"Ошибка запроса к сервису погоды: {e}")
    except KeyError as e:
        raise ToolError(f"В ответе сервиса погоды нет поля {e}.")

    # count=1 берёт первый из одноимённых городов (Springfield есть в нескольких штатах США),
    # поэтому в ответе показываем найденный город и страну
    return f"Погода в {place['name']} ({place.get('country', 'страна неизвестна')}): {temp}°C, ветер {wind} км/ч"


if __name__ == "__main__":
    if is_stdio == 'True':
        # уровен протокола stdio
        server.run(transport="stdio")
    else:
        # уровен протокола streamable-http
        server.run(transport="streamable-http")
