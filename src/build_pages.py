"""The pages that cover both elections, the site's search index and its CSV files.

    python src/build_pages.py     writes, under output/site/:

    parties.html      every list: its polls since 2022, what the forecast gave it,
                      what it won and the outlook for the next election
    calculator.html   the seat law on vote shares the reader can move
    data.html         what can be downloaded; the files are in data/*.csv
    search.json       what the search box in the header looks through

Nothing here computes a forecast. The inputs are the committed page payloads
(site_data.json, scorecard.json, next.json, annex-data.json), the frozen
forecast's vote shares (mixture_shares.csv), the insights template and the
decision log. Run it after build_site, scorecard, build_insights or build_next;
tests/test_pages.py fails while a file is stale.
"""
from __future__ import annotations   # the venv is Python 3.9

import csv
import html
import io
import json
import re
from pathlib import Path

import numpy as np

import election_night as en
import simulate
import site_shell
from site_shell import NEXT_NAME, ORDER, both

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT_DIR = ROOT / "output" / "site"
SHARES = ROOT / "data" / "processed" / "mixture_shares.csv"
LOCAL = ROOT / "data" / "processed" / "local"
TURNOUT = LOCAL / "turnout.json"
NEXT = ROOT / "data" / "processed" / "next"
TOGETHER, JOINT = "Bennett 2026 + Yesh Atid", "Balad + Hadash-Ta'al"
SMALL = "Small parties"      # the vote outside the main lists: it counts towards the threshold and wins nothing

SECTORS = {   # as on index.html#ground
    "centre_left": ("Centre-left localities", "יישובי מרכז–שמאל"), "mixed": ("Mixed cities", "ערים מעורבות"),
    "secular_right": ("Secular-right localities", "יישובי הימין החילוני"), "arab": ("Arab localities", "יישובים ערביים"),
    "haredi": ("Haredi localities", "יישובים חרדיים"), "religious_zionist": ("Religious-Zionist localities", "יישובי הציונות הדתית"),
    "russian_leaning": ("Druze and Yisrael Beytenu strongholds", "מעוזי דרוזים וישראל ביתנו"),
}


def _read(name: str) -> dict:
    return json.loads((OUT_DIR / name).read_text(encoding="utf-8"))


def _blob(o) -> str:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


# ------------------------------------------------------------------ parties.html
def parties() -> dict:
    """What parties.html needs beyond the three states every tool shares (site_shell.elections)."""
    site, card, nxt = _read("site_data.json"), _read("scorecard.json"), _read("next.json")
    src = en.SITE_TEMPLATE.read_text(encoding="utf-8")
    led, col = site["ledger"], {c["id"]: i for i, c in enumerate(site["ledger"]["cols"])}
    ids = {v: k for k, v in NEXT_NAME.items()}
    ids[TOGETHER] = "together"
    # polls of the term, oldest first. Questions about line-ups that never ran are left out.
    rows = sorted((r for r in led["rows"] if r["x"] not in ("variant", "excluded")), key=lambda r: r["d"])
    who = sorted({(r["f"], r["p"]) for r in rows} | {(p["pollster"], p["publisher"]) for p in nxt["polls"]})
    polls = {"d": [r["d"] for r in rows] + [p["date"] for p in nxt["polls"]],
             "w": [who.index((r["f"], r["p"])) for r in rows] + [who.index((p["pollster"], p["publisher"])) for p in nxt["polls"]],
             "s": {}}
    for n in ORDER:
        own = [col[i] for i in ((ids[n], "balad+hadash_taal") if n == JOINT else (ids[n],)) if i in col]
        vals = [next((r["s"][i] for i in own if r["s"][i] is not None), None) for r in rows]
        # after the vote a table that adds to 120 without a list says it is under the threshold
        for p in nxt["polls"]:
            v = p["seats"].get(ids[n])
            split = "together" not in p["seats"]
            alive = n != TOGETHER if split else n not in ("Bennett 2026", "Yesh Atid")
            vals.append(v if v is not None else 0 if p["complete"] and alive else None)
        polls["s"][n] = [None if v is None else int(v) for v in vals]

    at = {c: i for i, c in enumerate(site["drawCols"])}
    member = {r[0]: r[1:] for r in site["fmember"]}
    by_name = {p["name"]: p for p in site["parties"]}
    now, future = {r["id"]: r for r in nxt["state"]}, {r["id"]: r for r in nxt["next"]["lists"]}
    lists = {}
    for n in ORDER:
        one = {}
        if n in by_name:
            hist = {}
            for d in site["draws"]:
                hist[d[at[n]]] = hist.get(d[at[n]], 0) + 1
            one["f"] = {"pass": by_name[n]["p_pass"], "largest": by_name[n]["p_largest"], "mean": by_name[n]["mean"],
                        "gov": member.get(n, [None])[0], "hist": sorted(hist.items()),
                        "sector": [[k["sector"], round(k["seats"].get(n, 0), 1)] for k in site["kalpi"]]}
        if card["result"]["votes"].get(n):
            one["votes"] = card["result"]["votes"][n]
        if ids[n] in future:
            one["n"] = {"in": future[ids[n]]["p_seats"], "median": future[ids[n]]["median"],
                        **{k: now[ids[n]][k] for k in ("now_pct", "now_lo", "now_hi", "result_pct")}}
        lists[n] = one
    final = [{"o": r["outlet"], "f": r["firm"], "k": r["kind"], "s": {n: v for n, v in r["seats"].items() if n in lists}}
             for r in card["polls"]["rows"]]
    used = {x for w in who for x in w} | {x for r in final for x in (r["o"], r["f"]) if x}
    he = {**en._js_object(src, "HE_FIRM"), **en._js_object(src, "HE_PUB"), "Amit Segal (Channel 12)": "עמית סגל (ערוץ 12)"}
    return {"polls": {**polls, "who": who}, "lists": lists, "final": final, "sectors": SECTORS,
            "split": {NEXT_NAME[k]: v for k, v in nxt["result_2026"]["split"].items()},
            "vote": card["frozen"]["payload"]["election_day"], "since": nxt["polls"][0]["date"],
            "he": {k: v for k, v in he.items() if k in used and v != k}}


