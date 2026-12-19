# Saturday Tasks — 19 December 2026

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
- Groom-side guests prefer rooms near `groom_room` (new config key)
- "Near" = same floor using existing `nearby` field — not forced adjacency
- **Preferred, not required** — can share in edge cases if no other rooms available
- If `groom_room` not set in config → skip groom-side preference, show warning

Add two new wishes handled internally (not set by coordinator, derived from `side` field):
- `side == "bride"` → treated like `wishes: ["bride"]` automatically
- `side == "groom"` → treated like `wishes: ["groom"]` automatically

### Config changes
Add `groom_room` key to config table and `wedding.json`:
```json
{"key": "groom_room", "value": "101"}
```

Update `load_data.py` to load `groom_room` from `wedding.json`.
Update `lambda_function.py` to pass `groom_room` to `allot_rooms`.

### wedding.json changes
- Assign `side` to each guest family:
  - Shah, Patel, Mehta → `"bride"` side
  - Joshi, Rao, Kapoor, Sharma → `"groom"` side
  - Nair, Desai, Verma → `""` (neutral/friends)
  - Independent guests → `""`
- Set `groom_room` to a room on a different floor from `bride_room`
  - `bride_room: "105"` (floor 1)
  - `groom_room: "109"` (floor 2)

### rooms.py changes
Add `groom_room` parameter to `allot_rooms`.
In `evaluate()`, add handling for `wish == "groom"`:
- Same logic as `wish == "bride"` but uses `groom_room`

Auto-derive wishes from `side` field before running allotment:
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
| 1 | Sai's commit 08 (before/after diff UI) | Preet merges after review |
| 2 | Bride/groom sides | Preet |
| 3 | Rule-based parser | Preet |
| 4 | Sai's commit 10 (approve/reject + messages) | Preet merges after review |
| 5 | K2/K3/K4 if Krish finishes | Preet merges after review |
| 6 | Final deploy + verify Amplify | Preet |
| 7 | Feature freeze 18:00 IST | Everyone |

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

**Setup:** Shah family in room 101, needs vehicles. Mira Patel locked in 102, Asha Mehta checked-in in 103. Car A seats 6 from 13:00, Car B seats 4 from 17:00, Car C seats 4 from 19:45. Sangeet at 20:30.

**Success run:** Coordinator types "train 3 hours late, Shah family arriving at 18:00 and they are now 6 not 4". Parser fills the form. Replan shows before/after. Approve. 2 extra Shah guests land in a spare room, all trips shift to 18:00. Refresh confirms 52 guests.

**Failure run:** Coordinator disables Car B. Replan shows 2 seats short, ceremony missed. Reject. Restore Car B. Approve. Refresh confirms 52 guests.

**Video split (160 seconds total):**
- Sai: 100 seconds — introduces the delay, shows both outcomes
- Preet: 40 seconds — traces Amplify → API Gateway → Lambda → DynamoDB
- Sai: 20 seconds — shows saved result after approve

---

## 6. Submission checklist

- [ ] Public repository with setup steps in README
- [ ] Demo video under 3 minutes on YouTube (public or unlisted)
- [ ] Short writeup: problem, build, where AWS fits
- [ ] AI tools listed (Claude, Kiro, Codex)
- [ ] Every member registered and student-verified on AWS Builder Center
- [ ] Submitted on Winter Hacks form by 22:00 IST Sunday
