#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""BAZ2612B (26.12.2026): the packages of the daily notice for the feed 0.8.0, the same bytes at every run.

  py -3.12 fa_pachete.py <new folder> <the published feed 0.8.0>      <folder>/all/hds-anunt082_1.0-r4_all.ipk and, for every machine of the list, one package that asks for it

The notice comes as a dependency of a package that every receiver of the machine has: the published hdsatelit-base (empty, without scripts) with one more dependency and one more step in its
version; where the feed 0.8.0 does not have it, hdsatelit-feed with the files of the written image, byte for byte (R/BAZ2612B/vede_feed080.py compares them with the images).
The older feeds have their own packages, from the commit of their own: 0.7.0-0.7.4 r1 (ef7bbb8988), 0.7.6 r3 (a96f012d85)."""
import gzip
import hashlib
import io
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION, MARK = '1.0-r4', '.anunt1'
PLUGIN = 'usr/lib/enigma2/python/Plugins/SystemPlugins/HdsAnunt082/'
# The models that read the feed 0.8.0 and are not in the feed 0.8.1, where its order leads, nor will they be (valuri-082.json: base 0.8.2). The notice itself waits until their image is public.
# Without vusolo: the image in its small flash keeps every package on hold, so nothing can come to it from a feed.
BASE_080 = {'ax51': 'hd51', 'mutant51': 'hd51', 'vuduo4k': 'vuduo4k', 'dm500hd': 'dm500hd', 'dm520': 'dm520', 'dm800se': 'dm800se', 'dm800sev2': 'dm800sev2', 'gi11000': 'et1x000'}
# (machine, processor) of those without hdsatelit-base in the feed. The script of hdsatelit-feed 0.1.4-r0 does something only on an image of another line than 0.8, so it is left out
FEED_080 = {'zgemmah7': ('h7', 'cortexa15hf-neon-vfpv4'), 'zgemmah17combo': ('h17', 'cortexa15hf-neon-vfpv4'), 'gbx34k': ('gb72604', 'cortexa15hf-neon-vfpv4'),
            'gis8120': ('spark', 'sh4'), 'dm800': ('dm800', 'mips32el-nf')}
# 27.12.2026: Vu+ Solo SE comes out only as a whole image over the base 0.8.2 (both of its images, the one in the flash and the one on a stick), so it stays on this feed too
FEED_080['vusolose'] = ('vusolose', 'mips32el')
# and, from the same day, Vu+ Solo2 and Vu+ Zero
FEED_080['vusolo2'] = ('vusolo2', 'mips32el')
FEED_080['vuzero'] = ('vuzero', 'mips32el')
# and the Zgemma H9 of the same line: H9.2H SE and H9S SE have one image, so do H9 COMBO and H9 TWIN, H9 TWIN SE and H9 COMBO SE
FEED_080.update({'zgemmah92hse': ('h9se', 'cortexa15hf-neon-vfpv4'), 'zgemmah9combo': ('h9combo', 'cortexa15hf-neon-vfpv4'), 'zgemmah9twinse': ('h9combose', 'cortexa15hf-neon-vfpv4')})
# AB-COM PULSe 4K and its Mini: the new image has another kernel, 4.4.176 after 4.4.35, which the menu never changes
BASE_080.update({'pulse4k': 'pulse4k', 'pulse4kmini': 'pulse4kmini'})
# Not Viper 4K V30 and Protek 4K X2: today's update of the feed 0.8.0 gives them the sources of their machine, u57, and its order takes them to 0.8.2 from the menu
# Vu+ Solo: only its image on a stick, the one in the flash keeps every package on hold. The package is one of the start screens, which only the stick one has: its file as it is published, byte for byte
STICK_080 = {'vusolo': 'hdsatelit-ecrane-pornire-acuarela'}
FEED_VERSION = '0.1.4-r0' + MARK
CONF = 'etc/opkg/hdsatelit-feed.conf'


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


def the_notice():
    files = {PLUGIN + '__init__.py': b''}
    for f in ('plugin.py', 'texte.txt'):
        files[PLUGIN + f] = (HERE / f).read_bytes().replace(b'\r\n', b'\n')
    return ipk(control('hds-anunt082', VERSION, 'all', 'enigma2-hdsatelit', 'HD Satelit: a daily notice, the new image is installed from a USB stick'), files)


def feed_080(model):
    """(architecture, bytes): hdsatelit-feed of the image 0.8.0 of the model, the same files, with the notice as a dependency"""
    machine, cpu = FEED_080[model]
    rows = ['# HD Satelit: actualizarile prin pachete (Meniu > Setari > Software & Firmware > Actualizare software).', '# Feedul e al bazei 0.8.0 (imaginea scrisa: 0.8.0).']
    rows += ['src/gz hdsatelit-%s https://stb.hdsatelit.com/feed/public/0.8.0/%s' % (a, a) for a in dict.fromkeys(['all', cpu, machine, model])]
    conf = ('\n'.join(rows) + '\n').encode()
    name = ('# HD Satelit: procesorul acestui receptor este %s.\n# Sursele de pachete sunt in hdsatelit-feed.conf; fisierul acesta are numai numele, pentru scripturile de instalare.\n' % cpu).encode()
    files = {'etc/opkg/%s-feed.conf' % cpu: name, CONF: conf, 'usr/share/hdsatelit/feed-public.conf': conf}
    return machine, ipk(control('hdsatelit-feed', FEED_VERSION, machine, 'hds-anunt082', 'HD Satelit: the opkg sources of the updates'), files, '/' + CONF + '\n')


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
    version = f['Version'] + MARK
    text = text.replace('Version: %s\n' % f['Version'], 'Version: %s\n' % version).replace('Depends: %s\n' % f['Depends'], 'Depends: %s, hds-anunt082\n' % f['Depends'])
    r = b'!<arch>\n'
    for n, x in (('debian-binary', b'2.0\n'), ('control.tar.gz', tar_gz({'control': text.encode()})), data):
        r += ('%-16s%-12s%-6s%-6s%-8s%-10d`\n' % (n + '/', 0, 0, 0, '100644', len(x))).encode() + x + b'\n' * (len(x) % 2)
    return f['Architecture'], version, r


def with_control(b, change):
    """The same package with another control: the other parts stay as they are, byte for byte. Stops on one with scripts"""
    i, r = 8, b'!<arch>\n'
    while i < len(b):
        n, s = b[i:i + 16].decode('ascii').strip().rstrip('/'), int(b[i + 48:i + 58])
        x = b[i + 60:i + 60 + s]
        i += 60 + s + s % 2
        if n.startswith('control.tar'):
            with tarfile.open(fileobj=io.BytesIO(x)) as t:
                parts = {m.name[2:] if m.name.startswith('./') else m.name: t.extractfile(m).read() for m in t if m.isfile()}
            if set(parts) - {'control', 'conffiles'}:
                raise SystemExit('a package with scripts')
            parts['control'] = change(parts['control'].decode('utf-8')).encode()
            n, x = 'control.tar.gz', tar_gz(parts)
        r += ('%-16s%-12s%-6s%-6s%-8s%-10d`\n' % (n + '/', 0, 0, 0, '100644', len(x))).encode() + x + b'\n' * (len(x) % 2)
    return r


def asks_for_the_notice(text):
    """The control of a published package, one step newer, with the notice as one more dependency"""
    f = dict(x.split(': ', 1) for x in text.splitlines() if ': ' in x and not x.startswith(' '))
    text = text.replace('Version: %s\n' % f['Version'], 'Version: %s\n' % (f['Version'] + MARK))
    if 'Depends' in f:
        return text.replace('Depends: %s\n' % f['Depends'], 'Depends: %s, hds-anunt082\n' % f['Depends'])
    return text.replace('Architecture: %s\n' % f['Architecture'], 'Architecture: %s\nDepends: hds-anunt082\n' % f['Architecture'])


def main(folder, feed):
    r = {'all/hds-anunt082_%s_all.ipk' % VERSION: the_notice()}
    for a in sorted(set(BASE_080.values())):
        source, = Path(feed, a).glob('hdsatelit-base_*.ipk')
        arch, version, body = over_base(source)
        if arch != a:
            raise SystemExit('%s is of %s' % (source, arch))
        r['%s/hdsatelit-base_%s_%s.ipk' % (a, version, a)] = body
    for m, name in sorted(STICK_080.items()):
        source, = Path(feed, m).glob(name + '_*.ipk')
        r['%s/%s_%s_%s.ipk' % (m, name, source.name.split('_')[1] + MARK, m)] = with_control(source.read_bytes(), asks_for_the_notice)
    for m in sorted(FEED_080):
        a, body = feed_080(m)
        if list(Path(feed, a).glob('hdsatelit-base_*.ipk')):
            raise SystemExit('%s has hdsatelit-base in the feed' % a)
        r['%s/hdsatelit-feed_%s_%s.ipk' % (a, FEED_VERSION, a)] = body
    for name, body in r.items():
        f = Path(folder, name)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(body)
        print(hashlib.sha256(body).hexdigest(), len(body), name)


if __name__ == '__main__':
    main(*sys.argv[1:])
