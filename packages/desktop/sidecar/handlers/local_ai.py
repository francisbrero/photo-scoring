"""Install the optional Qwen runtime and keep one offline reviewer warm."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.local.model_manager import (
    LOCAL_MODEL_REVISION,
    WEIGHTS_SIZE,
    ModelManager,
)
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.schemas import PhotoReview
from photo_score.storage.models import NormalizedAttributes

router = APIRouter()
HERE = Path(__file__).resolve().parents[1]
FROZEN = getattr(sys, "frozen", False)
PROJECT = Path(sys._MEIPASS) / "local-ai" if FROZEN else HERE.parents[2]
WORKER = (PROJECT if FROZEN else HERE) / "ai_worker.py"
UV_NAME = "uv.exe" if os.name == "nt" else "uv"
IDLE_SECONDS = 180
REVIEW_TIMEOUT = 600


def _installer() -> Path:
    if FROZEN:
        return Path(sys._MEIPASS) / "bin" / UV_NAME
    binary = Path(sys.executable).parent / UV_NAME
    return binary if binary.exists() else Path(shutil.which("uv") or UV_NAME)


class Status(BaseModel):
    state: Literal["missing", "installing", "ready", "error"]
    stage: str | None = None
    device: str | None = None
    error: str | None = None
    downloaded: int
    total: int = WEIGHTS_SIZE
    can_remove: bool
    in_use: bool


class LocalAI:
    """The model directory is shared with the CLI. Only the runtime is private."""

    model_name = QwenLocalClient.model_name
    model_version = QwenLocalClient.model_version

    def __init__(self, base: Path):
        self.home = base / "local-ai"
        self.manager = ModelManager(base / "models")
        self.python = (
            self.home
            / "venv"
            / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )
        self.receipt = self.home / "installed.json"
        self._lock = threading.RLock()
        self._request = threading.Lock()
        self._cancel = threading.Event()
        self._stage: str | None = None
        self._error: str | None = None
        self._installer: subprocess.Popen | None = None
        self._worker: subprocess.Popen | None = None
        self._idle: threading.Timer | None = None

    def _identity(self) -> dict:
        return {
            "packages": hashlib.sha256((PROJECT / "uv.lock").read_bytes()).hexdigest(),
            "revision": LOCAL_MODEL_REVISION,
            "weights": (self.manager.path / "model.safetensors").stat().st_mtime_ns,
        }

    def _device(self) -> str | None:
        if not self.python.is_file() or not self.manager.is_model_available():
            return None
        try:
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
            if self._stage:
                state = "installing"
            elif device:
                state = "ready"
            else:
                state = "error" if self._error else "missing"
            return Status(
                state=state,
                stage=self._stage,
                device=device,
                error=self._error,
                downloaded=min(self._bytes(), WEIGHTS_SIZE),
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
        return [self.python, "-I", "-B", "-u", WORKER, option]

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
                    "local",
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
                "model": "download Qwen",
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
            if self._stage or self._device():
                return self.status()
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
                    409, "Could not remove Local AI. Close other reviews and retry."
                ) from exc
            self._error = None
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

    def close(self) -> None:
        with self._lock:
            self.cancel()
            self._stop_worker()

    def _review(self, path: Path) -> PhotoReview:
        with self._lock:
            if self._stage or not self._device():
                raise ModelNotAvailableError(
                    "Set up Local AI before scoring new photos."
                )
            if self._idle:
                self._idle.cancel()
                self._idle = None
            if not self._worker or self._worker.poll() is not None:
                self._stop_worker()
                self._worker = self._spawn(
                    self._python_command("--serve"), offline=True
                )
            process = self._worker
        # A failed model must not hold up the whole folder indefinitely.
        watchdog = threading.Timer(REVIEW_TIMEOUT, process.kill)
        watchdog.daemon = True
        watchdog.start()
        try:
            process.stdin.write(json.dumps(str(path.resolve())) + "\n")
            process.stdin.flush()
            message = json.loads(process.stdout.readline())
            if message.get("invalid"):
                raise InvalidReview("Unable to read or review this photo.")
            if "error" in message:
                raise LocalInferenceError(message["error"])
            return PhotoReview.model_validate(message["review"])
        finally:
            watchdog.cancel()
            with self._lock:
                self._idle = threading.Timer(IDLE_SECONDS, self._release_if_idle)
                self._idle.daemon = True
                self._idle.start()

    def analyze_photo(
        self, image_id: str, image_path: Path, model_version: str
    ) -> tuple[NormalizedAttributes, PhotoReview]:
        with self._request:
            try:
                review = self._review(image_path)
            except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
                with self._lock:
                    self._stop_worker()
                raise LocalInferenceError(
                    "Local AI stopped. Free some memory and retry."
                ) from exc
            return review.attributes(image_id, self.model_name, model_version), review


local_ai = LocalAI(Path.home() / ".photo_score")


@router.get("")
def get_status() -> Status:
    return local_ai.status()


@router.post("/install")
def install() -> Status:
    return local_ai.install()


@router.post("/cancel")
def cancel() -> Status:
    return local_ai.cancel()


@router.delete("")
def remove(confirm: bool = False) -> Status:
    if not confirm:
        raise HTTPException(400, "Confirm removal of the shared Qwen download.")
    return local_ai.remove()
