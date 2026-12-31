# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2012A: the published archive of the HK1 RBOX R1. Our gates (hds-smoke, hds-vendor) and the build/publication tools attest
# and copy DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP (${IMAGE_NAME}_mmc.zip by default) and know only zip archives. After the wic
# image is made, this writes ${IMAGE_NAME}_mmc.zip next to it with hk1rboxr1/hdsatelit-hk1rboxr1.img (the raw image, the
# whole eMMC/SD layout: loader at sector 64 + ext4 system) and hk1rboxr1/README.txt. The archive goes straight to
# DEPLOY_DIR_IMAGE, like the vendor image classes of OE-Alliance do. Only on hk1rboxr1.
do_image_wic[postfuncs] += "${@'hds_hk1rboxr1_zip' if d.getVar('MACHINE') == 'hk1rboxr1' else ''}"

# RBX2212A: no vendor layer, so no CLOSED package in the image; the vendor gate still needs a pinned reference (an empty list stops
# both the bitbake -e check and hds_vendor_final). The only binary file made by a manufacturer in the root is the firmware of the
# BCM4334 Wi-Fi chip (linux-firmware): pinned by version and sum in files/hds-vendor/hk1rboxr1.json.
HDS_VENDOR_PACHETE_INCHISE[hk1rboxr1] = "linux-firmware-bcm4334"

HDS_HK1RBOXR1_README = "HD Satelit image for the HK1 RBOX R1 (Rockchip RK3318), ALPHA.\n\
1. Write hdsatelit-hk1rboxr1.img to a microSD card of 4 GB or more with balenaEtcher or Rufus. Everything on the card is erased.\n\
2. Unplug the box, put the card in, plug the box in. The first start takes a few minutes.\n\
Android stays untouched in the box: take the card out and it starts Android again.\n"

# RBX2212A: "Please wait: booting..." (banner.sh of initscripts) would be written over the start picture
hds_hk1rboxr1_fara_banner() {
	rm -f ${IMAGE_ROOTFS}${sysconfdir}/rcS.d/S*banner.sh
}
ROOTFS_POSTPROCESS_COMMAND:append:hk1rboxr1 = " hds_hk1rboxr1_fara_banner"

python hds_hk1rboxr1_zip() {
    import lzma, os, zipfile
    numele = d.getVar('IMAGE_NAME')
    sursa = os.path.join(d.getVar('IMGDEPLOYDIR'), numele + '.wic.xz')
    if not os.path.isfile(sursa):
        bb.fatal('HK1 RBOX R1: %s is missing (IMAGE_FSTYPES must have wic.xz)' % sursa)
    tinta = os.path.join(d.getVar('DEPLOY_DIR_IMAGE'), d.getVar('HDS_MARCAJ_ZIP'))
    os.makedirs(os.path.dirname(tinta), exist_ok=True)
    temporar = tinta + '.tmp'
    with zipfile.ZipFile(temporar, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
        with lzma.open(sursa) as f, z.open('hk1rboxr1/hdsatelit-hk1rboxr1.img', 'w', force_zip64=True) as m:
            while True:
                bucata = f.read(8 << 20)
                if not bucata:
                    break
                m.write(bucata)
        z.writestr('hk1rboxr1/README.txt', d.getVar('HDS_HK1RBOXR1_README').replace('\\n', '\n'))
    os.replace(temporar, tinta)
    bb.note('HK1 RBOX R1: %s' % tinta)
}
