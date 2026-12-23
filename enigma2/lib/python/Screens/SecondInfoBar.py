# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDS-MARCA: HD Satelit, 2026
#
# Second info bar (technical page and channel guide). The pages and their data are in
# Components/Converter/HdsCommon.py (they also work on other images with the HDSatelit skin); here are the image keys:
# - left / right (and CH+/-, PAGE+/-): next / previous page, according to display order (guide first);
# - guide page (5): up / down moves the cursor through programs; OK with cursor moved shows the full
#   description on the spot, and OK in description opens the program menu (record, timer, guides), so everything
#   can be done only with arrows and OK; INFO shows / hides description; Green = timer; Red and REC
#   = recording with one press; Yellow and EPG = channel guide on the chosen program; Blue = all-channels
#   guide; EXIT in description = back to list;
# - 3 page: up / down moves track cursor, OK selects; 4 page: up / down scrolls CAID list. Any screen
# opened from the bar hides it (Session.execEnd); upon closing, the bar returns to the guide, on the same
# program, if the schedule has not changed (HdsCommon.page_resume_set and InfoBarShowHide.hdsArataADoua).
# Keys that have no function on the current page pass through to the map below (priority -2) and to the bar.

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components.ServiceEventTracker import ServiceEventTracker
from enigma import iPlayableService, eTimer
import time

# how far from red the release can come ("instantRecord"), to be considered the same press
ROSU_RIDICARE_S = 3.0

try:
	from Components.Converter import HdsCommon as C
except Exception:
	C = None

# automatic guide translation (Components/HdsTraducereEpg.py, "Translate EPG"): description of the chosen program; INFO on a
# translated description shows the original, INFO on the original closes it
try:
	from Components import HdsTraducereEpg as _E
except Exception:
	_E = None


class _HdsSursaServiciu(object):
	# C.Reader(source, what) reads "source.service", like real sources (FrontendStatus / ServiceEvent) used by converters;
	# raw service does not have the .service attribute.
	__slots__ = ("service",)

	def __init__(self, service):
		self.service = service


class _HartaTacuta(ActionMap):
	"""Map that binds entire contexts (HdsInfobarActions, DirectionActions...) but catches only its actions; others
	pass through without an "unknown action" row in the log. `rosu` = timestamp of the last red key used by the
	guide; any other action clears it (see SecondInfoBar.hdsRec)."""

	rosu = 0.0

	def action(self, context, action):
		if action not in ("red", "instantRecord"):
			self.rosu = 0.0
		if action in self.actions:
			res = self.actions[action]()
			if res is not None:
				return res
			return 1
		return 0


def _treci():
	"""Action that does nothing and lets the key pass through (ActionMap.action returns 0)."""
	return 0


def _skinAre(ecran, widget):
	"""The active skin has, in the `ecran` screen, a widget named `widget` (directly or through a panel)."""
	try:
		import skin
		if ecran in getattr(skin, "_ecraneFaraTema", ()):
			el, cale = skin.lookupScreen(ecran, 0, numaiHds=True)
		else:
			el, cale = skin.lookupScreen(ecran, 0)
		if el is None:
			return False
		for copil, p in skin.expandPanels(el, cale, 0, ecran):
			if copil.tag == "widget" and copil.attrib.get("name") == widget:
				return True
	except Exception:
		return False
	return False


def _argumenteConvertor(r):
	"""Arguments of the first skin converter of an element (the deepest in the source chain): for a FixedLabel with
	ConditionalShowHide, its direct source is ConditionalShowHide (no arguments, or "Invert"), and HdsInfo sits below
	it."""
	sursa = getattr(r, "source", None)
	rez = ""
	for _i in range(6):
		if sursa is None:
			break
		arg = getattr(sursa, "converter_arguments", None)
		if arg:
			rez = str(arg)
		sursa = getattr(sursa, "source", None)
	return rez


class _BandaGhid:
	"""The two broadcasts after the current one, independent of the guide cursor."""

	def __init__(self, bara):
		self.bara = bara
		self.marime = bara.instance.size()
		self.elemente = []
		self.coloane = []
		self.ref = self.cerere = None
		self.randuri = ()
		self.coada = []
		self.ceas = eTimer()
		self.ceas.callback.append(self._cauta)
		self.schimbare = eTimer()
		self.schimbare.callback.append(bara.getEvent)

	def _deseneaza(self, f):
		from enigma import eLabel, ePixmap, eWidget, ePoint, eSize, gFont
		from skin import parseColor

		def px(n):
			return int(n * f)

		def element(tip, x, y, w, h):
			e = tip(self.bara.instance)
			e.move(ePoint(x, self.marime.height() + px(y)))
			e.resize(eSize(w, max(1, px(h))))
			e.setZPosition(5)
			e.hide()
			self.elemente.append(e)
			return e

		def text(x, y, w, h, font, culoare):
			e = element(eLabel, x, y, w, h)
			e.setFont(gFont("Regular", px(font)))
			e.setTransparent(1)
			e.setForegroundColor(parseColor(culoare))
			return e

		col = self.marime.width() // 2
		element(eWidget, px(24), 0, 2 * col - px(48), 1).setBackgroundColor(parseColor("hdsLine"))
		element(eWidget, col, 12, 1, 352).setBackgroundColor(parseColor("hdsLine"))
		for x in (0, col):
			ore = text(x + px(24), 10, col - px(48), 32, 22, "hdsLabel")
			poza = element(ePixmap, x + px(24), 48, px(190), 285)
			poza.setScale(1)
			poza.setAlphatest(2)
			sursa = text(x + px(24), 338, px(190), 26, 15, "hdsLabel")
			titlu = text(x + px(230), 46, col - px(254), 42, 28, "hdsText")
			titlu.setNoWrap(1)
			descriere = text(x + px(230), 94, col - px(254), 268, 23, "hdsText2")
			self.coloane.append((ore, poza, sursa, titlu, descriere))

	def actualizeaza(self):
		from enigma import getDesktop, eSize
		b = self.bara
		if not b.shown:
			return
		desktop = getDesktop(0).size()
		f = desktop.height() / 1080.0
		h = self.marime.height() + int(376 * f)
		if not (900 * f <= self.marime.width() <= desktop.width()) or b.instance.position().y() + h > desktop.height():
			self.ascunde()
			return
		r = b._cititor()
		if r is None:
			self.ascunde()
			return
		acum = C._now()
		randuri = tuple(x for x in C.epg_list(r) if x[1] > acum)[:2]
		if not randuri:
			self.ascunde()
			return
		ref = r.sref()
		# EPG time can be corrected on the fly, including after boot without a clock.
		asteptare = min(86400000, int((randuri[0][1] - acum) * 1000) + 1)
		if ref == self.ref and randuri == self.randuri:
			self.schimbare.start(asteptare, True)
			return
		self.ascunde()
		self.ref, self.randuri = ref, randuri
		if not self.elemente:
			self._deseneaza(f)
		b.instance.resize(eSize(self.marime.width(), h))
		self.elemente[0].show()
		if len(randuri) > 1:
			self.elemente[1].show()
		urmator = C.event_data(r, 1)
		for i, (eid, inceput, durata, nume) in enumerate(randuri):
			ev = urmator if urmator and urmator["begin"] == inceput else C.epg_lookup_id(ref, eid)
			if not ev or ev["begin"] != inceput:
				ev = dict(name=nume, short="", ext="", begin=inceput, dur=durata)
			ore, poza, sursa, titlu, descriere = self.coloane[i]
			ore.setText(C.join([C.tr("next") + ("+1" if i else ""), C.event_times_text(ev)]))
			titlu.setText(ev["name"] or nume)
			descriere.setText("\n".join(filter(None, C.epg_descrieri(ev))))
			for e in (ore, titlu, descriere):
				e.show()
			self.coada.append((i, ev))
		self.schimbare.start(asteptare, True)
		self.ceas.start(700, True)

	def _cauta(self):
		from Components import HdsDespreFilm as D, HdsPostere as P
		while self.coada:
			_, ev = self.coada[0]
			info = D.dinText(ev["name"], ev["short"], ev["ext"], ev["begin"], ev["dur"])
			if info:
				cerere = D.Cautare(lambda rez: self._gata(cerere, rez))
				self.cerere = cerere
				cerere.porneste(P.cauta, info)
				return
			self.coada.pop(0)

	def _gata(self, cerere, rez):
		if cerere is not self.cerere:
			return
		self.cerere = None
		r = self.bara._cititor()
		if r is None or r.sref() != self.ref or C._now() >= self.randuri[0][1]:
			self.ascunde()
			self.bara.getEvent()
			return
		if rez is None:
			self.ceas.start(800, True)
			return
		i, _ = self.coada.pop(0)
		if isinstance(rez, dict) and rez.get("cale"):
			from Tools.LoadPixmap import LoadPixmap
			px = LoadPixmap(rez["cale"])
			if px is not None:
				_, poza, sursa, _, _ = self.coloane[i]
				poza.setPixmap(px)
				sursa.setText(rez.get("surse", ""))
				poza.show()
				sursa.show()
		self._cauta()

	def ascunde(self):
		self.ceas.stop()
		self.schimbare.stop()
		self.coada.clear()
		if self.cerere:
			self.cerere.opreste()
			self.cerere = None
		if self.randuri:
			self.ref, self.randuri = None, ()
			for e in self.elemente:
				e.hide()
			self.bara.instance.resize(self.marime)

	def inchide(self):
		self.ascunde()
		self.ceas.callback.remove(self._cauta)
		self.schimbare.callback.remove(self.bara.getEvent)
		self.coloane.clear()
		self.elemente.clear()
		self.bara = None


