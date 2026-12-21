/* The Knesset's seat law in the browser, for calculator.html (src/build_pages.py puts it before the page's script).
   The same steps as election_night.allocate and simulate.form_factions/dhondt in Python, and
   tests/test_pages.py runs the two against each other:
     1. a list needs the threshold, in percent of all valid votes;
     2. two lists with a surplus-vote agreement are counted as one when both pass;
     3. the 120 seats go one at a time to the highest votes / (seats so far + 1) (Bader-Ofer, d'Hondt);
     4. a pair divides its seats between its two lists by the same rule.
   units: [{k, v}], votes in any unit;  pairs: [[k, k]];  o: {total, threshold in percent, seats} */
function seatLaw(units, pairs, o){
  const seats = o.seats || 120, thr = o.threshold == null ? 3.25 : o.threshold, eps = o.total * 1e-9;
  const votes = Object.fromEntries(units.map(u => [u.k, u.v]));
  const passed = new Set(units.filter(u => u.v > 0 && u.v * 100 >= thr * o.total - eps).map(u => u.k));
  const divide = (v, n) => { const s = v.map(() => 0); let last = -1, price = Infinity;
    for (let i = 0; i < n; i++) { let best = 0; for (let j = 1; j < v.length; j++) if (v[j] / (s[j] + 1) > v[best] / (s[best] + 1)) best = j;
      price = v[best] / (s[best] + 1); s[best]++; last = best; }
    return {s, last, price}; };
  const used = new Set(), factions = [];
  pairs.forEach(([a, b]) => { if (a !== b && passed.has(a) && passed.has(b) && !used.has(a) && !used.has(b)) { factions.push({m: [a, b], v: votes[a] + votes[b]}); used.add(a).add(b); } });
  units.forEach(u => { if (passed.has(u.k) && !used.has(u.k)) factions.push({m: [u.k], v: u.v}); });
  const out = Object.fromEntries(units.map(u => [u.k, 0]));
  if (!factions.length) return {seats: out, passed, factions, last: -1, price: 0};
  const D = divide(factions.map(f => f.v), seats);
  factions.forEach((f, i) => { f.s = D.s[i];
    if (f.m.length === 1) out[f.m[0]] = f.s;
    else divide(f.m.map(k => votes[k]), f.s).s.forEach((n, j) => { out[f.m[j]] = n; }); });
  // price: the votes behind the last seat given. A faction takes that seat once its votes / (its seats + 1) pass it.
  factions.forEach((f, i) => { f.need = i === D.last ? 0 : D.price * (f.s + 1) - f.v; });
  return {seats: out, passed, factions, last: D.last, price: D.price};
}
if (typeof module !== "undefined") module.exports = seatLaw;
