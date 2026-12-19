"""Run the real Lambda handler with isolated DynamoDB tables for browser tests."""
import json
import sys
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
fixture = json.loads((ROOT / "demo/wedding.json").read_text(encoding="utf8"))


class Table:
    def __init__(self, key, rows=()):
        self.key = key
        self.rows = {r[key]: r for r in rows}

    def scan(self):
        return {"Items": deepcopy(list(self.rows.values()))}

    def put_item(self, Item):
        self.rows[Item[self.key]] = deepcopy(Item)

    def get_item(self, Key):
        return {"Item": deepcopy(self.rows.get(Key[self.key]))}

    def delete_item(self, Key):
        del self.rows[Key[self.key]]

    def batch_writer(self):
        return nullcontext(self)

    def update_item(self, Key, ExpressionAttributeValues, **kwargs):
        self.rows[Key[self.key]]["status"] = ExpressionAttributeValues[":s"]


tables = {
    "guests": Table("guestID", fixture["guests"]),
    "vehicles": Table("name", fixture["vehicles"]),
    "rooms": Table("number", fixture["rooms"]),
    "config": Table("key", [
        {"key": "arrival_time", "value": fixture["arrival"]},
        {"key": "event_start", "value": fixture["event"]["start"]},
        {"key": "events", "value": json.dumps([fixture["event"]])},
        {"key": "version", "value": "1"},
    ]),
    "proposals": Table("proposal_id"),
}

def transact_write_items(TransactItems):
    """Apply the sharing transaction to test records without contacting AWS."""
    updates = [action["Update"] for action in TransactItems]
    config = updates[0]
    assert config["TableName"] == "config"
    version = tables["config"].rows["version"]
    assert config["ExpressionAttributeValues"][":current"]["S"] == version["value"]
    new_guests = deepcopy(tables["guests"].rows)
    for update in updates[1:]:
        assert update["TableName"] == "guests"
        guest = new_guests[update["Key"]["guestID"]["S"]]
        assert not guest.get("family") and guest["needs_room"] == "yes"
        values = update["ExpressionAttributeValues"]
        guest["gender"] = values[":gender"]["S"]
        guest["sharing_preference"] = values[":pref"]["S"]
    tables["guests"].rows = new_guests
    version["value"] = config["ExpressionAttributeValues"][":next"]["S"]


sys.modules["boto3"] = SimpleNamespace(
    resource=lambda *a, **kw: SimpleNamespace(Table=tables.get),
    client=lambda *a, **kw: SimpleNamespace(transact_write_items=transact_write_items),
)
from lambda_function import lambda_handler

for line in sys.stdin:
    event = json.loads(line)
    if event.pop("stale", False):
        tables["config"].rows["version"]["value"] = "5"
    print(json.dumps(lambda_handler(event, None)), flush=True)
