# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ScanerAtsc.py: cautarea canalelor ATSC (America de Nord, Coreea de Sud) pe tunerele ATSC prin USB (0.8.0, ATS0312A).

Scris de la zero. Tunerele: stickurile USB ATSC (Hauppauge WinTV-HVR-950Q, 955Q si altele), pe care nucleul le da
ca FE_ATSC; enigma2 le stie din 0.8.0 (lib/dvb/hdsatsc.h). Meniul: Scanare -> ATSC, numai cand receptorul are un tuner
ATSC (data/menu.xml, requires="HdsTunerAtsc", pus de Components/NimManager.py). Felurile:
  "banda"   toata banda prin antena, 8VSB: canalele 2-36 si 38-51 (SUA, Canada si Mexic folosesc 2-36 dupa 2020,
            Coreea de Sud pana la 51; 37 e al radioastronomiei); omul apasa numai OK
  "canal"   un singur canal de emisie (2-69), 8VSB
  "lista"   o lista din atsc.xml (/etc/enigma2/atsc.xml, apoi /etc/tuxbox/atsc.xml): antena 8VSB sau cablul american
            256QAM; sistemul (ATSC sau cablu, anexa B) il spune modulatia, omul nu alege nimic
  "manual"  frecventa si modulatia scrise de mana
Numele canalelor vin din VCT (lib/dvb/hdsvct.h, citit la orice cautare); ATSC n-are SDT si NIT, deci nucleul nu le
asteapta pe transponderele ATSC (scan.cpp, hdsFaraSdt).

