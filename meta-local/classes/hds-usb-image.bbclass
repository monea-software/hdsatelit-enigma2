# Varianta intreaga pentru stick (HDS_VARIANTA = usb), fara reducerea hdsflashmic.
# Tar-ul standard aduce singur dependinta bzip2-native. Ambalarea foloseste
# zipfile din Python-ul de constructie, fara zip-native.
#
# Vu+ Solo SE (chkroot), forma arhivei (08.11.2026): un singur dosar-frunza smallbox/vusolose/ cu
# kernel_cfe_auto.bin (nucleul acestei constructii, gzip ca la NAND) si
# rootfs.tar.bz2, iar imageversion in radacina zipului. Managerul de imagini
# recunoaste o arhiva numai cu cel putin doua fisiere cunoscute in acelasi
# dosar-frunza (imageversion nu se numara), altfel nici nu o listeaza. Fara
# rootfs.ubi langa tar (managerul ar sterge tar-ul). In modul chkroot se scrie
# numai sistemul: nucleul sta in arhiva doar ca ea sa fie recunoscuta.
#
# USB1 (27.11.2026; Eduard 17:37 si 17:41): ZGEMMA H8.2H Plus (h8) si H8.2H SE (h8se). Nucleul din mtd8 (al OE-Alliance,
# linux-airdigital 4.4.176 / 4.4.35) are un initramfs care, la fiecare pornire, cauta un stick cu partitia 1 FAT si
# partitia 2 ext4 cu eticheta "rootfs", citeste STARTUP de pe partitia 1 (root=, rootsubdir=, rootfstype=) si porneste
# radacina din <partitia 2>/<rootsubdir>; fara stick, fara STARTUP sau cu un subdosar fara sistem porneste memoria
# interna. Nimic nu se scrie pe partitiile de pornire: nucleul ramane cel din mtd8, iar initramfs-ul copiaza in imaginea
# de pe stick modulele lui la prima pornire (/etc/.guest). Arhiva: dosarul <masina>/ cu rootfs.tar.bz2, uImage (nucleul
# acestei constructii, numai pentru recunoastere, NU se scrie), STARTUP_1 si STARTUP_FLASH (sabloanele), imageversion in
# radacina zipului. Pe stick: tools/zgemma-h8-stick/pregateste-stick-h8.sh din depozitul uneltelor (runda-0013/USB1).
HDS_USB_MASINI = "vusolose h8 h8se"
# DHD0412A (04.12.2026): Dreambox DM500HD, sistemul intreg pe discul eSATA, pornit de pornirea mica a noastra din NAND
# (HDS_MASINI_STICK_PROPRIU din conf/distro/hdsatelit.conf). Arhiva: hdsatelit-<masina>/{rootfs.tar.bz2, imageversion}
# (_stick.zip), forma pe care o cauta recipes-local/hdsatelit-pornire-stick/files/hds-pornire-stick pe orice volum sd*.
HDS_USB_MASINI:append:dm500hd = " dm500hd"
# DSE0512A (05.12.2026): Dreambox DM800SE V1, la fel (hdsatelit-dm800se/ pe stick sau disc, pornirea mica V21B in NAND);
# pe masina (RZC0512A), ca lista sa ramana aceeasi pe celelalte masini
HDS_USB_MASINI:append:dm800se = " dm800se"
HDS_USB_MASINI:append:vusolo = " vusolo"
IMAGE_FSTYPES:hdsusb = "tar.bz2"
IMAGE_ROOTFS_MAXSIZE:hdsusb = ""
IMAGE_POSTPROCESS_COMMAND:append:hdsusb = " hds_usb_transport "
ROOTFS_POSTPROCESS_COMMAND:append:hdsusb = " hds_usb_marcaj_rootfs "
# VSU1312A (13.12.2026): portile smoke si vendor leaga raportul de DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP. Pe vusolose, h8 si h8se
# arhiva variantei usb e ${IMAGE_NAME}_multiboot.zip (hds_usb_transport, mai jos), nu _usb.zip-ul NAND din hdsatelit-image.bb
# (HDS_MARCAJ_ZIP:vusolose), si nici _mmc.zip-ul implicit; ca HDS_MARCAJ_ZIP:vusolo:hdsusb din recipes-vusolo.
HDS_MARCAJ_ZIP:vusolose:hdsusb = "${IMAGE_NAME}_multiboot.zip"
HDS_MARCAJ_ZIP:h8:hdsusb = "${IMAGE_NAME}_multiboot.zip"
HDS_MARCAJ_ZIP:h8se:hdsusb = "${IMAGE_NAME}_multiboot.zip"

