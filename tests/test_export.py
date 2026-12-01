import json

from tiktok_transcriber.export import CSV_COLUMNS, build_rows, write_outputs
from tiktok_transcriber.scrapecreators import parse_aweme


def record(aweme, aweme_id, play, analysis, mode="full", handle="c"):
    return (parse_aweme(aweme(aweme_id, play=play), handle), mode, analysis)


def test_outlier_ratio_and_engagement_are_per_handle(aweme, full_payload):
    rows = build_rows([
        record(aweme, "1", 100, full_payload),
        record(aweme, "2", 200, full_payload),
        record(aweme, "3", 900, full_payload),
        record(aweme, "9", 50, full_payload, handle="other"),
    ])
    by_id = {r["aweme_id"]: r for r in rows}
    assert by_id["3"]["outlier_ratio"] == 4.5
    assert by_id["9"]["outlier_ratio"] == 1.0
    assert by_id["1"]["engagement_rate"] == 0.19
    assert by_id["1"]["hashtags"] == "ai"
    assert [r["aweme_id"] for r in rows if r["handle"] == "c"] == ["3", "2", "1"]


def test_audio_rows_leave_visual_columns_empty(aweme, audio_payload):
    row = build_rows([record(aweme, "1", 100, audio_payload, mode="audio")])[0]
    assert list(row) == CSV_COLUMNS
    assert row["face_on_camera"] == "" and row["mode"] == "audio"


def test_zero_plays_do_not_divide_by_zero(aweme, audio_payload):
    row = build_rows([record(aweme, "1", 0, audio_payload)])[0]
    assert row["outlier_ratio"] == "" and row["engagement_rate"] == ""


def test_write_outputs_creates_csv_and_json(tmp_path, aweme, full_payload):
    rows = build_rows([record(aweme, "1", 100, full_payload)])
    csv_path, json_path = write_outputs(rows, tmp_path / "out", "20261201-1200")
    header = csv_path.read_text(encoding="utf-8-sig").splitlines()[0]
    assert header.split(",") == CSV_COLUMNS
    assert json.loads(json_path.read_text(encoding="utf-8"))[0]["aweme_id"] == "1"
