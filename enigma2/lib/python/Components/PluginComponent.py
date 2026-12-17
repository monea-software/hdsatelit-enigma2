# Modificat de moneasoftware.com si hdsatelit.com, 2026
from os import path as os_path, listdir as os_listdir
from re import compile as re_compile, sub as re_sub
from time import monotonic
from traceback import print_exc
from types import ModuleType
from sys import modules as sys_modules, stdout

from Tools.Directories import fileExists
from Tools.Import import my_import
from Plugins.Plugin import PluginDescriptor
import keymapparser

# Ecranele imaginii cu Plugins() gol se importa numai din meniul lor.
# Nu au AUTOSTART, SESSIONSTART, setari sau keymap de legat la inventariere.
_NUMAI_LA_CERERE = frozenset((('Extensions', 'HdsImportSetari'), ('Extensions', 'HdsCutListEditor')))
_LA_SCANARE = frozenset((('Extensions', 'MediaPlayer'), ('Extensions', 'PicturePlayer')))

from Components.HdsReteaInterfata import pazeste as _pazesteReteauaInterfetei
_pazesteReteauaInterfetei()

# HDSatelit: un modul .so (sau o biblioteca prin ctypes) legat de alt Python nu se mai incarca in enigma2; importul lui
# da un ImportError (Components/HdsAltPython.py), nu o cadere mai tarziu in libpython-ul celuilalt Python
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


def _pluginPermis(categorie, nume):
	"""HDSatelit: in the safe mode started by enigma2.sh (HDS_MOD_SIGUR=1, Components/HdsModSigur.py) only the plugins
	that came with the image are loaded; the others stay installed. Outside safe mode nothing is imported here."""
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
	"""HDSatelit 0.7.8 (CM3): programul imaginii (enigma2-hdsatelit) de pe disc nu mai e cel care ruleaza
	(Components/HdsPluginExtern.imagineSchimbataPeDisc). False la orice eroare."""
	try:
		from Components.HdsPluginExtern import imagineSchimbataPeDisc
		return bool(imagineSchimbataPeDisc())
	except Exception as exc:
		print("[PluginComponent] programul imaginii schimbat pe disc:", exc)
		return False


def _cereRepornirea(amanate, motiv="pluginuri noi"):
	"""HDSatelit 0.7.8 (CM3): aceeasi stare ca dupa o actualizare instalata (repornirea ceruta, singura in standby).
	Nu arunca."""
	try:
		from Components import HdsActualizari
		HdsActualizari.cere_repornirea_imaginii(motiv + ": " + ", ".join(amanate))
		return True
	except Exception as exc:
		print("[PluginComponent] repornirea ceruta:", exc)
		return False


def numeFisierePlugin():
	"""Fisierele care fac dintr-un dosar un plugin: plugin.py, plugin.pyc, plugin.pyo si plugin compilat ca modul nativ (plugin.so,
	plugin.cpython-314-<arh>.so, plugin.abi3.so: Cython, cum vin unele pluginuri externe, de pilda WireGuard VPN 16.2). Fara modulele
	native, un asemenea plugin era sarit pe tacute: instalat, dar in nicio lista si fara motiv."""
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
	"""HDSatelit (AS130, Dreambox DM920 pornit din multiboot AlanTuring): dosarul e legat (mount) din flashul altei imagini
	(DreamOS), numai citire, si are doar cod compilat Python 2 (plugin.pyo, fara plugin.py sau plugin.pyc). In Python 3 nu se
	poate incarca, iar stergerea lui ar fi o scriere pe flashul celeilalte imagini; se sare fara fereastra la pornire."""
	try:
		if not os_path.ismount(dosar):
			return False
	except (OSError, ValueError):
		return False
	return fileExists(dosar + "/plugin.pyo") and not fileExists(dosar + "/plugin.py") and not fileExists(dosar + "/plugin.pyc")


def areFisierPlugin(dosar):
	"""Dosarul are un plugin de incarcat (oricare din numeFisierePlugin)."""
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