python () {
    varianta = d.getVar('HDS_VARIANTA') or 'nand'
    # DHB0412A: nand-mica = DM500HD varianta B (tot sistemul in NAND, classes/hds-nand-mica.bbclass)
    if varianta not in ('nand', 'usb', 'nand-mica'):
        bb.fatal('HDS_VARIANTA poate fi numai nand, usb sau nand-mica')
    if varianta == 'nand-mica' and d.getVar('MACHINE') not in (d.getVar('HDS_MASINI_NAND_MICA') or '').split():
        bb.fatal('HDS_VARIANTA=nand-mica este pregatita numai pentru %s' % d.getVar('HDS_MASINI_NAND_MICA'))
    if varianta == 'usb' and d.getVar('MACHINE') not in (d.getVar('HDS_USB_MASINI') or '').split():
        bb.fatal('HDS_VARIANTA=usb este pregatita numai pentru %s' % d.getVar('HDS_USB_MASINI'))
    if varianta == 'usb':
        # nucleul (vmlinux-<masina>.bin, uImage) trebuie sa fie in DEPLOY_DIR_IMAGE inainte de ambalare
        d.appendVarFlag('do_image_complete', 'depends', ' virtual/kernel:do_deploy')
}

hds_usb_marcaj_rootfs() {
	f="${IMAGE_ROOTFS}${sysconfdir}/hdsatelit-model"
	[ -s "$f" ] || bbfatal "USB: lipseste marcajul modelului"
	printf '%s\n' 'varianta=usb' >> "$f"
	case "${MACHINE}" in
	# VSO0512A: pe Vu+ Solo radacina e radacina.ext4 de pe stick, montata prin loop de hds-pornire-stick; nucleul vusolo
	# (linux-vuplus 3.9.6) are acelasi pkg_postinst care sterge si rescrie mtd1 (nucleul din NAND)
	h8|h8se|vusolo)
		# radacina o monteaza initramfs-ul nucleului (ext4 de pe stick): fstab nu mai spune ubifs
		sed -i 's#^rootfs\([[:space:]]\+\)/\([[:space:]]\+\)ubifs\([[:space:]]\+\)[^[:space:]]\+#rootfs\1/\2auto\3defaults,noatime#' "${IMAGE_ROOTFS}${sysconfdir}/fstab"
		grep -Eq '^rootfs[[:space:]]+/[[:space:]]+auto[[:space:]]' "${IMAGE_ROOTFS}${sysconfdir}/fstab" || bbfatal "USB H8: randul radacinii din fstab nu s-a schimbat"
		# pachetul nucleului are pkg_postinst care sterge si rescrie mtd8; de pe stick o actualizare opkg l-ar scrie in memoria
		# interna. Il tinem pe loc (hold): nucleul se schimba numai din imaginea din memoria interna.
		st="${IMAGE_ROOTFS}/var/lib/opkg/status"
		[ -s "$st" ] || bbfatal "USB H8: lipseste starea opkg"
		awk 'BEGIN{p=""} /^Package:/{p=$2} /^Status:/{ if (p ~ /^kernel-image/) sub(/^Status: install ok /, "Status: install hold ") } {print}' "$st" > "$st.hds" && mv "$st.hds" "$st"
		! grep -A3 -E '^Package: kernel-image' "$st" | grep -q '^Status: install ok ' || bbfatal "USB H8: pachetul nucleului nu e tinut pe loc"
		;;
	esac
}

