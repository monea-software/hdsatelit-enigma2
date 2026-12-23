# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ScanerTerestru.py: the image's terrestrial scanner HDSatelit.

Written from scratch.
Opened from menu: Scan -> Terrestrial -> one of the five types (data/menu.xml sends the type as argument):
  "channel" a channel or a multiplex chosen from the channel list (VHF III 5-12, UHF 21-69)
  "band" scanning the entire terrestrial band, plus networks found in the
  signal "region" multiplexes of a region: first the user's country (Romania: MUX1 Radiocom transmitters,
             by county, from data/terestru-romania.json), then regions from terrestrial.xml, by
  country "manual" frequency, bandwidth, system, modulation, inversion, and PLP written by hand
  "automatic" a start channel, then networks read from the signal (NIT table)
Without type (ScanerTerestru(session)) it opens on the last used type, initially "manual", as before.

Systems: DVB-T/T2 (Europe, Australia, Africa, Asia); ISDB-T, DTMB, and ATSC remain in the list to receive a
clear answer: this receiver's tuner (Viper 4K V20) is DVB-C/T/T2 and has no demodulator for them. ATSC 1.0
(0.8.0, ATS0312A): with an ATSC tuner in the receiver (USB sticks), the ATSC 1.0 manual scan works on it, and without a
DVB-T tuner, any type from here scans the whole ATSC band (Screens/ScanerAtsc.py); without an ATSC tuner, as before.

DVB-T2: the kernel tunes DVB-T and DVB-T2 (lib/dvb/frontendparms.h: `system` and `plp_id`; frontend.cpp: DTV_DELIVERY_SYSTEM
and DTV_STREAM_ID properties). Types without a known system (channel, whole band, automatic, lists without the
system attribute) scan each frequency first DVB-T2, then DVB-T (HdsListeCabluTerestru.cu_ambele_sisteme); with an old
structure, without `system` (only in testing), the screen says beforehand that DVB-T2 cannot be scanned.

