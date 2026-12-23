# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Local account matching, including before Enigma2. Standard library only.

Do not publish account names, readers, addresses, or file contents. Change
only the local DVB API link, its groups, waiting for absent readers, full
preservation of ICAM words, and, only on request, checking the key cycle
in the [cache] section.

Key cycle check (config.misc.hds_acces_ciclu_cheii, No by default): on Yes, in
[cache] from <module>.conf, missing keys are added: cwcycle_check_enable = 1,
cwcycle_check_caid = <chosen CAIDs>, and cwcycle_onbad = 1 (names from cache_opts,
ncam-config-global.c and oscam-config-global.c). The module reads as a comment
only the line starting with "#", so what the image put is not marked in the file,
but in an adjacent .hds-ciclu-<module>.json: keys added with their value and CAIDs
added to the user list (only numbers and key names). At each boot, first remove only
what the image put and remained as it was (key and value, so even after a web
interface rewrite of the module), then, on Yes, add what is missing again. Keys
written by the user remain: they are not duplicated or deleted; a user's
cwcycle_check_enable that is not enabled stops any addition. For NCam
(r8 package, cwcycle-lg-other-line patch), cwcycle_onbad_lg = 1 is also added: a key
marked lg (made by card) with a broken cycle is also discarded when another line
responds to the same request. Only when discarding is enabled (cwcycle_onbad set by
image or user different from 0); an older NCam only writes to the log that it does not
know the key. OSCam does not receive it.

Web panel on a free port (OSP0412A, config.misc.hds_acces_panou_port_liber, Yes by
default): httpport from [webif] that falls on a port of the receiver or a running extension
(OpenWebif) switches to the first free port from PANOU_PORT. Internal reader
(config.misc.hds_acces_cititor_intern, Yes by default): one [reader] protocol = internal
for each /dev/sciN without a reader, once only. Both work even with automatic
matching turned off; details at _panou_si_cititor.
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
_RETEA_EXEMPLE = (_RETEA - {'constcw', 'emu', 'biss'}) | {'mgcamd'}
_CRC_ICAM = b'disablecrccws_only_for'
SETARE_CICLU = 'config.misc.hds_acces_ciclu_cheii'
SETARE_CICLU_0B00 = 'config.misc.hds_acces_ciclu_0b00'
SETARE_CICLU_CAID = 'config.misc.hds_acces_ciclu_caid'
CICLU_FABRICA = (0x183E,)
STARE_CICLU = '.hds-ciclu-%s.json'
_CICLU_ACTIVA = b'cwcycle_check_enable'
_CICLU_CAID = b'cwcycle_check_caid'
_CICLU_RAU = b'cwcycle_onbad'
_CICLU_RAU_LG = b'cwcycle_onbad_lg'
# OSP0412A (AS425, 04.12.2026): module web panel and internal reader (_panou_si_cititor).
SETARE_PORT_PANOU = 'config.misc.hds_acces_panou_port_liber'
SETARE_CITITOR = 'config.misc.hds_acces_cititor_intern'
PANOU_PORT = 8888
# Receiver ports, same as HdsPorturi.PORTURI_FIXE (FTP, SSH, Telnet, channel stream, DVB-T2 and DAB+ relays);
# file runs even before Enigma2, so it does not import the port guard (test_osp0412a test keeps them the same).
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
_PAUZA_SCI = b'# hds-missing-sci:'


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
    """Last values of requested settings. No file = {} (all factory defaults); None when it cannot be read."""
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
    if valori is None:
        return None
    mod = valori.get(cheie, b'true').lower()
    if mod == b'dmxcsa':
        try:
            from Components.HdsSoftCsa import stareDmxCsa
        except ImportError:
            from HdsSoftCsa import stareDmxCsa  # script called directly at module startup
        return 'dmxcsa' if stareDmxCsa(radacina) else True
    return mod in (b'true', b'1', b'yes')


def caid_ciclu(text):
    """CAIDs from the setting text ("183E", "183E,183D", "0x183E 183D"); empty or without any valid code = 183E."""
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
    """Keep the original user list independent of the optional 0B00 shortcut."""
    valori = _valori_setari(radacina, (SETARE_CICLU, SETARE_CICLU_CAID, SETARE_CICLU_0B00))
    if valori is None:
        return None
    da = (b'true', b'1', b'yes')
    caids = ()
    if valori.get(SETARE_CICLU, b'').lower() in da:
        caids = caid_ciclu(valori.get(SETARE_CICLU_CAID, b''))
    # The rollback marker supports at most 32 entries.
    if valori.get(SETARE_CICLU_0B00, b'').lower() in da and 0x0B00 not in caids and len(caids) < 32:
        caids += (0x0B00,)
    return caids


def _sectiuni_modul(randuri):
    """[name, start, end] as in the module's init_config: header = the entire "[...]" row, the exact name."""
    rez = []
    for i, rand in enumerate(randuri):
        t = rand.strip()
        if len(t) >= 3 and t.startswith(b'[') and t.endswith(b']'):
            if rez:
                rez[-1][2] = i
            rez.append([t[1:-1], i, len(randuri)])
    return rez


def _rand_modul(rand):
    """(key, value) as in init_config: comment is only the line starting with "#"."""
    t = rand.strip()
    if len(t) < 3 or t.startswith(b'#') or b'=' not in t or (t.startswith(b'[') and t.endswith(b']')):
        return None
    k, v = t.split(b'=', 1)
    return k.strip().lower(), v.strip()


def _cheile_cache(randuri):
    """Rows of check keys from [cache] sections: {key: [(row, value)]}, in file order."""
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
    """Like chk_ctab_ex: a CAID[&mask][:cmap] entry covers the system when (caid & mask) == CAID."""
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
    """(start until after "=", value, space, and end of line) of a key = value row."""
    return re.match(rb'([^=]*=[ \t]*)(.*?)([ \t]*(?:\r\n|\n|\r)?)\Z', rand, re.S)


def _ciclu_scoate(continut, marcaj):
    """Remove only what the image put (mark) and remained as it was: the key with the same value, CAIDs
    added to the user list, [cache] section made by the image if it remained without any key."""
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
        # End of line added by the image to the last row, when the file did not have one.
        ultimul = randuri[-1]
        randuri[-1] = ultimul[:-2] if ultimul.endswith(b'\r\n') else ultimul[:-1] if ultimul.endswith(b'\n') else ultimul
    return b''.join(randuri)


