# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPisteCanale - base for each channel's tracks (languages, audio format and channels, DVB and teletext
# subtitles, teletext, HbbTV), for channel search (Screens/HdsCautareCanale.py, web page /search).
# Search can request channels with teletext, DVB subtitles, an audio or subtitle language, HbbTV, an audio
# format (MPEG, AAC, AC3, AC3+, DTS), mono, stereo, or multi-channel audio, and the number of audio tracks.
#
# WHERE TRACKS ARE RETRIEVED FROM
#   1. Running channel, via kernel: audioTracks() (language, type), subtitle().getSubtitleList() (DVB and teletext pages), info
#      sTXTPID (teletext) - exactly what eDVBServicePMTHandler::getProgramInfo (lib/dvb/pmt.cpp) provides; HbbTV from the AIT
#      read by the kernel (sAITPID, sHBBTVAit; Components/HdsHbbtv.hb_din_stare): 1 only with an application to start in
#      AIT, 0 only when the PMT has no HbbTV AIT, otherwise nothing (the database knowledge remains);
#   2. Raw PMT, read from Python directly from the demux (section filter, like eDVBSectionReader from lib/dvb/demux.cpp):
#      transponder PAT, then the PMT of each service on it. This is how HbbTV announced in the PMT is found (ES with
#      stream_type 0x05 and descriptor 0x6F, application_signalling) and the AIT PID (database pmt group, with PMT PID
#      and PCR) for unwatched channels, and the tracks of all channels on the transponder, without any channel
#      change;
#   3. lamedb: c:02 (cTPID) = channel has teletext (used in Components/HdsIndexCanale.py).
#
# BASE: /etc/enigma2/hds_piste_canale.json, written atomically (temporary + fsync + os.replace), at most once every
# 30 s and only if something changed. {"v": 1, "updated": <seconds>, "c": {key: record}}; key is from
# HdsIndexCanale.cheie_din_ref ("sid:ns:tsid:onid"). Record: "t":
#   collection date, "s": "v" (via kernel) or "p" (raw PMT), "a":
#   [[languages, type, audio description 0/1]], "d": [[language, hearing impaired 0/1]], "x": [[language, page,
#   hearing impaired 0/1]], "tt": teletext 1/0, "hb": HbbTV 1/0. Missing
#   key = unknown. Type is track format ("MPEG", "AC3", "AC3+", "AAC", "AAC-HE", "DTS"...), followed, when PMT or EIT
#   reports it, by channel layout after a space: "AC3 5.1", "MPEG 2.0"; see LAYOUTS. When watching, layout also
#   comes from EIT (current event component_descriptor-s, asezarea_din_eit), without any demux reading. The unique base keeps the track on four fields
#   (language, type, description, PID), so the layout stays in type; the kernel doesn't know it, and din_serviciu
#   keeps it from the base (without it, every view would delete it and every PMT read would put it back: two useless
# disk writes). A file that could not be read is not overwritten (Components/HdsFisierSigur.py): read error =
# read-only until a good read (memory is then merged over the file); corrupted JSON = set aside as .corrupted-AAAALLZZ
# before the first write; higher v or file too large = read-only. UNIQUE
# BASE: base() now provides the BazaUnica adapter over Components/HdsBazaCanale.py (pi and hb groups, one row
# per channel, unpacked on demand); the Base class and the file above remain for migration (read-only) and for
# the case where the unique base does not load. Collection during viewing is done by Components/HdsCulegereCanale.py
# (subclass of Collector below, with the same raw transponder read).
#
# THE TOP PART IS CLEAN (no enigma): base, PAT/PMT analysis, merging, and search are tested on PC
# (test_piste_canale.py). What touches the kernel (demux, navigation,
# clocks) stays in classes that receive these things from the outside, with late imports.

from __future__ import absolute_import

import errno
import json
import os
import struct
import time

try:
	from Components.HdsDvbIoctl import Dmx
	from Components import HdsIndexCanale as _X
	from Components import HdsFisierSigur as _S
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsIndexCanale as _X
	from HdsDvbIoctl import Dmx
	import HdsFisierSigur as _S

CALE = "/etc/enigma2/hds_piste_canale.json"
VERSIUNE = 1
MAX_CANALE = 20000
MAX_OCTETI = 8 * 1024 * 1024
MAX_PISTE = 16            # audio tracks or subtitles held on a channel
MAX_TEXT = 12             # languages of a track ("deu/eng") and type ("AAC-HE")
PROASPAT_S = 7 * 86400    # a collection like the one held writes nothing to disk if it is not older than this

ADAPTOR = 0               # /dev/dvb/adapter0 (demux.cpp 84)


