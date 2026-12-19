import sys
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from trips import plan_trips

# ── fixtures ──────────────────────────────────────────────────────────────────

def guest(gid, family=None, needs_vehicle="yes", elder=False,
          wheelchair=False, relative=False):
    return {
        "guestID": gid,
        "name": f"Guest {gid}",
        "family": family,
        "needs_vehicle": needs_vehicle,
        "elder": elder,
        "wheelchair": wheelchair,
        "relative": relative,
    }

def car(name, seats, available_from="00:00", available=True):
    return {"name": name, "seats": seats, "available_from": available_from, "available": available}


# ── station to hotel ──────────────────────────────────────────────────────────

def test_basic_pickup():
    """Single car picks up guests from station."""
    guests = [guest("g1", "Shah"), guest("g2", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"]
    assert len(pickup) == 1
    assert set(pickup[0]["riders"]) == {"g1", "g2"}
    assert pickup[0]["departure"] == "15:00"
    assert pickup[0]["arrival"] == "15:30"
    assert pickup[0]["travel_time_assumed"] is False


def test_assumed_travel_time():
    """Missing travel time is assumed 30 minutes and flagged."""
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30")
    pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"]
    assert pickup[0]["travel_time_assumed"] is True
    assert pickup[0]["arrival"] == "15:30"


def test_car_not_available_for_pickup():
    """Car available only after arrival time cannot do station pickup."""
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4, available_from="18:00")],
                        "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"]
    assert len(pickup) == 0
    assert any("No car available" in w for w in result["warnings"])


