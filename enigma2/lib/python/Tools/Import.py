import sys
from time import monotonic as _ceasImport

def _componentaDinImagine(nume, eroare):
	"""Un bytecode strain incompatibil poate folosi componenta proprie cu acelasi contract."""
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


def _importComponenta(name):
	"""Compileaza indentarea veche in memorie, numai sub o tema externa."""
	import sys
	if len(name.split(".")) != 3 or not name.startswith(("Components.Converter.", "Components.Renderer.")):
		return __import__(name)
	if not getattr(sys.modules.get("skin"), "dosareSkinStraine", None):
		return __import__(name)
	from importlib import machinery, util
	from os.path import isfile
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
			spec = machinery.PathFinder.find_spec(fullname, path, target)
			if spec is not None and isinstance(spec.loader, machinery.SourceFileLoader) and not isfile(spec.origin + ".hds-pyc.json"):
				spec.loader = Incarcator(fullname, spec.origin)
				return spec
			return None
	cautator = OData()
	sys.meta_path.insert(0, cautator)
	try:
		return __import__(name)
	finally:
		if cautator in sys.meta_path:
			sys.meta_path.remove(cautator)




def my_import(name):
	inceput = _ceasImport()
	incarcat = name in sys.modules
	try:
		if name == "Components.Converter.AglareVpn":
			# Contractul temei se rezolva in imagine inaintea importului extern.
			from Components.Converter.HdsVpnStare import HdsVpnStare
			from types import SimpleNamespace
			return SimpleNamespace(AglareVpn=HdsVpnStare)
		try:
			mod = _importComponenta(name)
		except ModuleNotFoundError as eroare:
			if eroare.name not in ("distutils", "distutils.version"):
				raise
			# Dupa instalarea setuptools in sesiunea curenta, fisierul .pth nu s-a rulat.
			# Daca lipseste si adaptorul, coada de module cere pachetul lui cunoscut.
			import _distutils_hack
			_distutils_hack.add_shim()
			mod = __import__(name)
		except ImportError as eroare:
			rezerva = _componentaDinImagine(name, eroare)
			if rezerva is not None:
				return rezerva
			raise
		components = name.split('.')
		for comp in components[1:]:
			mod = getattr(mod, comp)
		if name == "Components.Converter.NitroAccess":
			from Components.HdsAdaptariPluginuri import nitroAccess
			nitroAccess(mod)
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
				# Numai date deja in memorie: diagnosticul nu mai citeste discul
				# dupa un import lent si nu cauta din nou pe caile pluginurilor.
				print("[Import] %s: %.0f ms, incarcat inainte=%s, origine=%s, cache=%s, cai=%d, cai_pachet=%d, scrie_pyc=%s, optimizare=%d" % (
					name, durata * 1000, "da" if incarcat else "nu", date.get("__file__", "?"), date.get("__cached__", "?"),
					len(sys.path), len(cai_pachet) if type(cai_pachet) in (list, tuple) else -1,
					"nu" if sys.dont_write_bytecode else "da", sys.flags.optimize))
			except Exception:
				pass
