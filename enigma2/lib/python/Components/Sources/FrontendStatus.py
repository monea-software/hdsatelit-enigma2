# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Source import Source
from enigma import eTimer

class FrontendStatus(Source):
	"""Tuner status (level, quality, BER, locked) for theme elements linked to it.

	On the played service (service_source, as global source from SessionGlobals) it reads only as long as something related to
	it is seen: the clock starts at the first display (doSuspend(0)) and stops at the hiding of the last element
	(doSuspend(1)). Before, it started from the constructor; the source from SessionGlobals, to which the HD Satelit theme links
	nothing, never received doSuspend(1) (Element starts suspended, doSuspend comes only on change) and requested tuner
	status every second, for no one (6 requests per second, on I2C at Vu+). With a given tuner (frontend_source: plugin tuning
	screens, opened on request, which can read .snr / .lock directly, without linked element) the clock starts from the
	constructor, as before."""
	def __init__(self, service_source = None, frontend_source = None, update_interval = 1000):
		Source.__init__(self)
		self.update_interval = update_interval
		self.service_source = service_source
		self.frontend_source = frontend_source
		self.invalidate()
		self.poll_timer = eTimer()
		self.poll_timer.callback.append(self.updateFrontendStatus)
		self._mereu = frontend_source is not None
		if self._mereu:
			self.poll_timer.start(update_interval, True)

	def invalidate(self):
		self.snr = self.agc = self.ber = self.lock = self.snr_db = 0

	def updateFrontendStatus(self):
		status = self.getFrontendStatus()
		if not status:
			self.invalidate()
		else:
			self.snr = status.get("tuner_signal_quality") or 0
			self.snr_db = status.get("tuner_signal_quality_db") or 0
			self.agc = status.get("tuner_signal_power") or 0
			self.ber = status.get("tuner_bit_error_rate") or 0
			self.lock = status.get("tuner_locked") or 0
		self.changed((self.CHANGED_ALL, ))
		if self._mereu or not self.suspended:
			self.poll_timer.start(self.update_interval, True)

	def getFrontendStatus(self):
		if self.frontend_source:
			frontend = self.frontend_source()
			dict = { }
			if frontend:
				frontend.getFrontendStatus(dict)
			return dict
		elif self.service_source:
			service = self.service_source()
			feinfo = service and _feServiciu(service)
			return feinfo and feinfo.getFrontendStatus()
		else:
			return None

	def doSuspend(self, suspended):
		if suspended:
			self.poll_timer.stop()
		else:
			# Element sets the new status only after doSuspend: the clock is started here, not in updateFrontendStatus.
			self.updateFrontendStatus()
			self.poll_timer.start(self.update_interval, True)

	def destroy(self):
		self.poll_timer.stop()
		self.poll_timer.callback.remove(self.updateFrontendStatus)
		Source.destroy(self)


def _feServiciu(service):
	"""frontendInfo of the played service; at Stream Relay, of the tuner holding the channel (Hds.DabT2.server8001)."""
	try:
		from Hds.DabT2.server8001 import frontend_serviciu
	except Exception:
		return service.frontendInfo()
	return frontend_serviciu(service)
