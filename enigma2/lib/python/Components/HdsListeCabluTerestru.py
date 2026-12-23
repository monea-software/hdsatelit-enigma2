# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsListeCabluTerestru.py: frequency lists for cable scan and terrestrial scan.

Written from scratch.

Here stay the data and rules used by Screens/ScanerCablu.py, Screens/ScanerTerestru.py and web interface,
so there is a single truth:
  - readers for /etc/tuxbox/cables.xml and /etc/tuxbox/terrestrial.xml, with the country of each list (countrycode
    attribute, which lib/dvb/db.cpp does not read, so NimManager does not have it);
  - Romanian transmitters of the MUX1 network (data/terestru-romania.json, source: official Radiocom list), by county;
  - Romanian cable operators (data/cablu-romania.json: startup frequency, rate, modulation and their sources),
    placed before lists from cables.xml, which for Romania has only the "DIGI Bucharest" list;
  - terrestrial channel table (VHF III 5-12, UHF 21-69) and band sweeps;
  - user country and transition from 2-letter to 3-letter code in XML files;
  - what the image core receives (lib/dvb/frontendparms.h, lib/dvb/frontend.cpp) and what not.

Imports nothing from enigma on load, so it can be tested on PC
(test_scanare_cablu_terestru.py).

Units, at the kernel boundary (changed only once by the transponder builder, no one else): cable:
  frequency in kHz (prepare_cable in frontend.cpp multiplies it by 1000), symbol_rate in symbols/s;
  terrestrial: frequency in Hz (prepare_terrestrial sends it unchanged).
