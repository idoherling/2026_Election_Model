"""How wrong the polls were, by distance from the election: the long-range
part of the model for the next election (dossier s.78).

    python src/next_horizon.py      -> data/processed/next/horizon.json

The 2026 model walked each list forward as a random walk fitted inside one
campaign and graded up to eight weeks out. A next-election forecast needs
horizons of months and years, where that walk keeps widening without limit.
This module measures the question on the record instead: for each of the
nine elections, the monthly firm-balanced poll average of the Netanyahu
bloc (the right-religious bloc before 2019), as many months before the
vote as the archive reaches, against the result.

Three variance curves for the bloc's error at h days out are fitted and
graded leave-one-election-out:

    const   V0                       no growth with distance
    walk    V0 + r h                 the random walk
    level   V0 + D2 (1 - exp(-h/T))  growth that levels off

Each election-by-horizon-bin counts once, so the two elections with four
years of polls do not outvote the rest. The chosen curve gives drift(h),
the standard deviation of the bloc's movement between a poll average h days
out and the eve; next_model.py turns it into the number of weeks of walk
that produce the same movement.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
import warnings

import numpy as np
import pandas as pd

import record

warnings.filterwarnings("ignore")

OUT = record.PROCESSED_DIR / "next" / "horizon.json"
ELECTION_DAY = {"2009": "2009-02-10", "2013": "2013-01-22", "2015": "2015-03-17", "2019a": "2019-04-09",
                "2019s": "2019-09-17", "2020": "2020-03-02", "2021": "2021-03-23", "2022": "2022-11-01",
                "2026": "2026-10-27"}
BINS = [(0, 30), (31, 60), (61, 90), (91, 180), (181, 365), (366, 730), (731, 1500)]
UNITS = ["nb", "likud", "arab", "haredi"]
MODELS = ("const", "walk", "level")


def monthly_errors() -> pd.DataFrame:
    """One row per election and month before it: the firm-balanced poll
    average minus the result, in seats, for the bloc, Likud, the Arab lists
    and the haredi parties."""
    from bias_audit import FAMILY_OF
    from house_effects import bloc_of_row, per_poll_values
    from normalize import load_party_registry
    from validate_model import VAL_BLOC_OVERRIDES
    polls = pd.read_csv(record.PROCESSED_DIR / "polls.csv", parse_dates=["fieldwork_end"])
    polls["cycle"] = polls["cycle"].astype(str)
    polls = polls[polls["sums_ok"]]
    res = pd.concat([pd.read_csv(record.PROCESSED_DIR / "results.csv", dtype={"cycle": str}),
                     pd.read_csv(record.RECORD_2026_DIR / "results.csv", dtype={"cycle": str})])
    reg = load_party_registry()
    base = dict(zip(reg["party_id"], reg["bloc"]))

    def fam(pid):
        f = [FAMILY_OF.get(c, "other") for c in pid.split("+")]
        return max(f, key=f.count)

    rows = []
    for cyc, e in ELECTION_DAY.items():
        eday = pd.Timestamp(e)
        bloc = dict(base)
        bloc.update(VAL_BLOC_OVERRIDES.get(cyc) or {})
        r = res[res["cycle"] == cyc].dropna(subset=["seats"])
        pairs = list(zip(r["party_id"], r["seats"]))
        act = {"nb": sum(s for k, s in pairs if bloc_of_row(k, bloc) == "netanyahu_bloc"),
               "likud": sum(s for k, s in pairs if "likud" in k.split("+")),
               "arab": sum(s for k, s in pairs if fam(k) == "arab"),
               "haredi": sum(s for k, s in pairs if fam(k) == "haredi")}
        pc = polls[(polls["cycle"] == cyc) & (polls["fieldwork_end"] < eday)].copy()
        pc["h"] = (eday - pc["fieldwork_end"]).dt.days
        wide = per_poll_values(pc, "bloc", bloc_overrides=VAL_BLOC_OVERRIDES.get(cyc))
        is_lk = pc["party_id"].map(lambda k: "likud" in k.split("+"))
        f = pc["party_id"].map(fam)
        per = pd.DataFrame({
            "h": pc.groupby("poll_id")["h"].first(), "pollster": pc.groupby("poll_id")["pollster"].first(),
            "likud": pc[is_lk].groupby("poll_id")["seats"].sum(),
            "arab": pc[f == "arab"].groupby("poll_id")["seats"].sum(),
            "haredi": pc[f == "haredi"].groupby("poll_id")["seats"].sum()}).fillna({"likud": 0, "arab": 0, "haredi": 0})
        per["nb"] = wide["netanyahu_bloc"].reindex(per.index)
        per = per.dropna(subset=["nb"])
        per["month"] = (per["h"] // 30).astype(int)
        for m, g in per.groupby("month"):
            if len(g) < 3 and g["pollster"].nunique() < 2:
                continue
            avg = g.groupby("pollster")[UNITS].mean().mean()
            rows.append({"cycle": cyc, "month": int(m), "h": float(g["h"].mean()), "polls": len(g),
                         **{u: float(avg[u] - act[u]) for u in UNITS}})
    d = pd.DataFrame(rows)
    d["bin"] = pd.cut(d["h"], [-1] + [b for _, b in BINS], labels=[f"{a}-{b}" for a, b in BINS]).astype(str)
    # every election-by-bin counts once
    d["w"] = 1.0 / d.groupby(["cycle", "bin"])["h"].transform("size")
    return d


def variance(model: str, par, h):
    h = np.asarray(h, float)
    if model == "const":
        return np.full_like(h, par[0])
    if model == "walk":
        return par[0] + par[1] * h
    return par[0] + par[1] * (1.0 - np.exp(-h / par[2]))


def fit(d: pd.DataFrame, model: str, unit: str = "nb"):
    """Weighted Gaussian maximum likelihood, zero mean."""
    from scipy.optimize import minimize
    e, h, w = d[unit].values, d["h"].values, d["w"].values
    start = {"const": [np.log(9.0)], "walk": [np.log(9.0), np.log(0.05)],
             "level": [np.log(9.0), np.log(30.0), np.log(120.0)]}[model]

    def nll(lp):
        v = variance(model, np.exp(lp), h)
        return float(np.sum(w * 0.5 * (np.log(2 * np.pi * v) + e * e / v)))

    best = min((minimize(nll, np.array(start) + s, method="Nelder-Mead", options={"xatol": 1e-6, "fatol": 1e-9,
                                                                                   "maxiter": 4000})
                for s in (0.0, 0.7, -0.7)), key=lambda r: r.fun)
    return np.exp(best.x), best.fun


def grade(d: pd.DataFrame, unit: str = "nb") -> dict:
    """Leave one election out: weighted log score per election-bin and the
    coverage of the 90% range, for each curve."""
    out = {}
    for model in MODELS:
        nll = cov = wsum = 0.0
        for cyc in d["cycle"].unique():
            par, _ = fit(d[d["cycle"] != cyc], model, unit)
            t = d[d["cycle"] == cyc]
            v = variance(model, par, t["h"].values)
            nll += float(np.sum(t["w"] * 0.5 * (np.log(2 * np.pi * v) + t[unit] ** 2 / v)))
            cov += float(np.sum(t["w"] * (np.abs(t[unit]) <= 1.645 * np.sqrt(v))))
            wsum += float(t["w"].sum())
        out[model] = {"log_score": round(-nll / wsum, 4), "coverage_90": round(cov / wsum, 3)}
    return out


def drift_sd(h_days, par) -> np.ndarray:
    """sd of the bloc's movement between a poll average h days out and the
    eve (seats), on the level curve: sqrt(D2 (1 - exp(-h/T)))."""
    return np.sqrt(par["d2"] * (1.0 - np.exp(-np.asarray(h_days, float) / par["t_days"])))


SIZES = [(0.0, 3.25), (3.25, 6.0), (6.0, 100.0)]


def list_moves() -> dict:
    """How far one list's vote share moved between two consecutive elections
    it ran in under the same id, by its size at the first: the only record
    there is of single lists between elections (lists that merged, split or
    did not run again are not in it)."""
    rv = record.ran_vote_shares(dtype={"cycle": str})
    order = [c for c in ELECTION_DAY if c in set(rv["cycle"])]
    piv = rv.pivot_table(index="party_id", columns="cycle", values="vote_pct")
    rows = []
    for a, b in zip(order[:-1], order[1:]):
        both = piv[[a, b]].dropna()
        rows += [(float(r[a]), float(r[b])) for _, r in both.iterrows() if r[a] > 0 and r[b] > 0]
    out = []
    for lo, hi in SIZES:
        g = [(x, y) for x, y in rows if lo <= x < hi]
        lr = np.log([y / x for x, y in g]) if g else np.array([])
        out.append({"from_pct": lo, "to_pct": hi, "pairs": len(g),
                    "rms_log": round(float(np.sqrt(np.mean(lr ** 2))), 3) if len(g) else None,
                    "above_after": round(float(np.mean([y >= 3.25 for _, y in g])), 2) if g else None})
    return {"pairs": len(rows), "sizes": out}


def build() -> dict:
    d = monthly_errors()
    rms = lambda x, w: float(np.sqrt(np.sum(w * x * x) / np.sum(w)))
    table = []
    for lo, hi in BINS:
        g = d[d["bin"] == f"{lo}-{hi}"]
        table.append({"bin": f"{lo}-{hi}", "elections": int(g["cycle"].nunique()),
                      **{u: round(rms(g[u].values, g["w"].values), 2) for u in UNITS},
                      "nb_mean": round(float(np.sum(g["w"] * g["nb"]) / g["w"].sum()), 2)})
    fits = {}
    for model in MODELS:
        par, nll = fit(d, model)
        fits[model] = [round(float(x), 4) for x in par]
    lv = fits["level"]
    return {"elections": sorted(d["cycle"].unique()), "months": int(len(d)), "bins": table,
            "fits": fits, "grades": grade(d),
            "level": {"v0": lv[0], "d2": lv[1], "t_days": lv[2], "eve_sd": round(lv[0] ** 0.5, 2),
                      "drift_limit": round(lv[1] ** 0.5, 2)},
            "likud": {m: grade(d, "likud")[m] for m in MODELS}, "list_moves": list_moves()}


if __name__ == "__main__":
    out = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(f"{out['months']} election-months from {len(out['elections'])} elections")
    for r in out["bins"]:
        print(f"  {r['bin']:>9s} days  elections {r['elections']}  bloc {r['nb']:.1f} (mean {r['nb_mean']:+.1f})  "
              f"Likud {r['likud']:.1f}  Arab lists {r['arab']:.1f}  haredi {r['haredi']:.1f}")
    print("fits:", out["fits"])
    print("leave-one-election-out:", out["grades"])
    print("level curve:", out["level"])
    print("one list between two elections:", out["list_moves"])
