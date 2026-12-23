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
	# Theme PNG resources only. Generated pictures, covers, and alpha/JPG
	# pairs can change even while building the screen.
	if memorie is None or not (path.startswith("/usr/share/enigma2/") and path.partition("#")[0].endswith(".png")):
		return _LoadPixmapDirect(path, desktop, cached, width, height, scaletoFit, align, autoDetect, size)
	return memorie.retine("pixmap", (path, id(desktop), bool(cached), bool(autoDetect)), _LoadPixmapDirect,
		path, desktop, cached, width, height, scaletoFit, align, autoDetect, size)


def uitaPixmapActuale():
	global _octetiActuale
	_pixmapActuale.clear()
	_octetiActuale = 0


def _LoadPixmapActual(path, desktop):
	"""Icons requested explicitly: same decoding until the file changes."""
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
	# Historical cache cached=True can hold an old version of the same path.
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
	# The desktop remains alive as long as the entry, so its id cannot be reused.
	_pixmapActuale[cheie] = (semn, ptr, desktop, octeti)
	_octetiActuale += octeti
	return ptr


def _LoadPixmapDirect(path, desktop = None, cached = False, width = 0, height = 0, scaletoFit = 0, align = 0, autoDetect = False, size = None, proaspat = False):
	# PNG/JPG keeps the native loader; SVG is rasterized to requested dimensions. A
	# path taken from the theme can have loader options from C++ after "#" (skin.py, ScaraEcran.image puts "#size=LxI" on
	# enlarged themes); a plugin reading the pixmap attribute from skinAttributes gives it here as is (Media player crashed
	# on opening on 2560x1440 theme, support AS197). The file before the options is loaded; a file that actually has "#"
	# in the name remains as is.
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
		# Covers in cache can have a different name than the content format.
		# An unknown header means missing image, not interface crash.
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

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['LoadPixmap'])
