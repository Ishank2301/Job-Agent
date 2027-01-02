# Job-Agent engineering roadmap

[Setup and current behavior](README.md) · [Live application](https://ishank-job-match.vercel.app/) · [API health](https://ishank-job-match.vercel.app/api/health)

The Vercel release scores pasted text through `hosted/main.py`. The local platform also includes Next.js, a FastAPI backend, Alembic and an autofill worker. Keep the public scoring service separate from accounts, browser actions and outbound mail.

The tasks below are proposed work. Complete each phase’s checks before expanding the release.

## Phase 1 · Immediate hardening and technical debt

Keep scoring consistent and require approval for consequential actions.

- [x] Generate `hosted/ats_service.py` from `backend/app/services/ats_service.py` at release time or replace the duplicate with a shared package. Add parity tests for empty text, repeated terms, Unicode, missing sections and the score ceiling.
- [x] Preserve explicit approval, daily caps and dry runs in the email and application state machines. Add duplicate-worker tests around `backend/app/workers/autofill_worker.py` and enforce one claim per session. A restarted or headless worker must stop before final submission.
- [x] In `backend/app/services/job_scraper_service.py`, separate a valid empty search from provider errors and malformed rows. Add provider deadlines, bounded retry for transient failures and deterministic deduplication. Keep the original source link.

**Acceptance check** — Both scorers produce the same matched and missing terms. Replaying a queued task twice creates one session, sends no email in dry run and never submits a form. A provider failure does not hide another provider’s results.

**Phase 1 verification** — Ruff and 17 backend tests passed, including two concurrent workers in a disposable PostgreSQL schema. Set TEST_WORKER_DATABASE_URL to an isolated postgresql+asyncpg URL to include that test. Chrome verified the deployed scoring endpoint and rendered the expected matched and missing terms. The tests use no external application or mail providers.

## Phase 2 · Production infrastructure and CI/CD

Gate releases on migrations, workspace isolation and worker readiness.

- [x] Split `backend/Dockerfile.backend` and `backend/Dockerfile.worker` into dependency and non-root runtime stages. In `docker-compose.yml`, replace the worker’s service-start dependency with a database-backed API readiness check after migrations. Keep interactive browser sessions on an authorized user-controlled host.
- [x] Extend `.github/workflows/ci.yml` beyond existing Ruff, pytest, frontend lint/build and container jobs. Run `node test_demo.mjs`, apply migrations to disposable PostgreSQL and exercise the hosted scoring route and two synthetic workspaces.
- [x] Before exposing accounts, enforce OAuth and per-user authorization in the API. Plan a Vercel client, a Railway API with a scoped worker and private PostgreSQL. Keep stage-specific secrets and exact origins. Roll back the API and worker together while retaining a compatible schema.

**Acceptance check** — A clean Compose launch waits for the database. Two test users cannot access each other’s saved jobs or résumés. A worker restart during migration leaves pending items intact.

**Phase 2 verification** — The two-workspace migration gate detected a missing job timestamp. Revision 0005 preserves creation times and backfills scrape times. The hosted scoring route and both synthetic workspaces passed CI. Real OAuth account provisioning remains a separate operator step.

## Phase 3 · Observability and benchmarking

Measure discovery yield, ranking quality and generation cost.

- [ ] Emit structured JSON logs with run IDs, source, elapsed time, error category, raw rows, valid rows and unique jobs. Track successful searches over attempted searches by provider. Report valid zero-result searches, timeouts, rejects and duplicates separately.
- [ ] Instrument `backend/app/services/llm_service.py` for model ID, reported input and output tokens, retries, p50 and p95 latency and cost where known. Keep résumé text, recruiter addresses and browser session values out of telemetry.
- [ ] Build a versioned, permission-cleared benchmark of job descriptions and annotated skill matches. Automate precision, recall and top-five relevance checks. Present source coverage beside ranking metrics so missing jobs cannot inflate quality.

**Acceptance check** — A controlled batch with one timeout, one empty result and one successful result reports two successful searches out of three. CI shows score changes and links regressions to the scorer or dataset version.

## Phase 4 · Advanced features

Add an ATS adapter and a reviewable discovery feedback loop.

- [ ] Extend the Greenhouse and Lever adapters in `backend/app/services/autofill_engine.py` with an Ashby field mapper. Test permitted saved forms, mark unknown fields for review and keep final submission manual.
- [ ] Collect opt-in saved, dismissed and interviewed outcomes. Show why an opportunity ranked highly, compare résumé versions and preview an overnight digest. Require owner confirmation for delivery.
- [ ] Evaluate proposed ranking changes offline against a held-out set before enabling them for one workspace. Defer billing to a separate review after tenant isolation and entitlement tests.

**Acceptance check** — An unfamiliar required field pauses autofill. A user can opt out, inspect the suggested edits and return to the previous ranking without losing saved jobs.
