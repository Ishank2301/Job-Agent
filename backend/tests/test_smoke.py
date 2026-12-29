from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import ApplicationStatus
from app.services import agent_service


def test_health_and_route_registration():
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        paths = client.get("/openapi.json").json()["paths"]
        assert any(path.endswith("/jobs/scrape") for path in paths)


@pytest.mark.asyncio
async def test_preparation_does_not_mark_an_application_as_submitted():
    db = AsyncMock()
    application = SimpleNamespace(job_id="job", status=ApplicationStatus.SAVED)
    job = SimpleNamespace(id="job", title="Developer", company="Example")
    db.get.side_effect = [application, job]
    with (
        patch.object(agent_service.recruiter_service, "find_recruiter", AsyncMock(return_value={})),
        patch.object(agent_service.resume_service, "tailor_resume", AsyncMock()),
    ):
        result = await agent_service.run_application_pipeline(db, "a1")
    assert result["resume_tailored"]
    assert application.status == ApplicationStatus.SAVED
