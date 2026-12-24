"""How long the panel and an assistant wait, in a vault the size of a real house.

Not collected with the suite. Run it on its own:

    python -m pytest tests/bench_vault.py -s -q
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from statistics import median

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

DEVICES = 220
PER_DEVICE = 6
OWN_NOTES = 80


async def _time(name: str, func: Callable[[], Awaitable], runs: int = 5) -> None:
    took = []
    for _ in range(runs):
        start = time.perf_counter()
        await func()
        took.append((time.perf_counter() - start) * 1000)
    print(f"{name:<34}{took[0]:9.1f} ms first {median(took):9.1f} ms median")


@pytest.mark.timeout(300)
async def test_bench(
    hass: HomeAssistant, config_entry: MockConfigEntry, vault_dir: Path
) -> None:
    """Print the times."""
    source = MockConfigEntry(domain="hue")
    source.add_to_hass(hass)
    dev_reg, ent_reg = dr.async_get(hass), er.async_get(hass)
    for d in range(DEVICES):
        device = dev_reg.async_get_or_create(
            config_entry_id=source.entry_id,
            identifiers={("hue", f"d{d}")},
            name=f"Device {d}",
            manufacturer="Signify",
            model="LCT015",
        )
        for e in range(PER_DEVICE):
            entry = ent_reg.async_get_or_create(
                "sensor",
                "hue",
                f"d{d}-e{e}",
                device_id=device.id,
                config_entry=source,
                original_name=f"Sensor {e}",
                suggested_object_id=f"device_{d}_{e}",
            )
            hass.states.async_set(entry.entity_id, "1")
    for n in range(OWN_NOTES):
        note = vault_dir / "Homelab" / f"Service {n}.md"
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(
            f"---\ntags: [homelab]\n---\n# Service {n}\n"
            + f"Runs on [[Device {n}]], next to [[Service {n + 1}]].\n" * 60
        )

    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    start = time.perf_counter()
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    manager = config_entry.runtime_data
    print(f"\n{len(list(vault_dir.rglob('*.md')))} notes")
    print(f"{'first sync':<34}{(time.perf_counter() - start) * 1000:9.1f} ms")

    own = "Homelab/Service 7.md"
    generated = "Home Assistant/Devices/Device 7.md"
    entity = manager.resolve_target(entity_id="sensor.device_7_1")
    count = 0

    async def save() -> None:
        nonlocal count
        count += 1
        await manager.async_set_note(entity, f"Note {count}, see [[Service 3]].")

    async def save_file() -> None:
        nonlocal count
        count += 1
        await manager.async_set_file(own, f"Note {count}, see [[Service 3]].")

    await _time("panel: open own note", lambda: manager.async_get_file(own))
    await _time("panel: open device note", lambda: manager.async_get_file(generated))
    await _time("panel: list of notes", manager.async_tree)
    await _time("panel: save note", save_file)
    await _time("entity dialog: open", lambda: manager.async_get_note(entity))
    await _time("entity dialog: save", save)
    await _time("index after a save", manager.async_write_index)
    await _time("sync with nothing changed", manager.async_sync, 3)
    await _time("rescan", manager.async_rescan, 3)
    await _time(
        "search",
        lambda: hass.async_add_executor_job(manager.vault.search, "service signify"),
    )
