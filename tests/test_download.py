import shutil
import subprocess

import httpx
import pytest
import respx

from tiktok_transcriber.download import DownloadError, MediaError, download_video, extract_audio

CDN = "https://cdn.example/v.mp4"
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg non installato")


def no_sleep(_):
    pass


@respx.mock
def test_download_writes_file_with_referer(tmp_path):
    route = respx.get(CDN).mock(return_value=httpx.Response(200, content=b"x" * 10))
    path = download_video(httpx.Client(), CDN, 10, tmp_path / "v.mp4", sleep=no_sleep)
    assert path.read_bytes() == b"x" * 10
    assert route.calls[0].request.headers["referer"] == "https://www.tiktok.com/"


@respx.mock
def test_download_retries_truncated_file(tmp_path):
    respx.get(CDN).mock(side_effect=[
        httpx.Response(200, content=b"x" * 3),
        httpx.Response(200, content=b"x" * 10),
    ])
    path = download_video(httpx.Client(), CDN, 10, tmp_path / "v.mp4", sleep=no_sleep)
    assert path.stat().st_size == 10


@respx.mock
def test_download_fails_fast_on_403(tmp_path):
    route = respx.get(CDN).mock(return_value=httpx.Response(403))
    with pytest.raises(DownloadError, match="scaduto"):
        download_video(httpx.Client(), CDN, 10, tmp_path / "v.mp4", sleep=no_sleep)
    assert route.call_count == 1


@respx.mock
def test_download_gives_up_and_removes_partial_file(tmp_path):
    respx.get(CDN).mock(return_value=httpx.Response(200, content=b"x" * 3))
    dest = tmp_path / "v.mp4"
    with pytest.raises(DownloadError, match="dimensione"):
        download_video(httpx.Client(), CDN, 10, dest, sleep=no_sleep)
    assert not dest.exists()


@needs_ffmpeg
def test_extract_audio_produces_mp3(tmp_path):
    mp4 = tmp_path / "in.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-f", "lavfi", "-i", "color=c=black:s=64x64:d=1",
         "-shortest", "-c:v", "libx264", "-c:a", "aac", str(mp4)],
        check=True,
    )
    out = extract_audio(mp4)
    assert out.suffix == ".mp3" and out.stat().st_size > 0


@needs_ffmpeg
def test_extract_audio_raises_on_invalid_file(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    with pytest.raises(MediaError, match="bad.mp4"):
        extract_audio(bad)
