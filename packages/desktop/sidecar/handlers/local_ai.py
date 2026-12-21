"""Install optional local models in separate runtimes and reuse offline workers."""

import errno
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.local import qwen_vision as qwen_vision_model
from photo_score.inference.local import scene_models as scene_model
from photo_score.inference.local import scene_stages
from photo_score.inference.local import siglip as siglip_model
from photo_score.inference.local.artifacts import CheckpointManager
from photo_score.inference.local.curator import Assessment, CuratorManager
from photo_score.inference.local.model_manager import (
    LOCAL_MODEL_REVISION,
    WEIGHTS_SIZE,
    ModelManager,
)
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.schemas import PhotoReview
from photo_score.storage.models import NormalizedAttributes

HERE = Path(__file__).resolve().parents[1]
FROZEN = getattr(sys, "frozen", False)
PROJECT = Path(sys._MEIPASS) / "local-ai" if FROZEN else HERE.parents[2]
WORKER = (PROJECT if FROZEN else HERE) / "ai_worker.py"
UV_NAME = "uv.exe" if os.name == "nt" else "uv"
IDLE_SECONDS = 180
REVIEW_TIMEOUT = 600
MLX_MODELS = {
    "siglip": ("SigLIP", siglip_model.SiglipManager),
    "qwen-vision": ("Qwen Vision", qwen_vision_model.QwenVisionManager),
    "scene-models": ("Scene models", scene_model.SceneModelsManager),
}

# 0.5 adds an independent ONNX runtime. The entire Qwen environment (including
# its wheel hashes) is unchanged. Existing 0.4 installs must still work offline.
LOCK_04 = "784e4b855f823c286efa624e8ddf772da620c943c71b19a0d2e80b4658eff94a"
LOCK_05 = "a2d3db3b596d37589b805303c3f3ff1573d47b7c5473de7dc346761ed9d1ee75"


# 0.6 adds an independent MLX extra. No other runtime dependencies changed.
LOCK_06 = "e4cdc51956d1dd4b2e12b0c3d5560230d6693cd8592766ea0696e62f082b577f"
# NumPy moved from the optional groups to core in 0.6.2. The packages and
# wheels of all three inference environments are identical to 0.6.1.
LOCK_062 = "ac31002b2b9bdd446abf006d94e5a488d7e448824bdf99758a372bf782069aaa"


def _installer() -> Path:
    if FROZEN:
        return Path(sys._MEIPASS) / "bin" / UV_NAME
    binary = Path(sys.executable).parent / UV_NAME
    return binary if binary.exists() else Path(shutil.which("uv") or UV_NAME)


def _unsupported_reason(model: str) -> str | None:
    """Check the frozen CPython 3.11 wheels before starting a new setup."""
    if model in MLX_MODELS and not siglip_model.supported():
        name, _ = MLX_MODELS[model]
        verb = "require" if model == "scene-models" else "requires"
        return f"{name} {verb} native Apple silicon and macOS 15 or later."
    if platform.system() != "Darwin":
        return None
    intel = platform.machine() == "x86_64"
    # torch and torchvision have no Intel Mac wheels in the lock.
    if intel and model == "local":
        return "Qwen requires native Apple silicon and macOS 14 or later."
    # Curator pins ONNX Runtime 1.23.2 on Intel and 1.32.0 on Apple silicon.
    # Qwen also needs the macOS 14 bitsandbytes wheel on Apple silicon.
    minimum = 13 if intel else 14
    major = platform.mac_ver()[0].partition(".")[0]
    if major.isdigit() and int(major) < minimum:
        name = "Curator" if model == "curator" else "Qwen"
        return f"{name} requires macOS {minimum} or later on this Mac."
    return None


