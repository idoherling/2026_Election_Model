"""Model variants for the site's "Choose a model" explorer.

The OFFICIAL forecast is the published one and the site headline. The other
variants are graded alternatives: candidates that narrowly failed the
pre-registered shipping rule (s.46 / s.53 / s.55), a layer switched off, the
simple benchmark pipeline, and placeholders for work in progress. The
explorer shows what each one predicts for 2026 (src/build_variants.py runs
it through the production chain) and how each one scored on the backtest.

A variant is
  id            url-safe key (?model=<id> on the site)
  name / desc   EN and HE; desc is one paragraph of HTML whose claims cite the
                evidence registry (<a class="cite" data-s="ID">, ids from
                data/forecast_sources.json) and the decision log
                (decision-log.html#sNN)
  kind          "bayes": the production chain (bayes_model.project on the
                production posterior -> registration mixture -> official
                central count -> formation) with `flags` applied;
                "simple": the weighted-average benchmark (polling_average +
                simulate), then the same central count and formation
  flags         {module: {ATTRIBUTE: value}}, module attributes of
                bayes_model / government_formation (or simulate,
                registration_scenarios) overridden for the run by
                variant_flags(), which restores them afterwards. A callable
                is called at build time and may return None (= unavailable)
  sections      the dossier sections that grade or define it
  backtest      the graded scores at the eve, D-7 and D-21; see BASIS. A
                horizon or metric with no number on that basis is None, never
                a number from another harness
  status        "official" | "advanced" (the leading alternative) | "previous" (the official model as published
                before its last graded change) | "failed" (graded under the rule,
                did not pass) | "layer" (a shipped layer switched off)
                | "benchmark" | "candidate" (not graded on BASIS yet)

A variant whose flag is not in the code yet is skipped. available() checks with hasattr that every flag is a real module
attribute (stacked reads its weights from bayes_model.ERROR_STACK_WEIGHTS),
so a variant appears on the site by itself once the flag lands, and is
skipped until then.

Adding a variant: append a Variant to VARIANTS (flags as module attributes
that already exist in the code, the dossier section, the EN/HE texts with
their citations, and the backtest rows from the graded run on BASIS), then
run `python src/build_variants.py` (or the pipeline) and rebuild the site.
"""
from __future__ import annotations

import contextlib
import importlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"

# The one scoring basis every backtest number below is on: the official row
# and each variant's row come from the same harness, the same caches, the
# same list mask and the same seeds.
BASIS = {
    "id": "loo50_3seed",
    "technical": ("leave-one-cycle-out harness on the s.50 leave-one-out pollster-scorecard caches "
                  "(CLR latent, ballot-fidelity windows), the shipped list mask (*_fixed), eight "
                  "cycles 2009-2022; eve, D-7 and D-21 each pooled over harness seed offsets "
                  "0/100/200 (s.55 protocol)"),
    "metrics": ["median_mae", "mean_mae", "coverage", "brier", "interval"],
    "horizons": ["eve", "D-7", "D-21"],
}


def _row(median_mae, mean_mae, coverage, brier, interval) -> dict:
    return {"median_mae": median_mae, "mean_mae": mean_mae, "coverage": coverage,
            "brier": brier, "interval": interval}


def _dl(n: int, he: bool = False, first: bool = True) -> str:
    """A decision-log link in the site's house style."""
    if he:
        lab = f"יומן החלטות, ‎§{n}" if first else f"‎§{n}"
    else:
        lab = f"decision log §{n}" if first else f"§{n}"
    return f'<a href="decision-log.html#s{n}" rel="noopener">{lab}</a>'


def _n(x: str) -> str:
    """A number inside Hebrew text, isolated left-to-right."""
    return f'<span class="ltr">{x}</span>'


BASIS["en"] = ("the eight elections of 2009–2022, each forecast again from the polls published "
               "before it, with every parameter estimated on the other seven elections and the "
               "pollster weights graded without it (" + _dl(50) + "), at the eve, a week out and "
               "three weeks out, each the mean of three random seeds (" + _dl(55, first=False)
               + "); every row on the same harness, past polls and lists as the official row")
BASIS["he"] = ("שמונה מערכות הבחירות של 2009–2022. כל אחת נחזתה מחדש לפי הסקרים שפורסמו לפניה, עם "
               "פרמטרים שנאמדו משבע האחרות ומשקלי סוקרים שחושבו בלעדיה ("
               + _dl(50, True)
               + "), ערב הבחירות, שבוע לפני ושלושה שבועות לפני, בממוצע של שלוש הרצות ("
               + _dl(55, True, False)
               + "). כל השורות נבדקו באותה שיטה, עם אותם סקרים ואותן רשימות")


@dataclass(frozen=True)
class Variant:
    id: str
    name_en: str
    name_he: str
    desc_en: str
    desc_he: str
    flags: Any = field(default_factory=dict)   # {module: {ATTR: value}} or a callable
    kind: str = "bayes"
    sections: tuple = ()
    status: str = "failed"
    verdict_en: str = ""
    verdict_he: str = ""
    backtest: dict | None = None
    backtest_src: str = ""

    def resolved_flags(self) -> dict | None:
        """The flags dict, or None when a callable says the variant is not
        available yet."""
        f = self.flags() if callable(self.flags) else self.flags
        return None if f is None else dict(f)


# --- flag handling ----------------------------------------------------------

def _module(name: str):
    return importlib.import_module(name)


