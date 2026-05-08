"""Shared pytest fixtures."""
from __future__ import annotations

import os

# Set safe defaults BEFORE importing the app.
os.environ.setdefault("NEXTAUTH_SECRET", "test-secret-please-change")
os.environ.setdefault("ENV", "development")

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client():
    from app.api.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
