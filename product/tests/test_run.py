import io
import json
import os
import subprocess
import sys

import cv2
import numpy as np
import pytest
from PIL import Image

from contracts.product import ProductResult
from product import gate, generate
from product.generate import GenerationError
from product.run import ProductError, build_prompt, load_config, run

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]


def png(img: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return buf.getvalue()


def disk_image():
    img = np.full((120, 120, 3), 255, np.uint8)
    cv2.circle(img, (60, 60), 30, (200, 0, 0), -1)
    return img


def green_scene():
    img = np.full((300, 400, 3), 128, np.uint8)
    cv2.fillPoly(img, [np.int32([[150, 50], [260, 70], [250, 260], [140, 240]])], (0, 255, 0))
    return img


@pytest.fixture
def job(tmp_path, monkeypatch):
    """Job folder with source images; fakes for every model and the API."""
    Image.fromarray(disk_image()).save(tmp_path / "source.jpg")
    Image.fromarray(disk_image()).save(tmp_path / "back.jpg")
    calls = {"generate": []}
    state = {"images": [], "mask_empty": False, "text": []}

    def fake_generate(model, prompt, images, key, cache_dir, aspect_ratio=None, client=None):
        sizes = [(Image.open(p).size, p.suffix) for p in images]  # temp files are gone after run()
        calls["generate"].append({"prompt": prompt, "key": key, "images": images, "sizes": sizes})
        # queued images go to v1 only: the three shots run in threads, so call order is random
        nxt = state["images"].pop(0) if state["images"] and key.startswith("v1-") else (green_scene() if "#00FF00" in prompt else disk_image())
        if isinstance(nxt, Exception):
            raise nxt
        return png(nxt)

    def fake_mask(img):
        m = np.zeros(img.shape[:2], bool)
        if not state["mask_empty"]:
            h, w = m.shape
            m[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4] = True
        return m

    monkeypatch.setattr(generate, "generate_image", fake_generate)
    monkeypatch.setattr(gate, "get_mask", fake_mask)
    monkeypatch.setattr(gate, "read_text", lambda img: state["text"].pop(0) if state["text"] else "HONEY")

    config = load_config()
    config["cache_dir"] = str(tmp_path / "cache")

    def go(category="food", images=("source.jpg",), props=None):
        req = tmp_path / "request.json"
        req.write_text(json.dumps({"category": category, "images": list(images), "props": props}), encoding="utf-8")
        run(req, tmp_path / "result.json", config)
        calls["generate"].sort(key=lambda c: c["key"])
        return ProductResult.model_validate_json((tmp_path / "result.json").read_text(encoding="utf-8"))

    return {"dir": tmp_path, "go": go, "calls": calls, "state": state}


# ---------------------------------------------------------------- product


def test_food_three_ai_scenes_no_checks(job):
    res = job["go"]()
    assert [v.id for v in res.variants] == ["v1", "v2", "v3"]
    assert all(v.passed and v.attempts == 1 and (job["dir"] / v.path).exists() for v in res.variants)
    calls = job["calls"]["generate"]
    assert [c["key"] for c in calls] == ["v1-a0", "v2-a0", "v3-a0"]
    assert len({c["prompt"] for c in calls}) == 3  # three different scenes
    assert all(len(c["images"]) == 2 for c in calls)  # upload + cutout
    assert all("label text and logo" in c["prompt"] for c in calls)


def test_three_shots_run_at_the_same_time(job, monkeypatch):
    import threading

    barrier = threading.Barrier(3, timeout=5)  # breaks if the shots run one after the other
    real = generate.generate_image

    def waits(*a, **k):
        barrier.wait()
        return real(*a, **k)

    monkeypatch.setattr(generate, "generate_image", waits)
    assert all(v.passed for v in job["go"]().variants)


def test_generation_error_retries(job):
    job["state"]["images"] = [GenerationError("boom")]
    v = job["go"]().variants[0]
    assert v.passed and v.attempts == 2
    assert [c["key"] for c in job["calls"]["generate"][:2]] == ["v1-a0", "v1-a1"]


def test_all_generations_fail_variant_kept_failed(job):
    job["state"]["images"] = [GenerationError("boom")] * 3
    v = job["go"]().variants[0]
    assert not v.passed and v.attempts == 3 and v.fail_reasons == ["generation_error"] and v.path == ""


def test_no_item_found(job):
    job["state"]["mask_empty"] = True
    with pytest.raises(ProductError, match="no item found in the upload"):
        job["go"]()


def test_bad_upload_type(job):
    (job["dir"] / "a.gif").write_bytes(b"GIF89a")
    with pytest.raises(ProductError):
        job["go"](images=["a.gif"])


def test_missing_upload(job):
    with pytest.raises(ProductError):
        job["go"](images=["source.jpg", "nope.jpg"])


# ---------------------------------------------------------------- fashion


def test_fashion_front_back_closeup_without_ai(job):
    job["state"]["text"] = ["", "MODERN CULTURE"]  # print is on the back
    res = job["go"](category="fashion", images=["source.jpg", "back.jpg"])
    assert [v.id for v in res.variants] == ["v1", "v2", "v3"]
    assert all(v.passed and v.attempts == 0 for v in res.variants)
    assert job["calls"]["generate"] == [] and res.model == ""
    assert res.reference_text == "MODERN CULTURE"
    v1 = np.asarray(Image.open(job["dir"] / "variants/v1.png"))
    assert tuple(v1[1, 1]) == (0xE5, 0xE9, 0xEC)


def test_fashion_without_back_gives_two_shots(job):
    res = job["go"](category="fashion")
    assert [v.id for v in res.variants] == ["v1", "v2"]


# ---------------------------------------------------------------- app


def test_app_three_scenes_with_pasted_screen(job):
    Image.fromarray(np.full((800, 400, 3), (30, 60, 220), np.uint8)).save(job["dir"] / "screen.png")
    res = job["go"](category="mobile", images=["screen.png"])
    assert [v.id for v in res.variants] == ["v1", "v2", "v3"]
    assert all(v.passed and v.checks.ssim > 0.9 for v in res.variants)
    prompts = [c["prompt"] for c in job["calls"]["generate"]]
    assert all("smartphone" in p and "#1e3cdc" in p for p in prompts)  # mobile template, colour from the screen
    assert "float" not in prompts[0]  # one screenshot: no floating cards


def test_web_asks_for_laptop_and_cards(job):
    for n in ("a.png", "b.png"):
        Image.fromarray(np.full((600, 1000, 3), 200, np.uint8)).save(job["dir"] / n)
    job["go"](category="web", images=["a.png", "b.png"])
    p = job["calls"]["generate"][0]["prompt"]
    assert "laptop" in p and "float 1 thin" in p


def test_app_no_green_regenerates(job):
    job["state"]["images"] = [np.full((300, 400, 3), 128, np.uint8)]
    v = job["go"](category="mobile").variants[0]
    assert v.passed and v.attempts == 2
    assert job["calls"]["generate"][1]["key"] == "v1-a1"


# ---------------------------------------------------------------- shared


def test_build_prompt_placeholders():
    assert build_prompt("A shot. {props} Soft light.", "eucalyptus leaves") == "A shot. eucalyptus leaves Soft light."
    assert build_prompt("A shot. {props} Soft light.", None) == "A shot. Soft light."
    assert build_prompt("A {device} on {color}.", None, device="laptop", color="#ff0000") == "A laptop on #ff0000."


def test_cli_exit_code_on_missing_key(tmp_path):
    Image.fromarray(disk_image()).save(tmp_path / "source.jpg")
    (tmp_path / "request.json").write_text(json.dumps({"category": "mobile", "images": ["source.jpg"]}))
    env = {k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"}
    env["PYTHONPATH"] = str(ROOT)
    # cwd = tmp_path, so the CLI finds no .env file there
    p = subprocess.run(
        [sys.executable, "-m", "product", str(tmp_path / "request.json"), str(tmp_path / "result.json")],
        capture_output=True, text=True, env=env, cwd=tmp_path,
    )
    assert p.returncode == 1
    assert "OPENROUTER_API_KEY" in p.stderr


def test_fatal_generation_error_stops_job(job):
    job["state"]["images"] = [generate.FatalGenerationError("HTTP 402: no credits")]
    with pytest.raises(generate.FatalGenerationError):
        job["go"]()


def test_generation_error_reason_is_printed(job, capsys):
    job["state"]["images"] = [GenerationError("HTTP 400: model has no input_references")]
    job["go"]()
    assert "input_references" in capsys.readouterr().err


def test_unicode_props(job):
    job["go"](props="شہد کے پھول")
    assert "شہد کے پھول" in job["calls"]["generate"][0]["prompt"]


def test_sends_upright_resized_png_not_raw_upload(job):
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 CW: stored 4000x1000 landscape, shown 1000x4000 portrait
    Image.new("RGB", (4000, 1000), (200, 0, 0)).save(job["dir"] / "source.jpg", exif=exif)
    job["go"]()
    (w, h), suffix = job["calls"]["generate"][0]["sizes"][0]
    assert suffix == ".png"
    assert h > w and max(w, h) <= 2048


def test_food_and_beauty_use_their_own_scene(job):
    job["go"](category="beauty")
    job["go"](category="food")
    prompts = [c["prompt"] for c in job["calls"]["generate"]]
    assert "plinth" in prompts[0] and "flavour" in prompts[3]
