"""What every page of the site shares: the header with the election switch, the
menu, the footer, and the two interactive parts that cover both elections.

A page template carries four placeholders and fill() replaces them:

    /*__SHELL_CSS__*/        site/shared.css, last in the page's own <style>
    <!--__SHELL_HEADER__-->  the header, with this page marked in the menu
    <!--__SHELL_FOOTER__-->  the footer
    <!--__SHELL_JS__-->      site/shared.js (object KM), before the page script

The ballot board and the coalition builder (site/shared.js) show one set of
lists in up to three states: the 2026 forecast as frozen, the 2026 result and
the forecast for the next election. elections() assembles those from the
committed page payloads (site_data.json, scorecard.json, election-night.json,
next.json); it computes no forecast number of its own. index.html and
next.html embed them, so rebuild both when any of the four changes
(tests/test_site_shell.py fails while a page is stale).
"""
from __future__ import annotations   # the venv is Python 3.9

import html
import json
import re
from pathlib import Path

import election_night as en

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT_DIR = ROOT / "output" / "site"
REPO = "https://github.com/idoherling/2026_Election_Model"

# (key, English, Hebrew, address). A page of index.html or next.html is an address
# with a hash: their own scripts turn it into a view.
NAV = {
    "2026": [
        ("overview", "Overview", "סקירה", "index.html"),
        ("seats", "Seats", "מנדטים", "index.html#seats"),
        ("government", "Government", "ממשלה", "index.html#government"),
        ("builder", "Builder", "בונה קואליציות", "index.html#builder"),
        ("record", "Record", "ביצועי עבר", "index.html#record"),
        ("scorecard", "Scorecard", "כרטיס הציונים", "scorecard.html"),
        ("insights", "Insights", "תובנות", "insights.html"),
        ("method", "Method", "מתודולוגיה", "index.html#page:method"),
    ],
    "next": [
        ("overview", "Overview", "סקירה", "next.html"),
        ("seats", "Seats", "מנדטים", "next.html#seats"),
        ("builder", "Builder", "בונה קואליציות", "next.html#builder"),
        ("polls", "Polls", "סקרים", "next.html#polls"),
        ("model", "How it works", "איך זה עובד", "next.html#model"),
    ],
}
ERAS = [("2026", "2026 election", "בחירות 2026", "index.html"),
        ("next", "Next election", "הבחירות הבאות", "next.html")]
FOOT_EXTRA = [
    ("Election night", "ליל הבחירות", "election-night.html"),
    ("Poll ledger", "יומן הסקרים", "index.html#polls"),
    ("Decision log", "יומן ההחלטות", "decision-log.html"),
    ("Code and data on GitHub", "הקוד והנתונים ב־GitHub", REPO),
]
# page -> (election, menu item marked as current)
PAGES = {
    "index": ("2026", "overview"), "next": ("next", "overview"),
    "scorecard": ("2026", "scorecard"), "insights": ("2026", "insights"),
    "election-night": ("2026", None), "decision-log": (None, None),
}
# the pages whose own script moves between views: links to them stay inside the page
OWN = {"index": "index.html", "next": "next.html"}

MARK = ('<svg class="mark" viewBox="0 0 32 20" width="32" height="20" aria-hidden="true">'
        '<path d="M0 20a16 16 0 0 1 32 0H22a6 6 0 0 0-12 0z" fill="currentColor"/></svg>')


def both(e: str, h: str) -> str:
    """A label in both languages; shared.css shows the one the page is in."""
    return f'<span class="t2" lang="en">{html.escape(e)}</span><span class="t2" lang="he" dir="rtl">{html.escape(h)}</span>'


def _href(page: str, href: str) -> str:
    own = OWN.get(page)
    if own and href == own:
        return "#overview"
    if own and href.startswith(own + "#"):
        return href[len(own):]
    return href


def _first(page: str) -> str:
    """Runs before anything is painted: the reader's language and theme, and on index.html and
    next.html the view the address asks for, so no page flashes in the wrong one first."""
    own = OWN.get(page)
    views = {h[len(own):]: k for era in NAV.values() for k, _, _, h in era if own and h.startswith(own + "#")}
    return ("<script>(function(d){try{var l=/[?&]lang=(he|en)/.exec(location.search),"
            'l=l?l[1]:localStorage.getItem("klang"),t=localStorage.getItem("ktheme");'
            'if(l==="he"){d.lang="he";d.dir="rtl"}'
            'if(t==="dark"||t==="light"){d.dataset.theme=t;d.style.colorScheme=t}}catch(e){}'
            + (f"document.body.dataset.pg=({json.dumps(views)})[location.hash]||\"overview\"" if own else "")
            + "})(document.documentElement)</script>\n"
            + ("<noscript><style>main > [data-pg]{display:block !important}</style></noscript>\n" if own else ""))


