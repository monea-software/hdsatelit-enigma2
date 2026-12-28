# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAdaptariPluginuri.py: adaptations related to a specific external plugin, called by Components/PluginComponent.py only after that
# plugin is imported (0.8.0). If the plugin is not installed, nothing happens: the module is not even imported.
#
# Skin FullHDGlass (author's package, its settings plugin Plugins/Extensions/setupGlass17): on images it does not recognize,
# its four settings overwrite image files (Screens/Menu.py replaced by its menu for icon menu type, Screens/ChannelSelection.py
# for "2xOK", /usr/share/enigma2/encoding.conf for "user encoding", Screens/ServiceScan.py for the "long list" in search).
# On OE-Alliance images supported by the author, the same functions return False and disable the setting. We do the
# same here: image files remain the image's, the skin and the rest of its settings remain unchanged. Skin
# functions are searched by name; if a new version renames them, the log states what is missing.
#
# Imports nothing from enigma2 at load time (PC tests).

ETICHETA = "[HdsAdaptariPluginuri]"


def _firE2iPlayer(modul):
	"""Older conversions changed callers of isAlive, but not the plugin's own task class."""
	task = getattr(modul, "AsyncCall", None)
	if isinstance(task, type) and not hasattr(task, "is_alive") and callable(getattr(task, "isAlive", None)):
		task.is_alive = task.isAlive


def cadruE2iPlayer(element):
	"""Keep the visible part of playlist labels inside the window before scaling, without editing cached XML."""
	import copy
	try:
		width, height = map(int, element.get("size", "").split(","))
	except ValueError:
		return element
	result = element
	for index, child in enumerate(element):
		if child.tag not in ("widget", "ePixmap", "eLabel"):
			continue
		try:
			x, y = map(int, child.get("position", "").split(","))
			w, h = map(int, child.get("size", "").split(","))
		except ValueError:
			continue
		if not (0 <= x < width and 0 <= y < height and w > 0 and h > 0):
			continue
		if x + w > width or y + h > height:
			if result is element:
				result = copy.deepcopy(element)
			result[index].set("size", "%d,%d" % (min(w, width - x), min(h, height - y)))
	return result


def pregatesteE2iPlayer(path):
	"""List of optional skins can be empty; extension files remain original."""
	import os
	import sys
	# A directory restored by an installer can retain its previous mtime. Refresh
	# only this plugin's finders so new .py files take precedence over old bytecode.
	from importlib.machinery import FileFinder
	for folder in (path, os.path.join(path, "components")):
		finder = sys.path_importer_cache.get(folder)
		if isinstance(finder, FileFinder):
			finder.invalidate_caches()
		elif finder is None:
			sys.path_importer_cache.pop(folder, None)
	cale = os.path.join(path, "skins")
	try:
		os.mkdir(cale)
	except FileExistsError:
		if not os.path.isdir(cale):
			raise
	else:
		_jurnal("E2iPlayer", "dosarul temelor optionale a fost pregatit: %s" % cale)

# Function name from skin plugin -> setting it turns off (None: no setting), as skin branch for supported images.
FULLHDGLASS_FARA_RESCRIERI = (
	("setMenuPyo", None),        # Screens/Menu.py
	("chnlSelPatch", 62),        # Screens/ChannelSelection.py
	("setEncodingUser", 59),     # /usr/share/enigma2/encoding.conf
	("chckFifo", 67),            # Screens/ServiceScan.py
)


_BIBLIOTECI_NATIVE = {}


def favoriteMeteoOcteti(date):
	"""List received by support is written in file's binary format, protocol 5."""
	import ast
	import io
	import pickle
	if date.startswith(b'\x80'):
		lista = pickle.loads(date)
	else:
		lista = ast.literal_eval(date.decode('utf-8'))
	if not isinstance(lista, list):
		raise ValueError('favoritele meteo trebuie sa fie o lista')
	flux = io.BytesIO()
	pickle.dump(lista, flux, protocol=5)
	return flux.getvalue()


def _orasFavoritMeteo():
	"""Resolve the configured town offline. The plugin expects longitude first."""
	from Components import HdsLocul
	settings = HdsLocul.initConfig()
	city = HdsLocul.nfc(settings.oras.value.strip())
	country = settings.tara.value.strip().upper()
	if not city:
		return None
	coords = HdsLocul.gasesteOras(country, city) if country else None
	if coords is None:
		coords = HdsLocul.locul()
	if not country and coords in (None, (0, 0)):
		# Older settings can contain just the town. Never guess between namesakes.
		matches = ((code, lat, lon) for code, name, lat, lon in HdsLocul.toateOrasele() if name == city)
		match = next(matches, None)
		if match is None or next(matches, None) is not None:
			return None
		country, lat, lon = match
		coords = (lat, lon)
	if coords in (None, (0, 0)):
		return None
	lat, lon = coords
	if abs(lat) > HdsLocul.LAT_MAX or abs(lon) > HdsLocul.LON_MAX:
		return None
	return (city + ", " + country if country else city, lon / 1000.0, lat / 1000.0)


_DEFAULT_WEATHER = ("Hamburg, DE", 10.00065, 53.55034)


def _initializareFavoriteMeteo(cale):
	"""Seed a first choice once, independently of live location tracking."""
	import pickle
	try:
		from Components.config import config
		from Tools.IO import saveFile
		# The plugin may not have registered its config subsection yet.
		if config.content.stored_values.get("plugins", {}).get("OAWeather", {}).get("weatherlocation"):
			return False
		city = _orasFavoritMeteo()
		if not city or city[0] in ("Hamburg", "Hamburg, DE"):
			return False
		saveFile(cale, pickle.dumps([city], protocol=5))
		return True
	except (ImportError, AttributeError, KeyError, TypeError, ValueError, OSError) as error:
		_jurnal("OAWeather", type(error).__name__)
		return False


def pregatesteFavoriteMeteo(cale="/etc/enigma2/oaweather_fav.dat"):
	"""Keep custom lists intact and back up unreadable data before recovery."""
	import os
	import pickle
	import tempfile
	try:
		with open(cale, 'rb') as flux:
			lista = pickle.load(flux)
	except FileNotFoundError:
		return _initializareFavoriteMeteo(cale)
	except (pickle.UnpicklingError, EOFError, ValueError, UnicodeError, AttributeError, ImportError):
		lista = None
	if isinstance(lista, list):
		if lista == [_DEFAULT_WEATHER]:
			return _initializareFavoriteMeteo(cale)
		return False
	fd, copie = tempfile.mkstemp(prefix='oaweather_fav.hds-invalid-', dir=os.path.dirname(cale))
	os.close(fd)
	try:
		os.replace(cale, copie)
	except BaseException:
		os.unlink(copie)
		raise
	print('[HdsAdaptariPluginuri] favorite meteo invalide pastrate in %s; se reface lista implicita' % copie)
	_initializareFavoriteMeteo(cale)
	return True


def completeazaFavoriteMeteo(plugin):
	"""Finish first setup if the IP result arrived after the plugin's import."""
	import pickle
	import sys
	try:
		from Components import HdsLocul
		from Components.config import config
		from Tools.IO import saveFile
		helper = plugin.weatherhelper
		handler = plugin.weatherhandler
		selection = config.plugins.OAWeather.weatherlocation

		def untouched():
			return (sys.modules.get("Plugins.Extensions.OAWeather.plugin") is plugin
				and helper.favoriteList == [_DEFAULT_WEATHER] and not selection.saved_value
				and selection.value == _DEFAULT_WEATHER and handler.getCurrLocation() == _DEFAULT_WEATHER)

		if not untouched():
			return
		settings = HdsLocul.initConfig()
		name = HdsLocul.nfc(settings.oras.value.strip())
		country = settings.tara.value.strip().upper()
		if not name:
			return

		def apply(city):
			# A user may have picked a different favourite during the lookup.
			if not city or city[0] in ("Hamburg", "Hamburg, DE") or not untouched():
				return
			try:
				# Check the exact factory file without deserializing a second time.
				defaults = [pickle.dumps([_DEFAULT_WEATHER], protocol=p) for p in (4, 5)]
				with open(helper.favoritefile, "rb") as stream:
					if stream.read(max(map(len, defaults)) + 1) not in defaults:
						return
				saveFile(helper.favoritefile, pickle.dumps([city], protocol=5))
				helper.setFavoriteList([city])
				selection.setChoices([(city, city[0])])
				selection.save()
				handler.reset(newLocation=city)
			except Exception as error:
				_jurnal("OAWeather", type(error).__name__)

		city = _orasFavoritMeteo()
		if city:
			apply(city)
		elif (2 <= len(name) <= 80 and len(country) == 2 and country.isascii() and country.isalpha()
				and not settings.stabilit.value and getattr(helper, "_hds_search", None) != (name, country)):
			from Tools.Weatherinfo import Weatherinfo

			def found(result):
				if (not settings.stabilit.value and name == HdsLocul.nfc(settings.oras.value.strip())
						and country == settings.tara.value.strip().upper()):
					apply(result)

			helper._hds_search = (name, country)
			Weatherinfo().request_unique_city(name, country, found)
	except Exception as error:
		_jurnal("OAWeather", type(error).__name__)


