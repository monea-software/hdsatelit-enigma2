# SPDX-License-Identifier: GPL-2.0-only
"""test_voice_way.py PYTHON_FOLDER_OF_ENIGMA2: the first voice of a session (webos.py, voices): the way is opened once with silence, and a line that comes meanwhile holds the film.
On the PC, with the modules of the image and a stand-in for aplay."""
import builtins
import importlib.util
import subprocess
import sys
import threading
import types
from pathlib import Path

builtins._ = lambda t: t
sys.path.insert(0, sys.argv[1])
spec = importlib.util.spec_from_file_location("webos", Path(__file__).resolve().parent.parent / "webos.py")
webos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webos)
bad, runs, go = 0, [], threading.Event()


def check(what, is_, wanted):
	global bad
	bad += is_ != wanted
	print("ok    " if is_ == wanted else "NOT OK", what, "" if is_ == wanted else "is %r wanted %r" % (is_, wanted))


def run(cmd, input=b"", timeout=0):
	runs.append((cmd[0], len(input), any(input)))
	go.wait(5)


subprocess.run = run
from Components import HdsFilmAsteapta as W, HdsFilmAvans as F  # noqa: E402
F.Film.vocile = lambda self, D: setattr(self, "voce", D)		# the real one asks for the voices of the lines
W.replicaNegata = lambda depozit, poz, traducere=None, voce=None: voce.missing
webos.one_voice = lambda: None		# test_one_voice.py
webos.voices()
line = lambda s, said=False: types.SimpleNamespace(s=s, spusa=said)
voice = types.SimpleNamespace(unitati=[line(9.0, True), line(10.0), line(12.0)], missing=None)
film = types.SimpleNamespace()
F.Film.vocile(film, None)
check("without a voice nothing is opened", (runs, webos.voices.wait), ([], [None]))
F.Film.vocile(film, voice)
F.Film.vocile(film, voice)
for _i in range(100):
	if runs:
		break
	go.wait(.02)
check("opened once, with silence", runs, [("aplay", 144000, False)])
check("a line that comes meanwhile holds the film", W.replicaNegata(None, 9.4, None, voice), 10.0)
check("one that is far does not", W.replicaNegata(None, 8.0, None, voice), None)
voice.missing = 9.9
check("a voice that is not ready still does", W.replicaNegata(None, 9.4, None, voice), 9.9)
go.set()
for t in threading.enumerate():
	if t.name == "webosvoice":
		t.join(5)
voice.missing = None
check("then the film goes on", (W.replicaNegata(None, 9.4, None, voice), webos.voices.wait), (None, [False]))
webos.returned()
check("a new page opens it again", webos.voices.wait, [None])
check("the times", (F.SUNET_S, W.OPRIRE_S), (.3, .6))
print("not ok:", bad)
sys.exit(bool(bad))
