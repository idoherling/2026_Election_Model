"""The model for the next election, the 27th Knesset (dossier s.78).

    RECORD_2026=1 MODEL_CONFIG=next python src/next_model.py
        -> data/processed/next/forecast.json

It is the 2026 model's machinery with what 2026 taught it (s.76, s.77) and
three parts the old model did not need.

State. On 27 October 2026 every list's standing is known exactly: the
certified result. From there each list walks in centred-log-ratio space
with the weekly drift the 2026 fit estimated, and the walk is updated on
the polls published since (data/next_polls.csv) through the 2026
observation equation: Student-t(4) around latent share + house effect,
scale (s_obs + 0.002) x lam, lam from the nine-election accuracy record.
What differs from 2026:
  * the anchor replaces the house-effect centre: pollsters re-base on the
    result after a vote (s.77), so each firm's house effect is drawn
    around zero with the spread fitted in 2026 and the result fixes the
    level;
  * a list a complete poll leaves out polled below the threshold: it
    enters as a censored observation, not as a guess at half the threshold;
  * a dated list event (a split, a merger) gives the lists it touches a
    one-off jump: the Together list split in early December, so Bennett
    2026 and Yesh Atid are separate lists with an uncertain share of the
    joint result, and polls that asked about Together observe their sum.

When. The election date is unknown, so the forecast is a mixture over
dated scenarios (TIMING). Their chances come from the survival model of
next_survival.py, fitted on every Knesset since 1977 (s.81).

How far it can move. A random walk fitted inside one campaign keeps
widening for ever. On the nine-election record the polls' error on the
bloc stops growing after about six months (src/next_horizon.py: the level
curve beats the walk leave-one-election-out). Each scenario therefore
walks for the number of weeks that gives the bloc the movement the record
shows at that distance, not for the calendar distance.

Projection. validate_bayes.project_cycle, the graded projection, under
the next-election configuration (s.76): the nine-election error record,
unit-variance t shocks, the vote-share residual line, the trailing-Likud
ramp, the haredi lift, the Arab turnout term (base = the 2026 turnout),
the 3.25% threshold and Bader-Ofer with the surplus agreements of 2026
that both partners can still sign.

Not modelled: mergers, splits and new parties before the vote; a change of
party leader; who forms the government afterwards.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
import sys
import warnings
from datetime import date

import numpy as np
import pandas as pd

import record

warnings.filterwarnings("ignore")

import bayes_model as bm                # noqa: E402
import error_decomposition as ed        # noqa: E402
import next_horizon                     # noqa: E402
import next_polls                       # noqa: E402
import next_survival                    # noqa: E402
import scrape_polls as sp               # noqa: E402
import validate_bayes as vb             # noqa: E402
from normalize import load_party_registry   # noqa: E402

OUT = record.PROCESSED_DIR / "next" / "forecast.json"
SIMS = record.PROCESSED_DIR / "next" / "sims.npz"      # the simulations behind it: seats and vote shares, one row each
ELECTION_2026 = pd.Timestamp("2026-10-27")
SCHEDULED = pd.Timestamp("2030-10-29")      # first Tuesday of Cheshvan 5791 (Basic Law: the Knesset, s.9)
THRESHOLD = 0.0325
# the lists, in Wikipedia's column order; the Joint List keeps the id the
# projection's family and pair tables know it by
LISTS = ["likud", "yashar", "joint_list", "democrats", "raam", "bennett_2026", "yisrael_beytenu", "otzma",
         "utj", "shas", "rzp", "yesh_atid", "zionist_home", "amcha_yisrael"]
COMPONENT = {"joint_list": "balad+hadash_taal"}
JOINT_2026 = {"together": ("bennett_2026", "yesh_atid")}      # one list in the result, two since December
SPLIT_SEATS = {"bennett_2026": 7, "yesh_atid": 5}             # the list's 12 seats by faction
SPLIT_SD = 0.10                                               # sd of Bennett 2026's share of the joint vote
# dated list events: a one-off jump for the lists involved
# (sd in log units, a judgment: either half of a split list can lose most of its
# vote; the list its MKs joined can gain at most about a third)
EVENTS = [{"date": "2026-12-05", "lists": {"bennett_2026": 1.0, "yesh_atid": 1.0, "yashar": 0.3},
           "en": "Together splits: six of Bennett's seven MKs join Yashar and Yesh Atid leaves the list",
           "he": "רשימת ביחד מתפצלת: שישה משבעת חברי הכנסת של בנט עוברים לישר ויש עתיד פורשת"}]
# the 2026 surplus agreements whose two partners still exist as lists
PAIRS = [("likud", "rzp"), ("yashar", "democrats"), ("shas", "utj"), ("joint_list", "raam")]
# who stands where since the 38th government was sworn in (10 Dec 2026)
GROUPS = {
    "coalition": ["yashar", "democrats", "yisrael_beytenu", "yesh_atid", "utj"],
    "coalition_raam": ["yashar", "democrats", "yisrael_beytenu", "yesh_atid", "utj", "raam"],
    "right": ["likud", "shas", "otzma", "rzp", "amcha_yisrael"],
    "bloc_2026": ["likud", "shas", "utj", "otzma", "rzp", "amcha_yisrael"],          # the Netanyahu bloc of 2026
    "change_2026": ["yashar", "democrats", "yisrael_beytenu", "yesh_atid", "bennett_2026"],   # the change bloc of 2026
    "coalition_arab": ["yashar", "democrats", "yisrael_beytenu", "yesh_atid", "utj", "raam", "joint_list"],
    "arab": ["joint_list", "raam"],
}       # the Reservists - Economic list is unaligned and Bennett 2026 sits in opposition: in no group but the 2026 one
# When the election is held: the chances of the survival model (next_survival.py, dossier s.81), fitted on
# every Knesset since 1977. Until 22 Dec 2026 this was a judgment (s.78.4): 10% by mid-2027 and 18% for a full term.
TIMING = next_survival.timing()
# every general election since 2003: how long each Knesset lasted
ELECTIONS = ["2003-01-28", "2006-03-28", "2009-02-10", "2013-01-22", "2015-03-17", "2019-04-09", "2019-09-17",
             "2020-03-02", "2021-03-23", "2022-11-01", "2026-10-27"]
EVE_WINDOW_DAYS = 10      # mean age of the final-window polls the eve error stack is measured on
N_MIX = 8_000             # rows of the date mixture; the site's tools read these same rows (s.79)


# ---------------------------------------------------------------------------
# inputs
# ---------------------------------------------------------------------------
def window():
    """The 2026 eve window of the harness: its lists and its posterior."""
    polls = pd.read_csv(sp.PROCESSED_DIR / "polls.csv", parse_dates=["fieldwork_end"])
    asof = ELECTION_2026 - pd.Timedelta(days=1)
    data = vb.harness_prepare(vb.harness_frame(polls, "2026", ELECTION_2026, asof, verbose=False), asof)
    idata = vb.load_or_fit(vb.harness_cache_dir() / "2026_eve.nc", data, 600, 600)
    return polls, data, idata


def result_2026() -> tuple:
    """(vote share by 2026 list id, seats by model list): the certified result."""
    rv = record.ran_vote_shares(dtype={"cycle": str})
    rv = rv[rv["cycle"] == "2026"]
    share = dict(zip(rv["party_id"], rv["vote_pct"] / 100.0))
    seats = dict(zip(rv["party_id"], rv["seats"].astype(int)))
    won = {i: SPLIT_SEATS[i] if i in SPLIT_SEATS else int(seats.get(i, 0)) for i in LISTS}
    assert sum(won.values()) == 120 and seats["together"] == sum(SPLIT_SEATS.values())
    return share, won


def priors_2026(data, idata) -> dict:
    """Log-normal moments of tau, s_obs and the house-effect spread in the
    2026 posterior, mapped to this model's lists."""
    post = idata.posterior
    comps = list(data["components"])
    src = {i: COMPONENT.get(i, "bennett_2026+yesh_atid" if i in SPLIT_SEATS else i) for i in LISTS}
    col = [comps.index(src[i]) for i in LISTS]
    B0 = len(comps)
    lm = lambda x: (np.log(x).mean(axis=0), np.log(x).std(axis=0))
    tau = lm(post["tau"].values.reshape(-1, B0)[:, col])
    s_obs = lm(post["s_obs"].values.reshape(-1, B0)[:, col])
    house = lm(np.sqrt(post["sigma_f"].values.ravel() ** 2 + post["sigma_g"].values.ravel() ** 2))
    return {"tau": tau, "s_obs": s_obs, "house": house}


