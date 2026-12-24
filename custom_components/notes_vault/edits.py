"""Changing part of a note, and telling whether it's still the note that was read.

An assistant that rewrites a whole note to change one line can lose what someone else
wrote in the meantime, and has to repeat everything it didn't mean to touch. Here it
names the part instead: a section by its heading, or a piece of text. Imports nothing
from Home Assistant.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .vault import StaleError, VaultError

#: Between the headings that lead to a section: "Heating > Settings".
PATH_SEPARATOR = " > "

_HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")
#: A line that carries on from the one above it: a list item or a table row.
_ROW = re.compile(r"\s*(?:[-*+]\s|\d+[.)]\s|\|)")

OP_REPLACE_TEXT = "replace_text"
OP_APPEND = "append"
OP_PREPEND = "prepend"
OP_REPLACE_SECTION = "replace_section"
OP_DELETE_SECTION = "delete_section"
OP_INSERT_BEFORE = "insert_before"
OP_INSERT_AFTER = "insert_after"
OPERATIONS = (
    OP_REPLACE_TEXT,
    OP_APPEND,
    OP_PREPEND,
    OP_REPLACE_SECTION,
    OP_DELETE_SECTION,
    OP_INSERT_BEFORE,
    OP_INSERT_AFTER,
)
#: These leave everything there is in the note.
ADDING = frozenset({OP_APPEND, OP_PREPEND, OP_INSERT_BEFORE, OP_INSERT_AFTER})
#: These throw away text the caller doesn't repeat, so they must show they know it.
_NEEDS_HASH = frozenset({OP_REPLACE_SECTION, OP_DELETE_SECTION})


class EditError(VaultError):
    """An edit doesn't fit the note. The text says why, for whoever asked for it."""


class HashRequiredError(VaultError):
    """Something would be overwritten without the hash of what was read."""


def content_hash(text: str) -> str:
    """Return a short fingerprint of a text, whatever blank lines surround it."""
    data = text.strip("\r\n").encode("utf-8", "surrogatepass")
    return hashlib.sha256(data).hexdigest()[:16]


@dataclass(slots=True, frozen=True)
class Section:
    """A heading with everything below it, as positions in the text."""

    title: str
    #: The headings that lead to it, itself included.
    path: str
    level: int
    start: int
    #: Where the text under the heading starts.
    body: int
    #: Where its first subsection starts, or `end` if it has none.
    own_end: int
    end: int


def parse_sections(text: str) -> list[Section]:
    """Find the headings outside code blocks, in order."""
    found: list[tuple[int, str, int, int]] = []
    fence = ""
    at = 0
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if match := _FENCE.match(bare):
            mark, rest = match.groups()
            if not fence:
                # A backtick after the mark makes it inline code.
                if mark[0] == "~" or "`" not in rest:
                    fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence) and not rest.strip():
                fence = ""
        elif not fence and (match := _HEADING.match(bare)):
            title = (match[2] or "").strip()
            found.append((len(match[1]), title, at, at + len(line)))
        at += len(line)
    sections: list[Section] = []
    above: list[tuple[int, str]] = []
    for i, (level, title, start, body) in enumerate(found):
        above = [a for a in above if a[0] < level] + [(level, title)]
        following = found[i + 1 :]
        end = next((s for lvl, _, s, _ in following if lvl <= level), len(text))
        own_end = min(following[0][2], end) if following else end
        path = PATH_SEPARATOR.join(t for _, t in above)
        sections.append(Section(title, path, level, start, body, own_end, end))
    return sections


def outline(text: str) -> list[dict[str, Any]]:
    """List the sections, with the hash that replacing or deleting one asks for."""
    return [
        {
            "section": s.path,
            "level": s.level,
            "hash": content_hash(text[s.start : s.end]),
        }
        for s in parse_sections(text)
    ]


def find_section(text: str, wanted: str) -> Section:
    """Return the one section of that name, or of that path of headings."""
    name = wanted.strip()
    sections = parse_sections(text)
    matches = [s for s in sections if s.path == name]
    if not matches:
        # The heading as it's written in the note works too: "## Settings".
        title = re.sub(r"^#{1,6}\s+", "", name)
        matches = [s for s in sections if title in (s.title, s.path)]
    if len(matches) == 1:
        return matches[0]
    if matches:
        paths = ", ".join(repr(s.path) for s in matches)
        if len({s.path for s in matches}) < len(matches):
            raise EditError(
                f"There are {len(matches)} sections called {name!r} with the same "
                f"headings above them ({paths}). Use {OP_REPLACE_TEXT} instead."
            )
        raise EditError(
            f"{name!r} could be any of these sections: {paths}. Give the whole path."
        )
    known = ", ".join(repr(s.path) for s in sections) or "none"
    raise EditError(f"There is no section {name!r}. Sections in this note: {known}.")


def read_section(text: str, wanted: str) -> str:
    """Return one section, heading and subsections included."""
    section = find_section(text, wanted)
    return text[section.start : section.end].strip("\r\n")


