from enigma import eTimer

class Poll(object):
	def __init__(self):
		self.__poll_timer = eTimer()
		self.__poll_timer.callback.append(self._hdsBataie)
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

	def _hdsBataie(self):
		# HDSatelit (PRF0212C): clock tick. The clock started in the converter's __init__ also runs on a screen that has
		# never been shown: hide() on a screen not yet shown leaves renders suspended as they were, so doSuspend(1) is not
		# triggered (on .129: ServicePosition at 500 ms x 2 on TimeshiftState, 4 calls per second with the TV on). The
		# clock stops here; Screen.show -> Renderer.onShow -> doSuspend(0) starts it again. poll() called directly
		# (a converter, a skin, a test) pulls as before; a subclass's own poll() is also called from here.
		if _hdsFaraPrivitor(self):
			self.__poll_timer.stop()
			return
		self.poll()

	def poll(self):
		try:
			from Components.HdsApelLent import cheama
		except ImportError:
			self.changed((self.CHANGED_POLL,))
		else:
			cheama(self.changed, (self.CHANGED_POLL,))

	def doSuspend(self, suspended):
		# A converter can borrow the method before the clock initializes.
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
			for f in (self._hdsBataie, self.poll):
				if f in ceas.callback:
					ceas.callback.remove(f)
			self.__enabled = False


# HDSatelit (PRF0212C): render and converter classes, at the first pull (importing them here would be circular).
_HDS_CLASE = []


def _hdsFaraPrivitor(convertor):
	"""True when everything linked down from the converter ends in suspended renders (Screen.show / hide changes
	their state via onShow / onHide), through converters at most: nothing shown needs its pull. It looks at renders,
	not the converter's flag: Element.setSuspend calls doSuspend(0) before changing its flag, and a converter
	with its own doSuspend (VtiTempFan, TrackInfo) calls poll() then. A converter with nothing linked down (used
	directly from code) or linked to another type of element pulls further, as before."""
	jos = getattr(convertor, "downstream_elements", None)
	if not jos:
		return False
	if not _HDS_CLASE:
		try:
			from Components.Renderer.Renderer import Renderer
			from Components.Converter.Converter import Converter
		except ImportError:
			return False
		_HDS_CLASE.extend((Renderer, Converter))
	return _hdsToateSuspendate(jos, _HDS_CLASE[0], _HDS_CLASE[1], 0)


def _hdsToateSuspendate(jos, Renderer, Converter, adancime):
	for element in jos:
		if isinstance(element, Renderer):
			if getattr(element, "suspended", None) is not True:
				return False
		elif isinstance(element, Converter):
			mai_jos = getattr(element, "downstream_elements", None)
			if not mai_jos or adancime >= 8 or not _hdsToateSuspendate(mai_jos, Renderer, Converter, adancime + 1):
				return False
		else:
			return False
	return True


# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Poll.__init__'])
