import os
from dotenv import load_dotenv

load_dotenv()  

is_stdio = os.getenv("IS_STDIO")
OPEN_AI_KEY = os.getenv("OPEN_AI_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gigachat")
GIGACHAT_CREDENTIALS = os.getenv("GIGACHAT_CREDENTIALS")
GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat-2-Max")
