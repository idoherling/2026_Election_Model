"""The next-election page: the forecast for the 27th Knesset (dossier s.78).

    python src/build_next.py     writes output/site/next.html + next.json

It reads data/processed/next/forecast.json, which src/next_model.py writes
(under RECORD_2026=1 MODEL_CONFIG=next), adds the lists' Hebrew names and
injects the payload into site/next.html (placeholder __NX_DATA__), the way
build_insights.py builds its page. The text, in English and Hebrew, lives
in the template; every number on the page comes from the payload. It needs
no switch and no posterior: the model run is the slow step, this is not.
"""
from __future__ import annotations   # the venv is Python 3.9

import json
from pathlib import Path

import election_night as en
import poll_watch
from normalize import load_party_registry

ROOT = Path(__file__).resolve().parent.parent
FORECAST = ROOT / "data" / "processed" / "next" / "forecast.json"
BACKTEST = FORECAST.with_name("backtest.json")
SURVIVAL = FORECAST.with_name("survival.json")
TEMPLATE = ROOT / "site" / "next.html"
OUT_DIR = ROOT / "output" / "site"
WIKIPEDIA = "https://en.wikipedia.org/wiki/Next_Israeli_legislative_election"
GOVERNMENT = "https://en.wikipedia.org/wiki/Thirty-eighth_government_of_Israel"
# what the page calls each group of lists (the model's GROUPS keys)
GROUP_ORDER = ["right", "bloc_2026", "coalition", "coalition_raam", "coalition_arab", "arab"]
OUTCOME_ORDER = ["right_alone", "right_with_utj", "utj_decides", "government_raam", "government_joint_list",
                 "no_majority"]


def build() -> dict:
    f = json.loads(FORECAST.read_text(encoding="utf-8"))
    reg = load_party_registry()
    he = dict(zip(reg["party_id"], reg["name_he"]))
    for row in f["lists"]:
        row["he"] = he[row["id"]]
    names = {r["id"]: {"en": r["name"], "he": r["he"]} for r in f["lists"]}
    names["together"] = {"en": "Together (Bennett 2026 + Yesh Atid)", "he": "ביחד (בנט 2026 + יש עתיד)"}
    assert set(GROUP_ORDER) <= set(f["groups"]) and set(OUTCOME_ORDER) == set(f["next"]["outcomes"])
    back = json.loads(BACKTEST.read_text(encoding="utf-8"))["grade"]
    knessets = json.loads(SURVIVAL.read_text(encoding="utf-8"))["record"]["knessets"]
    return {**f, "names": names, "poll_log": poll_watch.public(),
            # the whole model on past elections (s.79), and the Knessets behind the dates (s.81)
            "backtest": {"n": back["n"], "level": back["arms"]["level"]["crps"], "result": back["arms"]["result"]["crps"],
                         "knessets": knessets}, "group_order": GROUP_ORDER, "outcome_order": OUTCOME_ORDER,
            "links": {"wikipedia": WIKIPEDIA, "government": GOVERNMENT, "log": "decision-log.html#s78"}}


def render(payload: dict) -> str:
    lex = en.site_lexicon()
    tpl = TEMPLATE.read_text(encoding="utf-8")
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    for k, v in (("__EN_TOKENS__", lex["tokens"]), ("__EN_FONTS__", lex["fonts"]), ("__EN_ICON__", lex["icon"])):
        tpl = tpl.replace(k, v)
    import site_shell   # imports election_night
    tpl = site_shell.fill(tpl, "next")
    assert "__NX_DATA__" in tpl, "page template placeholder missing"
    return tpl.replace("__NX_DATA__", blob)


def main() -> None:
    payload = build()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "next.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                                       encoding="utf-8")
    (OUT_DIR / "next.html").write_text(render(payload), encoding="utf-8")
    g = payload["next"]["groups"]
    print(f"next: polls to {payload['as_of']}; 2026 bloc reaches 61 in {g['bloc_2026']['p61']:.0%}, the government's "
          f"parties with Ra'am in {g['coalition_raam']['p61']:.0%}; wrote output/site/next.html")


if __name__ == "__main__":
    main()
