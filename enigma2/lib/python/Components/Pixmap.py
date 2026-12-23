# Modified by moneasoftware.com and hdsatelit.com, 2026
from .ConditionalWidget import ConditionalWidget
from .GUIComponent import GUIComponent

from enigma import ePixmap, eTimer, eLabel, ePoint, eSize

from Tools.Directories import resolveFilename, SCOPE_SKIN_IMAGE
from os import path
from skin import loadPixmap, parseColor, _ori, _marime


class _PixmapScalat(ePixmap):
	"""Python coordinates remain in the plugin grid; native drawing uses screen pixels."""
	def __init__(self, parent):
		ePixmap.__init__(self, parent)
		self.scara = None
		self.marimeLogica = None
		self.intindeImplicit = False
		self.scaraExplicita = False
		self.poza = None
		self.ultimaPozitie = self.ultimaMarime = None

	def move(self, pos):
		if self.scara is not None:
			fizic = ePoint(_ori(pos.x(), self.scara.sx), _ori(pos.y(), self.scara.sy))
			self.ultimaPozitie = (pos, fizic)
			pos = fizic
		ePixmap.move(self, pos)

	def resize(self, size):
		if self.scara is not None:
			fizic = eSize(_marime(size.width(), self.scara.sx), _marime(size.height(), self.scara.sy))
			self.ultimaMarime = (size, fizic)
			self.marimeLogica = (size.width(), size.height())
			size = fizic
		ePixmap.resize(self, size)
		self._scaraPozei()

	def position(self):
		pos = ePixmap.position(self)
		if self.scara is None:
			return pos
		if self.ultimaPozitie is not None and pos == self.ultimaPozitie[1]:
			return self.ultimaPozitie[0]
		return ePoint(_ori(pos.x(), self.scara.sx[::-1]), _ori(pos.y(), self.scara.sy[::-1]))

	def size(self):
		size = ePixmap.size(self)
		if self.scara is None:
			return size
		if self.ultimaMarime is not None and size == self.ultimaMarime[1]:
			return self.ultimaMarime[0]
		if self.marimeLogica is not None:
			return eSize(*self.marimeLogica)
		return eSize(_marime(size.width(), self.scara.sx[::-1]), _marime(size.height(), self.scara.sy[::-1]))

	def csize(self):
		return self.size() if self.scara is not None else ePixmap.csize(self)

	def setPixmap(self, pixmap):
		self.poza = pixmap
		self._scaraPozei()
		ePixmap.setPixmap(self, pixmap)

	def _scaraPozei(self):
		if self.intindeImplicit:
			m = self.poza.size() if self.poza is not None else None
			# Only the image drawn for the entire widget is scaled. Intentional clipping remains.
			ePixmap.setScale(self, int(m is not None and (m.width(), m.height()) == self.marimeLogica))

	def setScale(self, scale):
		self.scaraExplicita = True
		self.intindeImplicit = False
		ePixmap.setScale(self, scale)

	def setPixmapScale(self, flags):
		self.scaraExplicita = True
		self.intindeImplicit = False
		ePixmap.setPixmapScale(self, flags)

	def setPixmapScaleFlags(self, flags):
		self.setPixmapScale(flags)

class Pixmap(GUIComponent):
	GUI_WIDGET = ePixmap

	def createWidget(self, parent):
		return _PixmapScalat(parent) if self.GUI_WIDGET is ePixmap else GUIComponent.createWidget(self, parent)

	def applySkin(self, desktop, screen):
		if not isinstance(self.instance, _PixmapScalat):
			return GUIComponent.applySkin(self, desktop, screen)
		# XML attributes are already scaled. Remapping begins only after their application, including upon reapplication.
		self.instance.scara = None
		self.instance.ultimaPozitie = self.instance.ultimaMarime = None
		if self.instance.intindeImplicit:
			ePixmap.setScale(self.instance, 0)
		self.instance.intindeImplicit = False
		rezultat = GUIComponent.applySkin(self, desktop, screen)
		self.instance.scara = getattr(self, "hdsScaraPixmap", None)
		try:
			marime = tuple(int(v.strip()) for v in (getattr(self, "hdsMarimePixmap", None) or "").split(","))
		except ValueError:
			marime = ()
		self.instance.marimeLogica = marime if len(marime) == 2 and min(marime) > 0 else None
		self.instance.intindeImplicit = self.instance.scara is not None and self.instance.marimeLogica is not None and not self.instance.scaraExplicita and not any(
			a in ("scale", "scaleFlags") for a, _v in (self.skinAttributes or ()))
		self.instance._scaraPozei()
		return rezultat

	def getSize(self):
		s = self.instance.size()
		return s.width(), s.height()

	def setPixmap(self, pixmap):
		if self.instance is not None:
			self.instance.setPixmap(pixmap)

class PixmapConditional(ConditionalWidget, Pixmap):
	def __init__(self, withTimer = True):
		ConditionalWidget.__init__(self)
		Pixmap.__init__(self)

