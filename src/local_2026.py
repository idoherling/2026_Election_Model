"""Local results of the 2026 election, beside the five elections before it (dossier s.84).

    python src/local_2026.py        writes, under data/processed/local/:

    turnout.json      votes and turnout by sector, for the calculator's turnout sliders
    localities.csv    one row a locality and election, 2019-2026: eligible, voters, valid
                      votes and the votes of every list with a colour of its own
    places.csv        one row a locality: names, district, coordinates, sector
    coast.json        land and sea around the country, for the map: no borders are in it

Input: the Central Elections Committee's final station file for 2026
(data/raw/kalpi/expb_26.csv, 12,929 rows, read on 22 December 2026) and the
station files of 2019-2022 (expb_21 .. expb_25). Every list's sum over the
2026 stations must equal its certified vote (result_2026_certified.csv), or
the run stops. data/raw is not in git; what this writes is.

Sectors. Each station is put in one sector, by rules read in this order:

    envelopes           locality 9999: soldiers, hospitals, prisons and everyone
                        who voted away from their own station
    druze               the 2022 census gives the locality a Druze majority
    arab                the locality's population is Arab, or the Arab lists
                        have more than half of the station's valid votes
    haredi              Shas and United Torah Judaism have more than half
    religious_zionist   Otzma Yehudit, the Religious Zionist Party and Amcha
                        Yisrael have more than 35%
    general             every other station

Turnout. The 2026 file says, for each station, how many of its registered
voters voted at another one (column 'קלפי אחרת'). They add up to the
envelope vote, so a sector's turnout here counts them: people who voted
anywhere, over people registered in the sector's stations. The earlier files
have no such column, so a comparison over time uses votes cast at the
station.
"""
from __future__ import annotations   # the venv is Python 3.9

import csv
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
KALPI = RAW / "kalpi"
OUT = ROOT / "data" / "processed" / "local"
RESULT = ROOT / "data" / "processed" / "result_2026_certified.csv"
ENVELOPES = "9999"          # 99999 in the April 2019 file
FILES = {"2019a": 21, "2019s": 22, "2020": 23, "2021": 24, "2022": 25, "2026": 26}
CYCLES = list(FILES)
COLS = {"eligible": "בזב", "voters": "מצביעים", "invalid": "פסולים", "valid": "כשרים"}
OTHER_STATION = "קלפי אחרת"      # 2026 only: registered here, voted at another station
META = {"סמל ועדה", "ברזל", "שם ישוב", "סמל ישוב", "סמל קלפי", "מספר קלפי", "קלפי", "ריכוז", "שופט", "ת. עדכון", "חיצוניות", OTHER_STATION,
        "", *COLS.values()}

