# Modified by moneasoftware.com and hdsatelit.com, 2026
# Arguments as in OE-Alliance images (11.11.2026): Invert, Blink, separated by "," or ";", and a number = blink step in milliseconds
# (default 500). The converter is transparent: what it lacks (text, value, range, service...) is requested from the previous source, so
# that a ConditionalShowHide placed between a converter and a Label or Progress does not cut their data.
from enigma import eTimer
from Components.Element import reportElementError
from .Converter import Converter

class ConditionalShowHide(Converter, object):
	# hdsTrece: an element after it read something from the source through it (text, value...): from then on it also receives changes, to
	# read again (otherwise a Label after ConditionalShowHide would remain with the old text after changing the channel).
	hdsTrece = False
	# VIT2212A: True = widgets of hidden menus below have not been told the last visibility (see changed)
	_hdsVizAmanata = False

	def __init__(self, argstr):
		Converter.__init__(self, argstr)
		args = [a.strip() for a in (argstr or "").replace(";", ",").split(',')]
		self.invert = "Invert" in args
		self.blink = "Blink" in args
		self.blinktime = 500
		for a in args:
			if a.isdigit() and int(a) > 0:
				self.blinktime = int(a)
		if self.blink:
			self.timer = eTimer()
			self.timer.callback.append(self.blinkFunc)
		else:
			self.timer = None

	def blinkFunc(self):
		if self.blinking == True:
			for x in self.downstream_elements:
				x.visible = not x.visible

	def startBlinking(self):
		self.blinking = True
		self.timer.start(self.blinktime)

	def stopBlinking(self):
		self.blinking = False
		for x in self.downstream_elements:
			if x.visible:
				x.hide()
		self.timer.stop()

	def calcVisibility(self):
		b = self.source.boolean
		if b is None:
			return True
		b ^= self.invert
		return b

	# VIT2212A (22.12.2026): with the Pro theme the ~20 kept menus share the converters of their panel, also with the bar, so one
	# ConditionalShowHide has up to 42 widgets below it, 40 of them in hidden windows; each channel change set the visibility of ~400
	# such widgets and nothing changed. The widgets of a hidden menu (Screens/Menu.py marks them: _hdsVizAmanabil) are now told at
	# their waking (Renderer.onShow -> hdsVizibilLaTrezire), before the menu is drawn, exactly as their texts
	# (Element._hdsAmanabil).
	def _puneVizibil(self, vis):
		below = self.downstream_elements
		awake = self._hdsVizTreji
		if awake is None or awake[0] != len(below):
			awake = self._hdsVizTreji = (len(below), [x for x in below if not (getattr(x, "_hdsVizAmanabil", False) and x.suspended)])
			self._hdsVizAmanata = len(awake[1]) != len(below)
		for x in awake[1]:
			x.visible = vis

	def hdsVizibilLaTrezire(self, x):
		"""From Renderer.onShow, for a widget of a menu."""
		try:
			vis = self.calcVisibility()
			if x.visible != vis:
				x.visible = vis
		except Exception:
			reportElementError(self)

	def changed(self, what):
		if self.blink:
			if self.calcVisibility():
				self.startBlinking()
			else:
				self.stopBlinking()
		else:
			# asked at every event, also for nobody: the converter before keeps the value of this moment (the number of a channel that stopped)
			self._puneVizibil(self.calcVisibility())
		if self.hdsTrece:
			Converter.changed(self, what)

	def connectDownstream(self, downstream):
		Converter.connectDownstream(self, downstream)
		vis = self.calcVisibility()
		if self.blink:
			if vis:
				self.startBlinking()
			else:
				self.stopBlinking()
		else:
			downstream.visible = vis

	def destroy(self):
		if self.timer:
			self.timer.callback.remove(self.blinkFunc)

	def __getattr__(self, name):
		# only what Python does not find on the object; source and hidden names are not requested further (no loop in __init__).
		if name.startswith("_") or name in ("source", "downstream_elements", "master", "blinking", "timer", "hdsTrece"):
			raise AttributeError(name)
		source = self.__dict__.get("source")
		if source is None:
			raise AttributeError(name)
		valoare = getattr(source, name)
		self.__dict__["hdsTrece"] = True
		return valoare
