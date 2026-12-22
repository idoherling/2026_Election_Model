"""Where the votes of 2022 went in 2026: an estimate from the count of every polling station (dossier s.85).

    python src/voter_flows.py          -> data/processed/local/flows.json
    python src/voter_flows.py --quick  the same with fewer bootstrap draws, printed and not written

A ballot is secret, so no file says how one person voted twice. What the
stations show is that where a 2022 list was strong, some 2026 lists are
strong. This module turns that into a table: of the people who voted for a
list in 2022, the share that voted for each list in 2026, or did not vote.

Units. Every locality outside the envelope count. Stations are renumbered
between elections (in Ramla and Ashkelon a number says nothing about the
place it had in 2022), so a locality is split into its stations only where
the numbering held: at least eight station numbers are in both files with a
register within 25% of each other, and across them the shares of the lists
that ran under the same letters both times correlate at 0.75 or more on
average. The stations of such a locality that do not match enter together as
one unit. Everywhere else the whole locality is one unit. A unit whose
register grew or shrank by more than half is left out.

Model. In a unit, X = the share of its registered voters who chose each list
in 2022, or did not vote at the station; Y = the same for 2026. Y = X B, with
the rows of B positive and adding to 1. B is fitted by weighted least squares
separately in seven kinds of locality (by the 2022 vote: Arab, Druze, haredi,
religious-Zionist, right, centre-left, mixed), each pulled towards the
national matrix by a penalty chosen on held-out localities. The kinds are
added up and the table is scaled to the national totals of both elections,
which brings in the envelope votes and the growth of the register: people who
joined the register after 2022 are counted with those who did not vote then.

THE RULE, written on 22 December 2026 before any fit was run:

  R1  Held out. Localities are dealt into five folds, three times. On the
      localities a fit has not seen, the mean absolute error of the 2026
      shares (points of the register, over the thirteen lists and not voting,
      weighted by register) must be below that of uniform swing, taken in its
      better form (additive or proportional, each 2026 list tied to its 2022
      sources by kalpi_model.LINEAGE_2026), and below that of one national
      matrix. If the sector version loses to the national matrix, the national
      matrix is published. If neither beats uniform swing, nothing is.
  R2  Known answer. Elections are simulated on the real 2022 units from a
      known matrix that differs from the estimate, varies from place to place
      and depends on the place's politics (the bias this method is exposed
      to). The method must find it to within 3.0 points on average (weighted by
      the 2022 votes) with a correlation of at least 0.95. Otherwise nothing is
      published.
  R3  Ranges. The published 90% range is the bootstrap range over localities,
      widened by the one factor that makes it cover 90% of the known flows of
      R2. It is never narrowed.
  R4  Small and unsure flows. A flow under 10,000 votes is folded into "other
      lists". A flow is marked uncertain when half its range is wider than half
      its estimate.

Checks with no pass mark. Two more kinds of simulated election, in which one
voter in ten of every list stays home, or scatters over all the lists: how much
of that does the method find? And a comparison: the same code on 2021 -> 2022 beside the
matrix the Kolot Nodedim project measured for those two elections.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
import sys
import time

import numpy as np
import pandas as pd

import local_2026 as lo

OUT = lo.OUT / "flows.json"
SEED = 20261222
LISTS = {"2021": ["likud", "yesh_atid", "shas", "blue_white", "yamina", "labor", "utj", "yisrael_beytenu", "rzp", "joint_list",
                  "new_hope", "meretz", "raam", "small"],
         "2022": ["likud", "yesh_atid", "rzp", "blue_white", "shas", "utj", "yisrael_beytenu", "raam", "hadash_taal", "labor",
                  "meretz", "balad", "jewish_home", "small"],
         "2026": ["likud", "yashar", "together", "joint_list", "democrats", "raam", "yisrael_beytenu", "otzma", "utj", "shas",
                  "rzp", "zionist_home", "amcha_yisrael", "small"]}
NOT = "not"                      # did not vote (in a unit: not at this station)
SAME = ["likud", "shas", "utj", "yisrael_beytenu", "raam", "labor"]        # same letters both times (labor: אמת)
MIN_STATIONS, RATIO, CORR = 8, 1.25, 0.75
BLOC = {**dict.fromkeys(["likud", "shas", "utj", "rzp", "jewish_home", "otzma", "amcha_yisrael"], "nb"),
        **dict.fromkeys(["yesh_atid", "blue_white", "labor", "meretz", "yisrael_beytenu", "yashar", "together", "democrats"], "anti"),
        **dict.fromkeys(["raam", "hadash_taal", "balad", "joint_list"], "arab"), "zionist_home": "una", "small": "una", "not": "not"}
BLOCS = ["nb", "anti", "arab", "una", "not"]
KINDS = ["arab", "druze", "haredi", "religious_zionist", "right", "centre_left", "mixed"]
LAMBDAS = (0.00001, 0.00003, 0.0001, 0.0003, 0.001, 0.003, 0.01)
FOLD_VOTES = 10_000


# ------------------------------------------------------------------------ the units
def units(a: pd.DataFrame, b: pd.DataFrame, la: list, lb: list, dz: set) -> tuple:
    """(X, Y, register in the first and in the second election, locality, kind, report)."""
    a, b = (d[d["locality"] != lo.ENVELOPES].copy() for d in (a, b))
    for d in (a, b):
        d["base"] = d["no"].astype(float).astype(int)
        d["democrats" if "democrats" in d else "_"] = d.get("democrats", 0)
    if "democrats" in b.columns:
        b["labor"] = b["democrats"]
    ka, kb = ["eligible", "valid", *la], ["eligible", "valid", *lb]
    ga, gb = a.groupby(["locality", "base"])[list(dict.fromkeys(ka + SAME_IN(a)))].sum(), b.groupby(["locality", "base"])[list(dict.fromkeys(kb + SAME_IN(b)))].sum()
    A, B, loc, how, n_split = [], [], [], [], 0
    both = sorted(set(a["locality"]) & set(b["locality"]), key=int)
    for k in both:
        x, y = ga.loc[k], gb.loc[k]
        i = x.index.intersection(y.index)
        r = y.loc[i, "eligible"] / x.loc[i, "eligible"].replace(0, np.nan)
        i = i[(r >= 1 / RATIO) & (r <= RATIO)]
        if len(i) >= MIN_STATIONS and held(x.loc[i], y.loc[i]):
            n_split += 1
            for j in i:
                A.append(x.loc[j, ka]); B.append(y.loc[j, kb]); loc.append(k); how.append("station")
            x, y = x.drop(i), y.drop(i)
            if len(x) and len(y):
                A.append(x[ka].sum()); B.append(y[kb].sum()); loc.append(k); how.append("rest")
        else:
            A.append(x[ka].sum()); B.append(y[kb].sum()); loc.append(k); how.append("locality")
    A, B = pd.DataFrame(A).reset_index(drop=True), pd.DataFrame(B).reset_index(drop=True)
    loc, how = np.array(loc), np.array(how)
    ratio = (B["eligible"] / A["eligible"].replace(0, np.nan)).to_numpy()
    ok = (ratio > 0.5) & (ratio < 1.5) & (A["eligible"] >= 50).to_numpy()
    rep = {"localities": len(both), "split_localities": n_split, "units": int(ok.sum()),
           "stations_matched": int((ok & (how == "station")).sum()), "whole_localities": int((ok & (how == "locality")).sum()),
           "votes_in_units": round(float(B["valid"][ok].sum() / b["valid"].sum()), 4),
           "votes_in_matched_stations": round(float(B["valid"][ok & (how == "station")].sum() / b["valid"].sum()), 4)}
    A, B, loc = A[ok].reset_index(drop=True), B[ok].reset_index(drop=True), loc[ok]
    share = lambda d, cols: np.c_[d[cols].to_numpy(float), (d["eligible"] - d["valid"]).to_numpy(float)] / d["eligible"].to_numpy(float)[:, None]
    return share(A, la), share(B, lb), A["eligible"].to_numpy(float), B["eligible"].to_numpy(float), loc, kinds(A, loc, dz), rep


SAME_IN = lambda d: [c for c in SAME if c in d.columns]


def held(x: pd.DataFrame, y: pd.DataFrame) -> bool:
    """Did station numbers keep their places? The average correlation, over the numbers in both files, of
    the shares of the lists with 2% or more here that ran under the same letters both times."""
    r = []
    for c in SAME:
        if c in x and c in y and min(x[c].sum() / x["valid"].sum(), y[c].sum() / y["valid"].sum()) >= 0.02:
            u, v = x[c] / x["valid"], y[c] / y["valid"]
            if u.std() > 0 and v.std() > 0:
                r.append(np.corrcoef(u, v)[0, 1])
    return bool(r) and float(np.mean(r)) >= CORR


def kinds(A: pd.DataFrame, loc: np.ndarray, dz: set) -> np.ndarray:
    """The kind of unit, from the FIRST election's vote only (the second is what is being explained)."""
    v = A["valid"].replace(0, np.nan)
    s = lambda *c: (sum(A[i] for i in c if i in A) / v).fillna(0).to_numpy()
    centre, right = s("yesh_atid", "blue_white", "labor", "meretz", "new_hope"), s("likud")
    return np.select([np.isin(loc, list(dz)), s("raam", "hadash_taal", "balad", "joint_list") > 0.5, s("shas", "utj") > 0.5,
                      s("rzp", "jewish_home", "yamina") > 0.35, right > centre + 0.05, centre > right + 0.05],
                     ["druze", "arab", "haredi", "religious_zionist", "right", "centre_left"], "mixed")


