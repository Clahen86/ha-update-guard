"""What other Update Guard users saw: how many installed a version, and how many had something stop working after it.

Each installation tells, after its own after-check, only this: which update (Home Assistant, an app's slug, a HACS
integration's domain or a firmware's title), the version, and whether something stopped working. No names, no
entities, nothing about the home. Only when "send anonymously" is on (the same switch as the error reports), and
the numbers are only shown once at least MIN_SHOWN installations have told about a version.
"""

from __future__ import annotations

import logging
import os
import time
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import notes
from .const import DOMAIN, KIND_APP, KIND_CORE, KIND_HACS, LEVEL_CHECK, LEVEL_SAFE, STORE_PLATFORMS

if TYPE_CHECKING:
    from .coordinator import UpdateGuardCoordinator

_LOGGER = logging.getLogger(__name__)
MIN_SHOWN = 3  # fewer than this: nothing shown (too few to mean anything, and nobody can be told apart)
WARN_MIN = 10  # installations before the share of problems can make an update "check first"
WARN_SHARE = 0.15
WARN_BAD = 3
FRESH_S = 6 * 3600


def key_of(hass: HomeAssistant, entity_id: str | None, kind: str, coordinator: UpdateGuardCoordinator | None = None) -> str | None:
    """The same name for the same software in every home: core, app:<slug>, hacs:<domain>, fw:<platform>:<title>."""
    if kind == KIND_CORE:
        return "core"
    if not entity_id:
        return None
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None:
        return None
    if kind == KIND_APP and entry.platform == "hassio":
        return f"app:{entry.unique_id.removesuffix('_version_latest')}"[:80]
    if kind == KIND_HACS and entry.platform in STORE_PLATFORMS and coordinator is not None:
        domain = coordinator._hacs_domain(entry.unique_id, entry)  # noqa: SLF001 - cards and themes have none
        return f"hacs:{domain}"[:80] if domain else None
    state = hass.states.get(entity_id)
    title = str((state.attributes.get("title") if state else None) or "").strip()
    # Firmware: only by the software's own title (a device's name is the user's own and never sent)
    return f"fw:{entry.platform}:{title.lower()}"[:80] if title and entry.platform else None


class Community:
    def __init__(self, hass: HomeAssistant, coordinator: UpdateGuardCoordinator) -> None:
        self.hass, self.coordinator = hass, coordinator
        self.counts: dict[str, dict[str, int]] = {}
        self._asked: dict[str, float] = {}

    def _support(self):
        return self.hass.data.get(f"{DOMAIN}_support")

    async def tell(self, key: str | None, version: str, ok: bool) -> None:
        """After an update: did something stop working (only what belongs to it)."""
        s = self._support()
        if not key or not version or s is None or not s.share or os.environ.get("PYTEST_CURRENT_TEST"):
            return
        await s._post("/t", {"kind": "update", "install": s.d.get("install"), "key": key,  # noqa: SLF001
                             "ver": str(version)[:40], "ok": bool(ok), "version": s.version()})

    async def fetch(self, pairs: list[str]) -> None:
        """The numbers for these key@version pairs, at most every 6 hours each."""
        s = self._support()
        if s is None or not s.share:
            return
        now = time.time()
        want = [p for p in pairs if now - self._asked.get(p, 0) > FRESH_S][:60]
        if not want or os.environ.get("PYTEST_CURRENT_TEST"):
            return
        for p in want:
            self._asked[p] = now
        got = await s._post("/community", {"install": s.d.get("install"), "keys": want}, timeout=15)  # noqa: SLF001
        if isinstance(got, dict) and isinstance(got.get("counts"), dict):
            for k, v in got["counts"].items():
                if isinstance(v, dict):
                    self.counts[k] = {"n": int(v.get("n") or 0), "bad": int(v.get("bad") or 0)}

    async def mark(self, updates: list[dict[str, Any]]) -> None:
        """Puts the numbers on each update - and many with trouble after it makes it "check first"."""
        pairs = {}
        for u in updates:
            k = key_of(self.hass, u.get("entity_id"), u["kind"], self.coordinator)
            if k and u.get("latest"):
                pairs[id(u)] = f"{k}@{u['latest']}"
        try:
            await self.fetch(sorted(set(pairs.values())))
        except Exception:  # noqa: BLE001 - never in the way of the check
            _LOGGER.debug("Community numbers not fetched", exc_info=True)
        for u in updates:
            c = self.counts.get(pairs.get(id(u), ""))
            if not c or c["n"] < MIN_SHOWN:
                continue
            u["community"] = c
            if c["n"] >= WARN_MIN and c["bad"] >= WARN_BAD and c["bad"] / c["n"] >= WARN_SHARE:
                text = self.coordinator._text("f_community").format(n=c["n"], bad=c["bad"])  # noqa: SLF001
                u["findings"].append(notes.Finding(title="", text=text, source="reports", affects="maybe").as_dict())
                if u["level"] == LEVEL_SAFE:
                    u["level"] = LEVEL_CHECK
