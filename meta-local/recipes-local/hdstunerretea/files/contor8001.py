# -*- coding: utf-8 -*-
"""Contorul sesiunilor pe portul 8001 al enigma2, tinut pe receptor. Facut de Monea Software pentru HD Satelit.

De ce: pe receptoarele HiSilicon (masurat pe Amiko Viper 4K V20, OpenATV 7.6, 15.09.2026) fiecare sesiune de
streaming pe portul 8001 lasa in driver ~4 MB de memorie vmalloc. Dupa ~45 de sesiuni cad decodorul video si
inregistrarea. `killall enigma2` nu repara; repara doar repornirea completa a receptorului.

Contorul numara fiecare cerere 8001 trimisa de plugin si tine numarul intr-un fisier, deci ramane si dupa o
repornire a interfetei. Se pune pe zero doar cand receptorul a pornit din nou: boot_id din nucleu; rezerva: btime
din /proc/stat; a doua rezerva: ora pornirii scoasa din /proc/uptime. Daca nu se poate afla nimic, numarul ramane
(e mai sigur pentru receptor). La 25 de sesiuni avertizeaza, la 35 refuza sesiunile noi.

Nu arunca niciodata. Dosarul fisierului nu se creeaza aici (il face instalarea pachetului); fara dosar, numarul
se tine doar in memorie.
"""
from __future__ import absolute_import

import json
import os
import threading
import time

from . import jurnal
from .unelte import citeste, scrie_atomic

ET = 'contor8001'
CALE = '/etc/enigma2/hdstunerretea/sesiuni8001.json'
AVERTISMENT = 25
REFUZ = 35
TOLERANTA_UPTIME_S = 300


def _aceeasi_pornire(a, b):
    """a, b: dict-uri de la _pornire_acum. Fara date sigure: aceeasi pornire (numarul ramane)."""
    if not a or not b:
        return True
    for cheie in ('boot_id', 'btime'):
        if cheie in a and cheie in b:
            return a[cheie] == b[cheie]
    if 'pornit_la' in a and 'pornit_la' in b:
        try:
            return abs(int(a['pornit_la']) - int(b['pornit_la'])) <= TOLERANTA_UPTIME_S
        except (TypeError, ValueError):
            return True
    return True


class Contor(object):
    def __init__(self, cale=CALE, cale_boot_id='/proc/sys/kernel/random/boot_id', cale_stat='/proc/stat',
                 cale_uptime='/proc/uptime', ceas=time.time, avertisment=AVERTISMENT, refuz=REFUZ):
        self.cale = cale
        self.cale_boot_id = cale_boot_id
        self.cale_stat = cale_stat
        self.cale_uptime = cale_uptime
        self.ceas = ceas
        self.avertisment = avertisment
        self.refuz = refuz
        self._zavor = threading.Lock()
        self._sesiuni = 0
        with self._zavor:
            self._incarca()

    # ---------------------------------------------------------------- pornirea receptorului
    def _pornire_acum(self):
        try:
            b = citeste(self.cale_boot_id, 128)
            if b and b.strip():
                return {'boot_id': b.strip().decode('ascii', 'replace')}
            s = citeste(self.cale_stat, 262144)
            if s:
                for linie in s.split(b'\n'):
                    if linie.startswith(b'btime '):
                        try:
                            return {'btime': int(linie.split()[1])}
                        except (ValueError, IndexError):
                            break
            u = citeste(self.cale_uptime, 128)
            if u:
                return {'pornit_la': int(self.ceas() - float(u.split()[0]))}
        except Exception:
            jurnal.eroare(ET, 'pornirea receptorului')
        return {}

    # ---------------------------------------------------------------- fisierul
    def _incarca(self):
        acum = self._pornire_acum()
        date = None
        brut = citeste(self.cale, 65536)
        if brut:
            try:
                date = json.loads(brut.decode('utf-8'))
                if not isinstance(date, dict) or not isinstance(date.get('sesiuni'), int):
                    date = None
            except Exception:
                date = None
        if date is None:
            return
        if _aceeasi_pornire(date.get('pornire'), acum):
            self._sesiuni = max(self._sesiuni, max(0, date['sesiuni']))
        else:
            jurnal.noteaza(ET, 'receptorul a pornit din nou: contorul 8001 incepe de la 0 (era %d)' % date['sesiuni'])
            self._sesiuni = 0
            self._scrie(acum)

    def _scrie(self, pornire=None):
        dosar = os.path.dirname(self.cale)
        if dosar and not os.path.isdir(dosar):
            return
        obiect = {'sesiuni': self._sesiuni, 'pornire': pornire if pornire is not None else self._pornire_acum(),
                  'actualizat': int(self.ceas())}
        try:
            scrie_atomic(self.cale, json.dumps(obiect, sort_keys=True).encode('utf-8'), 0o600)
        except Exception:
            jurnal.eroare(ET, 'scrierea contorului')

    # ---------------------------------------------------------------- folosire
    def _stare(self):
        n = self._sesiuni
        if n >= self.refuz:
            nivel, mesaj = 'repornire', 'repornire_completa_necesara'
        elif n >= self.avertisment:
            nivel, mesaj = 'avertisment', 'sesiuni_8001_multe'
        else:
            nivel, mesaj = 'bine', None
        return {'sesiuni': n, 'avertisment': self.avertisment, 'refuz': self.refuz, 'nivel': nivel,
                'mesaj': mesaj, 'repornire_necesara': n >= self.refuz}

    def stare(self):
        with self._zavor:
            try:
                self._incarca()
            except Exception:
                jurnal.eroare(ET, 'citirea contorului')
            return self._stare()

    def poate_deschide(self):
        return not self.stare()['repornire_necesara']

    def numara(self):
        """O sesiune 8001 noua. -> starea de dupa."""
        with self._zavor:
            try:
                self._incarca()
            except Exception:
                jurnal.eroare(ET, 'citirea contorului')
            self._sesiuni += 1
            self._scrie()
            stare = self._stare()
        if stare['nivel'] != 'bine':
            jurnal.noteaza(ET, 'ATENTIE: %d sesiuni pe portul 8001 de la pornirea receptorului (avertisment la %d, '
                               'refuz la %d); pe HiSilicon fiecare lasa memorie ocupata pana la repornirea completa'
                           % (stare['sesiuni'], self.avertisment, self.refuz))
        return stare
