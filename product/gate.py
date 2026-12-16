"""Image helpers: loading, masks, crops and label OCR.

Images are HxWx3 uint8 RGB arrays; masks are HxW bool arrays.
"""

import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps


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


def clean_mask(mask: np.ndarray) -> np.ndarray:
    """The garment alone: thin attachments (hanger hook, strings, tag loops) are cut off, then only the
    largest part is kept, so bits of the background or another item never reach the model."""
    m = mask.astype(np.uint8)
    k = max(3, int(min(m.shape) * 0.015)) | 1
    opened = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(opened, connectivity=8)
    if n <= 1:
        return mask
    out = (lab == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    holes = cv2.copyMakeBorder(1 - out, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    cv2.floodFill(holes, None, (0, 0), 0)  # what is left are holes inside the garment
    out = (out | holes[1:-1, 1:-1]).astype(bool)
    return out if out.sum() >= 0.5 * mask.sum() else mask


def ocr_lines(img: np.ndarray) -> list[tuple[str, float, np.ndarray]]:
    """Every OCR line as (text, confidence, 4x2 box in pixels)."""
    global _ocr
    if _ocr is None:
        from rapidocr import RapidOCR

        _ocr = RapidOCR()
    res = _ocr(cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
    if res.txts is None:
        return []
    return [(t, float(sc), np.asarray(b, float)) for t, sc, b in zip(res.txts, res.scores, res.boxes)]


def read_print(img: np.ndarray, mask: np.ndarray) -> str:
    """Text printed on the garment itself. A line counts only if it sits well inside the garment and is
    big enough to be a print: size tags, care labels, hanger text and background text are ignored, so
    they never end up in the prompt (the model would then paint them on the shirt)."""
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return ""
    height = ys.max() - ys.min() + 1
    k = max(3, int(height * 0.04)) | 1
    inner = cv2.erode(mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    h, w = mask.shape
    keep = []
    for text, score, box in ocr_lines(img):
        tall = box[:, 1].max() - box[:, 1].min()
        corners = [(min(max(int(x), 0), w - 1), min(max(int(y), 0), h - 1)) for x, y in box]
        if score >= 0.6 and tall >= 0.025 * height and all(inner[y, x] for x, y in corners):
            keep.append(text)
    return " ".join(keep)


def label_text(raw: str) -> str:
    """OCR text worth checking as a label: at least 3 letters or digits, else "" (no label).

    A label-free source can give stray OCR noise like "7"; comparing every output to that
    would fail the label check on every image.
    """
    text = raw.strip()
    return text if sum(c.isalnum() for c in text) >= 3 else ""
