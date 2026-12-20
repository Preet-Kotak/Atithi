# Saturday Tasks — 19 December 2026

---

## 🚀 Team Access & Deployment Guide

### AWS Account Setup (Using AWS Organizations)
**Current Setup:** 
- Organization Master: u24cs100@coed.svnit.ac.in (202113032816)
- Your Account: 685027581496 (member of organization)
- **Good News:** You're already using AWS Organizations! 🎉

### Easiest Way: Create IAM Users in Your Account

**Step 1: Preet Creates IAM Users**
```bash
# Create IAM user for Sai
aws iam create-user --user-name sai
aws iam create-access-key --user-name sai > sai-credentials.json

# Create IAM user for Krish
aws iam create-user --user-name krish
aws iam create-access-key --user-name krish > krish-credentials.json

# Give Lambda deployment permissions
aws iam attach-user-policy --user-name sai --policy-arn arn:aws:iam::aws:policy/AWSLambda_FullAccess
aws iam attach-user-policy --user-name krish --policy-arn arn:aws:iam::aws:policy/AWSLambda_FullAccess

# Give DynamoDB read access
aws iam attach-user-policy --user-name sai --policy-arn arn:aws:iam::aws:policy/AmazonDynamoDBReadOnlyAccess
aws iam attach-user-policy --user-name krish --policy-arn arn:aws:iam::aws:policy/AmazonDynamoDBReadOnlyAccess

# View the credentials
cat sai-credentials.json
cat krish-credentials.json
```

**Step 2: Share Credentials Securely**
- Send `AccessKeyId` and `SecretAccessKey` to Sai/Krish via secure channel (Signal, encrypted message, NOT email)
- Delete the JSON files after sharing: `rm *-credentials.json`

**Step 3: Teammates Configure AWS CLI**
```bash
# Sai/Krish run:
aws configure
# AWS Access Key ID: <AccessKeyId from Preet>
# AWS Secret Access Key: <SecretAccessKey from Preet>
# Default region: ap-southeast-2
# Default output format: json

# Test access:
aws sts get-caller-identity
aws lambda get-function --function-name hello --region ap-southeast-2
```

**Step 4: Deploy Lambda**
```bash
# Use the script Preet created:
./scripts/deploy_lambda.sh

# Or on Windows:
.\scripts\deploy_lambda.ps1
```

### What Teammates CAN Do
✅ Update Lambda function code (`hello`)
✅ View Lambda CloudWatch logs
✅ Read all DynamoDB tables
✅ Test API Gateway endpoints
✅ Deploy changes independently

### What Teammates CANNOT Do
❌ Write to DynamoDB tables (read-only for safety)
❌ Delete Lambda function
❌ Modify IAM users/roles
❌ Change account settings

### Deployment Commands Reference
```bash
# Quick deploy (from project root):
./scripts/deploy_lambda.sh

# Manual deploy:
cd backend
zip lambda_deployment.zip lambda_function.py rooms.py trips.py replan.py
aws lambda update-function-code \
  --function-name hello \
  --zip-file fileb://lambda_deployment.zip \
  --region ap-southeast-2

# Test endpoint:
curl https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default/config

# View Lambda logs:
aws logs tail /aws/lambda/hello --follow --region ap-southeast-2
```

### Current AWS Resources
- **Account:** 685027581496
- **Lambda:** `hello` (ap-southeast-2)
- **API Gateway:** `hello-API` (18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com)
- **DynamoDB:** guests, rooms, vehicles, config, proposals
- **Frontend:** Auto-deploys from `test` branch (Amplify)

**⚠️ Coordinate deploys in team chat to avoid conflicts!**

---

## Critical Issues to Fix (Verified from code review)

### Display & Logic Issues - NEW DISCOVERY

**D1. Missing leg types for complete guest journey** ✅ REAL ISSUE - HIGH PRIORITY
- **Current Flow (2 legs only):**
  1. `station_to_hotel` - pickup from station
  2. `hotel_to_venue` - transport to events (reused for ALL events including station drop)
  
- **Required Flow (4 legs):**
  1. `station_to_hotel` - pickup guests from station, bring to hotel
  2. `hotel_to_venue` - transport guests from hotel to event venue
  3. `venue_to_hotel` - return guests from venue back to hotel (after event)
  4. `hotel_to_station` - drop guests at station for departure
  
