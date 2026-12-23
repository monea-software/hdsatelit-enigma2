# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEditorSateliti.py: list of satellites and their transponders (satellites.xml) for the channel editor (web
# page /channel-editor, advanced mode): reading, new / changed / deleted satellite, new / changed / deleted
# transponder, writing with backup and reloading in NimManager.
#
# LOCATION: the kernel reads /etc/enigma2/satellites.xml when it exists, otherwise /etc/tuxbox/satellites.xml (lib/dvb/db.cpp,
# eDVBDB::readSatellites; same rule in HdsEditorCanaleDate.cale_sateliti(), so the editor writes the read file), called from
# NimManager.readTransponders at boot. The tree is strictly libxml2 (lib/base/xmltree.h: xmlReadFile without RECOVER): a bad
# file means no satellites, so nothing is written without re-reading it and verifying the format (expat). The kernel takes
# as a satellite any child of the root with name and position (west with minus becomes 3600 + x) and as a transponder
# any child of the satellite with frequency, symbol_rate and polarization (without one of them it is skipped without
# a message); other attributes have default values (DVB-S, QPSK, FEC auto). Here we work with <sat> and <transponder>;
# the rest (declaration, comments, other elements, unknown attributes) are preserved.
#
# READING AND WRITING: the file is split into pieces (text, comments, tags) and each element keeps its read text. When
# writing, an unchanged element comes out byte by byte from the read text; a changed one is recreated, with unchanged
# attributes in their read form and order, new ones at the end, with spaces taken from neighbors. A file read and written
# without changes comes out identical. Encoding comes from the declaration (UTF-8 default); what does not fit in it is
# written as &#N;.
#
# DUPLICATES: two transponders of the same satellite are one if they have the same polarization, frequencies within at
# most DOI_MHZ and the same stream (is_id and t2mi_plp_id: streams of a multistream are on the same frequency). The rule
# applies only to a new transponder and one whose frequency, polarization, or stream is changed: regular lists have
# close pairs (DVB-S and DVB-S2 on the same frequency) that remain as they are.
#
# RELOADING (reincarca): NimManager holds the list of satellites (satList), and the choices from the tuner settings were
# made once, at boot, from it: diseqcA..D are read by the index from the list at boot (getSatListForNim:
# satList[diseqcA.index - 1]), and the advanced mode has one section per position (advanced.sat[position] in
# SecConfigure.update). A new or deleted satellite shifts indices or leaves a position without a section, so then nothing
# is touched and the new list is seen after restarting the interface. When positions remain the same (name,
# flags, transponders), the list is read again and put into NimManager; transponders is another object,
# so Components/HdsMotorPlafon.py can put the motor's transponders back into the kernel. Names from tuner configuration
# choices remain those from boot.
#
# Nothing from enigma2 during loading: module is tested on PC.

import os
import re
import stat
import time
import zlib

try:
	from Components import HdsEditorCanaleDate as D
except ImportError:  # on PC, in tests
	import HdsEditorCanaleDate as D

try:
	try:
		from Components.HdsEditorCanale import Eroare as _EroareEditor
	except ImportError:
		from HdsEditorCanale import Eroare as _EroareEditor
except Exception:
	_EroareEditor = None

CALE = D.SATELITI                     # /etc/tuxbox/satellites.xml; kernel reads D.cale_sateliti() (first /etc/enigma2)
DOSAR_COPII = "/etc/enigma2/hds-copii-canale"
MAX_COPII = 5
LOC_MINIM = 512 * 1024
DOI_MHZ = 2000                        # kHz
LUNGIME_NUME = 100

FRECVENTA = (2000000, 30000000)       # kHz: from S-band to Ka-band
RATA = (50000, 70000000)              # symbols per second
POLARIZARI = {"H": 0, "V": 1, "L": 2, "R": 3}
LITERA_POL = {0: "H", 1: "V", 2: "L", 3: "R"}
SISTEME = {"DVB-S": 0, "DVB-S2": 1}
MODULATII_DVBS = (0, 1)               # Auto, QPSK
FEC_DVBS = (0, 1, 2, 3, 4, 5)         # Auto, 1/2, 2/3, 3/4, 5/6, 7/8
# other values read by kernel as numbers (lib/dvb/db.cpp), with the received interval
INTERVALE = {
	"fec_inner": (0, 15), "modulation": (0, 9), "rolloff": (0, 2), "pilot": (0, 2), "inversion": (0, 2),
	"is_id": (-1, 255), "pls_mode": (0, 2), "pls_code": (0, 0x3FFFF), "t2mi_plp_id": (-1, 255),
	"t2mi_pid": (0, 8191), "tsid": (-1, 65535), "onid": (-1, 65535)}
# order of attributes for a new transponder (the one from regular lists), then unknown ones
ORDINE_TP = ("frequency", "symbol_rate", "polarization", "fec_inner", "system", "modulation", "rolloff", "pilot",
	"inversion", "is_id", "pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid", "tsid", "onid")
OBLIGATORII = ("frequency", "symbol_rate", "polarization")
# kernel default values, written to a new transponder that lacks them: FEC auto, DVB-S, QPSK
IMPLICITE_TP = (("fec_inner", "0"), ("system", "0"), ("modulation", "1"))
FLAGS_IMPLICIT = 1                    # of standard lists

