import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from contracts import load_json, save_json
from contracts.faces import FaceBox, Faces

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "fake_faces.json"


def fixture_data() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fixture_loads():
    faces = load_json(Faces, FIXTURE)
    assert faces.video_id.startswith("fake_")
    assert [len(s.faces) for s in faces.samples] == [1, 1, 2, 0]


def test_round_trip(tmp_path):
    faces = load_json(Faces, FIXTURE)
    save_json(faces, tmp_path / "faces.json")
    assert load_json(Faces, tmp_path / "faces.json") == faces


def test_samples_default_empty():
    data = fixture_data()
    del data["samples"]
    assert Faces.model_validate(data).samples == []


def test_box_on_the_frame_edge_is_allowed():
    FaceBox(x=0.8, y=0.7, w=0.2, h=0.3, score=1.0)


@pytest.mark.parametrize("box", [
    {"x": 0.9, "y": 0.1, "w": 0.2, "h": 0.2, "score": 0.9},   # past the right edge
    {"x": 0.1, "y": 0.9, "w": 0.2, "h": 0.2, "score": 0.9},   # past the bottom edge
    {"x": -0.1, "y": 0.1, "w": 0.2, "h": 0.2, "score": 0.9},  # negative
    {"x": 0.1, "y": 0.1, "w": 0.0, "h": 0.2, "score": 0.9},   # no width
    {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2, "score": 1.5},   # score above 1
    {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2},                 # score missing
])
def test_bad_boxes_rejected(box):
    with pytest.raises(ValidationError):
        FaceBox.model_validate(box)


@pytest.mark.parametrize("times", [[1.0, 0.5], [0.5, 0.5]])
def test_samples_must_be_sorted_without_repeats(times):
    data = fixture_data()
    data["samples"] = [{"t": t, "faces": []} for t in times]
    with pytest.raises(ValidationError):
        Faces.model_validate(data)


def test_samples_past_duration_rejected():
    data = fixture_data()
    data["samples"] = [{"t": 44.0, "faces": []}]
    with pytest.raises(ValidationError):
        Faces.model_validate(data)


@pytest.mark.parametrize("changes", [{"sample_rate": 0}, {"width": 0}, {"video_id": "has space"}, {"extra": 1}])
def test_bad_header_rejected(changes):
    data = fixture_data()
    data.update(changes)
    with pytest.raises(ValidationError):
        Faces.model_validate(data)
