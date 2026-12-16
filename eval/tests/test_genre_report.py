import json
from pathlib import Path

import httpx

from contracts import MediaInfo, Segment
from eval import genre_report
from eval.genre_report import NOT_CACHED, cached_segments, cost_line, genre_row
from understanding import vision
from understanding.asr import ASRResult
from understanding.config import VISION
from understanding.openrouter import usage

SEGMENTS = [Segment(start=0.0, end=20.0, text="Welcome back, today we cook a whole duck.")]
MEDIA = MediaInfo(video_id="clip_a", source_path="data/videos/clip_a.mp4", sha256="0" * 64, duration=12.0,
                  width=640, height=360, fps=25.0, has_audio=False, video_codec="h264")


def api(reply='{"genre": "cooking", "confidence": 0.9}', seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}],
                                         "usage": {"prompt_tokens": 300, "completion_tokens": 10}})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_dry_run_makes_no_call_and_says_what_is_missing():
    row = genre_row("clip_a", "transcript", SEGMENTS, 20.0, "cooking", run=False)
    assert (row["genre"], row["source"], row["match"]) == ("", NOT_CACHED, "")
    assert usage().calls == 0
    assert "1 video(s) not cached" in cost_line([row], run=False)


def test_run_makes_one_call_then_uses_the_cache(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
    seen = []
    first = genre_row("clip_a", "transcript", SEGMENTS, 20.0, "cooking", run=True, client=api(seen=seen))
    assert (first["genre"], first["source"], first["match"]) == ("cooking", "api", "yes")
    again = genre_row("clip_a", "transcript", SEGMENTS, 20.0, "cooking", run=True, client=api(seen=seen))
    assert (again["genre"], again["source"]) == ("cooking", "cache")
    assert len(seen) == 1 and usage().calls == 1
    dry = genre_row("clip_a", "transcript", SEGMENTS, 20.0, "talk", run=False)
    assert (dry["source"], dry["match"]) == ("cache", "no")


def test_failed_call_is_reported_and_not_cached(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
    broken = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(402, text="no credits")))
    row = genre_row("clip_a", "transcript", SEGMENTS, 20.0, "cooking", run=True, client=broken)
    assert (row["genre"], row["source"], row["match"]) == ("unknown", "api failed (genre unknown)", "no")
    assert genre_row("clip_a", "transcript", SEGMENTS, 20.0, "cooking", run=False)["source"] == NOT_CACHED


def test_vision_route_without_cached_frames_is_skipped_even_with_run(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
    seen = []
    segments = cached_segments(MEDIA, "vision", ASRResult(duration=12.0, speech_ratio=0.0, asr_confidence=0.0))
    assert segments is None
    row = genre_row("clip_a", "vision", segments, 12.0, "gaming", run=True, client=api(seen=seen))
    assert row["source"] == "skipped: frames not described yet" and seen == []


def test_vision_route_with_all_frames_cached_builds_visual_segments():
    for t in vision.frame_times(MEDIA.duration, VISION.frame_interval_s, VISION.max_frames):
        vision.save_cached_description(vision.frame_cache_key(MEDIA.sha256, t, VISION), f"a car at {t:g} s")
    asr = ASRResult(duration=12.0, speech_ratio=0.0, asr_confidence=0.0)
    segments = cached_segments(MEDIA, "vision", asr)
    assert [(s.start, s.end, s.visual) for s in segments] == [
        (0.0, 5.0, "a car at 0 s"), (5.0, 10.0, "a car at 5 s"), (10.0, 12.0, "a car at 10 s")]


def test_report_row_uses_the_label(monkeypatch):
    asr = ASRResult(duration=20.0, speech_ratio=1.0, asr_confidence=0.9, segments=SEGMENTS,
                    words=[])
    monkeypatch.setattr(genre_report, "ingest", lambda video: MEDIA.model_copy(update={"duration": 20.0}))
    monkeypatch.setattr(genre_report, "transcribe", lambda media: asr)
    monkeypatch.setattr(genre_report, "choose_route", lambda *a: type("D", (), {"route": "transcript"})())
    row = genre_report.report_row(Path("clip_a.mp4"), {"clip_a": genre_report.Label("", "cooking")}, run=False)
    assert (row["expected_genre"], row["source"]) == ("cooking", NOT_CACHED)
