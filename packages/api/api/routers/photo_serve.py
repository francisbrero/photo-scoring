"""Authenticated redirects for legacy photo URLs."""

import asyncio

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import RedirectResponse

from ..dependencies import CurrentUser, SupabaseClient

router = APIRouter()


async def redirect_photo(supabase: SupabaseClient, path: str) -> RedirectResponse:
    """Sign an authorized storage path for one hour."""
    try:
        bucket = supabase.storage.from_("photos")
        result = await asyncio.to_thread(bucket.create_signed_url, path, expires_in=3600)
        url = result["signedURL"]
    except Exception as exc:
        raise HTTPException(502, "Could not open this photo from storage.") from exc
    return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)


@router.get("/{path:path}")
async def serve_photo(path: str, user: CurrentUser, supabase: SupabaseClient) -> RedirectResponse:
    lookup = (
        supabase.table("scored_photos").select("id").eq("storage_path", path).eq("user_id", user.id)
    )
    if not (await asyncio.to_thread(lookup.execute)).data:
        raise HTTPException(404, "Photo not found or access denied")
    return await redirect_photo(supabase, path)
