"""What the vault tells beyond a single note, and what changed what."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockUser

from custom_components.notes_vault.const import (
    CONF_START_NOTE,
    DEFAULT_OPTIONS,
    DOMAIN,
)
from custom_components.notes_vault.manager import NotesVault

LAMP = "light.kitchen_ceiling"
needs_git = pytest.mark.skipif(not shutil.which("git"), reason="needs Git")


@pytest.fixture
def options() -> dict:
    """With the log, unlike the other tests."""
    return dict(DEFAULT_OPTIONS)


@pytest.fixture
async def tool(hass: HomeAssistant, manager: NotesVault, hass_admin_user: MockUser):
    """Call a tool, and expect it to work unless told otherwise."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "llm", {})
    context = llm.LLMContext(
        platform="test",
        context=Context(user_id=hass_admin_user.id),
        language="*",
        assistant="conversation",
        device_id=None,
    )

    async def call(name: str, *, fails: bool = False, **args: Any) -> dict[str, Any]:
        api = await llm.async_get_api(hass, llm.LLM_API_HOME_ASSISTANT, context)
        result = await api.async_call_tool(llm.ToolInput(f"{DOMAIN}__{name}", args))
        assert result.error is fails, result.data
        return result.data

    return call


async def test_context(hass: HomeAssistant, home: dict, manager, tool) -> None:
    """Asked for, a note comes with those around it. Otherwise it comes alone."""
    device = home["device"].id
    await tool("write", device_id=device, content="Flickers when dimmed.")
    await tool("write", area_id=home["area"].id, content="Breaker F3.")
    alone = await tool("read", entity_id=LAMP)
    assert "context" not in alone
    result = await tool("read", entity_id=LAMP, context=True)
    assert {(n["relation"], n["note"]) for n in result["context"]["notes"]} == {
        ("device", "Flickers when dimmed."),
        ("area", "Breaker F3."),
    }
    around = await tool("read", device_id=device, context=True)
    assert [n["relation"] for n in around["context"]["notes"]] == ["area"]


async def test_read_folder(manager, tool, vault_dir: Path) -> None:
    """All of it at once, and what doesn't fit by name."""
    await tool("write", path="Claude/Rules", content="## A\nBe nice.")
    await tool("write", path="Claude/Sub/More", content="x")
    (vault_dir / "Claude/Huge.md").write_text("y" * 70_000)
    result = await tool("read_folder", folder="Claude")
    assert [n["path"] for n in result["notes"]] == [
        "Claude/Rules.md",
        "Claude/Sub/More.md",
    ]
    assert result["too_long"] == ["Claude/Huge.md"]
    result = await tool("read_folder", folder="Claude", recursive=False)
    assert [n["path"] for n in result["notes"]] == ["Claude/Rules.md"]
    await tool("read_folder", folder="Nope", fails=True)


@pytest.mark.parametrize("options", [{CONF_START_NOTE: "Claude/Rules.md"}])
async def test_start_note(hass: HomeAssistant, manager, hass_admin_user, tool) -> None:
    """The tools an assistant begins with say what to read first."""
    context = llm.LLMContext("t", Context(user_id=hass_admin_user.id), "*", "c", None)
    api = await llm.async_get_api(hass, llm.LLM_API_HOME_ASSISTANT, context)
    said = {t.name: "'Claude/Rules.md'" in t.description for t in api.tools}
    assert said[f"{DOMAIN}__read"]
    assert said[f"{DOMAIN}__search"]
    assert not said[f"{DOMAIN}__write"]


async def test_secrets_are_refused(hass: HomeAssistant, manager, tool) -> None:
    """From tools and actions alike, in the text or the properties."""
    secret = "password: hunter2!x"
    refused = await tool("write", path="Net", content=secret, fails=True)
    assert "looks like" in refused["error"]
    assert "hunter2" not in refused["error"]
    await tool("edit", path="Net", properties={"token": "a8F5f167f44!"}, fails=True)
    for service, data in (
        ("write_file", {"path": "Net.md", "content": secret}),
        (
            "edit_note",
            {"path": "Net.md", "edits": [{"op": "append", "content": secret}]},
        ),
        ("add_log_entry", {"path": "Net.md", "text": secret}),
    ):
        with pytest.raises(ServiceValidationError, match="looks like"):
            await hass.services.async_call(DOMAIN, service, data, blocking=True)
    # What a person types is up to them.
    await manager.async_set_file("Net.md", secret)


@needs_git
async def test_history_and_restore(manager, tool) -> None:
    """A version can be read and brought back, over the note that was read only."""
    await tool("write", path="Net", content="VLAN 10")
    await manager.async_record()
    now = await tool("read", path="Net")
    done = await tool("write", path="Net", content="x", expected_hash=now["hash"])
    versions = (await tool("history", path="Net"))["versions"]
    assert [v["by"] for v in versions] == [["mcp"], ["mcp"]]
    old = await tool("history", path="Net", version=versions[1]["id"])
    assert old["note"] == "VLAN 10"
    args = {"path": "Net", "version": old["id"]}
    await tool("restore", **args, expected_hash=now["hash"], fails=True)
    await tool("restore", **args, expected_hash=done["hash"])
    assert (await tool("read", path="Net"))["note"] == "VLAN 10"
    await tool("history", path="Nope", fails=True)


