"""Websocket commands used by the note editor and the Notes panel."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, Unauthorized

from .const import CONF_WEBDAV, DAV_COLLECTION, DAV_URL
from .expressions import ExpressionError
from .insights import async_base, async_recent, async_review
from .manager import Change, DocKey, LockedFolderError, NotesVault, loaded_manager
from .merge import merge_chunks
from .queries import for_ui
from .services import async_change, log_change
from .vault import ConflictError, NotFoundError, StaleError, VaultError

_TARGET = {
    vol.Exclusive("entity_id", "target"): str,
    vol.Exclusive("device_id", "target"): str,
    vol.Exclusive("area_id", "target"): str,
}
#: Notes by path are anything in the vault, so only administrators get to them.
_TARGET_OR_PATH = {**_TARGET, vol.Exclusive("path", "target"): str}

type _Handler = Callable[
    [HomeAssistant, websocket_api.ActiveConnection, dict[str, Any], NotesVault],
    Awaitable[Any],
]


def _with_manager(func: _Handler) -> websocket_api.AsyncWebSocketCommandHandler:
    """Hand the handler the loaded vault, send its result, and map vault errors."""

    @wraps(func)
    async def wrapper(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        manager = loaded_manager(hass)
        if manager is None:
            connection.send_error(msg["id"], "not_loaded", "Notes Vault is not loaded")
            return
        try:
            result = await func(hass, connection, msg, manager)
        except LockedFolderError:
            connection.send_error(
                msg["id"],
                "locked",
                "This folder holds the generated notes. Change where they go in "
                "the integration's options instead.",
            )
        except StaleError:
            connection.send_error(
                msg["id"],
                "changed",
                "This note changed while you were editing it. Copy your text, "
                "cancel to see the new version, then add your changes back.",
            )
        except ConflictError:
            connection.send_error(
                msg["id"], "exists", "A folder or note with that name already exists"
            )
        except ExpressionError as err:
            connection.send_error(msg["id"], "invalid_base", str(err))
        except VaultError as err:
            connection.send_error(msg["id"], "invalid_path", str(err))
        except Unauthorized:
            raise
        except HomeAssistantError as err:
            connection.send_error(msg["id"], "not_found", str(err))
        else:
            connection.send_result(msg["id"], result)

    return wrapper


def _target(manager: NotesVault, msg: dict[str, Any]) -> DocKey:
    return manager.resolve_target(
        entity_id=msg.get("entity_id"),
        device_id=msg.get("device_id"),
        area_id=msg.get("area_id"),
    )


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the commands."""
    for command in (
        ws_info,
        ws_get,
        ws_set,
        ws_template,
        ws_tree,
        ws_search,
        ws_delete,
        ws_mkdir,
        ws_move,
        ws_file,
        ws_history,
        ws_version,
        ws_merge,
        ws_log,
        ws_recent,
        ws_review,
        ws_base,
    ):
        websocket_api.async_register_command(hass, command)


