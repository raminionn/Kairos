import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
VIDEOS_DIR = REPO_ROOT / "data" / "videos"
WORK_DIR = REPO_ROOT / "data" / "work"
CACHE_DIR = REPO_ROOT / "data" / "cache"
ASR_CACHE_DIR = CACHE_DIR / "asr"
VISION_CACHE_DIR = CACHE_DIR / "vision"
GENRE_CACHE_DIR = CACHE_DIR / "genre"
MODELS_DIR = REPO_ROOT / "data" / "models"  # downloaded model files, never committed

AUDIO_SAMPLE_RATE = 16000
AUDIO_CHANNELS = 1

load_dotenv(REPO_ROOT / ".env")


@dataclass(frozen=True)
class RouterThresholds:
    """Placeholder values, to be tuned from the labelled test videos (see eval/route_report.py)."""

    # vision if there is almost no speech or very few words per minute
    vision_max_speech_ratio: float = 0.2
    vision_max_wpm: float = 40.0
    # transcript only if speech is plentiful, clearly recognised and dense enough
    transcript_min_speech_ratio: float = 0.5
    transcript_min_confidence: float = 0.6
    transcript_min_wpm: float = 120.0


ROUTER = RouterThresholds()


@dataclass(frozen=True)
class VisionSettings:
    """Settings for the vision path."""

    frame_interval_s: float = 5.0  # one frame every N seconds
    max_frames: int = 120  # caps the number of VLM calls per video; KAIROS_VISION_MAX_FRAMES overrides it
    max_width: int = 768  # frames are scaled down to this width before sending
    workers: int = 8  # frames described in parallel
    model: str = "google/gemini-2.5-flash-lite"  # OpenRouter vision model, about $0.015 per 10 min video
    # For the --dry-run estimate only. Prices are OpenRouter's for the model above (checked 2026-12-14).
    price_in_per_mtok: float = 0.10  # dollars per 1M input tokens
    price_out_per_mtok: float = 0.40  # dollars per 1M output tokens
    est_tokens_in_per_frame: int = 1000  # one 768 px frame plus the prompt
    est_tokens_out_per_frame: int = 50  # one sentence


@dataclass(frozen=True)
class GenreSettings:
    """Settings for the genre classifier."""

    model: str = "google/gemini-2.5-flash-lite"  # OpenRouter text model, about $0.00014 per video
    max_prompt_chars: int = 4000  # how much transcript/visual text goes into the prompt
    # For the --dry-run estimate only. Prices are OpenRouter's for the model above (checked 2026-12-15).
    price_in_per_mtok: float = 0.10  # dollars per 1M input tokens
    price_out_per_mtok: float = 0.40  # dollars per 1M output tokens
    est_tokens_in: int = 1200  # a full 4000 character prompt plus instructions (an upper bound)
    est_tokens_out: int = 20  # a short JSON reply


@dataclass(frozen=True)
class ShotSettings:
    """Settings for shot boundary detection (FFmpeg scene filter)."""

    threshold: float = 0.3  # FFmpeg scene score (0 to 1) above which a frame starts a new shot
    min_shot_s: float = 0.5  # cuts closer than this to the previous one (or to the end) are ignored
    analysis_width: int = 320  # frames are scaled down to this width first, which makes detection faster


SHOTS = ShotSettings()


@dataclass(frozen=True)
class FaceSettings:
    """Settings for face detection (OpenCV YuNet), written to faces.json."""

    sample_rate: float = 2.0  # frames checked per second of video
    score_threshold: float = 0.6  # YuNet confidence below this is not a face
    nms_threshold: float = 0.3  # overlap above which two boxes count as the same face
    min_face_frac: float = 0.03  # faces shorter than this fraction of the frame height are dropped
    analysis_width: int = 640  # frames wider than this are scaled down first (0 means real size)
    # Official OpenCV model (MIT licence): huggingface.co/opencv/face_detection_yunet
    model_file: str = "face_detection_yunet_2023mar.onnx"
    model_url: str = "https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx"
    model_sha256: str = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"


FACES = FaceSettings()


def vision_settings_from_env() -> VisionSettings:
    """Defaults above; KAIROS_VISION_MAX_FRAMES (in .env or the shell) lowers or raises the frame cap."""
    raw = (os.getenv("KAIROS_VISION_MAX_FRAMES") or "").strip()
    if not raw:
        return VisionSettings()
    if not raw.isdigit() or int(raw) < 1:
        raise ValueError(f"KAIROS_VISION_MAX_FRAMES must be a whole number of 1 or more, got {raw!r}")
    return VisionSettings(max_frames=int(raw))


VISION = vision_settings_from_env()
GENRE = GenreSettings()

# The real vision and genre calls will read the key from this .env variable. Nothing reads it yet.
OPENROUTER_KEY_ENV = "OPENROUTER_API_KEY"


@dataclass(frozen=True)
class ASRSettings:
    model_size: str = "small"
    device: str = "cpu"
    compute_type: str = "int8"
    vad_filter: bool = True
    beam_size: int = 5
    language: Optional[str] = None  # None lets Whisper detect the language


def asr_settings_from_env() -> ASRSettings:
    """Defaults above, overridable from .env (e.g. KAIROS_ASR_MODEL=medium, KAIROS_ASR_DEVICE=cuda)."""
    d = ASRSettings()
    return ASRSettings(
        model_size=os.getenv("KAIROS_ASR_MODEL") or d.model_size,
        device=os.getenv("KAIROS_ASR_DEVICE") or d.device,
        compute_type=os.getenv("KAIROS_ASR_COMPUTE_TYPE") or d.compute_type,
        vad_filter=(os.getenv("KAIROS_ASR_VAD") or str(d.vad_filter)).lower() in ("1", "true", "yes"),
        beam_size=int(os.getenv("KAIROS_ASR_BEAM_SIZE") or d.beam_size),
        language=os.getenv("KAIROS_ASR_LANGUAGE") or d.language,
    )