# ballot letters -> the list's id in the panel. The 2026 names are the forecast's own.
LETTERS = {
    "2019a": {"מחל": "likud", "פה": "blue_white", "שס": "shas", "ג": "utj", "ום": "hadash_taal", "דעם": "raam_balad",
              "אמת": "labor", "מרצ": "meretz", "ל": "yisrael_beytenu", "כ": "kulanu", "טב": "urwp", "נ": "new_right",
              "ז": "zehut", "נר": "gesher"},
    "2019s": {"מחל": "likud", "פה": "blue_white", "שס": "shas", "ג": "utj", "ודעם": "joint_list", "אמת": "labor",
              "מרצ": "meretz", "ל": "yisrael_beytenu", "טב": "yamina", "כף": "otzma"},
    "2020": {"מחל": "likud", "פה": "blue_white", "שס": "shas", "ג": "utj", "ודעם": "joint_list", "אמת": "labor",
             "ל": "yisrael_beytenu", "טב": "yamina", "נץ": "otzma"},
    "2021": {"מחל": "likud", "פה": "yesh_atid", "כן": "blue_white", "ת": "new_hope", "ב": "yamina", "ט": "rzp",
             "אמת": "labor", "מרצ": "meretz", "ודעם": "joint_list", "עם": "raam", "שס": "shas", "ג": "utj",
             "ל": "yisrael_beytenu"},
    "2022": {"מחל": "likud", "פה": "yesh_atid", "כן": "blue_white", "ט": "rzp", "אמת": "labor", "מרצ": "meretz",
             "ום": "hadash_taal", "ד": "balad", "עם": "raam", "שס": "shas", "ג": "utj", "ל": "yisrael_beytenu",
             "ב": "jewish_home"},
    "2026": {"מחל": "likud", "דרך": "yashar", "רק": "together", "ודם": "joint_list", "אמת": "democrats", "עם": "raam",
             "ל": "yisrael_beytenu", "ב": "otzma", "ג": "utj", "שס": "shas", "ט": "rzp", "די": "zionist_home",
             "ך": "amcha_yisrael"},
}
# the national share each letter must have, in percent (kalpi_model.LETTERS holds the full table)
CHECK = {"2019s": {"כף": 1.9}, "2020": {"נץ": 0.4}}
SECTORS = [("arab", "Arab towns and neighbourhoods", "יישובים ושכונות ערביים"), ("druze", "Druze towns", "יישובים דרוזיים"),
           ("haredi", "Haredi towns and neighbourhoods", "יישובים ושכונות חרדיים"),
           ("religious_zionist", "Religious-Zionist communities", "יישובי הציונות הדתית"),
           ("general", "Everywhere else", "כל שאר הארץ"),
           ("envelopes", "Soldiers, hospitals and others away from home", "חיילים, בתי חולים ומצביעים מחוץ לקלפי שלהם")]
# the names the site uses for the 2026 lists (site_shell.ORDER)
NAME_2026 = {"likud": "Likud", "shas": "Shas", "utj": "United Torah Judaism", "otzma": "Otzma Yehudit",
             "rzp": "Religious Zionist Party", "amcha_yisrael": "Amcha Yisrael", "yashar": "Yashar",
             "together": "Bennett 2026 + Yesh Atid", "democrats": "The Democrats", "yisrael_beytenu": "Yisrael Beytenu",
             "joint_list": "Balad + Hadash-Ta'al", "raam": "Ra'am", "zionist_home": "Reservists – Economic Party"}


# ------------------------------------------------------------------ the station files
def stations(cycle: str) -> pd.DataFrame:
    """One row a station: locality (text code), name, no (station number), eligible, voters,
    invalid, valid, elsewhere (2026), one column a mapped list, and small (all other lists)."""
    path = KALPI / f"expb_{FILES[cycle]}.csv"
    for enc in ("utf-8-sig", "cp1255", "iso-8859-8"):
        try:
            d = pd.read_csv(path, encoding=enc, dtype=str)
            break
        except UnicodeDecodeError:
            continue
    d.columns = [c.strip() if not c.startswith("Unnamed") else "" for c in d.columns]
    no = next(c for c in ("קלפי", "סמל קלפי", "מספר קלפי") if c in d.columns)
    num = lambda c: pd.to_numeric(d[c], errors="coerce").fillna(0).astype(int)
    out = pd.DataFrame({"locality": d["סמל ישוב"].str.strip().replace("99999", ENVELOPES), "name": d["שם ישוב"].str.strip(), "no": d[no].str.strip(),
                        **{k: num(c) for k, c in COLS.items()},
                        "elsewhere": num(OTHER_STATION) if OTHER_STATION in d.columns else 0})
    letters = [c for c in d.columns if c not in META]
    for letter, pid in LETTERS[cycle].items():
        out[pid] = num(letter)
    out["small"] = sum(num(c) for c in letters if c not in LETTERS[cycle])
    ids = list(LETTERS[cycle].values())
    if not (out[ids].sum(axis=1) + out["small"] == out["valid"]).all():
        raise ValueError(f"{cycle}: the lists do not add up to the valid votes at every station")
    if ((out["voters"] - out["invalid"]) != out["valid"]).any():
        raise ValueError(f"{cycle}: voters less invalid votes is not the valid vote")
    return out


