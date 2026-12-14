"""Command line entry: python -m render <clips.json> <out_dir> [--source VIDEO]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from render.models import ClipsFileError, load_clips


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m render",
        description="Render each clip in clips.json as a 1080x1920 mp4 plus a jpg thumbnail.",
    )
    p.add_argument("clips_json", type=Path, help="path to clips.json")
    p.add_argument("out_dir", type=Path, help="output directory (clips/ is created inside it)")
    p.add_argument("--source", type=Path, default=None,
                   help="source video; overrides any path stored in clips.json")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        clips_file = load_clips(args.clips_json)
    except ClipsFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    source = args.source or (Path(clips_file.source) if clips_file.source else None)
    if source is None:
        print("error: no source video. Pass --source or put it in clips.json", file=sys.stderr)
        return 2

    ordered = sorted(clips_file.clips, key=lambda c: c.rank)
    print(f"Loaded {len(ordered)} clip(s) from {args.clips_json}; source: {source}")
    for c in ordered:
        print(f"  #{c.rank} {c.id}: {c.start:.2f}s -> {c.end:.2f}s ({c.duration:.1f}s)")
    print("Rendering is not implemented yet (next commit).")
    return 0
