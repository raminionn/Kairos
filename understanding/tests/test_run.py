import subprocess
import sys
from pathlib import Path

import pytest

import understanding.run as run_module
from contracts import MediaInfo, Segment, Shot, Understanding, Word, load_json
from contracts.faces import FaceBox, Faces, FaceSample
from understanding import faces as faces_module
from understanding.asr import ASRResult
from understanding.genre import GenreResult
from understanding.router import RouteDecision
from understanding.run import build_understanding, segments_for_route, stub_notes
from understanding.vision import VisionResult

MEDIA = MediaInfo(
    video_id="t1", source_path="data/videos/t1.mp4", sha256="0" * 64, duration=10.0,
    width=640, height=360, fps=25.0, has_audio=True, video_codec="h264", audio_codec="aac",
    audio_path="data/work/t1/audio.wav", audio_sample_rate=16000, audio_channels=1,
)
ASR = ASRResult(
    duration=10.0, speech_ratio=0.9, asr_confidence=0.9,
    words=[Word(w="hi", start=1.0, end=1.4)],
    segments=[Segment(start=1.0, end=1.4, text="hi")],
)
VISION = VisionResult([Segment(start=0.0, end=10.0, visual="a cat")])
GENRE = GenreResult("talk", 0.8)
SHOTS = [Shot(start=0.0, end=4.0), Shot(start=4.0, end=10.0)]


FACES = Faces(video_id="t1", duration=10.0, width=640, height=360, sample_rate=2.0,
              samples=[FaceSample(t=0.0, faces=[FaceBox(x=0.4, y=0.2, w=0.1, h=0.3, score=0.9)]),
                       FaceSample(t=0.5, faces=[])])


@pytest.fixture(autouse=True)
def fake_shots(monkeypatch):
    """No FFmpeg and no OpenCV in these tests: the fake videos do not exist."""
    monkeypatch.setattr(run_module, "detect_shots", lambda src, duration: SHOTS)
    monkeypatch.setattr(faces_module, "detect_faces", lambda media: FACES)


def build(route, vision=None):
    segments = segments_for_route(route, ASR, vision)
    return build_understanding(MEDIA, ASR, RouteDecision(route, "test"), segments, GENRE)


def test_transcript_route_keeps_words_and_text():
    u = build("transcript")
    assert len(u.words) == 1 and u.segments[0].text == "hi" and u.genre == "talk"


def test_vision_route_drops_words_and_uses_visuals():
    u = build("vision", VISION)
    assert u.words == [] and [(s.text, s.visual) for s in u.segments] == [(None, "a cat")]


def test_vision_route_with_stub_is_still_valid():
    u = build("vision", VisionResult(is_stub=True))
    assert u.words == [] and u.segments == []


def test_both_route_merges():
    u = build("both", VISION)
    assert [(s.text, s.visual) for s in u.segments] == [("hi", "a cat")]


def test_out_folder_gets_media_json_next_to_understanding_json(tmp_path, monkeypatch):
    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: ASR)
    monkeypatch.setattr(run_module, "describe_video", lambda media: VISION)
    out = run_module.run(Path("unused.mp4"), out_dir=tmp_path)
    assert load_json(Understanding, out).video_id == "t1"
    assert load_json(MediaInfo, tmp_path / "media.json") == MEDIA


def test_whisper_is_not_loaded_by_these_tests():
    assert "faster_whisper" not in sys.modules


def test_stub_notes_only_for_stubs():
    assert stub_notes("both", VISION, GENRE) == []
    assert len(stub_notes("both", VisionResult(is_stub=True), GenreResult("unknown", 0.0, is_stub=True))) == 2
    assert len(stub_notes("transcript", None, GenreResult("unknown", 0.0, is_stub=True))) == 1


def test_dry_run_calls_no_api_and_writes_nothing(tmp_path, monkeypatch, capsys):
    def no_api(*args, **kwargs):
        raise AssertionError("dry run must not call the API")

    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: ASR)
    monkeypatch.setattr(run_module, "describe_video", no_api)
    monkeypatch.setattr(run_module, "classify_genre", no_api)
    assert run_module.run(Path("unused.mp4"), out_dir=tmp_path, dry_run=True) is None
    assert list(tmp_path.iterdir()) == []
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "frames    2" in out
    assert "vision    est $" in out and "genre     est $" in out and "total     est $" in out


