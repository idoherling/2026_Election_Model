"""The two pages about the vote in detail (dossier s.84, s.85).

    python src/build_local.py      writes, under output/site/:

    towns.html, towns.json     every locality: a map, and how each one voted in the six
                               elections from 2019 to 2026. The page loads the JSON when it opens
    flows.html, flows.json     where the votes of 2022 went in 2026, with the ranges and the tests

Everything comes from data/processed/local/, which is in git: local_2026.py writes
the panel and the map's coast, voter_flows.py the flows. tests/test_local.py fails
while a page is stale.
"""
from __future__ import annotations   # the venv is Python 3.9

import csv
import json
import re

import build_pages
import local_2026 as lo
import site_shell

OUT_DIR = build_pages.OUT_DIR
DATES = {"2019a": "2019-04-09", "2019s": "2019-09-17", "2020": "2020-03-02", "2021": "2021-03-23", "2022": "2022-11-01", "2026": "2026-10-27"}
TOKEN = {"likud": "likud", "shas": "shas", "utj": "utj", "otzma": "otzma", "rzp": "rzp", "amcha_yisrael": "amcha", "yashar": "yashar",
         "together": "together", "democrats": "dems", "yisrael_beytenu": "yb", "joint_list": "jl", "raam": "raam", "zionist_home": "zh",
         "yesh_atid": "ya", "blue_white": "bw"}          # the site's colour of a list, where it has one
