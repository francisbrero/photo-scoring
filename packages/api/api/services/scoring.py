"""Rescore cached attributes using the same weights and penalties as the CLI."""

from typing import Self

from pydantic import BaseModel, Field, model_validator


class Attributes(BaseModel):
    composition: float = Field(ge=0, le=1, strict=True)
    subject_strength: float = Field(ge=0, le=1, strict=True)
    visual_appeal: float = Field(ge=0, le=1, strict=True)
    sharpness: float = Field(ge=0, le=1, strict=True)
    exposure_balance: float = Field(ge=0, le=1, strict=True)
    noise_level: float = Field(ge=0, le=1, strict=True)


class ScoringWeights(BaseModel):
    """Custom weights for rescoring photos."""

    # Aesthetic attribute weights
    composition: float = Field(default=0.4, ge=0.0, le=1.0)
    subject_strength: float = Field(default=0.35, ge=0.0, le=1.0)
    visual_appeal: float = Field(default=0.25, ge=0.0, le=1.0)
    # Technical attribute weights
    sharpness: float = Field(default=0.4, ge=0.0, le=1.0)
    exposure_balance: float = Field(default=0.35, ge=0.0, le=1.0)
    noise_level: float = Field(default=0.25, ge=0.0, le=1.0)
    # Category weights
    aesthetic_weight: float = Field(default=0.6, ge=0.0, le=1.0)
    technical_weight: float = Field(default=0.4, ge=0.0, le=1.0)
    # Threshold penalties
    sharpness_threshold: float = Field(default=0.2, ge=0.0, le=1.0)
    exposure_threshold: float = Field(default=0.1, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_groups(self) -> Self:
        if not (self.composition or self.subject_strength or self.visual_appeal):
            raise ValueError("Choose at least one aesthetic attribute.")
        if not (self.sharpness or self.exposure_balance or self.noise_level):
            raise ValueError("Choose at least one technical attribute.")
        if abs(self.aesthetic_weight + self.technical_weight - 1) > 0.000001:
            raise ValueError("Aesthetic and technical weights must add up to one.")
        return self


def compute_scores(
    attributes: dict | Attributes, weights: ScoringWeights | None = None
) -> dict[str, float]:
    a = Attributes.model_validate(attributes)
    w = weights or ScoringWeights()
    aesthetic = (
        a.composition * w.composition
        + a.subject_strength * w.subject_strength
        + a.visual_appeal * w.visual_appeal
    ) / (w.composition + w.subject_strength + w.visual_appeal)
    technical = (
        a.sharpness * w.sharpness
        + a.exposure_balance * w.exposure_balance
        + a.noise_level * w.noise_level
    ) / (w.sharpness + w.exposure_balance + w.noise_level)
    score = aesthetic * w.aesthetic_weight + technical * w.technical_weight
    if a.sharpness < w.sharpness_threshold:
        score *= 1 - (w.sharpness_threshold - a.sharpness) / w.sharpness_threshold * 0.5
    if a.exposure_balance < w.exposure_threshold:
        score *= 1 - (w.exposure_threshold - a.exposure_balance) / w.exposure_threshold * 0.3
    return {
        "aesthetic_score": round(aesthetic, 4),
        "technical_score": round(technical, 4),
        "final_score": round(score * 100, 2),
    }
