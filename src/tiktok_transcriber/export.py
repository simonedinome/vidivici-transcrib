import csv
import json
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .models import VideoMeta

ANALYSIS_COLUMNS = [
    "language", "hook", "topic", "format", "cta",
    "on_screen_text", "visual_style", "editing_pace", "uses_b_roll", "face_on_camera",
    "transcript",
]
CSV_COLUMNS = [
    "handle", "aweme_id", "url", "create_date", "duration_s",
    "play_count", "like_count", "comment_count", "share_count", "save_count",
    "engagement_rate", "outlier_ratio", "mode",
    *ANALYSIS_COLUMNS[:-1],
    "hashtags", "description", "transcript",
]


def build_rows(records: list[tuple[VideoMeta, str, dict]]) -> list[dict]:
    plays: dict[str, list[int]] = defaultdict(list)
    for meta, _, _ in records:
        plays[meta.handle].append(meta.play_count)
    medians = {handle: statistics.median(values) for handle, values in plays.items()}

    rows = []
    for meta, mode, analysis in records:
        median = medians[meta.handle]
        interactions = meta.like_count + meta.comment_count + meta.share_count + meta.save_count
        row = {
            "handle": meta.handle,
            "aweme_id": meta.aweme_id,
            "url": meta.url,
            "create_date": datetime.fromtimestamp(meta.create_time, timezone.utc).date().isoformat(),
            "duration_s": meta.duration_s,
            "play_count": meta.play_count,
            "like_count": meta.like_count,
            "comment_count": meta.comment_count,
            "share_count": meta.share_count,
            "save_count": meta.save_count,
            "engagement_rate": round(interactions / meta.play_count, 4) if meta.play_count else "",
            "outlier_ratio": round(meta.play_count / median, 2) if median else "",
            "mode": mode,
            "hashtags": " ".join(meta.hashtags),
            "description": meta.description,
        }
        for key in ANALYSIS_COLUMNS:
            row[key] = analysis.get(key, "")
        rows.append({column: row[column] for column in CSV_COLUMNS})
    rows.sort(key=lambda r: (r["handle"], -(r["outlier_ratio"] or 0)))
    return rows


def write_outputs(rows: list[dict], out_dir: Path, stamp: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"tiktok_{stamp}.csv"
    json_path = out_dir / f"tiktok_{stamp}.json"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return csv_path, json_path
