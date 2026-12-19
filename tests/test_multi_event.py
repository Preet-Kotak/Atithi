"""
Tests for K2: PUT /config/events/{name} Lambda endpoint.
All DynamoDB calls are mocked — no AWS credentials needed.
"""
import sys
import json
from pathlib import Path
from decimal import Decimal
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

EVENTS_DEFAULT = [
    {"name": "Mehendi",  "place": "Garden",      "start": "11:00", "travel_minutes": 20},
    {"name": "Haldi",    "place": "Courtyard",   "start": "14:00", "travel_minutes": 20},
    {"name": "Sangeet",  "place": "Rose Garden", "start": "20:30", "travel_minutes": 30},
]

SAMPLE_CONFIG = [
    {"key": "arrival_time", "value": "14:00"},
    {"key": "event_start",  "value": "20:30"},
    {"key": "event_name",   "value": "Sangeet"},
    {"key": "event_place",  "value": "Rose Garden"},
    {"key": "bride_room",   "value": "105"},
    {"key": "version",      "value": "1"},
    {"key": "events",       "value": json.dumps(EVENTS_DEFAULT)},
]

SAMPLE_GUEST = {
    "guestID": "g1", "name": "Neha Shah", "family": "Shah",
    "needs_room": "yes", "needs_vehicle": "yes", "room": "101",
    "locked": False, "checked_in": False, "elder": False,
    "wheelchair": False, "relative": False, "wishes": [],
}
SAMPLE_ROOM    = {"number": "101", "capacity": 6, "floor": 1,
                  "near_lift": False, "nearby": [], "available": True}
SAMPLE_VEHICLE = {"name": "Car A", "seats": 6, "available": True, "available_from": "08:00"}


def _event(method, path, body=None):
    return {
        "httpMethod": method,
        "rawPath": path,
        "path": path,
        "body": json.dumps(body) if body is not None else None,
        "requestContext": {"http": {"method": method}},
    }


def _mock_table(items):
    """Mock a DynamoDB Table whose .scan() returns the given items."""
    t = MagicMock()
    t.scan.return_value = {"Items": items}
    return t


def _setup(config_items=None):
    """Patch all table attributes on the imported lambda_function module."""
    import lambda_function as lf
    lf.guests_table    = _mock_table([SAMPLE_GUEST])
    lf.rooms_table     = _mock_table([SAMPLE_ROOM])
    lf.vehicles_table  = _mock_table([SAMPLE_VEHICLE])
    lf.config_table    = _mock_table(config_items or SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()
    return lf


# ── PUT /config/events/{name} ─────────────────────────────────────────────────

def test_put_event_updates_start_time():
    lf = _setup()

    # config_table.put_item should be called with the updated events JSON
    put_calls = []
    lf.config_table.put_item = MagicMock(side_effect=lambda Item: put_calls.append(Item))

    resp = lf.lambda_handler(
        _event("PUT", "/config/events/Sangeet", {"start": "21:00"}),
        None,
    )
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["event"] == "Sangeet"
    assert body["start"] == "21:00"

    # The updated events list should have Sangeet at 21:00
    sangeet = next(e for e in body["events"] if e["name"] == "Sangeet")
    assert sangeet["start"] == "21:00"

    # Other events are unchanged
    mehendi = next(e for e in body["events"] if e["name"] == "Mehendi")
    assert mehendi["start"] == "11:00"


def test_put_event_persists_to_config_table():
    lf = _setup()
    put_calls = []
    lf.config_table.put_item = MagicMock(side_effect=lambda Item: put_calls.append(Item))

    lf.lambda_handler(
        _event("PUT", "/config/events/Haldi", {"start": "15:30"}),
        None,
    )
    assert len(put_calls) == 1
    assert put_calls[0]["key"] == "events"
    saved = json.loads(put_calls[0]["value"])
    haldi = next(e for e in saved if e["name"] == "Haldi")
    assert haldi["start"] == "15:30"


def test_put_event_unknown_name_returns_404():
    lf = _setup()
    resp = lf.lambda_handler(
        _event("PUT", "/config/events/Baraat", {"start": "09:00"}),
        None,
    )
    assert resp["statusCode"] == 404
    assert "Baraat" in json.loads(resp["body"])["error"]


def test_put_event_missing_start_returns_400():
    lf = _setup()
    resp = lf.lambda_handler(
        _event("PUT", "/config/events/Sangeet", {"place": "Lawn"}),
        None,
    )
    assert resp["statusCode"] == 400
    assert "start" in json.loads(resp["body"])["error"]


def test_put_event_invalid_json_returns_400():
    lf = _setup()
    bad = _event("PUT", "/config/events/Sangeet")
    bad["body"] = "{not json"
    resp = lf.lambda_handler(bad, None)
    assert resp["statusCode"] == 400


def test_put_event_no_events_configured_returns_404():
    # Config table has no "events" key
    config_no_events = [c for c in SAMPLE_CONFIG if c["key"] != "events"]
    lf = _setup(config_items=config_no_events)
    resp = lf.lambda_handler(
        _event("PUT", "/config/events/Sangeet", {"start": "21:00"}),
        None,
    )
    assert resp["statusCode"] == 404


def test_put_event_cors_headers():
    lf = _setup()
    lf.config_table.put_item = MagicMock()
    resp = lf.lambda_handler(
        _event("PUT", "/config/events/Mehendi", {"start": "11:30"}),
        None,
    )
    assert resp["headers"]["Access-Control-Allow-Origin"] == "*"
    assert "DELETE" in resp["headers"]["Access-Control-Allow-Methods"]


def test_put_event_options_preflight():
    lf = _setup()
    resp = lf.lambda_handler(_event("OPTIONS", "/config/events/Sangeet"), None)
    assert resp["statusCode"] == 200
    assert resp["headers"]["Access-Control-Allow-Origin"] == "*"


# ── build_plan uses events list when present ──────────────────────────────────

def test_build_plan_uses_events_list_when_present():
    """
    When config has an 'events' key, build_plan passes the list to plan_trips
    and the response trips field is a dict keyed by event name.
    """
    import lambda_function as lf
    lf.guests_table    = _mock_table([SAMPLE_GUEST])
    lf.rooms_table     = _mock_table([SAMPLE_ROOM])
    lf.vehicles_table  = _mock_table([SAMPLE_VEHICLE])
    lf.config_table    = _mock_table(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    resp = lf.lambda_handler(_event("GET", "/hello"), None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    # With events in config, trips should be a dict
    assert isinstance(body["trips"], dict)
    assert "Sangeet" in body["trips"]
    assert "Mehendi" in body["trips"]


def test_build_plan_falls_back_to_single_event_without_events_key():
    """
    When config has no 'events' key, build_plan falls back to single event_start
    and trips is a flat list.
    """
    import lambda_function as lf
    config_no_events = [c for c in SAMPLE_CONFIG if c["key"] != "events"]
    lf.guests_table    = _mock_table([SAMPLE_GUEST])
    lf.rooms_table     = _mock_table([SAMPLE_ROOM])
    lf.vehicles_table  = _mock_table([SAMPLE_VEHICLE])
    lf.config_table    = _mock_table(config_no_events)
    lf.proposals_table = MagicMock()

    resp = lf.lambda_handler(_event("GET", "/hello"), None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert isinstance(body["trips"], list)
