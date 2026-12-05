"""NOV0512A (05.12.2026): enigma2-hdsatelit Novaler cu parseFont reparat, pentru feedul 0.8.0 a19, refacut din pachetele alfa
20261205 (e03891e4b1), fara bitbake (tiparul HOT0312A/fa_hot1.py).

De ce: pe Novaler Multibox (multibox, multiboxse, multiboxpro) Novaler Store e gol: pluginul producatorului cheama
skin.parseFont(s) cu un singur argument, iar skin.py din 0.8.0 (8247533ba, e03891e4b, 94b15ae0f) are `def parseFont(s, scale):`
(TypeError in firul downloadContent; AS414, AS466, AS471, AS475). Reparatia e cdab74013 (scala implicita identitate), pusa peste
alfa in ramura imaginii nov0512a-parsefont (64fc9a522 = e03891e4b + numai skin.py din cdab74013).

Ce face, pe fiecare din cele 3 masini (numai skin.py si skin.pyc; binarele, restul fisierelor, ordinea si drepturile raman octet
cu octet):
  - enigma2-hdsatelit: Version -> 0.8.0+git59+pf1+64fc9a5223-r6; in data: skin.py din 64fc9a522 si skin.pyc refacut ca
    hds-pyc-pornire.py din reteta (py -3.14, optimize=1, TIMESTAMP, dfile pe receptor, data comuna a pachetului; se verifica
    intai ca skin.pyc al alfei iese octet cu octet din skin.py al alfei); in control: preinst/postinst primesc blocul petice
    (nov_petice.py: peticele de mana de peste e03891e4b1 / 8247533bad raman peste actualizare), iar postinst si blocul
    repornirii complete (decodorul Dolby MULTI se incarca numai la pornirea receptorului: semnul SEMN_DRIVER_NOU al meniului);
  - enigma2-hdsatelit-oaweather-compat si enigma2-hdsatelit-youtube: NUMAI control (Version, Depends =, Replaces <<), datele
    neschimbate (ele cer enigma2-hdsatelit cu versiunea exacta).
Versiunea: peste ambele versiuni Novaler publicate (e03891e4b1, 8247533bad; „pf” > orice hash hex la acea pozitie) si sub
Actualizarea 6 (stratul r10 pune +git60+ in PKGV). Garda „actualizare intrerupta” din enigma2.sh taie la primul + si compara
0.8.0 cu imageversion, deci nu se declanseaza.

  py -3.14 -X utf8 fa_pf1.py <dosar candidat a18> <dosar iesire>
"""
import gzip
import hashlib
import io
import json
import os
import py_compile
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import compression.zstd as zstd

AICI = Path(__file__).resolve().parent
sys.path.insert(0, str(AICI))
sys.dont_write_bytecode = True
import nov_petice as NP  # noqa: E402

VECHE_BAZA = '0.8.0+git59+e03891e4b1'
NOUA = '0.8.0+git59+pf1+64fc9a5223'
REV = '-r6'
IMAGINE = r'D:\Programare\hdsatelit-image-uni3'
COMMIT_BAZA = 'e03891e4b149f603c54a59a5f95b1e77bb1b72cd'
COMMIT_NOU = '64fc9a5223703d6bffd7dcc89530948ee0e23758'
PY = './usr/lib/enigma2/python/'
SCHIMBATE = ['skin.py']
MARTORI = ['Components/HdsSunet.py']          # dovedesc ca baza e e03891e4b (8247533ba nu are MULTI in HdsSunet)
MASINI = ['multibox', 'multiboxpro', 'multiboxse']
PACHETE = ['enigma2-hdsatelit', 'enigma2-hdsatelit-oaweather-compat', 'enigma2-hdsatelit-youtube']
BAZA_DIR = AICI / 'baza-e03891e4b1'

assert NP.BAZA == VECHE_BAZA + REV


def git_show(commit, cale):
    return subprocess.run(['git', '-C', IMAGINE, 'show', '%s:%s' % (commit, cale)], check=True, capture_output=True).stdout


