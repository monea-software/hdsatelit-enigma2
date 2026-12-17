# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Cititor persistent de variante. Numai date pure, fara acces la Enigma2.

Un apel in zbor, doua blocuri de transport, rezultat complet sau eroare.
Parintele asteapta exclusiv pe lucrator. Fiecare generatie are identitate proprie.
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time

MAX_SURSA = 64 * 1024 * 1024
MAX_TOTAL = 96 * 1024 * 1024
MAX_BLOC = 32768
MAX_VARIANTE = 200000
MAX_CERERE = 8192
PAS = 16


class Anulat(Exception):
    pass


def _linie(date):
    b = json.dumps(date, ensure_ascii=True, separators=(',', ':')).encode('ascii') + b'\n'
    if len(b) > MAX_BLOC:
        raise ValueError('Bloc variante prea mare')
    return b


class ProcesVariante:
    """Acelasi mecanism HDS: interpretor nice19, pipe marginit, termen monoton."""
    def __init__(self):
        self.proces = None
        self._randuri = None
        self._cititor = None
        self._stop = None
        self._numar = 0
        self._io = threading.Lock()
        from Tools.HdsRacireProces import racire
        self._racire = racire('HdsVarianteProces')

    def inchide(self, motiv=None):
        p, self.proces = self.proces, None
        if self._stop is not None:
            self._stop.set()
        if p is not None:
            if motiv is not None:
                self._racire.esec(p, motiv)
            if p.poll() is None:
                p.kill()
            p.wait()
            for f in (p.stdin, p.stdout):
                f.close()
        if self._cititor is not None:
            self._cititor.join(1)
        self._randuri = self._cititor = self._stop = None

    def _porneste(self):
        if self.proces is not None and self.proces.poll() is None:
            return
        self.inchide('mort' if self.proces is not None else None)
        # CPU1412A: fara pornire noua cat se raceste dupa un copil cazut.
        self._racire.inainte_de_pornire()
        env = dict(os.environ)
        env['PYTHONPATH'] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        opt = {}
        if os.name == 'posix':
            python, nice = shutil.which('python3'), shutil.which('nice')
            if not python or not nice:
                raise RuntimeError('Interpretorul separat lipseste')
            cmd = [nice, '-n', '19', python]
        else:
            cmd = [sys.executable]
            opt['creationflags'] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        self.proces = p = subprocess.Popen(cmd + ['-m', 'Tools.HdsVarianteProces'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, bufsize=0, **opt)
        self._randuri, self._stop = q, stop = queue.Queue(maxsize=2), threading.Event()
        def citeste():
            try:
                from io import BufferedReader
                with BufferedReader(p.stdout) as stream:
                    while not stop.is_set():
                        b = stream.readline(MAX_BLOC + 1)
                        while not stop.is_set():
                            try:
                                q.put(b, timeout=.05)
                                break
                            except queue.Full:
                                pass
                        if not b or len(b) > MAX_BLOC:
                            break
            except (OSError, ValueError):
                if not stop.is_set():
                    try:
                        q.put_nowait(b'')
                    except queue.Full:
                        pass
        self._cititor = threading.Thread(target=citeste, name='hds-variante-pipe', daemon=True)
        self._cititor.start()

    def cere(self, cale, sem, anulat=lambda: False, timeout=180):
        if threading.current_thread() is threading.main_thread():
            raise RuntimeError('Variantele nu se asteapta pe GUI')
        from Tools.HdsRam import repaus
        with self._io:
            result = self._cere(cale, sem, anulat, timeout)
            repaus(self.inchide, self._io)
            return result

    def _cere(self, cale, sem, anulat, timeout):
        from Components import HdsVarianteCanal as V
        self._numar += 1
        ident = self._numar
        cerere = _linie([ident, cale, list(sem)])
        if len(cerere) > MAX_CERERE:
            raise ValueError('Cerere variante prea mare')
        try:
            self._porneste()
            self.proces.stdin.write(cerere)
            termen, total, nr = time.monotonic() + timeout, 0, 0
            grupe, numere, nr_numere = {}, {"tv": {}, "radio": {}}, 0
            inceput = False
            while True:
                if anulat():
                    raise Anulat()
                if time.monotonic() >= termen:
                    raise TimeoutError('Pregatirea variantelor a expirat')
                try:
                    b = self._randuri.get(timeout=min(.05, max(.001, termen-time.monotonic())))
                except queue.Empty:
                    continue
                total += len(b)
                if not b or len(b) > MAX_BLOC or not b.endswith(b'\n') or total > MAX_TOTAL:
                    raise ValueError('Transport variante incomplet sau prea mare')
                d = json.loads(b)
                if not isinstance(d, list) or len(d) < 2 or d[0] != ident:
                    raise ValueError('Raspuns variante vechi')
                fel = d[1]
                if fel == 'inceput' and not inceput and d[2] == list(sem):
                    inceput = True
                elif fel == 'variante' and inceput:
                    if len(d) != 3 or not isinstance(d[2], list) or not 1 <= len(d[2]) <= PAS:
                        raise ValueError('Bloc variante invalid')
                    for row in d[2]:
                        if not isinstance(row, list) or len(row) != len(V.Varianta.__slots__):
                            raise ValueError('Varianta invalida')
                        v = V.Varianta(*row)
                        if not isinstance(v.grupa, str) or not isinstance(v.ref, str):
                            raise ValueError('Identitate varianta invalida')
                        grupe.setdefault(v.grupa, []).append(v)
                        nr += 1
                    if nr > MAX_VARIANTE:
                        raise ValueError('Prea multe variante')
                elif fel == 'numere' and inceput:
                    if len(d) != 3 or not isinstance(d[2], list) or not 1 <= len(d[2]) <= PAS:
                        raise ValueError('Bloc numere invalid')
                    for tip, poz, n in d[2]:
                        if (tip not in numere or type(poz) is not int or type(n) is not int
                                or n < 1 or poz in numere[tip]):
                            raise ValueError('Numere variante invalide')
                        numere[tip][poz] = n
                        nr_numere += 1
                        if nr_numere > 131072:
                            raise ValueError('Prea multe pozitii')
                elif (fel == 'sfarsit' and inceput and len(d) == 5
                        and d[2:] == [len(grupe), nr, nr_numere]):
                    if any(len(l) < 2 for l in grupe.values()):
                        raise ValueError('Grupa incompleta')
                    self._racire.raspuns()
                    return grupe, numere
                else:
                    raise ValueError('Raspuns variante invalid')
                # Obiectele sunt reconstruite numai pe lucrator, in blocuri scurte.
                time.sleep(.002)
        except BaseException as e:
            from Tools.HdsRacireProces import Racita
            # Anulat = cerere inlocuita, nu un copil bolnav: oprirea lui nu raceste. La fel cand lamedb s-a schimbat
            # sub copil (el iese intentionat, „Sursa variante schimbata”): scanarea scrie de mai multe ori.
            sanatos = isinstance(e, (Anulat, Racita))
            if not sanatos and isinstance(e, ValueError):
                try:
                    sanatos = V._sem_lamedb(os.path.dirname(cale))[1] != tuple(sem)
                except Exception:
                    pass
            self.inchide(None if sanatos else type(e).__name__)
            raise


def _serveste():
    from Components import HdsVarianteCanal as V
    out = sys.stdout.buffer
    while True:
        b = sys.stdin.buffer.readline(MAX_CERERE + 1)
        if not b:
            return
        if len(b) > MAX_CERERE or not b.endswith(b'\n'):
            raise ValueError('Cerere incompleta')
        ident, cale, sem = json.loads(b)
        if not isinstance(cale, str) or V._sem_lamedb(os.path.dirname(cale))[1] != tuple(sem):
            raise ValueError('Sursa variante schimbata')
        with open(cale, 'rb') as f:
            text = f.read(MAX_SURSA + 1)
        if len(text) > MAX_SURSA:
            raise ValueError('Sursa variante prea mare')
        text = text.decode('utf-8', 'replace')
        grupe = V.grupe_din_lamedb(text)
        numere = V.numere_din_lamedb(text)
        if numere is None or V._sem_lamedb(os.path.dirname(cale))[1] != tuple(sem):
            raise ValueError('Sursa variante incompleta sau schimbata')
        out.write(_linie([ident,'inceput',sem]))
        bloc, nr = [], 0
        for lista in grupe.values():
            for v in lista:
                row = [getattr(v, a) for a in V.Varianta.__slots__]
                try:
                    _linie([ident, 'variante', bloc + [row]])
                except ValueError:
                    if not bloc:
                        raise
                    out.write(_linie([ident, 'variante', bloc]));out.flush();bloc=[]
                    _linie([ident, 'variante', [row]])
                bloc.append(row)
                nr += 1
                if nr > MAX_VARIANTE:
                    raise ValueError('Prea multe variante')
                if len(bloc) == PAS:
                    out.write(_linie([ident,'variante',bloc]));out.flush();bloc=[]
        if bloc:
            out.write(_linie([ident,'variante',bloc]))
        bloc, nr_numere = [], 0
        for tip, valori in numere.items():
            for poz, n in valori.items():
                bloc.append([tip, poz, n]);nr_numere += 1
                if len(bloc) == PAS:
                    out.write(_linie([ident, 'numere', bloc]));out.flush();bloc=[]
        if bloc:
            out.write(_linie([ident, 'numere', bloc]))
        out.write(_linie([ident,'sfarsit',len(grupe),nr,nr_numere]));out.flush()



if __name__ == '__main__':
    _serveste()
