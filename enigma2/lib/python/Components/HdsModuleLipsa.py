# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsModuleLipsa.py: un plugin care cade fiindca ii lipseste un modul Python (ModuleNotFoundError) primeste modulul singur, din
# feedul nostru, fara intrebare si fara repornirea interfetei (06.11.2026, lotul module-lipsa-071; Eduard: modulele mici in imagine, cele
# mari in feedul imaginii, descarcate automat cand le cere un plugin).
#
# Harta modul -> pachet: HARTA (data/hds-module-pachete.json, in /usr/share/enigma2), facuta din pachetele .ipk ale feedului de
# lucru-sesiune/oe-60/pluginuri-compat/unelte/module_inventar.py (caile usr/lib/python3.14/...), nu scrisa de mana. Numai un modul din
# harta porneste ceva; numele altor module nu ajung niciodata la opkg.
# 0.7.8 (CM1, RaiPlay pe chardet, raportul 928793): harta din imagine ramanea in urma feedului (41 de pachete python3 publicate dupa
# ea nu ajungeau singure la pluginuri). Acum feedul spune singur ce are: indexul Packages al surselor noastre are, in strofa fiecarui
# pachet, "Python-Modules: chardet" si "Libraries: libuchardet.so.0" (scrise la fiecare publicare de oe-build/feed_actualizare.py,
# scrie_index, din fisierele pachetului). Un modul pe care harta din imagine nu-l are se cauta in listele descarcate de opkg update
# (_hartaFeed), numai ale surselor noastre; harta din imagine ramane pentru receptorul fara liste (fara internet inca). Tot asa,
# un plugin al carui modul nativ (.so) nu porneste fiindca ii lipseste o biblioteca ("libuchardet.so.0: cannot open shared object
# file") primeste biblioteca prin aceeasi coada ca modulele de acces (cereBiblioteca): cea din mesaj si cele care mai lipsesc
# modulelor .so ale pluginului (Components/HdsBibliotecaLipsa.lipsaPlugin), apoi pluginul porneste ca dupa un modul instalat.
#
# Cand:
#   - la citirea listei de pluginuri (Components/PluginComponent.py: readPluginList -> dupaCitire): pluginul cazut la import cu un modul
#     din harta intra in coada; prima citire e la pornire, inainte de sesiune, deci coada asteapta porneste(session) din mytest.py si
#     INTARZIERE_PORNIRE_MS (interfata intai);
#   - la deschiderea unui plugin (Plugins/Plugin.py reportError), la un ecran cazut (mytest.py handleScreenCrash) si la o eroare din C++
#     (Components/HdsPluginExtern.py): aceeasi coada, iar la sfarsit mesajul spune "deschide-l din nou".
# Cum: o lucrare opkg a gestionarului de extensii (Components/HdsExtensiiLucru.Lucrare: aceeasi coada pentru televizor si pagina web,
# acelasi jurnal hds-extensii.log), una odata. Cu opkg ocupat (alta lucrare, o descarcare a listei, zavorul opkg) se reincearca peste
# PAS_ASTEPTARE_MS, fara sa se piarda incercarea. Listele surselor noastre lipsa sau mai vechi de VARSTA_LISTE_S: intai opkg update, o
# data pe sesiune; o descarcare cazuta (de pilda fara internet inca, la pornire) se reia de MAX_ESECURI_LISTE ori. Pachetul se
# instaleaza numai daca cea mai noua versiune din toate listele e intr-un feed HD Satelit (feedul de pluginuri externe sau al
# imaginii; opkg alege singur cea mai noua, deci altfel ar lua-o din sursa altcuiva). Dupa instalare lista
# pluginurilor se citeste din nou (Lucrare); pluginul care acum se incarca intra in liste pe loc (PluginComponent.activeazaAcum).
# Pe ecran: mesajul mic al imaginii (Screens/HdsAnuntRetea), nemodal: "Se instalează modulul X pentru Y.", apoi "Y este gata." sau
# motivul. Un pachet pe care feedul nu-l are se tine minte pe disc (LIPSA_FISIER): o zi, fara opkg update la fiecare pornire
# (0.7.5, vezi REINCERCARE_S). O singura incercare pe pachet si sesiune; cel mult MAX_PE_PLUGIN pachete pentru acelasi plugin; un pachet deja instalat, cu
# pluginul cazut tot pe el, nu se mai instaleaza (fara bucla). Ce se intampla se vede si in pagina web: motivul din lista pluginurilor
# care nu se deschid (textStare) si lucrarea in curs din /extensions.
# Nu importa nimic din enigma la incarcare (probele de pe PC); RADACINA pune un dosar in fata cailor de sistem, numai la probe. Nu arunca.
import json
import os
import re
import sys
import time

RADACINA = ""
HARTA = "/usr/share/enigma2/hds-module-pachete.json"
# 0.7.4 (P4, Eduard 11.11.2026 21:55): bibliotecile vechi ale programelor altora (de obicei module de acces) pe care le are feedul
# extern, cu pachetul care le aduce: un program care cade pe una din ele (Components/HdsBibliotecaLipsa.py citeste antetul ELF) o
# primeste prin aceeasi coada (cereBiblioteca). Numai numele de aici ajung la opkg.
BIBLIOTECI = {
	"libcrypto.so.1.0.0": "openssl10-compat",
	"libssl.so.1.0.0": "openssl10-compat",
	# OpenSSL 1.0.2 cu numele din OE-Alliance (SONAME .so.1.0.2, programele facute pe imaginile cu 1.0.2): acelasi ABI ca bibliotecile
	# lui openssl10-compat, iar pachetele libcrypto1.0.2/libssl1.0.2 au numai legatura spre ele. Pachete separate, fiindca pe un
	# receptor care are deja openssl10-compat cererea lui nu mai aduce nimic (instalat) si numele .so.1.0.2 ar lipsi mai departe.
	"libcrypto.so.1.0.2": "libcrypto1.0.2",
	"libssl.so.1.0.2": "libssl1.0.2",
	"libcrypto.so.1.1": "openssl11-compat",
	"libssl.so.1.1": "openssl11-compat",
	"libcrypto.so.3": "openssl3-compat",
	"libssl.so.3": "openssl3-compat",
	"libcrypt.so.1": "libxcrypt-compat",
	"ld-linux.so.3": "ld-linux-compat",
	"libcurl.so.4": "libcurl4",  # 13.11.2026: NCam_15.8 (RAED) cere si libcurl, pe care feedul extern il are (LIB)
	# CPS0612A (06.12.2026, proba .122): dupa treapta pe 0.8.0 (imaginea din 27.11 nu are pcsc-lite-lib, copia punea la loc
	# numai modulele) oscam, ncam, oscam-emu si oscam-smod nu porneau; pe receptoarele care au facut-o, modulul ales primeste
	# biblioteca singur la pornirea interfetei (HdsBibliotecaLipsa.verificaAlese), cel ales mai tarziu cand nu porneste
	"libpcsclite.so.1": "pcsc-lite-lib",
}
OPKG_INFO = "/var/lib/opkg/info"
INTARZIERE_PORNIRE_MS = 20000
PAS_ASTEPTARE_MS = 60000
PAS_URMATOR_MS = 1500
VARSTA_LISTE_S = 3 * 24 * 3600
MAX_PE_PLUGIN = 3
MAX_ESECURI_LISTE = 3
DURATA_MESAJ_MS = 9000
# 0.7.5 (asistenta 821342, TODO 14.11 19:10): un pachet pe care feedul nu-l are (python3-fissix lipsea din feedul 0.7.4) pornea
# opkg update si "nu se instaleaza: lipsa" la FIECARE pornire a interfetei, fiindca rezultatul se tinea numai in memorie. Acum
# pachetul lipsa se tine minte pe disc (LIPSA_FISIER), cu ora si semnul listelor surselor noastre (semnListe). Timp de
# REINCERCARE_S, la pornirile urmatoare nu mai porneste opkg update: cu aceleasi liste nu se face nimic, iar cu liste schimbate
# (un opkg update al altcuiva, alt feed) se cauta in ele, fara descarcare. Dupa REINCERCARE_S, o incercare intreaga, ca inainte.
LIPSA_FISIER = "/etc/enigma2/hds-module-lipsa.json"
REINCERCARE_S = 24 * 3600
# OAW0712A (07.12.2026): si o instalare CAZUTA se tine minte acolo ("fel": "esuat", cu motivul), nu numai lipsa din feed. Pe 0.8.0
# tema straina (HdsPartiTema) cerea OAWeather dupa fiecare pornire a interfetei, iar opkg cadea de fiecare data pe Conflicts-ul
# subpachetului enigma2-hdsatelit-oaweather-compat (AS594: zeci de incercari in hds-extensii.log, AS632: sase, in doua zile),
# fiindca rezultatul tinea numai cat sesiunea. Acum, dupa o cadere, la pornirile urmatoare nu se mai incearca cat timp listele
# surselor noastre sunt aceleasi si n-au trecut REINCERCARE_S; o lista noua (o reparatie in feed, un opkg update al oricui)
# aduce o incercare noua, iar o instalare reusita sterge amintirea.
# 0.7.8 (CM1): campurile din strofele indexului (cheile cu litere mici, ca in HdsPachete.citeste_strofe)
CAMP_MODULE = "python-modules"
CAMP_BIBLIOTECI = "libraries"
MAX_PLUGIN_SO = 64

