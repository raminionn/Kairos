import pytest

from understanding.config import FACES, MODELS_DIR, REPO_ROOT, FaceSettings, VisionSettings, vision_settings_from_env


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


def test_face_defaults():
    assert FACES == FaceSettings()
    assert FACES.sample_rate == 2.0
    assert FACES.score_threshold == 0.6
    assert 0 < FACES.min_face_frac < 1
    assert FACES.analysis_width >= 0


def test_face_model_is_the_official_file_and_stays_out_of_git():
    assert FACES.model_url.startswith("https://huggingface.co/opencv/")
    assert FACES.model_url.endswith(FACES.model_file)
    assert len(FACES.model_sha256) == 64
    assert MODELS_DIR.relative_to(REPO_ROOT).as_posix() == "data/models"  # data/ is gitignored