# -------------------------------------------------------------------------- the fit
def simplex(v: np.ndarray) -> np.ndarray:
    """Each row (last axis) moved to the nearest point that is positive and adds to 1."""
    u = -np.sort(-v, axis=-1)
    c = np.cumsum(u, axis=-1) - 1
    k = np.arange(1, v.shape[-1] + 1)
    rho = (u - c / k > 0).sum(axis=-1, keepdims=True)
    return np.maximum(v - np.take_along_axis(c, rho - 1, axis=-1) / rho, 0)


def solve(G: np.ndarray, C: np.ndarray, lam=0.0, prior=None, mass=None, iters: int = 1500) -> np.ndarray:
    """min tr(B'GB) - 2 tr(B'C) + lam * sum_r mass_r |B_r - prior_r|^2 with rows on the simplex: accelerated
    projected gradient with one step length a row. G (..., R, R), C (..., R, K); leading axes are a batch."""
    R, K = C.shape[-2:]
    M = np.zeros(R) if mass is None else lam * mass
    P = np.zeros((R, K)) if prior is None else prior
    step = 1.0 / (np.abs(G).sum(axis=-1) + M + 1e-12)[..., None]
    B = np.broadcast_to(P if prior is not None else np.full((R, K), 1.0 / K), C.shape).copy()
    Z, t = B, 1.0
    for _ in range(iters):
        new = simplex(Z - step * (G @ Z - C + M[:, None] * (Z - P)))
        t1 = (1 + np.sqrt(1 + 4 * t * t)) / 2
        Z, B, t = new + (t - 1) / t1 * (new - B), new, t1
    return B


