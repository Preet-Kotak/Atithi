"""
Interactive demo of the replan flow.
Shows before/after clearly in the terminal.
"""
import urllib.request
import json

BASE = "https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default"

def get(path):
    res = urllib.request.urlopen(BASE + path)
    raw = json.loads(res.read())
    return json.loads(raw["body"]) if isinstance(raw.get("body"), str) else raw

def post(path, body):
    data = json.dumps(body).encode()
    req  = urllib.request.Request(
        BASE + path, data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        res = urllib.request.urlopen(req)
        raw = json.loads(res.read())
        return res.status, json.loads(raw["body"]) if isinstance(raw.get("body"), str) else raw
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

def show_plan(plan, label="PLAN"):
    print(f"\n{'='*50}")
    print(f"  {label}")
    print(f"{'='*50}")
    print(f"  Arrival time : {plan.get('meta', {}).get('arrival_time', '?')}")
    print(f"  Event start  : {plan.get('meta', {}).get('event_start', '?')}")
    print(f"\n  ROOMS:")
    for room, data in sorted(plan.get('rooms', {}).items()):
        guests = data['guests'] if isinstance(data, dict) else data
        cap    = data['capacity'] if isinstance(data, dict) else '?'
        names  = ', '.join(g['name'] for g in guests)
        print(f"    Room {room} ({len(guests)}/{cap}): {names}")
    pending = plan.get('pending', [])
    if pending:
        print(f"\n  PENDING: {', '.join(g['name'] for g in pending)}")
    unassigned = plan.get('unassigned', [])
    if unassigned:
        print(f"  UNASSIGNED: {', '.join(g['name'] for g in unassigned)}")
    print(f"\n  TRIPS:")
    for t in plan.get('trips', []):
        leg = "Station→Hotel" if t['leg'] == 'station_to_hotel' else "Hotel→Venue "
        missed = " ⚠ MISSES CEREMONY" if t.get('misses_ceremony') else ""
        print(f"    {leg} | {t['car']} | {t['departure']}→{t['arrival']} | {', '.join(t['rider_names'])}{missed}")
    warnings = plan.get('warnings', [])
    if warnings:
        print(f"\n  WARNINGS:")
        for w in warnings:
            print(f"    ⚠ {w}")

def show_diff(proposal):
    print(f"\n{'='*50}")
    print(f"  PROPOSED CHANGES  (can_approve: {proposal['can_approve']})")
    print(f"{'='*50}")
    if proposal['conflicts']:
        print(f"  CONFLICTS (must resolve before approving):")
        for c in proposal['conflicts']:
            print(f"    ✗ {c}")
    if proposal['changes']:
        room_changes = [c for c in proposal['changes'] if 'room' in c['type'] or c['type'] in ('new','removed','moved')]
        trip_changes = [c for c in proposal['changes'] if 'trip' in c['type']]
        if room_changes:
            print(f"\n  Room changes ({len(room_changes)}):")
            for c in room_changes[:10]:  # show first 10
                if c['type'] == 'moved':
                    print(f"    {c['guestID']}: Room {c['from_room']} → Room {c['to_room']} ({c['reason']})")
                elif c['type'] == 'new':
                    print(f"    {c['guestID']}: NEW guest → Room {c.get('room','?')} ({c['reason']})")
                elif c['type'] == 'removed':
                    print(f"    {c['guestID']}: REMOVED from Room {c['from_room']} ({c['reason']})")
            if len(room_changes) > 10:
                print(f"    ... and {len(room_changes)-10} more")
        if trip_changes:
            print(f"\n  Trip changes ({len(trip_changes)}):")
            for c in trip_changes[:5]:
                if c['type'] == 'trip_changed':
                    print(f"    {c['car']} {c['leg']}: {c['old_departure']}→{c['old_arrival']} becomes {c['new_departure']}→{c['new_arrival']}")
                else:
                    print(f"    {c['type']}: {c['car']} {c['leg']} riders={c['riders']}")


# ── STEP 1: Show current plan ─────────────────────────────────────────────────
print("\n📋 STEP 1: Current plan (before any change)")
plan = get("/hello")
show_plan(plan, "CURRENT PLAN")

# ── STEP 2: Replan — late arrival ─────────────────────────────────────────────
print("\n\n🚂 STEP 2: Shah family train is 4 hours late (arriving 18:00 instead of 14:00)")
input("  Press Enter to run replan...")
status, proposal = post("/replan", {"change_type": "late_arrival", "arrival_time": "18:00"})
show_diff(proposal)
show_plan(proposal["before"], "BEFORE")
show_plan(proposal["after"],  "AFTER (proposed)")

# ── STEP 3: Approve ───────────────────────────────────────────────────────────
print(f"\n\n✅ STEP 3: Approve the proposal? (proposal_id: {proposal['proposal_id'][:8]}...)")
choice = input("  Type 'yes' to approve, anything else to reject: ").strip().lower()

if choice == 'yes':
    status, result = post("/approve", {
        "proposal_id": proposal["proposal_id"],
        "base_version": proposal["base_version"]
    })
    if status == 200:
        print("\n  ✅ Approved! Plan saved.")
        show_plan(result, "SAVED PLAN (after approve)")
    else:
        print(f"\n  ✗ Error: {result}")
else:
    status, result = post("/reject", {"proposal_id": proposal["proposal_id"]})
    print(f"\n  ❌ Rejected. {result.get('message', '')}")
    print("  Plan unchanged — still showing original.")
    show_plan(plan, "CURRENT PLAN (unchanged)")