def _(text):
	"""Image translation (builtins._ set by Components/Language.py); on PC, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


def _jurnal(text):
	print("[HdsPisteCanale] %s" % text)


# ------------------------------------------------------------------ languages (codes from HdsPisteLimbi)

_LIMBI = []


def _modulLimbi():
	if not _LIMBI:
		try:
			from Components import HdsPisteLimbi as L
		except ImportError:
			try:
				import HdsPisteLimbi as L
			except ImportError:
				L = None
		_LIMBI.append(L)
	return _LIMBI[0]


def _text(valoare):
	if valoare is None:
		return u""
	if isinstance(valoare, bytes):
		try:
			return valoare.decode("utf-8")
		except UnicodeDecodeError:
			return valoare.decode("latin-1")
	return u"%s" % (valoare,)


def limbi_din_text(text):
	""""rum", "ron", "deu/eng", "Deutsch", "Română", "und" -> ["ron"], ["deu", "eng"], [] (canonical ISO 639-2/T codes,
	as recognized by HdsPisteLimbi.limbiDinText, so "rum", "ro" and "Română" all yield "ron")."""
	L = _modulLimbi()
	if L is not None:
		try:
			return list(L.limbiDinText(text))[:4]
		except Exception:
			pass
	t = _text(text).strip().lower()
	return [t] if len(t) == 3 and t.isalpha() and t not in ("und", "mul", "zxx", "qaa") else []


def cod_limba(text):
	"""Language text of a track -> "ron", "deu/eng" or "" (unknown)."""
	return "/".join(limbi_din_text(text))[:MAX_TEXT]


def este_descriere_audio(text):
	L = _modulLimbi()
	if L is not None:
		try:
			return bool(L.esteDescriereAudio(text))
		except Exception:
			pass
	return False


def nume_limba(cod):
	""""ron" -> "Română" (names translated from HdsPisteLimbi.numeLimba); on PC, without translations, the English name."""
	L = _modulLimbi()
	if L is not None:
		try:
			return L.numeLimba(cod)
		except Exception:
			pass
		for c, nume in getattr(L, "LIMBI_MENIU", ()):
			if c == cod:
				return nume
	return (cod or u"").upper()


def limba_in_filtre(cod):
	"""Language enters search filters (HdsPisteLimbi.limbaInFiltre: not the disappeared, invented, jargon and language
	groups, which appear on satellites only by mistake); without a table, all."""
	L = _modulLimbi()
	f = getattr(L, "limbaInFiltre", None) if L is not None else None
	return f(cod) if f is not None else bool(cod)


def limba_receptor():
	L = _modulLimbi()
	if L is not None:
		try:
			return L.limbaReceptor()
		except Exception:
			pass
	return None


# ------------------------------------------------------------------ recording of a channel (clean)

FELURI_AUDIO = ("MPEG", "AC3", "AC3+", "AAC", "AAC-HE", "DTS", "DTS-HD", "LPCM", "AC4")
MAX_FEL = 20              # type with channel layout ("AAC-HE 1+1"); unique database holds 32 characters

# channel layout of a track, written only when the PMT states it for sure: "1.0" mono, "1+1" two mono programs,
# "2.0" stereo, "MC" more than two channels without exact number (AC-3 / E-AC-3 "multichannel", AAC "surround"),
# "<channels>.<LFE>" exact number (DTS: "5.1" = five channels plus LFE)
ASEZARI = frozenset(["1.0", "1+1", "2.0", "MC"] + ["%d.%d" % (n, l) for n in range(3, 9) for l in (0, 1)])

# audio formats for search (Components/HdsIndexCanale.py, "Format sunet" row), by track type
FORMATE_SUNET = ("mpeg", "aac", "ac3", "eac3", "dts", "alt")


def desparte_fel(fel):
	""""AC3 5.1" -> ("AC3", "5.1"); "AC3" -> ("AC3", ""); a last word that is not a layout remains in format
	("MPEG-4 AAC" -> ("MPEG-4 AAC", ""))."""
	t = _text(fel).strip()
	if u" " in t:
		cod, rest = t.rsplit(u" ", 1)
		if rest.upper() in ASEZARI:
			return cod.strip(), rest.upper()
	return t, u""


def fel_cu_asezare(cod, asezare):
	return (u"%s %s" % (cod, asezare)) if asezare else cod


def format_sunet(fel):
	"""Track type (name from kernel, PMT or GStreamer) -> one of FORMATE_SUNET, or None (unknown)."""
	t = desparte_fel(fel)[0].upper().replace(u"-", u"").replace(u" ", u"")
	if not t or t == u"???":
		return None
	if u"AC3+" in t or u"EAC3" in t or u"DDP" in t or u"DOLBYDIGITALPLUS" in t:
		return "eac3"
	if u"AC3" in t:
		return "ac3"
	if u"DTS" in t:
		return "dts"
	if u"AAC" in t:
		return "aac"
	if u"MPEG" in t or u"MP2" in t or u"MP3" in t:
		return "mpeg"
	return "alt"


def mod_sunet(asezare):
	"""Channel layout -> "mono", "stereo", "multi" (more than two channels) or None (unknown)."""
	if asezare in ("1.0", "1+1"):
		return "mono"
	if asezare == "2.0":
		return "stereo"
	if asezare in ASEZARI:
		return "multi"
	return None


def _intreg01(v):
	return 1 if v in (1, True, "1") else 0


def _cod(v):
	t = _text(v).strip().lower()[:MAX_TEXT]
	return t if all(c.isalpha() or c == "/" for c in t) else u""


def curata(rec):
	"""A record from file or collection -> safe form (only known fields, trimmed), or None
	if it says nothing."""
	if not isinstance(rec, dict):
		return None
	rez = {}
	try:
		t = int(rec.get("t") or 0)
	except (TypeError, ValueError):
		t = 0
	if t > 0:
		rez["t"] = t
	if rec.get("s") in ("v", "p"):
		rez["s"] = rec["s"]
	if isinstance(rec.get("a"), list):
		a = []
		for p in rec["a"][:MAX_PISTE]:
			if isinstance(p, (list, tuple)) and len(p) >= 2:
				fel = _text(p[1]).strip().upper()[:MAX_FEL]
				a.append([_cod(p[0]), fel, _intreg01(p[2] if len(p) > 2 else 0)])
		rez["a"] = a
	if isinstance(rec.get("d"), list):
		d = []
		for p in rec["d"][:MAX_PISTE]:
			if isinstance(p, (list, tuple)) and len(p) >= 1:
				d.append([_cod(p[0]), _intreg01(p[1] if len(p) > 1 else 0)])
		rez["d"] = d
	if isinstance(rec.get("x"), list):
		x = []
		for p in rec["x"][:MAX_PISTE]:
			if isinstance(p, (list, tuple)) and len(p) >= 2:
				pagina = _text(p[1]).strip()[:4]
				if not pagina.isalnum():
					pagina = u""
				x.append([_cod(p[0]), pagina, _intreg01(p[2] if len(p) > 2 else 0)])
		rez["x"] = x
	for k in ("tt", "hb"):
		if rec.get(k) in (0, 1, True, False):
			rez[k] = int(bool(rec[k]))
	if not any(k in rez for k in ("a", "d", "x", "tt", "hb")):
		return None
	return rez


_CONTINUT = ("a", "d", "x", "tt", "hb")


def acelasi_continut(a, b):
	"""Same tracks (without date and source)?"""
	if not a or not b:
		return False
	return all(a.get(k) == b.get(k) for k in _CONTINUT)


def uneste(vechi, nou):
	"""New collection over existing: fields brought by the new one replace the old ones, those the new one does not know
	remain (e.g., HbbTV read yesterday from PMT remains when today it could only be read via kernel)."""
	if not vechi:
		return dict(nou)
	rez = dict(vechi)
	for k, v in nou.items():
		rez[k] = v
	return rez


def are_teletext(rec):
	return bool(rec) and (rec.get("tt") == 1 or bool(rec.get("x")))


def are_sub_dvb(rec):
	return bool(rec) and bool(rec.get("d"))


def are_sub_ttx(rec):
	return bool(rec) and bool(rec.get("x"))


def are_hbbtv(rec):
	return bool(rec) and rec.get("hb") == 1


def _limbiLista(lista):
	rez = []
	for p in lista or ():
		for l in (p[0] or u"").split("/"):
			if l and l not in rez:
				rez.append(l)
	return rez


def limbi_sunet(rec):
	return _limbiLista((rec or {}).get("a"))


def limbi_subtitrare(rec, feluri=("dvb", "ttx")):
	rez = []
	if "dvb" in feluri:
		rez.extend(_limbiLista((rec or {}).get("d")))
	if "ttx" in feluri:
		for l in _limbiLista((rec or {}).get("x")):
			if l not in rez:
				rez.append(l)
	return rez


def sunet_piste(rec):
	"""(audio formats, mono/stereo/multi types, number of audio tracks or None when audio tracks are unknown).
	Formats and types only from what is known: a track without layout gives no type."""
	a = (rec or {}).get("a")
	if not isinstance(a, list):
		return frozenset(), frozenset(), None
	formate, moduri = set(), set()
	for p in a:
		cod, asezare = desparte_fel(p[1] if len(p) > 1 else u"")
		f = format_sunet(cod)
		if f:
			formate.add(f)
		m = mod_sunet(asezare)
		if m:
			moduri.add(m)
	return frozenset(formate), frozenset(moduri), len(a)


def trasaturi(rec):
	"""What the search index uses (HdsIndexCanale.Index.aplica_piste): (options of "Are" row, teletext is known,
	audio languages, DVB subtitle languages, teletext subtitle page languages, sunet_piste(rec))."""
	are = set()
	if are_teletext(rec):
		are.add("ttx")
	if are_sub_dvb(rec):
		are.add("subdvb")
	if are_sub_ttx(rec):
		are.add("subttx")
	if are_hbbtv(rec):
		are.add("hbbtv")
	return (frozenset(are), "tt" in rec or bool(rec.get("x")), tuple(l for l in limbi_sunet(rec) if limba_in_filtre(l)),
		tuple(l for l in limbi_subtitrare(rec, ("dvb",)) if limba_in_filtre(l)),
		tuple(l for l in limbi_subtitrare(rec, ("ttx",)) if limba_in_filtre(l)), sunet_piste(rec))


def _limbaIn(dorite, limbi):
	if dorite is None:
		return True
	if isinstance(dorite, str):
		dorite = (dorite,)
	return any(l in limbi for l in dorite)


def potriveste(rec, teletext=None, sub_dvb=None, sub_ttx=None, hbbtv=None, sunet=None, subtitrare=None, fel_sub=None):
	"""Search on a record. Given conditions are added (AND); None = does not matter. sound / subtitle: a code or a
	list of codes (OR). fel_sub: "dvb", "ttx" or None (subtitle language searched in any type)."""
	if not rec:
		return False
	for cerut, are in ((teletext, are_teletext), (sub_dvb, are_sub_dvb), (sub_ttx, are_sub_ttx), (hbbtv, are_hbbtv)):
		if cerut is not None and bool(cerut) != are(rec):
			return False
	if sunet is not None and not _limbaIn(sunet, limbi_sunet(rec)):
		return False
	if subtitrare is not None:
		feluri = (fel_sub,) if fel_sub in ("dvb", "ttx") else ("dvb", "ttx")
		if not _limbaIn(subtitrare, limbi_subtitrare(rec, feluri)):
			return False
	return True


def _numeLimbi(text):
	coduri = [c for c in (text or u"").split("/") if c]
	return u"/".join(nume_limba(c) for c in coduri) if coduri else _("limbă necunoscută")


def text_asezare(asezare):
	"""Channel layout for humans: "mono", "stereo", "multichannel", "5.1"; "" when unknown."""
	if asezare == "1.0":
		return _("mono")
	if asezare == "1+1":
		return _("mono dublu")
	if asezare == "2.0":
		return _("stereo")
	if asezare == "MC":
		return _("multicanal")
	return asezare or u""


def text_fel(fel):
	"""„AC3 5.1” -> „AC3 5.1”, „MPEG 2.0” -> „MPEG stereo”, „AAC MC” -> „AAC multicanal”."""
	cod, asezare = desparte_fel(fel)
	return (cod + u" " + text_asezare(asezare)).strip() if asezare else cod


def rezumat(rec):
	"""For humans (web page, screen): {"sunet": ["Română MPEG", ...], "dvb": [...], "teletext": bool, "ttx": [...],
	"hbbtv": True/False/None, "data": seconds}."""
	rec = rec or {}
	sunet = []
	for limbi, fel, descriere in rec.get("a") or ():
		t = _numeLimbi(limbi)
		if fel:
			t += u" " + text_fel(fel)
		if descriere:
			t += u" (" + _("descriere audio") + u")"
		sunet.append(t)
	dvb = [_numeLimbi(l) + (u" (" + _("pentru surzi") + u")" if s else u"") for l, s in rec.get("d") or ()]
	ttx = [_numeLimbi(l) + (u" " + p if p else u"") + (u" (" + _("pentru surzi") + u")" if s else u"")
		for l, p, s in rec.get("x") or ()]
	return {
		"sunet": sunet, "dvb": dvb, "ttx": ttx,
		"teletext": are_teletext(rec) if ("tt" in rec or rec.get("x")) else None,
		"hbbtv": (rec.get("hb") == 1) if "hb" in rec else None,
		"data": rec.get("t") or 0,
	}


# ------------------------------------------------------------------ base (file)

class Baza(object):
	"""{key: recording}; the file is read only once (again only after a failed read) and written atomically, only
	when something has changed. `versiune` increases at each change (search index knows this way when it needs to
	rebuild filters)."""

	def __init__(self, cale=CALE, monoton=None, ceas=None):
		self.cale = cale
		self.date = None
		self.murdar = False
		self.versiune = 0
		self.actualizat = 0
		self._trasaturi = (None, None)
		self._uitate = set()        # keys forgotten since the last write, so that merging with the disk does not bring them back
		self._uitat_tot = False
		self.fisier = _S.FisierJson(cale, MAX_OCTETI, VERSIUNE, jurnal=_jurnal, monoton=monoton, ceas=ceas)

	def toate(self):
		if self.date is None:
			self.date = self._citeste()
		elif self.fisier.la_timp():
			self._reciteste()
		return self.date

	def _citeste(self):
		"""-> {key: record}; empty also on an unsuccessful read (its state remains in self.fisier)."""
		j = self.fisier.citeste()
		if j is None:
			return {}
		if not isinstance(j.get("c"), dict):
			self.fisier.stricat("\"c\" nu e un obiect")
			return {}
		try:
			self.actualizat = int(j.get("actualizat") or 0)
		except (TypeError, ValueError):
			self.actualizat = 0
		rez = {}
		for k, v in list(j["c"].items())[-MAX_CANALE:]:
			if not isinstance(k, str) or not k or len(k) > 300:
				continue
			r = curata(v)
			if r is not None:
				rez[k] = r
		return rez

	def _reciteste(self):
		"""A new read; only if successful, collections from memory merge over the file (their fields win,
		those they do not know remain from disk)."""
		actualizat = self.actualizat
		disc = self._citeste()
		if self.fisier.stare != _S.CITIT:
			self.actualizat = actualizat
			return
		if self._uitat_tot:
			disc = {}
		for k in self._uitate:
			disc.pop(k, None)
		self.date = _S.uneste_peste(disc, self.date or {}, MAX_CANALE, uneste)
		self.actualizat = max(actualizat, self.actualizat)
		self.versiune += 1

	def inregistrare(self, cheie):
		return self.toate().get(cheie)

	def numar(self):
		return len(self.toate())

	def noteaza(self, cheie, rec, cand=None, sursa=None):
		"""A new collection for a channel. -> True if the database changed (then it must be written)."""
		if not cheie:
			return False
		nou = curata(rec)
		if nou is None:
			return False
		cand = int(cand if cand is not None else time.time())
		date = self.toate()
		vechi = date.get(cheie)
		unit = uneste(vechi, nou)
		unit.pop("t", None)
		if sursa in ("v", "p"):
			unit["s"] = sursa
		if vechi is not None and acelasi_continut(vechi, unit) and cand - (vechi.get("t") or 0) < PROASPAT_S:
			return False
		unit["t"] = cand
		if vechi is not None:
			del date[cheie]          # at the end: those seen recently remain when the list is cut
		date[cheie] = unit
		while len(date) > MAX_CANALE:
			del date[next(iter(date))]
		self.murdar = True
		self.versiune += 1
		self.actualizat = cand
		return True

	def uita(self, cheie=None):
		date = self.toate()
		# file not yet read (or to be set aside): what is on disk is not in memory, so forgetting is remembered
		nevazut = self.fisier.stare not in _S.SE_SCRIE
		if cheie is None:
			if not date and not nevazut:
				return False
			date.clear()
			self._uitat_tot = True
			self._uitate.clear()
		else:
			if date.pop(cheie, None) is None and not nevazut:
				return False
			self._uitate.add(cheie)
		self.murdar = True
		self.versiune += 1
		return True

	def salveaza(self):
		if not self.murdar or self.date is None:
			return False
		if not self.fisier.poate_scrie(self._reciteste):
			return False
		director = os.path.dirname(self.cale) or "."
		tmp = "%s.tmp%d" % (self.cale, os.getpid())
		try:
			if not os.path.isdir(director):
				os.makedirs(director)
			corp = json.dumps({"v": VERSIUNE, "actualizat": self.actualizat, "c": self.date}, separators=(",", ":"),
				ensure_ascii=True)
			with open(tmp, "wb") as f:
				f.write(corp.encode("utf-8"))
				f.flush()
				try:
					os.fsync(f.fileno())
				except OSError:
					pass
			os.replace(tmp, self.cale)
			self.fisier.scris()
		except (IOError, OSError) as e:
			_jurnal("nu am putut scrie %s: %s" % (self.cale, e))
			try:
				os.remove(tmp)
			except OSError:
				pass
			return False
		self.murdar = False
		self._uitate.clear()
		self._uitat_tot = False
		return True

	def trasaturi(self):
		"""{key: features(rec)}, rebuilt only when the database changed."""
		versiune, rez = self._trasaturi
		if versiune != self.versiune or rez is None:
			rez = dict((k, trasaturi(r)) for k, r in self.toate().items())
			self._trasaturi = (self.versiune, rez)
		return rez

	def cauta(self, **conditii):
		"""Keys of channels that meet the conditions (see matches)."""
		return [k for k, r in self.toate().items() if potriveste(r, **conditii)]

	def agregat(self):
		"""How many channels have each thing: {"canale", "teletext", "sub_dvb", "sub_ttx", "hbbtv", "hbbtv_stiut",
		"sunet": {language: n}, "subtitle": {language: n}}."""
		rez = {"canale": 0, "teletext": 0, "sub_dvb": 0, "sub_ttx": 0, "hbbtv": 0, "hbbtv_stiut": 0,
			"sunet": {}, "subtitrare": {}}
		for r in self.toate().values():
			rez["canale"] += 1
			rez["teletext"] += are_teletext(r)
			rez["sub_dvb"] += are_sub_dvb(r)
			rez["sub_ttx"] += are_sub_ttx(r)
			rez["hbbtv"] += are_hbbtv(r)
			rez["hbbtv_stiut"] += "hb" in r
			for l in limbi_sunet(r):
				rez["sunet"][l] = rez["sunet"].get(l, 0) + 1
			for l in limbi_subtitrare(r):
				rez["subtitrare"][l] = rez["subtitrare"].get(l, 0) + 1
		return rez


def inregistrare_din_rand(rec):
	"""A row from the unique database (Components/HdsBazaCanale.py) -> record from here (its clean form): a, d, x
	without track PID, tt and hb, "t" = newest date of pi and hb groups, "s" = its source ("v" or "p"); or None."""
	if not rec:
		return None
	nou = {}
	if isinstance(rec.get("a"), list):
		nou["a"] = [p[:3] for p in rec["a"] if isinstance(p, list)]
	if isinstance(rec.get("d"), list):
		nou["d"] = [p[:2] for p in rec["d"] if isinstance(p, list)]
	if isinstance(rec.get("x"), list):
		nou["x"] = [p[:3] for p in rec["x"] if isinstance(p, list)]
	for k in ("tt", "hb"):
		if k in rec:
			nou[k] = rec[k]
	t, s = 0, None
	vf = rec.get("vf") if isinstance(rec.get("vf"), dict) else {}
	for grupa in ("pi", "hb"):
		v = vf.get(grupa)
		if isinstance(v, list) and len(v) >= 2 and isinstance(v[0], int) and not isinstance(v[0], bool) and v[0] >= t:
			t, s = v[0], v[1]
	nou["t"] = t
	if s in ("v", "p"):
		nou["s"] = s
	return curata(nou)


# unique database groups from which the records here come
_GRUPE_BAZA = ("pi", "hb")


def _trasaturi_din_rand(rec):
	r = inregistrare_din_rand(rec)
	return trasaturi(r) if r is not None else None


class BazaUnica(object):
	"""Base track adapter over unique base (Components/HdsBazaCanale.py, pi and hb groups), using methods called by
	the Base class (display, search, webpage, collection, "Update"). Does not keep the base in memory: all() and
	traits() are views that unpack the requested row. `versiune` changes only with tracks and HbbTV (versiune_grupe),
	so the search index does not rebuild tracks on access or image changes. Disk writing belongs to the
	base: save() requests it at threshold (threshold and daily budget); only the end of an "Update" pass
	requests, via salveaza_actualizare(), a write that does not wait for the threshold."""

	def __init__(self, B, b=None):
		self._B = B
		self._b = b
		self._inregistrari = None
		self._trasaturi = None

	def _baza(self):
		if self._b is None:
			self._b = self._B.baza()
		return self._b

	@property
	def versiune(self):
		return self._baza().versiune_grupe(_GRUPE_BAZA)

	@property
	def murdar(self):
		return self._baza().murdar()

	@property
	def actualizat(self):
		"""Newest date of tracks and HbbTV from the database (0 if unknown), like the Baza class."""
		return self._baza().data_max_grupe(_GRUPE_BAZA)

	def toate(self):
		"""{key: record}, as a view (row unpacked on demand)."""
		if self._inregistrari is None:
			self._inregistrari = self._B.Vedere(self._baza(), inregistrare_din_rand, _CONTINUT, _GRUPE_BAZA)
		return self._inregistrari

	def inregistrare(self, cheie):
		return self.toate().get(cheie) if cheie else None

	def numar(self):
		return len(self.toate())

	def noteaza(self, cheie, rec, cand=None, sursa=None):
		"""A new collection for a channel. -> True if the database changed."""
		if not cheie:
			return False
		nou = curata(rec)
		if nou is None:
			return False
		grupe = {}
		pi = dict((k, nou[k]) for k in ("a", "d", "x", "tt") if k in nou)
		if pi:
			grupe["pi"] = pi
		if "hb" in nou:
			grupe["hb"] = nou["hb"]
		pmt = _pmt_brut(rec)
		if pmt is not None:
			grupe["pmt"] = pmt
		if not grupe:
			return False
		if sursa not in ("v", "p"):
			sursa = nou.get("s") or "v"
		return self._baza().actualizeaza(cheie, grupe, sursa, cand)

	def salveaza(self, motiv=None):
		"""Writing at threshold (previous collection, when the merged one does not start): threshold and daily budget."""
		return self._baza().salveaza(motiv or self._B.PRAG)

	def salveaza_actualizare(self):
		"""End of an "Update" pass: write does not wait for the threshold (counted in the daily budget)."""
		return self._baza().salveaza(self._B.ACTUALIZARE)

	def trasaturi(self):
		"""{key: traits(recording)}, as a view; `versiune` belongs to the base."""
		if self._trasaturi is None:
			self._trasaturi = self._B.Vedere(self._baza(), _trasaturi_din_rand, _CONTINUT, _GRUPE_BAZA)
		return self._trasaturi

	def cauta(self, **conditii):
		return [k for k, r in self.toate().items() if potriveste(r, **conditii)]

	def agregat(self):
		rez = {"canale": 0, "teletext": 0, "sub_dvb": 0, "sub_ttx": 0, "hbbtv": 0, "hbbtv_stiut": 0,
			"sunet": {}, "subtitrare": {}}
		for _k, r in self.toate().items():
			rez["canale"] += 1
			rez["teletext"] += are_teletext(r)
			rez["sub_dvb"] += are_sub_dvb(r)
			rez["sub_ttx"] += are_sub_ttx(r)
			rez["hbbtv"] += are_hbbtv(r)
			rez["hbbtv_stiut"] += "hb" in r
			for l in limbi_sunet(r):
				rez["sunet"][l] = rez["sunet"].get(l, 0) + 1
			for l in limbi_subtitrare(r):
				rez["subtitrare"][l] = rez["subtitrare"].get(l, 0) + 1
		return rez


def _pmt_brut(rec):
	"""PMT group brought by raw PMT reading (CititorTransponder: [PID PMT, PCR, -1, -1, -1, AIT]), verified, or None.
	The Base class (previous file) does not keep it: clean() removes it."""
	v = rec.get("pmt") if isinstance(rec, dict) else None
	if not isinstance(v, (list, tuple)) or len(v) != 6:
		return None
	numar = lambda x: isinstance(x, int) and not isinstance(x, bool)  # noqa: E731
	if not numar(v[0]) or not 0 < v[0] < 0x1FFF:
		return None
	rez = [x if numar(x) and 0 < x < 0x1FFF else -1 for x in v[:5]]
	return rez + [v[5] if numar(v[5]) and 0 <= v[5] < 0x1FFF else -1]


_BAZA = []


def baza():
	"""Common image database (screen, collector, web page): adapter over the unique database; Baza class (previous
	file) only if the unique database does not load."""
	if not _BAZA:
		try:
			try:
				from Components import HdsBazaCanale as B
			except ImportError:  # on PC, in tests, Components is actually the module folder.
				import HdsBazaCanale as B
			_BAZA.append(BazaUnica(B))
		except Exception as e:
			_jurnal("baza unica: %s; baza pistelor de dinainte" % e)
			_BAZA.append(Baza())
	return _BAZA[0]


# ------------------------------------------------------------------ PAT and PMT (clean)

def _tabelCrc():
	tabel = []
	for i in range(256):
		c = i << 24
		for _k in range(8):
			c = ((c << 1) ^ 0x04C11DB7) if c & 0x80000000 else (c << 1)
		tabel.append(c & 0xFFFFFFFF)
	return tabel


_CRC = _tabelCrc()


def crc32_mpeg(date):
	"""CRC-32/MPEG-2 (polynomial 0x04C11DB7, started from 0xFFFFFFFF). Over an entire section, with its CRC, it gives 0."""
	c = 0xFFFFFFFF
	for b in bytearray(date):
		c = ((c << 8) & 0xFFFFFFFF) ^ _CRC[((c >> 24) ^ b) & 0xFF]
	return c


def sectiune(date):
	"""Bytes read from demux -> entire section (with good CRC), or None."""
	b = bytes(date or b"")
	if len(b) < 12:
		return None
	lungime = ((b[1] & 0x0F) << 8) | b[2]
	if lungime < 9 or 3 + lungime > len(b):
		return None
	s = b[:3 + lungime]
	if not (b[1] & 0x80) or crc32_mpeg(s) != 0:
		return None
	return s


def antet_sectiune(s):
	"""(table_id, table_id_extension, section_number, last_section_number)"""
	return s[0], (s[3] << 8) | s[4], s[6], s[7]


def citeste_pat(s):
	"""PAT section -> {"tsid", "programs": {program number: PMT PID}} (program 0 = NIT, removed), or None."""
	s = sectiune(s)
	if s is None or s[0] != 0x00:
		return None
	programe = {}
	i, sfarsit = 8, len(s) - 4
	while i + 4 <= sfarsit:
		program = (s[i] << 8) | s[i + 1]
		pid = ((s[i + 2] & 0x1F) << 8) | s[i + 3]
		if program:
			programe[program] = pid
		i += 4
	return {"tsid": (s[3] << 8) | s[4], "programe": programe}


def _descriptori(b, i, sfarsit):
	"""(tag, bytes) for each descriptor between i and end."""
	rez = []
	while i + 2 <= sfarsit:
		tag, lung = b[i], b[i + 1]
		if i + 2 + lung > sfarsit:
			break
		rez.append((tag, b[i + 2:i + 2 + lung]))
		i += 2 + lung
	return rez


def _limbaIso(octeti):
	try:
		return cod_limba(bytes(octeti[:3]).decode("latin-1"))
	except Exception:
		return u""


# audio type, by the names the kernel also gives (servicedvb.cpp 1807-1822)
_AUDIO_TIP_FLUX = {0x03: "MPEG", 0x04: "MPEG", 0x0F: "AAC", 0x11: "AAC-HE", 0x81: "AC3", 0x87: "AC3+"}
_AUDIO_DESCRIPTOR = {0x6A: "AC3", 0x7A: "AC3+", 0x7B: "DTS", 0x7C: "AAC-HE"}
_VIDEO_TIP_FLUX = frozenset((0x01, 0x02, 0x10, 0x1B, 0x24, 0x27, 0x42, 0xEA))

# EN 300 468, table D.5: bits b2-b0 from component_type (AC-3 0x6A and E-AC-3 0x7A); 6 = multiple programs in
# independent substreams, 7 = reserved: do not state layout
_ASEZARE_AC3 = {0: "1.0", 1: "1+1", 2: "2.0", 3: "2.0", 4: "MC", 5: "MC"}
# table G.4: surround_mode (AMODE) -> number of main channels; 1 and 10-63 do not have a known layout in DVB
_CANALE_DTS = {0: 1, 2: 2, 3: 2, 4: 2, 5: 3, 6: 3, 7: 4, 8: 4, 9: 5}
# table 26 (stream_content 0x06), used by AAC_type: 0x01 mono, 0x03 stereo, 0x05 surround, 0x43 HE-AAC v2 stereo
_ASEZARE_AAC = {0x01: "1.0", 0x03: "2.0", 0x05: "MC", 0x43: "2.0"}


def asezare_din_descriptori(desc):
	"""Channel layout of an audio track from its PMT descriptors, or "" when they do not state it.
	AC-3 / E-AC-3 (annex D): first byte has component_type_flag in bit 7, followed by component_type; DTS (annex G):
	sample_rate_code 4, bit_rate_code 6, nblks 7, fsize 14, surround_mode 6, lfe_flag 1, extended_surround_flag 2 bits;
	AAC (annex H): profile_and_level, then AAC_type_flag in bit 7 and AAC_type."""
	for t, d in desc:
		if t in (0x6A, 0x7A):
			if len(d) >= 2 and d[0] & 0x80:
				return _ASEZARE_AC3.get(d[1] & 0x07, u"")
		elif t == 0x7B:
			if len(d) >= 5:
				v = 0
				for b in bytearray(d[:5]):
					v = (v << 8) | b
				n = _CANALE_DTS.get((v >> 3) & 0x3F)
				lfe = (v >> 2) & 1
				if n == 1:
					return "1.0"
				if n == 2:
					return "2.0"
				if n:
					return "%d.%d" % (n, lfe)
		elif t == 0x7C:
			if len(d) >= 3 and d[1] & 0x80:
				return _ASEZARE_AAC.get(d[2], u"")
	return u""


# EN 300 468, table 26: component_descriptor from EIT for audio. stream_content 0x2 = MPEG-1 Layer 2 (component_type 0x01
# mono, 0x02 dual mono, 0x03 stereo, 0x05 surround; 0x04 = multiple languages on multiple channels, not a layout);
# 0x4 = AC-3 / E-AC-3 (component_type as in AC-3 descriptor, annex D: b7 E-AC-3, b2-b0 channels); 0x6 = HE-AAC
_ASEZARE_EIT_MPEG = {0x01: "1.0", 0x02: "1+1", 0x03: "2.0", 0x05: "MC"}
# order of layouts when merging with what the database knows: a known layout does not decrease (see asezarea_din_eit)
_TREAPTA_ASEZARE = {"1.0": 1, "1+1": 1, "2.0": 2}


def asezare_din_eit(stream_content, component_type):
	"""An EIT component_descriptor -> (format, as in FORMATE_SUNET, channel layout), or (None, "") for a component
	that is not audio or does not state layout."""
	flux = stream_content & 0x0F
	if flux == 0x02:
		return "mpeg", _ASEZARE_EIT_MPEG.get(component_type, u"")
	if flux == 0x04:
		return ("eac3" if component_type & 0x80 else "ac3"), _ASEZARE_AC3.get(component_type & 0x07, u"")
	if flux == 0x06:
		return "aac", _ASEZARE_AAC.get(component_type, u"")
	return None, u""


def _treapta(asezare):
	if not asezare:
		return 0
	return _TREAPTA_ASEZARE.get(asezare, 3)


def asezarea_din_eit(audio, componente):
	"""Audio tracks of the started channel receive the channel layout from the EIT component_descriptors of the current program
	(eServiceEvent.getComponentData(): (tag, component_type, stream_content, language, text)), only when the match is certain:
	among components with the same format and same language (or without language, on one side or the other) there is a single
	type of layout. A known layout does not decrease: a channel with 5.1 for a movie remains at 5.1 even when the current program is
	stereo (otherwise the database would rewrite itself at every program change). -> new list (audio does not change)."""
	if not audio or not componente:
		return audio
	dupa = {}
	for comp in componente:
		try:
			tip, flux, limba = int(comp[1]), int(comp[2]), comp[3]
		except (TypeError, ValueError, IndexError):
			continue
		fmt, asezare = asezare_din_eit(flux, tip)
		if fmt and asezare:
			dupa.setdefault((fmt, cod_limba(limba).split("/")[0] if limba else u""), set()).add(asezare)
	if not dupa:
		return audio
	rez = []
	for p in audio:
		cod, asezare = desparte_fel(p[1])
		fmt = format_sunet(cod)
		limba = (p[0] or u"").split("/")[0]
		potrivite = set()
		for (f, l), asezari in dupa.items():
			if f == fmt and (not l or not limba or l == limba):
				potrivite |= asezari
		if len(potrivite) == 1:
			nou = next(iter(potrivite))
			if _treapta(nou) > _treapta(asezare):
				p = [p[0], fel_cu_asezare(cod, nou)] + list(p[2:])
		rez.append(p)
	return rez


def componente_eit(info, info_const):
	"""The Component_descriptor EITs of the current program of the running service, or []. Memory only: current program
	from service (getEvent(0)), otherwise from the program guide (eEPGCache.lookupEventTime with current time)."""
	ev = None
	try:
		ev = info.getEvent(0)
	except Exception:
		ev = None
	if ev is None:
		try:
			ref = _text(info.getInfoString(info_const.sServiceref))
			if ref:
				from enigma import eEPGCache, eServiceReference
				ev = eEPGCache.getInstance().lookupEventTime(eServiceReference(ref), -1)
		except Exception:
			ev = None
	if ev is None:
		return []
	try:
		return list(ev.getComponentData() or [])
	except Exception:
		return []


def citeste_pmt(s):
	"""PMT section -> {"program", "pcr", "tracks": record (a, d, x, tt, hb, s="p")}, or None. stream_type
	0x03/0x04/0x0F/0x11 = audio; 0x06 with 0x6A/0x7A/0x7B/0x7C = AC3/E-AC3/DTS/AAC audio, with channel layout when
	the descriptor has it (asezare_din_descriptori); 0x0A = language (type 3 = audio
	description); 0x59 = DVB subtitles (types 0x20-0x25 = for hard of hearing); 0x56 and 0x46 = teletext, with
	entries of type 2 (subtitle) and 5 (subtitle for hard of hearing); stream_type 0x05 with 0x6F = AIT, HbbTV when
	application type is 0x0010 or descriptor has no entry. "ait" = AIT PID chosen as in kernel (lib/dvb/pmt.cpp): track 0x05
	with type 0x0010, otherwise track 0x05 without any type in 0x6F (or without 0x6F); 0 without such thing."""
	s = sectiune(s)
	if s is None or s[0] != 0x02:
		return None
	program = (s[3] << 8) | s[4]
	pcr = ((s[8] & 0x1F) << 8) | s[9]
	info = ((s[10] & 0x0F) << 8) | s[11]
	i = 12 + info
	sfarsit = len(s) - 4
	if i > sfarsit:
		return None
	audio, dvb, ttx = [], [], []
	teletext = hbbtv = 0
	ait, ait_fel = 0, 0
	while i + 5 <= sfarsit:
		tip = s[i]
		pid = ((s[i + 1] & 0x1F) << 8) | s[i + 2]
		lung = ((s[i + 3] & 0x0F) << 8) | s[i + 4]
		inceput, capat = i + 5, min(i + 5 + lung, sfarsit)
		i = i + 5 + lung
		desc = _descriptori(s, inceput, capat)
		taguri = [t for t, _d in desc]
		fel = None
		if tip in _AUDIO_TIP_FLUX:
			fel = _AUDIO_TIP_FLUX[tip]
		elif tip == 0x06:
			for t in taguri:
				if t in _AUDIO_DESCRIPTOR:
					fel = _AUDIO_DESCRIPTOR[t]
					break
		if tip == 0x05:
			fel_ait = 1
			for t, d in desc:
				if t == 0x6F:
					if not d:
						hbbtv = 1
					for k in range(0, len(d) - 2, 3):
						if ((d[k] << 8 | d[k + 1]) & 0x7FFF) == 0x0010:
							hbbtv = 1
							fel_ait = 2
						elif fel_ait == 1:
							fel_ait = 0
			if fel_ait > ait_fel:
				ait, ait_fel = pid, fel_ait
			continue
		if tip in _VIDEO_TIP_FLUX:
			continue
		if tip == 0x06:
			for t, d in desc:
				if t == 0x59:
					for k in range(0, len(d) - 7, 8):
						tip_sub = d[k + 3]
						dvb.append([_limbaIso(d[k:k + 3]), 1 if 0x20 <= tip_sub <= 0x25 else 0])
				elif t in (0x56, 0x46):
					teletext = 1
					for k in range(0, len(d) - 4, 5):
						fel_ttx = d[k + 3] >> 3
						if fel_ttx in (2, 5):
							magazin = d[k + 3] & 7
							ttx.append([_limbaIso(d[k:k + 3]), "%d%02x" % (magazin or 8, d[k + 4]), 1 if fel_ttx == 5 else 0])
		if fel is not None:
			fel = fel_cu_asezare(fel, asezare_din_descriptori(desc))
			limba, descriere = u"", 0
			for t, d in desc:
				if t == 0x0A:
					coduri = []
					for k in range(0, len(d) - 3, 4):
						c = _limbaIso(d[k:k + 3])
						if c and c not in coduri:
							coduri.append(c)
						if d[k + 3] == 3:
							descriere = 1
					limba = "/".join(coduri)[:MAX_TEXT]
			audio.append([limba, fel, descriere])
	rec = {"a": audio[:MAX_PISTE], "d": dvb[:MAX_PISTE], "x": ttx[:MAX_PISTE], "tt": teletext, "hb": hbbtv, "s": "p"}
	return {"program": program, "pcr": pcr, "piste": rec, "ait": ait}


# ------------------------------------------------------------------ tracks from the kernel (running channel)

def pastreaza_asezarea(audio, vechi):
	"""Tracks read via kernel (type without channel layout) receive the layout held in the database for the same track: same language
	and same format, the k-th track of this type with the k-th from the database. A track that already has a layout, or without a
	pair in the database, remains as is. -> new list (audio does not change)."""
	if not audio or not vechi:
		return audio
	stiute = {}
	for p in vechi:
		if isinstance(p, (list, tuple)) and len(p) >= 2:
			cod, asezare = desparte_fel(p[1])
			stiute.setdefault((p[0], cod.upper()), []).append(asezare)
	rez, vazute = [], {}
	for p in audio:
		cod, asezare = desparte_fel(p[1])
		k = (p[0], cod.upper())
		i = vazute.get(k, 0)
		vazute[k] = i + 1
		lista = stiute.get(k, ())
		if not asezare and i < len(lista) and lista[i]:
			p = [p[0], fel_cu_asezare(cod, lista[i])] + list(p[2:])
		rez.append(p)
	return rez


def _pisteAudioStiute(info, info_const):
	"""Audio tracks held in the database for the running service (by sServiceref), or None. Memory only: database is
	already loaded when collection writes to it, and the view unpacks a single row."""
	if info is None:
		return None
	try:
		ref = _text(info.getInfoString(info_const.sServiceref))
	except Exception:
		return None
	k = _X.cheie_din_ref(ref) if ref else None
	if not k:
		return None
	try:
		rec = baza().inregistrare(k)
	except Exception as e:
		_jurnal("asezarea din baza: %s" % e)
		return None
	return (rec or {}).get("a")


def din_serviciu(service, info_const=None):
	"""Running service -> recording (via kernel), or None. Reads nothing from disk or demux: only what the kernel
	already has in memory (getProgramInfo, current program), so a few calls, under a millisecond. Channel layout (which
	the kernel does not provide) is taken from the base, for the same tracks (pastreaza_asezarea), and from the
	current program's EIT (asezarea_din_eit, which only uploads it)."""
	if service is None:
		return None
	if info_const is None:
		from enigma import iServiceInformation as info_const
	rec = {"s": "v"}
	program_stiut = False
	txt = -1
	info = None
	try:
		info = service.info()
		if info is not None:
			program_stiut = int(info.getInfo(info_const.sPMTPID)) > 0
			txt = int(info.getInfo(info_const.sTXTPID))
	except Exception:
		program_stiut = False
	audio = []
	try:
		piste = service.audioTracks()
		n = int(piste.getNumberOfTracks() or 0) if piste else 0
		for i in range(min(n, MAX_PISTE)):
			ti = piste.getTrackInfo(i)
			if ti is None:
				continue
			limba = ti.getLanguage()
			fel = _text(ti.getDescription()).strip().upper()[:MAX_TEXT]
			audio.append([cod_limba(limba), fel if fel != "???" else u"", 1 if este_descriere_audio(limba) else 0])
	except Exception as e:
		_jurnal("piste audio: %s" % e)
	dvb, ttx = [], []
	try:
		sub = service.subtitle()
		lista = (sub and sub.getSubtitleList()) or []
		for t in list(lista)[:2 * MAX_PISTE]:
			if not isinstance(t, (list, tuple)) or len(t) < 4:
				continue
			limba = t[4] if len(t) > 4 else u""
			surzi = 1 if len(t) > 5 and t[5] else 0
			if t[0] == 0:
				dvb.append([cod_limba(limba), surzi])
			elif t[0] == 1:
				ttx.append([cod_limba(limba), "%d%02x" % ((int(t[3]) & 7) or 8, int(t[2]) & 0xFF), surzi])
	except Exception as e:
		_jurnal("subtitrari: %s" % e)
	if audio:
		audio = pastreaza_asezarea(audio, _pisteAudioStiute(info, info_const))
		if info is not None:
			audio = asezarea_din_eit(audio, componente_eit(info, info_const))
	if program_stiut:
		rec.update({"a": audio, "d": dvb, "x": ttx, "tt": 1 if txt > 0 else 0})
		hb = _hb_din_nucleu(info, info_const)
		if hb is not None:
			rec["hb"] = hb
	else:
		# stream (gstreamer) or PMT not yet read: only what exists for sure
		if audio:
			rec["a"] = audio
		if dvb:
			rec["d"] = dvb
		if ttx:
			rec["x"] = ttx
	return curata(rec)


