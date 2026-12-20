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
    """Late arrival with family filter affects only that family"""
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
    
    # Only Shah family affected - only g1 should have trips in after
    all_riders = []
    for trip in result["after"]["trips"]:
        all_riders.extend(trip["riders"])
    
    assert "g1" in all_riders, "Shah family guest g1 should have trips"
    assert "g2" not in all_riders, "Patel family guest g2 should NOT have trips (filtered out)"
    
    # Before snapshot should still show both guests (baseline)
    before_riders = []
    for trip in result["before"]["trips"]:
        before_riders.extend(trip["riders"])
    
    assert "g1" in before_riders and "g2" in before_riders, "Before should show both guests"


def test_late_arrival_nonexistent_family():
    """Late arrival with nonexistent family filter shows no trips"""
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
    
    # No matching family - after trips should be empty
    assert len(result["after"]["trips"]) == 0, "No trips when family filter doesn't match"
    
    # Before should still have trips
    assert len(result["before"]["trips"]) >= 2, "Before should have trips"
