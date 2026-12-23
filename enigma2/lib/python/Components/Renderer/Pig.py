# Modified by moneasoftware.com and hdsatelit.com, 2026
##
## P(icture)i(n)g(raphics) renderer
##
from .Renderer import Renderer
from enigma import eVideoWidget, eSize, ePoint, getDesktop

class Pig(Renderer):
	def __init__(self):
		Renderer.__init__(self)
		self.Position = self.Size = None
		self._hidden = False
		self._infoSeen = False

	GUI_WIDGET = eVideoWidget

	def postWidgetCreate(self, instance):
		desk = getDesktop(0)
		instance.setDecoder(0)
		instance.setFBSize(desk.size())

	def applySkin(self, desktop, parent):
		# hidePip (OE-Alliance images: hides PiP window while screen is visible): it is read and does not reach eVideoWidget
		# cornerRadius (others' themes put rounded corners on video window): does not reach eVideoWidget. With corners, eWidget
		# (lib/gui/ewidget.cpp) fills the window with the parent screen background and blends its transparent color over it,
		# so the hole in the OSD is no longer made: over a screen with opaque background the window remains black and the channel
		# image is not seen. Without corners, the window is a rectangular hole (painter.clear), like in the image theme.
		self.hidePip = True
		atribute = []
		for (attrib, value) in self.skinAttributes:
			if attrib == "hidePip":
				self.hidePip = str(value).strip().lower() in ("1", "true", "yes", "on")
			elif attrib == "cornerRadius":
				continue
			else:
				atribute.append((attrib, value))
		self.skinAttributes = atribute
		ret = Renderer.applySkin(self, desktop, parent)
		if ret:
			self.Position = self.instance.position() # fixme, scaling!
			self.Size = self.instance.size()
		return ret

	def onShow(self):
		self._hidden = False
		self._infoSeen = False
		if self.instance:
			if self.Size:
				self.instance.resize(self.Size)
			if self.Position:
				self.instance.move(self.Position)
			self._reaplicaFereastra()

	def _reaplicaFereastra(self):
		if self.instance:
			refresh = getattr(self.instance, "refreshPosition", None)
			if refresh is not None:
				refresh()

	def changed(self, what):
		if self._hidden or not self.instance or len(what) < 2 or what[0] != self.CHANGED_SPECIFIC:
			return
		from enigma import iPlayableService as service
		event = what[1]
		if event == service.evStart:
			self._infoSeen = False
		elif event == service.evUpdatedInfo:
			# Some players only report stream info. Ignore repeated HLS tags.
			if self._infoSeen:
				return
			self._infoSeen = True
		elif event != service.evVideoSizeChanged:
			return
		self._reaplicaFereastra()

	def onHide(self):
		self._hidden = True
		if self.instance:
			self.preWidgetRemove(self.instance)
