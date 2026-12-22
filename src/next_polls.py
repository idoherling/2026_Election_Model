"""Polls for the next election (the 27th Knesset): the curated file and a
check of it against Wikipedia's table.

    python src/next_polls.py     compare data/next_polls.csv with the table on
                                 en.wikipedia.org/wiki/Next_Israeli_legislative_election

data/next_polls.csv is the model's input: one row per poll and list, with
the seats or, for a list below the threshold, the percentage the pollster
published; `complete` says the seat table sums to 120, so a list missing
from it polled below the threshold; `wikipedia` says whether Wikipedia's
table carries the poll; `source` is the publication. A poll is added by
hand after its numbers are read at the source. The check exits 1 when the
page has a poll the file lacks, or shows different numbers for one it has.

"together" is the joint list of Bennett 2026 and Yesh Atid, which polls
asked about until the list split in early December 2026.
"""
from __future__ import annotations   # the venv is Python 3.9

import re
import sys

import pandas as pd

import record
from normalize import canonical_pollster

WIKI = "https://en.wikipedia.org/wiki/Next_Israeli_legislative_election"
ELECTION = pd.Timestamp("2026-10-27")
MIN_NUMBERS = 4               # a row of the table with this many seats or percentages is a poll
USER_AGENT = "KnessetModel/1.0 (election research; public repository)"
CSV = record.DATA_DIR / "next_polls.csv"
# Wikipedia's column headings -> list ids. An unknown heading raises.
COLUMNS = {"Likud": "likud", "Yashar": "yashar", "Joint List": "joint_list", "Dems": "democrats",
           "Ra'am": "raam", "Bennett 2026": "bennett_2026", "Yisrael Beiteinu": "yisrael_beytenu",
           "Otzma": "otzma", "UTJ": "utj", "Shas": "shas", "RZP": "rzp", "Yesh Atid": "yesh_atid",
           "Reserv.": "zionist_home", "Amcha Yisrael": "amcha_yisrael"}
META = {"Fieldworkdate", "Fieldwork date", "Polling firm", "Publisher", "Samplesize", "Sample size", "Gov."}
JOINT = {"together": ("bennett_2026", "yesh_atid")}


def load() -> list:
    """The polls of the file, oldest first: dicts with date, pollster,
    publisher, n, complete, wikipedia, source, seats {id: seats} and
    pct {id: percentage}. Every number is one the publication states for
    that list; a number worked out from bloc totals is refused."""
    d = pd.read_csv(CSV, dtype=str).fillna("")
    out = []
    for (date, firm), g in d.groupby(["date", "pollster"], sort=True):
        out.append({"date": pd.Timestamp(date), "pollster": canonical_pollster(firm),
                    "publisher": g["publisher"].iloc[0], "n": int(g["sample_size"].iloc[0] or 0) or None,
                    "complete": g["complete"].iloc[0] == "yes", "wikipedia": g["wikipedia"].iloc[0] == "yes",
                    "source": g["source"].iloc[0],
                    "seats": {r.party_id: int(r.seats) for r in g.itertuples() if r.seats},
                    "pct": {r.party_id: float(r.pct) for r in g.itertuples() if r.pct}})
        if g["basis"].str.contains("derived").any():
            raise ValueError(f"{date} {firm}: a per-list number derived from bloc totals is not a poll row")
    for p in out:
        if p["complete"] and sum(p["seats"].values()) != 120:
            raise ValueError(f"{p['date'].date()} {p['pollster']}: marked complete but the seats sum to "
                             f"{sum(p['seats'].values())}")
    return sorted(out, key=lambda p: p["date"])


def fetch() -> str:
    import requests
    r = requests.get(WIKI, headers={"User-Agent": USER_AGENT}, timeout=30)
    r.raise_for_status()
    return r.text


def _grid(table) -> list:
    """The rows of a table as lists of (cell, columns it spans), with a cell that spans rows repeated in each."""
    rows, open_ = [], {}
    for tr in table.xpath(".//tr"):
        row, col, cells = [], 0, iter(tr.xpath("./td|./th"))
        while True:
            if col in open_:
                cell, left = open_[col]
                if left == 1:
                    del open_[col]
                else:
                    open_[col] = (cell, left - 1)
            else:
                cell = next(cells, None)
                if cell is None:
                    break
                down = str(cell.get("rowspan") or 1)
                if down.isdigit() and int(down) > 1:
                    open_[col] = (cell, int(down) - 1)
            wide = str(cell.get("colspan") or 1)
            row.append((cell, int(wide) if wide.isdigit() else 1))
            col += row[-1][1]
        rows.append(row)
    return rows


