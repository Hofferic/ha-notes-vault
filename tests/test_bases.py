"""Obsidian Bases, worked out here: the language, the views and the tools on top."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.notes_vault.bases import DEFAULT_BASES, render_view
from custom_components.notes_vault.expressions import (
    ExpressionError,
    Link,
    Scope,
    Url,
    as_text,
    evaluate,
    parse,
)
from custom_components.notes_vault.insights import async_base, async_query
from custom_components.notes_vault.manager import NotesVault
from custom_components.notes_vault.queries import (
    Files,
    for_assistant,
    load_base,
    run_view,
)
from custom_components.notes_vault.vault import Vault, link_names

NOW = datetime(2026, 5, 4, 12, 30, 15)


@pytest.fixture
def files(tmp_path: Path) -> Files:
    """Write a few notes about books."""
    vault = Vault(tmp_path)
    vault.write_text(
        "Books/Dune.md",
        "---\nauthor: '[[Frank Herbert]]'\nprice: 9.5\npages: 600\nread: true\n"
        "tags: [book/scifi]\ndue: 2026-06-01\nurl: https://example.org\n"
        "topics: [sand, worms]\n---\n#classic and [[Emma]]\n",
    )
    vault.write_text(
        "Books/Emma.md", "---\nprice: 10\npages: 400\ntags: [book]\n---\nJane.\n"
    )
    vault.write_text("Frank Herbert.md", "---\nborn: 1920\n---\n")
    vault.write_text("Note 10.md", "")
    vault.write_text("Note 9.md", "")
    return _files(vault)


def _files(vault: Vault) -> Files:
    names = link_names([p.removesuffix(".md") for p in vault.iter_markdown()])
    return Files(vault, lambda t: f"{names[t]}.md" if t in names else None)


def _work_out(files: Files, text: str, path: str = "Books/Dune.md") -> Any:
    this = files.find("Frank Herbert.md")
    scope = Scope(
        file=files.find(path),
        this=this,
        formulas={"cost": parse("price * 2"), "loop": parse("formula.loop + 1")},
        find=files.find,
        resolve=files.resolve,
        now=NOW,
    )
    return evaluate(parse(text), scope)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Operators.
        ("1 + 2 * 3 - 4 / 2", 5),
        ("(1 + 2) * -3", -9),
        ("7 % 4", 3),
        ("1 / 0", None),
        ("!false && (1 > 2 || 'a' < 'b')", True),
        ("price == 9.5 && read != false", True),
        ("missing == null", True),
        ("missing != true", True),
        ("missing > 1", False),
        ("'a' + 1 + true", "a1true"),
        # Properties.
        ("note.price", 9.5),
        ('note["price"]', 9.5),
        ("formula.cost", 19.0),
        ("topics.length", 2),
        ("topics[1]", "worms"),
        ("missing.asFile().properties.x", None),
        # Links.
        ("author == link('Frank Herbert')", True),
        ("author == this", True),
        ("author.asFile().properties.born", 1920),
        ("list(author).contains(this)", True),
        ("file.hasLink('Emma')", True),
        ("file.hasLink(this)", True),
        ("link('Emma').linksTo(file)", False),
        ("this.born", 1920),
        ("this.file.name", "Frank Herbert.md"),
        # Files.
        ("file.name", "Dune.md"),
        ("file.basename + '.' + file.ext", "Dune.md"),
        ("file.folder", "Books"),
        ("file.hasTag('book')", True),
        ("file.hasTag('nope', '#CLASSIC')", True),
        ("file.hasTag('boo')", False),
        ("file.inFolder('Books')", True),
        ("file.inFolder('Boo')", False),
        ("file.hasProperty('price')", True),
        # Text.
        ("'Hello'.lower().contains('ell')", True),
        ("'hello'.containsAll('h', 'x')", False),
        ("'hello'.containsAny('x', 'e')", True),
        ("'a:b:c'.replace(/:/, '-')", "a-b:c"),
        ("'a:b:c'.replace(/:/g, '-')", "a-b-c"),
        (r"'John Smith'.replace(/(\w+) (\w+)/, '$2, $1')", "Smith, John"),
        ("'a,b,c,d'.split(',', 3)", ["a", "b", "c"]),
        ("'hello world'.title()", "Hello World"),
        ("'hello'.slice(1, 4)", "ell"),
        ("'123'.repeat(2)", "123123"),
        # Numbers.
        ("(2.5).round()", 3),
        ("(2.3333).round(2)", 2.33),
        ("(3.14159).toFixed(2)", "3.14"),
        ("number('3.4')", 3.4),
        ("max(1, 3, 2) - min(4, 2)", 1),
        # Lists.
        ("[1,2,3,4].filter(value > 2)", [3, 4]),
        ("[1,2].map(value + index)", [1, 3]),
        ("[1,2,3].reduce(acc + value, 0)", 6),
        ("[1,[2,3]].flat().join('-')", "1-2-3"),
        ("[3,1,2,1].unique().sort()", [1, 2, 3]),
        ("[].isEmpty()", True),
        # Dates.
        ("now().format('YYYY-MM-DD HH:mm')", "2026-05-04 12:30"),
        ("today() + '1M'", datetime(2026, 6, 4)),
        ("date('2024-01-31') + '1 month'", datetime(2024, 2, 29)),
        ("due > now() && due - '30d' < now()", True),
        ("(due - today()).days", 28),
        ("(now() - '3 days').relative()", "3 days ago"),
        ("due.year", 2026),
        # Other.
        ("if(read, 'yes', 'no')", "yes"),
        ("if(missing, 1)", None),
        ("'x'.isType('string')", True),
        ("(123).toString()", "123"),
    ],
)
def test_expressions(files: Files, text: str, expected: Any) -> None:
    """The examples from Obsidian's documentation, and what the views here use."""
    result = _work_out(files, text)
    assert result == expected
    assert isinstance(result, bool) is isinstance(expected, bool)


