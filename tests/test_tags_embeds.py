"""Tags across the vault, and notes shown inside others."""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant

from custom_components.notes_vault.edits import EditError
from custom_components.notes_vault.embeds import collect, find_part
from custom_components.notes_vault.insights import async_rename_tag, async_tags
from custom_components.notes_vault.manager import NotesVault
from custom_components.notes_vault.tags import TagError, note_tags, rename_tag
from custom_components.notes_vault.vault import Note, parse_note

NOTE = """\
---
tags: [homelab, Homelab/Docker]
---
#homelab and #homelab/nas, not #homelabs, `#homelab` or [[Note#homelab]].
https://example.org/#homelab #123 (#größe)

```sh
#homelab
```
"""


def test_note_tags() -> None:
    """In the properties and the text, but not in code, links or addresses."""
    assert note_tags(parse_note(NOTE)) == [
        "homelab",
        "Homelab/Docker",
        "homelab/nas",
        "homelabs",
        "größe",
    ]
    assert note_tags(Note({"tags": "a, #b c"}, "")) == ["a", "b", "c"]


def test_rename_tag() -> None:
    """With the nested ones, and nothing else."""
    renamed = rename_tag(parse_note(NOTE), "homelab", "lab")
    assert renamed.frontmatter == {"tags": ["lab", "lab/Docker"]}
    assert renamed.body == parse_note(NOTE).body.replace(
        "#homelab and #homelab/nas", "#lab and #lab/nas"
    )
    assert rename_tag(parse_note(NOTE), "nope", "x") is None
    # Merging two tags leaves one.
    both = Note({"tags": ["Projekt", "Projekte", 5]}, "")
    assert rename_tag(both, "Projekte", "Projekt").frontmatter == {
        "tags": ["Projekt", 5]
    }


async def test_rename_everywhere(
    hass: HomeAssistant, home: dict, manager: NotesVault, vault_dir: Path
) -> None:
    """Only once it's asked for, and never the tags Home Assistant writes."""
    (vault_dir / "A.md").write_text("---\ntags: [projekte]\n---\nx\n")
    (vault_dir / "B.md").write_text("#projekte/haus\n")
    (vault_dir / "Broken.md").write_text("---\na: [\n---\n#projekte\n")
    assert (await async_tags(manager))[0] == {"tag": "projekte", "notes": 2}
    plan = await async_rename_tag(manager, "projekte", "Projekt")
    assert plan == {
        "would_change": ["A.md", "B.md"],
        "invalid_frontmatter": ["Broken.md"],
    }
    assert "projekte" in (vault_dir / "A.md").read_text()
    await async_rename_tag(manager, "projekte", "Projekt", apply=True)
    assert "Projekt" in (vault_dir / "A.md").read_text()
    assert (vault_dir / "B.md").read_text() == "#Projekt/haus\n"
    for old, new in (
        ("Home-Assistant/Device", "x"),
        ("a", "Home-Assistant"),
        ("a", "a/b"),
    ):
        with pytest.raises(EditError):
            await async_rename_tag(manager, old, new)
    with pytest.raises(TagError):
        await async_rename_tag(manager, "a", "b c")


BODY = """\
# Heizung
Intro. ^intro

## Werte: Vorlauf
40 °C

- a
  - b
- c ^item
  - d

Text
over two lines
^below

## Rest
"""


@pytest.mark.parametrize(
    ("part", "expected"),
    [
        ("", BODY.strip()),
        ("Rest", "## Rest"),
        ("Werte Vorlauf", BODY[BODY.index("## Werte") : BODY.index("## Rest")].strip()),
        ("Heizung#Rest", "## Rest"),
        ("Nope#Rest", None),
        ("^intro", "Intro."),
        ("^item", "- c\n  - d"),
        ("^below", "Text\nover two lines"),
        ("^nope", None),
    ],
)
def test_find_part(part: str, expected: str | None) -> None:
    """A section by its headings, a block by its ID."""
    assert find_part(BODY, part) == expected


def test_collect() -> None:
    """Notes in notes, but not a note in itself, nor for ever."""
    notes = {
        "A.md": "![[B]]\n![[A]]\n![[#Part]]\ntext ![[C]]\n```\n![[C]]\n```\n## Part\np",
        "B.md": "b\n![[A]]\n![[C#Nope]]",
        "C.md": "c",
    }
    found = collect(
        notes["A.md"],
        "A.md",
        notes.get,
        lambda n: f"{n}.md" if f"{n}.md" in notes else None,
    )
    assert found == {
        "B": {"path": "B.md", "text": notes["B.md"]},
        "C#Nope": {"path": "C.md", "text": None},
        "#Part": {"path": "A.md", "text": "## Part\np"},
    }


async def test_embeds_come_with_their_links(
    hass: HomeAssistant, home: dict, manager: NotesVault
) -> None:
    """What a shown note links to opens as well."""
    await manager.async_set_file("Net.md", "## VLAN\nSee [[light.kitchen_ceiling]].")
    text = "![[Net#VLAN]]"
    for result in (
        await manager.async_set_file("Mine.md", text),
        await manager.async_set_note(("device", home["device"].id), text),
    ):
        assert result["embeds"]["Net#VLAN"]["text"].startswith("## VLAN")
        assert result["links"]["light.kitchen_ceiling"]["type"] == "entity"