class Grams:
    """X'WX and X'WY of every locality and kind, so that a fold or a bootstrap draw is a weighted sum."""
    def __init__(self, X, Y, w, loc, kind):
        self.names, g = np.unique(loc, return_inverse=True)
        self.kinds = KINDS
        n, R, K = len(self.names), X.shape[1], Y.shape[1]
        self.G, self.C = np.zeros((n, len(KINDS), R, R)), np.zeros((n, len(KINDS), R, K))
        w = w / w.sum()
        k = np.array([KINDS.index(z) for z in kind])
        np.add.at(self.G, (g, k), np.einsum("i,ir,is->irs", w, X, X))
        np.add.at(self.C, (g, k), np.einsum("i,ir,ic->irc", w, X, Y))
        self.mass = (w[:, None] * X).sum(axis=0)
        self.loc, self.kind = g, k

    def fit(self, count, lam, iters=1500, single=False):
        """count: how often each locality enters, (n,) or (batch, n). Returns (batch, kinds, R, K)."""
        c = np.atleast_2d(np.asarray(count, float))
        G, C = np.tensordot(c, self.G, 1), np.tensordot(c, self.C, 1)
        one = solve(G.sum(axis=1), C.sum(axis=1), iters=iters)
        if single:
            return np.repeat(one[:, None], len(KINDS), axis=1)
        out = np.empty(C.shape)
        for i in range(len(c)):
            out[i] = solve(G[i], C[i], lam, one[i], self.mass, iters)
        return out


