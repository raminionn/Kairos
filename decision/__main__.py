"""python -m decision <understanding.json> <clips.json> [--media PATH] [--config PATH] [--top N]"""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from decision.llm import FatalLLMError
from decision.run import CONFIG, load_config, run


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m decision")
    p.add_argument("understanding", type=Path)
    p.add_argument("clips", type=Path)
    p.add_argument("--media", type=Path, help="media.json (default: next to the input file)")
    p.add_argument("--config", type=Path, default=CONFIG)
    p.add_argument("--top", type=int, help="number of clips to write (default: top_n in config)")
    a = p.parse_args()
    load_dotenv(Path.cwd() / ".env")  # .env in the folder you run from
    config = load_config(a.config)
    if a.top is not None and a.top < 1:
        p.error("--top must be 1 or more")
    if a.top:
        config["top_n"] = a.top
    try:
        result = run(a.understanding, a.clips, config, media_path=a.media)
    except FatalLLMError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"wrote {len(result.clips)} clips to {a.clips}")


if __name__ == "__main__":
    main()
