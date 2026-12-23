# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsConvertoareStraine.py: converters requested by external themes. The module does not load at all as long as no screen from an
# external theme that requests one of them is opened; image screens receive the image converters, unchanged.
#
# Those with additional types (have the image converter name and derive from it; skin.py, readSourceWidget provide them, only to screens in the
#   theme): ServiceInfo, EventName, EventTime, ClockToText, ServiceName, FrontendInfo, ConditionalShowHide, TemplatedMultiContent, RdsInfo, MovieInfo,
#   TunerInfo.
# Those the image does not have, with the name from XML. They are not own files in Components/Converter, so that a theme package that brings a
# file with the same name installs without conflict and remains its own (Components/HdsTemaExterna.py shows them to the import only when the
# file does not exist): ClientsStreaming, CpuUsage, CryptoInfo, EventInfo, ExtendedServiceInfo, HddState, LayoutInfo, MovieReference,
# PliExtraInfo, RotorPosition, ServiceName2, ServiceOrbitalPosition, StreamInfo, TransponderInfo, VAudioInfo, VNetSpeedInfo, VServiceInfo, and
# (11.11.2026) SCServicePosition, AnalogClock, ConfigEntryTestVisible, ConverterRotator, TextCase. From 11.11.2026 the names without file are visible
# at import and under HD Satelit theme (Components/Converter/__init__.py), for plugins with skin in code.
#
# Data comes from what the image has (HdsCommon, HdsInfo, guide); a value we do not know remains empty, it is not invented.
import os
import re
import time
from threading import RLock as _RLock

from enigma import iServiceInformation, iPlayableService
from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached
from Components.Converter.ServiceInfo import ServiceInfo as _ServiceInfo
from Components.Converter.EventName import EventName as _EventName
from Components.Converter.EventTime import EventTime as _EventTime
from Components.Converter.ClockToText import ClockToText as _ClockToText, dataText as _dataText
from Components.Converter.ServiceName import ServiceName as _ServiceName
from Components.Converter.ConditionalShowHide import ConditionalShowHide as _ConditionalShowHide
from Components.Converter.FrontendInfo import FrontendInfo as _FrontendInfo
from Components.Converter.StringList import StringList
from Components.Converter.TemplatedMultiContent import TemplatedMultiContent as _TemplatedMultiContent

try:
	from Components.Converter import HdsCommon as C
except Exception:
	C = None

_LAT = (3, 4, 7, 8, 0xB, 0xC, 0xF, 0x10)  # sAspect for widescreen (like the image's IsWidescreen)
_EV_VIDEO = (iPlayableService.evVideoSizeChanged, iPlayableService.evUpdatedInfo)
_EV_INFO = (iPlayableService.evUpdatedInfo,)
_EV_TOATE = tuple(getattr(iPlayableService, n) for n in ("evStart", "evEnd", "evUpdatedInfo", "evVideoSizeChanged") if hasattr(iPlayableService, n))


def _inaltime(info):
	return info.getInfo(iServiceInformation.sVideoHeight)


def _descriereSunet(service):
	"""Description of the audio track currently being listened to (tracks do not say more than that), or ""."""
	try:
		audio = service.audioTracks()
		if not audio or audio.getNumberOfTracks() <= 0:
			return ""
		i = audio.getCurrentTrack()
		return audio.getTrackInfo(i if i >= 0 else 0).getDescription() or ""
	except Exception:
		return ""


def _gama(info):
	s = getattr(iServiceInformation, "sGamma", None)
	return info.getInfo(s) if s is not None else -1


def _esteFlux(info):
	try:
		return info.getInfoString(iServiceInformation.sServiceref).split(":")[0] in ("4097", "5001", "5002", "8193")
	except Exception:
		return False


def _subtitrari(service):
	try:
		s = service.subtitle()
		return bool(s and s.getSubtitleList())
	except Exception:
		return False


def _sunetLa(service):
	try:
		a = service.audioTracks()
		return bool(a and a.getNumberOfTracks() > 1)
	except Exception:
		return False


def _cuvantInCodec(info, *cuvinte):
	if C is None:
		return False
	try:
		t = str(C.video_codec_name(info) if hasattr(C, "video_codec_name") else "").upper()
	except Exception:
		return False
	return any(c in t for c in cuvinte)


def _codecVideo(info):
	return info.getInfo(iServiceInformation.sVideoType)


# extra types: function (service, info) -> boolean, and events
_BOOL = {
	"IsStereo": (lambda s, i: "stereo" in _descriereSunet(s).lower(), _EV_INFO),
	"IsAudioStereo": (lambda s, i: "stereo" in _descriereSunet(s).lower(), _EV_INFO),
	"IsAudio20": (lambda s, i: "2.0" in _descriereSunet(s) or "stereo" in _descriereSunet(s).lower(), _EV_INFO),
	"IsAudio51": (lambda s, i: "5.1" in _descriereSunet(s), _EV_INFO),
	"IsAudio71": (lambda s, i: "7.1" in _descriereSunet(s), _EV_INFO),
	"IsMPEG1LayerII": (lambda s, i: "MPEG" in _descriereSunet(s).upper(), _EV_INFO),
	"IsNotWidescreen": (lambda s, i: i.getInfo(iServiceInformation.sAspect) not in _LAT, _EV_VIDEO),
	"IsStream": (lambda s, i: _esteFlux(i), _EV_INFO),
	"IsIPStream": (lambda s, i: _esteFlux(i), _EV_INFO),
	"IsDAB": (lambda s, i: False, _EV_INFO),
	"IsSoftCSA": (lambda s, i: False, _EV_INFO),
	"HasTeletext": (lambda s, i: i.getInfo(iServiceInformation.sTXTPID) > 0, _EV_INFO),
	"AudioTracksAvailable": (lambda s, i: _sunetLa(s), _EV_INFO),
	"SubtitlesAvailable": (lambda s, i: _subtitrari(s), _EV_INFO),
	"Is1080": (lambda s, i: 800 < _inaltime(i) < 1500, _EV_VIDEO),
	"Is720": (lambda s, i: 600 < _inaltime(i) <= 800, _EV_VIDEO),
	"Is576": (lambda s, i: 500 < _inaltime(i) <= 600, _EV_VIDEO),
	"Is480": (lambda s, i: 0 < _inaltime(i) <= 500, _EV_VIDEO),
	"IsSD": (lambda s, i: 0 < _inaltime(i) < 720, _EV_VIDEO),
	"IsHD": (lambda s, i: 720 <= _inaltime(i) < 1500, _EV_VIDEO),
	"Is4K": (lambda s, i: _inaltime(i) >= 1500, _EV_VIDEO),
	"IsSDAndWidescreen": (lambda s, i: 0 < _inaltime(i) < 720 and i.getInfo(iServiceInformation.sAspect) in _LAT, _EV_VIDEO),
	"IsSDAndNotWidescreen": (lambda s, i: 0 < _inaltime(i) < 720 and i.getInfo(iServiceInformation.sAspect) not in _LAT, _EV_VIDEO),
	"IsHDHDR": (lambda s, i: _gama(i) > 0 and 720 <= _inaltime(i), _EV_VIDEO),
	"IsVideoMPEG2": (lambda s, i: _codecVideo(i) == 0, _EV_VIDEO),
	"IsVideoAVC": (lambda s, i: _codecVideo(i) == 1, _EV_VIDEO),
	"IsVideoHEVC": (lambda s, i: _codecVideo(i) in (6, 7), _EV_VIDEO),
}


def _areHbbtv(s, i):
	s_ait = getattr(iServiceInformation, "sAITPID", None)
	if s_ait is not None:
		return i.getInfo(s_ait) > 0
	s_url = getattr(iServiceInformation, "sHBBTVUrl", None)
	return bool(s_url is not None and i.getInfoString(s_url))


_BOOL["HasHBBTV"] = (_areHbbtv, (iPlayableService.evUpdatedInfo, getattr(iPlayableService, "evHBBTVInfo", iPlayableService.evUpdatedInfo)))


def _textVideo(s, i):
	w, h = i.getInfo(iServiceInformation.sVideoWidth), _inaltime(i)
	return "%dx%d" % (w, h) if w > 0 and h > 0 else ""


# extra types that give text
_TEXT = {
	"VideoInfo": (_textVideo, _EV_VIDEO),
	"AudioCodecIcon": (lambda s, i: _descriereSunet(s), _EV_INFO),
}


class ServiceInfo(_ServiceInfo):
	def __init__(self, type):
		self.hdsBool = _BOOL.get(type)
		self.hdsText = _TEXT.get(type)
		if self.hdsBool or self.hdsText:
			Converter.__init__(self, type)
			self.type = -1
			self.interesting_events = (self.hdsBool or self.hdsText)[1]
		else:
			_ServiceInfo.__init__(self, type)

	@cached
	def getBoolean(self):
		if self.hdsText:
			return bool(self.getText())
		if not self.hdsBool:
			return _ServiceInfo.getBoolean(self)
		service = self.source.service
		info = service and service.info()
		if not info:
			return False
		try:
			return bool(self.hdsBool[0](service, info))
		except Exception:
			return False

	boolean = property(getBoolean)

	@cached
	def getText(self):
		if self.hdsBool:
			return ""
		if not self.hdsText:
			return _ServiceInfo.getText(self)
		service = self.source.service
		info = service and service.info()
		if not info:
			return ""
		try:
			return self.hdsText[0](service, info)
		except Exception:
			return ""

	text = property(getText)

	@cached
	def getValue(self):
		if self.hdsBool or self.hdsText:
			return -1
		return _ServiceInfo.getValue(self)

	value = property(getValue)


class PinguServiceInfo(ServiceInfo):
	"""Pingu contract, on service information from the image."""
	def __init__(self, argument):
		self._pinguEditare = argument == "Editmode"
		self._pinguSid = argument == "Sid"
		if self._pinguEditare:
			Converter.__init__(self, argument)
			self.type = -1
			self.hdsBool = self.hdsText = None
			self.interesting_events = _EV_INFO
		else:
			ServiceInfo.__init__(self, argument)

	def getServiceInfoHexString(self, info, camp):
		return self.getServiceInfoString(info, camp, lambda valoare: format(valoare, "04x"))

	@cached
	def getBoolean(self):
		if self._pinguEditare:
			return bool(getattr(self.source, "editmode", False))
		return ServiceInfo.getBoolean(self)

	boolean = property(getBoolean)

	@cached
	def getText(self):
		if self._pinguEditare:
			return ""
		if self._pinguSid:
			service = self.source.service
			info = service and service.info()
			return self.getServiceInfoHexString(info, iServiceInformation.sSID) if info else ""
		return ServiceInfo.getText(self)

	text = property(getText)


class OAWeather(Converter):
	"""Weather texts and icons from the session source; no HTTP request in the converter."""
	_FIELDS = {
		"temperature_current": ("temp", "tempunit"), "temperature_high": ("maxTemp", "tempunit"),
		"temperature_low": ("minTemp", "tempunit"), "temperature_text": ("text", None),
		"pressure_current": ("pressure", "pressunit"), "pressure_average": ("pressure", "pressunit"),
		"feelslike": ("feelsLike", "tempunit"), "feelslike_max": ("maxFeelsLike", "tempunit"),
		"feelslike_min": ("minFeelsLike", "tempunit"), "winddisplay": ("windSpeed", "windunit"),
		"windspeed": ("windSpeed", "windunit"), "winddisplay_max": ("maxWindSpeed", "windunit"),
		"windspeed_max": ("maxWindSpeed", "windunit"), "windgusts": ("windGusts", "windunit"),
		"windgusts_max": ("maxWindGusts", "windunit"), "visibility": ("visibility", "visibiliyunit"),
		"visibility_max": ("maxVisibility", "visibiliyunit"), "uvindex": ("uvIndex", None),
		"uvindex_max": ("maxUvIndex", None), "umbrellaindex": ("umbrellaIndex", None),
		"weathericon": ("yahooCode", None), "yahoocode": ("yahooCode", None),
		"meteocode": ("meteoCode", None), "weekday": ("day", None), "weekshortday": ("shortDay", None),
		"date": ("date", None), "weathersource": ("source", None), "raintext": ("raintext", None),
		"sunrise": ("sunrise", None), "sunset": ("sunset", None),
	}
	_METHODS = {
		"city": "getCity", "cityarea": "getCityArea", "citycountry": "getCityCountry",
		"citycountryarea": "CityCountryArea", "cityareacountry": "getCityAreaCountry",
		"observationPoint": "getCityAreaCountry", "observationpoint": "getCityAreaCountry", "observationtime": "getObservationTime",
		"humidity": "getHumidity", "winddir": "getWindDir", "winddirsign": "getWindDirSign",
		"winddirarrow": "getWindDirArrow", "winddirname": "getWindDirName", "winddirshort": "getWindDirShort",
	}

	def __init__(self, arg):
		Converter.__init__(self, arg)
		parts = [p.strip() for p in (arg or "").split(",")]
		self.mode = parts[0]
		period = parts[1] if len(parts) > 1 else "current"
		self.day = int(period[3:]) if period.startswith("day") and period[3:].isdigit() else 0
		self.iconpath = parts[2] if len(parts) > 2 else ""

	@cached
	def getText(self):
		source = self.source
		mode = self.mode
		if mode in self._METHODS:
			return str(getattr(source, self._METHODS[mode])() or "")
		if mode == "isnight":
			return "1" if source.getIsNight() else "0"
		if mode == "temperature_high_low":
			return source.getMaxMinTemp(self.day)
		if mode in ("humidityfull", "feelslikefull", "precipitationfull"):
			if mode == "humidityfull":
				return source.getHumidity(True)
			if mode == "feelslikefull":
				return source.getFeeltemp(True)
			return source.getPrecipitation(self.day, True)
		if mode == "precipitation":
			return source.getPrecipitation(self.day)
		if mode.endswith("_dominant"):
			method = {"winddir_dominant": "getDomWindDir", "winddirsign_dominant": "getDomWindDirSign",
				"winddirarrow_dominant": "getDomWindDirArrow", "winddirname_dominant": "getDomWindDirName",
				"winddirshort_dominant": "getDomWindDirShort"}.get(mode)
			if method:
				return str(getattr(source, method)(self.day) or "")
		key, unit = self._FIELDS.get(mode, (mode, None))
		value = source.getKeyforDay(key, self.day, "")
		if value in (None, ""):
			return ""
		return str(value) + str(source.getVal(unit) or "") if unit else str(value)

	text = property(getText)

	@cached
	def getBoolean(self):
		return self.source.getIsNight() if self.mode == "isnight" else bool(self.getText())

	boolean = property(getBoolean)

	def getIconFilename(self):
		from Components import HdsVremea
		if self.mode == "logo":
			candidate = os.path.join(self.source.pluginpath, "Images", self.source.logo + "_weather_logo.png")
			return candidate if os.path.isfile(candidate) else ""
		if self.mode == "moonphaseicon":
			filename = self.source.getCurrentVal("moonphaseicon", "")
			return filename if filename and os.path.isfile(filename) else ""
		if self.mode not in ("weathericon", "yahoocode", "meteocode"):
			return ""
		code = self.source.getYahooCode(self.day)
		if self.mode == "meteocode":
			code = self.source.getMeteoCode(self.day)
		folder = self.iconpath or self.source.iconpath
		if folder and code and str(code).isalnum():
			for suffix in (".png",):
				candidate = os.path.join(folder, str(code) + suffix)
				if os.path.isfile(candidate):
					return candidate
		wmo = self.source.getKeyforDay("ProviderCode", self.day, None)
		if wmo is None:
			return ""
		try:
			_state, icon = HdsVremea._stare(int(wmo), not (self.day == 0 and self.source.getIsNight()))
		except (ValueError, TypeError):
			return ""
		candidate = os.path.join(HdsVremea.POZE, icon + ".png")
		return candidate if os.path.isfile(candidate) else ""

	iconfilename = property(getIconFilename)


