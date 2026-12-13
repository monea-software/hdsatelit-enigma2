from os.path import isfile
from os import stat
from _thread import get_ident

from enigma import loadPNG, loadJPG

pixmap_cache = {}
_pixmapActuale = {}
_octetiActuale = 0
MAX_PIXMAP_ACTUALE = 64
MAX_OCTETI_ACTUALE = 8 * 1024 * 1024

def LoadPixmap(path, desktop = None, cached = False, width = 0, height = 0, scaletoFit = 0, align = 0, autoDetect = False, size = None, panaLaSchimbare = False):
	if panaLaSchimbare and path.lower().endswith(".png"):
		return _LoadPixmapActual(path, desktop)
	from sys import modules
	memorie = modules.get("Tools.HdsCautareTema")
	# Numai resurse PNG ale temei. Pozele generate, copertile si perechile alfa/JPG
	# se pot schimba chiar in timpul construirii ecranului.
	if memorie is None or not (path.startswith("/usr/share/enigma2/") and path.partition("#")[0].endswith(".png")):
		return _LoadPixmapDirect(path, desktop, cached, width, height, scaletoFit, align, autoDetect, size)
	return memorie.retine("pixmap", (path, id(desktop), bool(cached), bool(autoDetect)), _LoadPixmapDirect,
		path, desktop, cached, width, height, scaletoFit, align, autoDetect, size)


def uitaPixmapActuale():
	global _octetiActuale
	_pixmapActuale.clear()
	_octetiActuale = 0


def _LoadPixmapActual(path, desktop):
	"""Icoane cerute explicit: aceeasi decodare pana cand fisierul se schimba."""
	global _octetiActuale
	cheie = (path, id(desktop), get_ident())
	try:
		s = stat(path)
		semn = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
	except OSError:
		semn = None
	vechi = _pixmapActuale.get(cheie)
	if vechi is not None:
		if semn is not None and vechi[0] == semn:
			return vechi[1]
		_octetiActuale -= _pixmapActuale.pop(cheie)[3]
	# Cache-ul istoric cached=True poate tine o versiune veche a aceleiasi cai.
	ptr = _LoadPixmapDirect(path, desktop, proaspat=True)
	if ptr is None or semn is None:
		return ptr
	try:
		marime = ptr.size()
		octeti = max(1, marime.width()) * max(1, marime.height()) * 4
	except (AttributeError, TypeError):
		return ptr
	if octeti > MAX_OCTETI_ACTUALE:
		return ptr
	while _pixmapActuale and (len(_pixmapActuale) >= MAX_PIXMAP_ACTUALE or _octetiActuale + octeti > MAX_OCTETI_ACTUALE):
		_octetiActuale -= _pixmapActuale.pop(next(iter(_pixmapActuale)))[3]
	# Desktopul ramane viu cat intrarea, ca id-ul lui sa nu poata fi refolosit.
	_pixmapActuale[cheie] = (semn, ptr, desktop, octeti)
	_octetiActuale += octeti
	return ptr


def _LoadPixmapDirect(path, desktop = None, cached = False, width = 0, height = 0, scaletoFit = 0, align = 0, autoDetect = False, size = None, proaspat = False):
	# PNG/JPG pastreaza incarcatorul nativ; SVG este rasterizat la dimensiunile cerute.
	# O cale luata din tema poate avea dupa „#” optiunile incarcatorului din C++ (skin.py, ScaraEcran.imagine pune „#size=LxI”
	# pe temele marite); un plugin care citeste atributul pixmap din skinAttributes o da aici asa cum e (Player media cadea
	# la deschidere pe tema 2560x1440, asistenta AS197). Se incarca fisierul de dinaintea optiunilor; un fisier care chiar
	# are „#” in nume ramane cum e.
	optiuni = ""
	if "#" in path and not isfile(path):
		path, _, optiuni = path.partition("#")
	if path.lower().endswith(".svg"):
		from Tools.HdsSvg import loadSVG
		try:
			if size is not None:
				if hasattr(size, "width"):
					width, height = size.width(), size.height()
				else:
					width, height = size
			elif optiuni.startswith("size=") and not width and not height:
				width, height = (int(n) for n in optiuni[5:].split("x", 1))
		except (TypeError, ValueError):
			return None
		ptr = loadSVG(path, width, height, cached=cached)
		if ptr and desktop:
			desktop.makeCompatiblePixmap(ptr)
		return ptr
	if not proaspat and path in pixmap_cache:
		return pixmap_cache[path]
	extensie = path.lower()
	if extensie.endswith(".png"):
		ptr = loadPNG(path)
	elif extensie.endswith((".jpg", ".jpeg")):
		ptr = loadJPG(path)
	elif path.endswith("."):
		alpha = loadPNG(path + "a.png")
		ptr = loadJPG(path + "rgb.jpg", alpha)
	else:
		# Copertile din cache pot avea alt nume decat formatul continutului.
		# Un antet necunoscut inseamna lipsa imaginii, nu caderea interfetei.
		try:
			with open(path, "rb") as f:
				antet = f.read(8)
			if antet[:4] == b"\x89PNG":
				ptr = loadPNG(path)
			elif antet[:2] == b"\xff\xd8":
				ptr = loadJPG(path)
			else:
				ptr = None
		except (IOError, OSError):
			return None
	if ptr and desktop:
		desktop.makeCompatiblePixmap(ptr)

	if cached:
		pixmap_cache[path] = ptr

	return ptr

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['LoadPixmap'])
