# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2, Galaxy Innovations S 8120 (masina spark): incarcarea modulelor binare (linux-spark-bin)
# si /bin/devinit (dupa stinit/init.sh4 din OE-A 5.1), care incarca firmware-ul ST231 inainte de init.
# SPK0512C (05.12.2026), verificat pe copia imaginii de pe receptorul testerului (R/SPK0512C/inventar-copie-wlad.sha256):
# - ordinea modulelor = /etc/modules-load.d/_spark.conf al testerului (= lsmod-ul lui): tunerul e spark-fe, nu stv090x ca in
#   5.1 (stv090x.ko nici nu exista printre modulele lui); in plus simu_button si zram;
# - parametrii (modprobe-spark.conf) = /etc/modprobe.d/*.conf de pe receptorul testerului (06.12, conversatia privata 9,
#   mesajul 66; r3): cei din 5.1 plus hdmiin=1 (stmcore-display-sti7111), paramDebug=0 (spark-fe) si num_devices=1 (zram);
#   toate numele de parametri exista in modulele lui (strings parm=);
# - bootargs-ul din copie (tmp/hds-s8120-info.txt) confirma init=/bin/devinit, root=/dev/mtdblock6 jffs2 si coprocessor_mem;
#   nucleul monteaza singur devtmpfs pe /dev (pe receptor, 06.12: dmesg "devtmpfs: mounted", mount "devtmpfs on /dev"),
#   deci nodurile st231 exista inainte de /bin/devinit, ca in 5.1; devinit il monteaza totusi el daca /dev/st231-0 lipseste;
# - ordinea de pornire pe receptor (ls -l /etc/rcS.d, 06.12): ddbootup S01, modutils.sh S05, modload.sh S06; la noi
#   modutils.sh e S06 (OE) si spark-placa S07, deci tot modulele intai, apoi nodurile, zram si modulele USB;
# - spark-placa (S07): /dev/vfd si /dev/hdmi_cec, zram ca swap (r7, SPK0912S: jumatate din RAM, dintr-o scriere), modulele USB, ip= de la U-Boot
#   (ce fac la el modutils.sh, ddbootup si modload.sh). sh4booster (frecventa procesorului din setarea unui plugin pe care
#   imaginea noastra nu-l are) si mountspark (partitia yaffs2 a sistemului Spark in /media/spark) nu sunt luate.
SUMMARY = "Incarcarea modulelor si a firmware-ului ST pe placa spark"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^(spark)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PR = "r8"
# MDE1912B (19.12.2026): the module list and parameters are per board (Open Vision 7.7 r435 images of spark7162 and
# atevio7500, R/STUDIU-MDE1912B.md); on spark the names below expand to the same files as before. They are always installed
# as _spark.conf, the name the image checks look for.
HDS_PLACA_MODULE = "spark"
# A resident kernel owns the board-specific pinout and reserved memory.
HDS_PLACA_MODULE:skylink7111 = "skylink7111"
HDS_PLACA_MODULE:spark7162 = "spark7162"
HDS_PLACA_MODULE:atevio7500 = "atevio7500"
HDS_SPARK_KV = "2.6.32.81_stm24_0217"
HDS_SPARK_KV:spark7162 = "2.6.32.81_stm24_0218"
HDS_SPARK_KV:atevio7500 = "2.6.32.81_stm24_0218"
SRC_URI = "file://modules-load-${HDS_PLACA_MODULE}.conf file://modprobe-${HDS_PLACA_MODULE}.conf file://devinit file://spark-placa \
    file://devinit-start.c file://hds-salut-static.c"
