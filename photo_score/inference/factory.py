"""Factory for creating inference clients."""

from photo_score.inference.base import InferenceClient
from photo_score.inference.errors import (
    CloudInferenceError,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.models import CLI_REVISION, DEFAULT_VISION_MODEL


def create_inference_client(
    backend: str = "cloud",
    model_name: str = DEFAULT_VISION_MODEL,
    model_version: str = CLI_REVISION,
    api_key: str | None = None,
) -> InferenceClient:
    """Create an inference client for the specified backend.

    Args:
        backend: "quick", "cloud", "local", or "auto".
        model_name: Model identifier (used for cloud backend).
        model_version: Version string.
        api_key: API key (used for cloud backend).

    Returns:
        An InferenceClient instance.
    """
    if backend == "quick":
        from photo_score.inference.quick import QuickClient

        return QuickClient()
    if backend == "cloud":
        from photo_score.inference.client import OpenRouterClient

        return OpenRouterClient(
            api_key=api_key,
            model_name=model_name,
            model_version=model_version,
        )
    elif backend == "local":
        return _create_local_client()
    elif backend == "auto":
        return _create_auto_client(
            model_name=model_name,
            model_version=model_version,
            api_key=api_key,
        )
    else:
        raise ValueError(
            f"Unknown backend: {backend!r}. Use 'quick', 'cloud', 'local', or 'auto'."
        )


def _create_local_client() -> InferenceClient:
    """Create a local inference client, checking all prerequisites."""
    from photo_score.inference.local.hardware import detect_capabilities
    from photo_score.inference.local.model_manager import ModelManager
    from photo_score.inference.local.qwen_client import QwenLocalClient

    caps = detect_capabilities()
    if not caps.can_run_local:
        raise LocalInferenceError(
            "Local AI requires the optional packages. Use uv run --extra local photo-score."
        )

    manager = ModelManager()
    model_path = manager.get_model_path()
    if model_path is None:
        raise ModelNotAvailableError(
            "Local model unavailable. Run uv run --extra local photo-score models download"
        )
    return QwenLocalClient(
        model_path=model_path,
        device=caps.device,
        quantize=(caps.device == "cuda"),
    )


def _create_auto_client(
    model_name: str,
    model_version: str,
    api_key: str | None,
) -> InferenceClient:
    """Try local first, fall back to cloud."""
    try:
        return _create_local_client()
    except (LocalInferenceError, ImportError):
        pass

    # Fall back to cloud
    try:
        from photo_score.inference.client import OpenRouterClient

        return OpenRouterClient(
            api_key=api_key,
            model_name=model_name,
            model_version=model_version,
        )
    except CloudInferenceError:
        raise CloudInferenceError(
            "No inference backend available.\n"
            "Either install local extras (`uv pip install 'photo-score[local]'`) "
            "or set OPENROUTER_API_KEY for cloud inference."
        )
