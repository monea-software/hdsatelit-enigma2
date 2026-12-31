# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Varianta B a Dreambox DM500HD (DHB0412A, 04.12.2026; Eduard 20:25: „pentru cine n-are disc”): tot sistemul in NAND-ul
# de 64 MB, ca .nfi scris din modul de salvare. Varianta A (sistemul pe discul eSATA, HDS_VARIANTA=usb) ramane neschimbata.
#
# Totul sta sub suprascrierea hdsnandmica (conf/distro/hdsatelit.conf: HDS_VARIANTA = "nand-mica" pe o masina din
# HDS_MASINI_NAND_MICA), deci pe celelalte masini si variante clasa nu schimba nimic. Masina e si in HDS_MASINI_FLASH_MIC
# (hdsflashmic): romana si engleza in imagine, completarile in feed.
#
# 1. do_rootfs (ROOTFS_POSTPROCESS_COMMAND, hds_nand_mica_rootfs), cu files/hds-nand-mica.py si lista
#    files/hds-nand-mica-dm500hd.txt (aceleasi pe care le ruleaza proba de pe PC):
#    scoate (numai radacinile listei si dependintele lor raman; restul vine din feed la cerere), importuri (paza: tot ce
#    importa enigma2 la pornire exista), pyc (.pyc-urile enigma2 refacute fara tabelele de coloane, cu python3-native de
#    aceeasi versiune ca al receptorului), fara-py (sursa .py devine un cap de 8 randuri care ruleaza .pyc-ul, ca incarcarea
#    dupa cale si scripturile sa mearga; __pycache__-ul capului facut aici); apoi listele
#    opkg in RAM (/var/volatile: altfel `opkg update` ar umple stratul scriibil), marcajul varianta=nand-mica in
#    /etc/hdsatelit-model (citit de Components/HdsActualizari.py: actualizarile imaginii vin numai ca .nfi intreg),
#    lista pachetelor din imagine, /boot in fstab si locul /mnt/nand pentru partitia JFFS2.
# 2. do_image_hdsnfi (IMAGE_CMD:hdsnfi): partitia boot (JFFS2 din /boot, ca image_types_nfi), partitia root (hds-nand-mica.py
#    root: busybox + glibc + files/hds-pornire-nand ca /sbin/init + hds/sistem.sqsh, squashfs xz cu blocul cel mai mic care
#    incape, JFFS2 cu optiunile BSP), poarta de 52 MiB din 60, buildimage (.nfi), apoi ${IMAGE_NAME}_nand.zip cu .nfi si
#    imageversion, scris direct in DEPLOY_DIR_IMAGE (portile smoke/vendor din do_image_complete il cauta acolo inaintea
#    copierii sstate) si sigilat de files/hds-dm500hd-size.py (marcajul modelului + proba de marime legata de NFI).
#    Inainte de squashfs: `fisiere` (randurile fisier ale listei) si `compacteaza` (DNM1312A: .mo si .pyc, fara pierderi).
#
# Caile (puse de recipes-dm500hd/images/hdsatelit-image.bbappend cu THISDIR): HDS_NAND_MICA_UNEALTA, HDS_NAND_MICA_LISTA,
# HDS_NAND_MICA_INIT, HDS_DM500HD_SIZE, HDS_DM500HD_MODEL.

HDS_NAND_MICA_BLOCURI ?= "256,512,1024"
HDS_NAND_MICA_PYTHON = "${STAGING_BINDIR_NATIVE}/python3-native/python3"

IMAGE_TYPES += "hdsnfi"
IMAGE_FSTYPES:hdsnandmica = "hdsnfi"
IMAGE_ROOTFS_MAXSIZE:hdsnandmica = ""
MTD_KERNEL:hdsnandmica = "mtd2"
MTD_ROOTFS:hdsnandmica = "mtd3"
HDS_MARCAJ_ZIP:hdsnandmica = "${IMAGE_NAME}_nand.zip"
# nucleul (partitia boot se face din /boot) si sigla Dream pe care o cheama autoexec.bat
IMAGE_INSTALL:append:hdsnandmica = " kernel-image hdsatelit-sigla-dreambox"

