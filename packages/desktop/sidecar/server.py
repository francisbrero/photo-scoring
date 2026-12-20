"""FastAPI sidecar server for Photo Scoring desktop app."""

import argparse
import os
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Determine if we're running as a PyInstaller bundle
if getattr(sys, "frozen", False):
    # Running as compiled executable
    bundle_dir = Path(sys._MEIPASS)
    root_path = bundle_dir
    sys.path.insert(0, str(bundle_dir))
else:
    # Running in development
    root_path = Path(__file__).parent.parent.parent.parent
    sys.path.insert(0, str(root_path))

# Load environment variables from root .env file
from dotenv import load_dotenv

env_file = root_path / ".env"
if env_file.exists():
    load_dotenv(env_file)

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from handlers.auth import router as auth_router  # noqa: E402
from handlers.inference import router as inference_router  # noqa: E402
from handlers.local_ai import (  # noqa: E402
    curator,
    curator_router,
    local_ai,
    qwen_vision,
    qwen_vision_router,
    scene_models,
    scene_models_router,
    siglip,
    siglip_router,
)
from handlers.local_ai import router as local_ai_router  # noqa: E402
from handlers.photos import router as photos_router  # noqa: E402
from handlers.settings import load_api_key_to_env  # noqa: E402
from handlers.settings import router as settings_router  # noqa: E402
from handlers.sync import router as sync_router  # noqa: E402
from handlers.triage import router as triage_router  # noqa: E402
from photo_score.inference.local import apple  # noqa: E402
from photo_score.storage.models import PhotoChangedError  # noqa: E402

load_api_key_to_env()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        local_ai.close()
        curator.close()
        siglip.close()
        qwen_vision.close()
        scene_models.close()


app = FastAPI(
    lifespan=lifespan,
    title="Photo Scorer Sidecar",
    description="Local backend for Photo Scorer desktop app",
    version="0.1.0",
)

_token = os.getenv("PHOTO_SCORE_SIDECAR_TOKEN")


@app.exception_handler(PhotoChangedError)
async def photo_changed(request: Request, exc: PhotoChangedError):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.middleware("http")
async def require_desktop_session(request: Request, call_next):
    """Electron supplies a per-launch secret outside the renderer."""
    if _token and request.url.path != "/health" and request.method != "OPTIONS":
        supplied = request.headers.get("x-photo-score-token", "")
        if not secrets.compare_digest(supplied.encode(), _token.encode()):
            return JSONResponse({"detail": "Desktop session required"}, status_code=403)
    return await call_next(request)


# Allow CORS from Electron renderer
app.add_middleware(
    CORSMiddleware,
    allow_origins=["file://", "null", "http://localhost:5174", "http://127.0.0.1:5174"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(photos_router, prefix="/api/photos", tags=["photos"])
app.include_router(inference_router, prefix="/api/inference", tags=["inference"])
app.include_router(sync_router, prefix="/api/sync", tags=["sync"])
app.include_router(settings_router, prefix="/api/settings", tags=["settings"])
app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
app.include_router(triage_router, prefix="/api/triage", tags=["triage"])
app.include_router(local_ai_router, prefix="/api/local-ai", tags=["local-ai"])
app.include_router(siglip_router, prefix="/api/siglip", tags=["siglip"])
app.include_router(qwen_vision_router, prefix="/api/qwen-vision", tags=["qwen-vision"])
app.include_router(
    scene_models_router, prefix="/api/scene-models", tags=["scene-models"]
)
app.include_router(curator_router, prefix="/api/curator", tags=["curator"])


@app.get("/health")
async def health_check():
    """Health check endpoint for Electron to verify sidecar is running."""
    return {"status": "healthy", "version": "0.1.0", "apple_vision": apple.available()}


@app.get("/api/status")
async def get_status():
    """Get detailed status of the sidecar."""
    from photo_score.storage.cache import Cache

    cache = Cache()
    cache_stats = cache.get_stats()

    return {
        "status": "running",
        "cache": cache_stats,
    }


if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="Photo Scoring Sidecar Server")
    parser.add_argument("--port", type=int, default=9000, help="Port to run on")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host to bind to")
    args = parser.parse_args()

    # Preview URLs include private file names and stable content hashes.
    uvicorn.run(app, host=args.host, port=args.port, log_level="info", access_log=False)
