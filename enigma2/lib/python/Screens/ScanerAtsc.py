# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ScanerAtsc.py: ATSC channel search (North America, South Korea) on USB ATSC tuners (0.8.0, ATS0312A).

Written from scratch. Tuners: USB ATSC sticks (Hauppauge WinTV-HVR-950Q, 955Q and others), which the core provides
as FE_ATSC; enigma2 knows them from 0.8.0 (lib/dvb/hdsatsc.h). Menu: Scan -> ATSC, only when the receiver has an ATSC tuner
(data/menu.xml, requires="HdsTunerAtsc", set by Components/NimManager.py). Modes: "band"
  whole band via antenna, 8VSB: channels 2-36 and 38-51 (USA, Canada and Mexico use 2-36 after 2020, South Korea up
            to 51; 37 is for radio astronomy); the user only presses OK "channel" a
  single broadcast channel (2-69), 8VSB "list" a list
  from atsc.xml (/etc/enigma2/atsc.xml, then /etc/tuxbox/atsc.xml): antenna 8VSB or American cable 256QAM; the system
            (ATSC or cable, annex B) is told by the modulation, the user chooses nothing "manual"
  frequency and modulation written by hand Channel
names come from VCT (lib/dvb/hdsvct.h, read at any search); ATSC has no SDT and NIT, so the core does not expect
them on ATSC transponders (scan.cpp, hdsFaraSdt).

