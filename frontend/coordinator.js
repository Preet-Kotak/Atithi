async function coordinatorRequest(path, method = "GET", data, signal) {
  const base = API.replace(/\/hello\/?$/, "");
  let res;
  try {
    res = await fetch(base + "/" + path, {
      method, signal, cache:"no-store",
      ...(data ? {headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)} : {})
    });
  } catch (err) {
    if (err.name === "AbortError" || method === "GET") throw err;
    throw Error("Could not confirm "+method+" /"+path+
      ". Check your connection and API Gateway CORS permissions. Refresh before retrying.");
  }
  const text = await res.text();
  const stale = () => Object.assign(Error("Plan changed. Refreshing…"), {status:409});
  if (res.status === 409) throw stale();
  if (res.status === 404 && method === "GET")
    throw Error("The /" + path + " endpoint is unavailable. No changes saved.");
  let raw, result;
  try {
    raw = text ? JSON.parse(text) : {};
    result = typeof raw.body === "string" && raw.body ? JSON.parse(raw.body) : raw;
  } catch {
    throw Error("Unexpected API response. Check the plan before retrying.");
  }
  if (Number(raw?.statusCode) === 409) throw stale();
  if (!res.ok || raw?.statusCode >= 400 || result?.error || result?.sharing_preview)
    throw Error(result?.error || result?.message || "The data API did not confirm this request.");
  return result;
}

