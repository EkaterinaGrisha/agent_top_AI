import asyncio

from langchain_core.messages import HumanMessage

from src.middleware import MAX_INPUT_CHARS, InputFilterMiddleware


def run_filter(text):
    state = {"messages": [HumanMessage(text, id="1")]}
    return asyncio.run(InputFilterMiddleware().abefore_agent(state, None))


def test_masks_email_and_phone():
    update = run_filter("Мой телефон +7 912 345-67-89, почта ivan.petrov@example.com. Погода в Moscow?")
    message = update["messages"][0]
    assert message.id == "1"
    assert message.content == "Мой телефон [телефон], почта [email]. Погода в Moscow?"


def test_plain_question_passes():
    assert run_filter("Сколько будет 2 + 2?") is None


def test_blocks_empty_and_long():
    for text in ["   ", "а" * (MAX_INPUT_CHARS + 1)]:
        assert run_filter(text)["jump_to"] == "end"
