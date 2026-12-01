import pytest


def _make_aweme(
    aweme_id="1", *, is_top=0, images=False, play=1000,
    url_list=("https://cdn.example/v.mp4",), size=1234, hashtags=("ai",),
):
    return {
        "aweme_id": aweme_id,
        "desc": f"video {aweme_id}",
        "create_time": 1795537848,
        "is_top": is_top,
        "image_infos": [{"x": 1}] if images else None,
        "url": f"https://www.tiktok.com/@creator/video/{aweme_id}",
        "text_extra": [{"hashtag_name": h} for h in hashtags] + [{"user_id": "123"}],
        "video": {"duration": 59000, "play_addr": {"url_list": list(url_list), "data_size": size}},
        "statistics": {
            "play_count": play, "digg_count": 10, "comment_count": 2,
            "share_count": 3, "collect_count": 4,
        },
    }


@pytest.fixture
def aweme():
    return _make_aweme


@pytest.fixture
def audio_payload():
    return {
        "language": "it", "hook": "Ciao a tutti", "topic": "AI locale",
        "format": "tutorial", "cta": "", "transcript": "Ciao a tutti, oggi parliamo di AI",
    }


@pytest.fixture
def full_payload(audio_payload):
    return {
        **audio_payload, "on_screen_text": "", "visual_style": "screen recording",
        "editing_pace": "veloce", "uses_b_roll": True, "face_on_camera": False,
    }