# V21B (14.11.2026) / DHD0412A (04.12.2026): masinile cu pornirea mica a NOASTRA in memoria interna (HDS_MASINI_STICK_PROPRIU):
# arhiva _stick.zip cu hdsatelit-<masina>/{rootfs.tar.bz2, imageversion}; files/hds-pornire-stick face din ea radacina.ext4
# si swap.img la prima pornire. .nfi-ul pornirii mici se adauga la publicare (oe-build/uneste_arhiva_dreambox.py).
def hds_usb_stick_propriu(d, deploy, nume, masina):
    import os
    import shutil
    import zipfile
    tar = os.path.join(deploy, nume + '.tar.bz2')
    if not os.path.isfile(tar):
        # Dreambox 3.2 (dm500hd, dm800se): dreambox-tar.inc a mutat arhiva in ${IMAGE_NAME}_flash.zip (<masina>/rootfs.tar.bz2)
        flash = os.path.join(d.getVar('DEPLOY_DIR_IMAGE'), nume + '_flash.zip')
        if not os.path.isfile(flash):
            bb.fatal('USB: lipseste %s.tar.bz2 si %s_flash.zip' % (nume, nume))
        # MOD0512A (05.12.2026): dosarul din _flash.zip e IMAGEDIR, iar hdsatelit-image.bb il pune pe e2/update pentru toate
        # modelele (dreambox-tar.inc avea ${MACHINE}); prima constructie dm800se-disc a cazut aici cu KeyError pe dm800se/
        with zipfile.ZipFile(flash) as z:
            membre = [n for n in ((d.getVar('IMAGEDIR') or masina).strip('/') + '/rootfs.tar.bz2', masina + '/rootfs.tar.bz2')
                      if n in z.namelist()]
            if not membre:
                bb.fatal('USB: %s_flash.zip nu are rootfs.tar.bz2 in %s/ (are: %s)' % (nume, d.getVar('IMAGEDIR'), ', '.join(z.namelist())))
            with z.open(membre[0]) as sursa, open(tar + '.partial', 'wb') as tinta:
                shutil.copyfileobj(sursa, tinta)
        os.replace(tar + '.partial', tar)
    versiune = '%s-%s.%s\n' % (d.getVar('DISTRO_NAME'), d.getVar('DISTRO_VERSION'), d.getVar('DATE'))
    dosar = 'hdsatelit-%s' % masina
    # Direct in DEPLOY_DIR_IMAGE (ca _flash.zip din dreambox-tar.inc): portile smoke si vendor (postfunctii ale lui
    # do_image_complete) ruleaza INAINTEA copierii sstate din IMGDEPLOYDIR (sstate.bbclass pune sstate_task_postfunc dupa
    # celelalte postfunctii), deci acolo cauta ele DEPLOY_DIR_IMAGE/HDS_MARCAJ_ZIP.
    os.makedirs(d.getVar('DEPLOY_DIR_IMAGE'), exist_ok=True)
    iesire = os.path.join(d.getVar('DEPLOY_DIR_IMAGE'), nume + '_stick.zip')
    temporar = iesire + '.partial'
    try:
        with zipfile.ZipFile(temporar, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as arhiva:
            arhiva.writestr(dosar + '/imageversion', versiune)
            arhiva.write(tar, dosar + '/rootfs.tar.bz2')
        os.replace(temporar, iesire)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)

