"""Changing part of a note, and refusing changes to a version that is gone."""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from custom_components.notes_vault.const import CONF_REQUIRE_HASH, DOMAIN
from custom_components.notes_vault.edits import (
    EditError,
    HashRequiredError,
    apply_edits,
    content_hash,
    outline,
    read_section,
)
from custom_components.notes_vault.manager import NotesVault
from custom_components.notes_vault.vault import StaleError

LAMP = "light.kitchen_ceiling"
NOTE = """\
Intro.

## Settings
- a: 1

### Night
- b: 2

## Log
- 2026-01-01: installed

```sh
# not a heading
```

## Other
### Night
Dark.
"""


async def _call(hass: HomeAssistant, service: str, **data):
    return await hass.services.async_call(
        DOMAIN, service, data, blocking=True, return_response=True
    )


def _hash(section: str, text: str = NOTE) -> str:
    return next(s["hash"] for s in outline(text) if s["section"] == section)


def test_outline_ignores_code() -> None:
    """Sections go by their path, and a comment in a script isn't one."""
    assert [s["section"] for s in outline(NOTE)] == [
        "Settings",
        "Settings > Night",
        "Log",
        "Other",
        "Other > Night",
    ]


@pytest.mark.parametrize(
    ("edit", "before", "after"),
    [
        # A list goes on without a gap, ahead of the subsection.
        (
            {"op": "append", "section": "Settings", "content": "- c: 3"},
            "- a: 1\n\n### Night",
            "- a: 1\n- c: 3\n\n### Night",
        ),
        (
            {"op": "append", "section": "## Settings", "content": "Text."},
            "- a: 1\n\n### Night",
            "- a: 1\n\nText.\n\n### Night",
        ),
        (
            {"op": "prepend", "section": "Other > Night", "content": "Very."},
            "### Night\nDark.\n",
            "### Night\n\nVery.\n\nDark.\n",
        ),
        (
            {"op": "insert_before", "section": "Log", "content": "## New\nx"},
            "- b: 2\n\n## Log",
            "- b: 2\n\n## New\nx\n\n## Log",
        ),
        (
            {"op": "insert_after", "section": "Settings", "content": "## New\nx"},
            "- b: 2\n\n## Log",
            "- b: 2\n\n## New\nx\n\n## Log",
        ),
        (
            {"op": "replace_text", "old_text": "a: 1", "new_text": "a: $1\\1"},
            "a: 1",
            "a: $1\\1",
        ),
        (
            {
                "op": "replace_text",
                "section": "Other",
                "old_text": "Night",
                "new_text": "Day",
            },
            "### Night\nDark",
            "### Day\nDark",
        ),
        ({"op": "append", "content": "End."}, "Dark.\n", "Dark.\n\nEnd.\n"),
        ({"op": "prepend", "content": "Top."}, "Intro.", "Top.\n\nIntro."),
        (
            {
                "op": "replace_section",
                "section": "Other > Night",
                "content": "Light.",
                "expected_hash": _hash("Other > Night"),
            },
            "### Night\nDark.\n",
            "### Night\n\nLight.\n",
        ),
        (
            {
                "op": "delete_section",
                "section": "Settings",
                "expected_hash": _hash("Settings"),
            },
            "## Settings\n- a: 1\n\n### Night\n- b: 2\n\n",
            "",
        ),
    ],
)
def test_edit_changes_only_its_part(edit: dict, before: str, after: str) -> None:
    """Everything else in the note stays as it is, to the letter."""
    assert before in NOTE
    assert apply_edits(NOTE, [edit]) == NOTE.replace(before, after, 1)


def test_repeated_heading_is_not_written_twice() -> None:
    """Assistants tend to send the heading along with the section."""
    edit = {
        "op": "replace_section",
        "section": "Log",
        "content": "## Log\n- new",
        "expected_hash": _hash("Log"),
    }
    assert apply_edits(NOTE, [edit]).count("## Log") == 1


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        ({"op": "append", "section": "Night", "content": "x"}, "Other > Night"),
        ({"op": "append", "section": "Nope", "content": "x"}, "Sections in this note"),
        ({"op": "append", "section": "Log"}, "needs 'content'"),
        ({"op": "replace_text", "old_text": "zz", "new_text": ""}, "isn't in"),
        ({"op": "replace_text", "old_text": "- ", "new_text": ""}, "times"),
        ({"op": "explode"}, "Unknown 'op'"),
    ],
)
def test_unclear_edit_is_refused(edit: dict, message: str) -> None:
    """Nothing is guessed, and the text says what to do instead."""
    with pytest.raises(EditError, match=message):
        apply_edits(NOTE, [edit])


def test_section_hash() -> None:
    """Throwing a section away takes the hash of what's in it now."""
    edit = {"op": "delete_section", "section": "Log"}
    with pytest.raises(HashRequiredError):
        apply_edits(NOTE, [edit])
    with pytest.raises(StaleError):
        apply_edits(NOTE, [{**edit, "expected_hash": _hash("Settings")}])
    # A change to another section doesn't get in the way.
    elsewhere = NOTE.replace("Dark.", "Bright.")
    result = apply_edits(elsewhere, [{**edit, "expected_hash": _hash("Log")}])
    assert "installed" not in result
    assert "Bright." in result


def test_hashes_are_from_before_the_edits() -> None:
    """The caller only read the note once, whatever it does to it in one go."""
    result = apply_edits(
        NOTE,
        [
            {"op": "append", "section": "Log", "content": "x"},
            {
                "op": "replace_section",
                "section": "Log",
                "content": "y",
                "expected_hash": _hash("Log"),
            },
        ],
    )
    assert "## Log\n\ny\n\n## Other" in result


def test_read_section() -> None:
    """A section comes with its heading and what's below it."""
    assert read_section(NOTE, "Other") == "## Other\n### Night\nDark."


