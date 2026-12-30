"""EN: Test helpers: smartctl samples (anonymised: serial numbers and WWNs replaced) and agent report builder.
RU: Помощники для тестов: примеры smartctl (обезличены: серийные номера и WWN заменены) и сборщик отчётов агента.
"""
from __future__ import annotations

import copy
import importlib.machinery
import importlib.util
import json
import os
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = Path(__file__).resolve().parent / "samples"


def sample(name: str) -> dict:
    with open(SAMPLES / name, encoding="utf-8") as f:
        return json.load(f)


def standby_sample(dev: str = "sdz") -> dict:
    """EN: What smartctl -n standby,0 returns for a sleeping disk: no SMART data.
    RU: Что smartctl -n standby,0 возвращает для спящего диска: данных SMART нет.
    """
    return {"json_format_version": [1, 0],
            "smartctl": {"version": [7, 5], "exit_status": 0,
                         "messages": [{"string": "Device is in STANDBY mode, exit(0)", "severity": "information"}]},
            "device": {"name": f"/dev/{dev}", "info_name": f"/dev/{dev} [SAT]", "type": "sat", "protocol": "ATA"}}


def with_attr(j: dict, attr_id: int, raw: int) -> dict:
    """EN: Copy of a sample with another raw value of an ATA attribute.
    RU: Копия примера с другим значением raw у ATA-атрибута.
    """
    j = copy.deepcopy(j)
    for a in j["ata_smart_attributes"]["table"]:
        if a["id"] == attr_id:
            a["raw"]["value"] = raw
            a["raw"]["string"] = str(raw)
    return j


def with_temp(j: dict, t: int) -> dict:
    j = copy.deepcopy(j)
    j["temperature"]["current"] = t
    return j


def report(host: str = "desktop-test", disks: dict | None = None, events: list | None = None, kind: str = "tick",
           collected_at: float | None = None, boot_id: str = "11111111-2222-3333-4444-555555555555",
           new_boot: bool = False, info: dict | None = None) -> dict:
    p = {"v": 1, "id": str(uuid.uuid4()), "host": host, "agent": "1.0.0", "kind": kind,
         "collected_at": collected_at or time.time(),
         "boot": {"id": boot_id, "booted_at": time.time() - 3600, "uptime_s": 3600, "new": new_boot},
         "disks": [{"dev": d, "smartctl": j} for d, j in (disks or {}).items()],
         "events": events or []}
    if info:
        p["boot"]["info"] = info
    return p


def load_agent(state_dir: str, spool_dir: str):
    """EN: The agent is a single file without .py: load it as a module, with state/spool in temporary dirs.
    RU: Агент - один файл без .py: загружаем его как модуль, состояние и очередь во временных папках.
    """
    os.environ["HDD_AGENT_STATE"] = state_dir
    os.environ["HDD_AGENT_SPOOL"] = spool_dir
    os.environ["HDD_AGENT_CONF"] = os.path.join(state_dir, "agent.env")
    path = str(ROOT / "agent" / "hdd-agent")
    loader = importlib.machinery.SourceFileLoader("hdd_agent", path)
    spec = importlib.util.spec_from_loader("hdd_agent", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod
