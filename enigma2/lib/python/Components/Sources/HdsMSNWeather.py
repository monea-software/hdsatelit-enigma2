# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Contractul meteo vechi al temelor, adaptat la sursa meteo proprie."""
import os
import sys
# TEH0212B: sursa imaginii, nu numele vechi (pachetul OAWeather il scrie peste cu sursa lui, care importa pluginul la
# incarcare; un plugin stricat ar opri interfata la pornire, din SessionGlobals)
from Components.Sources.HdsOAWeather import OAWeather


class MSNWeather(OAWeather):
	@staticmethod
	def _day(key):
		try:
			value = int(key)
			return max(0, value)
		except (TypeError, ValueError):
			return 0

	def _external(self):
		module = sys.modules.get("Components.WeatherMSN")
		provider = getattr(module, "weathermsn", None) if module else None
		weather = getattr(provider, "weatherData", None)
		items = getattr(weather, "weatherItems", None)
		if not isinstance(items, dict):
			return False
		if provider is not self._provider:
			self._unsubscribe()
			self._provider = provider
			callbacks = getattr(provider, "callbacksAllIconsDownloaded", None)
			if isinstance(callbacks, list):
				callbacks.append(self.callbackAllIconsDownloaded)
				self._subscriptions = callbacks
		unit = "°" + str(getattr(weather, "degreetype", "C"))
		data = dict(name=getattr(weather, "city", ""), tempunit=unit, current={}, forecast={})
		for key, item in items.items():
			try:
				day = int(key)
			except (ValueError, TypeError):
				continue
			row = {target: getattr(item, name, "") for target, name in (
				("temp", "temperature"), ("maxTemp", "high"), ("minTemp", "low"),
				("feelsLike", "feelslike"), ("observationPoint", "observationpoint"),
				("observationTime", "observationtime"), ("day", "day"), ("shortDay", "shortday"),
				("date", "date"), ("winddisplay", "winddisplay"), ("iconFilename", "iconFilename"),
				("yahooCode", "code"))}
			row['humidity'] = str(getattr(item, 'humidity', '')).rstrip('% ')
			row['text'] = getattr(item, "skytext" if day < 0 else "skytextday", "")
			if day < 0:
				data["current"] = row
			elif day > 0:
				data["forecast"][day - 1] = row
		self.callbackUpdate(data)
		return bool(data["current"])

	def _unsubscribe(self):
		if self._subscriptions is not None and self.callbackAllIconsDownloaded in self._subscriptions:
			self._subscriptions.remove(self.callbackAllIconsDownloaded)
		self._subscriptions = self._provider = None

	def callbackAllIconsDownloaded(self, *args):
		if self.__dict__.get("_active") and not self.__dict__.get("_closed", True):
			self._external()

	def getObservationPoint(self):
		return self.getCityAreaCountry()

	def getTemperature_Heigh(self, key):
		return self.getMaxTemp(self._day(key))

	def getTemperature_Low(self, key):
		return self.getMinTemp(self._day(key))

	def getTemperature_Heigh_Low(self, key):
		return self.getMaxMinTemp(self._day(key))

	def getTemperature_Text(self, key):
		return self.getKeyforDay("text", self._day(key))

	def getTemperature_Current(self):
		return self.getTemperature()

	def getFeelslike(self):
		return self.getFeeltemp()

	def getWinddisplay(self):
		return self.getCurrentVal("winddisplay") or self.getWindSpeed()

	def getWeekday(self, key, short=False):
		return self.getKeyforDay("shortDay" if short else "day", self._day(key))

	def getDate(self, key):
		return self.getKeyforDay("date", self._day(key))

	def getCode(self, key):
		return self.getYahooCode(self._day(key))

	def getWeatherIconFilename(self, key):
		day = self._day(key)
		filename = self.getKeyforDay("iconFilename", day)
		if filename and os.path.isfile(filename):
			return filename
		# Sursa de rezerva foloseste convertorul imaginii, chiar daca tema detine numele vechi.
		from Components.Converter.HdsConvertoareStraine import MSNWeather as Converter
		conv = Converter("weathericon,%s" % ("current" if day == 0 else "day%d" % day))
		conv.source = self
		return conv._ownIconFilename()