def header(page: str) -> str:
    era, current = PAGES[page]
    eras = "".join(
        f'<a href="{_href(page, h)}" data-era="{k}"{" aria-current=" + chr(34) + "true" + chr(34) if k == era else ""}>'
        f"{both(e, t)}</a>" for k, e, t, h in ERAS)
    items = "".join(
        f'<a href="{_href(page, h)}" data-nav="{k}"{" aria-current=" + chr(34) + "page" + chr(34) if k == current else ""}>'
        f"{both(e, t)}</a>" for k, e, t, h in NAV[era or "2026"])
    return (
        _first(page) + '<header class="site"><div class="topbar">\n'
        f'<a class="brand" href="{_href(page, "index.html")}">{MARK}{both("The Knesset Model", "מודל הכנסת")}</a>\n'
        f'<nav class="era" aria-label="Election">{eras}</nav>\n'
        f'<nav class="sitenav" id="sitenav" aria-label="Pages">{items}</nav>\n'
        '<div class="tools"><button id="langbtn" type="button"></button>'
        '<button id="themebtn" type="button"></button>'
        '<button id="menubtn" type="button" aria-expanded="false" aria-controls="sitenav">'
        f'{both("Menu", "תפריט")}</button></div>\n'
        "</div></header>")


def footer(page: str) -> str:
    def col(e: str, h: str, links) -> str:
        return (f"<div><h2>{both(e, h)}</h2><ul>"
                + "".join(f'<li><a href="{_href(page, u)}"'
                          + (' target="_blank" rel="noopener"' if u.startswith("http") else "")
                          + f">{both(a, b)}</a></li>" for a, b, u in links) + "</ul></div>")
    return (
        '<footer class="sitefoot"><div class="wrap">'
        + col("2026 election", "בחירות 2026", [n[1:] for n in NAV["2026"] if n[0] != "method"])
        + col("Next election", "הבחירות הבאות", [n[1:] for n in NAV["next"]])
        + col("How it is built", "איך זה בנוי", [NAV["2026"][-1][1:]] + FOOT_EXTRA)
        + '<div class="colophon"><p id="foot-l"></p><p id="foot-r"></p>'
        + f'<p>{both("Built by Ido Herling", "נבנה על ידי עידו הרלינג")}</p></div>'
        "</div></footer>")


# ---------------------------------------------------------------- the three states
# next-model id -> the name index.html uses for the same list
NEXT_NAME = {
    "likud": "Likud", "yashar": "Yashar", "joint_list": "Balad + Hadash-Ta'al", "democrats": "The Democrats",
    "raam": "Ra'am", "yisrael_beytenu": "Yisrael Beytenu", "otzma": "Otzma Yehudit", "utj": "United Torah Judaism",
    "shas": "Shas", "rzp": "Religious Zionist Party", "zionist_home": "Reservists – Economic Party",
    "amcha_yisrael": "Amcha Yisrael", "bennett_2026": "Bennett 2026", "yesh_atid": "Yesh Atid",
}
# one order for every state, so a list keeps its place when the board changes
ORDER = ["Likud", "Shas", "United Torah Judaism", "Otzma Yehudit", "Religious Zionist Party", "Amcha Yisrael",
         "Yashar", "Bennett 2026 + Yesh Atid", "Bennett 2026", "Yesh Atid", "The Democrats", "Yisrael Beytenu",
         "Balad + Hadash-Ta'al", "Ra'am", "Reservists – Economic Party"]
# names short enough for a slip
SLIP = {
    "Likud": ("Likud", "הליכוד"), "Shas": ("Shas", "ש״ס"), "United Torah Judaism": ("UTJ", "יהדות התורה"),
    "Otzma Yehudit": ("Otzma", "עוצמה"), "Religious Zionist Party": ("Rel. Zionism", "הציונות הדתית"),
    "Amcha Yisrael": ("Amcha", "עמך"), "Yashar": ("Yashar", "ישר"), "Bennett 2026 + Yesh Atid": ("Together", "ביחד"),
    "Bennett 2026": ("Bennett", "בנט"), "Yesh Atid": ("Yesh Atid", "יש עתיד"),
    "The Democrats": ("Democrats", "הדמוקרטים"), "Yisrael Beytenu": ("Y. Beytenu", "ישראל ביתנו"),
    "Balad + Hadash-Ta'al": ("Joint List", "המשותפת"), "Ra'am": ("Ra'am", "רע״ם"),
    "Reservists – Economic Party": ("Reservists", "המילואימניקים"),
}
FULL = {"Bennett 2026": ("Bennett 2026", "בנט 2026"), "Yesh Atid": ("Yesh Atid", "יש עתיד"),
        "United Torah Judaism": ("United Torah Judaism", "יהדות התורה"),
        "Religious Zionist Party": ("Religious Zionism", "הציונות הדתית")}
