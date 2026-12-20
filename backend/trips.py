"""
Pure trip planner. No AWS imports or writes.

Two legs:
  station_to_hotel  — cars pick up guests arriving at the station
  hotel_to_venue    — cars shuttle all vehicle-needing guests to the event in rounds

Rules:
  - Up to 2 families per car. Solo guests (no family) share with anyone.
  - Wheelchair and elder guests board first (priority tier: access > relative > other).
  - A car is never double-booked. It must return before its next trip.
  - Missing travel time → assume 30 minutes, flag travel_time_assumed: true.
  - ALL available cars run hotel-to-venue in parallel (no car sits idle while
    guests will miss the ceremony). A car is only held as standby if there are
    genuinely no guests left to carry.
  - needs_vehicle: undecided → pending list (never silently dropped).
  - Delay detection: warns immediately if arrival leaves no time for a venue run.
  - Capacity insights: tells coordinator how many seats needed, earliest start
    time to get everyone there, and whether current fleet is sufficient.

Multi-event mode:
  Pass a list of event dicts as event_start:
    [{"name": "Mehendi", "start": "11:00", "travel_minutes": 20}, ...]
  plan_trips returns trips grouped by event name:
    {"Mehendi": [...trips...], "Sangeet": [...trips...]}
  plus top-level standby, pending, warnings, insights keys.
  Single-string event_start still works exactly as before.
"""

from datetime import datetime, timedelta
import math

ASSUMED_TRAVEL = 30  # minutes
FMT = "%H:%M"


# ── helpers ──────────────────────────────────────────────────────────────────

def hm(s):
    return datetime.strptime(s, FMT)

def fmt(dt):
    return dt.strftime(FMT)

def add(dt, minutes):
    return dt + timedelta(minutes=minutes)

def mins_between(a, b):
    return int((b - a).total_seconds() / 60)

def tier(g):
    if g.get("wheelchair") or g.get("elder"):
        return 0
    if g.get("relative"):
        return 1
    return 2

def guest_family(g):
    return g.get("family") or None

def families_in_car(riders):
    return {g.get("family") for g in riders if g.get("family")}

def can_board(g, riders):
    if not guest_family(g):
        return True
    current = families_in_car(riders)
    if guest_family(g) in current:
        return True
    return len(current) < 2

def pack_car(candidates, seats):
    chosen = []
    for g in candidates:
        if len(chosen) >= seats:
            break
        if can_board(g, chosen):
            chosen.append(g)
    remaining = [g for g in candidates if g not in chosen]
    return chosen, remaining

def priority_sort(guests):
    return sorted(guests, key=lambda g: (tier(g), g["guestID"]))


# ── capacity insight ──────────────────────────────────────────────────────────

def capacity_insight(need_vehicle, all_cars, arrival_dt, event_dt,
                     h2v_travel, earliest_hotel):
    """
    Calculate:
    - Total seats needed (all guests, single trip)
    - Total seats available (all cars combined)
    - Number of rounds needed for each car config
    - Earliest start time needed to get everyone there on time
    - Whether fleet is sufficient
    """
    n = len(need_vehicle)
    if n == 0:
        return None

    total_seats = sum(v["seats"] for v in all_cars)
    latest_dep  = add(event_dt, -h2v_travel)

    # How many rounds minimum across all cars (treating them as one pool)
    rounds_needed = math.ceil(n / total_seats) if total_seats > 0 else 999

    # Time needed for all rounds (each round = travel + return)
    # First round departs from earliest_hotel
    # Each subsequent round: car returns after (h2v_travel * 2)
    # With multiple cars running in parallel, effective capacity per slot = total_seats
    # So rounds = ceil(n / total_seats)
    time_per_round = h2v_travel * 2  # travel + return
    total_time_needed = h2v_travel + (rounds_needed - 1) * time_per_round

    # Latest start = event_dt - total time needed
    # i.e. if we have 3 rounds of 60 min each + 30 min final travel
    # we need to start at least (rounds-1)*60 + 30 min before event
    required_start = add(event_dt, -total_time_needed)

    # Earliest we can actually start
    actual_start = max(earliest_hotel,
                       min(hm(v.get("available_from","00:00")) for v in all_cars))

    can_make_it = actual_start <= required_start

    # What time coordinator should start moving guests
    recommended_start = required_start

    return {
        "guests_needing_vehicle":   n,
        "total_seats_available":    total_seats,
        "rounds_needed":            rounds_needed,
        "time_needed_minutes":      total_time_needed,
        "recommended_start":        fmt(recommended_start),
        "actual_earliest_start":    fmt(actual_start),
        "fleet_sufficient":         can_make_it,
        "note": (
            f"{n} guests need transport. With {total_seats} total seats across "
            f"{len(all_cars)} car(s), you need {rounds_needed} round(s) "
            f"({total_time_needed} min total). "
            f"Start by {fmt(recommended_start)} to reach the venue before {fmt(event_dt)}."
            if can_make_it else
            f"{n} guests need transport but {rounds_needed} rounds take {total_time_needed} min. "
            f"Even starting at {fmt(actual_start)}, the last run arrives after {fmt(event_dt)}. "
            f"Add more vehicles or start earlier."
        )
    }


