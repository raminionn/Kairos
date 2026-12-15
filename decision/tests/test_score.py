import wave

import numpy as np
import pytest

from contracts import Scores, Signals, Word
from decision.score import PROFILES, load_energy, load_profile, total, words_per_sec, wps_value

ALL = dict(hook=10, self_containment=10, emotional_peak=10, pacing=10, retention_risk=1, genre_fit=10)


def test_unknown_genre_uses_default():
    p = load_profile("unknown")
    assert (p.min_len, p.max_len, p.wps_band) == (20, 60, (2.2, 3.5))
    assert sum(p.weights.values()) == pytest.approx(1)


def test_genre_block_overrides_only_its_keys():
    default, lecture = load_profile("other"), load_profile("lecture")
    assert lecture.criteria != default.criteria
    assert lecture.max_len == 90  # lecture block changes max_len only
    assert (lecture.min_len, lecture.weights, lecture.wps_band) == (default.min_len, default.weights, default.wps_band)


def test_weights_must_sum_to_one(tmp_path):
    bad = tmp_path / "p.yaml"
    bad.write_text(
        "default:\n  criteria: x\n  min_len: 20\n  max_len: 60\n  wps_band: [2.2, 3.5]\n"
        "  weights: {hook: 0.5, self_containment: 0.1, emotional_peak: 0.1, pacing: 0.1,\n"
        "            retention_risk: 0.1, genre_fit: 0.1, words_per_sec: 0.1, audio_energy: 0.1}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_profile("unknown", bad)


def test_words_per_sec_counts_words_starting_inside():
    ws = [Word(w="a", start=s, end=s + 0.2) for s in (0.5, 1, 2, 9.9, 10.5)]
    assert words_per_sec(ws, 1, 10) == pytest.approx(3 / 9)  # 1, 2, 9.9


def test_wps_value_band_and_falloff():
    assert wps_value(3.0, (2.2, 3.5)) == 1.0
    assert wps_value(1.1, (2.2, 3.5)) == 0.0
    assert wps_value(1.65, (2.2, 3.5)) == pytest.approx(0.5)
    assert wps_value(4.375, (2.2, 3.5)) == pytest.approx(0.5)
    assert wps_value(9.0, (2.2, 3.5)) == 0.0


def test_energy_loud_part_ranks_high(tmp_path):
    rate = 8000
    rng = np.random.default_rng(0)
    quiet = rng.normal(0, 100, rate * 5)
    loud = rng.normal(0, 8000, rate * 5)
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(np.concatenate([quiet, loud]).clip(-32768, 32767).astype("<i2").tobytes())
    at = load_energy(path)
    assert at(5, 10) > 0.8
    assert at(0, 5) < 0.2


def test_total_all_tens_low_risk_is_high():
    p = load_profile("unknown")
    assert total(Scores(**ALL), Signals(words_per_sec=3.0, audio_energy=1.0), p) == 1.0


def test_total_null_energy_rescales_weights():
    p = load_profile("unknown")
    scores = Scores(**{**ALL, "hook": 1})
    got = total(scores, Signals(words_per_sec=3.0, audio_energy=None), p)
    w = {k: v for k, v in p.weights.items() if k != "audio_energy"}
    assert got == pytest.approx(round(1 - w["hook"] / sum(w.values()), 4))


def test_every_profile_is_a_known_genre():
    # A misspelled block would never match a real genre and silently fall back to default.
    import yaml
    from contracts.genres import GENRES

    blocks = set(yaml.safe_load(PROFILES.read_text(encoding="utf-8"))) - {"default"}
    assert not blocks - set(GENRES), f"profiles.yaml blocks that are not in contracts.genres.GENRES: {sorted(blocks - set(GENRES))}"
