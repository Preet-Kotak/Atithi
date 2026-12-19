"""
Tests for CRUD endpoints added in K1.
All DynamoDB calls are mocked — no AWS credentials needed.
"""
import sys
import json
from pathlib import Path
from decimal import Decimal
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


# ── helpers ───────────────────────────────────────────────────────────────────

def _event(method, path, body=None):
    """Build a minimal Lambda proxy event."""
    return {
        "httpMethod": method,
        "rawPath": path,
        "path": path,
        "body": json.dumps(body) if body is not None else None,
        "requestContext": {"http": {"method": method}},
    }


def _mock_scan(items):
    """Return a mock whose .scan() gives back the supplied items (already fix()-clean)."""
    table = MagicMock()
    # Simulate DynamoDB returning Decimal where numbers live
    def _dec(obj):
        if isinstance(obj, int):
            return Decimal(obj)
        if isinstance(obj, dict):
            return {k: _dec(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_dec(i) for i in obj]
        return obj
    table.scan.return_value = {"Items": [_dec(i) for i in items]}
    return table


SAMPLE_GUEST = {
    "guestID": "g1", "name": "Neha Shah", "family": "Shah",
    "needs_room": "yes", "needs_vehicle": "yes", "room": "101",
    "locked": False, "checked_in": False, "elder": False,
    "wheelchair": False, "relative": False, "wishes": [],
    "gender": "", "sharing_preference": "", "near_family": "",
}

LOCKED_GUEST = {**SAMPLE_GUEST, "guestID": "g2", "name": "Mira Patel",
                "locked": True, "checked_in": False}

CHECKED_IN_GUEST = {**SAMPLE_GUEST, "guestID": "g3", "name": "Asha Mehta",
                    "locked": False, "checked_in": True}

SAMPLE_ROOM = {
    "number": "101", "capacity": 6, "floor": 1,
    "near_lift": False, "nearby": ["102"], "available": True,
}

SAMPLE_VEHICLE = {
    "name": "Car A", "seats": 6, "available": True, "available_from": "13:00",
}

SAMPLE_CONFIG = [
    {"key": "arrival_time", "value": "14:00"},
    {"key": "event_start",  "value": "20:30"},
    {"key": "event_name",   "value": "Sangeet"},
    {"key": "event_place",  "value": "Rose Garden"},
    {"key": "bride_room",   "value": "105"},
    {"key": "version",      "value": "1"},
]


def _make_handler(guests=None, rooms=None, vehicles=None, config=None):
    """
    Import lambda_handler with all four DynamoDB table attributes patched.
    Returns the handler function.
    """
    import importlib
    import lambda_function as lf

    lf.guests_table   = _mock_scan(guests   or [SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan(rooms    or [SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan(vehicles or [SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(config   or SAMPLE_CONFIG)
    # proposals_table is not exercised in K1 — just prevent network calls
    lf.proposals_table = MagicMock()

    return lf.lambda_handler


# ═══════════════════════════════════════════════════════════════════════════════
# OPTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def test_options_returns_200_with_cors():
    handler = _make_handler()
    resp = handler(_event("OPTIONS", "/guests"), None)
    assert resp["statusCode"] == 200
    assert resp["headers"]["Access-Control-Allow-Origin"] == "*"
    assert "DELETE" in resp["headers"]["Access-Control-Allow-Methods"]


# ═══════════════════════════════════════════════════════════════════════════════
# GET /guests
# ═══════════════════════════════════════════════════════════════════════════════

def test_get_guests_returns_list():
    handler = _make_handler()
    resp = handler(_event("GET", "/guests"), None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert "guests" in body
    assert body["guests"][0]["guestID"] == "g1"


def test_get_guests_cors_header():
    handler = _make_handler()
    resp = handler(_event("GET", "/guests"), None)
    assert resp["headers"]["Access-Control-Allow-Origin"] == "*"


# ═══════════════════════════════════════════════════════════════════════════════
# POST /guests
# ═══════════════════════════════════════════════════════════════════════════════

def test_post_guest_creates_and_returns_guest():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()
    # put_item should not raise
    lf.guests_table.put_item = MagicMock()

    resp = lf.lambda_handler(
        _event("POST", "/guests", {"name": "Ravi Shah", "family": "Shah",
                                   "needs_room": "yes", "needs_vehicle": "yes"}),
        None,
    )
    assert resp["statusCode"] == 201
    body = json.loads(resp["body"])
    assert body["guest"]["name"] == "Ravi Shah"
    assert body["guest"]["guestID"] == "g2"   # next after existing g1
    lf.guests_table.put_item.assert_called_once()


def test_post_guest_missing_name_returns_400():
    handler = _make_handler()
    resp = handler(_event("POST", "/guests", {"family": "Shah"}), None)
    assert resp["statusCode"] == 400
    assert "name" in json.loads(resp["body"])["error"].lower()


def test_post_guest_invalid_json_returns_400():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    bad_event = _event("POST", "/guests")
    bad_event["body"] = "{not valid json"
    resp = lf.lambda_handler(bad_event, None)
    assert resp["statusCode"] == 400


# ═══════════════════════════════════════════════════════════════════════════════
# PUT /guests/{guestID}
# ═══════════════════════════════════════════════════════════════════════════════

def test_put_guest_updates_field():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    from decimal import Decimal
    # get_item returns a Decimal-flavoured copy (mimicking DynamoDB)
    lf.guests_table.get_item = MagicMock(return_value={
        "Item": {**SAMPLE_GUEST, "checked_in": False}
    })
    lf.guests_table.put_item = MagicMock()

    resp = lf.lambda_handler(
        _event("PUT", "/guests/g1", {"checked_in": True}),
        None,
    )
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["guest"]["checked_in"] is True
    assert body["guest"]["guestID"] == "g1"   # guestID preserved


def test_put_guest_not_found_returns_404():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.guests_table.get_item = MagicMock(return_value={})   # no "Item" key
    resp = lf.lambda_handler(
        _event("PUT", "/guests/g99", {"name": "Ghost"}),
        None,
    )
    assert resp["statusCode"] == 404


def test_put_guest_cannot_change_guest_id():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.guests_table.get_item = MagicMock(return_value={"Item": dict(SAMPLE_GUEST)})
    lf.guests_table.put_item = MagicMock()

    resp = lf.lambda_handler(
        _event("PUT", "/guests/g1", {"guestID": "hacked", "name": "New Name"}),
        None,
    )
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["guest"]["guestID"] == "g1"


# ═══════════════════════════════════════════════════════════════════════════════
# DELETE /guests/{guestID}
# ═══════════════════════════════════════════════════════════════════════════════

def test_delete_guest_succeeds():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.guests_table.get_item   = MagicMock(return_value={"Item": dict(SAMPLE_GUEST)})
    lf.guests_table.delete_item = MagicMock()

    resp = lf.lambda_handler(_event("DELETE", "/guests/g1"), None)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["deleted"] == "g1"
    lf.guests_table.delete_item.assert_called_once_with(Key={"guestID": "g1"})


def test_delete_locked_guest_returns_400():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([LOCKED_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.guests_table.get_item = MagicMock(return_value={"Item": dict(LOCKED_GUEST)})
    resp = lf.lambda_handler(_event("DELETE", "/guests/g2"), None)
    assert resp["statusCode"] == 400
    assert "locked" in json.loads(resp["body"])["error"].lower()


def test_delete_checked_in_guest_returns_400():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([CHECKED_IN_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.guests_table.get_item = MagicMock(return_value={"Item": dict(CHECKED_IN_GUEST)})
    resp = lf.lambda_handler(_event("DELETE", "/guests/g3"), None)
    assert resp["statusCode"] == 400
    assert "checked" in json.loads(resp["body"])["error"].lower()


def test_delete_guest_not_found_returns_404():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.guests_table.get_item = MagicMock(return_value={})
    resp = lf.lambda_handler(_event("DELETE", "/guests/g99"), None)
    assert resp["statusCode"] == 404


# ═══════════════════════════════════════════════════════════════════════════════
# GET /rooms
# ═══════════════════════════════════════════════════════════════════════════════

def test_get_rooms_returns_list():
    handler = _make_handler()
    resp = handler(_event("GET", "/rooms"), None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert "rooms" in body
    assert body["rooms"][0]["number"] == "101"


# ═══════════════════════════════════════════════════════════════════════════════
# POST /rooms
# ═══════════════════════════════════════════════════════════════════════════════

def test_post_room_creates_and_returns_room():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()
    lf.rooms_table.put_item = MagicMock()

    resp = lf.lambda_handler(
        _event("POST", "/rooms", {"number": "201", "capacity": 4, "floor": 2}),
        None,
    )
    assert resp["statusCode"] == 201
    body = json.loads(resp["body"])
    assert body["room"]["number"] == "201"
    assert body["room"]["capacity"] == 4
    lf.rooms_table.put_item.assert_called_once()


def test_post_room_missing_number_returns_400():
    handler = _make_handler()
    resp = handler(_event("POST", "/rooms", {"capacity": 4}), None)
    assert resp["statusCode"] == 400


# ═══════════════════════════════════════════════════════════════════════════════
# PUT /rooms/{number}
# ═══════════════════════════════════════════════════════════════════════════════

def test_put_room_updates_capacity():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.rooms_table.get_item = MagicMock(return_value={"Item": dict(SAMPLE_ROOM)})
    lf.rooms_table.put_item = MagicMock()

    resp = lf.lambda_handler(
        _event("PUT", "/rooms/101", {"capacity": 8}),
        None,
    )
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["room"]["capacity"] == 8
    assert body["room"]["number"] == "101"


def test_put_room_not_found_returns_404():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.rooms_table.get_item = MagicMock(return_value={})
    resp = lf.lambda_handler(_event("PUT", "/rooms/999", {"capacity": 4}), None)
    assert resp["statusCode"] == 404


# ═══════════════════════════════════════════════════════════════════════════════
# GET /vehicles
# ═══════════════════════════════════════════════════════════════════════════════

def test_get_vehicles_returns_list():
    handler = _make_handler()
    resp = handler(_event("GET", "/vehicles"), None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert "vehicles" in body
    assert body["vehicles"][0]["name"] == "Car A"


# ═══════════════════════════════════════════════════════════════════════════════
# POST /vehicles
# ═══════════════════════════════════════════════════════════════════════════════

def test_post_vehicle_creates_and_returns_vehicle():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()
    lf.vehicles_table.put_item = MagicMock()

    resp = lf.lambda_handler(
        _event("POST", "/vehicles", {"name": "Van D", "seats": 8, "available_from": "10:00"}),
        None,
    )
    assert resp["statusCode"] == 201
    body = json.loads(resp["body"])
    assert body["vehicle"]["name"] == "Van D"
    assert body["vehicle"]["seats"] == 8
    lf.vehicles_table.put_item.assert_called_once()


def test_post_vehicle_missing_name_returns_400():
    handler = _make_handler()
    resp = handler(_event("POST", "/vehicles", {"seats": 4}), None)
    assert resp["statusCode"] == 400


# ═══════════════════════════════════════════════════════════════════════════════
# PUT /vehicles/{name}
# ═══════════════════════════════════════════════════════════════════════════════

def test_put_vehicle_updates_availability():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.vehicles_table.get_item = MagicMock(return_value={"Item": dict(SAMPLE_VEHICLE)})
    lf.vehicles_table.put_item = MagicMock()

    resp = lf.lambda_handler(
        _event("PUT", "/vehicles/Car A", {"available": False}),
        None,
    )
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["vehicle"]["available"] is False
    assert body["vehicle"]["name"] == "Car A"


def test_put_vehicle_not_found_returns_404():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])
    lf.config_table   = _mock_scan(SAMPLE_CONFIG)
    lf.proposals_table = MagicMock()

    lf.vehicles_table.get_item = MagicMock(return_value={})
    resp = lf.lambda_handler(_event("PUT", "/vehicles/Van Z", {"seats": 2}), None)
    assert resp["statusCode"] == 404


# ═══════════════════════════════════════════════════════════════════════════════
# GET /config
# ═══════════════════════════════════════════════════════════════════════════════

def test_get_config_returns_key_value_dict():
    handler = _make_handler()
    resp = handler(_event("GET", "/config"), None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert "config" in body
    assert body["config"]["arrival_time"] == "14:00"
    assert body["config"]["event_start"] == "20:30"


# ═══════════════════════════════════════════════════════════════════════════════
# PUT /config
# ═══════════════════════════════════════════════════════════════════════════════

def test_put_config_updates_key():
    import lambda_function as lf
    lf.guests_table   = _mock_scan([SAMPLE_GUEST])
    lf.rooms_table    = _mock_scan([SAMPLE_ROOM])
    lf.vehicles_table = _mock_scan([SAMPLE_VEHICLE])

    # Mutable list so the scan after put_item reflects the update
    config_items_store = list(SAMPLE_CONFIG)
    config_mock = MagicMock()

    def _scan():
        return {"Items": config_items_store}

    def _put(Item):
        # Upsert by key
        for i, row in enumerate(config_items_store):
            if row["key"] == Item["key"]:
                config_items_store[i] = Item
                return
        config_items_store.append(Item)

    config_mock.scan.side_effect = _scan
    config_mock.put_item.side_effect = _put
    lf.config_table = config_mock
    lf.proposals_table = MagicMock()

    resp = lf.lambda_handler(
        _event("PUT", "/config", {"arrival_time": "15:00"}),
        None,
    )
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["config"]["arrival_time"] == "15:00"
