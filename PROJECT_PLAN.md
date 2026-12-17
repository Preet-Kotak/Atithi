# Wedding room and vehicle planner: what everyone should know

Read this once before writing code. Setup, Git steps and timeline are in `WORKING_GUIDE.md`.

## 1. The hackathon

- **Winter Hacks** (WeMakeDevs with AWS Builder Center), 17 to 20 December 2026, online.
- Theme: winter and the festive season. Our angle is wedding season.
- **Deadline:** Sunday midnight IST. We aim to submit by 8 PM.
- **We submit:** public repo, demo video under 3 minutes on YouTube (public or unlisted), short writeup (problem, build, where AWS fits).
- **AWS must be used and shown in the video.**
- **Judged on:** idea and impact, use of AWS, design and usability, execution, demo video.
- Judges only see what we submit. If a feature isn't in the video, it doesn't count.
- Old code isn't allowed, and the commit history must match the event dates.
- AI coding tools are allowed but must be listed in the writeup. Each of us must be able to explain the code.
- Every member registers on their own account and verifies student status on AWS Builder Center.
- The top 10 students can get an Amazon fast-track interview (2027 and 2028 batches). It isn't guaranteed.

## 2. The problem and our idea

At a wedding, one person juggles rooms, cars and event timings. One late train or a few extra guests upsets the whole plan.

Our app plans rooms and vehicles, and when something goes wrong it **re-plans while moving as few people as possible**. Re-planning is what makes us different. Room allotment alone looks like a spreadsheet, and other teams may build wedding apps too.

Earlier winners mostly helped one specific person in one painful moment, and the app did something about it. Our person is the coordinator at 11 PM with a late train.

## 3. Who uses it

One person: the wedding planner or family coordinator. Guests don't log in.

## 4. What the user gives

| About | Compulsory | Optional |
|---|---|---|
| Guest | name, needs room?, needs vehicle? | family, elder, wheelchair, wishes, arrival time and place |
| Room | number, capacity | floor, near lift, nearby rooms |
| Vehicle | name, seats | driver phone, available hours |
| Event (if vehicles are used) | name, place, start time | end time, travel time |

"Needs room" and "needs vehicle" are separate. Each is **yes, no or undecided**. Undecided goes to a pending list.

Trips: station to hotel, hotel to venue, venue to venue, drop back. Each is who, from, to, by what time.

## 5. Planning rules

**Must rules (never broken)**
- No room over capacity, no car over its seats.
- One car is never in two places at once.
- Different families don't share a room unless the planner allows it.
- Locked or checked-in guests are never moved.

**Wishes (we try, not guaranteed)**
- Next to or near the bride (needs the bride's room number)
- Lower floor, near the lift, near another family
- If we can't meet one, we say why.

**When wishes clash:** wheelchair users and elders first, then close relatives, then others. The planner can change this.

**Missing details never break the app**
- No wishes: give any suitable room, family together.
- Wish given but room details missing: skip it and show a warning.
- No travel time: assume 30 minutes and label it "assumed".

## 6. Re-planning

**Problems we handle:** guest late or early, group bigger or smaller, guest cancels or is added, car breaks down or driver unavailable, room can't be used, event time or place changes.

**Flow**
1. The planner enters the change, or pastes a message like "Train 3 hrs late, we are 6 not 4".
2. The agent turns it into changes. If unsure which guest, it asks.
3. Our code re-plans.
4. The app shows before and after.
5. The planner approves or rejects.
6. The app drafts messages. The planner sends them.

If no plan fits, say what is short (for example 2 seats at 6 PM) and suggest options.

**The AI only reads and writes messages. Our own code makes every decision.**

## 7. Tech and what is already set up

`Screen → API Gateway → Lambda → DynamoDB`, and later `Lambda → Strands agent → AI model`.

- Backend in Python. Screen hosted on Amplify.
- AWS region: **Sydney (`ap-southeast-2`)**. Everyone uses this one.
- Done: Lambda `hello`, its API link, DynamoDB table `guests`.
- **Bedrock is blocked** on our account ("Operation not allowed"). Check the support case. If still blocked by Friday night, use Strands with a non-AWS model such as Gemini and say so in the writeup.
- We're on the Free plan with $100 credits. Don't click Upgrade.

**Traps**
- The key is `guestID`, capital ID. It is case-sensitive.
- Lambda times out after 3 seconds by default. Raise it to 30 for AI calls.
- "Access denied" usually means Lambda lacks permission.
- DynamoDB in Python rejects `float`. Use whole numbers.
- The API link is public. **Made-up guests only.** No keys in Git.

## 8. Features, in the order we build them

| # | Feature | Done when | When |
|---|---|---|---|
| 1 | Basic room allotment | Fake guests land in the right rooms | Thu evening |
| 2 | Simple screen | We open a page and see the plan | Thu night |
| 3 | Data from the database: 20 guests, 8 rooms, 3 cars | Changing data changes the screen | Fri morning |
| 4 | Add and edit guests and rooms | No need to open the AWS console | Fri noon |
| 5 | Pending and unassigned list | Nobody silently disappears | Fri noon |
| 6 | Special wishes | Unmet wishes show a reason | Fri afternoon |
| 7 | Vehicles and event trips | No car over seats or double-booked | Fri night |
| 8 | Lock and check-in | Locked guests never move | Sat morning |
| 9 | Re-planning with before and after | Late train and broken car handled | Sat afternoon |
| 10 | Approve or reject | Nothing changes until approved | Sat afternoon |
| 11 | Message agent | "We are 6 now" becomes a change | Sat evening |
| 12 | Draft messages | Ready to paste into WhatsApp | Sat night |

**Must have:** 1, 2, 3, 6, 8, 9. **Should have:** 4, 5, 7, 10. **Nice to have:** 11, 12.

**Only if time is left:** Excel guest import, driver trip sheet, problems board, undo history, spare beds and seats view, Hindi or Gujarati messages.

**Not building:** guest logins, payments, live train tracking, other event types.

## 9. How we work

- `feature/...` → `test` → `main`. `main` always works.
- Small commits when something works. Run tests before pushing.
- Stuck on an AWS error for 45 minutes? Ask on the hackathon Discord.
- Tell the team before deploying, since we share one Lambda.
- Feature freeze Saturday 11 PM.

## 10. The demo video

- Ask someone who has managed wedding guests what went wrong. Open with that story.
- Show the first plan, then the 11 PM late train, then before and after, then approve.
- Show where AWS is used.
- Keep it under 3 minutes and check the link opens signed out.
