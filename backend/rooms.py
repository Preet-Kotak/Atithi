def allot_rooms(guests, rooms):
    """
    Allot rooms to guests.

    Rules:
    - Guests with needs_room = "no" are skipped.
    - Guests with needs_room = "undecided" go to pending.
    - Different families don't share a room.
    - No room exceeds its capacity.
    - Guests with no room available go to unassigned.

    Returns a dict with keys: rooms, pending, unassigned.
    """
    result = {"rooms": {}, "pending": [], "unassigned": []}

    # Group guests by family, only those who need a room
    families = {}
    for guest in guests:
        needs = guest.get("needs_room")
        if needs == "undecided":
            result["pending"].append(guest["guestID"])
            continue
        if needs != "yes":
            continue
        family = guest.get("family", "__no_family__")
        families.setdefault(family, []).append(guest["guestID"])

    # Sort families largest first so big groups get placed first
    sorted_families = sorted(families.items(), key=lambda x: len(x[1]), reverse=True)

    # Track remaining capacity for each room
    remaining = {r["number"]: r["capacity"] for r in rooms}

    for family, member_ids in sorted_families:
        size = len(member_ids)
        # Find the smallest room that fits the whole family
        fit = None
        for room_number, cap in sorted(remaining.items(), key=lambda x: x[1]):
            if cap >= size:
                fit = room_number
                break
        if fit:
            result["rooms"].setdefault(fit, []).extend(member_ids)
            remaining[fit] -= size
        else:
            result["unassigned"].extend(member_ids)

    return result
