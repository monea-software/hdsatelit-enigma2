# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Carduri numai pentru masina si serviciile cu proba completa, revazuta de coordonator."""
import re

SERVICII = frozenset(('netflix', 'disney-plus', 'hbo-max', 'skyshowtime'))
PROBE = ('pagina', 'film', 'imagine', 'sunet', 'taste', 'iesire')


def pregateste(dovezi, masina):
    if not masina or not re.fullmatch(r'[a-z0-9][a-z0-9-]*', masina):
        raise ValueError('masina lipsa sau nepotrivita')
    if type(dovezi.get('schema')) is not int or dovezi['schema'] != 1 or not isinstance(dovezi.get('masini'), dict):
        raise ValueError('format dovezi nepotrivit')
    servicii = dovezi['masini'].get(masina, {})
    if not isinstance(servicii, dict) or set(servicii) - SERVICII:
        raise ValueError('servicii necunoscute')
    vizibile = {}
    for nume, proba in servicii.items():
        if not isinstance(proba, dict) or any(proba.get(p) is not True for p in PROBE):
            raise ValueError('proba incompleta: ' + nume)
        if type(proba.get('secunde')) is not int or proba['secunde'] < 60:
            raise ValueError('film prea scurt: ' + nume)
        if not isinstance(proba.get('dovada'), str) or not re.fullmatch(r'[0-9a-f]{64}', proba.get('sha256', '')):
            raise ValueError('dovada fara referinta si suma: ' + nume)
        if not proba['dovada'].strip():
            raise ValueError('dovada goala: ' + nume)
        vizibile[nume] = True
    return {'schema': 1, 'masina': masina, 'servicii': vizibile}