def _join(before: str, content: str, after: str) -> str:
    """Put a block between two texts, a blank line apart unless a list goes on."""
    before = before.rstrip()
    after = after.lstrip("\r\n")
    content = content.strip("\r\n")
    result = before
    for part in (content, after):
        if not part.strip():
            continue
        if not result:
            result = part
            continue
        above, below = result.rsplit("\n", 1)[-1], part.split("\n", 1)[0]
        tight = _ROW.match(above) and _ROW.match(below)
        result += ("\n" if tight else "\n\n") + part
    return result.rstrip("\r\n") + "\n" if result.strip() else ""


def append_to_section(text: str, section: Section, content: str) -> str:
    """Add to the end of a section's own text, ahead of its subsections."""
    return _join(text[: section.own_end], content, text[section.own_end :])


def _required(edit: Mapping[str, Any], key: str) -> str:
    value = edit.get(key)
    if not isinstance(value, str) or not value.strip():
        raise EditError(f"{edit['op']} needs {key!r}.")
    return value


def _replace_text(text: str, edit: Mapping[str, Any]) -> str:
    old = edit.get("old_text")
    new = edit.get("new_text")
    if not old or new is None:
        raise EditError(f"{OP_REPLACE_TEXT} needs 'old_text' and 'new_text'.")
    start, end = 0, len(text)
    where = "the note"
    if wanted := edit.get("section"):
        section = find_section(text, wanted)
        start, end = section.start, section.end
        where = f"section {section.path!r}"
    part = text[start:end]
    # A piece that overlaps itself counts too: either place could be meant.
    count = len(re.findall(f"(?={re.escape(old)})", part))
    if count == 0:
        raise EditError(
            f"'old_text' isn't in {where}. It must match exactly. Read the note again: "
            "it may have changed."
        )
    if count > 1:
        raise EditError(
            f"'old_text' is in {where} {count} times. Include more of the text around "
            "it, or name the section."
        )
    return text[:start] + part.replace(old, new, 1) + text[end:]


def _apply(text: str, edit: Mapping[str, Any], *, known: bool) -> str:
    op = edit.get("op")
    if op not in OPERATIONS:
        raise EditError(f"Unknown 'op' {op!r}. Use one of: {', '.join(OPERATIONS)}.")
    if op == OP_REPLACE_TEXT:
        return _replace_text(text, edit)
    if op in (OP_APPEND, OP_PREPEND) and not edit.get("section"):
        content = _required(edit, "content")
        return _join(text, content, "") if op == OP_APPEND else _join("", content, text)

    section = find_section(text, _required(edit, "section"))
    whole = text[section.start : section.end]
    if op in _NEEDS_HASH:
        expected = edit.get("expected_hash")
        if expected and expected != content_hash(whole):
            raise StaleError(section.path)
        if not expected and not known:
            raise HashRequiredError(section.path)
    if op == OP_DELETE_SECTION:
        return _join(text[: section.start], "", text[section.end :])
    if op == OP_INSERT_BEFORE:
        content = _required(edit, "content")
        return _join(text[: section.start], content, text[section.start :])
    if op == OP_INSERT_AFTER:
        content = _required(edit, "content")
        return _join(text[: section.end], content, text[section.end :])
    if op == OP_APPEND:
        return append_to_section(text, section, _required(edit, "content"))
    if op == OP_PREPEND:
        content = _required(edit, "content")
        return _join(text[: section.body], content, text[section.body :])
    # Only what's under the heading: repeating the heading doesn't write it twice.
    content = _required(edit, "content").strip("\r\n")
    first, _, rest = content.partition("\n")
    if first.strip() == text[section.start : section.body].strip():
        content = rest
    return _join(text[: section.body], content, text[section.end :])


def apply_edits(
    text: str, edits: Sequence[Mapping[str, Any]], *, known: bool = False
) -> str:
    """Apply edits in order and return the new text. Any that fails fails them all.

    `known` says the caller already proved which version of the whole note it read.
    Otherwise replacing or deleting a section takes that section's own hash, which
    leaves the rest of the note free to change in the meantime. Hashes are those of
    the note before any of the edits.
    """
    if not edits:
        raise EditError("There are no edits.")
    before = {}
    for section in parse_sections(text):
        digest = content_hash(text[section.start : section.end])
        before.setdefault(section.path, digest)
    result = text
    for number, edit in enumerate(edits, 1):
        try:
            proven = known
            expected = edit.get("expected_hash")
            if expected and edit.get("op") in _NEEDS_HASH and result != text:
                # An earlier edit of the same call may have changed the section.
                path = find_section(result, _required(edit, "section")).path
                if before.get(path) == expected:
                    proven, edit = True, {**edit, "expected_hash": None}
            result = _apply(result, edit, known=proven)
        except EditError as err:
            if len(edits) == 1:
                raise
            raise EditError(f"Edit {number} of {len(edits)}: {err}") from err
    return result
