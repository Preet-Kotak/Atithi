// The example stays in this browser. Real previews always use the Python planner.
function exampleRooms(guests, edits) {
  const rooms = [];
  for (const guest of guests) {
    const current = edits.get(guest.id);
    const match = rooms.find(room => {
      if (room.length !== 1) return false;
      const other = edits.get(room[0].id);
      const choices = [current.sharing_preference, other.sharing_preference];
      if (choices.every(c => c === "anyone")) return true;
      return choices.every(c => c === "same_gender" || c === "anyone") &&
        current.gender !== "prefer_not_to_say" && current.gender === other.gender;
    });
    if (match) match.push(guest);
    else rooms.push([guest]);
  }
  return rooms;
}

function setupSharing() {
  const $ = id => document.getElementById(id);
  const form = $("preferences"), select = $("solo"), preview = $("preview");
  const feedback = $("feedback"), source = $("sharing-source");
  const labels = (field, value) => Array.from($(field).options).find(o => o.value === value)?.text;
  const edits = new Map(), stored = new Map();
  const apply = $("apply-sharing"), review = $("sharing-review");
  let token, busy = false;

  function invalidate() {
    token = null;
    review.hidden = true;
    apply.disabled = true;
    $("sharing-diff").replaceChildren();
  }

  function lock(value) {
    busy = value;
    for (const button of $("sharing-inner").querySelectorAll("button,select"))
      button.disabled = value;
    preview.disabled = value || !edits.size;
    apply.disabled = value || !token;
  }
  const samples = [
    {id:"demo1", name:"Mira", gender:"female"},
    {id:"demo2", name:"Isha", gender:"female"},
    {id:"demo3", name:"Ravi", gender:"male"},
    {id:"demo4", name:"Dev", gender:"male"}
  ];
  let saved, guests = [], example = false;

  function resetFields() {
    const edit = edits.get(select.value) || stored.get(select.value);
    $("gender").value = edit?.gender || "prefer_not_to_say";
    $("choice").value = edit?.sharing_preference || "private";
  }

  function listChoices() {
    $("choices").replaceChildren();
    for (const guest of guests) {
      const id = String(guest.id);
      const change = edits.get(id);
      if (!change) continue;
      const line = document.createElement("li");
      const edit = document.createElement("button");
      edit.type = "button";
      edit.textContent = "Edit";
      edit.setAttribute("aria-label", "Edit " + guest.name);
      edit.onclick = () => {
        select.value = id;
        resetFields();
        $("gender").focus();
      };
      line.append(guest.name + " · " + labels("gender", change.gender) +
        " · " + labels("choice", change.sharing_preference) + " ", edit);
      $("choices").append(line);
    }
    preview.disabled = edits.size === 0;
  }

  function showExample() {
    const rooms = exampleRooms(guests, edits);
    $("example-rooms").replaceChildren();
    rooms.forEach((room, index) => {
      const card = document.createElement("article");
      const title = document.createElement("strong");
      title.textContent = "Example room " + (index + 1) + " · " + room.length + "/2";
      card.append(title, room.map(g => g.name).join(" & "));
      $("example-rooms").append(card);
    });
    feedback.textContent = "Example only · 4 guests in " + rooms.length + " rooms. Wedding data unchanged.";
  }

  function start(useExample) {
    invalidate();
    example = useExample;
    guests = example ? samples : saved?.independent || [];
    edits.clear();
    $("sharing-tools").hidden = !guests.length;
    $("example").textContent = example ? "Exit example" : "Try a sharing example";
    $("example-rooms").replaceChildren();
    feedback.textContent = "";
    if (saved) showPlan(saved);
    if (example) {
      source.textContent = "Example with four fictional guests and double rooms. Change a choice to see who can share.";
      for (const g of samples)
        edits.set(g.id, {guestID:g.id, gender:g.gender, sharing_preference:"same_gender"});
    } else if (guests.length) {
      source.textContent = guests.length + " independent guest(s) need rooms. Stage confirmed choices, preview room changes, then apply to save.";
    } else {
      source.textContent = saved?.independent
        ? "No independent guests need rooms. Guests with a blank family and a room request will appear here."
        : "Independent guest data is unavailable. Try the example while waiting for the updated API.";
    }
    select.replaceChildren(...guests.map(g => new Option(example ? g.name : g.name+" ("+g.id+")", g.id)));
    resetFields();
    listChoices();
    preview.textContent = example ? "Preview example" : "Preview plan";
    $("discard").textContent = example ? "Reset example" : "Discard changes";
    if (example) showExample();
  }

  select.onchange = () => {
    resetFields();
    preview.disabled = edits.size === 0;
  };
  $("gender").onchange = $("choice").onchange = () => {
    if (example) return;
    invalidate();
    showPlan(saved);
    feedback.textContent = "Stage this choice before previewing.";
    preview.disabled = true;
  };
  $("example").onclick = () => {
    if (!example && edits.size && !confirm("Discard your unsaved choices and open the example?")) return;
    start(!example);
  };
  $("discard").onclick = () => start(example);
  form.onsubmit = event => {
    event.preventDefault();
    if (busy || !select.value) return;
    invalidate();
    const guestID = select.value;
    const gender = $("gender").value, sharing_preference = $("choice").value;
    edits.set(guestID, {guestID, gender, sharing_preference});
    listChoices();
    if (example) showExample();
    else {
      showPlan(saved);
      feedback.textContent = "Showing the saved plan. Preview to check your choices.";
    }
    if (sharing_preference === "undecided" ||
        (sharing_preference === "same_gender" && gender === "prefer_not_to_say"))
      feedback.textContent += " Private room required until confirmed.";
  };
  function showDiff(plan) {
    const changes = $("sharing-diff");
    const line = text => {
      const li = document.createElement("li");
      li.textContent = text;
      changes.append(li);
    };
    function assignments(snapshot) {
      const map = new Map();
      for (const [room, group] of Object.entries(snapshot.rooms || {})) {
        for (const guest of group.guests || group)
          map.set(guest.id || guest, {room, name:guest.name || guest.id || guest});
      }
      return map;
    }
    const old = assignments(saved), next = assignments(plan);
    for (const id of new Set([...old.keys(), ...next.keys()])) {
      const a = old.get(id), b = next.get(id);
      if (a?.room !== b?.room)
        line((a || b).name+" · "+(a ? "Room "+a.room : "Unassigned")+" → "+
          (b ? "Room "+b.room : "Unassigned"));
    }
    if (!changes.childElementCount) line("Room assignments stay the same. Only preferences will change.");
    if (plan.unassigned?.length)
      line("Still need rooms: "+plan.unassigned.map(g => g.name || g.id || g).join(", "));
    for (const conflict of plan.conflicts || []) line(conflict);
    review.hidden = false;
    if (plan.conflicts?.length) {
      feedback.textContent = "Resolve room conflicts before applying.";
    } else if (!plan.preview_token) {
      feedback.textContent = "Preview only. The deployed API does not support saving sharing choices yet.";
    } else {
      token = plan.preview_token;
      feedback.textContent = "Review these changes. Nothing has been saved yet.";
    }
  }

  async function post(extra = {}) {
    const res = await fetch(API, {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({sharing:[...edits.values()], ...extra})});
    const raw = await res.json();
    const result = typeof raw.body === "string" ? JSON.parse(raw.body) : raw;
    if (!res.ok || raw.statusCode >= 400 || result.error)
      throw Error(result.error || "Sharing request failed. Refresh before retrying.");
    return result;
  }

  preview.onclick = async () => {
    if (example) return showExample();
    if (busy || !edits.size) return;
    invalidate();
    lock(true);
    const original = saved;
    feedback.textContent = "Checking compatibility…";
    try {
      const plan = await post();
      if (saved !== original) return;
      if (!plan.sharing_preview) throw Error("Preview unavailable.");
      showPlan(plan);
      showDiff(plan);
    } catch (err) {
      showPlan(saved);
      feedback.textContent = err.message;
    } finally { lock(false); }
  };

  apply.onclick = async () => {
    if (!token || busy || example) return;
    lock(true);
    try {
      const result = await post({action:"apply_sharing",preview_token:token});
      if (!result.sharing_saved || result.count !== edits.size)
        throw Error("Save not confirmed. Refresh before retrying.");
      const expected = [...edits.values()];
      invalidate();
      edits.clear();
      listChoices();
      const refreshed = await loadPlan();
      const verified = refreshed && expected.every(change => {
        const row = stored.get(change.guestID);
        return row?.gender === change.gender && row.sharing_preference === change.sharing_preference;
      });
      feedback.textContent = verified ? "Sharing preferences saved. Room plan refreshed." :
        "Save accepted. Reload to verify the latest preferences.";
    } catch (err) {
      invalidate();
      showPlan(saved);
      feedback.textContent = err.message;
    } finally { lock(false); }
  };

  start(false);
  return async plan => {
    saved = plan;
    stored.clear();
    start(false);
    if (!guests.length) return;
    lock(true);
    try {
      const response = await fetch(API.replace(/\/hello\/?$/, "/guests"), {cache:"no-store"});
      const raw = await response.json();
      const data = typeof raw.body === "string" ? JSON.parse(raw.body) : raw;
      const records = Array.isArray(data) ? data : data.guests;
      if (!response.ok || !Array.isArray(records)) throw Error();
      if (saved !== plan) return;
      for (const g of records) stored.set(g.guestID,g);
      resetFields();
    } catch {
      source.textContent = "Could not load existing preferences. Reload before editing.";
      $("sharing-tools").hidden = true;
    } finally { lock(false); }
  };
}
