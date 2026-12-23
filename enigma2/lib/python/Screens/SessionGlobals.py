from Screens.Screen import Screen
from Components.Sources.CurrentService import CurrentService
from Components.Sources.EventInfo import EventInfo
from Components.Sources.FrontendStatus import FrontendStatus
from Components.Sources.FrontendInfo import FrontendInfo
from Components.Sources.Source import Source
from Components.Sources.TunerInfo import TunerInfo
from Components.Sources.Boolean import Boolean
from Components.Sources.RecordState import RecordState
from Components.Sources.Clock import Clock
from Components.Sources.HdsOAWeather import OAWeather as XWeather
# The installed source can load the plugin before the plugin scan runs.
try:
	from Components.HdsPartiTema import vremeaInstalata
	if vremeaInstalata():
		from Components.HdsAdaptariPluginuri import pregatesteFavoriteMeteo
		pregatesteFavoriteMeteo()
except Exception as error:
	print("[SessionGlobals] OAWeather:", type(error).__name__)
try:
	from Components.Sources.OAWeather import OAWeather
except Exception as _eroareOAWeather:
	# TEH0212B (TODO 15.11 11:00 SAB): OAWeather package puts its source over Components/Sources/OAWeather.py, which imports
	# the plugin on load. A broken plugin or one overwritten by another panel stopped the interface at EVERY boot, even
	# here, before plugins (on .129, 02.12: six stops, then safe mode), so it never got to be put back. Now the interface
	# starts with the image's weather source, and PluginComponent puts the plugin back from feed (HdsPluginDublu).
	print("[SessionGlobals] sursa OAWeather a pluginului nu se incarca (%r): sursa meteo a imaginii" % (_eroareOAWeather,))
	from Components.Sources.HdsOAWeather import OAWeather
from Components.Converter.Combine import Combine
from Components.Renderer.FrontpanelLed import FrontpanelLed


def _loadMSNWeather():
	# Keep a valid fallback even if the legacy import line itself was removed.
	try:
		source = None
		from Components.Sources.MSNWeather import MSNWeather as source
	except Exception as error:
		print("[SessionGlobals] sursa MSNWeather a temei nu se incarca (%r): sursa meteo a imaginii" % (error,))
	if source is None:
		from Components.Sources.HdsMSNWeather import MSNWeather as source
	return source


MSNWeather = _loadMSNWeather()


class SessionGlobals(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		self["CurrentService"] = CurrentService(session.nav)
		self["OAWeather"] = OAWeather()
		self["XWeather"] = XWeather()
		# Keep the identity of the provider actually called, even if it changes the binding.
		source = globals().get("MSNWeather")
		if source is None:
			source = _loadMSNWeather()
			globals()["MSNWeather"] = source
		try:
			self["MSNWeather"] = source()
		except Exception as eroare:
			from Components.Sources.HdsMSNWeather import MSNWeather as SursaMeteoHds
			if source is SursaMeteoHds:
				raise
			print("[SessionGlobals] constructorul MSNWeather nu reuseste (%s): sursa meteo a imaginii" % type(eroare).__name__)
			self["MSNWeather"] = SursaMeteoHds()
		self["Event_Now"] = EventInfo(session.nav, EventInfo.NOW)
		self["Event_Next"] = EventInfo(session.nav, EventInfo.NEXT)
		self["FrontendStatus"] = FrontendStatus(service_source = session.nav.getCurrentService)
		self["FrontendInfo"] = FrontendInfo(navcore = session.nav)
		# Another tuner source name, requested by themes; separate instance for GUI lifecycle.
		self["furyFrontendInfo"] = FrontendInfo(navcore = session.nav)
		self["VideoPicture"] = Source()
		self["TunerInfo"] = TunerInfo()
		self["RecordState"] = RecordState(session)
		self["Standby"] = Boolean(fixed = False)
		# session.CurrentTime, as in standard theme guide (old themes use global.CurrentTime, which remains); clock
		# stays stopped until an element uses it (Element.setSuspend starts it)
		self["CurrentTime"] = Clock()
		self["CurrentTime"].clock_timer.stop()
		
		from Components.SystemInfo import SystemInfo
		
		combine = Combine(func = lambda s: {(False, False): 0, (False, True): 1, (True, False): 2, (True, True): 3}[(s[0].boolean, s[1].boolean)])
		combine.connect(self["Standby"])
		combine.connect(self["RecordState"])

		#                      |  two leds  | single led |
		# recordstate  standby   red green   
		#    false      false    off   on     off
		#    true       false    blnk  on     blnk
		#    false      true      on   off    off
		#    true       true     blnk  off    blnk
		
		PATTERN_ON     = (20, 0xffffffff, 0xffffffff)
		PATTERN_OFF    = (20, 0, 0)
		PATTERN_BLINK  = (20, 0x55555555, 0xa7fccf7a)

		nr_leds = SystemInfo.get("NumFrontpanelLEDs", 0)

		if nr_leds == 1:
			FrontpanelLed(which=0, boolean=False, propriu=True,
				patterns=[PATTERN_OFF, PATTERN_BLINK, PATTERN_OFF, PATTERN_BLINK]).connect(combine)
		elif nr_leds == 2:
			# DM900/DM920: channel 0 is blue, channel 1 red (opposite to the legacy pair).
			rosu, pornit = (1, 0) if SystemInfo.get("machinebuild") in ("dm900", "dm920") else (0, 1)
			FrontpanelLed(which=rosu, boolean=False, propriu=True,
				patterns=[PATTERN_OFF, PATTERN_BLINK, PATTERN_ON, PATTERN_BLINK]).connect(combine)
			FrontpanelLed(which=pornit, boolean=False, propriu=True,
				patterns=[PATTERN_ON, PATTERN_ON, PATTERN_OFF, PATTERN_OFF]).connect(combine)