def _ciclu_pune(continut, caids, lg=False):
    """Put in [cache] only what is missing (lg: and cwcycle_onbad_lg, only for NCam). Return (content, mark or
    None, al_utilizatorului)."""
    randuri = continut.splitlines(keepends=True)
    nl = b'\r\n' if b'\r\n' in continut else b'\n'
    gasite = dict((k, v[-1]) for k, v in _cheile_cache(randuri).items())
    activa = gasite.get(_CICLU_ACTIVA)
    if activa is not None and not _numar(activa[1]):
        # User turned it off themselves, in their file: nothing added.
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
        # An empty list checks nothing (chk_ctab_ex), so adding a system only puts it up for checking.
        lipsa = [t for c, t in zip(caids, texte) if not _caid_acopera(caid[1], c)]
        if lipsa:
            m = _valoare_rand(randuri[caid[0]])
            randuri[caid[0]] = m.group(1) + m.group(2) + (b',' if m.group(2) else b'') + b','.join(lipsa) + m.group(3)
            marcaj['caid'] = [t.decode('ascii') for t in lipsa]
    rau = gasite.get(_CICLU_RAU)
    if rau is None:
        noi.append((_CICLU_RAU, b'1'))
    # NCam: also the lg key with a broken cycle is discarded when another line responds; only when discarding is
    # enabled (a user's cwcycle_onbad = 0 means log only, so the row wouldn't change anything).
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
    """(content, mark, al_utilizatorului) for the current setting; None cycle = unread settings, nothing changed.
    name: the module (for "ncam" add cwcycle_onbad_lg too)."""
    if ciclu is None:
        return continut, marcaj, False
    curat = _ciclu_scoate(continut, marcaj)
    if not ciclu:
        return curat, None, False
    return _ciclu_pune(curat, ciclu, nume == 'ncam')


def _citeste_marcaj(cale):
    """What the image put; a corrupted or foreign file means "nothing from the image" (nothing is removed)."""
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
    """No write: True when module startup would change the cycle check rows (for restart)."""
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
    """Only the local profile of the chosen module, without readers or accounts."""
    if nume not in ('oscam', 'ncam'):
        return False
    try:
        original = _citeste(os.path.join(dosar, nume + '.conf'))
        nou, rez = _profil_dvbapi(original, radacina)
        # After restart, profile may already be written, but /run is empty.
        return nou != original or (rez['softcsa'] and _boxtype_local(radacina) == b'pc'
                                   and not os.path.isfile(_cale_semn_pc(radacina)))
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
    """Positions and last values, without rewriting untouched rows."""
    randuri = continut.splitlines(keepends=True)
    sectiuni, curenta = [], None
    for i, rand in enumerate(randuri):
        r = rand.split(b'#', 1)[0].strip()
        # In this table, semicolon separates filters, not a comment.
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
            k = k.strip().lower()
            curenta['valori'][k] = v.strip()
            if curenta['nume'] == b'reader' and k == b'enable':
                # Only the last enable key counts, including for the missing-device diagnostic.
                curenta['index_enable'] = i
                curenta['pauza_sci'] = (rand.rstrip(b'\r\n') == b'enable = 0' and
                    i + 1 < len(randuri) and randuri[i + 1].startswith(_PAUZA_SCI))
    return randuri, sectiuni


def _cititoare_lipsa(actual, copie):
    """Keep the live list authoritative, including intentionally disabled readers."""
    etichete, dispozitive = set(), set()
    lipsa = []
    for continut, din_copie in ((actual, False), (copie, True)):
        randuri, sectiuni = _sectiuni(continut)
        for sectiune in sectiuni:
            if sectiune['nume'] != b'reader':
                continue
            v = sectiune['valori']
            nume = v.get(b'label', b'').lower()
            protocol = v.get(b'protocol', b'').lower()
            device = tuple(x.strip().lower() for x in v.get(b'device', b'').split(b','))
            identitate = (protocol, device, v.get(b'user', b''))
            if din_copie:
                if not nume or not protocol or v.get(b'enable', b'1') != b'1':
                    continue
                if nume in etichete or identitate in dispozitive:
                    continue
                lipsa.append(b''.join(randuri[sectiune['inceput']:sectiune['sfarsit']]))
            etichete.add(nume)
            if device[0] or v.get(b'user') or protocol in (b'emu', b'emulator'):
                dispozitive.add(identitate)
    return lipsa


def _servere(M, stari=None):
    """Resolve the editable list, never the temporary merged runtime."""
    sistem = M.SistemAcces()
    if stari is None:
        stari = M.feluri_de_aratat(sistem, pregateste=False)
    active = {(st.fel, e.sufix): e for st in stari for e in st.emulatoare
              if (e.ales or e.pids) and 'oscam' in e.sufix.lower()}
    if not active:
        return
    for loc in M.dosare_configurare(sistem, stari):
        cheie = loc['fel'], loc['sufix']
        if cheie not in active:
            continue
        dosar = loc['dosar']
        if '.hds-import' in dosar.split('/'):
            try:
                text = sistem.citeste(active[cheie].cale, M.SCRIPT_CONFIG_MAXIM)
                dosar = M.dosar_ales_ultima_data(sistem, text) or M.dosar_configurare_din_script(text)
            except (OSError, ValueError):
                continue
        if dosar and '.hds-import' not in dosar.split('/'):
            yield loc['fel'], loc['sufix'], sistem.cale(dosar.rstrip('/') + '/oscam.server')


def _plan_recuperare(cale):
    for fisier in (cale + 'Orig', cale):
        if not stat.S_ISREG(os.lstat(fisier).st_mode):
            return None
    copie = _citeste(cale + 'Orig')
    actual = _citeste(cale)
    blocuri = _cititoare_lipsa(actual, copie)
    if not blocuri:
        return None
    semn = hashlib.sha256(os.fsencode(cale) + hashlib.sha256(actual).digest() + hashlib.sha256(copie).digest()).hexdigest()
    return semn, actual, copie, blocuri


