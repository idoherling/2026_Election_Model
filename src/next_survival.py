"""How long the 38th government lasts, and when the next election is (dossier s.81).

    python src/next_survival.py      -> data/processed/next/survival.json

This replaces a judgment (TIMING, s.78.4) with the record. Two things can end
a government: an election, or a replacement inside the same Knesset. Both are
hazards per month, estimated on every Knesset elected since 1977, the year
governments began to change hands. The one covariate is whether the
government holds a majority that month. The 38th was sworn in with 58 votes.

Data. ELECTIONS: Wikipedia's page of each election. GOVERNMENTS: Wikipedia's
table of cabinets ("Cabinet of Israel"). MINORITY: the spells in which the
coalition held fewer than 61 seats, opened by the date a party or a member
left as the government's own page gives it, closed by a party joining, the
next election or a replacement. The pages give the dates and not always the
seats left, so the seat arithmetic is ours. All read on 22 December 2026.

Models for the monthly chance of an election while a Knesset sits:
  flat       one rate for every month (before the legal end of the term)
  aging      two rates, before and after month 24
  minority   one rate with a majority, another without
  both       the minority ratio on top of the two ages
Rates have Gamma(1/2) priors with a mean of one election in 36 months; the legal
end of the term is an election with certainty.

THE RULE, written before the run (22 December 2026):
  1. Each model predicts the month of every Knesset's end with that Knesset
     left out of the fit. The published model is the one with the best mean
     log score, except that a model with the minority term must beat the same
     model without it in log score and not lose to it on the Brier score of
     "an election within 12 months" and "within 24 months" counted from each
     month a government was in office; otherwise the term is dropped.
  2. The published odds carry the uncertainty of the rates (draws from their
     posterior), and the page shows both cases: the government stays a
     minority, or wins a majority when Ra'am joins it (62 seats). If the
     minority term is dropped the two are the same, and one is shown.
  3. The dates of TIMING are replaced by the published model's, whatever they
     do to the seat forecast.
"""
from __future__ import annotations   # the venv is Python 3.9

import json

import numpy as np
import pandas as pd

import record

OUT = record.PROCESSED_DIR / "next" / "survival.json"
ELECTIONS = ["1977-05-17", "1981-06-30", "1984-07-23", "1988-11-01", "1992-06-23", "1996-05-29", "1999-05-17", "2003-01-28",
             "2006-03-28", "2009-02-10", "2013-01-22", "2015-03-17", "2019-04-09", "2019-09-17", "2020-03-02", "2021-03-23",
             "2022-11-01", "2026-10-27"]
# the election each of these Knessets was due to have by law (Basic Law: The Knesset, s.9: the third Tuesday of
# Heshvan in the year its four years end, the first Tuesday after a leap year; tests/test_outlook.py recomputes them).
# A Knesset served its full term only if the election was held on that date: 1988 and 2026.
DUE = ["1981-11-03", "1985-11-05", "1988-11-01", "1992-11-03", "1996-10-29", "2000-10-31", "2003-10-28", "2007-10-30",
       "2010-10-26", "2013-10-22", "2017-11-07", "2019-11-05", "2023-10-31", "2023-10-31", "2024-11-05", "2025-11-11",
       "2026-10-27"]