def missing_flags(flags: dict) -> list[str]:
    """'module.ATTR' for every flag that is not an attribute in the code."""
    out = []
    for mod, attrs in flags.items():
        m = _module(mod)
        out += [f"{mod}.{a}" for a in attrs if not hasattr(m, a)]
    return out


@contextlib.contextmanager
def variant_flags(flags: dict):
    """Apply {module: {ATTR: value}} for the duration of the block and put
    every attribute back afterwards, also when the block raises. An
    attribute that does not exist raises AttributeError before anything is
    changed (a typo must not create a new, silently unused attribute)."""
    missing = missing_flags(flags or {})
    if missing:
        raise AttributeError(f"not module attributes: {missing}")
    saved = []
    try:
        for mod, attrs in (flags or {}).items():
            m = _module(mod)
            for a, v in attrs.items():
                saved.append((m, a, getattr(m, a)))
                setattr(m, a, v)
        yield
    finally:
        for m, a, v in reversed(saved):
            setattr(m, a, v)


def available(v: Variant) -> tuple[bool, str]:
    """(available, reason). A placeholder whose flag or input does not exist
    yet is skipped, not an error."""
    try:
        flags = v.resolved_flags()
    except Exception as e:   # a malformed weights file and the like
        return False, f"flags not resolvable: {e}"
    if flags is None:
        return False, "input not present"
    miss = missing_flags(flags)
    if miss:
        return False, "flag not in the code: " + ", ".join(miss)
    return True, ""


def _stack_flags() -> dict | None:
    """The s.62 stack at its fitted production weights
    (bayes_model.ERROR_STACK_WEIGHTS). While ERROR_STACK is set the stack owns
    the residual line and the t scaling, so RESID_SPACE "seat" and
    T_UNIT_VAR False, the configuration s.62 graded. None until the stacking
    code exists."""
    import bayes_model as bm
    if not hasattr(bm, "ERROR_STACK_WEIGHTS"):
        return None
    return {"bayes_model": {"ERROR_STACK": dict(bm.ERROR_STACK_WEIGHTS),
                            "RESID_SPACE": "seat", "T_UNIT_VAR": False}}


# --- the registry -----------------------------------------------------------

# The official row is the shipped configuration since 18 Oct (RESID_SPACE
# "seat_fix", s.62.5): s.62.2's Bfix row, three seeds. The pre-fix shipped row
# (RESID_SPACE "seat") is the old_residual variant's, and the reproduction
# gate of s.57.3, s.60.2 and s.62.2.
_OFFICIAL_ROWS = {
    "eve": _row(1.4858, 1.6253, 0.9717, 0.0447, 9.0108),
    "D-7": _row(1.4860, 1.6424, 0.9604, 0.0465, 9.3891),
    "D-21": _row(1.6249, 1.7795, 0.9683, 0.0519, 9.5994),
}
_SEAT_ROWS = {
    "eve": _row(1.4927, 1.6291, 0.9807, 0.0475, 9.2173),
    "D-7": _row(1.4866, 1.6478, 0.9896, 0.0490, 9.3600),
    "D-21": _row(1.6211, 1.7943, 0.9896, 0.0541, 9.6900),
}

