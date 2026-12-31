# Modified by moneasoftware.com and hdsatelit.com, 2026
from Components.Element import cached
from enigma import eServiceCenter, eServiceReference as Ref
from .Source import Source

class ServiceEvent(Source, object):
	def __init__(self):
		Source.__init__(self)
		self.service = None 

	@cached
	def getCurrentService(self):
		return self.service

	@cached
	def getCurrentEvent(self):
		if not self.service:
			return self.service
		info = self.info
		return info and info.getEvent(self.service)

	@cached
	def getInfo(self):
		return self.service and eServiceCenter.getInstance().info(self.service)

	event = property(getCurrentEvent)
	info = property(getInfo)

	def newService(self, ref, event=None):          # other images give the event too, and the modules of themes call it so (TLMSpeedHook)
		if not self.service or not ref or self.service != ref:
			self.service = ref
			if not ref:
				self.changed((self.CHANGED_CLEAR,))
			else:
				self.changed((self.CHANGED_ALL,))