SCHEDULED = "2030-10-29"
NO_GOVERNMENT = ("2019-04-09", "2019-09-17")      # elected and dissolved without a government
# number, prime minister, took office, the next government took office, ended without a Knesset election
GOVERNMENTS = [
    (18, "Begin", "1977-06-21", "1981-08-05", False), (19, "Begin", "1981-08-05", "1983-10-10", True),
    (20, "Shamir", "1983-10-10", "1984-09-13", False), (21, "Peres", "1984-09-13", "1986-10-20", True),
    (22, "Shamir", "1986-10-20", "1988-12-22", False), (23, "Shamir", "1988-12-22", "1990-06-11", True),
    (24, "Shamir", "1990-06-11", "1992-07-13", False), (25, "Rabin", "1992-07-13", "1995-11-22", True),
    (26, "Peres", "1995-11-22", "1996-06-18", False), (27, "Netanyahu", "1996-06-18", "1999-07-06", False),
    (28, "Barak", "1999-07-06", "2001-03-07", True), (29, "Sharon", "2001-03-07", "2003-02-28", False),
    (30, "Sharon", "2003-02-28", "2006-05-04", False), (31, "Olmert", "2006-05-04", "2009-03-31", False),
    (32, "Netanyahu", "2009-03-31", "2013-03-18", False), (33, "Netanyahu", "2013-03-18", "2015-05-14", False),
    (34, "Netanyahu", "2015-05-14", "2020-05-17", False), (35, "Netanyahu", "2020-05-17", "2021-06-13", False),
    (36, "Bennett", "2021-06-13", "2022-12-29", False), (37, "Netanyahu", "2022-12-29", "2026-12-10", False),
]
# [from, to) with fewer than 61 coalition seats; why it opened, why it closed. Caretaker months after an election
# (2019 and 2020 among them) are not counted. Early 1981, when Hurvitz left Begin, is not counted either: no source
# found gives the number of seats that remained.
MINORITY = [
    ("1982-05-18", "1982-07-26", "two Likud MKs leave Begin: 59 seats", "Tehiya joins"),
    ("1990-03-15", "1990-06-11", "Shamir dismisses the Alignment and loses a confidence vote", "a new Shamir government"),
    ("1992-01-21", "1992-06-23", "Tehiya and Moledet leave Shamir", "election"),
    ("1993-09-14", "1996-05-29", "Shas leaves Rabin; 56 seats, later 58 with Yiud", "election"),
    ("2000-06-22", "2001-03-07", "Meretz, then Shas, NRP and Yisrael BaAliyah leave Barak", "replaced after the vote for prime minister"),
    ("2002-11-02", "2003-01-28", "Labor leaves Sharon", "election"),
    ("2004-06-08", "2005-01-10", "National Union leaves Sharon, then NRP and Shinui", "Labor joins"),
    ("2005-11-23", "2006-03-28", "Labor leaves; Sharon founds Kadima", "election"),
    ("2014-12-02", "2015-03-17", "Netanyahu dismisses Lapid and Livni", "election"),
    ("2022-04-06", "2022-11-01", "Silman leaves Bennett", "election"),
    ("2025-07-15", "2026-10-27", "United Torah Judaism, then Shas, leave Netanyahu", "election"),
]
START = "2026-12-10"          # the 38th government is sworn in
AGE = 24                      # months: the split of the `aging` model
PRIOR = (0.5, 0.5 * 36)       # Gamma(shape, months)
MODELS = ("flat", "aging", "minority", "both")
MIN_NOTICE = 3                # months from today with no election: a dissolved Knesset votes after about three months (81 days at the least, in 2020)
# from the vote that dissolves a Knesset to the election: every dissolution since 2012
NOTICE = [("2012-10-16", "2013-01-22"), ("2014-12-08", "2015-03-17"), ("2018-12-26", "2019-04-09"), ("2019-05-30", "2019-09-17"),
          ("2019-12-12", "2020-03-02"), ("2020-12-23", "2021-03-23"), ("2022-06-30", "2022-11-01"), ("2026-07-17", "2026-10-27")]
N = 20_000
SEED = 20301029
M = 365.25 / 12


def months(a, b) -> float:
    return (pd.Timestamp(b) - pd.Timestamp(a)).days / M


LEAD = round(float(np.mean([months(a, b) for a, b in NOTICE])), 1)


def in_minority(day) -> bool:
    return any(pd.Timestamp(a) <= day < pd.Timestamp(b) for a, b, *_ in MINORITY)


def knessets() -> list:
    """One row per Knesset: for each month from its election, was the government of the day in
    the minority; and whether its last month ended in an election (always, up to the 25th)."""
    out = []
    for a, b, due in zip(ELECTIONS[:-1], ELECTIONS[1:], DUE):
        n = max(1, int(round(months(a, b))))
        mino = [in_minority(pd.Timestamp(a) + pd.Timedelta(days=(k + 0.5) * M)) for k in range(n)]
        out.append({"from": a, "to": b, "n": n, "minority": np.array(mino), "full": b == due, "term": int(round(months(a, due)))})
    return out


def cell(model: str, k: np.ndarray, mino: np.ndarray) -> np.ndarray:
    """The rate cell of each month."""
    old = (np.asarray(k) >= AGE).astype(int)
    m = np.asarray(mino).astype(int)
    return {"flat": 0 * old, "aging": old, "minority": m, "both": old + 2 * m}[model]