_MODUL = re.compile(r"No module named '([^']+)'")
_IMPORT_OPRIT = re.compile(r"import of ([A-Za-z_][A-Za-z0-9_.]*) halted; None in sys\.modules")
_NUME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,200}\Z")
# numele unei biblioteci partajate (libuchardet.so.0, libsrt.so.1.5, ld-linux.so.3), fara cale
_BIBLIOTECA = re.compile(r"^(?:lib|ld-)[A-Za-z0-9_+.\-]{0,200}\.so(?:\.[0-9]{1,9}){0,6}\Z")
# mesajul lui dlopen (ImportError la importul unui modul .so, OSError din ctypes)
_BIBLIOTECA_LIPSA = re.compile(r"((?:lib|ld-)[A-Za-z0-9_+.\-]{0,200}\.so(?:\.[0-9]{1,9}){0,6}): cannot open shared object file")

_lipsa = [None]      # {pachet: {"cand": ora primei lipse, "semn": semnListe()}}, citit din LIPSA_FISIER o data
_harta = [None]
_bibliotecileHartii = [None]   # {biblioteca: pachet} din HARTA ("biblioteci", 0.7.8)
_feed = {"semn": None, "module": {}, "biblioteci": {}}   # din listele surselor noastre, citite din nou cand se schimba
_coada = []          # [{"pachet", "modul", "pluginuri": {cale: {"nume", "cand"}}}], in ordinea cererilor
_rezultat = {}       # pachet -> {"stare": instalat | esuat | refuzat | lipsa | instalat_dar_cade, "motiv": text}
_pePlugin = {}       # calea pluginului -> cate pachete i s-au instalat in sesiunea asta
_scanate = set()     # pluginurile ale caror module .so au fost citite (cereBibliotecilePluginului), o data pe sesiune
_stare = {"sesiune": None, "pornit": False, "ceas": None, "lucrare": None, "liste": False, "esecuri_liste": 0}


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsModuleLipsa] %s" % text)


def _c(cale):
	return RADACINA + cale if RADACINA else cale


# ---------------------------------------------------------------- harta si cererile

def harta():
	"""{modul: pachet} din HARTA, citita o data; {} cand lipseste sau e stricata"""
	if _harta[0] is None:
		h, b = {}, {}
		try:
			with open(_c(HARTA), encoding="utf-8") as f:
				date = json.load(f)
			if date.get("format") == 1 and isinstance(date.get("module"), dict):
				h = dict((m, p) for m, p in date["module"].items() if _NUME.match(m) and _pachetBun(p))
				if isinstance(date.get("biblioteci"), dict):
					b = dict((n, p) for n, p in date["biblioteci"].items() if _BIBLIOTECA.match(n) and _pachetBun(p))
		except (OSError, ValueError, AttributeError) as e:
			_jurnal("harta %s: %s" % (HARTA, e))
		_harta[0] = h
		_bibliotecileHartii[0] = b
	return _harta[0]


def _citesteLista(cale, module, biblioteci):
	"""Campurile Python-Modules si Libraries dintr-o lista Packages descarcata de opkg: module[modul] = pachet (numai pachetele
	python3-* si twistedsnmp*, ca harta), biblioteci[biblioteca] = pachet; la acelasi nume ramane primul pachet."""
	pachet = None
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as fh:
			for r in fh:
				if not r.strip():
					pachet = None
					continue
				if r[:1] in " \t" or ":" not in r:
					continue
				camp, valoare = r.split(":", 1)
				camp = camp.strip().lower()
				if camp == "package":
					p = valoare.strip()
					pachet = p if _pachetBun(p) else None
				elif pachet is None:
					continue
				elif camp == CAMP_MODULE and pachet.startswith(("python3-", "twistedsnmp")):
					for m in valoare.split()[:200]:
						if _NUME.match(m):
							module.setdefault(m, pachet)
				elif camp == CAMP_BIBLIOTECI:
					for b in valoare.split()[:200]:
						if _BIBLIOTECA.match(b):
							biblioteci.setdefault(b, pachet)
	except (IOError, OSError) as e:
		_jurnal("lista %s: %r" % (cale, e))


def _hartaFeed(conf=None):
	"""({modul: pachet}, {biblioteca: pachet}) din listele surselor noastre (_sursaNoastra), citite din nou numai cand se schimba
	listele (semnListe); ({}, {}) cand nu se pot citi. Sursele altora nu conteaza: numai ce publicam noi."""
	try:
		conf = conf or _configurare()
		semn = semnListe(conf)
		if _feed["semn"] is not None and semn == _feed["semn"]:
			return _feed["module"], _feed["biblioteci"]
		module, biblioteci = {}, {}
		for n, a in sorted(conf.surse):
			if _sursaNoastra(conf, n, a):
				_citesteLista(os.path.join(_c(conf.lists_dir), n), module, biblioteci)
		_feed.update(semn=semn, module=module, biblioteci=biblioteci)
		return module, biblioteci
	except Exception as e:
		_jurnal("listele feedului: %r" % (e,))
		return {}, {}


