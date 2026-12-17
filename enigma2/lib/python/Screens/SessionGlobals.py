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
try:
	from Components.Sources.OAWeather import OAWeather
except Exception as _eroareOAWeather:
	# TEH0212B (TODO 15.11 11:00 SAB): pachetul OAWeather pune peste Components/Sources/OAWeather.py sursa lui, care importa
	# pluginul la incarcare. Un plugin stricat sau scris peste de alt panou oprea interfata la FIECARE pornire, chiar aici,
	# inainte de pluginuri (pe .129, 02.12: sase opriri, apoi modul sigur), deci nu mai ajungea sa fie pus la loc. Acum
	# interfata porneste cu sursa meteo a imaginii, iar PluginComponent pune pluginul la loc din feed (HdsPluginDublu).
	print("[SessionGlobals] sursa OAWeather a pluginului nu se incarca (%r): sursa meteo a imaginii" % (_eroareOAWeather,))
	from Components.Sources.HdsOAWeather import OAWeather
try:
	from Components.Sources.MSNWeather import MSNWeather
except Exception as _eroareMSNWeather:
	# HOT0312A (03.12.2026, AS383): o tema (Fury-FHD) pune peste Components/Sources/MSNWeather.py sursa ei; la stergerea temei
	# fisierul pleaca, iar importul de aici oprea interfata la FIECARE pornire, inainte de pluginuri (ca OAWeather, TEH0212B).
	print("[SessionGlobals] sursa MSNWeather a temei nu se incarca (%r): sursa meteo a imaginii" % (_eroareMSNWeather,))
	from Components.Sources.HdsMSNWeather import MSNWeather
from Components.Converter.Combine import Combine
from Components.Renderer.FrontpanelLed import FrontpanelLed

class SessionGlobals(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)
		self["CurrentService"] = CurrentService(session.nav)
		self["OAWeather"] = OAWeather()
		self["XWeather"] = XWeather()
		try:
			self["MSNWeather"] = MSNWeather()
		except Exception as eroare:
			from Components.Sources.HdsMSNWeather import MSNWeather as SursaMeteoHds
			if MSNWeather is SursaMeteoHds:
				raise
			print("[SessionGlobals] constructorul MSNWeather nu reuseste (%s): sursa meteo a imaginii" % type(eroare).__name__)
			self["MSNWeather"] = SursaMeteoHds()
		self["Event_Now"] = EventInfo(session.nav, EventInfo.NOW)
		self["Event_Next"] = EventInfo(session.nav, EventInfo.NEXT)
		self["FrontendStatus"] = FrontendStatus(service_source = session.nav.getCurrentService)
		self["FrontendInfo"] = FrontendInfo(navcore = session.nav)
		# Un alt nume al sursei tunerului, cerut de teme; instanta separata pentru ciclul de viata GUI.
		self["furyFrontendInfo"] = FrontendInfo(navcore = session.nav)
		self["VideoPicture"] = Source()
		self["TunerInfo"] = TunerInfo()
		self["RecordState"] = RecordState(session)
		self["Standby"] = Boolean(fixed = False)
		# session.CurrentTime, ca in ghidul temelor standard (temele vechi folosesc global.CurrentTime, care ramane); ceasul
		# sta oprit pana cand un element il foloseste (Element.setSuspend il porneste)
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
