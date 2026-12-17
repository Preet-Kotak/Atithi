import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from rooms import allot_rooms

ROOMS = [
    {"number": "101", "capacity": 2},
    {"number": "102", "capacity": 3},
]


def make_guest(guest_id, family, needs_room="yes"):
    return {"guestID": guest_id, "family": family, "needs_room": needs_room}


def test_family_of_three_gets_the_big_room():
    guests = [make_guest("g1", "Sharma"), make_guest("g2", "Sharma"), make_guest("g3", "Sharma")]
    result = allot_rooms(guests, ROOMS)
    assert result["rooms"] == {"102": ["g1", "g2", "g3"]}


def test_undecided_guest_is_pending():
    result = allot_rooms([make_guest("g1", "Patel", "undecided")], ROOMS)
    assert result["pending"] == ["g1"]
    assert result["rooms"] == {}


def test_no_rooms_means_unassigned():
    result = allot_rooms([make_guest("g1", "Patel")], [])
    assert result["unassigned"] == ["g1"]
