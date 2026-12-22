"""The between-elections model graded on past elections (dossier s.79).

    RECORD_2026=1 MODEL_CONFIG=next python src/validate_next.py
        -> data/processed/next/backtest.json (+ backtest_draws.npz, the seat draws)

The next-election forecast (next_model.py) was published with its parts
graded (the horizon curve s.78.3, the projection s.76) but not the whole.
This module runs the whole chain where the record allows it: for every
election with polls that far out, the harness's fit on the polls up to D-180,
D-365 and D-730 (those of the 26 weeks before that day), the walk for the
weeks the level curve gives that distance, and the graded projection. The
error record, the horizon curve and every calibration leave the graded
election out.

What is scored. Lists merge, split and appear between a poll a year out and
the ballot, and the model says it does not know which. So the primary units
are the four that keep their meaning: the Netanyahu bloc (the right-religious
bloc before 2019), Likud, the Arab lists and Shas + UTJ, in seats. Lists that
polled then and ran later under the same ids are scored too and reported.

Corrected on 22 December 2026, after an audit (s.87); the rule below is as
it was. Likud ran with Yisrael Beytenu in 2013, so for 2013 and 2015 the
unit is the two together, in the forecast, the result and the reference; it
had set one against the other. Yamina counts in Netanyahu's bloc in the
results of September 2019 and 2020, which the reference starts from. The
score list by list holds only lists that can be matched to a row of the
result; it had counted the others as lists that won nothing.

Arms.
  level     the published model: weeks from the level curve, leave-one-out
  calendar  the same chain with the calendar distance (an unlimited walk)
  still     no walk after the last poll: the eve error stack alone
  result    the reference without polls: the last election's result, with a
            normal error whose sd is the leave-one-out root mean square of the
            change between consecutive elections, unit by unit

THE RULE, written before the run (22 December 2026):
  1. The model may carry the tools built on it (mergers, the next government,
     the odds of a condition) only if `level` beats `result` on the mean CRPS
     over the four units, pooled over the election-distances with one vote per
     election, and its 90% ranges cover between 80% and 97% of the units.
  2. `level` stays the published arm unless `calendar` or `still` beats it on
     that mean CRPS by more than 0.05 seat AND in at least two thirds of the
     elections; then that arm replaces it.
  3. If 1 fails, the tools say so where they show a chance, and the model is
     widened by the factor that brings coverage to 90%, leave-one-out, and is
     graded again by 1.
  4. The chance that the bloc reaches 61: its Brier score is reported beside
     0.25 (a coin). With six elections it decides nothing.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
import sys
import time
import warnings

import numpy as np
import pandas as pd

import record

warnings.filterwarnings("ignore")

import bayes_model as bm                # noqa: E402
import next_horizon as nh               # noqa: E402
import validate_bayes as vb             # noqa: E402

OUT = record.PROCESSED_DIR / "next" / "backtest.json"
DRAWS = record.PROCESSED_DIR / "next" / "backtest_draws.npz"
CACHE = record.PROCESSED_DIR / "harness_cache_next"
DISTANCES = (180, 365, 730)
WINDOW = 182            # days of polls before the as-of day
MIN_POLLS = 8
UNITS = nh.UNITS
JOINT = ("2013", "2015")      # elections whose Likud unit is Likud + Yisrael Beytenu: one list in 2013, two in 2009 and 2015
ARMS = ("level", "calendar", "still", "result")


def crps(x: np.ndarray, y: float) -> float:
    """CRPS of a sample: E|X - y| - E|X - X'| / 2."""
    s = np.sort(np.asarray(x, float))
    n = len(s)
    return float(np.abs(s - y).mean() - np.sum((2 * np.arange(1, n + 1) - n - 1) * s) / n ** 2)


