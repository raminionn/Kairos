"""Product photo stage: request.json + uploads -> variants/v1..vN.png + result.json.

Fixed AI shots per category (one per template prompt), made in parallel. The model sees the uploads as references.
- food, beauty: two ad scenes from the template (the model sees the photo and the cutout)
- fashion:      front flat lay, back flat lay (or a retail fold without a back photo), close-up
- mobile, web:  three device mockups (phone or laptop) showing the screenshots
"""

import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

from contracts.product import Checks, ProductRequest, ProductResult, Variant
from product import gate, generate
from product.debug import Debug

TEMPLATES = Path(__file__).parent / "templates"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 20 * 1024 * 1024
GROUP = {"food": "product", "beauty": "product", "fashion": "fashion", "mobile": "app", "web": "app"}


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


def _crop_mask(mask: np.ndarray) -> np.ndarray:
    """The mask cut to the same box as gate.crop, so it lines up with the cutout."""
    ys, xs = np.nonzero(mask)
    return mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _mask(img: np.ndarray) -> np.ndarray:
    m = gate.get_mask(img)
    if m.sum() < 0.01 * m.size:
        raise ProductError("no item found in the upload")
    return m


def _brand_color(img: np.ndarray) -> str:
    """Hex of the accent colour: median of the most vivid 5% of the pixels.

    A dark app is mostly grey; a wider cut (e.g. the top quarter) gives a muddy brown, not the accent.
    """
    px = img.reshape(-1, 3).astype(np.int16)
    vivid = px.max(1) - px.min(1)  # chroma: high only for bright, saturated pixels
    return "#{:02x}{:02x}{:02x}".format(*(int(v) for v in np.median(px[vivid >= np.percentile(vivid, 95)], axis=0)))


