from pathlib import Path

from contracts import MediaInfo
from eval import route_report
from eval.labels import Label
from understanding.asr import ASRResult

MEDIA = MediaInfo(video_id="clip_a", source_path="data/videos/clip_a.mp4", sha256="0" * 64, duration=60.0,
                  width=640, height=360, fps=25.0, has_audio=False, video_codec="h264")
SILENT = ASRResult(duration=60.0, speech_ratio=0.0, asr_confidence=0.0)


def test_row_has_expected_route_and_match(monkeypatch):
    monkeypatch.setattr(route_report, "ingest", lambda video: MEDIA)
    monkeypatch.setattr(route_report, "transcribe", lambda media: SILENT)
    row = route_report.report_row(Path("clip_a.mp4"), {"clip_a": Label("vision", "gaming")})
    assert (row["route"], row["expected_route"], row["match"]) == ("vision", "vision", "yes")
    assert list(row) == route_report.COLUMNS


def test_wrong_or_missing_label(monkeypatch):
    monkeypatch.setattr(route_report, "ingest", lambda video: MEDIA)
    monkeypatch.setattr(route_report, "transcribe", lambda media: SILENT)
    assert route_report.report_row(Path("clip_a.mp4"), {"clip_a": Label("both")})["match"] == "no"
    assert route_report.report_row(Path("clip_a.mp4"), {})["match"] == ""