def ar_citeste(b):
    assert b[:8] == b'!<arch>\n'
    i, membri = 8, []
    while i < len(b):
        h = b[i:i + 60]
        nume = h[:16].decode().strip()
        marime = int(h[48:58])
        i += 60
        membri.append((nume, h, b[i:i + marime]))
        i += marime + (marime & 1)
    return membri


def ar_scrie(membri):
    """Acelasi antet ca originalul, numai marimea noua."""
    out = [b'!<arch>\n']
    for nume, h, date in membri:
        antet = h[:48] + ('%-10d' % len(date)).encode() + h[58:60]
        assert len(antet) == 60 and antet[:16] == h[:16]
        out.append(antet)
        out.append(date)
        if len(date) & 1:
            out.append(b'\n')
    return b''.join(out)


def _clona(m):
    c = tarfile.TarInfo(m.name)
    for k in ('mode', 'uid', 'gid', 'size', 'mtime', 'type', 'linkname', 'uname', 'gname', 'devmajor', 'devminor'):
        setattr(c, k, getattr(m, k))
    c.pax_headers = dict(m.pax_headers)
    return c


def tar_rescrie(date_tar, inlocuiri):
    """inlocuiri: {nume: octeti}. Restul membrilor: aceleasi campuri si octeti, aceeasi ordine."""
    vechi = tarfile.open(fileobj=io.BytesIO(date_tar))
    buf = io.BytesIO()
    nou = tarfile.open(fileobj=buf, mode='w', format=vechi.format)
    folosite = set()
    for m in vechi.getmembers():
        continut = vechi.extractfile(m).read() if m.isfile() else None
        if m.name in inlocuiri:
            continut = inlocuiri[m.name]
            folosite.add(m.name)
            m = _clona(m)
            m.size = len(continut)
        nou.addfile(m, io.BytesIO(continut) if continut is not None else None)
    assert folosite == set(inlocuiri), folosite
    nou.close()
    return buf.getvalue()


def gz(date, mtime):
    buf = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=buf, compresslevel=9, mtime=mtime) as g:
        g.write(date)
    return buf.getvalue()


def control_nou(control_gz, asteptate, petice=None):
    """Version (si Depends =, Replaces << la subpachete) -> NOUA; la pachetul principal blocul petice in preinst/postinst."""
    gz_mtime = int.from_bytes(control_gz[4:8], 'little')
    t = tarfile.open(fileobj=io.BytesIO(control_gz))
    c = t.extractfile('./control').read().decode('utf-8')
    n = c.count(VECHE_BAZA + REV)
    assert n == asteptate, (n, asteptate)
    c2 = c.replace(VECHE_BAZA + REV, NOUA + REV)
    assert ('\nVersion: %s%s\n' % (NOUA, REV)) in ('\n' + c2)
    inloc = {'./control': c2.encode('utf-8')}
    for m in t.getmembers():
        if m.isfile() and m.name != './control':
            assert VECHE_BAZA.encode() not in t.extractfile(m).read(), m.name
    if petice:
        pre, post = petice
        for nume, b in (('./preinst', pre), ('./postinst', post)):
            vechi = t.extractfile(nume).read().decode('utf-8')
            inloc[nume] = NP.insereaza(vechi, b).encode('utf-8')
    return gz(tar_rescrie(gzip.decompress(control_gz), inloc), gz_mtime), c2


