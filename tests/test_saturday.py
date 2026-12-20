import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from message_parser import parse_message
from trips import plan_trips


def test_message_patterns():
    config = {"arrival_time":"15:00","events":[{"name":"Sangeet"}]}
    def parse(text):
        return parse_message(text, config, [{"name":"Mira Patel","guestID":"g1","family":"Patel"}],
                             [{"name":"Car B"}], [{"number":"201"}])
    assert parse("train 3 hours late")["arrival_time"] == "18:00"
    assert len(parse("Patel family is now 6 not 4")["new_guests"]) == 2
    assert parse("Car B broke down")["vehicle_name"] == "Car B"
    assert parse("room 201 closed")["room_number"] == "201"
    assert parse("Sangeet at 21:00")["new_start"] == "21:00"
    assert parse("Mira Patel cancelled")["guest_ids"] == ["g1"]
    assert "error" in parse("someone cancelled")


def test_demo_journey():
    data=json.loads((ROOT/"demo/wedding.json").read_text(encoding="utf8"))
    result=plan_trips(data["guests"],data["vehicles"],data["arrival"],data["events"])
    rows=[row for group in result["trips"].values() for row in group]
    assert {r["leg"] for r in rows} == {"station_to_hotel","hotel_to_venue","venue_to_hotel","hotel_to_station"}
    free={}
    for row in rows:
        depart=(row["departure_day"],row["departure"])
        assert depart >= free.get(row["car"],(0,"00:00"))
        free[row["car"]]=(row["arrival_day"],row["arrival"])
    assert all(r["departure_day"] >= 1 for r in rows if r["leg"] == "hotel_to_station")
def test_lambda_replan_round_trip():
    import subprocess
    process = subprocess.Popen([sys.executable,"-X","utf8",str(ROOT/"tests/lambda_browser.py")],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf8")
    def call(path, method="GET", body=None):
        process.stdin.write(json.dumps(dict(path=path,httpMethod=method,body=json.dumps(body)))+"\n")
        process.stdin.flush()
        response=json.loads(process.stdout.readline())
        return response["statusCode"],json.loads(response["body"])
    try:
        events=[{"name":"First","start":"15:00"},{"name":"Second","start":"20:00"}]
        assert call("/config","PUT",{"events":json.dumps(events)})[0]==200
        for change in [dict(change_type="event_time_change",event_name="Second",new_start="21:00"),
                       dict(change_type="room_unavailable",room_number="304")]:
            status,proposal=call("/replan","POST",change)
            assert status==200 and proposal["can_approve"],proposal.get("conflicts")
            decision={key:proposal[key] for key in ("proposal_id","base_version")}
            assert call("/approve","POST",decision)[0]==200
            assert call("/approve","POST",decision)[0]==409
        config=call("/config")[1]["config"]
        assert [e["start"] for e in json.loads(config["events"])]==["15:00","21:00"]
        assert any(str(r["number"])=="304" and not r["available"] for r in call("/rooms")[1]["rooms"])
    finally:
        process.stdin.close()
        process.wait(timeout=5)

