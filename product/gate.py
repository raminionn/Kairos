"""Image helpers: loading, masks, crops, label OCR, and the threshold check app shots use.

Images are HxWx3 uint8 RGB arrays; masks are HxW bool arrays.
"""

import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from contracts.product import Checks


def load_image(src: Path | bytes) -> np.ndarray:
    """Open a file path or raw bytes; apply EXIF rotation; return RGB."""
    f = io.BytesIO(src) if isinstance(src, bytes) else src
    with Image.open(f) as im:
        return np.asarray(ImageOps.exif_transpose(im).convert("RGB")).copy()


def crop(img: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Bounding box of the mask; pixels outside the mask become white."""
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    out = img[y0:y1, x0:x1].copy()
    out[~mask[y0:y1, x0:x1]] = 255
    return out


def _norm(s: str) -> str:
    return " ".join(s.upper().split())


def cer(reference: str, hypothesis: str) -> float:
    """Character error rate: Levenshtein distance / reference length. Used by eval/product."""
    ref, hyp = _norm(reference), _norm(hypothesis)
    prev = list(range(len(hyp) + 1))
    for i, rc in enumerate(ref, 1):
        cur = [i]
        for j, hc in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return prev[-1] / len(ref)


# (check name, threshold key, fails when value is above the threshold)
_RULES = [
    ("ocr_cer", "ocr_cer_max", True),
    ("dino_sim", "dino_sim_min", False),
    ("delta_e", "delta_e_max", True),
    ("silhouette_iou", "silhouette_iou_min", False),
    ("ssim", "ssim_min", False),
]


def decide(checks: Checks, thresholds: dict[str, float]) -> list[str]:
    """Names of failed checks. A None check or a missing threshold is skipped."""
    failed = []
    for name, key, upper in _RULES:
        value, limit = getattr(checks, name), thresholds.get(key)
        if value is None or limit is None:
            continue
        if (value > limit) if upper else (value < limit):
            failed.append(name)
    return failed


# ---------------------------------------------------------------- model wrappers
# torch / transformers / rapidocr import lazily: the pure part above runs without the `gpu` extra.

_birefnet = None
_ocr = None

_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


def get_mask(img: np.ndarray) -> np.ndarray:
    """Main object mask (BiRefNet, 1024x1024 input)."""
    global _birefnet
    import torch

    dev, dtype = ("cuda", torch.float16) if torch.cuda.is_available() else ("cpu", torch.float32)
    if _birefnet is None:
        from transformers import AutoModelForImageSegmentation

        m = AutoModelForImageSegmentation.from_pretrained("ZhengPeng7/BiRefNet", trust_remote_code=True)
        _birefnet = m.to(dev, dtype).eval()
    x = (cv2.resize(img, (1024, 1024), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 - _MEAN) / _STD
    with torch.no_grad():
        prob = _birefnet(torch.from_numpy(x.transpose(2, 0, 1))[None].to(dev, dtype))[-1].sigmoid()[0, 0]
    h, w = img.shape[:2]
    return cv2.resize(prob.float().cpu().numpy(), (w, h), interpolation=cv2.INTER_LINEAR) > 0.5


def read_text(img: np.ndarray) -> str:
    """Label text (RapidOCR, PP-OCR models, CPU). Lines with confidence < 0.5 are dropped."""
    global _ocr
    if _ocr is None:
        from rapidocr import RapidOCR

        _ocr = RapidOCR()
    res = _ocr(cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
    if res.txts is None:
        return ""
    return " ".join(t for t, s in zip(res.txts, res.scores) if s >= 0.5)


def label_text(raw: str) -> str:
    """OCR text worth checking as a label: at least 3 letters or digits, else "" (no label).

    A label-free source can give stray OCR noise like "7"; comparing every output to that
    would fail the label check on every image.
    """
    text = raw.strip()
    return text if sum(c.isalnum() for c in text) >= 3 else ""
