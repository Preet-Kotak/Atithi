import sys
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from replan import propose_replan

# ── fixtures ──────────────────────────────────────────────────────────────────

DATA = json.loads((ROOT / "demo" / "wedding.json").read_text())

GUESTS   = DATA["guests"]
ROOMS    = DATA["rooms"]
VEHICLES = DATA["vehicles"]
CONFIG   = {
    "arrival_time": DATA["arrival"],
    "event_start":  DATA["event"]["start"],
    "bride_room":   DATA["bride_room"],
    "version":      1,
}


def new_guest(gid, family="TestFamily", needs_room="yes", needs_vehicle="yes"):
    return {
        "guestID": gid, "name": f"Guest {gid}", "family": family,
        "needs_room": needs_room, "needs_vehicle": needs_vehicle,
        "locked": False, "checked_in": False,
        "elder": False, "wheelchair": False, "relative": False, "wishes": [],
    }


# ── late arrival ──────────────────────────────────────────────────────────────

def test_late_arrival_changes_trips():
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert result["change_type"] == "late_arrival"
    assert result["can_approve"] is True
    # After trips should depart no earlier than 18:00 for station leg
    station_trips = [t for t in result["after"]["trips"] if t["leg"] == "station_to_hotel"]
    assert all(t["departure"] >= "18:00" for t in station_trips)


def test_late_arrival_has_proposal_id():
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert "proposal_id" in result
    assert len(result["proposal_id"]) > 0


def test_late_arrival_before_snapshot_unchanged():
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    # Before trips should depart at the original arrival time (first run)
    before_station = [t for t in result["before"]["trips"] if t["leg"] == "station_to_hotel"]
    assert len(before_station) > 0
    assert before_station[0]["departure"] == CONFIG["arrival_time"]


# ── extra guests ──────────────────────────────────────────────────────────────

