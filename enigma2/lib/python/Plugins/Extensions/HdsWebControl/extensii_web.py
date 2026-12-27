# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# extensii_web.py: "Plugins" in web interface (HdsWebControl), the pair of the screen on TV Menu >
# Extensions (Screens/PluginBrowser.py = Screens/HdsExtensii.py, entryID plugin_selection).
#
# Same tabs (On receiver, Available, Install from stick, Sources, search), same rows with
# same badges and details, same actions (install, update, update all, delete, .ipk file from a receiver
# disk, added or deleted sources, list download, interface restart, starting an extension on TV),
# from the same logic: Components/HdsExtensiiLucru.py (rows, plans, sources, opkg job, one at a time
# for TV and page) and Components/HdsPachete.py (data from opkg files). What changes packages or sources
# is done in two steps (question with same meaning as on TV, then code), only from the connected
# browser. Image updates are in /updates (actualizari_web.py): here only the link.
#
# Routes (common gateway HdsJsonResource; requests that change something require cookie, POST, same
#   origin, and panel CSRF): GET /api/extensions?tab=<id>&search=<text> tabs, tab rows, list, file search,
#   job GET /api/extensions?progress=1 only current job, without re-reading catalog POST
#   /api/extensions-install?package=<name> step=ask -> the question; code=<code> -> opkg install
#   POST /api/extensions-update?package=<name>|all=1 same, opkg upgrade (all: Updates
#   tab) POST /api/extensions-delete?package=<name> same, opkg remove --autoremove
#   POST /api/extensions-delete-copy?path=<folder> double copy of a plugin (without package), from one press
#   (TEH0212A) POST /api/extensions-file?path=<path> same, opkg install <file>; only one file found at search
#   POST /api/extensions-source-add?name=..&address=.. same; then list is
#   downloaded POST /api/extensions-source-delete?name=<name> same; only sources added by user
#   POST /api/extensions-source-find?package=<name> open source of a plugin (0.6.6): size and location, on a
#                                                       thread; status comes in GET /api/extensions
#   ("source") POST /api/extensions-source-download?package=<name> in two steps (question with size and
#                                                       location), then download to stick or disk
#   (Components/HdsSursaPachet.py) POST /api/extensions-source-stop stops source download (partial file
#   is deleted) GET /api/extensions-source-file last downloaded archive, given to browser
#   POST /api/extensions-restart same; interface restart (TryQuitMainloop 3) POST
#   /api/extensions-stop same; stops opkg only after one minute without response POST
#   /api/extensions-download-list opkg update POST
#   /api/extensions-search-files?network=0|1 searches for .ipk files on stick, disk, memory (or on
#   network); pas=mai goes on with a search that did not get to the end
#   POST /api/extensions-upload?name=<name>.ipk file from browser in /tmp, at most 16 MiB,
#   raw bytes POST /api/extensions-open?plugin=<n>&name=<name> installed extension opens on
#   TV (like OK) POST /api/extensions-order?step=up|down|start|hide&id=<Extensions/Folder> moves or hides
#   a plugin in Installed POST /api/extensions-order?step=show shows hidden plugins again (like MENU on
#   TV, 0.7.5) POST /api/extensions-aspect?aspect=list|tiles|menu|toggle Extensions (Installed tab) as list
#                                                       or as tiles, like key 0 on TV (DAL0912A;
#   Components/HdsExtensiiDale.py) GET /extensions page
#
# THREAD: everything runs on the enigma2 thread and is short; the only long task, reading the catalog (opkg files,
# which can be several MB with external sources), is done on a separate thread (meniu_comun_web.peFir), and the catalog
# is cached in Components/HdsExtensiiLucru.py until the next change. opkg runs as it does on the TV (Components/Ipkg.py,
# eConsoleAppContainer, argument list). The file imports nothing from enigma2 on load: PC tests provide a dummy
# environment.

import os
try:
	from Components import HdsMeniuOrdine as O
except ImportError:
	import HdsMeniuOrdine as O
try:
	from Components import HdsExtensiiDale as DL
except ImportError:
	import HdsExtensiiDale as DL

# Web servers of installed extensions (interfeteWeb): plugin folders where the root module of a Site resides.
DOSARE_PLUGINURI = ("Extensions", "SystemPlugins")
# folder of this interface: its servers are not those of an extension.
DOSAR_PROPRIU = os.path.basename(os.path.dirname(os.path.abspath(__file__)))

ARGUMENTE = ("fila", "cauta", "pachet", "tot", "cale", "retea", "nume", "adresa", "plugin", "pas", "cod", "feed", "fel",
	"icoana", "rezerva", "id", "aspect", "progres")
LUNGIMI = {"cale": 1024, "adresa": 300, "cauta": 120, "nume": 120, "feed": 80, "icoana": 1024, "id": 160}
_INCARCARE = [False]      # catalog reading on thread: only one at a time.
_FISIERE = {"local": None, "retea": None}   # last finished searches, like the screen: list remains until another comes.
_SEMN_FISIERE = [None]
_URCARE = [False]
MAX_IPK = 16 * 1024 * 1024


def _t(text):
	from .meniu_comun_web import _t as t
	return t(text)


def _comun():
	from . import meniu_comun_web
	return meniu_comun_web


class Mediu(object):
	"""What the page uses on the receiver: component, plugins, session. PC tests provide a fake one."""

	def __init__(self, L=None, plugins=None, pluginuri=None, sesiune=None, ocupat=None, modSigur=None,
			reporneste=None, peFir=None):
		self._L, self._plugins, self._pluginuri = L, plugins, pluginuri
		self._sesiune, self._ocupat, self._modSigur = sesiune, ocupat, modSigur
		self._reporneste, self._peFir = reporneste, peFir

	@property
	def L(self):
		if self._L is None:
			from Components import HdsExtensiiLucru
			self._L = HdsExtensiiLucru
		return self._L

	@property
	def P(self):
		return self.L.P

	@property
	def S(self):
		return self.L.S

	@property
	def plugins(self):
		if self._plugins is None:
			from Components.PluginComponent import plugins
			self._plugins = plugins
		return self._plugins

	def pluginuri(self):
		"""extensions that open: same inventory as the screen and blue key list."""
		if self._pluginuri is not None:
			return list(self._pluginuri())
		return self.L.pluginuriDeDeschis(self.plugins)

	def program(self):
		return self.L.opkgProgram()

	def sesiune(self):
		return self._sesiune() if self._sesiune is not None else _comun().sesiune()

	def ocupat(self, s):
		return self._ocupat(s) if self._ocupat is not None else _comun().ocupat(s)

	def textModSigur(self):
		if self._modSigur is not None:
			return self._modSigur()
		try:
			from Components import HdsModSigur
			return HdsModSigur.textPentruExtensii()
		except Exception:
			return ""

	def reporneste(self, s):
		if self._reporneste is not None:
			return self._reporneste(s)
		from .tema_tv_web import reporneste
		return reporneste(s)

	def peFir(self, request, lucru, steag, timeout_s):
		if self._peFir is not None:
			return self._peFir(request, lucru, steag, timeout_s)
		return _comun().peFir(request, lucru, steag, timeout_s)


def argumente(request):
	"""{key: text} only for known keys (without token), with integer value"""
	rez = _comun().argumente(request, ARGUMENTE)
	return rez


# ------------------------------------------------------------------ page status

def _dosarExtensie(radacina):
	"""Plugin folder from which the root resource of a web server comes (Plugins.Extensions.<folder>....), or
	None for anything else (and for this interface's servers)."""
	modul = getattr(type(radacina), "__module__", "") or ""
	parti = modul.split(".")
	if len(parti) < 3 or parti[0] != "Plugins" or parti[1] not in DOSARE_PLUGINURI or not parti[2]:
		return None
	if parti[2] == DOSAR_PROPRIU:
		return None
	return parti[2]


def _gazdaLocala(gazda):
	gazda = (gazda or "").strip().lower()
	return gazda.startswith("127.") or gazda in ("::1", "localhost") or gazda.startswith("::ffff:127.")


def interfeteWeb(selectabile=None, Port=None, Site=None, PortTls=None):
	"""[(extension name, port)] for HTTP web servers of installed extensions currently listening in enigma2, for
	rows in the panel (plugin.py, Now card on receiver). Without any name written here: an extension that starts
	its web interface in enigma2 (reactor.listenTCP with a twisted.web.server.Site) is seen in reactor (e2reactor:
	`selectables`), and the name is its plugin folder, at runtime. Left out: servers of this interface
	(their wrapped factory, WrappingFactory, is not a Site; and their root module), HTTPS (TLS port), those
	listening only on 127.0.0.1 / ::1 and any object that is not an open Port. Same folder and port on IPv4 and
	IPv6 = one row. PC tests provide their objects and classes. Do not throw: on any error, empty list."""
	try:
		if Port is None or Site is None:
			from twisted.internet import tcp
			from twisted.web import server
			Port, Site = Port or tcp.Port, Site or server.Site
			if PortTls is None:
				try:
					from twisted.internet import ssl
					PortTls = getattr(ssl, "Port", None)
				except Exception:
					PortTls = None
		if selectabile is None:
			import e2reactor
			selectabile = list(e2reactor.selectables.values())
	except Exception:
		return []
	gasite = []
	for obiect in selectabile:
		try:
			if not isinstance(obiect, Port) or (PortTls is not None and isinstance(obiect, PortTls)):
				continue
			if not getattr(obiect, "connected", True):
				continue
			fabrica = getattr(obiect, "factory", None)
			if not isinstance(fabrica, Site):
				continue
			dosar = _dosarExtensie(getattr(fabrica, "resource", None))
			if dosar is None:
				continue
			gazda = obiect.getHost()
			port = int(gazda.port)
			if _gazdaLocala(getattr(gazda, "host", "")) or not 0 < port < 65536:
				continue
		except Exception:
			continue
		if (dosar, port) not in gasite:
			gasite.append((dosar, port))
	return sorted(gasite, key=lambda x: (x[0].lower(), x[1]))


def _cautariFisiere(M):
	"""{'local': CautareIpk or None, 'network': ...}: those in progress or the latest (of the screen or the page)"""
	rez = {}
	for fel, retea in (("local", False), ("retea", True)):
		c = M.P.ultima_cautare(retea)
		if c is not None and c.gata:
			_FISIERE[fel] = c
		rez[fel] = c
	return rez


def _fisiereGasite():
	"""[FisierIpk]: those on USB, disk, and memory, then those from network, like on TV."""
	rez = []
	for fel in ("local", "retea"):
		c = _FISIERE[fel]
		if c is not None:
			rez += list(c.fisiere or [])
	return rez


def _actualizeazaFisiere(M):
	"""First list and mount changes or from /tmp start the same search as on TV."""
	cautari = _cautariFisiere(M)
	semn = M.L.semnLocuriFisiere()
	local = cautari["local"]
	if semn != _SEMN_FISIERE[0] and (local is None or local.gata):
		if getattr(local, "mai", False):
			# like on TV: a list that is not complete keeps what it has
			M.P.mai_cauta_ipk(M.P.TIMP_CAUTARE_IPK)
		else:
			M.P.cautare_ipk()
		_SEMN_FISIERE[0] = semn
		cautari = _cautariFisiere(M)
	return cautari


def _stareCautari(M, cautari):
	P = M.P
	loc, ret = cautari["local"], cautari["retea"]
	gata_loc, gata_ret = _FISIERE["local"], _FISIERE["retea"]

	def lent(c):
		return c is not None and not c.gata and P._ceas() - c.pornit > 10
	return {
		"niciuna": loc is None and gata_loc is None,
		"in_curs": loc is not None and not loc.gata,
		"retea_in_curs": ret is not None and not ret.gata,
		"lent": lent(loc) or lent(ret),
		"gasite": len(gata_loc.fisiere) if gata_loc is not None else None,
		"taiate": bool(gata_loc is not None and gata_loc.taiat),
		# the search did not get to the end: the button that goes on (the row on TV) and why
		"mai": {"titlu": P.text_mai_cauta(), "nota": gata_loc.text_oprita()} if getattr(gata_loc, "mai", False) else None,
		"retea_gasite": len(gata_ret.fisiere) if gata_ret is not None else None,
		"locuri_retea": list(gata_loc.locuri_retea) if gata_loc is not None else [],
	}


def _stareLucrare(L):
	l = L.STARE["lucrare"]
	if l is None:
		return None
	r = l.rezultat or {}
	return {"fel": l.plan.get("fel"), "nume": l.plan.get("nume", ""), "faza": l.faza, "din_web": l.din_web,
		"titlu": l.titluLucru() if l.faza == "lucru" else r.get("titlu", ""), "pas": l.pas,
		"jurnal": [[f, t] for f, t in l.jurnal[-12:]], "rezultat": r or None, "poate_opri": l.poateOpri(),
		"secunde_fara_raspuns": l.secundeFaraRaspuns()}


def _indice(pluginuri, plugin):
	"""extension position in the list (by object: two entries of the same plugin have the same function)."""
	for i, x in enumerate(pluginuri):
		if x is plugin:
			return i
	return -1