def _pregatesteIPaudio(path):
	"""Module for FFmpeg 9 uses swr_convert without DT_NEEDED for resampler."""
	if not path:
		return
	import ctypes
	import os
	from Components.HdsAltPython import legaturi, versiuneLib, ACUM
	date = legaturi(os.path.join(path, "_eIPaudioPro.so")) or {}
	cerute = date.get("needed") or []
	if not all(n in cerute for n in ("libavcodec.so.63", "libavformat.so.63")):
		return
	if any(versiuneLib(n) not in (None, ACUM) for n in cerute):
		return
	biblioteca = "libswresample.so.7"
	if biblioteca not in cerute and biblioteca not in _BIBLIOTECI_NATIVE:
		try:
			_BIBLIOTECI_NATIVE[biblioteca] = ctypes.CDLL(biblioteca, mode=ctypes.RTLD_GLOBAL)
		except OSError as eroare:
			# Loader can request library from feed on same path as any missing DT_NEEDED.
			raise ImportError(str(eroare)) from eroare


def importaCompatibil(categorie, nume, importa, path=None):
	"""Apply compatibility only while importing the selected plugin."""
	if (categorie, nume) == ("Extensions", "MyTranslator"):
		return _importaMyTranslator(importa)
	if (categorie, nume) == ("Extensions", "OAWeather"):
		from sys import modules
		if "Plugins.Extensions.OAWeather.plugin" not in modules:
			pregatesteFavoriteMeteo()
		plugin = importa()
		if hasattr(plugin, "weatherhandler"):
			completeazaFavoriteMeteo(plugin)
		return plugin
	if (categorie, nume) == ("Extensions", "JediEPGXtream"):
		_pregatesteCitireaListelor()
		return importa()
	if (categorie, nume) == ("Extensions", "IPAudio"):
		from sys import modules
		web = modules.get("Plugins.Extensions.HdsWebControl.plugin")
		cedeaza = getattr(web, "cedeazaPortRezerva", None)
		if callable(cedeaza):
			cedeaza()
		return importa()
	if (categorie, nume) == ("Extensions", "E2m3u2bouquet"):
		return _importaBranding(importa)
	if categorie == "Extensions" and nume in ("NGsetting", "MovieBrowser"):
		return _importaStructura(nume, importa)
	if (categorie, nume) == ("Extensions", "TiviMateE2"):
		tivimate(None)
		return importa()
	if (categorie, nume) == ("Extensions", "IPaudioPro"):
		_pregatesteIPaudio(path)
		try:
			from Components.HdsIPAudio import importaLista
			importaLista()
		except Exception as eroare:
			# A broken or read-only user upload must not prevent plugin discovery.
			print(ETICHETA, "IPAudioPro playlist:", type(eroare).__name__)
		return importa()
	if (categorie, nume) != ("Extensions", "s4aUpdater"):
		return importa()
	import builtins
	import importlib.machinery
	import os
	import sys
	import types

	class OsLocal(types.ModuleType):
		def __getattr__(self, nume):
			return getattr(os, nume)

		def symlink(self, sursa, tinta, *args, **kwargs):
			try:
				return os.symlink(sursa, tinta, *args, **kwargs)
			except FileExistsError:
				# Another target, a normal file or a path relative to dir_fd remains an error.
				if kwargs.get("dir_fd") is not None or not os.path.islink(tinta) or os.readlink(tinta) != sursa:
					raise
				return None

	os_local = OsLocal("os")

	def import_local(nume, globals=None, locals=None, fromlist=(), level=0):
		if level == 0 and (nume == "os" or nume.startswith("os.")):
			rez = builtins.__import__(nume, globals, locals, fromlist, level)
			return os_local if rez is os else rez
		return builtins.__import__(nume, globals, locals, fromlist, level)

	class Incarcator:
		def __init__(self, original):
			self.original = original
		def create_module(self, spec):
			f = getattr(self.original, "create_module", None)
			return f(spec) if f is not None else None
		def exec_module(self, modul):
			modul.__builtins__ = dict(vars(builtins), __import__=import_local)
			return self.original.exec_module(modul)
		def __getattr__(self, nume):
			return getattr(self.original, nume)

	prefix = "Plugins.Extensions.s4aUpdater"
	class Cautator:
		def find_spec(self, fullname, path=None, target=None):
			if fullname != prefix and not fullname.startswith(prefix + "."):
				return None
			spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
			if spec is not None and isinstance(spec.loader, (importlib.machinery.SourceFileLoader,
					importlib.machinery.SourcelessFileLoader)):
				spec.loader = Incarcator(spec.loader)
			return spec

	cautator = Cautator()
	sys.meta_path.insert(0, cautator)
	try:
		return importa()
	finally:
		sys.meta_path.remove(cautator)


_STRUCTURI_VERIFICATE = {
	"Plugins.Extensions.NGsetting.Moduli.Select": "1405ae4839d4e2c5beb493a5c6d18b1283ed3ac3bd7f832b5ee5a114ca488235",
	"Plugins.Extensions.MovieBrowser.movie_config": "50d12cf47c79f43ba97a520923b178aa0d625fd216e8b5d26c409098769891b7",
}


def _limbiMyTranslator():
	"""Complete the six names requested by the compiled plugin without editing its module."""
	from importlib import import_module
	nume = "Plugins.Extensions.MyTranslator.langmap"
	try:
		sursa = vars(import_module(nume))
	except ModuleNotFoundError as exc:
		if exc.name != nume:
			raise
		sursa = {}
	date = {k: sursa[k] for k in _CAMPURI_LANGMAP if k in sursa}
	if len(date) == len(_CAMPURI_LANGMAP):
		return date

	# Some builds ship only the DVB and OCR mappings. Others omit the sibling entirely.
	from Components.HdsLimbiTraducere import LIMBI_TINTA
	from Components.HdsOcrSubtitrari import LIMBA_MODEL
	dvb = dict(LIMBA_MODEL, id="ind")
	dvb.update(date.get("DVB_TO_TESS", {}))
	ocr = {dvb[cod]: cod for cod, _ in LIMBI_TINTA if cod in dvb}
	ocr.update(date.get("OCR_TO_TRANS", {}))
	blocate = date.setdefault("BLOCKED_LANGS", set())
	limbi = dict(LIMBI_TINTA)
	harta = date.setdefault("LANGMAP", {model: (limbi.get(cod, cod), cod) for model, cod in ocr.items()
		if model not in blocate and cod not in blocate})
	date["DVB_TO_TESS"] = dvb
	date["OCR_TO_TRANS"] = ocr
	if "ocr_choices" not in date:
		date["ocr_choices"] = [(model, nume) for model, (nume, cod) in harta.items()]
	if "translate_choices" not in date:
		date["translate_choices"] = list({cod: nume for nume, cod in harta.values()}.items())
	return date


_CAMPURI_LANGMAP = ("LANGMAP", "BLOCKED_LANGS", "DVB_TO_TESS", "OCR_TO_TRANS", "ocr_choices", "translate_choices")


def _importaMyTranslator(importa):
	"""Resolve both absolute imports at startup without exposing the plugin directory on sys.path."""
	import sys
	from types import ModuleType
	if "Plugins.Extensions.MyTranslator.plugin" in sys.modules:
		return importa()
	alias = ModuleType("langmap")
	def atribut(nume):
		if nume not in _CAMPURI_LANGMAP:
			raise AttributeError(nume)
		vars(alias).update(_limbiMyTranslator())
		return vars(alias)[nume]
	alias.__getattr__ = atribut
	lipsa = object()
	vechi = sys.modules.get("langmap", lipsa)
	sys.modules["langmap"] = alias
	try:
		return importa()
	finally:
		del alias.__getattr__
		if vechi is lipsa:
			sys.modules.pop("langmap", None)
		else:
			sys.modules["langmap"] = vechi


