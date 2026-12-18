import json
import base64
import boto3
from rooms import GENDERS, PREFERENCES, allot_rooms, family

db = boto3.resource("dynamodb", region_name="ap-southeast-2")
guests_table = db.Table("guests")
rooms_table = db.Table("rooms")


def response(body, status=200):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        },
        "body": json.dumps(body),
    }


def preview_preferences(guests, changes):
    """Apply validated overrides to this request only, never to DynamoDB."""
    if not isinstance(changes, list) or not changes:
        raise ValueError("Choose at least one guest.")
    by_id = {g["guestID"]: g for g in guests}
    for change in changes:
        if not isinstance(change, dict) or not isinstance(change.get("guestID"), str):
            raise ValueError("Invalid guest.")
        guest = by_id.get(change["guestID"])
        if not guest or family(guest)[0] != "guest":
            raise ValueError("Choose a guest without a family group.")
        gender = change.get("gender")
        choice = change.get("sharing_preference")
        if gender not in (*GENDERS, "prefer_not_to_say", None) or choice not in PREFERENCES:
            raise ValueError("Invalid sharing preferences.")
        guest.update(gender=gender, sharing_preference=choice)


def lambda_handler(event, context):
    method = event.get("httpMethod") or event.get("requestContext", {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return response({})

    guests = guests_table.scan()["Items"]
    rooms = rooms_table.scan()["Items"]

    # DynamoDB returns Decimal — convert to int/float for JSON
    def fix(obj):
        if isinstance(obj, list):
            return [fix(i) for i in obj]
        if isinstance(obj, dict):
            return {k: fix(v) for k, v in obj.items()}
        try:
            from decimal import Decimal
            if isinstance(obj, Decimal):
                return int(obj) if obj == int(obj) else float(obj)
        except Exception:
            pass
        return obj

    guests = fix(guests)
    rooms = fix(rooms)

    if method == "POST":
        try:
            body = event.get("body") or "{}"
            if event.get("isBase64Encoded"):
                body = base64.b64decode(body)
            data = json.loads(body)
            preview_preferences(guests, data.get("sharing") if isinstance(data, dict) else None)
        except (ValueError, TypeError):
            return response({"error": "Check independent guest IDs and sharing preferences."}, 400)

    plan = allot_rooms(guests, rooms)
    plan["sharing_preview"] = method == "POST"
    plan["independent"] = [
        {"id": g["guestID"], "name": g.get("name") or g["guestID"]}
        for g in guests if family(g)[0] == "guest" and g.get("needs_room") == "yes"
    ]

    # Build a guestID -> name lookup
    names = {g["guestID"]: g.get("name", g["guestID"]) for g in guests}

    # Replace IDs with {id, name} objects in rooms, pending and unassigned
    plan["rooms"] = {
        room: [{"id": gid, "name": names.get(gid, gid)} for gid in ids]
        for room, ids in plan.get("rooms", {}).items()
    }
    plan["pending"] = [{"id": gid, "name": names.get(gid, gid)} for gid in plan.get("pending", [])]
    plan["unassigned"] = [{"id": gid, "name": names.get(gid, gid)} for gid in plan.get("unassigned", [])]

    return response(plan)
