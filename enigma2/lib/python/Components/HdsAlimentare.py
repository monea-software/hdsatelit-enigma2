# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAlimentare.py: logic of the Menu > Standby and restart group, same for the TV and for the /power web
# page (HdsWebControl/alimentare_web.py).
#
# - Sleep timer (Screens/SleepTimerEdit.py): config.SleepTimer.action and ask settings (SleepTimer.py)
#   and defaulttime (here, initConfig: previously done at screen import, so it didn't exist until first
#   opening); start (porneste: minutes remain next time's proposal, action and ask are saved, then
#   nav.SleepTimer.setSleepTime), stop (opreste: nav.SleepTimer.clear), remaining minutes and minutes
#   until end of current broadcast or movie (minuteCanal, screen blue key). Code is that of the screen, moved
#   here; screen calls it, so it behaves the same.
# - Standby, reboots and shutdown (deschide): same screen as menu entry (Screens/Standby.py: Standby,
#   TryQuitMainloop with same number as in data/menu.xml), opened after `dupa_ms` milliseconds, so web request response
#   can leave first. TryQuitMainloop asks TV when a recording is in progress or starts in less than 6 minutes or when
#   something is working in background (Components/HdsModSigur.repornireCuIntrebare says it beforehand).
# - stareReceptor: standby, recordings, next recording, background tasks, for the web page.
#
# The file imports nothing from enigma2 at load: PC tests provide the session, navigation, and config.

import time

# ce -> (entryID from data/menu.xml, number given to TryQuitMainloop; None = Standby screen). Starting other images
# (return_to_flash) is not here: image choice and reboot into it are in Components/HdsPornireMultipla.py.
ACTIUNI = (
	("standby", "standby", None),
	("interfata", "restart_enigma", 3),
	("receptor", "restart", 2),
	("oprire", "deep_standby", 1),
)
CHEI = tuple(a[0] for a in ACTIUNI)
MINUTE_IMPLICITE = 30
DURATE_UZUALE = (30, 60, 90)
# at least one minute from web: 0 minutes would shut down receiver immediately, without confirmation (immediate shutdown has its own card)
MINUTE_MINIM_WEB = 1
INREGISTRARE_CURAND_S = 360

_ceas = {}
_dupaInregistrare = {}


def oprireDupaInregistrareActiva():
	return bool(_dupaInregistrare)


def anuleazaOprireaDupaInregistrare():
	"""Command belongs to current session; it is not a preference saved on reboot."""
	veche = dict(_dupaInregistrare)
	_dupaInregistrare.clear()
	if veche.get("ceas") is not None:
		veche["ceas"].stop()
	nav, eveniment = veche.get("nav"), veche.get("eveniment")
	if nav is not None and eveniment in nav.record_event:
		nav.record_event.remove(eveniment)
	return bool(veche)


def opresteDupaInregistrare(sesiune, Standby=None, fabrica_ceas=None, evenimente=None):
	"""Full shutdown after last recording, common to remote control and web page."""
	if sesiune is None or not sesiune.nav.getRecordings():
		return False
	anuleazaOprireaDupaInregistrare()
	if Standby is None:
		from Screens import Standby
	if fabrica_ceas is None:
		from enigma import eTimer as fabrica_ceas
	if evenimente is None:
		from enigma import iRecordableService as evenimente
	nav = sesiune.nav
	semn = object()
	t = fabrica_ceas()

	def verifica():
		if _dupaInregistrare.get("semn") is not semn:
			return
		if getattr(Standby, "iesireCeruta", None) is not None:
			anuleazaOprireaDupaInregistrare()
			return
		if nav.getRecordings():
			return
		if getattr(Standby, "inTryQuitMainloop", False):
			return
		urm = nav.RecordTimer.getNextRecordingTime()
		if urm and urm > 0 and urm - time.time() < INREGISTRARE_CURAND_S:
			return
		anuleazaOprireaDupaInregistrare()
		sesiune.open(Standby.TryQuitMainloop, 1)

	def eveniment(serviciu, cod):
		# Navigation list can be updated after evEnd. Reading is
		# done at next loop step, never from inside the event.
		if cod in (evenimente.evEnd, evenimente.evStart) and _dupaInregistrare.get("semn") is semn:
			t.start(1000, False)

	_dupaInregistrare.update(semn=semn, nav=nav, ceas=t, eveniment=eveniment)
	try:
		_dupaInregistrare["legatura"] = t.timeout.connect(verifica)
	except AttributeError:
		t.callback.append(verifica)
	nav.record_event.append(eveniment)
	t.start(1000, False)
	return True


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _log(text):
	print("[HdsAlimentare] %s" % text)


