"""play.html: a visitor's own forecast, scored like the model's.

    python src/build_play.py      -> output/site/play.html

2026 (?e= absent): practice on five elections. Before the visitor locks a
forecast in, the page shows the average of the final polls and nothing else;
after it, the result and a ranking of the visitor, the model and every final
poll by the measures of the scorecard (seats missed over the scored lists, the
error on Netanyahu's bloc, lists put on the wrong side of the threshold).

  2026        rows, average and result of output/site/scorecard.json as they stand
  2019-2022   each outlet's last seat table of the last LAST_DAYS days before
              the vote (data/processed/polls.csv; the exit polls, dated on
              election day, are left out), the result (results.csv), and the
              model as the eight-election record has it
              (model_validation_bayes_lists.csv: its median, from the polls of
              the time and with the graded election left out of its parameters)

Next election (?e=next): the visitor's forecast is kept in a link, with the
date it was made, and opened beside the model's. It is scored by the same
functions once data/processed/next/result.json exists:

  {"date": "2030-10-29", "seats": {list id: seats}, "model": {list id: seats},
   "rows": [{"o": outlet, "f": firm, "d": date, "s": {list id: seats}}],
   "became": {old list id: list id it ran in}}

`became` carries a forecast over mergers and new names; a list with no entry
there and none in the result counts as zero seats.

Run it after scorecard.py and build_next.py; tests/test_play.py fails while
the page is stale.
"""
from __future__ import annotations   # the venv is Python 3.9

import json

import pandas as pd

import build_pages
import election_night as en
import record
import site_shell
from site_shell import NEXT_NAME

OUT = build_pages.OUT_DIR / "play.html"
NEXT_RESULT = record.PROCESSED_DIR / "next" / "result.json"
MODEL_RECORD = record.PROCESSED_DIR / "model_validation_bayes_lists.csv"
LAST_DAYS, BLACKOUT = 11, 4      # the final polls; no poll may be published in the last days before a vote

# The lists of the earlier elections: English, Hebrew, short English and Hebrew for a slip, ballot letters,
# colour token (one per list within an election), bloc. Blocs as they stood at that election: Yamina ran inside
# Netanyahu's bloc in 2019-20 and on neither side in 2021, Yisrael Beytenu on neither side in 2019-20.
_L = lambda e, h, se, sh, let, v, b: {"en": e, "he": h, "slip": [se, sh], "let": let, "v": v, "b": b}
LIKUD, SHAS = _L("Likud", "הליכוד", "Likud", "הליכוד", "מחל", "likud", "nb"), _L("Shas", "ש״ס", "Shas", "ש״ס", "שס", "shas", "nb")
UTJ = _L("United Torah Judaism", "יהדות התורה", "UTJ", "יהדות התורה", "ג", "utj", "nb")
YB = lambda b: _L("Yisrael Beytenu", "ישראל ביתנו", "Y. Beytenu", "ישראל ביתנו", "ל", "yb", b)
JL = _L("Joint List", "הרשימה המשותפת", "Joint List", "המשותפת", "ודעם", "jl", "arab")
RAAM = _L("Ra'am", "רע״ם", "Ra'am", "רע״ם", "עם", "raam", "arab")
YA = _L("Yesh Atid", "יש עתיד", "Yesh Atid", "יש עתיד", "פה", "ya", "anti")
BW = lambda let: _L("Blue and White", "כחול לבן", "Blue & White", "כחול לבן", let, "bw", "anti")
YAMINA = lambda let, b: _L("Yamina", "ימינה", "Yamina", "ימינה", let, "amcha", b)
MERETZ, LABOR = _L("Meretz", "מרצ", "Meretz", "מרצ", "מרצ", "together", "anti"), _L("Labor", "העבודה", "Labor", "העבודה", "אמת", "dems", "anti")
RZP = _L("Religious Zionism", "הציונות הדתית", "Rel. Zionism", "הציונות הדתית", "ט", "rzp", "nb")
OTZMA = _L("Otzma Yehudit", "עוצמה יהודית", "Otzma", "עוצמה", "כף", "otzma", "nb")
PAST = {
    "2022": ("2022-11-01", {
        "likud": LIKUD, "rzp": RZP, "shas": SHAS, "utj": UTJ, "yesh_atid": YA,
        "blue_white": _L("National Unity", "המחנה הממלכתי", "Nat. Unity", "הממלכתי", "כן", "bw", "anti"),
        "yisrael_beytenu": YB("anti"), "labor": LABOR, "meretz": MERETZ, "raam": RAAM,
        "hadash_taal": _L("Hadash–Ta'al", "חד״ש–תע״ל", "Hadash–Ta'al", "חד״ש–תע״ל", "ום", "jl", "arab"),
        "balad": _L("Balad", "בל״ד", "Balad", "בל״ד", "ד", "zh", "arab"),
        "jewish_home": _L("The Jewish Home", "הבית היהודי", "Jewish Home", "הבית היהודי", "ב", "amcha", "nb")}),
    "2021": ("2021-03-23", {
        "likud": LIKUD, "shas": SHAS, "utj": UTJ, "rzp": RZP, "yesh_atid": YA, "blue_white": BW("כן"), "labor": LABOR,
        "yisrael_beytenu": YB("anti"), "new_hope": _L("New Hope", "תקווה חדשה", "New Hope", "תקווה חדשה", "ת", "bennett", "anti"),
        "meretz": MERETZ, "yamina": YAMINA("ב", "una"), "joint_list": JL, "raam": RAAM,
        "nep": _L("New Economic Party", "המפלגה הכלכלית החדשה", "New Economic", "הכלכלית", "", "zh", "una")}),
    "2020": ("2020-03-02", {
        "likud": LIKUD, "shas": SHAS, "utj": UTJ, "yamina": YAMINA("טב", "nb"), "otzma": OTZMA, "blue_white": BW("פה"),
        "labor_gesher_meretz": _L("Labor–Gesher–Meretz", "העבודה–גשר–מרצ", "Labor–Meretz", "העבודה–מרצ", "אמת", "dems", "anti"),
        "joint_list": JL, "yisrael_beytenu": YB("una")}),
    "2019s": ("2019-09-17", {
        "likud": LIKUD, "shas": SHAS, "utj": UTJ, "yamina": YAMINA("טב", "nb"), "otzma": OTZMA, "blue_white": BW("פה"),
        "labor_gesher": _L("Labor–Gesher", "העבודה–גשר", "Labor–Gesher", "העבודה–גשר", "אמת", "dems", "anti"),
        "dem_union": _L("Democratic Union", "המחנה הדמוקרטי", "Dem. Union", "הדמוקרטי", "מרצ", "together", "anti"),
        "joint_list": JL, "yisrael_beytenu": YB("una")}),
}
# the model's record names a list by the parties in it: the lists whose record id is not one of those above
RECORD_ID = {
    "2020": {"hosen+telem+yesh_atid": "blue_white", "gesher+idp+labor+meretz": "labor_gesher_meretz",
             "jewish_home+national_union+new_right": "yamina"},
    "2019s": {"hosen+telem+yesh_atid": "blue_white", "gesher+labor": "labor_gesher", "idp+meretz": "dem_union"},
    "2021": {"telem+yesh_atid": "yesh_atid", "hadash_taal+joint_list": "joint_list", "noam+otzma+rzp": "rzp"},
}
LABEL = {"2026": ("2026", "2026"), "2022": ("2022", "2022"), "2021": ("2021", "2021"), "2020": ("2020", "2020"),
         "2019s": ("Sept. 2019", "ספטמבר 2019")}