class XWeather(OAWeather):
	"""Theme declarative weather contract, on HDS service data."""
	pass


class MSNWeather(OAWeather):
	"""Historical weather arguments, with current index -1 and the same real image data."""
	def _ownIconFilename(self):
		mode = self.mode
		try:
			if mode in ("code", "path"):
				self.mode = "weathericon"
			return OAWeather.getIconFilename(self)
		finally:
			self.mode = mode

	def getIconFilename(self):
		key = -1 if self.day == 0 else self.day
		if self.mode == "path":
			return self.source.getWeatherIconFilename(key)
		if self.mode in ("code", "weathericon"):
			filename = self.source.getKeyforDay("iconFilename", self.day)
			if filename and os.path.isfile(filename):
				return filename
		return self._ownIconFilename()

	iconfilename = property(getIconFilename)

	@cached
	def getText(self):
		if self.mode == "winddisplay":
			return self.source.getWinddisplay()
		if self.mode == "code":
			return str(self.source.getCode(-1 if self.day == 0 else self.day))
		return OAWeather.getText(self)

	text = property(getText)


# ------------------------------------------------------------------ guide: current and next programs

_nitroMeteo = None


class NitroMSNWeather(Converter):
	"""A single own weather source, active only while a consumer is visible."""
	def __init__(self, type):
		global _nitroMeteo
		Converter.__init__(self, type)
		self._modTema = type
		if _nitroMeteo is None:
			# HOT0312A: image source, not the old name (a theme can overwrite it or delete it along with it)
			from Components.Sources.HdsMSNWeather import MSNWeather as Sursa
			_nitroMeteo = Sursa()
		self._vreme = _nitroMeteo
		self.sources.append(self._vreme)
		self._vreme.connectDownstream(self)

	@cached
	def getText(self):
		s = self._vreme
		if s is None:
			return ""
		if self._modTema == "Hightemp1":
			return str(s.getMaxTemp(1) or "")
		if self._modTema == "Lowtemp1":
			return str(s.getMinTemp(1) or "")
		if self._modTema == "Humidity":
			return str(s.getHumidity(True) or "")
		if self._modTema == "Skytext":
			return str(s.getTemperature_Text(-1) or "")
		if self._modTema == "city":
			return str(s.getCity() or "")
		if self._modTema == "Picon":
			code = s.getCode(-1)
			return "" if code in (None, "") else str(code)
		return ""

	text = property(getText)

	def getIconFilename(self):
		return self._vreme.getWeatherIconFilename(-1) if self._vreme is not None and self._modTema == "Picon" else ""

	iconfilename = property(getIconFilename)

	def destroy(self):
		global _nitroMeteo
		s = self._vreme
		self._vreme = None
		if s is not None:
			if s in self.sources:
				self.sources.remove(s)
			if self in s.downstream_elements:
				s.downstream_elements.remove(self)
			if s.master is self:
				s.master = s.downstream_elements[0] if s.downstream_elements else None
			if s.downstream_elements:
				s.checkSuspend()
			else:
				s.destroy()
				if _nitroMeteo is s:
					_nitroMeteo = None
		Converter.destroy(self)

def referintaCanal(source):
	"""Source channel reference (text), or None: the currently played one (session.Event_Now, CurrentService) or the one selected in a list."""
	try:
		nav = getattr(source, "navcore", None)
		if nav is not None:
			r = nav.getCurrentlyPlayingServiceReference()
			return r.toString() if r else None
		ref = getattr(source, "service", None)
		if ref is None:
			return None
		if hasattr(ref, "toString"):
			return ref.toString()
		info = ref.info()
		return info and info.getInfoString(iServiceInformation.sServiceref)
	except Exception:
		return None


def emisiuni(source, cate=3):
	"""[(start, duration, title, short, long)] from the guide, from now on; [] when the guide has no data."""
	ref = referintaCanal(source)
	if not ref:
		return []
	try:
		from enigma import eEPGCache
		return (eEPGCache.getInstance().lookupEvent(["BDTSE", (ref, 0, -1, 24 * 60)]) or [])[:cate]
	except Exception:
		return []


def _ora(t):
	from Tools.HdsFormatOra import textOra
	return textOra("%H:%M", time.localtime(t))


def _interval(inceput, durata):
	return "%s - %s" % (_ora(inceput), _ora(inceput + durata))


_NUME_DUPA = {"NextName": (1, 2), "NameNext": (1, 2), "NextNameOnly": (1, 2), "NextDescription": (1, 3), "ThirdName": (2, 2), "ThirdNameOnly": (2, 2),
	"ThirdDescription": (2, 3), "NowName": (0, 2), "NameNow": (0, 2)}


