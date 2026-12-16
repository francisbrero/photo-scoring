"""Run in the optional Python environment, never in the frozen sidecar.

Only explicit setup may access the network. The worker receives one JSON path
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


def run_curator(installing: bool) -> None:
    manager = CuratorManager()
    if installing:
        manager.download_model()
        send(stage="checking")
    client = Curator(manager)
    client.load()
    if installing:
        send(device="cpu")
        return
    for line in sys.stdin:
        try:
            result = client.assess(Path(json.loads(line)))
            send(assessment=result.model_dump())
        except InvalidReview:
            send(invalid=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--install"]:
        install(ModelManager())
    elif sys.argv[1:] == ["--serve"]:
        serve(ModelManager())
    elif sys.argv[1:] in (["--install", "curator"], ["--serve", "curator"]):
        run_curator(sys.argv[1] == "--install")
    else:
        sys.exit("Use --install or --serve")
