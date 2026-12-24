"""Running Obsidian Bases: which notes a view has, and what it says about them.

Imports nothing from Home Assistant. Everything here reads the vault, so it goes
through the executor.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from datetime import datetime
from pathlib import PurePosixPath
from statistics import median, pstdev
from typing import Any

import yaml

from .expressions import (
    Duration,
    ExpressionError,
    Image,
    Link,
    Node,
    Scope,
    Url,
    as_text,
    equal,
    evaluate,
    parse,
    sort_key,
    wrap,
)
from .tags import has_tag, note_tags
from .vault import (
    MARKDOWN_SUFFIX,
    FileInfo,
    KnownNote,
    Note,
    Vault,
    VaultError,
    link_target,
)

BASE_SUFFIX = ".base"
#: Rows one answer holds. A view can say less, but not more.
MAX_ROWS = 2000
_FILE_NAMES = {
    "file.name": "Name",
    "file.basename": "Name",
    "file.path": "Path",
    "file.folder": "Folder",
    "file.ext": "Extension",
    "file.size": "Size",
    "file.mtime": "Changed",
    "file.ctime": "Created",
    "file.tags": "Tags",
    "file.links": "Links",
    "file.backlinks": "Backlinks",
}
_EMPTY = Note({}, "")


class Files:
    """The files of a vault, as they are for one query."""

    def __init__(self, vault: Vault, resolve: Callable[[str], str | None]) -> None:
        """List them. `resolve` finds the note a link means."""
        self._vault = vault
        self._resolve = resolve
        self.infos = {info.path: info for info in vault.walk()}
        self._files: dict[str, VaultFile] = {}
        self._backlinks: dict[str, set[str]] | None = None

    def find(self, path: str) -> VaultFile | None:
        """Return the file at a path."""
        if path not in self.infos:
            return None
        if path not in self._files:
            self._files[path] = VaultFile(self, self.infos[path])
        return self._files[path]

    def __iter__(self) -> Iterator[VaultFile]:
        """Go over all of them."""
        for path in self.infos:
            if file := self.find(path):
                yield file

    def resolve(self, target: str) -> str | None:
        """Return the path of the file a link means."""
        return self._resolve(target) or (target if target in self.infos else None)

    def known(self, info: FileInfo) -> KnownNote | None:
        """Return the text of a note, or None for any other file."""
        if not info.path.endswith(MARKDOWN_SUFFIX):
            return None
        try:
            return self._vault.known(info)
        except (OSError, VaultError):
            return None

    def created(self, path: str) -> datetime | None:
        """Return the time closest to a file's creation that the disk knows."""
        try:
            stat = self._vault.resolve(path).stat()
        except (OSError, VaultError):
            return None
        return datetime.fromtimestamp(min(stat.st_ctime, stat.st_mtime))

    def backlinks(self, path: str) -> list[str]:
        """Return the files that link to one."""
        if self._backlinks is None:
            self._backlinks = {}
            for file in self:
                for target in file.linked:
                    self._backlinks.setdefault(target, set()).add(file.path)
        return sorted(self._backlinks.get(path, ()))


class VaultFile:
    """One file, as formulas see it."""

    __slots__ = ("_files", "_info", "_linked", "_note", "_tags", "path")

    def __init__(self, files: Files, info: FileInfo) -> None:
        """Wrap a listed file. It's read once something asks for what's in it."""
        self.path = info.path
        self._files = files
        self._info = info
        self._note: Note | None = None
        self._tags: list[str] | None = None
        self._linked: frozenset[str] | None = None

    @property
    def note(self) -> Note:
        """The note in it, which is empty for other files."""
        if self._note is None:
            known = self._files.known(self._info)
            self._note = known.note if known else _EMPTY
        return self._note

    @property
    def linked(self) -> frozenset[str]:
        """Where its links go, as paths."""
        if self._linked is None:
            known = self._files.known(self._info)
            found = map(self._files.resolve, known.links if known else ())
            self._linked = frozenset(path for path in found if path)
        return self._linked

    @property
    def tags(self) -> list[str]:
        """Its tags, without the #."""
        if self._tags is None:
            self._tags = note_tags(self.note)
        return self._tags

    def property(self, name: str) -> Any:
        """Return a property from the frontmatter."""
        return self.note.frontmatter.get(name)

    def links_to(self, path: str) -> bool:
        """Return whether it links to a file."""
        return path in self.linked

    def has_tag(self, tag: str) -> bool:
        """Return whether it has a tag, or one nested in it."""
        return has_tag(self.tags, tag)

    def attribute(self, name: str) -> Any:
        """Return one of the fields Obsidian gives a file."""
        path = PurePosixPath(self.path)
        if name == "name":
            return path.name
        if name == "basename":
            return path.stem
        if name == "path":
            return self.path
        if name == "folder":
            return "" if path.parent.as_posix() == "." else path.parent.as_posix()
        if name == "ext":
            return path.suffix.removeprefix(".")
        if name == "size":
            return self._info.size
        if name == "mtime":
            return datetime.fromtimestamp(self._info.mtime)
        if name == "ctime":
            return self._files.created(self.path)
        if name == "properties":
            return self.note.frontmatter
        if name == "tags":
            return [f"#{tag}" for tag in self.tags]
        if name in ("links", "embeds"):
            return [Link(link_target(p), p) for p in sorted(self.linked)]
        if name == "backlinks":
            return [Link(link_target(p), p) for p in self._files.backlinks(self.path)]
        return None


