"""Layer 4 - High-impact economic calendar sync + news lock detection.

Pulls the free weekly ForexFactory mirror JSON, keeps High-impact events for
USD / EUR / GBP, converts them to Asia/Karachi and flags the 30-minute
before/after lock windows.

Usage:
    python backend/scripts/sync_news_calendar.py [--offline]
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import fx_config as cfg  # noqa: E402
import fx_db  # noqa: E402
import fx_http  # noqa: E402

SOURCE = "news_calendar"
CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

PKT = ZoneInfo(cfg.TIMEZONE)
UTC = timezone.utc


def parse_event_time(raw: str) -> datetime | None:
    """Parse the calendar timestamp (ISO with offset) into an aware UTC datetime."""
    if not raw:
        return None
    text = str(raw).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                parsed = datetime.strptime(text, fmt)
                break
            except ValueError:
                parsed = None
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def normalize_events(payload: list[dict]) -> list[dict]:
    """Filter to high-impact USD/EUR/GBP releases and normalise timestamps."""
    events: list[dict] = []
    seen: set[str] = set()
    for item in payload or []:
        if not isinstance(item, dict):
            continue
        currency = str(item.get("country") or item.get("currency") or "").strip().upper()
        impact = str(item.get("impact") or "").strip()
        if currency not in cfg.NEWS_CURRENCIES:
            continue
        if impact.lower() not in (value.lower() for value in cfg.NEWS_IMPACTS):
            continue
        when = parse_event_time(item.get("date") or "")
        if when is None:
            continue
        title = str(item.get("title") or "Untitled release").strip()
        event_id = f"{when.isoformat()}|{currency}|{title}"
        if event_id in seen:
            continue
        seen.add(event_id)
        events.append(
            {
                "event_id": event_id,
                "event_time_utc": when.isoformat(),
                "event_time_pkt": when.astimezone(PKT).strftime("%Y-%m-%d %H:%M"),
                "currency": currency,
                "impact": "High",
                "title": title,
                "forecast": str(item.get("forecast") or ""),
                "previous": str(item.get("previous") or ""),
            }
        )
    events.sort(key=lambda e: e["event_time_utc"])
    return events


def lock_window(event_time: datetime, minutes: int = None) -> tuple[datetime, datetime]:
    minutes = cfg.NEWS_LOCK_MINUTES if minutes is None else minutes
    return event_time - timedelta(minutes=minutes), event_time + timedelta(minutes=minutes)


def is_news_lock_active(
    events: list[dict],
    now: datetime,
    currencies: tuple[str, ...] = None,
    minutes: int = None,
) -> dict:
    """Return the active lock window (if any) for the given currencies."""
    currencies = currencies or cfg.NEWS_CURRENCIES
    now = now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC)
    active = []
    for event in events:
        if event.get("currency") not in currencies:
            continue
        if str(event.get("impact", "High")).lower() != "high":
            continue
        when = parse_event_time(event.get("event_time_utc") or "")
        if when is None:
            continue
        start, end = lock_window(when, minutes)
        if start <= now <= end:
            active.append({**event, "lock_start_utc": start.isoformat(), "lock_end_utc": end.isoformat()})

    active.sort(key=lambda e: e["event_time_utc"])
    return {
        "active": bool(active),
        "events": active,
        "until_utc": active[-1]["lock_end_utc"] if active else None,
        "label": f"NEWS LOCK · {active[0]['title']}" if active else "CLEAR",
    }


def next_event(events: list[dict], now: datetime) -> dict | None:
    now = now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC)
    upcoming = []
    for event in events:
        when = parse_event_time(event.get("event_time_utc") or "")
        if when and when >= now:
            upcoming.append((when, event))
    if not upcoming:
        return None
    when, event = min(upcoming, key=lambda pair: pair[0])
    minutes = int((when - now).total_seconds() // 60)
    return {**event, "minutes_until": minutes}


def store(conn, events: list[dict]) -> int:
    """Replace the calendar cache with the freshest weekly payload."""
    conn.execute("DELETE FROM news_events")
    if events:
        conn.executemany(
            """INSERT INTO news_events
               (event_id, event_time_utc, event_time_pkt, currency, impact, title,
                forecast, previous, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    e["event_id"],
                    e["event_time_utc"],
                    e["event_time_pkt"],
                    e["currency"],
                    e["impact"],
                    e["title"],
                    e["forecast"],
                    e["previous"],
                    fx_db.utc_now_iso(),
                )
                for e in events
            ],
        )
    conn.commit()
    return len(events)


def fetch(session=None) -> list[dict]:
    payload = fx_http.get_json(CALENDAR_URL, session)
    if not isinstance(payload, list):
        raise fx_http.FetchError("calendar payload is not a list")
    return normalize_events(payload)


def run(allow_network: bool = True, db_path: str | None = None) -> dict:
    conn = fx_db.init_db(db_path=db_path)
    status, message = "SKIPPED", "network disabled"
    if allow_network:
        try:
            events = fetch(fx_http.build_session())
            count = store(conn, events)
            status = "OK"
            message = f"cached {count} high-impact USD/EUR/GBP events"
        except Exception as exc:  # noqa: BLE001 - fallback keeps cached calendar
            cached = len(fx_db.fetch_news_events(conn))
            status = "STALE" if cached else "ERROR"
            message = f"{type(exc).__name__}: {exc} (cached events: {cached})"

    fx_db.log_sync(conn, SOURCE, status, message)
    events = fx_db.fetch_news_events(conn)
    now = datetime.now(timezone.utc)
    lock = is_news_lock_active(events, now)
    summary = {
        "status": status,
        "message": message,
        "events": len(events),
        "news_lock": lock["active"],
        "next_event": next_event(events, now),
        "window": [e["title"] for e in lock["events"]],
    }
    conn.close()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync high-impact economic calendar")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()

    result = run(allow_network=not args.offline)
    print(f"[news] {result['status']} - {result['message']}")
    print(f"[news] cached events: {result['events']} | lock active: {result['news_lock']}")
    upcoming = result.get("next_event")
    if upcoming:
        print(
            f"[news] next high-impact: {upcoming['event_time_pkt']} PKT "
            f"{upcoming['currency']} {upcoming['title']} (in {upcoming['minutes_until']} min)"
        )
    return 0 if result["status"] in ("OK", "STALE", "SKIPPED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
