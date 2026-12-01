import time
from collections.abc import Callable

import httpx

from .config import SCRAPECREATORS_BASE_URL
from .models import VideoMeta

PROFILE_VIDEOS_PATH = "/v3/tiktok/profile/videos"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ScrapeCreatorsError(RuntimeError):
    pass


def make_client(api_key: str) -> httpx.Client:
    return httpx.Client(
        base_url=SCRAPECREATORS_BASE_URL,
        headers={"x-api-key": api_key},
        timeout=60.0,
    )


def parse_aweme(raw: dict, handle: str) -> VideoMeta | None:
    if raw.get("is_top") or raw.get("image_infos"):
        return None
    video = raw.get("video") or {}
    play_addr = video.get("play_addr") or {}
    urls = play_addr.get("url_list") or []
    if not urls:
        return None
    stats = raw.get("statistics") or {}
    aweme_id = str(raw["aweme_id"])
    return VideoMeta(
        aweme_id=aweme_id,
        handle=handle,
        url=raw.get("url") or f"https://www.tiktok.com/@{handle}/video/{aweme_id}",
        create_time=int(raw.get("create_time") or 0),
        duration_s=round((video.get("duration") or 0) / 1000, 1),
        description=raw.get("desc") or "",
        hashtags=[t["hashtag_name"] for t in raw.get("text_extra") or [] if t.get("hashtag_name")],
        play_count=int(stats.get("play_count") or 0),
        like_count=int(stats.get("digg_count") or 0),
        comment_count=int(stats.get("comment_count") or 0),
        share_count=int(stats.get("share_count") or 0),
        save_count=int(stats.get("collect_count") or 0),
        mp4_url=urls[0],
        mp4_size=int(play_addr.get("data_size") or 0),
    )


def _get_with_retry(
    client: httpx.Client,
    path: str,
    params: dict,
    sleep: Callable[[float], None],
    attempts: int = 3,
) -> dict:
    for attempt in range(1, attempts + 1):
        try:
            response = client.get(path, params=params)
        except httpx.TransportError as exc:
            if attempt == attempts:
                raise ScrapeCreatorsError(f"Errore di rete su {path}: {exc}") from exc
            sleep(2**attempt)
            continue
        if response.status_code in RETRYABLE_STATUS and attempt < attempts:
            sleep(30 if response.status_code == 429 else 2**attempt)
            continue
        if response.status_code != 200:
            raise ScrapeCreatorsError(
                f"{path} handle={params.get('handle')}: HTTP {response.status_code} {response.text[:200]}"
            )
        data = response.json()
        if data.get("success") is False:
            raise ScrapeCreatorsError(f"{path} handle={params.get('handle')}: success=false")
        return data
    raise ScrapeCreatorsError(f"{path}: tentativi esauriti")


def fetch_profile_videos(
    client: httpx.Client,
    handle: str,
    sort: str = "latest",
    limit: int = 100,
    max_pages: int = 25,
    sleep: Callable[[float], None] = time.sleep,
) -> list[VideoMeta]:
    videos: list[VideoMeta] = []
    seen: set[str] = set()
    cursor: str | None = None
    for _ in range(max_pages):
        params = {"handle": handle, "sort_by": sort, "include_pinned": "false"}
        if cursor:
            params["max_cursor"] = cursor
        data = _get_with_retry(client, PROFILE_VIDEOS_PATH, params, sleep)
        for raw in data.get("aweme_list") or []:
            meta = parse_aweme(raw, handle)
            if meta is None or meta.aweme_id in seen:
                continue
            seen.add(meta.aweme_id)
            videos.append(meta)
            if len(videos) >= limit:
                return videos
        if not data.get("has_more"):
            break
        cursor = str(data.get("max_cursor"))
    return videos
