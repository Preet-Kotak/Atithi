# Atithi Demo Video Script
**Target duration:** 2:30 - 2:45  
**Actual data:** 52 guests, 15 rooms, 4 vehicles, 3 events

---

## Slide Deck Prompts

**Use these exact prompts in an AI image/slide generator or PowerPoint:**

### Slide 1: Title (0:00-0:15)
```
Create a clean title slide with:
- Title: "Atithi" in large serif font (Georgia)
- Subtitle: "Wedding Room & Vehicle Planner"
- Text at bottom: "Winter Hacks 2026"
- Background: Warm Ivory (#f7f4eb)
- Title color: Deep Pine Green (#203f35)
- Accent: Antique Gold (#bc9959) underline or decorative element
- Optional: Subtle botanical pattern or key icon
- Simple, elegant, minimal design
```

### Slide 2: The Problem (0:15-0:30)
```
Create a problem statement slide with:
- Title: "The Problem" in Forest Ink (#233c34)
- Icon: stressed coordinator or clock showing 11 PM
- 3 bullet points in Deep Pine (#203f35):
  • "11 PM at a wedding"
  • "Train 3 hours late, family grows 4→6"
  • "Coordinator has a spreadsheet"
- Background: Warm Ivory (#f7f4eb)
- Warning accent: Terracotta (#913b19) or Error Red (#c0392b)
- Use stress/urgency visual (clock, alert icon)
```

### Slide 3: Before State (0:30-0:55)
```
Create a "before" state visualization with:
- Title: "Before the Change" in Deep Pine (#203f35)
- Background: Warm Ivory (#f7f4eb)
- Split into two columns with Linen Beige (#d8d6c7) divider:
  LEFT: "Shah Family (4 people)"
  - Room 102 (capacity 4)
  - Arriving 11:00
  RIGHT: "Patel Family (3 people)"  
  - Room 201 (capacity 6)
  - Arriving 11:00
- Simple icons for people, rooms, cars
- Color: Success Green (#276044) checkmarks or borders (everything is OK)
- Card background: Off-white (#fffef9)
```

### Slide 4: AWS Architecture (1:50-2:20)
```
Create a simple AWS architecture diagram with:
- Background: Warm Ivory (#f7f4eb)
- Left: Browser icon labeled "Coordinator" in Forest Ink (#233c34)
- Center (vertical stack with arrows):
  • API Gateway (AWS orange #FF9900)
  • Lambda (AWS orange #FF9900)
  • DynamoDB (AWS blue #527FFF)
- Right: 5 table icons in Deep Pine (#203f35) labeled:
  guests, rooms, vehicles, config, proposals
- Arrows: Antique Gold (#bc9959) or Linen Beige (#d8d6c7)
- Text: "ap-southeast-2 region" in small font
- Clean, professional diagram style
```

### Slide 5: Try It (2:20-2:35)
```
Create a call-to-action slide with:
- Background: Deep Pine Green (#203f35) or gradient from Pine to Forest Ink
- Large text: "atithi.amplify.app" in white or Warm Ivory (#f7f4eb)
- QR code (black/white) linking to: https://atithi.amplify.app/
- GitHub icon with: "github.com/Preet-Kotak/Atithi" in Antique Gold (#bc9959)
- Optional: Botanical sprig pattern in background (subtle)
- Clean, modern, invitation-style design
```

---

## Video Script (2:30-2:45)

### Section 1: THE PROBLEM (0:00-0:30, 30 seconds)
**Show:** Slide 1 (title) → Slide 2 (problem)

**Say:**
> "It's 11 PM at a wedding. The Shah family's train is 3 hours late. They're now 6 people instead of 4. Their room holds 4. The coordinator has a spreadsheet and no way to know who to move without breaking other arrangements. Locked guests cannot be moved. Elders need the lower floor. The bride's family should stay close."

**Timing:** 25-30 seconds

---

### Section 2: THE SOLUTION IN ACTION (0:30-1:50, 80 seconds)
**Show:** Screen recording of https://atithi.amplify.app/

**Step 1: Show the initial plan (0:30-0:55)**
- Navigate to the live app
- Briefly show:
  - 52 guests loaded
  - 15 rooms with assignments
  - 3 events: Haldi 15:00, Sangeet 20:30, Station drop 11:00+1
  - Shah family: 4 people in room 102
  - Patel family: 3 people in room 201 (capacity 6)

**Say:**
> "Here's our live wedding plan. 52 guests, 15 rooms, 3 events across two days. Shah family has 4 people in room 102 which fits 4. Patel family has 3 people in room 201 which fits 6. Everyone arrives at 11 AM."

