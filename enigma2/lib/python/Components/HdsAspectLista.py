# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAspectLista.py (0.7.5): "Channel list aspect" (config.usage.hds_aspect_lista; Settings > Customization, next to "Rows per
# page" and "Text size in channel list"; in web /settings?id=usage). "Standard" (factory): the
#   theme's screens used so far (HdsListaCanale, HdsListaCanaleRadio, HdsListaCanaleSimpla). "Large list": the same screens with
#   "Mare" in the name (HdsListaCanaleMare...): full screen, list on ~2/3 on the left, channel image and guide on the right, colored
#   keys on the bottom right. If the theme does not have the large screen (a third-party theme), skin.readSkin moves to the next name in
#   skinName, so it remains the theme's standard list. Radio and simple lists are
# created at each opening, so they take the chosen screen from skinName (ecrane()). The bar's TV list is created once, at startup (InfoBarGenerics:
# InfoBar.servicelist); upon changing the setting, its screen is rebuilt on the spot, without restarting and without re-running the
# constructor (like the fallback for third-party themes in mytest.py, ecranCuRezerva): only while the list is not visible; changed
# from the web with the list open on the TV, it is rebuilt upon the first closing of the list.

PREFIX = "HdsListaCanale"
SUFIX_MARE = "Mare"
# LAN0112A: 'Medium list, two rows' = large screen, row 1.5 times the theme row (Components/ServiceList.setMode)
MARI = ("mare", "mare_doua_randuri", "mediu_doua_randuri")
DOUA_RANDURI = ("doua_randuri", "mare_doua_randuri", "mediu_doua_randuri")


def culoareTitlu(element):
	value = getattr(element, "value", "tema")
	return int(value, 16) if value in ("fca311", "ffffff", "4fd18b", "9fb4ff", "ff6b5e", "f1c40f") else -1


def culoriCascada(screen, rgb):
	"""The schedule uses separate labels, each with its own skin colour."""
	from skin import parseColor
	for i in range(4):
		label = screen.get("columns_event%d" % i)
		if label is not None and label.instance is not None:
			color = "#00%06x" % rgb if rgb >= 0 else dict(label.skinAttributes or ()).get("foregroundColor")
			if color:
				label.instance.setForegroundColor(parseColor(color))


def initCompatLista(usage):
	"""Expose compatible names without double preferences or recursive notifications."""
	from Components.config import ConfigSelection, ConfigYesNo

	class Punte:
		def leaga(self, tinta, citeste, scrie):
			self.tinta, self.citeste, self.scrie = tinta, citeste, scrie
			self._initializare = True
			self._ultima = citeste(tinta.value)

		def getValue(self):
			return self.citeste(self.tinta.value)

		def setValue(self, value):
			if not self._initializare:
				noua = self.scrie(value)
				if noua != self.tinta.value:
					self.tinta.value = noua

		value = property(getValue, setValue)

		def save(self):
			self.tinta.save()
			self.saved_value = None

		def load(self):
			# ConfigSubsection loads the old name saved at bridge installation.
			if self.saved_value is not None:
				if self.tinta.saved_value is None:
					self.setValue(self.saved_value)
					self.tinta.save()
				self.saved_value = None
			else:
				self.tinta.load()

		def cancel(self):
			self.tinta.cancel()

		def isChanged(self):
			return self.tinta.isChanged()

		def getSavedValue(self):
			v = self.tinta.saved_value
			return None if v is None else self.tostring(self.citeste(self.tinta.fromstring(v)))

		def setSavedValue(self, value):
			self.tinta.saved_value = None if value is None else self.tinta.tostring(self.scrie(value))

		def schimba(self, element):
			noua = self.getValue()
			if noua != self._ultima:
				self._ultima = noua
				self._descr = None
				self.changed()

	class DouaRanduri(Punte, ConfigYesNo):
		def __init__(self):
			def scrie(v):
				activ = v is True or v == 1 or isinstance(v, str) and v.lower() in ("true", "1", "yes")
				curent = usage.hds_aspect_lista.value
				if activ and curent in DOUA_RANDURI:
					return curent
				return ("mare_doua_randuri" if activ else "mare") if curent in MARI else (
					"doua_randuri" if activ else "obisnuit")
			self.leaga(usage.hds_aspect_lista, lambda v: v in DOUA_RANDURI, scrie)
			ConfigYesNo.__init__(self, default=False)
			self._initializare = False
			self.tinta.addNotifier(self.schimba, initial_call=False)

	class Randuri(Punte, ConfigSelection):
		def __init__(self):
			def scrie(v):
				# Only decimal integers; wrong or excessive values mean theme.
				s = str(v)
				return s if s in usage.hds_randuri_lista.choices else "tema"
			def citeste(v):
				return int(v) if v != "tema" and v in usage.hds_randuri_lista.choices else 0
			self.leaga(usage.hds_randuri_lista, citeste, scrie)
			ConfigSelection.__init__(self, choices=list(range(41)), default=0)
			self._initializare = False
			self.tinta.addNotifier(self.schimba, initial_call=False)

	usage.servicelist_twolines = DouaRanduri()
	usage.serviceitems_per_page = Randuri()