def _hb_din_nucleu(info, info_const):
	"""HbbTV from the AIT read by the kernel (Components/HdsHbbtv.hb_din_stare): 1, 0 or None (unknown: not written)."""
	try:
		try:
			from Components import HdsHbbtv as H
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			import HdsHbbtv as H
		return H.hb_din_stare(H.din_info(info, info_const))
	except Exception as e:
		_jurnal("HbbTV: %s" % e)
		return None


def demux_din_serviciu(service):
	"""The data demux number of the running service (getStreamingData, servicedvb.cpp 3125-3143), or None."""
	try:
		s = service.stream()
		d = s and s.getStreamingData()
	except Exception:
		return None
	if isinstance(d, dict):
		n = d.get("demux")
		if isinstance(n, int) and 0 <= n < 16:
			return n
	return None


def transponder_din_ref(ref):
	"""DVB channel reference (without path) -> (sid, ns, tsid, onid), or None."""
	parti = _text(ref).split(":")
	if len(parti) < 10 or (len(parti) > 10 and parti[10]):
		return None
	try:
		if int(parti[0]) != 1:
			return None
		sid, tsid, onid, ns = [int(p or "0", 16) for p in parti[3:7]]
	except ValueError:
		return None
	if not (sid and (tsid or onid or ns)):
		return None
	return sid, ns, tsid, onid


