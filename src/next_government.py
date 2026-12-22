"""Who governs after the next election (dossier s.83).

    RECORD_2026=1 MODEL_CONFIG=next python src/next_government.py [--grade]
        -> data/processed/next/government.json

The formation tree of 2026 (government_formation.py), run on the simulations
of the next election, with three changes:
  route    a government short of 61 with a haredi party inside, sworn in
           because Ra'am votes for it from outside and the Joint List
           abstains: the 38th government, which the tree could not produce
  record   2026 joins the deadlocks that ended in a government: 2 of 8
           went back to the voters
  update   each behaviour the 2026 talks tested moves by one observation:
           p' = (p n + x) / (n + 1), n the prior's own effective size
The prime minister is a role and not a person, because the leaders of 2030 are
unknown: the leader of the largest list on the side that governs, by the
record of LARGEST_LEADS; in a unity government, of the larger of Likud and the
change bloc's largest list.

THE RULE, written before the run (22 December 2026):
  1. The route is kept if, over the elections that decided nothing by
     arithmetic (no bloc at 61; 1984-2026, parliamentary), each scored with
     its own outcome left out, the mean log probability of what happened is
     higher with it than without it, and no outcome of 2019-2026 falls below
     three quarters of its probability without it (the tolerance of s.56).
  2. The whole chain is then graded: the seat simulations of the backtest
     (validate_next.py) through this tree, against the leave-one-out
     frequency with which each side has governed. If the chain's log score is
     not better, the page says that at this distance the model knows no more
     about who governs than the record does, and shows the record beside it.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
import sys
from collections import Counter

import numpy as np
import pandas as pd

import government_formation as gf
import record
import validate_formation as vf

OUT = record.PROCESSED_DIR / "next" / "government.json"
SIMS = record.PROCESSED_DIR / "next" / "sims.npz"
BACKTEST = record.PROCESSED_DIR / "next" / "backtest_draws.npz"
VECTORS = 100
L, R, S, U, Y, D, YB = vf.L, vf.R, vf.S, vf.U, vf.Y, vf.D, vf.YB
B = "Bennett 2026 + Yesh Atid"
REALIZED_2026 = dict(regime="parliamentary", realized=4, seats={
    L: 27, R: 13, S: 6, U: 7, Y: 21, B: 12, D: 8, YB: 7, vf.JL: 11, vf.RA: 8},
    note="Eisenkot: Yashar, the Democrats, YB, Yesh Atid and UTJ; Ra'am votes for it from outside, the Joint List abstains (58-50).")
HISTORY = {**vf.HISTORY, "2026": REALIZED_2026}
RECORD = gf.DEADLOCK_RECORD + [("2026", 1, "parliamentary", False, "Eisenkot's minority government")]
ROUTE_TOLERANCE = 0.75
# what the 2026 talks showed: 1 = it happened. Amcha and the kingmakers won no seats: no evidence.
SEEN = {"utj_defects": 1, "shas_defects": 0, "liberman_haredi_ok": 1, "liberman_minority_ok": 1, "raam_supports": 1,
        "raam_joins": 0, "jl_supports": 1, "centre_defects": 0, "likud_sans_bibi": 0}
# governments formed after an election, 1977-2026: led by the largest list of the side that formed them.
# The exception is 2021: Bennett's Yamina had 7 seats and Yesh Atid 17.
LARGEST_LEADS = (15, 16)
SIDES = ("right", "change", "unity", "repeat")
SIDE_OF = {0: "right", 1: "right", 9: "right", 2: "change", 3: "change", 4: "change", 5: "change", 8: "change", 6: "unity", 7: "repeat"}
# the next model's lists -> the tree's columns
COLUMN = {"likud": L, "otzma": "Otzma Yehudit", "shas": S, "utj": U, "rzp": R, "yashar": Y, "bennett_2026": B, "yesh_atid": B,
          "democrats": D, "yisrael_beytenu": YB, "joint_list": gf.JOINT_LIST, "raam": gf.RAAM, "amcha_yisrael": gf.AMCHA,
          "zionist_home": "Reservists – Economic Party"}


def updated() -> dict:
    n = gf.BEHAVIOR_NEFF
    return {k: (p * n[k] + SEEN[k]) / (n[k] + 1) if k in SEEN else p for k, p in gf.BEHAVIOR.items()}


def repeat_draws(M: int, exclude=()) -> np.ndarray:
    rows = [r for r in RECORD if r[2] == "parliamentary" and r[0] not in exclude]
    k = sum(r[3] for r in rows)
    return np.random.default_rng(gf.SEED + 17).beta(gf.REPEAT_PRIOR[0] + k, gf.REPEAT_PRIOR[1] + len(rows) - k, M)


def run(draws: pd.DataFrame, centres: dict, route: bool, base=None, exclude=(), M=VECTORS, unaligned=None, unity=None):
    """The tree over M behaviour vectors. Yields (outcome, members, supplied) per vector."""
    prng, urng = np.random.default_rng(gf.SEED + 7), np.random.default_rng(gf.SEED + 31)
    rep = repeat_draws(M, exclude)
    for m in range(M):
        b = gf.draw_behavior(prng, base)
        if unity is not None:
            b["likud_sans_bibi"] = float(urng.beta(unity[0] * unity[1], (1 - unity[0]) * unity[1]))
        b.update(repeat_deadlock=rep[m], supply_route=route)
        oc, _ = gf.simulate_formation(draws, b, seed=gf.SEED + m, centres=centres, unaligned=unaligned)
        yield oc, gf.simulate_formation.last_member, gf.simulate_formation.last_supplied


def shares(draws, centres, route, **kw) -> np.ndarray:
    return np.mean([np.bincount(oc, minlength=10) / len(oc) for oc, _, _ in run(draws, centres, route, **kw)], axis=0)


def frame(seats: dict, n: int = 1000) -> pd.DataFrame:
    row = {c: 0 for c in vf.COLS + [B]}
    row.update(seats)
    return pd.DataFrame([row] * n)


def grade_route(centres: dict) -> dict:
    rows = []
    for cyc, h in HISTORY.items():
        nb = sum(h["seats"].get(c, 0) for c in gf.NB_CORE)
        ce = sum(h["seats"].get(c, 0) for c in gf.CENTRE)
        if h["regime"] != "parliamentary" or nb >= 61 or ce >= 61:
            continue
        kw = dict(exclude=(cyc,), unaligned=vf.KINGMAKERS, unity=vf.unity_prior(False, cyc))
        a, b = (shares(frame(h["seats"]), centres, r, **kw)[h["realized"]] for r in (False, True))
        rows.append({"cycle": cyc, "realized": gf.OUTCOMES[h["realized"]], "without": round(float(a), 4), "with": round(float(b), 4)})
    floor = 0.5 / (1000 * VECTORS)
    lg = lambda k: float(np.mean([np.log(max(r[k], floor)) for r in rows]))
    held = all(r["with"] >= ROUTE_TOLERANCE * r["without"] for r in rows if r["cycle"][:4] >= "2019")
    past = [r for r in rows if r["cycle"] != "2026"]
    lp = lambda k: round(float(np.mean([np.log(max(r[k], floor)) for r in past])), 3)
    return {"rows": rows, "log_without": round(lg("without"), 3), "log_with": round(lg("with"), 3), "tolerance_held": held,
            "past_only": {"without": lp("without"), "with": lp("with")}, "kept": bool(lg("with") > lg("without") and held)}


def side_record(exclude: str = None) -> dict:
    """How often each side has governed after an election since 1977 (Jeffreys over the four)."""
    n = Counter(SIDE_OF[h["realized"]] for c, h in HISTORY.items() if c != exclude)
    t = sum(n.values()) + 0.5 * len(SIDES)
    return {s: (n[s] + 0.5) / t for s in SIDES}


def side_counts() -> dict:
    n = Counter(SIDE_OF[h["realized"]] for h in HISTORY.values())
    return {s: n[s] for s in SIDES}


def roles(lists: list, seats: np.ndarray, cyc: str) -> pd.DataFrame:
    """A past field's simulated seats in the tree's columns: Likud, Shas and UTJ by name, the rest of the
    Netanyahu bloc as one, the largest opposition list as Yashar, Yisrael Beytenu, the others as the
    Democrats; Ra'am's and the other Arab lists; everything unaligned as a kingmaker."""
    from bias_audit import FAMILY_OF
    from house_effects import bloc_of_row
    from normalize import load_party_registry
    from validate_model import VAL_BLOC_OVERRIDES
    reg = load_party_registry()
    bloc = {**dict(zip(reg["party_id"], reg["bloc"])), **(VAL_BLOC_OVERRIDES.get(cyc) or {})}
    d = {c: np.zeros(len(seats), dtype=int) for c in vf.COLS + [B]}
    opp = [i for i, k in enumerate(lists) if bloc_of_row(k, bloc) == "opposition_bloc" and "yisrael_beytenu" not in k.split("+")]
    lead = max(opp, key=lambda i: seats[:, i].mean()) if opp else None
    for i, k in enumerate(lists):
        ids, b = k.split("+"), bloc_of_row(k, bloc)
        if any(FAMILY_OF.get(c) == "arab" for c in ids):
            # a joint Arab list holds Ra'am's four of its seats, as HISTORY splits it
            part = np.minimum(seats[:, i], 4) if "raam_taal" in ids or "raam" in ids or k == "joint_list" else 0
            d[vf.RA] += part
            d[vf.JL] += seats[:, i] - part
        else:
            c = (L if "likud" in ids else S if "shas" in ids else U if "utj" in ids else R if b == "netanyahu_bloc" else
                 Y if i == lead else YB if "yisrael_beytenu" in ids else D if b == "opposition_bloc" else vf.K1)
            d[c] += seats[:, i]
    return pd.DataFrame(d)


def grade_chain(centres: dict, route: bool) -> dict:
    z, rows = np.load(BACKTEST), []
    for key in sorted(k for k in z.files if not k.endswith("_lists")):
        cyc, h = key.split("_")
        df = roles([str(x) for x in z[key + "_lists"]], z[key][:2000].astype(int), cyc)
        p = shares(df, centres, route, exclude=(cyc,), unaligned=vf.KINGMAKERS, unity=vf.unity_prior(False, cyc), M=40)
        by = {s: float(sum(p[o] for o, x in SIDE_OF.items() if x == s)) for s in SIDES}
        was, base = SIDE_OF[HISTORY[cyc]["realized"]], side_record(cyc)
        rows.append({"cycle": cyc, "days": int(h), "was": was, "p": {s: round(v, 3) for s, v in by.items()},
                     "log": round(float(np.log(max(by[was], 1e-3))), 3), "record_log": round(float(np.log(base[was])), 3)})
    d = pd.DataFrame(rows).groupby("cycle")[["log", "record_log"]].mean()
    return {"rows": rows, "elections": len(d), "log": round(float(d["log"].mean()), 3), "record_log": round(float(d["record_log"].mean()), 3),
            "beats_record": bool(d["log"].mean() > d["record_log"].mean())}


def next_frame(seats: np.ndarray, lists: list) -> pd.DataFrame:
    d = {c: np.zeros(len(seats), dtype=int) for c in gf.NB_CORE + gf.CENTRE + [gf.JOINT_LIST, gf.RAAM, gf.AMCHA]}
    for k, i in enumerate(lists):
        c = COLUMN[i]
        d[c] = d.get(c, 0) + seats[:, k].astype(int)
    return pd.DataFrame(d)


def trio(x) -> list:
    return [round(float(np.mean(x)), 3), round(float(np.percentile(x, 5)), 3), round(float(np.percentile(x, 95)), 3)]


def forecast(centres: dict, route: bool) -> dict:
    from next_model import LISTS
    seats = np.load(SIMS)["next"]
    df = next_frame(seats, LISTS)
    ix = {i: k for k, i in enumerate(LISTS)}
    change = ["yashar", "bennett_2026", "yesh_atid", "democrats", "yisrael_beytenu"]
    s_ch = seats[:, [ix[i] for i in change]].astype(float)
    s_ch += np.random.default_rng(gf.SEED).random(s_ch.shape) * 0.01          # ties at random
    top, big = s_ch.argmax(axis=1), s_ch.max(axis=1)
    likud = seats[:, ix["likud"]]
    pair = (seats[:, ix["bennett_2026"]] > 0) + 2 * (seats[:, ix["yesh_atid"]] > 0)
    lead = np.random.default_rng(gf.SEED + 3)
    k, n = LARGEST_LEADS
    names = ["likud"] + change + ["other_change", "other_right", "none"]
    side, pm, occ, sup, coal = [], [], [], [], Counter()
    for oc, (cols, member, _), supplied in run(df, centres, route, base=updated()):
        g = np.array([SIDES.index(SIDE_OF[o]) for o in range(10)])[oc]
        side.append(np.bincount(g, minlength=4) / len(g))
        occ.append(np.bincount(oc, minlength=10) / len(oc))
        sup.append(supplied.mean())
        largest = lead.random(len(oc)) < lead.beta(k + 0.5, n - k + 0.5)
        who = np.where(g == 0, np.where(largest, 0, 7), np.where(g == 1, np.where(largest, 1 + top, 6),
                       np.where(g == 2, np.where(likud >= big, 0, 1 + top), 8)))
        pm.append(np.bincount(who, minlength=9) / len(who))
        # the tree has one column for Bennett 2026 and Yesh Atid; the page names only the one that holds seats
        code = ((member * (1 << np.arange(len(cols)))).sum(axis=1) * 4 + member[:, list(cols).index(B)] * pair) * 10 + oc
        for c, m in zip(*np.unique(code[oc != 7], return_counts=True)):
            coal[int(c)] += int(m)
        total = len(oc)
    inv, cid = {v: a for a, v in COLUMN.items() if v != B}, list(cols)
    top_c = []
    for c, m in coal.most_common(8):
        rest, o = divmod(c, 10)
        mask, who = divmod(rest, 4)
        ids = [x for j, x in enumerate(cid) if mask >> j & 1]
        top_c.append({"outcome": o, "side": SIDE_OF[o], "p": round(m / (total * VECTORS), 3),
                      "lists": [y for x in ids for y in ([n for k, n in enumerate(("bennett_2026", "yesh_atid")) if who >> k & 1] if x == B else [inv[x]] if x in inv else [])]})
    side, pm, occ = np.array(side), np.array(pm), np.array(occ)
    return {"sides": {s: trio(side[:, i]) for i, s in enumerate(SIDES)}, "pm": {x: trio(pm[:, i]) for i, x in enumerate(names)},
            "outcomes": [[gf.OUTCOMES[i], round(float(occ[:, i].mean()), 3)] for i in range(10)], "supplied": trio(sup), "coalitions": top_c,
            "vectors": VECTORS, "draws": int(total)}


def build() -> dict:
    centres = vf.centres_2026()
    g = grade_route(centres)
    chain = grade_chain(centres, g["kept"]) if BACKTEST.exists() else None
    prior, post = gf.BEHAVIOR, updated()
    return {"route": g, "chain": chain, "record": {s: round(v, 3) for s, v in side_record().items()},
            "record_counts": side_counts(),
            "behaviour": {k: [round(prior[k], 3), round(post[k], 3)] for k in SEEN}, "leads": LARGEST_LEADS,
            "deadlocks": [sum(r[3] for r in RECORD if r[2] == "parliamentary"), sum(r[2] == "parliamentary" for r in RECORD)],
            **(forecast(centres, g["kept"]) if SIMS.exists() else {})}


if __name__ == "__main__":
    if "--grade" in sys.argv:
        g = grade_route(vf.centres_2026())
        for r in g.pop("rows"):
            print(f"{r['cycle']:6s} {r['realized']:45s} {r['without']:.4f} -> {r['with']:.4f}")
        print(g)
        raise SystemExit
    if not record.NEXT:
        raise SystemExit("run with RECORD_2026=1 MODEL_CONFIG=next")
    d = build()
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print({k: v for k, v in d.items() if k not in ("route", "chain", "coalitions")})
    print("route", {k: v for k, v in d["route"].items() if k != "rows"})
    print("chain", d["chain"] and {k: v for k, v in d["chain"].items() if k != "rows"})
    for c in d.get("coalitions", []):
        print(c)