def fit(rows: list, model: str) -> np.ndarray:
    """Posterior (shape, months) of each cell's monthly rate. The election that ends a full term is
    the law's, not a hazard: it adds months and no event. `both` shares its minority ratio across ages."""
    a, b = np.full(4, PRIOR[0]), np.full(4, PRIOR[1])
    for r in rows:
        c = cell(model, np.arange(r["n"]), r["minority"])
        np.add.at(b, c, 1.0)
        if not r["full"]:
            a[c[-1]] += 1.0
    if model == "both":      # rate(age, minority) = rate(age) x ratio, by moments
        aa, ab = fit(rows, "aging")
        ma, mb = fit(rows, "minority")
        ratio = (ma[1] / mb[1]) / ((ma.sum() - ma[2:].sum()) / (mb.sum() - mb[2:].sum()))
        base = (ma[0] / mb[0]) / ((ma.sum() - ma[2:].sum()) / (mb.sum() - mb[2:].sum()))
        a, b = np.array([aa[0], aa[1], aa[0], aa[1]]), np.array([ab[0] / base, ab[1] / base, ab[0] / ratio, ab[1] / ratio])
    return np.array([a, b])


def hazard(par: np.ndarray, model: str, k, mino) -> np.ndarray:
    """Predictive monthly chance under the Gamma posterior: 1 - E exp(-rate)."""
    a, b = par
    h = 1.0 - (b / (b + 1.0)) ** a
    return h[cell(model, k, mino)]


def grade(rows: list) -> dict:
    out = {}
    for model in MODELS:
        ll, brier = [], {12: [], 24: []}
        for i, r in enumerate(rows):
            par = fit(rows[:i] + rows[i + 1:], model)
            h = hazard(par, model, np.arange(r["n"]), r["minority"])
            ll.append(float(np.log1p(-h[:-1]).sum() + (0.0 if r["full"] else np.log(h[-1]))))
            for w in brier:
                for k in range(1, r["n"]):           # from month k, the government stays what it is that month
                    kk = np.arange(k, k + w)
                    hh = np.where(kk >= r["term"] - 1, 1.0, hazard(par, model, kk, np.full(w, r["minority"][k])))
                    brier[w].append((1.0 - np.prod(1.0 - hh) - (r["n"] - k <= w)) ** 2)
        out[model] = {"log": round(float(np.mean(ll)), 3), "brier12": round(float(np.mean(brier[12])), 3),
                      "brier24": round(float(np.mean(brier[24])), 3)}
    return out


def choose(g: dict) -> str:
    """The rule, 1."""
    better = lambda a, b: g[a]["log"] > g[b]["log"] and g[a]["brier12"] <= g[b]["brier12"] and g[a]["brier24"] <= g[b]["brier24"]
    pool = ["flat", "aging"] + [m for m, b in (("minority", "flat"), ("both", "aging")) if better(m, b)]
    return max(pool, key=lambda m: g[m]["log"])


def replaceable() -> float:
    """Months in which a government could be replaced in its own Knesset: from the day it took office to its
    replacement, or to the dissolution before the next election. Its months as a caretaker do not count."""
    end = lambda g: pd.Timestamp(g[3]) if g[4] else min(pd.Timestamp(e) for e in ELECTIONS if e > g[2]) - pd.Timedelta(days=LEAD * M)
    return float(sum((end(g) - pd.Timestamp(g[2])).days / M for g in GOVERNMENTS))


def simulate(rows: list, model: str, today: str, minority: bool, rng) -> dict:
    """N draws of what ends the 38th government and when: months after today of the next election and of a
    replacement inside the Knesset."""
    par = fit(rows, model)
    rate = rng.gamma(par[0], 1.0, size=(N, 4)) / par[1]
    age0, last = months(ELECTIONS[-1], today), int(np.ceil(months(today, SCHEDULED)))
    k = np.arange(last)
    c = cell(model, age0 + k, np.full(last, minority))
    p = 1.0 - np.exp(-rate[:, c])
    p[:, :MIN_NOTICE] = 0.0
    p[:, -1] = 1.0
    hit = rng.random((N, last)) < p
    month = hit.argmax(axis=1)
    election = np.where(month == last - 1, months(today, SCHEDULED), month + rng.random(N))
    n_rep, exposure = sum(g[4] for g in GOVERNMENTS), replaceable()
    r2 = rng.gamma(n_rep + 0.5, 1.0, N) / (exposure + 0.5 * 100)
    replaced = rng.exponential(1.0 / r2)
    return {"election": election, "replaced": replaced}


