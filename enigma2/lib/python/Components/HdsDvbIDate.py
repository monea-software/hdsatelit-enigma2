# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIDate: ce a aflat DVB-I la ultima reincarcare, intr-un fisier mic, citit de lista de canale, de bara de
# informatii, de trecerea pe internet si de pagina web, fara sa se citeasca listele mari (pana la 4 MB) pe firul enigma2.
#
#   CALE_STARE      scris de pluginul DVB-I (Plugins/SystemPlugins/HdsDvbI/plugin.py) dupa fiecare reincarcare:
#                   {"ora", "liste": [{"adresa", "nume", "ok", "tv", "radio", "regiuni": [...], "lungi"}],
#                    "canale": [{"id", "nume", "url", "tip", "lcn", "nr", "lista", "sat"}],
#                    "legaturi": {cheie satelit: {"nume", "url", "id"}}}
#                   "sat" e cheia de legare (SID:TSID:ONID:NS, Components/HdsDvbILegare.cheie) cand canalul e si pe
#                   satelit; "nr" e locul din buchetul DVB-I (numarul vazut in lista, in ordinea LCN).
#                   EPG2 (0.7.7): canalele care n-au trecut incercarea din casa raman aici cu "ascuns" (starea) si
#                   "nr" None (nu sunt in buchet); "scoase": {"clip": n, "proba": n} = adresele din liste care nu sunt
#                   canale (clipuri, imagini de proba), care nu intra nici in buchet, nici aici.
#   CALE_INCERCARI  scris de incercarea fluxurilor din casa (Components/HdsDvbIIncercare): {url: [stare, cod, ora, fel]}
#                   (DRM1, 0.8.0: fel = FEL_INCERCARE; imaginile de dinainte scriau numai [stare, cod, ora]).
#                   Dupa adresa, nu dupa id: o reincarcare nu pierde ce s-a aflat.
#
# Pe interfata cititorii folosesc fotografia pregatita in fundal. Lucratorii si tranzactiile de scriere citesc
# sincron dupa semnul fisierului. Modulul nu importa enigma2: publicarea este injectata de plugin.
from __future__ import absolute_import, unicode_literals

import json
import copy
import errno
import os
import tempfile
import threading
import time

def N_(text):
	"""Marcaj pentru xgettext (--keyword=N_), fara efect: textul se traduce la folosire."""
	return text


# textul din bara de pe televizor in locul semnalului (Components/Converter/HdsInfo.py ViaInternetText; acel dosar nu e
# citit de xgettext, deci textul sta aici)
T_PRIN_INTERNET = N_("prin internet")

CALE_STARE = "/etc/enigma2/hdsdvbi-stare.json"
CALE_INCERCARI = "/etc/enigma2/hdsdvbi-incercari.json"
# Toate tarile pot aduna mii de posturi radio si TV. Plafonul vechi
# elimina rezultatele chiar din lotul abia verificat (de ex. 2900 canale).
# Listele mai multor tari trebuie sa isi pastreze diagnosticul dupa verificare.
MAX_INCERCARI = 20000

_CACHE = {}
_SCRIERE = threading.RLock()
_fotografii = None
_vederi = {}


def _nu_modifica(*args, **kwargs):
	raise TypeError("fotografie DVB-I doar pentru citire")


class _DictionarCitire(dict):
	__setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _nu_modifica

	def __deepcopy__(self, memo):
		return copy.deepcopy(dict(self), memo)


class _ListaCitire(list):
	__setitem__ = __delitem__ = append = extend = insert = pop = remove = clear = sort = reverse = __iadd__ = __imul__ = _nu_modifica

	def __deepcopy__(self, memo):
		return copy.deepcopy(list(self), memo)


def _ingheata(date):
	if isinstance(date, (_DictionarCitire, _ListaCitire)):
		return date
	if isinstance(date, dict):
		return _DictionarCitire((k, _ingheata(v)) for k, v in date.items())
	if isinstance(date, list):
		return _ListaCitire(_ingheata(v) for v in date)
	return date


_GOL_LISTA = _ListaCitire()
_GOL_DICT = _DictionarCitire()


def _vedere(cale):
	if _peInterfata() and cale in _fotografii.cai:
		return _fotografii.date.get(cale, _GOL_DICT)
	with _SCRIERE:
		date = _dateCititor(cale)
		veche = _vederi.get(cale)
		if veche is None or veche[0] is not date:
			veche = (date, _ingheata(date))
			_vederi[cale] = veche
		return veche[1]