LIKE = {"Bennett 2026": "Bennett 2026 + Yesh Atid", "Yesh Atid": "Bennett 2026 + Yesh Atid"}


def _read(name: str) -> dict:
    return json.loads((OUT_DIR / name).read_text(encoding="utf-8"))


def elections() -> dict:
    """The lists and the states the board and the builder switch between."""
    site, card, night, nxt = (_read(f) for f in
                              ("site_data.json", "scorecard.json", "election-night.json", "next.json"))
    lex = en.site_lexicon()
    # the light-theme party colours: a slip is white paper in both themes
    light = dict(re.findall(r"--p-([a-z]+):(#[0-9A-Fa-f]{6})", lex["tokens"].split("}")[0]))
    lists = {}
    for n in ORDER:
        like = LIKE.get(n, n)
        full = FULL.get(n) or (lex["SHORT"].get(n, n), lex["HE_PARTY"].get(n, n))
        lists[n] = {"en": full[0], "he": full[1], "slip": SLIP[n], "bloc": lex["BLOC"][like],
                    "let": "" if n in LIKE else lex["HEB"].get(n, ""),
                    "col": light.get(lex["PVAR"].get(like, ""), "#8a867d")}

    frozen = {p["name"]: [p["seats"], p["lo"], p["hi"]] for p in site["parties"] if p["name"] in lists}
    won, votes, valid = card["result"]["seats"], card["result"]["votes"], card["result"]["valid"]
    ref = {b["key"]: b["ref"] for b in night["blocs"]}
    actual = {b["key"]: b["raw"] for b in night["blocs"]}
    row = lambda r, p=None: [r["central"], r["lo"], r["hi"], r.get("p61") if p is None else p]
    g = nxt["next"]["groups"]
    official = next(m for m in card["scores"]["models"] if m["id"] == "official")["summary"]
    states = {
        "forecast": {"date": site["asof"], "lists": frozen,
                     "blocs": {k: row(ref[k]) for k in ("nb", "anti", "arab")}},
        "result": {"date": card["frozen"]["payload"]["election_day"],
                   "lists": {n: [won[n]] for n in frozen if n in won},
                   "blocs": {k: [actual[k], ref[k]["lo"], ref[k]["hi"], None] for k in ("nb", "anti", "arab")},
                   "url": card["result"]["source"]["url"]},
        "next": {"date": nxt["as_of"], "due": nxt["scheduled"], "government": nxt["links"]["government"],
                 "lists": {NEXT_NAME[r["id"]]: [r["central"], r["lo"], r["hi"]] for r in nxt["next"]["lists"]},
                 "blocs": {"nb": row(g["bloc_2026"]), "anti": row(g["change_2026"]), "arab": row(g["arab"])},
                 "p": {"right": g["right"]["p61"], "raam": g["coalition_raam"]["p61"]},
                 # the only coalitions whose chance of 61 the next model published
                 "groups": {k: [[NEXT_NAME[i] for i in ids], g[k]["p61"]] for k, ids in nxt["groups"].items()}},
    }
    return {
        "lists": lists, "states": states, "ids": NEXT_NAME,
        # each list's share of the valid vote, for the threshold chart
        "share": {n: round(100 * v / valid, 2) for n, v in votes.items() if v},
        "score": {"covered": round(official["coverage"] * official["n"]), "graded": official["n"],
                  "miss": next(r for r in card["polls"]["rows"] if r["kind"] == "model")["err"],
                  "polls": card["polls"]["average"]["err"]},
    }


def fill(tpl: str, page: str) -> str:
    """The template with its shell placeholders filled for this page."""
    css = (SITE / "shared.css").read_text(encoding="utf-8").strip()
    js = (SITE / "shared.js").read_text(encoding="utf-8").strip()
    data = "null"
    if page in OWN:
        data = json.dumps(elections(), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    for key, value in (("/*__SHELL_CSS__*/", css), ("<!--__SHELL_HEADER__-->", header(page)),
                       ("<!--__SHELL_FOOTER__-->", footer(page)),
                       ("<!--__SHELL_JS__-->", "<script>\n" + js.replace("__ELECTIONS__", data) + "\n</script>")):
        if key not in tpl:
            raise ValueError(f"{page}: placeholder {key} missing from the template")
        tpl = tpl.replace(key, value)
    return tpl
