"""New polls for the next election: find them, wait for the owner's approval,
record what each one changed, and publish a feed.

    python src/poll_watch.py --check                      read Wikipedia's table; new or changed polls -> the pending file
    python src/poll_watch.py --check --html FILE          the same on a saved copy of the page
    python src/poll_watch.py --pending                    what waits for approval
    python src/poll_watch.py --approve KEY --source URL [--n 512] [--partial]
                                                          move one pending poll into data/next_polls.csv
    python src/poll_watch.py --reject KEY                 drop it; it comes back only with different numbers
    python src/poll_watch.py --log                        rerun the model poll by poll -> data/processed/next/poll_log.json
    python src/poll_watch.py --feed                       -> output/site/feed.xml and feed-he.xml

Nothing reaches the model or the site by itself. --check writes only
data/next_polls_pending.json. A poll enters data/next_polls.csv, the model's
input, through --approve, with the publication the owner read the numbers in.

The log. For the first k polls (k = 1, 2, ...) the whole next-election model
runs as of the day of poll k, and the entry holds the difference from the run
before it. Three things to know about it:
  * it is today's model on the polls of each day, not a record of what the
    site said that day (the forecast was first published on 13 December 2026);
  * a list event (EVENTS in next_model.py) counts only from its own date, and
    the entry of the first poll after it says that the step includes it;
  * two runs on the same polls differ, because both the fit and the projection
    are random. The model is run REPLICATES more times on all the polls with
    other seeds, and a change is reported only when it is larger than the
    largest difference between any two of those runs, on any list.
The last entry is the published forecast (data/processed/next/forecast.json),
not a run of its own: whole seats can flip by one between two runs, and the
log must not contradict the page. So run src/next_model.py first. An earlier
entry is kept while its polls and the model's code and inputs stay the same
(_model_key): a new poll costs the replicates only.
"""
from __future__ import annotations   # the venv is Python 3.9

import argparse
import ast
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

import next_polls
import record

ROOT = Path(__file__).resolve().parent.parent
PENDING = record.DATA_DIR / "next_polls_pending.json"
LOG = record.PROCESSED_DIR / "next" / "poll_log.json"
OUT_DIR = ROOT / "output" / "site"
FEEDS = {"en": OUT_DIR / "feed.xml", "he": OUT_DIR / "feed-he.xml"}
SITE_URL = "https://idoherling.github.io/2026_Election_Model/"
HEADER = ["date", "pollster", "publisher", "sample_size", "complete", "party_id", "seats", "pct", "basis",
          "wikipedia", "source"]
REPLICATES = 3
FORECAST = record.PROCESSED_DIR / "next" / "forecast.json"
MODEL_FILES = ("next_model.py", "next_horizon.py", "validate_bayes.py", "bayes_model.py", "error_decomposition.py")   # and the next_*.py that next_model imports
GROUPS = ("bloc_2026", "change_2026", "coalition_raam")      # the coalitions the log follows
QUANTITIES = ("pct", "mean", "p", "p61")                     # vote today, mean seats, chance of seats, chance of 61


class WatchError(Exception):
    pass


# ------------------------------------------------------------- finding polls
def key_of(p: dict) -> str:
    return f"{pd.Timestamp(p['date']).date()}-" + re.sub(r"[^a-z0-9]+", "-", p["pollster"].lower()).strip("-")


def _numbers(p: dict) -> dict:
    return {"seats": {k: int(v) for k, v in p["seats"].items()}, "pct": {k: float(v) for k, v in p["pct"].items()}}


def read_pending() -> dict:
    if PENDING.exists():
        return json.loads(PENDING.read_text(encoding="utf-8"))
    return {"checked": None, "page": next_polls.WIKI, "pending": [], "rejected": []}


def write_pending(d: dict) -> None:
    PENDING.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def fetch(tries: int = 3, pause: float = 4.0) -> str:
    """The page through next_polls.fetch; a connection that times out is tried again."""
    import requests
    for k in range(tries):
        try:
            return next_polls.fetch()
        except (requests.ConnectionError, requests.Timeout):
            if k == tries - 1:
                raise
            time.sleep(pause * (k + 1))
    raise AssertionError("unreachable")


