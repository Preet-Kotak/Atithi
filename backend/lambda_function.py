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


def lambda_handler(event, context):
    guests   = fix(guests_table.scan()["Items"])
    rooms    = fix(rooms_table.scan()["Items"])
    vehicles = fix(vehicles_table.scan()["Items"])

    # Read config — fall back to defaults if table is empty
    config_items = {item["key"]: item["value"] for item in config_table.scan()["Items"]}
    arrival_time = config_items.get("arrival_time", "15:00")
    event_start  = config_items.get("event_start",  "19:30")
    bride_room   = config_items.get("bride_room",   None)

    # ── Room plan ─────────────────────────────────────────────────────────────
    room_plan = allot_rooms(
        guests, rooms,
        bride_room=bride_room,
    )

    names = {g["guestID"]: g.get("name", g["guestID"]) for g in guests}

    def enrich(ids):
        return [{"id": gid, "name": names.get(gid, gid)} for gid in ids]

    room_plan["rooms"]     = {room: enrich(ids) for room, ids in room_plan.get("rooms", {}).items()}
    room_plan["pending"]   = enrich(room_plan.get("pending", []))
    room_plan["unassigned"]= enrich(room_plan.get("unassigned", []))

    # ── Trip plan ─────────────────────────────────────────────────────────────
    trip_plan = plan_trips(
        guests,
        vehicles,
        arrival_time,
        event_start,
    )

    # ── Merge all warnings ────────────────────────────────────────────────────
    all_warnings = room_plan.pop("warnings", []) + trip_plan.get("warnings", [])

    response = {
        **room_plan,
        "trips":           trip_plan["trips"],
        "standby":         trip_plan["standby"],
        "vehicle_pending": trip_plan["pending"],
        "warnings":        all_warnings,
        "meta": {
            "arrival_time": arrival_time,
            "event_start":  event_start,
        },
    }

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(response),
    }
