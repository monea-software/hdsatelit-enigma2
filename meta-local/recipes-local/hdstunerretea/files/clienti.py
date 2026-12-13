# -*- coding: utf-8 -*-
"""PC-urile imperecheate cu receptorul si identitatea receptorului. Contractul: sectiunea 5.

Facut de Monea Software pentru HD Satelit.
Fisiere: /etc/enigma2/hdstunerretea/clienti.json (0600) si /etc/enigma2/hdstunerretea/id (0600).
Cheile stau in fisier ca hex; nu ajung niciodata in jurnal.
"""
from __future__ import absolute_import

import json
import os
import threading
import time

from . import protocol
from . import unelte

DOSAR = '/etc/enigma2/hdstunerretea'
GRESELI_MAXIM = 5
GRESELI_FEREASTRA_S = 600.0
REFUZ_S = 600.0


class Clienti(object):
    def __init__(self, dosar=DOSAR):
        self.dosar = dosar
        self.cale = os.path.join(dosar, 'clienti.json')
        self.cale_id = os.path.join(dosar, 'id')
        self._zavor = threading.Lock()
        self._clienti = {}
        self._greseli = {}           # client_id -> [momente monotone]
        self._refuzati = {}          # client_id -> pana cand
        self._server_id = None
        self.incarca()

    # ---------------------------------------------------------------- identitatea receptorului
    def server_id(self):
        with self._zavor:
            if self._server_id is None:
                brut = unelte.citeste(self.cale_id, 256)
                text = (brut or b'').strip().decode('ascii', 'ignore') if brut else ''
                try:
                    octeti = protocol.octeti_din_hex(text, 16)
                except protocol.EroareProtocol:
                    octeti = protocol.aleator(16)
                    try:
                        unelte.scrie_atomic(self.cale_id, protocol.hex_din(octeti).encode('ascii') + b'\n')
                    except Exception:
                        pass
                self._server_id = octeti
            return self._server_id

    # ---------------------------------------------------------------- fisierul
    def incarca(self):
        brut = unelte.citeste(self.cale)
        clienti = {}
        if brut:
            try:
                date = json.loads(brut.decode('utf-8'))
                for c in date.get('clienti', []):
                    cid = str(c['client_id']).lower()
                    protocol.octeti_din_hex(cid, 16)
                    protocol.octeti_din_hex(c['cheie'], 32)
                    clienti[cid] = c
            except Exception:
                clienti = {}
        with self._zavor:
            self._clienti = clienti

    def _salveaza(self):
        lista = sorted(self._clienti.values(), key=lambda c: c.get('adaugat', 0))
        octeti = json.dumps({'v': 1, 'clienti': lista}, indent=1, sort_keys=True).encode('utf-8')
        unelte.scrie_atomic(self.cale, octeti, 0o600)

    # ---------------------------------------------------------------- intrebari
    def cheie(self, client_id_hex):
        with self._zavor:
            c = self._clienti.get(str(client_id_hex).lower())
            return protocol.octeti_din_hex(c['cheie'], 32) if c else None

    def exista(self, client_id_hex):
        with self._zavor:
            return str(client_id_hex).lower() in self._clienti

    def lista(self):
        """Fara chei: pentru ecranul de setari."""
        with self._zavor:
            rez = []
            for c in sorted(self._clienti.values(), key=lambda x: x.get('adaugat', 0)):
                rez.append({'client_id': c['client_id'], 'nume': c.get('nume', ''), 'adaugat': c.get('adaugat'),
                            'ultima_data': c.get('ultima_data'), 'ultimul_ip': c.get('ultimul_ip')})
            return rez

    def numar(self):
        with self._zavor:
            return len(self._clienti)

    # ---------------------------------------------------------------- schimbari
    def adauga(self, client_id_hex, nume, cheie, ip):
        cid = str(client_id_hex).lower()
        acum = int(time.time())
        with self._zavor:
            if cid not in self._clienti and len(self._clienti) >= protocol.MAX_CLIENTI:
                cel_vechi = min(self._clienti.values(), key=lambda c: c.get('ultima_data') or 0)
                del self._clienti[cel_vechi['client_id']]
            self._clienti[cid] = {'client_id': cid, 'nume': str(nume)[:64], 'cheie': protocol.hex_din(cheie),
                                  'adaugat': acum, 'ultima_data': acum, 'ultimul_ip': ip}
            self._salveaza()

    def atinge(self, client_id_hex, ip):
        cid = str(client_id_hex).lower()
        with self._zavor:
            c = self._clienti.get(cid)
            if c is None:
                return
            c['ultima_data'] = int(time.time())
            c['ultimul_ip'] = ip
            try:
                self._salveaza()
            except Exception:
                pass

    def sterge(self, client_id_hex):
        cid = str(client_id_hex).lower()
        with self._zavor:
            if cid in self._clienti:
                del self._clienti[cid]
                self._salveaza()
                return True
            return False

    def sterge_toti(self):
        with self._zavor:
            self._clienti = {}
            self._salveaza()

    # ---------------------------------------------------------------- greseli de autentificare
    def refuzat(self, client_id_hex, acum):
        cid = str(client_id_hex).lower()
        with self._zavor:
            pana = self._refuzati.get(cid)
            if pana is None:
                return False
            if acum >= pana:
                del self._refuzati[cid]
                return False
            return True

    def greseala(self, client_id_hex, acum):
        """Noteaza o dovada gresita. Intoarce True daca acum clientul e refuzat 10 minute."""
        cid = str(client_id_hex).lower()
        with self._zavor:
            lista = [t for t in self._greseli.get(cid, []) if acum - t < GRESELI_FEREASTRA_S]
            lista.append(acum)
            self._greseli[cid] = lista
            if len(lista) >= GRESELI_MAXIM:
                self._refuzati[cid] = acum + REFUZ_S
                self._greseli[cid] = []
                return True
            return False
