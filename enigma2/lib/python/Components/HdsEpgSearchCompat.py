# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Cautarea proprie ramane disponibila cand intrarea externa este pentru alt Python."""
import os
import sys

hdsEpgSearchCompat = True
hdsPycUltimaEroare = None


def dinEroare(cale, eroare):
	try:
		from Components.HdsAltPython import AltPython, ACUM, textVersiune
		recuperat = False
		if isinstance(eroare, AltPython):
			versiune = eroare.hdsAltPython
		else:
			from Components.HdsPycCompat import OriginalNedisponibil
			if not isinstance(eroare, OriginalNedisponibil):
				return None
			versiune, recuperat = eroare.versiune, True
		if versiune == textVersiune(ACUM):
			return None
		fisier = getattr(eroare, 'path', None)
		if not fisier or os.path.basename(fisier) not in ('__init__.pyc', 'plugin.pyc', '__init__.pyo', 'plugin.pyo'):
			return None
		if os.path.realpath(os.path.dirname(fisier)) != os.path.realpath(cale) or \
				not str(cale).replace('\\', '/').rstrip('/').endswith('/Plugins/Extensions/EPGSearch'):
			return None
		from enigma import eEPGCache
		from Screens.HdsCautaGhid import HdsCautaGhid
		if eEPGCache.getInstance() is None or not callable(HdsCautaGhid):
			return None
		modul = sys.modules[__name__]
		modul.hdsPycUltimaEroare = eroare.motiv if recuperat else None
		print('[HdsEpgSearchCompat] Intrarea originala Python %s nu este disponibila; se foloseste cautarea proprie.' % versiune)
		return modul
	except Exception as exc:
		print('[HdsEpgSearchCompat] Cautarea proprie nu este disponibila: %s' % type(exc).__name__)
		return None


def main(session, *args, **kwargs):
	from Screens.HdsCautaGhid import HdsCautaGhid
	text = kwargs.get('eventName')
	if not isinstance(text, str) or not text.strip():
		try:
			serviciu = session.nav.getCurrentService()
			eveniment = serviciu.info().getEvent(0) if serviciu is not None else None
			text = eveniment.getEventName() if eveniment is not None else None
		except Exception:
			text = None
	return session.open(HdsCautaGhid, text=text)


def Plugins(**kwargs):
	from Plugins.Plugin import PluginDescriptor
	descriptor = PluginDescriptor(name=_("Caută în ghid HD Satelit"),
		description=_("EPGSearch este pentru alt Python. Se folosește căutarea imaginii."),
		where=[PluginDescriptor.WHERE_EVENTINFO, PluginDescriptor.WHERE_EXTENSIONSMENU, PluginDescriptor.WHERE_PLUGINMENU],
		fnc=main, needsRestart=False)
	descriptor.hdsAlternativaProprie = True
	descriptor.hdsPycUltimaEroare = hdsPycUltimaEroare
	if hdsPycUltimaEroare:
		descriptor.description = _("Intrarea originală nu a pornit după adaptare. Se folosește căutarea imaginii.") + '\n' + hdsPycUltimaEroare
	return [descriptor]