def folds(n: int, seed: int, k: int = 5) -> np.ndarray:
    return np.random.default_rng(seed).permutation(n) % k


def predict(X, B, kind):
    return np.einsum("ir,irc->ic", X, B[kind])


def choose(gr: Grams, X, Y, w, keep, seed) -> float:
    """The penalty with the lowest error on localities held out inside `keep`."""
    f = folds(len(gr.names), seed)
    err = []
    for lam in LAMBDAS:
        e = m = 0.0
        for j in range(5):
            B = gr.fit(keep * (f != j), lam, 400)[0]
            t = (keep * (f == j))[gr.loc] > 0
            e += (w[t, None] * np.abs(predict(X[t], B, gr.kind[t]) - Y[t])).sum()
            m += w[t].sum()
        err.append(e / m)
    return LAMBDAS[int(np.argmin(err))]


def swing(X, Y, w, train, la, lb) -> dict:
    """Uniform swing from the training units, additive and proportional."""
    from kalpi_model import LINEAGE_2026
    ids = {"together": "bennett_2026+yesh_atid", "joint_list": "balad+hadash_taal"}
    mean = lambda Z: (w[train, None] * Z[train]).sum(axis=0) / w[train].sum()
    mx, my = mean(X), mean(Y)
    add, prop = np.tile(my, (len(X), 1)), np.tile(my, (len(X), 1))
    for c, i in enumerate(lb + [NOT]):
        src = {NOT: 1.0} if i == NOT else {"small": 1.0} if i == "small" else LINEAGE_2026[ids.get(i, i)]
        q = np.array([src.get(z, 0.0) for z in la + [NOT]])
        q = q / q.sum()
        add[:, c] = np.clip(my[c] + X @ q - mx @ q, 0, None)
        prop[:, c] = my[c] * (X @ q) / (mx @ q)
    return {"additive": add, "proportional": prop / prop.sum(axis=1, keepdims=True)}


# ------------------------------------------------------------------- the national table
def national(B, kind_mass, rows, cols, iters=300) -> np.ndarray:
    """People: the kinds' matrices applied to the voters of each kind, scaled to both elections' totals."""
    F = np.einsum("kr,...krc->...rc", kind_mass, B) + 1e-9
    for _ in range(iters):
        F = F * (rows / F.sum(axis=-1))[..., :, None]
        F = F * (cols / F.sum(axis=-2))[..., None, :]
    return F * (rows / F.sum(axis=-1))[..., :, None]


def totals(st: pd.DataFrame, lists: list) -> np.ndarray:
    v = st[lists].sum().to_numpy(float)
    return np.r_[v, st["eligible"].sum() - v.sum()]