class _AfisGhid:
	"""Current broadcast image, in same window as guide page texts."""
	CAMPURI = ("EpgSelTitle", "EpgSelTimes", "EpgSelShort", "EpgSelLong")

	def __init__(self, bara, optiune):
		self.bara = bara
		self.optiune = optiune
		self.banda = None
		self.poza = self.cheie = self.cerere = None
		self.casete = []
		self.campuri = {}
		self.ceas = eTimer()
		self.ceas.callback.append(self._cauta)
		C.page_subscribe(self, C.EPG_PAGE)
		optiune.addNotifier(self._on_page, initial_call=False)

	def _acum(self):
		b = self.bara
		if b is None or not self.optiune.value or not b.shown or b._descriere:
			return None
		r = b._ghid()
		if r is None:
			return None
		rand = C.epg_chosen(r)
		if rand and rand[1] <= C._now() < rand[1] + rand[2]:
			return (r.sref(), rand[0], rand[1], rand[3])

	def _on_page(self, *args):
		if self.optiune.value and self.bara.shown:
			if self.banda is None:
				self.banda = _BandaGhid(self.bara)
			self.banda.actualizeaza()
		elif self.banda is not None:
			self.banda.ascunde()
		cheie = self._acum()
		if cheie == self.cheie:
			return
		self._ascundeAcum()
		if cheie:
			self.cheie = cheie
			self.ceas.start(600, True)

	def _asezare(self):
		from enigma import getDesktop
		# Measure after applying theme and text size. Local coordinates, not desktop-relative.
		if not self.campuri:
			for r in self.bara.renderer:
				arg = _argumenteConvertor(r).split(",")
				if arg[0] in self.CAMPURI and "P5" in arg and r.instance is not None:
					self.campuri[arg[0]] = r
		if len(self.campuri) != len(self.CAMPURI):
			return None
		f = getDesktop(0).size().height() / 1080.0
		w, h, d = int(240 * f), int(360 * f), int(256 * f)
		locuri = []
		for k in self.CAMPURI:
			i = self.campuri[k].instance
			if i is None:
				return None
			locuri.append((i, i.position(), i.size()))
		p = locuri[0][1]
		if any(loc.x() != p.x() or mar.width() < 2 * d for _, loc, mar in locuri):
			return None
		# With enlarged text, description can be truncated to an integer number of lines.
		skin = getattr(self.campuri["EpgSelLong"], "hdsLocSkin", None)
		jos = skin[1] + skin[3] if skin else locuri[-1][1].y() + locuri[-1][2].height()
		if jos < p.y() + h:
			return None
		return locuri, w, h, d

	def _cauta(self):
		if not self.cheie or self.cheie != self._acum() or not self._asezare():
			return
		from Components import HdsDespreFilm as D, HdsPostere as P
		ev = C.epg_event(self.bara._ghid())
		if not ev:
			return
		info = D.dinText(ev["name"], ev["short"], ev["ext"], ev["begin"], ev["dur"])
		if info:
			cerere = D.Cautare(lambda rez: self._gata(cerere, rez))
			self.cerere = cerere
			cerere.porneste(P.cauta, info)

	def _gata(self, cerere, rez):
		if cerere is not self.cerere:
			return
		self.cerere = None
		if self.cheie != self._acum():
			return
		if rez is None:  # common search is busy
			self.ceas.start(800, True)
			return
		if not isinstance(rez, dict) or not rez.get("cale"):
			return
		from Tools.LoadPixmap import LoadPixmap
		from enigma import ePixmap, ePoint, eSize
		px = LoadPixmap(rez["cale"])
		asezare = self._asezare()
		if px is None or not asezare:
			return
		locuri, w, h, d = asezare
		if self.poza is None:
			self.poza = ePixmap(self.bara.instance)
			self.poza.setScale(1)
			self.poza.setAlphatest(2)
			self.poza.setZPosition(6)
		self.poza.move(locuri[0][1])
		self.poza.resize(eSize(w, h))
		self.poza.setPixmap(px)
		self.casete = locuri
		for i, p, s in locuri:
			i.move(ePoint(p.x() + d, p.y()))
			i.resize(eSize(s.width() - d, s.height()))
		self.poza.show()

	def ascunde(self):
		if self.banda is not None:
			self.banda.ascunde()
		self._ascundeAcum()

	def _ascundeAcum(self):
		self.cheie = None
		self.ceas.stop()
		if self.cerere:
			self.cerere.opreste()
			self.cerere = None
		if self.poza is not None:
			self.poza.hide()
		for i, p, s in self.casete:
			i.move(p)
			i.resize(s)
		self.casete = []

	def inchide(self):
		if self.banda is not None:
			self.banda.inchide()
			self.banda = None
		self._ascundeAcum()
		C.page_unsubscribe(self)
		self.optiune.removeNotifier(self._on_page)
		self.campuri.clear()
		self.poza = self.bara = None