def params_for(polls, results, cycle: str) -> dict:
    """The projection's parameters with the graded election left out (as validate_horizon)."""
    from validate_model import REGISTERED_PAIRS
    p = vb.decompose(exclude_cycle=cycle)
    p["trail"] = vb.trailing_likud_params(polls, results, exclude_cycle=cycle)
    p["new_lists"] = vb.new_lists_for_cycle(polls, cycle)
    p["nstrad"] = vb.new_straddler_params(exclude_cycle=cycle)
    p["pair_alias"] = vb._decomp_map(cycle)
    p["arab_tab"] = vb.arab_turnout_params(cycle)
    p["arab_lineage"] = bm.arab_lineage_share(exclude_cycle=cycle)
    p["haredi_lineage"] = bm.haredi_lineage_share(exclude_cycle=cycle)
    p["registered_pairs"] = REGISTERED_PAIRS[cycle]
    p["cycle"] = cycle
    vb.add_calibration_params(p, cycle)
    vb.add_threshold_params(p, cycle)
    return p


def actuals() -> dict:
    """{election: {unit: seats}} from the record, in the units of next_horizon."""
    from bias_audit import FAMILY_OF
    from house_effects import bloc_of_row
    from normalize import load_party_registry
    from validate_model import VAL_BLOC_OVERRIDES
    res = record.results()
    base = dict(zip(*[load_party_registry()[c] for c in ("party_id", "bloc")]))
    fam = lambda k: max((f := [FAMILY_OF.get(c, "other") for c in k.split("+")]), key=f.count)
    out = {}
    for cyc in nh.ELECTION_DAY:
        bloc = {**base, **(VAL_BLOC_OVERRIDES.get(cyc) or {}), **({"yamina": "netanyahu_bloc"} if cyc in ("2019s", "2020") else {})}
        r = res[res["cycle"].astype(str) == cyc].dropna(subset=["seats"])
        rows = list(zip(r["party_id"], r["seats"]))
        out[cyc] = {"nb": sum(s for k, s in rows if bloc_of_row(k, bloc) == "netanyahu_bloc"),
                    "likud": sum(s for k, s in rows if "likud" in k.split("+")),
                    "likud_yb": sum(s for k, s in rows if {"likud", "yisrael_beytenu"} & set(k.split("+"))),
                    "arab": sum(s for k, s in rows if fam(k) == "arab"),
                    "haredi": sum(s for k, s in rows if fam(k) == "haredi")}
    return out


def value(act: dict, cyc: str, unit: str, scored: str = None) -> float:
    """The seats of a unit in election cyc, as the election `scored` defines the unit (JOINT)."""
    return act[cyc]["likud_yb" if unit == "likud" and (scored or cyc) in JOINT else unit]


def level_weeks(h: int, par, rate: float) -> float:
    lv = {"d2": par[1], "t_days": par[2]}
    gain = lv["d2"] * (np.exp(-10.0 / lv["t_days"]) - np.exp(-max(h, 10) / lv["t_days"]))
    return float(max(gain, 0.0) / rate)


