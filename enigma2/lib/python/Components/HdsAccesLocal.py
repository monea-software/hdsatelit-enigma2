# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Potrivirea contului local, inclusiv inainte de Enigma2. Numai biblioteca standard.

Nu publica nume de conturi, cititoare, adrese sau continutul fisierelor. Schimba
numai legatura locala DVB API, grupurile ei, asteptarea cititoarelor absente,
pastrarea integrala a cuvintelor ICAM si, numai la cerere, verificarea ciclului
cheii din sectiunea [cache].

Verificarea ciclului cheii (config.misc.hds_acces_ciclu_cheii, Nu din fabrica):
pe Da, in [cache] din <modul>.conf se pun cheile lipsa cwcycle_check_enable = 1,
cwcycle_check_caid = <CAID-urile alese> si cwcycle_onbad = 1 (numele din cache_opts,
ncam-config-global.c si oscam-config-global.c). Modulul citeste comentariu numai
randul care incepe cu „#”, deci ce a pus imaginea nu se insemneaza in fisier, ci
in .hds-ciclu-<modul>.json alaturat: cheile adaugate cu valoarea lor si CAID-urile
adaugate la lista utilizatorului (numai numere si nume de chei). La fiecare pornire
se scoate intai numai ce a pus imaginea si a ramas cum l-a pus (cheie si valoare,
deci si dupa o rescriere din interfata web a modulului), apoi, pe Da, se pune iar
ce lipseste. Cheile scrise de utilizator raman: nu se dubleaza si nu se sterg; o
cwcycle_check_enable a lui care nu e pornita opreste orice adaugare.
La NCam (pachetul r8, peticul cwcycle-lg-alta-linie) se pune si cwcycle_onbad_lg = 1:
o cheie marcata lg (facuta de card) cu ciclul rupt e aruncata si ea cand alta linie
raspunde la aceeasi cerere. Numai cand aruncarea e pornita (cwcycle_onbad pus de
imagine sau al utilizatorului diferit de 0); un NCam mai vechi doar scrie in jurnal
ca nu cunoaste cheia. OSCam nu o primeste.

Panoul web pe un port liber (OSP0412A, config.misc.hds_acces_panou_port_liber, Da din
fabrica): httpport din [webif] care cade pe un port al receptorului sau al unei extensii
pornite (OpenWebif) trece pe primul port liber de la PANOU_PORT. Cititorul intern
(config.misc.hds_acces_cititor_intern, Da din fabrica): un [reader] protocol = internal
pentru fiecare /dev/sciN fara cititor, o singura data. Amandoua merg si cu potrivirea
automata oprita; amanuntele la _panou_si_cititor.
"""
import contextlib
import hashlib
import itertools
import json
import os
import re
import stat
import tempfile
import threading

SETARE = 'config.misc.hds_acces_local_automat'
LIMITA = 1024 * 1024
STARE = '.hds-acces-local.json'
_ZAVOR = threading.RLock()
_LOCALE = frozenset(('internal', 'mouse', 'serial', 'smartreader', 'smargo',
    'pcsc', 'sc8in1', 'db2com', 'mp35', 'scam', 'stapi', 'stapi5'))
_RETEA = frozenset(('cccam', 'cccam_ext', 'cccam_mcs', 'newcamd', 'camd35', 'cs357x', 'cs378x',
    'radegast', 'gbox', 'constcw', 'emu', 'biss', 'drecas', 'pandora'))
_CRC_ICAM = b'disablecrccws_only_for'
SETARE_CICLU = 'config.misc.hds_acces_ciclu_cheii'
SETARE_CICLU_CAID = 'config.misc.hds_acces_ciclu_caid'
CICLU_FABRICA = (0x183E,)
STARE_CICLU = '.hds-ciclu-%s.json'
_CICLU_ACTIVA = b'cwcycle_check_enable'
_CICLU_CAID = b'cwcycle_check_caid'
_CICLU_RAU = b'cwcycle_onbad'
_CICLU_RAU_LG = b'cwcycle_onbad_lg'
# OSP0412A (AS425, 04.12.2026): panoul web al modulului si cititorul intern (_panou_si_cititor)
SETARE_PORT_PANOU = 'config.misc.hds_acces_panou_port_liber'
SETARE_CITITOR = 'config.misc.hds_acces_cititor_intern'
PANOU_PORT = 8888
# porturile receptorului, aceleasi ca HdsPorturi.PORTURI_FIXE (FTP, SSH, Telnet, fluxul canalelor, releele DVB-T2 si
# DAB+); fisierul ruleaza si inainte de Enigma2, deci nu importa paznicul porturilor (proba test_osp0412a le tine la fel)
PORTURI_IMAGINE = (21, 22, 23, 8001, 8889, 8890, 8898)
SETARE_INTERFATA_ACTIVA = 'config.plugins.hdswebcontrol.activ'
SETARE_INTERFATA_PORT = 'config.plugins.hdswebcontrol.port'
SETARE_RELEU_PORT = 'config.misc.acces_streamrelay_port'
PORT_INTERFATA_REZERVA = 8080
FISIER_PORT_INTERFATA = '/var/run/hdswebcontrol.port'
FISIER_PORT_OPENWEBIF = '/etc/enigma2/openwebif-port'
DOSAR_EXTENSII = '/usr/lib/enigma2/python/Plugins/Extensions'
EXTENSII_MAXIM = 300
_NUME_EXTENSIE = re.compile(r'^[A-Za-z][A-Za-z0-9_]{0,63}$')
_HTTPPORT = re.compile(rb'(\+?)([0-9]{1,5})')
DISPOZITIVE_CARD = ('/dev/sci0', '/dev/sci1')
STARE_CITITOR = '.hds-cititor-intern-%s.json'
_DISPOZITIV_CARD = re.compile(r'^/dev/sci[0-9]$')


def activata(radacina='', setare=SETARE):
    try:
        with open(radacina + '/etc/enigma2/settings', 'rb') as f:
            continut = f.read(LIMITA + 1)
            if len(continut) > LIMITA:
                return False
            valori = [r.strip().split(b'=', 1)[1].strip().lower()
                for r in continut.splitlines()
                if r.strip().startswith((setare + '=').encode('ascii'))]
        return not valori or valori[-1] != b'false'
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _valori_setari(radacina, setari):
    """Ultimele valori ale setarilor cerute. Fara fisier = {} (toate din fabrica); None cand nu se poate citi."""
    try:
        with open(radacina + '/etc/enigma2/settings', 'rb') as f:
            continut = f.read(LIMITA + 1)
    except FileNotFoundError:
        return {}
    except OSError:
        return None
    if len(continut) > LIMITA:
        return None
    rez = {}
    for r in continut.splitlines():
        r = r.strip()
        for s in setari:
            if r.startswith((s + '=').encode('ascii')):
                rez[s] = r.split(b'=', 1)[1].strip()
    return rez


def _softcsa_setare(radacina):
    cheie = 'config.misc.hds_softcsa'
    valori = _valori_setari(radacina, (cheie,))
    return None if valori is None else valori.get(cheie, b'true').lower() != b'false'


def caid_ciclu(text):
    """CAID-urile din textul setarii ("183E", "183E,183D", "0x183E 183D"); gol sau fara niciun cod bun = 183E."""
    if isinstance(text, bytes):
        text = text.decode('utf-8', 'ignore')
    rez = []
    for bucata in re.split(r'[\s,;]+', (text or '').strip()):
        b = bucata.lower()
        if b.startswith('0x'):
            b = b[2:]
        if re.fullmatch(r'[0-9a-f]{1,4}', b) and int(b, 16) and int(b, 16) not in rez:
            rez.append(int(b, 16))
    return tuple(rez[:32]) or CICLU_FABRICA


def ciclu_cerut(radacina=''):
    """Verificarea ciclului cheii: None = setarile nu se pot citi (nu se schimba nimic), () = Nu (si lipsa
    randului, fiindca Nu e valoarea din fabrica), altfel CAID-urile alese."""
    valori = _valori_setari(radacina, (SETARE_CICLU, SETARE_CICLU_CAID))
    if valori is None:
        return None
    # ConfigYesNo scrie „true”; ConfigBoolean.fromstring primeste si „1” si „yes”.
    if valori.get(SETARE_CICLU, b'').lower() not in (b'true', b'1', b'yes'):
        return ()
    return caid_ciclu(valori.get(SETARE_CICLU_CAID, b''))


def _sectiuni_modul(randuri):
    """[nume, inceput, sfarsit] ca in init_config al modulului: antet = randul intreg „[...]”, numele exact."""
    rez = []
    for i, rand in enumerate(randuri):
        t = rand.strip()
        if len(t) >= 3 and t.startswith(b'[') and t.endswith(b']'):
            if rez:
                rez[-1][2] = i
            rez.append([t[1:-1], i, len(randuri)])
    return rez


def _rand_modul(rand):
    """(cheie, valoare) ca in init_config: comentariu e numai randul care incepe cu „#”."""
    t = rand.strip()
    if len(t) < 3 or t.startswith(b'#') or b'=' not in t or (t.startswith(b'[') and t.endswith(b']')):
        return None
    k, v = t.split(b'=', 1)
    return k.strip().lower(), v.strip()