# Second-bar layers that remote assistance added on a receiver (AS1007, AS1156) and that
# Components/HdsPersonalizari.py keeps across online upgrades. They subclass this screen and draw their own poster of
# the programme now and their own band, so the native ones (_AfisGhid, _BandaGhid) stay off on them.
_STRATURI_LOCALE = ("Screens.HdsDetaliiPostere",)


def _stratLocal(ecran):
	return type(ecran).__module__ in _STRATURI_LOCALE


def _sincronStratLocal(cls):
	"""AS1206 (Zgemma H7 0.8.0): right after a restart the poster of the local AS1156 layer covered the start of the
	title and of the description until loading ended. Its window appeared as soon as the picture arrived
	(DetaliiPostere.as1156Arata), while the four texts moved only on the next tick of its 300 ms timer (as1156Pas, late
	on a busy receiver). Now the window appears only in the call that has just moved all four texts (as1156Pune) and
	hides at once when they go back or are not found. Patched once on the carried classes, nothing else changes."""
	import sys
	try:
		dialog = getattr(sys.modules.get(cls.__module__), "DetaliiPostere", None)
		pune = getattr(cls, "as1156Pune", None)
		if pune is None or getattr(dialog, "as1156Arata", None) is None or getattr(pune, "hdsSincron", False):
			return

		def as1156Arata(d, voie):
			# Keep the choice; showing is left to as1156Pune, hiding happens here at once.
			d.as1156Voie = voie
			m = getattr(d, "as1156Mic", None)
			if m is not None and m.shown and not (voie and d.as1156Gata):
				m.hide()

		def as1156Pune(ecran, mutat):
			pune(ecran, mutat)
			d = getattr(getattr(ecran, "as1007Postere", None), "dialog", None)
			m = getattr(d, "as1156Mic", None)
			if m is None:
				return
			# title, times, short and long description, all moved right of the poster
			gata = mutat and d.as1156Voie and d.as1156Gata and len(getattr(ecran, "as1156Mutate", ())) >= 4
			if gata and not m.shown:
				m.show()
			elif not gata and m.shown:
				m.hide()

		as1156Pune.hdsSincron = True
		dialog.as1156Arata = as1156Arata
		cls.as1156Pune = as1156Pune
	except Exception as e:
		print("[SecondInfoBar] local poster layer: %s" % e)