# ---------------------------------------------------------------------------
# the state: a walk from the result, updated on the polls
# ---------------------------------------------------------------------------
def fit(polls: list, pri: dict, share: dict, seed: int):
    import pymc as pm
    import pytensor.tensor as pt
    B = len(LISTS)
    ix = {i: k for k, i in enumerate(LISTS)}
    fixed = np.array([share.get(i, 0.0) for i in LISTS])
    joint = share["together"]
    total = fixed.sum() + joint
    m = SPLIT_SEATS["bennett_2026"] / sum(SPLIT_SEATS.values())
    conc = m * (1 - m) / SPLIT_SD ** 2 - 1
    firms = sorted({p["pollster"] for p in polls})
    q = bm.lam_prior_q(firms)
    dates = sorted({p["date"] for p in polls})
    ev_at = {}                       # an event lands before the first poll taken after it (or at the end)
    for ev in EVENTS:
        k = next((k for k, d in enumerate(dates) if d >= pd.Timestamp(ev["date"])), len(dates))
        ev_at.setdefault(k, []).append(ev)
    won_2026 = np.array([0.0 if share.get(i, 1.0) < THRESHOLD else 1.0 for i in LISTS])
    with pm.Model():
        tau = pm.LogNormal("tau", pri["tau"][0], pri["tau"][1], shape=B)
        s_obs = pm.LogNormal("s_obs", pri["s_obs"][0], pri["s_obs"][1], shape=B)
        house_sd = pm.LogNormal("house_sd", pri["house"][0], pri["house"][1])
        lam = pm.LogNormal("lam", np.log(1.0 / q ** 2), bm.LAM_PRIOR_SIGMA, shape=len(firms))
        delta = pm.Normal("delta", 0.0, 1.0, shape=(len(firms), B)) * house_sd
        b = pm.Beta("split", m * conc, (1 - m) * conc)       # Bennett 2026's share of the joint vote
        onehot = lambda i: np.eye(B)[ix[i]]
        s0 = (pt.as_tensor_variable(fixed / total)
              + (joint / total) * (b * onehot("bennett_2026") + (1.0 - b) * onehot("yesh_atid")))
        z, t_prev, paths = pt.log(s0), 0.0, []

        def jump(z, k):
            for n, ev in enumerate(ev_at.get(k, [])):
                sd = np.array([ev["lists"].get(i, 0.0) for i in LISTS])
                z = z + sd * pm.Normal(f"jump{k}_{n}", 0.0, 1.0, shape=B)
            return z

        for k, d in enumerate(dates):
            t = (d - ELECTION_2026).days / 7.0
            z = z + np.sqrt(t - t_prev) * tau * pm.Normal(f"step{k}", 0.0, 1.0, shape=B)
            z = jump(z, k)
            t_prev = t
            sh = pt.special.softmax(z)                                # share of the fourteen lists
            sv = sh * total                                           # share of the valid vote
            paths.append(sv)
            for p in [p for p in polls if p["date"] == d]:
                f = firms.index(p["pollster"])
                cover = lambda pid: [ix[c] for c in JOINT_2026.get(pid, (pid,))]
                # seat rows: A sums the lists a row covers, F picks the list whose
                # house effect and noise it takes (the first of a joint row)
                A = np.zeros((len(p["seats"]), B)); F = np.zeros_like(A)
                for r, pid in enumerate(p["seats"]):
                    A[r, cover(pid)] = 1.0
                    F[r, cover(pid)[0]] = 1.0
                # the lists that share the 120 seats: the poll's own when its table is
                # complete, otherwise the lists that won seats in 2026
                seated = (A.sum(axis=0) > 0).astype(float) if p["complete"] else won_2026
                scale = 120.0 / pt.dot(seated, sh)                    # share -> seats among the seated lists
                mu = (pt.dot(A, sh) + pt.dot(F, delta[f])) * scale
                sig = (pt.dot(F, s_obs) + 0.002) * lam[f] * scale
                obs = np.array([float(v) for v in p["seats"].values()])
                if p["pct"]:                                          # published percentages below the threshold
                    C = np.zeros((len(p["pct"]), B))
                    for r, pid in enumerate(p["pct"]):
                        C[r, ix[pid]] = 1.0
                    mu = pt.concatenate([mu, pt.dot(C, sv + delta[f])])
                    sig = pt.concatenate([sig, (pt.dot(C, s_obs) + 0.002) * lam[f]])
                    obs = np.concatenate([obs, np.array(list(p["pct"].values())) / 100.0])
                tag = f"{d.date()}_{p['pollster'].replace(' ', '')}"
                pm.StudentT(f"y_{tag}", nu=4, mu=mu, sigma=sig, observed=obs)
                if p["complete"]:                                     # absent from a table that sums to 120
                    seen = (A.sum(axis=0) > 0).astype(float)
                    for pid in p["pct"]:
                        seen[ix[pid]] = 1.0
                    out_ = np.flatnonzero(seen == 0)
                    if len(out_):
                        M = np.eye(B)[out_]
                        zc = (THRESHOLD - pt.dot(M, sv + delta[f])) / ((pt.dot(M, s_obs) + 0.002) * lam[f])
                        pm.Potential(f"below_{tag}", pm.logcdf(pm.Normal.dist(0.0, 1.0), zc).sum())
        z = jump(z, len(dates))
        pm.Deterministic("path", pt.stack(paths))
        pm.Deterministic("now", pt.special.softmax(z) * total)
        pm.Deterministic("z_last", z - z.mean())
        post = pm.sample(draws=1000, tune=2000, chains=4, cores=4, target_accept=0.97, random_seed=seed,
                         progressbar=False)
    import arviz as az
    summ = az.summary(post, var_names=["z_last", "tau", "lam", "house_sd", "split"])
    diag = {"divergences": int(post.sample_stats["diverging"].sum()), "max_rhat": float(summ["r_hat"].max()),
            "min_ess": float(summ["ess_bulk"].min()), "firms": firms,
            "lam": [round(float(x), 2) for x in post.posterior["lam"].mean(dim=("chain", "draw")).values],
            "house_sd_seats": round(float(post.posterior["house_sd"].mean()) * 120, 2),
            "split": round(float(post.posterior["split"].mean()), 3)}
    P = post.posterior
    return {"zc": P["z_last"].values.reshape(-1, B), "tau": P["tau"].values.reshape(-1, B),
            "path": P["path"].values.reshape(-1, len(dates), B), "now": P["now"].values.reshape(-1, B),
            "dates": dates, "diag": diag}


