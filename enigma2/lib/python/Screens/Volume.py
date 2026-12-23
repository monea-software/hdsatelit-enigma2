# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen
from Components.VolumeBar import VolumeBar

# VOL8 (ozgurc67, Vu+ Solo SE): bar in the middle, chosen in Menu > Audio & Sound Tracks > Volume and delay ("Volume bar
# position") or on the web (/volume-delay). Only with HD Satelit theme (Classic or Pro): the theme's "VolumeMijloc" screen,
# if it ever has one, otherwise the one written here (written on 1920x1080; skin.py scales it to 2K and shrinks it to
# 720p, like the other screens in the code with resolution=). With a foreign theme, the theme's "Volume" screen
# always remains. Layout (1920x1080): 960x120 box centered horizontally, in the bottom third (y 752..872), icon, wide bar
# and, when requested, the number (HdsBold 72: "100" has 123 px, 159 px with Text size at 130%, its box 168: VOL1,
# tamiciav7, 0.8.0; before 152, which cut the zero from 110%). Mute sign in the middle: Screens/Mute.py.
MIJLOC_X, MIJLOC_Y, MIJLOC_L, MIJLOC_I = 480, 752, 960, 120


def _chenar(l, i, culoare, g=2):
	return "".join('<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="1" />' % (x, y, w, h, culoare)
		for x, y, w, h in ((0, 0, l, g), (0, i - g, l, g), (0, g, g, i - 2 * g), (l - g, g, g, i - 2 * g)))


def skinMijloc(cuNumar):
	"""Volume bar screen in the middle (with or without number), written on 1920x1080."""
	l, i = MIJLOC_L, MIJLOC_I
	capat = 784 - 24 if cuNumar else l - 28
	numar = ('<widget name="VolumeText" conditional="VolumeText" position="768,12" size="168,96" font="HdsBold;72" '
		'foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" halign="right" valign="center" '
		'zPosition="2" />') if cuNumar else ""
	return ('<screen name="VolumeMijloc" resolution="1920,1080" position="%d,%d" size="%d,%d" '
		'backgroundColor="hdsPanelDialog" flags="wfNoBorder">' % (MIJLOC_X, MIJLOC_Y, l, i) +
		_chenar(l, i, "hdsTrack") +
		'<ePixmap pixmap="icon/vol.png" position="28,36" size="48,48" alphatest="blend" zPosition="2" />'
		'<eLabel position="100,48" size="%d,24" backgroundColor="hdsTrack" zPosition="1" />' % (capat - 100) +
		'<widget name="Volume" conditional="Volume" position="102,50" size="%d,20" foregroundColor="hdsBrandLight" '
		'backgroundColor="hdsTrack" zPosition="2" />' % (capat - 104) +
		numar + '</screen>')


def skinSusCentrat(cuNumar=False, mut=False):
	"""Use the same 1080p design grid and icon slot for both overlays."""
	from Components import HdsTemaTv
	from Components.config import config
	bara = getattr(getattr(config, "usage", None), "hds_bara_sus", None)
	sus = bara is not None and bara.value
	latimeBara, inaltime, spatiu = 616, 60, 4
	x = (1920 - latimeBara) // 2
	# InfoBar.hdsAseazaBara moves the window by one 25th of the screen.
	# Pro occupies rows 54..189 including the optional status row. Other themes move a 232px panel.
	decalaj = 1080 // 25
	y = decalaj + 54 - spatiu - inaltime
	if HdsTemaTv.activa() == "pro":
		if not sus:
			y = 190 + spatiu
	elif sus:
		y = decalaj + 232 + spatiu
	nume, latime, icon, culoare = ("MuteSusCentrat", 56, "mute", "hdsBad") if mut else (
		"VolumeSusCentrat", latimeBara, "vol", "hdsTrack")
	xml = ('<screen name="%s" resolution="1920,1080" position="%d,%d" size="%d,%d" '
		'backgroundColor="hdsPanelDialog" flags="wfNoBorder">' % (nume, x, y, latime, inaltime) +
		_chenar(latime, inaltime, culoare) +
		'<ePixmap pixmap="icon/%s.png" position="8,10" size="40,40" scale="1" alphatest="blend" zPosition="2" />' % icon)
	if not mut:
		lungime = 470 if cuNumar else 544
		xml += ('<eLabel position="58,13" size="%d,34" backgroundColor="hdsTrack" zPosition="1" />' % (lungime + 4) +
			'<widget name="Volume" conditional="Volume" position="60,15" size="%d,30" foregroundColor="hdsBrandLight" '
			'backgroundColor="hdsTrack" zPosition="2" />' % lungime)
		if cuNumar:
			xml += ('<widget name="VolumeText" conditional="VolumeText" position="534,4" size="78,52" font="HdsBold;32" '
				'foregroundColor="hdsText" backgroundColor="hdsPanelDialog" transparent="1" halign="center" '
				'valign="center" noWrap="1" zPosition="2" />')
	return xml + '</screen>'


def _setari():
	try:
		from Components import HdsSetariSunet
		return HdsSetariSunet
	except Exception as e:
		print("[Volume] Components/HdsSetariSunet.py nu se poate incarca: %s" % e)
		return None


def temaStraina():
	try:
		import skin
		return bool(skin.dosareSkinStraine)
	except Exception:
		return False


def locBara():
	"""Return the effective position, leaving external skins in control."""
	s = _setari()
	try:
		if s is not None and not temaStraina():
			return s.locVolum()
	except Exception:
		pass
	return "dreapta"


def laMijloc():
	return locBara() == "mijloc"


def cuNumar():
	"""Number next to the bar: with a foreign theme when the theme requests it (as before), with HD Satelit theme after setting."""
	if temaStraina():
		return True
	s = _setari()
	try:
		return s is not None and s.numarVolum()
	except Exception:
		return False


class Volume(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		
		self.volumeBar = VolumeBar()
		
		self["Volume"] = self.volumeBar
		loc = locBara()
		self.mijloc = loc == "mijloc"
		self.numar = cuNumar()
		if self.mijloc:
			self.skinName = "VolumeMijloc"
			self.skin = skinMijloc(self.numar)
		elif loc == "sus_centrat":
			self.skinName = "VolumeSusCentrat"
			self.skin = skinSusCentrat(self.numar)
		# External skins may request the label independently of the built-in setting.
		if self.numar:
			from Components.Label import Label
			self["VolumeText"] = Label("")
		
	def setValue(self, vol):
		self.volumeBar.setValue(vol)
		if "VolumeText" in self:
			self["VolumeText"].setText(str(vol))
