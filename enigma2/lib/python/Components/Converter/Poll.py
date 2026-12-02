from enigma import eTimer

class Poll(object):
	def __init__(self):
		self.__poll_timer = eTimer()
		self.__poll_timer.callback.append(self.poll)
		self.__interval = 1000
		self.__enabled = False

	def __setInterval(self, interval):
		self.__interval = interval
		if self.__enabled:
			self.__poll_timer.start(self.__interval)
		else:
			self.__poll_timer.stop()
	
	def __setEnable(self, enabled):
		self.__enabled = enabled
		self.poll_interval = self.__interval

	poll_interval = property(lambda self: self.__interval, __setInterval)
	poll_enabled = property(lambda self: self.__enabled, __setEnable)

	def poll(self):
		try:
			from Components.HdsApelLent import cheama
		except ImportError:
			self.changed((self.CHANGED_POLL,))
		else:
			cheama(self.changed, (self.CHANGED_POLL,))

	def doSuspend(self, suspended):
		# Un convertor poate imprumuta metoda inainte de initializarea ceasului.
		if getattr(self, "_Poll__enabled", False):
			if suspended:
				self.__poll_timer.stop()
			else:
				self.poll()
				self.poll_enabled = True

	def destroy(self):
		ceas = getattr(self, "_Poll__poll_timer", None)
		if ceas is not None:
			ceas.stop()
			if self.poll in ceas.callback:
				ceas.callback.remove(self.poll)
			self.__enabled = False

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Poll.__init__'])