def check_letters(cycle: str, st: pd.DataFrame) -> None:
    """Every letter's national share against the official one (0.3 points)."""
    from kalpi_model import LETTERS as KNOWN
    want = {k: v[1] for k, v in KNOWN.get(cycle, {}).items()}
    want.update(CHECK.get(cycle, {}))
    for letter, pid in LETTERS[cycle].items():
        got = 100 * st[pid].sum() / st["valid"].sum()
        if letter in want and abs(got - want[letter]) > 0.3:
            raise ValueError(f"{cycle}: {letter} has {got:.2f}% of the vote, expected {want[letter]}")


def check_2026(st: pd.DataFrame) -> dict:
    """The station file against the certified result, list by list."""
    head = RESULT.read_text(encoding="utf-8")
    cert = pd.read_csv(RESULT, comment="#")
    votes = dict(zip(cert["list"], cert["votes"].astype(int)))
    for letter, pid in LETTERS["2026"].items():
        if int(st[pid].sum()) != votes[letter]:
            raise ValueError(f"{letter}: {int(st[pid].sum())} votes in the stations, {votes[letter]} certified")
    small = sum(v for k, v in votes.items() if k not in LETTERS["2026"])
    if int(st["small"].sum()) != small:
        raise ValueError(f"small parties: {int(st['small'].sum())} in the stations, {small} certified")
    for k in ("eligible", "voters", "valid", "invalid"):
        if f"{int(st[k].sum()):,}" not in head:
            raise ValueError(f"{k}: {int(st[k].sum()):,} is not the certified total")
    return votes


# ---------------------------------------------------------------------- the places
def _cbs() -> pd.DataFrame:
    d = pd.read_excel(RAW / "cbs" / "bycode2023.xlsx")
    xy = d["קואורדינטות"].map(lambda v: None if pd.isna(v) else f"{int(v):012d}")
    total, arabs = (pd.to_numeric(d[c], errors="coerce") for c in ("סך הכל אוכלוסייה 2023 - ארעי", "ערבים - ארעי"))
    return pd.DataFrame({"locality": d["סמל יישוב"].astype(int).astype(str), "he": d["שם יישוב"].astype(str).str.strip(),
                         "en": d["שם יישוב באנגלית"].fillna("").astype(str).str.strip(), "district": d["סמל מחוז"],
                         "council": d["שם מעמד מונציפאלי"].fillna("").astype(str).str.strip(),
                         "x": xy.map(lambda s: int(s[:6]) if s else None), "y": xy.map(lambda s: int(s[6:]) if s else None),
                         "arab": (d["דת יישוב"].isin([2, 3])) | (arabs / total > 0.5)}).drop_duplicates("locality").set_index("locality")


def druze() -> set:
    """Localities with a Druze majority in the 2022 census (religion code 5)."""
    d = pd.read_csv(RAW / "cbs" / "census2022_selected.csv", encoding="utf-8-sig")
    return set(d[d["StatArea"].isna() & (d["religion"].astype(str).str.strip() == "5")]["LocalityCode"].dropna().astype(int).astype(str))


def sector_of(st: pd.DataFrame, cbs: pd.DataFrame, dz: set) -> pd.Series:
    """The sector of every 2026 station: the rules of the module docstring, first match wins."""
    v = st["valid"].replace(0, np.nan)
    arab_town = st["locality"].isin(cbs.index[cbs["arab"]])
    share = lambda *ids: (st[list(ids)].sum(axis=1) / v).fillna(0)
    return pd.Series(np.select(
        [st["locality"] == ENVELOPES, st["locality"].isin(dz), arab_town | (share("joint_list", "raam") > 0.5),
         share("shas", "utj") > 0.5, share("otzma", "rzp", "amcha_yisrael") > 0.35],
        ["envelopes", "druze", "arab", "haredi", "religious_zionist"], "general"), index=st.index)


