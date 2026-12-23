# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What comes with the image opens from the menu, separate from user-added plugins.

License manifest keeps packages from construction. Opkg lists say which
plugin folders belong to them, including the manufacturer's. In the absence
of this data, we recognize only our own folders, without guessing by name
or time. The plugin loader and error report keep their full inventory.
"""
import os
import posixpath
import time

try:
	from Components.HdsPluginExtern import PLUGINURI_IMAGINE
except ImportError:  # PC tests, module loaded alone.
	from HdsPluginExtern import PLUGINURI_IMAGINE


def _modSigur():
	try:
		from Components import HdsModSigur
	except ImportError:  # probes on PC
		import HdsModSigur
	return HdsModSigur


def _cale(radacina, cale):
	return os.path.join(radacina, cale.lstrip('/')) if radacina and radacina != '/' else cale


class VerificareDepasita(Exception):
	"""New plugin reading replaced the working inventory."""


class CooperareInventar:
	"""Exclusive worker context; no native widgets or services.

	One step checks the zap/key window. After at most 32 steps or 2 ms, it
	yields the processor. A native call already started cannot be interrupted.
	"""
	def __init__(self, actuala):
		self.actuala = actuala
		self.inceput = time.monotonic()
		self.pasi = 0

	def __call__(self):
		if not self.actuala():
			raise VerificareDepasita()
		from Tools.HdsFereastraZap import cedeaza
		cedeaza(cu_pauze=self.actuala)
		# Even on the previous runtime, which only guarded zap, we respect keys.
		import sys
		taste = sys.modules.get('Tools.HdsRaspunsTaste')
		while self.actuala() and taste is not None:
			ramas = taste.ramas_s()
			if not ramas:
				break
			time.sleep(min(.05, ramas))
		if not self.actuala():
			raise VerificareDepasita()
		self.pasi += 1
		if self.pasi >= 32 or time.monotonic() - self.inceput >= .002:
			time.sleep(.001)
			self.pasi = 0
			self.inceput = time.monotonic()


def verificaFisiereImagine(radacina='/', cooperare=None):
	"""Only our package inventory; on the worker, without opening other extensions' code.

	Catches the replacement of our own folder with foreign bytecode, when
	package list sources are missing. Active tests and removed optional
	plugins are excluded by the same verifier used for Image Repair.
	"""
	try:
		from Components import HdsActualizari as A
	except ImportError:
		import HdsActualizari as A
	if cooperare is not None:
		cooperare()
	conf = A.P.citeste_configurarea(radacina)
	if cooperare is None:
		lipsa = A.fisiere_lipsa(radacina, conf, 'enigma2-hdsatelit')
	else:
		lipsa = A.fisiere_lipsa(radacina, conf, 'enigma2-hdsatelit', cooperare=cooperare)
	rez = set()
	for cale in lipsa:
		if cooperare is not None:
			cooperare()
		if '/Plugins/' in cale and cale.endswith(('.py', '.pyc', '.pyo')):
			cheie = _cheie(cale)
			if cheie:
				rez.add(cheie)
	return sorted(rez)


def N_(text):
	return text


# What the user calls the parts of the image: the texts of their menu rows (data/menu.xml) and screens, already translated.
NUME_MENIU = {
	'Extensions/HbbTV': N_('HbbTV'),
	'Extensions/HdsCutListEditor': N_('Editor marcaje'),
	'Extensions/HdsFisiere': N_('File manager'),
	'Extensions/HdsImportSetari': N_('Import canale și setări'),
	'Extensions/HdsLcdTv': N_('Afișajul din față'),
	'Extensions/HdsNavigator': N_('Navigator web'),
	'Extensions/HdsWebControl': N_('Web interface'),
	'Extensions/MediaPlayer': N_('Media player'),
	'Extensions/MediaScanner': N_('Storage devices'),
	'Extensions/PicturePlayer': N_('Poze'),
	'Extensions/WebkitHbbTV': N_('HbbTV'),
	'SystemPlugins/DiseqcTester': N_('Proba DiSEqC'),
	'SystemPlugins/HdsDvbI': N_('DVB-I Setup (TV over Internet)'),
	'SystemPlugins/Hotplug': N_('Storage devices'),
	'SystemPlugins/RemoteControlCode': N_('Codul telecomenzii'),
	'SystemPlugins/Satfinder': N_('Găsire semnal'),
	'SystemPlugins/SkinSelector': N_('Aspectul ecranelor'),
	'SystemPlugins/VFDControl': N_('Afișaj și LED'),
	'SystemPlugins/Videomode': N_('Advanced Video Setup'),
}


def numePlugin(cheie):
	"""Name for the screen of a "Type/Folder" key from errors and inventory: the menu text of an image part, otherwise the
	folder of the extension. Any other text (the name a plugin gives itself) stays as it is. Never used as identity."""
	if cheie in NUME_MENIU:
		return _(NUME_MENIU[cheie])
	fel, _semn, nume = str(cheie or '').partition('/')
	return nume if fel in ('Extensions', 'SystemPlugins') and nume and '/' not in nume else cheie


def numePluginuri(chei):
	"""Screen names in the order of the keys; two folders of the same function appear once."""
	return list(dict.fromkeys(numePlugin(c) for c in chei))


def textFisiereImagine():
	return _("Lipsesc fișiere ale extensiei din imagine. Le poți pune la loc din Actualizare software > Repară imaginea.")


def avertismentePluginuri(plugins):
	"""Same persistent state in Extensions and web, even after closing the window."""
	rez = [(numePlugin(nume), eroare) for nume, eroare in getattr(plugins, 'warnings', None) or ()]
	for nume in numePluginuri(getattr(plugins, 'fisiereImagineLipsa', None) or ()):
		rand = (nume, textFisiereImagine())
		if rand not in rez:
			rez.append(rand)
	return rez


def pachetProtejat(name):
	try:
		from Components.HdsPluginPolicy import PROTECTED
	except ImportError:
		from HdsPluginPolicy import PROTECTED
	return name in PROTECTED


def arataPacheteImagine(radacina='/'):
	try:
		from Components.HdsPluginPolicy import option
	except ImportError:
		from HdsPluginPolicy import option
	return option('hds_extensii_imagine', radacina)


def pacheteImagine(radacina=''):
	"""Packages placed at construction, from the same manifest as the safe module."""
	m = _modSigur()
	pachete, _sursa = m._pacheteImagine(_cale(radacina, m.LISTA_LICENTE))
	return frozenset(pachete)


def _cheie(cale):
	if not isinstance(cale, str) or not cale:
		return ''
	cale = posixpath.normpath(cale.replace('\\', '/'))
	if '/Plugins/' in cale:
		cale = cale.rsplit('/Plugins/', 1)[1]
	parti = cale.split('/')
	if len(parti) < 2 or parti[0] not in ('Extensions', 'SystemPlugins') or parti[1] in ('', '.', '..'):
		return ''
	return '/'.join(parti[:2])


def pluginImagine(cale, radacina=''):
	"""True for an image folder or file; also accepts Type/Name key.

	Root is only for PC tests. With an explicit root, we do not use the process
	cache, which describes the running system, not the examined image.
	"""
	cheie = _cheie(cale)
	if not cheie:
		return False
	if cheie in PLUGINURI_IMAGINE:
		return True
	m = _modSigur()
	if radacina and radacina != '/':
		pluginuri, _sursa = m.pluginuriImagine(lista=_cale(radacina, m.LISTA_LICENTE),
			info=_cale(radacina, m.OPKG_INFO))
	else:
		pluginuri, _sursa = m.pluginuriImagine()
	return pluginuri is not None and cheie in pluginuri


# Foreign plugins hook into the menu using reference IDs from the reference menu.xml (menuid == "system",
# "cam", "extended"...); our menus have different IDs (system_menu, cam_menu...), so their entries were
# missing. Each of our menus queries the plugin with its corresponding reference IDs. "system" goes to
# "System and devices", where users look for it (plugin authors write it for the "System" menu).
ID_MENIU_REFERINTA = {
	"system_menu": ("system", "extended"),
	"cam_menu": ("cam",),
	"software_menu": ("software_manager", "advanced_software"),
	"video_audio": ("video_menu",),
	"harddisk": ("rec", "timermenu"),
	"hds_epg": ("epg",),
}


# The same preference controls TV, web and menu search. Extensions remains available in either mode.
MENIU_PRINCIPAL = "mainmenu"


def pluginuriInPrincipal():
	try:
		from Components.config import config
		return bool(config.usage.hds_pluginuri_meniu_principal.value)
	except (ImportError, AttributeError, KeyError):
		return True


def _intrareServiceApp():
	"""Optional image access, with the action of the already loaded extension."""
	from importlib import import_module
	try:
		main = getattr(import_module('Plugins.SystemPlugins.ServiceApp.plugin'), 'main', None)
	except Exception as eroare:
		print("[HdsPluginuriImagine] ServiceApp: %s" % eroare)
		return None
	if callable(main):
		return (_("ServiceApp"), main, 'hds_serviceapp', 45)
	return None


def meniuriUtilizator(plugins, menuid):
	"""Menu entries added by user plugins, in their order (including those requested via reference menu
	IDs; an entry provided by the same plugin for two IDs appears only once)."""
	if menuid == MENIU_PRINCIPAL and not pluginuriInPrincipal():
		return []
	from Plugins.Plugin import PluginDescriptor
	from Components.HdsPluginPolicy import hiddenPluginPaths
	ascunse = hiddenPluginPaths()
	iduri = (menuid,) + ID_MENIU_REFERINTA.get(menuid, ())
	rez = []
	serviceapp_vazut = False
	for plugin in plugins.getPlugins(PluginDescriptor.WHERE_MENU):
		cale = _cheie(getattr(plugin, 'path', ''))
		if cale in ascunse:
			continue
		if cale == 'SystemPlugins/ServiceApp':
			# Only ServiceApp has its own place here; rec/timermenu aliases
			# remain for other recording extensions, in Storage.
			if menuid == 'internet_sources' and not serviceapp_vazut:
				serviceapp_vazut = True
				intrare = _intrareServiceApp()
				if intrare is not None:
					rez.append(intrare)
			continue
		if pluginImagine(getattr(plugin, 'path', '')):
			continue
		vazute = set()
		for ident in iduri:
			try:
				intrari = plugin(ident) or []
			except Exception as e:  # a plugin that does not know the reference ID does not break our menu
				if ident == menuid:
					raise
				print("[HdsPluginuriImagine] %s(%s): %s" % (getattr(plugin, 'name', '?'), ident, e))
				continue
			for x in intrari:
				cheie = x[2] if len(x) > 2 else x[0]
				if cheie in vazute:
					continue
				vazute.add(cheie)
				if getattr(plugin, 'path', '').replace('\\', '/').rstrip('/').lower().endswith('/m3uiptv') and x[0] == 'IPTV':
					x = (_("M3UIPTV settings"),) + tuple(x[1:])
				if menuid == 'setup' and len(x) >= 4:
					# The image's IPTV access remains first; extensions keep their name
					# and action, separately, both on screen and in web.
					id_intrare = 'ext.' + x[2] if x[2] == 'hds_iptv_principal' else x[2]
					try:
						greutate = max(10, int(x[3] or 50))
					except (TypeError, ValueError):
						greutate = 50
					x = tuple(x[:2]) + (id_intrare, greutate) + tuple(x[4:])
				rez.append(x)
	return rez
