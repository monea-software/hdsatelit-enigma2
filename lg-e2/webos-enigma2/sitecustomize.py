# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The start of Enigma2 on the television. Python imports this by itself, before anything else.

A start needs about 1,000 modules and 880 patterns, and used to search, read and prepare them one by one while the garbage collector went 160 times over objects that all stay.
start.bin (bundle.py) has them ready, one after the other. What is not in it is found as always; the package never changes on the television, so nothing in it can be old.
webos.py calls finished() when the interface is on the screen."""
import os
import sys

BUNDLE = "/usr/lib/hds/start.bin"
CACHE = os.environ.get("HDS_CACHE") or ""       # kept between the starts of the same installation, made anew by the service after an update
later = []      # (name, function(session) -> True when all is done): done in slices after the interface is on the screen, while no key is pressed (webos.py)
_undo = []


def _packages(m):
    """which plugins came with the image: 1.5 s to read the lists of all the packages; the image keeps the answer until a restart, here it stays"""
    if CACHE:
        m.CACHE_PLUGINURI = CACHE + "/plugins.json"


def _worker(m):
    """the image prepares modules on a second thread, for processors with a free core: here they are ready and the search only costs"""
    _undo.append(lambda n=m.MAX_MODULE: setattr(m, "MAX_MODULE", n))
    m.MAX_MODULE = 0


def _stage(m):
    """the last stage before the interface: the submenus and the catalogue of the extensions come after it"""
    def submenus(session):
        from Screens.Menu import pregatesteSubmeniuri
        return pregatesteSubmeniuri(session, plafon_s=.02)[0] == 0

    def extensions(session):
        from Components import HdsExtensiiLucru
        HdsExtensiiLucru.pregatesteCatalogul()
        return True
    m._submeniuri = lambda infobar: later.append(("submenus", submenus))
    m._extensiiGata = lambda: later.append(("extensions", extensions))


def _catalogues(m):
    """the texts of the language, 0.5 s to take apart at every start"""
    import marshal
    slow = m.GNUTranslations._parse

    def _parse(self, fp):
        kept = "%s/%s" % (CACHE, fp.name.strip("/").replace("/", "_")) if CACHE else ""
        try:
            with open(kept, "rb") as f:
                charset, info, texts = marshal.load(f)
        except Exception:
            slow(self, fp)
            try:
                with open(kept + ".new", "wb") as f:
                    marshal.dump((self._charset, self._info, self._catalog), f)
                os.replace(kept + ".new", kept)
            except Exception as e:
                print("[start] the texts are not kept:", type(e).__name__)
            return
        self._charset, self._info, self._catalog = charset, info, texts
        rule = info.get("plural-forms")
        self.plural = m.c2py(rule.split(";")[1].split("plural=")[1]) if rule else lambda n: int(n != 1)
    m.GNUTranslations._parse = _parse


AFTER = {"Components.HdsModSigur": _packages, "Components.HdsCodPregatit": _worker, "Components.HdsEtapaPornire": _stage, "gettext": _catalogues}


def finished():
    """the interface is on the screen: the collector, the patterns and the worker are as they were"""
    while _undo:
        _undo.pop()()


def _start():
    import _sre
    import gc
    import marshal
    import _thread
    from importlib import machinery, util
    fd = os.open(BUNDLE, os.O_RDONLY | os.O_CLOEXEC)
    head = os.pread(fd, 16, 0)
    assert head[:8] == b"HDSTART1" and head[8:12] == util.MAGIC_NUMBER, "made for another Python"
    size = int.from_bytes(head[12:16], "little")
    index = marshal.loads(os.pread(fd, size, 16))
    base = 16 + size

    window = [0, b""]       # the modules lie in the order in which they are asked for: a megabyte at a time, not a read for each

    def part(at, n):
        begin, data = window
        if not begin <= at <= at + n <= begin + len(data):
            begin, data = window[:] = at, os.pread(fd, max(n, 1 << 20), base + at)
            assert len(data) >= n
        return marshal.loads(memoryview(data)[at - begin:at - begin + n])

    class Ready(machinery.SourcelessFileLoader):
        def get_code(self, name):
            return part(*index[name][:2])

        def exec_module(self, module):
            super().exec_module(module)
            if module.__name__ in AFTER and "_enigma" in sys.builtin_module_names:
                AFTER[module.__name__](module)

    class Finder:
        @staticmethod
        def find_spec(name, path=None, target=None):
            known = index.get(name)
            if known is None:
                return None
            where = known[2]
            return util.spec_from_file_location(name, where, loader=Ready(name, where),
                submodule_search_locations=[where.rpartition("/")[0]] if where.endswith("/__init__.pyc") else None)

    sys.meta_path.insert(0, Finder)
    if "_enigma" not in sys.builtin_module_names:
        return      # a script, not the interface
    _undo.append(lambda: window.__setitem__(1, b""))
    gc.disable()
    _undo.append(gc.enable)
    import re._compiler as compiler
    patterns, slow = part(*index[""]), compiler.compile

    def ready(p, flags=0):
        known = patterns.pop((int(flags), p), None) if type(p) in (str, bytes) else None
        if known is None:
            return slow(p, flags)
        return _sre.compile(p, known[0], memoryview(known[1]).cast("I").tolist(), known[2], known[3], known[4])

    def back():
        compiler.compile = slow
        patterns.clear()
    compiler.compile = ready
    _undo.append(back)

    def rescue():       # if the interface never tells
        import time
        time.sleep(120)
        finished()
    _thread.start_new_thread(rescue, ())


try:
    _start()
except Exception as e:
    print("[start] without the prepared modules:", type(e).__name__, e)
