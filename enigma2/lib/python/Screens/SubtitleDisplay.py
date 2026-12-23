# Modified by moneasoftware.com and hdsatelit.com, 2026
from Screens.Screen import Screen

class SubtitleDisplay(Screen):
	# the window of the subtitles (the service puts an eSubtitleWidget in it)
	def __init__(self, session, *args, **kwargs):
		Screen.__init__(self, session, *args, **kwargs)
		# API1 (0.8.0): themes made for other images put a text with the name subtitles in the screen; for us, the subtitles are drawn by
		# the kernel (eSubtitleWidget), so the element remains hidden and the theme is not missing anything (hd_glass17, MaxyPro: 14 receivers)
		try:
			from Components.Label import Label
			self["subtitles"] = Label()
			self.onLayoutFinish.append(self["subtitles"].hide)
		except Exception as e:
			print("[SubtitleDisplay] the subtitles element of other themes was not set: %s" % e)
		# HDSatelit: the look of the text subtitles chosen by the user (Components/HdsSubtitrariAspect.py:
		# font, weight, size and color of the letters, outline, shadow, background, height, line spacing), set before
		# the first subtitle. Never stops the subtitles.
		try:
			from Components import HdsSubtitrariAspect
			HdsSubtitrariAspect.pornire()
		except Exception as e:
			print("[SubtitleDisplay] the look of the text subtitles was not set: %s" % e)
		try:
			from Components import HdsDublaj
			HdsDublaj.leaga()
		except Exception as e:
			print("[HdsDublaj] %s" % type(e).__name__)
		# HDSatelit: the DVB subtitle pictures read as text (OCR, Components/HdsOcrSubtitrari.py) when
		# "Magnification of DVB subtitles" = OCR; set now and again on every change of that setting. Never stops the
		# subtitles: without it the pictures are shown, as before.
		try:
			from Components import HdsOcrSubtitrari
			HdsOcrSubtitrari.legaNucleul()
		except Exception as e:
			print("[SubtitleDisplay] OCR of the DVB subtitles was not set up: %s" % e)
		# automatic translation of the text subtitles (teletext, files, the text read from DVB pages;
		# Components/HdsTraducereSubtitrari.py) when it is turned on; set now and again on every change of its settings.
		# Never stops the subtitles: without it the original text is shown, as before.
		try:
			from Components import HdsTraducereSubtitrari
			HdsTraducereSubtitrari.legaNucleul()
		except Exception as e:
			print("[SubtitleDisplay] the translation of the subtitles was not set up: %s" % e)
		try:
			from Components import HdsImagineIntarziata
			HdsImagineIntarziata.leaga()
		except Exception as e:
			print("[SubtitleDisplay] the late picture was not set up: %s" % e)

	def applySkin(self):
		super().applySkin()
		# The service sizes its subtitle widget from this window after layout.
		# Keep percentage margins relative to the OSD even if the skin moved or resized it.
		from enigma import ePoint, getDesktop
		size = getDesktop(0).size()
		if size.width() > 0 and size.height() > 0:
			self.instance.resize(size)
			self.instance.move(ePoint(0, 0))

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['SubtitleDisplay.__init__'])
