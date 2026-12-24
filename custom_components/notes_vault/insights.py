"""What the vault can tell beyond a single note.

The surroundings of a note, whole folders, what changed lately and what needs a look.
Read-only, apart from the entry in a logbook.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import timedelta
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import KIND_AREA, KIND_DEVICE, KIND_INTEGRATION
from .edits import EditError, append_to_section, content_hash, outline, parse_sections
from .history import HistoryError
from .queries import BASE_SUFFIX, Files, load_base, query, run_view
from .tags import clean_tag, has_tag, is_generated_tag, note_tags, rename_tag
from .vault import (
    MARKDOWN_SUFFIX,
    KnownNote,
    NotFoundError,
    Vault,
    VaultError,
    link_target,
)

if TYPE_CHECKING:
    from .manager import DocKey, NotesVault

#: Characters of text that go into one answer. An assistant reads all of it.
CONTEXT_CHARS = 16_000
FOLDER_CHARS = 60_000

_LINK = re.compile(r"\[\[([^\]|#^]+)")
#: "Stand 2026-01-10", "As of: 2026-01-10", and what else a note says it with.
_AS_OF = re.compile(
    r"(?i)\b(?:stand|as of|geprüft|checked|verified)\b[^\n\d]{0,12}(\d{4}-\d\d-\d\d)"
)
#: The heading of a section that entries are added to.
_LOG = re.compile(r"(?i)(?:log|logbuch|protokoll|wartung|maintenance)$")
_CODE = re.compile(r"(?ms)^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1[`~]*\s*$|\Z)|`[^`\n]*`")
#: Links in the text that aren't embedded pictures or files.
_TEXT_LINK = re.compile(r"(?<!!)\[\[([^\]|#^\\\n]+)(?=\\?\||[\]#^])")


def _written(manager: NotesVault, path: str, known: KnownNote) -> str:
    """Return the text somebody wrote in a note, or nothing for a bare template."""
    body = known.note.body.strip("\n")
    key = manager.key_for_path(path)
    if not body.strip() or (key and manager.is_untouched(key, known.note.body)):
        return ""
    return body


async def async_context(manager: NotesVault, note: dict[str, Any]) -> dict[str, Any]:
    """Return the notes on what a note is about: its device, area, integration, parts.

    Only those with something written in them, and as many as fit. `note` is what
    reading it returned.
    """
    frontmatter = note["frontmatter"]
    wanted: dict[str, str] = {}

    def add(relation: str, value: Any) -> None:
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, str) and (match := _LINK.match(item)):
                wanted.setdefault(match[1] + MARKDOWN_SUFFIX, relation)

    def integration(value: Any) -> None:
        for domain in value if isinstance(value, list) else [value]:
            if path := manager.index.get((KIND_INTEGRATION, str(domain))):
                wanted.setdefault(path, "integration")

    # The closest first, since what's too much is left out from the end.
    for relation in ("device", "area", "via_device"):
        add(relation, frontmatter.get(relation))
    integration(frontmatter.get("integration"))
    for relation in ("devices", "areas", "integrations", "entities"):
        add(
            relation.removesuffix("s").replace("entitie", "entity"),
            frontmatter.get(relation),
        )
    wanted.pop(note["path"], None)

    def _read() -> dict[str, Any]:
        found: list[dict[str, Any]] = []
        left: list[str] = []
        room = CONTEXT_CHARS
        for path, relation in wanted.items():
            try:
                known = manager.vault.known(manager.vault.stat(path))
            except (OSError, VaultError):
                continue
            if not (text := _written(manager, path, known)):
                continue
            if len(text) > room:
                left.append(path)
                continue
            room -= len(text)
            found.append(
                {
                    "path": path,
                    "relation": relation,
                    "note": text,
                    "hash": content_hash(text),
                }
            )
        result: dict[str, Any] = {"notes": found}
        if left:
            result["too_long"] = left
        return result

    return await manager.hass.async_add_executor_job(_read)


async def async_read_folder(
    manager: NotesVault, folder: str, *, recursive: bool = True
) -> dict[str, Any]:
    """Return every note in a folder with something written in it."""

    def _read() -> dict[str, Any]:
        base = Vault.normalize(folder)
        notes: list[dict[str, Any]] = []
        left: list[str] = []
        room = FOLDER_CHARS
        entries = manager.vault.markdown_files(base)
        for entry in sorted(entries, key=lambda e: e.path.lower()):
            path = entry.path
            parent = PurePosixPath(path).parent.as_posix()
            if not recursive and parent != (base or "."):
                continue
            if path == manager.index_path:
                continue
            try:
                known = manager.vault.known(entry)
            except (OSError, VaultError):
                continue
            if not (text := _written(manager, path, known)):
                continue
            if len(text) > room:
                left.append(path)
                continue
            room -= len(text)
            notes.append(
                {
                    "path": path,
                    "note": text,
                    "hash": content_hash(text),
                    "sections": outline(text),
                }
            )
        result: dict[str, Any] = {"folder": base, "notes": notes}
        if left:
            result["too_long"] = left
        return result

    return await manager.hass.async_add_executor_job(_read)


async def async_recent(
    manager: NotesVault, *, limit: int = 50, everything: bool = False
) -> list[dict[str, Any]]:
    """List the notes changed lately, the newest first, and what changed them.

    Without `everything`, what Home Assistant wrote by itself is left out.
    """
    await manager.async_record()
    if (history := manager.history) is None:
        raise HomeAssistantError("The log of changes is turned off")

    def _read() -> list[dict[str, Any]]:
        skip = (manager.index_path, *manager.generated_views)
        found: dict[str, dict[str, Any]] = {}
        for change in history.recent(manager.vault.root):
            path = change["path"]
            by_itself = change["by"] == ["home_assistant"]
            if (
                path in found
                or not path.endswith(MARKDOWN_SUFFIX)
                or path.startswith(skip)
                or (by_itself and not everything)
            ):
                continue
            exists = manager.vault.exists(path)
            if not exists and change["change"] != "deleted":
                # Renamed or thrown away since, which has an entry of its own.
                continue
            found[path] = {**change, "exists": exists}
            if len(found) == limit:
                break
        return list(found.values())

    try:
        changes = await manager.hass.async_add_executor_job(_read)
    except HistoryError as err:
        raise HomeAssistantError(f"Could not read the log: {err}") from err
    names = manager.display_names()
    return [{**change, "name": names.get(change["path"])} for change in changes]


async def async_review(
    manager: NotesVault, *, days: int = 180, limit: int = 50
) -> dict[str, Any]:
    """List what in the vault needs looking after, by what's the matter with it."""
    hass = manager.hass
    names = manager.display_names()
    docs = manager.describe_house()
    oldest = (dt_util.now() - timedelta(days=days)).date().isoformat()
    skip = (
        manager.index_path,
        *manager.generated_views,
        f"{manager.templates_folder}/",
    )

    def _read() -> dict[str, list[dict[str, Any]]]:
        outdated: list[dict[str, Any]] = []
        links: list[dict[str, Any]] = []
        removed: list[dict[str, Any]] = []
        empty: list[dict[str, Any]] = []
        files = manager.vault.markdown_files()
        targets = manager.link_names_in(files)
        keys = {path: key for key, path in manager.index.items()}
        for entry in files:
            path = entry.path
            if path.startswith(skip):
                continue
            try:
                note = manager.vault.known(entry).note
            except (OSError, VaultError):
                continue
            key = keys.get(path)
            blank = not note.body.strip() or bool(
                key and manager.is_untouched(key, note.body)
            )
            if note.frontmatter.get("ha_removed"):
                removed.append({"path": path})
            if blank:
                doc = docs.get(key) if key else None
                if key and key[0] in (KIND_DEVICE, KIND_AREA) and doc and doc.wanted:
                    empty.append({"path": path, "kind": key[0]})
                continue
            text = _CODE.sub("", note.body)
            if (dates := _AS_OF.findall(text)) and max(dates) < oldest:
                outdated.append({"path": path, "date": max(dates)})
            for target in dict.fromkeys(_TEXT_LINK.findall(text)):
                name = target.strip()
                if name not in targets and not _is_file(manager.vault, name):
                    links.append({"path": path, "link": name})
        outdated.sort(key=lambda item: item["date"])
        return {
            "outdated": outdated,
            "broken_links": links,
            "removed_from_home_assistant": removed,
            "without_a_note": empty,
        }

    found = await hass.async_add_executor_job(_read)
    # An entity that's filtered out has no note, but the link to it isn't a mistake,
    # whether it's by the entity ID or by the path its note would have.
    registry = er.async_get(hass)
    folders = manager.generated_folders

    def is_entity(link: str) -> bool:
        folder, _, entity_id = link.removesuffix(MARKDOWN_SUFFIX).rpartition("/")
        return (not folder or folder in folders) and (
            hass.states.get(entity_id) is not None
            or registry.async_get(entity_id) is not None
        )

    found["broken_links"] = [
        item for item in found["broken_links"] if not is_entity(item["link"])
    ]
    return {
        kind: {
            "count": len(items),
            "notes": [
                {**item, "name": names.get(item["path"])} for item in items[:limit]
            ],
        }
        for kind, items in found.items()
    }


