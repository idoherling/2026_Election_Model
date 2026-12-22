"""Two pages on the next election that rest on its simulations.

    python src/build_outlook.py     writes, under output/site/:

    government.html             will the government last (next_survival.py), who can bring it
                                down, and who governs after the next election (next_government.py)
    lab.html                    the simulations of the next election: set conditions, or join,
                                split and add lists (next_mergers.py)
    data/next-simulations.bin   those simulations, which lab.html and the coalition builder read

Nothing here computes a forecast. The seats a visitor sees after a merger come from the seat law in the
browser (site/seatlaw.js) on the simulated vote shares; tests/test_outlook.py checks that it returns the
model's own seats when nothing is changed. Run it after next_model, next_survival, next_mergers,
next_government and build_next.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
import re

import numpy as np

import build_pages
import record
from build_pages import OUT_DIR, SITE, _blob, _page, _put, _read

NEXT = record.PROCESSED_DIR / "next"
SIMS = "data/next-simulations.bin"
# The vote of confidence of 10 December 2026, 58 to 50 with 11 abstaining and one absent. MKs are counted in the
# party they sit with now: six of the eleven Together MKs who voted for the government had joined Yashar, the other
# five are Yesh Atid's; Zehut's one MK is counted with the Religious Zionist Party, on whose list he ran, and the
# absent Likud MK with the votes against. The split of the eleven is our reading of the reports.
#        list id: (votes for, votes against, abstained)
CONFIDENCE = {"yashar": (26, 1, 0), "democrats": (8, 0, 0), "yisrael_beytenu": (6, 1, 0), "yesh_atid": (5, 0, 0), "utj": (5, 2, 0),
              "raam": (8, 0, 0), "joint_list": (0, 0, 11), "likud": (0, 27, 0), "otzma": (0, 7, 0), "shas": (0, 6, 0),
              "rzp": (0, 6, 0), "bennett_2026": (0, 1, 0)}
DATES = [   # what the calendar already holds
    ("2027-03-10", "the coalition agreement's date for the military-service law", "המועד שנקבע בהסכם הקואליציוני לחוק השירות הצבאי"),
    ("2027-05-04", "the budget must pass by now, or the Knesset dissolves", "אם התקציב לא עובר עד אז, הכנסת מתפזרת"),
    ("2030-10-29", "the latest date for the election", "המועד האחרון לבחירות"),
]
LINKS = {"jpost": "https://jpost.com/israel-news/politics-and-diplomacy/article-918413", "ynet": "https://www.ynetnews.com/article/h1joxqrlxl",
         "jfeed": "https://www.jfeed.com/latest-news/eisenkot-government-faces-may-4-deadline-for-2027-2028-budget-approval-62763",
         "idi": "https://en.idi.org.il/articles/38887", "wiki": "https://en.wikipedia.org/wiki/Thirty-eighth_government_of_Israel",
         "cabinets": "https://en.wikipedia.org/wiki/Cabinet_of_Israel",
         "toi": "https://www.timesofisrael.com/gadi-eisenkot-sworn-in-as-israels-15th-prime-minister-ending-netanyahu-era/"}
PM_HE = {"Begin": "בגין", "Shamir": "שמיר", "Peres": "פרס", "Rabin": "רבין", "Netanyahu": "נתניהו", "Barak": "ברק", "Sharon": "שרון",
         "Olmert": "אולמרט", "Bennett": "בנט"}


def _next(name: str) -> dict:
    return json.loads((NEXT / name).read_text(encoding="utf-8"))


def government() -> dict:
    s, g = _next("survival.json"), _next("government.json")
    assert sum(map(sum, CONFIDENCE.values())) == 120 and s["one_case"], "the page shows one case: rewrite it if the minority term is kept"
    back = _next("backtest.json")["grade"]
    return {"survival": {**{k: s[k] for k in ("as_of", "government", "scheduled", "grid", "grades", "model", "notice_months", "rates", "record", "minority")},
                         **{k: v for k, v in s["cases"]["minority"].items()},
                         "governments": [{**x, "he": PM_HE[x["pm"]]} for x in s["governments"]]},
            "gov": {k: g[k] for k in ("sides", "pm", "coalitions", "record", "deadlocks", "leads", "outcomes", "supplied")},
            "route": {k: g["route"][k] for k in ("log_without", "log_with", "past_only")},
            "chain": {k: g["chain"][k] for k in ("elections", "log", "record_log", "beats_record")},
            "back": {"n": back["n"], "level": back["arms"]["level"], "result": back["arms"]["result"], "rule": back["rule"]},
            "votes": CONFIDENCE, "dates": DATES, "links": LINKS}


def simulations() -> bytes:
    """One JSON line (list ids, rows), then the seats as uint8 and the vote shares as little-endian uint16 / 65535."""
    from next_model import LISTS
    z = np.load(NEXT / "sims.npz")
    seats, share = z["next"].astype(np.uint8), np.round(z["next_share"] * 65535).astype("<u2")
    head = json.dumps({"ids": LISTS, "n": len(seats)}, separators=(",", ":"))
    head += " " * (-(len(head) + 1) % 2)                # the shares start on an even byte
    return head.encode() + b"\n" + seats.tobytes() + share.tobytes()


def lab() -> dict:
    f, m, h = _read("next.json"), _next("mergers.json"), _next("horizon.json")
    back = _next("backtest.json")["grade"]
    small = [x for x in h["list_moves"]["sizes"] if x["to_pct"] <= 6]
    return {"pairs": f["pairs"], "groups": {k: f["groups"][k] for k in ("bloc_2026", "right", "change_2026", "coalition", "coalition_raam", "coalition_arab", "arab")},
            "now": {r["id"]: r["now_pct"] for r in f["state"]}, "as_of": f["as_of"], "scheduled": f["scheduled"],
            "mergers": {k: m[k] for k in ("mergers", "used", "measured", "log_sd", "loo_mae", "default")},
            # how far a list under 6% moves from one election to the next: the error a new list gets
            "new_sd": round(float(np.sqrt(sum(x["pairs"] * x["rms_log"] ** 2 for x in small) / sum(x["pairs"] for x in small))), 3),
            "back": {"n": back["n"], "level": back["arms"]["level"], "result": back["arms"]["result"], "rule": back["rule"]}}


def css(title: str) -> str:
    """A block of site/template.html's styles, by its comment."""
    t = (SITE / "template.html").read_text(encoding="utf-8")
    return re.search(r"/\* -+ " + re.escape(title) + r" -+ \*/(.*?)(?=\n/\* )", t, re.S)[1]


def build() -> dict:
    law = (SITE / "seatlaw.js").read_text(encoding="utf-8").strip()
    return {"government.html": _put(_page("government"), "__GOV__", _blob(government())),
            "lab.html": _put(_put(_put(_page("lab"), "/*__ASK_CSS__*/", css("ask the simulations")), "/*__SEAT_LAW__*/", law), "__LAB__", _blob(lab())),
            SIMS: simulations()}


def main() -> None:
    files = build()
    (OUT_DIR / "data").mkdir(parents=True, exist_ok=True)
    for f, x in files.items():
        (OUT_DIR / f).write_bytes(x if isinstance(x, bytes) else x.encode("utf-8"))
    print("outlook: wrote " + ", ".join(f"{f} ({len(x) // 1024} KB)" for f, x in files.items()))


if __name__ == "__main__":
    main()
