"""--debug: save every intermediate step of a product job into debug/ next to result.json.

Only used when asked for, so a normal run writes nothing extra.
"""
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from product import gate


class Debug:
    def __init__(self, folder: Path | None):
        self.dir = folder
        if folder:
            folder.mkdir(parents=True, exist_ok=True)

    def __bool__(self) -> bool:
        return self.dir is not None

    def image(self, name: str, img: np.ndarray) -> None:
        if self:
            Image.fromarray(img).save(self.dir / f"{name}.png")

    def masks(self, name: str, img: np.ndarray, raw: np.ndarray, clean: np.ndarray | None = None) -> None:
        """The photo dimmed outside the mask. With clean: green edge = kept, red = cut off by clean_mask."""
        if not self:
            return
        out = img.copy()
        keep = raw if clean is None else clean
        out[~keep] = (out[~keep] * 0.25).astype(np.uint8)
        edge = cv2.morphologyEx(keep.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((5, 5), np.uint8)) > 0
        out[edge] = (60, 220, 90)
        if clean is not None:
            out[raw & ~clean] = (255, 0, 0)
        self.image(name, out)

    def text(self, name: str, cut: np.ndarray, lines: list, kept: str) -> None:
        """Every OCR line on the cutout: green box = used as the print, red = ignored."""
        if not self:
            return
        pic = Image.fromarray(cut).convert("RGB")
        d, font = ImageDraw.Draw(pic), ImageFont.load_default(size=max(14, cut.shape[0] // 45))
        words = kept.split()
        rows = []
        for t, score, box in lines:
            used = bool(t.split()) and all(w in words for w in t.split())
            colour = (0, 170, 0) if used else (230, 0, 0)
            d.polygon([tuple(p) for p in box], outline=colour, width=4)
            d.text((box[0][0], max(0, box[0][1] - font.size - 4)), f"{t} ({score:.2f})", fill=colour, font=font)
            rows.append(f"{'USED   ' if used else 'IGNORED'} {score:.2f}  {t}")
        pic.save(self.dir / f"{name}.png")
        (self.dir / f"{name}.txt").write_text("\n".join(rows + ["", f"print text sent to the model: {kept!r}"]), encoding="utf-8")

    def request(self, key: str, prompt: str, refs: list[Path]) -> None:
        """What one AI call gets: the prompt and every reference image, in order."""
        if not self:
            return
        (self.dir / f"{key}_prompt.txt").write_text(prompt, encoding="utf-8")
        for i, p in enumerate(refs, 1):
            shutil.copy(p, self.dir / f"{key}_ref{i}{Path(p).suffix}")