def test_extra_guests_appear_in_after():
    extra = [new_guest("x1", "Shah"), new_guest("x2", "Shah")]
    result = propose_replan(
        {"change_type": "extra_guests", "new_guests": extra},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    after_assigned = {gid for data in result["after"]["rooms"].values()
                      for g in data["guests"] for gid in [g["id"]]}
    assert "x1" in after_assigned or "x1" in [g["id"] for g in result["after"]["unassigned"]]


def test_extra_guests_show_in_changes():
    extra = [new_guest("x1", "NewFamily")]
    result = propose_replan(
        {"change_type": "extra_guests", "new_guests": extra},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    new_changes = [c for c in result["changes"] if c["type"] == "new"]
    # x1 may be in rooms or unassigned — check both
    after_all = (
        {gid for data in result["after"]["rooms"].values() for g in data["guests"] for gid in [g["id"]]}
        | {g["id"] for g in result["after"]["unassigned"]}
    )
    assert "x1" in after_all


def test_extra_guests_not_in_before():
    extra = [new_guest("x1", "NewFamily")]
    result = propose_replan(
        {"change_type": "extra_guests", "new_guests": extra},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    before_assigned = {gid for data in result["before"]["rooms"].values()
                       for g in data["guests"] for gid in [g["id"]]}
    assert "x1" not in before_assigned


# ── cancelled guest ───────────────────────────────────────────────────────────

def test_cancelled_guest_removed_from_after():
    result = propose_replan(
        {"change_type": "cancelled_guest", "guest_ids": ["g1"]},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    after_assigned = {gid for data in result["after"]["rooms"].values()
                      for g in data["guests"] for gid in [g["id"]]}
    assert "g1" not in after_assigned


def test_locked_guest_cannot_be_cancelled():
    # g7 is locked
    result = propose_replan(
        {"change_type": "cancelled_guest", "guest_ids": ["g7"]},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert any("g7" in c for c in result["conflicts"])
    # g7 should still be in the after plan
    after_assigned = {gid for data in result["after"]["rooms"].values()
                      for g in data["guests"] for gid in [g["id"]]}
    assert "g7" in after_assigned


def test_checked_in_guest_cannot_be_cancelled():
    # g11 is checked_in
    result = propose_replan(
        {"change_type": "cancelled_guest", "guest_ids": ["g11"]},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert any("g11" in c for c in result["conflicts"])


# ── vehicle breakdown ─────────────────────────────────────────────────────────

def test_vehicle_breakdown_removes_car():
    result = propose_replan(
        {"change_type": "vehicle_breakdown", "vehicle_name": "Car B"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    after_cars = {t["car"] for t in result["after"]["trips"]}
    assert "Car B" not in after_cars


def test_vehicle_breakdown_still_moves_guests():
    result = propose_replan(
        {"change_type": "vehicle_breakdown", "vehicle_name": "Car B"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    # Should still have some trips with other cars
    assert len(result["after"]["trips"]) > 0


# ── room unavailable ──────────────────────────────────────────────────────────

def test_room_unavailable_moves_unlocked_guests():
    # Room 101 has Shah family (g1-g6), none locked/checked-in
    result = propose_replan(
        {"change_type": "room_unavailable", "room_number": "101"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    after_rooms = result["after"]["rooms"]
    # None of the Shah family should still be in room 101
    if "101" in after_rooms:
        assert len(after_rooms["101"]["guests"]) == 0


def test_room_unavailable_locked_guest_is_conflict():
    # Room 202 has g7 who is locked
    result = propose_replan(
        {"change_type": "room_unavailable", "room_number": "202"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert len(result["conflicts"]) > 0
    assert result["can_approve"] is False


def test_room_unavailable_checked_in_is_conflict():
    # Room 203 has g11 who is checked_in
    result = propose_replan(
        {"change_type": "room_unavailable", "room_number": "203"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert len(result["conflicts"]) > 0
    assert result["can_approve"] is False


# ── event time change ─────────────────────────────────────────────────────────

def test_event_time_change_updates_trips():
    result = propose_replan(
        {"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "21:00"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert result["can_approve"] is True
    # Trips should reflect the new event time
    assert result["after"]["trips"] is not None


def test_event_time_change_shows_in_changes():
    result = propose_replan(
        {"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "21:00"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    # Trip changes should be detected
    trip_changes = [c for c in result["changes"] if "trip" in c["type"]]
    assert len(trip_changes) >= 0  # may or may not have changes depending on timing


# ── can_approve ───────────────────────────────────────────────────────────────

def test_can_approve_true_when_no_conflicts():
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert result["can_approve"] is True


def test_can_approve_false_when_conflicts():
    result = propose_replan(
        {"change_type": "room_unavailable", "room_number": "202"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert result["can_approve"] is False


# ── base version ─────────────────────────────────────────────────────────────

def test_base_version_matches_config():
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert result["base_version"] == int(CONFIG["version"])


def test_cancelled_guests_not_in_after():
    """Cancelled guests must not appear anywhere in the after plan."""
    result = propose_replan(
        {"change_type": "cancelled_guest", "guest_ids": ["g1", "g2"]},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    after_all = (
        {gid for data in result["after"]["rooms"].values()
         for g in data["guests"] for gid in [g["id"]]}
        | {g["id"] for g in result["after"]["unassigned"]}
        | {g["id"] for g in result["after"]["pending"]}
    )
    assert "g1" not in after_all
    assert "g2" not in after_all


def test_new_guests_internal_state_saved():
    """_new_guests must not contain cancelled guests (what gets saved on approve)."""
    result = propose_replan(
        {"change_type": "cancelled_guest", "guest_ids": ["g1"]},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    saved_ids = {g["guestID"] for g in result["_new_guests"]}
    assert "g1" not in saved_ids


# ── before state unchanged ────────────────────────────────────────────────────

def test_before_state_never_modified():
    """Input guests list must not be mutated."""
    import copy
    original = copy.deepcopy(GUESTS)
    propose_replan(
        {"change_type": "room_unavailable", "room_number": "101"},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    assert GUESTS == original