def _prefix(modul, h):
	parti = modul.split(".")
	for i in range(len(parti), 0, -1):
		p = h.get(".".join(parti[:i]))
		if p:
			return p
	return None


def _pachetBun(nume):
	return isinstance(nume, str) and re.match(r"^[a-z0-9][a-z0-9+.\-]{0,120}\Z", nume) is not None


def modulDinEroare(eroare):
	"""numele modulului lipsa dintr-o exceptie (ModuleNotFoundError.name) sau din textul ei; None altfel"""
	if isinstance(eroare, ImportError) and getattr(eroare, "name", None) and "No module named" in str(eroare):
		return eroare.name
	gasit = _MODUL.search(str(eroare or ""))
	if gasit is None:
		gasit = _IMPORT_OPRIT.search(str(eroare or ""))
	return gasit.group(1) if gasit else None


def pachetPentru(modul):
	"""pachetul din harta pentru modul (cel mai lung prefix cu puncte: Crypto.Cipher -> Crypto), sau None. Intai harta din
	imagine (drumul de la pornire, fara liste); apoi listele feedului nostru (0.7.8, campul Python-Modules)."""
	if not modul or not _NUME.match(modul):
		return None
	return _prefix(modul, harta()) or _prefix(modul, _hartaFeed()[0])


def bibliotecaDinEroare(eroare):
	"""numele bibliotecii lipsa din eroarea lui dlopen ("libuchardet.so.0: cannot open shared object file"), sau None"""
	gasit = _BIBLIOTECA_LIPSA.search(str(eroare or ""))
	return gasit.group(1) if gasit else None


def pachetBiblioteca(biblioteca):
	"""pachetul feedului nostru pentru biblioteca: BIBLIOTECI (bibliotecile vechi ale programelor altora, cu legaturile lor), harta
	din imagine, apoi listele feedului nostru (campul Libraries); None pentru un nume rau sau necunoscut."""
	if not biblioteca or not _BIBLIOTECA.match(biblioteca):
		return None
	p = BIBLIOTECI.get(biblioteca)
	if p:
		return p
	harta()
	return (_bibliotecileHartii[0] or {}).get(biblioteca) or _hartaFeed()[1].get(biblioteca)


def hartaBiblioteci():
	"""{biblioteca: pachet} cunoscute (pentru HdsBibliotecaLipsa.lipsaPlugin): listele feedului, harta din imagine, BIBLIOTECI peste"""
	harta()
	h = dict(_hartaFeed()[1])
	h.update(_bibliotecileHartii[0] or {})
	h.update(BIBLIOTECI)
	return h


def instalat(pachet):
	return os.path.exists(_c("%s/%s.control" % (OPKG_INFO, pachet)))


def cere(eroare, cale, nume, cand="incarcare"):
	"""Pachetul pus in coada pentru pluginul de la `cale`, sau None (modul in afara hartii, deja incercat, deja instalat)."""
	try:
		modul = modulDinEroare(eroare)
		if modul is None:
			# 0.7.8 (CM1): un modul .so al pluginului nu porneste fiindca ii lipseste o biblioteca
			return cereBibliotecilePluginului(eroare, cale, nume, cand)
		pachet = pachetPentru(modul)
		if pachet is None:
			return None
		cale = cale or nume or ""
		if instalat(pachet):
			# pachetul e pe receptor si pluginul tot cade pe el: nu e o lipsa a imaginii; o singura data in jurnal
			if _rezultat.get(pachet, {}).get("stare") != "instalat_dar_cade":
				_rezultat[pachet] = {"stare": "instalat_dar_cade", "motiv": str(eroare)}
				_jurnal("%s e instalat, dar %s tot nu gaseste %s" % (pachet, nume, modul))
			return None
		if pachet in _rezultat:
			return None
		if _pePlugin.get(cale, 0) >= MAX_PE_PLUGIN:
			return None
		el = next((x for x in _coada if x["pachet"] == pachet), None)
		if el is None:
			el = {"pachet": pachet, "modul": modul, "pluginuri": {}}
			_coada.append(el)
			_jurnal("in coada: %s (modulul %s, pentru %s)" % (pachet, modul, nume))
		el["pluginuri"].setdefault(cale, {"nume": nume or cale.rsplit("/", 1)[-1], "cand": cand})
		el.setdefault("module", set()).add(modul)
		if _stare["pornit"]:
			_programeaza(PAS_URMATOR_MS)
		return pachet
	except Exception as e:
		_jurnal("cere: %r" % (e,))
		return None


def cereBiblioteca(biblioteca, cale, nume, cand="program", dupa=None):
	"""Pachetul din BIBLIOTECI pus in coada pentru programul de la `cale` (modulul `nume`), sau None. `dupa()` se cheama dupa o
	instalare reusita (de pilda: modulul de acces porneste din nou). Aceleasi reguli ca la cere(): o incercare pe pachet si sesiune,
	nimic pentru un pachet deja instalat."""
	try:
		pachet = pachetBiblioteca(biblioteca)
		if pachet is None or not _pachetBun(pachet):
			return None
		cale = cale or nume or ""
		if instalat(pachet):
			if pachet not in _rezultat:
				_rezultat[pachet] = {"stare": "instalat_dar_cade", "motiv": ""}
				_jurnal("%s e instalat, dar %s tot nu gaseste %s" % (pachet, nume, biblioteca))
			return None
		if pachet in _rezultat:
			return None
		el = next((x for x in _coada if x["pachet"] == pachet), None)
		if el is None:
			el = {"pachet": pachet, "modul": biblioteca, "fel": "biblioteca", "pluginuri": {}}
			_coada.append(el)
			_jurnal("in coada: %s (biblioteca %s, pentru %s)" % (pachet, biblioteca, nume))
		el["pluginuri"].setdefault(cale, {"nume": nume or cale.rsplit("/", 1)[-1], "cand": cand, "dupa": dupa})
		if _stare["pornit"]:
			_programeaza(PAS_URMATOR_MS)
		return pachet
	except Exception as e:
		_jurnal("cereBiblioteca: %r" % (e,))
		return None


def _bibliotecaPluginDinEroare(eroare, cale):
	prima = bibliotecaDinEroare(eroare)
	if prima is not None:
		return prima
	if not str(eroare or "").endswith(": undefined symbol: swr_convert"):
		return None
	# Un modul media omite DT_NEEDED pentru swresample: dlopen spune simbolul, nu biblioteca.
	from Components.HdsBiblioteciMedia import necesara
	return necesara(_c(cale) if cale else "", eroare)


