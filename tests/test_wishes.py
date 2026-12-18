from test_sai import guest, allot_rooms


def test_wheelchair_then_relative_then_other():
    rooms = [dict(number=str(n), capacity=1, near_lift=n <= 2) for n in range(1, 5)]
    guests = [guest("a"), guest("b", wishes=["lift"]),
              guest("c", relative=True, wishes=["lift"]),
              guest("d", wheelchair=True, wishes=["lift"])]
    result = allot_rooms(guests, rooms)
    assert result["rooms"]["1"] == ["d"]
    assert result["rooms"]["2"] == ["c"]
    assert "full or reserved" in result["warnings"][0]


def test_lowest_available_floor_and_fixed_reason():
    rooms = [dict(number="1", capacity=1, floor=0, available=False),
             dict(number="2", capacity=1, floor=2),
             dict(number="3", capacity=1, floor=1)]
    guests = [guest("a", wishes=["lower"]), guest("b", room="2", locked=True, wishes=["lower"])]
    result = allot_rooms(guests, rooms)
    assert result["rooms"]["3"] == ["a"]
    assert "floor 2 instead of floor 1" in result["warnings"][0]
    assert "protected" in result["warnings"][0]


def test_missing_details_are_explained_without_changing_assignment():
    guests = [guest("a", wishes=["family", "bride", "lower", "lift"])]
    result = allot_rooms(guests, [dict(number="1", capacity=1)])
    assert result["rooms"] == {"1": ["a"]}
    assert len(result["warnings"]) == 4
    assert all("skipped, missing" in w for w in result["warnings"])


def test_unavailable_lift_room():
    result = allot_rooms([guest("a", wishes=["lift"])], [
        dict(number="1", capacity=1, near_lift=True, available=False),
        dict(number="2", capacity=1, near_lift=False)])
    assert "matching rooms unavailable" in result["warnings"][0]
