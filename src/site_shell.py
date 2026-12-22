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
next.json); it computes no forecast number of its own. index.html, next.html,
parties.html and calculator.html embed them, so rebuild those when any of the
four changes (tests/test_site_shell.py fails while a page is stale).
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
        ("overview", "Overview", "ראשי", "index.html"),
        ("seats", "Seats", "מנדטים", "index.html#seats"),
        ("government", "Government", "ממשלה", "index.html#government"),
        ("parties", "Parties", "מפלגות", "parties.html"),
        ("builder", "Coalition builder", "הרכיבו קואליציה", "index.html#builder"),
        ("calculator", "Seat calculator", "מחשבון מנדטים", "calculator.html"),
        ("simulations", "Ask the simulations", "בדיקת תרחישים", "index.html#simulations"),
        ("play", "Beat the model", "נצחו את המודל", "play.html"),
        ("scorecard", "Scorecard", "התחזית במבחן", "scorecard.html"),
        ("insights", "Insights", "לקחים", "insights.html"),
        ("towns", "Town by town", "יישוב אחר יישוב", "towns.html"),
        ("flows", "Where voters went", "לאן עברו הקולות", "flows.html"),
        ("method", "How it works", "איך זה עובד", "index.html#page:method"),
        ("record", "Track record", "המודל בבחירות קודמות", "index.html#record"),
        ("data", "Data downloads", "הורדת נתונים", "data.html"),
    ],
    "next": [
        ("overview", "Overview", "ראשי", "next.html"),
        ("seats", "Seats", "מנדטים", "next.html#seats"),
        ("government", "Government", "ממשלה", "government.html"),
        ("parties", "Parties", "מפלגות", "parties.html?e=next"),
        ("builder", "Coalition builder", "הרכיבו קואליציה", "next.html#builder"),
        ("calculator", "Seat calculator", "מחשבון מנדטים", "calculator.html?e=next"),
        ("simulations", "Ask the simulations", "בדיקת תרחישים", "lab.html"),
        ("mergers", "Mergers and splits", "חיבורים ופיצולים", "lab.html#mergers"),
        ("play", "Beat the model", "נצחו את המודל", "play.html?e=next"),
        ("polls", "Polls", "סקרים", "next.html#polls"),
        ("model", "How it works", "איך זה עובד", "next.html#model"),
    ],
}
# addresses that are not a page of their own menu
EXTRA = [
    ("night", "Election night", "ליל הבחירות", "election-night.html"),
    ("ledger", "Poll ledger", "מאגר הסקרים", "index.html#polls"),
    ("log", "Decision log", "יומן החלטות", "decision-log.html"),
    ("code", "Code and data on GitHub", "הקוד והנתונים ב־GitHub", REPO),
]
TOOLS, METHOD, RESULTS = ("Tools", "כלים"), ("Method", "שיטה"), ("Results", "תוצאות")
# how the header lays those out: a key is a link, a pair is a group that opens
MENU = {
    "2026": ["overview", "seats", "government", "parties", (RESULTS, ["scorecard", "insights", "towns", "flows"]),
             (TOOLS, ["builder", "calculator", "simulations", "play"]), (METHOD, ["method", "record", "ledger", "data", "log"])],
    "next": ["overview", "seats", "government", "parties", (TOOLS, ["builder", "calculator", "simulations", "mergers", "play"]),
             "polls", "model"],
}
# one line on what each address holds: under the links of a group, and in the search
ABOUT = {
    "overview": ("The Knesset by bloc: forecast, result, next election", "הכנסת לפי גושים: תחזית, תוצאות והבחירות הבאות"),
    "seats": ("Every list's range beside what it won", "מה חזינו לכל רשימה ומה היא קיבלה"),
    "government": ("Which governments the simulations led to", "אילו ממשלות יצאו מהסימולציות"),
    "parties": ("Polls, forecast, result and outlook for each list", "הסקרים, התחזית והתוצאות של כל רשימה"),
    "builder": ("Add up lists until they reach 61", "חברו רשימות עד שתגיעו ל־61"),
    "calculator": ("Move votes, change the rules, see the seats", "הזיזו קולות, שנו כללים וראו איך זה משפיע על המנדטים"),
    "simulations": ("Set conditions and see what follows", "מה קורה אם… קבעו תנאי וראו את ההשלכות"),
    "mergers": ("Join, split or add lists and see the new odds", "חברו או פצלו רשימות וראו איך משתנים הסיכויים"),
    "play": ("Make your own forecast and get a score", "נסו לחזות בעצמכם וקבלו ציון"),
    "towns": ("How every town voted, 2019 to 2026", "איך הצביעו בכל יישוב, מ־2019 עד 2026"),
    "flows": ("How votes moved from 2022 to 2026", "איך זזו הקולות בין 2022 ל־2026"),
    "scorecard": ("The forecast graded against the result", "התחזית מול התוצאות"),
    "insights": ("Ten things the forecast learned", "עשרה דברים שלמדנו מהתחזית"),
    "method": ("The model, step by step", "המודל, שלב אחר שלב"),
    "record": ("The model on the eight elections before 2026", "איך המודל היה מצליח בשמונה מערכות הבחירות שלפני 2026"),
    "data": ("Every table on the site as a CSV file", "כל הטבלאות באתר, בקובצי CSV"),
    "polls": ("The polls since the election", "הסקרים מאז הבחירות"),
    "model": ("How the next-election forecast is made", "איך בנויה התחזית לבחירות הבאות"),
    "night": ("The live count, as it was read on the night", "ספירת הקולות, כפי שהתעדכנה באותו לילה"),
    "ledger": ("Every poll of the campaign, with its source", "כל הסקרים של מערכת הבחירות, עם המקורות"),
    "log": ("Every modelling decision and its measurements", "כל החלטה בבניית המודל והנתונים שמאחוריה"),
}
# the same menu item about the other election
ABOUT_NEXT = {
    "seats": ("Every list's range at the next election", "טווח המנדטים של כל רשימה בבחירות הבאות"),
    "government": ("Will it last, and who forms the next one", "כמה זמן תחזיק, ומי ירכיב את הבאה"),
}
ERAS = [("2026", "2026 election", "בחירות 2026", "index.html"),
        ("next", "Next election", "הבחירות הבאות", "next.html")]
