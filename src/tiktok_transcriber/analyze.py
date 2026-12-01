import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .config import GEMINI_MODEL, WHISPER_MODEL

Mode = Literal["audio", "full"]
VideoFormat = Literal[
    "talking_head", "tutorial", "lista", "storytelling", "news",
    "reazione", "sketch", "slideshow", "altro",
]


class ContentFields(BaseModel):
    language: str = Field(description="Codice ISO 639-1 della lingua parlata")
    hook: str = Field(description="Cosa viene detto o mostrato nei primi 3 secondi, testuale")
    topic: str = Field(description="Tema principale in massimo 8 parole")
    format: VideoFormat
    cta: str = Field(description="Call to action del video, stringa vuota se assente")


class AudioAnalysis(ContentFields):
    transcript: str = Field(description="Trascrizione completa e fedele nella lingua originale")


class FullAnalysis(AudioAnalysis):
    on_screen_text: str = Field(description="Testo sovraimpresso principale, stringa vuota se assente")
    visual_style: str = Field(
        description="Stile visivo dominante, es. screen recording, stock footage, animazione, slide, persona in camera"
    )
    editing_pace: Literal["lento", "medio", "veloce"]
    uses_b_roll: bool
    face_on_camera: bool = Field(description="True se una persona parla mostrando il volto")


class AnalysisError(RuntimeError):
    pass


BASE_PROMPT = (
    "Sei un analista di contenuti video short-form. Analizza questo video TikTok "
    "e compila tutti i campi dello schema JSON. Rispondi in italiano, tranne il campo "
    "transcript che resta nella lingua originale."
)
PROMPTS: dict[str, str] = {
    "audio": BASE_PROMPT + " Hai solo l'audio: basa hook, formato e CTA su ciò che viene detto.",
    "full": BASE_PROMPT + " Usa sia l'audio sia le immagini: per hook considera parlato, testo a schermo e prima inquadratura.",
}
TRANSCRIPT_PROMPT = (
    "Sei un analista di contenuti video short-form. Questa è la trascrizione di un video TikTok. "
    "Compila tutti i campi dello schema JSON, in italiano.\n\nTRASCRIZIONE:\n"
)


def _parse(schema: type[BaseModel], text: str | None) -> dict:
    if not text:
        raise AnalysisError("Risposta Gemini vuota")
    try:
        return schema.model_validate_json(text).model_dump()
    except ValidationError as exc:
        raise AnalysisError(f"Risposta Gemini non valida: {exc.errors()[:2]}") from exc


def _wait_active(client, uploaded, poll_interval: float, max_wait: float):
    waited = 0.0
    while uploaded.state.name == "PROCESSING":
        if waited >= max_wait:
            raise AnalysisError(f"Timeout elaborazione file {uploaded.name}")
        time.sleep(poll_interval)
        waited += poll_interval
        uploaded = client.files.get(name=uploaded.name)
    if uploaded.state.name != "ACTIVE":
        raise AnalysisError(f"File {uploaded.name} in stato {uploaded.state.name}")
    return uploaded


def analyze_with_gemini(
    client,
    media: Path,
    mode: Mode,
    model: str = GEMINI_MODEL,
    poll_interval: float = 3.0,
    max_wait: float = 300.0,
) -> dict:
    schema = FullAnalysis if mode == "full" else AudioAnalysis
    uploaded = client.files.upload(file=str(media))
    try:
        uploaded = _wait_active(client, uploaded, poll_interval, max_wait)
        config = {
            "response_mime_type": "application/json",
            "response_json_schema": schema.model_json_schema(),
        }
        if mode == "full":
            config["media_resolution"] = "MEDIA_RESOLUTION_LOW"
        response = client.models.generate_content(
            model=model, contents=[uploaded, PROMPTS[mode]], config=config
        )
        return _parse(schema, response.text)
    finally:
        client.files.delete(name=uploaded.name)


def analyze_with_whisper(openai_client, gemini_client, audio: Path, model: str = GEMINI_MODEL) -> dict:
    with audio.open("rb") as fh:
        transcription = openai_client.audio.transcriptions.create(model=WHISPER_MODEL, file=fh)
    response = gemini_client.models.generate_content(
        model=model,
        contents=[TRANSCRIPT_PROMPT + transcription.text],
        config={
            "response_mime_type": "application/json",
            "response_json_schema": ContentFields.model_json_schema(),
        },
    )
    return {"transcript": transcription.text, **_parse(ContentFields, response.text)}