def _layout(images: list[np.ndarray], layout: str) -> np.ndarray:
    """Layout sheet: the screens side by side on white, in the left-to-right order the scene must use.

    The model ignores "reference image N"; it copies a picture of the arrangement reliably.
    single: the main screen. three: other, MAIN, other. cards: the other screens split around MAIN.
    """
    main, rest = images[0], images[1:]
    if layout == "single":
        row, mid = [main], 0
    elif layout == "three":
        others = rest or [main]
        row, mid = [others[0], main, others[1 % len(others)]], 1
    else:
        k = len(rest) // 2
        row, mid = rest[:k] + [main] + rest[k:], k
    h, gap = 1000, 80
    tiles = [Image.fromarray(s).convert("RGB") for s in row]
    tiles = [t.resize((round(t.width * th / t.height), th), Image.LANCZOS)
             for t, th in zip(tiles, [h if i == mid else round(h * 0.8) for i in range(len(row))])]
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + gap * (len(tiles) + 1), h + 2 * gap), "white")
    x = gap
    for t in tiles:
        sheet.paste(t, (x, gap + (h - t.height) // 2))
        x += t.width + gap
    return np.asarray(sheet)


def _generated(vid, prompt, refs, gen, config) -> tuple[Variant, np.ndarray | None]:
    """Generate; retry up to max_retries when the model gives no image."""
    img, reasons, attempts = None, [], 0
    while attempts <= config["max_retries"]:
        key = f"{vid}-a{attempts}"
        attempts += 1
        try:
            img, reasons = gen(prompt, refs, key), []
            break
        except generate.FatalGenerationError:
            raise
        except generate.GenerationError as e:
            print(f"{vid} attempt {attempts}: {e}", file=sys.stderr)
            img, reasons = None, ["generation_error"]
    return Variant(id=vid, path="", attempts=attempts, repaired=False, passed=not reasons,
                   checks=Checks(), fail_reasons=reasons), img


def _parallel(jobs: list[tuple]) -> list:
    """Run _generated for each job at the same time (each is one slow HTTP call); keep the order."""
    with ThreadPoolExecutor(len(jobs)) as pool:
        return [f.result() for f in [pool.submit(_generated, *j) for j in jobs]]


def run(input_path: Path, output_path: Path, config: dict) -> None:
    input_path, output_path = Path(input_path), Path(output_path)
    req, images = _load_request(input_path)
    cat = req.category
    group = GROUP[cat]  # templates in one group share the pipeline and model
    model = config["models"].get(group, "")
    cache = Path(config.get("cache_dir", "data/cache/product"))
    vdir = output_path.parent / "variants"
    vdir.mkdir(parents=True, exist_ok=True)
    reference_text = ""
    dbg = Debug(output_path.parent / "debug" if config.get("debug") else None)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        template = load_template(cat)

        def gen(p: str, refs: list[Path], key: str) -> np.ndarray:
            dbg.request(key, p, refs)
            raw = generate.generate_image(model, p, refs, key, cache, template.get("aspect_ratio"))
            return gate.load_image(raw)

        if group == "product":
            source = images[0]
            mask = _mask(source)
            cut = gate.crop(source, mask)
            dbg.image("1_source", source)
            dbg.masks("2_mask", source, mask)
            dbg.image("3_cutout", cut)
            refs = [_save(_upload_copy(source), tmp / "source.png"), _save(cut, tmp / "cutout.png")]
            shots = _parallel([(f"v{i}", build_prompt(f"{p} {template['keep']}", req.props), refs, gen, config)
                               for i, p in enumerate(template["prompts"], 1)])

        elif group == "fashion":
            raws = [_mask(img) for img in images[:2]]
            masks = [gate.clean_mask(m) for m in raws]
            cuts = [gate.crop(img, m) for img, m in zip(images, masks)]
            texts = [gate.label_text(gate.read_print(c, _crop_mask(m))) for c, m in zip(cuts, masks)]
            if dbg:
                for i, (img, raw, m, c, t) in enumerate(zip(images, raws, masks, cuts, texts)):
                    dbg.image(f"photo{i}_1_source", img)
                    dbg.masks(f"photo{i}_2_mask_raw", img, raw)
                    dbg.masks(f"photo{i}_3_mask_clean", img, raw, m)
                    dbg.image(f"photo{i}_4_cutout", c)
                    dbg.text(f"photo{i}_5_text", c, gate.ocr_lines(c), t)
            best = max(range(len(texts)), key=lambda i: len(texts[i]))  # close-up of the side with the print
            reference_text = texts[best]
            # Only the clean cutout: the full photo made the model copy the hanger, the floor and other clutter.
            refs = [[_save(c, tmp / f"cutout{i}.png")] for i, c in enumerate(cuts)]
            keep = template["keep"]
            if reference_text:  # the OCR words in the prompt help the model keep the print exact
                keep += f' The print reads exactly "{reference_text.replace(chr(34), "")}".'
            front, back, close = template["prompts"]
            jobs = [("v1", front, refs[0]),
                    ("v2", back, refs[1]) if len(refs) > 1 else ("v2", template["folded"], refs[0]),
                    ("v3", close, refs[best])]
            shots = _parallel([(vid, build_prompt(f"{p} {keep}", req.props), r, gen, config) for vid, p, r in jobs])

        else:  # app: first reference = layout sheet (where each screen goes), then the screenshots for detail
            card = "frameless phone screen card with rounded corners" if cat == "mobile" else "floating browser window"
            values = {
                "color": _brand_color(images[0]),
                "cards": (f"Every other screen of the layout sheet is a {card}, floating beside it in the same "
                          f"left-to-right order, slightly tilted, facing the camera and fully visible.")
                if len(images) > 1 else "",
            }
            screens = [_save(_upload_copy(img), tmp / f"screen{i}.png") for i, img in enumerate(images)]
            jobs = []
            for i, (p, layout) in enumerate(zip(template["prompts"], template["layouts"]), 1):
                sheet = _save(_layout(images, layout), tmp / f"sheet{i}.png")
                jobs.append((f"v{i}", build_prompt(f"{p} {template['keep']}", req.props, **values),
                             [sheet, *screens], gen, config))
            shots = _parallel(jobs)

    variants = []
    for v, img in shots:
        if img is not None:
            v.path = f"variants/{v.id}.png"
            _save(img, output_path.parent / v.path)
        variants.append(v)
    result = ProductResult(category=cat, model=model, reference_text=reference_text, variants=variants)
    output_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
