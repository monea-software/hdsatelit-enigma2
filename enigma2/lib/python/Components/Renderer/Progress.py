# Modified by moneasoftware.com and hdsatelit.com, 2026
from Components.VariableValue import VariableValue
try:
	from Components.VariableValue import intSigur
except ImportError:
	# an update stopped halfway through extraction (0.7.3 -> 0.7.4): Renderer/Progress.py is in the archive before
	# VariableValue.py, so it can be new next to old VariableValue, without intSigur; without the copy below the theme
	# does not load and the UI does not start. Same function as in VariableValue.
	def intSigur(valoare):
		"""value as 32-bit int (clamped to edges); 0 for non-numbers."""
		try:
			valoare = int(valoare)
		except (TypeError, ValueError, OverflowError):
			return 0
		return max(-2147483648, min(2147483647, valoare))
from .Renderer import Renderer

from enigma import eSlider

class Progress(VariableValue, Renderer):
	def __init__(self):
		Renderer.__init__(self)
		VariableValue.__init__(self)
		self.__start = 0
		self.__end = 100

	GUI_WIDGET = eSlider

	def applySkin(self, desktop, parent):
		# Only the image's XML opts in. Consume this attribute before the common skin parser.
		roles = {"epg": 1, "signal": 2, "quality": 2}
		role = 0
		original = self.skinAttributes
		if self.skinAttributes is not None:
			attributes = []
			for name, value in self.skinAttributes:
				if name == "hdsProgressRole":
					role = roles.get(value, 0)
				else:
					attributes.append((name, value))
			self.skinAttributes = attributes
		try:
			result = Renderer.applySkin(self, desktop, parent)
		finally:
			self.skinAttributes = original
		# The old ABI remains usable during a package update; the uniform foreground stays intact.
		if hasattr(self.instance, "setHdsProgressRole"):
			self.instance.setHdsProgressRole(role)
		return result

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			(self.range, self.value) = ((0, 1), 0)
			return

		range = intSigur(self.source.range or 100) or 100
		value = intSigur(self.source.value)
		# bar shows only between 0 and end: a weird position (timeshift with unrepaired PTS) does not go out of it.
		value = max(0, min(range, value)) if range > 0 else 0
		(self.range, self.value) = ((0, range), value)

	GUI_WIDGET = eSlider

	def postWidgetCreate(self, instance):
		instance.setRange(intSigur(self.__start), intSigur(self.__end))

	def setRange(self, range):
		(self.__start, self.__end) = range
		if self.instance is not None:
			self.instance.setRange(intSigur(self.__start), intSigur(self.__end))

	def getRange(self):
		return (self.__start, self.__end)

	range = property(getRange, setRange)