What is scanned is decided by the prepare(type, values) mode function, without screen, also used by the web
interface; cerere_scanare(result) makes the list for ServiceScan; choices(field) gives the selection list
rows. The common scanner screen (EcranScaner) sits in Screens/ScanerCablu.py.
"""
from __future__ import absolute_import, unicode_literals

import Components.HdsListeCabluTerestru as liste
from Screens.ScanerCablu import EcranScaner, MINUTE_CU_DURATA

CALE_CONFIG = '/etc/enigma2/hdsscaner_terestru.conf'
FELURI = ('canal', 'banda', 'regiune', 'manual', 'automat')

SISTEME = [
    (0, _('DVB-T (Europa clasic)')),
    (1, _('DVB-T2 (Europa nou, Asia)')),
    (3, _('ISDB-T (Japonia, Brazilia, America de Sud)')),
    (4, _('DTMB (China, Hong Kong, Cuba)')),
    (8, _('ATSC 1.0 (SUA, Canada, Mexic, Coreea)')),
    (9, _('ATSC 3.0 (SUA, nouă generație)')),
]

# Bandwidths used in Europe, America, and Asia; 5, 10 and 1,712 MHz (the kernel also knows them) come only from frequency
# lists. 256QAM is only for DVB-T2 (verifica_terestru).
BENZI = [
    (0, _('8 MHz (Europa standard)')),
    (1, _('7 MHz (Australia, Caraibe)')),
    (2, _('6 MHz (America, Japonia, Caraibe)')),
    (3, _('Auto')),
]

MODULATII = [
    (0, 'QPSK'), (1, '16QAM'), (2, '64QAM'), (4, '256QAM'),
    (3, _('Auto')),
]

FEC_TERESTRU = [
    (0, '1/2'), (1, '2/3'), (2, '3/4'),
    (3, '5/6'), (4, '7/8'), (5, _('Auto')),
]

INVERSARE = [(2, _('Auto')), (0, _('Normal')), (1, _('Inversat'))]


def _int(v, implicit):
    try:
        return int(v)
    except (ValueError, TypeError):
        return implicit


def nume_feluri():
    return [('canal', _('După canal sau multiplex')), ('banda', _('Toată banda')),
            ('regiune', _('După regiune sau operator')), ('manual', _('Cu date introduse manual')),
            ('automat', _('Automat, din rețeaua semnalului'))]


def titluri_scurte():
    """Type in the window title, short: the title fits even with fonts enlarged to 130 % (HdsBold 52 in 1000 px)."""
    return {'canal': _('După canal'), 'banda': _('Toată banda'), 'regiune': _('După regiune'), 'manual': _('Manual'),
            'automat': _('Automat')}


def info_sistem(cod):
    return {
        0: _('DVB-T: Europa, Africa, Australia, Asia de Sud-Est.\nBanda tipică: 8 MHz. Canale TV analog reconvertite.'),
        1: _('DVB-T2: standardul nou din Europa și Asia.\nPoate duce mai multe multiplexuri pe aceeași frecvență.\nBanda: 8 MHz (Europa), 7/6 MHz (alte regiuni).'),
        3: _('ISDB-T: Standard japonez adoptat în Brazilia, Argentina, Bolivia,\nChile, Colombia, Peru, Venezuela, Filipine, Botswana, Mozambic.\nBanda: 6 MHz. Suportă servicii mobile (One-Seg).'),
        4: _('DTMB (DMB-TH): Standard chinez. Folosit în China, Hong Kong,\nCuba, Macao, Pakistan. Banda: 8 MHz.'),
        8: _('ATSC 1.0: Standard american. SUA, Canada, Mexic, Coreea de Sud.\nBanda: 6 MHz. Modulație 8VSB (terestru) sau 64QAM (cablu).'),
        9: _('ATSC 3.0: standardul nou din SUA, folosit din 2020.\nUltra HD, HDR, sunet cu efect de spațiu.'),
    }.get(_int(cod, -1), _('Sistem necunoscut.'))


def config_implicit():
    return {'fel': 'manual', 'canal': '21', 'cu_vhf': 'da', 'regiune': '', 'frecventa': '474', 'sistem': '0',
            'banda': '0', 'mod': '3', 'inversare': '2', 'plp': ''}


def verifica_terestru(c, hz):
    """(error, note) before manual scan. prepare_terrestrial doesn't refuse anything, any unknown value
    becomes Auto, so without this check the user sees only 0 channels, without reason."""
    if not liste.FRECV_MIN_MHZ * 1000000 <= hz <= liste.FRECV_MAX_MHZ * 1000000:
        return _('Frecvența %s MHz e în afara benzii terestre (%d-%d MHz). Scrie-o în MHz, de exemplu 474.') % (
            liste.mhz(hz), liste.FRECV_MIN_MHZ, liste.FRECV_MAX_MHZ), ''
    banda = _int(c.get('banda'), 3)
    if banda not in [x[0] for x in BENZI]:
        return _('Lățimea de bandă aleasă nu e primită: imaginea știe numai 8, 7, 6 MHz și Auto. Alege alta.'), ''
    mod = _int(c.get('mod'), 3)
    if mod not in [x[0] for x in MODULATII]:
        return _('Modulația aleasă nu e primită. Alege alta.'), ''
    if mod == liste.TER_QAM256 and _int(c.get('sistem'), 0) != 1:
        return _('256QAM e numai la DVB-T2: alege DVB-T2 la Sistem sau altă modulație.'), ''
    if banda == 3:
        return None, _('Lățimea de bandă Auto nu merge pe toate tunerele; dacă iese 0 canale, alege 8 MHz.')
    return None, ''


# ---------------------------------------------------------------- selection lists
def campuri(fel):
    """Type rows: [(key, label, type, options)], as in Screens/ScanerCablu.py (fields)."""
    if fel == 'canal':
        return [('canal', _('Canalul'), 'alegere', None)]
    if fel == 'automat':
        return [('canal', _('Canalul de pornire'), 'alegere', None)]
    if fel == 'banda':
        # UHF9: last channel by receiver's country (48 where the 700 MHz band is for mobile telephony)
        fara_700 = liste.ultimul_canal_uhf() == liste.ULTIMUL_CANAL_FARA_700
        return [('cu_vhf', _('Și banda VHF (canalele 5-12)'), 'lista',
                 [('da', _('Da')), ('nu', _('Nu, numai UHF 21-48') if fara_700 else _('Nu, numai UHF 21-69'))])]
    if fel == 'regiune':
        return [('regiune', _('Regiunea sau operatorul'), 'alegere', None)]
    return [('sistem', _('Sistem'), 'lista', SISTEME),
            ('frecventa', _('Frecvența (MHz, ex. 474)'), 'numeric', None),
            ('banda', _('Lățime bandă'), 'lista', BENZI),
            ('mod', _('Modulație'), 'lista', MODULATII),
            ('inversare', _('Inversare spectru'), 'lista', INVERSARE),
            ('plp', _('PLP ID (numai DVB-T2)'), 'numeric', None)]

def _text_regiune(lista):
    """Region row in the selection list: name and channels or number of frequencies, full (a row that doesn't
    fit scrolls, lib/gui/elabel.h)."""
    if 'canale' in lista:
        canale = lista['canale']
        if len(canale) > 6:
            # the whole country has 18 channels: the first four, then the last one
            sufix = ' (%s)' % (_('canalele %s') % (', '.join('%d' % c for c in canale[:4]) + ' … %d' % canale[-1]))
        else:
            sufix = ' (%s)' % liste.text_canale(canale)
        return lista['nume'] + sufix
    n = len(lista['transpondere'])
    return lista['nume'] + liste.ngettext(', %d frecvență', ', %d frecvențe', n) % n


def alegeri(camp, cale_xml=None, cale_romania=None):
    """Rows of a field's selection list: [(text, key)]; group titles have the None key."""
    if camp == 'regiune':
        return liste.alegeri_pe_tari(liste.liste_terestre(cale_xml, cale_romania), liste.tara_alfa3(),
                                     _text_regiune)
    if camp == 'canal':
        # MUX1 has a different channel in each zone: the sign says the counties where the channel is MUX1, not "in Romania"
        mux1 = liste.judete_pe_canal(cale_romania) if liste.tara_utilizatorului() == 'RO' else {}
        randuri = [(_('VHF III, canale de 7 MHz:'), None)]
        for canal in liste.canale():
            if canal == liste.CANALE_UHF[0]:
                randuri.append((_('UHF, canale de 8 MHz:'), None))
            text = _('Canalul %d, %s MHz') % (canal, liste.mhz(liste.frecventa_canal(canal)))
            if canal in mux1:
                # how many counties fit on a row; all are in the chosen channel's preview
                sablon = ' ' + _('(MUX1 în %s)')
                loc = liste.LATIME_RAND_ALEGERE - liste.latime_text(liste.INDENT + text + sablon % '',
                                                                   *liste.FONT_RAND_ALEGERE)
                text += sablon % liste.text_judete(mux1[canal], loc)
            randuri.append((liste.INDENT + text, str(canal)))
        return randuri
    return []


