"""Showing one note inside another: `![[Note]]`, `![[Note#Section]]`, `![[Note#^id]]`.

Imports nothing from Home Assistant.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Protocol

from .edits import parse_sections
from .vault import MARKDOWN_SUFFIX, Vault, VaultError

#: An embed on a line of its own, which is where a note can be put in.
EMBED = re.compile(r"(?m)^[ \t]*!\[\[([^\]\n]+)\]\][ \t]*$")
_CODE = re.compile(r"(?ms)^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1[`~]*\s*$|\Z)")
_BLOCK_ID = re.compile(r"(?:^|\s)\^([A-Za-z0-9-]+)[ \t]*$")
_ITEM = re.compile(r"([ \t]*)(?:[-*+]|\d+[.)])[ \t]")

#: Notes in notes in notes, and characters of all of them.
MAX_DEPTH = 3
MAX_CHARS = 60_000


class HasVault(Protocol):
    """What reading a note takes of the manager."""

    vault: Vault


def split_target(target: str) -> tuple[str, str, str]:
    """Split what an embed says into the note, the part of it and the label."""
    link, _, label = target.partition("|")
    name, _, part = link.removesuffix("\\").partition("#")
    return name.strip(), part.strip(), label.strip()


def find_block(body: str, block_id: str) -> str | None:
    """Return the paragraph or list item with an ID, without the ID."""
    lines = body.split("\n")
    for at, line in enumerate(lines):
        match = _BLOCK_ID.search(line)
        if not match or match[1].casefold() != block_id.casefold():
            continue
        text = line[: match.start()].rstrip()
        if item := _ITEM.match(line):
            # An item with what's indented below it.
            deeper = re.compile(rf"{re.escape(item[1])}[ \t]+\S")
            end = at + 1
            while end < len(lines) and deeper.match(lines[end]):
                end += 1
            return "\n".join([text, *lines[at + 1 : end]])
        start = at if text else at - 1
        if not text:
            # On a line of its own it belongs to the block above.
            while start > 0 and not lines[start].strip():
                start -= 1
        while (
            start > 0
            and lines[start - 1].strip()
            and not _ITEM.match(lines[start])
            and not lines[start - 1].startswith("#")
        ):
            start -= 1
        above = lines[start:at]
        return "\n".join([*above, text] if text else above).strip("\n")
    return None


def find_part(body: str, part: str) -> str | None:
    """Return the section or block an embed names, or the whole text for no part."""
    if not part:
        return body.strip("\n")
    if part.startswith("^"):
        return find_block(body, part[1:])

    # Obsidian drops from a link what it can't hold.
    def plain(text: str) -> str:
        return " ".join(re.sub(r"[#|^:%\[\]\\]", " ", text).casefold().split())

    wanted = [plain(title) for title in part.split("#") if title.strip()]
    above: list[tuple[int, str]] = []
    for section in parse_sections(body):
        above = [a for a in above if a[0] < section.level]
        above.append((section.level, plain(section.title)))
        titles = [title for _, title in above]
        if titles[-1] != wanted[-1]:
            continue
        path = iter(titles)
        if all(title in path for title in wanted):
            return body[section.start : section.end].strip("\n")
    return None


def collect(
    body: str,
    path: str,
    read: Callable[[str], str | None],
    resolve: Callable[[str], str | None],
) -> dict[str, dict[str, str | None]]:
    """Return what the embeds in a text show, and those in what they show.

    By what's between the brackets: the `path` of the note and the `text`, which is
    None for a part that isn't there. An embed of a note in itself is left out.
    """
    found: dict[str, dict[str, str | None]] = {}
    room = MAX_CHARS

    def add(text: str, inside: tuple[str, ...]) -> None:
        nonlocal room
        plain = _CODE.sub("", text)
        for match in EMBED.finditer(plain):
            target = match[1]
            name, part, _ = split_target(target)
            if target in found:
                continue
            # No name means a part of the note itself.
            where = resolve(name) if name else inside[-1]
            if not where or not where.endswith(MARKDOWN_SUFFIX):
                continue
            if where in inside and not part:
                continue
            source = read(where)
            shown = find_part(source, part) if source is not None else None
            if shown is not None and len(shown) > room:
                continue
            room -= len(shown or "")
            found[target] = {"path": where, "text": shown}
            if shown and len(inside) < MAX_DEPTH:
                add(shown, (*inside, where))

    add(body, (path,))
    return found


def read_embeds(
    manager: HasVault, path: str, body: str, names: dict[str, str]
) -> dict[str, dict[str, str | None]]:
    """Return the notes shown inside a text. Runs in the executor."""
    if "![[" not in body:
        return {}

    def read(where: str) -> str | None:
        try:
            note = manager.vault.known(manager.vault.stat(where)).note
        except (OSError, VaultError):
            return None
        return note.body

    def resolve(name: str) -> str | None:
        found = names.get(name.removesuffix(MARKDOWN_SUFFIX))
        return found + MARKDOWN_SUFFIX if found else None

    return collect(body, path, read, resolve)


def texts_with(body: str, embeds: Mapping[str, Mapping[str, str | None]]) -> list[str]:
    """Return a text and those shown in it, for finding the links in all of them."""
    return [body, *(embed["text"] or "" for embed in embeds.values())]
