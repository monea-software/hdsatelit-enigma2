# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen

from Components.Label import Label


def leagaStareaPlayerului(ecran):
	"""Movie bar components follow the same state flow as the PVR window."""
	from Components.HdsNumeStandard import adauga, temaStraina
	from Components.Pixmap import MultiPixmap
	if not temaStraina():
		return
	adauga(ecran, "speed", Label)
	adauga(ecran, "statusicon", MultiPixmap, ascuns=True)

	def schimbata(stare):
		actualizeazaStareTema(ecran, stare[3])

	def arata():
		schimbata(ecran.seekstate)

	def inchide():
		for lista, callback in ((ecran.onPlayStateChanged, schimbata), (ecran.onShow, arata)):
			if callback in lista:
				lista.remove(callback)

	ecran.onPlayStateChanged.append(schimbata)
	ecran.onShow.append(arata)
	ecran.onClose.append(inchide)


def actualizeazaStareTema(ecran, stare):
	"""Icon and speed, from service state, for both playback windows."""
	if "statusicon" not in ecran:
		return
	viteza = ""
	if stare == ">":
		poza = 0
	elif stare == "||":
		poza = 1
	elif stare == "END":
		poza = 2
	elif stare.startswith(">>") or stare.startswith("<<"):
		poza = 3 if stare.startswith(">>") else 4
		bucati = stare.split()
		viteza = bucati[-1] if len(bucati) > 1 else ""
	elif stare.startswith("/"):
		poza = 5
		viteza = stare
	else:
		return
	try:
		ecran["statusicon"].setPixmapNum(poza)
		ecran["statusicon"].show()
	except Exception as e:
		print("[PVRState] statusicon: %s" % e)
	if "speed" in ecran:
		ecran["speed"].setText(viteza)


def pozitiePunct(x_bara, latime_bara, pozitie, lungime):
	"""PTSSeekPointer point x as in OE-Alliance (ptsSeekPointerSetCurrentPos): left margin of the PTSSeekBack bar, plus 8,
	plus the full percentage played of the bar width; themes are drawn according to this formula. None when length is unknown."""
	if pozitie is None or lungime is None or lungime < 1:
		return None
	return int(x_bara) + 8 + int((float(int((pozitie * 100) / lungime)) / 100) * latime_bara)

class PVRState(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		self["state"] = Label(text="")
		# foreign themes (standard names for playback and timeshift status window): show name, speed, status
		# icon and position indicator; only under a theme other than HD Satelit (HdsNumeStandard)
		from Components.HdsNumeStandard import adauga
		from Components.Pixmap import MultiPixmap, Pixmap
		if adauga(self, "eventname", Label) is not None:
			self.onShow.append(self._numeEmisiune)
		adauga(self, "speed", Label)
		adauga(self, "statusicon", MultiPixmap, ascuns=True)
		adauga(self, "PTSSeekBack", Pixmap, ascuns=True)
		# point on the timeshift bar and its bar (TSR 0.7.6, wlad-sat: they remained hidden): the point moves according to playback position
		# when the window is shown and then once per second while it remains on screen (OE-Alliance moves it only on show); without position
		# they remain hidden
		if adauga(self, "PTSSeekPointer", Pixmap, ascuns=True) is not None:
			from enigma import eTimer
			self.hdsCeasPunct = eTimer()
			self.hdsCeasPunct.callback.append(self.mutaPunct)
			self.onShow.append(self._punctPornit)
			self.onHide.append(self._punctOprit)
			self.onClose.append(self._punctOprit)

	def _punctPornit(self):
		self.mutaPunct()
		self.hdsCeasPunct.start(1000, False)

	def _punctOprit(self):
		self.hdsCeasPunct.stop()

	def _pozitieRedare(self):
		"""(position, length) of playback, in seek units, or None when the service cannot be seeked"""
		try:
			serviciu = self.session.nav.getCurrentService()
			seek = serviciu and serviciu.seek()
			if seek is None or not seek.isCurrentlySeekable():
				return None
			lungime = seek.getLength()
			pozitie = seek.getPlayPosition()
		except Exception as e:
			print("[PVRState] pozitia redarii: %s" % e)
			return None
		if lungime[0] or pozitie[0]:
			return None
		from Components import HdsTimpFilm
		return HdsTimpFilm.pozitie(pozitie[1]), lungime[1]

	def mutaPunct(self):
		"""PTSSeekPointer at playback position on the PTSSeekBack bar (pozitiePunct); both are visible, as in OE-Alliance, only when the
		service can be seeked and length is known, otherwise they remain hidden"""
		punct = self.get("PTSSeekPointer")
		bara = self.get("PTSSeekBack")
		if getattr(punct, "instance", None) is None or getattr(bara, "instance", None) is None:
			return
		x = None
		redare = self._pozitieRedare()
		if redare is not None:
			x = pozitiePunct(bara.instance.position().x(), bara.instance.size().width(), redare[0], redare[1])
		if x is None:
			punct.hide()
			bara.hide()
			return
		punct.setPosition(x, punct.position[1])
		bara.show()
		punct.show()

	def _numeEmisiune(self):
		"""name of the played show (of the recording or channel in timeshift), when known"""
		nume = ""
		try:
			serviciu = self.session.nav.getCurrentService()
			info = serviciu and serviciu.info()
			ev = info and info.getEvent(0)
			nume = ev and ev.getEventName() or ""
		except Exception:
			pass
		self["eventname"].setText(nume)

	def stareTema(self, stare):
		"""Status icon and speed for foreign themes (0.7.5, MOH), after the playback status text, as in OE-Alliance:
		picture 0 play, 1 pause, 2 end, 3 forward, 4 rewind, 5 slow; speed "8x" for seek, "/2" for slow. Without
		foreign theme (statusicon not set by HdsNumeStandard) it does nothing."""
		if getattr(self, "hdsCeasPunct", None) is not None:
			self.mutaPunct()
		actualizeazaStareTema(self, stare)

class TimeshiftState(PVRState):
	pass
