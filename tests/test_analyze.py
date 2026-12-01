import json
from types import SimpleNamespace

import pytest

from tiktok_transcriber.analyze import AnalysisError, analyze_with_gemini, analyze_with_whisper


class FakeFiles:
    def __init__(self, states):
        self.states = list(states)
        self.deleted = []

    def _file(self, name="files/1"):
        return SimpleNamespace(name=name, state=SimpleNamespace(name=self.states.pop(0)))

    def upload(self, file):
        return self._file()

    def get(self, name):
        return self._file(name)

    def delete(self, name):
        self.deleted.append(name)


class FakeModels:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        return SimpleNamespace(text=json.dumps(self.payload))


def fake_gemini(payload, states=("ACTIVE",)):
    return SimpleNamespace(files=FakeFiles(states), models=FakeModels(payload))


def test_full_mode_uses_full_schema_low_resolution_and_cleans_up(tmp_path, full_payload):
    gemini = fake_gemini(full_payload, states=("PROCESSING", "ACTIVE"))
    out = analyze_with_gemini(gemini, tmp_path / "v.mp4", "full", poll_interval=0)
    assert out["face_on_camera"] is False
    call = gemini.models.calls[0]
    assert call["model"] == "gemini-3.1-flash-lite"
    assert "face_on_camera" in call["config"]["response_json_schema"]["properties"]
    assert call["config"]["media_resolution"] == "MEDIA_RESOLUTION_LOW"
    assert gemini.files.deleted == ["files/1"]


def test_audio_mode_has_no_visual_fields(tmp_path, audio_payload):
    gemini = fake_gemini(audio_payload)
    out = analyze_with_gemini(gemini, tmp_path / "a.mp3", "audio", poll_interval=0)
    assert "face_on_camera" not in out
    assert out["transcript"].startswith("Ciao")
    assert "media_resolution" not in gemini.models.calls[0]["config"]


def test_invalid_response_raises_and_still_deletes_file(tmp_path):
    gemini = fake_gemini({"language": "it"})
    with pytest.raises(AnalysisError, match="non valida"):
        analyze_with_gemini(gemini, tmp_path / "a.mp3", "audio", poll_interval=0)
    assert gemini.files.deleted == ["files/1"]


def test_failed_upload_processing_raises(tmp_path, audio_payload):
    gemini = fake_gemini(audio_payload, states=("FAILED",))
    with pytest.raises(AnalysisError, match="FAILED"):
        analyze_with_gemini(gemini, tmp_path / "a.mp3", "audio", poll_interval=0)
    assert gemini.models.calls == []


def test_whisper_path_combines_transcript_and_gemini_fields(tmp_path, audio_payload):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"x")
    models_used = []

    def create(model, file):
        models_used.append(model)
        return SimpleNamespace(text="Testo da Whisper")

    openai_client = SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
    fields = {k: v for k, v in audio_payload.items() if k != "transcript"}
    gemini = fake_gemini(fields)
    out = analyze_with_whisper(openai_client, gemini, audio)
    assert out["transcript"] == "Testo da Whisper"
    assert out["topic"] == "AI locale"
    assert models_used == ["gpt-4o-mini-transcribe"]
    assert "Testo da Whisper" in gemini.models.calls[0]["contents"][0]