- **Current Problem:** 
  - No return trip from venue to hotel after events
  - Station drop reuses `hotel_to_venue` leg type, displays as "Hotel → Venue" instead of "Hotel → Station"
  - Frontend shows ALL trips as "Station → Hotel" or "Hotel → Venue" with no distinction for returns
  
- **Impact:** 
  - Confusing trip display - users can't tell which direction trips are going
  - Missing return logistics - no planning for post-event returns to hotel
  - Station departure shows wrong destination text
  
- **Fix Required:**
  - **Backend (trips.py):** Add 2 new leg types: `venue_to_hotel` and `hotel_to_station`
  - **Backend (trips.py):** Generate return trips based on event `return: true` flag
  - **Backend (trips.py):** Generate station drop trips based on `station_drop: true` flag
  - **Frontend (replan.js, coordinator.js):** Update leg display logic (lines ~163) to show all 4 leg types:
    ```javascript
    const legName = {
      "station_to_hotel": "Station → Hotel",
      "hotel_to_venue": "Hotel → Venue",
      "venue_to_hotel": "Venue → Hotel",
      "hotel_to_station": "Hotel → Station"
    }[trip.leg] || trip.leg;
    ```
  - **Data (wedding.json):** Events already have `return` and `station_drop` flags - use them
  
- **Implementation Notes:**
  - Each event with `return: true` should generate venue→hotel return trips
  - Final event with `station_drop: true` should generate hotel→station drop trips
  - Return trips happen AFTER event end time (event.start + duration assumption or explicit end time)
  - Car availability must account for round-trip time (venue travel is 2x for return)
  
- **Priority:** HIGH - Core user journey is incomplete without return trips

### Frontend Issues - CONFIRMED

**F1. `replan.js` changeRequest() - Missing field parsing for extra_guests (Lines 143-153)** ✅ REAL ISSUE
- Boolean fields (elder, wheelchair, relative) sent as strings "true"/"false" instead of booleans
- `wishes` sent as comma-separated string instead of parsed array
- Backend expects: `{elder: false, wishes: []}`, Frontend sends: `{elder: "false", wishes: "lift,bride"}`
- **Fix:** Parse boolean strings to actual booleans and split wishes into array

**F2. `replan.js` changeRequest() - Cancelled guest multi-select broken** ✅ REAL ISSUE
- Line 152: `if (data.guest_ids) data.guest_ids = [data.guest_ids];` only captures ONE checkbox
- Should use: `fields.querySelectorAll('input[name="guest_ids"]:checked')` to get all
- **Impact:** Can only cancel one guest at a time even though UI shows checkboxes
- **Fix:** Collect all checked checkboxes and return as array

### Backend Issues - VERIFIED

**B1. `lambda_function.py` - KeyError on event_time_change approval (line 575)** ✅ REAL ISSUE
- Code references `item["_new_event"]` but replan.py saves `"_new_trip_input"`
- Line 525 internal_keys has `"_new_event"` but should be `"_new_trip_input"`
- **Impact:** CRASHES when approving any event_time_change proposal
- **Fix:** 
  - Line 525: Change `"_new_event"` to `"_new_trip_input"` in internal_keys list
  - Line 575: Change `new_event = item["_new_event"]` to `new_trip_input = item["_new_trip_input"]`
  - Line 617: Change `config_table.put_item(Item={"key": "event_start", "value": new_event})` appropriately

**B2. `lambda_function.py` - Rooms NOT persisted on approval** ✅ REAL ISSUE
- Line 609: Only vehicles are updated with batch_writer
- Room availability changes (from room_unavailable) are lost
- **Impact:** Room.available=false not persisted to DynamoDB on approval
- **Fix:** Add rooms_table.batch_writer() section similar to vehicles (after line 611)

**B3. `lambda_function.py` - No backend validation of can_approve** ✅ REAL ISSUE
- Approval handler (line 565+) doesn't re-check conflicts before applying
- Could approve a conflicting proposal by modifying POST request
- **Fix:** Add `if item.get("can_approve") is not True:` check before applying changes

**B4. `lambda_function.py` - No status checks in approval handler (line 565)** ✅ REAL ISSUE
- Only checks `if item.get("status") == "approved"` for double-approval
- Doesn't check for `"rejected"` status
- **Impact:** Can approve previously-rejected proposals
- **Fix:** Change line 565 to `if item.get("status") in ["approved", "rejected"]:`

**B5. `lambda_function.py` - Vehicles ARE persisted** ❌ FALSE ALARM
- Lines 602-611: Vehicles ARE correctly updated with batch_writer
- Vehicle.available changes ARE persisted on approval
- **Status:** Already working correctly, no fix needed

