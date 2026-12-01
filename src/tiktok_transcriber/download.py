import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import httpx

REFERER = {"Referer": "https://www.tiktok.com/"}


class DownloadError(RuntimeError):
    pass


class MediaError(RuntimeError):
    pass


def download_video(
    client: httpx.Client,
    url: str,
    expected_size: int,
    dest: Path,
    attempts: int = 3,
    sleep: Callable[[float], None] = time.sleep,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_error = ""
    for attempt in range(1, attempts + 1):
        try:
            with client.stream("GET", url, headers=REFERER) as response:
                if response.status_code == 403:
                    raise DownloadError(
                        f"HTTP 403 su {dest.name}: link scaduto o bloccato, rilancia lo scraping"
                    )
                response.raise_for_status()
                with dest.open("wb") as fh:
                    for chunk in response.iter_bytes():
                        fh.write(chunk)
        except httpx.HTTPError as exc:
            last_error = f"errore HTTP: {exc}"
        else:
            size = dest.stat().st_size
            if not expected_size or size == expected_size:
                return dest
            last_error = f"dimensione {size} diversa da quella attesa {expected_size}"
        if attempt < attempts:
            sleep(2**attempt)
    dest.unlink(missing_ok=True)
    raise DownloadError(f"{dest.name}: {last_error} dopo {attempts} tentativi")


def extract_audio(mp4: Path) -> Path:
    out = mp4.with_suffix(".mp3")
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4),
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "64k", str(out)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not out.exists():
        raise MediaError(f"ffmpeg fallito su {mp4.name}: {result.stderr.strip()[:300]}")
    return out
