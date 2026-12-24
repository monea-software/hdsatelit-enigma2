# DTU1812A (18.12.2026): Xbox One USB tuner (dib0700 + MN88472 + TDA18250) on the Qviart OG 2S 4K (og2s4k), like the
# other receivers. The qviart 4.4.176 tree (20221203) already has DVB_USB_DIB0700, DVB_USB_DVBSKY, DVB_MN88472 (staging)
# and the DIB modules =m in the og2s4k defconfig, but no Xbox One IDs in dib0700 and no TDA18250 driver. The H8 backport
# (same Linux 4.4.176 base) and the H8 DVBv5 statistics patch apply on it without fuzz, so they are reused from their
# folders, with the H8 fragment (TDA18250 as a module). Checked: olddefconfig passes do_hds_xbox_config, and tda18250.o,
# dib0700_core.o, dib0700_devices.o and mn88472.o compile with the og2s4k toolchain. Only og2s4k (the recipe also serves
# og2ott4k, which is not built here).
# The directory name starts with qviart-, so hdsatelit.conf masks this append without the meta-qviart layer.
inherit hds-xbox-kernel
# Searched after the recipe own folders, so nothing of the vendor recipe is shadowed.
FILESEXTRAPATHS:append := ":${THISDIR}/../linux-airdigital/files:${THISDIR}/../linux-vuplus/files"
SRC_URI:append:og2s4k = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg file://mn88472-dvbv5-statistici.patch"
HDS_XBOX_CONFIG_FRAGMENT:og2s4k = "xbox-usb-h8.cfg"
MACHINE_KERNEL_PR:append:og2s4k = ".xbd1"
