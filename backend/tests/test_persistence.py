from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.dialects.postgresql import dialect

from app.api import jobs
from app.schemas.job import UnifiedJob
from app.services import resume_service as resumes


@pytest.mark.asyncio
async def test_scrape_persists_and_defers_conflicts_to_unique_constraints():
    job = UnifiedJob(external_id="one", title="Engineer", company="Example",
                     location="Remote", url="https://example.org/jobs/1", source="test")
    db = AsyncMock()
    with (
        patch.object(jobs, "scrape_all_jobs", AsyncMock(return_value=[job, job])),
        patch("app.db.session.AsyncSessionLocal") as factory,
    ):
        factory.return_value.__aenter__.return_value = db
        await jobs.persist_scraped_jobs()
    db.execute.assert_awaited_once()
    statement = db.execute.await_args.args[0].compile(dialect=dialect())
    assert "INSERT INTO jobs" in str(statement)
    assert "ON CONFLICT DO NOTHING" in str(statement)
    assert job.url in statement.params.values()
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_empty_scrape_skips_database():
    with (
        patch.object(jobs, "scrape_all_jobs", AsyncMock(return_value=[])),
        patch("app.db.session.AsyncSessionLocal") as factory,
    ):
        await jobs.persist_scraped_jobs()
    factory.assert_not_called()


@pytest.mark.parametrize(("previous", "expected"), [(None, 1), (7, 8)])
@pytest.mark.asyncio
async def test_version_follows_maximum_even_after_deletion(previous, expected):
    db = AsyncMock()
    db.add = MagicMock()
    application = SimpleNamespace(job_id="job")
    job = SimpleNamespace(title="Engineer", company="Example", description="Python")
    resume = SimpleNamespace(id="r1", base_resume={"personal": {}, "skills": ["Python"]})
    db.get.side_effect = [application, job]
    db.scalar.return_value = previous
    with (
        patch.object(resumes, "get_or_create_resume_for_application", AsyncMock(return_value=resume)),
        patch.object(resumes.llm_service, "generate_llm_response", AsyncMock(return_value="{}")),
        patch.object(resumes.ats_service, "score_resume", return_value={"score": 75}),
    ):
        version = await resumes.tailor_resume(db, "a1")
    assert "FOR UPDATE" in str(db.execute.await_args.args[0])
    assert "max(" in str(db.scalar.await_args.args[0])
    assert version.version == expected
    assert version.resume_id == "r1"
    assert application.ats_score == 75
    db.add.assert_called_once_with(version)
    db.commit.assert_awaited_once()