# -- Bases -------------------------------------------------------------------------


def _filter(what: Any) -> Node:
    """Turn a filter, and those in it, into one expression."""
    if what is None or what in ("", {}, []):
        return ("value", True)
    if isinstance(what, bool):
        return ("value", what)
    if isinstance(what, str):
        return parse(what)
    if isinstance(what, dict) and len(what) == 1:
        ((kind, parts),) = what.items()
        nodes = [
            _filter(part) for part in (parts if isinstance(parts, list) else [parts])
        ]
        if kind in ("and", "or", "not"):
            joined = nodes[0] if nodes else ("value", kind != "or")
            if kind == "not" and not nodes:
                return ("value", True)
            for node in nodes[1:]:
                joined = ("binary", "&&" if kind == "and" else "||", joined, node)
            return ("unary", "!", joined) if kind == "not" else joined
    raise ExpressionError("A filter is an expression, or one of and, or, not.")


def _property(name: str) -> Node:
    """Return the expression for the name of a property, which may have spaces."""
    kind, dot, rest = name.partition(".")
    if dot and kind == "formula":
        return ("attribute", ("name", "formula"), ("value", rest))
    if dot and kind == "note":
        return ("attribute", ("name", "note"), ("value", rest))
    if dot and kind == "file":
        return ("attribute", ("name", "file"), ("value", rest))
    return ("attribute", ("name", "note"), ("value", name))


