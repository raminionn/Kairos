from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.jobs import JobStore
import api.stages as stages_mod
from api.stages import (Stage, StageContext, StageError, clip_picking_stage,
                        render_stage, understanding_stage)


def ok_stage(name, write=None):
    def run(ctx):
        if write:
            path = ctx.job_dir / write
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
        return None
    return Stage(name, run)


def boom_stage(ctx):
    raise StageError("nope")


@pytest.fixture
def source(tmp_path):
    p = tmp_path / "in.mp4"
    p.write_bytes(b"video")
    return p


def make_client(tmp_path, stages):
    app = create_app(store=JobStore(), stages=stages, jobs_dir=tmp_path / "jobs", background=False)
    return TestClient(app)


def test_job_runs_all_stages_and_lists_results(tmp_path, source):
    stages = [ok_stage("a"), ok_stage("b", "out/clips/c1.mp4"), ok_stage("c", "out/clips/c1.jpg")]
    client = make_client(tmp_path, stages)
    job = client.post("/jobs", json={"source": str(source)}).json()
    status = client.get(f"/jobs/{job['id']}").json()
    assert status["status"] == "done"
    assert status["progress"] == {"stages_done": 3, "stages_total": 3}

    results = client.get(f"/jobs/{job['id']}/results").json()
    assert results["clips"][0]["id"] == "c1"
    assert client.get(results["clips"][0]["video_url"]).status_code == 200


def test_failed_stage_skips_the_rest(tmp_path, source):
    client = make_client(tmp_path, [ok_stage("a"), Stage("b", boom_stage), ok_stage("c")])
    job = client.post("/jobs", json={"source": str(source)}).json()
    status = client.get(f"/jobs/{job['id']}").json()
    assert status["status"] == "failed" and status["error"] == "nope"
    assert [s["status"] for s in status["stages"]] == ["done", "failed", "skipped"]
    assert client.get(f"/jobs/{job['id']}/results").status_code == 409


def test_unexpected_exception_does_not_hang_job(tmp_path, source):
    def bug(ctx):
        raise ValueError("bug")
    client = make_client(tmp_path, [Stage("a", bug)])
    job = client.post("/jobs", json={"source": str(source)}).json()
    assert client.get(f"/jobs/{job['id']}").json()["status"] == "failed"


def test_missing_source_and_unknown_job(tmp_path):
    client = make_client(tmp_path, [ok_stage("a")])
    assert client.post("/jobs", json={"source": str(tmp_path / "no.mp4")}).status_code == 400
    assert client.get("/jobs/doesnotexist").status_code == 404


def test_file_download_rejects_bad_names(tmp_path, source):
    client = make_client(tmp_path, [ok_stage("a")])
    job = client.post("/jobs", json={"source": str(source)}).json()
    assert client.get(f"/jobs/{job['id']}/clips/secret.txt").status_code == 400
    assert client.get(f"/jobs/{job['id']}/clips/..%2Fjob.json").status_code in (400, 404)


def test_render_stage_needs_clips_json(tmp_path, source):
    ctx = StageContext("j", source, tmp_path / "job")
    with pytest.raises(StageError, match="clips.json"):
        render_stage(ctx)


class FakeProc:
    def __init__(self, code=0, err=""):
        self.returncode, self.stderr, self.stdout = code, err, ""


def test_understanding_stage_runs_the_right_command(tmp_path, source, monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        (tmp_path / "job").mkdir(exist_ok=True)
        (tmp_path / "job" / "understanding.json").write_text("{}")
        return FakeProc()

    monkeypatch.setattr(stages_mod.subprocess, "run", fake_run)
    understanding_stage(StageContext("j1", source, tmp_path / "job"))
    assert seen["cmd"][1:4] == ["-m", "understanding.run", str(source)]
    assert "--id" in seen["cmd"] and "j1" in seen["cmd"]


def test_clip_picking_needs_understanding_json(tmp_path, source):
    with pytest.raises(StageError, match="understanding.json"):
        clip_picking_stage(StageContext("j", source, tmp_path / "job"))


def test_stage_command_failure_becomes_stage_error(tmp_path, source, monkeypatch):
    job = tmp_path / "job"
    job.mkdir()
    (job / "understanding.json").write_text("{}")
    monkeypatch.setattr(stages_mod.subprocess, "run", lambda cmd, **kw: FakeProc(1, "boom\nbad input"))
    with pytest.raises(StageError, match="clip picking failed: boom"):
        clip_picking_stage(StageContext("j", source, job))


def test_styles_reach_the_render_stage(tmp_path, source):
    seen = {}

    def spy(ctx):
        seen["opts"] = ctx.render_options
    client = make_client(tmp_path, [Stage("render", spy)])
    r = client.post("/jobs", json={"source": str(source), "hook_style": "lime", "caption_style": "karaoke"})
    assert r.status_code == 202
    assert seen["opts"] == ("--hook-style", "lime", "--caption-style", "karaoke")


def test_default_styles_and_unknown_style(tmp_path, source):
    seen = {}
    client = make_client(tmp_path, [Stage("render", lambda ctx: seen.update(opts=ctx.render_options))])
    client.post("/jobs", json={"source": str(source)})
    assert seen["opts"] == ("--hook-style", "dark", "--caption-style", "yellow")
    assert client.post("/jobs", json={"source": str(source), "hook_style": "neon"}).status_code == 400


def test_render_stage_passes_the_styles(tmp_path, source, monkeypatch):
    seen = {}
    (tmp_path / "job").mkdir()
    (tmp_path / "job" / "clips.json").write_text("[]")
    monkeypatch.setattr(stages_mod.subprocess, "run", lambda cmd, **kw: seen.update(cmd=cmd) or FakeProc())
    render_stage(StageContext("j", source, tmp_path / "job", ("--hook-style", "bold")))
    assert seen["cmd"][-2:] == ["--hook-style", "bold"]