def compare(page: list, mine: list, rejected: list, today: str) -> list:
    """The polls of the page that the file lacks or holds with other numbers,
    oldest first, without those rejected with these same numbers."""
    have, on_page = {key_of(p): p for p in mine}, Counter(key_of(p) for p in page)
    no = {(r["key"], json.dumps(r["numbers"], sort_keys=True)) for r in rejected}
    out = []
    for p in page:
        k, num = key_of(p), _numbers(p)
        was = _numbers(have[k]) if k in have else None
        if was == num or (k, json.dumps(num, sort_keys=True)) in no:
            continue
        out.append({"key": k, "kind": "new" if was is None else "changed", "found": today,
                    "date": str(pd.Timestamp(p["date"]).date()), "pollster": p["pollster"], "publisher": p["publisher"],
                    "total": sum(num["seats"].values()), "complete": sum(num["seats"].values()) == 120, **num,
                    **({"was": was} if was else {}), **({"twins": on_page[k]} if on_page[k] > 1 else {})})
    return sorted(out, key=lambda x: (x["date"], x["key"]))


def describe(e: dict) -> str:
    seats = ", ".join(f"{k} {v}" for k, v in sorted(e["seats"].items(), key=lambda x: -x[1]))
    pct = ", ".join(f"{k} {v}%" for k, v in sorted(e["pct"].items(), key=lambda x: -x[1]))
    lines = [f"{e['key']}  ({e['kind']})  {e['pollster']} for {e['publisher']}, {e['date']}",
             f"    seats: {seats}  (sum {e['total']}{'' if e['complete'] else ', not a full table'})"]
    if pct:
        lines.append(f"    below the threshold: {pct}")
    if e.get("twins"):
        lines.append(f"    the page has {e['twins']} polls by this firm on this day, and the file can hold one: decide by hand")
    if e.get("was"):
        lines.append(f"    the file has: {e['was']['seats']} {e['was']['pct']}")
    return "\n".join(lines)


def check(html: str = None) -> list:
    """Compare the page with the file and store what is missing. Returns the pending polls."""
    lost = []
    try:
        page = next_polls.parse(fetch() if html is None else html, lost)
    except ValueError as e:                                 # an unknown column, firm or date
        raise WatchError(f"the page's poll table has something new: {e}. Nothing was written.")
    if not page and not lost:
        raise WatchError("no poll table found on the page: its layout may have changed. Nothing was written.")
    d, today = read_pending(), str(date.today())
    old = {e["key"]: e for e in d["pending"]}
    found = compare(page, next_polls.load(), d["rejected"], today)
    for e in found:                                         # keep the day a poll was first seen
        if e["key"] in old and _numbers(old[e["key"]]) == _numbers(e):
            e["found"] = old[e["key"]]["found"]
    write_pending({**d, "checked": today, "page": next_polls.WIKI, "pending": found})
    newest = max((p["date"] for p in page), default=pd.NaT)
    print(f"read {len(page)} polls from {next_polls.WIKI} (the newest is of {str(newest)[:10]}); {len(found)} to approve")
    for e in found:
        print("\n" + describe(e))
    if found:
        print("\nRead each poll at its publication, then:\n  python src/poll_watch.py --approve KEY --source URL [--n SAMPLE]"
              "\n  python src/poll_watch.py --reject KEY")
    if lost:                                                # the polls above are stored; this must still be seen
        raise WatchError(f"{len(lost)} row(s) of the page could not be read; look at them there:\n  " + "\n  ".join(lost))
    return found


# ------------------------------------------------------------ the owner's step
def _take(key: str) -> tuple:
    d = read_pending()
    hit = [e for e in d["pending"] if e["key"] == key]
    if not hit:
        raise WatchError(f"{key} is not pending. Pending: {', '.join(e['key'] for e in d['pending']) or 'nothing'}")
    d["pending"] = [e for e in d["pending"] if e["key"] != key]
    return d, hit[0]


