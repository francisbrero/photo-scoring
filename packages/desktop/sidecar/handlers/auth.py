"""Account operations for the optional hosted photo service."""

import os
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .preferences import load_settings, update_settings

router = APIRouter()
CLOUD_API_URL = os.environ.get(
    "PHOTO_SCORE_API_URL", "https://photo-score-api.onrender.com"
).rstrip("/")


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthStatus(BaseModel):
    authenticated: bool
    user_email: str | None = None
    credits: int | None = None


class AuthResponse(BaseModel):
    authenticated: bool
    user_email: str
    credits: int
    message: str


def get_auth_token() -> str | None:
    return load_settings().get("auth_token")


async def _profile(client: httpx.AsyncClient, token: str) -> dict:
    response = await client.get(
        f"{CLOUD_API_URL}/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()
    return {
        "email": data["email"],
        "credits": data["credit_balance"],
        "user_id": data["id"],
    }


@router.get("/status", response_model=AuthStatus)
async def get_auth_status():
    token = get_auth_token()
    if not token:
        return AuthStatus(authenticated=False)
    try:
        async with httpx.AsyncClient() as client:
            info = await _profile(client, token)
    except httpx.HTTPError as error:
        if isinstance(error, httpx.HTTPStatusError) and error.response.status_code in (
            401,
            403,
        ):
            if token == get_auth_token():
                update_settings(auth_token=None, user_info=None)
            return AuthStatus(authenticated=False)
        # A temporary outage should leave saved credentials intact.
        info = load_settings().get("user_info")
        if not info:
            return AuthStatus(authenticated=False)
    return AuthStatus(
        authenticated=True, user_email=info.get("email"), credits=info.get("credits")
    )


async def _authenticate(
    request: LoginRequest, action: Literal["login", "signup"]
) -> AuthResponse:
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{CLOUD_API_URL}/api/auth/{action}",
                json=request.model_dump(),
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            if (
                action == "signup"
                and data.get("detail")
                and not data.get("access_token")
            ):
                return AuthResponse(
                    authenticated=False,
                    user_email=request.email,
                    credits=0,
                    message="Check your email to confirm the account, then log in.",
                )
            token = data["access_token"]
            profile = await _profile(client, token)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        detail = "Unable to access the account"
        if status in (400, 401, 422):
            try:
                reason = exc.response.json().get("detail")
                if isinstance(reason, str):
                    detail = reason
            except ValueError:
                pass
        raise HTTPException(status, detail) from exc
    except (httpx.RequestError, KeyError, ValueError) as exc:
        raise HTTPException(503, "Account service unavailable") from exc
    update_settings(auth_token=token, user_info=profile)
    return AuthResponse(
        authenticated=True,
        user_email=profile["email"],
        credits=profile["credits"],
        message="Logged in." if action == "login" else "Account created.",
    )


@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest):
    return await _authenticate(request, "login")


@router.post("/signup", response_model=AuthResponse)
async def signup(request: LoginRequest):
    return await _authenticate(request, "signup")


@router.post("/logout")
async def logout():
    token = get_auth_token()
    update_settings(
        auth_token=None,
        user_info=None,
        sync_cursor_since=None,
        sync_cursor_after_id=None,
    )
    if token:
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{CLOUD_API_URL}/api/auth/logout",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=5,
                )
                response.raise_for_status()
        except httpx.HTTPError:
            return {
                "status": "local",
                "message": "Logged out on this device. Could not confirm server logout.",
            }
    return {"status": "ok", "message": "Logged out successfully"}


@router.get("/credits")
async def get_credits():
    """Retained for older renderer versions."""
    token = get_auth_token()
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        async with httpx.AsyncClient() as client:
            info = await _profile(client, token)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            exc.response.status_code, "Could not verify account balance"
        ) from exc
    except httpx.RequestError as exc:
        info = load_settings().get("user_info")
        if not info:
            raise HTTPException(503, "Account service unavailable") from exc
        return {"credits": info["credits"], "cached": True}
    if token == get_auth_token():
        update_settings(user_info=info)
    return {"credits": info["credits"]}
