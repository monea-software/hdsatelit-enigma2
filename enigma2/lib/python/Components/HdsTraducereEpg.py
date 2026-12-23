# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTraducereEpg - automatic EPG translation: titles and descriptions of programs currently ON SCREEN, via
# the subtitle translation service (Components/HdsTraducereSubtitrari.py: same service chain, same keys), when the
# "Translate EPG" setting (config.hds_traducere.epg) is enabled. It is disabled by default: it consumes quota.
#
# BOTTOM BAR ("Translate bottom bar", config.hds_traducere.bar, Yes by default): only the titles of the current and next
# program on the bottom bar (EventInfo sources in Screens/SessionGlobals.py: session.Event_Now / Event_Next), via the
# same path (same memory, queue, thread, and counter), while translation is enabled (config.hds_traducere.enabled).
# Whoever requests such a title sets bar=True (Converter/EventName.py); descriptions, guides, and lists do not. Gate
# (poartaDeschisa): "Translate EPG" enabled = any text; otherwise only bar titles, with bar and translation enabled. The second
# bar header uses the same sources, so it shows the same title from memory. With only the bar enabled, program details remain
# in the original (INFO from bar = original), with a line stating the title on the bar is translated (titluBara,
# without a new request).
#
# WHO REQUESTS (only what is drawn, when it is drawn):
#   Components/Converter/EventName.py bottom bar (current, next), second bar header, panels with the selected
#                                              program from the guide and channel list
#   Components/Converter/HdsCommon.py, HdsInfo guide page of the second bar (visible rows, selected program)
#   Components/EpgList.py visible guide rows (the list builds only them) Screens/EventView.py,
#   Screens/SecondInfoBar.py program details (title, short and long description) HdsWebControl/ghid_web.py
#   /guide page; canale_web.py only from memory (no new requests) Each text() call returns the translation
# from memory or the original instantly (drawing never waits); missing text goes to translation, and when it
# arrives, the requester is called (hdsTraducereEpg method) and it is redrawn: the original text is replaced
# with the translation, without a blank screen.
#
# WHAT IS NOT TRANSLATED: text already in the target language (limbaProbabila: characteristic words and letters; program language
# is not passed by the kernel to Python, eServiceEvent chooses the menu language text itself when the channel sends it), text
# without letters (times, numbers), text that the service returns unchanged (remembered as "same", no longer requested).
#
# MEMORY: translation of each piece of text (title; descriptions split into paragraphs and sentences, at most MAX_BUCATA
# characters), by service, target language, and text fingerprint (sha1): a repeated program or the same title on another
# channel is not requested a second time. In RAM (MEMORIE_INTRARI); ON DISK only on a mounted external medium (stick, card,
# disk: block device after /proc/mounts, not a partition of internal memory and not a network
# mount), in <medium>/hdsatelit/traducere-epg.json, limited (DISC_INTRARI) and written rarely (at most once per SCRIERE_S,
# only if something changed, on a thread): the receiver's internal memory is never written to. The stick with the image to
# be written or its backups (amiko/, backup-*, image files) is skipped (esteStickDeImagine). Without a suitable medium: RAM only.
# During a power outage, what hasn't been written is lost (at most SCRIERE_S). THE
# FILE (VERSIUNE_DISC 2) is line-based: one header line {"version": 2}, then one entry per line [service,
# target, fingerprint, translation], from oldest to newest. Such analysis is not a single json.loads call on the
# whole file (C code that holds the GIL for the duration, thus the enigma2 thread too), but a short call per line, and the GIL
# passes between them. A file from the old version (a single JSON) is ignored: it is just a memory, it is rebuilt. On the
# enigma2 thread, only the copy of entries is done (Memory.intrariDeScris, in C); JSON lines and the DISC_OCTETI
# limit are done on the write thread (octetiDin). The file is read and analyzed on one thread; entries are added to
# memory on the enigma2 thread, DISC_FELIE at a time per wake-up, as entries older than those in RAM (they do not
# replace them). While reading, missing texts do not go to translation (they might be in the file): the original is drawn,
# and the converters that drew them are called again at the end of reading; after DISC_CITIRE_MAX_S (a stick that no
# longer responds) requests go out anyway, and entries arriving later still enter as older. A failed write (stick
# removed) causes the medium to be searched again after CAUTA_MEDIU_S, and the memory to be written there.
#
# REQUESTS: a single thread, one request at a time; texts wait INTARZIERE_MS after the last request (fast zap, scrolling),
# then the newest ones go first, at most MAX_ELEMENTE_CERERE pieces and MAX_SEMNE_CERERE characters per request (below all
# service limits; for language models the response fits in maxOutputTokens). A text requested by a converter and replaced
# on screen before it leaves (another channel, another program) does not leave. The queue is limited (MAX_COADA).
# Subtitles have priority: as long as the subtitle translator has pending requests, the guide sends nothing to a home
# server; a service waiting after a subtitle error is skipped here too. On an error, the service waits
# (HdsTraducereSubtitrari.durataBlocarii, with key refusals counted in a row: a single refusal does not stop it) and the request
# moves to the next in the chain; no message on the TV (the guide remains in the original), the error appears in the counter.
# At startup, the first request waits for the network and clock (HdsTraducereSubtitrari.asteaptaPornirea).
#
# THREADS: HTTP request on its thread; the result wakes the enigma2 thread via T.Wakeup (pipe + eSocketNotifier); memory,
# counter, and calling those waiting only on the enigma2 thread.
#
# ORIGINAL: arataOriginal(True) (INFO a second time in program details) causes all texts to be drawn in the
# original; details set it back upon closing.
#
# CHANGED SETTINGS (setariSchimbate): the chain is recalculated; when a switch is changed (translation, "Translate EPG",
# "Translate bottom bar"), those who drew translated texts are redrawn (off = original on the spot). Other settings
# (service browsed with left/right in the settings screen) do not redraw anything, so that requests are not sent to a
# service just reviewed. The actual
# change of the target language also redraws descriptions already displayed; pieces not sent in the old language are
# withdrawn. A result already sent remains in its language memory and does not replace the active language text.
#
# API: active(bar=False), text(type, original, who=None, bar=False), translate(type, original, who=None, bar=False) ->
#   (text, state), dinMemorie(type, original), titluBara(original), poartaDeschisa(bar), arataOriginal(yes),
#   esteOriginal(), setariSchimbate(element=None), instance().state()
#
# OTHER TEXTS: TraducatorEpg is also used for teletext and HbbTV pages (Components/HdsTraducereTexte.py, a derived
# class): the type of texts for language models (TYPE), the memory file on the external medium (NUME_FISIER), the
# name in the log (LABEL), the gate (_gateOpen) and the switches (_isSwitch) are those of each instance.

from __future__ import absolute_import

import hashlib
import io
import json
import os
import re
import threading
import time
import weakref
from collections import OrderedDict, deque

from Components import HdsTraducereSubtitrari as T

# ------------------------------------------------------------------ reglaje

