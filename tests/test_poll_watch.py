"""poll_watch.py: finding polls, the owner's approval, the log and the feeds. No network, no MCMC."""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import pandas as pd
import pytest

import next_polls
import poll_watch as pw

URL = "https://example.org/poll"


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """A temporary copy of the poll file as it was on 8 December 2026 (so that a poll approved later changes no test)
    and an empty pending file."""
    path = tmp_path / "next_polls.csv"
    head, *rows = next_polls.CSV.read_bytes().splitlines(keepends=True)
    path.write_bytes(head + b"".join(r for r in rows if r[:10] <= b"2026-12-08"))
    monkeypatch.setattr(next_polls, "CSV", path)
    monkeypatch.setattr(pw, "PENDING", tmp_path / "pending.json")
    monkeypatch.setattr(next_polls, "fetch", lambda: pytest.fail("a test must not read the network"))
    return path


def poll(**kw) -> dict:
    """The file's last poll as the page would give it, with changes."""
    p = next_polls.load()[-1]
    return {"date": p["date"], "pollster": p["pollster"], "publisher": p["publisher"],
            "seats": dict(p["seats"]), "pct": dict(p["pct"]), **kw}


def offer(monkeypatch, *polls) -> list:
    monkeypatch.setattr(next_polls, "parse", lambda html, skipped=None: list(polls))
    return pw.check("a saved page")


def test_nothing_new_leaves_nothing_pending(desk, monkeypatch):
    before = desk.read_bytes()
    assert offer(monkeypatch, poll()) == []
    assert desk.read_bytes() == before and json.loads(pw.PENDING.read_text())["pending"] == []


def test_a_new_poll_waits_and_never_enters_by_itself(desk, monkeypatch):
    before = desk.read_bytes()
    got = offer(monkeypatch, poll(), poll(date=pd.Timestamp("2026-12-15")))
    assert [(e["key"], e["kind"], e["complete"]) for e in got] == [("2026-12-15-kantar", "new", True)]
    assert desk.read_bytes() == before


def test_changed_numbers_are_offered_with_the_old_ones(desk, monkeypatch):
    p = poll()
    a, b = sorted(p["seats"], key=p["seats"].get)[-2:]
    p["seats"][a] += 1
    p["seats"][b] -= 1
    e, = offer(monkeypatch, p)
    assert e["kind"] == "changed" and e["was"]["seats"][a] == e["seats"][a] - 1
    n = len(next_polls.load())
    pw.approve(e["key"], URL)
    after = next_polls.load()
    assert len(after) == n and after[-1]["seats"][a] == e["seats"][a]


def test_approve_writes_the_files_own_format(desk, monkeypatch):
    before = desk.read_bytes()
    offer(monkeypatch, poll(date=pd.Timestamp("2026-12-15")))
    pw.approve("2026-12-15-kantar", URL, n=600)
    after = desk.read_bytes()
    assert after.startswith(before) and after.endswith(b"\r\n") and b"\n" not in after.replace(b"\r\n", b"")
    new = after[len(before):].decode().split("\r\n")[:-1]
    assert all(r.startswith("2026-12-15,Kantar,") and r.endswith(f",stated,yes,{URL}") for r in new)
    assert pd.read_csv(desk)["date"].is_monotonic_increasing
    last = next_polls.load()[-1]
    assert last["n"] == 600 and last["complete"] and sum(last["seats"].values()) == 120
    assert json.loads(pw.PENDING.read_text())["pending"] == []


def test_an_earlier_poll_is_sorted_into_place(desk, monkeypatch):
    offer(monkeypatch, poll(date=pd.Timestamp("2026-11-25")))
    pw.approve("2026-11-25-kantar", URL)
    dates = list(dict.fromkeys(pd.read_csv(desk)["date"]))
    assert dates == sorted(dates) and "2026-11-25" in dates