def run(only=None) -> dict:
    from next_model import walk_rate
    from validate_model import PAST_PAIRS, VAL_BLOC_OVERRIDES
    polls = pd.read_csv(record.PROCESSED_DIR / "polls.csv", parse_dates=["fieldwork_end"])
    polls["cycle"] = polls["cycle"].astype(str)
    results, act, months = record.results(), actuals(), nh.monthly_errors()
    order = list(nh.ELECTION_DAY)
    rows, lists, keep = [], [], {}
    for cyc in order:
        eday = pd.Timestamp(nh.ELECTION_DAY[cyc])
        prev = order[order.index(cyc) - 1] if order.index(cyc) else None
        params = None
        for h in DISTANCES:
            if only and (cyc, h) not in only:
                continue
            asof = eday - pd.Timedelta(days=h)
            d = polls[(polls["cycle"] == cyc) & (polls["fieldwork_end"] <= asof)
                      & (polls["fieldwork_end"] > asof - pd.Timedelta(days=WINDOW))]
            if d.loc[d["sums_ok"], "poll_id"].nunique() < MIN_POLLS:
                continue
            t0 = time.time()
            if params is None:
                params = params_for(polls, results, cyc)
            frame = vb.harness_frame(pd.concat([polls[polls["cycle"] != cyc], d]), cyc, eday, asof, verbose=False)
            data = vb.harness_prepare(frame, asof)
            idata = vb.load_or_fit(CACHE / f"{cyc}_L{h}.nc", data, 400, 400)
            post = idata.posterior
            par, _ = nh.fit(months[months["cycle"] != cyc], "level")
            vb.project_cycle.job = f"{cyc}_D{h}"
            # the harness drops a list unpolled for WITHDRAWN_WEEKS before the as-of day. Between elections weeks pass with
            # no poll at all (2013 at D-180), so the weeks are counted from the last poll (a bug fix, 22 Dec 2026: before it
            # every 2013 list was dropped and the shares were 0/0)
            quiet = -int(np.max(data["last_obs_day"]))
            layers = {"gone_days": 7 * vb.WITHDRAWN_WEEKS + quiet, "gone_gate": 10_000}
            proj = lambda w: vb.project_cycle(data, idata, eday, vb.CYCLE_THRESHOLD.get(cyc, vb.THRESHOLD), PAST_PAIRS[cyc],
                                              params, VAL_BLOC_OVERRIDES.get(cyc), np.random.default_rng(bm.SEED + h),
                                              layers=layers, weeks_override=w)
            seats0, blocs, base, comp_of = proj(0.0)
            fams = np.asarray(vb.project_cycle.last_fams)
            nb = np.flatnonzero(np.asarray(blocs) == "netanyahu_bloc")
            z, tau = last_state(post)
            rate = walk_rate(z, tau, nb, np.random.default_rng(bm.SEED + 5))
            weeks = {"level": level_weeks(h, par, rate), "calendar": h / 7.0, "still": 0.0}
            mine = {"likud", "yisrael_beytenu"} if cyc in JOINT else {"likud"}
            lk = [i for i, c in enumerate(data["components"]) if mine & set(c.split("+"))]
            cols = {"nb": nb, "likud": lk, "arab": np.flatnonzero(fams == "arab"), "haredi": np.flatnonzero(fams == "haredi")}
            res = vb.apply_decomp(results[results["cycle"].astype(str) == cyc], cyc)
            y_list, known = np.zeros(seats0.shape[1]), np.zeros(seats0.shape[1], bool)
            for r in res.itertuples():
                hit = {comp_of[c] for c in r.party_id.split("+") if c in comp_of}
                if len(hit) == 1:
                    i = hit.pop()
                    y_list[i] += 0 if pd.isna(r.seats) else r.seats
                    known[i] = True
            for arm in ("level", "calendar", "still"):
                seats = seats0 if arm == "still" else proj(weeks[arm])[0]
                assert (seats.sum(axis=1) == 120).all(), f"{cyc} D-{h} {arm}: a draw does not hold 120 seats"
                if arm == "level":
                    keep[f"{cyc}_{h}"] = seats.astype(np.uint8)
                    keep[f"{cyc}_{h}_lists"] = np.array(data["components"])
                for u, c in cols.items():
                    x = seats[:, c].sum(axis=1).astype(float)
                    lo, hi = np.percentile(x, [5, 95])
                    y = value(act, cyc, u)
                    rows.append({"cycle": cyc, "days": h, "arm": arm, "unit": u, "y": y, "mean": float(x.mean()),
                                 "sd": float(x.std()), "lo": float(lo), "hi": float(hi), "crps": crps(x, y),
                                 "p61": float((x >= 61).mean()) if u == "nb" else None})
                on = known & ((seats.mean(axis=0) >= 0.5) | (y_list > 0))
                lists.append({"cycle": cyc, "days": h, "arm": arm, "n": int(on.sum()), "seats_matched": int(y_list.sum()),
                              "crps": float(np.mean([crps(seats[:, i], y_list[i]) for i in np.flatnonzero(on)])),
                              "cover": float(np.mean([(np.percentile(seats[:, i], 5) <= y_list[i] <= np.percentile(seats[:, i], 95))
                                                      for i in np.flatnonzero(on)]))})
            if prev is not None:
                rng = np.random.default_rng(bm.SEED + 7)
                for u in UNITS:
                    ch = [value(act, b, u) - value(act, a, u, b) for a, b in zip(order[:-1], order[1:]) if b != cyc]
                    y = value(act, cyc, u)
                    x = value(act, prev, u, cyc) + rng.standard_normal(4000) * float(np.sqrt(np.mean(np.square(ch))))
                    lo, hi = np.percentile(x, [5, 95])
                    rows.append({"cycle": cyc, "days": h, "arm": "result", "unit": u, "y": y, "mean": float(x.mean()),
                                 "sd": float(x.std()), "lo": float(lo), "hi": float(hi), "crps": crps(x, y),
                                 "p61": float((x >= 60.5).mean()) if u == "nb" else None})
            print(f"{cyc} D-{h}: {data['n_polls']} polls, {time.time() - t0:.0f}s, weeks level {weeks['level']:.1f} "
                  f"calendar {weeks['calendar']:.0f}; bloc {act[cyc]['nb']}, level mean "
                  f"{[r['mean'] for r in rows if r['cycle'] == cyc and r['days'] == h and r['arm'] == 'level' and r['unit'] == 'nb'][0]:.1f}", flush=True)
    return {"rows": rows, "lists": lists, "draws": keep}


