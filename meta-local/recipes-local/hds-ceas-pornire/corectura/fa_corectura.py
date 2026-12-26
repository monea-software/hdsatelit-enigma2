#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The package of a small correction (PUB2112A, 24.12.2026; format 2, 25.12.2026): the files changed between two commits of the image, put by hds-corectura.py on the receiver.
It is the next revision of hds-ceas-pornire (2.7 KB, all models, asks for the image, already installed since 0.8.0): so it comes together with 0.8.2 from 0.8.0, and
alone to who has 0.8.2. In WSL, with the build's own Python (the compiled files are the ones of the small models: hds-nand-mica.py of the layer):

  bash fa_corectura.sh <the package before any correction, .ipk> <old commit> <new commit> <name, like 0.8.2-2> <revision, like r0.cor2> <output folder> \
       [<other commits a receiver may have, by commas> <stari.json of PUB2112A/cor2/stari_fisiere.py> [<path on the receiver>=<file> ...]]

<path>=<file>: one more state that a script may be replaced from, put there by another package of ours (the bridge of H8.2H Plus puts its own hds-actualizare-intrerupta.py at
every update that does not fit in the memory; correction 2 did not know it and refused, 25.12.2026).

The states a file may be replaced from are the ones of the old commit and of the other commits (images made again, the correction before). stari.json has the same files read from the
roots of the images we gave: every one of them must be a known state, otherwise nothing is made. The correction may bring new files, files that are not Python and enigma2.sh (as the
build installs it, with the form of its own of H8.2H SE); with the commits the other way round it is the way back: the files brought are deleted."""
import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zlib

EPOCA = 1293840000
AICI = os.path.dirname(os.path.abspath(__file__))
PREFIX = 'usr/lib/enigma2/python/'


def git(dep, *a):
    return subprocess.run(['git', '-C', dep, *a], capture_output=True, check=True).stdout


def membri(b):
    o, r = 8, []
    while o < len(b):
        h = b[o:o + 60]
        n = int(h[48:58])
        r.append((h[:16].decode().strip().rstrip('/'), b[o + 60:o + 60 + n]))
        o += 60 + n + (n & 1)
    return r


def desfa(nume, d):
    if nume.endswith('.zst'):
        d = subprocess.run(['zstd', '-dc'], input=d, capture_output=True, check=True).stdout
    return [(m, tarfile.open(fileobj=io.BytesIO(d)).extractfile(m.name).read() if m.isfile() else None) for m in tarfile.open(fileobj=io.BytesIO(d))]


def tar(randuri):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode='w', format=tarfile.GNU_FORMAT) as t:
        for nume, continut, mod in randuri:
            m = tarfile.TarInfo(nume)
            m.mode, m.mtime, m.uname, m.gname = mod, EPOCA, 'root', 'root'
            if continut is None:
                m.type = tarfile.DIRTYPE
                t.addfile(m)
            else:
                m.size = len(continut)
                t.addfile(m, io.BytesIO(continut))
    return b.getvalue()


def ar(perechi):
    r = b'!<arch>\n'
    for n, d in perechi:
        r += ('%-16s%-12d%-6d%-6d%-8s%-10d`\n' % (n, 0, 0, 0, '644', len(d))).encode() + d + (b'\n' if len(d) & 1 else b'')
    return r


def compilate(surse, lucru, nand):
    """{path: bytes of the .pyc}, by the function of the build"""
    sp = importlib.util.spec_from_file_location('hds_nand_mica', nand)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    shutil.rmtree(lucru, ignore_errors=True)
    for c, t in surse.items():
        os.makedirs(os.path.dirname(os.path.join(lucru, c)), exist_ok=True)
        with open(os.path.join(lucru, c), 'wb') as f:
            f.write(t)
        with open(os.path.join(lucru, c + 'c'), 'wb') as f:
            f.write(importlib.util.MAGIC_NUMBER + b'\0' * 12)
    if m.pyc_fara_coloane(lucru)['pyc_refacute'] != len(surse):
        sys.exit('OPRIT: nu toate fisierele s-au compilat')
    r = {}
    for c in surse:
        with open(os.path.join(lucru, c + 'c'), 'rb') as f:
            r[c] = f.read()
        if r[c][4:8] != b'\x01\0\0\0':
            sys.exit('OPRIT: %sc nu e UNCHECKED_HASH' % c)
    return r


# autoconf, as the build of the image installs tools/*.in; checked against the real roots (stari.json)
AUTOCONF = (('@bindir@', '/usr/bin'), ('@datarootdir@', '${prefix}/share'), ('@datadir@', '/usr/share'), ('@libdir@', '/usr/lib'), ('@sysconfdir@', '/etc'), ('@exec_prefix@', '/usr'),
            ('@prefix@', '/usr'))
# the recipe changes two rows of enigma2.sh on H8.2H SE (little internal memory)
VARIANTE_SH = {'h8se': ((b'HDS_KODI_INTERN_MIN_KB:-524288}', b'HDS_KODI_INTERN_MIN_KB:-32768}'), (b'HDS_KODI_INTERN_NOU_KB:-2097152}', b'HDS_KODI_INTERN_NOU_KB:-65536}'))}
FARA = ('FILES.md', 'tools/copie-setari-exceptii.json')          # not on the receiver
# started by their path, without a .pyc next to them
SCRIPTURI = ()


def tinta(c):
    """the path on the receiver of a file of the repository, or None"""
    if c in FARA or c.startswith('teste/') or '/teste/' in c or c.endswith('Makefile.am'):
        return None
    if c.startswith('lib/python/'):
        return PREFIX + c[len('lib/python/'):]
    if c in ('mytest.py', 'skin.py'):
        return PREFIX + c
    if c in ('tools/enigma2.sh.in', 'tools/hds-actualizare-intrerupta.py'):
        return 'usr/bin/' + os.path.basename(c).removesuffix('.in')
    sys.exit('OPRIT: corectura nu stie unde ajunge %s pe receptor' % c)


def instalat(c, b):
    """the bytes as the build installs them"""
    if b is not None and c.endswith('.in'):
        for x, y in AUTOCONF:
            b = b.replace(x.encode(), y.encode())
        if re.search(rb'@[A-Za-z_]+@', b):
            sys.exit('OPRIT: in %s a ramas o variabila a constructiei' % c)
    return b


def inlocuieste(b, schimbari):
    for x, y in schimbari:
        if b.count(x) != 1:
            sys.exit('OPRIT: randul variantei nu mai e in enigma2.sh: %r' % x)
        b = b.replace(x, y)
    return b


def confrunta(tabel, cale):
    """Every file read from the root of an image we gave is a state of the table; otherwise the correction would refuse that receiver"""
    with open(cale, encoding='utf-8') as f:
        im = json.load(f)['imagini']
    rele, bune = [], 0
    for k, i in sorted(im.items()):
        if i.get('necitita'):
            continue
        g = []
        for x in tabel['fisiere']:
            y = i['fisiere'].get(x['cale'])
            if y is None:
                if not x.get('lipsa') and x['nou'] is not None:
                    g.append(x['cale'] + ' lipseste')
                continue
            if y.get('invelis'):
                if i['fisiere'][x['cale'] + 'c'].get('amprenta') not in [s['amprenta'] for s in x['vechi']] + [(x['nou'] or {}).get('amprenta')]:
                    g.append(x['cale'] + 'c')
                continue
            s = [z.get('py') or z['suma'] for r in [x] + (x.get('variante') or []) for z in r['vechi'] + [r['nou'] or {'suma': ''}]]
            if y.get('sha256') not in s:
                g.append(x['cale'])
        bune += not g
        if g:
            rele.append('%s: %s' % (k, ', '.join(g[:4])))
    print('imagini citite, cu toate fisierele in stari cunoscute: %d%s' % (bune, ''.join('\n  RAU ' + r for r in rele)))
    if rele or not bune:
        sys.exit('OPRIT: corectura ar refuza receptoarele acestea')


def main(ipk, imagine, vechi, nou, nume, revizie, nand, iesire, altele='', stari='', *in_plus):
    vechi, nou = [git(imagine, 'rev-parse', x + '^{commit}').decode().strip() for x in (vechi, nou)]
    altele = [git(imagine, 'rev-parse', x + '^{commit}').decode().strip() for x in altele.split(',') if x]
    cai = {}
    for l in git(imagine, 'diff', '--no-renames', '--name-only', vechi, nou).decode().splitlines():
        if tinta(l):
            cai[l] = tinta(l)
    if not cai:
        sys.exit('OPRIT: nimic de corectat')

    def blob(c, f):
        r = subprocess.run(['git', '-C', imagine, 'show', c + ':' + f], capture_output=True)
        return instalat(f, r.stdout) if r.returncode == 0 else None
    suma = lambda b: hashlib.sha256(b).hexdigest()
    N = {f: blob(nou, f) for f in cai}
    V = {f: [b for b in dict.fromkeys(blob(c, f) for c in [vechi] + altele) if b is not None and b != N[f]] for f in cai}
    lipsa = {f: any(blob(c, f) is None for c in [vechi] + altele) for f in cai}
    e_py = {f for f in cai if f.endswith('.py') and cai[f].startswith(PREFIX) and f not in SCRIPTURI}
    cn = compilate({cai[f]: N[f] for f in e_py if N[f] is not None}, iesire + '.lucru/n', nand)
    amprenta = lambda b: importlib.util.source_hash(b).hex()
    for f in e_py:
        if N[f] is not None and cn[cai[f]][8:16].hex() != amprenta(N[f]):
            sys.exit('OPRIT: amprenta lui %s nu e cea a sursei' % f)
    # (path in the package, bytes, mode)
    randuri, fisiere = [], []
    for f in sorted(cai, key=cai.get):
        c, x = cai[f], {'cale': cai[f]}
        if lipsa[f] and N[f] is not None:
            x['lipsa'] = True
        if f in e_py:
            x['vechi'] = [{'py': suma(b), 'suma': suma(b), 'amprenta': amprenta(b)} for b in V[f]]
            x['nou'] = None if N[f] is None else {'py': suma(N[f]), 'amprenta': amprenta(N[f]), 'pyc': suma(cn[c])}
            if N[f] is not None:
                randuri += [(c, N[f], 0o644), (c + 'c', cn[c], 0o644)]
        else:
            mod = 0o755 if c.startswith('usr/bin/') else 0o644
            x['vechi'] = [{'suma': suma(b)} for b in V[f]]
            x['nou'] = None if N[f] is None else {'suma': suma(N[f]), 'mod': mod}
            if N[f] is not None:
                randuri.append((c, N[f], mod))
            if f == 'tools/enigma2.sh.in':
                x['variante'] = []
                for v, s in sorted(VARIANTE_SH.items()):
                    b = inlocuieste(N[f], s)
                    x['variante'].append({'sursa': c + '.' + v, 'nou': {'suma': suma(b), 'mod': mod}, 'vechi': [{'suma': suma(inlocuieste(o, s))} for o in V[f]]})
                    randuri.append((c + '.' + v, b, mod))
        fisiere.append(x)
    for r in in_plus:
        c, p = r.split('=', 1)
        x = [x for x in fisiere if x['cale'] == c and x.get('nou') and 'pyc' not in x['nou'] and not x.get('variante')]
        with open(p, 'rb') as f:
            s = {'suma': suma(f.read())}
        if len(x) != 1 or s in x[0]['vechi'] or s['suma'] == x[0]['nou']['suma']:
            sys.exit('OPRIT: starea in plus %s nu e a unui script din corectura, sau e deja stiuta' % c)
        x[0]['vechi'].append(s)
    tabel = {'format': 2, 'nume': nume, 'baza': nume.split('-')[0], 'imagine_veche': vechi, 'imagini_vechi': altele, 'imagine': nou, 'fisiere': fisiere}
    if stari:
        confrunta(tabel, stari)
    with open(ipk, 'rb') as f:
        m = membri(f.read())
    nc, control = next(((n, desfa(n, d)) for n, d in m if n.startswith('control.tar')))
    date = next(desfa(n, d) for n, d in m if n.startswith('data.tar'))
    versiune, rc = None, []
    for i, c in control:
        if c is not None and i.name == './control':
            t = c.decode().splitlines()
            v = next(x for x in t if x.startswith('Version: '))
            versiune = v.split(': ')[1].rsplit('-', 1)[0] + '-' + revizie
            c = '\n'.join('Version: ' + versiune if x == v else x for x in t).encode() + b'\n'
        if c is not None and i.name == './postinst':
            c = c.rstrip(b'\n') + b'\nif [ -z "$D" ]; then\n\t/usr/bin/python3 /usr/libexec/hds-corectura.py || :\nfi\n'
        rc.append((i.name, c, i.mode))
    if versiune is None or not any(n == './postinst' for n, _c, _m in rc):
        sys.exit('OPRIT: pachetul nu are control sau postinst')
    rd = {i.name: (c, i.mode) for i, c in date}
    k = './etc/init.d/hds-ceas-pornire'
    a = b'    start)\n'
    if rd[k][0].count(a) != 1:
        sys.exit('OPRIT: scriptul de pornire al pachetului s-a schimbat')
    rd[k] = (rd[k][0].replace(a, a + b'        # the small correction, before an update cut in the middle is finished; the usual place is before every start of the interface\n'
        b'        [ ! -x /usr/libexec/hds-corectura.sh ] || /usr/libexec/hds-corectura.sh --devreme\n'), rd[k][1])
    with open(os.path.join(AICI, 'hds-corectura.sh'), 'rb') as f:
        rd['./usr/libexec/hds-corectura.sh'] = (f.read().replace(b'\r\n', b'\n'), 0o755)
    with open(os.path.join(AICI, 'hds-corectura.py'), 'rb') as f:
        rd['./usr/libexec/hds-corectura.py'] = (f.read().replace(b'\r\n', b'\n'), 0o755)
    p = './usr/share/hdsatelit/corectura/'
    rd[p + 'tabel.json'] = (json.dumps(tabel, indent=1).encode() + b'\n', 0o644)
    for c, b, mod in randuri:
        rd[p + c + '.z'] = (zlib.compress(b, 9), 0o644)
    for n in list(rd):
        d = os.path.dirname(n)
        while d not in ('.', ''):
            rd.setdefault(d, (None, 0o755))
            d = os.path.dirname(d)
    td = tar([(n, rd[n][0], rd[n][1]) for n in sorted(rd)])
    zst = subprocess.run(['zstd', '-19', '-T1', '-c'], input=td, capture_output=True, check=True).stdout
    b = ar([('debian-binary', b'2.0\n'), ('control.tar.gz', gzip.compress(tar(rc), 9, mtime=0)), ('data.tar.zst', zst)])
    os.makedirs(iesire, exist_ok=True)
    f = os.path.join(iesire, 'hds-ceas-pornire_%s_all.ipk' % versiune)
    with open(f, 'wb') as g:
        g.write(b)
    with open(os.path.join(iesire, 'tabel.json'), 'wb') as g:
        g.write(rd[p + 'tabel.json'][0])
    shutil.rmtree(iesire + '.lucru', ignore_errors=True)
    print('%s: %d octeti, sha256 %s; %d fisiere, %d octeti pe receptor' % (os.path.basename(f), len(b), hashlib.sha256(b).hexdigest(), len(fisiere), sum(len(c) for c, _m in rd.values() if c)))


if __name__ == '__main__':
    main(*sys.argv[1:])