# ---------------------------------------------------------------------------
# projection
# ---------------------------------------------------------------------------
def next_params(polls_2026) -> dict:
    """The projection's parameters from the whole nine-election record."""
    p = ed.decompose()
    p["trail"] = vb.trailing_likud_params(polls_2026, record.results())
    p["new_lists"], p["solo_seats"] = set(), {}
    p["nstrad"] = vb.new_straddler_params()
    p["nstrad_ran"] = vb.new_straddler_params(record="ran")
    p["nstrad_fixed"] = vb.new_straddler_params(record="fixed")
    p["cycle"] = "2026"                                  # label for the unmodelled-share table only
    p["pair_alias"] = dict(COMPONENT)
    p["registered_pairs"] = list(PAIRS)
    p["arab_lineage"], p["haredi_lineage"] = bm.arab_lineage_share(), bm.haredi_lineage_share()
    fx, vt = ed.decompose(index_fix=True), ed.decompose_vote()
    p["resid_lines"] = {"seat_fix": (fx["resid_base"], fx["resid_slope"]),
                        "vote": (vt["resid_base"], vt["resid_slope"])}
    p["resid_tail"] = {"seat": ed.seat_tail()["df"], "vote": vt["tail"]["df"]}
    T, prev = vb.ARAB_TURNOUT_REC, dict(zip(vb.ORDER, ["2006"] + list(vb.ORDER[:-1])))
    fr, e0, imp = ed._frames(), [], []
    for c in vb.ORDER:
        a = fr[c][fr[c]["family"] == "arab"]
        if not a.empty:
            e0.append(float(a["error"].sum()))
            imp.append(-(T[c] / T[prev[c]] - 1.0) * float(a["polled"].sum()))
    a_, k_ = np.linalg.lstsq(np.c_[np.ones(len(imp)), imp], np.array(e0), rcond=None)[0]
    p["arab_tab"] = {"base": T["2026"], "realised": None, "a_loo": float(a_), "k_loo": float(k_),
                     **{"mean_" + nm: float(np.mean([T[c] for c in vb.ORDER if c in uni]))
                        for nm, uni in vb.ARAB_REGIMES.items()}}
    return p