# --------------------------------------------------------------- calculator.html
def calculator() -> dict:
    """Three starting points for the seat law: votes in any unit, their total, and the surplus agreements in force."""
    card, nxt = _read("scorecard.json"), _read("next.json")
    main = [n for n in ORDER if n not in ("Bennett 2026", "Yesh Atid")]
    pid = {**NEXT_NAME, "together": TOGETHER, "balad": JOINT}
    with SHARES.open(encoding="utf-8") as f:
        share = {r["list"]: float(r["share_median"]) for r in csv.DictReader(f)}
    now = {NEXT_NAME[r["id"]]: r["now_pct"] for r in nxt["state"]}
    return {
        "bases": {
            "result": {"v": {n: card["result"]["votes"][n] for n in main}, "total": card["result"]["valid"], "pairs": "2026",
                       "seats": {n: card["result"]["seats"][n] for n in main}},
            "forecast": {"v": {n: share[n] for n in main}, "total": sum(share.values()), "pairs": "2026"},
            "polls": {"v": now, "total": 100, "pairs": "next", "date": nxt["as_of"]},
        },
        "pairs": {"2026": [[pid[a], pid[b]] for a, b in simulate.SURPLUS_PAIRS],
                  "next": [[pid[a], pid[b]] for a, b in nxt["pairs"]]},
        "threshold": 100 * simulate.THRESHOLD,
        "turnout": turnout(),
    }


def turnout() -> dict:
    """Turnout by sector in October 2026 and where each list's votes came from (src/local_2026.py, dossier s.84).

    w is, for every list, the part of its votes that each sector gave; all is the same for the valid votes."""
    t = json.loads(TURNOUT.read_text(encoding="utf-8"))
    part = lambda v: {k: round(x / sum(v.values()), 5) for k, x in v.items() if x}
    return {"sectors": [{"id": x["id"], "en": x["en"], "he": x["he"], "t": round(100 * x["turnout"], 2)} for x in t["sectors"] if x["turnout"]],
            "w": {n: part(v) for n, v in t["votes"].items()}, "all": part({x["id"]: x["valid"] for x in t["sectors"]})}