def test_values_that_are_links(files: Files) -> None:
    """They keep where they go and what they're called."""
    assert _work_out(files, "author") == Link("Frank Herbert", "Frank Herbert.md")
    assert as_text(_work_out(files, "file.asLink('D')")) == "D"
    assert _work_out(files, "url") == Url("https://example.org")
    assert _work_out(files, "file.tags") == ["#book/scifi", "#classic"]
    assert for_assistant(_work_out(files, "[author, due]")) == [
        "[[Frank Herbert]]",
        "2026-06-01",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "1 +",
        "(1",
        "a b",
        "nope()",
        "'a'.nope()",
        "price.lower()",
        "formula.loop",
        "/(a+)+$/",
        "/[/",
        "'a'.repeat(1000000)",
        "date('2024-01-01') + '99999999999 days'",
        "(" * 200 + "1" + ")" * 200,
        "__import__('os')",
        "@",
        "'open",
    ],
)
def test_bad_expressions(files: Files, text: str) -> None:
    """Refused with a reason. None of it reaches Python."""
    with pytest.raises(ExpressionError):
        _work_out(files, text)


def test_nothing_of_python_shows(files: Files) -> None:
    """Names with underscores are properties that aren't there, like any other."""
    assert _work_out(files, "file.__class__") is None
    assert _work_out(files, "'a'.__class__.__mro__") is None


def test_endless_work_is_stopped(files: Files) -> None:
    """Lists in lists in lists could go on for hours."""
    text = "x".join(["[1,2,3,4,5,6,7,8,9,10].map("] * 1)
    nested = text * 8 + "1" + ")" * 8
    with pytest.raises(ExpressionError, match="too long"):
        _work_out(files, nested)


BOOKS = """
filters:
  or:
    - file.hasTag("book")
    - not:
        - file.inFolder("Books")
        - file.name.startsWith("Note")
formulas:
  title: file.asLink(if(name, name, file.basename))
properties:
  note.pages: {displayName: Pages}
summaries:
  mine: values.mean().round(1)
views:
  - type: table
    name: All
    order: [file.name, price, pages, formula.title]
    sort: [{property: price, direction: DESC}]
    summaries: {price: Average, pages: mine}
  - type: cards
    name: Tagged
    filters: file.hasTag("book")
    groupBy: {property: read, direction: ASC}
    limit: 1
"""


def test_view(files: Files) -> None:
    """Filters, order, columns, summaries, groups and limits."""
    base = load_base(BOOKS)
    view = run_view(files, base)
    assert view["views"] == ["All", "Tagged"]
    assert [c["name"] for c in view["columns"]] == ["Name", "price", "Pages", "title"]
    (group,) = view["groups"]
    # What has no price comes last, whichever way it's sorted.
    assert [r["path"] for r in group["rows"]] == [
        "Books/Emma.md",
        "Books/Dune.md",
        "Frank Herbert.md",
    ]
    assert [s["value"] for s in group["summaries"]] == [9.75, 500]
    tagged = run_view(files, base, "Tagged")
    assert (tagged["total"], tagged["shown"]) == (2, 1)
    assert tagged["groups"][0]["value"] is True
    with pytest.raises(ExpressionError, match="Views: All, Tagged"):
        run_view(files, base, "Nope")


