import pytest

from understanding.config import VisionSettings, vision_settings_from_env


def test_default_max_frames(monkeypatch):
    monkeypatch.delenv("KAIROS_VISION_MAX_FRAMES", raising=False)
    assert vision_settings_from_env().max_frames == VisionSettings().max_frames == 120


@pytest.mark.parametrize("raw,expected", [("5", 5), (" 5 ", 5), ("300", 300), ("", 120)])
def test_env_overrides_max_frames(monkeypatch, raw, expected):
    monkeypatch.setenv("KAIROS_VISION_MAX_FRAMES", raw)
    settings = vision_settings_from_env()
    assert settings.max_frames == expected
    assert settings.model == VisionSettings().model  # only the cap changes


@pytest.mark.parametrize("raw", ["0", "-1", "five", "2.5"])
def test_bad_value_is_rejected(monkeypatch, raw):
    monkeypatch.setenv("KAIROS_VISION_MAX_FRAMES", raw)
    with pytest.raises(ValueError, match="KAIROS_VISION_MAX_FRAMES"):
        vision_settings_from_env()

