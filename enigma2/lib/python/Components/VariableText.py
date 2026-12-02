from Components.Element import notifyChanged


def _textEticheta(mesaj):
	"""HDSatelit (FXC1, 28.11.2026; JRN1 A9, 7 receptoare): ce primeste eLabel.setText trebuie sa fie str. Pluginurile
	(mai ales cele scrise pentru Python 2) pun uneori octeti sau un numar; SWIG refuza atunci cu "in method
	'eLabel_setText'" si ecranul nu se mai deschidea. Octetii se citesc ca UTF-8 (ce nu se poate citi se inlocuieste),
	restul trece prin str(); None si textul gol raman "". Valoarea pusa ramane neschimbata in self.message (getText)."""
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
			self.instance.setText(_textEticheta(self.message))
		for callback in list(self.onTextChanged):
			callback()
		notifyChanged(self)

	def setMarkedPos(self, pos):
		if self.instance:
			self.instance.setMarkedPos(int(pos))

	def getText(self):
		return self.message

	text = property(getText, setText)

	def postWidgetCreate(self, instance):
		instance.setText(_textEticheta(self.message))

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['VariableText.__init__', 'VariableText.postWidgetCreate'])
