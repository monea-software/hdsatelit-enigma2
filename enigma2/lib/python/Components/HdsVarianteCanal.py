# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Variantele aceluiasi canal pe acelasi satelit (alt transponder, alt SID, SD si HD, criptat si necriptat).

In listele facute din lamedb (Toate canalele, un satelit, un furnizor, blocurile listei "Sateliți") un canal gasit de
mai multe ori pe acelasi satelit se arata O SINGURA DATA; celelalte variante raman rezerva (trecerea singura pe
urmatoarea: Components/HdsDvbIRezerva.py, Paznic) si se aleg de mana la MENU, "Alte variante (N)". lamedb si buchetele
omului nu se schimba: gruparea e numai in afisare, iar buchetele (si numerele lor) raman cum le-a facut omul.

Aceeasi grupa: acelasi nume (normalizat ca in cautare, HdsIndexCanale.normalizeaza, fara un HD / FHD / SD la coada:
"Antena 1" si "Antena 1 HD"), aceeasi pozitie de satelit, acelasi fel (TV sau radio). Acelasi canal de pe alt satelit,
de pe cablu sau terestru ramane separat; un serviciu fara nume (numele facut la scanare, "12271H SID 0x200") nu intra.

Varianta aratata (prima din ordine()): intai una care nu a cazut ultima oara, apoi alegerea omului de la "Alte
variante", apoi necriptata, apoi una care a dat imagine (notata aici de rezerva sau masurata in baza unica,
HdsBazaCanale grupa vd), apoi cu furnizorul scris, apoi HD; la egalitate frecventa si SID-ul (aceeasi ordine la fiecare
citire). Notele rezervei (a cazut / a dat imagine) conteaza numai cu trecerea singura pe alta varianta pornita
(config.usage.hds_variante_singure, _noteRezerva): cu Nu (din fabrica) rezerva nu mai scrie note, iar cele vechi (0.7.7
le scria la fiecare canal care nu pornea, si dupa trezirea din standby cu tunerul inca neprins) ar fi tinut la
nesfarsit alta varianta in locul celei obisnuite.

Ce se tine minte (FISIER, mic, JSON): alegerea omului pe grupa si, pe canal, ora ultimei imagini si a ultimei cazute
vazute de rezerva. Scris sigur (temporar + fsync + os.replace), numai cand se schimba ceva; un fisier care nu se poate
citi nu se scrie peste.

Grupele se fac din textul lamedb (citire usoara: numai randurile serviciilor si pozitiile transponderelor), o data pe
semnatura fisierului (data in nanosecunde, marimea, inode-ul). Nimic din enigma2 la incarcare: probele de pe PC il
incarca direct.

Pregatirea grupelor foloseste un interpretor persistent cu prioritate mica. Firul parinte
primeste blocuri marginite si publica numai fotografia completa, cu sursa revalidata.
GUI nu asteapta lacatul parserului: foloseste fotografia sursei sau VarianteInLucru.
Numerele complete si filtrate apartin aceleiasi fotografii. Alegerile si notele raman
in parinte; schimbarea lor nu cere recitirea bazei neutre de preferinte.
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
except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
	import HdsIndexCanale as X

DIRECTOR = "/etc/enigma2"
LAMEDB = "lamedb"
FISIER = "/etc/enigma2/hds_variante_canale.json"
MAX_NOTE = 600
MAX_ALESE = 400
# Firul pregateste imediat numerele si grupele; reciteste numai dupa schimbarea lamedb.
INTARZIERE_FIR_S = 0.0
PAS_FIR_S = 1.0
_NUMERE = (None, {"tv": {}, "radio": {}}, {"tv": {}, "radio": {}})


def _cedeaza(numar):
	# Predare scurta a GIL-ului, fara pauze lungi care ar cobori frecventa placii.
	if not (numar & 63) and threading.current_thread() is not threading.main_thread():
		time.sleep(0.001)


def _ascuns(date):
	"""Steagul dxDontShow din lamedb este hexazecimal, ca in nucleu."""
	flags = 0
	for camp in date.split(","):
		if camp.startswith("f:"):
			try:
				flags = int(camp[2:], 16)
			except ValueError:
				pass
	return bool(flags & 2)


