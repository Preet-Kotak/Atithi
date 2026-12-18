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
  - Cars unavailable before available_from are skipped for that leg.
  - One standby car is reserved for late-arriving guests.
  - Multiple late cars: all extras reported as wasted/unused if no guests remain.
  - needs_vehicle: undecided → pending list (never silently dropped).
  - Delay detection: warns immediately if arrival leaves no time for a venue run.
  - Event already started: warns before attempting any trip.
  - Seat deficit and missed-ceremony warnings are always reported.
"""

from datetime import datetime, timedelta

ASSUMED_TRAVEL = 30  # minutes
FMT = "%H:%M"


# ── helpers ──────────────────────────────────────────────────────────────────

def hm(s):
    """Parse HH:MM string to datetime (date-agnostic)."""
    return datetime.strptime(s, FMT)


def fmt(dt):
    return dt.strftime(FMT)


def add(dt, minutes):
    return dt + timedelta(minutes=minutes)


def tier(g):
    if g.get("wheelchair") or g.get("elder"):
        return 0  # highest priority
    if g.get("relative"):
        return 1
    return 2


def guest_family(g):
    return g.get("family") or None


def families_in_car(riders):
    """Return set of distinct family names in a car load (list of guest dicts)."""
    return {g.get("family") for g in riders if g.get("family")}


def can_board(g, riders):
    """
    True if guest g can join this car load (list of guest dicts).
    Rules: max 2 families per car; solo guests (no family) always fit.
    """
    if not guest_family(g):
        return True
    current = families_in_car(riders)
    if guest_family(g) in current:
        return True
    return len(current) < 2


def pack_car(candidates, seats):
    """
    Greedily fill one car load from candidates (priority-sorted guest dicts).
    Returns (chosen, remaining).
    """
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


def car_key(car_free_at):
    """Sort key for venue queue: earliest free first, then largest seats."""
    def key(v):
        return (car_free_at[v["name"]], -v["seats"])
    return key


# ── main function ─────────────────────────────────────────────────────────────

def plan_trips(guests, vehicles, arrival_time, event_start,
               station_to_hotel_travel=None, hotel_to_venue_travel=None):
    """
    Plan station-to-hotel and hotel-to-venue trips.

    Parameters
    ----------
    guests                  : list of guest dicts
    vehicles                : list of vehicle dicts
    arrival_time            : str HH:MM — when guests arrive at the station
    event_start             : str HH:MM — event start (all must arrive before this)
    station_to_hotel_travel : int minutes or None → assumed 30, flagged
    hotel_to_venue_travel   : int minutes or None → assumed 30, flagged

    Returns
    -------
    dict: trips, standby, pending, warnings
    """

    s2h_travel = station_to_hotel_travel if station_to_hotel_travel is not None else ASSUMED_TRAVEL
    h2v_travel = hotel_to_venue_travel   if hotel_to_venue_travel   is not None else ASSUMED_TRAVEL
    s2h_assumed = station_to_hotel_travel is None
    h2v_assumed = hotel_to_venue_travel   is None

    arrival_dt   = hm(arrival_time)
    event_dt     = hm(event_start)
    latest_dep   = add(event_dt, -h2v_travel)  # latest hotel departure to make it on time

    warnings = []
    trips    = []

    # ── Undecided guests go to pending, never silently dropped ───────────────
    pending      = [g["guestID"] for g in guests if g.get("needs_vehicle") == "undecided"]
    need_vehicle = [g for g in guests if g.get("needs_vehicle") == "yes"]

    if not need_vehicle and not pending:
        return {"trips": [], "standby": None, "pending": [], "warnings": ["No guests need a vehicle."]}

    if not need_vehicle:
        return {"trips": [], "standby": None, "pending": pending, "warnings": []}

    # ── Early warnings ────────────────────────────────────────────────────────

    # Event already started
    if arrival_dt >= event_dt:
        warnings.append(
            f"Event already started at {event_start} — guests arrive at {arrival_time}. "
            f"No venue run is possible."
        )

    # Delayed arrival: guests reach hotel after latest possible departure
    earliest_hotel_arrival = add(arrival_dt, s2h_travel)
    if earliest_hotel_arrival > latest_dep:
        delay_minutes = int((earliest_hotel_arrival - latest_dep).total_seconds() / 60)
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
        return {"trips": [], "standby": None, "pending": pending, "warnings": warnings}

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
                f"across {len(pickup_cars)} car(s). "
                f"{len(remaining) - total_pickup_seats} guest(s) cannot be picked up at once."
            )

        pickup_queue = pickup_cars[:]
        while remaining and pickup_queue:
            car = pickup_queue.pop(0)
            departure     = max(car_free_at[car["name"]], arrival_dt)
            arrival_hotel = add(departure, s2h_travel)

            load, remaining = pack_car(remaining, car["seats"])
            if not load:
                continue

            trips.append({
                "leg":                  "station_to_hotel",
                "car":                  car["name"],
                "riders":               [g["guestID"] for g in load],
                "rider_names":          [g.get("name", g["guestID"]) for g in load],
                "departure":            fmt(departure),
                "arrival":              fmt(arrival_hotel),
                "travel_time_assumed":  s2h_assumed,
            })

            # Car returns after drop-off — available for next run
            car_free_at[car["name"]] = add(arrival_hotel, s2h_travel)

            if remaining:
                pickup_queue.append(car)

        if remaining:
            warnings.append(
                f"Station pickup incomplete: {len(remaining)} guest(s) unassigned — "
                f"{[g['guestID'] for g in remaining]}."
            )

    # ── LEG 2: Hotel → Venue (multiple rounds) ────────────────────────────────
    # Guests must be at hotel before we can send them to the venue
    s2h_trips = [t for t in trips if t["leg"] == "station_to_hotel"]
    earliest_hotel = max((hm(t["arrival"]) for t in s2h_trips), default=arrival_dt)

    to_venue   = priority_sort(need_vehicle)
    h2v_cars   = all_cars[:]

    # ── Standby: reserve late cars for latecomers ────────────────────────────
    # A "late car" is one that becomes available after guests are at the hotel.
    # Reserve the smallest such car as standby, warn about any additional late cars.
    late_cars = [v for v in h2v_cars if hm(v.get("available_from", "00:00")) > earliest_hotel]
    standby   = None

    if late_cars:
        late_cars_sorted = sorted(late_cars, key=lambda v: v["seats"])
        standby_car = late_cars_sorted[0]
        standby = {
            "car":            standby_car["name"],
            "seats":          standby_car["seats"],
            "available_from": standby_car.get("available_from", "00:00"),
            "note":           "Reserved for late-arriving guests. Will attempt a venue run if guests remain.",
        }
        h2v_cars = [v for v in h2v_cars if v["name"] != standby_car["name"]]

        # Warn about any additional late cars that have no role
        unused_late = late_cars_sorted[1:]
        for v in unused_late:
            warnings.append(
                f"{v['name']} is available from {v.get('available_from','00:00')} "
                f"(after guests reach hotel at {fmt(earliest_hotel)}). "
                f"It is not needed unless more guests are added."
            )

    # Main venue runs
    remaining_venue = to_venue[:]
    venue_queue     = sorted(h2v_cars, key=lambda v: (hm(v.get("available_from","00:00")), -v["seats"]))

    while remaining_venue and venue_queue:
        car        = venue_queue.pop(0)
        free_at    = max(car_free_at[car["name"]], earliest_hotel)
        departure  = free_at
        arr_venue  = add(departure, h2v_travel)
        missed     = arr_venue > event_dt

        if free_at > latest_dep:
            warnings.append(
                f"Hotel→Venue: {car['name']} not free until {fmt(free_at)}, "
                f"after last departure {fmt(latest_dep)}. "
                f"This run will miss the ceremony."
            )

        load, remaining_venue = pack_car(remaining_venue, car["seats"])
        if not load:
            continue

        trips.append({
            "leg":                  "hotel_to_venue",
            "car":                  car["name"],
            "riders":               [g["guestID"] for g in load],
            "rider_names":          [g.get("name", g["guestID"]) for g in load],
            "departure":            fmt(departure),
            "arrival":              fmt(arr_venue),
            "travel_time_assumed":  h2v_assumed,
            "misses_ceremony":      missed,
        })

        if missed:
            warnings.append(
                f"Hotel→Venue: {car['name']} arrives {fmt(arr_venue)}, "
                f"after event start {fmt(event_dt)}. "
                f"Riders {[g['guestID'] for g in load]} will miss the ceremony."
            )

        car_free_at[car["name"]] = add(arr_venue, h2v_travel)

        if remaining_venue:
            venue_queue.append(car)
            venue_queue.sort(key=car_key(car_free_at))

    # ── Standby run ───────────────────────────────────────────────────────────
    if standby:
        sc      = next((v for v in all_cars if v["name"] == standby["car"]), None)
        sc_free = max(car_free_at[sc["name"]], hm(sc.get("available_from", "00:00")))

        if remaining_venue:
            departure = sc_free
            arr_venue = add(departure, h2v_travel)
            missed    = arr_venue > event_dt
            load, remaining_venue = pack_car(remaining_venue, sc["seats"])
            if load:
                trips.append({
                    "leg":                  "hotel_to_venue",
                    "car":                  sc["name"],
                    "riders":               [g["guestID"] for g in load],
                    "rider_names":          [g.get("name", g["guestID"]) for g in load],
                    "departure":            fmt(departure),
                    "arrival":              fmt(arr_venue),
                    "travel_time_assumed":  h2v_assumed,
                    "misses_ceremony":      missed,
                    "standby_run":          True,
                })
                if missed:
                    warnings.append(
                        f"Standby {sc['name']} arrives {fmt(arr_venue)}, "
                        f"after event start {fmt(event_dt)}. "
                        f"Riders {[g['guestID'] for g in load]} will miss the ceremony."
                    )
        else:
            # Standby car was not needed — note it
            standby["note"] = (
                f"All guests assigned before standby was needed. "
                f"{sc['name']} is free from {standby['available_from']}."
            )

    # ── Final deficit check ───────────────────────────────────────────────────
    if remaining_venue:
        warnings.append(
            f"Seat deficit: {len(remaining_venue)} guest(s) have no venue trip — "
            f"{[g['guestID'] for g in remaining_venue]}. "
            f"Add more vehicles or adjust availability."
        )

    return {
        "trips":    trips,
        "standby":  standby,
        "pending":  pending,
        "warnings": warnings,
    }