def _actiuni(L, catalog, fel, obj, extra, pluginuri):
	"""row buttons, from the same keys as on TV (HdsExtensiiLucru.taste)."""
	rosu, verde = L.taste(catalog, fel, obj, extra, pluginuri)
	rez = []
	if fel == "plugin":
		rez.append({"f": "deschide", "text": _t("Deschide pe televizor"), "plugin": _indice(pluginuri, obj),
			"nume": obj.name or ""})
		if verde == "Actualizează":
			rez.append({"f": "actualizeaza", "text": _t(verde), "pachet": extra.nume, "principal": True})
		if rosu:
			rez.append({"f": "sterge", "text": _t(rosu), "pachet": extra.nume, "rosu": True})
	elif fel == "indisponibil":
		# reason stays on the row and in details; here only what can be done.
		if verde == "Repornește interfața":
			rez.append({"f": "reporneste", "text": _t(verde), "principal": True})
		elif verde == "Actualizează":
			rez.append({"f": "actualizeaza", "text": _t(verde), "pachet": extra.nume, "principal": True})
		if rosu == "Delete the copy":
			# TEH0212A: double copy of a plugin, deleted in one press, like red on TV.
			rez.append({"f": "sterge-copia", "text": _t(rosu), "cale": obj["path"], "rosu": True})
		elif rosu:
			rez.append({"f": "sterge", "text": _t(rosu), "pachet": extra.nume, "rosu": True})
	elif fel == "pachet":
		if verde == "Repornește interfața":
			rez.append({"f": "reporneste", "text": _t(verde), "pachet": obj.nume, "principal": True})
		elif verde == "Actualizează":
			rez.append({"f": "actualizeaza", "text": _t(verde), "pachet": obj.nume, "principal": True})
		elif getattr(obj, "plugin_lipsa", False) and not obj.se_poate_instala:
			rez.append({"f": "ipk-local", "text": _t(verde), "principal": True})
		elif verde == "Instalează":
			if getattr(obj, "plugin_lipsa", False):
				verde = "Reinstalează"
			rez.append({"f": "instaleaza", "text": _t(verde), "pachet": obj.nume, "principal": True})
		elif verde == L.BUTON_INLOCUITOR:
			# package only for Python 2 (0.6.8): install button directly replaces for Python 3.
			rez.append({"f": "instaleaza", "text": _t(verde), "pachet": L.inlocuitorRand(catalog, fel, obj, extra)[0].nume,
				"principal": True})
		elif verde == "Deschide":
			pl = L.pluginPentru(pluginuri, obj)
			if pl is not None:
				rez.append({"f": "deschide", "text": _t("Deschide pe televizor"), "plugin": _indice(pluginuri, pl),
					"nume": pl.name or ""})
			elif (L.deschidereFaraPlugin(catalog, obj, texte=False) or {}).get("fel") == "acces":
				# access module: module page (start, stop, restart), pair of the TV screen.
				rez.append({"f": "pagina", "text": _t("Module de acces"), "href": "/conditional-access", "principal": True})
			else:
				# plugin entry from menu (no row in plugin list), on TV.
				rez.append({"f": "deschide-pachet", "text": _t("Deschide pe televizor"), "pachet": obj.nume})
		if rosu:
			rez.append({"f": "sterge", "text": _t(rosu), "pachet": obj.nume, "rosu": True})
	elif fel == "fisier":
		if verde == L.BUTON_INLOCUITOR:
			rez.append({"f": "instaleaza", "text": _t(verde), "pachet": L.inlocuitorRand(catalog, fel, obj, extra)[0].nume,
				"principal": True})
		elif verde:
			rez.append({"f": "fisier", "text": _t("Instalează fișierul"), "cale": obj.cale, "principal": True})
	elif fel == "sursa":
		rez.append({"f": "descarca", "text": _t("Descarcă lista")})
		if rosu:
			rez.append({"f": "sursa-sterge", "text": _t(rosu), "nume": obj[0], "rosu": True})
	elif fel == "feed":
		rez.append({"f": "descarca", "text": _t("Descarcă lista")})
	elif fel == "adauga":
		rez.append({"f": "adauga", "text": _t("Adaugă un feed"), "principal": True})
	elif fel == "pluginsurse":
		rez.append({"f": "pluginsurse", "text": _t("Deschide"), "principal": True, "nume": obj.titlu})
	p = obj if fel == "pachet" else extra if fel in ("plugin", "indisponibil") else None
	if p is not None and p.nume == "enigma2-plugin-extensions-ipaudiopro":
		p = catalog.pachete.get(p.nume)
		if p is not None and p.instalat:
			rez.append({"f": "instaleaza", "text": _t("Reinstalează IPAudioPro"), "pachet": p.nume})
	# 0.6.6: open source of the plugin, only when the package has its archive next to it in the feed.
	p = L.pachetCuSursa(catalog, fel, obj, extra)
	if p is not None:
		rez.append({"f": "sursa", "text": _t("Descarcă sursa"), "pachet": p.nume})
	return rez


def _cheie(fel, obj, pluginuri):
	if fel == "plugin":
		return "plugin:%d" % _indice(pluginuri, obj)
	if fel == "indisponibil":
		return "indisponibil:" + obj["path"]
	if fel == "pachet":
		return "pachet:" + obj.nume
	if fel == "fisier":
		return "fisier:" + obj.cale_text
	if fel == "sursa":
		return "sursa:" + obj[0]
	if fel == "feed":
		return "feed:" + obj.id
	return fel


def _rand(M, catalog, fel, obj, extra, pluginuri):
	try:
		from Components import HdsVarianteExtensii as V
	except ImportError:  # PC tests with Components in sys.path.
		import HdsVarianteExtensii as V
	L, P = M.L, M.P
	# standard library, but imported on use: web page modules import nothing on load.
	from urllib.parse import urlencode
	if fel == "sectiune":
		return {"fel": fel, "titlu": P._curat(obj, 200), "numar": extra}
	if fel == "dosar":
		# folder from Available (0.7.5): script opens and closes it on the page, without request to receiver.
		numar = _t("un pachet") if obj.numar == 1 else _t("%d pachete") % obj.numar
		sub = L.cuSursa(", ".join(L.surseAlte(catalog)), numar) if obj.cheie == L.DOSAR_ALTE else numar
		return {"fel": fel, "cheie": "dosar:" + obj.cheie, "titlu": L.numeDosar(obj.cheie), "subtitlu": P._curat(sub, 300),
			"numar": obj.numar, "alte": obj.cheie == L.DOSAR_ALTE,
			"descriere": P._curat(L.descriereDosar(catalog, obj), 1500)}
	_ic, titlu, sub, insigna, culoare, mic = V.descriereRand(L, catalog, fel, obj, extra)
	d = V.detalii(L, catalog, fel, obj, extra)
	return {"fel": fel, "cheie": _cheie(fel, obj, pluginuri), "titlu": P._curat(titlu, 200),
		"subtitlu": P._curat(sub, 300), "insigna": insigna or "", "culoare": culoare or "", "mic": mic or "",
		"icoana": "/api/extensions?" + urlencode({"icoana": _cheie(fel, obj, pluginuri),
			"nume": P._curat(titlu, 120)}) if fel in ("plugin", "indisponibil", "actualizeaza") or
			(fel == "pachet" and obj.instalat) else "",
		"detalii": {"insigna": d["insigna"], "culoare": d["culoare"],
			"randuri": [[a, P._curat(b, 400)] for a, b in zip(d["etichete"], d["valori"])],
			"descriere": P._curat(d["descriere"], 1500)},
		"actiuni": _actiuni(L, catalog, fel, obj, extra, pluginuri)}


def _citesteIcoana(cale):
	try:
		with open(cale, "rb") as f:
			date = f.read(512 * 1024 + 1)
		if len(date) <= 512 * 1024:
			if date.startswith(b"\x89PNG\r\n\x1a\n"):
				return b"image/png", date
			if date.startswith(b"\xff\xd8\xff"):
				return b"image/jpeg", date
	except (OSError, ValueError, TypeError):
		pass
	return None


def _pixmapWeb(plugin):
	"""A descriptor can provide only pixmap, without an icon file."""
	try:
		ptr = getattr(plugin, "icon", None)
		m = ptr.size()
		if not (0 < m.width() <= 2048 and 0 < m.height() <= 2048):
			return None
		from enigma import savePNG
		from tempfile import TemporaryDirectory
		with TemporaryDirectory(prefix="hds-extensii-icoana-") as dosar:
			cale = os.path.join(dosar, "icon.png")
			if savePNG(cale, ptr) == 0:
				return _citesteIcoana(cale)
	except Exception:
		pass
	return None


def imaginePlugin(fel, obj, rezerva=False):
	"""Return the same icon for an installed extension and its launcher shortcut."""
	from Screens.HdsExtensii import caiIcoanaPlugin
	try:
		from Components.HdsAplicatii import icoaneAplicatie
	except ImportError:
		from HdsAplicatii import icoaneAplicatie
	proprie, generica = icoaneAplicatie(fel, obj)
	if not rezerva:
		if proprie:
			imagine = _citesteIcoana(proprie)
			if imagine is not None:
				return imagine
		if fel == "plugin":
			imagine = _pixmapWeb(obj)
			if imagine is not None:
				return imagine
		for cale in caiIcoanaPlugin(fel, obj):
			imagine = _citesteIcoana(cale)
			if imagine is not None:
				return imagine
	return _citesteIcoana(generica) if generica else None


def icoanaWeb(arg, M):
	"""Bytes of an icon of a known installed row, without path received from browser."""
	try:
		from Components import HdsVarianteExtensii as V
	except ImportError:  # PC tests with Components in sys.path.
		import HdsVarianteExtensii as V
	catalog = M.L.catalogLaZi()
	if catalog is None:
		return None
	pluginuri = M.pluginuri()
	randuri = M.L.randuriInstalate(catalog, pluginuri, M.plugins) + M.L.randuri(catalog, 'limbi', [], M.plugins)
	for fel, obj, extra in randuri:
		if fel not in ("plugin", "indisponibil", "pachet", "actualizeaza") or _cheie(fel, obj, pluginuri) != arg.get("icoana"):
			continue
		cheie, titlu = V.descriereRand(M.L, catalog, fel, obj, extra)[:2]
		if M.P._curat(titlu, 120) != arg.get("nume"):
			return None
		imagine = imaginePlugin(fel, obj, arg.get("rezerva") == "1")
		if imagine is not None:
			return imagine
		from Screens.HdsExtensii import caiIcoanaCategorie
		for cale in caiIcoanaCategorie(cheie, 160):
			imagine = _citesteIcoana(cale)
			if imagine is not None:
				return imagine
		return None
	return None


def datePrincipale(M):
	"""what is read only on the enigma2 thread: plugins, safe mode, opkg, requested restart, warnings."""
	plugins = M.plugins
	return {"pluginuri": M.pluginuri(), "mod_sigur": M.textModSigur(), "opkg": bool(M.program()),
		"sortare_az": O.sortareExtensii(M.L),
		"restart": bool(getattr(plugins, "restartRequired", False)),
		"avertismente": [[str(n), M.P._curat(str(e), 160)] for n, e in M.L.I.avertismentePluginuri(plugins)[:6]]}


def stare(arg, M, catalog, date=None):
	"""Body of GET /api/extensions."""
	L, P = M.L, M.P
	date = date or datePrincipale(M)
	pluginuri = date["pluginuri"]
	cauta = P._curat(arg.get("cauta", ""), 40).replace("\n", " ").strip()
	cautari = _actualizeazaFisiere(M)
	fisiere = _fisiereGasite()
	gasite = _FISIERE["local"] is not None or _FISIERE["retea"] is not None
	file = []
	if cauta:
		file.append(("cautare", _t("Căutare: %s") % cauta, len(L.randuriCautare(catalog, pluginuri, cauta, M.plugins))))
	file += L.file(catalog, L.nrInstalate(catalog, pluginuri, M.plugins), len(fisiere) if gasite else None)
	fila = arg.get("fila") or ("cautare" if cauta else "instalate")
	# Feed sources opens with its button, like on TV.
	if fila == "surse":
		file.append(L.filaSurse(catalog))
	ids = [f[0] for f in file]
	if fila not in ids:
		fila = "cautare" if cauta else "instalate"
	filtru = _filtruCerut(arg)
	filtruWeb = None
	toateRandurile = []
	if fila == "fisiere":
		randuri = [("fisier", f, None) for f in fisiere]
	else:
		toateRandurile = L.randuri(catalog, fila, pluginuri, M.plugins, cauta)
		toateRandurile = O.aplicaSortareExtensii(L, toateRandurile, fila, date['sortare_az'])
		randuri = L.filtreaza(catalog, toateRandurile, filtru, fila)
		filtruWeb = _filtruWeb(L, catalog, toateRandurile, randuri, filtru, fila)
	conf = catalog.configurare
	if not conf.surse:
		lista = _t("Niciun feed")
	elif not catalog.surse_cu_lista:
		lista = _t("Lista nu a fost descărcată")
	else:
		lista = _t("Lista din %s") % P.text_varsta(catalog.varsta_liste)
	ultima = L.STARE.get("descarcare") or {}
	lucrare = _stareLucrare(L)
	toate = catalog.actualizari()
	cf = _stareCautari(M, cautari)
	# and how long it waits for download from the external feed backup server (HdsExtensiiLucru.treciPeRezerva, 2 s): otherwise
	# the page would show the error of the first download as result.
	rezerva = L.rezervaAsteapta()
	descarcare = L.descarcareInCurs() or rezerva
	rezerva = rezerva or bool(descarcare and L.STARE.get("rezerva_acum"))
	sursa = _stareSursa(M)
	return {
		"result": True,
		"file": [{"id": i, "eticheta": e, "numar": n} for i, e, n in file],
		"fila": fila,
		"cauta": cauta,
		# DAL0912A: Installed tab as list or tiles (same setting as on TV) and the button that toggles.
		"aspect": stareAspect(fila, cauta),
		"sortare_az": {"da": date['sortare_az'], "text": _t("Sortare automată A-Z"),
			"nu": _t("Nu"), "da_text": _t("Da")} if fila == "instalate" and not cauta else None,
		"randuri": _randuriWeb(M, catalog, fila, cauta, randuri, toateRandurile if fila != "fisiere" else [], pluginuri, date['sortare_az']),
		# hidden plugins from Installed (0.7.5): button that shows them again.
		"text_arata": L.textArataToate(L.nrAscunse(pluginuri, M.plugins)) if fila == "instalate" and not cauta and
			L.nrAscunse(pluginuri, M.plugins) else "",
		# all updates, even when the filter shows only a part (button says "all", like MENU on TV).
		"tot": [o.nume for o in catalog.actualizari()] if fila in ("instalate", "actualizari") else [],
		"filtru": filtruWeb,
		"gol": (L.textGolDisponibile(catalog) if fila == "disponibile" else "") or _textGol(fila, cauta, conf.surse, cf, L),
		"lista": lista,
		"surse": len(conf.surse),
		# COR2412A: and what a power cut stopped (the same line of the page)
		"mod_sigur": " ".join(x for x in (date["mod_sigur"], P.text_intrerupta(catalog)) if x) if fila == "instalate" else "",
		"opkg": date["opkg"],
		"repornire_ceruta": date["restart"] or bool(lucrare and (lucrare["rezultat"] or {}).get("repornire")),
		"avertismente": date["avertismente"],
		"descarcare": {"in_curs": descarcare, "rezerva": rezerva, "cod": ultima.get("cod"), "motiv": ultima.get("motiv", ""),
			"cand": P.text_varsta(ultima.get("cand")) if ultima.get("cand") else "",
			# what the last downloaded list contains (0.6.6), same text as on TV.
			"rezumat": L.textDescarcare(catalog, ultima, ultima.get("inainte")) if ultima.get("cand") and not descarcare
			else "", "id": int(ultima.get("cand") or 0),
			# OPK1: dead foreign sources skipped and the wait for another opkg (live while it runs, then the result)
			"note": list(L.STARE.get("note_descarcare") or []) if descarcare else list(ultima.get("note") or [])},
		# Update all (0.6.6): from any tab, when there are at least two.
		"toate": len(toate), "text_toate": _t("Actualizează toate (%d)") % len(toate) if len(toate) >= 2 else "",
		"cautare_fisiere": cf,
		"max_ipk": MAX_IPK,
		"ipk_dosare": bool(_dosare() and _dosare().enabled()),
		"lucrare": lucrare,
		"sursa": sursa,
		"lucreaza": descarcare or cf["in_curs"] or cf["retea_in_curs"] or bool(lucrare and lucrare["faza"] == "lucru") or
			bool(sursa and sursa["faza"] in ("marime", "lucru")),
	}


