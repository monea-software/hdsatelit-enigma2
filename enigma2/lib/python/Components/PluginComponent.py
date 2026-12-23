# Modified by moneasoftware.com and hdsatelit.com, 2026
from os import path as os_path, listdir as os_listdir
from re import compile as re_compile, sub as re_sub
from time import monotonic
from traceback import print_exc
from types import FunctionType, ModuleType
from sys import modules as sys_modules, stdout

from Tools.Directories import fileExists
from Tools.Import import my_import
from Plugins.Plugin import PluginDescriptor
import keymapparser

# Image screens without descriptors or startup actions load from their own menus.
# The former local list helper is superseded by the image setting.
_NUMAI_LA_CERERE = frozenset((('Extensions', 'HdsImportSetari'), ('Extensions', 'HdsCutListEditor'),
	('Extensions', 'HdsIPAudioAscunse')))
_LA_SCANARE = frozenset((('Extensions', 'MediaPlayer'), ('Extensions', 'PicturePlayer')))

from Components.HdsReteaInterfata import pazeste as _pazesteReteauaInterfetei
_pazesteReteauaInterfetei()

# HDSatelit: A .so module (or library via ctypes) linked to another Python no longer loads in enigma2; its import
# raises an ImportError (Components/HdsAltPython.py), not a later crash in the other Python's libpython.
try:
	from Components import HdsAltPython
	HdsAltPython.pazeste()
except Exception as _exc:
	HdsAltPython = None
	print("[PluginComponent] the guard for modules of another Python is not set:", _exc)

try:
	from Components import HdsPycCompat
	HdsPycCompat.instaleaza()
except Exception as _exc:
	HdsPycCompat = None
	print("[PluginComponent] bytecode compatibility:", _exc)


def _scalaFontVechi():
	"""Allow one-argument font calls when an older skin module is still loaded."""
	skin = sys_modules.get("skin")
	if not isinstance(skin, ModuleType):
		return
	font = vars(skin).get("parseFont")
	# The old startup timer wraps the parser once. Keep it and any imported references.
	if isinstance(font, FunctionType) and getattr(font, "_hdsMasuraPornire", False):
		font = getattr(font, "__wrapped__", None)
	if not isinstance(font, FunctionType) or font.__defaults__ is not None or font.__globals__ is not vars(skin):
		return
	code = font.__code__
	if (code.co_name == "parseFont" and code.co_argcount == 2 and not code.co_kwonlyargcount
			and code.co_varnames[:2] == ("s", "scale")):
		font.__defaults__ = (((1, 1), (1, 1)),)


def _pluginPermis(categorie, nume):
	"""Check crash evidence only in safe mode. Normal startup needs no extra imports."""
	from os import environ
	if environ.get("HDS_MOD_SIGUR") != "1":
		return True
	try:
		from Components import HdsModSigur
		return HdsModSigur.pluginPermis(categorie, nume)
	except Exception as exc:
		print("[PluginComponent] safe mode check failed, plugin %s/%s loaded: %s" % (categorie, nume, exc))
		return True


def _imagineSchimbata():
	"""HDSatelit 0.7.8 (CM3): The image program (enigma2-hdsatelit) on disk is not the one running
	(Components/HdsPluginExtern.imagineSchimbataPeDisc). False on any error."""
	try:
		from Components.HdsPluginExtern import imagineSchimbataPeDisc
		return bool(imagineSchimbataPeDisc())
	except Exception as exc:
		print("[PluginComponent] programul imaginii schimbat pe disc:", exc)
		return False


def _cereRepornirea(amanate, motiv="pluginuri noi"):
	"""HDSatelit 0.7.8 (CM3): Same state as after an installed update (reboot required, only in standby). Does
	not throw."""
	try:
		from Components import HdsActualizari
		HdsActualizari.cere_repornirea_imaginii(motiv + ": " + ", ".join(amanate))
		return True
	except Exception as exc:
		print("[PluginComponent] repornirea ceruta:", exc)
		return False


def numeFisierePlugin():
	"""Files that make a folder a plugin: plugin.py, plugin.pyc, plugin.pyo, and plugin compiled as a native module (plugin.so,
	plugin.cpython-314-<arch>.so, plugin.abi3.so: Cython, as some external plugins come, e.g., WireGuard VPN 16.2). Without native
	modules, such a plugin was silently skipped: installed, but in no list and for no reason."""
	try:
		from importlib.machinery import EXTENSION_SUFFIXES
	except ImportError:
		EXTENSION_SUFFIXES = [".so"]
	nume = ["plugin.pyc", "plugin.pyo", "plugin.py"]
	nume.extend("plugin" + s for s in EXTENSION_SUFFIXES if ("plugin" + s) not in nume)
	if "plugin.so" not in nume:
		nume.append("plugin.so")
	return tuple(nume)


_FISIERE_PLUGIN = numeFisierePlugin()


def pluginDinAltSistem(dosar):
	"""HDSatelit (AS130, Dreambox DM920 started from multiboot AlanTuring): folder is mounted from another image's flash
	(DreamOS), read-only, and has only Python 2 compiled code (plugin.pyo, no plugin.py or plugin.pyc). It cannot be loaded
	in Python 3, and deleting it would be a write to the other image's flash; it is skipped without a window at boot."""
	try:
		if not os_path.ismount(dosar):
			return False
	except (OSError, ValueError):
		return False
	return fileExists(dosar + "/plugin.pyo") and not fileExists(dosar + "/plugin.py") and not fileExists(dosar + "/plugin.pyc")


def areFisierPlugin(dosar):
	"""The folder has a plugin to load (any of numeFisierePlugin)."""
	for n in _FISIERE_PLUGIN:
		if fileExists(dosar + "/" + n):
			return True
	try:
		for n in os_listdir(os_path.join(dosar, "__pycache__")):
			if re_compile(r"^plugin\.cpython-3(?:11|12)(?:\.opt-[12])?\.pyc$").match(n):
				return True
	except OSError:
		pass
	return False


# Python message for a missing module.
_MODUL_LIPSA = re_compile(r"No module named '([^']+)'")


def motivOm(mesaj):
	"""Technical error message in plain language: No module named 'six' -> Missing module six. The rest remains as is, only
	the first line. The module name is not necessarily the opkg package name, so we do not guess what to install."""
	gasit = _MODUL_LIPSA.search(mesaj or "")
	if gasit:
		return _("Lipsește modulul %s") % gasit.group(1)
	return ((mesaj or "").splitlines() or [""])[0]


def _textEroare(exc):
	return str(exc) or type(exc).__name__


def _raporteazaIncarcare(categorie, nume, exc, etapa):
	"""The list continues even if the reporter cannot start."""
	try:
		from Components import HdsPluginExtern
		HdsPluginExtern.raporteazaIncarcare(categorie, nume, type(exc), exc,
			exc.__traceback__, etapa=etapa)
	except Exception as e:
		print("[PluginComponent] raportul incarcarii %s/%s: %s" % (
			categorie, nume, e))