# ---------------------------------------------------------------- data/*.csv
def tables() -> dict:
    """{file: (title, title in Hebrew, about, about in Hebrew, header, rows)}."""
    site, card, nxt = _read("site_data.json"), _read("scorecard.json"), _read("next.json")
    E = site_shell.elections()["lists"]
    won, votes, valid = card["result"]["seats"], card["result"]["votes"], card["result"]["valid"]
    bloc = {"nb": "netanyahu", "anti": "change", "arab": "arab", "una": "none"}
    lists = [p for p in site["parties"] if p["name"] in E]
    cols = [c for c in site["ledger"]["cols"]]
    nlists = nxt["next"]["lists"]
    state = {r["id"]: r for r in nxt["state"]}
    nids = [r["id"] for r in nlists] + ["together"]
    final = [r for r in card["polls"]["rows"] if r["kind"] != "model"]
    return {
        "forecast_and_result_2026.csv": (
            "The 2026 forecast and the result", "תחזית 2026 מול התוצאות",
            "Each list's central seats, 90% range and chance of passing, as frozen on 23 October, with its votes and seats.",
            "התחזית הסופית מ־23 באוקטובר: המנדטים של כל רשימה, טווח ה־90% והסיכוי לעבור את אחוז החסימה, ולצידם הקולות והמנדטים שקיבלה בפועל.",
            ["id", "list", "list_he", "bloc", "forecast_seats", "forecast_p05", "forecast_p95", "forecast_mean", "p_pass", "p_largest",
             "result_seats", "result_votes", "result_pct"],
            [[E[p["name"]]["id"], E[p["name"]]["en"], E[p["name"]]["he"], bloc[E[p["name"]]["bloc"]], p["seats"], p["lo"], p["hi"], p["mean"], p["p_pass"],
              p["p_largest"], won.get(p["name"], 0), votes.get(p["name"], 0), round(100 * votes.get(p["name"], 0) / valid, 3)] for p in lists]),
        "simulations_2026.csv": (
            "2,500 simulated elections", "2,500 סימולציות של הבחירות",
            "The sample of the frozen forecast's simulations behind the coalition builder: one row per election, seats per list.",
            "מדגם מהסימולציות של התחזית הסופית, שעליו מבוסס מחשבון הקואליציות. כל שורה היא סימולציה אחת, עם המנדטים של כל רשימה.",
            ["simulation"] + [E[c]["id"] if c in E else re.sub(r"[^a-z0-9]+", "_", c.lower()).strip("_") for c in site["drawCols"]], [[i + 1] + d for i, d in enumerate(site["draws"])]),
        "polls_2022_2026.csv": (
            "Every poll of the term", "כל הסקרים מאז בחירות 2022",
            "Polls from December 2022 to October 2026, in seats, with the pollster, the outlet and the source. An empty cell: the list was not in the poll's table.",
            "סקרים מדצמבר 2022 עד אוקטובר 2026, במנדטים, עם המכון, כלי התקשורת והמקור. תא ריק פירושו שהרשימה לא הופיעה בסקר.",
            ["date", "pollster", "publisher", "sample"] + [c["id"] for c in cols] + ["note", "source"],
            [[r["d"], r["f"], r["p"], r["n"]] + [None if v is None else int(v) for v in r["s"]] + [r["x"], r["src"]] for r in site["ledger"]["rows"]]),
        "final_polls_2026.csv": (
            "The final polls", "הסקרים האחרונים",
            "Each outlet's last poll before the vote, in seats, and its total error against the result.",
            "הסקר האחרון של כל כלי תקשורת לפני הבחירות, במנדטים, והטעות הכוללת שלו לעומת התוצאות.",
            ["date", "outlet", "pollster", "type", "sample", "total_error"] + [E[n]["id"] for n in card["polls"]["lists"]],
            [[r["date"], r["outlet"], r["firm"], r["kind"], r["n"], r["err"]] + [r["seats"].get(n) for n in card["polls"]["lists"]] for r in final]),
        "next_election.csv": (
            "The next-election forecast", "התחזית לבחירות הבאות",
            "Each list's central seats, 90% range and chance of winning seats, with its share in the polls now.",
            "המנדטים של כל רשימה, טווח ה־90% והסיכוי להיכנס לכנסת, ולצידם שיעור הקולות שלה בסקרים היום.",
            ["id", "list", "list_he", "central_seats", "median_seats", "p05", "p95", "p_seats", "polls_now_pct", "polls_now_p05", "polls_now_p95"],
            [[r["id"], r["name"], nxt["names"][r["id"]]["he"], r["central"], r["median"], r["lo"], r["hi"], r["p_seats"]]
             + [state[r["id"]][k] for k in ("now_pct", "now_lo", "now_hi")] for r in nlists]),
        "polls_since_the_election.csv": (
            "Polls since the election", "הסקרים מאז הבחירות",
            "The polls the next-election forecast reads, in seats, with a link to each publication.",
            "הסקרים שעליהם מבוססת התחזית לבחירות הבאות, במנדטים, עם קישור לכל פרסום.",
            ["date", "pollster", "publisher", "sample"] + nids + ["source"],
            [[p["date"], p["pollster"], p["publisher"], p["n"]] + [p["seats"].get(i) for i in nids] + [p["source"]] for p in nxt["polls"]]),
        **next_tables(), **local_tables(),
    }


