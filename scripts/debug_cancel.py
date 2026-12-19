import sys
sys.path.insert(0, "backend")
import json
from replan import propose_replan
from copy import deepcopy

DATA     = json.loads(open("demo/wedding.json").read())
GUESTS   = DATA["guests"]
ROOMS    = DATA["rooms"]
VEHICLES = DATA["vehicles"]
CONFIG   = {"arrival_time": DATA["arrival"], "event_start": DATA["event"]["start"],
            "bride_room": DATA["bride_room"], "version": 1}

vehicle_ids = [g["guestID"] for g in GUESTS
               if g.get("needs_vehicle") == "yes"
               and not g.get("locked") and not g.get("checked_in")]

print("Cancelling:", vehicle_ids)

result = propose_replan(
    {"change_type": "cancelled_guest", "guest_ids": vehicle_ids},
    GUESTS, ROOMS, VEHICLES, CONFIG
)

print("Conflicts:", result["conflicts"])
print("Trips left:")
for t in result["after"]["trips"]:
    print(f"  {t['leg']} {t['car']} riders={t['riders']}")
