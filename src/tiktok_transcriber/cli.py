import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

import httpx

from .analyze import analyze_with_gemini, analyze_with_whisper
from .config import require_env
from .download import download_video, extract_audio
from .export import build_rows, write_outputs
from .models import VideoMeta
from .scrapecreators import ScrapeCreatorsError, fetch_profile_videos, make_client
from .store import Store

log = logging.getLogger("tiktok_transcriber")


def normalize_handle(handle: str) -> str:
    return handle.strip().lstrip("@").lower()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tiktok-transcriber")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Scraping, download, analisi ed export")
    run.add_argument("handles", nargs="+", help="Handle TikTok, con o senza @")
    run.add_argument("--sort", choices=["latest", "popular"], default="latest")
    run.add_argument("--limit", type=int, default=100)
    run.add_argument("--mode", choices=["audio", "full"], default="full")
    run.add_argument("--audio-engine", choices=["gemini", "whisper"], default="gemini")
    run.add_argument("--keep-files", action="store_true", help="Non cancellare MP4/MP3 dopo l'analisi")
    run.add_argument("--workdir", type=Path, default=Path("data/media"))

    export = sub.add_parser("export", help="Rigenera CSV/JSON dai video già analizzati")
    export.add_argument("handles", nargs="+")

    for sp in (run, export):
        sp.add_argument("--db", type=Path, default=Path("data/state.db"))
        sp.add_argument("--out", type=Path, default=Path("output"))
    return parser


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "run" and args.mode == "full" and args.audio_engine == "whisper":
        parser.error("--audio-engine whisper è disponibile solo con --mode audio")
    args.handles = [normalize_handle(h) for h in args.handles]
    return args


def process_video(
    meta: VideoMeta, *, mode: str, engine: str, workdir: Path, keep_files: bool,
    http, gemini, openai_client,
) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    mp4 = workdir / f"{meta.aweme_id}.mp4"
    created = [mp4]
    try:
        download_video(http, meta.mp4_url, meta.mp4_size, mp4)
        if mode == "full":
            return analyze_with_gemini(gemini, mp4, "full")
        audio = extract_audio(mp4)
        created.append(audio)
        if engine == "whisper":
            return analyze_with_whisper(openai_client, gemini, audio)
        return analyze_with_gemini(gemini, audio, "audio")
    finally:
        if not keep_files:
            for path in created:
                path.unlink(missing_ok=True)


def export_command(store: Store, handles: list[str], out: Path) -> tuple[Path, Path] | None:
    records = store.done_records(handles)
    if not records:
        log.warning("Nessun video analizzato per %s: niente da esportare", ", ".join(handles))
        return None
    paths = write_outputs(build_rows(records), out, datetime.now().strftime("%Y%m%d-%H%M"))
    log.info("Export: %s (%d righe) e %s", paths[0], len(records), paths[1])
    return paths


def run_command(args, *, sc_client, http, gemini, openai_client, store: Store) -> int:
    done = failed = skipped = failed_profiles = 0
    for handle in args.handles:
        try:
            metas = fetch_profile_videos(sc_client, handle, sort=args.sort, limit=args.limit)
        except ScrapeCreatorsError as exc:
            log.error("%s: scraping fallito: %s", handle, exc)
            failed_profiles += 1
            continue
        for meta in metas:
            store.upsert_meta(meta)
        todo = [m for m in metas if store.needs_processing(m.aweme_id, args.mode)]
        skipped += len(metas) - len(todo)
        log.info("%s: %d video trovati, %d da processare", handle, len(metas), len(todo))
        for index, meta in enumerate(todo, 1):
            log.info("%s [%d/%d] %s", handle, index, len(todo), meta.aweme_id)
            try:
                analysis = process_video(
                    meta, mode=args.mode, engine=args.audio_engine, workdir=args.workdir,
                    keep_files=args.keep_files, http=http, gemini=gemini, openai_client=openai_client,
                )
            except Exception as exc:  # un video fallito non deve fermare il batch
                store.mark_failed(meta.aweme_id, f"{type(exc).__name__}: {exc}")
                log.warning("%s: fallito (%s: %s)", meta.aweme_id, type(exc).__name__, exc)
                failed += 1
                continue
            store.mark_done(meta.aweme_id, args.mode, analysis)
            done += 1
    export_command(store, args.handles, args.out)
    log.info(
        "Riepilogo: %d analizzati, %d già fatti, %d falliti, %d profili non raggiunti",
        done, skipped, failed, failed_profiles,
    )
    return 1 if failed or failed_profiles else 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    store = Store(args.db)
    if args.command == "export":
        return 0 if export_command(store, args.handles, args.out) else 1

    from google import genai

    gemini = genai.Client(api_key=require_env("GEMINI_API_KEY"))
    openai_client = None
    if args.audio_engine == "whisper":
        from openai import OpenAI

        openai_client = OpenAI(api_key=require_env("OPENAI_API_KEY"))
    with make_client(require_env("SCRAPECREATORS_API_KEY")) as sc_client, httpx.Client(
        timeout=120.0, follow_redirects=True
    ) as http:
        return run_command(
            args, sc_client=sc_client, http=http, gemini=gemini,
            openai_client=openai_client, store=store,
        )


if __name__ == "__main__":
    sys.exit(main())
