"""Job-search proxy with Redis caching."""
from __future__ import annotations

import hashlib

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.api.deps import CurrentUserId
from app.core.cache import cache_aside
from app.core.config import get_settings

router = APIRouter()


@router.get("")
async def search_jobs(
    user_id: CurrentUserId,  # noqa: ARG001 — auth required
    query: str = Query(..., min_length=1, max_length=200),
    page: int = Query(1, ge=1, le=20),
    num_pages: int = Query(1, ge=1, le=5),
    country: str = Query("us", min_length=2, max_length=2),
    date_posted: str = Query("all"),
):
    s = get_settings()
    if not s.rapidapi_key:
        raise HTTPException(503, "Job search not configured")

    params = {
        "query": query,
        "page": str(page),
        "num_pages": str(num_pages),
        "country": country,
        "date_posted": date_posted,
    }
    cache_key = "jobs:" + hashlib.sha256(
        "|".join(f"{k}={v}" for k, v in sorted(params.items())).encode()
    ).hexdigest()

    async def _fetch():
        url = f"https://{s.rapidapi_host}/search"
        headers = {
            "X-RapidAPI-Key": s.rapidapi_key,
            "X-RapidAPI-Host": s.rapidapi_host,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params, headers=headers)
        resp.raise_for_status()
        return resp.json()

    try:
        return await cache_aside(cache_key, ttl=s.jobs_cache_ttl_seconds, loader=_fetch)
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Upstream error: {exc}") from exc