def _day(text: str, year: int) -> pd.Timestamp:
    """The last day of fieldwork: "8 Dec", "15–16 Dec", "30 Nov – 2 Dec". Without a year in the heading the
    table starts in 2026, so a date before the election belongs to the next year."""
    last = re.split(r"\s*[–—-]\s*", text)[-1]
    day = pd.Timestamp(f"{last} {year}")
    return day + pd.DateOffset(years=1) if day < ELECTION else day


def parse(html: str, skipped: list = None) -> list:
    """The poll rows of Wikipedia's seat table, as load() gives them. A row that looks like a poll and cannot be
    read cell by cell goes to `skipped` as text, or raises when no list is given: it must not vanish."""
    import lxml.html
    doc = lxml.html.fromstring(html)
    for bad in doc.xpath("//style|//sup"):
        bad.drop_tree()
    clean = lambda el: re.sub(r"\s+", " ", el.text_content().replace("\xa0", " ")).strip()
    polls = []
    for t in doc.xpath('//table[contains(@class,"wikitable")]'):
        heads = [clean(th) for th in t.xpath(".//tr[1]/th")]
        if not any(h == "Polling firm" for h in heads):
            continue
        ids = []
        for h in heads:
            if h in META or h.replace(" ", "") in META:
                ids.append(None)
            elif h in COLUMNS:
                ids.append(COLUMNS[h])
            else:
                raise ValueError(f"unknown column {h!r} in Wikipedia's poll table: add it to COLUMNS")
        year = t.xpath("preceding::*[self::h2 or self::h3][1]")
        year = int(clean(year[0])[:4]) if year and clean(year[0])[:4].isdigit() else 2026
        top, *rows = _grid(t)
        for row in rows:
            if not row or row[0][0] is top[0][0]:           # a spacer, or the second line of the header
                continue
            text = [clean(c) for c, _ in row]
            if len(row) != len(heads) or any(w > 1 for _, w in row):
                numbers = sum(bool(re.fullmatch(r"[0-9]{1,2}|\([0-9.]+%\)", v)) for v in text)
                if numbers >= MIN_NUMBERS and not any("election result" in v.lower() for v in text):
                    line = " | ".join(text)
                    if skipped is None:
                        raise ValueError(f"a poll row that cannot be read: {line}")
                    skipped.append(line)
                continue                                    # an event row, the result row, a spacer
            date = _day(text[0], year)
            seats, pct = {}, {}
            for pid, v in zip(ids, text):
                if pid is None:
                    continue
                m = re.fullmatch(r"\(([0-9.]+)%\)", v)
                if m:
                    pct[pid] = float(m.group(1))
                elif v.isdigit():
                    seats[pid] = int(v)
            polls.append({"date": date, "pollster": canonical_pollster(text[1]), "publisher": text[2],
                          "seats": seats, "pct": pct})
    return polls


def check(html: str | None = None) -> int:
    page = parse(fetch() if html is None else html)
    mine = {(p["date"], p["pollster"]): p for p in load()}
    bad = 0
    for p in page:
        key = (p["date"], p["pollster"])
        if key not in mine:
            print(f"ON THE PAGE, NOT IN THE FILE: {p['date'].date()} {p['pollster']} ({p['publisher']}) {p['seats']} {p['pct']}")
            bad += 1
        elif (p["seats"], p["pct"]) != (mine[key]["seats"], mine[key]["pct"]):
            print(f"DIFFERENT NUMBERS: {p['date'].date()} {p['pollster']}: page {p['seats']} {p['pct']}; "
                  f"file {mine[key]['seats']} {mine[key]['pct']}")
            bad += 1
        else:
            print(f"same on the page and in the file: {p['date'].date()} {p['pollster']}")
    on_page = {(p["date"], p["pollster"]) for p in page}
    for key, p in mine.items():
        if key not in on_page:
            print(f"in the file, not on the page: {key[0].date()} {key[1]}  {p['source']}")
        if p["wikipedia"] != (key in on_page):
            print(f"  the file's wikipedia flag for {key[0].date()} {key[1]} is out of date")
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(check())
