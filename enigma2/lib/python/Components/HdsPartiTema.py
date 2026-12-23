# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPartiTema.py: a third-party skin with optional parts (allScreens/ folder, with previews in preview/preview_skin_*.png) receives
# only the settings plugin it is written for: AtileHD (enigma2-plugin-extensions-atilehd, GPL-2.0, from OE-Alliance Enigma2,
# recipe in external feed, ATL agent). 0.7.6, NCP, TODO 15.11 10:27 (NCH).
#
# Why: Nacht 7.0 skin (223310, 639656, 357083 reports) keeps the 'ncht' logo, bar weather and poster only in its optional parts. The user
# chooses them with the skin settings plugin, which links the chosen files in <skin>/mySkin (mySkin -> mySkin_off); the image already reads
# <skin>/mySkin/skin_*.xml (skin.partiTema, from 0.7.4). Without the plugin, the user had nowhere to choose, so neither logo nor weather. From NCH
# (same batch) the skin screens remain as they are even without parts; hence, the choice of parts exists on the receiver without doing anything.
#
# When: after the interface has run for PROBA_S seconds with the skin (Plugins/SystemPlugins/SkinSelector/plugin.py, _successfulBoot), so both
# when the skin is chosen from the web page (/skin), and when the user had it before the update. How: queue in Components/HdsModuleLipsa.py
# (cerePachet: only from HD Satelit feed, one attempt per session, missing package from feed remembered for one day, no opkg update at every
# boot), silently. After installation, the plugin enters the lists without rebooting, and the user finds out once, on the skin, where to choose
# the parts (Menu > Setup > System and devices > Setup - <skin>; AtileHD puts its entry there by itself, with menu id "system").
#
# What it does NOT do (1f rule): it does not make a second choice of parts in Skins or on the web page and does not write mySkin itself.
# The skin plugin has the author's previews and switches; two places for the same thing would be harder for the user. Skins that bring their
# own plugin (Nacht 8.x: skin_styles/ and NachtTool in the same archive) do not have allScreens/, so they receive nothing
# from here. It imports nothing from enigma at load (PC tests); ROOT puts a folder in front of system paths, only for tests. Does not throw.
import json
import os

RADACINA = ""
PACHET = "enigma2-plugin-extensions-atilehd"
DOSAR_PLUGIN = "/usr/lib/enigma2/python/Plugins/Extensions/AtileHD"
DOSAR_SKINURI = "/usr/share/enigma2"
DOSAR_PARTI = "allScreens"
SKIN_IMAGINE = "HDSatelit/skin.xml"
# skins that it had already announced (once per skin, and after reboot)
ANUNTATE_FISIER = "/etc/enigma2/hds-parti-tema.json"
DURATA_MESAJ_MS = 15000
RESTART_ID = "hds-parti-tema-restart"


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsPartiTema] %s" % text)


def intreabaRestart():
	"""Queue one question, even when a skin plugin requests several reloads."""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		if Notifications.isPendingOrVisibleNotificationID(RESTART_ID):
			return False
		Notifications.AddNotificationWithIDCallback(_raspunsRestart, RESTART_ID, MessageBox,
			_("The skin changes will be visible after restarting the interface. Restart now?"),
			type=MessageBox.TYPE_YESNO, timeout=-1, default=False)
		return True
	except Exception as eroare:
		_jurnal("restart question: %r" % (eroare,))
		return False


def _raspunsRestart(da):
	if da is not True:
		return
	# Use the normal exit path, including its recording and installation checks.
	from Tools import Notifications
	from Screens.Standby import TryQuitMainloop, QUIT_RESTART
	Notifications.AddNotification(TryQuitMainloop, QUIT_RESTART)


def _c(cale):
	return RADACINA + cale if RADACINA else cale


def numeTema(valoare):
	"""skin folder from config.skin.primary_skin ("Nacht/skin.xml" -> "Nacht"); None for image skin and strange values"""
	valoare = valoare or ""
	if not valoare.endswith("/skin.xml") or valoare == SKIN_IMAGINE:
		return None
	nume = valoare[:-len("/skin.xml")]
	if not nume or "/" in nume or "\\" in nume or nume.startswith("."):
		return None
	return nume


def areParti(dosar_tema):
	"""skin has optional parts in the form of the AtileHD plugin: allScreens/skin_*.xml, or allScreens/<part>/<part>_*.xml"""
	dosar = os.path.join(dosar_tema, DOSAR_PARTI)
	try:
		intrari = os.listdir(dosar)
	except OSError:
		return False
	for n in intrari:
		cale = os.path.join(dosar, n)
		if n.endswith(".xml") and os.path.isfile(cale):
			return True
		if os.path.isdir(cale):
			try:
				if any(x.endswith(".xml") for x in os.listdir(cale)):
					return True
			except OSError:
				pass
	return False


def pluginInstalat():
	d = _c(DOSAR_PLUGIN)
	return os.path.isfile(os.path.join(d, "plugin.py")) or os.path.isfile(os.path.join(d, "plugin.pyc"))


def deCerut(valoare):
	"""skin name when the settings plugin must be requested (foreign skin with allScreens, missing plugin), otherwise None"""
	nume = numeTema(valoare)
	if nume is None or pluginInstalat():
		return None
	return nume if areParti(os.path.join(_c(DOSAR_SKINURI), nume)) else None


def _citesteAnuntate():
	try:
		with open(_c(ANUNTATE_FISIER), encoding="utf-8") as f:
			d = json.load(f)
		return [x for x in d.get("anuntate", []) if isinstance(x, str)] if isinstance(d, dict) else []
	except (OSError, ValueError):
		return []


