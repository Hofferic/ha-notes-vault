"""Bringing two changes to the same note together.

Compares both with the version they started from, line by line, as Git does. Imports
nothing from Home Assistant.
"""

from __future__ import annotations

from collections.abc import Iterator
from difflib import SequenceMatcher


def _matches(old: list[str], new: list[str]) -> list[tuple[int, int, int]]:
    return [
        tuple(block)
        for block in SequenceMatcher(
            None, old, new, autojunk=False
        ).get_matching_blocks()
    ]


def _anchors(
    base: list[str], mine: list[str], theirs: list[str]
) -> Iterator[tuple[int, int, int, int]]:
    """Yield the stretches all three have: where in each, and how long."""
    ours, others = _matches(base, mine), _matches(base, theirs)
    i = j = 0
    while i < len(ours) and j < len(others):
        base_a, new_a, len_a = ours[i]
        base_b, new_b, len_b = others[j]
        start, end = max(base_a, base_b), min(base_a + len_a, base_b + len_b)
        if start < end:
            yield start, new_a + start - base_a, new_b + start - base_b, end - start
        if base_a + len_a < base_b + len_b:
            i += 1
        else:
            j += 1
    yield len(base), len(mine), len(theirs), 0


def merge_chunks(base: str, mine: str, theirs: str) -> list[dict[str, str]]:
    """Merge into pieces: `{"text"}` is settled, `{"mine", "theirs"}` is not.

    Two changes with no untouched line in between count as one place, since which goes
    first isn't clear either.
    """
    lines = [text.split("\n") for text in (base, mine, theirs)]
    chunks: list[dict[str, str]] = []
    settled: list[str] = []

    def flush() -> None:
        if settled:
            chunks.append({"text": "\n".join(settled)})
            settled.clear()

    at_base = at_mine = at_theirs = 0
    for in_base, in_mine, in_theirs, size in _anchors(*lines):
        old = lines[0][at_base:in_base]
        ours = lines[1][at_mine:in_mine]
        others = lines[2][at_theirs:in_theirs]
        if others in (ours, old):
            settled += ours
        elif ours == old:
            settled += others
        else:
            flush()
            chunks.append({"mine": "\n".join(ours), "theirs": "\n".join(others)})
        settled += lines[0][in_base : in_base + size]
        at_base, at_mine, at_theirs = in_base + size, in_mine + size, in_theirs + size
    flush()
    return chunks


def merge_texts(base: str, mine: str, theirs: str) -> str | None:
    """Return both changes in one text, or None if they're in the same place."""
    chunks = merge_chunks(base, mine, theirs)
    if any("mine" in chunk for chunk in chunks):
        return None
    return "\n".join(chunk["text"] for chunk in chunks)