def _copieDubla(categorie, nume):
	"""TEH0212A: Good folder ("SystemPlugins/X") when category/name is a package-less copy of a plugin belonging to a package
	in another category (Components/HdsPluginDublu.copieDubla), otherwise "". Does not throw."""
	try:
		from Components import HdsPluginDublu
		return HdsPluginDublu.copieDubla(categorie, nume)
	except Exception as exc:
		print("[PluginComponent] copia dubla %s/%s: %s" % (categorie, nume, exc))
		return ""


def _punereLaLoc(categorie, nume):
	"""TEH0212A: Our package of the folder that crashed, restored from the signed feed (HdsPluginDublu). Does not throw."""
	try:
		from Components import HdsPluginDublu
		HdsPluginDublu.pornestePunereaLaLoc(categorie, nume)
	except Exception as exc:
		print("[PluginComponent] punerea la loc %s/%s: %s" % (categorie, nume, exc))


def _modulLipsa(exc):
	"""Module name from a ModuleNotFoundError (None for any other error)."""
	if isinstance(exc, ImportError) and getattr(exc, "name", None) and _MODUL_LIPSA.search(str(exc)):
		return exc.name
	return None


def _faraDescriptoriGoi(plugins, nume):
	"""HDSatelit: Plugins() can return None or a list with None; for plugins written for other images, this is the "no
	entry on this device" sign (e.g., a clock for a display the receiver does not have). On 0.7.0, a None reached p.path =
	path and the interface crashed at every boot (5 crashes, then safe mode). Now None is skipped, with a
	line in the log; the plugin remains loaded with its true descriptors (or none at all)."""
	bune = [p for p in plugins if p is not None]
	if len(bune) != len(plugins):
		print("[PluginComponent] %s: Plugins() a dat %d intrari goale (None), sarite; raman %d" % (nume, len(plugins) - len(bune), len(bune)))
	return bune


def _ajutorFaraMeniu(categorie, nume, cale, modul):
	"""Old help installs its links on import and explicitly declares the menu missing."""
	if (categorie, nume) != ("Extensions", "HdsFix") or getattr(modul, "autostart", None) is not False:
		return False
	hook = getattr(modul, "hook", None)
	if not isinstance(hook, ModuleType) or getattr(modul, "__name__", None) != "Plugins.Extensions.HdsFix.plugin" or \
			getattr(hook, "__name__", None) != "Plugins.Extensions.HdsFix.hook" or \
			not all(callable(getattr(hook, metoda, None)) for metoda in ("instaleaza", "dupaupdate")):
		return False
	try:
		return os_path.realpath(os_path.dirname(hook.__file__)) == os_path.realpath(cale)
	except (AttributeError, TypeError, ValueError):
		return False


# Version of the other Python from the message preserved in errors (Components/HdsAltPython.AltPython).
_ALT_PYTHON = re_compile(r"built for Python (\d+\.\d+), this image has Python (\d+\.\d+)")
_ALT_PYTHON_VECHI = re_compile(r"built for Python (\d+\.\d+) or older, this image has Python (\d+\.\d+)")
_ALT_PYTHON_ALTUL = re_compile(r"built for another Python, this image has Python (\d+\.\d+)")


def _altPython(exc):
	"""Exception with the module linked to another Python (it or one in its chain), when the plugin import failed on it;
	otherwise None."""
	try:
		return HdsAltPython.exceptieDinLant(exc) if HdsAltPython is not None else None
	except Exception:
		return None


def _raporteazaAltPython(categorie, nume, exc):
	"""External plugin report (Components/HdsPluginExtern), without on-screen message: the list of plugins that failed to load
	already shows it. Does not throw."""
	try:
		from Components import HdsPluginExtern
		HdsPluginExtern.raporteazaRefuz(categorie, nume, exc)
	except Exception as e:
		print("[PluginComponent] report for %s/%s: %r" % (categorie, nume, e))


# HDSatelit 0.8.0 (GLS2): External plugins with an adaptation in Components/HdsAdaptariPluginuri.py (ADAPTARI); that module is
# imported only after importing one of them, so without them, nothing extra is loaded.
_CU_ADAPTARE = frozenset((("Extensions", "setupGlass17"), ("Extensions", "s4aUpdater"),
	("Extensions", "SoundStream"),
	("Extensions", "EPGTranslator"),
	("SystemPlugins", "PanelAIO"),
	("SystemPlugins", "xmlUpdate"),
	("Extensions", "E2iPTVLab"),
	("Extensions", "freearhey"),
	("Extensions", "NovalerStore"),
	("Extensions", "m3u_services_converter"), ("Extensions", "vavoo"),
	("Extensions", "Mizou1984Store"), ("Extensions", "TiviMateE2"),
	("Extensions", "Filmon"), ("Extensions", "WeatherPlugin"), ("Extensions", "mmPicons"),
	("Extensions", "FlashOnline"), ("Extensions", "LCD4linux")))


def _adaptarePlugin(categorie, nume, plugin):
	"""HDSatelit 0.8.0 (GLS2): After plugin import, its adaptation, if it has one; otherwise nothing. Does not throw."""
	if categorie == "Extensions" and "sub" in nume.lower() and "translat" in nume.lower():
		try:
			from Components.HdsOcrExtensii import adapteaza
			adapteaza(plugin)
		except Exception as exc:
			print("[PluginComponent] subtitle OCR:", exc)
	if (categorie, nume) == ("Extensions", "EPGImport"):
		from Components.HdsGhidInternet import adapteazaImportator
		if not adapteazaImportator(plugin):
			print("[PluginComponent] EPG Import: contractul configuratiei nu este recunoscut")
	if (categorie, nume) == ("Extensions", "SimpleZOOMPanel"):
		try:
			from Components.HdsPanelCron import adapteaza
			adapteaza(plugin)
		except Exception as e:
			print("[PluginComponent] programarea panoului:", e)
	if (categorie, nume) == ("Extensions", "Wireguard"):
		try:
			from Components.HdsWireguardPornire import adapteaza
			adapteaza(plugin)
		except Exception as exc:
			print("[PluginComponent] pornire Wireguard:", exc)
	if (categorie, nume) == ("Extensions", "PantaSatDAB"):
		try:
			from Components.HdsDabListe import adapteaza
			adapteaza(plugin)
		except Exception as e:
			print("[PluginComponent] listele DAB:", e)
	if (categorie, nume) == ("Extensions", "LCD4linux"):
		# LCD0612A: As with other adaptations, an error here does not stop the plugin; without catching, a new version
		# of the extension (changed contract) caused it to stop loading: Vu+ Duo2 color screen off and its entry
		# disappeared from Settings. The plugin then remains without arbitration, as before AFS3011B.
		try:
			from Components.HdsAfisajStapan import adapteaza
			adapteaza(plugin)
		except Exception as e:
			print("[PluginComponent] arbitrajul afisajului pentru LCD4linux:", e)
	if (categorie, nume) == ("Extensions", "Levi45Addons"):
		try:
			from Components.HdsCatalogPlugin import adapteaza
			adapteaza(plugin)
			from Components.HdsConsolaPlugin import adapteaza as adapteazaConsola
			adapteazaConsola(plugin)
		except Exception as e:
			print("[PluginComponent] catalogul de categorii:", e)
	if (categorie, nume) == ("Extensions", "AlternativeSoftCamManager"):
		try:
			from Components.HdsSelectieModul import adapteaza
			adapteaza(plugin)
		except Exception as e:
			print("[PluginComponent] selectia modulului de acces:", e)
	if (categorie, nume) == ("Extensions", "LinuxsatPanel"):
		try:
			from Components.HdsArhivaIptv import adapteaza
			adapteaza(plugin)
		except Exception as e:
			print("[PluginComponent] arhiva optionala IPTV:", e)
	if (categorie, nume) == ("Extensions", "DreamExplorer"):
		try:
			from Components.HdsDosarPlugin import adapteaza
			adapteaza(plugin)
		except Exception as e:
			print("[PluginComponent] directorul managerului de fisiere:", e)
	if (categorie, nume) in _CU_ADAPTARE:
		try:
			from Components import HdsAdaptariPluginuri
			plugin = HdsAdaptariPluginuri.dupaImport(categorie, nume, plugin)
		except Exception as e:
			print("[PluginComponent] adaptarea pluginului %s/%s:" % (categorie, nume), e)
	return plugin


