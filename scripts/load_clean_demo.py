#!/usr/bin/env python3
"""Load clean demo data to DynamoDB"""
import boto3
import json

ddb = boto3.client('dynamodb', region_name='ap-southeast-2')

# Clean demo data
guests = [
    {"guestID":"g1", "name":"Neha Shah",   "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":True,"wishes":[]},
    {"guestID":"g2", "name":"Ravi Shah",   "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g3", "name":"Ira Shah",    "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g4", "name":"Arjun Shah",  "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    {"guestID":"g5", "name":"Mira Patel",  "family":"Patel","side":"bride","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":True,"wheelchair":False,"relative":False,"wishes":["lift"]},
    {"guestID":"g6", "name":"Rohan Patel", "family":"Patel","side":"bride","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g7", "name":"Jaya Patel",  "family":"Patel","side":"bride","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    {"guestID":"g8", "name":"Suresh Kapoor","family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g9", "name":"Meena Kapoor","family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g10","name":"Amit Kapoor", "family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g11","name":"Pooja Kapoor","family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
]

rooms = [
    {"number":"101","capacity":6,"floor":1,"near_lift":True,"nearby":["102"],"available":True},
    {"number":"102","capacity":4,"floor":1,"near_lift":False,"nearby":["101"],"available":True},
    {"number":"201","capacity":6,"floor":2,"near_lift":True,"nearby":["202"],"available":True},
    {"number":"202","capacity":6,"floor":2,"near_lift":True,"nearby":["201"],"available":True},
]

vehicles = [
    {"name":"Car A","seats":6,"available":True,"available_from":"10:00"},
    {"name":"Car B","seats":4,"available":True,"available_from":"10:00"},
]

config = {
    "arrival_time": "11:00",
    "event_start": "15:00",
    "station_to_hotel_travel": 40,
    "hotel_to_venue_travel": 30,
    "bride_room": "201",
    "groom_room": "101"
}

# Wipe and load guests
print("Wiping guests table...")
scan = ddb.scan(TableName='guests')
for item in scan.get('Items', []):
    ddb.delete_item(TableName='guests', Key={'guestID': item['guestID']})

print(f"Loading {len(guests)} guests...")
for g in guests:
    item = {}
    for k, v in g.items():
        if isinstance(v, str):
            item[k] = {'S': v}
        elif isinstance(v, bool):
            item[k] = {'BOOL': v}
        elif isinstance(v, list):
            item[k] = {'L': [{'S': x} for x in v]} if v else {'L': []}
        else:
            item[k] = {'S': str(v)}
    ddb.put_item(TableName='guests', Item=item)

# Wipe and load rooms
print("Wiping rooms table...")
scan = ddb.scan(TableName='rooms')
for item in scan.get('Items', []):
    ddb.delete_item(TableName='rooms', Key={'number': item['number']})

print(f"Loading {len(rooms)} rooms...")
for r in rooms:
    item = {
        'number': {'S': str(r['number'])},
        'capacity': {'N': str(r['capacity'])},
        'floor': {'N': str(r['floor'])},
        'near_lift': {'BOOL': r['near_lift']},
        'available': {'BOOL': r['available']},
        'nearby': {'L': [{'S': str(x)} for x in r['nearby']]}
    }
    ddb.put_item(TableName='rooms', Item=item)

# Wipe and load vehicles
print("Wiping vehicles table...")
scan = ddb.scan(TableName='vehicles')
for item in scan.get('Items', []):
    ddb.delete_item(TableName='vehicles', Key={'name': item['name']})

print(f"Loading {len(vehicles)} vehicles...")
for v in vehicles:
    item = {
        'name': {'S': v['name']},
        'seats': {'N': str(v['seats'])},
        'available': {'BOOL': v['available']},
        'available_from': {'S': v['available_from']}
    }
    ddb.put_item(TableName='vehicles', Item=item)

# Load config
print("Loading config...")
for key, value in config.items():
    ddb.put_item(TableName='config', Item={'key': {'S': key}, 'value': {'S': str(value)}})

# Wipe proposals
print("Wiping proposals...")
scan = ddb.scan(TableName='proposals')
for item in scan.get('Items', []):
    ddb.delete_item(TableName='proposals', Key={'proposal_id': item['proposal_id']})

print("\n✓ Clean demo data loaded!")
print(f"  Guests: {len(guests)}")
print(f"  Rooms: {len(rooms)}")
print(f"  Vehicles: {len(vehicles)}")
print(f"  Shah family: 4 people (needs room for 4)")
print(f"  Patel family: 3 people (in 6-person room)")