def numere_din_lamedb(text):
	"""Numerele antetelor, intr-o trecere, fara getName pe fiecare serviciu."""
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
		if not randuri[i + 1] or randuri[i + 1] == "(...)" or _ascuns(randuri[i + 2]):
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
	"""None fara fir sau pana termina firul prima citire (lista ia atunci calea de rezerva, corecta); altfel ultima vedere
	completa, fara lacat sau citire. PRF0312A (recenzia REV-PRF0312A, T2-2): firul porneste acum dupa poarta pornirii, deci lista
	poate fi deschisa intre pornirea lui si sfarsitul primei citiri; {} de atunci ar fi aratat antetele fara numar."""
	if _FIR["semn"] is None or _NUMERE[0] is None:
		return None
	sem, v = _MEMORIE["t"]
	if _proces_separat() and (v is None or sem != _CERERE["t"][2]):
		return None
	n = getattr(v, '_numere', _NUMERE)
	return n[2 if toateVariantele() else 1][tip]


# tipurile cu imagine HD dupa EN 300 468 (MPEG-2 HD, H.264 HD, H.265, H.265 UHD)
TIPURI_HD = frozenset((0x11, 0x19, 0x1F, 0x20))
# HD / FHD / SD la coada numelui (cuvant intreg, si in paranteze): "TLC HD", "Kanal Yek SD", "Pro TV (HD)"; 4K si UHD
# raman in nume (de cele mai multe ori alt program)
_SUFIX = r"^(.*?[^\s_.\-(\[])[\s_.\-]*[(\[]?\s*(?:F?HD|SD)\s*[)\]]?\s*$"
_HD_IN_NUME = r"(?<![0-9a-z])(f?hd|uhd|4k)(?![0-9a-z])"


@lru_cache(maxsize=2)
def _expresie(text):
	# Pregatirea grupelor o cere prima, pe lucrator, dupa importul modulului.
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
	"""Numele fara HD / FHD / SD la coada ("Antena 1 HD" -> "Antena 1"); un nume care ar ramane prea scurt (sub doua
	litere sau cifre) ramane intreg."""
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
	return "%s|%d|%s" % (X.normalizeaza(nume_de_baza(nume)), poz, tip)


class Varianta(object):
	__slots__ = ("ref", "cheie", "nume", "poz", "tip", "criptat", "furnizor", "hd", "tp", "tpk", "frecv", "sid",
		"stype", "grupa")

	def __init__(self, ref, cheie, nume, poz, tip, criptat, furnizor, hd, tp, tpk, frecv, sid, stype, grupa):
		self.ref = ref                  # referinta, scrisa ca nucleul ("1:0:19:283D:3FB:1:C00000:0:0:0:")
		self.cheie = cheie              # "sid:ns:tsid:onid" (HdsIndexCanale.cheie_din_ref)
		self.nume = nume
		self.poz = poz
		self.tip = tip                  # 'tv' sau 'radio'
		self.criptat = criptat
		self.furnizor = furnizor        # furnizorul din SDT ('' pentru cel facut la scanare din transponder)
		self.hd = hd
		self.tp = tp                    # "11538 H"
		self.tpk = tpk                  # "ns:tsid:onid": acelasi transponder
		self.frecv = frecv
		self.sid = sid
		self.stype = stype
		self.grupa = grupa

	def __repr__(self):
		return "Varianta(%r, %r)" % (self.nume, self.ref)


# ---------------------------------------------------------------- citirea usoara a lamedb

def _transpondere(randuri, i, n):
	"""-> ({(ns, tsid, onid) si textul cheii ("00c00000:03fb:0001"): (poz, tp, frecv)}, indicele de dupa "end")."""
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
	"""Textul lamedb -> {cheia grupei: [Varianta]} numai pentru grupele cu cel putin doua variante. Un fisier care nu se
	intelege da {}."""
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
	norm = X.normalizeaza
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
		if len(p) < 6 or not nume:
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
		# cheile din lamedb au aceeasi forma la transpondere si la servicii (lib/dvb/db.cpp: %08x:%04x:%04x)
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
		coada = nume[-3:].lower()
		baza = nume_de_baza(nume) if (coada[-2:] in ("hd", "sd") or coada[-1:] in (")", "]")) else nume
		g = "%s|%d|%s" % (norm(baza), poz, tip)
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
		if len(variante) >= 2:
			rez[g] = variante
	return rez