**Timing:** 20-25 seconds

**Step 2: Create the change (0:55-1:25)**
- Click "Replan" button
- Select "Late Arrival"
- Enter: "Shah family arriving 18:00"
- Click "Extra Guests"  
- Add 2 guests: Priya Shah, Raj Shah (family: Shah)
- Click "Propose Changes"

**Say:**
> "The coordinator clicks Replan. Shah family is late, arriving at 6 PM instead of 11 AM. They're adding 2 more people. We propose the change."

**Timing:** 25-30 seconds

**Step 3: Show before/after (1:25-1:50)**
- Show the proposal screen with:
  - Before: Shah at 11:00, Patel at 11:00
  - After: Shah at 18:00 (trips shifted), Patel at 11:00 (unchanged)
  - Room status: Shah needs 6 beds, has 4. Patel has space for 3.
- Click "Approve"

**Say:**
> "Here's the before and after. Shah family trips shift to 6 PM. Patel family stays at 11 AM—only the late family is affected. The app shows Shah needs 6 beds but room 102 holds 4. Patel's room 201 has space for 3 more. The coordinator approves, and manually moves 2 people to Patel's room."

**Timing:** 20-25 seconds

---

### Section 3: AWS ARCHITECTURE (1:50-2:20, 30 seconds)
**Show:** Slide 4 (architecture) + Quick tab switches to AWS Console

**Say:**
> "The coordinator's browser calls API Gateway, which triggers our Lambda function. Our Python code—rooms, trips, replanning—runs in Lambda. Five DynamoDB tables store guests, rooms, vehicles, config, and proposals. Everything runs in the ap-southeast-2 region. The planning logic is deterministic Python. No black-box AI makes the decisions."

**Optional:** Flash to AWS Console showing Lambda function and DynamoDB tables (2-3 seconds each)

**Timing:** 25-30 seconds

---

### Section 4: TRY IT (2:20-2:35, 15 seconds)
**Show:** Slide 5 (call to action)

**Say:**
> "Try it at atithi dot amplify dot app. The repo is on GitHub at Preet dash Kotak slash Atithi. Built for Winter Hacks 2026."

**Timing:** 10-15 seconds

---

## Recording Checklist

- [ ] Load 52 guests into DynamoDB: `python scripts/load_demo_50_guests.py`
- [ ] Open https://atithi.amplify.app/ in browser
- [ ] Clear browser console (F12 → Console → Clear)
- [ ] Zoom browser to 100% or 110% for readability
- [ ] Screen recording software ready (OBS, QuickTime, Windows Game Bar)
- [ ] Microphone tested
- [ ] Script printed or on second monitor
- [ ] Practice run once (don't record yet)
- [ ] Record 2-3 takes, pick the best
- [ ] Upload to YouTube as "Unlisted"
- [ ] Test link in incognito window

---

## Timing Breakdown

| Section | Time | Cumulative |
|---|---|---|
| Problem | 30s | 0:30 |
| Solution (Initial Plan) | 25s | 0:55 |
| Solution (Create Change) | 30s | 1:25 |
| Solution (Before/After) | 25s | 1:50 |
| AWS Architecture | 30s | 2:20 |
| Try It | 15s | 2:35 |
| **TOTAL** | **155s** | **2:35** |

**Buffer:** 10 seconds (you have until 2:45)

---

## Key Numbers to Mention
- 52 guests
- 15 rooms  
- 4 vehicles
- 3 events
- 2 families (Shah, Patel)
- Room 102: capacity 4, Shah has 4→6
- Room 201: capacity 6, Patel has 3 (space for 3 more)
- 11:00 → 18:00 (late arrival time)

---

## What NOT to Show
- ❌ Your AWS account ID
- ❌ API keys or credentials
- ❌ Support case or Bedrock access denial
- ❌ Any broken features
- ❌ Localhost (always use live link)

---

## Fallback Plan
If live link is down during recording:
1. Record from localhost with API pointing to Lambda
2. Add text overlay: "Recorded locally, deployed at atithi.amplify.app"
3. Show one quick curl command proving API is live

---

## After Recording
1. Upload to YouTube (Unlisted)
2. Title: "Atithi - Wedding Planner (Winter Hacks 2026)"
3. Description: 
   ```
   Wedding room and vehicle planner built for Winter Hacks 2026.
   
   Live app: https://atithi.amplify.app/
   GitHub: https://github.com/Preet-Kotak/Atithi
   
   Built with AWS Lambda, API Gateway, DynamoDB, and Amplify.
   Team: Preet Kotak, Sai, Krish
   ```
4. Test link in incognito window
5. Copy YouTube URL to README.md
