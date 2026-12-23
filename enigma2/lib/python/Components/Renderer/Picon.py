# Modified by moneasoftware.com and hdsatelit.com, 2026
##
## Picon renderer by Gruffy .. some speedups by Ghost
##
# Logos are searched in fixed folders and on all mounted disks. First,
# the reference and its variants are tried, then the normalized name, including
# without the quality suffix. The list, web, and color display use cauta_sigla()
# from Tools/PiconResolver.py. Without a logo, picon_default.png is shown (in the HDSatelit
# skin a transparent rectangle: the box remains empty, without a
# sign that looks like an error). With skin attribute defaultPerType="1" missing, it is shown with
# picon_default_tv.png or picon_default_radio.png from the active skin, when it exists.
#
# The logo fits in the box in the skin (ePixmap.setScale): a standard 220x132 picon fits entirely even in 110x66 or 150x90
# boxes (without fitting, only its top-left corner was visible). The setting "Channel
# logos (picons)" (config.usage.hds_piconuri, factory default yes): off, no logo is searched for and the box remains empty
# (picon_default). Changing the setting is visible immediately in open screens (Components/HdsPiconBare). Skin attribute
# neighbors="x,y,l,i=x2,l2|..." (Components/HdsPiconBare): screen elements with position="x,y" and size="l,i" move to x2
# with width l2 only as long as a logo is visible (setting on and logo found or user's picon_default); without a logo they remain in their place
# in the skin, so no empty space remains on the left. picon_default.png
# put by the user in a logo folder (setting on) is also an image seen in the box: it counts as a logo for neighbors,
# otherwise the name was written over it (TODO 24.11 14:50). The one in the theme (empty box) does not count.
from .Renderer import Renderer
from enigma import ePixmap, eEnv
from Tools.Directories import fileExists, SCOPE_SKIN_IMAGE, SCOPE_CURRENT_SKIN, resolveFilename
from Tools.PiconResolver import (CAI_SIGLE, RADACINI_MEDIA, DOSARE_SIGLE,
	searchPaths, TIPURI_FLUX, TIPURI_RADIO, sigle_pornite, nume_sigle,
	nume_dupa_canal, nume_cautate_canal, nume_canal, generatie_sigle,
	dosare_sigle, getPiconPath, resetPiconPath, cauta_sigla_fundal as cauta_sigla, getPiconName as _getPiconName)
from Tools import PiconResolver as _PiconResolver
try:
	from Tools.PiconResolver import revizie_index, sigla_din_index, cere_index, nume_memorat
except ImportError:
	revizie_index = sigla_din_index = cere_index = nume_memorat = None

# Module names imported by plugins written for OE-Alliance images (11.11.2026; e.g., "from
# Components.Renderer.Picon import getPiconName"). The search is still ours (Tools/PiconResolver.py); mode
# ("infobar" / "channelselection") is received, but the image has the same logos everywhere.
lastPiconPath = None
piconPathCache = {}


class PiconLocator:
	"""Adapt the OE-Alliance contract to the image's common search."""
	def addSearchPath(self, path):
		return _PiconResolver.adaugaCaleSigle(path)

	@property
	def searchPaths(self):
		return dosare_sigle("picon")

	def getPiconName(self, serviceName):
		return _getPiconName(serviceName)


piconLocator = PiconLocator()


def invalidateListPicons():
	"""Lists see the new generation at the next tick, without moving the cursor."""
	piconPathCache.clear()
	resetPiconPath()


def getPiconName(serviceName, mode=None):
	if not _contextPornit(mode):
		return ""
	return _getPiconName(serviceName)


def getChannelSelectionPiconName(serviceName):
	return getPiconName(serviceName, "channelselection")


def _contextPornit(mode):
	if mode not in ("infobar", "channelselection"):
		return sigle_pornite()
	try:
		from Components.HdsListaSetari import sigleContext
		return sigleContext("bara" if mode == "infobar" else "lista")
	except ImportError:
		return sigle_pornite()


def findPicon(serviceName, mode=None):
	"""logo path with the given filename (without .png), from logo folders; empty string when not found."""
	if not _contextPornit(mode):
		return ""
	for path in dosare_sigle("picon"):
		pngname = path + serviceName + ".png"
		if fileExists(pngname):
			return pngname
	return ""


