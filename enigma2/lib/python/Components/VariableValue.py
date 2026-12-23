# Modified by moneasoftware.com and hdsatelit.com, 2026
# eSlider.setValue/setRange take a 32-bit int: a larger value (e.g., position in timeshift with unrepaired PTS,
# "fixup PTS failed") gave OverflowError in poll and stopped the interface (code 137). The value is clamped in int32.
_INT_MIN = -2147483648
_INT_MAX = 2147483647


def intSigur(valoare):
	"""value as 32-bit int (clamped to edges); 0 for non-numbers."""
	try:
		valoare = int(valoare)
	except (TypeError, ValueError, OverflowError):
		return 0
	return max(_INT_MIN, min(_INT_MAX, valoare))


class VariableValue(object):
	"""VariableValue can be used for components which have a variable value (like eSlider), based on any widget with setValue call"""
	
	def __init__(self):
		self.__value = 0

	def setValue(self, value):
		self.__value = value
		if self.instance:
			try:
				self.instance.setValue(intSigur(self.__value))
			except (TypeError, OverflowError):
				self.instance.setValue(0)

	def getValue(self):
		return self.__value

	def postWidgetCreate(self, instance):
		print(self)
		print(self.GUI_WIDGET)
		self.instance.setValue(intSigur(self.__value))

	value = property(getValue, setValue)