def _semn(cale):
	try:
		st = os.stat(cale)
		return (st.st_mtime_ns, st.st_size, st.st_ino)
	except OSError as eroare:
		if eroare.errno in (errno.ENOENT, errno.ENOTDIR):
			return None
		raise


class _Fotografii(object):
	"""Un singur cititor de disc; numai principalul publica fotografia completa."""
	def __init__(self, publica, schimbat):
		self.publica, self.schimbat = publica, schimbat
		self.cai = (CALE_STARE, CALE_INCERCARI)
		self.lacat = threading.Lock()
		self.trezire = threading.Event()
		self.activ = True
		self.ruleaza = True
		self.generatie = 0
		self.instalata = -1
		self.date = {}
		self.urluri = {}
		self.pregatita = None
		self.vazute = None
		self.fir = threading.Thread(target=self._lucreaza, name="HdsDvbI-date", daemon=True)

	def invalideaza(self, cale):
		if cale in self.cai:
			with self.lacat:
				self.generatie += 1
			self.trezire.set()

	def opreste(self):
		with self.lacat:
			self.activ = False
			self.generatie += 1
		self.trezire.set()

	def gata(self):
		with self.lacat:
			return self.activ and self.instalata == self.generatie

	def _instaleaza(self, generatie, semne, date, urluri):
		with self.lacat:
			if not self.activ or generatie != self.generatie:
				return
			self.date, self.urluri = date, urluri
			self.instalata = generatie
		if self.schimbat is not None:
			self.schimbat()

	def _lucreaza(self):
		while True:
			with self.lacat:
				if not self.activ:
					self.ruleaza = False
					return
			self.trezire.clear()
			try:
				semne = tuple(_semn(c) for c in self.cai)
				with self.lacat:
					if self.vazute != semne:
						self.generatie += 1
						self.vazute = semne
					generatie = self.generatie
				marca = (generatie, semne)
				if marca != self.pregatita:
					date = dict((c, _citesteJson(c, {}, strict=True)) for c in self.cai)
					# O inlocuire in timpul parsarii nu poate publica date sub semnul nou.
					if semne != tuple(_semn(c) for c in self.cai):
						self.trezire.set()
					else:
						stare = date[self.cai[0]]
						canale = stare.get("canale", [])
						legaturi = stare.get("legaturi", {})
						if (not isinstance(canale, list) or not isinstance(legaturi, dict) or
								any(not isinstance(c, dict) or not isinstance(c.get("url", ""), str) for c in canale) or
								any(not isinstance(l, dict) for l in legaturi.values())):
							raise ValueError("forma starii")
						urluri = dict((c.get("url"), c) for c in canale)
						# Pregatirea recursiva ramane pe lucrator, niciodata la fiecare eveniment GUI.
						self.publica(self._instaleaza, generatie, semne, _ingheata(date), urluri)
						self.pregatita = marca
			except (IOError, OSError, ValueError, TypeError):
				# Fotografia buna ramane pentru afisare; rezerva asteapta date certe.
				with self.lacat:
					if self.instalata == self.generatie:
						self.generatie += 1
			# Detecteaza si inlocuirile facute din afara procesului, fara stat pe GUI.
			self.trezire.wait(2.0)


def pornesteCitirea(publica, schimbat=None):
	"""Apel pe principal, publica=reactor.callFromThread. Nu citeste discul."""
	global _fotografii
	if _fotografii is not None:
		with _fotografii.lacat:
			if not _fotografii.activ and _fotografii.ruleaza:
				# Oprirea din timpul unei citiri nu porneste un al doilea cititor.
				_fotografii.activ = True
				_fotografii.generatie += 1
				_fotografii.publica, _fotografii.schimbat = publica, schimbat
				_fotografii.pregatita = None
				_fotografii.trezire.set()
	if _fotografii is None or not _fotografii.activ:
		_fotografii = _Fotografii(publica, schimbat)
		_fotografii.fir.start()
	return _fotografii


def opresteCitirea():
	if _fotografii is not None:
		_fotografii.opreste()


def invalideaza(cale=None):
	if _fotografii is not None:
		_fotografii.invalideaza(cale or CALE_STARE)


def _peInterfata():
	return _fotografii is not None and threading.current_thread() is threading.main_thread()


def _dateCititor(cale):
	if _peInterfata() and cale in _fotografii.cai:
		return _fotografii.date.get(cale, {})
	return _citesteJson(cale, {})


