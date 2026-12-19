(() => {
  const $ = id => document.getElementById("rp-" + id);
  const dialog = document.getElementById("replan");
  const form = $("form"), fields = $("fields"), kind = $("kind");
  const needOptions = ["undecided", "yes", "no"].map(v => [v, v]);
  let request, events = [];
  const names = new Map();

  function node(tag, text, cls) {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }

  function field(parent, label, key, type, required = true) {
    const wrap = node("label", label);
    const select = Array.isArray(type);
    const el = node(select ? "select" : "input");
    el.name = key;
    el.required = required;
    if (select) {
      for (const [value, title] of type) el.add(new Option(title, value));
    } else el.type = type;
    wrap.append(el);
    parent.append(wrap);
    return el;
  }

  function extraGuest() {
    const group = node("fieldset");
    group.append(node("legend", "Extra guest"));
    field(group, "Name", "name", "text");
    field(group, "Family (optional)", "family", "text", false);
    field(group, "Needs room", "needs_room", needOptions);
    field(group, "Needs ride", "needs_vehicle", needOptions);
    const remove = node("button", "Remove guest");
    remove.type = "button";
    remove.onclick = () => group.remove();
    group.append(remove);
    fields.append(group);
  }

  async function configure() {
    request?.abort();
    request = new AbortController();
    const {signal} = request;
    fields.replaceChildren();
    $("error").textContent = "";
    $("retry").hidden = true;
    $("submit").disabled = true;
    const routes = {
      cancelled_guest: ["guests", "Guest", "guest_ids", "guestID"],
      room_unavailable: ["rooms", "Room", "room_number", "number"],
      vehicle_breakdown: ["vehicles", "Vehicle", "vehicle_name", "name"]
    };
    try {
      if (kind.value === "late_arrival") {
        field(fields, "New station arrival (IST)", "arrival_time", "time");
      } else if (kind.value === "extra_guests") {
        const add = node("button", "+ Another guest");
        add.type = "button";
        add.onclick = extraGuest;
        fields.append(add);
        extraGuest();
      } else {
        const event = kind.value === "event_time_change";
        const route = event ? "config" : routes[kind.value][0];
        fields.textContent = "Loading " + route + "…";
        const raw = await coordinatorRequest(route, "GET", undefined, signal);
        if (signal.aborted) return;
        fields.replaceChildren();
        if (event) {
          const config = raw.config || raw;
          events = typeof config.events === "string" ? JSON.parse(config.events) : config.events;
          if (!events?.length && config.event_name)
            events = [{name: config.event_name, start: config.event_start}];
          if (!Array.isArray(events) || !events.length) throw Error("No events configured.");
          field(fields, "Event", "event_name", events.map(e => [e.name, e.name+" · "+e.start]));
          field(fields, "New start (IST)", "new_start", "time");
        } else {
          const [, title, key, id] = routes[kind.value];
          const rows = Array.isArray(raw) ? raw : raw[route] || raw.items || raw.Items;
          if (!Array.isArray(rows) || !rows.length || rows.some(r => r[id] == null))
            throw Error("No selectable " + route + " returned.");
          const choices = rows.map(r => [r[id], route === "guests" ?
            r.name+" ("+r[id]+")"+(r.locked || r.checked_in ? " · Protected" : "") :
            route === "rooms" ? "Room "+r.number : r.name]);
          field(fields, title, key, [["", "Choose "+title.toLowerCase()], ...choices]);
        }
      }
      $("submit").disabled = false;
    } catch (err) {
      if (signal.aborted) return;
      fields.replaceChildren();
      $("error").textContent = err.message;
      $("retry").hidden = false;
    }
  }

  function changeRequest() {
    const data = Object.fromEntries(new FormData(form));
    if (kind.value === "extra_guests") {
      const new_guests = Array.from(fields.querySelectorAll("fieldset"), group =>
        Object.fromEntries(Array.from(group.elements, el => [el.name, el.value.trim()])
          .filter(([key]) => key)));
      if (!new_guests.length || new_guests.some(g => !g.name)) throw Error("Enter each new guest’s name.");
      return {change_type:kind.value, new_guests};
    }
    if (data.guest_ids) data.guest_ids = [data.guest_ids];
    return data;
  }

  function trips(snapshot) {
    if (Array.isArray(snapshot.trips)) return snapshot.trips;
    return Object.entries(snapshot.trips || {}).flatMap(([event, list]) =>
      list.map(t => ({...t, event})));
  }

  function remember(person) {
    if (person?.name) names.set(person.guestID ?? person.id, person.name);
  }
  const name = id => names.get(id) || id;
  const leg = t => (t.event ? t.event+" · " : "") +
    (t.leg === "station_to_hotel" ? "Station → Hotel" : "Hotel → Venue");
  const signature = t => JSON.stringify([leg(t),t.car,t.departure,t.arrival,[...t.riders].sort()]);

  function comparison(snapshot, opposite, proposed, changes) {
    const column = node("section", null, proposed ? "proposed" : "current");
    column.append(node("h3", proposed ? "Proposed plan" : "Current plan"));
    const meta = snapshot.meta || {};
    if (meta.arrival_time) column.append(node("p","Station "+meta.arrival_time+" · Event "+meta.event_start));
    const rooms = Object.entries(snapshot.rooms);
    const roomList = node("details");
    const changed = rooms.filter(([,room]) => room.guests.some(g => changes.has(g.id)));
    roomList.append(node("summary","All rooms ("+rooms.length+")"));
    for (const [number, room] of rooms) {
      const item = node("article");
      item.append(node("strong","Room "+number+" · "+room.guests.length+"/"+room.capacity));
      for (const guest of room.guests) {
        const change = changes.get(guest.id);
        item.append(node("span",guest.name + (change ? " · "+change.type : ""), change?.type));
      }
      if (room.guests.some(g => changes.has(g.id))) column.append(item.cloneNode(true));
      roomList.append(item);
    }
    if (!changed.length) column.append(node("p","No room changes on this side."));
    column.append(roomList);
    for (const [key, label] of [["pending","Room undecided"],["unassigned","No room"],["vehicle_pending","Ride undecided"]]) {
      const people = snapshot[key] || [];
      if (people.length) column.append(node("p",label+": "+people.map(g => g.name || name(g.id || g)).join(", ")));
    }
    const other = new Set(trips(opposite).map(signature));
    const rides = trips(snapshot);
    column.append(node("h4","Trips ("+rides.length+")"));
    const same = node("details");
    same.append(node("summary","Unchanged trips"));
    for (const ride of rides) {
      const unchanged = other.has(signature(ride));
      const card = node("article",null,unchanged ? "" : "ride");
      card.append(node("strong",leg(ride)), node("span",ride.car+" · "+ride.departure+" → "+ride.arrival),
        node("span",(ride.rider_names || ride.riders.map(name)).join(", ")));
      (unchanged ? same : column).append(card);
    }
    if (same.childElementCount > 1) column.append(same);
    return column;
  }

  function review(p, data) {
    const {before, after, changes} = p;
    if (!p.proposal_id || p.base_version == null || !before?.rooms || !after?.rooms ||
        !Array.isArray(changes)) throw Error("Incomplete preview. Check the replan endpoint.");
    const out = $("result");
    out.replaceChildren();
    for (const snapshot of [before, after]) {
      Object.values(snapshot.rooms).forEach(r => r.guests.forEach(remember));
      [...(snapshot.pending || []), ...(snapshot.unassigned || [])].forEach(remember);
    }
    const roomChanges = new Map(changes.filter(c => c.guestID).map(c => [c.guestID,c]));
    const count = type => changes.filter(c => c.type === type).length;
    out.append(node("p",kind.selectedOptions[0].text+" · Version "+p.base_version,"eyebrow"));
    const unchanged = Object.values(before.rooms).flatMap(r => r.guests)
      .filter(g => !roomChanges.has(g.id)).length;
    const tripChanges = changes.filter(c => c.type.startsWith("trip_")).length;
    out.append(node("h3","Rooms · "+count("moved")+" moved · "+count("new")+" added · "+
      count("removed")+" removed · "+unchanged+" unchanged"));
    out.append(node("p",tripChanges+" trip changes · "+trips(before).length+" trips before, "+
      trips(after).length+" after"));
    if (data.new_guests) out.append(node("p","Requested additions: "+data.new_guests.map(g => g.name).join(", ")));
    if (data.guest_ids) out.append(node("p","Requested cancellation: "+data.guest_ids.map(name).join(", ")));
    if (data.event_name) out.append(node("p",data.event_name+" requested start: "+data.new_start+" IST"));
    const reasons = node("ul");
    for (const c of changes) {
      const person = c.guestID ? name(c.guestID) : leg(c)+" · "+c.car;
      const description = c.type === "moved" ? "Room "+c.from_room+" → "+c.to_room :
        c.type === "trip_changed" ? c.old_departure+" → "+c.new_departure :
        c.type.replaceAll("_"," ")+(c.departure ? " at "+c.departure : "");
      const row = node("li",person+" · "+description,c.type);
      row.append(node("small",c.reason || "Updated for "+kind.selectedOptions[0].text.toLowerCase()));
      reasons.append(row);
    }
    if (changes.length) {
      const details = node("details");
      details.open = changes.length <= 4;
      details.append(node("summary","Review "+changes.length+" changes and reasons"),reasons);
      out.append(details);
    }
    else out.append(node("p","No assignment changes reported."));
    const columns = node("div",null,"rp-columns");
    columns.append(comparison(before,after,false,roomChanges),comparison(after,before,true,roomChanges));
    out.append(columns);

    const conflicts = new Set([...(p.conflicts || []), ...(after.conflicts || [])]);
    const warnings = new Set([...(p.warnings || []), ...(after.warnings || [])]);
    if (after.unassigned?.length)
      conflicts.add("No room for "+after.unassigned.map(g => g.name || g.id || g).join(", "));
    if (trips(after).some(t => t.misses_ceremony)) conflicts.add("A trip arrives after the event starts.");
    for (const warning of warnings) {
      if (/seat deficit|pickup incomplete|no vehicles available|no venue run|no car available/i.test(warning))
        conflicts.add(warning);
    }
    if (data.event_name) {
      const target = after.meta?.events?.find?.(e => e.name === data.event_name);
      const verified = target ? target.start === data.new_start :
        events.length === 1 && after.meta?.event_start === data.new_start;
      if (!verified) conflicts.add("The preview does not confirm the new time for "+data.event_name+".");
    }
    if (Array.isArray(after.trips))
      out.append(node("p","This preview covers a single event. Other event schedules are not verified."));
    for (const warning of warnings) if (!conflicts.has(warning)) out.append(node("p",warning,"warning"));
    const blocked = p.can_approve !== true || conflicts.size > 0;
    if (blocked) {
      const box = node("section",null,"blocked");
      box.append(node("strong","Resolve conflicts before approving"));
      for (const issue of conflicts) box.append(node("p",issue));
      out.append(box);
      const jump = node("button","Review conflicts ↓");
      jump.className = "conflict-link";
      jump.onclick = () => box.scrollIntoView({block:"nearest"});
      out.querySelector("h3").after(jump);
    }
    // Commit 08 only previews. Do not enable decisions without an approval handler.
    $("review").dataset.canApprove = String(!blocked);
    $("approve").disabled = true;
    if (!blocked) out.append(node("p","Preview only. Approval is not connected yet."));
    form.hidden = true;
    $("review").hidden = false;
    dialog.classList.add("reviewing");
    $("title").textContent = "Review changes";
    dialog.scrollTop = 0;
    $("edit").focus({preventScroll:true});
  }

  function edit() {
    delete $("review").dataset.canApprove;
    $("review").hidden = true;
    $("result").replaceChildren();
    form.hidden = false;
    dialog.classList.remove("reviewing");
    $("title").textContent = "Plan a change";
    kind.focus();
  }
  document.getElementById("open-replan").onclick = () => {
    edit();
    kind.value = "late_arrival";
    names.clear();
    dialog.showModal();
    configure();
  };
  $("edit").onclick = edit;
  $("close").onclick = () => dialog.close();
  dialog.onclose = () => { request?.abort(); edit(); };
  kind.onchange = configure;
  $("retry").onclick = configure;

  form.onsubmit = async event => {
    event.preventDefault();
    if ($("submit").disabled) return;
    const {signal} = request;
    const controls = Array.from(form.elements);
    $("error").textContent = "";
    try {
      const data = changeRequest();
      controls.forEach(c => c.disabled = true);
      $("submit").textContent = "Planning…";
      const [result, guests] = await Promise.all([
        coordinatorRequest("replan","POST",data,signal),
        coordinatorRequest("guests","GET",undefined,signal).catch(() => [])
      ]);
      if (signal.aborted) return;
      const rows = Array.isArray(guests) ? guests : guests?.guests;
      if (Array.isArray(rows)) rows.forEach(remember);
      review(result,data);
    } catch (err) {
      if (!signal.aborted) $("error").textContent = err.message;
    } finally {
      controls.forEach(c => c.disabled = false);
      $("submit").textContent = "Preview changes";
    }
  };
})();
