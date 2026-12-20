// Run with node tests/decisions.cjs. Intercept all API requests before opening the page.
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
    page.setDefaultTimeout(4500);
    const errors = [], writes = [];
    page.on("pageerror", err => errors.push(err.message));
    let fail = false, stale = false, reloads = 0;
    await page.addInitScript(() => Object.defineProperty(navigator,"clipboard",{
      value:{writeText: async text => { window.copied = text; }}
    }));
    await page.route("https://**/*", async route => {
      const req = route.request(), path = new URL(req.url()).pathname;
      if (path.endsWith("/hello")) reloads++;
      if (path.endsWith("/approve") || path.endsWith("/reject")) {
        writes.push(req.postDataJSON());
        if (fail) return route.fulfill({status:500,json:{error:"Save unavailable"},
          headers:{"Access-Control-Allow-Origin":"*"}});
      }
      const response = new Promise(resolve => pending.push(resolve));
      server.stdin.write(JSON.stringify({path,body:req.postData(),httpMethod:req.method(),
        stale:stale && path.endsWith("/approve")})+"\n");
      const {statusCode, body, headers} = await response;
      await route.fulfill({status:statusCode,body,headers});
    });
    await page.goto(pathToFileURL(resolve(__dirname,"../frontend/dashboard.html")).href);
    const preview = async time => {
      await page.click("#open-replan");
      await page.fill('[name="arrival_time"]',time);
      await page.click("#rp-submit");
      await page.waitForSelector("#rp-review");
      assert.equal(await page.isEnabled("#rp-approve"),time !== "14:15");
    };
    const closed = () => page.waitForSelector("#replan",{state:"hidden"});
    await page.click("#history > summary");
    const entries = page.locator("#history-data details");
    await page.getByText("No matching proposals.").waitFor();
    await preview("14:15");
    await page.click("#rp-reject");
    await closed();
    assert.deepEqual(Object.keys(writes[0]),["proposal_id"]);
    assert(await page.isHidden("#drafts"));
    assert.equal(reloads,2);
    await entries.filter({hasText:"rejected"}).first().waitFor();
    assert.match(await entries.first().textContent(),/Arrival moved to 14:15/);
    await preview("13:15");
    fail = true;
    await page.click("#rp-approve");
    await page.getByText("Save unavailable").waitFor();
    assert.equal(reloads,2);
    assert(await page.isHidden("#drafts"));
    fail = false;
    await page.locator("#rp-approve").evaluate(b => { b.click(); b.click(); });
    await closed();
    assert.equal(writes.length,3);
    assert.equal(writes[2].base_version,1);
    assert.equal(reloads,3);
    await page.waitForSelector("#drafts");
    await entries.filter({hasText:"approved"}).first().waitFor();
    assert.equal(await entries.count(),2);
    await page.selectOption("#history-filter","approved");
    assert.equal(await entries.count(),1);
    assert.match(await entries.first().textContent(),/Arrival moved to 13:15/);
    await entries.first().locator("summary").click();
    assert.match(await entries.first().innerText(),/IST/);
    await page.selectOption("#history-filter","rejected");
    assert.equal(await entries.count(),1);
    await page.selectOption("#history-filter","pending");
    await page.getByText("No matching proposals.").waitFor();
    const family = page.locator("#drafts article").filter({hasText:"Shah family"}).first();
    assert.match(await family.innerText(),/Room 101/);
    assert.doesNotMatch(await family.innerText(),/Asha Mehta/);
    await family.locator("button").click();
    assert.equal(await page.evaluate(()=>window.copied),await family.locator("p").innerText());
    await page.locator("#drafts summary").first().click();
    const car = page.locator("#drafts details").first().locator("article").first();
    assert.match(await car.innerText(),/13:15 IST/);
    assert.doesNotMatch(await car.innerText(),/Room 101/);
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    await preview("13:30");
    stale = true;
    await page.click("#rp-approve");
    await closed();
    assert.equal(reloads,4);
    await entries.filter({hasText:"pending"}).first().waitFor();
    assert.equal(await entries.count(),1);
    assert(await page.isHidden("#drafts"));
    assert.match(await page.innerText("#notice"),/Plan changed/);
    assert.deepEqual(errors,[]);
    console.log("Lambda decision flows, stale versions, retries, duplicate clicks and copy checks passed.");
  } finally {
    server.kill();
    await browser.close();
  }
})();
