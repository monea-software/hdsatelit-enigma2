# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# SPK0512A (05.12.2026), pasul C.2 pentru Galaxy Innovations S 8120 (masina spark): nucleul 2.6.32.81_stm24_0217, modulele
# lui si firmware-ul coprocesoarelor ST, BINARE, din imaginea de pe receptorul testerului (copia NAND a imaginii lui).
# De ce binar (a doua parere, R/SPK0512A/R-C1-mai-simplu-openrouter.md): driverele ST (player2, stmfb, multicom) merg numai
# pe nucleul STLinux 2.6.32, care se compileaza numai cu gcc 4.9.4; modulele nu depind de biblioteca C, deci userspace-ul
# musl al nostru vorbeste cu ele prin ioctl, ca la DM800HD (recipes-dm800/linux).
# Fisierele NU sunt in depozit: stau in dosarul local HDS_SPARK_BIN_DIR (in WSL ~/oe/hds-binare/spark-gis8120, pe E:),
# puse acolo de oe-build/sh4-musl/pregateste-binare-spark.py, iar sumele lor SHA256 sunt fixate aici, in
# files/hds-spark/gis8120-binare.sha256. Orice fisier lipsa sau schimbat opreste constructia.
# Sursa GPL: nucleul din github.com/OpenVisionE2/linux-sh4-2.6.32.71 (ramura stmicro, 291283ec7f "Update to 2.6.32.81",
# 27.05.2021; nucleul de pe receptorul testerului e construit pe 08.06.2021), driverele din github.com/Duckbox-Developers/driver; firmware-ul
# ST231 (audio.elf, video.elf), fdma si stmfb sunt inchise (LICENSE CLOSED in OE-A 5.1: stslave-fw, stlinux24-sh4-*-fw).
SUMMARY = "Nucleul Linux 2.6.32.81_stm24_0217 al placii spark (binar), modulele si firmware-ul ST"
# RZC0612A (06.12.2026): pe OE-Alliance 6.0 „CLOSED” intr-o expresie devine LicenseRef-CLOSED, fara licenta generica,
# si citirea cade (QA license-format, canarul sf8008 pe r10-final-19); partea inchisa are acum fisierul ei de licenta.
LICENSE = "GPL-2.0-only AND LicenseRef-ST-firmware-spark"
NO_GENERIC_LICENSE[ST-firmware-spark] = "LICENSE-ST-firmware-spark"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6 \
                    file://LICENSE-ST-firmware-spark;md5=901f6804b1c7b8d3e2f53255f8a372b5"
COMPATIBLE_MACHINE = "^(spark)$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PROVIDES = "virtual/kernel"
KERNEL_VERSION = "2.6.32.81_stm24_0217"
PR = "r0"

HDS_SPARK_BIN_DIR ?= "/oe/hds-binare/spark-gis8120"
HDS_SPARK_MANIFEST = "${THISDIR}/../../files/hds-spark/gis8120-binare.sha256"
# MDE1912B (19.12.2026): the other SH4 boards of this line (conf/machine/spark7162.conf, atevio7500.conf), with the binaries of
# the public Open Vision 7.7 r435 image of each board (kernel 2.6.32.81_stm24_0218), prepared by
# oe-build/sh4-musl/pregateste-binare-spark.py --model <MACHINEBUILD> --kv 2.6.32.81_stm24_0218 (R/STUDIU-MDE1912B.md).
# The machine overrides beat :spark (both machines carry spark in MACHINEOVERRIDES); on spark nothing changes.
KERNEL_VERSION:spark7162 = "2.6.32.81_stm24_0218"
HDS_SPARK_BIN_DIR:spark7162 = "/oe/hds-binare/spark7162-amikoalien"
HDS_SPARK_MANIFEST:spark7162 = "${THISDIR}/../../files/hds-spark/amikoalien-binare.sha256"
KERNEL_VERSION:atevio7500 = "2.6.32.81_stm24_0218"
HDS_SPARK_BIN_DIR:atevio7500 = "/oe/hds-binare/atevio7500"
HDS_SPARK_MANIFEST:atevio7500 = "${THISDIR}/../../files/hds-spark/atevio7500-binare.sha256"
SRC_URI = "file://${HDS_SPARK_MANIFEST} file://LICENSE-ST-firmware-spark"
S = "${UNPACKDIR}"
# fisierele binare nu trec prin fetcher (nu sunt in depozit): constructia se reface cand se schimba lista sumelor
do_compile[file-checksums] += "${HDS_SPARK_MANIFEST}:True"

