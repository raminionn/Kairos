import json
import re

import pytest

from contracts import ClipList, Scores, Segment, Shot, Understanding, Word, load_json, save_json
from decision.llm import FatalLLMError, LLMError
from decision.run import JudgeReply, PairReply, Proposal, ProposeReply, build_windows, load_config, run

SCORES = dict(hook=5, self_containment=5, emotional_peak=5, pacing=5, retention_risk=5, genre_fit=5)


def talk(duration=200.0):
    """One sentence every 10 s: words s<i>w<k>, 0.4 s each, the last one ends with a period."""
    words, segments = [], []
    for i in range(int(duration // 10)):
        t = i * 10
        ws = [Word(w=f"s{i}w{k}" + ("." if k == 17 else ""), start=t + k * 0.5, end=t + k * 0.5 + 0.4)
              for k in range(18)]
        words += ws
        segments.append(Segment(start=ws[0].start, end=ws[-1].end, text=" ".join(w.w for w in ws)))
    return Understanding(video_id="v1", duration=duration, route="transcript", speech_ratio=1,
                         asr_confidence=1, words=words, segments=segments)


def write(tmp_path, u):
    return save_json(u, tmp_path / "understanding.json")


class FakeLlm:
    """Proposes fixed clips, scores a clip by the sentence numbers in its text, picks "A" in pairs."""

    def __init__(self, proposals=None, hook_for=None, fail=None):
        self.proposals = proposals if proposals is not None else [(12, 48), (62, 98), (122, 158)]
        self.hook_for = hook_for or {}
        self.fail = fail or {}
        self.calls = []

    def __call__(self, task, messages, schema):
        self.calls.append(task)
        text = messages[-1]["content"]
        for needle, error in self.fail.items():
            if task == needle[0] and needle[1] in text:
                raise error
        if task == "propose":
            return ProposeReply(clips=[Proposal(start=s, end=e, why="good") for s, e in self.proposals])
        if task == "judge":
            clip = text.split("CLIP")[-1]
            hook = next((h for s, h in self.hook_for.items() if re.search(rf"\b{s}w0\b", clip)), 5)
            return JudgeReply(title="t", hook_text="h", suggested_caption="c",
                              scores=Scores(**{**SCORES, "hook": hook}), reasons=["r"])
        return PairReply(winner="A", why="x")


@pytest.fixture
def config(tmp_path):
    return {**load_config(), "cache_dir": str(tmp_path / "cache")}


def test_end_to_end_writes_valid_clips(tmp_path, config):
    out = tmp_path / "clips.json"
    result = run(write(tmp_path, talk()), out, config, llm=FakeLlm())
    saved = load_json(ClipList, out)
    assert saved == result
    assert [c.id for c in saved.clips] == ["c01", "c02", "c03"]
    assert [c.rank for c in saved.clips] == [1, 2, 3]
    # snapped: starts on a sentence's first word, ends on a sentence's last word
    for c in saved.clips:
        assert c.start % 10 == 0 and round(c.end % 10, 1) == 8.9
        assert 20 <= c.end - c.start <= 60


def test_total_computed_by_code_not_llm(tmp_path, config):
    llm = FakeLlm(hook_for={"s6": 10, "s12": 1})
    clips = run(write(tmp_path, talk()), tmp_path / "c.json", config, llm=llm).clips
    assert [c.start for c in clips] == [60, 10, 120]
    assert clips[0].total > clips[1].total > clips[2].total


def test_proposal_outside_window_is_clamped(tmp_path, config):
    clips = run(write(tmp_path, talk(50)), tmp_path / "c.json", config, llm=FakeLlm([(-5, 9999)])).clips
    assert len(clips) == 1
    assert clips[0].start == 0 and clips[0].end <= 50


def test_inverted_proposal_dropped(tmp_path, config):
    clips = run(write(tmp_path, talk()), tmp_path / "c.json", config, llm=FakeLlm([(90, 40)])).clips
    assert clips == []


def test_no_segments_writes_empty(tmp_path, config):
    u = Understanding(video_id="v1", duration=30, route="transcript", speech_ratio=0, asr_confidence=0)
    llm = FakeLlm()
    out = tmp_path / "c.json"
    assert run(write(tmp_path, u), out, config, llm=llm).clips == []
    assert load_json(ClipList, out).clips == []
    assert llm.calls == []


def test_short_video_writes_empty(tmp_path, config):
    clips = run(write(tmp_path, talk(10)), tmp_path / "c.json", config, llm=FakeLlm([(0, 9)])).clips
    assert clips == []


def test_missing_media_gives_null_energy(tmp_path, config):
    clips = run(write(tmp_path, talk()), tmp_path / "c.json", config, llm=FakeLlm()).clips
    assert all(c.signals.audio_energy is None for c in clips)
    assert all(c.signals.cut_count is None for c in clips)


def test_media_without_audio_gives_null_energy(tmp_path, config):
    media = tmp_path / "media.json"
    media.write_text(json.dumps({
        "video_id": "v1", "source_path": "x.mp4", "sha256": "0" * 64, "duration": 200, "width": 1,
        "height": 1, "fps": 30, "has_audio": False, "video_codec": "h264"}), encoding="utf-8")
    clips = run(write(tmp_path, talk()), tmp_path / "c.json", config, media_path=media, llm=FakeLlm()).clips
    assert clips and all(c.signals.audio_energy is None for c in clips)


def test_fatal_llm_error_writes_nothing(tmp_path, config):
    out = tmp_path / "c.json"
    with pytest.raises(FatalLLMError):
        run(write(tmp_path, talk()), out, config, llm=FakeLlm(fail={("propose", ""): FatalLLMError("no key")}))
    assert not out.exists()


def test_judge_error_drops_only_that_candidate(tmp_path, config):
    llm = FakeLlm(fail={("judge", "s6w0"): LLMError("bad reply")})
    clips = run(write(tmp_path, talk()), tmp_path / "c.json", config, llm=llm).clips
    assert sorted(c.start for c in clips) == [10, 120]


def test_windows_overlap_and_vision_lines():
    windows = build_windows(talk(700), size=300, overlap=30)
    assert [(s, e) for s, e, _ in windows] == [(0, 300), (270, 570), (540, 840)]
    assert windows[0][2].startswith("[0.0] s0w0")
    segs = [Segment(start=0, end=5, visual="a red car")]
    u = Understanding(video_id="v", duration=5, route="vision", speech_ratio=0, asr_confidence=0, segments=segs)
    assert build_windows(u) == [(0, 300, "[0.0] a red car")]


def test_top_n_limits_output(tmp_path, config):
    clips = run(write(tmp_path, talk()), tmp_path / "c.json", {**config, "top_n": 2}, llm=FakeLlm()).clips
    assert len(clips) == 2


def test_cut_count_from_shots(tmp_path, config):
    u = talk()
    u.shots = [Shot(start=s, end=s + 5) for s in range(0, 200, 5)]  # a cut every 5 s
    clips = run(write(tmp_path, u), tmp_path / "c.json", config, llm=FakeLlm()).clips
    assert clips and all(c.signals.cut_count == sum(c.start < s < c.end for s in range(0, 200, 5)) for c in clips)


def test_fatal_llm_error_removes_old_clips(tmp_path, config):
    out = tmp_path / "c.json"
    out.write_text("old", encoding="utf-8")
    with pytest.raises(FatalLLMError):
        run(write(tmp_path, talk()), out, config, llm=FakeLlm(fail={("propose", ""): FatalLLMError("no key")}))
    assert not out.exists()
