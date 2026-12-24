"""The vault as tools for an assistant, without the detour over actions.

Home Assistant hands these to whatever uses its own LLM API: its MCP server, and any
conversation agent set up with it. That API is for administrators only, which the vault
needs to be: it can hold anything. The one for voice control doesn't get the tools.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import voluptuous as vol
from homeassistant.components import llm
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.llm import (
    LLM_API_HOME_ASSISTANT,
    LLMContext,
    Tool,
    ToolAnnotations,
    ToolInput,
    ToolResult,
)
from homeassistant.util.json import JsonObjectType

from .const import DOMAIN
from .edits import OPERATIONS
from .manager import Change, LockedFolderError, NotesVault, loaded_manager
from .services import (
    async_change,
    async_read_target,
    change_errors,
    only_section,
)
from .vault import (
    MARKDOWN_SUFFIX,
    ConflictError,
    NotFoundError,
    VaultError,
    link_target,
)

PROMPT = (
    "Notes Vault holds the notes on this house: every entity, device, area, "
    "automation, script and scene can have one, besides the user's own notes. Before "
    "working on something, read its note or search the vault: it may say why things "
    "are the way they are. Write down what you learn. Never write passwords, codes "
    "or tokens."
)

_TARGET = {
    vol.Optional(
        "entity_id",
        description="The note of this entity, automation, script or scene.",
    ): str,
    vol.Optional(
        "device_id", description="The note of the device with this registry ID."
    ): str,
    vol.Optional("area_id", description="The note of the area with this ID."): str,
    vol.Optional(
        "path",
        description="Any note, by its path in the vault: 'Projects/Garden.md'.",
    ): str,
}
_TARGET_KEYS = ("entity_id", "device_id", "area_id", "path")
_PROPERTIES = vol.Optional(
    "properties",
    description="Frontmatter properties to set, such as tags or aliases. Null removes "
    "one. Those Home Assistant writes itself can't be changed.",
)
_HASH = "expected_hash"

type _Run = Callable[[NotesVault, dict[str, Any]], Awaitable[dict[str, Any]]]


def _json(value: Any) -> Any:
    """Reduce frontmatter to JSON. YAML knows dates, which JSON doesn't."""
    if isinstance(value, dict):
        return {str(k): _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class VaultTool(Tool):
    """One thing to do with the vault."""

    integration = DOMAIN

    def __init__(
        self,
        name: str,
        title: str,
        description: str,
        parameters: dict[Any, Any],
        run: _Run,
        annotations: ToolAnnotations,
    ) -> None:
        """Describe the tool."""
        self.name = f"{DOMAIN}__{name}"
        self.title = title
        self.description = description
        self.parameters = vol.Schema(parameters)
        self.annotations = annotations
        self._run = run

    async def async_call(
        self, hass: HomeAssistant, tool_input: ToolInput, llm_context: LLMContext
    ) -> ToolResult:
        """Do it, and put what goes wrong in words the assistant can act on."""
        manager = loaded_manager(hass)
        if manager is None:
            return _failed("Notes Vault isn't loaded.")
        try:
            args = self.parameters(tool_input.tool_args)
            with change_errors():
                return ToolResult(data=_json(await self._run(manager, args)))
        except vol.Invalid as err:
            return _failed(f"Invalid arguments: {err}")
        except LockedFolderError as err:
            return _failed(
                f"{err} holds generated notes and can't be moved or deleted."
            )
        except NotFoundError as err:
            return _failed(f"{err} doesn't exist in the vault.")
        except ConflictError as err:
            return _failed(f"There is something at {err} already, or no folder for it.")
        except VaultError as err:
            return _failed(f"{err} isn't a valid path in the vault.")
        except HomeAssistantError as err:
            return _failed(str(err))


def _failed(message: str) -> ToolResult:
    data: JsonObjectType = {"error": message}
    return ToolResult(data=data, error=True)


def _one_target(args: dict[str, Any]) -> dict[str, str]:
    given = {k: args[k] for k in _TARGET_KEYS if args.get(k)}
    if len(given) != 1:
        raise vol.Invalid(f"pass exactly one of {', '.join(_TARGET_KEYS)}")
    return given


async def _search(manager: NotesVault, args: dict[str, Any]) -> dict[str, Any]:
    results = await manager.hass.async_add_executor_job(
        lambda: manager.vault.search(
            args["query"],
            limit=args["limit"],
            folder=args.get("folder", ""),
            skip=frozenset({manager.index_path}),
        )
    )
    return {"results": results}


async def _read(manager: NotesVault, args: dict[str, Any]) -> dict[str, Any]:
    found = await async_read_target(manager, _one_target(args))
    keys = ("path", "exists", "note", "hash", "sections", "frontmatter", "links")
    result = {key: found[key] for key in keys}
    if template := found.get("template"):
        result["template"] = template["body"]
    if backlinks := found.get("backlinks"):
        result["linked_from"] = [backlink["path"] for backlink in backlinks]
    if section := args.get("section"):
        only_section(result, "note", section)
        # Those of the rest of the note are what this was meant to leave out.
        result["links"] = {
            target: link
            for target, link in result["links"].items()
            if f"[[{target}" in result["note"]
        }
        result.pop("linked_from", None)
        result.pop("frontmatter")
    return result


async def _edit(manager: NotesVault, args: dict[str, Any]) -> dict[str, Any]:
    change = Change(
        edits=args.get("edits", []),
        properties=args.get("properties", {}),
        expected_hash=args.get(_HASH),
        keep_previous=True,
    )
    return await async_change(manager, _one_target(args), change)


async def _write(manager: NotesVault, args: dict[str, Any]) -> dict[str, Any]:
    change = Change(
        args["content"],
        properties=args.get("properties", {}),
        expected_hash=args.get(_HASH),
        # Whatever the option for actions says: this one has no automation to break.
        require_hash=True,
        keep_previous=True,
    )
    return await async_change(manager, _one_target(args), change)


async def _list(manager: NotesVault, args: dict[str, Any]) -> dict[str, Any]:
    vault = manager.vault
    folder = args.get("folder", "")

    def _entries() -> list[dict[str, Any]]:
        if args["recursive"]:
            found = sorted(vault.walk(folder), key=lambda e: e.path.lower())
        else:
            found = [
                e
                for e in vault.list_dir(folder)
                if not e.path.rsplit("/", 1)[-1].startswith(".")
            ]
        return [
            {"path": e.path + "/"} if e.is_dir else {"path": e.path, "size": e.size}
            for e in found
        ]

    entries = await manager.hass.async_add_executor_job(_entries)
    limit = args["limit"]
    result: dict[str, Any] = {"entries": entries[:limit]}
    if len(entries) > limit:
        result["left_out"] = len(entries) - limit
    return result


async def _move(manager: NotesVault, args: dict[str, Any]) -> dict[str, Any]:
    path, to = args["path"], args["to"]
    if path.endswith(MARKDOWN_SUFFIX):
        to = link_target(to) + MARKDOWN_SUFFIX
    return {"path": await manager.async_move(path, to)}


async def _delete(manager: NotesVault, args: dict[str, Any]) -> dict[str, Any]:
    path = args["path"]
    if not path.endswith(MARKDOWN_SUFFIX):
        raise vol.Invalid("only notes can be deleted, by their path ending in .md")
    await manager.async_delete(path, args[_HASH])
    return {"deleted": path}


_READS = ToolAnnotations(
    read_only=True, destructive=False, idempotent=True, open_world=False
)
_CHANGES = ToolAnnotations(destructive=True, open_world=False)

_EDIT_SCHEMA = vol.Schema(
    {
        vol.Required("op", description="What to do."): vol.In(OPERATIONS),
        vol.Optional(
            "section",
            description="The heading, or the path of headings: 'Heating > Settings'.",
        ): str,
        vol.Optional("content", description="Markdown to add, or to put in."): str,
        vol.Optional(
            "old_text",
            description="For replace_text: text that is there exactly once.",
        ): str,
        vol.Optional("new_text", description="For replace_text."): str,
        vol.Optional(
            _HASH,
            description="For replace_section and delete_section: the hash of that "
            "section, from 'sections'.",
        ): str,
    }
)

TOOLS: tuple[VaultTool, ...] = (
    VaultTool(
        "search",
        "Search the notes",
        "Find notes that contain every word of the query, in their path or text. "
        "Use it before asking the user about the house.",
        {
            vol.Required("query", description="A few words."): str,
            vol.Optional("folder", description="Only below this folder."): str,
            vol.Optional("limit", default=20): vol.All(int, vol.Range(1, 100)),
        },
        _search,
        _READS,
    ),
    VaultTool(
        "read",
        "Read a note",
        "Read a note by entity_id, device_id, area_id or path (exactly one). Returns "
        "its text, the hash that changing it takes, its sections with a hash each, "
        "its properties and where its links go. A note nobody wrote yet is empty and "
        "comes with the template to fill in.",
        {
            **_TARGET,
            vol.Optional(
                "section",
                description="Read only this section of a long note: its heading, or "
                "the path of headings to it, 'Heating > Settings'.",
            ): str,
        },
        _read,
        _READS,
    ),
    VaultTool(
        "edit",
        "Edit part of a note",
        "Change part of a note and leave the rest alone. Prefer this to write. "
        "Operations: append and prepend (content, to a section or the whole note), "
        "insert_before and insert_after (content, next to a section), replace_text "
        "(old_text, new_text), replace_section (content, for everything below the "
        "heading) and delete_section. The last two need the section's hash as "
        "expected_hash. All edits are made in order, or none. Creates the note if "
        "there is none. Link things with wikilinks: [[light.kitchen]].",
        {
            **_TARGET,
            vol.Optional("edits", description="The changes, in order."): [_EDIT_SCHEMA],
            _PROPERTIES: dict,
            vol.Optional(
                _HASH,
                description="The note's hash, to refuse the edit if anything in the "
                "note changed. Not needed for most edits.",
            ): str,
        },
        _edit,
        _CHANGES,
    ),
    VaultTool(
        "write",
        "Write a whole note",
        "Create a note, or replace all of its text. Replacing takes the hash from "
        "reading it; if the note changed since, nothing is written and it has to be "
        "read again. Properties are kept. To change part of a note, use edit.",
        {
            **_TARGET,
            vol.Required(
                "content", description="The text in Markdown, without frontmatter."
            ): str,
            _PROPERTIES: dict,
            vol.Optional(
                _HASH, description="The note's hash. Required if it has text in it."
            ): str,
        },
        _write,
        _CHANGES,
    ),
    VaultTool(
        "list",
        "List a folder",
        "List the notes and folders in a folder of the vault. Folders end in a slash.",
        {
            vol.Optional("folder", description="Leave out for the top level."): str,
            vol.Optional("recursive", default=False): bool,
            vol.Optional("limit", default=200): vol.All(int, vol.Range(1, 2000)),
        },
        _list,
        _READS,
    ),
    VaultTool(
        "move",
        "Rename or move a note",
        "Rename or move a note or folder. Every link to it is changed along with it.",
        {
            vol.Required("path", description="Where it is."): str,
            vol.Required("to", description="The new path, name included."): str,
        },
        _move,
        ToolAnnotations(destructive=False, open_world=False),
    ),
    VaultTool(
        "delete",
        "Delete a note",
        "Move a note to the vault's trash, where it stays for 30 days.",
        {
            vol.Required("path", description="The note's path."): str,
            vol.Required(_HASH, description="The hash from reading it."): str,
        },
        _delete,
        _CHANGES,
    ),
)


@callback
def async_get_tools(
    hass: HomeAssistant, llm_context: LLMContext, api_id: str
) -> llm.LLMTools | None:
    """Return the tools for the API that manages Home Assistant."""
    if api_id != LLM_API_HOME_ASSISTANT or loaded_manager(hass) is None:
        return None
    return llm.LLMTools(tools=list(TOOLS), prompt=PROMPT)