_NUME = r"[A-Za-z_:][-A-Za-z0-9_.:]*"
_VAL = r"(?:\"[^\"]*\"|'[^']*')"
_START = re.compile(r"<(%s)((?:\s+%s\s*=\s*%s)*)(\s*/?)>" % (_NUME, _NUME, _VAL))
_ATR = re.compile(r"(\s+)(%s)\s*=\s*(%s)" % (_NUME, _VAL))
_END = re.compile(r"</(%s)\s*>" % _NUME)
_NUME_ATR = re.compile(r"^[A-Za-z_][-A-Za-z0-9_.]*$")
_ENT = re.compile(r"&(#[0-9]+|#[xX][0-9A-Fa-f]+|amp|lt|gt|quot|apos);")
_ENT_NUME = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}
_DECLARATIE = re.compile(br"^(?:\xef\xbb\xbf)?\s*<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)[\"']")
_POZ_TEXT = re.compile(r"^(\d{1,3}(?:\.\d)?)([EW])$")
_POZ_NUMAR = re.compile(r"^-?\d{1,4}$")
_COPIE = re.compile(r"^satellites-(\d{8}-\d{6})(?:-(\d+))?\.xml$")


def _t(text):
	"""Translation of enigma2 (_ from builtins); on PC text as is."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsEditorSateliti] %s" % text)


if _EroareEditor is not None:
	class Eroare(_EroareEditor):
		"""An operation that cannot be performed; mesaj() is the text for the user (translated). Child of the editor error,
		so the web page treats it the same."""
else:
	class Eroare(Exception):
		"""An operation that cannot be performed; message() is the text for the user (translated)."""

		def __init__(self, mesaj):
			Exception.__init__(self, mesaj)
			self.text = mesaj

		def mesaj(self):
			return self.text


# ---------------------------------------------------------------- texts and values

def _dez(valoare):
	"""Value of an attribute as seen by an XML parser: white spaces become space, entities are replaced."""
	valoare = valoare.replace("\r\n", " ").replace("\t", " ").replace("\n", " ").replace("\r", " ")

	def inlocuieste(m):
		e = m.group(1)
		if e[0] == "#":
			try:
				return chr(int(e[2:], 16) if e[1] in "xX" else int(e[1:]))
			except (ValueError, OverflowError):
				return m.group(0)
		return _ENT_NUME[e]
	return _ENT.sub(inlocuieste, valoare)


def _scapa(valoare, codare):
	"""Value written in an attribute between double quotes."""
	rez = []
	for c in valoare:
		if c == "&":
			rez.append("&amp;")
		elif c == "<":
			rez.append("&lt;")
		elif c == ">":
			rez.append("&gt;")
		elif c == '"':
			rez.append("&quot;")
		elif c in "\t\n\r":
			rez.append("&#%d;" % ord(c))
		elif ord(c) < 128:
			rez.append(c)
		else:
			try:
				c.encode(codare)
				rez.append(c)
			except (UnicodeError, LookupError):
				rez.append("&#%d;" % ord(c))
	return "".join(rez)


def _bun_de_scris(text):
	"""No control characters and no half-pairs (cannot be written in an XML file)."""
	for c in text:
		o = ord(c)
		if o < 32 or 0xD800 <= o <= 0xDFFF or o in (0xFFFE, 0xFFFF):
			return False
	return True


def _intreg(nume, valoare):
	if isinstance(valoare, bool):
		raise Eroare(_t("Valoarea pentru %s trebuie să fie un număr întreg.") % nume)
	if isinstance(valoare, int):
		return valoare
	try:
		return int(("%s" % (valoare,)).strip(), 10)
	except ValueError:
		raise Eroare(_t("Valoarea pentru %s trebuie să fie un număr întreg.") % nume)


def _int_sau_none(text):
	try:
		return int(text, 10)
	except (TypeError, ValueError):
		return None


def norm(poz):
	"""Position as in NimManager: 0..3599 (west with minus in file becomes 3600 + x)."""
	return poz + 3600 if poz < 0 else poz


def pozitie(valoare):
	"""192, "192", "-300", "3300", "19.2E", "19,2°E", "30W", "30.0 W" -> position written in file: tenths of a degree, west
	with minus (192, -300). A number between 1801 and 3599 is the west written as in NimManager. Otherwise Error."""
	if isinstance(valoare, bool):
		raise Eroare(_t("Poziția „%s” nu e bună. Scrie-o ca 19,2E sau 30,0W.") % (valoare,))
	if isinstance(valoare, int):
		p = valoare
	else:
		text = ("%s" % (valoare,)).strip().upper().replace(",", ".").replace(u"°", "").replace(" ", "")
		m = _POZ_TEXT.match(text)
		if m:
			p = int(round(float(m.group(1)) * 10))
			if p > 1800:
				raise Eroare(_t("Poziția trebuie să fie între 180,0W și 180,0E."))
			if m.group(2) == "W":
				p = -p
		elif _POZ_NUMAR.match(text):
			p = int(text)
		else:
			raise Eroare(_t("Poziția „%s” nu e bună. Scrie-o ca 19,2E sau 30,0W.") % (valoare,))
	if 1800 < p < 3600:
		p -= 3600
	if not -1800 <= p <= 1800:
		raise Eroare(_t("Poziția trebuie să fie între 180,0W și 180,0E."))
	return p


def _text_frecventa(khz):
	if khz % 1000 == 0:
		return "%d" % (khz // 1000)
	return ("%.3f" % (khz / 1000.0)).rstrip("0").rstrip(".").replace(".", ",")


# ---------------------------------------------------------------- elements

class _Element(object):
	"""An element from the file. attr: [[name, value, raw]], with raw = read text of the attribute (with preceding
	space), None after a change. children: text (str) and elements, in file order. tail: what stands between the
	last attribute and ">" (" /", "/", "")."""

	def __init__(self, tag, atr=None, gol=False, start=None, coada=None):
		self.tag = tag
		self.atr = atr if atr is not None else []
		self.copii = []
		self.gol = gol
		self._start = start
		self._coada = coada
		self._sfarsit = None
		self._orig = self._semn() if start is not None else None

	def _semn(self):
		return (tuple((a[0], a[1]) for a in self.atr), self.gol)

	@property
	def atribute(self):
		"""[(name, value)] as text, in file order."""
		return [(a[0], a[1]) for a in self.atr]

	def get(self, nume, implicit=None):
		for a in self.atr:
			if a[0] == nume:
				return a[1]
		return implicit

	def _pune(self, nume, valoare):
		for a in self.atr:
			if a[0] == nume:
				if a[1] != valoare:
					a[1], a[2] = valoare, None
				return
		self.atr.append([nume, valoare, None])

	def _eticheta(self, codare):
		parti = ["<", self.tag]
		for nume, valoare, brut in self.atr:
			parti.append(brut if brut is not None else ' %s="%s"' % (nume, _scapa(valoare, codare)))
		coada = self._coada
		if self.gol:
			parti.append(coada if coada and "/" in coada else " /")
		elif coada and "/" not in coada:
			parti.append(coada)
		parti.append(">")
		return "".join(parti)

	def _text(self, out, codare):
		if self._start is not None and self._semn() == self._orig:
			out.append(self._start)
		else:
			out.append(self._eticheta(codare))
		if not self.gol:
			for c in self.copii:
				if isinstance(c, str):
					out.append(c)
				else:
					c._text(out, codare)
			out.append(self._sfarsit or "</%s>" % self.tag)


class Transponder(_Element):
	"""A <transponder>: attributes as text (attributes, get); frequency, symbol_rate, polarization... as text or None."""

	def __getattr__(self, nume):
		if nume in ORDINE_TP:
			return self.get(nume)
		raise AttributeError(nume)

	def _identitate(self):
		"""(polarization, frequency kHz, is_id, t2mi_plp_id) for the duplicate rule; None without frequency/polarization."""
		f, p = _int_sau_none(self.get("frequency")), _int_sau_none(self.get("polarization"))
		if f is None or p is None:
			return None
		isi, plp = _int_sau_none(self.get("is_id")), _int_sau_none(self.get("t2mi_plp_id"))
		return (p, f, isi if isi is not None and 0 <= isi <= 255 else -1,
			plp if plp is not None and 0 <= plp <= 255 else -1)


class Satelit(_Element):
	"""A <sat>: name, flags (text or None), position (integer, as in file), pos (0..3599), transponders."""

	@property
	def name(self):
		return self.get("name", "")

	@property
	def flags(self):
		return self.get("flags")

	@property
	def position(self):
		return _int_sau_none(self.get("position"))

	@property
	def poz(self):
		p = self.position
		return None if p is None else norm(p)

	@property
	def transpondere(self):
		return [c for c in self.copii if isinstance(c, Transponder)]

	def chei(self):
		"""[(key, transponder)]. The key comes from content (frequency, polarization and sum of all attributes), so
		it is the same on a new file read, and an old key does not hit another transponder; two identical
		transponders receive #2, #3."""
		vazute = {}
		rez = []
		for tp in self.transpondere:
			semn = "\x00".join("%s=%s" % a for a in tp.atribute).encode("utf-8", "surrogatepass")
			k = "%s-%s-%08x" % (tp.get("frequency", ""), tp.get("polarization", ""), zlib.crc32(semn) & 0xFFFFFFFF)
			n = vazute.get(k, 0) + 1
			vazute[k] = n
			rez.append((k if n == 1 else "%s#%d" % (k, n), tp))
		return rez

	def cheie(self, tp):
		for k, t in self.chei():
			if t is tp:
				return k
		return None

	def transponder(self, cheie):
		for k, t in self.chei():
			if k == cheie:
				return t
		raise Eroare(_t("Transponderul nu mai există pe %s. Deschide din nou lista.") % D.text_pozitie(self.poz))


