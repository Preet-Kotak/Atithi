(() => {
  const $ = id => document.getElementById("rp-" + id);
  const dialog = document.getElementById("replan");
  const form = $("form"), fields = $("fields"), kind = $("kind");
  const needOptions = ["undecided", "yes", "no"].map(v => [v, v]);
  let request, proposal, deciding = false, events = [];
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
    field(group, "Side", "side", [["","None"],["bride","Bride"],["groom","Groom"]], false);
    field(group, "Needs room", "needs_room", needOptions);
    field(group, "Needs ride", "needs_vehicle", needOptions);
    field(group, "Elder", "elder", [["false","No"],["true","Yes"]], false);
    field(group, "Wheelchair", "wheelchair", [["false","No"],["true","Yes"]], false);
    field(group, "Relative", "relative", [["false","No"],["true","Yes"]], false);
    field(group, "Gender", "gender", [["","Prefer not to say"],["female","Female"],["male","Male"],["non_binary","Non-binary"]], false);
    field(group, "Sharing preference", "sharing_preference", [["","Not set"],["private","Private"],["same_gender","Same gender"],["anyone","Anyone"]], false);
    field(group, "Wishes (comma-separated)", "wishes", "text", false);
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
        const raw = await coordinatorRequest("guests", "GET", undefined, signal);
        if (signal.aborted) return;
        const guests = Array.isArray(raw) ? raw : raw.guests || [];
        const families = [...new Set(guests.map(g => g.family).filter(Boolean))];
        if (families.length) {
          field(fields, "Which family/guest is late? (optional)", "family", [["","All guests"], ...families.map(f => [f,f])], false);
        }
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
          field(fields, "New place (optional)", "new_place", "text", false);
          field(fields, "Travel time (minutes, optional)", "travel_minutes", "number", false);
        } else {
          const [, title, key, id] = routes[kind.value];
          const rows = Array.isArray(raw) ? raw : raw[route] || raw.items || raw.Items;
          if (!Array.isArray(rows) || !rows.length || rows.some(r => r[id] == null))
            throw Error("No selectable " + route + " returned.");
          
          if (kind.value === "cancelled_guest") {
            // Multi-select for cancelled guests
            const wrap = node("fieldset");
            wrap.append(node("legend", "Select guests to cancel"));
            for (const r of rows) {
              const label = node("label");
              const cb = node("input");
              cb.type = "checkbox";
              cb.name = "guest_ids";
              cb.value = r[id];
              const text = r.name+" ("+r[id]+")"+(r.locked || r.checked_in ? " · Protected" : "");
              label.append(cb, " ", text);
              wrap.append(label);
            }
            fields.append(wrap);
          } else if (kind.value === "vehicle_breakdown") {
            const choices = rows.map(r => [r[id], r.name]);
            field(fields, title, key, [["", "Choose "+title.toLowerCase()], ...choices]);
            field(fields, "Returns at (IST, optional)", "available_from", "time", false);
          } else if (kind.value === "room_unavailable") {
            const choices = rows.map(r => [r[id], "Room "+r.number]);
            field(fields, title, key, [["", "Choose "+title.toLowerCase()], ...choices]);
            field(fields, "Reason (optional)", "reason", "text", false);
          } else {
            const choices = rows.map(r => [r[id], route === "guests" ?
              r.name+" ("+r[id]+")"+(r.locked || r.checked_in ? " · Protected" : "") :
              route === "rooms" ? "Room "+r.number : r.name]);
            field(fields, title, key, [["", "Choose "+title.toLowerCase()], ...choices]);
          }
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

  async function fillChange(change) {
    kind.value = change.change_type;
    await configure();
    if (change.new_guests) {
      fields.querySelectorAll("fieldset").forEach(group => group.remove());
      for (const guest of change.new_guests) {
        extraGuest();
        fields.lastElementChild.elements.family.value = guest.family || "";
      }
    }
    for (const el of fields.querySelectorAll("[name]")) {
      if (el.name === "guest_ids") el.checked = change.guest_ids?.includes(el.value) || false;
      else if (typeof change[el.name] === "string") el.value = change[el.name];
    }
  }
  $("parse").onclick = async () => {
    $("options").replaceChildren();
    try {
      const result = await coordinatorRequest("parse","POST",{message:$("message").value});
      const choices = result.changes || [result];
      if (!choices.every(c => Array.from(kind.options).some(o => o.value === c.change_type)))
        throw Error("Message parsing is unavailable.");
      if (choices.length === 1) await fillChange(choices[0]);
      else for (const change of choices) {
        const button = node("button","Review "+change.change_type.replaceAll("_"," "));
        button.type = "button";
        button.onclick = () => fillChange(change);
        $("options").append(button);
      }
    } catch (err) { $("error").textContent = err.message; }
  };

  function changeRequest() {
    const data = Object.fromEntries(new FormData(form));
    if (kind.value === "extra_guests") {
      const new_guests = Array.from(fields.querySelectorAll("fieldset"), group =>
        Object.fromEntries(Array.from(group.elements, el => [el.name, el.value.trim()])
          .filter(([key]) => key)));
      if (!new_guests.length || new_guests.some(g => !g.name)) throw Error("Enter each new guest’s name.");
      for (const guest of new_guests) {
        for (const key of ["elder","wheelchair","relative"]) guest[key] = guest[key] === "true";
        guest.wishes = guest.wishes.split(",").map(w => w.trim()).filter(Boolean);
      }
      return {change_type:kind.value, new_guests};
    }
    if (kind.value === "cancelled_guest") data.guest_ids = new FormData(form).getAll("guest_ids");
    return data;
  }

  const trips = tripEvents.rides;

  function remember(person) {
    if (person?.name) names.set(person.guestID ?? person.id, person.name);
  }
  const name = id => names.get(id) || id;
  const leg = t => (t.event ? t.event+" · " : "") +
    tripEvents.label(t.leg);
  const signature = t => JSON.stringify([leg(t),t.car,t.departure,t.arrival,[...t.riders].sort()]);

  function comparison(snapshot, opposite, proposed, changes, selected) {
    const column = node("section", null, proposed ? "proposed" : "current");
    column.append(node("h3", proposed ? "Proposed plan" : "Current plan"));
    const meta = snapshot.meta || {};
    const eventStart = selected ? meta.events?.find?.(e => e.name === selected)?.start :
      (tripEvents.groups(snapshot).has("") ? meta.event_start : null);
    if (meta.arrival_time) column.append(node("p","Station "+meta.arrival_time+
      (eventStart ? " · Event "+eventStart : "")));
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
    const other = new Set(trips(opposite,selected).map(signature));
    const rides = trips(snapshot,selected);
    column.append(node("h4","Trips ("+rides.length+")"));
    if (!rides.length) column.append(node("p",selected && !tripEvents.groups(snapshot).has(selected) ?
      "This schedule was not returned for "+selected+"." : "No trips scheduled."));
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
    const beforeGroups = tripEvents.groups(before), afterGroups = tripEvents.groups(after);
    const available = [...new Set([...beforeGroups.keys(), ...afterGroups.keys()])];
    const picker = node("label","Compare trips by event");
    const select = node("select");
    select.id = "rp-trip-event";
    picker.append(select);
    tripEvents.filter(select,available,data.event_name || document.getElementById("trip-event").value);
    const scope = node("p");
    select.onchange = () => {
      const selected = select.value;
      scope.textContent = selected ? "Showing "+selected+" trips. Rooms, changes and conflicts cover the whole proposal." : "";
      columns.replaceChildren(comparison(before,after,false,roomChanges,selected),
        comparison(after,before,true,roomChanges,selected));
    };
    select.onchange();
    out.append(picker,scope,columns);

    const conflicts = new Set([...(p.conflicts || []), ...(after.conflicts || [])]);
    const warnings = new Set([...(p.warnings || []), ...(after.warnings || [])]);
    const priorShortage = new Set((before.unassigned || []).map(g => g.id || g));
    for (const g of after.unassigned || []) {
      const id = g.id || g;
      if (priorShortage.has(id)) warnings.add("Still needs a room: "+name(id));
      else conflicts.add("No room for "+name(id));
    }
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
    const savedEvents = [...tripEvents.groups(window.visibleWedding || {}).keys()].filter(Boolean);
    const missing = savedEvents.filter(key => !beforeGroups.has(key) || !afterGroups.has(key));
    if (missing.length && savedEvents.length > 1) {
      const warning = "No event-specific comparison for "+missing.join(", ")+
        ". Unlabelled trips are a single schedule only.";
      if (data.change_type === "event_time_change") conflicts.add(warning);
      else warnings.add(warning);
    }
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
    proposal = {id:p.proposal_id, version:p.base_version, blocked};
    $("decision").textContent = "";
    $("approve").disabled = blocked;
    form.hidden = true;
    $("review").hidden = false;
    dialog.classList.add("reviewing");
    $("title").textContent = "Review changes";
    dialog.scrollTop = 0;
    $("edit").focus({preventScroll:true});
  }

  const page = id => document.getElementById(id);

  function addDraft(parent, title, message) {
    const card = node("article");
    const text = node("p", message);
    const copy = node("button", "Copy");
    copy.setAttribute("aria-label", "Copy message for "+title);
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(message);
        copy.textContent = "Copied";
        setTimeout(() => { copy.textContent = "Copy"; }, 2000);
        page("draft-status").textContent = "Copied message for "+title+".";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(text);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        page("draft-status").textContent = "Text selected. Use your device’s Copy command.";
      }
    };
    card.append(node("h4", title), text, copy);
    parent.append(card);
  }

  function showDrafts(plan, guests) {
    const list = page("draft-list");
    list.replaceChildren();
    page("draft-status").textContent = "";
    const people = new Map(guests.map(g => [g.guestID, g]));
    const rooms = new Map();
    for (const [number, room] of Object.entries(plan.rooms)) {
      for (const person of room.guests || room) rooms.set(person.id || person, number);
    }
    const families = new Map(), drivers = new Map();
    for (const g of guests) {
      const family = g.family?.trim();
      const key = family ? "family:"+family : "guest:"+g.guestID;
      if (!families.has(key)) families.set(key, {title:family ? family+" family" : g.name, members:[]});
      families.get(key).members.push(g);
    }

    // The saved multi-event schedule may contain trips absent from a single-event preview.
    const scheduled = trips(plan);
    const rides = scheduled.filter(t => !t.misses_ceremony).sort((a,b) => (a.departure_day || 0)-(b.departure_day || 0) || a.departure.localeCompare(b.departure));
    if (rides.length !== scheduled.length)
      page("draft-status").textContent = "Late trips omitted. Review the schedule before sharing.";
    const rider = id => people.get(id)?.name || id;
    const route = ride => tripEvents.label(ride.leg).split(" → ").map(place => place === "Venue" && ride.event ? ride.event+" venue" : place.toLowerCase());
    const time = ride => tripEvents.time(ride,"departure")+" IST"+(ride.travel_time_assumed ? " (estimated)" : "");

    for (const ride of rides) {
      const [from, to] = route(ride);
      const passengers = ride.riders.map(rider).join(", ");
      if (!drivers.has(ride.car)) drivers.set(ride.car, []);
      drivers.get(ride.car).push("Pick up "+passengers+" at "+from+" at "+time(ride)+
        ". Drop at "+to+" by "+ride.arrival+" IST.");
    }

    const familyList = node("details"), driverList = node("details");
    familyList.append(node("summary","Families and independent guests ("+families.size+")"));
    driverList.append(node("summary","Driver schedules ("+drivers.size+")"));
    familyList.open = true;
    for (const {title,members} of families.values()) {
      const ids = new Set(members.map(g => g.guestID));
      const lines = ["Hi "+title+", here are your wedding arrangements."];
      for (const guest of members) {
        const room = rooms.get(guest.guestID);
        if (room) lines.push(guest.name+" — Room "+room+".");
        else if (guest.needs_room !== "no") lines.push(guest.name+" — Room to be confirmed.");
        if (guest.needs_vehicle !== "no" && !rides.some(t => t.riders.includes(guest.guestID)))
          lines.push(guest.name+" — Transport to be confirmed.");
      }
      for (const ride of rides) {
        const passengers = ride.riders.filter(id => ids.has(id));
        if (!passengers.length) continue;
        const [from,to] = route(ride);
        lines.push(ride.car+" picks up "+passengers.map(rider).join(", ")+" at "+from+
          " at "+time(ride)+" for "+to+".");
      }
      if (scheduled.some(t => t.misses_ceremony && t.riders.some(id => ids.has(id))))
        lines.push("Some travel arrangements still need confirmation.");
      if (lines.length === 1) lines.push("No room or transport is booked for your group.");
      addDraft(familyList,title,lines.join("\n"));
    }
    for (const [car,lines] of drivers)
      addDraft(driverList,car,car+" — Wedding schedule\n"+lines.join("\n"));
    list.append(driverList,familyList);
    page("drafts").hidden = false;
  }

  async function decide(action) {
    const approve = action === "approve";
    if (deciding || !proposal || (approve && proposal.blocked)) return;
    deciding = true;
    const buttons = ["edit","approve","reject","close"].map($);
    buttons.forEach(button => button.disabled = true);
    $("decision").textContent = approve ? "Saving plan…" : "Rejecting proposal…";
    const payload = {proposal_id:proposal.id};
    if (approve) payload.base_version = proposal.version;
    const notice = page("notice");
    const actionText = approve ? "Approve plan" : "Reject proposal";
    $(action).textContent = approve ? "Saving…" : "Rejecting…";
    let stale = false;
    try {
      try {
        await coordinatorRequest(action,"POST",payload);
      } catch (err) {
        if (err.status !== 409) {
          $("decision").textContent = err.message;
          return;
        }
        stale = true;
        $("decision").textContent = "Plan changed. Refreshing…";
      }
      // A completed decision must never be retried just because a subsequent GET failed.
      proposal = null;
      const plan = await loadPlan();
      const status = stale ? "Plan changed." : approve ? "Plan approved." : "Proposal rejected.";
      notice.textContent = status + (plan ? " Latest plan loaded." : " Refresh failed. Reload the page.");
      if (approve && !stale && plan) {
        try {
          const raw = await coordinatorRequest("guests");
          const guests = Array.isArray(raw) ? raw : raw.guests;
          if (!Array.isArray(guests) || !plan.rooms) throw Error("Missing saved records");
          showDrafts(plan, guests);
        } catch {
          notice.textContent += " Drafts unavailable. Check the saved guest list.";
        }
      }
      dialog.close();
      notice.scrollIntoView({block:"start"});
    } finally {
      $(action).textContent = actionText;
      deciding = false;
      buttons.forEach(button => button.disabled = false);
      $("approve").disabled = !proposal || proposal.blocked;
    }
  }

  function edit() {
    proposal = null;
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
  $("approve").onclick = () => decide("approve");
  $("reject").onclick = () => decide("reject");
  dialog.oncancel = e => { if (deciding) e.preventDefault(); };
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