def prepare(every: dict, one: str, two: str, dz: set) -> dict:
    la, lb = LISTS[one], LISTS[two]
    X, Y, ea, eb, loc, kind, rep = units(every[one], every[two], la, lb, dz)
    w = np.sqrt(ea * eb)
    gr = Grams(X, Y, w, loc, kind)
    km = np.zeros((len(KINDS), X.shape[1]))
    np.add.at(km, gr.kind, ea[:, None] * X)
    rows, cols = totals(every[one], la), totals(every[two], lb)
    rows[-1] += every[two]["eligible"].sum() - every[one]["eligible"].sum()      # joined the register since
    return {"X": X, "Y": Y, "w": w, "gr": gr, "km": km, "rows": rows, "cols": cols, "la": la, "lb": lb, "rep": rep, "ea": ea}


def held_out(d: dict) -> dict:
    """R1: mean absolute error on unseen localities, in points of the register."""
    X, Y, w, gr = d["X"], d["Y"], d["w"], d["gr"]
    keep = [i for i, c in enumerate(d["lb"] + [NOT]) if c != "small"]
    tot = {"sectors": 0.0, "one matrix": 0.0, "additive swing": 0.0, "proportional swing": 0.0}
    base = m = 0.0
    lams, per = [], []
    for rep in range(3):
        f = folds(len(gr.names), SEED + rep)
        for j in range(5):
            tr = (f != j).astype(float)
            t = f[gr.loc] == j
            lam = choose(gr, X, Y, w, tr, SEED + 50 + rep)
            lams.append(lam)
            sw = swing(X, Y, w, ~t, d["la"], d["lb"])
            P = {"sectors": predict(X[t], gr.fit(tr, lam)[0], gr.kind[t]), "one matrix": predict(X[t], gr.fit(tr, 0, single=True)[0], gr.kind[t]),
                 "additive swing": sw["additive"][t], "proportional swing": sw["proportional"][t]}
            for k, p in P.items():
                tot[k] += (w[t, None] * np.abs(p - Y[t]))[:, keep].sum()
            per.append((w[t, None] * np.abs(P["sectors"] - Y[t])).sum(axis=0))
            mean = (w[~t, None] * Y[~t]).sum(axis=0) / w[~t].sum()
            base += (w[t, None] * np.abs(Y[t] - mean))[:, keep].sum()
            m += w[t].sum()
    return {"mae": {k: round(100 * v / m / len(keep), 3) for k, v in tot.items()}, "no information": round(100 * base / m / len(keep), 3),
            "lambdas": sorted(set(lams)), "by_list": {c: round(100 * float(v) / m, 2) for c, v in zip(d["lb"] + [NOT], np.sum(per, axis=0))}}