inherit deploy

do_configure[noexec] = "1"

python do_compile() {
    import hashlib, os
    baza = d.getVar('HDS_SPARK_BIN_DIR')
    lista = d.getVar('HDS_SPARK_MANIFEST')
    intrari = []
    for rand in open(lista, encoding='utf-8'):
        rand = rand.strip()
        if not rand or rand.startswith('#'):
            continue
        suma, cale = rand.split(None, 1)
        intrari.append((suma, cale.lstrip('*')))
    if not intrari:
        bb.fatal('spark: lista sumelor e goala (%s): fisierele testerului nu au fost puse inca cu '
                 'oe-build/sh4-musl/pregateste-binare-spark.py' % lista)
    lipsa, gresite = [], []
    for suma, cale in intrari:
        f = os.path.join(baza, cale)
        if not os.path.isfile(f):
            lipsa.append(cale)
            continue
        h = hashlib.sha256(open(f, 'rb').read()).hexdigest()
        if h != suma:
            gresite.append(cale)
    if lipsa or gresite:
        bb.fatal('spark: binarele din %s nu se potrivesc cu %s: lipsa %s; suma gresita %s'
                 % (baza, lista, lipsa[:10], gresite[:10]))
    cai = [c for _, c in intrari]
    for necesar in ('boot/uImage', 'boot/audio.elf', 'boot/video.elf'):
        if necesar not in cai:
            bb.fatal('spark: lipseste %s din lista sumelor' % necesar)
    kv = d.getVar('KERNEL_VERSION')
    if not any(c.startswith('lib/modules/%s/' % kv) and c.endswith('.ko') for c in cai):
        bb.fatal('spark: nu e niciun modul .ko pentru %s in lista sumelor' % kv)
    open(os.path.join(d.getVar('B'), 'lista.txt'), 'w').write('\n'.join(cai) + '\n')
}