**B6. `replan.py` - Late arrival family filter not implemented (Lines 248-253)** ✅ REAL ISSUE
- UI collects `family` field but backend ignores it (has `pass` statement)
- Applies late arrival to ALL guests instead of specified family
- **Options:** 
  1. Implement per-family arrival time tracking in trips.py
  2. Document as future enhancement and remove UI field
  3. Keep as-is since it's optional (family="") works for all guests
- **Decision:** LOW PRIORITY - Keep as-is for now, works when family not specified

### Integration Tests Needed

**T1. Multi-event replanning end-to-end** ⚠️ NEEDS TESTING
- Multi-event support added but not fully tested
- Verify trips grouped by event correctly
- Test: event_time_change → approve → verify config.events updated
- **Issue:** Need to verify how `_new_trip_input` (string or list) is saved to config

**T2. Room state persistence** ⚠️ NEEDS FIX (B2)
- Test will FAIL until B2 is fixed
- Test: room_unavailable → approve → verify room.available=false in DynamoDB

**T3. Config updates on event_time_change** ⚠️ NEEDS TESTING
- Verify config.events or config.event_start updates correctly
- Current code only updates `event_start` - may lose multi-event data
- Test both single-event and multi-event cases

---

## FALSE ALARMS / Already Working

**❌ Trip leg names are CORRECT**
- Backend correctly sets `leg: "station_to_hotel"` and `leg: "hotel_to_venue"`
- Frontend correctly displays "Station → Hotel" and "Hotel → Venue" (line 163 replan.js)
- **Status:** No issue, working as designed

**❌ Vehicle persistence is CORRECT**
- Lines 602-611 in lambda_function.py correctly batch-write vehicles
- Vehicle.available changes ARE persisted
- **Status:** No fix needed

---

## 1. Rule-based message parser (commit 11 fallback)

**Branch:** `feature/replan`
**File:** `backend/parser.py`
**Endpoint:** `POST /parse`

Build a Python function that takes a natural language message and returns a change descriptor for `/replan`.

Handle one change per message. Supported phrases:

| Message pattern | Output |
|---|---|
| "train X hours late" / "arriving at HH:MM" | `{"change_type": "late_arrival", "arrival_time": "HH:MM"}` |
| "X extra guests" / "family is now X not Y" | `{"change_type": "extra_guests", "new_guests": [...]}` |
| "Car X broke down" / "Car X unavailable" | `{"change_type": "vehicle_breakdown", "vehicle_name": "Car X"}` |
| "room X unavailable" / "room X closed" | `{"change_type": "room_unavailable", "room_number": "X"}` |
| "event moved to HH:MM" / "Sangeet at HH:MM" | `{"change_type": "event_time_change", "event_name": "Sangeet", "new_start": "HH:MM"}` |
| "X cancelled" / "X not coming" | `{"change_type": "cancelled_guest", "guest_ids": [...]}` |

**Lambda endpoint:**
```
POST /parse
Body: {"message": "train 3 hours late, Shah family arriving at 18:00"}
Response: {"change_type": "late_arrival", "arrival_time": "18:00", "confidence": "high"}
         or {"error": "Could not parse message", "raw": "..."}
```

If Bedrock unlocks — replace rule-based with Strands call, same input/output shape.
If Bedrock still blocked — rule-based runs silently, note in writeup.

**Bedrock architecture (write code, works when access granted):**
```
POST /parse
→ Lambda tries Strands Agent with Bedrock (Claude claude-3-5-haiku)
→ If AccessDeniedException → falls back to rule-based parser
→ Returns same change descriptor shape either way
```

Write `backend/parser.py` with both paths. Add `/parse` route to `lambda_function.py`.
Add API Gateway route `POST /parse` and Lambda permission.

**Tests:** `tests/test_parser.py`
- Each message pattern returns correct change_type
- Unknown message returns error gracefully
- HH:MM extraction handles "3 hours late" from current arrival_time
- Falls back cleanly if Strands unavailable

---

## 2. Bride and groom sides (rooms.py + wedding.json + config)

**Branch:** `feature/replan` or `test` directly

### Guest field
Add `side` field to each guest: `"bride"`, `"groom"`, or `""` (not set).
- Coordinator sets it from the edit form (Sai wires the UI dropdown)
- Already supported by `PUT /guests/{guestID}` — no backend change needed for CRUD