def sablonDouaRanduri(latime, inaltime, fonturi, numar, progres, compact=False):
	"""Makes two rows through the image's existing template mechanism."""
	from xml.etree.ElementTree import Element, SubElement
	root = Element("template", component="serviceList", hdsDetails="1", fonts=",".join(
		"%s;%d" % (f.family, f.pointSize) for f in fonturi) +
		",%s;%d" % (fonturi[1].family, max(10, fonturi[1].pointSize * 3 // 4)))
	jumatate = inaltime // 2
	numar = max(0, min(numar, latime // 4))
	icon = max(1, min(96, inaltime * 2, latime // 4))
	if compact:
		root.set("hdsDetails", "0")
		root.set("hdsEvents", "0")
		icon = min(icon, inaltime * 2 // 3)
		numar = min(numar, inaltime * 3 // 4)
	for mod in ("services", "bouquets", "other"):
		m = SubElement(root, "mode", name=mod, itemHeight=str(inaltime))
		def text(index, x, y, w, h, font):
			SubElement(m, "text", index=index, position="%d,%d" % (x, y),
				size="%d,%d" % (w, h), font=str(font), verticalAlignment="center")
		# Compact rows keep one line; two-line rows align the number with the name row.
		text("Number", 6 if compact else 0, 0, numar, inaltime if compact else jumatate, 2)
		start = numar + 10 if numar else 0
		for index in ("Picon", "FolderImage", "MarkerImage"):
			height = icon if compact else inaltime
			SubElement(m, "pixmap", index=index, position="%d,%d" % (start, (inaltime - height) // 2),
				size="%d,%d" % (icon, height), alpha="blend", scale="centerScaled")
		start = min(latime - 1, start + icon + 10)
		if compact:
			text("ServiceName", start, 0, max(1, latime - start - 10), inaltime, 0)
			continue
		detalii = min(max(0, (latime - start - 32) // 2), max(10, fonturi[1].pointSize * 3 // 4) * 10) if mod != "other" else 0
		text("ServiceName", start, 0, max(1, latime - start - detalii - 32), jumatate, 0)
		if detalii:
			text("ServiceMarks", latime - detalii - 32, 0, detalii, jumatate, len(fonturi))
			m[-1].set("horizontalAlignment", "right")
		text("Title1", start, jumatate, max(1, latime - start), inaltime - jumatate, 1)
		rec = max(1, min(inaltime // 4, 24))
		SubElement(m, "pixmap", index="RecordingIndicator", position="%d,0" % max(0, latime - rec),
			size="%d,%d" % (rec, rec), alpha="blend", scale="centerScaled")
		if progres:
			SubElement(m, "progress", index="Progress", position="%d,%d" % (start, inaltime - 2),
				size="%d,2" % max(1, latime - start), borderWidth="0")
	return root


def potrivesteSablon(sablon, inaltime):
	"""Matches the theme template copy to the requested number, without modifying the theme."""
	from enigma import gFont
	limite = {}
	for nume, (veche, tupluri) in list(sablon.moduri.items()):
		rez = []
		for t in tupluri:
			y = max(0, min(inaltime - 1, t[2] * inaltime // max(1, veche)))
			h = max(1, min(inaltime - y, t[4] * inaltime // max(1, veche)))
			rez.append(t[:2] + (y, t[3], h) + t[5:])
			if t[0] == 0 and t[7] != "":
				limite[t[5]] = min(limite.get(t[5], 10000), max(1, (h - 4) * 7 // 10))
		sablon.moduri[nume] = (inaltime, rez)
	sablon.fonturi = [gFont(f.family, min(f.pointSize, limite.get(i, f.pointSize)))
		for i, f in enumerate(sablon.fonturi)]


def mare():
	try:
		from Components.config import config
		return getattr(getattr(config.usage, "hds_aspect_lista", None), "value", "obisnuit") in MARI
	except Exception:
		return False


def numeMare(nume):
	"""HdsListaCanale -> HdsListaCanaleMare, HdsListaCanaleRadio -> HdsListaCanaleMareRadio"""
	if not nume.startswith(PREFIX) or nume.startswith(PREFIX + SUFIX_MARE):
		return None
	return PREFIX + SUFIX_MARE + nume[len(PREFIX):]


def ecrane(nume):
	"""skinName for an image list: [large screen] + name with "Large list", otherwise name (a copy)."""
	nume = [n for n in nume if not n.startswith(PREFIX + SUFIX_MARE)]
	if mare():
		mari = [m for m in (numeMare(n) for n in nume) if m]
		# right before the first list screen: what stands before it (the chosen style of a foreign theme) remains first
		i = next((k for k, n in enumerate(nume) if n.startswith(PREFIX)), 0)
		return nume[:i] + mari + nume[i:]
	return nume


def _listaTv():
	try:
		from Screens.InfoBar import InfoBar
		return getattr(InfoBar.instance, "servicelist", None) if InfoBar.instance is not None else None
	except Exception:
		return None


LATERAL = "HdsCanaleLaterale"


def leagaLateral(ecran):
	"""Only the persistent TV list participates. Do not start a search on boot."""
	from Components.config import config
	# Cascade owns both navigation columns and moves the native list between them.
	cascade = bool(getattr(ecran, "hdsCascada", None))
	if not cascade:
		ecran.hdsNumeLista = list(ecran.skinName)
		ecran.hdsSkinLista = getattr(ecran, "skin", None)
	ecran.hdsGhidLateral = None
	opts = [getattr(config.usage, key, None) for key in
		("hds_postere", "hds_aspect_postere", "hds_lista_postere", "hds_adaugiri_alte_teme")]

	def schimbat(element):
		if not cascade:
			reface(ecran)
		if ecran.shown and ecran.hdsGhidLateral is None:
			arata()

	def arata():
		option = getattr(config.usage, "hds_aspect_postere", None)
		if getattr(option, "value", None) not in ("lateral", "acum_urmeaza"):
			return
		from Components.HdsPostere import panouri
		mode = panouri(lista=True)
		if mode and (cascade or (ecran.skinName == [LATERAL]) == (mode == "lateral")):
			from Screens.HdsAspectLateral import Lateral
			if ecran.hdsGhidLateral is None:
				ecran.hdsGhidLateral = Lateral(ecran, True)
			ecran.hdsGhidLateral.arata()

	def ascunde():
		if ecran.hdsGhidLateral is not None:
			ecran.hdsGhidLateral.inchide()
			ecran.hdsGhidLateral = None

	def inchide():
		ascunde()
		for opt in opts:
			if opt is not None:
				opt.removeNotifier(schimbat)

	for opt in opts:
		if opt is not None:
			opt.addNotifier(schimbat, initial_call=False)
	ecran.onShow.append(arata)
	ecran.onHide.append(ascunde)
	ecran.onClose.append(inchide)
	if not cascade and _lateral():
		_puneAspect(ecran, [LATERAL])


def _lateral():
	from Components.config import config
	if getattr(getattr(config.usage, "hds_aspect_postere", None), "value", None) != "lateral":
		return False
	from Components.HdsPostere import lateral
	return lateral(lista=True)


def _puneAspect(ecran, names):
	if names == [LATERAL]:
		from Screens.HdsAspectLateral import skinLista
		ecran.skin = skinLista()
	elif ecran.skinName == [LATERAL]:
		ecran.skin = ecran.hdsSkinLista
	else:
		ecran.skinName = names
		return
	ecran.parsedSkin = None
	ecran.skinName = names


def reface(ecran):
	"""The screen (already made) receives the chosen layout: new skinName, theme read again, same components and sources.
	-> True if it was rebuilt now, False if it was not needed or remains for the first closing of the list."""
	if ecran is None or getattr(ecran, "instance", None) is None:
		return False
	if hasattr(ecran, "hdsNumeLista"):
		dorit = [LATERAL] if _lateral() else ecrane(ecran.hdsNumeLista)
	else:
		dorit = ecrane(list(ecran.skinName) if isinstance(ecran.skinName, (list, tuple)) else [ecran.skinName])
	if list(dorit) == list(ecran.skinName if isinstance(ecran.skinName, (list, tuple)) else [ecran.skinName]):
		return False
	if getattr(ecran, "shown", False):
		# changed from web with list on TV: at the first closing
		ecran.hdsAspectAsteapta = True
		if not getattr(ecran, "hdsAspectLegat", False):
			ecran.hdsAspectLegat = True
			ecran.onHide.append(lambda: _dupaInchidere(ecran))
		return False
	from skin import readSkin
	desktop = ecran.desktop
	lista = getattr(ecran, "servicelist", None)
	curent = None
	try:
		curent = lista.getCurrent() if lista is not None and lista.instance is not None else None
	except Exception:
		curent = None
	for r in list(getattr(ecran, "renderer", [])):
		try:
			r.disconnectAll()
		except Exception as e:
			print("[HdsAspectLista] disconnectAll: %s" % e)
		try:
			if getattr(r, "instance", None) is not None:
				r.GUIdelete()
		except Exception as e:
			print("[HdsAspectLista] GUIdelete: %s" % e)
	ecran.deleteGUIScreen()
	ecran.instance = None
	ecran.onLayoutFinish[:] = [f for f in ecran.onLayoutFinish if callable(f)]
	_puneAspect(ecran, dorit)
	readSkin(ecran, None, ecran.skinName, desktop)
	ecran.setDesktop(desktop)
	ecran.applySkin()
	# new list (eListbox) starts from the first row: cursor back to the previous channel
	try:
		if curent is not None and curent.valid() and lista is not None and lista.instance is not None:
			lista.setCurrent(curent)
	except Exception as e:
		print("[HdsAspectLista] cursorul: %s" % e)
	print("[HdsAspectLista] lista de canale refacuta: %s" % ecran.skinName[0])
	return True


def _dupaInchidere(ecran):
	if not getattr(ecran, "hdsAspectAsteapta", False):
		return
	ecran.hdsAspectAsteapta = False
	# after hiding now (onHide runs during hide()): with a timer of 0, so the screen is already hidden
	try:
		from enigma import eTimer
		ceas = eTimer()

		def _acum():
			ecran.hdsAspectCeas = None
			reface(ecran)
		ceas.callback.append(_acum)
		ecran.hdsAspectCeas = ceas
		ceas.start(0, True)
	except Exception as e:
		print("[HdsAspectLista] dupa inchidere: %s" % e)


def laSchimbare(configElement=None):
	"""setting notifier (Components/UsageConfig.py): bar's TV list is rebuilt on the spot (or at the first closing)"""
	try:
		reface(_listaTv())
	except Exception as e:
		import traceback
		print("[HdsAspectLista] refacerea listei: %s" % e)
		traceback.print_exc()
