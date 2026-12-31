#!/bin/sh
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# HD Satelit OS, live start of the .iso (called by udev, /etc/udev/rules.d/automount.rules): mounts, read-only, only what the system can start from:
# a DVD, a stick written with the .iso, or a USB stick with the files of the .iso copied on it. The disks of the computer are left alone.
[ "$ACTION" = add ] || [ "$ACTION" = change ] || exit 0
[ -b "$DEVNAME" ] || exit 0
name=${DEVNAME##*/}
case "$name" in loop*|ram*|zram*|dm-*|md*|mtdblock*) exit 0 ;; esac
case "$ID_FS_TYPE" in
	iso9660|udf) ;;
	vfat|exfat) case "$DEVPATH" in */usb[0-9]*) ;; *) exit 0 ;; esac ;;
	"") [ "$(cat "/sys/block/$name/device/media" 2>/dev/null)" = cdrom ] || case "$name" in sr[0-9]*) ;; *) exit 0 ;; esac ;;
	*) exit 0 ;;
esac
grep -q "^$DEVNAME " /proc/mounts && exit 0
mkdir -p "/run/media/$name"
mount -o ro "$DEVNAME" "/run/media/$name" 2>/dev/null || rmdir "/run/media/$name" 2>/dev/null
exit 0