# page -> (election, menu item marked as current)
PAGES = {
    "index": ("2026", "overview"), "next": ("next", "overview"),
    "scorecard": ("2026", "scorecard"), "insights": ("2026", "insights"),
    "election-night": ("2026", None), "decision-log": (None, "log"),
    "parties": ("2026", "parties"), "calculator": ("2026", "calculator"), "data": ("2026", "data"),
    "towns": ("2026", "towns"), "flows": ("2026", "flows"), "play": ("2026", "play"),
    "government": ("next", "government"), "lab": ("next", "simulations"),
}
# the pages whose own script moves between views: links to them stay inside the page
OWN = {"index": "index.html", "next": "next.html"}
# the pages that cover both elections at one address: ?e=next is the next one
BOTH = {"parties": "parties.html", "calculator": "calculator.html", "play": "play.html"}
# pages about one election that also show the lists: they carry the same data as the two above
LISTS_ON = ("government", "lab")

MARK = ('<svg class="mark" viewBox="0 0 32 20" width="32" height="20" aria-hidden="true">'
        '<path d="M0 20a16 16 0 0 1 32 0H22a6 6 0 0 0-12 0z" fill="currentColor"/></svg>')


def both(e: str, h: str) -> str:
    """A label in both languages; shared.css shows the one the page is in."""
    return f'<span class="t2" lang="en">{html.escape(e)}</span><span class="t2" lang="he" dir="rtl">{html.escape(h)}</span>'


def about_page(k: str, era: str) -> tuple:
    return ABOUT_NEXT.get(k, ABOUT[k]) if era == "next" else ABOUT[k]


def _href(page: str, href: str) -> str:
    own = OWN.get(page)
    if own and href == own:
        return "#overview"
    if own and href.startswith(own + "#"):
        return href[len(own):]
    return href