### Room allotment logic (rooms.py)
- Bride-side guests prefer rooms near `bride_room` (already in config)
- Groom-side guests prefer rooms near `groom_room` (✅ **DONE - already in config**)
- "Near" = same floor using existing `nearby` field — not forced adjacency
- **Preferred, not required** — can share in edge cases if no other rooms available
- If `groom_room` not set in config → skip groom-side preference, show warning

Add two new wishes handled internally (not set by coordinator, derived from `side` field):
- `side == "bride"` → treated like `wishes: ["bride"]` automatically
- `side == "groom"` → treated like `wishes: ["groom"]` automatically

### Config changes
✅ **DONE** - `groom_room` already in config table and `wedding.json`
```json
{"key": "groom_room", "value": "101"}
```

✅ **DONE** - `load_data.py` loads `groom_room` from `wedding.json`
✅ **DONE** - `lambda_function.py` passes `groom_room` to `allot_rooms`

### wedding.json changes
- Assign `side` to each guest family:
  - Shah, Patel, Mehta → `"bride"` side
  - Joshi, Rao, Kapoor, Sharma → `"groom"` side
  - Nair, Desai, Verma → `""` (neutral/friends)
  - Independent guests → `""`
- ✅ **DONE** - `groom_room: "101"` already set

### rooms.py changes
✅ **DONE** - `groom_room` parameter added to `allot_rooms`
✅ **DONE** - `evaluate()` handles `wish == "groom"`

**TODO:** Auto-derive wishes from `side` field before running allotment:
```python
for g in guests:
    if g.get("side") == "bride" and "bride" not in g.get("wishes", []):
        g = {**g, "wishes": list(g.get("wishes", [])) + ["bride"]}
    elif g.get("side") == "groom" and "groom" not in g.get("wishes", []):
        g = {**g, "wishes": list(g.get("wishes", [])) + ["groom"]}
```

**Tests:** `tests/test_sides.py`
- Bride-side guests prefer rooms near bride_room
- Groom-side guests prefer rooms near groom_room
- Mixed families can still share in edge cases
- Missing groom_room shows warning, doesn't crash
- Neutral guests unaffected

---

## 3. Merge order for Saturday

| Order | What | Who |
|---|---|---|
| 0 | **Fix critical bugs (F1, F2, B1-B4, D1)** | **Preet** |
| 0a | **Implement 4-leg trip flow (D1 - HIGH PRIORITY)** | **Preet** |
| 1 | Sai's commit 08 (before/after diff UI) | Preet merges after review |
| 2 | Bride/groom sides (finish auto-derive wishes) | Preet |
| 3 | Rule-based parser | Preet |
| 4 | Sai's commit 10 (approve/reject + messages) | Preet merges after review |
| 5 | K2/K3/K4 if Krish finishes | Preet merges after review |
| 6 | **Run integration tests (T1-T3)** | **Preet** |
| 7 | Final deploy + verify Amplify | Preet |
| 8 | Feature freeze 18:00 IST | Everyone |

---

## 3a. Implementation Plan for 4-Leg Trip Flow (D1)

**Files to modify:**
1. `backend/trips.py` - Core trip generation logic
2. `frontend/replan.js` - Trip display in replan preview (line 163)
3. `frontend/coordinator.js` - Trip display in main view (line 76, 369)
4. `demo/wedding.json` - Already has correct event flags

**Backend changes (trips.py):**
```python
# Add venue_to_hotel leg generation
# After hotel_to_venue trips are generated:
if event.get("return"):
    # Generate return trips: venue → hotel
    # departure = event_end (or event_start + 2 hours assumption)
    # car must have finished its outbound hotel→venue trip
    
# Add hotel_to_station leg generation  
# For event with station_drop: true:
if event.get("station_drop"):
    # Generate station drop trips: hotel → station
    # departure = checkout time (event start time for final "Hotel to Station" event)
```

**Frontend changes:**
```javascript
// replan.js line 163, coordinator.js lines 76 & 369
const legNames = {
  "station_to_hotel": "Station → Hotel",
  "hotel_to_venue": "Hotel → Venue", 
  "venue_to_hotel": "Venue → Hotel",
  "hotel_to_station": "Hotel → Station"
};
const leg = t => (t.event ? t.event+" · " : "") + 
  (legNames[t.leg] || t.leg);
```

**Testing:**
- Multi-event wedding with return trips generates all 4 leg types
- Car availability correctly accounts for round-trip times
- Event without `return: true` skips venue→hotel leg
- Station drop only happens for event with `station_drop: true`
- Display shows correct directional arrows for each leg type