def bloc_seats(z, nb_cols) -> np.ndarray:
    """The Netanyahu bloc of the record (Likud, the haredi parties, the right)
    in seats among the lists above the threshold."""
    s = np.exp(z - z.max(axis=1, keepdims=True))
    s /= s.sum(axis=1, keepdims=True)
    ok = s >= THRESHOLD
    return 120.0 * (s * ok)[:, nb_cols].sum(axis=1) / (s * ok).sum(axis=1)


def walk_rate(zc, tau, nb_cols, rng, weeks: float = 10.0) -> float:
    """Variance (seats squared per week) the walk gives the bloc."""
    moved = zc + np.sqrt(weeks) * tau * rng.standard_normal(zc.shape)
    return float(np.var(bloc_seats(moved, nb_cols) - bloc_seats(zc, nb_cols)) / weeks)


def weeks_for(h_days: float, hz: dict, rate: float) -> float:
    """Weeks of walk that move the bloc as much as the record shows between
    a poll average h days out and the eve window."""
    lv = hz["level"]
    gain = lv["d2"] * (np.exp(-EVE_WINDOW_DAYS / lv["t_days"]) - np.exp(-max(h_days, EVE_WINDOW_DAYS) / lv["t_days"]))
    return float(max(gain, 0.0) / rate)


