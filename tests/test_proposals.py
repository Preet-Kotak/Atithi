"""
Tests for K4: GET /proposals endpoint.
All DynamoDB calls are mocked — no AWS credentials needed.
"""
import sys
import json
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# ── minimal stubs for tables that lambda_handler scans at the top ─────────────

SAMPLE_GUEST   = {"guestID": "g1", "name": "A", "family": "", "needs_room": "no",
                  "needs_vehicle": "no", "locked": False, "checked_in": False,
                  "elder": False, "wheelchair": False, "relative": False, "wishes": []}
SAMPLE_ROOM    = {"number": "101", "capacity": 2, "floor": 1,
                  "near_lift": False, "nearby": [], "available": True}
SAMPLE_VEHICLE = {"name": "Car A", "seats": 4, "available": True, "available_from": "10:00"}
SAMPLE_CONFIG  = [{"key": "arrival_time", "value": "14:00"},
                  {"key": "event_start",  "value": "20:30"},
                  {"key": "version",      "value": "1"}]


def _mock_table(items):
    t = MagicMock()
    t.scan.return_value = {"Items": items}
    return t


def _setup(proposals):
    import lambda_function as lf
    lf.guests_table    = _mock_table([SAMPLE_GUEST])
    lf.rooms_table     = _mock_table([SAMPLE_ROOM])
    lf.vehicles_table  = _mock_table([SAMPLE_VEHICLE])
    lf.config_table    = _mock_table(SAMPLE_CONFIG)
    lf.proposals_table = _mock_table(proposals)
    return lf


def _get(lf):
    return lf.lambda_handler(
        {"httpMethod": "GET", "rawPath": "/proposals", "path": "/proposals",
         "body": None, "requestContext": {"http": {"method": "GET"}}},
        None,
    )


# ── proposal fixtures ─────────────────────────────────────────────────────────

def _p(proposal_id, created_at, change_type, status, change=None, **extra):
    base = {
        "proposal_id": proposal_id,
        "created_at":  created_at,
        "change_type": change_type,
        "status":      status,
        "change":      change or {},
    }
    base.update(extra)
    return base


P_LATE = _p("p1", "2026-12-19T21:30:00", "late_arrival",    "approved",
             change={"arrival_time": "18:00"}, approved_at="2026-12-19T21:35:00")
P_VEHC = _p("p2", "2026-12-19T21:45:00", "vehicle_breakdown", "rejected",
             change={"vehicle_name": "Car B"})
P_ROOM = _p("p3", "2026-12-19T22:00:00", "room_unavailable", "pending",
             change={"room_number": "203"})
P_EVNT = _p("p4", "2026-12-19T22:15:00", "event_time_change", "pending",
             change={"new_start": "21:00"})
P_XTRA = _p("p5", "2026-12-19T22:30:00", "extra_guests", "pending",
             change={"new_guests": [{"guestID": "g51", "name": "New Person"}]})
P_CNCL = _p("p6", "2026-12-19T22:45:00", "cancelled_guest", "approved",
             change={"guest_ids": ["g10", "g11"]})


# ── shape ─────────────────────────────────────────────────────────────────────

def test_get_proposals_status_200():
    resp = _get(_setup([P_LATE]))
    assert resp["statusCode"] == 200


def test_get_proposals_body_has_proposals_key():
    body = json.loads(_get(_setup([P_LATE]))["body"])
    assert "proposals" in body


def test_each_proposal_has_required_keys():
    body = json.loads(_get(_setup([P_LATE, P_VEHC]))["body"])
    for p in body["proposals"]:
        for key in ("proposal_id", "created_at", "change_type", "status", "summary"):
            assert key in p, f"proposal missing '{key}'"


def test_internal_keys_not_exposed():
    """_new_guests and change dict must not leak into the response."""
    p = dict(P_LATE)
    p["_new_guests"] = [{"guestID": "g1"}]
    body = json.loads(_get(_setup([p]))["body"])
    for entry in body["proposals"]:
        assert "_new_guests" not in entry
        assert "change"      not in entry


# ── sort order ────────────────────────────────────────────────────────────────

def test_proposals_sorted_descending_by_created_at():
    body = json.loads(_get(_setup([P_LATE, P_VEHC, P_ROOM]))["body"])
    dates = [p["created_at"] for p in body["proposals"]]
    assert dates == sorted(dates, reverse=True)


def test_sort_stable_across_all_fixtures():
    all_p = [P_LATE, P_VEHC, P_ROOM, P_EVNT, P_XTRA, P_CNCL]
    body  = json.loads(_get(_setup(all_p))["body"])
    dates = [p["created_at"] for p in body["proposals"]]
    assert dates == sorted(dates, reverse=True)


