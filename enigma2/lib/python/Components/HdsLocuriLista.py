# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLocuriLista: locuri adaugate de extensii in lista de canale pe sateliti, ca un satelit: un rand la acelasi nivel cu Astra sau
# Cablu, cu dosarele extensiei sub el, canalele in buchete adevarate, pornite prin lista obisnuita, cu eticheta locului in dreapta
# randului (si in buchetele amestecate ale omului). Nimic din logica listei nu stie ce extensie e; IPTV are drumul lui, facut inainte.
#
# Ce face o extensie: la WHERE_AUTOSTART (se cheama si la instalare, cu needsRestart=False) cheama inregistreaza(...) cu locul ei.
# Registrul sta pe disc (/etc/enigma2/hds_locuri/<id>.json), cu ce trebuie ca locul sa fie curatat si cand extensia nu mai e:
# - buchetul radacina si prefixul grupelor (dosarele de sub rand), legate din bouquets.tv sau bouquets.radio;
# - marcajul caii: o bucata din adresa fiecarui canal al locului (de obicei o adresa locala 127.0.0.1:<port>/<cale>/);
# - eticheta (din dreapta randului) si felul (in panoul listei), date de extensie, deja traduse;
# - dosarul siglelor, cand extensia isi aduce singura siglele (numele fisierului: ca in Renderer/Picon.nume_sigle).
# Doua lucruri raman numai in memorie: la_intrare (chemata cand omul intra intr-un dosar al locului, ca grupa sa se umple atunci, nu
# toate odata) si text_gol (ce vede omul peste o grupa goala, „Se incarca...” sau eroarea).
#
# Dezinstalarea: pachetul sterge numai fisierele lui. La deschiderea listei si dupa opkg (Components/HdsExtensiiLucru.py),
# curataOrfane() gaseste locurile al caror dosar de plugin nu mai exista si scoate tot: randul din index, grupele si randurile
# canalelor din orice buchet, si din Favorite (un post fara extensia lui n-ar mai porni, iar omul n-ar sti de ce). Apoi reincarca
# buchetele, ca nucleul sa nu le scrie la loc din memorie.
#
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC dau dosarele prin parametri.
import json
import os
import re
import time
import threading
import _thread
import weakref
import copy
import hashlib

try:
	from Components import HdsCapLista as _Cap
except ImportError:  # probele de pe PC
	_Cap = None

DIRECTOR = "/etc/enigma2"
DOSAR = "/etc/enigma2/hds_locuri"
PLUGINURI = "/usr/lib/enigma2/python/Plugins"
_ID = re.compile(r"^[a-z0-9_]{1,32}\Z")
_FISIER = re.compile(r"^[A-Za-z0-9_.\-]{1,100}\Z")
_PLUGIN = re.compile(r"^(?:Extensions|SystemPlugins)/[A-Za-z0-9_]{1,64}\Z")
_MARCAJ = re.compile(r"^127\.0\.0\.1:[0-9]{1,5}/[A-Za-z0-9_\-]{1,32}/\Z")
_BUCHET = re.compile(r'FROM BOUQUET "([^"/]{1,100})"')
MODURI = {"tv": 1, "radio": 2}

_VII = {}          # id -> {"la_intrare": f, "text_gol": f}: ce a dat extensia in sesiunea asta
_CACHE = {"semn": None, "locuri": []}
_CACHE_BUCHETE = {}
_MAX_BUCHETE = 128
_BUCHETE_LACAT = threading.Lock()
_foto = None
_fotoSimpla = False
_fotoInCurs = None
_fotoLa = -1000.0
_fotoGeneratie = 0
_fotoTimer = None
_fotoCai = None
_fotoClienti = []
FOTO_S = 1.0


def pregateste(dupa=None, dosar=None, pluginuri=None, director=None):
	"""Citirile pentru lista pe lucrator; publicarea si refacerea listei pe interfata."""
	global _fotoTimer, _fotoCai
	if threading.current_thread() is not threading.main_thread():
		return False
	if _fotoTimer is None:
		try:
			from enigma import eTimer
			timer = eTimer()
			timer.callback.append(_preiaFoto)
			_fotoTimer = timer
		except (ImportError, AttributeError):
			return False
		_fotoCai = (dosar or DOSAR, pluginuri or PLUGINURI, director or DIRECTOR)
	if dupa is not None:
		vii = [w for w in _fotoClienti if w() is not None]
		_fotoClienti[:] = vii
		if not any(w() == dupa for w in vii):
			_fotoClienti.append(weakref.WeakMethod(dupa))
	_cereFoto()
	return True


