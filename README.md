# Atithi

A wedding room and vehicle planner. When a train is late or a family grows, the coordinator re-plans without moving checked-in guests.

**Built for Winter Hacks 2026** (WeMakeDevs with AWS Builder Center), 17–20 December 2026.

**Live app:** https://atithi.amplify.app/  
**Demo video:** [YouTube link]  
**Writeup:** In the submission form  
**Team:** Preet Kotak, Sai, Krish

---

## Try it in two minutes

**Local mode with sample data (no AWS account):**

```bash
git clone https://github.com/Preet-Kotak/Atithi.git
cd Atithi
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install boto3 pytest

# Load 52 sample guests into local test mode
python scripts/load_demo_50_guests.py

# Run the planner
python -c "
from backend.rooms import allot_rooms
from backend.trips import plan_trips
import json

guests = json.load(open('demo/wedding.json'))['guests'][:10]
rooms = [{'number':'101','capacity':4,'floor':1,'near_lift':True,'nearby':[],'available':True}]
vehicles = [{'name':'Car A','seats':6,'available':True,'available_from':'10:00'}]

print('Rooms:', allot_rooms(guests, rooms))
print('Trips:', plan_trips(guests, vehicles, '11:00', '15:00'))
"
```

**With AWS (live app):**

Visit https://atithi.amplify.app/ to see the full app with the live API backend.

---

## The problem

It's 11 PM at a wedding. A family's train is 3 hours late. Two more guests are joining them. Their room fits 4, now they need space for 6. The coordinator has a spreadsheet and no way to know who to move without breaking other arrangements.

Locked guests (already checked-in) cannot be moved. Elders need the lower floor near the lift. The bride's family should stay close. Every change cascades.

---

## What it does, in one incident

**Before the change:**
- Shah family: 4 people in room 102 (capacity 4), arriving at 11:00
- Patel family: 3 people in room 201 (capacity 6), arriving at 11:00
- Cars pick them up, shuttle them to events

**The coordinator enters:**  
"Shah family late, arriving 18:00, now 6 not 4"

**The app:**
1. Parses the message (rule-based, with optional Bedrock fallback)
2. Creates a proposal showing before/after
3. Shah family: trips shift to 18:00, Patel family keeps 11:00 (family filter works)
4. Adds 2 Shah guests: room 102 now needs 6 beds but has 4
5. Shows: "Patel room 201 has space for 3 more"
6. Flags the conflict without auto-fixing

**Coordinator reviews and approves.** The 2 new Shah guests are added, their late trips are saved, and the coordinator manually moves 2 people to the Patel room.

Locked or checked-in guests never move. Rooms and vehicles are never double-booked.

---

## Where AWS fits

| Service | What it does here | File |
|---|---|---|
| **API Gateway** | REST API routes (`/plan`, `/replan`, `/guests`, `/rooms`, `/vehicles`, `/config`, `/proposals`, `/event`) | Configured in AWS Console |
| **Lambda** | Runs Python planning code (rooms, trips, replanning) | `backend/lambda_function.py` |
| **DynamoDB** | 5 tables: guests, rooms, vehicles, config, proposals | Tables: `guests`, `rooms`, `vehicles`, `config`, `proposals` |
| **Strands Agents** (optional) | Bedrock-backed message rewriting if model is set | `backend/message_parser.py` |
| **Region** | ap-southeast-2 | All resources |

The AI agent (Strands) only rewrites coordinator messages when Bedrock access is available. All planning logic is deterministic Python code in `backend/rooms.py`, `backend/trips.py`, and `backend/replan.py`.

---

## How planning works

**Must rules (never violated):**
- Room capacity: a 4-bed room holds max 4 people
- Vehicle seats: a 6-seat car carries max 6 people per trip
- No double-booking: a car must return before its next trip
- Locked guests stay in their room
- Checked-in guests stay in their room
- Families stay together when possible (up to 2 families per car)

**Wishes (best-effort, skipped if impossible):**
- `"bride"` → room near the bride's room (config: `bride_room`)
- `"groom"` → room near the groom's room (config: `groom_room`)
- `"lift"` → room near the lift (`room.near_lift = true`)
- `"lower"` → lowest available floor
- Wheelchair guests board cars first
- Elders get priority seating

**When details are missing:**
- `needs_room: "undecided"` → goes to pending list
- `needs_vehicle: "undecided"` → goes to pending list
- Empty `wishes` → no preference, any room works
- No `gender` or `sharing_preference` → can share with anyone

The planner fills in defaults and warns about missing information. It never invents data.

---

## Run it

**Prerequisites:**
- Python 3.11+
- AWS CLI configured (`aws configure`)
- boto3 installed

**Local backend tests:**

```bash
python -m pytest tests/ -v
```

202 tests cover room allocation, trip planning, replanning, edge cases, multi-event support, and family-specific late arrivals.

**Load demo data into DynamoDB:**