ROOTFS_POSTPROCESS_COMMAND:append:hdsnandmica = " hds_nand_mica_rootfs "
# dupa curatenia OE (run-postinsts): pachetele imaginii tinute pe loc (hold), ca un `opkg install` din feed sa nu aduca singur
# o versiune noua a lor in stratul scriibil (hds-nand-mica.py tine)
ROOTFS_POSTUNINSTALL_COMMAND:append:hdsnandmica = " hds_nand_mica_tine "
do_rootfs[depends] += "${@'python3-native:do_populate_sysroot' if 'hdsnandmica' in (d.getVar('OVERRIDES') or '').split(':') else ''}"
do_rootfs[file-checksums] += "${@'%s:True %s:True' % (d.getVar('HDS_NAND_MICA_UNEALTA'), d.getVar('HDS_NAND_MICA_LISTA')) if 'hdsnandmica' in (d.getVar('OVERRIDES') or '').split(':') else ''}"
do_rootfs[vardeps] += "HDS_NAND_MICA_BLOCURI "

hds_nand_mica_rootfs() {
	P=${HDS_NAND_MICA_PYTHON}
	U=${HDS_NAND_MICA_UNEALTA}
	L=${HDS_NAND_MICA_LISTA}
	r=${IMAGE_ROOTFS}
	[ -x "$P" ] || bbfatal "${MACHINE} nand-mica: lipseste python3-native ($P)"
	$P $U scoate $r $L --stick --raport ${T}/nand-mica-scoate.json || bbfatal "${MACHINE} nand-mica: scoaterea pachetelor a cazut"
	$P $U importuri $r $L --raport ${T}/nand-mica-importuri.json || bbfatal "${MACHINE} nand-mica: enigma2 nu ar porni (importuri lipsa, ${T}/nand-mica-importuri.json)"
	$P -X no_debug_ranges $U pyc $r --raport ${T}/nand-mica-pyc.json || bbfatal "${MACHINE} nand-mica: .pyc-urile nu s-au refacut"
	$P $U fara-py $r $L --raport ${T}/nand-mica-fara-py.json || bbfatal "${MACHINE} nand-mica: sursa .py nu s-a inlocuit cu capul"
	# listele opkg in RAM: un `opkg update` scrie cativa MB, iar stratul scriibil are ~8 MiB
	c=$r${sysconfdir}/opkg/opkg.conf
	[ -f $c ] || bbfatal "${MACHINE} nand-mica: lipseste opkg.conf"
	if grep -q '^option lists_dir' $c; then
		sed -i 's#^option lists_dir.*#option lists_dir /var/volatile/lib/opkg/lists#' $c
	else
		echo 'option lists_dir /var/volatile/lib/opkg/lists' >> $c
	fi
	install -d $r${sysconfdir}/default/volatiles
	printf '%s\n' 'd root root 0755 /var/volatile/lib none' 'd root root 0755 /var/volatile/lib/opkg none' \
		'd root root 0755 /var/volatile/lib/opkg/lists none' > $r${sysconfdir}/default/volatiles/99_hds_nand_mica
	rm -rf $r/var/lib/opkg/lists
	# marcajul variantei (Components/HdsActualizari.py, HdsEpgSalvare.py) si pachetele din squashfs: numai pe ele le
	# opreste actualizarea din feed (vin cu .nfi-ul urmator); ce se ia din feed la cerere se actualizeaza ca pana acum
	f=$r${sysconfdir}/hdsatelit-model
	[ -s $f ] || bbfatal "${MACHINE} nand-mica: lipseste marcajul modelului"
	grep -q '^varianta=' $f && bbfatal "${MACHINE} nand-mica: marcajul are deja o varianta"
	echo 'varianta=nand-mica' >> $f
	install -d $r${datadir}/hdsatelit
	sed -n 's/^Package: //p' $r/var/lib/opkg/status | sort > $r${datadir}/hdsatelit/pachete-imagine-nand.txt
	[ -s $r${datadir}/hdsatelit/pachete-imagine-nand.txt ] || bbfatal "${MACHINE} nand-mica: lista pachetelor e goala"
	# partitia boot (nucleul si sigla) numai citire, ca la image_types_nfi; partitia JFFS2 sub /mnt/nand (hds-pornire-nand)
	grep -q '^/dev/mtdblock2' $r${sysconfdir}/fstab || printf '/dev/mtdblock2\t/boot\t\tjffs2\tro\t\t\t\t0 0\n' >> $r${sysconfdir}/fstab
	install -d $r/mnt/nand
	ls $r/boot/vmlinux-*.gz > /dev/null 2>&1 || bbfatal "${MACHINE} nand-mica: lipseste nucleul din /boot"
	[ -s $r/boot/bootlogo-${MACHINE}.elf.gz ] && [ -s $r/boot/bootlogo-${MACHINE}.jpg ] || bbfatal "${MACHINE} nand-mica: lipseste sigla Dream din /boot"
}

