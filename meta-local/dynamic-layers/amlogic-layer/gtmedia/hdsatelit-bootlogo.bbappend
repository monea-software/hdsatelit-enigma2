# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# GXC1412A (14.12.2026): GTX Combo (gtxcombo, C21). gtx-c21-assets (meta-amlogic, OE-A 4594621) are
# do_deploy[depends] += "${DISTRO_NAME}-bootlogo:do_deploy", iar make-logo.py citeste ${DEPLOY_DIR_IMAGE}/${BOOTLOGO_FILENAME}
# (splash-hdsatelit.bin, din gtxcombo.conf) si o pune ca sigla U-Boot (bootup si bootup_X3, 1920 x 1080 RGB565, deschisa cu
# PIL dupa continut). In distributia de origine fisierul il face reteta ei de sigla (do_deploy, splash576.bmp); hdsatelit-bootlogo
# nu avea do_deploy, deci constructia gtxcombo ar fi cazut la gtx-c21-assets. Aici, numai pe gtxcombo: sigla HD Satelit
# (files/hds-splash-gtxcombo.png = primul cadru din backdrop.mvi, 1920 x 1080, facut cu
# ffmpeg -f mpegvideo -i backdrop.mvi -frames:v 1 -pix_fmt rgb24). Pe celelalte masini reteta ramane neschimbata.
FILESEXTRAPATHS:prepend:gtxcombo := "${THISDIR}/files:"
SRC_URI:append:gtxcombo = " file://hds-splash-gtxcombo.png"
inherit_defer ${@'deploy' if d.getVar('MACHINE') == 'gtxcombo' else ''}
do_deploy() {
	install -m 0644 ${UNPACKDIR}/hds-splash-gtxcombo.png ${DEPLOYDIR}/${BOOTLOGO_FILENAME}
}
python () {
    if d.getVar('MACHINE') == 'gtxcombo':
        bb.build.addtask('do_deploy', 'do_build', 'do_install', d)
}