def _cereFoto():
	global _fotoInCurs, _fotoLa
	if _fotoTimer is None:
		return
	if _fotoInCurs is not None:
		# Daca pornirea temporizatorului a esuat, reluam colectarea, nu citirea.
		try:
			_fotoTimer.start(50, False)
		except Exception:
			pass
		return
	if time.monotonic() - _fotoLa < FOTO_S:
		return
	cerere = {"gata": False, "generatie": _fotoGeneratie, "cai": _fotoCai}
	_fotoInCurs = cerere
	def citeste():
		try:
			dosar, pluginuri, director = cerere["cai"]
			registru, semn = _registruFoto(dosar)
			locuri = [d for d in registru if os.path.isdir(os.path.join(pluginuri, d["plugin"]))]
			cai = [os.path.join(director, d["buchet"]) for d in locuri]
			inainte = tuple(_semn(cale) for cale in cai)
			semne = tuple((d["id"], _semnBuchet(cale, s)) for d, cale, s in zip(locuri, cai, inainte))
			sigle = [d["sigle"] for d in locuri if d.get("sigle") and os.path.isdir(d["sigle"])]
			if inainte != tuple(_semn(cale) for cale in cai) or semn != _inventarRegistru(dosar):
				raise _LecturaInstabila()
			with _BUCHETE_LACAT:
				active = set(cai)
				for cale in tuple(_CACHE_BUCHETE):
					if cale not in active:
						_CACHE_BUCHETE.pop(cale, None)
			cerere["foto"] = (locuri, semne, sigle)
			cerere["simpla"] = all(type(v) in (str, int, float, bool, type(None)) for d in locuri for v in d.values())
		except Exception as eroare:
			cerere["eroare"] = type(eroare).__name__
		finally:
			cerere["gata"] = True
	try:
		_thread.start_new_thread(citeste, ())
	except Exception:
		_fotoInCurs = None
		_fotoLa = time.monotonic()
		return
	try:
		_fotoTimer.start(50, False)
	except Exception:
		# Cererea ramane unica pana este preluata la urmatorul apel al listei.
		pass


def _preiaFoto():
	global _foto, _fotoSimpla, _fotoInCurs, _fotoLa
	cerere = _fotoInCurs
	if cerere is None:
		_cereFoto()
		return
	if not cerere["gata"]:
		return
	_fotoInCurs = None
	_fotoTimer.stop()
	if cerere["generatie"] != _fotoGeneratie:
		_fotoLa = -1000.0
		_cereFoto()
		return
	_fotoLa = time.monotonic()
	if "foto" not in cerere:
		_jurnal("citirea locurilor pe fir: %s" % cerere.get("eroare", "necunoscuta"))
		return
	schimbat = _foto != cerere["foto"]
	_foto = cerere["foto"]
	_fotoSimpla = cerere.get("simpla", False)
	_puneInCapLista(_foto[0])
	if schimbat:
		for w in list(_fotoClienti):
			dupa = w()
			if dupa is not None:
				try:
					dupa()
				except Exception as eroare:
					_jurnal("refacerea listei: %s" % type(eroare).__name__)


def _invalideazaFoto():
	global _fotoGeneratie, _fotoLa
	_fotoGeneratie += 1
	_fotoLa = -1000.0


def _jurnal(text):
	print("[HdsLocuriLista] %s" % text)


def _semn(cale):
	try:
		st = os.stat(cale)
		return (st.st_dev, st.st_ino, st.st_size,
			getattr(st, "st_mtime_ns", st.st_mtime), getattr(st, "st_ctime_ns", st.st_ctime))
	except (FileNotFoundError, NotADirectoryError):
		return None


class _LecturaInstabila(Exception):
	"""Citirea se reia pe lucrator, fotografia publicata ramane intreaga."""


def _inventarRegistru(dosar):
	"""Data directorului singura nu observa rescrierea unui JSON existent."""
	inainte = _semn(dosar)
	try:
		nume = sorted(n for n in os.listdir(dosar) if n.endswith(".json"))
	except FileNotFoundError:
		if inainte is not None:
			raise _LecturaInstabila()
		nume = []
	semne = tuple((n, _semn(os.path.join(dosar, n))) for n in nume)
	if inainte != _semn(dosar) or any(s is None for n, s in semne):
		raise _LecturaInstabila()
	return (os.path.abspath(dosar), inainte, semne)


