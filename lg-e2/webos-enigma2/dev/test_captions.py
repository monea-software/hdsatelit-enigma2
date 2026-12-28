# SPDX-License-Identifier: GPL-2.0-only
"""test_captions.py PYTHON_OF_THE_IMAGE NAME URL ...: real channels through the relay of the image, as Enigma2 on the television would play them, without Enigma2: the test reads the
lists and the pieces as GStreamer does, and asks captions.py for the subtitles. Prints the tracks, the clock at the zero of the player and the last lines with their place from the end
of the list. The clock itself is proved in the image, tests/test_lgw2812a_hls_subtitles.py. PYTHON_OF_THE_IMAGE with the HdsIptvSubtitrari.py that prepare.py puts in the package."""
import importlib.util
import os
import re
import sys
import time
import types
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, sys.argv[1])


class Ref(object):
    def __init__(self, text):
        self.text, self.type = text, 4097

    def getPath(self):
        return self.text

    def setPath(self, path):
        self.text = path

    toString = getPath

    def getData(self, i):
        return 0


def module(name, **more):
    m = sys.modules[name] = types.ModuleType(name)
    m.__dict__.update(more)
    return m


class Any(object):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        return Any()

    def __call__(self, *a, **k):
        return Any()

    def __iter__(self):
        return iter(())

    def __bool__(self):
        return False


enigma = module("enigma", eServiceReference=Ref)
enigma.__getattr__ = lambda n: Any()
import builtins  # noqa: E402
builtins._ = lambda t: t
spec = importlib.util.spec_from_file_location("captions", Path(__file__).resolve().parent.parent / "captions.py")
captions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(captions)
def get(u, n=None):
    with urllib.request.urlopen(u, timeout=20) as f:
        return f.geturl(), f.read(n) if n else f.read()


class Service(object):
    """what Enigma2 has for the subtitles of a film"""
    def __init__(self):
        self.tracks, self.lines, self.now, self.given = [], [], None, 0

    def subtitle(self):
        return self

    def seek(self):
        return self

    def getPlayPosition(self):
        return [0, self.now * 90] if self.now is not None else [1, 0]

    def setExternalSubtitles(self, t):
        self.tracks = t

    def setExternalSubtitleCues(self, i, lines):
        self.lines, self.given = lines, self.given + 1


def renewed():
    """a newer list waits for the end of the line on screen, when that line is in it; not when it is gone or nothing is shown"""
    s, bar = Service(), types.SimpleNamespace(selected_subtitle=(2, 100, 0, 0, ""))
    c = captions.Captions(types.SimpleNamespace(tracks=[1], start=types.SimpleNamespace(ceas=0)))
    news = []
    c.reader = types.SimpleNamespace(noi=lambda: news.pop(0) if news else None, ales=None)
    out = []
    for now, lines in ((1000, [(900, 4000, "a", False)]), (2000, [(900, 5000, "a", False)]), (2500, [(900, 5000, "a", False), (5200, 6000, "b", False)]), (3990, None), (4015, None),
            (5300, [(5200, 6000, "c", False)])):
        if lines:
            news.append((0, lines))
        s.now = now
        out.append((c.step(s, bar), s.given, len(s.lines)))
    return out == [(0, 1, 1), (2010, 1, 1), (1510, 1, 1), (20, 1, 1), (0, 2, 2), (0, 3, 1)], out


bad = 0
fine, seen = renewed()
print("ok     a newer list" if fine else "NOT OK a newer list %r" % (seen,))
bad += not fine
for name, url in zip(sys.argv[2::2], sys.argv[3::2]):
    t = captions.target(url)
    if t is None:
        print("NOT OK", name, "is not a channel for the relay")
        bad += 1
        continue
    flux, local = captions.Relay.play(*t)
    try:
        u, text = get(local)
        lines = text.decode().splitlines()
        variant = next((lines[i + 1] for i, l in enumerate(lines) if l.startswith("#EXT-X-STREAM-INF")), None)
        u, text = get(urljoin(u, variant)) if variant else (u, text)
        pieces = [l for l in text.decode().splitlines() if l and not l.startswith("#")]
        get(urljoin(u, pieces[max(0, len(pieces) - 3)]))      # a player begins three pieces before the end of a live list
        again = get(u)[1].decode().splitlines()
        direct = [l for l in again if l and l[0] != "#" and "127.0.0.1" not in l]
        assert "SUBTITLES" not in "".join(lines) and (flux.start.ceas is None or len(direct) == len([l for l in again if l and l[0] != "#"])), "the list for the player"
    except Exception as e:
        print("NOT OK", name, repr(e)[:120])
        bad += 1
        continue
    s, c, bar = Service(), captions.Captions(flux), types.SimpleNamespace(selected_subtitle=(2, 100, 0, 0, ""))
    end = time.time() + 25
    while time.time() < end and len(s.lines) < 3:
        c.step(s, bar)
        time.sleep(.3)
    seen = c.reader.piste if c.reader else None
    c.end()
    read = len([1 for p in (seen or []) for _ in p.vazute])
    end = sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text.decode()))
    print("%s %s: tracks %s, clock at zero %s, %d lines, %d pieces known" % ("ok    " if s.lines else "NO LINES" if s.tracks else "NOT OK", name, [t[1] for t in s.tracks], flux.start and flux.start.ceas, len(s.lines), read))
    for l in s.lines[-3:]:
        print("        %.1f - %.1f s: %s" % (l[0] / 1000 - end, l[1] / 1000 - end, re.sub(r"\s+", " ", l[2])[:90]))
    flux.opreste()
    try:
        get(local)
        print("NOT OK", name, "still open after the end")
        bad += 1
    except urllib.error.HTTPError:
        pass
print("not ok:", bad)
os._exit(0)