def test_approval_needs_a_key_a_source_and_a_full_table(desk, monkeypatch):
    p = poll(date=pd.Timestamp("2026-12-15"))
    p["seats"][max(p["seats"], key=p["seats"].get)] -= 3
    offer(monkeypatch, p)
    before = desk.read_bytes()
    for key, source in (("2026-12-15-kantar", None), ("2026-12-15-kantar", "a newspaper"), ("no-such", URL), ("2026-12-15-kantar", URL)):
        with pytest.raises(pw.WatchError):
            pw.approve(key, source)
    assert desk.read_bytes() == before
    pw.approve("2026-12-15-kantar", URL, partial=True)
    assert next_polls.load()[-1]["complete"] is False


def test_a_poll_the_model_cannot_read_changes_nothing(desk, monkeypatch):
    p = poll(date=pd.Timestamp("2026-12-15"))
    p["seats"]["no_such_list"] = p["seats"].pop(min(p["seats"], key=p["seats"].get))
    offer(monkeypatch, p)
    before, waiting = desk.read_bytes(), pw.PENDING.read_bytes()
    with pytest.raises(Exception):
        pw.approve("2026-12-15-kantar", URL)
    assert desk.read_bytes() == before and pw.PENDING.read_bytes() == waiting
    assert not desk.with_suffix(".tmp").exists() and next_polls.CSV == desk


def test_a_rejected_poll_returns_only_with_other_numbers(desk, monkeypatch):
    new = poll(date=pd.Timestamp("2026-12-15"))
    offer(monkeypatch, new)
    pw.reject("2026-12-15-kantar")
    assert offer(monkeypatch, new) == []
    a, b = list(new["seats"])[:2]
    new["seats"] = {**new["seats"], a: new["seats"][a] + 1, b: new["seats"][b] - 1}
    assert len(offer(monkeypatch, new)) == 1


def test_two_polls_of_one_firm_and_day_are_left_to_the_owner(desk, monkeypatch, capsys):
    before, a = desk.read_bytes(), poll(date=pd.Timestamp("2026-12-15"))
    b = poll(date=a["date"], publisher="Another channel")
    x, y = sorted(b["seats"], key=b["seats"].get)[-2:]
    b["seats"][x], b["seats"][y] = b["seats"][x] - 1, b["seats"][y] + 1
    assert [e["twins"] for e in offer(monkeypatch, poll(), a, b)] == [2, 2]
    assert "decide by hand" in capsys.readouterr().out
    with pytest.raises(pw.WatchError, match="by hand"):
        pw.approve("2026-12-15-kantar", URL)
    assert desk.read_bytes() == before and len(pw.read_pending()["pending"]) == 2


def test_a_date_in_the_future_is_refused(desk, monkeypatch):
    offer(monkeypatch, poll(), poll(date=pd.Timestamp("2099-01-01")))
    with pytest.raises(pw.WatchError, match="future"):
        pw.approve("2099-01-01-kantar", URL)


def test_a_row_it_cannot_read_fails_the_check_and_loses_nothing(desk, monkeypatch):
    def parse(html, skipped):
        skipped.append("12 Dec | Midgam | 30 | 25")
        return [poll(), poll(date=pd.Timestamp("2026-12-15"))]
    monkeypatch.setattr(next_polls, "parse", parse)
    with pytest.raises(pw.WatchError, match="could not be read(.|\n)*12 Dec . Midgam"):
        pw.check("a saved page")
    assert [e["key"] for e in pw.read_pending()["pending"]] == ["2026-12-15-kantar"]


def test_an_unknown_firm_is_a_plain_message(desk, monkeypatch):
    def parse(html, skipped):
        raise ValueError("unknown pollster 'New Firm'")
    monkeypatch.setattr(next_polls, "parse", parse)
    with pytest.raises(pw.WatchError, match="New Firm.*Nothing was written"):
        pw.check("a saved page")


def test_an_empty_page_is_an_error_not_a_clean_bill(desk, monkeypatch):
    with pytest.raises(pw.WatchError):
        offer(monkeypatch)
    assert not pw.PENDING.exists()


