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
		# HDSatelit (PRF0212C): bataia ceasului. Ceasul pornit in __init__ al convertorului merge si pe un ecran care nu s-a
		# aratat niciodata: hide() pe un ecran inca nearatat lasa randarile suspendate cum erau, deci doSuspend(1) nu vine
		# (pe .129: ServicePosition la 500 ms x 2 pe TimeshiftState, 4 apeluri pe secunda cu televizorul pornit). Ceasul se
		# opreste aici; Screen.show -> Renderer.onShow -> doSuspend(0) il porneste din nou. poll() chemat direct (un
		# convertor, o tema, o proba) trage ca inainte; un poll() propriu al subclasei e chemat tot de aici.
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
			for f in (self._hdsBataie, self.poll):
				if f in ceas.callback:
					ceas.callback.remove(f)
			self.__enabled = False


# HDSatelit (PRF0212C): clasele randarilor si convertoarelor, aflate la prima tragere (importul lor aici ar fi circular)
_HDS_CLASE = []


def _hdsFaraPrivitor(convertor):
	"""True cand tot ce e legat in jos de convertor se termina in randari suspendate (Screen.show / hide le schimba
	starea prin onShow / onHide), prin convertoare cel mult: nimic aratat nu are nevoie de tragerea lui. Se uita la
	randari, nu la semnul convertorului: Element.setSuspend cheama doSuspend(0) inainte sa-si schimbe semnul, iar un
	convertor cu doSuspend al lui (VtiTempFan, TrackInfo) cheama poll() atunci. Un convertor fara nimic legat in jos
	(folosit direct din cod) sau legat de alt fel de element trage mai departe, ca inainte."""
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


# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Poll.__init__'])
