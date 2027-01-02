"""One isolated API, worker and database per OAuth subject."""

from urllib.parse import urlsplit

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db.session import AsyncSessionLocal


async def db_ready():
    try:
        async with AsyncSessionLocal() as db:
            revision = await db.scalar(text("SELECT version_num FROM alembic_version"))
            await db.execute(text("SELECT id FROM autofill_sessions LIMIT 0"))
            return revision == "0005_job_scrape_time"
    except (SQLAlchemyError, OSError, TimeoutError):
        return False


async def introspect(token: str):
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as client:
        res = await client.post(
            settings.OAUTH_INTROSPECTION_URL,
            auth=(settings.OAUTH_CLIENT_ID, settings.OAUTH_CLIENT_SECRET),
            data={"token": token, "token_type_hint": "access_token"},
        )
        res.raise_for_status()
        return res.json()


async def owner_only(request: Request, call_next):
    if settings.ENVIRONMENT == "development" or request.url.path in {
        "/health",
        "/ready",
    }:
        return await call_next(request)
    if (
        request.method == "OPTIONS"
        and "access-control-request-method" in request.headers
    ):
        return await call_next(request)
    if not all(
        [
            settings.OAUTH_AUDIENCE,
            settings.OAUTH_CLIENT_ID,
            settings.OAUTH_CLIENT_SECRET,
            settings.WORKSPACE_OWNER_SUB,
            urlsplit(settings.OAUTH_INTROSPECTION_URL).scheme == "https",
        ]
    ):
        return JSONResponse({"detail": "Workspace unavailable"}, status_code=503)
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 8192:
        return JSONResponse({"detail": "Authentication required"}, status_code=401)
    try:
        identity = await introspect(token)
    except (httpx.HTTPError, ValueError):
        return JSONResponse({"detail": "Identity service unavailable"}, status_code=503)
    if not isinstance(identity, dict) or identity.get("active") is not True:
        return JSONResponse({"detail": "Inactive access token"}, status_code=401)
    aud = identity.get("aud")
    if isinstance(aud, str):
        aud = [aud]
    if (
        not isinstance(aud, list)
        or settings.OAUTH_AUDIENCE not in aud
        or identity.get("sub") != settings.WORKSPACE_OWNER_SUB
    ):
        return JSONResponse({"detail": "Workspace access denied"}, status_code=403)
    return await call_next(request)
