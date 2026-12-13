# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Ce vine cu imaginea se deschide din meniu, separat de pluginurile puse de om.

Manifestul licentelor pastreaza pachetele de la constructie. Listele opkg spun
ce dosare de pluginuri le apartin, inclusiv cele ale producatorului. In lipsa
acestor date recunoastem numai dosarele proprii, fara sa ghicim dupa nume sau ora.
Incarcatorul de pluginuri si raportul erorilor isi pastreaza inventarul intreg.
"""
import os
import posixpath
import time

try:
	from Components.HdsPluginExtern import PLUGINURI_IMAGINE
except ImportError:  # probe pe PC, modulul incarcat singur
	from HdsPluginExtern import PLUGINURI_IMAGINE


def _modSigur():
	try:
		from Components import HdsModSigur
	except ImportError:  # probe pe PC
		import HdsModSigur
	return HdsModSigur


def _cale(radacina, cale):
	return os.path.join(radacina, cale.lstrip('/')) if radacina and radacina != '/' else cale


class VerificareDepasita(Exception):
	"""Citirea noua a pluginurilor a inlocuit inventarul in lucru."""


class CooperareInventar:
	"""Context exclusiv al lucratorului; fara widgeturi sau servicii native.

	Un pas verifica fereastra de zap/taste. Dupa cel mult 32 de pasi sau 2 ms
	cedeaza si procesorul. Un apel nativ deja inceput nu poate fi intrerupt.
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
		# Si pe runtime-ul anterior, care pazea numai zap, respectam tastele.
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
	"""Doar inventarul pachetului nostru; pe lucrator, fara a deschide codul altor extensii.

	Prinde si inlocuirea unui dosar propriu cu bytecode strain, cand sursele
	din lista pachetului lipsesc. Probele active si pluginurile optionale scoase
	sunt excluse de acelasi verificator folosit la Repararea imaginii.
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


def textFisiereImagine():
	return _("Lipsesc fișiere ale extensiei din imagine. Le poți pune la loc din Actualizare software > Repară imaginea.")


def avertismentePluginuri(plugins):
	"""Aceeasi stare persistenta in Extensii si in web, chiar dupa inchiderea ferestrei."""
	rez = list(getattr(plugins, 'warnings', None) or [])
	for nume in getattr(plugins, 'fisiereImagineLipsa', None) or ():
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
	"""Pachetele puse la constructie, din acelasi manifest ca modul sigur."""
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
	"""True pentru un dosar sau fisier al imaginii; accepta si cheia Fel/Nume.

	Radacina este numai pentru probele pe PC. Cu o radacina explicita nu folosim
	cache-ul procesului, care descrie sistemul pornit, nu imaginea examinata.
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


# Pluginurile straine se agata in meniu dupa id-urile meniurilor din menu.xml-ul de referinta (menuid == "system",
# "cam", "extended"...); la noi meniurile au alte id-uri (system_menu, cam_menu...), deci intrarile lor nu apareau.
# Fiecare meniu al nostru intreaba pluginul si cu id-urile de referinta care ii corespund. „system” merge in
# „Sistem și dispozitive”, unde il cauta oamenii (autorii pluginurilor il scriu pentru meniul „System”).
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
	"""Accesul optional al imaginii, cu actiunea extensiei deja incarcate."""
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
	"""Intrarile de meniu adaugate de pluginurile omului, in ordinea lor (si cele cerute pe id-urile de referinta ale
	meniului; o intrare data de acelasi plugin pe doua id-uri apare o singura data)."""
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
			# Numai ServiceApp are locul propriu aici; aliasurile rec/timermenu
			# raman pentru celelalte extensii de inregistrare, in Stocare.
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
			except Exception as e:  # un plugin care nu stie id-ul de referinta nu strica meniul nostru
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
					# Accesul IPTV al imaginii ramane primul; extensiile isi pastreaza
					# numele si actiunea, separat, si pe ecran si in web.
					id_intrare = 'ext.' + x[2] if x[2] == 'hds_iptv_principal' else x[2]
					try:
						greutate = max(10, int(x[3] or 50))
					except (TypeError, ValueError):
						greutate = 50
					x = tuple(x[:2]) + (id_intrare, greutate) + tuple(x[4:])
				rez.append(x)
	return rez
