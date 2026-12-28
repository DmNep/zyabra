#!/usr/bin/env python3
"""Mock of the KDE Plasma keyboard D-Bus service (org.kde.keyboard).

Same interface as plasma-workspace/components/keyboardlayout:
  org.kde.KeyboardLayouts.getLayoutsList -> a(sss)
  org.kde.KeyboardLayouts.getLayout      -> u
  org.kde.KeyboardLayouts.setLayout(u)   -> b
  signal layoutChanged(u)

The starting layouts mirror the CachyOS report from issue #4:
busctl: "us","","English (US)","ru","","Russian", getLayout -> 0.
"""

import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop

LAYOUTS = [
    ("us", "", "English (US)"),
    ("ru", "", "Russian"),
]


class Layouts(dbus.service.Object):
    def __init__(self, bus, object_path):
        super().__init__(bus, object_path)
        self._layout = 0

    @dbus.service.method("org.kde.KeyboardLayouts", out_signature="a(sss)")
    def getLayoutsList(self):
        print("CALL getLayoutsList", flush=True)
        return dbus.Array(
            [dbus.Struct(list(item), signature="sss") for item in LAYOUTS],
            signature="(sss)",
        )

    @dbus.service.method("org.kde.KeyboardLayouts", out_signature="u")
    def getLayout(self):
        print(f"CALL getLayout -> {self._layout}", flush=True)
        return self._layout

    @dbus.service.method("org.kde.KeyboardLayouts", in_signature="u", out_signature="b")
    def setLayout(self, layout):
        layout = int(layout)
        if not 0 <= layout < len(LAYOUTS):
            print(f"CALL setLayout({layout}) -> false", flush=True)
            return False
        print(f"CALL setLayout({layout}) -> true", flush=True)
        self._layout = layout
        self.layoutChanged(dbus.UInt32(layout))
        return True

    @dbus.service.signal("org.kde.KeyboardLayouts", signature="u")
    def layoutChanged(self, layout):
        pass


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = dbus.service.BusName("org.kde.keyboard", bus)
    Layouts(bus, "/Layouts")
    print("MOCK READY", flush=True)
    from gi.repository import GLib

    GLib.MainLoop().run()


if __name__ == "__main__":
    sys.exit(main())
