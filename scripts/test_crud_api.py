"""
Smoke test all K1 CRUD endpoints against the live API.
Run: python scripts/test_crud_api.py
"""
import urllib.request
import json

BASE = "https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default"

passed = 0
failed = 0

def req(method, path, body=None):
    data = json.dumps(body).encode() if body else None
    r = urllib.request.Request(
        BASE + path, data=data,
        headers={"Content-Type": "application/json"}, method=method
    )
    try:
        res = urllib.request.urlopen(r)
        raw = json.loads(res.read())
        return res.status, json.loads(raw["body"]) if isinstance(raw.get("body"), str) else raw
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

def check(label, status, body, expected_status, check_fn=None):
    global passed, failed
    ok = status == expected_status and (check_fn is None or check_fn(body))
    icon = "✅" if ok else "❌"
    print(f"  {icon} {label} → {status}")
    if not ok:
        print(f"     Expected {expected_status}, got {status}")
        if check_fn and status == expected_status:
            print(f"     Body: {json.dumps(body)[:200]}")
        failed += 1
    else:
        passed += 1

print("\n══ GET /guests ═════════════════════════")
s, b = req("GET", "/guests")
check("returns 200 with guests list", s, b, 200, lambda b: "guests" in b and len(b["guests"]) > 0)

print("\n══ POST /guests ════════════════════════")
s, b = req("POST", "/guests", {"name": "Test Guest", "family": "TestFamily", "needs_room": "yes", "needs_vehicle": "no"})
check("creates guest with 201", s, b, 201, lambda b: "guest" in b and b["guest"]["name"] == "Test Guest")
new_gid = b.get("guest", {}).get("guestID") if s == 201 else None
check("auto-assigns guestID", s, b, 201, lambda b: b.get("guest", {}).get("guestID", "").startswith("g"))

s, b = req("POST", "/guests", {"family": "NoName"})
check("missing name → 400", s, b, 400)

print("\n══ PUT /guests/{guestID} ═══════════════")
if new_gid:
    s, b = req("PUT", f"/guests/{new_gid}", {"needs_room": "undecided"})
    check("updates guest field", s, b, 200, lambda b: b.get("guest", {}).get("needs_room") == "undecided")
    check("guestID unchanged", s, b, 200, lambda b: b.get("guest", {}).get("guestID") == new_gid)

s, b = req("PUT", "/guests/g99999", {"name": "Ghost"})
check("unknown guestID → 404", s, b, 404)

print("\n══ DELETE /guests/{guestID} ════════════")
if new_gid:
    s, b = req("DELETE", f"/guests/{new_gid}")
    check("deletes guest → 200", s, b, 200, lambda b: b.get("deleted") == new_gid)

# Try deleting locked guest (g7)
s, b = req("DELETE", "/guests/g7")
check("locked guest → 400", s, b, 400)

# Try deleting checked-in guest (g11)
s, b = req("DELETE", "/guests/g11")
check("checked-in guest → 400", s, b, 400)

print("\n══ GET /rooms ══════════════════════════")
s, b = req("GET", "/rooms")
check("returns 200 with rooms list", s, b, 200, lambda b: "rooms" in b and len(b["rooms"]) > 0)

print("\n══ POST /rooms ═════════════════════════")
s, b = req("POST", "/rooms", {"number": "999", "capacity": 4, "floor": 5, "near_lift": True, "nearby": [], "available": True})
check("creates room with 201", s, b, 201, lambda b: b.get("room", {}).get("number") == "999")

s, b = req("POST", "/rooms", {"capacity": 4})
check("missing number → 400", s, b, 400)

print("\n══ PUT /rooms/{number} ═════════════════")
s, b = req("PUT", "/rooms/999", {"capacity": 6, "available": False})
check("updates room capacity", s, b, 200, lambda b: b.get("room", {}).get("capacity") == 6)
check("updates availability", s, b, 200, lambda b: b.get("room", {}).get("available") is False)

s, b = req("PUT", "/rooms/99999", {"capacity": 2})
check("unknown room → 404", s, b, 404)

print("\n══ GET /vehicles ═══════════════════════")
s, b = req("GET", "/vehicles")
check("returns 200 with vehicles list", s, b, 200, lambda b: "vehicles" in b and len(b["vehicles"]) > 0)

print("\n══ POST /vehicles ══════════════════════")
s, b = req("POST", "/vehicles", {"name": "Test Van", "seats": 8, "available_from": "10:00"})
check("creates vehicle with 201", s, b, 201, lambda b: b.get("vehicle", {}).get("name") == "Test Van")

s, b = req("POST", "/vehicles", {"seats": 4})
check("missing name → 400", s, b, 400)

print("\n══ PUT /vehicles/{name} ════════════════")
import urllib.parse
s, b = req("PUT", f"/vehicles/{urllib.parse.quote('Test Van')}", {"available": False, "seats": 6})
check("updates vehicle", s, b, 200, lambda b: b.get("vehicle", {}).get("available") is False)

s, b = req("PUT", f"/vehicles/{urllib.parse.quote('NonExistent Van')}", {"seats": 2})
check("unknown vehicle → 404", s, b, 404)

print("\n══ GET /config ═════════════════════════")
s, b = req("GET", "/config")
check("returns config", s, b, 200, lambda b: "config" in b and "arrival_time" in b["config"])
check("has event_start", s, b, 200, lambda b: "event_start" in b.get("config", {}))

print("\n══ PUT /config ═════════════════════════")
orig_arrival = b.get("config", {}).get("arrival_time") if s == 200 else "14:00"
s, b = req("PUT", "/config", {"arrival_time": "16:00"})
check("updates config key", s, b, 200, lambda b: b.get("config", {}).get("arrival_time") == "16:00")

# Restore original
req("PUT", "/config", {"arrival_time": orig_arrival})

print(f"\n══ RESULTS ═════════════════════════════")
print(f"  Passed: {passed}")
print(f"  Failed: {failed}")
print(f"  Total:  {passed + failed}")
if failed == 0:
    print("  ✅ All endpoints working correctly")
else:
    print(f"  ❌ {failed} test(s) failed")