# ── main function ─────────────────────────────────────────────────────────────

def plan_trips(guests, vehicles, arrival_time, event_start,
               station_to_hotel_travel=None, hotel_to_venue_travel=None):
    """
    Plan station-to-hotel and hotel-to-venue trips.

    event_start may be:
      - a string like "19:30"  → single-event mode (original behaviour, all keys at top level)
      - a list of event dicts  → multi-event mode; returns trips grouped by event name

    Multi-event dict shape: {"name": str, "start": str, "travel_minutes": int (optional)}
    travel_minutes overrides hotel_to_venue_travel for that event only.

    Returns dict: trips, standby, pending, warnings, insights
    """
    # ── Multi-event dispatch ──────────────────────────────────────────────────
    if isinstance(event_start, list):
        return _plan_trips_multi(guests, vehicles, arrival_time, event_start,
                                 station_to_hotel_travel, hotel_to_venue_travel)

    # ── Single-event (original) ───────────────────────────────────────────────
    return _plan_trips_single(guests, vehicles, arrival_time, event_start,
                              station_to_hotel_travel, hotel_to_venue_travel)


def _plan_trips_multi(guests, vehicles, arrival_time, events,
                      station_to_hotel_travel=None, hotel_to_venue_travel=None):
    """
    Run _plan_trips_single for each event in the list.
    Station→hotel leg is planned once (from the first event's single run) and
    shared across events; hotel→venue is planned independently per event so
    different travel times and start times are respected.

    Returns:
      {
        "trips":    {"Mehendi": [...], "Sangeet": [...]},   # grouped
        "standby":  <standby from last event or None>,
        "pending":  [...],
        "warnings": [...],                                  # all combined
        "insights": {"Mehendi": {...}, "Sangeet": {...}},
      }
    """
    if any(event.get("return") or event.get("station_drop") for event in events):
        return _journey(guests, vehicles, arrival_time, events, station_to_hotel_travel)

    all_warnings = []
    grouped_trips = {}
    grouped_insights = {}
    final_standby = None
    pending = []

    for ev in events:
        ev_name    = ev.get("name", "Event")
        ev_start   = ev.get("start", "19:30")
        h2v_travel = ev.get("travel_minutes", hotel_to_venue_travel)

        result = _plan_trips_single(
            guests, vehicles, arrival_time, ev_start,
            station_to_hotel_travel, h2v_travel,
        )

        # Tag every trip with the event name for clarity
        for t in result["trips"]:
            t["event"] = ev_name

        grouped_trips[ev_name]   = result["trips"]
        grouped_insights[ev_name] = result["insights"]
        final_standby            = result["standby"]   # last event wins
        all_warnings.extend(
            f"[{ev_name}] {w}" for w in result["warnings"]
        )
        # pending is the same for every event (same guest list)
        pending = result["pending"]

    return {
        "trips":    grouped_trips,
        "standby":  final_standby,
        "pending":  pending,
        "warnings": all_warnings,
        "insights": grouped_insights,
    }


