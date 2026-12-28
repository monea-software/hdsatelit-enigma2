# SPDX-License-Identifier: GPL-2.0-only
"""test_one_voice.py PYTHON_FOLDER_OF_ENIGMA2: a film is read by one voice (webos.py, one_voice), on the PC, with the module of the image (HdsVoceAvans) and stand-ins for the services."""
import array
import builtins
import importlib.util
import sys
import time
import types
import threading
from pathlib import Path

builtins._ = lambda t: t
sys.path.insert(0, sys.argv[1])
spec = importlib.util.spec_from_file_location("webos", Path(__file__).resolve().parent.parent / "webos.py")
webos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webos)
from Components import HdsVoceAvans as V  # noqa: E402
webos.one_voice()
bad = 0


class Services:
	GRUPEAZA, TACERE = ("edge",), {}

	def __init__(self, fails):
		self.fails, self.asked = fails, []

	def lant(self, motor):
		return ["edge", "second", "third"]

	def voce(self, motor, d, voce):
		return (voce, "normal") if motor == d["motor"] else ("voice of " + motor, "normal")

	def audio(self, motor, voce, text, regiune, patience):
		self.asked.append((motor, text))
		time.sleep(.05)
		if self.fails(motor, text, sum(1 for x in self.asked if x == (motor, text))):
			raise OSError("no answer")
		return motor.encode()

	def grup(self, motor, voce, texts, patience):
		for t in texts:
			self.audio(motor, voce, t, "", patience)
		return motor.encode(), [(i, i + .5) for i in range(len(texts))]

	def pcm(self, motor, data, speed, volume, tone="normal"):
		return array.array("h", [9000, -9000] * 24000 * 12).tobytes()

	def repede(self, pcm, factor):
		return pcm


def film(name, fails, wanted, seconds=11.0, place=5.0):
	"""plays from `place`; the film stands, as HdsFilmAsteapta makes it, while the next line is not ready"""
	global bad
	services, said = Services(fails), []
	store = types.SimpleNamespace(replici=[[s, s + 1.0, "", "Line %d." % s, 1] for s in range(6, 40, 2)], revizie=1, lacat=threading.Lock())
	v = V.Voce(store, {"motor": "edge", "voce": "Ana", "viteza": 100, "volum_voce": 100, "ton": "normal", "regiune": ""}, lambda pcm, text: said.append((round(at, 1), text)) or True,
		lambda: None, lambda: False, lambda: .1, services)
	at, t, stood, end = place, time.monotonic(), 0.0, time.monotonic() + seconds
	who = {}
	while time.monotonic() < end:
		time.sleep(.02)
		n = time.monotonic()
		wait = next((u for u in v.unitati if at - .3 <= u.s < at + 1.0 and not u.spusa and u.stare != "gata" and not (u.stare == "esec" and u.rezerva and not u.ramase)), None)
		if wait is not None and wait.s - at < .6:
			stood += n - t
		else:
			at += n - t
		t = n
		v.pas(at, True)
		for u in v.unitati:
			if u.spusa and u.motor:
				who[u.s] = u.motor
	v.opreste()
	result = [who.get(float(s), who.get(s)) for s in range(6, int(at) - 1, 2)]
	ok = wanted(result) and len(result) > 1
	bad += not ok
	print("ok    " if ok else "NOT OK", name, "| read by", result, "| the film stood %.1f s |" % stood, "late", [m[0] for m in v.masurari if abs(m[0]) > .3])


one = lambda r: len(set(r)) == 1 and r[0] is not None
film("all answers come", lambda m, t, n: False, lambda r: one(r) and r[0] == "edge")
film("the first voice never answers: the second reads all", lambda m, t, n: m == "edge", lambda r: one(r) and r[0] == "second")
film("the first voice misses a line twice: it is asked again", lambda m, t, n: m == "edge" and t == "Line 10." and n < 3, lambda r: one(r) and r[0] == "edge")
film("the first voice falls silent in the middle: one change, to the end", lambda m, t, n: m == "edge" and int(t[5:-1]) >= 10, lambda r: r[0] in ("edge", "second") and sum(a != b for a, b in zip(r, r[1:])) <= 1 and None not in r)
import random  # noqa: E402
for seed in (1, 2, 3):
	random.seed(seed)
	film("two of three requests fail (%d): every line is read" % seed, lambda m, t, n: m == "edge" and random.random() < .66, lambda r: None not in r and sum(a != b for a, b in zip(r, r[1:])) <= 1)
film("nobody answers: the film goes on without a voice", lambda m, t, n: True, lambda r: not any(r))
v = V.Voce(types.SimpleNamespace(replici=[[s, s + 3.0, "", "Line %d." % s, 1] for s in (6, 10, 14)], revizie=1, lacat=threading.Lock()),
	{"motor": "edge", "voce": "Ana", "viteza": 100, "volum_voce": 100, "ton": "normal", "regiune": ""}, lambda pcm, text: True, lambda: None, lambda: False, lambda: .1, Services(lambda m, t, n: True))
v.pas(1.0, False)
v.pas(10.5, False)
left = [u.s for u in v.unitati if not u.spusa]
v.opreste()
bad += left != [14]
print("ok    " if left == [14] else "NOT OK", "a jump into a line that has begun: it is not said late", left)
v = V.Voce(types.SimpleNamespace(replici=[[s, s + 1.0, "", "Line %d." % s, 1] for s in (6, 10)], revizie=1, lacat=threading.Lock()),
	{"motor": "edge", "voce": "Ana", "viteza": 100, "volum_voce": 100, "ton": "normal", "regiune": ""}, lambda pcm, text: True, lambda: None, lambda: False, lambda: .1, Services(lambda m, t, n: True))
v._reface()
a, b = v.unitati
a.stare, b.stare, a.rezerva, b.rezerva = "gata", "esec", True, True
v._cereRezervele([a, b], ["edge"])
v.opreste()
bad += b.rezerva
print("NOT OK" if b.rezerva else "ok    ", "the line after one that came meanwhile has its own turn")
for text, said in (("- How are you? - [LAUGHS] Fine, fine.", "- How are you? - Fine, fine."), ("[door closes]", ""), ("He said (softly) yes.", "He said (softly) yes.")):
	is_ = V.rostire(text)
	bad += is_ != said
	print("ok    " if is_ == said else "NOT OK", repr(text), "->", repr(is_))
print("not ok:", bad)
sys.exit(bool(bad))