@needs_git
async def test_recent_says_what_changed_a_note(
    hass: HomeAssistant, home: dict, manager, tool, vault_dir: Path
) -> None:
    """You, an assistant, a sync client, or nobody knows. Not Home Assistant."""
    await tool("write", path="Mcp", content="x")
    await manager.async_set_file("Both.md", "x")
    await tool("edit", path="Both", edits=[{"op": "append", "content": "y"}])
    await manager.async_set_file("Folder/In.md", "x")
    (vault_dir / "Outside.md").write_text("x")
    await manager.async_record()
    await manager.async_delete("Folder")
    changes = {c["path"]: c for c in (await tool("recent"))["changes"]}
    assert {path: change["by"] for path, change in changes.items()} == {
        "Mcp.md": ["mcp"],
        "Both.md": ["mcp", "ui"],
        "Outside.md": [],
        "Folder/In.md": ["ui"],
    }
    assert changes["Folder/In.md"]["change"] == "deleted"
    assert not changes["Folder/In.md"]["exists"]


async def test_review(hass: HomeAssistant, home: dict, manager, tool) -> None:
    """What is old, broken, gone or missing, and nothing else."""
    await tool("write", path="Old", content="Firmware 1.2 (Stand 2020-01-01).")
    await tool("write", path="New", content="Stand 2020-01-01, geprüft 2999-01-01.")
    links = (
        "[[Nope]] [[Old]] [[Old#Part]] [[light.kitchen_ceiling|lamp]] "
        "[[sensor.kitchen_ceiling_rssi]] ![[pump.png]] `[[code]]` "
        "[[Home Assistant/Entities/sensor.kitchen_ceiling_rssi|signal]]"
    )
    await tool("write", path="Links", content=links)
    review = await tool("review")
    assert [n["path"] for n in review["outdated"]["notes"]] == ["Old.md"]
    assert review["broken_links"] == {
        "count": 1,
        "notes": [{"path": "Links.md", "link": "Nope", "name": None}],
    }
    empty = {n["name"] for n in review["without_a_note"]["notes"]}
    assert empty == {"Kitchen", "Ceiling lamp"}
    assert review["removed_from_home_assistant"]["count"] == 0
    await tool("write", device_id=home["device"].id, content="x")
    assert (await tool("review"))["without_a_note"]["count"] == 1


async def test_ui_commands(
    hass: HomeAssistant, home: dict, manager, hass_ws_client
) -> None:
    """Merging on save, showing where that fails, and the logbook button."""
    ws = await hass_ws_client(hass)

    async def send(kind: str, **data: Any) -> dict[str, Any]:
        await ws.send_json_auto_id({"type": f"notes_vault/{kind}", **data})
        return await ws.receive_json()

    base = "## A\na\n\n## B\nb"
    first = (await send("set", path="N.md", note=base))["result"]
    theirs = base.replace("b", "their b")
    await manager.async_set_file("N.md", theirs)
    mine = base.replace("a", "my a")
    edit = {"path": "N.md", "hash": first["hash"], "base": base}
    merged = await send("set", note=mine, **edit)
    assert merged["result"]["note"] == "## A\nmy a\n\n## B\ntheir b"

    clash = base.replace("b", "my b")
    refused = await send("set", note=clash, **edit)
    assert refused["error"]["code"] == "changed"
    shown = (await send("merge", note=clash, base=base, path="N.md"))["result"]
    assert {"mine": "my b", "theirs": "their b"} in shown["chunks"]
    assert shown["hash"] == merged["result"]["hash"]

    await send("log", device_id=home["device"].id, text="New battery")
    note = (await send("get", device_id=home["device"].id))["result"]["note"]
    assert ": New battery" in note
    assert (await send("review"))["success"]
    assert (await send("recent"))["success"]


async def test_query_tool(hass: HomeAssistant, home: dict, manager, tool) -> None:
    """By an expression or a base, which an assistant can also write."""
    found = await tool("query", where='ha_type == "area"', show=["name"])
    assert [n["name"] for n in found["notes"]] == ["Kitchen"]
    bad = await tool("query", where="nope(", fails=True)
    assert bad["error"].endswith("In: nope(")
    await tool("query", base="Rooms", where="x", fails=True)

    base = "views: [{type: table, name: Lamps, order: [file.name, area]}]"
    await tool("write", path="Mine.base", content=base)
    bad = await tool("write", path="Bad.base", content="views: 1", fails=True)
    assert "has to be a list of views" in bad["error"]
    rows = await tool("query", base="Mine.base", view="Lamps", limit=1)
    assert rows["shown"] == 1
    read = await tool("read", path="Mine.base")
    assert read["note"] == base
    await tool("delete", path="Mine.base", expected_hash=read["hash"])
    grouped = await tool("query", base="Devices", view="By room")
    assert grouped["groups"][0]["group"].endswith("|Kitchen]]")


async def test_tag_tools(manager, tool) -> None:
    """Seen first, then changed."""
    await tool("write", path="A", content="x", properties={"tags": ["alt"]})
    assert (await tool("tags"))["tags"] == [{"tag": "alt", "notes": 1}]
    plan = await tool("rename_tag", tag="alt", to="neu")
    assert plan == {"would_change": ["A.md"]}
    await tool("rename_tag", tag="alt", to="neu", apply=True)
    assert (await tool("tags"))["tags"] == [{"tag": "neu", "notes": 1}]
