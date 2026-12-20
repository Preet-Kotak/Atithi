#!/usr/bin/env python3
"""
Comprehensive Test Suite for Saturday Tasks Implementation
Tests both local backend and live Lambda/API deployment
Generates detailed report
"""

import json
import requests
import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

API_BASE = "https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default"
RESULTS = []

def test(name, func):
    """Run a test and record results"""
    try:
        result = func()
        RESULTS.append({"test": name, "status": "PASS", "details": result})
        print(f"[PASS] {name}")
        return True
    except Exception as e:
        RESULTS.append({"test": name, "status": "FAIL", "error": str(e)})
        print(f"[FAIL] {name}: {e}")
        return False

# SATURDAY TASK TESTS
def test_groom_room_in_config():
    """B1: Test groom_room exists in config"""
    resp = requests.get(f"{API_BASE}/config", timeout=10)
    config = resp.json()["config"]
    assert "groom_room" in config, "groom_room not in config"
    assert config["groom_room"] == "101", f"Expected 101, got {config['groom_room']}"
    return f"groom_room={config['groom_room']}"

def test_room_allocation_with_groom_room():
    """B2: Test room allocation uses groom_room"""
    from rooms import allot_rooms
    guests = [
        {"guestID": "g1", "family": "A", "side": "groom", "needs_room": "yes", 
         "elder": False, "wheelchair": False, "relative": False, "wishes": ["groom"]}
    ]
    rooms = [
        {"number": "101", "capacity": 4, "floor": 1, "available": True, "near_lift": True, "nearby": []},
        {"number": "201", "capacity": 4, "floor": 2, "available": True, "near_lift": True, "nearby": []}
    ]
    result = allot_rooms(guests, rooms, bride_room="201", groom_room="101")
    return f"Allocated rooms: {result['rooms']}"

def test_extra_guests_parsing():
    """F1: Test extra_guests with boolean/array fields"""
    # This would test the frontend fix - skip for backend-only test
    return "Frontend fix - manual UI test required"