class SecondInfoBar(Screen):
	_hdsPaginaInchis = True
	ALLOW_SUSPEND = True
	skinName = "SecondInfoBar"

	def __init__(self, session):
		Screen.__init__(self, session)
		# In custom theme, 624 px pages leave room for bar within 1000 px frame.
		import skin
		if (C is not None and C.optiune_usage("hds_postere", False)
				and not getattr(skin, "altSkinActiv", lambda: False)()
				and _skinAre("HdsSecondInfoBarFereastra", "hdsEpgText")):
			self.skinName = "HdsSecondInfoBarFereastra"
		self.shown = False
		self["epg_description"] = ScrollLabel()
		self["FullDescription"] = ScrollLabel()
		self["channel"] = Label()
		self["key_red"] = StaticText()
		self["key_green"] = StaticText()
		self["key_yellow"] = StaticText()
		self["key_blue"] = StaticText()
		# foreign themes (standard name): RdsDecoder source (radio text); only under a theme other than HD Satelit
		from Components.HdsNumeStandard import adauga

		def rds(nav=self.session.nav):
			# imported only under foreign skin (add call factory only then).
			from Components.Sources.RdsDecoder import RdsDecoder
			return RdsDecoder(nav)
		adauga(self, "RdsDecoder", rds)
		# full description of the chosen program, over the left column of the guide; only if the skin draws it (a skin
		# without it does not receive the "skin is missing element" warning)
		self._areDescriere = _skinAre(self.skinName, "hdsEpgText")
		if self._areDescriere:
			self["hdsEpgText"] = ScrollLabel()
		self._descriere = False
		self._afisGhid = None
		self._hdsTradus = False
		self._reiaTimer = None

		self["SecondInfoBarActions"] = ActionMap(
			["InfobarShowHideActions", "2ndInfobarActions", "InfobarChannelSelection", "DirectionActions", "ColorActions", "OkCancelActions"],
			{
				"pageUp": self.prevPage,
				"pageDown": self.nextPage,
				"prevPage": self.prevPage,
				"nextPage": self.nextPage,
				"left": self.prevPage,
				"right": self.nextPage,
				"zapUp": self.prevPage,
				"zapDown": self.nextPage,
				"prevEvent": self.prevPage,
				"nextEvent": self.nextPage,
				"historyBack": self.prevPage,
				"historyNext": self.nextPage,
				"LeftPressed": self.prevPage,
				"RightPressed": self.nextPage,
				"switchChannelUp": self.prevPage,
				"switchChannelDown": self.nextPage,
				"openServiceList": self.nextPage,
				"toggleShow": self.closeScreen,
				"hide": self.hdsIesire,
				"ok": self.closeScreen,
				"cancel": self.hdsIesire,
				"red": self.closeScreen,
				"green": self.closeScreen,
				"yellow": self.closeScreen,
				"blue": self.closeScreen,
				# arrow release and hold (keymap.xml, DirectionActions, flags b / r): pass through, as before, but
				# without the "unknown action" row in the log
				"upUp": _treci,
				"downUp": _treci,
				"leftUp": _treci,
				"rightUp": _treci,
				"leftRepeated": _treci,
				"rightRepeated": _treci,
			},
			-2
		)
		# up / down, OK, EXIT, colors, INFO, EPG and REC, with priority -3, so before the map above: on the guide page,
		# tracks (3) and access (4). Functions return 0 when the key has no function on the current page, and the key
		# passes through (OK and EXIT close the bar, colors close it, INFO and REC go to the bottom bar). Holding
		# down (upRepeated) moves one row at a time. Digits are not caught: they change the channel.
		self["HdsAfisajActions"] = _HartaTacuta(
			["DirectionActions", "OkCancelActions", "ColorActions", "InfobarEPGActions", "HdsInfobarActions", "InfobarInstantRecord"],
			{
				"up": self.hdsSus,
				"down": self.hdsJos,
				"upRepeated": self.hdsSus,
				"downRepeated": self.hdsJos,
				"ok": self.hdsOk,
				"cancel": self.hdsInapoi,
				"red": self.hdsRosu,
				"instantRecord": self.hdsRec,
				"green": self.hdsTemporizator,
				"yellow": self.hdsGhidCanal,
				"ghidProgram": self.hdsGhidCanal,
				"blue": self.hdsGhidToate,
				"showEventInfo": self.hdsInfo,
			},
			-3
		)

		events = {
			iPlayableService.evUpdatedEventInfo: self.getEvent,
			iPlayableService.evStart: self.__evStart,
		}
		ev_tags = getattr(iPlayableService, "evUpdateTags", None)
		if ev_tags is not None:
			events[ev_tags] = self.getEvent
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=events)

		if C is not None and hasattr(C, "epg_keys_on"):
			C.epg_keys_on(True)

		self.onShow.append(self.__onShow)
		self.onHide.append(self.__onHide)
		self._hdsVizibilCeas = eTimer()
		self._hdsVizibilCeas.callback.append(self._hdsVizibilTic)
		self._hdsVizibilCoada = []
		getattr(self, "onClose", []).append(self._hdsVizibilInchide)
		from collections import OrderedDict
		self._hdsPaginaCoada = OrderedDict()
		self._hdsPaginaLegaturi = []
		self._hdsPaginaPornit = False
		self._hdsPaginaInchis = False
		self._hdsPaginaRestanta = False
		self._hdsPaginaCeas = eTimer()
		self._hdsPaginaCeas.callback.append(self._hdsPaginaTic)
		getattr(self, "onLayoutFinish", []).append(self._hdsPaginaLeaga)
		getattr(self, "onClose", []).append(self._hdsPaginaInchide)
		# (getattr: false screens of PC probes do not have the list)
		getattr(self, "onLayoutFinish", []).append(self._randuriTextMarit)
		getattr(self, "onLayoutFinish", []).append(self._caseteMarite)
		getattr(self, "onLayoutFinish", []).append(self._leagaAfisGhid)
		getattr(self, "onClose", []).append(self._inchideAfisGhid)

	def _leagaAfisGhid(self):
		import skin
		self._inchideAfisGhid()
		if _stratLocal(self):
			# One poster layer per screen: the carried local layer keeps its look, made in step with its texts.
			_sincronStratLocal(type(self))
			return
		if C is None or not self._areDescriere or getattr(skin, "altSkinActiv", lambda: False)():
			return
		from Components.config import config
		self._afisGhid = _AfisGhid(self, config.usage.hds_postere)
		self._afisGhid._on_page()

	def _inchideAfisGhid(self):
		if self._afisGhid is not None:
			self._afisGhid.inchide()
			self._afisGhid = None

	# rows aligned at the top in a strip (tracks page): HdsInfo converter name
	RANDURI_IN_BANDA = ("SelAudio", "SelSub", "SelExtra", "HbbtvRow")

	def show(self):
		import skin
		if getattr(skin, "altSkinActiv", lambda: False)():
			return Screen.show(self)
		if (self.shown and self.already_shown) or not self.instance:
			return
		self.shown = self.already_shown = True
		self.instance.show()
		for functie in self.onShow:
			functie()
		self._hdsVizibilPregateste(True)

	def hide(self):
		import skin
		if getattr(skin, "altSkinActiv", lambda: False)():
			return Screen.hide(self)
		if not self.shown or not self.instance:
			return
		self.shown = False
		self.instance.hide()
		for functie in self.onHide:
			functie()
		self._hdsVizibilPregateste(False)

	def _hdsVizibilPregateste(self, arata):
		from Components.GUIComponent import GUIComponent
		from Components.Sources.Source import Source
		self._hdsVizibilCeas.stop()
		# A quick show/hide replaces the old queue. Each renderer
		# reaches the last requested state, including the one not yet activated.
		coada = []
		for val in list(self.values()) + self.renderer:
			if not isinstance(val, (GUIComponent, Source)):
				continue
			# Only known proprietary renderers have the notification
			# moved. Widgets added by plugins keep their synchronous contract.
			if type(val).__module__ in ("Components.Renderer.Label", "Components.Renderer.FixedLabel", "Components.Renderer.Progress", "Components.Renderer.Pixmap", "Components.Renderer.Picon"):
				coada.append(val)
			elif arata:
				val.onShow()
			else:
				val.onHide()
		self._hdsVizibilCoada = coada
		self._hdsVizibilArata = arata
		self._hdsVizibilCeas.start(1, True)

	def _hdsVizibilTic(self):
		from Tools.HdsRaspunsTaste import cedeaza_interfata, limita_s
		if cedeaza_interfata(self._hdsVizibilCeas):
			return
		inceput = time.monotonic()
		for _i in range(4):
			if not self._hdsVizibilCoada:
				return
			val = self._hdsVizibilCoada.pop(0)
			if self._hdsVizibilArata:
				val.onShow()
			else:
				val.onHide()
			if time.monotonic() - inceput >= limita_s(.002, .006):
				break
		if self._hdsVizibilCoada:
			self._hdsVizibilCeas.start(1, True)

	def _hdsVizibilInchide(self):
		self._hdsVizibilCeas.stop()
		self._hdsVizibilCoada = []

	def _hdsPaginaLeaga(self):
		"""Page notifications are drawing, not service changes. A tick
		converter, including at page_start/page_stop, without changing the common API.
		"""
		import skin
		if self._hdsPaginaLegaturi:
			self._hdsPaginaInchide()
		if getattr(skin, "altSkinActiv", lambda: False)():
			self._hdsPaginaInchide()
			return
		self._hdsPaginaInchis = False
		vazute = set(id(c) for c, _n, _vechi, _nou in self._hdsPaginaLegaturi)
		coada = list(self.renderer)
		while coada:
			conv = coada.pop()
			if id(conv) in vazute:
				continue
			vazute.add(id(conv))
			coada.extend(getattr(conv, "sources", ()) or ())
			if type(conv).__module__ != "Components.Converter.HdsInfo" or getattr(conv, "_fn", None) == "PageTick":
				continue
			# Static titles do not read the service and are shown in the first frame.
			if getattr(conv, "_label", None) is not None and not getattr(conv, "_filters", ()) and getattr(conv, "_ifvalue", None) is None:
				continue
			if getattr(conv, "_hdsPaginaProprietar", None) is not None:
				continue
			for nume in ("_on_page", "_on_refresh"):
				vechi = getattr(conv, nume, None)
				if not callable(vechi) or getattr(vechi, "__module__", None) != "Components.Converter.HdsInfo":
					continue
				conv._hdsPaginaProprietar = self
				def amana(*args, _conv=conv, _vechi=vechi):
					if self._hdsPaginaInchis:
						return _vechi(*args)
					# The last change of the same converter wins. Page data has already
					# been changed synchronously in HdsCommon.
					self._hdsPaginaCoada[id(_conv)] = (_vechi, args)
					if not self._hdsPaginaPornit:
						self._hdsPaginaPornit = True
						self._hdsPaginaCeas.start(1, True)
				amana.hdsCheie = id(conv)
				setattr(conv, nume, amana)
				self._hdsPaginaLegaturi.append((conv, nume, vechi, amana))
				if nume == "_on_page":
					amana()

	def _hdsPaginaTic(self):
		self._hdsPaginaPornit = False
		if self._hdsPaginaInchis or not self._hdsPaginaCoada:
			return
		from Tools.HdsRaspunsTaste import cedeaza_interfata
		if cedeaza_interfata(self._hdsPaginaCeas):
			self._hdsPaginaPornit = True
			return
		_cheie, (functie, args) = self._hdsPaginaCoada.popitem(last=False)
		try:
			functie(*args)
		except Exception as eroare:
			print("[SecondInfoBar] notificarea paginii: %s" % type(eroare).__name__)
		finally:
			if not self._hdsPaginaInchis and self._hdsPaginaCoada:
				self._hdsPaginaPornit = True
				self._hdsPaginaCeas.start(1, True)

	def _hdsPaginaServiciu(self):
		# EvStart can come after a new service notification. We replace
		# all photos with a request that reads the current service on tick.
		coada = self._hdsPaginaCoada
		if not getattr(self, "shown", True) and not self._hdsPaginaInchis:
			# VIT2212A: with the bar hidden, only what was already waiting reads the new service. Requests for all ~270 texts were queued at every
			# channel change and then worked through one by one; the texts of the pages are read again anyway when their page
			# is shown (HdsCommon.page_start), and the others are asked at the next showing (_hdsPaginaRestante)
			self._hdsPaginaRestanta = True
			if coada:
				asteapta = set(coada)
				coada.clear()
				for conv, nume, vechi, nou in self._hdsPaginaLegaturi:
					if nume == "_on_page" and nou.hdsCheie in asteapta and conv._on_page is nou:
						coada[nou.hdsCheie] = (vechi, ())
				if coada and not self._hdsPaginaPornit:
					self._hdsPaginaPornit = True
					self._hdsPaginaCeas.start(1, True)
			return
		coada.clear()
		if self._hdsPaginaInchis:
			return
		self._hdsPaginaRestanta = False
		# VIT2112A: queued here, as `amana` does, without its call for each of the ~270 texts of the pages at every channel change
		for conv, nume, vechi, nou in self._hdsPaginaLegaturi:
			if nume == "_on_page" and conv._on_page is nou:
				coada[nou.hdsCheie] = (vechi, ())
		if coada and not self._hdsPaginaPornit:
			self._hdsPaginaPornit = True
			self._hdsPaginaCeas.start(1, True)

	def _hdsPaginaRestante(self):
		"""At showing, after channel changes made with the bar hidden: the texts that belong to no page (page_start asks the others)."""
		if not self._hdsPaginaRestanta:
			return
		self._hdsPaginaRestanta = False
		if self._hdsPaginaInchis:
			return
		coada = self._hdsPaginaCoada
		for conv, nume, vechi, nou in self._hdsPaginaLegaturi:
			if nume == "_on_page" and not getattr(conv, "_page", 0) and nou.hdsCheie not in coada and conv._on_page is nou:
				coada[nou.hdsCheie] = (vechi, ())
		if coada and not self._hdsPaginaPornit:
			self._hdsPaginaPornit = True
			self._hdsPaginaCeas.start(1, True)

	def _hdsPaginaInchide(self):
		self._hdsPaginaInchis = True
		self._hdsPaginaCeas.stop()
		self._hdsPaginaCoada.clear()
		for conv, nume, vechi, nou in self._hdsPaginaLegaturi:
			if getattr(conv, nume, None) is nou:
				setattr(conv, nume, vechi)
			if getattr(conv, "_hdsPaginaProprietar", None) is self:
				del conv._hdsPaginaProprietar
		self._hdsPaginaLegaturi = []

	def _randuriTextMarit(self):
		"""Enlarged text (Text size over 100 %): rows of lists on the tracks page (SelAudio, SelSub, SelExtra) and
		the HbbTV row are labels aligned at the top, with 4 px below the top edge of their strip (strip: label height
		+ 4). With enlarged font, the baseline dropped below the strip, and the bottom half of letters was cut (from
		115 %). The label moves up until the baseline sits at 2 px above the bottom edge of the strip (font ascender: 1,
		08 x size, for all skin fonts) and grows as much as the font row, so that tails (g, p) are also visible. At 100
		% nothing changes."""
		try:
			from Components import HdsMarireText as M
			if not M.marit():
				return
			from enigma import ePoint, eSize
			for r in self.renderer:
				arg = str(getattr(getattr(r, "source", None), "converter_arguments", "") or "")
				inst = getattr(r, "instance", None)
				if inst is None or arg.split(",")[0] not in self.RANDURI_IN_BANDA:
					continue
				# place in skin (Components/GUISkin may have already increased the box, HdsMarireText.potrivesteInaltimile)
				x0, y0, l0, h0 = getattr(r, "hdsLocSkin", None) or (inst.position().x(), inst.position().y(),
					inst.size().width(), inst.size().height())
				m = M.marimeFont(inst)
				asc = m * 108 // 100
				y = min(y0, y0 + h0 - 2 - asc)
				h = max(h0 + y0 - y, asc + m * 31 // 100 + 2)
				inst.move(ePoint(x0, y))
				inst.resize(eSize(l0, h))
		except Exception as e:
			print("[SecondInfoBar] textul marit: %s" % e)

	# multi-line page labels: program description (guide), processor mode and frequency
	# time (receiver), audio status and why (tracks): converter name
	CASETE_PE_RANDURI = ("EpgSelLong", "CpuMod", "CpuTrepte", "SoundState", "SoundWhy")
	# how much remains free above the text below (or the bottom edge of the page)
	LOC_SUB_CASETA = 4

	def _caseteMarite(self):
		"""Enlarged text (Text size over 100 %): a multi-line label kept its skin box, made for rows at 100 %,
		so the last row was seen half-cut (description in guide at 115 %, frequency time at 115 and 130 %) or went
		over the text below it (audio status at 130 %). Now the box holds only full rows (font row, as at
		ScrollLabel) and, where there is room below it on the page (until the next text in the column or until
		the end of page separators), it grows; audio status has room for two rows, and the explanation below
		it moves down. The rest of the description is read as before with INFO (full description, by pages).
		Boxes do not depend on text: they fit once, at layout. At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as M
			if not M.marit():
				return
			from enigma import ePoint, eSize, fontRenderClass
			casete = {}
			pagini = []   # (page, x, y, width, height) from skin, for neighbors below
			jos = {}
			for r in self.renderer:
				arg = _argumenteConvertor(r)
				inst = getattr(r, "instance", None)
				if inst is None or not arg:
					continue
				parti = arg.split(",")
				loc = getattr(r, "hdsLocSkin", None) or (inst.position().x(), inst.position().y(), inst.size().width(),
					inst.size().height())
				if parti[0] == "Page" and len(parti) > 1:
					jos[parti[1]] = max(jos.get(parti[1], 0), loc[1] + loc[3])
					continue
				pag = [p[1:] for p in parti[1:] if len(p) > 1 and p[0] == "P" and p[1:].isdigit()]
				if not pag:
					continue
				pagini.append((pag[0], loc[0], loc[1], loc[2], loc[3]))
				if parti[0] in self.CASETE_PE_RANDURI and hasattr(inst, "calculateSize"):
					casete[parti[0]] = (inst, pag[0], loc)

			def limita(pag, x, l, y_jos):
				"""y up to which a box can grow: first text below in its column, on the same page, or the end
				of page separators (otherwise the bottom edge of the screen)"""
				sus = [jos.get(pag) or self.instance.size().height()]
				for p, ox, oy, ol, oh in pagini:
					if p == pag and oy >= y_jos and ox < x + l and ox + ol > x:
						sus.append(oy)
				return min(sus) - self.LOC_SUB_CASETA

			def randuri(inst, x, y, l, inalt, minim=1):
				"""box at (x, y), with as many full rows as fit in `inalt` (at least `minim`): n font rows (the last
				one with its tails), plus at most one-sixth of a row when there is room, but never enough to see the
				beginning of the next row -> height set"""
				rand = int(fontRenderClass.getInstance().getLineHeight(inst.getFont()) or M.marimeFont(inst) * 4 // 3)
				inalt = int(inalt)
				n = max(minim, inalt // rand)
				h = max(n * rand, min(inalt, n * rand + rand // 6))
				inst.move(ePoint(x, y))
				inst.resize(eSize(l, h))
				return h

			for nume in ("EpgSelLong", "CpuMod", "CpuTrepte"):
				if nume in casete:
					inst, pag, (x, y, l, h) = casete[nume]
					randuri(inst, x, y, l, limita(pag, x, l, y + h) - y)
			if "SoundState" in casete:
				inst, pag, (x, y, l, h) = casete["SoundState"]
				de_jos = casete.get("SoundWhy")
				if de_jos is not None and de_jos[1] == pag and de_jos[2][1] >= y + h:
					# status (at most two rows) and explanation below it, with the distance from the skin between them
					jx, jy, jl, jh = de_jos[2]
					h2 = randuri(inst, x, y, l, h, 2)
					y2 = max(jy, y + h2 + (jy - (y + h)))
					randuri(de_jos[0], jx, y2, jl, limita(pag, jx, jl, jy + jh) - y2)
				else:
					randuri(inst, x, y, l, limita(pag, x, l, y + h) - y)
		except Exception as e:
			print("[SecondInfoBar] casetele cu textul marit: %s" % e)

	def __onShow(self):
		self["SecondInfoBarActions"].doBind()
		self["HdsAfisajActions"].doBind()
		from Components.config import config
		usage = getattr(config, "usage", None)
		aspect = getattr(getattr(usage, "hds_aspect_postere", None), "value", None)
		if aspect in ("lateral", "acum_urmeaza") and usage.hds_postere.value:
			from Screens.HdsAspectLateral import detaliiLaterale
			detaliiLaterale(self, aspect)
		self._descriereInchide()
		if C is not None:
			try:
				service = self.session.nav.getCurrentService()
				C.page_start(C.Reader(_HdsSursaServiciu(service), None))
			except Exception:
				pass
		if getattr(self, "_hdsPaginaRestanta", False):
			self._hdsPaginaRestante()
		self.getEvent()

	def __onHide(self):
		if self._afisGhid is not None:
			self._afisGhid.ascunde()
		if hasattr(self["SecondInfoBarActions"], "bound") and self["SecondInfoBarActions"].bound:
			self["SecondInfoBarActions"].doUnbind()
		if getattr(self["HdsAfisajActions"], "bound", False):
			self["HdsAfisajActions"].doUnbind()
		self._descriereInchide()
		if C is not None:
			try:
				C.page_stop()
			except Exception:
				pass

	def __evStart(self):
		# A guide notification prepared for the previous service must not
		# overwrite data received synchronously from the new service.
		self._hdsPaginaServiciu()
		self._descriereInchide()
		if self._afisGhid is not None:
			self._afisGhid.ascunde()
			self.getEvent()

	# The page changes only from the keys above (left / right and others set on prevPage / nextPage) and remains
	# in place; the screen closes only with OK, EXIT and keys set on closeScreen.
	def nextPage(self):
		self._descriereInchide()
		if C is None:
			return
		try:
			C.page_step(1)
		except Exception as e:
			print("[SecondInfoBar] pagina: %s" % e)

	def prevPage(self):
		self._descriereInchide()
		if C is None:
			return
		try:
			C.page_step(-1)
		except Exception as e:
			print("[SecondInfoBar] pagina: %s" % e)

	# ---------------------------------------------------------------- reader and current page

	def _cititor(self):
		try:
			return C.Reader(_HdsSursaServiciu(self.session.nav.getCurrentService()), None)
		except Exception:
			return None

	def _pagina(self):
		try:
			return C.page_active() if C is not None else 0
		except Exception:
			return 0

	def _ghid(self):
		"""Service reader when the guide page is on screen and the skin draws the list; otherwise None."""
		if C is None or not hasattr(C, "epg_keys_work"):
			return None
		r = self._cititor()
		try:
			if r is not None and C.epg_keys_work(r):
				return r
		except Exception:
			pass
		return None

	# ---------------------------------------------------------------- sus / jos

	def _hdsMuta(self, d):
		pagina = self._pagina()
		if pagina == getattr(C, "EPG_PAGE", 5):
			r = self._ghid()
			if r is None:
				return
			if self._descriere:
				try:
					if d < 0:
						self["hdsEpgText"].pageUp()
					else:
						self["hdsEpgText"].pageDown()
					C.page_touch()
				except Exception:
					pass
				return
			try:
				if C.epg_move(r, d):
					C.page_refresh(C.EPG_PAGE)
			except Exception as e:
				print("[SecondInfoBar] ghid: %s" % e)
			return
		if pagina == 4 and hasattr(C, "ca_scroll"):
			r = self._cititor()
			try:
				if r is not None and C.ca_scroll(r, d):
					C.page_touch()
					C.page_refresh(4)
			except Exception as e:
				print("[SecondInfoBar] acces: %s" % e)
			return
		if pagina == getattr(C, "SEL_PAGE", 3) and hasattr(C, "sel_move"):
			r = self._cititor()
			try:
				if r is not None and C.sel_move(r, d):
					C.page_touch()
					C.page_refresh()
			except Exception as e:
				print("[SecondInfoBar] cursor: %s" % e)
		# other page: up / down do nothing (do not change page or channel)

	def hdsSus(self):
		self._hdsMuta(-1)

	def hdsJos(self):
		self._hdsMuta(1)

	# ---------------------------------------------------------------- OK, EXIT, INFO

	def hdsOk(self):
		pagina = self._pagina()
		if pagina == getattr(C, "EPG_PAGE", 5):
			r = self._ghid()
			if r is None:
				return 0
			if self._descriere:
				return self._meniuEmisiune(r)
			if C.epg_moved() or C.optiune_usage("hds_bara_epg_ok_descriere", False):
				self._descriereArata(r)
				return None
			return 0  # cursor did not move: OK closes the bar, as before
		if pagina == getattr(C, "SEL_PAGE", 3) and hasattr(C, "sel_ok"):
			r = self._cititor()
			if r is None:
				return 0
			try:
				if C.sel_ok(r, getattr(self, "hdsProprietar", None)):
					C.page_refresh()
			except Exception as e:
				print("[SecondInfoBar] alegere: %s" % e)
			return None
		return 0

	def hdsInapoi(self):
		# EXIT removes the lock even if the description consumes the key before the close map.
		proprietar = getattr(self, "hdsProprietar", None)
		if proprietar is not None:
			proprietar.hdsScoateFixarea()
		if self._descriere:
			self._descriereInchide()
			return None
		return 0

	def hdsInfo(self):
		r = self._ghid()
		if r is None:
			return 0
		if self._descriere:
			if _E is not None and self._hdsTradus and not _E.esteOriginal():
				_E.arataOriginal(True)
				self._descriereArata(r)
				return None
			self._descriereInchide()
		else:
			self._descriereArata(r)
		return None

	def hdsTraducereEpg(self):
		"""Components/HdsTraducereEpg.py: a translation arrived (or the original was requested): description rewritten"""
		if getattr(self, "_descriere", False) and getattr(self, "shown", False):
			r = self._ghid()
			if r is not None:
				self._descriereArata(r)

	def _descriereText(self, r):
		ev = C.epg_event(r)
		if not ev:
			return ""
		texte = [ev["name"], ev["short"], ev["ext"]]
		nota = ""
		self._hdsTradus = False
		if _E is not None:
			stari = []
			traduse = []
			for fel, t in zip(("titlu", "scurta", "lunga"), texte):
				text, stare = _E.traducere(fel, t, self, False)
				traduse.append(text)
				stari.append(stare)
			if _E.STARE_ORIGINAL in stari:
				nota = _("Textul original, netradus. INFO: închide.")
			elif _E.STARE_TRADUS in stari:
				self._hdsTradus = True
				texte = traduse
				nota = _("Tradus automat. INFO: textul original.")
		# translation row at the top, near the time: long description would hide it at the end
		parti = [texte[0], C.event_line(ev)] + ([nota] if nota else [])
		for t in (texte[1], texte[2]):
			if t and t not in parti:
				parti.append("")
				parti.append(t)
		return C.out("\n".join([p for p in parti if p is not None]))

	def _descriereArata(self, r):
		if not self._areDescriere:
			return
		text = self._descriereText(r)
		if not text:
			return
		try:
			self["hdsEpgText"].setText(text)
			self["hdsEpgText"].show()
			self._descriere = True
			C.page_touch()
			self._ajutorGhid(True)
		except Exception as e:
			print("[SecondInfoBar] descriere: %s" % e)

	def _descriereInchide(self):
		era = self._descriere
		self._descriere = False
		self._hdsTradus = False
		if _E is not None:
			_E.arataOriginal(False)
		if self._areDescriere:
			try:
				self["hdsEpgText"].hide()
			except Exception:
				pass
		if era:
			self._ajutorGhid(False)

	def _ajutorGhid(self, descriere):
		"""Guide help row (HdsInfo EpgHelp) says what OK does now: program menu in description."""
		try:
			if hasattr(C, "epg_desc_set"):
				C.epg_desc_set(descriere)
				C.page_refresh(C.EPG_PAGE)
		except Exception as e:
			print("[SecondInfoBar] ajutor: %s" % e)

	# ---------------------------------------------------------------- screens opened from the bar and the way back

	def _proprietar(self):
		return getattr(self, "hdsProprietar", None)

	def _reluare(self, sref, eid):
		"""Function to call when the screen opened from the bar closes: the bar returns to the guide, on program `eid`, if the
		program is still `sref`."""
		prop = self._proprietar()

		def la_final(*args):
			try:
				C.page_resume_set(sref, eid)
				cur = self.session.nav.getCurrentlyPlayingServiceReference()
				if cur is None or C.norm_ref(cur.toString()) != C.norm_ref(sref):
					return
				if prop is not None and hasattr(prop, "hdsArataADoua"):
					prop.hdsArataADoua()
			except Exception as e:
				print("[SecondInfoBar] revenire: %s" % e)
		return la_final

	def _reluareDupaInchidere(self, dlg, la_final):
		"""For screens opened by the bottom bar (without callback from us): after closing them, when the bottom bar
		has returned, la_final is called (a 0 ms clock, after Session.processDelay)."""
		def inchis():
			t = eTimer()
			t.callback.append(la_final)
			self._reiaTimer = t
			t.start(0, True)
		try:
			if dlg is not None and dlg is not self._proprietar():
				dlg.onClose.append(inchis)
		except Exception as e:
			print("[SecondInfoBar] revenire: %s" % e)

	def _nota(self, cheie, text):
		try:
			C.epg_note_set(C.tr(cheie).replace(u"{0}", C.u(text)))
			C.page_refresh(C.EPG_PAGE)
		except Exception:
			pass

	def _intreaba(self, la_final, intrebare, da):
		from Screens.MessageBox import MessageBox

		def raspuns(ok):
			if ok:
				try:
					da()
				except Exception as e:
					print("[SecondInfoBar] temporizator: %s" % e)
			la_final()
		self.session.openWithCallback(raspuns, MessageBox, intrebare, MessageBox.TYPE_YESNO)

	def _scoate(self, la_final, t):
		from Components import HdsTemporizare as T
		nume = T.nume_scurt(t)
		prop = self._proprietar()

		def da():
			lista = getattr(prop, "recording", None)
			if isinstance(lista, list) and t in lista:
				lista.remove(t)
			if T.scoate(t, anunta=True):
				self._nota("epg_timer_removed", nume)
		self._intreaba(la_final, _("Scoți temporizatorul pentru %s?") % nume, da)

	def _suprapunere(self, la_final, suprapuse):
		"""Directly set timer overlaps with others: image window for overlays."""
		from Components import HdsTemporizare as T
		from Screens.TimerEdit import TimerSanityConflict

		def raspuns(ans):
			if ans and ans[0]:
				try:
					rez, alte = T.pune(ans[1], anunta=True)
					if rez == T.REZULTAT_SUPRAPUS:
						self.session.openWithCallback(raspuns, TimerSanityConflict, alte)
						return
					self._nota("epg_rec_set", T.nume_scurt(ans[1]))
				except Exception as e:
					print("[SecondInfoBar] suprapunere: %s" % e)
			la_final()
		self.session.openWithCallback(raspuns, TimerSanityConflict, suprapuse)

	# ---------------------------------------------------------------- culorile, REC, EPG

	def _live(self):
		"""(reader, selected event) on guide; event is None when service is not live (playback) or has no
		schedule; (None, None) when key is not applicable here."""
		r = self._ghid()
		if r is None:
			return None, None
		try:
			if not C.epg_live(r):
				return r, None
			return r, C.epg_event(r)
		except Exception:
			return r, None

	def hdsRosu(self):
		res = self.hdsInregistrare()
		self["HdsAfisajActions"].rosu = time.time() if res != 0 else 0.0
		return res

	def hdsRec(self):
		# On "dreambox remote control (native)", red outputs "red" on press and "instantRecord" on release (keymap.xml,
		# InfobarInstantRecord, flags b). A single press on red does not work twice: the second would immediately ask to
		# remove the just-added recording. The release is consumed here so the bottom bar does not start recording
		# either. The REC key (flags m) does not follow a red press, so it works.
		harta = self["HdsAfisajActions"]
		if harta.rosu and 0.0 <= time.time() - harta.rosu < ROSU_RIDICARE_S:
			harta.rosu = 0.0
			return None
		harta.rosu = 0.0
		return self.hdsInregistrare()

	def hdsInregistrare(self):
		r, ev = self._live()
		if r is None:
			return 0
		if ev:
			self._faInregistrare(r.sref(), ev)
		return None  # no schedule: key does nothing on guide

	def _faInregistrare(self, sref, ev):
		from Components import HdsTemporizare as T
		la_final = self._reluare(sref, ev["id"])
		# HDSatelit 0.3.0: a DVB-T2 program / DAB+ station from satellite cannot be recorded yet: limit stated
		# on the spot, not overlap window (RecordTimer.record returns the refused timer as "overlap")
		from Components import HdsInregistrariProgramate as HIP
		if HIP.felNeinregistrabil(sref):
			from Screens.MessageBox import MessageBox
			self.session.openWithCallback(la_final, MessageBox, HIP.mesajNeinregistrabil(sref, _), MessageBox.TYPE_INFO)
			return
		t = T.cauta(sref, ev)
		if t is not None:
			self._scoate(la_final, t)
			return
		prop = self._proprietar()
		if T.e_acum(ev, C._now()):
			if prop is None or not hasattr(prop, "startInstantRecording"):
				return
			inainte = len(getattr(prop, "recording", []))
			dlg_inainte = self.session.current_dialog
			prop.startInstantRecording(limitEvent=True)
			if len(getattr(prop, "recording", [])) > inainte:
				self._nota("epg_rec_now", ev["name"])
			if self.session.current_dialog is not dlg_inainte:
				# overlap window opened by bottom bar: bar returns after it
				self._reluareDupaInchidere(self.session.current_dialog, la_final)
			return
		rez, x = T.inregistreaza(sref, ev)
		if rez == T.REZULTAT_PUS:
			self._nota("epg_rec_set", T.nume_scurt(x))
		elif rez == T.REZULTAT_SUPRAPUS:
			self._suprapunere(la_final, x)

	def hdsTemporizator(self):
		r, ev = self._live()
		if r is None:
			return 0
		if ev:
			self._faTemporizator(r.sref(), ev)
		return None

	def _faTemporizator(self, sref, ev):
		from Components import HdsTemporizare as T
		la_final = self._reluare(sref, ev["id"])
		t = T.cauta(sref, ev)
		if t is not None:
			self._scoate(la_final, t)
			return
		nume = ev["name"]

		def gata(pus):
			if pus:
				self._nota("epg_timer_set", nume)
			la_final()
		try:
			T.pune_din_fereastra(self.session, sref, ev, gata)
		except Exception as e:
			print("[SecondInfoBar] temporizator: %s" % e)

	def hdsGhidCanal(self):
		r, ev = self._live()
		if r is None:
			return 0
		if ev:
			self._faGhidCanal(r.sref(), ev)
		return None

	def _faGhidCanal(self, sref, ev):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return
		try:
			from Screens.EpgSelection import EPGSelection
			dlg = self.session.openWithCallback(self._reluare(sref, ev["id"]), EPGSelection, ref)
			if ev.get("id", -1) >= 0:
				dlg["list"].moveToEventId(ev["id"])
		except Exception as e:
			print("[SecondInfoBar] ghidul canalului: %s" % e)

	def hdsGhidToate(self):
		r, ev = self._live()
		if r is None:
			return 0
		if ev:
			self._faGhidToate(r.sref(), ev)
		return None

	def _faGhidToate(self, sref, ev):
		prop = self._proprietar()
		if prop is None or not hasattr(prop, "openMultiServiceEPG"):
			return
		try:
			inainte = self.session.current_dialog
			prop.openMultiServiceEPG()
			if self.session.current_dialog is not inainte:
				self._reluareDupaInchidere(self.session.current_dialog, self._reluare(sref, ev["id"]))
		except Exception as e:
			print("[SecondInfoBar] ghidul tuturor canalelor: %s" % e)

	def _meniuEmisiune(self, r):
		"""OK in description: what can be done with the selected event, so everything is handled only by arrows and OK. Service
		and event are remembered here: while the menu is open, the bar is hidden and its cursor is cleared."""
		r, ev = self._live()
		if r is None or not ev:
			self._descriereInchide()
			return None
		from Components import HdsTemporizare as T
		from Screens.ChoiceBox import ChoiceBox
		sref = r.sref()
		lista = []
		if T.cauta(sref, ev) is not None:
			lista.append((_("Scoate temporizatorul"), "scoate"))
		else:
			lista.append((_("Înregistrează"), "inregistreaza"))
			lista.append((_("Pune temporizator"), "temporizator"))
		lista.append((_("Ghidul canalului"), "ghid"))
		lista.append((_("Ghidul tuturor canalelor"), "toate"))

		def ales(raspuns):
			fel = raspuns[1] if raspuns else None
			try:
				if fel in ("scoate", "inregistreaza"):
					self._faInregistrare(sref, ev)
					if fel == "inregistreaza" and self.session.current_dialog is self._proprietar():
						self._reluare(sref, ev["id"])()
				elif fel == "temporizator":
					self._faTemporizator(sref, ev)
				elif fel == "ghid":
					self._faGhidCanal(sref, ev)
				elif fel == "toate":
					self._faGhidToate(sref, ev)
				else:
					self._reluare(sref, ev["id"])()
			except Exception as e:
				print("[SecondInfoBar] meniul emisiunii: %s" % e)
		# menu title bar: when the event is and on which channel ("Today 21:45 · Das Erste HD"); read before
		# opening, because the hidden bar clears its cursor
		try:
			info = self.session.nav.getCurrentService().info()
			nume = info.getName() if info else ""
			for semn in (u"\x86", u"\x87"):  # DVB accent marks in channel name
				nume = nume.replace(semn, "")
			titlu = C.join([C.epg_when_text(r), nume])
		except Exception:
			titlu = u""
		dlg = self.session.openWithCallback(ales, ChoiceBox, title=C.out(ev["name"]), list=lista)
		try:
			if titlu:
				dlg.setTitle(C.out(titlu))
		except Exception as e:
			print("[SecondInfoBar] meniul emisiunii: %s" % e)
		return None

	def hdsIesire(self):
		# EXIT reached at the closing map also preserves the return from description to guide.
		if self.hdsInapoi() == 0:
			self.closeScreen()

	def closeScreen(self):
		# first bar keeps its timer (InfoBarShowHide.hideTimer); only the second one is hidden here
		self.hide()

	def getEvent(self):
		if self._afisGhid is not None:
			self._afisGhid._on_page()

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['SecondInfoBar.__init__', '_skinAre'])