```bash
aws configure set region ap-southeast-2
python scripts/load_demo_50_guests.py
```

This wipes and reloads all 5 tables with 52 sample guests, 15 rooms, 4 vehicles, and 3 events.

**Deploy Lambda (if updating backend):**

```bash
cd backend
zip atithi-lambda-deploy.zip lambda_function.py rooms.py trips.py replan.py message_parser.py
aws lambda update-function-code \
  --function-name hello \
  --zip-file fileb://atithi-lambda-deploy.zip \
  --region ap-southeast-2
```

**Frontend:**

Open `frontend/index.html` in a browser. It calls the live API Gateway endpoint. No build step required.

---

## Repository map

```
Atithi/
├── backend/              # Lambda function code
│   ├── lambda_function.py  # API handler (GET/POST routes)
│   ├── rooms.py            # Room allocation logic
│   ├── trips.py            # Trip planning (station→hotel, hotel→venue)
│   ├── replan.py           # Replanning engine (before/after diff)
│   └── message_parser.py   # Coordinator message parsing
├── frontend/             # Static HTML/JS (no build)
│   ├── index.html          # Main coordinator dashboard
│   ├── coordinator.js      # Room/vehicle/trip display
│   ├── replan.js           # Replanning UI and change forms
│   ├── sharing.js          # Room sharing preferences
│   ├── tools.js            # Message suggestion and drafts
│   └── trip-events.js      # Multi-event trip display
├── demo/                 # Sample data
│   └── wedding.json        # 55 guests, 13 rooms, 4 vehicles, 3 events
├── scripts/              # Utilities
│   ├── load_data.py        # Load wedding.json → DynamoDB
│   ├── load_demo_50_guests.py  # Load 52-guest scenario
│   └── comprehensive_test.py   # Backend + live API tests
└── tests/                # 202 pytest tests
    ├── test_rooms.py
    ├── test_trips.py
    ├── test_replan.py
    ├── test_replan_edge.py
    ├── test_late_arrival_family.py  # Family filter tests
    ├── test_multi_event.py
    ├── test_proposals.py
    ├── test_sharing.py
    └── test_crud.py        # API CRUD tests
```

---

## Tests

```bash
# All 202 tests
python -m pytest tests/ -v

# Specific modules
python -m pytest tests/test_rooms.py -v
python -m pytest tests/test_trips.py -v
python -m pytest tests/test_replan.py -v

# Comprehensive (backend + live API)
python scripts/comprehensive_test.py
```

**Test coverage:**
- Room allocation with wishes, conflicts, gender preferences, capacity constraints
- Trip planning with multi-event support, standby cars, priority boarding
- Replanning scenarios: late arrival, extra guests, cancelled guests, vehicle breakdown, room unavailable, event time change
- Late arrival with family filter (only late family shifts, others stay on-time)
- Edge cases: locked/checked-in guests, overflow, missing data, invalid input

---

## Known gaps

**No automatic room reassignment.**  
When extra guests overflow a room, the app shows the conflict and suggests rooms with space. The coordinator manually moves guests.

**Late arrival family filter only affects trips.**  
Room allocation always uses the full guest list. Only trip planning splits by family when a specific family is late.

**Message parsing is rule-based.**  
The coordinator message parser uses regex patterns. Bedrock Strands fallback exists but requires model access (blocked during the hackathon). The parser handles common patterns: "3 hours late", "now 6 not 4", "Car A broke down", "room 102 closed".

**No SMS or email sending.**  
The app drafts messages for drivers and families. The coordinator copies and sends them manually.

**No undo.**  
Once a proposal is approved, the coordinator cannot roll it back. They must create a new change to reverse it.

**Multi-event trip display is basic.**  
Trips are grouped by event name. Return trips (venue→hotel, hotel→station) are planned but display needs refinement.

**No authentication.**  
The API is public. In production, use API Gateway authorizers or Cognito.

---

## AI tools used

We used AI coding assistants to generate starter code, debug, and speed up development. Every line was reviewed. We understand and can explain the code.

- **Claude (Anthropic)** – project planning, backend logic, test generation
- **Kiro (AWS)** – development assistance and debugging (Preet, Krish)
- **Codex (OpenAI)** – development assistance (Sai)

The Bedrock Strands agent (optional, only for message rewriting) uses `anthropic.claude-3-5-haiku-20241022` when available. During the hackathon, Bedrock access was blocked, so the fallback rule-based parser ran instead.

---

## Team

- **Preet Kotak** – Backend (rooms, trips, replan), Lambda deployment, DynamoDB schema, testing
- **Sai** – Frontend (coordinator UI, replan forms, trip display), API integration
- **Krish** – Frontend (sharing preferences, tools, message drafts), data loading

Built 17–20 December 2026 for Winter Hacks (WeMakeDevs with AWS Builder Center).

**GitHub:** https://github.com/Preet-Kotak/Atithi