# ---------------------------------------------------------------- starea tinuta minte (alegerile si notele)

class Stare(object):
	def __init__(self, cale=FISIER, ceas=None):
		self.cale = cale
		self.ceas = ceas or time.time
		self.ales = {}      # grupa -> cheia variantei alese de om
		self.note = {}      # cheia canalului -> [ora ultimei imagini, ora ultimei cazute]
		self.versiune = 0
		self._citit = False
		self._numai_citire = False

	def _asigura(self):
		if self._citit:
			return
		self._citit = True
		if not self.cale:
			# numai in memorie (probele)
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
				# un fisier care nu s-a putut citi nu se scrie peste (ce se afla ramane in memorie)
				self._numai_citire = True
				_jurnal("nu pot citi %s: %s" % (self.cale, e))
		except ValueError as e:
			_jurnal("%s stricat (%s): il scriu din nou" % (self.cale, e))
		self.versiune += 1

	def alegere(self, grupa):
		self._asigura()
		return self.ales.get(grupa)

	def nota(self, cheie):
		self._asigura()
		return self.note.get(cheie)

	def alege(self, grupa, cheie):
		self._asigura()
		self.ales[grupa] = cheie
		# alegerea omului incepe curata: o cazuta veche a variantei nu o mai trimite la urma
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
			# era deja bun: nicio scriere pentru fiecare vizionare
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


# ---------------------------------------------------------------- grupele, ordinea si listele

def _noteRezerva():
	"""True cand notele rezervei intra in ordine: setarea config.usage.hds_variante_singure (Components/HdsListaSetari.py)
	pornita, sau fara enigma2 / fara setare (probele de pe PC, ca inainte)."""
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
	"""Grupele unui lamedb, cu ordinea variantelor (stare: alegerile si notele; stiute(): cheile cu imagine masurata)."""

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
		"""Variantele grupei, prima cea aratata."""
		lista = self.grupe.get(g)
		if not lista:
			return []
		stiute, note, versiune = self._contextOrdine() if _context is None else _context
		if versiune != self._versiune:
			self._ordini = {}
			self._versiune = versiune
		o = self._ordini.get(g)
		if o is None:
			ales = self.stare.alegere(g)
			o = sorted(lista, key=lambda v: self._cheie_ordine(v, ales, stiute, note))
			self._ordini[g] = o
		return o

	def grupa(self, ref):
		"""Cheia grupei unei referinte (text), sau None."""
		if not ref:
			return None
		g = self.pe_ref.get(ref)
		if g is not None:
			return g
		k = X.cheie_din_ref(ref)
		return self.pe_cheie.get(k) if k else None

	def toate(self, ref):
		"""Toate variantele canalului (si el), in ordine; [] pentru un canal fara variante."""
		g = self.grupa(ref)
		return list(self.ordine(g)) if g is not None else []

	def alternative(self, ref):
		"""Celelalte variante ale canalului, in ordine."""
		k = X.cheie_din_ref(ref) if ref else None
		return [v for v in self.toate(ref) if v.cheie != k]

	def ascunse(self, texte):
		"""texte: referintele unei liste (in orice ordine) -> {referinta ascunsa: referinta aratata in locul ei}: dintre
		variantele aceleiasi grupe aflate in lista ramane prima in ordine, celelalte se ascund."""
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
			# Aceeasi fotografie pentru intreaga lista, nu cate o citire a bazei si
			# a setarilor pentru fiecare grupa a aceluiasi apel.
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
		"""{pozitie: cate variante se ascund} in lista unui satelit, pentru felul dat ('tv' / 'radio')."""
		if toateVariantele():
			return {}
		rez = {}
		for g, lista in self.grupe.items():
			if lista[0].tip == tip:
				rez[lista[0].poz] = rez.get(lista[0].poz, 0) + len(lista) - 1
		return rez

	def aratata(self, ref):
		"""Varianta aratata in locul referintei (in liste cu toate variantele grupei), sau None."""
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
	"""Canalele editorului de canale (Components/HdsEditorCanale.CanalInfo: cheie, ref, nume, poz, tip, acces, furnizor,
	frecv, sid, stype, tp_cheie, tp_text) -> {cheie: (numarul grupei, locul in grupa)}, numai pentru grupele cu cel putin
	doua variante; aceeasi grupa si aceeasi ordine ca listele (grupe_din_lamedb, Variante.ordine)."""
	pe_grupa = {}
	for c in canale:
		yield
		poz = getattr(c, "poz", None)
		if not isinstance(poz, int) or isinstance(poz, bool) or not 0 <= poz < 3600:
			continue
		tip = getattr(c, "tip", "")
		nume = (getattr(c, "nume", "") or "").strip()
		if tip not in ("tv", "radio") or not nume or (" SID 0x" in nume and X._NUME_SCANARE.match(nume)):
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
		grupe[g] = variante
	v = Variante(grupe, stare_ if stare_ is not None else stare(), stiute or _stiute)
	rez = {}
	for n, g in enumerate(sorted(grupe), 1):
		for loc, x in enumerate(v.ordine(g)):
			yield
			rez[x.cheie] = (n, loc)
	return rez


