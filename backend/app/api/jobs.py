from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import Job
from app.schemas.job import JobRead
from app.services.job_scraper_service import scrape_all_jobs

database_session = Depends(get_db)

router = APIRouter(prefix="/jobs", tags=["jobs"])


async def persist_scraped_jobs() -> None:
    from app.db.session import AsyncSessionLocal

    jobs = await scrape_all_jobs()

    if not jobs:
        return

    # Both the external ID and the case-insensitive URL are unique in Postgres.
    # A single insert handles duplicates within a batch and concurrent scrapes.
    rows = [job.model_dump() for job in jobs]
    async with AsyncSessionLocal() as db:
        await db.execute(insert(Job).values(rows).on_conflict_do_nothing())
        await db.commit()


@router.post("/scrape", status_code=202)
async def trigger_scrape(background_tasks: BackgroundTasks):
    background_tasks.add_task(persist_scraped_jobs)
    return {"status": "scrape_queued"}


@router.get("", response_model=list[JobRead])
async def list_jobs(db: AsyncSession = database_session):
    result = await db.execute(select(Job).order_by(Job.scraped_at.desc()).limit(200))
    return result.scalars().all()
