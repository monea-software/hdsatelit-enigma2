import sys
from time import monotonic as _ceasImport
from importlib import machinery, util
from os.path import isfile

def _componentaDinImagine(nume, eroare):
	"""An incompatible foreign bytecode can use its own component with the same contract."""
	if getattr(eroare, "name", None) != nume or not str(eroare).startswith("bad magic number in "):
		return None
	pachet, _punct, clasa = nume.rpartition(".")
	if pachet not in ("Components.Converter", "Components.Renderer"):
		return None
	from Components.Converter import clasaNoastra, NumeOea
	if clasaNoastra(pachet, clasa) is None:
		return None
	from Components.HdsAltPython import altPythonPyc
	if altPythonPyc(eroare) is None:
		return None
	from types import ModuleType
	modul = ModuleType(nume)
	NumeOea.exec_module(modul)
	return modul


class Incarcator(machinery.SourceFileLoader):
	def get_code(self, fullname):
		try:
			return super().get_code(fullname)
		except TabError:
			cod = self.indentare()
			if cod is None:
				raise
			return cod

	def indentare(self):
		import tokenize
		try:
			with open(self.path, "rb") as stream:
				date = stream.read(524289)
			if len(date) > 524288 or any(x in date[:2048].lower() for x in (b"moneasoftware", b"hdsatelit.com")):
				return None
			text = util.decode_source(date)
			from Components.HdsPython2Traducere import repara_taburi
			text = repara_taburi(text, tokenize)
			return compile(text, self.path, "exec", dont_inherit=True)
		except (OSError, SyntaxError, UnicodeError, LookupError, ValueError, tokenize.TokenError):
			return None


class OData:
	def find_spec(self, fullname, path=None, target=None):
		if len(fullname.split(".")) != 3 or not fullname.startswith(("Components.Converter.", "Components.Renderer.")):
			return None
		# Nested imports keep their position and own withdrawal. A consecutive
		# group consults the disk once; an interleaved seeker can
		# change the source or path, so after it we search again.
		anterior = None
		for cautator in sys.meta_path:
			if cautator is self:
				if type(anterior) is OData:
					return None
				break
			anterior = cautator
		pregatit = sys.modules.get('Components.HdsCodPregatit')
		if pregatit is not None and target is None:
			spec = pregatit.specificatie(fullname, path)
			if spec is not None:
				return spec
		spec = machinery.PathFinder.find_spec(fullname, path, target)
		if spec is not None and isinstance(spec.loader, machinery.SourceFileLoader) and not isfile(spec.origin + ".hds-pyc.json"):
			spec.loader = Incarcator(fullname, spec.origin)
			return spec
		return None


def _importComponenta(name):
	"""Compiles old indentation in memory, only under an external theme."""
	# Standard import keeps including waiting for a module in progress and the
	# error for sys.modules[name] = None; we do not publish modules manually.
	if name in sys.modules:
		return __import__(name)
	if len(name.split(".")) != 3 or not name.startswith(("Components.Converter.", "Components.Renderer.")):
		return __import__(name)
	if not getattr(sys.modules.get("skin"), "dosareSkinStraine", None):
		return __import__(name)
	cautator = OData()
	sys.meta_path.insert(0, cautator)
	try:
		return __import__(name)
	finally:
		if cautator in sys.meta_path:
			sys.meta_path.remove(cautator)




# Theme VPN state converters (vpn / wireguard / openvpn, boolean contract), which start "ip link show" and "pgrep" on
# the interface thread at every getBoolean: Aglare-FHD-PLI (AglareVpn) and Luka-FHD-PLI (LukaVpn, same contract).
# TEH0212B (TODO 15.11 no 98): LukaVpn held the main thread 27 s at readSkin (zgemmah82hplus, dm920, packets 14675, 14718,
# 15199, 02.12). The image responds from Components/HdsVpnSondaj.py (a single worker in the background); the theme remains
# unchanged on disk.
_CONVERTOARE_VPN = ("AglareVpn", "LukaVpn")


def _antetELF(cale):
	"""Reads process identity from header, without loading the binary."""
	try:
		with open(cale, "rb") as stream:
			date = stream.read(64)
	except OSError:
		return None
	if len(date) < 52 or date[:4] != b"\x7fELF" or date[4] not in (1, 2) or date[5] not in (1, 2) or date[6] != 1:
		return None
	marime = 52 if date[4] == 1 else 64
	ordine = "little" if date[5] == 1 else "big"
	pozitie = 40 if date[4] == 1 else 52
	if len(date) < marime or int.from_bytes(date[20:24], ordine) != 1 or int.from_bytes(date[pozitie:pozitie + 2], ordine) != marime:
		return None
	masina = int.from_bytes(date[18:20], ordine)
	return (date[4], date[5], masina) if masina else None