def _cheile_cache(randuri):
    """Randurile cheilor verificarii din sectiunile [cache]: {cheie: [(rand, valoare)]}, in ordinea fisierului."""
    rez = {}
    for nume, a, b in _sectiuni_modul(randuri):
        if nume != b'cache':
            continue
        for i in range(a + 1, b):
            kv = _rand_modul(randuri[i])
            if kv and kv[0] in (_CICLU_ACTIVA, _CICLU_CAID, _CICLU_RAU, _CICLU_RAU_LG):
                rez.setdefault(kv[0], []).append((i, kv[1]))
    return rez


def _numar(valoare):
    m = re.match(rb'\s*([+-]?\d+)', valoare)
    return int(m.group(1)) if m else 0


def _bucati_caid(valoare):
    return [b.strip().upper() for b in valoare.split(b',')]


def _caid_acopera(valoare, caid):
    """Ca chk_ctab_ex: o intrare CAID[&masca][:cmap] acopera sistemul cand (caid & masca) == CAID."""
    for intrare in valoare.split(b','):
        parti = intrare.split(b':', 1)[0].split(b'&', 1)
        try:
            c = int(parti[0].strip(), 16)
            masca = int(parti[1].strip(), 16) if len(parti) > 1 else 0xFFFF
        except ValueError:
            continue
        if c and (caid & masca) == c:
            return True
    return False


def _valoare_rand(rand):
    """(inceput pana dupa „=”, valoarea, spatiul si capatul de rand) ale unui rand cheie = valoare."""
    return re.match(rb'([^=]*=[ \t]*)(.*?)([ \t]*(?:\r\n|\n|\r)?)\Z', rand, re.S)


def _ciclu_scoate(continut, marcaj):
    """Scoate numai ce a pus imaginea (marcaj) si a ramas cum l-a pus: cheia cu aceeasi valoare, CAID-urile
    adaugate la lista utilizatorului, sectiunea [cache] facuta de imagine daca a ramas fara nicio cheie."""
    if not marcaj:
        return continut
    randuri = continut.splitlines(keepends=True)
    gasite = _cheile_cache(randuri)
    sterse = set()
    for cheie, valoare in marcaj['chei'].items():
        k, v = cheie.encode('ascii'), valoare.encode('ascii')
        for i, val in gasite.get(k, ()):
            if (_bucati_caid(val) == _bucati_caid(v)) if k == _CICLU_CAID else val == v:
                sterse.add(i)
                break
    adaugate = set(c.encode('ascii') for c in marcaj['caid'])
    caid = [x for x in gasite.get(_CICLU_CAID, ()) if x[0] not in sterse]
    if adaugate and caid:
        i = caid[-1][0]
        m = _valoare_rand(randuri[i])
        bucati = m.group(2).split(b',')
        ramase = [b for b in bucati if b.strip().upper() not in adaugate]
        if len(ramase) != len(bucati):
            randuri[i] = m.group(1) + b','.join(ramase) + m.group(3)
    la_capat = bool(sterse) and max(sterse) == len(randuri) - 1
    randuri = [r for i, r in enumerate(randuri) if i not in sterse]
    if marcaj['sectiune']:
        for nume, a, b in reversed(_sectiuni_modul(randuri)):
            if nume != b'cache' or any(r.strip() for r in randuri[a + 1:b]):
                continue
            la_capat = la_capat and b == len(randuri)
            inceput = a - 1 if a and not randuri[a - 1].strip() else a
            del randuri[inceput:b]
            break
    if marcaj['nl_final'] and la_capat and randuri:
        # Capatul de rand pus de imagine ultimului rand, cand fisierul nu avea unul.
        ultimul = randuri[-1]
        randuri[-1] = ultimul[:-2] if ultimul.endswith(b'\r\n') else ultimul[:-1] if ultimul.endswith(b'\n') else ultimul
    return b''.join(randuri)


def _ciclu_pune(continut, caids, lg=False):
    """Pune in [cache] numai ce lipseste (lg: si cwcycle_onbad_lg, numai la NCam). Intoarce (continut, marcaj sau
    None, al_utilizatorului)."""
    randuri = continut.splitlines(keepends=True)
    nl = b'\r\n' if b'\r\n' in continut else b'\n'
    gasite = dict((k, v[-1]) for k, v in _cheile_cache(randuri).items())
    activa = gasite.get(_CICLU_ACTIVA)
    if activa is not None and not _numar(activa[1]):
        # Utilizatorul a oprit-o el, in fisierul lui: nimic adaugat.
        return continut, None, True
    marcaj = {'chei': {}, 'caid': [], 'sectiune': False, 'nl_final': False}
    noi = []
    if activa is None:
        noi.append((_CICLU_ACTIVA, b'1'))
    texte = [('%04X' % c).encode('ascii') for c in caids]
    caid = gasite.get(_CICLU_CAID)
    if caid is None:
        noi.append((_CICLU_CAID, b','.join(texte)))
    else:
        # O lista goala nu verifica nimic (chk_ctab_ex), deci adaugarea unui sistem doar il pune la verificare.
        lipsa = [t for c, t in zip(caids, texte) if not _caid_acopera(caid[1], c)]
        if lipsa:
            m = _valoare_rand(randuri[caid[0]])
            randuri[caid[0]] = m.group(1) + m.group(2) + (b',' if m.group(2) else b'') + b','.join(lipsa) + m.group(3)
            marcaj['caid'] = [t.decode('ascii') for t in lipsa]
    rau = gasite.get(_CICLU_RAU)
    if rau is None:
        noi.append((_CICLU_RAU, b'1'))
    # NCam: si cheia lg cu ciclul rupt e aruncata cand alta linie raspunde; numai cand aruncarea e pornita (un
    # cwcycle_onbad = 0 al utilizatorului inseamna numai jurnal, deci randul n-ar schimba nimic).
    if lg and _CICLU_RAU_LG not in gasite and (rau is None or _numar(rau[1])):
        noi.append((_CICLU_RAU_LG, b'1'))
    if noi:
        linii = [k + b' = ' + v + nl for k, v in noi]
        cache = [s for s in _sectiuni_modul(randuri) if s[0] == b'cache']
        if cache:
            a = cache[0][1]
            if not randuri[a].endswith((b'\n', b'\r')):
                randuri[a] += nl
                marcaj['nl_final'] = True
            randuri[a + 1:a + 1] = linii
        else:
            if randuri and not randuri[-1].endswith((b'\n', b'\r')):
                randuri[-1] += nl
                marcaj['nl_final'] = True
            randuri += ([nl] if randuri else []) + [b'[cache]' + nl] + linii
            marcaj['sectiune'] = True
        marcaj['chei'] = dict((k.decode('ascii'), v.decode('ascii')) for k, v in noi)
    if not marcaj['chei'] and not marcaj['caid']:
        marcaj = None
    return b''.join(randuri), marcaj, False