def known_answer(d: dict, B: np.ndarray, lam: float, draws: int, boots: int) -> dict:
    """R2 and R3: elections simulated from a known matrix on the real 2022 units."""
    rng = np.random.default_rng(SEED + 7)
    X, w, gr, ea = d["X"], d["w"], d["gr"], d["ea"]
    R, K = B.shape[-2:]
    lean = X[:, d["la"].index("likud")] + X[:, d["la"].index("shas")] - X[:, d["la"].index("yesh_atid")]
    lean = (lean - np.average(lean, weights=w)) / np.sqrt(np.cov(lean, aweights=w))
    err, cor, z, cover, home, cross = [], [], [], [], [], []
    side = lambda ids: np.array([BLOC[i] for i in ids + [NOT]])
    rb, cb = side(d["la"]), side(d["lb"])
    crossing = lambda M, w_: float(sum(w_[i] * M[i, cb == o].sum() for i in range(R) for t, o in (("nb", "anti"), ("anti", "nb")) if rb[i] == t))
    for e in range(draws + 8):
        stay, scatter = draws <= e < draws + 4, e >= draws + 4                                    # the last eight: not part of the rule
        T = (B + 0.004) * np.exp(rng.normal(0, 0.5, (R, K)) + rng.normal(0, 0.25, (len(KINDS), R, K)))     # not the estimate
        if stay:                                                                                  # one voter in ten of every list stays home
            T = 0.9 * T / T.sum(axis=-1, keepdims=True)
            T[..., -1] += 0.1
        if scatter:                                                                               # or goes to any list, by its size
            T = 0.9 * T / T.sum(axis=-1, keepdims=True)
            T[..., :-1] += 0.1 * d["cols"][:-1] / d["cols"][:-1].sum()
        slope = rng.normal(0, 0.15, (R, K))                                                       # depends on the place's politics
        Bi = T[gr.kind] * np.exp(slope[None] * lean[:, None, None])
        Bi = Bi / Bi.sum(axis=-1, keepdims=True)
        Bi = rng.standard_gamma(60 * Bi + 1e-3)                                                   # and varies from place to place
        Bi = Bi / Bi.sum(axis=-1, keepdims=True)
        F = np.einsum("i,ir,irc->rc", ea, X, Bi)
        true = F / F.sum(axis=1, keepdims=True)
        p = np.einsum("ir,irc->ic", X, Bi)
        n = np.maximum(ea.astype(int), 1)
        Y = np.array([rng.multinomial(k, q / q.sum()) for k, q in zip(n, p)]) / n[:, None]
        g2 = Grams(X, Y, w, gr.names[gr.loc], np.array(KINDS)[gr.kind])
        lists = slice(0, R - 2)                                                                  # the 2022 lists: not the small parties or non-voters
        rw = d["rows"][lists] / d["rows"][lists].sum()
        if stay or scatter:
            E = np.einsum("kr,krc->rc", d["km"], g2.fit(np.ones(len(gr.names)), lam, 700)[0])
            E = E / E.sum(axis=-1, keepdims=True)
            both = d["rows"] * np.isin(rb, ["nb", "anti"])
            if stay:
                home.append([float(rw @ E[lists, -1]), float(rw @ true[lists, -1])])
            else:
                cross.append([crossing(E, both / both.sum()), crossing(true, both / both.sum())])
            continue
        c = np.vstack([np.ones(len(gr.names)), rng.multinomial(len(gr.names), np.full(len(gr.names), 1 / len(gr.names)), boots)])
        E = np.einsum("kr,bkrc->brc", d["km"], g2.fit(c, lam, 700))
        E = E / E.sum(axis=-1, keepdims=True)
        err.append(float((rw[:, None] * np.abs(E[0] - true)[lists]).sum()) / K)                  # the mean over the table's columns
        cor.append(float(np.corrcoef(E[0][lists].ravel(), true[lists].ravel())[0, 1]))
        lohi = np.percentile(E[1:], [5, 95], axis=0)
        big = (d["rows"][:, None] * E[0] >= FOLD_VOTES)
        big[R - 2:] = False
        half = np.where(true > E[0], lohi[1] - E[0], E[0] - lohi[0])
        z += list((np.abs(true - E[0]) / np.maximum(half, 1e-6))[big])
        cover.append(float(((true >= lohi[0]) & (true <= lohi[1]))[big].mean()))
    return {"elections": draws, "error_points": round(100 * float(np.mean(err)), 2), "voters_misplaced": round(100 * float(np.mean(err)) * K / 2, 1),
            "stay_home": {"true": round(100 * float(np.mean(home, axis=0)[1]), 1), "found": round(100 * float(np.mean(home, axis=0)[0]), 1)}, "correlation": round(float(np.mean(cor)), 3),
            "cross_blocs": {"true": round(100 * float(np.mean(cross, axis=0)[1]), 1), "found": round(100 * float(np.mean(cross, axis=0)[0]), 1)},
            "worst_error": round(100 * float(np.max(err)), 2), "coverage_of_plain_90": round(float(np.mean(cover)), 3),
            "widen": round(max(1.0, float(np.quantile(z, 0.90))), 2)}