VARIANTS: list[Variant] = [
    Variant(
        id="official",
        name_en="Official", name_he="המודל הרשמי",
        status="official", sections=(46, 50, 55, 62),
        desc_en=("The published forecast: every headline number on this page comes from it. A Bayesian "
                 "state-space model of every 2026 poll and CEC filing is projected to election day "
                 "through the election-day shocks measured on eight past elections, mixed over the "
                 "open registration events, and passed through the 3.25% threshold and Bader–Ofer. "
                 "Each graded layer in it passed the pre-registered shipping rule on the "
                 "leave-one-cycle-out backtest <a class=\"cite\" data-s=\"DL-28,DL-46\"></a>; the "
                 "judgment layers the backtest cannot see (the certainty layer, event risk, the "
                 "capacity bounds) are stated as such (" + _dl(55) + "). Since 18 October its "
                 "per-list residual is the corrected line (" + _dl(62, first=False) + "). Its scores "
                 "are the row every alternative is graded against <a class=\"cite\" "
                 "data-s=\"EVAL-F17\"></a>."),
        desc_he=("התחזית שמתפרסמת. כל המספרים הראשיים באתר מגיעים ממנה. מודל סקרים בייסיאני, שמבוסס "
                 "על כל סקרי 2026 ועל כל הדיווחים לוועדת הבחירות, מוסיף את הטעויות של יום הבחירות כפי "
                 "שנמדדו בשמונה מערכות בחירות קודמות, מביא בחשבון פרישות ופסילות שעוד לא הוכרעו, "
                 "ומחשב מנדטים לפי אחוז החסימה ("
                 + _n("3.25%")
                 + ") ושיטת באדר־עופר. כל רכיב שנבדק עמד בכלל שנקבע מראש, בבדיקה שבה כל מערכת בחירות "
                 "נחזית לפי האחרות <a class=\"cite\" data-s=\"DL-28,DL-46\"></a>. הרכיבים שאי אפשר לבדוק "
                 "על העבר (ביטחון המצביעים, הסיכון לאירועים, גבולות הקיבולת) מסומנים כהערכה שלנו ("
                 + _dl(55, True)
                 + "). מאז 18 באוקטובר הטעות הנפרדת לכל רשימה מחושבת לפי הנוסחה המתוקנת ("
                 + _dl(62, True, False)
                 + "). כל חלופה נמדדת מול הציונים של המודל הזה <a class=\"cite\" data-s=\"EVAL-F17\"></a>."),
        verdict_en="Passed the pre-registered rule; published.",
        verdict_he=("עמד בכלל שנקבע מראש. זו התחזית שמתפרסמת."),
        backtest=_OFFICIAL_ROWS,
        backtest_src=("dossier s.62.2 (arm Bfix = RESID_SPACE seat_fix, shipped in s.62.5; three "
                      "seeds); scratch s62/grade.txt arm 'Bfix' and w57/diag arm 'cal_Bfix' "
                      "(identical)"),
    ),
    # the leading alternative (s.61): shown once bayes_model.ERROR_MODEL exists
    Variant(
        id="hierarchical",
        name_en="Advanced hierarchical model", name_he="המודל ההיררכי המתקדם",
        flags={"bayes_model": {"ERROR_MODEL": "hierarchical"}},
        sections=(61,), status="advanced",
        desc_en=("The advanced model. Instead of measuring each election-day error separately and "
                 "stacking the pieces, it fits the whole error record of the eight past elections at "
                 "once as a hierarchical Bayesian model: a bloc error, a haredi family error and a "
                 "Student-t residual whose width grows with the list's size, each estimated with "
                 "its own uncertainty, and it draws 2026's errors from that model's predictive for a "
                 "new election <a class=\"cite\" data-s=\"AGG-F08\"></a>. On the backtest it "
                 "beats the official model on every proper score at every horizon: a lower mean "
                 "error, threshold Brier score and interval score, and a 24–29% better Brier score "
                 "for a Netanyahu-bloc majority <a class=\"cite\" data-s=\"EVAL-F01,EVAL-F02\"></a>. "
                 "It is not the official forecast because it fails two of the pre-registered tests: "
                 "in 2015 it misses a large list's median by one more seat a week and three weeks "
                 "out, and three weeks out its 90% intervals cover 97.5% of results against the "
                 "official 96.8%, further from 90% (" + _dl(61) + "). It puts the correlated bloc "
                 "error at about half the official swing, so it gives either side a majority less "
                 "often."),
        desc_he=("המודל המתקדם. במקום למדוד כל טעות של יום הבחירות בנפרד ולחבר את כולן, הוא לומד בבת "
                 "אחת מכל הטעויות של שמונה מערכות הבחירות הקודמות, כמודל בייסיאני היררכי: טעות של "
                 "הגוש, טעות של המפלגות החרדיות, וטעות נפרדת לכל רשימה (מהתפלגות t) שגדלה עם גודל "
                 "הרשימה. לכל אחת יש אי־ודאות משלה, והטעויות של 2026 מוגרלות כמו למערכת בחירות חדשה "
                 "<a class=\"cite\" data-s=\"AGG-F08\"></a>. בבדיקה על בחירות קודמות הוא טוב מהמודל הרשמי "
                 "בכל ציון תקין ובכל מרחק מהבחירות: הטעות הממוצעת, ציון ברייר של אחוז החסימה וציון "
                 "הטווח נמוכים יותר, וציון ברייר לרוב של גוש נתניהו טוב יותר ב־"
                 + _n("24–29%")
                 + " <a class=\"cite\" data-s=\"EVAL-F01,EVAL-F02\"></a>. הוא לא התחזית הרשמית כי הוא נכשל "
                 "בשניים מהמבחנים שנקבעו מראש: ב־2015 החציון שלו לרשימה גדולה טועה במנדט נוסף שבוע "
                 "ושלושה שבועות לפני הבחירות, ושלושה שבועות לפני הבחירות "
                 + _n("97.5%")
                 + " מהתוצאות נמצאות בתוך טווח ה־90% שלו, לעומת "
                 + _n("96.8%")
                 + " במודל הרשמי, כלומר רחוק יותר מ־90% ("
                 + _dl(61, True)
                 + "). הוא מעריך שהטעות המשותפת לגוש היא כמחצית מזו של המודל הרשמי, ולכן נותן לכל אחד "
                 "מהצדדים סיכוי נמוך יותר לרוב."),
        verdict_en=("Wins every proper score at every horizon; fails the 2015 median fold a week out "
                    "(+0.121) and three weeks out (+0.182), and the three-week coverage test (97.5% "
                    "against 96.8%)."),
        verdict_he=("טוב יותר בכל ציון תקין ובכל מרחק מהבחירות; נכשל בחציון של 2015 שבוע לפני ("
                    + _n("+0.121")
                    + ") ושלושה שבועות לפני ("
                    + _n("+0.182")
                    + "), ובשיעור התוצאות בתוך הטווח שלושה שבועות לפני ("
                    + _n("97.5%")
                    + " לעומת "
                    + _n("96.8%")
                    + ")."),
        backtest={
            "eve": _row(1.5393, 1.6105, 0.9717, 0.0405, 8.6723),
            "D-7": _row(1.4827, 1.6382, 0.9582, 0.0437, 9.0865),
            "D-21": _row(1.6753, 1.7695, 0.9747, 0.0498, 9.2435),
        },
        backtest_src=("dossier s.61.2 (arm H1 against the seat_fix shipped stack, three seeds; its "
                      "shipped rows = the official rows); scratch hier/grade/registered_rows.csv"),
    ),
    Variant(
        id="bw_2022",
        name_en="Blue and White voters: 2022 pattern", name_he="מצביעי כחול לבן כמו ב־2022",
        flags=lambda: {"registration_scenarios": {"FOLD_TRANSFER": dict(
            __import__("registration_scenarios").FOLD_TRANSFER,
            blue_white=list(__import__("registration_scenarios").BW_TRANSFER_2022))}},
        sections=(64,), status="previous",
        desc_en=("The official model with Blue and White's withdrawn vote routed by the list's measured "
                 "2022 pattern, when its absorbed voters went to National Unity (70%) and Yesh Atid (30%): "
                 "60% to Yashar and 25% to Together, the rest staying home. It was the official assumption "
                 "until 20 October, when it was replaced by an editorial judgment that Gantz's last voters "
                 "lean towards a unity government (" + _dl(64) + "). No poll has yet measured where they go."),
        desc_he=("המודל הרשמי, כשהקולות של כחול לבן שפרשה מחולקים לפי מה שקרה ב־2022, כשהמצביעים שלה "
                 "עברו למחנה הממלכתי ("
                 + _n("70%")
                 + ") וליש עתיד ("
                 + _n("30%")
                 + "): "
                 + _n("60%")
                 + " לישר ו־"
                 + _n("25%")
                 + " לביחד, והשאר לא מצביעים. זו הייתה ההנחה הרשמית עד 20 באוקטובר, ואז החלפנו אותה "
                 "בהערכה שהמצביעים האחרונים של גנץ נוטים לממשלת אחדות ("
                 + _dl(64, True)
                 + "). אף סקר עוד לא בדק לאן הם הולכים."),
        verdict_en="Official until 20 October; replaced by an editorial judgment, not by a graded test.",
        verdict_he=("רשמי עד 20 באוקטובר; הוחלף בהחלטת עריכה, לא לפי בדיקה."),
        backtest=_OFFICIAL_ROWS,
        backtest_src=("a 2026 registration judgment the backtest cannot see: its rows are the official "
                      "rows"),
    ),
    Variant(
        id="markets",
        name_en="Model + prediction markets", name_he="המודל עם שוקי ההימורים",
        flags={"market_blend": {"ENABLED": True}},
        sections=(71,), status="candidate",
        desc_en=("The official model reweighted toward the prices of the Polymarket seat markets: the "
                 "seat counts of Likud, Yashar, Together, Shas, Otzma and Yisrael Beytenu, the threshold "
                 "fate of Religious Zionism, Reservists-Economic and Ra'am, the largest list and two bloc "
                 "questions (<a href=\"https://polymarket.com/event/israel-election-likud-of-seats\" "
                 "rel=\"noopener\">Likud seats</a>, <a href=\"https://polymarket.com/event/"
                 "israeli-legislative-election-winner\" rel=\"noopener\">largest list</a>; prices of 23 "
                 "October, 18:47 UTC). For each question the target is a blend of model and market, with "
                 "half weight on markets that traded over $250,000, a quarter on those over $20,000 and "
                 "0.15 on thinner ones; the model's simulated elections are reweighted as little as the "
                 "targets require, so every simulation stays a full 120-seat result. Israeli seat markets "
                 "did not trade in earlier elections, so this cannot be backtested; it is frozen beside "
                 "the official forecast and graded with it after the result (" + _dl(71) + ")."),
        desc_he=("המודל הרשמי, אחרי התאמה חלקית למחירים בשוקי ההימורים של Polymarket: מספר המנדטים של "
                 "הליכוד, ישר, ביחד, ש״ס, עוצמה יהודית וישראל ביתנו, הסיכוי של הציונות הדתית, "
                 "המילואימניקים והכלכלית ורע״ם לעבור את אחוז החסימה, הרשימה הגדולה ביותר ושתי שאלות "
                 "על הגושים (<a href=\"https://polymarket.com/event/israel-election-likud-of-seats\" "
                 "rel=\"noopener\">מנדטים לליכוד</a>, <a "
                 "href=\"https://polymarket.com/event/israeli-legislative-election-winner\" "
                 "rel=\"noopener\">הרשימה הגדולה</a>; מחירים מ־23 באוקטובר, "
                 + _n("18:47")
                 + " UTC). בכל שאלה לוקחים ממוצע משוקלל של המודל והשוק: לשוק יש משקל של חצי אם נסחרו בו "
                 "יותר מ־"
                 + _n("$250,000")
                 + ", רבע אם נסחרו בו יותר מ־"
                 + _n("$20,000")
                 + ", ו־"
                 + _n("0.15")
                 + " אם פחות. המשקל של כל סימולציה משתנה רק במידה הנדרשת, ולכן כל סימולציה היא עדיין "
                 "תוצאה מלאה של 120 מנדטים. בבחירות קודמות לא היו שוקי הימורים על מנדטים בישראל, ולכן "
                 "אי אפשר לבדוק את זה על העבר. הגרסה הזאת ננעלה יחד עם התחזית הרשמית, ותקבל ציון יחד "
                 "איתה אחרי התוצאות ("
                 + _dl(71, True)
                 + ")."),
        verdict_en="Not graded: no earlier Israeli seat markets to test it on; frozen beside the official forecast.",
        verdict_he=("לא נבדק: בבחירות קודמות לא היו שוקי הימורים על מנדטים בישראל. ננעל יחד עם התחזית "
                    "הרשמית."),
        backtest={"eve": None, "D-7": None, "D-21": None},
        backtest_src="none: no seat-count markets traded in the earlier cycles (dossier s.71)",
    ),
    Variant(
        id="old_residual",
        name_en="Old residual line", name_he="המודל לפני התיקון האחרון",
        flags={"bayes_model": {"RESID_SPACE": "seat"}},
        sections=(48, 62), status="previous",
        desc_en=("The official model with the per-list residual line it used until 18 October. "
                 "That line was fitted on the seat errors of eight past elections pooled with a "
                 "colliding index, so the seat leader's anchor was subtracted from every row that "
                 "shared its label; the fitted sd was 1.83 + 0.044 × seats instead of 1.48 + "
                 "0.041 × seats <a class=\"cite\" data-s=\"ERR-F24\"></a>. The corrected line "
                 "passed the rule at every horizon on three seeds and replaced it (" + _dl(48) + ", "
                 + _dl(62, first=False) + "). It is shown so the effect of the fix can be read off."),
        desc_he=("המודל הרשמי עם הנוסחה לטעות של כל רשימה שהייתה בשימוש עד 18 באוקטובר. הנוסחה חושבה "
                 "מהטעויות במנדטים בשמונה מערכות בחירות, אבל בגלל באג באיחוד הנתונים התיקון של הרשימה "
                 "המובילה הופחת גם משורות אחרות עם אותו מספר סידורי. לכן סטיית התקן יצאה "
                 + _n("1.83")
                 + " ועוד "
                 + _n("0.044")
                 + " לכל מנדט של הרשימה, במקום "
                 + _n("1.48")
                 + " ועוד "
                 + _n("0.041")
                 + " <a class=\"cite\" data-s=\"ERR-F24\"></a>. הנוסחה המתוקנת עמדה בכלל בכל מרחק מהבחירות, "
                 "בשלוש הרצות, והחליפה אותה ("
                 + _dl(48, True)
                 + ", "
                 + _dl(62, True, False)
                 + "). המודל מוצג כדי שאפשר יהיה לראות את ההשפעה של התיקון."),
        verdict_en="Published until 18 October; the corrected line passed the rule and replaced it.",
        verdict_he=("פורסם עד 18 באוקטובר; הנוסחה המתוקנת עמדה בכלל והחליפה אותו."),
        backtest=_SEAT_ROWS,
        backtest_src=("dossier s.57.3 / s.60.2 / s.62.2 (the then-shipped row, the reproduction "
                      "gate of all three; three seeds); scratch s62/grade.txt arm 'shipped', "
                      "w57/diag arm 'shipped'"),
    ),
    Variant(
        id="vote_residual",
        name_en="Vote-share residual", name_he="טעות לפי שיעור הקולות",
        flags={"bayes_model": {"RESID_SPACE": "vote"}},
        sections=(48, 57),
        desc_en=("The per-list election-day residual re-estimated on the vote-share errors of the "
                 "lists that ran, instead of their seat errors. In the seat record a list that died "
                 "at the threshold counts as a miss of its whole polled seat count, and the "
                 "projection then applies the threshold again, so each death is counted twice "
                 "<a class=\"cite\" data-s=\"ERR-F22,ERR-F24\"></a>. Graded twice (" + _dl(48)
                 + ", arm B; " + _dl(57, first=False) + ", cal_B): it improves the mean error, the "
                 "threshold Brier score and the interval score at every horizon and moves coverage "
                 "toward 90%, but fails the fold test at the eve, where one-seat median flips on "
                 "large lists (September 2019 on the boundary, 2022 +0.13) count against it."),
        desc_he=("הטעות הנפרדת לכל רשימה ביום הבחירות מחושבת לפי שיעור הקולות של הרשימות שהתמודדו, "
                 "ולא לפי מנדטים. בחישוב לפי מנדטים, רשימה שנפלה מתחת לאחוז החסימה נספרת כטעות של כל "
                 "המנדטים שהיו לה בסקרים, ואחר כך התחזית מפעילה את אחוז החסימה פעם נוספת, כך שכל "
                 "נפילה נספרת פעמיים <a class=\"cite\" data-s=\"ERR-F22,ERR-F24\"></a>. החלופה נבדקה "
                 "פעמיים ("
                 + _dl(48, True)
                 + ", גרסה B; "
                 + _dl(57, True, False)
                 + ", cal_B): היא משפרת את הטעות הממוצעת, את ציון ברייר של אחוז החסימה ואת ציון הטווח "
                 "בכל מרחק מהבחירות, ומקרבת את שיעור התוצאות בתוך הטווח ל־90%. אבל היא נכשלת בבדיקה "
                 "של כל מערכת בחירות בנפרד, ערב הבחירות, כי החציון של רשימות גדולות זז במנדט אחד "
                 "(ספטמבר 2019 על הגבול, 2022 "
                 + _n("+0.13")
                 + ")."),
        verdict_en=("Failed the eve fold test: September 2019 (+0.100, on the boundary) and 2022 "
                    "(+0.128)."),
        verdict_he=("נכשל בבדיקה של כל מערכת בחירות בנפרד, ערב הבחירות: ספטמבר 2019 ("
                    + _n("+0.100")
                    + ", על הגבול) ו־2022 ("
                    + _n("+0.128")
                    + ")."),
        backtest={
            "eve": _row(1.5196, 1.6013, 0.9717, 0.0409, 8.6709),
            "D-7": _row(1.4591, 1.6273, 0.9514, 0.0439, 9.0077),
            "D-21": _row(1.6196, 1.7550, 0.9524, 0.0502, 9.5263),
        },
        backtest_src="dossier s.57.3 (cal_B, three seeds); scratch w57/diag arm 'cal_B'",
    ),
    Variant(
        id="resid_hybrid",
        name_en="Hybrid residual", name_he="טעות משולבת: קולות ומנדטים",
        flags={"bayes_model": {"RESID_SPACE": "hybrid"}},
        sections=(60,),
        desc_en=("The vote-share residual for lists of up to 8 seats only, the residual's own "
                 "small-list group, and the shipped seat-error line for every larger list, so the "
                 "large lists keep their graded width <a class=\"cite\" data-s=\"ERR-F24\"></a>. "
                 "Near the threshold it behaves like the vote-share residual and it wins every "
                 "pooled score a week and three weeks out, but it loses two folds, 2022 at the eve "
                 "(+0.13) and 2021 a week out (+0.12): the seats freed when small lists die land in "
                 "the large lists' medians (" + _dl(60) + ")."),
        desc_he=("הטעות מחושבת לפי שיעור הקולות רק לרשימות של עד 8 מנדטים, ולכל רשימה גדולה יותר לפי "
                 "מנדטים, כמו במודל הרשמי. כך הרשימות הגדולות שומרות על הרוחב שנבדק <a class=\"cite\" "
                 "data-s=\"ERR-F24\"></a>. ליד אחוז החסימה המודל מתנהג כמו הגרסה שלפי שיעור הקולות, "
                 "והוא טוב יותר בכל ציון כולל שבוע ושלושה שבועות לפני הבחירות. אבל הוא מפסיד בשתי "
                 "מערכות בחירות, 2022 ערב הבחירות ("
                 + _n("+0.13")
                 + ") ו־2021 שבוע לפני ("
                 + _n("+0.12")
                 + "): המנדטים שמשתחררים כשרשימות קטנות נופלות עוברים לחציון של הרשימות הגדולות ("
                 + _dl(60, True)
                 + ")."),
        verdict_en=("Failed two folds: 2022 at the eve (+0.128) and 2021 a week out (+0.119); every "
                    "pooled score passed."),
        verdict_he=("נכשל בשתי מערכות בחירות: 2022 ערב הבחירות ("
                    + _n("+0.128")
                    + ") ו־2021 שבוע לפני ("
                    + _n("+0.119")
                    + "); עבר בכל ציון כולל."),
        backtest={
            "eve": _row(1.5111, 1.6000, 0.9717, 0.0410, 8.8149),
            "D-7": _row(1.4607, 1.6250, 0.9769, 0.0439, 8.9701),
            "D-21": _row(1.6181, 1.7535, 0.9678, 0.0503, 9.4421),
        },
        backtest_src="dossier s.60.2 (three seeds); scratch w57/diag60 arm 'resid_hybrid'",
    ),
    Variant(
        id="stacked",
        name_en="Stacked error models", name_he="שילוב של כמה מודלים",
        flags=_stack_flags,
        sections=(62,), status="failed",
        desc_en=("Each simulated election draws its error stack from one of three graded "
                 "alternatives, weighted by Bayesian stacking on the backtest's leave-one-out log "
                 "score: the t-scale fix .302, the vote-share residual .448 and the hybrid "
                 "residual .250 <a class=\"cite\" data-s=\"EVAL-F12\"></a>. The mixture's "
                 "median sits between its components', so the one-seat median flips that failed "
                 "the residual alternatives become ties in every past election. Graded by nested "
                 "leave-one-out <a class=\"cite\" data-s=\"EVAL-F15\"></a>, it loses the "
                 "interval score a week and three weeks out, almost all of it on 2021, and its "
                 "out-of-sample log score is below every component's: eight elections cannot pin "
                 "down the weights (" + _dl(62) + ")."),
        desc_he=("בכל סימולציה הטעויות מוגרלות לפי אחת משלוש חלופות שנבדקו, במשקלים שנקבעו בשיטת "
                 "stacking בייסיאנית לפי ציון הלוג בבחירות קודמות: הגרסה עם תיקון הסולם של התפלגות t "
                 + _n(".302")
                 + ", הגרסה לפי שיעור הקולות "
                 + _n(".448")
                 + " והגרסה המשולבת "
                 + _n(".250")
                 + " <a class=\"cite\" data-s=\"EVAL-F12\"></a>. החציון של השילוב נמצא בין החציונים של שלוש "
                 "החלופות, ולכן השינויים של מנדט אחד שהכשילו אותן הופכים לתיקו בכל מערכת בחירות. "
                 "בבדיקה מחמירה יותר, שבה גם המשקלים נקבעים בלי הבחירות הנבדקות <a class=\"cite\" "
                 "data-s=\"EVAL-F15\"></a>, השילוב מפסיד בציון הטווח שבוע ושלושה שבועות לפני הבחירות, "
                 "כמעט רק בגלל 2021, וציון הלוג שלו נמוך מזה של כל אחת מהחלופות. שמונה מערכות בחירות "
                 "לא מספיקות כדי לקבוע את המשקלים ("
                 + _dl(62, True)
                 + ")."),
        verdict_en=("Failed: the interval score a week out (+0.064) and three weeks out (+0.114); "
                    "every median fold tied."),
        verdict_he=("נכשל בציון הטווח שבוע לפני ("
                    + _n("+0.064")
                    + ") ושלושה שבועות לפני ("
                    + _n("+0.114")
                    + "); תיקו בחציון בכל מערכות הבחירות."),
        backtest={
            "eve": _row(1.4855, 1.6130, 0.9717, 0.0423, 9.0273),
            "D-7": _row(1.4748, 1.6363, 0.9552, 0.0450, 9.4238),
            "D-21": _row(1.6169, 1.7698, 0.9524, 0.0510, 9.8036),
        },
        backtest_src=("dossier s.62.2 (the graded nested-LOO stacked forecast, row 'stack', three "
                      "seeds; production weights = bayes_model.ERROR_STACK_WEIGHTS); scratch "
                      "s62/grade.txt"),
    ),
    Variant(
        id="t_unit_narrow",
        name_en="Narrower shocks", name_he="טווחים צרים יותר",
        # graded (s.48.6) on the residual line before the 18 Oct fix: run on that line
        flags={"bayes_model": {"T_UNIT_VAR": True, "RESID_SCALE": 0.6, "RESID_SPACE": "seat"}},
        sections=(48,),
        desc_en=("Two changes to the width of the election-day shocks. Each Student-t shock is "
                 "scaled to unit variance, so the bloc swing and the sector shocks have the spread "
                 "they were measured at instead of 1.29 times it <a class=\"cite\" "
                 "data-s=\"ERR-F13\"></a>, and the per-list residual is cut to 0.6 of the shipped "
                 "line, the width chosen by nested leave-one-cycle-out <a class=\"cite\" "
                 "data-s=\"EVAL-F15\"></a>. It passed on the first harness, whose pollster weights "
                 "had seen each graded election's final polls; on the leak-free harness its chosen "
                 "width moved from 0.4 to 0.6 and it loses the interval score a week and three "
                 "weeks out beyond the tolerance (" + _dl(48) + "). It was graded on the residual "
                 "line as fitted before the 18 October fix and runs on that line here; the two "
                 "horizons were graded on one seed only, so the scorecard leaves them blank."),
        desc_he=("שני שינויים ברוחב הטעויות של יום הבחירות. הראשון: התזוזה בין הגושים והתזוזות לפי "
                 "מגזר מוגרלות בדיוק בפיזור שנמדד, ולא פי "
                 + _n("1.29")
                 + " ממנו <a class=\"cite\" data-s=\"ERR-F13\"></a>. השני: הטעות הנפרדת לכל רשימה מצטמצמת ל־"
                 + _n("0.6")
                 + " מזו של המודל הרשמי, לפי בדיקה מחמירה שבה גם הרוחב נקבע בלי הבחירות הנבדקות <a "
                 "class=\"cite\" data-s=\"EVAL-F15\"></a>. החלופה עמדה בבדיקה הראשונה, שבה משקלי הסוקרים "
                 "כבר הושפעו מהסקרים האחרונים של הבחירות הנבדקות. אחרי שתיקנו את זה, הרוחב שנבחר עלה "
                 "מ־"
                 + _n("0.4")
                 + " ל־"
                 + _n("0.6")
                 + ", והיא הפסידה בציון הטווח שבוע ושלושה שבועות לפני הבחירות, מעבר לסף המותר ("
                 + _dl(48, True)
                 + "). היא נבדקה עם הנוסחה שלפני התיקון של 18 באוקטובר, וכך היא מוצגת גם כאן. בשני "
                 "המועדים האלה היא נבדקה בהרצה אחת בלבד, ולכן הם ריקים בטבלת הציונים."),
        verdict_en=("Failed on the leak-free harness: the interval score a week out (+0.174) and "
                    "three weeks out (+0.236), beyond the 0.05 tolerance (one seed)."),
        verdict_he=("נכשל בבדיקה המתוקנת: ציון הטווח שבוע לפני ("
                    + _n("+0.174")
                    + ") ושלושה שבועות לפני ("
                    + _n("+0.236")
                    + "), מעבר לסף של "
                    + _n("0.05")
                    + " (הרצה אחת)."),
        backtest={
            "eve": _row(1.5184, 1.6170, 0.9514, 0.0421, 8.8585),
            "D-7": None,    # offset 0 only (s.48.6): not the three-seed basis
            "D-21": None,
        },
        backtest_src=("dossier s.48.6 (arm CA = T_UNIT_VAR + nested width, on the pre-fix seat "
                      "line; eve offsets 0/100/200 on the s.50 caches, its base row = the pre-fix "
                      "shipped eve row); scratch w48loo/summary.csv. D-7 and D-21 exist on offset "
                      "0 only and are left empty"),
    ),
    Variant(
        id="no_trail",
        name_en="No late Likud surge", name_he="בלי הזינוק המאוחר של הליכוד",
        flags={"bayes_model": {"TRAIL_ON": False}},
        sections=(36, 46, 57), status="layer",
        desc_en=("The polls and every other layer as published, without the trailing-Likud layer: "
                 "no late Likud surge when Likud trails or ties the largest list outside its bloc. "
                 "The layer rests on the three cycles in which Likud trailed in the final week "
                 "(2015, April and September 2019), when it beat its final polls by +8.8, +6.8 "
                 "and −0.5 seats, paid mostly by its own bloc's smaller lists <a class=\"cite\" "
                 "data-s=\"DL-36,DYN-F09,ERR-F19\"></a>. It is a layer check, not a candidate: "
                 "switched off, the backtest's median and mean seat errors are worse at every "
                 "horizon, so the layer stays (" + _dl(46) + ", " + _dl(57, first=False) + ")."),
        desc_he=("הסקרים וכל שאר הרכיבים כמו במודל הרשמי, בלי התוספת לליכוד כשהוא מפגר אחרי הרשימה "
                 "הגדולה ביותר מחוץ לגוש או שווה לה. התוספת מבוססת על שלוש מערכות הבחירות שבהן הליכוד "
                 "פיגר בשבוע האחרון (2015, אפריל וספטמבר 2019). ההפרש שלו מהסקרים האחרונים היה "
                 + _n("+8.8")
                 + ", "
                 + _n("+6.8")
                 + " ו־"
                 + _n("−0.5")
                 + " מנדטים, בעיקר על חשבון הרשימות הקטנות בגוש <a class=\"cite\" "
                 "data-s=\"DL-36,DYN-F09,ERR-F19\"></a>. המודל הזה לא מועמד להחליף את הרשמי, אלא בודק "
                 "מה הרכיב תורם: בלעדיו הטעות החציונית והטעות הממוצעת גדולות יותר בכל מרחק מהבחירות, "
                 "ולכן הוא נשאר ("
                 + _dl(46, True)
                 + ", "
                 + _dl(57, True, False)
                 + ")."),
        verdict_en="A shipped layer switched off; worse median and mean error at every horizon.",
        verdict_he=("המודל הרשמי בלי רכיב אחד; הטעות החציונית והממוצעת גדולות יותר בכל מרחק מהבחירות."),
        backtest={
            "eve": _row(1.5657, 1.6688, 0.9604, 0.0505, 9.4144),
            "D-7": _row(1.6205, 1.7240, 0.9490, 0.0509, 9.5894),
            "D-21": _row(1.7345, 1.8456, 0.9683, 0.0514, 9.5424),
        },
        backtest_src=("layer check on the current shipped configuration (RESID_SPACE seat_fix) "
                      "with the s.57.1 runner (every layer as in validate_bayes / validate_horizon, "
                      "s.50 caches, offsets 0/100/200, shipped list mask), gevalt_cond off; its "
                      "shipped rows reproduce the s.62.2 Bfix rows exactly. scratch "
                      "explorer/notrail. The same check on the pre-fix line is s.57.1's "
                      "(w57/diag no_trail); s.46's is on the pre-s.50 harness"),
    ),
    Variant(
        id="simple_average",
        name_en="Simple poll average", name_he="ממוצע סקרים פשוט",
        kind="simple", sections=(23,), status="benchmark",
        desc_en=("The benchmark: each firm's latest poll averaged with weights for recency, sample "
                 "size, the firm's graded accuracy and a discount for related firms "
                 "<a class=\"cite\" data-s=\"DL-23,AGG-F11\"></a>, corrected for house effects and "
                 "trend, then a correlated-error simulation through the same seat law. It reads the "
                 "published seat tables only, not the CEC filings, and has no registration "
                 "mixture, certainty layer or late-surge layers. It is run here on the polls "
                 "fielded since filing day (9 September), when the ballot was fixed; the file it "
                 "last wrote predates the ballot. Its own backtest is a different harness, so the "
                 "scorecard leaves it blank (" + _dl(28) + ")."),
        desc_he=("משמש להשוואה: ממוצע משוקלל של הסקר האחרון של כל מכון, לפי מועד הסקר, גודל המדגם, "
                 "הדיוק של המכון בעבר ומשקל נמוך יותר למכונים קשורים <a class=\"cite\" "
                 "data-s=\"DL-23,AGG-F11\"></a>, אחרי תיקון להטיות המכונים ולמגמה. ממנו יוצאות "
                 "סימולציות עם טעויות מתואמות ואותו חישוב מנדטים. הוא משתמש רק בטבלאות המנדטים "
                 "שפורסמו ולא בדיווחים לוועדת הבחירות, ואין בו פרישות ופסילות, ביטחון המצביעים או "
                 "זינוק מאוחר. כאן הוא מחושב מסקרים שנערכו מאז הגשת הרשימות (9 בספטמבר), כשכבר היה "
                 "ידוע מי מתמודד; הקובץ האחרון ששמר בעצמו מוקדם מזה. הוא נבדק על העבר במערך אחר, ולכן "
                 "השורה שלו בטבלת הציונים ריקה ("
                 + _dl(28, True)
                 + ")."),
        verdict_en="Benchmark; graded on its own harness (validate_model.py), not on this basis.",
        verdict_he=("משמש להשוואה; נבדק במערך נפרד (validate_model.py), לא בבדיקה הזאת."),
        backtest={"eve": None, "D-7": None, "D-21": None},
        backtest_src=("none on the official basis: the simple pipeline's retro-validation "
                      "(validate_model.py, model_validation.csv) is a different harness"),
    ),
]

BY_ID = {v.id: v for v in VARIANTS}


def get(vid: str) -> Variant:
    return BY_ID[vid]


def cited_ids(v: Variant) -> set[str]:
    """Every registry id the variant's texts cite."""
    import re
    out = set()
    for txt in (v.desc_en, v.desc_he):
        for attr in re.findall(r'data-s="([^"]+)"', txt):
            out |= {x.strip() for x in attr.split(",") if x.strip()}
    return out


def dl_sections(v: Variant) -> set[int]:
    import re
    return {int(n) for txt in (v.desc_en, v.desc_he)
            for n in re.findall(r'decision-log\.html#s(\d+)', txt)}