As with other scanners: prepare(mode, values) decides what is searched, without a screen (also for web interface,
HdsWebControl/scanare_web.py); cerere_scanare(res) makes the list for ServiceScan; choices(field) gives the rows of the choice
lists. The screen is EcranScaner from Screens/ScanerCablu.py.
"""
from __future__ import absolute_import, unicode_literals

import Components.HdsListeCabluTerestru as liste
from Screens.ScanerCablu import EcranScaner

CALE_CONFIG = '/etc/enigma2/hdsscaner_atsc.conf'
FELURI = ('banda', 'canal', 'lista', 'manual')

# values of the eDVBFrontendParametersATSC structure (lib/dvb/hdsatsc.h)
MOD_AUTO, MOD_QAM64, MOD_QAM256, MOD_VSB8, MOD_VSB16 = 0, 3, 5, 6, 7
SISTEM_ATSC, SISTEM_ANEXA_B = 0, 1
INV_AUTO = 2
# broadcast channels (FCC 47 CFR 73.603): without 1 and without 37 (radio astronomy)
CANALE = list(range(2, 37)) + list(range(38, 70))
CANALE_BANDA = list(range(2, 37)) + list(range(38, 52))
FRECV_MIN_MHZ, FRECV_MAX_MHZ = 54, 864


def _int(v, implicit):
    try:
        return int(v)
    except (ValueError, TypeError):
        return implicit


def modulatii():
    """Only what the stick drivers receive (au8522, LGDT3306A): 8VSB, 256QAM and 64QAM; Auto and 16VSB find nothing (they
    remain read from other receivers' lists, where Auto becomes the system modulation: lib/dvb/hdsatsc.h)."""
    return [(MOD_VSB8, _('8VSB (antenă)')), (MOD_QAM256, _('256QAM (cablu SUA)')), (MOD_QAM64, _('64QAM (cablu SUA)'))]


def nume_feluri():
    return [('banda', _('Toată banda')), ('canal', _('Un canal de emisie')), ('lista', _('După listă')),
            ('manual', _('Cu date introduse manual'))]


def titluri_scurte():
    return {'banda': _('Toată banda'), 'canal': _('Un canal'), 'lista': _('După listă'), 'manual': _('Manual')}


def config_implicit():
    return {'fel': 'banda', 'canal': '19', 'lista': '0', 'frecventa': '503', 'modulatie': str(MOD_VSB8)}


def frecventa_canal(canal):
    """Central frequency in Hz of the broadcast channel (same rule as hdsatsc::frecventaCanal); None otherwise."""
    canal = _int(canal, 0)
    if 2 <= canal <= 4:
        return 57000000 + (canal - 2) * 6000000
    if 5 <= canal <= 6:
        return 79000000 + (canal - 5) * 6000000
    if 7 <= canal <= 13:
        return 177000000 + (canal - 7) * 6000000
    if 14 <= canal <= 69:
        return 473000000 + (canal - 14) * 6000000
    return None


def sistem_din_modulatie(modulatie):
    """QAM = American cable (annex B); VSB and Auto = ATSC via antenna (hdsatsc::sistemDinModulatie)."""
    return SISTEM_ANEXA_B if 1 <= _int(modulatie, 0) <= 5 else SISTEM_ATSC


def tp(hz, modulatie=MOD_VSB8, sistem=None):
    """Transponder in core units (eDVBFrontendParametersATSC)."""
    modulatie = _int(modulatie, MOD_AUTO)
    if not 0 <= modulatie <= MOD_VSB16:
        modulatie = MOD_AUTO
    if sistem not in (SISTEM_ATSC, SISTEM_ANEXA_B):
        sistem = sistem_din_modulatie(modulatie)
    return {'frequency': int(hz), 'modulation': modulatie, 'inversion': INV_AUTO, 'system': sistem}


def tuner_atsc(nimmanager):
    """(slot, None) for the first ATSC tuner started in Tuner settings, or (None, reason)."""
    oprit = None
    for nim in getattr(nimmanager, 'nim_slots', []) or []:
        try:
            if not nim.isCompatible('ATSC'):
                continue
        except Exception:
            continue
        try:
            nimic = nim.config_mode == 'nothing'
        except Exception:
            nimic = False
        if not nimic:
            return nim.slot, None
        if oprit is None:
            oprit = nim.slot
    if oprit is not None:
        return None, _('Tunerul ATSC (%s) e trecut pe „nimic conectat” în Setări tuner. Pornește-l acolo, apoi '
                       'revino aici.') % chr(ord('A') + oprit)
    return None, _('Receptorul nu are niciun tuner ATSC. Bagă stickul USB ATSC în receptor, apoi repornește interfața '
                   'o dată.')


def are_tuner_atsc(nimmanager=None):
    if nimmanager is None:
        try:
            from Components.NimManager import nimmanager
        except Exception:
            return False
    slot, _eroare = tuner_atsc(nimmanager)
    return slot is not None


def liste_atsc(nimmanager=None, cai=None):
    """[(name, flags, [tp])] from atsc.xml: lists read by NimManager, or read now (paths = probes)."""
    lista, tps = None, None
    if cai is None and nimmanager is not None:
        lista = getattr(nimmanager, 'atscList', None)
        tps = getattr(nimmanager, 'transpondersatsc', None)
    if not lista:
        from Components.NimManager import citesteAtsc
        lista, tps = citesteAtsc(cai)
    rez = []
    for nume, steaguri in lista or []:
        rez.append((nume, steaguri, [tp(t[1], t[2], t[4]) for t in (tps or {}).get(nume, [])]))
    return rez


def campuri(fel):
    """Mode rows: [(key, label, type, options)], as in other scanners."""
    if fel == 'canal':
        return [('canal', _('Canalul'), 'alegere', None)]
    if fel == 'lista':
        return [('lista', _('Lista'), 'alegere', None)]
    if fel == 'manual':
        return [('frecventa', _('Frecvența (MHz, ex. 503)'), 'numeric', None),
                ('modulatie', _('Modulație'), 'lista', modulatii())]
    return []


def alegeri(camp, nimmanager=None, cai=None):
    """Choice list rows: [(text, key)]; group titles have the key None."""
    if camp == 'canal':
        randuri = []
        for canal in CANALE:
            titlu = {2: _('VHF jos, canalele 2-6:'), 7: _('VHF sus, canalele 7-13:'), 14: _('UHF, canalele 14-36:'),
                     38: _('UHF, canalele 38-69 (în SUA, Canada și Mexic libere din 2020):')}.get(canal)
            if titlu:
                randuri.append((titlu, None))
            randuri.append((liste.INDENT + _('Canalul %d, %s MHz') % (canal, liste.mhz(frecventa_canal(canal))),
                            str(canal)))
        return randuri
    if camp == 'lista':
        if nimmanager is None and cai is None:
            try:
                from Components.NimManager import nimmanager
            except Exception:
                nimmanager = None
        randuri = []
        for i, (nume, _steaguri, tps) in enumerate(liste_atsc(nimmanager, cai)):
            randuri.append((nume + liste.ngettext(', %d frecvență', ', %d frecvențe', len(tps)) % len(tps), str(i)))
        return randuri
    return []


def text_modulatie(modulatie):
    for cod, text in modulatii():
        if cod == modulatie:
            return text
    return str(modulatie)


def pregateste(fel, valori, nimmanager=None, cai=None):
    """What is searched: {'mode', 'transponders': [dict in core units], 'slot', 'flags', 'text', 'prompt'} or
    {'error': text}."""
    valori = valori or {}
    if fel not in FELURI:
        return {'eroare': _('Felul de scanare „%s" nu există. Alege unul din listă.') % fel}
    if nimmanager is None:
        from Components.NimManager import nimmanager
    slot, eroare = tuner_atsc(nimmanager)
    if eroare:
        return {'eroare': eroare}
    note = []
    if fel == 'banda':
        tps = [tp(frecventa_canal(c)) for c in CANALE_BANDA]
        text = _('Toată banda ATSC prin antenă: canalele 2-36 și 38-51 (%d frecvențe), cel mult %d minute.') % (
            len(tps), liste.minute_maxime(len(tps)))
    elif fel == 'canal':
        canal = _int(valori.get('canal'), 0)
        hz = frecventa_canal(canal)
        if hz is None:
            return {'eroare': _('Alege canalul din listă (OK).')}
        tps = [tp(hz)]
        text = _('Canalul %d, %s MHz, 8VSB.') % (canal, liste.mhz(hz))
    elif fel == 'lista':
        toate = liste_atsc(nimmanager, cai)
        i = _int(valori.get('lista'), -1)
        if not toate:
            return {'eroare': _('Lista ATSC (atsc.xml) lipsește de pe receptor. Caută cu „Toată banda”.')}
        if not 0 <= i < len(toate):
            return {'eroare': _('Alege lista (OK).')}
        nume, _steaguri, tps = toate[i]
        tps = list(tps)
        if not tps:
            return {'eroare': _('Lista %s nu are nicio frecvență.') % nume}
        text = liste.ngettext('%s: %d frecvență.', '%s: %d frecvențe.', len(tps)) % (nume, len(tps))
    else:
        hz = liste.hz_din_mhz(valori.get('frecventa'))
        if not hz:
            return {'eroare': _('Introdu frecvența în MHz, de exemplu 503.')}
        if not FRECV_MIN_MHZ * 1000000 <= hz <= FRECV_MAX_MHZ * 1000000:
            return {'eroare': _('Frecvența %s MHz e în afara benzii ATSC (%d-%d MHz). Scrie-o în MHz, de exemplu 503.')
                    % (liste.mhz(hz), FRECV_MIN_MHZ, FRECV_MAX_MHZ)}
        modulatie = _int(valori.get('modulatie'), MOD_VSB8)
        if modulatie not in [c for c, _t in modulatii()]:
            return {'eroare': _('Modulația aleasă nu e primită. Alege alta.')}
        tps = [tp(hz, modulatie)]
        text = _('O singură frecvență: %s MHz, %s.') % (liste.mhz(hz), text_modulatie(modulatie))
    minute = liste.minute_maxime(len(tps))
    if fel != 'banda' and len(tps) > 1:
        note.append(_('Căutarea are %d încercări și poate dura până la %d minute.') % (len(tps), minute))
    try:  # SCN1312A: the channel on the other tuner continues (Components/HdsCautareTv.py)
        from Components.HdsCautareTv import nota_intrerupere
        note.append(nota_intrerupere(slot, nimmanager))
    except ImportError:
        note.append(_('Canalul se întrerupe pe durata căutării.'))
    return {'fel': fel, 'transpondere': tps, 'slot': slot, 'flags': 0, 'text': text + ' ' + ' '.join(note),
            'intrebare': ''}


def cerere_scanare(rez, clasa=None):
    """Result of prepare -> list received by Screens.ServiceScan.ServiceScan."""
    if clasa is None:
        from enigma import eDVBFrontendParametersATSC as clasa
    parametri = []
    for t in rez['transpondere']:
        p = clasa()
        p.frequency = t['frequency']
        p.modulation = t['modulation']
        p.inversion = t['inversion']
        p.system = t['system']
        parametri.append(p)
    # hds_fel: scan mode in /api/scan-latest (Components/HdsScanareUltima.py)
    return [{"transponders": parametri, "feid": rez['slot'], "flags": rez['flags'],
             "hds_fel": "atsc/%s" % rez.get('fel', '')}]


class ScanerAtsc(EcranScaner):
    """ATSC scanner: the four modes from MODES, on the first started ATSC tuner."""

    CALE_CONFIG = CALE_CONFIG
    ANTET_CONFIG = 'Scaner ATSC HDSatelit: ultimii parametri folositi'
    FEL_IMPLICIT = 'banda'
    CAMPURI_MHZ = ('frecventa',)

    def __init__(self, session, fel=None, config_initial=None):
        EcranScaner.__init__(self, session, fel, config_initial)
        # same design as the terrestrial scanner (the HDSatelit skin has it; without it, the fallback design)
        self.skinName = ['ScanerAtsc', 'ScanerTerestru']
        from Screens.ScanerCablu import fonturi_texte
        self._fonturi = fonturi_texte('ScanerTerestru')

    def feluri(self):
        return nume_feluri()

    def titlu_fel(self, fel):
        return '%s: %s' % (_('Scanare ATSC'), titluri_scurte().get(fel, ''))

    def config_implicit(self):
        return config_implicit()

    def campuri(self, fel):
        return campuri(fel)

    def _eticheta_valoare(self, cheie, tip, optiuni):
        text = EcranScaner._eticheta_valoare(self, cheie, tip, optiuni)
        if cheie == 'lista' and self._config.get(cheie):
            # in the row only the list name; the number of frequencies remains in the choice list and in the description below
            text = text.split(', ')[0]
        return text

    def alegeri(self, camp):
        return alegeri(camp)

    def pregateste(self, fel, valori):
        return pregateste(fel, valori)

    def cerere(self, rez):
        return cerere_scanare(rez)