S = "${UNPACKDIR}"
inherit update-rc.d deploy
INITSCRIPT_NAME = "spark-placa"
INITSCRIPT_PARAMS = "start 07 S ."
do_configure[noexec] = "1"
# RST0812A (09.12.2026): prima alfa a stat dupa "Freeing unused kernel memory" fara niciun rand pe consola (jurnalul serial
# al testerului). /bin/devinit e acum programul static fara libc din devinit-start.c (scrie fiecare pas pe consola, pe
# /dev/ttyAS0 si in /dev/kmsg; incearca, cu timp limita, musl static, busybox si bash; apoi exec pe /bin/devinit.sh, adica
# scriptul de pana acum, files/devinit, cu pasii scrisi si ustslave cu timp limita). hds-salut-static: treapta musl static.
# Fara libc: -nostdlib -ffreestanding, fara protectia stivei si fara fortify (ar cere libc), non-PIE, static.
# devinit-proba (numai in DEPLOY_DIR_IMAGE, nu in pachete): aceeasi treapta cu radacina /var/tmp/hds-devinit-proba/root,
# pentru proba pe PC sub qemu-sh4 (binfmt), cu radacina sistemului despachetata acolo.
HDS_DEVINIT_CFLAGS = "-O2 -static -no-pie -fno-pic -nostdlib -ffreestanding -fno-builtin -fno-stack-protector -U_FORTIFY_SOURCE"
do_compile() {
	${CC} ${HDS_DEVINIT_CFLAGS} -o ${B}/devinit-start ${UNPACKDIR}/devinit-start.c -lgcc
	${CC} ${HDS_DEVINIT_CFLAGS} -DPREFIX='"/var/tmp/hds-devinit-proba/root"' -o ${B}/devinit-proba ${UNPACKDIR}/devinit-start.c -lgcc
	${CC} ${CFLAGS} -static -no-pie -o ${B}/hds-salut-static ${UNPACKDIR}/hds-salut-static.c
}
do_deploy() {
	install -m 0755 ${B}/devinit-proba ${DEPLOYDIR}/hds-devinit-proba
}
addtask deploy after do_compile before do_build
do_install() {
	install -d ${D}${sysconfdir}/modules-load.d ${D}${sysconfdir}/modprobe.d ${D}/bin ${D}${sysconfdir}/init.d
	install -m 0644 ${UNPACKDIR}/modules-load-${HDS_PLACA_MODULE}.conf ${D}${sysconfdir}/modules-load.d/_spark.conf
	install -m 0644 ${UNPACKDIR}/modprobe-${HDS_PLACA_MODULE}.conf ${D}${sysconfdir}/modprobe.d/_spark.conf
	install -m 0755 ${B}/devinit-start ${D}/bin/devinit
	install -m 0755 ${UNPACKDIR}/devinit ${D}/bin/devinit.sh
	install -m 0755 ${B}/hds-salut-static ${D}/bin/hds-salut-static
	install -m 0755 ${UNPACKDIR}/spark-placa ${D}${sysconfdir}/init.d/spark-placa
}
FILES:${PN} = "${sysconfdir}/modules-load.d ${sysconfdir}/modprobe.d /bin/devinit /bin/devinit.sh /bin/hds-salut-static ${sysconfdir}/init.d"
# MDE1912B (19.12.2026): on the Fortis HS8200 (atevio7500, started from a USB stick) the ST231 firmware is also loaded from rcS
# when the loader does not give init=/bin/devinit (files/spark-firmware-rezerva, S03: after sysfs.sh S02 mounts /proc, before modutils.sh S06); a direct rcS.d
# link, so the update-rc.d of spark-placa and the other machines stay as they are
SRC_URI:append:atevio7500 = " file://spark-firmware-rezerva"
do_install:append:atevio7500() {
	install -m 0755 ${UNPACKDIR}/spark-firmware-rezerva ${D}${sysconfdir}/init.d/spark-firmware-rezerva
	install -d ${D}${sysconfdir}/rcS.d
	ln -sf ../init.d/spark-firmware-rezerva ${D}${sysconfdir}/rcS.d/S03spark-firmware-rezerva
}
FILES:${PN}:append:atevio7500 = " ${sysconfdir}/rcS.d"
# ustslave (recipes-spark/duckbox, Duckbox-Developers/apps) incarca firmware-ul ST231 din /bin/devinit; modutils.sh
# (modutils-initscripts, S06) incarca lista din modules-load.d; mkswap/swapon/mknod/ip vin din busybox
RDEPENDS:${PN} = "spark-bin-drivere spark-bin-firmware ustslave modutils-initscripts"
pkg_postinst_ontarget:${PN}() {
	depmod -a ${HDS_SPARK_KV} || true
}
