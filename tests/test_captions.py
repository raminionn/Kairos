import shutil
import subprocess

import pytest

from render.captions import Phrase, Word, build_ass, group_words
from render.clip import render_clip
from render.models import Clip


def words(spec):
    return [Word(t, s, e) for t, s, e in spec]


def test_groups_into_short_lines():
    ws = words([(f"w{i}", i * 0.3, i * 0.3 + 0.25) for i in range(9)])
    assert [p.text for p in group_words(ws)] == ["w0 w1 w2 w3", "w4 w5 w6 w7", "w8"]


def test_new_line_on_pause_and_sentence_end():
    ws = words([("Hello", 0, 0.4), ("there.", 0.5, 0.9), ("Next", 1.0, 1.3), ("bit", 3.0, 3.3)])
    assert [p.text for p in group_words(ws)] == ["Hello there.", "Next", "bit"]


def test_ass_is_yellow_and_times_are_clip_relative():
    ass = build_ass([Phrase("hi there", 10.0, 11.0)], clip_start=9.0, clip_end=20.0)
    assert "&H0000FFFF" in ass                       # yellow
    assert "Dialogue: 0,0:00:01.00,0:00:02.20,Cap" in ass  # 10s-9s = 1s, +0.2s hold


def test_phrases_outside_the_clip_are_dropped():
    assert build_ass([Phrase("early", 0, 1), Phrase("late", 50, 51)], 10, 20) is None


def test_control_characters_removed():
    ass = build_ass([Phrase("a {b} c\\d", 1, 2)], 0, 10)
    assert "{b}" not in ass and "a b cd" in ass


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_captions_are_burned_into_video(tmp_path):
    src = tmp_path / "in.mp4"
    # plain dark source so any yellow pixels must come from the captions
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=0x202020:size=1280x720:rate=25:duration=5",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
    out = tmp_path / "out.mp4"
    clip = Clip("c", 0.0, 4.0, 1)
    added = render_clip(src, clip, out, words(
        [("HELLO", 1.0, 1.5), ("WORLD", 1.6, 2.2), ("again", 2.3, 2.9)]))
    assert added is True

    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", "1.8", "-i", str(out), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    yellow = sum(1 for i in range(0, len(raw), 3)
                 if raw[i] > 200 and raw[i + 1] > 200 and raw[i + 2] < 90)
    assert yellow > 500


