"""
Load wedding.json into DynamoDB tables: guests, rooms, vehicles.
Run from the repo root: python scripts/load_data.py
"""
import json
import boto3
from pathlib import Path
from decimal import Decimal

# DynamoDB rejects float — convert everything to Decimal
def to_decimal(obj):
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: to_decimal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_decimal(i) for i in obj]
    return obj

ROOT = Path(__file__).resolve().parents[1]
data = json.loads((ROOT / "demo" / "wedding.json").read_text())

dynamodb = boto3.resource("dynamodb", region_name="ap-southeast-2")

# ── Guests ──────────────────────────────────────────────────────────────────
guests_table = dynamodb.Table("guests")
guests = data["guests"]

with guests_table.batch_writer() as batch:
    for guest in guests:
        batch.put_item(Item=to_decimal(guest))

print(f"Loaded {len(guests)} guests into 'guests' table.")

# ── Rooms ────────────────────────────────────────────────────────────────────
# Create rooms table if it doesn't exist, otherwise just load
try:
    rooms_table = dynamodb.Table("rooms")
    rooms_table.load()  # check it exists
except dynamodb.meta.client.exceptions.ResourceNotFoundException:
    print("Creating 'rooms' table...")
    rooms_table = dynamodb.create_table(
        TableName="rooms",
        KeySchema=[{"AttributeName": "number", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "number", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    rooms_table.wait_until_exists()
    print("'rooms' table created.")

with rooms_table.batch_writer() as batch:
    for room in data["rooms"]:
        batch.put_item(Item=to_decimal(room))

print(f"Loaded {len(data['rooms'])} rooms into 'rooms' table.")

# ── Vehicles ─────────────────────────────────────────────────────────────────
try:
    vehicles_table = dynamodb.Table("vehicles")
    vehicles_table.load()
except dynamodb.meta.client.exceptions.ResourceNotFoundException:
    print("Creating 'vehicles' table...")
    vehicles_table = dynamodb.create_table(
        TableName="vehicles",
        KeySchema=[{"AttributeName": "name", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "name", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    vehicles_table.wait_until_exists()
    print("'vehicles' table created.")

with vehicles_table.batch_writer() as batch:
    for vehicle in data["vehicles"]:
        batch.put_item(Item=to_decimal(vehicle))

print(f"Loaded {len(data['vehicles'])} vehicles into 'vehicles' table.")

print("\nDone. All data loaded successfully.")