def cereBibliotecilePluginului(eroare, cale, nume, cand="incarcare"):
	"""0.7.8 (CM1): pluginul de la `cale` a cazut fiindca un modul .so al lui nu gaseste o biblioteca. In coada: biblioteca din
	mesajul lui dlopen (care o spune numai pe prima) si cele care mai lipsesc modulelor .so ale pluginului, cand feedul nostru le
	are (pachetBiblioteca), fiecare o data, cu randul in jurnal, ca la modulele de acces. Dupa instalare pluginul porneste ca dupa
	un modul instalat (dupaLucrare). Intoarce primul pachet pus in coada, sau None."""
	try:
		prima = _bibliotecaPluginDinEroare(eroare, cale)
		if prima is None:
			return None
		cale = cale or nume or ""
		if _pePlugin.get(cale, 0) >= MAX_PE_PLUGIN:
			return None
		cerute = [prima]
		if cale.startswith("/") and cale not in _scanate:
			# o data pe sesiune si plugin: la recitirile listei, biblioteca din mesaj ajunge
			_scanate.add(cale)
			try:
				from Components import HdsBibliotecaLipsa
			except ImportError:
				import HdsBibliotecaLipsa
			for b, _p in HdsBibliotecaLipsa.lipsaPlugin(cale, hartaBiblioteci(), MAX_PLUGIN_SO):
				if b not in cerute:
					cerute.append(b)
		puse = []
		ramase = MAX_PE_PLUGIN - _pePlugin.get(cale, 0)   # si aici cel mult MAX_PE_PLUGIN pachete pentru acelasi plugin
		for b in cerute:
			if len(puse) >= ramase:
				_jurnal("%s: cel mult %d pachete pentru un plugin; %s ramane" % (nume or cale, MAX_PE_PLUGIN, b))
				break
			p = cereBiblioteca(b, cale, nume, cand)
			if p and p not in puse:
				puse.append(p)
		if not puse and pachetBiblioteca(prima) is None and ("biblioteca:" + prima) not in _rezultat:
			# o data pe sesiune: biblioteca nu e in feedul nostru (de pilda libavcodec.so.62, ffmpeg 8)
			_rezultat["biblioteca:" + prima] = {"stare": "lipsa", "motiv": ""}
			_jurnal("%s cere biblioteca %s, pe care feedul nostru nu o are" % (nume or cale, prima))
		return puse[0] if puse else None
	except Exception as e:
		_jurnal("cereBibliotecilePluginului: %r" % (e,))
		return None


def cerePachet(pachet, cine, nume, dupa=None):
	"""0.7.6 (NCP, TODO 15.11 10:27): un pachet al feedului nostru pus in coada pentru altceva decat un plugin cazut (de pilda pluginul
	de setari al unei teme straine, Components/HdsPartiTema.py), sau None. In liniste: fara mesajele "Se instalează modulul ...";
	`dupa(reusit)` se cheama la sfarsitul lucrarii opkg (True dupa instalare, False cand n-a reusit) si spune omului ce e de spus. Aceleasi reguli ca la
	cere(): numai din feedul HD Satelit, o incercare pe pachet si sesiune, lipsa din feed tinuta minte o zi, nimic daca e instalat."""
	try:
		if not _pachetBun(pachet) or instalat(pachet) or pachet in _rezultat:
			return None
		cine = cine or nume or pachet
		el = next((x for x in _coada if x["pachet"] == pachet), None)
		if el is None:
			el = {"pachet": pachet, "modul": pachet, "fel": "pachet", "pluginuri": {}}
			_coada.append(el)
			_jurnal("in coada: %s (pentru %s)" % (pachet, nume or cine))
		el["pluginuri"].setdefault(cine, {"nume": nume or cine, "cand": "pachet", "dupa": dupa})
		if _stare["pornit"]:
			_programeaza(PAS_URMATOR_MS)
		return pachet
	except Exception as e:
		_jurnal("cerePachet: %r" % (e,))
		return None


def _dupaPachet(el, reusit):
	for cale, v in el["pluginuri"].items():
		if callable(v.get("dupa")):
			try:
				v["dupa"](reusit)
			except Exception as e:
				_jurnal("dupa %s: %r" % (cale, e))


def dupaCitire(plugins):
	"""Dupa readPluginList: pluginurile cazute la import pe un modul din harta (erori cu "modul")."""
	try:
		for e in list(getattr(plugins, "erori", {}).values()):
			modul = e.get("modul") or modulDinEroare(e.get("mesaj"))
			if modul:
				cere(ImportError("No module named '%s'" % modul), e.get("path"), e.get("nume"), "incarcare")
			else:
				# 0.7.8 (CM1): un modul .so al pluginului fara biblioteca (mesajul lui dlopen, pastrat in erori)
				cere(ImportError(e.get("mesaj")), e.get("path"), e.get("nume"), "incarcare")
	except Exception as e:
		_jurnal("dupaCitire: %r" % (e,))


def dinExceptie(eroare, cale=None, nume=None):
	"""Un plugin cazut la deschidere (ecran, functie, apel din C++) pe un modul lipsa."""
	return cere(eroare, cale, nume, "deschidere")


def textStare(modul):
	"""Motivul pentru om din lista pluginurilor care nu se deschid (televizor si web), sau None (ramane "Lipsește modulul X")."""
	pachet = pachetPentru(modul)
	if pachet is None:
		return None
	if _stare["lucrare"] is not None and _stare["lucrare"]["pachet"] == pachet:
		return _t("Se instalează modulul %s") % modul
	if any(x["pachet"] == pachet for x in _coada):
		return _t("Modulul %s se instalează în curând") % modul
	r = _rezultat.get(pachet)
	if r and r["stare"] in ("esuat", "refuzat", "lipsa"):
		return _t("Lipsește modulul %s. Nu s-a putut instala: %s") % (modul, r["motiv"])
	if r and r["stare"] == "instalat_dar_cade" and r.get("motiv"):
		return _t("Pachetul %s este instalat, dar modulul %s nu se încarcă: %s") % (pachet, modul, r["motiv"])
	return None


# ---------------------------------------------------------------- lucrul, unul odata

_serviciiInCurs = False
_serviciiPornite = False
_serviciiOprite = False
_modulePregatite = False


def _opresteServiciilePornirii():
	global _serviciiOprite
	_serviciiOprite = True


def _incarcaModulePornire():
	global _serviciiInCurs
	if _serviciiInCurs:
		return True
	try:
		from twisted.internet import reactor
	except ImportError:
		return False
	_serviciiInCurs = True

	def lucru():
		# Aceste module proprii nu folosesc enigma2/config la import. Pornirea
		# lor (ceasurile si evenimentele) se face abia in apelul inapoi.
		import importlib
		for nume in ("HdsModuleAcces", "HdsBibliotecaLipsa", "HdsSrvid", "HdsOrdineAcces"):
			try:
				importlib.import_module("Components." + nume)
			except Exception as e:
				_jurnal("incarcarea %s: %s" % (nume, type(e).__name__))
		reactor.callFromThread(gata)

	def gata():
		global _serviciiInCurs, _modulePregatite
		_serviciiInCurs = False
		_modulePregatite = True
		if not _serviciiOprite:
			porneste(_stare["sesiune"])

	try:
		reactor.addSystemEventTrigger("before", "shutdown", _opresteServiciilePornirii)
		reactor.callInThread(lucru)
	except Exception as e:
		_serviciiInCurs = False
		_jurnal("incarcarea serviciilor pe fir: %s" % type(e).__name__)
	return True


