"""Put a rename right with one tap: an action or option the notes say was renamed ("`a` has been renamed to `b`") is
changed in the automations and scripts made in the editor (automations.yaml, scripts.yaml).

Only dotted names (an action, an entity) and only exact values - never part of a longer text, never a key: a plain
option name like `serial` may mean something else in an automation.
The file is copied next to itself first (….bak-update-guard-<time>), written the way Home Assistant's own editor writes
it, and the automations or scripts are reloaded."""

from __future__ import annotations

from datetime import datetime, timezone
import os
import shutil
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util.file import write_utf8_file_atomic
from homeassistant.util.yaml import dump, load_yaml

FILES = (("automation", "automations.yaml"), ("script", "scripts.yaml"))


def _swap(node: Any, old: str, new: str) -> tuple[Any, int]:
    """The node with every value that is exactly the old name changed; and how many were changed."""
    n = 0
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            out[k], m = _swap(v, old, new)
            n += m
        return out, n
    if isinstance(node, list):
        items = [_swap(x, old, new) for x in node]
        return [x for x, _ in items], sum(m for _, m in items)
    if isinstance(node, str) and node == old:
        return new, 1
    return node, 0


def fixable(old: str, new: str) -> bool:
    return "." in old and "." in new and old != new


def _items(kind: str, data: Any) -> list[tuple[str, str, Any]]:
    """(id, name, config) of each automation or script in its file."""
    if kind == "automation" and isinstance(data, list):
        return [(str(a.get("id", i)), str(a.get("alias") or a.get("id") or i), a) for i, a in enumerate(data) if isinstance(a, dict)]
    if kind == "script" and isinstance(data, dict):
        return [(k, str((v or {}).get("alias") or k), v) for k, v in data.items() if isinstance(v, dict)]
    return []


def _plan(hass: HomeAssistant, old: str, new: str) -> list[dict[str, Any]]:
    out = []
    if not fixable(old, new):
        return out
    for kind, name in FILES:
        path = hass.config.path(name)
        if not os.path.isfile(path):
            continue
        data = load_yaml(path)
        hits = [{"kind": kind, "id": i, "name": n} for i, n, cfg in _items(kind, data) if _swap(cfg, old, new)[1]]
        if hits:
            out.append({"kind": kind, "path": path, "data": data, "hits": hits})
    return out


def _write(plan: list[dict[str, Any]], old: str, new: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for p in plan:
        shutil.copy2(p["path"], f"{p['path']}.bak-update-guard-{stamp}")
        data, _ = _swap(p["data"], old, new)
        write_utf8_file_atomic(p["path"], dump(data))


async def async_preview(hass: HomeAssistant, old: str, new: str) -> list[dict[str, str]]:
    plan = await hass.async_add_executor_job(_plan, hass, old, new)
    return [h for p in plan for h in p["hits"]]


async def async_apply(hass: HomeAssistant, old: str, new: str) -> list[dict[str, str]]:
    plan = await hass.async_add_executor_job(_plan, hass, old, new)
    if not plan:
        return []
    await hass.async_add_executor_job(_write, plan, old, new)
    for kind in {p["kind"] for p in plan}:
        await hass.services.async_call(kind, "reload", blocking=True)
    return [h for p in plan for h in p["hits"]]
