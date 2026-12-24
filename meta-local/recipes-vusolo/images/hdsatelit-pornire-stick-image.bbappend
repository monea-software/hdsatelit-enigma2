# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Vu+ Solo (VSO0512A, 05.12.2026): pornirea mica in NAND, varianta A (sistemul intreg pe stick sau disc USB). Se construieste
# in ACELASI dosar cu hdsatelit-image (HDS_VARIANTA=usb, builds/hds070/vusolo-usb), imediat dupa el (fa-imagine-070-model.sh):
# acelasi nucleu, deci modulele din sistemul de pe stick (/lib/modules/3.9.6) se potrivesc cu nucleul din NAND.
#
# Arhiva ${IMAGE_NAME}_usb.zip are forma pe care o scrie incarcatorul CFE de pe stick, ca imaginile Vu+ Solo OE-Alliance:
#   vuplus/solo/kernel_cfe_auto.bin   nucleul linux-vuplus 3.9.6 (vmlinux gzip -9, cu initramfs-ul OE-Alliance inclus), mtd1
#   vuplus/solo/root_cfe_auto.jffs2   UBI (numele cerut de incarcator), volumul rootfs cu radacina mica, mtd0
#   vuplus/solo/imageversion, vuplus/solo/reboot.update (receptorul reporneste singur dupa scriere)
# Tipul propriu (hdsvusolo), nu ubi: IMAGE_CMD:ubi:append din vusolo.conf sterge ${DEPLOY_DIR_IMAGE}/*.manifest, deci si
# manifestul sistemului de pe stick construit chiar inainte in acelasi dosar (unealta de unire il compara cu al nostru).
# Pornirea: CFE incarca nucleul din mtd1; initramfs-ul lui (CONFIG_CMDLINE_OVERRIDE: ubi.mtd=0 root=ubi0:rootfs) cauta un
# stick OE-Alliance (FAT + eticheta rootfs + STARTUP); cum nu e, monteaza ubi0:rootfs si face switch_root aici, fiindca
# /sbin/init e legatura (files/hds-pornire-stick). In nucleu sunt incluse BRCM_USB, USB_STORAGE, EXT4, VFAT, LOOP, SWAP.
# Totul sub :vusolo; pe Dreambox (dm8000, dm800se, dm500hd) reteta si .nfi-ul raman cum erau.
COMPATIBLE_MACHINE:vusolo = "^vusolo$"
# kernel-base (pachetul kernel-<KV>, cerut si de modulele din sistemul de pe stick): numele comun al celor doua manifeste,
# prin care unealta de unire (oe-build/uneste_arhiva_vusolo.py) dovedeste ca nucleul din NAND e al modulelor de pe stick
IMAGE_INSTALL:append:vusolo = " kernel-base"
# CNF0712A (07.12.2026): FARA kernel-image. Reteta OE-Alliance linux-vuplus_3.9.6.bb (KERNEL_IMAGETYPE = "vmlinux",
# KERNEL_IMAGEDEST = "tmp") pune nucleul numai ca /tmp/vmlinux.gz in kernel-image si sterge /tmp/vmlinux-3.9.6, deci
# kernel-vmlinux (FILES = /tmp/vmlinux-${KERNEL_VERSION_NAME}) iese gol si nu se face; kernel.bbclass din 6.0 adauga insa
# RDEPENDS:kernel-image += "kernel-vmlinux (= ${EXTENDPKGV})" cand KERNEL_IMAGETYPE e vmlinux. Reteta pune si
# RPROVIDES:kernel-image += kernel-vmlinux, dar fara versiune, iar opkg (libsolv) nu satisface cu ea o cerere cu versiune:
# kernel-image nu se mai poate instala (vusolo-stick 07.12 08:39: "nothing provides kernel-vmlinux = 3.9.6-r6 needed by
# kernel-image-3.9.6"; controlul pachetului: Depends kernel-vmlinux (= 3.9.6-r6), Provides kernel-image, kernel-vmlinux).
# Pornirea mica nu are nevoie de el: nucleul din mtd1 il ia IMAGE_CMD:hdsvusolo din ${DEPLOY_DIR_IMAGE}/vmlinux-vusolo.bin,
# iar pkg_postinst:kernel-image al retetei ar sterge si ar rescrie mtd1 (flash_erase, nandwrite) cand /tmp/vmlinux.gz exista.
# Sistemul de pe stick nu-l are nici el (--no-install-recommends: kernel-base doar il recomanda).
IMAGE_INSTALL:remove:vusolo = "kernel-image"
IMAGE_TYPES += "hdsvusolo"
IMAGE_FSTYPES:vusolo = "hdsvusolo"
# nucleul din mtd1 (4 MiB in profilul hdsatelit-modele/vusolo: kernel_kib=4096)
HDS_VUSOLO_NUCLEU_MAXIM_KIB ?= "4096"
# radacina mica (busybox, glibc, mke2fs, bzip2, nucleul ca pachet): cativa MiB din cei ~111 ai volumului
HDS_VUSOLO_PORNIRE_MAXIM_MIB ?= "24"