def rows_of(e: dict, source: str, n: int = None, complete: bool = True) -> list:
    """The poll as rows of data/next_polls.csv: seats from the most down, then percentages."""
    head = [e["date"], e["pollster"], e["publisher"], str(n or ""), "yes" if complete else "no"]
    tail = ["stated", "yes", source]
    by = lambda d: sorted(d.items(), key=lambda x: -x[1])
    return ([head + [k, str(v), ""] + tail for k, v in by(e["seats"])]
            + [head + [k, "", f"{v:g}"] + tail for k, v in by(e["pct"])])


def approve(key: str, source: str, n: int = None, partial: bool = False) -> None:
    """Move one pending poll into the model's input. The file is replaced only
    after next_polls.load() has accepted the new version."""
    if not re.match(r"https?://\S+$", source or ""):
        raise WatchError("--approve needs --source URL: the publication you read the numbers in")
    d, e = _take(key)
    if e.get("twins"):
        raise WatchError(f"{key}: the page has {e['twins']} polls by this firm on this day and the file can hold one; edit the file by hand")
    if pd.Timestamp(e["date"]) > pd.Timestamp.today():
        raise WatchError(f"{key}: the date is in the future; check it on the page")
    if not e["complete"] and not partial:
        raise WatchError(f"{key}: the seats sum to {e['total']}, not 120. Check the publication; "
                         "if it really gives a partial table, add --partial")
    from site_shell import NEXT_NAME
    unknown = (set(e["seats"]) | set(e["pct"])) - set(NEXT_NAME)
    if unknown:
        raise WatchError(f"{key}: the model has no list called {sorted(unknown)}; add it to the model first")
    path = next_polls.CSV
    with path.open(encoding="utf-8", newline="") as f:
        header, *rows = list(csv.reader(f))
    if header != HEADER:
        raise WatchError(f"unexpected columns in {path.name}: {header}")
    same = [r for r in rows if r[0] == e["date"] and key_of({"date": r[0], "pollster": r[1]}) == key]
    if same and e["kind"] == "new":
        raise WatchError(f"{key} is already in {path.name}")
    n = n or (int(same[0][3]) if same and same[0][3] else None)
    rows = [r for r in rows if r not in same] + rows_of(e, source, n, e["complete"])
    rows.sort(key=lambda r: (r[0], r[1]))                   # stable: a poll's own rows keep their order
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows([header] + rows)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(buf.getvalue().encode("utf-8"))
    try:
        next_polls.CSV = tmp
        got = {key_of(p): p for p in next_polls.load()}     # raises on an unknown pollster or a bad sum
        if _numbers(got[key]) != _numbers(e):
            raise WatchError(f"{key}: the written rows do not read back as the pending numbers")
    except Exception:
        tmp.unlink()
        raise
    finally:
        next_polls.CSV = path
    tmp.replace(path)
    write_pending(d)
    print(f"{key} is in {path.relative_to(ROOT) if ROOT in path.parents else path}. Next: run the model "
          "(src/next_model.py), then --log, --feed and the page builders.")


def reject(key: str) -> None:
    d, e = _take(key)
    d["rejected"].append({"key": key, "numbers": _numbers(e), "on": str(date.today())})
    write_pending(d)
    print(f"{key} rejected; it will be offered again only if its numbers change")


# ------------------------------------------------------- what each poll changed
def _model_sources() -> dict:
    """{file name: source} of MODEL_FILES and of the next_* modules next_model.py imports."""
    read = lambda name: (ROOT / "src" / name).read_text(encoding="utf-8")
    out = {name: read(name) for name in MODEL_FILES}
    for node in ast.walk(ast.parse(out["next_model.py"])):
        mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
        for m in mods:
            if m and m.startswith("next_") and m != "next_polls":        # the polls have a hash of their own
                out.setdefault(m + ".py", read(m + ".py"))
    return out


