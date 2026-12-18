"""Deterministic explanation generation for image scores."""

from photo_score.config.schema import ScoringConfig
from photo_score.storage.models import NormalizedAttributes

# Human-readable attribute names
ATTR_NAMES = {
    "composition": "composition",
    "subject_strength": "subject clarity",
    "visual_appeal": "visual appeal",
    "sharpness": "sharpness",
    "exposure_balance": "exposure",
    "noise_level": "noise control",
}

LOCAL_CHECKS = {
    "composition": "Try a tighter crop and see where the strongest edges draw your eye.",
    "subject_strength": "Check for details in the background that compete with the subject.",
    "visual_appeal": "Check whether a small contrast adjustment separates the midtones.",
    "sharpness": "View the subject at full size to distinguish intentional blur from missed focus.",
    "exposure_balance": "Check the histogram for lost detail in the shadows or highlights.",
    "noise_level": "Inspect smooth areas at full size before applying noise reduction.",
}


class ExplanationGenerator:
    """Generates deterministic explanations for image scores."""

    def __init__(self, config: ScoringConfig):
        """Initialize generator with scoring configuration."""
        self.config = config

    def generate(
        self,
        attributes: NormalizedAttributes,
        contributions: dict[str, float],
        final_score: float,
    ) -> str:
        """Generate explanation for an image score.

        Args:
            attributes: Normalized attribute values.
            contributions: Per-attribute contribution values.
            final_score: Final computed score (0-100).

        Returns:
            Concise explanation string.
        """
        attr_values = {
            "composition": attributes.composition,
            "subject_strength": attributes.subject_strength,
            "visual_appeal": attributes.visual_appeal,
            "sharpness": attributes.sharpness,
            "exposure_balance": attributes.exposure_balance,
            "noise_level": attributes.noise_level,
        }

        # Sort by value to find strengths and weaknesses
        sorted_attrs = sorted(attr_values.items(), key=lambda x: x[1], reverse=True)

        if attributes.model_name == "local/pillow":
            if attributes.noise_level < 0.35 and attributes.sharpness < 0.2:
                return (
                    "Grain accounts for much of the apparent detail in this preview. "
                    + LOCAL_CHECKS["noise_level"]
                )
            if attributes.sharpness < 0.08 and attributes.exposure_balance < 0.08:
                return (
                    "The preview has very little edge detail and a low exposure rating. "
                    "Check the original for lost detail or a decoding problem."
                )
            strongest, rating = sorted_attrs[0]
            weakest = sorted_attrs[-1][0]
            return (
                f"The highest local estimate is {ATTR_NAMES[strongest]} ({rating:.0%}). "
                f"{ATTR_NAMES[weakest].capitalize()} ranks lowest. {LOCAL_CHECKS[weakest]}"
            )

        # Find strong attributes (>= 0.7) and weak ones (< 0.5)
        strong = [(a, v) for a, v in sorted_attrs if v >= 0.7]
        weak = [(a, v) for a, v in sorted_attrs if v < 0.5]

        parts = []

        # Score tier description
        if final_score >= 70:
            tier = "Near-publishable"
        elif final_score >= 55:
            tier = "Worth comparing"
        elif final_score >= 40:
            tier = "Needs review"
        else:
            tier = "Flawed"

        # Build explanation
        if strong:
            strong_names = [ATTR_NAMES[a] for a, _ in strong[:2]]
            if len(strong_names) == 2:
                parts.append(f"{tier}. Strong {strong_names[0]} and {strong_names[1]}.")
            else:
                parts.append(f"{tier}. Strong {strong_names[0]}.")
        else:
            parts.append(f"{tier}. No standout qualities.")

        # Weaknesses
        if weak:
            weak_sorted = sorted(weak, key=lambda x: x[1])
            weakest = weak_sorted[0]
            weak_name = ATTR_NAMES[weakest[0]]
            if weakest[1] < 0.35:
                parts.append(f"Weak {weak_name} hurts the image.")
            else:
                parts.append(f"Check {weak_name} in the original.")

        # Aesthetic vs technical gap insight
        aes_avg = (
            attributes.composition
            + attributes.subject_strength
            + attributes.visual_appeal
        ) / 3
        tech_avg = (
            attributes.sharpness + attributes.exposure_balance + attributes.noise_level
        ) / 3

        if tech_avg - aes_avg > 0.15:
            parts.append("Technical quality scores higher than the visual impact.")
        elif aes_avg - tech_avg > 0.15:
            parts.append("The visual impact scores higher than the technical quality.")

        return " ".join(parts)
