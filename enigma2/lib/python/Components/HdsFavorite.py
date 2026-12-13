# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFavorite.py: un canal pus in Favorite (sau in alt buchet al omului) si scos de acolo dintr-o apasare. Aceleasi
# functii (adauga, scoate, comuta, pune) pentru lista de canale (tasta FAV, Screens/ChannelSelection.py), canalul vazut
# (FAV tinut apasat pe bara, Screens/InfoBar.py) si pagina web a canalelor (steluta de pe fiecare rand,
# Plugins/Extensions/HdsWebControl/canale_web.py).
#
# Favorite = userbouquet.favourites.tv pentru canalele TV si userbouquet.favourites.radio pentru posturile de radio,
# aceleasi fisiere ca radacina listei cu „mai multe buchete” oprit (ChannelSelection.recallBouquetMode). Un canal e in
# buchet daca o intrare din buchet are aceeasi cheie (HdsIndexCanale.cheie_din_ref: DVB fara tipul serviciului,
# fluxurile dupa adresa), deci si cand tipul serviciului din buchet e altul decat al canalului din lista. La scoatere se
# da nucleului intrarea gasita, asa cum e scrisa in buchet: eBouquet::removeService cauta exact referinta.
# Adaugarea pune canalul la coada buchetului, ca „adauga in buchet” din meniul listei (ChannelSelectionEdit.
# addServiceToBouquet), iar flushChanges scrie fisierul pe loc: dupa repornire canalul e tot acolo.
# Un buchet de Favorite lipsa il face nucleul la reloadBouquets (lib/dvb/db.cpp: userbouquet.favourites.* gol si
# randul lui in bouquets.*), fara sa atinga alte buchete; se cere numai cand buchetul chiar lipseste.
#
# Dupa fiecare schimbare se anunta ascultatorii (asculta): lista de canale a barii se reimprospateaza cand sta chiar pe
# buchetul schimbat (o schimbare facuta din web sau de pe bara), iar pagina web isi uita listele.
#
# Nimic din enigma2 la incarcare: legatura cu nucleul e in clasa Nucleu (importurile in metode), iar probele de pe PC
# dau alt furnizor (parametrul F al fiecarei functii).

import os
import re

TV = "tv"
RADIO = "radio"
ADAUGAT = "adaugat"
SCOS = "scos"

MARCAJ = 64              # eServiceReference.isMarker
DOSAR = 1                # eServiceReference.isDirectory
TIPURI_RADIO = (2, 10)   # tipurile de serviciu radio (ChannelSelection.service_types_radio)
DIRECTOR = "/etc/enigma2"
# buchetele DAB+ / DVB-T2 din satelit le face si le tine cautarea lor (Hds/DabT2), iar „Last Scanned” il rescrie
# fiecare scanare (proba din emulator: era a doua intrare in alegerea buchetului): nu sunt buchete de ales aici
BUCHETE_STRAINE = ("userbouquet.hds_dab.radio", "userbouquet.hds_t2.tv", "userbouquet.hds_abertis.tv",
	"userbouquet.LastScanned.tv",
	"userbouquet.LastScanned.radio")

_FISIER = re.compile(r'FROM BOUQUET "([^"]{1,250})"')
# 0.7.7 (UTF): numele fisierului se judeca dupa ce nu are voie sa aiba, ca in editorul de canale
# (HdsEditorCanaleDate._NUME_FISIER; scrisa si aici: fisierul nu importa alte module la incarcare). Tiparul vechi, numai
# ASCII, lasa pe dinafara buchetele cu diacritice, spatiu sau & in nume (Türksat 42E): FAV tinut apasat nu le arata.
MAX_OCTETI_NUME = 250
_NUME_FISIER = re.compile('^[^.\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]'
	'[^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]*\\Z')
_CONTROL = re.compile(u"[\u0000-\u001f\u007f-\u009f]")


