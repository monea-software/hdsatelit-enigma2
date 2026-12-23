# -*- coding: utf-8 -*-
# Modified by moneasoftware.com and hdsatelit.com, 2026
from Components.Converter.Converter import Converter
from enigma import iServiceInformation, iPlayableService, iPlayableServicePtr
from Components.Element import cached

class ServiceName(Converter, object):
	NAME = 0
	PROVIDER = 1
	REFERENCE = 2
	NAME_ONLY = 3

	def __init__(self, type):
		Converter.__init__(self, type)
		if type == "Provider":
			self.type = self.PROVIDER
		elif type == "Reference":
			self.type = self.REFERENCE
		elif type == "NameOnly":
			self.type = self.NAME_ONLY
		else:
			self.type = self.NAME

	def getServiceInfoValue(self, info, what, ref=None):
		v = ref and info.getInfo(ref, what) or info.getInfo(what)
		if v != iServiceInformation.resIsString:
			return "N/A"
		return ref and info.getInfoString(ref, what) or info.getInfoString(what)

	@cached
	def getText(self):
		service = self.source.service
		if isinstance(service, iPlayableServicePtr):
			info = service and service.info()
			ref = None
		else: # reference
			info = service and self.source.info
			ref = service
		if info is None:
			return ""
		if self.type in (self.NAME, self.NAME_ONLY):
			name = ref and info.getName(ref)
			if name is None:
				name = info.getName()
			name = name.replace('\xc2\x86', '').replace('\xc2\x87', '')
			# The LCD skin requests only the name, without number or program; '_' is a space.
			return name.replace('_', ' ') if self.type == self.NAME_ONLY else name
		elif self.type == self.PROVIDER:
			v = self.getServiceInfoValue(info, iServiceInformation.sProvider, ref)
			# HDSatelit: provider created by scanning from the transponder ("DVB-S2 8PSK 11222H 330.0°E") written for humans.
			try:
				from Components.HdsFurnizori import aratat_in_informatii
				return aratat_in_informatii(v) if v else v
			except Exception:
				return v
		elif self.type == self.REFERENCE:
			v = self.getServiceInfoValue(info, iServiceInformation.sServiceref, ref)
			# A reference from the channel list or guide: static DVB channel info does not provide sServiceref ("N/A"), so the
			# reference itself is provided, so the channel logo (Renderer/Picon.py) can be found there too.
			if v == "N/A" and ref is not None:
				try:
					return ref.toString()
				except Exception:
					pass
			# A started stream (servicemp3) does not provide its reference via info: navigation knows it, so its logo can be found on the bar and
			# radio screen.
			if (not v or v == "N/A") and ref is None and self.source.__class__.__name__ == "CurrentService":
				try:
					import NavigationInstance
					acum = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
					if acum is not None and acum.valid():
						return acum.toString()
				except Exception:
					pass
			return v

	text = property(getText)

	def changed(self, what):
		if what[0] != self.CHANGED_SPECIFIC or what[1] == iPlayableService.evStart:
			Converter.changed(self, what)
		elif self.type in (self.NAME, self.NAME_ONLY):
			# Navigation still exposes the old player during evEnd.
			if what[1] == iPlayableService.evEnd:
				Converter.changed(self, (self.CHANGED_CLEAR,))
			elif what[1] in (iPlayableService.evUpdatedInfo, getattr(iPlayableService, "evServiceNameChanged", None)):
				Converter.changed(self, what)
