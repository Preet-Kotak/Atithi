#!/usr/bin/env python3
"""Test the live API Gateway endpoints with all replan change types."""

import json
import requests
from pprint import pprint

API = "https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default"

def test_endpoint(name, method, path, data=None):
    print(f"\n{'='*60}")
    print(f"TEST: {name}")
    print(f"{'='*60}")
    url = f"{API}/{path}"
    try:
        if method == "GET":
            resp = requests.get(url, timeout=10)
        else:
            resp = requests.post(url, json=data, timeout=10)
        
        print(f"Status: {resp.status_code}")
        result = resp.json()
        pprint(result, width=100, depth=3)
        return result
    except Exception as e:
        print(f"ERROR: {e}")
        return None

# GET endpoints
print("\n" + "="*60)
print("TESTING GET ENDPOINTS")
print("="*60)

test_endpoint("GET /config (check groom_room)", "GET", "config")
test_endpoint("GET /guests", "GET", "guests")
test_endpoint("GET /rooms", "GET", "rooms")
test_endpoint("GET /vehicles", "GET", "vehicles")

# Replan endpoints
print("\n" + "="*60)
print("TESTING REPLAN ENDPOINTS")
print("="*60)

test_endpoint(
    "POST /replan - late_arrival",
    "POST",
    "replan",
    {"change_type": "late_arrival", "arrival_time": "18:00"}
)

test_endpoint(
    "POST /replan - extra_guests",
    "POST",
    "replan",
    {
        "change_type": "extra_guests",
        "new_guests": [
            {
                "name": "Test Guest",
                "family": "TestFamily",
                "needs_room": "yes",
                "needs_vehicle": "yes",
                "side": "bride",
                "elder": False,
                "wheelchair": False,
                "relative": False,
                "wishes": []
            }
        ]
    }
)

test_endpoint(
    "POST /replan - cancelled_guest",
    "POST",
    "replan",
    {"change_type": "cancelled_guest", "guest_ids": ["g50"]}
)

test_endpoint(
    "POST /replan - room_unavailable (with locked guest conflict)",
    "POST",
    "replan",
    {
        "change_type": "room_unavailable",
        "room_number": "202",
        "reason": "Plumbing issue"
    }
)

test_endpoint(
    "POST /replan - vehicle_breakdown",
    "POST",
    "replan",
    {
        "change_type": "vehicle_breakdown",
        "vehicle_name": "Car B",
        "available_from": "16:00"
    }
)

test_endpoint(
    "POST /replan - event_time_change",
    "POST",
    "replan",
    {
        "change_type": "event_time_change",
        "event_name": "Sangeet",
        "new_start": "21:00",
        "new_place": "Grand Ballroom",
        "travel_minutes": 35
    }
)

print("\n" + "="*60)
print("ALL API TESTS COMPLETED")
print("="*60)
