# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Date din ghid pentru componentele temelor, fara citirea sau executarea pluginurilor."""
import time


def referinta(sursa):
	try:
		nav = getattr(sursa, "navcore", None)
		ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else getattr(sursa, "service", None)
		if ref is None:
			ref = getattr(sursa, "serviceRef", None)
		if hasattr(ref, "toString"):
			return ref.toString()
		if ref is not None:
			from enigma import iServiceInformation
			info = ref.info()
			return info.getInfoString(iServiceInformation.sServiceref) if info else ""
		text = getattr(sursa, "text", "")
		return text if isinstance(text, str) and text.count(":") >= 10 else ""
	except (AttributeError, TypeError, RuntimeError):
		return ""


def seara(sursa, acum=None):
	"""Evenimentul real care cuprinde ora de seara configurata; None intr-un gol al ghidului."""
	ref = referinta(sursa)
	if not ref:
		return None
	ora, minut = 20, 15
	try:
		from Components.config import config
		h, m = config.epgselection.grid.primetime.value
		if isinstance(h, int) and isinstance(m, int) and 0 <= h < 24 and 0 <= m < 60:
			ora, minut = h, m
	except (AttributeError, TypeError, ValueError):
		pass
	data = time.localtime(time.time() if acum is None else acum)
	cerut = int(time.mktime((data.tm_year, data.tm_mon, data.tm_mday, ora, minut, 0, -1, -1, -1)))
	try:
		from enigma import eEPGCache, eServiceReference
		event = eEPGCache.getInstance().lookupEventTime(eServiceReference(ref), cerut, 0)
		if event is None:
			return None
		inceput, durata, titlu = event.getBeginTime(), event.getDuration(), event.getEventName()
		if durata > 0 and inceput <= cerut < inceput + durata and titlu:
			return inceput, durata, titlu
	except (AttributeError, TypeError, ValueError, RuntimeError):
		pass
	return None


def textSeara(sursa, durata=False):
	event = seara(sursa)
	if event is None:
		return ""
	inceput, secunde, titlu = event
	text = "%s %s" % (time.strftime("%H:%M", time.localtime(inceput)), titlu)
	return "%s (%d min)" % (text, secunde // 60) if durata else text
