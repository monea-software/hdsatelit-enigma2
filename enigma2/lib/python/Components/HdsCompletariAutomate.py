# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Packages removed for space come back on their own on external storage, from the signed feed.

CAN2112B: without a stick the user sees what is missing, in words, and may put it in internal memory too, as much as fits. The same
picture and the same two actions are on TV (Screens/HdsCompletari.py) and in the browser (/image-additions, HdsWebControl/
completari_web.py). Everything slow runs on one worker thread (Manager); the interface thread only reads the last picture."""
import json
import os
import re
import threading
import time

CONFIG = 'etc/hds-completari-automate'
ANUNT = 'etc/enigma2/hds-completari-stick-anunt.json'
_PACHET = re.compile(r'^[a-z0-9][a-z0-9+.-]*$')
# CAN2212A: empty since 0.8.2, and the OAWeather plugin takes its place; the list of a receiver updated from 0.8.0 still names it
_GOALE = frozenset(('enigma2-hdsatelit-oaweather-compat',))
_CEAS = []
# (key, moment of the next attempt or None): what was already checked and does not go to the feed again
_VERIFICAT = None
# {group: moment of the next automatic attempt}: refused in internal memory by the feed or by opkg
_REFUZATE = {}
# {group: {'lipseste': what the feed does not have, 'drivere': only for internal memory, 'loc': no room on the stick, 'amanat': only
# for now, 'plan': only calculated, nobody asked for it yet}}: why the last attempt did not bring it. The exact cause is in the log (HdsLimbaRestaurare); the screen says it in words.
_MOTIVE = {}
REINCERCARE_MS, REPEDE_MS = 300000, 60000
REFUZ_S = 6 * 3600
MARIMI_S = 600
RECITIRE_S = 5
# CAN2112B: False = nothing to say, True = something is missing and the user was not told (the main menu opens the screen, once),
# None = the user has just seen the screen (Manager.executa writes it to ANUNT, on the worker thread).
DE_ARATAT = [False]


def N_(text):
    return text


# What the user reads instead of package names. The first match wins; the order is also the order of entering internal memory.
GRUPE = (
    ('limbi', N_('Limbile meniurilor'), ('enigma2-hdsatelit-po-',)),
    ('ajutor', N_('Ajutorul receptorului'), ('hdsatelit-ajutor', 'hdsatelit-cauta-')),
    ('usb', N_('Wi-Fi, Bluetooth și tunere pe USB'), ('hdsatelit-wifi-usb', 'hdsatelit-bluetooth-usb', 'hdsatelit-tunere-usb',
        'wpa-supplicant', 'wireless-tools', 'bluez5', 'usb-modeswitch')),
    ('navigator', N_('Navigatorul web'), ('hds-navigator', 'enigma2-plugin-extensions-hdsatelit-browser')),
    ('ocr', N_('Citirea subtitrărilor care sunt imagini'), ('hds-ocr',)),
    ('voce', N_('Vocea care citește subtitrările'), ('hds-edge-tts', 'hds-vorbire', 'hds-paul')),
    ('film', N_('Redarea filmelor, DVD și Blu-ray'), ('gstreamer1.0-', 'ffmpeg', 'hds-software-video', 'libdvd', 'libdreamdvd',
        'libaacs', 'libbluray', 'libfaad', 'libtwolame', 'twolame')),
    ('internet', N_('YouTube și subtitrări de pe internet'), ('enigma2-hdsatelit-youtube', 'hdsatelit-opensubtitles')),
    ('calibrare', N_('Imaginile pentru reglarea televizorului'), ('hds-calibration-',)),
    ('tableta', N_('Afișajul pe telefon sau tabletă'), ('enigma2-hdsatelit-afisaj-tableta',)),
    ('vpn', 'Tailscale, ZeroTier, VPN', ('hdsatelit-tailscale', 'hdsatelit-zerotier', 'openvpn', 'wireguard-tools', 'openresolv')),
    ('pluginuri', N_('Pluginuri'), ('enigma2-plugin-',)),
    ('discuri', N_('Unelte pentru stickuri și discuri'), ('sg3-utils', 'sdparm', 'parted', 'gptfdisk', 'exfatprogs', 'fuse-exfat',
        'ntfs-3g', 'mtools')),
    ('altele', N_('Alte componente'), ('',)),
)
# where the packages of a group are now
INTERN, PE_STICK, STICK_SCOS, LIPSA, INDISPONIBIL = 'intern', 'stick', 'stick-scos', 'lipsa', 'indisponibil'
DE_PUS = (LIPSA, STICK_SCOS)


def _(text):
    from Components import HdsLimbaRestaurare as R
    return R._t(text)


def pachete(rad='/'):
    try:
        with open(os.path.join(rad, CONFIG), encoding='utf-8') as stream:
            text = stream.read(16385)
        if len(text) > 16384:
            return []
        names = text.split()
        if len(names) > 256 or any(not _PACHET.fullmatch(n) for n in names):
            return []
        return sorted(set(names) - _GOALE)
    except (OSError, UnicodeError):
        return []


def grupa(nume):
    return next(g for g, _nume_grupa, inceputuri in GRUPE if nume.startswith(inceputuri))


def stickBun(rad='/'):
    """True when the additions can be installed now on a stick, disk or card."""
    from Components import HdsLimbaRestaurare as R
    S = R._stick()
    return S.planLoc(0, rad, liber_intern=0)['unde'] == S.STICK


def drum():
    """Where the screen is on the receiver, in the menu language."""
    return ' > '.join(_(p) for p in ('Menu', 'Settings', 'Software & Firmware', 'Completările imaginii'))


def textAlege():
    """The answer when the user asks for something this image keeps for the stick, and there is no stick."""
    return _('Memoria acestui receptor este mică. Pune un stick formatat ext4 și se instalează singur, sau alege memoria internă din %s.') % drum()


# ---------------------------------------------------------------- what stays written

def _tine(rad):
    """{'anuntat': the list the user has already seen, 'intern': the groups wanted in internal memory}. The old format, a plain
    list, counts as not seen: that message knew only the stick."""
    try:
        with open(os.path.join(rad, ANUNT), encoding='utf-8') as stream:
            d = json.load(stream)
    except (OSError, ValueError):
        d = None
    d = d if isinstance(d, dict) else {}
    return {k: [x for x in d.get(k) or [] if isinstance(x, str)] for k in ('anuntat', 'intern')}


def _scrie(rad, **schimbari):
    from Components import HdsLimbaRestaurare as R
    vechi = _tine(rad)
    nou = dict(vechi, **schimbari)
    if nou != vechi:
        R._r()._scrie_json(os.path.join(rad, ANUNT), nou)


def anuntaOData(names, rad='/'):
    """A single announcement for this model's list, kept even across reboots."""
    if _tine(rad)['anuntat'] == names:
        return False
    _scrie(rad, anuntat=names)
    return True