def _broken_interpreter(exc: OSError) -> bool:
    """Only definite exec failures warrant rebuilding the private runtime."""
    invalid = {"ENOEXEC", "ELOOP", "EBADARCH", "EBADEXEC", "EBADMACHO"}
    return (
        isinstance(exc, (PermissionError, FileNotFoundError, NotADirectoryError))
        or errno.errorcode.get(exc.errno) in invalid
        # Windows reports bad executable format or a mismatched architecture.
        or getattr(exc, "winerror", None) in (193, 216)
    )


class Status(BaseModel):
    state: Literal["missing", "installing", "ready", "error"]
    stage: str | None = None
    device: str | None = None
    error: str | None = None
    unsupported_reason: str | None = None
    repair_required: bool = False
    downloaded: int
    total: int = WEIGHTS_SIZE
    can_remove: bool
    in_use: bool


class _Worker:
    """The model directory is shared with the CLI. Only the runtime is private."""

    def __init__(self, base: Path, *, model: str = "local"):
        self.model = model
        # All MLX models use the same locked packages in independent environments.
        self.extra = "siglip" if model in MLX_MODELS else model
        self.label, manager = {
            "local": ("Local AI", ModelManager),
            "curator": ("Curator", CuratorManager),
            **MLX_MODELS,
        }[model]
        self.home = base / ("local-ai" if model == "local" else model)
        self.manager = manager(base / "models")
        self.total = (
            sum(item.size for item in self.manager.artifacts)
            if isinstance(self.manager, CheckpointManager)
            else WEIGHTS_SIZE
        )
        self.python = (
            self.home
            / "venv"
            / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )
        self.receipt = self.home / "installed.json"
        self.broken_receipt = self.home / "broken.json"
        self._repair = False
        self._lock = threading.RLock()
        self._request = threading.Lock()
        self._cancel = threading.Event()
        self._stage: str | None = None
        self._error: str | None = None
        self._installer: subprocess.Popen | None = None
        self._worker: subprocess.Popen | None = None
        self._idle: threading.Timer | None = None

    def _identity(self) -> dict:
        packages = hashlib.sha256((PROJECT / "uv.lock").read_bytes()).hexdigest()
        if packages == LOCK_062:
            packages = LOCK_06
        if self.extra != "siglip" and packages == LOCK_06:
            packages = LOCK_05
        if isinstance(self.manager, CheckpointManager):
            return {
                "packages": packages,
                "revision": self.manager.revision,
                "weights": [
                    (self.manager.path / item.filename).stat().st_mtime_ns
                    for item in self.manager.artifacts
                ],
            }
        return {
            "packages": LOCK_04 if packages == LOCK_05 else packages,
            "revision": LOCAL_MODEL_REVISION,
            "weights": (self.manager.path / "model.safetensors").stat().st_mtime_ns,
        }

    def _device(self) -> str | None:
        try:
            self._repair = self._repair or self.broken_receipt.is_file()
            if (
                self._repair
                or not self.python.is_file()
                or not self.manager.is_model_available()
            ):
                return None
            receipt = json.loads(self.receipt.read_text())
            if receipt["identity"] == self._identity():
                return receipt["device"]
        except (OSError, KeyError, TypeError, ValueError):
            pass
        return None

    def _bytes(self) -> int:
        # Hub downloads retain their .incomplete file between attempts.
        model = self.manager.path
        try:
            if isinstance(self.manager, CheckpointManager):
                return self.manager.downloaded()
            weights = model / "model.safetensors"
            if weights.is_file():
                return weights.stat().st_size
            partial = model / ".cache" / "huggingface" / "download"
            return max(
                (f.stat().st_size for f in partial.glob("*.incomplete")), default=0
            )
        except OSError:
            return 0

    def status(self) -> Status:
        with self._lock:
            device = self._device()
            unsupported = None
            if self._stage:
                state = "installing"
            elif device:
                state = "ready"
            else:
                unsupported = _unsupported_reason(self.model)
                # Missing models can still use complete sets of saved reviews.
                state = "error" if self._error and not unsupported else "missing"
            return Status(
                state=state,
                stage=self._stage,
                device=device,
                error=self._error,
                unsupported_reason=unsupported,
                repair_required=self._repair,
                downloaded=min(self._bytes(), self.total),
                total=self.total,
                can_remove=self.home.exists() or self.manager.path.exists(),
                in_use=self._request.locked(),
            )

    def _environment(self, offline: bool) -> dict[str, str]:
        # A frozen sidecar carries loader paths and the account may have tokens.
        # Neither belongs in a standalone Python or package installer process.
        keep = (
            "PATH",
            "HOME",
            "USERPROFILE",
            "SYSTEMROOT",
            "APPDATA",
            "LOCALAPPDATA",
            "LANG",
            "TMP",
            "TEMP",
            "TMPDIR",
        )
        return {
            **{name: os.environ[name] for name in keep if name in os.environ},
            "UV_CACHE_DIR": str(self.home / "cache"),
            "UV_PROJECT_ENVIRONMENT": str(self.home / "venv"),
            "UV_PYTHON_INSTALL_DIR": str(self.home / "python"),
            "HF_HOME": str(self.home / "hub"),
            "HF_HUB_DISABLE_XET": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
            "HF_HUB_DOWNLOAD_TIMEOUT": "180",
            "HF_HUB_OFFLINE": "1" if offline else "0",
            "TOKENIZERS_PARALLELISM": "false",
        }

    def _spawn(self, args: list, offline: bool) -> subprocess.Popen:
        return subprocess.Popen(
            args,
            cwd=self.home,
            env=self._environment(offline),
            stdin=subprocess.PIPE if offline else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def _python_command(self, option: str) -> list:
        args = [self.python, "-I", "-B", "-u", WORKER, option]
        if self.model != "local":
            args.append(self.model)
        return args

    def _setup_step(self, stage: str, args: list) -> None:
        with self._lock:
            if self._cancel.is_set():
                return
            self._stage = stage
            process = self._installer = self._spawn(args, offline=False)
        device = None
        with process:
            for line in process.stdout:
                if stage != "model":
                    continue
                message = json.loads(line)
                if "error" in message:
                    raise LocalInferenceError(message["error"])
                if message.get("stage") == "checking":
                    with self._lock:
                        if not self._cancel.is_set():
                            self._stage = "checking"
                device = message.get("device")
        if process.returncode:
            raise OSError("Installer stopped")
        if stage == "model" and not self._cancel.is_set():
            if device not in ("cpu", "cuda", "mps"):
                raise OSError("No compatible device detected")
            temp = self.receipt.with_suffix(".tmp")
            temp.write_text(
                json.dumps({"identity": self._identity(), "device": device})
            )
            temp.replace(self.receipt)

    def _install(self) -> None:
        error = None
        try:
            self.home.mkdir(parents=True, exist_ok=True)
            if self._repair and not self._cancel.is_set():
                # A normal sync can retain a broken interpreter. Rebuild only
                # the private runtime on explicit setup, keeping shared weights.
                for folder in (self.home / "venv", self.home / "python"):
                    if folder.exists():
                        shutil.rmtree(folder)
                self.receipt.unlink(missing_ok=True)
                self.broken_receipt.unlink(missing_ok=True)
                with self._lock:
                    self._repair = False
            self._setup_step(
                "runtime",
                [
                    _installer(),
                    "sync",
                    "--project",
                    PROJECT,
                    "--managed-python",
                    "--python",
                    "3.11",
                    "--no-config",
                    "--no-build",
                    "--frozen",
                    "--extra",
                    self.extra,
                    "--no-install-project",
                    "--no-default-groups",
                ],
            )
            self._setup_step("model", self._python_command("--install"))
        except LocalInferenceError as exc:
            error = str(exc)
        except (OSError, ValueError, subprocess.SubprocessError):
            what = {
                "runtime": "install the AI libraries",
                "model": f"download {self.label}",
                "checking": "verify the model and libraries",
            }.get(self._stage, "finish setup")
            error = f"Could not {what}. Check connectivity and free space, then retry."
        finally:
            with self._lock:
                self._error = None if self._cancel.is_set() else error
                self._installer = None
                self._stage = None

    def install(self) -> Status:
        with self._lock:
            current = self.status()
            if self._stage or current.device or current.unsupported_reason:
                return current
            if self._request.locked():
                raise HTTPException(409, "Wait for the current review to finish.")
            self._stop_worker()
            self._cancel.clear()
            self._error = None
            self._stage = "runtime"
            threading.Thread(target=self._install, daemon=True).start()
            return self.status()

    def cancel(self) -> Status:
        with self._lock:
            if self._stage:
                self._cancel.set()
                self._stage = "stopping"
                if self._installer and self._installer.poll() is None:
                    self._installer.terminate()
            return self.status()

    def remove(self) -> Status:
        with self._lock:
            if self._stage or self._request.locked():
                raise HTTPException(409, "Wait for setup or scoring to finish.")
            self._stop_worker()
            try:
                self.manager.delete_model()
                if self.home.exists():
                    shutil.rmtree(self.home)
            except OSError as exc:
                raise HTTPException(
                    409,
                    f"Could not remove {self.label}. Close other reviews and retry.",
                ) from exc
            self._error = None
            self._repair = False
            return self.status()

    def _stop_worker(self) -> None:
        if self._idle:
            self._idle.cancel()
            self._idle = None
        process, self._worker = self._worker, None
        if process:
            if process.poll() is None:
                process.kill()
            process.wait()
            process.stdin.close()
            process.stdout.close()

    def _release_if_idle(self) -> None:
        with self._lock:
            if self._idle is threading.current_thread() and not self._request.locked():
                self._stop_worker()

    def release_if_unused(self) -> None:
        """Free an idle encoder before loading the next one on the same GPU."""
        with self._lock:
            if self._worker and not self._stage and not self._request.locked():
                self._stop_worker()

    def close(self) -> None:
        with self._lock:
            self.cancel()
            self._stop_worker()

    def _call(self, path: Path, *, with_stages: bool = False) -> dict:
        with self._lock:
            if self._stage or not self._device():
                raise ModelNotAvailableError(
                    _unsupported_reason(self.model)
                    or f"Set up {self.label} in Settings before scoring new photos."
                )
            if self._idle:
                self._idle.cancel()
                self._idle = None
            if not self._worker or self._worker.poll() is not None:
                self._stop_worker()
                try:
                    self._worker = self._spawn(
                        self._python_command("--serve"), offline=True
                    )
                except OSError as exc:
                    if not _broken_interpreter(exc):
                        raise
                    self._repair = True
                    with suppress(OSError):
                        self.receipt.replace(self.broken_receipt)
                    raise ModelNotAvailableError(
                        f"Could not start {self.label}. Open Settings and choose "
                        f"Repair {self.label} setup."
                    ) from exc
            process = self._worker
        # A failed model must not hold up the whole folder indefinitely.
        watchdog = threading.Timer(REVIEW_TIMEOUT, process.kill)
        watchdog.daemon = True
        watchdog.start()
        try:
            filename = str(path.resolve())
            request = (
                {"path": filename, "with_stages": True} if with_stages else filename
            )
            process.stdin.write(json.dumps(request) + "\n")
            process.stdin.flush()
            message = json.loads(process.stdout.readline())
            if not isinstance(message, dict):
                raise ValueError("Invalid local worker response.")
            if message.get("invalid"):
                raise InvalidReview("Unable to read or review this photo.")
            if "error" in message:
                raise LocalInferenceError(message["error"])
            return message
        finally:
            watchdog.cancel()
            with self._lock:
                self._idle = threading.Timer(IDLE_SECONDS, self._release_if_idle)
                self._idle.daemon = True
                self._idle.start()

    @contextmanager
    def _request_slot(self):
        with self._request:
            try:
                yield
            except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
                with self._lock:
                    self._stop_worker()
                raise LocalInferenceError(
                    f"{self.label} stopped. Free some memory and retry."
                ) from exc


class LocalAI(_Worker):
    model_name = QwenLocalClient.model_name
    model_version = QwenLocalClient.model_version

    def _review(self, path: Path) -> PhotoReview:
        return PhotoReview.model_validate(self._call(path)["review"])

    def analyze_photo(
        self, image_id: str, image_path: Path, model_version: str
    ) -> tuple[NormalizedAttributes, PhotoReview]:
        with self._request_slot():
            review = self._review(image_path)
        return review.attributes(image_id, self.model_name, model_version), review


class LocalCurator(_Worker):
    def __init__(self, base: Path):
        super().__init__(base, model="curator")

    def assess(self, path: Path) -> Assessment:
        with self._request_slot():
            return Assessment.model_validate(self._call(path)["assessment"])


class _VisualWorker(_Worker):
    def _call(self, path: Path, *, with_stages: bool = False) -> dict:
        # Any earlier pass may have been fully cached, including on a retry.
        for peer in (siglip, qwen_vision, scene_models):
            if peer is not self:
                peer.release_if_unused()
        return super()._call(path, with_stages=with_stages)


class LocalSiglip(_VisualWorker):
    def __init__(self, base: Path):
        super().__init__(base, model="siglip")

    def assess(self, path: Path) -> siglip_model.Assessment:
        with self._request_slot():
            return siglip_model.Assessment.model_validate(
                self._call(path)["assessment"]
            )


class LocalQwenVision(_VisualWorker):
    def __init__(self, base: Path):
        super().__init__(base, model="qwen-vision")

    def assess(self, path: Path) -> qwen_vision_model.Assessment:
        with self._request_slot():
            return qwen_vision_model.Assessment.model_validate(
                self._call(path)["assessment"]
            )


class LocalSceneModels(_VisualWorker):
    def __init__(self, base: Path):
        super().__init__(base, model="scene-models")

    def assess(self, path: Path) -> scene_model.Assessment:
        with self._request_slot():
            return scene_model.Assessment.model_validate(self._call(path)["assessment"])

    def assess_with_stages(
        self, path: Path
    ) -> tuple[scene_model.Assessment, scene_stages.Assessment]:
        with self._request_slot():
            message = self._call(path, with_stages=True)
            return (
                scene_model.Assessment.model_validate(message["assessment"]),
                scene_stages.Assessment.model_validate(message["stages"]),
            )


siglip = LocalSiglip(Path.home() / ".photo_score")
qwen_vision = LocalQwenVision(Path.home() / ".photo_score")
scene_models = LocalSceneModels(Path.home() / ".photo_score")
local_ai = LocalAI(Path.home() / ".photo_score")
curator = LocalCurator(Path.home() / ".photo_score")


def _routes(model: str) -> APIRouter:
    routes = APIRouter()

    def engine() -> _Worker:
        return {
            "curator": curator,
            "siglip": siglip,
            "qwen-vision": qwen_vision,
            "scene-models": scene_models,
            "local": local_ai,
        }[model]

    @routes.get("")
    def get_status() -> Status:
        return engine().status()

    @routes.post("/install")
    def install() -> Status:
        return engine().install()

    @routes.post("/cancel")
    def cancel() -> Status:
        return engine().cancel()

    @routes.delete("")
    def remove(confirm: bool = False) -> Status:
        if not confirm:
            raise HTTPException(400, "Confirm removal of the shared download.")
        return engine().remove()

    return routes


router = _routes("local")
curator_router = _routes("curator")
siglip_router = _routes("siglip")
qwen_vision_router = _routes("qwen-vision")
scene_models_router = _routes("scene-models")
