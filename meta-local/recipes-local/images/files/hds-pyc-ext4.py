# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""MOD2212A (22.12.2026): no Python module of the image is compiled again at the first start, checked on the FINISHED archives.

hds-pyc-imagine.py --verifica looks at the root folder, before the partition is made. mke2fs (e2fsprogs 1.47.1 and newer) then writes SOURCE_DATE_EPOCH on
every file newer than it (found by RBX2212A on the HK1 RBOX R1 card): the header of each .pyc says 2018-03-09, its .py in the ext4 says 2011, so all the
~1500 modules were compiled from source at the first start of an image written as a partition (card images, disk.img of the recovery archives). Here the
Python folders come out of the ext4 with their dates (debugfs, nothing is mounted) and go through the same check.

  python3 hds-pyc-ext4.py FILE [FILE ...]
FILE = an archive (.zip: its raw disk members), a disk (MBR or GPT), an ext4, or one of the last two as .xz. Files without ext4 (tar, UBI, JFFS2) are passed over.
Exit 1 = modules that the receiver would compile; 0 = good, or no ext4 with the interface in it (said in the output).
"""
import importlib.util
import lzma
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

AICI = os.path.dirname(os.path.abspath(__file__))
MIC = 64 << 20   # no system fits in less: the logo, tree and boot option files of the archives


def are_ext4(cap):
    return len(cap) > 1082 and cap[1080:1082] == b'\x53\xef'


def e_disc(cap):
    return are_ext4(cap) or cap[512:520] == b'EFI PART' or (cap[510:512] == b'\x55\xaa' and any(cap[446 + 16 * i + 4] for i in range(4)))


def partitii(f):
    """the byte offsets of the ext4 file systems: the file itself, the GPT partitions, or the four primary ones of the MBR"""
    f.seek(0)
    cap = f.read(4096)
    locuri = []
    if are_ext4(cap):
        return [0]
    if cap[512:520] == b'EFI PART':
        lba, n, marime = struct.unpack('<QII', cap[584:600])
        for i in range(min(n, 256)):
            f.seek(lba * 512 + i * marime)
            e = f.read(marime)
            if len(e) == marime and e[:16] != bytes(16):
                locuri.append(struct.unpack('<Q', e[32:40])[0] * 512)
    else:
        for i in range(4):
            x = cap[446 + 16 * i:462 + 16 * i]
            if x[4]:
                locuri.append(struct.unpack('<I', x[8:12])[0] * 512)
    bune = []
    for p in locuri:
        f.seek(p)
        if are_ext4(f.read(2048)):
            bune.append(p)
    return bune


def debugfs(imagine, inceput, comanda):
    # rdump keeps the dates of the files; an ordinary user cannot set the owners, and debugfs says so for every file
    r = subprocess.run(['debugfs', '-R', comanda, imagine + ('?offset=%d' % inceput if inceput else '')], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                       universal_newlines=True, errors='replace')
    return r.stdout


def nume(imagine, inceput, dosar):
    return [x.split('/')[5] for x in debugfs(imagine, inceput, 'ls -p ' + dosar).splitlines() if x.count('/') >= 6]


def verifica_disc(m, imagine, eticheta, lucru):
    """-> (systems found, modules that would be compiled)"""
    gasite = rele = 0
    with open(imagine, 'rb') as f:
        locuri = partitii(f)
    for p in locuri:
        # the multiboot receivers keep the systems in linuxrootfs1..4 of one partition
        for rad in [''] + sorted('/' + n for n in nume(imagine, p, '/') if re.fullmatch(r'linuxrootfs\d', n)):
            lib = nume(imagine, p, rad + '/usr/lib')
            if 'enigma2' not in lib:
                continue
            d = tempfile.mkdtemp(prefix='sistem.', dir=lucru)
            t = os.path.join(d, 'usr', 'lib')
            os.makedirs(os.path.join(t, 'enigma2'))
            debugfs(imagine, p, 'rdump %s/usr/lib/enigma2/python %s' % (rad, os.path.join(t, 'enigma2')))
            for n in lib:
                if re.fullmatch(r'python3\.\d+', n):
                    debugfs(imagine, p, 'rdump %s/usr/lib/%s %s' % (rad, n, t))
            total = sum(1 for _ in m.surse(d))
            if total < 500:
                raise SystemExit('hds-pyc-ext4: only %d Python sources came out of %s' % (total, eticheta))
            r = m.verifica(d)
            print('[hds-pyc-ext4] %s, partition at %d%s: %d sources, %d would be compiled at the first start' % (eticheta, p, rad and ' ' + rad, total, len(r)))
            shutil.rmtree(d, ignore_errors=True)
            gasite, rele = gasite + 1, rele + len(r)
    return gasite, rele


def copiaza(sursa, tinta):
    """to a sparse file, only if it starts as a disk or an ext4"""
    cap = sursa.read(1 << 20)
    if not e_disc(cap):
        return False
    with open(tinta, 'wb') as g:
        while cap:
            g.write(cap) if cap.strip(b'\0') else g.seek(len(cap), 1)
            cap = sursa.read(1 << 20)
        g.truncate(g.tell())
    return True


def main():
    spec = importlib.util.spec_from_file_location('hds_pyc_imagine', os.path.join(AICI, 'hds-pyc-imagine.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    gasite = rele = 0
    lucru = tempfile.mkdtemp(prefix='hds-pyc-ext4.', dir=os.environ.get('T') or None)
    try:
        disc = os.path.join(lucru, 'disc')
        for cale in sys.argv[1:]:
            baza, bucati = os.path.basename(cale), []
            if zipfile.is_zipfile(cale):
                with zipfile.ZipFile(cale) as z:
                    for i in z.infolist():
                        if i.file_size >= MIC:
                            with z.open(i) as f:
                                if copiaza(f, disc):
                                    bucati.append(verifica_disc(m, disc, '%s: %s' % (baza, i.filename), lucru))
            elif cale.endswith('.xz'):
                with lzma.open(cale) as f:
                    if copiaza(f, disc):
                        bucati.append(verifica_disc(m, disc, baza, lucru))
            else:
                with open(cale, 'rb') as f:
                    bun = e_disc(f.read(4096))
                if bun:
                    bucati.append(verifica_disc(m, cale, baza, lucru))
            gasite, rele = gasite + sum(x[0] for x in bucati), rele + sum(x[1] for x in bucati)
    finally:
        shutil.rmtree(lucru, ignore_errors=True)
    print('[hds-pyc-ext4] %d files, %d systems in ext4, %d modules that would be compiled' % (len(sys.argv) - 1, gasite, rele))
    return 1 if rele else 0


if __name__ == '__main__':
    sys.exit(main())