def pyc(sursa, cale_receptor, epoca):
    with tempfile.TemporaryDirectory(prefix='nov0512a-pyc-') as d:
        p = os.path.join(d, os.path.basename(cale_receptor))
        with open(p, 'wb') as f:
            f.write(sursa)
        os.utime(p, (epoca, epoca))
        py_compile.compile(p, cfile=p + 'c', dfile=cale_receptor, doraise=True, optimize=1,
                           invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        return open(p + 'c', 'rb').read()


def sume(b):
    return {'marime': len(b), 'md5': hashlib.md5(b).hexdigest(), 'sha256': hashlib.sha256(b).hexdigest()}


def verifica_date(vechi_b, nou_b, inloc):
    v = tarfile.open(fileobj=io.BytesIO(vechi_b))
    n = tarfile.open(fileobj=io.BytesIO(nou_b))
    vm, nm = v.getmembers(), n.getmembers()
    assert [m.name for m in vm] == [m.name for m in nm], 'ordinea membrilor'
    nd = {m.name: m for m in nm}
    for m in vm:
        x = nd[m.name]
        for k in ('mode', 'uid', 'gid', 'mtime', 'type', 'linkname', 'uname', 'gname'):
            assert getattr(m, k) == getattr(x, k), (m.name, k)
        if m.isfile():
            a = v.extractfile(m).read()
            b = n.extractfile(x).read()
            if m.name in inloc:
                assert b == inloc[m.name] and a != b, m.name
            else:
                assert a == b, m.name


def fa_principal(ipk, surse_noi, petice):
    membri = ar_citeste(ipk)
    assert [m[0] for m in membri] == ['debian-binary/', 'control.tar.gz/', 'data.tar.zst/'], [m[0] for m in membri]
    ctrl, text_control = control_nou(membri[1][2], 1, petice)
    date = zstd.decompress(membri[2][2])
    vechi = tarfile.open(fileobj=io.BytesIO(date))
    dupa_nume = {m.name: m for m in vechi.getmembers()}
    for cale in MARTORI:
        assert vechi.extractfile(dupa_nume[PY + cale]).read() == git_show(COMMIT_BAZA, 'lib/python/' + cale), 'baza nu e e03891e4b: ' + cale
    inloc = {}
    for cale in SCHIMBATE:
        m = dupa_nume[PY + cale]
        epoca = m.mtime
        assert vechi.extractfile(m).read() == git_show(COMMIT_BAZA, cale), cale
        vechi_pyc = vechi.extractfile(dupa_nume[PY + cale + 'c']).read()
        assert dupa_nume[PY + cale + 'c'].mtime == epoca
        assert pyc(git_show(COMMIT_BAZA, cale), '/' + (PY + cale)[2:], epoca) == vechi_pyc, 'pyc alfa nereprodus: ' + cale
        inloc[PY + cale] = surse_noi[cale]
        inloc[PY + cale + 'c'] = pyc(surse_noi[cale], '/' + (PY + cale)[2:], epoca)
    date_noi = tar_rescrie(date, inloc)
    verifica_date(date, date_noi, inloc)
    # aceiasi parametri ai cadrului ca la HOT0312A (nivelul 3 al OE, fereastra 2 MiB, suma de control, fara marimea in antet)
    comp = zstd.compress(date_noi, options={zstd.CompressionParameter.compression_level: 3,
                                            zstd.CompressionParameter.window_log: 21,
                                            zstd.CompressionParameter.checksum_flag: 1,
                                            zstd.CompressionParameter.content_size_flag: 0,
                                            zstd.CompressionParameter.nb_workers: 8})
    assert zstd.decompress(comp) == date_noi
    nou = ar_scrie([membri[0], (membri[1][0], membri[1][1], ctrl), (membri[2][0], membri[2][1], comp)])
    return nou, text_control


def fa_subpachet(ipk):
    membri = ar_citeste(ipk)
    assert [m[0] for m in membri] == ['debian-binary/', 'control.tar.gz/', 'data.tar.zst/']
    ctrl, text_control = control_nou(membri[1][2], 3)
    for rand in ('Depends: enigma2-hdsatelit (= %s%s)' % (NOUA, REV), 'Replaces: enigma2-hdsatelit (<< %s%s)' % (NOUA, REV)):
        assert ('\n' + rand + '\n') in ('\n' + text_control), rand
    return ar_scrie([membri[0], (membri[1][0], membri[1][1], ctrl), membri[2]]), text_control


def main(candidat, iesire):
    candidat, iesire = Path(candidat), Path(iesire)
    if iesire.exists():
        raise SystemExit('OPRIT: %s exista deja' % iesire)
    stare = json.loads((candidat / 'stare.json').read_bytes())
    assert stare['baza'] == '0.8.0' and stare['actualizare'] == 18
    vechi_e2 = {r['arhitectura']: r for r in stare['pachete'] if r['nume'] == 'enigma2-hdsatelit' and r['arhitectura'] in MASINI}
    assert sorted(vechi_e2) == MASINI and all(r['versiune'] == NP.VECHE for r in vechi_e2.values())
    sursa_noua = git_show(COMMIT_NOU, 'skin.py')
    assert subprocess.run(['git', '-C', IMAGINE, 'diff', '--name-only', COMMIT_BAZA, COMMIT_NOU], check=True, capture_output=True,
                          text=True).stdout.split() == ['skin.py']
    assert b'def parseFont(s, scale=((1, 1), (1, 1))):' in sursa_noua and sursa_noua == git_show('cdab74013', 'skin.py')
    surse_noi = {'skin.py': sursa_noua}
    sume_baza = dict(l.split('  ', 1)[::-1] for l in (BAZA_DIR / 'SHA256SUMS').read_text().splitlines())
    manifest = {'veche_baza': VECHE_BAZA + REV, 'veche_a5': NP.VECHE, 'noua': NOUA + REV, 'commit_baza': COMMIT_BAZA,
                'commit_nou': COMMIT_NOU, 'unealta_sha256': NP.sha(__file__), 'nov_petice_sha256': NP.sha(NP.__file__),
                'pachete': []}
    for arh in MASINI:
        a5 = vechi_e2[arh]
        a5_ipk = candidat / arh / a5['fisier']
        assert NP.sha(a5_ipk) == a5['sha256'] and NP.control_versiune(a5_ipk) == NP.VECHE
        for nume in PACHETE:
            fisier_vechi = '%s_%s%s_%s.ipk' % (nume, VECHE_BAZA, REV, arh)
            src = BAZA_DIR / arh / fisier_vechi
            b = src.read_bytes()
            assert hashlib.sha256(b).hexdigest() == sume_baza[arh + '/' + fisier_vechi], src
            if nume == 'enigma2-hdsatelit':
                assert NP.control_versiune(src) == NP.BAZA
                tab = NP.tabel(NP.fisiere(src), NP.fisiere(a5_ipk))
                petice = (NP.bloc(NP.PREINST, tab), NP.bloc(NP.POSTINST) + NP.bloc_repornire())
                nou, ctrl = fa_principal(b, surse_noi, petice)
                extra = {'randuri_tabel': tab.count('\n') + 1, 'randuri_a5': sum(1 for r in tab.splitlines() if r.startswith('A\t')),
                         'preinst_bloc_sha256': NP.sha_text(petice[0]), 'postinst_bloc_sha256': NP.sha_text(petice[1]),
                         'repornire_bloc_sha256': NP.sha_text(NP.bloc_repornire()),
                         'a5_ipk': str(a5_ipk), 'a5_sha256': a5['sha256']}
            else:
                nou, ctrl = fa_subpachet(b)
                extra = {}
            fisier = fisier_vechi.replace(VECHE_BAZA + REV, NOUA + REV)
            assert fisier != fisier_vechi
            (iesire / arh).mkdir(parents=True, exist_ok=True)
            (iesire / arh / fisier).write_bytes(nou)
            manifest['pachete'].append(dict(nume=nume, arhitectura=arh, fisier=fisier, vechi=fisier_vechi,
                                            vechi_sha256=hashlib.sha256(b).hexdigest(), versiune=NOUA + REV, control=ctrl,
                                            **sume(nou), **extra))
            print(arh, nume, len(b), '->', len(nou), flush=True)
    (iesire / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    print('gata', len(manifest['pachete']))


if __name__ == '__main__':
    assert sys.version_info[:2] == (3, 14)
    main(*sys.argv[1:])
