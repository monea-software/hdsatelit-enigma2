# -*- coding: utf-8 -*-
# Luat din sursele GPL enigma2 (OE-Alliance), commitul 29d951a6ec2e (12.11.2026), fisierul lib/python/Components/Renderer/VtiEmuInfo.py.
# Licenta GPL-2.0 (ca enigma2); notele autorilor de mai jos raman neschimbate. Adus in imaginea HD Satelit (lotul TOT,
# 12.11.2026) ca temele si pluginurile scrise pentru imaginile OE-Alliance sa-si gaseasca toate componentele.
# Schimbat de HD Satelit (CAS2, 28.11.2026): config.misc.ecm_info, pe care imaginea nu il are, citit cu paza (lipsa = Nu, ca in
# OE-Alliance); inainte textul cadea cu SetareLipsa la fiecare schimbare.
from enigma import eLabel

from Components.config import config
from Components.VariableText import VariableText
from Components.Renderer.Renderer import Renderer
from Tools.Directories import SCOPE_SYSETC, resolveFilename


class VtiEmuInfo(VariableText, Renderer):

	GUI_WIDGET = eLabel

	def __init__(self):
		Renderer.__init__(self)
		VariableText.__init__(self)

	# Schimbat de HD Satelit (MI7, 15.11.2026), ca Label.connect: Renderer.connect cheama deja changed; legatura ca in
	# Element.connect, iar textul se cere o singura data, dupa legatura completa.
	def connect(self, source):
		assert not self.SINGLE_SOURCE or self.source is None
		self.sources.append(source)
		self.source = source
		source.connectDownstream(self)
		self.changed((self.CHANGED_DEFAULT,))

	def changed(self, what):
		self.text = "not detected Softcam" if what[0] == self.CHANGED_CLEAR else self.getVtiEmuInfo()

	def getVtiEmuInfo(self):
		try:
			pornit = bool(config.misc.ecm_info.value)
		except (AttributeError, KeyError):
			pornit = False
		if pornit:
			try:
				with open(resolveFilename(SCOPE_SYSETC, "/tmp/.emu.info")) as fd:
					emuversion = fd.readline()
				return emuversion
			except OSError:
				return "not detected Softcam"

		else:
			return " "
