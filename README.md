# Atithi

Wedding room and vehicle planner built for Winter Hacks (WeMakeDevs x AWS Builder Center), December 2026.

## What it does

One coordinator manages rooms, vehicles, and event trips for all wedding guests. When something changes — a late train, extra guests, a broken car — the app re-plans and shows a before/after diff. Nothing changes until the coordinator approves.

## Stack

- Backend: Python on AWS Lambda
- API: AWS API Gateway
- Database: AWS DynamoDB
- Frontend: AWS Amplify
- AI agent: Strands Agents

## Setup

```bash
git clone https://github.com/Preet-Kotak/Atithi.git
cd Atithi
python -m venv .venv
.venv\Scripts\activate
pip install boto3 "botocore[crt]" pytest strands-agents
```

Connect to AWS:

```bash
aws login --region ap-southeast-2
aws configure set region ap-southeast-2
aws sts get-caller-identity
```

Run tests:

```bash
python -m pytest
```

## AI tools used

- Claude (Anthropic) — project planning, starter code
- Kiro (AWS) — development assistance ([@Preet-Kotak](https://github.com/Preet-Kotak))

## Independent guest sharing

Leave family blank for an independent guest. Store the optional string attributes
`gender` (female, male, non_binary or prefer_not_to_say) and `sharing_preference`
(private, same_gender, anyone or undecided) on the guest record. The existing
scripts/load_data.py importer passes these through without a schema migration.
Missing preferences default to private. Undecided or incomplete same-gender choices
require confirmation and a private room. Everyone in a room must be compatible.
The family sharing override never applies to independent guests.

The coordinator can preview different confirmed choices when independent guests
need rooms. Deploy backend/rooms.py with backend/lambda_function.py and publish
both frontend files together. Enable POST and OPTIONS on the existing API Gateway
route with CORS for the frontend. GET remains compatible with the old screen.
POST accepts {"sharing":[{"guestID":"g21","gender":"female","sharing_preference":"same_gender"}]}.
The public endpoint never saves overrides or returns raw gender and preference fields.
Use fictional data only. The sharing panel is always visible. Choose **Try a sharing example** to edit four
fictional guests locally, even if the API returns no independent guests. Exit the
example to return to the saved wedding. Sample choices never go to the API.