Ca la celelalte scanere: pregateste(fel, valori) hotaraste ce se cauta, fara ecran (si pentru interfata web,
HdsWebControl/scanare_web.py); cerere_scanare(rez) face lista pentru ServiceScan; alegeri(camp) da randurile listelor
de alegere. Ecranul e EcranScaner din Screens/ScanerCablu.py.
"""
from __future__ import absolute_import, unicode_literals

import Components.HdsListeCabluTerestru as liste
from Screens.ScanerCablu import EcranScaner

CALE_CONFIG = '/etc/enigma2/hdsscaner_atsc.conf'
FELURI = ('banda', 'canal', 'lista', 'manual')

# valorile structurii eDVBFrontendParametersATSC (lib/dvb/hdsatsc.h)
MOD_AUTO, MOD_QAM64, MOD_QAM256, MOD_VSB8, MOD_VSB16 = 0, 3, 5, 6, 7
SISTEM_ATSC, SISTEM_ANEXA_B = 0, 1
INV_AUTO = 2
# canalele de emisie (FCC 47 CFR 73.603): fara 1 si fara 37 (radioastronomie)
CANALE = list(range(2, 37)) + list(range(38, 70))
CANALE_BANDA = list(range(2, 37)) + list(range(38, 52))
FRECV_MIN_MHZ, FRECV_MAX_MHZ = 54, 864


def _int(v, implicit):
    try:
        return int(v)
    except (ValueError, TypeError):
        return implicit


def modulatii():
    """Numai ce primesc driverele stickurilor (au8522, LGDT3306A): 8VSB, 256QAM si 64QAM; Auto si 16VSB nu prind nimic
    (raman citite din listele altor receptoare, unde Auto devine modulatia sistemului: lib/dvb/hdsatsc.h)."""
    return [(MOD_VSB8, _('8VSB (antenă)')), (MOD_QAM256, _('256QAM (cablu SUA)')), (MOD_QAM64, _('64QAM (cablu SUA)'))]


def nume_feluri():
    return [('banda', _('Toată banda')), ('canal', _('Un canal de emisie')), ('lista', _('După listă')),
            ('manual', _('Cu date introduse manual'))]


def titluri_scurte():
    return {'banda': _('Toată banda'), 'canal': _('Un canal'), 'lista': _('După listă'), 'manual': _('Manual')}


def config_implicit():
    return {'fel': 'banda', 'canal': '19', 'lista': '0', 'frecventa': '503', 'modulatie': str(MOD_VSB8)}


def frecventa_canal(canal):
    """Frecventa centrala in Hz a canalului de emisie (aceeasi regula ca hdsatsc::frecventaCanal); None in afara."""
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
    """QAM = cablul american (anexa B); VSB si Auto = ATSC prin antena (hdsatsc::sistemDinModulatie)."""
    return SISTEM_ANEXA_B if 1 <= _int(modulatie, 0) <= 5 else SISTEM_ATSC


def tp(hz, modulatie=MOD_VSB8, sistem=None):
    """Transponderul in unitatile nucleului (eDVBFrontendParametersATSC)."""
    modulatie = _int(modulatie, MOD_AUTO)
    if not 0 <= modulatie <= MOD_VSB16:
        modulatie = MOD_AUTO
    if sistem not in (SISTEM_ATSC, SISTEM_ANEXA_B):
        sistem = sistem_din_modulatie(modulatie)
    return {'frequency': int(hz), 'modulation': modulatie, 'inversion': INV_AUTO, 'system': sistem}


def tuner_atsc(nimmanager):
    """(slot, None) pentru primul tuner ATSC pornit in Setari tuner, sau (None, motiv)."""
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
    """[(nume, steaguri, [tp])] din atsc.xml: listele citite de NimManager, sau citite acum (cai = probele)."""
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
    """Randurile felului: [(cheie, eticheta, tip, optiuni)], ca la celelalte scanere."""
    if fel == 'canal':
        return [('canal', _('Canalul'), 'alegere', None)]
    if fel == 'lista':
        return [('lista', _('Lista'), 'alegere', None)]
    if fel == 'manual':
        return [('frecventa', _('Frecvența (MHz, ex. 503)'), 'numeric', None),
                ('modulatie', _('Modulație'), 'lista', modulatii())]
    return []


def alegeri(camp, nimmanager=None, cai=None):
    """Randurile listei de alegere: [(text, cheie)]; titlurile de grupa au cheia None."""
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
    """Ce se cauta: {'fel', 'transpondere': [dict in unitatile nucleului], 'slot', 'flags', 'text', 'intrebare'} sau
    {'eroare': text}."""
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
    try:  # SCN1312A: canalul de pe alt tuner merge mai departe (Components/HdsCautareTv.py)
        from Components.HdsCautareTv import nota_intrerupere
        note.append(nota_intrerupere(slot, nimmanager))
    except ImportError:
        note.append(_('Canalul se întrerupe pe durata căutării.'))
    return {'fel': fel, 'transpondere': tps, 'slot': slot, 'flags': 0, 'text': text + ' ' + ' '.join(note),
            'intrebare': ''}


def cerere_scanare(rez, clasa=None):
    """Rezultatul lui pregateste -> lista primita de Screens.ServiceScan.ServiceScan."""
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
    # hds_fel: felul scanarii in /api/scan-latest (Components/HdsScanareUltima.py)
    return [{"transponders": parametri, "feid": rez['slot'], "flags": rez['flags'],
             "hds_fel": "atsc/%s" % rez.get('fel', '')}]


class ScanerAtsc(EcranScaner):
    """Scanerul ATSC: cele patru feluri din FELURI, pe primul tuner ATSC pornit."""

    CALE_CONFIG = CALE_CONFIG
    ANTET_CONFIG = 'Scaner ATSC HDSatelit: ultimii parametri folositi'
    FEL_IMPLICIT = 'banda'
    CAMPURI_MHZ = ('frecventa',)

    def __init__(self, session, fel=None, config_initial=None):
        EcranScaner.__init__(self, session, fel, config_initial)
        # acelasi desen ca scanerul terestru (skinul HDSatelit il are pe acela; fara el, desenul de rezerva)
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
            # in rand numai numele listei; numarul frecventelor ramane in lista de alegere si in descrierea de jos
            text = text.split(', ')[0]
        return text

    def alegeri(self, camp):
        return alegeri(camp)

    def pregateste(self, fel, valori):
        return pregateste(fel, valori)

    def cerere(self, rez):
        return cerere_scanare(rez)