python hds_usb_transport() {
    import gzip
    import os
    import zipfile

    masina = d.getVar('MACHINE')
    mb = d.getVar('MACHINEBUILD')
    perechi = {'vusolose': 'vusolose', 'h8': 'zgemmah82hplus', 'h8se': 'zgemmah8se', 'dm500hd': 'dm500hd', 'dm800': 'dm800', 'dm800se': 'dm800se', 'vusolo': 'vusolo'}
    if d.getVar('HDS_VARIANTA') != 'usb' or perechi.get(masina) != mb:
        bb.fatal('Transportul USB este pregatit numai pentru vusolose, zgemmah82hplus (h8), zgemmah8se (h8se), dm500hd, dm800, dm800se si vusolo')
    deploy = d.getVar('IMGDEPLOYDIR')
    nume = d.getVar('IMAGE_NAME')
    asteptat = '%s-%s-%s-%s' % (d.getVar('DISTRO_NAME'), d.getVar('DISTRO_VERSION'), mb, d.getVar('DATE'))
    if nume != asteptat:
        bb.fatal('USB: numele imaginii nu respecta distro-versiune-model-data')
    if masina in (d.getVar('HDS_MASINI_STICK_PROPRIU') or '').split():
        hds_usb_stick_propriu(d, deploy, nume, masina)
        return
    # OE 6.0 foloseste IMAGE_NAME.tar.bz2. Acceptam si sufixul .rootfs
    # al altor versiuni OE, dar nu alegem in tacere intre doua arhive.
    candidati = [os.path.join(deploy, nume + sufix)
                 for sufix in ('.tar.bz2', '.rootfs.tar.bz2')]
    candidati = [cale for cale in candidati if os.path.isfile(cale)]
    if len(candidati) != 1:
        bb.fatal('USB: trebuie exact un tar.bz2 al imaginii curente')
    # Metadatele transportului sunt distincte de /etc/image-version.
    # Formatul propriu comun cu verificatorul de publicare HD Satelit.
    versiune = '%s-%s.%s\n' % (d.getVar('DISTRO_NAME'),
                               d.getVar('DISTRO_VERSION'), d.getVar('DATE'))
    # VSU1312A (13.12.2026): direct in DEPLOY_DIR_IMAGE, ca _stick.zip din hds_usb_stick_propriu: portile smoke si vendor
    # (postfunctii ale lui do_image_complete) ruleaza inaintea copierii sstate din IMGDEPLOYDIR si cauta acolo
    # HDS_MARCAJ_ZIP (mai sus, :<masina>:hdsusb). In IMGDEPLOYDIR poarta nu o vedea (vusolose-usb 0.8.1, 13.12 03:05).
    os.makedirs(d.getVar('DEPLOY_DIR_IMAGE'), exist_ok=True)
    iesire = os.path.join(d.getVar('DEPLOY_DIR_IMAGE'), nume + '_multiboot.zip')
    temporar = iesire + '.partial'
    if masina == 'vusolose':
        # Nucleul din aceeasi constructie, comprimat ca kernel_cfe_auto.bin din arhiva NAND.
        vmlinux = os.path.join(d.getVar('DEPLOY_DIR_IMAGE'), 'vmlinux-%s.bin' % masina)
        if not os.path.isfile(vmlinux):
            bb.fatal('USB: lipseste nucleul %s' % vmlinux)
        with open(vmlinux, 'rb') as f:
            nucleu = gzip.compress(f.read(), compresslevel=9, mtime=0)
        fisiere = [('smallbox/vusolose/kernel_cfe_auto.bin', nucleu)]
        tar = 'smallbox/vusolose/rootfs.tar.bz2'
    else:
        uimage = os.path.join(d.getVar('DEPLOY_DIR_IMAGE'), 'uImage')
        if not os.path.isfile(uimage):
            bb.fatal('USB: lipseste nucleul %s' % uimage)
        with open(uimage, 'rb') as f:
            nucleu = f.read()
        if nucleu[:4] != b'\x27\x05\x19\x56' or len(nucleu) > 12582912:
            bb.fatal('USB H8: uImage fara antet sau peste 12 MiB')
        mtd = d.getVar('MTD_KERNEL') or 'mtd8'
        fisiere = [
            ('%s/uImage' % masina, nucleu),
            # sabloanele OE-Alliance (MultiBootManager, UBISlotManager); pe receptor pregateste-stick-h8.sh pune
            # root=UUID=<uuid-ul partitiei 2>; LABEL=rootfs merge si el (busybox-ul initramfs-ului, probat pe .129)
            ('%s/STARTUP_1' % masina, 'kernel=/dev/%s root=LABEL=rootfs rootsubdir=linuxrootfs1 rootfstype=ext4\n' % mtd),
            ('%s/STARTUP_FLASH' % masina, 'kernel=/dev/%s ubi.mtd=rootfs root=ubi0:rootfs flash=1 rootfstype=ubifs\n' % mtd),
        ]
        tar = '%s/rootfs.tar.bz2' % masina
    try:
        with zipfile.ZipFile(temporar, 'w', compression=zipfile.ZIP_STORED) as arhiva:
            arhiva.writestr('imageversion', versiune)
            for cale, date in fisiere:
                arhiva.writestr(cale, date)
            arhiva.write(candidati[0], tar)
        os.replace(temporar, iesire)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)
}