def _model_key() -> str:
    """Changes when the model's code or inputs do; comments and docstrings do not count."""
    h, sources = hashlib.sha256(), _model_sources()
    for name in sorted(sources):
        tree = ast.parse(sources[name])
        for node in ast.walk(tree):
            body = getattr(node, "body", None)
            if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str)):
                node.body = body[1:]
        h.update(ast.dump(tree).encode())
    for p in sorted((record.PROCESSED_DIR / "next").glob("*.json")):
        # an input is a file the sources name; the forecast is the model's output
        if p.name not in (FORECAST.name, LOG.name) and any(p.name in src for src in sources.values()):
            h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()[:16]


def _poll_key(polls: list) -> str:
    plain = [[str(pd.Timestamp(p["date"]).date()), p["pollster"], p["n"], p["complete"], _numbers(p)] for p in polls]
    return hashlib.sha256(json.dumps(plain, sort_keys=True).encode()).hexdigest()[:16]


def state_of(out: dict) -> dict:
    """The part of a forecast the log compares."""
    pct = {r["id"]: r["now_pct"] for r in out["state"]}
    pick = lambda r: {"central": r["central"], "median": r["median"], "mean": r["mean"], "p": r["p_seats"]}
    return {"now": {r["id"]: {**pick(r), "pct": pct[r["id"]]} for r in out["now"]["lists"]},
            "next": {r["id"]: pick(r) for r in out["next"]["lists"]},
            "groups": {g: {"p61": out["next"]["groups"][g]["p61"], "median": out["next"]["groups"][g]["median"]}
                       for g in GROUPS}}


def _values(s: dict) -> dict:
    """{quantity: {where: value}} of a state."""
    out = {"pct": {f"now.{i}": v["pct"] for i, v in s["now"].items()}}
    for q in ("mean", "p"):
        out[q] = {f"{w}.{i}": v[q] for w in ("now", "next") for i, v in s[w].items()}
    out["p61"] = {g: v["p61"] for g, v in s["groups"].items()}
    return out


def published(polls: list) -> dict:
    """The state of the published forecast, which must rest on exactly these polls."""
    out = json.loads(FORECAST.read_text(encoding="utf-8"))
    had = [(p["date"], p["pollster"], _numbers(p)) for p in out["polls"]]
    if had != [(str(p["date"].date()), p["pollster"], _numbers(p)) for p in polls]:
        raise WatchError("the published forecast does not rest on the polls of the file: run src/next_model.py first")
    return state_of(out)


def noise_of(states: list) -> dict:
    """The largest difference between any two runs on the same polls, by quantity."""
    V = [_values(s) for s in states]
    return {q: round(max(abs(a[q][k] - b[q][k]) for i, a in enumerate(V) for b in V[i + 1:] for k in a[q]), 4)
            for q in QUANTITIES}


def changes(before: dict, after: dict, noise: dict, skip=()) -> dict:
    """What moved by more than the noise. A central seat count has no noise of its own (it is a whole
    number), so its change is listed when the list's mean seats moved by more than the noise."""
    out = {"pct": [], "now_seats": [], "next_seats": [], "p": [], "groups": []}
    for i, a in after["now"].items():
        b = before["now"][i]
        if i in skip:
            continue
        if abs(a["pct"] - b["pct"]) > noise["pct"]:
            out["pct"].append({"id": i, "from": b["pct"], "to": a["pct"]})
        for w in ("now", "next"):
            x, y = before[w][i], after[w][i]
            if x["central"] != y["central"] and abs(y["mean"] - x["mean"]) > noise["mean"]:
                out[f"{w}_seats"].append({"id": i, "from": x["central"], "to": y["central"]})
        x, y = before["next"][i]["p"], after["next"][i]["p"]
        if abs(y - x) > noise["p"]:
            out["p"].append({"id": i, "from": x, "to": y})
    for g, a in after["groups"].items():
        if abs(a["p61"] - before["groups"][g]["p61"]) > noise["p61"]:
            out["groups"].append({"id": g, "from": before["groups"][g]["p61"], "to": a["p61"]})
    size = lambda r: -abs(r["to"] - r["from"])
    return {k: sorted(v, key=size) for k, v in out.items()}


def _entry(p: dict, state: dict, h: str, events: list) -> dict:
    return {"key": key_of(p), "date": str(p["date"].date()), "pollster": p["pollster"], "publisher": p["publisher"],
            "n": p["n"], "complete": p["complete"], "source": p["source"], **_numbers(p), "hash": h,
            "events": events, "state": state}


