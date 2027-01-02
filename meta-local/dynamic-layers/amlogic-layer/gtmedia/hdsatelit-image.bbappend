# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# BSP: oe-alliance/oe-alliance-core 4594621feb72df904b72ebd3ca40eb773a0e21c6,
# meta-brands/meta-amlogic. Kernel GPL-2.0-only; modulele si firmware-ul isi pastreaza licentele retetelor.
# xcyber (XCONN X-CYBER; AML1312A 13.12.2026, XCB1712A 17.12.2026): a "guest" image in the XC boot chain of the boxes.
# The X-CYBER boxes run the "XC raw kernel v1" chain: one shared kernel on mmcblk0p9 (64 MiB Android boot image with
# "xc.slotinit=1" and the device tree) for every slot, slot folders linuxrootfsN on XCDATA (mmcblk0p10); the slot ramfs
# copies /lib/modules of slot 1 into slots 2+. Our image goes into a slot as a root filesystem and runs on the shared
# kernel without writing it: the zip has xcyber/kernel.bin = our PLAIN Image (not the 64 MiB raw kernel, so the XC
# recovery cannot write it to the shared partition), rootfs.tar.bz2 and imageversion. No gtxcombo-images class (GTX ramfs,
# GTX recovery and eMMC installer do not fit these boxes), no gtx-multiboot and no gtx-recovery.
# hk1box (HK1 BOX S905X3, AML1312A) si Mecool K5 (mecoolk5, MCK1312A): numai imaginea de card/stick (gtcombo-sdimage: FAT de
# pornire + ext4), fara clasa gtcombo-images (instalatorul eMMC, sloturile, recuperarea): pe cutiile TV nu se scrie nimic pe eMMC.
inherit_defer ${@'gtcombo-images' if d.getVar('MACHINE') == 'gtcombo' else ('gtxcombo-images' if d.getVar('MACHINE') == 'gtxcombo' else ('gtcombo-sdimage' if d.getVar('MACHINE') in ('hk1box', 'mecoolk5', 'starnet-twin4000') else ''))}
IMAGEDIR:gtcombo = "gtcombo"
IMAGEDIR:gtxcombo = "gtxcombo"
HDS_MARCAJ_ZIP:gtmedia-combo = "${IMAGE_NAME}_multiboot.zip"
IMAGE_FSTYPES:gtcombo = "ext4 tar.bz2"
IMAGE_FSTYPES:gtxcombo = "tar.bz2"
IMAGE_INSTALL:append:gtmedia-combo = " gtx-hdmimode gtx-dreamaudiod gtx-transcode gtx-venc gtx-multiboot"
IMAGE_INSTALL:append:gtxcombo = " gtx-recovery"
IMAGEDIR:xcyber = "xcyber"
IMAGE_FSTYPES:xcyber = "tar.bz2"
IMAGE_INSTALL:remove:xcyber = "gtx-multiboot gtx-recovery"
IMAGE_INSTALL:append:xcyber = " hdsatelit-xcyber-oaspete hds-xcyber-radio"
IMAGEDIR:hk1box = "hk1box"
IMAGE_FSTYPES:hk1box = "ext4 tar.bz2"
GTCOMBO_SD_DISK_ID:hk1box = "4b31b0c5"
HDS_MARCAJ_ZIP:hk1box = "${IMAGE_NAME}-sdcard.img.zip"
IMAGE_INSTALL:remove:hk1box = "gtx-multiboot"
# Tunerele din afara pe HK1 BOX (AML1312A, 13.12.2026 seara; Eduard 22:14: imaginea sa mearga din prima cu tunerele USB si
# din retea, fara instalari): TOATE modulele DVB USB si ale demodulatoarelor/tunerelor lor din nucleu (gtxcombo_defconfig +
# fragmentul hk1box din linux-gtx_5.15.196.bbappend, cu vidtv pentru proba fara tuner, care nu se incarca singur), puntea
# gtx-vtuner (onboard=0) si satipclient (SAT>IP). Cutia porneste de pe card/stick, deci locul nu e o problema.
# Firmware-urile stickurilor (si2168, ds3000/ds3xxx, S660, tda10071, mn8847x) sunt in OE-A cu licenta inchisa: intra in
# imagine dupa ce se construiesc o data si intra in catalogul vendor hk1box (runda a doua, STADIU-AML1312A.md).
IMAGE_INSTALL:append:hk1box = " gtx-vtuner satipclient \
    kernel-module-dvb-usb kernel-module-dvb-usb-v2 kernel-module-dvb-usb-a800 kernel-module-dvb-usb-af9005 \
    kernel-module-dvb-usb-af9005-remote kernel-module-dvb-usb-af9015 kernel-module-dvb-usb-af9035 \
    kernel-module-dvb-usb-anysee kernel-module-dvb-usb-au6610 kernel-module-dvb-usb-az6007 \
    kernel-module-dvb-usb-az6027 kernel-module-dvb-usb-ce6230 kernel-module-dvb-usb-cinergyt2 \
    kernel-module-dvb-usb-cxusb kernel-module-dvb-usb-dib0700 kernel-module-dvb-usb-dibusb-common \
    kernel-module-dvb-usb-dibusb-mb kernel-module-dvb-usb-dibusb-mc kernel-module-dvb-usb-dibusb-mc-common \
    kernel-module-dvb-usb-digitv kernel-module-dvb-usb-dtt200u kernel-module-dvb-usb-dtv5100 \
    kernel-module-dvb-usb-dvbsky kernel-module-dvb-usb-dw2102 kernel-module-dvb-usb-ec168 \
    kernel-module-dvb-usb-gl861 kernel-module-dvb-usb-gp8psk kernel-module-dvb-usb-lmedm04 \
    kernel-module-dvb-usb-m920x kernel-module-dvb-usb-mxl111sf kernel-module-dvb-usb-nova-t-usb2 \
    kernel-module-dvb-usb-opera kernel-module-dvb-usb-pctv452e kernel-module-dvb-usb-rtl28xxu \
    kernel-module-dvb-usb-tbs5230 kernel-module-dvb-usb-tbs5520se kernel-module-dvb-usb-tbs5530 \
    kernel-module-dvb-usb-tbs5580 kernel-module-dvb-usb-tbs5930 kernel-module-dvb-usb-tbs5931 \
    kernel-module-dvb-usb-tbsqbox2ci kernel-module-dvb-usb-technisat-usb2 kernel-module-dvb-usb-ttusb2 \
    kernel-module-dvb-usb-umt-010 kernel-module-dvb-usb-vp702x kernel-module-dvb-usb-vp7045 kernel-module-em28xx \
    kernel-module-em28xx-dvb kernel-module-tveeprom kernel-module-a8293 kernel-module-af9013 kernel-module-af9033 \
    kernel-module-atbm8830 kernel-module-cx24113 kernel-module-cx24116 kernel-module-cx24117 kernel-module-cx24120 \
    kernel-module-cx24123 kernel-module-cxd2820r kernel-module-cxd2841er kernel-module-dib0070 kernel-module-dib0090 \
    kernel-module-dib3000mb kernel-module-dib3000mc kernel-module-dib7000m kernel-module-dib7000p \
    kernel-module-dib8000 kernel-module-dibx000-common kernel-module-ds3000 kernel-module-lgdt3305 \
    kernel-module-lgdt3306a kernel-module-lgdt330x kernel-module-lnbp21 kernel-module-lnbp22 kernel-module-m88ds3103 \
    kernel-module-m88rs2000 kernel-module-m88rs6000t kernel-module-mn88472 kernel-module-mn88473 \
    kernel-module-mxl111sf-demod kernel-module-mxl111sf-tuner kernel-module-mxl5005s kernel-module-mxl5007t \
    kernel-module-mxl692 kernel-module-rc-dib0700-nec kernel-module-rc-dib0700-rc5 kernel-module-rc-tbs-nec \
    kernel-module-rtl2830 kernel-module-rtl2832 kernel-module-si2157 kernel-module-si2165 kernel-module-si2168 \
    kernel-module-si2183 kernel-module-si21xx kernel-module-sp2 kernel-module-stb6000 kernel-module-stb6100 \
    kernel-module-stv0288 kernel-module-stv0297 kernel-module-stv0299 kernel-module-stv0900 kernel-module-stv090x \
    kernel-module-stv0910 kernel-module-stv6110 kernel-module-stv6110x kernel-module-stv6111 kernel-module-tda10023 \
    kernel-module-tda10048 kernel-module-tda1004x kernel-module-tda10071 kernel-module-tda10086 \
    kernel-module-tda18212 kernel-module-tda18218 kernel-module-tda18250 kernel-module-tda18271c2dd \
    kernel-module-ts2020 kernel-module-tuner kernel-module-dvb-vidtv-bridge kernel-module-dvb-vidtv-demod \
    kernel-module-dvb-vidtv-tuner"
