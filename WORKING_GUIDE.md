# Working guide: wedding room and vehicle planner

Winter Hacks, 17 to 20 December 2026. Submit by **Sunday 8 PM** (the real deadline is Sunday midnight).

## 1. Ground rules

- **Type and run the code yourself.** If you can't explain a line, don't commit it yet.
- **Commit when something works**, not in one big dump at the end. Never change commit dates.
- **AI coding tools are allowed but must be listed** in the writeup. This guide and the starter code came from Claude, so list it.
- **Only work made during the hackathon.** No old project code.
- **Made-up guest data only.** The API link is public.
- **No keys or passwords in Git.**

## 2. Where things stand (Thursday 4 PM)

| Item | Status |
|---|---|
| AWS project, region `ap-southeast-2` (Sydney) | Done |
| Lambda `hello` with API Gateway link | Done |
| DynamoDB `guests` table, key `guestID` | Done |
| Lambda reads the table | Done |
| Room allotment, wishes, vehicles, re-planning, screen | Not done |
| Bedrock | Blocked ("Operation not allowed") |

## 3. One-time setup on your laptop (Windows)

### 3.1 Install

- Python (tick "Add to PATH")
- Git
- AWS CLI version 2, 2.32 or newer
- VS Code or any editor

Check them in a new terminal:

```bash
python --version
git --version
aws --version
```

### 3.2 Connect to AWS

```bash
aws login --region ap-southeast-2
aws configure set region ap-southeast-2
aws sts get-caller-identity
```

A browser opens for sign-in. The last command should print your account ID. If it says the session expired later, run `aws login` again.

### 3.3 Get the repo and Python packages

```bash
git clone <your-repo-url>
cd <your-repo-folder>
python -m venv .venv
.venv\Scripts\activate
pip install boto3 "botocore[crt]" pytest strands-agents
```

If PowerShell blocks the activate script, use Command Prompt.

### 3.4 Check that your code can reach the table

Save as `check_aws.py`:

```python
import boto3

table = boto3.resource("dynamodb").Table("guests")
print(table.scan()["Items"])
```

Run `python check_aws.py`. You should see your test guest.

### 3.5 Teammates

Invite them with **Manage team** in AWS. Each signs in with their own account and runs the same steps. Never share your password.

## 4. Folder layout

```
repo/
  backend/
    lambda_function.py
    rooms.py
  frontend/
  tests/
    test_rooms.py
  README.md
  .gitignore
```

`.gitignore`:

```
.venv/
__pycache__/
.pytest_cache/
.env
*.zip
```

## 5. Branches

| Branch | What goes in it | When you merge into it |
|---|---|---|
| `feature/...` | One piece of work | Commit freely |
| `test` | Finished pieces, tested together | When a feature works and its tests pass |
| `main` | Always working, what judges see | End of each day, after checking `test` |

### First time only

Make `.gitignore` before anything else.

```bash
git checkout -b main
git add .gitignore README.md
git commit -m "Set up repository"
git push -u origin main
git checkout -b test
git push -u origin test
```

If `main` already exists, use `git checkout main` for the first line. Skip `test` if you already made it.

### Every piece of work

```bash
git checkout test
git pull
git checkout -b feature/room-allotment

# write code, run it, run tests

git status
git add backend/rooms.py tests/test_rooms.py
git commit -m "Allot rooms by family without exceeding capacity"
git push -u origin feature/room-allotment
```

Read `git status` before every `git add`.

### Feature into test

On GitHub: **New pull request** → base `test`, compare `feature/...` → a teammate reads it → **Merge**. Then:

```bash
git checkout test
git pull
python -m pytest
```

### Test into main

Only when `test` works end to end: pull request with base `main`, compare `test` → **Merge**.

### Merge conflict

```bash
git checkout feature/your-branch
git pull origin test
```

Open the marked files, keep the right lines, remove the `<<<<`, `====` and `>>>>` markers, run tests, then commit and push.

## 6. Your first feature, step by step

### 6.1 Room function

Put the `allot_rooms` code from our chat in `backend/rooms.py`. Change both `guest["needs_room"]` to `guest.get("needs_room")`, so a guest without that field doesn't crash it.

### 6.2 Tests

`tests/test_rooms.py`:

```python
from backend.rooms import allot_rooms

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
```

Run `python -m pytest`. All three should pass. Commit and push.

### 6.3 Connect it to Lambda

`backend/lambda_function.py`:

```python
import json
import boto3
from rooms import allot_rooms

table = boto3.resource("dynamodb").Table("guests")

ROOMS = [
    {"number": "101", "capacity": 2},
    {"number": "102", "capacity": 3},
]


def lambda_handler(event, context):
    guests = table.scan()["Items"]
    plan = allot_rooms(guests, ROOMS)
    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(plan),
    }
```

In DynamoDB, add `needs_room` = `yes` (String) to guest `g1`.

### 6.4 Deploy from your laptop

In PowerShell, from the repo folder:

```powershell
cd backend
Compress-Archive -Path lambda_function.py,rooms.py -DestinationPath ..\function.zip -Force
cd ..
aws lambda update-function-code --function-name hello --zip-file fileb://function.zip
```

Refresh your API link. `g1` should be in room 101.

Deploying and pushing are separate: **Git saves your code, this command updates AWS.** Do both. There is one Lambda, so tell your team before deploying.

## 7. After every change

1. Run it on your laptop.
2. `python -m pytest`
3. Commit and push the feature branch.
4. Deploy and open the link.
5. If it fails, check the logs: Lambda → **Monitor** → **View CloudWatch logs**.

## 8. Timeline

| When | Build | Test | Push |
|---|---|---|---|
| Thu 7 PM | Room function (feature 1) | 3 tests pass | feature → `test` |
| Thu 10 PM | Lambda returns a room plan; simple screen (2) | Page shows rooms | `test` → `main` |
| Fri 1 PM | Database data, add and edit, pending list (3 to 5) | No room over capacity | feature → `test` |
| Fri 6 PM | Wishes (6) | A test per wish, plus missing details | feature → `test` |
| Fri 10 PM | Vehicles and events (7) | No car over seats or double-booked | `test` → `main` |
| Sat 2 PM | Lock, re-planning (8, 9) | Late train; car breakdown | feature → `test` |
| Sat 7 PM | Approve, message agent (10, 11) | 5 sample messages | feature → `test` |
| Sat 11 PM | Draft messages (12), then **feature freeze** | Full run start to finish | `test` → `main` |
| Sun 12 PM | Bug fixes, screen polish | Teammate tries it without help | `test` → `main` |
| Sun 5 PM | README, writeup, video | Video opens signed out | final `main` |
| Sun 8 PM | **Submit** | Check the repo is public | nothing new |

Feature numbers and what to cut are in `PROJECT_PLAN.md`.

## 9. Suggested roles

| Person | Owns |
|---|---|
| You | Backend and AWS |
| Teammate 2 | Screen |
| Teammate 3 | Fake data, tests, video, writeup |

With two people, the second takes both of the last two rows.

## 10. Bedrock is blocked

- Check the support case twice a day.
- Build re-planning with typed changes first. It doesn't need AI.
- If still blocked by Friday night, use Strands with a non-AWS model such as Gemini, and say so in the writeup.

## 11. Submission checklist

- [ ] Public repository with setup steps in the README
- [ ] Demo video under 3 minutes on YouTube (public or unlisted), showing AWS in use
- [ ] Short writeup: problem, build, where AWS fits
- [ ] AI tools listed
- [ ] Every member registered and student-verified
- [ ] Submitted on the Winter Hacks form
