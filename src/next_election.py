"""The model for the next election, run on what exists after the 2026 vote.

    RECORD_2026=1 MODEL_CONFIG=next python src/next_election.py

Research, not part of the pipeline; nothing on the site reads it.

State. On 27 October 2026 the standing of every list is known exactly: the
certified result. From there each list walks with the weekly drift the 2026
fit estimated (tau, the 2026 eve posterior in the harness cache), and the
walk is updated on the seat polls published since the vote
(data/post_election_polls.csv) through the model's own observation equation
(bayes_model.fit): Student-t(4) around latent share + house effect, scale
(s_obs + 0.002) x lam. The pollster's post-election house effect is not
known (firms re-weight to the new result), so it is drawn around zero with
the fitted between-firm and between-group spread, and shared by that firm's
polls. The update is a small NUTS fit of that walk.

Projection. validate_bayes.project_cycle, the graded projection, under the
configuration for the next election (dossier s.76): the nine-cycle error
record with nothing left out, the trailing-Likud ramp, unit-variance t
shocks, the vote-share residual line, the Arab turnout term (base = the
2026 turnout, expected = the mean of the joint-list cycles), the haredi
lift, the 3.25% threshold and Bader-Ofer with the five surplus agreements
of 2026 carried over. No list is new, so the new-straddler rule is idle.

What it is not. The drift is a random walk fitted inside one campaign and
graded up to eight weeks out; beyond that the ranges are an extrapolation.
The lists are those of 2026: mergers, splits and new parties are not
modelled.
"""
from __future__ import annotations   # the venv is Python 3.9

import sys
import warnings

import numpy as np
import pandas as pd

import record

if not record.NEXT:
    raise SystemExit("run with RECORD_2026=1 MODEL_CONFIG=next (the model for the next election, s.76)")
warnings.filterwarnings("ignore")

import bayes_model as bm                # noqa: E402
import error_decomposition as ed        # noqa: E402
import scrape_polls as sp               # noqa: E402
import validate_bayes as vb             # noqa: E402
import validate_model as vm             # noqa: E402
from normalize import load_party_registry   # noqa: E402

ELECTION = pd.Timestamp("2026-10-27")
THRESHOLD = 0.0325
POLLS = record.DATA_DIR / "post_election_polls.csv"
HORIZONS = [("if held now", None), ("June 2027", "2027-06-15"), ("June 2028", "2028-06-13"),
            ("on schedule, 29 Oct 2030", "2030-10-29")]


def window():
    """The 2026 eve window of the harness: its lists and its posterior."""
    polls = pd.read_csv(sp.PROCESSED_DIR / "polls.csv", parse_dates=["fieldwork_end"])
    asof = ELECTION - pd.Timedelta(days=1)
    data = vb.harness_prepare(vb.harness_frame(polls, "2026", ELECTION, asof, verbose=False), asof)
    idata = vb.load_or_fit(vb.harness_cache_dir() / "2026_eve.nc", data, 600, 600)
    return polls, data, idata


def result(components: list) -> tuple:
    """(vote share of each list among the window's lists, seats won)."""
    rv = record.ran_vote_shares(dtype={"cycle": str})
    rv = vb.apply_decomp(rv[rv["cycle"] == "2026"], "2026")
    share = dict(zip(rv["party_id"], rv["vote_pct"] / 100.0))
    seats = dict(zip(rv["party_id"], rv["seats"].astype(int)))
    s = np.array([share[c] for c in components])
    return s / s.sum(), np.array([seats[c] for c in components])


def new_polls(components: list) -> list:
    """[(date, weeks since the election, {list index: seats})], oldest first."""
    d = pd.read_csv(POLLS, parse_dates=["date"])
    d = vb.apply_decomp(d, "2026")
    idx = {c: i for i, c in enumerate(components)}
    out = []
    for date, g in d.groupby("date"):
        out.append((date, (date - ELECTION).days / 7.0, g["pollster"].iloc[0],
                    {idx[p]: float(s) for p, s in zip(g["party_id"], g["seats"])}))
    return sorted(out, key=lambda r: r[0])