# ---- the log
def _state(likud=30, mean=30.0, p=0.5, p61=0.4, pct=25.0):
    row = {"central": likud, "median": likud, "mean": mean, "p": p}
    return {"now": {"likud": {**row, "pct": pct}}, "next": {"likud": row},
            "groups": {g: {"p61": p61, "median": 60} for g in pw.GROUPS}}


def test_noise_is_the_widest_gap_between_runs():
    got = pw.noise_of([_state(), _state(mean=30.2, p=0.51), _state(mean=29.9, p61=0.42)])
    assert got == {"pct": 0.0, "mean": 0.3, "p": 0.01, "p61": 0.02}


def test_only_changes_beyond_the_noise_are_reported():
    noise = {"pct": 0.1, "mean": 0.3, "p": 0.01, "p61": 0.02}
    # a central count can flip on a hair: with the mean inside the noise it is not a change
    quiet = pw.changes(_state(), _state(likud=31, mean=30.2, p=0.505, p61=0.41, pct=25.05), noise)
    assert not any(quiet.values())
    loud = pw.changes(_state(), _state(likud=32, mean=32.0, p=0.7, p61=0.5, pct=27.0), noise)
    assert loud["now_seats"] == [{"id": "likud", "from": 30, "to": 32}] and len(loud["groups"]) == len(pw.GROUPS)
    assert not any(v for k, v in pw.changes(_state(), _state(likud=32, mean=32.0), noise, skip=("likud",)).items())


needs_log = pytest.mark.skipif(not pw.LOG.exists(), reason="poll_log.json has not been made")


@needs_log
def test_the_log_covers_every_poll_of_the_file():
    doc = json.loads(pw.LOG.read_text(encoding="utf-8"))
    polls = next_polls.load()
    assert [e["key"] for e in doc["entries"]] == [pw.key_of(p) for p in polls], "run python src/poll_watch.py --log"
    assert all(e["seats"] == pw._numbers(p)["seats"] for e, p in zip(doc["entries"], polls))
    assert doc["noise"]["runs"] >= 3 and all(doc["noise"][q] > 0 for q in pw.QUANTITIES)


@needs_log
def test_the_last_entry_is_the_published_forecast():
    last = json.loads(pw.LOG.read_text(encoding="utf-8"))["entries"][-1]
    assert last["state"] == pw.published(next_polls.load()), "run python src/poll_watch.py --log"


def test_a_forecast_on_other_polls_is_refused():
    with pytest.raises(pw.WatchError):
        pw.published(next_polls.load()[:-1])


@needs_log
def test_the_words_follow_the_changes():
    doc, N = json.loads(pw.LOG.read_text(encoding="utf-8")), pw.names()
    for e in doc["entries"]:
        assert e["words"] == {"en": pw.sentences(e, N, False), "he": pw.sentences(e, N, True)}
    assert [p["key"] for p in pw.public(doc)] == [e["key"] for e in reversed(doc["entries"])]


@needs_log
@pytest.mark.parametrize("lang", ["en", "he"])
def test_the_feeds_are_valid_and_current(lang):
    text = pw.FEEDS[lang].read_text(encoding="utf-8")
    assert text == pw.feed(lang), "run python src/poll_watch.py --feed"
    ch = ET.fromstring(text.encode("utf-8")).find("channel")
    items = ch.findall("item")
    assert len(items) == len(next_polls.load()) and ch.findtext("language") == lang
    guids = [i.findtext("guid") for i in items]
    assert len(set(guids)) == len(guids) and all(g.startswith("knesset-model:next:poll:2026-") for g in guids)
    when = [parsedate_to_datetime(i.findtext("pubDate")) for i in items]
    assert when == sorted(when, reverse=True)
    for i in items:
        assert i.findtext("link").startswith(pw.SITE_URL + "next.html") and i.findtext("description")
    assert "מושבים" not in text and "מחנה השינוי" not in text