# mesajul Python pentru un modul lipsa
_MODUL_LIPSA = re_compile(r"No module named '([^']+)'")


def motivOm(mesaj):
	"""Mesajul tehnic al unei erori, pe intelesul omului: No module named 'six' -> Lipseste modulul six. Restul ramane cum
	e, numai primul rand. Numele modulului nu e neaparat numele pachetului opkg, deci nu ghicim ce e de instalat."""
	gasit = _MODUL_LIPSA.search(mesaj or "")
	if gasit:
		return _("Lipsește modulul %s") % gasit.group(1)
	return ((mesaj or "").splitlines() or [""])[0]


def _textEroare(exc):
	return str(exc) or type(exc).__name__


def _raporteazaIncarcare(categorie, nume, exc, etapa):
	"""Lista continua chiar daca raportorul nu poate porni."""
	try:
		from Components import HdsPluginExtern
		HdsPluginExtern.raporteazaIncarcare(categorie, nume, type(exc), exc,
			exc.__traceback__, etapa=etapa)
	except Exception as e:
		print("[PluginComponent] raportul incarcarii %s/%s: %s" % (
			categorie, nume, e))


def _copieDubla(categorie, nume):
	"""TEH0212A: dosarul bun ("SystemPlugins/X") cand categorie/nume e o copie fara pachet a unui plugin care e al unui
	pachet in alta categorie (Components/HdsPluginDublu.copieDubla), altfel "". Nu arunca."""
	try:
		from Components import HdsPluginDublu
		return HdsPluginDublu.copieDubla(categorie, nume)
	except Exception as exc:
		print("[PluginComponent] copia dubla %s/%s: %s" % (categorie, nume, exc))
		return ""


def _punereLaLoc(categorie, nume):
	"""TEH0212A: pachetul nostru al dosarului care a cazut, pus la loc din feedul semnat (HdsPluginDublu). Nu arunca."""
	try:
		from Components import HdsPluginDublu
		HdsPluginDublu.pornestePunereaLaLoc(categorie, nume)
	except Exception as exc:
		print("[PluginComponent] punerea la loc %s/%s: %s" % (categorie, nume, exc))


def _modulLipsa(exc):
	"""numele modulului dintr-un ModuleNotFoundError (None pentru orice alta eroare)"""
	if isinstance(exc, ImportError) and getattr(exc, "name", None) and _MODUL_LIPSA.search(str(exc)):
		return exc.name
	return None


def _faraDescriptoriGoi(plugins, nume):
	"""HDSatelit: Plugins() poate intoarce None sau o lista cu None, la pluginurile scrise pentru alte imagini acesta e semnul
	"nicio intrare pe acest aparat" (de pilda un ceas pentru un afisaj pe care receptorul nu-l are). Pe 0.7.0 un None ajungea la
	p.path = path si interfata cadea la fiecare pornire (5 caderi, apoi modul sigur). Acum None se sare, cu un
	rand in jurnal; pluginul ramane incarcat, cu descriptorii lui adevarati (sau fara niciunul)."""
	bune = [p for p in plugins if p is not None]
	if len(bune) != len(plugins):
		print("[PluginComponent] %s: Plugins() a dat %d intrari goale (None), sarite; raman %d" % (nume, len(plugins) - len(bune), len(bune)))
	return bune


def _ajutorFaraMeniu(categorie, nume, cale, modul):
	"""Ajutorul vechi isi instaleaza legaturile la import si declara explicit lipsa meniului."""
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


# versiunea celuilalt Python din mesajul pastrat in erori (Components/HdsAltPython.AltPython)
_ALT_PYTHON = re_compile(r"built for Python (\d+\.\d+), this image has Python (\d+\.\d+)")
_ALT_PYTHON_VECHI = re_compile(r"built for Python (\d+\.\d+) or older, this image has Python (\d+\.\d+)")
_ALT_PYTHON_ALTUL = re_compile(r"built for another Python, this image has Python (\d+\.\d+)")