def _registruFoto(dosar):
	"""Un singur registru retinut; copia nu imprumuta obiecte mutabile apelantului."""
	global _CACHE
	semn = _inventarRegistru(dosar)
	cache = _CACHE
	if semn != cache["semn"]:
		locuri = _citesteRegistrul(dosar)
		if not getattr(locuri, "complet", True) or semn != _inventarRegistru(dosar):
			raise _LecturaInstabila()
		cache = {"semn": semn, "locuri": locuri}
		_CACHE = cache
	return copy.deepcopy(cache["locuri"]), semn


def _semnBuchet(cale, semn):
	"""Continutul decide refacerea; amprenta se calculeaza numai dupa schimbarea metadatelor."""
	if semn is None:
		with _BUCHETE_LACAT:
			_CACHE_BUCHETE.pop(cale, None)
		return None
	with _BUCHETE_LACAT:
		cache = _CACHE_BUCHETE.get(cale)
	if cache is not None and cache[0] == semn:
		return cache[1]
	text = _citeste(cale)
	if text is None or semn != _semn(cale):
		raise _LecturaInstabila()
	amprenta = hashlib.sha256(text.encode("utf-8", "surrogateescape")).digest()
	with _BUCHETE_LACAT:
		# Excedentul nu evacueaza intrarile calde la fiecare parcurgere.
		if cale in _CACHE_BUCHETE or len(_CACHE_BUCHETE) < _MAX_BUCHETE:
			_CACHE_BUCHETE[cale] = (semn, amprenta)
	return amprenta


def _scrie(cale, text):
	"""Atomic: un buchet taiat pe jumatate ar pierde canale."""
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _citeste(cale):
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape", newline="") as f:
			return f.read()
	except (IOError, OSError):
		return None


def _valid(d):
	return (isinstance(d, dict) and bool(_ID.match(str(d.get("id")))) and d.get("mod") in MODURI and bool(_FISIER.match(str(d.get("buchet"))))
		and bool(_FISIER.match(str(d.get("prefix")))) and bool(_MARCAJ.match(str(d.get("marcaj")))) and bool(_PLUGIN.match(str(d.get("plugin"))))
		and isinstance(d.get("nume"), str) and bool(d["nume"]))


class _Registru(list):
	# Iterarea pentru curatarea orfanelor pastreaza exact regulile existente.
	complet = True


def _citesteRegistrul(dosar=DOSAR):
	rez = _Registru()
	try:
		nume = sorted(os.listdir(dosar))
	except (FileNotFoundError, NotADirectoryError):
		return rez
	except OSError:
		rez.complet = False
		return rez
	for n in nume:
		if not n.endswith(".json"):
			continue
		try:
			d = json.loads(_citeste(os.path.join(dosar, n)) or "")
		except ValueError:
			rez.complet = False
			continue
		if _valid(d):
			rez.append(d)
	return rez


def locuri(mod=None, dosar=DOSAR, pluginuri=PLUGINURI):
	"""Locurile din registru ale caror extensii exista, in ordine stabila. Se citeste din nou numai cand registrul se schimba."""
	if threading.current_thread() is threading.main_thread():
		if _fotoTimer is None and dosar == DOSAR and pluginuri == PLUGINURI:
			pregateste()
		if _fotoCai is not None and _fotoCai[:2] == (dosar, pluginuri):
			_cereFoto()
			lista = _foto[0] if _foto is not None else ()
			if _fotoSimpla:
				return [dict(d) for d in lista if mod is None or d["mod"] == mod]
			return copy.deepcopy([d for d in lista if mod is None or d["mod"] == mod])
	registru, semn = _registruFoto(dosar)
	_puneInCapLista(registru)
	rez = [d for d in registru if os.path.isdir(os.path.join(pluginuri, d["plugin"]))]
	return [d for d in rez if mod is None or d["mod"] == mod]


def _puneInCapLista(lista):
	if _Cap is not None:
		_Cap.CAI_EXTRA[:] = [d["marcaj"] for d in lista]


