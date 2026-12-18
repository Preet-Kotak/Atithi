import json
import sys
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from test_sai import guest, allot_rooms

ROOMS = [dict(number="101", capacity=2)]


def solo(key, gender="female", choice="same_gender", **kw):
    return guest(key, gender=gender, sharing_preference=choice, **kw)


@pytest.mark.parametrize("gender", ["male", "female", "non_binary"])
def test_matching_guests(gender):
    assert allot_rooms([solo("a", gender), solo("b", gender)], ROOMS)["rooms"]["101"] == ["a", "b"]


@pytest.mark.parametrize("other", [
    solo("b", "male"), solo("b", None), solo("b", "prefer_not_to_say"),
    solo("b", choice="private"), solo("b", choice="undecided"), guest("b"),
    solo("b", choice="invalid"), solo("b", family="Shah"), solo("b", "male", "anyone")
])
def test_mutual_consent_in_both_orders(other):
    for a, b in ((solo("a"), other), (other, solo("a"))):
        plan = allot_rooms([dict(a, guestID="1"), dict(b, guestID="2")], ROOMS, allow_sharing=True)
        assert len(plan["unassigned"]) == 1


def test_mixed_and_undisclosed_require_unrestricted_consent():
    assert not allot_rooms([solo("a", None, "anyone"), solo("b", "male", "anyone")], ROOMS)["unassigned"]
    assert allot_rooms([solo("a", None), solo("b", None)], ROOMS)["warnings"]
    assert allot_rooms([solo("a", choice="undecided")], ROOMS)["warnings"]


def test_every_occupant_and_protected_assignments():
    people = [solo("a", "female", "anyone"), solo("b", "male", "anyone"), solo("c")]
    assert allot_rooms(people, [dict(number="1", capacity=3)])["unassigned"] == ["c"]
    protected = [solo("a", locked=True, room="101"), solo("b", "male", checked_in=True, room="101")]
    assert allot_rooms(protected, ROOMS)["conflicts"]


def test_six_people_three_doubles():
    people = [solo(str(i), "female" if i in (1, 4) else "male") for i in range(6)]
    result = allot_rooms(people, [dict(number=str(i), capacity=2) for i in range(3)])
    assert not result["unassigned"]
    assert ["1", "4"] in result["rooms"].values()


def test_aws_preview_never_writes_or_exposes_preferences():
    guests = [guest("a"), guest("b"), guest("c", family="Shah")]
    tables = {
        "guests":   guests,
        "rooms":    ROOMS,
        "vehicles": [],
        "config":   [
            {"key": "arrival_time", "value": "15:00"},
            {"key": "event_start",  "value": "19:30"},
            {"key": "bride_room",   "value": "105"},
        ],
    }
    def table(name):
        return SimpleNamespace(scan=lambda: {"Items": deepcopy(tables[name])})
    fake = SimpleNamespace(resource=lambda *a, **kw: SimpleNamespace(Table=table))
    with patch.dict(sys.modules, {"boto3": fake}):
        import importlib
        import lambda_function
        importlib.reload(lambda_function)
        from lambda_function import lambda_handler
        event = {"httpMethod": "POST", "body": json.dumps({"sharing": [solo("a"), solo("b")]})}
        result = json.loads(lambda_handler(event, None)["body"])
        assert result["sharing_preview"] and len(result["rooms"]["101"]["guests"]) == 2
        assert "gender" not in json.dumps(result)
        saved = json.loads(lambda_handler({}, None)["body"])
        assert len(saved["rooms"]["101"]["guests"]) == 1
        event["body"] = json.dumps({"sharing": [solo("c")]})
        assert lambda_handler(event, None)["statusCode"] == 400
