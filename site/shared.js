/* Shared by every page (src/site_shell.py puts this before the page's own script): the header's menu,
   election switch and search, the views of index.html and next.html, the ballot board, the coalition
   builder, and the slip rows, share links and share images the tools have in common.
   E is site_shell.elections() on index.html, next.html, parties.html and calculator.html, and null on the
   other pages. The language is read when a part is drawn, because each page's own script settles it first. */
const KM = (function(){
  const E = __ELECTIONS__;
  const he = () => document.documentElement.lang === "he";
  const L = (en, hb) => he() ? hb : en;
  const id = s => document.getElementById(s);
  const num = s => `<span class="n" dir="ltr">${s}</span>`;
  const rng = (a, b) => num(a + "–" + b);
  /* through tenths of a percent, as the published files are rounded: a page that counts simulations must agree with them */
  const p100 = p => p > 0 && p < 0.005 ? "<1%" : p < 1 && p >= 0.995 ? ">99%" : Math.round(Math.round(1000 * p) / 10) + "%";
  const day = (s, year = true) => new Date(s + "T12:00:00Z").toLocaleDateString(he() ? "he-IL" : "en-GB",
    Object.assign({day: "numeric", month: "long", timeZone: "UTC"}, year ? {year: "numeric"} : {}));
  const name = n => E.lists[n] ? E.lists[n][he() ? "he" : "en"] : n;
  const slipName = l => l.slip[he() ? 1 : 0];
  const col = n => E.lists[n] ? `var(--p-${E.lists[n].v})` : "var(--dead)";   // follows the theme; l.col is for white paper
  const byId = E ? Object.fromEntries(Object.entries(E.lists).map(([n, l]) => [l.id, n])) : {};
  const esc = t => String(t == null ? "" : t).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const and = a => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + (he() ? " ו" : " and ") + a[a.length - 1];

  // moving between pages fades where the browser can; one it gives up on is not an error
  ["pageswap", "pagereveal"].forEach(t => addEventListener(t, ev => { const v = ev.viewTransition; if (v) [v.ready, v.finished].forEach(p => p.catch(() => {})); }));

  /* ---- header: the menu, and the election switch that keeps your place ---- */
  const menu = id("menubtn"), nav = id("sitenav");
  const openMenu = on => { nav.classList.toggle("open", on); menu.setAttribute("aria-expanded", on); };
  const groups = [...document.querySelectorAll(".sitenav .grp")];
  const openGroup = g => groups.forEach(x => { const on = x === g && !x.classList.contains("open");
    x.classList.toggle("open", on); x.firstElementChild.setAttribute("aria-expanded", on); });
  if (menu) {
    menu.addEventListener("click", () => openMenu(!nav.classList.contains("open")));
    nav.addEventListener("click", ev => { const b = ev.target.closest(".grp > button");
      if (b) openGroup(b.parentElement); else if (ev.target.closest("a")) { openMenu(false); openGroup(null); } });
    document.addEventListener("click", ev => { if (!ev.target.closest(".sitenav")) openGroup(null); if (!ev.target.closest("header.site")) openMenu(false); });
    addEventListener("keydown", ev => { if (ev.key !== "Escape") return;
      const g = groups.find(x => x.classList.contains("open")); if (g) { openGroup(null); g.firstElementChild.focus(); }
      if (nav.classList.contains("open")) { openMenu(false); menu.focus(); } });
  }
  // the same subject on the other election's page
  const SAME = {next: {seats: "#seats", government: "#builder", builder: "#builder", record: "#polls", method: "#model"},
                2026: {seats: "#seats", builder: "#builder", polls: "#polls", model: "#page:method"}};
  function keepPlace(view){
    document.querySelectorAll(".sitenav a").forEach(a => a.dataset.nav === view
      ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
    document.querySelectorAll(".era a").forEach(a => { if (a.hasAttribute("aria-current")) return;
      a.setAttribute("href", document.body.dataset.era ? here() + (a.dataset.era === "next" ? "?e=next" : "") + (SAME.keep ? location.hash : "")
        : (a.dataset.era === "next" ? "next.html" : "index.html") + ((SAME[a.dataset.era] || {})[view] || "")); });
  }
  const here = () => location.pathname.split("/").pop() || "index.html";
  /* parties.html and calculator.html hold both elections: which one the reader is in shows in the header and the address.
     keep: the rest of the address means the same in the other election */
  function era(e, keep){
    document.body.dataset.era = e; SAME.keep = keep;
    document.querySelectorAll(".era a").forEach(a => a.dataset.era === e ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
    try { history.replaceState(history.state, "", here() + (e === "next" ? "?e=next" : "") + location.hash); } catch (x) {}
    const on = document.querySelector(".sitenav a[aria-current]"); keepPlace(on ? on.dataset.nav : null);
  }

  /* ---- language and theme buttons, for the pages that have no wiring of their own ---- */
  function controls(){
    const lb = id("langbtn"), tb = id("themebtn"), root = document.documentElement;
    lb.textContent = L("עברית", "English");
    lb.onclick = () => { try { localStorage.setItem("klang", he() ? "en" : "he"); } catch (e) {}
      const u = new URL(location.href); u.searchParams.delete("lang"); u.href === location.href ? location.reload() : location.assign(u.href); };
    const dark = () => (root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
    const lab = () => { tb.textContent = tb.title = dark() ? L("Light", "מצב בהיר") : L("Dark", "מצב כהה"); };
    lab();
    tb.onclick = () => { const n = dark() ? "light" : "dark"; root.dataset.theme = n; root.style.colorScheme = n;
      try { localStorage.setItem("ktheme", n); } catch (e) {} lab(); };
  }

  /* ---- search: search.json (src/build_pages.py) is fetched the first time the box opens ----
     an entry is [group, English, Hebrew, about in English, about in Hebrew, address, more words] */
  const FIND = {page: ["Pages and tools", "עמודים וכלים"], party: ["Parties", "מפלגות"], part: ["On the site", "באתר"], insight: ["Insights", "לקחים"],
                log: ["Decision log", "יומן החלטות"], source: ["Research cited", "מחקרים"]};
  const fold = t => t.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f\u0591-\u05c7'’‘"“”„״׳]/g, "").replace(/[–—־-]/g, " ");
  let box = null, entries = null, before = null;
  function hits(q){
    const words = fold(q).split(/\s+/).filter(Boolean), out = [];
    entries.forEach((e, i) => { const t = fold(e[1] + " | " + e[2]), all = t + " | " + fold([e[3], e[4], e[6] || ""].join(" "));
      let score = 0;
      for (const w of words) { if (!all.includes(w)) return;
        score += t.startsWith(w) || t.includes("| " + w) ? 8 : t.includes(" " + w) ? 5 : t.includes(w) ? 3 : all.includes(" " + w) ? 2 : 1; }
      out.push([score / words.length + {page: 2, party: 2.5, part: 1, insight: 1, log: 0, source: 0}[e[0]] - i / 1e4, e]); });
    return out.sort((a, b) => b[0] - a[0]).map(x => x[1]);
  }
  function showHits(q){
    const list = box.querySelector(".fd-out"), found = q.trim() ? hits(q) : entries.filter(e => e[0] === "page" || e[0] === "party");
    const by = {}; found.forEach(e => (by[e[0]] = by[e[0]] || []).push(e));
    let n = 0;
    list.innerHTML = found.length ? Object.keys(by).map(g => `<div role="group" aria-label="${L(...FIND[g])}"><h3>${L(...FIND[g])}</h3>${by[g].slice(0, q.trim() ? 6 : 20).map(e => {
        const own = e[5].split("#")[0] === here() && e[5].includes("#") ? "#" + e[5].split("#")[1] : e[5];
        return `<a role="option" id="fd-${n++}" href="${esc(own)}" aria-selected="false"><b dir="auto">${esc(L(e[1], e[2]))}</b><span dir="auto">${esc(L(e[3], e[4]))}</span></a>`; }).join("")}</div>`).join("")
      : `<p>${L(`Nothing matches “${esc(q)}”. Try a party, a pollster or a topic such as “threshold”.`, `לא נמצאו תוצאות עבור „${esc(q)}”. נסו שם של מפלגה או מכון סקרים, או נושא כמו „אחוז החסימה”.`)}</p>`;
    pickHit(q.trim() && n ? 0 : -1);
  }
  let at = -1;
  function pickHit(i){
    const a = [...box.querySelectorAll("[role=option]")]; at = a.length ? Math.max(-1, Math.min(a.length - 1, i)) : -1;
    a.forEach((x, j) => x.setAttribute("aria-selected", j === at));
    const inp = box.querySelector("input"); at < 0 ? inp.removeAttribute("aria-activedescendant") : inp.setAttribute("aria-activedescendant", "fd-" + at);
    if (at >= 0) a[at].scrollIntoView({block: "nearest"});
  }
  function find(){
    if (!box) {
      box = document.createElement("dialog"); box.className = "find"; box.setAttribute("aria-label", L("Search the site", "חיפוש באתר"));
      box.innerHTML = `<div class="fd-in"><input type="search" role="combobox" aria-expanded="true" aria-controls="fdOut" autocomplete="off" spellcheck="false"
        placeholder="${L("Search parties, tools, topics, research", "מפלגה, כלי, נושא או מחקר")}" aria-label="${L("Search the site", "חיפוש באתר")}"><button type="button">${L("Close", "סגירה")}</button></div>
        <div class="fd-out" id="fdOut" role="listbox" aria-label="${L("Results", "תוצאות")}"></div>`;
      document.body.append(box);
      const inp = box.querySelector("input");
      inp.addEventListener("input", () => { if (entries) showHits(inp.value); });
      box.querySelector("button").onclick = () => box.close();
      box.addEventListener("click", ev => { if (ev.target === box || ev.target.closest("a")) box.close(); });
      box.addEventListener("close", () => { if (before) before.focus({preventScroll: true}); });
      box.addEventListener("keydown", ev => { const step = {ArrowDown: 1, ArrowUp: -1}[ev.key];
        if (step) { ev.preventDefault(); pickHit(at + step); }
        else if (ev.key === "Enter" && ev.target === inp) { ev.preventDefault(); const a = box.querySelectorAll("[role=option]")[Math.max(0, at)]; if (a) a.click(); } });
    }
    before = document.activeElement; openMenu(false); openGroup(null); box.showModal();
    const inp = box.querySelector("input"); inp.value = ""; inp.focus();
    if (entries) return showHits("");
    const out = box.querySelector(".fd-out"); out.innerHTML = `<p>${L("Loading the index…", "טוען…")}</p>`;
    fetch("search.json").then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(j => { entries = j; showHits(inp.value); })
      .catch(() => { out.innerHTML = `<p>${L("The search index did not load. Check the connection and open the search again, or use the links at the foot of the page.", "החיפוש לא נטען. בדקו את החיבור לאינטרנט ונסו שוב, או היעזרו בקישורים שבתחתית העמוד.")}</p>`; });
  }
  if (id("findbtn")) {
    id("findbtn").addEventListener("click", find);
    addEventListener("keydown", ev => { const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((ev.target || {}).tagName);
      if ((ev.key === "/" && !typing && !ev.metaKey && !ev.ctrlKey && !ev.altKey) || ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k")) { if (box && box.open) return; ev.preventDefault(); find(); } });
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
  const slipHTML = (l, seats) => `<span style="--c:${l.col}"><span class="l">${l.let || `<span dir="auto">${slipName(l).slice(0, he() ? 3 : 4)}</span>`}<i>${seats}</i></span><span class="n">${slipName(l)}</span></span>`;
  /* slips side by side on a track of max seats: set([{k, l, v, title}]) moves them there. o.pick(k) makes them clickable;
     what they show is always also in the text and the buttons around them, so they are hidden from screen readers */
  function strip(track, max, o){
    const have = {}, X = v => 100 * Math.min(v, max) / max + "%"; let now = [];
    function set(items, still){
      now = items; const w = track.clientWidth, on = new Set(items.map(i => i.k)); let x = 0;
      if (still) track.classList.add("still");
      for (const k in have) if (!on.has(k)) have[k].hidden = true;
      items.forEach(i => { let b = have[i.k], fresh = !b || b.hidden;
        if (!b) { b = have[i.k] = document.createElement(o && o.pick ? "button" : "span"); b.className = "slip"; b.setAttribute("aria-hidden", "true");
          if (o && o.pick) { b.type = "button"; b.tabIndex = -1; b.addEventListener("click", () => o.pick(i.k)); } track.prepend(b); }
        b.innerHTML = slipHTML(i.l, i.v); b.title = i.title || ""; b.hidden = false; fitSlip(b, w * i.v / max);
        if (fresh) { b.style.insetInlineStart = X(x); b.style.width = "0%"; void b.offsetWidth; }
        b.style.insetInlineStart = X(x); b.style.width = X(i.v); x += i.v; });
      if (still) { void track.offsetWidth; track.classList.remove("still"); }
    }
    if (window.ResizeObserver) { let last = 0; new ResizeObserver(() => { const w = track.clientWidth; if (w && w !== last) { last = w; set(now, true); } }).observe(track); }
    return set;
  }
  /* the blocs of any Knesset, on the navy field: set([{k, l, v, b, title}], what to compare each bloc with, whether to move at once) */
  function blocRows(el){
    const MAX = 70;
    el.innerHTML = `<div class="bd-plot">${["nb", "anti", "arab", "una"].map(b => `<div class="bd-row" data-b="${b}"><div class="bd-lab"><b></b><span>${L(...BLOCS[b])}<i></i></span></div><div class="bd-track"></div></div>`).join("")}
      <div class="bd-61"><span>${L("61, a majority", "61, רוב")}</span></div></div>`;
    const plot = el.firstElementChild, line = plot.querySelector(".bd-61"), rows = [...plot.querySelectorAll(".bd-row")];
    const sets = rows.map(r => strip(r.querySelector(".bd-track"), MAX));
    const place = () => { const t = rows[0].querySelector(".bd-track"); line.style.insetInlineStart = t.clientWidth > plot.clientWidth - 2 ? `${100 * 61 / MAX}%` : `calc(var(--lab) + (100% - var(--lab)) * ${61 / MAX})`; };
    if (window.ResizeObserver) new ResizeObserver(place).observe(plot); place();
    return (items, ref, still) => rows.forEach((r, j) => { const b = r.dataset.b, m = items.filter(i => i.b === b && i.v), n = m.reduce((a, i) => a + i.v, 0);
      r.hidden = b === "una" && !n; r.querySelector("b").textContent = n;
      const d = ref ? n - (ref[b] || 0) : 0; r.querySelector("i").textContent = d ? (d > 0 ? "+" : "−") + Math.abs(d) : "";
      sets[j](m, still); });
  }

  /* ---- share: copy a link that opens what the reader sees, or save it as a picture ----
     o.url() the address;  o.card() {title, sub, items} for the picture, or absent */
  const address = (file, params, hash) => { const u = new URL(file, location.href); u.search = ""; u.hash = "";
    Object.entries(Object.assign({}, params, he() ? {lang: "he"} : {})).forEach(([k, v]) => { if (v) u.searchParams.set(k, v); });
    return u.href + (hash ? "#" + hash : ""); };
  function share(el, o){
    el.classList.add("share");
    el.innerHTML = `<button type="button" data-a="link">${L("Copy link", "העתקת קישור")}</button>${o.card ? `<button type="button" data-a="img">${L("Save image", "שמירה כתמונה")}</button>` : ""}<span role="status"></span>`;
    const say = (t, ms = 2400) => { const m = el.querySelector("[role=status]"); m.textContent = t; clearTimeout(say.t); say.t = setTimeout(() => { m.textContent = ""; }, ms); };
    el.addEventListener("click", async ev => { const b = ev.target.closest("button"); if (!b) return;
      if (b.dataset.a === "link") {
        const url = o.url();
        try { await navigator.clipboard.writeText(url); say(L("Link copied", "הקישור הועתק")); }
        catch (e) { const t = document.createElement("textarea"); t.value = url; t.style.cssText = "position:fixed;opacity:0"; document.body.append(t); t.select();
          const ok = document.execCommand("copy"); t.remove(); b.focus(); say(ok ? L("Link copied", "הקישור הועתק") : url, ok ? 2400 : 20000); }
      } else { try { await picture(o.card()); say(L("Image saved", "התמונה נשמרה")); } catch (e) { say(L("This browser could not make the image", "הדפדפן לא הצליח ליצור תמונה")); } }
    });
  }
  async function picture(c){
    const W = 1200, H = 675, M = 56, k = 2, cv = document.createElement("canvas"); cv.width = W * k; cv.height = H * k;
    const g = cv.getContext("2d"), rtl = he(), F = rtl ? '"IBM Plex Sans Hebrew","IBM Plex Sans",sans-serif' : '"IBM Plex Sans","IBM Plex Sans Hebrew",sans-serif';
    if (document.fonts) await Promise.all(["500 60px", "400 26px", "600 30px"].map(f => document.fonts.load(`${f} ${F}`, "Aא1"))).catch(() => {});
    g.scale(k, k); g.fillStyle = "#17263f"; g.fillRect(0, 0, W, H); g.direction = rtl ? "rtl" : "ltr"; g.textAlign = "start"; g.textBaseline = "alphabetic";
    const start = rtl ? W - M : M, px = (x, w) => rtl ? W - M - x - w : M + x;
    const wrap = (t, font, width, max) => { g.font = font; const out = [""]; t.split(" ").forEach(w => { const l = out[out.length - 1], n = l ? l + " " + w : w; if (g.measureText(n).width <= width) out[out.length - 1] = n; else out.push(w); }); return out.slice(0, max); };
    g.fillStyle = "#fff"; g.font = `600 24px ${F}`; g.fillText(L("The Knesset Model", "מודל הכנסת"), start, 76);
    let y = 160; wrap(c.title, `500 58px ${F}`, W - 2 * M, 3).forEach(l => { g.fillText(l, start, y); y += 64; });
    g.fillStyle = "#ffffffd8"; y += 2; wrap(c.sub || "", `400 25px ${F}`, W - 2 * M, 2).forEach(l => { g.fillText(l, start, y); y += 34; });
    // the slips, on a track of 120 seats
    const tw = W - 2 * M, top = 440, h = 96; let x = 0;
    g.fillStyle = "#ffffff1c"; g.fillRect(M, top, tw, h);
    c.items.filter(i => i.v).forEach(i => { const w = tw * i.v / 120, l = px(x, w);
      g.fillStyle = "#fff"; g.fillRect(l + 1, top, w - 2, h); g.fillStyle = i.l.col; g.fillRect(l + 3, top + h - 11, w - 6, 9);
      g.fillStyle = "#141412"; g.textAlign = "center"; g.font = `600 ${w < 44 ? 18 : 27}px ${F}`; g.fillText(i.l.let || slipName(i.l).slice(0, 3), l + w / 2, top + 36);
      g.font = `500 ${w < 44 ? 18 : 23}px ${F}`; g.fillText(i.v, l + w / 2, top + 68); g.textAlign = "start"; x += w; });
    const at61 = px(tw * 61 / 120, 0); g.strokeStyle = "#fff"; g.lineWidth = 2; g.setLineDash([5, 5]); g.beginPath(); g.moveTo(at61, top - 16); g.lineTo(at61, top - 2); g.moveTo(at61, top + h + 2); g.lineTo(at61, top + h + 16); g.stroke(); g.setLineDash([]);
    g.fillStyle = "#fff"; g.textAlign = "center"; g.font = `500 20px ${F}`; g.fillText("61", at61, top - 24); g.textAlign = "start";
    g.fillStyle = "#ffffffb8"; g.font = `400 20px ${F}`; g.fillText(c.foot || "", start, 596);
    g.direction = "ltr"; g.textAlign = rtl ? "right" : "left"; g.fillText("idoherling.github.io/2026_Election_Model", start, 630);
    const blob = await new Promise((ok, no) => cv.toBlob(b => b ? ok(b) : no(new Error("no image")), "image/png"));
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "knesset-model.png"; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }

  // the list, or the lists it became or came from, in one state
  const SPLIT = {"Bennett 2026 + Yesh Atid": ["Bennett 2026", "Yesh Atid"]}, JOINT = {"Bennett 2026": "Bennett 2026 + Yesh Atid", "Yesh Atid": "Bennett 2026 + Yesh Atid"};
  const inState = (n, s) => { const S = E.states[s].lists;
    return n in S ? [n] : (SPLIT[n] || []).filter(m => m in S).length ? SPLIT[n] : JOINT[n] in S ? [JOINT[n]] : []; };
  const BLOCS = {nb: ["Netanyahu's bloc", "גוש נתניהו"], anti: ["Change bloc", "גוש השינוי"], arab: ["Arab lists", "הרשימות הערביות"], una: ["On neither side", "מחוץ לגושים"]};
  const STATES = ["forecast", "result", "next"];
  const TAB = {forecast: ["Forecast", "תחזית"], result: ["Result", "תוצאות"], next: ["Next election", "הבחירות הבאות"]};
  const tabDate = s => s === "next" ? L("by ", "עד ") + new Date(E.states.next.due + "T12:00:00Z").getUTCFullYear() : day(E.states[s].date, false);

  /* what each state says, in one sentence and a paragraph under it */
  function say(s){
    const F = E.states.forecast.blocs, R = E.states.result.blocs, N = E.states.next, c = E.score;
    const n = E.states[s].blocs.nb[0], gap = 61 - n, B = num;
    const short = gap > 0 ? L(`, ${gap} short of a majority`, `, ${gap} פחות מרוב`) : "";
    if (s === "result") return {
      h: L(`Netanyahu's bloc won ${n} seats${short}.`, `גוש נתניהו קיבל ${B(n)} מנדטים${short}.`),
      d: L(`The forecast frozen on ${day(E.states.forecast.date, false)} said ${F.nb[0]}. It gave the change bloc ${F.anti[0]} and the Arab lists ${F.arab[0]}; they won ${R.anti[0]} and ${R.arab[0]}. ${c.covered === c.graded ? `All ${c.graded}` : `${c.covered} of the ${c.graded}`} graded lists finished inside their 90% ranges.`,
           `התחזית הסופית, מ־${day(E.states.forecast.date, false)}, נתנה לגוש נתניהו ${B(F.nb[0])} מנדטים, לגוש השינוי ${B(F.anti[0])} ולרשימות הערביות ${B(F.arab[0])}. גוש השינוי קיבל ${B(R.anti[0])} והרשימות הערביות ${B(R.arab[0])}. ${c.covered === c.graded ? `כל ${B(c.graded)}` : `${B(c.covered)} מתוך ${B(c.graded)}`} הרשימות שנבדקו סיימו בתוך טווח ה־90% שלהן.`)};
    if (s === "forecast") return {
      h: L(`The forecast gave Netanyahu's bloc ${n} seats${short}.`, `התחזית נתנה לגוש נתניהו ${B(n)} מנדטים${short}.`),
      d: L(`Frozen on ${day(E.states.forecast.date)}, four days before the vote, and unchanged since. Netanyahu's bloc reached 61 seats in ${p100(F.nb[3])} of the simulated elections and the change bloc, without Arab seats, in ${p100(F.anti[3])}.`,
           `התחזית ננעלה ב־${day(E.states.forecast.date)}, ארבעה ימים לפני הבחירות, ומאז לא השתנתה. גוש נתניהו הגיע ל־${B(61)} מנדטים ב־${B(p100(F.nb[3]))} מהסימולציות, וגוש השינוי, בלי הרשימות הערביות, ב־${B(p100(F.anti[3]))}.`)};
    const gov = (t) => `<a href="${N.government}" target="_blank" rel="noopener">${t}</a>`;
    return {
      h: L(`On the central count, Netanyahu's 2026 bloc wins ${n} seats next time${short}.`, `לפי התחזית, גוש נתניהו במתכונת 2026 יקבל בבחירות הבאות ${B(n)} מנדטים${short}.`),
      d: L(`It reaches 61 in ${p100(N.blocs.nb[3])} of the simulations, and in ${p100(N.p.right)} without United Torah Judaism, which now sits in ${gov("Eisenkot's government")}. That government's parties and Ra'am reach it in ${p100(N.p.raam)}. The vote is due by ${day(N.due)}.`,
           `הוא מגיע ל־${B(61)} ב־${B(p100(N.blocs.nb[3]))} מהסימולציות, וב־${B(p100(N.p.right))} מהן בלי יהדות התורה, שיושבת היום ב${gov("ממשלת איזנקוט")}. מפלגות הממשלה הזאת יחד עם רע״ם מגיעות ל־61 ב־${B(p100(N.p.raam))} מהסימולציות. הבחירות אמורות להתקיים עד ${day(N.due)}.`)};
  }

  /* ---- the ballot board: the Knesset by bloc, in one of three states ----
     o.state  the state to open in;  o.more  {state: [address, English, Hebrew]}, the link that ends the paragraph */
  function board(box, o){
    const MAX = 70, X = v => 100 * Math.min(v, MAX) / MAX + "%";
    const h1 = box.querySelector("h1"), dek = box.querySelector(".dek"), out = box.querySelector(".bd");
    let cur = null, pick = null;
    // the tabs stand above the headline, so they stay put while it changes under them
    h1.insertAdjacentHTML("beforebegin", `<div class="bd-tabs" role="tablist" aria-label="${L("Which seats to show", "מה להציג")}">${STATES.map(s =>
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
        if (seats > 0) { b.innerHTML = slipHTML(E.lists[n], seats); b.hidden = false;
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
        ? L("Line under each row: the forecast's 90% range, with a dot at its central count.", "הקו מתחת לכל שורה מראה את טווח ה־90% של התחזית, והנקודה את התחזית עצמה.")
        : L("Line under each row: 90% of the simulations, with a dot at the central count.", "הקו מתחת לכל שורה מכיל 90% מהסימולציות, והנקודה היא התחזית."))
        + (zero.length ? " " + L(`Without seats: ${and(zero)}.`, `לא נכנסות לכנסת: ${and(zero)}.`) : "");
      detail(); layout();
    }
    function detail(){
      for (const n in slips) slips[n].setAttribute("aria-pressed", n === pick);
      const d = out.querySelector(".bd-pick");
      if (!pick) { d.innerHTML = `<p>${L("Pick a list to follow it from the forecast to the result to the next election.", "בחרו רשימה כדי לראות מה קרה לה מהתחזית לתוצאות, ומה צפוי לה בבחירות הבאות.")}</p>`; return; }
      const sub = (s, n) => { const r = E.states[s].lists[n];
        if (s !== "result") return L("90% range ", "טווח 90% ") + rng(r[1], r[2]);
        const f = E.states.forecast.lists[n], sh = E.share[n];
        return (sh ? L(`${sh.toFixed(1)}% of the vote`, `${num(sh.toFixed(1) + "%")} מהקולות`) : "") + (f ? ", " + (r[0] >= f[1] && r[0] <= f[2] ? L("inside the range", "בתוך הטווח") : L("outside the range", "מחוץ לטווח")) : ""); };
      d.innerHTML = `<h3>${name(pick)} <a href="parties.html${cur === "next" ? "?e=next" : ""}#${E.lists[pick].id}">${L("Open its page", "לעמוד הרשימה")}</a></h3><dl class="bd-steps">${STATES.map(s => { const m = inState(pick, s);
        return `<div><dt>${L(...TAB[s])}</dt><dd>${m.length ? m.map(n => E.states[s].lists[n][0]).join(" + ") : "–"}<small>${
          m.length > 1 ? L("now two lists: ", "היום שתי רשימות: ") + and(m.map(name)) : m.length && m[0] !== pick ? L("ran as ", "רצה במסגרת ") + name(m[0]) : m.length ? sub(s, m[0]) : ""}</small></dd></div>`; }).join("")}</dl>`;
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
  const GROUPS = {bloc_2026: ["Netanyahu's 2026 bloc", "גוש נתניהו במתכונת 2026"], right: ["The same without UTJ", "הגוש הזה בלי יהדות התורה"],
    change_2026: ["The 2026 change bloc", "גוש השינוי במתכונת 2026"], coalition: ["Today's government", "הממשלה הנוכחית"], coalition_raam: ["Government and Ra'am", "הממשלה עם רע״ם"],
    coalition_arab: ["Government and both Arab lists", "הממשלה עם שתי הרשימות הערביות"]};
  /* the simulations of the next election (src/build_outlook.py), fetched once: {ids, n, seats, share}, a row of ids.length per simulation */
  let simsP = null, SIMS = null;
  const sims = () => simsP || (simsP = fetch("data/next-simulations.bin").then(r => { if (!r.ok) throw new Error(r.status); return r.arrayBuffer(); }).then(b => {
    const u = new Uint8Array(b), i = u.indexOf(10), h = JSON.parse(new TextDecoder().decode(u.subarray(0, i))), m = h.n * h.ids.length;
    return SIMS = {...h, seats: u.subarray(i + 1, i + 1 + m), share: new Uint16Array(b.slice(i + 1 + m))}; }));
  function chanceNext(names){
    const at = names.map(n => SIMS.ids.indexOf(E.lists[n].id)), k = SIMS.ids.length, t = new Uint8Array(SIMS.n);
    for (let i = 0; i < SIMS.n; i++) at.forEach(j => { t[i] += SIMS.seats[i * k + j]; });
    const p = t.reduce((a, x) => a + (x >= 61), 0) / SIMS.n, q = t.sort();
    return {p, lo: q[Math.floor(.05 * (SIMS.n - 1))], hi: q[Math.ceil(.95 * (SIMS.n - 1))]};
  }
  function builder(box, o){
    const of = s => Object.keys(E.lists).filter(n => n in E.states[s].lists);
    const bloc = (s, b) => of(s).filter(n => E.lists[n].bloc === b);
    const presets = s => s === "next"
      ? Object.keys(GROUPS).map(k => [L(...GROUPS[k]), E.states.next.groups[k][0]])
      : [[L("Netanyahu's bloc", "גוש נתניהו"), bloc(s, "nb")], [L("Change bloc", "גוש השינוי"), bloc(s, "anti")], [L("Change bloc and Ra'am", "גוש השינוי עם רע״ם"), [...bloc(s, "anti"), "Ra'am"]]];
    let cur = o.state || "forecast", sel = new Set(presets(cur)[cur === "next" ? 4 : 1][1]);
    // ?c=forecast.likud.shas opens a coalition someone shared; it is read once and leaves the address
    const got = (new URLSearchParams(location.search).get("c") || "").split(".");
    if (STATES.includes(got[0])) { cur = got[0]; sel = new Set(got.slice(1).map(i => byId[i]).filter(n => n in E.states[cur].lists));
      const u = new URL(location.href); u.searchParams.delete("c"); try { history.replaceState(history.state, "", u.pathname + u.search + u.hash); } catch (e) {} }
    box.innerHTML = `<div class="cb-ctl"><div class="seg" role="group" aria-label="${L("Which seats to add up", "לפי מה לספור מנדטים")}">${STATES.map(s =>
        `<button type="button" data-s="${s}">${s === "forecast" ? L("2026 forecast", "תחזית 2026") : s === "result" ? L("2026 result", "תוצאות 2026") : L("Next election", "הבחירות הבאות")}</button>`).join("")}</div></div>
      <div class="cb-out" aria-live="polite"><b></b><span></span></div>
      <div class="cb-track"><div class="cb-61" style="inset-inline-start:${100 * 61 / 120}%"><span>61</span></div></div>
      <p class="cb-note cb-odds"></p><div class="cb-ctl" style="margin-top:28px"><div class="cb-pre"></div></div>
      <div class="cb-lists"></div><div class="cb-share"></div><div class="cb-more"></div>`;
    const track = box.querySelector(".cb-track"), put = strip(track, 120, {pick: n => { sel.delete(n); draw(); }});
    const items = () => Object.keys(E.lists).filter(n => sel.has(n) && (E.states[cur].lists[n] || [0])[0]).map(n => ({k: n, l: E.lists[n], v: E.states[cur].lists[n][0], title: name(n)}));
    share(box.querySelector(".cb-share"), {
      url: () => address(here(), {c: [cur, ...[...sel].map(n => E.lists[n].id)].join(".")}, "builder"),
      card: () => { const t = items().reduce((a, i) => a + i.v, 0); return {items: items(),
        title: t >= 61 ? L(`This coalition has ${t} seats, a majority`, `לקואליציה הזאת ${t} מנדטים, ויש לה רוב`) : L(`This coalition has ${t} seats, ${61 - t} short of a majority`, `לקואליציה הזאת ${t} מנדטים, ${61 - t} פחות מרוב`),
        sub: and([...sel].map(name)), foot: box.querySelector(`.seg [data-s="${cur}"]`).textContent}; }});
    function lists(){
      box.querySelector(".cb-lists").innerHTML = ["nb", "anti", "arab", "una"].map(b => { const m = bloc(cur, b); if (!m.length) return "";
        return `<div><h3>${L(...BLOCS[b])}</h3>${m.sort((x, y) => E.states[cur].lists[y][0] - E.states[cur].lists[x][0]).map(n =>
          `<button type="button" class="cb-l" data-n="${n.replace(/"/g, "&quot;")}" style="--c:${E.lists[n].col}"><i></i>${name(n)}<em>${E.states[cur].lists[n][0]}</em></button>`).join("")}</div>`; }).join("");
      box.querySelector(".cb-pre").innerHTML = presets(cur).map((p, i) => `<button type="button" data-i="${i}">${p[0]}</button>`).join("") + `<button type="button" data-i="-1">${L("Clear", "ניקוי")}</button>`;
      box.querySelectorAll(".seg button").forEach(b => b.setAttribute("aria-pressed", b.dataset.s === cur));
    }
    function draw(still){
      const m = items(), x = m.reduce((a, i) => a + i.v, 0); put(m, still);
      box.querySelectorAll(".cb-l").forEach(b => b.setAttribute("aria-pressed", sel.has(b.dataset.n)));
      box.querySelector(".cb-out b").textContent = x;
      box.querySelector(".cb-out span").innerHTML = !sel.size ? L("seats. Pick lists below to build a coalition.", "מנדטים. בחרו רשימות למטה כדי להרכיב קואליציה.")
        : x === 61 ? L("seats, exactly a majority", "מנדטים, רוב דחוק") : x > 61 ? L(`seats, ${x - 61} more than a majority needs`, `מנדטים, ${num(x - 61)} מעל הדרוש לרוב`)
        : L(`seats, ${61 - x} short of a majority`, `מנדטים. חסרים ${num(61 - x)} לרוב`);
      const odds = box.querySelector(".cb-odds"), names = [...sel], c = !names.length ? null : cur === "next" ? (SIMS ? chanceNext(names) : published(names)) : o.chance && o.chance(cur, names);
      if (cur === "next" && !SIMS && !simsP) sims().then(() => draw(true), () => {});
      odds.innerHTML = cur === "result" ? L("Seats as certified in October 2026.", "המנדטים לפי התוצאות הרשמיות של בחירות אוקטובר 2026.")
        : c ? L(`This adds up the central counts. Across the simulations the coalition reaches 61 in <b>${p100(c.p)}</b>`, `זהו סכום המנדטים בתחזית. הקואליציה הזאת מגיעה ל־${num(61)} ב־<b>${num(p100(c.p))}</b>`)
            + (c.lo != null ? L(` of them, and 90% of its totals fall between ${rng(c.lo, c.hi)} seats.`, ` מהסימולציות, וב־${num("90%")} מהן יש לה ${rng(c.lo, c.hi)} מנדטים.`) : L(" of them.", " מהסימולציות."))
        : !names.length ? "" : cur === "next"
          ? L("This adds up the central counts.", "זהו סכום המנדטים בתחזית.")
          : L(`This adds up the central counts. For the chance that a coalition reaches 61, use <a href="index.html#builder">the 2026 builder</a>, which has the simulations.`, `זהו סכום המנדטים בתחזית. כדי לראות מה הסיכוי של קואליציה להגיע ל־61, עברו ל<a href="index.html#builder">מחשבון הקואליציות של 2026</a>, שמבוסס על הסימולציות.`);
      if (o.more) o.more(box.querySelector(".cb-more"), cur, names, c);
    }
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
    lists(); draw(true);
  }

  const page = document.querySelector(".sitenav a[aria-current]");
  keepPlace(page ? page.dataset.nav : null);
  if (document.body.dataset.era) era(document.body.dataset.era, true);
  return {E, L, he, num, rng, p100, day, name, and, esc, col, byId, BLOCS, inState, here, address, views, board, builder, strip, blocRows, share, sims, era, controls};
})();