ROOTFS_POSTPROCESS_COMMAND:remove:vusolo = "hds_pornire_stick_verifica"
ROOTFS_POSTPROCESS_COMMAND:append:vusolo = " hds_pornire_stick_verifica_vusolo "
hds_pornire_stick_verifica_vusolo() {
	r=${IMAGE_ROOTFS}
	[ -L $r/sbin/init ] || bbfatal "pornirea mica Vu+ Solo: /sbin/init nu e legatura (initramfs-ul nucleului ar refuza radacina)"
	[ "$(readlink $r/sbin/init)" = hds-pornire-stick ] || bbfatal "pornirea mica Vu+ Solo: /sbin/init nu trimite la hds-pornire-stick"
	for f in bin/busybox usr/sbin/hds-pagina-stare etc/hds-pornire-masina etc/hds-pornire-scriere; do
		[ -e $r/$f ] || bbfatal "pornirea mica Vu+ Solo: lipseste /$f"
	done
	# CZT0712A (07.12.2026): update-alternatives face /sbin/mke2fs -> /sbin/mke2fs.e2fsprogs, legatura ABSOLUTA; testul -e o
	# urma pe sistemul de constructie, nu in radacina imaginii (aceeasi verificare a oprit dm800se-disc pe 06.12 04:00, MOD0512A
	# b6771a7916). Legaturile se rezolva in $r (absolute si relative, cel mult 8 pasi) si se cere un fisier executabil.
	mk=
	for c in /sbin/mke2fs /usr/sbin/mke2fs; do
		t=$c
		for i in 1 2 3 4 5 6 7 8; do
			[ -L "$r$t" ] || break
			l=$(readlink "$r$t")
			case "$l" in /*) t=$l ;; *) t=$(dirname "$t")/$l ;; esac
		done
		[ -f "$r$t" ] && [ -x "$r$t" ] && mk=$c && break
	done
	[ -n "$mk" ] || bbfatal "pornirea mica Vu+ Solo: lipseste mke2fs"
	[ "$(cat $r/etc/hds-pornire-masina)" = "${MACHINE}" ] || bbfatal "pornirea mica Vu+ Solo: hds-pornire-masina gresit"
	[ "$(cat $r/etc/hds-pornire-scriere)" = "vuplus/${UPDATE_DIR}" ] || bbfatal "pornirea mica Vu+ Solo: hds-pornire-scriere gresit"
	# nimic care sa scrie memoria interna: fara mtd-utils (flash_erase, nandwrite), fara ofgwrite, fara enigma2 si Python
	for p in flash_erase nandwrite ubiformat flashcp ofgwrite ofgwrite_bin enigma2 python3; do
		for d in bin sbin usr/bin usr/sbin; do
			[ ! -e $r/$d/$p ] || bbfatal "pornirea mica Vu+ Solo: /$d/$p nu are ce cauta aici"
		done
	done
	true
}

do_image_hdsvusolo[depends] += "mtd-utils-native:do_populate_sysroot virtual/kernel:do_deploy"
do_image_hdsvusolo[vardeps] += "HDS_VUSOLO_NUCLEU_MAXIM_KIB HDS_VUSOLO_PORNIRE_MAXIM_MIB MKUBIFS_ARGS UBINIZE_ARGS"

IMAGE_CMD:hdsvusolo () {
	W=${WORKDIR}/hdsvusolo
	V=$W/vuplus/${UPDATE_DIR}
	rm -rf $W
	mkdir -p $V
	[ "${UPDATE_DIR}" = solo ] || bbfatal "pornirea mica Vu+ Solo: UPDATE_DIR este ${UPDATE_DIR}, nu solo"
	[ "${ROOTFS_FILE}" = root_cfe_auto.jffs2 ] && [ "${KERNEL_FILE}" = kernel_cfe_auto.bin ] \
		|| bbfatal "pornirea mica Vu+ Solo: numele fisierelor incarcatorului nu sunt cele din vusolo.conf"
	# 1. radacina mica: UBIFS cu geometria masinii (vuplus.inc: -m 2048 -e 126976 -c 4096) si UBI cu volumul rootfs, care se
	#    intinde singur pe tot mtd0 (autoresize), ca imaginile OE-Alliance ale masinii
	mkfs.ubifs -r ${IMAGE_ROOTFS} -o $W/rootfs.ubifs ${MKUBIFS_ARGS} || bbfatal "pornirea mica Vu+ Solo: mkfs.ubifs a cazut"
	printf '[ubifs]\nmode=ubi\nimage=%s\nvol_id=0\nvol_type=dynamic\nvol_name=%s\nvol_flags=autoresize\n' \
		$W/rootfs.ubifs ${UBI_VOLNAME} > $W/ubinize.cfg
	ubinize -o $V/${ROOTFS_FILE} ${UBINIZE_ARGS} $W/ubinize.cfg || bbfatal "pornirea mica Vu+ Solo: ubinize a cazut"
	o=$(stat -c %s $V/${ROOTFS_FILE})
	[ $o -le $(expr ${HDS_VUSOLO_PORNIRE_MAXIM_MIB} \* 1048576) ] \
		|| bbfatal "pornirea mica Vu+ Solo: UBI are $o octeti, peste ${HDS_VUSOLO_PORNIRE_MAXIM_MIB} MiB"
	# 2. nucleul din aceeasi constructie, comprimat ca in vusolo.conf (gzip -9); trebuie sa incapa in mtd1
	[ -s ${DEPLOY_DIR_IMAGE}/vmlinux-${MACHINE}.bin ] || bbfatal "pornirea mica Vu+ Solo: lipseste vmlinux-${MACHINE}.bin"
	gzip -9cn ${DEPLOY_DIR_IMAGE}/vmlinux-${MACHINE}.bin > $V/${KERNEL_FILE}
	n=$(stat -c %s $V/${KERNEL_FILE})
	[ $n -le $(expr ${HDS_VUSOLO_NUCLEU_MAXIM_KIB} \* 1024) ] \
		|| bbfatal "pornirea mica Vu+ Solo: nucleul are $n octeti, peste ${HDS_VUSOLO_NUCLEU_MAXIM_KIB} KiB (mtd1)"
	echo ${IMAGE_VER_STRING} > $V/imageversion
	echo "This file forces a reboot after the update." > $V/reboot.update
	# 3. arhiva, direct in DEPLOY_DIR_IMAGE (ca _flash.zip / _web.zip), cu zipfile din Python-ul de constructie
	rm -f ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_usb.zip
	${PYTHON} -c 'import os, sys, zipfile
w, iesire = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(iesire, "w", zipfile.ZIP_DEFLATED) as z:
    for n in ("kernel_cfe_auto.bin", "root_cfe_auto.jffs2", "imageversion", "reboot.update"):
        z.write(os.path.join(w, "vuplus", "solo", n), "vuplus/solo/" + n)' $W ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_usb.zip \
		|| bbfatal "pornirea mica Vu+ Solo: arhiva nu s-a facut"
	bbnote "pornirea mica Vu+ Solo: ${IMAGE_NAME}_usb.zip (UBI $o octeti, nucleul $n octeti)"
	rm -rf $W
}