def _randuriWeb(M, catalog, fila, cauta, randuri, toate, pluginuri, az=None):
	"""Page rows; in Installed, plugin rows also have move and hide buttons (0.7.5), same as MENU on
	TV, compared to all tab rows (not just those left by the filter)."""
	L = M.L
	az = O.sortareExtensii(L) if az is None else az
	rez = []
	for fel, o, x in randuri:
		r = _rand(M, catalog, fel, o, x, pluginuri)
		if fila == "instalate" and not cauta and fel == "plugin":
			id_ = L.idPlugin(getattr(o, "path", ""))
			r["selectie"] = O.identitateExtensie(L, (fel, o, x), pluginuri)
			r["actiuni"] = r["actiuni"] + [{"f": "ordine", "pas": pas, "id": id_, "text": _t(L.TEXTE_ORDINE[pas])}
				for pas in L.pasiPosibili(toate, id_) if not az or pas == "ascunde"]
		rez.append(r)
	return rez


def _filtruCerut(arg):
	"""filter from page address (feed=, type=): only letters, digits, and . _ : -."""
	rez = {}
	for cheie in ("feed", "fel"):
		v = (arg.get(cheie) or "").strip()
		rez[cheie] = v if v and all(c.isalnum() or c in "._:-" for c in v) else ""
	return rez


def _filtruWeb(L, catalog, toate, aratate, filtru, fila):
	"""list filter for the page (same choices as the filter row on TV), or None when the tab has no packages and
	the filter is not active; texts come translated."""
	if not L.areFiltru(fila):
		return None
	total = sum(1 for r in toate if r[0] in L.RANDURI_CU_PACHET)
	if not total and not L.filtruActiv(filtru, fila):
		return None
	feeduri, feluri = L.alegeriFiltru(catalog, toate, fila)
	if filtru.get("feed") and filtru["feed"] not in [k for k, _t_ in feeduri]:
		feeduri.append((filtru["feed"], "%s (0)" % L.numeFeedFiltru(filtru["feed"])))
	fel = filtru.get("fel", "") if fila in L.FILE_AMESTECATE else ""
	if fel and fel not in [k for k, _t_ in feluri]:
		feluri.append((fel, "%s (0)" % L.numeFelFiltru(fel)))
	n = sum(1 for r in aratate if r[0] in L.RANDURI_CU_PACHET)
	return {"feed": filtru.get("feed", ""), "fel": fel, "activ": L.filtruActiv(filtru, fila),
		"feeduri": [[k, t] for k, t in feeduri], "feluri": [[k, t] for k, t in feluri],
		"titlu": _t("Filtrul listei"), "eticheta_feed": _t("Feedul"), "eticheta_fel": _t("Felul"),
		"text_tot": _t("Arată tot"), "aratate": _t("%d din %d") % (n, total)}


def _stareSursa(M):
	"""plugin source download (same as on TV), with texts already translated, or None."""
	S = M.S
	d = S.curenta()
	if d is None:
		return None
	x = d.stare()
	x.update({"antet": _t("Sursa pluginului %s") % d.titlu, "text_fisier": _t("Ia fișierul pe calculator"),
		"text_opreste": _t("Oprește descărcarea"), "fisier_web": S.fisier_descarcat() is not None,
		"asteapta": _t("Se află mărimea sursei și locul unde se salvează...") if d.faza == "marime" else ""})
	return x


def _textGol(fila, cauta, surse, cf, L):
	if fila == "limbi":
		return _t("Nu sunt pachete de limbă în lista receptorului.")
	if fila == "instalate":
		return (_t("Nu ai extensii instalate. Funcțiile imaginii sunt în meniu; extensii noi adaugi din celelalte "
			"file."))
	if fila == "cautare":
		return _t("Nimic nu se potrivește cu %s.") % cauta
	if fila == "fisiere":
		if cf["in_curs"] or cf["niciuna"]:
			return _t("Se caută fișiere .ipk pe stick, pe disc și în /tmp.") + (" " + _t("Un stick sau un disc răspunde greu.")
				if cf["lent"] else "")
		if cf.get("mai"):
			return cf["mai"]["nota"]
		return _t(L.TEXT_FARA_FISIERE)
	if not surse:
		return _t("No extension source is configured. Add one from Extension sources.")
	return _t("Nimic aici.")


def _catalog(M):
	"""catalog remembered or, if something changed, read now (like the screen, at each opening)."""
	c = M.L.catalogLaZi()
	return c if c is not None else M.L.incarcaCatalog()


# ------------------------------------------------------------------ actiunile

def _refuz(text):
	return {"result": False, "message": text}


def _doiPasi(request, arg, actiune, tinta, intrebare, buton, detalii, fa):
	"""step=ask: prompt and code; code=<code>: do(); step=cancel: nothing. Only from the connected browser."""
	C = _comun()
	pas = arg.get("pas", "")
	if pas == "renunta":
		C.uita(actiune, tinta)
		return {"result": True, "message": _t("Nu s-a făcut nimic.")}
	if pas == "intreaba":
		return C.raspunsIntrebare(actiune, tinta, intrebare, buton, detalii)
	cod = arg.get("cod", "")
	if not cod:
		return _refuz(_t("Acțiunea cere întâi confirmarea din pagină."))
	if not C.verifica(actiune, tinta, cod):
		return C.codGresit()
	return fa()


def _notaWeb(L, catalog):
	"""note about package sources, like on TV (without quotes)."""
	def nota(pachete):
		externe = ["%s (%s)" % (n, a) if a else n for n, a in L.surseExterne(catalog, pachete)]
		if not externe:
			text = L.notaFeedExtern(catalog, pachete)
			if text:
				return text
			return _t("Verificat de HD Satelit.") if L.culoareNota(catalog, pachete) == "bun" else ""
		if len(externe) == 1:
			return _t("Nu este verificată de HD Satelit. Vine din feedul %s.") % externe[0]
		return _t("Nu sunt verificate de HD Satelit. Vin din feedurile %s.") % ", ".join(externe)
	return nota


def _detaliiPlan(plan):
	rez = ["%s: %s" % (a, b) if a else b for a, b in plan.get("randuri", ()) if b]
	if plan.get("avertisment_python"):
		rez.insert(0, plan["avertisment_python"])
	if plan.get("nota"):
		rez.append(plan["nota"])
	return rez


def _pornestePlan(request, arg, M, catalog, actiune, tinta, plan):
	"""plan prompt (same as on TV, in HdsExtensiiActiune), then opkg work."""
	L = M.L

	def fa():
		motiv = L.motivOcupat(None, M.program)
		if motiv is not None:
			return _refuz(motiv[0])
		plan["titluri"] = L.titluri(catalog)
		L.pornesteLucrarea(plan, plugins=M.plugins, din_web=True)
		return {"result": True, "message": _t("A pornit. Progresul se vede în pagină."), "lucrare": _stareLucrare(L)}
	return _doiPasi(request, arg, actiune, tinta, plan["titlu"], _t(plan["buton"]), _detaliiPlan(plan), fa)


def _inceput(request, M):
	"""common refusals for opkg actions: key in address, other work or download, image without opkg."""
	refuz = _comun().numaiBrowser(request)
	if refuz:
		return _refuz(refuz)
	motiv = M.L.motivOcupat(None, M.program)
	if motiv is not None:
		return _refuz(motiv[0])
	return None


def instaleaza(arg, request, M):
	try:
		from Components import HdsVarianteExtensii as V
	except ImportError:  # PC tests with Components in sys.path.
		import HdsVarianteExtensii as V
	nume = arg.get("pachet", "")
	if arg.get("pas") == "renunta":
		if nume == "enigma2-plugin-extensions-ipaudiopro":
			_comun().uita("extensii-reinstaleaza", nume)
		return _doiPasi(request, arg, "extensii-instaleaza", nume, "", "", None, None)
	r = _inceput(request, M)
	if r:
		return r
	catalog = _catalog(M)
	p = catalog.pachete.get(nume)
	reinstalare = p is not None and p.nume == "enigma2-plugin-extensions-ipaudiopro" and p.instalat
	if p is None or (p.instalat and not reinstalare) or (not p.instalat and not (p.se_poate_instala or p.python2)):
		return _refuz(_t("Extensia nu se mai poate instala. Reîncarcă pagina."))
	plan, eroare = V.planInstalare(M.L, catalog, p, nota=_notaWeb(M.L, catalog))
	if plan is None:
		return _refuzPlan(eroare)
	if plan.get("fel") == "python2":
		return _refuzPython2(M.L, plan)
	return _pornestePlan(request, arg, M, catalog, "extensii-reinstaleaza" if reinstalare else "extensii-instaleaza", nume, plan)


def _refuzPlan(eroare):
	"""plan refusal; 0.7.6 (EXG, TODO 15.11 07:35): when the extension requires a newer image version, the message
	and button to Software Update (like the window on TV), nothing installed in pieces."""
	rez = _refuz(eroare[0])
	im = getattr(eroare, "imagine", None)
	if im:
		rez["imagine"] = {"legatura": im["legatura"], "text": _t(im["buton"])}
	return rez


def _refuzPython2(L, plan):
	"""Python 2 only package or file (0.6.8): nothing installed; message, reason, and replacement, with its
	button on the page (like the TV window)."""
	parti = [plan.get("subtitlu", "")]
	parti += ["%s: %s" % (a, b) for a, b in plan.get("randuri", ()) if a == _t("Motivul")]
	if plan.get("nota"):
		parti.append(plan["nota"])
	rez = _refuz(" ".join(x for x in parti if x))
	if plan.get("inlocuitor"):
		rez["python2"] = {"inlocuitor": plan["inlocuitor"], "text": _t(L.BUTON_INLOCUITOR)}
	return rez


def actualizeaza(arg, request, M):
	try:
		from Components import HdsVarianteExtensii as V
	except ImportError:  # PC tests with Components in sys.path.
		import HdsVarianteExtensii as V
	tot = arg.get("tot") == "1"
	if arg.get("pas") == "renunta":
		return _doiPasi(request, arg, "extensii-actualizeaza", "*" if tot else arg.get("pachet", ""), "", "", None, None)
	r = _inceput(request, M)
	if r:
		return r
	catalog = _catalog(M)
	if tot:
		pachete = catalog.actualizari()
		tinta = "*"
	else:
		p = catalog.pachete.get(arg.get("pachet", ""))
		pachete = [p] if p is not None else []
		tinta = arg.get("pachet", "")
	plan, eroare = V.planActualizare(M.L, catalog, pachete, nota=_notaWeb(M.L, catalog))
	if plan is None:
		return _refuzPlan(eroare) if eroare else _refuz(_t("Nu e nimic de actualizat. Reîncarcă pagina."))
	if tot:
		# Code is linked to the viewed list: a new update appearing between the prompt and confirmation requires another prompt.
		tinta = "*" + ",".join(sorted(plan["pachete"]))
	return _pornestePlan(request, arg, M, catalog, "extensii-actualizeaza", tinta, plan)


def sterge(arg, request, M):
	nume = arg.get("pachet", "")
	if arg.get("pas") == "renunta":
		return _doiPasi(request, arg, "extensii-sterge", nume, "", "", None, None)
	r = _inceput(request, M)
	if r:
		return r
	catalog = _catalog(M)
	p = catalog.pachete.get(nume)
	if p is None or not p.se_poate_sterge:
		return _refuz(_t("Extensia nu mai este instalată. Reîncarcă pagina."))
	plan, eroare = M.L.planStergere(catalog, p)
	if plan is None:
		return _refuz(eroare[0])
	return _pornestePlan(request, arg, M, catalog, "extensii-sterge", nume, plan)


