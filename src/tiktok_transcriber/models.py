from dataclasses import dataclass


@dataclass
class VideoMeta:
    aweme_id: str
    handle: str
    url: str
    create_time: int
    duration_s: float
    description: str
    hashtags: list[str]
    play_count: int
    like_count: int
    comment_count: int
    share_count: int
    save_count: int
    mp4_url: str
    mp4_size: int