def term_record() -> list:
    """Months from each election since 2003 to the next one."""
    d = [pd.Timestamp(x) for x in ELECTIONS]
    return [round((b - a).days / 30.44, 1) for a, b in zip(d[:-1], d[1:])]


def timing_record() -> dict:
    """The model's dates beside the raw record: the share of the ten Knessets
    elected since 2003 that had ended within the same number of months (by
    the scheduled date a Knesset has ended by definition)."""
    terms = term_record()
    months = lambda d: (pd.Timestamp(d) - ELECTION_2026).days / 30.44
    rows = [{"by": d, "months": round(months(d), 1), "model": round(sum(p for x, p in TIMING if x <= d), 2),
             "record": 1.0 if pd.Timestamp(d) >= SCHEDULED else round(float(np.mean([t <= months(d) for t in terms])), 2)}
            for d, _ in TIMING]
    return {"months": terms, "elections": ELECTIONS, "model_vs_record": rows}


def modal_central(scen: list) -> list:
    """The central seat count most scenarios agree on, by probability."""
    weight = {}
    for s in scen:
        weight[tuple(s["central"])] = weight.get(tuple(s["central"]), 0.0) + s["p"]
    return list(max(weight, key=weight.get))


def summarise(seats, central, names) -> dict:
    col = {i: k for k, i in enumerate(LISTS)}
    lists = []
    for i in LISTS:
        v = seats[:, col[i]]
        lists.append({"id": i, "name": names[i], "median": int(np.median(v)), "lo": int(np.percentile(v, 5)),
                      "hi": int(np.percentile(v, 95)), "mean": round(float(v.mean()), 2),
                      "p_seats": round(float((v > 0).mean()), 3),
                      **({"central": int(central[col[i]])} if central is not None else {})})
    g = {k: seats[:, [col[i] for i in ids]].sum(axis=1) for k, ids in GROUPS.items()}
    groups = {k: {"median": int(np.median(v)), "lo": int(np.percentile(v, 5)), "hi": int(np.percentile(v, 95)),
                  "p61": round(float((v >= 61).mean()), 3),
                  **({"central": int(sum(central[col[i]] for i in GROUPS[k]))} if central is not None else {})}
              for k, v in g.items()}
    top = seats.max(axis=1)
    largest = {i: round(float((seats[:, col[i]] == top).mean()), 3) for i in ("likud", "yashar")}
    # who can reach 61: six outcomes that exclude one another. United Torah
    # Judaism counts on both sides: it sat in the 2026 bloc and sits in the
    # 38th government.
    alone, side_r, side_g = g["right"] >= 61, g["bloc_2026"] >= 61, g["coalition_raam"] >= 61
    none = ~side_r & ~side_g
    share = lambda m: round(float(m.mean()), 3)
    outcomes = {"right_alone": share(alone), "right_with_utj": share(side_r & ~alone & ~side_g),
                "utj_decides": share(side_r & side_g), "government_raam": share(side_g & ~side_r),
                "government_joint_list": share(none & (g["coalition_arab"] >= 61)),
                "no_majority": share(none & (g["coalition_arab"] < 61))}
    return {"lists": lists, "groups": groups, "largest": largest, "outcomes": outcomes}


