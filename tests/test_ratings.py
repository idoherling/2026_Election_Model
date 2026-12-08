"""Pollster ratings after the 2026 vote (src/site_ledger.build_ratings,
dossier s.77): 2026 is graded on the certified result, a cycle counts only
when the firm's last poll came within 30 days of the vote, and the numbers
the polling-industry section states are the ones the data gives."""
import numpy as np
import pandas as pd
import pytest

import record
import site_ledger as sl

FINAL_FIRMS = ["Direct Polls", "Filber", "Kantar", "Lazar", "Maagar Mochot", "Midgam", "Midgam Project", "Tatika"]
PANEL_FIRMS = [f for f in FINAL_FIRMS if f not in ("Direct Polls", "Filber")]


@pytest.fixture(scope="module")
def ratings():
    return {f["f"]: f for f in sl.build_ratings({})["firms"]}


@pytest.fixture(scope="module")
def final_misses():
    """Each final-window firm's last poll minus the certified result, by list."""
    polls = pd.read_csv(sl.PROCESSED_DIR / "polls.csv", parse_dates=["fieldwork_end"])
    res = pd.read_csv(record.RECORD_2026_DIR / "results.csv")
    won = dict(zip(res["party_id"], res["seats"]))
    eday = pd.Timestamp(sl.ELECTION_DAY["2026"])
    p = polls[(polls["cycle"].astype(str) == "2026") & (polls["fieldwork_end"] < eday)
              & polls["pollster"].isin(FINAL_FIRMS)]
    last = p[p["fieldwork_end"] == p.groupby("pollster")["fieldwork_end"].transform("max")]
    piv = last.pivot_table(index="pollster", columns="party_id", values="seats", aggfunc="mean")
    keep = [c for c in piv.columns if c in won]
    return piv[keep].fillna(0) - pd.Series(won)[keep]


def test_2026_is_graded_on_the_certified_result(ratings):
    assert sorted(f for f, r in ratings.items() if "2026" in r["cycles"]) == FINAL_FIRMS
    dp = ratings["Direct Polls"]
    assert dp["cycles"]["2026"] == {"final_mae": 1.08, "month_mae": 1.17, "lean": 8.0, "nb_miss": 6.0, "final_gap": 5}
    assert (dp["n_cycles"], dp["final26"], dp["nb_miss26"], dp["lean26"]) == (6, 1.08, 6.0, 8.0)
    assert ratings["Filber"]["nb_miss26"] == 9.0 and ratings["Filber"]["n_cycles"] == 1
    assert ratings["TrendZone"]["n_cycles"] == 0          # last pre-election poll months before the vote


def test_a_cycle_counts_only_with_a_poll_in_the_last_thirty_days(ratings):
    gaps = [c["final_gap"] for r in ratings.values() for c in r["cycles"].values()]
    assert gaps and max(gaps) <= sl.FINAL_MAX_GAP == 30
    assert all(c["nb_miss"] is None or np.isfinite(c["nb_miss"])
               for r in ratings.values() for c in r["cycles"].values())


def test_the_middle_of_the_field_had_the_bloc_and_missed_likud(ratings, final_misses):
    """The claims of the polling-industry section (site/template.html)."""
    miss = {f: ratings[f]["nb_miss26"] for f in FINAL_FIRMS}
    lean = {f: ratings[f]["lean26"] for f in FINAL_FIRMS}
    assert np.mean(list(miss.values())) == -0.25                         # "a quarter of a seat"
    assert (miss["Direct Polls"], miss["Filber"]) == (6.0, 9.0)
    assert sorted(miss[f] for f in PANEL_FIRMS) == [-5.0, -3.0, -3.0, -3.0, -2.0, -1.0]   # "1 to 5 the other way"
    slope = np.polyfit([lean[f] for f in FINAL_FIRMS], [miss[f] for f in FINAL_FIRMS], 1)[0]
    assert 0.7 < slope < 0.85                                            # "about three quarters of it"
    m = final_misses
    assert m.loc[PANEL_FIRMS, "likud"].mean() == -7.5 and m.loc["Direct Polls", "likud"] == -1
    arab = m["joint_list"] + m["raam"]
    assert arab.min() == -5 and arab.max() == -3                         # "3 to 5 seats too low"
    assert m["shas"].min() == 1 and m["shas"].max() == 3                 # "1 to 3 too high"


def test_the_site_text_states_those_numbers():
    tpl = (sl.CEC_DATA.parent / "site" / "template.html").read_text(encoding="utf-8")
    for phrase in ("Direct Polls by +6 seats and Filber by +9", "by a quarter of a seat",
                   "had it 7.5 seats too low", "Arab lists 3 to 5 seats too low and Shas 1 to 3 too high",
                   "decision-log.html#s77"):
        assert phrase in tpl, phrase
