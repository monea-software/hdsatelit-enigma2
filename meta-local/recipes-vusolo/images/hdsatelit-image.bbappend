# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Vu+ Solo (VSO0512A, 05.12.2026; un tester; Eduard 04.12 20:25 „Da, amandoua”): NAND 128 MB, partitia mtd0 116 MiB (924 LEB,
# ~111,9 MiB volum UBI, ~102,7 MiB in df). Imaginea memoriei mici intreaga are 149,5 MiB UBI (masurat, R/STADIU-VSO0512A.md).
#   A (HDS_VARIANTA=usb): sistemul intreg (fara reducerea hdsflashmic, cu completarile) pe stick sau disc USB:
#     hdsatelit-vusolo/{rootfs.tar.bz2, imageversion} in ${IMAGE_NAME}_stick.zip (classes/hds-usb-image.bbclass,
#     hds_usb_stick_propriu); pornirea mica a noastra in NAND (recipes-vusolo/images/hdsatelit-pornire-stick-image.bbappend).
#   B (HDS_VARIANTA=nand, implicita; suprascrierea hdsflashmic): tot sistemul in NAND, UBIFS ca la Solo SE, dar taiat
#     dupa files/hds-nand-mica-vusolo.txt si cu sursa .py a enigma2 inlocuita de capul care ruleaza .pyc-ul (files/
#     hds-nand-mica.py, aceeasi unealta ca la DM500HD/DM800SE B): 89,9 MiB UBI masurat pe PC, ~12,8 MiB liberi in df.
#     Nucleul linux-vuplus 3.9.6 n-are SQUASHFS, XZ si niciun sistem de unire (unionfs/aufs/overlayfs), deci forma DM500HD
#     (squashfs + strat scriibil) nu exista aici; UBIFS e deja comprimat (zlib) si scriibil. Pachetele imaginii stau pe loc
#     (hold): o versiune noua a lui enigma2-hdsatelit ar aduce inapoi ~15 MiB de sursa .py, mai mult decat locul liber, deci
#     versiunea noua vine ca imagine noua (marcajul varianta=nand-mica, citit de Components/HdsActualizari.py din imagine).
# Totul sub suprascrierea :vusolo (si :hdsusb / conditia hdsflashmic), deci pe celelalte masini nu se schimba nimic.
#
# Portile smoke si vendor leaga raportul de arhiva DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP: pe varianta A arhiva sistemului e
# _stick.zip (scrisa direct in DEPLOY_DIR_IMAGE de hds_usb_stick_propriu); pe NAND ramane _usb.zip din hdsatelit-image.bb.
HDS_MARCAJ_ZIP:vusolo:hdsusb = "${IMAGE_NAME}_stick.zip"

# --- varianta B
# Limita fisierului UBI (root_cfe_auto.jffs2) pentru B: masurat 89,9 MiB pe sistemul Solo SE cu driverele vusolo (o aproximare:
# modulele 3.13.5 in locul celor 3.9.6, enigma2 al lui Solo SE); 94 MiB lasa macar ~8,7 MiB in df pentru setari, canale si
# pachetele luate din feed (ca DM500HD B, ~8 MiB scriibili). Plafonul de 80 MiB de dinainte (VUM0112A, „de masurat la prima
# constructie”) era o presupunere: imaginea intreaga are 149,5 MiB, iar B cu taierile 89,9; sub 80 n-ar ramane nimic din enigma2.
HDS_FLASH_MIC_MAXIM_MIB:vusolo = "94"
HDS_VUSOLO_NAND_UNEALTA := "${THISDIR}/../../files/hds-nand-mica.py"
HDS_VUSOLO_NAND_LISTA := "${THISDIR}/../../files/hds-nand-mica-vusolo.txt"
HDS_VUSOLO_NAND_PYTHON = "${STAGING_BINDIR_NATIVE}/python3-native/python3"
HDS_VUSOLO_NAND = "${@'1' if d.getVar('MACHINE') == 'vusolo' and 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else '0'}"
do_rootfs[depends] += "${@'python3-native:do_populate_sysroot' if d.getVar('HDS_VUSOLO_NAND') == '1' else ''}"
do_rootfs[file-checksums] += "${@'%s:True %s:True' % (d.getVar('HDS_VUSOLO_NAND_UNEALTA'), d.getVar('HDS_VUSOLO_NAND_LISTA')) if d.getVar('HDS_VUSOLO_NAND') == '1' else ''}"
do_rootfs[vardeps] += "HDS_VUSOLO_NAND "
# Taierea trebuie sa vina INAINTEA portii de marime (hds_poarta_marime_radacina, ultimul pas din reteta), care pe NAND compara
# estimarea UBIFS cu HDS_FLASH_MIC_MAXIM_MIB: poarta se scoate din lista si se cheama din nou, dupa taiere, prin
# hds_poarta_marime_vusolo (aceeasi functie). Pe varianta A (usb, tar.bz2) poarta da numai o nota, ca inainte.
ROOTFS_POSTPROCESS_COMMAND:remove:vusolo = "hds_poarta_marime_radacina"
ROOTFS_POSTPROCESS_COMMAND:append:vusolo = " hds_vusolo_nand_rootfs hds_poarta_marime_vusolo "
# dupa curatenia OE (run-postinsts): pachetele imaginii tinute pe loc (hold), ca un `opkg upgrade` sa nu aduca singur sursa .py
ROOTFS_POSTUNINSTALL_COMMAND:append:vusolo = " hds_vusolo_nand_tine "

