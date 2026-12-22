"""government.html, lab.html, the calculator's turnout sliders, and the models behind them (dossier s.79 to s.84):
the committed pages are current, the browser counts seats as the model does, and the numbers add up. No network, no MCMC."""
from __future__ import annotations

import json
import re
import subprocess

import numpy as np
import pytest

import build_outlook
import build_pages
import formation_outcome
import next_government
import next_mergers
import next_survival
import site_checks
import site_shell
from next_model import LISTS, PAIRS

NEXT = build_pages.NEXT
NODE = site_checks.find_node()
needs_node = pytest.mark.skipif(NODE is None, reason="node not found (set NODE)")
read = lambda name: json.loads((NEXT / name).read_text(encoding="utf-8"))


def _node(code: str, data) -> object:
    r = subprocess.run([NODE, "-e", code], input=json.dumps(data), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout)


# ------------------------------------------------------------------ the pages
def test_the_committed_pages_are_current():
    for name, x in build_outlook.build().items():
        f = build_outlook.OUT_DIR / name
        assert (f.read_bytes() if isinstance(x, bytes) else f.read_text(encoding="utf-8")) == x, f"stale: run src/build_outlook.py ({name})"


@pytest.mark.parametrize("page", ["government", "lab"])
def test_words(page):
    t = (build_pages.SITE / f"{page}.html").read_text(encoding="utf-8")
    for bad in ("מחנה השינוי", "מושבים", "Others", "__"):
        assert bad not in re.sub(r"__[A-Z_]+__", "", t), bad


def test_the_vote_of_confidence_adds_up():
    votes = build_outlook.CONFIDENCE
    seats = site_shell.elections()["states"]["next"]["lists"]
    assert sum(sum(v) if isinstance(v, (list, tuple)) else v for v in _flat(votes)) == 120
    g = formation_outcome.GOVERNMENT["vote"]
    assert g["for"] + g["against"] + g["abstained"] + g["absent"] == 120
    assert g["for"] < 61 and seats