FELURI = ("titlu", "scurta", "lunga")
MAX_BUCATA = 900              # characters per sent chunk (a long description is split into paragraphs and sentences)
MAX_ELEMENTE_CERERE = 24
MAX_SEMNE_CERERE = 3000       # below any service limit; for Gemini, the response fits in maxOutputTokens (2048)
MAX_TEXT = 4000               # text longer than this is truncated (EIT descriptions are usually under 2400)
INTARZIERE_MS = 600
MAX_COADA = 80
TERMEN_S = 10.0
MEMORIE_INTRARI = 4000
MEMORIE_SEMNE = 800000
DISC_INTRARI = 3000
DISC_OCTETI = 1500000
SCRIERE_S = 600
CAUTA_MEDIU_S = 600           # no external medium at first search: search again after this (stick inserted later)
DISC_FELIE = 300              # entries read from disk added to memory at an enigma2 thread wake-up
DISC_CITIRE_MAX_S = 10.0      # how long requests wait for file reading; after, they leave without it (non-responsive stick)
VERSIUNE_DISC = 2             # line-based file (1 = single JSON, from 0.1.9: ignored)
NUME_DOSAR = "hdsatelit"
NUME_FISIER = "traducere-epg.json"
ULTIMELE = 10
LANT_S = 2.0                  # settings and keys re-read at most once every this (text() is called at every draw)
MAX_CINE = 400                # those remembered (what each converter requested); beyond this, missing ones are forgotten
_ACELASI = u""                 # in memory: service returned text unchanged (or it is already in target language)

STARE_TRADUS, STARE_LUCRU, STARE_ORIGINAL, STARE_OPRIT, STARE_DEJA = "tradus", "lucru", "original", "oprit", "deja"


def _jurnal(text):
	print("[HdsTraducereEpg] %s" % text)


def _setare(s, nume, implicit):
	"""value of a setting that may be missing (ConfigSubsection raises KeyError, not AttributeError)"""
	try:
		return getattr(s, nume).value
	except (KeyError, AttributeError):
		return implicit


def poartaDeschisa(bara=False, s=None):
	"""can be translated: "Translate EPG" enabled (any text), or bara=True (bottom bar title) with "Translate bottom bar"
	and translation enabled"""
	try:
		s = s or T.initConfig()
		if s.epg.value:
			return True
		return bool(bara and s.pornit.value and _setare(s, "bara", False))
	except Exception:
		return False


def esteComutator(element, s=None):
	"""setting element is a guide translation switch (enabled, "Translate EPG", "Translate bottom bar")"""
	if element is None:
		return False
	try:
		s = s or T.initConfig()
	except Exception:
		return False
	for nume in ("pornit", "epg", "bara"):
		try:
			if getattr(s, nume) is element:
				return True
		except (KeyError, AttributeError):
			pass
	return False


# ------------------------------------------------------------------ text

_FRAZA = re.compile(u"(?<=[.!?…])\\s+")
_LITERA = re.compile(u"[^\\W\\d_]", re.U)


def normalizeaza(text):
	"""text paragraphs, each with spaces tightened; at most one empty line between them (short and long description
	remain separated), none at ends; truncated to MAX_TEXT"""
	if not text:
		return u""
	if not isinstance(text, type(u"")):
		try:
			text = text.decode("utf-8", "replace")
		except Exception:
			text = u"%s" % text
	rez = []
	for p in text[:MAX_TEXT].replace(u"\r\n", u"\n").replace(u"\r", u"\n").split(u"\n"):
		p = u" ".join(p.split())
		if p or (rez and rez[-1]):
			rez.append(p)
	while rez and not rez[-1]:
		rez.pop()
	return u"\n".join(rez)


def bucati(text):
	"""normalized text -> [(chunk, despartitor_dupa)], each chunk on a single line, at most MAX_BUCATA characters (long
	paragraph split into sentences, sentence too long into words); glued back they give the text"""
	rez = []
	paragrafe = text.split(u"\n")
	for i, p in enumerate(paragrafe):
		dupa_par = u"\n" if i < len(paragrafe) - 1 else u""
		if not p:
			if rez:
				rez[-1][1] += u"\n"		# empty line between paragraphs remains after the preceding chunk
			continue
		if len(p) <= MAX_BUCATA:
			rez.append([p, dupa_par])
			continue
		fraze = []
		for f in _FRAZA.split(p):
			while len(f) > MAX_BUCATA:
				taiat = f.rfind(u" ", 0, MAX_BUCATA)
				taiat = taiat if taiat > MAX_BUCATA // 2 else MAX_BUCATA
				fraze.append(f[:taiat].strip())
				f = f[taiat:].strip()
			if f:
				fraze.append(f)
		# short sentences joined up to MAX_BUCATA (fewer elements in request)
		grup = []
		for f in fraze:
			if grup and len(u" ".join(grup)) + 1 + len(f) > MAX_BUCATA:
				rez.append([u" ".join(grup), u" "])
				grup = []
			grup.append(f)
		if grup:
			rez.append([u" ".join(grup), dupa_par])
	return [tuple(x) for x in rez if x[0]]


def amprenta(text):
	return hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]


def areLitere(text):
	return len(_LITERA.findall(text or u"")) >= 2


# ------------------------------------------------------------------ text language (without network)

_CUVINTE = {
	"ro": u"si și in în de la cu pe din pentru este sunt un o care nu ce mai sau iar dar despre dupa după cum fost "
		u"acest aceasta această lui ei lor intre între catre către fara fără sa să se va vor au are noua nouă emisiune "
		u"stiri știri film serial",
	"en": u"the and of to in is for on with at by from this that are was his her their an as it be not or about "
		u"after new news film series episode live show",
	"de": u"der die das und ist im in den von zu mit für auf dem ein eine nicht sich des auch als bei aus nach wird "
		u"sie er es neue folge nachrichten",
	"fr": u"le la les et de des du en un une est dans pour sur au aux avec par pas qui que ce il elle ils son sa "
		u"ses nouveau épisode journal",
	"it": u"il lo la gli le e di del della dei delle in un una è per con su che non da al alla nel nella sono "
		u"puntata notizie",
	"es": u"el la los las y de del en un una es por para con que no se su al lo como más sobre episodio noticias",
	"pt": u"o a os as e de do da dos das em um uma é para com que não se por no na ao mais episódio notícias",
	"hu": u"a az és egy hogy nem is van meg de ez el ki be mint már csak volt lesz híradó film rész",
	"cs": u"a v je se na že to s z do o k ve pro jako ale by od po zprávy díl",
	"pl": u"i w na z się nie do to że jest o jak po co od za dla wiadomości odcinek",
	"nl": u"de het een en van in is op te dat met voor niet zijn aan er bij ook als nieuws aflevering",
	"tr": u"ve bir bu da de için ile ne çok olarak gibi daha sonra haber bölüm",
}
_SETURI = dict((l, frozenset(c.split())) for l, c in _CUVINTE.items())
_LITERE_TIPICE = {
	"ro": u"ăâîșțşţ", "de": u"äöüß", "hu": u"őű", "pl": u"łąęśźżń", "cs": u"řůěčšž", "tr": u"ğış", "es": u"ñ¿¡",
	"pt": u"ãõç", "fr": u"àèùêëœç",
}
_SCRIERI = (("ru", u"Ѐ", u"ӿ"), ("el", u"Ͱ", u"Ͽ"), ("ar", u"؀", u"ۿ"),
	("he", u"֐", u"׿"), ("th", u"฀", u"๿"), ("ko", u"가", u"힯"),
	("ja", u"぀", u"ヿ"), ("zh", u"一", u"鿿"))
