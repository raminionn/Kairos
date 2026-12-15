import json

import pytest

from contracts.faces import Faces
from render.crop import (DEAD_ZONE, crop_pieces, face_filter, load_cuts, load_faces, main_face_centre,
                         x_expression)

SCALED = 3414  # 1280x720 scaled to a height of 1920
MAX_X = SCALED - 1080


def box(centre, w=0.1, h=0.2):
    return {"x": round(centre - w / 2, 4), "y": 0.2, "w": w, "h": h, "score": 0.9}


def faces(centres, rate=2.0, width=1280, height=720, duration=60.0):
    """centres[i] is the main face centre at t = i / rate (None = no face)."""
    samples = [{"t": i / rate, "faces": [] if c is None else [box(c)]} for i, c in enumerate(centres)]
    return Faces.model_validate({"video_id": "fake", "duration": duration, "width": width, "height": height,
                                 "sample_rate": rate, "samples": samples})


def x_at(pieces, t):
    """Evaluate the FFmpeg expression in Python (gte, lt and arithmetic mean the same here)."""
    return eval(x_expression(pieces), {"gte": lambda a, b: float(a >= b), "lt": lambda a, b: float(a < b), "t": t})


def centre_of_crop(pieces, t):
    return (x_at(pieces, t) + 540) / SCALED


def test_largest_face_is_the_main_face():
    sample = faces([0.5]).samples[0].model_copy(update={"faces": [
        faces([0.2]).samples[0].faces[0],
        faces([0.8]).samples[0].faces[0].model_copy(update={"w": 0.2, "x": 0.7})]})
    assert main_face_centre(sample) == pytest.approx(0.8)


def test_crop_follows_a_still_face():
    pieces = crop_pieces(faces([0.3] * 20), [], 0.0, 9.5, SCALED)
    assert len(pieces) == 1
    assert centre_of_crop(pieces, 0.0) == pytest.approx(0.3, abs=0.001)
    assert centre_of_crop(pieces, 9.0) == pytest.approx(0.3, abs=0.001)


@pytest.mark.parametrize("centre,expected", [(0.05, 0.0), (0.95, MAX_X)])
def test_crop_stays_inside_the_frame(centre, expected):
    pieces = crop_pieces(faces([centre] * 10), [], 0.0, 4.5, SCALED)
    assert x_at(pieces, 2.0) == expected


def test_only_samples_inside_the_clip_count():
    track = [0.2] * 20 + [0.8] * 20  # left for 10 s, then right
    pieces = crop_pieces(faces(track), [], 12.0, 18.0, SCALED)
    assert centre_of_crop(pieces, 0.0) == pytest.approx(0.8, abs=0.001)
    assert centre_of_crop(pieces, 5.0) == pytest.approx(0.8, abs=0.001)


def test_times_are_relative_to_the_clip_start():
    track = [0.2] * 30 + [0.8] * 30  # face moves from left to right at 15 s
    pieces = crop_pieces(faces(track), [15.0], 10.0, 20.0, SCALED)
    assert centre_of_crop(pieces, 2.0) == pytest.approx(0.2, abs=0.001)   # source time 12 s
    assert centre_of_crop(pieces, 8.0) == pytest.approx(0.8, abs=0.001)   # source time 18 s


def test_jitter_inside_the_dead_zone_gives_a_still_crop():
    jitter = [0.5 + (DEAD_ZONE * 0.8 if i % 2 else 0) for i in range(20)]
    pieces = crop_pieces(faces(jitter), [], 0.0, 9.5, SCALED)
    assert len(pieces) == 1 and pieces[0][2] == pieces[0][3]


def test_crop_glides_without_a_cut():
    track = [0.2] * 10 + [0.8] * 10
    pieces = crop_pieces(faces(track), [], 0.0, 9.5, SCALED)
    middle = centre_of_crop(pieces, 5.0)
    assert 0.2 < middle < 0.8  # moving, not jumping
    assert centre_of_crop(pieces, 9.4) == pytest.approx(0.8, abs=0.001)


def test_crop_jumps_at_a_cut_instead_of_gliding():
    track = [0.2] * 10 + [0.8] * 10
    pieces = crop_pieces(faces(track), [5.0], 0.0, 9.5, SCALED)
    assert centre_of_crop(pieces, 4.99) == pytest.approx(0.2, abs=0.001)
    assert centre_of_crop(pieces, 5.0) == pytest.approx(0.8, abs=0.001)


def test_missing_faces_keep_the_last_position():
    pieces = crop_pieces(faces([0.3, 0.3, None, None, None, 0.3]), [], 0.0, 2.5, SCALED)
    assert centre_of_crop(pieces, 1.5) == pytest.approx(0.3, abs=0.001)


def test_shot_without_faces_uses_the_clip_median():
    track = [0.3] * 10 + [None] * 10
    pieces = crop_pieces(faces(track), [5.0], 0.0, 9.5, SCALED)
    assert centre_of_crop(pieces, 7.0) == pytest.approx(0.3, abs=0.001)


def test_long_clip_keeps_a_short_expression():
    track = [0.2 + 0.6 * (i % 7) / 6 for i in range(1200)]  # a face that keeps moving for 10 min
    pieces = crop_pieces(faces(track, duration=600.0), [], 0.0, 599.5, SCALED)
    assert len(pieces) <= 120
    assert 0 <= x_at(pieces, 300.0) <= MAX_X


# --- when to keep the centre crop

def test_no_faces_in_the_clip_keeps_the_centre_crop():
    assert face_filter(faces([None] * 10), [], 0.0, 4.5) is None


def test_no_faces_file_keeps_the_centre_crop():
    assert face_filter(None, [], 0.0, 4.5) is None


def test_portrait_source_keeps_the_centre_crop():
    assert face_filter(faces([0.3] * 10, width=720, height=1280), [], 0.0, 4.5) is None


def test_filter_shape():
    f = face_filter(faces([0.3] * 10), [], 0.0, 4.5)
    assert f.startswith("scale=3414:1920,crop=1080:1920:x='") and f.endswith("':y=0,setsar=1")


# --- reading the files next to clips.json

def test_load_faces_from_the_fixture_folder(tmp_path):
    (tmp_path / "faces.json").write_text(json.dumps(faces([0.3, None]).model_dump()))
    assert len(load_faces(tmp_path).samples) == 2


@pytest.mark.parametrize("content", [None, "not json", '{"video_id": "x"}'])
def test_missing_or_bad_faces_file_is_none(tmp_path, content):
    if content is not None:
        (tmp_path / "faces.json").write_text(content)
    assert load_faces(tmp_path) is None


def test_cuts_come_from_understanding_shots(tmp_path):
    understanding = {"video_id": "x", "duration": 20.0, "route": "transcript", "speech_ratio": 0.9,
                     "asr_confidence": 0.9, "words": [], "segments": [],
                     "shots": [{"start": 0.0, "end": 8.0}, {"start": 8.0, "end": 20.0}]}
    (tmp_path / "understanding.json").write_text(json.dumps(understanding))
    assert load_cuts(tmp_path) == [8.0]


@pytest.mark.parametrize("content", [None, "{}"])
def test_missing_or_bad_understanding_gives_no_cuts(tmp_path, content):
    if content is not None:
        (tmp_path / "understanding.json").write_text(content)
    assert load_cuts(tmp_path) == []
