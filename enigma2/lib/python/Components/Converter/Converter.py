from Components.Element import Element

class Converter(Element):
	def __init__(self, arguments):
		Element.__init__(self)
		self.converter_arguments = arguments

	def __repr__(self):
		return str(type(self)) + "(" + self.converter_arguments + ")"

	def handleCommand(self, cmd):
		self.source.handleCommand(cmd)

	# API1 (0.8.0): ca in OE-Alliance; convertoarele temelor (AglareServName3) leaga bucatile textului cu separatorul lor
	# (self.separator, cand il au) sau cu un spatiu
	def appendToStringWithSeparator(self, text, part):
		return "%s%s%s" % (text, getattr(self, "separator", "") or " ", part) if text else part