# Mecool K5 (MCK1312A, 13.12.2026): imaginea de card/stick ca hk1box; tunerul din dvb-meson (GPL), fara pachetele
# tunerelor GT Combo; gtx-venc exclus din catalog ca la gtcombo (compilat de OE din sursa)
IMAGEDIR:mecoolk5 = "mecoolk5"
IMAGE_FSTYPES:mecoolk5 = "ext4 tar.bz2"
GTCOMBO_SD_DISK_ID:mecoolk5 = "6d6b3500"
HDS_MARCAJ_ZIP:mecoolk5 = "${IMAGE_NAME}-sdcard.img.zip"
IMAGE_INSTALL:remove:mecoolk5 = "gtx-multiboot"
# STARNET Twin 4000 (TWF1712A, 17.12.2026): a GT Combo C20 board started ONLY from a USB stick; the stick image of
# gtcombo-sdimage with our boot script; only the start order is saved on the box (INS2312A, files/starnet-twin4000/sdboot.cmd.in).
IMAGEDIR:starnet-twin4000 = "starnet-twin4000"
IMAGE_FSTYPES:starnet-twin4000 = "ext4 tar.bz2"
GTCOMBO_SD_DISK_ID:starnet-twin4000 = "5374a400"
HDS_MARCAJ_ZIP:starnet-twin4000 = "${IMAGE_NAME}-sdcard.img.zip"
IMAGE_INSTALL:remove:starnet-twin4000 = "gtx-multiboot"
# GTC1312A (13.12.2026): pachetele catalogului gtcombo facut de fa-catalog-vendor.py; gtx-venc e exclus in catalog (compilat de OE
# din sursa khadas/libencoder, fara fisiere ale producatorului), deci nu e cerut aici.
HDS_VENDOR_PACHETE_INCHISE[gtcombo] = "firmware-uwe5621 gtx-dvb-frontends-m88tc6800-firmware gtx-mali-fbdev gtx-media-modules-video-firmware gtx-sat-firmware"
# GXC1412A (14.12.2026): pachetele catalogului gtxcombo (GXC1312A/fa_catalog_gtxcombo.py, martorul pe .ipk: 0 nepotriviri);
# gtx-venc exclus ca la gtcombo.
HDS_VENDOR_PACHETE_INCHISE[gtxcombo] = "firmware-uwe5621 gtx-cimax-firmware gtx-mali-fbdev gtx-media-modules-video-firmware gtx-sat-firmware"
HDS_VENDOR_PACHETE_INCHISE[xcyber] = "gtx-mali-fbdev gtx-sat-firmware firmware-uwe5621 gtx-media-modules-video-firmware"
HDS_VENDOR_PACHETE_INCHISE[hk1box] = "gtx-mali-fbdev gtx-media-modules-video-firmware"
HDS_VENDOR_PACHETE_INCHISE[mecoolk5] = "gtx-mali-fbdev gtx-media-modules-video-firmware"
# TWF1712A (17.12.2026): the STARNET Twin 4000 has the GT Combo packages without gtx-unisoc (no firmware-uwe5621)
HDS_VENDOR_PACHETE_INCHISE[starnet-twin4000] = "gtx-dvb-frontends-m88tc6800-firmware gtx-mali-fbdev gtx-media-modules-video-firmware gtx-sat-firmware"
do_gtcombo_emmc[postfuncs] += "hds_gtmedia_marcaj"
do_gtx_images[postfuncs] += "hds_gtmedia_marcaj"
do_gtcombo_sdimage[postfuncs] += "${@'hds_card_usor' if d.getVar('MACHINE') in ('hk1box', 'mecoolk5', 'starnet-twin4000', 'gtcombo') else ''}"
do_gtcombo_sdimage[postfuncs] += "${@'hds_cutie_card_verifica' if d.getVar('MACHINE') in ('hk1box', 'mecoolk5', 'starnet-twin4000') else ''}"
# Clasa BSP scrie in IMGDEPLOYDIR; do_image_complete copiaza apoi in DEPLOY_DIR_IMAGE (in afara de _multiboot.zip, mutata mai jos).
python hds_gtmedia_marcaj() {
    import hashlib
    import pathlib
    import re
    import zipfile
    model = d.getVar('MACHINE')
    # clasa gtxcombo-images scrie dosarul gtxcombo/ in zip si pentru xcyber (X-CYBER)
    model = 'gtxcombo' if model == 'xcyber' else model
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
# On the STARNET Twin 4000 aml_autoscript stays on the stick now: its "stick first" start was the one saved by a CoreELEC stick, a receiver from the
# shop has "run storeboot" and never looks at the stick. The GT Combo card gets our script here, so the recovery card of the class keeps its own.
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

# hk1box (AML1312A): imaginea de card nu are voie sa poarte nimic care scrie pe eMMC (instalatorul GT Media, pornirea
# multipla din eMMC, ofgwrite cu partitii mmcblk0) si trebuie sa aiba scriptul nostru de pornire. INS2312A:
# saveenv numai de doua ori: pornirea de pe card tinuta minte (hds_bootcmd) si punerea la loc a celei din fabrica; niciodata defenv.
python hds_cutie_card_verifica() {
    import pathlib
    rootfs = pathlib.Path(d.getVar('IMAGE_ROOTFS'))
    for rel in ('etc/rcS.d/S41gtx-multiboot', 'usr/sbin/gtx-multiboot'):
        if (rootfs / rel).exists():
            bb.fatal('hk1box: %s in imaginea cutiei TV (scrie pe eMMC)' % rel)
    info = (rootfs / 'usr/lib/enigma.info').read_text(encoding='utf-8', errors='replace')
    for rand in info.splitlines():
        if rand.startswith(('mtdkernel=', 'mtdrootfs=')) and 'mmcblk' in rand:
            bb.fatal('hk1box: %s in enigma.info (partitie eMMC)' % rand)
    script = pathlib.Path(d.getVar('WORKDIR')) / 'gtcombo-sdimage' / 'sdboot.cmd'
    text = script.read_text(encoding='utf-8')
    comenzi = [r.strip() for r in text.splitlines() if r.strip() and not r.strip().startswith('#')]
    cuvinte = [c.split()[0] for r in comenzi for c in r.split(';') if c.split()]
    if any(c in ('defenv', 'env', 'mmc', 'store', 'update', 'reset') for c in cuvinte) or 'hdsatelit.card' not in text or \
            cuvinte.count('saveenv') != 2 or 'setenv hds_bootcmd "${bootcmd}"' not in text or 'setenv bootcmd "${hds_bootcmd}"' not in text:
        bb.fatal('hk1box: scriptul de pornire nu e al nostru sau scrie mediul u-boot')
    # Mecool K5 (MCK1312A): tunerul incorporat cere dvb_meson cu incarcarea la pornire, fara modulul tunerelor GT Combo
    if d.getVar('MACHINE') == 'mecoolk5':
        if not list(rootfs.glob('lib/modules/*/extra/dvb_meson.ko')):
            bb.fatal('mecoolk5: dvb_meson.ko lipseste din imagine')
        if 'dvb_meson' not in (rootfs / 'etc/modules-load.d/dvb_meson.conf').read_text(errors='replace'):
            bb.fatal('mecoolk5: dvb_meson nu se incarca la pornire')
        if list(rootfs.glob('lib/modules/*/extra/gtx_frontends.ko')):
            bb.fatal('mecoolk5: gtx_frontends (tunerele GT Combo) in imaginea K5')
        if not (rootfs / 'etc/rc_keymaps/mecoolk5.toml').exists():
            bb.fatal('mecoolk5: tabela telecomenzii lipseste')
    # FIN1412A (15.12.2026): poarta smoke (postfunctie a lui do_image_complete) cauta DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP
    # inaintea copierii sstate din IMGDEPLOYDIR (hk1box 0.8.1, 08:11: „lipseste ... arhiva exacta”). Arhiva cardului se muta
    # acolo, ca _multiboot.zip a lui gtcombo (GTF1412A); in IMGDEPLOYDIR nu mai ramane, deci sstate nu o copiaza a doua oara.
    zipul = pathlib.Path(d.getVar('IMGDEPLOYDIR')) / d.getVar('HDS_MARCAJ_ZIP')
    if not zipul.is_file():
        bb.fatal('%s: lipseste arhiva cardului %s' % (d.getVar('MACHINE'), zipul))
    deploy = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE'))
    deploy.mkdir(parents=True, exist_ok=True)
    zipul.replace(deploy / zipul.name)
}

# XCB1712A (17.12.2026): the X-CYBER guest archive, made in the FIRST postfunction of do_image_complete (before the smoke
# and vendor gates, which look for DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP), from the rootfs.tar.bz2 of the build and the kernel
# Image: xcyber/{kernel.bin,rootfs.tar.bz2,imageversion,hdsatelit-model}. On every other machine it does nothing.
do_image_complete[postfuncs] =+ "hds_xcyber_arhiva"
do_image_complete[depends] += "${@'virtual/kernel:do_deploy' if d.getVar('MACHINE') == 'xcyber' else ''}"
python hds_xcyber_arhiva() {
    import hashlib
    import pathlib
    import re
    import zipfile
    if d.getVar('MACHINE') != 'xcyber':
        return
    rootfs = pathlib.Path(d.getVar('IMAGE_ROOTFS'))
    for rel in ('etc/rcS.d/S41gtx-multiboot', 'etc/init.d/gtx-multiboot', 'usr/lib/libgtx-recovery-ui.so'):
        if (rootfs / rel).exists():
            bb.fatal('xcyber: %s in imaginea oaspete (lantul GTX scrie partitii pe care XC le foloseste altfel)' % rel)
    xc = rootfs / 'etc/modules-load.d/hds-xcyber-xc.conf'
    module = [r.strip() for r in xc.read_text(errors='replace').splitlines() if r.strip() and not r.lstrip().startswith('#')] if xc.is_file() else []
    if 'xc_frontends' not in module or 'xc_antenna_power' in module:
        bb.fatal('xcyber: lipseste lista modulelor XC (hds-xcyber-xc.conf) sau are xc_antenna_power')
    if '0x449b0b' not in (rootfs / 'etc/rc_keymaps/xcyber.toml').read_text(errors='replace'):
        bb.fatal('xcyber: tabela telecomenzii XCONN lipseste')
    imgdeploy = pathlib.Path(d.getVar('IMGDEPLOYDIR'))
    deploy = pathlib.Path(d.getVar('DEPLOY_DIR_IMAGE'))
    tar = imgdeploy / (d.getVar('IMAGE_NAME') + '.tar.bz2')
    kernel = deploy / d.getVar('KERNEL_IMAGETYPE')
    if not tar.is_file():
        bb.fatal('xcyber: lipseste %s' % tar)
    if not kernel.is_file():
        bb.fatal('xcyber: lipseste nucleul %s' % kernel)
    with kernel.open('rb') as f:
        antet = f.read(64)
    if antet[56:60] != b'ARM\x64' or antet[:8] == b'ANDROID!':
        bb.fatal('xcyber: kernel.bin trebuie sa fie Image-ul ARM64 simplu, nu nucleul brut al lantului XC')
    versiune = d.getVar('IMAGE_NAME')
    marcaj = (rootfs / 'etc/hdsatelit-model').read_text(encoding='utf-8')
    dosar = d.getVar('IMAGEDIR')
    tinta = deploy / d.getVar('HDS_MARCAJ_ZIP')
    deploy.mkdir(parents=True, exist_ok=True)
    tinta.unlink(missing_ok=True)
    def suma(cale):
        h = hashlib.sha256()
        with open(cale, 'rb') as f:
            for bloc in iter(lambda: f.read(1024 * 1024), b''):
                h.update(bloc)
        return h.hexdigest()
    valori = ['imageversion=' + re.sub('[^A-Za-z0-9_.+-]', '', versiune),
              'kernel_sha256=' + suma(kernel), 'rootfs_sha256=' + suma(tar)]
    with zipfile.ZipFile(tinta, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as arhiva:
        arhiva.write(kernel, dosar + '/kernel.bin')
        arhiva.write(tar, dosar + '/rootfs.tar.bz2', compress_type=zipfile.ZIP_STORED)
        arhiva.writestr(dosar + '/imageversion', versiune + '\n')
        arhiva.writestr(dosar + '/hdsatelit-model', marcaj.rstrip() + '\n' + '\n'.join(valori) + '\n')
    with zipfile.ZipFile(tinta) as arhiva:
        if arhiva.testzip() is not None:
            bb.fatal('xcyber: arhiva %s stricata' % tinta)
    bb.note('xcyber: arhiva oaspete %s' % tinta)
}
# TWF1712B (17.12.2026): the Bluetooth of the Twin 4000 (Realtek RTL8822CS on a UART) has no driver set up in this image,
# so hci0 never appears and the OE-A wait of up to 15 s in /etc/init.d/bluetooth (gtx-bluetooth-init.patch) held the boot.
# bluez5 is a common aarch64 package, so the change is made only in the root filesystem of this machine: the wait and
# bluetoothd go to a background subshell (as on xcyber, bluez5_%.bbappend) and the script returns at once.
ROOTFS_POSTPROCESS_COMMAND:append:starnet-twin4000 = " hds_twin4000_bluetooth_fundal"
python hds_twin4000_bluetooth_fundal() {
    import pathlib
    if d.getVar('MACHINE') != 'starnet-twin4000':
        return
    f = pathlib.Path(d.getVar('IMAGE_ROOTFS')) / 'etc/init.d/bluetooth'
    if not f.is_file():
        bb.note('starnet-twin4000: no /etc/init.d/bluetooth, nothing to move to the background')
        return
    linii = f.read_text().split('\n')
    if any('HDS: waiting in the background' in l for l in linii):
        return
    try:
        inceput = next(i for i, l in enumerate(linii) if l.strip() == 'for attempt in $(seq 1 15); do')
        sfarsit = next(i for i in range(inceput, len(linii)) if linii[i].strip().startswith('start-stop-daemon --start --background'))
    except StopIteration:
        bb.fatal('starnet-twin4000: /etc/init.d/bluetooth nu mai are asteptarea de 15 s a peticului OE-A; de revazut')
    indent = linii[inceput][:len(linii[inceput]) - len(linii[inceput].lstrip())]
    nou = [indent + '# HDS: waiting in the background (TWF1712B), so the boot does not wait for a Bluetooth adapter', indent + '(']
    nou += linii[inceput:sfarsit + 1]
    nou += [indent + ') </dev/null >/dev/null 2>&1 &']
    linii[inceput:sfarsit + 1] = nou
    f.write_text('\n'.join(linii))
# VAL2712A (29.12.2026): the USB image of GTX Combo keeps the installer for the internal memory, the whole system, on a boot partition of 412 MiB that must have 144 MiB
# free for the copies of the receiver (gtxcombo-images.bbclass). With deflate it did not fit and the build fell at its last step; with LZMA it does, nothing left out.
HDS_GTX_ARHIVA := "${THISDIR}/files/hds-gtx-arhiva.py"
do_gtx_images[file-checksums] += "${HDS_GTX_ARHIVA}:True"
gtx_image_usb_emmc:prepend() {
    ${PYTHON} -I ${HDS_GTX_ARHIVA} openatv-gtxcombo-emmc-install.zip "$disk" > hds-gtx-arhiva.txt || bbfatal "GTX Combo: the installer could not be packed again"
    bbplain "GTX Combo: $(cat hds-gtx-arhiva.txt)"
}
