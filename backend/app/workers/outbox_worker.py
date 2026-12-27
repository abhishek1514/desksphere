import asyncio
import logging

from sqlalchemy import select

from app.core.database import async_session_maker
from app.models.entities import OutboxEvent

logger = logging.getLogger("desksphere.outbox")


async def process_pending_outbox_events(batch_size: int = 20) -> int:
    processed_count = 0
    async with async_session_maker() as db:
        result = await db.execute(
            select(OutboxEvent)
            .where(OutboxEvent.processed.is_(False))
            .order_by(OutboxEvent.created_at.asc())
            .limit(batch_size)
        )
        events = result.scalars().all()

        for event in events:
            event.attempts += 1
            try:
                logger.info(
                    "Processing outbox event %s | type=%s | tenant=%s | payload=%s",
                    event.id,
                    event.event_type,
                    event.tenant_id,
                    event.payload,
                )
                event.processed = True
                processed_count += 1
            except Exception:
                logger.exception(
                    "Failed to process outbox event %s (attempt %s)",
                    event.id,
                    event.attempts,
                )

        if events:
            await db.commit()

    return processed_count


async def run_outbox_worker(poll_interval: float = 5.0):
    logger.info("Outbox background worker started (interval=%ss)", poll_interval)
    try:
        while True:
            try:
                await process_pending_outbox_events()
            except Exception:
                logger.exception("Outbox worker poll error")
            await asyncio.sleep(poll_interval)
    except asyncio.CancelledError:
        logger.info("Outbox background worker stopped")
        raise
