# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""PYC1412A (14.12.2026): niciun modul Python al imaginii nu se mai compileaza pe receptor la pornire.

Python-ul imaginii (peticul OE-Alliance use-legacy-path-for-pycs) tine compilatul langa sursa: X.py -> X.pyc, validat
dupa data si marimea sursei scrise in antet. Pachetele il fac cu data din pachet (hds-pyc-pornire.py, SOURCE_DATE_EPOCH),
dar reproducible_final_image_task (image.bbclass) pune apoi pe TOATE fisierele radacinii REPRODUCIBLE_TIMESTAMP_ROOTFS
(2018-03-09): in 0.8.1 canar (zgemmah82hplus, sf8008) 1368 din 1386 de module enigma2 aveau antetul nepotrivit si se
compilau din sursa la primul import pe receptor, iar 18 (HdsTunerRetea, HdsRuteVechi) nu aveau deloc compilat.

Aici, dupa reproducible_final_image_task, fiecare X.py din usr/lib/enigma2/python si usr/lib/python3.* primeste un X.pyc
cu antetul potrivit sursei asa cum intra in imagine (data si marimea din radacina). Codul compilat al pachetului ramane
octet cu octet (fara coloane, optimize, compactarea): se schimba numai antetul (16 octeti), si numai cand codul corespunde
sursei (marimea din antetul cu data, sau hash-ul din antetul cu hash, egale cu ale sursei). Ce lipseste sau nu corespunde
se compileaza aici. Validarea ramane cea dupa data, deci o sursa inlocuita pe receptor (o tema instalata cu
--force-overwrite peste un Converter al imaginii, un petic de asistenta) se recompileaza singura, ca inainte; un .pyc
UNCHECKED_HASH al carui hash e al sursei (pachete Python) ramane asa. Ruleaza numai cu un Python de aceeasi versiune ca
al receptorului (acelasi numar magic).

Folosire: python3 [-X no_debug_ranges] hds-pyc-imagine.py RADACINA VERSIUNE [--verifica]
  --verifica: nu schimba nimic; iese cu 1 daca ramane vreo sursa pe care Python ar compila-o la import.