def turnout(st: pd.DataFrame, sector: pd.Series) -> dict:
    g = st.groupby(sector)
    tot = g[["eligible", "voters", "elsewhere", "valid"]].sum()
    n = g.size()
    rows = []
    for k, en, he in SECTORS:
        t = tot.loc[k]
        e = int(t["eligible"])
        rows.append({"id": k, "en": en, "he": he, "stations": int(n[k]), "eligible": e, "voters": int(t["voters"]),
                     "elsewhere": int(t["elsewhere"]), "valid": int(t["valid"]),
                     "turnout": round((int(t["voters"]) + int(t["elsewhere"])) / e, 4) if e else None})
    ids = {**NAME_2026, "small": "Small parties"}
    votes = {name: {k: int(g[pid].sum()[k]) for k, _, _ in SECTORS} for pid, name in ids.items()}
    return {"source": "https://media26.bechirot.gov.il/files/expb.csv", "read": "2026-12-22",
            "eligible": int(st["eligible"].sum()), "voters": int(st["voters"].sum()), "valid": int(st["valid"].sum()),
            "turnout": round(int(st["voters"].sum()) / int(st["eligible"].sum()), 4), "sectors": rows, "votes": votes}


def localities(every: dict, sector: pd.Series) -> tuple:
    """(the panel, the places)."""
    ids = list(dict.fromkeys(i for c in CYCLES for i in LETTERS[c].values()))
    parts = []
    for c in CYCLES:
        st = every[c]
        g = st.groupby("locality")[["eligible", "voters", "valid", "elsewhere", *LETTERS[c].values(), "small"]].sum()
        g = g.reindex(columns=["eligible", "voters", "valid", "elsewhere", *ids, "small"])
        g.insert(0, "cycle", c)
        parts.append(g.reset_index())
    panel = pd.concat(parts, ignore_index=True)
    panel["code"] = panel["locality"].astype(int)
    panel = panel.sort_values(["code", "cycle"], key=lambda s: s.map(CYCLES.index) if s.name == "cycle" else s).drop(columns="code")
    cbs, st = _cbs(), every["2026"]
    # a locality's sector is the one most of its registered voters live in
    main = st.assign(sector=sector).groupby(["locality", "sector"])["eligible"].sum().reset_index()
    main = main.sort_values("eligible").drop_duplicates("locality", keep="last").set_index("locality")["sector"]
    names = pd.concat([every[c][["locality", "name"]] for c in CYCLES]).drop_duplicates("locality", keep="last").set_index("locality")["name"]
    rows = []
    for k in sorted(set(panel["locality"]) - {ENVELOPES}, key=int):
        b = cbs.loc[k] if k in cbs.index else None
        rows.append({"locality": k, "he": b["he"] if b is not None else names[k], "en": b["en"] if b is not None else "",
                     "district": int(b["district"]) if b is not None and not pd.isna(b["district"]) else "",
                     "council": b["council"] if b is not None else "",
                     "x": int(b["x"]) if b is not None and not pd.isna(b["x"]) else "",
                     "y": int(b["y"]) if b is not None and not pd.isna(b["y"]) else "", "sector": main.get(k, "")})
    return panel, pd.DataFrame(rows)


# ------------------------------------------------------------------------ the map
BOX = (110, 372, 292, 812)       # km on the Israeli grid: west, south, east, north


def itm(lon: float, lat: float) -> tuple:
    """Longitude and latitude to the Israeli grid, in km (transverse Mercator on GRS80)."""
    a, f, k = 6378137.0, 1 / 298.257222101, 1.0000067
    e2 = f * (2 - f)
    ep, p, l0 = e2 / (1 - e2), math.radians(lat), math.radians(35.2045169444444)

    def arc(q):
        return a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * q - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * q)
                    + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * q) - (35 * e2 ** 3 / 3072) * math.sin(6 * q))
    n = a / math.sqrt(1 - e2 * math.sin(p) ** 2)
    t, c, A = math.tan(p) ** 2, ep * math.cos(p) ** 2, (math.radians(lon) - l0) * math.cos(p)
    x = 219529.584 + k * n * (A + (1 - t + c) * A ** 3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep) * A ** 5 / 120)
    y = 626907.39 + k * (arc(p) - arc(math.radians(31.7343936111111)) + n * math.tan(p) * (
        A * A / 2 + (5 - t + 9 * c + 4 * c * c) * A ** 4 / 24 + (61 - 58 * t + t * t + 600 * c - 330 * ep) * A ** 6 / 720))
    return x / 1000, y / 1000


