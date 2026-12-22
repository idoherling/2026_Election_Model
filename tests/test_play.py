"""play.html, "Beat the model": its numbers, its scoring and its words. No network, no MCMC."""
from __future__ import annotations

import json
import re
import subprocess

import pytest

import build_pages
import build_play
import site_checks
import validate_model

NODE = site_checks.find_node()
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")
SRC = (build_pages.ROOT / "site" / "play.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def data():
    return build_play.payload()


def test_committed_page_is_current():
    assert build_play.OUT.read_text(encoding="utf-8") == build_play.build(), "run python src/build_play.py"


def test_every_round_is_a_whole_knesset(data):
    for r in data["rounds"]:
        keys = set(r["lists"])
        for part in (r["start"], r["result"]):
            assert set(part) == keys and sum(part.values()) == 120, r["id"]
        assert all(v == 0 or v >= 4 for v in r["start"].values()), r["id"]
        assert len(r["rows"]) >= 8
        for row in r["rows"]:
            assert set(row["s"]) == keys and row["d"] < r["date"], (r["id"], row["f"])
        # medians and the lists left out do not always sum to 120, but they come close
        assert set(r["model"]) == keys and abs(sum(r["model"].values()) - 120) <= 3, r["id"]


def test_colours_and_letters_are_told_apart(data):
    for r in data["rounds"] + [data["next"]]:
        cols = [l["v"] for l in r["lists"].values()]
        assert len(set(cols)) == len(cols), r["id"]
        assert {l["b"] for l in r["lists"].values()} <= {"nb", "anti", "arab", "una"}


def test_past_blocs_match_the_model_record():
    """The blocs of the earlier elections agree with the overrides the model was graded with."""
    side = {"netanyahu_bloc": "nb", "opposition_bloc": "anti", "arab": "arab", "unknown": "una"}
    for (cycle, pid), bloc in _overrides().items():
        if cycle in build_play.PAST and pid in build_play.PAST[cycle][1]:
            assert build_play.PAST[cycle][1][pid]["b"] == side[bloc], (cycle, pid)


def _overrides() -> dict:
    o = validate_model.VAL_BLOC_OVERRIDES
    return {(c, p): b for c, d in o.items() for p, b in d.items()} if all(isinstance(v, dict) for v in o.values()) else dict(o)


def test_2026_is_the_scorecards_own_table(data):
    card, r = build_pages._read("scorecard.json"), data["rounds"][0]
    model = next(x for x in card["polls"]["rows"] if x["kind"] == "model")
    assert r["id"] == "2026" and r["model"] == {k: model["seats"][k] for k in r["lists"]}
    assert r["avg"] == {k: card["polls"]["average"]["seats"][k] for k in r["lists"]}
    assert len(r["rows"]) == card["polls"]["n_polls"]


def test_next_round_is_the_published_forecast(data):
    nxt = build_pages._read("next.json")
    assert sum(data["next"]["model"].values()) == sum(data["next"]["start"].values()) == 120
    assert list(data["next"]["model"].values()) == [x["central"] for x in nxt["next"]["lists"]]
    assert data["next"]["result"] is None or build_play.NEXT_RESULT.exists()


def _js(expr: str):
    code = SRC.split("/* ---- scoring:")[1].split("/* ---- end of scoring ---- */")[0].split("*/", 1)[1]
    out = subprocess.run([NODE, "-e", code + f"\nconsole.log(JSON.stringify({expr}));"], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@needs_node
def test_the_page_scores_like_the_scorecard(data):
    card, r = build_pages._read("scorecard.json")["polls"], data["rounds"][0]
    rows = [x for x in card["rows"]] + [card["average"]]
    seats = [{k: x["seats"][k] for k in r["lists"]} for x in rows]
    got = _js(f"{json.dumps(seats)}.map(v => grade(v, {json.dumps(r['result'])}, {json.dumps(r['lists'])}))")
    for x, g in zip(rows, got):
        assert g["err"] == pytest.approx(x["err"], abs=0.051), x
        assert g["nb"] == pytest.approx(x["nb"], abs=0.051), x
        assert g["thr"] == x["thr"], x


@needs_node
def test_ranking_and_ties():
    g = lambda err, nb: {"err": err, "nb": nb, "mae": 0, "thr": 0}
    rows = [{"kind": "poll", "g": g(20, 3)}, {"kind": "model", "g": g(16, 0)}, {"kind": "you", "g": g(16, 0)},
            {"kind": "average", "g": g(10.5, 0)}, {"kind": "poll", "g": g(16, -2)}]
    got = _js(f"rank({json.dumps(rows)}).map(x => [x.kind, x.place])")
    assert got == [["average", None], ["you", 1], ["model", 1], ["poll", 3], ["poll", 4]]


@needs_node
def test_a_saved_forecast_is_scored_once_there_is_a_result():
    """The path the next election needs: a link made in 2026, two lists merged by the vote, one new list."""
    lists = {"likud": {"b": "nb"}, "left": {"b": "anti"}}
    link = "likud:60,democrats:30,yashar:30"
    result = {"likud": 50, "left": 62, "fresh": 8}
    got = _js(f"grade(carry(parseSeats('{link}'), {{democrats: 'left', yashar: 'left'}}), {json.dumps(result)}, {json.dumps(lists)})")
    assert got == {"err": 10 + 2 + 8, "mae": 20 / 3, "nb": 10, "thr": 1}
    # a list that is gone and has no entry in `became` is a miss, not an error
    assert _js(f"grade({{likud: 50, left: 62, old: 8}}, {json.dumps(result)}, {json.dumps(lists)}).err") == 16


@needs_node
@pytest.mark.parametrize("bad", ["", "likud:119", "likud:60,likud:60", "likud:60,x:-60,y:120", "likud:60;yashar:60",
                                 "<b>:120", "likud:1e2,yashar:20"])
def test_a_broken_link_is_ignored(bad):
    assert _js(f"parseSeats({json.dumps(bad)})") is None


def test_the_date_is_called_self_declared():
    assert "Anyone can edit an address, so it proves nothing by itself" in SRC
    assert "כל אחד יכול לערוך כתובת, ולכן הוא לא הוכחה" in SRC


def test_the_result_is_not_shown_before_the_lock():
    """In practice mode the result reaches the page's text only through the locked state."""
    assert "T(\"tableL\"" in SRC and '<section id="table" hidden>' in SRC
    edit = SRC.split('if (mode === "edit") {')[1].split("} else if (!NEXT || FINAL) {")[0]
    assert "R.result" not in edit and "R.model" not in edit and "table()" not in edit


def test_words():
    page = build_play.OUT.read_text(encoding="utf-8")
    assert not re.search(r"מושבים|מחנה השינוי", page)
    assert not re.search(r"\bOthers\b", SRC)
    assert "__" + "PLAY__" not in page and "/*__SHELL" not in page and "__EN_" not in page
