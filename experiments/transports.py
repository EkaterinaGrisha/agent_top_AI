"""Сравнение stdio и streamable-http: подключение, задержка вызова, параллельные клиенты, память"""
import asyncio
import json
import os
import socket
import statistics
import subprocess
import sys
import time
from datetime import datetime

from fastmcp import Client
from fastmcp.client.transports import PythonStdioTransport

from src.process import ROOT

# 8000 из README может быть занят другим сервисом, FastMCP берёт порт из FASTMCP_PORT
PORT = 8765
URL = f"http://127.0.0.1:{PORT}/mcp"
CONNECTIONS = 5
CALLS = 100
PARALLEL_CLIENTS = 10
PARALLEL_CALLS = 20


def stdio():
    return PythonStdioTransport(str(ROOT / "mcp-server.py"), env={"IS_STDIO": "True"}, cwd=str(ROOT))


def http():
    return URL


def server_processes():
    # только дочерние процессы этого скрипта: другие запущенные серверы не считаем
    lines = subprocess.run(["ps", "-axo", "ppid=,rss=,command="], capture_output=True, text=True).stdout.splitlines()
    rss = [int(line.split()[1]) for line in lines
           if "mcp-server.py" in line and int(line.split()[0]) == os.getpid()]
    return {"processes": len(rss), "rss_mb": round(sum(rss) / 1024, 1)}


async def sequential(make_transport):
    connect, latency = [], []
    for _ in range(CONNECTIONS):
        start = time.perf_counter()
        async with Client(make_transport()) as client:
            connect.append(time.perf_counter() - start)
            for i in range(CALLS):
                t = time.perf_counter()
                await client.call_tool("add", {"a": i, "b": 1})
                latency.append(time.perf_counter() - t)
    return {
        "connect_ms_median": round(statistics.median(connect) * 1000, 1),
        "connect_ms": [round(c * 1000, 1) for c in connect],
        "call_ms_median": round(statistics.median(latency) * 1000, 2),
        "call_ms_p95": round(statistics.quantiles(latency, n=20)[-1] * 1000, 2),
    }


async def parallel(make_transport):
    # барьеры держат всех клиентов подключёнными, пока снимаем ps
    connected, done, release = (asyncio.Barrier(PARALLEL_CLIENTS + 1) for _ in range(3))

    async def worker():
        async with Client(make_transport()) as client:
            await connected.wait()
            for i in range(PARALLEL_CALLS):
                await client.call_tool("add", {"a": i, "b": 1})
            await done.wait()
            await release.wait()

    start = time.perf_counter()
    tasks = [asyncio.create_task(worker()) for _ in range(PARALLEL_CLIENTS)]
    await connected.wait()
    connected_at = time.perf_counter()
    await done.wait()
    finished_at = time.perf_counter()
    processes = server_processes()
    await release.wait()
    await asyncio.gather(*tasks)
    return {
        "connect_all_s": round(connected_at - start, 2),
        "calls_s": round(finished_at - connected_at, 2),
        **processes,
    }


def wait_for_port(port, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.2)
    raise RuntimeError(f"HTTP-сервер не открыл порт {port} за {timeout} с")


async def main():
    results = {"stdio": {}, "streamable-http": {}}
    results["stdio"]["sequential"] = await sequential(stdio)
    results["stdio"]["parallel"] = await parallel(stdio)

    server = subprocess.Popen([sys.executable, "mcp-server.py"], cwd=ROOT, env={**os.environ, "IS_STDIO": "False", "FASTMCP_PORT": str(PORT)},
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for_port(PORT)
        results["streamable-http"]["sequential"] = await sequential(http)
        results["streamable-http"]["parallel"] = await parallel(http)
    finally:
        server.terminate()
        server.wait()

    out = {"date": datetime.now().isoformat(timespec="seconds"), "connections": CONNECTIONS, "calls": CALLS,
           "parallel_clients": PARALLEL_CLIENTS, "parallel_calls": PARALLEL_CALLS, **results}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    (ROOT / "results" / "transports.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