def _ciclu(continut, marcaj, ciclu, nume=''):
    """(continut, marcaj, al_utilizatorului) pentru setarea de acum; ciclu None = setari necitite, nimic schimbat.
    nume: modulul (la „ncam” se pune si cwcycle_onbad_lg)."""
    if ciclu is None:
        return continut, marcaj, False
    curat = _ciclu_scoate(continut, marcaj)
    if not ciclu:
        return curat, None, False
    return _ciclu_pune(curat, ciclu, nume == 'ncam')


def _citeste_marcaj(cale):
    """Ce a pus imaginea; un fisier stricat sau strain inseamna „nimic al imaginii” (nu se scoate nimic)."""
    continut = _citeste(cale, lipsa=True)
    if not continut:
        return None
    try:
        m = json.loads(continut.decode('ascii'))
        chei, caid = m['chei'], m['caid']
        if (isinstance(chei, dict) and isinstance(caid, list) and len(caid) <= 32
                and all(k in ('cwcycle_check_enable', 'cwcycle_check_caid', 'cwcycle_onbad', 'cwcycle_onbad_lg')
                        and isinstance(v, str)
                        and re.fullmatch(r'[0-9A-F]{1,4}(?:,[0-9A-F]{1,4}){0,31}', v) for k, v in chei.items())
                and all(isinstance(c, str) and re.fullmatch(r'[0-9A-F]{4}', c) for c in caid)
                and type(m['sectiune']) is bool and type(m['nl_final']) is bool and (chei or caid)):
            return {'chei': chei, 'caid': caid, 'sectiune': m['sectiune'], 'nl_final': m['nl_final']}
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError):
        pass
    return None


def _scrie_marcaj(cale, marcaj):
    if marcaj is None:
        if os.path.lexists(cale):
            os.unlink(cale)
        return
    fd, temporar = tempfile.mkstemp(prefix='.hds-ciclu-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as f:
            json.dump(marcaj, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporar, cale)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)


def ciclu_de_schimbat(dosar, nume, radacina=''):
    """Fara scriere: True cand pornirea modulului ar schimba randurile verificarii ciclului (pentru repornire)."""
    try:
        ciclu = ciclu_cerut(radacina)
        if ciclu is None or nume not in ('oscam', 'ncam'):
            return False
        c = _citeste(os.path.join(dosar, nume + '.conf'))
        marcaj = _citeste_marcaj(os.path.join(dosar, STARE_CICLU % nume))
        nou, marcaj_nou, _ = _ciclu(c, marcaj, ciclu, nume)
        return nou != c or marcaj_nou != marcaj
    except (OSError, ValueError):
        return False


def softcsa_de_schimbat(dosar, nume, radacina=''):
    """Numai profilul local al modulului ales, fara cititoare sau conturi."""
    if nume not in ('oscam', 'ncam'):
        return False
    try:
        original = _citeste(os.path.join(dosar, nume + '.conf'))
        nou, _rez = _profil_dvbapi(original, radacina)
        return nou != original
    except (OSError, ValueError):
        return False


def _citeste(cale, lipsa=False):
    try:
        with open(cale, 'rb') as f:
            s = os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or os.path.islink(cale) or s.st_size > LIMITA:
                raise ValueError('fisier nesigur')
            continut = f.read(LIMITA + 1)
        if len(continut) > LIMITA:
            raise ValueError('fisier prea mare')
        return continut
    except FileNotFoundError:
        if lipsa and not os.path.lexists(cale):
            return b''
        raise


def _sectiuni(continut):
    """Pozitii si ultimele valori, fara rescrierea randurilor neatinse."""
    randuri = continut.splitlines(keepends=True)
    sectiuni, curenta = [], None
    for i, rand in enumerate(randuri):
        r = rand.split(b'#', 1)[0].strip()
        # In aceasta tabela, punctul si virgula separa filtre, nu un comentariu.
        cheie = r.split(b'=', 1)[0].strip().lower() if b'=' in r else b''
        if cheie != _CRC_ICAM:
            r = r.split(b';', 1)[0].strip()
        if r.startswith(b'[') and r.endswith(b']'):
            if curenta is not None:
                curenta['sfarsit'] = i
            curenta = {'nume': r[1:-1].strip().lower(), 'inceput': i,
                'sfarsit': len(randuri), 'valori': {}}
            sectiuni.append(curenta)
        elif curenta is not None and b'=' in r:
            k, v = r.split(b'=', 1)
            curenta['valori'][k.strip().lower()] = v.strip()
    return randuri, sectiuni


def _grupuri(valoare):
    return set(int(x.strip()) for x in valoare.split(b',')
        if x.strip().isdigit() and 1 <= int(x.strip()) <= 64)


def _pune(continut, sectiune, cheie, valoare):
    randuri, _ = _sectiuni(continut)
    nl = b'\r\n' if b'\r\n' in continut else b'\n'
    gasit = False
    for i in range(sectiune['inceput'] + 1, sectiune['sfarsit']):
        valoare_re = rb'([^#\r\n]*)' if cheie == _CRC_ICAM else rb'([^#;\r\n]*)'
        m = re.match(rb'([ \t]*' + cheie + rb'[ \t]*=[ \t]*)' + valoare_re + rb'(.*)',
            randuri[i], re.I | re.S)
        if m:
            vechi = m.group(2)
            spatiu = vechi[len(vechi.rstrip(b' \t')):]
            randuri[i] = m.group(1) + valoare + spatiu + m.group(3)
            gasit = True
    if not gasit:
        i = sectiune['sfarsit']
        if i and not randuri[i - 1].endswith((b'\n', b'\r')):
            randuri[i - 1] += nl
        randuri.insert(i, cheie + b' = ' + valoare + nl)
    return b''.join(randuri)


def _crc_acopera(tabela, caid):
    for intrare in tabela.split(b';'):
        campuri = intrare.strip().split(b':', 1)
        if not re.fullmatch(rb'(?:0[xX])?[0-9a-fA-F]{1,4}', campuri[0]):
            continue
        try:
            sistem = int(campuri[0], 16)
            if sistem != caid and not (0 < sistem < 0x100 and sistem == caid >> 8):
                continue
            if len(campuri) == 1 or not campuri[1].strip():
                return True
            if any(re.fullmatch(rb'(?:0[xX])?[0-9a-fA-F]{1,6}', p.strip()) and int(p.strip(), 16) == 0
                   for p in campuri[1].split(b',')):
                return True
        except ValueError:
            continue
    return False