"""
from __future__ import absolute_import, unicode_literals
import io
import json
import os
import xml.etree.ElementTree as ET

from Components.HdsLatimeText import (FONT_RAND_ALEGERE, INDENT, LATIME_RAND_ALEGERE, latime as latime_text,
                                      text_incapator)

CALE_CABLURI = '/etc/tuxbox/cables.xml'
CALE_TERESTRU = '/etc/tuxbox/terrestrial.xml'
FISIER_ROMANIA = 'terestru-romania.json'
# Romanian cable operators with verified parameters (start frequency, rate, modulation, sources); None =
# search near image data (_data_path); tests put a specific path here
FISIER_CABLU_ROMANIA = 'cablu-romania.json'
CALE_CABLU_ROMANIA = None



def _forma_ro(unu, multe, n):
    """Without Components/HdsPlural (module loaded alone): plural from the catalog installed by enigma2, if any; otherwise
    the Romanian form (msgids are in Romanian): one for n == 1, otherwise many, without "de" ("20 channels")."""
    try:
        import builtins
        f = getattr(getattr(builtins.__dict__.get("_"), "__self__", None), "ngettext", None)
        if f is not None:
            return f(unu, multe, n)
    except Exception:
        pass
    return unu if n == 1 else multe


def ngettext(unu, multe, n):
    """Translated plural (Components/HdsPlural.ngettext: forms from the language's Plural-Forms, returned as Form, whose % works
    even when the form for 1 does not have the number, like "un canal" from ro.po). Without the Components package (PC tests),
    the Romanian form above. The name is the one known by xgettext."""
    try:
        from Components.HdsPlural import ngettext as plural
    except ImportError:
        return _forma_ro(unu, multe, n)
    return plural(unu, multe, n)


# ---------------------------------------------------------------- what the core has (lib/dvb/frontendparms.h)
# eDVBFrontendParametersCable, 50-70 rows
CAB_MOD_AUTO, CAB_QAM16, CAB_QAM32, CAB_QAM64, CAB_QAM128, CAB_QAM256 = 0, 1, 2, 3, 4, 5
CAB_MODULATII = (0, 1, 2, 3, 4, 5)
CAB_FEC_AUTO = 0
CAB_FEC = (0, 1, 2, 3, 4, 5, 6, 15)
INV_AUTO = 2
INVERSARI = (0, 1, 2)
# eDVBFrontendParametersTerrestrial (lib/dvb/frontendparms.h, lib/dvb/hdsterestru.h): DVB-T2 values are added
# after Auto, so old numbers remain
TER_BW_8, TER_BW_7, TER_BW_6, TER_BW_AUTO, TER_BW_5, TER_BW_1_712, TER_BW_10 = 0, 1, 2, 3, 4, 5, 6
TER_BENZI = (0, 1, 2, 3, 4, 5, 6)
TER_MOD_AUTO, TER_QAM256 = 3, 4
TER_MODULATII = (0, 1, 2, 3, 4)            # QPSK, 16QAM, 64QAM, Auto, 256QAM (256QAM only for DVB-T2)
TER_FEC_AUTO, TER_TM_AUTO, TER_GI_AUTO, TER_IER_AUTO = 5, 2, 4, 4
TER_FEC = (0, 1, 2, 3, 4, 5, 7, 8, 9)      # 1/2 2/3 3/4 5/6 7/8 Auto 8/9 3/5 4/5 (6 is written differently than lists:
# Auto) DVB-T2: kernel structure has `system` (0 DVB-T, 1 DVB-T2) and `plp_id` (-1 = default PLP), and frontend.cpp
# tunes terrestrial via properties (DTV_DELIVERY_SYSTEM, DTV_STREAM_ID). The code below sets them only if the structure
# has them (nucleul_stie_dvbt2), so that probes can also use an old structure. A transponder
# without a known system (maturation, chosen channel, lists without system attribute) is searched twice, first
# DVB-T2, then DVB-T (cu_ambele_sisteme); the kernel no longer tries the other system on a locked frequency.
SISTEM_DVBT, SISTEM_DVBT2 = 0, 1
CAMPURI_CABLU = ('frequency', 'symbol_rate', 'modulation', 'inversion', 'fec_inner')
CAMPURI_TERESTRU = ('frequency', 'bandwidth', 'code_rate_HP', 'code_rate_LP', 'modulation', 'transmission_mode',
                    'guard_interval', 'hierarchy', 'inversion')
CAMPURI_DVBT2 = ('system', 'plp_id')

# ---------------------------------------------------------------- limits.
# Band in which cable and terrestrial tuners operate in Europe: 47 MHz (VHF I) to 862 MHz (UHF 69).
FRECV_MIN_MHZ, FRECV_MAX_MHZ = 47, 862
# Cable symbol rate: NimManager.py (scan_sr_ext1/2) receives only values above 450 and at most 7230
# kSymb/s for maturation. European networks almost all use 6900 or 6875 kSymb/s.
SR_CABLU_MIN, SR_CABLU_MAX = 450, 7230
SR_CABLU_OBISNUITE = (6900, 6875)
# How long the kernel waits on a frequency without signal before moving to the next (frontend.cpp, calcLockTimeout,
# cable and terrestrial): 5 seconds. This is the source of the longest maturation duration shown to the user beforehand.
SECUNDE_ACORDARE = 5

# Cable maturation: 8 MHz raster from 122 to 858 MHz, 93 frequencies, same as the maturation list with 8 MHz step, SR
# 6875/6900 and QAM 64/256 from cables.xml. It is done here, not taken from the file, because we do not know
# which version of the file is on each receiver.
FRECVENTE_CABLU_MHZ = tuple(range(122, 859, 8))

# European terrestrial channels (ITU GE06 plan, same as the "Europe, Middle East, Africa" list in
# terrestrial.xml): VHF III channels 5-12 on 7 MHz, from 177.5 MHz; UHF channels 21-69 on 8 MHz, from 474 MHz.
CANALE_VHF = tuple(range(5, 13))
CANALE_UHF = tuple(range(21, 70))


def _int(v, implicit):
    try:
        return int(v)
    except (ValueError, TypeError):
        return implicit


# ---------------------------------------------------------------- terrestrial channels
def frecventa_canal(canal):
    """Channel center frequency, in Hz, or None for a channel not in the table."""
    canal = _int(canal, 0)
    if canal in CANALE_UHF:
        return (474 + 8 * (canal - 21)) * 1000000
    if canal in CANALE_VHF:
        return 177500000 + 7000000 * (canal - 5)
    return None


def latime_canal(canal):
    """Channel bandwidth, with the kernel code: 8 MHz in UHF, 7 MHz in VHF III."""
    return TER_BW_7 if _int(canal, 0) in CANALE_VHF else TER_BW_8


def canal_din_frecventa(hz):
    """The channel whose center frequency is at most 1 MHz from the given one, or None."""
    for canal in CANALE_VHF + CANALE_UHF:
        if abs(frecventa_canal(canal) - _int(hz, 0)) <= 1000000:
            return canal
    return None


def canale(cu_vhf=True):
    return list(CANALE_VHF + CANALE_UHF) if cu_vhf else list(CANALE_UHF)


def mhz(hz):
    """474000000 -> '474', 177500000 -> '177,5'"""
    hz = _int(hz, 0)
    if hz % 1000000 == 0:
        return '%d' % (hz // 1000000)
    return ('%.3f' % (hz / 1000000.0)).rstrip('0').rstrip('.').replace('.', ',')


def hz_din_mhz(text):
    """'474' -> 474000000, '177,5' or '177.5' -> 177500000, anything else -> None."""
    try:
        valoare = float(str(text).strip().replace(',', '.'))
    except (ValueError, TypeError):
        return None
    if valoare <= 0:
        return None
    return int(round(valoare * 1000)) * 1000


# ---------------------------------------------------------------- transponders (dict, in core units)
def tp_cablu(frecventa_khz, sr_simb, modulatie=CAB_MOD_AUTO, fec=CAB_FEC_AUTO, inversare=INV_AUTO):
    return {'frequency': _int(frecventa_khz, 0), 'symbol_rate': _int(sr_simb, 0), 'modulation': _int(modulatie, 0),
            'fec_inner': _int(fec, 0), 'inversion': _int(inversare, INV_AUTO)}


def tp_terestru(frecventa_hz, latime=TER_BW_AUTO, modulatie=TER_MOD_AUTO, inversare=INV_AUTO, sistem=None,
                plp=None, crh=TER_FEC_AUTO, crl=TER_FEC_AUTO, gi=TER_GI_AUTO, tm=TER_TM_AUTO, ierarhie=TER_IER_AUTO):
    """system: None (unknown, e.g., during maturation), SISTEM_DVBT or SISTEM_DVBT2."""
    return {'frequency': _int(frecventa_hz, 0), 'bandwidth': _int(latime, TER_BW_AUTO),
            'code_rate_HP': crh, 'code_rate_LP': crl, 'modulation': _int(modulatie, TER_MOD_AUTO),
            'transmission_mode': tm, 'guard_interval': gi, 'hierarchy': ierarhie,
            'inversion': _int(inversare, INV_AUTO), 'system': sistem, 'plp_id': plp}


def tp_canal(canal, sistem=None):
    return tp_terestru(frecventa_canal(canal), latime_canal(canal), sistem=sistem)


def maturare_cablu(sr_uri=SR_CABLU_OBISNUITE, modulatii=(CAB_QAM256, CAB_QAM64), frecvente_mhz=FRECVENTE_CABLU_MHZ):
    """All frequency x rate x modulation combinations. The kernel keeps them all (lib/dvb/scan.cpp, start: for
    cable, two transponders with different modulation or rate are not the "same channel")."""
    return [tp_cablu(f * 1000, sr * 1000, m) for f in frecvente_mhz for sr in sr_uri for m in modulatii]


# UHF9 (0.8.0, Maumixio, forum 531): countries where the 700 MHz band (694-790 MHz, channels 49-60; 61-69 were given
# earlier, 800 band) moved from television to mobile telephony. There, terrestrial television stays on 470-694 MHz, channels
# 21-48 (EU Decision 2017/899), so "All band" no longer searches 21-69. Source:
# RSPG23-018 FINAL (European Commission, Radio Spectrum Policy Group, 14.06.2023, "State of play regarding award of 5G
# pioneer bands"), "700 MHz / Award" column: assigned band. Missing are those where it was not assigned: Bulgaria,
# Malta, Poland, Serbia. A region from the list (type "Region") searches its frequencies further, whatever they are.
TARI_FARA_BANDA_700 = frozenset((
    'AT', 'BE', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU', 'NL', 'PT',
    'RO', 'SK', 'SI', 'ES', 'SE', 'NO', 'IS', 'MK', 'LI'))
ULTIMUL_CANAL_FARA_700 = 48


def ultimul_canal_uhf(tara=None):
    """Last UHF channel searched by "All band" in the given country (receiver default, based on menu language): 48 where the
    700 MHz band is for mobile telephony (TARI_FARA_BANDA_700), otherwise 69."""
    if tara is None:
        tara = tara_utilizatorului()
    return ULTIMUL_CANAL_FARA_700 if (tara or '').upper() in TARI_FARA_BANDA_700 else CANALE_UHF[-1]


def maturare_terestru(cu_vhf=True, tara=None):
    ultimul = ultimul_canal_uhf(tara)
    return [tp_canal(c) for c in canale(cu_vhf) if c <= ultimul]


def cu_ambele_sisteme(transpondere):
    """Each transponder without a known system (system None) becomes two: first DVB-T2 (most current networks), then DVB-T.
    Those with a system remain as they are. The kernel (lib/dvb/scan.cpp) no longer tries a locked frequency a
    second time, so on a found multiplex the cost is a single tuning."""
    rez = []
    for tp in transpondere:
        if tp.get('system') is None:
            for sistem in (SISTEM_DVBT2, SISTEM_DVBT):
                copie = dict(tp)
                copie['system'] = sistem
                rez.append(copie)
        else:
            rez.append(tp)
    return rez


def minute_maxime(numar_transpondere):
    """Maximum duration of a scan (each frequency without signal costs SECUNDE_ACORDARE), in minutes."""
    return max(1, (numar_transpondere * SECUNDE_ACORDARE + 59) // 60)


# ---------------------------------------------------------------- what the core receives
def motiv_refuz_cablu(tp):
    """Why it makes no sense to send the transponder (text), or None. prepare_cable refuses nothing: any unknown
    code becomes Auto, and a wrong frequency or rate just yields 0 channels, without reason."""
    f, sr = tp.get('frequency', 0), tp.get('symbol_rate', 0)
    if not FRECV_MIN_MHZ * 1000 <= f <= FRECV_MAX_MHZ * 1000:
        return _('frecvența %s MHz e în afara benzii de cablu (%d-%d MHz)') % (mhz(f * 1000), FRECV_MIN_MHZ, FRECV_MAX_MHZ)
    if not SR_CABLU_MIN * 1000 < sr <= SR_CABLU_MAX * 1000:
        return _('rata de simbol %d kSymb/s nu e primită de tuner (%d-%d kSymb/s; rețelele folosesc de obicei '
                 '6900 sau 6875)') % (sr // 1000, SR_CABLU_MIN, SR_CABLU_MAX)
    if tp.get('modulation') not in CAB_MODULATII:
        return _('modulație pe care imaginea nu o știe încă')
    return None


def motiv_refuz_terestru(tp):
    f = tp.get('frequency', 0)
    if not FRECV_MIN_MHZ * 1000000 <= f <= FRECV_MAX_MHZ * 1000000:
        return _('frecvența %s MHz e în afara benzii terestre (%d-%d MHz)') % (mhz(f), FRECV_MIN_MHZ, FRECV_MAX_MHZ)
    if tp.get('bandwidth') not in TER_BENZI:
        return _('lățime de bandă pe care imaginea nu o știe (numai 8, 7, 6, 5, 10, 1,712 MHz și Auto)')
    if tp.get('modulation') not in TER_MODULATII:
        return _('modulație pe care imaginea nu o știe')
    if tp.get('modulation') == TER_QAM256 and tp.get('system') == SISTEM_DVBT:
        return _('256QAM e numai la DVB-T2')
    return None


def nucleul_stie_dvbt2(clasa):
    """True if the eDVBFrontendParametersTerrestrial structure has the `system` field (the image kernel has it from 0.6.11;
    a simulated structure without it, in tests, gives False). The class is queried, not an object: in SWIG, structure
    fields are class properties."""
    return hasattr(clasa, 'system')


def cere_dvbt2(transpondere):
    return any(tp.get('system') == SISTEM_DVBT2 for tp in transpondere)


def in_parametri(clasa, tp):
    """dict -> kernel object (eDVBFrontendParametersCable or ...Terrestrial); the class is received so the test can
    use a simulated one. DVB-T2 fields are set only if the structure has them. Returns (object, unset): unset =
    requested fields that the kernel cannot receive (DVB-T does not enter here, it is what is sent anyway)."""
    parm = clasa()
    nepuse = []
    for camp, valoare in tp.items():
        if valoare is None:
            continue
        if camp in CAMPURI_DVBT2 and not hasattr(clasa, camp):
            if not (camp == 'system' and valoare == SISTEM_DVBT):
                nepuse.append(camp)
            continue
        setattr(parm, camp, valoare)
    return parm, nepuse


def tuner_pentru(nimmanager, tip):
    """(slot, None) for the first tuner that knows `tip` ('DVB-C' or 'DVB-T') and is not set to "nothing connected" in
    Tuner settings, or (None, reason). ScanSetup also skips disabled tuners; ServiceScan would only give an error
    without explanation on them. On Viper 4K V20 tuner B is combined, DVB-C and DVB-T on the same slot."""
    oprit = None
    for nim in getattr(nimmanager, 'nim_slots', []):
        if not nim.isCompatible(tip):
            continue
        try:
            nimic = nim.config_mode == 'nothing'
        except Exception:
            nimic = False
        if not nimic:
            return nim.slot, None
        if oprit is None:
            oprit = nim.slot
    fel = _('de cablu') if tip == 'DVB-C' else _('terestru')
    if oprit is not None:
        return None, _('Tunerul %s (%s) e trecut pe „nimic conectat” în Setări tuner. Pornește-l acolo, apoi '
                       'revino aici.') % (fel, chr(ord('A') + oprit))
    return None, _('Receptorul nu are niciun tuner %s.') % fel


# ---------------------------------------------------------------- user country. 2-letter
# code (from config.osd.language, like satellite operators) -> 3-letter code from cables.xml and terrestrial.xml.
# Components/Language.py writes Serbian as "YU" (not "RS"); English has "EN", which is not a country,
# so it yields no match and lists remain by country only.
ALFA3 = {
    'RO': 'ROU', 'MD': 'MDA', 'HU': 'HUN', 'BG': 'BGR', 'RS': 'SRB', 'YU': 'SRB', 'UA': 'UKR', 'DE': 'DEU',
    'AT': 'AUT', 'CH': 'CHE', 'NL': 'NLD', 'BE': 'BEL', 'FR': 'FRA', 'GB': 'GBR', 'IE': 'IRL', 'ES': 'ESP',
    'PT': 'PRT', 'IT': 'ITA', 'GR': 'GRC', 'PL': 'POL', 'CZ': 'CZE', 'SK': 'SVK', 'SI': 'SVN', 'HR': 'HRV',
    'RU': 'RUS', 'EE': 'EST', 'LV': 'LVA', 'LT': 'LTU', 'FI': 'FIN', 'SE': 'SWE', 'NO': 'NOR', 'DK': 'DNK',
    'IS': 'ISL', 'TR': 'TUR', 'IL': 'ISR', 'AD': 'AND', 'AE': 'ARE', 'BR': 'BRA', 'AU': 'AUS', 'NZ': 'NZL',
    'CN': 'CHN', 'TH': 'THA', 'UZ': 'UZB',
}


def nume_tara(cod3):
    """Country name in the chosen language; the code, if the country is not in the table."""
    nume = {
        'ROU': _('România'), 'MDA': _('Republica Moldova'), 'HUN': _('Ungaria'), 'BGR': _('Bulgaria'),
        'SRB': _('Serbia'), 'UKR': _('Ucraina'), 'DEU': _('Germania'), 'AUT': _('Austria'), 'CHE': _('Elveția'),
        'NLD': _('Țările de Jos'), 'BEL': _('Belgia'), 'FRA': _('Franța'), 'GBR': _('Regatul Unit'),
        'IRL': _('Irlanda'), 'ESP': _('Spania'), 'PRT': _('Portugalia'), 'ITA': _('Italia'), 'GRC': _('Grecia'),
        'POL': _('Polonia'), 'CZE': _('Cehia'), 'SVK': _('Slovacia'), 'SVN': _('Slovenia'), 'HRV': _('Croația'),
        'RUS': _('Rusia'), 'EST': _('Estonia'), 'LVA': _('Letonia'), 'LTU': _('Lituania'), 'FIN': _('Finlanda'),
        'SWE': _('Suedia'), 'NOR': _('Norvegia'), 'DNK': _('Danemarca'), 'ISL': _('Islanda'), 'TUR': _('Turcia'),
        'ISR': _('Israel'), 'AND': _('Andorra'), 'ARE': _('Emiratele Arabe Unite'), 'BRA': _('Brazilia'),
        'AUS': _('Australia'), 'NZL': _('Noua Zeelandă'), 'CHN': _('China'), 'THA': _('Thailanda'),
        'UZB': _('Uzbekistan'),
    }
    return nume.get(cod3, cod3 or _('fără țară'))


def tara_din_limba(limba):
    """'ro_RO' -> 'RO'; 'sr_YU' -> 'RS'; '' if the language does not have a country part."""
    if not limba or '_' not in limba:
        return ''
    tara = limba.split('_', 1)[1].upper()
    return 'RS' if tara == 'YU' else tara


_DIN_SATELIT = None      # function from HdsOperatoriSatelit, searched only once (False = missing)


def tara_utilizatorului():
    """2-letter code of the user's country. First from Components/HdsOperatoriSatelit.py (same answer as for
    satellite operators), then, if the module is missing, from config.osd.language."""
    global _DIN_SATELIT
    if _DIN_SATELIT is None:
        try:
            from Components.HdsOperatoriSatelit import tara_utilizatorului as din_satelit
            _DIN_SATELIT = din_satelit
        except Exception:
            _DIN_SATELIT = False
    if _DIN_SATELIT:
        try:
            tara = (_DIN_SATELIT() or '').upper()
            return 'RS' if tara == 'YU' else tara
        except Exception:
            pass
    try:
        from Components.config import config
        return tara_din_limba(config.osd.language.value)
    except Exception:
        return ''


def tara_alfa3(tara2=None):
    if tara2 is None:
        tara2 = tara_utilizatorului()
    return ALFA3.get((tara2 or '').upper(), '')


# ---------------------------------------------------------------- file readers
def _chei_unice(liste):
    """Each list receives a unique key, the one used in configuration and on the web: the name, and for repeated
    names (cables.xml has, for example, two "Numericable-Belgium" lists) the name followed by " (2)"."""
    vazute = {}
    for lista in liste:
        n = vazute.get(lista['nume'], 0) + 1
        vazute[lista['nume']] = n
        lista['cheie'] = lista['nume'] if n == 1 else '%s (%d)' % (lista['nume'], n)
    return liste


def _radacina(cale):
    try:
        return ET.parse(cale).getroot()
    except Exception as e:
        print('[HdsListeCabluTerestru] nu pot citi %s: %s' % (cale, e))
        return None


def citeste_cabluri(cale=None):
    """Lists from cables.xml: [{'key', 'name', 'country', 'flags', 'transponders': [tp_cablu], 'adjusted'}].
    Same rules as lib/dvb/db.cpp (readCables): frequency truncated to 6 digits (kHz), default modulation QAM64,
    default FEC Auto, transponders without frequency or rate skipped. In addition to db.cpp: list country, and
    codes that the kernel structure does not have (modulation 6 and fec_inner 9 from newer files) switch to Auto
    here, visibly (counted in 'adjusted'), not silently in prepare_cable."""
    rad = _radacina(cale or CALE_CABLURI)
    if rad is None:
        return []
    liste = []
    for el in rad:
        if el.get('name') is None:
            continue
        lista = {'nume': el.get('name'), 'tara': (el.get('countrycode') or '').upper(),
                 'flags': _int(el.get('flags'), 0), 'transpondere': [], 'ajustate': 0}
        for t in el:
            f, sr = _int(t.get('frequency'), 0), _int(t.get('symbol_rate'), 0)
            if not f or not sr:
                continue
            while f > 999999:
                f //= 10
            tp = tp_cablu(f, sr, _int(t.get('modulation'), CAB_QAM64), _int(t.get('fec_inner'), CAB_FEC_AUTO))
            if tp['modulation'] not in CAB_MODULATII:
                tp['modulation'] = CAB_MOD_AUTO
                lista['ajustate'] += 1
            if tp['fec_inner'] not in CAB_FEC:
                tp['fec_inner'] = CAB_FEC_AUTO
                lista['ajustate'] += 1
            lista['transpondere'].append(tp)
        liste.append(lista)
    return _chei_unice(liste)


def _fec_din_lista(v):
    """code_rate from terrestrial.xml: 6 means different things in lists (None or 6/7), so Auto, as in db.cpp."""
    v = _int(v, TER_FEC_AUTO)
    return TER_FEC_AUTO if v == 6 else v


# terrestrial fields: (field, kernel values, Auto value)
_VALIDE_TERESTRU = (('bandwidth', TER_BENZI, TER_BW_AUTO), ('modulation', TER_MODULATII, TER_MOD_AUTO),
                    ('guard_interval', (0, 1, 2, 3, 4, 5, 6, 7), TER_GI_AUTO),
                    ('transmission_mode', (0, 1, 2, 3, 4, 5, 6), TER_TM_AUTO),
                    ('hierarchy', (0, 1, 2, 3, 4), TER_IER_AUTO), ('inversion', INVERSARI, INV_AUTO),
                    ('code_rate_HP', TER_FEC, TER_FEC_AUTO), ('code_rate_LP', TER_FEC, TER_FEC_AUTO))


def citeste_terestru(cale=None):
    """Lists from terrestrial.xml, same as citeste_cabluri. Like lib/dvb/db.cpp (readTerrestrials): center frequency
    in Hz, missing values to Auto, `system` attributes (0 DVB-T, 1 DVB-T2; missing = unknown, None) and `plp_id`.
    In addition: list country, and codes that the kernel structure does not have switch to Auto visibly (counted in
    'adjusted'); code_rate 6 (written differently than lists) switches to Auto silently, as in db.cpp."""
    rad = _radacina(cale or CALE_TERESTRU)
    if rad is None:
        return []
    liste = []
    for el in rad:
        if el.get('name') is None:
            continue
        lista = {'nume': el.get('name'), 'tara': (el.get('countrycode') or '').upper(),
                 'flags': _int(el.get('flags'), 0), 'transpondere': [], 'ajustate': 0}
        for t in el:
            f = _int(t.get('centre_frequency'), 0)
            if not f:
                continue
            tp = tp_terestru(f, _int(t.get('bandwidth'), TER_BW_AUTO), _int(t.get('constellation'), TER_MOD_AUTO),
                             _int(t.get('inversion'), INV_AUTO),
                             sistem=_int(t.get('system'), None), plp=_int(t.get('plp_id'), None),
                             crh=_fec_din_lista(t.get('code_rate_hp')), crl=_fec_din_lista(t.get('code_rate_lp')),
                             gi=_int(t.get('guard_interval'), TER_GI_AUTO),
                             tm=_int(t.get('transmission_mode'), TER_TM_AUTO),
                             ierarhie=_int(t.get('hierarchy_information'), TER_IER_AUTO))
            for camp, valide, auto in _VALIDE_TERESTRU:
                if tp[camp] not in valide:
                    tp[camp] = auto
                    lista['ajustate'] += 1
            if tp['system'] not in (None, SISTEM_DVBT, SISTEM_DVBT2):
                tp['system'] = None
            if tp['system'] != SISTEM_DVBT2 or not 0 <= (tp['plp_id'] if tp['plp_id'] is not None else -1) <= 255:
                tp['plp_id'] = None
            lista['transpondere'].append(tp)
        liste.append(lista)
    return _chei_unice(liste)


_CITITE = {}


def _din_memorie(cititor, cale):
    """XML files have hundreds of KB (cables.xml ~800 KB): they are read once and reread only when they change."""
    try:
        semn = os.path.getmtime(cale)
    except OSError:
        semn = None
    cheie = (cititor.__name__, cale)
    if cheie not in _CITITE or _CITITE[cheie][0] != semn:
        _CITITE[cheie] = (semn, cititor(cale))
    return _CITITE[cheie][1]


def liste_cablu(cale=None, cale_romania=None):
    """All cable lists: first operators from data/cablu-romania.json (keys start with "ro:", so they cannot collide
    with names from cables.xml), then lists from cables.xml."""
    return citeste_cablu_romania(cale_romania) + _din_memorie(citeste_cabluri, cale or CALE_CABLURI)


def liste_terestre(cale_xml=None, cale_romania=None):
    """All terrestrial lists: first the Romanian ones (from the Radiocom list), then those from terrestrial.xml."""
    return regiuni_romania(cale_romania) + _din_memorie(citeste_terestru, cale_xml or CALE_TERESTRU)


_CAI_DATE = {}


def _cale_date(fisier):
    """Where a data file is searched: first next to other image data (/usr/share/enigma2), then in the
    repository's data/ folder (PC and emulator). Same pattern as Components/HdsJurnalVersiuni.py. The found path
    is remembered: lists are requested at every arrow in scanners, and resolveFilename and disk searching cost
    every time (a missing file is searched again next time)."""
    if fisier in _CAI_DATE:
        return _CAI_DATE[fisier]
    cai = []
    try:
        from Tools.Directories import resolveFilename, SCOPE_SKIN
        cai.append(resolveFilename(SCOPE_SKIN, fisier))
    except Exception:
        cai.append(os.path.join('/usr/share/enigma2', fisier))
    aici = os.path.dirname(os.path.abspath(__file__))
    cai.append(os.path.normpath(os.path.join(aici, '..', '..', '..', 'data', fisier)))
    for c in cai:
        if c and os.path.exists(c):
            _CAI_DATE[fisier] = c
            return c
    return cai[0]


def _citeste_json_romania(cale):
    try:
        with io.open(cale, 'r', encoding='utf-8') as f:
            date = json.load(f)
        if isinstance(date.get('emitatoare'), list):
            return date
    except Exception as e:
        print('[HdsListeCabluTerestru] nu pot citi lista emitatoarelor romanesti: %s' % e)
    return None


def citeste_romania(cale=None):
    """data/terestru-romania.json, or None if missing or corrupted."""
    return _din_memorie(_citeste_json_romania, cale or _cale_date(FISIER_ROMANIA))


# QAM from data file -> kernel code (eDVBFrontendParametersCable)
_QAM_CABLU = {16: CAB_QAM16, 32: CAB_QAM32, 64: CAB_QAM64, 128: CAB_QAM128, 256: CAB_QAM256}


def _liste_din_json_cablu(cale):
    """data/cablu-romania.json -> lists in the form of those in citeste_cabluri, plus 'type' ('startup': frequencies are
    only startup, the rest comes from the network table). Transponders with frequency or rate outside limits are skipped;
    an unknown modulation switches to Auto and is counted in 'adjusted'. Missing or corrupted file: empty list."""
    if not cale or not os.path.exists(cale):
        return []
    try:
        with io.open(cale, 'r', encoding='utf-8') as f:
            date = json.load(f)
        operatori = date.get('operatori')
        if not isinstance(operatori, list):
            raise ValueError('lipseste lista "operatori"')
    except Exception as e:
        print('[HdsListeCabluTerestru] nu pot citi lista operatorilor de cablu: %s' % e)
        return []
    liste = []
    for op in operatori:
        if not isinstance(op, dict) or not op.get('cheie') or not op.get('nume'):
            continue
        lista = {'cheie': op['cheie'], 'nume': op['nume'], 'tara': (op.get('tara') or '').upper(), 'flags': 9,
                 'fel': op.get('fel') or 'lista', 'transpondere': [], 'ajustate': 0}
        for t in op.get('transpondere') or []:
            if not isinstance(t, dict):
                continue
            mhz_tp, sr = _int(t.get('mhz'), 0), _int(t.get('sr'), 0)
            if not FRECV_MIN_MHZ <= mhz_tp <= FRECV_MAX_MHZ or not SR_CABLU_MIN < sr <= SR_CABLU_MAX:
                continue
            modulatie = _QAM_CABLU.get(_int(t.get('qam'), 0))
            if modulatie is None:
                modulatie = CAB_MOD_AUTO
                lista['ajustate'] += 1
            lista['transpondere'].append(tp_cablu(mhz_tp * 1000, sr * 1000, modulatie))
        if lista['transpondere']:
            liste.append(lista)
    return liste


def citeste_cablu_romania(cale=None):
    """Cable operators from data/cablu-romania.json, read once and reread only when the file changes."""
    cale = cale or CALE_CABLU_ROMANIA or _cale_date(FISIER_CABLU_ROMANIA)
    return _din_memorie(_liste_din_json_cablu, cale)


def este_nota(rand):
    """A choice list row without a key and with text pulled to the right is a note (a tip), not a group title:
    titles start from the margin, rows below them (and notes) with three spaces."""
    return rand[1] is None and rand[0][:1] == ' '


def text_canale(lista_canale):
    if len(lista_canale) == 1:
        return _('canalul %d') % lista_canale[0]
    return _('canalele %s') % ', '.join('%d' % c for c in lista_canale)


def regiuni_romania(cale=None):
    """Romanian lists, made from MUX1 network transmitters: first the whole country, then one per county. Each
    channel is searched only once, on 8 MHz, as DVB-T2 (that is how MUX1 broadcasts)."""
    date = citeste_romania(cale)
    if not date:
        return []
    pe_judete = {}
    for e in date['emitatoare']:
        canal = _int(e.get('canal'), 0)
        if frecventa_canal(canal) is None or not e.get('judet'):
            continue
        pe_judete.setdefault(e['judet'], set()).add(canal)
    if not pe_judete:
        return []
    toate = sorted(set().union(*pe_judete.values()))
    liste = [{'cheie': 'ro:toata', 'nume': _('România, toată rețeaua MUX1 Radiocom'), 'tara': 'ROU', 'flags': 0,
              'ajustate': 0, 'canale': toate, 'transpondere': [tp_canal(c, SISTEM_DVBT2) for c in toate]}]
    for judet in sorted(pe_judete, key=_cheie_alfabetica):
        lista_canale = sorted(pe_judete[judet])
        liste.append({'cheie': 'ro:%s' % judet, 'nume': judet, 'tara': 'ROU', 'flags': 0, 'ajustate': 0,
                      'canale': lista_canale, 'transpondere': [tp_canal(c, SISTEM_DVBT2) for c in lista_canale]})
    return liste


def canale_romania(cale=None):
    """{channel: number of MUX1 transmitters on it}, for the sign in the channel list."""
    date = citeste_romania(cale) or {'emitatoare': []}
    rez = {}
    for e in date['emitatoare']:
        canal = _int(e.get('canal'), 0)
        if frecventa_canal(canal) is not None:
            rez[canal] = rez.get(canal, 0) + 1
    return rez


def judete_pe_canal(cale=None):
    """{channel: [counties with MUX1 transmitters on it, in alphabetical order]}. The MUX1 network uses a different channel in
    each area (channel 21 is MUX1 only in some counties), so the sign in the channel list says where."""
    date = citeste_romania(cale) or {'emitatoare': []}
    rez = {}
    for e in date['emitatoare']:
        canal = _int(e.get('canal'), 0)
        judet = e.get('judet')
        if frecventa_canal(canal) is not None and judet:
            rez.setdefault(canal, set()).add(judet)
    return dict((c, sorted(j, key=_cheie_alfabetica)) for c, j in rez.items())


def _cheie_alfabetica(text):
    """Alphabetical order without diacritics (Calarasi before Cluj)."""
    import unicodedata
    return ''.join(ch for ch in unicodedata.normalize('NFD', text) if not unicodedata.combining(ch)).lower()


def text_judete(judete, latime=None):
    """Counties, all; with `latime` (pixels, selection window row font): how many fit, then how many are left
    ("Alba, Arad, Hunedoara and 4 more"). The full list remains in the chosen channel preview."""
    if latime is None:
        return ', '.join(judete)
    for k in range(len(judete), 0, -1):
        if k == len(judete):
            text = ', '.join(judete)
        else:
            text = _('%s și încă %d') % (', '.join(judete[:k]), len(judete) - k)
        if latime_text(text, *FONT_RAND_ALEGERE) <= latime or k == 1:
            return text
    return ''


# ---------------------------------------------------------------- order: user country first, then by country
def ordoneaza_pe_tari(liste, tara3, cu_generale=True):
    """(din_tara, pe_tari, general):
      din_tara = lists from the user's country, in their order;
      pe_tari = [(cod3, [lists])] for other countries, ordered by country name; general
      = lists without a country (only if cu_generale)."""
    din_tara, tari, generale = [], {}, []
    for lista in liste:
        if not lista.get('tara'):
            if cu_generale:
                generale.append(lista)
        elif tara3 and lista['tara'] == tara3:
            din_tara.append(lista)
        else:
            tari.setdefault(lista['tara'], []).append(lista)
    pe_tari = sorted(tari.items(), key=lambda x: nume_tara(x[0]).lower())
    return din_tara, pe_tari, generale


def alegeri_pe_tari(liste, tara3, text_lista, cu_generale=True):
    """Rows for a choice list (ChoiceBox and web): [(text, key)], with group titles that have the None key.
    The "From your country" block is always first when the country is known; if we have nothing for
    it, the block says so clearly, then other countries follow."""
    din_tara, pe_tari, generale = ordoneaza_pe_tari(liste, tara3, cu_generale)
    randuri = []
    if tara3:
        randuri.append((_('Din țara ta (%s):') % nume_tara(tara3), None))
        if din_tara:
            randuri += [('   ' + text_lista(l), l['cheie']) for l in din_tara]
        else:
            randuri.append(('   ' + _('Nu avem nicio listă pentru %s. Alege din celelalte țări.') % nume_tara(tara3),
                            None))
    for cod3, grupa in pe_tari:
        randuri.append(('%s:' % nume_tara(cod3), None))
        randuri += [('   ' + text_lista(l), l['cheie']) for l in grupa]
    if generale:
        randuri.append((_('Liste generale, fără țară:'), None))
        randuri += [('   ' + text_lista(l), l['cheie']) for l in generale]
    return randuri


def gaseste(liste, cheie):
    for lista in liste:
        if lista.get('cheie') == cheie:
            return lista
    return None
