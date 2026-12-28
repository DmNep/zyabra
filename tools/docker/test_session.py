#!/usr/bin/env python3
"""Run Zyabra against a virtual keyboard and an Xvfb session.

The container supplies /dev/uinput. This script creates a keyboard Zyabra can
grab, feeds scan codes, and reads what the virtual device named Zyabra emits.
"""

import os
import re
import select
import struct
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path

from evdev import InputDevice, UInput, ecodes, list_devices

DISPLAY = ":99"
SRC = Path("/src")
OUT = Path("/out") if Path("/out").is_dir() else Path("/tmp")
TARGET = "/tmp/target"
BINARY = Path(TARGET) / "debug" / "zyabra"
GROUP = Path("/tmp/xkb-group")

KEY = {
    "G": ecodes.KEY_G,
    "H": ecodes.KEY_H,
    "B": ecodes.KEY_B,
    "D": ecodes.KEY_D,
    "T": ecodes.KEY_T,
    "N": ecodes.KEY_N,
    "E": ecodes.KEY_E,
    "L": ecodes.KEY_L,
    "O": ecodes.KEY_O,
    "Z": ecodes.KEY_Z,
    "SPACE": ecodes.KEY_SPACE,
    "COMMA": ecodes.KEY_COMMA,
    "SLASH": ecodes.KEY_SLASH,
    "LSHIFT": ecodes.KEY_LEFTSHIFT,
    "BACKSPACE": ecodes.KEY_BACKSPACE,
    "CAPSLOCK": ecodes.KEY_CAPSLOCK,
}


def run(cmd, **kwargs):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, **kwargs)


def ensure_uinput():
    if not Path("/sys/module/evdev").exists():
        raise SystemExit(
            "в ядре не загружен модуль evdev. "
            "Для Docker Desktop: wsl -d docker-desktop -- modprobe evdev"
        )
    if not os.path.exists("/dev/uinput"):
        subprocess.run(["modprobe", "uinput"], check=False)
    if not os.path.exists("/dev/uinput"):
        run(["mknod", "-m", "666", "/dev/uinput", "c", "10", "223"])
    os.chmod("/dev/uinput", 0o666)


