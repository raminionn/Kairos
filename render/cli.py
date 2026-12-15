"""Command line entry: python -m render <clips.json> <out_dir> [--source VIDEO]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from render.crop import load_cuts, load_faces
from render.ffmpeg import FFmpegError
from render.models import ClipsFileError, load_clips
from render.pipeline import ClipResult, render_all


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


def _report(r: ClipResult) -> None:
    if r.ok:
        print(f"  ok     #{r.clip.rank} {r.clip.id} -> {r.video}")
    else:
        print(f"  FAILED #{r.clip.rank} {r.clip.id}: {r.error}", file=sys.stderr)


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

    # Optional, next to clips.json: faces.json guides the crop, understanding.json gives the cuts.
    faces = load_faces(args.clips_json.parent)
    cuts = load_cuts(args.clips_json.parent)
    print(f"Rendering {len(clips_file.clips)} clip(s) from {source}")
    if faces is not None:
        print(f"Face crop: {len(faces.samples)} face samples, {len(cuts)} shot cuts")
    try:
        results = render_all(clips_file.clips, source, args.out_dir, on_result=_report, faces=faces, cuts=cuts)
    except FFmpegError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    failed = [r for r in results if not r.ok]
    print(f"Done: {len(results) - len(failed)} rendered, {len(failed)} failed.")
    return 1 if failed else 0