def next_tables() -> dict:
    """What government.html and lab.html rest on: the survival curve and the simulated Knessets."""
    s = json.loads((NEXT / "survival.json").read_text(encoding="utf-8"))
    from next_model import LISTS
    seats = np.load(NEXT / "sims.npz")["next"]
    return {
        "next_election_simulations.csv": (
            "Every simulation of the next election", "כל הסימולציות של הבחירות הבאות",
            "The seats of each list in each simulated Knesset, one row per simulation.",
            "המנדטים של כל רשימה בכל אחת מהסימולציות, שורה לכל סימולציה.",
            ["simulation"] + list(LISTS), [[i + 1, *map(int, row)] for i, row in enumerate(seats)]),
        "government_survival.csv": (
            "How long the government may last", "כמה זמן תחזיק הממשלה",
            "The chance that the government has fallen, and that an election has been held, by each date.",
            "הסיכוי שהממשלה נפלה ושנערכו בחירות, עד כל תאריך.",
            ["date", "fallen", "election_held"],
            [[d, f if f < 1 else None, e] for d, f, e in zip(s["grid"], s["cases"]["minority"]["falls_by"], s["cases"]["minority"]["election_by"])]),
    }


def local_tables() -> dict:
    """The local results and what comes from them (src/local_2026.py and src/voter_flows.py, dossier s.84 and s.85)."""
    with (LOCAL / "localities.csv").open(encoding="utf-8") as f:
        head, *rows = list(csv.reader(f))
    with (LOCAL / "places.csv").open(encoding="utf-8") as f:
        place = {r["locality"]: (r["en"], r["he"]) for r in csv.DictReader(f)}
    t = json.loads(TURNOUT.read_text(encoding="utf-8"))
    o = _read("flows.json")
    lists = list(t["votes"])
    return {
        "results_by_town.csv": (
            "Results by town, 2019 to 2026", "התוצאות לפי יישוב, 2019 עד 2026",
            "The votes of every list in every town in six elections, from the Central Elections Committee's files.",
            "הקולות של כל רשימה בכל יישוב בשש מערכות בחירות, לפי קובצי ועדת הבחירות המרכזית.",
            [head[0], "name", "name_he", *head[1:]], [[r[0], *place.get(r[0], ("", "")), *r[1:]] for r in rows]),
        "turnout_by_sector_2026.csv": (
            "Turnout and votes by sector, October 2026", "ההצבעה לפי מגזר, אוקטובר 2026",
            "Eligible voters, turnout and each list's votes in Arab, Druze, haredi, religious-Zionist and other places.",
            "בעלי זכות בחירה, אחוז הצבעה והקולות של כל רשימה ביישובים ערביים, דרוזיים, חרדיים, של הציונות הדתית ובשאר הארץ.",
            ["sector", "stations", "eligible", "voters", "voted_elsewhere", "valid", "turnout"] + lists,
            [[x["id"], x["stations"], x["eligible"], x["voters"], x["elsewhere"], x["valid"], x["turnout"]] + [t["votes"][n].get(x["id"], 0) for n in lists]
             for x in t["sectors"]]),
        "voter_flows_2022_2026.csv": (
            "Where the voters of 2022 went", "לאן עברו המצביעים של 2022",
            "Our estimate of the votes that moved between each list of 2022 and each list of 2026, with a 90% range.",
            "ההערכה שלנו כמה קולות עברו מכל רשימה של 2022 לכל רשימה של 2026, עם טווח של 90%.",
            ["from_2022", "to_2026", "votes", "p05", "p95"],
            [[a[0], b[0], o["votes"][i][j], o["lo"][i][j], o["hi"][i][j]] for i, a in enumerate(o["rows"]) for j, b in enumerate(o["cols"])]),
    }


