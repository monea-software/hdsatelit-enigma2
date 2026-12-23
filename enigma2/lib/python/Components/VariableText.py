from Components.Element import notifyChanged


def _textEticheta(mesaj):
	"""HDSatelit (FXC1, 28.11.2026; JRN1 A9, 7 receivers): what eLabel.setText receives must be str. Plugins (especially
	those written for Python 2) sometimes put bytes or a number; SWIG then refuses with "in method
	'eLabel_setText'" and the screen would no longer open. Bytes are read as UTF-8 (what cannot be read is replaced), the
	rest passes through str(); None and empty text remain "". The set value remains unchanged in self.message (getText)."""
	if not mesaj:
		return ""
	if isinstance(mesaj, str):
		return mesaj
	if isinstance(mesaj, (bytes, bytearray)):
		return bytes(mesaj).decode("utf-8", "replace")
	return str(mesaj)


class VariableText(object):
	"""VariableText can be used for components which have a variable text, based on any widget with setText call"""

	def __init__(self):
		object.__init__(self)
		self.message = ""
		self.instance = None
		self.onTextChanged = []
		if not hasattr(self, "onChanged"):
			self.onChanged = []

	def setText(self, text):
		self.message = text
		if self.instance:
			self.instance.setText(text if text.__class__ is str else _textEticheta(text))
		if self.onTextChanged:
			for callback in list(self.onTextChanged):
				callback()
		# VIT2112A: almost no text has observers; no call for the others
		try:
			observers = self.onChanged
		except AttributeError:
			observers = None
		if observers:
			notifyChanged(self)

	def setMarkedPos(self, pos):
		if self.instance:
			self.instance.setMarkedPos(int(pos))

	def getText(self):
		return self.message

	text = property(getText, setText)

	def postWidgetCreate(self, instance):
		instance.setText(_textEticheta(self.message))

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['VariableText.__init__', 'VariableText.postWidgetCreate'])
