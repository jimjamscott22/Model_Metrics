"""Pydantic schemas for the benchmarks API."""

from datetime import date

from pydantic import BaseModel, Field


class BenchmarkModel(BaseModel):
    """A single model's benchmark scores, matching docs/API-Integration-Guide.md."""

    id: str = Field(..., description="Unique, stable identifier")
    name: str = Field(..., description="Display name")
    lab: str = Field(..., description="Provider / lab name")
    open: bool = Field(..., description="True for open-weight models")
    hue: int = Field(..., ge=0, le=360, description="OKLCH color hue")
    released: str = Field(..., description="Release label, e.g. 'May 2026'")
    overall: float | None = Field(None, description="Overall score (Arena Elo)")
    coding: float | None = Field(None, description="SWE-bench Verified resolve rate, %")
    longctx: float | None = Field(None, description="Long-context & agentic composite, 0-100")
    reasoning: float | None = Field(None, description="Reasoning: Artificial Analysis Intelligence Index when fetched; MATH/GPQA composite % in the snapshot")
    vision: float | None = Field(None, description="Vision: LMArena vision Elo when fetched; MMMU/VQAv2 composite % in the snapshot")
    context: int | None = Field(None, description="Maximum supported context window size, in tokens")
    cost: float | None = Field(None, description="Blended cost, $ per 1M tokens (3:1 input:output)")
    speed: float | None = Field(None, description="Output speed, tokens/sec")
    released_at: date | None = Field(None, description="Release (catalogue listing) date, used to find the newest model")
    preview: bool = Field(False, description="True when the model is a preview release")
    variants: dict[str, str] = Field(
        default_factory=dict,
        description="Score field -> source entry name, for scores taken from a non-default variant",
    )
