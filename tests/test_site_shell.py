"""The parts every page of the site shares (src/site_shell.py): the header with the
election switch, the menus, and the three states (forecast, result, next election)
that the ballot board and the coalition builder show on two pages."""
from __future__ import annotations

import json
import re

import pytest

import site_shell

PAGES = sorted(site_shell.PAGES)


@pytest.fixture(scope="module")
def pages() -> dict:
    return {p: (site_shell.OUT_DIR / f"{p}.html").read_text(encoding="utf-8") for p in PAGES}


@pytest.fixture(scope="module")
def states() -> dict:
    return site_shell.elections()


@pytest.mark.parametrize("page", PAGES)
def test_page_carries_the_current_shell(pages, page):
    html = pages[page]
    assert "__SHELL_" not in html
    assert site_shell.header(page) in html, "stale: rebuild this page"
    assert site_shell.footer(page) in html, "stale: rebuild this page"
    assert (site_shell.SITE / "shared.css").read_text(encoding="utf-8").strip() in html
    assert html.lower().startswith("<!doctype html>")


@pytest.mark.parametrize("page", PAGES)
def test_header_marks_where_the_reader_is(page):
    era, item = site_shell.PAGES[page]
    head = site_shell.header(page)
    assert re.findall(r'data-era="(\w+)" aria-current="true"', head) == ([era] if era else [])
    # a page for both elections carries both menus, and shows the one ?e= asks for
    menus = 2 if page in site_shell.BOTH else 1
    assert re.findall(r'data-nav="(\w+)" aria-current="page"', head) == ([item] * menus if item else [])


@pytest.mark.parametrize("page", sorted(site_shell.PAGES))
def test_the_header_buttons_are_switched_on(pages, page):
    """The language and theme buttons are empty until a page's script fills them (KM.controls(), or the page's own)."""
    own = pages[page].rsplit("<script>", 1)[1]
    assert "KM.controls()" in own or re.search(r"""(?:\$|getElementById)\(["']langbtn["']\)""", pages[page]), page


def test_every_menu_address_leads_to_a_view(pages):
    for era in site_shell.NAV.values():
        for key, _, _, href in era:
            file, _, hash_ = href.partition("#")
            file, _, query = file.partition("?")
            html = pages[file[:-len(".html")]]
            assert query == ("e=next" if era is site_shell.NAV["next"] and file in site_shell.BOTH.values() else ""), href
            if file in site_shell.OWN.values():
                assert re.search(rf'data-pg="{key}"', html), href
            assert not hash_ or file in site_shell.OWN.values() or f'id="{hash_}"' in html, href


def test_states_agree_with_the_payloads(states):
    for name, s in states["states"].items():
        assert sum(v[0] for v in s["lists"].values()) == 120, name
        assert set(s["lists"]) <= set(states["lists"]), name
    card = json.loads((site_shell.OUT_DIR / "scorecard.json").read_text(encoding="utf-8"))
    won = {n: v[0] for n, v in states["states"]["result"]["lists"].items() if v[0]}
    assert won == {n: v for n, v in card["result"]["seats"].items() if v}


def test_the_board_adds_up_to_the_blocs_it_names(states):
    for name in ("forecast", "result", "next"):
        s = states["states"][name]
        for bloc in ("nb", "anti", "arab"):
            total = sum(v[0] for n, v in s["lists"].items() if states["lists"][n]["bloc"] == bloc)
            assert total == s["blocs"][bloc][0], (name, bloc)


@pytest.mark.parametrize("page", sorted({**site_shell.OWN, **site_shell.BOTH}))
def test_page_embeds_the_current_states(pages, states, page):
    data = json.dumps(states, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    assert data in pages[page], f"stale: rebuild {page}.html"