def _journey(guests, vehicles, arrival_time, events, pickup_minutes):
    """Schedule ordered wedding events with one clock per vehicle and passenger."""
    riders = priority_sort([g for g in guests if g.get("needs_vehicle") == "yes"])
    cars = [v for v in vehicles if v.get("available", True) and v["seats"] > 0]
    start = hm(arrival_time)
    free = {v["name"]: hm(v.get("available_from", "00:00")) for v in cars}
    ready = {g["guestID"]: start for g in riders}
    groups = {event["name"]: [] for event in events}
    warnings = []

    def run(event, leg, earliest, minutes, assumed=False, deadline=None):
        queue = list(riders)
        while queue and cars:
            car = min(cars, key=lambda v: (max(free[v["name"]], earliest), -v["seats"], v["name"]))
            load, queue = pack_car(queue, car["seats"])
            ids = [g["guestID"] for g in load]
            depart = max(earliest, free[car["name"]], *(ready[g] for g in ids))
            arrive = add(depart, minutes)
            row = dict(event=event["name"], leg=leg, car=car["name"], riders=ids,
                       rider_names=[g.get("name", g["guestID"]) for g in load],
                       departure=fmt(depart), arrival=fmt(arrive),
                       departure_day=(depart.date()-start.date()).days,
                       arrival_day=(arrive.date()-start.date()).days, travel_time_assumed=assumed)
            if deadline and arrive > deadline:
                row["misses_ceremony"] = True
                warnings.append(f"[{event['name']}] {car['name']} arrives {fmt(arrive)} after the ceremony starts.")
            groups[event["name"]].append(row)
            ready.update(dict.fromkeys(ids, arrive))
            free[car["name"]] = add(arrive, minutes)
        if queue:
            warnings.append(f"[{event['name']}] No vehicle for {len(queue)} guests on {leg}.")

    run(events[0], "station_to_hotel", start, pickup_minutes or 30, pickup_minutes is None)
    previous = None
    for event in events:
        at = hm(event["start"])
        while previous and at < previous:
            at += timedelta(days=1)
        previous = at
        travel = int(event.get("travel_minutes") or 30)
        assumed = not event.get("travel_minutes")
        if event.get("station_drop"):
            run(event, "hotel_to_station", at, travel, assumed)
            continue
        seats = sum(car["seats"] for car in cars)
        rounds = (len(riders) + seats - 1) // seats if seats else 1
        first_departure = add(at, -travel * max(1, 2 * rounds - 1))
        run(event, "hotel_to_venue", first_departure, travel, assumed, at)
        if event.get("return"):
            end = hm(event["end"]) if event.get("end") else add(at, 120)
            while end < at:
                end += timedelta(days=1)
            run(event, "venue_to_hotel", end, travel, assumed)
    return dict(trips=groups, standby=None, warnings=warnings, insights={},
                pending=[g["guestID"] for g in guests if g.get("needs_vehicle") == "undecided"])


