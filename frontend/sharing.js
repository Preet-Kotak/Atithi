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
  const edits = new Map();
  const samples = [
    {id:"demo1", name:"Mira", gender:"female"},
    {id:"demo2", name:"Isha", gender:"female"},
    {id:"demo3", name:"Ravi", gender:"male"},
    {id:"demo4", name:"Dev", gender:"male"}
  ];
  let saved, guests = [], example = false;

  function resetFields() {
    const edit = edits.get(select.value);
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
      line.append(guest.name + " ┬╖ " + labels("gender", change.gender) +
        " ┬╖ " + labels("choice", change.sharing_preference) + " ", edit);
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
      title.textContent = "Example room " + (index + 1) + " ┬╖ " + room.length + "/2";
      card.append(title, room.map(g => g.name).join(" & "));
      $("example-rooms").append(card);
    });
    feedback.textContent = "Example only ┬╖ 4 guests in " + rooms.length + " rooms. Wedding data unchanged.";
  }

  function start(useExample) {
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
      source.textContent = guests.length + " independent guest(s) need rooms. Only confirmed edits go into the preview.";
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

  select.onchange = resetFields;
  $("example").onclick = () => {
    if (!example && edits.size && !confirm("Discard your unsaved choices and open the example?")) return;
    start(!example);
  };
  $("discard").onclick = () => start(example);
  form.onsubmit = event => {
    event.preventDefault();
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
  preview.onclick = async () => {
    if (example) return showExample();
    const controls = [...form.elements, preview, $("discard"), $("example"), ...$("choices").querySelectorAll("button")];
    controls.forEach(control => control.disabled = true);
    feedback.textContent = "Checking compatibilityΓÇª";
    try {
      const res = await fetch(API, {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({sharing:[...edits.values()]})});
      const raw = await res.json();
      const plan = typeof raw.body === "string" ? JSON.parse(raw.body) : raw;
      if (!res.ok || !plan.sharing_preview) throw Error("Preview unavailable");
      showPlan(plan);
      feedback.textContent = "Preview only. No changes saved.";
    } catch {
      showPlan(saved);
      feedback.textContent = "Preview unavailable. Showing the saved plan.";
    } finally {
      controls.forEach(control => control.disabled = false);
    }
  };
  start(false);
  return plan => {
    saved = plan;
    if (!example) start(false);
  };
}
