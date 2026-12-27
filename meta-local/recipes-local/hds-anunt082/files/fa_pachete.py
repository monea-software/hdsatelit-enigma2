#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""BAZ2612B (26.12.2026): the packages of the daily notice, the same bytes at every run.

  py -3.12 fa_pachete.py <base 0.7.x> <new folder> [--u57]        <folder>/all/hds-anunt082_1.0-r1_all.ipk and <folder>/<arch>/hdsatelit-feed_0.1.0-r0.1_<arch>.ipk

hdsatelit-feed is on every receiver and has one file, /etc/opkg/hdsatelit-feed.conf: here it has the same content as in the written image (the recipe
hdsatelit-feed.bb, not changed since October; BAZ2612B/conf_exact.py compares the md5 with the images), so only the dependency is new.

  py -3.12 fa_pachete.py <base> <new folder> [--feed=<model>,...] [--peste <hdsatelit-base .ipk published on that base> ...]
From 0.7.5 on hdsatelit-feed has one more file, so it is not used there. hdsatelit-base is: an empty package without scripts, on every receiver of the base; here it is the published one with
only one more dependency, the notice, and a version that is one step higher."""
import gzip
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION, FEED_VERSION, BASE_MARK = '1.0-r3', '0.1.0-r0.1', '.anunt1'
PLUGIN = 'usr/lib/enigma2/python/Plugins/SystemPlugins/HdsAnunt082/'
# MACHINE_ARCH of the models whose name is not the one of the machine
ARCH = {'viper4kv20': 'u57', 'ax51': 'hd51', 'mutant51': 'hd51'}
# u57 is also the machine of Viper V30 and Protek X2, whose file of sources differs: no package for it in the feed. Our receiver of trial is a V20 (--u57)
SHARED = {'u57'}
# 0.8.0: the models that read this feed, have a public 0.8.2 image and are not in the feed 0.8.1 where its order leads. Those without a package of their own in the feed get the notice
# with hdsatelit-feed: (machine, processor). Its three files are the ones of their image (0.1.4-r0); its script does something only on an image of another line than 0.8, so it is left out
FEED_080 = {'zgemmah7': ('h7', 'cortexa15hf-neon-vfpv4'), 'zgemmah17combo': ('h17', 'cortexa15hf-neon-vfpv4'), 'gis8120': ('spark', 'sh4')}
FEED_080_VERSION = '0.1.4-r0.anunt1'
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
        archs[a] = archs[a] + ', ' + m if a in archs else m
        r['%s/hdsatelit-feed_%s_%s.ipk' % (a, FEED_VERSION, a)] = ipk(control('hdsatelit-feed', FEED_VERSION, a, 'hds-anunt082', 'HD Satelit: the opkg sources of the updates'),
                                                                     {CONF: sources(base, ['all', 'cortexa15hf-neon-vfpv4', a, m])}, '/' + CONF + '\n')
    return r, archs


def feed_080(model):
    """(architecture, bytes): hdsatelit-feed of the image 0.8.0 of the model, the same files, with the notice as a dependency"""
    machine, cpu = FEED_080[model]
    rows = ['# HD Satelit: actualizarile prin pachete (Meniu > Setari > Software & Firmware > Actualizare software).', '# Feedul e al bazei 0.8.0 (imaginea scrisa: 0.8.0).']
    rows += ['src/gz hdsatelit-%s https://stb.hdsatelit.com/feed/public/0.8.0/%s' % (a, a) for a in dict.fromkeys(['all', cpu, machine, model])]
    conf = ('\n'.join(rows) + '\n').encode()
    name = ('# HD Satelit: procesorul acestui receptor este %s.\n# Sursele de pachete sunt in hdsatelit-feed.conf; fisierul acesta are numai numele, pentru scripturile de instalare.\n' % cpu).encode()
    files = {'etc/opkg/%s-feed.conf' % cpu: name, CONF: conf, 'usr/share/hdsatelit/feed-public.conf': conf}
    return machine, ipk(control('hdsatelit-feed', FEED_080_VERSION, machine, 'hds-anunt082', 'HD Satelit: the opkg sources of the updates'), files, '/' + CONF + '\n')


def over_base(source):
    """(architecture, version, bytes): the published empty package with the notice as one more dependency"""
    b, i, parts = Path(source).read_bytes(), 8, []
    while i < len(b):
        n, s = b[i:i + 16].decode('ascii').strip().rstrip('/'), int(b[i + 48:i + 58])
        parts.append((n, b[i + 60:i + 60 + s]))
        i += 60 + s + s % 2
    name, body = next(x for x in parts if x[0].startswith('control.tar'))
    with tarfile.open(fileobj=io.BytesIO(body)) as t:
        members = [m for m in t if m.isfile()]
        if [m.name.lstrip('./') for m in members] != ['control']:
            raise SystemExit('%s has scripts or configuration files' % source)
        text = t.extractfile(members[0]).read().decode('utf-8')
    data = next(x for x in parts if x[0].startswith('data.tar'))
    f = dict(x.split(': ', 1) for x in text.splitlines() if ': ' in x and not x.startswith(' '))
    if f['Package'] != 'hdsatelit-base' or 'hds-anunt082' in f['Depends']:
        raise SystemExit('%s is not the published hdsatelit-base' % source)
    version = f['Version'] + BASE_MARK
    text = text.replace('Version: %s\n' % f['Version'], 'Version: %s\n' % version).replace('Depends: %s\n' % f['Depends'], 'Depends: %s, hds-anunt082\n' % f['Depends'])
    r = b'!<arch>\n'
    for n, x in (('debian-binary', b'2.0\n'), ('control.tar.gz', tar_gz({'control': text.encode()})), data):
        r += ('%-16s%-12s%-6s%-6s%-8s%-10d`\n' % (n + '/', 0, 0, 0, '100644', len(x))).encode() + x + b'\n' * (len(x) % 2)
    return f['Architecture'], version, r


def main(argv):
    if '--peste' in argv:
        i = argv.index('--peste')
        argv, published = argv[:i], argv[i + 1:]
    else:
        published = []
    feeds = [x[7:].split(',') for x in argv if x.startswith('--feed=')]
    feeds, argv = (feeds[0] if feeds else []), [x for x in argv if not x.startswith('--feed=')]
    shared = '--u57' in argv
    base, folder = [x for x in argv if x != '--u57']
    folder = Path(folder)
    folder.mkdir(parents=True)
    r, archs = packages(base, shared)
    if published or feeds:
        r = {k: v for k, v in r.items() if k.startswith('all/')}
        for x in published:
            a, version, body = over_base(x)
            if a not in archs:
                raise SystemExit('%s is not on the list of %s' % (a, base))
            r['%s/hdsatelit-base_%s_%s.ipk' % (a, version, a)] = body
        for m in feeds:
            if base != '0.8.0' or m not in FEED_080:
                raise SystemExit('%s is not on the list of %s' % (m, base))
            a, body = feed_080(m)
            r['%s/hdsatelit-feed_%s_%s.ipk' % (a, FEED_080_VERSION, a)] = body
    for name, body in r.items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_bytes(body)
        print(hashlib.sha256(body).hexdigest(), len(body), name)
    print(base, len(archs), 'architectures:', ', '.join('%s (%s)' % x for x in sorted(archs.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
