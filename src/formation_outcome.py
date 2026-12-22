"""The government that was formed, and how the formation forecasts scored (dossier s.80).

    python src/formation_outcome.py      -> data/processed/formation_outcome.json

The 38th government was sworn in on 10 December 2026. This grades the four
sets of odds the site had published or quoted: the forecast frozen before the
vote, the same tree on the certified seats, the tree with the evidence ledger
of 11 November (formation_tracker.py) and the prediction market read that
morning. Scores: the log score of the prime minister's probability, and the
Brier score over everyone named. The reference is four equal chances, one for
each kind of outcome the tree knows. The frozen forecast is read, not changed.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
import math

from scrape_polls import PROCESSED_DIR

OUT = PROCESSED_DIR / "formation_outcome.json"
TRACKER = PROCESSED_DIR / "formation_tracker.json"
FROZEN = PROCESSED_DIR / "frozen_forecast_2026-10-23.json"
SRC = {   # read on 22 Dec 2026
    "toi": "https://www.timesofisrael.com/gadi-eisenkot-sworn-in-as-israels-15th-prime-minister-ending-netanyahu-era/",
    "ajc": "https://www.ajc.org/news/israels-2026-election-what-to-know-about-gadi-eisenkots-new-government",
    "wiki": "https://en.wikipedia.org/wiki/Thirty-eighth_government_of_Israel",
}
# the vote of confidence, 10 December 2026 (58 + 50 + 11 + 1 = 120)
GOVERNMENT = {
    "number": 38, "date": "2026-12-10", "pm": "Eisenkot", "group": "change",
    "vote": {"for": 58, "against": 50, "abstained": 11, "absent": 1},
    "members": ["Yashar", "The Democrats", "Yisrael Beytenu", "Yesh Atid", "United Torah Judaism"],
    "outside": {"Ra'am": 8}, "abstained": {"Balad + Hadash-Ta'al": 11},
}
HAREDI_ROUTE = "Change coalition with a haredi party"


def score(pm: dict, winner: str) -> dict:
    p = float(pm.get(winner, 0.0))
    rest = max(0.0, 1.0 - sum(pm.values()))      # what the market's four names leave out
    brier = sum((q - (n == winner)) ** 2 for n, q in pm.items()) + rest ** 2 + (winner not in pm)
    return {"p": round(p, 4), "log": round(math.log(max(p, 5e-4)), 3), "brier": round(brier, 3)}


def build() -> dict:
    t = json.loads(TRACKER.read_text(encoding="utf-8"))
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))["payload"]
    pm = lambda r: {n: v["p"] for n, v in r["pm"].items()}
    steps = [("frozen", frozen["asof"][:10], {r[0]: r[1] for r in frozen["models"][0]["pm"]}),
             ("seats", None, pm(t["result_only"])), ("ledger", t["as_of"], pm(t["now"])),
             ("market", t["market"]["read_utc"][:10], dict(t["market"]["prices"]))]
    win = GOVERNMENT["pm"]
    return {"government": GOVERNMENT, "sources": SRC,
            "steps": [{"id": i, "date": d, "pm": q, **score(q, win)} for i, d, q in steps],
            "even": {"p": 0.25, "log": round(math.log(0.25), 3), "brier": 0.75},
            "group": {"frozen": frozen["models"][0]["groups"]["change"], "ledger": t["now"]["groups"]["change"][0]},
            "route": {"seats": dict(t["result_only"]["outcomes"])[HAREDI_ROUTE], "ledger": dict(t["now"]["outcomes"])[HAREDI_ROUTE]},
            "raise_to": {k: v[win]["p"] for k, v in t["sensitivity"].items()}}


if __name__ == "__main__":
    d = build()
    OUT.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for s in d["steps"]:
        print(f"{s['id']:8s} {s['date']}  Eisenkot {s['p']:.3f}  log {s['log']:.3f}  Brier {s['brier']:.3f}")
    print("four equal chances:", d["even"], "| change-led government:", d["group"], "| the change + haredi route:", d["route"])