def update(data, idata, s0, seat_lists, polls_new, seed):
    """Posterior draws of the latent (CLR) at the last poll and of tau: a
    small NUTS fit of the walk from the result. tau, s_obs and the house
    spread enter with log-normal priors matched to the 2026 posterior."""
    import pymc as pm
    import pytensor.tensor as pt
    post = idata.posterior
    B = len(data["components"])
    lmom = lambda x: (np.log(x).mean(axis=0), np.log(x).std(axis=0))
    tau_m, tau_s = lmom(post["tau"].values.reshape(-1, B))
    so_m, so_s = lmom(post["s_obs"].values.reshape(-1, B))
    hs_m, hs_s = lmom(np.sqrt(post["sigma_f"].values.ravel() ** 2 + post["sigma_g"].values.ravel() ** 2))
    firms = sorted({p[2] for p in polls_new})
    q = bm.lam_prior_q(firms)
    passing = np.array(seat_lists)                       # the lists every poll since the vote seats
    with pm.Model():
        tau = pm.LogNormal("tau", tau_m, tau_s, shape=B)
        s_obs = pm.LogNormal("s_obs", so_m, so_s, shape=B)
        house_sd = pm.LogNormal("house_sd", hs_m, hs_s)
        lam = pm.LogNormal("lam", np.log(1.0 / q ** 2), bm.LAM_PRIOR_SIGMA, shape=len(firms))
        delta = pm.Normal("delta", 0.0, 1.0, shape=(len(firms), B)) * house_sd   # unknown after the vote
        z, t_prev = pt.as_tensor_variable(np.log(s0)), 0.0
        for k, (_, t, firm, obs) in enumerate(polls_new):
            z = z + np.sqrt(t - t_prev) * tau * pm.Normal(f"step{k}", 0.0, 1.0, shape=B)
            t_prev = t
            sh = pt.special.softmax(z)
            scale = 120.0 / sh[passing].sum()            # share -> seats among the seated lists
            f, ii = firms.index(firm), np.array(sorted(obs))
            pm.StudentT(f"y{k}", nu=4, mu=(sh[ii] + delta[f, ii]) * scale,
                        sigma=(s_obs[ii] + 0.002) * lam[f] * scale, observed=np.array([obs[i] for i in ii]))
        pm.Deterministic("z_last", z - z.mean())
        fit = pm.sample(draws=1000, tune=1500, chains=4, cores=4, target_accept=0.95,
                        random_seed=seed, progressbar=False)
    import arviz as az
    summ = az.summary(fit, var_names=["z_last", "tau", "lam", "house_sd"])
    diag = {"divergences": int(fit.sample_stats["diverging"].sum()), "max_rhat": float(summ["r_hat"].max()),
            "min_ess": float(summ["ess_bulk"].min()), "lam": float(fit.posterior["lam"].mean()),
            "house_sd": float(fit.posterior["house_sd"].mean())}
    zc = fit.posterior["z_last"].values.reshape(-1, B)
    return zc, fit.posterior["tau"].values.reshape(-1, B), diag


def next_params(polls) -> dict:
    """The projection's parameters from the whole nine-cycle record."""
    p = ed.decompose()
    p["trail"] = vb.trailing_likud_params(polls, record.results())
    p["new_lists"], p["solo_seats"] = set(), {}
    p["nstrad"] = vb.new_straddler_params()
    p["nstrad_ran"] = vb.new_straddler_params(record="ran")
    p["nstrad_fixed"] = vb.new_straddler_params(record="fixed")
    p["cycle"] = "2026"                                  # the id maps of the lists: DECOMP and the pairs
    p["pair_alias"] = vb._decomp_map("2026")
    p["registered_pairs"] = vm.REGISTERED_PAIRS["2026"]
    p["arab_lineage"], p["haredi_lineage"] = bm.arab_lineage_share(), bm.haredi_lineage_share()
    fx, vt = ed.decompose(index_fix=True), ed.decompose_vote()
    p["resid_lines"] = {"seat_fix": (fx["resid_base"], fx["resid_slope"]),
                        "vote": (vt["resid_base"], vt["resid_slope"])}
    p["resid_tail"] = {"seat": ed.seat_tail()["df"], "vote": vt["tail"]["df"]}
    # the Arab turnout term for the next election: the regression on every
    # cycle, the base = 2026's turnout, the expectation = the regime mean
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


