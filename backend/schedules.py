"""When a Scheduler job runs (4.2.0): the schedule shapes, checking them, the next run and the
runs in a date range (the Scheduler's calendar). Times are the server's local time.

schedule_mode "simple", schedule_config by "kind":
  daily           {"times": ["03:00", "15:00"]}                    every day at each time
  weekly          {"days": ["monday", "friday"], "times": [...]}   on those weekdays, at each time
  monthly         {"days_of_month": [1, 15, 31], "times": [...]}  31 (or 29, 30) = the month's last
                                                                   day in shorter months
  interval_hours  {"hours": 6}                                     every N hours from the last run
                  {"hours": 2, "window": {"start": "08:00", "end": "23:00"}, "days": [...]}
                                                                   every N hours from the window's
                                                                   start to its end, on those days
                                                                   (an end before the start: the
                                                                   window runs past midnight)
  once            {"at": "2026-11-14T02:00"}
schedule_mode "advanced": {"expression": "0 3 * * *"} (cron, croniter).
Every shape but "once" may have "skip_dates": ["2026-12-24", ...]: no runs on those days.

Older shapes still work: daily {"time"}, weekly {"day", "time"}. Saved configs keep "time" (the
first time) and "day" (the first day) too, so 4.1.x reads them the same after a rollback.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta
from typing import Optional

from .i18n import L

try:
    from croniter import croniter
except ImportError:  # pragma: no cover -- see requirements.txt
    croniter = None

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
KINDS = ("daily", "weekly", "monthly", "interval_hours", "once")
MAX_TIMES = 48
MAX_SKIP = 400
SEARCH_DAYS = 800            # how far ahead a next run is looked for (skip dates, day 31 only...)
_HHMM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def _hhmm(value) -> str:
    m = _HHMM.match(str(value or "").strip())
    if not m:
        raise ValueError(L("Invalid time '{time}' -- expected HH:MM", time=value))
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _times(config: dict) -> list[str]:
    raw = config.get("times")
    if raw is None:
        raw = [config.get("time") or "03:00"]
    if not isinstance(raw, list) or not raw:
        raise ValueError(L("Add at least one time"))
    if len(raw) > MAX_TIMES:
        raise ValueError(L("At most {n} times a day", n=MAX_TIMES))
    return sorted({_hhmm(t) for t in raw}, key=_minutes)


def _days(config: dict, required: bool) -> list[str]:
    raw = config.get("days")
    if raw is None and config.get("day"):
        raw = [config["day"]]
    if not raw:
        if required:
            raise ValueError(L("Pick at least one day"))
        return []
    out = []
    for d in raw:
        name = str(d or "").strip().lower()
        if name not in WEEKDAYS:
            raise ValueError(L("Unknown weekday: {day}", day=d))
        if name not in out:
            out.append(name)
    return sorted(out, key=WEEKDAYS.index)


def _skip(config: dict) -> list[str]:
    raw = config.get("skip_dates") or []
    if not isinstance(raw, list) or len(raw) > MAX_SKIP:
        raise ValueError(L("At most {n} dates to skip", n=MAX_SKIP))
    out = set()
    for d in raw:
        try:
            out.add(date.fromisoformat(str(d).strip()).isoformat())
        except ValueError:
            raise ValueError(L("Invalid date '{value}' -- expected YYYY-MM-DD", value=d)) from None
    return sorted(out)


def normalize(mode: str, config: dict) -> dict:
    """The config checked and tidied (ValueError with a readable message when it's wrong)."""
    config = dict(config or {})
    if mode == "advanced":
        expression = str(config.get("expression") or "").strip()
        if croniter is None:
            raise ValueError("croniter is not installed -- run `pip install croniter` to use Advanced (cron) schedules")
        if not expression or not croniter.is_valid(expression):
            raise ValueError(L("Invalid cron expression '{value}'", value=expression))
        out = {"expression": expression}
        skip = _skip(config)
        if skip:
            out["skip_dates"] = skip
        return out
    if mode != "simple":
        raise ValueError(L("Unknown schedule mode: {mode}", mode=mode))
    kind = config.get("kind") or "daily"
    if kind not in KINDS:
        raise ValueError(L('Unknown schedule kind: {kind}', kind=kind))
    if kind == "once":
        try:
            at = datetime.fromisoformat(str(config.get("at") or ""))
        except ValueError:
            raise ValueError(L("Invalid date and time '{value}' -- expected YYYY-MM-DDTHH:MM", value=config.get('at'))) from None
        return {"kind": "once", "at": at.strftime("%Y-%m-%dT%H:%M")}
    out: dict = {"kind": kind}
    if kind == "daily":
        times = _times(config)
        out.update(times=times, time=times[0])
    elif kind == "weekly":
        times, days = _times(config), _days(config, required=True)
        out.update(days=days, times=times, day=days[0], time=times[0])
    elif kind == "monthly":
        raw = config.get("days_of_month") or []
        try:
            dom = sorted({int(d) for d in raw})
        except (TypeError, ValueError):
            raise ValueError(L("Days of the month are 1 to 31")) from None
        if not dom:
            raise ValueError(L("Pick at least one day of the month"))
        if dom[0] < 1 or dom[-1] > 31:
            raise ValueError(L("Days of the month are 1 to 31"))
        times = _times(config)
        out.update(days_of_month=dom, times=times, time=times[0])
    else:  # interval_hours
        try:
            hours = int(round(float(config.get("hours", 24))))
        except (TypeError, ValueError):
            raise ValueError(L("Hours must be a number")) from None
        if not 1 <= hours <= 168:
            raise ValueError(L("Every 1 to 168 hours"))
        out["hours"] = hours
        window = config.get("window") or None
        if window:
            start, end = _hhmm(window.get("start")), _hhmm(window.get("end"))
            if start == end:
                raise ValueError(L("The window's start and end must differ"))
            out["window"] = {"start": start, "end": end}
        days = _days(config, required=False)
        if days and len(days) < 7:
            out["days"] = days
    skip = _skip(config)
    if skip:
        out["skip_dates"] = skip
    return out


# ------------------------------------------------------------------ runs
def _at(day: date, minutes: int) -> datetime:
    return datetime(day.year, day.month, day.day) + timedelta(minutes=minutes)


def _day_runs(config: dict, day: date) -> list[datetime]:
    """The runs that start on this day, for the day-based shapes (not skip-filtered)."""
    kind = config.get("kind")
    if kind == "daily":
        return [_at(day, _minutes(t)) for t in _times(config)]
    if kind == "weekly":
        if WEEKDAYS[day.weekday()] not in _days(config, required=True):
            return []
        return [_at(day, _minutes(t)) for t in _times(config)]
    if kind == "monthly":
        last = calendar.monthrange(day.year, day.month)[1]
        wanted = {min(int(d), last) for d in config.get("days_of_month") or []}
        if day.day not in wanted:
            return []
        return [_at(day, _minutes(t)) for t in _times(config)]
    if kind == "interval_hours":
        days = config.get("days") or []
        if days and WEEKDAYS[day.weekday()] not in days:
            return []
        window = config.get("window") or {"start": "00:00", "end": "00:00"}
        start, end = _minutes(window["start"]), _minutes(window["end"])
        if end <= start:
            end += 24 * 60                        # past midnight (00:00-00:00: the whole day)
        step = int(config.get("hours") or 24) * 60
        out, m = [], start
        while m < end or (m == end and window.get("end") != window.get("start")):
            out.append(_at(day, m))
            m += step
        return out
    return []


def _day_based(mode: str, config: dict) -> bool:
    if mode != "simple":
        return False
    kind = config.get("kind")
    return kind in ("daily", "weekly", "monthly") or (kind == "interval_hours" and bool(config.get("window") or config.get("days")))


def _skipped(config: dict, when: datetime) -> bool:
    return when.date().isoformat() in set(config.get("skip_dates") or [])


def next_run(mode: str, config: dict, after: float) -> Optional[float]:
    """The first run after `after` (a timestamp); None when there's none (every day skipped)."""
    config = config or {}
    start = datetime.fromtimestamp(after)
    if mode == "advanced":
        if croniter is None:
            raise RuntimeError("croniter is not installed -- run `pip install croniter` to use Advanced (cron) schedules")
        itr = croniter(config.get("expression", ""), start)
        for _ in range(5000):
            when = itr.get_next(datetime)
            if not _skipped(config, when):
                return when.timestamp()
        return None
    kind = config.get("kind")
    if kind == "once":
        try:
            return datetime.fromisoformat(str(config.get("at") or "")).timestamp()
        except ValueError as exc:
            raise ValueError(L("Invalid date and time '{value}' -- expected YYYY-MM-DDTHH:MM", value=config.get('at'))) from exc
    if kind not in KINDS:
        raise ValueError(L('Unknown schedule kind: {kind}', kind=kind))
    if not _day_based(mode, config):          # every N hours from the last run (as before 4.2.0)
        step = float(config.get("hours", 24)) * 3600
        when = after + step
        for _ in range(5000):
            if not _skipped(config, datetime.fromtimestamp(when)):
                return when
            when += step
        return None
    # a window past midnight starts on the day before: look from yesterday
    day = start.date() - timedelta(days=1)
    for _ in range(SEARCH_DAYS):
        for when in _day_runs(config, day):
            if when > start and not _skipped(config, when):
                return when.timestamp()
        day += timedelta(days=1)
    return None


def runs_between(mode: str, config: dict, start: float, end: float, *, anchor: Optional[float] = None,
                 limit: int = 600) -> list[float]:
    """The planned runs from `start` to `end` (timestamps; the calendar). `anchor`: the job's next
    run, where "every N hours from the last run" counts from."""
    config = config or {}
    out: list[float] = []
    lo, hi = datetime.fromtimestamp(start), datetime.fromtimestamp(end)
    if mode == "advanced":
        if croniter is None:
            return []
        itr = croniter(config.get("expression", ""), lo - timedelta(seconds=1))
        while len(out) < limit:
            when = itr.get_next(datetime)
            if when > hi:
                break
            if not _skipped(config, when):
                out.append(when.timestamp())
        return out
    kind = config.get("kind")
    if kind == "once":
        at = next_run(mode, config, 0)
        return [at] if at is not None and start <= at <= end else []
    if not _day_based(mode, config):
        if anchor is None:
            return []
        step = float(config.get("hours", 24)) * 3600
        when = anchor
        if when < start:
            when += ((start - when) // step + 1) * step
        while when <= end and len(out) < limit:
            if not _skipped(config, datetime.fromtimestamp(when)):
                out.append(when)
            when += step
        return out
    day = lo.date() - timedelta(days=1)
    while day <= hi.date() and len(out) < limit:
        for when in _day_runs(config, day):
            if lo <= when <= hi and not _skipped(config, when):
                out.append(when.timestamp())
        day += timedelta(days=1)
    return sorted(out)[:limit]