def _first(page: str) -> str:
    """Runs before anything is painted: the reader's language and theme, on index.html and next.html
    the view the address asks for, and on a page for both elections which one it asks for, so no page
    flashes in the wrong state first. A language in the address is kept for the pages that follow."""
    own = OWN.get(page)
    views = {h[len(own):]: k for era in NAV.values() for k, _, _, h in era if own and h.startswith(own + "#")}
    return ("<script>(function(d){try{var l=/[?&]lang=(he|en)/.exec(location.search);"
            'if(l)localStorage.setItem("klang",l[1]);'
            'l=l?l[1]:localStorage.getItem("klang");var t=localStorage.getItem("ktheme");'
            'if(l==="he"){d.lang="he";d.dir="rtl"}'
            'if(t==="dark"||t==="light"){d.dataset.theme=t;d.style.colorScheme=t}}catch(e){}'
            + (f"document.body.dataset.pg=({json.dumps(views)})[location.hash]||\"overview\"" if own else "")
            + ('document.body.dataset.era=/[?&]e=next/.test(location.search)?"next":"2026"' if page in BOTH else "")
            + "})(document.documentElement)</script>\n"
            + ("<noscript><style>main > [data-pg]{display:block !important}</style></noscript>\n" if own else ""))


def _menu(page: str, era: str, current) -> str:
    at = {k: (e, t, h) for k, e, t, h in EXTRA + NAV[era]}

    def link(k: str, about: bool = False) -> str:
        e, t, h = at[k]
        return (f'<a href="{_href(page, h)}" data-nav="{k}"{" aria-current=" + chr(34) + "page" + chr(34) if k == current else ""}>'
                + (f"<b>{both(e, t)}</b><small>{both(*about_page(k, era))}</small>" if about else both(e, t)) + "</a>")
    return "".join(
        link(m) if isinstance(m, str) else
        f'<div class="grp"><button type="button" aria-expanded="false">{both(*m[0])}</button>'
        f'<div class="sub">{"".join(link(k, True) for k in m[1])}</div></div>' for m in MENU[era])


def header(page: str) -> str:
    era, current = PAGES[page]
    eras = "".join(
        f'<a href="{_href(page, h)}" data-era="{k}"{" aria-current=" + chr(34) + "true" + chr(34) if k == era else ""}>'
        f"{both(e, t)}</a>" for k, e, t, h in ERAS)
    # a page for both elections carries both menus; shared.css shows the one its address asks for
    items = ("".join(f'<div class="set" data-for="{e}">{_menu(page, e, current)}</div>' for e in NAV)
             if page in BOTH else _menu(page, era or "2026", current))
    return (
        _first(page) + '<header class="site"><div class="topbar">\n'
        f'<a class="brand" href="{_href(page, "index.html")}">{MARK}{both("The Knesset Model", "מודל הכנסת")}</a>\n'
        f'<nav class="era" aria-label="Election">{eras}</nav>\n'
        f'<nav class="sitenav" id="sitenav" aria-label="Pages">{items}</nav>\n'
        f'<div class="tools"><button id="findbtn" type="button" aria-keyshortcuts="/">{both("Search", "חיפוש")}</button>'
        '<button id="langbtn" type="button"></button>'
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
    built = ("method", "record", "data")
    return (
        '<footer class="sitefoot"><div class="wrap">'
        + col("2026 election", "בחירות 2026", [n[1:] for n in NAV["2026"] if n[0] not in built] + [EXTRA[0][1:]])
        + col("Next election", "הבחירות הבאות", [n[1:] for n in NAV["next"]])
        + col("How it is built", "מאחורי הקלעים", [n[1:] for n in NAV["2026"] if n[0] in built] + [x[1:] for x in EXTRA[1:]])
        + '<div class="colophon"><p id="foot-l"></p><p id="foot-r"></p>'
        + f'<p>{both("Built by Ido Herling", "בנייה: עידו הרלינג")}</p></div>'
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
                    # the colour on white paper, and the name of the token that follows the theme
                    "col": light.get(lex["PVAR"].get(n, ""), "#8a867d"), "v": lex["PVAR"].get(n, "unity"),
                    "id": next((k for k, v in NEXT_NAME.items() if v == n), "together")}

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
    if page in OWN or page in BOTH or page in LISTS_ON:
        data = json.dumps(elections(), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    for key, value in (("/*__SHELL_CSS__*/", css), ("<!--__SHELL_HEADER__-->", header(page)),
                       ("<!--__SHELL_FOOTER__-->", footer(page)),
                       ("<!--__SHELL_JS__-->", "<script>\n" + js.replace("__ELECTIONS__", data) + "\n</script>")):
        if key not in tpl:
            raise ValueError(f"{page}: placeholder {key} missing from the template")
        tpl = tpl.replace(key, value)
    return tpl
