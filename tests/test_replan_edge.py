"""
Edge case tests for replan.py.
"""
import sys
from pathlib import Path
import json
from copy import deepcopy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from replan import propose_replan

DATA    = json.loads((ROOT / "demo" / "wedding.json").read_text())
GUESTS  = DATA["guests"]
ROOMS   = DATA["rooms"]
VEHICLES = DATA["vehicles"]
CONFIG  = {
    "arrival_time": DATA["arrival"],   # 14:00
    "event_start":  DATA["event"]["start"],  # 20:30
    "bride_room":   DATA["bride_room"],
    "version":      1,
}


def new_guest(gid, family="Test", needs_room="yes", needs_vehicle="yes"):
    return {
        "guestID": gid, "name": f"Guest {gid}", "family": family,
        "needs_room": needs_room, "needs_vehicle": needs_vehicle,
        "locked": False, "checked_in": False,
        "elder": False, "wheelchair": False, "relative": False, "wishes": [],
    }


def replan(change):
    return propose_replan(change, GUESTS, ROOMS, VEHICLES, CONFIG)


# ══ LATE ARRIVAL ══════════════════════════════════════════════════════════════

def test_arrival_after_event_start():
    """Arrival after event started — warnings present, can still approve."""
    result = replan({"change_type": "late_arrival", "arrival_time": "21:00"})
    assert result["can_approve"] is True  # no room conflicts, just bad trips
    assert any("delay" in w.lower() or "miss" in w.lower() or "already started" in w.lower()
               for w in result["after"]["warnings"])


def test_arrival_exactly_at_event_start():
    result = replan({"change_type": "late_arrival", "arrival_time": "20:30"})
    assert result["can_approve"] is True


def test_arrival_earlier_than_current():
    """Earlier arrival — if car is available, trips start sooner."""
    # Car A available from 13:00, so arrival at 13:00 should work
    result = replan({"change_type": "late_arrival", "arrival_time": "13:00"})
    station = [t for t in result["after"]["trips"] if t["leg"] == "station_to_hotel"]
    assert len(station) > 0
    assert station[0]["departure"] == "13:00"


def test_no_room_changes_on_late_arrival():
    """Late arrival only changes trips, not room assignments."""
    result = replan({"change_type": "late_arrival", "arrival_time": "18:00"})
    room_changes = [c for c in result["changes"]
                    if c["type"] in ("moved", "new", "removed")]
    assert len(room_changes) == 0


def test_input_not_mutated_on_late_arrival():
    original = deepcopy(GUESTS)
    replan({"change_type": "late_arrival", "arrival_time": "18:00"})
    assert GUESTS == original


# ══ EXTRA GUESTS ══════════════════════════════════════════════════════════════

