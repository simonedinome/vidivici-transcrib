import pytest

from tiktok_transcriber import cli
from tiktok_transcriber.scrapecreators import ScrapeCreatorsError, parse_aweme
from tiktok_transcriber.store import Store


def test_parse_args_normalizes_handles_and_defaults():
    args = cli.parse_args(["run", "@Creator", "other"])
    assert args.handles == ["creator", "other"]
    assert (args.sort, args.limit, args.mode, args.audio_engine) == ("latest", 100, "full", "gemini")


def test_parse_args_rejects_whisper_in_full_mode():
    with pytest.raises(SystemExit):
        cli.parse_args(["run", "x", "--mode", "full", "--audio-engine", "whisper"])


def test_run_skips_done_continues_after_failure_and_exports(tmp_path, aweme, monkeypatch, full_payload):
    metas = [parse_aweme(aweme(str(i), play=100 * i), "creator") for i in (1, 2, 3)]
    monkeypatch.setattr(cli, "fetch_profile_videos", lambda client, handle, sort, limit: metas)
    processed = []

    def fake_process(meta, **kwargs):
        processed.append(meta.aweme_id)
        if meta.aweme_id == "2":
            raise RuntimeError("boom")
        return full_payload

    monkeypatch.setattr(cli, "process_video", fake_process)
    store = Store(tmp_path / "state.db")
    store.upsert_meta(metas[0])
    store.mark_done("1", "full", full_payload)
    args = cli.parse_args(["run", "@Creator", "--out", str(tmp_path / "out")])

    code = cli.run_command(args, sc_client=None, http=None, gemini=None, openai_client=None, store=store)

    assert processed == ["2", "3"]
    assert code == 1
    assert not store.needs_processing("3", "full") and store.needs_processing("2", "full")
    csv_files = list((tmp_path / "out").glob("*.csv"))
    assert len(csv_files) == 1
    assert len(csv_files[0].read_text(encoding="utf-8-sig").strip().splitlines()) == 3


def test_run_continues_when_a_profile_fails(tmp_path, monkeypatch):
    def failing_fetch(client, handle, sort, limit):
        raise ScrapeCreatorsError("HTTP 404")

    monkeypatch.setattr(cli, "fetch_profile_videos", failing_fetch)
    args = cli.parse_args(["run", "ghost", "--out", str(tmp_path / "out")])
    code = cli.run_command(
        args, sc_client=None, http=None, gemini=None, openai_client=None, store=Store(tmp_path / "s.db")
    )
    assert code == 1


def _fake_pipeline(monkeypatch, seen, payload):
    def fake_download(http, url, size, dest):
        dest.write_bytes(b"video")
        return dest

    def fake_extract(mp4):
        audio = mp4.with_suffix(".mp3")
        audio.write_bytes(b"audio")
        return audio

    def fake_gemini(client, media, mode):
        seen.update(suffix=media.suffix, mode=mode)
        return payload

    monkeypatch.setattr(cli, "download_video", fake_download)
    monkeypatch.setattr(cli, "extract_audio", fake_extract)
    monkeypatch.setattr(cli, "analyze_with_gemini", fake_gemini)


def test_process_video_audio_mode_sends_mp3_and_cleans_up(tmp_path, aweme, monkeypatch, audio_payload):
    seen = {}
    _fake_pipeline(monkeypatch, seen, audio_payload)
    meta = parse_aweme(aweme("1"), "c")
    out = cli.process_video(
        meta, mode="audio", engine="gemini", workdir=tmp_path, keep_files=False,
        http=None, gemini=None, openai_client=None,
    )
    assert out == audio_payload
    assert seen == {"suffix": ".mp3", "mode": "audio"}
    assert list(tmp_path.iterdir()) == []


def test_process_video_full_mode_keeps_files_when_asked(tmp_path, aweme, monkeypatch, full_payload):
    seen = {}
    _fake_pipeline(monkeypatch, seen, full_payload)
    meta = parse_aweme(aweme("1"), "c")
    cli.process_video(
        meta, mode="full", engine="gemini", workdir=tmp_path, keep_files=True,
        http=None, gemini=None, openai_client=None,
    )
    assert seen == {"suffix": ".mp4", "mode": "full"}
    assert [p.name for p in tmp_path.iterdir()] == ["1.mp4"]
