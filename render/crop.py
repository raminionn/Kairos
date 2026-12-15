"""Face-guided 9:16 crop: follow the main face with a smoothed crop, one track per shot.

Reads faces.json and understanding.json (for shots) from the clips.json folder. When there
is nothing to follow, face_filter() returns None and render keeps its fixed centre crop.
"""
from __future__ import annotations

from pathlib import Path
from statistics import median

from contracts import Understanding, load_json
from contracts.faces import FaceSample, Faces

WIDTH, HEIGHT = 1080, 1920
SMOOTH_SECONDS = 2.0  # moving average window for the face centre
DEAD_ZONE = 0.04      # centre changes smaller than this (fraction of frame width) are ignored
MAX_PIECES = 120      # keeps the FFmpeg expression short on long clips

Piece = tuple[float, float, float, float]  # t0, t1 (seconds from clip start), x at t0, x at t1


def load_faces(folder: Path) -> Faces | None:
    """faces.json next to clips.json, or None if it is missing or unreadable."""
    try:
        return load_json(Faces, Path(folder) / "faces.json")
    except (OSError, ValueError):
        return None


def load_cuts(folder: Path) -> list[float]:
    """Shot start times from understanding.json next to clips.json ([] if there are none)."""
    try:
        shots = load_json(Understanding, Path(folder) / "understanding.json").shots
    except (OSError, ValueError):
        return []
    return [s.start for s in shots if s.start > 0]


def main_face_centre(sample: FaceSample) -> float | None:
    """Horizontal centre (0 to 1) of the largest face, or None if there is no face."""
    if not sample.faces:
        return None
    face = max(sample.faces, key=lambda f: f.w * f.h)
    return face.x + face.w / 2


def fill_gaps(values: list[float | None], fallback: float) -> list[float]:
    """Samples without a face keep the last known centre (the next one at the start)."""
    known = [v for v in values if v is not None]
    last = known[0] if known else fallback
    filled = []
    for v in values:
        last = v if v is not None else last
        filled.append(last)
    return filled


def hold_small_moves(values: list[float]) -> list[float]:
    """Ignore moves inside the dead zone, so a still speaker gives a still crop."""
    held, current = [], values[0]
    for v in values:
        if abs(v - current) > DEAD_ZONE:
            current = v
        held.append(current)
    return held


def moving_average(values: list[float], window: int) -> list[float]:
    half = window // 2
    return [sum(values[max(0, i - half):i + half + 1]) / len(values[max(0, i - half):i + half + 1])
            for i in range(len(values))]


def crop_x(centre: float, scaled_width: int) -> float:
    """Left edge of the crop in scaled pixels, kept inside the frame."""
    return round(min(max(centre * scaled_width - WIDTH / 2, 0), scaled_width - WIDTH), 1)


def crop_pieces(faces: Faces, cuts: list[float], start: float, end: float, scaled_width: int) -> list[Piece] | None:
    """Piecewise linear crop position over the clip, or None if the clip has no faces."""
    samples = [s for s in faces.samples if start <= s.t <= end]
    centres = [main_face_centre(s) for s in samples]
    known = [c for c in centres if c is not None]
    if not known:
        return None
    fallback = median(known)
    window = max(1, round(SMOOTH_SECONDS * faces.sample_rate))
    edges = [start] + [c for c in cuts if start < c < end] + [end]
    pieces: list[Piece] = []
    for a, b in zip(edges, edges[1:]):  # one track per shot: never glide across a cut
        shot = [(s.t, c) for s, c in zip(samples, centres) if a <= s.t < b or (b == end and s.t == end)]
        values = fill_gaps([c for _, c in shot], fallback) if shot else [fallback]
        values = moving_average(hold_small_moves(values), window)
        points = [(a, values[0])] + [(t, v) for (t, _), v in zip(shot, values)] + [(b, values[-1])]
        xs = [(t - start, crop_x(v, scaled_width)) for t, v in points]
        pieces += [(t0, t1, x0, x1) for (t0, x0), (t1, x1) in zip(xs, xs[1:]) if t1 > t0]
    return merge_flat(pieces)


def merge_flat(pieces: list[Piece]) -> list[Piece]:
    """Join neighbouring pieces that stand still at the same x, then thin out if still too many."""
    merged: list[Piece] = []
    for p in pieces:
        last = merged[-1] if merged else None
        if last and last[2] == last[3] == p[2] == p[3]:
            merged[-1] = (last[0], p[1], last[2], p[3])
        else:
            merged.append(p)
    while len(merged) > MAX_PIECES:
        merged = [(a[0], b[1], a[2], b[3]) for a, b in zip(merged[::2], merged[1::2])] + (
            [merged[-1]] if len(merged) % 2 else [])
    return merged


def x_expression(pieces: list[Piece]) -> str:
    """FFmpeg expression for the crop x at time t (a flat sum, so there is no deep nesting)."""
    terms = []
    for i, (t0, t1, x0, x1) in enumerate(pieces):
        value = f"{x0}" if x0 == x1 else f"({x0}+{round(x1 - x0, 1)}*(t-{t0:.3f})/{t1 - t0:.3f})"
        gates = ([f"gte(t,{t0:.3f})"] if i > 0 else []) + ([f"lt(t,{t1:.3f})"] if i < len(pieces) - 1 else [])
        terms.append("*".join(gates + [value]))
    return "+".join(terms)


def face_filter(faces: Faces | None, cuts: list[float], start: float, end: float) -> str | None:
    """FFmpeg video filter for a face-guided 1080x1920 crop, or None to keep the centre crop."""
    if faces is None or faces.width * HEIGHT <= faces.height * WIDTH:  # already 9:16 or taller
        return None
    scaled_width = max(WIDTH, round(faces.width * HEIGHT / faces.height / 2) * 2)
    pieces = crop_pieces(faces, cuts, start, end, scaled_width)
    if pieces is None:
        return None
    return f"scale={scaled_width}:{HEIGHT},crop={WIDTH}:{HEIGHT}:x='{x_expression(pieces)}':y=0,setsar=1"
