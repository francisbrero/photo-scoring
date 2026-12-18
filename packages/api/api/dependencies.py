from secrets import compare_digest
from typing import Annotated

import httpx
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from supabase import Client, create_client

from .config import Settings, get_settings

security = HTTPBearer()
BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(security)]


class AuthenticatedUser(BaseModel):
    """Authenticated user information extracted from JWT."""

    id: str
    email: str | None = None
    role: str = "authenticated"


def get_supabase_client(settings: Annotated[Settings, Depends(get_settings)]) -> Client:
    """Get Supabase client with service key for admin operations."""
    return create_client(settings.supabase_url, settings.supabase_service_key)


def require_internal_key(
    settings: Annotated[Settings, Depends(get_settings)],
    x_internal_key: Annotated[str | None, Header()] = None,
) -> None:
    """Keep worker credentials out of request URLs and access logs."""
    if not x_internal_key or not compare_digest(
        x_internal_key.encode(), settings.internal_api_key.encode()
    ):
        raise HTTPException(401, "Invalid internal API key")


async def get_current_user(
    credentials: BearerCredentials,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedUser:
    """Verify legacy shared-secret JWTs locally and asymmetric tokens via Supabase Auth."""
    token = credentials.credentials
    try:
        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm == "HS256" and settings.supabase_jwt_secret:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
                options={"require_aud": True, "require_sub": True, "require_exp": True},
            )
            user_id = payload["sub"]
        elif algorithm in ("RS256", "ES256"):
            # Never use unverified claims for a service-key database query.
            async with httpx.AsyncClient(timeout=8) as client:
                response = await client.get(
                    settings.supabase_url.rstrip("/") + "/auth/v1/user",
                    headers={
                        "apikey": settings.supabase_service_key,
                        "Authorization": f"Bearer {token}",
                    },
                )
            if response.status_code in (400, 401, 403):
                raise JWTError("Rejected token")
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or payload.get("aud") != "authenticated":
                raise JWTError("Invalid user")
            user_id = payload.get("id")
        else:
            raise JWTError("Unsupported algorithm")

        if not isinstance(user_id, str) or not user_id:
            raise JWTError("Missing subject")
        return AuthenticatedUser(
            id=user_id,
            email=payload.get("email"),
            role=payload.get("role", "authenticated"),
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Authentication unavailable") from exc
    except (JWTError, ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# Type aliases for dependency injection
SupabaseClient = Annotated[Client, Depends(get_supabase_client)]
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