# ---------------------------------------------------------------- what is searched (without screen: screen and web)
def pregateste(fel, valori, nimmanager=None, clasa=None, cale_xml=None, cale_romania=None):
    """What is scanned for the chosen type and given values (same keys as in screen configuration).
    Returns {'type', 'transponders': [dict in kernel units], 'slot', 'flags', 'text', 'question'} or
    {'error': text}. Non-empty 'question' = user confirmation is requested before start: DVB-T2 which
    the kernel doesn't tune yet, or a long scan."""
    valori = valori or {}
    if fel not in FELURI:
        return {'eroare': _('Felul de scanare „%s" nu există. Alege unul din listă.') % fel}
    if fel == 'manual':
        sis = _int(valori.get('sistem'), 0)
        if sis in (3, 4, 8, 9):
            if sis == 8:
                nm = nimmanager
                if nm is None:
                    try:
                        from Components.NimManager import nimmanager as nm
                    except Exception:
                        nm = None
                if nm is not None and _are_atsc(nm):
                    return _prin_atsc('manual', valori, nm)
            eroare = _('%s: tunerul terestru al acestui receptor e DVB-T/T2, nu are demodulator pentru '
                       'acest standard.') % {3: 'ISDB-T', 4: 'DTMB', 8: 'ATSC 1.0', 9: 'ATSC 3.0'}[sis]
            if sis == 8:
                eroare += ' ' + _('ATSC 1.0 funcționează cu un stick ATSC. După instalarea driverului stickului, '
                                  'caută din Scanare > ATSC.')
            return {'eroare': eroare}
    if nimmanager is None:
        from Components.NimManager import nimmanager
    slot, eroare = liste.tuner_pentru(nimmanager, 'DVB-T')
    if eroare:
        if _are_atsc(nimmanager) and fel != 'manual':
            # without DVB-T tuner, but with an ATSC one: European channels here are pointless, so the whole ATSC band
            return _prin_atsc('banda', valori, nimmanager)
        if _are_atsc(nimmanager):
            eroare += ' ' + _('Receptorul are un tuner ATSC: alege la Sistem „ATSC 1.0” sau caută din Scanare > ATSC.')
        return {'eroare': eroare}
    from enigma import eComponentScan
    if clasa is None:
        from enigma import eDVBFrontendParametersTerrestrial as clasa
    retea = eComponentScan.scanNetworkSearch
    flags, note = 0, []

    if fel in ('canal', 'automat'):
        canal = _int(valori.get('canal'), 0)
        if liste.frecventa_canal(canal) is None:
            return {'eroare': _('Alege canalul din listă (OK).')}
        tps = [liste.tp_canal(canal)]
        if fel == 'automat':
            flags = retea
            text = _('Pornire de pe canalul %d (%s MHz), apoi toate multiplexurile anunțate în semnal.') % (
                canal, liste.mhz(tps[0]['frequency']))
        else:
            text = _('Canalul %d, %s MHz.') % (canal, liste.mhz(tps[0]['frequency']))
        # MUX1 has a different channel in each zone: all counties where the chosen channel is MUX1 (the list row only
        # has space for a few)
        judete = liste.judete_pe_canal(cale_romania).get(canal) if liste.tara_utilizatorului() == 'RO' else None
        if judete:
            note.append(_('Pe acest canal emite MUX1 în: %s.') % liste.text_judete(judete))
    elif fel == 'banda':
        cu_vhf = valori.get('cu_vhf', 'da') != 'nu'
        fara_700 = liste.ultimul_canal_uhf() == liste.ULTIMUL_CANAL_FARA_700
        tps = liste.maturare_terestru(cu_vhf)
        flags = retea
        # each channel is tried DVB-T2 and DVB-T (below), so the longest time is double
        incercari = len(tps) * (2 if liste.nucleul_stie_dvbt2(clasa) else 1)
        text = _('Toată banda terestră: %d canale (%s), cel mult %d minute, plus rețelele găsite în semnal.') % (
            len(tps), (_('VHF 5-12 și UHF 21-48') if cu_vhf else _('UHF 21-48')) if fara_700 else
            (_('VHF 5-12 și UHF 21-69') if cu_vhf else _('UHF 21-69')), liste.minute_maxime(incercari))
    elif fel == 'regiune':
        lista = liste.gaseste(liste.liste_terestre(cale_xml, cale_romania), valori.get('regiune'))
        if lista is None:
            return {'eroare': _('Alege regiunea din listă (OK).')}
        tps = list(lista['transpondere'])
        if not tps:
            return {'eroare': _('Lista %s nu are nicio frecvență.') % lista['nume']}
        flags = retea if lista['flags'] & 1 else 0
        text = liste.ngettext('%s (%s): %d frecvență.', '%s (%s): %d frecvențe.', len(tps)) % (
            lista['nume'], liste.nume_tara(lista['tara']), len(tps))
        if lista['ajustate']:
            note.append(_('%d valori din listă pe care imaginea nu le știe au trecut pe Auto.') % lista['ajustate'])
    else:
        hz = liste.hz_din_mhz(valori.get('frecventa'))
        if not hz:
            return {'eroare': _('Introdu frecvența în MHz, de exemplu 474.')}
        eroare, nota = verifica_terestru(valori, hz)
        if eroare:
            return {'eroare': eroare}
        if nota:
            note.append(nota)
        sis = _int(valori.get('sistem'), 0)
        plp = str(valori.get('plp', '')).strip()
        if plp and not plp.isdigit():
            return {'eroare': _('PLP ID „%s" nu e un număr.') % plp}
        tps = [liste.tp_terestru(hz, _int(valori.get('banda'), liste.TER_BW_AUTO),
                                 _int(valori.get('mod'), liste.TER_MOD_AUTO), _int(valori.get('inversare'), liste.INV_AUTO),
                                 sistem=liste.SISTEM_DVBT2 if sis == 1 else liste.SISTEM_DVBT,
                                 plp=int(plp) if (sis == 1 and plp) else None)]
        text = _('Un singur multiplex: %s MHz, %s.') % (liste.mhz(hz), 'DVB-T2' if sis == 1 else 'DVB-T')

    for tp in tps:
        motiv = liste.motiv_refuz_terestru(tp)
        if motiv:
            return {'eroare': _('Nu se poate căuta: %s.') % motiv}

    intrebari = []
    if liste.nucleul_stie_dvbt2(clasa):
        # without known system: DVB-T2, then DVB-T on the same frequency (the second attempt fails when the first one caught)
        if any(tp.get('system') is None for tp in tps):
            tps = liste.cu_ambele_sisteme(tps)
            note.append(_('Fiecare frecvență se încearcă DVB-T2 și DVB-T.'))
    else:
        romania = liste.tara_utilizatorului() == 'RO' and fel != 'manual'
        if romania:
            intrebari.append(_('Televiziunea terestră din România (rețeaua MUX1) e DVB-T2, iar imaginea acordează '
                               'deocamdată numai DVB-T. Căutarea va găsi 0 canale până la o actualizare viitoare '
                               'a imaginii.'))
        elif liste.cere_dvbt2(tps):
            intrebari.append(_('Ai cerut multiplexuri DVB-T2, iar imaginea acordează deocamdată numai DVB-T. Ele '
                               'vor ieși cu 0 canale până la o actualizare viitoare a imaginii.'))
        else:
            note.append(_('Imaginea acordează deocamdată numai DVB-T: multiplexurile DVB-T2 nu vor da canale până '
                          'la o actualizare viitoare.'))
        if flags & retea:
            note.append(_('Rețelele DVB-T2 își anunță frecvențele într-un fel pe care imaginea nu îl citește încă.'))
    minute = liste.minute_maxime(len(tps))
    if minute > MINUTE_CU_DURATA and fel != 'banda':
        note.append(_('Căutarea are %d încercări și poate dura până la %d minute.') % (len(tps), minute))
    try:  # SCN1312A: the channel on the other tuner continues (Components/HdsCautareTv.py)
        from Components.HdsCautareTv import nota_intrerupere
        note.append(nota_intrerupere(slot, nimmanager))
    except ImportError:
        note.append(_('Canalul se întrerupe pe durata căutării.'))
    intrebare = ''
    if intrebari:
        intrebare = ' '.join(intrebari) + ' ' + _('Cauți totuși?')
    if note:
        text += ' ' + ' '.join(note)
    return {'fel': fel, 'transpondere': tps, 'slot': slot, 'flags': flags, 'text': text, 'intrebare': intrebare}