# English, Hebrew, bloc. A list whose name or side changed between elections has its own line for that election.
# Blocs: a list counts with the side it said it would back. Yisrael Beytenu named Netanyahu after April 2019, nobody in
# September 2019 and 2020, and has been with the other side since. Yamina said neither in 2021.
LISTS = {
    "likud": ("Likud", "הליכוד", "nb"), "shas": ("Shas", "ש״ס", "nb"), "utj": ("United Torah Judaism", "יהדות התורה", "nb"),
    "otzma": ("Otzma Yehudit", "עוצמה יהודית", "nb"), "rzp": ("Religious Zionism", "הציונות הדתית", "nb"),
    "blue_white": ("Blue and White", "כחול לבן", "anti"), "yesh_atid": ("Yesh Atid", "יש עתיד", "anti"), "labor": ("Labor", "העבודה", "anti"),
    "meretz": ("Meretz", "מרצ", "anti"), "yisrael_beytenu": ("Yisrael Beytenu", "ישראל ביתנו", "anti"), "new_hope": ("New Hope", "תקווה חדשה", "anti"),
    "kulanu": ("Kulanu", "כולנו", "nb"), "urwp": ("Union of Right-Wing Parties", "איחוד מפלגות הימין", "nb"), "new_right": ("New Right", "הימין החדש", "nb"),
    "yamina": ("Yamina", "ימינה", "nb"), "jewish_home": ("The Jewish Home", "הבית היהודי", "nb"), "zehut": ("Zehut", "זהות", "una"), "gesher": ("Gesher", "גשר", "una"),
    "hadash_taal": ("Hadash–Ta'al", "חד״ש–תע״ל", "arab"), "raam_balad": ("Ra'am–Balad", "רע״ם–בל״ד", "arab"), "joint_list": ("Joint List", "הרשימה המשותפת", "arab"),
    "raam": ("Ra'am", "רע״ם", "arab"), "balad": ("Balad", "בל״ד", "arab"), "small": ("Small parties", "המפלגות הקטנות", "una"),
    ("2019a", "yisrael_beytenu"): ("Yisrael Beytenu", "ישראל ביתנו", "nb"), ("2019s", "yisrael_beytenu"): ("Yisrael Beytenu", "ישראל ביתנו", "una"),
    ("2020", "yisrael_beytenu"): ("Yisrael Beytenu", "ישראל ביתנו", "una"),
    ("2019s", "labor"): ("Labor–Gesher", "העבודה–גשר", "anti"), ("2019s", "meretz"): ("Democratic Union", "המחנה הדמוקרטי", "anti"),
    ("2020", "labor"): ("Labor–Gesher–Meretz", "העבודה–גשר–מרצ", "anti"), ("2021", "yamina"): ("Yamina", "ימינה", "una"),
    ("2022", "blue_white"): ("National Unity", "המחנה הממלכתי", "anti"), "not": ("Did not vote", "לא הצביעו", "not"),
}
# The Central Bureau's spellings are official but unfamiliar. These are the usual ones; both can be searched for.
KNOWN = {"Tel Aviv - Yafo": "Tel Aviv-Yafo", "Rishon LeZiyyon": "Rishon LeZion", "Petah Tiqwa": "Petah Tikva", "Be'er Sheva": "Beersheba", "Ashqelon": "Ashkelon",
         "Bene Beraq": "Bnei Brak", "Bet Shemesh": "Beit Shemesh", "Herzliyya": "Herzliya", "Kefar Sava": "Kfar Saba", "Modi'in-Makkabbim-Re'ut": "Modi'in-Maccabim-Re'ut",
         "Nahariyya": "Nahariya", "Elat": "Eilat", "Akko": "Acre", "Nes Ziyyona": "Ness Ziona", "Ma'ale Adummim": "Ma'ale Adumim", "Sederot": "Sderot", "Zefat": "Safed",
         "Tirat Karmel": "Tirat Carmel", "Mevasseret Ziyyon": "Mevaseret Zion", "Yoqne'am Illit": "Yokneam Illit", "Qiryat Shemona": "Kiryat Shmona", "Ganne Tiqwa": "Ganei Tikva",
         "Qadima- Zoran": "Kadima-Zoran", "Ari'el": "Ariel", "Mughar": "Maghar", "Kafar Qasem": "Kafr Qasim", "Kafar Kanna": "Kafr Kanna", "Kafar Qara": "Kafr Qara",
         "Kafar Manda": "Kafr Manda", "Kafar Yasif": "Kafr Yasif", "Kafar Bara": "Kafr Bara", "Kafar Kama": "Kfar Kama", "Yafi": "Yafa an-Naseriyye", "Bet She'an": "Beit She'an",
         "Tayibe": "Tayibe", "Tire": "Tira", "Metar": "Meitar", "Qazrin": "Katzrin", "Qarne Shomeron": "Karnei Shomron", "Zur Hadassa": "Tzur Hadassa", "Qesaryya": "Caesarea",
         "Zur Yizhaq": "Tzur Yitzhak", "Kefar Weradim": "Kfar Vradim", "Hazor HaGelilit": "Hatzor HaGlilit", "Bet Arye-Ofarim": "Beit Aryeh-Ofarim", "Immanu'el": "Immanuel",
         "Karmi'el": "Karmiel", "Giv'at Shemu'el": "Givat Shmuel", "Giv'atayim": "Givatayim", "Giv'at Ze'ev": "Givat Ze'ev", "Teqoa": "Tekoa", "Qiryat Mal'akhi": "Kiryat Malakhi",
         "Miqwe Yisra'el": "Mikveh Israel", "Kefar Warburg": "Kfar Warburg", "Sede Boqer": "Sde Boker", "Mizpe Ramon": "Mitzpe Ramon", "Rosh Pinna": "Rosh Pina"}
NAMELESS = {"3400": "Hebron", "3637": "Ma'ale Shomron", "3720": "Sha'arei Tikva", "3778": "Etz Efraim", "3861": "Asa'el", "3864": "Beit Hogla", "3869": "Avigayil"}
ENVELOPES = ("Votes away from home", "מצביעים מחוץ לקלפי שלהם")
ROUND = [(r"^Qiryat\b", "Kiryat"), (r"^Bet\b", "Beit"), (r"^Bene\b", "Bnei"), (r"^Kefar\b", "Kfar"), (r"^Newe\b", "Neve"), (r"^Sede\b", "Sde"), (r"^En\b", "Ein"), (r"^Ganne\b", "Ganei"),
         (r"^Allone\b", "Alonei"), (r"Yizhaq", "Yitzhak"), (r"yy", "y"), (r"q", "k"), (r"Q", "K"), (r"w", "v"), (r"W", "V"), (r"\bKevuza", "Kvutza"), (r"Kibbuz", "Kibbutz")]


