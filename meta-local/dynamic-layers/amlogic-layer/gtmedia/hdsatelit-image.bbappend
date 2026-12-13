# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# BSP: oe-alliance/oe-alliance-core 4594621feb72df904b72ebd3ca40eb773a0e21c6,
# meta-brands/meta-amlogic. Kernel GPL-2.0-only; modulele si firmware-ul isi pastreaza licentele retetelor.
inherit_defer ${@'gtcombo-images' if d.getVar('MACHINE') == 'gtcombo' else ('gtxcombo-images' if d.getVar('MACHINE') == 'gtxcombo' else '')}
IMAGEDIR:gtcombo = "gtcombo"
IMAGEDIR:gtxcombo = "gtxcombo"
HDS_MARCAJ_ZIP:gtmedia-combo = "${IMAGE_NAME}_multiboot.zip"
IMAGE_FSTYPES:gtcombo = "ext4 tar.bz2"
IMAGE_FSTYPES:gtxcombo = "tar.bz2"
IMAGE_INSTALL:append:gtmedia-combo = " gtx-hdmimode gtx-dreamaudiod gtx-transcode gtx-venc gtx-multiboot"
IMAGE_INSTALL:append:gtxcombo = " gtx-recovery"
HDS_VENDOR_PACHETE_INCHISE[gtcombo] = "gtx-mali-fbdev gtx-sat-firmware firmware-uwe5621 gtx-media-modules-video-firmware gtx-venc gtx-dvb-frontends-m88tc6800-firmware"
HDS_VENDOR_PACHETE_INCHISE[gtxcombo] = "gtx-mali-fbdev gtx-sat-firmware firmware-uwe5621 gtx-media-modules-video-firmware gtx-venc gtx-cimax-firmware"
do_gtcombo_emmc[postfuncs] += "hds_gtmedia_marcaj"
do_gtx_images[postfuncs] += "hds_gtmedia_marcaj"
# Clasa BSP scrie in IMGDEPLOYDIR; do_image_complete copiaza apoi in DEPLOY_DIR_IMAGE.
python hds_gtmedia_marcaj() {
    import hashlib
    import pathlib
    import re
    import zipfile
    model = d.getVar('MACHINE')
    target = pathlib.Path(d.getVar('IMGDEPLOYDIR')) / (d.getVar('IMAGE_NAME') + '_multiboot.zip')
    marker = (pathlib.Path(d.getVar('IMAGE_ROOTFS')) / 'etc/hdsatelit-model').read_text(encoding='utf-8')
    with zipfile.ZipFile(target) as archive:
        version = archive.read(model + '/imageversion').decode('utf-8').splitlines()[0]
        values = ['imageversion=' + re.sub('[^A-Za-z0-9_.+-]', '', version)]
        for field, name in [('kernel_sha256', 'kernel.bin'), ('rootfs_sha256', 'rootfs.tar.bz2')]:
            digest = hashlib.sha256()
            with archive.open(model + '/' + name) as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
            values.append(field + '=' + digest.hexdigest())
        if model + '/hdsatelit-model' in archive.namelist():
            bb.fatal('SM1: marcaj duplicat in arhiva')
    with zipfile.ZipFile(target, 'a', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(model + '/hdsatelit-model', marker.rstrip() + '\n' + '\n'.join(values) + '\n')
}
