"""Run in the optional Python environment, never in the frozen sidecar.

Only explicit setup may access the network. The worker receives one JSON request
per line over a private pipe. Photo content and scores never need a web server.
"""

import hashlib
import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here if (here / "photo_score").is_dir() else here.parents[2]))

from photo_score.inference.errors import InvalidReview, LocalInferenceError  # noqa: E402
from photo_score.inference.local.curator import Curator, CuratorManager  # noqa: E402
from photo_score.inference.local.hardware import detect_capabilities  # noqa: E402
from photo_score.inference.local.model_manager import (  # noqa: E402
    WEIGHTS_SHA256,
    ModelManager,
)
from photo_score.inference.local.qwen_client import QwenLocalClient  # noqa: E402
from photo_score.inference.local.qwen_vision import (  # noqa: E402
    QwenVision,
    QwenVisionManager,
)
from photo_score.inference.local.scene_models import (  # noqa: E402
    SceneModels,
    SceneModelsManager,
)
from photo_score.inference.local.siglip import Siglip, SiglipManager  # noqa: E402

EDITORS = {
    "curator": (CuratorManager, Curator, "cpu"),
    "siglip": (SiglipManager, Siglip, "mps"),
    "qwen-vision": (QwenVisionManager, QwenVision, "mps"),
    "scene-models": (SceneModelsManager, SceneModels, "mps"),
}


def send(**message: object) -> None:
    print(json.dumps(message), flush=True)


def install(manager: ModelManager) -> None:
    if not manager.is_model_available():
        manager.download_model()
    send(stage="checking")
    with (manager.path / "model.safetensors").open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != WEIGHTS_SHA256:
            send(
                error="The weights failed verification. Remove Local AI and download it again."
            )
            return

    # Detect missing or incompatible binary dependencies before reporting ready.
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration  # noqa: F401

    AutoProcessor.from_pretrained(manager.path, local_files_only=True)
    caps = detect_capabilities()
    if not caps.can_run_local:
        send(error="Local AI libraries failed to load. Retry setup.")
        return
    send(device=caps.device)


def serve(manager: ModelManager) -> None:
    caps = detect_capabilities()
    with QwenLocalClient(
        manager.path, device=caps.device, quantize=caps.device == "cuda"
    ) as client:
        for line in sys.stdin:
            try:
                review = client.review(Path(json.loads(line)))
                send(review=review.model_dump())
            except InvalidReview:
                send(invalid=True)
            except LocalInferenceError:
                send(
                    error="Local AI could not review this photo. Check available memory and retry."
                )


def run_editor(installing: bool, model: str) -> None:
    manager_type, client_type, device = EDITORS[model]
    manager = manager_type()
    if installing:
        manager.download_model()
        send(stage="checking")
    client = client_type(manager)
    client.load()
    if installing:
        send(device=device)
        return
    for line in sys.stdin:
        try:
            match model, json.loads(line):
                case _, str(path):
                    result = client.assess(Path(path))
                    send(assessment=result.model_dump())
                case "scene-models", {"path": str(path), "with_stages": True}:
                    result, stages = client.assess_with_stages(Path(path))
                    send(assessment=result.model_dump(), stages=stages.model_dump())
                case _:
                    send(error="Invalid local review request.")
        except InvalidReview:
            send(invalid=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install(ModelManager())
    elif sys.argv[1:] == ["--serve"]:
        serve(ModelManager())
    elif (
        len(sys.argv) == 3
        and sys.argv[1] in ("--install", "--serve")
        and sys.argv[2] in EDITORS
    ):
        run_editor(sys.argv[1] == "--install", sys.argv[2])
    else:
        sys.exit("Use --install or --serve")