def inregistreaza(id_loc, nume, mod, buchet, prefix, marcaj, eticheta, plugin, fel="", sigle="", la_intrare=None, text_gol=None,
		dosar=DOSAR, director=DIRECTOR, date_radio=None):
	"""Locul unei extensii. Se poate chema la fiecare pornire: scrie numai ce s-a schimbat. -> True daca s-a schimbat ceva pe disc
	(atunci cine cheama reincarca buchetele, dupa ce isi scrie si grupele: reincarca()).
	date_radio(cale) -> {"text", "piesa", "rass"} sau None: textul unui post al locului pentru ecranul radio si pagina, cand extensia il stie
	(Components/HdsRadioDate.rds). Numai citiri din memorie: se cheama pe firul interfetei."""
	d = {"id": id_loc, "nume": nume, "mod": mod, "buchet": buchet, "prefix": prefix, "marcaj": marcaj, "eticheta": eticheta, "plugin": plugin,
		"fel": fel, "sigle": sigle}
	if not _valid(d):
		_jurnal("loc respins: %r" % (id_loc,))
		return False
	_VII[id_loc] = {"la_intrare": la_intrare, "text_gol": text_gol, "date_radio": date_radio}
	schimbat = False
	os.makedirs(dosar, exist_ok=True)
	cale = os.path.join(dosar, id_loc + ".json")
	text = json.dumps(d, ensure_ascii=False, sort_keys=True)
	if _citeste(cale) != text:
		_scrie(cale, text)
		_CACHE["semn"] = None
		_invalideazaFoto()
		schimbat = True
	if sigle:
		try:
			os.makedirs(sigle, exist_ok=True)
		except OSError as e:
			_jurnal("dosarul siglelor: %s" % e)
	return _leagaIndex(d, director) or schimbat


def _randIndex(d):
	return '#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet\r\n' % (MODURI[d["mod"]], d["buchet"])


def _leagaIndex(d, director=DIRECTOR):
	"""Randul radacinii in bouquets.<mod>, la sfarsit: numerele canalelor omului nu se muta. Nucleul incarca un buchet numai prin index."""
	cale = os.path.join(director, "bouquets." + d["mod"])
	text = _citeste(cale)
	if text is None:
		text = "#NAME Bouquets (%s)\r\n" % ("TV" if d["mod"] == "tv" else "Radio")
	if ('FROM BOUQUET "%s"' % d["buchet"]) in text:
		return False
	if text and not text.endswith("\n"):
		text += "\r\n"
	_scrie(cale, text + _randIndex(d))
	return True


def refRadacina(d):
	return '1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (MODURI[d["mod"]], d["buchet"])


def fisierDinCale(cale):
	m = _BUCHET.search(cale or "")
	return m.group(1) if m else None


def locDosar(cale, mod=None):
	"""Locul caruia ii apartine un dosar (radacina sau o grupa), sau None."""
	fisier = fisierDinCale(cale)
	if not fisier:
		return None
	for d in locuri(mod):
		if fisier == d["buchet"] or fisier.startswith(d["prefix"]):
			return d
	return None


def locCanal(cale, mod=None):
	"""Locul unui canal, dupa bucata din adresa lui; merge si in buchetele amestecate ale omului."""
	if not cale:
		return None
	c = cale.replace("%3a", ":").replace("%3A", ":")
	for d in locuri(mod):
		if d["marcaj"] in c:
			return d
	return None


def etichete():
	"""[(marcaj, eticheta)] pentru ServiceList.setPathLabel."""
	return [(d["marcaj"], d["eticheta"]) for d in locuri() if d.get("eticheta")]


def dosareSigle():
	if _fotoCai is not None and threading.current_thread() is threading.main_thread():
		_cereFoto()
		return list(_foto[2]) if _foto is not None else []
	return [d["sigle"] for d in locuri() if d.get("sigle") and os.path.isdir(d["sigle"])]


def semnatura(mod=None):
	"""Se schimba cand se schimba locurile sau dosarele lor de sus: lista pe sateliti se reface."""
	if _fotoCai is not None and threading.current_thread() is threading.main_thread():
		_cereFoto()
		if _foto is None:
			return ()
		ident = {d["id"] for d in _foto[0] if mod is None or d["mod"] == mod}
		return tuple(s for s in _foto[1] if s[0] in ident)
	return tuple((d["id"], _semnBuchet(os.path.join(DIRECTOR, d["buchet"]),
		_semn(os.path.join(DIRECTOR, d["buchet"])))) for d in locuri(mod))


def laIntrare(cale, gata):
	"""Omul intra intr-un dosar al unui loc. `gata()`: pe firul enigma2, cand grupa s-a schimbat. -> True cand extensia a preluat
	intrarea (lista nu mai intra in dosar)."""
	d = locDosar(cale)
	f = (_VII.get(d["id"]) or {}).get("la_intrare") if d else None
	if f is None:
		return False
	try:
		return bool(f(fisierDinCale(cale), gata))
	except Exception as e:
		_jurnal("la intrare: %s: %s" % (type(e).__name__, e))
		return False


