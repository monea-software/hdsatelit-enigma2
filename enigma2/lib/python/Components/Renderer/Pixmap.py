# Modified by moneasoftware.com and hdsatelit.com, 2026
# Skin attribute pixmaps="a.png,b.png" (like in OE-Alliance images, 11.11.2026): images are searched in the active theme, and the
# numeric text of the source chooses the image (from 0; other number = no image). A source with pixmap takes precedence, as before.
from .Renderer import Renderer

from enigma import ePixmap

class Pixmap(Renderer):
	def __init__(self):
		Renderer.__init__(self)
		self.pixmaps = []

	GUI_WIDGET = ePixmap

	def applySkin(self, desktop, parent):
		atribute = []
		for (attrib, value) in self.skinAttributes:
			if attrib == "pixmaps":
				try:
					from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
					from Tools.LoadPixmap import LoadPixmap
					self.pixmaps = [LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, x.strip())) for x in value.split(",") if x.strip()]
				except Exception as e:
					print("[Pixmap] pixmaps=%s: %s" % (value, e))
			else:
				atribute.append((attrib, value))
		self.skinAttributes = atribute
		rez = Renderer.applySkin(self, desktop, parent)
		if self.pixmaps:
			self.changed((self.CHANGED_DEFAULT,))
		return rez

	def postWidgetCreate(self, instance):
		self.changed((self.CHANGED_DEFAULT,))

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR and self.instance:
			self.instance.setPixmap(None)
		if what[0] != self.CHANGED_CLEAR:
			if self.pixmaps and self.instance and self.source and hasattr(self.source, "text") and not hasattr(self.source, "pixmap"):
				text = self.source.text
				i = int(text) if text and str(text).strip().isdigit() else 0
				self.instance.setPixmap(self.pixmaps[i] if 0 <= i < len(self.pixmaps) else None)
			if self.source and hasattr(self.source, "pixmap"):
				if self.instance:
					self.instance.setPixmap(self.source.pixmap)