def run(quick: bool = False) -> dict:
    t0 = time.time()
    every = {c: lo.stations(c) for c in ("2021", "2022", "2026")}
    lo.check_2026(every["2026"])
    dz = lo.druze()
    d = prepare(every, "2022", "2026", dz)
    gr = d["gr"]
    print(f"units {d['rep']}  {time.time() - t0:.0f} s", flush=True)
    r1 = held_out(d)
    print(f"R1 {r1}  {time.time() - t0:.0f} s", flush=True)
    best_swing = min(r1["mae"]["additive swing"], r1["mae"]["proportional swing"])
    use = "sectors" if r1["mae"]["sectors"] < min(best_swing, r1["mae"]["one matrix"]) else "one matrix" if r1["mae"]["one matrix"] < best_swing else None
    ones = np.ones(len(gr.names))
    lam = choose(gr, d["X"], d["Y"], d["w"], ones, SEED + 99)
    B = gr.fit(ones, lam, 4000, single=use == "one matrix")[0]
    r2 = known_answer(d, B, lam, 4 if quick else 16, 40 if quick else 80)
    print(f"R2/R3 {r2}  {time.time() - t0:.0f} s", flush=True)
    boots = 60 if quick else 400
    c = np.random.default_rng(SEED).multinomial(len(ones), ones / len(ones), boots)
    F = national(B, d["km"], d["rows"], d["cols"])
    Fb = national(gr.fit(c, lam, 900, single=use == "one matrix"), d["km"], d["rows"], d["cols"])
    def ranges(A, draws_, top):
        q = np.percentile(draws_, [5, 95], axis=0)
        return np.clip(A - r2["widen"] * np.maximum(A - q[0], 0), 0, None), np.minimum(A + r2["widen"] * np.maximum(q[1] - A, 0), top)
    lo_, hi_ = ranges(F, Fb, np.minimum(d["rows"][:, None], d["cols"][None, :]))
    # the same table by bloc: sums of lists, with their own ranges
    P, Q = (np.array([[BLOC[i] == b for i in ids + [NOT]] for b in BLOCS], float) for ids in (d["la"], d["lb"]))
    S, Sb = P @ F @ Q.T, P @ Fb @ Q.T
    slo, shi = ranges(S, Sb, np.minimum((P @ d["rows"])[:, None], (Q @ d["cols"])[None, :]))
    print(f"table {time.time() - t0:.0f} s", flush=True)
    e = prepare(every, "2021", "2022", dz)
    le = choose(e["gr"], e["X"], e["Y"], e["w"], np.ones(len(e["gr"].names)), SEED + 98)
    past = national(e["gr"].fit(np.ones(len(e["gr"].names)), le, 4000)[0], e["km"], e["rows"], e["cols"])
    ok = use is not None and r2["error_points"] <= 3.0 and r2["correlation"] >= 0.95
    rnd = lambda m: [[int(round(v)) for v in row] for row in m]
    return {"from": "2022", "to": "2026", "rows": d["la"] + [NOT], "cols": d["lb"] + [NOT],
            "row_totals": [int(x) for x in d["rows"]], "col_totals": [int(x) for x in d["cols"]],
            "joined_register": int(every["2026"]["eligible"].sum() - every["2022"]["eligible"].sum()),
            "votes": rnd(F), "lo": rnd(lo_), "hi": rnd(hi_), "fold": FOLD_VOTES,
            "blocs": {"order": BLOCS, "votes": rnd(S), "lo": rnd(slo), "hi": rnd(shi)}, "units": d["rep"], "lambda": lam,
            "rule": {"held_out": r1, "known_answer": r2, "version": use, "published": bool(ok)},
            "check_2021_2022": {"rows": e["la"] + [NOT], "cols": e["lb"] + [NOT], "votes": rnd(past), "units": e["rep"],
                                "nodedim": nodedim({"rows": e["la"] + [NOT], "cols": e["lb"] + [NOT], "votes": past.tolist()})}}


