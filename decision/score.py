"""Genre profiles, code-measured signals and the weighted total."""

import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import yaml

from contracts import Scores, Shot, Signals, Word

PROFILES = Path(__file__).with_name("profiles.yaml")


@dataclass
class Profile:
    criteria: str
    min_len: float
    max_len: float
    weights: dict[str, float]
    wps_band: tuple[float, float]


def load_profile(genre: str, path: Path = PROFILES) -> Profile:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    merged = {**data["default"], **(data.get(genre) or {})}
    profile = Profile(
        criteria=merged["criteria"].strip(),
        min_len=merged["min_len"],
        max_len=merged["max_len"],
        weights=dict(merged["weights"]),
        wps_band=tuple(merged["wps_band"]),
    )
    if abs(sum(profile.weights.values()) - 1) > 0.001:
        raise ValueError(f"profile {genre!r}: weights must sum to 1, got {sum(profile.weights.values())}")
    return profile


def words_per_sec(words: list[Word], start: float, end: float) -> float:
    return sum(start <= w.start < end for w in words) / (end - start)


def cut_count(shots: list[Shot], start: float, end: float) -> Optional[int]:
    """Cuts inside the clip, or None when understanding found no shots."""
    return sum(start < s.start < end for s in shots) if shots else None


def load_energy(wav_path: Path) -> Callable[[float, float], float]:
    """Loudness of a time range on a 0-1 scale relative to the whole video.

    0 = as quiet as the quietest 10% of 1 s blocks, 1 = as loud as the loudest 10%.
    """
    with wave.open(str(wav_path), "rb") as f:
        if f.getsampwidth() != 2:
            raise ValueError(f"{wav_path}: expected 16-bit PCM audio")
        rate, channels = f.getframerate(), f.getnchannels()
        samples = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype(np.float64)
    mono = samples.reshape(-1, channels).mean(axis=1)
    blocks = mono[: len(mono) // rate * rate].reshape(-1, rate)
    low, high = np.percentile(np.sqrt((blocks**2).mean(axis=1)), [10, 90]) if len(blocks) else (0.0, 0.0)

    def at(start: float, end: float) -> float:
        part = mono[int(start * rate) : int(end * rate)]
        if not len(part) or high <= low:
            return 0.0
        rms = np.sqrt((part**2).mean())
        return float(np.clip((rms - low) / (high - low), 0, 1))

    return at


def wps_value(wps: float, band: tuple[float, float]) -> float:
    """1 inside the band, falling linearly to 0 at half the low bound and 1.5x the high bound."""
    lo, hi = band
    if wps < lo:
        return max(0.0, (wps - lo / 2) / (lo / 2))
    if wps > hi:
        return max(0.0, 1 - (wps - hi) / (hi / 2))
    return 1.0


def total(scores: Scores, signals: Signals, profile: Profile) -> float:
    values = {k: (v - 1) / 9 for k, v in scores.model_dump().items()}
    values["retention_risk"] = 1 - values["retention_risk"]
    values["words_per_sec"] = wps_value(signals.words_per_sec, profile.wps_band)
    if signals.audio_energy is not None:
        values["audio_energy"] = signals.audio_energy
    used = {k: w for k, w in profile.weights.items() if k in values}
    return round(sum(w * values[k] for k, w in used.items()) / sum(used.values()), 4)
