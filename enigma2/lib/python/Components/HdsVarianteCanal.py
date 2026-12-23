# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Variants of the same channel on the same satellite (different transponder, different SID, SD and HD, encrypted and unencrypted).

In lists made from lamedb (All channels, one satellite, one provider, "Satellites" list blocks) a channel found multiple
times on the same satellite is shown ONLY ONCE; other variants remain as reserve (automatic switch to the next:
Components/HdsDvbIRezerva.py, Guard) and are chosen manually at MENU, "Other variants (N)". lamedb and user bouquets
do not change: grouping is only in display, and bouquets (and their numbers) remain as the user made them.

Variants share a normalized name (ignoring trailing HD / FHD / SD), satellite position, TV/radio type and
original network ID. Cable, terrestrial and unnamed services are excluded.

Variant shown (first in order()): first one that didn't fail last time, then user's choice from "Other variants",
then unencrypted, then one that gave image (noted here by reserve or measured in unique database, HdsBazaCanale
vd group), then with provider written, then HD; at tie frequency and SID (same order at every read). Reserve notes (failed
/ gave image) count only with automatic switch to another started variant (config.usage.hds_variante_singure,
_noteRezerva): with No (factory default) the reserve no longer writes notes, and old ones (0.7.7 wrote them for every
channel that didn't start, and after waking from standby with the tuner still not caught) would have kept another
variant indefinitely instead of the usual one.

What is remembered (FILE, small, JSON): user's choice on group and, per channel, time of last image and last failed one
seen by reserve. Safely written (temporary + fsync + os.replace), only when something changes; a file that cannot be
read is not overwritten.

Groups are built from lamedb text (easy reading: only service lines and transponder positions), based
on file signature (nanosecond timestamp, size, inode). Nothing from enigma2 at load: PC probes load
it directly.

Group preparation uses a persistent interpreter with low priority. The parent thread receives
bounded blocks and publishes only the complete snapshot, with revalidated source. GUI does
not wait for the parser lock: it uses the source snapshot or VarianteInLucru. Complete
and filtered numbers belong to the same snapshot. Choices and notes remain in the parent;
changing them does not require re-reading the neutral preferences database.
"""
from __future__ import absolute_import, unicode_literals

import json
import os
import re
import sys
import threading
import time
from functools import lru_cache

try:
	import _thread as _fire_joase
except ImportError:  # Python 2
	import thread as _fire_joase

try:
	from Components import HdsIndexCanale as X
except ImportError:  # on PC, in tests, Components is actually the module folder.
	import HdsIndexCanale as X

DIRECTOR = "/etc/enigma2"
LAMEDB = "lamedb"
FISIER = "/etc/enigma2/hds_variante_canale.json"
MAX_NOTE = 600
MAX_ALESE = 400
# The thread prepares numbers and groups immediately; it re-reads only after lamedb changes.
INTARZIERE_FIR_S = 0.0
PAS_FIR_S = 1.0
_NUMERE = (None, {"tv": {}, "radio": {}}, {"tv": {}, "radio": {}})


def _cedeaza(numar):
	# Short GIL release, without long pauses that would lower the tuner frequency.
	if not (numar & 63) and threading.current_thread() is not threading.main_thread():
		time.sleep(0.001)


def _ascuns(date):
	"""The dxDontShow flag in lamedb is hexadecimal, as in the kernel."""
	flags = 0
	for camp in date.split(","):
		if camp.startswith("f:"):
			try:
				flags = int(camp[2:], 16)
			except ValueError:
				pass
	return bool(flags & 2)


def numere_din_lamedb(text):
	"""Header numbers, in one pass, without getName on every service."""
	rez = {"tv": {}, "radio": {}}
	randuri = text.splitlines()
	if not randuri or randuri[0] not in ("eDVB services /3/", "eDVB services /4/"):
		return None
	try:
		i = randuri.index("services") + 1
	except ValueError:
		return None
	final = next((j for j in range(i, len(randuri), 3) if randuri[j] == "end"), None)
	if final is None:
		return None
	dish = frozenset((128, 133, 137, 140, 144, 145, 150, 154, 160, 163, 164, 165, 166, 167, 168, 173, 174))
	for numar, i in enumerate(range(i, final, 3), 1):
		_cedeaza(numar)
		# no name or a dot placeholder: not shown in the lists, so not counted on the header either
		if X.nume_de_umplutura(randuri[i + 1]) or _ascuns(randuri[i + 2]):
			continue
		try:
			p = randuri[i].split(":")
			stype, poz, onid = int(p[4]), int(p[1], 16) >> 16, int(p[3], 16)
		except (ValueError, IndexError):
			continue
		if stype in (1, 17, 22, 25, 31, 32, 134, 195) or (0x1001 <= onid <= 0x100b and stype in dish):
			tip = "tv"
		elif stype in (2, 10):
			tip = "radio"
		else:
			continue
		rez[tip][poz] = rez[tip].get(poz, 0) + 1
	return rez


def numere_pregatite(tip):
	"""None without thread or until the thread finishes the first read (the list then takes the correct fallback path); otherwise the
	last complete view, without lock or read. PRF0312A (REV-PRF0312A review, T2-2): the thread now starts after the boot gate, so the list
	can be opened between its start and the end of the first read; {} would have shown headers without numbers since then."""
	if _FIR["semn"] is None or _NUMERE[0] is None:
		return None
	sem, v = _MEMORIE["t"]
	if _proces_separat() and (v is None or sem != _CERERE["t"][2]):
		return None
	n = getattr(v, '_numere', _NUMERE)
	return n[2 if toateVariantele() else 1][tip]


# types with HD image per EN 300 468 (MPEG-2 HD, H.264 HD, H.265, H.265 UHD)
TIPURI_HD = frozenset((0x11, 0x19, 0x1F, 0x20))
# HD / FHD / SD at the end of the name (whole word, also in parentheses): "TLC HD", "Kanal Yek SD", "Pro TV (HD)"; 4K and
# UHD remain in the name (usually a different program)
_SUFIX = r"^(.*?[^\s_.\-(\[])[\s_.\-]*[(\[]?\s*(?:F?HD|SD)\s*[)\]]?\s*$"
_HD_IN_NUME = r"(?<![0-9a-z])(f?hd|uhd|4k)(?![0-9a-z])"


@lru_cache(maxsize=2)
def _expresie(text):
	# Group preparation requests it first, on the worker, after module import.
	return re.compile(text, re.I)


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def N_(text):
	return text


T_ALTE = N_("Alte variante (%d)")
T_TITLU = N_("Alte variante ale canalului")
T_ACUM = N_("acum")
T_CRIPTAT = N_("Criptat")


def _jurnal(text):
	print("[HdsVarianteCanal] %s" % text)


def nume_de_baza(nume):
	"""Names without HD / FHD / SD at the end ("Antena 1 HD" -> "Antena 1"); a name that would remain too short (under two
	letters or digits) stays whole."""
	n = (nume or "").strip()
	for _i in range(3):
		m = _expresie(_SUFIX).match(n)
		if not m:
			break
		baza = m.group(1).strip()
		if len(X.normalizeaza(baza)) < 2:
			break
		n = baza
	return n


def cheie_grupa(nume, poz, tip):
	"""Legacy candidate key. Resolve network collisions after filtering services."""
	nume = (nume or "").strip()
	coada = nume[-3:].lower()
	baza = nume_de_baza(nume) if coada.endswith(("hd", "sd", ")", "]")) else nume
	return "%s|%d|%s" % (X.normalizeaza(baza), poz, tip)


def _grupe_retea(grupe, baza, variante):
	"""Both parsers provide canonical sid:ns:tsid:onid keys, even without a transponder record."""
	retele = {}
	for v in variante:
		onid = v.cheie.rpartition(":")[2]
		retele.setdefault(onid, []).append(v)
	for onid, lista in retele.items():
		if len(lista) < 2:
			continue
		g = baza
		if len(retele) > 1:
			g = baza + "|" + onid
			for v in lista:
				v.grupa = g
		grupe[g] = lista


class Varianta(object):
	__slots__ = ("ref", "cheie", "nume", "poz", "tip", "criptat", "furnizor", "hd", "tp", "tpk", "frecv", "sid",
		"stype", "grupa")

	def __init__(self, ref, cheie, nume, poz, tip, criptat, furnizor, hd, tp, tpk, frecv, sid, stype, grupa):
		self.ref = ref                  # reference, written like the kernel ("1:0:19:283D:3FB:1:C00000:0:0:0:")
		self.cheie = cheie              # "sid:ns:tsid:onid" (HdsIndexCanale.cheie_din_ref)
		self.nume = nume
		self.poz = poz
		self.tip = tip                  # 'tv' or 'radio'
		self.criptat = criptat
		self.furnizor = furnizor        # provider from SDT ('' for the one created at scan from transponder)
		self.hd = hd
		self.tp = tp                    # "11538 H"
		self.tpk = tpk                  # "ns:tsid:onid": same transponder
		self.frecv = frecv
		self.sid = sid
		self.stype = stype
		self.grupa = grupa

	def __repr__(self):
		return "Varianta(%r, %r)" % (self.nume, self.ref)


# ---------------------------------------------------------------- easy lamedb reading

def _transpondere(randuri, i, n):
	"""-> ({(ns, tsid, onid) and key text ("00c00000:03fb:0001"): (pos, tp, freq)}, index after "end")."""
	rez = {}
	while i < n and randuri[i].strip() != "end":
		cheie = randuri[i].strip().lower()
		date = randuri[i + 1].strip() if i + 1 < n else ""
		if date.startswith("s "):
			try:
				p = cheie.split(":")
				k = (int(p[0], 16), int(p[1], 16), int(p[2], 16))
				rez[cheie] = None
				c = date[2:].split(":")
				poz = int(c[4])
				if poz < 0:
					poz += 3600
				frecv = int(c[0])
				rez[cheie] = rez[k] = (poz, X.text_transponder(date), frecv)
			except (ValueError, IndexError):
				pass
		i += 1
		while i < n and randuri[i].strip() not in ("/", "end"):
			i += 1
		if i < n and randuri[i].strip() == "/":
			i += 1
	return rez, i + 1


def grupe_din_lamedb(text):
	"""lamedb text -> {group key: [Variant]} only for groups with at least two variants. A file that cannot be parsed
	yields {}."""
	randuri = (text or "").split("\n")
	n = len(randuri)
	if n < 3 or not randuri[0].startswith("eDVB services /") or randuri[1].strip() != "transponders":
		return {}
	tps, i = _transpondere(randuri, 2, n)
	if i >= n or randuri[i].strip() != "services":
		return {}
	i += 1
	pe_grupa = {}
	numar = 0
	tv, radio = X.TIPURI_TV, X.TIPURI_RADIO
	while i + 2 < n:
		numar += 1
		_cedeaza(numar)
		k = randuri[i].strip()
		if k == "end":
			break
		nume = randuri[i + 1].rstrip("\r").strip()
		date = randuri[i + 2].rstrip("\r")
		i += 3
		if _ascuns(date):
			continue
		p = k.split(":")
		if len(p) < 6 or X.nume_de_umplutura(nume):
			continue
		try:
			stype = int(p[4])
		except ValueError:
			continue
		if stype in tv:
			tip = "tv"
		elif stype in radio:
			tip = "radio"
		else:
			continue
		# keys in lamedb have the same format for transponders and services (lib/dvb/db.cpp: %08x:%04x:%04x)
		tp = tps.get(("%s:%s:%s" % (p[1], p[2], p[3])).lower())
		if tp is not None:
			poz = tp[0]
		else:
			try:
				poz = int(p[1], 16) >> 16
			except ValueError:
				continue
			if not 0 <= poz < 3600:
				continue
		if " SID 0x" in nume and X._NUME_SCANARE.match(nume):
			continue
		g = cheie_grupa(nume, poz, tip)
		pe_grupa.setdefault(g, []).append((p, stype, nume, date, tp))
	rez = {}
	for numar, (g, lista) in enumerate(pe_grupa.items(), 1):
		_cedeaza(numar)
		if len(lista) < 2:
			continue
		variante = []
		for p, stype, nume, date, tp in lista:
			try:
				sid, ns, tsid, onid = int(p[0], 16), int(p[1], 16), int(p[2], 16), int(p[3], 16)
			except ValueError:
				continue
			if tp is None:
				tp = tps.get((ns, tsid, onid))
			furnizor, criptat, steaguri = "", False, 0
			if len(date) > 1 and date[1] == ":":
				for camp in date.split(","):
					if len(camp) < 2 or camp[1] != ":":
						continue
					if camp[0] == "p":
						furnizor = camp[2:]
					elif camp[0] == "C":
						criptat = True
					elif camp[0] == "f":
						try:
							steaguri = int(camp[2:], 16)
						except ValueError:
							pass
			else:
				furnizor = date.strip()
			if steaguri & X.DX_DONTSHOW or furnizor in X.FURNIZORI_PURTATORI:
				continue
			if furnizor.startswith("DVB-") and X._FURNIZOR_SCANARE.match(furnizor):
				furnizor = ""
			hd = stype in TIPURI_HD or bool(_expresie(_HD_IN_NUME).search(nume))
			ref = "1:0:%X:%X:%X:%X:%X:0:0:0:" % (stype, sid, tsid, onid, ns)
			cheie = "%x:%x:%x:%x" % (sid, ns, tsid, onid)
			variante.append(Varianta(ref, cheie, nume, int(g.rsplit("|", 2)[1]), g.rsplit("|", 1)[1], criptat,
				furnizor, hd, tp[1] if tp else "", "%x:%x:%x" % (ns, tsid, onid), tp[2] if tp else 0, sid, stype, g))
		_grupe_retea(rez, g, variante)
	return rez


# ---------------------------------------------------------------- remembered state (choices and notes)

class Stare(object):
	def __init__(self, cale=FISIER, ceas=None):
		self.cale = cale
		self.ceas = ceas or time.time
		self.ales = {}      # group -> key of the variant chosen by the user
		self.note = {}      # channel key -> [last image time, last crash time]
		self.versiune = 0
		self._citit = False
		self._numai_citire = False

	def _asigura(self):
		if self._citit:
			return
		self._citit = True
		if not self.cale:
			# in memory only (probes)
			self.versiune += 1
			return
		try:
			with open(self.cale, "rb") as f:
				d = json.loads(f.read().decode("utf-8"))
			if isinstance(d, dict):
				a = d.get("ales")
				if isinstance(a, dict):
					self.ales = dict((str(k), str(v)) for k, v in a.items() if isinstance(v, str))
				no = d.get("note")
				if isinstance(no, dict):
					for k, v in no.items():
						if isinstance(v, list) and len(v) == 2:
							try:
								self.note[str(k)] = [float(v[0]), float(v[1])]
							except (TypeError, ValueError):
								pass
		except (IOError, OSError) as e:
			if getattr(e, "errno", None) not in (2, 20):
				# a file that could not be read is not overwritten (what is there remains in memory)
				self._numai_citire = True
				_jurnal("nu pot citi %s: %s" % (self.cale, e))
		except ValueError as e:
			_jurnal("%s stricat (%s): il scriu din nou" % (self.cale, e))
		self.versiune += 1

	def _cheie_alegere(self, grupa, cheie):
		"""Keep the same preference slot when a rescan adds or removes a namesake."""
		if not self.ales:
			return grupa
		if grupa.count("|") == 3:
			baza, _, onid = grupa.rpartition("|")
		elif cheie and grupa.count("|") == 2:
			baza, onid = grupa, cheie.rpartition(":")[2]
		else:
			return grupa
		retea = baza + "|" + onid
		veche = self.ales.get(baza)
		if retea in self.ales:
			return retea
		if not veche:
			return grupa
		# The old key had no ONID, but its selected service always did.
		return baza if veche.rpartition(":")[2] == onid else retea

	def alegere(self, grupa, cheie=None):
		self._asigura()
		return self.ales.get(self._cheie_alegere(grupa, cheie))

	def nota(self, cheie):
		self._asigura()
		return self.note.get(cheie)

	def alege(self, grupa, cheie):
		self._asigura()
		self.ales[self._cheie_alegere(grupa, cheie)] = cheie
		# human choice starts clean: an old crash of the variant no longer sends it to the end
		n = self.note.get(cheie)
		if n is not None and n[1] > n[0]:
			n[1] = 0.0
		while len(self.ales) > MAX_ALESE:
			self.ales.pop(next(iter(self.ales)))
		self._scrie()

	def noteaza(self, cheie, merge):
		self._asigura()
		n = self.note.setdefault(cheie, [0.0, 0.0])
		vechi = list(n)
		n[0 if merge else 1] = float(int(self.ceas()))
		if merge and vechi[0] > vechi[1] and vechi[0] > 0:
			# it was already good: no write for every view
			n[0] = vechi[0]
			return False
		while len(self.note) > MAX_NOTE:
			vechea = min(self.note.items(), key=lambda kv: max(kv[1]))[0]
			del self.note[vechea]
		self._scrie()
		return True

	def _scrie(self):
		self.versiune += 1
		if self._numai_citire or not self.cale:
			return
		d = {"v": 1, "ales": self.ales, "note": self.note}
		nou = self.cale + ".nou"
		try:
			with open(nou, "wb") as f:
				f.write(json.dumps(d, ensure_ascii=True, sort_keys=True).encode("ascii"))
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou, self.cale)
		except (IOError, OSError) as e:
			_jurnal("nu pot scrie %s: %s" % (self.cale, e))


# ---------------------------------------------------------------- groups, order, and lists

def _noteRezerva():
	"""True when reserve notes enter the order: setting config.usage.hds_variante_singure (Components/HdsListaSetari.py)
	enabled, or without enigma2 / without setting (PC probes, as before)."""
	c = sys.modules.get("Components.config")
	try:
		el = getattr(getattr(getattr(c, "config", None), "usage", None), "hds_variante_singure", None)
		return True if el is None else bool(el.value)
	except Exception:
		return True


def toateVariantele():
	c = sys.modules.get("Components.config")
	el = getattr(getattr(getattr(c, "config", None), "usage", None), "hds_lista_toate_variantele", None)
	return bool(el.value) if el is not None else False


class Variante(object):
	"""Groups of a lamedb, with variant order (state: choices and notes; known(): keys with measured image)."""

	def __init__(self, grupe, stare=None, stiute=None):
		self.grupe = grupe
		self.stare = stare if stare is not None else Stare(cale=None)
		self.stiute = stiute or (lambda: frozenset())
		self.pe_ref = {}
		self.pe_cheie = {}
		numar = 0
		for g, lista in grupe.items():
			for v in lista:
				numar += 1
				_cedeaza(numar)
				self.pe_ref[v.ref] = g
				self.pe_cheie[v.cheie] = g
		self._ordini = {}
		self._versiune = None

	def _cheie_ordine(self, v, ales, stiute, note=True):
		n = self.stare.nota(v.cheie) if note else None
		cazut = bool(n and n[1] > n[0])
		merge = bool(n and n[0] > n[1]) or (v.cheie in stiute and not cazut)
		return (cazut, v.cheie != ales, v.criptat, not merge, not v.furnizor, not v.hd, v.frecv, v.sid)

	def _contextOrdine(self):
		stiute = self.stiute()
		note = _noteRezerva()
		return stiute, note, (self.stare.versiune, id(stiute), note)

	def ordine(self, g, _context=None):
		"""Group variants, the first one shown."""
		lista = self.grupe.get(g)
		if not lista:
			return []
		stiute, note, versiune = self._contextOrdine() if _context is None else _context
		if versiune != self._versiune:
			self._ordini = {}
			self._versiune = versiune
		o = self._ordini.get(g)
		if o is None:
			ales = self.stare.alegere(g, lista[0].cheie)
			o = sorted(lista, key=lambda v: self._cheie_ordine(v, ales, stiute, note))
			self._ordini[g] = o
		return o

	def grupa(self, ref):
		"""Group key of a reference (text), or None."""
		if not ref:
			return None
		g = self.pe_ref.get(ref)
		if g is not None:
			return g
		k = X.cheie_din_ref(ref)
		return self.pe_cheie.get(k) if k else None

	def toate(self, ref):
		"""All channel variants (and itself), in order; [] for a channel without variants."""
		g = self.grupa(ref)
		return list(self.ordine(g)) if g is not None else []

	def alternative(self, ref):
		"""Other channel variants, in order."""
		k = X.cheie_din_ref(ref) if ref else None
		return [v for v in self.toate(ref) if v.cheie != k]

	def ascunse(self, texte):
		"""texts: references of a list (in any order) -> {hidden reference: reference shown in its place}: among variants
		of the same group in the list, the first in order remains, the others are hidden."""
		if toateVariantele():
			return {}
		pe_ref = self.pe_ref
		pe_grupa = {}
		for s in texte:
			g = pe_ref.get(s)
			if g is not None:
				pe_grupa.setdefault(g, []).append(s)
		rez = {}
		context = None
		for g, l in pe_grupa.items():
			if len(l) < 2:
				continue
			prezente = set(l)
			cap = None
			# Same snapshot for the entire list, not one read of the database
			# and settings for each group of the same call.
			if context is None:
				context = self._contextOrdine()
			for v in self.ordine(g, _context=context):
				if v.ref in prezente:
					cap = v.ref
					break
			for s in l:
				if s != cap:
					rez[s] = cap
		return rez

	def ascunse_pe_pozitii(self, tip):
		"""{position: how many variants are hidden} in a satellite's list, for the given type ('tv' / 'radio')."""
		if toateVariantele():
			return {}
		rez = {}
		for g, lista in self.grupe.items():
			if lista[0].tip == tip:
				rez[lista[0].poz] = rez.get(lista[0].poz, 0) + len(lista) - 1
		return rez

	def aratata(self, ref):
		"""Variant shown in place of the reference (in lists with all group variants), or None."""
		o = self.toate(ref)
		return o[0] if o else None


def locuri_din_canale(canale, stare_=None, stiute=None):
	pasi = locuri_din_canale_pasi(canale, stare_, stiute)
	while True:
		try:
			next(pasi)
		except StopIteration as gata:
			return gata.value


def locuri_din_canale_pasi(canale, stare_=None, stiute=None):
	"""Channel editor channels (Components/HdsEditorCanale.CanalInfo: key, ref, name, pos, type, access, provider,
	freq, sid, stype, tp_cheie, tp_text) -> {key: (group number, position in group)}, only for groups with at least
	two variants; same group and same order as lists (grupe_din_lamedb, Variants.order)."""
	pe_grupa = {}
	for c in canale:
		yield
		poz = getattr(c, "poz", None)
		if not isinstance(poz, int) or isinstance(poz, bool) or not 0 <= poz < 3600:
			continue
		tip = getattr(c, "tip", "")
		nume = (getattr(c, "nume", "") or "").strip()
		if tip not in ("tv", "radio") or X.nume_de_umplutura(nume) or (" SID 0x" in nume and X._NUME_SCANARE.match(nume)):
			continue
		pe_grupa.setdefault(cheie_grupa(nume, poz, tip), []).append(c)
	grupe = {}
	for g, lista in pe_grupa.items():
		yield
		if len(lista) < 2:
			continue
		variante = []
		for c in lista:
			yield
			furnizor = getattr(c, "furnizor", "") or ""
			if furnizor.startswith("DVB-") and X._FURNIZOR_SCANARE.match(furnizor):
				furnizor = ""
			tpc = getattr(c, "tp_cheie", None)
			tpk = "%x:%x:%x" % tuple(tpc) if tpc else ""
			stype = getattr(c, "stype", 0) or 0
			hd = stype in TIPURI_HD or bool(_expresie(_HD_IN_NUME).search(c.nume or ""))
			variante.append(Varianta(c.ref, c.cheie, (c.nume or "").strip(), c.poz, c.tip, c.acces == "criptat",
				furnizor, hd, getattr(c, "tp_text", "") or "", tpk, getattr(c, "frecv", 0) or 0, getattr(c, "sid", 0) or 0,
				stype, g))
		_grupe_retea(grupe, g, variante)
	v = Variante(grupe, stare_ if stare_ is not None else stare(), stiute or _stiute)
	rez = {}
	for n, g in enumerate(sorted(grupe), 1):
		for loc, x in enumerate(v.ordine(g)):
			yield
			rez[x.cheie] = (n, loc)
	return rez


def text_varianta(v, acum=False):
	"""Variant row in the MENU choice and on web: name, transponder, provider (otherwise SID), FTA or
	Encrypted."""
	parti = [v.nume]
	if v.tp:
		parti.append(v.tp)
	parti.append(v.furnizor or "SID %d" % v.sid)
	parti.append(_t(T_CRIPTAT) if v.criptat else "FTA")
	if acum:
		parti.append(_t(T_ACUM))
	return u" · ".join(parti)


# ---------------------------------------------------------------- process instance (receiver)

# (lamedb signature, Variants): a single tuple, changed all at once (group thread and interface read it without lock)
_MEMORIE = {"t": (None, None)}
# Only workers serialize here; GUI never takes the lock in separate mode.
_LACAT = threading.Lock()
# Tuple changes only, no I/O, parser, callback, or child waiting.
_PUBLICARE = threading.Lock()
# group thread: "sign" belongs to the thread currently running (stop() clears it, thread exits at next wake-up)
_FIR = {"semn": None, "eroare": None, "sem_gresit": None}
_CERERE = {"t": (0, None, None)}
_STARE = []
_STIUTE = {"cheie": None, "set": frozenset()}


def stare():
	if not _STARE:
		_STARE.append(Stare(cale=FISIER))
	return _STARE[0]


def setareSchimbata():
	"""Single pass enabled or disabled changes the order (reserve notes, _noteRezerva): a new version of the state rebuilds
	the lists that remember it (ChannelSelection.hdsSemnaturaUmplerii, channel editor, web page), without disk write."""
	stare().versiune += 1


def _semnatura(cale):
	"""(data in ns, size, inode) or None. The kernel writes lamedb on the spot (lib/dvb/db.cpp saveServicelist, fopen "w"),
	so the full date in seconds is not enough: two writes in the same second with the same size would look like the same file."""
	try:
		st = os.stat(cale)
	except (IOError, OSError):
		return None
	ns = getattr(st, "st_mtime_ns", None)
	if ns is None:
		ns = int(st.st_mtime * 1000000000)
	return (ns, st.st_size, getattr(st, "st_ino", 0))


def _sem_lamedb(director):
	cale = os.path.join(os.path.abspath(director or DIRECTOR), LAMEDB)
	sem = _semnatura(cale)
	return cale, ((cale,) + sem if sem is not None else None)


def _stiute():
	"""Keys of channels with measured image in the unique database (vd group), only if the process database already
	exists; kept until the next vd group change."""
	try:
		import sys
		B = sys.modules.get("Components.HdsBazaCanale") or sys.modules.get("HdsBazaCanale")
		b = B.baza_existenta() if B is not None else None
		if b is None:
			return _STIUTE["set"]
		# VIT1412A: versiune_chei_cu changes only when a key with "vd" is added or removed; versiune_grupe
		# increments on any base change, while on .133 a full-row search runs on every list open (100-360 ms)
		ver = getattr(b, "versiune_chei_cu", None)
		cheie = (id(b), ver(("vd",)) if ver is not None else b.versiune_grupe(("vd",)))
		if cheie != _STIUTE["cheie"]:
			nou = frozenset(b.chei_cu(("vd",)))
			# PRF0112C: a new measurement of an already measured channel changes the group version, not the set of keys;
			# the same object remains, so remembered orders (Variante.ordine, by id(known)) are no longer rebuilt at
			# every list opening after a zap
			if nou != _STIUTE["set"]:
				_STIUTE["set"] = nou
			_STIUTE["cheie"] = cheie
	except Exception as e:
		_jurnal("baza unica: %r" % (e,))
	return _STIUTE["set"]



class VarianteInLucru(Exception):
	"""Index is prepared by another caller; interface can return later."""


# 2 (CSL1812A): placeholder names (".", ".1.") left out of numbers and groups; an older file is rebuilt.
VERSIUNE_CACHE = 3


def _proces_separat():
	return os.name == 'posix' and 'enigma' in sys.modules


def _scrie_cache_variante(cale):
	"""Only in the separate interpreter: source reading and persistent preparation."""
	import tempfile
	sem = _sem_lamedb(os.path.dirname(cale))[1]
	cache = cale + '.hds-variante'
	try:
		_citeste_cache_variante(cale, sem)
		return
	except (OSError, ValueError, TypeError, IndexError, KeyError):
		pass
	with open(cale, encoding='utf-8', errors='replace') as f:
		text = f.read()
	grupe, numere = grupe_din_lamedb(text), numere_din_lamedb(text)
	if _sem_lamedb(os.path.dirname(cale))[1] != sem:
		raise ValueError('lamedb schimbat in timpul citirii')
	fd, tmp = tempfile.mkstemp(prefix='.hds-variante-', dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, 'w', encoding='utf-8') as f:
			f.write(json.dumps(['hds-variante', VERSIUNE_CACHE, list(sem)]) + '\n')
			f.write(json.dumps(['numere', numere]) + '\n')
			for g, lista in grupe.items():
				f.write(json.dumps(['grupa', g, [[getattr(v, a) for a in Varianta.__slots__] for v in lista]],
					ensure_ascii=True) + '\n')
			f.write(json.dumps(['sfarsit', len(grupe)]) + '\n')
			f.flush()
			os.fsync(f.fileno())
		os.replace(tmp, cache)
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


def _citeste_cache_variante(cale, sem):
	"""Short unrolling on worker, with yield after each group."""
	grupe, numere = {}, None
	with open(cale + '.hds-variante', encoding='utf-8') as f:
		if json.loads(f.readline()) != ['hds-variante', VERSIUNE_CACHE, list(sem)]:
			raise ValueError('index variante invechit')
		for linie in f:
			r = json.loads(linie)
			if r[0] == 'numere':
				numere = {tip: {int(k): v for k, v in n.items()} for tip, n in r[1].items()} if r[1] else None
			elif r[0] == 'grupa':
				grupe[r[1]] = [Varianta(*v) for v in r[2]]
			elif r[0] == 'sfarsit':
				if r[1] != len(grupe) or f.read(1):
					raise ValueError('index variante incomplet')
				return grupe, numere
			else:
				raise ValueError('rand variante invalid')
			time.sleep(.002)
	raise ValueError('index variante incomplet')


def _surse_variante_separate(cale, sem):
	import subprocess
	import shutil
	env = dict(os.environ)
	env['PYTHONPATH'] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
	cod = 'from Components import HdsVarianteCanal as V; import sys; V._scrie_cache_variante(sys.argv[1])'
	with subprocess.Popen(['nice', '-n', '19', 'ionice', '-c3', shutil.which('python3') or '/usr/bin/python3',
			'-c', cod, cale], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as proces:
		try:
			_out, eroare = proces.communicate(timeout=180)
		except subprocess.TimeoutExpired:
			proces.kill()
			proces.communicate()
			raise RuntimeError('pregatirea variantelor a expirat')
		if proces.returncode:
			raise RuntimeError('pregatirea separata a variantelor a esuat')
	return _citeste_cache_variante(cale, sem)



def _cerePregatire(director, sem, asteptata=None):
	"""Single target. Worker update is conditioned by generation."""
	cale = os.path.abspath(director or DIRECTOR)
	with _PUBLICARE:
		veche = _CERERE["t"]
		if asteptata is not None and veche != asteptata:
			return None
		if veche[1:] != (cale, sem):
			_CERERE["t"] = (veche[0] + 1, cale, sem)
		return _CERERE["t"]


def _fotografie(grupe, numere, sem):
	v = Variante(grupe, stare(), _stiute)
	filtrate = {tip: dict(n) for tip, n in numere.items()}
	for i, lista in enumerate(grupe.values(), 1):
		_cedeaza(i)
		tip, poz, n = lista[0].tip, lista[0].poz, len(lista) - 1
		if filtrate[tip].get(poz, 0) > n:
			filtrate[tip][poz] -= n
	v._numere = (sem, filtrate, numere)
	return v


def variante(director=None, fundal=False, asteapta=True, _cerere=None, _semn=None):
	"""Complete snapshot; on cold GUI it resumes safely, without waiting on the parser."""
	global _NUMERE
	if _semn is not None and _FIR["semn"] is not _semn:
		raise VarianteInLucru()
	cale, sem = _sem_lamedb(director)
	if _semn is not None and _FIR["semn"] is not _semn:
		raise VarianteInLucru()
	separat = _proces_separat()
	if separat and fundal and _cerere is not None:
		cerere = _cerePregatire(director, sem, asteptata=_cerere)
		if cerere is None:
			raise VarianteInLucru()
	else:
		cerere = _cerePregatire(director, sem) if separat else _CERERE["t"]
	generatie = cerere[0]
	m_sem, m_v = _MEMORIE["t"]
	if sem is not None and sem == m_sem:
		return m_v
	if separat and threading.current_thread() is threading.main_thread():
		porneste(director=director)
		raise VarianteInLucru()
	if fundal and sem is None:
		return None
	if not _LACAT.acquire(asteapta):
		raise VarianteInLucru()
	try:
		if separat and cerere != _CERERE["t"]:
			raise VarianteInLucru()
		if sem is not None and _MEMORIE["t"][0] == sem:
			return _MEMORIE["t"][1]
		if separat:
			from Tools.HdsVarianteProces import ProcesVariante
			semn = _semn if _semn is not None else _FIR["semn"]
			if getattr(_fir, 'proprietar', None) is not semn:
				p = getattr(_fir, 'proces', None)
				if p is not None:
					p.inchide()
				_fir.proces = None
			if getattr(_fir, 'proces', None) is None:
				_fir.proces = ProcesVariante()
			_fir.proprietar = semn
			def anulat():
				return cerere != _CERERE["t"] or _FIR["semn"] is not semn
			grupe, numere = _fir.proces.cere(cale, sem, anulat=anulat)
		else:
			# Data API without Enigma2, used by PC tools and parser probes.
			with open(cale, 'rb') as f:
				text = f.read().decode('utf-8', 'replace')
			grupe, numere = grupe_din_lamedb(text), numere_din_lamedb(text)
		if numere is None:
			raise ValueError('lamedb incomplet')
		v = _fotografie(grupe, numere, sem)
		if _sem_lamedb(director)[1] != sem:
			raise VarianteInLucru()
		with _PUBLICARE:
			if (_CERERE["t"][0] != generatie
					or (_semn is not None and _FIR["semn"] is not _semn)
					or (separat and anulat())):
				raise VarianteInLucru()
			_NUMERE = v._numere
			_MEMORIE["t"] = (sem, v)
		return v
	finally:
		_LACAT.release()


def uita():
	global _NUMERE
	with _PUBLICARE:
		veche = _CERERE["t"]
		_CERERE["t"] = (veche[0] + 1, veche[1], None)
		_MEMORIE["t"] = (None, None)
		_NUMERE = (None, {"tv": {}, "radio": {}}, {"tv": {}, "radio": {}})


# ---------------------------------------------------------------- groups thread

def porneste(intarziere=None, pas=None, director=None, asteapta=None):
	"""Once, at interface start (mytest.py): the thread that reads groups before the user opens the list. Second
	call does not start another thread (False). delay / step / directory / wait (wait function): for probes."""
	if _FIR["semn"] is not None:
		return False
	if director is not None:
		cale = os.path.abspath(director)
		if _CERERE["t"][1] != cale:
			_cerePregatire(director, None)
	semn = object()
	_FIR["semn"], _FIR["sem_gresit"], _FIR["eroare"] = semn, None, None
	args = (semn, INTARZIERE_FIR_S if intarziere is None else intarziere, PAS_FIR_S if pas is None else pas, director,
		asteapta or time.sleep)
	try:
		# without threading.Thread.start: it waits for the new thread to receive the Python lock (FRD, HdsStareOsd.Cititor)
		_fire_joase.start_new_thread(_fir, args)
	except Exception as e:
		_FIR["semn"] = None
		_jurnal("firul grupelor nu a pornit: %r" % (e,))
		return False
	return True


def opreste():
	"""Group thread exits at the next wake-up (tests)."""
	with _PUBLICARE:
		_FIR["semn"] = None
		veche = _CERERE["t"]
		_CERERE["t"] = (veche[0] + 1, veche[1], veche[2])


def _fir(semn, intarziere, pas, director, asteapta):
	try:
		asteapta(intarziere)
		while _FIR["semn"] is semn:
			# Another list can replace the target while the child reads the previous source.
			cerere = _CERERE["t"]
			tinta = cerere[1] or director
			try:
				variante(tinta, fundal=True, _cerere=cerere, _semn=semn)
				_FIR["eroare"] = None
			except VarianteInLucru:
				pass
			except Exception as e:
				# No fallback to parser in parent. The same error does not fill the
				# log; stable source is retried, including after child death.
				text = type(e).__name__
				if text != _FIR["eroare"]:
					_FIR["eroare"] = text
					_jurnal("pregatirea variantelor: %s" % text)
			if _FIR["semn"] is not semn:
				break
			asteapta(pas)
	finally:
		# The old thread does not close the reader of a thread restarted in the meantime.
		if _LACAT.acquire(False):
			try:
				p = getattr(_fir, 'proces', None)
				if p is not None and getattr(_fir, 'proprietar', None) is semn:
					_fir.proces = None
					_fir.proprietar = None
					p.inchide()
			finally:
				_LACAT.release()
		with _PUBLICARE:
			if _FIR["semn"] is semn:
				_FIR["semn"] = None


def alternative(ref):
	try:
		return variante().alternative(ref)
	except Exception as e:
		_jurnal("alternative: %r" % (e,))
		return []


def toate(ref):
	try:
		return variante().toate(ref)
	except Exception as e:
		_jurnal("variantele: %r" % (e,))
		return []


def ascunse(texte):
	try:
		return variante().ascunse(texte)
	except Exception as e:
		_jurnal("ascunse: %r" % (e,))
		return {}



def ascunseGata(texte):
	"""Same filtering, without waiting for the busy index on the interface thread."""
	return variante(asteapta=False).ascunse(texte)

def ascunse_pe_pozitii(tip):
	try:
		return variante().ascunse_pe_pozitii(tip)
	except Exception as e:
		_jurnal("numerele: %r" % (e,))
		return {}


def alege(ref):
	"""Variant chosen by the user at "Other variants": it shows from now on in lists."""
	try:
		v = variante()
		g = v.grupa(ref)
		k = X.cheie_din_ref(ref)
		if g is not None and k:
			stare().alege(g, k)
			return True
	except Exception as e:
		_jurnal("alegerea: %r" % (e,))
	return False


def noteaza(ref, merge):
	"""Reserve saw the channel with image (works=True) or crashed; only for channels with variants."""
	try:
		v = variante()
		k = X.cheie_din_ref(ref)
		if k and v.grupa(ref) is not None:
			return stare().noteaza(k, merge)
	except Exception as e:
		_jurnal("nota: %r" % (e,))
	return False
