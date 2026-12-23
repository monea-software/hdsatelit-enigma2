# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# NextEvent.py: renderer for the upcoming program on the selected channel, with the name required by OE-Alliance themes
# (render="NextEvent", usually with source="ServiceEvent", in the channel list, below the program description). Written from
# scratch by HD Satelit on 24.11.2026 (TODO 24.11 17:35), replacing the file brought on 12.11, which had a non-commercial license
# (see doc/REMOVED-FILES). The theme sees the same behavior: an eLabel with standard attributes and the text Next: 21:30 45 min
#   Program title, and when
#   the guide lacks
# the next program, the text is empty. No exceptions: a source without a service, a service without a guide, radio, streams,
# and an unsuitable source return empty text. Additionally: it also works with the currently running service
# (source="session.CurrentService"). Alternative groups in favorites are resolved by the guide (handleGroup from epgcache.cpp).
import time

from enigma import eEPGCache, eLabel, iServiceInformation

from Components.Renderer.Renderer import Renderer
from Components.VariableText import VariableText

# lookupEvent: type 1 = first program starting after the given moment (i.e., the one after the current program, or the one coming
# after a gap in the guide); moment -1 = now.
_URMATOAREA = 1
_ACUM = -1


def referintaSursei(sursa):
	"""Service reference from source, as string, or "" when source does not have a valid service for the guide."""
	try:
		serviciu = getattr(sursa, "service", None)
		if not serviciu:
			return ""
		if hasattr(serviciu, "toString"):
			# reference (ServiceEvent, channel list); at ServiceEvent info None = unknown service.
			if hasattr(sursa, "info") and getattr(sursa, "info") is None:
				return ""
			return serviciu.toString() or ""
		# running service (session.CurrentService): reference is requested from its info.
		info = serviciu.info() if callable(getattr(serviciu, "info", None)) else None
		if info is None:
			return ""
		return info.getInfoString(iServiceInformation.sServiceref) or ""
	except Exception:
		return ""


def textUrmatoare(inceput, durata, titlu):
	"""The two rows for the next program or "" when something is missing (title, time, or duration)."""
	titlu = (titlu or "").strip()
	if not titlu or inceput is None or durata is None:
		return ""
	try:
		ora = time.strftime("%H:%M", time.localtime(int(inceput)))
		minute = max(0, int(durata)) // 60
	except (TypeError, ValueError, OverflowError, OSError):
		return ""
	return "%s %s  %d min\n%s" % (_("It follows:"), ora, minute, titlu)


def urmatoareaDinGhid(ref):
	"""(start, duration, title) for the program after the current one, or None."""
	if not ref:
		return None
	try:
		gasite = eEPGCache.getInstance().lookupEvent(["BDT", (ref, _URMATOAREA, _ACUM)])
	except Exception:
		return None
	for rand in gasite or ():
		if rand and len(rand) >= 3:
			return rand[0], rand[1], rand[2]
	return None


class NextEvent(Renderer, VariableText):
	GUI_WIDGET = eLabel

	def __init__(self):
		Renderer.__init__(self)
		VariableText.__init__(self)

	def changed(self, what):
		if what and what[0] == self.CHANGED_CLEAR:
			self.text = ""
			return
		gasita = urmatoareaDinGhid(referintaSursei(self.source))
		self.text = textUrmatoare(*gasita) if gasita else ""
