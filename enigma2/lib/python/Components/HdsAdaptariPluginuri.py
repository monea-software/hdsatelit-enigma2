# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAdaptariPluginuri.py: adaptari legate de un plugin extern anume, chemate de Components/PluginComponent.py numai dupa
# importul acelui plugin (0.8.0). Cu pluginul neinstalat nu se intampla nimic: modulul nici nu se importa.
#
# Tema FullHDGlass (pachetul autorului, pluginul ei de setari Plugins/Extensions/setupGlass17): pe imaginile pe care nu le
# recunoaste, patru setari ale ei rescriu fisiere ale imaginii (Screens/Menu.py inlocuit de meniul ei la tipul de meniu cu
# iconite, Screens/ChannelSelection.py la "2xOK", /usr/share/enigma2/encoding.conf la "user encoding", Screens/ServiceScan.py
# la "lista lunga" de la cautare). Pe imaginile OE-Alliance pe care le sustine autorul, aceleasi functii intorc False si sting
# setarea. Aici facem la fel: fisierele imaginii raman ale imaginii, tema si restul setarilor ei merg neschimbate.
# Functiile temei se cauta dupa nume; daca o versiune noua le redenumeste, jurnalul spune ce lipseste.
#
# Nu importa nimic din enigma2 la incarcare (probele de pe PC).

ETICHETA = "[HdsAdaptariPluginuri]"

# numele functiei din pluginul temei -> setarea pe care o stinge (None: nicio setare), ca ramura temei pentru imaginile sustinute
FULLHDGLASS_FARA_RESCRIERI = (
	("setMenuPyo", None),        # Screens/Menu.py
	("chnlSelPatch", 62),        # Screens/ChannelSelection.py
	("setEncodingUser", 59),     # /usr/share/enigma2/encoding.conf
	("chckFifo", 67),            # Screens/ServiceScan.py
)


_BIBLIOTECI_NATIVE = {}


def _pregatesteIPaudio(path):
	"""Modulul pentru FFmpeg 9 foloseste swr_convert fara DT_NEEDED pentru resampler."""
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
			# Incarcatorul poate cere biblioteca din feed pe aceeasi cale ca orice DT_NEEDED lipsa.
			raise ImportError(str(eroare)) from eroare


def importaCompatibil(categorie, nume, importa, path=None):
	"""Importul unui instalator vechi primeste numai local o creare idempotenta a legaturilor."""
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
				# O alta tinta, un fisier normal sau o cale relativa la dir_fd ramane eroare.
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


def _importaBranding(importa):
	"""Modulul de identitate lipsa al extensiei foloseste datele reale ale imaginii."""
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
	# Incarcatoarele normale si fisierul real al extensiei au prioritate.
	cautator = Branding()
	sys.meta_path.append(cautator)
	try:
		return importa()
	finally:
		if cautator in sys.meta_path:
			sys.meta_path.remove(cautator)