def _instaleazaPyo():
	""".pyo files detected in the list pass through Python's bytecode verification."""
	from importlib import machinery, util
	from sys import meta_path
	if any(getattr(f, "hdsPyo", False) for f in meta_path):
		return

	class Cautator:
		hdsPyo = True

		def invalidate_caches(self):
			machinery.PathFinder.invalidate_caches()

		def find_distributions(self, context=None):
			return machinery.PathFinder.find_distributions(context)

		def find_spec(self, fullname, path=None, target=None):
			# The standard finder location is kept, with a single consultation.
			existent = machinery.PathFinder.find_spec(fullname, path, target)
			if (not fullname.startswith("Plugins.") or path is None
					or (existent is not None and existent.loader is not None)):
				return existent
			nume = fullname.rsplit(".", 1)[-1]
			for dosar in path:
				for cale, pachet in ((os_path.join(dosar, nume, "__init__.pyo"), True),
						(os_path.join(dosar, nume + ".pyo"), False)):
					if fileExists(cale):
						loader = machinery.SourcelessFileLoader(fullname, cale)
						return util.spec_from_file_location(fullname, cale, loader=loader,
							submodule_search_locations=[os_path.dirname(cale)] if pachet else None)
			return existent

	# Standard files in ALL directories take precedence over .pyo,
	# including when the bytecode is in a previous directory in __path__.
	if machinery.PathFinder in meta_path:
		meta_path[meta_path.index(machinery.PathFinder)] = Cautator()
	else:
		meta_path.append(Cautator())


def _alternativaPlugin(categorie, nume, path, exc):
	if (categorie, nume) == ("Extensions", "EPGSearch"):
		from Components.HdsEpgSearchCompat import dinEroare
	elif (categorie, nume) == ("Extensions", "Tuxtxt"):
		from Components.HdsTuxtxtCompat import dinEroare
	else:
		return None
	alt = None
	if HdsPycCompat is not None:
		alt = HdsPycCompat.refuzProvizoriu(exc) if getattr(exc, "hdsPyc", False) else HdsPycCompat.refuzRecuperat(path, exc)
	if alt is None:
		alt = _altPython(exc)
	compatibil = dinEroare(path, alt)
	if compatibil is None:
		return None
	if getattr(alt, "hdsPycRecuperat", False):
		_raporteazaIncarcare(categorie, nume, exc, "import")
		try:
			from Components import HdsModuleLipsa
			HdsModuleLipsa.cere(exc, path, nume, "incarcare")
		except Exception as eroare:
			print("[PluginComponent] dependinta originalului recuperat:", eroare)
	elif not getattr(exc, "hdsPyc", False):
		_raporteazaAltPython(categorie, nume, alt)
	return compatibil


def _importaPlugin(categorie, nume, path, _compat=True):
	"""HDSatelit: plugin import; one that fails only because it is written in Python 2 is translated to Python 3 once, then re-imported
	(Components/HdsPython2Traducere.py). Same for one that loaded but contains Python 2 code in functions (detected from source,
	once per file version). The exception thrown is from the second import when the translated plugin still fails,
	ModuleNotFoundError('fissix') when the translator is missing (Components/HdsModuleLipsa.py fetches it from the feed) or
	Python2Netradus (human-readable message); otherwise, the first import exception."""
	_instaleazaPyo()
	modul = ".".join(["Plugins", categorie, nume, "plugin"])
	if _compat and categorie == "Extensions" and nume in ("s4aUpdater", "IPaudioPro", "TiviMateE2", "NGsetting", "MovieBrowser", "JediEPGXtream", "OAWeather", "MyTranslator"):
		from Components.HdsAdaptariPluginuri import importaCompatibil
		return importaCompatibil(categorie, nume, lambda: _importaPlugin(categorie, nume, path, False), path=path)
	try:
		if (categorie, nume) == ("Extensions", "IPAudioPlus"):
			try:
				from Components.HdsIPAudio import pregatesteListePlus
				pregatesteListePlus()
			except Exception as exc:
				print("[PluginComponent] IPAudioPlus lists:", exc)
		if (categorie, nume) == ("Extensions", "IPTVPlayer"):
			from Components.HdsAdaptariPluginuri import pregatesteE2iPlayer
			pregatesteE2iPlayer(path)
		if (categorie, nume) == ("Extensions", "OpenMultiboot"):
			from Components.HdsAlegerePornirePlugin import pregateste as pregatesteAlegere
			pregatesteAlegere(categorie, nume, path)
		if categorie == "Extensions" and nume in ("xtraEvent", "m2b"):
			from Components.HdsFilmePlugin import pregateste as pregatesteFilme
			pregatesteFilme(categorie, nume, path)
		if (categorie, nume) == ("Extensions", "NGsetting"):
			from Components.HdsSelectiePlugin import pregateste as pregatesteSelectie
			pregatesteSelectie(categorie, nume, path)
		if (categorie, nume) == ("Extensions", "XKlass"):
			from Components.HdsIntroPlugin import pregateste as pregatesteIntro
			pregatesteIntro(categorie, nume, path)
		if (categorie, nume) == ("Extensions", "s4aUpdater"):
			from Components.HdsLegaturiPlugin import pregateste as pregatesteLegaturi
			pregatesteLegaturi()
		if categorie == "Extensions" and nume in ("PlutoTV", "UltraStalker"):
			from Components.HdsSpatiuPlugin import pregateste
			pregateste(categorie, nume)
		plugin = my_import(modul)
		if (categorie, nume) == ("Extensions", "EPGImport"):
			try:
				from Components.HdsEpgImportDiagnostic import instaleaza as diagnosticEpg
				diagnosticEpg(plugin)
			except Exception as diagnostic:
				print("[PluginComponent] diagnosticul ghidului:", type(diagnostic).__name__)
	except Exception as exc:
		if categorie == "Extensions" and nume in ("EPGSearch", "Tuxtxt"):
			try:
				compatibil = _alternativaPlugin(categorie, nume, path, exc)
				if compatibil is not None:
					return compatibil
			except Exception as eroareCompat:
				print("[PluginComponent] functia proprie alternativa:", eroareCompat)
		if getattr(exc, "hdsPyc", False):
			raise
		try:
			from Components import HdsPython2Traducere
		except Exception as e:
			print("[PluginComponent] traducatorul Python 2:", e)
			raise exc
		plugin = HdsPython2Traducere.incearca(categorie, nume, path, exc, lambda: my_import(modul))
		if plugin is None:
			raise
		return plugin
	# loaded; Python 2 code in functions (fails only on opening) is checked in the source once per file version
	try:
		from Components import HdsPython2Traducere
	except Exception as e:
		print("[PluginComponent] traducatorul Python 2:", e)
		return plugin
	return HdsPython2Traducere.dupaImport(categorie, nume, path, plugin, lambda: my_import(modul))