def porneste(session):
	"""Coada si serviciile dupa sesiune; importurile grele se pregatesc pe fir."""
	global _serviciiPornite
	_stare["sesiune"], _stare["pornit"] = session, True
	if _coada:
		_programeaza(INTARZIERE_PORNIRE_MS)
	if _serviciiPornite or _serviciiOprite:
		return
	if not _modulePregatite and not RADACINA and _incarcaModulePornire():
		return
	_serviciiPornite = True
	try:
		# modulul de acces ales care n-a pornit la pornirea receptorului fiindca ii lipseste o biblioteca din feed (0.7.4, P4)
		from Components import HdsBibliotecaLipsa
		HdsBibliotecaLipsa.verificaAlese()
	except Exception as e:
		_jurnal("verificaAlese: %r" % (e,))
	try:
		# 0.7.5: modulul ales oprit de altcineva la repornirea interfetei porneste din nou, ca la pornirea receptorului
		from Components import HdsModuleAcces
		HdsModuleAcces.dupa_pornirea_interfetei()
	except Exception as e:
		_jurnal("dupa_pornirea_interfetei: %r" % (e,))
	try:
		# 0.7.7 (MGR/PLAN-078 punctul 5): oscam.srvid2 din lista de canale in dosarul modulului ales, cand omul nu are fisierul lui
		# (Components/HdsSrvid.py), pe un fir, dupa lucrul greu de la pornire
		from Components import HdsSrvid
		try:
			from twisted.internet import reactor
		except ImportError:
			HdsSrvid.porneste()
		else:
			reactor.callInThread(HdsSrvid.porneste)
	except Exception as e:
		_jurnal("HdsSrvid: %r" % (e,))
	try:
		# 0.8.0 (CAS1): ordinea sistemelor de acces invatata pe canal (Components/HdsOrdineAcces.py)
		from Components import HdsOrdineAcces
		HdsOrdineAcces.porneste(session)
	except Exception as e:
		_jurnal("HdsOrdineAcces: %r" % (e,))
	if _coada:
		_programeaza(INTARZIERE_PORNIRE_MS)


def _programeaza(ms):
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _stare["ceas"] is None:
		_stare["ceas"] = eTimer()
		_stare["ceas"].callback.append(_urmatorul)
	if not _stare["ceas"].isActive():
		_stare["ceas"].start(ms, True)


def _X():
	from Components import HdsExtensiiLucru
	return HdsExtensiiLucru


def _opkgRuleaza():
	"""alt opkg tine zavorul lui (SSH, web, o actualizare): aceeasi verificare ca la actualizari
	(Components/HdsActualizari.opkg_ocupat: /run/opkg.lock, citit din /proc/locks fara sa ia zavorul). Inainte se citea
	/var/run/opkg.lock, unde opkg din imagine nu-l pune niciodata, deci nu se vedea niciun opkg."""
	try:
		try:
			from Components.HdsActualizari import opkg_ocupat
		except ImportError:
			from HdsActualizari import opkg_ocupat
		return bool(opkg_ocupat(RADACINA or "/"))
	except Exception as e:
		_jurnal("zavorul opkg: %r" % (e,))
		return False


def _ocupat():
	try:
		X = _X()
		if X.lucrareInCurs() or X.descarcareInCurs():
			return True
	except Exception:
		pass
	return _opkgRuleaza()


def _configurare():
	from Components import HdsPachete
	return HdsPachete.citeste_configurarea(RADACINA or "/")


def _sursaNoastra(conf, nume, adresa):
	"""sursa e un feed HD Satelit: al imaginii (stb.hdsatelit.com, https) sau cel de pluginuri externe, nu una adaugata de om"""
	try:
		import types
		X = _X()
		return X.felFeed(types.SimpleNamespace(configurare=conf), nume, adresa) in (X.FEED_HDS, X.FEED_EXTERN)
	except Exception as e:
		_jurnal("sursa %s: %r" % (nume, e))
		return False


def semnListeNoastre(conf=None):
	"""{nume: (mtime_ns, marime, inode) sau None} pentru lista fiecarei surse de-ale noastre (_sursaNoastra); se ia chiar
	inainte de opkg update, ca listeBune sa vada care liste a scris descarcarea (fara ceas: opkg rescrie lista la fiecare
	descarcare reusita, chiar cu acelasi continut)."""
	conf = conf or _configurare()
	rez = {}
	for n, a in conf.surse:
		if not _sursaNoastra(conf, n, a):
			continue
		try:
			st = os.stat(os.path.join(_c(conf.lists_dir), n))
			rez[n] = (st.st_mtime_ns, st.st_size, st.st_ino)
		except OSError:
			rez[n] = None
	return rez


def semnInainte():
	"""semnListeNoastre() inainte de opkg update; None cand nu se poate citi (atunci listeBune cere codul 0, ca pana acum)"""
	try:
		return semnListeNoastre()
	except Exception as e:
		_jurnal("listele inainte de opkg update: %r" % (e,))
		return None


def listeBune(cod, inainte):
	"""Dupa opkg update: True cand codul e 0 sau, cu alt cod, cand descarcarea a scris macar o lista de-a noastra (semnul ei
	s-a schimbat fata de `inainte`, luat cu semnInainte). opkg update iese cu 255 si cand cade numai o sursa straina (pusa de
	om, de un plugin sau adusa de copia setarilor, cu serverul ei oprit) sau numai una de-a noastre (0.7.9, EXA7: pe ZGEMMA
	H8.2H Plus feedul pluginurilor externe nu avea dosarul procesorului, 404); ce instalam singuri (modulele, bibliotecile,
	driverele: Components/HdsDriverLipsa) vine numai din feedul nostru. O lista de-a noastra scrisa acum arata ca serverul
	raspunde si internetul merge: mergem mai departe cu listele care sunt (pachetul cautat in ele, provenienta), ca actualizarea
	din meniu (Components/HdsActualizari._dupa_update), fara mesajul fals de lipsa internetului si fara 3 incercari degeaba.
	Niciuna scrisa (fara internet, serverul oprit): False, ca pana acum."""
	if cod == 0:
		return True
	if not inainte:
		return False
	try:
		acum = semnListeNoastre()
	except Exception as e:
		_jurnal("listele dupa opkg update: %r" % (e,))
		return False
	if set(acum) != set(inainte):
		return False
	scrise = sorted(n for n in acum if acum[n] is not None and acum[n] != inainte[n])
	if not scrise:
		return False
	cazute = sorted(set(acum) - set(scrise))
	if cazute:
		_jurnal("opkg update: cod %s; listele noastre descarcate: %s; nedescarcate: %s (merg mai departe cu listele care sunt)" % (
			cod, ", ".join(scrise), ", ".join(cazute)))
	else:
		_jurnal("opkg update: cod %s, dar listele feedului nostru s-au descarcat toate (a cazut numai o sursa straina)" % cod)
	return True


def listeVechi(conf=None, acum=None):
	"""True cand o sursa de-a noastra nu are lista descarcata sau lista e mai veche de VARSTA_LISTE_S"""
	conf = conf or _configurare()
	acum = time.time() if acum is None else acum
	noastre = [(n, a) for n, a in conf.surse if _sursaNoastra(conf, n, a)]
	if not noastre:
		return True
	for n, _a in noastre:
		f = os.path.join(_c(conf.lists_dir), n)
		try:
			if acum - os.path.getmtime(f) > VARSTA_LISTE_S:
				return True
		except OSError:
			return True
	return False


