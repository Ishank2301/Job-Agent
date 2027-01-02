import asyncio
import logging

from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models import AutofillSession
from app.services.autofill_engine import AutofillEngine, AutofillState
from app.workspace import db_ready

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def process_pending_session() -> bool:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AutofillSession)
            .where(AutofillSession.status == AutofillState.PENDING.value)
            .order_by(AutofillSession.created_at.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        session = result.scalar_one_or_none()

        if not session:
            return False

        # Claim under the row lock and release it before opening the browser.
        # Restarted workers only accept PENDING, never a partially filled form.
        session.status = AutofillState.FILLING.value
        session_id = session.id
        await db.commit()
        engine = AutofillEngine(db)

        try:
            logger.info("Processing autofill session %s", session.id)
            await engine.run(session)
            await db.commit()
        except Exception:
            logger.exception("Autofill worker failed for session %s", session_id)
            await db.rollback()
            session = await db.get(AutofillSession, session_id, with_for_update=True)
            if session is None or session.status != AutofillState.FILLING.value:
                return True

            session.status = AutofillState.FAILED.value
            await db.commit()

        return True


async def main() -> None:
    logger.info("Autofill worker started.")

    while True:
        if not await db_ready():
            await asyncio.sleep(5)
            continue
        processed = await process_pending_session()

        if not processed:
            await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