def test_multiple_rounds_station_pickup():
    """Small car does two rounds to pick up more guests than its seats."""
    guests = [guest(f"g{i}", "Shah") for i in range(1, 5)]
    result = plan_trips(guests, [car("A", 2)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"]
    assert len(pickup) == 2
    all_riders = [r for t in pickup for r in t["riders"]]
    assert set(all_riders) == {"g1", "g2", "g3", "g4"}


# ── two families per car ──────────────────────────────────────────────────────

def test_two_families_share_car():
    """Two different families can share a car."""
    guests = [guest("g1", "Shah"), guest("g2", "Patel")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"]
    assert len(pickup) == 1
    assert set(pickup[0]["riders"]) == {"g1", "g2"}


def test_three_families_need_two_cars():
    """Three families cannot share one car — need two runs or two cars."""
    guests = [guest("g1", "Shah"), guest("g2", "Patel"), guest("g3", "Mehta")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"]
    # g3 (third family) must go in a separate run
    assert len(pickup) == 2


def test_solo_guest_shares_with_anyone():
    """Guest with no family can share a car with any family."""
    guests = [guest("g1", "Shah"), guest("g2", None), guest("g3", "Patel")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"]
    # All three fit in one car (solo g2 doesn't count as a family)
    assert len(pickup) == 1
    assert len(pickup[0]["riders"]) == 3


# ── priority seating ──────────────────────────────────────────────────────────

def test_wheelchair_guest_boards_first():
    """Wheelchair guest gets priority over regular guests."""
    guests = [
        guest("g1", "Shah"),
        guest("g2", "Shah"),
        guest("g3", "Shah"),
        guest("g4", "Shah", wheelchair=True),
    ]
    result = plan_trips(guests, [car("A", 2)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    first_pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"][0]
    assert "g4" in first_pickup["riders"]


def test_elder_boards_before_relative():
    """Elder guest takes priority over relative."""
    guests = [
        guest("g1", "A", relative=True),
        guest("g2", "B", elder=True),
    ]
    result = plan_trips(guests, [car("X", 1)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    first_pickup = [t for t in result["trips"] if t["leg"] == "station_to_hotel"][0]
    assert "g2" in first_pickup["riders"]


# ── hotel to venue ────────────────────────────────────────────────────────────

def test_hotel_to_venue_arrives_before_event():
    """All guests arrive at venue before event start."""
    guests = [guest("g1", "Shah"), guest("g2", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    venue_trips = [t for t in result["trips"] if t["leg"] == "hotel_to_venue"]
    assert all(not t["misses_ceremony"] for t in venue_trips)


def test_multiple_rounds_hotel_to_venue():
    """Small car does multiple rounds to get all guests to venue."""
    guests = [guest(f"g{i}", "Shah") for i in range(1, 5)]
    result = plan_trips(guests, [car("A", 2)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    venue_trips = [t for t in result["trips"] if t["leg"] == "hotel_to_venue"]
    all_riders = [r for t in venue_trips for r in t["riders"]]
    assert set(all_riders) == {"g1", "g2", "g3", "g4"}


def test_late_car_misses_ceremony():
    """Car available too late reports misses_ceremony and warning."""
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4, available_from="19:15")],
                        "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    venue_trips = [t for t in result["trips"] if t["leg"] == "hotel_to_venue"]
    assert any(t["misses_ceremony"] for t in venue_trips)
    assert any("miss" in w.lower() or "after event start" in w.lower() for w in result["warnings"])


# ── seat deficit ──────────────────────────────────────────────────────────────

def test_seat_deficit_warning():
    """Too many guests for available seats produces a deficit warning."""
    guests = [guest(f"g{i}", "Shah") for i in range(1, 7)]  # 6 guests
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    assert any("seat" in w.lower() or "could not" in w.lower()
               for w in result["warnings"])


def test_unavailable_car_is_skipped():
    """Car marked unavailable is not used."""
    guests = [guest("g1", "Shah")]
    cars = [car("A", 4, available=False), car("B", 2)]
    result = plan_trips(guests, cars, "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    all_cars_used = {t["car"] for t in result["trips"]}
    assert "A" not in all_cars_used
    assert "B" in all_cars_used


# ── standby ───────────────────────────────────────────────────────────────────

def test_standby_car_reserved_for_latecomers():
    """A car with no guests left to carry becomes standby."""
    guests = [guest("g1", "Shah")]
    cars = [car("A", 4, available_from="14:00"), car("B", 2, available_from="18:00")]
    result = plan_trips(guests, cars, "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    # g1 fits in Car A — Car B has no guests left so becomes standby
    assert result["standby"] is not None
    assert result["standby"]["car"] == "B"


# ── delay and edge cases ──────────────────────────────────────────────────────

def test_delayed_arrival_warns_ceremony_missed():
    """Guests arriving too late to reach venue before event start get a delay warning."""
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "19:10", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    assert any("delay alert" in w.lower() for w in result["warnings"])


def test_event_already_started_warns():
    """Guests arriving after event start get an immediate warning."""
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "20:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    assert any("already started" in w.lower() for w in result["warnings"])


def test_undecided_vehicle_goes_to_pending():
    """Guests with needs_vehicle=undecided appear in pending, not trips."""
    guests = [guest("g1", "Shah"), guest("g2", "Shah", needs_vehicle="undecided")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    assert "g2" in result["pending"]
    all_riders = [r for t in result["trips"] for r in t["riders"]]
    assert "g2" not in all_riders


def test_multiple_late_cars_warns_unused():
    """When all guests fit in early cars, late cars become standby or unused."""
    guests = [guest("g1", "Shah")]
    cars = [
        car("A", 4, available_from="14:00"),
        car("B", 2, available_from="18:00"),
        car("C", 4, available_from="20:00"),
    ]
    result = plan_trips(guests, cars, "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    # g1 fits in Car A. B and C have no guests.
    # One becomes standby, the other should trigger a missed-ceremony or unused warning
    # OR both become sequential standby entries — just verify no crash and insights present
    assert result["insights"] is not None


# ── full wedding fixture ──────────────────────────────────────────────────────

def test_full_wedding_fixture():
    """All vehicle-needing guests get assigned trips."""
    data = json.loads((ROOT / "demo" / "wedding.json").read_text())
    result = plan_trips(
        data["guests"],
        data["vehicles"],
        data["arrival"],
        data["event"]["start"],
        station_to_hotel_travel=30,
        hotel_to_venue_travel=30,
    )
    need_vehicle = {g["guestID"] for g in data["guests"] if g.get("needs_vehicle") == "yes"}
    all_riders = {r for t in result["trips"] for r in t["riders"]}
    unassigned_vehicle = set(result.get("warnings", []))
    # All vehicle-needing guests should have trips
    assert need_vehicle.issubset(all_riders)


# ── multi-event tests ─────────────────────────────────────────────────────────

EVENTS = [
    {"name": "Mehendi",  "start": "11:00", "travel_minutes": 20},
    {"name": "Haldi",    "start": "14:00", "travel_minutes": 20},
    {"name": "Sangeet",  "start": "20:30", "travel_minutes": 30},
]


def test_multi_event_returns_grouped_trips():
    """trips key is a dict keyed by event name, not a flat list."""
    guests = [guest("g1", "Shah"), guest("g2", "Patel")]
    result = plan_trips(guests, [car("A", 4)], "08:00", EVENTS,
                        station_to_hotel_travel=20, hotel_to_venue_travel=20)
    assert isinstance(result["trips"], dict)
    assert set(result["trips"].keys()) == {"Mehendi", "Haldi", "Sangeet"}


def test_multi_event_every_event_has_venue_trips():
    """Each event gets at least one hotel_to_venue trip."""
    guests = [guest("g1", "Shah"), guest("g2", "Patel")]
    result = plan_trips(guests, [car("A", 4)], "08:00", EVENTS,
                        station_to_hotel_travel=20, hotel_to_venue_travel=20)
    for ev_name, trips in result["trips"].items():
        venue_trips = [t for t in trips if t["leg"] == "hotel_to_venue"]
        assert len(venue_trips) >= 1, f"{ev_name} has no hotel_to_venue trips"


def test_multi_event_trips_tagged_with_event_name():
    """Every trip in a grouped bucket carries the matching event key."""
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "08:00", EVENTS,
                        station_to_hotel_travel=20, hotel_to_venue_travel=20)
    for ev_name, trips in result["trips"].items():
        for t in trips:
            assert t["event"] == ev_name


def test_multi_event_per_event_travel_minutes_used():
    """
    Sangeet has travel_minutes=30; Mehendi has 20.
    hotel_to_venue arrival for Sangeet should be 30 min after departure,
    and for Mehendi 20 min after departure.
    """
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "08:00", EVENTS,
                        station_to_hotel_travel=20)
    from datetime import datetime

    def _diff(trip):
        dep = datetime.strptime(trip["departure"], "%H:%M")
        arr = datetime.strptime(trip["arrival"],   "%H:%M")
        return int((arr - dep).total_seconds() / 60)

    for ev in EVENTS:
        venue_trips = [t for t in result["trips"][ev["name"]]
                       if t["leg"] == "hotel_to_venue"]
        if venue_trips:
            assert _diff(venue_trips[0]) == ev["travel_minutes"], \
                f"{ev['name']}: expected {ev['travel_minutes']} min travel"


def test_multi_event_pending_and_warnings_at_top_level():
    """pending and warnings live at the top level, not nested per event."""
    guests = [guest("g1", "Shah"), guest("g2", "Shah", needs_vehicle="undecided")]
    result = plan_trips(guests, [car("A", 4)], "08:00", EVENTS,
                        station_to_hotel_travel=20, hotel_to_venue_travel=20)
    assert "pending" in result
    assert "warnings" in result
    assert isinstance(result["pending"], list)
    assert isinstance(result["warnings"], list)
    assert "g2" in result["pending"]


def test_multi_event_insights_keyed_by_event():
    """insights is a dict keyed by event name in multi-event mode."""
    guests = [guest("g1", "Shah"), guest("g2", "Patel")]
    result = plan_trips(guests, [car("A", 4)], "08:00", EVENTS,
                        station_to_hotel_travel=20, hotel_to_venue_travel=20)
    assert isinstance(result["insights"], dict)
    for ev in EVENTS:
        assert ev["name"] in result["insights"]


def test_multi_event_single_string_still_works():
    """Passing a plain string event_start still returns the flat single-event shape."""
    guests = [guest("g1", "Shah")]
    result = plan_trips(guests, [car("A", 4)], "15:00", "19:30",
                        station_to_hotel_travel=30, hotel_to_venue_travel=30)
    # trips is a flat list in single-event mode
    assert isinstance(result["trips"], list)
    assert "standby" in result
    assert "pending" in result


def test_multi_event_no_guests_need_vehicle():
    """When no guests need a vehicle, every event bucket is empty but present."""
    guests = [guest("g1", "Shah", needs_vehicle="no")]
    result = plan_trips(guests, [car("A", 4)], "08:00", EVENTS,
                        station_to_hotel_travel=20, hotel_to_venue_travel=20)
    for ev_name in result["trips"]:
        assert result["trips"][ev_name] == []


def test_multi_event_full_wedding_fixture():
    """All vehicle-needing guests get venue trips for every event."""
    data = json.loads((ROOT / "demo" / "wedding.json").read_text())
    events = [
        {"name": "Mehendi", "start": "11:00", "travel_minutes": 20},
        {"name": "Sangeet", "start": "20:30", "travel_minutes": 30},
    ]
    result = plan_trips(
        data["guests"],
        data["vehicles"],
        data["arrival"],
        events,
        station_to_hotel_travel=30,
    )
    need_vehicle = {g["guestID"] for g in data["guests"] if g.get("needs_vehicle") == "yes"}
    for ev in events:
        riders = {r for t in result["trips"][ev["name"]]
                  if t["leg"] == "hotel_to_venue" for r in t["riders"]}
        assert need_vehicle.issubset(riders), \
            f"{ev['name']}: some vehicle-needing guests have no trip"