def _t(text):
	"""Traducerea enigma2 (_ din builtins), sau textul insusi (pe PC, fara traduceri)."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsFavorite] %s" % _CONTROL.sub("?", str(text)))


# ---------------------------------------------------------------- referintele

def fisier_favorite(tip):
	return "userbouquet.favourites.%s" % (RADIO if tip == RADIO else TV)


def ref_buchet(fisier):
	"""Referinta dosarului unui buchet, aceeasi ca randul lui din bouquets.tv / bouquets.radio."""
	return '1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (2 if fisier.endswith(".radio") else 1, fisier)


def ref_favorite(tip):
	return ref_buchet(fisier_favorite(tip))


def fisier_din_ref(ref):
	"""Fisierul buchetului din referinta (sau calea) unui buchet, ori None."""
	m = _FISIER.search(ref or "")
	if not m:
		return None
	f = m.group(1)
	return f if _NUME_FISIER.match(f) and len(f.encode("utf-8")) <= MAX_OCTETI_NUME else None


def e_favorite(fisier):
	return fisier in (fisier_favorite(TV), fisier_favorite(RADIO))


def _campuri(ref):
	"""(tip, steaguri, [8 campuri], cale) din textul unei referinte, sau None."""
	parti = (ref or "").split(":")
	if len(parti) < 10:
		return None
	try:
		return int(parti[0]), int(parti[1]), [int(p or "0", 16) for p in parti[2:10]], (parti[10] if len(parti) > 10 else "")
	except ValueError:
		return None


def steaguri(ref):
	c = _campuri(ref)
	return c[1] if c else 0


def se_poate(ref):
	"""Un canal (sau post) care poate sta intr-un buchet: referinta buna, nu dosar, nu marcaj, nu un fisier (o
	inregistrare, un film) si nu o referinta goala."""
	c = _campuri(ref)
	if c is None:
		return False
	tip, st, date, cale = c
	if st & (MARCAJ | DOSAR):
		return False
	if cale.startswith("/"):
		return False
	if not cale and not any(date[1:]):
		return False
	return True


def tip_canal(ref):
	"""TV sau RADIO dupa referinta (canalul de pe bara): DVB cu tip de serviciu radio = RADIO (si posturile DAB+ din
	satelit, care au tipul 2), restul TV."""
	c = _campuri(ref)
	if c is not None and c[0] == 1 and c[2][0] in TIPURI_RADIO:
		return RADIO
	return TV


def cheie(ref):
	"""Cheia de potrivire (aceeasi ca in lista web si in cautare); fara ea, referinta fara nume."""
	try:
		from Components.HdsIndexCanale import cheie_din_ref
		k = cheie_din_ref(ref)
	except ImportError:
		k = None
	if k:
		return k
	c = _campuri(ref)
	if c is None:
		return ref
	return ":".join((ref or "").split(":")[:11])


def fara_mod(nume):
	"""Numele buchetului fara „ (TV)” / „ (Radio)” (ChannelSelection.removeModeStr)."""
	for coada in (" (TV)", " (Radio)"):
		if nume.endswith(coada):
			return nume[:-len(coada)]
	return nume


# ---------------------------------------------------------------- nucleul (numai pe receptor)

class _SchimbariBuchete(object):
	"""Un singur director local, fara fir, temporizator sau stat la fiecare consultare.
	La pierderea evenimentelor se revine definitiv la semnatura de fisier.
	"""

	def __init__(self, director):
		self.fd = None
		self.revizii = {}
		self.epoca = 0
		self.serial = 0
		self.fisiere = {}
		self.armate = set()
		self.director = director
		if os.name != "posix":
			return
		try:
			import ctypes
			api = ctypes.CDLL(None, use_errno=True)
			api.inotify_init1.argtypes = [ctypes.c_int]
			api.inotify_init1.restype = ctypes.c_int
			api.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
			api.inotify_add_watch.restype = ctypes.c_int
			self.api = api
			fd = api.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
			if fd < 0:
				return
			self.fd = fd
			# MODIFY, ATTRIB, CLOSE_WRITE, MOVE, CREATE, DELETE, DELETE_SELF, MOVE_SELF.
			self.wd = api.inotify_add_watch(fd, os.fsencode(director), 0xFCE)
			if self.wd < 0:
				self.inchide()
		except (AttributeError, OSError, ImportError):
			self.inchide()

	def inchide(self):
		fd, self.fd = self.fd, None
		if fd is not None:
			try:
				os.close(fd)
			except OSError:
				pass
		self.revizii.clear()
		self.fisiere.clear()
		self.armate.clear()

	def _urmareste(self, fisier):
		# Urmarim si inode-ul: scrierile printr-un symlink/hardlink din alt director
		# nu sunt garantate de observarea numai a directorului buchetelor.
		if fisier not in self.armate:
			if len(self.fisiere) >= 512:
				self.inchide()
				return False
			wd = self.api.inotify_add_watch(self.fd, os.fsencode(os.path.join(self.director, fisier)), 0xC0E)
			if wd < 0 or wd == self.wd:
				self.inchide()
				return False
			self.fisiere.setdefault(wd, set()).add(fisier)
			self.armate.add(fisier)
		return True

	def __del__(self):
		self.inchide()

	def semnatura(self, fisier):
		if self.fd is None:
			return None
		import struct
		try:
			# Cel mult 256 KiB / consultare. O avalansa nu tine GUI ocupat fara limita.
			for _ in range(4):
				try:
					date = os.read(self.fd, 65536)
				except BlockingIOError:
					if fisier not in self.revizii:
						if len(self.revizii) >= 512:
							self.inchide()
							return None
						self.revizii[fisier] = 0
					if not self._urmareste(fisier):
						return None
					return (self, self.epoca, self.revizii[fisier])
				if not date:
					break
				poz = 0
				while poz + 16 <= len(date):
					self.serial += 1
					_wd, masca, _cookie, lung = struct.unpack_from("iIII", date, poz)
					if poz + 16 + lung > len(date) or masca & 0x6000 or (_wd == self.wd and masca & 0x8C00):
						# Overflow, unmount sau director mutat/sters/ignorat.
						self.inchide()
						return None
					nume = os.fsdecode(date[poz + 16:poz + 16 + lung].split(b"\0", 1)[0])
					if nume in self.revizii:
						self.revizii[nume] += 1
						self.armate.discard(nume)
					for nume_f in self.fisiere.get(_wd, ()):
						if nume_f in self.revizii:
							self.revizii[nume_f] += 1
						if masca & 0x8C00:
							self.armate.discard(nume_f)
					if masca & 0x8000:
						self.fisiere.pop(_wd, None)
					poz += 16 + lung
				if poz != len(date):
					break
		except OSError:
			pass
		self.inchide()
		return None


class Nucleu(object):
	"""Buchetele prin eServiceCenter / eDVBDB."""

	def continut(self, ref_b):
		"""[(referinta, nume)] in ordinea din buchet; [] pentru un buchet necunoscut."""
		from enigma import eServiceCenter, eServiceReference
		lista = eServiceCenter.getInstance().list(eServiceReference(ref_b))
		if lista is None:
			return []
		return lista.getContent("SN", False) or []

	def referinte(self, ref_b):
		"""Iterator pe firul apelantului; nu cere toate numele intr-un getContent."""
		from enigma import eServiceCenter, eServiceReference
		lista = eServiceCenter.getInstance().list(eServiceReference(ref_b))
		if lista is None:
			raise LookupError(ref_b)
		while True:
			r = lista.getNext()
			if not r.valid():
				break
			if r.flags & DOSAR and eServiceCenter.getInstance().info(r) is None:
				continue
			yield r.toString()

	def _editare(self, ref_b):
		from enigma import eServiceCenter, eServiceReference
		lista = eServiceCenter.getInstance().list(eServiceReference(ref_b))
		return lista.startEdit() if lista is not None else None

	def exista(self, ref_b):
		"""Nucleul cunoaste buchetul (startEdit merge numai pe un buchet incarcat, eDVBServiceList::startEdit)."""
		return self._editare(ref_b) is not None

	def adauga(self, ref_b, ref):
		from enigma import eServiceReference
		m = self._editare(ref_b)
		if m is None or m.addService(eServiceReference(ref)):
			return False
		m.flushChanges()
		return True

	def scoate(self, ref_b, ref):
		from enigma import eServiceReference
		m = self._editare(ref_b)
		if m is None or m.removeService(eServiceReference(ref)):
			return False
		m.flushChanges()
		return True

	def reincarca(self):
		from enigma import eDVBDB
		eDVBDB.getInstance().reloadBouquets()
		uita()

	def multibuchet(self):
		from Components.config import config
		return bool(config.usage.multibouquet.value)

	def nume(self, ref_b):
		from enigma import eServiceCenter, eServiceReference
		r = eServiceReference(ref_b)
		info = eServiceCenter.getInstance().info(r)
		return (info.getName(r) if info else "") or ""

	def semnatura(self, fisier):
		if not hasattr(self, "_schimbari") or self._director != DIRECTOR:
			if hasattr(self, "_schimbari"):
				self._schimbari.inchide()
			self._director = DIRECTOR
			self._schimbari = _SchimbariBuchete(DIRECTOR)
		sem = self._schimbari.semnatura(fisier)
		if sem is not None:
			return sem
		try:
			st = os.stat(os.path.join(DIRECTOR, fisier))
			return (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_ctime_ns, st.st_size)
		except OSError:
			return None

	def revizie_nume(self):
		"""Dovada comuna pentru validarea in felii; None impune fallback complet."""
		monitor = getattr(self, "_schimbari", None)
		if monitor is None or monitor.fd is None or not monitor.revizii:
			return None
		self.semnatura(next(iter(monitor.revizii)))  # Goleste evenimentele fara continut.
		return (monitor, monitor.serial) if monitor is not None and monitor.fd is not None else None


_NUCLEU = []


def _f(F=None):
	if F is not None:
		return F
	if not _NUCLEU:
		_NUCLEU.append(Nucleu())
	return _NUCLEU[0]


# ---------------------------------------------------------------- ce e in buchet

_MEMORIE = {}  # dict in ordinea folosirii: (furnizor, referinta, fel) -> fotografie completa
def _creeaza_zavor_memorie():
	from threading import RLock
	return RLock()


_ZAVOR_MEMORIE = _creeaza_zavor_memorie()  # Niciun apel nativ sub zavor.
MAX_BUCHETE_MEMORIE = 192
MAX_INTRARI_MEMORIE = 65536
_VERSIUNE = [0]   # creste la fiecare schimbare facuta aici (o semnatura de fisier poate ramane aceeasi)


def _memoreaza(k, F, sem, versiune, rez):
	with _ZAVOR_MEMORIE:
		def greutate(cheie, date):
			return len(date[0]) + 1 if cheie[2] == "nume" and isinstance(date, tuple) else len(date)
		cost = greutate(k, rez)
		if sem is not None and versiune == _VERSIUNE[0] and cost <= MAX_INTRARI_MEMORIE:
			_MEMORIE.pop(k, None)
			while _MEMORIE and (len(_MEMORIE) >= MAX_BUCHETE_MEMORIE or
					sum(greutate(c, v[3]) for c, v in _MEMORIE.items()) + cost > MAX_INTRARI_MEMORIE):
				del _MEMORIE[next(iter(_MEMORIE))]
			_MEMORIE[k] = (F, sem, versiune, rez)


def _fotografie(ref_b, F, fel, construieste, citeste=None, context=None):
	"""Furnizorul ramane viu cat fotografia: nici id reciclat, nici amestec intre furnizori.
	O editare in timpul construirii cere reluare; nu publicam o fotografie partiala.
	"""
	fisier = fisier_din_ref(ref_b)
	k = (id(F), ref_b, fel)
	if context is not None:
		k += (context,)
	masoara = getattr(F, "semnatura", None)
	for _ in range(2):
		versiune = _VERSIUNE[0]
		sem = masoara(fisier) if fisier and masoara is not None else None
		with _ZAVOR_MEMORIE:
			vechi = _MEMORIE.get(k)
			if sem is not None and vechi is not None and vechi[0] is F and vechi[1:3] == (sem, versiune):
				_MEMORIE[k] = _MEMORIE.pop(k)
				return vechi[3]
			_MEMORIE.pop(k, None)
		rez = construieste((citeste() if citeste is not None else F.continut(ref_b)) or [])
		dupa = masoara(fisier) if fisier and masoara is not None else None
		if versiune != _VERSIUNE[0] or sem != dupa:
			continue
		_memoreaza(k, F, sem, versiune, rez)
		return rez
	raise RuntimeError(_t("Buchetul nu mai există. Deschide din nou lista."))


def _construieste_harta(randuri):
	harta = {}
	for r, _n in randuri:
		if steaguri(r) & (MARCAJ | DOSAR):
			continue
		harta.setdefault(cheie(r), r)
	return harta


def _harta(ref_b, F):
	"""Prima referinta originala pentru fiecare cheie, numai din fotografia validata."""
	return _fotografie(ref_b, F, "canale", _construieste_harta)


def uita():
	with _ZAVOR_MEMORIE:
		_MEMORIE.clear()
		_VERSIUNE[0] += 1


def gaseste(ref, ref_b, F=None):
	"""Intrarea din buchet a canalului (referinta asa cum e scrisa acolo), sau None."""
	return _harta(ref_b, _f(F)).get(cheie(ref))


def este_in(ref, ref_b=None, tip=None, F=None):
	if ref_b is None:
		ref_b = ref_favorite(tip or tip_canal(ref))
	return gaseste(ref, ref_b, F) is not None


def chei(ref_b, F=None):
	"""Cheile canalelor din buchet (lista web: steluta plina)."""
	return set(_harta(ref_b, _f(F)))


def _context_nume():
	# Modulul limbii este deja incarcat de GUI. Nu il importam aici: o consultare
	# calda nu trebuie sa porneasca alte importuri sau I/O.
	import sys
	limba = getattr(sys.modules.get("Components.Language"), "language", None)
	return (limba.getLanguage() if limba is not None else None, _t("Favourites"))


def _nume_brut(ref_b, F):
	# Pastram numai sursa, niciodata traducerea sau numele explicit dat de apelant.
	# Numele neobisnuit de mare ramane corect, dar nu ocupa memoria comuna.
	def citeste():
		nume = F.nume(ref_b) or ""
		return (nume,) if len(nume) <= MAX_INTRARI_MEMORIE else nume

	rez = _fotografie(ref_b, F, "nume", lambda r: r, citeste, _context_nume())
	return rez[0] if isinstance(rez, tuple) else rez


def buchete_numite(radacina, F=None):
	"""Lista completa sincrona (sau None daca radacina nativa lipseste).
	Referintele au fotografia radacinii, fiecare nume are propria semnatura.
	Consumatorii care au nevoie de nume explicite le dau in continuare nume_buchet.
	"""
	F = _f(F)
	masoara = getattr(F, "semnatura", lambda f: None)
	fisier = fisier_din_ref(radacina)
	for _incercare in range(2):
		versiune, sem = _VERSIUNE[0], masoara(fisier)
		context = _context_nume()
		try:
			refs = _fotografie(radacina, F, "referinte", tuple, lambda: tuple(F.referinte(radacina)))
		except LookupError:
			return None
		rez = [(r, nume_buchet(r, _nume_brut(r, F))) for r in refs if steaguri(r) & DOSAR]
		if sem == masoara(fisier) and versiune == _VERSIUNE[0] and context == _context_nume():
			return rez
	raise RuntimeError(_t("Buchetul nu mai există. Deschide din nou lista."))


def pregateste_nume(referinte, F=None, radacina=None):
	"""Pasi anulabili pe firul GUI, cate un nume nativ pe pas, fara fire noi.
	`referinte` este o functie care intoarce un iterator nou la reluare sau o secventa.
	Apelantul programeaza next() cu eTimer si foloseste numai StopIteration.value:
	[(referinta, nume afisat)]. close() anuleaza. API-urile sincrone raman neschimbate.
	Cu radacina se verifica si apartenenta listei, fara publicarea ei partiala.
	Un apel nativ individual si fallbackul semnaturii raman indivizibile.
	"""
	F = _f(F)
	masoara = getattr(F, "semnatura", None)
	def semn(ref):
		fisier = fisier_din_ref(ref) if ref else None
		return masoara(fisier) if fisier and masoara is not None else None

	yield None  # Niciun apel nativ in prima felie: GUI poate desena/anula.
	for _incercare in range(2):
		versiune = _VERSIUNE[0]
		context = _context_nume()
		sem_rad = semn(radacina)
		randuri, semne = [], []
		caractere = 0
		for ref in (referinte() if callable(referinte) else referinte):
			if len(randuri) >= MAX_INTRARI_MEMORIE:
				raise RuntimeError(_t("Lista de buchete depășește limita de memorie pentru pregătire."))
			inainte = semn(ref)
			nume = _nume_brut(ref, F)
			caractere += len(ref) + len(nume)
			if caractere > MAX_INTRARI_MEMORIE:
				raise RuntimeError(_t("Lista de buchete depășește limita de memorie pentru pregătire."))
			randuri.append((ref, nume))
			semne.append((ref, inainte))
			yield None
		# Monitorul poate dovedi ca nici numele deja verificate nu s-au schimbat
		# intre felii. Fara aceasta dovada pastram fallbackul complet, fara TTL.
		revizie = getattr(F, "revizie_nume", lambda: None)
		inainte = revizie()
		if inainte is None:
			valid = all(semn(ref) == sem for ref, sem in semne)
		else:
			valid = True
			for ref, sem in semne:
				valid = (semn(ref) == sem) and valid
				yield None
			valid = (revizie() == inainte) and valid
		if (valid and semn(radacina) == sem_rad and (inainte is None or revizie() == inainte)
				and versiune == _VERSIUNE[0] and context == _context_nume()):
			if radacina:
				_memoreaza((id(F), radacina, "referinte"), F, sem_rad, versiune,
					tuple(ref for ref, nume in randuri))
			return [(ref, nume_buchet(ref, nume)) for ref, nume in randuri]
		yield None
	raise RuntimeError(_t("Buchetul nu mai există. Deschide din nou lista."))


def nume_buchet(ref_b, nume=None, F=None):
	"""Numele implicit al unui buchet al imaginii, tradus la afisare. Numele omului ramane intact.
	Al doilea argument poate fi si furnizorul vechi, pentru apelurile existente."""
	if nume is not None and not isinstance(nume, str):
		F, nume = nume, None
	fisier = fisier_din_ref(ref_b) or (ref_b if ref_b.startswith("userbouquet.") else "")
	if nume is None:
		try:
			nume = fara_mod(_nume_brut(ref_b, _f(F)))
		except Exception as e:
			_jurnal("numele buchetului %s: %s" % (fisier, e))
			nume = ""
	n = (nume or "").strip()
	implicit = fara_mod(n)
	if e_favorite(fisier) and n in ("", "Favourites", "Favourites (TV)", "Favourites (Radio)",
			"Favorite", "Favorite (TV)", "Favorite (Radio)"):
		tradus = _t("Favourites")
		return _t("Favorite") if tradus == "Favourites" and implicit == "Favorite" else tradus
	if fisier == "userbouquet.hds_dab.radio" and implicit in ("", "DAB+ din satelit", "DAB+ from satellite"):
		return _t("DAB+ din satelit")
	if fisier in ("userbouquet.hds_t2.tv", "userbouquet.hds_dvbt2_satelit.tv") and implicit in (
			"", "DVB-T2 din satelit", "DVB-T2 from satellite"):
		return _t("DVB-T2 din satelit")
	if fisier in ("userbouquet.hdsdvbi.tv", "userbouquet.hdsdvbi.radio", "userbouquet.hds_dvbi.tv",
			"userbouquet.hds_dvbi.radio") and implicit in ("", "Canale de pe internet (DVB-I)",
			"Internet channels (DVB-I)", "DVB-I", "DVB-I (TV)", "DVB-I (Radio)"):
		return _t("Canale de pe internet (DVB-I)")
	return n or fisier


def buchete_proprii(tip, F=None):
	"""[(ref_buchet, nume)] in care omul poate pune un canal din lista `tip`: Favorite intai, apoi celelalte buchete
	din bouquets.<tip>, numai cu „mai multe buchete” pornit (oprit, lista arata numai Favorite). Fara buchetele DAB+ /
	DVB-T2 din satelit si fara „Last Scanned” (BUCHETE_STRAINE)."""
	F = _f(F)
	fav = ref_favorite(tip)
	rez = [(fav, nume_buchet(fav, F))]
	if not F.multibuchet():
		return rez
	radacina = ref_buchet("bouquets.%s" % (RADIO if tip == RADIO else TV))
	with _ZAVOR_MEMORIE:
		pregatit = (id(F), radacina, "referinte") in _MEMORIE
	randuri = (buchete_numite(radacina, F) or []) if pregatit else _fotografie(radacina, F, "buchete", tuple)
	for r, n in randuri:
		fisier = fisier_din_ref(r)
		if not (steaguri(r) & DOSAR) or not fisier or e_favorite(fisier) or fisier in BUCHETE_STRAINE:
			continue
		if fisier.endswith(".tv") != (tip != RADIO):
			continue
		rb = ref_buchet(fisier)
		rez.append((rb, fara_mod(n or "") or nume_buchet(rb, F)))
	return rez


# ---------------------------------------------------------------- schimbarile

class Rezultat(object):
	"""ok: s-a facut (sau era deja asa); fapta: ADAUGAT / SCOS / None (nimic facut); canal, buchet: numele aratate;
	fisier: buchetul atins; ref: intrarea pusa sau scoasa."""
	__slots__ = ("ok", "fapta", "canal", "buchet", "fisier", "ref", "eroare")

	def __init__(self, ok, fapta=None, canal="", buchet="", fisier=None, ref=None, eroare=""):
		self.ok = ok
		self.fapta = fapta
		self.canal = canal
		self.buchet = buchet
		self.fisier = fisier
		self.ref = ref
		self.eroare = eroare

	@property
	def in_buchet(self):
		return self.ok and self.fapta == ADAUGAT

	def mesaj(self):
		if not self.ok:
			return self.eroare or _t("Buchetul nu s-a putut schimba.")
		date = {"canal": self.canal, "buchet": self.buchet}
		if self.fapta == ADAUGAT:
			return _t("Adăugat în %(buchet)s: %(canal)s") % date
		return _t("Scos din %(buchet)s: %(canal)s") % date


def intrebare_scoatere(canal, ref_b, F=None):
	return _t("Scoți %(canal)s din %(buchet)s?") % {"canal": canal, "buchet": nume_buchet(ref_b, F)}


def _pregateste(ref, ref_b, tip, F):
	"""(ref_b, eroare): buchetul tinta, facut daca e Favorite si lipseste."""
	if not se_poate(ref):
		return None, _t("Canalul acesta nu se poate pune în buchete.")
	if ref_b is None:
		ref_b = ref_favorite(tip or tip_canal(ref))
	if F.exista(ref_b):
		return ref_b, None
	fisier = fisier_din_ref(ref_b)
	if not e_favorite(fisier or ""):
		return None, _t("Buchetul nu mai există. Deschide din nou lista.")
	_jurnal("%s lipseste: buchetele se reincarca, nucleul il face" % fisier)
	F.reincarca()
	uita()
	if not F.exista(ref_b):
		return None, _t("Buchetul nu s-a putut schimba.")
	return ref_b, None


def adauga(ref, ref_b=None, tip=None, nume="", F=None):
	"""Canalul la coada buchetului (Favorite, daca ref_b lipseste). Era deja acolo: ok, fara schimbare."""
	F = _f(F)
	ref_b, eroare = _pregateste(ref, ref_b, tip, F)
	if eroare:
		return Rezultat(False, eroare=eroare, canal=nume)
	fisier = fisier_din_ref(ref_b)
	numeb = nume_buchet(ref_b, F)
	gasit = gaseste(ref, ref_b, F)
	if gasit is not None:
		return Rezultat(True, ADAUGAT, nume, numeb, fisier, gasit)
	if not F.adauga(ref_b, ref):
		_jurnal("nu s-a putut adauga %s in %s" % (ref, fisier))
		return Rezultat(False, canal=nume, buchet=numeb, fisier=fisier)
	uita()
	_jurnal("%s: adaugat in %s" % (nume or ref, fisier))
	_anunta(fisier, None)
	return Rezultat(True, ADAUGAT, nume, numeb, fisier, ref)


def scoate(ref, ref_b=None, tip=None, nume="", F=None):
	"""Intrarea canalului scoasa din buchet (Favorite, daca ref_b lipseste). Nu era acolo: ok, fara schimbare."""
	F = _f(F)
	ref_b, eroare = _pregateste(ref, ref_b, tip, F)
	if eroare:
		return Rezultat(False, eroare=eroare, canal=nume)
	fisier = fisier_din_ref(ref_b)
	numeb = nume_buchet(ref_b, F)
	gasit = gaseste(ref, ref_b, F)
	if gasit is None:
		return Rezultat(True, SCOS, nume, numeb, fisier, None)
	if not F.scoate(ref_b, gasit):
		_jurnal("nu s-a putut scoate %s din %s" % (gasit, fisier))
		return Rezultat(False, canal=nume, buchet=numeb, fisier=fisier)
	uita()
	_jurnal("%s: scos din %s" % (nume or ref, fisier))
	_anunta(fisier, gasit)
	return Rezultat(True, SCOS, nume, numeb, fisier, gasit)


def comuta(ref, ref_b=None, tip=None, nume="", F=None):
	"""Nu e in buchet: il pune; e: il scoate."""
	if se_poate(ref) and este_in(ref, ref_b, tip, F):
		return scoate(ref, ref_b, tip, nume, F)
	return adauga(ref, ref_b, tip, nume, F)


def pune(ref, vrea, ref_b=None, tip=None, nume="", F=None):
	"""Starea ceruta (pagina web: steluta): vrea True = in buchet, False = scos. Starea deja buna nu schimba nimic."""
	if vrea:
		return adauga(ref, ref_b, tip, nume, F)
	return scoate(ref, ref_b, tip, nume, F)


# ---------------------------------------------------------------- ascultatorii (lista barii, pagina web)

_ASCULTATORI = []


def asculta(functie):
	"""functie(fisier, scos) dupa fiecare schimbare facuta aici: fisierul buchetului schimbat si intrarea scoasa
	(None la adaugare)."""
	if functie not in _ASCULTATORI:
		_ASCULTATORI.append(functie)


def nu_mai_asculta(functie):
	try:
		_ASCULTATORI.remove(functie)
	except ValueError:
		pass


def _anunta(fisier, scos):
	for f in list(_ASCULTATORI):
		try:
			f(fisier, scos)
		except Exception as e:
			_jurnal("un ascultator a cazut: %s" % e)
