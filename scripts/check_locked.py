import json
import sys
sys.path.insert(0, "backend")
from rooms import allot_rooms

d = json.load(open("demo/wedding.json"))
plan = allot_rooms(d["guests"], d["rooms"], bride_room=d["bride_room"], groom_room=d["groom_room"])
locked = [g for g in d["guests"] if g.get("locked") or g.get("checked_in")]

print("Locked/checked-in guests:")
for g in locked:
    print(f"  {g['guestID']}: locked={g.get('locked')}, checked_in={g.get('checked_in')}")

print("\nAll room assignments:")
for room, gids in sorted(plan["rooms"].items()):
    print(f"  Room {room}: {gids}")

# Find which rooms contain locked guests
print("\nRooms with locked/checked-in guests:")
for g in locked:
    for room, gids in plan["rooms"].items():
        if g["guestID"] in gids:
            print(f"  {g['guestID']} -> Room {room}")
