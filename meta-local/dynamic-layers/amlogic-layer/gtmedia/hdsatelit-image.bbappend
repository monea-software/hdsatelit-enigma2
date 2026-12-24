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
# GTC1312A (13.12.2026): pachetele catalogului gtcombo facut de fa-catalog-vendor.py; gtx-venc e exclus in catalog (compilat de OE
# din sursa khadas/libencoder, fara fisiere ale producatorului), deci nu e cerut aici.
HDS_VENDOR_PACHETE_INCHISE[gtcombo] = "firmware-uwe5621 gtx-dvb-frontends-m88tc6800-firmware gtx-mali-fbdev gtx-media-modules-video-firmware gtx-sat-firmware"
# GXC1412A (14.12.2026): pachetele catalogului gtxcombo (GXC1312A/fa_catalog_gtxcombo.py, martorul pe .ipk: 0 nepotriviri);
# gtx-venc exclus ca la gtcombo.
HDS_VENDOR_PACHETE_INCHISE[gtxcombo] = "firmware-uwe5621 gtx-cimax-firmware gtx-mali-fbdev gtx-media-modules-video-firmware gtx-sat-firmware"
do_gtcombo_emmc[postfuncs] += "hds_gtmedia_marcaj"
do_gtx_images[postfuncs] += "hds_gtmedia_marcaj"
do_gtcombo_sdimage[postfuncs] += "${@'hds_card_usor' if d.getVar('MACHINE') in ('gtcombo',) else ''}"
# Clasa BSP scrie in IMGDEPLOYDIR; do_image_complete copiaza apoi in DEPLOY_DIR_IMAGE (in afara de _multiboot.zip, mutata mai jos).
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
    # GTF1412A (14.12.2026): portile smoke si vendor (postfunctii ale lui do_image_complete) ruleaza INAINTEA copierii sstate
    # din IMGDEPLOYDIR si cauta DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP (gtcombo 0.8.1: „lipseste ... arhiva exacta”). Arhiva se muta
    # acolo, ca _multiboot.zip din hds-usb-image.bbclass; in IMGDEPLOYDIR nu mai ramane, deci sstate nu o copiaza a doua oara.
    # GXC1412A: pe gtxcombo nu aici: gtx_image_finalize (IMAGE_POSTPROCESS_COMMAND, in do_image_complete) testeaza arhiva in
    # IMGDEPLOYDIR dupa do_gtx_images; acolo o muta hds_gtxcombo_muta_arhiva de mai jos.
    if model == 'gtxcombo':
        return
    deploy = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE'))
    deploy.mkdir(parents=True, exist_ok=True)
    target.replace(deploy / target.name)
}
# GXC1412A (14.12.2026): pe gtxcombo arhiva marcata se muta in DEPLOY_DIR_IMAGE in PRIMA postfunctie a lui do_image_complete
# (=+, deci inaintea lui hds_smoke_final si hds_vendor_final, puse cu += din hdsatelit-image.bb), adica dupa
# gtx_image_finalize si inaintea portilor. Pe celelalte masini functia nu face nimic.
do_image_complete[postfuncs] =+ "hds_gtxcombo_muta_arhiva"
python hds_gtxcombo_muta_arhiva() {
    import pathlib
    if d.getVar('MACHINE') != 'gtxcombo':
        return
    target = pathlib.Path(d.getVar('IMGDEPLOYDIR')) / (d.getVar('IMAGE_NAME') + '_multiboot.zip')
    deploy = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE'))
    if not target.is_file():
        bb.fatal('gtxcombo: lipseste %s dupa gtx_image_finalize' % target)
    deploy.mkdir(parents=True, exist_ok=True)
    target.replace(deploy / target.name)
}

# INS2312A (Eduard 23.12.2026 00:45: "the other boxes too must be easy to install"): the files which make one movement enough, on the FAT of the card:
#   aml_autoscript.zip, update.zip   the same small archive twice: chosen with the remote control in the update app of Android ("Update & Backup",
#                                    "Local update"), it restarts the box in update mode and the factory U-Boot runs our aml_autoscript; no pin, no adb
#   hdsatelit.scr                    the start script under its own name, looked for at every start (never the cfgload of another system)
#   PORNIRE.TXT                      as long as it is there, the first start makes the box start from the card by itself (files/*/sdboot.cmd.in)
# The GT Combo card gets our script here, so the recovery card of the class keeps its own.
HDS_CARD_USOR := "${THISDIR}/files"
do_gtcombo_sdimage[file-checksums] += "${HDS_CARD_USOR}/PORNIRE.TXT:True ${HDS_CARD_USOR}/gtcombo/sdboot.cmd.in:True"
hds_card_usor() {
    set -e
    export LC_ALL=C MTOOLS_SKIP_CHECK=1
    cd "${WORKDIR}/gtcombo-sdimage"
    disk="${IMAGE_NAME}-sdcard.img"
    rm -f aml_autoscript.zip update.zip hdsatelit.scr check.bin "$disk.zip"
    if [ "${MACHINE}" = "gtcombo" ]; then
        sed "s/@ROOT_PARTUUID@/${GTCOMBO_SD_DISK_ID}-02/g" "${HDS_CARD_USOR}/gtcombo/sdboot.cmd.in" > sdboot.cmd
        mkimage -A arm64 -O linux -T script -C none -n "HD Satelit" -d sdboot.cmd aml_autoscript
        mcopy -o -i "$disk@@1M" aml_autoscript ::/aml_autoscript
        mcopy -o -i "$disk@@1M" aml_autoscript ::/cfgload
    fi
    zip -q -X -j aml_autoscript.zip aml_autoscript
    cp aml_autoscript.zip update.zip
    cp aml_autoscript hdsatelit.scr
    cp "${HDS_CARD_USOR}/PORNIRE.TXT" PORNIRE.TXT
    # the FAT partition starts at 1 MiB (gtcombo-sdimage: start=2048)
    for f in aml_autoscript.zip update.zip hdsatelit.scr PORNIRE.TXT; do
        mcopy -o -i "$disk@@1M" "$f" "::/$f"
        mcopy -n -i "$disk@@1M" "::/$f" check.bin
        cmp "$f" check.bin
        rm -f check.bin
    done
    zip -q -6 "$disk.zip" "$disk"
    install -m 0644 "$disk.zip" "${IMGDEPLOYDIR}/"
}