def _clip(ring: list) -> list:
    """The part of a ring inside BOX (Sutherland-Hodgman)."""
    w, s, e, n = BOX
    for axis, bound, keep in ((0, w, 1), (0, e, -1), (1, s, 1), (1, n, -1)):
        out = []
        for a, b in zip(ring, ring[1:] + ring[:1]):
            ia, ib = (keep * (q[axis] - bound) >= 0 for q in (a, b))
            if ia != ib:
                t = (bound - a[axis]) / (b[axis] - a[axis])
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            if ib:
                out.append(b)
        ring = out
    return ring


def coast() -> dict:
    """The land of the region as one shape. Natural Earth's countries share their border points, so an edge that
    two of them have in common is inland and drops out; what is left is the coast (and the edge of the map)."""
    edges: dict = {}
    for polys in json.loads((RAW / "geo" / "ne10m_region.json").read_text()).values():
        for poly in polys:
            for a, b in zip(poly[0], poly[0][1:]):
                k = frozenset((tuple(a), tuple(b)))
                edges[k] = edges.get(k, 0) + 1
    near: dict = {}
    for e in sorted(tuple(sorted(k)) for k, n in edges.items() if n == 1):
        near.setdefault(e[0], []).append(e[1])
        near.setdefault(e[1], []).append(e[0])
    if any(len(v) != 2 for v in near.values()):
        raise ValueError("the countries' outlines do not close into one shape")
    land, seen = [], set()
    for start in sorted(near):
        if start in seen:
            continue
        ring, at, prev = [], start, None
        while at not in seen:
            seen.add(at)
            ring.append(at)
            at, prev = next((q for q in near[at] if q != prev and q not in seen), start), at
        ring = _clip([itm(*q) for q in ring])
        if len(ring) > 3:
            pts = [[round(x, 1), round(y, 1)] for x, y in ring]
            land.append([q for i, q in enumerate(pts) if q != pts[i - 1]])
    return {"box": list(BOX), "land": land}


def load() -> tuple:
    every = {c: stations(c) for c in CYCLES}
    for c in CYCLES:
        check_letters(c, every[c])
    check_2026(every["2026"])
    return every, sector_of(every["2026"], _cbs(), druze())


def build() -> dict:
    """{file under data/processed/local: text}."""
    every, sector = load()
    t = turnout(every["2026"], sector)
    panel, places = localities(every, sector)
    whole = lambda d: d.to_csv(index=False, lineterminator="\n", quoting=csv.QUOTE_MINIMAL, float_format="%.0f")
    return {"coast.json": json.dumps(coast(), separators=(",", ":")) + "\n", "turnout.json": json.dumps(t, ensure_ascii=False, indent=1) + "\n", "localities.csv": whole(panel), "places.csv": whole(places)}


def main() -> None:
    files = build()
    OUT.mkdir(parents=True, exist_ok=True)
    for f, text in files.items():
        (OUT / f).write_text(text, encoding="utf-8")
    t = json.loads(files["turnout.json"])
    for r in t["sectors"]:
        top = sorted(((v[r["id"]], n) for n, v in t["votes"].items()), reverse=True)[:4]
        print(f"{r['id']:18s} {r['stations']:6d} stations {r['eligible']:9,d} eligible  turnout {r['turnout'] or 0:.3f}  valid {r['valid']:9,d}  "
              + ", ".join(f"{n} {100 * v / r['valid']:.0f}%" for v, n in top))
    print(f"wrote {', '.join(f'{k} ({len(v.encode()) // 1024} KB)' for k, v in files.items())} under {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