class EventName(_EventName):
	def __init__(self, type):
		_EventName.__init__(self, type)
		self.hdsPdc = type == "Pdc"
		self.hdsDupa = _NUME_DUPA.get(type)
		self.hdsGen = type in ("Genre", "GenreList")
		self.hdsVarsta = type in ("Rating", "SmallRating", "RatingTextAndColor")
		self.hdsScurt = type == "ShortDescription"
		self.hdsCampuri = None
		parti = [p for p in (type or "").split(",")]
		if len(parti) > 1 and all(p.strip().isupper() for p in parti[1:]):
			self.hdsCampuri = (parti[0], [p.strip() for p in parti[1:]])

	def _gen(self, ev):
		try:
			g = ev.getGenreData()
			if g is None:
				return ""
			from Components.Converter import HdsCommon
			f = getattr(HdsCommon, "genre_text", None)
			return f(g) if f else ""
		except Exception:
			return ""

	def _varsta(self, ev):
		try:
			d = ev.getParentalData()
			v = d.getRating() if d is not None else 0
			return "%d+" % (v + 3) if 0 < v <= 15 else ""
		except Exception:
			return ""

	def _camp(self, nume, ev):
		if ev is None:
			return ""
		if nume == "NAME":
			return ev.getEventName() or ""
		if nume == "TIMERANGE":
			return _interval(ev.getBeginTime(), ev.getDuration())
		if nume == "DURATION":
			return "%d min" % (ev.getDuration() // 60)
		if nume == "GENRE":
			return self._gen(ev)
		if nume == "RATING":
			return self._varsta(ev)
		return ""

	def _textForEvent(self, ev):
		if self.hdsDupa:
			l = emisiuni(self.source)
			i, camp = self.hdsDupa
			text = (l[i][camp] or "") if len(l) > i else ""
			return self._tr("scurta", text) if camp == 3 else text
		if self.hdsCampuri:
			sep, campuri = self.hdsCampuri
			return sep.join(x for x in (self._camp(c, ev) for c in campuri) if x)
		if ev is None:
			return ""
		if self.hdsGen:
			return self._gen(ev)
		if self.hdsVarsta:
			return self._varsta(ev)
		if self.hdsScurt:
			return self._tr("scurta", ev.getShortDescription() or "")
		return _EventName._textForEvent(self, ev)

	# EventName before ConditionalShowHide: true when the show has the requested text; for PDC, when it has a PDC code.
	@cached
	def getBoolean(self):
		if self.hdsPdc:
			ev = self.source.event
			f = getattr(ev, "getPdcPil", None) if ev is not None else None
			try:
				return bool(f and f())
			except Exception:
				return False
		return bool(self.getText())

	boolean = property(getBoolean)


class EventRating(EventName):
	"""Parental rating of the selected event."""


class EventName2(EventName):
	"""Name/description of the next show and the evening schedule from the actual guide."""
	def __init__(self, type):
		EventName.__init__(self, type)
		self._modTema = type

	@cached
	def getText(self):
		if self._modTema == "PrimeTimeWithDuration":
			from Components.HdsGhidTema import textSeara
			return textSeara(self.source, True)
		if self._modTema not in ("NextName", "NextDescription"):
			return EventName.getText(self)
		from Components.HdsGhidTema import referinta
		from enigma import eEPGCache
		ref = referinta(self.source)
		if not ref:
			return ""
		try:
			event = getattr(self.source, "event", None)
			dupa = event.getBeginTime() + event.getDuration() if event else time.time()
			date = eEPGCache.getInstance().lookupEvent(["BDTSE", (ref, 0, -1, 24 * 60)]) or ()
			for inceput, durata, titlu, scurt, lung in date[:512]:
				if inceput >= dupa and durata > 0:
					if self._modTema == "NextName":
						return self._tr("titlu", titlu or "")
					scurt, lung = scurt or "", lung or ""
					text = "\n".join(t for t in (scurt, lung) if t) if scurt != lung else scurt
					return self._tr("descriere", text)
		except (AttributeError, TypeError, ValueError, RuntimeError):
			pass
		return ""

	text = property(getText)


class ServiceInfoEX(ServiceInfo):
	"""Resolution and PIDs use the same native data as the image."""
	def __init__(self, type):
		ServiceInfo.__init__(self, {"yres": "VideoHeight", "xres": "VideoWidth"}.get(type, type))


class MaggyEventName(Converter):
	"""5.1/2.0 indicators only when the track description or EIT confirms them."""
	def __init__(self, type):
		Converter.__init__(self, type)
		self._modTema = type

	@staticmethod
	def _canale(text):
		text = str(text or "").lower()
		if re.search(r"(?<![\d.])5[.]1(?![\d.])", text):
			return "5.1"
		if re.search(r"(?<![\d.])2[.]0(?![\d.])", text) or "stereo" in text:
			return "2.0"
		return ""

	@cached
	def getBoolean(self):
		cerut = {"DolbyA": "5.1", "DolbyB": "2.0"}.get(self._modTema)
		if cerut is None:
			return False
		sursa = self.source
		try:
			if getattr(sursa, "now_or_next", None) == 0:
				service = sursa.navcore.getCurrentService()
				canale = self._canale(_descriereSunet(service))
				if canale:
					return canale == cerut
			event = getattr(sursa, "event", None)
			componente = event.getComponentData() if event is not None else ()
			for _tag, tip, flux, _limba, text in (componente or ())[:256]:
				if flux not in (2, 4, 6, 7):
					continue
				canale = self._canale(text)
				if not canale and flux == 4 and (tip & 7) in (2, 3):
					canale = "2.0"
				if canale == cerut:
					return True
		except (AttributeError, TypeError, ValueError, RuntimeError):
			pass
		return False

	boolean = property(getBoolean)


class xtraInfo(Poll, Converter):
	"""Local event sheet, read asynchronously; note has text and a value of 0..100."""
	CAMPURI = {n.lower(): n for n in ("Title", "Year", "Rated", "Released", "Runtime", "Genre", "Director",
		"Writer", "Actors", "Plot", "Language", "Country", "Awards", "Metascore", "imdbRating", "imdbVotes",
		"imdbID", "Type", "Production", "totalSeasons")}

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = str(arg or "").strip().lower()
		self._hds_media_cerut = None
		self.poll_interval = 3000
		self.poll_enabled = True

	def _date(self):
		from Components import HdsMediaTema as M
		nume = M.titlu(self.source)
		date = M.solicita(nume, self) or {}
		return nume, {str(k).lower(): v for k, v in date.get("info", {}).items()}

	@staticmethod
	def _nota(info):
		try:
			valoare = info.get("imdbrating")
			if isinstance(valoare, bool):
				return None
			n = float(str(valoare).replace(",", "."))
			return n if 0 <= n <= 10 else None
		except (ValueError, TypeError):
			return None

	def hdsMediaActualizata(self):
		if getattr(self, "source", None) is not None:
			self.changed((self.CHANGED_ALL,))

	def destroy(self):
		self._hds_media_cerut = None
		Poll.destroy(self)

	@cached
	def getText(self):
		nume, info = self._date()
		if self.fel in ("imdbratingsimple", "imdbratingvalue", "imdbrating"):
			n = self._nota(info)
			return "%g" % n if n is not None else ""
		if self.fel == "title":
			return str(info.get("title") or nume)
		cheie = "runtime" if self.fel == "duration" else self.fel
		if cheie in self.CAMPURI:
			valoare = info.get(cheie)
			if valoare is None or valoare == "N/A":
				return ""
			return ", ".join(str(v) for v in valoare) if isinstance(valoare, list) else str(valoare)
		if self.fel in ("info", "yeargenrecountry", "genrecountry"):
			campuri = ("genre", "country") if self.fel == "genrecountry" else ("year", "genre", "country", "runtime")
			return " | ".join(str(info[k]) for k in campuri if info.get(k) not in (None, "", "N/A"))
		return ""

	text = property(getText)

	@cached
	def getValue(self):
		if self.fel not in ("imdbratingvalue", "imdbrating", "imdbratingsimple"):
			return 0
		_nume, info = self._date()
		n = self._nota(info)
		return int(round(n * 10)) if n is not None else 0

	value = property(getValue)
	range = 100

	@cached
	def getBoolean(self):
		return bool(self.getText())

	boolean = property(getBoolean)


# OE-Alliance style EventInfo is a single converter for both text and time: time types provide time (ClockToText,
# RemainingToText) or value/range (Progress bar). These types work with EventTime below, which supports the same formats.
_EVENTINFO_ORE = {"StartTime": "StartTime", "EndTime": "EndTime", "Duration": "Duration", "Remaining": "Remaining",
	"RemainingVFD": "Remaining", "VFDRemaining": "Remaining", "Elapsed": "Elapsed", "ElapsedVFD": "Elapsed", "VFDElapsed": "Elapsed",
	"Progress": "Progress", "NextStartTime": "NextStartTime", "NextEndTime": "NextEndTime", "NextTimes": "NextTimes",
	"ThirdStartTime": "ThirdStartTime", "ThirdEndTime": "ThirdEndTime", "ThirdTimes": "ThirdTimes"}


class EventInfo(EventName):
	"""Name required by some skins for the same data; Times provides the show interval (text and time), time types
	(Remaining, Progress, StartTime...) provide time or value/range via EventTime."""

	def __new__(cls, type=""):
		a = (type or "").split(",")[0].strip()
		if a in _EVENTINFO_ORE:
			return EventTime(_EVENTINFO_ORE[a])
		return EventName.__new__(cls)

	# Times: text remains the interval (as before), and time provides (start, end) for ClockToText linked after it.
	@cached
	def getTime(self):
		ev = self.source.event
		if ev is None:
			return None
		b = ev.getBeginTime()
		return (b, b + ev.getDuration())

	time = property(getTime)

	def __init__(self, type):
		a = (type or "").split(",")[0].strip()
		EventName.__init__(self, {"Times": ",TIMERANGE", "Name": "Name", "ServiceName": "Name"}.get(a, a))


class GeminiEvent(EventInfo):
	"""Use the guide's own event translations for both selections and live radio."""

	_ALIASES = {"EventName": "Name", "ShortDescription": "Description", "EventDescription": "Description",
		"EventExtendedDescription": "ExtendedDescription", "EventFullDescription": "FullDescription"}
	_MISSING = object()

	def __init__(self, arg):
		mode = (arg or "").split(",")[0].strip()
		EventInfo.__init__(self, self._ALIASES.get(mode, mode))
		self.converter_arguments = arg

	@cached
	def getText(self):
		# An empty selection must stay empty, even when a live service is playing.
		event = getattr(self.source, "event", self._MISSING)
		if event is self._MISSING:
			try:
				service = getattr(self.source, "service", None)
				info = service.info() if service else None
				event = info.getEvent(0) if info else None
			except (AttributeError, RuntimeError, TypeError):
				return ""
		return self._textForEvent(event)

	text = property(getText)


_ALTE_ORE = {"NextStartTime": (1, "s"), "NextEndTime": (1, "e"), "ThirdStartTime": (2, "s"), "ThirdEndTime": (2, "e"), "Times": (0, "t"), "NextTimes": (1, "t")}


class EventTime(_EventTime):
	def __init__(self, type):
		self.hdsOre = _ALTE_ORE.get(type)
		self.hdsTrecut = type == "Elapsed"
		if self.hdsOre or self.hdsTrecut:
			Converter.__init__(self, type)
			Poll.__init__(self)
			self.type = self.STARTTIME
			self.poll_interval = 60 * 1000
			self.poll_enabled = True
		else:
			_EventTime.__init__(self, type)

	@cached
	def getTime(self):
		if self.hdsTrecut:
			ev = self.source.event
			return max(0, int(time.time()) - ev.getBeginTime()) if ev is not None else None
		if self.hdsOre:
			i, fel = self.hdsOre
			if i == 0:
				ev = self.source.event
				if ev is None:
					return None
				b, d = ev.getBeginTime(), ev.getDuration()
			else:
				l = emisiuni(self.source)
				if len(l) <= i or not l[i][0]:
					return None
				b, d = l[i][0], l[i][1]
			return b if fel == "s" else b + d if fel == "e" else (b, b + d)
		return _EventTime.getTime(self)

	time = property(getTime)


class ClockToText(_ClockToText):
	"""Both the interval (two hours, from EventTime Times) and the Full, ShortDate, AsLengthHours formats."""

	def __init__(self, type):
		baza = (type or "").split(";")[0].split(",")[0].strip()
		self.hdsFel = baza if baza in ("Full", "ShortDate", "LongFullDate", "AsLengthHours") else None
		_ClockToText.__init__(self, baza if baza.find("Format") == -1 else type)

	@cached
	def getText(self):
		t = getattr(self.source, "time", None)
		if t is None:
			# Linked directly to an event: its start time.
			ev = getattr(self.source, "event", None)
			t = ev.getBeginTime() if ev is not None else None
		if t is None:
			return ""
		if not hasattr(self.source, "time"):
			return _ora(t)
		if isinstance(t, tuple):
			return "%s - %s" % (_ora(t[0]), _ora(t[1]))
		if self.hdsFel == "AsLengthHours":
			return "%d:%02d" % (t // 3600, t // 60 % 60)
		if self.hdsFel == "Full":
			return _dataText("%a %d %b %H:%M", time.localtime(t))
		if self.hdsFel == "ShortDate":
			return time.strftime("%d.%m", time.localtime(t))
		if self.hdsFel == "LongFullDate":
			return _dataText("%A %d %B %Y", time.localtime(t))
		return _ClockToText.getText(self)

	text = property(getText)


class EGDescr(Converter):
	"""SearchPlayer requests the current event through session.CurrentService."""

	@cached
	def getText(self):
		service = getattr(self.source, "service", None)
		try:
			info = service.info() if service else None
			event = info.getEvent(0) if info else None
			if event is not None:
				return event.getExtendedDescription() or event.getShortDescription() or ""
		except (AttributeError, RuntimeError, TypeError):
			pass
		return ""

	text = property(getText)


class EMCEventName(EventName):
	"""Use the recording's event, including the regular guide translation.
	A recording list may temporarily have no event during selection changes."""

	@cached
	def getText(self):
		return EventName.getText(self) if getattr(self.source, "event", None) is not None else ""

	text = property(getText)


class EMCClockToText(ClockToText):
	"""Keep elapsed time independent of the time zone and the wall clock format."""

	@cached
	def getText(self):
		if getattr(self.source, "converter_arguments", None) == "Duration" and self.fmt_string:
			seconds = self.source.time
			if seconds is None or seconds < 0:
				return ""
			return time.strftime(self.fmt_string, time.gmtime(seconds))
		return ClockToText.getText(self)

	text = property(getText)


# ------------------------------------------------------------------ channel

def numarCanal(source):
	try:
		from Components.Converter.HdsInfo import numar_canal
		sref = referintaCanal(source)
		n = numar_canal(source, sref) if sref else 0
		return str(n) if n > 0 else ""
	except Exception:
		return ""


def transponder(source):
	"""Source transponder data (sTransponderData dictionary), or {}."""
	try:
		from enigma import eServiceCenter, eServiceReference
		serviciu = getattr(source, "service", None)
		if serviciu is None:
			return {}
		if isinstance(serviciu, eServiceReference):
			if serviciu.flags & (eServiceReference.isDirectory | eServiceReference.isMarker):
				return {}
			info = eServiceCenter.getInstance().info(serviciu)
			tp = info and info.getInfoObject(serviciu, iServiceInformation.sTransponderData)
		else:
			info = serviciu.info()
			tp = info and info.getInfoObject(iServiceInformation.sTransponderData)
			if not tp:
				try:
					from Hds.DabT2.server8001 import frontend_serviciu
					fe = frontend_serviciu(serviciu)
				except Exception:
					fe = serviciu.frontendInfo()
				tp = fe and fe.getAll(True)
		return tp if isinstance(tp, dict) else {}
	except Exception:
		return {}


def _pozitie(tp):
	if C is None or not tp:
		return ""
	try:
		fel = C.tp_kind(tp)
		if fel == "s":
			return C.orbital(C.ival(tp, "orbital_position"))
		if fel == "c":
			return C.tr("rec_cable")
		if fel == "t":
			return C.tr("rec_terr")
		if fel == "a":
			return u"ATSC"
	except Exception:
		pass
	return ""


def _randTransponder(tp):
	if C is None or not tp:
		return ""
	try:
		return C.tp_line(tp, C.tp_kind(tp), short=True)
	except Exception:
		return ""


class ServiceName(_ServiceName):
	"""NameOnly, All, Channel, StreamUrl and field lists ("x,NUMBER,NAME,ORBPOS,PROVIDER", with the separator at the beginning)."""

	def __init__(self, type):
		self.hdsCampuri = None
		parti = (type or "").split(",")
		if len(parti) > 1 and all(p.strip().isupper() for p in parti[1:]):
			self.hdsCampuri = (parti[0], [p.strip() for p in parti[1:]])
			type = "Name"
		self.hdsFlux = type == "StreamUrl"
		_ServiceName.__init__(self, type)

	def _camp(self, nume):
		tp = None
		if nume == "NAME":
			return _ServiceName.getText(self)
		if nume == "NUMBER":
			return numarCanal(self.source)
		if nume == "ORBPOS":
			tp = transponder(self.source)
			return _pozitie(tp)
		if nume == "TUNERSYSTEM":
			tp = transponder(self.source)
			return (C.sat_system(tp) if C is not None and tp and C.tp_kind(tp) == "s" else "") or ""
		if nume == "PROVIDER":
			self.type = self.PROVIDER
			try:
				return _ServiceName.getText(self)
			finally:
				self.type = self.NAME
		return ""

	@cached
	def getText(self):
		if self.hdsCampuri:
			sep, campuri = self.hdsCampuri
			return sep.join(x for x in (self._camp(c) for c in campuri) if x and x != "N/A")
		if self.hdsFlux:
			r = referintaCanal(self.source) or ""
			return r.split(":", 10)[10] if r.count(":") >= 10 and r.split(":")[0] in ("4097", "5001", "5002", "8193") else ""
		return _ServiceName.getText(self)

	text = property(getText)


class ServiceName2(_ServiceName):
	"""Channel name and transponder data as text: Name, Provider, Reference, Number, OrbitalPos, TransponderInfo or a template with %N
	name, %n number, %P provider, %R reference, %S position, %F frequency, %p polarization, %Y symbol rate, %f FEC, %M modulation, %s system."""

	def __init__(self, type):
		self.hdsArgument = (type or "").strip()
		_ServiceName.__init__(self, self.hdsArgument if self.hdsArgument in ("Provider", "Reference") else "Name")

	def _literal(self, l, tp):
		if l == "N":
			return _ServiceName.getText(self)
		if l == "n":
			return numarCanal(self.source)
		if l == "R":
			return referintaCanal(self.source) or ""
		if l == "S":
			return _pozitie(tp)
		if C is None or not tp:
			return ""
		fel = C.tp_kind(tp)
		try:
			if l == "F":
				return C.freq_short(tp, fel)
			if l == "Y":
				return C.symbol_rate(tp) or ""
			if l == "f":
				return C.fec_text(tp, fel) or ""
			if l == "s":
				return C.sat_system(tp) if fel == "s" else ""
			if l == "M":
				return C.SAT_MOD.get(C.ival(tp, "modulation"), u"") if fel == "s" else C.CAB_MOD.get(C.ival(tp, "modulation"), u"") if fel == "c" else ""
			if l == "p":
				return {0: "H", 1: "V", 2: "L", 3: "R"}.get(C.ival(tp, "polarization"), "") if fel == "s" else ""
		except Exception:
			pass
		return ""

	@cached
	def getText(self):
		a = self.hdsArgument
		if a in ("Provider", "Reference"):
			return _ServiceName.getText(self)
		if a == "Number":
			return numarCanal(self.source)
		tp = transponder(self.source) if a not in ("", "Name") else None
		if a in ("OrbitalPos", "Satellite"):
			return _pozitie(tp)
		if a in ("TpansponderInfo", "TransponderInfo"):
			return _randTransponder(tp)
		if "%" not in a:
			return _ServiceName.getText(self)
		rez = []
		i = 0
		while i < len(a):
			if a[i] == "%" and i + 1 < len(a):
				rez.append(self._literal(a[i + 1], tp))
				i += 2
			else:
				rez.append(a[i])
				i += 1
		return " ".join("".join(rez).split())

	text = property(getText)

	def changed(self, what):
		Converter.changed(self, what)


class RaedQuickServName2(ServiceName2):
	"""Channel names and formats from the image's metadata and channel list."""
	_CAMPURI = {"s": "system", "f": "fec_inner", "i": "inversion", "M": "modulation", "r": "rolloff",
		"o": "pilot", "c": "constellation", "l": "code_rate_lp", "h": "code_rate_hp", "m": "transmission_mode",
		"g": "guard_interval", "b": "bandwidth", "e": "hierarchy_information"}

	def _furnizor(self):
		try:
			service = self.source.service
			if service is None:
				return ""
			if hasattr(service, "info"):
				info = service.info()
				value = info.getInfoString(iServiceInformation.sProvider) if info else ""
			else:
				info = self.source.info
				value = info.getInfoString(service, iServiceInformation.sProvider) if info else ""
			from Components.HdsFurnizori import aratat_in_informatii
			return aratat_in_informatii(value) if value and value != "N/A" else ""
		except (AttributeError, TypeError, RuntimeError):
			return ""

	def _buchet(self):
		value = getattr(self.source, "bouquetName", None)
		if isinstance(value, str):
			return value
		try:
			import sys
			from enigma import eServiceCenter
			lista = getattr(self.source, "servicelist", None)
			if lista is None:
				modul = sys.modules.get("Screens.InfoBar")
				bara = getattr(getattr(modul, "InfoBar", None), "instance", None)
				lista = getattr(bara, "servicelist", None)
			root = lista.getRoot() if lista is not None else None
			info = eServiceCenter.getInstance().info(root) if root is not None else None
			return info.getName(root) if info is not None else ""
		except (AttributeError, TypeError, RuntimeError):
			return ""

	def _satelit(self, tp):
		if C is None or C.tp_kind(tp) != "s":
			return ""
		return C.sat_name(tp.get("orbital_position")) or _pozitie(tp)

	def _tipReferinta(self):
		ref = referintaCanal(self.source) or ""
		parts = ref.split(":")
		if len(parts) < 10:
			return ref
		prefix = {("1", "134"): "Alter ", ("1", "64"): "Marker "}.get(tuple(parts[:2]), "")
		if parts[0] == "4097":
			prefix = "GStreamer "
		elif parts[:2] == ["1", "7"]:
			for marker, label in (("FROM BOUQUET", "Bouquet "), ("(provider == ", "Provider "),
				("(satellitePosition == ", "Satellit "), ("(channelID == ", "Current tr ")):
				if marker in ref:
					prefix = label
					break
		payload = " ".join(parts[10:]) if "%3a//" in ref.lower() else ":".join(parts[:10])
		return prefix + payload

	def _camp(self, token, tp, human):
		if token == "%":
			return "%"
		if token == "P":
			return self._furnizor()
		if token == "B":
			return self._buchet()
		if token == "S":
			return self._satelit(tp)
		if token == "O":
			return _pozitie(tp).replace("°", "")
		if token == "F":
			mhz = C.to_mhz(tp.get("frequency")) if C is not None and tp else None
			return C.fmt_mhz(mhz) if mhz is not None else ""
		if token == "A":
			return self._tipReferinta()
		if token == "T":
			return _randTransponder(tp)
		if token == "t":
			value = human.get("tuner_type")
			return str(value) if value is not None else ""
		if token in ("N", "n", "R", "F", "Y", "p"):
			return self._literal(token, tp)
		field = self._CAMPURI.get(token)
		if field:
			if token == "f" and C is not None and C.tp_kind(tp) == "t":
				field = "code_rate_lp"
			value = human.get(field)
			return str(value) if value is not None else ""
		return "%" + token

	@cached
	def getText(self):
		mode = self.hdsArgument
		if mode in ("", "Name", "Number", "Provider", "Reference", "OrbitalPos", "TpansponderInfo", "TransponderInfo"):
			return ServiceName2.getText(self)
		tp = transponder(self.source)
		if mode == "Bouquet":
			return self._buchet()
		if mode == "Satellite":
			return self._satelit(tp)
		if mode == "AllReference":
			ref = referintaCanal(self.source)
			return ",,,".join((ref, self._furnizor(), self._camp("O", tp, {}))) if ref else ""
		try:
			from Tools.Transponder import ConvertToHumanReadable
			human = ConvertToHumanReadable(tp) if tp else {}
		except (ImportError, AttributeError, TypeError, ValueError):
			human = {}
		return re.sub(r"%([A-Za-z%])", lambda match: self._camp(match.group(1), tp, human), mode)

	text = property(getText)


class ExtendedServiceInfo(_ServiceName):
	def __init__(self, type):
		self.hdsNumar = (type or "").strip() == "ServiceNumber"
		_ServiceName.__init__(self, "Name")

	@cached
	def getText(self):
		return numarCanal(self.source) if self.hdsNumar else _ServiceName.getText(self)

	text = property(getText)


class MetrixHDRefString(Converter):
	"""CurrentRef of the selected or played channel, also used for the channel logo."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		self.fel = str(arg or "").strip()

	@cached
	def getText(self):
		return (referintaCanal(self.source) or "") if self.fel in ("CurrentRef", "Reference", "") else ""

	text = property(getText)


class AXBlueRefString(MetrixHDRefString):
	"""Reference of the channel selected in the list or the one being played, for the logo."""
	def __init__(self, arg):
		MetrixHDRefString.__init__(self, "CurrentRef" if arg == "ServicelistRef" else arg)


class PaxRefString(AXBlueRefString):
	"""Native reference of the selected or played channel, for the logo and guide."""


class AXBlueServiceName(_ServiceName):
	def __init__(self, arg):
		self.cuBuchet = arg == "Bouquet"
		_ServiceName.__init__(self, arg)

	@cached
	def getText(self):
		if not self.cuBuchet:
			return _ServiceName.getText(self)
		try:
			from Components.Converter.HdsInfo import _radacini, nume_curat
			from enigma import eServiceReference, eServiceCenter
			radacini = _radacini(eServiceReference)
			if radacini:
				ref = radacini[0]
				info = eServiceCenter.getInstance().info(ref)
				return nume_curat(info.getName(ref) or "") if info else ""
		except (AttributeError, TypeError, RuntimeError):
			pass
		return ""

	text = property(getText)


class AXBlueServiceNameEventNobile(Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		self.fel = arg

	@cached
	def getText(self):
		ev = getattr(self.source, "event", None)
		if self.fel == "NextEvent":
			from Components.HdsGhidTema import referinta
			ref = referinta(self.source)
			if ref:
				from enigma import eEPGCache, eServiceReference
				inceput = ev.getBeginTime() if ev else -1
				ev = eEPGCache.getInstance().lookupEventTime(eServiceReference(ref), inceput, 1)
			return ev.getEventName() or "" if ev else ""
		if ev is None:
			return ""
		if self.fel == "ExtendedDescription":
			return ev.getExtendedDescription() or ev.getShortDescription() or ""
		if self.fel == "StartTime":
			return _ora(ev.getBeginTime())
		return ""

	text = property(getText)


class AXBlueServiceInfo(ServiceInfo):
	"""Channel information, including HasHBBTV from PMT/AIT."""


class AXBluePrimeTime(Poll, Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.cuDurata = "noDuration" not in str(arg).split(",")
		self.poll_interval = 60000
		self.poll_enabled = True

	@cached
	def getText(self):
		from Components.HdsGhidTema import textSeara
		return textSeara(self.source, self.cuDurata)

	text = property(getText)


class MovieReference(Converter, object):
	"""Reference of the channel from which the selected movie was recorded (for the logo in the movie list)."""

	def __init__(self, arg):
		Converter.__init__(self, arg)

	@cached
	def getText(self):
		try:
			serviciu = self.source.service
			info = self.source.info
			if serviciu is None or info is None:
				return ""
			return info.getInfoString(serviciu, iServiceInformation.sServiceref) or ""
		except Exception:
			return ""

	text = property(getText)


class TransponderInfo(Converter, object):
	"""Transponder row ("19.2°E 11494 H SR 22000 DVB-S2 8PSK") of the played or selected channel; empty for a folder or bouquet."""

	def __init__(self, arg):
		Converter.__init__(self, arg)

	@cached
	def getText(self):
		return _randTransponder(transponder(self.source))

	text = property(getText)

	@cached
	def getBoolean(self):
		return bool(self.getText())

	boolean = property(getBoolean)

	def changed(self, what):
		if what[0] != self.CHANGED_SPECIFIC or what[1] in _EV_TOATE:
			Converter.changed(self, what)


class ServiceOrbitalPosition(Converter, object):
	"""Channel source: satellite position, or type for cable/terrestrial, in the receiver's language; empty for a stream."""

	def __init__(self, arg):
		Converter.__init__(self, arg)

	@cached
	def getText(self):
		return _pozitie(transponder(self.source))

	text = property(getText)

	def changed(self, what):
		if what[0] != self.CHANGED_SPECIFIC or what[1] in _EV_TOATE:
			Converter.changed(self, what)


class RotorPosition(Poll, Converter, object):
	"""Last position reached by the antenna motor; empty if no motor."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 1000
		self.poll_enabled = True

	@cached
	def getText(self):
		if C is None:
			return ""
		try:
			pos, _misca = C.rotor_position()
			return "" if pos is None or pos < 0 or pos > 3600 else C.orbital(pos)
		except Exception:
			return ""

	text = property(getText)

	@cached
	def getBoolean(self):
		return bool(self.getText())

	boolean = property(getBoolean)


def _clientiFlux():
	"""[(address, reference, display_name, encoder)]: network clients of the stream server on 8001 and phones with transcoding
	on 8002 (enigma.eStreamServer, added by HdsEnigmaCompat), then those viewing a channel in a browser (image network
	streaming, Components/HdsTransmisie.py, shown with the browser name)."""
	import sys
	rez = []
	server = getattr(sys.modules.get("enigma"), "eStreamServer", None)
	try:
		for c in (server.getInstance().getConnectedClients() if server is not None else None) or []:
			rez.append((str(c[0]), str(c[1]), str(c[0]), bool(c[2]) if len(c) > 2 else False))
	except Exception:
		pass
	modul = sys.modules.get("Components.HdsTransmisie")
	manageri = getattr(modul, "_MANAGER", None) if modul is not None else None
	try:
		for s in (manageri[0].vii() if manageri else []):
			adresa = str(getattr(s, "adresa", "") or "")
			rez.append((adresa, str(getattr(s, "ref", "") or ""), getattr(s, "browser", "") or adresa, False))
	except Exception:
		pass
	return rez


def _clienti():
	"""Display name, without duplicates (what the converter provided before OE-Alliance types)."""
	rez = []
	for _adresa, _ref, nume, _codor in _clientiFlux():
		if nume and nume not in rez:
			rez.append(nume)
	return rez


def _numeCanal(ref):
	try:
		from ServiceReference import ServiceReference
		return ServiceReference(ref).getServiceName() or _("necunoscut")
	except Exception:
		return _("necunoscut")


_NUME_ADRESE = {}   # address -> DNS name (or address if none), looked up once on a separate thread.
_CAUTATE = set()


def _numeAdresei(adresa):
	"""Name of an address for INFO_RESOLVE, without waiting for the enigma2 thread: shows the address until the name arrives."""
	nume = _NUME_ADRESE.get(adresa)
	if nume is not None:
		return nume
	if adresa and adresa not in _CAUTATE:
		_CAUTATE.add(adresa)
		import threading

		def cauta():
			try:
				from socket import gethostbyaddr
				_NUME_ADRESE[adresa] = gethostbyaddr(adresa)[0] or adresa
			except Exception:
				_NUME_ADRESE[adresa] = adresa
		fir = threading.Thread(target=cauta, name="ClientsStreaming")
		fir.daemon = True
		fir.start()
	return adresa


class ClientsStreaming(Poll, Converter, object):
	"""Current channel viewers: stream server clients on 8001 (VLC, Kodi, phone, other receiver) and browser viewers.
	OE-Alliance converter types with the same name (REF, IP, NAME, ENCODER, NUMBER, SHORT_ALL, ALL, INFO, INFO_RESOLVE,
	INFO_RESOLVE_SHORT, EXTRA_INFO, DATA) ensure skins look consistent; without a type (or with another): client
	names, comma-separated, as before. Encoder is "Yes" only for phones with transcoding on 8002 (Vu+ with
	encoder). Address names (INFO_RESOLVE) are looked up on a separate thread: a non-responsive DNS will not freeze
	the screen."""

	TIPURI = ("REF", "IP", "NAME", "ENCODER", "NUMBER", "SHORT_ALL", "ALL", "INFO", "INFO_RESOLVE", "INFO_RESOLVE_SHORT",
		"EXTRA_INFO", "DATA")

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 5000
		self.poll_enabled = True
		tip = (arg or "").strip().upper()
		self.tip = tip if tip in self.TIPURI else ""

	@cached
	def getText(self):
		tip = self.tip
		if not tip:
			return ", ".join(_clienti())
		clienti = _clientiFlux()
		if tip == "NUMBER":
			return str(len(clienti))
		if tip == "IP":
			return " ".join(c[0] for c in clienti)
		if tip == "REF":
			return " ".join(c[1] for c in clienti)
		nume = [_numeCanal(c[1]) for c in clienti]
		if tip == "NAME":
			return " ".join(nume)
		if tip == "SHORT_ALL":
			return _("Clienți care primesc un canal: %d ( %s )") % (len(clienti), " ".join(nume))
		codor = [_("Da") if c[3] else _("Nu") for c in clienti]
		if tip == "ENCODER":
			return "%s: %s" % (_("Transcodare"), " ".join(codor))
		randuri = []
		for c, canal, cod in zip(clienti, nume, codor):
			adresa = c[0]
			if tip in ("INFO_RESOLVE", "INFO_RESOLVE_SHORT"):
				gasit = _numeAdresei(adresa)
				adresa = gasit.partition(".")[0] if tip == "INFO_RESOLVE_SHORT" and gasit != adresa else gasit
			randuri.append((adresa, canal, cod, "T" if c[3] else "S"))
		if tip == "DATA":
			return [(a, c, cod) for a, c, cod, _f in randuri]
		if tip == "ALL":
			return "\n".join("%s %s %s" % (a, c, cod) for a, c, cod, _f in randuri)
		if tip == "EXTRA_INFO":
			return "%s\t\t%s\t%s\n\n" % (_("Adresa clientului"), _("Transcodare"), _("Canal")) + "".join(
				"%-8s\t%s\t%s\n" % (a, cod, c) for a, c, cod, _f in randuri)
		return "".join("%s %-8s %s\n" % (f, a, c) for a, c, _cod, f in randuri)

	text = property(getText)

	@cached
	def getBoolean(self):
		return bool(_clientiFlux())

	boolean = property(getBoolean)


class CryptoInfo(Poll, Converter, object):
	"""Decoding info for the played channel: system, CAID, time, based on the image's last decoding; empty for an unencrypted channel."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 2000
		self.poll_enabled = True

	def _criptat(self):
		try:
			service = self.source.service
			info = service and service.info()
			return bool(info and info.getInfo(iServiceInformation.sIsCrypted) == 1)
		except Exception:
			return False

	@cached
	def getText(self):
		if C is None or not self._criptat():
			return ""
		try:
			d = C.ecm_info()
			caid = d.get("caid", -1)
			if caid <= 0 or not 0.0 <= time.time() - d.get("mtime", 0.0) <= C.ECM_FRESH_S:
				return ""
			parti = [u"%s: %s" % (C.tr("ecm_system"), C.ecm_system_name(caid, d)), u"CAID %04X" % caid]
			if d.get("ms", -1) >= 0:
				parti.append(u"%d ms" % d["ms"])
			return C.join(parti)
		except Exception:
			return ""

	text = property(getText)

	@cached
	def getBoolean(self):
		return self._criptat()

	boolean = property(getBoolean)


class pCaidInfo2(Poll, Converter):
	"""Public R/C/T templates use only the channel's valid ECM response."""
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self._sablon = str(arg or "")
		self._inchis = False
		self.poll_interval = 2000
		self.poll_enabled = True
		if C is not None:
			C.ecm_inregistreaza(self)

	@cached
	def getText(self):
		if C is None or self._inchis:
			return ""
		try:
			r = C.Reader(self.source, None)
			if r.info() is None or not r.crypted():
				return ""
			d = C.ecm_info()
			caid = C._ecm_caid(r, d)
			if caid <= 0:
				return ""
			timp = "%d ms" % d["ms"] if d.get("ms", -1) >= 0 else ""
			if self._sablon == "CryptInfo2":
				return C.join([C.ecm_system_name(caid, d), "CAID %04X" % caid, timp])
			campuri = {"C": "%04X" % caid, "T": timp}
			if "%R" in self._sablon:
				campuri["R"] = C.ecm_sursa().get("cititor", "")
			return re.sub(r"%([RCT])", lambda m: str(campuri.get(m[1], "")), self._sablon)
		except (AttributeError, KeyError, TypeError, ValueError, RuntimeError):
			return ""

	text = property(getText)

	def _ecm_reimprospateaza(self):
		if not self._inchis:
			self.changed((self.CHANGED_ALL,))

	def destroy(self):
		self._inchis = True
		Poll.destroy(self)


class MetrixHDChannelCryptoInfo(Poll, Converter):
	"""System sign provided by PMT (Crypt) or used for decoding (Ecm)."""
	SISTEME = {"Beta": (0x1700, 0x17ff), "Ird": (0x0600, 0x06ff),
		"Seca": (0x0100, 0x01ff), "Via": (0x0500, 0x05ff),
		"Nagra": (0x1800, 0x18ff), "Nds": (0x0900, 0x09ff),
		"Conax": (0x0b00, 0x0bff), "Crw": (0x0d00, 0x0dff)}

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = str(arg or "").strip()
		self.poll_interval = 2000
		self.poll_enabled = True

	def _citeste(self):
		return C.Reader(self.source, None) if C is not None else None

	@cached
	def getBoolean(self):
		try:
			r = self._citeste()
			if r is None or not r.crypted():
				return False
			ecm = self.fel.endswith("Ecm")
			sufix = "Ecm" if ecm else "Crypt"
			interval = self.SISTEME.get(self.fel[:-len(sufix)]) if self.fel.endswith(sufix) else None
			if interval is None:
				return False
			caids = [C.ecm_active(r)] if ecm else r.caids()
			return any(interval[0] <= caid <= interval[1] for caid in caids)
		except Exception:
			return False

	boolean = property(getBoolean)


class pliCaidDisplay(MetrixHDChannelCryptoInfo):
	"""Default row: system, CAID, and response time of the current channel."""

	@cached
	def getText(self):
		try:
			r = self._citeste()
			if r is None or r.info() is None:
				return ""
			caid = C.ecm_active(r)
			if caid <= 0:
				return C.access_head(r)
			d = C.ecm_info()
			parti = [C.ecm_system_name(caid, d), "CAID %04X" % caid]
			if d.get("ms", -1) >= 0:
				parti.append("%d ms" % d["ms"])
			return C.join(parti)
		except Exception:
			return ""

	text = property(getText)


class AXBlueCryptInfo(MetrixHDChannelCryptoInfo):
	"""Same PMT/ECM sign family, with the name required by XML."""


class PaxCaidDisplay(pliCaidDisplay):
	"""Actual summary of system and ECM time, with PMT separated from ECM."""


class AXBlueEmuInfo(Poll, Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = str(arg or "").strip()
		self._hdsAXClosed = False
		self.poll_interval = 2000
		self.poll_enabled = True
		if C is not None and self.fel in ("Hops", "Address"):
			C.ecm_inregistreaza(self)

	def _ecm_reimprospateaza(self):
		if not self._hdsAXClosed:
			Converter.changed(self, (self.CHANGED_ALL,))

	def destroy(self):
		self._hdsAXClosed = True
		Poll.destroy(self)

	@cached
	def getText(self):
		if C is None:
			return ""
		try:
			if self.fel == "Temp":
				temp = C.procesor_temperatura()
				if temp is None:
					temp = C.temperature()
				return "%s°C" % temp if temp is not None else ""
			r = C.Reader(self.source, None)
			if self.fel == "Emu":
				return C.cam_name(r)
			caid = C.ecm_active(r)
			if caid <= 0:
				return ""
			if self.fel == "Caid":
				return "%04X" % caid
			if self.fel == "System":
				return C.ecm_system_name(caid, C.ecm_info())
			if self.fel in ("Provid", "Ecmpid"):
				value = C.ecm_info().get("prov" if self.fel == "Provid" else "pid")
				if type(value) is int:
					if self.fel == "Provid" and 0 <= value <= 0xffffff:
						return "%06X" % value
					if self.fel == "Ecmpid" and 0 < value < 0x1fff:
						return "%04X" % value
				return ""
			if self.fel == "Ecmtime":
				ms = C.ecm_info().get("ms", -1)
				return "%d ms" % ms if ms >= 0 else ""
			if self.fel == "Hops":
				hops = C.ecm_sursa().get("hops")
				return str(hops) if type(hops) is int and hops >= 0 else ""
			if self.fel == "Address":
				server = C.ecm_sursa().get("server")
				return server if isinstance(server, str) else ""
		except (AttributeError, TypeError, ValueError, RuntimeError):
			pass
		return ""

	text = property(getText)


class AXBlueCPUInfo(Poll, Converter):
	"""Percentages measured between two readings, total $0 and cores $1..$64."""
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.sablon = str(arg or "$0")
		self.anterior = {}
		self.poll_interval = 2000
		self.poll_enabled = True

	def _citeste(self):
		date = {}
		try:
			with open("/proc/stat") as fisier:
				text = fisier.read(32768)
			for rand in text.splitlines():
				parti = rand.split()
				if not parti or not re.fullmatch(r"cpu(?:[0-9]{1,3})?", parti[0]):
					break
				index = int(parti[0][3:]) + 1 if parti[0] != "cpu" else 0
				if index > 64 or len(parti) < 5:
					continue
				nr = [int(x) for x in parti[1:9]]
				if any(x < 0 for x in nr):
					continue
				date[index] = sum(nr), nr[3] + (nr[4] if len(nr) > 4 else 0)
		except (OSError, ValueError):
			return {}
		return date

	@cached
	def getText(self):
		date = self._citeste()
		vechi, self.anterior = self.anterior, date
		procente = {}
		for index, (total, liber) in date.items():
			if index not in vechi:
				continue
			crestere, repaus = total - vechi[index][0], liber - vechi[index][1]
			if crestere > 0 and 0 <= repaus <= crestere:
				procente[index] = str(100 * (crestere - repaus) // crestere)
		if not procente:
			return ""
		return re.sub(r"\$([0-9]{1,3})", lambda m: procente.get(int(m[1]), ""), self.sablon)

	text = property(getText)


class NitroCPU(AXBlueCPUInfo):
	"""Template with total percentage and core percentages."""


class FNCpuUge(AXBlueCPUInfo):
	"""The same CPU sample feeds both a label and a progress bar."""
	range = 100

	@cached
	def getValue(self):
		text = self.getText()
		return int(text) if text.isdecimal() else 0

	value = property(getValue)


class AXBlueSTBinfo(Poll, Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = arg
		self.poll_interval = 5000
		self.poll_enabled = True

	@cached
	def getText(self):
		if self.fel == "CPUtemp" and C is not None:
			temp = C.procesor_temperatura()
			if temp is None:
				temp = C.temperature()
			return "%s°C" % temp if temp is not None else ""
		return ""

	text = property(getText)


class AXBlueBlinkingClock(Converter):
	"""Activates Blink from ConditionalShowHide when the source has a clock."""
	@cached
	def getBoolean(self):
		return getattr(self.source, "time", None) is not None

	boolean = property(getBoolean)


class HddState(Poll, Converter, object):
	"""boolean: a disk in the receiver is currently spinning; empty text (skins use it as a sign)."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 10000
		self.poll_enabled = True

	@cached
	def getBoolean(self):
		try:
			from Components.Harddisk import harddiskmanager
			return any(not disc.isSleeping() for _n, disc in harddiskmanager.HDDList())
		except Exception:
			return False

	boolean = property(getBoolean)

	@cached
	def getText(self):
		return ""

	text = property(getText)


class HddSleepingState(HddState):
	"""True when disks exist and all are idle; does not wake up disks."""
	@cached
	def getBoolean(self):
		try:
			from Components.Harddisk import harddiskmanager
			discuri = harddiskmanager.HDDList()
			return bool(discuri) and all(disc.isSleeping() for _n, disc in discuri)
		except (AttributeError, TypeError, RuntimeError):
			return False

	boolean = property(getBoolean)


class VAudioInfo(Converter, object):
	"""Audio of the played channel: description of the active track; AudioCodec = codec name, as on the image bar (for the
	AudioIcon renderer, which looks for <codec>.png)."""

	def __new__(cls, arg):
		if str(arg or "").split(",")[0].strip() == "AudioCodec":
			from Components.Converter.HdsInfoTehnice import HdsInfoTehnice
			return HdsInfoTehnice("AudioCodec")
		return Converter.__new__(cls)

	def __init__(self, arg):
		Converter.__init__(self, arg)

	@cached
	def getText(self):
		service = getattr(self.source, "service", None)
		return _descriereSunet(service) if service else ""

	text = property(getText)

	@cached
	def getBoolean(self):
		return bool(self.getText())

	boolean = property(getBoolean)


class XionHDFServiceInfo(ServiceInfo):
	"""Video dimensions from the current service."""


class VServiceInfo(ServiceInfo):
	pass


# FUR (16.11.2026): Fury-FHD 9.0 requires PumServiceInfos (SubtitlesAvailable on the bar and second bar: infobar3/4, secondinfobar3/4),
# a converter not included and not in any image; same types as ServiceInfo, so the subtitle icon is visible and the user
# no longer gets a message that the skin has elements the receiver cannot display (Wlad, forum 948, report 541919).
class PumServiceInfos(ServiceInfo):
	pass


class StreamInfo(Converter, object):
	"""Service type: Stream for a stream, otherwise empty; boolean: is stream."""

	def __init__(self, arg):
		Converter.__init__(self, arg)

	def _flux(self):
		try:
			service = self.source.service
			info = service and service.info()
			return bool(info and _esteFlux(info))
		except Exception:
			return False

	@cached
	def getText(self):
		return "Stream" if self._flux() else ""

	text = property(getText)

	@cached
	def getBoolean(self):
		return self._flux()

	boolean = property(getBoolean)








class Status(Converter):
	"""Install screens use CurrentTime as a tick. Read only the active job in memory."""

	@cached
	def getText(self):
		import sys
		status = getattr(self.source, "status", None)
		if isinstance(status, str):
			return status
		module = sys.modules.get("Components.HdsExtensiiLucru")
		job = getattr(module, "STARE", {}).get("lucrare")
		return job.titluLucru() if job and job.faza == "lucru" else ""

	text = property(getText)


class EGVpn(Poll, Converter):
	"""Follow the image's VPN badge and its visibility preference."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 3000
		self.poll_enabled = True

	@cached
	def getBoolean(self):
		from Components import HdsVpn
		return HdsVpn.stareBara() == "pornit"

	boolean = property(getBoolean)


class RouteInfo(Poll, Converter):
	"""Lan/Wifi: route currently used by the kernel, without HTTP probes or external commands."""
	RADACINA = ""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = str(arg or "").strip().lower()
		self.poll_interval = 3000
		self.poll_enabled = True

	def _ruta(self):
		from Components.HdsRetea import _ruta_castigatoare, _fisier, SYS_NET
		placa = _ruta_castigatoare(self.RADACINA)
		if not placa or _fisier(self.RADACINA, SYS_NET + placa + "/carrier") == "0":
			return "", False, False
		baza = self.RADACINA + SYS_NET + placa
		wifi = os.path.exists(baza + "/wireless") or os.path.exists(baza + "/phy80211")
		# A VPN route is not an Ethernet link. ARPHRD_ETHER type is 1.
		lan = not wifi and _fisier(self.RADACINA, SYS_NET + placa + "/type") == "1"
		return placa, lan, wifi

	@cached
	def getBoolean(self):
		placa, lan, wifi = self._ruta()
		if self.fel in ("lan", "ethernet", "wired"):
			return lan
		if self.fel in ("wifi", "wlan", "wireless"):
			return wifi
		return bool(placa) if self.fel in ("", "default", "info", "connected") else False

	boolean = property(getBoolean)

	@cached
	def getText(self):
		return self._ruta()[0] if self.getBoolean() else ""

	text = property(getText)


class MXRouteInfo(RouteInfo):
	"""Same Lan/Wifi contract, required by Maxy variants."""


class VNetSpeedInfo(Poll, Converter, object):
	"""Network speed, from /proc/net/dev: RX received, TX transmitted, on the interface with the most traffic."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 2000
		self.poll_enabled = True
		self.fel = 0 if "RC" in (arg or "") else 8
		self.ultim = None

	def _octeti(self):
		maxim = 0
		try:
			with open("/proc/net/dev") as f:
				for r in f.readlines()[2:]:
					nume, _s, date = r.partition(":")
					if nume.strip() != "lo":
						maxim = max(maxim, int(date.split()[self.fel]))
		except (IOError, OSError, ValueError, IndexError):
			return None
		return maxim

	@cached
	def getText(self):
		acum, n = time.time(), self._octeti()
		vechi, self.ultim = self.ultim, (acum, n)
		if n is None or vechi is None or acum <= vechi[0] or vechi[1] is None or n < vechi[1]:
			return ""
		b = (n - vechi[1]) / (acum - vechi[0])
		return "%.1f MB/s" % (b / 1048576.0) if b >= 1048576 else "%d KB/s" % (b / 1024)

	text = property(getText)


class CpuUsage(Poll, Converter, object):
	"""CPU usage, from /proc/stat; in text, $0 replaces the percentage."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 2000
		self.poll_enabled = True
		self.sablon = arg if "$0" in (arg or "") else "$0 %"
		self.ultim = None

	def _procent(self):
		try:
			with open("/proc/stat") as f:
				p = [int(x) for x in f.readline().split()[1:8]]
		except (IOError, OSError, ValueError):
			return None
		total, liber = sum(p), p[3]
		vechi, self.ultim = self.ultim, (total, liber)
		if vechi is None or total <= vechi[0]:
			return None
		return 100 * (total - vechi[0] - (liber - vechi[1])) // (total - vechi[0])

	@cached
	def getText(self):
		v = self._procent()
		return self.sablon.replace("$0", str(v)) if v is not None else ""

	text = property(getText)


class LayoutInfo(Poll, Converter, object):
	"""Memory, from /proc/meminfo: MemTotal, MemFree, SwapTotal, SwapFree."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.poll_interval = 5000
		self.poll_enabled = True
		self.camp = (arg or "").split(",")[0].strip()

	@cached
	def getText(self):
		try:
			with open("/proc/meminfo") as f:
				for r in f:
					if r.startswith(self.camp + ":"):
						return "%d MB" % (int(r.split()[1]) // 1024)
		except (IOError, OSError, ValueError, IndexError):
			pass
		return ""

	text = property(getText)


class PliExtraInfo(Poll, Converter, object):
	"""Name requested in XML by user-installed skins on the infobar. Technical data of the played channel from the
	image converter (same texts as image bars, in the receiver's language). An unknown argument shows nothing.
	codec_data: codec names from sVideoType, for skin files that read it."""

	codec_data = {-1: "N/A", 0: "MPEG2", 1: "AVC", 2: "H263", 3: "VC1", 4: "MPEG4-VC", 5: "VC1-SM", 6: "MPEG1", 7: "HEVC", 8: "VP8", 9: "VP9", 10: "XVID", 11: "N/A 11",
		12: "N/A 12", 13: "DIVX 3.11", 14: "DIVX 4", 15: "DIVX 5", 16: "AVS", 17: "N/A 17", 18: "VP6", 19: "N/A 19", 20: "N/A 20", 21: "SPARK"}

	TIPURI = {
		"VideoCodec": "VideoCodec", "Frequency": "Frequency", "Polarization": "Polarization", "SymbolRate": "SymbolRate", "Fec": "Fec",
		"Modulation": "Modulation", "OrbitalPosition": "OrbitalPosition", "TunerSystem": "System", "TunerType": "ReceptionType",
		"ProviderName": "Provider", "PIDInfo": "Pids", "TransponderInfo": "TechLeft", "CryptoNameCaid": "CryptoBar", "CryptoInfo": "CryptoBar",
		"CryptoSpecial": "CryptoBar", "ResolutionString": "ResolutionString", "All": "All", "ServiceInfo": "ServiceInfo", "CryptoBar": "CryptoBar",
		# 11.11.2026: transponder row (two rows in other images; here the technical bar row), position or system,
		# reference and transponder fields with their long names.
		"TransponderInfo2line": "TechLeft", "OrbitalPositionOrTunerSystem": "OrbitalPosition", "ServiceRef": "Reference",
		"TransponderFrequency": "Frequency", "TransponderPolarization": "Polarization", "TransponderSymbolRate": "SymbolRate",
		"TransponderModulation": "Modulation", "TransponderFEC": "Fec",
	}

	def __new__(cls, arg):
		from Components.Converter.HdsInfoTehnice import HdsInfoTehnice
		nume = str(arg or "").split(",")[0].strip()
		return HdsInfoTehnice(cls.TIPURI.get(nume, arg))




class AnalogClock(Converter, object):
	"""For drawn clock hands (AnalogClockLCD renderer): "NN,hour" (hour hand position, 0-59), "NN,min", "NN,sec"."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		self.fel = (arg or "").strip()

	@cached
	def getText(self):
		t = getattr(self.source, "time", None)
		if t is None:
			return ""
		t = time.localtime(t)
		if self.fel == "Hours":
			return "%02d,hour" % ((t.tm_hour % 12) * 5 + t.tm_min // 12)
		if self.fel == "Minutes":
			return "%02d,min" % t.tm_min
		if self.fel == "Seconds":
			return "%02d,sec" % t.tm_sec
		return ""

	text = property(getText)


class ConfigEntryTestVisible(Converter, object):
	"""Like ConfigEntryTest ("config.key,value[,Invert][,CheckSourceBoolean]": setting has the value), but shows or hides elements after
	it based on the response; the rest is requested from the source. Settings are read only at the first query."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		parti = [x.strip() for x in (arg or "").split(",")]
		self.argerror = len(parti) < 2 or "config." not in parti[0]
		self.configKey = parti[0] if parti else ""
		self.configValue = parti[1] if len(parti) > 1 else ""
		self.invert = "Invert" in parti[2:]
		self.checkSourceBoolean = "CheckSourceBoolean" in parti[2:]

	@cached
	def getBoolean(self):
		if self.argerror:
			return True
		if self.checkSourceBoolean and not getattr(self.source, "boolean", True):
			return False
		try:
			from Components.config import configfile
			valoare = configfile.getResolvedKey(self.configKey)
		except Exception:
			valoare = None
		return (valoare == self.configValue) ^ self.invert

	boolean = property(getBoolean)

	def changed(self, what):
		vede = bool(self.getBoolean())
		for x in self.downstream_elements:
			x.visible = vede
		Converter.changed(self, what)

	def connectDownstream(self, downstream):
		Converter.connectDownstream(self, downstream)
		downstream.visible = bool(self.getBoolean())

	def __getattr__(self, name):
		if name.startswith("_") or name in ("source", "downstream_elements", "master"):
			raise AttributeError(name)
		source = self.__dict__.get("source")
		if source is None:
			raise AttributeError(name)
		return getattr(source, name)


class ConverterRotator(Poll, Converter, object):
	"""Texts of converters placed before it, in order, each calculated from the source at the end of the chain; argument = seconds
	between two texts (default 10)."""

	def __init__(self, arg):
		Poll.__init__(self)
		Converter.__init__(self, arg)
		self.poll_interval = int(arg) * 1000 if (arg or "").strip().isdigit() and int(arg) > 0 else 10000
		self.hdsLant = None
		self.hdsCapat = None
		self.hdsPas = 0
		self.poll_enabled = True

	def _lant(self):
		if self.hdsLant is None:
			lant = []
			x = self.source
			while x is not None and isinstance(x, Converter):
				lant.insert(0, x)
				x = x.source
			self.hdsCapat = x
			self.hdsLant = lant
		return self.hdsLant

	@cached
	def getText(self):
		lant = self._lant()
		if not lant or self.hdsCapat is None:
			return getattr(self.source, "text", "") or ""
		conv = lant[self.hdsPas % len(lant)]
		vechi = conv.source
		try:
			conv.source = self.hdsCapat
			conv.cache = None
			return conv.text or ""
		except Exception:
			return ""
		finally:
			conv.source = vechi
			conv.cache = None

	text = property(getText)

	def poll(self):
		self.hdsPas += 1
		self.changed((self.CHANGED_POLL,))


class MetrixMenuDescription(Converter):
	"""Menu description text, already provided by the screen source."""
	@cached
	def getText(self):
		text = getattr(self.source, "text", "")
		return text if isinstance(text, str) else ""

	text = property(getText)


class TextCase(Converter, object):
	"""Source text in uppercase (default) or lowercase (ToLower)."""

	def __init__(self, arg):
		Converter.__init__(self, arg)
		self.mici = (arg or "").strip() == "ToLower"

	@cached
	def getText(self):
		t = getattr(self.source, "text", "") or ""
		return t.lower() if self.mici else t.upper()

	text = property(getText)


class ConditionalShowHide(_ConditionalShowHide):
	# Between a converter with text or value and a Label / Progress: text, value, and range come from the previous converter.
	# Only after a subsequent element requests them (hdsTrece) does it receive changes to re-read them (sending is done
	# by the image converter, since 11.11.2026, the same for any name requested from the source).

	@property
	def text(self):
		self.hdsTrece = True
		return getattr(self.source, "text", "")

	@property
	def value(self):
		self.hdsTrece = True
		return getattr(self.source, "value", 0)

	@property
	def range(self):
		self.hdsTrece = True
		return getattr(self.source, "range", 0)

	@property
	def boolean(self):
		return self.calcVisibility()


class FrontendInfo(_FrontendInfo):
	"""boolean also for signal (SNR, AGC: true when value is known), empty text on lock and STRING type (tuner used)."""

	def __init__(self, type):
		nume = (type or "").split(",")[0].strip()
		self.hdsTuner = nume in ("STRING", "USE_TUNERS_STRING")
		_FrontendInfo.__init__(self, "NUMBER" if self.hdsTuner else {"SNRStream": "SNR", "Lock": "LOCK"}.get(nume, type))

	@cached
	def getText(self):
		if self.hdsTuner:
			n = self.source.slot_number
			return "" if n is None or n < 0 else "Tuner %s" % chr(65 + n)
		if self.type in (self.LOCK, self.SLOT_NUMBER):
			return ""
		return _FrontendInfo.getText(self)

	text = property(getText)

	@cached
	def getBool(self):
		if self.type in (self.LOCK, self.BER):
			return _FrontendInfo.getBool(self)
		if self.type == self.AGC:
			return self.source.agc is not None
		if self.type in (self.SNR, self.SNRdB):
			return self.source.snr is not None
		return self.source.slot_number is not None

	boolean = property(getBool)


class _FactorSkin(float):
	"""f in skin templates: multiplied or divided by a number gives an integer (truncated)."""
	def __mul__(self, alt):
		return int(float(self) * alt) if isinstance(alt, (int, float)) else NotImplemented
	__rmul__ = __mul__

	def __rtruediv__(self, alt):
		return int(alt / float(self)) if isinstance(alt, (int, float)) else NotImplemented


_NUME_BT = ("BT_SCALE", "BT_KEEP_ASPECT_RATIO", "BT_HALIGN_LEFT", "BT_HALIGN_CENTER", "BT_HALIGN_RIGHT", "BT_VALIGN_TOP",
	"BT_VALIGN_CENTER", "BT_VALIGN_BOTTOM", "BT_ALIGN_CENTER", "RT_ELLIPSIS", "RT_BLEND")


class TemplatedMultiContent(_TemplatedMultiContent):
	"""Template with the image's TemplatedMultiContent name, plus f (skin factor: "pos=(15*f, 13*f)", "itemHeight": 55*f; f*N
	gives an integer, like list positions), BT_*, RT_ELLIPSIS and RT_BLEND. Height and default template can only be given
	in "templates": {"default": (height, [...])}."""

	def __init__(self, args):
		StringList.__init__(self, args)
		import enigma
		from enigma import eListboxPythonMultiContent, gFont, RT_HALIGN_LEFT, RT_HALIGN_CENTER, RT_HALIGN_RIGHT, \
			RT_VALIGN_TOP, RT_VALIGN_CENTER, RT_VALIGN_BOTTOM, RT_WRAP
		from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmap, \
			MultiContentEntryPixmapAlphaTest, MultiContentEntryPixmapAlphaBlend, MultiContentTemplateColor, \
			MultiContentEntryProgress
		l = dict(locals())
		for nume in ("self", "args", "enigma"):
			del l[nume]
		for nume in _NUME_BT:
			l.setdefault(nume, getattr(enigma, nume, 0))
		try:
			from skin import _Tema
			l.setdefault("f", _FactorSkin(_Tema().factorSkin()))
		except Exception:
			l.setdefault("f", _FactorSkin(1.0))

		self.active_style = None
		self.template = sablonCurat(eval(args, l, l))
		self.hdsPoze = indexuriPoze(self.template, (eListboxPythonMultiContent.TYPE_PIXMAP,
			eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST, eListboxPythonMultiContent.TYPE_PIXMAP_ALPHABLEND))

	def changed(self, what):
		_TemplatedMultiContent.changed(self, what)
		# A column that the skin template draws as a pixmap, but here holds something else (menu: in OE-Alliance the entry pixmap is the
		# second column, here the function): the row would stop at it (elistboxcontent.cpp, "get pixmap failed") and the subsequent text
		# would not appear (Obsidian-FHD: main menu empty, 12.11.2026). The column is set to empty (None), the rest of the row remains.
		if self.source and self.hdsPoze and not (what[0] == self.CHANGED_SPECIFIC and what[1] == "style"):
			lista = faraPozeStraine(getattr(self.source, "list", None), self.hdsPoze)
			self.hdsCopie = lista
			if lista is not None:
				self.content.setList(lista)

	def entry_changed(self, index):
		# modifyEntry changes the source list; the C++ list data copy also changes, in the same place, so the redrawn row is the new one.
		copie = getattr(self, "hdsCopie", None)
		if copie is not None and self.source:
			try:
				rand = self.source.list[index]
				copie[index] = tuple(None if i in self.hdsPoze and not _ePoza(v) else v for i, v in enumerate(rand)) \
					if isinstance(rand, (tuple, list)) else rand
			except (IndexError, TypeError):
				pass
		_TemplatedMultiContent.entry_changed(self, index)


def _ePoza(v):
	return v is None or "Pixmap" in type(v).__name__


def indexuriPoze(sablon, tipuri):
	"""Row columns drawn as pixmaps in the template (template and all templates), as numbers."""
	rez = set()
	liste = [sablon.get("template")]
	for v in (sablon.get("templates") or {}).values():
		if isinstance(v, (tuple, list)) and len(v) > 1:
			liste.append(v[1])
	for l in liste:
		for e in l or ():
			if isinstance(e, (tuple, list)) and len(e) > 5 and e[0] in tipuri and isinstance(e[5], int) and not isinstance(e[5], bool):
				rez.add(e[5])
	return frozenset(rez)


def faraPozeStraine(lista, poze, cate=5):
	"""List with None in the image columns that hold something other than an image in the first `cate` rows; None when the list is fine as is."""
	if not lista or not poze:
		return None
	rele = set()
	for rand in lista[:cate]:
		if isinstance(rand, (tuple, list)):
			rele.update(i for i in poze if i < len(rand) and not _ePoza(rand[i]))
	if not rele:
		return None
	return [tuple(None if i in rele else v for i, v in enumerate(r)) if isinstance(r, (tuple, list)) else r for r in lista]


# ---------------------------------------------------------------------------------------------------------- ReceiverInfo
# Converter ReceiverInfo requested by themes written for OE-Alliance images (789 forum: theme on Vu+ Duo 4K does not show HDD, USB, MMC;
# TOT batch, 12.11.2026). New code, with the same arguments and same texts as the ReceiverInfo-s brought by themes (idea from GPL/CC0
# theme converters, e.g., oZeta): HddTemp, LoadAvg, MemTotal, MemFree, SwapTotal, SwapFree, UsbInfo, HddInfo, FlashInfo, MmcInfo, with
# Short or Full; value/range in percent for bars. In addition to them: disks are found even when not mounted fixed in /media/hdd,
# /media/usb, /media/mmc (the image mounts them by label), and the percentage is an integer.
_UNITATI_RI = ("B", "KB", "MB", "GB", "TB", "PB", "EB")


def _montari_ri():
	"""[(device, path)] from /proc/mounts."""
	rez = []
	try:
		with open("/proc/mounts") as f:
			for rand in f:
				p = rand.split()
				if len(p) > 1:
					rez.append((p[0], p[1].replace("\\040", " ")))
	except OSError:
		pass
	return rez


def _amovibil_ri(dispozitiv):
	nume = os.path.basename(dispozitiv).rstrip("0123456789")
	if nume.startswith("mmcblk"):
		nume = os.path.basename(dispozitiv).split("p")[0]
	try:
		with open("/sys/block/%s/removable" % nume) as f:
			return f.read().strip() == "1"
	except OSError:
		return False


class ReceiverInfo(Poll, Converter, object):
	HDDTEMP, LOADAVG, MEMTOTAL, MEMFREE, SWAPTOTAL, SWAPFREE, USBINFO, HDDINFO, FLASHINFO, MMCINFO = range(10)
	_TIPURI = (("HddTemp", 0), ("LoadAvg", 1), ("MemTotal", 2), ("MemFree", 3), ("SwapTotal", 4), ("SwapFree", 5), ("UsbInfo", 6),
		("HddInfo", 7), ("FlashInfo", 8), ("MmcInfo", 9))
	_CAI = {6: ("/media/usb", "USB"), 7: ("/media/hdd", "HDD"), 8: ("/", "Flash"), 9: ("/media/mmc", "MMC")}

	def __init__(self, type):
		Converter.__init__(self, type)
		Poll.__init__(self)
		parti = [x.strip() for x in type.split(",")]
		self.shortFormat = "Short" in parti
		self.fullFormat = "Full" in parti
		self.type = self.FLASHINFO
		for nume, cod in self._TIPURI:
			if nume in parti:
				self.type = cod
				break
		self.poll_interval = 5000 if self.type in (self.HDDTEMP, self.LOADAVG) else 10000
		self.poll_enabled = True

	def _cale(self):
		"""Where the requested disk is mounted: usual location, then the first suitable disk mounted under /media."""
		baza = self._CAI[self.type][0]
		montari = _montari_ri()
		cai = [c for _d, c in montari]
		if self.type == self.FLASHINFO or baza in cai:
			return baza
		if self.type == self.MMCINFO and "/media/mmc1" in cai:
			return "/media/mmc1"
		for dispozitiv, cale in montari:
			if not cale.startswith("/media/") or not dispozitiv.startswith("/dev/"):
				continue
			nume = os.path.basename(dispozitiv)
			if self.type == self.MMCINFO and nume.startswith("mmcblk") and not nume.startswith("mmcblk0"):
				return cale
			if self.type == self.HDDINFO and nume.startswith("sd") and not _amovibil_ri(dispozitiv):
				return cale
			if self.type == self.USBINFO and nume.startswith("sd") and _amovibil_ri(dispozitiv):
				return cale
		return None

	@cached
	def getText(self):
		if self.type == self.HDDTEMP:
			return self.getHddTemp()
		if self.type == self.LOADAVG:
			return self.getLoadAvg()
		if self.type in self._CAI:
			eticheta = self._CAI[self.type][1]
			date = self.getDiskInfo(self._cale())
		else:
			eticheta = "Ram" if self.type in (self.MEMTOTAL, self.MEMFREE) else "Swap"
			date = self.getMemInfo("Mem" if eticheta == "Ram" else "Swap")
		if date[0] == 0:
			return "%s: Not Available" % eticheta
		if self.shortFormat:
			return "%s: %s, in use: %s%%" % (eticheta, self.getSizeStr(date[0]), date[3])
		if self.fullFormat:
			return "%s: %s Free:%s used:%s (%s%%)" % (eticheta, self.getSizeStr(date[0]), self.getSizeStr(date[2]), self.getSizeStr(date[1]), date[3])
		return "%s: %s used:%s Free:%s" % (eticheta, self.getSizeStr(date[0]), self.getSizeStr(date[1]), self.getSizeStr(date[2]))

	text = property(getText)

	@cached
	def getValue(self):
		if self.type in (self.MEMTOTAL, self.MEMFREE):
			return self.getMemInfo("Mem")[3]
		if self.type in (self.SWAPTOTAL, self.SWAPFREE):
			return self.getMemInfo("Swap")[3]
		if self.type in self._CAI:
			return self.getDiskInfo(self._cale())[3]
		return 0

	value = property(getValue)
	range = 100

	def getHddTemp(self):
		# Disk temperature from the kernel (drivetemp, hwmon), without extra software.
		try:
			for d in sorted(os.listdir("/sys/class/hwmon")):
				cale = os.path.join("/sys/class/hwmon", d)
				with open(os.path.join(cale, "name")) as f:
					if f.read().strip() != "drivetemp":
						continue
				with open(os.path.join(cale, "temp1_input")) as f:
					return "Hdd C:%d" % (int(f.read().strip()) // 1000)
		except (OSError, ValueError):
			pass
		return "No info"

	def getLoadAvg(self):
		try:
			with open("/proc/loadavg") as f:
				return "loadavg:" + f.readline()[:15]
		except OSError:
			return "No info"

	def getMemInfo(self, value):
		rez = [0, 0, 0, 0]
		try:
			with open("/proc/meminfo") as f:
				for rand in f:
					if rand.startswith(value + "Total:"):
						rez[0] = int(rand.split()[1]) * 1024
					elif rand.startswith(value + "Free:"):
						rez[2] = int(rand.split()[1]) * 1024
		except (OSError, ValueError, IndexError):
			pass
		if rez[0] > 0:
			rez[1] = rez[0] - rez[2]
			rez[3] = rez[1] * 100 // rez[0]
		return rez

	def getDiskInfo(self, path):
		rez = [0, 0, 0, 0]
		if not path:
			return rez
		try:
			st = os.statvfs(path)
		except OSError:
			return rez
		if st.f_bsize and st.f_blocks:
			rez[0] = st.f_bsize * st.f_blocks
			rez[2] = st.f_bsize * st.f_bavail
			rez[1] = rez[0] - rez[2]
			rez[3] = rez[1] * 100 // rez[0]
		return rez

	def getSizeStr(self, value, u=0):
		if value < 1024:
			return "%u %s" % (value, _UNITATI_RI[u])
		fractie = 0
		while value >= 1024 and u < len(_UNITATI_RI) - 1:
			value, rest = divmod(value, 1024)
			fractie = rest * 10 // 1024
			u += 1
		return "%u.%d %s" % (value, fractie, _UNITATI_RI[u])

	def doSuspend(self, suspended):
		if suspended:
			self.poll_enabled = False
		else:
			self.downstream_elements.changed((self.CHANGED_POLL,))
			self.poll_enabled = True


class FNCpiLayInfo(ReceiverInfo):
	"""MemTotal exposes used RAM as a percentage for the progress bar."""


class MetrixHDSTBinfo(ReceiverInfo):
	"""Show only available flash space in the plugin action screen."""

	@cached
	def getText(self):
		if self.converter_arguments == "FLASHfree":
			total, _, free, _ = self.getDiskInfo("/")
			return self.getSizeStr(free) if total else ""
		return ReceiverInfo.getText(self)

	text = property(getText)


class AXBlueReceiverInfo(ReceiverInfo):
	def __init__(self, arg):
		parti = [x.strip() for x in str(arg or "").split(",")]
		canonice = {n.lower(): n for n, _cod in self._TIPURI}
		self.felValid = bool(parti and parti[0].lower() in canonice)
		if self.felValid:
			parti[0] = canonice[parti[0].lower()]
		parti = ["Full" if x.lower() == "long" else x for x in parti]
		ReceiverInfo.__init__(self, ",".join(parti))

	@cached
	def getText(self):
		return ReceiverInfo.getText(self) if self.felValid else ""

	text = property(getText)


class NitroFHDReceiverInfo(AXBlueReceiverInfo):
	def __init__(self, arg):
		parti = str(arg or "").split(",")
		if parti[0] in ("Flesh", "FleshInfo"):
			parti[0] = "FlashInfo"
		AXBlueReceiverInfo.__init__(self, ",".join(parti))

	def getDiskInfo(self, path):
		from Components.HdsSpatiuTema import instantaneu
		fel = {self.FLASHINFO: "Flash", self.HDDINFO: "HDD", self.USBINFO: "USB"}.get(self.type)
		if fel is None:
			return ReceiverInfo.getDiskInfo(self, path)
		date = instantaneu(fel)
		return [date["total"], date["folosit"], date["liber"], date["procent"]] if date is not None else [0, 0, 0, 0]


class NitroSpace(ReceiverInfo):
	"""Actual space; disks, including NFS/CIFS, are measured only in the background."""
	_DISCURI = {"FlashInfo": "Flash", "HDDSpace": "HDD", "USBSpace": "USB", "NetSpace": "Net"}

	def __init__(self, arg):
		self.fel = str(arg or "").split(",")[0].strip()
		baza = {"RAMInfo": "MemTotal", "SwapInfo": "SwapTotal"}.get(self.fel, "FlashInfo")
		ReceiverInfo.__init__(self, baza + ("," + str(arg).split(",", 1)[1] if "," in str(arg) else ""))
		self.poll_interval = 5000

	def _date(self):
		if self.fel in self._DISCURI:
			from Components.HdsSpatiuTema import instantaneu
			return instantaneu(self._DISCURI[self.fel])
		if self.fel in ("RAMInfo", "SwapInfo"):
			total, folosit, liber, procent = self.getMemInfo("Mem" if self.fel == "RAMInfo" else "Swap")
			if total > 0:
				return dict(total=total, folosit=folosit, liber=liber, procent=procent)
		return None

	@cached
	def getText(self):
		date = self._date()
		if date is None:
			return ""
		nume = self._DISCURI.get(self.fel, "RAM" if self.fel == "RAMInfo" else "Swap")
		if self.shortFormat:
			return "%s: %s (%d%%)" % (nume, self.getSizeStr(date["total"]), date["procent"])
		if self.fullFormat:
			return "%s: %s, %s %s, %s %s (%d%%)" % (nume, self.getSizeStr(date["total"]),
				_("liber"), self.getSizeStr(date["liber"]), _("folosit"), self.getSizeStr(date["folosit"]), date["procent"])
		return "%s: %s / %s (%d%%)" % (nume, self.getSizeStr(date["liber"]), self.getSizeStr(date["total"]), date["procent"])

	text = property(getText)

	@cached
	def getValue(self):
		date = self._date()
		return date["procent"] if date is not None else 0

	value = property(getValue)


class NitroExtra(Poll, Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = str(arg or "").split(",")[0].strip()
		self.poll_interval = 5000
		self.poll_enabled = True

	@cached
	def getText(self):
		if C is None:
			return ""
		if self.fel == "CPULoad":
			procent = C.cpu_load()
			return "%d%%" % procent if procent is not None else ""
		if self.fel == "CPUSpeed":
			return C.cpu_freq_text()
		if self.fel == "Temperature":
			temp = C.procesor_temperatura()
			if temp is None:
				temp = C.temperature()
			return "%s°C" % temp if temp is not None else ""
		if self.fel == "Uptime":
			return C.uptime_text(C.uptime_seconds())
		if self.fel == "HDDTemp":
			text = ReceiverInfo.getHddTemp(self)
			return text if text != "No info" else ""
		if self.fel == "FanInfo":
			import glob
			for cale in sorted(glob.glob("/sys/class/hwmon/hwmon*/fan*_input"))[:32]:
				try:
					with open(cale) as fisier:
						rpm = int(fisier.read(32).strip())
					if 0 <= rpm <= 100000:
						return "%d rpm" % rpm
				except (OSError, ValueError):
					pass
		return ""

	text = property(getText)


class FhromaExtra(Poll, Converter):
	"""System data requested by Cobalt, based on the image's own readings."""
	_MODURI = {x.lower(): x for x in ("CPULoad", "CPUSpeed", "Temperature", "FanSpeed", "HDDTemp")}

	@classmethod
	def mod(cls, argument):
		if not isinstance(argument, str):
			return None
		text = argument.strip()
		if not text or text.lower() == "total":
			return "CPU"
		if "$" in text:
			return "CPU" if len(text) <= 256 else None
		fel = cls._MODURI.get(text.lower())
		if fel is None and len(text) <= 256:
			# JRZ0112C 618bebaf (CobaltFHD, ustym4kpro): skin contract searches for the word in the entire argument ("CPULoad:",
			# "Temperature CPU"), in this order; without it, the skin file (the one with AttributeError) created the element.
			for cuvant in ("CPULoad", "CPUSpeed", "Temperature", "HDDTemp", "FanSpeed"):
				if cuvant in text:
					return cuvant
		return fel

	def __init__(self, argument):
		fel = self.mod(argument)
		if fel is None:
			raise ValueError("FhromaExtra: unsupported argument")
		Converter.__init__(self, argument)
		Poll.__init__(self)
		self.type = fel
		self.sfmt = argument if "$" in argument else "CPU: $0"
		self.poll_interval = 2000
		self.poll_enabled = True

	@cached
	def getText(self):
		if C is None:
			return ""
		if self.type == "CPU":
			from Components.HdsCpuTema import procentaje
			date = procentaje()
			if date.get("cpu") is None:
				return ""
			nuclee = sorted((n for n in date if n != "cpu"), key=lambda n: int(n[3:]))
			def camp(match):
				index = int(match.group(1))
				valoare = date.get("cpu" if index == 0 else "cpu%d" % (index - 1))
				return "%d%%" % valoare if valoare is not None else "n/a"
			return re.sub(r"\$(\d+)", camp, self.sfmt.replace("$?", str(len(nuclee))))
		if self.type == "CPULoad":
			text = (C.read_small("/proc/loadavg", 128) or "").split()
			try:
				load = float(text[0])
				return "CPU Load: %s" % text[0] if 0 <= load < 100000 else ""
			except (IndexError, ValueError):
				return ""
		if self.type == "CPUSpeed":
			freq = C.cpu_freq()
			if freq and freq[0] > 0:
				return "CPU Speed: %d MHz" % (freq[0] // 1000)
			for line in (C.read_small("/proc/cpuinfo", 65536) or "").splitlines():
				key, sep, value = line.partition(":")
				if sep and key.strip().lower() == "cpu mhz":
					try:
						mhz = float(value.strip())
						if 0 < mhz < 100000:
							return "CPU Speed: %d MHz" % round(mhz)
					except ValueError:
						pass
			return ""
		if self.type == "Temperature":
			temp = C.procesor_temperatura()
			if temp is None:
				temp = C.temperature()
			return "CPU Temp: %s°C" % temp if temp is not None else ""
		if self.type == "HDDTemp":
			text = ReceiverInfo.getHddTemp(self)
			return "HDD Temp: %s°C" % text.partition(":")[2] if text.startswith("Hdd C:") else ""
		if self.type == "FanSpeed":
			from glob import glob
			paths = ["/proc/stb/fp/fan_speed"] + sorted(glob("/sys/class/hwmon/hwmon*/fan*_input"))[:32]
			for path in paths:
				try:
					rpm = int((C.read_small(path, 32) or "").strip())
					if 0 <= rpm <= 100000:
						return "%d rpm" % rpm
				except ValueError:
					pass
		return ""

	text = property(getText)


class NitroTemp(Poll, Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self.fel = arg
		self.poll_interval = 5000
		self.poll_enabled = True

	@cached
	def getText(self):
		return (C.net_default()[1] or "") if self.fel == "Iplocal" and C is not None else ""

	text = property(getText)


# ---------------------------------------------------------------- YWeather (TM agent, 12.11.2026)

# YWeather: new code, with the same arguments as the YWeather converter requested by skins (city, country, direction, speed, humidity,
# visibility, pressure, pressurenm, text, temp, picon, text2..text5, templow2..5, temphigh2..5, day2..5, date2..5, picon2..5). The old one
# read a weather service closed since 2019; here data comes from the image weather (Components/HdsVremea.py: city chosen in weather
# settings, Open-Meteo). picon* gives the status code in the format expected by skin pixmaps (32 sun, 26 cloudy... 3200 = unknown). What
# we don't know (wind, humidity, pressure, visibility, country, days 4 and 5) remains "N/A", like the old one without data. Second day =
# tomorrow, third = day after tomorrow (like the old forecast, where the first day was today).
_YW_NA = "N/A"
_YW_ZILE = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _ywT(text):
	"""Interface translation (builtins._ added by enigma2); on PC text remains unchanged."""
	import builtins
	f = getattr(builtins, "_", None)
	try:
		return (f(text) if f is not None and text else text) or text
	except Exception:
		return text


def _ywCod(cod, noapte=False):
	"""WMO status code (Open-Meteo) -> YWeather skin icon code"""
	if cod is None:
		return "3200"
	if cod == 0:
		return "31" if noapte else "32"
	if cod in (1, 2):
		return "29" if noapte else "30"
	if cod == 3:
		return "26"
	if cod in (45, 48):
		return "20"
	if cod in (51, 53, 55, 56, 57):
		return "9"
	if cod in (61, 63, 65, 66, 67, 80, 81, 82):
		return "12"
	if cod in (71, 73, 75, 77, 85, 86):
		return "16"
	if cod in (95, 96, 97, 99):
		return "4"
	return "3200"


class YWeather(Poll, Converter, object):
	def __init__(self, type):
		Converter.__init__(self, type)
		Poll.__init__(self)
		self.type = (type or "").strip()
		self.poll_interval = 60000          # Image weather is read on a thread; after arrival it is visible at the next step.
		self.poll_enabled = True

	def _date(self):
		try:
			from Components import HdsVremea
			return HdsVremea, HdsVremea.date() or {}, HdsVremea.setari().get("unitate", "C")
		except Exception:
			return None, {}, "C"

	@staticmethod
	def _grade(V, celsius, unitate):
		if V is None or celsius is None:
			return _YW_NA
		try:
			v = V.temperatura(celsius, unitate)
		except (TypeError, ValueError):
			return _YW_NA
		return "%d%s" % (int(round(v)), chr(176))

	@cached
	def getText(self):
		t = self.type
		V, d, unitate = self._date()
		if not d:
			return "3200" if t.startswith("picon") else _YW_NA
		if t == "city":
			return d.get("oras") or _YW_NA
		if t == "text":
			return _ywT(d.get("stare") or "") or _YW_NA
		if t == "temp":
			return self._grade(V, d.get("temperatura"), unitate)
		if t == "picon":
			return _ywCod(d.get("cod"), str(d.get("pictograma", "")).endswith("/noapte.png"))
		for n in ("2", "3", "4", "5"):
			if t.endswith(n) and t[:-1] in ("text", "templow", "temphigh", "day", "date", "picon"):
				zile = d.get("zile") or []
				zi = zile[int(n) - 1] if int(n) - 1 < len(zile) and isinstance(zile[int(n) - 1], dict) else None
				fel = t[:-1]
				if fel == "picon":
					return _ywCod(zi.get("cod")) if zi else "3200"
				if zi is None:
					return _YW_NA
				if fel == "templow":
					return self._grade(V, zi.get("min"), unitate)
				if fel == "temphigh":
					return self._grade(V, zi.get("max"), unitate)
				if fel == "text":
					if V is None or zi.get("cod") is None:
						return _YW_NA
					return _ywT(V._stare(zi.get("cod"))[0])
				try:
					import datetime
					z = datetime.date.fromisoformat(zi.get("data") or "")
				except (TypeError, ValueError):
					return _YW_NA
				if fel == "day":
					return _ywT(_YW_ZILE[z.weekday()])
				return "%02d.%02d" % (z.day, z.month)
		return _YW_NA

	text = property(getText)

	def getIconFilename(self):
		V, date, _unitate = self._date()
		if V is None or not date or self.type not in ("picon", "picon2", "picon3", "picon4", "picon5"):
			return ""
		if self.type == "picon":
			cale = date.get("pictograma") or ""
		else:
			zile = date.get("zile") or []
			index = int(self.type[-1]) - 1
			zi = zile[index] if index < len(zile) and isinstance(zile[index], dict) else {}
			try:
				_stare, nume = V._stare(int(zi["cod"]))
			except (KeyError, ValueError, TypeError):
				return ""
			cale = os.path.join(V.POZE, nume + ".png")
		return cale if isinstance(cale, str) and os.path.isfile(cale) else ""

	iconfilename = property(getIconFilename)

	def changed(self, what):
		Converter.changed(self, (self.CHANGED_POLL,))


def sablonCurat(sablon):
	"""Template dictionary, with "template" and "itemHeight" set from "templates" when missing. ValueError, with what is missing, when
	a list cannot be created from it."""
	if not isinstance(sablon, dict):
		raise ValueError("sablonul nu e un dictionar")
	if "fonts" not in sablon:
		raise ValueError("sablonul nu are fonts")
	sabloane = sablon.get("templates")
	if "template" not in sablon:
		if not sabloane or "default" not in sabloane:
			raise ValueError("sablonul nu are template si nici templates default")
		implicit = sabloane["default"]
		if not isinstance(implicit, (tuple, list)) or len(implicit) < 2:
			raise ValueError("templates default nu e (inaltime, [...])")
		sablon["template"] = implicit[1]
		sablon.setdefault("itemHeight", implicit[0])
	if "itemHeight" not in sablon:
		if sabloane and "default" in sabloane:
			sablon["itemHeight"] = sabloane["default"][0]
		else:
			raise ValueError("sablonul nu are itemHeight")
	return sablon


_CLASE_AMANATE = ('SCServicePosition', 'TunerInfo', 'RdsInfo', 'MovieInfo') + ("ExtraInfo", "AglareServiceInfoEX", "NitroBase", "AccesTema", "CaidInfo2", "NitroAccess", "E2MDBEventInfo", "qatAccess", "qatEcmInfo", "eCryptoInfo")
_CLASE_AMANATE += ("EMCServiceTime", "EMCMovieInfo", "MetrixHDServiceTime")
_lacatClase = _RLock()


class MMTemp(NitroExtra):
	"""System data and local address, from the image's own providers."""
	def __init__(self, argument):
		NitroExtra.__init__(self, argument)
		self._gol = self._inchis = False

	@cached
	def getText(self):
		if self._gol or self._inchis or C is None:
			return ""
		if self.fel == "Iplocal":
			return C.net_default()[1] or ""
		return NitroExtra.getText(self)

	text = property(getText)

	def changed(self, what):
		if self._inchis:
			return
		if what[0] != self.CHANGED_POLL:
			self._gol = what[0] == self.CHANGED_CLEAR
		Converter.changed(self, what)

	def destroy(self):
		self._inchis = True
		Poll.destroy(self)


class qatServiceName2(RaedQuickServName2):
	"""Name, references, and transponder templates on service metadata."""
	def __init__(self, argument):
		RaedQuickServName2.__init__(self, "AllReference" if argument == "AllRef" else argument)
		self.converter_arguments = argument


class qatReceiverInfo(NitroFHDReceiverInfo):
	"""Real memory and disks, including historical names Flesh/FleshInfo."""
	def __init__(self, argument):
		NitroFHDReceiverInfo.__init__(self, argument)
		self.converter_arguments = argument


class qatRouteInfo(RouteInfo):
	"""Default route, with distinction between Ethernet, Wi-Fi, and PPP."""
	@cached
	def getBoolean(self):
		if self.fel == "modem":
			return self._ruta()[0].startswith("ppp")
		return RouteInfo.getBoolean(self)

	boolean = property(getBoolean)


class qatServiceInfoEX(Poll, PinguServiceInfo):
	"""Service data and reception type, without processes or network connections."""
	_NATIVE = {"xres": "VideoWidth", "yres": "VideoHeight", "vpid": "VideoPid",
		"apid": "AudioPid", "prcpid": "PcrPid", "pmtpid": "PmtPid", "txtpid": "TxtPid",
		"tsid": "TsId", "onid": "OnId", "sid": "Sid", "fps": "Framerate", "tbps": "TransferBPS"}
	_RECEPTIE = {"IsSatellite": ("s", None), "IsSatelliteS": ("s", 0), "IsSatelliteS2": ("s", 1),
		"IsCable": ("c", None), "IsCableC": ("c", 0), "IsCableC2": ("c", 1),
		"IsTerrestrial": ("t", None), "IsTerrestrialT": ("t", 0), "IsTerrestrialT2": ("t", 1)}
	_EXTRA = frozenset(("IsStreamTV", "IsFta", "Iplocal", "AudioCodec", "VideoCodec", "Resolution",
		"HDRInfo", "IsVolume", "IsVolumeData", "atype", "vtype", "avtype", "vsize", "gamma", "ttype", "caids"))

	def __init__(self, argument):
		self._qatMod = str(argument)
		self._qatGol = self._qatInchis = False
		self._qatPropriu = argument in self._RECEPTIE or argument in self._EXTRA
		if self._qatPropriu:
			Converter.__init__(self, argument)
			self.type = -1
			self.hdsBool = self.hdsText = None
			self.interesting_events = _EV_TOATE
			self._pinguEditare = self._pinguSid = False
		else:
			PinguServiceInfo.__init__(self, self._NATIVE.get(argument, argument))
		self.converter_arguments = argument
		if argument in ("IsVolume", "IsVolumeData"):
			Poll.__init__(self)
			self.poll_interval = 1000
			self.poll_enabled = True

	def _qatReader(self):
		if self._qatGol or self._qatInchis or C is None:
			return None
		r = C.Reader(self.source, None)
		return r if r.info() is not None else None

	@cached
	def getBoolean(self):
		r = self._qatReader()
		if r is None:
			return False
		mode = self._qatMod
		if mode in self._RECEPTIE:
			kind, system = self._RECEPTIE[mode]
			tp, actual = C.reader_etp(r)
			return r.kind() in (kind, "record") and actual == kind and (system is None or C.ival(tp, "system") == system)
		if mode == "IsStreamTV":
			return r.kind() == "ip"
		if mode == "IsFta":
			return r.geti("sIsCrypted") == 0
		if mode in ("IsVolume", "IsVolumeData"):
			from enigma import eDVBVolumecontrol
			v = eDVBVolumecontrol.getInstance()
			return v is not None and not v.isMuted()
		return bool(self.getText()) if self._qatPropriu else PinguServiceInfo.getBoolean(self)

	boolean = property(getBoolean)

	@cached
	def getText(self):
		r = self._qatReader()
		if r is None:
			return ""
		if not self._qatPropriu:
			return PinguServiceInfo.getText(self)
		mode = self._qatMod
		if mode in self._RECEPTIE or mode in ("IsStreamTV", "IsFta"):
			return ""
		if mode == "Iplocal":
			return C.net_default()[1] or ""
		if mode in ("IsVolume", "IsVolumeData"):
			from enigma import eDVBVolumecontrol
			v = eDVBVolumecontrol.getInstance()
			return str(v.getVolume()) if v is not None else ""
		if mode in ("vtype", "VideoCodec"):
			return C.VIDEO_CODEC.get(r.geti("sVideoType"), "")
		if mode in ("atype", "AudioCodec"):
			return _descriereSunet(r.service())
		if mode == "avtype":
			return C.join([C.VIDEO_CODEC.get(r.geti("sVideoType"), ""), _descriereSunet(r.service())])
		if mode in ("vsize", "Resolution"):
			w, h = r.geti("sVideoWidth"), r.geti("sVideoHeight")
			return "%dx%d" % (w, h) if w > 0 and h > 0 else ""
		if mode in ("HDRInfo", "gamma"):
			return {0: "SDR", 1: "HDR", 2: "HDR10", 3: "HLG"}.get(r.geti("sGamma"), "")
		if mode == "caids":
			return ", ".join("%04X" % n for n in sorted(set(r.caids())))
		if mode == "ttype":
			tp, kind = C.reader_etp(r)
			return {"s": "DVB-S", "c": "DVB-C", "t": "DVB-T", "ip": "IPTV"}.get(kind, "") + ("2" if kind in ("s", "c", "t") and C.ival(tp, "system") == 1 else "")
		return ""

	text = property(getText)

	@cached
	def getValue(self):
		return PinguServiceInfo.getValue(self) if self._qatReader() is not None and not self._qatPropriu else -1

	value = property(getValue)

	def changed(self, what):
		if self._qatInchis:
			return
		if what[0] != self.CHANGED_POLL:
			self._qatGol = what[0] == self.CHANGED_CLEAR
		PinguServiceInfo.changed(self, what)

	def destroy(self):
		self._qatInchis = True
		Poll.destroy(self)
		Converter.destroy(self)


def __getattr__(nume):
	"""A clock or title does not load the engine of another converter type."""
	if nume not in _CLASE_AMANATE:
		raise AttributeError(nume)
	with _lacatClase:
		if nume in globals():
			return globals()[nume]
		if nume == "RdsInfo":
			from Components.Converter.RdsInfo import RdsInfo as _RdsInfo
			class RdsInfo(_RdsInfo):
				"""Radio text and track only when the show has no name (RadioTextIfNoEvent, RtpTextIfNoEvent)."""

				def __init__(self, type):
					self.hdsFaraEmisiune = type in ("RadioTextIfNoEvent", "RtpTextIfNoEvent")
					_RdsInfo.__init__(self, {"RadioTextIfNoEvent": "RadioText", "RtpTextIfNoEvent": "RtpText"}.get(type, type))

				@cached
				def getText(self):
					if self.hdsFaraEmisiune:
						try:
							service = self.source.navcore.getCurrentService()
							info = service and service.info()
							if info and info.getEvent(0):
								return ""
						except Exception:
							pass
					return _RdsInfo.getText(self)

				text = property(getText)

			RdsInfo.__qualname__ = "RdsInfo"
			globals()[nume] = RdsInfo
		elif nume in ("EMCMovieInfo", "EMCServiceTime", "MetrixHDServiceTime"):
			# Recordings supply timestamps to a clock converter. Playback needs
			# the formatted end time from the running seek position instead.
			if nume == "EMCMovieInfo":
				from Components.Converter.MovieInfo import MovieInfo as base
			elif nume == "EMCServiceTime":
				from Components.Converter.ServiceTime import ServiceTime as base
			else:
				from Components.Converter.ServicePosition import ServicePosition as base
			globals()[nume] = type(nume, (base,), {"__module__": __name__})
		elif nume == "MovieInfo":
			from Components.Converter.MovieInfo import MovieInfo as _MovieInfo
			class MovieInfo(_MovieInfo):
				"""RecordServiceRef, Reference, Name, FullDescription and field lists are not available in the image converter."""

				def __init__(self, type):
					a = (type or "").split(",")[0].strip()
					self.hdsFel = a if a in ("RecordServiceRef", "Reference", "Name", "FullDescription") else None
					self.hdsCampuri = ("," in (type or "") and not self.hdsFel) and type or None
					if self.hdsFel or self.hdsCampuri:
						Converter.__init__(self, type)
						self.type = self.MOVIE_REC_SERVICE_NAME
					else:
						_MovieInfo.__init__(self, type)

				@cached
				def getText(self):
					if not (self.hdsFel or self.hdsCampuri):
						return _MovieInfo.getText(self)
					service = self.source.service
					info = self.source.info
					if not (info and service):
						return ""
					try:
						if self.hdsFel in ("RecordServiceRef", "Reference"):
							return info.getInfoString(service, iServiceInformation.sServiceref) or ""
						if self.hdsFel == "Name":
							return info.getName(service) or ""
						if self.hdsFel == "FullDescription":
							ev = self.source.event
							return (ev.getExtendedDescription() or ev.getShortDescription() or "") if ev else ""
					except Exception:
						return ""
					# "x,RECSERVICE,...": only the name of the channel from which it was recorded, which we know for sure.
					return _MovieInfo.getText(self)

				text = property(getText)

			MovieInfo.__qualname__ = "MovieInfo"
			globals()[nume] = MovieInfo
		elif nume == "TunerInfo":
			from Components.Converter.TunerInfo import TunerInfo as _TunerInfo
			class TunerInfo(_TunerInfo):
				"""TunerAvailable: how many tuners the receiver has."""

				def __init__(self, type):
					self.hdsTuneri = type == "TunerAvailable"
					_TunerInfo.__init__(self, "TunerUseMask" if self.hdsTuneri else type)

				def _numar(self):
					try:
						from Components.NimManager import nimmanager
						return len(nimmanager.nim_slots)
					except Exception:
						return 0

				@cached
				def getBoolean(self):
					return self._numar() > 0 if self.hdsTuneri else _TunerInfo.getBoolean(self)

				boolean = property(getBoolean)

				@cached
				def getText(self):
					return str(self._numar()) if self.hdsTuneri else _TunerInfo.getText(self)

				text = property(getText)

			TunerInfo.__qualname__ = "TunerInfo"
			globals()[nume] = TunerInfo
		elif nume == "SCServicePosition":
			from Components.Converter.ServicePosition import ServicePosition as _ServicePosition
			class SCServicePosition(_ServicePosition):
				"""Playback position, as ServicePosition (Length, Position, Remaining, Gauge, EndTime, with Negate, Detailed, ShowHours,
				ShowNoSeconds); text is re-read once per second."""

				def __init__(self, type):
					_ServicePosition.__init__(self, type)
					if not self.detailed:
						self.poll_interval = 1000

			SCServicePosition.__qualname__ = "SCServicePosition"
			globals()[nume] = SCServicePosition
		elif nume in ("ExtraInfo", "AglareServiceInfoEX", "NitroBase"):
			from Components.Converter.HdsInfo import HdsInfo as _HdsInfo
			class AglareServiceInfoEX(_HdsInfo):
				"""Skin media information from the same data as the image bar."""
				def __init__(self, arg):
					if arg in ("MediaInfoShort", "MediaInfo"):
						_HdsInfo.__init__(self, "Video,Short" if arg == "MediaInfoShort" else "Video")
					else:
						_HdsInfo.__init__(self, arg)
					self.converter_arguments = arg

			class NitroBase(_HdsInfo):
				def __init__(self, arg):
					_HdsInfo.__init__(self, "Pids" if arg == "PidInfo" else arg)
			class ExtraInfo(_HdsInfo):
				"""Service resolution, required by external skin player panels."""

				def __init__(self, argument):
					if argument != "ResolutionString":
						raise ValueError("ExtraInfo: unsupported argument")
					_HdsInfo.__init__(self, "Resolution")
					self.converter_arguments = argument

			for clasa in (ExtraInfo, AglareServiceInfoEX, NitroBase):
				clasa.__qualname__ = clasa.__name__
				globals()[clasa.__name__] = clasa
		elif nume in ("AccesTema", "CaidInfo2", "NitroAccess", "qatAccess", "qatEcmInfo", "eCryptoInfo"):
			from Components.Converter.HdsAccesTema import AccesTema
			class CaidInfo2(AccesTema):
				"""The Net icon follows the validated current service, including clear events."""
			class NitroAccess(AccesTema):
				"""Nitro indicators on the image's own engine."""
			class qatAccess(AccesTema):
				"""Skin indicators use validated PMT/ECM and image policy."""
				@cached
				def getText(self):
					if self.fel == "Address":
						reader, _data, active, _caids = self._date()
						return C.ecm_sursa().get("server", "") if reader is not None and active > 0 else ""
					return AccesTema.getText(self)

				text = property(getText)


			class qatEcmInfo(qatAccess):
				"""PIDs and access from the current service, without raw ECM file reading."""
				_MODURI = {"activecaid": "CaID", "caids": "CaidInfo", "txtcaid": "CasInfo",
					"ecmfile": "EcmInfo", "emuname": "CamName", "pids": "pids",
					"vtype": "vtype", "bitrate": "bitrate"}

				def __init__(self, argument):
					qatAccess.__init__(self, self._MODURI[argument])
					self.converter_arguments = argument

				@cached
				def getText(self):
					if self.fel not in ("pids", "vtype", "bitrate"):
						return qatAccess.getText(self)
					reader, _data, _active, _caids = self._date()
					if reader is None:
						return ""
					if self.fel == "vtype":
						return C.VIDEO_CODEC.get(reader.geti("sVideoType"), "")
					if self.fel == "bitrate":
						bps = reader.geti("sTransferBPS")
						return "%d kbit/s" % (bps * 8 // 1000) if bps >= 0 else ""
					parts = []
					for label, field in (("SID", "sSID"), ("VPID", "sVideoPID"), ("APID", "sAudioPID"),
						("PCRPID", "sPCRPID"), ("TSID", "sTSID"), ("ONID", "sONID")):
						value = reader.geti(field)
						if 0 <= value <= 65535:
							parts.append("%s: %04X" % (label, value))
					return "  ".join(parts)

				text = property(getText)


			class eCryptoInfo(AccesTema):
				"""Public ECM summary of the skin, on the validated channel and user choice."""
				def __init__(self, argument):
					AccesTema.__init__(self, "EcmInfo")
					self._ecmCamp = str(argument or "")
					self.converter_arguments = argument

				@cached
				def getText(self):
					try:
						if int(C.optiune_usage("show_cryptoinfo", 2)) < 1:
							return ""
					except (ValueError, TypeError, OverflowError):
						return ""
					reader, data, active, _caids = self._date()
					if reader is None or active <= 0:
						return ""
					if self._ecmCamp == "VerboseInfo":
						return AccesTema.getText(self)
					if self._ecmCamp == "system":
						return C.ecm_system_name(active, data)
					if self._ecmCamp == "using":
						return data.get("protocol", "")
					if self._ecmCamp in ("address", "from"):
						return C.ecm_sursa().get("server", "")
					return self.ecmfile().get(self._ecmCamp, "")

				text = property(getText)
			for clasa in (CaidInfo2, NitroAccess, qatAccess, qatEcmInfo, eCryptoInfo):
				clasa.__qualname__ = clasa.__name__
				globals()[clasa.__name__] = clasa
			globals()["AccesTema"] = AccesTema
		else:
			from Components.Converter.HdsMetadateEvent import E2MDBEventInfo as _MetadateEvent
			class E2MDBEventInfo(_MetadateEvent):
				"""Skin metadata from the image's own providers."""
			E2MDBEventInfo.__qualname__ = "E2MDBEventInfo"
			globals()[nume] = E2MDBEventInfo
		return globals()[nume]


def __dir__():
	return sorted(set(globals()).union(_CLASE_AMANATE))


__all__ = [n for n in globals() if not n.startswith("_")] + list(_CLASE_AMANATE)
