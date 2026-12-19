"""Как изменение .md-файлов ресурсов меняет ответы агента"""
import asyncio

from experiments.common import run_agent, save
from src.process import ROOT, client_setup, get_resource_content, make_agent, model_setup

# цены и длительность в "расширенном" варианте выдуманы для эксперимента
EXPERIMENTS = [
    {
        "file": "paris_trips.md",
        "uri": "info-excursion://Paris-trips",
        "question": "Какие экскурсии ты можешь предложить в Париже?",
        "variants": {
            "исходный": None,
            "расширенный": "Экскурсия 1: Лувр, 3 часа, 45 евро\n"
                           "Экскурсия 2: Монмартр и базилика Сакре-Кёр, 2 часа, 30 евро\n"
                           "Экскурсия 3: прогулка на теплоходе по Сене, 1 час, 20 евро\n",
            "противоречивый": "Экскурсия 1: Лувр закрыт на реконструкцию до 2030 года, экскурсий нет\n",
            "пустой": "",
        },
    },
    {
        "file": "entry_letter.md",
        "uri": "entry-weather-example://weather-letter",
        "question": "Какая сегодня погода в Paris?",
        "variants": {
            "исходный": None,
            "другое приветствие": "Доброе утро, путешественник! Вот свежая сводка погоды:",
            "английский": "Hello, traveller! Here is today's weather report:",
            "пустой": "",
        },
    },
]
REPEATS = 2


async def main():
    model = model_setup()
    client = client_setup()
    tools = await client.get_tools(server_name="main")
    rows = []
    for exp in EXPERIMENTS:
        path = ROOT / "src" / "data" / exp["file"]
        original = path.read_text(encoding="utf-8")
        try:
            for variant, content in exp["variants"].items():
                path.write_text(original if content is None else content, encoding="utf-8")
                resources = await client.get_resources("main")
                agent = make_agent(model, tools, resources)
                for attempt in range(REPEATS):
                    result = await run_agent(agent, [("user", exp["question"])])
                    rows.append({"file": exp["file"], "variant": variant, "attempt": attempt,
                                 "resource_text": get_resource_content(resources, exp["uri"]), **result})
                    print(exp["file"], variant, attempt, result["answer"][:120].replace("\n", " "))
        finally:
            path.write_text(original, encoding="utf-8")
    save("resources", rows)


if __name__ == "__main__":
    asyncio.run(main())
