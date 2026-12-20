"""
Pure replanning engine. No AWS imports or writes.

Takes the current saved state (guests, rooms, vehicles, config) and a change
descriptor, then returns a proposal with before/after diff.

Change types:
  late_arrival       — guests arrive at station later than planned
  extra_guests       — new guests added to the wedding
  cancelled_guest    — guest(s) removed from the wedding
  vehicle_breakdown  — a car becomes unavailable
  room_unavailable   — a room becomes unavailable
  event_time_change  — an event's start time changes

Rules:
  - Locked and checked-in guests are NEVER moved. If their room closes it is
    a conflict, not a move.
  - Minimise moves: keep existing assignments where possible.
  - Try to keep families together. Split only if no single room fits.
  - The replanner works on copies only — never modifies the inputs.
"""

import uuid
from copy import deepcopy
from rooms import allot_rooms
from trips import plan_trips


# ── helpers ──────────────────────────────────────────────────────────────────

def _diff_rooms(before_rooms, after_rooms, before_people, after_people):
    """
    Compare before and after room assignments.
    Returns a list of change dicts per guestID.
    before_rooms and after_rooms are both {room: {guests: [{id,name}], capacity: N}} format.
    """
    changes = []

    def extract_ids(rooms):
        mapping = {}
        for room, data in rooms.items():
            guests = data["guests"] if isinstance(data, dict) and "guests" in data else data
            for g in guests:
                gid = g["id"] if isinstance(g, dict) else g
                mapping[gid] = str(room)
        return mapping

    before_map = extract_ids(before_rooms)
    after_map  = extract_ids(after_rooms)

    all_ids = set(before_map) | set(after_map)
    for gid in all_ids:
        b = before_map.get(gid)
        a = after_map.get(gid)
        if b is None and a is not None:
            changes.append({
                "guestID": gid,
                "type":    "new",
                "room":    a,
                "reason":  "new guest added",
            })
        elif b is not None and a is None:
            changes.append({
                "guestID":   gid,
                "type":      "removed",
                "from_room": b,
                "reason":    "guest cancelled or room unavailable",
            })
        elif b != a:
            changes.append({
                "guestID":   gid,
                "type":      "moved",
                "from_room": b,
                "to_room":   a,
                "reason":    "room unavailable or replanning",
            })

    return changes


def _diff_trips(before_trips, after_trips):
    """
    Compare before and after trip lists.
    Returns changed, added and removed trip summaries.
    """
    changes = []

    def trip_key(t):
        return (t.get("event"), t["leg"], frozenset(t["riders"]))

    if isinstance(before_trips, dict):
        before_trips = [trip for group in before_trips.values() for trip in group]
    if isinstance(after_trips, dict):
        after_trips = [trip for group in after_trips.values() for trip in group]
    before_keys = {trip_key(t): t for t in before_trips}
    after_keys  = {trip_key(t): t for t in after_trips}

    for key, t in after_keys.items():
        if key not in before_keys:
            changes.append({
                "type": "trip_added",
                "leg": t["leg"], "event": t.get("event"),
                "car": t["car"],
                "riders": t["riders"],
                "departure": t["departure"],
                "arrival": t["arrival"],
            })

    for key, t in before_keys.items():
        if key not in after_keys:
            changes.append({
                "type": "trip_removed",
                "leg": t["leg"], "event": t.get("event"),
                "car": t["car"],
                "riders": t["riders"],
                "departure": t["departure"],
                "arrival": t["arrival"],
            })

    # Detect timing changes (same riders, different departure/arrival)
    before_by_riders = {}
    for t in before_trips:
        k = trip_key(t)
        before_by_riders[k] = t

    for t in after_trips:
        k = trip_key(t)
        if k in before_by_riders:
            bt = before_by_riders[k]
            if bt["departure"] != t["departure"] or bt["arrival"] != t["arrival"]:
                changes.append({
                    "type": "trip_changed",
                    "leg": t["leg"], "event": t.get("event"),
                    "car": t["car"],
                    "riders": t["riders"],
                    "old_departure": bt["departure"],
                    "old_arrival":   bt["arrival"],
                    "new_departure": t["departure"],
                    "new_arrival":   t["arrival"],
                    "reason": "arrival time or event time changed",
                })

    return changes


