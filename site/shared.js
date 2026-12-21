/* Shared by every page (src/site_shell.py puts this before the page's own script): the header's menu and
   election switch, the views of index.html and next.html, the ballot board and the coalition builder.
   E is site_shell.elections() on index.html and next.html, and null on the other pages. The language is
   read when a part is drawn, because each page's own script settles it first. */
const KM = (function(){
  const E = __ELECTIONS__;
  const he = () => document.documentElement.lang === "he";
  const L = (en, hb) => he() ? hb : en;
  const id = s => document.getElementById(s);
  const num = s => `<span class="n" dir="ltr">${s}</span>`;
  const rng = (a, b) => num(a + "–" + b);
  const p100 = p => p > 0 && p < 0.005 ? "<1%" : Math.round(100 * p) + "%";
  const day = (s, year = true) => new Date(s + "T12:00:00Z").toLocaleDateString(he() ? "he-IL" : "en-GB",
    Object.assign({day: "numeric", month: "long", timeZone: "UTC"}, year ? {year: "numeric"} : {}));
  const name = n => E.lists[n] ? E.lists[n][he() ? "he" : "en"] : n;
  const slipName = n => E.lists[n].slip[he() ? 1 : 0];
  const and = a => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + (he() ? " ו" : " and ") + a[a.length - 1];

  /* ---- header: the menu, and the election switch that keeps your place ---- */
  const menu = id("menubtn"), nav = id("sitenav");
  const openMenu = on => { nav.classList.toggle("open", on); menu.setAttribute("aria-expanded", on); };
  if (menu) {
    menu.addEventListener("click", () => openMenu(!nav.classList.contains("open")));
    nav.addEventListener("click", ev => { if (ev.target.closest("a")) openMenu(false); });
    document.addEventListener("click", ev => { if (!ev.target.closest("header.site")) openMenu(false); });
    addEventListener("keydown", ev => { if (ev.key === "Escape" && nav.classList.contains("open")) { openMenu(false); menu.focus(); } });
  }
  // the same subject on the other election's page
  const SAME = {next: {seats: "#seats", government: "#builder", builder: "#builder", record: "#polls", method: "#model"},
                2026: {seats: "#seats", builder: "#builder", polls: "#polls", model: "#page:method"}};
  function keepPlace(view){
    document.querySelectorAll(".sitenav a").forEach(a => a.dataset.nav === view
      ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
    document.querySelectorAll(".era a").forEach(a => { if (a.hasAttribute("aria-current")) return;
      const lang = /[?&]lang=(he|en)/.exec(location.search);
      a.setAttribute("href", (a.dataset.era === "next" ? "next.html" : "index.html") + (lang ? "?lang=" + lang[1] : "")
        + ((SAME[a.dataset.era] || {})[view] || "")); });
  }

  /* ---- views: one document, several pages with their own addresses, titles and Back entries ----
     o.pages  {view: [English title, Hebrew title]}, the first is the front page (o.title is its title, if not the site's name)
     o.alias  {hash: view} for addresses that are not a view's own name
     o.late   {test: regexp, view, then: hash => promise} for anchors that exist only once data has loaded
     o.enter  view => promise or nothing, on every change of view;  o.reveal  element => opens what hides it */
  function views(o){
    const keys = Object.keys(o.pages), first = keys[0], SITE = L("The Knesset Model", "מודל הכנסת");
    const at = () => document.body.dataset.pg;
    const el = h => { try { return id(decodeURIComponent(h.slice(1))); } catch (e) { return null; } };
    function where(h){
      if (!h || h === "#" || /^#(he|en|main)$/.test(h)) return {v: first};
      if ((o.alias || {})[h]) return {v: o.alias[h]};
      if (keys.includes(h.slice(1)) && !((o.alias || {})[h] === null)) return {v: h.slice(1)};
      if (o.late && o.late.test.test(h)) return {v: o.late.view, late: h};
      const t = el(h), pg = t && t.closest("[data-pg]:not(body)");
      return pg ? {v: pg.dataset.pg, el: t} : null;
    }
    const save = () => { try { history.replaceState(Object.assign({}, history.state, {v: at(), y: Math.round(scrollY)}), ""); } catch (e) {} };
    let ready = null;
    function show(v){
      const was = at();
      document.body.dataset.pg = v;
      const t = o.pages[v][he() ? 1 : 0];
      document.title = v === first && !o.title ? SITE : (v === first ? L(...o.title) : t) + " | " + SITE;
      keepPlace(v);
      if (was !== v || !ready) ready = (o.enter && o.enter(v)) || null;
      return was !== v;
    }
    function place(w, focus){
      if (w.late) return o.late.then(w.late);
      if (w.el) { if (o.reveal) o.reveal(w.el); w.el.scrollIntoView(); return; }
      scrollTo(0, 0);
      if (focus) { const h = document.querySelector(`main > [data-pg="${w.v}"] h1`); if (h) { h.tabIndex = -1; h.focus({preventScroll: true}); } }
    }
    function restore(y){ scrollTo(0, y); if (ready) ready.then(() => scrollTo(0, y)); }
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    let t; addEventListener("scroll", () => { clearTimeout(t); t = setTimeout(save, 200); }, {passive: true});
    document.addEventListener("click", ev => {
      if (ev.defaultPrevented || ev.button || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      const a = ev.target.closest && ev.target.closest('a[href^="#"]'); if (!a) return;
      const h = a.getAttribute("href"), w = where(h); if (!w || h === "#main") return;
      ev.preventDefault(); clearTimeout(t); save();
      const front = w.v === first && !w.el;
      show(w.v);
      try { history.pushState({v: w.v}, "", front ? location.pathname + location.search : h); } catch (e) {}
      place(w, true);
    });
    addEventListener("popstate", ev => {
      const w = where(location.hash) || {v: first}, st = ev.state || {};
      show(st.v && keys.includes(st.v) ? st.v : w.v);
      if (st.y != null) restore(st.y); else place(w);
    });
    const w0 = where(location.hash) || {v: first}, st0 = history.state || {};
    show(w0.v);
    if (st0.y != null && st0.v === w0.v) restore(st0.y); else if (w0.el || w0.late) place(w0);
    return {go: v => { const a = document.createElement("a"); a.href = "#" + v; document.body.append(a); a.click(); a.remove(); }};
  }

  /* ---- a slip: a list as a white ballot slip, as wide as its seats ---- */
  function fitSlip(b, px){ b.classList.toggle("s", px < 76); b.classList.toggle("xs", px < 26); }
  const slipHTML = (n, seats) => { const l = E.lists[n];
    return `<span style="--c:${l.col}"><span class="l">${l.let || `<span dir="auto">${slipName(n).slice(0, he() ? 3 : 4)}</span>`}<i>${seats}</i></span><span class="n">${slipName(n)}</span></span>`; };
  // the list, or the lists it became or came from, in one state
  const SPLIT = {"Bennett 2026 + Yesh Atid": ["Bennett 2026", "Yesh Atid"]}, JOINT = {"Bennett 2026": "Bennett 2026 + Yesh Atid", "Yesh Atid": "Bennett 2026 + Yesh Atid"};
  const inState = (n, s) => { const S = E.states[s].lists;
    return n in S ? [n] : (SPLIT[n] || []).filter(m => m in S).length ? SPLIT[n] : JOINT[n] in S ? [JOINT[n]] : []; };
  const BLOCS = {nb: ["Netanyahu's bloc", "גוש נתניהו"], anti: ["Change bloc", "מחנה השינוי"], arab: ["Arab lists", "הרשימות הערביות"], una: ["On neither side", "לא משויכות"]};
  const STATES = ["forecast", "result", "next"];
  const TAB = {forecast: ["Forecast", "תחזית"], result: ["Result", "תוצאה"], next: ["Next election", "הבחירות הבאות"]};
  const tabDate = s => s === "next" ? L("by ", "עד ") + new Date(E.states.next.due + "T12:00:00Z").getUTCFullYear() : day(E.states[s].date, false);

  /* what each state says, in one sentence and a paragraph under it */
  function say(s){
    const F = E.states.forecast.blocs, R = E.states.result.blocs, N = E.states.next, c = E.score;
    const n = E.states[s].blocs.nb[0], gap = 61 - n, B = num;
    const short = gap > 0 ? L(`, ${gap} short of a majority`, `, ${gap} פחות מהדרוש לרוב`) : "";
    if (s === "result") return {
      h: L(`Netanyahu's bloc won ${n} seats${short}.`, `גוש נתניהו זכה ב־${B(n)} מנדטים${short}.`),
      d: L(`The forecast frozen on ${day(E.states.forecast.date, false)} said ${F.nb[0]}. It gave the change bloc ${F.anti[0]} and the Arab lists ${F.arab[0]}; they won ${R.anti[0]} and ${R.arab[0]}. ${c.covered === c.graded ? `All ${c.graded}` : `${c.covered} of the ${c.graded}`} graded lists finished inside their 90% ranges.`,
           `התחזית שהוקפאה ב־${day(E.states.forecast.date, false)} אמרה ${B(F.nb[0])}. היא נתנה למחנה השינוי ${B(F.anti[0])} ולרשימות הערביות ${B(F.arab[0])}; הם קיבלו ${B(R.anti[0])} ו־${B(R.arab[0])}. ${c.covered === c.graded ? `כל ${B(c.graded)}` : `${B(c.covered)} מתוך ${B(c.graded)}`} הרשימות שדורגו סיימו בתוך טווח ה־90% שלהן.`)};
    if (s === "forecast") return {
      h: L(`The forecast gave Netanyahu's bloc ${n} seats${short}.`, `התחזית נתנה לגוש נתניהו ${B(n)} מנדטים${short}.`),
      d: L(`Frozen on ${day(E.states.forecast.date)}, four days before the vote, and unchanged since. Netanyahu's bloc reached 61 seats in ${p100(F.nb[3])} of the simulated elections and the change bloc, without Arab seats, in ${p100(F.anti[3])}.`,
           `הוקפאה ב־${day(E.states.forecast.date)}, ארבעה ימים לפני הבחירות, ולא השתנתה מאז. גוש נתניהו הגיע ל־${B(61)} מנדטים ב־${B(p100(F.nb[3]))} ממערכות הבחירות המדומות, ומחנה השינוי, בלי מנדטים ערביים, ב־${B(p100(F.anti[3]))}.`)};
    const gov = (t) => `<a href="${N.government}" target="_blank" rel="noopener">${t}</a>`;
    return {
      h: L(`On the central count, Netanyahu's 2026 bloc wins ${n} seats next time${short}.`, `במספר המרכזי, גוש נתניהו של 2026 מקבל ${B(n)} מנדטים בפעם הבאה${short}.`),
      d: L(`It reaches 61 in ${p100(N.blocs.nb[3])} of the simulations, and in ${p100(N.p.right)} without United Torah Judaism, which now sits in ${gov("Eisenkot's government")}. That government's parties and Ra'am reach it in ${p100(N.p.raam)}. The vote is due by ${day(N.due)}.`,
           `הוא מגיע ל־${B(61)} ב־${B(p100(N.blocs.nb[3]))} מהסימולציות, וב־${B(p100(N.p.right))} בלי יהדות התורה, שיושבת עכשיו ב${gov("ממשלת איזנקוט")}. מפלגות הממשלה הזאת עם רע״ם מגיעות לשם ב־${B(p100(N.p.raam))}. הבחירות צריכות להתקיים עד ${day(N.due)}.`)};
  }

  /* ---- the ballot board: the Knesset by bloc, in one of three states ----
     o.state  the state to open in;  o.more  {state: [address, English, Hebrew]}, the link that ends the paragraph */
  function board(box, o){
    const MAX = 70, X = v => 100 * Math.min(v, MAX) / MAX + "%";
    const h1 = box.querySelector("h1"), dek = box.querySelector(".dek"), out = box.querySelector(".bd");
    let cur = null, pick = null;
    // the tabs stand above the headline, so they stay put while it changes under them
    h1.insertAdjacentHTML("beforebegin", `<div class="bd-tabs" role="tablist" aria-label="${L("Which seats to show", "אילו מנדטים להציג")}">${STATES.map(s =>
        `<button type="button" role="tab" id="bd-${s}" data-s="${s}" aria-controls="bdPlot">${L(...TAB[s])} <small>${tabDate(s)}</small></button>`).join("")}</div>`);
    out.innerHTML = `<div class="bd-plot" id="bdPlot" role="tabpanel">${["nb", "anti", "arab"].map(b =>
        `<div class="bd-row" data-b="${b}"><div class="bd-lab"><b></b><span>${L(...BLOCS[b])}</span></div><div class="bd-track"><i class="bd-rng"></i></div></div>`).join("")}</div>
      <p class="bd-note"></p><div class="bd-pick" aria-live="polite"></div>`;
    const tabs = [...box.querySelectorAll("[role=tab]")], plot = out.querySelector(".bd-plot");
    // the 61 line runs through all three rows
    const line = document.createElement("div"); line.className = "bd-61";
    line.innerHTML = `<span>${L("61, a majority", "61, רוב")}</span>`; plot.append(line);
    const slips = {};
    for (const n in E.lists) {
      const row = plot.querySelector(`[data-b="${E.lists[n].bloc}"] .bd-track`); if (!row) continue;
      const b = document.createElement("button"); b.type = "button"; b.className = "slip"; b.dataset.n = n; b.style.opacity = 0; b.hidden = true;
      b.addEventListener("click", () => { pick = pick === n ? null : n; detail(); });
      row.append(b); slips[n] = b;
    }
    function layout(){
      const track = plot.querySelector(".bd-track"), w = track.clientWidth; if (!w) return;
      // on phones the bloc's name sits above its row, so the row is as wide as the plot
      line.style.insetInlineStart = w > plot.clientWidth - 2 ? `${100 * 61 / MAX}%`
        : `calc(var(--lab) + (100% - var(--lab)) * ${61 / MAX})`;
      const S = E.states[cur].lists;
      for (const n in slips) fitSlip(slips[n], w * ((S[n] || [0])[0]) / MAX);
    }
    function draw(s){
      cur = s;
      const S = E.states[s], x = {nb: 0, anti: 0, arab: 0};
      for (const n in slips) {
        const b = slips[n], seats = (S.lists[n] || [0])[0], bl = E.lists[n].bloc;
        const fresh = b.hidden && seats > 0;
        if (seats > 0) { b.innerHTML = slipHTML(n, seats); b.hidden = false;
          b.setAttribute("aria-label", `${name(n)}: ${seats} ${L("seats", "מנדטים")}`); }
        if (fresh) { b.style.insetInlineStart = X(x[bl]); b.style.width = X(seats); void b.offsetWidth; }
        b.style.insetInlineStart = X(x[bl]); b.style.width = X(seats); b.style.opacity = seats ? 1 : 0;
        if (!seats) b.hidden = true;
        x[bl] += seats;
      }
      plot.querySelectorAll(".bd-row").forEach(r => { const b = r.dataset.b, B = S.blocs[b], mid = s === "result" ? E.states.forecast.blocs[b][0] : B[0], g = r.querySelector(".bd-rng");
        r.querySelector(".bd-lab b").textContent = B[0];
        g.style.insetInlineStart = X(B[1]); g.style.width = X(B[2] - B[1]); g.style.setProperty("--m", 100 * (mid - B[1]) / (B[2] - B[1]) + "%"); });
      tabs.forEach(t => { const on = t.dataset.s === s; t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1; });
      plot.setAttribute("aria-labelledby", "bd-" + s);
      const t = say(s), m = (o.more || {})[s];
      h1.innerHTML = t.h; dek.innerHTML = t.d + (m ? ` <a href="${m[0]}">${L(m[1], m[2])}</a>` : "");
      const zero = Object.keys(S.lists).filter(n => !S.lists[n][0]).map(name);
      out.querySelector(".bd-note").innerHTML = (s === "result"
        ? L("Line under each row: the forecast's 90% range, with a dot at its central count.", "הקו מתחת לכל שורה: טווח ה־90% של התחזית, והנקודה היא המספר המרכזי שלה.")
        : L("Line under each row: 90% of the simulations, with a dot at the central count.", "הקו מתחת לכל שורה: 90% מהסימולציות, והנקודה היא המספר המרכזי."))
        + (zero.length ? " " + L(`Without seats: ${and(zero)}.`, `בלי מנדטים: ${and(zero)}.`) : "");
      detail(); layout();
    }
    function detail(){
      for (const n in slips) slips[n].setAttribute("aria-pressed", n === pick);
      const d = out.querySelector(".bd-pick");
      if (!pick) { d.innerHTML = `<p>${L("Pick a list to follow it from the forecast to the result to the next election.", "בחרו רשימה כדי לעקוב אחריה מהתחזית לתוצאה ולבחירות הבאות.")}</p>`; return; }
      const sub = (s, n) => { const r = E.states[s].lists[n];
        if (s !== "result") return L("90% range ", "טווח 90% ") + rng(r[1], r[2]);
        const f = E.states.forecast.lists[n], sh = E.share[n];
        return (sh ? L(`${sh.toFixed(1)}% of the vote`, `${num(sh.toFixed(1) + "%")} מהקולות`) : "") + (f ? ", " + (r[0] >= f[1] && r[0] <= f[2] ? L("inside the range", "בתוך הטווח") : L("outside the range", "מחוץ לטווח")) : ""); };
      d.innerHTML = `<h3>${name(pick)}</h3><dl class="bd-steps">${STATES.map(s => { const m = inState(pick, s);
        return `<div><dt>${L(...TAB[s])}</dt><dd>${m.length ? m.map(n => E.states[s].lists[n][0]).join(" + ") : "–"}<small>${
          m.length > 1 ? L("now two lists: ", "עכשיו שתי רשימות: ") + and(m.map(name)) : m.length && m[0] !== pick ? L("ran as ", "רצה בתוך ") + name(m[0]) : m.length ? sub(s, m[0]) : ""}</small></dd></div>`; }).join("")}</dl>`;
    }
    tabs.forEach((t, i) => { t.addEventListener("click", () => draw(t.dataset.s));
      t.addEventListener("keydown", ev => { const step = {ArrowRight: he() ? -1 : 1, ArrowLeft: he() ? 1 : -1}[ev.key]; if (!step) return;
        const n = tabs[(i + step + tabs.length) % tabs.length]; draw(n.dataset.s); n.focus(); }); });
    // the first state is simply there; only a change between states moves
    plot.classList.add("still"); draw(o.state || "result"); void plot.offsetWidth; plot.classList.remove("still");
    if (window.ResizeObserver) new ResizeObserver(layout).observe(plot); else addEventListener("resize", layout);
    return {show: draw};
  }

  /* ---- the coalition builder, over the same three states ----
     o.state  the state to open in
     o.chance (state, names) => {p, lo, hi, draws} or null: index.html works a coalition out from the 2026 draws
     o.more   (element, state, names, chance) draws beneath the lists (index.html: the histogram) */
  const GROUPS = {bloc_2026: ["Netanyahu's 2026 bloc", "גוש נתניהו של 2026"], right: ["The same without UTJ", "אותו גוש בלי יהדות התורה"],
    change_2026: ["The 2026 change bloc", "מחנה השינוי של 2026"], coalition: ["Today's government", "הממשלה היום"], coalition_raam: ["Government and Ra'am", "הממשלה ורע״ם"],
    coalition_arab: ["Government and both Arab lists", "הממשלה ושתי הרשימות הערביות"]};
  function builder(box, o){
    const of = s => Object.keys(E.lists).filter(n => n in E.states[s].lists);
    const bloc = (s, b) => of(s).filter(n => E.lists[n].bloc === b);
    const presets = s => s === "next"
      ? Object.keys(GROUPS).map(k => [L(...GROUPS[k]), E.states.next.groups[k][0]])
      : [[L("Netanyahu's bloc", "גוש נתניהו"), bloc(s, "nb")], [L("Change bloc", "מחנה השינוי"), bloc(s, "anti")], [L("Change bloc and Ra'am", "מחנה השינוי ורע״ם"), [...bloc(s, "anti"), "Ra'am"]]];
    let cur = o.state || "forecast", sel = new Set(presets(cur)[cur === "next" ? 4 : 1][1]);
    box.innerHTML = `<div class="cb-ctl"><div class="seg" role="group" aria-label="${L("Which seats to add up", "אילו מנדטים לסכום")}">${STATES.map(s =>
        `<button type="button" data-s="${s}">${s === "forecast" ? L("2026 forecast", "תחזית 2026") : s === "result" ? L("2026 result", "תוצאת 2026") : L("Next election", "הבחירות הבאות")}</button>`).join("")}</div></div>
      <div class="cb-out" aria-live="polite"><b></b><span></span></div>
      <div class="cb-track"><div class="cb-61" style="inset-inline-start:${100 * 61 / 120}%"><span>61</span></div></div>
      <p class="cb-note cb-odds"></p><div class="cb-ctl" style="margin-top:28px"><div class="cb-pre"></div></div>
      <div class="cb-lists"></div><div class="cb-more"></div>`;
    const track = box.querySelector(".cb-track"), slips = {};
    for (const n in E.lists) { const b = document.createElement("button"); b.type = "button"; b.className = "slip"; b.hidden = true; b.tabIndex = -1; b.setAttribute("aria-hidden", "true");
      b.addEventListener("click", () => { sel.delete(n); draw(); }); track.prepend(b); slips[n] = b; }
    function lists(){
      box.querySelector(".cb-lists").innerHTML = ["nb", "anti", "arab", "una"].map(b => { const m = bloc(cur, b); if (!m.length) return "";
        return `<div><h3>${L(...BLOCS[b])}</h3>${m.sort((x, y) => E.states[cur].lists[y][0] - E.states[cur].lists[x][0]).map(n =>
          `<button type="button" class="cb-l" data-n="${n.replace(/"/g, "&quot;")}" style="--c:${E.lists[n].col}"><i></i>${name(n)}<em>${E.states[cur].lists[n][0]}</em></button>`).join("")}</div>`; }).join("");
      box.querySelector(".cb-pre").innerHTML = presets(cur).map((p, i) => `<button type="button" data-i="${i}">${p[0]}</button>`).join("") + `<button type="button" data-i="-1">${L("Clear", "ניקוי")}</button>`;
      box.querySelectorAll(".seg button").forEach(b => b.setAttribute("aria-pressed", b.dataset.s === cur));
    }
    function draw(){
      const S = E.states[cur].lists, w = track.clientWidth; let x = 0;
      for (const n in slips) { const b = slips[n], v = sel.has(n) ? (S[n] || [0])[0] : 0;
        if (v) { b.innerHTML = slipHTML(n, v); b.title = name(n); if (b.hidden) { b.hidden = false; b.style.insetInlineStart = X(x); b.style.width = "0%"; void b.offsetWidth; } fitSlip(b, w * v / 120); }
        else if (!b.hidden) b.hidden = true;
        b.style.insetInlineStart = X(x); b.style.width = X(v); x += v; }
      box.querySelectorAll(".cb-l").forEach(b => b.setAttribute("aria-pressed", sel.has(b.dataset.n)));
      box.querySelector(".cb-out b").textContent = x;
      box.querySelector(".cb-out span").innerHTML = !sel.size ? L("seats. Pick lists below to build a coalition.", "מנדטים. בחרו רשימות למטה כדי להרכיב קואליציה.")
        : x === 61 ? L("seats, exactly a majority", "מנדטים, בדיוק רוב") : x > 61 ? L(`seats, ${x - 61} more than a majority needs`, `מנדטים, ${num(x - 61)} יותר מהדרוש לרוב`)
        : L(`seats, ${61 - x} short of a majority`, `מנדטים, ${num(61 - x)} פחות מהדרוש לרוב`);
      const odds = box.querySelector(".cb-odds"), names = [...sel], c = !names.length ? null : published(names) || (o.chance && o.chance(cur, names));
      odds.innerHTML = cur === "result" ? L("Seats as certified in October 2026.", "מנדטים לפי התוצאות הרשמיות של אוקטובר 2026.")
        : c ? L(`This adds up the central counts. Across the simulations the coalition reaches 61 in <b>${p100(c.p)}</b>`, `זהו סכום המספרים המרכזיים. בסימולציות הקואליציה מגיעה ל־${num(61)} ב־<b>${num(p100(c.p))}</b>`)
            + (c.lo != null ? L(` of them, and 90% of its totals fall between ${rng(c.lo, c.hi)} seats.`, ` מהמקרים, ו־${num("90%")} מהסכומים שלה נמצאים בין ${rng(c.lo, c.hi)} מנדטים.`) : L(" of them.", " מהמקרים."))
        : !names.length ? "" : cur === "next"
          ? L("This adds up the central counts. The next-election model published a chance of 61 only for the groups named below.", "זהו סכום המספרים המרכזיים. מודל הבחירות הבאות פרסם סיכוי ל־61 רק לקבוצות הרשומות למטה.")
          : L(`This adds up the central counts. For the chance that a coalition reaches 61, use <a href="index.html#builder">the 2026 builder</a>, which has the simulations.`, `זהו סכום המספרים המרכזיים. לסיכוי של קואליציה להגיע ל־61 יש <a href="index.html#builder">בונה הקואליציות של 2026</a>, שכולל את הסימולציות.`);
      if (o.more) o.more(box.querySelector(".cb-more"), cur, names, c);
    }
    const X = v => 100 * v / 120 + "%";
    const same = (a, b) => a.length === b.length && a.every(n => b.includes(n));
    function published(names){
      if (cur !== "next") return null;
      const g = Object.values(E.states.next.groups).find(g => same(g[0], names));
      return g ? {p: g[1]} : null;
    }
    box.addEventListener("click", ev => {
      const b = ev.target.closest("button"); if (!b) return;
      if (b.dataset.n) sel.has(b.dataset.n) ? sel.delete(b.dataset.n) : sel.add(b.dataset.n);
      else if (b.dataset.i) sel = new Set(+b.dataset.i < 0 ? [] : presets(cur)[+b.dataset.i][1]);
      else if (b.dataset.s) { cur = b.dataset.s; sel = new Set([...sel].flatMap(n => inState(n, cur))); lists(); }
      else return;
      draw();
    });
    const still = () => { track.classList.add("still"); draw(); void track.offsetWidth; track.classList.remove("still"); };
    lists(); still();
    if (window.ResizeObserver) { let last = 0; new ResizeObserver(() => { const w = track.clientWidth; if (w && w !== last) { last = w; still(); } }).observe(track); }
  }

  const page = document.querySelector(".sitenav a[aria-current]");
  keepPlace(page ? page.dataset.nav : null);
  return {E, L, he, num, rng, p100, day, name, views, board, builder};
})();