def test_empty_proposals_table():
    body = json.loads(_get(_setup([]))["body"])
    assert body["proposals"] == []


# ── optional fields preserved ─────────────────────────────────────────────────

def test_approved_at_present_when_set():
    body  = json.loads(_get(_setup([P_LATE]))["body"])
    entry = body["proposals"][0]
    assert entry.get("approved_at") == "2026-12-19T21:35:00"


def test_rejected_at_absent_when_not_set():
    body  = json.loads(_get(_setup([P_LATE]))["body"])
    entry = body["proposals"][0]
    assert "rejected_at" not in entry


def test_rejected_at_present_when_set():
    p = dict(P_VEHC)
    p["rejected_at"] = "2026-12-19T21:50:00"
    body  = json.loads(_get(_setup([p]))["body"])
    entry = body["proposals"][0]
    assert entry.get("rejected_at") == "2026-12-19T21:50:00"


# ── summary generation ────────────────────────────────────────────────────────

def test_summary_late_arrival():
    body = json.loads(_get(_setup([P_LATE]))["body"])
    assert body["proposals"][0]["summary"] == "Arrival moved to 18:00"


def test_summary_vehicle_breakdown():
    body = json.loads(_get(_setup([P_VEHC]))["body"])
    assert body["proposals"][0]["summary"] == "Car B disabled"


def test_summary_room_unavailable():
    body = json.loads(_get(_setup([P_ROOM]))["body"])
    assert body["proposals"][0]["summary"] == "Room 203 closed"


def test_summary_event_time_change():
    body = json.loads(_get(_setup([P_EVNT]))["body"])
    assert body["proposals"][0]["summary"] == "Event moved to 21:00"


def test_summary_extra_guests_single():
    body = json.loads(_get(_setup([P_XTRA]))["body"])
    s = body["proposals"][0]["summary"]
    assert "1 guest added" in s
    assert "New Person" in s


def test_summary_extra_guests_plural():
    p = _p("px", "2026-12-20T10:00:00", "extra_guests", "pending", change={
        "new_guests": [
            {"guestID": "g51", "name": "Alice"},
            {"guestID": "g52", "name": "Bob"},
        ]
    })
    body = json.loads(_get(_setup([p]))["body"])
    s = body["proposals"][0]["summary"]
    assert "2 guests added" in s
    assert "Alice" in s
    assert "Bob" in s


def test_summary_extra_guests_more_than_three():
    p = _p("px", "2026-12-20T10:00:00", "extra_guests", "pending", change={
        "new_guests": [{"guestID": f"g{i}", "name": f"G{i}"} for i in range(50, 55)]
    })
    body = json.loads(_get(_setup([p]))["body"])
    s = body["proposals"][0]["summary"]
    assert "5 guests added" in s
    assert "+2 more" in s   # 5 guests: first 3 named, +2 more


def test_summary_cancelled_guest_single():
    p = _p("px", "2026-12-20T10:00:00", "cancelled_guest", "approved",
           change={"guest_ids": ["g10"]})
    body = json.loads(_get(_setup([p]))["body"])
    s = body["proposals"][0]["summary"]
    assert "1 guest cancelled" in s
    assert "g10" in s


def test_summary_cancelled_guest_plural():
    body = json.loads(_get(_setup([P_CNCL]))["body"])
    s = body["proposals"][0]["summary"]
    assert "2 guests cancelled" in s
    assert "g10" in s
    assert "g11" in s


def test_summary_unknown_change_type_does_not_crash():
    p = _p("px", "2026-12-20T10:00:00", "alien_invasion", "pending")
    body = json.loads(_get(_setup([p]))["body"])
    s = body["proposals"][0]["summary"]
    assert isinstance(s, str)
    assert len(s) > 0


def test_summary_missing_change_type_does_not_crash():
    p = {"proposal_id": "px", "created_at": "2026-12-20T10:00:00",
         "status": "pending", "change": {}}
    body = json.loads(_get(_setup([p]))["body"])
    s = body["proposals"][0]["summary"]
    assert isinstance(s, str)


# ── CORS ──────────────────────────────────────────────────────────────────────

def test_cors_header_present():
    resp = _get(_setup([]))
    assert resp["headers"]["Access-Control-Allow-Origin"] == "*"
    assert "DELETE" in resp["headers"]["Access-Control-Allow-Methods"]


def test_options_preflight_200():
    import lambda_function as lf
    _setup([])   # patch tables
    resp = lf.lambda_handler(
        {"httpMethod": "OPTIONS", "rawPath": "/proposals", "path": "/proposals",
         "body": None, "requestContext": {"http": {"method": "OPTIONS"}}},
        None,
    )
    assert resp["statusCode"] == 200
    assert resp["headers"]["Access-Control-Allow-Origin"] == "*"
