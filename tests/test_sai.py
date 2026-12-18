import sys
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from rooms import allot_rooms


def guest(i, **kw):
    return dict(guestID=i, needs_room="yes", **kw)


def test_private_and_shared():
    # Family guests: without sharing they get separate rooms; allow_sharing alone isn't enough
    # for independent guests — they need sharing_preference="anyone"
    family_guests = [guest("a", family="A"), guest("b", family="B")]
    rooms = [dict(number="1", capacity=2)]
    assert allot_rooms(family_guests, rooms)["unassigned"] == ["b"]
    assert allot_rooms(family_guests, rooms, allow_sharing=True)["rooms"]["1"] == ["a", "b"]

    # Independent guests need explicit sharing_preference="anyone" to share
    solo_guests = [guest("a", sharing_preference="anyone"), guest("b", sharing_preference="anyone")]
    assert allot_rooms([guest("a"), guest("b")], rooms)["unassigned"] == ["b"]
    assert allot_rooms(solo_guests, rooms)["rooms"]["1"] == ["a", "b"]


def test_fixed_conflicts():
    for flag in ("locked", "checked_in"):
        g = guest("x", room="a", **{flag: True})
        assert allot_rooms([g], [dict(number="b", capacity=1)])["conflicts"]


def test_rank_and_missing():
    guests = [guest("a", wishes=["lift"]), guest("b", wishes=["lift"], elder=True)]
    rooms = [dict(number="1", capacity=1, near_lift=True), dict(number="2", capacity=1)]
    plan = allot_rooms(guests, rooms)
    assert plan["rooms"]["1"] == ["b"]
    assert "missing" in plan["warnings"][0]
    assert allot_rooms(guests, rooms, priority=["other","relative","access"])["rooms"]["1"] == ["a"]


def test_proximity():
    rooms = [dict(number="1", capacity=1, nearby=[]), dict(number="2", capacity=1, nearby=["3"]),
             dict(number="3", capacity=1)]
    for wish in ["family", "bride"]:
        guests = [guest("a", wishes=[wish], near_family="B"), guest("b", family="B", room="3")]
        assert allot_rooms(guests, rooms, bride_room="3")["rooms"]["2"] == ["a"]


def test_extra_guests():
    d = json.loads((ROOT / "demo/wedding.json").read_text())
    plan = allot_rooms(d["guests"], d["rooms"])
    # Family guests with needs_room=yes should all be assigned (auto-split handles overflow)
    family_guests = {g["guestID"] for g in d["guests"]
                     if g.get("needs_room") == "yes" and (g.get("family") or "").strip()}
    assert not (family_guests & set(plan.get("unassigned", [])))