def csv_text(header, rows) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(header)
    w.writerows([["" if v is None else v for v in r] for r in rows])
    return "﻿" + out.getvalue()       # the mark that makes Excel read the Hebrew names


JSON_FILES = [
    ("site_data.json", "Everything behind the 2026 pages", "כל הנתונים של עמודי 2026"),
    ("scorecard.json", "The scorecard: every model and outlet against the result", "התחזית במבחן: כל המודלים וכלי התקשורת מול התוצאות"),
    ("next.json", "The next-election forecast in full", "התחזית המלאה לבחירות הבאות"),
    ("insights.json", "The insights, with the grades of the government forecast", "הלקחים, כולל הציונים של תחזית הממשלה"),
]


def data_rows(tabs: dict) -> str:
    def size(b: int) -> str:
        return f"{b / 1e6:.1f} MB" if b >= 1e6 else f"{max(1, round(b / 1000))} KB"
    out = []
    for name, (t, th, a, ah, head, rows) in tabs.items():
        n = len(csv_text(head, rows).encode("utf-8"))
        out.append(f'<li><div><h2>{both(t, th)}</h2><p>{both(a, ah)}</p><p class="cols" dir="ltr">{html.escape(", ".join(head[:14]))}'
                   f'{"…" if len(head) > 14 else ""}</p></div><div class="get"><a class="btn" href="data/{name}" download>{both("Download CSV", "הורדה (CSV)")}</a>'
                   f'<small>{both(f"{len(rows):,} rows, {size(n)}", f"{len(rows):,} שורות, {size(n)}")}</small></div></li>')
    return "\n".join(out)


