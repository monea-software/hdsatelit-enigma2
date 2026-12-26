#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""BAZ2612B (26.12.2026): the packages of the daily notice, the same bytes at every run.

  py -3.12 fa_pachete.py <base 0.7.x> <new folder> [--u57]        <folder>/all/hds-anunt082_1.0-r1_all.ipk and <folder>/<arch>/hdsatelit-feed_0.1.0-r0.1_<arch>.ipk

hdsatelit-feed is on every receiver and has one file, /etc/opkg/hdsatelit-feed.conf: here it has the same content as in the written image (the recipe
hdsatelit-feed.bb, not changed since October; BAZ2612B/conf_exact.py compares the md5 with the images), so only the dependency is new."""
import gzip
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION, FEED_VERSION = '1.0-r1', '0.1.0-r0.1'
PLUGIN = 'usr/lib/enigma2/python/Plugins/SystemPlugins/HdsAnunt082/'
# MACHINE_ARCH of the models whose name is not the one of the machine
ARCH = {'viper4kv20': 'u57'}
# u57 is also the machine of Viper V30 and Protek X2, whose file of sources differs: no package for it in the feed. Our receiver of trial is a V20 (--u57)
SHARED = {'u57'}
CONF = 'etc/opkg/hdsatelit-feed.conf'


def sources(base, archs):
    rows = ['# HD Satelit: actualizarile prin pachete (Meniu > Setari > Software & Firmware > Actualizare software).',
            '# Feedul e legat de imaginea %s; imaginea urmatoare are feedul ei.' % base]
    rows += ['src/gz hdsatelit-%s https://stb.hdsatelit.com/feed/public/%s/%s' % (a, base, a) for a in dict.fromkeys(archs)]
    return ('\n'.join(rows) + '\n').encode()


def tar_gz(files):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode='w', format=tarfile.USTAR_FORMAT) as t:
        folders = set()
        for name, body in files.items():
            for parent in reversed(Path(name).parents):
                parent = parent.as_posix()
                if parent != '.' and parent not in folders:
                    folders.add(parent)
                    d = tarfile.TarInfo('./' + parent)
                    d.type, d.mode = tarfile.DIRTYPE, 0o755
                    t.addfile(d)
            f = tarfile.TarInfo('./' + name)
            f.size, f.mode = len(body), 0o644
            t.addfile(f, io.BytesIO(body))
    return gzip.compress(b.getvalue(), mtime=0)


def ipk(control, files, conffiles=''):
    text = ''.join('%s: %s\n' % x for x in control)
    parts = {'control': text.encode()}
    if conffiles:
        parts['conffiles'] = conffiles.encode()
    r = b'!<arch>\n'
    for name, body in (('debian-binary', b'2.0\n'), ('control.tar.gz', tar_gz(parts)), ('data.tar.gz', tar_gz(files))):
        r += ('%-16s%-12s%-6s%-6s%-8s%-10d`\n' % (name + '/', 0, 0, 0, '100644', len(body))).encode() + body + b'\n' * (len(body) % 2)
    return r


def control(name, version, arch, depends, description):
    return (('Package', name), ('Version', version), ('Architecture', arch), ('Maintainer', 'HD Satelit <contact@hdsatelit.com>'), ('Depends', depends),
            ('Section', 'base'), ('Priority', 'optional'), ('License', 'GPL-2.0-only'), ('Homepage', 'https://stb.hdsatelit.com/'), ('Description', description))


def packages(base, shared=False):
    """{relative path: bytes} and {architecture: model}"""
    models = json.loads((HERE / 'modele.json').read_text(encoding='utf-8'))[base]
    files = {PLUGIN + '__init__.py': b''}
    for f in ('plugin.py', 'texte.txt', 'modele.json'):
        files[PLUGIN + f] = (HERE / f).read_bytes().replace(b'\r\n', b'\n')
    r = {'all/hds-anunt082_%s_all.ipk' % VERSION: ipk(control('hds-anunt082', VERSION, 'all', 'enigma2-hdsatelit', 'HD Satelit: a daily notice, 0.8.2 is installed from a USB stick'), files)}
    archs = {}
    for m in sorted(models):
        a = ARCH.get(m, m)
        if a in SHARED and not shared:
            continue
        archs[a] = m
        r['%s/hdsatelit-feed_%s_%s.ipk' % (a, FEED_VERSION, a)] = ipk(control('hdsatelit-feed', FEED_VERSION, a, 'hds-anunt082', 'HD Satelit: the opkg sources of the updates'),
                                                                     {CONF: sources(base, ['all', 'cortexa15hf-neon-vfpv4', a, m])}, '/' + CONF + '\n')
    return r, archs


def main(argv):
    shared = '--u57' in argv
    base, folder = [x for x in argv if x != '--u57']
    folder = Path(folder)
    folder.mkdir(parents=True)
    r, archs = packages(base, shared)
    for name, body in r.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_bytes(body)
        print(hashlib.sha256(body).hexdigest(), len(body), name)
    print(base, len(archs), 'architectures:', ', '.join('%s (%s)' % x for x in sorted(archs.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
