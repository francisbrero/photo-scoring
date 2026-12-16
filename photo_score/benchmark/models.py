"""Vision model configurations for benchmarking."""

from dataclasses import dataclass

from photo_score.models import DEFAULT_VISION_MODEL, SECOND_OPINION_MODEL


@dataclass
class ModelConfig:
    """Configuration for a vision model."""

    id: str
    name: str
    input_cost_per_m: float  # $ per million tokens
    output_cost_per_m: float  # $ per million tokens
    supports_vision: bool = True
    notes: str = ""


# Catalog snapshot. Actual billing depends on OpenRouter routing and usage.
VISION_MODELS = {
    "gemini-3.1-flash-lite": ModelConfig(
        id=DEFAULT_VISION_MODEL,
        name="Gemini 3.1 Flash Lite",
        input_cost_per_m=0.25,
        output_cost_per_m=1.50,
    ),
    "qwen3-vl-235b": ModelConfig(
        id=SECOND_OPINION_MODEL,
        name="Qwen3 VL 235B",
        input_cost_per_m=0.20,
        output_cost_per_m=0.88,
    ),
}

DEFAULT_BENCHMARK_MODELS = list(VISION_MODELS)
