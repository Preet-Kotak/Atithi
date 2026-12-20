// Browser checks with the real Lambda, isolated tables, and merged K3/K4 routes.
const {chromium} = require("playwright");
const {spawn} = require("node:child_process");
const {createInterface} = require("node:readline");
const {resolve} = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({channel:"chrome"});
  const server = spawn("python", ["-X","utf8",resolve(__dirname,"lambda_browser.py")],
    {stdio:["pipe","pipe","inherit"], windowsHide:true});
  const pending = [];
  createInterface({input:server.stdout}).on("line", line => pending.shift()(JSON.parse(line)));
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    page.setDefaultTimeout(4000);
    let legacy = true, stale = false, applied = 0;
    const errors = [];
    page.on("pageerror", err => errors.push(err.message));
    await page.route("https://**/*", async route => {
      const req = route.request(), path = new URL(req.url()).pathname;
      // Older deployments return the ordinary plan for unknown GET routes.
      const target = legacy && /\/(summary|proposals)$/.test(path) ? "/default/hello" : path;
      const apply = req.method() === "POST" && req.postDataJSON()?.action === "apply_sharing";
      if (apply) applied++;
      const response = new Promise(resolve => pending.push(resolve));
      server.stdin.write(JSON.stringify({path:target,stale:apply && stale,body:req.postData(),httpMethod:req.method()})+"\n");
      const {statusCode, body, headers} = await response;
      await route.fulfill({status:statusCode,body,headers});
    });
    const click = name => page.getByRole("button",{name,exact:true}).click();
    const f = key => page.locator('#record [name="'+key+'"]').last();
    const save = async () => {
      await page.click("#save-record");
      await page.waitForSelector("#record",{state:"hidden"});
    };
    const close = () => page.click("#dismiss");
    await page.goto(pathToFileURL(resolve(__dirname,"../frontend/dashboard.html")).href);
    await page.locator(".floor-label").first().waitFor();
    await page.locator("#rooms-grid .badge-lock").first().waitFor();
    await page.click("#capacity summary");
    await page.getByText(/free beds across/).waitFor();
    await page.click("#history summary");
    await page.getByText(/Proposal history unavailable/).waitFor();
    // Load the existing preference, stage an edit, then prove discard never writes.
    await page.click("#sharing > summary");
    const selectSolo = async id => {
      await page.selectOption("#solo",id);
      await page.waitForFunction(() => !document.querySelector("#solo").disabled);
    };
    await selectSolo("g45");
    assert.equal(await page.inputValue("#choice"),"same_gender");
    await page.selectOption("#choice","private");
    await page.click("#preferences button");
    await page.click("#preview");
    await page.waitForSelector("#sharing-review");
    assert.match(await page.innerText("#sharing-diff"),/Room/);
    await page.click("#discard");
    assert.equal(applied,0);
    await selectSolo("g45");
    assert.equal(await page.inputValue("#choice"),"same_gender");
    for (const [id,choice] of [["g45","private"],["g46","anyone"]]) {
      await selectSolo(id);
      await page.selectOption("#choice",choice);
      await page.click("#preferences button");
    }
    await page.click("#preview");
    stale = true;
    await page.click("#apply-sharing");
    await page.getByText(/plan changed.*preview again/i).waitFor();
    assert(await page.isHidden("#apply-sharing"));
    stale = false;
    await page.click("#preview");
    await page.locator("#apply-sharing").evaluate(b => {b.click();b.click();});
    await page.getByText(/Sharing preferences saved/).waitFor();
    assert.equal(applied,2);
    await page.reload();
    await page.click("#sharing > summary");
    for (const [id,choice] of [["g45","private"],["g46","anyone"]]) {
      await selectSolo(id);
      assert.equal(await page.inputValue("#choice"),choice);
      assert.equal(await page.inputValue("#gender"),"female");
    }
    const privateRoom = page.locator('[data-room]').filter({has:page.locator('[data-guest="g45"]')});
    assert.equal(await privateRoom.count(),1);
    assert.equal(await privateRoom.locator('[data-guest]').count(),1);
    await page.click("#directory summary");
    await page.fill("#search-guests","Neha Shah");
    await click("Edit Neha Shah");
    await f("relative").check();
    await f("checked_in").check();
    await f("locked").check();
    await save();
    await page.selectOption("#guest-filter","locked");
    await page.locator("#guest-results .badge-checkin").waitFor();
    await click("Edit Neha Shah");
    assert(await f("relative").isChecked());
    await f("locked").uncheck();
    await f("checked_in").uncheck();
    await save();
    await click("+ Add guest");
    await f("name").fill("Test Solo");
    await f("gender").selectOption("female");
    await f("sharing_preference").selectOption("same_gender");
    await save();
    await page.selectOption("#guest-filter","solo");
    await page.fill("#search-guests","Test Solo");
    await click("Edit Test Solo");
    assert.equal(await f("sharing_preference").inputValue(),"same_gender");
    await close();
    await click("+ Add room");
    await f("number").fill("101");
    await f("capacity").fill("3");
    await page.click("#save-record");
    await page.getByText(/cannot be overwritten/).waitFor();
    await f("number").fill("900");
    await f("nearby").fill("101, 102");
    await f("floor").fill("5");
    await save();
    await click("Edit room");
    await page.locator("#record select").first().selectOption("900");
    assert.equal(await f("nearby").inputValue(),"101, 102");
    await close();
    await click("+ Add vehicle");
    await f("name").fill("Van 4");
    await f("seats").fill("7");
    await save();
    await click("Edit vehicle");
    await page.locator("#record select").first().selectOption("Van 4");
    await f("driver_phone").fill("0000000000");
    await save();
    await click("Edit vehicle");
    await page.locator("#record select").first().selectOption("Van 4");
    assert.equal(await f("driver_phone").inputValue(),"0000000000");
    await close();
    await click("Manage events");
    await click("+ Add event");
    await f("name").fill("Reception");
    await f("start").fill("22:30");
    await f("place").fill("Hall");
    await f("travel_minutes").fill("25");
    await save();
    await page.locator("#trips-list summary").filter({hasText:"Reception"}).waitFor();
    legacy = false;
    await page.reload();
    await page.click("#capacity summary");
    await page.getByText(/Inventory ·/).waitFor();
    await page.click("#history summary");
    await page.getByText("No matching proposals.").waitFor();
    const capacity = await page.innerText("#capacity-data");
    assert.match(capacity,/Floor 5/);
    assert.match(capacity,/27 seats in service/);
    assert.match(capacity,/Van 4/);
    assert.match(capacity,/Reception/);
    await page.click("#problems summary");
    await page.locator("#problem-data h4").first().waitFor();
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    assert.deepEqual(errors,[]);
    console.log("Guest, inventory, event, capacity, problems and history tests passed.");
  } finally {
    server.kill();
    await browser.close();
  }
})();