def build(today: str = None) -> dict:
    rows = knessets()
    g = grade(rows)
    model = choose(g)
    today = str(pd.Timestamp.today().date()) if today is None else today
    lead = LEAD
    grid = [str((pd.Timestamp("2027-01-01") + pd.DateOffset(months=3 * i)).date()) for i in range(1, 16)] + [SCHEDULED]
    cases = {}
    for name, mino in (("minority", True), ("majority", False)):
        s = simulate(rows, model, today, mino, np.random.default_rng(SEED))      # the same random numbers in both
        falls = np.minimum(np.maximum(s["election"] - lead, 0.0), s["replaced"])
        at = lambda x, d: round(float((x <= months(today, d)).mean()), 3)
        cases[name] = {"election_by": [at(s["election"], d) for d in grid], "falls_by": [at(falls, d) for d in grid],
                       "median_election": str((pd.Timestamp(today) + pd.Timedelta(days=float(np.median(s["election"])) * M)).date()),
                       "median_fall": str((pd.Timestamp(today) + pd.Timedelta(days=float(np.median(falls)) * M)).date()),
                       "replaced_first": round(float((s["replaced"] < np.maximum(s["election"] - lead, 0.0)).mean()), 3),
                       # in office until the election at the end of the term: no early election and no replacement
                       "lasts": round(float(((s["election"] >= months(today, SCHEDULED) - 1e-9) & (s["replaced"] >= s["election"] - lead)).mean()), 3),
                       "full_term": round(float((s["election"] >= months(today, SCHEDULED) - 1.0).mean()), 3)}
    # the 38th government already exists. The rule was written for all Knessets, so the published odds keep the two
    # of 2019; the page says what leaving them out would do
    s = simulate([r for r in rows if r["from"] not in NO_GOVERNMENT], model, today, True, np.random.default_rng(SEED))
    falls = np.minimum(np.maximum(s["election"] - lead, 0.0), s["replaced"])
    formed = {"lasts": round(float(((s["election"] >= months(today, SCHEDULED) - 1e-9) & (s["replaced"] >= s["election"] - lead)).mean()), 3),
              "median_fall": str((pd.Timestamp(today) + pd.Timedelta(days=float(np.median(falls)) * M)).date())}
    par = {m: fit(rows, m) for m in MODELS}
    exp_m = sum(int(r["minority"].sum()) for r in rows)
    ev_m = sum(int(r["minority"][-1]) for r in rows if not r["full"])
    return {"as_of": today, "government": START, "scheduled": SCHEDULED, "grid": grid, "model": model, "grades": g,
            "notice_months": lead, "cases": cases, "one_case": cases["minority"] == cases["majority"], "without_2019": formed,
            "rates": {m: [[round(float(x), 2), round(float(y), 1)] for x, y in zip(*par[m])][: 1 if m == "flat" else 4 if m == "both" else 2]
                      for m in MODELS},
            "record": {"knessets": len(rows), "months": int(sum(r["n"] for r in rows)), "minority_months": exp_m,
                       "early_elections_from_minority": ev_m,
                       "early_elections": int(sum(not r["full"] for r in rows)), "full_terms": int(sum(r["full"] for r in rows)),
                       "replaced": int(sum(x[4] for x in GOVERNMENTS)), "governments": len(GOVERNMENTS)},
            "terms": [{"from": r["from"], "to": r["to"], "months": round(months(r["from"], r["to"]), 1)} for r in rows],
            "governments": [{"n": n, "pm": pm, "from": a, "to": b, "months": round(months(a, b), 1), "replaced": c}
                            for n, pm, a, b, c in GOVERNMENTS],
            "minority": [{"from": a, "to": b, "months": round(months(a, b), 1), "why": w, "end": e} for a, b, w, e in MINORITY]}


def timing(d: dict = None) -> list:
    """The scenario dates of next_model.TIMING with the model's chances: the half-years to 2030."""
    d = json.loads(OUT.read_text(encoding="utf-8")) if d is None else d
    dates = ["2027-05-25", "2027-11-02", "2028-04-25", "2028-10-31", "2029-04-24", "2029-10-30", "2030-04-30", SCHEDULED]
    edge = ["2027-07-01", "2028-01-01", "2028-07-01", "2029-01-01", "2029-07-01", "2030-01-01", "2030-07-01", SCHEDULED]
    by = dict(zip(d["grid"], d["cases"]["minority"]["election_by"]))
    cum = [by[e] for e in edge[:-1]] + [1.0]
    return [(x, round(c - p, 3)) for x, c, p in zip(dates, cum, [0.0] + cum[:-1])]


if __name__ == "__main__":
    d = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(d["record"])
    for m in MODELS:
        print(f"{m:9s} {d['grades'][m]}  rates (events, months) {d['rates'][m]}")
    print("published:", d["model"], "| notice", d["notice_months"], "months")
    for c, v in d["cases"].items():
        print(c, "median election", v["median_election"], "median fall", v["median_fall"], "replaced first", v["replaced_first"],
              "full term", v["full_term"]); print("  falls by", dict(zip(d["grid"], v["falls_by"])))
    print("timing", timing(d))
