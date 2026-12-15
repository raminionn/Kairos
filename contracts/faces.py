"""faces.json: every face found in the video, sampled a few times per second.

Written by understanding next to understanding.json. Render picks the main face per shot
and places the vertical crop around it. Boxes are fractions (0 to 1) of the upright frame,
so they do not depend on the resolution or the rotation of the source file.
"""

from typing import List

from pydantic import BaseModel, ConfigDict, Field, model_validator

from contracts.understanding import DURATION_TOLERANCE

EDGE_TOLERANCE = 1e-6  # rounding can push a box edge a hair past 1.0


class FaceBox(BaseModel):
    """One face: top-left corner (x, y), width and height, all as fractions of the frame."""

    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)
    score: float = Field(ge=0, le=1)  # detector confidence

    @model_validator(mode="after")
    def _inside_frame(self) -> "FaceBox":
        if self.x + self.w > 1 + EDGE_TOLERANCE or self.y + self.h > 1 + EDGE_TOLERANCE:
            raise ValueError(f"face box {self.x},{self.y} {self.w}x{self.h} runs outside the frame")
        return self


class FaceSample(BaseModel):
    """All faces found at time t. An empty list means no face at that time."""

    model_config = ConfigDict(extra="forbid")

    t: float = Field(ge=0)
    faces: List[FaceBox] = Field(default_factory=list)


class Faces(BaseModel):
    """faces.json for one video."""

    model_config = ConfigDict(extra="forbid")

    video_id: str = Field(min_length=1, pattern=r"^\S+$")
    duration: float = Field(gt=0)
    width: int = Field(gt=0)  # upright frame size in pixels, for turning fractions back into pixels
    height: int = Field(gt=0)
    sample_rate: float = Field(gt=0)  # samples per second
    samples: List[FaceSample] = Field(default_factory=list)

    @model_validator(mode="after")
    def _timing(self) -> "Faces":
        times = [s.t for s in self.samples]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("samples must be sorted by t with no repeats")
        if any(t > self.duration + DURATION_TOLERANCE for t in times):
            raise ValueError("samples run past the video duration")
        return self
