import os
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import workspace
from app.db.session import get_db
from app.main import app
from app.models import Application, Job, Resume


@pytest.mark.asyncio
async def test_production_fails_closed(monkeypatch):
    monkeypatch.setattr(workspace.settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(workspace.settings, "OAUTH_CLIENT_SECRET", "")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://example.test"
    ) as client:
        assert (await client.get("/api/v1/jobs")).status_code == 503


def make_dependency(factory):
    async def session():
        async with factory() as db:
            yield db

    return session


@pytest.mark.asyncio
async def test_workspace_boundary(monkeypatch):
    if not os.environ.get("TEST_WORKSPACE_URL_A"):
        pytest.skip("Requires two disposable migrated workspaces")
    assert os.environ["TEST_WORKSPACE_URL_A"] != os.environ["TEST_WORKSPACE_URL_B"]
    for key, value in {
        "OAUTH_INTROSPECTION_URL": "https://id.example.invalid/introspect",
        "ENVIRONMENT": "production",
        "OAUTH_CLIENT_ID": "fixture",
        "OAUTH_CLIENT_SECRET": "fixture",
        "OAUTH_AUDIENCE": "agent",
    }.items():
        monkeypatch.setattr(workspace.settings, key, value)

    async def identity(token):
        return {"active": token != "expired", "sub": token, "aud": "agent"}

    monkeypatch.setattr(workspace, "introspect", identity)
    for owner, other in [("A", "B"), ("B", "A")]:
        monkeypatch.setattr(workspace.settings, "WORKSPACE_OWNER_SUB", owner)
        engine = create_async_engine(os.environ["TEST_WORKSPACE_URL_" + owner])
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        app.dependency_overrides[get_db] = make_dependency(sessions)
        monkeypatch.setattr(workspace, "AsyncSessionLocal", sessions)
        assert await workspace.db_ready()
        try:
            async with sessions() as db:
                job = Job(
                    title=owner,
                    company="Fixture",
                    source="test",
                    external_id=owner,
                    url="https://example.invalid/" + owner,
                )
                db.add(job)
                await db.flush()
                db.add(Application(id=owner, job_id=job.id))
                await db.flush()
                db.add(Resume(application_id=owner, base_resume={"label": owner}))
                await db.commit()
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="https://example.test"
            ) as client:
                for path in (
                    "/api/v1/applications",
                    "/api/v1/resumes/application/" + owner,
                ):
                    for token, code in [(owner, 200), (other, 403), ("expired", 401)]:
                        res = await client.get(
                            path, headers={"authorization": "Bearer " + token}
                        )
                        assert res.status_code == code
                        if code == 200:
                            assert owner in res.text
                assert (
                    await client.get(
                        "/api/v1/resumes/application/" + other,
                        headers={"authorization": "Bearer " + owner},
                    )
                ).json()["resume"] is None
                monkeypatch.setattr(
                    workspace,
                    "introspect",
                    AsyncMock(side_effect=httpx.ConnectTimeout("test")),
                )
                assert (
                    await client.get(
                        "/api/v1/jobs", headers={"authorization": "Bearer " + owner}
                    )
                ).status_code == 503
                monkeypatch.setattr(workspace, "introspect", identity)
        finally:
            app.dependency_overrides.pop(get_db)
            await engine.dispose()
