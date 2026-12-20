# Late Arrival Family Filter - How It Works

## Your Question
"If family is late, only affected ones will be late right? Not the ones before them?"

## Current Implementation (WRONG)

**What happens now when Shah family arrives late at 18:00:**

```json
Before: Shows ALL families at 11:00
After:  Shows ONLY Shah family at 18:00  ❌ OTHER FAMILIES DISAPPEAR!
```

**Problem**: Other families (Patel, Kapoor) disappear from "after" because we filter them out completely.

---

## What You Want (CORRECT)

**When Shah family arrives late at 18:00:**

```json
Before: 
  - Shah family: 11:00 → 15:00 event
  - Patel family: 11:00 → 15:00 event  
  - Kapoor family: 11:00 → 15:00 event

After:
  - Shah family: 18:00 → 20:30 event (LATE - misses 15:00 Haldi)
  - Patel family: 11:00 → 15:00 event (UNCHANGED)
  - Kapoor family: 11:00 → 15:00 event (UNCHANGED)
```

**Expected warnings:**
- "Shah family arrives at 18:00, misses 15:00 Haldi ceremony"
- "Shah family can only attend 20:30 Sangeet"

---

## Why Current Code is Wrong

**Current logic** (`replan.py` line 165):
```python
if family_filter:
    filtered_guests = [g for g in guests if g.get("family") == family_filter]
trip_plan = plan_trips(filtered_guests, vehicles, arrival_time, trip_input)
```

This **removes** other families from trip planning entirely!

---

## Solution Options

### Option 1: Per-Guest Arrival Times (COMPLEX)
Modify `trips.py` to accept per-guest arrival times:
```python
# Each guest has their own arrival_time
guests = [
    {"guestID": "g1", "family": "Shah", "arrival_time": "18:00"},
    {"guestID": "g5", "family": "Patel", "arrival_time": "11:00"},
]
```

**Pros**: Most accurate  
**Cons**: Major refactor of trips.py (100+ lines)

### Option 2: Split and Merge Trips (MEDIUM)
Calculate two separate trip plans and merge them:
```python
# Plan 1: On-time families at 11:00
on_time_guests = [g for g in guests if g.get("family") != family_filter]
trips_on_time = plan_trips(on_time_guests, vehicles, "11:00", events)

# Plan 2: Late family at 18:00
late_guests = [g for g in guests if g.get("family") == family_filter]
trips_late = plan_trips(late_guests, vehicles, "18:00", events)

# Merge
all_trips = trips_on_time + trips_late
```

**Pros**: Works with current trips.py  
**Cons**: Car availability conflict (same car used in both plans)

### Option 3: Remove Family Filter from UI (SIMPLE)
Remove the family filter feature entirely - late arrival affects everyone.

**Pros**: No code changes, current behavior is consistent  
**Cons**: Less flexible for coordinators

---

## Recommended Fix: Option 2 with Car Split

**Implementation**:
1. Split vehicles between on-time and late families proportionally
2. Calculate separate trip plans
3. Merge trip lists
4. Warnings show which family misses which event

**Code change** (`replan.py` lines 355-360):
```python
if change_type == "late_arrival" and family_filter:
    # Split guests
    on_time = [g for g in new_guests if g.get("family") != family_filter]
    late = [g for g in new_guests if g.get("family") == family_filter]
    
    # Plan trips separately
    trips_on_time = plan_trips(on_time, new_vehicles, arrival_time, new_trip_input)
    trips_late = plan_trips(late, new_vehicles, new_arrival, new_trip_input)
    
    # Merge (handle car conflicts)
    all_trips = trips_on_time["trips"] + trips_late["trips"]
    
    # Build snapshot with merged trips
    after = {
        "rooms": room_plan,
        "trips": all_trips,
        "warnings": trips_on_time.get("warnings", []) + trips_late.get("warnings", [])
    }
else:
    # Normal flow
    after = _build_plan_snapshot(...)
```

---

## Demo Scenario with Correct Behavior

**Setup**: 
- Shah family: 4 people → 6 people (add g5, g6)
- Original arrival: 11:00
- Late arrival: 18:00
- Events: Haldi 15:00, Sangeet 20:30

**Before**:
```
Station → Hotel (11:00):
  - Car A: Shah family (g1-g4), Patel family (g5-g7)
  - Car B: Kapoor family (g8-g11)

Hotel → Venue Haldi (14:30):
  - Car A: Shah + Patel families
  - Car B: Kapoor family

Hotel → Venue Sangeet (20:00):
  - Car A: Shah + Patel families
  - Car B: Kapoor family
```

**After** (Shah late at 18:00, now 6 people):
```
Station → Hotel (11:00):
  - Car A: Patel family (g5-g7)
  - Car B: Kapoor family (g8-g11)

Station → Hotel (18:00):
  - Car A: Shah family (g1-g6) - 6 people

Hotel → Venue Haldi (14:30):
  - Car A: Patel family
  - Car B: Kapoor family
  - WARNING: Shah family misses Haldi (arrives 18:00)

Hotel → Venue Sangeet (20:00):
  - Car A: Shah family (6 people)
  - Car B: Patel + Kapoor families

Room allocation:
  - Shah family: Need 6-bed room (was 4-bed)
  - WARNING: Shah family room 102 (capacity 4) cannot fit 6 people
  - SUGGESTION: Move Shah to room 201 (capacity 6), move Patel to 102
```

---

## Decision Needed

Which option do you want?

1. **Option 2** (split & merge) - Shows correct behavior, medium work
2. **Option 3** (remove filter) - Simple, affects everyone equally
3. **Keep current** - Only late family shown in "after"

Let me know and I'll implement it!
