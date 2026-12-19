async function coordinatorRequest(path, method = "GET", data, signal) {
  const base = API.replace(/\/hello\/?$/, "");
  const res = await fetch(base + "/" + path, {
    method, signal, cache:"no-store",
    ...(data ? {headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)} : {})
  });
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
    if (options) for (const value of type) input.add(new Option(value, value));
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
      field("Needs room", "needs_room", needs, true);
      field("Needs vehicle", "needs_vehicle", needs, true);
      field("Elder", "elder", "checkbox");
      field("Wheelchair user", "wheelchair", "checkbox");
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
      field("Capacity", "capacity", "number", true);
      field("Floor", "floor", "number");
      field("Near lift", "near_lift", "checkbox");
      field("Available", "available", "checkbox");
    } else {
      field("Passenger seats", "seats", "number", true);
      field("Available from", "available_from", "time");
      field("Available", "available", "checkbox");
    }
    save.hidden = false;
  }

  async function openEditor(list, add) {
    kind = list;
    adding = add;
    record = null;
    save.hidden = remove.hidden = retry.hidden = true;
    save.textContent = add ? "Add guest" : "Save changes";
    byId("record-title").textContent = add ? "Add guest" : "Edit " + list.slice(0,-1);
    byId("notice").textContent = error.textContent = "";
    fields.replaceChildren();
    if (!dialog.open) dialog.showModal();
    if (add) return draw({});
    fields.textContent = "Loading " + list + "…";
    request = new AbortController();
    const {signal} = request;
    try {
      const response = await coordinatorRequest(list, "GET", undefined, signal);
      if (signal.aborted) return;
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
      draw(rows[0], selector);
    } catch (err) {
      if (signal.aborted) return;
      fields.replaceChildren();
      error.textContent = err.message;
      retry.hidden = false;
    }
  }

  function values() {
    const data = {};
    for (const el of fields.querySelectorAll("[name]")) {
      if (el.name === "wishes") continue;
      if (el.type === "checkbox") data[el.name] = el.checked;
      else if (el.type === "number") data[el.name] = el.value === "" ? null : Number(el.value);
      else data[el.name] = el.value.trim();
    }
    if (kind === "guests") {
      if (!data.name) throw Error("Enter a guest name.");
      data.wishes = new FormData(form).getAll("wishes");
      if (!data.wishes.includes("family")) data.near_family = "";
    }
    return data;
  }

  async function submit(method) {
    if (busy || !record) return;
    if (method === "DELETE" && (adding || kind !== "guests" || record.locked || record.checked_in ||
        !confirm("Delete " + record.name + " from the wedding?"))) return;
    const path = adding ? kind : kind + "/" + encodeURIComponent(record[keys[kind]]);
    const controls = [...form.elements];
    try {
      const payload = method === "DELETE" ? undefined : values();
      busy = true;
      controls.forEach(el => el.disabled = true);
      error.textContent = "";
      await initialLoad;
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

  for (const button of document.querySelectorAll("#manage button"))
    button.onclick = () => openEditor(button.dataset.list, button.hasAttribute("data-add"));
  byId("dismiss").onclick = () => dialog.close();
  dialog.oncancel = event => { if (busy) event.preventDefault(); };
  dialog.onclose = () => request?.abort();
  retry.onclick = () => openEditor(kind, adding);
  remove.onclick = () => submit("DELETE");
  form.onsubmit = event => { event.preventDefault(); submit(adding ? "POST" : "PUT"); };
})();
