# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# UBI allocates the bad-block pool on attach, before volume autoresize.
# Keep nonzero vendor limits and leave non-UBI kernels alone.
python hds_ubi_reserve() {
    import pathlib
    import re
    config = pathlib.Path(d.getVar("B")) / ".config"
    text = config.read_text()
    if not re.search(r"^CONFIG_MTD_UBI=[ym]$", text, re.M):
        return
    key = "CONFIG_MTD_UBI_BEB_LIMIT"
    if not re.search("^" + key + "=0$", text, re.M):
        return
    config.write_text(re.sub("^" + key + "=0$", key + "=20", text, flags=re.M))
    bb.build.exec_func("hds_ubi_oldconfig", d)
    if not re.search("^" + key + "=[1-9][0-9]*$", config.read_text(), re.M):
        bb.fatal("UBI bad-block reserve still disabled after kernel configuration")
}

hds_ubi_oldconfig() {
    if grep -qw olddefconfig ${S}/scripts/kconfig/Makefile; then
        oe_runmake -C ${S} O=${B} olddefconfig
    else
        oe_runmake -C ${S} O=${B} oldnoconfig
    fi
}

python __anonymous() {
    if not bb.data.inherits_class("kernel", d):
        return
    formats = set((d.getVar("IMAGE_FSTYPES") or "").split())
    if formats.intersection(("ubi", "multiubi", "ubifs")) or d.getVar("MACHINE") in ("h8", "h8se"):
        d.appendVarFlag("do_configure", "postfuncs", " hds_ubi_reserve")
}
