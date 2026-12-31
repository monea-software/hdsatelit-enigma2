# Leave USB automount alone. Only protect the shared by-name namespace.
if [ "$1" = add ] && [ "$3" = rootfs ]; then
    for card in /sys/block/mmcblk[0-9]; do
        [ -r "$card/device/type" ] || continue
        [ "$(cat "$card/device/type")" = MMC ] || continue
        case "$2" in /dev/"${card##*/}"p[0-9]*) break ;; *) exit 0 ;; esac
    done
fi
