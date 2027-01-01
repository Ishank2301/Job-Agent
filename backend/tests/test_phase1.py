import asyncio
import os
import runpy
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pandas as pd
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateTable

from app.models import AutofillSession, EmailDraftStatus
from app.services import ats_service, email_service
from app.services import job_scraper_service as scraper
from app.services.autofill_engine import AutofillEngine, AutofillState
from app.workers import autofill_worker as worker


def test_scoring_bundle(tmp_path):
    root = Path(__file__).resolve().parents[2]
    runpy.run_path(str(root / "build_hosted.py"))["build"](tmp_path)
    bundled = runpy.run_path(str(tmp_path / "ats_service.py"))["score_resume"]
    complete = {
        "summary": "SQL",
        "skills": ["sql"],
        "experience_entries": [{"bullets": ["SQL"]}],
    }
    for profile, job in [
        ({}, ""),
        ({}, "Python SQL"),
        (complete, "SQL SQL"),
        ({"summary": "café"}, "café 東京 Python"),
    ]:
        assert bundled(profile, job) == ats_service.score_resume(profile, job)
    assert bundled(complete, "SQL SQL")["score"] == 95


@pytest.mark.asyncio
async def test_source_isolation(monkeypatch, caplog):
    row = {
        "title": "Engineer",
        "company": "Example",
        "site": "one",
        "job_url": "https://example.org/Job",
    }
    monkeypatch.setattr(
        scraper,
        "settings",
        SimpleNamespace(
            job_titles_list=["dev"],
            job_locations_list=["India"],
            scraper_sites_list=["failed", "one", "two"],
            MAX_JOBS_PER_RUN=10,
            INDEED_COUNTRY="India",
            SCRAPER_RESULTS_WANTED=10,
            SCRAPER_HOURS_OLD=24,
        ),
    )
    fixture = Mock(
        side_effect=[
            ValueError("provider failed"),
            ConnectionError(),
            pd.DataFrame([{}, row]),
            pd.DataFrame([dict(row, site="two", job_url=row["job_url"].lower())]),
            pd.DataFrame(),
            None,
            pd.DataFrame([{"title": "incomplete"}]),
        ]
    )
    monkeypatch.setattr(scraper, "scrape_jobs", fixture)
    jobs = await scraper.scrape_all_jobs()
    assert [(job.source, job.url) for job in jobs] == [("one", row["job_url"])]
    assert fixture.call_count == 4 and "malformed" in caplog.text
    assert await scraper.scrape_jobspy_site("one", "", "") == []
    for error in ("no result frame", "malformed"):
        with pytest.raises(ValueError, match=error):
            await scraper.scrape_jobspy_site("one", "", "")
    monkeypatch.setattr(scraper, "PROVIDER_DEADLINE", 0.01)
    monkeypatch.setattr(scraper.asyncio, "to_thread", lambda fn: asyncio.sleep(2))
    with pytest.raises(TimeoutError):
        await scraper.scrape_jobspy_site("one", "", "")


@pytest.mark.asyncio
async def test_cap_approval_and_dry_run(monkeypatch):
    db = AsyncMock()
    db.add = Mock()
    draft = SimpleNamespace(
        id="d",
        application_id=None,
        to_email="test@example.invalid",
        dry_run=True,
        status=EmailDraftStatus.DRAFT,
        subject="Test",
    )
    db.get.return_value = draft
    smtp = AsyncMock()
    monkeypatch.setattr(email_service.aiosmtplib, "send", smtp)
    monkeypatch.setattr(
        email_service, "get_runtime_setting", AsyncMock(side_effect=[False, 1, True, 1])
    )
    monkeypatch.setattr(
        email_service, "emails_sent_today", AsyncMock(side_effect=[0, 1])
    )
    with pytest.raises(ValueError, match="APPROVED"):
        await email_service.send_approved_email(db, "d")
    draft.status = EmailDraftStatus.APPROVED
    await email_service.send_approved_email(db, "d")
    assert draft.status == EmailDraftStatus.DRY_RUN
    with pytest.raises(ValueError, match="APPROVED"):
        await email_service.send_approved_email(db, "d")
    draft.status = EmailDraftStatus.APPROVED
    with pytest.raises(ValueError, match="cap"):
        await email_service.send_approved_email(db, "d")
    smtp.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.skipif(
    not os.getenv("TEST_WORKER_DATABASE_URL"), reason="requires test PostgreSQL"
)
async def test_concurrent_claim_and_restart(monkeypatch):
    schema = "worker_" + uuid.uuid4().hex
    engine = create_async_engine(
        os.environ["TEST_WORKER_DATABASE_URL"],
        connect_args={"server_settings": {"search_path": schema}},
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(worker, "AsyncSessionLocal", factory)
    run = AsyncMock()
    monkeypatch.setattr(AutofillEngine, "run", run)
    async with engine.begin() as c:
        await c.execute(text(f"CREATE SCHEMA {schema}"))
        await c.execute(
            CreateTable(AutofillSession.__table__, include_foreign_key_constraints=[])
        )
    try:
        async with factory() as db:
            db.add(
                AutofillSession(url="https://jobs.lever.co/example", provider="lever")
            )
            await db.commit()
        assert sorted(
            await asyncio.gather(
                worker.process_pending_session(), worker.process_pending_session()
            )
        ) == [False, True]
        assert not await worker.process_pending_session()
        run.assert_awaited_once()
        async with factory() as db:
            assert (await db.scalars(select(AutofillSession.status))).all() == [
                AutofillState.FILLING.value
            ]
    finally:
        async with engine.begin() as c:
            await c.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("approved", [False, True])
async def test_headless_never_submits(monkeypatch, approved):
    from app.services import autofill_engine as module

    assert module.detect_provider("https://lever.co.example.org") is None
    assert module.detect_provider("https://example.org/?greenhouse.io") is None
    session = AutofillSession(
        id="synthetic", url="https://jobs.lever.co/example", provider="lever"
    )
    page = AsyncMock()
    page.url = session.url
    context = AsyncMock()
    context.new_page.return_value = page
    browser = AsyncMock()
    browser.new_context.return_value = context
    playwright = AsyncMock()
    playwright.chromium.launch.return_value = browser
    monkeypatch.setattr(
        module,
        "async_playwright",
        lambda: SimpleNamespace(start=AsyncMock(return_value=playwright)),
    )
    monkeypatch.setattr(module.settings, "AUTOFILL_HEADLESS", True)
    engine = AutofillEngine(AsyncMock())
    for method, value in [
        ("_fill_form", None),
        ("_take_screenshot", None),
        ("_send_webhook", None),
        ("_wait_for_confirmation", approved),
    ]:
        monkeypatch.setattr(engine, method, AsyncMock(return_value=value))
    await engine.run(session)
    expected = (
        AutofillState.MANUAL_SUBMIT_BLOCKED_HEADLESS
        if approved
        else AutofillState.CONFIRMATION_TIMEOUT
    )
    assert session.status == expected.value
    assert [c[0] for c in page.method_calls] == ["goto"]
    browser.close.assert_awaited_once()
    playwright.stop.assert_awaited_once()
