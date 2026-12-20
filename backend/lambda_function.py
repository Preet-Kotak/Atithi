import json
import hashlib
from decimal import Decimal
import boto3
import uuid as uuid_module
from rooms import GENDERS, PREFERENCES, allot_rooms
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
    groom_room   = config_items.get("groom_room",   None)

    # Multi-event: use parsed events list when present, fall back to single event_start
    events_raw = config_items.get("events")
    if events_raw:
        try:
            import json as _json
            events_parsed = _json.loads(events_raw) if isinstance(events_raw, str) else events_raw
        except (ValueError, TypeError):
            events_parsed = None
    else:
        events_parsed = None

    trip_input = events_parsed if events_parsed else event_start

    room_plan = allot_rooms(guests, rooms, bride_room=bride_room, groom_room=groom_room)

    # Create guest lookup with full metadata
    guest_lookup = {g["guestID"]: g for g in guests}

    def enrich(ids):
        result = []
        for gid in ids:
            g = guest_lookup.get(gid, {})
            result.append({
                "id": gid,
                "name": g.get("name", gid),
                "locked": g.get("locked"),
                "checked_in": g.get("checked_in"),
                "elder": g.get("elder"),
                "wheelchair": g.get("wheelchair"),
            })
        return result

    room_capacity = {str(r["number"]): r["capacity"] for r in rooms}

    room_plan["rooms"]      = {
        room: {"guests": enrich(ids), "capacity": room_capacity.get(room, len(ids))}
        for room, ids in room_plan.get("rooms", {}).items()
    }
    room_plan["pending"]    = enrich(room_plan.get("pending", []))
    room_plan["unassigned"] = enrich(room_plan.get("unassigned", []))

    trip_plan    = plan_trips(guests, vehicles, arrival_time, trip_input)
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


def sharing_token(guests, rooms, edits, config):
    """Detect changes since preview, independent of DynamoDB scan order."""
    state = [sorted(guests, key=lambda g: g["guestID"]),
             sorted(rooms, key=lambda r: str(r["number"])), edits,
             config.get("version"), config.get("bride_room"), config.get("groom_room")]
    return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()