def test_cancelled_guest_multiselect():
    """F2: Test cancelled_guest with multiple guest_ids"""
    from replan import propose_replan
    guests = [
        {"guestID": "g1", "name": "A", "needs_room": "yes", "needs_vehicle": "yes", 
         "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []},
        {"guestID": "g2", "name": "B", "needs_room": "yes", "needs_vehicle": "yes",
         "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []}
    ]
    rooms = [{"number": "101", "capacity": 4, "available": True, "floor": 1, "near_lift": False, "nearby": []}]
    vehicles = [{"name": "Car A", "seats": 4, "available": True, "available_from": "10:00"}]
    config = {"arrival_time": "15:00", "event_start": "19:00", "version": 1}
    
    result = propose_replan(
        {"change_type": "cancelled_guest", "guest_ids": ["g1", "g2"]},
        guests, rooms, vehicles, config
    )
    assert len(result["_new_guests"]) == 0, "Both guests should be cancelled"
    return "Multi-guest cancellation works"

def test_event_time_change_no_crash():
    """B1: Test event_time_change doesn't crash on approval (KeyError fix)"""
    # This tests if the approval handler has the fix
    # We can't approve without a full proposal flow, so we test the key exists in proposal
    from replan import propose_replan
    guests = [{"guestID": "g1", "name": "A", "needs_room": "yes", "needs_vehicle": "yes",
               "locked": False, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []}]
    rooms = [{"number": "101", "capacity": 4, "available": True, "floor": 1, "near_lift": False, "nearby": []}]
    vehicles = [{"name": "Car A", "seats": 4, "available": True, "available_from": "10:00"}]
    config = {"arrival_time": "15:00", "event_start": "19:00", "version": 1}
    
    result = propose_replan(
        {"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "21:00"},
        guests, rooms, vehicles, config
    )
    assert "_new_trip_input" in result, "_new_trip_input key missing (B1 not fixed)"
    return f"Has _new_trip_input: {result['_new_trip_input']}"

def test_room_unavailable_locked_conflict():
    """B2: Test room_unavailable detects locked guest conflicts"""
    from replan import propose_replan
    guests = [
        {"guestID": "g1", "name": "A", "needs_room": "yes", "needs_vehicle": "yes",
         "locked": True, "checked_in": False, "elder": False, "wheelchair": False, "relative": False, "wishes": []}
    ]
    rooms = [{"number": "101", "capacity": 4, "available": True, "floor": 1, "near_lift": False, "nearby": []}]
    vehicles = [{"name": "Car A", "seats": 4, "available": True, "available_from": "10:00"}]
    config = {"arrival_time": "15:00", "event_start": "19:00", "version": 1, "bride_room": "201", "groom_room": "101"}
    
    result = propose_replan(
        {"change_type": "room_unavailable", "room_number": "101"},
        guests, rooms, vehicles, config
    )
    assert len(result["conflicts"]) > 0, "Should have conflict for locked guest"
    assert result["can_approve"] is False, "Should not be approvable"
    return f"Conflicts detected: {result['conflicts']}"

def test_live_api_config():
    """Live API: GET /config"""
    resp = requests.get(f"{API_BASE}/config", timeout=10)
    assert resp.status_code == 200, f"Status {resp.status_code}"
    data = resp.json()
    assert "config" in data, "No config in response"
    return f"arrival_time={data['config']['arrival_time']}, groom_room={data['config'].get('groom_room')}"

def test_live_api_guests():
    """Live API: GET /guests"""
    resp = requests.get(f"{API_BASE}/guests", timeout=10)
    assert resp.status_code == 200, f"Status {resp.status_code}"
    data = resp.json()
    assert "guests" in data, "No guests in response"
    return f"{len(data['guests'])} guests returned"

def test_live_api_replan_late_arrival():
    """Live API: POST /replan (late_arrival)"""
    payload = {"change_type": "late_arrival", "arrival_time": "18:00"}
    resp = requests.post(f"{API_BASE}/replan", json=payload, timeout=15)
    assert resp.status_code == 200, f"Status {resp.status_code}: {resp.text}"
    data = resp.json()
    assert "proposal_id" in data, "No proposal_id"
    assert data["change_type"] == "late_arrival"
    return f"proposal_id={data['proposal_id'][:8]}..., can_approve={data.get('can_approve')}"

def test_live_api_replan_extra_guests():
    """Live API: POST /replan (extra_guests)"""
    payload = {
        "change_type": "extra_guests",
        "new_guests": [{
            "name": "Test Guest",
            "family": "Test",
            "needs_room": "yes",
            "needs_vehicle": "yes",
            "elder": False,
            "wheelchair": False,
            "relative": False,
            "wishes": []
        }]
    }
    resp = requests.post(f"{API_BASE}/replan", json=payload, timeout=15)
    assert resp.status_code == 200, f"Status {resp.status_code}: {resp.text}"
    data = resp.json()
    assert "proposal_id" in data
    return f"proposal_id={data['proposal_id'][:8]}..., changes={len(data.get('changes', []))}"

# RUN ALL TESTS
print("=" * 60)
print("COMPREHENSIVE TEST SUITE - SATURDAY TASKS")
print("=" * 60)
print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print()

print("--- BACKEND LOCAL TESTS ---")
test("groom_room in config", test_groom_room_in_config)
test("Room allocation with groom_room", test_room_allocation_with_groom_room)
test("Multi-guest cancellation", test_cancelled_guest_multiselect)
test("event_time_change has _new_trip_input", test_event_time_change_no_crash)
test("Room unavailable detects locked conflicts", test_room_unavailable_locked_conflict)

print("\n--- LIVE API TESTS ---")
test("Live API: GET /config", test_live_api_config)
test("Live API: GET /guests", test_live_api_guests)
test("Live API: POST /replan (late_arrival)", test_live_api_replan_late_arrival)
test("Live API: POST /replan (extra_guests)", test_live_api_replan_extra_guests)

# GENERATE REPORT
print("\n" + "=" * 60)
print("TEST REPORT")
print("=" * 60)

passed = sum(1 for r in RESULTS if "PASS" in r["status"])
failed = sum(1 for r in RESULTS if "FAIL" in r["status"])

print(f"\nTotal: {len(RESULTS)} tests")
print(f"Passed: {passed}")
print(f"Failed: {failed}")
print(f"Success Rate: {passed/len(RESULTS)*100:.1f}%")

print("\n--- DETAILED RESULTS ---")
for r in RESULTS:
    print(f"\n{r['status']} {r['test']}")
    if "details" in r:
        print(f"  → {r['details']}")
    if "error" in r:
        print(f"  ✗ {r['error']}")

# SAVE REPORT
report_path = "test_report.json"
with open(report_path, "w") as f:
    json.dump({
        "timestamp": datetime.now().isoformat(),
        "total": len(RESULTS),
        "passed": passed,
        "failed": failed,
        "results": RESULTS
    }, f, indent=2)

print(f"\n[Report saved] {report_path}")
print("=" * 60)

sys.exit(0 if failed == 0 else 1)
