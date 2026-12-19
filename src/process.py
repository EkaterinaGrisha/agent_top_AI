import sys
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_gigachat import GigaChat
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from loguru import logger

from src.middleware import InputFilterMiddleware, LoggingMiddleware
from src.utils.secrets import (
    GIGACHAT_CREDENTIALS,
    GIGACHAT_MODEL,
    GIGACHAT_SCOPE,
    LLM_PROVIDER,
    OPENROUTER_API_KEY,
)

ROOT = Path(__file__).resolve().parent.parent

SYSTEM_PROMPT = (
    "Ты - ассистент, который может использовать инструменты для выполнения задач. "
    "Если выбран инструмент по погоде - get_weather, то начни ответ с приветствия из ресурса "
    "entry-weather-example://weather-letter. Если нужна актуальная информация из интернета, "
    "используй инструмент search, а чтобы прочитать найденную страницу - fetch_content."
)


def get_tools_used(response):
    """
    Извлекает информацию об инструментах, использованных в ответе агента.
    """
    tools = []
    for m in response["messages"]:
        if isinstance(m, ToolMessage):
            tools.append({
                "name": m.name,
                "result": m.content,
                "tool_call_id": m.tool_call_id
            })
    return tools

def get_resource_content(resources, uri="entry-weather-example://weather-letter"):
    """
    Извлекает содержимое ресурса с определенным URI из списка ресурсов.
    """
    for blob in resources:
        logger.info(f"URI: {blob.metadata['uri']}, MIME type: {blob.mimetype}")
        if str(blob.metadata['uri']) == uri:
            return blob.as_string()

def client_setup():
    client = MultiServerMCPClient(
        {
            "main": {
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(ROOT / "mcp-server.py")],
                "cwd": str(ROOT),
                # агент общается с сервером через stdio, независимо от IS_STDIO в .env
                "env": {"IS_STDIO": "True"},
            },
            # внешний MCP сервер поиска в интернете (DuckDuckGo, API-ключ не нужен)
            # инструменты: search(query, max_results) и fetch_content(url)
            "web_search": {
                "transport": "stdio",
                "command": "uvx",
                "args": ["duckduckgo-mcp-server"],
            },
        }
    )
    return client

def model_setup():
    if LLM_PROVIDER == "openrouter":
        return ChatOpenAI(
            model="nvidia/nemotron-3.5-super-vl:free",
            base_url="https://openrouter.ai/api/v1",
            temperature=0.1,
            api_key=OPENROUTER_API_KEY,
            max_tokens=1000,
            timeout=30)
    return GigaChat(
        credentials=GIGACHAT_CREDENTIALS,
        scope=GIGACHAT_SCOPE,
        model=GIGACHAT_MODEL,
        temperature=0.1,
        max_tokens=1000,
        timeout=60,
        # API GigaChat подписан сертификатом Минцифры, которого нет в certifi
        verify_ssl_certs=False)


def make_agent(model, tools, resources, system_prompt=SYSTEM_PROMPT):
    """Агент с ресурсами MCP в системном промпте и middleware фильтрации и логирования"""
    # GigaChat отклоняет схемы с anyOf, а у fetch_content параметры вида Optional[str]:
    # оставляем в схеме только ненулевой тип, параметр и так необязательный
    for tool in tools:
        for prop in tool.args_schema.get("properties", {}).values():
            types = [t for t in prop.pop("anyOf", []) if t.get("type") != "null"]
            if types:
                prop.update(types[0])

    uris = [str(r.metadata["uri"]) for r in resources]
    if resources:
        context = "\n\n".join(f"Ресурс {uri}:\n{r.as_string()}" for uri, r in zip(uris, resources))
        system_prompt += f"\n\nДанные из ресурсов MCP-сервера:\n\n{context}"
    return create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        middleware=[InputFilterMiddleware(), LoggingMiddleware(uris)],
    )