(() => {
  const byId = id => document.getElementById(id);
  const dialog = byId("record"), form = byId("record-form");
  const fields = byId("record-fields"), error = byId("record-error");
  const save = byId("save-record"), remove = byId("remove"), retry = byId("retry");
  const keys = {guests:"guestID", rooms:"number", vehicles:"name"};
  const needs = ["yes", "no", "undecided"];
  let kind, record, adding, busy = false, request;

  function labelFor(parent, title, input, wide = false) {
    const label = document.createElement("label");
    if (wide) label.className = "wide";
    if (input.type === "checkbox") label.append(input, title);
    else label.append(title, input);
    parent.append(label);
  }

  function field(title, name, type = "text", required = false) {
    const options = Array.isArray(type);
    const input = document.createElement(options ? "select" : "input");
    input.name = name;
    if (options) for (const value of type) input.add(new Option(value.replaceAll("_"," "), value));
    else input.type = type;
    input.required = required;
    if (type === "checkbox") input.checked = record[name] ?? (name === "available");
    else input.value = record[name] ?? (options ? "undecided" : "");
    if (type === "number") input.min = name === "floor" ? 0 : 1;
    labelFor(fields, title, input);
    return input;
  }

  function draw(item, selector) {
    record = item;
    fields.replaceChildren();
    if (selector) fields.append(selector);
    error.textContent = "";
    const protectedGuest = record.locked || record.checked_in;
    remove.hidden = adding || kind !== "guests" || !!protectedGuest;
    if (kind === "guests") {
      if (protectedGuest) {
        const info = document.createElement("p");
        info.className = "wide";
        info.textContent = "This guest is locked or checked in and cannot be deleted.";
        fields.append(info);
      }
      field("Name", "name", "text", true);
      field("Family (optional)", "family");
      field("Wedding side", "side", ["", "bride", "groom"]);
      field("Needs room", "needs_room", needs, true);
      field("Needs vehicle", "needs_vehicle", needs, true);
      field("Elder", "elder", "checkbox");
      field("Wheelchair user", "wheelchair", "checkbox");
      field("Close relative", "relative", "checkbox");
      const gender = field("Gender (optional)", "gender", ["prefer_not_to_say","female","male","non_binary"]);
      const sharing = field("Independent room sharing", "sharing_preference",
        ["private","same_gender","anyone","undecided"]);
      gender.value = record.gender || "prefer_not_to_say";
      sharing.value = record.sharing_preference || "private";
      const family = form.elements.namedItem("family");
      family.oninput = () => { sharing.parentElement.hidden = !!family.value.trim(); };
      family.oninput();
      if (!adding) {
        field("Lock room", "locked", "checkbox");
        field("Checked in", "checked_in", "checkbox");
        const current = weddingTools.roomOf(record.guestID) || record.room;
        if (current) {
          const info = document.createElement("p");
          info.className = "wide";
          info.textContent = "Room "+current+". Clear both controls to release the room protection.";
          fields.append(info);
        }
      }
      const wishes = document.createElement("fieldset");
      wishes.className = "wide";
      const legend = document.createElement("legend");
      legend.textContent = "Room wishes";
      wishes.append(legend);
      for (const [key, title] of Object.entries({lift:"Near lift", lower:"Lower floor", bride:"Near bride", family:"Near family"})) {
        const input = document.createElement("input");
        input.type = "checkbox";
        input.name = "wishes";
        input.value = key;
        input.checked = (record.wishes || []).includes(key);
        labelFor(wishes, title, input);
      }
      fields.append(wishes);
      const target = field("Preferred family", "near_family");
      const near = wishes.querySelector('[value="family"]');
      near.onchange = () => { target.parentElement.hidden = !near.checked; };
      near.onchange();
    } else if (kind === "rooms") {
      if (adding) field("Room number","number","text",true);
      field("Nearby rooms (comma separated)", "nearby").value = (record.nearby || []).join(", ");
      field("Capacity", "capacity", "number", true);
      field("Floor", "floor", "number");
      field("Near lift", "near_lift", "checkbox");
      field("Available", "available", "checkbox");
    } else {
      if (adding) field("Vehicle name","name","text",true);
      else field("Driver phone (optional)", "driver_phone", "tel");
      const hint = document.createElement("small");
      hint.className = "wide";
      hint.textContent = adding ? "Edit the vehicle after saving to add a driver contact." :
        "This demo uses a public API. Use fictional contact details only.";
      fields.append(hint);
      field("Passenger seats", "seats", "number", true);
      field("Available from", "available_from", "time");
      field("Available", "available", "checkbox");
    }
    save.hidden = false;
  }

  function editSchedule(config) {
    let schedule = typeof config.events === "string" ? JSON.parse(config.events) : config.events;
    if (!schedule?.length) schedule = config.event_name ?
      [{name:config.event_name, start:config.event_start, place:config.event_place}] : [];
    if (!Array.isArray(schedule)) throw Error("Invalid event configuration.");
    record = {};
    fields.replaceChildren();
    const add = document.createElement("button");
    add.type = "button";
    add.textContent = "+ Add event";
    function append(event = {}) {
      const group = document.createElement("fieldset");
      group.className = "wide";
      const legend = document.createElement("legend");
      legend.textContent = "Event details";
      group.append(legend);
      group.original = event;
      for (const [key,label,type] of [["name","Name","text"],["place","Venue","text"],
          ["start","Start (IST)","time"],["end","End (optional)","time"],["travel_minutes","Travel minutes (default 30)","number"]]) {
        const input = document.createElement("input");
        input.type = type;
        input.name = key;
        input.value = event[key] ?? "";
        input.required = ["name","place","start"].includes(key);
        if (type === "number") input.min = 1;
        labelFor(group,label,input);
      }
      for (const [key,title] of [["return","Return to hotel"],["station_drop","Departure to station"]]) {
        const box = document.createElement("input");
        box.type = "checkbox"; box.name = key; box.checked = event[key] === true;
        labelFor(group,title,box);
      }
      const del = document.createElement("button");
      del.type = "button";
      del.textContent = "Remove event";
      del.onclick = () => group.remove();
      group.append(del);
      fields.insertBefore(group,add);
    }
    add.onclick = () => append();
    fields.append(add);
    schedule.forEach(append);
    if (!schedule.length) append();
    const note = document.createElement("p");
    note.className = "wide";
    note.textContent = "Saving replaces the event list immediately. Travel time applies from hotel to venue.";
    fields.prepend(note);
    save.hidden = false;
  }

  async function openEditor(list, add, guestId) {
    kind = list;
    adding = add;
    record = null;
    save.hidden = remove.hidden = retry.hidden = true;
    save.textContent = add ? "Add "+list.slice(0,-1) : "Save changes";
    byId("record-title").textContent = list === "events" ? "Manage events" : (add ? "Add " : "Edit ") + list.slice(0,-1);
    byId("notice").textContent = error.textContent = "";
    fields.replaceChildren();
    if (!dialog.open) dialog.showModal();
    if (add) return draw({});
    fields.textContent = "Loading " + list + "…";
    request = new AbortController();
    const {signal} = request;
    try {
      const response = await coordinatorRequest(list === "events" ? "config" : list, "GET", undefined, signal);
      if (signal.aborted) return;
      if (list === "events") return editSchedule(response.config || response);
      const rows = Array.isArray(response) ? response : response[list] ?? response.items ?? response.Items;
      if (!Array.isArray(rows) || rows.some(row => row[keys[list]] == null))
        throw Error("Expected a list of " + list + " from the data API.");
      if (!rows.length) throw Error("No " + list + " found.");
      const select = document.createElement("select");
      for (const row of rows) {
        const id = row[keys[list]];
        const text = list === "guests" ? row.name + " (" + id + ")" : list === "rooms" ? "Room " + id : id;
        select.add(new Option(text, id));
      }
      labelFor(fields, "Choose " + list.slice(0,-1), select, true);
      const selector = select.parentElement;
      select.onchange = () => draw(rows[select.selectedIndex], selector);
      if (guestId) select.value = guestId;
      if (select.selectedIndex < 0) throw Error("Guest no longer available.");
      select.onchange();
    } catch (err) {
      if (signal.aborted) return;
      fields.replaceChildren();
      error.textContent = err.message;
      retry.hidden = false;
    }
  }

  function values() {
    if (kind === "events") {
      const seen = new Set();
      const events = Array.from(fields.querySelectorAll("fieldset"), group => {
        const item = {...group.original};
        for (const el of group.querySelectorAll("input")) item[el.name] = el.type === "checkbox" ? el.checked : el.value.trim();
        if (!item.name || !item.place || seen.has(item.name.toLowerCase()))
          throw Error("Enter a unique name and venue for each event.");
        seen.add(item.name.toLowerCase());
        if (item.travel_minutes) item.travel_minutes = Number(item.travel_minutes);
        else delete item.travel_minutes;
        return item;
      });
      if (!events.length) throw Error("Keep at least one event.");
      // PUT /config stores each value as a string. Lambda parses events as JSON.
      const update = {events:JSON.stringify(events)};
      if (events.length === 1) {
        update.event_start = events[0].start;
        update.event_name = events[0].name;
        update.event_place = events[0].place;
      }
      return update;
    }
    const data = {};
    for (const el of fields.querySelectorAll("[name]")) {
      if (el.name === "wishes") continue;
      if (el.type === "checkbox") data[el.name] = el.checked;
      else if (el.type === "number") data[el.name] = el.value === "" ? null : Number(el.value);
      else data[el.name] = el.value.trim();
    }
    if (kind === "guests") {
      if (!data.name) throw Error("Enter a guest name.");
      if (data.family) delete data.sharing_preference;
      if (!data.family && data.sharing_preference === "same_gender" && data.gender === "prefer_not_to_say")
        throw Error("Choose a disclosed gender for same-gender sharing or select private.");
      if (data.locked || data.checked_in) {
        const assigned = weddingTools.roomOf(record.guestID);
        data.room = record.locked || record.checked_in ? record.room || assigned : assigned;
        if ((record.locked || record.checked_in) && (record.family || "") !== data.family)
          throw Error("Release room protection before changing the family.");
        if (!data.room || data.needs_room !== "yes") throw Error("Assign a room before locking or checking in.");
      }
      data.wishes = new FormData(form).getAll("wishes");
      if (!data.wishes.includes("family")) data.near_family = "";
    }
    if (kind === "rooms") {
      data.nearby = [...new Set(data.nearby.split(",").map(n => n.trim()).filter(Boolean))];
      if (data.nearby.includes(String(data.number || record.number))) throw Error("A room cannot be near itself.");
    }
    if (kind === "vehicles" && !data.available_from) data.available_from = "00:00";
    return data;
  }

  async function submit(method) {
    if (busy || !record) return;
    if (method === "DELETE" && (adding || kind !== "guests" || record.locked || record.checked_in ||
        !confirm("Delete " + record.name + " from the wedding?"))) return;
    const path = kind === "events" ? "config" : adding ? kind : kind + "/" + encodeURIComponent(record[keys[kind]]);
    const controls = [...form.elements];
    try {
      const payload = method === "DELETE" ? undefined : values();
      busy = true;
      controls.forEach(el => el.disabled = true);
      error.textContent = "";
      await initialLoad;
      if (adding && kind !== "guests") {
        const key = keys[kind];
        const raw = await coordinatorRequest(kind);
        const rows = Array.isArray(raw) ? raw : raw[kind];
        if (!payload[key] || !Array.isArray(rows) ||
            rows.some(r => String(r[key]).toLowerCase() === payload[key].toLowerCase()))
          throw Error("Choose a unique "+key+". Existing records cannot be overwritten.");
      }
      await coordinatorRequest(path, method, payload);
      const loaded = await loadPlan();
      dialog.close();
      byId("notice").textContent = loaded ? "Saved. Wedding plan refreshed." :
        "Saved, but the plan could not refresh. Reload the page before editing again.";
    } catch (err) {
      error.textContent = err.message;
    } finally {
      busy = false;
      controls.forEach(el => el.disabled = false);
    }
  }

  document.addEventListener("edit-guest", e => openEditor("guests",false,e.detail));
  for (const button of document.querySelectorAll("#manage button[data-list]"))
    button.onclick = () => openEditor(button.dataset.list, button.hasAttribute("data-add"));
  byId("dismiss").onclick = () => dialog.close();
  dialog.oncancel = event => { if (busy) event.preventDefault(); };
  dialog.onclose = () => request?.abort();
  retry.onclick = () => openEditor(kind, adding);
  remove.onclick = () => submit("DELETE");
  form.onsubmit = event => { event.preventDefault(); submit(adding ? "POST" : "PUT"); };
})();
