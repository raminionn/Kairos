"""Hand labels for the test videos, read from eval/labels.csv.

Columns: video (file name without extension), expected_route (transcript, vision or both),
expected_genre (a name from contracts/genres.py). Empty cells mean "not labelled yet".
Extra columns (such as genre_confirmed) are ignored by the reports.
"""

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping

from contracts.genres import check_genre

LABELS_PATH = Path(__file__).resolve().parent / "labels.csv"
ROUTES = ("transcript", "vision", "both")


@dataclass(frozen=True)
class Label:
    expected_route: str = ""
    expected_genre: str = ""


def video_key(name: str) -> str:
    """Same id rule as understanding/ingest.py, so labels match video_id."""
    return name.strip().lower().replace(" ", "_")


def load_labels(path: Path = LABELS_PATH) -> Dict[str, Label]:
    """Labels by video id. A missing file gives no labels; a bad value raises ValueError."""
    if not path.is_file():
        return {}
    labels = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            video = video_key(row.get("video") or "")
            if not video:
                continue
            route = (row.get("expected_route") or "").strip().lower()
            genre = (row.get("expected_genre") or "").strip().lower()
            if route and route not in ROUTES:
                raise ValueError(f"{path.name}: {video}: expected_route {route!r} is not one of {', '.join(ROUTES)}")
            if genre:
                try:
                    check_genre(genre)
                except ValueError as e:
                    raise ValueError(f"{path.name}: {video}: {e}") from None
            labels[video] = Label(route, genre)
    return labels


def match(expected: str, actual: str) -> str:
    """'yes' or 'no', or '' when there is no label (or no result) to compare."""
    if not expected or not actual:
        return ""
    return "yes" if expected == actual else "no"


def summary(name: str, rows: List[Mapping[str, object]]) -> str:
    """For example 'routes: 3/4 match, 1 without a label'."""
    compared = [r for r in rows if r["match"]]
    hits = sum(1 for r in compared if r["match"] == "yes")
    return f"{name}: {hits}/{len(compared)} match, {len(rows) - len(compared)} not compared"