def _cunoscuta():
	return not _peInterfata() or _fotografii.gata()


def _citesteJson(cale, gol, strict=False):
	"""Citire sincrona pentru lucrator si tranzactia de scriere, nu pentru GUI."""
	try:
		st = os.stat(cale)
		semn = (st.st_mtime_ns, st.st_size, st.st_ino)
	except OSError as eroare:
		if strict and eroare.errno not in (errno.ENOENT, errno.ENOTDIR):
			raise
		_CACHE.pop(cale, None)
		return gol
	vechi = _CACHE.get(cale)
	if vechi is not None and vechi[0] == semn:
		return vechi[1]
	try:
		# Inchide fisierul inainte de parsare: scriitorul il poate inlocui intre timp.
		with _SCRIERE:
			with open(cale, encoding="utf-8") as f:
				text = f.read()
		date = json.loads(text)
		if not isinstance(date, type(gol)):
			raise ValueError("forma")
	except (IOError, OSError, ValueError):
		if strict:
			raise
		return gol
	_CACHE[cale] = (semn, date)
	return date


def scrieJson(cale, date):
	"""Scriere serializata, cu fisier temporar propriu si inlocuire atomica."""
	with _SCRIERE:
		nou = None
		try:
			fd, nou = tempfile.mkstemp(prefix=os.path.basename(cale) + ".", suffix=".nou",
				dir=os.path.dirname(os.path.abspath(cale)))
			with os.fdopen(fd, "w", encoding="utf-8") as f:
				json.dump(date, f)
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou, cale)
			_CACHE.pop(cale, None)
			invalideaza(cale)
			return True
		except (IOError, OSError, TypeError, ValueError) as eroare:
			print("[HdsDvbIDate] scrierea %s: %s" % (cale, eroare))
			return False
		finally:
			if nou is not None:
				try:
					os.unlink(nou)
				except OSError:
					pass


# ------------------------------------------------------------------ starea listelor
def stare(cale=None):
	return _vedere(cale or CALE_STARE)


def aplicatiiHbbtv(sursa, cale=None):
	"""Numai adresele aplicatiei canalului cerut, fara copierea tuturor canalelor la fiecare eveniment TV."""
	stare = _dateCititor(cale or CALE_STARE)
	legaturi = stare.get("hbbtv", {})
	urluri = legaturi.get(sursa, []) if isinstance(legaturi, dict) else []
	# O lista noua: apelantul nu poate modifica fotografia comuna a cititorilor.
	return list(urluri[:8]) if isinstance(urluri, list) else []


def canale(cale=None):
	return stare(cale).get("canale", _GOL_LISTA)


def canal(id_canal, cale=None):
	for c in canale(cale):
		if c.get("id") == id_canal:
			return c
	return None


def legaturi(cale=None):
	return stare(cale).get("legaturi", _GOL_DICT)


def _cheieRef(ref):
	"""cheia de legare dintr-o referinta de serviciu ('1:0:19:283D:3FB:1:C00000:0:0:0:'), fara partea de jos a
	spatiului de nume; None pentru alte referinte"""
	p = (ref or "").split(":")
	if len(p) < 7 or p[0] != "1":
		return None
	try:
		sid, tsid, onid, ns = (int(x, 16) for x in p[3:7])
	except ValueError:
		return None
	return "%X:%X:%X:%X" % (sid, tsid, onid, ns & 0xFFFF0000)


def legaturaRef(ref, cale=None):
	"""{"nume", "url", "id"} pentru canalul de satelit care are si varianta de internet, altfel None"""
	cale = cale or CALE_STARE
	# Rezerva nu porneste pana cand si diagnosticul fluxurilor este cunoscut.
	if cale == CALE_STARE and not _cunoscuta():
		return None
	leg = _dateCititor(cale).get("legaturi") or {}
	if not leg:
		return None
	cheie = _cheieRef(ref if isinstance(ref, str) else _text(ref))
	return copy.deepcopy(leg.get(cheie)) if cheie else None


def areInternet(ref, cale=None):
	if (cale is None or cale == CALE_STARE) and not _cunoscuta():
		return None
	return legaturaRef(ref, cale) is not None


def urlDinRef(ref):
	"""adresa fluxului dintr-o referinta 4097 ('4097:0:1:A9DA:0:0:0:0:0:0:https%3a//...:Nume'), decodata ca la
	scrierea buchetului (%3a, %20, %25); "" pentru alte referinte"""
	p = (ref if isinstance(ref, str) else _text(ref)).split(":")
	if len(p) < 11 or p[0] != "4097":
		return ""
	return p[10].replace("%3a", ":").replace("%3A", ":").replace("%20", " ").replace("%25", "%")