"""
import importlib.util
import os
import py_compile
import stat
import sys

UNCHECKED = 1  # PEP 552: bitul 0 = hash, bitul 1 = verifica sursa
CHECKED = 3


def dosare(radacina):
    lib = os.path.join(radacina, 'usr', 'lib')
    rez = [os.path.join(lib, 'enigma2', 'python')]
    if os.path.isdir(lib):
        rez += [os.path.join(lib, d) for d in sorted(os.listdir(lib)) if d.startswith('python3')]
    return [d for d in rez if os.path.isdir(d) and not os.path.islink(d)]


def surse(radacina):
    for baza in dosare(radacina):
        for d, ds, fs in os.walk(baza):
            ds[:] = sorted(x for x in ds if x != '__pycache__')
            for f in sorted(fs):
                if f.endswith('.py'):
                    p = os.path.join(d, f)
                    if not os.path.islink(p) and os.path.isfile(p):
                        yield p


def antet_data(sursa):
    st = os.stat(sursa)
    return (int(st.st_mtime) & 0xFFFFFFFF).to_bytes(4, 'little') + (st.st_size & 0xFFFFFFFF).to_bytes(4, 'little')


# FIN1412A (15.12.2026): pe variantele cu tot sistemul in memoria interna (DM500HD/DM800SE nand-mica, Vu+ Solo B)
# hds-nand-mica.py fara-py (in do_rootfs, deci INAINTEA acestui pas din do_image) inlocuieste X.py cu un cap de 8 randuri
# care ruleaza X.pyc (UNCHECKED_HASH, programul adevarat). Hash-ul capului nu e al .pyc-ului, deci fara regula de mai jos
# capul se compila PESTE X.pyc si fiecare modul se rula pe sine (poarta smoke a dm500hd-nand 0.8.1, 15.12 05:13).
# Perechea cap + .pyc UNCHECKED_HASH e deja „nimic de compilat pe receptor”: se lasa neatinsa.
CAP_SEMNE = (b'import marshal as _hds_m\n', b'exec(_hds_c, globals())\n')


def e_cap(sursa):
    if os.path.getsize(sursa) > 2048:
        return False
    with open(sursa, 'rb') as h:
        date = h.read()
    return all(s in date for s in CAP_SEMNE)


def stare(sursa):
    """'bun' (Python il ia fara compilare), 'antet' (codul corespunde sursei, antetul de refacut), 'compileaza',
    'cap-rau' (capul nand-mica fara .pyc UNCHECKED_HASH alaturi: nu se compileaza capul peste program)"""
    pyc = sursa + 'c'
    cap = e_cap(sursa)
    if os.path.islink(pyc) or not os.path.isfile(pyc):
        return 'cap-rau' if cap else 'compileaza'
    with open(pyc, 'rb') as h:
        antet = h.read(16)
    if len(antet) != 16 or antet[:4] != importlib.util.MAGIC_NUMBER:
        return 'cap-rau' if cap else 'compileaza'
    flags = int.from_bytes(antet[4:8], 'little')
    if cap:
        return 'bun' if flags == UNCHECKED else 'cap-rau'
    if flags == 0:
        if antet[8:16] == antet_data(sursa):
            return 'bun'
        if int.from_bytes(antet[12:16], 'little') == os.stat(sursa).st_size & 0xFFFFFFFF:
            return 'antet'
        return 'compileaza'
    if flags in (UNCHECKED, CHECKED):
        with open(sursa, 'rb') as h:
            potrivit = antet[8:16] == importlib.util.source_hash(h.read())
        if not potrivit:
            return 'compileaza'
        return 'bun' if flags == UNCHECKED else 'antet'
    return 'compileaza'


def scrie_atomic(cale, date, model):
    st = os.stat(model)
    tmp = cale + '.hds-pyc-tmp'
    with open(tmp, 'wb') as h:
        h.write(date)
    os.chmod(tmp, stat.S_IMODE(st.st_mode) & 0o666)
    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.replace(tmp, cale)


def pregateste(radacina, versiune):
    actuala = '%d.%d' % sys.version_info[:2]
    if actuala != versiune:
        raise SystemExit('hds-pyc-imagine: Python nativ %s, imaginea cere %s' % (actuala, versiune))
    numar = {'bun': 0, 'antet': 0, 'compilat': 0, 'sarit-sintaxa': 0}
    sarite = []
    for sursa in surse(radacina):
        fel = stare(sursa)
        pyc = sursa + 'c'
        if fel == 'cap-rau':
            raise SystemExit('hds-pyc-imagine: capul nand-mica fara .pyc UNCHECKED_HASH alaturi: /%s'
                             % os.path.relpath(sursa, radacina).replace(os.sep, '/'))
        if fel == 'bun':
            numar['bun'] += 1
        elif fel == 'antet':
            with open(pyc, 'rb') as h:
                vechi = h.read()
            scrie_atomic(pyc, vechi[:4] + b'\0\0\0\0' + antet_data(sursa) + vechi[16:], pyc)
            numar['antet'] += 1
        else:
            tinta = '/' + os.path.relpath(sursa, radacina).replace(os.sep, '/')
            nou = pyc + '.hds-pyc-nou'
            try:
                py_compile.compile(sursa, cfile=nou, dfile=tinta, doraise=True, optimize=1,
                    invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
            except py_compile.PyCompileError:
                # surse Python 2 sau stricate din pluginuri straine: nici pe receptor nu se pot compila
                numar['sarit-sintaxa'] += 1
                sarite.append(tinta)
                continue
            with open(nou, 'rb') as h:
                date = h.read()
            os.unlink(nou)
            scrie_atomic(pyc, date, sursa)
            numar['compilat'] += 1
    print('[hds-pyc-imagine] %s; Python %s' % (', '.join('%s %d' % kv for kv in numar.items()), sys.version.split()[0]))
    for s in sarite[:20]:
        print('[hds-pyc-imagine] sarit (nu se compileaza): %s' % s)
    return numar


def verifica(radacina):
    rele = []
    for sursa in surse(radacina):
        fel = stare(sursa)
        if fel == 'compileaza':
            try:
                with open(sursa, 'rb') as h:
                    compile(h.read(), sursa, 'exec', dont_inherit=True)
            except (SyntaxError, ValueError):
                continue  # nici pe receptor nu se compileaza (Python 2 / stricat): nu e cost la pornire
        if fel != 'bun':
            rele.append('%s %s' % (fel, '/' + os.path.relpath(sursa, radacina).replace(os.sep, '/')))
    print('[hds-pyc-imagine] verificare: %d surse pe care Python le-ar compila la import' % len(rele))
    for r in rele[:20]:
        print('  ' + r)
    return rele


if __name__ == '__main__':
    a = sys.argv[1:]
    if '--verifica' in a:
        a.remove('--verifica')
        sys.exit(1 if verifica(a[0]) else 0)
    pregateste(a[0], a[1])
