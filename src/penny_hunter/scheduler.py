from __future__ import annotations

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from .config import settings

log = structlog.get_logger(__name__)

scheduler: AsyncIOScheduler = AsyncIOScheduler(timezone="UTC")


async def poll_clearance_job() -> None:
    log.info("job_start", job="poll_clearance")
    for store_id in settings.store_ids:
        log.info(
            "poll_clearance_intent",
            store_id=store_id,
            action="HomeDepotClient.search_clearance",
        )
    log.info("job_finish", job="poll_clearance", stores=len(settings.store_ids))


async def rebuild_baselines_job() -> None:
    log.info("job_start", job="rebuild_baselines")
    log.info("rebuild_baselines_intent", action="scoring.anomaly.rebuild_baselines")
    log.info("job_finish", job="rebuild_baselines")


async def poll_pennycentral_job() -> None:
    log.info("job_start", job="poll_pennycentral")
    log.info("poll_pennycentral_intent", action="pennycentral.fetch_recent")
    log.info("job_finish", job="poll_pennycentral")


def start() -> None:
    scheduler.add_job(
        poll_clearance_job,
        trigger=IntervalTrigger(hours=8),
        id="poll_clearance",
        replace_existing=True,
    )
    scheduler.add_job(
        rebuild_baselines_job,
        trigger=CronTrigger(hour=4, minute=0),
        id="rebuild_baselines",
        replace_existing=True,
    )
    scheduler.add_job(
        poll_pennycentral_job,
        trigger=IntervalTrigger(hours=1),
        id="poll_pennycentral",
        replace_existing=True,
    )
    scheduler.start()
    log.info("scheduler_started", jobs=[j.id for j in scheduler.get_jobs()])


def shutdown() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        log.info("scheduler_stopped")