def spelling(official: str, sector: str) -> str:
    """The usual English spelling of a CBS name. Arabic names keep their q and w."""
    s = re.sub(r"\s*\(", " (", official)
    if official in KNOWN:
        return KNOWN[official]
    if sector not in ("arab", "druze"):
        for a, b in ROUND:
            s = re.sub(a, b, s)
    return s


def name(cycle: str, pid: str) -> tuple:
    return LISTS.get((cycle, pid)) or LISTS[pid]


def names_2026() -> dict:
    """{id: (English, Hebrew, bloc)} of the 2026 lists, as the rest of the site has them."""
    e = site_shell.elections()["lists"]
    out = {pid: (e[n]["en"], e[n]["he"], e[n]["bloc"]) for pid, n in lo.NAME_2026.items()}
    return {**out, "small": LISTS["small"], "not": LISTS["not"]}


def _rows(f: str) -> list:
    with open(lo.OUT / f, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# -------------------------------------------------------------------- towns.json
def towns() -> dict:
    now, panel = names_2026(), {}
    for r in _rows("localities.csv"):
        panel.setdefault(r["locality"], {})[r["cycle"]] = r
    ids = {c: [*lo.LETTERS[c].values(), "small"] for c in lo.CYCLES}
    row = lambda c, r: [int(r[k]) for k in ("eligible", "voters", "valid", *ids[c])]
    cycles = []
    for c in lo.CYCLES:
        every = [panel[k][c] for k in panel if c in panel[k]]
        home = [r for r in every if r["locality"] != lo.ENVELOPES]
        cycles.append({"id": c, "date": DATES[c], "lists": [[i, *(now[i] if c == "2026" else name(c, i)), TOKEN.get(i, "")] for i in ids[c]],
                       "nat": [sum(v) for v in zip(*(row(c, r) for r in every))], "voted": sum(int(r["voters"]) for r in home)})
    places = []
    for p in _rows("places.csv"):
        k = p["locality"]
        official = p["en"] or NAMELESS.get(k, "")
        usual = spelling(official, p["sector"])
        he = p["he"].replace(" -יפו", "-יפו").replace('"', "״").replace("'", "׳")
        xy = [round(int(p[a]) / 1000, 1) if p[a] else None for a in ("x", "y")]
        votes = [row(c, panel[k][c]) if c in panel[k] else 0 for c in lo.CYCLES]
        places.append([int(k), usual or he, he, official if official != usual else "", *xy, p["sector"], int(panel[k]["2026"]["elsewhere"]) if "2026" in panel[k] else 0, *votes])
    k = lo.ENVELOPES
    places.append([int(k), *ENVELOPES, "", None, None, "envelopes", 0, *(row(c, panel[k][c]) for c in lo.CYCLES)])
    return {"cycles": cycles, "places": places, **json.loads((lo.OUT / "coast.json").read_text(encoding="utf-8"))}


# -------------------------------------------------------------------- flows.json
def flows() -> dict:
    o, now = json.loads((lo.OUT / "flows.json").read_text(encoding="utf-8")), names_2026()
    side = lambda ids, of: [[i, *of(i), TOKEN.get(i, "")] for i in ids]
    keep = ("from", "to", "row_totals", "col_totals", "joined_register", "votes", "lo", "hi", "fold", "blocs", "units", "rule")
    chk = {k: v for k, v in o["check_2021_2022"].get("nodedim", {}).items() if k in ("correlation", "voters_placed_differently")}
    return {**{k: o[k] for k in keep}, "rows": side(o["rows"], lambda i: name("2022", i)), "cols": side(o["cols"], lambda i: now[i]), "nodedim": chk}


def build() -> dict:
    """{file under output/site: text}."""
    if not json.loads((lo.OUT / "flows.json").read_text(encoding="utf-8"))["rule"]["published"]:
        raise ValueError("the flows did not pass the rule in voter_flows.py: do not publish them")
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    f = flows()
    return {"towns.html": build_pages._page("towns"), "towns.json": dump(towns()),
            "flows.html": build_pages._put(build_pages._page("flows"), "__FLOWS__", build_pages._blob(f)), "flows.json": dump(f)}


def main() -> None:
    for f, text in build().items():
        (OUT_DIR / f).write_text(text, encoding="utf-8")
        print(f"wrote {f} ({len(text.encode()) // 1024} KB)")


if __name__ == "__main__":
    main()