def _flat(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from _flat(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _flat(v)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        yield o


# ------------------------------------------------------------- the simulations
def test_the_simulations_sum_to_a_knesset_and_to_the_forecast():
    z, f = np.load(NEXT / "sims.npz"), read("forecast.json")["next"]
    seats = z["next"]
    assert (seats.sum(axis=1) == 120).all() and seats.shape[1] == len(LISTS)
    for k, ids in build_outlook.lab()["groups"].items():
        if k in f["groups"]:
            t = seats[:, [LISTS.index(i) for i in ids]].sum(axis=1)
            assert (t >= 61).mean() == pytest.approx(f["groups"][k]["p61"], abs=1e-3), k


def test_the_file_the_browser_reads_is_the_simulations():
    raw = build_outlook.simulations()
    head, body = raw.split(b"\n", 1)
    h = json.loads(head)
    k, n = len(h["ids"]), h["n"]
    seats = np.frombuffer(body[:n * k], dtype=np.uint8).reshape(n, k)
    share = np.frombuffer(body[n * k:], dtype="<u2").reshape(n, k) / 65535
    z = np.load(NEXT / "sims.npz")
    assert h["ids"] == list(LISTS) and (seats == z["next"]).all()
    assert np.abs(share - z["next_share"]).max() < 1e-5


@needs_node
def test_the_lab_counts_seats_as_the_model_does():
    """lab.html runs the seat law again on the rounded shares; with nothing changed it must give the model's Knesset."""
    z = np.load(NEXT / "sims.npz")
    q = np.round(z["next_share"][:1500].astype(float) * 65535).astype(int)
    law = str(build_pages.SITE / "seatlaw.js")
    got = np.array(_node(f"const f=require({json.dumps(law)}),d=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                         "console.log(JSON.stringify(d.q.map(r=>{const s=f(d.ids.map((k,i)=>({k,v:r[i]})),d.pairs,"
                         "{total:r.reduce((a,b)=>a+b,0),threshold:3.25}).seats;return d.ids.map(k=>s[k])})))",
                         {"q": q.tolist(), "ids": list(LISTS), "pairs": [list(p) for p in PAIRS]}))
    want = z["next"][:1500]
    assert (got == want).all(axis=1).mean() > 0.99          # the rest are ties made by rounding the shares
    assert np.abs(got.mean(axis=0) - want.mean(axis=0)).max() < 0.02


# ------------------------------------------------------------------ the models
def test_the_past_elections_pass_the_rule_written_before_the_run():
    g = read("backtest.json")["grade"]
    level, result = g["arms"]["level"], g["arms"]["result"]
    assert level["crps"] < result["crps"] and 0.80 <= level["cover"] <= 0.97
    assert g["level_wins_against"]["result"] > g["n"] / 2


def test_survival_is_a_distribution_and_the_rule_chose_the_model():
    d = read("survival.json")
    c = d["cases"]["minority"]
    for k in ("falls_by", "election_by"):
        assert all(0 <= a <= b <= 1 for a, b in zip(c[k], c[k][1:])), k
    assert all(f >= e - 1e-9 for f, e in zip(c["falls_by"], c["election_by"]))      # it falls before the vote is held
    assert next_survival.choose(d["grades"]) == d["model"]
    assert d["one_case"] is ("minority" not in d["model"] and d["model"] != "both")
    assert sum(p for _, p in next_survival.timing(d)) == pytest.approx(1, abs=0.01)
    assert [t["p"] for t in read("forecast.json")["timing"]] == pytest.approx([p for _, p in next_survival.timing(d)], abs=0.02)


def test_the_measured_merger_rate_is_used_only_if_it_predicts_better():
    m = read("mergers.json")
    use = [r for r in m["mergers"] if not r["below"]]
    assert m["used"] == len(use) and m["log_sd"] > 0
    for r in m["mergers"]:
        assert r["kept"] == pytest.approx(r["joint"] / r["sum"], abs=0.01)
    better = m["loo_mae"]["measured"] < m["loo_mae"]["keeps all"]
    assert m["passes"] is better and m["default"] == (round(m["measured"], 2) if better else 1)
    gesher = next(r for r in m["mergers"] if "Gesher" in r["name"])
    assert gesher["below"]                                  # a partner that no poll shows is not above the threshold
    assert m == json.loads(json.dumps(next_mergers.build()))


def test_who_governs_sums_to_one_and_the_route_is_off_by_default():
    import government_formation as gf
    g = read("government.json")
    assert sum(v[0] for v in g["sides"].values()) == pytest.approx(1, abs=0.005)
    assert sum(v[0] for v in g["pm"].values()) == pytest.approx(1, abs=0.005)
    assert all(lo <= p <= hi for p, lo, hi in [*g["sides"].values(), *g["pm"].values()])
    assert g["chain"]["log"] > g["chain"]["record_log"] and g["route"]["kept"]
    assert not gf.BEHAVIOR.get("supply_route")              # so the frozen forecast and the 2026 pages never see it


def test_the_government_forecast_is_graded_as_published():
    d = json.loads((build_pages.ROOT / "data" / "processed" / "formation_outcome.json").read_text(encoding="utf-8"))
    assert d == json.loads(json.dumps(formation_outcome.build()))
    for s in d["steps"]:
        total = sum(s["pm"].values())
        assert total <= 1.01 if s["id"] == "market" else total == pytest.approx(1, abs=0.02), s["id"]     # the market names five people
        assert s["log"] == pytest.approx(np.log(max(s["p"], 5e-4)), abs=0.01)


# ------------------------------------------------------------ turnout by sector
def _calc_js() -> str:
    src = (build_pages.SITE / "calculator.html").read_text(encoding="utf-8")
    return src.split("/* turnout by sector.")[1].split("*/", 1)[1].split("/* lists that run together")[0]


@needs_node
def test_turnout_sliders_move_votes_and_nothing_else():
    calc, t = build_pages.calculator(), json.loads(build_pages.TURNOUT.read_text(encoding="utf-8"))
    base = calc["bases"]["result"]
    v = {n: 100 * x / base["total"] for n, x in base["v"].items()}
    now = {x["id"]: x["t"] for x in calc["turnout"]["sectors"]}
    run = lambda r, rb=None, w=v: _node("const d=JSON.parse(require('fs').readFileSync(0,'utf8')),P=d.P;" + _calc_js()
                                       + "console.log(JSON.stringify(eff({v:d.v,r:d.r,rb:d.rb})))", {"P": calc, "v": w, "r": r, "rb": rb or {}})
    assert run({}) == pytest.approx(v)
    assert run(now) == pytest.approx(v, abs=1e-6)                                   # October's own turnout changes nothing
    # Arab turnout at 60%: the same arithmetic on the counted votes
    f = 60 / now["arab"]
    left = {n: sum(x * (f if k == "arab" else 1) for k, x in s.items()) for n, s in t["votes"].items()}
    want = {n: 100 * left[n] / sum(left.values()) for n in v}
    got = run({"arab": 60})
    assert got == pytest.approx(want, abs=0.01)
    assert got["Ra'am"] < v["Ra'am"] and got["Likud"] > v["Likud"]
    # moving a slider there and back, with the shares fixed in between, returns to the start
    assert run({}, {"arab": 60}, got) == pytest.approx(v, abs=1e-6)


def test_every_calculator_list_has_a_turnout_profile():
    c = build_pages.calculator()
    w = c["turnout"]["w"]
    for b in c["bases"].values():
        assert all(n in w or n in ("Bennett 2026", "Yesh Atid") for n in b["v"]), set(b["v"]) - set(w)
    for n, part in {**w, "all": c["turnout"]["all"]}.items():
        assert sum(part.values()) == pytest.approx(1, abs=1e-3), n
