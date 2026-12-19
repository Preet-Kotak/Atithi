import json
from decimal import Decimal
import boto3
import uuid as uuid_module
from rooms import allot_rooms
from trips import plan_trips
from replan import propose_replan

db = boto3.resource("dynamodb", region_name="ap-southeast-2")
guests_table    = db.Table("guests")
rooms_table     = db.Table("rooms")
vehicles_table  = db.Table("vehicles")
config_table    = db.Table("config")
proposals_table = db.Table("proposals")


def next_guest_id(guests):
    """Generate next guestID as g{n+1} based on existing guests."""
    nums = []
    for g in guests:
        gid = g.get("guestID", "")
        if gid.startswith("g") and gid[1:].isdigit():
            nums.append(int(gid[1:]))
    return f"g{max(nums, default=0) + 1}"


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
    path   = event.get("path") or event.get("rawPath") or "/hello"
    # Strip the stage prefix e.g. /default/replan → /replan
    for prefix in ("/default", "/prod", "/staging"):
        if path.startswith(prefix + "/"):
            path = path[len(prefix):]
            break

    headers = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }

    def respond(status, body):
        return {"statusCode": status, "headers": headers, "body": json.dumps(body)}

    # ── OPTIONS preflight ─────────────────────────────────────────────────────
    if method == "OPTIONS":
        return respond(200, {})

    # ── POST /replan ──────────────────────────────────────────────────────────
    if path.endswith("/replan") and method == "POST":
        try:
            change = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})

        config = {
            "arrival_time": config_items.get("arrival_time", "15:00"),
            "event_start":  config_items.get("event_start",  "19:30"),
            "bride_room":   config_items.get("bride_room"),
            "version":      config_items.get("version", "1"),
        }

        result = propose_replan(change, guests, rooms, vehicles, config)

        if "error" in result:
            return respond(400, result)

        # Strip internal keys before storing and returning
        internal_keys = ["_new_guests", "_new_arrival", "_new_event", "_new_vehicles", "_new_rooms"]
        to_store = {k: v for k, v in result.items()}

        # Store proposal in DynamoDB
        from datetime import datetime, timezone
        to_store["created_at"] = datetime.now(timezone.utc).isoformat()
        to_store["status"]     = "pending"

        # Convert to Decimal-safe for DynamoDB
        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj

        proposals_table.put_item(Item=to_decimal(to_store))

        # Return without internal keys
        public = {k: v for k, v in result.items() if k not in internal_keys}
        return respond(200, public)

    # ── POST /approve ─────────────────────────────────────────────────────────
    if path.endswith("/approve") and method == "POST":
        try:
            body = json.loads(event.get("body") or "{}")
            proposal_id  = body["proposal_id"]
            base_version = int(body["base_version"])
        except (json.JSONDecodeError, TypeError, KeyError, ValueError):
            return respond(400, {"error": "Required: proposal_id and base_version"})

        # Load proposal
        item = proposals_table.get_item(Key={"proposal_id": proposal_id}).get("Item")
        if not item:
            return respond(404, {"error": "Proposal not found"})
        item = fix(item)

        if item.get("status") == "approved":
            return respond(409, {"error": "Proposal already approved"})

        # Version check
        current_version = int(config_items.get("version", 1))
        if base_version != current_version:
            return respond(409, {"error": "Plan was updated by someone else. Refresh and try again."})

        # Apply new state to DynamoDB
        new_guests   = item["_new_guests"]
        new_arrival  = item["_new_arrival"]
        new_event    = item["_new_event"]
        new_vehicles = item["_new_vehicles"]

        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj

        # Rewrite guests table — delete old guests first, then write new state
        # This handles cancelled guests correctly (they get removed from DynamoDB)
        existing_guest_ids = {g["guestID"] for g in guests}  # current state
        new_guest_ids      = {g["guestID"] for g in new_guests}
        deleted_ids        = existing_guest_ids - new_guest_ids

        with guests_table.batch_writer() as batch:
            # Delete cancelled guests
            for gid in deleted_ids:
                batch.delete_item(Key={"guestID": gid})
            # Write new/updated guests
            for g in new_guests:
                batch.put_item(Item=to_decimal(g))

        # Update vehicles — delete removed cars, write updated ones
        existing_vehicle_names = {v["name"] for v in vehicles}
        new_vehicle_names      = {v["name"] for v in new_vehicles}
        deleted_vehicles       = existing_vehicle_names - new_vehicle_names

        with vehicles_table.batch_writer() as batch:
            for name in deleted_vehicles:
                batch.delete_item(Key={"name": name})
            for v in new_vehicles:
                batch.put_item(Item=to_decimal(v))

        # Update config arrival_time and event_start
        config_table.put_item(Item={"key": "arrival_time", "value": new_arrival})
        config_table.put_item(Item={"key": "event_start",  "value": new_event})

        # Increment version
        new_version = current_version + 1
        config_table.put_item(Item={"key": "version", "value": str(new_version)})

        # Mark proposal approved
        from datetime import datetime, timezone
        proposals_table.update_item(
            Key={"proposal_id": proposal_id},
            UpdateExpression="SET #s = :s, approved_at = :t",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": "approved", ":t": datetime.now(timezone.utc).isoformat()},
        )

        # Return fresh plan
        fresh_guests   = fix(guests_table.scan()["Items"])
        fresh_vehicles = fix(vehicles_table.scan()["Items"])
        fresh_config   = {i["key"]: i["value"] for i in config_table.scan()["Items"]}
        return respond(200, build_plan(fresh_guests, rooms, fresh_vehicles, fresh_config))

    # ── POST /reject ──────────────────────────────────────────────────────────
    if path.endswith("/reject") and method == "POST":
        try:
            body        = json.loads(event.get("body") or "{}")
            proposal_id = body["proposal_id"]
        except (json.JSONDecodeError, TypeError, KeyError):
            return respond(400, {"error": "Required: proposal_id"})

        item = proposals_table.get_item(Key={"proposal_id": proposal_id}).get("Item")
        if not item:
            return respond(404, {"error": "Proposal not found"})

        from datetime import datetime, timezone
        proposals_table.update_item(
            Key={"proposal_id": proposal_id},
            UpdateExpression="SET #s = :s, rejected_at = :t",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": "rejected", ":t": datetime.now(timezone.utc).isoformat()},
        )

        return respond(200, {"message": "Proposal rejected. No changes made."})

    # ── POST /hello (sharing preview) ─────────────────────────────────────────
    if method == "POST":
        try:
            body    = json.loads(event.get("body") or "{}")
            sharing = body.get("sharing", [])
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})

        people = {g["guestID"]: g for g in guests}
        for override in sharing:
            gid = override.get("guestID")
            if gid not in people:
                return respond(400, {"error": f"Unknown guestID: {gid}"})
            if (people[gid].get("family") or "").strip():
                return respond(400, {"error": f"{gid} belongs to a family and cannot use sharing overrides"})

        overrides      = {o["guestID"]: o for o in sharing}
        preview_guests = [{**g, **overrides[g["guestID"]]} if g["guestID"] in overrides else g
                          for g in guests]

        plan = build_plan(preview_guests, rooms, vehicles, config_items)
        plan["sharing_preview"] = True
        return respond(200, plan)

    # ── GET: saved plan ───────────────────────────────────────────────────────
    return respond(200, build_plan(guests, rooms, vehicles, config_items))