def textGol(cale):
	"""Ce vede omul peste o grupa goala: „Se incarca...”, eroarea, sau nimic."""
	d = locDosar(cale)
	f = (_VII.get(d["id"]) or {}).get("text_gol") if d else None
	if f is None:
		return ""
	try:
		return f(fisierDinCale(cale)) or ""
	except Exception as e:
		_jurnal("text gol: %s: %s" % (type(e).__name__, e))
		return ""


def dateRadio(cale):
	"""Textul pe care il da extensia pentru un post al locului ei, sau None. Fara cale de flux (un canal obisnuit) nu cauta nimic."""
	if not cale:
		return None
	d = locCanal(cale)
	f = (_VII.get(d["id"]) or {}).get("date_radio") if d else None
	if f is None:
		return None
	try:
		return f(cale)
	except Exception as e:
		_jurnal("date radio: %s: %s" % (type(e).__name__, e))
		return None


def reincarca():
	"""Buchetele din nou in nucleu. Pe firul enigma2."""
	try:
		from enigma import eDVBDB
		eDVBDB.getInstance().reloadBouquets()
	except Exception as e:
		_jurnal("reincarcarea: %s: %s" % (type(e).__name__, e))


def _curataBuchet(text, marcaj_codat, buchet, prefix):
	"""Textul unui buchet fara randurile locului: canalele (dupa adresa) si legaturile spre dosarele lui, cu descrierea de sub ele."""
	rez = []
	sari = False
	schimbat = False
	for r in text.splitlines(True):
		if r.startswith("#SERVICE"):
			m = _BUCHET.search(r)
			fisier = m.group(1) if m else None
			sari = marcaj_codat in r.lower() or fisier == buchet or (fisier is not None and fisier.startswith(prefix))
			if sari:
				schimbat = True
				continue
		elif r.startswith("#DESCRIPTION") and sari:
			sari = False
			continue
		else:
			sari = False
		rez.append(r)
	return ("".join(rez), schimbat)


def _stergeLoc(d, director=DIRECTOR):
	marcaj = d["marcaj"].replace(":", "%3a").lower()
	try:
		nume = os.listdir(director)
	except OSError:
		return
	for n in nume:
		cale = os.path.join(director, n)
		if n == d["buchet"] or n.startswith(d["prefix"]):
			try:
				os.unlink(cale)
			except OSError as e:
				_jurnal("%s: %s" % (n, e))
			continue
		if n.endswith((".tv", ".radio")) and os.path.isfile(cale):
			text = _citeste(cale)
			if text is None:
				continue
			nou, schimbat = _curataBuchet(text, marcaj, d["buchet"], d["prefix"])
			if schimbat:
				_scrie(cale, nou)


def grupeLipsa(dosar=DOSAR, director=DIRECTOR, pluginuri=PLUGINURI):
	"""EDC1312A (13.12.2026, EDT0712A C7): grupele unui loc se scriu pe disc abia cand omul intra in ele (la_intrare), iar
	editoarele de pe PC (E-Channelizer, dreamboxEDIT) arunca la salvare randurile FROM BOUQUET al caror fisier lipseste:
	dupa o trimitere de pe PC, „Radio online” ramanea numai cu Favorite. Aici fiecare grupa a radacinii fara fisier primeste
	unul gol (#NAME cu numele din #DESCRIPTION), cu ora veche (1 ian. 2000), ca extensia sa o umple tot la intrare (o grupa
	„proaspata” nu s-ar mai cere). Numai disc, fara reincarcare: nucleul arata deja grupa goala. -> fisierele scrise."""
	scrise = []
	for d in locuri(dosar=dosar, pluginuri=pluginuri):
		text = _citeste(os.path.join(director, d["buchet"]))
		lipsa = {}           # fisier -> numele din #DESCRIPTION (sau fisierul)
		fisier = None
		for r in (text or "").splitlines():
			if r.startswith("#SERVICE"):
				m = _BUCHET.search(r)
				fisier = m.group(1) if m and m.group(1).startswith(d["prefix"]) and _FISIER.match(m.group(1)) else None
				if fisier is not None and fisier not in lipsa and not os.path.exists(os.path.join(director, fisier)):
					lipsa[fisier] = fisier
				else:
					fisier = None
			elif r.startswith("#DESCRIPTION") and fisier is not None:
				nume = r[12:].lstrip(": ").strip()
				if nume:
					lipsa[fisier] = nume
				fisier = None
		for fisier, nume in lipsa.items():
			cale = os.path.join(director, fisier)
			try:
				_scrie(cale, "#NAME %s\r\n" % nume)
				os.utime(cale, (_ORA_VECHE, _ORA_VECHE))
				scrise.append(fisier)
			except OSError as e:
				_jurnal("grupa goala %s: %s" % (fisier, e))
	if scrise:
		_jurnal("grupe goale scrise pentru editoarele de pe PC: %s" % ", ".join(scrise))
	return scrise


