#!/usr/bin/env python3
"""EN: Prints a report (format v1, as the agent sends it) built from saved `smartctl --json=c -x` outputs.
For tests of a server by hand or in CI, no disks and no agent needed:

  python3 tools/make-report.py my-pc tests/samples/ata-wd-1t.json > report.json
  curl -X POST -H "Authorization: Bearer <key of my-pc>" -H 'Content-Type: application/json' \
       --data-binary @report.json https://hdd.example.com/api/v1/report

Each file becomes one disk: sda, sdb, ... Only the standard library.
RU: Печатает отчёт (формат v1, как его шлёт агент), собранный из сохранённых выводов `smartctl --json=c -x`.
Для проверки сервера вручную или в CI, без дисков и без агента:

  python3 tools/make-report.py my-pc tests/samples/ata-wd-1t.json > report.json
  curl -X POST -H "Authorization: Bearer <ключ my-pc>" -H 'Content-Type: application/json' \
       --data-binary @report.json https://hdd.example.com/api/v1/report

Каждый файл становится одним диском: sda, sdb, ... Только стандартная библиотека.
"""
from __future__ import annotations

import json
import os
import string
import sys
import time
import uuid


def usage() -> str:
    """EN: The help from the docstring at the top of the file, one language (by the system locale).
    RU: Справка из docstring в начале файла, один язык (по локали системы).
    """
    lang = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    return __doc__.split("\nRU: ")[lang.startswith("ru")].removeprefix("EN: ")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(usage(), file=sys.stderr)
        return 2
    host, files = argv[0], argv[1:]
    disks = []
    for letter, path in zip(string.ascii_lowercase, files):
        with open(path, encoding="utf-8") as f:
            disks.append({"dev": f"sd{letter}", "smartctl": json.load(f)})
    now = time.time()
    report = {"v": 1, "id": str(uuid.uuid4()), "host": host, "agent": "make-report", "kind": "tick",
              "collected_at": now,
              "boot": {"id": str(uuid.uuid4()), "booted_at": now - 600, "uptime_s": 600, "new": True,
                       "info": {"os": "test", "kernel": "test"}},
              "disks": disks, "events": []}
    json.dump(report, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
