import json
import time
from datetime import datetime

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from src.process import ROOT
from src.utils.secrets import GIGACHAT_MODEL


async def run_agent(agent, messages):
    """Один ainvoke агента: что увидела модель, ответ, вызовы инструментов с аргументами и результатами"""
    start = time.perf_counter()
    response = await agent.ainvoke({"messages": messages})
    seconds = round(time.perf_counter() - start, 1)
    history = response["messages"]
    results = {m.tool_call_id: m for m in history if isinstance(m, ToolMessage)}
    tools = [
        {"name": call["name"], "args": call["args"],
         "result": results[call["id"]].text if call["id"] in results else None,
         "status": results[call["id"]].status if call["id"] in results else None}
        for m in history if isinstance(m, AIMessage) for call in m.tool_calls
    ]
    seen = [m.text for m in history if isinstance(m, HumanMessage)][-1]
    return {"seen_by_model": seen[:300], "answer": history[-1].text, "tools": tools, "seconds": seconds}


def save(name, rows, **extra):
    out = {"date": datetime.now().isoformat(timespec="seconds"), "model": GIGACHAT_MODEL, **extra, "rows": rows}
    (ROOT / "results" / f"{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
