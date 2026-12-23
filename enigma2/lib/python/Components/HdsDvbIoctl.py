# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Linux DVB demux requests shared by section and PES readers."""

import struct


def _three_direction_bits():
    # The process ABI takes precedence over the kernel machine name.
    try:
        with open("/proc/self/exe", "rb") as executable:
            header = executable.read(20)
        if (len(header) == 20 and header[:4] == b"\x7fELF"
                and header[4] in (1, 2) and header[5] in (1, 2)):
            machine = int.from_bytes(header[18:20], "little" if header[5] == 1 else "big")
            return machine in (2, 8, 18, 20, 21, 43, 0x9026)
    except OSError:
        pass
    import platform
    return platform.machine().lower().startswith(("mips", "ppc", "powerpc", "sparc", "alpha"))


class Dmx:
    def __init__(self):
        # Linux _IO and _IOW use different direction fields on these ABIs.
        none, write = (1 << 29, 4 << 29) if _three_direction_bits() else (0, 1 << 30)
        base = ord("o") << 8
        self.start = none | base | 41
        self.stop = none | base | 42
        self.set_filter = write | (struct.calcsize("@H16s16s16sII") << 16) | base | 43
        self.set_pes_filter = write | (struct.calcsize("=H2xIIII") << 16) | base | 44
        self.set_buffer_size = none | base | 45
        self.add_pid = write | (struct.calcsize("H") << 16) | base | 51
        self.remove_pid = write | (struct.calcsize("H") << 16) | base | 52
