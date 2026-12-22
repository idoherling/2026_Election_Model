"""The model for the next election (src/next_model.py, dossier s.78).

The fit is slow and needs the 2026 posterior, so the suite checks what
does not: the curated polls and the Wikipedia parser, the pure parts of
the model, the committed forecast's internal consistency, the horizon
study (two seconds, in a subprocess: the nine-election record is behind
RECORD_2026) and the page built from the forecast."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

import build_next
import next_horizon
import next_model as nm
import next_polls
import record

FORECAST = json.loads((record.PROCESSED_DIR / "next" / "forecast.json").read_text(encoding="utf-8"))
HORIZON = json.loads((record.PROCESSED_DIR / "next" / "horizon.json").read_text(encoding="utf-8"))

WIKI_TABLE = """
<h3>2026</h3>
<table class="wikitable"><tr><th>Fieldwork date</th><th>Polling firm</th><th>Publisher</th><th>Sample size</th>
<th>Likud</th><th>Yashar</th><th>Yesh Atid</th><th>Reserv.</th><th>Gov.</th></tr>
<tr><td>10 Dec</td><td colspan="8">The thirty-eighth government</td></tr>
<tr><td>8 Dec</td><td>Kantar</td><td>Amit Segal<sup>[15]</sup></td><td>&mdash;</td>
<td>31</td><td>24</td><td>(2.9%)</td><td>(3.1%)</td><td>&mdash;</td></tr>
</table>"""


def test_the_polls_file_holds_stated_numbers_only():
    everything = next_polls.load()
    polls = [p for p in everything if str(p["date"].date()) <= "2026-12-08"]      # the polls read when this was written
    assert [(str(p["date"].date()), p["pollster"]) for p in polls] == [
        ("2026-11-02", "Direct Polls"), ("2026-11-23", "TrendZone"), ("2026-11-30", "TrendZone"),
        ("2026-12-08", "Kantar")]
    for p in everything:
        assert p["source"].startswith("https://")
        assert (sum(p["seats"].values()) == 120) == p["complete"]
    assert [p["pollster"] for p in polls if p["wikipedia"]] == ["Kantar"]
    kantar = polls[-1]
    assert kantar["pct"] == {"zionist_home": 3.1, "yesh_atid": 2.9, "amcha_yisrael": 1.9}
    assert "bennett_2026" not in kantar["seats"] and "together" not in kantar["seats"]
    # the partial poll states six lists; nothing in it is worked out from bloc totals
    assert sorted(polls[1]["seats"]) == ["democrats", "joint_list", "likud", "rzp", "together", "yashar"]


def test_a_number_derived_from_bloc_totals_is_refused(tmp_path, monkeypatch):
    rows = (next_polls.CSV.read_text(encoding="utf-8").splitlines()[:2]
            + ["2026-11-23,TrendZone,,,no,raam,7,,derived from the stated bloc totals,no,https://example.org/x"])
    f = tmp_path / "next_polls.csv"
    f.write_text("\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(next_polls, "CSV", f)
    with pytest.raises(ValueError, match="bloc totals"):
        next_polls.load()


def test_the_wikipedia_table_parses_and_an_unknown_column_raises():
    got = next_polls.parse(WIKI_TABLE)
    assert len(got) == 1                                     # the event row is not a poll
    p = got[0]
    assert (str(p["date"].date()), p["pollster"], p["publisher"]) == ("2026-12-08", "Kantar", "Amit Segal")
    assert p["seats"] == {"likud": 31, "yashar": 24} and p["pct"] == {"yesh_atid": 2.9, "zionist_home": 3.1}
    with pytest.raises(ValueError, match="unknown column"):
        next_polls.parse(WIKI_TABLE.replace("<th>Yashar</th>", "<th>A New List</th>"))
    assert "@" not in next_polls.USER_AGENT                  # a generic client name, no contact details


ROW = ("<tr><td>12 Dec</td><td>Midgam</td><td>Channel 12</td><td>501</td>"
       "<td>30</td><td>25</td><td>(2.5%)</td><td>(3.0%)</td><td>&mdash;</td></tr>")


def table(*rows) -> str:
    return WIKI_TABLE.replace("</table>", "".join(rows) + "</table>")


def test_a_poll_row_is_read_or_reported_and_never_dropped():
    days = lambda html: [str(p["date"].date()) for p in next_polls.parse(html, [])]
    assert days(table(ROW)) == ["2026-12-08", "2026-12-12"]
    assert days(table(ROW.replace("12 Dec", "11\u201312 Dec"))) == ["2026-12-08", "2026-12-12"]      # a range: its last day
    # two polls that share a date and a firm cell
    two = (ROW.replace("<td>12 Dec</td><td>Midgam</td>", '<td rowspan="2">12 Dec</td><td rowspan="2">Midgam</td>'),
           ROW.replace("<td>12 Dec</td><td>Midgam</td>", "").replace("<td>30</td>", "<td>29</td>"))
    assert [p["seats"]["likud"] for p in next_polls.parse(table(*two), [])] == [31, 30, 29]
    # two lists under one number: nobody can say whose it is
    lost, joint = [], ROW.replace("<td>(2.5%)</td><td>(3.0%)</td>", '<td colspan="2">9</td>').replace("<td>&mdash;</td>", "<td>50</td>")
    assert len(next_polls.parse(table(joint), lost)) == 1 and len(lost) == 1 and "Midgam" in lost[0]
    with pytest.raises(ValueError, match="cannot be read"):
        next_polls.parse(table(joint))
    # a heading that names no year: January comes after the election, not before it
    assert days(table(ROW.replace("12 Dec", "5 Jan")).replace("<h3>2026</h3>", "<h3>Seat projections</h3>")) == ["2026-12-08", "2027-01-05"]


def test_the_check_reports_a_poll_the_file_lacks(capsys):
    extra = WIKI_TABLE.replace("</table>", "<tr><td>12 Dec</td><td>Midgam</td><td>Channel 12</td><td>501</td>"
                               "<td>30</td><td>25</td><td>(2.5%)</td><td>(3.0%)</td><td>&mdash;</td></tr></table>")
    assert next_polls.check(extra) == 1
    assert "ON THE PAGE, NOT IN THE FILE: 2026-12-12 Midgam" in capsys.readouterr().out


def test_the_model_runs_only_behind_the_switches():
    assert not record.NEXT                                   # the suite runs with the switches off
    with pytest.raises(SystemExit, match="RECORD_2026=1 MODEL_CONFIG=next"):
        nm.main()


def test_lists_groups_and_agreements():
    assert len(nm.LISTS) == len(set(nm.LISTS)) == 14
    for members in nm.GROUPS.values():
        assert set(members) <= set(nm.LISTS)
    grouped = set().union(*(set(v) for k, v in nm.GROUPS.items() if k != "change_2026"))
    assert "zionist_home" not in set().union(*map(set, nm.GROUPS.values()))     # the Reservists list is unaligned
    assert "bennett_2026" not in grouped                                         # in opposition, on neither side
    assert "utj" in nm.GROUPS["bloc_2026"] and "utj" in nm.GROUPS["coalition"]   # counted on both sides
    assert set(nm.GROUPS["right"]) == set(nm.GROUPS["bloc_2026"]) - {"utj"}
    for a, b in nm.PAIRS:
        assert a in nm.LISTS and b in nm.LISTS
    assert sum(nm.SPLIT_SEATS.values()) == 12 and set(nm.JOINT_2026["together"]) == set(nm.SPLIT_SEATS)
    assert abs(sum(p for _, p in nm.TIMING) - 1.0) < 0.002
    assert nm.TIMING[-1][0] == str(nm.SCHEDULED.date()) == "2030-10-29"
    assert nm.SCHEDULED.day_name() == "Tuesday"


def test_the_walk_stops_widening():
    hz = {"level": HORIZON["level"]}
    w = [nm.weeks_for(h, hz, 1.0) for h in (0, 10, 30, 90, 180, 365, 730, 1460)]
    assert w[0] == w[1] == 0.0 and all(b >= a for a, b in zip(w, w[1:]))
    cap = HORIZON["level"]["d2"] * np.exp(-nm.EVE_WINDOW_DAYS / HORIZON["level"]["t_days"])
    assert w[-1] <= cap and cap - w[-1] < 0.01 and w[5] > 0.98 * cap     # level by a year out
    assert nm.weeks_for(365, hz, 2.0) == pytest.approx(w[5] / 2.0)       # weeks, not seats: scaled by the walk's rate
    assert next_horizon.drift_sd(1e6, HORIZON["level"]) == pytest.approx(HORIZON["level"]["drift_limit"], abs=0.01)


def test_how_long_knessets_lasted():
    terms = nm.term_record()
    assert len(terms) == 10 and sum(t <= 14 for t in terms) == 3 and sum(t >= 47 for t in terms) == 3
    rec = nm.timing_record()
    assert rec == FORECAST["terms"]
    rows = rec["model_vs_record"]
    assert rows[-1]["model"] == rows[-1]["record"] == 1.0
    assert all(b["model"] >= a["model"] and b["record"] >= a["record"] for a, b in zip(rows, rows[1:]))


def test_modal_central():
    scen = [{"central": [3, 2], "p": 0.3}, {"central": [2, 3], "p": 0.4}, {"central": [3, 2], "p": 0.3}]
    assert nm.modal_central(scen) == [3, 2]


def test_the_committed_forecast_is_coherent():
    f = FORECAST
    assert [r["id"] for r in f["lists"]] == nm.LISTS and sum(r["won"] for r in f["lists"]) == 120
    polls = next_polls.load()
    assert [(p["date"], p["pollster"], p["seats"], p["pct"]) for p in f["polls"]] == [
        (str(p["date"].date()), p["pollster"], p["seats"], p["pct"]) for p in polls]     # run on the committed polls
    assert f["as_of"] == str(polls[-1]["date"].date()) and f["scheduled"] == "2030-10-29"
    assert f["fit"]["divergences"] == 0 and f["fit"]["max_rhat"] < 1.01
    assert f["config"] == record.NEXT_CONFIG["production"] and f["pairs"] == [list(p) for p in nm.PAIRS]
    assert [(s["date"], s["p"]) for s in f["timing"]] == nm.TIMING
    for block in [f["now"], f["next"]] + f["timing"]:
        assert abs(sum(block["outcomes"].values()) - 1.0) < 0.005
        g = block["groups"]
        assert g["right"]["p61"] <= g["bloc_2026"]["p61"] and g["coalition"]["p61"] <= g["coalition_raam"]["p61"] \
            <= g["coalition_arab"]["p61"]
        assert block["outcomes"]["right_alone"] == pytest.approx(g["right"]["p61"], abs=0.002)
    for block in (f["now"], f["next"]):
        rows = block["lists"]
        assert sum(r["central"] for r in rows) == 120
        for r in rows:
            assert r["lo"] <= r["median"] <= r["hi"] and 0.0 <= r["p_seats"] <= 1.0
            assert r["central"] == 0 or r["central"] >= 4            # nothing between the threshold and zero
    assert all(sum(s["central"]) == 120 for s in f["timing"])
    assert f["next"]["lists"][0]["id"] == "likud" and nm.modal_central(f["timing"]) == [r["central"] for r in f["next"]["lists"]]
    # the anchor: a list the polls barely speak about stays near its October share
    state = {r["id"]: r for r in f["state"]}
    assert abs(state["utj"]["now_pct"] - state["utj"]["result_pct"]) < 0.5
    assert state["bennett_2026"]["result_pct"] is None and state["bennett_2026"]["p_above"] < 0.5
    # the date barely matters: the scenarios' odds differ by a few points at most
    p61 = [s["groups"]["bloc_2026"]["p61"] for s in f["timing"]]
    assert max(p61) - min(p61) < 0.06
    assert f["horizon"]["grades"] == HORIZON["grades"] and f["horizon"]["level"] == HORIZON["level"]


def test_the_levelling_curve_beats_the_walk_leave_one_election_out():
    g = HORIZON["grades"]
    assert g["level"]["log_score"] > g["walk"]["log_score"] and g["level"]["log_score"] > g["const"]["log_score"]
    assert abs(g["level"]["coverage_90"] - 0.90) < abs(g["walk"]["coverage_90"] - 0.90)
    assert len(HORIZON["elections"]) == 9 and HORIZON["months"] == 136
    assert [r["bin"] for r in HORIZON["bins"]] == [f"{a}-{b}" for a, b in next_horizon.BINS]


def test_the_horizon_study_reproduces(root):
    env = dict(os.environ, RECORD_2026="1")
    code = ("import json, sys, warnings; warnings.filterwarnings('ignore'); sys.path.insert(0, sys.argv[1]); "
            "import next_horizon; print('JSON' + json.dumps(next_horizon.build()))")
    out = subprocess.run([sys.executable, "-c", code, str(root / "src")], cwd=root, env=env,
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    got = json.loads(next(ln for ln in out.stdout.splitlines() if ln.startswith("JSON"))[4:])
    assert got == HORIZON


def test_the_page_is_built_from_the_committed_forecast(root):
    payload = build_next.build()
    assert payload == json.loads((root / "output" / "site" / "next.json").read_text(encoding="utf-8"))
    html = build_next.render(payload)
    assert html == (root / "output" / "site" / "next.html").read_text(encoding="utf-8")
    assert "__NX_DATA__" not in html and "__EN_TOKENS__" not in html
    template = (root / "site" / "next.html").read_text(encoding="utf-8")
    assert "מנדטים" in template and "מושבים" not in template        # Hebrew seats are mandates
    assert "Others" not in html
    for p in payload["polls"]:
        assert p["source"] in html                                   # every poll links to its publication
    assert payload["links"]["wikipedia"] in html and 'decision-log.html#s78' in html
    for r in payload["lists"]:
        assert r["he"] and r["he"] != r["name"]                      # every list has its Hebrew name
    assert all(k in payload["next"]["groups"] for k in payload["group_order"])
    # both languages carry every outcome and group label
    for k in payload["outcome_order"] + payload["group_order"]:
        assert template.count(f"{k}:") >= 2, k