def last_state(post) -> tuple:
    """(latent of the last week, weekly drift), one row per posterior draw."""
    name = "zc" if "zc" in post else "z"
    z = post[name].values
    z = z.reshape((-1,) + z.shape[2:])[:, -1, :]
    tau = post["tau"].values
    return z - z.mean(axis=1, keepdims=True), tau.reshape((-1,) + tau.shape[2:])


def grade(rows: list, lists: list) -> dict:
    """The rule's numbers: one vote per election, distances averaged inside it."""
    d = pd.DataFrame(rows)
    have = d[d["arm"] == "result"][["cycle", "days"]].drop_duplicates()
    d = d.merge(have, on=["cycle", "days"])                   # the elections every arm can be scored on
    d["in"] = (d["lo"] <= d["y"]) & (d["y"] <= d["hi"])
    per = d.groupby(["arm", "cycle"]).agg(crps=("crps", "mean"), cover=("in", "mean"))
    arms = {a: {"crps": round(float(per.loc[a, "crps"].mean()), 3), "cover": round(float(per.loc[a, "cover"].mean()), 3),
                "units": {u: round(float(d[(d["arm"] == a) & (d["unit"] == u)].groupby("cycle")["crps"].mean().mean()), 2) for u in UNITS},
                "by_days": {int(h): round(float(g["crps"].mean()), 3) for h, g in d[d["arm"] == a].groupby("days")}}
            for a in ARMS}
    nb = d[d["unit"] == "nb"].copy()
    nb["brier"] = (nb["p61"] - (nb["y"] >= 61)) ** 2
    for a in ARMS:
        arms[a]["brier61"] = round(float(nb[nb["arm"] == a].groupby("cycle")["brier"].mean().mean()), 3)
    lv = per.loc["level", "crps"]
    wins = {a: int((lv < per.loc[a, "crps"]).sum()) for a in ARMS if a != "level"}
    n = len(lv)
    one = arms["level"]["crps"] < arms["result"]["crps"] and 0.80 <= arms["level"]["cover"] <= 0.97
    better = [a for a in ("calendar", "still") if arms["level"]["crps"] - arms[a]["crps"] > 0.05 and n - wins[a] >= 2 * n / 3]
    L = pd.DataFrame(lists)
    return {"elections": sorted(per.loc["level"].index), "n": n, "election_distances": int(len(have)), "arms": arms,
            "level_wins_against": wins,
            "lists": {a: {"crps": round(float(g.groupby("cycle")["crps"].mean().mean()), 3),
                          "cover": round(float(g.groupby("cycle")["cover"].mean().mean()), 3)} for a, g in L.groupby("arm")},
            "rule": {"1_beats_result_and_covers": bool(one), "2_replaced_by": better or None}}


def main() -> int:
    if not record.NEXT:
        raise SystemExit("run with RECORD_2026=1 MODEL_CONFIG=next")
    only = [(a.split(":")[0], int(a.split(":")[1])) for a in sys.argv[1:]] or None
    r = run(only)
    if only:
        print(json.dumps([{k: (round(v, 2) if isinstance(v, float) else v) for k, v in x.items()} for x in r["rows"]], indent=None)[:3000])
        return 0
    g = grade(r["rows"], r["lists"])
    OUT.write_text(json.dumps({"grade": g, "rows": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in x.items()} for x in r["rows"]],
                               "lists": r["lists"]}, indent=1) + "\n")
    np.savez_compressed(DRAWS, **r["draws"])
    print(json.dumps(g, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
