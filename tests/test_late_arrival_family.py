"""
Tests for late_arrival with family filter
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from replan import propose_replan


def test_late_arrival_all_guests():
    """Late arrival without family filter affects all guests"""
    guests = [
        {"guestID": "g1", "name": "A", "family": "Shah", "needs_room": "yes", "needs_vehicle": "yes",
         "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []},
        {"guestID": "g2", "name": "B", "family": "Patel", "needs_room": "yes", "needs_vehicle": "yes",
         "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []},
    ]
    rooms = [{"number": "101", "capacity": 4, "available": True, "floor": 1, "near_lift": False, "nearby": []}]
    vehicles = [{"name": "Car A", "seats": 4, "available": True, "available_from": "10:00"}]
    config = {"arrival_time": "15:00", "event_start": "19:00", "version": 1}
    
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00"},
        guests, rooms, vehicles, config
    )
    
    # All guests affected - both should have trips
    assert len(result["after"]["trips"]) >= 2  # At least 2 legs (station->hotel, hotel->venue)
    
    # Extract rider IDs from all trips
    all_riders = []
    for trip in result["after"]["trips"]:
        all_riders.extend(trip["riders"])
    
    assert "g1" in all_riders, "Guest g1 should have trips"
    assert "g2" in all_riders, "Guest g2 should have trips"


def test_late_arrival_family_filter():
    """Late arrival with family filter: late family affected, others unchanged"""
    guests = [
        {"guestID": "g1", "name": "A", "family": "Shah", "needs_room": "yes", "needs_vehicle": "yes",
         "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []},
        {"guestID": "g2", "name": "B", "family": "Patel", "needs_room": "yes", "needs_vehicle": "yes",
         "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []},
    ]
    rooms = [{"number": "101", "capacity": 4, "available": True, "floor": 1, "near_lift": False, "nearby": []}]
    vehicles = [{"name": "Car A", "seats": 4, "available": True, "available_from": "10:00"}]
    config = {"arrival_time": "15:00", "event_start": "19:00", "version": 1}
    
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00", "family": "Shah"},
        guests, rooms, vehicles, config
    )
    
    # Both families should have trips (Shah at 18:00, Patel at 15:00)
    all_riders = []
    for trip in result["after"]["trips"]:
        all_riders.extend(trip["riders"])
    
    assert "g1" in all_riders, "Shah family guest g1 should have trips (at 18:00)"
    assert "g2" in all_riders, "Patel family guest g2 should have trips (at 15:00)"
    
    # Check that Shah family trips depart at 18:00
    shah_trips = [t for t in result["after"]["trips"] if "g1" in t["riders"]]
    assert len(shah_trips) > 0, "Shah should have at least one trip"
    # First trip (station pickup) should be at 18:00
    shah_station_trips = [t for t in shah_trips if t["leg"] == "station_to_hotel"]
    if shah_station_trips:
        assert shah_station_trips[0]["departure"] == "18:00", "Shah station pickup should be at 18:00"
    
    # Check that Patel family trips depart at 15:00
    patel_trips = [t for t in result["after"]["trips"] if "g2" in t["riders"]]
    assert len(patel_trips) > 0, "Patel should have at least one trip"
    # First trip (station pickup) should be at 15:00
    patel_station_trips = [t for t in patel_trips if t["leg"] == "station_to_hotel"]
    if patel_station_trips:
        assert patel_station_trips[0]["departure"] == "15:00", "Patel station pickup should be at 15:00 (original time)"


def test_late_arrival_nonexistent_family():
    """Late arrival with nonexistent family filter: all guests keep original trips"""
    guests = [
        {"guestID": "g1", "name": "A", "family": "Shah", "needs_room": "yes", "needs_vehicle": "yes",
         "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []},
    ]
    rooms = [{"number": "101", "capacity": 4, "available": True, "floor": 1, "near_lift": False, "nearby": []}]
    vehicles = [{"name": "Car A", "seats": 4, "available": True, "available_from": "10:00"}]
    config = {"arrival_time": "15:00", "event_start": "19:00", "version": 1}
    
    result = propose_replan(
        {"change_type": "late_arrival", "arrival_time": "18:00", "family": "Nonexistent"},
        guests, rooms, vehicles, config
    )
    
    # No matching family - Shah keeps original trips (not affected)
    assert len(result["after"]["trips"]) >= 2, "Shah should have trips at original time"
    
    # Shah trips should be at original 15:00, not new 18:00
    shah_trips = [t for t in result["after"]["trips"] if "g1" in t["riders"]]
    station_trips = [t for t in shah_trips if t["leg"] == "station_to_hotel"]
    if station_trips:
        assert station_trips[0]["departure"] == "15:00", "Shah should keep original 15:00 time (nonexistent family not affected)"