def _importaStructura(nume, importa):
	"""Compatibilitate in memorie numai pentru versiunile cu structura verificata."""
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
	"""Cititorul imaginii pentru liste vechi: UTF-8 valid ramane identic, octetii vechi sunt Latin-1.

		Doar citirea listelor de canale. Fisierele, scrierea si codecs global raman identice.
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
	"""Cititor local numai la importul paginii extensiei, inclusiv daca pagina se importa lenes."""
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
	"""Setarea config.plugins.setupGlass17.par<numar> pusa pe False si salvata, ca in tema. Nu arunca."""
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
	"""Pluginul de setari al temei FullHDGlass: functiile care rescriu fisiere ale imaginii devin inerte. Intoarce lista numelor
	care lipsesc din modul (gol: toate gasite). Nu arunca."""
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
	# "2xOK" nu se mai ofera in ecranul ei de setari, ca pe imaginile sustinute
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


# s4aUpdater (liste de canale si OSCam, adus de AIO Panel; AS169 si AS172, ndairou, SF8008, 24.11.2026): autostart() deschide
# la pornirea sesiunii ecranul s4aUpdaterBoot, care n-are skin, n-are ActionMap si nu se inchide niciodata; sta nevazut peste
# InfoBar si ia toate tastele (MENU, EXIT nu mai merg). Treaba lui e numai sa ruleze comanda de pornire din main.cfg (primul
# rand "S:...:...:comanda"). Aici autostart face acelasi lucru fara ecran; comanda ruleaza ca in plugin (os.system, pe loc).
S4A_SEPARATOR = ":"


def _s4aComandaPornire(modul):
	"""Comanda de pornire din <pluginpath>/main.cfg, ca s4aUpdaterBoot.__init__; None daca primul rand nu e "S"."""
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
	"""s4aUpdater: autostart fara ecranul s4aUpdaterBoot. Intoarce True daca a inlocuit autostart. Nu arunca."""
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
	"""Fisierul de stare pickle este binar, chiar daca extensia veche cere modul text."""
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
	"""Citeste numai doua valori text din instalator; continutul nu se executa."""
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
	"""Lista goala nu are rand de deschis; verificarea versiunii accepta si ghilimele duble."""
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
	"""Contractul metadatelor: durata unui episod poate veni ca numar sau lista."""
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
	"""Acopera si importul amanat al metadatelor, fara rescrierea extensiei."""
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


# (categoria, dosarul pluginului) -> adaptarea
def filmon(modul):
	"""EXIT ramane disponibil inainte de primul raspuns cu lista grupurilor."""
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
	"""Un serviciu fara informatii CAID are o lista goala pentru convertor."""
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


def nitroTemp(modul):
	"""Adresa locala vine din fotografia retelei, inclusiv cand ruta lipseste."""
	clasa = getattr(modul, "NitroTemp", None)
	text = getattr(clasa, "text", None)
	if not isinstance(text, property) or not callable(text.fget) or getattr(text.fget, "hdsIplocal", False):
		return
	def getText(ecran):
		if getattr(ecran, "converter_arguments", None) != "Iplocal":
			return text.fget(ecran)
		from Components.Converter.HdsCommon import net_default
		return net_default()[1] or ""
	getText.hdsIplocal = True
	clasa.getText = getText
	clasa.text = property(getText, text.fset, text.fdel, text.__doc__)


def flashOnline(modul):
	"""Citirea versiunii se inchide sigur si nu tine interfata in asteptarea retelei."""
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
	"""Numarul locurilor reflecta lista reala, inclusiv dupa iesirea din configurare."""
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
	"""Descarcarea nu mai livreaza progres sau rezultate catre ecranul inchis."""
	import threading
	clasa = getattr(modul, "MMarkPiconScreen", None)
	vechi = getattr(clasa, "__init__", None)
	if not callable(vechi) or getattr(vechi, "hdsDescarcareVie", False):
		return
	def init(ecran, *args, **kwargs):
		# Reactorul se obtine pe firul interfetei, inainte sa porneasca descarcarea.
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
	"""Dosarul inregistrarilor nu depinde de un import local din alta ramura."""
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
	"""Tastele de navigare asteapta selectia listei fara sa inventeze un canal."""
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


def mizouRetea(modul):
	from Components.HdsReteaInterfata import adapteazaMizou
	numar = adapteazaMizou(modul)
	_jurnal("Mizou1984Store: verificari de versiune pe lucrator:", numar)


# IPAudioPro: nicio adaptare pe plugin (05.12.2026, QPP0512A). Pana atunci aici se invelea sessionstart-ul lui (ca sa puna la
# loc alegerea Timeshift pe care o forteaza) si se rescria exemplul din /etc/enigma2/IPAudioPro.json. Licenta autorului (din
# 02.12) nu da voie la modificari, iar regula e ca pluginurile altora nu le modificam; ramane numai _pregatesteIPaudio, care
# pregateste imaginea (libswresample in proces) inainte de import, fara sa atinga pluginul.


def ajutorPaginiObsidian(modul):
	"""Paginile de aspect primesc sursele din initializatorul propriu al temei."""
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


def lcd4linuxNumar(modul):
	"""Numarul serviciului curent vine din acelasi motor ca afisajul si pagina sa web."""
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
		# LCN0412A (AS422, Duo2 cu 13.402 servicii): numaratoarea pluginului, cu acelasi rezultat, dintr-un index tinut minte
		# (Components/HdsNumarCanalPlugin.py), nu din toate buchetele la fiecare apel; functia lui numai unde indexul nu merge
		try:
			from Components.HdsNumarCanalPlugin import numarCaInBuchete
		except Exception:
			return original(ref)
		return numarCaInBuchete(ref, original)

	numar._hds_numar = True
	modul.getNumber = numar


# HLB0312A (HDD0312A, proba B2 pe .129): E2iPlayer bufereaza din fabrica live HLS (config.plugins.iptvplayer.
# buforowanie_m3u8 = Da) si cere pentru buffer ~1,5 GB liberi in bufferingPath (sau in /tmp, unde il muta singur cand nu
# vede disc); pe receptoarele fara disc, pornite din memoria interna, canalul nu porneste. Cu bufferul oprit canalul merge
# direct (exteplayer3, sub 6 s). Adaptarea: numai cand omul n-a ales nimic (valoarea din fabrica) si locul bufferului nu are
# BUFFER_HLS_MB liberi, bufferul HLS se opreste PENTRU ACEASTA PORNIRE (in memorie): nu se scrie in setari, iar daca
# meniul pluginului salveaza fara ca omul sa fi schimbat randul, alegerea de sesiune nu devine preferinta. Descarcarile
# si celelalte setari ale pluginului raman neatinse; cu disc potrivit, bufferul ramane.
BUFFER_HLS_MB = 1536


def _locLiberMb(cale):
	"""MB liberi pe partitia cailor `cale` (primul parinte care exista; legaturile moarte se urca), None daca nu se stie"""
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
	"""E2iPlayer: live HLS direct, fara bufferul pe disc, cand nu e loc pentru el si omul n-a ales singur (HLB0312A)"""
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
		return          # omul a ales (Da sau Nu) sau bufferul e deja oprit

	def valoare(nume, implicit):
		try:
			return getattr(setari, nume).value or implicit
		except (AttributeError, KeyError):
			return implicit
	# locul in care bufereaza pluginul: bufferingPath cand dosarul exista (discul), altfel TmpDir (acolo il muta singur
	# cand nu gaseste dosarul sau discul; /hdd mort pe receptoarele fara disc)
	cale = valoare("bufferingPath", "")
	efectiv = cale if exista(cale) else valoare("TmpDir", "/tmp/")
	mb = liber(efectiv)
	if mb is not None and mb >= BUFFER_HLS_MB:
		return          # bufferul are loc: ramane cum l-a lasat pluginul
	rand.value = False
	rand.hdsSesiune = True

	def schimbat(element):
		if element.value is not False:
			element.hdsSesiune = False
	rand.addNotifier(schimbat, initial_call=False)
	salveaza, renunta = rand.save, getattr(rand, "cancel", None)

	def save():
		if getattr(rand, "hdsSesiune", False) and rand.value is False:
			rand.saved_value = None      # alegerea de sesiune nu devine preferinta omului
			return
		salveaza()
	rand.save = save
	if renunta is not None:
		def cancel():
			# EXIT din meniul pluginului reia valoarea salvata (din fabrica Da); alegerea de sesiune ramane
			sesiune = getattr(rand, "hdsSesiune", False)
			renunta()
			if sesiune and rand.saved_value is None:
				rand.value = False
				rand.hdsSesiune = True
		rand.cancel = cancel
	_jurnal("E2iPlayer", "bufferul HLS oprit pentru aceasta pornire: %s cu %s MB liberi, trebuie %d" % (
		efectiv, "?" if mb is None else mb, BUFFER_HLS_MB))


ADAPTARI = {
	("Extensions", "IPTVPlayer"): e2iplayer,
	("SystemPlugins", "ObsidianFHD"): ajutorPaginiObsidian,

	("Extensions", "LCD4linux"): lcd4linuxNumar,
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
	"""Chemata din PluginComponent dupa importul pluginului categorie/nume. Nu arunca; intoarce modulul primit."""
	adaptare = ADAPTARI.get((categorie, nume))
	if adaptare is not None and modul is not None:
		try:
			adaptare(modul)
		except Exception as exc:
			_jurnal(categorie, nume, exc)
	return modul
