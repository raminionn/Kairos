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
from product.run import _brand_color, _layout, ProductError, build_prompt, load_config, run

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]


def png(img: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return buf.getvalue()


def disk_image():
    img = np.full((120, 120, 3), 255, np.uint8)
    cv2.circle(img, (60, 60), 30, (200, 0, 0), -1)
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
        nxt = state["images"].pop(0) if state["images"] and key.startswith("v1-") else disk_image()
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
    monkeypatch.setattr(gate, "read_print", lambda img, mask: state["text"].pop(0) if state["text"] else "HONEY")

    config = load_config()
    config["cache_dir"] = str(tmp_path / "cache")

    def go(category="food", images=("source.jpg",), props=None):
        req = tmp_path / "request.json"
        req.write_text(json.dumps({"category": category, "images": list(images), "props": props}), encoding="utf-8")
        run(req, tmp_path / "result.json", config)
        calls["generate"].sort(key=lambda c: c["key"])
        return ProductResult.model_validate_json((tmp_path / "result.json").read_text(encoding="utf-8"))

    return {"dir": tmp_path, "go": go, "calls": calls, "state": state, "config": config}


# ---------------------------------------------------------------- product


def test_food_two_ai_scenes_no_checks(job):
    res = job["go"]()
    assert [v.id for v in res.variants] == ["v1", "v2"]
    assert all(v.passed and v.attempts == 1 and (job["dir"] / v.path).exists() for v in res.variants)
    calls = job["calls"]["generate"]
    assert [c["key"] for c in calls] == ["v1-a0", "v2-a0"]
    assert len({c["prompt"] for c in calls}) == 2  # two different scenes
    assert all(len(c["images"]) == 2 for c in calls)  # upload + cutout
    assert all("label text and logo" in c["prompt"] for c in calls)


def test_shots_run_at_the_same_time(job, monkeypatch):
    import threading

    barrier = threading.Barrier(2, timeout=5)  # breaks if the shots run one after the other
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


def test_fashion_front_back_closeup_with_ai(job):
    job["state"]["text"] = ["", "MODERN CULTURE"]  # print is on the back
    res = job["go"](category="fashion", images=["source.jpg", "back.jpg"])
    assert [v.id for v in res.variants] == ["v1", "v2", "v3"]
    assert all(v.passed and v.attempts == 1 for v in res.variants)
    assert res.reference_text == "MODERN CULTURE" and res.model
    calls = job["calls"]["generate"]
    refs = [[p.name for p in c["images"]] for c in calls]
    assert refs == [["cutout0.png"], ["cutout1.png"], ["cutout1.png"]]  # never the cluttered photo
    assert "back of the garment" in calls[1]["prompt"] and "Close-up" in calls[2]["prompt"]
    assert all('The print reads exactly "MODERN CULTURE"' in c["prompt"] for c in calls)


def test_fashion_without_back_gives_a_fold(job):
    job["state"]["text"] = ["a"]  # OCR noise only: no print text in the prompt
    res = job["go"](category="fashion")
    assert [v.id for v in res.variants] == ["v1", "v2", "v3"]
    calls = job["calls"]["generate"]
    assert "folded" in calls[1]["prompt"]
    assert not any("print reads" in c["prompt"] for c in calls)


# ---------------------------------------------------------------- app


def test_app_three_scenes_from_screenshots(job):
    Image.fromarray(np.full((800, 400, 3), (30, 60, 220), np.uint8)).save(job["dir"] / "screen.png")
    res = job["go"](category="mobile", images=["screen.png"])
    assert [v.id for v in res.variants] == ["v1", "v2", "v3"]
    assert all(v.passed and v.attempts == 1 for v in res.variants)
    calls = job["calls"]["generate"]
    assert all("smartphone" in c["prompt"] and "#1e3cdc" in c["prompt"] for c in calls)  # colour from the screen
    assert all("copy each one exactly" in c["prompt"] and "{" not in c["prompt"] for c in calls)
    assert all([p.name for p in c["images"]] == [f"sheet{k}.png", "screen0.png"] for k, c in enumerate(calls, 1))
    assert "floating beside it" not in calls[0]["prompt"]  # one screenshot: no floating cards


def test_brand_color_is_the_accent_of_a_dark_app():
    img = np.full((100, 100, 3), 30, np.uint8)  # mostly dark grey
    img[:8] = (223, 86, 52)  # small orange accent
    assert _brand_color(img) == "#df5634"


def test_layout_sheet_puts_the_main_screen_in_the_centre():
    a, b, c, d = (np.full((200, 100, 3), v, np.uint8) for v in (10, 100, 150, 200))
    def order(layout, imgs):  # grey value of each tile, left to right, along the middle row
        sheet = _layout(imgs, layout)
        row = sheet[sheet.shape[0] // 2, :, 0]
        return [int(v) for k, v in enumerate(row) if v != 255 and (k == 0 or row[k - 1] == 255)]
    assert order("three", [a, b, c]) == [100, 10, 150]
    assert order("three", [a]) == [10, 10, 10]
    assert order("cards", [a, b, c, d]) == [100, 10, 150, 200]
    assert order("single", [a, b]) == [10]


def test_web_sends_sheet_and_every_screenshot(job):
    for n in ("a.png", "b.png"):
        Image.fromarray(np.full((600, 1000, 3), 200, np.uint8)).save(job["dir"] / n)
    job["go"](category="web", images=["a.png", "b.png"])
    calls = job["calls"]["generate"]
    assert "laptop" in calls[0]["prompt"] and "floating browser window" in calls[0]["prompt"]
    assert [p.name for p in calls[0]["images"]] == ["sheet1.png", "screen0.png", "screen1.png"]
    assert "floating" not in calls[1]["prompt"]  # laptop alone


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


def test_debug_saves_every_step(job, monkeypatch):
    monkeypatch.setattr(gate, "ocr_lines", lambda img: [("HELLO", 0.9, np.array([[1, 1], [9, 1], [9, 5], [1, 5]], float))])
    job["config"]["debug"] = True
    job["go"](category="fashion")
    names = {p.name for p in (job["dir"] / "debug").iterdir()}
    for step in ("1_source", "2_mask_raw", "3_mask_clean", "4_cutout", "5_text"):
        assert f"photo0_{step}.png" in names
    assert {"photo0_5_text.txt", "v1-a0_prompt.txt", "v1-a0_ref1.png"} <= names


def test_no_debug_folder_by_default(job):
    job["go"](category="food")
    assert not (job["dir"] / "debug").exists()
