from typing import Annotated, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from contracts.genres import check_genre

Score = Annotated[int, Field(ge=1, le=10)]


class Scores(BaseModel):
    """Judge scores, 1-10 with anchors in decision/rubric.md. Higher retention_risk is worse."""

    model_config = ConfigDict(extra="forbid")

    hook: Score
    self_containment: Score
    emotional_peak: Score
    pacing: Score
    retention_risk: Score
    genre_fit: Score


class Signals(BaseModel):
    """Measured by code, not the LLM."""

    model_config = ConfigDict(extra="forbid")

    words_per_sec: float = Field(ge=0)
    audio_energy: Optional[float] = Field(ge=0, le=1)  # null when the video has no audio
    cut_count: Optional[int] = Field(default=None, ge=0)  # null until understanding has shots


class Clip(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    rank: int = Field(ge=1)
    start: float = Field(ge=0)
    end: float
    title: str
    hook_text: str
    suggested_caption: str
    scores: Scores
    signals: Signals
    total: float = Field(ge=0, le=1)  # computed by code from per-genre weights
    reasons: List[str] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def _ordered(self) -> "Clip":
        if self.end <= self.start:
            raise ValueError(f"clip {self.id} must end after it starts")
        return self


class ClipList(BaseModel):
    """clips.json: the ranked clips Decision hands to Render and the web app."""

    model_config = ConfigDict(extra="forbid")

    video_id: str = Field(min_length=1, pattern=r"^\S+$")
    genre: str
    clips: List[Clip] = Field(default_factory=list)

    @field_validator("genre")
    @classmethod
    def _known_genre(cls, value: str) -> str:
        return check_genre(value)

    @model_validator(mode="after")
    def _ranks(self) -> "ClipList":
        if [c.rank for c in self.clips] != list(range(1, len(self.clips) + 1)):
            raise ValueError("clips must be sorted by rank, ranks 1..n with no gaps")
        return self
