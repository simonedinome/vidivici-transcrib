import httpx
import pytest
import respx

from tiktok_transcriber.scrapecreators import (
    ScrapeCreatorsError, fetch_profile_videos, make_client, parse_aweme,
)

URL = "https://api.scrapecreators.com/v3/tiktok/profile/videos"


def no_sleep(_):
    pass


def test_parse_aweme_maps_fields(aweme):
    meta = parse_aweme(aweme("42", play=5000), "creator")
    assert meta.aweme_id == "42"
    assert meta.url == "https://www.tiktok.com/@creator/video/42"
    assert meta.duration_s == 59.0
    assert meta.hashtags == ["ai"]
    assert (meta.play_count, meta.like_count, meta.save_count) == (5000, 10, 4)
    assert (meta.mp4_url, meta.mp4_size) == ("https://cdn.example/v.mp4", 1234)


def test_parse_aweme_skips_pinned_photo_and_missing_url(aweme):
    assert parse_aweme(aweme(is_top=1), "c") is None
    assert parse_aweme(aweme(images=True), "c") is None
    assert parse_aweme(aweme(url_list=()), "c") is None


@respx.mock
def test_fetch_paginates_until_limit(aweme):
    route = respx.get(URL).mock(side_effect=[
        httpx.Response(200, json={"aweme_list": [aweme("1"), aweme("2", is_top=1)], "has_more": 1, "max_cursor": 111}),
        httpx.Response(200, json={"aweme_list": [aweme("3"), aweme("4")], "has_more": 1, "max_cursor": 222}),
    ])
    videos = fetch_profile_videos(make_client("k"), "creator", limit=3, sleep=no_sleep)
    assert [v.aweme_id for v in videos] == ["1", "3", "4"]
    first, second = route.calls[0].request, route.calls[1].request
    assert first.headers["x-api-key"] == "k"
    assert first.url.params["include_pinned"] == "false"
    assert first.url.params["sort_by"] == "latest"
    assert second.url.params["max_cursor"] == "111"


@respx.mock
def test_fetch_stops_when_has_more_is_false(aweme):
    respx.get(URL).mock(return_value=httpx.Response(200, json={"aweme_list": [aweme("1")], "has_more": 0}))
    assert len(fetch_profile_videos(make_client("k"), "c", sleep=no_sleep)) == 1


@respx.mock
def test_fetch_caps_pages_when_pages_are_empty():
    route = respx.get(URL).mock(
        return_value=httpx.Response(200, json={"aweme_list": [], "has_more": 1, "max_cursor": 5})
    )
    assert fetch_profile_videos(make_client("k"), "c", max_pages=4, sleep=no_sleep) == []
    assert route.call_count == 4


@respx.mock
def test_fetch_retries_429_with_long_backoff(aweme):
    sleeps = []
    respx.get(URL).mock(side_effect=[
        httpx.Response(429),
        httpx.Response(200, json={"aweme_list": [aweme("1")], "has_more": 0}),
    ])
    assert len(fetch_profile_videos(make_client("k"), "c", sleep=sleeps.append)) == 1
    assert sleeps == [30]


@respx.mock
def test_fetch_raises_on_auth_error():
    respx.get(URL).mock(return_value=httpx.Response(401, text="invalid key"))
    with pytest.raises(ScrapeCreatorsError, match="401"):
        fetch_profile_videos(make_client("k"), "c", sleep=no_sleep)
