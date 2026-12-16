"""Regression tests for the hosted review and identity boundaries."""

import json
from io import BytesIO
from unittest.mock import patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from PIL import Image

from api.config import get_settings
from api.dependencies import get_current_user
from api.services.openrouter import InferenceError, OpenRouterService


def photo(color: str) -> bytes:
    stream = BytesIO()
    Image.new("RGB", (22, 24), color).save(stream, "PNG")
    return stream.getvalue()


async def test_single_review_is_validated_and_reused(client):
    service = OpenRouterService()
    image = photo("red")
    data = {
        "attributes": {
            "composition": 0.75,
            "subject_strength": 0.6,
            "visual_appeal": 0.9,
            "sharpness": 0.8,
            "exposure_balance": 0.7,
            "noise_level": 1,
        },
        "metadata": {"description": "Red"},
        "features": {"scene_type": "abstract"},
        "critique": {"summary": "Strong color."},
    }

    def respond(*args, **kwargs):
        assert kwargs["json"]["model"] == "google/gemini-3.1-flash-lite"
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(data)}}]})

    with patch.object(httpx.Client, "post", side_effect=respond) as post:
        attrs = await service.analyze_image(image, "test")
        features = await service.extract_features(image)
        assert attrs["composition"] == 0.75
        assert attrs["model_version"] == "cloud-v2"
        assert features["scene_type"] == "abstract"
        assert (await service.analyze_image_metadata(image, "test"))["description"] == "Red"
        assert (await service.generate_critique(image, features, attrs, 75))["summary"]
        assert post.call_count == 1
        data["attributes"]["sharpness"] = 20
        with pytest.raises(InferenceError):
            await service.analyze_image(photo("green"), "test")
        assert post.call_count == 2


async def test_verify_identity(client, auth_token):
    settings = get_settings()
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=auth_token)
    assert (await get_current_user(creds, settings)).id == "test-user-id-123"
    with patch("api.dependencies.jwt.get_unverified_header", return_value={"alg": "ES256"}):
        with patch.object(httpx.AsyncClient, "get", return_value=httpx.Response(401)):
            with pytest.raises(HTTPException) as exc:
                await get_current_user(creds, settings)
            assert exc.value.status_code == 401
        result = httpx.Response(
            200,
            json={"aud": "authenticated", "id": "verified-id"},
            request=httpx.Request("GET", "https://test.supabase.co/auth/v1/user"),
        )
        with patch.object(httpx.AsyncClient, "get", return_value=result):
            assert (await get_current_user(creds, settings)).id == "verified-id"


@pytest.mark.parametrize("expiration", [None, 1])
async def test_legacy_token_requires_valid_expiry(client, expiration):
    from jose import jwt

    settings = get_settings()
    claims = {"sub": "test-user-id-123", "aud": "authenticated"}
    if expiration is not None:
        claims["exp"] = expiration
    token = jwt.encode(claims, settings.supabase_jwt_secret, algorithm="HS256")
    with pytest.raises(HTTPException) as exc:
        await get_current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), settings
        )
    assert exc.value.status_code == 401


async def test_contact_sheet_rejects_empty_response_and_maps_real_labels(client):
    from api.services.triage import TriageService

    service = TriageService(None)
    try:
        with patch.object(service, "_query_model", return_value=set()):
            with pytest.raises(RuntimeError, match="No matching grid coordinates"):
                await service.analyze_grid_from_base64("YQ==", "coarse", "quality", "10%")
        with patch.object(service, "_query_model", return_value={"B1", "A10"}):
            result = await service.analyze_grid_from_base64("YQ==", "coarse", "quality", "10%")
            assert result == [(0, 9), (1, 0)]
    finally:
        service.close()