def text_varianta(v, acum=False):
	"""Randul unei variante in alegerea de la MENU si in web: numele, transponderul, furnizorul (altfel SID-ul), FTA sau
	Criptat."""
	parti = [v.nume]
	if v.tp:
		parti.append(v.tp)
	parti.append(v.furnizor or "SID %d" % v.sid)
	parti.append(_t(T_CRIPTAT) if v.criptat else "FTA")
	if acum:
		parti.append(_t(T_ACUM))
	return u" · ".join(parti)


# ---------------------------------------------------------------- instanta procesului (receptorul)

# (semnatura lamedb, Variante): un singur tuplu, schimbat dintr-o data (firul grupelor si interfata il citesc fara lacat)
_MEMORIE = {"t": (None, None)}
# Numai lucratorii se serializeaza aici; GUI nu ia niciodata lacatul in modul separat.
_LACAT = threading.Lock()
# Numai schimbari de tupluri, fara I/O, parser, callback sau asteptarea copilului.
_PUBLICARE = threading.Lock()
# firul grupelor: "semn" e al firului care merge acum (opreste() il sterge, firul iese la urmatoarea trezire)
_FIR = {"semn": None, "eroare": None, "sem_gresit": None}
_CERERE = {"t": (0, None, None)}
_STARE = []
_STIUTE = {"cheie": None, "set": frozenset()}


def stare():
	if not _STARE:
		_STARE.append(Stare(cale=FISIER))
	return _STARE[0]


def setareSchimbata():
	"""Trecerea singura pornita sau oprita schimba ordinea (notele rezervei, _noteRezerva): o versiune noua a starii reface
	listele care o tin minte (ChannelSelection.hdsSemnaturaUmplerii, editorul de canale, pagina web), fara scriere pe disc."""
	stare().versiune += 1


def _semnatura(cale):
	"""(data in ns, marime, inode) sau None. Nucleul scrie lamedb pe loc (lib/dvb/db.cpp saveServicelist, fopen "w"),
	deci data intreaga in secunde nu ajunge: doua scrieri in aceeasi secunda cu aceeasi marime ar parea acelasi fisier."""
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
	"""Cheile canalelor cu imagine masurata in baza unica (grupa vd), numai daca baza procesului exista deja; tinute
	pana la urmatoarea schimbare a grupei vd."""
	try:
		import sys
		B = sys.modules.get("Components.HdsBazaCanale") or sys.modules.get("HdsBazaCanale")
		b = B.baza_existenta() if B is not None else None
		if b is None:
			return _STIUTE["set"]
		cheie = (id(b), b.versiune_grupe(("vd",)))
		if cheie != _STIUTE["cheie"]:
			nou = frozenset(b.chei_cu(("vd",)))
			# PRF0112C: o masurare noua a unui canal deja masurat schimba versiunea grupei, nu si multimea cheilor; acelasi
			# obiect ramane, deci ordinile tinute minte (Variante.ordine, dupa id(stiute)) nu se mai refac la fiecare
			# deschidere a listei dupa un zap
			if nou != _STIUTE["set"]:
				_STIUTE["set"] = nou
			_STIUTE["cheie"] = cheie
	except Exception as e:
		_jurnal("baza unica: %r" % (e,))
	return _STIUTE["set"]



