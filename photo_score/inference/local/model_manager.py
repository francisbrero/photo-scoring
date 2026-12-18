"""Model download and management for local inference."""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODEL_DIR = Path.home() / ".photo_score" / "models"
LOCAL_MODEL_ID = "Qwen/Qwen3-VL-2B-Instruct"
LOCAL_MODEL_REVISION = "89644892e4d85e24eaac8bacfd4f463576704203"
WEIGHTS_SIZE = 4_255_140_312
WEIGHTS_SHA256 = "7de1838c87a5349b016c26a1c3f7d2bc400a3d485f95ef39a7059ffd734977a0"


@dataclass
class LocalModelInfo:
    """Info about a downloaded local model."""

    model_id: str
    path: Path
    size_gb: float


class ModelManager:
    """Manage local model downloads."""

    def __init__(self, model_dir: Path | None = None):
        self.model_dir = model_dir or DEFAULT_MODEL_DIR
        self.model_id = LOCAL_MODEL_ID

    @property
    def path(self) -> Path:
        """Where the current local model lives, including partial downloads."""
        return self._model_path()

    def _model_path(self, model_id: str | None = None) -> Path:
        """Get the expected path for a model."""
        mid = model_id or self.model_id
        safe_name = mid.replace("/", "--")
        if safe_name in {".", ".."} or Path(safe_name).name != safe_name:
            raise ValueError("Invalid model ID")
        return self.model_dir / safe_name

    def is_model_available(self, model_id: str | None = None) -> bool:
        """A cancelled snapshot can have config files but no weights."""
        path = self._model_path(model_id)
        required = {
            "config.json",
            "tokenizer_config.json",
            "tokenizer.json",
            "preprocessor_config.json",
        }
        index = path / "model.safetensors.index.json"
        try:
            if path == self._model_path(LOCAL_MODEL_ID):
                # The processor loads without the template, then fails on the first photo.
                if not any(
                    (path / name).is_file() and (path / name).stat().st_size > 0
                    for name in ("chat_template.json", "chat_template.jinja")
                ):
                    return False
            if index.is_file():
                weights = json.loads(index.read_text())["weight_map"]
                if not isinstance(weights, dict) or not weights:
                    return False
                required.update(weights.values())
            else:
                required.add("model.safetensors")
            return all(
                Path(name).name == name
                and (path / name).is_file()
                and (path / name).stat().st_size > 0
                for name in required
            )
        except (OSError, KeyError, ValueError, TypeError):
            return False

    def get_model_path(self, model_id: str | None = None) -> Path | None:
        """Get the path to a downloaded model, or None if not available."""
        path = self._model_path(model_id)
        if self.is_model_available(model_id):
            return path
        return None

    def download_model(
        self,
        model_id: str | None = None,
    ) -> Path:
        """Download a model from Hugging Face Hub.

        Returns:
            Path to the downloaded model directory.
        """
        from huggingface_hub import snapshot_download

        mid = model_id or self.model_id
        path = self._model_path(mid)
        path.parent.mkdir(parents=True, exist_ok=True)

        snapshot_download(
            repo_id=mid,
            revision=LOCAL_MODEL_REVISION if mid == LOCAL_MODEL_ID else None,
            local_dir=str(path),
            allow_patterns=["*.json", "*.jinja", "*.txt", "*.safetensors"],
            token=False,
            max_workers=3,
        )
        if not self.is_model_available(mid):
            raise OSError("Incomplete model download. Retry to resume it.")
        return path

    def list_models(self) -> list[LocalModelInfo]:
        """List all downloaded models."""
        if not self.model_dir.exists():
            return []

        models = []
        for entry in self.model_dir.iterdir():
            if entry.is_dir() and self.is_model_available(entry.name):
                # Calculate size
                total_size = sum(
                    f.stat().st_size for f in entry.rglob("*") if f.is_file()
                )
                size_gb = total_size / (1024**3)
                model_id = entry.name.replace("--", "/")
                models.append(
                    LocalModelInfo(
                        model_id=model_id,
                        path=entry,
                        size_gb=size_gb,
                    )
                )
        return models

    def delete_model(self, model_id: str | None = None) -> None:
        """Delete a downloaded model."""
        path = self._model_path(model_id)
        if path.exists():
            shutil.rmtree(path)