def _importaBranding(importa):
	"""Missing identity module of extension uses real image data."""
	from importlib.machinery import ModuleSpec
	import sys
	nume = "Plugins.Extensions.E2m3u2bouquet.modules.branding"
	class Branding:
		def find_spec(self, fullname, path=None, target=None):
			return ModuleSpec(fullname, self) if fullname == nume else None
		def create_module(self, spec):
			return None
		def exec_module(self, modul):
			import boxbranding
			modul.__all__ = tuple(n for n, v in vars(boxbranding).items() if n.startswith("get") and callable(v))
			for atribut in modul.__all__:
				setattr(modul, atribut, getattr(boxbranding, atribut))
			modul.__getattr__ = lambda atribut: getattr(boxbranding, atribut)
	# Normal loaders and real extension file have priority.
	cautator = Branding()
	sys.meta_path.append(cautator)
	try:
		return importa()
	finally:
		if cautator in sys.meta_path:
			sys.meta_path.remove(cautator)


def _importaStructura(nume, importa):
	"""Memory compatibility only for versions with verified structure."""
	import ast
	import hashlib
	from importlib import machinery, util
	import sys
	ales = "Plugins.Extensions.%s.%s" % (nume, "Moduli.Select" if nume == "NGsetting" else "movie_config")
	class Incarcator:
		def __init__(self, original):
			self.original = original
		def create_module(self, spec):
			return self.original.create_module(spec)
		def exec_module(self, modul):
			date = self.original.get_data(modul.__spec__.origin)
			verificat = hashlib.sha256(date).hexdigest() == _STRUCTURI_VERIFICATE[ales]
			if nume == "MovieBrowser" and verificat:
				text = util.decode_source(date)
				try:
					compile(text, modul.__spec__.origin, "exec", dont_inherit=True)
				except SyntaxError as exc:
					randuri = text.splitlines(keepends=True)
					rand = randuri[exc.lineno - 1].rstrip("\r\n")
					if not rand.endswith(".."):
						raise
					randuri[exc.lineno - 1] = rand[:-2] + "\n"
					text = "".join(randuri)
					ast.parse(text, filename=modul.__spec__.origin)
				exec(compile(text, modul.__spec__.origin, "exec", dont_inherit=True), modul.__dict__)
				return
			self.original.exec_module(modul)
			if nume == "NGsetting" and verificat and not hasattr(modul, "MenuSelectV"):
				clasa = getattr(modul, "MenuSelect", None)
				if isinstance(clasa, type):
					modul.MenuSelectV = clasa
		def __getattr__(self, atribut):
			return getattr(self.original, atribut)
	class Cautator:
		def find_spec(self, fullname, path=None, target=None):
			if fullname != ales:
				return None
			spec = machinery.PathFinder.find_spec(fullname, path, target)
			if spec is not None and isinstance(spec.loader, machinery.SourceFileLoader):
				spec.loader = Incarcator(spec.loader)
			return spec
	cautator = Cautator()
	sys.meta_path.insert(0, cautator)
	try:
		return importa()
	finally:
		sys.meta_path.remove(cautator)


def _jurnal(*text):
	print(ETICHETA, *text)


def _codecsListe(original, dosar="/etc/enigma2"):
	"""Image reader for old lists: valid UTF-8 remains identical, old bytes are Latin-1.

		Channel list reading only. Files, writing and global codecs remain identical.
	"""
	import codecs
	import os
	import types

	def octetiVechi(eroare):
		if not isinstance(eroare, UnicodeDecodeError):
			raise eroare
		return eroare.object[eroare.start:eroare.end].decode("latin-1"), eroare.end
	codecs.register_error("hds_liste_mostenite", octetiVechi)

	class CodecsListe(types.ModuleType):
		def __getattr__(self, nume):
			return getattr(original, nume)

		def open(self, filename, mode="r", encoding=None, errors="strict", buffering=-1):
			try:
				cale = os.path.abspath(os.fsdecode(filename))
				nume = os.path.basename(cale)
				lista = os.path.dirname(cale) == os.path.abspath(dosar) and (
					nume in ("bouquets.tv", "bouquets.radio") or
					nume.startswith("userbouquet.") and nume.endswith((".tv", ".radio")))
			except (TypeError, ValueError):
				lista = False
			if lista and mode in ("r", "rt", "rb") and errors == "strict" and encoding is not None \
					and codecs.lookup(encoding).name == "utf-8":
				errors = "hds_liste_mostenite"
			return original.open(filename, mode, encoding, errors, buffering)
	return CodecsListe("codecs")


def _pregatesteCitireaListelor():
	"""Local reader only on extension page import, including if page is imported lazily."""
	import builtins
	import codecs
	import sys
	if any(getattr(c, "hdsCititorListe", False) for c in sys.meta_path):
		return
	local = _codecsListe(codecs)
	def importLocal(nume, globals=None, locals=None, fromlist=(), level=0):
		rezultat = builtins.__import__(nume, globals, locals, fromlist, level)
		return local if level == 0 and nume == "codecs" and rezultat is codecs else rezultat

	class Incarcator:
		def __init__(self, original):
			self.original = original
		def create_module(self, spec):
			creeaza = getattr(self.original, "create_module", None)
			return creeaza(spec) if creeaza is not None else None
		def exec_module(self, modul):
			modul.__builtins__ = dict(vars(builtins), __import__=importLocal)
			self.original.exec_module(modul)
		def __getattr__(self, nume):
			return getattr(self.original, nume)
	class CititorListe:
		hdsCititorListe = True
		_caut = False
		def find_spec(self, fullname, path=None, target=None):
			if fullname != "Plugins.Extensions.JediEPGXtream.main" or self._caut:
				return None
			self._caut = True
			try:
				spec = None
				for cautator in tuple(sys.meta_path):
					if cautator is self:
						continue
					cauta = getattr(cautator, "find_spec", None)
					if cauta is not None:
						spec = cauta(fullname, path, target)
						if spec is not None:
							break
			finally:
				self._caut = False
			if spec is not None and (spec.origin or "").endswith((".py", ".pyc", ".pyo")) \
					and callable(getattr(spec.loader, "exec_module", None)):
				spec.loader = Incarcator(spec.loader)
			return spec
	sys.meta_path.insert(0, CititorListe())


def _stinge(modul, numar):
	"""Setting config.plugins.setupGlass17.par<number> set to False and saved, as in skin. Do not throw."""
	try:
		from Components.config import config, configfile
		setare = getattr(config.plugins.setupGlass17, "par%d" % numar)
		if setare.value:
			setare.value = False
			setare.save()
			configfile.save()
	except Exception as exc:
		_jurnal("setupGlass17: setarea par%d:" % numar, exc)


def _inerta(modul, nume, numar):
	def faraRescriere(*args, **kwargs):
		_jurnal("setupGlass17: %s oprita (fisierul imaginii ramane neschimbat)" % nume)
		if numar is not None:
			_stinge(modul, numar)
		return False
	faraRescriere.hdsInerta = True
	faraRescriere.__name__ = nume
	return faraRescriere


def fullhdglass(modul):
	"""FullHDGlass skin settings plugin: functions that overwrite image files become inert. Returns list of names missing
	from module (empty: all found). Do not throw."""
	lipsa = []
	for nume, numar in FULLHDGLASS_FARA_RESCRIERI:
		f = getattr(modul, nume, None)
		if not callable(f):
			lipsa.append(nume)
			continue
		if getattr(f, "hdsInerta", False):
			continue
		try:
			setattr(modul, nume, _inerta(modul, nume, numar))
		except Exception as exc:
			_jurnal("setupGlass17:", nume, exc)
			lipsa.append(nume)
	# "2xOK" no longer offered in its settings screen, as on supported images.
	if hasattr(modul, "E2OK"):
		try:
			modul.E2OK = False
		except Exception:
			pass
	if lipsa:
		_jurnal("setupGlass17: ATENTIE, nu gasesc %s: o versiune noua a temei poate rescrie fisiere ale imaginii" % ", ".join(lipsa))
	else:
		_jurnal("setupGlass17: setarile care rescriu fisiere ale imaginii sunt inerte")
	return lipsa


# s4aUpdater (channel lists and OSCam, brought by AIO Panel; AS169 and AS172, ndairou, SF8008, 24.11.2026): autostart()
# opens s4aUpdaterBoot screen at session start, which has no skin, no ActionMap and never closes; stays invisible over
# InfoBar and takes all keys (MENU, EXIT no longer work). Its job is only to run the start command from main.cfg (first line
# "S:...:...:command"). Here autostart does the same without screen; command runs as in plugin (os.system, on the spot).
S4A_SEPARATOR = ":"


