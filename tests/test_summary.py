"""
Tests for K3: GET /summary endpoint.
All DynamoDB calls are mocked — no AWS credentials needed.
"""
import sys
import json
from pathlib import Path
from decimal import Decimal
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# ── shared fixtures ───────────────────────────────────────────────────────────

# Two rooms on floor 1 (cap 4 and 2), one room on floor 2 (cap 4)
ROOMS = [
    {"number": "101", "capacity": 4, "floor": 1, "near_lift": False, "nearby": [], "available": True},
    {"number": "102", "capacity": 2, "floor": 1, "near_lift": True,  "nearby": [], "available": True},
    {"number": "201", "capacity": 4, "floor": 2, "near_lift": False, "nearby": [], "available": True},
]

# 3 guests needing a room: g1+g2 share family A (will land in 101), g3 family B (101 or 201)
GUESTS = [
    {"guestID": "g1", "name": "A One",   "family": "FamA", "needs_room": "yes",
     "needs_vehicle": "yes",  "locked": False, "checked_in": False,
     "elder": False, "wheelchair": False, "relative": False, "wishes": []},
    {"guestID": "g2", "name": "A Two",   "family": "FamA", "needs_room": "yes",
     "needs_vehicle": "yes",  "locked": False, "checked_in": False,
     "elder": False, "wheelchair": False, "relative": False, "wishes": []},
    {"guestID": "g3", "name": "B One",   "family": "FamB", "needs_room": "yes",
     "needs_vehicle": "no",   "locked": False, "checked_in": False,
     "elder": False, "wheelchair": False, "relative": False, "wishes": []},
]

VEHICLES = [
    {"name": "Car A", "seats": 6, "available": True,  "available_from": "13:00"},
    {"name": "Car B", "seats": 4, "available": True,  "available_from": "17:00"},
    {"name": "Car C", "seats": 4, "available": False, "available_from": "19:45"},
]

CONFIG = [
    {"key": "arrival_time", "value": "14:00"},
    {"key": "event_start",  "value": "20:30"},
    {"key": "bride_room",   "value": "105"},
    {"key": "version",      "value": "1"},
]


def _mock_table(items):
    t = MagicMock()
    # DynamoDB returns Decimals for numbers; keep items plain here — fix() handles it
    t.scan.return_value = {"Items": items}
    return t


def _setup(guests=None, rooms=None, vehicles=None, config=None):
    import lambda_function as lf
    lf.guests_table    = _mock_table(guests   if guests   is not None else GUESTS)
    lf.rooms_table     = _mock_table(rooms    if rooms    is not None else ROOMS)
    lf.vehicles_table  = _mock_table(vehicles if vehicles is not None else VEHICLES)
    lf.config_table    = _mock_table(config   if config   is not None else CONFIG)
    lf.proposals_table = MagicMock()
    return lf


def _get(lf):
    return lf.lambda_handler(
        {"httpMethod": "GET", "rawPath": "/summary", "path": "/summary",
         "body": None, "requestContext": {"http": {"method": "GET"}}},
        None,
    )


# ── shape ─────────────────────────────────────────────────────────────────────

def test_summary_status_200():
    resp = _get(_setup())
    assert resp["statusCode"] == 200


def test_summary_has_rooms_and_vehicles_keys():
    body = json.loads(_get(_setup())["body"])
    assert "rooms"    in body
    assert "vehicles" in body


def test_summary_rooms_has_required_keys():
    body = json.loads(_get(_setup())["body"])
    r = body["rooms"]
    for key in ("total_capacity", "total_assigned", "empty_beds",
                "by_floor", "rooms_with_space"):
        assert key in r, f"rooms missing '{key}'"


def test_summary_vehicles_has_required_keys():
    body = json.loads(_get(_setup())["body"])
    v = body["vehicles"]
    assert "total_seats" in v
    assert "cars"        in v


def test_summary_car_entries_have_required_keys():
    body = json.loads(_get(_setup())["body"])
    for car in body["vehicles"]["cars"]:
        for key in ("name", "seats", "available_from", "available"):
            assert key in car, f"car entry missing '{key}'"


# ── rooms arithmetic ──────────────────────────────────────────────────────────

def test_total_capacity_sums_all_rooms():
    # ROOMS: 4 + 2 + 4 = 10
    body = json.loads(_get(_setup())["body"])
    assert body["rooms"]["total_capacity"] == 10


def test_empty_beds_equals_capacity_minus_assigned():
    body = json.loads(_get(_setup())["body"])
    r = body["rooms"]
    assert r["empty_beds"] == r["total_capacity"] - r["total_assigned"]


def test_total_assigned_matches_guest_count():
    # 3 guests all need a room, none undecided/locked
    body = json.loads(_get(_setup())["body"])
    assert body["rooms"]["total_assigned"] == 3


