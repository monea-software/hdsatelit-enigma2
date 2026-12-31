# PUB2112A (22.12.2026): unchanged copy of PCF1812A/sincronizeaza_date.py (run on $HDS_RADACINA/hdsatelit-image-pub2112a-pc).
# PCF1812A (18.12.2026): unchanged copy of PCW1712A/sincronizeaza_date.py, run on the tree hdsatelit-image-pcf1812a.
# PCW1712A 17.12.2026: sync_python.sh (unelte/win) copiaza in vroot numai .py, setup.xml si menu.xml; datele noi sau schimbate din data/
# (de pilda pictogramele data/hds-aplicatii ale UNR1612A si keymap.xml) nu ajungeau in HD Satelit Windows. Aici: fiecare fisier ne-.py
# schimbat in data/ si lib/python/ fata de BAZA (implicit inghetarea 0.8.1 2d9fcbc365) se copiaza din arborele PC in vroot
# (data/X -> usr/share/enigma2/X, lib/python/X -> usr/lib/enigma2/python/X); Makefile.am si fisierele sterse se sar.
# Folosire: py -3.12 sincronizeaza_date.py <arbore imagine> <vroot> [BAZA]
import shutil, subprocess, sys
from pathlib import Path
I, V = Path(sys.argv[1]), Path(sys.argv[2])
baza = sys.argv[3] if len(sys.argv) > 3 else '2d9fcbc365'
ch = subprocess.check_output(['git', '-C', str(I), 'diff', '--name-status', '--no-renames', baza, 'HEAD', '--', 'data', 'lib/python'],
                             text=True).splitlines()
n = 0
for l in ch:
    st, f = l.split('\t')[0], l.split('\t')[-1]
    if st.startswith('D') or f.endswith(('.py', 'Makefile.am')):
        continue
    t = V / 'usr/share/enigma2' / f[5:] if f.startswith('data/') else V / 'usr/lib/enigma2/python' / f[11:]
    t.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(I / f, t)
    n += 1
    print('  ', f)
print('sincronizeaza_date: %d fisiere de date copiate in vroot (baza %s)' % (n, baza))