def _fabrica(tag, parinte, radacina):
	if tag == "sat" and radacina is not None and parinte is radacina:
		return Satelit
	if tag == "transponder" and isinstance(parinte, Satelit):
		return Transponder
	return _Element


# ---------------------------------------------------------------- reading

def _codarea(date):
	"""(encoding, errors) for decode and encode: from declaration, UTF-8 default."""
	m = _DECLARATIE.match(date)
	nume = m.group(1).decode("ascii").lower().replace("_", "-") if m else "utf-8"
	if nume in ("utf-8", "utf8"):
		return "utf-8", "surrogateescape"
	if nume in ("iso-8859-1", "latin-1", "latin1", "iso8859-1", "l1"):
		return "latin-1", "strict"
	try:
		date.decode(nume)
		return nume, "strict"
	except (LookupError, UnicodeError):
		return "latin-1", "strict"   # each byte remains itself


class _Stricat(Exception):
	def __init__(self, rand):
		Exception.__init__(self, rand)
		self.rand = rand


def _analizeaza(text):
	"""text -> (first-level pieces, root). Raises _Stricat(row) to a form I don't understand."""
	noduri = []
	stiva = []
	radacina = None
	i, n = 0, len(text)

	def adauga(x):
		(stiva[-1].copii if stiva else noduri).append(x)

	def rand(k):
		return text.count("\n", 0, k) + 1
	while i < n:
		j = text.find("<", i)
		if j < 0:
			j = n
		if j > i:
			adauga(text[i:j])
			i = j
			continue
		if text.startswith("<!--", i):
			k = text.find("-->", i + 4)
			if k < 0:
				raise _Stricat(rand(i))
			adauga(text[i:k + 3])
			i = k + 3
		elif text.startswith("<?", i):
			k = text.find("?>", i + 2)
			if k < 0:
				raise _Stricat(rand(i))
			adauga(text[i:k + 2])
			i = k + 2
		elif text.startswith("<![CDATA[", i):
			k = text.find("]]>", i + 9)
			if k < 0:
				raise _Stricat(rand(i))
			adauga(text[i:k + 3])
			i = k + 3
		elif text.startswith("<!", i):
			k = text.find(">", i)
			if k >= 0 and "[" in text[i:k]:
				k = text.find("]>", i)
				k = k + 1 if k >= 0 else -1
			if k < 0:
				raise _Stricat(rand(i))
			adauga(text[i:k + 1])
			i = k + 1
		elif text.startswith("</", i):
			m = _END.match(text, i)
			if not m or not stiva or stiva[-1].tag != m.group(1):
				raise _Stricat(rand(i))
			stiva.pop()._sfarsit = m.group(0)
			i = m.end()
		else:
			m = _START.match(text, i)
			if not m:
				raise _Stricat(rand(i))
			atr = []
			vazute = set()
			for a in _ATR.finditer(m.group(2)):
				nume = a.group(2)
				if nume in vazute:
					raise _Stricat(rand(i))
				vazute.add(nume)
				atr.append([nume, _dez(a.group(3)[1:-1]), a.group(0)])
			gol = m.group(3).endswith("/")
			parinte = stiva[-1] if stiva else None
			if parinte is None and radacina is not None:
				raise _Stricat(rand(i))      # second element on the first level
			el = _fabrica(m.group(1), parinte, radacina)(m.group(1), atr, gol, m.group(0), m.group(3))
			adauga(el)
			if parinte is None:
				radacina = el
			if not gol:
				stiva.append(el)
			i = m.end()
	if stiva:
		raise _Stricat(rand(n))
	return noduri, radacina