# ---------------------------------------------------------------- installation

def _cheie(rad, names, R):
    # Root state changes even after updates without GUI reboot.
    pc = R._actualizari().P.citeste_configurarea(rad)
    paths = (CONFIG, ANUNT, pc.status_file.lstrip('/'), 'etc/hds-stick/radacina/var/lib/opkg/status')
    stamps = []
    for path in paths:
        try:
            stat = os.stat(os.path.join(rad, path))
            stamps.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            stamps.append(None)
    return (os.path.abspath(rad), tuple(names), tuple(stamps), R._stick().gasesteStick(rad))


def lucreaza(rad='/', spune=None):
    """What the clock does by itself: first what the user asked for in internal memory, then everything else on the stick.
    spune(groups) tells what is being installed now."""
    global _VERIFICAT
    from Components import HdsLimbaRestaurare as R
    names = pachete(rad)
    if not names:
        return {'gata': True}
    A = R._actualizari()
    if A.opkg_ocupat(rad) or R._actualizare_in_lucru(A):
        return {'gata': False}
    key = _cheie(rad, names, R)
    if _VERIFICAT is not None and _VERIFICAT[0] == key and (_VERIFICAT[1] is None or time.monotonic() < _VERIFICAT[1]):
        return {'gata': True}
    # Packages that arrived in the meantime in the image are updated by the root updater.
    root = A.instalate(rad)
    wanted = [n for n in names if n not in root]
    if not wanted:
        _VERIFICAT = (key, None)
        return {'gata': True}
    puse, cerute = [], _tine(rad)['intern']
    if cerute:
        acum = [g for g in cerute if time.monotonic() >= _REFUZATE.get(g, 0)]
        if acum and not A.fara_retea(rad):
            puse += puneIntern(rad, acum, spune)['puse']
            root = A.instalate(rad)
            cerute = _tine(rad)['intern']
        wanted = [n for n in wanted if n not in root and grupa(n) not in cerute]
        if not wanted:
            return {'gata': not cerute, 'puse': puse, 'pachete': names}
    S = R._stick()
    if S.planLoc(0, rad, liber_intern=0)['unde'] != S.STICK:
        return {'gata': False, 'stick_lipsa': True, 'puse': puse, 'pachete': names}
    if A.fara_retea(rad):
        return {'gata': False, 'puse': puse}
    # Each group by itself, with its dependencies: one that the feed cannot give yet does not stop the others.
    finale, amanate, lipsa, citit = [], [], False, {}
    for g in [g[0] for g in GRUPE]:
        cerute = [n for n in wanted if grupa(n) == g]
        if not cerute:
            continue
        if A.opkg_ocupat(rad) or R._actualizare_in_lucru(A):
            # Something else started between the groups: no download in vain.
            amanate.append(g)
            break
        r = _instaleaza(rad, g, cerute, spune, citit, destinatie_stick=True)
        puse += r.get('puse') or []
        finale += r.get('finale') or []
        if r.get('amanat'):
            amanate.append(g)
        if r.get('asteapta_stick'):
            lipsa = True
            if S.planLoc(0, rad, liber_intern=0)['unde'] != S.STICK:
                # The stick is out: the other groups have nowhere to go either. Otherwise a smaller one may still fit.
                _MOTIVE.pop(g, None)
                break
            _MOTIVE[g] = {'loc': True}
    if not amanate:
        # What the feed or opkg refused is asked again later, not at every check.
        _VERIFICAT = (_cheie(rad, names, R), time.monotonic() + REFUZ_S if finale else None)
    return {'gata': not amanate and not finale, 'stick_lipsa': lipsa, 'finale': finale, 'amanate': amanate, 'puse': puse, 'pachete': names}