def _altPython(exc):
	"""Exceptia cu modulul legat de alt Python (ea sau una din lantul ei), cand importul pluginului a cazut pe el;
	altfel None."""
	try:
		return HdsAltPython.exceptieDinLant(exc) if HdsAltPython is not None else None
	except Exception:
		return None


def _raporteazaAltPython(categorie, nume, exc):
	"""Raportul pluginurilor externe (Components/HdsPluginExtern), fara mesaj pe ecran: lista pluginurilor care nu s-au
	incarcat il arata deja. Nu arunca."""
	try:
		from Components import HdsPluginExtern
		HdsPluginExtern.raporteazaRefuz(categorie, nume, exc)
	except Exception as e:
		print("[PluginComponent] report for %s/%s: %r" % (categorie, nume, e))


# HDSatelit 0.8.0 (GLS2): pluginurile externe cu o adaptare in Components/HdsAdaptariPluginuri.py (ADAPTARI); modulul acela se
# importa numai dupa importul unuia din ele, deci fara ele nu se incarca nimic in plus
_CU_ADAPTARE = frozenset((("Extensions", "setupGlass17"), ("Extensions", "s4aUpdater"),
	("SystemPlugins", "xmlUpdate"),
	("Extensions", "E2iPTVLab"),
	("Extensions", "freearhey"),
	("Extensions", "m3u_services_converter"), ("Extensions", "vavoo"),
	("Extensions", "Mizou1984Store"), ("Extensions", "TiviMateE2"),
	("Extensions", "Filmon"), ("Extensions", "WeatherPlugin"), ("Extensions", "mmPicons"),
	("Extensions", "FlashOnline"), ("Extensions", "LCD4linux")))


def _adaptarePlugin(categorie, nume, plugin):
	"""HDSatelit 0.8.0 (GLS2): dupa importul pluginului, adaptarea lui, daca are una; altfel nimic. Nu arunca."""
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
		# LCD0612A: ca la celelalte adaptari, o eroare aici nu opreste pluginul; fara prindere, o versiune noua a
		# extensiei (contractul schimbat) o facea sa nu se mai incarce: ecranul color al Vu+ Duo2 stins si intrarea
		# ei disparuta din Setari. Pluginul ramane atunci fara arbitraj, ca inainte de AFS3011B.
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
	"""Fisierele .pyo detectate in lista trec prin verificarea bytecode a lui Python."""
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
			# Locul cautatorului standard este pastrat, cu o singura consultare.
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

	# Fisierele standard din TOATE directoarele au prioritate fata de .pyo,
	# inclusiv cand bytecode-ul se afla intr-un director anterior din __path__.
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
	"""HDSatelit: importul pluginului; unul care cade numai fiindca e scris in Python 2 se traduce in Python 3 o data, apoi se
	importa din nou (Components/HdsPython2Traducere.py). La fel unul care s-a incarcat, dar are cod de Python 2 in functii (se
	vede din sursa, o data pe versiunea fisierelor). Exceptia aruncata e a celui de-al doilea import cand pluginul tradus tot
	cade, ModuleNotFoundError('fissix') cand lipseste traducatorul (Components/HdsModuleLipsa.py il aduce din feed) sau
	Python2Netradus (mesajul pentru om); altfel exceptia primului import."""
	_instaleazaPyo()
	modul = ".".join(["Plugins", categorie, nume, "plugin"])
	if _compat and categorie == "Extensions" and nume in ("s4aUpdater", "IPaudioPro", "TiviMateE2", "NGsetting", "MovieBrowser", "JediEPGXtream", "OAWeather"):
		from Components.HdsAdaptariPluginuri import importaCompatibil
		return importaCompatibil(categorie, nume, lambda: _importaPlugin(categorie, nume, path, False), path=path)
	try:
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
	# s-a incarcat; codul de Python 2 din functii (cade abia la deschidere) se cauta in sursa o data pe versiunea fisierelor
	try:
		from Components import HdsPython2Traducere
	except Exception as e:
		print("[PluginComponent] traducatorul Python 2:", e)
		return plugin
	return HdsPython2Traducere.dupaImport(categorie, nume, path, plugin, lambda: my_import(modul))