def setPiconPath(key, path):
	global lastPiconPath
	piconPathCache[key] = path
	if key in (None, "infobar"):
		lastPiconPath = path


def getDefaultPiconPath():
	for path in dosare_sigle("picon"):
		return path.rstrip("/")
	return None


def initPiconPaths():
	"""logo folders are found automatically (mounted disks); for plugins that call it."""
	resetPiconPath()


def _implicita_om_din_index(dosar):
	"""LCP1: path of picon_default.png from the logo memory index (Tools/PiconResolver, PCN6: only local folders, read
	by background thread), or "". Without disk and without lock; another generation's index does not matter."""
	try:
		R = _PiconResolver
		e = R._index.get(dosar)
		if e is None or e[0] != R._generatie:
			return ""
		for tabela in e[2]:
			cale = tabela.get("picon_default")
			if cale:
				return cale
	except Exception as ex:
		print("[Picon] picon_default din index: %s" % ex)
	return ""


# PRF0212A (02.12.2026): default theme image (picon_default.png, picon_default_tv/radio.png) found once for
# all boxes, not for every new box: summary screen made at every channel list opening searches it again on
# disk (resolveFilename + fileExists, ~5 % of list opening on ZGEMMA H8.2H Plus .129, profile at 5 ms). {key:
# path}; key has theme and its scale (a theme or changed screen size gives another key). User logos (default_om)
# remain on box, with their index in memory, as before.
_IMPLICITE_TEMA = {}


def _cheieTema(nume):
	try:
		import skin
		scara = getattr(skin, "_scaraHds", [None])
		return (nume, getattr(skin, "currentPrimarySkin", None), id(scara[0]) if scara else None)
	except Exception:
		return (nume, None, None)


def _anunta(r):
	"""Logo shown or hidden: its neighbors (Components/HdsPiconBare) in their place."""
	try:
		from Components.HdsPiconBare import schimbat
		schimbat(r)
	except Exception as e:
		print("[Picon] vecinii: %s" % e)