---

## 3. Merge order for Saturday

| Order | What | Who |
|---|---|---|
| 0 | **Fix critical bugs (F1, F2, B1-B4)** | **Preet** |
| 1 | Sai's commit 08 (before/after diff UI) | Preet merges after review |
| 2 | Bride/groom sides (finish auto-derive wishes) | Preet |
| 3 | Rule-based parser | Preet |
| 4 | Sai's commit 10 (approve/reject + messages) | Preet merges after review |
| 5 | K2/K3/K4 if Krish finishes | Preet merges after review |
| 6 | **Run integration tests (T1-T3)** | **Preet** |
| 7 | Final deploy + verify Amplify | Preet |
| 8 | Feature freeze 18:00 IST | Everyone |

---

## 4. Sunday tasks

| Time | Task | Who |
|---|---|---|
| 09:00–11:00 | Bug fixes | All |
| 11:00–13:00 | Strands if Bedrock unlocks | Preet |
| 14:00–16:00 | Final Lambda deploy, verify Amplify | Preet |
| 16:00–18:00 | Feature freeze | All |
| 18:00–20:00 | AWS architecture writeup, submission form | Preet |
| 18:00–20:00 | Record demo video (under 3 min) | Sai |
| 20:00–22:00 | Review recording, check repo public, submit | All |

---

## 5. Demo scenario (from team plan)

**Setup:** Shah family in room 201, needs vehicles. Mira Patel locked in 202, Asha Mehta checked-in in 203. Car A seats 6 from 10:00, Car B seats 6 from 10:00, Car C seats 4 from 13:00, Car D seats 4 from 17:30. Multi-event schedule: Haldi 15:00, Sangeet 20:30, Station departure 11:00 next day.

**Complete journey flow to demonstrate:**
1. **Arrival (11:00):** Station → Hotel trips for all guests needing vehicles
2. **Event 1 (15:00 Haldi):** Hotel → Venue trips (Courtyard), then Venue → Hotel returns  
3. **Event 2 (20:30 Sangeet):** Hotel → Venue trips (Rose Garden), then Venue → Hotel returns
4. **Departure (11:00+1):** Hotel → Station trips for checkout

**Success run:** Coordinator types "train 3 hours late, Shah family arriving at 18:00 and they are now 6 not 4". Parser fills the form. Replan shows before/after with ALL 4 leg types displayed correctly. Approve. 2 extra Shah guests land in a spare room, all trips shift to 18:00. Refresh confirms 55 guests and complete journey coverage.

**Failure run:** Coordinator disables Car B. Replan shows insufficient seats for returns, ceremony missed. Reject. Restore Car B. Approve. Refresh confirms all legs planned.

**Video split (160 seconds total):**
- Sai: 100 seconds — introduces the delay, shows both outcomes, highlights complete journey (arrival → events → returns → departure)
- Preet: 40 seconds — traces Amplify → API Gateway → Lambda → DynamoDB, shows 4-leg trip generation
- Sai: 20 seconds — shows saved result after approve with all trip types visible

---

## 6. Submission checklist

- [ ] Public repository with setup steps in README
- [ ] Demo video under 3 minutes on YouTube (public or unlisted)
- [ ] Short writeup: problem, build, where AWS fits
- [ ] AI tools listed (Claude, Kiro, Codex)
- [ ] Every member registered and student-verified on AWS Builder Center
- [ ] Submitted on Winter Hacks form by 22:00 IST Sunday

---

## Testing Checklist (Post-Fix Verification)

- [ ] Extra guests with all fields (elder, wheelchair, wishes) save correctly as booleans/arrays
- [ ] Multiple guests can be cancelled in one operation
- [ ] Event time change proposals approve without KeyError crash (B1 fix)
- [ ] Room unavailable approval persists room.available = false to DynamoDB (B2 fix)
- [ ] ✅ Vehicle breakdown approval persists vehicle.available (already working)
- [ ] Proposals with conflicts cannot be approved (B3 fix - backend validation)
- [ ] Rejected proposals cannot be re-approved (B4 fix)
- [ ] Already-approved proposals cannot be re-approved (already checks this)
- [ ] Multi-event schedule updates work end-to-end (T1 - needs testing)
- [ ] Config.events or event_start persists correctly (T3 - needs verification)
- [ ] All 196 tests still pass
- [ ] Live API tests pass for all replan change types
- [ ] ✅ Trip leg names display correctly (confirmed working)