def candidati(pachet, conf=None):
	"""[(versiune, sursa, a_noastra)] pentru pachet, din listele tuturor surselor, pe arhitecturile receptorului"""
	from Components import HdsPachete as P
	conf = conf or _configurare()
	rez = []
	for n, a in conf.surse:
		f = os.path.join(_c(conf.lists_dir), n)
		if not os.path.isfile(f):
			continue
		try:
			for s in P.citeste_strofe(f):
				if s.get("package") == pachet and P._arhitectura_buna(s.get("architecture", ""), conf.arhitecturi):
					rez.append((s.get("version", ""), n, _sursaNoastra(conf, n, a)))
		except Exception as e:
			_jurnal("lista %s: %r" % (n, e))
	return rez


def provenienta(pachet, conf=None):
	"""(versiunea de instalat, None) cand cea mai noua versiune a pachetului e intr-un feed de-al nostru; altfel (None, motivul)"""
	from Components import HdsPachete as P
	c = candidati(pachet, conf)
	if not c:
		return None, "lipsa"
	cel_mai_nou = c[0]
	for x in c[1:]:
		if P.compara_versiuni(x[0], cel_mai_nou[0]) > 0 or (P.compara_versiuni(x[0], cel_mai_nou[0]) == 0 and x[2] and not cel_mai_nou[2]):
			cel_mai_nou = x
	if not cel_mai_nou[2]:
		return None, "straina"
	return cel_mai_nou[0], None


# ---------------------------------------------------------------- pachetele lipsa din feed, tinute minte intre porniri

def semnListe(conf=None):
	"""semnul listelor surselor noastre: numele, adresa, marimea si ora fiecarei liste descarcate. Se schimba la orice opkg
	update care aduce alta lista si la schimbarea adresei feedului."""
	conf = conf or _configurare()
	parti = []
	for n, a in sorted(conf.surse):
		if not _sursaNoastra(conf, n, a):
			continue
		try:
			st = os.stat(os.path.join(_c(conf.lists_dir), n))
			parti.append("%s|%s|%d|%d" % (n, a, st.st_size, int(st.st_mtime)))
		except OSError:
			parti.append("%s|%s|-" % (n, a))
	return ";".join(parti)


def _citesteLipsa():
	if _lipsa[0] is None:
		d = {}
		try:
			with open(_c(LIPSA_FISIER), encoding="utf-8") as f:
				date = json.load(f)
			for p, v in (date.get("pachete") or {}).items():
				if _pachetBun(p) and isinstance(v, dict) and isinstance(v.get("cand"), (int, float)):
					d[p] = {"cand": float(v["cand"]), "semn": str(v.get("semn", ""))}
					if v.get("fel") == "esuat":
						d[p].update(fel="esuat", motiv=str(v.get("motiv", ""))[:300])
		except FileNotFoundError:
			pass
		except (OSError, ValueError, AttributeError) as e:
			_jurnal("%s: %s" % (LIPSA_FISIER, e))
		_lipsa[0] = d
	return _lipsa[0]


def _scrieLipsa():
	cale = _c(LIPSA_FISIER)
	try:
		nou = cale + ".nou"
		with open(nou, "w", encoding="utf-8") as f:
			json.dump({"format": 1, "pachete": _citesteLipsa()}, f, sort_keys=True)
		os.replace(nou, cale)
	except OSError as e:
		_jurnal("nu pot scrie %s: %s" % (LIPSA_FISIER, e))


def lipsaRecenta(pachet, conf=None, acum=None):
	"""None cand pachetul nu e tinut minte ca lipsa sau au trecut REINCERCARE_S (o incercare intreaga); altfel "aceleasi"
	(listele nu s-au schimbat de atunci) sau "schimbate" (se cauta in listele de acum, fara opkg update)."""
	v = _citesteLipsa().get(pachet)
	acum = time.time() if acum is None else acum
	if v is None or not 0 <= acum - v["cand"] < REINCERCARE_S:
		return None
	return "aceleasi" if v["semn"] == semnListe(conf) else "schimbate"


def tineMinteLipsa(pachet, conf=None, acum=None):
	"""pachetul lipsa din feed, cu semnul listelor de acum; ora ramane a primei lipse cat timp tine REINCERCARE_S"""
	d = _citesteLipsa()
	acum = time.time() if acum is None else acum
	v = d.get(pachet)
	cand = v["cand"] if v is not None and 0 <= acum - v["cand"] < REINCERCARE_S else acum
	d[pachet] = {"cand": cand, "semn": semnListe(conf)}
	_scrieLipsa()


def uitaLipsa(pachet):
	if _citesteLipsa().pop(pachet, None) is not None:
		_scrieLipsa()


def tineMinteEsuat(pachet, motiv, conf=None, acum=None):
	"""OAW0712A: instalarea pachetului a cazut (opkg a iesit cu eroare); se tine minte cu semnul listelor de acum si cu motivul,
	ca o lipsa din feed (lipsaRecenta), cu ora ultimei caderi"""
	d = _citesteLipsa()
	d[pachet] = {"cand": time.time() if acum is None else acum, "semn": semnListe(conf), "fel": "esuat",
		"motiv": str(motiv or "")[:300]}
	_scrieLipsa()


def motivEsuat(pachet):
	"""OAW0712A: motivul ultimei instalari cazute tinute minte ("" cand n-a avut motiv), sau None (nu e tinuta minte o cadere)"""
	v = _citesteLipsa().get(pachet)
	return v.get("motiv", "") if v is not None and v.get("fel") == "esuat" else None


def _textNeinstalat(el, motiv):
	if motiv != "lipsa":
		return _t("Altă sursă are o versiune mai nouă; nu o instalez singur.")
	if el.get("fel") == "biblioteca":
		return _t("Feedul HD Satelit nu are biblioteca.")
	return _t("Feedul HD Satelit nu are modulul.")


def _mesaj(text):
	s = _stare["sesiune"]
	if s is None or not text:
		return
	try:
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(s, text, "", DURATA_MESAJ_MS)
	except Exception as e:
		_jurnal("mesaj: %r" % (e,))


def _numePluginuri(el):
	return ", ".join(sorted(set(v["nume"] for v in el["pluginuri"].values())))


