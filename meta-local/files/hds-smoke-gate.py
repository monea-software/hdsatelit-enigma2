# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Blocking PC/QEMU smoke bound to the exact rootfs and image archive."""
import argparse
import dis
import hashlib
import importlib.util
import io
import json
import gzip
import lzma
import marshal
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import tempfile
import types
import zipfile


# Inventarul propriu din Makefile.am si impartirea enigma2-hdsatelit.bb.
# Cele doua extensii separate sunt optionale; celelalte apartin imaginii.
OWN_PLUGINS = {
    'Extensions/HdsFisiere': 'enigma2-plugin-extensions-hdsfisiere',
    'Extensions/HdsCutListEditor': 'enigma2-plugin-extensions-hdscutlisteditor',
    'Extensions/HdsImportSetari': 'enigma2-hdsatelit',
    'Extensions/HdsLcdTv': 'enigma2-hdsatelit',
    'Extensions/HdsNavigator': 'enigma2-hdsatelit',
    'Extensions/HdsWebControl': 'enigma2-hdsatelit',
    'SystemPlugins/HdsDvbI': 'enigma2-hdsatelit',
}
PLUGIN_BASE = 'usr/lib/enigma2/python/Plugins/'
SOURCE_MARK = 'usr/share/hdsatelit/enigma-source'
PACKAGE_STATUS = 'var/lib/opkg/status'
MAX_ENTRY = 4 * 1024 * 1024
# SMK1212B (12.12.2026): varianta nand-mica a placilor Dreambox V1 (clasa hds-nand-mica) livreaza un .nfi cu radacina JFFS2 care
# are hds/sistem.sqsh, iar sursa .py a fiecarui modul e inlocuita cu acest cap (programul sta in .pyc-ul de alaturi).
# Identic cu CAP_PY din files/hds-nand-mica.py (probat in teste/test_smk1212b_smoke_nfi.py).
NAND_CAP_HEAD = (b'# HD Satelit, varianta pentru memoria interna: programul acestui fisier e in fisierul\n'
                 b'# compilat de alaturi (acelasi nume, .pyc); fisierul ramane ca sa mearga si pornirea si incarcarea lui dupa cale.\n'
                 b'import marshal as _hds_m\n'
                 b'with open(__file__ + "c", "rb") as _hds_f:\n'
                 b'\t_hds_c = _hds_m.loads(_hds_f.read()[16:])\n'
                 b'del _hds_m, _hds_f\n'
                 b'exec(_hds_c, globals())\n'
                 b'del _hds_c\n')
