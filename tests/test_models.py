import json

import pytest

from render.models import ClipsFileError, load_clips


def write(tmp_path, data):
    p = tmp_path / "clips.json"
    p.write_text(json.dumps(data))
    return p


def clip(**over):
    base = {"id": "c1", "start": 1.0, "end": 9.5, "rank": 1}
    base.update(over)
    return base


def test_bare_list_and_extra_fields_ignored(tmp_path):
    f = load_clips(write(tmp_path, [clip(title="x", score=0.9)]))
    assert f.clips[0].id == "c1" and f.clips[0].duration == 8.5
    assert f.source is None


def test_wrapped_object_with_source(tmp_path):
    f = load_clips(write(tmp_path, {"source": "in.mp4", "clips": [clip()]}))
    assert f.source == "in.mp4" and len(f.clips) == 1


@pytest.mark.parametrize("bad", [
    clip(end=1.0), clip(start=-1), clip(id=""), clip(id="a/b"), clip(start="x"),
])
def test_invalid_clip_rejected(tmp_path, bad):
    with pytest.raises(ClipsFileError):
        load_clips(write(tmp_path, [bad]))


def test_missing_field_and_duplicates(tmp_path):
    with pytest.raises(ClipsFileError, match="missing"):
        load_clips(write(tmp_path, [{"id": "a", "start": 0, "end": 1}]))
    with pytest.raises(ClipsFileError, match="duplicate"):
        load_clips(write(tmp_path, [clip(), clip()]))


def test_missing_file(tmp_path):
    with pytest.raises(ClipsFileError, match="not found"):
        load_clips(tmp_path / "nope.json")


def test_hook_text_is_optional_and_tidied(tmp_path):
    import json
    from render.models import load_clips
    p = tmp_path / "clips.json"
    p.write_text(json.dumps([{"id": "a", "start": 0, "end": 5, "rank": 1, "hook_text": "  Big \n news "},
                             {"id": "b", "start": 0, "end": 5, "rank": 2, "hook_text": 3}]))
    a, b = load_clips(p).clips
    assert a.hook_text == "Big news" and b.hook_text == ""