def _mapping(value: Any, what: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ExpressionError(f"{what!r} has to hold names and values.")
    return value


def load_base(text: str) -> dict[str, Any]:
    """Read a `.base` file, and refuse one that can't work."""
    try:
        base = yaml.safe_load(text) if text.strip() else {}
    except (yaml.YAMLError, ValueError, RecursionError) as err:
        raise ExpressionError(f"This base isn't valid YAML: {err}") from err
    base = _mapping(base, "The base")
    _filter(base.get("filters"))
    for kind in ("formulas", "summaries"):
        for expression in _mapping(base.get(kind), kind).values():
            parse(str(expression))
    _mapping(base.get("properties"), "properties")
    views = base.get("views") or []
    if not isinstance(views, list) or not all(isinstance(v, dict) for v in views):
        raise ExpressionError("'views' has to be a list of views.")
    for view in views:
        _filter(view.get("filters"))
    return base


def _summary(name: str, values: list[Any], custom: Mapping[str, Any]) -> Any:
    """Work out one of Obsidian's summaries, or one of the base's own."""
    if name in custom:
        scope = Scope(file=_NO_FILE, names={"values": values})
        return evaluate(parse(str(custom[name])), scope)
    filled = [v for v in values if v is not None and v not in ("", [])]
    numbers = [
        v for v in filled if isinstance(v, (int, float)) and not isinstance(v, bool)
    ]
    dates = [v for v in filled if isinstance(v, datetime)]
    count = {
        "Checked": lambda: sum(v is True for v in values),
        "Unchecked": lambda: sum(v is False for v in values),
        "Empty": lambda: len(values) - len(filled),
        "Filled": lambda: len(filled),
        "Unique": lambda: len({as_text(v) for v in filled}),
    }
    if name in count:
        return count[name]()
    if name == "Range" and dates:
        return Duration(0, max(dates) - min(dates))
    if name in ("Earliest", "Latest"):
        return (min if name == "Earliest" else max)(dates) if dates else None
    of_numbers: dict[str, Callable[[list[Any]], Any]] = {
        "Average": lambda n: round(sum(n) / len(n), 4),
        "Min": min,
        "Max": max,
        "Sum": sum,
        "Range": lambda n: max(n) - min(n),
        "Median": median,
        "Stddev": lambda n: round(pstdev(n), 4),
    }
    return of_numbers[name](numbers) if name in of_numbers and numbers else None


class _Nothing:
    """Stands in where an expression has no file, as in a summary."""

    path = ""

    def attribute(self, name: str) -> Any:
        return None

    def property(self, name: str) -> Any:
        return None

    def links_to(self, path: str) -> bool:
        return False

    def has_tag(self, tag: str) -> bool:
        return False


_NO_FILE = _Nothing()


def _guarded(node: Node, scope: Scope) -> Any:
    """Work out an expression, with what Python says about it turned into words."""
    try:
        return evaluate(node, scope)
    except (ArithmeticError, ValueError, TypeError, RecursionError) as err:
        raise ExpressionError(f"Can't be worked out: {err}") from err


def run_view(
    files: Files,
    base: Mapping[str, Any],
    name: str = "",
    *,
    this: str = "",
    limit: int = MAX_ROWS,
    language: str = "en",
) -> dict[str, Any]:
    """Return what a view of a base shows. Without a `name`, the first one.

    The values are those of `expressions`; see `for_ui` and `for_assistant`. `this` is
    the path of the note the base is shown in.
    """
    views = base.get("views") or [{"type": "table", "name": "Table"}]
    names = [str(view.get("name") or view.get("type") or "") for view in views]
    if name and name not in names:
        raise ExpressionError(f"There is no view {name!r}. Views: {', '.join(names)}.")
    at = names.index(name) if name else 0
    view = views[at]
    formulas = {
        str(key): parse(str(value))
        for key, value in _mapping(base.get("formulas"), "formulas").items()
    }
    shared = {
        "this": files.find(this) if this else None,
        "formulas": formulas,
        "find": files.find,
        "resolve": files.resolve,
        "now": datetime.now(),
        "language": language,
        "budget": Scope(file=_NO_FILE).budget,
    }
    wanted = (
        "binary",
        "&&",
        _filter(base.get("filters")),
        _filter(view.get("filters")),
    )
    scopes = []
    for file in files:
        scope = Scope(file=file, **shared)
        if _guarded(wanted, scope):
            scopes.append(scope)

    # The last one first, as sorting keeps the order of what's equal.
    scopes.sort(key=lambda s: sort_key(s.file.path.rsplit("/", 1)[-1]))
    for name_by, down in reversed(_sorting(view.get("sort"))):
        scopes = _sorted(scopes, _property(name_by), down)

    total = len(scopes)
    most = view.get("limit")
    if isinstance(most, int) and most > 0:
        limit = min(limit, most)
    scopes = scopes[:limit]

    order = [str(p) for p in view.get("order") or ["file.name"]]
    shown = _mapping(base.get("properties"), "properties")
    columns = [{"id": p, "name": _title(p, shown)} for p in order]
    nodes = [_property(p) for p in order]

    def cells(scope: Scope) -> list[Any]:
        found = []
        for prop, node in zip(order, nodes, strict=True):
            try:
                value = _guarded(node, scope)
            except ExpressionError as err:
                if scope.budget[0] < 0:
                    raise
                # One value that can't be worked out leaves the others.
                value = {"error": str(err)}
            if prop in ("file.name", "file.basename"):
                path = scope.file.path
                stem = PurePosixPath(path)
                text = stem.stem if path.endswith(MARKDOWN_SUFFIX) else stem.name
                value = Link(path, path, text)
            found.append(value)
        return found

    rows = [(scope, cells(scope)) for scope in scopes]
    summaries = {
        order.index(str(key)): str(kind)
        for key, kind in _mapping(view.get("summaries"), "summaries").items()
        if str(key) in order
    }
    custom = _mapping(base.get("summaries"), "summaries")
    groups = []
    for value, members in _groups(view, rows):
        group: dict[str, Any] = {
            "value": value,
            "rows": [{"path": s.file.path, "cells": found} for s, found in members],
        }
        if summaries:
            group["summaries"] = [
                {
                    "column": column,
                    "name": kind,
                    "value": _summary(
                        kind, [found[column] for _, found in members], custom
                    ),
                }
                for column, kind in summaries.items()
            ]
        groups.append(group)
    return {
        "views": names,
        "view": names[at],
        "type": str(view.get("type") or "table"),
        "grouped": bool(view.get("groupBy")),
        "columns": columns,
        "groups": groups,
        "total": total,
        "shown": len(rows),
    }


def _sorted(scopes: list[Scope], node: Node, down: bool) -> list[Scope]:
    """Sort by an expression. What has no value comes last, either way."""
    keyed = [(sort_key(_guarded(node, scope)), scope) for scope in scopes]
    filled = [pair for pair in keyed if pair[0] != (9,)]
    filled.sort(key=lambda pair: pair[0], reverse=down)
    return [scope for _, scope in filled] + [s for key, s in keyed if key == (9,)]


def _sorting(sort: Any) -> list[tuple[str, bool]]:
    """Return what to sort by, and whether the other way round."""
    items = [i for i in sort if isinstance(i, dict)] if isinstance(sort, list) else []
    return [
        (str(name), str(item.get("direction", "")).upper() == "DESC")
        for item in items
        if (name := item.get("property") or item.get("column"))
    ]


def _title(name: str, properties: Mapping[str, Any]) -> str:
    kind, _, rest = name.partition(".")
    for key in (name, rest if kind == "note" else f"note.{name}"):
        settings = properties.get(key)
        if isinstance(settings, dict) and settings.get("displayName"):
            return str(settings["displayName"])
    if name in _FILE_NAMES:
        return _FILE_NAMES[name]
    return rest if kind in ("note", "formula") and rest else name


def _groups(
    view: Mapping[str, Any], rows: list[tuple[Scope, list[Any]]]
) -> list[tuple[Any, list[tuple[Scope, list[Any]]]]]:
    """Sort the rows into the groups of a view. Without any there's one for all."""
    by = view.get("groupBy")
    prop = by.get("property") if isinstance(by, dict) else by
    if not prop:
        return [(None, rows)] if rows else []
    node = _property(str(prop))
    found: dict[tuple[Any, ...], tuple[Any, list[tuple[Scope, list[Any]]]]] = {}
    for row in rows:
        value = _guarded(node, row[0])
        found.setdefault(sort_key(value), (value, []))[1].append(row)
    down = isinstance(by, dict) and str(by.get("direction", "")).upper() == "DESC"
    blank = found.pop((9,), None)
    groups = [found[key] for key in sorted(found, reverse=down)]
    if blank:
        groups.append(blank)
    if isinstance(wanted := view.get("groupOrder"), list):
        chosen = []
        for name in wanted:
            for value, members in groups:
                if equal(value, name) or (
                    as_text(value).casefold() == as_text(name).casefold()
                ):
                    chosen.append((value, members))
                    break
        return chosen
    return groups


# -- Answers -----------------------------------------------------------------------


def for_ui(value: Any) -> Any:
    """Turn a value into JSON the panel knows how to draw."""
    if isinstance(value, list):
        return [for_ui(item) for item in value]
    if isinstance(value, dict):
        return value if "error" in value else {"type": "text", "text": as_text(value)}
    if isinstance(value, Link):
        return {"type": "link", "path": value.path, "text": as_text(value)}
    if isinstance(value, Url):
        return {"type": "url", "href": value.href, "text": as_text(value)}
    if isinstance(value, Image):
        source = value.source
        if isinstance(source, Url):
            return {"type": "url", "href": source.href, "text": as_text(source)}
        return {"type": "image", "name": as_text(source).rsplit("/", 1)[-1]}
    if isinstance(value, datetime):
        return {"type": "date", "date": value.astimezone().isoformat()}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return as_text(value)


def for_assistant(value: Any) -> Any:
    """Turn a value into plain JSON, links written as in a note."""
    if isinstance(value, list):
        return [for_assistant(item) for item in value]
    if isinstance(value, dict):
        return {str(key): for_assistant(item) for key, item in value.items()}
    if isinstance(value, Link):
        text = as_text(value)
        target = link_target(value.path) if value.path else value.target
        return f"[[{target}|{text}]]" if text != target else f"[[{target}]]"
    if isinstance(value, Url):
        return value.href
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return as_text(value)


def query(
    files: Files,
    *,
    where: str = "",
    show: list[str] | None = None,
    sort: str = "",
    descending: bool = False,
    limit: int = 50,
) -> dict[str, Any]:
    """Find notes by an expression, and return some of their properties."""
    node = parse(where) if where.strip() else ("value", True)
    shared = {
        "find": files.find,
        "resolve": files.resolve,
        "now": datetime.now(),
        "budget": Scope(file=_NO_FILE).budget,
    }
    found = []
    for file in files:
        if not file.path.endswith(MARKDOWN_SUFFIX):
            continue
        scope = Scope(file=file, **shared)
        if truthy_row(node, scope):
            found.append(scope)
    found.sort(key=lambda s: sort_key(s.file.path))
    if sort.strip():
        found = _sorted(found, parse(sort), descending)
    shown = {name: parse(name) for name in show or []}
    result: dict[str, Any] = {
        "total": len(found),
        "notes": [
            {
                "path": s.file.path,
                **{k: for_assistant(_guarded(n, s)) for k, n in shown.items()},
            }
            for s in found[:limit]
        ],
    }
    return result


def truthy_row(node: Node, scope: Scope) -> bool:
    """Return whether a file passes a filter."""
    return bool(_guarded(node, scope))


__all__ = [
    "BASE_SUFFIX",
    "ExpressionError",
    "Files",
    "for_assistant",
    "for_ui",
    "load_base",
    "query",
    "run_view",
    "wrap",
]