class Sateliti(object):
	"""List of satellites read from a satellites.xml. list: satellites used by the kernel (<sat> with name and
	integer position), in file order. Operations change the object in place; a wrong value raises Error (with
	text for user) before any change."""

	def __init__(self, date, cale=None):
		self.cale = cale
		self.codare, self._erori = _codarea(date)
		text = date.decode(self.codare, self._erori)
		try:
			self._noduri, self._radacina = _analizeaza(text)
		except _Stricat as e:
			raise Eroare(_t("Lista sateliților (%s) nu se poate citi: e stricată pe rândul %d.") % (cale or "-", e.rand))
		if self._radacina is None:
			raise Eroare(_t("Lista sateliților (%s) e goală sau nu are forma unui satellites.xml.") % (cale or "-"))
		self._original = date
		self._nl = "\r\n" if "\r\n" in text else "\n"
		self.schimbari = 0

	# ------------------------------------------------ view

	@property
	def lista(self):
		return [c for c in self._radacina.copii if isinstance(c, Satelit) and c.poz is not None and
			c.get("name") is not None]

	def gaseste(self, poz):
		"""Satellite from `poz` (0..3599, as in file or as text: 192, -300, 3300, "30W") or None."""
		try:
			p = norm(pozitie(poz))
		except Eroare:
			return None
		for s in self.lista:
			if s.poz == p:
				return s
		return None

	def satelit(self, poz):
		"""As find, but Error when it does not exist."""
		s = self.gaseste(poz)
		if s is None:
			try:
				text = D.text_pozitie(norm(pozitie(poz)))
			except Eroare:
				text = "%s" % (poz,)
			raise Eroare(_t("Nu există niciun satelit pe %s.") % text)
		return s

	def octeti(self):
		"""Current file, as bytes."""
		out = []
		for c in self._noduri:
			if isinstance(c, str):
				out.append(c)
			else:
				c._text(out, self.codare)
		return "".join(out).encode(self.codare, self._erori)

	def structura(self):
		"""[(satellite attributes, [attributes of each transponder])] of all <sat>, for comparisons."""
		return [(tuple(s.atribute), [tuple(t.atribute) for t in s.transpondere])
			for s in self._radacina.copii if isinstance(s, Satelit)]

	# ------------------------------------------------ spaces

	def _spatiu_sat(self):
		copii = self._radacina.copii
		for i, c in enumerate(copii):
			if isinstance(c, Satelit) and i > 0 and isinstance(copii[i - 1], str) and not copii[i - 1].strip():
				return copii[i - 1]
		return self._nl + "\t"

	def _spatiu_tp(self):
		for s in self._radacina.copii:
			if isinstance(s, Satelit):
				for i, c in enumerate(s.copii):
					if isinstance(c, Transponder) and i > 0 and isinstance(s.copii[i - 1], str) and \
							not s.copii[i - 1].strip():
						return s.copii[i - 1]
		return self._spatiu_sat() + "\t"

	def _coada_tp(self):
		for s in self._radacina.copii:
			if isinstance(s, Satelit):
				for t in s.transpondere:
					if t.gol and t._coada:
						return t._coada
		return " /"

	@staticmethod
	def _scoate_din(parinte, el):
		"""The element and the space before it."""
		copii = parinte.copii
		for i, c in enumerate(copii):
			if c is el:
				j = i - 1 if i > 0 and isinstance(copii[i - 1], str) and not copii[i - 1].strip() else i
				del copii[j:i + 1]
				return

	@staticmethod
	def _pune_in(parinte, el, inainte_de, spatiu, spatiu_inchidere):
		"""Element before `inainte_de` (None: after the last element), with neighbor spaces."""
		copii = parinte.copii
		if parinte.gol:
			parinte.gol = False
			parinte._sfarsit = "</%s>" % parinte.tag
		if inainte_de is not None:
			for i, c in enumerate(copii):
				if c is inainte_de:
					prec = copii[i - 1] if i > 0 and isinstance(copii[i - 1], str) and not copii[i - 1].strip() \
						else spatiu
					copii[i:i] = [el, prec]
					return
		ultim = -1
		for i, c in enumerate(copii):
			if isinstance(c, type(el)):
				ultim = i
		if ultim >= 0:
			copii[ultim + 1:ultim + 1] = [spatiu, el]      # after the last sibling of the same kind
		elif copii and isinstance(copii[-1], str) and not copii[-1].strip():
			copii[len(copii) - 1:len(copii) - 1] = [spatiu, el]   # before the space preceding the closing
		else:
			copii.extend([spatiu, el, spatiu_inchidere])

	# ------------------------------------------------ satelitii

	@staticmethod
	def _ordine(p):
		p = norm(p)
		return p - 3600 if p > 1800 else p

	def _locul_satelitului(self, p):
		"""First satellite after position p (from west to east, like NimManager.sortFunc) or None."""
		cheie = self._ordine(p)
		for s in self.lista:
			if self._ordine(s.position) > cheie:
				return s
		return None

	@staticmethod
	def _verifica_nume(nume):
		nume = ("%s" % (nume if nume is not None else "",)).strip()
		if not nume:
			raise Eroare(_t("Scrie numele satelitului."))
		if len(nume) > LUNGIME_NUME:
			raise Eroare(_t("Numele satelitului e prea lung: cel mult %d de caractere.") % LUNGIME_NUME)
		if not _bun_de_scris(nume):
			raise Eroare(_t("Numele satelitului are un caracter care nu se poate scrie în listă."))
		return nume

	@staticmethod
	def _verifica_flags(flags):
		try:
			f = _intreg("flags", flags)
		except Eroare:
			f = -1
		if not 0 <= f <= 255:
			raise Eroare(_t("Câmpul flags trebuie să fie un număr între 0 și 255."))
		return f

	def _ocupata(self, p, fara=None):
		for s in self.lista:
			if s is not fara and s.poz == norm(p):
				raise Eroare(_t("Pe %s există deja satelitul %s.") % (D.text_pozitie(norm(p)), s.name))

	def satelit_nou(self, nume, poz, flags=FLAGS_IMPLICIT):
		"""New Satelit, without transponders, placed in its spot from west to east (flags None = FLAGS_IMPLICIT). -> Satelit"""
		nume = self._verifica_nume(nume)
		p = pozitie(poz)
		f = self._verifica_flags(FLAGS_IMPLICIT if flags is None else flags)
		self._ocupata(p)
		s = Satelit("sat", [["name", nume, None], ["flags", "%d" % f, None], ["position", "%d" % p, None]])
		s._sfarsit = "</sat>"
		spatiu = self._spatiu_sat()
		s.copii = [spatiu]
		self._pune_in(self._radacina, s, self._locul_satelitului(p), spatiu, self._nl)
		self.schimbari += 1
		return s

	def adauga_satelit_din(self, alt):
		"""A <sat> from another list (image list, HdsSatelitiImagine), with all its attributes and transponders, placed in its
		spot from west to east. Elements are recreated (none remains from the other list), in the encoding and with the
		spaces of this list; satellites here remain untouched. Error when position is already occupied. -> Satellite"""
		p = alt.position
		if p is None or alt.get("name") is None:
			raise Eroare(_t("Satelitul nu are nume sau poziție."))
		self._ocupata(p)
		s = Satelit("sat", [[n, v, None] for n, v in alt.atribute])
		s._sfarsit = "</sat>"
		spatiu, spatiu_tp, coada = self._spatiu_sat(), self._spatiu_tp(), self._coada_tp()
		copii = []
		for tp in alt.transpondere:
			copii.extend([spatiu_tp, Transponder("transponder", [[n, v, None] for n, v in tp.atribute], True, None, coada)])
		copii.append(spatiu)
		s.copii = copii
		self._pune_in(self._radacina, s, self._locul_satelitului(p), spatiu, self._nl)
		self.schimbari += 1
		return s

	def schimba_satelit(self, poz, nume=None, pozitie_noua=None, flags=None):
		"""Name, position and/or flags (None = remains). At a different position, the satellite moves to its place. -> Satelit"""
		s = self.satelit(poz)
		nume = self._verifica_nume(nume) if nume is not None else None
		p = pozitie(pozitie_noua) if pozitie_noua is not None else None
		f = self._verifica_flags(flags) if flags is not None else None
		if p is not None and norm(p) != s.poz:
			self._ocupata(p, s)
		if nume is not None:
			s._pune("name", nume)
		if f is not None and _int_sau_none(s.get("flags")) != f:
			s._pune("flags", "%d" % f)
		if p is not None and p != s.position:
			mutat = norm(p) != s.poz
			s._pune("position", "%d" % p)
			if mutat:
				self._scoate_din(self._radacina, s)
				spatiu = self._spatiu_sat()
				self._pune_in(self._radacina, s, self._locul_satelitului(p), spatiu, self._nl)
		self.schimbari += 1
		return s

	def sterge_satelit(self, poz):
		"""The satellite with all its transponders. -> removed satellite"""
		s = self.satelit(poz)
		self._scoate_din(self._radacina, s)
		self.schimbari += 1
		return s

	# ------------------------------------------------ transponders

	@staticmethod
	def _valoare_tp(nume, valoare):
		"""Value of an attribute as text, verified; Error with text for user."""
		if nume == "frequency":
			v = _intreg(nume, valoare)
			if v < FRECVENTA[0] and FRECVENTA[0] <= v * 1000 <= FRECVENTA[1]:
				raise Eroare(_t("Frecvența pare scrisă în MHz. Scrie-o în kHz: %d.") % (v * 1000))
			if not FRECVENTA[0] <= v <= FRECVENTA[1]:
				raise Eroare(_t("Frecvența trebuie să fie în kHz, între %d și %d.") % FRECVENTA)
			return "%d" % v
		if nume == "symbol_rate":
			v = _intreg(nume, valoare)
			if v < RATA[0] and RATA[0] <= v * 1000 <= RATA[1]:
				raise Eroare(_t("Rata de simbol pare scrisă în kS/s. Scrie-o în simboluri pe secundă: %d.") % (v * 1000))
			if not RATA[0] <= v <= RATA[1]:
				raise Eroare(_t("Rata de simbol trebuie să fie în simboluri pe secundă, între %d și %d.") % RATA)
			return "%d" % v
		if nume in ("polarization", "system"):
			text = ("%s" % (valoare,)).strip().upper()
			tabel, valide = (POLARIZARI, (0, 1, 2, 3)) if nume == "polarization" else (SISTEME, (0, 1))
			if text in tabel:
				return "%d" % tabel[text]
			try:
				v = _intreg(nume, valoare)
			except Eroare:
				v = -1
			if v not in valide:
				if nume == "polarization":
					raise Eroare(_t("Polarizarea trebuie să fie H, V, L sau R (0, 1, 2 sau 3)."))
				raise Eroare(_t("Sistemul trebuie să fie DVB-S sau DVB-S2 (0 sau 1)."))
			return "%d" % v
		if nume in INTERVALE:
			v = _intreg(nume, valoare)
			mic, mare = INTERVALE[nume]
			if not mic <= v <= mare:
				raise Eroare(_t("Valoarea pentru %s trebuie să fie între %d și %d.") % (nume, mic, mare))
			return "%d" % v
		if not _NUME_ATR.match(nume or "") or nume.lower().startswith("xml"):
			raise Eroare(_t("Numele atributului „%s” nu e bun.") % (nume,))
		text = "%s" % (valoare,)
		if not _bun_de_scris(text):
			raise Eroare(_t("Valoarea atributului %s are un caracter care nu se poate scrie în listă.") % nume)
		return text

	@staticmethod
	def _verifica_dvbs(atr, schimbate):
		"""DVB-S: only QPSK (or auto) and its FECs; requested only when setting system, modulation or FEC."""
		if not schimbate & set(("system", "modulation", "fec_inner")):
			return
		valori = dict((a[0], a[1]) for a in atr)
		if _int_sau_none(valori.get("system", "0")) != 0:
			return
		if _int_sau_none(valori.get("modulation", "1")) not in MODULATII_DVBS:
			raise Eroare(_t("La DVB-S modulația e numai QPSK (1) sau Auto (0)."))
		if _int_sau_none(valori.get("fec_inner", "0")) not in FEC_DVBS:
			raise Eroare(_t("La DVB-S FEC-ul e Auto (0), 1/2, 2/3, 3/4, 5/6 sau 7/8 (1-5)."))

	@staticmethod
	def _dublura(s, tp, exclus=None):
		"""The transponder of `s` that is the same as `tp` according to the duplicate rule (see header), or None."""
		ident = tp._identitate()
		if ident is None:
			return None
		for alt in s.transpondere:
			if alt is exclus:
				continue
			a = alt._identitate()
			if a is not None and a[0] == ident[0] and a[2:] == ident[2:] and abs(a[1] - ident[1]) <= DOI_MHZ:
				return alt
		return None

	@staticmethod
	def _verifica_dublura(s, tp, exclus):
		alt = Sateliti._dublura(s, tp, exclus)
		if alt is not None:
			a = alt._identitate()
			raise Eroare(_t("Pe %s există deja transponderul %s, cu aceeași polarizare, la cel mult 2 MHz.") %
				(D.text_pozitie(s.poz), "%s %s" % (_text_frecventa(a[1]), LITERA_POL.get(a[0], "%d" % a[0]))))

	@staticmethod
	def _locul_transponderului(s, tp):
		"""First transponder with higher frequency (None: at the end)."""
		f = _int_sau_none(tp.get("frequency"))
		for alt in s.transpondere:
			fa = _int_sau_none(alt.get("frequency"))
			if alt is not tp and f is not None and fa is not None and fa > f:
				return alt
		return None

	def transponder_nou(self, poz, valori):
		"""values: {attribute: value} (numbers as int or text; polarization also as H/V/L/R, system also as DVB-S
		/ DVB-S2). frequency (kHz), symbol_rate (symbols/s) and polarization are required; missing fec_inner,
		system and modulation are written with kernel defaults. Placed in frequency order. -> Transponder"""
		s = self.satelit(poz)
		valori = dict(valori or {})
		for nume in OBLIGATORII:
			if valori.get(nume) in (None, ""):
				raise Eroare(_t("Transponderul are nevoie de frecvență, rată de simbol și polarizare."))
		curate = {}
		for nume, valoare in valori.items():
			if valoare is not None:
				curate[nume] = self._valoare_tp(nume, valoare)
		for nume, implicit in IMPLICITE_TP:
			curate.setdefault(nume, implicit)
		atr = [[n, curate[n], None] for n in ORDINE_TP if n in curate]
		atr += [[n, v, None] for n, v in curate.items() if n not in ORDINE_TP]
		self._verifica_dvbs(atr, set(curate))
		tp = Transponder("transponder", atr, True, None, self._coada_tp())
		self._verifica_dublura(s, tp, None)
		self._pune_in(s, tp, self._locul_transponderului(s, tp), self._spatiu_tp(), self._spatiu_sat())
		self.schimbari += 1
		return tp

	def adauga_transponder_din(self, poz, alt):
		"""A <transponder> from another list (image list, HdsSatelitiImagine: new transponders) placed on the satellite at
		`poz`, in frequency order, with all its attributes, recreated in the spaces of this list; transponders here remain
		untouched. None if the satellite already has the same transponder according to the duplicate rule (the user's
		remains, even with a different rate or FEC) or if `alt` lacks frequency, rate, or polarization. Error if
		the satellite does not exist. -> Transponder or None"""
		s = self.satelit(poz)
		if any(alt.get(n) in (None, "") for n in OBLIGATORII) or alt._identitate() is None:
			return None
		tp = Transponder("transponder", [[n, v, None] for n, v in alt.atribute], True, None, self._coada_tp())
		if self._dublura(s, tp) is not None:
			return None
		self._pune_in(s, tp, self._locul_transponderului(s, tp), self._spatiu_tp(), self._spatiu_sat())
		self.schimbari += 1
		return tp

	def schimba_transponder(self, poz, cheie, valori):
		"""values: {attribute: value}; None (or "") removes the attribute (frequency, rate, and polarization cannot be removed).
		Unchanged attributes remain as written; new ones are added at the end. At a different frequency, the transponder
		moves to its place. -> Transponder"""
		s = self.satelit(poz)
		tp = s.transponder(cheie)
		atr = [list(a) for a in tp.atr]
		schimbate = set()
		for nume, valoare in (valori or {}).items():
			if valoare is None or valoare == "":
				if nume in OBLIGATORII:
					raise Eroare(_t("Transponderul are nevoie de frecvență, rată de simbol și polarizare."))
				if any(a[0] == nume for a in atr):
					atr = [a for a in atr if a[0] != nume]
					schimbate.add(nume)
				continue
			text = self._valoare_tp(nume, valoare)
			for a in atr:
				if a[0] == nume:
					if a[1] != text:
						a[1], a[2] = text, None
						schimbate.add(nume)
					break
			else:
				atr.append([nume, text, None])
				schimbate.add(nume)
		if not schimbate:
			return tp
		self._verifica_dvbs(atr, schimbate)
		nou = Transponder("transponder", atr)
		if nou._identitate() != tp._identitate():
			self._verifica_dublura(s, nou, tp)
		frecventa = tp.get("frequency")
		tp.atr = atr
		if tp.get("frequency") != frecventa:
			self._scoate_din(s, tp)
			self._pune_in(s, tp, self._locul_transponderului(s, tp), self._spatiu_tp(), self._spatiu_sat())
		self.schimbari += 1
		return tp

	def sterge_transponder(self, poz, cheie):
		"""-> transponder removed"""
		s = self.satelit(poz)
		tp = s.transponder(cheie)
		self._scoate_din(s, tp)
		self.schimbari += 1
		return tp


