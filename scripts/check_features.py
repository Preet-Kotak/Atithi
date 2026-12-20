"""Check which features are visible in the current live plan."""
import urllib.request, json

BASE = "https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default"
res  = urllib.request.urlopen(BASE + "/hello")
raw  = json.loads(res.read())
plan = json.loads(raw["body"]) if isinstance(raw.get("body"), str) else raw

print("=== FEATURES CHECK ===\n")

rooms = plan.get("rooms", {})
print(f"✅ Rooms assigned: {len(rooms)} rooms")

pending = plan.get("pending", [])
print(f"{'✅' if pending else '❌'} Room pending (undecided): {len(pending)} guests — {[g['name'] for g in pending]}")

unassigned = plan.get("unassigned", [])
print(f"{'✅' if unassigned else '❌'} Unassigned (no room): {len(unassigned)} guests — {[g['name'] for g in unassigned]}")

independent = plan.get("independent", [])
print(f"{'✅' if independent else '❌'} Independent guests: {len(independent)} — {[g['name'] for g in independent]}")

trips = plan.get("trips", {})
if isinstance(trips, dict):
    total = sum(len(v) for v in trips.values())
    print(f"{'✅' if trips else '❌'} Trips (multi-event): {list(trips.keys())} — {total} total trips")
else:
    print(f"{'✅' if trips else '❌'} Trips (single-event): {len(trips)} trips")

standby = plan.get("standby")
print(f"{'✅' if standby else '❌'} Standby car: {standby['car'] if standby else 'None'}")

vpending = plan.get("vehicle_pending", [])
print(f"{'✅' if vpending else '❌'} Vehicle pending: {vpending}")

warnings = plan.get("warnings", [])
print(f"{'✅' if warnings else '❌'} Warnings: {len(warnings)}")

conflicts = plan.get("conflicts", [])
print(f"{'✅' if conflicts else '❌'} Conflicts: {len(conflicts)}")

insights = plan.get("insights")
print(f"{'✅' if insights else '❌'} Capacity insights: {insights.get('note','') if insights else 'None'}")

config = plan.get("meta", {})
print(f"\n📋 Meta: arrival={config.get('arrival_time')} event={config.get('event_start')}")

# Check for locked/checked-in guests in rooms
locked = []
checked = []
for room, data in rooms.items():
    guests = data["guests"] if isinstance(data, dict) else data
    for g in guests:
        gid = g["id"] if isinstance(g, dict) else g
        print_name = g.get("name", gid) if isinstance(g, dict) else gid

print(f"\n=== MISSING FEATURES ===")
if not pending:    print("❌ No pending guests — add a guest with needs_room=undecided")
if not unassigned: print("❌ No unassigned guests — rooms have space for all")
if not independent:print("❌ No independent guests showing")
if not conflicts:  print("❌ No conflicts — lock a guest and close their room to show conflicts")
if not vpending:   print("❌ No vehicle pending")
if not standby:    print("❌ No standby car")
