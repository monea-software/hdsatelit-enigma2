# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112A: nucleul calculatorului x64 (masina hdspc): tunerele DVB (USB si PCIe), DRM/KMS cu fbdev, intrarea (tastatura, IR
# USB, CEC pe HDMI) si sistemul de fisiere. Numai pe masina hdspc.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:hdspc = " file://dvb-pc.cfg file://display-pc.cfg file://input-pc.cfg file://dvb-toate.cfg file://virt-pc.cfg file://retea-pc.cfg file://live-pc.cfg"
KERNEL_FEATURES:append:hdspc = ""
# PCX1112B: linux-yocto din oe-core are COMPATIBLE_MACHINE numai pe masinile qemu*: fara randul de mai jos nucleul era SARIT pe hdspc.
# KMACHINE common-pc-64 = BSP-ul general al PC-urilor din yocto-kernel-cache (ca genericx86-64 din meta-yocto-bsp: ahci, nvme, usb, drm,
# audio HDA, retea obisnuita), nu qemux86-64 (care are numai driverele virtio); ramura de nucleu e cea standard 6.18.
COMPATIBLE_MACHINE:hdspc = "^hdspc$"
KMACHINE:hdspc = "common-pc-64"
KBRANCH:hdspc = "v6.18/standard/base"
LINUX_KERNEL_TYPE:hdspc = "standard"