def stergeCopia(arg, request, M):
	"""POST /api/extensions-delete-copy?path=<plugin_folder>: a duplicate plugin copy, placed by a panel over a plugin
	belonging to a package (TEH0212A, Components/HdsPluginDublu), deleted with one press, like red on the TV. Only a
	folder that is truly a duplicate copy is deleted (verified again there)."""
	from Components import HdsPluginDublu
	ok, text = HdsPluginDublu.sterge(arg.get("cale", ""), M.plugins)
	return {"result": ok, "message": text}


def _dosare():
	try:
		from Components import HdsIpkDosare
		return HdsIpkDosare
	except ImportError:
		return None


def fisier(arg, request, M):
	try:
		from Components import HdsVarianteExtensii as V
	except ImportError:  # PC tests with Components in sys.path.
		import HdsVarianteExtensii as V
	cale = arg.get("cale", "")
	if arg.get("pas") == "renunta":
		return _doiPasi(request, arg, "extensii-fisier", cale, "", "", None, None)
	r = _inceput(request, M)
	if r:
		return r
	_cautariFisiere(M)
	f = None
	for x in _fisiereGasite():
		if x.utf8 and x.cale == cale:
			f = x
			break
	if f is None:
		d = _dosare()
		if d and d.enabled():
			f = d.browser.file(cale)
	if f is None:
		return _refuz(_t("Fișierul nu mai este în lista găsită. Caută din nou."))
	catalog = _catalog(M)
	generatie = M.P._generatie_strofe
	from twisted.internet.threads import deferToThread
	from copy import copy
	fisier_lucru = copy(f)
	inchisa = [False]
	if hasattr(request, 'notifyFinish'):
		def inchide(esec):
			inchisa[0] = True
		request.notifyFinish().addErrback(inchide)

	def gata(rezultat):
		if inchisa[0] or getattr(request, 'finished', False):
			return {'result': False}
		r = _inceput(request, M)
		if r:
			return r
		if generatie != M.P._generatie_strofe or catalog is not _catalog(M):
			return _refuz(_t("Lista extensiilor s-a schimbat. Reîncarcă pagina."))
		plan, eroare = rezultat
		if plan is None:
			return _refuzPlan(eroare)
		if plan.get("fel") == "python2":
			return _refuzPython2(M.L, plan)
		return _pornestePlan(request, arg, M, catalog, "extensii-fisier", cale, plan)

	def eroare(esec):
		print("[HdsWebControl] verificarea fisierului: %s" % type(getattr(esec, 'value', esec)).__name__)
		return _refuz(_t("Fișierul nu a putut fi verificat."))

	return deferToThread(V.planFisier, M.L, fisier_lucru, catalog=catalog).addCallback(gata).addErrback(eroare)


def _numeIpk(nume):
	return bool(nume and not nume.startswith(".") and nume.lower().endswith(".ipk") and
		all(ord(c) >= 32 and c != "\x7f" and c not in "/\\" for c in nume))


def _scrieIpk(nume, continut, marime, dosar="/tmp"):
	"""A new folder for each file; the file appears in the search only after complete writing."""
	import tempfile
	from shutil import disk_usage
	if not _numeIpk(nume):
		return _refuz(_t("Alege un fișier cu extensia .ipk, fără cale în nume.")), 400
	if not 0 < marime <= MAX_IPK:
		return _refuz(_t("Fișierul .ipk trebuie să aibă între 1 octet și 16 MiB.")), 413
	nou = partial = ""
	try:
		if disk_usage(dosar).free < marime + 1024 * 1024:
			return _refuz(_t("Nu este suficient spațiu liber în /tmp pentru fișier.")), 507
		nou = tempfile.mkdtemp(prefix="hds-extensii-", dir=dosar)
		partial = os.path.join(nou, nume + ".part")
		cale = os.path.join(nou, nume)
		continut.seek(0)
		with open(partial, "xb") as f:
			ramas = marime
			while ramas:
				bucata = continut.read(min(ramas, 64 * 1024))
				if not bucata:
					raise IOError(_t("Fișierul nu a fost primit complet."))
				f.write(bucata)
				ramas -= len(bucata)
		os.rename(partial, cale)
		_SEMN_FISIERE[0] = None
		return {"result": True, "message": _t("Fișierul a fost încărcat în /tmp. Alege Instalează fișierul din listă."),
			"cale": cale}
	except Exception as eroare:
		if partial:
			try:
				os.unlink(partial)
			except OSError:
				pass
		if nou:
			try:
				os.rmdir(nou)
			except OSError:
				pass
		return _refuz(_t("Fișierul nu s-a putut încărca: %s") % eroare), 500


def sursaAdauga(arg, request, M):
	P = M.P
	nume = P.curata_nume_sursa(arg.get("nume", ""))
	adresa = arg.get("adresa", "").strip()
	tinta = nume + " " + adresa
	if arg.get("pas") == "renunta":
		return _doiPasi(request, arg, "extensii-sursa-adauga", tinta, "", "", None, None)
	refuz = _comun().numaiBrowser(request)
	if refuz:
		return _refuz(refuz)
	if not nume:
		return _refuz(_t("Numele feedului nu poate fi gol."))
	catalog = _catalog(M)
	motiv = P.verifica_sursa(nume, adresa, catalog.configurare.nume_surse(), noua=True)
	if motiv:
		return _refuz(motiv)

	def fa():
		eroare = M.L.adaugaSursa(catalog, nume, adresa)
		if eroare:
			return _refuz(eroare)
		rez = {"result": True, "message": _t("Feedul a fost adăugat.")}
		# Like on the TV: the new source list is downloaded immediately.
		if not M.L.descarcareInCurs() and not M.L.lucrareInCurs() and M.program():
			M.L.pornesteDescarcarea()
			rez["message"] = _t("Feedul a fost adăugat. Se descarcă lista lui.")
		return rez
	return _doiPasi(request, arg, "extensii-sursa-adauga", tinta, _t("Adaugi feedul %s?") % nume, _t("Adaugă"),
		[adresa, _t("Extensiile din acest feed nu sunt verificate de HD Satelit.")], fa)


def sursaSterge(arg, request, M):
	nume = arg.get("nume", "")
	if arg.get("pas") == "renunta":
		return _doiPasi(request, arg, "extensii-sursa-sterge", nume, "", "", None, None)
	refuz = _comun().numaiBrowser(request)
	if refuz:
		return _refuz(refuz)
	catalog = _catalog(M)
	if nume not in catalog.configurare.nume_surse() or not catalog.configurare.e_a_utilizatorului(nume):
		return _refuz(_t("Numai feedurile adăugate de tine se pot șterge."))

	def fa():
		eroare = M.L.stergeSursa(catalog, nume)
		if eroare:
			return _refuz(eroare)
		return {"result": True, "message": _t("Feedul a fost șters.")}
	return _doiPasi(request, arg, "extensii-sursa-sterge", nume, _t("Ștergi feedul %s?") % nume, _t("Șterge feedul"),
		[_t("Extensiile instalate din ea rămân pe receptor.")], fa)


def _lucrareRepornire(L):
	l = L.STARE["lucrare"]
	return l is not None and l.faza == "gata" and bool((l.rezultat or {}).get("repornire"))


def reporneste(arg, request, M):
	if arg.get("pas") == "renunta":
		return _doiPasi(request, arg, "extensii-reporneste", "", "", "", None, None)
	refuz = _comun().numaiBrowser(request)
	if refuz:
		return _refuz(refuz)
	if M.L.lucrareInCurs():
		return _refuz(_t("Așteaptă să se termine instalarea."))
	if not (getattr(M.plugins, "restartRequired", False) or _lucrareRepornire(M.L)):
		catalog = M.L.catalogLaZi() if arg.get("pachet") else None
		if catalog is None or not M.L.pluginNeincarcat(catalog.pachete.get(arg["pachet"]), M.plugins):
			return _refuz(_t("Nu e nevoie de repornirea interfeței acum."))

	def fa():
		s = M.sesiune()
		if s is None:
			return _refuz(_t("Interfața nu este pornită încă."))
		return M.reporneste(s)
	return _doiPasi(request, arg, "extensii-reporneste", "", _t("Repornești interfața acum?"),
		_t("Repornește interfața"),
		[_t("Extensiile noi apar după repornire. Imaginea revine în mai puțin de un minut.")], fa)


def opreste(arg, request, M):
	if arg.get("pas") == "renunta":
		return _doiPasi(request, arg, "extensii-opreste", "", "", "", None, None)
	refuz = _comun().numaiBrowser(request)
	if refuz:
		return _refuz(refuz)
	l = M.L.STARE["lucrare"]
	if l is None or not l.poateOpri():
		return _refuz(_t("Instalarea încă răspunde. Se poate opri numai după un minut fără niciun răspuns."))

	def fa():
		if not l.opreste():
			return _refuz(_t("Instalarea a răspuns între timp. Așteaptă să se termine."))
		return {"result": True, "message": _t("Instalarea a fost oprită."), "lucrare": _stareLucrare(M.L)}
	return _doiPasi(request, arg, "extensii-opreste", "", _t("Oprești instalarea?"), _t("Oprește"),
		[_t("Nu mai răspunde de un minut. Oprește-o numai dacă rețeaua s-a blocat.")], fa)


def descarcaLista(arg, request, M):
	L = M.L
	if L.descarcareInCurs():
		return _refuz(_t("Lista se descarcă deja. Încearcă din nou peste un minut."))
	if L.lucrareInCurs():
		return _refuz(_t("Așteaptă să se termine instalarea."))
	catalog = _catalog(M)
	if not catalog.configurare.surse:
		return _refuz(_t("No extension source is configured. Add one from Extension sources."))
	if not M.program():
		return _refuz(_t("Instalarea extensiilor nu este disponibilă în această imagine."))
	L.pornesteDescarcarea()
	return {"result": True, "message": _t("Se descarcă lista de extensii.")}


def _pachetCuSursa(M, catalog, nume):
	p = catalog._toate.get(nume or "")
	return M.L.pachetCuSursa(catalog, "pachet", p, None) if p is not None else None


def sursaAfla(arg, request, M):
	"""Download source button (0.6.6): starts finding the size and location on a thread (like on the TV); the page reads
	the status from GET /api/extensions and, upon request, calls /api/extensions-source-download."""
	S = M.S
	if S.in_lucru():
		return _refuz(_t("Se descarcă deja o sursă. Așteaptă să se termine."))
	catalog = _catalog(M)
	p = _pachetCuSursa(M, catalog, arg.get("pachet", ""))
	if p is None:
		return _refuz(_t(S.TEXT_NEGASIT))
	d, motiv = M.L.descarcareSursa(catalog, "pachet", p, None)
	if d is None:
		return _refuz(motiv)
	return {"result": True, "message": _t("Se află mărimea sursei și locul unde se salvează...")}


def sursaDescarca(arg, request, M):
	"""In two steps: the prompt (size, location) for the already found download, then starting it."""
	S = M.S
	d = S.curenta()
	nume = arg.get("pachet", "")
	if arg.get("pas") == "renunta":
		S.uita(d)
	if d is None or d.faza != "intrebare":
		if d is not None and d.faza in ("negasit", "fara-loc"):
			return _refuz(d.text_fara_loc() if d.faza == "fara-loc" else d.text_negasit())
		return _refuz(_t("Apasă din nou Descarcă sursa."))

	def fa():
		if not d.porneste():
			return _refuz(_t("Apasă din nou Descarcă sursa."))
		return {"result": True, "message": _t("Se descarcă sursa pluginului %s") % d.titlu}
	return _doiPasi(request, arg, "extensii-sursa-descarca", nume, d.intrebare(), _t("Descarcă"), d.detalii(), fa)


def sursaOpreste(arg, request, M):
	d = M.S.curenta()
	if d is None or not d.opreste():
		return _refuz(_t("Nu se descarcă nicio sursă acum."))
	return {"result": True, "message": _t("Descărcarea se oprește.")}


def cautaFisiere(arg, request, M):
	"""Like the blue button in the From file tab: on stick, disk, and memory; network only on request (network=1) or if
	it was opened before."""
	P = M.P
	cautari = _cautariFisiere(M)
	if arg.get("retea") == "1":
		if cautari["retea"] is not None and not cautari["retea"].gata:
			return _refuz(_t("Se caută deja în rețea."))
		locuri = list(_FISIERE["local"].locuri_retea) if _FISIERE["local"] is not None else []
		if not locuri:
			return _refuz(_t("Nu am găsit dosare de rețea. Caută întâi pe stick și disc."))
		P.cautare_ipk(locuri)
		return {"result": True, "message": _t("Se caută și în rețea. Lista se poate folosi între timp.")}
	if cautari["local"] is not None and not cautari["local"].gata:
		return _refuz(_t("Căutarea fișierelor rulează încă."))
	if arg.get("pas") == "mai":
		P.mai_cauta_ipk()
		return {"result": True, "message": _t("Se caută fișiere .ipk pe stick, pe disc și în /tmp.")}
	P.cautare_ipk()
	if _FISIERE["retea"] is not None and (cautari["retea"] is None or cautari["retea"].gata) and \
			_FISIERE["local"] is not None and _FISIERE["local"].locuri_retea:
		P.cautare_ipk(list(_FISIERE["local"].locuri_retea))
	return {"result": True, "message": _t("Se caută fișiere .ipk pe stick, pe disc și în /tmp.")}