def _crc_icam(continut):
    """Nu lasa corectia CRC de 48 biti sa rescrie cuvintele ICAM de 64 biti."""
    original = continut
    globale = [s for s in _sectiuni(continut)[1] if s['nume'] == b'global']
    if not globale:
        nl = b'\r\n' if b'\r\n' in continut else b'\n'
        continut += (nl if continut and not continut.endswith(b'\n') else b'') + nl.join((b'', b'[global]', b''))
        globale = [s for s in _sectiuni(continut)[1] if s['nume'] == b'global']
    for s in reversed(globale):
        if s['valori'].get(b'disablecrccws', b'0') == b'1':
            continue
        vechi = s['valori'].get(_CRC_ICAM, b'')
        lipsa = [('%04X:000000' % caid).encode('ascii') for caid in (0x098c, 0x098d)
                 if not _crc_acopera(vechi, caid)]
        if lipsa:
            valoare = vechi.rstrip(b'; \t')
            valoare += (b';' if valoare else b'') + b';'.join(lipsa)
            continut = _pune(continut, s, _CRC_ICAM, valoare)
    return continut, continut != original


# CAM0612A (AS537, Novaler 4K PRO, pluginul producatorului rescrie singur configurarea modulului): fiecare stare noua a unui
# fisier rescris de altcineva lasa langa el o copie <fisier>.hds-acces-local-<16 hexa> inainte ca imaginea sa-l potriveasca.
# Un plugin care rescrie des fisierele ar aduna copii la nesfarsit in dosarul lui; raman COPII_PASTRATE: cea mai veche (starea
# de dinaintea primei potriviri a imaginii, cea care conteaza pentru revino) si cele mai noi.
COPII_PASTRATE = 3
_COPIE = re.compile(r'\.hds-acces-local-[0-9a-f]{16}$')


def _curata_copii(cale, pastrate=COPII_PASTRATE):
    """Sterge copiile lui `cale` peste `pastrate`: raman cea mai veche si cele mai noi `pastrate` - 1 (dupa ora). Nu arunca."""
    try:
        dosar, nume = os.path.split(cale)
        copii = []
        for n in os.listdir(dosar):
            if n.startswith(nume) and _COPIE.fullmatch(n[len(nume):]):
                c = os.path.join(dosar, n)
                st = os.stat(c, follow_symlinks=False)
                if stat.S_ISREG(st.st_mode):
                    copii.append((st.st_mtime_ns, n, c))
        copii.sort()
        if len(copii) > pastrate:
            for _ora, _n, c in copii[1:len(copii) - (pastrate - 1)]:
                os.unlink(c)
    except OSError:
        pass


def _scrie(cale, vechi, nou, valideaza=None):
    if vechi == nou:
        return False
    exista = os.path.lexists(cale)
    if _citeste(cale, lipsa=True) != vechi:
        raise ValueError('fisier schimbat intre timp')
    s = os.stat(cale, follow_symlinks=False) if exista else None
    mod = stat.S_IMODE(s.st_mode) if s else 0o600
    if exista:
        copie = cale + '.hds-acces-local-' + hashlib.sha256(vechi).hexdigest()[:16]
        fd, temporar_copie = tempfile.mkstemp(prefix='.hds-acces-copie-', dir=os.path.dirname(cale))
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(vechi)
                f.flush()
                os.fsync(f.fileno())
                os.chmod(temporar_copie, mod)
            # Numele copiei devine vizibil numai dupa scrierea ei completa.
            if os.path.lexists(copie):
                if _citeste(copie) != vechi:
                    raise ValueError('copia nu corespunde')
            else:
                os.replace(temporar_copie, copie)
        finally:
            if os.path.exists(temporar_copie):
                os.unlink(temporar_copie)
        _curata_copii(cale)
    fd, temporar = tempfile.mkstemp(prefix='.hds-acces-local-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(nou)
            f.flush()
            os.fsync(f.fileno())
            os.chmod(temporar, mod)
            if s and hasattr(os, 'fchown'):
                os.fchown(f.fileno(), s.st_uid, s.st_gid)
        if _citeste(temporar) != nou:
            raise ValueError('copia noua nu corespunde')
        if _citeste(cale, lipsa=True) != vechi:
            raise ValueError('fisier schimbat intre timp')
        if valideaza is not None and not valideaza():
            raise ValueError('alegere schimbata intre timp')
        os.replace(temporar, cale)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)
    return True


@contextlib.contextmanager
def _lacat(dosar):
    with _ZAVOR:
        cale = os.path.join(dosar, '.hds-acces-local.lock')
        fd = os.open(cale, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        try:
            try:
                import fcntl
            except ImportError:  # probele Windows
                pass
            else:
                fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)


# ---------------------------------------------------------------- OSP0412A: panoul web si cititorul intern
# AS425 (04.12.2026, Amiko Viper 4K, 0.8.0): config.OpenWebif.port=8888, adus din copia setarilor, si httpport = 8888 in
# oscam.conf: panoul modulului nu pornea deloc („couldn't bind on port 8888”); iar cardul din receptor nu era citit,
# fiindca oscam.server nu avea niciun cititor intern. Amandoua se fac aici, inainte ca modulul sa-si deschida fisierele
# (la pornirea receptorului, din scriptul modulului, si din ecranul modulelor).

def _toate_setarile(radacina):
    """{cheie: valoare} din settings (ultima valoare a fiecarei chei); {} fara fisier; None cand nu se poate citi."""
    try:
        with open(radacina + '/etc/enigma2/settings', 'rb') as f:
            continut = f.read(LIMITA + 1)
    except FileNotFoundError:
        return {}
    except OSError:
        return None
    if len(continut) > LIMITA:
        return None
    rez = {}
    for r in continut.splitlines():
        if b'=' in r:
            k, v = r.split(b'=', 1)
            rez[k.strip().decode('utf-8', 'replace')] = v.strip().decode('utf-8', 'replace')
    return rez


def _da(valoare, implicit=True):
    if valoare is None or valoare == '':
        return implicit
    return valoare.strip().lower() in ('true', '1', 'yes', 'da', 'on')


def _port(valoare):
    try:
        p = int(str(valoare).strip())
    except (TypeError, ValueError):
        return None
    return p if 0 < p < 65536 else None


def _citeste_mic(cale):
    try:
        with open(cale, 'rb') as f:
            return f.read(64).decode('ascii', 'replace')
    except OSError:
        return ''


def porturi_ocupate(radacina='', setari=None):
    """Porturile pe care nu poate sta panoul unui modul, ca la paznicul porturilor (HdsPorturi.porturi_imagine si
    servicii_extensii): ale receptorului (PORTURI_IMAGINE, interfata web cu 8080, Stream Relay) si ale extensiilor
    instalate si pornite (config.<Extensie>.port si, cu https_enabled, https_port). OpenWebif fara port in settings:
    portul ales la instalarea lui (FISIER_PORT_OPENWEBIF), altfel 80. None cand settings nu se poate citi."""
    if setari is None:
        setari = _toate_setarile(radacina)
    if setari is None:
        return None
    rez = set(PORTURI_IMAGINE)
    acum = _port(_citeste_mic(radacina + FISIER_PORT_INTERFATA))
    if _da(setari.get(SETARE_INTERFATA_ACTIVA)) or acum:
        rez.update((_port(setari.get(SETARE_INTERFATA_PORT)) or 80, PORT_INTERFATA_REZERVA))
        if acum:
            rez.add(acum)
    rez.add(_port(setari.get(SETARE_RELEU_PORT)) or 17999)
    dosar = radacina + DOSAR_EXTENSII
    try:
        nume = sorted(os.listdir(dosar))[:EXTENSII_MAXIM]
    except OSError:
        nume = []
    for d in nume:
        if not _NUME_EXTENSIE.match(d) or not os.path.isdir(os.path.join(dosar, d)):
            continue
        if not _da(setari.get('config.%s.enabled' % d)):
            continue
        port = _port(setari.get('config.%s.port' % d))
        if port is None and d == 'OpenWebif':
            port = _port(_citeste_mic(radacina + FISIER_PORT_OPENWEBIF)) or 80
        if port:
            rez.add(port)
        if _da(setari.get('config.%s.https_enabled' % d), False):
            port = _port(setari.get('config.%s.https_port' % d))
            if port is None and d == 'OpenWebif':
                port = 443
            if port:
                rez.add(port)
    return rez