def _instaleaza(rad, g, cerute, spune, citit, **unde):
    from Components import HdsLimbaRestaurare as R
    if spune:
        spune([g])
    r = R._instaleaza(rad, cerute, citit=citit, **unde)
    print('[HdsCompletariAutomate] %s: %d din %d puse %s' % (g, len(r.get('puse') or ()), len(cerute),
        'pe stick' if unde.get('destinatie_stick') else 'in memoria interna'))
    # What the feed does not have at all is "not available yet" on the screen (poza), not a refusal.
    absente = set(r.get('absente') or ())
    _MARIMI['absente'] = sorted(set(_MARIMI.get('absente', ())) - set(cerute) | absente)
    _noteaza(g, r, bool(r.get('amanat') or set(r.get('finale') or ()) - absente))
    return r


def _noteaza(g, r, refuzat):
    """Keeps for the screen why a group did not come; an attempt without a refusal clears it. The room in internal memory is not
    here: the row says it anyway (textIntern)."""
    if refuzat and not r.get('loc'):
        _MOTIVE[g] = {k: r[k] for k in ('lipseste', 'drivere', 'amanat') if r.get(k)}
    else:
        _MOTIVE.pop(g, None)


def puneIntern(rad, grupe, spune=None):
    """Puts the groups in internal memory, one by one, as many as fit with the reserve. What waits for the network, for another
    operation or was refused by opkg stays written and the clock tries again; what does not fit is told once and forgotten.
    {'puse': [...], 'loc': {group: (required, free)}, 'ramase': [groups]}"""
    from Components import HdsLimbaRestaurare as R
    A = R._actualizari()
    names = pachete(rad)
    rez = {'puse': [], 'loc': {}, 'ramase': []}
    citit = {}
    for g in [g[0] for g in GRUPE if g[0] in grupe]:
        root = A.instalate(rad)
        cerute = [n for n in names if grupa(n) == g and n not in root]
        if cerute:
            r = _instaleaza(rad, g, cerute, spune, citit, numai_intern=True)
            rez['puse'] += r['puse']
            if r['loc']:
                rez['loc'][g] = r['loc']
            elif r['amanat'] or r.get('lipseste') or not r['puse']:
                if not r['amanat']:
                    _REFUZATE[g] = time.monotonic() + REFUZ_S
                rez['ramase'].append(g)
                continue
        _REFUZATE.pop(g, None)
        _scrie(rad, intern=[x for x in _tine(rad)['intern'] if x != g])
    return rez


