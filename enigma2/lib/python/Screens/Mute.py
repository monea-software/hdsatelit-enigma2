# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen

# VOL8: with the volume bar in the middle (Screens/Volume.laMijloc) the mute sign also stays in the middle, in the same strip: 96x96
# box centered, with red border (the "MuteMijloc" screen of the theme, if it has one, otherwise the one here, on 1920x1080).
SKIN_MIJLOC = ('<screen name="MuteMijloc" resolution="1920,1080" position="912,764" size="96,96" '
	'backgroundColor="hdsPanelDialog" flags="wfNoBorder">'
	'<eLabel position="0,0" size="96,2" backgroundColor="hdsBad" zPosition="1" />'
	'<eLabel position="0,94" size="96,2" backgroundColor="hdsBad" zPosition="1" />'
	'<eLabel position="0,2" size="2,92" backgroundColor="hdsBad" zPosition="1" />'
	'<eLabel position="94,2" size="2,92" backgroundColor="hdsBad" zPosition="1" />'
	'<ePixmap pixmap="icon/mute.png" position="24,24" size="48,48" alphatest="blend" zPosition="2" />'
	'</screen>')


class Mute(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		from Screens.Volume import locBara, skinSusCentrat
		loc = locBara()
		if loc == "mijloc":
			self.skinName = "MuteMijloc"
			self.skin = SKIN_MIJLOC
		elif loc == "sus_centrat":
			self.skinName = "MuteSusCentrat"
			self.skin = skinSusCentrat(mut=True)
