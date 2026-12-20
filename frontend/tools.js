// The saved plan contains assignments. Join guest and room metadata by ID.
(() => {
  const $ = id => document.getElementById(id);
  const el = (tag,text,cls) => {
    const item = document.createElement(tag);
    item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  function list(raw,key) {
    const rows = Array.isArray(raw) ? raw : raw?.[key] ?? raw?.items ?? raw?.Items;
    return Array.isArray(rows) ? rows : null;
  }
  let plan, guests, rooms, summary, vehicles, history, revision = 0, historyRevision = 0;
  const assignment = new Map();
  const flags = {locked:["Locked","lock"],checked_in:["Checked in","checkin"],
    elder:["Elder","elder"],wheelchair:["Wheelchair","wc"]};

  function badges(parent,guest) {
    for (const [key,[label,style]] of Object.entries(flags)) {
      const value = guest?.[key];
      // Only show badge if value is truthy and not "no"
      if (value && value !== "no" && value !== false) {
        parent.append(el("span",label,"badge badge-"+style));
      }
    }
  }

  function decorate() {
    const grid = $("rooms-grid");
    const metadata = new Map(rooms?.map(r => [String(r.number),r]));
    const people = new Map(guests?.map(g => [g.guestID,g]));
    const floors = new Map();
    grid.querySelectorAll(".floor-label,.badge").forEach(n=>n.remove());
    for (const card of grid.querySelectorAll("[data-room]")) {
      const r = metadata.get(card.dataset.room);
      if (r?.near_lift) card.querySelector("h2").append(el("span","Near lift","badge badge-checkin"));
      for (const row of card.querySelectorAll("[data-guest]")) {
        // Read guest metadata from dataset (set by dashboard.html)
        const guestData = {
          locked: row.dataset.locked,
          checked_in: row.dataset.checkedIn,
          elder: row.dataset.elder,
          wheelchair: row.dataset.wheelchair,
        };
        badges(row, guestData);
      }
      const floor = String(r?.floor ?? "?");
      if (!floors.has(floor)) floors.set(floor,[]);
      floors.get(floor).push(card);
    }
    if (rooms) for (const floor of [...floors.keys()].sort((a,b)=>a.localeCompare(b,"en",{numeric:true})))
      grid.append(el("h3",floor==="?"?"Floor unknown":"Floor "+floor,"floor-label"), ...floors.get(floor));
  }

  function directory() {
    const box = $("guest-results");
    if (!guests) {box.textContent = "Guest list unavailable. Refresh to retry."; return;}
    const term = $("search-guests").value.trim().toLowerCase();
    const filter = $("guest-filter").value;
    const matches = guests.filter(g => {
      const room = assignment.get(g.guestID);
      if (![g.name,g.family,g.guestID,room].join(" ").toLowerCase().includes(term)) return false;
      if (filter === "pending") return [g.needs_room,g.needs_vehicle].includes("undecided");
      if (filter === "unassigned") return g.needs_room === "yes" && !room;
      if (filter === "solo") return !g.family?.trim();
      return !filter || g[filter];
    });
    box.replaceChildren(el("p",matches.length+" of "+guests.length+" guests"));
    for (const g of matches) {
      const room = assignment.get(g.guestID);
      const row = el("div","","tool-row");
      const edit = el("button","Edit");
      edit.setAttribute("aria-label","Edit "+g.name);
      edit.onclick = () => document.dispatchEvent(new CustomEvent("edit-guest",{detail:g.guestID}));
      row.append(el("strong",g.name+" ("+g.guestID+")"),g.family || "Independent",
        room ? "Room "+room : g.needs_room === "yes" ? "Unassigned" : "Room: "+g.needs_room);
      badges(row,g);
      row.append(edit);
      box.append(row);
    }
  }

  function tripRows() {
    const groups = tripEvents.groups(plan);
    const fleet = new Map((vehicles || []).map(v => [v.name,v]));
    return [...groups].flatMap(([event,trips]) => trips.map(t => {
      const seats = fleet.get(t.car)?.seats;
      const free = seats == null ? null : seats - t.riders.length;
      const leg = tripEvents.label(t.leg);
      return {free, late:t.misses_ceremony, text:[event,t.departure,t.car,leg,
        free == null ? "Seats unknown" : free < 0 ? -free+" over capacity" : free+" seats free"]
        .filter(Boolean).join(" · ")};
    }));
  }

  function problems() {
    const box = $("problem-data");
    box.replaceChildren();
    let count = 0;
    function section(title,items) {
      if (!items.length) return;
      count += items.length;
      box.append(el("h4",title+" ("+items.length+")"));
      for (const item of items) box.append(el("p",item));
    }
    const labels = rows => (rows || []).map(g => g.name || g.id || g);
    section("Conflicts",plan.conflicts || []);
    section("No room",labels(plan.unassigned));
    section("Undecided rooms",labels(plan.pending));
    section("Undecided rides",labels(plan.vehicle_pending));
    section("Warnings and unmet wishes",plan.warnings || []);
    const trips = tripRows();
    section("Late trips",trips.filter(t=>t.late).map(t=>t.text));
    section("Full or overloaded trips",trips.filter(t=>t.free !== null && t.free <= 0).map(t=>t.text));
    if (!count) box.append(el("p","No issues reported."));
    $("problems").querySelector("summary").textContent = "Problems ("+count+")";
  }

  function capacity() {
    const box = $("capacity-data");
    box.replaceChildren();
    const stats = summary?.rooms;
    if (stats) box.append(el("p","Inventory · "+stats.total_assigned+" assigned / "+
      stats.total_capacity+" beds · "+stats.empty_beds+" empty including unavailable rooms"));
    if (rooms) {
      const available = rooms.filter(r=>r.available !== false);
      const totals = new Map(), spare = [];
      let beds = 0, free = 0;
      for (const r of available) {
        const group = plan.rooms?.[r.number];
        const used = (group?.guests || group || []).length;
        const left = Math.max(0,r.capacity-used);
        const floor = r.floor ?? "?";
        const total = totals.get(floor) || {beds:0, free:0};
        total.beds += r.capacity; total.free += left;
        totals.set(floor,total);
        beds += r.capacity; free += left;
        if (left) spare.push(r.number+" ("+left+")");
      }
      box.append(el("h4",free+" free beds across "+beds+" available beds"));
      for (const [floor,total] of totals) box.append(el("p","Floor "+floor+" · "+total.free+" free / "+total.beds));
      box.append(el("p","Rooms with space · "+(spare.join(", ") || "None")),
        el("small","Sharing rules still apply to empty beds."));
    } else if (stats) {
      for (const [floor,v] of Object.entries(stats.by_floor))
        box.append(el("p","Floor "+floor+" · "+v.empty+" empty / "+v.capacity));
      box.append(el("p","Rooms with space · "+stats.rooms_with_space.join(", ")));
    } else box.append(el("p","Bed inventory unavailable."));
    if (!vehicles) {box.append(el("p","Vehicle inventory unavailable."));return;}
    const seats = vehicles.filter(v=>v.available!==false).reduce((sum,v)=>sum+v.seats,0);
    box.append(el("h4",seats+" seats in service"));
    for (const car of vehicles)
      box.append(el("p",car.name+" · "+car.seats+" seats · "+
        (car.available===false?"Unavailable":"From "+(car.available_from || "00:00"))));
    box.append(el("h4","Seats by scheduled trip"));
    for (const trip of tripRows()) box.append(el("p",trip.text));
  }

  function renderHistory() {
    const box = $("history-data");
    const status = $("history-filter").value;
    if (!history) return;
    box.replaceChildren();
    for (const entry of history) {
      if (status && entry.status !== status) continue;
      const item = el("details","");
      const heading = el("summary",entry.summary || entry.change_type);
      heading.prepend(el("span",entry.status+" ","badge badge-lock"));
      item.append(heading);
      for (const key of ["created_at","approved_at","rejected_at"]) {
        if (!entry[key]) continue;
        const date = new Date(entry[key]);
        const time = Number.isNaN(date.valueOf()) ? entry[key] :
          date.toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})+" IST";
        item.append(el("p",key.replace("_"," ")+" · "+time));
      }
      item.append(el("small",entry.proposal_id));
      box.append(item);
    }
    if (!box.childElementCount) box.textContent = "No matching proposals.";
  }

  async function loadHistory() {
    const seq = ++historyRevision;
    history = null;
    const box = $("history-data");
    box.textContent = "Loading history…";
    try {
      const raw = await coordinatorRequest("proposals");
      if (seq !== historyRevision) return;
      if (!Array.isArray(raw.proposals)) throw Error();
      history = raw.proposals;
      renderHistory();
    } catch {
      if (seq === historyRevision) box.textContent = "Proposal history unavailable. Check the /proposals endpoint.";
    }
  }

  async function refresh(saved) {
    const seq = ++revision;
    plan = saved;
    assignment.clear();
    for (const [number,r] of Object.entries(plan.rooms || {}))
      for (const g of r.guests || r) assignment.set(g.id || g.guestID || g,number);
    if ($("history").open) loadHistory();
    guests = rooms = vehicles = null;
    for (const id of ["guest-results","capacity-data","problem-data"]) $(id).textContent = "Loading…";
    const get = key => coordinatorRequest(key).catch(()=>null);
    const [g,r,v,s] = await Promise.all(["guests","rooms","vehicles","summary"].map(get));
    if (seq !== revision) return;
    guests = list(g,"guests");
    rooms = list(r,"rooms");
    summary = s?.rooms?.by_floor && s.vehicles ? s : null;
    vehicles = summary?.vehicles?.cars || list(v,"vehicles");
    decorate();
    directory();
    capacity();
    problems();
  }

  $("history").ontoggle = () => { if ($("history").open) loadHistory(); };
  $("reload-history").onclick = loadHistory;
  $("history-filter").onchange = renderHistory;
  $("search-guests").oninput = directory;
  $("guest-filter").onchange = directory;
  window.weddingTools = {refresh, decorate, roomOf:id=>assignment.get(id)};
  if (window.visibleWedding) refresh(window.visibleWedding);
})();
