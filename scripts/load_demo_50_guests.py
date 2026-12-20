#!/usr/bin/env python3
"""Load 50+ guest demo data showing late arrival scenario"""
import boto3
import json

ddb = boto3.client('dynamodb', region_name='ap-southeast-2')

# 50+ guests: multiple families, everyone allocated
guests = [
    # Shah family (4→6 people, room 102 capacity 4) - WILL BE LATE
    {"guestID":"g1", "name":"Neha Shah",   "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"102","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":True,"wishes":[]},
    {"guestID":"g2", "name":"Ravi Shah",   "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"102","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g3", "name":"Ira Shah",    "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"102","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g4", "name":"Arjun Shah",  "family":"Shah","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"102","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Patel family (3 people, room 201 capacity 6) - CAN FIT 3 MORE
    {"guestID":"g5", "name":"Mira Patel",  "family":"Patel","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"201","locked":False,"checked_in":False,"elder":True,"wheelchair":False,"relative":False,"wishes":["lift"]},
    {"guestID":"g6", "name":"Rohan Patel", "family":"Patel","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"201","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g7", "name":"Jaya Patel",  "family":"Patel","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"201","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Mehta family (4 people, room 202 capacity 4)
    {"guestID":"g8", "name":"Asha Mehta",  "family":"Mehta","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"202","locked":False,"checked_in":False,"elder":False,"wheelchair":True,"relative":False,"wishes":["lift","lower"]},
    {"guestID":"g9", "name":"Dev Mehta",   "family":"Mehta","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"202","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g10","name":"Kiran Mehta", "family":"Mehta","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"202","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g11","name":"Jai Mehta",   "family":"Mehta","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"202","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Kapoor family (4 people, room 101 capacity 4) - groom side
    {"guestID":"g12","name":"Suresh Kapoor","family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"101","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g13","name":"Meena Kapoor","family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"101","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g14","name":"Amit Kapoor", "family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"101","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g15","name":"Pooja Kapoor","family":"Kapoor","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"101","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Sharma family (4 people, room 103 capacity 4) - groom side
    {"guestID":"g16","name":"Anil Sharma", "family":"Sharma","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"103","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g17","name":"Sunita Sharma","family":"Sharma","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"103","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g18","name":"Rohit Sharma","family":"Sharma","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"103","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g19","name":"Deepa Sharma","family":"Sharma","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"103","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Joshi family (3 people, room 104 capacity 4)
    {"guestID":"g20","name":"Nina Joshi",  "family":"Joshi","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"104","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g21","name":"Om Joshi",    "family":"Joshi","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"104","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g22","name":"Veer Joshi",  "family":"Joshi","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"104","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Desai family (4 people, room 203 capacity 4)
    {"guestID":"g23","name":"Priya Desai", "family":"Desai","side":"","needs_room":"yes","needs_vehicle":"yes","room":"203","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g24","name":"Nikhil Desai","family":"Desai","side":"","needs_room":"yes","needs_vehicle":"yes","room":"203","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g25","name":"Kavya Desai", "family":"Desai","side":"","needs_room":"yes","needs_vehicle":"yes","room":"203","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g26","name":"Harsh Desai", "family":"Desai","side":"","needs_room":"yes","needs_vehicle":"yes","room":"203","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Verma family (3 people, room 204 capacity 4)
    {"guestID":"g27","name":"Karan Verma", "family":"Verma","side":"","needs_room":"yes","needs_vehicle":"yes","room":"204","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g28","name":"Sonia Verma", "family":"Verma","side":"","needs_room":"yes","needs_vehicle":"yes","room":"204","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g29","name":"Ritesh Verma","family":"Verma","side":"","needs_room":"yes","needs_vehicle":"yes","room":"204","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Nair family (4 people, room 301 capacity 4)
    {"guestID":"g30","name":"Vijay Nair",  "family":"Nair","side":"","needs_room":"yes","needs_vehicle":"yes","room":"301","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g31","name":"Lakshmi Nair","family":"Nair","side":"","needs_room":"yes","needs_vehicle":"yes","room":"301","locked":False,"checked_in":False,"elder":True,"wheelchair":False,"relative":False,"wishes":["lift"]},
    {"guestID":"g32","name":"Anand Nair",  "family":"Nair","side":"","needs_room":"yes","needs_vehicle":"yes","room":"301","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g33","name":"Maya Nair",   "family":"Nair","side":"","needs_room":"yes","needs_vehicle":"yes","room":"301","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Rao family (4 people, room 302 capacity 4)
    {"guestID":"g34","name":"Riya Rao",    "family":"Rao","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"302","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":True,"wishes":[]},
    {"guestID":"g35","name":"Gita Rao",    "family":"Rao","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"302","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g36","name":"Arya Rao",    "family":"Rao","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"302","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g37","name":"Shiv Rao",    "family":"Rao","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"302","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Singh family (3 people, room 303 capacity 4)
    {"guestID":"g38","name":"Meera Singh", "family":"Singh","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"303","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g39","name":"Raj Singh",   "family":"Singh","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"303","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g40","name":"Anu Singh",   "family":"Singh","side":"bride","needs_room":"yes","needs_vehicle":"yes","room":"303","locked":False,"checked_in":False,"elder":True,"wheelchair":False,"relative":False,"wishes":["lift"]},
    
    # Bose family (4 people, room 304 capacity 4)
    {"guestID":"g41","name":"Vikram Bose", "family":"Bose","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"304","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g42","name":"Nandita Bose","family":"Bose","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"304","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g43","name":"Ravi Bose",   "family":"Bose","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"304","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g44","name":"Priya Bose",  "family":"Bose","side":"groom","needs_room":"yes","needs_vehicle":"yes","room":"304","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Reddy family (4 people, room 305 capacity 4)
    {"guestID":"g45","name":"Sanjay Reddy","family":"Reddy","side":"","needs_room":"yes","needs_vehicle":"yes","room":"305","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g46","name":"Anjali Reddy","family":"Reddy","side":"","needs_room":"yes","needs_vehicle":"yes","room":"305","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g47","name":"Arjun Reddy", "family":"Reddy","side":"","needs_room":"yes","needs_vehicle":"yes","room":"305","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    {"guestID":"g48","name":"Diya Reddy",  "family":"Reddy","side":"","needs_room":"yes","needs_vehicle":"yes","room":"305","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[]},
    
    # Individual guests (sharing rooms)
    {"guestID":"g49","name":"Priya Krishnan","family":"","side":"","needs_room":"yes","needs_vehicle":"no","room":"401","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[],"gender":"female","sharing_preference":"same_gender"},
    {"guestID":"g50","name":"Sneha Iyer",  "family":"","side":"","needs_room":"yes","needs_vehicle":"no","room":"401","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[],"gender":"female","sharing_preference":"same_gender"},
    {"guestID":"g51","name":"Aryan Khanna","family":"","side":"","needs_room":"yes","needs_vehicle":"yes","room":"402","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[],"gender":"male","sharing_preference":"same_gender"},
    {"guestID":"g52","name":"Kabir Malhotra","family":"","side":"","needs_room":"yes","needs_vehicle":"yes","room":"402","locked":False,"checked_in":False,"elder":False,"wheelchair":False,"relative":False,"wishes":[],"gender":"male","sharing_preference":"same_gender"},
]

rooms = [
    # Floor 1 - Groom side
    {"number":"101","capacity":4,"floor":1,"near_lift":True,"nearby":["102"],"available":True},  # Kapoor (groom)
    {"number":"102","capacity":4,"floor":1,"near_lift":False,"nearby":["101","103"],"available":True},  # Shah (4→6) - WILL OVERFLOW
    {"number":"103","capacity":4,"floor":1,"near_lift":False,"nearby":["102","104"],"available":True},  # Sharma
    {"number":"104","capacity":4,"floor":1,"near_lift":False,"nearby":["103"],"available":True},  # Joshi
    
    # Floor 2 - Bride side
    {"number":"201","capacity":6,"floor":2,"near_lift":True,"nearby":["202"],"available":True},  # Patel (3/6) - HAS SPACE FOR 3
    {"number":"202","capacity":4,"floor":2,"near_lift":True,"nearby":["201","203"],"available":True},  # Mehta
    {"number":"203","capacity":4,"floor":2,"near_lift":False,"nearby":["202","204"],"available":True},  # Desai
    {"number":"204","capacity":4,"floor":2,"near_lift":False,"nearby":["203"],"available":True},  # Verma
    
    # Floor 3 - Mixed
    {"number":"301","capacity":4,"floor":3,"near_lift":True,"nearby":["302"],"available":True},  # Nair
    {"number":"302","capacity":4,"floor":3,"near_lift":False,"nearby":["301","303"],"available":True},  # Rao
    {"number":"303","capacity":4,"floor":3,"near_lift":False,"nearby":["302","304"],"available":True},  # Singh
    {"number":"304","capacity":4,"floor":3,"near_lift":False,"nearby":["303","305"],"available":True},  # Bose
    {"number":"305","capacity":4,"floor":3,"near_lift":False,"nearby":["304"],"available":True},  # Reddy
    
    # Floor 4 - Individual guests
    {"number":"401","capacity":2,"floor":4,"near_lift":True,"nearby":["402"],"available":True},
    {"number":"402","capacity":2,"floor":4,"near_lift":False,"nearby":["401"],"available":True},
]

vehicles = [
    {"name":"Car A","seats":6,"available":True,"available_from":"09:00"},
    {"name":"Car B","seats":6,"available":True,"available_from":"09:00"},
    {"name":"Car C","seats":4,"available":True,"available_from":"10:00"},
    {"name":"Car D","seats":4,"available":True,"available_from":"13:00"},
]

config = {
    "arrival_time": "11:00",
    "event_start": "15:00",
    "station_to_hotel_travel": 40,
    "hotel_to_venue_travel": 30,
    "bride_room": "201",
    "groom_room": "101"
}

def convert_to_ddb_item(obj, is_guest=False):
    """Convert Python dict to DynamoDB item format"""
    item = {}
    for k, v in obj.items():
        if isinstance(v, str):
            item[k] = {'S': v}
        elif isinstance(v, bool):
            item[k] = {'BOOL': v}
        elif isinstance(v, int):
            item[k] = {'N': str(v)}
        elif isinstance(v, list):
            if all(isinstance(x, str) for x in v):
                item[k] = {'L': [{'S': x} for x in v]} if v else {'L': []}
            else:
                item[k] = {'L': [{'S': str(x)} for x in v]} if v else {'L': []}
        else:
            item[k] = {'S': str(v)}
    return item

# Wipe and load guests
print("Wiping guests table...")
scan = ddb.scan(TableName='guests')
for item in scan.get('Items', []):
    ddb.delete_item(TableName='guests', Key={'guestID': item['guestID']})

print(f"Loading {len(guests)} guests...")
for g in guests:
    item = convert_to_ddb_item(g, is_guest=True)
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

print("\n✅ Demo data loaded!")
print(f"  Total guests: {len(guests)}")
print(f"  Rooms: {len(rooms)}")
print(f"  Vehicles: {len(vehicles)}")
print(f"\n📋 Scenario:")
print(f"  • Shah family: 4 people in room 102 (capacity 4)")
print(f"  • Patel family: 3 people in room 201 (capacity 6) - HAS SPACE FOR 3 MORE")
print(f"  • Everyone else: properly allocated")
print(f"\n🎯 Demo test:")
print(f"  1. Shah family late arrival at 18:00")
print(f"  2. Shah family grows from 4→6 (add 2 extra guests)")
print(f"  3. Expected warnings:")
print(f"     - Shah family room 102 (cap 4) cannot fit 6 people")
print(f"     - Patel family room 201 has space for 2-3 more")
print(f"     - 2 Shah guests need room allocation")
