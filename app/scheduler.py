from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import logging

logger = logging.getLogger(__name__)

def build_scheduler(sync_fn, cron_expr: str = "0 0 * * *"):
    scheduler = BackgroundScheduler()
    parts = cron_expr.split()
    if len(parts) == 5:
        trigger = CronTrigger(
            minute=parts[0], hour=parts[1],
            day=parts[2], month=parts[3], day_of_week=parts[4],
            timezone="UTC"
        )
    else:
        trigger = CronTrigger(hour=0, minute=0, timezone="UTC")
    scheduler.add_job(sync_fn, trigger, id="daily_sync", replace_existing=True)
    scheduler.start()
    logger.info(f"Scheduler started with cron: {cron_expr}")
    return scheduler