def _scrieAnuntate(lista):
	cale = _c(ANUNTATE_FISIER)
	try:
		with open(cale + ".nou", "w", encoding="utf-8") as f:
			json.dump({"anuntate": lista[-50:]}, f, ensure_ascii=False)
		os.replace(cale + ".nou", cale)
	except OSError as e:
		_jurnal("%s: %s" % (cale, e))


def textGata(nume):
	# menu entry with plugin text ("Setup - %s"), translated as in the menu
	return _t("Tema %s are părți la alegere, de pildă sigla și vremea pe bară. Le alegi din Meniu > Setări > Sistem și dispozitive > %s.") % (
		nume, _t("Setup - %s") % nume)


def activeazaPlugin(session, plugins=None):
	"""plugin installed now enters the lists (and menu) without interface reboot"""
	try:
		if plugins is None:
			from Components.PluginComponent import plugins
		cai = [c for c in getattr(plugins, "amanateToate", {}) if (c or "").rstrip("/").endswith("/Extensions/AtileHD")]
		if cai and hasattr(plugins, "activeazaAcum"):
			return plugins.activeazaAcum(cai, session)
	except Exception as e:
		_jurnal("pornirea pluginului: %r" % (e,))
	return []


def _mesaj(session, text):
	"""True only when the message has been shown"""
	if session is None:
		return False
	try:
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(session, text, "", DURATA_MESAJ_MS)
		return True
	except Exception as e:
		_jurnal("mesaj: %r" % (e,))
		return False


def _sesiune(session=None):
	if session is not None:
		return session
	try:
		from Components import HdsModuleLipsa
		return HdsModuleLipsa._stare.get("sesiune")
	except Exception:
		return None


def anunta(nume, session=None):
	"""once per skin: where parts are chosen; remembered only after the message has been shown (no session: next time)"""
	anuntate = _citesteAnuntate()
	if nume in anuntate:
		return False
	if not _mesaj(_sesiune(session), textGata(nume)):
		return False
	anuntate.append(nume)
	_scrieAnuntate(anuntate)
	return True


def dupaInstalare(nume, reusit, session=None, plugins=None):
	"""end of installation (from HdsModuleLipsa): plugin started now and message, once per skin; failed: log only
	(skin works without parts; retried at a future boot)"""
	if not reusit:
		_jurnal("pluginul de setari pentru %s nu s-a instalat; tema merge fara parti" % nume)
		return
	session = _sesiune(session)
	activeazaPlugin(session, plugins)
	anunta(nume, session)


# AS140 (0.8.0): foreign skin requesting session.OAWeather source or OAWeather converters (MERCUS-FHD, Vu+ Uno 4K, 23.11.2026): without
# the OAWeather plugin its screens fell back to the fallback layout ("mixed style"). The plugin is in the external feed; it comes by
# itself, silently, through the same queue; its source appears at the next interface boot.
PACHET_VREME = "enigma2-plugin-extensions-oaweather"
DOSAR_VREME = "/usr/lib/enigma2/python/Plugins/Extensions/OAWeather"
SEMN_VREME = b"OAWeather"
MAX_XML_VREME = 8 * 1024 * 1024


def cereVremea(dosar_tema):
	""".xml files in the skin root (and mySkin/) mention OAWeather"""
	for sub in ("", "mySkin"):
		d = os.path.join(dosar_tema, sub)
		try:
			nume = sorted(os.listdir(d))
		except OSError:
			continue
		for n in nume:
			cale = os.path.join(d, n)
			if not n.endswith(".xml") or not os.path.isfile(cale):
				continue
			try:
				if os.path.getsize(cale) > MAX_XML_VREME:
					continue
				with open(cale, "rb") as f:
					if SEMN_VREME in f.read():
						return True
			except (IOError, OSError):
				continue
	return False


def vremeaInstalata():
	d = _c(DOSAR_VREME)
	return os.path.isfile(os.path.join(d, "plugin.py")) or os.path.isfile(os.path.join(d, "plugin.pyc"))


def dupaPornireVremea(valoare, M=None):
	"""skin started well: OAWeather plugin queued, if the skin requests it and it is missing. Returns the requested package or None."""
	try:
		nume = numeTema(valoare)
		if nume is None or vremeaInstalata() or not cereVremea(os.path.join(_c(DOSAR_SKINURI), nume)):
			return None
		if M is None:
			from Components import HdsModuleLipsa as M

		def dupa(reusit):
			_jurnal("OAWeather pentru %s: %s" % (nume, "instalat, sursa vine la urmatoarea pornire a interfetei" if reusit
				else "nu s-a instalat"))
		return M.cerePachet(PACHET_VREME, "tema-vreme:" + nume, nume, dupa=dupa)
	except Exception as e:
		_jurnal("dupaPornireVremea: %r" % (e,))
		return None


def dupaPornire(valoare, M=None):
	"""skin started well: settings plugin queued, if the skin requests it and it is missing. Returns the requested package or None.
	With the plugin already on the receiver (e.g., brought by another skin): message only, once per skin. OAWeather, if the skin requests
	it (dupaPornireVremea), separately."""
	dupaPornireVremea(valoare, M)
	try:
		nume = deCerut(valoare)
		if nume is None:
			alta = numeTema(valoare)
			if alta is not None and pluginInstalat() and areParti(os.path.join(_c(DOSAR_SKINURI), alta)):
				anunta(alta)
			return None
		if M is None:
			from Components import HdsModuleLipsa as M
		return M.cerePachet(PACHET, "tema:" + nume, nume, dupa=lambda reusit: dupaInstalare(nume, reusit))
	except Exception as e:
		_jurnal("dupaPornire: %r" % (e,))
		return None
