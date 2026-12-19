// Empty event keys denote unlabelled legacy trips. Never infer an event by time alone.
const tripEvents = (() => {
  function groups(plan) {
    const buckets = new Map();
    const raw = plan.trips || [];
    if (Array.isArray(raw)) {
      for (const trip of raw) {
        const key = trip.event || "";
        if (!buckets.has(key)) buckets.set(key, []);
        buckets.get(key).push(trip);
      }
    } else {
      for (const [key, rows] of Object.entries(raw))
        buckets.set(key, rows.map(t => ({...t, event:key})));
    }
    return buckets;
  }

  function filter(select, keys, preferred = "") {
    const names = [...new Set(keys.filter(Boolean))];
    select.replaceChildren(new Option("All events",""), ...names.map(n => new Option(n,n)));
    select.value = names.includes(preferred) ? preferred : "";
    select.parentElement.hidden = names.length < 2;
    if (names.length < 2) select.value = "";
  }

  function rides(plan, selected = "") {
    const all = groups(plan);
    return selected ? all.get(selected) || [] : [...all.values()].flat();
  }

  const label = leg => ({station_to_hotel:"Station → Hotel", hotel_to_venue:"Hotel → Venue", venue_to_hotel:"Venue → Hotel", hotel_to_station:"Hotel → Station"})[leg] || leg;
  const time = (ride,key) => ride[key] + (ride[key+"_day"] ? " (day "+(1+ride[key+"_day"])+")" : "");
  return {groups,filter,rides,label,time};
})();
