// node tests/replan.cjs with Playwright, Chrome and Python. No live AWS calls.
const assert = require("node:assert/strict");
const {execFileSync} = require("node:child_process");
const {pathToFileURL} = require("node:url");
const {resolve} = require("node:path");
const {chromium} = require("playwright");
const root = resolve(__dirname, "..");
const fixture = require("../demo/wedding.json");

function propose(change) {
  const source = [
    "import json,sys",
    "sys.path.insert(0,'backend')",
    "from replan import propose_replan",
    "d=json.load(open('demo/wedding.json',encoding='utf8'))",
    "p=propose_replan(json.load(sys.stdin),d['guests'],d['rooms'],d['vehicles'],dict(arrival_time=d['arrival'],event_start=d['event']['start']))",
    "print(json.dumps({k:v for k,v in p.items() if not k.startswith('_')}))"
  ].join("\n");
  return JSON.parse(execFileSync("python",["-X","utf8","-c",source],{
    cwd:root, input:JSON.stringify(change),encoding:"utf8"
  }));
}

(async () => {
  const browser = await chromium.launch({channel:"chrome"});
  try {
    const page = await browser.newPage({viewport:{width:1200,height:850}});
    page.setDefaultTimeout(4000);
    const errors = [], requests = [];
    let fail = false, grouped = false;
    page.on("pageerror", err => errors.push(err.message));
    await page.route("https://**/*", route => {
      const req = route.request();
      const path = new URL(req.url()).pathname.split("/").pop();
      let json = {}, status = 200;
      if (req.method() === "POST") {
        assert.equal(path,"replan");
        const change = req.postDataJSON();
        requests.push(change);
        if (fail) {
          json = {error:"Try again"};
          status = 400;
        } else {
          json = propose(change);
          if (grouped) {
            for (const snapshot of [json.before,json.after])
              snapshot.trips = {Sangeet:snapshot.trips, Haldi:[{...snapshot.trips[0],car:"Haldi Van"}]};
          }
        }
      } else if (path === "hello") {
        json = {trips:{Haldi:[], Sangeet:[{riders:[],car:"Car A",leg:"hotel_to_venue",departure:"12:00",arrival:"12:30"}]}};
      } else if (path === "config") {
        json = {config:{events:JSON.stringify([fixture.event,{name:"Haldi",start:"14:30"}])}};
      } else if (path !== "hello") json = {[path]:fixture[path]};
      return route.fulfill({status,json,headers:{"Access-Control-Allow-Origin":"*"}});
    });
    await page.goto(pathToFileURL(resolve(root,"frontend/dashboard.html")).href);
    await page.selectOption("#trip-event","Sangeet");
    assert.equal(await page.locator("#trips-list details:visible").count(),1);
    await page.click("#open-replan");
    const field = name => page.locator('#rp-fields [name="'+name+'"]').first();
    const choose = value => page.selectOption("#rp-kind",value);
    async function preview(type) {
      await page.click("#rp-submit");
      await page.locator("#rp-review").waitFor();
      assert.equal(requests.at(-1).change_type,type);
      assert.equal(await page.locator(".rp-columns section").count(),2);
      assert.equal(await page.isDisabled("#rp-approve"), !!(await page.locator("#rp-result .blocked").count()));
    }
    const edit = () => page.click("#rp-edit");
    await field("arrival_time").fill("18:00");
    fail = true;
    await page.click("#rp-submit");
    await page.getByText("Try again").waitFor();
    fail = false;
    await preview("late_arrival");
    assert(await page.isHidden("#rp-trip-event"));
    assert.match(await page.innerText("#rp-result"),/No event-specific comparison/);
    assert.equal(requests.at(-1).arrival_time,"18:00");
    assert(await page.locator(".proposed .ride").count());
    await edit();
    await choose("extra_guests");
    await field("name").fill("Diya Shah");
    await field("family").fill("Shah");
    await field("needs_room").selectOption("yes");
    await page.click("#rp-fields > button");
    await page.locator('#rp-fields [name="name"]').last().fill("Raj");
    await preview("extra_guests");
    assert.equal(requests.at(-1).new_guests.length,2);
    assert.match(await page.innerText("#rp-result"),/Diya Shah/);
    await edit();
    await choose("cancelled_guest");
    await field("guest_ids").selectOption("g1");
    await preview("cancelled_guest");
    assert.deepEqual(requests.at(-1).guest_ids,["g1"]);
    await edit();
    grouped = true;
    await choose("vehicle_breakdown");
    await field("vehicle_name").selectOption("Car B");
    await preview("vehicle_breakdown");
    assert.equal(await page.inputValue("#rp-trip-event"),"Sangeet");
    assert.match(await page.textContent(".rp-columns"),/Sangeet/);
    const blocked = await page.isDisabled("#rp-approve");
    await page.selectOption("#rp-trip-event","Haldi");
    for (const side of [".current",".proposed"]) {
      assert.match(await page.textContent(side),/Haldi Van/);
      assert.doesNotMatch(await page.textContent(side),/Sangeet/);
    }
    assert.equal(await page.isDisabled("#rp-approve"),blocked);
    await page.selectOption("#rp-trip-event","");
    assert.match(await page.textContent(".rp-columns"),/Sangeet/);
    await edit();
    grouped = false;
    await page.setViewportSize({width:375,height:812});
    await choose("room_unavailable");
    await field("room_number").selectOption("102");
    await preview("room_unavailable");
    assert.match(await page.innerText(".blocked"),/locked|protected/i);
    assert(await page.locator("#replan").evaluate(el=>el.scrollWidth <= el.clientWidth));
    await edit();
    await choose("event_time_change");
    await field("event_name").selectOption("Haldi");
    await field("new_start").fill("16:00");
    await preview("event_time_change");
    assert.match(await page.innerText(".blocked"),/Haldi/);
    await page.click("#rp-close");
    assert.equal(requests.length,7);
    assert.deepEqual(errors,[]);
    console.log("All six previews passed with Python replanner, mobile layout and API error recovery.");
  } finally { await browser.close(); }
})();