def test_run_prints_api_usage_for_this_run_only(tmp_path, monkeypatch, capsys):
    from understanding import openrouter

    def fake_vision(media):
        for _ in range(3):
            openrouter.count_call()
        return VisionResult(is_stub=True)

    openrouter.count_call()  # left over from an earlier run, must not be counted
    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: ASR)
    monkeypatch.setattr(run_module, "describe_video", fake_vision)
    run_module.run(Path("unused.mp4"), out_dir=tmp_path)
    assert "api       3 calls, 0 tokens in, 0 tokens out" in capsys.readouterr().out
    openrouter.reset_usage()


ASR_BOTH = ASRResult(  # 10 words in 10 s = 60 wpm, between the vision and transcript limits
    duration=10.0, speech_ratio=0.9, asr_confidence=0.9,
    words=[Word(w=f"w{i}", start=float(i), end=i + 0.5) for i in range(10)],
    segments=[Segment(start=0.0, end=9.5, text="ten words")],
)


def failing_vision(media):
    raise run_module.VisionError("OpenRouter error 402: no credits")


def fake_stages(monkeypatch, asr):
    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: asr)
    monkeypatch.setattr(run_module, "describe_video", failing_vision)


def test_both_route_falls_back_to_transcript_with_a_warning(tmp_path, monkeypatch, capsys):
    fake_stages(monkeypatch, ASR_BOTH)
    u = load_json(Understanding, run_module.run(Path("unused.mp4"), out_dir=tmp_path))
    assert u.route == "both" and [(s.text, s.visual) for s in u.segments] == [("ten words", None)]
    assert "WARNING   vision path failed" in capsys.readouterr().err


def test_vision_route_failure_stops_and_leaves_no_file(tmp_path, monkeypatch):
    fake_stages(monkeypatch, ASR)
    (tmp_path / "understanding.json").write_text("{}")  # left over from an earlier run
    with pytest.raises(run_module.RunError, match="vision route needs frame descriptions"):
        run_module.run(Path("unused.mp4"), out_dir=tmp_path)
    assert not (tmp_path / "understanding.json").exists()


def test_main_exits_1_with_error_and_usage(tmp_path, monkeypatch, capsys):
    fake_stages(monkeypatch, ASR)
    monkeypatch.setattr(sys, "argv", ["understanding.run", "unused.mp4", "--out", str(tmp_path)])
    with pytest.raises(SystemExit) as e:
        run_module.main()
    assert e.value.code == 1
    out, err = capsys.readouterr()
    assert "error: the vision route needs frame descriptions" in err and "402" in err
    assert "api       0 calls" in out


def test_dry_run_on_the_transcript_route_still_counts_genre(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: ASR_BOTH.model_copy(
        update={"words": [Word(w="w", start=i * 0.05, end=i * 0.05 + 0.04) for i in range(200)]}))
    run_module.run(Path("unused.mp4"), out_dir=tmp_path, dry_run=True)
    out = capsys.readouterr().out
    assert "route     transcript" in out and "frames    0" in out
    assert "vision    est" not in out and "genre     est $0.0001" in out and "total     est $0.0001" in out


def test_shots_are_written_to_understanding_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: ASR)
    monkeypatch.setattr(run_module, "classify_genre", lambda segments, duration: GENRE)
    monkeypatch.setattr(run_module, "describe_video", lambda media: VISION)
    out = run_module.run(Path("unused.mp4"), out_dir=tmp_path)
    assert load_json(Understanding, out).shots == SHOTS
    assert "2 shots" in capsys.readouterr().out


def test_shot_failure_gives_no_shots_and_a_warning(tmp_path, monkeypatch, capsys):
    def broken(src, duration):
        raise subprocess.CalledProcessError(1, "ffmpeg")

    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: ASR)
    monkeypatch.setattr(run_module, "classify_genre", lambda segments, duration: GENRE)
    monkeypatch.setattr(run_module, "describe_video", lambda media: VISION)
    monkeypatch.setattr(run_module, "detect_shots", broken)
    out = run_module.run(Path("unused.mp4"), out_dir=tmp_path)
    assert load_json(Understanding, out).shots == []
    assert "WARNING   shot detection failed" in capsys.readouterr().err


NON_API_ERRORS = [
    FileNotFoundError("data/work/t1/frames/0003.jpg"),
    subprocess.CalledProcessError(1, "ffmpeg", stderr="Invalid data found"),
    ValueError("bad image"),
]


def vision_raising(error):
    def broken(media):
        raise error
    return broken


