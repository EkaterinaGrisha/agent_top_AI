"""Вызовы add, get_weather и convert_temperature на исходном и доработанном сервере"""
import asyncio
import json
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL_COMMIT = "59be72b"

ADD_CASES = [
    {"a": 2, "b": 3},
    {"a": -5, "b": 3},
    {"a": -5, "b": -7},
    {"a": 10**20, "b": 1},
    {"a": "2", "b": "3"},
    {"a": " 7 ", "b": "1"},
    {"a": "два", "b": 3},
    {"a": 2.0, "b": 1},
    {"a": 2.5, "b": 1},
    {"a": True, "b": 1},
    {"a": None, "b": 1},
    {"a": 2},
]
WEATHER_CASES = [
    "Paris", "PARIS", "paris", "  Paris  ", "Paris, France", "Yekaterinburg", "Екатеринбург",
    "Москва", "Springfield", "Qwertyuiopgrad", "123", "",
]
TEMPERATURE_CASES = [
    {"value": 100, "from_unit": "C", "to_unit": "F"},
    {"value": 36.6, "from_unit": "C", "to_unit": "F"},
    {"value": -40, "from_unit": "F", "to_unit": "C"},
    {"value": 0, "from_unit": "K", "to_unit": "C"},
    {"value": -300, "from_unit": "C", "to_unit": "K"},
    {"value": 20, "from_unit": "celsius", "to_unit": "F"},
    {"value": "тепло", "from_unit": "C", "to_unit": "F"},
]


async def run_cases(script, cases):
    # PYTHONPATH и cwd нужны исходному серверу: он импортирует src.utils и читает данные по относительному пути
    transport = PythonStdioTransport(str(script), env={"IS_STDIO": "True", "PYTHONPATH": str(ROOT)}, cwd=str(ROOT))
    rows = []
    async with Client(transport) as client:
        for tool, args in cases:
            result = await client.call_tool(tool, args, raise_on_error=False)
            text = result.content[0].text if result.content else None
            rows.append({"tool": tool, "args": args, "is_error": result.is_error, "text": text})
            print(f"{tool}({args}) -> error={result.is_error}: {text}")
    return rows


async def main():
    cases = [("add", a) for a in ADD_CASES] + [("get_weather", {"city": c}) for c in WEATHER_CASES]
    source = subprocess.run(["git", "show", f"{ORIGINAL_COMMIT}:mcp-server.py"], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout
    with tempfile.TemporaryDirectory() as tmp:
        original = Path(tmp) / "mcp-server.py"
        original.write_text(source, encoding="utf-8")
        print("Исходный сервер")
        before = await run_cases(original, cases)

    print("\nДоработанный сервер")
    after = await run_cases(ROOT / "mcp-server.py", cases + [("convert_temperature", t) for t in TEMPERATURE_CASES])

    out = {"date": datetime.now().isoformat(timespec="seconds"), "original": before, "modified": after}
    (ROOT / "results" / "tools.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