class VarianteInLucru(Exception):
	"""Indexul este pregatit de alt apelant; interfata poate reveni mai tarziu."""


def _proces_separat():
	return os.name == 'posix' and 'enigma' in sys.modules


def _scrie_cache_variante(cale):
	"""Numai in interpretorul separat: citirea sursei si pregatirea persistenta."""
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
			f.write(json.dumps(['hds-variante', 1, list(sem)]) + '\n')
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
	"""Desfacere scurta pe lucrator, cu cedare dupa fiecare grupa."""
	grupe, numere = {}, None
	with open(cale + '.hds-variante', encoding='utf-8') as f:
		if json.loads(f.readline()) != ['hds-variante', 1, list(sem)]:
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
	"""O singura tinta. Actualizarea lucratorului este conditionata de generatie."""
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
	"""Fotografia completa; pe GUI rece se reia sigur, fara asteptare pe parser."""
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
			# API de date fara Enigma2, utilizat de uneltele PC si probele parserului.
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


# ---------------------------------------------------------------- firul grupelor

def porneste(intarziere=None, pas=None, director=None, asteapta=None):
	"""O data, la pornirea interfetei (mytest.py): firul care citeste grupele inainte ca omul sa deschida lista. A doua
	chemare nu porneste alt fir (False). intarziere / pas / director / asteapta (functia de asteptare): pentru probe."""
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
		# fara threading.Thread.start: el asteapta ca firul nou sa primeasca lacatul Python (FRD, HdsStareOsd.Cititor)
		_fire_joase.start_new_thread(_fir, args)
	except Exception as e:
		_FIR["semn"] = None
		_jurnal("firul grupelor nu a pornit: %r" % (e,))
		return False
	return True


def opreste():
	"""Firul grupelor iese la urmatoarea trezire (probele)."""
	with _PUBLICARE:
		_FIR["semn"] = None
		veche = _CERERE["t"]
		_CERERE["t"] = (veche[0] + 1, veche[1], veche[2])


def _fir(semn, intarziere, pas, director, asteapta):
	try:
		asteapta(intarziere)
		while _FIR["semn"] is semn:
			# O alta lista poate inlocui tinta cat copilul citeste sursa precedenta.
			cerere = _CERERE["t"]
			tinta = cerere[1] or director
			try:
				variante(tinta, fundal=True, _cerere=cerere, _semn=semn)
				_FIR["eroare"] = None
			except VarianteInLucru:
				pass
			except Exception as e:
				# Niciun fallback la parser in parinte. Aceeasi eroare nu umple jurnalul;
				# sursa stabila este reincercata, inclusiv dupa moartea copilului.
				text = type(e).__name__
				if text != _FIR["eroare"]:
					_FIR["eroare"] = text
					_jurnal("pregatirea variantelor: %s" % text)
			if _FIR["semn"] is not semn:
				break
			asteapta(pas)
	finally:
		# Vechiul fir nu inchide cititorul unui fir repornit intre timp.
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
	"""Aceeasi filtrare, fara asteptarea indexului ocupat pe firul interfetei."""
	return variante(asteapta=False).ascunse(texte)

def ascunse_pe_pozitii(tip):
	try:
		return variante().ascunse_pe_pozitii(tip)
	except Exception as e:
		_jurnal("numerele: %r" % (e,))
		return {}


def alege(ref):
	"""Varianta aleasa de om la "Alte variante": ea se arata de acum in liste."""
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
	"""Rezerva a vazut canalul cu imagine (merge=True) sau cazut; numai pentru canalele cu variante."""
	try:
		v = variante()
		k = X.cheie_din_ref(ref)
		if k and v.grupa(ref) is not None:
			return stare().noteaza(k, merge)
	except Exception as e:
		_jurnal("nota: %r" % (e,))
	return False