def build(polls: list = None, today=None) -> tuple:
    """The forecast on the given polls (default: data/next_polls.csv) as of a
    day (default: today): (the published payload, the simulations). The
    simulations are {"now", "next": seats; "now_share", "next_share": vote
    shares; "scenario": the TIMING row behind each row of "next"}."""
    import xarray as xr
    if not record.NEXT:
        raise SystemExit("run with RECORD_2026=1 MODEL_CONFIG=next (the next-election configuration, s.76)")
    today = pd.Timestamp(date.today() if today is None else today)
    polls_2026, data, idata = window()
    share, won = result_2026()
    polls = next_polls.load() if polls is None else polls
    st = fit(polls, priors_2026(data, idata), share, bm.SEED)
    hz = next_horizon.build()
    reg = load_party_registry()
    names = dict(zip(reg["party_id"], reg["name_en"]))
    names["joint_list"] = "Joint List"
    comps = [COMPONENT.get(i, i) for i in LISTS]
    bloc = dict(zip(reg["party_id"], reg["bloc"]))
    nb_cols = [k for k, i in enumerate(LISTS) if bloc.get(i) == "netanyahu_bloc"]
    rate = walk_rate(st["zc"], st["tau"], nb_cols, np.random.default_rng(bm.SEED + 5))
    params = next_params(polls_2026)
    asof = st["dates"][-1]
    d2 = {"asof": asof, "components": comps, "firms": data["firms"], "last_obs_day": np.zeros(len(comps))}
    post = xr.Dataset({"zc": (("chain", "draw", "week", "block"), st["zc"][None, :, None, :]),
                       "tau": (("chain", "draw", "block"), st["tau"][None, :, :])})
    fake = type("Posterior", (), {"posterior": post})()

    def project(eday, weeks, k):
        seats, _, _, _ = vb.project_cycle(d2, fake, eday, THRESHOLD, list(PAIRS), params, None,
                                          np.random.default_rng(bm.SEED + 11 + k), weeks_override=weeks)
        return seats, np.asarray(vb.project_cycle.last_central), np.asarray(vb.project_cycle.last_shares)

    fam = {"nb": nb_cols, "likud": [LISTS.index("likud")], "arab": [LISTS.index(i) for i in GROUPS["arab"]],
           "haredi": [LISTS.index("shas"), LISTS.index("utj")]}
    spread = lambda seats: {u: round(float(seats[:, c].sum(axis=1).std()), 2) for u, c in fam.items()}
    since = max((today - asof).days, 0) / 7.0
    now_seats, now_central, now_share = project(today + pd.Timedelta(days=1), since, 0)
    scen, mix, mix_share = [], [], []
    for k, (d, p) in enumerate(TIMING, start=1):
        eday = pd.Timestamp(d)
        h = (eday - asof).days
        w = since + weeks_for(h, hz, rate)
        seats, central, shares = project(eday, w, k)
        s = summarise(seats, central, names)
        scen.append({"date": d, "p": p, "outcomes": s["outcomes"], "weeks_ahead": round(h / 7.0, 1), "weeks_of_walk": round(w, 1),
                     "bloc_drift_sd": round(float(np.sqrt(weeks_for(h, hz, rate) * rate)), 2), "sd": spread(seats),
                     "central": [int(x) for x in central], "groups": s["groups"], "largest": s["largest"]})
        n = int(round(N_MIX * p))
        assert n <= len(seats), "a scenario needs more rows than it has: lower N_MIX"
        mix.append(seats[:n])
        mix_share.append(shares[:n])
    scenario = np.repeat(np.arange(len(mix)), [len(m) for m in mix])
    mix, mix_share = np.vstack(mix), np.vstack(mix_share)
    w_max = hz["level"]["d2"] * np.exp(-EVE_WINDOW_DAYS / hz["level"]["t_days"]) / rate
    walk_log_sd = np.sqrt(w_max * (st["tau"] ** 2).mean(axis=0))
    sh, now = st["path"], st["now"]
    state = [{"id": i, "name": names[i], "won": won[i],
              "result_pct": round(100 * share[i], 2) if i in share else None,
              "now_pct": round(100 * float(now[:, k].mean()), 2),
              "now_lo": round(100 * float(np.percentile(now[:, k], 5)), 2),
              "now_hi": round(100 * float(np.percentile(now[:, k], 95)), 2),
              "p_above": round(float((now[:, k] >= THRESHOLD).mean()), 3),
              "walk_log_sd": round(float(walk_log_sd[k]), 3)} for k, i in enumerate(LISTS)]
    at = params["arab_tab"]
    out = {
        "as_of": str(asof.date()), "run_date": str(today.date()), "scheduled": str(SCHEDULED.date()),
        "lists": [{"id": i, "name": names[i], "won": won[i]} for i in LISTS],
        "polls": [{"date": str(p["date"].date()), "pollster": p["pollster"], "publisher": p["publisher"], "n": p["n"],
                   "complete": p["complete"], "wikipedia": p["wikipedia"], "source": p["source"],
                   "seats": p["seats"], "pct": p["pct"]} for p in polls],
        "events": EVENTS, "fit": st["diag"], "state": state,
        "path": {"dates": [str(d.date()) for d in st["dates"]],
                 "pct": {i: [round(100 * float(sh[:, t, k].mean()), 2) for t in range(len(st["dates"]))]
                         for k, i in enumerate(LISTS)}},
        "result_2026": {"together_pct": round(100 * share["together"], 2), "split": SPLIT_SEATS},
        "now": {**summarise(now_seats, now_central, names), "sd": spread(now_seats)},
        "next": {**summarise(mix, np.array(modal_central(scen)), names), "sd": spread(mix)},
        "timing": scen,
        "timing_by_year": {y: round(sum(p for d, p in TIMING if d.startswith(y)), 2)
                           for y in ("2027", "2028", "2029", "2030")},
        "terms": timing_record(),
        "horizon": {"bins": hz["bins"], "grades": hz["grades"], "level": hz["level"], "fits": hz["fits"],
                    "elections": hz["elections"], "months": hz["months"], "list_moves": hz["list_moves"],
                    "walk_rate": round(rate, 3), "max_weeks": round(float(w_max), 1)},
        "groups": GROUPS, "pairs": PAIRS,
        "arab_turnout": {"base": at["base"], "expected": round(at["mean_B"], 3), "k": round(at["k_loo"], 3),
                         "intercept": round(at["a_loo"], 2)},
        "config": record.NEXT_CONFIG["production"],
    }
    return out, {"now": now_seats, "now_share": now_share, "next": mix, "next_share": mix_share, "scenario": scenario}