_INDEX = {"lista": None, "dupa_url": {}}


def canalUrl(url, cale=None):
	"""canalul DVB-I cu adresa data (din starea de acum), sau None; indexul dupa adresa se reface numai cand se schimba
	starea (lista de canale si pagina web intreaba pentru fiecare rand)"""
	if not url:
		return None
	cale = cale or CALE_STARE
	if _peInterfata() and cale == CALE_STARE:
		return copy.deepcopy(_fotografii.urluri.get(url))
	lista = _dateCititor(cale).get("canale") or []
	if _INDEX["lista"] is not lista:
		_INDEX["dupa_url"] = dict((c.get("url"), c) for c in lista)
		_INDEX["lista"] = lista
	return copy.deepcopy(_INDEX["dupa_url"].get(url))


# DVI2 (0.8.0, Eduard 26.11.2026 17:34): canalele oprite pentru tara omului raman in lista (se pot porni cu VPN-ul), cu
# eticheta "merge doar în <țara>" cand lista lor e a altei tari decat cea aleasa ("tara" la canal, scris de pluginul
# DVB-I); altfel eticheta veche, "oprit în țara ta"
T_DOAR_IN = N_("merge doar în %s")


def doarIn(url, cale=None, stare=None, cod=None):
	"""DVI2: numele tarii (tradus) pentru eticheta "merge doar în <țara>" a unui canal oprit pentru tara omului, sau ""
	(alta stare, tara listei necunoscuta sau chiar tara aleasa). stare: starea incercarii, cand cel care cheama o are deja
	(lista de canale: o citire de fisier mai putin pe rand)"""
	if (stare if stare is not None else stareUrl(url)[0]) != "oprit_tara":
		return ""
	if accesRefuzat(url, cod):
		return ""
	c = canalUrl(url, cale)
	tara = (c or {}).get("tara") or ""
	if not tara:
		return ""
	try:
		from Components.HdsDvbISetari import numeTara
		return numeTara(tara)
	except Exception:
		return tara


def esteDvbI(ref, cale=None):
	"""True pentru un canal DVB-I pe internet; None pana la prima fotografie cunoscuta pe GUI."""
	if (cale is None or cale == CALE_STARE) and not _cunoscuta():
		return None
	return canalUrl(urlDinRef(ref), cale) is not None


def areDvbI(ref, cale=None):
	"""True pentru canalul de satelit care are si varianta de internet si pentru canalul DVB-I insusi (eticheta DVB-I
	din bara si din lista). None pe GUI cat fotografia e necunoscuta; pluginul anunta cand poate fi recitita."""
	if (cale is None or cale == CALE_STARE) and not _cunoscuta():
		return None
	return legaturaRef(ref, cale) is not None or esteDvbI(ref, cale)


def refuriCuInternet(cale=None):
	"""cheile tuturor canalelor de satelit legate (pentru semnul din lista de canale)"""
	return set(legaturi(cale))


def _text(ref):
	try:
		return ref.toString()
	except Exception:
		return str(ref or "")


# ------------------------------------------------------------------ incercarile din casa
def incercari(cale=None):
	return copy.deepcopy(_dateCititor(cale or CALE_INCERCARI))


def stareUrl(url, cale=None):
	"""(stare, cod, ora) pentru adresa fluxului; ("", 0, 0) cand n-a fost incercata"""
	v = _dateCititor(cale or CALE_INCERCARI).get(url)
	if isinstance(v, list) and len(v) >= 3:
		return v[0], v[1], v[2]
	return "", 0, 0


def codHttpRefuz(info):
	"""Codul mascat de player, inclusiv cand manifestul merge dar un segment este refuzat."""
	try:
		from enigma import iServiceInformation
		motiv = info.getInfoString(iServiceInformation.sUser + 15) if info else ""
		campuri = (motiv or "").split("|", 3)
		if len(campuri) == 4 and campuri[3] in (
				"stream-error http-401", "stream-error http-403", "stream-error http-451"):
			return int(campuri[3][-3:])
	except Exception:
		pass
	return 0


