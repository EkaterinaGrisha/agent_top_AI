import re
import time

from langchain.agents.middleware import AgentMiddleware, hook_config
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import ToolException
from loguru import logger

MAX_INPUT_CHARS = 2000
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)")


class InputFilterMiddleware(AgentMiddleware):
    """Останавливает пустые и слишком длинные запросы, скрывает email и телефоны до вызова модели"""

    @hook_config(can_jump_to=["end"])
    async def abefore_agent(self, state, runtime):
        message = state["messages"][-1]
        text = message.text.strip()
        if not text or len(text) > MAX_INPUT_CHARS:
            logger.warning(f"Запрос отклонён фильтром: {len(text)} символов")
            refusal = f"Запрос пустой или длиннее {MAX_INPUT_CHARS} символов. Сформулируйте вопрос короче."
            return {"messages": [AIMessage(refusal)], "jump_to": "end"}

        masked = PHONE.sub("[телефон]", EMAIL.sub("[email]", text))
        if masked != text:
            logger.warning("Фильтр скрыл email или телефон в запросе")
            # сообщение с тем же id заменяет исходное в состоянии, а не добавляется к нему
            return {"messages": [HumanMessage(masked, id=message.id)]}


class LoggingMiddleware(AgentMiddleware):
    """Логирует запрос, вызовы инструментов, ответ и ресурсы, переданные в контекст"""

    def __init__(self, resource_uris=()):
        super().__init__()
        self.resource_uris = list(resource_uris)

    async def abefore_agent(self, state, runtime):
        logger.info(f"Вход пользователя: {state['messages'][-1].text!r}")

    async def awrap_tool_call(self, request, handler):
        call = request.tool_call
        start = time.perf_counter()
        try:
            result = await handler(request)
        except ToolException as e:
            # без этого ошибка MCP-инструмента (isError) прерывает весь ainvoke агента
            logger.error(f"Инструмент {call['name']}({call['args']}) вернул ошибку: {e}")
            return ToolMessage(f"Ошибка инструмента: {e}", tool_call_id=call["id"], name=call["name"], status="error")
        logger.info(f"Инструмент {call['name']}({call['args']}) за {time.perf_counter() - start:.2f} с: {result.text!r}")
        return result

    async def aafter_agent(self, state, runtime):
        messages = state["messages"]
        start = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        tools = [m.name for m in messages[start:] if isinstance(m, ToolMessage)]
        logger.info(f"Ответ агента: {messages[-1].text!r}")
        logger.info(f"Использованные инструменты: {tools or 'нет'}")
        logger.info(f"Ресурсы в контексте: {self.resource_uris or 'нет'}")
