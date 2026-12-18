import json
from decimal import Decimal
import boto3
from rooms import allot_rooms
from trips import plan_trips

db = boto3.resource("dynamodb", region_name="ap-southeast-2")
guests_table   = db.Table("guests")
rooms_table    = db.Table("rooms")
vehicles_table = db.Table("vehicles")
config_table   = db.Table("config")


def fix(obj):
    """Convert DynamoDB Decimal types to int/float for JSON serialisation."""
    if isinstance(obj, list):
        return [fix(i) for i in obj]
    if isinstance(obj, dict):
        return {k: fix(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return int(obj) if obj == int(obj) else float(obj)
    return obj


def build_plan(guests, rooms, vehicles, config_items):
    """Run room and trip planners and return merged response."""
    arrival_time = config_items.get("arrival_time", "15:00")
    event_start  = config_items.get("event_start",  "19:30")
    bride_room   = config_items.get("bride_room",   None)

    room_plan = allot_rooms(guests, rooms, bride_room=bride_room)

    names = {g["guestID"]: g.get("name", g["guestID"]) for g in guests}

    def enrich(ids):
        return [{"id": gid, "name": names.get(gid, gid)} for gid in ids]

    room_capacity = {str(r["number"]): r["capacity"] for r in rooms}

    room_plan["rooms"]      = {
        room: {"guests": enrich(ids), "capacity": room_capacity.get(room, len(ids))}
        for room, ids in room_plan.get("rooms", {}).items()
    }
    room_plan["pending"]    = enrich(room_plan.get("pending", []))
    room_plan["unassigned"] = enrich(room_plan.get("unassigned", []))

    trip_plan    = plan_trips(guests, vehicles, arrival_time, event_start)
    all_warnings = room_plan.pop("warnings", []) + trip_plan.get("warnings", [])

    # Independent guests (no family, needs_room=yes)
    independent = [
        {"id": g["guestID"], "name": g.get("name", g["guestID"])}
        for g in guests
        if not (g.get("family") or "").strip() and g.get("needs_room") == "yes"
    ]

    return {
        **room_plan,
        "trips":           trip_plan["trips"],
        "standby":         trip_plan["standby"],
        "vehicle_pending": trip_plan["pending"],
        "warnings":        all_warnings,
        "insights":        trip_plan.get("insights"),
        "independent":     independent,
        "meta": {
            "arrival_time": arrival_time,
            "event_start":  event_start,
        },
    }


def lambda_handler(event, context):
    guests   = fix(guests_table.scan()["Items"])
    rooms    = fix(rooms_table.scan()["Items"])
    vehicles = fix(vehicles_table.scan()["Items"])
    config_items = {item["key"]: item["value"] for item in config_table.scan()["Items"]}

    method = event.get("httpMethod") or event.get("requestContext", {}).get("http", {}).get("method", "GET")

    # ── POST: sharing preview (never saves) ──────────────────────────────────
    if method == "POST":
        try:
            body = json.loads(event.get("body") or "{}")
            sharing = body.get("sharing", [])
        except (json.JSONDecodeError, TypeError):
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                "body": json.dumps({"error": "Invalid JSON body"}),
            }

        # Validate: only independent guests (no family) can have sharing overrides
        people = {g["guestID"]: g for g in guests}
        for override in sharing:
            gid = override.get("guestID")
            if gid not in people:
                return {
                    "statusCode": 400,
                    "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                    "body": json.dumps({"error": f"Unknown guestID: {gid}"}),
                }
            if (people[gid].get("family") or "").strip():
                return {
                    "statusCode": 400,
                    "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
                    "body": json.dumps({"error": f"{gid} belongs to a family and cannot use sharing overrides"}),
                }

        # Apply overrides to a copy — never write back to DynamoDB
        preview_guests = []
        overrides = {o["guestID"]: o for o in sharing}
        for g in guests:
            if g["guestID"] in overrides:
                merged = {**g, **overrides[g["guestID"]]}
                # Strip gender/preference from response — never expose raw fields
                preview_guests.append(merged)
            else:
                preview_guests.append(g)

        plan = build_plan(preview_guests, rooms, vehicles, config_items)
        # Strip gender and sharing_preference from every guest in response
        plan["sharing_preview"] = True
        response_body = {k: v for k, v in plan.items()}

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps(response_body),
        }

    # ── GET: saved plan ───────────────────────────────────────────────────────
    plan = build_plan(guests, rooms, vehicles, config_items)

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(plan),
    }