def _rezultatDeschidere(s, anterior, rezultat, nume):
	"""A callback may return None both after session.open() and without opening anything."""
	if rezultat is not False and not hasattr(s, "current_dialog"):
		# A session adapter without dialog tracking can only acknowledge dispatch.
		return {"result": True, "pending": True, "message": _t("Am trimis cererea de deschidere pentru %s.") % nume}
	dialog = getattr(s, "current_dialog", None)
	# Session.handleScreenCrash can replace the requested screen with a warning.
	tip = getattr(dialog, "type", None)
	avertisment = tip is not None and tip in (getattr(dialog, "TYPE_ERROR", None), getattr(dialog, "TYPE_WARNING", None))
	if (rezultat is False or dialog is None or dialog is anterior or avertisment or not getattr(s, "in_exec", True)
			or not getattr(dialog, "execing", True) or not getattr(dialog, "shown", True) or not getattr(dialog, "already_shown", True)
			or getattr(dialog, "hdsDeschidereEsuata", False) or getattr(dialog, "hdsActualizareAmanata", False)):
		return _refuz(_t("Nu am putut confirma deschiderea extensiei %s pe receptor.") % nume)
	return {"result": True, "message": _t("Extensia %s s-a deschis pe televizor.") % nume}


def deschidePachet(arg, M):
	"""Open the installed package's menu entry, as in Screens/HdsExtensii."""
	nume = arg.get("pachet", "")
	catalog = _catalog(M)
	p = catalog.pachete.get(nume) if catalog is not None else None
	d = M.L.deschidereFaraPlugin(catalog, p, M.plugins) if p is not None else None
	if d is None or d["fel"] != "meniu":
		return _refuz(_t("Lista extensiilor s-a schimbat. Reîncarcă pagina."))
	s = M.sesiune()
	motiv = M.ocupat(s)
	if motiv:
		return _refuz(motiv)
	anterior = getattr(s, "current_dialog", None)
	try:
		rezultat = d["functie"](s)
	except Exception as eroare:
		mesaj = _t("Extensia %s nu a putut porni: %s") % (p.titlu, M.P._curat(str(eroare), 200))
		if d.get("nativ"):
			mesaj += "\n" + M.L.notaFaraPlugin(d)
		return _refuz(mesaj)
	return _rezultatDeschidere(s, anterior, rezultat, p.titlu)


def deschide(arg, request, M):
	"""Invoke the regular descriptor once and check what the session actually showed."""
	if arg.get("pachet") and not arg.get("plugin"):
		return deschidePachet(arg, M)
	try:
		i = int(arg.get("plugin", ""))
	except ValueError:
		return _refuz(_t("Extensia nu e în listă. Reîncarcă pagina."))
	pluginuri = M.pluginuri()
	if not 0 <= i < len(pluginuri) or (pluginuri[i].name or "") != arg.get("nume", ""):
		return _refuz(_t("Lista extensiilor s-a schimbat. Reîncarcă pagina."))
	s = M.sesiune()
	motiv = M.ocupat(s)
	if motiv:
		return _refuz(motiv)
	plugin = pluginuri[i]
	avertismente = len(getattr(M.plugins, "warnings", None) or [])
	anterior = getattr(s, "current_dialog", None)
	try:
		rezultat = plugin.deschide(s, M.L.listaCanale())
	except Exception as eroare:
		return _refuz(_t("Extensia %s nu a putut porni: %s") % (plugin.name, M.P._curat(str(eroare), 200)))
	if getattr(rezultat, "in_pregatire", False):
		return {"result": True, "pending": True, "message": _t("E2iPlayer se pregătește... Mesajul este pe receptor.")}
	if len(getattr(M.plugins, "warnings", None) or []) > avertismente:
		motiv = M.L.motivDeschidere(plugin)
		return _refuz("%s: %s" % (plugin.name, motiv) if motiv else _t("Extensia %s nu a putut porni. Mesajul e pe televizor.") % plugin.name)
	return _rezultatDeschidere(s, anterior, rezultat, plugin.name)


def ordine(arg, request, M):
	"""Moving or hiding a plugin in Installed, or showing hidden ones again (MENU on the TV, 0.7.5)."""
	L = M.L
	pas = arg.get("pas", "")
	if pas in ("sortare-da", "sortare-nu"):
		def gata(ok):
			if not ok:
				return _refuz(_t("Sortarea nu s-a putut confirma. Încearcă din nou."))
			return {"result": True, "message": _t("Sortarea a fost salvată, și pe televizor.")}
		return O.salveazaSortareExtensii(L, pas == "sortare-da").addCallback(gata)
	if O.sortareExtensii(L) and pas in L.PASI_ORDINE and pas != "ascunde":
		return _refuz(_t("Pentru mutare manuală, alege Sortare automată A-Z: Nu."))
	if pas == "arata":
		L.arataToateExtensiile()
		return {"result": True, "message": _t("Extensiile ascunse se văd din nou, și pe televizor.")}
	if pas not in L.PASI_ORDINE:
		return _refuz(_t("Extensia nu se poate muta."))
	randuri = L.randuri(_catalog(M), "instalate", M.pluginuri(), M.plugins)
	if not L.schimbaOrdinea(randuri, arg.get("id", ""), pas):
		return _refuz(_t("Lista extensiilor s-a schimbat. Reîncarcă pagina."))
	if pas == "ascunde":
		return {"result": True, "message": _t("Extensia e ascunsă din Extensii, și pe televizor. Căutarea o găsește mai departe.")}
	return {"result": True, "message": _t("Extensia s-a mutat, și pe televizor.")}


def _aspectMeniu():
	"""Main menu layout as seen on the TV (tiles only when the skin has them, Screens/Menu.py)."""
	try:
		from Screens.Menu import aspectDale, skinulAreDale
		return "dale" if aspectDale() and skinulAreDale() else "lista"
	except Exception:
		return DL.aspectMeniu()


def stareAspect(fila, cauta=""):
	"""List or tiles for the Installed tab (DAL0912A): what is seen, choice from settings, and button text."""
	if fila not in DL.FILE_GRILA or cauta:
		return None
	efectiv = DL.aspect(meniu=_aspectMeniu())
	return {"efectiv": efectiv, "setare": getattr(DL.setarea(), "value", DL.IMPLICIT),
		"buton": _t("Arată ca listă") if efectiv == "dale" else _t("Arată ca dale")}


def aspectExtensii(arg, request, M):
	"""POST /api/extensions-aspect: Extensions as list or tiles, remembered on the TV (like key 0 in Extensions). aspect=toggle
	changes what is currently seen; list, tiles, or menu (like the main menu) write the choice."""
	v = arg.get("aspect", "")
	if v == "comuta":
		nou = DL.comuta(meniu=_aspectMeniu())
	elif v in DL.ASPECTE:
		if not DL.seteaza(v):
			return _refuz(_t("Setarea nu există în această imagine."))
		nou = DL.aspect(meniu=_aspectMeniu())
	else:
		return _refuz(_t("Se alege aspect=lista, aspect=dale, aspect=meniu sau aspect=comuta."))
	return {"result": True, "aspect": nou, "message": _t("Extensiile se văd acum ca dale, și pe televizor.") if nou == "dale"
		else _t("Extensiile se văd acum ca listă, și pe televizor.")}


# ------------------------------------------------------------------ routes

def rute(baza, resource, mediu=None):
	"""({name: resource under /api}, {name: page resource}). `baza` is HdsJsonResource from plugin.py."""

	def M():
		return mediu if mediu is not None else Mediu()

	class StareResource(baza):
		"""GET /api/extensions: read-only; the catalog is read on a separate thread when changed."""

		def render_GET(self, request):
			try:
				m = M()
				arg = argumente(request)
				if arg.get("progres") == "1":
					lucrare = _stareLucrare(m.L)
					return self._raspunde(request, {"result": True, "progres": True, "lucrare": lucrare,
						"lucreaza": bool(lucrare and lucrare["faza"] == "lucru")})
				if "icoana" in arg:
					imagine = icoanaWeb(arg, m)
					if imagine is None:
						request.setResponseCode(404)
						return b""
					mime, date = imagine
					request.setHeader(b"content-type", mime)
					request.setHeader(b"content-length", str(len(date)).encode("ascii"))
					request.setHeader(b"cache-control", b"private, max-age=300")
					request.setHeader(b"x-content-type-options", b"nosniff")
					return date
				c = m.L.catalogLaZi()
				if _INCARCARE[0]:
					return self._raspunde(request, {"result": True, "se_incarca": True,
						"message": _t("Se citește lista extensiilor...")})
				date = datePrincipale(m)

				def lucru():
					try:
						return stare(arg, m, c if c is not None else m.L.incarcaCatalog(), date)
					except Exception as eroare:
						return {"result": False, "message": _t("Lista extensiilor nu s-a putut citi: %s") % eroare}
				return m.peFir(request, lucru, _INCARCARE, 60)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class DosarResource(baza):
		def render_GET(self, request):
			d = _dosare()
			if not d or not d.enabled():
				return self._raspunde(request, {'result': False, 'message': _t('Enable folder browsing in OSD preferences first.')})
			r = dict(d.browser.request(argumente(request).get('cale', '')))
			if r.get('message'):
				r['message'] = _t(r['message'])
			return self._raspunde(request, r)

	class ActiuneResource(baza):
		schimbaCeva = True
		functie = None

		def render_POST(self, request):
			try:
				rez = self.functie(argumente(request), request, M())
				if hasattr(rez, 'addCallback'):
					from twisted.web.server import NOT_DONE_YET
					def gata(date):
						try:
							request.write(self._raspunde(request, date))
							request.finish()
						except Exception:
							pass
					rez.addCallback(gata)
					return NOT_DONE_YET
				return self._raspunde(request, rez)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class UrcaResource(baza):
		"""Binary POST, via the common authentication and CSRF gate; writing is done on a separate thread."""
		schimbaCeva = True

		def render_GET(self, request):
			return self._eroare(request, _t("Fișierul se încarcă numai cu POST."), 405)

		def render_POST(self, request):
			try:
				refuz = _comun().numaiBrowser(request)
				if refuz:
					return self._eroare(request, refuz, 403)
				if _URCARE[0]:
					return self._eroare(request, _t("Se încarcă deja un fișier. Așteaptă să se termine."), 409)
				nume = argumente(request).get("nume", "")
				if not _numeIpk(nume):
					return self._eroare(request, _t("Alege un fișier cu extensia .ipk, fără cale în nume."), 400)
				if request.getHeader("content-type") != "application/octet-stream":
					return self._eroare(request, _t("Fișierul trebuie trimis ca date binare."), 400)
				continut = request.content
				continut.seek(0, os.SEEK_END)
				marime = continut.tell()
				if not 0 < marime <= MAX_IPK:
					return self._eroare(request, _t("Fișierul .ipk trebuie să aibă între 1 octet și 16 MiB."), 413)
				return M().peFir(request, lambda: _scrieIpk(nume, continut, marime), _URCARE, 60)
			except Exception as eroare:
				return self._eroare(request, _t("Fișierul nu s-a putut încărca: %s") % eroare, 500)

	def actiune(f):
		r = ActiuneResource()
		r.functie = f
		return r

	class SursaFisierResource(baza):
		"""GET /api/extensions-source-file: source archive last downloaded to stick or disk, given to the browser (only
		the current download file, no other path); sent in chunks (FileSender), without holding the enigma2 thread."""

		def render_GET(self, request):
			try:
				cale = M().S.fisier_descarcat()
				if cale is None:
					return self._eroare(request, _t("Nicio sursă descărcată acum."), 404)
				from twisted.protocols.basic import FileSender
				from twisted.web.server import NOT_DONE_YET
				f = open(cale, "rb")
				nume = os.path.basename(cale).encode("ascii", "replace").replace(b'"', b"_")
				request.setHeader(b"content-type", b"application/octet-stream")
				request.setHeader(b"content-disposition", b'attachment; filename="' + nume + b'"')
				request.setHeader(b"content-length", str(os.path.getsize(cale)).encode("ascii"))
				request.setHeader(b"cache-control", b"no-store")

				def gata(_r):
					try:
						f.close()
					finally:
						try:
							request.finish()
						except Exception:
							pass
				FileSender().beginFileTransfer(f, request).addBoth(gata)
				return NOT_DONE_YET
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PaginaResource(resource.Resource):
		"""GET /extensions"""
		isLeaf = True

		def render_GET(self, request):
			return _comun().pagina(request, pagina_text)

	api = {
		b"extensions": StareResource(),
		b"extensii-dosar": DosarResource(),
		b"extensions-install": actiune(instaleaza),
		b"extensions-update": actiune(actualizeaza),
		b"extensions-delete": actiune(sterge),
		b"extensions-delete-copy": actiune(stergeCopia),
		b"extensions-file": actiune(fisier),
		b"extensions-upload": UrcaResource(),
		b"extensions-source-add": actiune(sursaAdauga),
		b"extensions-source-delete": actiune(sursaSterge),
		b"extensions-restart": actiune(reporneste),
		b"extensions-stop": actiune(opreste),
		b"extensions-download-list": actiune(descarcaLista),
		b"extensions-search-files": actiune(cautaFisiere),
		b"extensions-open": actiune(deschide),
		b"extensions-order": actiune(ordine),
		b"extensions-aspect": actiune(aspectExtensii),
		b"extensions-source-find": actiune(sursaAfla),
		b"extensions-source-download": actiune(sursaDescarca),
		b"extensions-source-stop": actiune(sursaOpreste),
		b"extensions-source-file": SursaFisierResource(),
	}
	return api, {b"extensions": PaginaResource()}


def pagina_text(stil, config_pagina):
	C = _comun()
	return C.sablon(_traducePagina(PAGINA), stil, config_pagina, {"__DRUM_MENIU__": C.drumHtml("plugin_selection")})