# DRM1: al patrulea camp al unei incercari = felul ei; FEL_INCERCARE: incercarea care se uita si in manifest dupa DRM.
# O incercare cu trei campuri e scrisa de o imagine de dinainte (0.7.9 si mai vechi): "merge" al ei nu stie de DRM.
FEL_INCERCARE = 3


def incercareVeche(url, cale=None):
	"""True pentru incercarile fara DRM sau fara citirea listei media HLS."""
	v = _dateCititor(cale or CALE_INCERCARI).get(url)
	return isinstance(v, list) and len(v) >= 3 and (len(v) == 3 or
		not isinstance(v[3], int) or v[3] < FEL_INCERCARE)


STARE_DRM = "drm"   # Components/HdsDvbIIncercare.DRM (aici fara import: lista de canale si playerul intreaba des)


def protejatDrm(url, cale=None):
	"""DRM1: True cand incercarea din casa a gasit fluxul canalului DVB-I criptat cu DRM (playerul spune atunci
	"Canal protejat (DRM)" si nu-l mai porneste din nou). url poate veni din calea unei referinte (cu %3a)."""
	if not url:
		return False
	try:
		inc = _dateCititor(cale or CALE_INCERCARI)
		for u in _formeUrl(url):
			v = inc.get(u)
			if isinstance(v, list) and len(v) >= 3:
				return v[0] == STARE_DRM
		return False
	except Exception:
		return False


def _formeUrl(url):
	"""adresa asa cum e data, apoi decodata ca la scrierea buchetului (%3a, %20, %25: urlDinRef), apoi decodata intreaga
	(calea unei referinte poate veni decodata de nucleu); fara repetari"""
	forme = [url, url.replace("%3a", ":").replace("%3A", ":").replace("%20", " ").replace("%25", "%")]
	# TDN0212G: si fara antetele puse de liste dupa # sau | (User-Agent, Referer): proba DRM din HdsFilmRedare noteaza
	# adresa curata, iar HdsIptvReconectare intreaba cu adresa intreaga din referinta
	forme += [f.split("#", 1)[0].split("|", 1)[0] for f in list(forme)]
	try:
		from urllib.parse import unquote
	except ImportError:  # Python 2
		from urllib import unquote
	forme.append(unquote(url))
	rez = []
	for f in forme:
		if f not in rez:
			rez.append(f)
	return rez


def noteazaIncercari(rezultate, cale=None, acum=None):
	"""rezultate = {url: (stare, cod)}; le scrie peste cele vechi (celelalte adrese raman). -> True daca s-a scris"""
	cale = cale or CALE_INCERCARI
	acum = int(time.time() if acum is None else acum)
	# TDN0212G: citirea, schimbarea si scrierea sub acelasi lacat (RLock, scrieJson il ia din nou): pluginul DVB-I,
	# HdsDvbIRezerva si proba DRM din HdsFilmRedare scriu de pe fire diferite, iar o nota nu trebuie sa se piarda
	with _SCRIERE:
		d = dict(_citesteJson(cale, {}))
		for url, (st, cod) in rezultate.items():
			d[url] = [st, int(cod), acum, FEL_INCERCARE]
		if len(d) > MAX_INCERCARI:
			# cele mai vechi pleaca
			for url in sorted(d, key=lambda u: d[u][2])[:len(d) - MAX_INCERCARI]:
				d.pop(url, None)
		return scrieJson(cale, d)


def ascunse(cale=None):
	"""EPG2: {stare: cate} pentru canalele ascunse din buchet la ultima scriere (n-au trecut incercarea din casa)"""
	n = {}
	for c in canale(cale):
		st = c.get("ascuns") or ""
		if st:
			n[st] = n.get(st, 0) + 1
	return n


def scoase(cale=None):
	"""EPG2: {fel: cate} pentru adresele scoase din liste la ultima descarcare (clipuri, imagini de proba)"""
	v = stare(cale).get("scoase")
	return dict((k, int(x)) for k, x in v.items()) if isinstance(v, dict) else {}


def rezumat(cale_stare=None, cale_incercari=None):
	"""{stare: cate} pentru canalele de acum ale listei ("" = neincercat)"""
	n = {}
	for c in canale(cale_stare):
		st = stareUrl(c.get("url", ""), cale_incercari)[0]
		n[st] = n.get(st, 0) + 1
	return n


T_ACCES_REFUZAT = N_("acces refuzat")


def accesRefuzat(url, cod=None):
	"""401/403 nu dovedesc o restrictie geografica."""
	return (stareUrl(url)[1] if cod is None else cod) in (401, 403)
