# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""AVA2112A: the lines of a film known before they are heard (Eduard 21.12.2026: subtitles and dubbing "as well synchronised and as
cheap as possible"). Nothing here touches enigma2, the network or a service, so all of it is tested on the PC.

A line is [start, end, original, translation, read]: seconds of the film, texts, read = 0 when the voice must not read it (it is
already spoken in the language of the user).

Depozit keeps the lines of one film together with the parts of the film they cover. It answers by position, so a jump, a pause or a
second watching need nothing new, and it is kept on a disk (never in the flash of the receiver)."""
import bisect
import gzip
import hashlib
import json
import os
import re
import threading
import time

LITERE_MAX = 84			# letters of one line
LITERE_BUN = 52			# a line this long is ended at the next good place
PAUZA_S = 0.55			# a pause this long between two words ends a line
LITERE_S = 15.0			# letters read in a second
MINIM_S = 1.2			# a line stays at least this long, when the next one lets it
INTRE_S = 0.08			# two lines are never glued together on the screen
RAMANE_S = 1.2			# after its last word a line stays this much longer, when nothing comes

_CAPAT = re.compile(r"[.?!\u2026\u3002\uff1f\uff01][\"'\u201d\u2019\u00bb)\]]*$")
_VIRGULA = re.compile(r"[,;:\u2014\u2013][\"'\u201d\u2019\u00bb)\]]*$")
# a line does not end after these words and gladly begins with those (English, the usual language of automatic captions)
_NU_LA_CAPAT = frozenset("a an the of to in on at by for from with into and or but if is are was were be been has have had will would "
	"can could should my your his her its our their this that these those very not no as than i you he she we they it who which".split())
_LA_INCEPUT = frozenset("and but or because so which who that if when while where although though as than then".split())


def _jurnal(text):
	print("[HdsRepliciAvans] %s" % text)


def dinCuvinte(cuvinte, maxim=LITERE_MAX, bun=LITERE_BUN, pauza=PAUZA_S):
	"""[(word, start, end)] -> [(start, end, text)]: lines cut at the ends of sentences, at pauses, and at the best place when a
	sentence is long. The times are those of the words."""
	rez, rand = [], []

	def pune(n):
		bucata = rand[:n]
		del rand[:n]
		if bucata:
			rez.append((bucata[0][1], bucata[-1][2], " ".join(c[0] for c in bucata)))

	def nota(i):
		"""how good it is to end a line after rand[i] (more is better)"""
		c, urm = rand[i], rand[i + 1]
		litere = len(" ".join(x[0] for x in rand[:i + 1]))
		n = min(1.5, max(0.0, urm[1] - c[2])) * 4.0 - abs(litere - bun) / 18.0
		n += 6.0 if _CAPAT.search(c[0]) else 2.5 if _VIRGULA.search(c[0]) else 0.0
		n += 1.2 if urm[0].lower().strip("\"'") in _LA_INCEPUT else 0.0
		return n - (2.5 if c[0].lower().strip("\"'") in _NU_LA_CAPAT else 0.0)

	for cuvant in cuvinte:
		if rand:
			if cuvant[1] - rand[-1][2] >= pauza or _CAPAT.search(rand[-1][0]):
				pune(len(rand))
		rand.append(cuvant)
		while len(" ".join(c[0] for c in rand)) > maxim and len(rand) > 1:
			pune(max(range(len(rand) - 1), key=nota) + 1)
	pune(len(rand))
	return rez


def dinJson3(octeti):
	"""YouTube captions as json3, with the time of every word -> [(word, start, end)] in seconds"""
	rez = []
	for ev in json.loads(octeti.decode("utf-8", "replace")).get("events") or []:
		t = ev.get("tStartMs") or 0
		sfarsit = t + (ev.get("dDurationMs") or 0)
		for s in ev.get("segs") or []:
			c = (s.get("utf8") or "").strip()
			if c and not (c[0] == "[" and c[-1] == "]"):
				rez.append([c, (t + (s.get("tOffsetMs") or 0)) / 1000.0, sfarsit / 1000.0])
	rez.sort(key=lambda x: x[1])
	for a, b in zip(rez, rez[1:]):
		# the end is not told: a word lasts until the next one, at most as long as it takes to say it
		a[2] = min(a[2], b[1], a[1] + 0.25 + 0.07 * len(a[0]))
	return [tuple(x) for x in rez]


def aseaza(linii, durata, porniri=(), toleranta=0.45):
	"""the lines of one window as a service gave them, [(s, e, original, translation)] from the start of the window -> the same,
	in order, inside the window, each start moved on the nearest beginning of speech (`porniri`, seconds) when there is one
	near. None when the times make no sense."""
	rez, ultim = [], 0.0
	for s, e, o, t in linii:
		try:
			s, e = float(s), float(e)
		except (TypeError, ValueError):
			return None
		o, t = " ".join(str(o or "").split()), " ".join(str(t or "").split())
		if not o and not t:
			continue
		if s < -1 or s > durata + 1.5 or e > durata + 6:
			return None
		s = min(max(0.0, s), max(0.0, durata - 0.1))
		if porniri:
			i = bisect.bisect_left(porniri, s)
			aproape = min(porniri[max(0, i - 1):i + 1], key=lambda x: abs(x - s))
			if abs(aproape - s) <= toleranta and aproape >= ultim - 0.05:
				s = aproape
		if rez and s < rez[-1][0] + 0.2:
			# out of order by more than a slip: the clock of the answer cannot be trusted
			if s < rez[-1][0] - 2.0:
				return None
			s = rez[-1][0] + 0.2
		rez.append([s, max(s + 0.3, min(e, durata)), o, t])
		ultim = s
	for a, b in zip(rez, rez[1:]):
		a[1] = min(a[1], max(a[0] + 0.3, b[0]))
	return rez


def imparteText(text, inceput, sfarsit, maxim=LITERE_MAX):
	"""a text without times, spoken between the two moments -> [(start, end, part)], the time shared by letters"""
	cuvinte = text.split()
	if not cuvinte:
		return []
	total = float(sum(len(c) + 1 for c in cuvinte))
	t, cu_timp = inceput, []
	for c in cuvinte:
		d = (sfarsit - inceput) * (len(c) + 1) / total
		cu_timp.append((c, t, t + d))
		t += d
	return dinCuvinte(cu_timp, maxim)


class Depozit(object):
	"""the lines of one film, for one sound track and one language"""
	VERSIUNE = 1

	def __init__(self, cheie, cale=None):
		self.cheie = cheie
		self.cale = cale		# file, or None: only in memory
		self.lacat = threading.Lock()
		self.ferestre = []		# [[from, to]] in order, joined
		self.replici = []		# in order of the start
		self.starturi = []
		self.revizie = 0
		self.nesalvat = False
		self.cereri = 0			# requests sent for what is here
		self.sunet_s = 0.0		# seconds of sound sent
		self.citeste()

	# ------------------------------------------------------------------ file
	def citeste(self):
		if not self.cale:
			return
		try:
			with gzip.open(self.cale, "rb") as f:
				d = json.loads(f.read(4 * 1024 * 1024).decode("utf-8"))
			if d.get("v") != self.VERSIUNE or d.get("cheie") != self.cheie:
				return
			self.replici = [list(x) for x in d["replici"] if len(x) == 5]
			self.ferestre = [list(x) for x in d["ferestre"] if len(x) == 2]
			self.cereri, self.sunet_s = int(d.get("cereri") or 0), float(d.get("sunet_s") or 0)
			self.starturi = [r[0] for r in self.replici]
		except (OSError, EOFError, ValueError, KeyError, TypeError, AttributeError):
			self.replici, self.ferestre, self.starturi = [], [], []
			return
		try:
			os.utime(self.cale, None)		# used now: the oldest used leave first
		except OSError:
			pass

	def salveaza(self):
		"""on a worker thread, never on the main loop"""
		if not self.cale or not self.nesalvat:
			return
		with self.lacat:
			d = {"v": self.VERSIUNE, "cheie": self.cheie, "ferestre": [[round(a, 2), round(b, 2)] for a, b in self.ferestre],
				"replici": [[round(r[0], 2), round(r[1], 2)] + r[2:] for r in self.replici], "cereri": self.cereri,
				"sunet_s": round(self.sunet_s)}
			self.nesalvat = False
		try:
			os.makedirs(os.path.dirname(self.cale), exist_ok=True)
			with open(self.cale + ".tmp", "wb") as f:
				f.write(gzip.compress(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6))
			os.replace(self.cale + ".tmp", self.cale)
		except OSError as e:
			_jurnal("not kept: %s" % type(e).__name__)

	# ------------------------------------------------------------------ in
	def adauga(self, de_la, pana, replici):
		"""the lines found between the two moments (they replace what was there)"""
		replici = sorted((list(r) for r in replici), key=lambda r: r[0])
		with self.lacat:
			self.replici = sorted([r for r in self.replici if not de_la <= r[0] < pana] + replici, key=lambda r: r[0])
			self.starturi = [r[0] for r in self.replici]
			toate = sorted(self.ferestre + [[de_la, pana]])
			self.ferestre = [toate[0]]
			for a, b in toate[1:]:
				if a <= self.ferestre[-1][1] + 0.05:
					self.ferestre[-1][1] = max(self.ferestre[-1][1], b)
				else:
					self.ferestre.append([a, b])
			self.revizie += 1
			self.nesalvat = True

	# ------------------------------------------------------------------ out
	def acoperit(self, t):
		"""up to what moment everything is known, starting from t (t itself when nothing is)"""
		with self.lacat:
			for a, b in self.ferestre:
				if a - 0.05 <= t < b:
					return b
		return t

	def urmatorul(self, t):
		"""where the next known part begins after t, or None"""
		with self.lacat:
			return next((a for a, b in self.ferestre if a > t + 0.05), None)

	def laPozitia(self, t):
		"""the index of the last line that began at or before t, -1 before the first"""
		return bisect.bisect_right(self.starturi, t) - 1

	def sfarsitAfisare(self, i):
		"""until when line i stays on the screen: long enough to be read, never over the next one"""
		r = self.replici[i]
		text = r[3] or r[2]
		pana = max(r[1] + RAMANE_S, r[0] + max(MINIM_S, len(text) / LITERE_S))
		if i + 1 < len(self.replici):
			pana = min(pana, max(r[0] + 0.3, self.replici[i + 1][0] - INTRE_S))
		return pana

	def inainte(self, t, cate=3, orizont=15.0):
		"""the lines that begin after t, at most `cate` of them and not further than `orizont`"""
		i = bisect.bisect_right(self.starturi, t)
		return [r for r in self.replici[i:i + cate] if r[0] - t <= orizont]


# ---------------------------------------------------------------------- where the lines are kept

DOSAR = "hds-replici"
MIN_LIBER = 200 * 1024 * 1024
MIN_DISC = 1024 * 1024 * 1024		# the small boot partition of a stick is no place for files
MAX_FISIERE = 200
MAX_FISIERE_RAM = 6
RAM = "/tmp/hds-replici"
_SISTEME = ("ext2", "ext3", "ext4", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "xfs", "btrfs", "f2fs", "tntfs", "texfat")


def locPastrare(mounturi="/proc/mounts"):
	"""a disk or a stick of the receiver with room, or the memory. Only on a worker thread: a disk may have to wake up."""
	bune = []
	try:
		with open(mounturi) as f:
			for l in f:
				p = l.split()
				if len(p) < 4 or not p[1].startswith("/media/") or p[2] not in _SISTEME or not p[3].startswith("rw"):
					continue
				loc = p[1].replace("\\040", " ")
				try:
					s = os.statvfs(loc)
				except OSError:
					continue
				if s.f_blocks * s.f_frsize >= MIN_DISC and s.f_bavail * s.f_frsize >= MIN_LIBER:
					bune.append((loc != "/media/hdd", loc))
	except OSError:
		pass
	return os.path.join(min(bune)[1], DOSAR) if bune else RAM


def deschide(cheie, dosar=None):
	"""the store of a film: from the disk when it was watched before; the oldest files leave by themselves"""
	dosar = dosar or locPastrare()
	nume = hashlib.sha1(cheie.encode("utf-8", "replace")).hexdigest()[:20] + ".json.gz"
	try:
		toate = [os.path.join(dosar, n) for n in os.listdir(dosar) if n.endswith(".json.gz")]
		maxim = MAX_FISIERE_RAM if dosar == RAM else MAX_FISIERE
		if len(toate) > maxim:
			toate.sort(key=os.path.getmtime)
			for c in toate[:len(toate) - maxim]:
				if os.path.basename(c) != nume:
					os.remove(c)
	except OSError:
		pass
	return Depozit(cheie, os.path.join(dosar, nume))