def test_numbers_in_names_sort_by_size(files: Files) -> None:
    """As in Obsidian: 9 before 10."""
    base = load_base("filters: file.name.startsWith('Note')")
    (group,) = run_view(files, base)["groups"]
    assert [r["path"] for r in group["rows"]] == ["Note 9.md", "Note 10.md"]


def test_one_bad_cell_leaves_the_rest(files: Files) -> None:
    """A formula that fits most notes is still of use."""
    base = load_base(
        "formulas: {f: price.lower()}\nviews: [{type: table, order: [formula.f, pages]}]"
    )
    rows = run_view(files, base)["groups"][0]["rows"]
    dune = next(r for r in rows if r["path"].endswith("Dune.md"))
    assert "error" in dune["cells"][0]
    assert dune["cells"][1] == 600


@pytest.mark.parametrize(
    "text",
    ["views: 1", "a: [", "filters: {nor: [a]}", "formulas: {a: '1 +'}", "- a"],
)
def test_bad_bases(text: str) -> None:
    """Refused before anything is run."""
    with pytest.raises(ExpressionError):
        load_base(text)


@pytest.mark.parametrize("name", DEFAULT_BASES)
async def test_every_view_that_ships_works(
    hass: HomeAssistant, home: dict, manager: NotesVault, name: str
) -> None:
    """None has a mistake in a filter or a formula."""
    path = f"Home Assistant/Bases/{name}"
    first = await async_base(
        manager, path, this="Home Assistant/Bases/Rooms/Kitchen.md"
    )
    for view in first["views"]:
        result = await async_base(
            manager, path, view, this="Home Assistant/Bases/Rooms/Kitchen.md"
        )
        cells = [c for g in result["groups"] for r in g["rows"] for c in r["cells"]]
        assert not [c for c in cells if isinstance(c, dict) and "error" in c]


async def test_views_show_the_house(
    hass: HomeAssistant, home: dict, manager: NotesVault, vault_dir: Path
) -> None:
    """The room page knows its room, and the user's notes are their own."""
    room = await async_base(
        manager, "Room.base", "Devices", this="Home Assistant/Bases/Rooms/Kitchen.md"
    )
    assert room["path"] == "Home Assistant/Bases/Room.base"
    assert [r["path"] for g in room["groups"] for r in g["rows"]] == [
        "Home Assistant/Devices/Ceiling lamp.md"
    ]
    (vault_dir / "Mine.md").write_text("x")
    mine = await async_base(manager, "Recently changed", "Your own notes")
    assert [r["path"] for g in mine["groups"] for r in g["rows"]] == ["Mine.md"]


async def test_device_with_a_battery(
    hass: HomeAssistant, home: dict, manager: NotesVault
) -> None:
    """The sensor is diagnostic and has no note. The device says it all the same."""
    from homeassistant.helpers import entity_registry as er  # noqa: PLC0415

    before = await async_base(manager, "Batteries")
    assert before["total"] == 0
    er.async_get(hass).async_update_entity(
        home["diag"].entity_id, device_class="battery"
    )
    await manager.async_sync()
    after = await async_base(manager, "Batteries")
    assert [r["path"] for g in after["groups"] for r in g["rows"]] == [
        "Home Assistant/Devices/Ceiling lamp.md"
    ]


async def test_query(hass: HomeAssistant, home: dict, manager: NotesVault) -> None:
    """The same language, without a file for it."""
    result = await async_query(
        manager,
        where='ha_type == "device" && area == link("Kitchen")',
        show=["name", "area", "entities.length"],
    )
    assert result == {
        "total": 1,
        "notes": [
            {
                "path": "Home Assistant/Devices/Ceiling lamp.md",
                "name": "Ceiling lamp",
                "area": "[[Home Assistant/Areas/Kitchen|Kitchen]]",
                "entities.length": 1,
            }
        ],
    }


def test_apostrophe_in_the_folder_name() -> None:
    """It ends up inside YAML inside an expression."""
    text = render_view(
        DEFAULT_BASES["Recently changed.base"],
        bases="Eric's/Bases",
        templates="Eric's/Templates",
        index="Eric's/Index.md",
        views=["Eric's/Rooms.md"],
    )
    load_base(text)


def test_modified_time(files: Files, tmp_path: Path) -> None:
    """The time in a listing is what a view sorts by."""
    old = (datetime.now() - timedelta(days=30)).timestamp()
    os.utime(tmp_path / "Note 9.md", (old, old))
    recent = _files(Vault(tmp_path))
    base = load_base("filters: file.mtime > now() - '1 week'")
    assert run_view(recent, base)["total"] == 4