def cheie_program(program, ns, tsid, onid):
	"""Database key for a service found in the PAT (same as HdsIndexCanale.cheie_din_ref)."""
	return "%x:%x:%x:%x" % (program, ns, tsid, onid)


# ------------------------------------------------------------------ demux, read from Python

_dmx = Dmx()
DMX_STOP = _dmx.stop
DMX_SET_FILTER = _dmx.set_filter
DMX_SET_BUFFER_SIZE = _dmx.set_buffer_size
DMX_CHECK_CRC = 1
DMX_IMMEDIATE_START = 4


def structura_filtru(pid, tid, ext=None, timeout=0, flags=DMX_IMMEDIATE_START | DMX_CHECK_CRC):
	"""struct dmx_sct_filter_params (linux/dvb/dmx.h): pid, filter/mask/mode 16 bytes each, timeout, flags. Byte 0 =
	table_id, 1-2 = table_id_extension (like eDVBTableSpec in lib/dvb/esection.cpp 81-100)."""
	filtru, masca = bytearray(16), bytearray(16)
	filtru[0], masca[0] = tid & 0xFF, 0xFF
	if ext is not None:
		filtru[1], filtru[2] = (ext >> 8) & 0xFF, ext & 0xFF
		masca[1] = masca[2] = 0xFF
	return struct.pack("@H16s16s16sII", pid & 0x1FFF, bytes(filtru), bytes(masca), bytes(16), timeout, flags)


class DemuxLinux(object):
	"""/dev/dvb/adapterN/demuxM: our section filter, opened non-blocking, alongside kernel filters."""

	def __init__(self, adaptor=ADAPTOR):
		self.adaptor = adaptor

	def cale(self, demux):
		return "/dev/dvb/adapter%d/demux%d" % (self.adaptor, demux)

	def deschide(self, demux, pid, tid, ext=None):
		import fcntl
		fd = os.open(self.cale(demux), os.O_RDONLY | os.O_NONBLOCK)
		try:
			try:
				fcntl.ioctl(fd, DMX_SET_BUFFER_SIZE, 64 * 1024)
			except (IOError, OSError):
				pass
			fcntl.ioctl(fd, DMX_SET_FILTER, structura_filtru(pid, tid, ext))
		except Exception:
			os.close(fd)
			raise
		return fd

	def citeste(self, fd):
		"""Section bytes; None when there is nothing to read; b"" after memory fill (read again)."""
		try:
			return os.read(fd, 4096)
		except (IOError, OSError) as e:
			if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
				return None
			if e.errno == errno.EOVERFLOW:
				return b""
			raise

	def inchide(self, fd):
		try:
			import fcntl
			fcntl.ioctl(fd, DMX_STOP)
		except Exception:
			pass
		try:
			os.close(fd)
		except OSError:
			pass


def _ceasEnigma():
	from enigma import eTimer
	return eTimer()


def _notificatorEnigma(fd):
	"""Python eSocketNotifier (eBaseImpl, lib/base/ebase.cpp 610-760), or None: then read via timer."""
	try:
		from enigma import eSocketNotifier
		return eSocketNotifier(fd, 1)       # 1 = POLLIN
	except Exception:
		return None


class CititorTabel(object):
	"""A table (all its sections) from a PID, read non-blocking: eSocketNotifier, otherwise a 50 ms timer; at most
	`timp_ms`. Result (list of sections or None) arrives via la_gata, on the enigma2 thread. Only one filter open
	at a time; opreste() closes it immediately (on any channel change)."""
	SONDAJ_MS = 50

	def __init__(self, io=None, fabrica_ceas=None, fabrica_notificator=None):
		self.io = io or DemuxLinux()
		self.fabrica_ceas = fabrica_ceas or _ceasEnigma
		self.fabrica_notificator = fabrica_notificator if fabrica_notificator is not None else _notificatorEnigma
		self.fd = None
		self.notificator = None
		self.ceasSondaj = None
		self.ceasLimita = None
		self.la_gata = None

	def activ(self):
		return self.fd is not None

	def porneste(self, demux, pid, tid, ext, la_gata, timp_ms=2000):
		"""-> True if the filter opened (result arrives later), False if the demux cannot be used (then la_gata
		is not called)."""
		self.opreste()
		try:
			self.fd = self.io.deschide(demux, pid, tid, ext)
		except Exception as e:
			_jurnal("demux%s PID %d: %s" % (demux, pid, e))
			self.fd = None
			return False
		self.tid, self.ext, self.la_gata = tid, ext, la_gata
		self.sectiuni = {}
		self.notificator = self.fabrica_notificator(self.fd) if self.fabrica_notificator else None
		if self.notificator is not None:
			self.notificator.callback.append(self._date)
		else:
			self.ceasSondaj = self.fabrica_ceas()
			self.ceasSondaj.callback.append(self._date)
			self.ceasSondaj.start(self.SONDAJ_MS, False)
		self.ceasLimita = self.fabrica_ceas()
		self.ceasLimita.callback.append(self._expirat)
		self.ceasLimita.start(timp_ms, True)
		return True

	def _date(self, *argumente):
		if self.fd is None:
			return
		for _k in range(32):
			try:
				buf = self.io.citeste(self.fd)
			except Exception as e:
				_jurnal("citire: %s" % e)
				self._gata(None)
				return
			if buf is None:
				return
			s = sectiune(buf)
			if s is None:
				continue
			tid, ext, nr, ultim = antet_sectiune(s)
			if tid != self.tid or (self.ext is not None and ext != self.ext):
				continue
			self.sectiuni[nr] = s
			if all(k in self.sectiuni for k in range(ultim + 1)):
				self._gata([self.sectiuni[k] for k in range(ultim + 1)])
				return

	def _expirat(self):
		self._gata(None)

	def _gata(self, rezultat):
		cb = self.la_gata
		self._inchide()
		if cb is not None:
			cb(rezultat)

	def _inchide(self):
		self.la_gata = None
		# notifier stops BEFORE closing the descriptor (otherwise the enigma2 loop would track a closed fd)
		if self.notificator is not None:
			try:
				self.notificator.stop()
			except Exception:
				pass
			try:
				self.notificator.callback.remove(self._date)
			except Exception:
				pass
			self.notificator = None
		for ceas in (self.ceasSondaj, self.ceasLimita):
			if ceas is not None:
				try:
					ceas.stop()
				except Exception:
					pass
		self.ceasSondaj = self.ceasLimita = None
		if self.fd is not None:
			fd, self.fd = self.fd, None
			self.io.inchide(fd)

	def opreste(self):
		self._inchide()