# ---------------------------------------------------------------- the picture the user sees

# {'cheie', 'cand', 'nevoie': {group: bytes}, 'absente': [packages the feed does not have]}
_MARIMI = {}


def _stareStick(rad, S):
    """bun = installs now; altul = the linked stick is out, another good one is in; scos = out; plin; format = FAT, NTFS; niciunul"""
    loc = S.planLoc(0, rad, liber_intern=0)
    d = {'stare': 'niciunul', 'punct': loc.get('punct') or '', 'liber_mib': loc.get('liber_stick_mib', -1), 'fs': ''}
    if loc['unde'] == S.STICK:
        d['stare'] = 'bun'
        return d
    altele = [] if d['punct'] else S.locuri(rad)
    if altele:
        d.update(punct=altele[0]['punct'], liber_mib=altele[0]['liber_mib'])
    if loc['unde'] == S.STICK_LIPSA:
        d['stare'] = 'altul' if altele else 'scos'
    elif d['punct']:
        d['stare'] = 'plin'
    elif loc.get('fara_legaturi'):
        fara = loc['fara_legaturi'][0]
        d.update(stare='format', punct=fara['punct'], fs=S.numeFs(fara['fs']))
    return d


def poza(rad='/'):
    """Worker thread: the groups, where each one is now, free space and the stick. Local files only."""
    from Components import HdsLimbaRestaurare as R
    A, S = R._actualizari(), R._stick()
    names = pachete(rad)
    root = A.instalate(rad)
    pe_stick, scoase = {}, []
    if S.idLegat(rad):
        if S.gasesteStick(rad):
            pe_stick = S.instalate(rad)
        else:
            scoase = S._citeste(S._c(rad, S.FISIER_PACHETE)).split()
    absente = _MARIMI.get('absente', ())
    grupe = []
    for g, nume, _inceputuri in GRUPE:
        ale = [n for n in names if grupa(n) == g]
        if not ale:
            continue
        lipsesc = [n for n in ale if n not in root and n not in pe_stick]
        de_luat = [n for n in lipsesc if n not in absente]
        if de_luat:
            stare = STICK_SCOS if all(n in scoase for n in de_luat) else LIPSA
        elif len(lipsesc) == len(ale):
            stare = INDISPONIBIL
        else:
            stare = PE_STICK if any(n in pe_stick and n not in root for n in ale) else INTERN
        grupe.append({'id': g, 'nume': nume, 'pachete': len(ale), 'lipsesc': lipsesc, 'stare': stare})
    return {'gata': True, 'grupe': grupe, 'liber': A.loc_liber(rad), 'stick': _stareStick(rad, S), 'internet': not A.fara_retea(rad),
            'cerute': _tine(rad)['intern'], 'nevoie': dict(_MARIMI.get('nevoie', {})), 'motive': dict(_MOTIVE)}


def marimi(rad, date):
    """Worker thread, needs the network: how much free space each missing group needs in internal memory, from the signed feed. It is
    the calculation of _instaleaza, so the number shown is the one that decides. True when something new was found."""
    from Components import HdsLimbaRestaurare as R
    lipsesc = {g['id']: g['lipsesc'] for g in date['grupe'] if g['lipsesc']}
    cheie = tuple(sorted((k, tuple(v)) for k, v in lipsesc.items()))
    if not lipsesc or not date['internet'] or (_MARIMI.get('cheie') == cheie and time.monotonic() - _MARIMI['cand'] < MARIMI_S):
        return False
    toate = sum(lipsesc.values(), [])
    if len(lipsesc) > 1:
        lipsesc[''] = toate
    citit, nevoie = {}, {}
    for g, names in lipsesc.items():
        plan = {}
        r = R._instaleaza(rad, names, numai_intern=True, plan_doar=plan, citit=citit)
        if 'feed' not in citit:
            return False
        if 'nevoie' in plan:
            nevoie[g] = plan['nevoie']
        if g and r.get('lipseste'):
            _MOTIVE[g] = dict(_MOTIVE.get(g) or {'plan': True}, lipseste=r['lipseste'])
        elif _MOTIVE.get(g, {}).get('lipseste'):
            # the feed has it now
            del _MOTIVE[g]
    feed = citit['feed'][1]
    _MARIMI.update(cheie=cheie, cand=time.monotonic(), nevoie=nevoie, absente=[n for n in toate if n not in feed])
    return True


