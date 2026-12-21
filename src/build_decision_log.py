"""Render docs/priors_dossier.md as output/site/decision-log.html, a supporting
page published with the forecast so that every citation of the model's own
measurements ("decision log, s.43") links to the exact section.

The markdown is embedded verbatim and rendered client-side by marked
(cdnjs, pinned version); every "## N." heading gets the stable anchor #sN.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "priors_dossier.md"
OUT = ROOT / "output" / "site" / "decision-log.html"

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Decision log | The Knesset Model</title>
<meta name="theme-color" content="#17263f">
__EN_ICON__
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="__EN_FONTS__">
<style>
/* Design tokens: copied at build time from site/template.html (the main site). */
__EN_TOKENS__
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);-webkit-font-smoothing:antialiased}
a{color:var(--ink)}
.cols{display:grid;grid-template-columns:300px minmax(0,1fr);gap:0 72px;padding-top:56px}
.toc{position:sticky;top:64px;align-self:start;max-height:calc(100vh - 64px);overflow:auto;padding:12px 0 24px}
.toc input{width:100%;border:0;background:var(--card);color:var(--ink);padding:11px 14px;font:400 16px/1.3 "IBM Plex Sans","IBM Plex Sans Hebrew",sans-serif}
.toc p{margin:10px 0;font-size:14px;color:var(--muted)}
.toc a{display:block;padding:8px 0;border-top:1px solid var(--rule);font-size:14.5px;line-height:1.35;text-decoration:none;color:var(--ink2)}
.toc a:hover,.toc a.on{color:var(--ink)}.toc a.on{font-weight:500}
#log{max-width:80ch;min-width:0;overflow-wrap:anywhere}
#log > h1:first-child{display:none}
#log h2{font-size:clamp(22px,2.3vw,28px);line-height:1.2;letter-spacing:-.018em;border-top:1px solid var(--rule);padding-top:40px;margin:56px 0 16px;scroll-margin-top:48px}
#log h2:target{background:linear-gradient(color-mix(in srgb,var(--accent) 12%,transparent),color-mix(in srgb,var(--accent) 12%,transparent)) no-repeat 0 100%/100% calc(100% - 32px)}
#log h3{font-size:18px;margin:28px 0 8px}
code{font:14px "IBM Plex Mono",ui-monospace,monospace;background:var(--hit);padding:1px 4px}
pre{overflow-x:auto;background:var(--card);padding:16px}pre code{background:none;padding:0}
table{border-collapse:collapse;font-size:15px;display:block;overflow-x:auto;max-width:100%}
#log th,#log td{padding:8px 14px 8px 0;text-align:left;vertical-align:top}
blockquote{margin:0;padding:2px 0 2px 20px;border-left:1px solid var(--muted);color:var(--ink2)}
@media(max-width:900px){.cols{grid-template-columns:minmax(0,1fr);padding-top:32px}.toc{position:static;max-height:300px;margin-bottom:24px}}
/*__SHELL_CSS__*/
</style>
</head>
<body>
<!--__SHELL_HEADER__-->
<main id="main" class="wrap">
<div class="pagehead"><h1>Decision log</h1>
<p class="lead">Every parameter and modelling decision behind the forecast, with the measurements that justified it, in the
order they were made. The site cites a section as "decision log, s.N". The log is kept in English.</p></div>
<div class="cols"><nav class="toc" aria-label="Sections"><input id="find" type="search" placeholder="Find a decision" aria-label="Find a decision"><p id="hits" role="status"></p><div id="toc"></div></nav>
<div id="log">Loading...</div></div>
</main>
<!--__SHELL_FOOTER__-->
<!--__SHELL_JS__-->
<script src="https://cdnjs.cloudflare.com/ajax/libs/marked/4.3.0/marked.min.js"></script>
<script>
const MD = __MD__;
const $ = id => document.getElementById(id), el = $("log"), root = document.documentElement;
// the log is one language: Hebrew readers get the menu in Hebrew and the text left to right
const he = root.lang === "he"; root.dir = "ltr";
try {
  el.innerHTML = marked.parse(MD, {mangle:false, headerIds:false});
} catch (e) {
  el.textContent = MD;
}
// a section is its heading and everything up to the next one, so the search can hide it whole
const secs = [];
[...el.querySelectorAll("h2")].forEach(h => {
  const m = h.textContent.match(/^(\\d+)\\./);
  if (m) h.id = "s" + m[1];
  const parts = [h]; for (let n = h.nextElementSibling; n && n.tagName !== "H2"; n = n.nextElementSibling) parts.push(n);
  const a = document.createElement("a"); a.textContent = h.textContent; if (h.id) a.href = "#" + h.id;
  $("toc").append(a);
  secs.push({h, a, parts, text: parts.map(p => p.textContent).join(" ").toLowerCase()});
});
$("find").addEventListener("input", ev => {
  const words = ev.target.value.toLowerCase().split(/\\s+/).filter(Boolean); let n = 0;
  secs.forEach(s => { const on = words.every(w => s.text.includes(w)); n += on; s.a.hidden = !on; s.parts.forEach(p => { p.hidden = !on; }); });
  $("hits").textContent = words.length ? n + " of " + secs.length + " sections" : "";
});
if (window.IntersectionObserver) { const io = new IntersectionObserver(es => es.forEach(e => { if (!e.isIntersecting) return;
    secs.forEach(s => s.a.classList.toggle("on", s.h === e.target)); }), {rootMargin: "-64px 0px -70% 0px"}); secs.forEach(s => io.observe(s.h)); }
el.querySelectorAll("a[href^='http']").forEach(a => a.rel = "noopener");
$("foot-l").textContent = "Rendered from docs/priors_dossier.md as of __ASOF__.";
$("langbtn").textContent = he ? "English" : "עברית";
$("langbtn").onclick = () => { try { localStorage.setItem("klang", he ? "en" : "he"); } catch (e) {} location.search = ""; };
const dark = () => (root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
const lab = () => { $("themebtn").textContent = $("themebtn").title = he ? (dark() ? "מצב בהיר" : "מצב כהה") : (dark() ? "Light" : "Dark"); };
lab();
$("themebtn").onclick = () => { const n = dark() ? "light" : "dark"; root.dataset.theme = n; root.style.colorScheme = n;
  try { localStorage.setItem("ktheme", n); } catch (e) {} lab(); };
if (location.hash) { const t = $(location.hash.slice(1)); if (t) t.scrollIntoView(); }
</script>
</body>
</html>
"""


def as_of() -> str:
    """The date the log last changed: its last commit, or the file's own date outside git."""
    out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(SRC)], cwd=ROOT, capture_output=True, text=True)
    return out.stdout.strip() or dt.date.fromtimestamp(SRC.stat().st_mtime).isoformat()


def render(md: str, asof: str) -> str:
    import election_night as en
    import site_shell
    lex, page = en.site_lexicon(), PAGE
    for k in ("tokens", "fonts", "icon"):
        page = page.replace(f"__EN_{k.upper()}__", lex[k])
    page = site_shell.fill(page, "decision-log").replace("__ASOF__", asof)
    return page.replace("__MD__", json.dumps(md, ensure_ascii=False).replace("</", "<\\/"))


def main() -> None:
    md = SRC.read_text(encoding="utf-8")
    html = render(md, as_of())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(html)//1024} KB, {md.count(chr(10)+'## ')} sections)")


if __name__ == "__main__":
    main()
