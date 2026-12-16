"""Settings handlers for API key management."""

import os

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .preferences import SETTINGS_FILE, load_settings, update_settings

router = APIRouter()


def load_api_key_to_env():
    """Load API key from settings file into environment variable."""
    try:
        settings = load_settings()
    except (ValueError, OSError):
        # A damaged settings file should not prevent offline scoring.
        return
    api_key = settings.get("openrouter_api_key")
    if api_key:
        os.environ["OPENROUTER_API_KEY"] = api_key


class ApiKeyRequest(BaseModel):
    """Request to set API key."""

    api_key: str


class ApiKeyStatus(BaseModel):
    """API key status response."""

    is_set: bool
    masked_key: str | None = None


@router.get("/api-key", response_model=ApiKeyStatus)
async def get_api_key_status():
    """Check if API key is configured."""
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if api_key:
        # Mask all but last 4 characters
        masked = "••••" + api_key[-4:] if len(api_key) > 4 else "••••"
        return ApiKeyStatus(is_set=True, masked_key=masked)
    return ApiKeyStatus(is_set=False)


@router.post("/api-key")
async def set_api_key(request: ApiKeyRequest):
    """Set the OpenRouter API key."""
    if not request.api_key or len(request.api_key) < 10:
        raise HTTPException(status_code=400, detail="Invalid API key")

    update_settings(openrouter_api_key=request.api_key)
    os.environ["OPENROUTER_API_KEY"] = request.api_key
    return {"status": "ok", "message": "API key saved successfully"}


@router.delete("/api-key")
async def delete_api_key():
    """Remove the API key."""
    update_settings(openrouter_api_key=None)
    os.environ.pop("OPENROUTER_API_KEY", None)
    return {"status": "ok", "message": "API key removed"}


@router.get("/status")
async def get_settings_status():
    """Get overall settings status."""
    api_key = os.environ.get("OPENROUTER_API_KEY")
    return {
        "api_key_configured": bool(api_key),
        "settings_dir": str(SETTINGS_FILE.parent),
    }