class CititorTransponder(object):
	"""Transponder PAT, then each service's PMT, one by one (one filter open at a time).
	Result: {program number: record}, or None if PAT could not be read."""
	MAX_PROGRAME = 64
	PAT_MS = 3000
	PMT_MS = 2000

	def __init__(self, cititor=None):
		self.cititor = cititor or CititorTabel()
		self.la_gata = None
		self.coada = []

	def activ(self):
		return self.la_gata is not None

	def porneste(self, demux, la_gata, dorite=None):
		"""desired: program numbers read first (e.g., channels requested at "Update").
		-> True if PAT is being read (result arrives later via la_gata), False if the demux cannot be used:
		then la_gata is NOT called (like CititorTabel.porneste); otherwise "Update" would proceed twice and
		skip an unread channel."""
		self.opreste()
		self.demux, self.rezultat, self.dorite = demux, {}, set(dorite or ())
		self.la_gata = la_gata
		if not self.cititor.porneste(demux, 0x0000, 0x00, None, self._laPat, self.PAT_MS):
			self.la_gata = None
			return False
		return True

	def _laPat(self, sectiuni):
		if not sectiuni:
			self._gata(None)
			return
		programe = {}
		for s in sectiuni:
			pat = citeste_pat(s)
			if pat:
				programe.update(pat["programe"])
		ordine = sorted(programe.items(), key=lambda p: (p[0] not in self.dorite, p[0]))
		self.coada = ordine[:self.MAX_PROGRAME]
		self._urmatorul()

	def _urmatorul(self):
		if self.la_gata is None:
			return
		if not self.coada:
			self._gata(self.rezultat)
			return
		self.program, pid = self.coada.pop(0)
		self.pid_pmt = pid
		if not self.cititor.porneste(self.demux, pid, 0x02, self.program, self._laPmt, self.PMT_MS):
			self._gata(self.rezultat or None)

	def _laPmt(self, sectiuni):
		if sectiuni:
			pmt = citeste_pmt(sectiuni[0])
			if pmt and pmt["program"] == self.program:
				rec = dict(pmt["piste"])
				# database pmt group (BazaUnica.noteaza): PMT PID, PCR and AIT PID; the rest is known by viewing
				rec["pmt"] = [self.pid_pmt, pmt["pcr"], -1, -1, -1, pmt["ait"]]
				self.rezultat[self.program] = rec
		self._urmatorul()

	def _gata(self, rezultat):
		cb, self.la_gata = self.la_gata, None
		self.coada = []
		if cb is not None:
			cb(rezultat)

	def opreste(self):
		self.la_gata = None
		self.coada = []
		self.cititor.opreste()


# ------------------------------------------------------------------ collection switch (setting)
# Collection could start by itself at every boot and read the transponder's raw PMT from Python, without any stop. That
# is why it is a setting, on the receiver (Menu
# > Settings > Customization, date/setup.xml) and on the web (/search), with three levels:
#   "off" nothing is read automatically; "Update tracks" (MENU in search) continues to work; "channel" only the
#   watched channel, via the kernel (what enigma2 already knows from PMT: languages, subtitles, teletext); "transponder" also
#   the raw PMT of all channels on the transponder, read from Python directly from the demux (this is how HbbTV is also
#                  found); "(untested)": has never run on HiSilicon, and the receiver watchdog mentions a kernel lock in
#                  dvb_demux_release during scanning. That is why the default is "channel"; after testing on the receiver,
#                  it can be switched to "transponder".
CULEGERE_OPRITA, CULEGERE_CANAL, CULEGERE_TRANSPONDER = "oprita", "canal", "transponder"
CULEGERI = (CULEGERE_OPRITA, CULEGERE_CANAL, CULEGERE_TRANSPONDER)
CULEGERE_IMPLICITA = CULEGERE_CANAL