hds_nand_mica_tine() {
	${HDS_NAND_MICA_PYTHON} ${HDS_NAND_MICA_UNEALTA} tine ${IMAGE_ROOTFS} --raport ${T}/nand-mica-tine.json 		|| bbfatal "${MACHINE} nand-mica: pachetele imaginii nu s-au tinut pe loc"
}

do_image_hdsnfi[depends] += "mtd-utils-native:do_populate_sysroot squashfs-tools-native:do_populate_sysroot \
    dreambox-buildimage-native:do_populate_sysroot python3-native:do_populate_sysroot \
    dreambox-secondstage-${MACHINE}:do_deploy"
do_image_hdsnfi[file-checksums] += "${@'%s:True %s:True %s:True %s:True %s:True' % (d.getVar('HDS_NAND_MICA_UNEALTA'), d.getVar('HDS_NAND_MICA_INIT'), d.getVar('HDS_DM500HD_SIZE'), d.getVar('HDS_DM500HD_MODEL'), d.getVar('HDS_NAND_MICA_LISTA')) if 'hdsnandmica' in (d.getVar('OVERRIDES') or '').split(':') else ''}"
do_image_hdsnfi[vardeps] += "HDS_NAND_MICA_BLOCURI"

IMAGE_CMD:hdsnfi () {
	P=${HDS_NAND_MICA_PYTHON}
	S=${HDS_DM500HD_SIZE}
	W=${WORKDIR}/hdsnfi
	rm -rf $W
	mkdir -p $W
	# 1. partitia boot: /boot (nucleul gzip, autoexec.bat, sigla), JFFS2 ca image_types_nfi
	mkfs.jffs2 --root=${IMAGE_ROOTFS}/boot --disable-compressor=lzo --compression-mode=size \
		-e ${DREAMBOX_ERASE_BLOCK_SIZE} -n -l --output=$W/boot.jffs2
	$P $S check boot $W/boot.jffs2 > $W/boot-size.json || bbfatal "${MACHINE} nand-mica: nucleul nu incape in partitia boot"
	$P $S check secondstage ${DEPLOY_DIR_IMAGE}/secondstage-${MACHINE}.bin > $W/secondstage-size.json \
		|| bbfatal "${MACHINE} nand-mica: secondstage lipseste sau e prea mare"
	# 2. partitia root: pornirea + squashfs, cu poarta de 52 MiB (rezerva pentru stratul scriibil)
	# NFV1112A (11.12.2026): inainte de squashfs, fisierele din randurile fisier ale listei (hwdb.bin e facut de eudev la
	# constructie si nu apartine niciunui pachet; typelib-urile glib, alsa ucm, pydoc_data apartin unor pachete ramase). Aici,
	# nu in ROOTFS_POSTPROCESS, ca sa taie dupa orice fisier facut la sfarsitul rootfs-ului; o cale fara potrivire opreste.
	$P ${HDS_NAND_MICA_UNEALTA} fisiere ${IMAGE_ROOTFS} ${HDS_NAND_MICA_LISTA} --raport ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.nand-mica-fisiere.json \
		|| bbfatal "${MACHINE} nand-mica: fisierele din lista nu s-au taiat (vezi jurnalul)"
	# DNM1312A (13.12.2026): cataloagele .mo fara intrarile identice si .pyc-urile din usr/lib fara coloane, cu python3-native
	# de aceeasi versiune (numarul magic e verificat); aceeasi purtare, -2,3 MiB in squashfs la DM800SE 0.8.1
	$P ${HDS_NAND_MICA_UNEALTA} compacteaza ${IMAGE_ROOTFS} --raport ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.nand-mica-compacte.json \
		|| bbfatal "${MACHINE} nand-mica: compactarea cataloagelor si a .pyc-urilor a cazut (vezi jurnalul)"
	$P ${HDS_NAND_MICA_UNEALTA} root ${IMAGE_ROOTFS} $W/etapa ${IMGDEPLOYDIR}/${IMAGE_NAME}.rootfs.jffs2 \
		--init ${HDS_NAND_MICA_INIT} --mksquashfs mksquashfs --mkfs mkfs.jffs2 --blocuri-kib ${HDS_NAND_MICA_BLOCURI} \
		--versiune "${DISTRO_NAME}-${DISTRO_VERSION}.${BUILD_VERSION}" --raport ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}.nand-mica.json \
		|| bbfatal "${MACHINE} nand-mica: partitia root nu incape sau nu s-a facut (vezi jurnalul)"
	# Independent of the original JFFS2 limit, reserve half of the 60 MiB root partition.
	$P ${HDS_NAND_MICA_UNEALTA} poarta ${IMGDEPLOYDIR}/${IMAGE_NAME}.rootfs.jffs2 --limita-mib 30 || bbfatal "NAND capacity exceeded"
	rm -rf $W/etapa
	# 3. NFI: secondstage 84, boot, root (buildimage din BSP, ca image_types_nfi)
	${DREAMBOX_BUILDIMAGE} \
		--boot-partition ${DREAMBOX_PART0_SIZE}:${DEPLOY_DIR_IMAGE}/secondstage-${MACHINE}.bin \
		--data-partition ${DREAMBOX_PART1_SIZE}:$W/boot.jffs2 \
		--data-partition ${DREAMBOX_PART2_SIZE}:${IMGDEPLOYDIR}/${IMAGE_NAME}.rootfs.jffs2 \
		> $W/${IMAGE_NAME}.nfi || bbfatal "${MACHINE} nand-mica: buildimage a cazut"
	# 4. arhiva: .nfi + imageversion, direct in DEPLOY_DIR_IMAGE, apoi sigiliul (marcajul + proba de marime)
	printf '%s\n%s\n' "${DISTRO_NAME}-${DISTRO_VERSION}.${BUILD_VERSION}" "Image for WebBrowser Update" > $W/imageversion
	rm -f ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_nand.zip
	$P -c 'import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as z:
    z.write(sys.argv[2], sys.argv[3])
    z.write(sys.argv[4], "imageversion")' ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_nand.zip $W/${IMAGE_NAME}.nfi ${IMAGE_NAME}.nfi $W/imageversion \
		|| bbfatal "${MACHINE} nand-mica: arhiva nu s-a facut"
	grep -v '^#' ${HDS_DM500HD_MODEL} > $W/model
	$P $S seal ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_nand.zip ${IMGDEPLOYDIR}/${IMAGE_NAME}.rootfs.jffs2 $W/boot-size.json $W/model ${DISTRO_VERSION} \
		> ${DEPLOY_DIR_IMAGE}/${IMAGE_NAME}_nand.zip.hds-flash-size.json \
		|| bbfatal "${MACHINE} nand-mica: arhiva NFI sau marimea ei nu trece verificarea"
	rm -f $W/${IMAGE_NAME}.nfi $W/boot.jffs2
}