_ORA_VECHE = 946684800      # 01.01.2000: mai veche decat orice „proaspata” a unei extensii


def _grupeRadacina(text, prefix):
	"""Fisierele grupelor locului legate din radacina, in ordine."""
	rez = []
	for r in (text or "").splitlines():
		if r.startswith("#SERVICE"):
			m = _BUCHET.search(r)
			if m and m.group(1).startswith(prefix):
				rez.append(m.group(1))
	return rez


def _marcajNumit(text):
	"""Un marcaj cu numele scris in randul SERVICE (1:64:...::Nume): asa il scriu editoarele de pe PC; extensiile il lasa gol."""
	for r in (text or "").splitlines():
		if r.startswith("#SERVICE 1:64:"):
			campuri = r[9:].split(":", 11)
			if len(campuri) > 11 and campuri[11].strip():
				return True
	return False


def radaciniEditate(dosar=DOSAR, director=DIRECTOR, pluginuri=PLUGINURI, liniste=30, acum=None):
	"""EDC1312A-2 (13.12.2026, EDT0712A C1/C6 pentru locuri): radacina unui loc (Radio online, DAB+ terestru) o scrie extensia numai
	la pornire. dreamboxEDIT arunca randurile FROM BOUQUET (raman numai marcajele), E-Channelizer muta marcajele sus; ambele scriu cu
	LF, extensia si nucleul cu CRLF. Aici: radacina buna (CRLF sau cu grupe si fara marcaj numit) se tine in hds_locuri/<id>.radacina;
	una scrisa de un editor (fara CRLF si fara grupe sau cu marcaj numit), linistita de `liniste` secunde, se pune la loc din copie.
	Numai disc; reincarcarea o face cine cheama, pe firul interfetei. -> fisierele radacinilor puse la loc."""
	acum = time.time() if acum is None else acum
	puse = []
	for d in locuri(dosar=dosar, pluginuri=pluginuri):
		cale = os.path.join(director, d["buchet"])
		text = _citeste(cale)
		if not text:
			continue
		copie = os.path.join(dosar, d["id"] + ".radacina")
		grupe = _grupeRadacina(text, d["prefix"])
		editat = "\r\n" not in text and (not grupe or _marcajNumit(text))
		if not editat:
			if grupe and _citeste(copie) != text:
				try:
					_scrie(copie, text)
				except OSError as e:
					_jurnal("copia radacinii %s: %s" % (d["id"], e))
			continue
		vechi = _citeste(copie)
		if not vechi or vechi == text or not _grupeRadacina(vechi, d["prefix"]):
			continue
		try:
			if acum - os.path.getmtime(cale) < liniste:
				continue
			_scrie(cale, vechi)
			puse.append(d["buchet"])
		except OSError as e:
			_jurnal("radacina %s: %s" % (d["id"], e))
	if puse:
		_jurnal("radacini puse la loc dupa un editor de pe PC: %s" % ", ".join(puse))
	return puse


def curataOrfane(dosar=DOSAR, director=DIRECTOR, pluginuri=PLUGINURI):
	"""Locurile fara extensie: scoase de tot. -> True daca s-a curatat ceva (buchetele s-au reincarcat)."""
	if not os.path.isdir(dosar):
		return False
	orfane = [d for d in _citesteRegistrul(dosar) if not os.path.isdir(os.path.join(pluginuri, d["plugin"]))]
	if not orfane:
		return False
	for d in orfane:
		_jurnal("extensia %s nu mai e: scot locul %s" % (d["plugin"], d["id"]))
		_stergeLoc(d, director)
		_VII.pop(d["id"], None)
		try:
			os.unlink(os.path.join(dosar, d["id"] + ".json"))
		except OSError as e:
			_jurnal("registrul: %s" % e)
		try:
			os.unlink(os.path.join(dosar, d["id"] + ".radacina"))
		except FileNotFoundError:
			pass
		except OSError as e:
			_jurnal("copia radacinii: %s" % e)
	_CACHE["semn"] = None
	_invalideazaFoto()
	if dosar == DOSAR:
		reincarca()
	return True