def main() -> int:
    import xarray as xr
    polls, data, idata = window()
    comps = list(data["components"])
    s0, won = result(comps)
    seated = [i for i in range(len(comps)) if won[i] > 0]
    pn = new_polls(comps)
    zc, tau, diag = update(data, idata, s0, seated, pn, bm.SEED)
    now = np.exp(zc); now /= now.sum(axis=1, keepdims=True)
    eq = lambda s: 120.0 * s[..., seated] / s[..., seated].sum(axis=-1, keepdims=True)
    reg = load_party_registry()
    names = dict(zip(reg["party_id"], reg["name_en"]))
    label = {"bennett_2026+yesh_atid": "Together", "balad+hadash_taal": "Joint List"}
    nm = [label.get(c, names.get(c, c)) for c in comps]
    params = next_params(polls)
    asof = pn[-1][0]
    d2 = {"asof": asof, "components": comps, "firms": data["firms"], "last_obs_day": np.zeros(len(comps))}
    post = xr.Dataset({"zc": (("chain", "draw", "week", "block"), zc[None, :, None, :]),
                       "tau": (("chain", "draw", "block"), tau[None, :, :])})
    fake = type("Posterior", (), {"posterior": post})()
    print(f"polls since the vote: {[(str(p[0].date()), p[2], len(p[3])) for p in pn]}")
    print(f"update fit: {diag['divergences']} divergences, max r-hat {diag['max_rhat']:.3f}, min bulk ESS {diag['min_ess']:.0f}; "
          f"pollster noise multiplier {diag['lam']:.2f}, house-effect sd {diag['house_sd'] * 120:.2f} seats")
    at = params["arab_tab"]
    print(f"Arab turnout term: base {at['base']:.3f}, expected {at['mean_B']:.3f}, pass-through {at['k_loo']:.3f}, intercept {at['a_loo']:+.2f}")
    poll_last = pn[-1][3]
    print("\nstate of the walk at the last poll (seats among the seated lists, before any projection)")
    print(f"{'list':24s} {'won':>4s} {'result':>7s} {'poll':>5s} {'state':>6s}  5-95%")
    e0_, en = eq(s0), eq(now)
    for k, i in enumerate(seated):
        lo, hi = np.percentile(en[:, k], [5, 95])
        print(f"{nm[i]:24s} {won[i]:4d} {e0_[k]:7.1f} {poll_last.get(i, float('nan')):5.0f} {en[:, k].mean():6.1f}  {lo:.1f}-{hi:.1f}")
    for title, date in HORIZONS:
        eday = asof + pd.Timedelta(days=7) if date is None else pd.Timestamp(date)
        seats, blocs, base, _ = vb.project_cycle(d2, fake, eday, THRESHOLD, vm.REGISTERED_PAIRS["2026"], params, None,
                                                 np.random.default_rng(bm.SEED + 11))
        central = np.asarray(vb.project_cycle.last_central)
        nb = seats[:, blocs == "netanyahu_bloc"].sum(axis=1)
        opp = seats[:, blocs == "opposition_bloc"].sum(axis=1)
        arab = seats[:, [i for i, c in enumerate(comps) if c in ("raam", "balad+hadash_taal")]].sum(axis=1)
        raam = seats[:, comps.index("raam")]
        tr = vb.project_cycle.last_trail
        print(f"\n== {title} ({eday.date()}, {max((eday - asof).days, 0) / 7:.0f} weeks ahead) ==")
        print(f"{'list':24s} {'central':>7s} {'median':>6s} {'5-95%':>8s} {'P(seats)':>8s}")
        for i in np.argsort(-central):
            if central[i] == 0 and seats[:, i].mean() < 0.5:
                continue
            lo, hi = np.percentile(seats[:, i], [5, 95])
            print(f"{nm[i]:24s} {int(central[i]):7d} {int(np.median(seats[:, i])):6d} {int(lo):4d}-{int(hi):<3d} {(seats[:, i] > 0).mean():8.2f}")
        cb = lambda m: int(central[m].sum())
        ar = np.array([c in ("raam", "balad+hadash_taal") for c in comps])
        print(f"central blocs: Netanyahu bloc {cb(blocs == 'netanyahu_bloc')}, change bloc {cb(blocs == 'opposition_bloc')}, Arab lists {cb(ar)}")
        print(f"medians: Netanyahu bloc {int(np.median(nb))} ({int(np.percentile(nb, 5))}-{int(np.percentile(nb, 95))}), "
              f"change bloc {int(np.median(opp))} ({int(np.percentile(opp, 5))}-{int(np.percentile(opp, 95))}), "
              f"Arab lists {int(np.median(arab))} ({int(np.percentile(arab, 5))}-{int(np.percentile(arab, 95))})")
        print(f"P(Netanyahu bloc >= 61) {(nb >= 61).mean():.3f} | P(change bloc >= 61) {(opp >= 61).mean():.3f} | "
              f"P(change + Ra'am >= 61) {((opp + raam) >= 61).mean():.3f} | P(change + Arab lists >= 61) {((opp + arab) >= 61).mean():.3f} | "
              f"P(Likud largest) {(seats[:, comps.index('likud')] >= seats.max(axis=1)).mean():.3f}")
        print(f"trailing-Likud ramp: margin {tr.get('margin', float('nan')):+.1f} seats, weight {tr['frac']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
