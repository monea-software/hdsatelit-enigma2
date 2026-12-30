# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Theme weather source: real data from the image service or from the already started provider.

Construction does not start the network. As long as it is visible, the source publishes asynchronous
results through Weatherinfo, which already has memory, request limit, and return on the interface
thread. No import or code taken from the external plugin.
"""
import sys
from enigma import eTimer
from Components.Sources.Source import Source


class OAWeather(Source):
	def __init__(self):
		Source.__init__(self)
		self.data = {}
		self.iconpath = ""
		self.pluginpath = ""
		self.logo = "omw"
		self.precipitationtext = self.humiditytext = self.feelsliketext = ""
		self._client = None
		self._active = False
		self._closed = False
		self._provider = None
		self._subscriptions = None
		self._timer = eTimer()
		self._timer.callback.append(self._refresh)

	def callbackUpdate(self, data, error=None):
		if self.__dict__.get("_closed", True) or not isinstance(data, dict) or error:
			return
		self.data = data
		self.logo = "omw"
		self.changed((self.CHANGED_ALL,))

	def _external(self):
		module = sys.modules.get("Plugins.Extensions.OAWeather.plugin")
		provider = getattr(module, "weatherhandler", None) if module else None
		if provider is None:
			return False
		if provider is not self._provider:
			self._unsubscribe()
			self._provider = provider
			callbacks = getattr(provider, "onUpdate", None)
			if isinstance(callbacks, list):
				callbacks.append(self.callbackUpdate)
				self._subscriptions = callbacks
		try:
			data = provider.getData()
		except (AttributeError, TypeError):
			return False
		if not isinstance(data, dict) or not data:
			return False
		self.callbackUpdate(data)
		return True

	def _unsubscribe(self):
		if self._subscriptions is not None and self.callbackUpdate in self._subscriptions:
			self._subscriptions.remove(self.callbackUpdate)
		self._subscriptions = self._provider = None

	def _refresh(self):
		if not self.__dict__.get("_active") or self.__dict__.get("_closed", True):
			return
		try:
			if self._external():
				return
		except Exception as error:
			print("[HdsOAWeather] provider: %s" % error)
		try:
			self._request()
		except Exception as error:
			# AS1506: Tools/Weatherinfo.py replaced, or deleted at its removal, by a package of another image: the theme shows no weather
			# until the next try; from here the error would stop the interface (this runs from a timer and from the opening of a screen)
			print("[HdsOAWeather] %s: %s" % (type(error).__name__, error))

	def _request(self):
		from Components import HdsVremea
		from Tools.Weatherinfo import Weatherinfo
		if self._client is None:
			self._client = Weatherinfo()
		settings = HdsVremea.setari()
		try:
			city = HdsVremea._oras(settings["oras"]) if settings.get("oras") else HdsVremea.orasImplicit()
		except (TypeError, ValueError):
			city = None
		if not city:
			return
		units = "imperial" if settings.get("unitate") == "F" else "metric"
		search, publish = getattr(self._client, "request_citylist", None), self.callbackUpdate
		if search is None:
			# the class of another image: no search by name, and the forecast may come on its own thread
			from twisted.internet import reactor
			publish = lambda data, error=None: reactor.callFromThread(self.callbackUpdate, data, error)

		def start(name, longitude, latitude):
			self._client.start((name, longitude, latitude), units=units, callback=publish)

		def found(rows, error=None):
			if rows and self.__dict__.get("_active") and not self.__dict__.get("_closed", True):
				try:
					start(*rows[0][:3])
				except Exception as error:
					print("[HdsOAWeather] %s: %s" % (type(error).__name__, error))
		if "cauta" not in city:
			start(city["nume"], city["longitudine"], city["latitudine"])
		elif search is not None:
			search(city["cauta"], "en", found)
		else:
			from Components.HdsImportSurse import Lucrare
			self._search = Lucrare(lambda: [(r["nume"], r["longitudine"], r["latitudine"]) for r in HdsVremea.cautaOrase(city["cauta"])], found)

	def doSuspend(self, suspended):
		if self.__dict__.get("_closed", True):
			return
		self._active = not suspended
		if suspended:
			self._timer.stop()
			if self._client is not None:
				# a Weatherinfo of another image may have no stop(): the screen is only being hidden, nothing may come out of here
				try:
					getattr(self._client, "stop", lambda: None)()
				except Exception as error:
					print("[HdsOAWeather] stop: %s" % error)
			self._unsubscribe()
		else:
			self._refresh()
			self._timer.start(600000)

	def getValid(self):
		return bool(self.data.get("current"))

	def getVal(self, key):
		return self.data.get(key, "")

	def getCurrentVal(self, key, default=""):
		current = self.data.get("current")
		return current.get(key, default) if isinstance(current, dict) else default

	def getKeyforDay(self, key, day, default=""):
		try:
			day = int(day)
		except (ValueError, TypeError):
			return default
		if day == 0:
			return self.getCurrentVal(key, default)
		forecast = self.data.get("forecast") or {}
		if isinstance(forecast, dict):
			row = forecast.get(day - 1, forecast.get(str(day - 1), {})) if day > 0 else {}
		elif isinstance(forecast, (tuple, list)):
			row = forecast[day - 1] if 0 < day <= len(forecast) else {}
		else:
			return default
		return row.get(key, default) if isinstance(row, dict) else default

	def getCity(self):
		return self.getVal("name")

	def getCityAreaCountry(self):
		return self.getCurrentVal("observationPoint", self.getCity())

	def getCityArea(self, default=""):
		parts = str(self.getCityAreaCountry()).split(",")
		return parts[1].strip() if len(parts) > 2 else default

	def getCityCountry(self, default=""):
		parts = str(self.getCityAreaCountry()).split(",")
		return parts[-1].strip() if len(parts) > 1 else default

	CityCountry = getCityCountry
	CityCountryArea = getCityAreaCountry

	def getIsNight(self):
		return self.getCurrentVal("isNight", False) in (True, 1, "True", "true", "1")

	def _quantity(self, key, unit, day=0):
		value = self.getKeyforDay(key, day)
		return "%s%s" % (value, self.getVal(unit)) if value not in (None, "") else ""

	def getTemperature(self):
		return self._quantity("temp", "tempunit")

	def getFeeltemp(self, full=False):
		value = self._quantity("feelsLike", "tempunit")
		return "%s %s" % (self.feelsliketext, value) if full and value and self.feelsliketext else value

	def getHumidity(self, full=False):
		value = self.getCurrentVal("humidity")
		value = "%s%%" % value if value not in (None, "") else ""
		return "%s %s" % (self.humiditytext, value) if full and value and self.humiditytext else value

	def getPrecipitation(self, day, full=False):
		value = self._quantity("precipitation", "precunit", day)
		return "%s %s" % (self.precipitationtext, value) if full and value and self.precipitationtext else value

	def getMaxMinTemp(self, day):
		return " / ".join(v for v in (self.getMinTemp(day), self.getMaxTemp(day)) if v)

	def _windpart(self, day, arrow):
		value = str(self.getKeyforDay("windDirSign" if day == 0 else "domWindDirSign", day))
		parts = value.split()
		return (parts[0] if arrow else parts[-1]) if parts else ""

	def getWindDirArrow(self):
		return self._windpart(0, True)

	def getWindDirShort(self):
		return self._windpart(0, False)

	getWindDirName = getWindDirShort

	def getDomWindDirArrow(self, day):
		return self._windpart(day, True)

	def getDomWindDirShort(self, day):
		return self._windpart(day, False)

	getDomWindDirName = getDomWindDirShort

	def destroy(self):
		if self.__dict__.get("_closed", True):
			return
		self.doSuspend(True)
		self._closed = True
		self._timer.callback.remove(self._refresh)
		Source.destroy(self)


def _getter(key, unit=None):
	def value(self, day=0):
		return self._quantity(key, unit, day) if unit else self.getKeyforDay(key, day)
	return value


# Public names of the same contract, all read real data for the requested period.
for _name, _key, _unit in (
	("WeatherSource", "source", None), ("ObservationTime", "observationTime", None),
	("Sunrise", "sunrise", None), ("Sunset", "sunset", None), ("Moonrise", "moonrise", None),
	("Moonset", "moonset", None), ("RainText", "raintext", None),
	("WindSpeed", "windSpeed", "windunit"), ("WindGusts", "windGusts", "windunit"),
	("WindDir", "windDir", None), ("WindDirSign", "windDirSign", None),
	("UVindex", "uvIndex", None), ("Visibility", "visibility", "visibiliyunit"),
	("Pressure", "pressure", "pressunit"), ("AveragePressure", "pressure", "pressunit"),
	("MaxTemp", "maxTemp", "tempunit"), ("MinTemp", "minTemp", "tempunit"),
	("MaxFeelsLike", "maxFeelsLike", "tempunit"), ("MinFeelsLike", "minFeelsLike", "tempunit"),
	("MaxWindSpeed", "maxWindSpeed", "windunit"), ("MinWindSpeed", "minWindSpeed", "windunit"),
	("DomWindDir", "domWindDir", None), ("DomWindDirSign", "domWindDirSign", None),
	("MaxWindGusts", "maxWindGusts", "windunit"), ("MaxUvIndex", "maxUvIndex", None),
	("MaxVisibility", "maxVisibility", "visibiliyunit"), ("UmbrellaIndex", "umbrellaIndex", None),
	("YahooCode", "yahooCode", None), ("MeteoCode", "meteoCode", None), ("Date", "date", None)):
	setattr(OAWeather, "get" + _name, _getter(_key, _unit))
OAWeather.getWindDirsign = OAWeather.getWindDirSign