NFI_SECTOR, NFI_DATA, NFI_MAX = 528, 512, 64 * 1024 * 1024 * 528 // 512 + 4096
# SER1212A (12.12.2026): geometria NFI vine din octetul 31 al antetului. 0 = placile V1 cu NAND de 64 MB (DM800SE/DM500HD
# nand-mica): sectoare 512+16, radacina JFFS2 cu hds/sistem.sqsh. 1 = DM800SE V2 (files/hds-dm800sev2-nfi.py, livrarea _web.zip):
# pagini 2048+64, radacina UBI, NAND de 1 GiB. Alt octet sau alta forma a radacinii decat a geometriei ei = refuz.
NFI_GEOMETRII = {0: (NFI_SECTOR, NFI_DATA, NFI_MAX, 'jffs2'),
                 1: (2112, 2048, 1024 * 1024 * 1024 * 2112 // 2048 + 4096, 'ubi')}
# Timpul maxim al extractoarelor (ubireader pe radacina UBI de 307 MB a DM520: 20 s in containerul oe-build, SER1212A).
EXTRACTOR_TIMEOUT = 180


def entry_name(name, directory):
    prefix = PLUGIN_BASE + directory + '/'
    return (name in (prefix + 'plugin.py', prefix + 'plugin.pyc')
            or (name.startswith(prefix + '__pycache__/plugin.') and name.endswith('.pyc')
                and '/' not in name[len(prefix + '__pycache__/'):]))


def useful_entry(data, name):
    """Compilare/dezasamblare statica, fara importarea sau executarea pluginului."""
    try:
        if name.endswith('.py'):
            code = compile(data, name, 'exec', dont_inherit=True, optimize=1)
        else:
            if (len(data) < 16 or data[:4] != importlib.util.MAGIC_NUMBER
                    or int.from_bytes(data[4:8], 'little') not in (0, 1, 3)):
                raise ValueError('antet pyc neutilizabil de verificator')
            stream = io.BytesIO(data[16:])
            code = marshal.load(stream)
            if stream.read(1):
                raise ValueError('date dupa corpul pyc')
        if not isinstance(code, types.CodeType):
            raise ValueError('lipseste corpul modulului')
        instructions = list(dis.get_instructions(code))
        bindings = [index for index, item in enumerate(instructions)
                    if item.argval == 'Plugins' and item.opname in
                    ('STORE_NAME', 'STORE_GLOBAL', 'DELETE_NAME', 'DELETE_GLOBAL')]
        last = bindings[-1] if bindings else 0
        if (last < 2 or instructions[last].opname.startswith('DELETE')
                or instructions[last - 1].opname != 'MAKE_FUNCTION'
                or not isinstance(instructions[last - 2].argval, types.CodeType)):
            raise ValueError('lipseste intrarea Plugins')
        function = instructions[last - 2].argval
        # return [] este legitim: unele module se deschid prin meniul imaginii.
        ignored = {'RESUME', 'CACHE', 'NOP', 'EXTENDED_ARG', 'RETURN_VALUE', 'COPY_FREE_VARS'}
        if not any(item.opname not in ignored and not
                   (item.opname in ('LOAD_CONST', 'RETURN_CONST') and item.argval is None)
                   for item in dis.get_instructions(function)):
            raise ValueError('intrarea Plugins nu are corp util')
    except (SyntaxError, ValueError, TypeError, EOFError) as error:
        raise ValueError('intrare proprie neutilizabila: %s (%s)' % (name, error)) from error
    return code


def code_signature(code):
    # Calea de instalare si numerele de linie nu schimba corpul executabil.
    return (code.co_code, code.co_names, code.co_varnames, code.co_freevars, code.co_cellvars,
            code.co_argcount, code.co_posonlyargcount, code.co_kwonlyargcount, code.co_flags,
            tuple(code_signature(item) if isinstance(item, types.CodeType) else item for item in code.co_consts))


def validate_entries(entries, source_name, expected=None, pyc_python=None):
    if expected is not None and source_name in entries and entries[source_name] != expected:
        raise ValueError('sursa proprie difera de comiterea exacta: ' + source_name)
    if any(name.endswith('.pyc') and data[:4] != importlib.util.MAGIC_NUMBER for name, data in entries.items()):
        if not pyc_python:
            raise ValueError('compilatele cer Python nativ al imaginii: ' + source_name)
        request = dict(entries={name: data.hex() for name, data in entries.items()}, source_name=source_name,
                       expected=None if expected is None else expected.hex())
        checked = subprocess.run([str(pyc_python), '-I', str(Path(__file__).resolve()), '--check-entry'],
                                 input=json.dumps(request).encode(), stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, timeout=30)
        if checked.returncode != 0 or checked.stdout.strip() != b'HDS-PLUGIN BUN':
            raise ValueError('verificarea nativa a compilatelor a esuat: ' + source_name)
        return
    codes = [useful_entry(data, name) for name, data in entries.items()]
    reference = (useful_entry(expected, source_name) if expected is not None else
                 useful_entry(entries[source_name], source_name) if source_name in entries else codes[0])
    if any(code_signature(code) != code_signature(reference) for code in codes):
        raise ValueError('corpul compilat difera de sursa proprie: ' + source_name)


def root_entries(root):
    rows = {}
    for name in (SOURCE_MARK, PACKAGE_STATUS):
        path = root / name
        if path.is_file():
            if not path.resolve().is_relative_to(root):
                raise ValueError('metadatele ies din rootfs: ' + name)
            rows[name] = path.read_bytes()
    for directory in OWN_PLUGINS:
        folder = root / PLUGIN_BASE / directory
        paths = [folder / 'plugin.py', folder / 'plugin.pyc']
        paths.extend(sorted((folder / '__pycache__').glob('plugin.*.pyc')))
        for path in paths:
            if path.exists() or path.is_symlink():
                if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                    raise ValueError('intrare proprie nu este fisier in rootfs: ' + str(path))
                if path.stat().st_size > MAX_ENTRY:
                    raise ValueError('intrare proprie prea mare: ' + str(path))
                rows[path.relative_to(root).as_posix()] = path.read_bytes()
    return rows


def jffs2_diagnostics_fatal(completed):
    """Aceeasi regula ca la rootfs.jffs2: erorile jefferson, chiar cu iesire zero, opresc poarta."""
    diagnostics = completed.stdout + completed.stderr
    diagnostics = re.sub(rb'^writing S_IS[A-Z]+ .*$', b'', diagnostics, flags=re.M)
    return bool(re.search(rb'\b(?:error|warn|failed|corrupt)\b|crc.*(?:mismatch|does not match)', diagnostics, re.I))


def nfi_root_partition(archive, info, target):
    """Scrie in `target` partitia a treia (radacina) a unui .nfi (antet NFI2 + masina + octetul geometriei, lungime BE32, tabel
    cu trei capete, apoi trei partitii de sectoare/pagini cu OOB, ca in hds-dm500hd-size.py si hds-dm800sev2-nfi.py) si intoarce
    felul radacinii cerut de geometrie ('jffs2' sau 'ubi'); orice abatere de la forma opreste poarta."""
    import struct
    if not 32 < info.file_size <= max(item[2] for item in NFI_GEOMETRII.values()):
        raise ValueError('NFI cu marime imposibila')
    with archive.open(info) as stream:
        def read_exact(count):
            data = stream.read(count)
            if len(data) != count:
                raise ValueError('NFI trunchiat')
            return data
        header = read_exact(32)
        name = header[4:31].rstrip(b'\x00')
        if (header[:4] != b'NFI2' or not re.fullmatch(rb'[a-z0-9]{3,24}', name) or header[4:31] != name.ljust(27, b'\x00')
                or header[31] not in NFI_GEOMETRII):
            raise ValueError('antetul NFI nu este NFI2 cu numele unei masini si o geometrie cunoscuta')
        sector, data_size, maximum, root_kind = NFI_GEOMETRII[header[31]]
        if info.file_size > maximum:
            raise ValueError('NFI cu marime imposibila')
        total, table = struct.unpack('>2I', read_exact(8))
        ends = struct.unpack('>3I', read_exact(12))
        if total != info.file_size - 36 or table != 12 or not 0 < ends[0] < ends[1] < ends[2]:
            raise ValueError('lungimea globala sau tabela NFI este gresita')
        with open(target, 'wb') as out:
            for index in range(3):
                length = struct.unpack('>I', read_exact(4))[0]
                if not length or length % sector:
                    raise ValueError('lungime NFI gresita pentru partitia %d' % index)
                remaining = length
                while remaining:
                    raw = read_exact(min(remaining, sector * 2048))
                    remaining -= len(raw)
                    if index == 2:
                        out.write(b''.join(raw[i:i + data_size] for i in range(0, len(raw), sector)))
        if stream.read(1):
            raise ValueError('date suplimentare dupa partitiile NFI')
    return root_kind


def run_extractor(command):
    """DNS1312A (13.12.2026): extractorii (jefferson, ubireader, unsquashfs) pornesc in afara lui pseudo. hds_smoke_final ruleaza in
    do_image_complete, care e `fakeroot`; pseudo urmareste numai PSEUDO_INCLUDE_PATHS (/proc si dosarele imaginii din WORKDIR),
    nu /tmp, dar raspunde geteuid() == 0. unsquashfs se credea root si facea chown real pe /tmp/hds-smoke-nfi-*/system ->
    EPERM -> cod 2 (v081-dm800se-nand-r3, 11:17). Cu PSEUDO_UNLOAD=1 (ca rootfs-postcommands `PSEUDO_UNLOAD=1 id -u` si
    emulatorul de mai jos) ruleaza ca utilizatorul real, ca pe PC; orice alta eroare de scriere ramane cadere, cu stderr-ul ei."""
    try:
        return subprocess.run(command, env=dict(os.environ, PSEUDO_UNLOAD='1'), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=EXTRACTOR_TIMEOUT, check=True)
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or b'').decode('utf-8', 'replace').strip().splitlines()
        raise ValueError('%s a iesit cu codul %d (%d randuri de eroare): %s' % (
            Path(str(command[0])).name, error.returncode, len(detail), ' | '.join(detail[:3])[:600])) from None


def nand_root_entries(image, is_ubi, base, ubi_reader='ubireader_extract_files', jffs2_reader='jefferson'):
    """Radacina NAND (UBI sau JFFS2) despachetata in `base`/extras; exact o radacina cu marcajul sursei -> intrarile proprii."""
    output = base / 'extras'
    command = ([str(ubi_reader), '-o', str(output), str(image)] if is_ubi else
               [str(jffs2_reader), str(image), '-d', str(output)])
    completed = run_extractor(command)
    # Erorile extractorului pot fi tiparite si cu iesire zero.
    diagnostics = completed.stdout + completed.stderr
    if is_ubi:
        # Tipurile speciale nu sunt intrari Python. Fara root pot
        # lipsi numai aceste noduri, niciodata surse/directoare.
        diagnostics = re.sub(rb'^.*\bWarn:\s+(?:DEV|FIFO|SOCK) Fail:.*$', b'', diagnostics, flags=re.M)
    if not is_ubi:
        # jefferson tipareste cate o linie „writing S_ISREG cale” pe intrare; numele fisierelor (pam_warn.so,
        # error.pyc) nu sunt erori. Restul iesirii (avertizari, erori de CRC) ramane verificat.
        diagnostics = re.sub(rb'^writing S_IS[A-Z]+ .*$', b'', diagnostics, flags=re.M)
    if re.search(rb'\b(?:error|warn|failed|corrupt)\b|crc.*(?:mismatch|does not match)', diagnostics, re.I):
        raise ValueError('extractorul NAND a raportat date neconcludente')
    marks = list(output.rglob('enigma-source'))
    roots = [mark.parents[3] for mark in marks if mark.as_posix().endswith('/' + SOURCE_MARK)]
    if len(roots) != 1 or not roots[0].resolve().is_relative_to(base):
        raise ValueError('extractia NAND nu are o singura radacina a imaginii')
    return root_entries(roots[0])


def nfi_entries(archive, info, jffs2_reader='jefferson', unsquashfs='unsquashfs', ubi_reader='ubireader_extract_files'):
    """NFI V1 (hdsnfi): radacina JFFS2 -> hds/sistem.sqsh (squashfs xz cu radacina imaginii) -> aceleasi intrari ca la tar.
    NFI V2 (DM800SE V2): radacina UBI -> aceeasi cale ca rootfs.ubi din arhivele obisnuite."""
    with tempfile.TemporaryDirectory(prefix='hds-smoke-nfi-') as temporary:
        base = Path(temporary).resolve()
        image, output, system = base / 'root.img', base / 'jffs2', base / 'system'
        root_kind = nfi_root_partition(archive, info, image)
        with image.open('rb') as stream:
            magic = stream.read(4)
        if root_kind == 'ubi':
            if magic != b'UBI#':
                raise ValueError('radacina NFI V2 nu incepe cu UBI#')
            return nand_root_entries(image, True, base, ubi_reader, jffs2_reader)
        if magic[:2] not in (b'\x85\x19', b'\x19\x85'):
            raise ValueError('radacina NFI V1 nu este JFFS2')
        completed = run_extractor([str(jffs2_reader), str(image), '-d', str(output)])
        if jffs2_diagnostics_fatal(completed):
            raise ValueError('extractorul JFFS2 a raportat date neconcludente')
        image.unlink()
        squashes = [path for path in output.rglob('sistem.sqsh') if path.as_posix().endswith('/hds/sistem.sqsh')]
        if len(squashes) != 1 or squashes[0].is_symlink() or not squashes[0].resolve().is_relative_to(base):
            raise ValueError('radacina din NFI nu are un singur hds/sistem.sqsh')
        wanted = [SOURCE_MARK, PACKAGE_STATUS] + [PLUGIN_BASE + directory for directory in OWN_PLUGINS]
        listed = run_extractor([str(unsquashfs), '-no-progress', '-ll', str(squashes[0])]).stdout
        names = {line.split(b' squashfs-root', 1)[1].decode().lstrip('/') for line in listed.splitlines()
                 if b' squashfs-root' in line}
        wanted = [name for name in wanted if name in names]
        if SOURCE_MARK not in wanted:
            raise ValueError('sistem.sqsh din NFI nu are marcajul sursei')
        # extractie fara root: nodurile de dispozitiv nu se creeaza, de aceea se cer numai caile cautate
        run_extractor([str(unsquashfs), '-no-progress', '-no-xattrs', '-f', '-d', str(system), str(squashes[0])] + wanted)
        return root_entries(system.resolve())


def tar_entries(stream, rows, ancestors):
    with tarfile.open(fileobj=stream, mode='r|') as tar:
        for member in tar:
            name = member.name
            while name.startswith('./'):
                name = name[2:]
            if name.startswith('/') or '..' in PurePosixPath(name).parts:
                raise ValueError('cale nesigura in arhiva')
            canonical = PurePosixPath(name).as_posix()
            if name and name != canonical and not (member.isdir() and name == canonical + '/'):
                raise ValueError('cale necanonica in arhiva')
            if name in ancestors and not member.isdir():
                raise ValueError('stramosul intrarii proprii nu este dosar in arhiva: ' + name)
            relevant = (name in (SOURCE_MARK, PACKAGE_STATUS)
                        or any(entry_name(name, directory) for directory in OWN_PLUGINS))
            if not relevant:
                continue
            if name in rows or not member.isfile() or not 0 <= member.size <= MAX_ENTRY:
                raise ValueError('intrare lipsita de unicitate/tip/marime valida in arhiva: ' + name)
            rows[name] = tar.extractfile(member).read(MAX_ENTRY + 1)
    return rows


def card_entries(archive, info, debugfs='debugfs'):
    """FIN1412A (15.12.2026): imaginea de card a cutiilor TV S905X3 (hk1box, mecoolk5; gtcombo-sdimage): <nume>-sdcard.img in
    zip, MBR cu o partitie FAT de pornire si EXACT o partitie Linux (0x83) ext4 cu radacina imaginii. Partitia se copiaza
    din flux si se despacheteaza cu debugfs (e2fsprogs-native, fara montare); apoi aceleasi intrari proprii ca la tar."""
    import struct
    with tempfile.TemporaryDirectory(prefix='hds-smoke-card-') as temporary:
        base = Path(temporary).resolve()
        image, output = base / 'root.ext4', base / 'extras'
        with archive.open(info) as stream:
            mbr = stream.read(512)
            if len(mbr) != 512 or mbr[510:512] != b'\x55\xaa':
                raise ValueError('imaginea de card fara MBR')
            parts = [struct.unpack_from('<4xB3xII', mbr, 446 + 16 * k) for k in range(4)]
            linux = [(start, size) for kind, start, size in parts if kind == 0x83 and size]
            fat = [kind for kind, start, size in parts if kind in (0x0b, 0x0c, 0x0e) and size]
            if len(linux) != 1 or len(fat) != 1:
                raise ValueError('imaginea de card nu are o partitie FAT si o singura partitie Linux')
            start, size = linux[0]
            skip = start * 512 - 512
            while skip > 0:
                block = stream.read(min(skip, 1 << 20))
                if not block:
                    raise ValueError('imaginea de card e mai scurta decat tabela de partitii')
                skip -= len(block)
            left = size * 512
            with image.open('wb') as target:
                while left > 0:
                    block = stream.read(min(left, 1 << 20))
                    if not block:
                        raise ValueError('partitia Linux a cardului e trunchiata')
                    target.write(block)
                    left -= len(block)
        with image.open('rb') as handle:
            handle.seek(1024 + 56)
            if handle.read(2) != b'\x53\xef':
                raise ValueError('partitia Linux a cardului nu e ext2/3/4')
        output.mkdir()
        completed = run_extractor([str(debugfs), '-R', 'rdump / %s' % output, str(image)])
        # Fara root, rdump nu poate schimba proprietarul fiecarei intrari; restul mesajelor raman verificate.
        diagnostics = re.sub(rb'^(?:debugfs \S+ \(.*\)|.*Operation not permitted while changing ownership of .*)$', b'',
                             completed.stdout + completed.stderr, flags=re.M)
        if completed.returncode != 0 or diagnostics.strip():
            raise ValueError('debugfs a raportat date neconcludente pe cardul imaginii')
        marks = list(output.rglob('enigma-source'))
        roots = [mark.parents[3] for mark in marks if mark.as_posix().endswith('/' + SOURCE_MARK)]
        if len(roots) != 1 or not roots[0].resolve().is_relative_to(base):
            raise ValueError('cardul nu are o singura radacina a imaginii')
        return root_entries(roots[0])


def archive_entries(artifact, ubi_reader='ubireader_extract_files', jffs2_reader='jefferson', unsquashfs='unsquashfs'):
    """Citeste numai intrarile proprii, in flux, fara extragere pe disc."""
    rows = {}
    with zipfile.ZipFile(artifact) as archive:
        disk = [info for info in archive.infolist() if info.filename == ROCKCHIP_DISK]
        if disk:
            return rockchip_entries(archive, disk[0]), ROCKCHIP_DISK
        # SER1212A (12.12.2026): Dreambox One si Two livreaza <masina>/rootfs-one.tar.bz2 si rootfs-two.tar.bz2 (numele fixe ale
        # placilor, ca in proba_nucleu_dream.py); numai aceste doua nume exacte, tot un singur payload pe arhiva.
        tar_names = ('rootfs.tar.bz2', 'rootfs.tar.gz', 'rootfs.tar.xz', 'rootfs.tar', 'rootfs-one.tar.bz2', 'rootfs-two.tar.bz2')
        ubi_names = ('rootfs.ubi', 'rootfs.ubifs', 'root_cfe_auto.bin', 'rootfs.bin')
        jffs2_names = ('rootfs.jffs2', 'root_cfe_auto.jffs2', 'e2jffs2.img')  # e2jffs2.img: Spark (GI S8120), arhiva USB
        payloads = [info for info in archive.infolist() if info.filename.rsplit('/', 1)[-1] in tar_names + ubi_names + jffs2_names]
        if len(payloads) == 2:
            payloads = [rescue_pair(archive, payloads)]
        nfis = [info for info in archive.infolist() if '/' not in info.filename and info.filename.endswith('.nfi')]
        if not payloads and len(nfis) == 1:
            return nfi_entries(archive, nfis[0], jffs2_reader, unsquashfs, ubi_reader), nfis[0].filename
        cards = [info for info in archive.infolist() if '/' not in info.filename and info.filename.endswith('-sdcard.img')]
        if not payloads and not nfis and len(cards) == 1 and len(archive.infolist()) == 1:
            return card_entries(archive, cards[0]), cards[0].filename
        if len(payloads) != 1 or nfis:
            raise ValueError('arhiva nu are un singur rootfs verificabil')
        payload_name = payloads[0].filename.rsplit('/', 1)[-1]
        if payload_name in ubi_names + jffs2_names:
            is_ubi = payload_name in ubi_names
            with tempfile.TemporaryDirectory(prefix='hds-smoke-nand-') as temporary:
                base = Path(temporary)
                image = base / ('rootfs.ubi' if is_ubi else 'rootfs.jffs2')
                with archive.open(payloads[0]) as stream, image.open('wb') as target:
                    header = stream.read(4)
                    # FIN1412A (16.12.2026): Vu+ Solo pe memoria interna (vusolo-nand) livreaza un UBI cu numele CFE
                    # root_cfe_auto.jffs2; felul se ia dupa antet, nu dupa nume (UBI# / magia UBIFS => UBI).
                    # CFE names the Solo UBI payload .jffs2. Detect its on-disk format.
                    if not is_ubi and header in (b'UBI#', b'\x31\x18\x10\x06'):
                        is_ubi = True
                    if ((is_ubi and header not in (b'UBI#', b'\x31\x18\x10\x06'))
                            or (not is_ubi and header[:2] not in (b'\x85\x19', b'\x19\x85'))):
                        raise ValueError('payload NAND fara antetul asteptat')
                    target.write(header)
                    for block in iter(lambda: stream.read(1024 * 1024), b''):
                        target.write(block)
                rows = nand_root_entries(image, is_ubi, base, ubi_reader, jffs2_reader)
            return rows, payloads[0].filename
        ancestors = {str(parent) for name in (SOURCE_MARK, PACKAGE_STATUS) for parent in PurePosixPath(name).parents}
        for directory in OWN_PLUGINS:
            for name in (PLUGIN_BASE + directory + '/plugin.py', PLUGIN_BASE + directory + '/__pycache__/plugin.pyc'):
                ancestors.update(str(parent) for parent in PurePosixPath(name).parents)
        # SMK1212C (12.12.2026): bz2/gz/xz cu mai multe fluxuri (pbzip2, pigz paralel) cad in tarfile 'r|*' cu End of stream already
        # reached (dm500hd usb, 0.8.1); BZ2File/GzipFile/LZMAFile citesc toate fluxurile concatenate.
        with archive.open(payloads[0]) as raw:
            if payload_name.endswith('.bz2'):
                import bz2
                stream = bz2.BZ2File(raw)
            elif payload_name.endswith('.gz'):
                import gzip
                stream = gzip.GzipFile(fileobj=raw)
            elif payload_name.endswith('.xz'):
                import lzma
                stream = lzma.LZMAFile(raw)
            else:
                stream = raw
            return tar_entries(stream, rows, ancestors), payloads[0].filename



# RBX2212A (22.12.2026): the raw eMMC/SD image of the HK1 RBOX R1 in <name>_mmc.zip (hk1rboxr1-boot/hdsatelit-image.bbappend).
ROCKCHIP_DISK = 'hk1rboxr1/hdsatelit-hk1rboxr1.img'


def rockchip_entries(archive, info, debugfs='debugfs'):
    """MBR with EXACTLY one Linux partition (0x83, ext4 with the image root; the loader lies before it, outside the table). The
    partition is copied from the stream and unpacked with debugfs (e2fsprogs-native, nothing is mounted); the rows are then the same
    as those of a tar. The other files of the zip (README.txt) hold no root."""
    import struct
    with tempfile.TemporaryDirectory(prefix='hds-smoke-rockchip-') as temporary:
        base = Path(temporary).resolve()
        image, output = base / 'root.ext4', base / 'root'
        with archive.open(info) as stream:
            mbr = stream.read(512)
            if len(mbr) != 512 or mbr[510:512] != b'\x55\xaa':
                raise ValueError('raw image without MBR')
            parts = [struct.unpack_from('<4xB3xII', mbr, 446 + 16 * k) for k in range(4)]
            used = [(kind, start, size) for kind, start, size in parts if kind or size]
            if len(used) != 1 or used[0][0] != 0x83 or not used[0][2]:
                raise ValueError('raw image without a single Linux partition')
            skip, left = used[0][1] * 512 - 512, used[0][2] * 512
            while skip > 0:
                block = stream.read(min(skip, 1 << 20))
                if not block:
                    raise ValueError('raw image shorter than its partition table')
                skip -= len(block)
            with image.open('wb') as target:
                while left > 0:
                    block = stream.read(min(left, 1 << 20))
                    if not block:
                        raise ValueError('truncated Linux partition')
                    target.write(block)
                    left -= len(block)
        with image.open('rb') as handle:
            handle.seek(1024 + 56)
            if handle.read(2) != b'\x53\xef':
                raise ValueError('the Linux partition is not ext2/3/4')
        output.mkdir()
        completed = run_extractor([str(debugfs), '-R', 'rdump / %s' % output, str(image)])
        # without root, rdump cannot change the owner of the files; every other message stays a stop
        diagnostics = re.sub(rb'^(?:debugfs \S+ \(.*\)|.*Operation not permitted while changing ownership of .*)$', b'',
                             completed.stdout + completed.stderr, flags=re.M)
        if completed.returncode != 0 or diagnostics.strip():
            raise ValueError('debugfs: inconclusive data on the raw image: ' + diagnostics.decode('utf-8', 'replace').strip()[:300])
        return root_entries(output)


RESCUE_MODELS = ('dm820', 'dm7080')


def rescue_pair(archive, payloads):
    """VAL2712A (27.12.2026): DM820 and DM7080 carry the root twice, <model>/rootfs.tar.bz2 for the update and <model>/rootfs.tar.xz for
    the Rescue Mode of Dreambox (hds-dm820-rescue.py). Both builds of 0.8.2 stopped here, at the count. The pair is accepted only when the
    bz2 is the root of the marker of the model and both hold the same tar, byte for byte; then the bz2 is the one that is checked."""
    names = sorted(info.filename for info in payloads)
    model = names[0].split('/', 1)[0]
    if model not in RESCUE_MODELS or names != [model + '/rootfs.tar.bz2', model + '/rootfs.tar.xz']:
        raise ValueError('arhiva nu are un singur rootfs verificabil')
    import bz2

    def stream_digest(stream):
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
        return h.hexdigest()

    marker = dict(line.split('=', 1) for line in archive.read(model + '/hdsatelit-model').decode().splitlines()
                  if '=' in line and not line.startswith('#'))
    with archive.open(names[0]) as raw:
        if marker.get('machinebuild') != model or stream_digest(raw) != marker.get('rootfs_sha256'):
            raise ValueError('radacina din arhiva nu este cea din marcajul modelului')
    with archive.open(names[0]) as first, archive.open(names[1]) as second:
        if stream_digest(bz2.BZ2File(first)) != stream_digest(lzma.LZMAFile(second)):
            raise ValueError('radacina pentru Rescue Mode difera de cea din marcaj')
    return next(info for info in payloads if info.filename == names[0])


def committed_source(repo, revision, directory):
    # Citim obiectul comis, niciodata copia de lucru a altui agent.
    return subprocess.run(['git', '-C', str(repo), 'show',
                           revision + ':lib/python/Plugins/' + directory + '/plugin.py'],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=True).stdout


def check_plugins(root, artifact, revision, source_repo=None, pyc_python=None,
                  ubi_reader='ubireader_extract_files', jffs2_reader='jefferson', unsquashfs='unsquashfs', plugin_root=None):
    status_path = root / PACKAGE_STATUS
    status = status_path.read_bytes() if status_path.is_file() else b''
    packages = set()
    for paragraph in re.split(rb'\n\s*\n', status):
        fields = dict(line.split(b':', 1) for line in paragraph.splitlines() if b':' in line)
        if fields.get(b'Status', b'').strip().split()[-1:] == [b'installed']:
            packages.add(fields.get(b'Package', b'').strip().decode('ascii'))
    packed, payload = archive_entries(artifact, ubi_reader, jffs2_reader, unsquashfs)
    actual = root_entries(root)
    if plugin_root is not None:
        # Solo NAND strips column tables in the UBI staging tree. Only bytecode may
        # change. Compare its exact bytes to the archive and its code to Git below.
        staged = root_entries(Path(plugin_root).resolve())
        if actual.keys() != staged.keys() or any(actual[k] != staged[k] for k in actual if not k.endswith('.pyc')):
            raise ValueError('inventarul sau sursele difera intre rootfs si copia UBI')
        actual = staged
    if packed.get(SOURCE_MARK, b'').strip() != revision.encode('ascii'):
        raise ValueError('revizia sursei din arhiva difera de rootfs')
    if packed.get(PACKAGE_STATUS, b'') != status:
        raise ValueError('inventarul pachetelor din arhiva difera de rootfs')
    rows = []
    for directory, package in OWN_PLUGINS.items():
        archived = {name: data for name, data in packed.items() if entry_name(name, directory)}
        entries = {name: data for name, data in actual.items() if entry_name(name, directory)}
        if package not in packages and not entries and not archived:
            continue
        if not entries:
            raise ValueError('lipseste intrarea proprie din rootfs: ' + directory + ' (' + package + ')')
        if entries != archived:
            raise ValueError('intrarea proprie difera intre rootfs si arhiva: ' + directory)
        source_name = PLUGIN_BASE + directory + '/plugin.py'
        source = None
        if source_repo is not None:
            source = committed_source(source_repo, revision, directory)
        checked = entries
        if entries.get(source_name) == NAND_CAP_HEAD:
            # nand-mica: .py e capul exact, programul e in .pyc; .pyc-ul se verifica fata de sursa comisa, ca la o imagine obisnuita
            if source is None or not any(name.endswith('.pyc') for name in entries):
                raise ValueError('capul nand-mica fara sursa comisa sau fara .pyc: ' + directory)
            checked = dict(entries)
            checked[source_name] = source
        validate_entries(checked, source_name, source, pyc_python)
        rows.append(dict(plugin=directory, package=package, result='BUN',
                         files={name: hashlib.sha256(data).hexdigest() for name, data in entries.items()}))
    if not rows:
        raise ValueError('lipseste inventarul intrarilor proprii')
    return dict(result='BUN', payload=payload, entries=rows, source_checked=source_repo is not None)


NOVALER_MACHINES = {'novaler4k': 'multibox', 'novaler4kpro': 'multiboxpro',
                    'novaler4kse': 'multiboxse'}


MV200_MACHINES = {
    'zgemmah8se': 'h8se', 'zgemmah9combo': 'h9combo',
    'zgemmah9twinse': 'h9combose', 'zgemmah92hse': 'h9se',
    'pulse4k': 'pulse4k', 'pulse4kmini': 'pulse4kmini',
    'hd60': 'hd60', 'hd61': 'hd61', 'hd66se': 'hd66se',
    # MDL2412A: Hi3798MV310, not MV200, but the same rule: a closed driver in h11_1..4.ko, everything for 4.4.176, no TNTFS
    'zgemmah11s': 'h11',
}


def check_novaler_kernel(root, model):
    # Novaler variant of the layer: the Novaler machines keep their own kernel (no NOK1212A 4.4.176 ABI).
    return None


def check_mv200_kernel(root, model):
    """NOK1212A: aceeasi versiune in toate modulele instalate, inclusiv Wi-Fi USB."""
    if model not in MV200_MACHINES:
        return None
    root = Path(root).resolve()
    base = root / 'lib/modules'
    required = {MV200_MACHINES[model] + '_%d.ko' % i for i in range(1, 5)}
    found, count = set(), 0
    mali = False
    for path in sorted(base.rglob('*.ko*')):
        if not path.resolve().is_relative_to(root):
            raise ValueError('modul MV200 in afara radacinii: ' + path.name)
        relative = path.relative_to(base)
        if relative.parts[0] != '4.4.176':
            raise ValueError('modul MV200 pentru alt nucleu: ' + relative.as_posix())
        if path.name.startswith('tntfs.ko'):
            raise ValueError('TNTFS prezent in imaginea MV200')
        raw = path.read_bytes()
        if path.suffix == '.xz':
            raw = lzma.decompress(raw)
        elif path.suffix == '.gz':
            raw = gzip.decompress(raw)
        versions = re.findall(rb'vermagic=([^\x00]+)', raw)
        if (not raw.startswith(b'\x7fELF') or not versions
                or any(not v.startswith(b'4.4.176 ') for v in versions)):
            raise ValueError('ABI MV200 incorect: ' + relative.as_posix())
        count += 1
        if path.name in ('mali.ko', 'mali.ko.gz', 'mali.ko.xz'):
            mali = True
        if relative.parent.as_posix() == '4.4.176/extra':
            found.add(path.name.removesuffix('.xz').removesuffix('.gz'))
    if model == 'zgemmah8se' and not mali:
        raise ValueError('modul Mali lipsa pe H8 SE')
    if not required <= found:
        raise ValueError('module DVB MV200 lipsa: ' + ', '.join(sorted(required - found)))
    if (root / 'etc/modules-load.d/tntfs.conf').exists():
        raise ValueError('incarcare TNTFS prezenta in imaginea MV200')
    return dict(release='4.4.176', modules=count, result='BUN')


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def tree_digest(root):
    h = hashlib.sha256()
    for path in sorted(Path(root).rglob('*')):
        name = path.relative_to(root).as_posix().encode()
        if path.is_symlink():
            value = ('link:' + os.readlink(path)).encode()
        elif path.is_file():
            value = (oct(path.stat().st_mode & 0o7777) + ':' + digest(path)).encode()
        else:
            continue
        h.update(name + b'\0' + value + b'\0')
    return h.hexdigest()


def atomic_report(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as out:
        json.dump(data, out, sort_keys=True, indent=2)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())
        temporary = out.name
    os.replace(temporary, path)


def verify(report, artifact, revision, model):
    data = json.loads(Path(report).read_text())
    plugins = data.get('plugins', {})
    if (data.get('format') != 2 or plugins.get('result') != 'BUN' or plugins.get('source_checked') is not True
            or not plugins.get('entries')
            or any(row.get('result') != 'BUN' for row in plugins.get('entries', []))
            or data.get('result') != 'BUN' or data.get('revision') != revision or data.get('model') != model
            or data.get('artifact_sha256') != digest(artifact)
            or len(data.get('checks', [])) != 2 or any(c.get('exit') != 0 for c in data.get('checks', []))
            or {c.get('kind') for c in data.get('checks', [])} != {'pc', 'qemu'}):
        raise ValueError('smoke report does not attest this artifact')
    if model in MV200_MACHINES and data.get('kernel', {}).get('release') != '4.4.176':
        raise ValueError('smoke report does not attest the MV200 kernel ABI')
    return data


def run(root, artifact, pc_enigma, qemu, revision, model, report, timeout=90, source_repo='/hds/hdsatelit-image',
        pyc_python=None, ubi_reader='ubireader_extract_files', jffs2_reader='jefferson', unsquashfs='unsquashfs',
        plugin_root=None):
    root, artifact, pc_enigma = Path(root).resolve(), Path(artifact).resolve(), Path(pc_enigma).resolve()
    result = dict(format=2, result='RESPINS', revision=revision, model=model, checks=[])
    # Invalidate an old successful report before any prerequisite or process can fail.
    atomic_report(report, result)
    try:
        if not source_repo:
            raise ValueError('lipseste depozitul comiterii exacte a sursei')
        if not re.fullmatch('[a-f0-9]{40}', revision) or not re.fullmatch('[a-zA-Z0-9_-]{1,64}', model):
            raise ValueError('invalid source revision or model')
        kernel = check_mv200_kernel(root, model)
        if kernel is not None:
            result['kernel'] = kernel
        target = root / 'usr/bin/enigma2'
        if not target.resolve().is_relative_to(root):
            raise ValueError('target executable leaves the rootfs')
        for binary in (target, pc_enigma):
            data = binary.read_bytes() if binary.is_file() else b''
            if not data.startswith(b'\x7fELF') or b'HDS-SMOKE BUN' not in data:
                raise ValueError('an executable with the explicit headless smoke mode is required')
        if (root / 'usr/share/hdsatelit/enigma-source').read_text().strip() != revision:
            raise ValueError('rootfs source revision differs')
        initial_tree = tree_digest(root)
        result['artifact_sha256'] = digest(artifact)
        result['rootfs_sha256'] = initial_tree
        result['pc_binary_sha256'] = digest(pc_enigma)
        result['target_binary_sha256'] = digest(target)
        result['plugins'] = check_plugins(root, artifact, revision, source_repo, pyc_python, ubi_reader, jffs2_reader,
                                          unsquashfs, plugin_root)
        base = dict(os.environ, HDS_SMOKE_ROOT=str(root), HDS_SMOKE_EXPECTED_REV=revision,
                    PYTHONPATH=str(root / 'usr/lib/enigma2/python'), PYTHONDONTWRITEBYTECODE='1', PSEUDO_UNLOAD='1')
        for kind, command in [('pc', [str(pc_enigma), '--hds-smoke']),
                              ('qemu', [str(qemu), '-L', str(root), '-E', 'LD_LIBRARY_PATH=' + str(root / 'usr/lib') + ':' + str(root / 'lib'), str(target), '--hds-smoke'])]:
            env = dict(base)
            if kind == 'qemu':
                env['PYTHONHOME'] = str(root / 'usr')
            else:
                env.pop('PYTHONHOME', None)
            completed = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
            passed = completed.returncode == 0 and ('HDS-SMOKE BUN ' + revision[:10]).encode() in completed.stdout
            result['checks'].append(dict(kind=kind, exit=completed.returncode if passed else 1,
                                         output_sha256=hashlib.sha256(completed.stdout).hexdigest()))
            if not passed:
                raise RuntimeError(kind + ' smoke failed')
        if tree_digest(root) != initial_tree or digest(artifact) != result['artifact_sha256']:
            raise ValueError('smoke changed the rootfs or image archive')
        result['result'] = 'BUN'
        return result
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile) as error:
        result['error'] = type(error).__name__ + ': ' + str(error).split('\n')[0][:180]
        raise
    finally:
        atomic_report(report, result)