def textCulegeri():
	"""Setting choices, [(value, currently translated text)], for the web page; on TV the same texts come from
	alegeriCulegere(), translated by ConfigSelection on display."""
	return [(CULEGERE_OPRITA, _("Oprită")), (CULEGERE_CANAL, _("Numai canalul privit")),
		(CULEGERE_TRANSPONDER, _("Tot transponderul"))]


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect."""
	return text


def alegeriCulegere():
	"""Setting choices as untranslated msgids: setting is done from InitUsageConfig, before the chosen language, and
	ConfigSelection translates the descriptions on display (getText, getMulti). Same Romanian texts as textCulegeri(),
	without status signs (Components/HdsStareMeniu.py: status is not shown)."""
	return [(CULEGERE_OPRITA, N_("Oprită")), (CULEGERE_CANAL, N_("Numai canalul privit")),
		(CULEGERE_TRANSPONDER, N_("Tot transponderul"))]


def initConfig():
	"""config.usage.hds_culegere_piste (from UsageConfig, so the setup.xml row finds it); can be called any number
	of times."""
	from Components.config import config, ConfigSelection, ConfigSubsection
	if "usage" not in config.content.items:
		config.usage = ConfigSubsection()
	u = config.usage
	if "hds_culegere_piste" not in u.content.items:
		u.hds_culegere_piste = ConfigSelection(choices=alegeriCulegere(), default=CULEGERE_IMPLICITA)
	return u.hds_culegere_piste


def culegere():
	"""Current step; in case of any trouble (no config, unknown value) the default one."""
	try:
		valoare = initConfig().value
	except Exception:
		return CULEGERE_IMPLICITA
	return valoare if valoare in CULEGERI else CULEGERE_IMPLICITA


def seteaza_culegere(valoare):
	"""From web: set and save step. Returns False (no change) for an unknown value."""
	if valoare not in CULEGERI:
		return False
	element = initConfig()
	element.value = valoare
	element.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("salvarea setarii culegerii: %s" % e)
	return True


# ------------------------------------------------------------------ collection on viewing

class Culegator(object):
	"""Started once (Screens/HdsCautareCanale.porneste_masuratori). On zap it does nothing except stopping an ongoing
	read: tracks are read 2.5 s after the last evUpdatedInfo (arrives several times on a zap), then, in the background,
	the raw transponder PMT (once every 12 hours per transponder). Disk write: at most once every 30 s. What is read
	is decided by the setting (culegere(); `mod` replaces it in probe): nothing, only the watched channel, or the
	transponder as well."""
	LINISTE_MS = 2500
	SCRIERE_MS = 30000
	TRANSPONDER_S = 12 * 3600

	def __init__(self, nav, baza_=None, fabrica_ceas=None, cititor=None, evenimente=None, info_const=None, ceasornic=None,
			mod=None):
		if evenimente is None:
			from enigma import iPlayableService as evenimente
		self.ev = evenimente
		self.info_const = info_const
		self.nav = nav
		self.baza = baza_ if baza_ is not None else baza()
		fabrica = fabrica_ceas or _ceasEnigma
		self.ceas = fabrica()
		self.ceas.callback.append(self._citeste)
		self.ceasScriere = fabrica()
		self.ceasScriere.callback.append(self._scrie)
		self.cititor = cititor if cititor is not None else CititorTransponder()
		self.ceasornic = ceasornic or time.time
		self.tp_citite = {}
		self.pauza = False
		self.citiri = 0
		self.mod = mod or culegere
		nav.event.append(self._eveniment)
		if mod is None:
			try:
				initConfig().addNotifier(self.laSchimbareSetare, initial_call=False)
			except Exception as e:
				_jurnal("setarea culegerii: %s" % e)

	def laSchimbareSetare(self, *argumente):
		"""Setting changed while interface is running: an ongoing raw read is stopped if no longer allowed."""
		mod = self.mod()
		if mod != CULEGERE_TRANSPONDER:
			self.cititor.opreste()
		if mod == CULEGERE_OPRITA:
			self.ceas.stop()

	def _eveniment(self, ev):
		if ev in (self.ev.evStart, self.ev.evEnd):
			self.ceas.stop()
			self.cititor.opreste()
		elif ev == self.ev.evUpdatedInfo and not self.pauza and self.mod() != CULEGERE_OPRITA:
			self.ceas.start(self.LINISTE_MS, True)

	def _citeste(self):
		if self.pauza:
			return
		mod = self.mod()
		if mod == CULEGERE_OPRITA:
			return
		try:
			ref = self.nav.getCurrentlyPlayingServiceReference()
			service = self.nav.getCurrentService()
			text = ref.toString() if ref is not None else ""
			cheie = _X.cheie_din_ref(text)
			if not cheie or service is None:
				return
			self.citiri += 1
			rec = din_serviciu(service, self.info_const)
			if rec is not None and self.baza.noteaza(cheie, rec, self.ceasornic(), "v"):
				self._programeazaScrierea()
			if mod != CULEGERE_TRANSPONDER:
				return                      # "only the watched channel": without raw read from demux
			self._citesteTransponder(text, service)
		except Exception as e:
			_jurnal("culegere: %s" % e)

	def _citesteTransponder(self, text, service):
		"""Raw PMT of the `text` channel's transponder, in the background, at most once every TRANSPONDER_S
		("transponder" step; also used by unified collection, Components/HdsCulegereCanale.py)."""
		tp = transponder_din_ref(text)
		if tp is None:
			return
		sid, ns, tsid, onid = tp
		acum = self.ceasornic()
		if self.cititor.activ() or acum - self.tp_citite.get((ns, tsid, onid), 0) < self.TRANSPONDER_S:
			return
		demux = demux_din_serviciu(service)
		if demux is None:
			return
		if not self.cititor.porneste(demux, lambda r: self._laTransponder((ns, tsid, onid), sid, r), (sid,)):
			# demux does not open (driver refuses filter): again only after TRANSPONDER_S, not on every zap
			self.tp_citite[(ns, tsid, onid)] = acum

	def _laTransponder(self, tp, sid, rezultat):
		if rezultat is None:
			return
		ns, tsid, onid = tp
		self.tp_citite[tp] = self.ceasornic()
		schimbat = False
		for program, rec in rezultat.items():
			schimbat |= self.baza.noteaza(cheie_program(program, ns, tsid, onid), rec, self.ceasornic(), "p")
		_jurnal("transponderul %x:%x:%x: %d servicii citite" % (ns, tsid, onid, len(rezultat)))
		if schimbat:
			self._programeazaScrierea()

	def _programeazaScrierea(self):
		if not self.ceasScriere.isActive():
			self.ceasScriere.start(self.SCRIERE_MS, True)

	def _scrie(self):
		try:
			self.baza.salveaza()
		except Exception as e:
			_jurnal("scriere: %s" % e)

	def opreste_pentru(self, pauza):
		""""Update" has its own reader: the collector waits while it runs."""
		self.pauza = bool(pauza)
		if self.pauza:
			self.ceas.stop()
			self.cititor.opreste()


# ------------------------------------------------------------------ "Update": channel pass

def are_motor(nm=None):
	"""Satellite tuner with motor (rotor satellite list is not empty, as in Screens/ScanerSatelit.py are_motor)."""
	try:
		if nm is None:
			from Components.NimManager import nimmanager as nm
		for slot in range(len(nm.nim_slots)):
			try:
				if nm.getRotorSatListForNim(slot):
					return True
			except Exception:
				continue
	except Exception:
		return False
	return False


class Grup(object):
	"""Requested channels from a transponder."""
	__slots__ = ("tp", "poz", "canale")

	def __init__(self, tp, poz):
		self.tp, self.poz, self.canale = tp, poz, []


def _ordinePoz(poz):
	if isinstance(poz, int):
		return (0, -(poz if poz <= 1800 else poz - 3600))
	return (1, str(poz))


def transpondere_din_canale(canale):
	"""Channels (objects with .ref, .poz) -> groups on transponders, from east to west, so the motor moves slightly. Streams
	(references with path) are not included: they have no PMT to read."""
	grupuri = {}
	for c in canale:
		tp = transponder_din_ref(getattr(c, "ref", ""))
		if tp is None:
			continue
		cheie = tp[1:]
		g = grupuri.get(cheie)
		if g is None:
			g = grupuri[cheie] = Grup(cheie, getattr(c, "poz", None))
		g.canale.append(c)
	return sorted(grupuri.values(), key=lambda g: (_ordinePoz(g.poz), g.tp))


# translated plurals (ngettext taken from the translation installed by enigma2, with the Romanian rule for untranslated
# texts); short name, so xgettext finds the calls (keyword ngettext)
ngettext = _X.ngettext


SECUNDE_PE_TRANSPONDER = 6
SECUNDE_PE_POZITIE_MOTOR = 40


# Estimation by real time (0.3.0; before, 6 s per transponder and 40 s per position, regardless of duration):
# each pass measures how long a transponder took on the same position (from the start of the first channel to moving
# on, with PMTs, waits and transponders without signal) and how long the first transponder took after an antenna
# move. Sums and their count are in the resume state ("masurat" key), added over passes; over MASURAT_MAX_N measurements
# of a type, sums are reduced similarly, so old measurements weigh less and less (different antenna, different
# motor). Without measurements, the above values remain.
MASURAT_MAX_N = 300
_CHEI_MASURAT = ("tp_s", "tp_n", "poz_s", "poz_n")


def masurat_din_stare(stare):
	"""Measurements from resume state: {"tp_s", "tp_n", "poz_s", "poz_n"} (seconds, count), or None."""
	m = stare.get("masurat") if isinstance(stare, dict) else None
	if not isinstance(m, dict):
		return None
	rez = {}
	for k in _CHEI_MASURAT:
		v = m.get(k, 0)
		if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or not 0 <= v < 1e9:
			return None
		rez[k] = float(v) if k.endswith("_s") else int(v)
	return rez


def aduna_masurat(a, b):
	"""Two sets of added measurements, with the MASURAT_MAX_N ceiling for each type."""
	rez = {}
	for fel in ("tp", "poz"):
		s = float((a or {}).get(fel + "_s", 0)) + float((b or {}).get(fel + "_s", 0))
		n = int((a or {}).get(fel + "_n", 0)) + int((b or {}).get(fel + "_n", 0))
		if n > MASURAT_MAX_N:
			s, n = s * MASURAT_MAX_N / n, MASURAT_MAX_N
		rez[fel + "_s"], rez[fel + "_n"] = round(s, 1), n
	return rez


def timpi_masurati(masurat=None, citeste=True):
	"""-> (seconds per transponder, extra seconds on new antenna position). From measurements where they exist (from
	resume state on disk, if not given and citeste=True), otherwise default values."""
	if masurat is None and citeste:
		masurat = masurat_din_stare(citeste_stare())
	m = masurat or {}
	s_tp = float(SECUNDE_PE_TRANSPONDER)
	if m.get("tp_n", 0) > 0:
		s_tp = max(1.0, m["tp_s"] / m["tp_n"])
	s_poz = float(SECUNDE_PE_POZITIE_MOTOR)
	if m.get("poz_n", 0) > 0:
		s_poz = max(0.0, m["poz_s"] / m["poz_n"] - s_tp)
	return s_tp, s_poz


def mutari(grupuri, de_la=None):
	"""How many times the antenna moves passing through groups, in order, starting from the de_la position (None = unknown)."""
	n, poz = 0, de_la
	for g in grupuri:
		if g.poz != poz:
			n += 1
			poz = g.poz
	return n


def secunde_rotiri(grupuri, de_la=None, s_poz=None, masurat_poz=False):
	"""Extra seconds on the first transponder after each antenna move, passing through groups in order from the de_la
	position (None = unknown). With measurements (masurat_poz): measured average, per position, as before. Without
	measurements: on each move, time by learned motor speed (Components/HdsTimpCautare.secundeMutare, from
	Components/HdsMotorViteza.py) and SECUNDE_PE_POZITIE_MOTOR only when the departure is unknown or cannot be calculated."""
	if masurat_poz:
		return float(s_poz) * len(set(g.poz for g in grupuri if isinstance(g.poz, int)))
	try:
		from Components import HdsTimpCautare
	except ImportError:
		try:
			import HdsTimpCautare
		except ImportError:
			HdsTimpCautare = None
	total, poz = 0.0, de_la
	# motor model taken once (HdsTimpCautare also keeps it for a few tens of seconds: stare() is requested often)
	model = HdsTimpCautare.modelMotor() if HdsTimpCautare is not None else None
	for g in grupuri:
		# cable and terrestrial do not move the antenna: no rotation time, no other departure position
		if g.poz == poz or not isinstance(g.poz, int):
			continue
		s = None
		if model is not None and isinstance(poz, int) and isinstance(g.poz, int):
			s = HdsTimpCautare.secundeMutare(poz, g.poz, model)
		total += s if s is not None else float(SECUNDE_PE_POZITIE_MOTOR)
		poz = g.poz
	return total


def durata_estimata(grupuri, motor=False, masurat=None, de_la=None):
	if masurat is None:
		masurat = masurat_din_stare(citeste_stare())
	s_tp, s_poz = timpi_masurati(masurat, citeste=False)
	secunde = s_tp * len(grupuri)
	if motor:
		secunde += secunde_rotiri(grupuri, de_la, s_poz, (masurat or {}).get("poz_n", 0) > 0)
	return int(round(secunde))


def pozitii_de_mutat(grupuri, de_la=None):
	"""Positions towards which the pass through groups, in order, sends the antenna move command, starting from de_la
	(position known by receiver; None = unknown, so the first position also receives the command); each once."""
	rez, poz = [], de_la
	for g in grupuri:
		if not isinstance(g.poz, int):
			continue           # cable and terrestrial: no antenna move command
		if g.poz != poz:
			if g.poz not in rez:
				rez.append(g.poz)
			poz = g.poz
	return rez


def _pozitiaAntenei():
	"""Antenna position held by kernel (tenths), or None (unknown; on PC, without enigma, always None)."""
	try:
		return MotorReceptor().pozitie()
	except Exception:
		return None


_NESTIUT = object()


def text_confirmare(grupuri, motor=False, de_la=_NESTIUT, intrebare=True):
	"""Question before "Update" (screen and web page). With motor, only what is certain: towards which positions
	the move command is sent (not "will rotate" towards the position the receiver thinks the antenna is at), or that
	none is sent. de_la: antenna position (default the one held by kernel). intrebare=False: same plan as info row, without
	"Continue?" (on motor the pass starts directly, ANT0712A)."""
	canale = sum(len(g.canale) for g in grupuri)
	if motor:
		de_la = _pozitiaAntenei() if de_la is _NESTIUT else de_la
	minute = max(1, (durata_estimata(grupuri, motor, de_la=None if de_la is _NESTIUT else de_la) + 59) // 60)
	text = _("Se trece prin %s (%s); durează cam %s. Imaginea se schimbă pe rând, apoi revine la canalul de acum.") % (
		ngettext("%d transponder", "%d transpondere", len(grupuri)) % len(grupuri), _X.text_numar(canale),
		ngettext("%d minut", "%d minute", minute) % minute)
	if motor:
		pozitii = pozitii_de_mutat(grupuri, de_la)
		if pozitii:
			text += u" " + _("Antena are motor și va primi pe rând comanda de mutare spre %s: %s.") % (
				ngettext("%d poziție", "%d poziții", len(pozitii)) % len(pozitii),
				u", ".join(_X.text_pozitie(p) for p in pozitii[:8]) + (u", …" if len(pozitii) > 8 else u""))
		else:
			text += u" " + _("Nu se trimite nicio comandă de mutare a antenei.")
	return text + u" " + _("Continui?") if intrebare else text


def _istoricSemnal():
	try:
		from Components import HdsIstoricSemnal as I
	except ImportError:
		try:
			import HdsIstoricSemnal as I
		except ImportError:
			return None
	return I


def pozitii_neprinse(grupuri, ist=None, org=None):
	"""Satellite positions from groups brought from another list (import, default lists) on which this receiver has
	never received a signal (Components/HdsIstoricSemnal.aduse_fara_semnal), in the order of groups. Empty list
	when nothing is known: positions scanned here or with unknown origin are not asked."""
	I = _istoricSemnal()
	if I is None:
		return []
	pozitii = []
	for g in grupuri:
		if isinstance(g.poz, int) and not isinstance(g.poz, bool) and g.poz not in pozitii:
			pozitii.append(g.poz)
	try:
		aduse = I.aduse_fara_semnal(pozitii, ist, org)
	except Exception:
		return []
	return [p for p in pozitii if p in aduse]


def fara_pozitii(grupuri, pozitii):
	"""Groups without those on the given positions."""
	pozitii = set(pozitii or ())
	return [g for g in grupuri if g.poz not in pozitii]


def text_intrebare_neprinse(neprinse):
	"""Question on TV, before the usual one: try positions with no signal ever?"""
	I = _istoricSemnal()
	inceput = I.text_neprinse(neprinse) + u" " if I is not None else u""
	return inceput + _("Le încerc și pe ele?")


def text_neprinse(neprinse, fara, motor=False, intrebare=True):
	"""Question before Update when some positions never caught a signal (screen and web page): positions, then
	the plan without them (duration, move commands). intrebare=False: plan without "Continue?" (on motor only
	the choice of unreached positions remains, as on TV, ANT0712A)."""
	I = _istoricSemnal()
	inceput = I.text_neprinse(neprinse) + u" " if I is not None else u""
	return inceput + _("Fără ele:") + u" " + text_confirmare(fara, motor, intrebare=intrebare)


def _monoton():
	return getattr(time, "monotonic", time.time)()


def text_frecventa(tp):
	"""Channel transponder, as given by lamedb (Canal.tp: '11538 H' on satellite, '346 MHz' on cable and terrestrial)
	-> '11,538 GHz' (menu language decimal separator, Components/HdsGrade.py) or '346 MHz'; u"" when unknown."""
	parti = (tp or u"").split()
	if not parti or not parti[0].isdigit() or int(parti[0]) <= 0:
		return u""
	if len(parti) > 1 and parti[1] == u"MHz":
		return u"%s MHz" % parti[0]
	try:
		try:
			from Components.HdsGrade import numar
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			from HdsGrade import numar
		text = numar(int(parti[0]) / 1000.0, 3)
	except Exception:
		text = u""
	return u"%s GHz" % (text or u"%.3f" % (int(parti[0]) / 1000.0))


def text_asteptare_semnal(stare):
	"""After antenna rotation, while the tuner has not yet caught a signal: 'Waiting for signal on 11,538 GHz (23 s remaining)';
	seconds are those remaining until switching to the next transponder. u"" when not waiting for signal."""
	if not stare.get("astept_semnal"):
		return u""
	ramas = max(0, int(stare.get("semnal_ramas_s") or 0))
	frecventa = stare.get("frecventa") or u""
	if frecventa:
		return _("Aștept semnal pe %s (încă %d s)") % (frecventa, ramas)
	return _("Aștept semnal (încă %d s)") % ramas


# ------------------------------------------------------------------ "Update": state for resume Finished
# transponders are kept in a small file, written atomically at 10 minutes (only with something new), at shutdown and
# at the end, AFTER the track base; it only includes transponders whose tracks are already on disk. A stopped or
# interrupted pass (crash, reboot) in the last 24 hours can be continued: its transponders are skipped.

CALE_STARE = "/etc/enigma2/hds-actualizare-piste.json"
FEL_STARE = "hds-actualizare-piste"
MAX_STARE = 256 * 1024
MAX_FACUTE = 20000
RELUARE_MAX_S = 24 * 3600
GATA = "gata"
OPRIT = "oprit"


def cheie_tp(tp):
	"""Group.tp (namespace, tsid, onid) -> "ns:tsid:onid" in hex, transponder key in resume state."""
	return "%x:%x:%x" % tuple(tp)


def citeste_stare(cale=None):
	"""Status of the last pass, or None (missing, broken, too large, other type)."""
	cale = cale or CALE_STARE
	try:
		with open(cale, "rb") as f:
			date = f.read(MAX_STARE + 1)
	except (IOError, OSError):
		return None
	if len(date) > MAX_STARE:
		return None
	try:
		d = json.loads(date.decode("utf-8"))
	except (ValueError, UnicodeDecodeError, RecursionError):
		return None
	if not isinstance(d, dict) or d.get("fel") != FEL_STARE or d.get("v") != 1:
		return None
	return d


def scrie_stare(d, cale=None):
	"""Atomic: .nou, fsync, os.replace; ASCII only (on receiver Python runs with ASCII locale). Do not throw;
	-> True if written."""
	cale = cale or CALE_STARE
	nou = cale + ".nou"
	try:
		date = json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
		with open(nou, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
		return True
	except Exception as e:
		_jurnal("starea actualizarii nu s-a putut scrie: %s" % e)
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def reluare(grupuri, stare, acum=None):
	"""Pass from `stare`, stopped or interrupted in the last RELUARE_MAX_S, can be continued over `grupuri`:
	-> (remaining groups, how many of `grupuri` are done, done keys) or None (nothing to resume: no
	status, finished, too old, no common transponder or all done)."""
	if not isinstance(stare, dict) or stare.get("motiv") == GATA:
		return None
	try:
		actualizat = float(stare.get("actualizat") or 0)
	except (TypeError, ValueError):
		return None
	acum = time.time() if acum is None else acum
	if not 0 <= acum - actualizat <= RELUARE_MAX_S:
		return None
	lista = stare.get("facute")
	facute = set(k for k in lista if isinstance(k, str)) if isinstance(lista, list) else set()
	ramase = [g for g in grupuri if cheie_tp(g.tp) not in facute]
	n = len(grupuri) - len(ramase)
	if not n or not ramase:
		return None
	return ramase, n, facute


def text_reluare(facute, total):
	"""Question before a new "Update" when the previous one did not finish (screen and web page)."""
	return _("Ultima actualizare a pistelor s-a oprit la transponderul %d din %d. Continui de unde a rămas?") % (
		min(facute + 1, total), total)


class MotorReceptor(object):
	"""What the receiver says about the motorized antenna, for "Update" (late imports; on PC, without enigma, everything
	is None and prediction remains): position held by kernel, moving or stopped (sec.cpp: hdsRotorMovingSlot,
	hdsRotorStoppedMs) and how long a move would take (speed model from Components/HdsCulegereTotala.py and HdsMotorViteza)."""

	def __init__(self):
		self.slot = None

	def _nucleu(self):
		try:
			from Components import HdsMotorTuner as T
			return T.controlSec(), T
		except Exception:
			return None, None

	def _sloturi(self, T):
		try:
			return [slot for slot, _nume in T.tunereCuMotor()]
		except Exception:
			return []

	def pozitie(self):
		"""Antenna position held by kernel (tenths, like Grup.poz), or None."""
		sec, T = self._nucleu()
		if sec is None:
			return None
		for slot in self._sloturi(T):
			try:
				p = int(sec.hdsKnownRotorPosition(slot))
			except Exception:
				continue
			if 0 <= p < 3600:
				return p
		return None

	def stare(self):
		"""{"merge": True / False / None, "oprit_de_s": seconds since the last move stopped (None = moving or
		unknown)}."""
		rez = {"merge": None, "oprit_de_s": None}
		sec, T = self._nucleu()
		if sec is None:
			return rez
		try:
			slot = int(sec.hdsRotorMovingSlot())
		except Exception:
			return rez
		rez["merge"] = slot >= 0
		if slot >= 0:
			self.slot = slot
			return rez
		sloturi = [self.slot] if self.slot is not None else self._sloturi(T)[:1]
		for s in sloturi:
			try:
				ms = int(sec.hdsRotorStoppedMs(s))
			except Exception:
				continue
			if ms >= 0:
				rez["oprit_de_s"] = ms / 1000.0
		return rez

	def secunde(self, de_la, la):
		"""How long an antenna move between two positions (tenths) would take, by the learned motor model; None = unknown."""
		if de_la is None or la is None:
			return None
		try:
			try:
				from Components import HdsCulegereTotala as C
			except ImportError:
				import HdsCulegereTotala as C
			return float(C.secunde_mutare(de_la, la, C.Receptor(None).model_motor()))
		except Exception as e:
			_jurnal("durata mutarii: %s" % e)
			return None


def _paznic(lucru, da):
	"""HDSatelit: while "Update tracks" is running (transponder by transponder, maybe with
	motor), the receiver watchdog does not restart the interface ("busy" sign from Components/HdsPaznic.py). Never
	throw; PC probes, without the HdsPaznic module, proceed."""
	try:
		from Components import HdsPaznic
	except ImportError:
		return
	cheie = "piste-%d" % id(lucru)
	if da:
		HdsPaznic.ocupat(cheie, HdsPaznic.MOTIV_PISTE, HdsPaznic.DURATA_PISTE_S)
	else:
		HdsPaznic.liber(cheie)


def _paznicDinNou(lucru):
	"""Pass "busy" sign taken again from the start: HdsPaznic removes a sign older than 6 hours even if
	renewed with the same key (start keeps the beginning), and a pass with the motor through many positions can
	take longer."""
	_paznic(lucru, False)
	_paznic(lucru, True)


class Actualizare(object):
	"""Transponder pass: on each, ONE channel is started (unprotected), then all PMTs are read (CititorTransponder).
	Without a known demux, it cycles through the requested channels and takes what the kernel gives. At the end (or at opreste())
	it returns to the previous channel and the database is written on the spot, then the resume status.

	nav: session.nav (playService, getCurrentService, getCurrentlyPlayingServiceReference, event);
	fa_ref: text -> eServiceReference; protejat: ref (text) -> True if under parental control;
	la_pas(stare) and la_sfarsit(stare): stare = self.stare();
	motor_info: MotorReceptor (or a fake one in probes); monoton: deadline clock (seconds);
	facute: transponder keys finished in a resumed pass (remain in status); inainte: how many transponders
	from the full plan were done then (the "Transponder N of M" count continues); cale_stare: resume file.

	Waiting on a transponder: PMT arrived (evUpdatedInfo, then LINISTE_MS) moves on immediately. On the same position the
	deadline is ASTEPTARE_MS. After an antenna move (not fixed 2 minutes, blind): the deadline is the end of the move (told
	by kernel; without it, predicted from degrees and speed) plus SEMNAL_DUPA_MOTOR_MS for signal; as long as the kernel says
	the motor is running, the deadline moves; a lock caught after the move shortens it to ASTEPTARE_MS for PMT; the ceiling is
	MOTOR_MAX_MS plus the signal.

	In stare(), "rotire" is true only when the kernel says the motor is running (proof); prediction from degrees and speed only
	holds the deadline. Without proof, what is known for sure is said: waiting for signal, with remaining seconds.

	A satellite position that gives no lock in this pass: after PRAG_FARA_SEMNAL of its transponders in a row without a lock
	(measured at deadline, not assumed), the rest of its transponders are left; their channels are counted separately
	(sarite_fara_semnal) and the position is stated at the end (text_rezultat)."""
	LINISTE_MS = 1000
	ASTEPTARE_MS = 10000
	SEMNAL_DUPA_MOTOR_MS = 30000
	TIC_MS = 1000
	MOTOR_MAX_MS = 360000           # longest move (slowest motor assumed by kernel, HdsPaznic.DURATA_MOTOR_S)
	MOTOR_NECUNOSCUT_MS = 60000     # departure position unknown: half of a trip from one end to the other
	SCRIERE_MS = 600000             # database and resume status on the way: every 10 minutes, only with something new
	PAZNIC_REINNOIRE_MS = 3600000
	# a satellite position that gave no lock in the current pass: after so many transponders in a row without a lock, the
	# rest of it is left (a list brought from elsewhere may have positions the antenna cannot reach; each of their transponders
	# would wait in vain)
	PRAG_FARA_SEMNAL = 5
	# a position on which the receiver never caught a signal (Components/HdsIstoricSemnal.py), tried at the user's
	# request: left sooner
	PRAG_NEPRINSA = 2

	def __init__(self, nav, grupuri, baza_=None, cititor=None, fabrica_ceas=None, fa_ref=None, protejat=None,
			motor=False, evenimente=None, info_const=None, la_pas=None, la_sfarsit=None, ceasornic=None,
			motor_info=None, monoton=None, facute=None, inainte=0, cale_stare=None, neprinse=None, lasate=None):
		if evenimente is None:
			from enigma import iPlayableService as evenimente
		if fa_ref is None:
			from enigma import eServiceReference as fa_ref
		self.ev = evenimente
		self.info_const = info_const
		self.nav = nav
		self.grupuri = list(grupuri)
		self.baza = baza_ if baza_ is not None else baza()
		self.cititor = cititor if cititor is not None else CititorTransponder()
		fabrica = fabrica_ceas or _ceasEnigma
		self.ceasLimita = fabrica()
		self.ceasLimita.callback.append(self._limita)
		self.ceasLiniste = fabrica()
		self.ceasLiniste.callback.append(self._peCanal)
		self.fa_ref = fa_ref
		self.protejat = protejat or (lambda ref: False)
		self.motor = motor
		self.motor_info = motor_info if motor_info is not None else (MotorReceptor() if motor else None)
		self.monoton = monoton or _monoton
		self.la_pas = la_pas
		self.la_sfarsit = la_sfarsit
		self.ceasornic = ceasornic or time.time
		self.cale_stare = cale_stare
		self.i = -1
		self.canal = None
		self.pozAnterioara = None
		self.asteptare = False
		self.gata = False
		self.oprit = False
		self.original = None
		self.citite = set()
		self.fara_semnal = 0
		self.sarite = 0
		self.pe_canale = []          # channels to be read one by one (when raw PMT does not work)
		self._peRand = None          # the group (index) being read while waiting
		# on the started channel (monotonic clock)
		self.t0 = 0.0
		self.termen = 0.0
		self.mutare = False          # started channel is on another position: antenna moves
		self.rotire = False          # antenna still rotating (kernel says so, or prediction without kernel)
		self.rotire_vazuta = False   # at the last step the kernel said the motor is running: only proof for "rotating"
		self.sfarsit_prezis = 0.0
		self.t_semnal = None         # when the lock was seen caught after the move
		self.asteptare_aratata = False   # last announced state was 'waiting for signal'
		# resume
		self.inainte = max(0, int(inainte or 0))
		self.facute = set(facute or ())
		self.facute_scrise = set(self.facute)
		self.inceput = int(time.time())
		self.ultima_scriere = 0.0
		self.paznic_la = 0.0
		# real time (estimation): measurements of previous passes, from disk status, and current one
		self.masurat_vechi = masurat_din_stare(citeste_stare(cale_stare))
		self.masurat = {"tp_s": 0.0, "tp_n": 0, "poz_s": 0.0, "poz_n": 0}
		self.t_grup = None           # when the first channel of the current group was started (monotonic clock)
		self.grup_mutat = False      # for the current group the antenna
		# moved "Skip this satellite" key
		self.sarite_pozitie = 0      # channels left at user's request
		self.pozitii_sarite = []     # positions left (their text)
		self._sarit = False          # current group finished by skipping (not measured) positions
		# without signal (PRAG_FARA_SEMNAL): position counted, its transponders in a row without lock, if it gave any
		# lock in the current pass; channels and positions left this way
		self.poz_numarata = None
		self.fara_acord_la_rand = 0
		self.acord_pe_pozitie = False
		self.sarite_fara_semnal = 0
		self.pozitii_fara_semnal = []
		# signal history: never-reached positions tried (lower threshold) and those left before starting
		self.neprinse = set(neprinse or ())
		self.pozitii_neprinse_goale = []
		self.pozitii_lasate = [_X.text_pozitie(p) or u"?" for p in (lasate or ())]

	def stare(self):
		total = len(self.grupuri)
		g = self.grupuri[self.i] if 0 <= self.i < total else None
		return {
			"activ": not self.gata,
			"oprit": self.oprit,
			"pas": self.inainte + max(0, min(self.i + 1, total)),
			"total": self.inainte + total,
			"canal": getattr(self.canal, "nume", u"") if self.canal is not None else u"",
			"pozitie": _X.text_pozitie(g.poz) if g is not None else u"",
			"citite": len(self.citite),
			"fara_semnal": self.fara_semnal,
			"sarite": self.sarite,
			# "Antenna is rotating" only with proof: kernel said at the last step that the motor is running
			"rotire": bool(self.rotire_vazuta and self.asteptare and not self.gata),
			"sarite_pozitie": self.sarite_pozitie,
			"pozitii_sarite": list(self.pozitii_sarite),
			"sarite_fara_semnal": self.sarite_fara_semnal,
			"pozitii_fara_semnal": list(self.pozitii_fara_semnal),
			"pozitii_neprinse_goale": list(self.pozitii_neprinse_goale),
			"pozitii_lasate": list(self.pozitii_lasate),
			"poate_sari": bool(g is not None and not self.gata and not self.oprit),
			"satelit": bool(g is not None and isinstance(g.poz, int)),
			"ramas_s": self.ramas_s(),
			# after rotation, how long to wait for signal (text_asteptare_semnal): frequency and remaining seconds
			"astept_semnal": self.astept_semnal(),
			"semnal_ramas_s": self.semnal_ramas_s(),
			"frecventa": text_frecventa(getattr(self.canal, "tp", u"")) if self.canal is not None else u"",
		}

	def astept_semnal(self):
		"""After antenna move command, while kernel does not say motor is running, and tuner has not yet caught
		signal: wait until deadline (includes predicted move, when kernel says nothing), then transponder switches
		to 'no signal'."""
		return bool(self.asteptare and self.mutare and not self.rotire_vazuta and self.t_semnal is None and not self.gata
			and not self.oprit)

	def semnal_ramas_s(self):
		"""Remaining seconds of signal wait (rounded up), or None when not waiting for signal."""
		if not self.astept_semnal():
			return None
		return int(max(0.0, self.termen - self.monoton()) + 0.999)

	def masurat_total(self):
		"""Previous pass measurements added to current ones (written to state)."""
		return aduna_masurat(self.masurat_vechi, self.masurat)

	def ramas_s(self):
		"""Remaining time in seconds based on measured times (including this pass): remaining groups, antenna moves between
		them, and the remainder of the current group."""
		total = len(self.grupuri)
		if self.gata or not 0 <= self.i < total:
			return 0
		masurat = self.masurat_total()
		s_tp, s_poz = timpi_masurati(masurat, citeste=False)
		g = self.grupuri[self.i]
		rest = self.grupuri[self.i + 1:]
		secunde = s_tp * (len(rest) + 1)
		if self.motor:
			if masurat.get("poz_n", 0) > 0:
				secunde += s_poz * mutari(rest, g.poz)
			else:
				# No measurements: each move based on learned motor speed (degrees/speed).
				secunde += secunde_rotiri(rest, g.poz)
			if self.grup_mutat and self.asteptare and self.rotire:
				secunde += max(0.0, self.sfarsit_prezis - self.monoton())
		if self.t_grup is not None:
			secunde -= min(s_tp, max(0.0, self.monoton() - self.t_grup))
		return max(0, int(round(secunde)))

	def sari_pozitia(self):
		"""Skip this satellite key: remaining transponders on current position are skipped (channels counted
		as skipped by user and marked as done to avoid re-scanning), and the pass moves to the next
		position (or ends if none left). -> text of skipped position, or None (nothing in progress)."""
		total = len(self.grupuri)
		if self.gata or self.oprit or not 0 <= self.i < total:
			return None
		g = self.grupuri[self.i]
		n = len([c for c in g.canale if c.cheie_mas not in self.citite]) + self._lasaRestulPozitiei()
		self.sarite_pozitie += n
		text = _X.text_pozitie(g.poz) or u"?"
		if text not in self.pozitii_sarite:
			self.pozitii_sarite.append(text)
		_jurnal("actualizarea pistelor: sarita pozitia %s (%d canale)" % (g.poz, n))
		self._urmatorul()
		return text

	def _lasaRestulPozitiei(self):
		"""Transponders after the current one on the same position are skipped (marked as done to avoid
		re-scanning); next moves to the following position. -> their channels."""
		total = len(self.grupuri)
		g = self.grupuri[self.i]
		self.ceasLimita.stop()
		self.ceasLiniste.stop()
		self.cititor.opreste()
		self.asteptare = False
		self.rotire = False
		self.rotire_vazuta = False
		self.pe_canale = []
		self._peRand = None
		n = 0
		j = self.i + 1
		# groups are on positions (transpondere_din_canale), so those on the same position are in order
		while j < total and self.grupuri[j].poz == g.poz:
			n += len(self.grupuri[j].canale)
			j += 1
		for k in range(self.i, j - 1):
			self.facute.add(cheie_tp(self.grupuri[k].tp))
		self.i = j - 1
		self._sarit = True
		return n

	def _maiSuntPePozitie(self):
		"""Another transponder follows the current one on the same position."""
		j = self.i + 1
		return 0 <= self.i and j < len(self.grupuri) and self.grupuri[j].poz == self.grupuri[self.i].poz

	def _numaraAcord(self, acord):
		"""Tuning at the end of waiting for a transponder (or the PMT arrived, which proves it). -> True when the current
		satellite position has not given any tuning in the current pass, and its last PRAG_FARA_SEMNAL transponders remained
		without tuning. Cable and terrestrial are not counted: an empty frequency says nothing about the others."""
		if not 0 <= self.i < len(self.grupuri):
			return False
		poz = self.grupuri[self.i].poz
		if not isinstance(poz, int):
			return False
		if poz != self.poz_numarata:
			self.poz_numarata = poz
			self.fara_acord_la_rand = 0
			self.acord_pe_pozitie = False
		if acord:
			self.acord_pe_pozitie = True
			self.fara_acord_la_rand = 0
			return False
		self.fara_acord_la_rand += 1
		prag = self.PRAG_NEPRINSA if poz in self.neprinse else self.PRAG_FARA_SEMNAL
		return not self.acord_pe_pozitie and self.fara_acord_la_rand >= prag

	def _lasaPozitiaFaraSemnal(self):
		"""Position did not tune on PRAG_FARA_SEMNAL consecutive transponders: the rest of it is left; channels are counted
		separately and the position is stated at the end (text_rezultat), never silently."""
		g = self.grupuri[self.i]
		la_rand = self.fara_acord_la_rand
		n = self._lasaRestulPozitiei()
		self.sarite_fara_semnal += n
		text = _X.text_pozitie(g.poz) or u"?"
		lista = self.pozitii_neprinse_goale if g.poz in self.neprinse else self.pozitii_fara_semnal
		if text not in lista:
			lista.append(text)
		_jurnal("actualizarea pistelor: pozitia %s lasata dupa %d transpondere la rand fara acord (%d canale)" % (
			g.poz, la_rand, n))
		self._urmatorul()

	def porneste(self):
		_paznic(self, True)
		acum = self.monoton()
		self.paznic_la = acum
		self.ultima_scriere = acum
		try:
			self.original = self.nav.getCurrentlyPlayingServiceReference()
		except Exception:
			self.original = None
		if self.motor and self.motor_info is not None:
			try:
				self.pozAnterioara = self.motor_info.pozitie()
			except Exception:
				self.pozAnterioara = None
		# Initial disk state (with resumed pass transponders): a crash before the first 10-minute write does
		# not leave an old state from another pass.
		self._scrieStare(None)
		self.nav.event.append(self._eveniment)
		self._urmatorul()

	def _anunta(self):
		if self.la_pas is not None:
			try:
				self.la_pas(self.stare())
			except Exception as e:
				_jurnal("progres: %s" % e)

	def _urmatorul(self):
		self.ceasLimita.stop()
		self.ceasLiniste.stop()
		if self.oprit or self.gata:
			return
		if self.pe_canale:
			self.canal = self.pe_canale.pop(0)
			self._porneste(self.canal)
			return
		# Transponders with all channels protected are skipped immediately (loop, not recursion: there can be many).
		while True:
			if 0 <= self.i < len(self.grupuri):
				self._terminat(self.grupuri[self.i])
			self.i += 1
			self.t_grup = None
			self.grup_mutat = False
			if self.i >= len(self.grupuri):
				self._termina()
				return
			g = self.grupuri[self.i]
			self.canal = None
			for c in g.canale:
				if not self.protejat(c.ref):
					self.canal = c
					break
			if self.canal is not None:
				break
			self.sarite += len(g.canale)
			self._anunta()
		self._porneste(self.canal)

	def _porneste(self, canal):
		g = self.grupuri[self.i]
		de_la = self.pozAnterioara
		# Only an orbital position moves the antenna; while reading cable or terrestrial, it stays where it was.
		muta = bool(self.motor and isinstance(g.poz, int) and g.poz != de_la)
		if isinstance(g.poz, int):
			self.pozAnterioara = g.poz
		self.asteptare = True
		self.mutare = muta
		self.rotire = muta
		self.rotire_vazuta = False
		self.t_semnal = None
		self.t0 = self.monoton()
		if self.t_grup is None:
			self.t_grup = self.t0
			self.grup_mutat = muta
		if muta:
			secunde = None
			if de_la is not None and self.motor_info is not None:
				try:
					secunde = self.motor_info.secunde(de_la, g.poz)
				except Exception:
					secunde = None
			if secunde is None:
				secunde = self.MOTOR_NECUNOSCUT_MS / 1000.0
			secunde = max(0.0, min(float(secunde), self.MOTOR_MAX_MS / 1000.0))
			self.sfarsit_prezis = self.t0 + secunde
			self.termen = self.sfarsit_prezis + self.SEMNAL_DUPA_MOTOR_MS / 1000.0
		self._anunta()
		try:
			self.nav.playService(self.fa_ref(canal.ref), checkParentalControl=False)
		except TypeError:
			self.nav.playService(self.fa_ref(canal.ref))
		except Exception as e:
			_jurnal("pornire %s: %s" % (canal.ref, e))
		if muta:
			self.ceasLimita.start(self.TIC_MS, True)
		else:
			self.ceasLimita.start(self.ASTEPTARE_MS, True)

	def _eveniment(self, ev):
		if self.asteptare and ev == self.ev.evUpdatedInfo:
			self.ceasLiniste.start(self.LINISTE_MS, True)

	def _semnal(self):
		"""Tuner state of the active channel: True = LOCKED, False = FAILED/LOSTLOCK, None = unknown."""
		try:
			service = self.nav.getCurrentService()
			fe = service.frontendInfo() if service is not None else None
			d = fe.getFrontendStatus() if fe is not None else None
		except Exception:
			return None
		if not isinstance(d, dict) or not d:
			return None
		stare = str(d.get("tuner_state") or "").upper()
		if stare == "LOCKED":
			return True
		if stare in ("FAILED", "LOSTLOCK"):
			return False
		prins = d.get("tuner_locked")
		return None if prins is None else bool(prins)

	def _limita(self):
		"""Active channel timer. On the same position: timeout expired. After a move: a TIC_MS step, where the
		timeout is recalculated based on motor and lock."""
		if not self.asteptare or self.oprit or self.gata:
			return
		if not self.mutare:
			self._expirat()
			return
		acum = self.monoton()
		semnal_s = self.SEMNAL_DUPA_MOTOR_MS / 1000.0
		st = None
		if self.motor_info is not None:
			try:
				st = self.motor_info.stare()
			except Exception as e:
				_jurnal("starea motorului: %s" % e)
		st = st if isinstance(st, dict) else {}
		merge = st.get("merge")
		oprit_de = st.get("oprit_de_s")
		termen = self.termen
		rotire = self.rotire
		if merge:
			# Kernel reports antenna is moving: signal is awaited after it stops.
			rotire = True
			self.t_semnal = None
			termen = max(termen, acum + semnal_s)
		else:
			if oprit_de is not None and acum - oprit_de >= self.t0:
				# moving this channel stopped (not an older stop): signal has SEMNAL_DUPA_MOTOR_MS since then
				rotire = False
				termen = acum - oprit_de + semnal_s
			elif merge is None:
				# No kernel: prediction.
				rotire = acum < self.sfarsit_prezis
			if self._semnal():
				if self.t_semnal is None:
					self.t_semnal = acum
				rotire = False
				termen = min(termen, self.t_semnal + self.ASTEPTARE_MS / 1000.0)
		termen = min(termen, self.t0 + (self.MOTOR_MAX_MS + self.SEMNAL_DUPA_MOTOR_MS) / 1000.0)
		self.termen = termen
		# On-screen "rotating" only when kernel reports motor is moving; prediction only tracks the timeout.
		vazuta = bool(merge)
		if rotire != self.rotire or vazuta != self.rotire_vazuta:
			self.rotire = rotire
			self.rotire_vazuta = vazuta
			self._anunta()
		elif acum < termen and (self.astept_semnal() or self.asteptare_aratata):
			# After rotation, signal wait time; remaining seconds change at each step; updated again when signal arrives
			# so the 'waiting for signal' line doesn't remain on screen.
			self._anunta()
		self.asteptare_aratata = self.astept_semnal()
		if acum >= termen:
			self._expirat()
			return
		self.ceasLimita.start(int(max(1, min(self.TIC_MS, (termen - acum) * 1000.0))), True)

	def _expirat(self):
		if not self.asteptare:
			return
		# Lock acquired after a move, or current tuner state at timeout.
		acord = self.t_semnal is not None or self._semnal() is True
		self.asteptare = False
		self.rotire = False
		self.rotire_vazuta = False
		if self._peRand != self.i:
			# Sequentially (raw PMT doesn't work) the transponder has signal: first channel read; a silent channel is not a
			# "transponder without signal".
			self.fara_semnal += 1
			if self._numaraAcord(acord) and self._maiSuntPePozitie():
				self._lasaPozitiaFaraSemnal()
				return
		self._urmatorul()

	def _peCanal(self):
		if not self.asteptare or self.oprit:
			return
		self.asteptare = False
		self.rotire = False
		self.rotire_vazuta = False
		self.ceasLimita.stop()
		self._numaraAcord(True)
		service = self.nav.getCurrentService()
		canal = self.canal
		rec = din_serviciu(service, self.info_const)
		if rec is not None and canal is not None and canal.cheie_mas:
			self.baza.noteaza(canal.cheie_mas, rec, self.ceasornic(), "v")
			self.citite.add(canal.cheie_mas)
		g = self.grupuri[self.i]
		if self._peRand == self.i:
			# Group is read sequentially (raw PMT failed): next channel in it.
			self._urmatorul()
			return
		demux = demux_din_serviciu(service)
		tp = transponder_din_ref(canal.ref) if canal is not None else None
		if demux is None or tp is None:
			self._peRandDinGrup(g)
			return
		dorite = set()
		for c in g.canale:
			t = transponder_din_ref(c.ref)
			if t is not None:
				dorite.add(t[0])
		if not self.cititor.porneste(demux, lambda r: self._laTransponder(g, tp, r), dorite):
			self._peRandDinGrup(g)

	def _peRandDinGrup(self, g):
		"""Raw PMT failed: other requested channels in the group are started sequentially (once per group)."""
		if self._peRand != self.i:
			self._peRand = self.i
			self.pe_canale = [c for c in g.canale if c is not self.canal and c.cheie_mas not in self.citite
				and not self.protejat(c.ref)]
		self._anunta()
		self._urmatorul()

	def _laTransponder(self, g, tp, rezultat):
		if self.oprit:
			return
		if rezultat is None:
			self._peRandDinGrup(g)
			return
		_sid, ns, tsid, onid = tp
		acum = self.ceasornic()
		for program, rec in rezultat.items():
			cheie = cheie_program(program, ns, tsid, onid)
			self.baza.noteaza(cheie, rec, acum, "p")
		dorite = set(c.cheie_mas for c in g.canale if c.cheie_mas)
		gasite = set(cheie_program(p, ns, tsid, onid) for p in rezultat)
		self.citite |= dorite & gasite
		self._anunta()
		self._urmatorul()

	# ---- resume: finished transponders, base and state on disk

	def _terminat(self, g):
		"""Transponder g finished (read, no signal or skipped). At SCRIERE_MS from the last write, if there is something
		new: base, then state; the "busy" sign of the watchdog is taken again at PAZNIC_REINNOIRE_MS."""
		self.facute.add(cheie_tp(g.tp))
		acum = self.monoton()
		if self.t_grup is not None and not self._sarit:
			fel = "poz" if self.grup_mutat else "tp"
			self.masurat[fel + "_s"] += max(0.0, acum - self.t_grup)
			self.masurat[fel + "_n"] += 1
		self.t_grup = None
		self._sarit = False
		if acum - self.paznic_la >= self.PAZNIC_REINNOIRE_MS / 1000.0:
			self.paznic_la = acum
			_paznicDinNou(self)
		if acum - self.ultima_scriere >= self.SCRIERE_MS / 1000.0:
			if self.facute != self.facute_scrise or self._murdara():
				self.ultima_scriere = acum
				self._punct(None)

	def _murdara(self):
		try:
			return bool(getattr(self.baza, "murdar", False))
		except Exception:
			return False

	def _scrieBaza(self):
		"""Base writing that does not wait for the threshold (unique base: salveaza_actualizare; Base class: save). -> True
		when tracks read so far are on disk or on the way to it (write started, or nothing unwritten)."""
		try:
			if getattr(self.baza, "salveaza_actualizare", self.baza.salveaza)():
				return True
		except Exception as e:
			_jurnal("scriere: %s" % e)
			return False
		return not self._murdara()

	def _punct(self, motiv):
		"""Database first, then resume state. Only transponders before a successful database write enter the state as
		done; a pass finished with unwritten database remains to be resumed (reason STOPPED, not DONE)."""
		ok = self._scrieBaza()
		if ok:
			self.facute_scrise = set(self.facute)
		elif motiv == GATA:
			motiv = OPRIT
		self._scrieStare(motiv)

	def _scrieStare(self, motiv):
		scrie_stare({"fel": FEL_STARE, "v": 1, "inceput": self.inceput, "actualizat": int(time.time()), "motiv": motiv,
			"facute": sorted(self.facute_scrise)[-MAX_FACUTE:], "total": self.inainte + len(self.grupuri),
			"citite": len(self.citite), "fara_semnal": self.fara_semnal, "sarite": self.sarite,
			"masurat": self.masurat_total()}, self.cale_stare)

	def opreste(self):
		if self.gata:
			return
		self.oprit = True
		self.cititor.opreste()
		self._termina()

	def _termina(self):
		if self.gata:
			return
		self.gata = True
		_paznic(self, False)
		self.asteptare = False
		self.rotire = False
		self.rotire_vazuta = False
		self.ceasLimita.stop()
		self.ceasLiniste.stop()
		self.cititor.opreste()
		try:
			self.nav.event.remove(self._eveniment)
		except ValueError:
			pass
		if self.original is not None:
			try:
				self.nav.playService(self.original, checkParentalControl=False)
			except TypeError:
				self.nav.playService(self.original)
			except Exception as e:
				_jurnal("revenire: %s" % e)
		# Unique database: threshold-less write at end of pass (Database class: save()), then resume state.
		self._punct(OPRIT if self.oprit else GATA)
		if self.la_sfarsit is not None:
			self.la_sfarsit(self.stare())


def text_rezultat(stare):
	"""What was done, for the user, at the end of an "Update"."""
	citite = stare.get("citite", 0)
	# at zero another phrase: text_numar(0) is "No channel", made for the beginning of a row
	text = (_("Oprit.") + u" " if stare.get("oprit") else u"") + (_("Pistele citite la %s.") % _X.text_numar(citite)
		if citite > 0 else _("Nicio pistă citită."))
	if stare.get("fara_semnal"):
		n = stare["fara_semnal"]
		text += u" " + _("Fără semnal: %s.") % (ngettext("%d transponder", "%d transpondere", n) % n)
	if stare.get("sarite"):
		text += u" " + _("Sărite (control parental): %s.") % _X.text_numar(stare["sarite"])
	if stare.get("pozitii_sarite"):
		text += u" " + _("Sărite la cererea ta: %s.") % u", ".join(stare["pozitii_sarite"])
	if stare.get("pozitii_fara_semnal"):
		text += u" " + _("Fără semnal pe %d transpondere la rând, restul lăsat: %s.") % (Actualizare.PRAG_FARA_SEMNAL,
			u", ".join(stare["pozitii_fara_semnal"]))
	if stare.get("pozitii_neprinse_goale"):
		text += u" " + _("Tot fără semnal, ca până acum: %s.") % u", ".join(stare["pozitii_neprinse_goale"])
	if stare.get("pozitii_lasate"):
		text += u" " + _("Lăsate, fără semnal niciodată pe acest receptor: %s.") % u", ".join(stare["pozitii_lasate"])
	return text
