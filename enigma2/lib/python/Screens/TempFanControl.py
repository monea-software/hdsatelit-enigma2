# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# TempFanControl.py: ecranul „Ventilatorul”: temperatura placii, turatia si purtarea ventilatorului. Cod propriu, scris de
# la zero (0.8.0, RW1).
#
# Shared state comes from Components/HdsVentilator.py. Default keeps the current driver values;
# pe modelele care au de unde, si „Turație maximă” sau „Pornit mereu”, salvate si scrise la VERDE. Valorile se citesc din
# nou la 3 secunde cat e deschis ecranul. Components/FanControl.py (nucleul) nu se mai importa de aici.
#
# Numele „TempFanControl” are panoul gata in skin-ul HDSatelit (HDSatelit/skin.xml): lista „config” in stanga, randurile
# SensorFanText0-9 si SensorTempText0-5 in dreapta, fiecare ascuns cand nu e folosit (conditional=).
# In web: /fan (Plugins/Extensions/HdsWebControl/ventilator_web.py), cu aceleasi alegeri.

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import getConfigListEntry
from Components.Sources.StaticText import StaticText
from Components import HdsVentilator as V

RANDURI_VENTILATOR = 10
RANDURI_TEMPERATURA = 6
REIMPROSPATARE_MS = 3000


def randuriVentilator(s):
	"""Textele din dreapta, sus: ce face ventilatorul acum (din stare(), fara scrieri)."""
	if s.get("eroare"):
		return [_("Eroare la citirea ventilatorului:"), s["eroare"]]
	if s.get("incarcare"):
		return [_("Se citește ventilatorul...")]
	if not s["are"]:
		return [_("Niciun ventilator detectat pe acest receptor."), _("Nimic de reglat aici.")]
	rez = []
	if s["mod"] == "auto":
		rez.append(_("Driver settings are kept."))
		rez.append(_("Temperature control is not verified."))
	else:
		rez.append(dict(s["alegeri"]).get(s["mod"], s["mod"]))
	if s["turatie"] is not None:
		rez.append(_("Turație curentă: %d RPM") % s["turatie"])
	elif s.get("turatie_neconfirmata"):
		rez.append(_("The driver reports 0 RPM; the fan speed is not confirmed."))
	d = s.get("driver") or {}
	if "pwm" in d:
		rez.append("PWM: %s" % d["pwm"])
	if "vlt" in d:
		rez.append(_("Tensiune: %s") % d["vlt"])
	if s["familie"] == "vu":
		vu = s.get("vu") or {}
		if vu.get("standby_fan_off") == "1":
			rez.append(_("În standby ventilatorul se oprește."))
	return rez


def randuriTemperatura(s):
	if s.get("incarcare"):
		return []
	if not s["temperaturi"]:
		return [_("Temperatura nu se poate citi pe acest receptor.")] if s["are"] else []
	return ["%s: %d °C" % (nume, grade) for nume, grade in s["temperaturi"]]


class TempFanControl(Screen, ConfigListScreen):
	def __init__(self, session):
		Screen.__init__(self, session)
		ConfigListScreen.__init__(self, [], session=session)
		self.setTitle(_("Ventilatorul"))
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		for i in range(RANDURI_VENTILATOR):
			self["SensorFanText%d" % i] = StaticText("")
		for i in range(RANDURI_TEMPERATURA):
			self["SensorTempText%d" % i] = StaticText("")

		V.initConfig()
		self._cfg = V._cfg()
		self._initial = self._cfg.mod.value
		self._inchis = False
		self._salvare = False

		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"cancel": self.anuleaza,
			"red": self.anuleaza,
			"green": self.salveaza,
			"ok": self.salveaza,
		}, -2)

		from enigma import eTimer
		self._ceas = eTimer()
		self._ceas.callback.append(self.citeste)
		self.onShown.append(self.citeste)
		self.onClose.append(self._inchide)
		V.asculta(self.citeste)

	def _inchide(self):
		self._inchis = True
		self._ceas.stop()
		V.nuMaiAsculta(self.citeste)

	def citeste(self):
		if self._inchis:
			return
		try:
			s = V.stare()
			lista = [getConfigListEntry(_("Ventilatorul"), self._cfg.mod)] if len(s["alegeri"]) > 1 else []
			if bool(lista) != bool(self["config"].list):
				self["config"].list = lista
			sus, jos = randuriVentilator(s), randuriTemperatura(s)
		except Exception as eroare:
			sus, jos = [_("Eroare la citirea ventilatorului:"), str(eroare)], []
		for i in range(RANDURI_VENTILATOR):
			self["SensorFanText%d" % i].setText(sus[i] if i < len(sus) else "")
		for i in range(RANDURI_TEMPERATURA):
			self["SensorTempText%d" % i].setText(jos[i] if i < len(jos) else "")
		self._ceas.start(REIMPROSPATARE_MS, True)

	def salveaza(self):
		if self._salvare:
			return
		try:
			self._salvare = V.seteazaFundal(self._cfg.mod.value, self._salvat, self._cfg)
		except Exception as eroare:
			self._salvat(False, eroare)

	def _salvat(self, bun, eroare):
		self._salvare = False
		if self._inchis:
			return
		if eroare:
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, str(eroare), type=MessageBox.TYPE_ERROR)
			return
		if bun:
			self.close(True)

	def anuleaza(self):
		if not self._salvare:
			self._cfg.mod.value = self._initial
		self.close(False)