def entryID(ce):
	for cheie, intrare, _numar in ACTIUNI:
		if cheie == ce:
			return intrare
	return None


def numar(ce):
	"""Number given to TryQuitMainloop for `ce`; None for standby. KeyError for unknown action."""
	for cheie, _intrare, n in ACTIUNI:
		if cheie == ce:
			return n
	raise KeyError(ce)


# ------------------------------------------------------------------ scheduled shutdown

def initConfig(config=None):
	"""config.SleepTimer with defaulttime (proposed minutes, default 30), done once. action and ask are done by
	SleepTimer.py (imported by Navigation at boot)."""
	if config is None:
		from Components.config import config
	from Components.config import ConfigInteger
	if "SleepTimer" not in config.dict():
		import SleepTimer  # noqa: F401  (does config.SleepTimer.action and ask)
	if "defaulttime" not in config.SleepTimer.dict():
		config.SleepTimer.defaulttime = ConfigInteger(default=MINUTE_IMPLICITE)
	return config.SleepTimer


def textActiune(valoare, SystemInfo=None):
	"""Action text as on screen green button: Deep Standby / Shutdown / Standby."""
	if valoare == "shutdown":
		if SystemInfo is None:
			from Components.SystemInfo import SystemInfo
		if SystemInfo.get("DeepstandbySupport"):
			return _t("Deep Standby")
		return _t("Shutdown")
	if valoare == "standby":
		return _t("Standby")
	return str(valoare)


def alegeriActiune(config=None, SystemInfo=None):
	"""[[value, text]] from config.SleepTimer.action choices, with screen texts."""
	c = initConfig(config)
	return [[str(v), textActiune(v, SystemInfo)] for v in c.action.choices]


def limiteMinute(config=None):
	"""(minimum, maximum) for minutes from web: limits of config.SleepTimer.defaulttime, at least MINUTE_MINIM_WEB."""
	c = initConfig(config)
	minim, maxim = c.defaulttime.limits[0]
	return max(MINUTE_MINIM_WEB, int(minim)), int(maxim)


def minuteValide(valoare, config=None):
	"""Same full and positive duration on TV and web page."""
	text = str(valoare)
	if not (0 < len(text) <= 12 and all(ch in "0123456789" for ch in text)):
		return None
	minute = int(text)
	minim, maxim = limiteMinute(config)
	return minute if minim <= minute <= maxim else None


def stareSomn(nav, config=None):
	"""Sleep timer status: active, remaining minutes (like screen: getCurrentSleepTime), shutdown time, action,
	ask and proposed minutes."""
	c = initConfig(config)
	st = nav.SleepTimer
	activ = bool(st.isActive())
	rez = {
		"activ": activ,
		"minute": int(st.getCurrentSleepTime()) if activ else None,
		"ora": None,
		"actiune": str(c.action.value),
		"intreaba": bool(c.ask.value),
		"minute_propuse": int(c.defaulttime.value),
	}
	lista = getattr(st, "timer_list", None) or []
	if activ and lista:
		rez["ora"] = int(lista[0].begin)
	return rez


def porneste(nav, minute, config=None):
	"""Like OK on screen with Enable timer: minutes remain next time's proposal, action and ask are
	saved, timer starts from zero."""
	minute = minuteValide(minute, config)
	if minute is None:
		raise ValueError(_t("Durata opririi nu este validă."))
	c = initConfig(config)
	c.defaulttime.setValue(minute)
	c.defaulttime.save()
	c.action.save()
	c.ask.save()
	nav.SleepTimer.setSleepTime(minute)


def opreste(nav):
	"""Like OK on screen with Disable timer."""
	nav.SleepTimer.clear()


