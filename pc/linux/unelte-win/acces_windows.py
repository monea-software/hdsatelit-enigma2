# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Impacheteaza module PE deja construite in feedul LOCAL hds-pc-bundled.

Nu are publicator, conexiuni de retea, hookuri de receptor sau configuratii reale.
Sursele exacte si licentele originale insotesc fiecare pachet.
"""
import argparse
import gzip
from gettext import gettext as _
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import tarfile

MODULE = ('oscam', 'oscam-emu', 'oscam-retuned', 'oscam-smod', 'ncam')


def records(text):
    result, item, last = [], {}, None
    for line in text.splitlines() + ['']:
        if not line.strip():
            if item: result.append(item)
            item, last = {}, None
        elif line[:1].isspace() and last:
            item[last] += '\n' + line[1:]
        elif ':' in line:
            last, value = line.split(':', 1)
            last = last.lower()
            item[last] = value.strip()
    return result


def serialize(items):
    return ''.join(''.join('%s: %s\n' % (key, str(value).replace('\n', '\n '))
        for key, value in item.items()) + '\n' for item in items)


def tar(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for name, data in sorted(files.items()):
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode = len(data), 0o755 if name.endswith('.exe') or name.startswith('etc/init.d/') else 0o644
            archive.addfile(entry, io.BytesIO(data))
    return gzip.compress(buffer.getvalue(), mtime=0)


def pe64(data):
    if data[:2] != b'MZ' or len(data) < 64: return False
    offset = struct.unpack_from('<I', data, 60)[0]
    return data[offset:offset+4] == b'PE\0\0' and data[offset+4:offset+6] == b'\x64\x86'


def package(output, metadata, files, scripts=None):
    data = bytearray(b'!<arch>\n')
    sums = ''.join(hashlib.md5(content).hexdigest() + '  ' + name + '\n' for name, content in sorted(files.items()))
    control_files = {'control': serialize([metadata]).encode(), 'md5sums': sums.encode()}
    control_files.update(scripts or {})
    control = tar(control_files)
    for name, body in [('debian-binary', b'2.0\n'), ('control.tar.gz', control), ('data.tar.gz', tar(files))]:
        data.extend(('%-16s%-12s%-6s%-6s%-8s%-10s`\n' % (name+'/', 0, 0, 0, '100644', len(body))).encode())
        data.extend(body)
        if len(body) % 2: data.extend(b'\n')
    path = output / ('%s_%s_win-x64.ipk' % (metadata['package'], metadata['version']))
    path.write_bytes(data)
    return dict(metadata, filename=path.name, size=str(len(data)), sha256sum=hashlib.sha256(data).hexdigest())


def source_archive(source, output, name):
    files = {}
    for path in source.rglob('*'):
        if not path.is_file() or '.git' in path.parts: continue
        if path.suffix.lower() in ('.o', '.exe', '.a', '.key') or path.name in ('pages.bin', 'pages.bin.compressed'): continue
        files[path.relative_to(source).as_posix()] = path.read_bytes()
    path = output / (name + '-windows-source.tar.gz')
    path.write_bytes(tar(files))
    return path.name


def build(args):
    base, sources, runtime, output = map(Path, (args.build, args.sources, args.runtime, args.output))
    output.mkdir(parents=True, exist_ok=True)
    catalog = {row['package']: row for row in records(Path(args.catalog).read_text(encoding='utf-8'))} if args.catalog else {}
    runtime_files = {}
    runtime_files['usr/share/hdsatelit/acces-windows'] = b'1\n'
    runtime_files['etc/init.d/softcam.None'] = b'#!/bin/sh\nexit 0\n'
    for name in ('msys-2.0.dll', 'msys-crypto-4.dll', 'msys-ssl-4.dll'):
        content = (runtime / 'usr/bin' / name).read_bytes()
        if not pe64(content): raise ValueError('DLL non-PE64: ' + name)
        runtime_files['usr/bin/hds-cam/runtime/' + name] = content
    for directory in (runtime / 'usr/share/doc/Cygwin', runtime / 'usr/share/licenses/libopenssl'):
        if directory.exists():
            for path in directory.rglob('*'):
                if path.is_file(): runtime_files['usr/share/licenses/hds-access-windows-runtime/' + directory.name + '/' + path.relative_to(directory).as_posix()] = path.read_bytes()
    runtime_meta = {'package': 'hds-access-windows-runtime', 'version': '1.0+win1', 'architecture': 'win-x64',
        'license': 'LGPL-3.0-or-later AND Apache-2.0',
        'description': _('Biblioteci Windows x64 pentru modulele de acces. MSYS2 și OpenSSL; licențele originale sunt incluse.')}
    catalog[runtime_meta['package']] = package(output, runtime_meta, runtime_files)
    # The unmodified Python PantaSat package is already in the Windows catalog.
    # Its receiver-only FAAD dependency is replaced by the corresponding PE DLL.
    faad = runtime / 'ucrt64/bin/libfaad-2.dll'
    if args.faad_version and faad.is_file():
        content = faad.read_bytes()
        if not pe64(content): raise ValueError('FAAD non-PE64')
        faad_files = {'usr/lib/enigma2/python/Plugins/Extensions/PantaSatDAB/libfaad-2.dll': content,
                      'usr/bin/libfaad-2.dll': content}
        licenses = runtime / 'ucrt64/share/licenses/faad2'
        for path in licenses.rglob('*'):
            if path.is_file(): faad_files['usr/share/licenses/libfaad2/' + path.relative_to(licenses).as_posix()] = path.read_bytes()
        faad_meta = {'package': 'libfaad2', 'version': args.faad_version + '+win1',
            'architecture': 'win-x64', 'license': 'GPL-2.0-or-later',
            'description': _('FAAD2 nativ pentru Windows x64, inclusiv HE-AAC. https://github.com/knik0/faad2')}
        catalog['libfaad2'] = package(output, faad_meta, faad_files)
    audit = []
    for name in MODULE:
        source = sources / name
        if name == 'oscam-retuned':
            required = {'oscam-hds-pauze.h': 'hdsk1', 'oscam-ecm.c': 'get_fallbacktimeout_ecm', 'module-webif.c': 'HDS_LANG_DIR'}
            for filename, symbol in required.items():
                if symbol not in (source / filename).read_text(encoding='utf-8'):
                    raise ValueError('Retuned fara peticul HDS: ' + filename)
        prefix = 'ncam' if name == 'ncam' else 'oscam'
        binary = (base / ('build-' + name) / (prefix + '.exe')).read_bytes()
        if not pe64(binary): raise ValueError('Program non-PE64: ' + name)
        info = (base / (name + '-build-info.txt')).read_text(encoding='utf-8')
        version = re.search(r'^Version:\s+(\S+)', info, re.M).group(1)
        build_revision = re.search(r'^Revision:\s+(\S+)', info, re.M)
        shown = version + (' (' + build_revision.group(1) + ')' if build_revision else '')
        # A local package revision remains distinct from the author's version.
        # FWL1312A: +1 pentru binarele care asculta numai pe 127.0.0.1 fara Acces din retea (opkg le actualizeaza).
        pv = re.sub(r'[^0-9A-Za-z.+~-]', '.', version.split('@')[0]) + ('+win3' if name == 'oscam-retuned' else '+win2')
        source_git = sources / 'oscam' if name == 'oscam-retuned' else source
        revision = subprocess.check_output(['git', '-C', str(source_git), 'rev-parse', 'HEAD'], text=True).strip()
        if not pv[:1].isdigit():
            timestamp = subprocess.check_output(['git', '-C', str(source_git), 'show', '-s', '--format=%ct', 'HEAD'], text=True).strip()
            pv = '0+git' + timestamp + '.' + revision[:7] + '+win2'
        archive = source_archive(source, output, name)
        meta = {'package': 'enigma2-plugin-softcams-' + name, 'version': pv, 'architecture': 'win-x64',
            'license': 'GPL-3.0-only', 'section': 'softcams', 'depends': 'enigma2-hdsatelit, hds-access-windows-runtime',
            'description': _('%s (Windows x64, cu emulator) %s') % (name, shown) + '\n' + _('Arhivă sursă: %s') % archive}
        confname = 'oscam' if name == 'oscam-retuned' else name
        files = {'usr/bin/hds-cam/%s/%s.exe' % (name, name): binary,
            'etc/init.d/softcam.' + name: ('#!/bin/sh\n# Short-Description: %s\n# HDS-Windows-Native: %s\n# /usr/bin/hds-cam/%s/%s.exe -c /etc/tuxbox/config/%s\nexit 0\n' % (name, name, name, name, confname)).encode(),
            'usr/share/hdsatelit/cam/' + name + '.json': json.dumps({'modul': name, 'versiune': shown,
                'emulator': True, 'pachet': meta['package'], 'platforma': 'Windows x64',
                'comiterea': revision}, ensure_ascii=False).encode(),
            'usr/share/licenses/' + meta['package'] + '/COPYING': (source / 'COPYING').read_bytes(),
            'usr/share/licenses/' + meta['package'] + '/BUILD.txt': (info + '\nSource archive: ' + archive + '\n').encode()}
        if name == 'oscam-retuned':
            for folder in ('limbi', 'ajutor', 'completare'):
                for path in (source / ('hds-' + folder)).glob('*'):
                    if path.is_file(): files['usr/share/oscam-retuned/' + folder + '/' + path.name + '.gz'] = gzip.compress(path.read_bytes(), mtime=0)
        # Stop the managed child before replacing/removing its executable.
        # The existing image watchdog restarts the selected module after opkg.
        prerm = ('#!/bin/sh\nexec "$HDS_DLL_DIR/python.exe" -m Components.HdsAccesWindows '
                 '"$HDS_RADACINA" %s stop\n' % name).encode()
        catalog[meta['package']] = package(output, meta, files, {'prerm': prerm})
        audit.append({'modul': name, 'versiune': version, 'source_commit': revision, 'sha256': hashlib.sha256(binary).hexdigest(),
                      'source_archive': archive, 'pachet': catalog[meta['package']]})
    text = serialize(catalog.values()).encode()
    (output / 'Packages').write_bytes(text)
    (output / 'Packages.gz').write_bytes(gzip.compress(text, mtime=0))
    (output / 'audit-acces.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    # Keep the actual build recipe/compatibility shim beside the exact sources.
    helper = Path(__file__).resolve().parent
    for filename in ('acces_windows.py', 'acces_windows_compileaza.sh', 'acces_windows_compat.h', 'acces_windows_job.patch'):
        (output / filename).write_bytes((helper / filename).read_bytes())
    if args.libdvbcsa_source:
        csa = Path(args.libdvbcsa_source)
        tracked = subprocess.check_output(['git', '-C', str(csa), 'ls-files', '-z']).decode().split('\0')
        files = {name: (csa / name).read_bytes() for name in tracked if name and (csa / name).is_file()}
        # configure output used for this architecture, needed for HAVE_CONFIG_H.
        files['config.h'] = (csa / 'config.h').read_bytes()
        (output / 'libdvbcsa-windows-source.tar.gz').write_bytes(tar(files))
        revision = subprocess.check_output(['git', '-C', str(csa), 'rev-parse', 'HEAD'], text=True).strip()
        (output / 'libdvbcsa-source-commit.txt').write_text(revision + '\n', encoding='utf-8')
    print('5 module PE64 si runtime, numai feed local:', output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('build', 'sources', 'runtime', 'output'): parser.add_argument('--' + name, required=True)
    parser.add_argument('--catalog')
    parser.add_argument('--faad-version')
    parser.add_argument('--libdvbcsa-source')
    build(parser.parse_args())
