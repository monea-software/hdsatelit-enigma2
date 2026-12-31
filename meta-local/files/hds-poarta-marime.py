# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Poarta de marime a radacinii (IMG0212A, 02.12.2026), chemata de recipes-local/images/hdsatelit-image.bb la sfarsitul
lui do_rootfs, deci inainte de do_image_*: constructia se opreste cu un mesaj clar cand radacina nu mai incape in memoria
de marime fixa a modelului cu rezerva ceruta, in loc sa afle mkfs.ext4 sau mkfs.ubifs la sfarsit.

Limitele, dupa tipul de imagine al masinii:
- ext4 de marime fixa (clasele HiSilicon ale producatorilor: dd seek=${IMAGE_ROOTFS_SIZE} si mkfs.ext4 -i N -d): locul de
  date al unui ext4 de IMAGE_ROOTFS_SIZE KiB, socotit ca mke2fs 1.47 (tabelele de inoduri, jurnalul, copiile superblocului
  cu blocurile GDT rezervate, hartile, fisierul orfanilor, radacina si lost+found); proba: 768 MiB -i 4096 = 179770 de
  blocuri libere cu mke2fs.conf-ul gazdei (cu orphan_file); cel din OE n-are orphan_file si da 179818, deci formula e
  prudenta cu ~48 de blocuri;
- UBI pe NAND (memoria mica): marimea UBIFS estimata cu zlib pe bucati de 4 KiB (cum comprima UBIFS), inmultita cu
  factorul UBI masurat pe Solo SE 0.8.0 (134,7 MiB estimat, 145,5 MiB root_cfe_auto.bin), fata de limita existenta
  (HDS_NAND_UBI_MAX sau HDS_FLASH_MIC_MAXIM_MIB); opreste peste TOLERANTA_UBI (1%), paza exacta ramane dupa imagine;