class Picon(Renderer):
	_dosar_sigle = "picon"
	searchPaths = CAI_SIGLE

	def __init__(self):
		Renderer.__init__(self)
		self.path = self._dosar_sigle
		self.nameCache = { }
		self.pngname = ""
		self.perType = False
		self.hdsContext = "general"
		# vecini: skin attribute text (Components/HdsPiconBare); hdsAre: a logo is now visible in the box (found
		# for channel or user's picon_default); hdsAdevarata: logo found for channel (index tick searches
		# it while False); hdsImplicitaOm: image given by implicita() comes from user's logo folders.
		self.vecini = ""
		self.hdsAre = False
		self.hdsAdevarata = False
		self.hdsImplicitaOm = False
		self.hdsSigleGeneratie = -1
		self.hdsSigleCeas = None
		# PCN6: displayed reference and logo index revision (Tools/PiconResolver.py) seen at the last tick.
		self.hdsSref = ""
		self.hdsIndexRevizie = -1
		try:
			from Components.HdsPiconBare import inregistreaza
			inregistreaza(self)
		except Exception as e:
			print("[Picon] setarea siglelor nu se urmareste: %s" % e)

	def applySkin(self, desktop, parent):
		attribs = [ ]
		for (attrib, value) in self.skinAttributes:
			if attrib == "path":
				self.path = value
			elif attrib == "defaultPerType":
				self.perType = value in ("1", "true", "yes")
			elif attrib == "vecini":
				self.vecini = value
			elif attrib == "mode":
				# OE-Alliance images: bar or list logo folder; for us, the same logos.
				self.mode = value
			else:
				attribs.append((attrib,value))
		self.skinAttributes = attribs
		# LCD desktop has priority over renderer name. A derivative used on
		# the TV bar follows the bar, not its class name.
		clase = {c.__name__ for c in type(parent).__mro__}
		try:
			lcd = desktop.getStyleID() != 0
		except (AttributeError, TypeError):
			lcd = False
		mod = getattr(self, "mode", "")
		if lcd:
			self.hdsContext = "general"
		elif mod == "channelselection" or "ChannelSelectionBase" in clase:
			self.hdsContext = "lista"
		elif mod == "infobar" or self.vecini or any(n.startswith("InfoBar") for n in clase):
			self.hdsContext = "bara"
		else:
			self.hdsContext = "general"
		rez = Renderer.applySkin(self, desktop, parent)
		# logo fitted in the box (blitScale), regardless of how large the file is.
		try:
			self.instance.setScale(1)
		except Exception as e:
			print("[Picon] potrivirea in caseta: %s" % e)
		if getattr(self, "source", None) is not None:
			self.changed((self.CHANGED_DEFAULT,))
		return rez

	def hdsSiglePornite(self):
		if not sigle_pornite():
			return False
		try:
			from Components.HdsListaSetari import sigleContext
			return sigleContext(self.hdsContext)
		except ImportError:
			return True

	GUI_WIDGET = ePixmap

	def changed(self, what):
		if self.instance:
			pornite = self.hdsSiglePornite()
			if not pornite and self.hdsSigleCeas is not None:
				self.hdsSigleCeas.stop()
			if not pornite and sigle_pornite() and self.hdsContext in ("bara", "lista"):
				self.hdsSref = ""
				self.hdsAdevarata = self.hdsImplicitaOm = False
				self.instance.hide()
				if self.hdsAre:
					self.hdsAre = False
					_anunta(self)
				return
			if pornite and getattr(self, "suspended", False):
				return
			if pornite and self.hdsContext in ("bara", "lista") and getattr(self, "visible", True):
				self.instance.show()
			pngname = ""
			sref = ""
			self.hdsSref = ""
			if what[0] != self.CHANGED_CLEAR:
				sref = self.source.text or ""
				self.hdsSref = sref
				if pornite:
					try:
						from Components import HdsIptvSigle
						HdsIptvSigle.cereReferinte([sref])
						if self.hdsSigleCeas is None:
							from enigma import eTimer
							self.hdsSigleCeas = eTimer()
							self.hdsSigleCeas.callback.append(self.hdsSigleTic)
						self.hdsSigleCeas.start(1500, False)
					except Exception:
						pass
					pngname = cauta_sigla(sref, self.path)
			are = pngname != ""
			self.hdsAdevarata = are
			if pngname == "": # no picon for service found
				pngname = self.implicita(sref)
				are = self.hdsImplicitaOm
				# On fast disk, the result may arrive during default image preparation.
				if sref and pornite:
					gata = cauta_sigla(sref, self.path)
					if gata:
						pngname, are = gata, True
						self.hdsAdevarata = True
			if self.pngname != pngname:
				if pngname.lower().endswith(".jpg"):
					from enigma import loadJPG
					pixmap = loadJPG(pngname)
					if pixmap:
						self.instance.setPixmap(pixmap)
					else:
						self.hdsAdevarata = False
						pngname = self.implicita(sref)
						are = self.hdsImplicitaOm
						self.instance.setPixmapFromFile(pngname)
				else:
					self.instance.setPixmapFromFile(pngname)
				self.pngname = pngname
			if are != self.hdsAre:
				self.hdsAre = are
				if self.vecini:
					_anunta(self)

	def hdsSigleTic(self):
		if not self.hdsSiglePornite() or getattr(self, "suspended", False):
			return
		try:
			from Components import HdsIptvSigle
			generatie = (generatie_sigle(), HdsIptvSigle.generatie(), _PiconResolver.revizie_fundal())
			if generatie != self.hdsSigleGeneratie:
				veche = self.hdsSigleGeneratie
				self.hdsSigleGeneratie = generatie
				if isinstance(veche, tuple) and veche[:2] != generatie[:2]:
					self.nameCache.clear()
				self.changed((self.CHANGED_DEFAULT,))
				return
		except Exception:
			pass
		self.hdsIndexTic()

	def hdsIndexTic(self):
		"""PCN6: as long as the box shows the default image, a logo appearing in the memory index is shown without
		changing the channel. Memory only: no search, no fileExists, no changed(); the found logo is loaded once
		(index has only local folders)."""
		try:
			if self.hdsAdevarata or not self.instance or not self.hdsSref or sigla_din_index is None or not self.hdsSiglePornite():
				return
			revizie = revizie_index()
			if revizie != self.hdsIndexRevizie:
				self.hdsIndexRevizie = revizie
				# channel name only from memory (found at search from changed), never requested here.
				png = sigla_din_index(self.hdsSref, self.path, nume_memorat(self.hdsSref, self.path))
				if png and png != self.pngname:
					self.instance.setPixmapFromFile(png)
					self.pngname = png
					self.hdsAdevarata = True
					if not self.hdsAre:
						self.hdsAre = True
						if self.vecini:
							_anunta(self)
					return
				# LCP1: no logo for channel, but user's picon_default.png appeared in index: shown now, without channel
				# change (implicita() takes here only from memory: "default_om" is already searched)
				if not self.hdsImplicitaOm and self.nameCache.get("default_om") == "" and _implicita_om_din_index(self.path):
					png = self.implicita(self.hdsSref)
					if self.hdsImplicitaOm and png != self.pngname:
						self.instance.setPixmapFromFile(png)
						self.pngname = png
						if not self.hdsAre:
							self.hdsAre = True
							if self.vecini:
								_anunta(self)
						return
			cere_index(self.path)
		except Exception as e:
			print("[Picon] indexul siglelor: %s" % e)

	def onShow(self):
		Renderer.onShow(self)
		if self.hdsSigleCeas is not None and self.hdsSiglePornite():
			self.hdsSigleCeas.start(1500, False)
		self.changed((self.CHANGED_DEFAULT,))

	def onHide(self):
		Renderer.onHide(self)
		if self.hdsSigleCeas is not None:
			self.hdsSigleCeas.stop()

	def preWidgetRemove(self, instance):
		if self.hdsSigleCeas is not None:
			self.hdsSigleCeas.stop()

	def implicita(self, sref):
		"""Image for service without logo: by type (defaultPerType), otherwise picon_default. hdsImplicitaOm says if
		it comes from user's logo folders (then it counts as a logo); with setting off only the one from the
		theme, as in OE-Alliance images. Result is cached in nameCache (no IO on subsequent channel changes)."""
		self.hdsImplicitaOm = False
		if self.perType and sref:
			campuri = sref.split(":")
			fel = "radio" if len(campuri) > 2 and campuri[2] in TIPURI_RADIO else "tv"
			cheie = "default_" + fel
			png = self.nameCache.get(cheie)
			if png is None:
				tema = _cheieTema(cheie)
				png = _IMPLICITE_TEMA.get(tema)
				if png is None:
					tmp = resolveFilename(SCOPE_CURRENT_SKIN, "picon_default_%s.png" % fel)
					png = tmp if fileExists(tmp) else ""
					_IMPLICITE_TEMA[tema] = png
				self.nameCache[cheie] = png
			if png:
				return png
		if self.hdsSiglePornite():
			pngname = self.nameCache.get("default_om")
			if not pngname:
				pngname = self.findPicon("picon_default")
				self.nameCache["default_om"] = pngname
			if not pngname:
				# LCP1: picon_default.png placed by user in an already searched logo folder is seen at the next channel, from
				# memory index (memory only; index is re-read by its background thread), not only at the next generation.
				pngname = _implicita_om_din_index(self.path)
				if pngname:
					self.nameCache["default_om"] = pngname
			if pngname:
				self.hdsImplicitaOm = True
				return pngname
		pngname = self.nameCache.get("default", "")
		if pngname == "":
			pngname = _IMPLICITE_TEMA.get(_cheieTema("default"), "")
			if pngname:
				self.nameCache["default"] = pngname
		if pngname == "": # no default yet in cache..
			tmp = resolveFilename(SCOPE_CURRENT_SKIN, "picon_default.png")
			if fileExists(tmp):
				# HDSatelit theme at 2K: picon_default drawn at 200x120 (HDSatelit/2k/), not scaled up.
				try:
					import skin
					tmp = skin.caleLaEcran(tmp)
				except Exception:
					pass
				pngname = tmp
			else:
				pngname = resolveFilename(SCOPE_SKIN_IMAGE, "skin_default/picon_default.png")
			self.nameCache["default"] = pngname
			_IMPLICITE_TEMA[_cheieTema("default")] = pngname
		return pngname

	def findPicon(self, serviceName):
		return _PiconResolver.cauta_sigla_fundal("", self.path, fisier=serviceName)

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Picon.__init__'])