def save(out: dict, sims: dict) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    np.savez_compressed(SIMS, now=sims["now"].astype(np.uint8), next=sims["next"].astype(np.uint8),
                        now_share=sims["now_share"].astype(np.float32), next_share=sims["next_share"].astype(np.float32),
                        scenario=sims["scenario"].astype(np.uint8))


def main() -> int:
    out, sims = build()
    save(out, sims)
    polls, dg, scen, hz, state = out["polls"], out["fit"], out["timing"], out["horizon"], out["state"]
    print(f"polls {[(p['date'], p['pollster']) for p in polls]}")
    print(f"fit: {dg['divergences']} divergences, max r-hat {dg['max_rhat']:.3f}, min ESS {dg['min_ess']:.0f}; "
          f"lam {dict(zip(dg['firms'], dg['lam']))}; house sd {dg['house_sd_seats']} seats; Bennett share of Together {dg['split']}")
    print(f"walk rate {hz['walk_rate']:.2f} seats^2/week; the walk levels off at {out['horizon']['max_weeks']} weeks")
    print(f"\n{'list':28s} {'won':>3s} {'now %':>6s} {'5-95%':>11s} {'logsd':>5s} | {'now':>3s} {'med':>3s} {'5-95':>6s} | {'next':>4s} {'5-95':>6s} {'P(seats)':>8s}")
    for s_, a, b in zip(state, out["now"]["lists"], out["next"]["lists"]):
        print(f"{s_['name'][:28]:28s} {s_['won']:3d} {s_['now_pct']:6.1f} {s_['now_lo']:5.1f}-{s_['now_hi']:<5.1f} {s_['walk_log_sd']:5.2f} | "
              f"{a['central']:3d} {a['median']:3d} {a['lo']:3d}-{a['hi']:<3d}| {b['central']:3d} {b['median']:3d} {b['lo']:3d}-{b['hi']:<3d} {b['p_seats']:8.2f}")
    for key in ("now", "next"):
        g = out[key]["groups"]
        print(f"{key}: " + "; ".join(f"{k} {v['median']} ({v['lo']}-{v['hi']}) P61 {v['p61']:.2f}" for k, v in g.items())
              + f"; largest {out[key]['largest']}; sd {out[key]['sd']}; outcomes {out[key]['outcomes']}")
    for s_ in scen:
        print(f"  {s_['date']} p {s_['p']:.2f}: {s_['weeks_ahead']:.0f} weeks ahead -> {s_['weeks_of_walk']:.1f} of walk; sd {s_['sd']}; "
              f"2026 bloc P61 {s_['groups']['bloc_2026']['p61']:.2f}, coalition+Ra'am P61 {s_['groups']['coalition_raam']['p61']:.2f}; central {s_['central']}")
    print("timing, the model against the record:", [(r["by"], r["model"], r["record"]) for r in out["terms"]["model_vs_record"]])
    print("record, poll average against the result:", [(r["bin"], r["nb"], r["likud"], r["arab"], r["haredi"]) for r in hz["bins"]])
    print("record, one list between two elections:", hz["list_moves"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