def _is_file(vault: Vault, name: str) -> bool:
    """Return whether a link means a file that isn't a note, such as a view."""
    try:
        return bool(PurePosixPath(name).suffix) and vault.exists(name)
    except VaultError:
        return False


# -- Bases, tags and embeds --------------------------------------------------------


def _files(manager: NotesVault) -> Files:
    """List the vault for a query. Runs in the executor."""
    names = manager.link_names_in()

    def resolve(target: str) -> str | None:
        name = target.removesuffix(MARKDOWN_SUFFIX)
        return names[name] + MARKDOWN_SUFFIX if name in names else None

    return Files(manager.vault, resolve)


async def async_base(
    manager: NotesVault,
    path: str,
    view: str = "",
    *,
    this: str = "",
    limit: int | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Run a view of a `.base` file. The values are still those of formulas."""
    path = Vault.normalize(path)
    if not path.endswith(BASE_SUFFIX):
        path += BASE_SUFFIX

    def _run() -> dict[str, Any]:
        files = _files(manager)
        where = path
        if path not in files.infos:
            # As with notes, the name alone will do.
            name = PurePosixPath(path).name
            where = next((p for p in sorted(files.infos) if p.endswith(f"/{name}")), "")
            if not where or "/" in path:
                raise NotFoundError(path)
        options = {} if limit is None else {"limit": limit}
        return {
            "path": where,
            **run_view(
                files,
                load_base(manager.vault.read_text(where)),
                view,
                this=this,
                language=language,
                **options,
            ),
        }

    return await manager.hass.async_add_executor_job(_run)


async def async_query(manager: NotesVault, **options: Any) -> dict[str, Any]:
    """Find notes by their properties."""
    return await manager.hass.async_add_executor_job(
        lambda: query(_files(manager), **options)
    )


async def async_tags(
    manager: NotesVault, *, generated: bool = False
) -> list[dict[str, Any]]:
    """List the tags in use with how many notes have each, the most used first."""

    def _read() -> list[dict[str, Any]]:
        counts: Counter[str] = Counter()
        written: dict[str, str] = {}
        for entry in manager.vault.markdown_files():
            if entry.path.startswith(f"{manager.templates_folder}/"):
                continue
            try:
                tags = note_tags(manager.vault.known(entry).note)
            except (OSError, VaultError):
                continue
            for tag in tags:
                if generated or not is_generated_tag(tag):
                    counts[tag.casefold()] += 1
                    written.setdefault(tag.casefold(), tag)
        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        return [{"tag": written[tag], "notes": count} for tag, count in ordered]

    return await manager.hass.async_add_executor_job(_read)


async def async_rename_tag(
    manager: NotesVault, old: str, new: str, *, apply: bool = False, source: str = "ui"
) -> dict[str, Any]:
    """Rename a tag in every note, with those nested in it, or merge it into another.

    Without `apply`, only say which notes that would change.
    """
    old, new = clean_tag(old), clean_tag(new)
    for tag in (old, new):
        if is_generated_tag(tag):
            raise EditError(f"Home Assistant writes the tags under {tag!r} itself.")
    if has_tag([new], old) and new.casefold() != old.casefold():
        raise EditError(f"{new!r} is nested in {old!r}, so it would never end.")

    def _change() -> tuple[list[str], list[str]]:
        changed: dict[str, str] = {}
        skipped: list[str] = []
        for entry in manager.vault.markdown_files():
            try:
                known = manager.vault.known(entry)
            except (OSError, VaultError):
                continue
            if (note := rename_tag(known.note, old, new)) is None:
                continue
            if not note.valid:
                # The tags in it can't be read, let alone changed.
                skipped.append(entry.path)
                continue
            changed[entry.path] = note.with_body(note.body)
        if apply:
            for path, text in changed.items():
                manager.vault.write_text(path, text)
        return sorted(changed), skipped

    async with manager.lock:
        changed, skipped = await manager.hass.async_add_executor_job(_change)
    if apply:
        for path in changed:
            manager.file_changed(path, source)
    result: dict[str, Any] = {"changed" if apply else "would_change": changed}
    if skipped:
        result["invalid_frontmatter"] = skipped
    return result


def add_log_entry(body: str, text: str, heading: str) -> str:
    """Add a dated line to the logbook of a note, which is started if there is none."""
    entry = f"- {dt_util.now().date().isoformat()}: {' '.join(text.split())}"
    for section in parse_sections(body):
        if _LOG.search(section.title):
            return append_to_section(body, section, entry)
    start = body.rstrip()
    return (
        f"{start}\n\n## {heading}\n\n{entry}" if start else f"## {heading}\n\n{entry}"
    )


async def async_history(
    manager: NotesVault, path: str, version: str | None = None
) -> dict[str, Any]:
    """List the versions of a note, or return the text of one."""
    if version:
        found = await manager.async_version(path, version)
        return {k: found[k] for k in ("id", "time", "by", "current", "note")}
    versions = await manager.async_versions(path)
    if not versions and not await manager.hass.async_add_executor_job(
        manager.vault.exists, path
    ):
        raise NotFoundError(path)
    return {"path": path, "versions": versions}


def note_path(manager: NotesVault, key: DocKey) -> str:
    """Return where the note of an object is."""
    if path := manager.index.get(key):
        return path
    raise NotFoundError(link_target(key[1]))