def _verificaDescriptor(p):
	"""what Plugins() returned: the descriptor must be list-compatible (getPlugins sorts them by weight)"""
	if not isinstance(p, PluginDescriptor):
		raise TypeError("Plugins() returned %s" % type(p).__name__)
	if not isinstance(getattr(p, "weight", 0), (int, float)):
		raise TypeError("weight must be a number: %r" % (p.weight,))


def _pasPornire(fel, plugin, t0):
	"""HDSatelit 0.7.5 (PRN): on first read (interface startup), a slow plugin enters the startup queue in
	the watchdog log (Components/HdsPaznic.pasPornire). plugin: folder name or descriptor. Do not throw."""
	try:
		secunde = monotonic() - t0
		from Components import HdsPaznic
		if secunde >= HdsPaznic.PRAG_PAS_PORNIRE_S:
			nume = plugin if isinstance(plugin, str) else ((getattr(plugin, "path", None) or "").rstrip("/").rsplit("/", 1)[-1]
				or getattr(plugin, "name", "?"))
			HdsPaznic.pasPornire(fel, nume, secunde)
	except Exception:
		pass


class _SemnRecitire:
	"""HDSatelit: the plugin list read again while the interface runs (a plugin asks for it, the list after an install), on the main
	thread. A plugin that was not imported yet can stay long in its import (a large file compiled for the first time, a disk enumerated
	at import), the heartbeat stops and the watchdog (Components/HdsPaznic.py) would take that for a hang. The busy sign tells it to
	wait, with a limit: HdsPaznic.DURATA_PLUGINURI_S for one plugin and TOTAL_PLUGINURI_S for the whole read, so a plugin that never
	returns is still stopped, and the watchdog log names it. The reason is pluginuri:<folder>. Never raises."""

	def __init__(self):
		self.paznic = None
		try:
			from Components import HdsPaznic
			self.paznic = HdsPaznic
			self.inceput = monotonic()
			HdsPaznic.ocupat(HdsPaznic.CHEIE_PLUGINURI, HdsPaznic.MOTIV_PLUGINURI, min(HdsPaznic.DURATA_PLUGINURI_S, HdsPaznic.TOTAL_PLUGINURI_S))
		except Exception as exc:
			print("[PluginComponent] busy sign:", exc)

	def plugin(self, categorie, nume):
		"""Before the import of one plugin; one already imported comes back at once and changes nothing."""
		if self.paznic is None or ".".join(["Plugins", categorie, nume, "plugin"]) in sys_modules:
			return
		try:
			ramas = self.paznic.TOTAL_PLUGINURI_S - (monotonic() - self.inceput)
			if ramas > 0:
				motiv = "%s:%s" % (self.paznic.MOTIV_PLUGINURI, re_sub(r"[^A-Za-z0-9_.-]", "", nume))
				self.paznic.ocupat(self.paznic.CHEIE_PLUGINURI, motiv, min(self.paznic.DURATA_PLUGINURI_S, ramas))
		except Exception as exc:
			print("[PluginComponent] busy sign:", exc)

	def gata(self):
		if self.paznic is not None:
			self.paznic.liber(self.paznic.CHEIE_PLUGINURI)


