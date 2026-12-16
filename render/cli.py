"""Command line entry: python -m render <clips.json> <out_dir> [--source VIDEO]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from render.captions import (CAPTION_STYLES, DEFAULT_CAPTION_STYLE, DEFAULT_HOOK_STYLE,
                             HOOK_STYLES, CaptionsError, Word, load_words)
from render.clip import DEFAULT_BACKGROUND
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
    p.add_argument("--understanding", type=Path, default=None,
                   help="understanding.json with word times, used for captions "
                        "(default: understanding.json next to clips.json, if it exists)")
    p.add_argument("--no-captions", action="store_true", help="do not burn in captions")
    p.add_argument("--no-hook", action="store_true",
                   help="do not show the clip's hook_text at the start of the reel")
    p.add_argument("--caption-style", choices=list(CAPTION_STYLES), default=DEFAULT_CAPTION_STYLE,
                   help="caption look (default: %(default)s)")
    p.add_argument("--hook-style", choices=list(HOOK_STYLES), default=DEFAULT_HOOK_STYLE,
                   help="hook look (default: %(default)s)")
    p.add_argument("--no-background", action="store_true",
                   help="crop the video to fill the frame instead of placing it on the background image")
    return p


def _report(r: ClipResult) -> None:
    if r.ok:
        tag = (" +captions" if r.captions else "") + (" +hook" if r.hook else "")
        print(f"  ok     #{r.clip.rank} {r.clip.id}{tag} -> {r.video}")
    else:
        print(f"  FAILED #{r.clip.rank} {r.clip.id}: {r.error}", file=sys.stderr)


def _find_words(args: argparse.Namespace) -> tuple[list[Word] | None, str | None]:
    """Returns (words, fatal_error). Auto-detected files only warn; an explicit
    --understanding that cannot be read is a fatal error."""
    if args.no_captions:
        return None, None
    explicit = args.understanding is not None
    path = args.understanding or args.clips_json.parent / "understanding.json"
    if not path.is_file():
        return None, (f"understanding file not found: {path}" if explicit else None)
    try:
        words = load_words(path)
    except CaptionsError as exc:
        if explicit:
            return None, str(exc)
        print(f"warning: {exc}; rendering without captions", file=sys.stderr)
        return None, None
    if not words:
        print(f"note: no spoken words in {path}; rendering without captions")
        return None, None
    return words, None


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

    words, fatal = _find_words(args)
    if fatal:
        print(f"error: {fatal}", file=sys.stderr)
        return 2

    print(f"Rendering {len(clips_file.clips)} clip(s) from {source}"
          f"{' with captions' if words else ''}")
    try:
        background = None if args.no_background else DEFAULT_BACKGROUND
        results = render_all(clips_file.clips, source, args.out_dir, on_result=_report,
                             words=words, background=background, hook=not args.no_hook,
                             caption_style=args.caption_style, hook_style=args.hook_style)
    except FFmpegError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    failed = [r for r in results if not r.ok]
    print(f"Done: {len(results) - len(failed)} rendered, {len(failed)} failed.")
    return 1 if failed else 0