def _enrich_rooms(room_plan, guests):
    """Add capacity info to room plan rooms (matches lambda_function format)."""
    room_cap = {}
    for g in guests:
        pass  # capacity comes from rooms list, not guests
    return room_plan


def _build_plan_snapshot(guests, rooms, vehicles, arrival_time, trip_input,
                         room_capacity_map, bride_room=None, groom_room=None):
    """Run allot_rooms + plan_trips and return a normalised snapshot.
    
    trip_input can be either:
      - a time string (single event_start)
      - a list of event dicts with 'name' and 'start'
    """
    room_plan  = allot_rooms(guests, rooms, bride_room=bride_room, groom_room=groom_room)
    trip_plan  = plan_trips(guests, vehicles, arrival_time, trip_input)

    # Normalise rooms to {room: {guests: [...], capacity: N}}
    normalised_rooms = {}
    for room, ids in room_plan.get("rooms", {}).items():
        normalised_rooms[room] = {
            "guests":   [{"id": gid, "name": next((g.get("name", gid) for g in guests if g["guestID"] == gid), gid)}
                         for gid in ids],
            "capacity": room_capacity_map.get(str(room), len(ids)),
        }

    names = {g["guestID"]: g.get("name", g["guestID"]) for g in guests}

    def enrich(ids):
        return [{"id": gid, "name": names.get(gid, gid)} for gid in ids]

    return {
        "rooms":           normalised_rooms,
        "pending":         enrich(room_plan.get("pending", [])),
        "unassigned":      enrich(room_plan.get("unassigned", [])),
        "conflicts":       room_plan.get("conflicts", []),
        "warnings":        room_plan.get("warnings", []) + trip_plan.get("warnings", []),
        "trips":           trip_plan.get("trips", []),
        "standby":         trip_plan.get("standby"),
        "vehicle_pending": trip_plan.get("pending", []),
        "insights":        trip_plan.get("insights"),
        "meta": {
            "arrival_time": arrival_time,
            "trip_input":   trip_input,
            **({"events": trip_input} if isinstance(trip_input, list) else {"event_start": trip_input}),
        },
    }


# ── main function ─────────────────────────────────────────────────────────────