def test_no_words_means_no_captions(tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    src = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=640x360:rate=25:duration=3", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    assert render_clip(src, Clip("c", 0, 2, 1), tmp_path / "o.mp4") is False


# ---- loader and CLI ----
import json  # noqa: E402

from render.captions import CaptionsError, load_words  # noqa: E402
from render.cli import main  # noqa: E402


def test_load_words_reads_fixture_shape(tmp_path):
    f = tmp_path / "u.json"
    f.write_text(json.dumps({"words": [
        {"w": "FAKE", "start": 0.4, "end": 0.7},
        {"w": "", "start": 1, "end": 2},            # empty text skipped
        {"w": "bad"},                                # missing times skipped
    ]}))
    assert load_words(f) == [Word("FAKE", 0.4, 0.7)]


def test_load_words_empty_and_errors(tmp_path):
    f = tmp_path / "u.json"
    f.write_text(json.dumps({"words": []}))
    assert load_words(f) == []
    f.write_text("{nope")
    with pytest.raises(CaptionsError):
        load_words(f)
    with pytest.raises(CaptionsError, match="not found"):
        load_words(tmp_path / "missing.json")


def _dark_video(path, seconds=6):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"color=c=0x202020:size=1280x720:rate=25:duration={seconds}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


def _yellow_pixels(video, at):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return sum(1 for i in range(0, len(raw), 3) if raw[i] > 200 and raw[i + 1] > 200 and raw[i + 2] < 90)


needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


@needs_ffmpeg
def test_cli_picks_up_understanding_json_next_to_clips(tmp_path):
    _dark_video(tmp_path / "in.mp4")
    (tmp_path / "clips.json").write_text(json.dumps([{"id": "a", "start": 0, "end": 4, "rank": 1}]))
    (tmp_path / "understanding.json").write_text(json.dumps({"words": [
        {"w": "hello", "start": 1.0, "end": 1.5}, {"w": "world", "start": 1.5, "end": 2.4}]}))
    out = tmp_path / "out"
    assert main([str(tmp_path / "clips.json"), str(out), "--source", str(tmp_path / "in.mp4")]) == 0
    assert _yellow_pixels(out / "clips" / "a.mp4", 1.8) > 500


@needs_ffmpeg
def test_cli_no_captions_flag_and_bad_explicit_file(tmp_path):
    _dark_video(tmp_path / "in.mp4")
    (tmp_path / "clips.json").write_text(json.dumps([{"id": "a", "start": 0, "end": 4, "rank": 1}]))
    (tmp_path / "understanding.json").write_text(json.dumps({"words": [
        {"w": "hello", "start": 1.0, "end": 2.4}]}))
    out = tmp_path / "out"
    base = [str(tmp_path / "clips.json"), str(out), "--source", str(tmp_path / "in.mp4")]
    assert main([*base, "--no-captions"]) == 0
    assert _yellow_pixels(out / "clips" / "a.mp4", 1.8) == 0
    assert main([*base, "--understanding", str(tmp_path / "nope.json")]) == 2


def test_hook_is_a_dark_box_at_the_top_for_the_whole_clip():
    ass = build_ass([], 10, 40, hook="Nobody tells you {this}")
    assert ass is not None
    assert "Style: Hook," in ass and "&H00232323" in ass          # dark box
    assert "Dialogue: 1,0:00:00.00,0:00:30.00,Hook" in ass
    assert "Nobody tells you this" in ass                           # braces stripped


def test_hook_can_be_limited_to_the_first_seconds(monkeypatch):
    import render.captions as c
    monkeypatch.setattr(c, "HOOK_SECONDS", 3.0)
    assert "0:00:00.00,0:00:03.00,Hook" in build_ass([], 10, 40, hook="Wait")
    assert "0:00:00.00,0:00:02.00,Hook" in build_ass([], 5, 7, hook="Wait")


def test_no_hook_and_no_captions_gives_none():
    assert build_ass([], 0, 10, hook="   ") is None


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_hook_is_burned_in_for_the_whole_clip(tmp_path):
    src = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=0x202020:size=1280x720:rate=25:duration=6",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
    out = tmp_path / "out.mp4"
    added = render_clip(src, Clip("c", 0.0, 5.0, 1, hook_text="Watch this first"), out,
                        background=None)
    assert added is False  # hook only, no captions

    def white_top(t):
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1",
             "-vf", "crop=1080:500:0:0", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            capture_output=True, check=True).stdout
        return sum(1 for b in raw if b > 230)

    assert white_top(1.5) > 1500  # white hook text
    assert white_top(4.5) > 1500


def test_every_style_builds():
    from render.captions import CAPTION_STYLES, HOOK_STYLES
    ws = (Word("hi", 1, 1.4), Word("there", 1.5, 2))
    for c in CAPTION_STYLES:
        for h in HOOK_STYLES:
            assert "Style: Cap," in build_ass([Phrase("hi there", 1, 2, ws)], 0, 10, "Hook", c, h)


def test_karaoke_lights_up_one_word_at_a_time():
    ws = (Word("hi", 1, 1.4), Word("there", 1.5, 2))
    ass = build_ass([Phrase("hi there", 1, 2, ws)], 0, 10, caption_style="karaoke")
    assert "0:00:01.00,0:00:01.50,Cap,,0,0,0,,{\\c&H52D6BC&}HI{\\r} THERE" in ass
    assert "0:00:01.50,0:00:02.20,Cap,,0,0,0,,HI {\\c&H52D6BC&}THERE{\\r}" in ass


def test_bold_hook_is_capitals_and_lime_hook_has_lime_box():
    assert "WATCH THIS" in build_ass([], 0, 10, "watch this", hook_style="bold")
    assert "&H0052D6BC" in build_ass([], 0, 10, "watch this", hook_style="lime")


def test_unknown_style_is_an_error():
    with pytest.raises(ValueError):
        build_ass([], 0, 10, "x", hook_style="nope")