def save_sharing(edits, config):
    """Write preferences and advance the plan version in one DynamoDB transaction."""
    version = config.get("version")
    values = {":next": {"S": str(int(version or 1) + 1)}}
    condition = "attribute_not_exists(#v)"
    if version is not None:
        condition = "#v = :current"
        values[":current"] = {"S" if isinstance(version, str) else "N": str(version)}
    writes = [{"Update": {
        "TableName": "config", "Key": {"key": {"S": "version"}},
        "ConditionExpression": condition, "UpdateExpression": "SET #v = :next",
        "ExpressionAttributeNames": {"#v": "value"}, "ExpressionAttributeValues": values,
    }}]
    for gid, choice in edits.items():
        writes.append({"Update": {
            "TableName": "guests", "Key": {"guestID": {"S": gid}},
            "ConditionExpression": "attribute_exists(guestID) AND needs_room = :yes AND "
                                   "(attribute_not_exists(#f) OR #f = :blank OR #f = :null)",
            "UpdateExpression": "SET gender = :gender, sharing_preference = :pref",
            "ExpressionAttributeNames": {"#f": "family"},
            "ExpressionAttributeValues": {
                ":gender": {"S": choice["gender"]}, ":pref": {"S": choice["sharing_preference"]},
                ":yes": {"S": "yes"}, ":blank": {"S": ""}, ":null": {"NULL": True},
            },
        }})
    client = boto3.client("dynamodb", region_name="ap-southeast-2")
    client.transact_write_items(TransactItems=writes)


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
    # URL-decode path so Car%20A becomes Car A
    from urllib.parse import unquote
    path = unquote(path)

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

    # ── GET /guests ───────────────────────────────────────────────────────────
    if path.endswith("/parse") and method == "POST":
        from message_parser import parse_message
        try:
            message = json.loads(event.get("body") or "{}")["message"]
        except (KeyError, ValueError, TypeError):
            return respond(400, {"error":"A message is required."})
        result = parse_message(message, config_items, guests, vehicles, rooms)
        return respond(400 if "error" in result else 200, result)

    if path.endswith("/guests") and method == "GET":
        return respond(200, {"guests": fix(guests_table.scan()["Items"])})

    # ── POST /guests ──────────────────────────────────────────────────────────
    if path.endswith("/guests") and method == "POST":
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        if not body.get("name"):
            return respond(400, {"error": "name is required"})
        # Auto-assign guestID based on existing guests
        all_guests = fix(guests_table.scan()["Items"])
        gid = next_guest_id(all_guests)
        new_guest = {
            "guestID":           gid,
            "name":              body.get("name"),
            "family":            body.get("family", ""),
            "side":              body.get("side", ""),
            "needs_room":        body.get("needs_room", "undecided"),
            "needs_vehicle":     body.get("needs_vehicle", "undecided"),
            "room":              body.get("room", ""),
            "locked":            body.get("locked", False),
            "checked_in":        body.get("checked_in", False),
            "elder":             body.get("elder", False),
            "wheelchair":        body.get("wheelchair", False),
            "relative":          body.get("relative", False),
            "wishes":            body.get("wishes", []),
            "gender":            body.get("gender", ""),
            "sharing_preference": body.get("sharing_preference", ""),
            "near_family":       body.get("near_family", ""),
        }
        # Remove empty string fields that aren't expected as empty strings
        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj
        guests_table.put_item(Item=to_decimal(new_guest))
        return respond(201, {"guest": new_guest})

    # ── PUT /guests/{guestID} ─────────────────────────────────────────────────
    # path e.g. /guests/g7
    if path.startswith("/guests/") and method == "PUT":
        gid = path.split("/guests/", 1)[1].strip("/")
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        existing = guests_table.get_item(Key={"guestID": gid}).get("Item")
        if not existing:
            return respond(404, {"error": f"Guest {gid} not found"})
        existing = fix(existing)
        updated = {**existing, **body, "guestID": gid}  # guestID is immutable
        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj
        guests_table.put_item(Item=to_decimal(updated))
        return respond(200, {"guest": fix(updated)})

    # ── DELETE /guests/{guestID} ──────────────────────────────────────────────
    if path.startswith("/guests/") and method == "DELETE":
        gid = path.split("/guests/", 1)[1].strip("/")
        existing = guests_table.get_item(Key={"guestID": gid}).get("Item")
        if not existing:
            return respond(404, {"error": f"Guest {gid} not found"})
        existing = fix(existing)
        if existing.get("locked") or existing.get("checked_in"):
            return respond(400, {"error": "Guest is locked or checked in"})
        guests_table.delete_item(Key={"guestID": gid})
        return respond(200, {"deleted": gid})

    # ── GET /summary ─────────────────────────────────────────────────────────
    if path.endswith("/summary") and method == "GET":
        # Rooms summary: run allot_rooms to get current assignments
        room_plan     = allot_rooms(guests, rooms)
        assigned_map  = room_plan.get("rooms", {})          # {"101": ["g1","g2"], ...}
        room_index    = {str(r["number"]): r for r in rooms}

        total_capacity = 0
        total_assigned = 0
        by_floor       = {}
        rooms_with_space = []

        for r in rooms:
            num      = str(r["number"])
            cap      = int(r.get("capacity", 0))
            asn      = len(assigned_map.get(num, []))
            fl       = str(r.get("floor", "?"))
            empty    = cap - asn

            total_capacity += cap
            total_assigned += asn

            if fl not in by_floor:
                by_floor[fl] = {"capacity": 0, "assigned": 0, "empty": 0}
            by_floor[fl]["capacity"] += cap
            by_floor[fl]["assigned"] += asn
            by_floor[fl]["empty"]    += empty

            if empty > 0:
                rooms_with_space.append(num)

        rooms_summary = {
            "total_capacity":  total_capacity,
            "total_assigned":  total_assigned,
            "empty_beds":      total_capacity - total_assigned,
            "by_floor":        by_floor,
            "rooms_with_space": rooms_with_space,
        }

        # Vehicles summary: return each vehicle with its seats and availability
        vehicles_summary = {
            "total_seats": sum(int(v.get("seats", 0)) for v in vehicles),
            "cars": [
                {
                    "name":           v["name"],
                    "seats":          int(v.get("seats", 0)),
                    "available_from": v.get("available_from", "00:00"),
                    "available":      bool(v.get("available", True)),
                }
                for v in vehicles
            ],
        }

        return respond(200, {"rooms": rooms_summary, "vehicles": vehicles_summary})

    # ── GET /rooms ────────────────────────────────────────────────────────────
    if path.endswith("/rooms") and method == "GET":
        return respond(200, {"rooms": fix(rooms_table.scan()["Items"])})

    # ── POST /rooms ───────────────────────────────────────────────────────────
    if path.endswith("/rooms") and method == "POST":
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        if not body.get("number"):
            return respond(400, {"error": "number is required"})
        new_room = {
            "number":    str(body["number"]),
            "capacity":  body.get("capacity", 2),
            "floor":     body.get("floor", 1),
            "near_lift": body.get("near_lift", False),
            "nearby":    body.get("nearby", []),
            "available": body.get("available", True),
        }
        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj
        rooms_table.put_item(Item=to_decimal(new_room))
        return respond(201, {"room": fix(new_room)})

    # ── PUT /rooms/{number} ───────────────────────────────────────────────────
    if path.startswith("/rooms/") and method == "PUT":
        number = path.split("/rooms/", 1)[1].strip("/")
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        existing = rooms_table.get_item(Key={"number": number}).get("Item")
        if not existing:
            return respond(404, {"error": f"Room {number} not found"})
        existing = fix(existing)
        updated = {**existing, **body, "number": number}
        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj
        rooms_table.put_item(Item=to_decimal(updated))
        return respond(200, {"room": fix(updated)})

    # ── GET /vehicles ─────────────────────────────────────────────────────────
    if path.endswith("/vehicles") and method == "GET":
        return respond(200, {"vehicles": fix(vehicles_table.scan()["Items"])})

    # ── POST /vehicles ────────────────────────────────────────────────────────
    if path.endswith("/vehicles") and method == "POST":
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        if not body.get("name"):
            return respond(400, {"error": "name is required"})
        new_vehicle = {
            "name":           body["name"],
            "seats":          body.get("seats", 4),
            "available":      body.get("available", True),
            "available_from": body.get("available_from", "00:00"),
        }
        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj
        vehicles_table.put_item(Item=to_decimal(new_vehicle))
        return respond(201, {"vehicle": fix(new_vehicle)})

    # ── PUT /vehicles/{name} ──────────────────────────────────────────────────
    if path.startswith("/vehicles/") and method == "PUT":
        vname = path.split("/vehicles/", 1)[1].strip("/")
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        existing = vehicles_table.get_item(Key={"name": vname}).get("Item")
        if not existing:
            return respond(404, {"error": f"Vehicle {vname} not found"})
        existing = fix(existing)
        updated = {**existing, **body, "name": vname}
        def to_decimal(obj):
            if isinstance(obj, float):
                return Decimal(str(obj))
            if isinstance(obj, dict):
                return {k: to_decimal(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [to_decimal(i) for i in obj]
            return obj
        vehicles_table.put_item(Item=to_decimal(updated))
        return respond(200, {"vehicle": fix(updated)})

    # ── PUT /config/events/{name} ─────────────────────────────────────────────
    # Update one event's start time by name; triggers replan preview on the client
    if path.startswith("/config/events/") and method == "PUT":
        ev_name = path.split("/config/events/", 1)[1].strip("/")
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        new_start = body.get("start")
        if not new_start:
            return respond(400, {"error": "start is required"})

        events_raw = config_items.get("events")
        if not events_raw:
            return respond(404, {"error": "No events configured"})
        try:
            events_list = json.loads(events_raw) if isinstance(events_raw, str) else events_raw
        except (ValueError, TypeError):
            return respond(500, {"error": "events config is not valid JSON"})

        matched = False
        for ev in events_list:
            if ev.get("name") == ev_name:
                ev["start"] = new_start
                matched = True
                break
        if not matched:
            return respond(404, {"error": f"Event '{ev_name}' not found"})

        updated_raw = json.dumps(events_list)
        config_table.put_item(Item={"key": "events", "value": updated_raw})
        return respond(200, {"event": ev_name, "start": new_start, "events": events_list})

    # ── GET /config ───────────────────────────────────────────────────────────
    if path.endswith("/config") and method == "GET":
        return respond(200, {"config": config_items})

    # ── PUT /config ───────────────────────────────────────────────────────────
    if path.endswith("/config") and method == "PUT":
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        for k, v in body.items():
            config_table.put_item(Item={"key": k, "value": str(v)})
        updated_config = {item["key"]: item["value"] for item in config_table.scan()["Items"]}
        return respond(200, {"config": updated_config})

    # ── GET /proposals ───────────────────────────────────────────────────────
    if path.endswith("/proposals") and method == "GET":
        raw = fix(proposals_table.scan()["Items"])

        # Sort descending by created_at (ISO string sort works correctly)
        raw.sort(key=lambda p: p.get("created_at", ""), reverse=True)

        def _summary(p):
            ct     = p.get("change_type", "")
            change = p.get("change") or {}
            status = p.get("status", "")
            if ct == "late_arrival":
                t = change.get("arrival_time", "")
                return f"Arrival moved to {t}" if t else "Arrival time changed"
            if ct == "extra_guests":
                ng = change.get("new_guests", [])
                n  = len(ng)
                names = ", ".join(g.get("name", g.get("guestID", "?")) for g in ng[:3])
                tail  = f" (+{n - 3} more)" if n > 3 else ""
                return f"{n} guest{'s' if n != 1 else ''} added: {names}{tail}" if names \
                    else f"{n} guest{'s' if n != 1 else ''} added"
            if ct == "cancelled_guest":
                ids = change.get("guest_ids", [])
                n   = len(ids)
                return f"{n} guest{'s' if n != 1 else ''} cancelled: {', '.join(ids[:3])}" \
                    + (f" (+{n - 3} more)" if n > 3 else "")
            if ct == "vehicle_breakdown":
                v = change.get("vehicle_name", "")
                return f"{v} disabled" if v else "Vehicle breakdown"
            if ct == "room_unavailable":
                r = change.get("room_number", "")
                return f"Room {r} closed" if r else "Room unavailable"
            if ct == "event_time_change":
                t = change.get("new_start", "")
                return f"Event moved to {t}" if t else "Event time changed"
            return ct.replace("_", " ").capitalize() if ct else "Change proposed"

        public_keys = ("proposal_id", "created_at", "change_type",
                       "status", "approved_at", "rejected_at")
        proposals = []
        for p in raw:
            entry = {k: p[k] for k in public_keys if k in p}
            entry["summary"] = _summary(p)
            proposals.append(entry)

        return respond(200, {"proposals": proposals})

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
            "groom_room":   config_items.get("groom_room"),
            "version":      config_items.get("version", "1"),
        }

        config.update({k: config_items[k] for k in ("events", "groom_room") if k in config_items})
        result = propose_replan(change, guests, rooms, vehicles, config)

        if "error" in result:
            return respond(400, result)

        # Strip internal keys before storing and returning
        internal_keys = ["_new_guests", "_new_arrival", "_new_event", "_new_trip_input", "_new_vehicles", "_new_rooms"]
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

        if item.get("status") != "pending" or item.get("can_approve") is not True:
            return respond(409, {"error": "Proposal is closed or has unresolved conflicts"})

        # Version check
        current_version = int(config_items.get("version", 1))
        if base_version != current_version or base_version != int(item.get("base_version", -1)):
            return respond(409, {"error": "Plan was updated by someone else. Refresh and try again."})

        # Apply new state to DynamoDB
        new_guests   = item["_new_guests"]
        new_arrival  = item["_new_arrival"]
        new_event = item.get("_new_trip_input", item.get("_new_event"))
        if new_event is None:
            return respond(409, {"error": "Preview the change again"})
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

        updated_rooms = item.get("_new_rooms", rooms)
        for room in updated_rooms:
            if room not in rooms:
                rooms_table.put_item(Item=to_decimal(room))

        # Update config arrival_time and event_start
        config_table.put_item(Item={"key": "arrival_time", "value": new_arrival})
        if isinstance(new_event, list):
            config_table.put_item(Item={"key": "events", "value": json.dumps(new_event)})
        else:
            config_table.put_item(Item={"key": "event_start", "value": new_event})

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
        return respond(200, build_plan(fresh_guests, updated_rooms, fresh_vehicles, fresh_config))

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

    # Only an explicit apply request to /hello can persist a sharing preview.
    if method == "POST" and path.rstrip("/") == "/hello":
        try:
            body = json.loads(event.get("body") or "{}")
        except (json.JSONDecodeError, TypeError):
            return respond(400, {"error": "Invalid JSON body"})
        sharing = body.get("sharing") if isinstance(body, dict) else None
        if not isinstance(sharing, list) or not 1 <= len(sharing) <= 99:
            return respond(400, {"error": "Choose 1 to 99 independent guests."})
        people = {g["guestID"]: g for g in guests}
        edits = {}
        for change in sharing:
            gid = change.get("guestID") if isinstance(change, dict) else None
            guest = people.get(gid) if isinstance(gid, str) else None
            if not guest or gid in edits or (guest.get("family") or "").strip() or guest.get("needs_room") != "yes":
                return respond(400, {"error": "Choose distinct independent guests who need rooms."})
            gender = change.get("gender", "prefer_not_to_say")
            pref = change.get("sharing_preference")
            if gender not in (*GENDERS, "prefer_not_to_say") or pref not in PREFERENCES:
                return respond(400, {"error": "Invalid gender or sharing preference."})
            edits[gid] = {"gender": gender, "sharing_preference": pref}

        token = sharing_token(guests, rooms, edits, config_items)
        updated = [{**g, **edits.get(g["guestID"], {})} for g in guests]
        plan = build_plan(updated, rooms, vehicles, config_items)
        if body.get("action") == "apply_sharing":
            if body.get("preview_token") != token:
                return respond(409, {"error": "The plan changed. Refresh and preview again."})
            if plan.get("conflicts"):
                return respond(409, {"error": "Resolve protected room conflicts first."})
            try:
                save_sharing(edits, config_items)
            except Exception as exc:
                code = getattr(exc, "response", {}).get("Error", {}).get("Code")
                if code == "TransactionCanceledException":
                    return respond(409, {"error": "Update cancelled. Refresh and preview again."})
                print("Sharing transaction failed:", code or type(exc).__name__)
                return respond(503, {"error": "Could not confirm the save. Refresh before retrying."})
            return respond(200, {"sharing_saved": True, "count": len(edits)})
        plan.update(sharing_preview=True, preview_token=token)
        return respond(200, plan)

    # ── GET: saved plan ───────────────────────────────────────────────────────
    return respond(200, build_plan(guests, rooms, vehicles, config_items))
