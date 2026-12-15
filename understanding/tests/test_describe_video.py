import base64
import json
import subprocess
from dataclasses import replace

import httpx
import pytest

from contracts import MediaInfo
from understanding import openrouter, vision
from understanding.config import VisionSettings
from understanding.openrouter import reset_usage, usage
from understanding.vision import Frame, VisionError, describe_video

MEDIA = MediaInfo(video_id="t1", source_path="data/videos/t1.mp4", sha256="0" * 64, duration=15.0,
                  width=1280, height=720, fps=25.0, has_audio=False, video_codec="h264")
SETTINGS = VisionSettings(model="some/vision-model")


@pytest.fixture(autouse=True)
def no_real_calls(monkeypatch, tmp_path):
    monkeypatch.setattr(vision, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
    monkeypatch.setattr(openrouter, "_sleep", lambda s: None)
    reset_usage()


@pytest.fixture
def three_frames(tmp_path, monkeypatch):
    frames = []
    for i, t in enumerate([0.0, 5.0, 10.0]):
        path = tmp_path / f"{i:04d}.jpg"
        path.write_bytes(f"frame-{i}".encode())  # each fake jpg says which frame it is
        frames.append(Frame(time=t, path=path))
    monkeypatch.setattr(vision, "sample_frames", lambda media, settings: frames)
    return frames


def frame_number(request) -> str:
    url = json.loads(request.content)["messages"][0]["content"][1]["image_url"]["url"]
    return base64.b64decode(url.split(",", 1)[1]).decode()[-1]


def ok_client():
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": f"scene {frame_number(request)}"}}],
                                         "usage": {"prompt_tokens": 100, "completion_tokens": 10}})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_describes_every_frame_in_order(three_frames):
    result = describe_video(MEDIA, SETTINGS, ok_client())
    assert not result.is_stub
    assert [(s.start, s.end, s.text, s.visual) for s in result.segments] == [
        (0.0, 5.0, None, "scene 0"), (5.0, 10.0, None, "scene 1"), (10.0, 15.0, None, "scene 2")]
    assert (usage().calls, usage().prompt_tokens) == (3, 300)


def test_stops_sending_frames_after_a_failure(three_frames):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(402, text="no credits")))
    with pytest.raises(VisionError, match="402"):
        describe_video(MEDIA, replace(SETTINGS, workers=1), client)
    assert usage().calls == 1  # frames 2 and 3 were never sent


def test_missing_key_fails_before_extracting_frames(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    monkeypatch.setattr(vision, "sample_frames", lambda media, settings: pytest.fail("frames extracted"))
    with pytest.raises(VisionError, match="OPENROUTER_API_KEY"):
        describe_video(MEDIA, SETTINGS)


def test_no_frames(monkeypatch):
    monkeypatch.setattr(vision, "sample_frames", lambda media, settings: [])
    with pytest.raises(VisionError, match="no frames"):
        describe_video(MEDIA, SETTINGS, ok_client())


def test_ffmpeg_failure(monkeypatch):
    def broken(media, settings):
        raise subprocess.CalledProcessError(1, ["ffmpeg"])
    monkeypatch.setattr(vision, "sample_frames", broken)
    with pytest.raises(VisionError):
        describe_video(MEDIA, SETTINGS, ok_client())


def test_second_run_uses_the_cache(three_frames):
    first = describe_video(MEDIA, SETTINGS, ok_client())
    second = describe_video(MEDIA, SETTINGS, ok_client())
    assert first == second
    assert usage().calls == 3  # all 3 frames came from the cache the second time


def test_other_model_or_video_is_not_reused(three_frames):
    describe_video(MEDIA, SETTINGS, ok_client())
    describe_video(MEDIA, replace(SETTINGS, model="other/model"), ok_client())
    describe_video(MEDIA.model_copy(update={"sha256": "1" * 64}), SETTINGS, ok_client())
    assert usage().calls == 9


def test_failures_are_not_cached(three_frames):
    broken = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(402, text="no credits")))
    with pytest.raises(VisionError):
        describe_video(MEDIA, replace(SETTINGS, workers=1), broken)
    assert describe_video(MEDIA, SETTINGS, ok_client()).segments[0].visual == "scene 0"


def test_damaged_cache_file_is_described_again(three_frames):
    describe_video(MEDIA, SETTINGS, ok_client())
    for path in vision.CACHE_DIR.glob("*.json"):
        path.write_text("{broken")
    describe_video(MEDIA, SETTINGS, ok_client())
    assert usage().calls == 6


def test_missing_frame_file_is_a_vision_error(three_frames):
    three_frames[1].path.unlink()
    with pytest.raises(VisionError, match="0001.jpg"):
        describe_video(MEDIA, SETTINGS, ok_client())


def test_any_frame_sampling_error_is_a_vision_error(monkeypatch):
    def broken(media, settings):
        raise ValueError("odd frame size")
    monkeypatch.setattr(vision, "sample_frames", broken)
    with pytest.raises(VisionError, match="odd frame size"):
        describe_video(MEDIA, SETTINGS, ok_client())
