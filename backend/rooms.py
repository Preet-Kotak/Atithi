"""Pure room planner. No AWS imports or writes."""
from collections import defaultdict

DEFAULT = ("access", "relative", "other")


GENDERS = ("female", "male", "non_binary")
PREFERENCES = ("private", "same_gender", "anyone", "undecided")


def family(g):
    name = (g.get("family") or "").strip()
    return ("family", name) if name else ("guest", g["guestID"])


def compatible(a, b, allow_sharing=False):
    """Family sharing is a separate opt-in and never overrides solo consent."""
    left, right = family(a), family(b)
    if left[0] == "family" or right[0] == "family":
        return left == right or (allow_sharing and left[0] == right[0])
    choices = (a.get("sharing_preference"), b.get("sharing_preference"))
    if choices == ("anyone", "anyone"):
        return True
    return (all(c in ("same_gender", "anyone") for c in choices)
            and a.get("gender") in GENDERS and a.get("gender") == b.get("gender"))



def tier(g):
    if g.get("elder") or g.get("wheelchair"):
        return "access"
    return "relative" if g.get("relative") else "other"


def allot_rooms(guests, rooms, *, priority=DEFAULT, bride_room=None,
                groom_room=None, allow_sharing=False, split_families=None):
    """
    Allot rooms to guests.
    split_families=None means ALL families auto-split if they don't fit in one room.
    Pass split_families=[] to disable auto-split entirely.
    Pass split_families=["Shah"] to only split named families.
    """
    # Default: auto-split all families
    auto_split = split_families is None
    if sorted(priority) != sorted(DEFAULT):
        raise ValueError("Expected access, relative and other once each")
    if split_families is None:
        split_families = []  # auto_split handles it dynamically

    # Auto-derive wishes from side field
    enriched = []
    for g in guests:
        side = g.get("side", "")
        wishes = list(g.get("wishes") or [])
        if side == "bride" and "bride" not in wishes:
            wishes.append("bride")
        elif side == "groom" and "groom" not in wishes:
            wishes.append("groom")
        enriched.append({**g, "wishes": wishes})
    guests = enriched
    inventory = {str(r["number"]): r for r in rooms}
    people = {g["guestID"]: g for g in guests}
    if len(people) != len(guests) or len(inventory) != len(rooms):
        raise ValueError("Duplicate guest or room ID")
    assigned = defaultdict(list)
    pending, unassigned, conflicts, warnings = [], [], [], []
    waiting = defaultdict(list)

    def fits(n, group):
        room = inventory.get(n)
        if not room or not room.get("available", True):
            return False
        if len(assigned.get(n, [])) + len(group) > room["capacity"]:
            return False
        return all(compatible(people[i], guest, allow_sharing)
                   for i in assigned.get(n, []) for guest in group)

    def put(n, group):
        assigned[n].extend(g["guestID"] for g in group)

    ordered = sorted(guests, key=lambda g: (not (g.get("locked") or g.get("checked_in")),
                                            str(g["guestID"])))
    for g in ordered:
        key = g["guestID"]
        n = str(g.get("room") or "")
        if family(g)[0] == "guest" and g.get("needs_room") == "yes":
            choice = g.get("sharing_preference", "private")
            if choice not in PREFERENCES or choice == "undecided" or (
                    choice == "same_gender" and g.get("gender") not in GENDERS):
                warnings.append(f"{key}: confirm sharing details. Private room required for now.")
        fixed = g.get("locked") or g.get("checked_in")
        if fixed and (n or g.get("needs_room") == "yes"):
            if g.get("needs_room") != "yes" or not fits(n, [g]):
                conflicts.append(f"{key}: protected room {n or 'missing'} needs review")
                unassigned.append(key)
            else:
                put(n, [g])
        elif g.get("needs_room") == "undecided":
            pending.append(key)
        elif g.get("needs_room") == "yes":
            if fits(n, [g]):
                put(n, [g])
            else:
                waiting[family(g)].append(g)

    floors = [r["floor"] for r in rooms if r.get("floor") is not None
              and r.get("available", True)]
    lowest = min(floors, default=None)

    def wishes(g):
        return g.get("wishes") or ()

    def evaluate(g, n, wish):
        """Return a known match, known miss or unknown, plus its explanation."""
        r = inventory[n]
        if wish == "lift":
            if r.get("near_lift") is None:
                return None, "missing lift location"
            return bool(r["near_lift"]), "not near the lift"
        if wish == "lower":
            if r.get("floor") is None or lowest is None:
                return None, "missing floor number"
            return r["floor"] == lowest, f"floor {r['floor']} instead of floor {lowest}"
        if wish == "bride":
            if bride_room is None or str(bride_room) not in inventory:
                return None, "missing bride's room"
            targets = {str(bride_room)}
            label = f"the bride in room {bride_room}"
        elif wish == "groom":
            if groom_room is None or str(groom_room) not in inventory:
                return None, "missing groom's room"
            targets = {str(groom_room)}
            label = f"the groom in room {groom_room}"
        elif wish == "family":
            target = g.get("near_family")
            if not target:
                return None, "missing preferred family name"
            targets = {room for room, ids in assigned.items()
                       if any(people[i].get("family") == target for i in ids)}
            if not targets:
                return None, f"missing room assignment for {target}"
            label = f"the {target} family"
        else:
            return None, "unsupported preference"
        if n in targets:
            return True, ""
        if r.get("nearby") is None:
            return None, "missing nearby room numbers"
        return bool(targets.intersection(map(str, r["nearby"]))), f"not near {label}"

    def issues(g, n):
        for wish in wishes(g):
            ok, reason = evaluate(g, n, wish)
            if ok:
                continue
            prefix = f"{g.get('name') or g['guestID']} / {wish} / room {n}"
            if ok is None:
                yield f"{prefix}: skipped, {reason}"
                continue
            matches = [m for m in inventory if evaluate(g, m, wish)[0]]
            if g.get("locked") or g.get("checked_in"):
                why = "assignment protected by lock or check-in"
            elif str(g.get("room")) == n:
                why = "kept existing assignment"
            elif not matches:
                why = "no known matching room"
            elif all(not inventory[m].get("available", True) for m in matches):
                why = "matching rooms unavailable"
            elif not any(fits(m, [g]) for m in matches):
                why = "matching rooms full or reserved for another family"
            else:
                why = "kept the group together or prioritised other wishes"
            yield f"{prefix}: {reason} ({why})"

    def order(group):
        # A guest without a request should not consume a scarce requested room first.
        ranks = [priority.index(tier(g)) for g in group if wishes(g)]
        return (min(ranks, default=len(priority)), -len(group),
                any("family" in wishes(g) for g in group), str(group[0]["guestID"]))

    for group in sorted(waiting.values(), key=order):
        occupied = [n for n, ids in assigned.items()
                    if any(family(people[i]) == family(group[0]) for i in ids)]
        split = auto_split or group[0].get("family") in split_families
        while group:
            def score(n):
                # Count confirmed matches only. Missing metadata is never a win.
                counts = tuple(-sum(evaluate(g, n, w)[0] is True
                                    for g in group[:count] if tier(g) == t
                                    for w in wishes(g)) for t in priority)
                return (n not in occupied, counts,
                        inventory[n]["capacity"] - len(assigned.get(n, [])), n)

            options = [n for n in inventory if split or not occupied or n in occupied]
            count = len(group)
            while count and not any(fits(n, group[:count]) for n in options):
                count = count - 1 if split else 0
            if not count:
                unassigned.extend(g["guestID"] for g in group)
                if family(group[0])[0] == "guest":
                    warnings.append(f"{group[0]['guestID']}: no free room or compatible roommate")
                else:
                    warnings.append(f"{group[0]['family']}: no eligible room for {len(group)} together")
                break
            n = min((n for n in options if fits(n, group[:count])), key=score)
            put(n, group[:count])
            group = group[count:]

    for n, ids in assigned.items():
        for key in ids:
            warnings.extend(issues(people[key], n))

    # Large room consolidation warning
    # Find rooms that are less than half full and suggest consolidation
    for n, ids in assigned.items():
        cap = inventory[n]["capacity"]
        if cap >= 4 and len(ids) <= cap // 2:
            families_in = set(people[i].get("family", "") for i in ids if people[i].get("family"))
            if families_in:
                warnings.append(
                    f"Room {n} has {len(ids)}/{cap} beds used by {', '.join(sorted(families_in))}. "
                    f"Consider asking the coordinator to consolidate with another small group."
                )

    result = dict(rooms=dict(assigned), pending=pending, unassigned=unassigned)
    if conflicts:
        result["conflicts"] = conflicts
    if warnings:
        result["warnings"] = warnings
    return result
