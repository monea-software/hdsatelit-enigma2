# -*- coding: utf-8 -*-
# WIN1112C: probe pentru stickurile pe Windows (Components/HdsPornirePC.py, ramura Windows). Ruleaza pe Windows cu Python 3:
#   py -3.12 teste/test_win1112c_stick.py
# Nu scrie pe niciun disc adevarat: discurile vin dintr-un `ruleaza` fals, scrierea merge pe un FISIER (proba=True, fara administrator).
import hashlib
import os
import sys
import tempfile
import zipfile

AICI = os.path.dirname(os.path.abspath(__file__))
spec_path = os.path.join(AICI, '..', 'lib', 'python', 'Components', 'HdsPornirePC.py')
ns = {'__name__': 'HdsPornirePC'}
exec(compile(open(spec_path, encoding='utf-8').read(), spec_path, 'exec'), ns)
P = type('P', (), ns)
ok = True


def verifica(nume, cond, detalii=''):
    global ok
    print('%-70s %s %s' % (nume, 'OK' if cond else 'ESEC', detalii))
    ok = ok and bool(cond)


JSON = ('[{"Number":0,"FriendlyName":"Samsung SSD","Size":1000204886016,"BusType":"NVMe","IsSystem":true,"IsBoot":true},'
        '{"Number":1,"FriendlyName":"Backup HDD","Size":4000787030016,"BusType":"SATA","IsSystem":false,"IsBoot":false},'
        '{"Number":2,"FriendlyName":"SanDisk Ultra","Size":31914983424,"BusType":"USB","IsSystem":false,"IsBoot":false},'
        '{"Number":3,"FriendlyName":"USB Boot","Size":16000000000,"BusType":"USB","IsSystem":true,"IsBoot":true}]')
fals = lambda cmd, timeout=60, intrare=None: (0, JSON)
discuri = P.stickuri_windows(fals)
verifica('lista stickurilor: doar USB care nu poarta sistemul (1 din 4)', [d['numar'] for d in discuri] == [2], discuri)
verifica('dev = \\\\.\\PhysicalDrive2', discuri and discuri[0]['dev'] == '\\\\.\\PhysicalDrive2')
verifica('un singur disc vine ca obiect, nu lista', len(P.parseaza_discuri_windows('{"Number":5,"FriendlyName":"x","Size":8000000000,"BusType":"USB"}')) == 1)
verifica('regula pe numele discului valid', P.RE_DISC_WIN.match(discuri[0]['dev']).group(1) == '2')
verifica('text gresit = lista goala', P.parseaza_discuri_windows('nu e json') == [])
dp = P.script_diskpart(2, '', 32000)
verifica('diskpart: curata discul ales, FAT32 HDSUPDATE, 32 GB', 'select disk 2' in dp and 'clean' in dp and 'fs=fat32' in dp and 'label=HDSUPDATE' in dp and 'size=32000' in dp)
# stick de receptor: arhiva extrasa intr-un dosar
d = tempfile.mkdtemp(prefix='hds-w1112c-')
z = os.path.join(d, 'imagine.zip')
with zipfile.ZipFile(z, 'w') as f:
    f.writestr('vuplus/duo4k/rootfs.tar.bz2', b'x' * 5000)
    f.writestr('vuplus/duo4k/kernel_auto.bin', b'y' * 1000)
tinta = os.path.join(d, 'stick')
os.makedirs(tinta)
r = P.scrie_stick_receptor_windows({'numar': 2, 'dev': discuri[0]['dev']}, z, fals, dosar_tinta=tinta)
verifica('stick receptor: arhiva se extrage cu dosarele', r[0] and os.path.getsize(os.path.join(tinta, 'vuplus', 'duo4k', 'kernel_auto.bin')) == 1000, r)
verifica('arhiva nevalida e refuzata', not P.scrie_stick_receptor_windows({'numar': 2, 'dev': 'x'}, os.path.join(d, 'nu.zip'), fals, dosar_tinta=tinta)[0])
# HD Satelit OS: scrierea pe un FISIER cu ajutorul PowerShell (fara administrator in proba), dimensiune nealiniata la 512
src = os.path.join(d, 'os.img')
with open(src, 'wb') as f:
    for i in range(3):
        f.write(os.urandom(4 * 1024 * 1024))
    f.write(os.urandom(777))
tint = os.path.join(d, 'disc.bin')
prog = []
r = P.scrie_imagine_windows(src, tint, progres=lambda a, b: prog.append(a), proba=True)
verifica('scriere + citire inapoi cu sume (ajutor PowerShell, fisier tinta)', r[0], r)
a = hashlib.sha256(open(src, 'rb').read()).hexdigest()
b = hashlib.sha256(open(tint, 'rb').read()[:os.path.getsize(src)]).hexdigest()
verifica('continutul tintei = imaginea (cu completare la 512)', a == b and os.path.getsize(tint) % 512 == 0, os.path.getsize(tint))
verifica('progresul a fost raportat', prog and prog[-1] == os.path.getsize(src))
# xz
import lzma
sx = os.path.join(d, 'os.img.xz')
with lzma.open(sx, 'wb') as f:
    f.write(open(src, 'rb').read())
tint2 = os.path.join(d, 'disc2.bin')
r = P.scrie_imagine_windows(sx, tint2, proba=True)
verifica('imaginea .xz se dezarhiveaza in drum si se scrie', r[0] and open(tint2, 'rb').read()[:os.path.getsize(src)] == open(src, 'rb').read(), r)
# codul de iesire al comenzii elevate se intoarce (proba fara administrator: comanda iese cu 3)
rc, _o = P._elevat("exit 3", None, 60, True)
verifica('comanda elevata care esueaza intoarce codul ei (3), nu 0', rc == 3, rc)
rc, _o = P._elevat("exit 0", None, 60, True)
verifica('comanda elevata reusita intoarce 0', rc == 0, rc)
sys.exit(0 if ok else 1)