_CUVANT = re.compile(u"[^\\W\\d_]+", re.U)


def limbaProbabila(text):
	"""text language code when clearly visible (frequent words, typical letters, script), otherwise "" """
	if not text:
		return ""
	litere = _LITERA.findall(text)
	if not litere:
		return ""
	for cod, a, b in _SCRIERI:
		n = sum(1 for c in litere if a <= c <= b)
		if n * 2 > len(litere):
			return cod
	mic = text.lower()
	cuvinte = _CUVANT.findall(mic)
	scor = {}
	for l, st in _SETURI.items():
		scor[l] = sum(1 for c in cuvinte if c in st) * 2.0
	for l, lit in _LITERE_TIPICE.items():
		n = sum(1 for c in mic if c in lit)
		if n:
			scor[l] = scor.get(l, 0) + min(n, 4) * 1.5
	ordine = sorted(scor.items(), key=lambda x: -x[1])
	if not ordine or ordine[0][1] < 3:
		return ""
	if len(ordine) > 1 and ordine[1][1] * 1.6 > ordine[0][1]:
		return ""
	return ordine[0][0]


# ------------------------------------------------------------------ memory (RAM + disk)

def mediiExterne():
	"""mount points of external media: sticks and cards, then disks, via /proc/mounts
	(Components/HdsImportSurse.medii). Only block devices with a known file system: internal memory partitions
	(same disk as root, even when mounted at /media/hdd), network mounts (nfs, cifs), and "bind" mounts of an
	internal folder are not external media and are not touched (not even os.stat)."""
	try:
		from Components import HdsImportSurse
		# AS366: also the stick or disk from which the image boots (without it, booted from stick, everything would remain in RAM)
		return [m["punct"] for m in HdsImportSurse.medii(discul_pornirii=True) if m.get("fel") in ("stick", "disc")]
	except Exception as e:
		_jurnal("mediile externe nu s-au putut citi: %s" % e.__class__.__name__)
		return []


# a medium with an image to be flashed or its backups (flash stick): nothing is written to it, so a power outage
# during a write does not leave the FAT32 volume unmounted cleanly next to the image and backup the receiver depends on
DOSARE_IMAGINE = ("amiko",)
PREFIX_REZERVA = "rezerva-"
FISIERE_IMAGINE = ("rootfs.tar.bz2", "kernel.bin", "imageversion", "rootfs.ubi", "rootfs.tar.xz")
MAX_DOSARE_CITITE = 40            # how many folders are read per level when searching for image files
_SARITE_SPUSE = set()             # skipped media, reported once in the log (search repeats at CAUTA_MEDIU_S)


def _intrari(cale):
	"""(name, e_dosar) from path, without followed symbolic links; [] on error"""
	try:
		with os.scandir(cale) as it:
			return [(e.name, e.is_dir(follow_symlinks=False)) for e in it]
	except (OSError, AttributeError):
		try:
			return [(n, os.path.isdir(os.path.join(cale, n)) and not os.path.islink(os.path.join(cale, n)))
				for n in os.listdir(cale)]
		except OSError:
			return []


def esteStickDeImagine(punct):
	"""True when the medium holds an image to be flashed to the receiver or its backups: amiko/ folder
	(Maintenance Mode), a backup-* entry in root, or image files (rootfs, kernel, imageversion) in root or
	at most two folders down (e.g., <brand>/<model>/rootfs.tar.bz2)"""
	nivel = _intrari(punct)
	for nume, dosar in nivel:
		mic = nume.lower()
		if (dosar and mic in DOSARE_IMAGINE) or mic.startswith(PREFIX_REZERVA) or (not dosar and mic in FISIERE_IMAGINE):
			return True
	dosare = sorted(n for n, d in nivel if d and not n.startswith("."))[:MAX_DOSARE_CITITE]
	for d1 in dosare:
		sub = _intrari(os.path.join(punct, d1))
		if any(not d and n.lower() in FISIERE_IMAGINE for n, d in sub):
			return True
		for d2 in sorted(n for n, d in sub if d and not n.startswith("."))[:MAX_DOSARE_CITITE]:
			if any(not d and n.lower() in FISIERE_IMAGINE for n, d in _intrari(os.path.join(punct, d1, d2))):
				return True
	return False


def caleDisc(medii=None, nume=NUME_FISIER):
	"""file `nume` of memory on the first external medium that can be written to and is not an image stick
	(esteStickDeImagine), or None (RAM only)"""
	for punct in (mediiExterne() if medii is None else medii):
		if esteStickDeImagine(punct):
			if punct not in _SARITE_SPUSE:
				_SARITE_SPUSE.add(punct)
				_jurnal("mediul %s are o imagine sau rezervele ei: memoria traducerilor nu se scrie acolo" % punct)
			continue
		dosar = os.path.join(punct, NUME_DOSAR)
		try:
			if not os.path.isdir(dosar):
				os.makedirs(dosar)
			if os.access(dosar, os.W_OK):
				return os.path.join(dosar, nume)
		except OSError:
			continue
	return None


class Memorie(object):
	"""(service, target, fingerprint) -> translation ("" = same text); oldest used go first"""

	def __init__(self, intrari=MEMORIE_INTRARI, semne=MEMORIE_SEMNE):
		self.intrari, self.semne = intrari, semne
		self._d = OrderedDict()
		self._semne = 0
		self.schimbata = False

	def ia(self, cheie):
		v = self._d.get(cheie)
		if v is not None:
			self._d.move_to_end(cheie)
		return v

	def pune(self, cheie, valoare):
		if cheie in self._d:
			self._semne -= len(self._d.pop(cheie))
		self._d[cheie] = valoare
		self._semne += len(valoare)
		self.schimbata = True
		while self._d and (len(self._d) > self.intrari or self._semne > self.semne):
			k, v = self._d.popitem(last=False)
			self._semne -= len(v)

	def goleste(self):
		self._d.clear()
		self._semne = 0
		self.schimbata = True

	def __len__(self):
		return len(self._d)

	def intrariDeScris(self):
		"""copy of the newest DISC_INTRARI entries, for the writing thread (on enigma2 thread: a copy made in C)"""
		return list(self._d.items())[-DISC_INTRARI:]

	def octetiDisc(self):
		"""file content from disk (octetiDin), as bytes; only intrariDeScris is called on the enigma2 thread"""
		return octetiDin(self.intrariDeScris())

	def incarca(self, date):
		"""read file content (bytes); corrupted entries skipped -> how many read"""
		n = self.adaugaVechi(intrariDisc(date))
		self.schimbata = False
		return n

	def adaugaVechi(self, intrari):
		"""entries read from disk (oldest to newest) placed as older than everything in RAM; a key
		already in RAM keeps its value; "changed" flag is not touched -> how many added"""
		n = 0
		for cheie, valoare in reversed(intrari):
			if cheie in self._d:
				continue
			self._d[cheie] = valoare
			self._d.move_to_end(cheie, last=False)
			self._semne += len(valoare)
			n += 1
		while self._d and (len(self._d) > self.intrari or self._semne > self.semne):
			k, v = self._d.popitem(last=False)
			self._semne -= len(v)
		return n


