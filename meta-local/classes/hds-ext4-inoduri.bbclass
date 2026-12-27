# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Ext4-ul de recuperare HiSilicon cu un inod la 16 KiB in loc de 4 KiB (IMG0212A, 02.12.2026).
# Clasele producatorilor din OE-Alliance (octagon-emmc_image, uclan-emmc_image, amiko-emmc_image, gigablue-emmc_image) fac
# userdata/linuxrootfs1 cu "mkfs.ext4 -F -i 4096" pe IMAGE_ROOTFS_SIZE fix (768 MiB la noi): 196608 inoduri = 48 MiB de
# tabele, pentru o radacina de ~16800 de intrari. Cu -i 16384, in aceiasi 768 MiB incap 36 MiB de date in plus (702,2 ->
# 738,2 MiB, masurat cu mkfs.ext4 + dumpe2fs), iar marimea arhivei de recuperare ramane cea publicata din 0.7.5. Pe receptor,
# scriptul libreader al producatorului face la fiecare pornire resize2fs pe userdata (7000 MiB, 3580 pe SF8008 MINI), deci
# sistemul de fisiere creste cu tot cu inoduri (~448000 pe 7000 MiB, densitatea implicita a lui mke2fs). Masinile Dinobot,
# AX HD51 si Zgemma raman pe -i 4096 (au loc destul sau partitii fixe in disk.img).
# Se mosteneste inainte de image (ca hds-zgemma-nand): anonimul trebuie sa schimbe IMAGE_CMD inainte ca image.bbclass sa-l
# copieze in do_image_<tip>. Valoarea citita are deja :append-urile (ale masinii si hds_marcaj_model_zip din reteta), deci
# :append-ul se goleste dupa ce e pus in valoare, ca sa nu intre de doua ori.
HDS_EXT4_RAPORT_INOD ?= "16384"
# OGS1712A: qviartemmc2 (Qviart OG 2S 4K, meta-qviart) is the same class body as octagonemmc
HDS_EXT4_TIPURI_RAPORT ?= "octagonemmc uclanemmc amikoemmc gigablueemmc qviartemmc2"

python () {
    raport = (d.getVar('HDS_EXT4_RAPORT_INOD') or '').strip()
    if not raport.isdigit():
        bb.fatal('ext4 de recuperare: HDS_EXT4_RAPORT_INOD trebuie sa fie un numar, nu %r' % raport)
    tipuri = (d.getVar('HDS_EXT4_TIPURI_RAPORT') or '').split()
    for t in (d.getVar('IMAGE_FSTYPES') or '').split():
        if t not in tipuri:
            continue
        var = 'IMAGE_CMD:' + t
        brut = d.getVar(var, False) or ''
        vechi = 'mkfs.ext4 -F -i 4096 '
        if brut.count(vechi) != 1:
            bb.fatal('ext4 de recuperare: %s nu are exact un "%s"; clasa producatorului s-a schimbat' % (var, vechi.strip()))
        for fel in (':append', ':prepend'):
            d.setVarFlag(var, fel, [])
        d.setVar(var, brut.replace(vechi, 'mkfs.ext4 -F -i %s ' % raport))
}