# ------------------------------------------------------------------ search.json
# sections worth finding by name: (address, English, Hebrew, about, about in Hebrew, more words)
PARTS = [
    ("index.html#threshold", "The 3.25% threshold", "אחוז החסימה", "Which lists were at risk of missing it", "אילו רשימות היו בסכנה לא לעבור", "electoral threshold wasted votes"),
    ("index.html#smallparties", "The small parties", "המפלגות הקטנות", "The lists far below the threshold", "הרשימות שהיו רחוקות מאחוז החסימה", "Noam Zehut Code Black Israel First"),
    ("index.html#ground", "Where the seats live", "מאיפה מגיעים המנדטים", "Each list's vote by type of locality", "הקולות של כל רשימה לפי סוג יישוב", "sectors kalpi haredi arab druze localities cities"),
    ("index.html#blocdist", "How many seats each bloc wins", "כמה מנדטים לכל גוש", "The spread of the simulations for both blocs", "התפלגות המנדטים של שני הגושים בסימולציות", "distribution histogram majority 61"),
    ("index.html#formation", "Who forms a government", "מי ירכיב ממשלה", "Chances of each government and prime minister", "הסיכוי של כל ממשלה ושל כל מועמד לראשות הממשלה", "prime minister Netanyahu Eisenkot Bennett coalition unity repeat election"),
    ("index.html#track", "How good is this model?", "עד כמה המודל טוב?", "The backtest on eight elections", "המודל נבדק על שמונה מערכות בחירות קודמות", "backtest calibration accuracy validation"),
    ("index.html#models", "The alternatives it was tested against", "החלופות שנבדקו", "Every variant of the model and its score", "כל גרסאות המודל והציונים שלהן", "variants models comparison"),
    ("index.html#history", "How the forecast moved", "איך התחזית השתנתה", "Every published build, from September to October 2026", "כל גרסה שפורסמה, מספטמבר עד אוקטובר 2026", "history changes updates timeline"),
    ("index.html#ratings", "Pollster ratings", "דירוג המכונים", "Each firm's record and house effect", "כמה כל מכון דייק בעבר ולאן הוא נוטה", None),
    ("index.html#pollsters", "Two polling worlds", "שתי תמונות של אותן בחירות", "Why two groups of pollsters disagree about Likud", "למה הסוקרים חלוקים על כוחו של הליכוד", "house effects bias Channel 14 Filber"),
    ("index.html#polls", "The poll ledger", "מאגר הסקרים", "Every poll of the campaign, with its source", "כל הסקרים של מערכת הבחירות, עם המקורות", "polls list database"),
    ("index.html#validation", "Validation: the model grades itself", "איך בדקנו את המודל", "How each layer was tested", "איך נבדק כל רכיב", "testing backtest"),
    ("index.html#limitations", "Limitations and open questions", "מגבלות ושאלות פתוחות", "What the model cannot see", "מה המודל לא רואה", "caveats uncertainty"),
    ("index.html#sources", "Sources and evidence", "מקורות וראיות", "The research behind each layer", "המחקרים שמאחורי כל רכיב", "citations bibliography papers"),
    ("calculator.html#turnout", "Turnout by sector", "אחוז ההצבעה לפי מגזר", "Raise or lower a sector's turnout and see the seats", "שנו את אחוז ההצבעה במגזר וראו את המנדטים", "Arab haredi Druze turnout sliders"),
    ("government.html#votes", "Who can bring the government down", "מי יכול להפיל את הממשלה", "Move the parties and count to 61", "הזיזו את המפלגות וספרו עד 61", "no confidence dissolution vote Eisenkot"),
    ("government.html#next", "Who governs after the next election", "מי ירכיב את הממשלה אחרי הבחירות הבאות", "The chance of each side, prime minister and coalition", "הסיכוי של כל צד, ראש ממשלה וקואליציה", "prime minister coalition formation"),
    ("next.html#changes", "What each poll changed", "מה שינה כל סקר", "The next-election forecast, poll by poll", "התחזית לבחירות הבאות, סקר אחר סקר", "new polls log"),
    ("feed.xml", "Poll feed (RSS)", "עדכוני סקרים ב־RSS", "Follow new polls in a feed reader", "קבלו עדכון על כל סקר חדש", "rss atom subscribe alerts"),
    ("next.html#when", "When is the next election?", "מתי יהיו הבחירות הבאות?", "Eight possible dates and their chances", "שמונה מועדים אפשריים והסיכוי של כל אחד", "date early election dissolve budget 2027 2028 2029 2030"),
    ("next.html#horizon", "How far polls move before a vote", "כמה הסקרים משתנים עד הבחירות", "The record since 2009, by distance", "הטעויות מאז 2009, לפי הזמן שנותר", "horizon uncertainty"),
    ("next.html#who", "Who can reach 61 next time", "מי יכול להגיע ל־61 בבחירות הבאות", "Every majority the next Knesset could hold", "כל האפשרויות לרוב בכנסת הבאה", "majority coalition Eisenkot Ra'am"),
]


