# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""HID maps verified on Bluetooth models, without personal addresses."""
import glob
import os
import struct
import sys

HARTA = {
    0x0c016c: 174, 0x0c0084: 352,
    0x0c016b: 365, 0x0c0007: 392,
    0x0c000a: 388, 0x0c000b: 370,
    0x0c016d: 377, 0x0c0008: 412, 0x0c0009: 407,
    0x0c0097: 393, 0x0c0221: 385, 0x0c00b7: 128,
}

# Codes confirmed via EVIOCGKEYCODE. Back remains 158 for history and editing; exit
# is chosen by the screen, not globally via remote control remapping to EXIT.
HARTA_JIO = {0x0c0224: 158, 0x0c0223: 172, 0x0c0221: 217}
HARTI = {"VUPLUS-BLE-RCU": ("vuplus_ble", HARTA), "JIO BLE Remote": ("jio_ble", HARTA_JIO)}


def aplica(cai=None, sysfs="/sys/class/input", ioctl=None):
    if ioctl is None:
        from fcntl import ioctl
    rezultat = 0
    for cale in cai if cai is not None else glob.glob("/dev/input/event*"):
        nod = os.path.basename(cale)
        if not nod.startswith("event") or not nod[5:].isdigit() or cale != "/dev/input/" + nod:
            continue
        try:
            baza = os.path.join(sysfs, nod, "device")
            with open(os.path.join(baza, "name"), encoding="ascii") as f:
                model = HARTI.get(f.read().strip())
            if model is None:
                continue
            with open(os.path.join(baza, "id/bustype"), encoding="ascii") as f:
                if int(f.read().strip(), 16) != 5:
                    continue
            nume, harta = model
            with open(cale, "rb", buffering=0) as dispozitiv:
                for scan, tasta in harta.items():
                    intrare = bytearray(struct.pack("=BBHI32s", 0, 4, 0, 0, struct.pack("<I", scan)))
                    ioctl(dispozitiv, 0x80284504, intrare, True)
                    if struct.unpack("=BBHI32s", intrare)[3] != tasta:
                        intrare = bytearray(struct.pack("=BBHI32s", 0, 4, 0, tasta, struct.pack("<I", scan)))
                        ioctl(dispozitiv, 0x40284504, intrare)
                        ioctl(dispozitiv, 0x80284504, intrare, True)
                        if struct.unpack("=BBHI32s", intrare)[3] != tasta:
                            raise OSError("keymap_readback")
            rezultat += 1
            print("[HdsBluetooth] keymap=%s verified=%d" % (nume, len(harta)))
        except (OSError, ValueError, UnicodeError) as eroare:
            print("[HdsBluetooth] keymap=bluetooth failed=%s" % type(eroare).__name__)
    return rezultat


if __name__ == "__main__":
    aplica(sys.argv[1:] or None)
