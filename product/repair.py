"""Pixel work that keeps real pixels: studio composite, close-up crop (clothing), screen paste (app)."""

import cv2
import numpy as np
from skimage.metrics import structural_similarity

STUDIO_MAX_SIDE = 2400  # long side of a studio composite


def _bbox(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    return ys.min(), ys.max() + 1, xs.min(), xs.max() + 1


# ---------------------------------------------------------------- studio shots (no AI)


def palette_color(img: np.ndarray, mask: np.ndarray | None = None) -> tuple[int, int, int]:
    """Main colour: median of the most saturated quarter of the (masked) pixels."""
    px = (img[mask] if mask is not None else img.reshape(-1, 3)).astype(np.int16)
    sat = px.max(1) - px.min(1)
    strong = px[sat >= np.percentile(sat, 75)]
    return tuple(int(v) for v in np.median(strong, axis=0))


def hex_color(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def studio(source: np.ndarray, mask: np.ndarray, bg: tuple[int, int, int]) -> np.ndarray:
    """Real cutout, centred on a plain 4:5 backdrop with a soft shadow. The item fills 80% of the frame."""
    y0, y1, x0, x1 = _bbox(mask)
    piece = source[y0:y1, x0:x1].astype(np.float32)
    alpha = mask[y0:y1, x0:x1].astype(np.float32)
    h, w = alpha.shape
    H = max(h / 0.8, w / 0.8 * 5 / 4)
    s = min(1.0, STUDIO_MAX_SIDE / H)  # never upscale the real pixels
    H, h, w = round(H * s), max(1, round(h * s)), max(1, round(w * s))
    W = round(H * 4 / 5)
    piece = cv2.resize(piece, (w, h), interpolation=cv2.INTER_AREA)
    alpha = cv2.GaussianBlur(cv2.resize(alpha, (w, h), interpolation=cv2.INTER_LINEAR), (0, 0), 1.0)

    y, x = (H - h) // 2, (W - w) // 2
    full = np.zeros((H, W), np.float32)
    full[y : y + h, x : x + w] = alpha
    shift = np.float32([[1, 0, 0], [0, 1, 0.015 * H]])  # shadow falls a little below the item
    shadow = cv2.GaussianBlur(cv2.warpAffine(full, shift, (W, H)), (0, 0), 0.02 * H)[..., None] * 0.3

    out = np.full((H, W, 3), bg, np.float32) * (1 - shadow)
    a = alpha[..., None]
    out[y : y + h, x : x + w] = a * piece + (1 - a) * out[y : y + h, x : x + w]
    return out.clip(0, 255).round().astype(np.uint8)


def closeup(source: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """4:5 crop of the real photo, half the item's width, at the item's centre (where prints usually sit).

    ponytail: fixed centre crop; aim at the OCR text boxes if prints off-centre get cut.
    """
    y0, y1, x0, x1 = _bbox(mask)
    w = max(8, (x1 - x0) // 2)
    h = min(round(w * 5 / 4), source.shape[0])
    w = min(w, round(h * 4 / 5))
    cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
    top = int(np.clip(cy - h // 2, 0, source.shape[0] - h))
    left = int(np.clip(cx - w // 2, 0, source.shape[1] - w))
    return source[top : top + h, left : left + w].copy()


# ---------------------------------------------------------------- app screens (green screen paste)


def _order(pts: np.ndarray) -> np.ndarray:
    """TL, TR, BR, BL."""
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.float32([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]])


def _green(img: np.ndarray) -> np.ndarray:
    r, g, b = img[..., 0].astype(int), img[..., 1].astype(int), img[..., 2].astype(int)
    m = ((g >= 200) & (r <= 80) & (b <= 80)).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))


def find_green_quads(img: np.ndarray, min_area: float = 0.01) -> list[np.ndarray]:
    """Corners of every pure green (#00FF00) screen, largest first, then left to right."""
    contours, _ = cv2.findContours(_green(img), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    quads = []
    for c in contours:
        if cv2.contourArea(c) < min_area * img.shape[0] * img.shape[1]:
            continue
        approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(approx) == 4:
            quads.append(_order(approx.reshape(4, 2).astype(np.float32)))
    if not quads:
        return []
    hero = max(quads, key=lambda q: cv2.contourArea(q))
    rest = sorted((q for q in quads if q is not hero), key=lambda q: q[:, 0].mean())
    return [hero, *rest]


def _quad_size(quad: np.ndarray) -> tuple[int, int]:
    tl, tr, br, bl = quad
    w = max(8, round((np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2))
    h = max(8, round((np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2))
    return w, h


def fit_screen(shot: np.ndarray, quad: np.ndarray) -> np.ndarray:
    """Crop the screenshot to the quad's aspect: keep the top (a long web page shows its first section)."""
    w, h = _quad_size(quad)
    H, W = shot.shape[:2]
    if W / H < w / h:  # screenshot taller than the screen
        return shot[: max(1, round(W * h / w))]
    cw = max(1, round(H * w / h))
    x = (W - cw) // 2
    return shot[:, x : x + cw]


def _rect(shot: np.ndarray) -> np.ndarray:
    h, w = shot.shape[:2]
    return np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])


def paste_screen(img: np.ndarray, quad: np.ndarray, screenshot: np.ndarray) -> np.ndarray:
    """Perspective-warp the screenshot onto the quad, only over the green pixels (keeps rounded corners)."""
    shot = fit_screen(screenshot, quad)
    H, W = img.shape[:2]
    warped = cv2.warpPerspective(shot, cv2.getPerspectiveTransform(_rect(shot), quad), (W, H), borderMode=cv2.BORDER_REPLICATE)
    inside = np.zeros((H, W), np.uint8)
    cv2.fillConvexPoly(inside, quad.astype(np.int32), 1)
    grow = np.ones((5, 5), np.uint8)  # cover the green edge (2 px)
    mask = cv2.dilate(inside & _green(img), grow).astype(bool)
    out = img.copy()
    out[mask] = warped[mask]
    return out


def screen_ssim(img: np.ndarray, quad: np.ndarray, screenshot: np.ndarray) -> float:
    """Compare the screen region with the screenshot (greyscale SSIM) at the quad's own size.

    Comparing at full screenshot size would measure resolution lost on a small screen, not paste errors.
    """
    w, h = _quad_size(quad)
    target = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    back = cv2.warpPerspective(img, cv2.getPerspectiveTransform(quad, target), (w, h))
    a = cv2.cvtColor(back, cv2.COLOR_RGB2GRAY)
    shot = cv2.resize(fit_screen(screenshot, quad), (w, h), interpolation=cv2.INTER_AREA)
    b = cv2.cvtColor(shot, cv2.COLOR_RGB2GRAY)
    return float(structural_similarity(a, b, data_range=255))


def paste_screens(img: np.ndarray, screens: list[np.ndarray]) -> tuple[np.ndarray, float] | None:
    """Paste screens[0] on the largest green screen, the others left to right (reused if too few).

    Returns (image, lowest SSIM), or None if the image has no green screen.
    """
    quads = find_green_quads(img)
    if not quads:
        return None
    out = img
    for i, q in enumerate(quads):
        out = paste_screen(out, q, screens[i % len(screens)])
    return out, min(screen_ssim(out, q, screens[i % len(screens)]) for i, q in enumerate(quads))