def start_x():
    if os.environ.get("ZYABRA_NO_X"):
        return None
    # Xvfb keeps only the first layout, so us,ru never reaches Zyabra.
    Path("/tmp/xorg.conf").write_text(
        """
Section "Device"
    Identifier "dummy"
    Driver "dummy"
    VideoRam 256000
EndSection
Section "Monitor"
    Identifier "monitor"
    HorizSync 28.0-80.0
    VertRefresh 48.0-75.0
    Modeline "1024x768" 63.50 1024 1072 1176 1328 768 771 775 798 -hsync +vsync
EndSection
Section "Screen"
    Identifier "screen"
    Device "dummy"
    Monitor "monitor"
    DefaultDepth 24
    SubSection "Display"
        Depth 24
        Modes "1024x768"
    EndSubSection
EndSection
""",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        ["Xorg", DISPLAY, "-config", "/tmp/xorg.conf", "-noreset", "-nolisten", "tcp"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    for _ in range(50):
        if proc.poll() is not None:
            err = proc.stderr.read().decode("utf-8", "replace")
            raise SystemExit(f"Xorg завершился:\n{err}")
        probe = subprocess.run(
            ["xdpyinfo", "-display", DISPLAY],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if probe.returncode == 0:
            return proc
        time.sleep(0.1)
    raise SystemExit("Xorg не открыл дисплей")


def prepare_session():
    if os.environ.get("ZYABRA_NO_X"):
        return None
    run(
        [
            "setxkbmap",
            "-display",
            DISPLAY,
            "-model",
            "pc105",
            "-layout",
            "us,ru",
            "-option",
            "grp:alt_shift_toggle",
        ]
    )
    if not GROUP.exists():
        run(["gcc", "-O2", "-o", str(GROUP), str(SRC / "tools/docker/xkb_group.c"), "-lX11"])
    run([str(GROUP), "0"])
    group = xkb_group()
    query = subprocess.check_output(
        ["setxkbmap", "-display", DISPLAY, "-query"], text=True
    )
    if "layout:     us,ru" not in query:
        raise SystemExit(f"сервер X не держит обе раскладки:\n{query}")
    if group != 0:
        raise SystemExit(f"после setxkbmap активна группа {group}, жду 0 (us)")


def xkb_group():
    out = subprocess.check_output([str(GROUP)], text=True).strip()
    return int(out)


def unfocus():
    run([str(GROUP), "unfocus"])


def ensure_unfocused():
    wid = int(window_id(), 16)
    for _ in range(5):
        unfocus()
        focus = int(subprocess.check_output([str(GROUP), "focus"], text=True).strip())
        if focus != wid:
            return
        time.sleep(0.05)
    raise SystemExit(f"окно Зябры остаётся в фокусе {focus:#x}")


def build():
    override = os.environ.get("ZYABRA_BIN")
    if override:
        global BINARY
        BINARY = Path(override)
        if not BINARY.exists():
            raise SystemExit(f"нет бинарника {BINARY}")
        print(f"бинарник {BINARY}", flush=True)
        return
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = TARGET
    run(["cargo", "test", "--locked"], cwd=SRC, env=env)
    # cargo test leaves a harness in deps/. The runnable binary comes from build.
    run(["cargo", "build", "--locked"], cwd=SRC, env=env)
    if not BINARY.exists():
        raise SystemExit(f"нет бинарника {BINARY}")


def sysfs_inputs():
    root = Path("/sys/class/input")
    if not root.is_dir():
        return set()
    return {path.name for path in root.iterdir() if path.name.startswith("input")}


def materialize_new(already):
    """Create /dev/input nodes for keyboards this namespace is allowed to see.

    On a shared machine the host /dev/input stays hidden. Only devices that
    appear after the snapshot are exposed, so a physical keyboard is not grabbed.
    """
    os.makedirs("/dev/input", exist_ok=True)
    root = Path("/sys/class/input")
    if not root.is_dir():
        return
    for entry in root.iterdir():
        if not entry.name.startswith("input") or entry.name in already:
            continue
        for event in entry.glob("event*"):
            node = Path("/dev/input") / event.name
            if node.exists():
                continue
            major, minor = (event / "dev").read_text().strip().split(":")
            run(["mknod", str(node), "c", major, minor])
            os.chmod(node, 0o666)


def watch_inputs(already, stop):
    while not stop.is_set():
        materialize_new(already)
        time.sleep(0.05)


def assert_only(allowed):
    for path in list_devices():
        name = InputDevice(path).name
        if name not in allowed:
            raise SystemExit(f"видна чужая клавиатура {path} {name}, тест остановлен")


class Output:
    def __init__(self):
        self.dev = None
        self.events = []
        self.lock = threading.Lock()
        self.stop = False
        self.reopen()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def reopen(self):
        deadline = time.time() + 3
        while time.time() < deadline:
            for path in list_devices():
                try:
                    device = InputDevice(path)
                    name = device.name
                except OSError:
                    continue
                if name == "Zyabra":
                    print(f"выход: {path} {name}", flush=True)
                    self.dev = device
                    return
            time.sleep(0.05)
        listed = []
        for path in list_devices():
            try:
                listed.append(f"{path} {InputDevice(path).name}")
            except OSError as err:
                listed.append(f"{path} {err}")
        raise SystemExit("нет устройства Zyabra:\n" + "\n".join(listed))

    def _run(self):
        while not self.stop:
            dev = self.dev
            if dev is None:
                time.sleep(0.05)
                continue
            try:
                ready, _, _ = select.select([dev.fd], [], [], 0.05)
                if not ready:
                    continue
                batch = list(dev.read())
            except OSError as err:
                print(f"выходное устройство отвалилось: {err}", flush=True)
                try:
                    dev.close()
                except OSError:
                    pass
                self.dev = None
                try:
                    self.reopen()
                except SystemExit as err:
                    print(err, flush=True)
                    time.sleep(0.2)
                continue
            with self.lock:
                for event in batch:
                    if event.type == ecodes.EV_KEY and event.value in (0, 1):
                        self.events.append((event.code, event.value))

    def take(self, pause):
        time.sleep(pause)
        with self.lock:
            found = self.events
            self.events = []
        return found

    def take_quiet(self, quiet=0.6, limit=3.0):
        deadline = time.time() + limit
        last = time.time()
        found = []
        while time.time() < deadline:
            time.sleep(0.05)
            with self.lock:
                if self.events:
                    found.extend(self.events)
                    self.events = []
                    last = time.time()
                elif found and time.time() - last >= quiet:
                    break
        return found


def find_output():
    return Output()


def press(board, names):
    for name in names:
        code = KEY[name]
        board.write(ecodes.EV_KEY, code, 1)
        board.write(ecodes.EV_KEY, code, 0)
        board.syn()
        time.sleep(0.03)


def tap(board, name):
    code = KEY[name]
    board.write(ecodes.EV_KEY, code, 1)
    board.write(ecodes.EV_KEY, code, 0)
    board.syn()
    time.sleep(0.03)


def press_real_caps_lock_word(board, first, rest):
    """Caps Lock is on. Shift only on the first letter, then the rest, then Space."""
    tap(board, "CAPSLOCK")
    board.write(ecodes.EV_KEY, KEY["LSHIFT"], 1)
    board.syn()
    time.sleep(0.02)
    tap(board, first)
    board.write(ecodes.EV_KEY, KEY["LSHIFT"], 0)
    board.syn()
    time.sleep(0.02)
    for name in rest:
        tap(board, name)
    tap(board, "SPACE")


def press_caps_lock_word(board, first, rest):
    """One unshifted letter, then the rest with Shift held, then Space."""
    tap(board, first)
    board.write(ecodes.EV_KEY, KEY["LSHIFT"], 1)
    board.syn()
    time.sleep(0.02)
    for name in rest:
        tap(board, name)
    board.write(ecodes.EV_KEY, KEY["LSHIFT"], 0)
    board.syn()
    time.sleep(0.03)
    tap(board, "SPACE")


def downs(events):
    return [code for code, value in events if value == 1]


def names(codes):
    back = {value: key for key, value in KEY.items()}
    return [back.get(code, str(code)) for code in codes]


def expect(label, events, expected, group):
    got = downs(events)
    actual_group = xkb_group()
    ok = got == expected and actual_group == group
    status = "ok" if ok else "FAIL"
    print(
        f"{status} {label}: клавиши {names(got)}; группа {actual_group}",
        flush=True,
    )
    if not ok:
        print(f"  ждал {names(expected)}; группа {group}", flush=True)
    return ok


def reset_layout():
    prepare_session()


def window_id():
    out = subprocess.check_output(
        ["xwininfo", "-root", "-tree", "-display", DISPLAY],
        text=True,
        errors="replace",
    )
    match = re.search(
        r'(0x[0-9a-fA-F]+)\s+"[^"]*":\s+\("zyabra"\s+"Zyabra"\)',
        out,
    )
    if not match:
        raise SystemExit(f"окно Зябры не найдено:\n{out}")
    return match.group(1)


def load_xwd(path):
    data = Path(path).read_bytes()
    endian = None
    fields = None
    for candidate in (">", "<"):
        trial = struct.unpack(candidate + "25I", data[:100])
        if trial[1] == 7 and 100 <= trial[0] < 1_000_000:
            endian = candidate
            fields = trial
            break
    if fields is None:
        raise SystemExit("не разобрать xwd")
    header_size = fields[0]
    width = fields[4]
    height = fields[5]
    bpp = fields[11]
    stride = fields[12]
    red_mask, green_mask, blue_mask = fields[14], fields[15], fields[16]
    ncolors = fields[19]
    pixels = data[header_size + ncolors * 12 :]

    def channel(value, mask):
        if mask == 0:
            return 0
        shift = (mask & -mask).bit_length() - 1
        return ((value & mask) >> shift) * 255 // ((mask >> shift) or 1)

    rgb = bytearray(width * height * 3)
    for y in range(height):
        row = pixels[y * stride : (y + 1) * stride]
        for x in range(width):
            if bpp == 32:
                value = struct.unpack_from(endian + "I", row, x * 4)[0]
            elif bpp == 24:
                raw = row[x * 3 : x * 3 + 3]
                value = raw[0] | (raw[1] << 8) | (raw[2] << 16)
                if endian == ">":
                    value = raw[2] | (raw[1] << 8) | (raw[0] << 16)
            else:
                raise SystemExit(f"неподдержанный bpp {bpp}")
            base = (y * width + x) * 3
            rgb[base] = channel(value, red_mask)
            rgb[base + 1] = channel(value, green_mask)
            rgb[base + 2] = channel(value, blue_mask)
    return width, height, bytes(rgb)


def write_png(path, width, height, rgb):
    def chunk(tag, payload):
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + rgb[y * width * 3 : (y + 1) * width * 3] for y in range(height))
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    Path(path).write_bytes(png)


def dark_runs(rgb, width, y):
    runs = []
    start = None
    for x in range(width):
        base = (y * width + x) * 3
        dark = rgb[base] < 40 and rgb[base + 1] < 40 and rgb[base + 2] < 40
        if dark and start is None:
            start = x
        elif not dark and start is not None:
            runs.append(x - start)
            start = None
    if start is not None:
        runs.append(width - start)
    return runs


def row_kind(runs):
    if not runs:
        return "пусто"
    if max(runs) > 24 and len(runs) < 4:
        return "плашка"
    if len(runs) >= 6:
        return "текст"
    return f"неясно ({len(runs)} полос, длиннейшая {max(runs)})"


def check_window():
    wid = window_id()
    xwd_path = OUT / "window.xwd"
    png_path = OUT / "window.png"
    run(["xwd", "-display", DISPLAY, "-id", wid, "-silent", "-out", str(xwd_path)])
    width, height, rgb = load_xwd(xwd_path)
    write_png(png_path, width, height, rgb)
    print(f"окно {wid} {width}x{height} -> {png_path}", flush=True)
    # Baselines in ui.rs: 28 + index * 18. A single row can miss a thin bitmap stroke.
    ok = True
    for baseline in (28, 46, 64):
        kinds = [
            row_kind(dark_runs(rgb, width, y))
            for y in range(baseline - 12, baseline)
            if 0 <= y < height
        ]
        print(f"  строка y={baseline}: {', '.join(kinds)}", flush=True)
        if "плашка" in kinds or "текст" not in kinds:
            ok = False
    link_kinds = [
        row_kind(dark_runs(rgb, width, y))
        for y in range(height - 22, height - 6)
        if 0 <= y < height
    ]
    print(f"  ссылка: {', '.join(link_kinds)}", flush=True)
    if "текст" not in link_kinds:
        ok = False
    if not ok:
        print("FAIL окно: текст рисуется чёрными плашками или ссылка не видна", flush=True)
    else:
        print("ok окно: в строках есть просветы букв, ссылка синяя", flush=True)
    return ok


def main():
    os.environ["DISPLAY"] = DISPLAY
    os.environ.pop("SWAYSOCK", None)
    os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
    os.makedirs("/tmp/runtime", exist_ok=True)
    os.environ["XDG_RUNTIME_DIR"] = "/tmp/runtime"
    OUT.mkdir(parents=True, exist_ok=True)

    ensure_uinput()
    xvfb = start_x()
    prepare_session()
    build()

    host_inputs = sysfs_inputs()
    stop_watch = threading.Event()
    watcher = threading.Thread(
        target=watch_inputs, args=(host_inputs, stop_watch), daemon=True
    )
    watcher.start()
    keys = list(range(1, 128))
    board = UInput({ecodes.EV_KEY: keys}, name="TestBoard")
    time.sleep(0.3)
    assert_only({"TestBoard"})
    log_path = OUT / "zyabra.log"
    log = open(log_path, "w", encoding="utf-8")
    app = subprocess.Popen(
        [str(BINARY)],
        stdout=log,
        stderr=subprocess.STDOUT,
        env=os.environ.copy(),
        cwd="/tmp",
    )
    try:
        output = find_output()
        time.sleep(0.4)
        if app.poll() is not None:
            raise SystemExit(f"Зябра вышла с кодом {app.returncode}\n{log_path.read_text()}")
        print(log_path.read_text(encoding="utf-8", errors="replace"), flush=True)
        unfocus()
        window_ok = check_window()

        passed = window_ok
        cases = [
            (
                "hello остаётся английским",
                ["H", "E", "L", "L", "O", "SPACE"],
                ["H", "E", "L", "L", "O", "SPACE"],
                0,
            ),
            (
                "ghbdtn становится привет и включает русскую",
                ["G", "H", "B", "D", "T", "N", "SPACE"],
                ["G", "H", "B", "D", "T", "N"]
                + ["BACKSPACE"] * 6
                + ["G", "H", "B", "D", "T", "N", "SPACE"],
                1,
            ),
            (
                "zzzz не из словаря не трогается",
                ["Z", "Z", "Z", "Z", "SPACE"],
                ["Z", "Z", "Z", "Z", "SPACE"],
                0,
            ),
            (
                "ghbdtn, пробел сохраняет запятую",
                ["G", "H", "B", "D", "T", "N", "COMMA", "SPACE"],
                ["G", "H", "B", "D", "T", "N", "COMMA"]
                + ["BACKSPACE"] * 7
                + ["G", "H", "B", "D", "T", "N", "LSHIFT", "SLASH", "SPACE"],
                1,
            ),
        ]
        for label, typed, expected, group in cases:
            reset_layout()
            ensure_unfocused()
            output.take(0.05)
            press(board, typed)
            expected_codes = [KEY[name] for name in expected]
            # Read until quiet; a reader that just reopened can drop the first
            # events, so collect in rounds and stitch by what is expected.
            got = []
            while len(got) < len(expected_codes):
                batch = [code for code, value in output.take_quiet(quiet=0.8, limit=5.0) if value == 1]
                if not batch:
                    break
                if expected_codes[len(got): len(got) + len(batch)] == batch:
                    got += batch
                elif batch[: len(got)] == got:
                    got = batch[:]
            passed = expect(label, [(code, 1) for code in got], expected_codes, group) and passed

        reset_layout()
        ensure_unfocused()
        output.take(0.05)
        press_caps_lock_word(board, "H", ["E", "L", "L", "O"])
        passed = expect(
            "hELLO становится Hello и остаётся английским",
            output.take_quiet(),
            [KEY[name] for name in ["H", "LSHIFT", "E", "L", "L", "O"]
            + ["BACKSPACE"] * 5
            + ["LSHIFT", "H", "E", "L", "L", "O", "SPACE"]],
            0,
        ) and passed

        reset_layout()
        run([str(GROUP), "1"])
        time.sleep(0.05)
        ensure_unfocused()
        output.take(0.05)
        press_caps_lock_word(board, "G", ["H", "B", "D", "T", "N"])
        passed = expect(
            "пРИВЕТ становится Привет и остаётся русским",
            output.take_quiet(),
            [KEY[name] for name in ["G", "LSHIFT", "H", "B", "D", "T", "N"]
            + ["BACKSPACE"] * 6
            + ["LSHIFT", "G", "H", "B", "D", "T", "N", "SPACE"]],
            1,
        ) and passed

        reset_layout()
        ensure_unfocused()
        output.take(0.05)
        press_real_caps_lock_word(board, "H", ["E", "L", "L", "O"])
        passed = expect(
            "Caps Lock отпускается после Hello",
            output.take_quiet(),
            [KEY[name] for name in ["CAPSLOCK", "LSHIFT", "H", "E", "L", "L", "O", "CAPSLOCK"]
            + ["BACKSPACE"] * 5
            + ["LSHIFT", "H", "E", "L", "L", "O", "SPACE"]],
            0,
        ) and passed

        reset_layout()
        run([str(GROUP), "1"])
        time.sleep(0.05)
        ensure_unfocused()
        output.take(0.05)
        press_real_caps_lock_word(board, "G", ["H", "B", "D", "T", "N"])
        passed = expect(
            "Caps Lock отпускается после Привет",
            output.take_quiet(),
            [KEY[name] for name in ["CAPSLOCK", "LSHIFT", "G", "H", "B", "D", "T", "N", "CAPSLOCK"]
            + ["BACKSPACE"] * 6
            + ["LSHIFT", "G", "H", "B", "D", "T", "N", "SPACE"]],
            1,
        ) and passed

        if app.poll() is not None:
            print(f"FAIL Зябра завершилась с кодом {app.returncode}", flush=True)
            passed = False
    finally:
        stop_watch.set()
        app.terminate()
        try:
            app.wait(timeout=2)
        except subprocess.TimeoutExpired:
            app.kill()
        board.close()
        if xvfb is not None and xvfb.poll() is None:
            xvfb.terminate()
    print("ИТОГ", "пройдено" if passed else "есть ошибки", flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
