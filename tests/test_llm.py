"""The vault as tools of Home Assistant's own MCP server."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser

from custom_components.notes_vault.const import DOMAIN
from custom_components.notes_vault.manager import NotesVault

LAMP = "light.kitchen_ceiling"
NAMES = {
    f"{DOMAIN}__{n}"
    for n in ("search", "read", "edit", "write", "list", "move", "delete")
}


@pytest.fixture(autouse=True)
async def _llm(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "llm", {})


def _context(user: MockUser | None) -> llm.LLMContext:
    return llm.LLMContext(
        platform="test",
        context=Context(user_id=user.id) if user else None,
        language="*",
        assistant="conversation",
        device_id=None,
    )


async def _call(
    hass: HomeAssistant, user: MockUser, name: str, **args: Any
) -> llm.ToolResult:
    api = await llm.async_get_api(hass, llm.LLM_API_HOME_ASSISTANT, _context(user))
    result = await api.async_call_tool(llm.ToolInput(f"{DOMAIN}__{name}", args))
    json.dumps(result.data)
    return result


async def test_only_administrators_get_the_tools(
    hass: HomeAssistant,
    manager: NotesVault,
    hass_admin_user: MockUser,
    hass_read_only_user: MockUser,
) -> None:
    """Voice control doesn't get them either: anyone in the room can use that."""
    api_id = llm.LLM_API_HOME_ASSISTANT
    api = await llm.async_get_api(hass, api_id, _context(hass_admin_user))
    assert {t.name for t in api.tools} >= NAMES
    with pytest.raises(Unauthorized):
        await llm.async_get_api(hass, api_id, _context(hass_read_only_user))
    voice = await llm.async_get_api(hass, llm.LLM_API_ASSIST, _context(hass_admin_user))
    assert not {t.name for t in voice.tools} & NAMES


async def test_read_edit_write(
    hass: HomeAssistant, home: dict, manager: NotesVault, hass_admin_user: MockUser
) -> None:
    """The way an assistant works on a note, mistakes included."""
    user = hass_admin_user
    empty = (await _call(hass, user, "read", entity_id=LAMP)).data
    assert empty["note"] == ""
    text = "## Bulb\nE27\n\n## Log\n- installed\n- seen 2026-01-01"
    done = await _call(hass, user, "write", entity_id=LAMP, content=text)
    assert not done.error

    # No hash, no replacing. A section goes with its own.
    refused = await _call(hass, user, "write", entity_id=LAMP, content="x")
    assert refused.error
    assert "Read it first" in refused.data["error"]
    read = (await _call(hass, user, "read", entity_id=LAMP, section="Log")).data
    assert read["note"].startswith("## Log")
    assert "frontmatter" not in read
    done = await _call(
        hass,
        user,
        "edit",
        entity_id=LAMP,
        edits=[
            {
                "op": "replace_section",
                "section": "Log",
                "content": "- gone",
                "expected_hash": read["hash"],
            }
        ],
    )
    assert not done.error
    now = (await _call(hass, user, "read", entity_id=LAMP)).data
    assert now["note"] == "## Bulb\nE27\n\n## Log\n\n- gone"
    assert now["hash"] == done.data["hash"]


async def test_files(
    hass: HomeAssistant,
    manager: NotesVault,
    hass_admin_user: MockUser,
    vault_dir: Path,
) -> None:
    """Notes of the user's own are found, listed, moved with their links, deleted."""
    user = hass_admin_user
    (vault_dir / "Homelab").mkdir()
    (vault_dir / "Homelab/NAS.md").write_text("---\nsince: 2026-01-01\n---\nRAID\n")
    await _call(hass, user, "write", path="Net", content="The [[NAS]].")
    found = (await _call(hass, user, "search", query="raid")).data["results"]
    assert [r["path"] for r in found] == ["Homelab/NAS.md"]
    entries = (await _call(hass, user, "list")).data["entries"]
    assert {"path": "Homelab/"} in entries
    assert any(e["path"] == "Net.md" for e in entries)

    moved = await _call(hass, user, "move", path="Homelab/NAS.md", to="Homelab/Storage")
    assert moved.data == {"path": "Homelab/Storage.md"}
    assert "[[Storage]]" in (vault_dir / "Net.md").read_text()

    note = (await _call(hass, user, "read", path="Homelab/Storage")).data
    assert note["frontmatter"] == {"since": "2026-01-01"}
    assert note["linked_from"] == ["Net.md"]
    wrong = await _call(
        hass, user, "delete", path="Homelab/Storage.md", expected_hash="0"
    )
    assert wrong.error
    gone = await _call(
        hass, user, "delete", path="Homelab/Storage.md", expected_hash=note["hash"]
    )
    assert not gone.error
    assert not (vault_dir / "Homelab/Storage.md").exists()


@pytest.mark.parametrize(
    ("tool", "args", "message"),
    [
        ("read", {}, "exactly one"),
        ("read", {"path": "a", "entity_id": LAMP}, "exactly one"),
        ("read", {"path": "Nope.md"}, "doesn't exist"),
        ("read", {"path": "../secrets.yaml"}, "valid path"),
        ("read", {"entity_id": "light.nope"}, "no entity"),
        ("edit", {"path": "Nope.md"}, "Pass 'edits'"),
        ("edit", {"path": "a.md", "edits": [{"op": "x"}]}, "Invalid arguments"),
        ("list", {"folder": "Nope"}, "doesn't exist"),
        ("move", {"path": "Home Assistant", "to": "x"}, "generated"),
        ("delete", {"path": "Home Assistant", "expected_hash": "0"}, "only notes"),
    ],
)
async def test_mistakes_come_back_as_errors(
    hass: HomeAssistant,
    manager: NotesVault,
    hass_admin_user: MockUser,
    tool: str,
    args: dict,
    message: str,
) -> None:
    """The assistant is told what is wrong, not given a traceback."""
    result = await _call(hass, hass_admin_user, tool, **args)
    assert result.error
    assert message in result.data["error"]


async def test_through_the_mcp_server(
    hass: HomeAssistant, home: dict, manager: NotesVault, hass_client
) -> None:
    """Home Assistant's MCP server offers the tools with everything they take."""
    assert await async_setup_component(hass, "conversation", {})
    entry = MockConfigEntry(
        domain="mcp_server",
        data={
            "all_llm_apis": True,
            "llm_hass_api": [],
            "require_admin": True,
            "read_only": False,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_client()

    async def rpc(method: str, params: dict) -> dict:
        response = await client.post(
            "/api/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            headers={"accept": "application/json"},
        )
        assert response.status == 200
        return (await response.json())["result"]

    tools = {t["name"]: t for t in (await rpc("tools/list", {}))["tools"]}
    assert tools.keys() >= NAMES
    edit = tools[f"{DOMAIN}__edit"]["inputSchema"]
    ops = edit["properties"]["edits"]["items"]["properties"]["op"]["enum"]
    assert "replace_section" in ops
    assert tools[f"{DOMAIN}__write"]["inputSchema"]["required"] == ["content"]
    assert tools[f"{DOMAIN}__read"]["annotations"]["readOnlyHint"] is True

    result = await rpc(
        "tools/call",
        {
            "name": f"{DOMAIN}__write",
            "arguments": {"entity_id": LAMP, "content": "Über MCP"},
        },
    )
    assert not result["isError"]
    assert (await manager.async_get_file(f"Home Assistant/Entities/{LAMP}.md"))[
        "note"
    ] == "Über MCP"