python hds_poarta_marime_vusolo () {
    bb.build.exec_func('hds_poarta_marime_radacina', d)
}

hds_vusolo_nand_rootfs() {
	[ "${HDS_VUSOLO_NAND}" = 1 ] || return 0
	P=${HDS_VUSOLO_NAND_PYTHON}
	U=${HDS_VUSOLO_NAND_UNEALTA}
	L=${HDS_VUSOLO_NAND_LISTA}
	r=${IMAGE_ROOTFS}
	[ -x "$P" ] || bbfatal "Vu+ Solo B: lipseste python3-native ($P)"
	$P $U scoate $r $L --raport ${T}/vusolo-nand-scoate.json || bbfatal "Vu+ Solo B: scoaterea pachetelor a cazut"
	$P $U importuri $r $L --raport ${T}/vusolo-nand-importuri.json \
		|| bbfatal "Vu+ Solo B: enigma2 nu ar porni (importuri lipsa, ${T}/vusolo-nand-importuri.json)"
	$P -X no_debug_ranges $U pyc $r --raport ${T}/vusolo-nand-pyc.json || bbfatal "Vu+ Solo B: .pyc-urile nu s-au refacut"
	$P $U fara-py $r $L --raport ${T}/vusolo-nand-fara-py.json || bbfatal "Vu+ Solo B: sursa .py nu s-a inlocuit cu capul"
	# listele opkg in RAM: un `opkg update` scrie cativa MB, iar in NAND raman ~13 MiB
	c=$r${sysconfdir}/opkg/opkg.conf
	[ -f $c ] || bbfatal "Vu+ Solo B: lipseste opkg.conf"
	if grep -q '^option lists_dir' $c; then
		sed -i 's#^option lists_dir.*#option lists_dir /var/volatile/lib/opkg/lists#' $c
	else
		echo 'option lists_dir /var/volatile/lib/opkg/lists' >> $c
	fi
	install -d $r${sysconfdir}/default/volatiles
	printf '%s\n' 'd root root 0755 /var/volatile/lib none' 'd root root 0755 /var/volatile/lib/opkg none' \
		'd root root 0755 /var/volatile/lib/opkg/lists none' > $r${sysconfdir}/default/volatiles/99_hds_nand_mica
	rm -rf $r/var/lib/opkg/lists
	# marcajul variantei (Components/HdsActualizari.py, HdsEpgSalvare.py: actualizarile imaginii = imagine noua, ghidul in
	# RAM) si pachetele imaginii: numai pe ele le opreste actualizarea din feed; ce se ia din feed la cerere se actualizeaza
	f=$r${sysconfdir}/hdsatelit-model
	[ -s $f ] || bbfatal "Vu+ Solo B: lipseste marcajul modelului"
	grep -q '^varianta=' $f && bbfatal "Vu+ Solo B: marcajul are deja o varianta"
	echo 'varianta=nand-mica' >> $f
	install -d $r${datadir}/hdsatelit
	sed -n 's/^Package: //p' $r/var/lib/opkg/status | sort > $r${datadir}/hdsatelit/pachete-imagine-nand.txt
	[ -s $r${datadir}/hdsatelit/pachete-imagine-nand.txt ] || bbfatal "Vu+ Solo B: lista pachetelor e goala"
	grep -qx 'vuplus-dvb-modules-vusolo' $r${datadir}/hdsatelit/pachete-imagine-nand.txt || bbfatal "Vu+ Solo B: driverele placii au iesit"
	grep -qx 'ofgwrite' $r${datadir}/hdsatelit/pachete-imagine-nand.txt || bbfatal "Vu+ Solo B: programul de scriere a iesit"
}

hds_vusolo_nand_tine() {
	[ "${HDS_VUSOLO_NAND}" = 1 ] || return 0
	${HDS_VUSOLO_NAND_PYTHON} ${HDS_VUSOLO_NAND_UNEALTA} tine ${IMAGE_ROOTFS} --raport ${T}/vusolo-nand-tine.json \
		|| bbfatal "Vu+ Solo B: pachetele imaginii nu s-au tinut pe loc"
}