def log(verbose: bool = True) -> dict:
    """Rerun the model poll by poll. About a minute a run at four cores."""
    if not record.NEXT:                                     # the switch is read when record.py is imported
        env = dict(os.environ, RECORD_2026="1", MODEL_CONFIG="next")
        done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--log"], env=env)
        if done.returncode:
            raise WatchError("the model run failed: see its output above")
        return json.loads(LOG.read_text(encoding="utf-8"))
    import bayes_model as bm
    import next_model as nm
    polls, mk = next_polls.load(), _model_key()
    old = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    have = {e["hash"]: e for e in old.get("entries", [])}
    all_events, seed = nm.EVENTS, bm.SEED

    def run(k: int, add: int = 0) -> dict:
        day, t = polls[k - 1]["date"], time.time()
        try:                                                # an event after that day has not happened yet
            nm.EVENTS, bm.SEED = [e for e in all_events if pd.Timestamp(e["date"]) <= day], seed + add
            s = state_of(nm.build(polls[:k], today=day)[0])
        finally:
            nm.EVENTS, bm.SEED = all_events, seed
        if verbose:
            print(f"  polls 1-{k}, as of {day.date()}, seed +{add}: {time.time() - t:.0f} s", flush=True)
        return s

    entries, last = [], pd.Timestamp("2026-10-27")
    for k, p in enumerate(polls, start=1):
        h = f"{_poll_key(polls[:k])}-{mk}"
        ev = [{"date": e["date"], "en": e["en"], "he": e["he"], "lists": list(e["lists"])}
              for e in all_events if last < pd.Timestamp(e["date"]) <= p["date"]]
        state = published(polls) if k == len(polls) else have[h]["state"] if h in have else run(k)
        entries.append(_entry(p, state, h, ev))
        last = p["date"]
    final = entries[-1]
    if old.get("noise", {}).get("hash") == final["hash"]:
        noise = old["noise"]
    else:
        reps = [run(len(polls), 1000 * (j + 1)) for j in range(REPLICATES)]
        if noise_of([final["state"], reps[0]])["pct"] > 1:
            raise WatchError("the published forecast is not what this model gives: run src/next_model.py first")
        noise = {"hash": final["hash"], "runs": REPLICATES + 1, **noise_of([final["state"]] + reps)}
    split = {i for e in all_events for i in e["lists"] if i in nm.SPLIT_SEATS}
    for k, e in enumerate(entries):
        if k == 0:
            # the first poll is compared with the vote itself: seats only, nothing about chances
            won = {r: nm.result_2026()[1][r] for r in nm.LISTS}
            e["changes"] = {"now_seats": sorted(
                ({"id": i, "from": won[i], "to": v["central"]} for i, v in e["state"]["now"].items()
                 if v["central"] != won[i] and i not in split), key=lambda r: -abs(r["to"] - r["from"])),
                "pct": [], "next_seats": [], "p": [], "groups": []}
            e["against"] = "result"
        else:
            # until Together split, its two halves were not lists anyone could vote for
            before_split = any(pd.Timestamp(v["date"]) > pd.Timestamp(e["date"]) for v in all_events)
            e["changes"] = changes(entries[k - 1]["state"], e["state"], noise, split if before_split or e["events"] else ())
            e["against"] = entries[k - 1]["key"]
    N = names()
    for e in entries:
        e["words"] = {"en": sentences(e, N, False), "he": sentences(e, N, True)}
    out = {"version": 1, "model_key": mk, "generated": str(date.today()), "noise": noise, "entries": entries}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if verbose:
        print(f"noise between {noise['runs']} runs on the same polls: " + ", ".join(f"{q} {noise[q]}" for q in QUANTITIES))
        for e in entries:
            print(f"{e['key']} against {e['against']}: " + "; ".join(
                f"{k} " + ", ".join(f"{r['id']} {r['from']}->{r['to']}" for r in v) for k, v in e["changes"].items() if v)
                or "nothing beyond the noise")
    return out


