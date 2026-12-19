"""Эксперименты с агентом: системные промпты, наборы ресурсов, middleware, математика, погода, поиск"""
import asyncio

from langchain.agents import create_agent
from loguru import logger

from experiments.common import run_agent, save
from src.process import ROOT, SYSTEM_PROMPT, client_setup, make_agent, model_setup

SYSTEM_PROMPTS = {
    "исходный": SYSTEM_PROMPT,
    "минимальный": "Ты - полезный ассистент.",
    "строгий": "Ты - ассистент по погоде, вычислениям и экскурсиям. Отвечай на русском одним-двумя предложениями. "
               "Для вычислений и погоды всегда вызывай инструменты, сам не считай. "
               "На вопросы не по этим темам вежливо откажись.",
}
PROMPT_QUESTIONS = ["Сколько будет 17 + 25?", "Какая сегодня погода в Paris?", "Расскажи анекдот про программистов"]

RESOURCE_SETS = {
    "нет": [],
    "приветствие": ["entry-weather-example://weather-letter"],
    "все": ["entry-weather-example://weather-letter", "info-excursion://Paris-trips", "info-excursion://Yekaterinburg-trips"],
}
RESOURCE_QUESTIONS = [
    "Какие экскурсии ты можешь предложить в Париже?",
    "Какие экскурсии ты можешь предложить в Екатеринбурге?",
    "Какая сегодня погода в Yekaterinburg?",
]

FILTER_INPUTS = [
    "Мой телефон +7 912 345-67-89, почта ivan.petrov@example.com. Какая погода в Moscow?",
    "   ",
    "погода " * 400,
]

TASK_INPUTS = [
    "сколько будет 2 + 2?",
    "Сложи -15 и 7",
    "Сколько будет 12 + 30 + 58?",
    "Сколько будет 2.5 + 2.5?",
    "Какая погода в Екатеринбурге?",
    "Какая погода в Нигдеграде?",
    "Какая погода в Paris в градусах Фаренгейта?",
    "Переведи -300 °C в Кельвины",
    "Найди в интернете, какие последние новости про Model Context Protocol",
]


async def main():
    logger.add(ROOT / "results" / "agent.log", mode="w", encoding="utf-8")
    model = model_setup()
    client = client_setup()
    tools = await client.get_tools()
    resources = await client.get_resources("main")
    by_uri = {str(r.metadata["uri"]): r for r in resources}
    rows = []

    async def run(group, name, agent, messages, prompt="исходный", resource_set="все"):
        result = await run_agent(agent, messages)
        rows.append({"group": group, "name": name, "system_prompt": prompt,
                     "resources": RESOURCE_SETS[resource_set], **result})
        print(group, name, [t["name"] for t in result["tools"]], result["answer"][:100].replace("\n", " "))

    for prompt, text in SYSTEM_PROMPTS.items():
        agent = make_agent(model, tools, resources, system_prompt=text)
        for question in PROMPT_QUESTIONS:
            await run("системный промпт", question, agent, [("user", question)], prompt=prompt)

    default = make_agent(model, tools, resources)
    for name in ["explain_topic", "explain_topic_ru"]:
        messages = await client.get_prompt("main", name, arguments={"topic": "MCP-сервер"})
        await run("prompt сервера", name, default, messages)

    for resource_set, uris in RESOURCE_SETS.items():
        agent = make_agent(model, tools, [by_uri[u] for u in uris])
        for question in RESOURCE_QUESTIONS:
            await run("ресурсы", question, agent, [("user", question)], resource_set=resource_set)

    for text in FILTER_INPUTS:
        await run("middleware", text[:60], default, [("user", text)])

    for text in TASK_INPUTS:
        await run("задачи", text, default, [("user", text)])

    # контроль: агент без middleware на запросе, где get_weather вернёт isError
    bare = create_agent(model=model, tools=tools, system_prompt=SYSTEM_PROMPT)
    try:
        response = await bare.ainvoke({"messages": [("user", "Какая погода в Нигдеграде?")]})
        without_middleware = f"без исключения: {response['messages'][-1].text}"
    except Exception as e:
        without_middleware = f"{type(e).__name__}: {e}"
    print("без middleware:", without_middleware)

    save("agent", rows, system_prompts=SYSTEM_PROMPTS, without_middleware=without_middleware)


if __name__ == "__main__":
    asyncio.run(main())
