import json
import boto3
from rooms import allot_rooms

table = boto3.resource("dynamodb").Table("guests")

ROOMS = [
    {"number": "101", "capacity": 2},
    {"number": "102", "capacity": 3},
]


def lambda_handler(event, context):
    guests = table.scan()["Items"]
    plan = allot_rooms(guests, ROOMS)
    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(plan),
    }
