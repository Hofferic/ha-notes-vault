"""Finding notes by their words, the ones most likely meant first.

Imports nothing from Home Assistant.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from .edits import parse_sections
from .vault import KnownNote, Vault, VaultError, link_target

_SNIPPET = 200


def fold(text: str) -> str:
    """Drop case and accents, so "kuche" finds "Küche". Line breaks stay."""
    text = text.casefold()
    if text.isascii():
        return text
    plain = unicodedata.normalize("NFKD", text)
    return "".join(c for c in plain if not unicodedata.combining(c))


@dataclass(slots=True)
class _Folded:
    """What is searched of a note, kept while the note doesn't change."""

    stamp: tuple[float, int, int]
    title: str
    headings: str
    body: str
    rest: str


class Search:
    """Searches one vault."""

    def __init__(self, vault: Vault) -> None:
        """Start with nothing read."""
        self._vault = vault
        self._folded: dict[str, _Folded] = {}

    def _fold(self, path: str, known: KnownNote) -> _Folded:
        found = self._folded.get(path)
        if found is None or found.stamp != known.stamp:
            note = known.note
            aliases = note.frontmatter.get("aliases")
            names = [
                PurePosixPath(link_target(path)).name,
                str(note.frontmatter.get("name") or ""),
                *(map(str, aliases) if isinstance(aliases, list) else ()),
            ]
            found = _Folded(
                known.stamp,
                fold("\n".join(names)),
                fold("\n".join(s.title for s in parse_sections(note.body))),
                fold(note.body),
                fold(f"{path}\n{known.text}"),
            )
            self._folded[path] = found
        return found

    def __call__(
        self,
        query: str,
        *,
        limit: int = 20,
        folder: str = "",
        skip: frozenset[str] = frozenset(),
        skip_folders: tuple[str, ...] = (),
    ) -> list[dict[str, Any]]:
        """Return the notes that have every word, in their path or text. Blocks.

        A name counts for more than a heading, a heading for more than the text, and
        the text for more than the properties, which name every related thing. The
        `skip_folders` are left out unless `folder` is in one of them.
        """
        words = list(dict.fromkeys(fold(query).split()))
        if not words:
            return []
        phrase = " ".join(words)
        inside = f"{Vault.normalize(folder)}/"
        hidden = tuple(f for f in skip_folders if not inside.startswith(f))
        files = self._vault.markdown_files(folder)
        if not Vault.normalize(folder):
            for gone in set(self._folded).difference(e.path for e in files):
                self._folded.pop(gone, None)
        hits: list[tuple[int, str, KnownNote]] = []
        for entry in files:
            path = entry.path
            if path in skip or path.startswith(hidden):
                continue
            try:
                known = self._vault.known(entry)
            except (OSError, VaultError):
                continue
            text = self._fold(path, known)
            if not all(w in text.rest for w in words):
                continue
            score = sum(
                (8 if w in text.title else 0)
                + (4 if w in text.headings else 0)
                + (2 if w in text.body else 0)
                for w in words
            )
            if len(words) > 1:
                score += (8 if phrase in text.title else 0) + (
                    4 if phrase in text.body else 0
                )
            hits.append((score, path, known))
        hits.sort(key=lambda hit: (-hit[0], hit[1]))
        return [self._describe(path, known, words) for _, path, known in hits[:limit]]

    @staticmethod
    def _describe(path: str, known: KnownNote, words: list[str]) -> dict[str, Any]:
        """Say where in a note the words are."""
        result: dict[str, Any] = {"path": path, "snippet": ""}
        body = known.note.body
        for text in (body, known.text):
            best, at, start = 0, 0, 0
            for line in text.splitlines(keepends=True):
                folded = fold(line)
                if (count := sum(w in folded for w in words)) > best:
                    best, start = count, at
                    result["snippet"] = line.strip()[:_SNIPPET]
                at += len(line)
            if not best:
                continue
            if text is body:
                around = [s for s in parse_sections(body) if s.start <= start < s.end]
                if around:
                    result["section"] = around[-1].path
            break
        return result