def recuperari(M, _, stari=None):
    """Only the question and its generation leave the worker."""
    oferte = []
    for fel, sufix, cale in _servere(M, stari):
        try:
            plan = _plan_recuperare(cale)
        except (OSError, ValueError):
            continue
        if plan:
            text = _("Cititoare active care lipsesc din lista %s: %d. Le adaug din copia anterioară?") % (sufix, len(plan[3]))
            oferte.append(dict(fel=fel, sufix=sufix, semn=plan[0], text=text, da=_("Da"), nu=_("Nu")))
    return oferte


def recupereaza(M, oferta):
    """Revalidate both files and module selection after explicit confirmation."""
    def tinta():
        return next((cale for fel, sufix, cale in _servere(M)
                     if (fel, sufix) == (oferta.get('fel'), oferta.get('sufix'))), None)

    try:
        cale = tinta()
        if not cale:
            return False
        with _lacat(os.path.dirname(cale)):
            plan = _plan_recuperare(cale)
            if not plan or plan[0] != oferta.get('semn'):
                return False
            _, actual, copie, blocuri = plan
            eol = b'\r\n' if b'\r\n' in actual else b'\n'
            separator = (eol if actual.endswith(b'\n') else eol * 2) if actual else b''
            nou = actual + separator + b''.join(blocuri)
            return len(nou) <= LIMITA and _scrie(cale, actual, nou,
                lambda: tinta() == cale and _citeste(cale + 'Orig') == copie)
    except (OSError, ValueError):
        return False


def rezultat_recuperare(ok, _):
    if ok:
        return _("Am adăugat cititoarele lipsă. Repornește modulul pentru a folosi lista completată.")
    return _("Nu am putut adăuga cititoarele. Verifică lista și copia anterioară.")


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
            if cheie == b'boxtype' and valoare == b'pc' and m.group(3).startswith((b'#', b';')):
                # Module reads comment from same line as part of type.
                comentariu = m.group(3).rstrip(b'\r\n')
                randuri[i] = b'#' + comentariu[1:] + nl + m.group(1) + valoare + nl
            else:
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
    """Do not let 48-bit CRC correction overwrite 64-bit ICAM words."""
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


# CAM0612A (AS537, Novaler 4K PRO, manufacturer plugin rewrites module configuration itself): each new state of a file
# rewritten by someone else leaves a copy <file>.hds-acces-local-<16 hexa> next to it before the image matches it. A plugin
# that frequently rewrites files would accumulate copies endlessly in its folder; COPII_PASTRATE remain: the oldest (state
# before the first image match, the one that counts for revert) and the newest ones.
COPII_PASTRATE = 3
_COPIE = re.compile(r'\.hds-acces-local-[0-9a-f]{16}$')


def _curata_copii(cale, pastrate=COPII_PASTRATE):
    """Delete copies of `cale` over `pastrate`: the oldest and the newest `pastrate` - 1 remain (by time). Do not discard."""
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


def _scrie(cale, vechi, nou, valideaza=None, temporar=False):
    if vechi == nou:
        return False
    exista = os.path.lexists(cale)
    if _citeste(cale, lipsa=True) != vechi:
        raise ValueError('fisier schimbat intre timp')
    s = os.stat(cale, follow_symlinks=False) if exista else None
    mod = stat.S_IMODE(s.st_mode) if s else 0o600
    if exista and not temporar:
        copie = cale + '.hds-acces-local-' + hashlib.sha256(vechi).hexdigest()[:16]
        fd, temporar_copie = tempfile.mkstemp(prefix='.hds-acces-copie-', dir=os.path.dirname(cale))
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(vechi)
                f.flush()
                os.fsync(f.fileno())
                os.chmod(temporar_copie, mod)
            # Copy name becomes visible only after its complete write.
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
            except ImportError:  # Windows tests
                pass
            else:
                fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)


# ---------------------------------------------------------------- OSP0412A: the web panel and the internal
# reader AS425 (04.12.2026, Amiko Viper 4K, 0.8.0): config.OpenWebif.port=8888, brought from the settings copy, and httpport
# = 8888 in oscam.conf: the module panel would not start at all ("couldn't bind on port 8888"); and the card in the
# receiver was not read, because oscam.server had no internal reader. Both are done here, before the module opens its
# files (at receiver boot, from the module script, and from the modules screen).

def _toate_setarile(radacina):
    """{key: value} from settings (last value of each key); {} without file; None when it cannot be read."""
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
    """Ports that a module panel cannot use, similar to a port guard (HdsPorturi.porturi_imagine and servicii_extensii):
    receiver ports (PORTURI_IMAGINE, web interface 8080, Stream Relay) and installed/active extension ports
    (config.<Extension>.port and, if https_enabled, https_port). OpenWebif without a port in settings: the port
    chosen during installation (FISIER_PORT_OPENWEBIF), otherwise 80. None if settings cannot be read."""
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
    """The first port from `de_la` upwards that is not in `ocupate` (after 65535, starting from 1025); None if none are available."""
    for p in itertools.chain(range(de_la, 65536), range(1025, de_la)):
        if p not in ocupate:
            return p
    return None


def _port_panou(c, ocupate):
    """(configuration, old port, new port): httpport from [webif] that is in `ocupate` moves to port_liber; only digits,
    "+" (HTTPS), spaces, and the row comment remain. A disabled panel (0) or a user-chosen port that does not conflict
    with anything remains. No change: (c, None, None)."""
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


def pereche_cititoare(fel, sufix):
    """Return compatible native file names and fallback directories for a one-time reader copy."""
    if fel != 'softcam':
        return None
    if sufix.lower().startswith('oscam'):
        return dict(tinta='oscam', destinatie='OSCam' + sufix[5:], sursa='ncam', nume='NCam',
                    variante=('ncam',))
    if sufix.lower().startswith('ncam'):
        return dict(tinta='ncam', destinatie='NCam' + sufix[4:], sursa='oscam', nume='OSCam',
                    variante=('oscam', 'oscam-emu', 'oscam-smod', 'oscam-modern'))
    return None


