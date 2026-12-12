"""Week 12: the ALARM CLOCK. A separate program, started with
.\\start-scheduler.ps1 and left running (like the backend and the gateway).

Every 30 seconds it:
  1. for each account linked to Telegram on this computer (that link is how
     it can act as the account, with Row Level Security still on):
  2. finds schedules whose planned time has arrived,
  3. writes ONE run row per planned occurrence (the database refuses a
     second one), and moves the schedule's clock to the next day,
  4. does the waiting runs (automation_worker.execute).

The database is the source of truth: stop this program, start it again
tomorrow, and it carries on from the saved next_run_at. It is NOT started
inside the backend, because the backend can run several copies of itself
(--reload) and each copy would start its own clock.

Ctrl+C once: finishes the current step, hands the run back, then exits.
Ctrl+C twice: stops at once (the run's claim expires in 10 minutes and the
next start continues it).
"""
import argparse
from datetime import datetime, timezone
import json
import logging
import signal
import sys
import time

from fastapi import HTTPException

from app import automation_time as clock
from app import automation_worker as worker
from app import storage, telegram_service, telegram_store
from app.config import SCHEDULER_HEARTBEAT_FILE, settings
from app.memory_store import MemoryStore
from app.supabase_api import SupabaseError


logger = logging.getLogger("zanyra.scheduler")


class Stopper:
    def __init__(self):
        self.requested = False

    def __call__(self) -> bool:
        return self.requested

    def handle(self, signum, frame):
        if self.requested:
            raise KeyboardInterrupt
        self.requested = True
        logger.info("Stopping after the current step... (press Ctrl+C again to stop at once)")


def missed_reason(occurrence: datetime, schedule: dict) -> str:
    return (f"Missed: nothing was running at {clock.describe_local(occurrence, schedule['time_zone'])} "
            f"and it is now more than {int(clock.GRACE.total_seconds() // 60)} minutes late, so it was not run "
            "(old daily reports are not sent late).")


def plan_schedules(store: MemoryStore, moment: datetime) -> int:
    """Write run rows for every due schedule. Returns how many new runs."""
    created = 0
    for schedule in store.due_schedules(clock.iso_z(moment)):
        planned_at = clock.parse_instant(schedule["next_run_at"])
        plan = clock.plan_due(planned_at, moment, clock.parse_local_time(schedule["local_time"]),
                              schedule["time_zone"])
        for occurrence in plan.skipped:
            if worker.create_scheduled_run(store, schedule, occurrence, missed_reason(occurrence, schedule)):
                logger.info("Skipped a missed run of '%s' (%s).", schedule["name"],
                            clock.describe_local(occurrence, schedule["time_zone"]))
        if plan.run and worker.create_scheduled_run(store, schedule, plan.run):
            created += 1
            logger.info("Due: '%s' (%s).", schedule["name"], clock.describe_local(plan.run, schedule["time_zone"]))
        # Move the clock only if nobody else moved it first.
        store.update_schedule(schedule["id"], {"next_run_at": clock.iso_z(plan.next_run_at)},
                              only_if_next_run_at=clock.iso_z(planned_at))
    return created


def tick(name: str, should_stop) -> None:
    """One look at the clock, for every linked account on this computer."""
    moment = worker.now()
    for link in telegram_store.all_links():
        if should_stop():
            return
        try:
            store, link = telegram_service.store_for(link["telegram_user_id"])
        except HTTPException as exc:
            logger.warning("Skipping account %s: %s", telegram_service.mask_email(link.get("email")), exc.detail)
            continue
        try:
            plan_schedules(store, moment)
            for run in store.open_runs():
                if should_stop():
                    return
                if worker.is_claimable(run, worker.now()):
                    done = worker.execute(store, link, run["id"], name, should_stop)
                    if done:
                        logger.info("Run %s: %s (delivery: %s)%s", worker.run_reference(done["id"]), done["status"],
                                    done.get("delivery_status"),
                                    f" - {done['error_message']}" if done.get("error_message") else "")
        except SupabaseError as exc:
            logger.warning("Could not check the schedules of %s: %s",
                           telegram_service.mask_email(link.get("email")), exc.message)


def write_heartbeat(name: str) -> None:
    """'I am alive' for the dashboard. A missing or old file = not running."""
    data = {"worker": name, "last_tick_at": datetime.now(timezone.utc).isoformat(),
            "poll_seconds": settings.scheduler_poll_seconds}
    try:
        SCHEDULER_HEARTBEAT_FILE.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        logger.warning("Could not write %s", SCHEDULER_HEARTBEAT_FILE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="start-scheduler.ps1", description="ZANYRA Mini Week 12 scheduler")
    parser.add_argument("--once", action="store_true", help="check once, then exit (for testing)")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    storage.initialize_storage()
    telegram_store.initialize()
    name = worker.worker_name("scheduler")
    stopper = Stopper()
    signal.signal(signal.SIGINT, stopper.handle)

    links = telegram_store.all_links()
    logger.info("ZANYRA Mini scheduler started (%s). Checking every %s seconds.", name, settings.scheduler_poll_seconds)
    logger.info("Working for %d account(s) linked to Telegram on this computer.", len(links))
    if not links:
        logger.warning("No account is linked to Telegram yet: nothing can run. Dashboard -> Telegram -> Connect.")

    try:
        while not stopper.requested:
            try:
                tick(name, stopper)
            except worker.StopRequested:
                break
            write_heartbeat(name)
            if args.once:
                break
            for _ in range(settings.scheduler_poll_seconds * 2):
                if stopper.requested:
                    break
                time.sleep(0.5)
    except KeyboardInterrupt:
        logger.info("Stopped at once. A run in progress will be continued after its claim expires (10 minutes).")
        return 130
    finally:
        SCHEDULER_HEARTBEAT_FILE.unlink(missing_ok=True)
    logger.info("Scheduler stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
