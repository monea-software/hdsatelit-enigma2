#!/bin/sh
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Makes /dev/kernel, the partition the kernel package writes to (postinst: dd of=/dev/kernel).
# kernel= in the command line is the name the bootloader gave. For the internal memory it is always the same partition. For a place on a
# stick or a card it is not: with one more disk connected Linux can call the same disk sdb, and /dev/sda9 is then a partition of
# another image. So the disk is taken from the root that runs now and only the number of the partition from kernel=; the partition
# must exist, must not be the root and must already hold a kernel (uImage). When one of these is not true nothing is written: the
# link goes to /dev/null and the reason is told.
# LAN2512A: kernel= itself can be of another place. The init of the older kernels stored, for the image of place 11 of a stick, the kernel of
# place 8 (and for places 5-7 a kernel of the internal memory), so the receiver runs our root on the kernel of a neighbour, and this package
# would have been written over it. On an external root the STARTUP_n that starts this root says which kernel is its own.
# HDS_ROOT: a folder with a false proc and dev, for the tests.
R=$HDS_ROOT
kernel=
for arg in $(cat "$R/proc/cmdline"); do
	case $arg in kernel=*) kernel=${arg#kernel=} ;; esac
done

refuse() {
	echo "findkerneldevice: the kernel is NOT written: $1 (kernel=$kernel)"
	echo "findkerneldevice: the kernel is NOT written: $1 (kernel=$kernel)" 2>/dev/null > "$R/dev/kmsg"
	ln -sf /dev/null "$R/dev/kernel"
	exit 0
}

# The last mount on / is the one in use (the initial one, rootfs, is under it).
nr= dir=
while read -r _id _parent dev _dir point _rest; do
	[ "$point" = / ] && nr=$dev dir=${_dir#/}
done < "$R/proc/self/mountinfo"
root=
names=" "
while read -r major minor _blocks name; do
	names="$names$name "
	[ "$major:$minor" = "$nr" ] && root=$name
done < "$R/proc/partitions"
case $root in sd*[0-9])
	own=" " uuid=
	for f in "$R"/boot/STARTUP_[0-9]* "$R"/boot/STARTUP_LINUX_[0-9]*; do
		[ -f "$f" ] || continue
		r= k= s=
		for arg in $(tr "\047\042\015" "   " < "$f"); do
			case ${arg#bootargs=} in
				root=*) r=${arg#*root=} ;;
				rootsubdir=*) s=${arg#*rootsubdir=} ;;
				kernel=/dev/*) k=${arg#*kernel=} ;;
			esac
		done
		[ -n "$k" ] && [ "$s" = "$dir" ] || continue
		case $r in
			"/dev/$root") ;;
			UUID=?*)
				[ -n "$uuid" ] || uuid=" $(blkid "$R/dev/$root" 2>/dev/null) "
				case $uuid in *" UUID=\"${r#UUID=}\" "*) ;; *) continue ;; esac ;;
			*) continue ;;
		esac
		case $own in *" $k "*) ;; *) own="$own$k " ;; esac
	done
	case $own in
		" "|*" $kernel "*) ;;
		" "*" "*" ") refuse "the STARTUP files that start $root have different kernels" ;;
		*)
			echo "findkerneldevice: started with $kernel, the kernel of another place; the one of $root is${own% }"
			kernel=${own# }
			kernel=${kernel% } ;;
	esac ;;
esac

case $kernel in
	"") exit 0 ;;
	/dev/sd*|/dev/mmcblk[1-9]*|/dev/nvme*) ;;
	*) ln -sf "$kernel" "$R/dev/kernel"; exit 0 ;;
esac

case $root in
	sd*[0-9]) disk=${root%%[0-9]*} ;;
	mmcblk[1-9]*p*|nvme*p*) disk=${root%p*}p ;;
	*) refuse "the running image is not on an external disk (${root:-unknown})" ;;
esac
part=$disk${kernel##*[!0-9]}
case $names in *" $part "*) ;; *) refuse "$part does not exist" ;; esac
[ "$part" = "$root" ] && refuse "$part is the partition of the running image"
[ "$(dd if="$R/dev/$part" bs=4 count=1 2>/dev/null)" = "$(printf "\047\005\031\126")" ] || refuse "$part does not hold a kernel"
[ "/dev/$part" = "$kernel" ] || echo "findkerneldevice: $kernel is /dev/$part now"
ln -sf "/dev/$part" "$R/dev/kernel"
