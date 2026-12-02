from os.path import isfile

from enigma import loadPNG, loadJPG

pixmap_cache = {}

def LoadPixmap(path, desktop = None, cached = False, width = 0, height = 0, scaletoFit = 0, align = 0, autoDetect = False, size = None):
	from sys import modules
	memorie = modules.get("Tools.HdsCautareTema")
	# Numai resurse PNG ale temei. Pozele generate, copertile si perechile alfa/JPG
	# se pot schimba chiar in timpul construirii ecranului.
	if memorie is None or not (path.startswith("/usr/share/enigma2/") and path.partition("#")[0].endswith(".png")):
		return _LoadPixmapDirect(path, desktop, cached, width, height, scaletoFit, align, autoDetect, size)
	return memorie.retine("pixmap", (path, id(desktop), bool(cached), bool(autoDetect)), _LoadPixmapDirect,
		path, desktop, cached, width, height, scaletoFit, align, autoDetect, size)


def _LoadPixmapDirect(path, desktop = None, cached = False, width = 0, height = 0, scaletoFit = 0, align = 0, autoDetect = False, size = None):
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
	if autoDetect and path[-4:] not in (".png", ".jpg"):
		try:
			with open(path, "rb") as f:
				antet = bytearray(f.read(4))
			if antet[:4] == bytearray((0x89, 0x50, 0x4E, 0x47)):
				ptr = loadPNG(path)
			elif antet[:2] == bytearray((0xFF, 0xD8)):
				ptr = loadJPG(path)
			else:
				ptr = None
			if ptr and desktop:
				desktop.makeCompatiblePixmap(ptr)
			return ptr
		except (IOError, OSError):
			return None
	if path in pixmap_cache:
		return pixmap_cache[path]

	if path[-4:] == ".png":
		ptr = loadPNG(path)
	elif path[-4:] == ".jpg":
		ptr = loadJPG(path)
	elif path[-1:] == ".":
		alpha = loadPNG(path + "a.png")
		ptr = loadJPG(path + "rgb.jpg", alpha)
	else:
		raise Exception("neither .png nor .jpg, please fix file extension")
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