def _plan_trips_single(guests, vehicles, arrival_time, event_start,
                       station_to_hotel_travel=None, hotel_to_venue_travel=None):

    s2h_travel  = station_to_hotel_travel if station_to_hotel_travel is not None else ASSUMED_TRAVEL
    h2v_travel  = hotel_to_venue_travel   if hotel_to_venue_travel   is not None else ASSUMED_TRAVEL
    s2h_assumed = station_to_hotel_travel is None
    h2v_assumed = hotel_to_venue_travel   is None

    arrival_dt = hm(arrival_time)
    event_dt   = hm(event_start)
    latest_dep = add(event_dt, -h2v_travel)

    warnings = []
    trips    = []

    # ── Undecided ─────────────────────────────────────────────────────────────
    pending      = [g["guestID"] for g in guests if g.get("needs_vehicle") == "undecided"]
    need_vehicle = [g for g in guests if g.get("needs_vehicle") == "yes"]

    if not need_vehicle and not pending:
        return {"trips": [], "standby": None, "pending": [], "warnings": ["No guests need a vehicle."], "insights": None}

    if not need_vehicle:
        return {"trips": [], "standby": None, "pending": pending, "warnings": [], "insights": None}

    # ── Early warnings ────────────────────────────────────────────────────────
    if arrival_dt >= event_dt:
        warnings.append(
            f"Event already started at {event_start} — guests arrive at {arrival_time}. "
            f"No venue run is possible."
        )

    earliest_hotel_arrival = add(arrival_dt, s2h_travel)
    if earliest_hotel_arrival > latest_dep:
        delay_minutes = mins_between(latest_dep, earliest_hotel_arrival)
        warnings.append(
            f"Delay alert: guests arrive at hotel around {fmt(earliest_hotel_arrival)} "
            f"but the last departure for the venue is {fmt(latest_dep)} "
            f"({delay_minutes} min too late). "
            f"They will miss the {event_start} ceremony unless the event is delayed."
        )

    # ── Available cars ────────────────────────────────────────────────────────
    all_cars = [v for v in vehicles if v.get("available", True)]
    if not all_cars:
        warnings.append("No vehicles available.")
        return {"trips": [], "standby": None, "pending": pending, "warnings": warnings, "insights": None}

    all_cars.sort(key=lambda v: (hm(v.get("available_from", "00:00")), -v["seats"]))
    car_free_at = {v["name"]: hm(v.get("available_from", "00:00")) for v in all_cars}

    # ── LEG 1: Station → Hotel ────────────────────────────────────────────────
    pickup_cars = [v for v in all_cars if hm(v.get("available_from", "00:00")) <= arrival_dt]
    to_pickup   = priority_sort(need_vehicle)
    remaining   = to_pickup[:]

    if not pickup_cars:
        earliest_available = min(v.get("available_from", "00:00") for v in all_cars)
        warnings.append(
            f"No car available at {arrival_time} for station pickup. "
            f"Earliest car: {earliest_available}."
        )
    else:
        total_pickup_seats = sum(v["seats"] for v in pickup_cars)
        if total_pickup_seats < len(remaining):
            warnings.append(
                f"Station pickup: {len(remaining)} guests, only {total_pickup_seats} seats "
                f"across {len(pickup_cars)} car(s) at arrival time. "
                f"Car(s) will do multiple rounds."
            )

        pickup_queue = pickup_cars[:]
        while remaining and pickup_queue:
            car           = pickup_queue.pop(0)
            departure     = max(car_free_at[car["name"]], arrival_dt)
            arrival_hotel = add(departure, s2h_travel)
            load, remaining = pack_car(remaining, car["seats"])
            if not load:
                continue
            trips.append({
                "leg":                 "station_to_hotel",
                "car":                 car["name"],
                "riders":              [g["guestID"] for g in load],
                "rider_names":         [g.get("name", g["guestID"]) for g in load],
                "departure":           fmt(departure),
                "arrival":             fmt(arrival_hotel),
                "travel_time_assumed": s2h_assumed,
            })
            car_free_at[car["name"]] = add(arrival_hotel, s2h_travel)
            if remaining:
                pickup_queue.append(car)

        if remaining:
            warnings.append(
                f"Station pickup incomplete: {len(remaining)} guest(s) unassigned — "
                f"{[g['guestID'] for g in remaining]}."
            )

    # ── LEG 2: Hotel → Venue ──────────────────────────────────────────────────
    s2h_trips      = [t for t in trips if t["leg"] == "station_to_hotel"]
    earliest_hotel = max((hm(t["arrival"]) for t in s2h_trips), default=arrival_dt)

    # Capacity insight (uses all cars, before any standby reservation)
    insight = capacity_insight(
        need_vehicle, all_cars, arrival_dt, event_dt, h2v_travel, earliest_hotel
    )

    # ── ALL cars run in parallel for venue trips ──────────────────────────────
    # Only hold a car as standby if it becomes available AFTER all guests are
    # already assigned. We never idle a car while guests will miss the ceremony.
    remaining_venue = priority_sort(need_vehicle)
    venue_queue     = all_cars[:]
    venue_queue.sort(key=lambda v: (hm(v.get("available_from","00:00")), -v["seats"]))
    standby         = None

    while remaining_venue and venue_queue:
        car       = venue_queue.pop(0)
        free_at   = max(car_free_at[car["name"]], earliest_hotel)
        departure = free_at
        arr_venue = add(departure, h2v_travel)
        missed    = arr_venue > event_dt

        if free_at > latest_dep:
            warnings.append(
                f"Hotel→Venue: {car['name']} not free until {fmt(free_at)}, "
                f"after last departure {fmt(latest_dep)}. "
                f"This run will miss the ceremony."
            )

        load, remaining_venue = pack_car(remaining_venue, car["seats"])
        if not load:
            # Car is free but no guests left — mark as standby
            standby = {
                "car":            car["name"],
                "seats":          car["seats"],
                "available_from": car.get("available_from", "00:00"),
                "note":           f"All guests assigned. {car['name']} is available as standby for latecomers.",
            }
            continue

        trip = {
            "leg":                 "hotel_to_venue",
            "car":                 car["name"],
            "riders":              [g["guestID"] for g in load],
            "rider_names":         [g.get("name", g["guestID"]) for g in load],
            "departure":           fmt(departure),
            "arrival":             fmt(arr_venue),
            "travel_time_assumed": h2v_assumed,
            "misses_ceremony":     missed,
        }
        trips.append(trip)

        if missed:
            warnings.append(
                f"Hotel→Venue: {car['name']} arrives {fmt(arr_venue)}, "
                f"after event start {fmt(event_dt)}. "
                f"Riders {[g['guestID'] for g in load]} will miss the ceremony."
            )

        car_free_at[car["name"]] = add(arr_venue, h2v_travel)

        if remaining_venue:
            venue_queue.append(car)
            venue_queue.sort(key=lambda v: (car_free_at[v["name"]], -v["seats"]))

    if remaining_venue:
        warnings.append(
            f"Seat deficit: {len(remaining_venue)} guest(s) have no venue trip — "
            f"{[g['guestID'] for g in remaining_venue]}. "
            f"Add more vehicles or adjust availability."
        )

    # Any cars that never ran become standby (pick the last one added back to queue)
    if standby is None and venue_queue:
        spare = venue_queue[0]
        standby = {
            "car":            spare["name"],
            "seats":          spare["seats"],
            "available_from": spare.get("available_from", "00:00"),
            "note":           f"All guests assigned. {spare['name']} is available as standby for latecomers.",
        }

    return {
        "trips":    trips,
        "standby":  standby,
        "pending":  pending,
        "warnings": warnings,
        "insights": insight,
    }