def _urmatorul():
	"""Primul pachet din coada: lista surselor, provenienta, lucrarea opkg. Chemat de ceas."""
	try:
		if not _coada or _stare["lucrare"] is not None:
			return
		if _ocupat():
			_programeaza(PAS_ASTEPTARE_MS)
			return
		el = _coada[0]
		conf = _configurare()
		amintire = lipsaRecenta(el["pachet"], conf)
		if amintire is not None:
			# lipsea din feed la o pornire de curand: fara opkg update; cu liste schimbate intre timp, cautat in ele
			versiune, motiv = provenienta(el["pachet"], conf) if amintire == "schimbate" else (None, "lipsa")
			if versiune is not None:
				_pornesteLucrarea(el, versiune)
				return
			_coada.pop(0)
			esuat = motivEsuat(el["pachet"]) if amintire == "aceleasi" else None
			if esuat is not None:
				# OAW0712A: a cazut la o pornire de curand, cu aceleasi liste: aceeasi cadere, fara opkg
				_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": esuat or _t("Operațiunea nu a reușit.")}
				_jurnal("%s nu se instaleaza: a cazut la ultima incercare (%s); din nou cand se schimba listele sau peste %d ore" % (
					el["pachet"], esuat or "-", REINCERCARE_S // 3600))
				_programeaza(PAS_URMATOR_MS)
				return
			_rezultat[el["pachet"]] = {"stare": "lipsa" if motiv == "lipsa" else "refuzat", "motiv": _textNeinstalat(el, motiv)}
			if amintire == "schimbate" and motiv == "lipsa":
				tineMinteLipsa(el["pachet"], conf)
			_jurnal("%s nu se instaleaza: %s (tinut minte, listele %s; fara opkg update pana la %d ore)" % (
				el["pachet"], motiv, amintire, REINCERCARE_S // 3600))
			_programeaza(PAS_URMATOR_MS)
			return
		if not _stare["liste"] and listeVechi(conf):
			_stare["liste"] = True
			_actualizeazaListele()
			return
		versiune, motiv = provenienta(el["pachet"], conf)
		if versiune is None:
			if motiv == "lipsa" and not _stare["liste"]:
				# pachetul poate fi nou in feed: o data, lista din nou
				_stare["liste"] = True
				_actualizeazaListele()
				return
			_coada.pop(0)
			_rezultat[el["pachet"]] = {"stare": "lipsa" if motiv == "lipsa" else "refuzat", "motiv": _textNeinstalat(el, motiv)}
			if motiv == "lipsa":
				tineMinteLipsa(el["pachet"], conf)
			_jurnal("%s nu se instaleaza: %s" % (el["pachet"], motiv))
			_programeaza(PAS_URMATOR_MS)
			return
		_pornesteLucrarea(el, versiune)
	except Exception as e:
		_jurnal("urmatorul: %r" % (e,))


def _actualizeazaListele():
	X = _X()
	_jurnal("opkg update inainte de instalare")
	inainte = semnInainte()
	d = X.pornesteDescarcarea()

	def gata(eveniment, parametru):
		if eveniment == X.IpkgComponent.EVENT_DONE:
			d.removeCallback(gata)
			if listeBune(parametru, inainte):
				_stare["esecuri_liste"] = 0
				_programeaza(PAS_URMATOR_MS)
				return
			_jurnal("opkg update: cod %s" % parametru)
			listaCazuta(X)
	d.addCallback(gata)


def listaCazuta(X=None):
	"""opkg update n-a mers (fara internet inca, la o pornire cu Wi-Fi lent; serverul nu raspunde): se reincearca de cel mult
	MAX_ESECURI_LISTE ori la PAS_ASTEPTARE_MS, fara sa se piarda incercarea pachetelor; dupa aceea pachetele din coada raman
	neinstalate in sesiunea asta, cu motivul descarcarii (nu "feedul nu are modulul", care ar fi neadevarat)."""
	X = X or _X()
	_stare["esecuri_liste"] = _stare.get("esecuri_liste", 0) + 1
	if _stare["esecuri_liste"] < MAX_ESECURI_LISTE:
		_stare["liste"] = False
		_programeaza(PAS_ASTEPTARE_MS)
		return
	try:
		motiv = (X.STARE.get("descarcare") or {}).get("motiv") or _t("Operațiunea nu a reușit.")
	except Exception:
		motiv = _t("Operațiunea nu a reușit.")
	primul = _coada[0] if _coada else None
	for el in _coada:
		_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": motiv}
	del _coada[:]
	_jurnal("listele surselor nu se descarca (%d incercari): %s" % (_stare["esecuri_liste"], motiv))
	if primul is not None and primul.get("fel") != "pachet":
		_mesaj(_t("Modulul %s nu s-a instalat: %s") % (primul["modul"], motiv))


def planModul(el, versiune):
	"""planul lucrarii opkg (Components/HdsExtensiiLucru.Lucrare) pentru pachetul din coada"""
	X = _X()
	argumente = X.opkgArguments("install", [el["pachet"]])
	if argumente is None:
		return None
	if el.get("fel") == "pachet":
		titlu = el["pachet"]
	else:
		titlu = (_t("biblioteca %s") if el.get("fel") == "biblioteca" else _t("modulul %s")) % el["modul"]
	return {"fel": "instaleaza", "titlu": titlu, "nume": titlu, "subtitlu": _numePluginuri(el), "icoana": "altele", "randuri": [],
		"nota": "", "externe": [], "notaCuloare": "", "buton": N_("Instalează"), "argumente": argumente, "repornire": False,
		"pachete": [el["pachet"]], "tinte": [{"nume": el["pachet"], "titlu": el["pachet"], "la": versiune, "de": "", "acces": False}],
		"automat": True}


def _pornesteLucrarea(el, versiune):
	X = _X()
	plan = planModul(el, versiune)
	if plan is None:
		_coada.pop(0)
		_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": _t("Numele pachetului nu este valid.")}
		return
	_stare["lucrare"] = el
	l = _lucrareModul(X, plan, el)

	def ascultator(eveniment, *date):
		if eveniment == "gata":
			l.lasa(ascultator)
			dupaLucrare(el, l)
	l.asculta(ascultator)
	_jurnal("instalez %s %s pentru %s" % (el["pachet"], versiune, _numePluginuri(el)))
	if el.get("fel") == "pachet":
		pass
	elif el.get("fel") == "biblioteca":
		_mesaj(_t("Se instalează biblioteca %s pentru %s.") % (el["modul"], _numePluginuri(el)))
	else:
		_mesaj(_t("Se instalează modulul %s pentru %s.") % (el["modul"], _numePluginuri(el)))
	l.porneste()


def _uitaImporturiLipsa(el):
	"""Dupa instalare, reciteste dosarele modulelor si scoate numai intrarile negative cerute."""
	if el.get("fel") in ("biblioteca", "pachet"):
		return False
	# FileFinder poate tine minte lipsa chiar dupa instalare daca ora dosarului
	# nu s-a schimbat la rezolutia sistemului de fisiere. Modulele vii nu se reincarca.
	from importlib import invalidate_caches
	invalidate_caches()
	schimbat = False
	for modul in el.get("module", (el["modul"],)):
		if modul in sys.modules and sys.modules[modul] is None:
			del sys.modules[modul]
			schimbat = True
	return schimbat


def _lucrareModul(X, plan, el):
	"""Scope negative import recovery to the installer's existing plugin read."""
	if el.get("fel") in ("biblioteca", "pachet"):
		return X.Lucrare(plan)

	class LucrareModul(X.Lucrare):
		def _gataVerificata(self, cod, verificare):
			# Use the same verified success conditions as Lucrare, without disk IO.
			tinte = self.plan.get("tinte") or []
			bune, rele, acum = verificare if verificare is not None else ([], tinte, None)
			facut = bool(bune) and len(bune) == len(tinte) and not rele
			reusit = cod == 0 and (not tinte or facut) and not self.oprit
			if cod == 255 and facut and self.schimbat and not self.oprit and self.neconfigurateInainte is not None:
				reusit = (X.numaiEroriVechi(self.linii, self.neconfigurateInainte) and acum is not None and
					bool(self.neconfigurateInainte) and not any(n not in self.neconfigurateInainte for n in acum))
			if not reusit or self._eroareSiguranta:
				return super()._gataVerificata(cod, verificare)
			from Components import PluginComponent
			importa = PluginComponent._importaPlugin

			def importaReinnoit(categorie, nume, cale, *args, **kwargs):
				if cale not in el["pluginuri"]:
					return importa(categorie, nume, cale, *args, **kwargs)
				_uitaImporturiLipsa(el)
				incercate = set()
				while True:
					try:
						return importa(categorie, nume, cale, *args, **kwargs)
					except ImportError as eroare:
						gasit = _IMPORT_OPRIT.search(str(eroare))
						modul = gasit.group(1) if gasit else None
						# Only an actual negative dependency encountered by this import.
						if not modul or modul in incercate or modul not in sys.modules or sys.modules[modul] is not None:
							raise
						incercate.add(modul)
						del sys.modules[modul]

			PluginComponent._importaPlugin = importaReinnoit
			try:
				return super()._gataVerificata(cod, verificare)
			finally:
				if PluginComponent._importaPlugin is importaReinnoit:
					PluginComponent._importaPlugin = importa

	return LucrareModul(plan)


def dupaLucrare(el, lucrare, plugins=None):
	"""Sfarsitul lucrarii opkg: pluginurile care acum se incarca intra in liste, mesajul pe ecran, urmatorul din coada."""
	try:
		if _coada and _coada[0] is el:
			_coada.pop(0)
		elif el in _coada:
			_coada.remove(el)
		_stare["lucrare"] = None
		rez = getattr(lucrare, "rezultat", None) or {}
		if not rez.get("reusit"):
			motiv = rez.get("stare") or _t("Operațiunea nu a reușit.")
			_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": motiv}
			# OAW0712A: pe disc, ca pornirea urmatoare a interfetei sa nu reia aceeasi instalare cazuta (o lucrare oprita de om nu)
			if not getattr(lucrare, "oprit", False):
				tineMinteEsuat(el["pachet"], motiv)
			if el.get("fel") == "pachet":
				_jurnal("%s nu s-a instalat: %s" % (el["pachet"], motiv))
				_dupaPachet(el, False)
			elif el.get("fel") == "biblioteca":
				_mesaj(_t("Biblioteca %s nu s-a instalat: %s") % (el["modul"], motiv))
			else:
				_mesaj(_t("Modulul %s nu s-a instalat: %s") % (el["modul"], motiv))
			return
		_rezultat[el["pachet"]] = {"stare": "instalat", "motiv": ""}
		uitaLipsa(el["pachet"])
		if el.get("fel") == "pachet":
			_jurnal("%s instalat pentru %s" % (el["pachet"], _numePluginuri(el)))
			_dupaPachet(el, True)
			return
		pluginuri = el["pluginuri"]
		if el.get("fel") == "biblioteca":
			# programele (module de acces) nu sunt pluginuri de activat: fiecare porneste din nou prin dupa(), dar numai dupa ultima
			# biblioteca pe care o mai asteapta (mgcamd cere trei pachete, deci trei elemente in coada: o pornire dupa primul ar cadea)
			# 0.7.8 (CM1): bibliotecile cerute de pluginuri (cand: incarcare, deschidere) merg mai jos, ca modulele
			programe = dict((c, v) for c, v in pluginuri.items() if v.get("cand") not in ("incarcare", "deschidere"))
			pluginuri = dict((c, v) for c, v in pluginuri.items() if c not in programe)
			if programe or not pluginuri:
				nume = []
				for cale, v in programe.items():
					if any(cale in x["pluginuri"] for x in _coada):
						continue
					nume.append(v["nume"])
					if callable(v.get("dupa")):
						try:
							v["dupa"]()
						except Exception as e:
							_jurnal("dupa %s: %r" % (cale, e))
				_jurnal("%s instalat; pornite din nou: %s" % (el["pachet"], ", ".join(sorted(set(nume))) or "-"))
				if nume:
					_mesaj(_t("Biblioteca %s s-a instalat; %s pornește din nou.") % (el["modul"], ", ".join(sorted(set(nume)))))
			if not pluginuri:
				return
		if plugins is None:
			from Components.PluginComponent import plugins
		erori = dict((e.get("path"), e) for e in getattr(plugins, "erori", {}).values())
		gata, cad, deschide = [], [], []
		for cale, v in pluginuri.items():
			_pePlugin[cale] = _pePlugin.get(cale, 0) + 1
			if v["cand"] == "deschidere":
				deschide.append(v["nume"])
			elif cale in erori:
				cad.append((v["nume"], erori[cale]))
			else:
				gata.append(cale)
		pornite = []
		if gata and hasattr(plugins, "activeazaAcum"):
			pornite = plugins.activeazaAcum(gata, _stare["sesiune"])
		if gata:
			# rezultatul lucrarii (pagina web, ecranul extensiilor deschis): fara "repornește interfața" pentru pluginul pornit acum
			rez.update(stare=_t("Gata"), butoane=[N_("Închide")], ales=0, repornire=False, culoare="bun")
		texte = []
		for cale in gata:
			texte.append(_t("%s este gata.") % pluginuri[cale]["nume"])
		for nume in deschide:
			if el.get("fel") == "biblioteca":
				texte.append(_t("Biblioteca %s s-a instalat. Deschide din nou %s.") % (el["modul"], nume))
			else:
				texte.append(_t("Modulul %s s-a instalat. Deschide din nou %s.") % (el["modul"], nume))
		for nume, e in cad:
			# alt modul lipsa: dupaCitire l-a pus deja in coada (si o alta biblioteca din feed, 0.7.8); altfel motivul
			modul = e.get("modul")
			# dupaCitire has already resolved the package; use memory only here.
			pachet = (_prefix(modul, _harta[0] or {}) or _prefix(modul, _feed["module"])) if modul else None
			if not any(x["pachet"] == pachet for x in _coada) and not _bibliotecaInCoada(e):
				motiv = e.get("mesaj") or ""
				if pachet == el["pachet"]:
					_rezultat[pachet] = {"stare": "instalat_dar_cade", "motiv": motiv}
				detaliu = motiv if modul else ((motiv.splitlines() or [""])[0][:120])
				texte.append(_t("%s tot nu pornește: %s") % (nume, detaliu))
		_jurnal("%s instalat; gata: %s; pornite acum: %d" % (el["pachet"], ", ".join(gata) or "-", len(pornite or [])))
		_mesaj(" ".join(texte))
	except Exception as e:
		_jurnal("dupaLucrare: %r" % (e,))
	finally:
		if _coada:
			_programeaza(PAS_URMATOR_MS)


def _bibliotecaInCoada(eroare):
	"""eroarea unui plugin din lista e o biblioteca lipsa al carei pachet asteapta deja in coada"""
	b = _bibliotecaPluginDinEroare((eroare or {}).get("mesaj"), (eroare or {}).get("path"))
	p = pachetBiblioteca(b) if b else None
	return p is not None and any(x["pachet"] == p for x in _coada)


def _reseteaza():
	"""numai pentru probe: starea modulului ca la pornire"""
	global _serviciiInCurs, _serviciiPornite, _serviciiOprite, _modulePregatite
	_serviciiInCurs = _serviciiPornite = _serviciiOprite = False
	_modulePregatite = False
	_harta[0] = None
	_bibliotecileHartii[0] = None
	_feed.update(semn=None, module={}, biblioteci={})
	_lipsa[0] = None
	del _coada[:]
	_rezultat.clear()
	_pePlugin.clear()
	_scanate.clear()
	_stare.update(sesiune=None, pornit=False, ceas=None, lucrare=None, liste=False, esecuri_liste=0)
