# HD Satelit (MIC2412G, class hds-nucleu-gazda): an image started from the multiboot of others (EgamiBoot, OpenMultiboot, NeoBoot, Barry Allen,
# MOH Boot) runs on the kernel of the image in the memory, so the kernel partition and /boot are not its own: this package writes nothing there.
# In the memory and in the slots of the receiver (linuxrootfsN, a partition) it goes on. The same rules as HdsPazaModel.multibootStrain.
# HDS_ROOT: a folder with a false root, for the tests.
hds_multiboot_strain() {
	[ -e "$HDS_ROOT/.multinfo" ] && return 0
	case "$(cat "$HDS_ROOT/.bainfo" 2>/dev/null)" in ""|Flash) ;; *) return 0 ;; esac
	hds_root= hds_sub=
	for hds_arg in $(cat "$HDS_ROOT/proc/cmdline" 2>/dev/null); do
		case $hds_arg in
			moh_image=?*) return 0 ;;      # empty: the image in the memory, started from the menu of MOH Boot
			root=*) hds_root=${hds_arg#root=} ;;
			rootsubdir=*) hds_sub=${hds_arg#rootsubdir=}; hds_sub=${hds_sub#/}; hds_sub=${hds_sub%/} ;;
		esac
	done
	[ -r "$HDS_ROOT/proc/self/mountinfo" ] || return 1
	# folder of the partition and its device, of the last mount on /
	hds_dir=none hds_dev= hds_old=
	while read -r _id _parent _nr hds_a hds_b hds_rest; do
		[ "$hds_b" = /oldroot ] && hds_old=1
		[ "$hds_b" = / ] || continue
		hds_dir=${hds_a#/}
		hds_dev=${hds_rest#*- }
		hds_dev=${hds_dev#* }
		hds_dev=${hds_dev%% *}
	done < "$HDS_ROOT/proc/self/mountinfo"
	[ "$hds_dir" = none ] && return 0
	case ${hds_dir##*/} in
		linuxrootfs*[!0-9]*) ;;
		linuxrootfs[0-9]*) return 1 ;;
	esac
	[ -n "$hds_dir" ] && [ "$hds_dir" = "$hds_sub" ] && return 1
	[ -n "$hds_dir$hds_old" ] && return 0
	case "$hds_root $hds_dev" in "/dev/mmcblk"*" /dev/sd"*) return 0 ;; esac
	return 1
}
if [ -z "$D" ] && hds_multiboot_strain; then
	echo "HD Satelit: the image was started from another multiboot, on the kernel of the image in the memory; the kernel is not written."
	exit 0
fi