def _verificaDescriptor(p):
	"""ce a intors Plugins(): descriptorul trebuie sa se poata pune in liste (getPlugins le sorteaza dupa weight)"""
	if not isinstance(p, PluginDescriptor):
		raise TypeError("Plugins() returned %s" % type(p).__name__)
	if not isinstance(getattr(p, "weight", 0), (int, float)):
		raise TypeError("weight must be a number: %r" % (p.weight,))


def _pasPornire(fel, plugin, t0):
	"""HDSatelit 0.7.5 (PRN): la prima citire (pornirea interfetei), un plugin care o tine mult intra in randul pornirii
	din jurnalul paznicului (Components/HdsPaznic.pasPornire). plugin: numele dosarului sau descriptorul. Nu arunca."""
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
		# de ce nu se poate deschide un plugin. Spre deosebire de warnings (coada ferestrelor de avertisment), acestea raman
		# dupa ce fereastra s-a inchis: erori, eroriTaste si amanate se refac la fiecare readPluginList
		self.erori = {}             # 'categorie/nume' -> {nume, path, fel, mesaj}; fel: import plugins fara_plugins descriptor mod_sigur alt_python
		self.eroriTaste = {}        # calea pluginului -> keymap.xml stricat; pluginul ramane in liste
		self.eroriDeschidere = {}   # calea pluginului -> ultima deschidere cazuta, pana la urmatoarea reusita (Plugins/Plugin.py)
		self.amanate = {}           # calea pluginului -> descriptorul care asteapta repornirea interfetei
		self.amanateToate = {}      # calea pluginului -> toti descriptorii lui amanati (activeazaAcum)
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
			# Un callback repetat nu poate elibera lucratorul generatiei noi.
			if self._verificareFisiereImagine is not cerere:
				return
			self._verificareFisiereImagine = False
			if generatie != self._generatieFisiereImagine:
				# O singura recitire, pentru ultima cerere, oricate s-au adunat.
				self._verificaFisiereImagine()
				return
			if rez is None:
				return
			vechi = set(self.fisiereImagineLipsa)
			self.fisiereImagineLipsa = rez
			noi = sorted(set(rez) - vechi)
			if noi:
				try:
					from Components.HdsPluginuriImagine import textFisiereImagine
					from Tools import Notifications
					from Screens.MessageBox import MessageBox
					Notifications.AddPopup(', '.join(noi[:6]) + '\n' + textFisiereImagine(),
						type=MessageBox.TYPE_WARNING, timeout=15, id='HdsFisiereImagine')
				except Exception as exc:
					print('[PluginComponent] avertizarea fisierelor imaginii:', type(exc).__name__)

		def lucru():
			try:
				# PRF0312B (03.12.2026): la pornirea interfetei verificarea (stat pe fiecare fisier al pachetului imaginii) lua
				# lacatul Python chiar dupa RunReactor, cand firul interfetei raspunde primei cereri web (17 din 39 de stive ale
				# lucratorului in primele 20 s pe .129); acum asteapta poarta pornirii (Components/HdsDateFundal), ca firele
				# grele. Dupa pornire (o recitire a listei) poarta e deschisa si verificarea merge imediat, ca inainte.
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
		# HDSatelit (AS193, tamiciav7, 24.11.2026): un descriptor adaugat de codul unui plugin deja incarcat (in afara
		# citirii listei, de pilda EPGImport cu "Arata EPG import acum in extensii" = Da, setExtensionsmenu) intra pe loc:
		# codul lui ruleaza deja, deci nu e nimic de repornit. Altfel randul aparea in lista ALBASTRA abia dupa repornirea
		# interfetei. needsRestart ramane numai pentru pluginurile noi gasite la citirea listei (readPluginList).
		citire = getattr(self, "_inCitire", 0) > 0
		if not citire and not self.firstRun and plugin in self.pluginList:
			# acelasi descriptor pus a doua oara la rulare (Da de doua ori): un singur rand, deci un singur Nu il scoate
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
			# numele aratat e al descriptorului cu ecran, cand pluginul are si altii (de fundal, de pilda)
			if plugin.path and (plugin.path not in self.amanate or self._areEcran(plugin)):
				self.amanate[plugin.path] = plugin
			if plugin.path:
				self.amanateToate.setdefault(plugin.path, []).append(plugin)

	def activeazaAcum(self, cai, session=None):
		"""HDSatelit: pluginurile din cai (nu s-au putut incarca la pornire fiindca le lipsea un modul, Components/HdsModuleLipsa.py,
		iar acum s-au incarcat) intra in liste fara repornirea interfetei, ca la pornire: AUTOSTART din addPlugin, apoi SESSIONSTART cu
		sesiunea. Nimic din ele nu rulase inainte, deci e acelasi drum ca la pornire, numai mai tarziu. Intoarce caile pornite."""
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
			if session is not None:
				for p in descriptori:
					if PluginDescriptor.WHERE_SESSIONSTART in p.where:
						try:
							p(reason=0, session=session)
						except Exception as exc:
							print("[PluginComponent] %s: pornirea (SESSIONSTART) a cazut: %s" % (cale, exc))
			pornite.append(cale)
		self.restartRequired = bool(self.amanate)
		return pornite
				
	def _areEcran(self, plugin):
		return PluginDescriptor.WHERE_EXTENSIONSMENU in plugin.where or PluginDescriptor.WHERE_PLUGINMENU in plugin.where

	def removePlugin(self, plugin):
		# HDSatelit (AS193): un descriptor care nu e in lista (amanat sau scos deja) nu mai da "list.remove(x): x not in
		# list" pluginului care il scoate (EPGImport setExtensionsmenu); se scoate si dintre cele amanate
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
			# restartRequired ramane cum era: il pune si programul imaginii schimbat pe disc (amanateImagine), fara amanate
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
		# Invalideaza inaintea importurilor, inclusiv daca recitirea esueaza.
		self._generatieFisiereImagine += 1
		# HDSatelit: the known heavy steps of some plugins (JediMakerXtream, Bouquet Maker Xtream) run on a worker
		# thread; the hook is in place before any plugin module is imported (Components/HdsFirPluginuri.py)
		try:
			from Components import HdsFirPluginuri
			HdsFirPluginuri.instaleaza()
		except Exception as exc:
			print("[PluginComponent] HdsFirPluginuri:", exc)
		# HDSatelit: bugetul verificarii din sursa a pluginurilor Python 2 pentru aceasta citire (Components/HdsPython2Traducere.py)
		try:
			from Components import HdsPython2Traducere
			HdsPython2Traducere.incepeCitirea()
		except Exception as exc:
			print("[PluginComponent] HdsPython2Traducere:", exc)
		# HDSatelit: NeoBoot (si orice plugin cu o traducere stricata) nu mai cade la import; mountpoint.sh gol facut pe 0.7.4
		# se reface (Components/HdsNeoBoot.py)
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
			# HDSatelit STK0512A: extensiile puse pe stick (Components/HdsAplicatiiStick) se leaga inainte de prima citire,
			# ca un stick montat azi in alt loc (/media/usb in loc de /media/hdd) sa le aduca de la pornire; numai legatura
			# stabila si destinatia opkg (reconcilierea intreaga ramane la pornirea sesiunii); fara stick legat nu face
			# nimic, iar cu stickul scos legaturile lor raman fara tinta si dosarele lor sunt sarite mai jos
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
		# HDSatelit: un plugin cazut la import pe un modul Python din feedul nostru il primeste singur (Components/HdsModuleLipsa.py)
		try:
			from Components import HdsModuleLipsa
			HdsModuleLipsa.dupaCitire(self)
		except Exception as exc:
			print("[PluginComponent] modulele lipsa:", exc)
		if HdsPycCompat is not None:
			HdsPycCompat.dupaCitire(self, directory)
		pregatit = sys_modules.get('Tools.HdsImportPregatit')
		if pregatit is not None:
			pregatit.pregateste()
		self._verificaFisiereImagine()

	def _citesteLista(self, directory, semn):
		categories = os_listdir(directory)

		new_plugins = [ ]
		self.erori = {}
		self.eroriTaste = {}
		self.amanate = {}
		self.amanateToate = {}
		self._scanareAmanata = {}
		# HDSatelit 0.7.8 (CM3): o citire ceruta cat interfata ruleaza (un panou strain dupa instalarea lui, schimbarea limbii,
		# un plugin care cere lista din nou), dupa ce un opkg a schimbat programul imaginii pe disc: un plugin neimportat inca
		# nu se mai importa in procesul vechi. Modulele lui native sunt facute pe programul nou (ServiceApp r11 pe enigma2 0.7.5:
		# "undefined symbol: _ZN7eThread4killEv" pe 19 receptoare). Pluginul asteapta repornirea interfetei
		# (fel repornire, ca un plugin amanat), fara fereastra de avertisment si fara raport; repornirea e ceruta ca dupa o
		# actualizare (Components/HdsActualizari.cere_repornirea_imaginii: ecranul, pagina web, singura in standby). Pluginurile
		# deja importate raman cum sunt; prima citire (pornirea interfetei) nu se atinge.
		imagineNoua = not self.firstRun and _imagineSchimbata()
		amanateImagine = []
		amanateCod = []

		for c in categories:
			directory_category = directory + c
			if not os_path.isdir(directory_category):
				continue
			for pluginname in os_listdir(directory_category):
				# Dosarele temporare ale actualizarilor si cache-ul Python nu sunt extensii active.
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
							# stiva cu randurile prea lungi taiate (un plugin cu codul ascuns intr-un rand umplea jurnalul la fiecare citire)
							try:
								from Components.HdsPluginExtern import stivaText
								print(stivaText(type(exc), exc, exc.__traceback__).rstrip("\n"))
							except Exception:
								from traceback import print_exception
								print_exception(type(exc), exc, exc.__traceback__, file=stdout)
							print("skipping plugin.")
							# TEH0212A (TODO 15.11 11:00, SAB): o copie pusa de un panou peste un plugin care e al unui pachet in alta
							# categorie (Extensions/ServiceApp fata de SystemPlugins/ServiceApp) nu e o eroare de raportat: se arata
							# in Extensii ca copie dubla, cu stergerea dintr-o apasare
							dublu = _copieDubla(c, pluginname)
							if dublu:
								print("[PluginComponent] %s/%s: copie dubla, straina (pluginul bun e %s); fara raport" % (c, pluginname, dublu))
								self._puneEroare(c, pluginname, path, "copie_dubla", dublu)
								continue
							alt = _altPython(exc)
							if alt is not None:
								# un modul al pluginului e facut pentru alt Python: nu s-a incarcat, interfata merge mai departe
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
								# scris in Python 2 si netradus: textul pentru om in lista pluginurilor care nu se deschid
								self.erori[c + "/" + pluginname]["python2"] = str(exc).split(" (", 1)[0]
							# raportul spune eroarea pluginului (cea de dinaintea traducerii), nu motivul nostru (netradus, motor lipsa)
							raport = exc
							if (python2 is not None or _modulLipsa(exc) == "fissix") and exc.__cause__ is not None:
								raport = exc.__cause__
							_raporteazaIncarcare(c, pluginname, raport, etapa)
							# TEH0212A: dosarul unui pachet din feedul nostru care cade (fisierele lui scrise peste de o copie fara
							# pachet, raportul 989445) se pune la loc din feed, o data pe versiune (Components/HdsPluginDublu.py)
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
		plugins_removed = [p for p in self.pluginList if not p.internal and p not in new_plugins]
		
		#ignore already installed but reloaded plugins
		for p in plugins_removed: 
			for pa in plugins_added:
				if pa.path == p.path and pa.where == p.where:
					pa.needsRestart = False

		for p in plugins_removed:
			self.removePlugin(p)

		# contor, nu bifa: o citire pornita din interiorul alteia (un AUTOSTART) nu scoate steagul celei de afara
		self._inCitire = getattr(self, "_inCitire", 0) + 1
		try:
			for p in plugins_added:
				if self.firstRun or p.needsRestart is False:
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
		"""Inventarul comun al pluginurilor cu ecran, acelasi in Extensii si aplicatii si in pagina web (lista tastei
		albastre ia din el numai pluginurile WHERE_EXTENSIONSMENU, HdsExtensiiLucru.pluginuriAlbastru):
		WHERE_EXTENSIONSMENU si WHERE_PLUGINMENU, fara dubluri. PluginDescriptor.__eq__ compara fnc: aceeasi actiune apare o
		data, iar doua functii ale aceluiasi plugin raman amandoua. WHERE_EXTENSIONSMENU primul, ca aceeasi actiune sa-si
		pastreze numele de acolo."""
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
			# modulul Python care lipseste (ModuleNotFoundError.name): Components/HdsModuleLipsa.py il poate aduce din feed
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
			# TEH0212A: copia pusa de un panou peste un plugin care e al unui pachet (mesaj = dosarul bun)
			return _("Duplicate copy from another image: the working plugin is %s") % eroare["mesaj"]
		if fel == "fara_plugins":
			return _("Nu s-a încărcat: %s") % _("Nu are funcția Plugins")
		if fel == "descriptor":
			return _("Nu s-a încărcat: %s") % _("Descriere greșită a pluginului")
		if fel == "repornire":
			# 0.7.8 (CM3): neincarcat fiindca programul imaginii s-a schimbat pe disc (_citesteLista)
			return _("Necesită repornirea interfeței")
		if eroare.get("modul") == "fissix":
			# motorul traducerii (python3-fissix, adus de HdsModuleLipsa cu harta): textul despre Python 2, nu "Lipsește modulul fissix"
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
			# MI6 0.7.5: modulul .so cere un nume din C-API-ul altui Python (Components/HdsAltPython.AltPythonSimbol)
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
		"""pentru un plugin strain care nu se incarca: drumul spre ce are imaginea in locul lui (VPN-ul, TODO 17.11 16:04,
		AS62; Media Center pentru pluginul Kodi, TODO 15.11 11:05, MCX), altfel ''"""
		try:
			from Components import HdsPluginExtern
			return HdsPluginExtern.sugestie(eroare.get("nume"), eroare.get("path"))
		except Exception:
			return ""

	def indisponibile(self):
		"""[{nume, path, fel, mesaj, motiv}], dupa nume: ce e pe receptor si nu se poate deschide acum. motiv = textul scurt
		pentru om, mesaj = textul tehnic ('' cand nu e). fel: cele din erori si repornire (plugin amanat)."""
		rez = [dict(e, motiv=self._motiv(e), sugestie=self._sugestie(e)) for e in self.erori.values()]
		for cale, p in self.amanate.items():
			rez.append({"nume": p.name or cale.rsplit("/", 1)[-1], "path": cale, "fel": "repornire", "mesaj": "",
				"motiv": _("Necesită repornirea interfeței")})
		rez.sort(key=lambda e: str(e["nume"]).lower())
		return rez

	def textMotiv(self, e):
		"""textul ferestrei de la OK pe un rand din indisponibile(): numele, motivul, apoi textul tehnic"""
		return "\n".join(x for x in (e["nume"], e["motiv"], e["mesaj"], e.get("sugestie")) if x)

	def getPluginsForMenu(self, menuid):
		res = [ ]
		for p in self.getPlugins(PluginDescriptor.WHERE_MENU):
			res += p(menuid) or []
		return res

	def reloadPlugins(self, dummy=False):
		"""Numele cerut de pluginuri: lista citita din nou."""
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
