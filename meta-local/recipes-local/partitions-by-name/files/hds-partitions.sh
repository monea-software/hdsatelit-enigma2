#!/bin/sh
# Enumerate real partitions only. A trailing -(others) need not exist on disk.
links=/dev/block/by-name
mkdir -p "$links" || exit 1

# Prefer the kernel's partition name. Older kernels only expose the boot table.
boot_name() {
    awk -v disk="$1" -v number="$2" '
    {
        for (i = 1; i <= NF; i++) {
            if ($i !~ /^blkdevparts=/) continue
            count = split(substr($i, 13), tables, ";")
            for (j = 1; j <= count; j++) {
                if (index(tables[j], disk ":") != 1) continue
                n = split(substr(tables[j], length(disk)+2), parts, ",")
                if (number > n || parts[number] !~ /^[^()]+\([A-Za-z0-9_.-]+\)(ro)?$/) exit
                split(parts[number], fields, /[()]/)
                print fields[2]
                exit
            }
        }
    }' /proc/cmdline
}

scan_disk() {
    disk=${1##*/}
    for part in "$1"/"$disk"*; do
        [ -r "$part/partition" ] && [ -r "$part/uevent" ] || continue
        dev=${part##*/}
        node=/dev/$dev
        name=
        while IFS= read -r line; do
            case "$line" in PARTNAME=*) name=${line#PARTNAME=} ;; esac
        done < "$part/uevent"
        if [ "$2" = internal ] && [ -z "$name" ]; then
            name=$(boot_name "$disk" "$(cat "$part/partition")")
        fi
        case "$name" in ''|[!A-Za-z0-9_]*|*[!A-Za-z0-9_.-]*) continue ;; esac
        target=$links/$name
        if [ "$2" = external ] && [ -n "$emmc" ]; then
            # Reserve system names even if the corresponding internal node is late.
            case "$name" in
                kernel*|rootfs*|linuxkernel*|linuxrootfs*|userdata|flag|boot*|others)
                    target=$target-$dev ;;
                *) [ ! -L "$target" ] || [ "$(readlink "$target")" = "$node" ] || target=$target-$dev ;;
            esac
        elif [ -L "$target" ] && [ "$(readlink "$target")" != "$node" ]; then
            case "$(readlink "$target")" in
                /dev/sd*) [ "$2" = internal ] || target=$target-$dev ;;
                *) target=$target-$dev ;;
            esac
        fi
        [ ! -e "$target" ] || [ -L "$target" ] || continue
        ln -sfn "$node" "$target"
        if [ "$2" = internal ] && [ -d /usr/share/u-boot-bin ] && [ -e /dev/mmcblk0p7 ]; then
            mkdir -p /dev/disk/by-label /dev/disk/by-partlabel
            ln -sfn "$node" "/dev/disk/by-label/$name"
            ln -sfn "$node" "/dev/disk/by-partlabel/$name"
            [ -e "/dev/$name" ] || ln -s "$node" "/dev/$name"
        fi
    done
}

emmc=
for diskpath in /sys/block/mmcblk[0-9]*; do
    [ -r "$diskpath/device/type" ] || continue
    case "${diskpath##*/}" in *boot*|*rpmb) continue ;; esac
    [ "$(cat "$diskpath/device/type")" = MMC ] || continue
    emmc="$emmc $diskpath "
    scan_disk "$diskpath" internal
done
for diskpath in /sys/block/mmcblk[0-9] /sys/block/sd[a-d]; do
    [ -d "$diskpath" ] || continue
    case "$emmc" in *" $diskpath "*) continue ;; esac
    scan_disk "$diskpath" external
done