class MovingPixmap(Pixmap):
	def __init__(self):
		Pixmap.__init__(self)
		
		self.moving = False
		
		# TODO: get real values
		self.x = 0.0
		self.y = 0.0
		
		self.clearPath()
		
		self.moveTimer = eTimer()
		self.moveTimer.callback.append(self.doMove)
		
	def clearPath(self, repeated = False):
		if (self.moving):
			self.moving = False
			self.moveTimer.stop()
			
		self.path = []
		self.currDest = 0
		self.repeated = repeated
		
	def addMovePoint(self, x, y, time = 20):
		self.path.append((x, y, time))
	
	def moveTo(self, x, y, time = 20):
		self.clearPath()
		self.addMovePoint(x, y, time)
		
	def startMoving(self):
		if not self.moving:
			self.time = self.path[self.currDest][2]
			self.stepX = (self.path[self.currDest][0] - self.x) / float(self.time)
			self.stepY = (self.path[self.currDest][1] - self.y) / float(self.time)

			self.moving = True
			self.moveTimer.start(100)
			
	def stopMoving(self):
		self.moving = False
		self.moveTimer.stop()
		
	def doMove(self):
		self.x += self.stepX
		self.y += self.stepY
		self.time -= 1
		try:
			self.move(int(self.x), int(self.y))
		except: # moving not possible... widget not there any more... stop moving
			self.stopMoving()
			
		if (self.time == 0):
			self.currDest += 1
			self.moveTimer.stop()
			self.moving = False
			if (self.currDest >= len(self.path)): # end of path
				if (self.repeated):
					self.currDest = 0
					self.moving = False
					self.startMoving()
			else:
				self.moving = False
				self.startMoving()

class MultiPixmap(Pixmap):
	def __init__(self):
		Pixmap.__init__(self)
		self.pixmaps = []
		# Glyph mode of third-party skins (iconFont + iconGlyphs [+ iconColors]): text with a character from the icon font
		# instead of the image; the index in setPixmapNum chooses the character (and color), as with images.
		self.iconGlyphs = None
		self.iconColors = None

	def _glife(self):
		"""(font, codes, colors or None) when the skin requests glyph mode with valid values, otherwise None (images remain)."""
		if not self.skinAttributes:
			return None
		a = dict(self.skinAttributes)
		font, glife = a.get("iconFont"), a.get("iconGlyphs")
		if not font or not glife:
			return None
		try:
			coduri = [int(g.strip(), 0) for g in glife.split(",") if g.strip()]
		except ValueError:
			return None
		if not coduri or any(c <= 0 or c > 0x10FFFF or 0xD800 <= c <= 0xDFFF for c in coduri):
			return None
		culori = [c.strip() for c in (a.get("iconColors") or "").split(",") if c.strip()]
		return font, coduri, (culori if len(culori) == len(coduri) else None)

	def createWidget(self, parent):
		if self._glife() is not None:
			return eLabel(parent)
		return Pixmap.createWidget(self, parent)

	def applySkin(self, desktop, screen):
		glife = self._glife()
		if glife is not None:
			font, self.iconGlyphs, culori = glife
			self.iconColors = None
			if culori:
				try:
					self.iconColors = [parseColor(c) for c in culori]
				except Exception as e:
					print("[MultiPixmap] iconColors: %s" % e)
			scoase = ("pixmap", "pixmaps", "iconFont", "iconGlyphs", "iconColors", "alphatest", "alphaTest", "scale", "scaleFlags")
			self.skinAttributes = [(k, v) for (k, v) in self.skinAttributes if k not in scoase] + [("font", font)]
			rezultat = GUIComponent.applySkin(self, desktop, screen)
			self.setPixmapNum(0)
			return rezultat
		if self.skinAttributes is not None:
			skin_path_prefix = getattr(screen, "skin_path", path)
			pixmap = None
			attribs = [ ]
			for (attrib, value) in self.skinAttributes:
				if attrib == "pixmaps":
					# Some skins specify the directory only on the first entry.
					folder = ""
					for index, item in enumerate(value.split(',')):
						name = item.strip()
						cale = None
						if folder and name and not path.dirname(name):
							sibling = path.join(folder, name)
							if path.isfile(sibling.partition("#")[0]):
								cale = sibling
						if not cale:
							cale = resolveFilename(SCOPE_SKIN_IMAGE, name, path_prefix=skin_path_prefix)
						if index == 0 and path.dirname(name):
							folder = path.dirname(cale)
						# Keep missing slots so that icon indices stay stable.
						try:
							self.pixmaps.append(loadPixmap(cale, desktop))
						except Exception as e:
							self.pixmaps.append(None)
							print("[MultiPixmap] %s" % e)
							continue
						if not pixmap:
							pixmap = cale
				elif attrib == "pixmap":
					pixmap = resolveFilename(SCOPE_SKIN_IMAGE, value, path_prefix=skin_path_prefix)
				else:
					attribs.append((attrib,value))
			if pixmap:
				attribs.append(("pixmap", pixmap))
			self.skinAttributes = attribs
		return Pixmap.applySkin(self, desktop, screen)

	def setPixmapNum(self, x):
		if self.iconGlyphs is not None:
			if self.instance and 0 <= x < len(self.iconGlyphs):
				self.instance.setText(chr(self.iconGlyphs[x]))
				if self.iconColors:
					self.instance.setForegroundColor(self.iconColors[x])
			return
		if self.instance:
			if len(self.pixmaps) > x:
				if self.pixmaps[x] is not None:
					self.instance.setPixmap(self.pixmaps[x])
			elif self.pixmaps:
				# a skin without pixmaps draws this widget in another way: nothing to switch
				print("setPixmapNum(%d) failed! defined pixmaps:" %(x), self.pixmaps)