def propose_replan(change, current_guests, rooms, vehicles, config):
    """
    Generate a replan proposal without touching DynamoDB.

    Parameters
    ----------
    change         : dict — change descriptor (see change types above)
    current_guests : list of guest dicts (current saved state)
    rooms          : list of room dicts
    vehicles       : list of vehicle dicts
    config         : dict — keys: arrival_time, event_start (or events), base_version, bride_room, groom_room

    Returns
    -------
    dict: proposal_id, base_version, change_type, changes, conflicts,
          before, after, warnings, can_approve
    """
    change_type  = change.get("change_type")
    arrival_time = config.get("arrival_time", "15:00")
    event_start  = config.get("event_start",  "19:30")
    base_version = int(config.get("version", 1))
    bride_room   = config.get("bride_room")
    groom_room   = config.get("groom_room")

    # Multi-event support: use parsed events list when present
    events_raw = config.get("events")
    if events_raw:
        try:
            import json as _json
            events_parsed = _json.loads(events_raw) if isinstance(events_raw, str) else events_raw
        except (ValueError, TypeError):
            events_parsed = None
    else:
        events_parsed = None

    trip_input = events_parsed if events_parsed else event_start

    room_capacity_map = {str(r["number"]): r["capacity"] for r in rooms}

    # ── Build before snapshot ─────────────────────────────────────────────────
    before = _build_plan_snapshot(
        current_guests, rooms, vehicles, arrival_time, trip_input,
        room_capacity_map, bride_room, groom_room
    )

    # ── Apply change to copies ────────────────────────────────────────────────
    new_guests   = deepcopy(current_guests)
    new_rooms    = deepcopy(rooms)
    new_vehicles = deepcopy(vehicles)
    new_arrival  = arrival_time
    new_trip_input = trip_input

    proposal_conflicts = []
    family_filter = None

    if change_type == "late_arrival":
        new_arrival = change["arrival_time"]
        # Store family filter for use in after snapshot (trip recalculation only)
        family_filter = change.get("family")

    elif change_type == "extra_guests":
        # Auto-assign guestID if missing, then deduplicate
        existing_ids = {g["guestID"] for g in new_guests}
        nums = []
        for gid in existing_ids:
            if gid.startswith("g") and gid[1:].isdigit():
                nums.append(int(gid[1:]))
        counter = max(nums, default=0) + 1

        for g in change.get("new_guests", []):
            if not g.get("guestID"):
                g = dict(g)
                g["guestID"] = f"g{counter}"
                counter += 1
            # Set defaults for missing fields
            g.setdefault("needs_room", "yes")
            g.setdefault("needs_vehicle", "yes")
            g.setdefault("elder", False)
            g.setdefault("wheelchair", False)
            g.setdefault("relative", False)
            g.setdefault("wishes", [])
            if g["guestID"] not in existing_ids:
                new_guests.append(g)
                existing_ids.add(g["guestID"])

    elif change_type == "cancelled_guest":
        cancel_ids = set(change.get("guest_ids", []))
        # Locked/checked-in guests cannot be cancelled
        for g in current_guests:
            if g["guestID"] in cancel_ids and (g.get("locked") or g.get("checked_in")):
                proposal_conflicts.append(
                    f"{g['guestID']}: locked or checked-in guest cannot be cancelled."
                )
                cancel_ids.discard(g["guestID"])
        new_guests = [g for g in new_guests if g["guestID"] not in cancel_ids]

    elif change_type == "vehicle_breakdown":
        broken = change.get("vehicle_name")
        for v in new_vehicles:
            if v["name"] == broken:
                v["available"] = False
                # Optional: set available_from time
                if change.get("available_from"):
                    v["available_from"] = change["available_from"]

    elif change_type == "room_unavailable":
        closed_room = str(change.get("room_number"))
        
        # First, run room allocation to see who's currently in that room
        current_room_plan = allot_rooms(current_guests, rooms, bride_room=bride_room, groom_room=groom_room)
        guests_in_room = current_room_plan.get("rooms", {}).get(closed_room, [])
        
        # Check if any locked/checked-in guests are in the closed room
        for gid in guests_in_room:
            g = next((guest for guest in current_guests if guest["guestID"] == gid), None)
            if g and (g.get("locked") or g.get("checked_in")):
                reason_suffix = f" ({change.get('reason')})" if change.get("reason") else ""
                proposal_conflicts.append(
                    f"{g['guestID']}: locked/checked-in guest is in unavailable room {closed_room}{reason_suffix} — manual resolution needed."
                )
        
        # Mark the room as unavailable
        for r in new_rooms:
            if str(r["number"]) == closed_room:
                r["available"] = False
                # Optional: store reason
                if change.get("reason"):
                    r["unavailable_reason"] = change["reason"]
        
        # Clear room assignment for unlocked guests in that room so they get replanned
        for g in new_guests:
            if str(g.get("room")) == closed_room and not g.get("locked") and not g.get("checked_in"):
                g.pop("room", None)

    elif change_type == "event_time_change":
        event_name = change.get("event_name")
        new_start  = change.get("new_start")
        new_place  = change.get("new_place")
        travel_min = change.get("travel_minutes")

        if events_parsed and event_name:
            # Update specific event in the multi-event list
            new_trip_input = deepcopy(events_parsed)
            for evt in new_trip_input:
                if evt["name"] == event_name:
                    evt["start"] = new_start
                    if new_place:
                        evt["place"] = new_place
                    if travel_min:
                        evt["travel_minutes"] = int(travel_min)
        else:
            # Single event: just update event_start
            new_trip_input = new_start

    else:
        return {
            "error": f"Unknown change_type: {change_type}",
        }

    # ── Build after snapshot ──────────────────────────────────────────────────
    # For late_arrival with family filter: split guests, plan separately, merge trips
    if change_type == "late_arrival" and family_filter:
        # Split guests into on-time and late families
        on_time_guests = [g for g in new_guests if g.get("family") != family_filter]
        late_guests = [g for g in new_guests if g.get("family") == family_filter]
        
        # Plan rooms for all guests (rooms don't change with late arrival)
        room_plan = allot_rooms(new_guests, new_rooms, bride_room=bride_room, groom_room=groom_room)
        
        # Plan trips separately
        # On-time families keep original arrival time
        trip_plan_on_time = plan_trips(on_time_guests, new_vehicles, arrival_time, new_trip_input)
        # Late family uses new arrival time
        trip_plan_late = plan_trips(late_guests, new_vehicles, new_arrival, new_trip_input)
        
        # For multi-event: merge by event name
        if isinstance(new_trip_input, list):
            # Multi-event mode: trips are grouped by event name
            # trip_plan_on_time["trips"] is {"Haldi": [...], "Sangeet": [...]}
            # trip_plan_late["trips"] is {"Haldi": [...], "Sangeet": [...]}
            merged_trips_by_event = {}
            for event_name in [e["name"] for e in new_trip_input]:
                on_time_event_trips = trip_plan_on_time.get("trips", {}).get(event_name, [])
                late_event_trips = trip_plan_late.get("trips", {}).get(event_name, [])
                merged_trips_by_event[event_name] = on_time_event_trips + late_event_trips
            
            # Merge warnings and other metadata
            all_warnings = trip_plan_on_time.get("warnings", []) + trip_plan_late.get("warnings", [])
            all_pending = trip_plan_on_time.get("pending", []) + trip_plan_late.get("pending", [])
            
            # Build multi-event snapshot structure
            normalised_rooms = {}
            for room, ids in room_plan.get("rooms", {}).items():
                normalised_rooms[room] = {
                    "guests": [{"id": gid, "name": next((g.get("name", gid) for g in new_guests if g["guestID"] == gid), gid)}
                              for gid in ids],
                    "capacity": room_capacity_map.get(str(room), len(ids)),
                }
            
            after = {
                "rooms": normalised_rooms,
                "trips": merged_trips_by_event,  # Dict of event names to trip lists
                "conflicts": room_plan.get("conflicts", []),
                "pending": all_pending,
                "warnings": all_warnings,
            }
        else:
            # Single event mode: trips are a flat list
            # trip_plan_on_time["trips"] is [...]
            # trip_plan_late["trips"] is [...]
            all_trips = trip_plan_on_time.get("trips", []) + trip_plan_late.get("trips", [])
            
            # Merge warnings and other metadata
            all_warnings = trip_plan_on_time.get("warnings", []) + trip_plan_late.get("warnings", [])
            all_pending = trip_plan_on_time.get("pending", []) + trip_plan_late.get("pending", [])
            
            normalised_rooms = {}
            for room, ids in room_plan.get("rooms", {}).items():
                normalised_rooms[room] = {
                    "guests": [{"id": gid, "name": next((g.get("name", gid) for g in new_guests if g["guestID"] == gid), gid)}
                              for gid in ids],
                    "capacity": room_capacity_map.get(str(room), len(ids)),
                }
            
            after = {
                "rooms": normalised_rooms,
                "trips": all_trips,
                "conflicts": room_plan.get("conflicts", []),
                "pending": all_pending,
                "warnings": all_warnings,
            }
    else:
        # Normal flow for all other change types
        after = _build_plan_snapshot(
            new_guests, new_rooms, new_vehicles, new_arrival, new_trip_input,
            room_capacity_map, bride_room, groom_room
        )

    # ── Diff ──────────────────────────────────────────────────────────────────
    before_people = {g["guestID"]: g for g in current_guests}
    after_people  = {g["guestID"]: g for g in new_guests}

    room_changes = _diff_rooms(before["rooms"], after["rooms"], before_people, after_people)
    trip_changes = _diff_trips(before["trips"], after["trips"])
    all_changes  = room_changes + trip_changes

    # Collect conflicts from both the change itself and the after plan
    all_conflicts = proposal_conflicts + after.get("conflicts", [])
    can_approve   = len(all_conflicts) == 0

    # Attach the modified state so Lambda can save it on approval
    return {
        "proposal_id":   str(uuid.uuid4()),
        "base_version":  base_version,
        "change_type":   change_type,
        "change":        change,
        "changes":       all_changes,
        "conflicts":     all_conflicts,
        "before":        before,
        "after":         after,
        "warnings":      after.get("warnings", []),
        "can_approve":   can_approve,
        # Store new state for Lambda to apply on approval
        "_new_guests":      new_guests,
        "_new_arrival":     new_arrival,
        "_new_trip_input":  new_trip_input,
        "_new_vehicles":    new_vehicles,
        "_new_rooms":       new_rooms,
    }
