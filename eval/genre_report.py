"""Genre report: compare the genre classifier with the hand labels in eval/labels.csv.

    python -m eval.genre_report          dry run: cached genre results only, no API call
    python -m eval.genre_report --run    also classify videos with no cached result (one call each)

Vision descriptions are never requested here. A video on the vision or both route is only
classified once all its frames are in the vision cache (run python -m understanding.run on it).
Every new genre result is cached, so running the report again costs nothing.
"""

import argparse
import csv
from pathlib import Path
from typing import Dict, List, Optional, Union

import httpx

from contracts import MediaInfo, Segment
from eval.labels import LABELS_PATH, Label, load_labels, match, summary
from eval.route_report import find_videos
from understanding.asr import ASRResult, transcribe
from understanding.config import GENRE, REPO_ROOT, VIDEOS_DIR, VISION
from understanding.genre import build_prompt, classify_genre, estimate_cost, genre_cache_key, load_cached_genre
from understanding.ingest import ingest
from understanding.openrouter import reset_usage, usage
from understanding.router import choose_route, words_per_minute
from understanding.run import segments_for_route
from understanding.vision import (Frame, VisionResult, frame_cache_key, frame_times, frames_to_segments,
                                  load_cached_description)

COLUMNS = ["video_id", "route", "expected_genre", "genre", "confidence", "source", "match"]
DEFAULT_OUT = REPO_ROOT / "scratch" / "genre_report.csv"
NOT_CACHED = "not cached (use --run)"

Row = Dict[str, Union[str, float]]


def cached_segments(media: MediaInfo, route: str, asr: ASRResult) -> Optional[List[Segment]]:
    """The segments understanding.run would classify, built from caches only.
    None when the route needs frame descriptions that are not all cached yet."""
    if route == "transcript":
        return asr.segments
    times = frame_times(media.duration, VISION.frame_interval_s, VISION.max_frames)
    descriptions = [load_cached_description(frame_cache_key(media.sha256, t, VISION)) for t in times]
    if any(d is None for d in descriptions):
        return None
    frames = [Frame(time=t, path=Path()) for t in times]
    visual = VisionResult(frames_to_segments(frames, descriptions, media.duration), is_stub=False)
    return segments_for_route(route, asr, visual)


def genre_row(video_id: str, route: str, segments: Optional[List[Segment]], duration: float,
              expected: str, run: bool, client: Optional[httpx.Client] = None) -> Row:
    """One report row. Calls the API only when run is True and there is no cached result."""
    genre, confidence = "", ""
    if segments is None:
        source = "skipped: frames not described yet"
    elif not segments:
        source = "skipped: nothing to classify"
    else:
        cached = load_cached_genre(genre_cache_key(build_prompt(segments, duration), GENRE))
        if cached is not None:
            genre, confidence, source = cached.genre, cached.confidence, "cache"
        elif run:
            result = classify_genre(segments, duration, client=client)  # caches a good result itself
            genre, confidence = result.genre, result.confidence
            source = "api" if result.confidence > 0 else "api failed (genre unknown)"
        else:
            source = NOT_CACHED
    return {"video_id": video_id, "route": route, "expected_genre": expected, "genre": genre,
            "confidence": confidence, "source": source, "match": match(expected, genre)}


def report_row(video: Path, labels: Dict[str, Label], run: bool) -> Row:
    media = ingest(video)
    asr = transcribe(media)
    route = choose_route(asr.speech_ratio, asr.asr_confidence, words_per_minute(len(asr.words), media.duration)).route
    expected = labels.get(media.video_id, Label()).expected_genre
    return genre_row(media.video_id, route, cached_segments(media, route, asr), media.duration, expected, run)


def cost_line(rows: List[Row], run: bool) -> str:
    waiting = sum(1 for r in rows if r["source"] == NOT_CACHED)
    used = usage()
    if run:
        return f"api       {used.calls} calls, {used.prompt_tokens} tokens in, {used.completion_tokens} tokens out"
    return (f"dry run   no API calls made; {waiting} video(s) not cached, "
            f"--run would cost about ${waiting * estimate_cost(GENRE):.4f} with {GENRE.model}")


def write_csv(rows: List[Row], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def print_table(rows: List[Row]) -> None:
    widths = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in COLUMNS}
    print("  ".join(c.ljust(widths[c]) for c in COLUMNS))
    print("  ".join("-" * widths[c] for c in COLUMNS))
    for r in rows:
        print("  ".join(str(r[c]).ljust(widths[c]) for c in COLUMNS))


def main() -> None:
    parser = argparse.ArgumentParser(description="Genre report over a folder of videos.")
    parser.add_argument("--videos", type=Path, default=VIDEOS_DIR)
    parser.add_argument("--labels", type=Path, default=LABELS_PATH, help="hand labels (default eval/labels.csv)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--run", action="store_true", help="classify videos with no cached genre (paid, one call each)")
    args = parser.parse_args()
    labels = load_labels(args.labels)
    reset_usage()

    rows = []
    for video in find_videos(args.videos):
        print(f"processing {video.name} ...", flush=True)
        try:
            rows.append(report_row(video, labels, args.run))
        except Exception as e:  # one bad video should not stop the report
            print(f"  skipped {video.name}: {e}")
    if not rows:
        print(f"no videos processed in {args.videos}")
        return
    write_csv(rows, args.out)
    print()
    print_table(rows)
    print(f"\n{summary('genres', rows)}")
    print(cost_line(rows, args.run))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
