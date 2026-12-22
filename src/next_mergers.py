"""How many voters a merger keeps (dossier s.82).

    python src/next_mergers.py      -> data/processed/next/mergers.json

The record: the mergers of polled Israeli lists since 2012 (EVENTS) whose parts
and whose joint list were both polled within WINDOW days of the change; the
ones that cannot be measured are listed in `unmeasured`. For each,
the firm-balanced average of the parts' seats added up before it, against the
joint list's after it, each pollster counted only if it polled both sides.

    kept = joint list's seats after / sum of the parts' seats before

A part below the threshold polls zero seats, so its votes are missing from
the sum: those mergers can show more than 100% and are marked `below`. The
number the site uses is the log ratio's mean and sd over the mergers whose
parts all polled above the threshold, partially pooled towards "keeps
everything" by one merger's worth of evidence. A split is a merger read
backwards: the two halves together keep what the pair would have lost, with
the same spread. No new list has a record of this kind; a visitor who adds one
sets its size, and it gets the error of a first-time list.

THE CHECK, written before the run (22 December 2026): predicting the joint
list's seats leave-one-merger-out, the measured rate must beat "a merger keeps
every voter" on mean absolute error. If it does not, the default is 100%, and
the measured spread is still used for the uncertainty.
"""
from __future__ import annotations   # the venv is Python 3.9

import json

import numpy as np
import pandas as pd

from scrape_polls import PROCESSED_DIR

OUT = PROCESSED_DIR / "next" / "mergers.json"
WINDOW = 35
MIN_FIRMS = 2
# cycle, the day of the change, the parts (each a list of ids that may carry it; [] for a list no poll in the file shows,
# or shows only inside another alliance, which counts as a part below the threshold), the joint list's ids, name
EVENTS = [
    ("2013", "2012-10-25", [["likud"], ["yisrael_beytenu"]], ["likud+yisrael_beytenu"], "Likud + Yisrael Beytenu"),
    ("2015", "2014-12-10", [["labor"], ["hatnuah"]], ["hatnuah+labor"], "Labor + Hatnua"),
    ("2015", "2015-01-22", [["hadash_taal"], ["raam_taal"], ["balad"]], ["balad+hadash_taal+raam_taal"], "Hadash + Ra'am-Ta'al + Balad"),
    ("2019a", "2019-02-21", [["yesh_atid"], ["hosen_telem"]], ["blue_white"], "Yesh Atid + Israel Resilience"),
    ("2019s", "2019-07-18", [["labor"], []], ["labor_gesher"], "Labor + Gesher"),
    ("2019s", "2019-07-25", [["meretz"], ["idp"]], ["dem_union"], "Meretz + Ehud Barak's party"),
    ("2019s", "2019-07-29", [["new_right"], ["urwp"]], ["yamina"], "New Right + United Right"),
    ("2020", "2020-01-13", [["labor_gesher"], ["dem_union"]], ["labor_gesher_meretz"], "Labor-Gesher + Meretz"),
    ("2020", "2020-01-15", [["new_right"], []], ["yamina"], "New Right + Jewish Home"),
    ("2021", "2021-02-03", [["rzp"], []], ["rzp"], "Religious Zionism + Otzma"),
    ("2022", "2022-07-10", [["blue_white"], ["new_hope"]], ["blue_white"], "Blue and White + New Hope"),
    ("2022", "2022-08-26", [["rzp"], ["otzma"]], ["rzp"], "Religious Zionism + Otzma"),
    ("2026", "2024-06-30", [["labor"], ["meretz"]], ["democrats"], "Labor + Meretz"),
    ("2026", "2026-04-26", [["bennett_2026"], ["yesh_atid"]], ["together"], "Bennett 2026 + Yesh Atid"),
]


def measure(p: pd.DataFrame) -> list:
    out = []
    for cyc, day, parts, joint, name in EVENTS:
        d = pd.Timestamp(day)
        q = p[(p["cycle"] == cyc) & (p["fieldwork_end"] >= d - pd.Timedelta(days=WINDOW))
              & (p["fieldwork_end"] < d + pd.Timedelta(days=WINDOW))]
        w = q.pivot_table(index=["poll_id", "pollster", "fieldwork_end"], columns="party_id", values="seats", aggfunc="sum").reset_index()
        before, after = w[w["fieldwork_end"] < d], w[w["fieldwork_end"] >= d]
        need = [next((i for i in ids if i in w), None) for ids in parts if ids]
        J = next((i for i in joint if i in w), None)
        if J is None or None in need:
            continue
        distinct, others = J not in need, [c for c in need if c != J]
        # a joint list that keeps one part's id: before it are only the polls that list the other parts on their own
        b = before[~before[J].gt(0)] if distinct else before[before[others].notna().all(axis=1)] if others else before
        a = after[after[J].gt(0)]
        a = a[~a[others].gt(0).any(axis=1)]          # the parts are gone
        b = b[b[need].notna().any(axis=1)].fillna(0)
        firms = sorted(set(b["pollster"]) & set(a["pollster"]))
        if len(firms) < MIN_FIRMS:
            continue
        mean = lambda t, c: float(t[t["pollster"].isin(firms)].groupby("pollster")[c].mean().mean())
        each = [round(mean(b, c), 1) for c in need]
        out.append({"cycle": cyc, "date": day, "name": name, "firms": len(firms), "polls_before": int(b["pollster"].isin(firms).sum()),
                    "polls_after": int(a["pollster"].isin(firms).sum()), "parts": each, "sum": round(sum(each), 1),
                    "joint": round(mean(a, J), 1), "kept": round(mean(a, J) / sum(each), 3), "below": bool(min(each) < 3.9 or [] in parts)})
    return out


def pooled(rows: list) -> tuple:
    """Mean and sd of the log ratio; one pseudo-merger at zero."""
    x = np.log([r["kept"] for r in rows])
    m = float(x.sum() / (len(x) + 1))
    return m, float(np.sqrt((np.sum((x - m) ** 2) + m ** 2) / len(x)))


def build() -> dict:
    p = pd.read_csv(PROCESSED_DIR / "polls.csv", parse_dates=["fieldwork_end"], dtype={"cycle": str})
    rows = measure(p[p["sums_ok"]])
    use = [r for r in rows if not r["below"]]
    m, sd = pooled(use)
    loo = {"measured": [], "keeps all": []}
    for i, r in enumerate(use):
        k = np.exp(pooled(use[:i] + use[i + 1:])[0])
        loo["measured"].append(abs(k * r["sum"] - r["joint"]))
        loo["keeps all"].append(abs(r["sum"] - r["joint"]))
    mae = {k: round(float(np.mean(v)), 2) for k, v in loo.items()}
    passed = mae["measured"] < mae["keeps all"]
    seen = {(r["date"], r["name"]) for r in rows}
    return {"window_days": WINDOW, "mergers": rows, "unmeasured": [e[4] for e in EVENTS if (e[1], e[4]) not in seen], "used": len(use), "measured": round(float(np.exp(m)), 3), "log_sd": round(sd, 3),
            "loo_mae": mae, "passes": passed, "default": round(float(np.exp(m)), 2) if passed else 1.0}


if __name__ == "__main__":
    d = build()
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in d["mergers"]:
        print(f"{r['date']} {r['name']:34s} {r['parts']} sum {r['sum']:5.1f} -> {r['joint']:5.1f}  kept {r['kept']:.2f}  firms {r['firms']} polls {r['polls_before']}/{r['polls_after']}{'  below' if r['below'] else ''}")
    print({k: v for k, v in d.items() if k != "mergers"})
