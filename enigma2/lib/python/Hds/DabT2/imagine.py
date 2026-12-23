# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""DAB+ and DVB-T2 link from satellite with the HDSatelit image: startup, shutdown, and menu windows.

Only this module relates to the image; the rest of the package is common code, the same as the plugin for other
images. In the image there are no plugin descriptors and no disable
  flag: start(session) called from mytest.py after Navigation and Session, in the main thread: each controller
                      (DAB, T2) is placed in Navigation.playServiceExtensions / recordServiceExtensions and in
                      nav.event; capture is bound to the key (only if the setting is on). Nothing heavy: relays
                      start only when zapping to one of our channels; cleaning up remaining relays, bouquets placed
                      for the first time and rewriting old references in bouquets only once (port, DAB sound
                      format; SEMN_PORT) and ensemble tags ("MUX DAB+: ..."; SEMN_MARCAJE) run in a background
                      thread; same for bouquets written in a language other than the interface (SEMN_LIMBA,
                      retranslate), and at each language change (Components.Language), and bouquets made
                      after another list in the image (SEMN_LISTA, reface_daca_lista_noua),
  once after an update. stop() called from mytest.py at exit enigma2: boot protection tags are cleared
                      first (sterge_marcajele), then relays stop, tuner is released.
  daily list download (liste.Zilnic) starts here; runs only with its setting on. server8001
  local stream server on 127.0.0.1:8001 (started here): the base has no streamserver, and relays request
                      the carrier service stream there.
  controlor_dab(), controlor_t2() controllers (same object for the whole process), for windows and web.
  inainte_de_scanare(), cine_tine_tunerul() a channel scan (Components/ServiceScan.py) receives the satellite tuner
                      before start; if it still doesn't receive it, what is holding it. The