def main():
    if sys.argv[1:] == ['--check-entry']:
        request = json.load(sys.stdin)
        validate_entries({name: bytes.fromhex(data) for name, data in request['entries'].items()},
                         request['source_name'], None if request['expected'] is None else bytes.fromhex(request['expected']))
        print('HDS-PLUGIN BUN')
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact', required=True)
    parser.add_argument('--report', required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--rootfs')
    parser.add_argument('--pc-enigma')
    parser.add_argument('--qemu')
    parser.add_argument('--source-repo', default='/hds/hdsatelit-image')
    parser.add_argument('--pyc-python')
    parser.add_argument('--ubi-reader', default='ubireader_extract_files')
    parser.add_argument('--jffs2-reader', default='jefferson')
    parser.add_argument('--unsquashfs', default='unsquashfs')
    args = parser.parse_args()
    if args.verify:
        verify(args.report, args.artifact, args.revision, args.model)
    else:
        if not all((args.rootfs, args.pc_enigma, args.qemu)):
            parser.error('--rootfs, --pc-enigma and --qemu are required')
        run(args.rootfs, args.artifact, args.pc_enigma, args.qemu, args.revision, args.model, args.report,
            source_repo=args.source_repo, pyc_python=args.pyc_python, ubi_reader=args.ubi_reader, jffs2_reader=args.jffs2_reader, unsquashfs=args.unsquashfs)
    print('BUN: smoke PC/QEMU pentru artefactul exact')


if __name__ == '__main__':
    main()
