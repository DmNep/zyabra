#!/usr/bin/env python3
import os
import time
from pathlib import Path
from evdev import UInput, ecodes, list_devices

print("sysfs before", sorted(p.name for p in Path("/sys/class/input").iterdir()))
print("dev before", list_devices())
board = UInput({ecodes.EV_KEY: list(range(1, 128))}, name="TestBoard")
time.sleep(0.3)
print("device", board.device)
time.sleep(1.5)
print("sysfs after", sorted(p.name for p in Path("/sys/class/input").iterdir()))
proc = Path("/proc/bus/input/devices")
print("PROC")
print(proc.read_text() if proc.exists() else "no proc")
for entry in Path("/sys/class/input").iterdir():
    if not entry.name.startswith("input"):
        continue
    name = (entry / "name").read_text().strip() if (entry / "name").exists() else "?"
    kids = sorted(p.name for p in entry.iterdir())
    events = list(entry.glob("event*"))
    print(entry.name, name, "kids", kids)
    for event in events:
        dev = event / "dev"
        if dev.exists():
            print(" ", event.name, dev.read_text().strip())
print("dev after", list_devices())
board.close()
