# RCG2212A: Otex Spider X 4K (machine sx88v2) has the same Linux 4.4.176 archive as OG 2S 4K and Ustym 4K S2 OTT X.
# LOT2212A: late data of a closed demux feed no longer stops the kernel.
require recipes-local/hds-dmxdev/hds-dmxdev.inc

# DPE2212A: /dev/kernel is the partition of the running image, whatever the disks are called.
require recipes-local/hds-findkernel/hds-findkernel.inc

# LAN2512A: the init of the kernel stores the start file of its own place.
require recipes-local/hds-initramfs/hds-initramfs.inc

# Octagon SX88V2 starts as SF8008: the same init, which falls back to place 1 of the internal memory when the chosen place has no image (the coordinator, 27.12.2026).
# Slot updates are installed by the native menu, never by a kernel package post-install.
pkg_postinst:kernel-image:hdssx88() {
    true
}

# The sx88v2 defconfig embeds initramfs-subdirboot. Its normal init persists STARTUP.
# Only the Spider X variant must leave the loader's selection alone.
FILESEXTRAPATHS:prepend:spiderx4k := "${THISDIR}/../hds-initramfs:${THISDIR}/files:"
SRC_URI:append:spiderx4k = " file://reface_initramfs.py file://spiderx4k-init.py"
# usb1: its early start also takes the places of a USB stick.
MACHINE_KERNEL_PR:append:spiderx4k = ".usb1"
python do_unpack:append:spiderx4k() {
    import runpy
    from pathlib import Path
    base = Path(d.getVar("UNPACKDIR"))
    runpy.run_path(str(base / "spiderx4k-init.py"))["adapt"](base)
}

# The native slot installer supplies the kernel. A package update must never
# run the machine recipe's dd against /dev/kernel.
pkg_postinst:kernel-image:spiderx4k() {
    true
}
