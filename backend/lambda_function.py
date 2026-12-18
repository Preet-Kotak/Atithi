import json
import boto3
from rooms import allot_rooms

db = boto3.resource("dynamodb", region_name="ap-southeast-2")
guests_table = db.Table("guests")
rooms_table = db.Table("rooms")


def lambda_handler(event, context):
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

    plan = allot_rooms(guests, rooms)

    # Build a guestID -> name lookup
    names = {g["guestID"]: g.get("name", g["guestID"]) for g in guests}

    # Replace IDs with {id, name} objects in rooms, pending and unassigned
    plan["rooms"] = {
        room: [{"id": gid, "name": names.get(gid, gid)} for gid in ids]
        for room, ids in plan.get("rooms", {}).items()
    }
    plan["pending"] = [{"id": gid, "name": names.get(gid, gid)} for gid in plan.get("pending", [])]
    plan["unassigned"] = [{"id": gid, "name": names.get(gid, gid)} for gid in plan.get("unassigned", [])]

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(plan),
    }
