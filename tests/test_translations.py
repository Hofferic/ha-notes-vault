"""What the UI says in German goes with what it says in English."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).parent.parent
COMPONENT = ROOT / "custom_components" / "notes_vault"
PLACEHOLDER = re.compile(r"\{\w+\}")


def _flat(value: Any, path: str = "") -> dict[str, str]:
    if isinstance(value, str):
        return {path: value}
    return {
        k: v
        for key, item in value.items()
        for k, v in _flat(item, f"{path}/{key}").items()
    }


def _panel_texts() -> dict[str, str]:
    script = (COMPONENT / "frontend/notes-vault.js").read_text()
    table = script[script.index("\n  de: {") : script.index("\n  },\n};")]
    pairs = re.findall(
        r'^    ("(?:[^"\\]|\\.)*"): ("(?:[^"\\]|\\.)*"),$', table, re.MULTILINE
    )
    return {json.loads(a): json.loads(b) for a, b in pairs}


def test_integration_texts() -> None:
    """German has no text English lost, and fills in the same values."""
    english = _flat(json.loads((COMPONENT / "strings.json").read_text()))
    german = _flat(json.loads((COMPONENT / "translations/de.json").read_text()))
    assert not german.keys() - english.keys()
    for key, text in german.items():
        assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(english[key]))


def test_panel_texts_have_the_same_values() -> None:
    """A name that's off would show up as it is, braces and all."""
    for english, german in _panel_texts().items():
        assert PLACEHOLDER.findall(english) == PLACEHOLDER.findall(german), english


@pytest.mark.parametrize(
    "source",
    [
        COMPONENT / "frontend/notes-vault.js",
        *sorted((ROOT / "frontend-src").glob("*.js")),
    ],
    ids=lambda path: path.name,
)
def test_panel_says_everything_in_german(source: Path) -> None:
    """Every text that's asked for has a translation."""
    asked = re.findall(
        r'(?:\bt|_button\("\w+",) ?\(?("(?:[^"\\]|\\.)*")', source.read_text()
    )
    missing = {json.loads(text) for text in asked} - _panel_texts().keys()
    assert not missing
