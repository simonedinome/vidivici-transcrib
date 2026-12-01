import os

GEMINI_MODEL = "gemini-3.1-flash-lite"
WHISPER_MODEL = "gpt-4o-mini-transcribe"
SCRAPECREATORS_BASE_URL = "https://api.scrapecreators.com"


class MissingKeyError(RuntimeError):
    pass


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingKeyError(f"Variabile d'ambiente mancante: {name}")
    return value