HE_OUTLET = {"Galei Israel": "גלי ישראל", "Galei Tzahal": "גלי צה״ל", "103fm": "103FM", "103fm & Maariv": "103FM ומעריב",
             "Mako / Knesset Channel": "ערוץ הכנסת ו־mako", "Mako": "mako", "Keshet": "קשת", "Walla!": "וואלה", "HOT": "HOT",
             "Maariv & The Jerusalem Post": "מעריב וג׳רוזלם פוסט", "Israel Hayom & i24 News": "ישראל היום ו־i24NEWS",
             "Amit Segal (Channel 12)": "עמית סגל (ערוץ 12)"}


def to_120(avg: dict) -> dict:
    """Whole seats that sum to 120 from a poll average: a list the polls mostly
    left out (under two seats on average) gets none and any other at least
    four, then the largest remainders take what is left."""
    seated = {k: v for k, v in avg.items() if v >= 2}
    scale = 120 / sum(seated.values())
    want = {k: max(4.0, v * scale) for k, v in seated.items()}
    out = {k: int(v) for k, v in want.items()}
    while sum(out.values()) != 120:
        up = sum(out.values()) < 120
        room = {k: want[k] - out[k] for k in out if up or out[k] > 4}
        k = max(room, key=room.get) if up else min(room, key=room.get)
        out[k] += 1 if up else -1
    return {k: out.get(k, 0) for k in avg}


def _colour() -> dict:
    """The light theme's party colours: a ballot slip is white paper in both themes."""
    import re
    return dict(re.findall(r"--p-([a-z]+):(#[0-9A-Fa-f]{6})", en.site_lexicon()["tokens"].split("}")[0]))


