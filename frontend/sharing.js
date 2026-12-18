function setupSharing(saved) {
  const byId = id => document.getElementById(id);
  const guests = saved.independent || [];
  if (!guests.length) return;
  const edits = new Map();
  const form = byId("preferences");
  const select = byId("solo");
  const preview = byId("preview");
  const feedback = byId("feedback");
  byId("sharing").hidden = false;
  for (const guest of guests)
    select.add(new Option(guest.name + " (" + guest.id + ")", guest.id));

  function resetFields() {
    const edit = edits.get(select.value);
    byId("gender").value = edit?.gender || "prefer_not_to_say";
    byId("choice").value = edit?.sharing_preference || "private";
  }
  select.onchange = resetFields;
  form.onsubmit = event => {
    event.preventDefault();
    const guestID = select.value;
    edits.set(guestID, {guestID, gender: byId("gender").value,
      sharing_preference: byId("choice").value});
    const list = byId("choices");
    list.replaceChildren();
    for (const guest of guests) {
      const change = edits.get(String(guest.id));
      if (!change) continue;
      const line = document.createElement("li");
      line.textContent = guest.name + " (" + guest.id + ") · " +
        change.sharing_preference.replaceAll("_", " ");
      list.append(line);
    }
    showPlan(saved);
    feedback.textContent = "Showing the saved plan. Preview to check your choices.";
    preview.disabled = false;
  };
  byId("discard").onclick = () => {
    edits.clear();
    form.reset();
    byId("choices").replaceChildren();
    showPlan(saved);
    feedback.textContent = "Saved plan restored.";
    preview.disabled = true;
  };
  preview.onclick = async () => {
    const controls = [...form.elements, preview, byId("discard")];
    controls.forEach(control => control.disabled = true);
    feedback.textContent = "Checking compatibility…";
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
}