class _SursaOriginala(machinery.SourceFileLoader):
	"""An unchecked pyc may still belong to the previous native package."""
	def get_code(self, fullname):
		return self.source_to_code(self.get_data(self.path), self.path)


def _importExtensie(name):
	"""Use the original Python source only for a proven ELF mismatch."""
	if name in sys.modules or not name.startswith(("Plugins.Extensions.", "Plugins.SystemPlugins.")):
		return _importComponenta(name)
	from importlib import machinery, util
	from os.path import dirname, isfile, join
	class SursaELF:
		def find_spec(self, fullname, path=None, target=None):
			if fullname != name or target is not None:
				return None
			spec = machinery.PathFinder.find_spec(fullname, path)
			if spec is None or not isinstance(spec.loader, machinery.ExtensionFileLoader):
				return None
			elf = _antetELF(spec.origin)
			proces = _antetELF("/proc/self/exe") if elf is not None else None
			if proces is None or elf == proces:
				return None
			# Keep the standard parent, module lock and rollback semantics.
			sursa = join(dirname(spec.origin), "__init__.py" if spec.submodule_search_locations is not None else fullname.rsplit(".", 1)[-1] + ".py")
			if fullname == "Plugins.Extensions.EsIPTVPlayer.plugin" and not isfile(sursa):
				try:
					from Components.HdsSurseExtensii import restaureazaLansator
					restaureazaLansator(spec.origin)
				except (ImportError, OSError, ValueError) as e:
					print("[Import] %s: %s" % (fullname, type(e).__name__))
			if not isfile(sursa):
				from gettext import gettext as _
				raise ImportError(_("Extensia %s are un binar ELF incompatibil, iar sursa Python originală lipsește: %s") % (fullname, sursa), name=fullname, path=spec.origin)
			return util.spec_from_file_location(fullname, sursa, loader=_SursaOriginala(fullname, sursa))
	cautator = SursaELF()
	sys.meta_path.insert(0, cautator)
	try:
		return _importComponenta(name)
	finally:
		if cautator in sys.meta_path:
			sys.meta_path.remove(cautator)


def my_import(name):
	inceput = _ceasImport()
	incarcat = name in sys.modules
	try:
		pachet, _punct, clasa = name.rpartition(".")
		if pachet == "Components.Converter" and clasa in _CONVERTOARE_VPN:
			# Theme contract resolves in the image before external import.
			from Components.Converter.HdsVpnStare import HdsVpnStare
			from types import SimpleNamespace
			return SimpleNamespace(**{clasa: HdsVpnStare})
		try:
			mod = _importExtensie(name)
		except ModuleNotFoundError as eroare:
			if eroare.name not in ("distutils", "distutils.version"):
				raise
			# After installing setuptools in the current session, the .pth file did not run. If
			# the adapter is also missing, the module queue requests its known package.
			import _distutils_hack
			_distutils_hack.add_shim()
			mod = _importExtensie(name)
		except ImportError as eroare:
			rezerva = _componentaDinImagine(name, eroare)
			if rezerva is not None:
				return rezerva
			raise
		components = name.split('.')
		for comp in components[1:]:
			mod = getattr(mod, comp)
		if name in ("Components.Converter.NitroAccess", "Components.Converter.NOVAccess", "Components.Converter.PremiumAccess", "Components.Converter.AglareAccess"):
			from Components.HdsAdaptariPluginuri import nitroAccess
			nitroAccess(mod, components[-1])
		if name == "Components.Converter.NitroTemp":
			from Components.HdsAdaptariPluginuri import nitroTemp
			nitroTemp(mod)
		if pachet == "Components.Converter" and clasa in ("AglareTemp", "AglareServiceInfoEX"):
			from Components.HdsAdaptariPluginuri import ipLocal
			ipLocal(mod, clasa)
		if name == "Components.Renderer.MXPosterX":
			from Components.HdsPostereCompat import adapteaza
			adapteaza(mod)
		return mod
	finally:
		durata = _ceasImport() - inceput
		if durata >= 0.5:
			try:
				date = getattr(sys.modules.get(name), "__dict__", {})
				parinte = getattr(sys.modules.get(name.rpartition('.')[0]), "__dict__", {})
				cai_pachet = parinte.get("__path__", ())
				# Data already in memory only: the diagnostic no longer reads the disk
				# after a slow import and does not search the plugin paths again.
				print("[Import] %s: %.0f ms, incarcat inainte=%s, origine=%s, cache=%s, cai=%d, cai_pachet=%d, scrie_pyc=%s, optimizare=%d" % (
					name, durata * 1000, "da" if incarcat else "nu", date.get("__file__", "?"), date.get("__cached__", "?"),
					len(sys.path), len(cai_pachet) if type(cai_pachet) in (list, tuple) else -1,
					"nu" if sys.dont_write_bytecode else "da", sys.flags.optimize))
			except Exception:
				pass
