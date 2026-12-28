#!/usr/bin/env python3
import os
import select
import time
from pathlib import Path

from evdev import InputDevice, UInput, ecodes, list_devices

os.makedirs("/dev/input", exist_ok=True)
if not os.path.exists("/dev/uinput"):
    os.system("mknod -m 666 /dev/uinput c 10 223")
board = UInput({ecodes.EV_KEY: list(range(1, 128))}, name="TestBoard")
time.sleep(0.4)
root = Path("/sys/class/input")
for entry in root.iterdir():
    if not entry.name.startswith("input"):
        continue
    name = (entry / "name").read_text().strip()
    for event in entry.glob("event*"):
        node = Path("/dev/input") / event.name
        major, minor = (event / "dev").read_text().strip().split(":")
        if not node.exists():
            os.system(f"mknod {node} c {major} {minor}")
            os.chmod(node, 0o666)
        print("node", node, "sysfs", name, f"{major}:{minor}")

print("listed", list_devices())
pid = os.fork()
if pid == 0:
    try:
        dev = InputDevice("/dev/input/event0")
        print("child opened", dev.name, flush=True)
        ready, _, _ = select.select([dev.fd], [], [], 2)
        print("child readable", bool(ready), flush=True)
        if ready:
            for event in dev.read():
                print("child event", event.type, event.code, event.value, flush=True)
    except OSError as err:
        print("child error", err.errno, err, flush=True)
    os._exit(0)

time.sleep(0.3)
board.write(ecodes.EV_KEY, ecodes.KEY_A, 1)
board.write(ecodes.EV_KEY, ecodes.KEY_A, 0)
board.syn()
os.waitpid(pid, 0)
board.close()