# ------------------------------------------------------------------- the feeds
MONTH_HE = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
GROUP_NAME = {"bloc_2026": ("Netanyahu's 2026 bloc", "גוש נתניהו במתכונת 2026"),
              "change_2026": ("the 2026 change bloc", "גוש השינוי במתכונת 2026"),
              "coalition_raam": ("the government's parties and Ra'am", "מפלגות הממשלה עם רע״ם")}
FEED_TEXT = {
    "en": ("The Knesset Model: polls for the next election",
           "One item for each poll of the election to the 27th Knesset: its seats, and what it changed in the forecast."),
    "he": ("מודל הכנסת: סקרים לבחירות הבאות", "כל סקר לקראת הבחירות לכנסת ה־27: המנדטים, ומה הוא שינה בתחזית."),
}


def names() -> dict:
    """{list id: (English, Hebrew)} and the Hebrew names of firms and outlets."""
    import election_night as en
    import site_shell
    E = site_shell.elections()["lists"]
    src = en.SITE_TEMPLATE.read_text(encoding="utf-8")
    return {"lists": {l["id"]: (l["en"], l["he"]) for l in E.values()},
            "he": {**en._js_object(src, "HE_FIRM"), **en._js_object(src, "HE_PUB")}}


def day_text(s: str, he: bool, year: bool = True) -> str:
    d = pd.Timestamp(s)
    return (f"{d.day} ב{MONTH_HE[d.month - 1]}" if he else f"{d.day} {d.strftime('%B')}") + (f" {d.year}" if year else "")


def sentences(e: dict, N: dict, he: bool) -> list:
    """What the poll changed, in words: the log keeps them, for the page and the feeds."""
    c, nm = e["changes"], lambda i: N["lists"][i][he]
    pc = lambda p: "<1%" if 0 < p < 0.005 else ">99%" if 0.995 <= p < 1 else f"{int(100 * p + 0.5 + 1e-9)}%"     # halves up, as the page rounds
    out = []
    if c["now_seats"]:
        moves = ", ".join(f"{nm(r['id'])} {r['to']} " + (f"(במקום {r['from']})" if he else f"(was {r['from']})") for r in c["now_seats"])
        since = e["against"] == "result"
        out.append((("לעומת תוצאות הבחירות, " if since else "") + f"אם הבחירות היו נערכות באותו יום: {moves}." if he else
                    ("Against the October result, " if since else "") + f"{'if' if since else 'If'} the vote were held that day: {moves}."))
    if c["groups"]:
        for r in c["groups"]:
            g = GROUP_NAME[r["id"]][he]
            out.append(f"הסיכוי של {g} להגיע ל־61 בבחירות הבאות: {pc(r['to'])} (היה {pc(r['from'])})." if he else
                       f"The chance of 61 seats for {g} at the next election: {pc(r['to'])} (was {pc(r['from'])}).")
    if c["p"]:
        moves = ", ".join(f"{nm(r['id'])} {pc(r['to'])} " + (f"(היה {pc(r['from'])})" if he else f"(was {pc(r['from'])})") for r in c["p"])
        out.append(f"הסיכוי לעבור את אחוז החסימה בבחירות הבאות: {moves}." if he else f"The chance of winning seats at the next election: {moves}.")
    if not out:
        out.append("שום מספר בתחזית לא השתנה מעבר לרעש של הסימולציות." if he else "No number in the forecast moved by more than the noise of the simulations.")
    for v in e["events"]:
        day = day_text(v["date"], he, False)
        out.append(f"השינוי כולל גם את מה שקרה ב־{day}. {v['he']}." if he else f"The change includes what happened on {day}. {v['en']}.")
    return out