def nodedim(o: dict) -> dict:
    """The 2021 -> 2022 table beside the one Kolot Nodedim measured from 7,035 matched stations (R^2 0.889)."""
    path = lo.RAW / "transfer" / "transfer_24_to_25_abstention.json"
    if not path.exists():
        return {}
    d = json.loads(path.read_text(encoding="utf-8"))
    ids = {c: {**{k: v for k, v in lo.LETTERS[c].items()}} for c in ("2021", "2022")}
    at = lambda node, c: ids[c].get(node, NOT if node not in ids[c] else None)
    F = np.array(o["votes"], float)
    mine, theirs, pairs = [], [], []
    got = {}
    for t in d["transfers"]:
        got[(at(t["source_symbol"], "2021"), at(t["target_symbol"], "2022"))] = t["votes"]
    size = {at(n["symbol"], "2021"): n["votes"] for n in d["nodes_from"]}
    for i, a in enumerate(o["rows"]):
        for j, b in enumerate(o["cols"]):
            if a in ("small", NOT) or b == "small" or a not in size:
                continue
            m, t = F[i, j] / F[i].sum(), got.get((a, b), 0) / size[a]
            mine.append(m); theirs.append(t)
            pairs.append([a, b, round(100 * m, 1), round(100 * t, 1), int(size[a])])
    w = np.repeat([size[a] for a in o["rows"] if a in size and a not in ("small", NOT)], sum(b != "small" for b in o["cols"]))
    mine, theirs = np.array(mine), np.array(theirs)
    return {"correlation": round(float(np.corrcoef(mine, theirs)[0, 1]), 3),
            "voters_placed_differently": round(100 * float((w * np.abs(mine - theirs)).sum() / w.sum() * (len(o["cols"]) - 1) / 2), 1),
            "largest_gaps": sorted(pairs, key=lambda p: -abs(p[2] - p[3]) * p[4])[:8],
            "largest_flows": sorted(pairs, key=lambda p: -p[3] * p[4])[:12]}


def refit(lam: float) -> list:
    """The table on its own, without the rule and the ranges (about ten seconds): tests/test_local.py."""
    d = prepare({c: lo.stations(c) for c in ("2022", "2026")}, "2022", "2026", lo.druze())
    F = national(d["gr"].fit(np.ones(len(d["gr"].names)), lam, 4000)[0], d["km"], d["rows"], d["cols"])
    return [[int(round(v)) for v in row] for row in F]


def show(o: dict) -> None:
    F, L, H = (np.array(o[k], float) for k in ("votes", "lo", "hi"))
    print(f"\n{'2022':16s}" + "".join(f"{c[:8]:>9s}" for c in o["cols"]))
    for i, r in enumerate(o["rows"]):
        print(f"{r:16s}" + "".join(f"{100 * v / F[i].sum():9.1f}" for v in F[i]) + f"   {int(F[i].sum()):,}")
    k = [(F[i, j], r, c, L[i, j], H[i, j]) for i, r in enumerate(o["rows"]) for j, c in enumerate(o["cols"])]
    for v, r, c, a, b in sorted(k, reverse=True)[:28]:
        i = o["rows"].index(r)
        print(f"  {r:>15s} -> {c:15s} {v:10,.0f}  ({a:,.0f}-{b:,.0f})  {100 * v / F[i].sum():.0f}% ({100 * a / F[i].sum():.0f}-{100 * b / F[i].sum():.0f})")


def main() -> int:
    quick = "--quick" in sys.argv
    o = run(quick)
    show(o)
    if not quick:
        print(o["check_2021_2022"]["nodedim"])
        OUT.write_text(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"wrote {OUT.relative_to(lo.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
