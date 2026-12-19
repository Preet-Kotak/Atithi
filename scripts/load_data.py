"""
Wipe and reload all DynamoDB tables from demo/wedding.json.
Also stores event metadata (arrival, event) in a 'config' table.
Run from the repo root: python scripts/load_data.py
"""
import json
import boto3
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
data = json.loads((ROOT / "demo" / "wedding.json").read_text())

dynamodb = boto3.resource("dynamodb", region_name="ap-southeast-2")
client   = boto3.client("dynamodb", region_name="ap-southeast-2")


def to_decimal(obj):
    """DynamoDB rejects float — convert to Decimal."""
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: to_decimal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_decimal(i) for i in obj]
    return obj


def wipe_table(table):
    """Delete every item from a table."""
    key_names = [k["AttributeName"] for k in
                 client.describe_table(TableName=table.name)["Table"]["KeySchema"]]
    scan = table.scan()
    with table.batch_writer() as batch:
        for item in scan["Items"]:
            batch.delete_item(Key={k: item[k] for k in key_names})
    while "LastEvaluatedKey" in scan:
        scan = table.scan(ExclusiveStartKey=scan["LastEvaluatedKey"])
        with table.batch_writer() as batch:
            for item in scan["Items"]:
                batch.delete_item(Key={k: item[k] for k in key_names})


def get_or_create_table(name, key_name, key_type="S"):
    """Return existing table or create it."""
    try:
        table = dynamodb.Table(name)
        table.load()
        return table
    except client.exceptions.ResourceNotFoundException:
        print(f"Creating '{name}' table...")
        table = dynamodb.create_table(
            TableName=name,
            KeySchema=[{"AttributeName": key_name, "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": key_name, "AttributeType": key_type}],
            BillingMode="PAY_PER_REQUEST",
        )
        table.wait_until_exists()
        print(f"'{name}' table created.")
        return table


# ── Guests ────────────────────────────────────────────────────────────────────
guests_table = dynamodb.Table("guests")
print("Wiping guests table...")
wipe_table(guests_table)

with guests_table.batch_writer() as batch:
    for guest in data["guests"]:
        batch.put_item(Item=to_decimal(guest))
print(f"Loaded {len(data['guests'])} guests.")

# ── Rooms ─────────────────────────────────────────────────────────────────────
rooms_table = get_or_create_table("rooms", "number")
print("Wiping rooms table...")
wipe_table(rooms_table)

with rooms_table.batch_writer() as batch:
    for room in data["rooms"]:
        batch.put_item(Item=to_decimal(room))
print(f"Loaded {len(data['rooms'])} rooms.")

# ── Vehicles ──────────────────────────────────────────────────────────────────
vehicles_table = get_or_create_table("vehicles", "name")
print("Wiping vehicles table...")
wipe_table(vehicles_table)

with vehicles_table.batch_writer() as batch:
    for vehicle in data["vehicles"]:
        batch.put_item(Item=to_decimal(vehicle))
print(f"Loaded {len(data['vehicles'])} vehicles.")

# ── Config (arrival time, event details) ─────────────────────────────────────
config_table = get_or_create_table("config", "key")
print("Wiping config table...")
wipe_table(config_table)

with config_table.batch_writer() as batch:
    batch.put_item(Item={"key": "arrival_time",  "value": data["arrival"]})
    batch.put_item(Item={"key": "event_start",   "value": data["event"]["start"]})
    batch.put_item(Item={"key": "event_name",    "value": data["event"]["name"]})
    batch.put_item(Item={"key": "event_place",   "value": data["event"]["place"]})
    batch.put_item(Item={"key": "bride_room",    "value": str(data["bride_room"])})
    batch.put_item(Item={"key": "groom_room",    "value": str(data["groom_room"])})
    batch.put_item(Item={"key": "version",       "value": str(data["version"])})

# events array written separately (can be large)
if data.get("events"):
    import json as _json
    config_table.put_item(Item={"key": "events", "value": _json.dumps(data["events"])})
    batch.put_item(Item={"key": "events",        "value": json.dumps([
        {"name": "Mehendi",  "place": "Garden",      "start": "11:00", "travel_minutes": 20},
        {"name": "Haldi",    "place": "Courtyard",   "start": "14:00", "travel_minutes": 20},
        {"name": "Sangeet",  "place": "Rose Garden", "start": "20:30", "travel_minutes": 30},
    ])})

print("Loaded config (arrival, event, bride_room).")

print("\n✓ All tables wiped and reloaded from wedding.json.")
print(f"  Guests:   {len(data['guests'])}")
print(f"  Rooms:    {len(data['rooms'])}")
print(f"  Vehicles: {len(data['vehicles'])}")
print(f"  Arrival:  {data['arrival']}")
print(f"  Event:    {data['event']['name']} at {data['event']['place']}, {data['event']['start']}")

# ── Proposals table ───────────────────────────────────────────────────────────
proposals_table = get_or_create_table("proposals", "proposal_id")
print("Wiping proposals table...")
wipe_table(proposals_table)
print("Proposals table ready (empty).")