@websocket_api.websocket_command({vol.Required("type"): "notes_vault/info"})
@callback
def ws_info(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Tell the frontend whether the vault is up and where WebDAV lives."""
    manager = loaded_manager(hass)
    connection.send_result(
        msg["id"],
        {
            "loaded": manager is not None,
            "can_edit": connection.user.is_admin,
            "history": manager is not None and manager.has_history,
            "webdav_url": f"{DAV_URL}/{DAV_COLLECTION}"
            if manager and manager.options[CONF_WEBDAV]
            else None,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): "notes_vault/get", **_TARGET_OR_PATH}
)
@websocket_api.async_response
@_with_manager
async def ws_get(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Return the note of an entity, device or area, or any note by path."""
    if "path" in msg:
        if not connection.user.is_admin:
            raise Unauthorized
        return await manager.async_get_file(msg["path"])
    return await manager.async_get_note(_target(manager, msg))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/set",
        vol.Required("note"): str,
        # The modification time of the version being edited, null for a new note.
        # Without it the save overwrites whatever is there.
        vol.Optional("mtime"): vol.Any(None, vol.Coerce(float)),
        # The hash of its text, which is what counts if it's there: Home Assistant
        # rewriting the properties of a note changes the file, but not the text.
        vol.Optional("hash"): str,
        # The text the edit started from. If the note changed since, both changes are
        # kept as long as they aren't in the same place, and the answer has them.
        vol.Optional("base"): str,
        # Copy what is being replaced to the trash first.
        vol.Optional("keep_version", default=False): bool,
        **_TARGET_OR_PATH,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_set(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Replace the note of an entity, device or area, or of any note by path."""
    change = Change(
        msg["note"],
        expected_hash=msg.get("hash"),
        base=msg.get("base"),
        check_mtime="mtime" in msg and "hash" not in msg,
        mtime=msg.get("mtime"),
        keep_previous=msg["keep_version"],
    )
    if "path" in msg:
        return await manager.async_set_file(msg["path"], change)
    return await manager.async_set_note(_target(manager, msg), change)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/template",
        vol.Optional("name"): vol.Any(str, None),
        **_TARGET_OR_PATH,
    }
)
@websocket_api.async_response
@_with_manager
async def ws_template(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Render a template for an object and list the ones that could apply to it."""
    if "path" in msg:
        # Only generated notes have an object to fit a template to.
        key = manager.key_for_path(msg["path"])
        if key is None:
            return {"template": None, "templates": []}
    else:
        key = _target(manager, msg)
    return {
        "template": await manager.async_template(key, msg.get("name")),
        "templates": [t["name"] for t in await manager.async_templates(key[0])],
    }


@websocket_api.websocket_command({vol.Required("type"): "notes_vault/tree"})
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_tree(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """List every note and folder in the vault."""
    return await manager.async_tree()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/search",
        vol.Required("query"): str,
        vol.Optional("limit", default=50): vol.All(int, vol.Range(1, 200)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_search(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Search the vault."""
    results = await hass.async_add_executor_job(
        lambda: manager.find(msg["query"], limit=msg["limit"])
    )
    return {"results": results}


@websocket_api.websocket_command(
    {vol.Required("type"): "notes_vault/delete", vol.Required("path"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_delete(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Delete a note or a folder."""
    await manager.async_delete(msg["path"])
    return {"path": msg["path"]}


@websocket_api.websocket_command(
    {vol.Required("type"): "notes_vault/mkdir", vol.Required("path"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_mkdir(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Create a folder."""
    return {"path": await manager.async_mkdir(msg["path"])}


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/move",
        vol.Required("path"): str,
        vol.Required("to"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_move(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Rename or move a note or folder, rewriting the links to it."""
    return {"path": await manager.async_move(msg["path"], msg["to"])}


@websocket_api.websocket_command(
    {vol.Required("type"): "notes_vault/file", vol.Required("name"): str}
)
@websocket_api.async_response
@_with_manager
async def ws_file(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Return the size of an attached file, or null if it's gone."""
    return {"size": await manager.async_file_size(msg["name"])}


def _path(manager: NotesVault, msg: dict[str, Any]) -> str | None:
    """Return where the note asked for is, if there is one."""
    return msg["path"] if "path" in msg else manager.index.get(_target(manager, msg))


@websocket_api.websocket_command(
    {vol.Required("type"): "notes_vault/history", **_TARGET_OR_PATH}
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_history(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """List the versions of a note, the newest first."""
    path = _path(manager, msg)
    return {"versions": await manager.async_versions(path) if path else []}


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/version",
        vol.Required("version"): str,
        **_TARGET_OR_PATH,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_version(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Return one version of a note."""
    if (path := _path(manager, msg)) is None:
        raise NotFoundError("There is no note")
    return await manager.async_version(path, msg["version"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/merge",
        vol.Required("base"): str,
        vol.Required("note"): str,
        **_TARGET_OR_PATH,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_merge(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Compare an edited note with what it is by now. Writes nothing."""
    if "path" in msg:
        now = await manager.async_get_file(msg["path"])
    else:
        now = await manager.async_get_note(_target(manager, msg))
    chunks = await hass.async_add_executor_job(
        merge_chunks,
        msg["base"].strip("\n"),
        msg["note"].strip("\n"),
        now["note"],
    )
    return {
        "chunks": chunks,
        **{key: now[key] for key in ("note", "hash", "mtime", "exists")},
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/log",
        vol.Required("text"): vol.All(str, vol.Length(min=1, max=2000)),
        **_TARGET_OR_PATH,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_log(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Add a dated line to the logbook of a note."""
    change = log_change(hass, msg["text"], guard=False)
    return await async_change(manager, msg, change, source="ui")


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/recent",
        vol.Optional("limit", default=100): vol.All(int, vol.Range(1, 500)),
        vol.Optional("everything", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_recent(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """List what changed lately, and what changed it."""
    changes = await async_recent(
        manager, limit=msg["limit"], everything=msg["everything"]
    )
    return {"changes": changes}


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/review",
        vol.Optional("days", default=180): vol.All(int, vol.Range(1, 3650)),
        vol.Optional("limit", default=200): vol.All(int, vol.Range(1, 2000)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_review(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """List what needs looking after."""
    return await async_review(manager, days=msg["days"], limit=msg["limit"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "notes_vault/base",
        vol.Required("path"): str,
        vol.Optional("view", default=""): str,
        # The note it's shown in, which a base can refer to as `this`.
        vol.Optional("this", default=""): str,
        vol.Optional("language", default="en"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_with_manager
async def ws_base(hass, connection, msg, manager: NotesVault) -> dict[str, Any]:
    """Run a view of an Obsidian base."""
    result = await async_base(
        manager,
        msg["path"],
        msg["view"],
        this=msg["this"],
        language=msg["language"],
    )
    for group in result["groups"]:
        group["value"] = for_ui(group["value"])
        for row in group["rows"]:
            row["cells"] = for_ui(row["cells"])
        for summary in group.get("summaries", ()):
            summary["value"] = for_ui(summary["value"])
    return result