def _s4aComandaPornire(modul):
	"""Start command from <pluginpath>/main.cfg, as s4aUpdaterBoot.__init__; None if first line is not "S"."""
	import os
	cale = getattr(modul, "pluginpath", None)
	if not cale:
		return None
	separator = getattr(modul, "splitchar", S4A_SEPARATOR) or S4A_SEPARATOR
	try:
		with open(os.path.join(cale, "main.cfg"), "r") as f:
			rand = f.readline()
	except (IOError, OSError):
		return None
	parti = rand.split(separator, 3)
	if len(parti) < 2:
		return None
	comanda = parti[0].upper().rstrip()
	if not comanda.startswith("S") or len(parti) < 4:
		return None
	cmd = parti[3].rstrip()
	if not cmd:
		return None
	return os.path.join(cale, cmd) if os.path.exists(os.path.join(cale, cmd)) else cmd


def s4aupdater(modul):
	"""s4aUpdater: autostart without s4aUpdaterBoot screen. Returns True if it replaced autostart. Do not throw."""
	original = getattr(modul, "autostart", None)
	if not callable(original) or getattr(original, "hdsFaraEcran", False):
		return False
	if not hasattr(modul, "s4aUpdaterBoot"):
		_jurnal("s4aUpdater: fara s4aUpdaterBoot, autostart ramane al pluginului")
		return False

	def autostart(reason, **kwargs):
		if reason == 0 and "session" in kwargs:
			try:
				modul.session = kwargs["session"]
			except Exception:
				pass
			cmd = _s4aComandaPornire(modul)
			if cmd:
				import os
				_jurnal("s4aUpdater: comanda de pornire din main.cfg, fara ecranul s4aUpdaterBoot:", cmd)
				os.system(cmd)
			return None
		return original(reason, **kwargs)
	autostart.hdsFaraEcran = True
	autostart.__name__ = "autostart"
	modul.autostart = autostart
	_jurnal("s4aUpdater: ecranul s4aUpdaterBoot nu se mai deschide la pornire (lua tastele)")
	return True


def m3uConverter(modul):
	"""Pickle status file is binary, even if old extension requires text mode."""
	import builtins
	import os
	if getattr(modul, "hdsPickleBinar", False):
		return False
	original = getattr(modul, "open", builtins.open)

	def deschide(cale, mode="r", *args, **kwargs):
		if isinstance(cale, (str, bytes, os.PathLike)):
			nume = os.fsdecode(os.fspath(cale))
			if os.path.normpath(nume) == os.path.normpath("/tmp/nome.cfg") and mode in ("r", "w", "a"):
				mode += "b"
		return original(cale, mode, *args, **kwargs)

	modul.open = deschide
	modul.hdsPickleBinar = True
	return True


def _vavooMetadate(text):
	"""Reads only two text values from installer; content is not executed."""
	import re
	import shlex
	rez = {}
	for rand in text.splitlines():
		m = re.match(r"^\s*(version|changelog)\s*=\s*(.*)$", rand)
		if m is None:
			continue
		try:
			valori = shlex.split(m.group(2), comments=True)
		except ValueError:
			continue
		if len(valori) == 1:
			rez[m.group(1)] = valori[0]
	if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", rez.get("version", "")):
		return None
	return rez["version"], rez.get("changelog", "")[:4000]


