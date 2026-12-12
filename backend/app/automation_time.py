"""Week 12: the clock rules, as small pure functions (no database, no network).

Two different questions, kept apart on purpose:

  WHEN to run       "every day at 09:00 Africa/Lagos"   -> next_occurrence()
  WHICH rows        "the previous calendar day"         -> reporting_period()

Rules used everywhere:
  * Planned times are stored as UTC instants (timezone-aware), and turned into
    local wall-clock time only for people to read.
  * The time zone is always a NAMED zone (Africa/Lagos), never "whatever the
    computer is set to".
  * A period is start-INCLUSIVE and end-EXCLUSIVE: [00:00 on 27 Nov, 00:00 on 28 Nov).
"""
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd


# Missed-run policy (teaching version): the latest missed occurrence still
# runs if it is at most this late. Anything older is recorded as "skipped",
# and no backlog of old daily reports is replayed.
GRACE = timedelta(minutes=60)
# At most this many skipped occurrences are written down after a long gap.
MAX_SKIPPED_RECORDS = 7

PERIOD_KINDS = ("full_dataset", "previous_day", "specific_day")


def zone(name: str) -> ZoneInfo:
    """A named IANA time zone, or ValueError with a beginner-friendly message."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError(f"'{name}' is not a time zone name. Use a name such as Africa/Lagos.") from exc


def utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("A planned time must include its time zone.")
    return moment.astimezone(timezone.utc)


def iso_z(moment: datetime) -> str:
    """UTC, written with a Z: the form sent to the database."""
    return utc(moment).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_instant(value: str) -> datetime:
    return utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


def parse_local_time(value: str) -> time:
    """'09:00' or '09:00:00' (what the database returns) -> time(9, 0)."""
    hours, minutes, *_ = value.split(":")
    return time(int(hours), int(minutes))


def _local(day: date, at: time, tz: ZoneInfo) -> datetime:
    """Wall-clock time on a day, as a real instant. zoneinfo handles zones
    with daylight-saving changes too (Lagos has none)."""
    return datetime.combine(day, at, tzinfo=tz)


def next_occurrence(at: time, tz_name: str, after: datetime) -> datetime:
    """The first planned run STRICTLY after `after`, as a UTC instant."""
    tz = zone(tz_name)
    local_day = utc(after).astimezone(tz).date()
    for offset in range(0, 3):
        candidate = utc(_local(local_day + timedelta(days=offset), at, tz))
        if candidate > utc(after):
            return candidate
    raise AssertionError("unreachable: a daily time always occurs within two days")


@dataclass
class DuePlan:
    run: datetime | None                       # the occurrence to run now, if any
    skipped: list[datetime] = field(default_factory=list)   # missed, recorded as skipped
    next_run_at: datetime | None = None        # where the clock moves to


def plan_due(next_run_at: datetime, now: datetime, at: time, tz_name: str) -> DuePlan:
    """What to do with a schedule whose planned time has arrived.

    Example (daily 09:00): the laptop slept from Monday night to Wednesday
    09:30. Occurrences Tuesday 09:00 and Wednesday 09:00 were missed.
    Wednesday's is 30 minutes late (<= 60) -> run it once. Tuesday's -> skipped.
    The clock moves to Thursday 09:00. No pile of old reports."""
    now = utc(now)
    occurrences = [utc(next_run_at)]
    while len(occurrences) < 400:
        following = next_occurrence(at, tz_name, occurrences[-1])
        if following > now:
            break
        occurrences.append(following)

    latest = occurrences[-1]
    if now - latest <= GRACE:
        run, missed = latest, occurrences[:-1]
    else:
        run, missed = None, occurrences
    return DuePlan(
        run=run,
        skipped=missed[-MAX_SKIPPED_RECORDS:],
        next_run_at=next_occurrence(at, tz_name, now),
    )


# ---- the reporting period --------------------------------------------------

@dataclass(frozen=True)
class Period:
    kind: str
    start: datetime | None   # UTC, inclusive
    end: datetime | None     # UTC, exclusive
    label: str


def _day_label(day: date) -> str:
    return f"{day.strftime('%a')} {day.day} {day.strftime('%b %Y')}"


def reporting_period(kind: str, tz_name: str, moment: datetime, period_date: date | None = None) -> Period:
    """Which rows a run analyses. `moment` is the planned occurrence (or the
    click time for Run now). The result is saved on the run, so a retry
    tomorrow still analyses the same day."""
    tz = zone(tz_name)
    if kind == "full_dataset":
        return Period(kind, None, None, "Full dataset (every row in the file)")
    if kind == "previous_day":
        day = utc(moment).astimezone(tz).date() - timedelta(days=1)
        label = f"Previous day: {_day_label(day)}"
    elif kind == "specific_day":
        if period_date is None:
            raise ValueError("Choose the date to analyse.")
        day = period_date
        label = f"Chosen day: {_day_label(day)}"
    else:
        raise ValueError(f"Unknown reporting period '{kind}'.")
    start = utc(_local(day, time(0, 0), tz))
    end = utc(_local(day + timedelta(days=1), time(0, 0), tz))
    return Period(kind, start, end, label)


_HAS_OFFSET = re.compile(r"(?:Z|[+-]\d{2}:?\d{2})\s*$", re.IGNORECASE)


def rows_in_period(dates: pd.Series, start: datetime, end: datetime, tz_name: str) -> tuple[pd.Series, int]:
    """(mask of rows inside [start, end), number of cells that are not dates).

    How a cell is read:
      2026-11-21               a DATE: the whole local day in the schedule's zone
      2026-11-21 14:30         a local wall-clock time in the schedule's zone
      2026-11-21T13:30:00Z     an exact instant (has Z or +01:00): converted
    A cell that is not a date never counts as inside the period."""
    tz = zone(tz_name)
    text = dates.astype(str).str.strip()
    with_offset = text.str.contains(_HAS_OFFSET)

    instants = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns, UTC]")
    if with_offset.any():
        instants[with_offset] = pd.to_datetime(text[with_offset], errors="coerce", utc=True, format="mixed")
    plain = ~with_offset & (text != "")
    if plain.any():
        local = pd.to_datetime(text[plain], errors="coerce", format="mixed")
        local = local.dt.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
        instants[plain] = local.dt.tz_convert("UTC")

    unreadable = int(instants.isna().sum())
    mask = (instants >= pd.Timestamp(start)) & (instants < pd.Timestamp(end))
    return mask.fillna(False).astype(bool), unreadable


def describe_local(moment: datetime | None, tz_name: str) -> str:
    """'Sat 28 Nov 2026, 09:00 (Africa/Lagos)' for people to read."""
    if moment is None:
        return "not planned"
    local = utc(moment).astimezone(zone(tz_name))
    return f"{_day_label(local.date())}, {local.strftime('%H:%M')} ({tz_name})"
