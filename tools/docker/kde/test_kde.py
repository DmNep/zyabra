#!/usr/bin/env python3
"""Run Zyabra under Plasma-like conditions: Wayland, XWayland shows only us.

The D-Bus service org.kde.keyboard is mocked (kde/mock_kde.py) with the exact
layouts from issue #4: us + ru, active us. There is no X at all in this test,
the way a pure Wayland Plasma session with XWayland not exporting layouts is
closest in a container. If Zyabra read layouts from XKB it would refuse to
start. The test proves it reads and switches layouts through D-Bus instead.
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from test_session import (  # noqa: E402
    KEY,
    assert_only,
    build,
    downs,
    ensure_uinput,
    find_output,
    materialize_new,
    names,
    press,
    sysfs_inputs,
    watch_inputs,
)

import dbus  # noqa: E402

MOCK = Path(__file__).parent / "mock_kde.py"


class MockLayouts:
    """Client-side view of the mock: getLayout via the same D-Bus calls Zyabra makes."""

    def __init__(self):
        self.bus = dbus.SessionBus()
        self.proxy = self.bus.get_object("org.kde.keyboard", "/Layouts")
        self.iface = dbus.Interface(self.proxy, "org.kde.KeyboardLayouts")

    def layout(self):
        return int(self.iface.getLayout())

    def list_(self):
        return [(str(a), str(b), str(c)) for a, b, c in self.iface.getLayoutsList()]

    def settle(self, layout):
        """Pretend the user switched layouts by hand, so the case starts clean.

        Also drains the stream of events Zyabra is still emitting, so nothing
        from the previous case leaks into this one.
        """
        while self.layout() != layout:
            self.iface.setLayout(layout)
            time.sleep(0.05)


def start_mock():
    # One session bus for the whole test: the mock and Zyabra share it,
    # the way both share the Plasma session bus on a real desktop.
    log = open("/tmp/mock-kde.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        ["dbus-run-session", "--", sys.executable, str(MOCK)],
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.time() + 10
    while time.time() < deadline:
        text = Path("/tmp/mock-kde.log").read_text(encoding="utf-8", errors="replace")
        if "MOCK READY" in text:
            break
        if proc.poll() is not None:
            raise SystemExit("мок не поднялся:\n" + text)
        time.sleep(0.05)
    else:
        proc.kill()
        raise SystemExit("мок не поднялся:\n" + text)
    address = wait_address(proc, time.time() + 5)
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = address
    print("session bus:", address, flush=True)
    return proc, log


def wait_address(proc, deadline):
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        try:
            for path in Path("/proc").glob("[0-9]*/environ"):
                try:
                    env = path.read_bytes().decode("utf-8", "replace")
                except OSError:
                    continue
                for item in env.split("\0"):
                    if item.startswith("DBUS_SESSION_BUS_ADDRESS="):
                        return item.split("=", 1)[1]
        except OSError:
            pass
        time.sleep(0.05)
    raise SystemExit("dbus-run-session не выдал DBUS_SESSION_BUS_ADDRESS")


def run_cases(binpath, board, mock, log_path, passed, cases):
    # One process, the way a session runs Zyabra all day. A reader busy with a
    # device that just died can miss what the rewrite emits, so after each case
    # a fresh reader is opened before anything else.
    log = open(log_path, "w", encoding="utf-8")
    app = subprocess.Popen([binpath], stdout=log, stderr=subprocess.STDOUT, cwd="/tmp")
    try:
        for label, settle_to, typed, expected, layout in cases:
            mock.settle(settle_to)
            output = find_output()
            time.sleep(0.4)
            if app.poll() is not None:
                print("FAIL Зябра вышла сразу:", log_path.read_text(), flush=True)
                return False
            press(board, typed[:-1])
            time.sleep(0.15)
            press(board, [typed[-1]])
            # The reader may sit on a device that just died and miss part of the
            # rewrite, so read in rounds and stitch: each round is either the
            # continuation of what is collected or junk that starts over.
            expected_codes = [KEY[n] for n in expected]
            got = []
            for _ in range(8):
                batch = downs(output.take_quiet(quiet=0.8, limit=8.0))
                if not batch:
                    break
                if expected_codes[len(got): len(got) + len(batch)] == batch:
                    got += batch
                    if got == expected_codes:
                        break
                else:
                    got = batch[:]
            passed = expect(label, [(code, 1) for code in got], expected_codes, layout, mock, passed)
        print("лог Зябры:", log_path.read_text(encoding="utf-8", errors="replace").strip(), flush=True)
        return passed
    finally:
        app.terminate()
        try:
            app.wait(timeout=2)
        except subprocess.TimeoutExpired:
            app.kill()
        log.close()


def expect(label, events, expected, layout, mock, passed):
    got = downs(events)
    actual = mock.layout()
    ok = got == expected and actual == layout
    print(f"{'ok' if ok else 'FAIL'} {label}: клавиши {names(got)}; Plasma layout {actual}", flush=True)
    if not ok:
        print(f"  ждал {names(expected)}; Plasma layout {layout}", flush=True)
    return passed and ok


def expect_fail(label, app, log_path, passed):
    try:
        code = app.wait(timeout=5)
    except subprocess.TimeoutExpired:
        code = None
    text = log_path.read_text(encoding="utf-8", errors="replace")
    ok = code is not None and code != 0
    print(f"{'ok' if ok else 'FAIL'} {label}: код {code}; лог: {text.strip()[:200]}", flush=True)
    return passed and ok


def main():
    os.environ.pop("SWAYSOCK", None)
    os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
    os.environ.pop("DISPLAY", None)
    os.makedirs("/tmp/runtime", exist_ok=True)
    os.environ["XDG_RUNTIME_DIR"] = "/tmp/runtime"
    os.environ["XDG_CURRENT_DESKTOP"] = "KDE"

    ensure_uinput()
    build()

    host_inputs = sysfs_inputs()
    stop_watch = threading.Event()
    threading.Thread(target=watch_inputs, args=(host_inputs, stop_watch), daemon=True).start()
    from evdev import UInput, ecodes

    board = UInput({ecodes.EV_KEY: list(range(1, 128))}, name="TestBoard")
    time.sleep(0.3)
    assert_only({"TestBoard"})

    binpath = os.environ.get("ZYABRA_BIN", "/tmp/target/debug/zyabra")
    log_path = Path("/tmp/zyabra-kde.log")
    passed = True

    # 1. Without the Plasma service Zyabra refuses to start, even with a keyboard.
    log = open(log_path, "w", encoding="utf-8")
    app = subprocess.Popen([binpath], stdout=log, stderr=subprocess.STDOUT, cwd="/tmp")
    passed = expect_fail("без org.kde.keyboard Зябра не стартует", app, log_path, passed)
    log.close()

    # 2. With the mock: layouts come from D-Bus, switching goes through setLayout.
    # One case per fresh start: each run creates a new virtual output device,
    # and a reader that is still busy can miss it.
    mock_proc, mock_log = start_mock()
    print("мок org.kde.keyboard поднялся", flush=True)
    mock = MockLayouts()
    print("список у мока:", mock.list_(), flush=True)
    if mock.layout() != 0:
        print(f"FAIL старт мока: layout {mock.layout()}, ожидался 0 (us)", flush=True)
        passed = False

    passed = run_cases(
        binpath, board, mock, log_path, passed,
        [
            (
                "ghbdtn на us становится привет, Plasma переключена на ru",
                0,
                ["G", "H", "B", "D", "T", "N", "SPACE"],
                ["G", "H", "B", "D", "T", "N"] + ["BACKSPACE"] * 6
                + ["G", "H", "B", "D", "T", "N", "SPACE"],
                1,
            ),
            (
                "hello на ru становится english, Plasma вернулась на us",
                1,
                ["H", "E", "L", "L", "O", "SPACE"],
                ["H", "E", "L", "L", "O"] + ["BACKSPACE"] * 5
                + ["H", "E", "L", "L", "O", "SPACE"],
                0,
            ),
        ],
    )

    stop_watch.set()
    board.close()
    mock_proc.terminate()
    try:
        mock_log.close()
    except OSError:
        pass
    print("лог мока:", Path("/tmp/mock-kde.log").read_text(encoding="utf-8", errors="replace").strip(), flush=True)
    print("ИТОГ", "пройдено" if passed else "есть ошибки", flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