- altfel (tar.bz2, zip pe partitii mari): fara limita fixa, numai nota.
Ocuparea radacinii se socoteste in blocuri de 4 KiB, ca in ext4: fiecare fisier rotunjit in sus, dosarele dupa intrarile
lor, legaturile simbolice lungi (>= 60 o) un bloc, legaturile tari o singura data.
"""
import math
import os
import re
import stat
import zlib

BLOC = 4096
TOLERANTA_UBI = 1.01
# licentele si celelalte adaosuri din do_image sunt mai ales text: in UBIFS raman cam o treime (Solo SE: 153,0 MiB estimat
# la sfarsitul lui do_rootfs, 154,4 pe radacina finala, 154 MiB fisierul UBI real)
COMPRIMARE_ADAOS_UBI = 0.35


def ocupare(rad):
    """(blocuri de 4 KiB ocupate, intrari, {pachet: blocuri} din listele opkg)."""
    blocuri = 0
    intrari = 0
    vazute = set()
    pe_fisier = {}
    for r, dosare, fisiere in os.walk(rad):
        intrari += 1
        nume = dosare + fisiere
        octeti_dosar = sum(8 + ((len(n.encode('utf-8', 'surrogateescape')) + 3) & ~3) for n in nume) + 24
        blocuri += max(1, math.ceil(octeti_dosar / (BLOC - 12)))
        for n in fisiere:
            p = os.path.join(r, n)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            intrari += 1
            if stat.S_ISLNK(st.st_mode):
                if len(os.readlink(p)) >= 60:
                    blocuri += 1
            elif stat.S_ISREG(st.st_mode):
                if st.st_nlink > 1:
                    if (st.st_dev, st.st_ino) in vazute:
                        continue
                    vazute.add((st.st_dev, st.st_ino))
                b = (st.st_size + BLOC - 1) // BLOC
                blocuri += b
                pe_fisier['/' + os.path.relpath(p, rad).replace(os.sep, '/')] = b
    pachete = {}
    info = os.path.join(rad, 'var', 'lib', 'opkg', 'info')
    if os.path.isdir(info):
        for n in os.listdir(info):
            if not n.endswith('.list'):
                continue
            s = 0
            with open(os.path.join(info, n), encoding='utf-8', errors='replace') as f:
                for rand in f:
                    s += pe_fisier.get(rand.split('\t', 1)[0].strip(), 0)
            pachete[n[:-5]] = s
    return blocuri, intrari, pachete


def jurnal_implicit(blocuri):
    """ext2fs_default_journal_size din e2fsprogs 1.47 (blocuri de 4 KiB)."""
    for prag, j in ((2048, 0), (32768, 1024), (256 * 1024, 4096), (512 * 1024, 8192), (4096 * 1024, 16384),
                    (8192 * 1024, 32768), (16384 * 1024, 65536), (32768 * 1024, 131072)):
        if blocuri < prag:
            return j
    return 262144


def capacitate_ext4(kib, raport_inod=4096, marime_inod=256):
    """Blocurile de 4 KiB libere dupa mkfs.ext4 pe un fisier de kib KiB (64bit, flex_bg, sparse_super, orphan_file)."""
    blocuri = kib // 4
    pe_grup = 32768
    grupuri = (blocuri + pe_grup - 1) // pe_grup
    inoduri = blocuri * BLOC // raport_inod
    pe_bloc = BLOC // marime_inod
    ipg = (inoduri + grupuri - 1) // grupuri
    ipg = min(((ipg + pe_bloc - 1) // pe_bloc) * pe_bloc, 8 * BLOC)
    tabele = grupuri * ipg // pe_bloc
    gdpb = BLOC // 64
    gdt = (grupuri + gdpb - 1) // gdpb
    grupuri_rezerva = (min(blocuri * 1024, 2 ** 32 - 1) + pe_grup - 1) // pe_grup
    gdt_rezervat = min(max((grupuri_rezerva + gdpb - 1) // gdpb - gdt, 0), BLOC // 4)
    copii = [g for g in range(grupuri) if g in (0, 1) or any(_putere(g, b) for b in (3, 5, 7))]
    orfani = min(max(blocuri // 4096, 0), 512) if blocuri >= 4096 else 0
    ocupat = tabele + jurnal_implicit(blocuri) + 2 * grupuri + len(copii) * (1 + gdt + gdt_rezervat) + orfani + 1 + 4 + 1
    return blocuri - ocupat


def _putere(g, b):
    if g < b:
        return False
    while g % b == 0:
        g //= b
    return g == 1


def ext4_fix(d_getVar):
    """[(tip, kib, raport_inod)] pentru tipurile de imagine care fac ext4 de marime fixa IMAGE_ROOTFS_SIZE."""
    rez = []
    for t in (d_getVar('IMAGE_FSTYPES') or '').split():
        brut = d_getVar('IMAGE_CMD:' + t, False) or ''
        if 'mkfs.ext4' in brut and 'IMAGE_ROOTFS_SIZE' in brut and 'seek=' in brut:
            m = re.search(r'mkfs\.ext4[^\n;]*?\s-i\s+(\d+)', brut)
            rez.append((t, int(d_getVar('IMAGE_ROOTFS_SIZE') or 0), int(m.group(1)) if m else 16384))
    return rez


def ubifs_estimat(rad):
    """Octetii UBIFS cu zlib: fiecare bucata de 4 KiB comprimata separat (necomprimata cand nu castiga), plus antetele."""
    tot = 0
    vazute = set()
    for r, dosare, fisiere in os.walk(rad):
        tot += (len(dosare) + len(fisiere)) * 240
        for n in fisiere:
            p = os.path.join(r, n)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            if st.st_nlink > 1:
                if (st.st_dev, st.st_ino) in vazute:
                    continue
                vazute.add((st.st_dev, st.st_ino))
            with open(p, 'rb') as f:
                while True:
                    b = f.read(BLOC)
                    if not b:
                        break
                    tot += min(len(zlib.compress(b, 6)), len(b)) + 48
    return tot


def verifica(rad, d_getVar, rezerva_procent, factor_ubi, maxim_ubi_mib, flash_mic, adaos_blocuri=0):
    """Intoarce (bun, randuri): randurile spun limita, ocuparea si ce ramane; la rau, si cele mai mari pachete.
    adaos_blocuri: ce adauga constructia dupa poarta (do_image: licentele), socotit in ocupare."""
    randuri = []
    bun = True
    blocuri, intrari, pachete = ocupare(rad)
    blocuri += adaos_blocuri
    mib = blocuri * BLOC / 1048576
    limite = ext4_fix(d_getVar)
    for tip, kib, raport in limite:
        cap = capacitate_ext4(kib, raport)
        prag = int(cap * (100 - rezerva_procent) / 100)
        cap_mib = cap * BLOC / 1048576
        procent = 100.0 * blocuri / cap if cap > 0 else 999
        if blocuri > prag:
            bun = False
            randuri.append('RAU %s: radacina ocupa %.1f MiB (%d intrari) = %.1f%% din %.1f MiB loc de date al ext4-ului de %d KiB '
                           '(-i %d); limita cu %d%% rezerva e %.1f MiB, trece cu %.1f MiB'
                           % (tip, mib, intrari, procent, cap_mib, kib, raport, rezerva_procent, prag * BLOC / 1048576,
                              (blocuri - prag) * BLOC / 1048576))
        else:
            randuri.append('BUN %s: radacina ocupa %.1f MiB (%d intrari) = %.1f%% din %.1f MiB loc de date al ext4-ului de %d KiB '
                           '(-i %d); raman %.1f MiB pana la limita cu %d%% rezerva'
                           % (tip, mib, intrari, procent, cap_mib, kib, raport, (prag - blocuri) * BLOC / 1048576,
                              rezerva_procent))
    if flash_mic and maxim_ubi_mib:
        # prima constructie A5 pe Solo SE: estimat 153,0 + adaosuri, real 154 MiB, deci estimarea e la ~1%; peste
        # TOLERANTA_UBI opreste aici, sub ea decide paza exacta a fisierului UBI de dupa imagine
        est = (ubifs_estimat(rad) * factor_ubi + adaos_blocuri * BLOC * COMPRIMARE_ADAOS_UBI) / 1048576
        if est > maxim_ubi_mib * TOLERANTA_UBI:
            bun = False
            randuri.append('RAU ubi: sistemul estimat %.1f MiB (UBIFS zlib x %.2f) trece clar de limita de %d MiB, '
                           'cu %.1f MiB' % (est, factor_ubi, maxim_ubi_mib, est - maxim_ubi_mib))
        elif est > maxim_ubi_mib:
            randuri.append('ATENTIE ubi: sistemul estimat %.1f MiB (UBIFS zlib x %.2f) e peste limita de %d MiB, dar in '
                           'nesiguranta estimarii; hotaraste paza exacta de dupa imagine' % (est, factor_ubi, maxim_ubi_mib))
        else:
            randuri.append('BUN ubi: sistemul estimat %.1f MiB (UBIFS zlib x %.2f) din %d MiB, raman %.1f MiB'
                           % (est, factor_ubi, maxim_ubi_mib, maxim_ubi_mib - est))
    if not limite and not (flash_mic and maxim_ubi_mib):
        randuri.append('NOTA: tipurile de imagine %s nu au memorie de marime fixa; radacina ocupa %.1f MiB (%d intrari)'
                       % (d_getVar('IMAGE_FSTYPES'), mib, intrari))
    if not bun:
        mari = sorted(pachete.items(), key=lambda x: -x[1])[:12]
        randuri.append('cele mai mari pachete: ' + ', '.join('%s %.1f MiB' % (p, b * BLOC / 1048576) for p, b in mari))
        randuri.append('ce se poate face, fara sa scoatem functii: ce e dezarhivat si se poate comprima (ca semnalele de '
                       'calibrare), ce e dublat, ce nu trebuie in imaginea intreaga pe memoria mica (feedul, la cerere); '
                       'sau marimea ext4-ului in reteta, unde partitia producatorului o primeste (comentariul de la '
                       'IMAGE_ROOTFS_SIZE). Unealta de masurat: lucru-sesiune/paralel-1111b/runda-0013/IMG0212A/'
                       'masoara_pachete_rootfs.py')
    return bun, randuri