def port_liber(ocupate, de_la=PANOU_PORT):
    """Primul port de la `de_la` in sus care nu e in `ocupate` (dupa 65535, de la 1025); None daca nu e niciunul."""
    for p in itertools.chain(range(de_la, 65536), range(1025, de_la)):
        if p not in ocupate:
            return p
    return None


def _port_panou(c, ocupate):
    """(configurarea, portul vechi, portul nou): httpport din [webif] care e in `ocupate` trece pe port_liber; numai
    cifrele, „+” (HTTPS), spatiile si comentariul randului raman. Panoul oprit (0) sau un port ales de om care nu se
    bate cu nimic raman. Fara schimbare: (c, None, None)."""
    vechi = nou = None
    for _ in range(8):
        for s in _sectiuni(c)[1]:
            m = _HTTPPORT.fullmatch(s['valori'].get(b'httpport', b'')) if s['nume'] == b'webif' else None
            if m and int(m.group(2)) in ocupate:
                p = port_liber(ocupate)
                if p is None:
                    return c, vechi, nou
                c = _pune(c, s, b'httpport', m.group(1) + str(p).encode('ascii'))
                vechi, nou = int(m.group(2)), p
                break
        else:
            break
    return c, vechi, nou


def _citeste_cititor(cale):
    """Dispozitivele pe care imaginea le-a pus deja o data (lista); un fisier stricat sau lipsa = []."""
    try:
        m = json.loads(_citeste(cale, lipsa=True).decode('ascii') or '{}')
        pus = m.get('pus', []) if isinstance(m, dict) else []
        return [d for d in pus if isinstance(d, str) and _DISPOZITIV_CARD.match(d)][:8]
    except (OSError, ValueError, UnicodeDecodeError):
        return []


def _scrie_cititor(cale, pus):
    fd, temporar = tempfile.mkstemp(prefix='.hds-cititor-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as f:
            json.dump({'pus': sorted(pus)}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporar, cale)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)


