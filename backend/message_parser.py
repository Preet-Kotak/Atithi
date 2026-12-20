"""Translate a coordinator message into editable proposals without writing records."""
import json
import os
import re
from datetime import datetime, timedelta


def parse_message(message, config, guests, vehicles, rooms):
    result = _parse(message, config, guests, vehicles, rooms)
    model_id = os.getenv("ATITHI_BEDROCK_MODEL")
    if "error" not in result or not model_id or not isinstance(message, str) or len(message) > 2000:
        return result
    try:
        from strands import Agent
        from strands.models import BedrockModel
        agent = Agent(model=BedrockModel(model_id=model_id), tools=[], callback_handler=None,
                      system_prompt="Rewrite this wedding logistics message in plain English. Preserve every name, time and number. Never invent missing details. Return only the rewritten message.")
        return _parse(str(agent(message)), config, guests, vehicles, rooms)
    except (ImportError, RuntimeError, OSError):
        return result
    except Exception as exc:
        print("Message interpretation unavailable:", type(exc).__name__)
        return result


def _parse(message, config, guests, vehicles, rooms):
    if not isinstance(message, str) or not message.strip() or len(message) > 2000:
        return {"error": "Enter a message of up to 2000 characters."}
    text = message.lower().strip()
    changes = []
    time = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    clock = f"{int(time[1]):02}:{time[2]}" if time else None
    delay = re.search(r"\b(\d{1,2})\s*(?:hours?|hrs?)\s*late", text)
    if delay or ("arriving" in text and clock):
        if not clock:
            start = datetime.strptime(config.get("arrival_time", "15:00"), "%H:%M")
            clock = (start + timedelta(hours=int(delay[1]))).strftime("%H:%M")
        changes.append(dict(change_type="late_arrival", arrival_time=clock))
    extra = re.search(r"\b(\d+) extra guests?", text)
    growth = re.search(r"\b(?:now|are)\s+(\d+)\s+not\s+(\d+)", text)
    if extra or growth:
        count = int(extra[1]) if extra else int(growth[1]) - int(growth[2])
        if not 1 <= count <= 50:
            return {"error": "Specify between 1 and 50 additional guests."}
        family = next((g["family"] for g in guests if g.get("family") and g["family"].lower()+" family" in text), "")
        changes.append(dict(change_type="extra_guests", new_guests=[dict(name="",family=family) for _ in range(count)]))
    for records, key, pattern, kind, field in [
        (vehicles,"name",r"broke down|unavailable","vehicle_breakdown","vehicle_name"),
        (rooms,"number",r"room .*?(?:closed|unavailable)","room_unavailable","room_number"),
        (guests,"name",r"cancelled|not coming","cancelled_guest","guest_ids")]:
        if re.search(pattern,text):
            matches = [r for r in records if re.search(r"\b"+re.escape(str(r[key]).lower())+r"\b",text)]
            if len(matches)==1:
                r=matches[0]
                changes.append({"change_type":kind,field:[r["guestID"]] if field=="guest_ids" else r[key]})
    if clock and not changes:
        events=config.get("events",[]) or []
        if isinstance(events,str):
            events=json.loads(events)
        matches=[e for e in events if e["name"].lower() in text]
        if not matches and len(events)==1 and "event" in text:
            matches=events
        if len(matches)==1:
            changes.append(dict(change_type="event_time_change",event_name=matches[0]["name"],new_start=clock))
    if not changes:
        return {"error":"Specify the full guest, room, vehicle, or event name and what changed."}
    return changes[0] if len(changes)==1 else {"changes":changes}