def _are_atsc(nimmanager):
    """The receiver has an ATSC tuner (Screens/ScanerAtsc.py); False even when the module is missing."""
    try:
        from Screens import ScanerAtsc
        return any(n.isCompatible('ATSC') for n in getattr(nimmanager, 'nim_slots', []) or [])
    except Exception:
        return False


def _prin_atsc(fel, valori, nimmanager):
    """ATSC scan (Screens/ScanerAtsc.prepare): manual on the written frequency, 8VSB, or whole band; the result
    carries 'atsc', so cerere_scanare makes ATSC parameters."""
    from Screens import ScanerAtsc as A
    if fel == 'manual':
        rez = A.pregateste('manual', {'frecventa': valori.get('frecventa'), 'modulatie': A.MOD_VSB8}, nimmanager)
    else:
        rez = A.pregateste('banda', {}, nimmanager)
        if not rez.get('eroare'):
            rez['text'] = _('Receptorul n-are tuner DVB-T, dar are un tuner ATSC: se caută toată banda ATSC '
                            '(Scanare > ATSC are și celelalte feluri).') + ' ' + rez['text']
    if not rez.get('eroare'):
        rez['atsc'] = True
        rez['fel'] = fel
    return rez


def cerere_scanare(rez, clasa=None):
    """Result of prepare -> list received by Screens.ServiceScan.ServiceScan. DVB-T2 system and PLP are
    set only if the kernel structure has them (see header)."""
    if rez.get('atsc'):
        from Screens import ScanerAtsc
        return ScanerAtsc.cerere_scanare(rez)
    if clasa is None:
        from enigma import eDVBFrontendParametersTerrestrial as clasa
    parametri = [liste.in_parametri(clasa, tp)[0] for tp in rez['transpondere']]
    # hds_fel: scan mode in /api/scan-latest (Components/HdsScanareUltima.py)
    return [{"transponders": parametri, "feid": rez['slot'], "flags": rez['flags'],
             "hds_fel": "terestru/%s" % rez.get('fel', '')}]


