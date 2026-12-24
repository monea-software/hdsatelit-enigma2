# The 128 MiB Solo mounts immutable base files before rcS. No external disk required.
do_configure:append:vusolo() {
    if [ "${HDS_VARIANTA}" != "usb" ]; then
        ${S}/scripts/config --file ${B}/.config -e SQUASHFS -e SQUASHFS_XZ
        oe_runmake -C ${S} O=${B} olddefconfig
        for key in SQUASHFS SQUASHFS_XZ BLK_DEV_LOOP DEVTMPFS XZ_DEC; do
            grep -qx "CONFIG_$key=y" ${B}/.config || bbfatal "Missing Solo boot support: $key"
        done
    fi
}
