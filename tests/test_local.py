"""The local results (towns.html) and the voter flows (flows.html): dossier s.84, s.85. No network, no MCMC.
The parts that read data/raw are skipped where it is absent."""
from __future__ import annotations

import csv
import json
import re
import subprocess

import numpy as np
import pytest

import build_local
import build_play
import local_2026 as lo
import site_checks
import site_shell
import voter_flows

NODE = site_checks.find_node()
RAW = (lo.KALPI / "expb_26.csv").exists() and (lo.RAW / "cbs" / "bycode2023.xlsx").exists()
needs_raw = pytest.mark.skipif(not RAW, reason="data/raw is not in git")
PAGES = ("towns.html", "flows.html")


def _json(f):
    return json.loads((lo.OUT / f).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def turn():
    return _json("turnout.json")


@pytest.fixture(scope="module")
def flow():
    return _json("flows.json")


@pytest.fixture(scope="module")
def certified():
    with open(lo.RESULT, encoding="utf-8") as f:
        return {r["list"]: int(r["votes"]) for r in csv.DictReader(l for l in f if not l.startswith("#"))}


@pytest.fixture(scope="module")
def built():
    return build_local.build()


# ------------------------------------------------------------------ the committed data
def test_sector_votes_add_up_to_the_certified_result(turn, certified):
    by = {n: sum(v.values()) for n, v in turn["votes"].items()}
    for letter, pid in lo.LETTERS["2026"].items():
        assert by[lo.NAME_2026[pid]] == certified[letter], letter
    assert by["Small parties"] == sum(v for k, v in certified.items() if k not in lo.LETTERS["2026"])
    assert sum(by.values()) == sum(certified.values()) == turn["valid"]


def test_turnout_file_fits_the_calculator(turn):
    ids = [s["id"] for s in turn["sectors"]]
    assert set(turn["votes"]) == {*lo.NAME_2026.values(), "Small parties"} and set(lo.NAME_2026.values()) <= set(site_shell.elections()["lists"])
    for s in turn["sectors"]:
        assert sum(v[s["id"]] for v in turn["votes"].values()) == s["valid"], s["id"]
        assert s["turnout"] is None if s["id"] == "envelopes" else 0.5 < s["turnout"] < 1
    assert all(list(v) == ids for v in turn["votes"].values())
    for k in ("eligible", "voters", "valid"):
        assert sum(s[k] for s in turn["sectors"]) == turn[k]
    # people who voted away from their station are the envelope vote, to within half a percent
    away, env = sum(s["elsewhere"] for s in turn["sectors"]), next(s for s in turn["sectors"] if s["id"] == "envelopes")
    assert abs(away - env["voters"]) < 0.005 * env["voters"]


def test_panel_adds_up_in_every_election(certified):
    tot = {}
    for r in build_local._rows("localities.csv"):
        t = tot.setdefault(r["cycle"], {})
        votes = [int(r[i]) for i in (*lo.LETTERS[r["cycle"]].values(), "small")]
        assert sum(votes) == int(r["valid"]), (r["cycle"], r["locality"])
        for k in ("eligible", "voters", "valid"):
            t[k] = t.get(k, 0) + int(r[k])
    assert list(tot["2026"].values()) == [7331981, 5717397, sum(certified.values())]
    assert tot["2022"]["valid"] == 4764742 and set(tot) == set(lo.CYCLES)


def test_flows_add_up_and_passed_the_rule(flow):
    F, L, H = (np.array(flow[k], float) for k in ("votes", "lo", "hi"))
    assert np.allclose(F.sum(axis=1), flow["row_totals"], atol=20) and np.allclose(F.sum(axis=0), flow["col_totals"], atol=20)
    assert (L <= F + 1).all() and (F <= H + 1).all() and (F >= 0).all()
    r1, r2 = flow["rule"]["held_out"]["mae"], flow["rule"]["known_answer"]
    assert flow["rule"]["version"] == "sectors" and r1["sectors"] < min(v for k, v in r1.items() if k != "sectors")
    assert r2["error_points"] <= 3 and r2["correlation"] >= .95 and r2["widen"] >= 1 and flow["rule"]["published"]
    assert abs(np.array(flow["blocs"]["votes"]).sum() - F.sum()) < 50


def test_the_flow_solver():
    rng = np.random.default_rng(1)
    v = voter_flows.simplex(rng.normal(0, 1, (50, 6)))
    assert np.allclose(v.sum(axis=1), 1) and (v >= 0).all()
    B = rng.dirichlet(np.full(5, .4), 4)
    X = rng.dirichlet(np.full(4, .5), 400)
    got = voter_flows.solve(X.T @ X / 400, X.T @ (X @ B) / 400, iters=6000)
    assert np.allclose(got, B, atol=.01) and np.allclose(got.sum(axis=1), 1)


# ------------------------------------------------------------------ the raw files
@needs_raw
def test_committed_data_is_current():
    for f, text in lo.build().items():
        assert (lo.OUT / f).read_text(encoding="utf-8") == text, f"{f}: run python src/local_2026.py"


@needs_raw
def test_the_flows_come_out_the_same(flow):
    """The point estimate alone; the ranges and the rule take two minutes: python src/voter_flows.py."""
    assert np.abs(np.array(voter_flows.refit(flow["lambda"])) - np.array(flow["votes"])).max() <= 200


# ------------------------------------------------------------------ the pages
def test_committed_pages_are_current(built):
    for f, text in built.items():
        assert (build_local.OUT_DIR / f).read_text(encoding="utf-8") == text, f"{f}: run python src/build_local.py"


def test_town_payload(built):
    text = built["towns.json"]
    d = json.loads(text)
    assert len(text.encode()) < 900_000
    now = d["cycles"][-1]
    for i, c in enumerate(d["cycles"]):
        n = len(c["lists"]) + 3
        rows = [p[8 + i] for p in d["places"] if p[8 + i]]
        assert all(len(r) == n and sum(r[3:]) == r[2] for r in rows) and [sum(x) for x in zip(*rows)] == c["nat"], c["id"]
        assert {l[3] for l in c["lists"]} <= {"nb", "anti", "arab", "una"}
    assert len({p[0] for p in d["places"]}) == len(d["places"]) and all(p[1] and p[2] for p in d["places"])
    x0, y0, x1, y1 = d["box"]
    assert all(x0 < p[4] < x1 and y0 < p[5] < y1 for p in d["places"] if p[4] is not None)
    cols = [l[4] for l in now["lists"] if l[0] != "small"]
    assert all(cols) and len(set(cols)) == len(cols)
    names = {p[0]: p[1] for p in d["places"]}
    assert [names[k] for k in (3000, 5000, 9000, 6100, 2600)] == ["Jerusalem", "Tel Aviv-Yafo", "Beersheba", "Bnei Brak", "Eilat"]


def test_past_blocs_agree_with_the_rest_of_the_site():
    short = {"labor_gesher": "labor", "labor_gesher_meretz": "labor", "dem_union": "meretz"}
    for cycle, (_, lists, *_rest) in ((c, x) for c, x in build_play.PAST.items() if c in lo.CYCLES):
        for pid, l in lists.items():
            pid = short.get(pid, pid)
            if pid in lo.LETTERS[cycle].values():
                assert build_local.name(cycle, pid) == (l["en"], l["he"], l["b"]), (cycle, pid)


@pytest.mark.parametrize("page", PAGES)
def test_words(page):
    src = (build_local.build_pages.SITE / page).read_text(encoding="utf-8")
    assert "מחנה השינוי" not in src and "מושבים" not in src
    assert not re.search(r"\bOthers\b", src) and "אחרות" not in src


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("page", PAGES)
def test_scripts_parse(page, built, tmp_path):
    for i, js in enumerate(re.findall(r"<script>(.*?)</script>", built[page], re.S)):
        f = tmp_path / f"{i}.js"
        f.write_text(js, encoding="utf-8")
        r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:400]
