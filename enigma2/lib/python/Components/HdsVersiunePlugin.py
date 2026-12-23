# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Version declared locally, without importing or executing the plugin."""
import ast
from collections import OrderedDict
from functools import lru_cache
import os
from queue import Queue
import re
from threading import Thread, current_thread, main_thread

MAXIM = 256 * 1024
CHEI = ("PLUGIN_VERSION", "__version__")
VERSIUNE = re.compile(r"[0-9]+(?:\.[0-9]+){1,4}(?:[-+~][a-zA-Z0-9._-]+)?\Z")
# FIR1512A (15.12.2026): ast.parse on the whole plugin.py is a single C call that holds the GIL. On Zgemma H8.2H
# (HiSilicon, like SF8008) it took 0.5-1.5 s on a 50-370 KB plugin.py (OAWeather 549 ms, Levi45FreeServer 1229 ms,
# HdsWebControl 1527 ms), and the Extensions catalog thread did it for every installed plugin: interface and remote
# control froze for that long. Version is an assignment in the module body, so it starts at the line margin: only
# those lines are searched and ast reads only their chunk (tens of bytes). As before: only text assignments at
# module level, in file order, last one wins, PLUGIN_VERSION before __version__. Different: a file that is not
# valid Python 3 (SyntaxError further down) now shows its declared version, instead of nothing.
_CANDIDAT = re.compile(rb"(?=[A-Za-z_])[^\n]*?\b(?:PLUGIN_VERSION|__version__)[ \t]*=")
RANDURI_ATRIBUIRE = 8   # a value in parentheses can continue on the following lines


def _randuriCandidate(data):
    """Line starts (in file order) that start at the margin and assign one of the KEYS. Searching
    keys with bytes.find (memchr): a regex on the whole file took ~80 ms on a 250 KB file on H8."""
    inceputuri = set()
    for cheie in CHEI:
        cheie = cheie.encode("ascii")
        i = data.find(cheie)
        while i >= 0:
            inceputuri.add(data.rfind(b"\n", 0, i) + 1)
            i = data.find(cheie, i + len(cheie))
    for inceput in sorted(inceputuri):
        sfarsit = data.find(b"\n", inceput)
        if _CANDIDAT.match(data, inceput, len(data) if sfarsit < 0 else sfarsit):
            yield inceput


def _atribuire(data, inceput):
    """ast.Assign node from the row starting at `inceput` (with its continuation rows), or None."""
    sfarsit = inceput
    for _rand in range(RANDURI_ATRIBUIRE):
        urmator = data.find(b"\n", sfarsit)
        sfarsit = len(data) if urmator < 0 else urmator + 1
        try:
            corp = ast.parse(data[inceput:sfarsit]).body
        except (SyntaxError, ValueError, UnicodeError, RecursionError):
            if urmator < 0:
                return None
            continue
        if corp and isinstance(corp[0], ast.Assign) and corp[0].lineno == 1:
            return corp[0]
        return None
    return None


def _in_text_lung(data, inceput):
    """Line is inside a triple-quoted text (documentation), by their parity up to there."""
    return data.count(b'"""', 0, inceput) % 2 == 1 or data.count(b"'''", 0, inceput) % 2 == 1


@lru_cache(maxsize=128)
def _din_fisier(cale, timp, marime):
    if marime > MAXIM:
        return ""
    try:
        with open(cale, "rb") as stream:
            data = stream.read(MAXIM + 1)
        if len(data) > MAXIM:
            return ""
        if not cale.endswith(".py"):
            value = data.decode("utf-8-sig").strip()
            return value if VERSIUNE.fullmatch(value) else ""
        if data.startswith(b"\xef\xbb\xbf"):
            data = data[3:]
        found = {}
        for inceput in _randuriCandidate(data):
            if _in_text_lung(data, inceput):
                continue
            node = _atribuire(data, inceput)
            if node is None or not isinstance(node.value, ast.Constant) or not isinstance(node.value.value, str):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in CHEI:
                    value = node.value.value.strip()
                    if VERSIUNE.fullmatch(value):
                        found[target.id] = value
        return next((found[key] for key in CHEI if key in found), "")
    except (OSError, UnicodeError, ValueError, SyntaxError, RecursionError):
        return ""


def _citeste(dosar):
    if not dosar:
        return ""
    for name in ("plugin.py", "__init__.py", "version.txt", "version"):
        cale = os.path.join(dosar, name)
        try:
            info = os.stat(cale)
        except OSError:
            continue
        value = _din_fisier(cale, info.st_mtime_ns, info.st_size)
        if value:
            return value
    return ""


_cache = OrderedDict()
_cereri = {}
_coada = Queue()
_fir = None


def _preda(dosar, value):
    """Main thread only: memory and result consumers."""
    callbacks = _cereri.pop(dosar, ())
    _cache[dosar] = value
    _cache.move_to_end(dosar)
    while len(_cache) > 128:
        _cache.popitem(last=False)
    for gata in callbacks:
        try:
            gata(value)
        except Exception as eroare:
            print("[HdsVersiunePlugin] rezultat: %s" % type(eroare).__name__)


def _lucreaza(reactor):
    while True:
        dosar = _coada.get()
        try:
            value = _citeste(dosar)
        except Exception:
            value = ""
        reactor.callFromThread(_preda, dosar, value)


def versiune(dosar, gata=None):
    """On interface returns memory and requests verification on thread, including stat.

    Consumer receives up-to-date value via done(value), on main thread. Catalog
    workers read synchronously, before handing over the catalog to TV/web.
    """
    global _fir
    if not dosar:
        return ""
    if current_thread() is not main_thread():
        return _citeste(dosar)
    value = _cache.get(dosar, "")
    if dosar in _cereri:
        if gata is not None:
            _cereri[dosar].append(gata)
        return value
    try:
        from twisted.internet import reactor
        if _fir is None or not _fir.is_alive():
            _fir = Thread(target=_lucreaza, args=(reactor,), name="HdsVersiunePlugin", daemon=True)
            _fir.start()
    except Exception as eroare:
        print("[HdsVersiunePlugin] citire: %s" % type(eroare).__name__)
        return value
    _cereri[dosar] = [gata] if gata is not None else []
    _coada.put(dosar)
    return value


def _diferita(value, pachet):
    if not value or re.match(re.escape(value) + r"(?:[+~_-]|$)", pachet or ""):
        return ""
    return value


def diferita(dosar, pachet, gata=None):
    callback = (lambda value: gata(_diferita(value, pachet))) if gata is not None else None
    return _diferita(versiune(dosar, callback), pachet)
