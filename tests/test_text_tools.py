"""Searching, merging and telling a secret by its form, without Home Assistant."""

from __future__ import annotations

from pathlib import Path

import pytest

from custom_components.notes_vault.guard import SecretError, check_secrets, find_secrets
from custom_components.notes_vault.insights import add_log_entry
from custom_components.notes_vault.merge import merge_chunks, merge_texts
from custom_components.notes_vault.search import Search
from custom_components.notes_vault.vault import Vault

BASE = "# Title\n\n## A\none\n\n## B\ntwo\n\n## C\nthree"


def test_changes_in_different_places_are_merged() -> None:
    """Neither side loses anything."""
    mine = BASE.replace("one", "one, mine")
    theirs = BASE.replace("three", "three, theirs") + "\nfour"
    merged = merge_texts(BASE, mine, theirs)
    assert merged == BASE.replace("one", "one, mine").replace(
        "three", "three, theirs\nfour"
    )


@pytest.mark.parametrize("same", [BASE, BASE.replace("two", "2"), ""])
def test_same_change_is_not_a_conflict(same: str) -> None:
    """Both sides may have done the same thing."""
    assert merge_texts(BASE, same, same) == same


def test_deleting_and_adding_elsewhere() -> None:
    """A section one side deleted stays deleted."""
    mine = BASE.replace("## A\none\n\n", "")
    theirs = BASE + "\nfour"
    assert merge_texts(BASE, mine, theirs) == mine + "\nfour"


def test_changes_in_one_place_are_left_to_the_user() -> None:
    """Only the place itself is in question."""
    mine, theirs = BASE.replace("two", "zwei"), BASE.replace("two", "deux")
    assert merge_texts(BASE, mine, theirs) is None
    chunks = merge_chunks(BASE, mine, theirs)
    assert chunks == [
        {"text": "# Title\n\n## A\none\n\n## B"},
        {"mine": "zwei", "theirs": "deux"},
        {"text": "\n## C\nthree"},
    ]


@pytest.mark.parametrize(
    "text",
    [
        "password: hunter2!x",
        "- **WLAN-Passwort**: `Sommer2024!`",
        "| API-Key | a8f5f167f44f4964e6c998dee827110c |",
        "PIN: 4711",
        "Alarmcode = 123456",
        "token: " + "ghp_" + "a1B2" * 9,
        "eyJhbGciOiJIUzI1NiJ9.eyJpc3MiOiJhYmMxMjMifQ.c2lnbmF0dXJlLXRlc3Q",
        "-----BEGIN OPENSSH PRIVATE KEY-----",
        "mqtt://user:geheim1@10.0.0.2",
        "https://ha.example/api/webhook/a8f5f167f44f4964e6c9",
    ],
)
def test_secrets_are_found(text: str) -> None:
    """In the ways people and assistants write them."""
    assert find_secrets(f"Vorher\n{text}\nNachher")


@pytest.mark.parametrize(
    "text",
    [
        "Passwort: im Passwortmanager",
        "Das Passwort liegt in `/opt/stacks/traefik/.env`",
        "Token: `DESEC_TOKEN` in `/opt/stacks/traefik/.env`",
        "password: !secret mqtt_password",
        "password: ********",
        "api_key: ${API_KEY}",
        "PIN: siehe [[Haus/Codes]]",
        "Pin: GPIO4",
        "Schlüssel: Kellerbrett",
        "token: <dein-token>",
        "https://ha.example/api/webhook/<id>",
        "Port: 8123",
        "Commit 74f4b63c888e008e9b492c277b0f5bf17b883bb0",
        "Seriennummer: 00158D0001A2B3C4",
        "Key: Value",
    ],
)
def test_where_a_secret_is_kept_is_fine(text: str) -> None:
    """That's what is to be written instead."""
    assert not find_secrets(text)


def test_secret_that_was_there_before_does_not_block() -> None:
    """A note the user put one in can still be worked on. The text isn't repeated."""
    old = "PIN: 4711"
    check_secrets(old, f"{old}\nmore")
    with pytest.raises(SecretError) as err:
        check_secrets(old, f"{old}\nPIN: 9922")
    assert "9922" not in str(err.value)


def test_search_order(tmp_path: Path) -> None:
    """The name counts most, then headings, the text, and last the properties."""
    vault = Vault(tmp_path)
    vault.write_text("Küche.md", "Nothing here.")
    vault.write_text("Heading.md", "## Küche\ntext")
    vault.write_text("Text.md", "## Log\nUnd in der Kueche und Küche.")
    vault.write_text("Property.md", "---\narea: Küche\n---\ntext")
    vault.write_text("Views/Küche.md", "Küche")
    find = Search(vault)
    results = find("KUCHE", skip_folders=("Views/",))
    assert [r["path"] for r in results] == [
        "Küche.md",
        "Heading.md",
        "Text.md",
        "Property.md",
    ]
    assert results[2] == {
        "path": "Text.md",
        "snippet": "Und in der Kueche und Küche.",
        "section": "Log",
    }
    assert [r["path"] for r in find("küche", folder="Views", skip_folders=("Views/",))]
    # What changed or went is noticed.
    vault.write_text("Text.md", "Bad")
    vault.delete("Heading.md")
    assert len(find("küche", skip_folders=("Views/",))) == 2


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("", "## Log\n\n- {}: x y"),
        ("Text", "Text\n\n## Log\n\n- {}: x y"),
        (
            "## Replacement log\n- 2020-01-01: a\n\n## Quirks\nb",
            "## Replacement log\n- 2020-01-01: a\n- {}: x y\n\n## Quirks\nb",
        ),
        ("## Logbuch\n\n## B\nb", "## Logbuch\n\n- {}: x y\n\n## B\nb"),
    ],
)
def test_log_entry(body: str, expected: str, freezer) -> None:
    """It goes at the end of the logbook there is, or starts one."""
    freezer.move_to("2026-05-04 12:00:00")
    result = add_log_entry(body, " x\ny ", "Log").rstrip("\n")
    assert result == expected.format("2026-05-04")