@pytest.mark.parametrize("error", NON_API_ERRORS, ids=lambda e: type(e).__name__)
def test_any_vision_error_on_both_route_falls_back_to_transcript(tmp_path, monkeypatch, capsys, error):
    fake_stages(monkeypatch, ASR_BOTH)
    monkeypatch.setattr(run_module, "describe_video", vision_raising(error))
    u = load_json(Understanding, run_module.run(Path("unused.mp4"), out_dir=tmp_path))
    assert [(s.text, s.visual) for s in u.segments] == [("ten words", None)]
    assert "WARNING   vision path failed" in capsys.readouterr().err


@pytest.mark.parametrize("error", NON_API_ERRORS, ids=lambda e: type(e).__name__)
def test_any_vision_error_on_vision_route_exits_1(tmp_path, monkeypatch, capsys, error):
    fake_stages(monkeypatch, ASR)
    monkeypatch.setattr(run_module, "describe_video", vision_raising(error))
    monkeypatch.setattr(sys, "argv", ["understanding.run", "unused.mp4", "--out", str(tmp_path)])
    with pytest.raises(SystemExit) as e:
        run_module.main()
    assert e.value.code == 1
    assert "error: the vision route needs frame descriptions" in capsys.readouterr().err
    assert not (tmp_path / "understanding.json").exists()


def run_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(run_module, "ingest", lambda video, video_id=None: MEDIA)
    monkeypatch.setattr(run_module, "transcribe", lambda media: ASR)
    monkeypatch.setattr(run_module, "describe_video", lambda media: VISION)
    monkeypatch.setattr(run_module, "classify_genre", lambda segments, duration: GENRE)
    return run_module.run(Path("unused.mp4"), out_dir=tmp_path)


def test_faces_json_is_written_next_to_understanding_json(tmp_path, monkeypatch, capsys):
    out = run_ok(tmp_path, monkeypatch)
    assert load_json(Faces, out.with_name("faces.json")) == FACES
    assert "faces     2 samples, 1 with a face" in capsys.readouterr().out


def test_face_failure_gives_empty_faces_json_and_a_warning(tmp_path, monkeypatch, capsys):
    def broken(media):
        raise subprocess.CalledProcessError(1, "ffmpeg", stderr="Invalid data found")
    monkeypatch.setattr(faces_module, "detect_faces", broken)
    out = run_ok(tmp_path, monkeypatch)
    faces = load_json(Faces, out.with_name("faces.json"))
    assert faces.samples == [] and (faces.width, faces.height, faces.video_id) == (640, 360, "t1")
    assert "WARNING   face detection failed" in capsys.readouterr().err
    assert load_json(Understanding, out).video_id == "t1"  # the rest of the run is unaffected


def test_missing_opencv_only_loses_faces(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "understanding.faces", None)  # import now fails like a missing cv2
    out = run_ok(tmp_path, monkeypatch)
    assert load_json(Faces, out.with_name("faces.json")).samples == []
    assert "WARNING   face detection failed" in capsys.readouterr().err


def test_failed_run_removes_the_old_faces_json(tmp_path, monkeypatch):
    fake_stages(monkeypatch, ASR)  # vision route with failing vision
    (tmp_path / "faces.json").write_text("{}")
    with pytest.raises(run_module.RunError):
        run_module.run(Path("unused.mp4"), out_dir=tmp_path)
    assert not (tmp_path / "faces.json").exists()


INPUT_ERRORS = [
    (FileNotFoundError("data/videos/missing.mp4"), "missing.mp4"),
    (ValueError("C:/elsewhere/x.mp4 is outside the repo; put videos under data/videos"), "outside the repo"),
    (RuntimeError("ffprobe not found on PATH"), "ffprobe not found"),
    (subprocess.CalledProcessError(1, ["C:/tools/ffprobe.EXE", "-v", "error", "x.mp4"],
                                   stderr="x.mp4: Invalid data found when processing input\n"),
     "ffprobe failed (exit 1): x.mp4: Invalid data found when processing input"),
]


@pytest.mark.parametrize("error,expected", INPUT_ERRORS, ids=lambda e: type(e).__name__ if isinstance(e, Exception) else "")
def test_bad_input_gives_a_clear_error_and_exit_1(tmp_path, monkeypatch, capsys, error, expected):
    def broken(video, video_id=None):
        raise error
    monkeypatch.setattr(run_module, "ingest", broken)
    monkeypatch.setattr(sys, "argv", ["understanding.run", "x.mp4", "--out", str(tmp_path)])
    with pytest.raises(SystemExit) as e:
        run_module.main()
    assert e.value.code == 1
    err = capsys.readouterr().err
    assert err.startswith("error: ") and expected in err
    assert "Traceback" not in err and "ffprobe.EXE" not in err