def _citeste_cititor(cale):
    """Devices already added once by the image (list); a corrupted or missing file = []."""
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
    """The lowest group of the local account (user from [dvbapi], otherwise dvbapi), or 1."""
    dvb = [s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']
    local = (dvb[-1]['valori'].get(b'user') if dvb else None) or b'dvbapi'
    for s in reversed(_sectiuni(u)[1]):
        if s['nume'] == b'account' and s['valori'].get(b'user') == local:
            grupuri = _grupuri(s['valori'].get(b'group', b''))
            if grupuri:
                return min(grupuri)
    return 1


def _cititori_absenti(r, radacina, activ):
    """Pause only missing internal SCI devices. Keep the original enable line for exact recovery."""
    if b'/dev/sci' not in r or (not activ and _PAUZA_SCI not in r):
        return r
    randuri, sectiuni = _sectiuni(r)
    for s in sectiuni:
        v = s['valori']
        if s['nume'] != b'reader' or v.get(b'protocol', b'').lower() != b'internal':
            continue
        device = os.fsdecode(v.get(b'device', b''))
        if not _DISPOZITIV_CARD.fullmatch(device):
            continue
        absent = False
        if activ:
            try:
                os.stat(radacina + device)
            except FileNotFoundError:
                absent = True
            except OSError:
                continue
        start, stop = s['inceput'] + 1, s['sfarsit']
        i = s.get('index_enable')
        if absent and v.get(b'enable', b'1') == b'1':
            nl = b'\r\n' if randuri[start - 1].endswith(b'\r\n') else b'\n'
            if i is None:
                randuri[start - 1] += b'enable = 0' + nl + _PAUZA_SCI + nl
            else:
                # An explicit re-enable supersedes a previous automatic pause.
                if i + 1 < stop and randuri[i + 1].startswith(_PAUZA_SCI):
                    randuri[i + 1] = b''
                randuri[i] = b'enable = 0' + nl + _PAUZA_SCI + randuri[i]
        elif not absent and s.get('pauza_sci'):
            original = randuri[i + 1][len(_PAUZA_SCI):]
            if not original.strip() or re.fullmatch(rb'(?i)\s*enable\s*=\s*1\s*([#;].*)?\s*', original):
                randuri[i] = original if original.strip() else b''
                randuri[i + 1] = b''
    return b''.join(randuri)


def _card_sci(cale):
    """Query presence only. An unsupported or busy device is not an empty slot."""
    try:
        import fcntl
        import sys
        # Linux SCI GET_IS_CARD_PRESENT: _IOW('s', 8, uint32_t).
        machine = os.uname().machine.lower()
        write = 0x80000000 if machine.startswith(('mips', 'ppc', 'powerpc', 'sparc')) else 0x40000000
        fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
        try:
            if not stat.S_ISCHR(os.fstat(fd).st_mode):
                return None
            data = bytearray(b'\xff' * 4)
            if fcntl.ioctl(fd, write | 0x47308, data) == 0:
                status = int.from_bytes(data, sys.byteorder)
                if status in (0, 1):
                    return bool(status)
        finally:
            os.close(fd)
    except (ImportError, OSError, AttributeError, OverflowError):
        pass
    return None


_SLOT_GOL = b'# hds-empty-sci '


def _sloturi_generate(lines, sections, pus):
    """Recognize only generated readers. Keep manual settings and explicit stops intact."""
    for section in sections:
        v = section['valori']
        device = os.fsdecode(v.get(b'device', b''))
        if section['nume'] != b'reader' or device not in DISPOZITIVE_CARD or v.get(b'protocol') != b'internal':
            continue
        i = section['inceput']
        nl = b'\r\n' if lines[i].endswith(b'\r\n') else b'\n'
        marker = _SLOT_GOL + device.encode('ascii') + nl + b'enable = 0' + nl
        paused = b''.join(lines[i + 1:i + 3]) == marker
        label = b'card-' + os.path.basename(device).encode('ascii')
        generated = device in pus and re.fullmatch(label + rb'(?:-hds)*', v.get(b'label', b'')) and v.get(b'detect') == b'cd'
        if paused:
            generated = generated and not any(re.match(rb'(?i)\s*enable\s*=', line)
                for line in lines[i + 3:section['sfarsit']])
        elif b'enable' in v:
            continue
        if paused or generated:
            yield i, device, marker, paused, generated


def _sloturi_ncam(r, pus, radacina, activ):
    """Pause an empty slot at launch, restoring the original reader on any uncertain result."""
    if b'/dev/sci' not in r or (not pus and _SLOT_GOL not in r):
        return r
    lines, sections = _sectiuni(r)
    for i, device, marker, paused, generated in _sloturi_generate(lines, sections, pus):
        empty = activ and generated and _card_sci(radacina + device) is False
        if paused and not empty:
            lines[i + 1] = lines[i + 2] = b''
        elif empty and not paused:
            lines[i] += marker
    return b''.join(lines)


def sloturi_in_asteptare(dosar, radacina):
    """Called by the existing module monitor only for the selected, running NCam."""
    pus = _citeste_cititor(os.path.join(dosar, STARE_CITITOR % 'ncam'))
    if pus and activata(radacina, SETARE_CITITOR):
        r = _citeste(os.path.join(dosar, 'ncam.server'), lipsa=True)
        if _SLOT_GOL in r:
            lines, sections = _sectiuni(r)
            return [d for _, d, _, paused, generated in _sloturi_generate(lines, sections, pus) if paused and generated]
    return []


def _cititor_intern(r, c, u, pus, radacina):
    """Add each detected slot once. Even a disabled reader reserves its device."""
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
            r += (b'' if r.endswith(b'\n') else nl) + nl     # an empty line between the user's reader and ours
        r += nl.join((b'[reader]', b'label = ' + eticheta, b'protocol = internal', b'device = ' + d.encode('ascii'),
            b'detect = cd', b'group = ' + grup, b''))
    return r, noi


def _pereche_panou(continut, radacina):
    """The name without a password stops HTTP. Does not remove any password or access choice."""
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
        protejat = False  # existing default choice: no password on the home network
    except (OSError, ValueError):
        protejat = True
    if protejat:
        return continut, {'panou_pereche_incompleta': True}
    for i in nume:
        nl = b'\r\n' if randuri[i].endswith(b'\r\n') else b'\n' if randuri[i].endswith(b'\n') else b''
        randuri[i] = randuri[i].split(b'=', 1)[0] + b'=' + nl
    return b''.join(randuri), {'panou_pereche_refacuta': True}


def _panou_si_cititor(dosar, nume, radacina, port_da, cititor_da, verifica=False):
    """Under lock, before account matching: panel port (port_da) and internal reader (cititor_da). Returns only numbers
    and device paths. An error does not stop startup: the module starts with the files as they were. verifica=True:
    nothing written, only True if there is something to change (no lock; with automatic matching disabled, neither the
    lock nor the state is written when there is nothing to do)."""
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
    # the two parts each have their own attempt: a missing or corrupted configuration does not stop the reader, and vice versa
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
        server = os.path.join(dosar, nume + '.server')
        r = _citeste(server, lipsa=True)
        nou, noi = _cititori_absenti(r, radacina, cititor_da), []
        if cititor_da or nume == 'ncam':
            marcaj = os.path.join(dosar, STARE_CITITOR % nume)
            pus = _citeste_cititor(marcaj)
            if cititor_da:
                nou, noi = _cititor_intern(nou, _citeste(conf, lipsa=True),
                    _citeste(os.path.join(dosar, nume + '.user'), lipsa=True), pus, radacina)
            if nume == 'ncam':
                nou = _sloturi_ncam(nou, pus + noi, radacina, cititor_da)
        if verifica:
            return nou != r
        if nou != r:
            exista = os.path.lexists(server)
            _scrie(server, r, nou, valideaza=lambda: activata(radacina, SETARE_CITITOR) == cititor_da and
                _cititori_absenti(nou, radacina, cititor_da) == nou)
            if noi:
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


def _cale_semn_pc(radacina):
    return os.path.join(radacina or '/', 'run', 'hds-csa-pc')


def _semn_pc(radacina, rezultat):
    # Only CA PMT address format, no module data. Read once at connect,
    # does not change format of an already started connection.
    cale = _cale_semn_pc(radacina)
    if rezultat.get('softcsa') and _boxtype_local(radacina) == b'pc':
        os.makedirs(os.path.dirname(cale), exist_ok=True)
        _scrie_stare(cale, True)
        rezultat['softcsa_pc'] = True
    elif os.path.isfile(cale):
        os.unlink(cale)


def _port_explicit(randuri, dvb):
    return any(kv and kv[0] == b'listen_port' and kv[1] not in (b'', b'0')
               for s in dvb for kv in (_rand_modul(r.split(b'#', 1)[0].split(b';', 1)[0])
                                      for r in randuri[s['inceput'] + 1:s['sfarsit']]))


def _boxtype_local(radacina):
    if os.name == 'nt' and os.path.isfile(radacina + '/usr/share/hdsatelit/acces-windows'):
        return b'pc-nodmx'
    try:
        from Components.HdsPlatforma import masinaDinReguli, tipPlaca
    except ImportError:
        # UNR1712D: FAC1612A import fallback kept together with the FAI1612A board check.
        from HdsPlatforma import masinaDinReguli, tipPlaca
    masina = masinaDinReguli(radacina) or tipPlaca(radacina)
    # These cards use same demux SM1. Filters remain on receiver,
    # but module also delivers regular CSA on local protocol link 3.
    if masina in ('xcyber', 'gtcombo', 'gtxcombo') and _softcsa_setare(radacina) != 'dmxcsa':
        return b'pc'
    # RBX2012A: the HK1 RBOX R1 has no hardware demux either (kernel software demux of the USB tuners), like the PC
    if masina in ('hdspc', 'hk1rboxr1') or (radacina == '/' and os.environ.get('HDS_PC') == '1'):
        return b'pc-nodmx'
    return b'dreambox'


def _separa_note_dvbapi(continut):
    """OSCam can read # and note as part of value. Keep note on separate line."""
    if b'#' not in continut or b'\x00' in continut:
        return continut
    randuri, sectiuni = _sectiuni(continut)
    for sectiune in sectiuni:
        if sectiune['nume'] != b'dvbapi':
            continue
        for i in range(sectiune['inceput'] + 1, sectiune['sfarsit']):
            rand = randuri[i]
            valoare, semn, nota = rand.partition(b'#')
            if not semn or not re.fullmatch(
                    rb'[ \t]*(?:enabled|pmt_mode|extended_cw_api|boxtype)[ \t]*=[ \t]*[\w-]+[ \t]*',
                    valoare, re.I):
                continue
            text = nota.rstrip(b'\r\n')
            final = nota[len(text):]
            randuri[i] = semn + text + (final or b'\n') + valoare.rstrip(b' \t') + final
    return b''.join(randuri)


def _profil_dvbapi(continut, radacina, nativ=True):
    """Technical keys only. Do not deduce readers from an unknown access format."""
    rez = {'softcsa': False, 'legatura_potrivita': []}
    alegere = _softcsa_setare(radacina)
    if alegere is None:
        return continut, rez
    oprita = nativ and alegere is False
    dmx = alegere == 'dmxcsa'
    if not oprita and (not nativ or not activata(radacina) or not activata(radacina, 'config.misc.hds_acces_softcsa_om') or
            (not dmx and not os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa'))):
        return continut, rez
    # An error page, binary format, or ambiguous header is not INI.
    if b'\x00' in continut or any(x < 32 and x not in (9, 10, 13) or x > 126 for x in continut):
        # UTF-8 comments are allowed; only active lines must be ASCII.
        active = b'\n'.join(r for r in _separa_note_dvbapi(continut).splitlines()
                            if not r.lstrip().startswith((b'#', b';')))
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
        # Explicit disabling is effective even with automatic matching disabled.
        for sectiune in reversed([s for s in _sectiuni(continut)[1] if s['nume'] == b'dvbapi']):
            if (sectiune['valori'].get(b'boxtype') == b'pc' and _boxtype_local(radacina) == b'pc'
                    and not _port_explicit(randuri, dvb)):
                continut = _pune(continut, sectiune, b'boxtype', b'dreambox')
                rez['legatura_potrivita'].append('boxtype')
            for cheie, valoare in ((b'pmt_mode', b'6'), (b'extended_cw_api', b'1')):
                # We re-read the section after each edit: row positions may change.
                actuala = next(s for s in _sectiuni(continut)[1] if s['inceput'] == sectiune['inceput'])
                if actuala['valori'].get(cheie) == valoare:
                    continut = _pune(continut, actuala, cheie, b'0')
                    rez['legatura_potrivita'].append(cheie.decode('ascii'))
        return continut, rez
    # No duplicate section can hide an explicitly requested port.
    if _port_explicit(randuri, dvb):
        rez['port_pastrat'] = True
        return continut, rez
    nou = _separa_note_dvbapi(continut)
    chei = []
    for k, v in ((b'pmt_mode', b'0' if dmx else b'6'), (b'extended_cw_api', b'1'), (b'boxtype', _boxtype_local(radacina))):
        for s in reversed([s for s in _sectiuni(nou)[1] if s['nume'] == b'dvbapi']):
            # All occurrences of the key, including duplicates in the same section.
            schimbat = _pune(nou, s, k, v)
            if schimbat != nou:
                chei.append(k.decode('ascii'))
                nou = schimbat
    rez.update(softcsa=not dmx, legatura_potrivita=sorted(set(chei)))
    if dmx:
        rez['dmxcsa'] = True
    return nou, rez


def in_dosar_programe(dosar, radacina=''):
    """Configuration not written next to executables, not even via an alias."""
    baza = os.path.join(radacina or os.sep, 'usr', 'softcams')
    for normal in (os.path.abspath, os.path.realpath):
        cale = os.path.normcase(normal(dosar))
        programe = os.path.normcase(normal(baza))
        if cale == programe or cale.startswith(programe + os.sep):
            return True
    return False


def potriveste_profil(dosar, nume, radacina='', nativ=True, valideaza=None):
    rez = _potriveste_profil(dosar, nume, radacina, nativ, valideaza)
    if 'softcsa' in rez:
        try:
            _semn_pc(radacina, rez)
        except (OSError, ValueError):
            return {'eroare': True}
    return rez


def _potriveste_profil(dosar, nume, radacina='', nativ=True, valideaza=None):
    """Revalidation at update/start. Do not open .user/.server and do not change accounts.

    The caller confirms the choice just before writing. Copy and replace are
    atomic; _scrie re-reads the original and temporary files before os.replace.
    """
    if nume not in ('oscam', 'ncam') or not os.path.isabs(dosar) or in_dosar_programe(dosar, radacina):
        return {}
    try:
        with _lacat(dosar):
            if valideaza is not None and not valideaza():
                return {'anulat': True}
            cale = os.path.join(dosar, nume + '.conf')
            original = _citeste(cale)
            pornita = _softcsa_setare(radacina)
            nou, rez = _profil_dvbapi(original, radacina, nativ)
            if rez.get('softcsa') and _boxtype_local(radacina) == b'pc':
                rez['softcsa_pc'] = True
            if valideaza is not None and not valideaza():
                return {'anulat': True}
            def inca_admis():
                return (valideaza is None or valideaza()) and \
                    pornita is not None and _softcsa_setare(radacina) == pornita and \
                    (not pornita or (activata(radacina) and
                    activata(radacina, 'config.misc.hds_acces_softcsa_om') and
                    (pornita == 'dmxcsa' or os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa'))))
            if _scrie(cale, original, nou, valideaza=inca_admis):
                # Web page and screen read same report, including
                # after a profile-only restart. Keep results independent.
                stare = citeste_stare(dosar, radacina)
                for cheie in ('eroare', 'fara_local', 'port_pastrat'):
                    stare.pop(cheie, None)
                stare.update(rez)
                try:
                    _scrie_stare(os.path.join(dosar, STARE), stare)
                except OSError:
                    # Configuration already saved. Report must not
                    # prevent module from reloading profile.
                    pass
            return rez
    except (OSError, ValueError):
        return {'eroare': True}


def _cititoare_directe(continut):
    """Versioned launchers read the selected file directly, without the private import step."""
    randuri, sectiuni = _sectiuni(continut)
    parti, cursor = [], 0
    for sectiune in sectiuni:
        v = sectiune['valori']
        if (sectiune['nume'] != b'reader' or v.get(b'enable', b'1') != b'1'
                or v.get(b'protocol', b'').lower() not in (b'cccam', b'cccam_ext', b'cccam_mcs')
                or v.get(b'inactivitytimeout') != b'1'):
            continue
        # Edit each block in isolation. Keep all other line indices and bytes intact.
        start, end = sectiune['inceput'], sectiune['sfarsit']
        bloc = b''.join(randuri[start:end])
        local = {'inceput': 0, 'sfarsit': end - start}
        bloc = _pune(bloc, local, b'inactivitytimeout', b'0')
        bloc = _pune(bloc, local, b'ccckeepalive', b'1')
        parti.extend(randuri[cursor:start])
        parti.append(bloc)
        cursor = end
    parti.extend(randuri[cursor:])
    return b''.join(parti)


def potriveste_cititoare_directe(dosar, radacina, valideaza=None):
    def admis():
        return (valideaza is None or valideaza()) and activata(radacina)

    if os.path.isabs(dosar) and admis():
        with _lacat(dosar):
            server = os.path.join(dosar, 'oscam.server')
            vechi = _citeste(server, lipsa=True)
            _scrie(server, vechi, _cititoare_directe(vechi), valideaza=admis)


# OSW2012A: oscam.conf / ncam.conf with a section written twice ([global], [dvbapi], [webif], [streamrelay] ... each
# once more lower in the file, e.g. a whole starting configuration pasted under an older one). Every section of these
# files is single; the module reads the file top to bottom, so for a key repeated in a later copy of a section the
# LAST value counts (seen on the H8.2H Plus: logfile of the second [global] in use), except the "+" (HTTPS) of
# httpport, which stays once set (the same receiver serves HTTPS on "+8888" then "8888"). Before each module start
# the copies are folded into the first one, with the values the module really uses; the old file stays next to it
# (<file>.hds-acces-local-<hash>). The .server / .user files (where [reader] / [account] repeat) are never touched.
_SECTIUNI_REPETABILE = frozenset((b'reader', b'account'))


def _rand_cheie(rand):
    """Lower-case key of a 'key = value' line, or None (comment, empty line, header)."""
    r = rand.strip()
    if not r or r.startswith((b'#', b';', b'[')) or b'=' not in r:
        return None
    return r.split(b'=', 1)[0].strip().lower() or None


def _valoare_neta(rand):
    return rand.split(b'=', 1)[1].split(b'#', 1)[0].strip()


def uneste_sectiuni_dublate(continut):
    """(new content, [section names folded]) for a configuration whose single sections appear more than once;
    (content, []) when nothing repeats. Only key lines and headers of the later copies go away; comments stay."""
    randuri, sectiuni = _sectiuni(continut)
    pe_nume = {}
    for s in sectiuni:
        if s['nume'] not in _SECTIUNI_REPETABILE:
            pe_nume.setdefault(s['nume'], []).append(s)
    dublate = {n: l for n, l in pe_nume.items() if len(l) > 1}
    if not dublate:
        return continut, []
    nl = b'\r\n' if b'\r\n' in continut else b'\n'
    sterse, inlocuite, adaugate = set(), {}, {}
    for nume, lista in dublate.items():
        castig, ordine, ssl = {}, [], False
        for s in lista:
            for i in range(s['inceput'] + 1, s['sfarsit']):
                k = _rand_cheie(randuri[i])
                if k is None:
                    continue
                if k not in castig:
                    ordine.append(k)
                castig[k] = randuri[i].rstrip(b'\r\n')
                if nume == b'webif' and k == b'httpport' and _valoare_neta(randuri[i]).startswith(b'+'):
                    ssl = True
        if ssl and b'httpport' in castig:
            v = _valoare_neta(castig[b'httpport'])
            if v and v != b'0' and not v.startswith(b'+'):
                castig[b'httpport'] = re.sub(rb'=([ \t]*)', lambda m: b'=' + m.group(1) + b'+',
                    castig[b'httpport'], count=1)
        prima = lista[0]
        in_prima = set()
        ultima_cheie = prima['inceput']
        for i in range(prima['inceput'] + 1, prima['sfarsit']):
            k = _rand_cheie(randuri[i])
            if k is None:
                continue
            ultima_cheie = i
            in_prima.add(k)
            if randuri[i].rstrip(b'\r\n') != castig[k]:
                inlocuite[i] = castig[k] + nl
        adaugate[ultima_cheie] = [castig[k] + nl for k in ordine if k not in in_prima]
        for s in lista[1:]:
            sterse.add(s['inceput'])
            for i in range(s['inceput'] + 1, s['sfarsit']):
                if _rand_cheie(randuri[i]) is not None:
                    sterse.add(i)
    iesire = []
    for i, rand in enumerate(randuri):
        if i not in sterse:
            rand = inlocuite.get(i, rand)
            if i in adaugate and adaugate[i] and not rand.endswith((b'\n', b'\r')):
                rand += nl
            iesire.append(rand)
        iesire.extend(adaugate.get(i, ()))
    return b''.join(iesire), sorted(n.decode('ascii', 'replace') for n in dublate)


def _uneste_dublate(dosar, nume, verifica=False):
    """Folds the repeated sections of <dosar>/<nume>.conf in place (with the side copy). With verifica=True only says
    whether there is anything to fold. Returns the folded section names."""
    cale = os.path.join(dosar, nume + '.conf')
    if not os.path.isfile(cale) or os.path.islink(cale):
        return []
    try:
        vechi = _citeste(cale)
    except (OSError, ValueError):
        if verifica:
            return []
        raise
    nou, unite = uneste_sectiuni_dublate(vechi)
    if unite and not verifica:
        _scrie(cale, vechi, nou)
    return unite


def potriveste(dosar, nume, radacina='', nativ=True):
    """OSCam/NCam; called only at startup, under lock, no private data in result."""
    if nume not in ('oscam', 'ncam') or not os.path.isabs(dosar) or in_dosar_programe(dosar, radacina):
        return {}
    automat = activata(radacina)
    ciclu = ciclu_cerut(radacina)
    port_da = activata(radacina, SETARE_PORT_PANOU)
    cititor_da = activata(radacina, SETARE_CITITOR)
    oprita = nativ and _softcsa_setare(radacina) is False
    # Cycle check, panel port, and internal reader are separate user choices: they work even with automatic matching
    # disabled. In that case, when there is nothing to do, nothing is written (neither the lock nor the state).
    if not oprita and not automat and not ciclu and not os.path.lexists(os.path.join(dosar, STARE_CICLU % nume)) and \
            not _panou_si_cititor(dosar, nume, radacina, port_da, cititor_da, verifica=True) and \
            not _uneste_dublate(dosar, nume, verifica=True):
        return {'oprit': True}
    try:
        with _lacat(dosar):
            # OSW2012A: repeated sections folded first, so every later step sees one section of each
            unite = _uneste_dublate(dosar, nume)
            if oprita:
                cale_conf = os.path.join(dosar, nume + '.conf')
                original = _citeste(cale_conf)
                nou, _rez = _profil_dvbapi(original, radacina, nativ)
                _scrie(cale_conf, original, nou,
                    valideaza=lambda: _softcsa_setare(radacina) is False)
            extra = _panou_si_cititor(dosar, nume, radacina, port_da, cititor_da)
            rezultat = _potriveste(dosar, nume, radacina, nativ, automat, ciclu)
            rezultat.update(extra)
            if unite:
                rezultat['sectiuni_unite'] = unite
            _semn_pc(radacina, rezultat)
            cale = os.path.join(dosar, STARE)
            _scrie_stare(cale, rezultat)
            return rezultat
    except (OSError, ValueError):
        # The exception is not displayed either: it may contain a configuration line.
        try:
            _scrie_stare(os.path.join(dosar, STARE), {'eroare': True})
        except (OSError, ValueError):
            pass
        return {'eroare': True}


def _info_ciclu(ciclu, al_tau, inainte, dupa):
    """Numbers and states only: checked systems, key disabled by user, change made now."""
    rez = {}
    if ciclu and not al_tau:
        rez['ciclu'] = ['%04X' % c for c in ciclu]
    if ciclu and al_tau:
        rez['ciclu_al_tau'] = True
    if inainte != dupa:
        rez['ciclu_schimbat'] = True
    return rez


def _scrie_conf(conf, original, nou, cale_ciclu, marcaj, marcaj_nou):
    """Configuration, then what the image added; if the latter cannot be written, the configuration reverts."""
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
    """Automatic matching disabled or no DVB API: cycle check only."""
    c, marcaj_nou, al_tau = _ciclu(original_conf, marcaj, ciclu, nume)
    _scrie_conf(conf, original_conf, c, cale_ciclu, marcaj, marcaj_nou)
    rezultat.update(_info_ciclu(ciclu, al_tau, original_conf, c))
    return rezultat


def _cititoare_pentru_acces(server, nume):
    """Return usable sections and the number of disabled NCam network templates."""
    original = _citeste(server, lipsa=True)
    randuri, sectiuni = _sectiuni(original)
    if nume != 'ncam':
        return sectiuni, 0
    pastrate = []
    exemple_oprite = 0
    schimbat = False
    for s in sectiuni:
        v = s['valori']
        if s['nume'] != b'reader' or not re.fullmatch(rb'host[ \t]*,[ \t]*port', v.get(b'device', b''), re.I):
            pastrate.append(s)
            continue
        protocol = v.get(b'protocol', b'').lower().decode('ascii', 'replace')
        if protocol not in _RETEA_EXEMPLE:
            pastrate.append(s)
            continue
        # Both the menu and the launch script may prepare the same file.
        # Report the resulting state even when the second pass changes nothing.
        activ = v.get(b'enable', b'1')
        if activ == b'0':
            exemple_oprite += 1
            continue
        if activ != b'1':
            continue
        # Keep line indexes stable across sections, including repeated labels.
        start = s['inceput']
        if b'enable' in v:
            for i in range(s['sfarsit'] - 1, start, -1):
                if re.match(rb'[ \t]*enable[ \t]*=', randuri[i], re.I):
                    randuri[i] = randuri[i].replace(b'1', b'0', 1)
                    break
        else:
            nl = b'\r\n' if randuri[start].endswith(b'\r\n') else b'\n'
            randuri[start] += b'enable = 0' + nl
        exemple_oprite += 1
        schimbat = True
    if schimbat:
        _scrie(server, original, b''.join(randuri))
    return pastrate, exemple_oprite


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
    cititoare, exemple_oprite = _cititoare_pentru_acces(server, nume)
    raport = {'exemple_oprite': exemple_oprite} if exemple_oprite else {}
    _, sectiuni = _sectiuni(c)
    dvb = [s for s in sectiuni if s['nume'] == b'dvbapi']
    # A configuration without DVB API is handled by the screen dedicated to its activation.
    if not dvb or dvb[-1]['valori'].get(b'enabled', b'0') != b'1':
        raport['fara_local'] = True
        return _numai_ciclu(conf, original_conf, cale_ciclu, marcaj, ciclu, raport, nume)
    alegere = _softcsa_setare(radacina) if nativ else None
    softcsa = alegere is True and os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa') and \
        activata(radacina, 'config.misc.hds_acces_softcsa_om')
    # A listening port is an explicitly requested external link. We do not cut it.
    port_explicit = _port_explicit(c.splitlines(keepends=True), dvb)
    softcsa = softcsa and not port_explicit
    chei = []
    if alegere == 'dmxcsa':
        c, profil = _profil_dvbapi(c, radacina, nativ)
        chei = profil['legatura_potrivita']
    if softcsa:
        c = _separa_note_dvbapi(c)
        for k, v in ((b'pmt_mode', b'6'), (b'extended_cw_api', b'1'),
                     (b'boxtype', _boxtype_local(radacina))):
            for s in reversed([s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']):
                nou = _pune(c, s, k, v)
                if nou != c:
                    c = nou
                    chei.append(k.decode('ascii'))
        dvb = [s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']
    local = dvb[-1]['valori'].get(b'user', b'dvbapi') or b'dvbapi'
    grupuri, absente, locale, necunoscute = set(), 0, 0, 0
    for s in cititoare:
        v = s['valori']
        if s['nume'] != b'reader':
            continue
        grupuri.update(_grupuri(v.get(b'group', b'')))
        if v.get(b'enable', b'1') == b'0':
            if s.get('pauza_sci') and v.get(b'protocol', b'').lower() == b'internal':
                absente += 1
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
        # A local account is necessary even when accesses will be imported later.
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
    # The account is prepared before the link. On error, we revert only over
    # the bytes written by us, never over an import made in the meantime.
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
        'cont_creat': cont_creat, 'port_pastrat': port_explicit,
        'icam_crc_schimbat': crc_schimbat}
    rezultat.update(raport)
    rezultat.update(_info_ciclu(ciclu, al_tau, inainte_ciclu, c))
    return rezultat


def revino(cale, copie):
    """Explicit revert from a verified side-by-side copy, saving the current state."""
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
    # The report contains only numbers and states. No copies of the report are made.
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
    """Cycle check keys only, verified: four-digit hex CAIDs and a yes/no state."""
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
    """OSP0412A keys only, verified: ports between 1 and 65535 and /dev/sciN paths."""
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
    exemple = stare.get('exemple_oprite')
    if type(exemple) is int and exemple > 0:
        rez.append(_('Cititoare oprite: %d. Adresa și portul au rămas necompletate.') % exemple)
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
    if stare.get('softcsa') and stare.get('softcsa_pc') is True:
        parti.append(traduce('SoftCSA') + ' (PMT 6, extended_cw_api = 1, boxtype = pc).')
    elif stare.get('softcsa'):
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


def jurnal_adaptor(dosar):
    """Replace the adapter's terminal-only default once, keeping user log destinations."""
    cale = os.path.join(dosar, 'oscam.conf')
    if not os.path.isfile(cale) or os.path.islink(cale):
        return
    with _lacat(dosar):
        vechi = _citeste(cale)
        randuri, sectiuni = _sectiuni(vechi)
        globale = [s for s in sectiuni if s['nume'] == b'global']
        if len(globale) != 1:
            return
        s = globale[0]
        # A semicolon can separate multiple log destinations. Check the full value.
        for rand in randuri[s['inceput'] + 1:s['sfarsit']]:
            pereche = _rand_modul(rand)
            if pereche and pereche[0] == b'logfile' and pereche[1] not in (b'', b'/dev/tty'):
                return
        nou = _pune(vechi, s, b'logfile', b'/tmp/oscam.log')
        if s['valori'].get(b'disablelog', b'0') != b'0':
            nou = _pune(nou, s, b'disablelog', b'0')
        limita = s['valori'].get(b'maxlogsize', b'')
        if not limita.isdigit() or not limita.strip(b'0'):
            nou = _pune(nou, s, b'maxlogsize', b'1000')
        _scrie(cale, vechi, nou)


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == '--jurnal-adaptor':
        jurnal_adaptor(sys.argv[2])
    elif len(sys.argv) in (3, 4):
        rezultat = potriveste(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else '')
        if rezultat:
            print('[HdsAccesLocal] ' + text(rezultat))
