# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Versiunea declarata local, fara importarea sau executarea pluginului."""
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
        tree = ast.parse(data)
        found = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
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
    """Numai pe firul principal: memoria si consumatorii rezultatului."""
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
    """Pe interfata intoarce memoria si cere verificarea pe fir, inclusiv stat.

    Consumatorul primeste valoarea la zi prin gata(value), pe firul principal.
    Lucratorii catalogului citesc sincron, inainte sa predea catalogul TV/web.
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
