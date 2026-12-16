"""Command line entry point: one video in, understanding.json out.

    python -m understanding.run data/videos/x.mp4 [--id my_id] [--out some/folder]

Runs ingest, ASR, the router, the vision path (vision/both routes), the genre classifier,
shot detection and face detection, then writes data/work/<video_id>/understanding.json with
media.json and faces.json next to it.

If the vision path fails: on the both route the run continues with the transcript only and
prints a warning; on the vision route it stops with exit code 1 and writes no understanding.json.
If shot detection fails, shots is empty and a warning is printed. The same goes for faces:
if face detection fails (or OpenCV is not installed), faces.json has no samples and a warning is printed.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

from contracts import MediaInfo, Segment, Shot, Understanding, Word, save_json
from contracts.faces import Faces
from understanding.asr import ASRResult, transcribe
from understanding.config import FACES, GENRE, REPO_ROOT, VISION, WORK_DIR
from understanding.genre import GenreResult, classify_genre
from understanding.genre import estimate_cost as estimate_genre_cost
from understanding.ingest import ingest
from understanding.openrouter import reset_usage, usage
from understanding.router import RouteDecision, choose_route, words_per_minute
from understanding.shots import detect_shots
from understanding.vision import (VisionError, VisionResult, describe_video, error_text, estimate_cost,
                                 merge_segments)


class RunError(Exception):
    """The run cannot produce a useful understanding.json."""


def segments_for_route(route: str, asr: ASRResult, vision: Optional[VisionResult]) -> List[Segment]:
    visual = vision.segments if vision is not None else []
    if route == "vision":
        return visual
    if route == "both":
        return merge_segments(asr.segments, visual)
    return asr.segments


def words_for_route(route: str, asr: ASRResult) -> List[Word]:
    return [] if route == "vision" else asr.words


def build_understanding(
    media: MediaInfo,
    asr: ASRResult,
    decision: RouteDecision,
    segments: List[Segment],
    genre: GenreResult,
    shots: Optional[List[Shot]] = None,
) -> Understanding:
    data = {
        "video_id": media.video_id,
        "duration": media.duration,
        "route": decision.route,
        "speech_ratio": asr.speech_ratio,
        "asr_confidence": asr.asr_confidence,
        "genre": genre.genre,
        "genre_confidence": genre.confidence,
        "words": [w.model_dump() for w in words_for_route(decision.route, asr)],
        "segments": [s.model_dump() for s in segments],
        "shots": [s.model_dump() for s in shots or []],
    }
    return Understanding.model_validate(data)


def stub_notes(route: str, vision: Optional[VisionResult], genre: GenreResult) -> List[str]:
    notes = []
    if vision is not None and vision.is_stub:
        if route == "vision":
            notes.append("vision path not built yet: segments are empty")
        else:
            notes.append("vision path not built yet: segments have text only")
    if genre.is_stub:
        notes.append("genre classifier not built yet: genre is 'unknown'")
    return notes


def print_dry_run(media: MediaInfo, decision: RouteDecision) -> None:
    print("DRY RUN   no API calls made, no understanding.json written")
    print(f"video_id  {media.video_id} ({media.duration:.1f} s)")
    print(f"route     {decision.route} ({decision.reason})")
    vision_dollars = 0.0
    if decision.route == "transcript":
        print("frames    0 (transcript route: the vision path is not used)")
    else:
        frames, vision_dollars = estimate_cost(media.duration, VISION)
        spacing = media.duration / frames if frames >= VISION.max_frames else VISION.frame_interval_s
        print(f"frames    {frames} (one every {spacing:.1f} s, cap {VISION.max_frames})")
        print(f"vision    est ${vision_dollars:.4f} with {VISION.model}"
              f" (about {VISION.est_tokens_in_per_frame} tokens in, {VISION.est_tokens_out_per_frame} out per frame)")
    genre_dollars = estimate_genre_cost(GENRE)
    print(f"genre     est ${genre_dollars:.4f} with {GENRE.model}"
          f" (1 call, about {GENRE.est_tokens_in} tokens in, {GENRE.est_tokens_out} out)")
    print(f"total     est ${vision_dollars + genre_dollars:.4f} (upper bound: cached frames and genre cost nothing)")


def run_vision(media: MediaInfo, route: str) -> Optional[VisionResult]:
    if route not in ("vision", "both"):
        return None
    try:
        return describe_video(media)
    except Exception as e:  # any vision failure, not only API errors (issue #21)
        reason = error_text(e)
        if route == "vision":
            raise RunError(f"the vision route needs frame descriptions, but the vision path failed: {reason}") from e
        print(f"WARNING   vision path failed, continuing with the transcript only: {reason}", file=sys.stderr)
        return None


def run_shots(media: MediaInfo) -> List[Shot]:
    try:
        return detect_shots(REPO_ROOT / media.source_path, media.duration)
    except (subprocess.CalledProcessError, RuntimeError, OSError) as e:
        print(f"WARNING   shot detection failed, shots is empty: {e}", file=sys.stderr)
        return []


def no_faces(media: MediaInfo) -> Faces:
    width, height = (media.height, media.width) if media.rotation in (90, 270) else (media.width, media.height)
    return Faces(video_id=media.video_id, duration=media.duration, width=width, height=height,
                 sample_rate=FACES.sample_rate, samples=[])


def run_faces(media: MediaInfo) -> Faces:
    """Face boxes for faces.json. OpenCV is imported here, so a missing install only loses faces."""
    try:
        from understanding.faces import detect_faces
        return detect_faces(media)
    except Exception as e:
        print(f"WARNING   face detection failed, faces.json has no samples: {error_text(e)}", file=sys.stderr)
        return no_faces(media)


def print_usage() -> None:
    used = usage()
    print(f"api       {used.calls} calls, {used.prompt_tokens} tokens in, {used.completion_tokens} tokens out")


def run(video: Path, video_id: Optional[str] = None, out_dir: Optional[Path] = None,
        dry_run: bool = False) -> Optional[Path]:
    reset_usage()
    media = ingest(video, video_id)
    asr = transcribe(media)
    wpm = words_per_minute(len(asr.words), media.duration)
    decision = choose_route(asr.speech_ratio, asr.asr_confidence, wpm)
    if dry_run:
        print_dry_run(media, decision)
        return None
    out_path = Path(out_dir or WORK_DIR / media.video_id) / "understanding.json"
    faces_path = out_path.with_name("faces.json")
    for old in (out_path, faces_path):
        old.unlink(missing_ok=True)  # a failed run must not leave the last run's files behind
    vision = run_vision(media, decision.route)
    segments = segments_for_route(decision.route, asr, vision)
    genre = classify_genre(segments, media.duration)
    shots = run_shots(media)
    started = time.perf_counter()
    faces = run_faces(media)
    faces_seconds = time.perf_counter() - started
    understanding = build_understanding(media, asr, decision, segments, genre, shots)

    save_json(understanding, out_path)
    save_json(media, out_path.with_name("media.json"))  # decision and render look for it next to understanding.json
    save_json(faces, faces_path)  # render reads it for the vertical crop

    print(f"video_id  {media.video_id}")
    print(f"route     {decision.route} ({decision.reason})")
    print(f"metrics   speech_ratio {asr.speech_ratio:.3f}, asr_confidence {asr.asr_confidence:.3f}, {wpm:.0f} wpm")
    print(f"content   {len(understanding.words)} words, {len(understanding.segments)} segments,"
          f" {len(understanding.shots)} shots")
    print(f"genre     {genre.genre} ({genre.confidence:.2f})")
    with_face = sum(1 for s in faces.samples if s.faces)
    print(f"faces     {len(faces.samples)} samples, {with_face} with a face ({faces_seconds:.1f} s)")
    for note in stub_notes(decision.route, vision, genre):
        print(f"STUB      {note}")
    print(f"wrote     {display_path(out_path)}")
    print_usage()
    return out_path


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Video in, understanding.json out.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--id", dest="video_id", default=None, help="override the video id")
    parser.add_argument("--out", type=Path, default=None, help="output folder (default data/work/<video_id>)")
    parser.add_argument("--dry-run", action="store_true", help="show frames and estimated cost, call no API")
    args = parser.parse_args()
    try:
        run(args.video, args.video_id, args.out, args.dry_run)
    except (RunError, OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as e:
        # bad input (missing file, not a video, outside the repo, no FFmpeg) or a failed run:
        # one clear line for the user and the API runner instead of a traceback
        print(f"error: {e if isinstance(e, RunError) else error_text(e)}", file=sys.stderr)
        print_usage()
        sys.exit(1)


if __name__ == "__main__":
    main()
