#!/bin/bash
# Build and test the glibc release binary on Ubuntu 22.04.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    build-essential pkg-config libx11-dev curl ca-certificates \
    python3 python3-evdev \
    xserver-xorg-core xserver-xorg-video-dummy \
    x11-xkb-utils xkb-data xfonts-base x11-utils x11-apps kmod

modprobe evdev || true
modprobe uinput || true

version=$(sed -n 's/^version = "\(.*\)"/\1/p' /src/Cargo.toml | head -n 1)
binary="/out/zyabra-${version}-linux-x86_64"

if [[ ! -x $binary ]]; then
    if ! command -v cargo >/dev/null 2>&1; then
        curl --proto '=https' --tlsv1.2 -fsSL https://sh.rustup.rs | \
            sh -s -- -y --default-toolchain stable --profile minimal
    fi
    # shellcheck disable=SC1091
    source "$HOME/.cargo/env"
    export CARGO_TARGET_DIR=/tmp/zyabra-target
    cd /src
    cargo test --locked
    cargo build --release --locked
    install -m 0755 "$CARGO_TARGET_DIR/release/zyabra" "$binary"
fi

export ZYABRA_BIN="$binary"

python3 - <<'PY'
import os
import re
import subprocess
import sys
text = subprocess.check_output(
    ["objdump", "-T", os.environ["ZYABRA_BIN"]], text=True, errors="replace"
)
versions = set()
for match in re.findall(r"GLIBC_([0-9.]+)", text):
    versions.add(tuple(int(part) for part in match.split(".")))
print("glibc", " ".join(".".join(map(str, v)) for v in sorted(versions)))
if not versions or max(versions) > (2, 35):
    sys.exit("нужен символ glibc новее 2.35, Ubuntu 22.04 такой файл не откроет")
PY

help_out=$("$binary" --help 2>&1)
echo "$help_out" | grep -q -- '--key'
echo "$help_out" | grep -q -- '2sh'
echo "help ok"

set +e
bad_out=$("$binary" --key xyz 2>&1)
bad_code=$?
zero_out=$("$binary" --key 0 2>&1)
zero_code=$?
set -e
echo "$bad_out"
echo "$zero_out"
test "$bad_code" = 1
test "$zero_code" = 1
echo "$bad_out" | grep -q xyz
echo "bad key ok"

python3 /src/tools/docker/test_session.py

python3 - <<'PY'
import os
import subprocess
import threading
import time
from pathlib import Path
import importlib.util

spec = importlib.util.spec_from_file_location("ts", "/src/tools/docker/test_session.py")
ts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts)

os.environ["DISPLAY"] = ts.DISPLAY
os.environ.pop("SWAYSOCK", None)
os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
runtime = Path("/tmp/runtime-key")
runtime.mkdir(parents=True, exist_ok=True)
os.environ["XDG_RUNTIME_DIR"] = str(runtime)
binary = os.environ["ZYABRA_BIN"]

def dark_on_first_line():
    for _ in range(40):
        try:
            wid = ts.window_id()
            break
        except SystemExit:
            time.sleep(0.1)
    else:
        raise SystemExit("окно с --key не появилось")
    xwd = Path("/tmp/key.xwd")
    subprocess.run(
        ["xwd", "-display", ts.DISPLAY, "-id", wid, "-silent", "-out", str(xwd)],
        check=True,
    )
    width, _height, rgb = ts.load_xwd(xwd)
    dark = 0
    for y in range(16, 28):
        for x in range(width):
            base = (y * width + x) * 3
            if rgb[base] < 40 and rgb[base + 1] < 40 and rgb[base + 2] < 40:
                dark += 1
    return dark

xvfb = ts.start_x()
try:
    ts.prepare_session()
    ts.ensure_uinput()
    for stale in Path("/dev/input").glob("event*"):
        stale.unlink()
    already = ts.sysfs_inputs()
    stop_watch = threading.Event()
    watcher = threading.Thread(
        target=ts.watch_inputs, args=(already, stop_watch), daemon=True
    )
    watcher.start()
    board = ts.UInput({ts.ecodes.EV_KEY: list(range(1, 128))}, name="TestBoard")
    time.sleep(0.4)
    plain = subprocess.Popen([binary], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    plain_dark = dark_on_first_line()
    second = subprocess.run([binary, "--key", "99"], capture_output=True, text=True)
    if second.returncode != 0 or "уже запущена" not in second.stderr:
        raise SystemExit(f"повторный запуск: {second.returncode} {second.stderr!r}")
    plain.terminate()
    plain.wait(timeout=3)
    named = subprocess.Popen(
        [binary, "--key", "99"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )
    named_dark = dark_on_first_line()
    named.terminate()
    named.wait(timeout=3)
    print(f"тёмных точек в первой строке: без ключа {plain_dark}, Print Screen {named_dark}")
    if named_dark <= plain_dark:
        raise SystemExit("имя дополнительной клавиши не удлинило первую строку окна")
finally:
    if xvfb.poll() is None:
        xvfb.terminate()
print("key line ok")
PY

echo "LINUX RELEASE OK"