def past(cycle: str) -> dict:
    day, lists = PAST[cycle]
    vote = pd.Timestamp(day)
    p = pd.read_csv(record.PROCESSED_DIR / "polls.csv", dtype={"cycle": str}, parse_dates=["fieldwork_end"])
    p = p[(p["cycle"] == cycle) & p["sums_ok"] & (p["fieldwork_end"] >= vote - pd.Timedelta(days=LAST_DAYS))
          & (p["fieldwork_end"] <= vote - pd.Timedelta(days=BLACKOUT))]
    unknown = set(p["party_id"]) - set(lists)
    if unknown:
        raise ValueError(f"{cycle}: no name for {sorted(unknown)}")
    w = p.pivot_table(index="poll_id", columns="party_id", values="seats", aggfunc="first").fillna(0).astype(int)
    meta = p.groupby("poll_id")[["fieldwork_end", "pollster", "publisher"]].first()
    w = meta.join(w).sort_values(["fieldwork_end", "poll_id"]).groupby(["pollster", "publisher"], sort=False).tail(1)
    res = pd.read_csv(record.PROCESSED_DIR / "results.csv", dtype={"cycle": str})
    res = res[res["cycle"] == cycle]
    won = dict(zip(res["party_id"], res["seats"].astype(int)))
    # a list nobody gave a seat, before the vote or in it, is not a question worth asking
    keep = [k for k in lists if won.get(k, 0) or (k in w and w[k].any())]
    rec = pd.read_csv(MODEL_RECORD, dtype={"cycle": str})
    model = {}
    for r in rec[rec["cycle"] == cycle].itertuples():
        parts = [i for i in r.components.split("+") if i in lists]
        k = RECORD_ID.get(cycle, {}).get(r.components) or (parts[0] if len(parts) == 1 and parts[0] == r.components else None)
        if k is None or int(r.actual) != won.get(k, 0):         # the record's own result says which list it is
            raise ValueError(f"{cycle}: which list is {r.components} (won {r.actual}) in the model's record?")
        model[k] = int(round(r.pred_median))
    if set(keep) - set(model):
        raise ValueError(f"{cycle}: the model's record has no row for {sorted(set(keep) - set(model))}")
    col = _colour()
    rows = [{"o": None if r["publisher"] == "–" else r["publisher"], "f": r["pollster"], "d": str(r["fieldwork_end"].date()),
             "s": {k: int(r[k]) if k in w else 0 for k in keep}} for _, r in w.iterrows()]
    avg = {k: round(sum(r["s"][k] for r in rows) / len(rows), 1) for k in keep}
    return {"id": cycle, "label": LABEL[cycle], "date": day, "lists": {k: {**lists[k], "id": k, "col": col[lists[k]["v"]]} for k in keep},
            "avg": avg, "start": to_120(avg), "result": {k: won.get(k, 0) for k in keep}, "rows": rows,
            "model": {k: model.get(k, 0) for k in keep}}


def _today(names: list) -> dict:
    """The lists as the board draws them (site_shell.elections), with this page's keys."""
    E = site_shell.elections()["lists"]
    return {n: {**{k: E[n][k] for k in ("en", "he", "slip", "let", "col", "v", "id")}, "b": E[n]["bloc"]} for n in names}


def round_2026() -> dict:
    card = build_pages._read("scorecard.json")
    P, keys = card["polls"], card["polls"]["lists"]
    model = next(r for r in P["rows"] if r["kind"] == "model")
    avg = {k: P["average"]["seats"][k] for k in keys}
    return {"id": "2026", "label": LABEL["2026"], "date": card["frozen"]["payload"]["election_day"], "lists": _today(keys),
            "avg": avg, "start": to_120(avg), "result": {k: P["result"][k] for k in keys},
            "rows": [{"o": r["outlet"], "f": r["firm"], "d": r["date"], "s": {k: r["seats"][k] for k in keys}}
                     for r in P["rows"] if r["kind"] != "model"],
            "model": {k: model["seats"][k] for k in keys}, "frozen": model["date"]}


def round_next() -> dict:
    nxt = build_pages._read("next.json")
    at = lambda part: {NEXT_NAME[r["id"]]: r["central"] for r in nxt[part]["lists"]}
    ids = {v: k for k, v in NEXT_NAME.items()}
    out = {"id": "next", "date": nxt["scheduled"], "asof": nxt["as_of"], "run": nxt["run_date"], "lists": _today(list(at("next"))),
           "avg": at("now"), "start": at("now"), "model": at("next"),
           "range": {NEXT_NAME[r["id"]]: [r["lo"], r["hi"]] for r in nxt["next"]["lists"]}, "result": None, "rows": []}
    if NEXT_RESULT.exists():
        r = json.loads(NEXT_RESULT.read_text(encoding="utf-8"))
        out["final"] = {k: r[k] for k in ("date", "seats", "model", "rows", "became")}
    assert all(k in ids for k in out["lists"])
    return out


def payload() -> dict:
    rounds = [round_2026()] + [past(c) for c in PAST]
    src = en.SITE_TEMPLATE.read_text(encoding="utf-8")
    he = {**en._js_object(src, "HE_FIRM"), **en._js_object(src, "HE_PUB"), **HE_OUTLET}
    used = {x for r in rounds for row in r["rows"] for x in (row["o"], row["f"]) if x}
    missing = {x for x in used if x not in he and not x.isascii() or x not in he}
    if missing:
        raise ValueError(f"no Hebrew name for {sorted(missing)}: add it to HE_OUTLET")
    return {"rounds": rounds, "next": round_next(), "he": {k: he[k] for k in sorted(used) if he[k] != k}}


def build() -> str:
    return build_pages._put(build_pages._page("play"), "__PLAY__", build_pages._blob(payload()))


def main() -> None:
    text = build()
    OUT.write_text(text, encoding="utf-8")
    print(f"play: wrote {OUT.relative_to(build_pages.ROOT)} ({len(text.encode()) // 1024} KB)")


if __name__ == "__main__":
    main()
