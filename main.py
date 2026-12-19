import asyncio
from loguru import logger

from src.process import ROOT, client_setup, make_agent, model_setup

QUESTIONS = [
    "сколько будет 2 + 2?",
    "Какая сегодня погода в Yekaterinburg?",
    "Какие экскурсии ты можешь предложить в Екатеринбурге?",
    "Найди в интернете, какие последние новости про Model Context Protocol",
]


async def main():
    logger.add(ROOT / "logs" / "agent.log", encoding="utf-8")
    client = client_setup()
    model = model_setup()

    tools = await client.get_tools()
    logger.info(f"Доступные инструменты: {[t.name for t in tools]}")

    # ресурсы есть только у нашего сервера, поэтому берём их только из "main"
    resources = await client.get_resources("main")
    logger.info(f"Доступные ресурсы: {[str(r.metadata['uri']) for r in resources]}")

    agent = make_agent(model, tools, resources)

    # вход, ответ, инструменты и ресурсы пишет в лог LoggingMiddleware
    for question in QUESTIONS:
        await agent.ainvoke({"messages": [("user", question)]})

    # prompt с сервера приходит готовым сообщением пользователя
    prompt = await client.get_prompt("main", "explain_topic_ru", arguments={"topic": "MCP-сервер"})
    await agent.ainvoke({"messages": prompt})


if __name__ == "__main__":
    asyncio.run(main())