class ScanerTerestru(EcranScaner):
    """Terrestrial scanner: the five types from TYPES, on the first started DVB-T tuner."""

    CALE_CONFIG = CALE_CONFIG
    ANTET_CONFIG = 'Scaner Terestru HDSatelit'
    FEL_IMPLICIT = 'manual'
    CAMPURI_MHZ = ('frecventa',)

    def __init__(self, session, fel=None, config_initial=None):
        EcranScaner.__init__(self, session, fel, config_initial)

    def feluri(self):
        return nume_feluri()

    def titlu_fel(self, fel):
        return '%s: %s' % (_('Scanare terestră'), titluri_scurte().get(fel, ''))

    def config_implicit(self):
        return config_implicit()

    def potriveste_config(self, c):
        """Configuration written by old screen versions: frequency in Hz (474000000) and PLP 0 for
        "default". Now frequency is in MHz and empty PLP means default."""
        f = _int(c.get('frecventa'), 0)
        if f > 100000:
            c['frecventa'] = liste.mhz(f)
        if str(c.get('plp', '')).strip() == '0':
            c['plp'] = ''
        return c

    def campuri(self, fel):
        return campuri(fel)

    def _eticheta_valoare(self, cheie, tip, optiuni):
        # Empty PLP means the multiplex's default PLP; it is written like this in the list, not as "-"
        if cheie == 'plp' and not str(self._config.get('plp', '')).strip():
            return _('Implicit')
        text = EcranScaner._eticheta_valoare(self, cheie, tip, optiuni)
        if cheie == 'canal' and self._config.get(cheie):
            # Only channel and frequency in the row (MUX1 counties did not fit and were truncated); they remain in the selection list and
            # in the description below
            text = text.split(' (')[0]
        return text

    def alegeri(self, camp):
        return alegeri(camp)

    def pregateste(self, fel, valori):
        return pregateste(fel, valori)

    def cerere(self, rez):
        return cerere_scanare(rez)

    def preview(self, rez):
        text = rez.get('eroare') or rez.get('text', '')
        if self._config.get('fel') == 'manual':
            return info_sistem(self._config.get('sistem')) + '\n' + text
        return text