async def test_replacing_takes_the_current_hash(
    hass: HomeAssistant, home: dict, manager: NotesVault
) -> None:
    """The first note is free. After that, only who read the latest may replace it."""
    first = await _call(hass, "set_note", entity_id=LAMP, note="One.")
    with pytest.raises(ServiceValidationError, match="Read it first"):
        await _call(hass, "set_note", entity_id=LAMP, note="Two.")
    # Adding to it loses nothing.
    await _call(hass, "set_note", entity_id=LAMP, note="More.", append=True)
    with pytest.raises(ServiceValidationError, match="changed since you read it"):
        await _call(
            hass,
            "set_note",
            entity_id=LAMP,
            note="Two.",
            expected_hash=first["hash"],
        )
    now = await _call(hass, "get_note", entity_id=LAMP)
    assert now["note"] == "One.\n\nMore."
    done = await _call(
        hass, "set_note", entity_id=LAMP, note="Two.", expected_hash=now["hash"]
    )
    assert done["note"] == "Two."


async def test_properties_from_home_assistant_keep_the_hash(
    hass: HomeAssistant, home: dict, manager: NotesVault, vault_dir: Path
) -> None:
    """A sync rewriting the frontmatter isn't a change to the note."""
    first = await _call(hass, "set_note", entity_id=LAMP, note="One.")
    path = vault_dir / first["path"]
    path.write_text(path.read_text().replace("---\n", "---\nmine: 1\n", 1))
    now = await _call(hass, "get_note", entity_id=LAMP)
    assert now["hash"] == first["hash"]
    assert now["mtime"] != first["mtime"]


async def test_files_take_the_hash_too(
    hass: HomeAssistant, manager: NotesVault, vault_dir: Path
) -> None:
    """The same goes for write_file and delete_file."""
    await _call(hass, "write_file", path="Net.md", content="VLAN 10\n")
    read = await _call(hass, "read_file", path="Net.md")
    (vault_dir / "Net.md").write_text("VLAN 20\n")
    for data in ({}, {"expected_hash": read["hash"]}):
        with pytest.raises(ServiceValidationError):
            await _call(hass, "write_file", path="Net.md", content="x", **data)
    with pytest.raises(ServiceValidationError, match="changed"):
        await hass.services.async_call(
            DOMAIN,
            "delete_file",
            {"path": "Net.md", "expected_hash": read["hash"]},
            blocking=True,
        )
    assert (vault_dir / "Net.md").read_text() == "VLAN 20\n"


async def test_edit_note(
    hass: HomeAssistant, home: dict, manager: NotesVault, vault_dir: Path
) -> None:
    """Sections and properties change, the frontmatter stays, and all or nothing."""
    path = "Projects/Garden.md"
    text = "---\ntags: [garden]\nhost: a\n---\n" + NOTE
    await _call(hass, "write_file", path=path, content=text)
    result = await _call(
        hass,
        "edit_note",
        path=path,
        edits=[{"op": "append", "section": "Log", "content": "Done."}],
        properties={"host": None, "port": 80},
    )
    read = await manager.async_get_file(path)
    assert read["hash"] == result["hash"]
    assert read["frontmatter"] == {"tags": ["garden"], "port": 80}
    assert "Done.\n\n## Other" in read["note"]

    before = (vault_dir / path).read_text()
    with pytest.raises(ServiceValidationError, match="Edit 2 of 2"):
        await _call(
            hass,
            "edit_note",
            path=path,
            edits=[
                {"op": "append", "content": "x"},
                {"op": "append", "section": "Nope", "content": "x"},
            ],
        )
    assert (vault_dir / path).read_text() == before


async def test_edit_fills_in_a_template(
    hass: HomeAssistant, home: dict, manager: NotesVault
) -> None:
    """A note still holding its template has sections to fill in."""
    device = home["device"].id
    empty = await _call(hass, "get_note", device_id=device)
    assert empty["note"] == ""
    section = outline(empty["template"]["body"])[0]["section"]
    await _call(
        hass,
        "edit_note",
        device_id=device,
        edits=[{"op": "append", "section": section, "content": "Here."}],
        expected_hash=empty["hash"],
    )
    note = (await _call(hass, "get_note", device_id=device))["note"]
    assert "Here." in note
    assert len(outline(note)) == len(outline(empty["template"]["body"]))


async def test_managed_properties_are_refused(
    hass: HomeAssistant, home: dict, manager: NotesVault
) -> None:
    """Home Assistant would write them back anyway."""
    with pytest.raises(ServiceValidationError, match="entity_id"):
        await _call(
            hass, "edit_note", entity_id=LAMP, properties={"entity_id": "light.x"}
        )


async def test_unknown_change_does_not_create_a_file(
    hass: HomeAssistant, manager: NotesVault, vault_dir: Path
) -> None:
    """Changing a section of a note that isn't there is a mistake."""
    with pytest.raises(ServiceValidationError):
        await _call(
            hass,
            "edit_note",
            path="Typo.md",
            edits=[{"op": "append", "section": "Log", "content": "x"}],
        )
    assert not (vault_dir / "Typo.md").exists()


def test_hash_ignores_the_blank_lines_around() -> None:
    """They're dropped on saving, so they can't make a note look changed."""
    assert content_hash("a\n") == content_hash("\na")
    assert content_hash("a") != content_hash("b")


@pytest.mark.parametrize("options", [{CONF_REQUIRE_HASH: False}])
async def test_protection_can_be_turned_off(
    hass: HomeAssistant, manager: NotesVault
) -> None:
    """For an automation that writes a report without reading the last one."""
    await _call(hass, "write_file", path="Report.md", content="1")
    await _call(hass, "write_file", path="Report.md", content="2")
