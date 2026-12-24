"""The tags of notes, in their properties and in their text.

Imports nothing from Home Assistant.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from .vault import Note, VaultError

#: Code, where a # is a comment or a colour, and addresses, where it's an anchor.
_NOT_TEXT = re.compile(
    r"(?ms)^ {0,3}(?P<fence>`{3,}|~{3,}).*?(?:^ {0,3}(?P=fence)[`~]*\s*$|\Z)"
    r"|`[^`\n]*`|\[\[[^\]\n]*\]\]|\]\([^)\n]*\)|\bhttps?://\S+"
)
_TAG = re.compile(r"(?<![\w/#&])#([\w/-]*[^\W\d][\w/-]*)")
_NAME = re.compile(r"[\w/-]*[^\W\d][\w/-]*")


#: Every tag the generator writes lives under this, and is rewritten on each sync.
TAG_ROOT = "Home-Assistant"
#: Written by versions before 0.1.0 and removed on sync.
_LEGACY_TAG_ROOT = "ha/"


def is_generated_tag(tag: Any) -> bool:
    """Return whether the generator owns a tag, which it writes afresh on a sync."""
    return isinstance(tag, str) and (
        tag == TAG_ROOT or tag.startswith((f"{TAG_ROOT}/", _LEGACY_TAG_ROOT))
    )


class TagError(VaultError):
    """That isn't a tag. The text says why."""


def clean_tag(tag: str) -> str:
    """Return a tag without its #, if it can be one."""
    name = tag.strip().removeprefix("#").strip("/")
    if not _NAME.fullmatch(name) or "//" in name:
        raise TagError(
            f"{tag!r} can't be a tag: letters, numbers, _, - and / only, and not "
            "just numbers."
        )
    return name


def _listed(value: Any) -> list[str]:
    """Return the tags in a property, however they're written."""
    if isinstance(value, str):
        value = re.split(r"[,\s]+", value)
    if not isinstance(value, list):
        return []
    return [str(tag).removeprefix("#").strip("/") for tag in value if tag]


def _text_tags(body: str) -> list[str]:
    plain = _NOT_TEXT.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), body)
    return [tag.strip("/") for tag in _TAG.findall(plain)]


def note_tags(note: Note) -> list[str]:
    """Return the tags of a note, each once."""
    found: dict[str, str] = {}
    for key in ("tags", "tag"):
        for tag in _listed(note.frontmatter.get(key)):
            found.setdefault(tag.casefold(), tag)
    for tag in _text_tags(note.body):
        found.setdefault(tag.casefold(), tag)
    return list(found.values())


def has_tag(tags: Iterable[str], wanted: str) -> bool:
    """Return whether a tag is among them, itself or as the start of a nested one."""
    name = wanted.strip().removeprefix("#").strip("/").casefold()
    return any(f"{tag.casefold()}/".startswith(f"{name}/") for tag in tags)


def rename_tag(note: Note, old: str, new: str) -> Note | None:
    """Return a note with a tag renamed, nested ones along with it. None if it hasn't it."""

    def renamed(tag: str) -> str:
        bare = tag.removeprefix("#")
        if not has_tag([bare], old):
            return tag
        return tag[: len(tag) - len(bare)] + new + bare[len(old) :]

    frontmatter = dict(note.frontmatter)
    for key in ("tags", "tag"):
        value = frontmatter.get(key)
        if isinstance(value, list):
            # The new name can be there already.
            changed = dict.fromkeys(
                renamed(tag) if isinstance(tag, str) else tag for tag in value
            )
            if list(changed) != value:
                frontmatter[key] = list(changed)
        elif isinstance(value, str):
            frontmatter[key] = "".join(
                part if not part.strip(", \t") else renamed(part)
                for part in re.split(r"([,\s]+)", value)
            )

    pieces: list[str] = []
    at = 0

    def text(part: str) -> str:
        return _TAG.sub(lambda m: f"#{renamed(m[1])}", part)

    for match in _NOT_TEXT.finditer(note.body):
        pieces += [text(note.body[at : match.start()]), match[0]]
        at = match.end()
    pieces.append(text(note.body[at:]))
    body = "".join(pieces)
    if body == note.body and frontmatter == note.frontmatter:
        return None
    return Note(frontmatter, body, note.valid, note.raw)
