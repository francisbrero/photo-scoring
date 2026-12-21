# -*- mode: python ; coding: utf-8 -*-
"""Bundle only imported core modules and the scoring defaults used by Electron."""

from pathlib import Path
import sys
from importlib.metadata import distribution

here = Path(SPECPATH)
root = here.parents[2]
uv = Path(sys.executable).parent / ("uv.exe" if sys.platform == "win32" else "uv")
uv_package = distribution("uv")
worker_files = [
    (str(here / "ai_worker.py"), "local-ai"),
    (str(root / "pyproject.toml"), "local-ai"),
    (str(root / "uv.lock"), "local-ai"),
    *[
        (str(source), str(Path("local-ai") / source.parent.relative_to(root)))
        for source in (root / "photo_score").rglob("*.py")
    ],
    *[
        (str(uv_package.locate_file(file)), "local-ai/licenses/uv")
        for file in uv_package.files if file.name.startswith("LICENSE")
    ],
]
analysis = Analysis(
    [str(here / "server.py")],
    pathex=[str(root)],
    binaries=[(str(uv), "bin")],
    datas=[
        (str(root / "configs" / "default.yaml"), "configs"),
        (str(root / "photo_score" / "triage" / "_second_pass.npz"), "photo_score/triage"),
        (str(root / "photo_score" / "triage" / "_visual.npz"), "photo_score/triage"),
        (str(root / "photo_score" / "triage" / "_opening.npz"), "photo_score/triage"),
        (str(root / "photo_score" / "triage" / "_coverage.npz"), "photo_score/triage"),
        (str(root / "photo_score" / "triage" / "_joint.npz"), "photo_score/triage"),
        *worker_files,
    ],
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "pillow_heif",
    ],
    excludes=["torch", "torchvision", "transformers", "onnxruntime", "mlx", "pytest"],
)
executable = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="sidecar",
    console=True,
)
bundle = COLLECT(executable, analysis.binaries, analysis.datas, name="bundle")
