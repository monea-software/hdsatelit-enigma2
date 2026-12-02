# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Teletextul propriu pentru intrarea Tuxtxt cu bytecode incompatibil."""
import os
import sys

hdsTuxtxtCompat = True
hdsPycUltimaEroare = None


def dinEroare(cale, eroare):
	"""Modulul propriu numai dupa refuzul bytecode-ului si cu vizualizatorul disponibil."""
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
		fisier = getattr(eroare, "path", None)
		if not fisier or os.path.basename(fisier) not in ("__init__.pyc", "plugin.pyc", "__init__.pyo", "plugin.pyo"):
			return None
		if os.path.realpath(os.path.dirname(fisier)) != os.path.realpath(cale):
			return None
		if not str(cale).replace("\\", "/").rstrip("/").endswith("/Plugins/Extensions/Tuxtxt"):
			return None
		from enigma import eHdsTeletext, eHdsTeletextWidget
		if eHdsTeletext.getInstance() is None or eHdsTeletextWidget is None:
			return None
		from Screens.HdsTeletext import deschide
		if not callable(deschide):
			return None
		modul = sys.modules[__name__]
		modul.hdsPycUltimaEroare = eroare.motiv if recuperat else None
		print("[HdsTuxtxtCompat] Intrarea originala Python %s nu este disponibila; se foloseste vizualizatorul propriu." % versiune)
		return modul
	except Exception as exc:
		print("[HdsTuxtxtCompat] Vizualizatorul propriu nu este disponibil: %s" % type(exc).__name__)
		return None


def main(session, service=None, **kwargs):
	from Screens.HdsTeletext import deschide
	return deschide(session)


def Plugins(**kwargs):
	from Plugins.Plugin import PluginDescriptor
	descriptor = PluginDescriptor(name=_("Teletext HD Satelit"),
		description=_("Tuxtxt este pentru alt Python. Se folosește teletextul imaginii."),
		where=[PluginDescriptor.WHERE_TELETEXT, PluginDescriptor.WHERE_EXTENSIONSMENU, PluginDescriptor.WHERE_PLUGINMENU],
		fnc=main, needsRestart=False)
	descriptor.hdsAlternativaProprie = True
	descriptor.hdsPycUltimaEroare = hdsPycUltimaEroare
	if hdsPycUltimaEroare:
		descriptor.description = _("Intrarea originală nu a pornit după adaptare. Se folosește teletextul imaginii.") + '\n' + hdsPycUltimaEroare
	return [descriptor]