def vavoo(modul):
	"""Empty list has no line to open; version check accepts double quotes too."""
	from functools import wraps
	clasa = getattr(modul, "MainVavoo", None)
	if clasa is None or getattr(clasa, "hdsCompatLista", False):
		return False
	original = getattr(clasa, "ok", None)
	if callable(original):
		@wraps(original)
		def ok(ecran, *args, **kwargs):
			if ecran["menulist"].getCurrent() is None:
				return None
			return original(ecran, *args, **kwargs)
		clasa.ok = ok

	def actualizare(ecran):
		from twisted.internet.threads import deferToThread
		from Screens.MessageBox import MessageBox
		from Components.HdsPachete import compara_versiuni
		if getattr(ecran, "hdsVerificareVersiune", None) is not None:
			return
		cerere = ecran.hdsVerificareVersiune = object()

		def citeste():
			from urllib.request import Request, urlopen
			adresa = modul.vUtils.b64decoder(modul.installer_url)
			with urlopen(Request(adresa, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as raspuns:
				text = raspuns.read(1024 * 1024 + 1)
			if len(text) > 1024 * 1024:
				return None
			return _vavooMetadate(text.decode("utf-8", "replace"))

		def gata(rez):
			if getattr(ecran, "closing", False) or getattr(ecran, "hdsVerificareVersiune", None) is not cerere:
				return
			ecran.hdsVerificareVersiune = None
			if not isinstance(rez, tuple):
				ecran.session.open(MessageBox, _("Nu s-a putut citi versiunea nouă. Încearcă din nou mai târziu."),
					MessageBox.TYPE_INFO, timeout=6)
			elif compara_versiuni(str(modul.currversion), rez[0]) < 0:
				ecran.session.openWithCallback(ecran.install_update, MessageBox,
					_("Este disponibilă versiunea %s.\n\n%s\n\nO instalezi acum?") % rez, MessageBox.TYPE_YESNO)
			else:
				ecran.session.open(MessageBox, _("Ai deja cea mai nouă versiune."), MessageBox.TYPE_INFO, timeout=4)
		deferToThread(citeste).addBoth(gata)

	if callable(getattr(clasa, "update_me", None)):
		clasa.update_me = actualizare
	clasa.hdsCompatLista = True
	return True


def _tivimateDurata(modul):
	"""Metadata contract: episode duration can come as number or list."""
	original = getattr(modul, "_runtime", None)
	if not callable(original) or getattr(original, "hdsDurata", False):
		return False
	from functools import wraps

	@wraps(original)
	def durata(record, kind="vod"):
		if isinstance(record, dict) and kind in ("series", "tv"):
			valoare = record.get("episode_run_time")
			if isinstance(valoare, (int, float)) and not isinstance(valoare, bool):
				record = dict(record)
				record["episode_run_time"] = [valoare]
		return original(record, kind)
	durata.hdsDurata = True
	modul._runtime = durata
	return True


def tivimate(_modul):
	"""Covers deferred metadata import too, without rewriting extension."""
	import importlib.machinery
	import sys
	nume = "Plugins.Extensions.TiviMateE2.metadata_display"
	modul = sys.modules.get(nume)
	if modul is not None:
		return _tivimateDurata(modul)
	if any(getattr(f, "hdsMetadateTivi", False) for f in sys.meta_path):
		return False

	class Cautator:
		hdsMetadateTivi = True

		def find_spec(self, fullname, path=None, target=None):
			if fullname != nume:
				return None
			spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
			if spec is None or not hasattr(spec.loader, "exec_module"):
				return spec
			original = spec.loader

			class Incarcator:
				def create_module(self, spec):
					f = getattr(original, "create_module", None)
					return f(spec) if f is not None else None

				def exec_module(self, modul):
					original.exec_module(modul)
					_tivimateDurata(modul)

				def __getattr__(self, atribut):
					return getattr(original, atribut)

			spec.loader = Incarcator()
			return spec

	sys.meta_path.insert(0, Cautator())
	return True


# (category, plugin folder) -> adaptation
def filmon(modul):
	"""EXIT remains available before first response with group list."""
	clasa = getattr(modul, "filmon", None)
	vechi = getattr(clasa, "__init__", None)
	if not callable(vechi) or getattr(vechi, "hdsStareInitiala", False):
		return
	def init(ecran, *args, **kwargs):
		ecran.index = "group"
		vechi(ecran, *args, **kwargs)
	init.hdsStareInitiala = True
	clasa.__init__ = init


def nitroAccess(modul, nume="NitroAccess"):
	"""Service without CAID info has empty list for converter."""
	clasa = getattr(modul, nume, None)
	vechi = getattr(clasa, "Caids", None)
	if not callable(vechi) or getattr(vechi, "hdsCaidsDisponibile", False):
		return
	def caids(ecran, *args, **kwargs):
		from enigma import iServiceInformation
		serviciu = getattr(getattr(ecran, "source", None), "service", None)
		info = serviciu.info() if serviciu is not None else None
		if info is None or info.getInfoObject(iServiceInformation.sCAIDs) is None:
			return []
		return vechi(ecran, *args, **kwargs)
	caids.hdsCaidsDisponibile = True
	clasa.Caids = caids


_ipTema = None


def _citesteIp():
	from Components.HdsStareRetea import legatura
	return legatura().get("ip") or ""


class _IpTema:
	"""Share one passive probe until the regular network monitor takes over."""
	def __init__(self, fundal):
		from weakref import WeakSet
		self.clienti = WeakSet()
		self.lucrator = fundal.Citire(_citesteIp, self.publica)
		self.adresa = ""
		self.la = None

	def citeste(self, ecran):
		import time
		if self.la is None or not 0 <= time.monotonic() - self.la < 5:
			self.clienti.add(ecran)
			if self.lucrator.cerere is None:
				self.lucrator.cere()
		return self.adresa

	def publica(self, adresa, eroare):
		import time
		self.la = time.monotonic()
		self.adresa = adresa or ""
		clienti = tuple(self.clienti)
		self.clienti.clear()
		for ecran in clienti:
			if not getattr(ecran, "suspended", True):
				try:
					ecran.changed((ecran.CHANGED_POLL,))
				except Exception as exc:
					print("[Iplocal]", type(exc).__name__)


def _adresaTema(ecran):
	global _ipTema
	import sys
	fundal = sys.modules.get("Components.HdsDateFundal")
	if getattr(fundal, "interfataPornita", False):
		import threading
		if threading.current_thread() is not threading.main_thread():
			return _citesteIp()
		from Components.HdsStareRetea import urmaritor
		retea = urmaritor()
		if retea.citire is not None and retea.t_tic is not None:
			return retea.stare().get("ip") or ""
		if _ipTema is None:
			_ipTema = _IpTema(fundal)
		return _ipTema.citeste(ecran)
	from Components.Converter.HdsCommon import net_default
	return net_default()[1] or ""


def nitroTemp(modul):
	ipLocal(modul, "NitroTemp")


def ipLocal(modul, nume):
	"""Use the image network snapshot only for local IPv4, preserving sensor getters."""
	clasa = getattr(modul, nume, None)
	text = getattr(clasa, "text", None)
	if not isinstance(text, property) or not callable(text.fget) or getattr(text.fget, "hdsIplocal", False):
		return
	def getText(ecran):
		if getattr(ecran, "converter_arguments", None) != "Iplocal":
			return text.fget(ecran)
		ip = _adresaTema(ecran)
		return "IP : " + ip if ip and nume == "AglareServiceInfoEX" else ip
	getText.hdsIplocal = True
	clasa.getText = getText
	clasa.text = property(getText, text.fset, text.fdel, text.__doc__)


def flashOnline(modul):
	"""Version reading closes safely and does not keep interface waiting for network."""
	clasa = getattr(modul, "flashimageonline", None)
	vechi = getattr(clasa, "check_update", None)
	if not callable(vechi) or getattr(vechi, "hdsVerificareRetea", False):
		return
	def descarca(adresa):
		from urllib.request import Request, urlopen
		try:
			with urlopen(Request(adresa, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as raspuns:
				date = raspuns.read(65537)
			if len(date) <= 65536:
				return date.decode("utf-8")
		except (OSError, ValueError, UnicodeError) as exc:
			_jurnal("FlashOnline: citirea versiunii:", type(exc).__name__)
		return None
	modul.DownloadInfo = descarca
	def verifica(ecran):
		from twisted.internet.threads import deferToThread
		from Components.HdsPachete import compara_versiuni
		import re
		if getattr(ecran, "_hdsFlashCerere", None) is not None:
			return
		cerere = ecran._hdsFlashCerere = object()
		def gata(rez):
			if getattr(ecran, "closing", True) or getattr(ecran, "_hdsFlashCerere", None) is not cerere:
				return
			ecran._hdsFlashCerere = None
			if not isinstance(rez, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", rez.strip()) or len(rez) > 64:
				ecran["updateon"].setText(_("Nu s-a putut verifica versiunea extensiei."))
				return
			comparatie = compara_versiuni(str(modul.lastversion), rez.strip())
			if comparatie < 0:
				ecran.update_on()
			elif comparatie == 0:
				ecran["updateon"].setText(_("Versiunea %s") % modul.lastversion)
			else:
				ecran["updateon"].setText(_("Versiune de test"))
		deferToThread(descarca, modul.URL).addBoth(gata)
	verifica.hdsVerificareRetea = True
	clasa.check_update = verifica


def weatherPlugin(modul):
	"""Number of places reflects real list, including after exiting configuration."""
	clasa = getattr(modul, "MSNWeatherPlugin", None)
	for nume in ("__init__", "setupFinished"):
		vechi = getattr(clasa, nume, None)
		if not callable(vechi) or getattr(vechi, "hdsLocuriReale", False):
			continue
		def leaga(original):
			def functie(ecran, *args, **kwargs):
				cfg = modul.config.plugins.WeatherPlugin
				cfg.entrycount.value = len(cfg.Entry)
				return original(ecran, *args, **kwargs)
			functie.hdsLocuriReale = True
			return functie
		setattr(clasa, nume, leaga(vechi))


def mmPicons(modul):
	"""Download no longer delivers progress or results to closed screen."""
	import threading
	clasa = getattr(modul, "MMarkPiconScreen", None)
	vechi = getattr(clasa, "__init__", None)
	if not callable(vechi) or getattr(vechi, "hdsDescarcareVie", False):
		return
	def init(ecran, *args, **kwargs):
		# Reactor is obtained on interface thread, before download starts.
		from twisted.internet import reactor
		ecran._hdsPiconsPrincipal = reactor.callFromThread
		vechi(ecran, *args, **kwargs)
		def inchide():
			ceas = getattr(ecran, "timer", None)
			if ceas is not None:
				ceas.stop()
			descarcare = getattr(ecran, "download", None)
			if descarcare is not None:
				descarcare.stop()
				for atribut in ("progressCallback", "endCallback", "errorCallback"):
					if hasattr(descarcare, atribut):
						setattr(descarcare, atribut, None)
				ceas = getattr(descarcare, "timer", None)
				if ceas is not None:
					ceas.stop()
		ecran.onClose.append(inchide)
	init.hdsDescarcareVie = True
	clasa.__init__ = init
	for nume in ("downloadProgress2", "install", "showError"):
		original = getattr(clasa, nume, None)
		if not callable(original):
			continue
		def leaga(functie):
			def livreaza(ecran, *args, **kwargs):
				if getattr(ecran, "closing", True) or "info" not in ecran:
					return
				if threading.current_thread() is not threading.main_thread():
					ecran._hdsPiconsPrincipal(livreaza, ecran, *args, **kwargs)
					return
				return functie(ecran, *args, **kwargs)
			return livreaza
		setattr(clasa, nume, leaga(original))


_E2IPTV_BROWSER_SHA = "20dd773fce91b93316483c41d69676af934f657e4fa9e3f4c9b6381bf429166a"


def e2iptvLab(modul):
	"""Recordings folder does not depend on local import from another branch."""
	import hashlib
	import sys
	ecran = sys.modules.get("Plugins.Extensions.E2iPTVLab.screen2")
	clasa = getattr(ecran, "Screen2", None)
	original = getattr(clasa, "_other_open_browser", None)
	if not callable(original) or getattr(original, "hdsE2Browser", False):
		return
	try:
		with open(ecran.__file__, "rb") as f:
			if hashlib.sha256(f.read()).hexdigest() != _E2IPTV_BROWSER_SHA:
				return
	except (OSError, AttributeError):
		return
	def browser(self):
		if getattr(self, "_other_sel", None) != 0:
			return original(self)
		lipsa = object()
		cale = getattr(ecran.state, "recording_path", lipsa)
		if cale is lipsa:
			from Components.UsageConfig import defaultMoviePath
			cale = defaultMoviePath()
		self._b10_target = "recording"
		self._b10_load(cale)
		self._show_b10()
	browser.hdsE2Browser = True
	clasa._other_open_browser = browser


def freearhey(modul):
	"""Navigation keys wait for list selection without inventing a channel."""
	# Some versions choose WQHD, although package contains only HD/FHD.
	# We use a file from the same plugin, without changing its files.
	import os
	cale = getattr(modul, "skin_path", None)
	if isinstance(cale, str) and not os.path.isfile(os.path.join(cale, "defaultListScreen.xml")):
		baza, rezolutie = os.path.split(os.path.normpath(cale))
		sufix = ""
		if rezolutie == "dreamOs":
			sufix = rezolutie
			baza, rezolutie = os.path.split(baza)
		if rezolutie == "wqhd":
			for nume in ("fhd", "hd"):
				candidat = os.path.join(baza, nume, sufix)
				if os.path.isfile(os.path.join(candidat, "defaultListScreen.xml")):
					modul.skin_path = candidat
					break
	from functools import wraps
	for clasa in vars(modul).values():
		if not isinstance(clasa, type) or clasa.__module__ != modul.__name__:
			continue
		for nume in ("down", "left", "right", "ok"):
			original = getattr(clasa, nume, None)
			if not callable(original) or getattr(original, "hdsSelectiePrezenta", False):
				continue
			def leaga(functie):
				@wraps(functie)
				def navigheaza(ecran, *args, **kwargs):
					try:
						lista = ecran["menulist"]
					except KeyError:
						return functie(ecran, *args, **kwargs)
					selectie = getattr(lista, "getCurrent", None)
					if callable(selectie) and selectie() is None:
						return None
					return functie(ecran, *args, **kwargs)
				navigheaza.hdsSelectiePrezenta = True
				return navigheaza
			setattr(clasa, nume, leaga(original))


NOVALER_CONECTARE_S = 5.0
NOVALER_CITIRE_S = 10.0


def novalerStore(_modul):
	"""Bound category and icon requests made by the native store's workers."""
	from functools import wraps
	from threading import current_thread, main_thread
	from urllib.parse import parse_qs, urlsplit
	import re
	from requests import adapters
	from requests.exceptions import ConnectTimeout
	original = adapters.HTTPAdapter.send
	if getattr(original, "hdsIconiteNovaler", False):
		return

	@wraps(original)
	def trimite(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
		if request.method != "GET" or request.body is not None or "/get/" not in request.url:
			return original(self, request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=proxies)
		adresa = urlsplit(request.url)
		fisiere = parse_qs(adresa.query, keep_blank_values=True).get("f", ()) if adresa.path == "/get/" else ()
		fisier = fisiere[0] if len(fisiere) == 1 else ""
		categorii = fisier == "novalerstore/categories/main2.json"
		if categorii or re.fullmatch(r"novalerstore/categories/icons/[0-9]+\.png", fisier):
			reia = categorii and timeout is None and current_thread() is not main_thread()
			if timeout is None:
				timeout = (NOVALER_CONECTARE_S, NOVALER_CITIRE_S)
			elif isinstance(timeout, tuple) and len(timeout) == 2:
				timeout = tuple(implicit if parte is None else parte for parte, implicit in
					zip(timeout, (NOVALER_CONECTARE_S, NOVALER_CITIRE_S)))
			# Only retry a failed connection, never replay a response or fan out icon retries.
			if reia:
				try:
					return original(self, request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=proxies)
				except ConnectTimeout:
					pass
		return original(self, request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=proxies)

	trimite.hdsIconiteNovaler = True
	adapters.HTTPAdapter.send = trimite


def xmlUpdate(modul):
	"""Keep old indexing of socket reasons, only in extension that requests it."""
	from functools import wraps
	from socket import gaierror
	from urllib.error import URLError
	original = getattr(modul, "urlopen", None)
	if not callable(original) or getattr(original, "hdsMotivSocket", False):
		return

	class Indexabil:
		def __getitem__(self, indice):
			return self.args[indice]

	class MotivDNS(Indexabil, gaierror):
		pass

	class MotivTimeout(Indexabil, TimeoutError):
		pass

	@wraps(original)
	def deschide(*args, **kwargs):
		try:
			return original(*args, **kwargs)
		except URLError as exc:
			motiv = exc.reason
			tip = MotivDNS if type(motiv) is gaierror else MotivTimeout if type(motiv) is TimeoutError else None
			if tip is not None:
				nou = tip(*motiv.args)
				for nume in ("filename", "filename2"):
					valoare = getattr(motiv, nume, None)
					if valoare is not None:
						setattr(nou, nume, valoare)
				nou.__cause__ = motiv
				exc.reason = nou
			raise

	deschide.hdsMotivSocket = True
	modul.urlopen = deschide


def mizouRetea(modul):
	from Components.HdsReteaInterfata import adapteazaMizou
	numar = adapteazaMizou(modul)
	_jurnal("Mizou1984Store: verificari de versiune pe lucrator:", numar)


def ajutorPaginiObsidian(modul):
	"""Aspect pages receive sources from skin's own initializer."""
	ajutor = getattr(modul, "addHelpSlots", None)
	if not callable(ajutor):
		return 0

	def inveleste(original):
		def initializare(self, *args, **kwargs):
			original(self, *args, **kwargs)
			pagini = getattr(self, "skinName", ())
			if isinstance(pagini, str):
				pagini = (pagini,)
			if "ObsidianFHDApp" in (pagini or ()) and "infohint" not in self:
				ajutor(self)
		initializare.hdsAjutorPagini = True
		return initializare

	numar = 0
	for nume in ("ObsidianFHDStylePage", "ObsidianFHDLook"):
		clasa = getattr(modul, nume, None)
		original = getattr(clasa, "__dict__", {}).get("__init__")
		if callable(original) and not getattr(original, "hdsAjutorPagini", False):
			clasa.__init__ = inveleste(original)
			numar += 1
	return numar


def lcd4linux(modul):
	"""LCD4linux: channel number and USB frames on their own thread; a failed adaptation does not stop the other."""
	for adaptare in (lcd4linuxNumar, lcd4linuxRame):
		try:
			adaptare(modul)
		except Exception as exc:
			_jurnal("Extensions", "LCD4linux", adaptare.__name__, exc)


# LCD1412A (forum 948, gobi2000, Amiko Viper 4K V10): LCD4linux binds Samsung SPF USB photo frames on interface thread,
# at boot (SamsungStart), at 15s while frame is missing and every minute (SamsungCheck from updateStatus). A frame still
# in Mass Storage is moved to Mini Monitor with 2.5s sleep and a loop without pause up to 3s (Photoframe.init_device),
# and verification requests frame name on USB, with USB term, twice. Here same plugin functions run on a single worker
# thread: interface does not wait for USB, and plugin sees frame bound at next draw (reads SamsungDevice every time).
# Plugin remains unchanged; functions searched by name, so an LCD4linux without them (home-made version) remains as
# is. Pearl DPF frames (dpf.open, no sleep) remain the plugin's.
LCD4LINUX_FIR = "HdsLcd4linuxRama"
LCD4LINUX_PAUZA_CAUTARE = 0.05		# Seconds between two USB searches in Mass Storage transition loop, only on our thread.


def _urmaresteInitializareaSPF(photoframe):
	"""Record the first monitor handshake per bus, outside the UI thread."""
	import threading
	initializare = getattr(photoframe, "frame_init", None)
	if not callable(initializare) or getattr(initializare, "_hds_fir", False):
		return
	try:
		from Components.SystemInfo import SystemInfo
		if SystemInfo.get("machinebuild") != "viper4k":
			return
		from Components.HdsPaznic import scrieRandCaderi
	except ImportError:
		return
	vazute = set()

	def frame_init(dev, *args, **kwargs):
		bus = getattr(dev, "bus", None)
		if (threading.current_thread().name != LCD4LINUX_FIR or not isinstance(bus, int) or bus in vazute or
				getattr(dev, "idVendor", None) != 0x04e8 or getattr(dev, "idProduct", None) != 0x2034):
			return initializare(dev, *args, **kwargs)
		vazute.add(bus)
		# Keep one pair per bus and boot, independent of the shutdown watchdog's marker.
		def noteaza(pas, faza):
			try:
				return scrieRandCaderi("LCD4linux SPF 04e8:2034 bus=%d frame_init %s" % (bus, faza),
					pas, cale_semn="/tmp/hds-spf-%d-%s.semn" % (bus, pas))
			except Exception as exc:
				_jurnal("LCD4linux", "SPF", exc)
				return False

		if not noteaza("start", "start"):
			return initializare(dev, *args, **kwargs)
		try:
			rezultat = initializare(dev, *args, **kwargs)
		except Exception as exc:
			noteaza("end", type(exc).__name__)
			raise
		noteaza("end", "ok")
		return rezultat

	frame_init._hds_fir = True
	photoframe.frame_init = frame_init


def lcd4linuxRame(modul):
	"""getSamsungDevice and SamsungCheck of plugin on HdsLcd4linuxRama thread; returns True when hooked."""
	import threading
	import time
	legare = getattr(modul, "getSamsungDevice", None)
	verificare = getattr(modul, "SamsungCheck", None)
	if not callable(legare) or getattr(legare, "_hds_fir", False):
		return False
	lacat = threading.Lock()
	stare = {"fir": None}

	def lucreaza(cuVerificare):
		try:
			# Plugin verification sets lost frame to None; then we search for it again, here too.
			if cuVerificare and not verificare():
				return
			legare()
		except Exception as exc:
			_jurnal("Extensions", "LCD4linux", "rama USB", exc)
		finally:
			with lacat:
				stare["fir"] = None

	def porneste(cuVerificare):
		"""One thread at a time: while working, new requests (15s clock, minute) do not start another."""
		with lacat:
			if stare["fir"] is not None:
				return False
			fir = threading.Thread(target=lucreaza, args=(cuVerificare,), name=LCD4LINUX_FIR)
			fir.daemon = True		# Does not hold interface reboot.
			stare["fir"] = fir
		try:
			fir.start()
		except RuntimeError as exc:
			with lacat:
				stare["fir"] = None
			_jurnal("Extensions", "LCD4linux", "firul ramei nu porneste", exc)
			return False
		return True

	def getSamsungDevice():
		porneste(False)

	getSamsungDevice._hds_fir = True
	getSamsungDevice.hdsPorneste = porneste
	modul.getSamsungDevice = getSamsungDevice
	if callable(verificare):
		def SamsungCheck():
			# For plugin "nothing to do now": verification and rebinding are done on thread.
			porneste(True)
			return False

		SamsungCheck._hds_fir = True
		modul.SamsungCheck = SamsungCheck

	photoframe = getattr(modul, "Photoframe", None)
	_urmaresteInitializareaSPF(photoframe)
	cautare = getattr(photoframe, "find_device", None)
	if callable(cautare) and not getattr(cautare, "_hds_fir", False):
		def find_device(*args, **kwargs):
			# Loop in init_device asks USB without pause up to 3s; on our thread, with a small pause between questions.
			if threading.current_thread().name == LCD4LINUX_FIR:
				time.sleep(LCD4LINUX_PAUZA_CAUTARE)
			return cautare(*args, **kwargs)

		find_device._hds_fir = True
		photoframe.find_device = find_device
	return True


def lcd4linuxNumar(modul):
	"""Current service number comes from same engine as display and its web page."""
	original = getattr(modul, 'getNumber', None)
	if not callable(original) or getattr(original, '_hds_numar', False):
		return

	def numar(ref):
		try:
			from Screens.InfoBar import InfoBar
			from Components.HdsAfisaj import numarSiCate
			ib = InfoBar.instance
			session = getattr(ib, 'session', None)
			nav = getattr(session, 'nav', None)
			curent = getattr(nav, 'getCurrentlyPlayingServiceReference', lambda: None)()
			grup = getattr(nav, 'getCurrentlyPlayingServiceOrGroup', lambda: None)()
			if ref is not None and (ref == curent or ref == grup):
				valoare, _cate = numarSiCate(session)
				if isinstance(valoare, int) and valoare > 0:
					return valoare
		except (ImportError, AttributeError, TypeError, RuntimeError):
			pass
		# LCN0412A (AS422, Duo2 with 13.402 services): plugin countdown, with the same result, from a remembered index
		# (Components/HdsNumarCanalPlugin.py), not from all bouquets at every call; its function only where the index doesn't work
		try:
			from Components.HdsNumarCanalPlugin import numarCaInBuchete
		except Exception:
			return original(ref)
		return numarCaInBuchete(ref, original)

	numar._hds_numar = True
	modul.getNumber = numar


# HLB0312A (HDD0312A, test B2 on .129): E2iPlayer buffers live HLS by default (config.plugins.iptvplayer.
# buforowanie_m3u8 = Yes) and requests ~1.5 GB free in bufferingPath (or in /tmp, where it moves it itself when it
# doesn't see disk); on receivers without disk, booted from internal memory, channel doesn't start. With buffer off,
# channel works directly (exteplayer3, under 6s). Adaptation: only when user hasn't chosen anything (factory value) and buffer
# location doesn't have BUFFER_HLS_MB free, HLS buffer turns off FOR THIS BOOT (in memory): not written to settings,
# and if plugin menu saves without user having changed the row, session choice doesn't become preference. Downloads
# and other plugin settings remain untouched; with suitable disk, buffer remains.
BUFFER_HLS_MB = 1536


def _locLiberMb(cale):
	"""Free MB on the partition of paths `cale` (first parent that exists; dead links go up), None if unknown"""
	import os
	cale = cale or "/"
	while cale and not os.path.isdir(cale) and os.path.dirname(cale.rstrip("/")) != cale:
		cale = os.path.dirname(cale.rstrip("/")) or "/"
	try:
		s = os.statvfs(cale)
	except (OSError, AttributeError):
		return None
	return s.f_bavail * s.f_frsize // (1024 * 1024)


def _exista(cale):
	import os
	return bool(cale) and os.path.isdir(cale)


def e2iplayer(_modul, config=None, liber=None, exista=None):
	"""E2iPlayer: live HLS direct, without disk buffer, when no space for it and user hasn't chosen (HLB0312A)."""
	if getattr(_modul, "__name__", None) == "Plugins.Extensions.IPTVPlayer.plugin":
		import sys
		from Components.HdsEnigmaCompat import dupaImport
		name = "Plugins.Extensions.IPTVPlayer.components.asynccall"
		if not any(getattr(f, "nume", None) == name for f in sys.meta_path):
			dupaImport(name, _firE2iPlayer)
	if config is None:
		from Components.config import config
	liber = _locLiberMb if liber is None else liber
	exista = _exista if exista is None else exista
	try:
		setari = config.plugins.iptvplayer
		rand = setari.buforowanie_m3u8
	except (AttributeError, KeyError):
		_jurnal("E2iPlayer", "fara config.plugins.iptvplayer.buforowanie_m3u8; nimic schimbat")
		return
	if rand.saved_value is not None or rand.value is not True:
		return          # User has chosen (Yes or No) or buffer is already off.

	def valoare(nume, implicit):
		try:
			return getattr(setari, nume).value or implicit
		except (AttributeError, KeyError):
			return implicit
	# Location where plugin buffers: bufferingPath when folder exists (disk), otherwise TmpDir (where it moves it itself
	# when it doesn't find folder or disk; /hdd dead on receivers without disk).
	cale = valoare("bufferingPath", "")
	efectiv = cale if exista(cale) else valoare("TmpDir", "/tmp/")
	mb = liber(efectiv)
	if mb is not None and mb >= BUFFER_HLS_MB:
		return          # Buffer has space: remains as plugin left it.
	rand.value = False
	rand.hdsSesiune = True

	def schimbat(element):
		if element.value is not False:
			element.hdsSesiune = False
	rand.addNotifier(schimbat, initial_call=False)
	salveaza, renunta = rand.save, getattr(rand, "cancel", None)

	def save():
		if getattr(rand, "hdsSesiune", False) and rand.value is False:
			rand.saved_value = None      # Session choice does not become user preference.
			return
		salveaza()
	rand.save = save
	if renunta is not None:
		def cancel():
			# EXIT from plugin menu resumes saved value (factory Yes); session choice remains.
			sesiune = getattr(rand, "hdsSesiune", False)
			renunta()
			if sesiune and rand.saved_value is None:
				rand.value = False
				rand.hdsSesiune = True
		rand.cancel = cancel
	_jurnal("E2iPlayer", "bufferul HLS oprit pentru aceasta pornire: %s cu %s MB liberi, trebuie %d" % (
		efectiv, "?" if mb is None else mb, BUFFER_HLS_MB))


def _oaweatherSkin(text):
	"""Separate overlapping day and date boxes in their common rectangle."""
	from xml.etree import ElementTree as ET
	root = ET.fromstring(text)
	perechi = {}
	for widget in root.findall("widget"):
		if widget.get("render") != "Label":
			continue
		for converter in widget.findall("convert"):
			if converter.get("type") != "OAWeather":
				continue
			parts = [part.strip() for part in (converter.text or "").split(",")]
			if parts[0] in ("weekshortday", "date"):
				key = (widget.get("source"), tuple(parts[1:]))
				perechi.setdefault(key, {})[parts[0]] = widget
	schimbat = False
	for pair in perechi.values():
		if set(pair) != {"weekshortday", "date"}:
			continue
		day, date = pair["weekshortday"], pair["date"]
		try:
			x, y = [int(v) for v in day.get("position", "").split(",")]
			tx, ty = [int(v) for v in date.get("position", "").split(",")]
			width, height = [int(v) for v in day.get("size", "").split(",")]
			tw, th = [int(v) for v in date.get("size", "").split(",")]
		except (ValueError, TypeError):
			continue
		if y != ty or tx <= x or tx >= x + width:
			continue
		span = max(x + width, tx + tw) - x
		gap = max(8, height // 5)
		left = (span - gap) * 2 // 5
		if left <= 0 or span - left - gap <= 0:
			continue
		day.set("size", "%d,%d" % (left, height))
		day.set("halign", "right")
		date.set("position", "%d,%d" % (x + left + gap, ty))
		date.set("size", "%d,%d" % (span - left - gap, th))
		date.set("halign", "left")
		schimbat = True
	return ET.tostring(root, encoding="unicode") if schimbat else text


def oaweather(modul):
	"""Memory compatibility; original plugin files remain intact."""
	import sys
	source = sys.modules.get("Components.Sources.OAWeather")
	cls = getattr(source, "OAWeather", None)
	if cls is not None:
		for missing, existing in (("CityCountry", "getCityCountry"), ("getWindDirsign", "getWindDirSign")):
			if not hasattr(cls, missing) and callable(getattr(cls, existing, None)):
				setattr(cls, missing, getattr(cls, existing))
	helper = getattr(modul, "weatherhelper", None)
	original = getattr(helper, "loadSkin", None)
	if not callable(original) or getattr(original, "_hds_date", False):
		return

	def loadSkin(skinName=""):
		text = original(skinName)
		return _oaweatherSkin(text) if skinName == "OAWeatherOverview" and text else text
	loadSkin._hds_date = True
	helper.loadSkin = loadSkin


def _soundStreamMuteTV(self, mute=True):
	"""Stop only the TV decoder. The HiSilicon mixer also feeds ALSA commentary."""
	import threading
	if not getattr(self, "session", None) or (mute and getattr(self, "closing", False)):
		return
	nav = self.session.nav
	if threading.current_thread() is not threading.main_thread():
		nav.getEventLoop().run_in_mainloop(_soundStreamMuteTV, self, mute)
		return

	state = getattr(self, "_hdsStoppedTV", None)
	if not mute and state is None:
		return
	ref = nav.getCurrentlyPlayingServiceReference()
	started = getattr(nav, "hdsServiciuPornitLa", None)
	label = self.get("tv_status")
	try:
		if mute:
			if not ref or (state and state[:2] == (ref, started)):
				return
			import os
			import fcntl
			text = state[2] if state else getattr(label, "getText", lambda: _("TV"))()
			if not getattr(self, "_hdsRestoreOnClose", False):
				self.onClose.append(lambda: _soundStreamMuteTV(self, False))
				self._hdsRestoreOnClose = True
			# Renaming audio0 cannot affect the decoder's already open descriptor.
			fd = os.open("/dev/dvb/adapter0/audio0", os.O_RDWR | os.O_NONBLOCK)
			try:
				fcntl.ioctl(fd, 0x6f01)  # AUDIO_STOP
				self._hdsStoppedTV = (ref, started, text)
			finally:
				os.close(fd)
			if label is not None:
				label.setText(_("TV") + " · " + _("Sunet oprit"))
		else:
			# Stop and close can both fire. Never retune after a zap or standby.
			self._hdsStoppedTV = None
			if ref and state[:2] == (ref, started):
				try:
					if nav.playService(ref, forceRestart=True):
						self._hdsStoppedTV = state
						_jurnal("SoundStream", "TV restart failed")
						return
				except Exception:
					self._hdsStoppedTV = state
					raise
			if label is not None:
				label.setText(state[2])
	except Exception as exc:
		_jurnal("SoundStream", "muteTV", exc)


def soundStream(modul):
	from Components.HdsSetariSunet import esteHisilicon
	screen = getattr(modul, "SoundStreamScreen", None)
	if callable(getattr(screen, "muteTV", None)) and esteHisilicon():
		screen.muteTV = _soundStreamMuteTV
		# Older installations may still load the temporary session-start adapter.
		screen._hds_compat_mute = True


def _rezervaEpg(enc_text, source, dest):
	"""Retry one URL-encoded chunk using the JSON endpoint of the same provider."""
	import json
	from urllib.parse import urlencode, unquote
	from urllib.request import urlopen

	query = urlencode({"client": "dict-chrome-ex", "sl": source, "tl": dest, "q": unquote(enc_text)})
	with urlopen("https://clients5.google.com/translate_a/t?" + query, timeout=3) as response:
		data = json.loads(response.read(65536))
	# Automatic detection returns [[translation, language]], explicit source [translation].
	if isinstance(data, list) and len(data) == 1:
		item = data[0]
		if isinstance(item, list) and item:
			item = item[0]
		if isinstance(item, str) and item.strip():
			return item
	raise ValueError("Missing EPG translation")


def epgTranslator(modul):
	"""Keep the extension's chunking, language choices and successful translations."""
	part = getattr(modul, "PART_translate", None)
	translate = getattr(modul, "DO_translation", None)
	if not callable(part) or not callable(translate) or getattr(part, "_hds_epg", False):
		return

	def chunk(enc_text, source, dest):
		if not enc_text:
			return part(enc_text, source, dest)
		try:
			failed, value = part(enc_text, source, dest)
			if not failed and isinstance(value, str) and value.strip():
				return False, value
		except Exception:
			pass
		try:
			return False, _rezervaEpg(enc_text, source, dest)
		except Exception as exc:
			_jurnal("EPGTranslator", "JSON", type(exc).__name__)
			return True, ""

	def message(text, source, dest):
		result = translate(text, source, dest)
		# The extension appends its failure marker even after successful chunks.
		# Return a single line so that the EPG parser cannot cache a partial event.
		if not text.strip():
			return result
		failed = not result or not result.strip() or result.endswith("...unable to translate")
		separator = getattr(modul, "sepline", "")
		if not failed and separator and text.startswith(separator + "\n"):
			# The two translated separators must agree, but can change length.
			marker, _newline, body = result.partition("\n")
			if text.rstrip().endswith("\n" + separator) and body.endswith("\n" + marker):
				# The extension strips the final newline from title-only events.
				result += "\n"
				body += "\n"
			failed = not marker.startswith("*") or "\n" + marker + "\n" not in body
		if failed:
			return _("Traducerea nu a reușit. Încearcă din nou mai târziu.")
		return result

	chunk._hds_epg = True
	modul.PART_translate = chunk
	modul.DO_translation = message


def _aioCatalog(catalog):
	original = catalog.command_for
	if getattr(original, "_hds_fos", False):
		return

	def command_for(key, plugin_path):
		command = original(key, plugin_path)
		if key != "footonsat":
			return command
		import posixpath
		import shlex
		script = posixpath.join(plugin_path, "install_feed_package.sh")
		if command != "/bin/sh %s enigma2-plugin-extensions-footonsat" % shlex.quote(script):
			return command
		# AIO returns 4 only for an absent package. Keep refresh and install errors.
		return command + (' || { rc=$?; [ "$rc" = 4 ] || exit "$rc"; '
			'python3 -EsB /usr/lib/enigma2/python/Components/HdsFootOnSat.py; }')

	command_for._hds_fos = True
	catalog.command_for = command_for


def panelAIO(modul):
	"""Defer catalog access until the panel opens. No download runs in the UI process."""
	main = getattr(modul, "main", None)
	if not callable(main) or getattr(main, "_hds_fos", False):
		return

	def openPanel(*args, **kwargs):
		try:
			from importlib import import_module
			_aioCatalog(import_module("Plugins.SystemPlugins.PanelAIO.data.catalog"))
		except Exception as exc:
			_jurnal("PanelAIO", exc)
		return main(*args, **kwargs)

	openPanel._hds_fos = True
	modul.main = openPanel


ADAPTARI = {
	("Extensions", "SoundStream"): soundStream,
	("Extensions", "EPGTranslator"): epgTranslator,
	("SystemPlugins", "PanelAIO"): panelAIO,
	("Extensions", "NovalerStore"): novalerStore,
	("Extensions", "OAWeather"): oaweather,
	("Extensions", "IPTVPlayer"): e2iplayer,
	("SystemPlugins", "ObsidianFHD"): ajutorPaginiObsidian,
	("SystemPlugins", "xmlUpdate"): xmlUpdate,

	("Extensions", "LCD4linux"): lcd4linux,
	("Extensions", "freearhey"): freearhey,
	("Extensions", "E2iPTVLab"): e2iptvLab,
	("Extensions", "setupGlass17"): fullhdglass,
	("Extensions", "s4aUpdater"): s4aupdater,
	("Extensions", "m3u_services_converter"): m3uConverter,
	("Extensions", "vavoo"): vavoo,
	("Extensions", "Mizou1984Store"): mizouRetea,
	("Extensions", "TiviMateE2"): tivimate,
	("Extensions", "Filmon"): filmon,
	("Extensions", "WeatherPlugin"): weatherPlugin,
	("Extensions", "mmPicons"): mmPicons,
	("Extensions", "FlashOnline"): flashOnline,
}


def dupaImport(categorie, nume, modul):
	"""Called from PluginComponent after importing category/name plugin. Do not throw; returns received module."""
	adaptare = ADAPTARI.get((categorie, nume))
	if adaptare is not None and modul is not None:
		try:
			adaptare(modul)
		except Exception as exc:
			_jurnal(categorie, nume, exc)
	return modul
