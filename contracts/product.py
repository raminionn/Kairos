"""File contracts for the product photo module (request.json -> result.json)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal["food", "beauty", "fashion", "mobile", "web"]  # the 5 templates


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProductRequest(_Strict):
    version: Literal[1] = 1
    category: Category
    # Paths relative to the request file's folder. images[0] = main photo or screen.
    # fashion: images[1] = optional back photo. mobile, web: images[1:] = other screens.
    images: list[str] = Field(min_length=1, max_length=5)
    props: str | None = None


class Checks(_Strict):
    """Gate scores. None = check does not apply (e.g. no text on the source)."""

    ocr_cer: float | None = None
    dino_sim: float | None = None
    delta_e: float | None = None
    silhouette_iou: float | None = None
    ssim: float | None = None


class Variant(_Strict):
    id: str
    path: str  # relative to the result file's folder
    attempts: int
    repaired: bool
    passed: bool
    checks: Checks
    fail_reasons: list[str]


class ProductResult(_Strict):
    version: Literal[1] = 1
    category: Category
    model: str
    reference_text: str
    variants: list[Variant]
