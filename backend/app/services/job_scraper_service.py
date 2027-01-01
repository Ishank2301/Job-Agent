import asyncio
import hashlib
import logging
from urllib.parse import urlsplit

from jobspy import scrape_jobs
from requests.exceptions import ConnectionError as NetworkError
from requests.exceptions import HTTPError, Timeout

from app.core.config import settings
from app.schemas.job import UnifiedJob

logger = logging.getLogger(__name__)

PROVIDER_DEADLINE = 40.0

TECH_KEYWORDS = [
    "python",
    "machine learning",
    "deep learning",
    "pytorch",
    "tensorflow",
    "langchain",
    "langgraph",
    "nlp",
    "data science",
    "ml",
    "ai",
    "scikit",
    "pandas",
    "numpy",
    "sql",
    "docker",
    "git",
    "api",
    "rag",
    "llm",
    "transformers",
    "opencv",
    "flask",
    "fastapi",
    "streamlit",
    "mlflow",
]


def make_external_id(title: str, company: str, source: str, url: str) -> str:
    raw = f"{title}|{company}|{source}|{url}".lower().strip()
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def extract_skills(text: str | None) -> list[str]:
    if not text:
        return []

    lowered = text.lower()
    return [keyword for keyword in TECH_KEYWORDS if keyword in lowered]


def clean(value) -> str:
    if value is None:
        return ""

    text_value = str(value).strip()

    if text_value.lower() in {"nan", "none", "nat"}:
        return ""

    return text_value


def map_row_to_unified_job(row: dict) -> UnifiedJob | None:
    title = clean(row.get("title"))
    company = clean(row.get("company"))
    source = clean(row.get("site"))
    url = clean(row.get("job_url"))

    parsed = urlsplit(url)
    if (
        not title
        or not company
        or not source
        or parsed.scheme not in {"http", "https"}
        or not parsed.hostname
    ):
        return None

    date_posted = row.get("date_posted")

    if clean(date_posted) and hasattr(date_posted, "isoformat"):
        posted = date_posted
    else:
        posted = None

    description = clean(row.get("description")) or None

    return UnifiedJob(
        external_id=make_external_id(title, company, source, url),
        title=title,
        company=company,
        location=clean(row.get("location")),
        url=url,
        source=source,
        description=description,
        salary=None,
        skills=extract_skills(description),
        date_posted=posted,
    )


async def scrape_jobspy_site(site: str, title: str, location: str) -> list[UnifiedJob]:
    def _blocking_scrape():
        glassdoor_location = location

        if (
            site == "glassdoor"
            and "," not in location
            and location.lower() not in {"remote", "india"}
        ):
            glassdoor_location = f"{location}, {settings.INDEED_COUNTRY}"

        return scrape_jobs(
            site_name=[site],
            search_term=title,
            location=glassdoor_location if site == "glassdoor" else location,
            results_wanted=settings.SCRAPER_RESULTS_WANTED,
            hours_old=settings.SCRAPER_HOURS_OLD,
            country_indeed=settings.INDEED_COUNTRY,
            linkedin_fetch_description=True,
            description_format="markdown",
            verbose=0,
        )

    # A deadline covers both attempts. Do not queue a second thread on timeout.
    async def fetch():
        for attempt in range(2):
            try:
                return await asyncio.to_thread(_blocking_scrape)
            except (
                NetworkError,
                Timeout,
                ConnectionError,
                TimeoutError,
                HTTPError,
            ) as exc:
                if isinstance(exc, HTTPError) and getattr(
                    exc.response, "status_code", None
                ) not in {429, 500, 502, 503, 504}:
                    raise
                if attempt:
                    raise
                await asyncio.sleep(0.2)

    df = await asyncio.wait_for(fetch(), timeout=PROVIDER_DEADLINE)
    if df is None or not hasattr(df, "empty"):
        raise ValueError("Provider returned no result frame")
    if df.empty:
        logger.info("Source %s returned an empty search", site)
        return []

    jobs: list[UnifiedJob] = []
    malformed = 0
    for row in df.to_dict(orient="records"):
        try:
            job = map_row_to_unified_job(row) if isinstance(row, dict) else None
        except (TypeError, ValueError):
            job = None
        if job:
            jobs.append(job)
        else:
            malformed += 1
    if malformed:
        logger.warning("Source %s returned %d malformed rows", site, malformed)
    if not jobs:
        raise ValueError("All provider rows were malformed")
    return jobs


async def scrape_all_jobs() -> list[UnifiedJob]:
    all_jobs: list[UnifiedJob] = []
    seen: set[str] = set()

    for title in settings.job_titles_list:
        for location in settings.job_locations_list:
            if len(all_jobs) >= settings.MAX_JOBS_PER_RUN:
                break

            for site in settings.scraper_sites_list:
                if len(all_jobs) >= settings.MAX_JOBS_PER_RUN:
                    return all_jobs
                try:
                    logger.info("Scraping %s for %s in %s", site, title, location)

                    jobs = await scrape_jobspy_site(site, title, location)

                    for job in jobs:
                        # The database enforces a case-insensitive URL. Keep
                        # the original spelling and source of the first result.
                        key = job.url.casefold()
                        if key in seen:
                            continue
                        seen.add(key)
                        all_jobs.append(job)

                        if len(all_jobs) >= settings.MAX_JOBS_PER_RUN:
                            break

                except Exception:
                    logger.exception(
                        "Source %s failed for %s in %s", site, title, location
                    )

    return all_jobs