def _nume(grupe):
    return ', '.join(_(g[1]) for g in GRUPE if g[0] in grupe)


def _mb(octeti, in_sus=False):
    return max(0, (octeti + (1048575 if in_sus else 0)) // 1048576)


def _rezerva():
    from Components import HdsLimbaRestaurare as R
    return R.LOC_REZERVA


def textStick(s):
    if s['stare'] == 'bun':
        return _('Se instalează singure pe stickul de la %s.') % s['punct']
    if s['stare'] == 'scos':
        return _('Stickul folosit până acum nu este pus. Pune-l la loc și totul merge din nou.')
    if s['stare'] == 'altul':
        return _('Stickul folosit până acum nu este pus. Se pot instala pe cel de la %s.') % s['punct']
    if s['stare'] == 'plin':
        return _('Pe stickul de la %s nu mai este loc.') % s['punct']
    if s['stare'] == 'format':
        return _('Stickul de la %s este %s, dar trebuie ext4. Îl poți formata din %s (se șterge tot de pe el).') % (s['punct'], s['fs'],
            ' > '.join(_(p) for p in ('Menu', 'Settings', 'Recording & Storage Setup')))
    return _('Pune un stick sau un disc USB formatat ext4 și se instalează singure pe el.')


def _textRamase(grupe, motive):
    """Why these groups did not come, for the answer to a key and for the row under the cursor."""
    drivere = [g for g in grupe if motive.get(g, {}).get('drivere')]
    altele = [g for g in grupe if g not in drivere]
    incercate = [g for g in altele if not motive.get(g, {}).get('plan')]
    lipseste = sorted({motive[g]['lipseste'] for g in altele if motive.get(g, {}).get('lipseste')})
    text = []
    if incercate:
        text.append(_('Nu s-au putut instala acum: %s. Receptorul încearcă din nou singur.') % _nume(incercate))
    if lipseste:
        text.append(_('Pe server lipsește deocamdată: %s.') % ', '.join(lipseste))
    if drivere:
        text.append(_nume(drivere) + ': ' + _('are drivere, deci se pune numai în memoria internă.'))
    return ' '.join(text)


def _textMotiv(d, g):
    """'' when nothing was refused."""
    if not g:
        refuzate = [x['id'] for x in d['grupe'] if x['stare'] in DE_PUS and x['id'] in d['motive'] and not d['motive'][x['id']].get('loc')]
        return _textRamase(refuzate, d['motive']) if refuzate else ''
    m = d['motive'].get(g)
    if m is None:
        return ''
    return textStick(dict(d['stick'], stare='plin')) if m.get('loc') else _textRamase([g], d['motive'])


def _textLoc(nevoie, liber):
    return _('Nu încape în memoria internă: trebuie %d MB liberi, sunt %d MB.') % (_mb(nevoie, True), _mb(liber))


def textIntern(d, g):
    """What remains free when this group goes in internal memory; '' while the size is not known."""
    nevoie, liber = d['nevoie'].get(g), d['liber']
    if nevoie is None or liber is None:
        return ''
    if liber < nevoie:
        if g:
            return _textLoc(nevoie, liber)
        return _('Nu încap toate în memoria internă: trebuie %d MB liberi, sunt %d MB. Se pun câte încap.') % (_mb(nevoie, True), _mb(liber))
    ocupa = nevoie - _rezerva()
    return _('În memoria internă ocupă cam %d MB și mai rămân %d MB liberi.') % (_mb(ocupa, True), _mb(liber - ocupa))


def vedere(d):
    """The picture in words, the same on TV and in the browser. Rows: id ('' = everything), name, state, details, alege = can be put."""
    if not d.get('gata'):
        return {'gata': False, 'randuri': [], 'intro': '', 'memorie': '', 'stick': '', 'mesaj': '', 'lucreaza': False}
    s, lucru = d['stick'], d.get('lucreaza')
    detalii_stick = textStick(s)

    def rand(g, nume, stare, alege, cu_marime=True):
        nevoie = d['nevoie'].get(g)
        if alege and cu_marime and nevoie is not None:
            stare += ' · ~%d MB' % _mb(nevoie - _rezerva(), True)
        motiv = _textMotiv(d, g) if alege else ''
        # the reason replaces "they install by themselves on the stick"
        parti = (motiv, textIntern(d, g), '' if motiv and s['stare'] == 'bun' else detalii_stick)
        detalii = ' '.join(x for x in parti if x) if alege else ''
        return {'id': g, 'nume': nume, 'stare': stare, 'detalii': detalii, 'alege': alege}

    lipsesc = [g for g in d['grupe'] if g['stare'] in DE_PUS]
    randuri = [rand('', _('Tot ce lipsește'), str(len(lipsesc)), True)] if len(lipsesc) > 1 else []
    for g in lipsesc + [g for g in d['grupe'] if g['stare'] not in DE_PUS]:
        nume = _(g['nume']) + (' (%d)' % g['pachete'] if g['id'] == 'altele' else '')
        alege, cu_marime = g['stare'] in DE_PUS, False
        if alege and lucru and g['id'] in lucru:
            stare = _('Se instalează...')
        elif alege and not d['internet'] and (g['id'] in d['cerute'] or s['stare'] == 'bun'):
            stare = _('așteaptă internetul')
        elif g['stare'] == LIPSA:
            stare, cu_marime = _('Lipsește'), True
        elif g['stare'] == STICK_SCOS:
            stare = _('pe stickul scos')
        elif g['stare'] == INDISPONIBIL:
            stare = _('nu este încă disponibil')
        elif g['stare'] == PE_STICK:
            stare = _('pe stick (%s)') % s['punct']
        else:
            stare = _('în memoria internă')
        randuri.append(rand(g['id'], nume, stare, alege, cu_marime))
    totul = all(g['stare'] in (INTERN, PE_STICK) for g in d['grupe'])
    return {'gata': True, 'randuri': randuri, 'lucreaza': bool(lucru), 'mesaj': d.get('mesaj', ''),
            'intro': _('Totul este instalat.') if totul else _('Memoria acestui receptor este mică, așa că aceste părți nu sunt în imagine.'),
            'memorie': '' if d['liber'] is None else _('Memoria internă: %d MB liberi') % _mb(d['liber']),
            'stick': _('Stick: %s, %d MB liberi') % (s['punct'], s['liber_mib']) if s['stare'] in ('bun', 'altul', 'plin') else ''}


class Manager:
    """One operation at a time, on a worker thread; called only from the interface thread (TV keys, web requests, the clock)."""

    def __init__(self, rad='/'):
        self.rad = rad
        self.date = {'gata': False}
        self.semn = 0           # grows with every change, so that the screen draws only then
        self.lucrare = None
        self.urmeaza = None
        self.lacat = threading.Lock()
        self.cheie = None
        self.citit = None

    def pune(self, **schimbari):
        with self.lacat:
            nou = dict(self.date, **schimbari)
            if nou != self.date:
                self.date = nou
                self.semn += 1

    def proaspat(self):
        """While the TV screen or the web page is open: the picture is at most RECITIRE_S seconds old."""
        if self.lucrare is None and (self.citit is None or time.monotonic() - self.citit > RECITIRE_S):
            self.cere()

    def cere(self, actiune='citeste', valoare=''):
        """False when an installation is already running (the screen shows which)."""
        if actiune in ('stick', 'intern'):
            if self.date.get('lucreaza') or self.urmeaza and self.urmeaza[0] != 'automat':
                return False
            # the answer to the key is on the screen at once, before the thread reads anything
            self.pune(lucreaza=[valoare] if valoare else [g['id'] for g in self.date.get('grupe', ()) if g['stare'] in DE_PUS], mesaj='')
        if self.lucrare is not None:
            if actiune != 'citeste' and not (actiune == 'automat' and self.urmeaza):
                self.urmeaza = (actiune, valoare)
            return True
        from Components.HdsImportSurse import Lucrare
        self.lucrare = Lucrare(lambda: self.executa(actiune, valoare), self.gata)
        return True

    def spune(self, grupe):
        """On the worker thread, before every group: the screen shows what is already in place and what comes now."""
        self.pune(**dict(poza(self.rad), lucreaza=grupe))

    def executa(self, actiune, valoare):
        """On the worker thread."""
        rez = {}
        try:
            if DE_ARATAT[0] is None:
                _scrie(self.rad, anuntat=pachete(self.rad))
                DE_ARATAT[0] = False
            if actiune == 'automat':
                rez = lucreaza(self.rad, self.spune)
            elif actiune == 'intern':
                rez = self._intern(valoare)
            elif actiune == 'stick':
                rez = self._stick(valoare)
        finally:
            self._reciteste(actiune, bool(rez.get('puse')))
        # With a good stick everything comes by itself: there is something to tell only when a part was refused.
        lipsesc = [g['id'] for g in self.date['grupe'] if g['stare'] == LIPSA]
        refuzat = any(g in _MOTIVE and not _MOTIVE[g].get('amanat') for g in lipsesc)
        rez['nou'] = bool(lipsesc) and (self.date['stick']['stare'] != 'bun' or refuzat) and _tine(self.rad)['anuntat'] != pachete(self.rad)
        return rez

    def _reciteste(self, actiune, schimbat=False):
        from Components import HdsLimbaRestaurare as R
        A = R._actualizari()
        cheie = _cheie(self.rad, pachete(self.rad), R)
        if cheie == self.cheie and not schimbat:
            # Nothing changed on disk: the package lists are not read again.
            d = {'stick': _stareStick(self.rad, R._stick()), 'liber': A.loc_liber(self.rad), 'internet': not A.fara_retea(self.rad),
                'motive': dict(_MOTIVE)}
        else:
            d = poza(self.rad)
            self.cheie = cheie
        self.citit = time.monotonic()
        # A request made in the meantime already shows as running.
        self.pune(**(d if self.urmeaza and self.urmeaza[0] != 'automat' else dict(d, lucreaza=None)))
        if actiune == 'automat':
            return
        try:
            if marimi(self.rad, self.date):
                self.pune(**poza(self.rad))
                self.citit = time.monotonic()
        except Exception as e:
            print('[HdsCompletariAutomate] marimile: %r' % (e,))

    def _alese(self, valoare):
        return [g['id'] for g in poza(self.rad)['grupe'] if g['stare'] in DE_PUS and valoare in ('', g['id'])]

    def _faraInternet(self):
        from Components import HdsLimbaRestaurare as R
        if not R._actualizari().fara_retea(self.rad):
            return False
        self.pune(mesaj=_('Receptorul nu are internet acum. Instalarea pornește singură când are.'))
        return True

    def _intern(self, valoare):
        alese = self._alese(valoare)
        _scrie(self.rad, intern=sorted(set(_tine(self.rad)['intern']) | set(alese)))
        for g in alese:
            _REFUZATE.pop(g, None)
        if not alese or self._faraInternet():
            return {}
        rez = puneIntern(self.rad, alese, self.spune)
        text = []
        if len(alese) == 1 and rez['loc']:
            text.append(_textLoc(*rez['loc'][alese[0]]))
        elif rez['loc']:
            text.append(_('Nu au loc în memoria internă: %s.') % _nume(rez['loc']))
        if rez['ramase']:
            text.append(_textRamase(rez['ramase'], _MOTIVE))
        self.pune(mesaj=' '.join(text))
        return rez

    def _stick(self, valoare):
        global _VERIFICAT
        from Components import HdsLimbaRestaurare as R
        alese = self._alese(valoare)
        S = R._stick()
        s = _stareStick(self.rad, S)
        if s['stare'] == 'altul' and S.leaga(s['punct'], self.rad)[0]:
            # The old stick is out and the user chose the new one: the links move to it, with what it already has.
            S.reconciliaza(self.rad)
            s = _stareStick(self.rad, S)
        if s['stare'] != 'bun':
            self.pune(mesaj=textStick(s))
            return {}
        _scrie(self.rad, intern=[x for x in _tine(self.rad)['intern'] if x not in alese])
        if not alese or self._faraInternet():
            return {}
        _VERIFICAT = None
        rez = lucreaza(self.rad, self.spune)
        if rez.get('stick_lipsa'):
            s = _stareStick(self.rad, S)
            self.pune(mesaj=_('Pe stickul de la %s nu mai este loc.') % s['punct'] if s['stare'] == 'bun' else textStick(s))
        elif not rez['gata']:
            ramase = set(rez.get('amanate') or ()) | {grupa(n) for n in rez.get('finale') or ()} - {grupa(n) for n in rez.get('puse') or ()}
            if ramase & set(alese) or not rez.get('finale'):
                self.pune(mesaj=_textRamase([g for g in alese if g in ramase] or alese, _MOTIVE))
        return rez

    def gata(self, rez, eroare):
        """On the interface thread, at the end of every operation."""
        self.lucrare = None
        if eroare:
            print('[HdsCompletariAutomate] %s' % eroare)
            self.pune(lucreaza=None)
        rez = rez or {}
        # Nothing more comes from this attempt: the user who asked for the browser does not wait for it in vain.
        oprit = not self.urmeaza and bool(rez.get('stick_lipsa') or rez.get('finale') or rez.get('gata'))
        if rez.get('puse') or oprit:
            from Components import HdsLimbaRestaurare as R
            R.dupaCompletari(rez.get('puse') or [], oprit)
        if rez.get('nou') and DE_ARATAT[0] is False:
            # Never a window over a channel: the main menu opens the screen, once (Screens/InfoBarGenerics.py).
            DE_ARATAT[0] = True
        urmeaza, self.urmeaza = self.urmeaza, None
        if urmeaza:
            # what cere() put on the screen for this request must not refuse it now
            self.date = dict(self.date, lucreaza=None)
            self.cere(*urmeaza)


manager = Manager()


class _Ceas:
    def __init__(self):
        from enigma import eTimer
        self.ceas = eTimer()
        try:
            self.legatura = self.ceas.timeout.connect(self.verifica)
        except AttributeError:
            self.ceas.callback.append(self.verifica)
        self.ceas.start(REPEDE_MS, True)

    def verifica(self):
        # No network traffic after success; the key verifies only local files.
        self.ceas.start(REINCERCARE_MS if manager.cere('automat') else REPEDE_MS, True)


def vazut():
    """The user is looking at the screen: the main menu does not open it by itself any more."""
    DE_ARATAT[0] = None


def deAratat():
    """For the first setup wizard: the image keeps additions for the stick and there is no stick to receive them."""
    from Components.HdsRepornireHotarata import hotarata
    return bool(pachete()) and not hotarata() and not stickBun()


def arata(session, grupa_aleasa='', inchis=None):
    """Opens the screen on a given row; inchis() after the user closes it."""
    from Screens.HdsCompletari import HdsCompletari
    if inchis is None:
        session.open(HdsCompletari, grupa_aleasa)
    else:
        session.openWithCallback(lambda *_raspuns: inchis(), HdsCompletari, grupa_aleasa)


def navigatorulVine():
    """A page (HbbTV) asked for the missing browser: True when a good stick is receiving it. Asked at every channel change, so it
    looks only at the last picture."""
    if manager.date.get('stick', {}).get('stare') != 'bun':
        return False
    grabeste()
    return True


def grabeste(din_nou=False):
    """din_nou: a user request, what was refused earlier is tried again."""
    global _VERIFICAT
    if din_nou:
        _VERIFICAT = None
    if _CEAS:
        manager.cere('automat')
    else:
        porneste()


def porneste():
    if not _CEAS and pachete():
        _CEAS.append(_Ceas())


def stickMontat():
    if _CEAS:
        _CEAS[0].ceas.start(1000, True)
    else:
        porneste()
