# PUB2112A (22.12.2026): copy for 0.8.2 of PCF1812A/pregateste_build.py: the pair on pcu2112a / pcu2112a-strat, version 0.8.2, own logs. The rest unchanged.
# PCF1812A (18.12.2026): copy of PCW1712A/pregateste_build.py for the final PC tree hdsatelit-image-pcf1812a; default BAZA c841a5bb2e
# (the source of Windows "ad"); the Makefiles that point to hdsatelit-image-pcw1712a are moved to hdsatelit-image-pcf1812a.
# PCW1712A (copie din PCP1312A/pregateste_build.py; arborele PC nou hdsatelit-image-pcw1712a, BAZA implicita 0fb9cccd43 = constructia „ab”)
# PCP1312A: aduce copia de compilare Windows ($HDS_RADACINA/tools/win-build/pcp1312a/e2, copiata din wun1312a = sursa 221bba19f)
# la arborele imaginii PC (implicit $HDS_RADACINA/hdsatelit-image-pcp1312a): copiaza sursele C/C++ schimbate fata de BAZA,
# cu redenumirile copiei Windows (python.h -> hdspython.h, sdl.h -> hdssdl.h), si muta caile din Makefile pe arborele nou.
# Folosire: py -3.12 pregateste_build.py [BAZA] (BAZA = comiterea din care e copia e2; dupa o constructie, comiterea ei)
import re, subprocess, sys
from pathlib import Path
I = Path('$HDS_RADACINA/hdsatelit-image-pub2112a-pc')
B = Path('$HDS_RADACINA/tools/win-build/pcp1312a/e2')
baza = sys.argv[1] if len(sys.argv) > 1 else 'c841a5bb2e'
changed = subprocess.check_output(['git', '-C', str(I), 'diff', '--name-only', baza, 'HEAD'], text=True).splitlines()
names = [n for n in changed if n.endswith(('.cpp', '.h', '.c', '.i')) and (I / n).is_file() and not n.startswith('win/')]
scrise = []
for n in names:
    rel = n
    if n == 'lib/python/python.h':
        rel = 'lib/python/hdspython.h'
    if n == 'lib/gdi/sdl.h':
        rel = 'lib/gdi/hdssdl.h'
    target = B / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    text = (I / n).read_bytes().decode('utf-8', 'surrogateescape').replace('\r\n', '\n')
    text = (text.replace('lib/python/python.h', 'lib/python/hdspython.h').replace('"python.h"', '"hdspython.h"')
            .replace('lib/gdi/sdl.h', 'lib/gdi/hdssdl.h').replace('"sdl.h"', '"hdssdl.h"'))
    if n.startswith('lib/dvb_ci'):
        text = re.sub(r'\bUINT32\b', 'HDS_UINT32', text)
    octeti = text.encode('utf-8', 'surrogateescape')
    if not (target.is_file() and target.read_bytes() == octeti):  # an unchanged file keeps its date: make compiles only what changed
        target.write_bytes(octeti)
        scrise.append(n)
# Makefile.am/configure.ac pentru evidenta (Makefile nu se regenereaza: make -o Makefile)
for n in changed:
    if n.endswith(('Makefile.am',)) or n == 'configure.ac':
        (B / n).parent.mkdir(parents=True, exist_ok=True)
        (B / n).write_bytes((I / n).read_bytes())
vechi = ('win-build/wun1212a/', 'win-build/wcs1212b/', 'win-build/wun1312a/',
         'hdsatelit-image-wun1212a/', 'hdsatelit-image-wcs1212b/', 'hdsatelit-image-wun1312a/', 'hdsatelit-image-pcp1312a/', 'hdsatelit-image-pcw1712a/', 'hdsatelit-image-pcf1812a/')
for p in B.rglob('*'):
    if p.is_file() and (p.name in ('Makefile', 'config.status') or p.suffix in ('.la', '.pc')):
        try:
            text = p.read_text(encoding='utf-8')
        except UnicodeError:
            continue
        new = text
        for v in vechi:
            new = new.replace(v, 'hdsatelit-image-pub2112a-pc/' if v.startswith('hdsatelit-image-') else 'win-build/pcp1312a/')
        if new != text:
            p.write_text(new, encoding='utf-8', newline='\n')
# The Makefile is not made again (see above), so a source file that is new in Makefile.am is missing at the link. It gets the rows of a
# sibling of the same library, with its name instead. 22.12.2026: hdscoadasubtitrari.cpp, "undefined reference to vtable for eHdsCoadaDemux".
NOI = {'lib/dvb/hdscoadasubtitrari.cpp': 'hdspazademux'}
mk = B / 'Makefile'
t = mk.read_text(encoding='utf-8')
for n, frate in NOI.items():
    nou = Path(n).stem
    if nou in t:
        continue
    am = (I / n).parent / 'Makefile.am'
    assert Path(n).name in am.read_text(encoding='utf-8') and frate + '.cpp' in t, n
    r, i, l = [], 0, t.split('\n')
    while i < len(l):
        bloc = [l[i]]
        if frate in l[i] and re.match(r'\S+:', l[i]):  # a rule: its head, the rows that go on, its commands
            while l[i].endswith('\\') or (i + 1 < len(l) and l[i + 1].startswith('\t')):
                i += 1
                bloc.append(l[i])
            r += bloc + [x.replace(frate, nou) for x in bloc]
        elif frate + '.h' in l[i]:
            r += bloc
        elif re.match(r'include .*%s' % frate, l[i]):
            r += bloc + [l[i].replace(frate, nou)]
        else:  # a list: only the word
            r.append(re.sub(r'(\S*%s\S*)' % frate, lambda m: m[1] + ' ' + m[1].replace(frate, nou), l[i]))
        i += 1
    t = '\n'.join(r)
    mk.write_text(t, encoding='utf-8', newline='\n')
    po = B / 'lib/dvb/.deps' / ('libenigma_dvb_a-%s.Po' % nou)
    if not po.exists():
        po.write_text('# dummy\n')
    print('adaugat in Makefile:', n)
# Makefile.am names that the Makefile of the copy does not have: to look at (receiver-only ones are normal)
import re as _re
am = set(x for f in subprocess.check_output(['git', '-C', str(I), 'ls-files', '*Makefile.am'], text=True).split() for x in _re.findall(r'[\w/]+/[\w]+\.(?:cpp|c)\b', (I / f).read_text(encoding='utf-8')))
print('in Makefile.am, nu in Makefile:', ' '.join(sorted(x for x in am if Path(x).name not in t)))
print('baza', baza, 'surse C/C++ sincronizate:', len(names), 'schimbate acum:', len(scrise))
for n in names:
    print(' ', n)