def search() -> list:
    """[group, English, Hebrew, about, about in Hebrew, address, more words]; site/shared.js reads it."""
    out, seen = [], set()
    for era, extra in (("2026", site_shell.EXTRA[:-1]), ("next", [])):
        for k, e, h, href in site_shell.NAV[era] + extra:
            if href.split("?")[0] in seen or href.endswith("#polls") and era == "2026":
                continue
            seen.add(href)
            a, ah = site_shell.about_page(k, era)
            if era == "next":
                e, h = f"{e}, next election", f"{h}, הבחירות הבאות"
                if k == "overview":
                    e, h, a, ah = "The next election", "הבחירות הבאות", "A first forecast of the 27th Knesset", "תחזית ראשונה לכנסת ה־27"
            out.append(["page", e, h, a, ah, href, {"builder": "coalition majority 61 government", "calculator": "what if threshold swing votes surplus agreement bader-ofer merge",
                                                    "simulations": "conditions probability scenario what if draws", "towns": "town city village locality map turnout",
                                                    "flows": "voter flow transfer switchers sankey", "government": "Eisenkot coalition fall last survive no confidence prime minister",
                                                    "mergers": "merger split new party joint list", "play": "game score my forecast", "data": "csv excel json export",
                                                    "scorecard": "accuracy grade error"}.get(k, "")])
    E = site_shell.elections()
    for n in ORDER:
        x = E["lists"][n]
        got = {s: E["states"][s]["lists"].get(n) for s in ("forecast", "result", "next")}
        a = [f"{t} {got[s][0]}" for s, t in (("forecast", "forecast"), ("result", "won"), ("next", "next election")) if got[s]]
        ah = [f"{t} {got[s][0]}" for s, t in (("forecast", "תחזית"), ("result", "תוצאות"), ("next", "הבחירות הבאות")) if got[s]]
        words = " ".join([*x["slip"], x["let"], x["id"], "Joint List Hadash Ta'al Balad" if n == JOINT else "", "Together Lapid ביחד לפיד" if n == TOGETHER else ""])
        out.append(["party", x["en"], x["he"], ", ".join(a).capitalize() + " seats", ", ".join(ah), f"parties.html#{x['id']}", words])
    firms = sorted({r["f"] for r in _read("site_data.json")["ledger"]["rows"]})
    out += [["part", e, h, a, ah, u, w if w is not None else " ".join(firms)] for u, e, h, a, ah, w in PARTS]
    out += insight_entries()
    for num, title in re.findall(r"^## (\d+)\. (.+)$", (ROOT / "docs" / "priors_dossier.md").read_text(encoding="utf-8"), re.M):
        t = re.sub(r"[`*]", "", title).strip()
        out.append(["log", t, t, f"Decision log, section {num}", f"יומן החלטות, סעיף {num}", f"decision-log.html#s{num}", f"s.{num}"])
    for s in _read("annex-data.json")["sources"]:
        c = re.sub(r"\s+", " ", s["citation"])
        out.append(["source", s["short"], s["short"], c[:150], c[:150], f"index.html#src-{s['id']}", s["id"]])
    return out


def insight_entries() -> list:
    """The findings of insights.html: their names in the page's contents, in both languages."""
    src = (SITE / "insights.html").read_text(encoding="utf-8")
    names = {}
    for i, nav in re.findall(r'id: "(\w+)", nav: "([^"]+)"', src):
        names.setdefault(i, []).append(nav)
    out = []
    for i, two in names.items():
        he = next(x for x in two if re.search("[א-ת]", x))
        e = next(x for x in two if x != he)
        out.append(["insight", e, he, "One of the ten insights", "אחד מעשרת הלקחים", f"insights.html#{i}", ""])
    return out


# ------------------------------------------------------------------------ pages
def _page(name: str) -> str:
    lex, tpl = en.site_lexicon(), (SITE / f"{name}.html").read_text(encoding="utf-8")
    for k, v in (("__EN_TOKENS__", lex["tokens"]), ("__EN_FONTS__", lex["fonts"]), ("__EN_ICON__", lex["icon"])):
        assert k in tpl, (name, k)
        tpl = tpl.replace(k, v)
    return site_shell.fill(tpl, name)


def _put(tpl: str, key: str, value: str) -> str:
    assert tpl.count(key) == 1, key
    return tpl.replace(key, value)


def build() -> dict:
    """{path under output/site: text}."""
    tabs = tables()
    law = (SITE / "seatlaw.js").read_text(encoding="utf-8").strip()
    out = {
        "parties.html": _put(_page("parties"), "__PARTIES__", _blob(parties())),
        "calculator.html": _put(_put(_page("calculator"), "/*__SEAT_LAW__*/", law), "__CALC__", _blob(calculator())),
        "data.html": _put(_put(_page("data"), "<!--__FILES__-->", data_rows(tabs)), "<!--__JSON__-->", "".join(
            f'<li><a href="{f}" download>{f}</a> <span>{both(e, h)}</span></li>' for f, e, h in JSON_FILES)),
        "search.json": json.dumps(search(), ensure_ascii=False, separators=(",", ":")),
    }
    out.update({f"data/{f}": csv_text(t[4], t[5]) for f, t in tabs.items()})
    return out


def main() -> None:
    files = build()
    (OUT_DIR / "data").mkdir(parents=True, exist_ok=True)
    for f, text in files.items():
        (OUT_DIR / f).write_text(text, encoding="utf-8")
    print(f"pages: wrote {len(files)} files under output/site ({sum(len(t.encode()) for t in files.values()) // 1024} KB), "
          f"{len(json.loads(files['search.json']))} search entries")


if __name__ == "__main__":
    main()
