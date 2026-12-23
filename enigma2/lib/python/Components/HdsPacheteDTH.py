# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Predefined satellite packages (DTH) for the user in Romania.

Where the data comes from: before, it resided in Screens/ScanSetup.py, in the
"Satellite Operator Package (DTH)" choice (scan_type == "provider_dth"). That screen no longer shows
the "Scan type" line on satellite, so the choice was left without any path to it and packages could no
longer be scanned. The data moved here, next to the rest of our components, so it no longer hangs on an
old screen, and their scanning is done from Screens/ScanerSatelit.py ("What to search" -> "Package").

An older repair is kept intact and is the only reason why units are written
explicitly below:
  1. spectrum inversion has its place; it was missing, and all values after FEC were shifted by one
     position. Here it is a named field, so it can no longer shift.
  2. frequency is written in MHz and symbol rate in kSymb/s, as the human knows them; multiplication
     by 1000 towards kernel units (kHz, respectively symbols/s) is done in a single place,
     in transpondere_pachet(). Before, values were written as if they were already in kHz and were
     multiplied again, so they left 1000 times too large.
  3. orbital position is the RAW value expected by eDVBFrontendParametersSatellite, 0..3599: 0.8 degrees
     west = 3600 - 8 = 3592, not "-8". (Confirmed on real receiver data: namespace E080000 = orbpos
     3592.) At east it is written directly: 16.0 degrees east = 160, 4.8 degrees east = 48.

Codes (system, polarization, FEC, modulation, rolloff, pilot) are those from lib/dvb/frontendparms.h
(eDVBFrontendParametersSatellite), the same ones used by Screens/ScanerSatelit.py: system 0 =
  DVB-S, 1 = DVB-S2 polarization 0
  = H, 1 = V, 2 = L, 3 = R FEC 0 = Auto,
  1 = 1/2, 2 = 2/3, 3 = 3/4, 4 = 5/6, 5 = 7/8, 6 = 8/9, ... modulation 1 = QPSK,
  2 = 8PSK, 3 = QAM16, 4 = 16APSK, 5 = 32APSK inversion 2 = Auto
  Attention: DVB-S2
does not receive FEC Auto (lib/dvb/frontend.cpp, prepare_sat: "no valid fec for DVB-S2 set .. abort"),
that is why the DVB-S2 packages below have real FEC and modulation, not Auto.

The module is data only: it imports nothing from enigma and starts nothing.
"""

# Each package: internal key, shown name, raw orbital position and its starting transponder
# (or transponders). The rest of the package channels come from network tables (NIT), that is why
# package scanning is started with network search turned on.
PACHETE = [
    {
        'cheie': 'focus_sat',
        'nume': 'Focus Sat (0.8°W Thor)',
        'pozitie': 3592,                      # 0,8 grade VEST = 3600 - 8
        'transpondere': [
            # frequency MHz, SR kSymb/s, polarization, FEC, inversion, system, modulation, rolloff, pilot
            {'frecventa': 11958, 'sr': 28000, 'pol': 1, 'fec': 5, 'inversare': 2,
             'sistem': 0, 'mod': 1, 'rolloff': 0, 'pilot': 0},
        ],
    },
    {
        'cheie': 'digi_sat',
        'nume': 'Digi TV Satelit (0.8°W Thor)',
        'pozitie': 3592,
        'transpondere': [
            {'frecventa': 12687, 'sr': 27500, 'pol': 0, 'fec': 3, 'inversare': 2,
             'sistem': 0, 'mod': 1, 'rolloff': 0, 'pilot': 0},
        ],
    },
    # the two entries below had frequencies and positions that exist neither in satellites.xml nor
    # in our scans (inherited from the old screen, without source). Replaced with what we measured on
    # the receiver. Focus Sat and Digi, above, were
    # verified and were correct.
    {
        'cheie': 'dab_sat',
        'nume': 'Radiouri DAB+ prin satelit (39,0°E)',
        'pozitie': 390,                       # 39,0 grade est (Hellas Sat)
        'transpondere': [
            {'frecventa': 12242, 'sr': 30000, 'pol': 0, 'fec': 2, 'inversare': 2,
             'sistem': 1, 'mod': 2, 'rolloff': 0, 'pilot': 0},
        ],
    },
    {
        # ATTENTION: DVB-T2 stream via satellite uses multistream (stream 0, PLS Gold 242133). The entry here does not have
        # the stream and PLS (is_id, pls_mode, pls_code), so alone it would catch nothing; the "DVB-T2 via satellite"
        # type takes the transponder from data/operatori-satelit.json, with the stream and PLS.
        'cheie': 'dvbt2_sat',
        'nume': 'Pachete DVB-T2 prin satelit (39,0°E)',
        'pozitie': 390,                       # 39,0 grade est (Hellas Sat)
        'transpondere': [
            {'frecventa': 11760, 'sr': 30000, 'pol': 0, 'fec': 2, 'inversare': 2,
             'sistem': 1, 'mod': 2, 'rolloff': 0, 'pilot': 0},
        ],
    },
]

CHEI = [p['cheie'] for p in PACHETE]


def lista_pachete():
    """[(key, name)] for the choice field in the screen, in the order above."""
    return [(p['cheie'], p['nume']) for p in PACHETE]


def pachet(cheie):
    """The package with the given key, or None."""
    for p in PACHETE:
        if p['cheie'] == cheie:
            return p
    return None


def nume_pachet(cheie):
    p = pachet(cheie)
    return p['nume'] if p else str(cheie)


def pozitie_pachet(cheie):
    """Raw orbital position (0..3599) of the package, or None if the key does not exist."""
    p = pachet(cheie)
    return p['pozitie'] if p else None


def transpondere_pachet(cheie):
    """Package transponders in kernel units: frequency in kHz, SR in symbols/s.

    The only place where multiplication by 1000 is done (see point 2 in header). Fields and their names
    are exactly those of eDVBFrontendParametersSatellite, so they can be given directly further. Returns
    [] if the key does not exist.
    """
    p = pachet(cheie)
    if not p:
        return []
    lista = []
    for t in p['transpondere']:
        lista.append({
            'frequency': t['frecventa'] * 1000,      # MHz -> kHz
            'symbol_rate': t['sr'] * 1000,           # kSymb/s -> simboluri/s
            'polarisation': t['pol'],
            'fec': t['fec'],
            'inversion': t['inversare'],
            'orbital_position': p['pozitie'],
            'system': t['sistem'],
            'modulation': t['mod'],
            'rolloff': t['rolloff'],
            'pilot': t['pilot'],
        })
    return lista
