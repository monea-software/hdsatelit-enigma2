# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Vu+ Solo (VSO0512A, 05.12.2026): aceeasi pornire mica (files/hds-pornire-stick = /sbin/init, legatura, ca initramfs-ul
# OE-Alliance al nucleului linux-vuplus 3.9.6 sa intre in radacina din NAND, exact ca la DM8000), fara sigla Dream: pe Vu+
# Solo nucleul si radacina mica le scrie incarcatorul CFE din vuplus/solo, iar placa n-are poza de pornire. In plus
# /etc/hds-pornire-scriere = vuplus/solo: dupa ce pornirea mica a ajuns pe receptor (deci scrierea a reusit), scriptul
# redenumeste dosarul de pe stick in vuplus/solo-scris, altfel incarcatorul (reboot.update, fara force.update) ar cere
# apasarea Power la fiecare pornire cu stickul inauntru. Totul sub :vusolo; pe Dreambox reteta nu se schimba.
COMPATIBLE_MACHINE:vusolo = "^vusolo$"
SRC_URI:remove:vusolo = "https://source.mynonpublic.com/dreambox/dreambox-bootlogo_${BOOTLOGO_DREAM}_${MACHINE}.tar.bz2;name=${MACHINE}"
HDS_PORNIRE_SCRIERE:vusolo = "vuplus/${UPDATE_DIR}"

do_install:vusolo() {
	for f in hds-pornire-stick hds-pagina-stare; do
		if grep -q "$(printf '\r')" ${S}/$f; then
			bbfatal "hdsatelit-pornire-stick: $f are sfarsit de rand CRLF"
		fi
	done
	[ "${HDS_PORNIRE_SCRIERE}" = "vuplus/solo" ] || bbfatal "hdsatelit-pornire-stick: dosarul de scriere Vu+ Solo nu e vuplus/solo (${HDS_PORNIRE_SCRIERE})"
	install -d ${D}${base_sbindir} ${D}${sbindir} ${D}${sysconfdir}
	install -m 0755 ${S}/hds-pornire-stick ${D}${base_sbindir}/hds-pornire-stick
	# initramfs-ul nucleului Vu+ Solo primeste radacina din NAND numai daca /sbin/init e o LEGATURA (sau are /sbin/ldconfig)
	ln -sf hds-pornire-stick ${D}${base_sbindir}/init
	install -m 0755 ${S}/hds-pagina-stare ${D}${sbindir}/hds-pagina-stare
	echo "${MACHINE}" > ${D}${sysconfdir}/hds-pornire-masina
	echo "${HDS_PORNIRE_SCRIERE}" > ${D}${sysconfdir}/hds-pornire-scriere
	install -d ${D}/media/stick ${D}/mnt/rad ${D}/run ${D}/tmp ${D}/proc ${D}/sys ${D}/dev
}

FILES:${PN}:append:vusolo = " ${sysconfdir}/hds-pornire-scriere"