class PluginComponent:
	firstRun = True
	restartRequired = False
	
	def __init__(self):
		self.plugins = {}
		self.pluginList = [ ]
		self.installedPluginList = [ ]
		self._dupaBataie = {}
		# why a plugin cannot be opened. Unlike warnings (warning window queue), these remain after window is
		# closed: errors, eroriTaste and deferred ones are remade at every readPluginList
		self.erori = {}             # 'category/name' -> {name, path, type, message}; type: import plugins fara_plugins descriptor mod_sigur alt_python
		self.eroriTaste = {}        # plugin path -> corrupted keymap.xml; plugin remains in lists
		self.eroriDeschidere = {}   # plugin path -> last opening failed, until next success (Plugins/Plugin.py)
		self.amanate = {}           # plugin path -> descriptor waiting for interface restart
		self.amanateToate = {}      # plugin path -> all its deferred descriptors (activeazaAcum)
		self._codAmanateAnuntate = set()
		self._incompatibileAnuntate = set()
		self.fisiereImagineLipsa = []
		self._verificareFisiereImagine = False
		self._generatieFisiereImagine = 0
		try:
			from Components.HdsCodPlugin import RegistruCodPlugin
			self._codIncarcat = RegistruCodPlugin()
		except ImportError:
			self._codIncarcat = None
		self.setPluginPrefix("Plugins.")
		self.resetWarnings()

	def setPluginPrefix(self, prefix):
		self.prefix = prefix

	def _verificaFisiereImagine(self):
		self._generatieFisiereImagine += 1
		if self._verificareFisiereImagine:
			return
		try:
			from twisted.internet import reactor
		except ImportError:
			return
		generatie = self._generatieFisiereImagine
		cerere = object()
		self._verificareFisiereImagine = cerere

		def gata(rez):
			# A repeated callback cannot release the new generation worker.
			if self._verificareFisiereImagine is not cerere:
				return
			self._verificareFisiereImagine = False
			if generatie != self._generatieFisiereImagine:
				# A single re-read, for the last request, regardless of how many have accumulated.
				self._verificaFisiereImagine()
				return
			if rez is None:
				return
			vechi = set(self.fisiereImagineLipsa)
			self.fisiereImagineLipsa = rez
			noi = sorted(set(rez) - vechi)
			if noi:
				try:
					from Components.HdsPluginuriImagine import numePluginuri, textFisiereImagine
					from Tools import Notifications
					from Screens.MessageBox import MessageBox
					Notifications.AddPopup(', '.join(numePluginuri(noi)[:6]) + '\n' + textFisiereImagine(),
						type=MessageBox.TYPE_WARNING, timeout=15, id='HdsFisiereImagine')
				except Exception as exc:
					print('[PluginComponent] avertizarea fisierelor imaginii:', type(exc).__name__)

		def lucru():
			try:
				# PRF0312B (03.12.2026): at interface startup, the check (stat on every file of the image package) grabbed the
				# Python lock right after RunReactor, when the interface thread responds to the first web request (17 out of 39
				# worker stacks in the first 20s on .129); now it waits for the startup gate (Components/HdsDateFundal), like
				# heavy threads. After startup (a list re-read), the gate is open and the check runs immediately, as before.
				from Components import HdsDateFundal
				HdsDateFundal.asteaptaPornirea()
			except Exception as exc:
				print('[PluginComponent] poarta pornirii:', type(exc).__name__)
			try:
				from Components.HdsPluginuriImagine import verificaFisiereImagine, CooperareInventar, VerificareDepasita
				try:
					rez = verificaFisiereImagine(cooperare=CooperareInventar(
						lambda: generatie == self._generatieFisiereImagine))
				except VerificareDepasita:
					rez = None
			except Exception as exc:
				print('[PluginComponent] verificarea fisierelor imaginii:', type(exc).__name__)
				rez = None
			reactor.callFromThread(gata, rez)

		try:
			reactor.callInThread(lucru)
		except Exception:
			self._verificareFisiereImagine = False

	def _codPluginSchimbat(self, categorie, nume):
		try:
			return self._codIncarcat is not None and self._codIncarcat.schimbat(categorie, nume)
		except Exception as exc:
			print("[PluginComponent] identitatea codului incarcat:", exc)
			return False

	def _tineMinteCod(self, categorie, nume, modul, path):
		try:
			if self._codIncarcat is not None:
				self._codIncarcat.retine(categorie, nume, modul, path)
		except Exception as exc:
			print("[PluginComponent] identitatea codului importat:", exc)

	def addPlugin(self, plugin):
		# HDSatelit (AS193, tamiciav7, 24.11.2026): a descriptor added by the code of an already loaded plugin (outside list
		# reading, e.g., EPGImport with "Show EPG import now in extensions" = Yes, setExtensionsmenu) enters immediately: its
		# code is already running, so there is nothing to restart. Otherwise, the row appeared in the BLUE list only after an
		# interface restart. needsRestart remains only for new plugins found during list reading (readPluginList).
		citire = getattr(self, "_inCitire", 0) > 0
		if not citire and not self.firstRun and plugin in self.pluginList:
			# same descriptor added a second time at runtime (Yes twice): a single row, so only one No removes it
			return
		if self.firstRun or plugin.needsRestart is False or not citire:
			self.pluginList.append(plugin)
			for x in plugin.where:
				self.plugins.setdefault(x, []).append(plugin)
				if x == PluginDescriptor.WHERE_AUTOSTART:
					t0 = monotonic()
					plugin(reason=0)
					if self.firstRun:
						_pasPornire("autostart", plugin, t0)
		else:
			self.restartRequired = True
			# the displayed name is that of the descriptor with a screen, when the plugin has others (e.g., background ones)
			if plugin.path and (plugin.path not in self.amanate or self._areEcran(plugin)):
				self.amanate[plugin.path] = plugin
			if plugin.path:
				self.amanateToate.setdefault(plugin.path, []).append(plugin)

	def activeazaAcum(self, cai, session=None):
		"""HDSatelit: plugins from paths (could not load at startup due to a missing module, Components/HdsModuleLipsa.py, but
		now loaded) enter lists without interface restart, like at startup: AUTOSTART from addPlugin, then SESSIONSTART with the
		session. None of them had run before, so it is the same path as at startup, just later. Returns the started paths."""
		pornite = []
		for cale in cai:
			descriptori = self.amanateToate.pop(cale, [])
			if not descriptori:
				continue
			self.amanate.pop(cale, None)
			for p in descriptori:
				p.needsRestart = False
				if p in self.pluginList:
					continue
				try:
					self.addPlugin(p)
				except Exception as exc:
					print("[PluginComponent] %s: pornirea (AUTOSTART) a cazut: %s" % (cale, exc))
			self._pornesteSesiunea(cale, descriptori, session)
			pornite.append(cale)
		self.restartRequired = bool(self.amanate)
		return pornite

	def _pornesteSesiunea(self, cale, descriptori, session):
		if session is not None:
			for p in descriptori:
				if PluginDescriptor.WHERE_SESSIONSTART in p.where:
					try:
						p(reason=0, session=session)
					except Exception as exc:
						print("[PluginComponent] %s: pornirea (SESSIONSTART) a cazut: %s" % (cale, exc))
				
	def _areEcran(self, plugin):
		return PluginDescriptor.WHERE_EXTENSIONSMENU in plugin.where or PluginDescriptor.WHERE_PLUGINMENU in plugin.where

	def removePlugin(self, plugin):
		# HDSatelit (AS193): a descriptor not in the list (deferred or already removed) no longer triggers "list.remove(x): x not in
		# list" for the plugin removing it (EPGImport setExtensionsmenu); it is also removed from the deferred ones
		if plugin not in self.pluginList:
			lista = self.amanateToate.get(plugin.path) if plugin.path else None
			if lista and plugin in lista:
				lista.remove(plugin)
				if not lista:
					self.amanateToate.pop(plugin.path, None)
			if plugin.path and self.amanate.get(plugin.path) is plugin:
				self.amanate.pop(plugin.path, None)
				if lista:
					self.amanate[plugin.path] = lista[0]
			# restartRequired remains as it was: set by image program changed on disk (amanateImagine), without deferred ones
			return
		self.pluginList.remove(plugin)
		self.eroriDeschidere.pop(plugin.path, None)
		for x in plugin.where:
			if plugin in self.plugins.get(x, ()):
				self.plugins[x].remove(plugin)
			if x == PluginDescriptor.WHERE_AUTOSTART:
				plugin(reason=1)

	def readPluginList(self, directory):
		"""enumerates plugins"""
		_scalaFontVechi()
		# Invalidate before imports, including if the re-read fails.
		self._generatieFisiereImagine += 1
		if self.firstRun:
			try:
				from Components import HdsJurnalDosare
				HdsJurnalDosare.start(directory)
			except Exception as exc:
				print("[PluginComponent] HdsJurnalDosare:", exc)
		# HDSatelit: the known heavy steps of some plugins (JediMakerXtream, Bouquet Maker Xtream) run on a worker
		# thread; the hook is in place before any plugin module is imported (Components/HdsFirPluginuri.py)
		try:
			from Components import HdsFirPluginuri
			HdsFirPluginuri.instaleaza()
		except Exception as exc:
			print("[PluginComponent] HdsFirPluginuri:", exc)
		# HDSatelit: budget for checking Python 2 plugins from source for this read (Components/HdsPython2Traducere.py)
		try:
			from Components import HdsPython2Traducere
			HdsPython2Traducere.incepeCitirea()
		except Exception as exc:
			print("[PluginComponent] HdsPython2Traducere:", exc)
		# HDSatelit: NeoBoot (and any plugin with a broken translation) no longer fails on import; empty mountpoint.sh created on 0.7.4
		# is rebuilt (Components/HdsNeoBoot.py)
		try:
			from Components import HdsNeoBoot
			HdsNeoBoot.pregateste()
		except Exception as exc:
			print("[PluginComponent] HdsNeoBoot:", exc)
		# HDSatelit: /etc/opkg/all-feed.conf, which plugins made for OE-Alliance images read while they load
		# (Components/HdsPluginuriExterne.py); before the first read, so it is there on the start after an update
		if self.firstRun:
			try:
				from Components import HdsPluginuriExterne
				scrise = HdsPluginuriExterne.pune_fisierele_compat()
				if scrise:
					print("[PluginComponent] fisierele pentru pluginurile altor imagini:", ", ".join(scrise))
			except Exception as exc:
				print("[PluginComponent] HdsPluginuriExterne:", exc)
			# HDSatelit STK0512A: extensions placed on a stick (Components/HdsAplicatiiStick) are linked before the first read, so
			# a stick mounted today in a different location (/media/usb instead of /media/hdd) brings them in from startup; only
			# stable link and opkg destination (full reconciliation remains at session startup); does nothing without a linked
			# stick, and with the stick removed their links remain broken and their folders are skipped further down
			try:
				from Components import HdsAplicatiiStick
				HdsAplicatiiStick.reparaRepede()
			except Exception as exc:
				print("[PluginComponent] HdsAplicatiiStick:", exc)
		# the first read is the start of the interface, before the first heartbeat
		semn = None if self.firstRun else _SemnRecitire()
		try:
			self._citesteLista(directory, semn)
		finally:
			if semn is not None:
				semn.gata()
		self._dupaCitire(directory)
		pregatit = sys_modules.get('Tools.HdsImportPregatit')
		if pregatit is not None:
			pregatit.pregateste()
		self._verificaFisiereImagine()

	def _dupaCitire(self, directory):
		# Missing dependencies and incompatible bytecode also need recovery after a delayed import.
		try:
			from Components import HdsModuleLipsa
			HdsModuleLipsa.dupaCitire(self)
		except Exception as exc:
			print("[PluginComponent] modulele lipsa:", exc)
		if HdsPycCompat is not None:
			HdsPycCompat.dupaCitire(self, directory)

	def _amanaImport(self, directory, nume):
		"""Keep pending extensions out of full rescans until the startup loop takes them."""
		if self.firstRun:
			try:
				from Components import HdsPaznic
				if HdsPaznic.memoriePutina():
					self._dupaBataie[nume] = directory
			except Exception as exc:
				print("[PluginComponent] memory profile unavailable:", exc)
				return False
		return self._dupaBataie.get(nume) == directory

	def dupaPrimaBataie(self, session):
		"""Finish startup on the GUI thread, yielding between slow imports before any menu opens."""
		for nume in tuple(self._dupaBataie):
			directory = self._dupaBataie.pop(nume)
			semn = _SemnRecitire()
			inceput = monotonic()
			try:
				descriptori = self._citesteLista(directory, semn, nume)
				descriptori.sort(key=lambda p: p.weight)
				self._pornesteSesiunea(nume, descriptori, session)
				if "Extensions/" + nume in self.erori:
					self._dupaCitire(directory)
			finally:
				semn.gata()
				print("[PluginComponent] %s: startup after heartbeat %.2f s" % (nume, monotonic() - inceput))
			yield False

	def _citesteLista(self, directory, semn, numai=None):
		# A resumed import must neither clear other diagnostics nor remove unrelated descriptors.
		if numai is None:
			categories = os_listdir(directory)
			self.erori = {}
			self.eroriTaste = {}
			self.amanate = {}
			self.amanateToate = {}
			self._scanareAmanata = {}
		else:
			categories = ("Extensions",)
		new_plugins = [ ]
		# HDSatelit 0.7.8 (CM3): a read requested while the interface is running (a foreign panel after installation, language
		# change, a plugin requesting the list again), after an opkg changed the image program on disk: a plugin not yet imported
		# is no longer imported in the old process. Its native modules are built for the new program (ServiceApp r11 on enigma2 0.7.5:
		# "undefined symbol: _ZN7eThread4killEv" on 19 receivers). The plugin waits for an interface restart
		# (restart type, like a deferred plugin), without a warning window and without a report; restart is requested as after
		# an update (Components/HdsActualizari.cere_repornirea_imaginii: screen, web page, only in standby). Already imported
		# plugins remain as they are; the first read (interface startup) is not touched.
		imagineNoua = not self.firstRun and _imagineSchimbata()
		amanateImagine = []
		amanateCod = []

		for c in categories:
			directory_category = directory + c
			if not os_path.isdir(directory_category):
				continue
			for pluginname in (numai,) if semn is not None and numai else os_listdir(directory_category):
				# Update temporary folders and Python cache are not active extensions.
				if pluginname.startswith(".") or pluginname == "__pycache__":
					continue
				if (c, pluginname) in _NUMAI_LA_CERERE:
					continue
				path = directory_category + "/" + pluginname
				if (c, pluginname) in _LA_SCANARE:
					self._scanareAmanata[(c, pluginname)] = path
					continue
				if os_path.isdir(path):
					if areFisierPlugin(path):
						if pluginDinAltSistem(path):
							print("[PluginComponent] sarit: %s/%s e pluginul altei imagini, legat din flash, numai Python 2 (plugin.pyo)" % (c, pluginname))
							continue
						if not _pluginPermis(c, pluginname):
							self._puneEroare(c, pluginname, path, "mod_sigur")
							continue
						# Only measured, slow UI extensions. Never postpone unknown startup services.
						if (c == "Extensions" and pluginname in ("IPaudioPro", "MagicPanelMax")
								and self._amanaImport(directory, pluginname)):
							continue
						if imagineNoua and ".".join(["Plugins", c, pluginname, "plugin"]) not in sys_modules:
							self._puneEroare(c, pluginname, path, "repornire")
							amanateImagine.append(c + "/" + pluginname)
							continue
						verifica_cod = getattr(self, "_codPluginSchimbat", None)
						if not self.firstRun and verifica_cod is not None and verifica_cod(c, pluginname):
							self._puneEroare(c, pluginname, path, "repornire")
							amanateCod.append(c + "/" + pluginname)
							continue
						etapa = "import"
						if semn is not None:
							semn.plugin(c, pluginname)
						t0 = monotonic()
						try:
							plugin = _importaPlugin(c, pluginname, path)
							plugin = _adaptarePlugin(c, pluginname, plugin)
							tine_minte_cod = getattr(self, "_tineMinteCod", None)
							if tine_minte_cod is not None:
								tine_minte_cod(c, pluginname, plugin, path)
							if verifica_cod is not None and verifica_cod(c, pluginname):
								self._puneEroare(c, pluginname, path, "repornire")
								amanateCod.append(c + "/" + pluginname)
								continue

							if "Plugins" not in plugin.__dict__:
								if _ajutorFaraMeniu(c, pluginname, path, plugin):
									print("[PluginComponent] HdsFix: ajutor fara meniu incarcat.")
									continue
								print("Plugin %s doesn't have 'Plugin'-call." % (pluginname))
								self._puneEroare(c, pluginname, path, "fara_plugins")
								try:
									raise RuntimeError("Pluginul nu are functia Plugins")
								except RuntimeError as exc:
									_raporteazaIncarcare(c, pluginname, exc, "fara_plugins")
								continue

							etapa = "plugins"
							plugins = plugin.Plugins(path=path)

							# allow single entry not to be a list
							if not isinstance(plugins, list):
								plugins = [ plugins ]
							plugins = _faraDescriptoriGoi(plugins, c + "/" + pluginname)

							etapa = "descriptor"
							for p in plugins:
								_verificaDescriptor(p)
								p.path = path
								p.updateIcon(path)
						except Exception as exc:
							if getattr(exc, "hdsPyc", False):
								self._puneEroare(c, pluginname, path, "pyc_adaptare", str(exc))
								continue
							print("Plugin ", c + "/" + pluginname, "failed to load:", exc)
							# stack with overly long rows truncated (a plugin with code hidden in one row filled the log on every read)
							try:
								from Components.HdsPluginExtern import stivaText
								print(stivaText(type(exc), exc, exc.__traceback__).rstrip("\n"))
							except Exception:
								from traceback import print_exception
								print_exception(type(exc), exc, exc.__traceback__, file=stdout)
							print("skipping plugin.")
							# TEH0212A (TODO 15.11 11:00, SAB): a copy placed by a panel over a plugin that belongs to a package in another
							# category (Extensions/ServiceApp vs SystemPlugins/ServiceApp) is not an error to be reported: it shows in
							# Extensions as a duplicate copy, with deletion in one press
							dublu = _copieDubla(c, pluginname)
							if dublu:
								print("[PluginComponent] %s/%s: copie dubla, straina (pluginul bun e %s); fara raport" % (c, pluginname, dublu))
								self._puneEroare(c, pluginname, path, "copie_dubla", dublu)
								continue
							alt = _altPython(exc)
							if alt is not None:
								# a plugin module is built for a different Python: it did not load, interface continues
								self._puneEroare(c, pluginname, path, "alt_python", _textEroare(alt))
								self._avertizeazaIncompatibil(c, pluginname)
								_raporteazaAltPython(c, pluginname, alt)
								continue
							try:
								from Components.HdsPluginExtern import motivIncompatibil, PLUGINURI_IMAGINE
								incompatibil = c + "/" + pluginname not in PLUGINURI_IMAGINE and motivIncompatibil(exc)
							except Exception:
								incompatibil = False
							if incompatibil:
								self._puneEroare(c, pluginname, path, "incompatibil", str(incompatibil))
								self._avertizeazaIncompatibil(c, pluginname)
								_raporteazaIncarcare(c, pluginname, exc, etapa)
								continue
							self.warnings.append( (c + "/" + pluginname, str(exc)) )
							self._puneEroare(c, pluginname, path, etapa, _textEroare(exc), _modulLipsa(exc))
							python2 = getattr(exc, "python2", None)
							if python2 is not None:
								# written in Python 2 and untranslated: human-readable text in the list of plugins that do not open
								self.erori[c + "/" + pluginname]["python2"] = str(exc).split(" (", 1)[0]
							# the report states the plugin error (the one before translation), not our reason (untranslated, missing engine)
							raport = exc
							if (python2 is not None or _modulLipsa(exc) == "fissix") and exc.__cause__ is not None:
								raport = exc.__cause__
							_raporteazaIncarcare(c, pluginname, raport, etapa)
							# TEH0212A: the folder of a package from our feed that fails (its files overwritten by a copy without a
							# package, report 989445) is restored from the feed, once per version (Components/HdsPluginDublu.py)
							_punereLaLoc(c, pluginname)
							continue

						new_plugins.extend(plugins)
						if self.firstRun:
							_pasPornire("import", pluginname, t0)

						compatTuxtxt = (c, pluginname) == ("Extensions", "Tuxtxt") and getattr(plugin, "hdsTuxtxtCompat", False)
						compatEpg = (c, pluginname) == ("Extensions", "EPGSearch") and getattr(plugin, "hdsEpgSearchCompat", False)
						if not (compatTuxtxt or compatEpg) and fileExists(path + "/keymap.xml"):
							try:
								keymapparser.readKeymap(path + "/keymap.xml")
							except Exception as exc:
								print("keymap for plugin %s/%s failed to load: " % (c, pluginname), exc)
								self.warnings.append( (c + "/" + pluginname, str(exc)) )
								self.eroriTaste[path] = _textEroare(exc)
								_raporteazaIncarcare(c, pluginname, exc, "keymap")

		if amanateImagine:
			print("[PluginComponent] programul imaginii s-a schimbat pe disc sub interfata: pluginurile noi asteapta repornirea "
				"interfetei: %s" % ", ".join(amanateImagine))
			self.restartRequired = True
			_cereRepornirea(amanateImagine)
		if amanateCod:
			self.restartRequired = True
			noi = [n for n in amanateCod if n not in self._codAmanateAnuntate]
			if noi and _cereRepornirea(noi, "pluginuri actualizate"):
				self._codAmanateAnuntate.update(noi)

		# build a diff between the old list of plugins and the new one
		# internally, the "fnc" argument will be compared with __eq__
		plugins_added = [p for p in new_plugins if p not in self.pluginList]
		plugins_removed = [] if numai is not None else [p for p in self.pluginList if not p.internal and p not in new_plugins]
		
		#ignore already installed but reloaded plugins
		for p in plugins_removed: 
			for pa in plugins_added:
				if pa.path == p.path and pa.where == p.where:
					pa.needsRestart = False

		for p in plugins_removed:
			self.removePlugin(p)

		# counter, not checkbox: a read started from within another (an AUTOSTART) does not clear the flag of the outer one
		self._inCitire = getattr(self, "_inCitire", 0) + 1
		try:
			for p in plugins_added:
				if numai is not None:
					# Still a startup descriptor, even though firstRun is over.
					p.needsRestart = False
					try:
						self.addPlugin(p)
					except Exception as exc:
						print("[PluginComponent] %s: AUTOSTART failed: %s" % (numai, exc))
				elif self.firstRun or p.needsRestart is False:
					self.addPlugin(p)
				else:
					for installed_plugin in self.installedPluginList:
						if installed_plugin.path == p.path:
							if installed_plugin.where == p.where:
								p.needsRestart = False
					self.addPlugin(p)
		finally:
			self._inCitire -= 1
						
		if self.firstRun:
			self.firstRun = False
			self.installedPluginList = self.pluginList
		return plugins_added

	def getPlugins(self, where):
		"""Get list of plugins in a specific category"""

		if not isinstance(where, list):
			where = [ where ]
		if PluginDescriptor.WHERE_FILESCAN in where:
			amanate = getattr(self, "_scanareAmanata", {})
			self._scanareAmanata = {}
			for (categorie, nume), cale in amanate.items():
				if not _pluginPermis(categorie, nume) or not areFisierPlugin(cale):
					continue
				try:
					modul = _importaPlugin(categorie, nume, cale)
					for p in modul.Plugins(path=cale):
						p.path = cale
						self.addPlugin(p)
				except Exception as eroare:
					print("[PluginComponent] file scan %s: %s" % (nume, eroare))
		res = [ ]

		for x in where:
			res.extend(self.plugins.get(x, [ ]))
		res.sort(key=lambda x:x.weight)
		return res

	def pluginuriDeDeschis(self):
		"""Common inventory of plugins with screens, same in Extensions and applications and on the web page (blue
		button list takes only WHERE_EXTENSIONSMENU plugins, HdsExtensiiLucru.pluginuriAlbastru):
		WHERE_EXTENSIONSMENU and WHERE_PLUGINMENU, without duplicates. PluginDescriptor.__eq__ compares fnc: the same action
		appears once, and two functions of the same plugin both remain. WHERE_EXTENSIONSMENU first, so the same action
		keeps its name from there."""
		res = [ ]
		for x in (PluginDescriptor.WHERE_EXTENSIONSMENU, PluginDescriptor.WHERE_PLUGINMENU):
			for p in self.plugins.get(x, [ ]):
				if p not in res:
					res.append(p)
		res.sort(key=lambda x:x.weight)
		return res

	def _puneEroare(self, categorie, nume, cale, fel, mesaj="", modul=None):
		self.erori[categorie + "/" + nume] = {"nume": nume, "path": cale, "fel": fel, "mesaj": mesaj}
		if modul:
			# missing Python module (ModuleNotFoundError.name): Components/HdsModuleLipsa.py can fetch it from the feed
			self.erori[categorie + "/" + nume]["modul"] = modul

	def _avertizeazaIncompatibil(self, categorie, nume):
		cheie = categorie + "/" + nume
		if cheie not in self._incompatibileAnuntate:
			self._incompatibileAnuntate.add(cheie)
			self.warnings.append((cheie, self._motiv(self.erori[cheie])))

	def _motiv(self, eroare):
		fel = eroare["fel"]
		if fel == "incompatibil":
			return _("Plugin extern incompatibil (neîncărcat): %s") % eroare["mesaj"]
		if fel == "pyc_adaptare" and HdsPycCompat is not None:
			return HdsPycCompat.textStare(eroare["path"]) or eroare["mesaj"]
		if fel == "mod_sigur":
			return _("Oprit în modul sigur")
		if fel == "copie_dubla":
			# TEH0212A: copy placed by a panel over a plugin that belongs to a package (message = correct folder)
			return _("Duplicate copy from another image: the working plugin is %s") % eroare["mesaj"]
		if fel == "fara_plugins":
			return _("Nu s-a încărcat: %s") % _("Nu are funcția Plugins")
		if fel == "descriptor":
			return _("Nu s-a încărcat: %s") % _("Descriere greșită a pluginului")
		if fel == "repornire":
			# 0.7.8 (CM3): not loaded because the image program changed on disk (_readList)
			return _("Necesită repornirea interfeței")
		if eroare.get("modul") == "fissix":
			# translation engine (python3-fissix, brought by HdsModuleLipsa with map): text about Python 2, not "Module fissix missing"
			return _("Nu s-a încărcat: %s") % _("scris pentru Python 2; traducătorul nu e instalat încă")
		if eroare.get("modul"):
			try:
				from Components import HdsModuleLipsa
				text = HdsModuleLipsa.textStare(eroare["modul"])
				if text:
					return text
			except Exception as exc:
				print("[PluginComponent] starea modulului lipsa:", exc)
		if fel == "alt_python":
			m = _ALT_PYTHON.search(eroare["mesaj"] or "")
			if m:
				return _("Nu s-a încărcat: %s") % (_("făcut pentru Python %s, imaginea are Python %s") % m.groups())
			# MI6 0.7.5: .so module requests a name from the C-API of another Python (Components/HdsAltPython.AltPythonSimbol)
			m = _ALT_PYTHON_VECHI.search(eroare["mesaj"] or "")
			if m:
				return _("Nu s-a încărcat: %s") % (_("făcut pentru Python %s sau mai vechi, imaginea are Python %s") % m.groups())
			m = _ALT_PYTHON_ALTUL.search(eroare["mesaj"] or "")
			if m:
				return _("Nu s-a încărcat: %s") % (_("făcut pentru altă versiune de Python, imaginea are Python %s") % m.group(1))
		if eroare.get("python2"):
			return _("Nu s-a încărcat: %s") % eroare["python2"]
		try:
			from Components import HdsPython2Traducere
			if HdsPython2Traducere.eTradus(eroare["path"]):
				return _("Tradus din Python 2; nu s-a încărcat: %s") % motivOm(eroare["mesaj"])
		except Exception as exc:
			print("[PluginComponent] starea traducerii:", exc)
		return _("Nu s-a încărcat: %s") % motivOm(eroare["mesaj"])

	def _sugestie(self, eroare):
		"""for a foreign plugin that does not load: path to what the image has in its place (VPN, TODO 17.11 16:04,
		AS62; Media Center for Kodi plugin, TODO 15.11 11:05, MCX), otherwise ''"""
		try:
			from Components import HdsPluginExtern
			return HdsPluginExtern.sugestie(eroare.get("nume"), eroare.get("path"))
		except Exception:
			return ""

	def indisponibile(self):
		"""[{name, path, type, message, reason}], by name: what is on the receiver and cannot be opened now. reason = short human-readable
		text, message = technical text ('' when none). type: those from errors and restart (deferred plugin)."""
		rez = [dict(e, motiv=self._motiv(e), sugestie=self._sugestie(e)) for e in self.erori.values()]
		for cale, p in self.amanate.items():
			rez.append({"nume": p.name or cale.rsplit("/", 1)[-1], "path": cale, "fel": "repornire", "mesaj": "",
				"motiv": _("Necesită repornirea interfeței")})
		rez.sort(key=lambda e: str(e["nume"]).lower())
		return rez

	def textMotiv(self, e):
		"""window text from OK on a row in unavailable(): name, reason, then technical text"""
		return "\n".join(x for x in (e["nume"], e["motiv"], e["mesaj"], e.get("sugestie")) if x)

	def getPluginsForMenu(self, menuid):
		res = [ ]
		for p in self.getPlugins(PluginDescriptor.WHERE_MENU):
			res += p(menuid) or []
		return res

	def reloadPlugins(self, dummy=False):
		"""Name requested by plugins: list read again."""
		from Tools.Directories import resolveFilename, SCOPE_PLUGINS
		self.clearPluginList()
		self.readPluginList(resolveFilename(SCOPE_PLUGINS))

	def clearPluginList(self):
		self.pluginList = []
		self.plugins = {}

	def shutdown(self):
		for p in self.pluginList[:]:
			self.removePlugin(p)

	def resetWarnings(self):
		self.warnings = [ ]

	def getNextWakeupTime(self):
		wakeup = -1
		for p in self.pluginList:
			current = p.getWakeupTime()
			if current > -1 and (wakeup > current or wakeup == -1):
				wakeup = current
		return int(wakeup)

plugins = PluginComponent()