plugin watchdog (beat in /tmp/hds-bataie) does not start in the image: the image has its own watchdog
(Components/HdsPaznic.py and hds-watchdog). The controller plugin paths are dab/ and t2/ next to the module
(motor/, data/, bin/).
"""
import os

from . import coordonator, jurnal
from . import profil as _profil
from .limba import _ as _tr

AICI = os.path.dirname(os.path.abspath(__file__))
CALE_DAB = os.path.join(AICI, 'dab')
CALE_T2 = os.path.join(AICI, 't2')
# plugin files from images 0.1.0-0.1.6 (disable flag and load failure counter): in the image they mean
# nothing anymore, they are deleted once if they remained.
FISIERE_VECHI = ('/etc/enigma2/hdsdab.dezactivat', '/etc/enigma2/hdst2mi.dezactivat',
                 '/etc/enigma2/hdsdab.esecuri', '/etc/enigma2/hdst2mi.esecuri')

# the sign (in each type's data folder) that the bouquet was placed once in the channel list: a bouquet removed by the user from
# the list does not return at startup; a scan with a result puts it back (bouquets.remake).
SEMN_BUCHET = 'buchet-pus'
# the sign (in the profile's data folder) that references written with old ports in user bouquets have received
# the current port once; the name carries the port, so a future move to another port rewrites it again.
SEMN_PORT = 'port-%d'
# for DAB in TS format the signal also carries the format (buchete.forma_dab): switching to TS rewrites the channels written for
# 4097 once, and when the port was already the current one
SEMN_PORT_FORMA = 'port-%d-%s'

# the sign (in the profile data folder) that the ensemble tags in our bouquet have received the current name once
# ("MUX DAB+: <ensemble>", "MUX DVB-T2: <name>", buchete.redenumeste_marcajele)
SEMN_MARCAJE = 'marcaje-mux'

# the sign (in the profile data folder) with the language in which the bouquet was written: its name and the names of the multiplexes
# ("MUX DVB-T2: Dasto Semtel (Bosna i Hercegovina)", nume.nume_feed) are written in the file in the receiver's language. At startup,
# if the language is different from the one in the sign (and at the first startup of a version that wrote names in Romanian), and
# at each language change (Components.Language), the bouquet is rebuilt in the background: our names switch to the new language,
# references, order and names set by the user remain (buchete.compose)
SEMN_LIMBA = 'limba-buchet'

# the sign (in the profile's data folder) with the fingerprint of the list from the image (data/frecvente.json) after which the
# bouquet was written. An image update can bring another list (new programs in a stream, a moved channel, a stream with a new id): at
# the first startup with it, the bouquet is remade once, in the background, so that the change reaches the channel list without a
# scan and without another step by the user; references, order, and names set by the user remain (bouquets.compose).
SEMN_LISTA = 'lista-buchet'

# DAB in the image: sound as TS with one program on type 1 (eHdsFluxHttp, board decoder: AAC-LATM and MP2). On
# receiver 4097 it cannot sound: gstreamer lacks tsdemux and AAC decoder, and dvbaudiosink refuses LOAS/LATM.
_profil.DAB.sunet_ts = True

_stare = {'sesiune': None, 'fundal': None, 'zilnic': None}


def profiluri():
    """(profile, plugin path) for DAB and T2, in order of startup."""
    return ((_profil.DAB, CALE_DAB), (_profil.T2, CALE_T2))


def cale_pentru(tip):
    """'dab' or 't2' -> folder with motor/ and data/ from the image."""
    return CALE_DAB if tip == 'dab' else CALE_T2


def controlor_dab():
    from .intrare import controlor
    return controlor(_profil.DAB, CALE_DAB)


def controlor_t2():
    from .intrare import controlor
    return controlor(_profil.T2, CALE_T2)


def dupa_scanare(pozitii=None):
    """After a regular scan (Components/ServiceScan.py, at the end): if the DVB-T2 list has streams with programs written
    in it (abertis type on 30W and T2-MI streams learned on our receivers: Cyprus, Ukraine, Rai) or learned by this receiver
    (servicii.json) on one of the scanned positions (`pozitii`, None = any), their bouquet and carriers from lamedb are
    rebuilt in the background, so that the transponders caught now have their channels in the list without another step.
    Do not discard; nothing to do = no writing."""
    try:
        poz = set(int(p) % 3600 for p in pozitii) if pozitii is not None else None
        if poz is not None and not poz:
            return False                      # only cable or terrestrial.
        from . import buchete
        c = controlor_t2()
        invatate = set(k for k, v in buchete.citeste_servicii(c.profil).items() if (v or {}).get('servicii'))
        for tp in c.lista().get('transpondere', []):
            if (poz is None or int(tp.get('pozitie') or -1) in poz) and \
                    any(f.get('programe') or buchete._curata_id(f.get('id')) in invatate
                        for f in tp.get('feeduri', [])):
                c.reface_in_fundal()
                jurnal.noteaza('imagine', 'dupa scanare: buchetele si purtatorii DVB-T2 refacuti in fundal')
                return True
    except Exception:
        jurnal.eroare('imagine', 'refacerea dupa scanare')
    return False


def buchete_dupa_scanare(pozitii, lista=None, memorate=None, prinse=None):
    """For the regular scan summary (Screens/ServiceScan.hdsIndiciuT2): on which of the scanned positions the DVB-T2
    satellite streams enter the channel list by themselves (dupa_scanare): streams with known programs (written in the
    list or learned by the receiver) on a transponder that the receiver catches. -> {position: {'bouquets': [bouquet
    names, in menu language], 'tp': [(frequency kHz, polarization 'H'/'V'/'L'/'R')]}}; positions without such are
    missing. list / stored / caught: for tests. Do not discard."""
    rez = {}
    try:
        from . import buchete, liste
        poz = set(int(p) % 3600 for p in pozitii or () if isinstance(p, int))
        if not poz:
            return rez
        prof = _profil.T2
        if lista is None:
            lista = controlor_t2().lista()
        if memorate is None:
            memorate = buchete.citeste_servicii(prof)
        if prinse is None:
            prinse = buchete.transpondere_prinse(prof)
        # The scan summary is shared by the TV and web interfaces. Check each
        # destination once, even when many feeds point to the same bouquet.
        scoase = {}
        for tp in lista.get('transpondere', []):
            p = int(tp.get('pozitie') or -1)
            if p not in poz or not buchete.prins(tp, prinse):
                continue
            for f in tp.get('feeduri', []):
                if f.get('tip') != 't2' or f.get('stare_verificare') == liste.STARE_NEDECODABIL:
                    continue
                if not (f.get('programe') or (memorate.get(buchete._curata_id(f.get('id'))) or {}).get('servicii')):
                    continue
                abertis = buchete.e_abertis(f)
                fisier = buchete.BUCHET_ABERTIS if abertis else prof.buchet
                if fisier not in scoase:
                    scoase[fisier] = buchete.scos_de_om(prof, buchete.DIRECTOR_ENIGMA2, fisier)
                if scoase[fisier]:
                    continue
                nume = buchete.NUME_BUCHET_ABERTIS if abertis else _tr(prof.nume_buchet)
                x = rez.setdefault(p, {'buchete': [], 'tp': []})
                if nume not in x['buchete']:
                    x['buchete'].append(nume)
                cheie = (int(tp.get('frecventa') or 0), tp.get('pol'))
                if cheie not in x['tp']:
                    x['tp'].append(cheie)
    except Exception:
        jurnal.eroare('imagine', 'buchetele dupa scanare')
    return rez


def _tine_ceva(c):
    """The controller holds the satellite tuner or can take it: station started or held, relay running (with its 8001
    session), raw channel."""
    return c.stare != 'oprit' or c.tuner.tinut() or c.releu.ruleaza()


def inainte_de_scanare(motiv='Tunerul a fost dat căutării de canale.'):
    """Called by Components/ServiceScan.py just before eComponentScan.start, which takes the tuner with
    allocateRawChannel(feid) (lib/components/scan.cpp) and crashes if held by someone else. Screen ServiceScan stops the
    service with nav.stopService(), which does not go through zap extensions: a DVB-T2 program (or DAB+ station) started earlier
    would hold its relay and 8001 session (a recording on the carrier) until the controller guard sees it (10 s) and even
    until TINERE_8001_S after, and the search would crash on the spot with "tuner could not be used" (e.g., after "Listen"
    in "DVB-T2 via satellite", then "After satellite" from the same menu). Here, controllers holding something now yield,
    synchronously, like a zap to another transponder (relay, 8001 sessions stopped on the spot, raw channel); a delayed
    start of another channel (after carrier release) is canceled, because the search takes the tuner. `motiv` ends up in the log
    and, for a DAB+ station listened to in the browser, on the page (HdsTransmisie.textEroare).
    -> types ('dab', 't2') that yielded. Do not discard."""
    from . import intrare
    cedate = []
    for prof, _cale in profiluri():
        c = intrare._controlori.get(prof.nume)
        if c is None:
            continue
        try:
            c._anuleaza_eliberarea()
            if _tine_ceva(c):
                # what it was holding, written before yielding: probe from the receiver shows exactly what stopped the search.
                ce = 'stare %s, mod %s, releu %s, canal brut %s, sesiuni 8001 %s' % (
                    c.stare, c.mod, 'pornit' if c.releu.ruleaza() else 'oprit', 'da' if c.tuner.tinut() else 'nu',
                    _sesiuni_8001(c._ref_purtator))
                c.cedeaza(motiv)
                cedate.append(prof.tip)
                jurnal.noteaza(prof.eticheta, 'tunerul dat scanarii de canale (%s)' % ce)
        except Exception:
            jurnal.eroare(prof.eticheta, 'tunerul pentru scanarea de canale')
    return cedate


def _sesiuni_8001(ref):
    """Sessions of the local 8001 server on carrier `ref` (all, without ref), or '?' if it cannot be found."""
    try:
        from . import server8001
        n = server8001.sesiuni_deschise(ref or None)
        return '?' if n is None else n
    except Exception:
        return '?'


def cine_tine_tunerul():
    """After a channel scan that could not take the tuner (Components/ServiceScan.py): what the image still holds on it,
    from memory. -> 't2' / 'dab' (a controller still holds something), '8001' (local stream server sessions: Stream Relay,
    other device on the network) or None (unknown). Do not discard."""
    from . import intrare
    for prof, _cale in profiluri():
        c = intrare._controlori.get(prof.nume)
        try:
            if c is not None and _tine_ceva(c):
                return prof.tip
        except Exception:
            jurnal.eroare(prof.eticheta, 'cine tine tunerul')
    try:
        from . import server8001
        if server8001.sesiuni_deschise():
            return '8001'
    except Exception:
        jurnal.eroare('imagine', 'sesiunile 8001 dupa scanare')
    return None


def _sterge_fisierele_vechi():
    for cale in FISIERE_VECHI:
        try:
            if os.path.exists(cale):
                os.remove(cale)
                jurnal.noteaza('imagine', 'sters %s (ramas de la pluginul de dinainte)' % cale)
        except OSError:
            pass


def de_pus():
    """Profiles whose bouquet has not been put into the channel list yet (a few os.stat, on the main thread)."""
    return [prof for prof, _cale in profiluri() if not os.path.exists(os.path.join(prof.director, SEMN_BUCHET))]


def pune_buchetele(profiluri_, director_enigma2=None):
    """In thread: for each profile, once, the bouquet ("#NAME DAB+ from satellite", empty until the first scan) and its
    row from bouquets.radio / bouquets.tv, so that the channel list shows it, with the explanation, before the first
    scan. A file that already exists is not rewritten. -> True if something was written (bouquets must be reloaded)."""
    from . import buchete
    director = director_enigma2 or buchete.DIRECTOR_ENIGMA2
    scris = False
    for prof in profiluri_:
        cale = os.path.join(director, prof.buchet)
        if not os.path.exists(cale):
            buchete.scrie_atomic(cale, ('#NAME %s\n' % _tr(prof.nume_buchet)).encode('utf-8'))
            scris = True
        if buchete.asigura_index(prof, director):
            scris = True
        buchete.scrie_atomic(os.path.join(prof.director, SEMN_BUCHET), b'')
        jurnal.noteaza(prof.eticheta, 'buchetul pus in lista de canale')
    return scris


def semn_rescriere(prof):
    """Name of the rewrite pass sign: the port, and for DAB in TS format, the format (port-8898-ts)."""
    from . import buchete
    if prof.tip == 'dab' and buchete.forma_dab(prof) == buchete.FORMA_TS:
        return SEMN_PORT_FORMA % (prof.port, buchete.FORMA_TS)
    return SEMN_PORT % prof.port


def _buchete_dupa_semn(semn, director_enigma2=None):
    """True when a user bouquet (userbouquet.*.tv / .radio) is written after the pass sign: a copy of settings
    put back by hand or a channel editor on PC can bring old references after the first startup. Only os.stat
    (on the main thread, at startup); False when the sign or folder cannot be read."""
    from . import buchete
    director = director_enigma2 or buchete.DIRECTOR_ENIGMA2
    try:
        prag = os.stat(semn).st_mtime
        nume = os.listdir(director)
    except OSError:
        return False
    for n in nume:
        if n.startswith('userbouquet.') and n.endswith(('.tv', '.radio')):
            try:
                if os.stat(os.path.join(director, n)).st_mtime > prag:
                    return True
            except OSError:
                continue
    return False


def de_rescris_porturile(director_enigma2=None):
    """Profiles with references to be brought to the current form (old ports, DAB format) whose bouquets have not yet
    passed through the rewrite or were written after the last pass (one os.stat each). A pass that finds nothing
    writes the sign again, so bouquets changed by the user (favorites) give at most one cheap pass, in thread."""
    from . import buchete
    rez = []
    for prof, _cale in profiluri():
        if not buchete.are_referinte_de_rescris(prof):
            continue
        semn = os.path.join(prof.director, semn_rescriere(prof))
        if not os.path.exists(semn) or _buchete_dupa_semn(semn, director_enigma2):
            rez.append(prof)
    return rez


def rescrie_porturile(profiluri_, director_enigma2=None):
    """In thread, under the write lock: old references in all user bouquets (favorites, their bouquets, ours) switch
    to the current format: current port and, for DAB, type according to sound format
    (buchete.rescrie_referinte_vechi). The sign is written only after an error-free pass, so a failed write is
    resumed at the next startup. The profile with an unread or unwritten bouquet (row is in the log, written by
    bouquets) remains without a sign, other profiles continue, and at the end the first error is thrown (_ports_rewritten
    reloads the bouquets anyway). -> True if any bouquet was rewritten (bouquets must be reloaded in the main
    thread)."""
    from . import buchete
    scris = False
    eroare = None
    for prof in profiluri_:
        try:
            if buchete.rescrie_referinte_vechi(prof, director_enigma2):
                scris = True
        except (IOError, OSError) as e:
            eroare = eroare or e
            continue
        buchete.scrie_atomic(os.path.join(prof.director, semn_rescriere(prof)), b'')
    if eroare is not None:
        raise eroare
    return scris


def de_redenumit_marcajele():
    """Profiles whose bouquet exists and has not yet passed through the marker renaming (two os.stat each)."""
    from . import buchete
    return [prof for prof, _cale in profiluri()
            if os.path.exists(os.path.join(buchete.DIRECTOR_ENIGMA2, prof.buchet))
            and not os.path.exists(os.path.join(prof.director, SEMN_MARCAJE))]


def redenumeste_marcajele(profiluri_, director_enigma2=None):
    """In thread, under the write lock: ensemble tags in each profile's bouquet receive the current name once
    (buchete.redenumeste_marcajele). The sign is written only after an error-free pass (a failed write is resumed at the
    next startup); the first error is thrown at the end, after the other profiles. -> True if anything was written."""
    from . import buchete
    scris = False
    eroare = None
    for prof in profiluri_:
        try:
            if buchete.redenumeste_marcajele(prof, director_enigma2):
                scris = True
        except (IOError, OSError) as e:
            eroare = eroare or e
            continue
        buchete.scrie_atomic(os.path.join(prof.director, SEMN_MARCAJE), b'')
    if eroare is not None:
        raise eroare
    return scris


def _marcaje_redenumite(ok, rez):
    if not ok:
        jurnal.noteaza('imagine', 'marcajele buchetelor nu s-au putut redenumi (se reia la pornirea urmatoare): %s'
                       % rez)
    if not ok or rez:
        from . import buchete
        buchete.reincarca_buchete()


def _porturi_rescrise(ok, rez):
    if not ok:
        # a part can be rewritten (another bouquet, another profile): enigma2 reads the bouquets again anyway.
        jurnal.noteaza('imagine', 'referintele cu port vechi nu s-au putut rescrie toate (se reia la pornirea '
                       'urmatoare): %s' % rez)
        from . import buchete
        buchete.reincarca_buchete()
    elif rez:
        from . import buchete
        buchete.reincarca_buchete()


def _buchete_puse(ok, rez):
    if not ok:
        jurnal.noteaza('imagine', 'buchetele nu s-au putut pune: %s' % rez)
    elif rez:
        from . import buchete
        buchete.reincarca_buchete()


def limba_acum():
    """Interface language ("it_IT"), or "" without Components.Language."""
    from . import limba
    return limba.limba_enigma2() or ''


def _limba_din_semn(prof):
    """Language from the sign, or None without a sign (writes remain in buchete.py: imagine.py does not open files)."""
    from . import buchete
    text = buchete._citeste_text(os.path.join(prof.director, SEMN_LIMBA))
    if text is None:
        return None
    if isinstance(text, bytes):
        text = text.decode('utf-8', 'replace')
    return text.strip()


def de_tradus(limba_=None, director_enigma2=None):
    """Profiles whose bouquet exists and was written in a language other than the current one (without sign: written
    by a version that put names in Romanian). A few os.stat and a small file, on the main thread."""
    from . import buchete
    limba_ = limba_acum() if limba_ is None else limba_
    if not limba_:
        return []
    director = director_enigma2 or buchete.DIRECTOR_ENIGMA2
    rez = []
    for prof, _cale in profiluri():
        if not os.path.exists(os.path.join(director, prof.buchet)) or _limba_din_semn(prof) == limba_:
            continue
        # a bouquet removed by the user from the list (file remaining, e.g. after a channel editor on PC) does not return: rebuilding
        # would put it back in bouquets.* (buchete.asigura_index), as at startup (SEMN_BUCHET)
        index = buchete._citeste_text(os.path.join(director, prof.index_buchete))
        if isinstance(index, bytes):
            index = index.decode('utf-8', 'replace')
        if index and ('"%s"' % prof.buchet) in index:
            rez.append(prof)
    return rez


def traduce_buchetele(lucrari, limba_, director_enigma2=None):
    """In thread, under the write lock: jobs = [(profile, merged list)]; each bouquet remade in the current language
    (bouquets.remake, without reload), then the language sign. A failed profile does not receive the sign (resumed at
    the next startup). -> True if any bouquet changed."""
    from . import buchete
    schimbat = False
    for prof, lista in lucrari:
        rez = buchete.reface(prof, lista, director_enigma2, reincarca=False)
        if rez.get('eroare'):
            continue
        schimbat = schimbat or bool(rez.get('schimbat'))
        buchete.scrie_atomic(os.path.join(prof.director, SEMN_LIMBA), limba_.encode('utf-8'))
        jurnal.noteaza(prof.eticheta, 'buchetul scris in limba %s' % limba_)
    return schimbat


def _buchete_traduse(ok, rez):
    if not ok:
        jurnal.noteaza('imagine', 'buchetele nu s-au putut scrie in limba noua (se reia la pornirea urmatoare): %s' % rez)
    if not ok or rez:
        from . import buchete
        buchete.reincarca_buchete()


def retradu(*_a):
    """On the main thread (at startup and from Components.Language upon language change): bouquets written in another language are remade
    in the background, with the merged list of each controller. Nothing for the user to do. Do not discard."""
    try:
        from .intrare import _controlori
        limba_ = limba_acum()
        lucrari = []
        for prof in de_tradus(limba_):
            c = _controlori.get(prof.nume)
            if c is not None:
                lucrari.append((prof, c.lista(forteaza=True)))
        if lucrari:
            _sub_zavor_in_fundal(traduce_buchetele, _buchete_traduse, lucrari, limba_)
    except Exception:
        jurnal.eroare('imagine', 'buchetele in limba noua')


def amprenta_listei(cale):
    """sha1 of the list in the image (a few tens of KB, read in thread), or None if it cannot be read. Reading remains
    in buchete.py (imagine.py does not open files)."""
    import hashlib
    from . import buchete
    text = buchete._citeste_text(cale)
    if text is None:
        return None
    if not isinstance(text, bytes):
        text = text.encode('utf-8', 'surrogateescape')
    return hashlib.sha1(text).hexdigest()


def de_refacut_dupa_lista(director_enigma2=None):
    """[(profile, image list path)] for profiles with at least one of their bouquets that exists and is in the channel list:
    prof.bouquet (DVB-T2 or DAB+ from satellite), and at T2 and BUCHET_ABERTIS (the user can keep only one). A few os.stat and
    the index, on the main thread; list fingerprint is calculated in thread (reface_dupa_lista), and rebuilding does not
    put a bouquet removed by the user into the index."""
    from . import buchete
    director = director_enigma2 or buchete.DIRECTOR_ENIGMA2
    rez = []
    for prof, cale in profiluri():
        index = buchete._citeste_text(os.path.join(director, prof.index_buchete))
        if isinstance(index, bytes):
            index = index.decode('utf-8', 'replace')
        if not index:
            continue
        fisiere = [prof.buchet] + ([buchete.BUCHET_ABERTIS] if prof.tip == 't2' else [])
        if any(os.path.exists(os.path.join(director, f)) and ('"%s"' % f) in index for f in fisiere):
            rez.append((prof, os.path.join(cale, 'date', 'frecvente.json')))
    return rez


def reface_dupa_lista(lucrari, director_enigma2=None):
    """In thread, under the write lock: jobs = [(profile, image list path, arata_nedecodabile)]. For each profile
    whose image list has a different fingerprint than the one in SEMN_LISTA (or without a sign): merged list read
    again, bouquet rebuilt (buchete.rebuild, without reloading), then the sign. A failed profile remains without
    a sign (resumed at next startup). -> True if any bouquet changed."""
    from . import buchete, liste
    schimbat = False
    for prof, incorporat, arata in lucrari:
        amprenta = amprenta_listei(incorporat)
        if amprenta is None:
            continue
        semn = os.path.join(prof.director, SEMN_LISTA)
        vechi = buchete._citeste_text(semn)
        if isinstance(vechi, bytes):
            vechi = vechi.decode('ascii', 'replace')
        if vechi is not None and vechi.strip() == amprenta:
            continue
        lista = liste.incarca(prof.tip, prof.director, incorporat)
        if not arata:
            lista = liste.fara_nedecodabile(lista)
        rez = buchete.reface(prof, lista, director_enigma2, reincarca=False, index=False)
        if rez.get('eroare'):
            continue
        schimbat = schimbat or bool(rez.get('schimbat'))
        buchete.scrie_atomic(semn, amprenta.encode('ascii'))
        jurnal.noteaza(prof.eticheta, 'buchetul refacut dupa lista din imagine (%s)' % amprenta[:12])
    return schimbat


def _buchete_dupa_lista(ok, rez):
    if not ok:
        jurnal.noteaza('imagine', 'buchetele nu s-au putut reface dupa lista din imagine (se reia la pornirea '
                       'urmatoare): %s' % rez)
    if not ok or rez:
        from . import buchete
        buchete.reincarca_buchete()


def reface_daca_lista_noua():
    """On the main thread, at startup: bouquets created from a different image list are rebuilt once in the background. No manual
    action needed. Do not discard."""
    try:
        from .intrare import _controlori
        lucrari = []
        for prof, incorporat in de_refacut_dupa_lista():
            c = _controlori.get(prof.nume)
            if c is None:
                continue
            try:
                arata = bool(c._arata_nedecodabile())
            except Exception:
                arata = False
            lucrari.append((prof, incorporat, arata))
        if lucrari:
            _sub_zavor_in_fundal(reface_dupa_lista, _buchete_dupa_lista, lucrari)
    except Exception:
        jurnal.eroare('imagine', 'buchetele dupa lista din imagine')


def _leaga_limba():
    """retradu() on every interface language change (one connection per process)."""
    if _stare.get('limba_legata'):
        return
    from Components.Language import language
    language.addCallback(retradu)
    _stare['limba_legata'] = True


def porneste(sesiune):
    """DAB and T2 zap and recording extensions, then capture on key. Do not discard."""
    from .intrare import controlor
    _stare['sesiune'] = sesiune
    try:
        from . import radiouri30w

        def radiouri_gata(ok, schimbat):
            if ok and schimbat:
                from . import lamedb
                lamedb.reincarca_servicii()
            elif not ok:
                jurnal.noteaza('radio30w', 'completarea radiourilor se reia la scanare: %s' % schimbat)
        # PRF0312A (03.12.2026): completion reads the entire channel list in Python (31552 on .129) on one thread; after the startup gate
        # (Components/HdsDateFundal.py), not while the first screen and API are being built.
        try:
            from Components import HdsDateFundal
            HdsDateFundal.dupaPornire(lambda: _sub_zavor_in_fundal(radiouri30w.pune, radiouri_gata), 'radio30w')
        except ImportError:
            _sub_zavor_in_fundal(radiouri30w.pune, radiouri_gata)
    except Exception:
        jurnal.eroare('radio30w', 'completarea radiourilor directe')
    try:
        # Common settings exist before the first zap: the startup reserve is read by the kernel for each channel.
        from . import captura
        captura.configureaza()
    except Exception:
        jurnal.eroare('imagine', 'setarile comune')
    for prof, cale in profiluri():
        try:
            controlor(prof, cale).instaleaza(sesiune)
            jurnal.noteaza(prof.eticheta, 'sesiune pornita (imagine)')
        except Exception:
            jurnal.eroare(prof.eticheta, 'pornirea in imagine')
    try:
        coord = coordonator.obtine()
        if coord.ia_captura(_profil.DAB.nume):
            from . import captura
            cap = captura.obtine(coord)
            cap.sesiune = sesiune
            cap.leaga_tasta()
    except Exception:
        jurnal.eroare('imagine', 'captura pe tasta')
    _sterge_fisierele_vechi()
    try:
        # Daily list download (only if the setting is enabled; first check 5 minutes after startup).
        from . import liste
        _stare['zilnic'] = liste.zilnic()
        _stare['zilnic'].porneste()
    except Exception:
        jurnal.eroare('imagine', 'descarcarea zilnica')
    try:
        # Relays request the carrier stream at 127.0.0.1:8001; the base image lacks a streamserver (server8001.py).
        from . import server8001
        server8001.porneste()
    except Exception:
        jurnal.eroare('imagine', 'serverul local de flux')
    try:
        lipsa = de_pus()
        if lipsa:
            _sub_zavor_in_fundal(pune_buchetele, _buchete_puse, lipsa)
    except Exception:
        jurnal.eroare('imagine', 'buchetele in lista de canale')
    try:
        vechi = de_rescris_porturile()
        if vechi:
            _sub_zavor_in_fundal(rescrie_porturile, _porturi_rescrise, vechi)
    except Exception:
        jurnal.eroare('imagine', 'referintele cu port vechi')
    try:
        marcaje = de_redenumit_marcajele()
        if marcaje:
            _sub_zavor_in_fundal(redenumeste_marcajele, _marcaje_redenumite, marcaje)
    except Exception:
        jurnal.eroare('imagine', 'marcajele buchetelor')
    # Bouquet and multiplex names in the receiver's language (SEMN_LIMBA), now also upon language change.
    retradu()
    # Bouquets created from the previous image list (SEMN_LISTA): once, after an update that brings a different list.
    reface_daca_lista_noua()
    try:
        _leaga_limba()
    except Exception:
        jurnal.eroare('imagine', 'legatura cu limba interfetei')


def _sub_zavor_in_fundal(functie, la_gata, *argumente):
    """function(*arguments) in a thread, under the same lock as other bouquet and bouquets.* writes
    (rebuild, scan); la_gata(ok, result) in the main thread."""
    from . import fundal, pornire
    if _stare['fundal'] is None:
        _stare['fundal'] = fundal.Fundal('imagine')
    _stare['fundal'].lanseaza(lambda *a: pornire._sub_zavor(functie, *a), la_gata, *argumente)


def sterge_marcajele():
    """Clean enigma2 exit (interface restart from menu or web, TryQuitMainloop, SIGTERM on receiver shutdown):
    startup protection marks (marcaj.py) of both types are deleted FIRST, before any slow shutdowns (relay,
    tuner, 8001 sessions). Otherwise, a process killed during shutdown (init sends SIGKILL shortly after
    SIGTERM) leaves the mark of a recently started channel, and the next boot treats it as an interface crash and
    fails to start the channel. Do not discard."""
    from . import intrare, marcaj
    for prof, _cale in profiluri():
        try:
            c = intrare._controlori.get(prof.nume)
            if c is not None:
                c._marcaj_la = None
            if marcaj.sterge(prof.director):
                jurnal.noteaza(prof.eticheta, 'marcaj de pornire sters (iesirea enigma2)')
        except Exception:
            jurnal.eroare(prof.eticheta, 'marcajul la iesirea enigma2')


def opreste():
    """On enigma2 exit: protection marks deleted, then relays stopped and tuner released. Do not discard."""
    from . import intrare
    sterge_marcajele()
    try:
        _stare['zilnic'] and _stare['zilnic'].opreste()
    except Exception:
        jurnal.eroare('imagine', 'oprirea descarcarii zilnice')
    for prof, _cale in profiluri():
        c = intrare._controlori.get(prof.nume)
        if c is None:
            continue
        try:
            c.opreste('enigma2 se opreste')
        except Exception:
            jurnal.eroare(prof.eticheta, 'oprirea enigma2')
    try:
        from . import server8001
        server8001.opreste()
    except Exception:
        jurnal.eroare('imagine', 'oprirea serverului local de flux')
    _stare['sesiune'] = None
