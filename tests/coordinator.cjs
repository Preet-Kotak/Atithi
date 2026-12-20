// Run with Node and Playwright installed. All network requests are intercepted.
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {resolve} = require("node:path");
const {chromium} = require("playwright");

(async () => {
  const browser = await chromium.launch({channel:"chrome"});
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    page.setDefaultTimeout(3500);
    const errors = [], writes = [];
    page.on("pageerror", err => errors.push(err.message));
    const lists = {
      guests: [{guestID:"g1", name:"Guest <1>", locked:true}, {guestID:"g2", name:"Ravi", checked_in:true},
        {guestID:"g3", name:"Neha", needs_room:"yes", needs_vehicle:"no", wishes:["lift"]}],
      rooms: [{number:"101", capacity:4, floor:1}],
      vehicles: [{name:"Car B", seats:4, available_from:"17:00"}]
    };
    let loads = 0, reject = false, offline = false;
    await page.route("https://**/*", route => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      const method = request.method();
      if (offline && method === "PUT") return route.abort();
      let status = 200, json = {};
      if (path === "/default/hello") {
        loads++;
        json = {rooms:{101:{capacity:4,guests:lists.guests}},warnings:["Check time"],
          trips:[{car:"Car B",riders:["Neha"],departure:"12:00",arrival:"12:30"}],
          insights:{fleet_sufficient:true, rounds_needed:1}, independent:[]};
      } else if (method === "GET") {
        json = lists[path.split("/").pop()];
      } else {
        writes.push([method,path,request.postDataJSON()]);
        if (reject) {status = 400; json = {error:"Guest is now locked"};}
      }
      return route.fulfill({status,json,headers:{"Access-Control-Allow-Origin":"*"}});
    });
    await page.goto(pathToFileURL(resolve(__dirname,"../frontend/dashboard.html")).href);
    const click = name => page.getByRole("button",{name,exact:true}).first().click();
    const field = name => page.locator('#record [name="'+name+'"]');
    async function save(method,path) {
      const before = loads;
      await page.click("#save-record");
      await page.waitForSelector("#record",{state:"hidden"});
      assert.equal(loads,before+1);
      assert.deepEqual(writes.at(-1).slice(0,2),[method,"/default/"+path]);
      assert.equal(await page.locator(".insight-stat").count(),5);
      assert.equal(await page.locator(".trip-card").count(),1);
      assert.equal(await page.locator("#warnings-list li").count(),1);
      return writes.at(-1)[2];
    }
    await click("Edit guest");
    const choose = page.locator("#record-fields select").first();
    await choose.waitFor();
    assert(await page.isHidden("#remove"));
    await choose.selectOption("g2");
    assert(await page.isHidden("#remove"));
    await choose.selectOption("g3");
    await field("family").fill("Shah");
    await field("elder").check();
    await field("needs_vehicle").selectOption("undecided");
    await page.check('#record [value="lower"]');
    assert.deepEqual((await save("PUT","guests/g3")).wishes,["lift","lower"]);
    await click("+ Add guest");
    await field("name").fill("New Guest");
    assert.equal((await save("POST","guests")).needs_room,"undecided");
    await click("Edit room");
    await field("capacity").fill("0");
    await page.click("#save-record");
    assert.equal(writes.length,2);
    await field("capacity").fill("6");
    offline = true;
    await page.click("#save-record");
    await page.getByText(/API Gateway CORS/).waitFor();
    assert.equal(writes.length,2);
    offline = false;
    assert.equal((await save("PUT","rooms/101")).capacity,6);
    await click("Edit vehicle");
    await field("available").uncheck();
    assert.equal((await save("PUT","vehicles/Car%20B")).available,false);
    await click("Edit guest");
    await choose.selectOption("g3");
    reject = true;
    page.once("dialog", d => d.accept());
    await click("Delete guest");
    await page.getByText("Guest is now locked").waitFor();
    assert.equal(loads,5);
    assert.deepEqual(errors,[]);
    console.log("Coordinator forms, refresh, validation and deletion protections passed");
  } finally { await browser.close(); }
})();