def feed(lang: str, doc: dict = None) -> str:
    doc, N, he = doc or json.loads(LOG.read_text(encoding="utf-8")), names(), lang == "he"
    title, about = FEED_TEXT[lang]
    page = SITE_URL + "next.html" + ("?lang=he" if he else "") + "#polls"
    stamp = lambda s: format_datetime(datetime.fromisoformat(s).replace(hour=12, tzinfo=timezone.utc))
    items = []
    for e in reversed(doc["entries"]):
        t = lambda s: N["he"].get(s, s) if he else s
        seats = sorted(e["seats"].items(), key=lambda x: -x[1])
        table = ", ".join(f"{N['lists'][i][he]} {v}" for i, v in seats if v)
        low = ", ".join(f"{N['lists'][i][he]} {v:g}%" for i, v in sorted(e["pct"].items(), key=lambda x: -x[1]))
        who = t(e["pollster"]) + (f", {t(e['publisher'])}" if e["publisher"] else "")
        top = ", ".join(f"{N['lists'][i][he]} {v}" for i, v in seats[:3])
        body = [("מנדטים: " if he else "Seats: ") + table + "."]
        if not e["complete"]:
            body.append("הפרסום לא כולל את כל הרשימות." if he else "The publication does not give every list.")
        if low:
            body.append(("מתחת לאחוז החסימה: " if he else "Below the threshold: ") + low + ".")
        body += e["words"][lang]
        items.append(
            "<item>\n"
            f"<title>{escape(who)}, {day_text(e['date'], he)}: {escape(top)}</title>\n"
            f"<link>{escape(page)}</link>\n"
            f'<guid isPermaLink="false">knesset-model:next:poll:{e["key"]}</guid>\n'
            f"<pubDate>{stamp(e['date'])}</pubDate>\n"
            f"<description>{escape(' '.join(body))}</description>\n"
            "</item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
            f"<title>{escape(title)}</title>\n<link>{escape(page)}</link>\n<description>{escape(about)}</description>\n"
            f"<language>{lang}</language>\n<lastBuildDate>{stamp(doc['generated'])}</lastBuildDate>\n"
            f'<atom:link href="{escape(SITE_URL + FEEDS[lang].name)}" rel="self" type="application/rss+xml"/>\n'
            + "\n".join(items) + "\n</channel>\n</rss>\n")


def public(doc: dict = None) -> list:
    """The part of the log a page shows, newest first: [{key, date, firm: {en, he}, en: [...], he: [...]}]."""
    doc, he = doc or json.loads(LOG.read_text(encoding="utf-8")), names()["he"]
    return [{"key": e["key"], "date": e["date"], "firm": {"en": e["pollster"], "he": he.get(e["pollster"], e["pollster"])},
             **e["words"]} for e in reversed(doc["entries"])]


def write_feeds() -> None:
    for lang, path in FEEDS.items():
        path.write_text(feed(lang), encoding="utf-8")
    print("wrote " + ", ".join(str(p.relative_to(ROOT)) for p in FEEDS.values()))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    do = ap.add_mutually_exclusive_group(required=True)
    do.add_argument("--check", action="store_true", help="look for new polls; they wait for approval")
    do.add_argument("--pending", action="store_true", help="show what waits for approval")
    do.add_argument("--approve", metavar="KEY", help="move one pending poll into the model's input")
    do.add_argument("--reject", metavar="KEY", help="drop one pending poll")
    do.add_argument("--log", action="store_true", help="rerun the model poll by poll")
    do.add_argument("--feed", action="store_true", help="write the RSS feeds from the log")
    ap.add_argument("--source", help="with --approve: the publication the numbers were read in")
    ap.add_argument("--n", type=int, help="with --approve: the sample size")
    ap.add_argument("--partial", action="store_true", help="with --approve: the publication gives a partial seat table")
    ap.add_argument("--html", type=Path, help="with --check: a saved copy of the page")
    a = ap.parse_args(argv)
    try:
        if a.check:
            check(a.html.read_text(encoding="utf-8") if a.html else None)
        elif a.pending:
            d = read_pending()
            print(f"last checked {d['checked']}; {len(d['pending'])} to approve" + "".join("\n\n" + describe(e) for e in d["pending"]))
        elif a.approve:
            approve(a.approve, a.source, a.n, a.partial)
        elif a.reject:
            reject(a.reject)
        elif a.log:
            log()
        else:
            write_feeds()
    except WatchError as e:
        print(f"poll_watch: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
