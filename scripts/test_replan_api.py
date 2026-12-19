"""Quick smoke test of the live /replan, /approve and /reject endpoints."""
import urllib.request
import json

BASE = "https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default"

def post(path, body):
    data = json.dumps(body).encode()
    req  = urllib.request.Request(
        BASE + path, data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        res  = urllib.request.urlopen(req)
        raw  = json.loads(res.read())
        return res.status, json.loads(raw["body"]) if isinstance(raw.get("body"), str) else raw
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

# 1. Replan — late arrival
print("=== POST /replan (late_arrival) ===")
status, body = post("/replan", {"change_type": "late_arrival", "arrival_time": "18:00"})
print(f"Status: {status}")
print(f"proposal_id: {body.get('proposal_id')}")
print(f"can_approve: {body.get('can_approve')}")
print(f"changes: {len(body.get('changes', []))} change(s)")
print(f"conflicts: {body.get('conflicts', [])}")
proposal_id  = body.get("proposal_id")
base_version = body.get("base_version")
print()

# 2. Reject
print("=== POST /reject ===")
status, body = post("/reject", {"proposal_id": proposal_id})
print(f"Status: {status}")
print(f"Message: {body.get('message')}")
print()

# 3. Replan again and approve
print("=== POST /replan again + approve ===")
status2, body2 = post("/replan", {"change_type": "late_arrival", "arrival_time": "18:00"})
proposal_id2  = body2.get("proposal_id")
base_version2 = body2.get("base_version")
print(f"New proposal_id: {proposal_id2}")

status3, body3 = post("/approve", {"proposal_id": proposal_id2, "base_version": base_version2})
print(f"Approve status: {status3}")
if status3 == 200:
    print(f"Rooms after approve: {list(body3.get('rooms', {}).keys())}")
    station = [t for t in body3.get('trips', []) if t['leg'] == 'station_to_hotel']
    print(f"Station pickup departure: {station[0]['departure'] if station else 'none'}")
else:
    print(f"Error: {body3}")
print()

# 4. Try to approve again (stale)
print("=== POST /approve again (should be 409) ===")
status4, body4 = post("/approve", {"proposal_id": proposal_id2, "base_version": base_version2})
print(f"Status: {status4} (expected 409)")
print(f"Error: {body4.get('error')}")