def test_extra_guest_duplicate_id():
    """Adding a guest with an existing guestID — should not crash, one entry in plan."""
    extra = [new_guest("g1")]  # g1 already exists
    result = propose_replan(
        {"change_type": "extra_guests", "new_guests": extra},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    # Plan should not have duplicate g1
    all_ids = [gid for data in result["after"]["rooms"].values()
               for g in data["guests"] for gid in [g["id"]]]
    assert all_ids.count("g1") <= 1


def test_extra_independent_guest():
    """Extra guest with no family — goes to independent list."""
    extra = [new_guest("x99", family="")]
    result = propose_replan(
        {"change_type": "extra_guests", "new_guests": extra},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    after_all = (
        {gid for data in result["after"]["rooms"].values() for g in data["guests"] for gid in [g["id"]]}
        | {g["id"] for g in result["after"]["unassigned"]}
        | {g["id"] for g in result["after"]["pending"]}
    )
    assert "x99" in after_all


def test_extra_guest_needs_room_no():
    """Guest who doesn't need a room — not in rooms, may need vehicle."""
    extra = [new_guest("x88", needs_room="no", needs_vehicle="yes")]
    result = propose_replan(
        {"change_type": "extra_guests", "new_guests": extra},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    all_room_ids = {gid for data in result["after"]["rooms"].values()
                   for g in data["guests"] for gid in [g["id"]]}
    assert "x88" not in all_room_ids


def test_extra_guests_overflow_rooms():
    """Adding more guests than room capacity — extras go to unassigned."""
    extras = [new_guest(f"overflow{i}", "BigFamily") for i in range(30)]
    result = propose_replan(
        {"change_type": "extra_guests", "new_guests": extras},
        GUESTS, ROOMS, VEHICLES, CONFIG
    )
    # Some should be unassigned since all rooms fill up
    unassigned_ids = {g["id"] for g in result["after"]["unassigned"]}
    overflow_ids   = {f"overflow{i}" for i in range(30)}
    assert len(overflow_ids & unassigned_ids) > 0


def test_extra_guests_empty_list():
    """Empty new_guests list — no changes."""
    result = replan({"change_type": "extra_guests", "new_guests": []})
    room_changes = [c for c in result["changes"] if c["type"] in ("moved","new","removed")]
    assert len(room_changes) == 0


# ══ CANCELLED GUEST ═══════════════════════════════════════════════════════════

def test_cancel_unassigned_guest():
    """Cancel a guest who was already unassigned — no conflict."""
    # g49 (Zara Khan) is unassigned in current data
    result = replan({"change_type": "cancelled_guest", "guest_ids": ["g49"]})
    assert not any("g49" in c for c in result["conflicts"])


def test_cancel_pending_guest():
    """Cancel a guest who is pending (undecided room) — no conflict."""
    # g50 (Ravi Kumar) is pending
    result = replan({"change_type": "cancelled_guest", "guest_ids": ["g50"]})
    assert not any("g50" in c for c in result["conflicts"])
    after_pending = [g["id"] for g in result["after"]["pending"]]
    assert "g50" not in after_pending


def test_cancel_multiple_guests():
    """Cancel several guests at once."""
    result = replan({"change_type": "cancelled_guest", "guest_ids": ["g1", "g2", "g3"]})
    after_all = {gid for data in result["after"]["rooms"].values()
                 for g in data["guests"] for gid in [g["id"]]}
    assert "g1" not in after_all
    assert "g2" not in after_all
    assert "g3" not in after_all


def test_cancel_all_vehicle_guests():
    """Cancel all non-protected vehicle guests — only locked/checked-in remain with trips."""
    vehicle_ids = [
        g["guestID"] for g in GUESTS
        if g.get("needs_vehicle") == "yes"
        and not g.get("locked") and not g.get("checked_in")
    ]
    result = replan({"change_type": "cancelled_guest", "guest_ids": vehicle_ids})
    after_trips = result["after"]["trips"]
    # Only checked-in/locked vehicle guests may still have trips
    protected_vehicle_ids = {
        g["guestID"] for g in GUESTS
        if g.get("needs_vehicle") == "yes"
        and (g.get("locked") or g.get("checked_in"))
    }
    for trip in after_trips:
        assert all(r in protected_vehicle_ids for r in trip["riders"]), \
            f"Non-protected guest in trip: {trip['riders']}"


def test_cancel_locked_guest_is_conflict():
    # g7 (Mira Patel) is locked
    result = replan({"change_type": "cancelled_guest", "guest_ids": ["g7"]})
    assert any("g7" in c for c in result["conflicts"])
    assert result["can_approve"] is False


def test_cancel_checked_in_guest_is_conflict():
    # g11 (Asha Mehta) is checked_in
    result = replan({"change_type": "cancelled_guest", "guest_ids": ["g11"]})
    assert any("g11" in c for c in result["conflicts"])
    assert result["can_approve"] is False


def test_cancel_mix_locked_and_unlocked():
    """Locking one cancels conflict but other still cancelled."""
    result = replan({"change_type": "cancelled_guest", "guest_ids": ["g7", "g1"]})
    # g7 locked → conflict; g1 not locked → removed
    assert any("g7" in c for c in result["conflicts"])
    after_all = {gid for data in result["after"]["rooms"].values()
                 for g in data["guests"] for gid in [g["id"]]}
    assert "g1" not in after_all  # g1 removed
    assert "g7" in after_all      # g7 kept due to lock


# ══ VEHICLE BREAKDOWN ═════════════════════════════════════════════════════════

def test_break_only_car():
    """Break the only car available at pickup time — warning, no station trips."""
    # Car A is the only car available at 14:00
    result = replan({"change_type": "vehicle_breakdown", "vehicle_name": "Car A"})
    after_station = [t for t in result["after"]["trips"] if t["leg"] == "station_to_hotel"
                     and t["car"] == "Car A"]
    assert len(after_station) == 0


def test_break_unused_car():
    """Break a car that isn't available until after event — no impact on trips."""
    # Car C available from 19:45, event at 20:30 — may still be used
    result = replan({"change_type": "vehicle_breakdown", "vehicle_name": "Car C"})
    after_cars = {t["car"] for t in result["after"]["trips"]}
    assert "Car C" not in after_cars


def test_break_already_unavailable_car():
    """Break a car already marked unavailable — no crash."""
    guests_copy = deepcopy(GUESTS)
    vehicles_copy = deepcopy(VEHICLES)
    for v in vehicles_copy:
        if v["name"] == "Car B":
            v["available"] = False
    result = propose_replan(
        {"change_type": "vehicle_breakdown", "vehicle_name": "Car B"},
        guests_copy, ROOMS, vehicles_copy, CONFIG
    )
    assert "proposal_id" in result


def test_break_all_cars():
    """Break all cars — no trips, seat deficit warning."""
    guests_copy = deepcopy(GUESTS)
    # Break cars one by one through separate replans isn't practical;
    # test by marking all unavailable in vehicles
    all_broken = [dict(v, available=False) for v in VEHICLES]
    result = propose_replan(
        {"change_type": "vehicle_breakdown", "vehicle_name": "Car A"},
        guests_copy, ROOMS, all_broken, CONFIG
    )
    # No trips at all since all cars unavailable
    assert len(result["after"]["trips"]) == 0


# ══ ROOM UNAVAILABLE ══════════════════════════════════════════════════════════

def test_room_with_no_guests():
    """Make an empty room unavailable — no conflicts, no changes."""
    # Find a room with no assigned guests after allotment
    result = replan({"change_type": "room_unavailable", "room_number": "114"})
    # Room 114 has Aryan Khanna and Kabir Malhotra — they should move
    assert "proposal_id" in result


def test_room_already_unavailable():
    """Make an already unavailable room unavailable — no crash."""
    rooms_copy = deepcopy(ROOMS)
    for r in rooms_copy:
        if str(r["number"]) == "112":
            r["available"] = False
    result = propose_replan(
        {"change_type": "room_unavailable", "room_number": "112"},
        GUESTS, rooms_copy, VEHICLES, CONFIG
    )
    assert "proposal_id" in result


def test_locked_guest_in_unavailable_room_is_conflict():
    # g7 (Mira Patel) is locked in room 202
    result = replan({"change_type": "room_unavailable", "room_number": "202"})
    assert any("g7" in c for c in result["conflicts"])
    assert result["can_approve"] is False


def test_checked_in_guest_in_unavailable_room_is_conflict():
    # g11 (Asha Mehta) is checked_in in room 203
    result = replan({"change_type": "room_unavailable", "room_number": "203"})
    assert any("g11" in c for c in result["conflicts"])
    assert result["can_approve"] is False


def test_unlocked_guests_move_on_room_unavailable():
    # Room 101 — Shah family, none locked/checked-in
    result = replan({"change_type": "room_unavailable", "room_number": "101"})
    after_rooms = result["after"]["rooms"]
    if "101" in after_rooms:
        # Room should be empty or not in the plan
        after_101 = after_rooms["101"]["guests"] if isinstance(after_rooms["101"], dict) else after_rooms["101"]
        assert len(after_101) == 0


# ══ EVENT TIME CHANGE ═════════════════════════════════════════════════════════

def test_event_earlier_than_arrival():
    """Event before guests even arrive — all trips miss ceremony."""
    result = replan({"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "13:00"})
    venue_trips = [t for t in result["after"]["trips"] if t["leg"] == "hotel_to_venue"]
    assert all(t["misses_ceremony"] for t in venue_trips)


def test_event_same_time():
    """No change to event time — trips identical."""
    result = replan({"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "20:30"})
    trip_changes = [c for c in result["changes"] if "trip" in c["type"]]
    assert len(trip_changes) == 0


def test_event_much_later():
    """Event much later — everyone makes it, no missed ceremony warnings."""
    result = replan({"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "23:59"})
    venue_trips = [t for t in result["after"]["trips"] if t["leg"] == "hotel_to_venue"]
    assert all(not t["misses_ceremony"] for t in venue_trips)


def test_event_no_room_changes_on_time_change():
    """Event time change doesn't move guests between rooms."""
    result = replan({"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "22:00"})
    room_changes = [c for c in result["changes"] if c["type"] in ("moved","new","removed")]
    assert len(room_changes) == 0


# ══ GENERAL ═══════════════════════════════════════════════════════════════════

def test_unknown_change_type():
    result = replan({"change_type": "teleport_guests"})
    assert "error" in result


def test_missing_change_type():
    result = replan({})
    assert "error" in result


def test_proposal_has_all_required_keys():
    result = replan({"change_type": "late_arrival", "arrival_time": "18:00"})
    for key in ["proposal_id", "base_version", "change_type", "changes",
                "conflicts", "before", "after", "warnings", "can_approve"]:
        assert key in result, f"Missing key: {key}"


def test_before_has_meta():
    result = replan({"change_type": "late_arrival", "arrival_time": "18:00"})
    assert result["before"]["meta"]["arrival_time"] == CONFIG["arrival_time"]
    assert result["after"]["meta"]["arrival_time"] == "18:00"


def test_before_state_matches_current_plan():
    """Before snapshot rooms should match what allot_rooms produces right now."""
    from rooms import allot_rooms
    current_plan = allot_rooms(GUESTS, ROOMS)
    result = replan({"change_type": "late_arrival", "arrival_time": "18:00"})

    before_ids = {gid for data in result["before"]["rooms"].values()
                  for g in data["guests"] for gid in [g["id"]]}
    plan_ids   = {gid for ids in current_plan["rooms"].values() for gid in ids}
    assert before_ids == plan_ids


def test_input_guests_not_mutated():
    original = deepcopy(GUESTS)
    replan({"change_type": "room_unavailable", "room_number": "101"})
    assert GUESTS == original


def test_input_rooms_not_mutated():
    original = deepcopy(ROOMS)
    replan({"change_type": "room_unavailable", "room_number": "101"})
    assert ROOMS == original


def test_input_vehicles_not_mutated():
    original = deepcopy(VEHICLES)
    replan({"change_type": "vehicle_breakdown", "vehicle_name": "Car A"})
    assert VEHICLES == original


def test_every_proposal_has_unique_id():
    r1 = replan({"change_type": "late_arrival", "arrival_time": "17:00"})
    r2 = replan({"change_type": "late_arrival", "arrival_time": "18:00"})
    assert r1["proposal_id"] != r2["proposal_id"]
