# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# X96 mini S905W (x96mini, CTV1912A, 19.12.2026) on the generic GXL SD image of OE-Alliance 6.0 (amlgxlsd,
# oe-alliance/oe-alliance-core c7c98f4a211b37cf818ee717e88dad45ef3a438f, meta-brands/meta-amlogic). Kernel GPL-2.0-only;
# the modules and the firmware keep the licences of their recipes.
# The card class of the BSP (amlx3sd-images): FAT boot partition (aml_autoscript, device_trees/, STARTUP*), raw kernel
# partition (Android boot image with the boot menu initramfs), ext4 slot partition (linuxrootfs1..4). The vendor U-Boot
# runs aml_autoscript in update mode; Android in the eMMC is only read. Nothing here writes the eMMC.
inherit_defer ${@'amlx3sd-images' if d.getVar('MACHINE') == 'x96mini' else ''}
IMAGEDIR:x96mini = "x96mini"
IMAGE_FSTYPES:x96mini = "tar.bz2"
# The smoke and vendor gates read the card image (one FAT and exactly one Linux partition: the raw kernel partition has
# type 0xda), as on hk1box
HDS_MARCAJ_ZIP:x96mini = "${IMAGE_NAME}-sdcard.img.zip"
# Closed packages of the image (LICENSE CLOSED or Proprietary): the DS3103 firmware of the USB tuners (amlgx-dvb-usb);
# the vendor catalog x96mini.json (files/hds-vendor, pregateste-vendor-surse.py with hds-vendor-spec/amlogic-gx.py),
# checked by fa-catalog-vendor.py --acoperire on the first build
# CTV1912A 20.12: and the closed firmware of the internal Wi-Fi, ssv6051-firmware (ssv6051-sw.bin of the driver Git)
HDS_VENDOR_PACHETE_INCHISE[x96mini] = "firmware-dvb-fe-ds3xxx ssv6051-firmware"
do_amlx3sd_image[postfuncs] += "${@'hds_x96mini_dtb' if d.getVar('MACHINE') == 'x96mini' else ''}"
do_image_complete[postfuncs] =+ "hds_x96mini_muta_arhiva"

# dtb.img and the remote keymap on the FAT boot partition: upstream lets the user copy the file of the box from device_trees/ to dtb.img before
# the first start (as CoreELEC). The image of the X96 mini carries the P281 tree there already, so the person only writes
# the card and starts it. The other trees stay in device_trees/ for a box that needs them.
hds_x96mini_dtb() {
    set -e
    export LC_ALL=C MTOOLS_SKIP_CHECK=1
    out="${IMGDEPLOYDIR}"
    disk="${IMAGE_NAME}-sdcard.img"
    work="${WORKDIR}/hds-x96mini-dtb"
    rm -rf "$work"
    mkdir -p "$work"
    cd "$work"
    unzip -q "$out/$disk.zip"
    # the FAT boot partition starts at 1 MiB (amlx3sd-images: start=2048)
    mcopy -o -i "$disk@@1M" "::device_trees/${HDS_X96MINI_DTB}" dtb.img
    mcopy -o -i "$disk@@1M" dtb.img ::dtb.img
    mcopy -o -i "$disk@@1M" ::dtb.img check.dtb
    cmp dtb.img check.dtb
    # aml_autoscript.zip (TODO 16.12 13:13, the CoreELEC way without adb): chosen in the "Update & Backup" / system update
    # app of Android, it restarts the box in update mode and the vendor U-Boot runs aml_autoscript from the card or stick
    mcopy -o -i "$disk@@1M" ::aml_autoscript aml_autoscript
    zip -q -X aml_autoscript.zip aml_autoscript
    mcopy -o -i "$disk@@1M" aml_autoscript.zip ::aml_autoscript.zip
    # The remote control of the X96 mini (hdsatelit-x96mini-telecomanda: remote.conf of its Android) as the taught keymap of
    # the card, amlx3sd/rc_keymap.toml: the boot menu (amlx3sd.py, initramfs) reads only that file, before any root, and
    # amlx3sd-ir-keymap loads it in every slot. Teaching another remote replaces it; forgetting it leaves the rootfs copy.
    cp "${IMAGE_ROOTFS}/etc/rc_keymaps/amlx3sd.toml" rc_keymap.toml
    mcopy -o -i "$disk@@1M" rc_keymap.toml ::amlx3sd/rc_keymap.toml
    mcopy -o -i "$disk@@1M" ::amlx3sd/rc_keymap.toml check.toml
    cmp rc_keymap.toml check.toml
    rm -f "$out/$disk.zip"
    zip -q -6 "$out/$disk.zip" "$disk"
    cd "${WORKDIR}"
    rm -rf "$work"
}

# The card checks of a TV box: nothing that writes the eMMC, the P281 tree in dtb.img, the boot script of the BSP without
# saveenv. Then the card archive goes to DEPLOY_DIR_IMAGE before the smoke and vendor gates (postfuncs of
# do_image_complete added with += in hdsatelit-image.bb), after amlx3sd_image_finalize (IMAGE_POSTPROCESS_COMMAND) tested it
# in IMGDEPLOYDIR; the _multiboot.zip and the .sha256 stay for the sstate copy.
python hds_x96mini_muta_arhiva() {
    import pathlib
    import struct
    import zipfile
    if d.getVar('MACHINE') != 'x96mini':
        return
    rootfs = pathlib.Path(d.getVar('IMAGE_ROOTFS'))
    for rel in ('etc/rcS.d/S41gtx-multiboot', 'usr/sbin/gtx-multiboot'):
        if (rootfs / rel).exists():
            bb.fatal('x96mini: %s in the TV box image (writes the eMMC)' % rel)
    info = (rootfs / 'usr/lib/enigma.info').read_text(encoding='utf-8', errors='replace')
    for line in info.splitlines():
        if line.startswith(('mtdkernel=', 'mtdrootfs=')) and 'mmcblk' in line:
            bb.fatal('x96mini: %s in enigma.info (eMMC partition)' % line)
    model = (rootfs / 'etc/hdsatelit-model').read_text(encoding='utf-8', errors='replace')
    if 'machinebuild=x96mini' not in model.splitlines() or 'familie=amlogic-gx' not in model.splitlines():
        bb.fatal('x96mini: etc/hdsatelit-model is not the X96 mini profile')
    archive = pathlib.Path(d.getVar('IMGDEPLOYDIR')) / d.getVar('HDS_MARCAJ_ZIP')
    if not archive.is_file():
        bb.fatal('x96mini: the card archive %s is missing' % archive)
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != 1 or not names[0].endswith('-sdcard.img'):
            bb.fatal('x96mini: the card archive must hold exactly the card image: %s' % names)
        with z.open(names[0]) as stream:
            mbr = stream.read(512)
    if mbr[510:512] != b'\x55\xaa':
        bb.fatal('x96mini: the card image has no MBR')
    kinds = [struct.unpack_from('<4xB3xII', mbr, 446 + 16 * k)[0] for k in range(4)]
    if kinds[:3] != [0x0c, 0xda, 0x83]:
        bb.fatal('x96mini: card partitions %s, expected FAT32, raw kernel, Linux' % kinds)
    deploy = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE'))
    deploy.mkdir(parents=True, exist_ok=True)
    archive.replace(deploy / archive.name)
}