# ---------------------------------------------------------------- file

def citeste(cale=None):
	"""List of satellites from `cale` (default PATH, file read by the kernel). -> Satellites; Error if missing
	or broken."""
	cale = cale or D.cale_sateliti()
	try:
		with open(cale, "rb") as f:
			date = f.read()
	except (IOError, OSError):
		raise Eroare(_t("Nu pot citi lista sateliților (%s).") % cale)
	return Sateliti(date, cale)


def _scrie_sigur(cale, date, mod=None):
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		if mod is not None:
			try:
				os.chmod(nou, mod)
			except OSError:
				pass
		os.replace(nou, cale)
	except Exception:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _fsync_dosar(dosar):
	try:
		fd = os.open(dosar, os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except (OSError, AttributeError):
		pass


def _loc_liber(dosar):
	try:
		st = os.statvfs(dosar)
		return st.f_bavail * st.f_frsize
	except (OSError, AttributeError):
		return None


def _bine_format(date):
	"""True / False according to expat; None when expat is missing."""
	try:
		import xml.parsers.expat as expat
	except ImportError:
		return None
	p = expat.ParserCreate()
	try:
		p.Parse(date, True)
		return True
	except Exception:
		return False


def dosar_copii(cale):
	"""DOSAR_COPII for the kernel file, otherwise hds-copii-canale next to the file."""
	if os.path.abspath(cale) in (os.path.abspath(CALE), os.path.abspath(D.cale_sateliti())):
		return DOSAR_COPII
	return os.path.join(os.path.dirname(os.path.abspath(cale)), "hds-copii-canale")


def lista_copii(dosar):
	"""[(name, path)] of satellites-YYYYMMDD-HHMMSS[-n].xml copies from `dosar`, newest first."""
	try:
		nume = os.listdir(dosar)
	except OSError:
		return []
	rez = []
	for f in nume:
		m = _COPIE.match(f)
		if m:
			rez.append(((m.group(1), int(m.group(2) or 1)), f))
	rez.sort(reverse=True)
	return [(f, os.path.join(dosar, f)) for _k, f in rez]


def _fa_copie(cale, dosar):
	"""Dated copy of the current file; last MAX_COPII remain, and the one just made is never deleted
	(receiver clock might be behind). -> copy path or None (no file)."""
	try:
		with open(cale, "rb") as f:
			vechi = f.read()
	except (IOError, OSError):
		return None
	try:
		os.makedirs(dosar)
	except OSError:
		pass
	liber = _loc_liber(dosar)
	if liber is not None and liber < len(vechi) + LOC_MINIM:
		raise Eroare(_t("Nu e loc destul în memoria receptorului pentru lista sateliților."))
	baza = "satellites-" + time.strftime("%Y%m%d-%H%M%S", time.localtime())
	copie = os.path.join(dosar, baza + ".xml")
	k = 2
	while os.path.exists(copie):
		copie = os.path.join(dosar, "%s-%d.xml" % (baza, k))
		k += 1
	_scrie_sigur(copie, vechi)
	_fsync_dosar(dosar)
	ramase = [c for _f, c in lista_copii(dosar) if c != copie]
	for c in ramase[max(0, MAX_COPII - 1):]:
		try:
			os.remove(c)
		except OSError:
			pass
	return copie


def scrie(sateliti, cale=None, copie_in=None):
	"""Copy of the old file (in `copie_in`, default dosar_copii(path)), then safe writing (.nou, fsync, rename). -> copy
	path; None when there was no old file or when the disk already has the exact same list (nothing is written). Error
	with text for the user when the file changed on disk since reading, when there is no space, or when writing
	fails; the old file then remains untouched."""
	cale = cale or sateliti.cale or D.cale_sateliti()
	date = sateliti.octeti()
	# the written list must read back the same and be valid XML (the kernel forgives no mistakes)
	try:
		inapoi = Sateliti(date, cale)
	except Eroare:
		inapoi = None
	if inapoi is None or inapoi.structura() != sateliti.structura() or \
			(_bine_format(date) is False and _bine_format(sateliti._original) is not False):
		_jurnal("lista facuta nu se citeste inapoi la fel; nu se scrie")
		raise Eroare(_t("Lista nouă a sateliților nu a ieșit bine, așa că nu s-a scris. Fișierul vechi a rămas cum era."))
	acum = None
	try:
		with open(cale, "rb") as f:
			acum = f.read()
	except (IOError, OSError):
		pass
	if acum is not None and sateliti.cale and os.path.abspath(cale) == os.path.abspath(sateliti.cale) and \
			acum != sateliti._original:
		raise Eroare(_t("Lista sateliților s-a schimbat între timp pe receptor. Deschide-o din nou, ca să nu pierzi schimbările de acolo."))
	if acum == date:
		return None
	dosar = os.path.dirname(os.path.abspath(cale))
	liber = _loc_liber(dosar)
	if liber is not None and liber < len(date) + LOC_MINIM:
		raise Eroare(_t("Nu e loc destul în memoria receptorului pentru lista sateliților."))
	copie = None
	if acum is not None:
		try:
			copie = _fa_copie(cale, copie_in or dosar_copii(cale))
		except Eroare:
			raise
		except Exception as e:
			raise Eroare(_t("Copia de siguranță a listei sateliților nu s-a putut face (%s). Nu s-a scris nimic.") % e)
	mod = None
	try:
		mod = stat.S_IMODE(os.stat(cale).st_mode)
	except OSError:
		pass
	try:
		_scrie_sigur(cale, date, mod)
	except Exception as e:
		raise Eroare(_t("Lista sateliților nu s-a putut scrie (%s). Fișierul vechi a rămas cum era.") % e)
	_fsync_dosar(dosar)
	sateliti.cale = cale
	sateliti._original = date
	_jurnal("%s scris (%d sateliti), copia: %s" % (cale, len(sateliti.lista), copie))
	return copie


# ---------------------------------------------------------------- reloading

def _reincarca_in(nimmanager, db):
	"""List from file put into NimManager, only when positions are the same (see header). -> bool"""
	if not nimmanager.hasNimType("DVB-S"):
		return True                       # without a satellite tuner, the list is not used
	lista, nume, transpondere = [], {}, {}
	if not db.readSatellites(lista, nume, transpondere):
		return False
	lista.sort(key=nimmanager.sortFunc)
	# SXP (15.11.2026): positions kept by NimManager at boot (saved to a tuner, missing from file: TNB, hdsPozitiiPastrate)
	# stay in satList without being in the file; it does not mean other positions. After re-reading they are put back, with their
	# names, otherwise they would disappear from satList at the first list save.
	din_fisier = set(x[0] for x in lista)
	pastrate = [x for x in nimmanager.satList if x[0] in set(getattr(nimmanager, "hdsPozitiiPastrate", None) or ())
		and x[0] not in din_fisier]
	fara_pastrate = [x[0] for x in nimmanager.satList if x not in pastrate]
	if [x[0] for x in lista] != fara_pastrate:
		_jurnal("alte pozitii in satellites.xml: se folosesc dupa repornirea interfetei")
		return False
	for x in pastrate:
		lista.append(x)
		nume.setdefault(x[0], x[1])
	if pastrate:
		lista.sort(key=nimmanager.sortFunc)
	nimmanager.satList[:] = lista
	nimmanager.satellites = nume
	nimmanager.transponders = transpondere
	_jurnal("satellites.xml recitit (%d sateliti)" % len(lista))
	return True


def reincarca():
	"""On the receiver, from the enigma2 thread, after write() to the kernel file. -> True when the new list is already in use; False
	when it is only seen after restarting the interface (new or deleted satellite, different position) and on PC."""
	try:
		from enigma import eDVBDB
		from Components.NimManager import nimmanager
	except Exception:
		return False
	try:
		return bool(_reincarca_in(nimmanager, eDVBDB.getInstance()))
	except Exception as e:
		_jurnal("reincarcarea nu a mers: %r" % (e,))
		return False


# ---------------------------------------------------------------- for web page

def _json_sat(s):
	return {"poz": s.poz, "position": s.position, "text": D.text_pozitie(s.poz), "nume": s.name, "flags": s.flags,
		"atribute": dict(s.atribute), "transpondere": len(s.transpondere)}


def json(sateliti):
	"""[{poz (0..3599), position (as in file), text (19.2°E), name, flags (text or None), attributes (all, text),
	transponders (their count)}], in the order from the file."""
	return [_json_sat(s) for s in sateliti.lista]


def json_satelit(sateliti, poz):
	"""The satellite at `poz` with its transponders: {poz, position, text, name, flags, attributes, transponders: [{key,
	attributes: {name: text value, in the order from the file}}]}. Error when it does not exist."""
	s = sateliti.satelit(poz)
	rez = _json_sat(s)
	rez["transpondere"] = [{"cheie": k, "atribute": dict(t.atribute)} for k, t in s.chei()]
	return rez
