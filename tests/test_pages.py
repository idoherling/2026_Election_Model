"""The pages that cover both elections (src/build_pages.py): party profiles, the seat
calculator, the downloads and the search index. The calculator's seat law is written a
second time, in site/seatlaw.js, so it is checked here against the project's own."""
from __future__ import annotations

import csv
import io
import json
import re
import subprocess

import numpy as np
import pytest

import build_pages
import election_night as en
import simulate
import site_checks
import site_shell

E = site_shell.elections()
NODE = site_checks.find_node()
needs_node = pytest.mark.skipif(NODE is None, reason="node not found (set NODE)")


@pytest.fixture(scope="module")
def built() -> dict:
    return build_pages.build()


def test_the_committed_files_are_current(built):
    for name, text in built.items():
        with open(build_pages.OUT_DIR / name, encoding="utf-8", newline="") as f:
            assert f.read() == text, f"stale: run src/build_pages.py ({name})"
    on_disk = {f"data/{p.name}" for p in (build_pages.OUT_DIR / "data").iterdir()} - {"data/next-simulations.bin"}     # build_outlook.py
    assert on_disk == {n for n in built if n.startswith("data/")}


# ---------------------------------------------------------------- the seat law
def js_law(cases: list) -> list:
    code = ("const f=require(process.argv[1]);const c=JSON.parse(require('fs').readFileSync(0,'utf8'));"
            "console.log(JSON.stringify(c.map(x=>{const r=f(Object.entries(x.v).map(([k,v])=>({k,v})),x.pairs,{total:x.total,threshold:x.t});"
            "return {seats:r.seats,passed:[...r.passed],last:r.last,factions:r.factions}})))")
    r = subprocess.run([NODE, "-e", code, str(build_pages.SITE / "seatlaw.js")], input=json.dumps(cases),
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_the_browser_seat_law_is_the_projects_own():
    rng = np.random.default_rng(27)
    cases, want = [], []
    for _ in range(400):
        n = int(rng.integers(4, 15))
        v = {f"L{i}": int(x) for i, x in enumerate(5_000_000 * rng.dirichlet(np.full(n, 0.8)) + 1)}
        order = [f"L{i}" for i in rng.permutation(n)]
        pairs = [order[2 * i:2 * i + 2] for i in range(int(rng.integers(0, n // 2 + 1)))]
        rest = int(rng.integers(0, 300_000))
        # allocate() resolves pairs by component id, and here every list is its own
        want.append(en.allocate({**v, en.REST: rest}, [tuple(p) for p in pairs]))
        cases.append({"v": v, "pairs": pairs, "total": sum(v.values()) + rest, "t": 3.25})
    for c, w, g in zip(cases, want, js_law(cases)):
        assert set(g["passed"]) == set(w.passed), c
        assert g["seats"] == {k: s for k, s in w.seats.items() if k != en.REST}, c


@needs_node
def test_the_calculator_opens_on_the_published_seats():
    calc = build_pages.calculator()
    cases = [{"v": b["v"], "pairs": calc["pairs"][b["pairs"]], "total": b["total"], "t": calc["threshold"]}
             for b in calc["bases"].values()]
    got = dict(zip(calc["bases"], js_law(cases)))
    for base in ("result", "forecast"):
        assert got[base]["seats"] == {n: E["states"][base]["lists"].get(n, [0])[0] for n in calc["bases"][base]["v"]}
    assert calc["threshold"] == 100 * simulate.THRESHOLD
    # the polls alone, without the model's corrections, stay close to the forecast but need not equal it
    near = {n: abs(s - E["states"]["next"]["lists"].get(n, [0])[0]) for n, s in got["polls"]["seats"].items()}
    assert sum(got["polls"]["seats"].values()) == 120 and max(near.values()) <= 2, near


@needs_node
def test_the_votes_needed_for_the_last_seat_are_exact():
    calc = build_pages.calculator()
    base, pairs = calc["bases"]["result"], calc["pairs"]["2026"]
    one = {"v": base["v"], "pairs": pairs, "total": base["total"], "t": 3.25}
    r = js_law([one])[0]
    cases, sides = [], []
    for i, f in enumerate(r["factions"]):
        if i == r["last"]:
            continue
        for extra in (int(f["need"]) - 1, int(f["need"]) + 1):
            v = dict(base["v"])
            v[f["m"][0]] += extra
            cases.append({**one, "v": v, "total": base["total"] + extra})
            sides.append((f, extra > f["need"]))
    assert len(sides) >= 10
    for (f, enough), g in zip(sides, js_law(cases)):
        assert sum(g["seats"][k] for k in f["m"]) == f["s"] + enough, f


# ------------------------------------------------------------------ the lists
def test_no_two_lists_in_one_knesset_share_a_colour():
    tokens = en.site_lexicon()["tokens"]
    themes = re.split(r":root\[data-theme=\"dark\"\]", tokens)
    assert len(themes) == 2
    for css in themes:
        colour = dict(re.findall(r"--p-(\w+):\s*(#[0-9a-fA-F]{6})", css.split("@media")[0]))
        assert len(colour) > 10
        for name, s in E["states"].items():
            used = [colour[E["lists"][n]["v"]].lower() for n in s["lists"]]
            assert len(set(used)) == len(used), (name, used)
    # Bennett 2026 and Yesh Atid ran as one list in 2026 and are two now
    assert len({E["lists"][n]["col"] for n in ("Bennett 2026", "Yesh Atid", build_pages.TOGETHER)}) == 3


def test_ids_survive_a_shared_link():
    """The calculator, the builder and the simulations join ids with . , : & and = in the address."""
    ids = [x["id"] for x in E["lists"].values()]
    assert len(set(ids)) == len(ids)
    assert all(re.fullmatch(r"[a-z0-9_]+", i) for i in ids)
    src = (build_pages.SITE / "calculator.html").read_text(encoding="utf-8")
    assert 'join("_")' not in src and 'split("_")' not in src


def test_profiles_carry_the_published_numbers():
    p = build_pages.parties()
    n = len(p["polls"]["d"])
    assert p["polls"]["d"] == sorted(p["polls"]["d"]) and len(p["polls"]["w"]) == n
    assert set(p["lists"]) == set(E["lists"]) == set(p["polls"]["s"])
    for name, s in p["polls"]["s"].items():
        assert len(s) == n and any(v is not None for v in s), name
    for name, one in p["lists"].items():
        if "f" in one:
            assert sum(c for _, c in one["f"]["hist"]) == 2500, name
    assert {x for x in p["split"]} == {"Bennett 2026", "Yesh Atid"}
    assert sum(p["split"].values()) == E["states"]["result"]["lists"][build_pages.TOGETHER][0]


def test_csv_files_hold_every_row():
    site = json.loads((build_pages.OUT_DIR / "site_data.json").read_text(encoding="utf-8"))
    rows = {}
    for name, (_, _, _, _, head, body) in build_pages.tables().items():
        got = list(csv.reader(io.StringIO(build_pages.csv_text(head, body).lstrip("\ufeff"))))
        assert {len(r) for r in got} == {len(head)}, name
        assert len(set(head)) == len(head), name
        rows[name] = got[1:]
    assert len(rows["polls_2022_2026.csv"]) == len(site["ledger"]["rows"])
    assert all(sum(map(int, r[1:])) == 120 for r in rows["simulations_2026.csv"])
    assert sum(int(r[4]) for r in rows["forecast_and_result_2026.csv"]) == 120


# ----------------------------------------------------------------- the search
def test_every_search_entry_leads_somewhere():
    pages = {p.name: p.read_text(encoding="utf-8") for p in build_pages.OUT_DIR.glob("*.html")}
    sources = {s["id"] for s in json.loads((build_pages.OUT_DIR / "annex-data.json").read_text(encoding="utf-8"))["sources"]}
    ids = {x["id"] for x in E["lists"].values()}
    entries = build_pages.search()
    assert {e[0] for e in entries} == {"page", "party", "part", "insight", "log", "source"}
    for group, e, h, a, ah, url, words in entries:
        assert e and h and a and ah, url
        assert not re.search("[א-ת]", e) or group in ("log", "source"), e
        file, _, at = url.partition("#")
        if file.endswith(".xml"):
            assert (build_pages.OUT_DIR / file).exists(), url
            continue
        html = pages[file.partition("?")[0]]
        if group == "party":
            assert at in ids, url
        elif at.startswith("src-"):
            assert at[4:] in sources, url
        elif group == "log":
            assert f"## {at[1:]}. " in html, url      # the page writes id="sN" from the log's own headings
        elif group == "insight":
            assert f'id: "{at}"' in html, url
        elif at and group == "page":
            assert any(h2 == url for era in site_shell.NAV.values() for *_, h2 in era + site_shell.EXTRA), url
        elif at:
            assert re.search(rf'id="{re.escape(at)}"', html), url
    assert len({e[5] for e in entries}) == len(entries)
