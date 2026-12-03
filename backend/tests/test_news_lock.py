"""News lock: PKT conversion, ±30 minute windows, currency/impact filtering."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sync_news_calendar import (
    is_news_lock_active,
    lock_window,
    next_event,
    normalize_events,
    parse_event_time,
)

PKT = timezone(timedelta(hours=5))
RELEASE_UTC = datetime(2026, 6, 5, 12, 30, tzinfo=timezone.utc)


def _event(minutes_offset: int = 0, currency: str = "USD", impact: str = "High") -> dict:
    when = RELEASE_UTC + timedelta(minutes=minutes_offset)
    return {
        "event_id": f"{when.isoformat()}|{currency}",
        "event_time_utc": when.isoformat(),
        "event_time_pkt": when.astimezone(PKT).strftime("%Y-%m-%d %H:%M"),
        "currency": currency,
        "impact": impact,
        "title": "Release",
    }


def test_parse_event_time_with_offset_converts_to_utc():
    parsed = parse_event_time("2026-06-05T08:30:00-04:00")
    assert parsed == RELEASE_UTC
    assert parsed.tzinfo == timezone.utc


def test_pkt_conversion_of_release_time():
    events = normalize_events(
        [
            {
                "title": "Non-Farm Employment Change",
                "country": "USD",
                "date": "2026-06-05T08:30:00-04:00",
                "impact": "High",
                "forecast": "180K",
                "previous": "175K",
            }
        ]
    )
    assert len(events) == 1
    assert events[0]["event_time_pkt"] == "2026-06-05 17:30"  # 12:30 UTC + 5h


def test_normalize_filters_currency_and_impact():
    payload = [
        {"title": "US CPI", "country": "USD", "date": "2026-06-05T08:30:00-04:00", "impact": "High"},
        {"title": "JP CPI", "country": "JPY", "date": "2026-06-05T08:30:00-04:00", "impact": "High"},
        {"title": "US Claims", "country": "USD", "date": "2026-06-04T08:30:00-04:00", "impact": "Medium"},
        {"title": "EU GDP", "country": "EUR", "date": "2026-06-03T03:00:00-04:00", "impact": "High"},
        {"title": "GB PMI", "country": "GBP", "date": "2026-06-02T04:30:00-04:00", "impact": "High"},
    ]
    events = normalize_events(payload)
    assert {e["currency"] for e in events} == {"USD", "EUR", "GBP"}
    assert len(events) == 3
    assert all(e["impact"] == "High" for e in events)


def test_normalize_drops_unparseable_dates():
    events = normalize_events([{"title": "Broken", "country": "USD", "date": "not-a-date", "impact": "High"}])
    assert events == []


def test_lock_window_is_thirty_minutes_each_side():
    start, end = lock_window(RELEASE_UTC)
    assert start == RELEASE_UTC - timedelta(minutes=30)
    assert end == RELEASE_UTC + timedelta(minutes=30)


@pytest.mark.parametrize(
    "offset_minutes,expected",
    [
        (-31, False),
        (-30, True),
        (-1, True),
        (0, True),
        (29, True),
        (30, True),
        (31, False),
        (120, False),
    ],
)
def test_lock_window_boundaries(offset_minutes, expected):
    events = [_event(0)]
    now = RELEASE_UTC + timedelta(minutes=offset_minutes)
    result = is_news_lock_active(events, now)
    assert result["active"] is expected
    if expected:
        assert result["until_utc"] == (RELEASE_UTC + timedelta(minutes=30)).isoformat()


def test_lock_ignores_non_target_currencies():
    result = is_news_lock_active([_event(0, currency="JPY")], RELEASE_UTC)
    assert result["active"] is False


def test_lock_ignores_medium_impact():
    result = is_news_lock_active([_event(0, impact="Medium")], RELEASE_UTC)
    assert result["active"] is False


def test_lock_reports_all_overlapping_events():
    events = [_event(0), _event(5, currency="EUR")]
    result = is_news_lock_active(events, RELEASE_UTC)
    assert result["active"] is True
    assert len(result["events"]) == 2
    assert result["until_utc"] == "2026-06-05T13:05:00+00:00"


def test_custom_currency_scope():
    result = is_news_lock_active([_event(0, currency="JPY")], RELEASE_UTC, currencies=("JPY",))
    assert result["active"] is True


def test_next_event_returns_nearest_upcoming():
    events = [_event(-120), _event(60), _event(300)]
    upcoming = next_event(events, RELEASE_UTC)
    assert upcoming["event_time_utc"] == (RELEASE_UTC + timedelta(minutes=60)).isoformat()
    assert upcoming["minutes_until"] == 60


def test_next_event_none_when_calendar_is_past():
    assert next_event([_event(-600)], RELEASE_UTC) is None