def minuteCanal(nav, epg=None, acum=None):
	"""Screen blue key (Use time of currently running service): minutes until end of current movie or
	broadcast, plus 2; None when it cannot be determined."""
	remaining = None
	ref = nav.getCurrentlyPlayingServiceReference()
	if ref:
		path = ref.getPath()
		if path:  # film
			service = nav.getCurrentService()
			seek = service and service.seek()
			if seek:
				length = seek.getLength()
				position = seek.getPlayPosition()
				if length and position and length[0] == 0 and position[0] == 0:
					remaining = length[1] - position[1]
					if remaining > 0 and position[1] >= 0:
						remaining = remaining // 90000
					else:
						remaining = None
		else:  # DVB
			if epg is None:
				from enigma import eEPGCache
				epg = eEPGCache.getInstance()
			event = epg.lookupEventTime(ref, -1, 0)
			if event:
				now = int(time.time() if acum is None else acum)
				start = event.getBeginTime()
				duration = event.getDuration()
				end = start + duration
				if duration > 0 and start <= now < end:
					remaining = end - now
	if remaining is not None and remaining > 0:
		return (remaining // 60) + 2
	return None


# ------------------------------------------------------------------ standby, restarts, shutdown

def programeaza(functie, dupa_ms, fabrica_ceas=None, nume="t"):
	"""function() on enigma2 thread after `dupa_ms` milliseconds (eTimer kept here, otherwise it would disappear before)."""
	if fabrica_ceas is None:
		from enigma import eTimer as fabrica_ceas
	t = fabrica_ceas()
	try:
		_ceas[nume + "_legatura"] = t.timeout.connect(functie)
	except AttributeError:
		t.callback.append(functie)
	t.start(int(dupa_ms), True)
	_ceas[nume] = t
	return t


def deschide(sesiune, ce, dupa_ms=0, Standby=None, fabrica_ceas=None):
	"""Screen of `ce` entry on TV, as from menu: Standby (only if not already in standby) or
	TryQuitMainloop(number). With `dupa_ms` it opens after that many milliseconds. False without session."""
	n = numar(ce)
	if sesiune is None:
		return False

	def acum():
		try:
			S = Standby
			if S is None:
				from Screens import Standby as S
			if n is None:
				if S.inStandby is None:
					sesiune.open(S.Standby)
			else:
				sesiune.open(S.TryQuitMainloop, n)
		except Exception as e:
			_log("%s: %r" % (ce, e))

	if dupa_ms <= 0:
		acum()
	else:
		# a clock on action: a second action in the 1.5 s does not lose the first
		programeaza(acum, dupa_ms, fabrica_ceas, nume="deschide-" + ce)
	return True


def vaIntreba(sesiune):
	"""True when TryQuitMainloop will ask on TV (same rule as screen, from HdsModSigur)."""
	if sesiune is None:
		return False
	from Components.HdsModSigur import repornireCuIntrebare
	return bool(repornireCuIntrebare(sesiune))


def stareReceptor(sesiune, Standby=None, job_manager=None):
	"""{standby, intrebare_pe_tv, inregistrari, urmatoarea (time, 0 = none), curand, lucrari, va_intreba}."""
	if Standby is None:
		from Screens import Standby
	rez = {"standby": Standby.inStandby is not None, "intrebare_pe_tv": bool(getattr(Standby, "inTryQuitMainloop", False)),
		"inregistrari": 0, "urmatoarea": 0, "curand": False, "lucrari": 0, "va_intreba": False,
		"oprire_dupa_inregistrare": oprireDupaInregistrareActiva()}
	nav = getattr(sesiune, "nav", None)
	if nav is not None:
		try:
			rez["inregistrari"] = len(nav.getRecordings() or [])
		except Exception as e:
			_log("inregistrarile: %r" % e)
		try:
			urm = nav.RecordTimer.getNextRecordingTime()
			if urm and urm > 0:
				rez["urmatoarea"] = int(urm)
				rez["curand"] = urm - time.time() < INREGISTRARE_CURAND_S
		except Exception as e:
			_log("urmatoarea inregistrare: %r" % e)
	try:
		if job_manager is None:
			from Components.Task import job_manager
		rez["lucrari"] = len(job_manager.getPendingJobs())
	except Exception as e:
		_log("lucrarile: %r" % e)
	rez["va_intreba"] = vaIntreba(sesiune)
	return rez
