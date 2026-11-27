"""Product photo stage: request.json + uploads -> variants/v1..v3.png + result.json.

Three fixed shots per category. Clothing and app screens keep their real pixels.
- food, beauty: three AI ad scenes from the template (the model sees the photo and the cutout)
- fashion:      front flat, back flat (if a back photo is given), print close-up (no AI)
- mobile, web:  three AI scenes (phone or laptop) with green screens; the real screenshots are pasted on
"""

import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

from contracts.product import Checks, ProductRequest, ProductResult, Variant
from product import gate, generate, repair

TEMPLATES = Path(__file__).parent / "templates"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 20 * 1024 * 1024
FASHION_BG = (0xE5, 0xE9, 0xEC)
GROUP = {"food": "product", "beauty": "product", "fashion": "fashion", "mobile": "app", "web": "app"}
DEVICE = {"mobile": "smartphone", "web": "laptop"}


class ProductError(Exception):
    pass


def load_config(path: Path = Path(__file__).parent / "config.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_template(category: str) -> dict:
    return yaml.safe_load((TEMPLATES / f"{category}.yaml").read_text(encoding="utf-8"))


def build_prompt(prompt: str, props: str | None, **values: str) -> str:
    for k, v in {"props": props or "", **values}.items():
        prompt = prompt.replace("{" + k + "}", v)
    return " ".join(prompt.split())


def _load_image(folder: Path, name: str) -> np.ndarray:
    src = folder / name
    if src.suffix.lower() not in ALLOWED:
        raise ProductError(f"upload must be one of {sorted(ALLOWED)}, got {src.suffix or 'no extension'}")
    if not src.is_file():
        raise ProductError(f"upload not found: {name}")
    if src.stat().st_size > MAX_BYTES:
        raise ProductError(f"{name} is larger than 20 MB")
    try:
        return gate.load_image(src)
    except Exception as e:
        raise ProductError(f"{name} is not a readable image") from e


def _load_request(input_path: Path) -> tuple[ProductRequest, list[np.ndarray]]:
    try:
        req = ProductRequest.model_validate_json(input_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:  # ValueError covers ValidationError and bad UTF-8
        raise ProductError(f"bad request file: {e}") from e
    return req, [_load_image(input_path.parent, name) for name in req.images]


MAX_SIDE = 2048  # long side sent to the image model (a 20 MB upload as base64 can hit request size limits)


def _upload_copy(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    s = MAX_SIDE / max(h, w)
    if s >= 1:
        return img
    return np.asarray(Image.fromarray(img).resize((round(w * s), round(h * s)), Image.LANCZOS))


def _save(img: np.ndarray, path: Path) -> Path:
    Image.fromarray(img).save(path)
    return path


def _mask(img: np.ndarray) -> np.ndarray:
    m = gate.get_mask(img)
    if m.sum() < 0.01 * m.size:
        raise ProductError("no item found in the upload")
    return m


def _fixed(vid: str, img: np.ndarray) -> tuple[Variant, np.ndarray]:
    """A shot made from real pixels only: nothing to check, nothing to retry."""
    return Variant(id=vid, path="", attempts=0, repaired=False, passed=True, checks=Checks(), fail_reasons=[]), img


def _generated(vid, prompt, refs, gen, config, check=None) -> tuple[Variant, np.ndarray | None]:
    """Generate and retry up to max_retries when the model gives no image or `check` fails.

    check(img) -> (img, checks, reasons). Only app uses one: an image with no green screen is useless.
    """
    img, checks, reasons, attempts = None, Checks(), [], 0
    while attempts <= config["max_retries"]:
        key = f"{vid}-a{attempts}"
        attempts += 1
        try:
            img = gen(prompt, refs, key)
        except generate.FatalGenerationError:
            raise
        except generate.GenerationError as e:
            print(f"{vid} attempt {attempts}: {e}", file=sys.stderr)
            img, reasons = None, ["generation_error"]
            continue
        img, checks, reasons = check(img) if check else (img, Checks(), [])
        if not reasons:
            break
    return Variant(id=vid, path="", attempts=attempts, repaired=False, passed=not reasons,
                   checks=checks, fail_reasons=reasons), img


def _parallel(jobs: list[tuple]) -> list:
    """Run _generated for each job at the same time (each is one slow HTTP call); keep the order."""
    with ThreadPoolExecutor(len(jobs)) as pool:
        return [f.result() for f in [pool.submit(_generated, *j) for j in jobs]]


def run(input_path: Path, output_path: Path, config: dict) -> None:
    input_path, output_path = Path(input_path), Path(output_path)
    req, images = _load_request(input_path)
    cat = req.category
    group = GROUP[cat]  # templates in one group share the pipeline, model and thresholds
    model = config["models"].get(group, "")
    thresholds = config["thresholds"].get(group, {})
    cache = Path(config.get("cache_dir", "data/cache/product"))
    vdir = output_path.parent / "variants"
    vdir.mkdir(parents=True, exist_ok=True)
    reference_text = ""

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        template = {} if group == "fashion" else load_template("app" if group == "app" else cat)

        def gen(p: str, refs: list[Path], key: str) -> np.ndarray:
            raw = generate.generate_image(model, p, refs, key, cache, template.get("aspect_ratio"))
            return gate.load_image(raw)

        if group == "product":
            source = images[0]
            cut = gate.crop(source, _mask(source))
            refs = [_save(_upload_copy(source), tmp / "source.png"), _save(cut, tmp / "cutout.png")]
            shots = _parallel([(f"v{i}", build_prompt(f"{p} {template['keep']}", req.props), refs, gen, config)
                               for i, p in enumerate(template["prompts"], 1)])

        elif group == "fashion":
            masks = [_mask(img) for img in images[:2]]
            texts = [gate.label_text(gate.read_text(gate.crop(img, m))) for img, m in zip(images, masks)]
            best = max(range(len(texts)), key=lambda i: len(texts[i]))  # close-up of the side with the print
            reference_text = texts[best]
            shots = [_fixed("v1", repair.studio(images[0], masks[0], FASHION_BG))]
            if len(masks) > 1:
                shots.append(_fixed("v2", repair.studio(images[1], masks[1], FASHION_BG)))
            shots.append(_fixed(f"v{len(shots) + 1}", repair.closeup(images[best], masks[best])))

        else:  # app
            screens = images
            n = len(screens) - 1
            values = {
                "device": DEVICE[cat],
                "color": repair.hex_color(repair.palette_color(screens[0])),
                "cards": (f"Around it float {n} thin flat screen panels, tilted in 3D, each screen solid pure green "
                          f"(#00FF00).") if n else "",
            }
            refs = [_save(_upload_copy(screens[0]), tmp / "screen.png")]

            def check(img):
                pasted = repair.paste_screens(img, screens)
                if pasted is None:
                    return img, Checks(), ["no_screen"]
                out, ssim = pasted
                checks = Checks(ssim=ssim)
                return out, checks, gate.decide(checks, thresholds)

            shots = _parallel([(f"v{i}", build_prompt(p, req.props, **values), refs, gen, config, check)
                               for i, p in enumerate(template["prompts"], 1)])

    variants = []
    for v, img in shots:
        if img is not None:
            v.path = f"variants/{v.id}.png"
            _save(img, output_path.parent / v.path)
        variants.append(v)
    result = ProductResult(category=cat, model=model, reference_text=reference_text, variants=variants)
    output_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