def octetiDin(intrari):
	"""file content from entries [(key, translation)] (from oldest): header, then one JSON entry per
	line; newest first, up to DISC_OCTETI. On writing thread."""
	antet = json.dumps({"versiune": VERSIUNE_DISC}).encode("ascii") + b"\n"
	randuri = []
	marime = len(antet)
	for k, v in reversed(intrari):
		r = json.dumps([k[0], k[1], k[2], v], ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
		if marime + len(r) > DISC_OCTETI:
			break
		randuri.append(r)
		marime += len(r)
	randuri.reverse()
	return antet + b"".join(randuri)


def intrariDisc(sursa):
	"""file content (bytes, or file opened "rb", read line by line) -> [((service, target, fingerprint),
	translation)], from oldest, at most DISC_INTRARI; corrupted lines skipped, file without current
	version header ignored. Stateless, so can be called on any thread; short json.loads on each line (GIL passes
	between them)."""
	randuri = io.BytesIO(sursa) if isinstance(sursa, bytes) else sursa
	rez = deque(maxlen=DISC_INTRARI)
	text = type(u"")
	antet = True
	try:
		for rand in randuri:
			rand = rand.strip()
			if not rand:
				continue
			if len(rand) > MAX_TEXT * 4 + 200:
				if antet:
					return []
				continue
			try:
				x = json.loads(rand.decode("utf-8"))
			except Exception:
				if antet:
					return []
				continue
			if antet:
				if not isinstance(x, dict) or x.get("versiune") != VERSIUNE_DISC:
					return []
				antet = False
				continue
			try:
				serv, tinta, amp, trad = x
			except (TypeError, ValueError):
				continue
			if isinstance(serv, text) and isinstance(tinta, text) and isinstance(trad, text) and isinstance(amp, text) and (
					len(amp) == 20 and len(trad) <= MAX_TEXT):
				rez.append(((serv, tinta, amp), trad))
	except (IOError, OSError, ValueError):
		pass
	return list(rez)


# ------------------------------------------------------------------ guide translator

class _LotAnulat(Exception):
	"""The prepared request includes text that is no longer wanted."""


class _Bucata(object):
	"""text to translate: memory key (without service), text, who is waiting for it"""

	def __init__(self, tinta, text, acum):
		self.tinta, self.text = tinta, text
		self.amp = amprenta(text)
		self.cheie = (tinta, self.amp)
		self.cerut = acum
		self.cine = set()			# (id, type) of those waiting for it; empty = no one wants it anymore
		self.liber = False			# requested by someone without identity (guide list, web): leaves anyway
		self.bara = set()            # owners requesting it as bar title


class TraducatorEpg(object):
	FEL = "epg"                  # text types for language models (T.instructiuneModel)
	NUME_FISIER = NUME_FISIER    # memory on external medium
	ETICHETA = "ghidului"        # in the log: guide memory, guide thread
	MAX_COADA = MAX_COADA        # texts waiting (an HbbTV page has more than a guide screen)

	def __init__(self, acum=time.monotonic, trimite_=None, cu_trezire=True, medii=None, cu_disc=True):
		self._acum = acum
		self._trimite = trimite_
		self.memorie = Memorie()
		self.lacat = threading.Lock()
		self.coada = OrderedDict()			# key -> _Bucata (newest at the end)
		self.in_zbor = {}					# key -> request, distinct across stop and restart
		self.fir = False
		self.rezultate = deque()
		self.blocat = {}					# service -> pana_la (None = until settings change)
		self.caderi = {}
		self.refuzuri = {}					# service -> consecutive key refusals (T.durataBlocarii)
		self.original = False
		self._asteapta = weakref.WeakValueDictionary()	# id -> object waiting for a translation
		self._ale = {}						# (id, type) -> pieces of the current consumer field
		self._afisori = weakref.WeakValueDictionary()	# who drew a translation (upon original change)
		self._ultima_cerere = 0.0
		self._medii = medii
		self._cu_disc = cu_disc
		self._disc = None					# file path, "" = no external medium
		self._disc_cautat = -CAUTA_MEDIU_S	# when an external medium was last searched
		self._scris_la = acum()
		self._scrie_in_lucru = False
		self._scrie_cazut = False			# thread write failed (stick removed): search for another medium
		self._disc_fir = False				# thread reading the file is working (locked)
		self._disc_cereri = OrderedDict()
		self._disc_ruta_gata = None
		self._disc_gata = None				# entries read by thread, to be taken on enigma2 thread (locked)
		self._disc_rest = []				# entries read, not yet added to memory (enigma2 thread)
		self._disc_citite = 0
		self._disc_incarcare = False		# from start of reading to last added slice
		self._disc_pornit = 0.0				# when reading started (_acum), for DISC_CITIRE_MAX_S
		self._disc_termen_spus = False
		self._ceas_disc = None
		self._deja = set()
		self._lant_memo = (-100.0, None)	# (when, chain): read at most once every LANT_S on enigma2 thread
		self._lant_fir = []					# chain given to thread (calculated on enigma2 thread)
		self._tinta_folosita = None
		self.puneContorulLaZero()
		self.trezire = T.Trezire(self.proceseaza) if cu_trezire else None

	# ------------------------------------------------------------------ counter
	def puneContorulLaZero(self):
		self.contor = {"cereri": 0, "bucati": 0, "semne": 0, "din_memorie": 0, "deja_in_limba": 0, "acelasi": 0,
			"sarite": 0, "erori": dict((f, 0) for f in T.FELURI_EROARE), "ultima_eroare": None, "pe_servicii": {},
			"pe_rezerva": 0, "ms_max": None, "ultimele": deque(maxlen=ULTIMELE), "de_la": time.time()}
		self._ms = deque(maxlen=50)
		self._deja = set()

	# ------------------------------------------------------------------ settings
	def activ(self, bara=False):
		"""bara=True: for a bottom bar title (poartaDeschisa)"""
		return bool(self._lantAcum(bara))

	def _lantAcum(self, bara=False):
		"""service chain with complete fields (main first, if complete), [] when gate is closed
		("Translate EPG" off and, for a bar title, "Translate bottom bar" or translation off) or no service
		is completed; chain held LANT_S (gate read at every call: two settings from memory)"""
		if not self._poartaDeschisa(bara):
			return []
		acum = self._acum()
		cand, lant = self._lant_memo
		if lant is None or not (0 <= acum - cand < LANT_S):
			try:
				lant = self._lant()
			except Exception as e:
				_jurnal("setarile: %s" % e.__class__.__name__)
				lant = []
			self._lant_memo = (acum, lant)
		return lant

	def _poartaDeschisa(self, bara=False):
		"""can translate now (settings); derived classes have their own gate"""
		return poartaDeschisa(bara)

	def _esteComutator(self, element):
		"""setting element starts or stops this translation"""
		return esteComutator(element)

	def setariSchimbate(self, element=None):
		self._lant_memo = (-100.0, None)
		limba_noua = None
		try:
			if element is T.initConfig().limba and self._tinta_folosita is not None:
				tinta = T.limbaTinta()
				if tinta != self._tinta_folosita:
					limba_noua = tinta
		except (KeyError, AttributeError):
			pass
		with self.lacat:
			self.blocat.clear()
			self.caderi.clear()
			self.refuzuri.clear()
			self._retrageOprite()
			for k in list(self._disc_cereri):
				fel, _, bara = k
				if not self._poartaDeschisa(bara and fel == "titlu"):
					del self._disc_cereri[k]
					self.contor["sarite"] += 1
			if limba_noua:
				for k, b in list(self.coada.items()):
					if b.tinta != limba_noua:
						del self.coada[k]
						self.contor["sarite"] += 1
		if self._esteComutator(element) or limba_noua:
			# a switch: what is on screen translated is redrawn (off = original on the spot)
			self._cheama(list(self._afisori.values()))

	def _retrageOprite(self):
		"""Under lock, retire queued and extracted work, including pending replies."""
		if self._poartaDeschisa():
			return
		bara = self._poartaDeschisa(True)
		for cereri in (self.coada, self.in_zbor):
			for k, b in list(cereri.items()):
				if not (bara and b.bara):
					del cereri[k]
					self.contor["sarite"] += 1

	def arataOriginal(self, da):
		da = bool(da)
		if da == self.original:
			return
		self.original = da
		self._cheama(list(self._afisori.values()) + list(self._asteapta.values()))

	# ------------------------------------------------------------------ disk memory
	def _incarcaDisc(self, fundal=False):
		if not self._cu_disc or (self._disc is not None and (self._disc or self._acum() - self._disc_cautat < CAUTA_MEDIU_S)):
			return
		if self._disc_incarcare:
			return
		self._disc_cautat = self._acum()
		if fundal:
			self._pornesteCitirea(None)
			return
		cale = caleDisc(self._medii, self.NUME_FISIER)
		gasit_acum = self._disc is None
		self._disc = cale or ""
		if not cale:
			if gasit_acum:
				_jurnal("fara mediu extern: memoria %s numai in RAM" % self.ETICHETA)
			return
		if os.path.isfile(cale):
			self._pornesteCitirea(cale)
		self._pornesteCeasDisc()

	def _pornesteCitirea(self, cale):
		"""memory file read and parsed on a thread; entries processed (enigma2 thread), in slices"""
		with self.lacat:
			if self._disc_fir:
				return
			self._disc_fir = True
		self._disc_incarcare = True
		self._disc_pornit = self._acum()
		self._disc_termen_spus = False

		def citeste():
			intrari = []
			ruta = cale
			try:
				if ruta is None:
					ruta = caleDisc(self._medii, self.NUME_FISIER) or ""
				if ruta and os.path.isfile(ruta) and os.path.getsize(ruta) <= DISC_OCTETI * 2:
					with io.open(ruta, "rb") as f:
						intrari = intrariDisc(f)
			except Exception as e:
				_jurnal("memoria %s nu s-a citit: %s" % (self.ETICHETA, e.__class__.__name__))
			with self.lacat:
				if cale is None:
					self._disc_ruta_gata = [ruta or ""]
				self._disc_gata = intrari
				self._disc_fir = False
			if self.trezire is not None:
				self.trezire.trezeste()

		try:
			import _thread
			_thread.start_new_thread(citeste, ())
		except Exception as e:
			_jurnal("memoria %s nu se poate citi: %s" % (self.ETICHETA, e.__class__.__name__))
			with self.lacat:
				self._disc_fir = False
			self._disc_incarcare = False
			if cale is None:
				self._disc = ""
			return
		if self.trezire is not None:
			self.trezire.cereCeas(True)

	def _asteaptaDiscul(self):
		"""requests wait for file reading, but at most DISC_CITIRE_MAX_S from its start"""
		if not self._disc_incarcare:
			return False
		if 0 <= self._acum() - self._disc_pornit < DISC_CITIRE_MAX_S:
			return True
		if not self._disc_termen_spus:
			self._disc_termen_spus = True
			_jurnal("memoria %s: citirea de pe mediul extern dureaza; cererile pleaca fara ea" % self.ETICHETA)
		return False

	def _adaugaDinDisc(self):
		"""on enigma2 thread (process): a slice of read entries; after the last, whoever drew texts is called again
		(missing texts might now be in memory, otherwise they go to translation)"""
		with self.lacat:
			gata, self._disc_gata = self._disc_gata, None
			ruta, self._disc_ruta_gata = self._disc_ruta_gata, None
			citeste = self._disc_fir
		if ruta is not None:
			prima = self._disc is None
			self._disc = ruta[0]
			if self._disc:
				self._pornesteCeasDisc()
			elif prima:
				_jurnal("fara mediu extern: memoria %s numai in RAM" % self.ETICHETA)
		if gata is not None:
			self._disc_rest = list(gata) + self._disc_rest
			self._disc_citite += len(gata)
		if self._disc_rest:
			felie = self._disc_rest[-DISC_FELIE:]
			del self._disc_rest[-DISC_FELIE:]
			self.memorie.adaugaVechi(felie)
			if self._disc_rest and self.trezire is not None:
				self.trezire.trezeste()
		if not citeste and not self._disc_rest:
			self._disc_incarcare = False
			_jurnal("memoria %s: %d traduceri citite de pe mediul extern" % (self.ETICHETA, self._disc_citite))
			self._disc_citite = 0
			cereri, self._disc_cereri = self._disc_cereri, OrderedDict()
			for (fel, original, bara), inlocuieste in cereri.items():
				self.traducere(fel, original, inlocuieste=inlocuieste, bara=bara)
			self._cheama(list(self._afisori.values()) + list(self._asteapta.values()))

	def _pornesteCeasDisc(self):
		try:
			from enigma import eTimer
		except Exception:
			return
		if self._ceas_disc is None:
			self._ceas_disc = eTimer()
			self._ceas_disc.callback.append(self.scrieDaca)
		self._ceas_disc.start(60 * 1000, False)

	def scrieDaca(self, acum_=None, sincron=False):
		"""on thread enigma2: memory written to external medium if it changed and SCRIERE_S passed since last
		write; here only copy of entries, bytes (octetiDin) and writing on a thread (.new + os.replace) ->
		True if a write started"""
		cale = self._disc
		acum = self._acum() if acum_ is None else acum_
		if self._scrie_cazut and not self._scrie_in_lucru:
			# medium is gone (stick removed or mounted elsewhere): memory remains to be written, medium is searched again
			# after CAUTA_MEDIU_S (_loadDisk), never on internal memory
			self._scrie_cazut = False
			self.memorie.schimbata = True
			self._disc = ""
			self._disc_cautat = acum
			_jurnal("memoria %s: mediul extern nu mai e, il caut din nou mai tarziu" % self.ETICHETA)
			return False
		if not cale or not self.memorie.schimbata or self._scrie_in_lucru or acum - self._scris_la < SCRIERE_S:
			return False
		intrari = self.memorie.intrariDeScris()
		self.memorie.schimbata = False
		self._scris_la = acum
		self._scrie_in_lucru = True

		def scrie():
			try:
				date = octetiDin(intrari)
				nou = cale + ".nou"
				with io.open(nou, "wb") as f:
					f.write(date)
				os.replace(nou, cale)
			except Exception as e:
				_jurnal("memoria %s nu s-a scris: %s" % (self.ETICHETA, e.__class__.__name__))
				self._scrie_cazut = True
			self._scrie_in_lucru = False

		if sincron:
			scrie()
		else:
			t = threading.Thread(target=scrie, name="HdsTraducereEpgDisc")
			t.daemon = True
			t.start()
		return True

	# ------------------------------------------------------------------ request for a text (thread enigma2)
	def _lant(self):
		"""complete services, in chain order (the main one without a key is skipped, the first complete reserve works)"""
		lant = T.lantul()
		folosite = []
		for c in lant:
			if c["serviciu"] not in [x["serviciu"] for x in folosite] and not T.ceLipseste(c):
				folosite.append(c)
		return folosite

	def _dinMemorie(self, lant, tinta, amp):
		for c in lant:
			v = self.memorie.ia((T.cheieServiciu(c), tinta, amp))
			if v is not None:
				return v
		return None

	def traducere(self, fel, original, cine=None, cere=True, lant=None, inlocuieste=True, bara=False):
		"""-> (text to draw, state): translation from memory (STARE_TRADUS), original as much as it translates
		(STARE_LUCRU), original without translation (STARE_ORIGINAL = original requested or no work available, STARE_OPRIT = function
		stopped, STARE_DEJA = already in target language or returned unchanged). who: object that redraws (method
		hdsTraducereEpg) when translation arrives; replace=True: who shows a single text of each kind at once, so what it
		requested before in that field and hasn't left yet no longer leaves; False for lists with multiple programs.
		request=False: memory only, no new request. bar=True: title comes from bottom bar (poartaDeschisa); taken
		into account only for type "title"."""
		if cine is not None and inlocuieste:
			# Identity is the field, not just the screen. Even an empty, stopped,
			# or memory-found field withdraws the old request for that field.
			chei = [(c["tinta"], amprenta(b)) for c in (lant or self._lantAcum(bara and fel == "titlu"))[:1]
				for b, dupa in bucati(normalizeaza(original))]
			with self.lacat:
				self._inlocuieste((id(cine), fel), chei)
		if not original:
			return original, STARE_OPRIT
		if lant is None:
			lant = self._lantAcum(bara and fel == "titlu")
		if not lant:
			return original, STARE_OPRIT
		self._incarcaDisc(fundal=True)
		text = normalizeaza(original)
		if not text or not areLitere(text):
			return original, STARE_DEJA
		tinta = lant[0]["tinta"]
		self._tinta_folosita = tinta
		if limbaProbabila(text) == tinta:
			if text not in self._deja and len(self._deja) < 5000:
				self._deja.add(text)
				self.contor["deja_in_limba"] += 1
			return original, STARE_DEJA
		parti = bucati(text)
		traduse = []
		lipsa = []
		for b, dupa in parti:
			amp = amprenta(b)
			v = self._dinMemorie(lant, tinta, amp)
			if v is None:
				lipsa.append(b)
			else:
				traduse.append((v or b) + dupa)
		if not lipsa:
			rezultat = u"".join(traduse).strip()
			acelasi = rezultat == text
			if cine is not None:
				self._afisori[id(cine)] = cine
			if self.original:
				return original, STARE_ORIGINAL
			if acelasi:
				return original, STARE_DEJA
			return rezultat, STARE_TRADUS
		if cine is not None:
			self._afisori[id(cine)] = cine
		if self.original:
			return original, STARE_ORIGINAL
		if cere:
			if not self._asteaptaDiscul():
				self._lant_fir = lant
				with self.lacat:
					libere = [c for c in lant if self._liber(c["serviciu"], self._acum())]
				ts = T._INSTANTA[0]
				disponibil = any(ts is None or ts.serviciuLiber(c["serviciu"]) for c in libere)
				if not disponibil:
					return original, STARE_ORIGINAL
				self._cere(lipsa, tinta, cine, inlocuieste, fel, bara and fel == "titlu")
			elif cine is None:
				# Request without display has no callback to return after disk.
				cheie = (fel, original, bara)
				self._disc_cereri[cheie] = inlocuieste
				while len(self._disc_cereri) > self.MAX_COADA:
					self._disc_cereri.popitem(last=False)
		with self.lacat:
			in_lucru = any((tinta, amprenta(b)) in self.coada or (tinta, amprenta(b)) in self.in_zbor for b in lipsa)
		return original, STARE_LUCRU if in_lucru or (cere and self._asteaptaDiscul()) else STARE_ORIGINAL

	def text(self, fel, original, cine=None, inlocuieste=True, bara=False):
		return self.traducere(fel, original, cine, inlocuieste=inlocuieste, bara=bara)[0]

	def dinMemorie(self, fel, original):
		"""translation only from memory (no new request), or the original"""
		return self.traducere(fel, original, None, cere=False)[0]

	def _inlocuieste(self, cid, chei):
		"""Under lock: withdraws only the pieces of the replaced field, keeping other consumers and other fields."""
		for k in self._ale.get(cid, ()):
			if k in chei:
				continue
			b = self.coada.get(k)
			if b is not None:
				b.cine.discard(cid)
				b.bara.discard(cid)
				if not b.cine and not b.liber:
					del self.coada[k]
					self.contor["sarite"] += 1
		self._ale[cid] = tuple(chei)
		if len(self._ale) > MAX_CINE:
			for x in [x for x in self._ale if x[0] not in self._asteapta]:
				self._ale.pop(x, None)

	def _cere(self, texte, tinta, cine, inlocuieste=True, fel=None, bara=False):
		acum = self._acum()
		cid = (id(cine), fel) if cine is not None and inlocuieste else None
		chei = []
		with self.lacat:
			for t in texte:
				b = _Bucata(tinta, t, acum)
				k = b.cheie
				chei.append(k)
				if k in self.in_zbor:
					continue
				vechi = self.coada.pop(k, None)
				if vechi is not None:
					b.cine, b.liber = vechi.cine, vechi.liber
					b.bara = vechi.bara
				if bara:
					b.bara.add(cid)
				elif cid is not None:
					b.bara.discard(cid)
				if cid is None:
					b.liber = True
				else:
					b.cine.add(cid)
				self.coada[k] = b
			if cid is not None:
				self._inlocuieste(cid, chei)
			if cine is not None:
				self._asteapta[id(cine)] = cine
			self._limiteazaCoada()
			self._ultima_cerere = acum
			porneste = not self.fir and bool(self.coada)
			if porneste:
				self.fir = True
		if porneste:
			t = threading.Thread(target=self._lucru, name="HdsTraducereEpg")
			t.daemon = True
			t.start()
		if self.trezire is not None:
			self.trezire.cereCeas(True)

	# ------------------------------------------------------------------ thread
	def _liber(self, serv, acum):
		b = self.blocat.get(serv, 0)
		return b is not None and acum >= b

	def _limiteazaCoada(self):
		while len(self.coada) > self.MAX_COADA:
			self.coada.popitem(last=False)
			self.contor["sarite"] += 1

	def _serviciiLibere(self, lant):
		ts = T._INSTANTA[0]
		for i, cfg in enumerate(lant):
			serv = cfg["serviciu"]
			with self.lacat:
				liber = self._liber(serv, self._acum())
			if liber and (ts is None or ts.serviciuLiber(serv)):
				yield i, cfg

	def _iaLot(self, serviciu=None):
		"""Take the newest texts for one target under the queue lock."""
		limita = 1 if serviciu == "propriu" else MAX_ELEMENTE_CERERE
		lot = []
		semne = 0
		for k in reversed(self.coada):
			b = self.coada[k]
			if lot and (b.tinta != lot[0].tinta or semne + len(b.text) > MAX_SEMNE_CERERE):
				continue
			lot.append(b)
			semne += len(b.text)
			if len(lot) >= limita:
				break
		for b in lot:
			del self.coada[b.cheie]
			self.in_zbor[b.cheie] = b
		return lot

	def _subtitrarileOcupa(self, lant):
		"""subtitles have requests in progress and the first free service is a home server: the guide waits"""
		try:
			ts = T._INSTANTA[0]
			if ts is None or not ts.ocupat():
				return False
			for c in lant:
				if self._liber(c["serviciu"], self._acum()):
					return T.serverDinCasa(c)
		except Exception:
			pass
		return False

	def _lucru(self):
		while True:
			lot = None
			iesire = None
			try:
				with self.lacat:
					if self.coada:
						self._retrageOprite()
					if not self.coada:
						self.fir = False
						return
					ramas = self._ultima_cerere + INTARZIERE_MS / 1000.0 - self._acum()
				if ramas > 0:
					time.sleep(min(ramas, INTARZIERE_MS / 1000.0))
					continue
				lant = self._lantFir()
				if not lant:
					with self.lacat:
						self.contor["sarite"] += len(self.coada)
						self.coada.clear()
						self.fir = False
					return
				if self._subtitrarileOcupa(lant):
					time.sleep(0.3)
					continue
				# once per boot: network and clock, as for subtitles (T.asteaptaPornirea, at most a few seconds)
				T.asteaptaPornirea()
				primul = next((cfg["serviciu"] for _, cfg in self._serviciiLibere(lant)), None)
				with self.lacat:
					lot = self._iaLot(primul)
				if not lot:
					continue
				iesire = self._trimite_lot(lant, lot)
			except Exception as e:
				_jurnal("firul %s: %s" % (self.ETICHETA, e.__class__.__name__))
				if lot is None:
					with self.lacat:
						self.coada.clear()
						self.fir = False
					return
				iesire = (lot, None, None, T.EroareTraducere(T.E_RASPUNS, str(e)[:120]), 0, [])
			with self.lacat:
				self.rezultate.append(iesire)
			if self.trezire is not None:
				self.trezire.trezeste()

	def _lantFir(self):
		"""service chain, calculated on the enigma2 thread at the last request"""
		return list(self._lant_fir)

	def _trimite_lot(self, lant, lot):
		"""on thread: batch to the first free service in the chain (and free for subtitles); on error the service waits and
		the next one is tried -> (batch, cfg, translations, error, ms, errors)"""
		def trimite(*args):
			# A provider can issue multiple HTTP requests for one batch.
			with self.lacat:
				self._retrageOprite()
				if any(self.in_zbor.get(b.cheie) is not b for b in lot):
					raise _LotAnulat()
			return (self._trimite or T.trimite)(*args)

		tinta = lot[0].tinta
		eroare = None
		erori = []
		for i, cfg in self._serviciiLibere(lant):
			serv = cfg["serviciu"]
			with self.lacat:
				self._retrageOprite()
				lot = [b for b in lot if self.in_zbor.get(b.cheie) is b]
			if not lot:
				break
			# A batch provider may have failed after the queue was drained.
			# Keep each custom response independent, including on failover.
			if serv == "propriu" and len(lot) > 1:
				with self.lacat:
					for b in lot[1:]:
						self.in_zbor.pop(b.cheie, None)
						self.coada[b.cheie] = b
						self.coada.move_to_end(b.cheie, last=False)
					del lot[1:]
					# New requests may have arrived while the first service was busy.
					self.coada = OrderedDict(sorted(self.coada.items(), key=lambda item: item[1].cerut))
					self._limiteazaCoada()
			texte = [b.text for b in lot]
			inceput = self._acum()
			try:
				rez = T.traduceAcum(cfg, [b.text for b in lot], "", tinta, (), TERMEN_S, trimite, fel=self.FEL)
				if not isinstance(rez, (list, tuple)) or len(rez) != len(lot) or any(
						not isinstance(tr, (type(u""), type(""))) or not tr.strip() for tr in rez):
					raise T.EroareTraducere(T.E_RASPUNS, u"")
			except _LotAnulat:
				continue
			except T.EroareTraducere as e:
				eroare = e
			except Exception as e:
				eroare = T.EroareTraducere(T.E_RASPUNS, str(e)[:120])
			else:
				eroare = None
			with self.lacat:
				self._retrageOprite()
				if not any(self.in_zbor.get(b.cheie) is b for b in lot):
					break
				if eroare is None:
					self.caderi.pop(serv, None)
					self.blocat.pop(serv, None)
					self.refuzuri.pop(serv, None)
					return (lot, cfg, rez, None, int((self._acum() - inceput) * 1000), erori)
				erori.append((cfg, eroare))
				acum = self._acum()
				self.caderi[serv] = self.caderi.get(serv, 0) + 1
				refuzuri = 1
				if eroare.fel == T.E_CHEIE:
					refuzuri = self.refuzuri[serv] = self.refuzuri.get(serv, 0) + 1
				durata = T.durataBlocarii(eroare, serv, i < len(lant) - 1, self.caderi[serv], refuzuri)
				if durata is None:
					self.blocat[serv] = None
				elif durata > 0:
					self.blocat[serv] = acum + durata
		return (lot, None, None, eroare or T.EroareTraducere(T.E_LIPSA, u""), 0, erori)

	# ------------------------------------------------------------------ results (thread enigma2)
	def proceseaza(self):
		if self._disc_incarcare:
			self._adaugaDinDisc()
		chemati = []
		while True:
			with self.lacat:
				if not self.rezultate:
					gol = not self.coada and not self.fir and not self._disc_fir
					break
				lot, cfg, rez, eroare, ms, erori = self.rezultate.popleft()
				# A late reply must not complete a new request for the same title.
				activ = [i for i, b in enumerate(lot) if self.in_zbor.get(b.cheie) is b]
				if not activ:
					continue
				if len(activ) != len(lot):
					lot = [lot[i] for i in activ]
					if rez is not None:
						rez = [rez[i] for i in activ]
				for b in lot:
					del self.in_zbor[b.cheie]
			for c, e in erori:
				self._numaraEroarea(c, e)
			if rez is not None and cfg is not None:
				self._reusita(lot, cfg, rez, ms)
			chemati.extend(self._asteptatori(lot))
		if chemati:
			self._cheama(chemati)
		if gol and not self._disc_incarcare and self.trezire is not None:
			self.trezire.cereCeas(False)
		self.scrieDaca()

	def asteapta(self, termen_s=5.0):
		"""probes: until nothing is in progress (and disk memory is all added), then process()"""
		sfarsit = time.monotonic() + termen_s
		while time.monotonic() < sfarsit:
			with self.lacat:
				gata = not self.coada and not self.fir and not self._disc_fir
			if gata and not self._disc_incarcare:
				break
			self.proceseaza()
			time.sleep(0.01)
		self.proceseaza()

	def _asteptatori(self, lot):
		"""who redraws when a batch arrives: who requested it, then everyone who drew guide texts (and hidden screens
		that have the same text, requested by another, take it from memory)"""
		ids = set()
		for b in lot:
			ids.update(cid[0] for cid in b.cine)
		rez = []
		for cid in ids:
			o = self._asteapta.get(cid)
			if o is not None:
				rez.append(o)
		vazute = set(id(o) for o in rez)
		for o in list(self._asteapta.values()) + list(self._afisori.values()):
			if id(o) not in vazute:
				vazute.add(id(o))
				rez.append(o)
		return rez

	def _cheama(self, obiecte):
		"""call hdsTraducereEpg of each; who falls (a closed screen that hasn't been deleted from memory yet) looks"""
		vazute = set()
		for o in obiecte:
			if id(o) in vazute:
				continue
			vazute.add(id(o))
			f = getattr(o, "hdsTraducereEpg", None)
			if f is None:
				continue
			try:
				f()
			except Exception as e:
				_jurnal("redesenare %s: %s" % (o.__class__.__name__, e.__class__.__name__))
				self._afisori.pop(id(o), None)
				self._asteapta.pop(id(o), None)

	def _reusita(self, lot, cfg, rez, ms):
		sv = T.cheieServiciu(cfg)
		serv = cfg["serviciu"]
		self.contor["cereri"] += 1
		self.contor["bucati"] += len(lot)
		self.contor["semne"] += sum(len(b.text) for b in lot)
		ps = self.contor["pe_servicii"]
		ps[serv] = ps.get(serv, 0) + len(lot)
		try:
			principal = T.configuratia()["serviciu"]
		except Exception:
			principal = serv
		if serv != principal:
			self.contor["pe_rezerva"] += 1
		self._ms.append(ms)
		self.contor["ms_max"] = ms if self.contor["ms_max"] is None else max(self.contor["ms_max"], ms)
		for b, tr in zip(lot, rez):
			tr = normalizeaza(tr).replace(u"\n", u" ")
			if not tr or tr == b.text:
				self.contor["acelasi"] += 1
				tr = _ACELASI
			self.memorie.pune((sv, b.tinta, b.amp), tr)
			self.contor["ultimele"].append({"ora": time.strftime("%H:%M:%S"), "original": b.text[:200],
				"traducere": (tr or b.text)[:200], "serviciu": serv, "ms": ms})

	def _numaraEroarea(self, cfg, eroare):
		fel = eroare.fel if eroare.fel in T.FELURI_EROARE else T.E_RASPUNS
		self.contor["erori"][fel] += 1
		self.contor["ultima_eroare"] = {"fel": fel, "text": eroare.text, "cod": eroare.cod,
			"ora": time.strftime("%H:%M:%S"), "serviciu": cfg["serviciu"]}
		_jurnal("%s: eroare %s%s" % (cfg["serviciu"], fel, (" (HTTP %s)" % eroare.cod) if eroare.cod else ""))

	# ------------------------------------------------------------------ state (screen, web)
	def stare(self):
		"""on = "Translate EPG"; bar = "Translate bottom bar" setting; bara_activ = bar titles are now translated
		(via bar or "Translate EPG"); traducere_pornita = subtitle translation (bar only works with it)"""
		c = self.contor
		ms = list(self._ms)
		try:
			s = T.initConfig()
			pornit = bool(s.epg.value)
			bara = bool(_setare(s, "bara", False))
			traducere_pornita = bool(s.pornit.value)
		except Exception:
			pornit = bara = traducere_pornita = False
		with self.lacat:
			in_coada = len(self.coada) + len(self.in_zbor)
		return {
			"pornit": pornit,
			"activ": self.activ(),
			"bara": bara,
			"bara_activ": self.activ(True),
			"traducere_pornita": traducere_pornita,
			"memorie": len(self.memorie),
			"pe_disc": bool(self._disc),
			"disc": self._disc or u"",
			"in_coada": in_coada,
			"original": self.original,
			"contor": {
				"cereri": c["cereri"], "bucati": c["bucati"], "semne": c["semne"], "deja_in_limba": c["deja_in_limba"],
				"acelasi": c["acelasi"], "sarite": c["sarite"], "erori": dict(c["erori"]),
				"ultima_eroare": c["ultima_eroare"], "pe_servicii": dict(c["pe_servicii"]), "pe_rezerva": c["pe_rezerva"],
				"ms_max": c["ms_max"], "ms_mediu": int(sum(ms) / len(ms)) if ms else None,
				"ultimele": list(c["ultimele"])[::-1], "de_la": c["de_la"],
			},
		}


_INSTANTA = [None]


def instanta():
	if _INSTANTA[0] is None:
		_INSTANTA[0] = TraducatorEpg()
	return _INSTANTA[0]


def activ(bara=False):
	"""bar=True: for a title on the bottom bar"""
	try:
		return instanta().activ(bara)
	except Exception:
		return False


def text(fel, original, cine=None, inlocuieste=True, cere=True, bara=False):
	"""text to draw (translation from memory or original); request=False: memory only (hidden screen); bar=True: a title
	on the bottom bar; do not discard"""
	try:
		return instanta().traducere(fel, original, cine, cere=cere, inlocuieste=inlocuieste, bara=bara)[0]
	except Exception as e:
		_jurnal("text: %s" % e.__class__.__name__)
		return original


def traducere(fel, original, cine=None, inlocuieste=True, bara=False):
	try:
		return instanta().traducere(fel, original, cine, inlocuieste=inlocuieste, bara=bara)
	except Exception as e:
		_jurnal("traducere: %s" % e.__class__.__name__)
		return original, STARE_OPRIT


def dinMemorie(fel, original):
	try:
		return instanta().dinMemorie(fel, original)
	except Exception:
		return original


def titluBara(original):
	"""title translation as shown by the bottom bar, memory only (no new request), or "" when the bar doesn't translate it
	(stopped, already in your language, not yet translated, requested original)"""
	try:
		text_, stare_ = instanta().traducere("titlu", original, None, cere=False, bara=True)
	except Exception:
		return u""
	return text_ if stare_ == STARE_TRADUS else u""


def arataOriginal(da):
	try:
		instanta().arataOriginal(da)
	except Exception as e:
		_jurnal("original: %s" % e.__class__.__name__)


def esteOriginal():
	return _INSTANTA[0] is not None and _INSTANTA[0].original


def setariSchimbate(element=None):
	if _INSTANTA[0] is not None:
		_INSTANTA[0].setariSchimbate(element)


def stare():
	return instanta().stare()