do_install() {
	install -d ${D}/boot ${D}/lib/modules/${KERNEL_VERSION} ${D}/lib/firmware
	while read cale; do
		case "$cale" in
			boot/uImage) ;;
			boot/*.elf|lib/firmware/*|lib/modules/${KERNEL_VERSION}/*)
				install -D -m 0644 "${HDS_SPARK_BIN_DIR}/$cale" "${D}/$cale" ;;
			*) bbfatal "spark: cale neasteptata in lista sumelor: $cale" ;;
		esac
	done < ${B}/lista.txt
}

do_deploy() {
	install -m 0644 ${HDS_SPARK_BIN_DIR}/boot/uImage ${DEPLOYDIR}/uImage
	install -m 0644 ${HDS_SPARK_BIN_DIR}/boot/uImage ${DEPLOYDIR}/uImage-${KERNEL_VERSION}.bin
}
addtask deploy after do_install before do_build
# MDE1912B: on the Fortis HS8200 (atevio7500) the image runs from a USB stick and the receiver's loader reads the kernel from
# boot/uImage of the stick root (Open Vision and Audioniek stick images), so there kernel-image carries /boot/uImage.
do_install:append:atevio7500() {
	install -m 0644 ${HDS_SPARK_BIN_DIR}/boot/uImage ${D}/boot/uImage
}
FILES:kernel-image:atevio7500 = "/boot/uImage"
# AS1496 (22.12.2026, read on a Truman Top Box 2) and MOD2212A: stmcore-display-sti7105.ko asks for the firmware "component" (%s.fw), and in the public Open Vision
# images of both STi7105 boards /lib/firmware/component.fw is a link to component_7105_hdk7105.fw. pregateste-binare-spark.py passes over links, so it was missing
# here and the component output (YPbPr) of the video chip could stay unconfigured. The STi7111 boards (gis8120, fulanspark, skylink7111) have it as a file.
do_install:append:spark7162() {
	ln -s component_7105_hdk7105.fw ${D}/lib/firmware/component.fw
}
do_install:append:atevio7500() {
	ln -s component_7105_hdk7105.fw ${D}/lib/firmware/component.fw
}

# RST0812A (08.12.2026): numele pachetului cu versiunea nucleului ca la kernel.bbclass (KERNEL_VERSION_PKG_NAME =
# legitimize_package_name(KERNEL_VERSION): "_" -> "-", litere mici). opkg-build primeste numai [a-z0-9.+-] in numele
# pachetului, iar "kernel-image-2.6.32.81_stm24_0217" oprea do_package_write_ipk („contains illegal characters”, gis8120,
# coada 08.12 14:04). KERNEL_VERSION ramane cel adevarat (calea modulelor, RPROVIDES kernel-${KERNEL_VERSION}).
KERNEL_VERSION_PKG_NAME = "${@d.getVar('KERNEL_VERSION').replace('_', '-').lower()}"
PACKAGES = "kernel-image kernel-image-${KERNEL_VERSION_PKG_NAME} kernel-base kernel-modules spark-bin-drivere spark-bin-firmware"
# nucleul sta in mtd5, nu in radacina; pachetul e numai evidenta (din sistem pornit nu se scrie in flash)
ALLOW_EMPTY:kernel-image = "1"
ALLOW_EMPTY:kernel-image-${KERNEL_VERSION_PKG_NAME} = "1"
ALLOW_EMPTY:kernel-base = "1"
ALLOW_EMPTY:kernel-modules = "1"
RDEPENDS:kernel-modules = "spark-bin-drivere"
FILES:spark-bin-drivere = "/lib/modules/${KERNEL_VERSION}"
FILES:spark-bin-firmware = "/boot/*.elf /lib/firmware"
RPROVIDES:spark-bin-drivere = "kernel-${KERNEL_VERSION}"
# hdsatelit-base cere kernel-module-tun (OpenVPN); modulele binare nu se impart in pachete kernel-module-*, deci il da
# spark-bin-drivere. pregateste-binare-spark.py spune in raport daca tun.ko e printre modulele testerului ("tun": da/nu);
# daca nu e (si nici in nucleu), randul acesta se scoate si OpenVPN ramane fara tun pe spark (de scris motivul).
RPROVIDES:spark-bin-drivere += "kernel-module-tun"
# SPK0712A (07.12.2026): bitbake cere un furnizor pentru ORICE kernel-module-* din RDEPENDS si RRECOMMENDS (taskdata.add_tasks
# le pune in aceeasi lista), iar nucleele OE il dau prin PACKAGES_DYNAMIC (kernel.bbclass: "^${KERNEL_PACKAGE_NAME}-module-.*").
# Nucleul binar nu mosteneste kernel.bbclass, deci fara randul de mai jos citirea cadea la primul kernel-module-* cerut
# (coada CNS0412A 07.12 08:39: kernel-module-crypto_algapi din RRECOMMENDS:packagegroup-base-wifi; in lantul imaginii sunt 67).
# Ca la orice nucleu OE: un modul recomandat care nu exista nu se instaleaza (opkg sare peste Recommends lipsa).
PACKAGES_DYNAMIC += "^kernel-module-.*"
# Modulele compilate IN nucleu (modules.builtin al receptorului testerului, lista in linux-spark-bin-module-in-nucleu.inc):
# functia lor e deja in uImage, deci spark-bin-drivere (instalat mereu) le da ca pachete virtuale, cu numele OE
# (litere mici, "_" -> "-", ca legitimize_package_name din kernel-module-split) si, pentru cele cu "_", si cu numele scris
# asa (packagegroup-base cere "kernel-module-crypto_algapi"). Asa se implinesc si RDEPENDS-urile tari pe ele, nu numai
# recomandarile.
require linux-spark-bin-module-in-nucleu.inc
RPROVIDES:spark-bin-drivere += "${@' '.join(sorted(set('kernel-module-' + v for n in d.getVar('HDS_SPARK_MODULE_IN_NUCLEU').split() for v in (n.lower().replace('_', '-'), n.lower()))))}"
INSANE_SKIP:spark-bin-drivere += "already-stripped arch ldflags file-rdeps"
INSANE_SKIP:spark-bin-firmware += "already-stripped arch ldflags file-rdeps"
# RST0812A (08.12.2026): binarele testerului se pun exact cum sunt. Fara randurile de mai jos, do_package le dezbraca si muta
# informatiile de depanare in .debug/ langa fiecare .ko, iar reteta n-are pachet -dbg, deci .debug ramaneau in spark-bin-drivere:
# do_package_qa cadea cu 44 de „non debug package contains .debug directory ... [debug-files]” (bitbake -c package_qa
# linux-spark-bin pe gis8120, 08.12 ~12:58). Si fara cadere, un .ko dezbracat n-ar mai avea suma din catalogul gis8120.json
# (poarta vendor verifica fiecare fisier), iar audio.elf/video.elf sunt ELF ST231, pe care strip-ul sh4 nu trebuie sa le atinga.
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