def _grup_local(c, u):
    """Cel mai mic grup al contului local (user din [dvbapi], altfel dvbapi), sau 1."""
    dvb = [s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']
    local = (dvb[-1]['valori'].get(b'user') if dvb else None) or b'dvbapi'
    for s in reversed(_sectiuni(u)[1]):
        if s['nume'] == b'account' and s['valori'].get(b'user') == local:
            grupuri = _grupuri(s['valori'].get(b'group', b''))
            if grupuri:
                return min(grupuri)
    return 1


def _cititor_intern(r, c, u, pus, radacina):
    """(oscam.server nou, dispozitivele puse acum): un [reader] protocol = internal la coada pentru fiecare
    DISPOZITIVE_CARD care exista pe receptor, nu e in `pus` (pus o data de imagine: sters de om, nu revine) si nu are
    niciun cititor in fisier (al omului, chiar oprit, cu orice protocol). detect = cd: modulul vede singur cardul pus
    mai tarziu; fara card cititorul trece in „fara card” si pornirea nu-l asteapta. Cititorii omului raman neatinsi."""
    folosite, etichete = set(), set()
    for s in _sectiuni(r)[1]:
        if s['nume'] == b'reader':
            folosite.add(s['valori'].get(b'device', b'').split(b',', 1)[0].strip())
            etichete.add(s['valori'].get(b'label', b'').lower())
    noi = [d for d in DISPOZITIVE_CARD if d not in pus and d.encode('ascii') not in folosite and
        os.path.exists(radacina + d)]
    if not noi:
        return r, []
    nl = b'\r\n' if b'\r\n' in r else b'\n'
    grup = str(_grup_local(c, u)).encode('ascii')
    for d in noi:
        eticheta = b'card-' + d.rsplit('/', 1)[1].encode('ascii')
        while eticheta.lower() in etichete:
            eticheta += b'-hds'
        etichete.add(eticheta.lower())
        if r:
            r += (b'' if r.endswith(b'\n') else nl) + nl     # un rand gol intre cititorul omului si al nostru
        r += nl.join((b'[reader]', b'label = ' + eticheta, b'protocol = internal', b'device = ' + d.encode('ascii'),
            b'detect = cd', b'group = ' + grup, b''))
    return r, noi


def _pereche_panou(continut, radacina):
    """Numele fara parola opreste HTTP. Nu elimina nicio parola sau alegere de acces."""
    randuri = continut.splitlines(keepends=True)
    nume, parole = [], []
    for sectiune, a, b in _sectiuni_modul(randuri):
        if sectiune.lower() != b'webif':
            continue
        for i in range(a + 1, b):
            kv = _rand_modul(randuri[i])
            if kv and kv[0] == b'httpuser' and kv[1]:
                nume.append(i)
            elif kv and kv[0] == b'httppwd' and kv[1]:
                parole.append(i)
    if not nume or parole:
        return continut, {}
    try:
        alegere = json.loads(_citeste(radacina + '/etc/hdsatelit-ssh/parola-locala.json'))
        if not isinstance(alegere, dict) or type(alegere.get('pusa')) is not bool or not isinstance(alegere.get('unde'), list):
            raise ValueError('alegere incompleta')
        protejat = alegere['pusa'] and 'module' in alegere['unde']
    except FileNotFoundError:
        protejat = False  # alegerea implicita existenta: fara parola in reteaua de acasa
    except (OSError, ValueError):
        protejat = True
    if protejat:
        return continut, {'panou_pereche_incompleta': True}
    for i in nume:
        nl = b'\r\n' if randuri[i].endswith(b'\r\n') else b'\n' if randuri[i].endswith(b'\n') else b''
        randuri[i] = randuri[i].split(b'=', 1)[0] + b'=' + nl
    return b''.join(randuri), {'panou_pereche_refacuta': True}


def _panou_si_cititor(dosar, nume, radacina, port_da, cititor_da, verifica=False):
    """Sub lacat, inaintea potrivirii contului: portul panoului (port_da) si cititorul intern (cititor_da). Intoarce
    numai numere si cai de dispozitive. O eroare nu opreste pornirea: modulul porneste cu fisierele de pana atunci.
    verifica=True: nimic scris, numai True cand ar fi ceva de schimbat (fara lacat; cu potrivirea automata oprita nu
    se scrie nici lacatul, nici starea, cand nu e nimic de facut)."""
    rez = {}
    conf = os.path.join(dosar, nume + '.conf')
    try:
        c = _citeste(conf, lipsa=True)
        nou, pereche = _pereche_panou(c, radacina)
        if verifica and pereche:
            return True
        if nou == c or _scrie(conf, c, nou, valideaza=lambda: _pereche_panou(c, radacina)[0] == nou):
            rez.update(pereche)
    except (OSError, ValueError):
        rez['panou_cititor_eroare'] = True
    # cele doua parti au fiecare incercarea ei: o configurare lipsa sau stricata nu opreste cititorul, si invers
    try:
        if port_da:
            ocupate = porturi_ocupate(radacina)
            c = _citeste(conf, lipsa=True) if ocupate else b''
            nou, vechi_p, nou_p = _port_panou(c, ocupate) if c else (c, None, None)
            if verifica and nou_p:
                return True
            if nou_p and _scrie(conf, c, nou):
                rez.update(panou_port_vechi=vechi_p, panou_port=nou_p)
    except (OSError, ValueError):
        rez['panou_cititor_eroare'] = True
    try:
        if cititor_da:
            server = os.path.join(dosar, nume + '.server')
            marcaj = os.path.join(dosar, STARE_CITITOR % nume)
            pus = _citeste_cititor(marcaj)
            r = _citeste(server, lipsa=True)
            nou, noi = _cititor_intern(r, _citeste(conf, lipsa=True),
                _citeste(os.path.join(dosar, nume + '.user'), lipsa=True), pus, radacina)
            if verifica:
                return bool(noi)
            if noi:
                exista = os.path.lexists(server)
                _scrie(server, r, nou)
                try:
                    _scrie_cititor(marcaj, pus + noi)
                except (OSError, ValueError):
                    if _citeste(server) == nou:
                        if exista:
                            _scrie(server, nou, r)
                        else:
                            os.unlink(server)
                    raise
                rez['cititor_intern'] = noi
    except (OSError, ValueError):
        if verifica:
            return False
        rez['panou_cititor_eroare'] = True
    return False if verifica else rez
def _boxtype_local(radacina):
    if os.name == 'nt' and os.path.isfile(radacina + '/usr/share/hdsatelit/acces-windows'):
        return b'pc-nodmx'
    from Components.HdsPlatforma import masinaDinReguli
    if masinaDinReguli(radacina) == 'hdspc' or (radacina == '/' and os.environ.get('HDS_PC') == '1'):
        return b'pc-nodmx'
    return b'dreambox'


def _profil_dvbapi(continut, radacina, nativ=True):
    """Numai cheile tehnice. Nu deduce cititorii dintr-un format de acces necunoscut."""
    rez = {'softcsa': False, 'legatura_potrivita': []}
    alegere = _softcsa_setare(radacina)
    if alegere is None:
        return continut, rez
    oprita = nativ and alegere is False
    if not oprita and (not nativ or not activata(radacina) or not activata(radacina, 'config.misc.hds_acces_softcsa_om') or
            not os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa')):
        return continut, rez
    # O pagina de eroare, un format binar sau un antet ambiguu nu este INI.
    if b'\x00' in continut or any(x < 32 and x not in (9, 10, 13) or x > 126 for x in continut):
        # Comentariile UTF-8 sunt permise; numai liniile active trebuie sa fie ASCII.
        active = b'\n'.join(r for r in continut.splitlines() if not r.lstrip().startswith((b'#', b';')))
        if any(x < 32 and x not in (9, 10, 13) or x > 126 for x in active):
            return continut, rez
    randuri, sectiuni = _sectiuni(continut)
    for r in randuri:
        t = r.strip()
        if not t or t.startswith((b'#', b';')):
            continue
        t = t.split(b'#', 1)[0].split(b';', 1)[0].strip()
        if t.startswith(b'[') and t.endswith(b']'):
            if not re.fullmatch(rb'\[[a-z0-9_]+\]', t):
                return continut, rez
        elif b'=' not in t or not re.fullmatch(rb'[A-Za-z0-9_]+', t.split(b'=', 1)[0].strip()):
            return continut, rez
    dvb = [s for s in sectiuni if s['nume'] == b'dvbapi']
    if not dvb or dvb[-1]['valori'].get(b'enabled', b'0') != b'1':
        return continut, rez
    if oprita:
        # Oprirea explicita are efect si cu potrivirea automata oprita.
        for sectiune in reversed([s for s in _sectiuni(continut)[1] if s['nume'] == b'dvbapi']):
            for cheie, valoare in ((b'pmt_mode', b'6'), (b'extended_cw_api', b'1')):
                # Recitim sectiunea dupa fiecare editare: pozitiile randurilor se pot schimba.
                actuala = next(s for s in _sectiuni(continut)[1] if s['inceput'] == sectiune['inceput'])
                if actuala['valori'].get(cheie) == valoare:
                    continut = _pune(continut, actuala, cheie, b'0')
                    rez['legatura_potrivita'].append(cheie.decode('ascii'))
        return continut, rez
    # Nicio sectiune duplicata nu poate ascunde un port cerut explicit.
    if any(kv and kv[0] == b'listen_port' and kv[1] not in (b'', b'0')
           for s in dvb for kv in (_rand_modul(r.split(b'#', 1)[0].split(b';', 1)[0])
                                  for r in randuri[s['inceput'] + 1:s['sfarsit']])):
        rez['port_pastrat'] = True
        return continut, rez
    nou = continut
    chei = []
    for k, v in ((b'pmt_mode', b'6'), (b'extended_cw_api', b'1'), (b'boxtype', _boxtype_local(radacina))):
        for s in reversed([s for s in _sectiuni(nou)[1] if s['nume'] == b'dvbapi']):
            # Toate aparitiile cheii, inclusiv duplicate in aceeasi sectiune.
            schimbat = _pune(nou, s, k, v)
            if schimbat != nou:
                chei.append(k.decode('ascii'))
                nou = schimbat
    rez.update(softcsa=True, legatura_potrivita=sorted(set(chei)))
    return nou, rez


def potriveste_profil(dosar, nume, radacina='', nativ=True, valideaza=None):
    """Revalidare la actualizare/start. Nu deschide .user/.server si nu schimba conturi.

    Apelantul confirma alegerea chiar inaintea scrierii. Copia si inlocuirea sunt
    atomice; _scrie reciteste originalul si temporarul inainte de os.replace.
    """
    if nume not in ('oscam', 'ncam') or not os.path.isabs(dosar):
        return {}
    try:
        with _lacat(dosar):
            if valideaza is not None and not valideaza():
                return {'anulat': True}
            cale = os.path.join(dosar, nume + '.conf')
            original = _citeste(cale)
            pornita = _softcsa_setare(radacina)
            nou, rez = _profil_dvbapi(original, radacina, nativ)
            if valideaza is not None and not valideaza():
                return {'anulat': True}
            def inca_admis():
                return (valideaza is None or valideaza()) and \
                    pornita is not None and _softcsa_setare(radacina) == pornita and \
                    (not pornita or (activata(radacina) and
                    activata(radacina, 'config.misc.hds_acces_softcsa_om') and
                    os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa')))
            _scrie(cale, original, nou, valideaza=inca_admis)
            return rez
    except (OSError, ValueError):
        return {'eroare': True}


def potriveste(dosar, nume, radacina='', nativ=True):
    """OSCam/NCam; apelat numai la pornire, sub lacat, fara date private in rezultat."""
    if nume not in ('oscam', 'ncam') or not os.path.isabs(dosar):
        return {}
    automat = activata(radacina)
    ciclu = ciclu_cerut(radacina)
    port_da = activata(radacina, SETARE_PORT_PANOU)
    cititor_da = activata(radacina, SETARE_CITITOR)
    oprita = nativ and _softcsa_setare(radacina) is False
    # Verificarea ciclului, portul panoului si cititorul intern sunt alegeri aparte ale utilizatorului: merg si cu
    # potrivirea automata oprita. Atunci, cand nu e nimic de facut, nu se scrie nimic (nici lacatul, nici starea).
    if not oprita and not automat and not ciclu and not os.path.lexists(os.path.join(dosar, STARE_CICLU % nume)) and \
            not _panou_si_cititor(dosar, nume, radacina, port_da, cititor_da, verifica=True):
        return {'oprit': True}
    try:
        with _lacat(dosar):
            if oprita:
                cale_conf = os.path.join(dosar, nume + '.conf')
                original = _citeste(cale_conf)
                nou, _rez = _profil_dvbapi(original, radacina, nativ)
                _scrie(cale_conf, original, nou,
                    valideaza=lambda: _softcsa_setare(radacina) is False)
            extra = _panou_si_cititor(dosar, nume, radacina, port_da, cititor_da)
            rezultat = _potriveste(dosar, nume, radacina, nativ, automat, ciclu)
            rezultat.update(extra)
            cale = os.path.join(dosar, STARE)
            _scrie_stare(cale, rezultat)
            return rezultat
    except (OSError, ValueError):
        # Nici exceptia nu se afiseaza: poate contine un rand al configurarii.
        try:
            _scrie_stare(os.path.join(dosar, STARE), {'eroare': True})
        except (OSError, ValueError):
            pass
        return {'eroare': True}


def _info_ciclu(ciclu, al_tau, inainte, dupa):
    """Numai numere si stari: sistemele verificate, cheia oprita de utilizator, schimbarea facuta acum."""
    rez = {}
    if ciclu and not al_tau:
        rez['ciclu'] = ['%04X' % c for c in ciclu]
    if ciclu and al_tau:
        rez['ciclu_al_tau'] = True
    if inainte != dupa:
        rez['ciclu_schimbat'] = True
    return rez


def _scrie_conf(conf, original, nou, cale_ciclu, marcaj, marcaj_nou):
    """Configurarea, apoi ce a pus imaginea; daca acesta nu se poate scrie, configurarea revine."""
    scris = _scrie(conf, original, nou)
    if marcaj_nou != marcaj:
        try:
            _scrie_marcaj(cale_ciclu, marcaj_nou)
        except (OSError, ValueError):
            if scris and _citeste(conf) == nou:
                _scrie(conf, nou, original)
            raise
    return scris


def _numai_ciclu(conf, original_conf, cale_ciclu, marcaj, ciclu, rezultat, nume=''):
    """Potrivirea automata oprita sau fara DVB API: numai verificarea ciclului."""
    c, marcaj_nou, al_tau = _ciclu(original_conf, marcaj, ciclu, nume)
    _scrie_conf(conf, original_conf, c, cale_ciclu, marcaj, marcaj_nou)
    rezultat.update(_info_ciclu(ciclu, al_tau, original_conf, c))
    return rezultat


def _potriveste(dosar, nume, radacina, nativ=True, automat=True, ciclu=()):
    conf = os.path.join(dosar, nume + '.conf')
    user = os.path.join(dosar, nume + '.user')
    server = os.path.join(dosar, nume + '.server')
    cale_ciclu = os.path.join(dosar, STARE_CICLU % nume)
    c = original_conf = _citeste(conf)
    marcaj = _citeste_marcaj(cale_ciclu)
    if not automat:
        return _numai_ciclu(conf, original_conf, cale_ciclu, marcaj, ciclu, {'oprit': True}, nume)
    user_exista = os.path.lexists(user)
    u = original_user = _citeste(user, lipsa=True)
    r = _citeste(server, lipsa=True)
    _, sectiuni = _sectiuni(c)
    dvb = [s for s in sectiuni if s['nume'] == b'dvbapi']
    # O configurare fara DVB API este tratata de ecranul dedicat activarii lui.
    if not dvb or dvb[-1]['valori'].get(b'enabled', b'0') != b'1':
        return _numai_ciclu(conf, original_conf, cale_ciclu, marcaj, ciclu, {'fara_local': True}, nume)
    softcsa = nativ and _softcsa_setare(radacina) is True and os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa') and \
        activata(radacina, 'config.misc.hds_acces_softcsa_om')
    # Un port de ascultare este o legatura externa ceruta explicit. Nu il taiem.
    port = dvb[-1]['valori'].get(b'listen_port', b'0')
    softcsa = softcsa and port in (b'', b'0')
    chei = []
    if softcsa:
        for k, v in ((b'pmt_mode', b'6'), (b'extended_cw_api', b'1'),
                     (b'boxtype', _boxtype_local(radacina))):
            for s in reversed([s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']):
                if s['valori'].get(k) != v:
                    c = _pune(c, s, k, v)
                    chei.append(k.decode('ascii'))
        dvb = [s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']
    local = dvb[-1]['valori'].get(b'user', b'dvbapi') or b'dvbapi'
    grupuri, absente, locale, necunoscute = set(), 0, 0, 0
    for s in _sectiuni(r)[1]:
        v = s['valori']
        if s['nume'] != b'reader':
            continue
        grupuri.update(_grupuri(v.get(b'group', b'')))
        if v.get(b'enable', b'1') == b'0':
            continue
        protocol = v.get(b'protocol', b'').decode('ascii', 'ignore').lower()
        if protocol in _LOCALE:
            locale += 1
            device = v.get(b'device', b'').split(b',', 1)[0].strip()
            if device.startswith(b'/dev/') and not os.path.exists(radacina + os.fsdecode(device)):
                absente += 1
        elif protocol not in _RETEA:
            necunoscute += 1
    if softcsa and not grupuri:
        # Un cont local este necesar si cand accesurile vor fi importate mai tarziu.
        grupuri = {1}
    adaugate, schimbat, cont_creat = set(), False, False
    if grupuri:
        conturi = [s for s in _sectiuni(u)[1]
            if s['nume'] == b'account' and s['valori'].get(b'user') == local]
        if conturi:
            for s in reversed(conturi):
                vechi = s['valori'].get(b'group', b'')
                lipsa = grupuri - _grupuri(vechi)
                if lipsa:
                    valoare = (vechi + b',' if vechi else b'') + b','.join(str(g).encode('ascii') for g in sorted(lipsa))
                    u = _pune(u, s, b'group', valoare)
                    adaugate.update(lipsa)
        else:
            cont_creat = True
            nl = b'\r\n' if b'\r\n' in u or b'\r\n' in c else b'\n'
            u += (nl if u and not u.endswith(b'\n') else b'') + nl.join((b'', b'[account]',
                b'user = ' + local, b'group = ' + b','.join(str(g).encode('ascii') for g in sorted(grupuri)), b''))
            adaugate.update(grupuri)
        if not dvb[-1]['valori'].get(b'user'):
            c = _pune(c, dvb[-1], b'user', local)
    asteptare = absente > 0 or (locale == 0 and necunoscute == 0)
    wait_schimbat = False
    if asteptare:
        globale = [s for s in _sectiuni(c)[1] if s['nume'] == b'global']
        nou = c
        if globale:
            for s in reversed(globale):
                if s['valori'].get(b'waitforcards', b'1') != b'0':
                    nou = _pune(nou, s, b'waitforcards', b'0')
        else:
            nl = b'\r\n' if b'\r\n' in c else b'\n'
            nou += (nl if c and not c.endswith(b'\n') else b'') + nl.join((b'', b'[global]', b'waitforcards = 0', b''))
        wait_schimbat = c != nou
        c = nou
    crc_schimbat = False
    if nativ and os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa'):
        c, crc_schimbat = _crc_icam(c)
    inainte_ciclu = c
    c, marcaj_nou, al_tau = _ciclu(c, marcaj, ciclu, nume)
    # Contul este pregatit inaintea legaturii. La eroare revenim numai peste
    # octetii scrisi de noi, niciodata peste un import facut intre timp.
    schimbat = _scrie(user, original_user, u)
    try:
        _scrie_conf(conf, original_conf, c, cale_ciclu, marcaj, marcaj_nou)
    except (OSError, ValueError):
        if schimbat and _citeste(user) == u:
            if user_exista:
                _scrie(user, u, original_user)
            else:
                os.unlink(user)
        raise
    rezultat = {'grupuri': sorted(grupuri), 'adaugate': sorted(adaugate),
        'cont_schimbat': schimbat, 'fara_asteptare': asteptare,
        'asteptare_schimbata': wait_schimbat, 'cititoare_absente': absente,
        'softcsa': softcsa, 'legatura_potrivita': sorted(set(chei)),
        'cont_creat': cont_creat, 'port_pastrat': bool(port not in (b'', b'0')),
        'icam_crc_schimbat': crc_schimbat}
    rezultat.update(_info_ciclu(ciclu, al_tau, inainte_ciclu, c))
    return rezultat


def revino(cale, copie):
    """Revenire explicita dintr-o copie alaturata, verificata, cu salvarea starii de acum."""
    prefix = cale + '.hds-acces-local-'
    if not copie.startswith(prefix) or not re.fullmatch(r'[0-9a-f]{16}', copie[len(prefix):]):
        return False
    try:
        with _lacat(os.path.dirname(cale)):
            original = _citeste(copie)
            if hashlib.sha256(original).hexdigest()[:16] != copie[len(prefix):]:
                return False
            _scrie(cale, _citeste(cale), original)
        return True
    except (OSError, ValueError):
        return False


def _scrie_stare(cale, rezultat):
    # Raportul contine numai numere si stari. Nu se fac copii ale raportului.
    try:
        if json.loads(_citeste(cale)) == rezultat:
            return
    except (OSError, ValueError):
        pass
    fd, temporar = tempfile.mkstemp(prefix='.hds-acces-stare-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as f:
            json.dump(rezultat, f)
        os.replace(temporar, cale)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)


def _stare_ciclu(rezultat):
    """Numai cheile verificarii ciclului, verificate: CAID-uri de patru cifre hexa si o stare da/nu."""
    rez = {}
    ciclu = rezultat.get('ciclu')
    if isinstance(ciclu, list) and 0 < len(ciclu) <= 32 and \
            all(isinstance(c, str) and re.fullmatch(r'[0-9A-F]{4}', c) for c in ciclu):
        rez['ciclu'] = ciclu
    if rezultat.get('ciclu_al_tau') is True:
        rez['ciclu_al_tau'] = True
    return rez


def citeste_stare(dosar, radacina=''):
    try:
        rezultat = json.loads(_citeste(os.path.join(dosar, STARE)))
        if not isinstance(rezultat, dict):
            rezultat = {}
    except (OSError, ValueError):
        rezultat = {}
    if not activata(radacina):
        stare = {'oprit': True}
        stare.update(_stare_ciclu(rezultat))
        stare.update(_stare_extra(rezultat))
        return stare
    if not rezultat:
        return {}
    grupuri = rezultat.get('grupuri', [])
    if not isinstance(grupuri, list) or len(grupuri) > 64 or \
            any(type(g) is not int or not 1 <= g <= 64 for g in grupuri):
        return {}
    return rezultat


def _stare_extra(rezultat):
    """Numai cheile OSP0412A, verificate: porturi intre 1 si 65535 si cai /dev/sciN."""
    rez = {}
    for cheie in ('panou_pereche_refacuta', 'panou_pereche_incompleta'):
        if rezultat.get(cheie) is True:
            rez[cheie] = True
    vechi, nou = rezultat.get('panou_port_vechi'), rezultat.get('panou_port')
    if all(type(p) is int and 0 < p < 65536 for p in (vechi, nou)):
        rez.update(panou_port_vechi=vechi, panou_port=nou)
    pus = rezultat.get('cititor_intern')
    if isinstance(pus, list) and 0 < len(pus) <= 8 and \
            all(isinstance(d, str) and _DISPOZITIV_CARD.match(d) for d in pus):
        rez['cititor_intern'] = pus
    return rez


def _text_extra(stare, traduce):
    extra, rez = _stare_extra(stare), []
    _ = traduce
    if extra.get('panou_pereche_refacuta'):
        rez.append(_('Panoul web avea un nume fără parolă. Configurarea a fost refăcută pentru accesul local fără parolă.'))
    if extra.get('panou_pereche_incompleta'):
        rez.append(_('Panoul web are un nume fără parolă. Alegerea parolei locale a fost păstrată; verifică Parola receptorului.'))
    if 'panou_port' in extra:
        rez.append(traduce('Panoul web al modulului a trecut de pe portul %(vechi)d, folosit de receptor, pe portul %(nou)d.')
            % {'vechi': extra['panou_port_vechi'], 'nou': extra['panou_port']})
    if 'cititor_intern' in extra:
        rez.append(traduce('Cititorul de card al receptorului a fost adăugat în configurarea modulului: %s.')
            % ', '.join(extra['cititor_intern']))
    return rez


def _text_ciclu(stare, traduce):
    if 'ciclu' in stare and _stare_ciclu(stare).get('ciclu'):
        return [traduce('Verificarea ciclului cheii este pornită pentru: %s.') % ', '.join(stare['ciclu'])]
    if stare.get('ciclu_al_tau'):
        return [traduce('Verificarea ciclului cheii: cwcycle_check_enable din configurarea ta a rămas cum l-ai scris.')]
    return []


def text(stare, traduce=lambda x: x):
    if not stare:
        return ''
    if stare.get('oprit'):
        return ' '.join([traduce('Potrivirea automată a accesului local este oprită.')] + _text_ciclu(stare, traduce) +
            _text_extra(stare, traduce))
    if stare.get('eroare'):
        return traduce('Potrivirea accesului local nu s-a salvat. Verifică spațiul liber și drepturile fișierelor, apoi repornește modulul.')
    if stare.get('fara_local'):
        return ' '.join(_text_ciclu(stare, traduce) + _text_extra(stare, traduce))
    parti = []
    if stare.get('softcsa'):
        parti.append(traduce('Legătura locală potrivită pentru SoftCSA: PMT 6, cuvinte extinse 1, protocol receptor.'))
    if stare.get('cont_creat'):
        parti.append(traduce('Contul local lipsă a fost creat.'))
    if stare.get('port_pastrat'):
        parti.append(traduce('Portul DVB API configurat a fost păstrat.'))
    grupuri = stare.get('grupuri', [])
    if grupuri:
        parti.append(traduce('Acces local potrivit cu grupurile: %s.') % ', '.join(str(g) for g in grupuri))
    if stare.get('fara_asteptare'):
        parti.append(traduce('Pornire fără așteptarea cititoarelor locale absente.'))
    return ' '.join(parti + _text_ciclu(stare, traduce) + _text_extra(stare, traduce))


if __name__ == '__main__':
    import sys
    if len(sys.argv) in (3, 4):
        rezultat = potriveste(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else '')
        if rezultat:
            print('[HdsAccesLocal] ' + text(rezultat))
