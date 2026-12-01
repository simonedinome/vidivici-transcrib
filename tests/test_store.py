from tiktok_transcriber.scrapecreators import parse_aweme
from tiktok_transcriber.store import Store


def make_store(tmp_path, aweme, *ids):
    store = Store(tmp_path / "state.db")
    for aweme_id in ids:
        store.upsert_meta(parse_aweme(aweme(aweme_id), "c"))
    return store


def test_new_video_needs_processing(tmp_path, aweme):
    store = make_store(tmp_path, aweme, "1")
    assert store.needs_processing("1", "audio")
    assert store.needs_processing("unknown", "full")


def test_done_video_is_skipped_and_full_supersedes_audio(tmp_path, aweme):
    store = make_store(tmp_path, aweme, "1")
    store.mark_done("1", "audio", {"transcript": "x"})
    assert not store.needs_processing("1", "audio")
    assert store.needs_processing("1", "full")
    store.mark_done("1", "full", {"transcript": "y"})
    assert not store.needs_processing("1", "audio")


def test_failed_video_is_retried_but_done_survives_failure(tmp_path, aweme):
    store = make_store(tmp_path, aweme, "1", "2")
    store.mark_failed("1", "boom")
    assert store.needs_processing("1", "full")
    store.mark_done("2", "audio", {"transcript": "x"})
    store.mark_failed("2", "upgrade a full fallito")
    assert [m.aweme_id for m, _, _ in store.done_records(["c"])] == ["2"]


def test_upsert_refreshes_meta_and_keeps_analysis(tmp_path, aweme):
    store = make_store(tmp_path, aweme, "1")
    store.mark_done("1", "full", {"transcript": "x"})
    store.upsert_meta(parse_aweme(aweme("1", play=9999), "c"))
    meta, mode, analysis = store.done_records(["c"])[0]
    assert (meta.play_count, mode, analysis) == (9999, "full", {"transcript": "x"})