def test_rooms_with_space_excludes_full_rooms():
    # Give a 1-cap room, fill it, verify it doesn't appear in rooms_with_space
    rooms_1cap = [
        {"number": "901", "capacity": 1, "floor": 9, "near_lift": False,
         "nearby": [], "available": True},
        {"number": "902", "capacity": 4, "floor": 9, "near_lift": False,
         "nearby": [], "available": True},
    ]
    # 1 guest fits exactly in 901 (family C, size 1)
    guests_1 = [
        {"guestID": "g1", "name": "C One", "family": "FamC", "needs_room": "yes",
         "needs_vehicle": "no", "locked": False, "checked_in": False,
         "elder": False, "wheelchair": False, "relative": False, "wishes": []},
    ]
    body = json.loads(_get(_setup(guests=guests_1, rooms=rooms_1cap))["body"])
    with_space = body["rooms"]["rooms_with_space"]
    # 901 has cap 1, assigned 1 → no space; 902 has cap 4, assigned 0 → has space
    assert "902" in with_space
    # 901 should NOT be listed (full)
    assert "901" not in with_space


def test_no_guests_means_zero_assigned_and_full_empty_beds():
    body = json.loads(_get(_setup(guests=[]))["body"])
    r = body["rooms"]
    assert r["total_assigned"] == 0
    assert r["empty_beds"]     == r["total_capacity"]


# ── by_floor breakdown ────────────────────────────────────────────────────────

def test_by_floor_contains_all_floors():
    # ROOMS has floors 1 and 2
    body = json.loads(_get(_setup())["body"])
    floors = set(body["rooms"]["by_floor"].keys())
    assert "1" in floors
    assert "2" in floors


def test_by_floor_capacity_sums_correctly():
    # floor 1: rooms 101(4) + 102(2) = 6; floor 2: 201(4) = 4
    body = json.loads(_get(_setup())["body"])
    bf = body["rooms"]["by_floor"]
    assert bf["1"]["capacity"] == 6
    assert bf["2"]["capacity"] == 4


def test_by_floor_empty_equals_capacity_minus_assigned():
    body = json.loads(_get(_setup())["body"])
    for fl, data in body["rooms"]["by_floor"].items():
        assert data["empty"] == data["capacity"] - data["assigned"], \
            f"floor {fl}: empty mismatch"


# ── vehicles arithmetic ───────────────────────────────────────────────────────

def test_total_seats_sums_all_vehicles():
    # Car A(6) + Car B(4) + Car C(4) = 14
    body = json.loads(_get(_setup())["body"])
    assert body["vehicles"]["total_seats"] == 14


def test_car_list_length_matches_vehicle_count():
    body = json.loads(_get(_setup())["body"])
    assert len(body["vehicles"]["cars"]) == len(VEHICLES)


def test_car_available_flag_preserved():
    body = json.loads(_get(_setup())["body"])
    cars = {c["name"]: c for c in body["vehicles"]["cars"]}
    assert cars["Car A"]["available"] is True
    assert cars["Car C"]["available"] is False


def test_car_available_from_preserved():
    body = json.loads(_get(_setup())["body"])
    cars = {c["name"]: c for c in body["vehicles"]["cars"]}
    assert cars["Car A"]["available_from"] == "13:00"
    assert cars["Car B"]["available_from"] == "17:00"


def test_no_vehicles_gives_zero_total_seats():
    body = json.loads(_get(_setup(vehicles=[]))["body"])
    assert body["vehicles"]["total_seats"] == 0
    assert body["vehicles"]["cars"] == []


# ── CORS ─────────────────────────────────────────────────────────────────────

def test_summary_cors_header():
    resp = _get(_setup())
    assert resp["headers"]["Access-Control-Allow-Origin"] == "*"
    assert "DELETE" in resp["headers"]["Access-Control-Allow-Methods"]


# ── full wedding fixture ──────────────────────────────────────────────────────

def test_summary_full_wedding_fixture():
    """Smoke test: summary over real demo data produces consistent numbers."""
    data = json.loads((ROOT / "demo" / "wedding.json").read_text())
    lf = _setup(
        guests   = data["guests"],
        rooms    = data["rooms"],
        vehicles = data["vehicles"],
    )
    body = json.loads(_get(lf)["body"])
    r = body["rooms"]
    v = body["vehicles"]

    # Sanity: totals are consistent
    assert r["empty_beds"] == r["total_capacity"] - r["total_assigned"]
    assert r["total_capacity"] == sum(
        d["capacity"] for d in r["by_floor"].values()
    )
    assert v["total_seats"] == sum(c["seats"] for c in v["cars"])
    assert len(v["cars"]) == len(data["vehicles"])