PAGINA = r"""<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Plugins</title>
<style>__STIL_COMUN__
__STIL_PAGINI__
  .file{margin:0 0 12px;}
  .cautare{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px;}
  .cautare input{flex:1 1 200px;min-width:0;}
  .element{cursor:pointer;}
  .filtru{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:flex-end;margin-bottom:10px;}
  .filtru label{display:flex;flex-direction:column;gap:4px;min-width:0;}
  .filtru select{max-width:100%;}
  .element .stanga{display:flex;flex-direction:column;gap:2px;min-width:0;}
  .element .cu-icoana{display:flex;align-items:center;gap:12px;min-width:0;}
  .icoana-extensie{width:52px;height:52px;object-fit:contain;flex:0 0 52px;}
  .element .titlu{overflow-wrap:anywhere;}
  .element .dreapta{display:flex;flex-direction:column;align-items:flex-end;gap:4px;text-align:right;min-width:0;}
  .insigna{display:inline-block;padding:2px 8px;border:1px solid currentColor;border-radius:6px;font-size:.8rem;line-height:1.4;}
  .insigna.bun{color:var(--bine);}
  .insigna.chihlimbar{color:var(--chihlimbar);}
  .insigna.rau{color:var(--eroare);}
  .detalii{padding:6px 0 14px;}
  .dosar .titlu::before{content:"\25B8\00A0";display:inline-block;}
  .dosar[aria-expanded="true"] .titlu::before{content:"\25BE\00A0";}
  .detalii th{width:34%;}
  .descriere{white-space:pre-line;line-height:1.45;overflow-wrap:anywhere;margin:8px 0 0;}
  .jurnal{list-style:none;margin:8px 0 0;padding:0;font-size:.85rem;line-height:1.45;}
  .jurnal li{overflow-wrap:anywhere;}
  @media (max-width:560px){ .element .dreapta{align-items:flex-start;text-align:left;} }
  .grila-dale{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:6px 0 12px;}
  .dala{display:flex;flex-direction:column;align-items:center;gap:6px;padding:12px 8px;border:1px solid var(--linie,rgba(128,128,128,.35));border-radius:10px;cursor:pointer;text-align:center;min-width:0;position:relative;}
  .dala.ales{border-color:var(--accent,#9FB4FF);box-shadow:0 0 0 2px var(--accent,#9FB4FF) inset;}
  .dala .icoana-dala{width:72px;height:72px;object-fit:contain;}
  .dala .titlu{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;line-height:1.25;}
  .dala .insigna{position:absolute;top:6px;right:6px;}
</style>
</head>
<body>
<main>
<h1>Plugins</h1>
<p><a href="/settings?deschis=1">Setările deschise pe televizor</a></p>
<p class="nota">Extensiile de pe receptor și din feeduri. Fișierele .ipk de pe stick, disc, din /tmp sau din rețea. Actualizările imaginii sunt în pagina <a href="/updates" id="legaturaActualizari">Actualizare software</a>.</p>
<p class="mesaj" id="incarcare">Se citește lista...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <h2>Lista extensiilor</h2>
    <div class="status-linie"><span>Lista</span><span id="lista"></span></div>
    <p class="nota" id="stareText"></p>
    <div class="butoane">
      <button type="button" id="descarca">Descarcă lista</button>
      <button type="button" id="toate" class="principal ascuns"></button>
      <button type="button" id="reporneste" class="principal ascuns">Repornește interfața</button>
    </div>
    <p class="descriere ascuns" id="rezumatLista"></p>
  </section>
  <section class="card ascuns" id="avertismente"></section>
  <section class="card ascuns" id="lucrare">
    <h2 id="lucrareTitlu"></h2>
    <p class="intrebare" id="lucrarePas"></p>
    <ul class="jurnal" id="lucrareJurnal"></ul>
    <div class="butoane">
      <button type="button" id="lucrareReporneste" class="principal ascuns">Repornește interfața</button>
      <button type="button" id="lucrareInlocuitor" class="principal ascuns"></button>
      <button type="button" id="lucrareSterge" class="ascuns"></button>
      <button type="button" id="opreste" class="rosu ascuns">Oprește instalarea</button>
    </div>
  </section>
  <section class="card ascuns" id="sursaCard">
    <h2 id="sursaTitlu"></h2>
    <p class="intrebare" id="sursaText"></p>
    <progress id="sursaBara" class="ascuns" max="100" value="0"></progress>
    <div class="butoane">
      <a id="sursaFisier" class="buton principal ascuns" download></a>
      <button type="button" id="sursaOpreste" class="rosu ascuns"></button>
    </div>
  </section>
  <p class="butoane"><button type="button" id="instaleazaIpk">Instalează fișiere .ipk</button> <button type="button" id="reparaImaginea">Repară imaginea</button></p>
  <nav class="butoane file" id="file" aria-label="File"></nav>
  <p class="butoane"><button type="button" id="surseFeed">Extension sources</button> <button type="button" id="adaugaFeed" class="ascuns">Adaugă feed</button></p>
  <form class="cautare" id="formCauta">
    <input type="search" id="cauta" maxlength="40" placeholder="Caută o extensie după nume" aria-label="Caută o extensie după nume">
    <button type="submit">Caută</button>
    <button type="button" id="iesi" class="ascuns">Înapoi</button>
  </form>
  <section class="card ascuns" id="fisiere">
    <h2>Fișiere .ipk</h2>
    <button type="button" id="ipkBrowse" class="ascuns">Browse folders</button>
    <p id="ipkPath"></p><div id="ipkFolders" class="butoane"></div>
    <p><label for="ipkFisier">Încarcă un fișier .ipk din browser</label> <input type="file" id="ipkFisier" accept=".ipk"></p>
    <p class="nota">Cel mult 16 MiB. Fișierul se salvează în /tmp și apare în lista de mai jos.</p>
    <p class="nota" id="fisiereText"></p>
    <div class="butoane">
      <button type="button" id="cautaFisiere">Caută din nou</button>
      <button type="button" id="cautaMai" class="principal ascuns"></button>
      <button type="button" id="cautaRetea" class="ascuns">Caută și în rețea</button>
    </div>
    <p class="nota" id="locuriRetea"></p>
  </section>
  <section class="card ascuns" id="formSursa">
    <h2>Adaugă feed</h2>
    <div class="rand"><label for="sursaNume">Numele feedului (litere mici, cifre și -)</label><input id="sursaNume" maxlength="32" autocomplete="off"></div>
    <div class="rand"><label for="sursaAdresa">Adresa (http:// sau https://)</label><input id="sursaAdresa" maxlength="300" value="https://" autocomplete="off" inputmode="url"></div>
    <p class="nota">Extensiile din el apar apoi în file, cu numele feedului. Nu sunt verificate de HD Satelit.</p>
    <div class="butoane"><button type="button" id="sursaAdauga" class="principal">Adaugă</button><button type="button" id="sursaRenunta">Renunță</button></div>
  </section>
  <section class="card" id="randuri"></section>
  <p class="mesaj" id="mesaj"></p>
  <div class="butoane ascuns" id="inlocuitorBara"><button type="button" id="inlocuitor" class="principal"></button></div>
  <div class="butoane ascuns" id="imagineBara"><button type="button" id="imagine" class="principal"></button></div>
  <div id="confirmare" class="card ascuns"></div>
  <p class="nota">Aceleași extensii și acțiuni sunt pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
__SCRIPT_COMUN__
var DOSARE = {};
var D = null, FILA = "instalate", CAUTA = "", FILA_DINAINTE = "instalate", DESCHIS = "", REDAT = "", CEAS = null, CERERE = 0, SURSA = "", LISTA_CERUTA = false, FEED = "", FEL = "", URCAT = "", URCA = false;
var PROGRES = false;
var parametriIntrare = new URLSearchParams(window.location.search);
var FISIER_DIN_MANAGER = parametriIntrare.get("fisier") || "";
if(FISIER_DIN_MANAGER){FILA="fisiere";URCAT=FISIER_DIN_MANAGER;}
else {
  CAUTA = (parametriIntrare.get("cauta") || "").replace(/[\x00-\x1f\x7f]/g, " ").trim().slice(0, 40);
  if(CAUTA){ FILA="cautare"; $("cauta").value=CAUTA; }
  else if(parametriIntrare.get("fila") === "disponibile" && parametriIntrare.get("fel") === "skins"){
    FILA = "disponibile"; FEL = "skins";
  }
}
function el(tip, clasa, text){ var e = document.createElement(tip); if(clasa){ e.className = clasa; } if(text !== undefined && text !== null){ e.textContent = text; } return e; }
function programeaza(ms, complet){ if(CEAS){ clearTimeout(CEAS); CEAS = null; } if(ms){ CEAS = setTimeout(function(){ citeste(complet); }, ms); } }
function citeste(complet){
  var nr = ++CERERE; programeaza(0);
  var q = PROGRES && !complet ? "/api/extensions?progres=1" : "/api/extensions?fila=" + encodeURIComponent(FILA) + (CAUTA ? "&cauta=" + encodeURIComponent(CAUTA) : "") +
    (FEED ? "&feed=" + encodeURIComponent(FEED) : "") + (FEL ? "&fel=" + encodeURIComponent(FEL) : "");
  return cerere(q).then(function(d){
    if(nr !== CERERE){ return; }
    if(d.se_incarca){ $("incarcare").textContent = d.message || "Se citește lista..."; programeaza(800, complet); return; }
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi lista."; $("incarcare").classList.remove("ascuns"); return; }
    if(d.progres){
      arataLucrarea(d); PROGRES = !!(d.lucrare && d.lucrare.faza === "lucru");
      if(PROGRES){ programeaza(1500); } else { return citeste(); }
      return;
    }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    if(URCAT && d.randuri.some(function(r){ return r.cheie === "fisier:" + URCAT; })){ DESCHIS = "fisier:" + URCAT; URCAT = ""; }
    var schimbat = !D || DESCHIS !== REDAT || JSON.stringify(D) !== JSON.stringify(d);
    D = d; FILA = d.fila; PROGRES = !!(d.lucrare && d.lucrare.faza === "lucru"); if(schimbat){ arata(d); }
    programeaza(d.lucreaza ? 1500 : 3000);
  }).catch(function(){ if(nr !== CERERE){ return; } $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; $("incarcare").classList.remove("ascuns"); programeaza(3000, complet); });
}
function urmaresteLucrarea(d){ if(d && d.lucrare && d.lucrare.faza === "lucru"){ PROGRES = true; arataLucrarea(d); } }
function trimite(cale, q, tacut, gata, complet){
  if(!tacut){ mesaj("Se trimite..."); }
  return cerere(cale, "POST", q).then(function(d){ if(!tacut || !d.result){ mesaj(d.message, !d.result); } urmaresteLucrarea(d); citeste(complet); return d; }).catch(function(){ nimicNuRaspunde(); }).then(function(d){ if(gata){ gata(d); } });
}
$("instaleazaIpk").addEventListener("click", function(){ FILA = "fisiere"; CAUTA = ""; $("cauta").value = ""; DESCHIS = ""; citeste(true); if(D && D.ipk_dosare){ ipkFolder(""); } });
$("reparaImaginea").addEventListener("click", function(){ return cerere("/api/updates-repair", "POST", new URLSearchParams()).then(function(d){ if(d.result){ location.href = "/updates"; } else { mesaj(d.message, true); } }).catch(function(){ nimicNuRaspunde(); }); });
var INLOCUITOR = "";
function arataInlocuitor(x){ INLOCUITOR = x && x.inlocuitor ? x.inlocuitor : ""; $("inlocuitorBara").classList.toggle("ascuns", !INLOCUITOR); if(INLOCUITOR){ $("inlocuitor").textContent = x.text; } }
function instaleazaInlocuitor(nume){ arataInlocuitor(null); var q = new URLSearchParams(); q.set("pachet", nume); cuConfirmare("/api/extensions-install", q, dupa); }
var IMAGINE = "";
function arataImagine(x){ IMAGINE = x && x.legatura ? x.legatura : ""; $("imagineBara").classList.toggle("ascuns", !IMAGINE); if(IMAGINE){ $("imagine").textContent = x.text; } }
function dupa(d){ arataInlocuitor(d && d.python2); arataImagine(d && d.imagine); urmaresteLucrarea(d); citeste(); }
function arataStare(d){
  $("lista").textContent = d.lista + (d.descarcare.in_curs ? (d.descarcare.rezerva ? " · serverul principal nu răspunde, se descarcă de pe serverul de rezervă" : " · se descarcă acum") : "");
  var p = [];
  if(d.mod_sigur){ p.push(d.mod_sigur); }
  if(d.repornire_ceruta){ p.push("Extensiile noi apar după repornirea interfeței."); }
  if(!d.opkg){ p.push("Instalarea extensiilor nu este disponibilă în această imagine."); }
  if(d.descarcare.note && d.descarcare.note.length){ p.push(d.descarcare.note.join(" ")); }
  if(!d.descarcare.in_curs && d.descarcare.cod !== null && d.descarcare.cod !== undefined && d.descarcare.cod !== 0 && d.descarcare.motiv){ p.push("Ultima descărcare (" + d.descarcare.cand + "): " + d.descarcare.motiv); }
  $("stareText").textContent = p.join(" ");
  $("descarca").disabled = d.descarcare.in_curs || !d.surse || !d.opkg;
  $("toate").classList.toggle("ascuns", !d.text_toate); $("toate").textContent = d.text_toate || ""; $("toate").disabled = !d.opkg;
  var rz = $("rezumatLista");
  if(LISTA_CERUTA && !d.descarcare.in_curs && d.descarcare.rezumat){ rz.textContent = d.descarcare.rezumat; rz.classList.remove("ascuns"); LISTA_CERUTA = false; }
  $("reporneste").classList.toggle("ascuns", !d.repornire_ceruta);
  var a = $("avertismente"); a.textContent = "";
  if(d.avertismente.length){
    a.appendChild(el("h2", null, "Extensii care nu au putut porni"));
    d.avertismente.forEach(function(x){ a.appendChild(el("p", "nota", x[0] + ": " + x[1])); });
  }
  a.classList.toggle("ascuns", !d.avertismente.length);
}
function arataLucrarea(d){
  var l = d.lucrare, c = $("lucrare");
  c.classList.toggle("ascuns", !l);
  if(!l){ return; }
  $("lucrareTitlu").textContent = l.titlu;
  var pas = l.faza === "lucru" ? (l.pas || "Pornește") : ((l.rezultat || {}).stare || "");
  if(l.faza === "lucru" && l.secunde_fara_raspuns > 60){ pas = "Nu mai răspunde de un minut."; }
  $("lucrarePas").textContent = pas;
  $("lucrarePas").classList.toggle("eroare", l.faza === "gata" && l.rezultat && (!l.rezultat.reusit || l.rezultat.propune_stergere));
  var j = $("lucrareJurnal"); j.textContent = "";
  l.jurnal.forEach(function(x){ j.appendChild(el("li", x[0] === "eroare" ? "eroare" : null, x[1])); });
  $("lucrareReporneste").classList.toggle("ascuns", !(l.faza === "gata" && l.rezultat && l.rezultat.repornire));
  var ri = l.faza === "gata" && l.rezultat && l.rezultat.inlocuitor ? l.rezultat : null, bi = $("lucrareInlocuitor");
  bi.classList.toggle("ascuns", !ri); bi.textContent = ri ? ri.textInlocuitor : ""; bi.dataset.pachet = ri ? ri.inlocuitor : "";
  var rs = l.faza === "gata" && l.rezultat && l.rezultat.propune_stergere ? l.rezultat : null, bs = $("lucrareSterge");
  bs.classList.toggle("ascuns", !rs); bs.textContent = rs ? rs.text_stergere : ""; bs.dataset.pachet = rs ? rs.propune_stergere : "";
  $("opreste").classList.toggle("ascuns", !l.poate_opri);
}
function arataSursa(d){
  var s = d.sursa, c = $("sursaCard");
  c.classList.toggle("ascuns", !s);
  if(!s){ return; }
  $("sursaTitlu").textContent = s.antet;
  $("sursaText").textContent = s.faza === "lucru" ? s.progres : (s.mesaj || s.asteapta || "");
  $("sursaText").classList.toggle("eroare", ["negasit", "fara-loc", "eroare"].indexOf(s.faza) !== -1);
  $("sursaBara").classList.toggle("ascuns", s.faza !== "lucru");
  $("sursaBara").value = s.procent || 0;
  var a = $("sursaFisier");
  a.classList.toggle("ascuns", !s.fisier_web);
  if(s.fisier_web){ a.href = adresa("/api/extensions-source-file"); a.textContent = s.text_fisier; }
  $("sursaOpreste").classList.toggle("ascuns", s.faza !== "lucru");
  $("sursaOpreste").textContent = s.text_opreste;
  if(s.faza === "intrebare" && SURSA){ var q = new URLSearchParams(); q.set("pachet", SURSA); SURSA = ""; cuConfirmare("/api/extensions-source-download", q, dupa); }
  else if(s.faza !== "marime"){ SURSA = ""; }
}
function arataFile(d){
  var f = $("file"); f.textContent = "";
  d.file.forEach(function(x){
    var b = el("button", x.id === d.fila ? "principal" : null, x.eticheta + (x.numar !== null && x.id !== "cautare" ? " " + x.numar : ""));
    b.type = "button"; b.setAttribute("aria-pressed", x.id === d.fila ? "true" : "false");
    b.addEventListener("click", function(){ FILA = x.id; DESCHIS = ""; $("formSursa").classList.add("ascuns"); citeste(true); });
    f.appendChild(b);
  });
  $("iesi").classList.toggle("ascuns", !d.cauta);
  $("adaugaFeed").classList.toggle("ascuns", d.fila !== "surse");
}
var FOLDER_REQUEST = 0;
function ipkFolder(path){
  var nr = ++FOLDER_REQUEST;
  $("ipkPath").textContent = "Reading folder...";
  cerere("/api/extensii-dosar?cale=" + encodeURIComponent(path), "GET").then(function(d){
    if(nr !== FOLDER_REQUEST){ return; }
    if(d.pending){ setTimeout(function(){ if(nr === FOLDER_REQUEST){ ipkFolder(path); } }, 250); return; }
    $("ipkFolders").textContent = "";
    if(!d.result){ $("ipkPath").textContent = d.message; return; }
    $("ipkPath").textContent = (d.path || "Choose a disk") + (d.truncated ? " · Only the first 2000 entries and 300 IPK files are shown." : "");
    var rows = d.rows.slice();
    if(d.parent !== null){ rows.unshift(["dir", "Back", d.parent]); }
    rows.forEach(function(r){
      var b = el("button", "", (r[0] === "dir" ? "[+] " : "") + r[1]); b.type = "button";
      b.addEventListener("click", function(){ if(r[0] === "dir"){ ipkFolder(r[2]); } else { var q = new URLSearchParams(); q.set("cale", r[2]); cuConfirmare("/api/extensions-file", q, dupa); } });
      $("ipkFolders").appendChild(b);
    });
  }).catch(nimicNuRaspunde);
}
$("ipkBrowse").addEventListener("click", function(){ ipkFolder(""); });
function arataFisiere(d){
  $("ipkBrowse").classList.toggle("ascuns", !d.ipk_dosare);
  var c = $("fisiere"), cf = d.cautare_fisiere;
  c.classList.toggle("ascuns", d.fila !== "fisiere");
  if(d.fila !== "fisiere"){ return; }
  var t = [];
  if(cf.in_curs){ t.push("Se caută fișiere .ipk pe stick, pe disc și în /tmp."); }
  else if(cf.gasite !== null){ t.push("Fișiere .ipk de pe stick, de pe disc și din /tmp" + (cf.retea_gasite !== null ? " și din rețea" : "") + (cf.taiate && !cf.mai ? ", cele mai noi " + cf.gasite : "") + "."); if(cf.mai){ t.push(cf.mai.nota); } }
  if(cf.retea_in_curs){ t.push("Se caută în rețea; lista se poate folosi între timp."); }
  else if(cf.retea_gasite !== null){ t.push(cf.retea_gasite ? cf.retea_gasite + " găsite în rețea." : "Niciun fișier .ipk în rețea."); }
  if(cf.lent){ t.push("Un loc răspunde greu."); }
  $("fisiereText").textContent = t.join(" ");
  $("cautaFisiere").disabled = $("cautaMai").disabled = cf.in_curs;
  $("cautaMai").classList.toggle("ascuns", !cf.mai);
  $("cautaMai").textContent = cf.mai ? cf.mai.titlu : "";
  $("cautaRetea").classList.toggle("ascuns", !cf.locuri_retea.length);
  $("cautaRetea").disabled = cf.retea_in_curs;
  $("cautaRetea").textContent = cf.retea_gasite !== null ? "Caută din nou în rețea" : "Caută și în rețea";
  $("locuriRetea").textContent = cf.locuri_retea.length ? "Dosarele de rețea (un calculator sau un NAS) nu se caută singure, pot răspunde greu: " + cf.locuri_retea.join(", ") + "." : "";
}
function detalii(r){
  var x = el("div", "detalii");
  var dt = r.detalii;
  if(dt.insigna){ var p = el("p"); p.appendChild(el("span", "insigna " + (dt.culoare || ""), dt.insigna)); x.appendChild(p); }
  if(dt.randuri.length){
    var t = el("table");
    dt.randuri.forEach(function(v){ var tr = el("tr"); tr.appendChild(el("th", null, v[0])); tr.appendChild(el("td", null, v[1])); t.appendChild(tr); });
    x.appendChild(t);
  }
  if(dt.descriere){ x.appendChild(el("p", "descriere", dt.descriere)); }
  var b = el("div", "butoane");
  r.actiuni.forEach(function(a){
    var bt = el("button", a.rosu ? "rosu" : (a.principal ? "principal" : null), a.text); bt.type = "button";
    bt.disabled = !D.opkg && ["instaleaza", "actualizeaza", "sterge", "fisier", "descarca"].indexOf(a.f) !== -1;
    bt.addEventListener("click", function(){ actiune(a); });
    b.appendChild(bt);
    if(a.f === "deschide" || a.f === "deschide-pachet"){
      var oglinda = el("button", null, "Deschide și arată aici"); oglinda.type = "button";
      oglinda.addEventListener("click", function(){ actiune(Object.assign({}, a, {f: "oglinda"})); }); b.appendChild(oglinda);
    }
  });
  x.appendChild(b);
  return x;
}
function arataFiltru(d, c){
  var f = d.filtru; if(!f){ return; }
  var b = el("div", "filtru"); b.setAttribute("role", "group"); b.setAttribute("aria-label", f.titlu);
  function lista(eticheta, alegeri, valoare, pune){
    var l = el("label", null, eticheta); var s = el("select");
    alegeri.forEach(function(a){ var o = el("option", null, a[1]); o.value = a[0]; if(a[0] === valoare){ o.selected = true; } s.appendChild(o); });
    s.addEventListener("change", function(){ pune(s.value); DESCHIS = ""; DOSARE = {}; citeste(true); });
    l.appendChild(s); b.appendChild(l);
  }
  lista(f.eticheta_feed, f.feeduri, f.feed, function(v){ FEED = v; });
  if(f.feluri.length){ lista(f.eticheta_fel, f.feluri, f.fel, function(v){ FEL = v; }); }
  b.appendChild(el("span", "nota", f.aratate));
  if(f.activ){ var t = el("button", null, f.text_tot); t.type = "button"; t.addEventListener("click", function(){ FEED = ""; FEL = ""; DESCHIS = ""; DOSARE = {}; citeste(true); }); b.appendChild(t); }
  c.appendChild(b);
}
function arataRanduri(d){
  var c = $("randuri"); c.textContent = "";
  arataFiltru(d, c);
  if(d.sortare_az){
    var label = el("label", "butoane", d.sortare_az.text + ": "), select = el("select");
    [false, true].forEach(function(da){
      var option = el("option", null, da ? d.sortare_az.da_text : d.sortare_az.nu);
      option.value = da ? "sortare-da" : "sortare-nu"; option.selected = da === d.sortare_az.da;
      select.appendChild(option);
    });
    select.addEventListener("change", function(){
      var q = new URLSearchParams(); q.set("pas", select.value); select.disabled = true;
      trimite("/api/extensions-order", q, false, function(rez){
        select.disabled = false;
        if(!rez || !rez.result){ select.value = d.sortare_az.da ? "sortare-da" : "sortare-nu"; }
      }, true);
    });
    label.appendChild(select); c.appendChild(label);
  }
  if(d.aspect){
    var bAspect = el("button", null, d.aspect.buton); bAspect.type = "button"; bAspect.id = "aspectExtensii";
    bAspect.addEventListener("click", function(){ var q = new URLSearchParams(); q.set("aspect", "comuta"); trimite("/api/extensions-aspect", q, false, null, true); });
    var bbAspect = el("div", "butoane"); bbAspect.appendChild(bAspect); c.appendChild(bbAspect);
  }
  if((d.fila === "actualizari" || d.fila === "instalate") && d.tot.length){
    var bt = el("button", "principal", "Actualizează toate"); bt.type = "button";
    bt.addEventListener("click", function(){ var q = new URLSearchParams(); q.set("tot", "1"); cuConfirmare("/api/extensions-update", q, dupa); });
    var bb = el("div", "butoane"); bb.appendChild(bt); c.appendChild(bb);
  }
  if(d.text_arata){
    var ba = el("button", null, d.text_arata); ba.type = "button";
    ba.addEventListener("click", function(){ var q = new URLSearchParams(); q.set("pas", "arata"); trimite("/api/extensions-order", q, false, null, true); });
    var bba = el("div", "butoane"); bba.appendChild(ba); c.appendChild(bba);
  }
  if(!d.randuri.length){
    d.gol.split("\n").forEach(function(t){ c.appendChild(el("p", "nota", t)); });
    return;
  }
  if(d.aspect && d.aspect.efectiv === "dale"){ arataDale(d, c); return; }
  var nrDosare = d.randuri.filter(function(r){ return r.fel === "dosar"; }).length;
  var implicit = nrDosare <= 1 || !!(d.filtru && d.filtru.activ), inchis = false;
  d.randuri.forEach(function(r){
    if(r.fel === "dosar"){
      var dd = DOSARE.hasOwnProperty(r.cheie) ? DOSARE[r.cheie] : implicit;
      inchis = !dd;
      var rd = el("div", "rand element dosar" + (dd ? " ales" : ""));
      rd.tabIndex = 0; rd.setAttribute("role", "button"); rd.setAttribute("aria-expanded", dd ? "true" : "false");
      if(r.descriere){ rd.title = r.descriere; }
      var sd = el("div", "stanga"); sd.appendChild(el("strong", "titlu", r.titlu)); sd.appendChild(el("span", "nota", r.subtitlu));
      var dr2 = el("div", "dreapta"); dr2.appendChild(el("span", "insigna" + (r.alte ? " chihlimbar" : ""), String(r.numar)));
      rd.appendChild(sd); rd.appendChild(dr2);
      function comutaDosar(){ DOSARE[r.cheie] = !dd; arata(D); }
      rd.addEventListener("click", comutaDosar);
      rd.addEventListener("keydown", function(e){ if(e.key === "Enter" || e.key === " "){ e.preventDefault(); comutaDosar(); } });
      c.appendChild(rd);
      return;
    }
    if(inchis){ return; }
    if(r.fel === "sectiune"){ c.appendChild(el("h3", "sectiune", r.titlu + " (" + r.numar + ")")); return; }
    var cheieSelectie = r.selectie || r.cheie, deschis = DESCHIS === cheieSelectie;
    var rnd = el("div", "rand element" + (deschis ? " ales" : ""));
    rnd.tabIndex = 0; rnd.setAttribute("role", "button"); rnd.setAttribute("aria-expanded", deschis ? "true" : "false");
    var st = el("div", "stanga"); st.appendChild(el("strong", "titlu", r.titlu));
    if(r.subtitlu){ st.appendChild(el("span", "nota", r.subtitlu)); }
    var dr = el("div", "dreapta");
    if(r.insigna){ dr.appendChild(el("span", "insigna " + r.culoare, r.insigna)); }
    if(r.mic){ dr.appendChild(el("span", "nota", r.mic)); }
    var continut = st;
    if(r.icoana){
      continut = el("div", "cu-icoana");
      var im = el("img", "icoana-extensie"); im.alt = ""; im.loading = "lazy"; im.src = adresa(r.icoana);
      im.addEventListener("error", function(){
        if(!im.dataset.rezerva){ im.dataset.rezerva = "1"; im.src = adresa(r.icoana + "&rezerva=1"); }
        else { im.hidden = true; }
      });
      continut.appendChild(im); continut.appendChild(st);
    }
    rnd.appendChild(continut); rnd.appendChild(dr);
    function comuta(){ DESCHIS = deschis ? "" : cheieSelectie; arata(D); }
    rnd.addEventListener("click", comuta);
    rnd.addEventListener("keydown", function(e){ if(e.key === "Enter" || e.key === " "){ e.preventDefault(); comuta(); } });
    c.appendChild(rnd);
    if(deschis){ c.appendChild(detalii(r)); }
  });
}
// DAL0912A: fila Instalate ca dale (aceeasi setare ca pe televizor): pictograma si numele; un clic deschide detaliile
// sub grila, cu aceleasi butoane ca randul din lista. Titlurile de sectiune nu devin dale (starea e pe insigna).
function arataDale(d, c){
  var g = el("div", "grila-dale"), deschisR = null;
  d.randuri.forEach(function(r){
    if(r.fel === "sectiune" || r.fel === "dosar"){ return; }
    var cheieSelectie = r.selectie || r.cheie, deschis = DESCHIS === cheieSelectie;
    if(deschis){ deschisR = r; }
    var t = el("div", "dala" + (deschis ? " ales" : ""));
    t.tabIndex = 0; t.setAttribute("role", "button"); t.setAttribute("aria-expanded", deschis ? "true" : "false");
    t.title = r.titlu + (r.subtitlu ? " · " + r.subtitlu : "");
    if(r.icoana){
      var im = el("img", "icoana-dala"); im.alt = ""; im.loading = "lazy"; im.src = adresa(r.icoana);
      im.addEventListener("error", function(){ if(!im.dataset.rezerva){ im.dataset.rezerva = "1"; im.src = adresa(r.icoana + "&rezerva=1"); } else { im.hidden = true; } });
      t.appendChild(im);
    }
    t.appendChild(el("strong", "titlu", r.titlu));
    if(r.insigna){ t.appendChild(el("span", "insigna " + r.culoare, r.insigna)); }
    function comuta(){ DESCHIS = deschis ? "" : cheieSelectie; arata(D); }
    t.addEventListener("click", comuta);
    t.addEventListener("keydown", function(e){ if(e.key === "Enter" || e.key === " "){ e.preventDefault(); comuta(); } });
    g.appendChild(t);
  });
  c.appendChild(g);
  if(deschisR){ var h = el("h3", null, deschisR.titlu); c.appendChild(h); c.appendChild(detalii(deschisR)); }
}
function arata(d){ arataStare(d); arataLucrarea(d); arataSursa(d); arataFile(d); arataFisiere(d); arataRanduri(d); REDAT = DESCHIS; }
function actiune(a){
  var q = new URLSearchParams();
  if(a.f === "instaleaza" || a.f === "actualizeaza" || a.f === "sterge"){ q.set("pachet", a.pachet); cuConfirmare(({"instaleaza":"/api/extensions-install","actualizeaza":"/api/extensions-update","sterge":"/api/extensions-delete"})[a.f], q, dupa); }
  else if(a.f === "ipk-local"){ $("instaleazaIpk").click(); }
  else if(a.f === "fisier"){ q.set("cale", a.cale); cuConfirmare("/api/extensions-file", q, dupa); }
  else if(a.f === "sterge-copia"){ q.set("cale", a.cale); DESCHIS = ""; trimite("/api/extensions-delete-copy", q); }
  else if(a.f === "reporneste"){ if(a.pachet){ q.set("pachet", a.pachet); } cuConfirmare("/api/extensions-restart", q, dupaRepornire); }
  else if(a.f === "sursa-sterge"){ q.set("nume", a.nume); cuConfirmare("/api/extensions-source-delete", q, dupa); }
  else if(a.f === "deschide"){ q.set("plugin", String(a.plugin)); q.set("nume", a.nume); trimite("/api/extensions-open", q); }
  else if(a.f === "deschide-pachet"){ q.set("pachet", a.pachet); trimite("/api/extensions-open", q); }
  else if(a.f === "oglinda"){
    if(a.pachet){ q.set("pachet", a.pachet); }else{ q.set("plugin", String(a.plugin)); q.set("nume", a.nume); }
    trimite("/api/extensions-open", q, false, function(d){ if(d && d.result){ location.href = adresa("/settings?deschis=1"); } });
  }
  else if(a.f === "ordine"){ q.set("pas", a.pas); q.set("id", a.id); if(a.pas === "ascunde"){ DESCHIS = ""; } trimite("/api/extensions-order", q, false, null, true); }
  else if(a.f === "pagina"){ location.href = a.href; }
  else if(a.f === "descarca"){ LISTA_CERUTA = true; trimite("/api/extensions-download-list", q); }
  else if(a.f === "sursa"){ q.set("pachet", a.pachet); SURSA = a.pachet; trimite("/api/extensions-source-find", q); }
  else if(a.f === "pluginsurse"){ $("cauta").value = a.nume; CAUTA = a.nume; FILA = "cautare"; DESCHIS = ""; citeste(true); }
  else if(a.f === "adauga"){ $("formSursa").classList.remove("ascuns"); $("formSursa").scrollIntoView({block: "center"}); $("sursaNume").focus(); }
}
function dupaRepornire(d){ if(d && d.result){ setTimeout(function(){ location.reload(); }, 20000); } else { citeste(); } }
$("adaugaFeed").addEventListener("click", function(){ $("formSursa").classList.remove("ascuns"); $("formSursa").scrollIntoView({block: "center"}); });
$("surseFeed").addEventListener("click", function(){ FILA = FILA === "surse" ? "instalate" : "surse"; DESCHIS = ""; $("formSursa").classList.add("ascuns"); citeste(true); });
$("descarca").addEventListener("click", function(){ LISTA_CERUTA = true; trimite("/api/extensions-download-list", new URLSearchParams()); });
$("toate").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("tot", "1"); cuConfirmare("/api/extensions-update", q, dupa); });
$("reporneste").addEventListener("click", function(){ cuConfirmare("/api/extensions-restart", new URLSearchParams(), dupaRepornire); });
$("lucrareReporneste").addEventListener("click", function(){ cuConfirmare("/api/extensions-restart", new URLSearchParams(), dupaRepornire); });
$("lucrareInlocuitor").addEventListener("click", function(){ var n = $("lucrareInlocuitor").dataset.pachet; if(n){ instaleazaInlocuitor(n); } });
$("lucrareSterge").addEventListener("click", function(){ var n = this.dataset.pachet; if(n){ actiune({f:"sterge", pachet:n}); } });
$("inlocuitor").addEventListener("click", function(){ if(INLOCUITOR){ instaleazaInlocuitor(INLOCUITOR); } });
$("imagine").addEventListener("click", function(){ if(IMAGINE){ location.href = IMAGINE; } });
$("opreste").addEventListener("click", function(){ cuConfirmare("/api/extensions-stop", new URLSearchParams(), dupa); });
$("sursaOpreste").addEventListener("click", function(){ trimite("/api/extensions-source-stop", new URLSearchParams()); });
$("cautaFisiere").addEventListener("click", function(){ trimite("/api/extensions-search-files", new URLSearchParams()); });
$("cautaMai").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("pas", "mai"); trimite("/api/extensions-search-files", q); });
$("cautaRetea").addEventListener("click", function(){ var q = new URLSearchParams(); q.set("retea", "1"); trimite("/api/extensions-search-files", q); });
$("ipkFisier").addEventListener("change", function(){
  var camp = this, f = camp.files && camp.files[0];
  if(!f || URCA){ return; }
  if(!/\.ipk$/i.test(f.name)){ mesaj("Alege un fișier cu extensia .ipk.", true); camp.value = ""; return; }
  if(!f.size || f.size > (D && D.max_ipk || 16777216)){ mesaj("Fișierul .ipk trebuie să aibă între 1 octet și 16 MiB.", true); camp.value = ""; return; }
  URCA = true; camp.disabled = true; mesaj("Se încarcă fișierul...");
  var antete = {"Content-Type": "application/octet-stream"};
  if(CFG.csrf){ antete["X-HDS-CSRF"] = CFG.csrf; }
  fetch(adresa("/api/extensions-upload?nume=" + encodeURIComponent(f.name)), {method: "POST", body: f, cache: "no-store", credentials: "same-origin", headers: antete})
    .then(function(r){
      if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
      if(r.status === 413){ return {result: false, message: "Fișierul .ipk trebuie să aibă între 1 octet și 16 MiB."}; }
      return r.json();
    }).then(function(d){
      mesaj(d.message, !d.result);
      if(d.result){ URCAT = d.cale; FILA = "fisiere"; DESCHIS = ""; }
      return citeste(true);
    }).catch(nimicNuRaspunde).then(function(){ URCA = false; camp.disabled = false; camp.value = ""; });
});
$("formCauta").addEventListener("submit", function(e){
  e.preventDefault();
  var t = $("cauta").value.trim();
  if(!t){ iesiDinCautare(); return; }
  if(!CAUTA){ FILA_DINAINTE = FILA; }
  CAUTA = t; FILA = "cautare"; DESCHIS = ""; citeste(true);
});
function iesiDinCautare(){ CAUTA = ""; $("cauta").value = ""; FILA = FILA_DINAINTE; DESCHIS = ""; citeste(true); }
$("iesi").addEventListener("click", iesiDinCautare);
$("sursaAdauga").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("nume", $("sursaNume").value); q.set("adresa", $("sursaAdresa").value.trim());
  cuConfirmare("/api/extensions-source-add", q, function(d){ if(d.result && !d.confirmare){ $("formSursa").classList.add("ascuns"); } citeste(true); });
});
$("sursaRenunta").addEventListener("click", function(){ $("formSursa").classList.add("ascuns"); });
$("legaturaActualizari").href = adresa("/updates");
citeste();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Browse folders"),
		N_("Setările deschise pe televizor"),
		N_("Instalează fișiere .ipk"),
		N_("Repară imaginea"),
		N_("Plugins"),
		N_("Extensiile de pe receptor și din feeduri. Fișierele .ipk de pe stick, disc, din /tmp sau din rețea. "
			"Actualizările imaginii sunt în pagina <a href=\"/updates\" "
			"id=\"legaturaActualizari\">Actualizare software</a>."),
		N_("Se citește lista..."),
		N_("Lista extensiilor"),
		N_("Lista"),
		N_("Descarcă lista"),
		N_("Repornește interfața"),
		N_("Oprește instalarea"),
		N_("Caută"),
		N_("Înapoi"),
		N_("Fișiere .ipk"),
		N_("Încarcă un fișier .ipk din browser"),
		N_("Cel mult 16 MiB. Fișierul se salvează în /tmp și apare în lista de mai jos."),
		N_("Caută din nou"),
		N_("Caută și în rețea"),
		N_("Extension sources"),
		N_("Adaugă feed"),
		N_("Numele feedului (litere mici, cifre și -)"),
		N_("Adresa (http:// sau https://)"),
		N_("Extensiile din el apar apoi în file, cu numele feedului. Nu sunt verificate de HD Satelit."),
		N_("Adaugă"),
		N_("Renunță"),
		N_("Aceleași extensii și acțiuni sunt pe televizor, în __DRUM_MENIU__."),
		N_("File"),
		N_("Caută o extensie după nume"),
	),
	"js": (
		N_("Reading folder..."), N_("Choose a disk"), N_("Back"),
		N_(" · Only the first 2000 entries and 300 IPK files are shown."),
		N_("Deschide și arată aici"),
		N_("Se citește lista..."),
		N_("Receptorul nu a putut citi lista."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("· se descarcă acum"),
		N_("Extensiile noi apar după repornirea interfeței."),
		N_("Instalarea extensiilor nu este disponibilă în această imagine."),
		N_("Ultima descărcare ("),
		N_("Extensii care nu au putut porni"),
		N_("Pornește"),
		N_("Nu mai răspunde de un minut."),
		N_("Se caută fișiere .ipk pe stick, pe disc și în /tmp."),
		N_("Fișiere .ipk de pe stick, de pe disc și din /tmp"),
		N_("și din rețea"),
		N_(", cele mai noi"),
		N_("Se caută în rețea; lista se poate folosi între timp."),
		N_("găsite în rețea."),
		N_("Niciun fișier .ipk în rețea."),
		N_("Un loc răspunde greu."),
		N_("Caută din nou în rețea"),
		N_("Caută și în rețea"),
		N_("Dosarele de rețea (un calculator sau un NAS) nu se caută singure, pot răspunde greu:"),
		N_("Actualizează toate"),
		N_("Alege un fișier cu extensia .ipk."),
		N_("Fișierul .ipk trebuie să aibă între 1 octet și 16 MiB."),
		N_("Se încarcă fișierul..."),
		# 0.7.4 (h2 batch of translations): template texts missing from the list
		N_("· serverul principal nu răspunde, se descarcă de pe serverul de rezervă"),
		N_("browser deconectat"),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
