# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRandatoareStraine.py: renderers required by external themes, which the image does not have, with the names from XML. They are not own files in
# Components/Renderer, so that a theme package that brings a file with the same name can install without conflict and remain its own
# (Components/HdsTemaExterna.py shows them to the import only when the file does not exist). The module loads only when a screen in the theme
# requests one of them. Since 11.11.2026, names without a file are visible at import and under the HD Satelit theme (Components/Converter/__init__.py),
# for plugins with skin in code; also then: Cover, AudioIcon, SingleEpgList, AnalogClockLCD, RatingIconLabel.
import math
import os
import re
import time

from enigma import eLabel, ePixmap, eCanvas, eRect, eSize, ePoint, gRGB

from Components.Renderer.Renderer import Renderer
from Components.Renderer.Label import Label
from Components.Renderer.Picon import Picon
from Components.VariableText import VariableText
from Components.ScrollLabel import ScrollLabel as _ScrollLabel

MAX_EMISIUNI = 10


class OAWeatherPixmap(Renderer):
	"""Actual icon chosen by weather converter, reloaded only on path change."""
	GUI_WIDGET = ePixmap

	def __init__(self):
		Renderer.__init__(self)
		self._weather_path = None

	def postWidgetCreate(self, instance):
		instance.setScale(1)
		self._weather_path = None
		self.changed((self.CHANGED_DEFAULT,))

	def changed(self, what):
		if self.instance is None:
			return
		filename = "" if what[0] == self.CHANGED_CLEAR else self._filename()
		if filename and filename != self._weather_path:
			from Tools.LoadPixmap import LoadPixmap
			pixmap = LoadPixmap(filename)
			if pixmap is not None:
				self.instance.setPixmap(pixmap)
				self._weather_path = filename
			else:
				filename = ""
		if filename:
			self.instance.show()
		else:
			self._weather_path = None
			self.instance.hide()

	def _filename(self):
		return getattr(self.source, "iconfilename", "")


class XWeatherPixmap(OAWeatherPixmap):
	"""Weather icon from the same proprietary converter."""
	pass


class MSNWeatherPixmap(OAWeatherPixmap):
	"""Historical weather source icon, with same GUI cycle and same proprietary decoding."""
	pass


class NitroPiconUni(OAWeatherPixmap):
	"""Weather code icon, from theme or proprietary service."""
	def __init__(self):
		OAWeatherPixmap.__init__(self)
		self._caleTema = ""

	def applySkin(self, desktop, parent):
		atribute = []
		for a, v in self.skinAttributes or []:
			if a == "path":
				from Tools.Directories import resolveFilename, SCOPE_SKIN_IMAGE
				self._caleTema = resolveFilename(SCOPE_SKIN_IMAGE, v)
			else:
				atribute.append((a, v))
		self.skinAttributes = atribute
		rezultat = Renderer.applySkin(self, desktop, parent)
		self.changed((self.CHANGED_DEFAULT,))
		return rezultat

	def _filename(self):
		code = str(getattr(self.source, "text", ""))
		if self._caleTema and code.isascii() and code.isdigit() and len(code) <= 4:
			cale = os.path.join(self._caleTema, code + ".png")
			if os.path.isfile(cale):
				return cale
		return OAWeatherPixmap._filename(self)


def _evenimente(*nume):
	try:
		from enigma import iPlayableService as P
		return tuple(getattr(P, n) for n in nume if hasattr(P, n))
	except Exception:
		return ()


_EV_CANAL = _evenimente("evStart", "evEnd", "evUpdatedInfo")
_EV_VIDEO = _evenimente("evStart", "evEnd", "evUpdatedInfo", "evVideoSizeChanged", "evVideoProgressiveChanged")


class _Eticheta(Renderer, VariableText):
	GUI_WIDGET = eLabel

	def __init__(self):
		Renderer.__init__(self)
		VariableText.__init__(self)

	def postWidgetCreate(self, instance):
		VariableText.postWidgetCreate(self, instance)

	# MI7 (15.11.2026), like Label.connect (TSR): Renderer.connect already calls changed, so text was requested twice on
	# link. Link like in Element.connect, without the middle request; text is requested once, after complete link.
	# CBS1 (0.7.8): a first request that raises undoes the link, as in Label.connect (Renderer.connectSingleRequest).
	def connect(self, source):
		self.connectSingleRequest(source)


class ScrollLabel(_ScrollLabel, Renderer):
	"""Connect a console source to the same paged widget used by native screens."""

	def __init__(self):
		Renderer.__init__(self)
		_ScrollLabel.__init__(self)
		self._bottom = False

	def applySkin(self, desktop, parent):
		options = _atributeProprii(self, ("autoScroll", "step", "scrollbarRadius"))
		self._bottom = options.get("autoScroll", "").lower() in ("on", "yes", "1", "true")
		return _ScrollLabel.applySkin(self, desktop, parent)

	def changed(self, what):
		text = "" if what[0] == self.CHANGED_CLEAR else getattr(self.source, "text", "")
		self.setText(text, showBottom=self._bottom)


class zInfoEvents(_Eticheta):
	"""Event details for the subtitle search panel."""

	def changed(self, what):
		event = None if what[0] == self.CHANGED_CLEAR else getattr(self.source, "event", None)
		lines = []
		if event is not None:
			for field in ("getEventName", "getShortDescription", "getExtendedDescription"):
				getter = getattr(event, field, None)
				value = getter() if getter else ""
				if value and value not in lines:
					lines.append(value)
		self.text = "\n".join(lines)


class ChannelNumber(_Eticheta):
	"""Number of the played channel, same as on the image bar; nothing when the channel has no number."""

	def changed(self, what):
		if what[0] == self.CHANGED_SPECIFIC and what[1] not in _EV_CANAL:
			return
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
			return
		self.text = self._numar()

	def _numar(self):
		try:
			from enigma import iServiceInformation
			from Components.Converter.HdsInfo import numar_canal
			service = self.source.service
			info = service and service.info()
			sref = info and info.getInfoString(iServiceInformation.sServiceref)
			n = numar_canal(self.source, sref) if sref else 0
			return str(n) if n > 0 else ""
		except Exception:
			return ""


def textMarime(latime, inaltime, progresiv=-1):
	if latime <= 0 or inaltime <= 0:
		return ""
	return "%dx%d%s" % (latime, inaltime, {0: "i", 1: "p"}.get(progresiv, ""))


class VideoSize(_Eticheta):
	"""Size of the played channel image ("1920x1080", with "i" or "p" when decoder says so); nothing without image."""

	def changed(self, what):
		if what[0] == self.CHANGED_SPECIFIC and what[1] not in _EV_VIDEO:
			return
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
			return
		try:
			from enigma import iServiceInformation as I
			service = self.source.service
			info = service and service.info()
			if not info:
				self.text = ""
				return
			self.text = textMarime(info.getInfo(I.sVideoWidth), info.getInfo(I.sVideoHeight),
				info.getInfo(I.sProgressive) if hasattr(I, "sProgressive") else -1)
		except Exception:
			self.text = ""


def randuri(evenimente, n, spatii, eticheta=""):
	"""Text for [(start, title), ...] (excluding current show): at most n rows, with label above."""
	rez = [eticheta] if eticheta else []
	for inceput, titlu in evenimente[:n]:
		if not titlu:
			continue
		rez.append("%s%s%s" % (time.strftime("%H:%M", time.localtime(inceput)), " " * spatii, titlu))
	return "\n".join(rez) if len(rez) > (1 if eticheta else 0) else ""


class NextEpgInfo(_Eticheta):
	"""Upcoming shows of the selected channel in a list, from guide, one per row. NumberOfItems (how many), noLabel (without
	"Next" row), numOfSpaces (spaces between time and title); timeColor is received and set aside (label has a single color)."""

	def __init__(self):
		_Eticheta.__init__(self)
		self.cate = 1
		self.faraEticheta = False
		self.spatii = 2

	def applySkin(self, desktop, parent):
		atribute = []
		for (attrib, value) in self.skinAttributes or []:
			if attrib == "NumberOfItems":
				self.cate = max(1, min(MAX_EMISIUNI, int(value)))
			elif attrib == "noLabel":
				self.faraEticheta = value not in ("0", "")
			elif attrib == "numOfSpaces":
				self.spatii = max(0, min(10, int(value)))
			elif attrib not in ("timeColor", "Wrap"):
				atribute.append((attrib, value))
		self.skinAttributes = atribute
		return Renderer.applySkin(self, desktop, parent)

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
			return
		self.text = self._text()

	def _text(self):
		try:
			from enigma import eEPGCache
			ref = getattr(self.source, "service", None)
			if ref is None or not hasattr(ref, "toString"):
				return ""
			# from now, at most count + 1 (first is the current one)
			gasite = eEPGCache.getInstance().lookupEvent(["IBT", (ref.toString(), 0, -1, 24 * 60)]) or []
			evenimente = [(b, t) for (_i, b, t) in gasite[1:self.cate + 1] if b]
			eticheta = ""
			if not self.faraEticheta:
				try:
					from Components.Converter import HdsCommon as C
					eticheta = C.tr("next")
				except Exception:
					eticheta = ""
			return randuri(evenimente, self.cate, self.spatii, eticheta)
		except Exception:
			return ""


class NextEvents(NextEpgInfo):
	pass


class xtraNxtEvnt(_Eticheta):
	"""Time and title of shows from the guide of the selected service."""

	def __init__(self):
		_Eticheta.__init__(self)
		self._cate = 0
		self._una = 0
		self._ascuns = False
		self._gol = False

	def applySkin(self, desktop, parent):
		atribute = []
		for nume, valoare in self.skinAttributes or []:
			if nume == "nxtEvents":
				try:
					self._cate = max(0, min(MAX_EMISIUNI, int(valoare)))
				except (ValueError, TypeError):
					self._cate = 0
			elif nume == "snglEvent":
				try:
					self._una = int(valoare) if str(valoare).strip() else None
				except (ValueError, TypeError):
					self._una = -1
			else:
				atribute.append((nume, valoare))
		self.skinAttributes = atribute
		rezultat = Renderer.applySkin(self, desktop, parent)
		if not self._ascuns and not self._gol:
			self.text = self._text()
		return rezultat

	def onHide(self):
		self._ascuns = True
		Renderer.onHide(self)

	def onShow(self):
		self._ascuns = False
		Renderer.onShow(self)
		if not self._gol:
			self.text = self._text()

	def changed(self, what):
		self._gol = bool(what and what[0] == self.CHANGED_CLEAR)
		if self._gol:
			self.text = ""
		elif not self._ascuns:
			self.text = self._text()

	def _text(self):
		from Components.HdsGhidTema import referinta
		ref = referinta(self.source)
		if not ref:
			return ""
		try:
			from enigma import eEPGCache
			cache = eEPGCache.getInstance()
			date = cache.lookupEvent(["IBDT", (ref, 0, -1, 24 * 60)]) if cache is not None else []
		except (AttributeError, TypeError, RuntimeError):
			return ""
		if not isinstance(date, (list, tuple)):
			return ""
		acum = time.time()
		evenimente = set()
		for rand in (date or [])[:2048]:
			if not isinstance(rand, (tuple, list)) or len(rand) < 4:
				continue
			inceput, durata, titlu = rand[1:4]
			if type(inceput) is int and 0 <= inceput <= 0xffffffff and type(durata) is int and durata > 0 and isinstance(titlu, str) and titlu:
				evenimente.add((inceput, durata, titlu))
		ordonate = sorted(evenimente)
		viitoare = [e for e in ordonate if e[0] > acum]
		if self._una is None:
			alese = viitoare[:self._cate]
		elif self._una == 0:
			alese = [e for e in ordonate if e[0] <= acum < e[0] + e[1]][-1:]
		elif 1 <= self._una <= MAX_EMISIUNI:
			alese = viitoare[self._una - 1:self._una]
		else:
			alese = []
		return "\n".join("%s - %s" % (time.strftime("%H:%M", time.localtime(e[0])), e[2]) for e in alese)


class qatNxtEvnt(xtraNxtEvnt):
	"""Boxes with time and show title, selected via snglEvent/nxtEvents."""


class VolumeText(_Eticheta):
	"""Current volume as number (0-100), in volume window; source is clock, so it re-reads while window is visible."""

	def changed(self, what):
		try:
			from enigma import eDVBVolumecontrol
			self.text = str(eDVBVolumecontrol.getInstance().getVolume())
		except Exception:
			self.text = ""


class VVolumeText(VolumeText):
	pass


class Volume2Text(VolumeText):
	"""Actual native volume, including zero, for theme clock source."""


class AXBlueVolume(VolumeText):
	"""Volume number, with clock source requested in XML."""


class AXBlueEmptyEpg(Label):
	def __init__(self):
		Label.__init__(self)
		self.emptyText = ""

	def applySkin(self, desktop, parent):
		atribute = []
		for nume, valoare in self.skinAttributes or []:
			if nume == "emptyText":
				self.emptyText = valoare
			else:
				atribute.append((nume, valoare))
		self.skinAttributes = atribute
		rezultat = Label.applySkin(self, desktop, parent)
		self.changed((self.CHANGED_DEFAULT,))
		return rezultat

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
		else:
			text = getattr(self.source, "text", "") or ""
			self.text = text if text.strip() else self.emptyText


class AXBlueNextEvents(NextEpgInfo):
	"""Next three shows from the guide of the reference received via converter."""
	def __init__(self):
		NextEpgInfo.__init__(self)
		self.cate = 3
		self.faraEticheta = True

	def _text(self):
		from Components.HdsGhidTema import referinta
		ref = referinta(self.source)
		if not ref:
			return ""
		try:
			from enigma import eEPGCache
			date = eEPGCache.getInstance().lookupEvent(["BDT", (ref, 0, -1, 24 * 60)]) or ()
			acum = time.time()
			viitoare = [(b, t) for b, d, t in date if b > acum and d > 0 and t]
			return randuri(viitoare, self.cate, self.spatii)
		except (TypeError, ValueError, AttributeError, RuntimeError):
			return ""


class AXBluePrimeTime(_Eticheta):
	def changed(self, what):
		from Components.HdsGhidTema import textSeara
		self.text = "" if what[0] == self.CHANGED_CLEAR else textSeara(self.source)


try:
	# image renderer (Components/Renderer/RunningText.py: movetype, direction, steptime, startdelay ...); VRunningText, name
	# from other themes, is the same renderer
	from Components.Renderer.RunningText import RunningText
except ImportError:
	class RunningText(Label):
		"""Reserve, only if image renderer is missing: a label on one row, text that doesn't fit scrolls automatically from
		eLabel. options attribute is set aside."""

		def applySkin(self, desktop, parent):
			atribute = [(a, v) for (a, v) in (self.skinAttributes or []) if a != "options"]
			if not any(a == "noWrap" for (a, _v) in atribute):
				atribute.append(("noWrap", "1"))
			self.skinAttributes = atribute
			return Label.applySkin(self, desktop, parent)


class AXBlueRunningText(RunningText):
	"""Image's own scrolling, with public options from theme."""


class NitroFHDRun(RunningText):
	"""Scrolling text uses the image's complete own implementation."""


class NitroRoll(RunningText):
	"""Horizontal scrolling of source text, with same stop when hidden."""


class NitroRoll(RunningText):
	"""Scrolling of long service text, on proprietary engine."""


class MaggyRunningText(RunningText):
	"""Proprietary scrolling, including vertical, with suspension and timer release."""


class VRunningText(RunningText):
	pass


class RegularLabel(Label):
	pass


class Rectangle(Renderer):
	"""A solid rectangle, with color from backgroundColor."""
	GUI_WIDGET = eLabel


class PiconBg(Picon):
	"""Channel logo; alphatest and scale remain its own."""


class CiModuleControl(_Eticheta):
	"""Actual CI slots: removal, initialization, module name and slot stopped."""

	def __init__(self):
		_Eticheta.__init__(self)
		from enigma import eTimer
		self._ceas_ci = eTimer()
		self._ceas_ci.callback.append(self._actualizeaza_ci)
		self._vizibil_ci = True
		self._toate_ci = False
		self._culori_ci = {}

	def applySkin(self, desktop, parent):
		atribute = []
		for a, v in self.skinAttributes or []:
			if a == "allVisible":
				self._toate_ci = str(v).lower() not in ("", "0", "false", "no")
			elif a in ("noneColor", "activeColor"):
				try:
					from skin import parseColor
					self._culori_ci[a] = parseColor(v).argb()
				except (ValueError, TypeError, AttributeError):
					pass
			elif a not in ("colors", "useColor"):
				atribute.append((a, v))
		self.skinAttributes = atribute
		rezultat = Renderer.applySkin(self, desktop, parent)
		self._actualizeaza_ci()
		return rezultat

	def postWidgetCreate(self, instance):
		VariableText.postWidgetCreate(self, instance)

	def preWidgetRemove(self, instance):
		self.onHide()

	def onShow(self):
		self._vizibil_ci = True
		Renderer.onShow(self)
		self._actualizeaza_ci()
		self._ceas_ci.start(2000, False)

	def onHide(self):
		self._vizibil_ci = False
		self._ceas_ci.stop()
		Renderer.onHide(self)

	def _actualizeaza_ci(self):
		if self._vizibil_ci:
			self.changed((self.CHANGED_DEFAULT,))

	def changed(self, what):
		if not self._vizibil_ci:
			return
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
			return
		from Components.Converter import HdsCommon as C
		randuri = []
		ui = C._ci_ui()
		for slot in range(C.cam_slots()):
			stare = C._ci_state(ui, slot) if ui is not None else -1
			if stare not in (1, 2) and not self._toate_ci:
				continue
			if stare == 2:
				text = C.ci_module_name(slot)
			else:
				stari = {0: _("no module found"), 1: _("init module"), 3: _("modul oprit")}
				text = "CI %d: %s" % (slot + 1, stari.get(stare, _("indisponibil")))
			culoare = self._culori_ci.get("activeColor" if stare == 2 else "noneColor")
			randuri.append(("\\c%08x%s\\C" % (culoare, text)) if culoare is not None else text)
		self.text = " | ".join(randuri)

	def destroy(self):
		self._ceas_ci.stop()
		if self._actualizeaza_ci in self._ceas_ci.callback:
			self._ceas_ci.callback.remove(self._actualizeaza_ci)
		Renderer.destroy(self)


class NitroCI(CiModuleControl):
	"""CI status from the same image backend, with name requested by XML."""


def _atributeProprii(randator, nume):
	"""Remove renderer attributes from skinAttributes (name -> value dictionary); rest go to widget."""
	proprii, rest = {}, []
	for (a, v) in (randator.skinAttributes or []):
		if a in nume:
			proprii[a] = v
		else:
			rest.append((a, v))
	randator.skinAttributes = rest
	return proprii


def _culoare(text, implicit):
	try:
		from skin import parseColor
		return parseColor(text)
	except Exception:
		return implicit


class Cover(Renderer):
	"""Cover of played or selected movie: <file>.jpg/.png/.jpeg next to movie, then image with folder name, then folder.jpg;
	without cover, element is hidden. Image fits in box."""
	GUI_WIDGET = ePixmap
	EXTENSII = (".jpg", ".png", ".jpeg")

	def __init__(self):
		Renderer.__init__(self)
		self.hdsCoperte = {}
		self.hdsCoperta = None

	def _cale(self):
		s = self.source
		ref = None
		for nume in ("getCurrentServiceReference", "getCurrentServiceRef"):
			f = getattr(s, nume, None)
			if f is not None:
				try:
					ref = f()
				except Exception:
					ref = None
				break
		if ref is None:
			ref = getattr(s, "service", None)
			if ref is not None and not hasattr(ref, "getPath"):
				ref = None
		if ref is None:
			try:
				nav = getattr(s, "navcore", None)
				ref = nav and nav.getCurrentlyPlayingServiceReference()
			except Exception:
				ref = None
		try:
			return ref.getPath() if ref is not None else ""
		except Exception:
			return ""

	def gaseste(self, cale):
		if not cale:
			return ""
		if cale in self.hdsCoperte:
			return self.hdsCoperte[cale]
		if os.path.isdir(cale):
			d = cale.rstrip("/")
			for coada in ("/bdmv", "/video_ts"):
				if d.lower().endswith(coada):
					d = d[:-len(coada)]
			baze = [os.path.join(d, os.path.basename(d)), os.path.join(d, "folder"), d]
		else:
			d = os.path.dirname(cale)
			baze = [os.path.splitext(cale)[0], os.path.join(d, os.path.basename(d)), os.path.join(d, "folder")]
		gasit = next((b + e for b in baze if b for e in self.EXTENSII if os.path.isfile(b + e)), "")
		self.hdsCoperte[cale] = gasit
		return gasit

	def changed(self, what):
		if not self.instance:
			return
		coperta = "" if what[0] == self.CHANGED_CLEAR else self.gaseste(self._cale())
		if coperta == self.hdsCoperta:
			return
		self.hdsCoperta = coperta
		if not coperta:
			self.instance.hide()
			return
		try:
			self.instance.setScale(1)
		except Exception:
			pass
		try:
			self.instance.setPixmapFromFile(coperta)
			self.instance.show()
		except Exception as e:
			print("[Cover] %s: %s" % (coperta, e))
			self.instance.hide()


class AudioIcon(Renderer):
	"""Image <text>.png (e.g., audio codec name given by converter) from path= folder (full path or relative to active
	theme and skin_default); without image, element is hidden."""
	GUI_WIDGET = ePixmap

	def __init__(self):
		Renderer.__init__(self)
		self.path = ""
		self.size = None
		self.hdsImagini = {}
		self.hdsImagine = None

	def applySkin(self, desktop, parent):
		a = _atributeProprii(self, ("path",))
		if "path" in a:
			self.path = os.path.join(a["path"], "")
		for (n, v) in self.skinAttributes:
			if n == "size" and len(v.split(",")) == 2:
				self.size = "x".join(x.strip() for x in v.split(","))
		return Renderer.applySkin(self, desktop, parent)

	def gaseste(self, nume):
		if not nume:
			return ""
		if nume in self.hdsImagini:
			return self.hdsImagini[nume]
		locuri = []
		if self.path.startswith("/"):
			locuri.append(self.path)
		try:
			from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
			locuri.append(os.path.join(resolveFilename(SCOPE_CURRENT_SKIN, ""), self.path))
		except Exception:
			pass
		locuri.append(os.path.join("/usr/share/enigma2/skin_default/", self.path))
		gasit = next((l + nume + ".png" for l in locuri if os.path.isfile(l + nume + ".png")), "")
		self.hdsImagini[nume] = gasit
		return gasit

	def changed(self, what):
		if not self.instance:
			return
		png = "" if what[0] == self.CHANGED_CLEAR else self.gaseste((getattr(self.source, "text", "") or "").strip())
		if not png:
			self.instance.hide()
		else:
			if png != self.hdsImagine:
				self.instance.setPixmapFromFile(png)
			self.instance.show()
		self.hdsImagine = png


class SingleEpgList(_Eticheta):
	"""Shows after the current one, on source channel: "HH:MM Title", one row each, at most maxEvents (default 4)."""

	def __init__(self):
		_Eticheta.__init__(self)
		self.maxEvents = 4

	def applySkin(self, desktop, parent):
		a = _atributeProprii(self, ("maxEvents",))
		try:
			self.maxEvents = max(1, int(a.get("maxEvents", self.maxEvents)))
		except ValueError:
			pass
		return Renderer.applySkin(self, desktop, parent)

	def changed(self, what):
		randuri = []
		try:
			ev = getattr(self.source, "event", None)
			service = getattr(self.source, "service", None)
			if ev is not None and service is not None:
				from enigma import eEPGCache
				ref = service.toString() if hasattr(service, "toString") else str(service)
				for e in (eEPGCache.getInstance().lookupEvent(["IBDT", (ref, 0, -1, -1)]) or [])[1:self.maxEvents + 1]:
					if e[3]:
						randuri.append("%s %s" % (time.strftime("%H:%M", time.localtime(e[1])), e[3]))
		except Exception as e:
			print("[SingleEpgList] %s" % e)
		self.text = "\n".join(randuri)


class AnalogClockLCD(Renderer):
	"""A drawn clock hand (AnalogClock converter gives "NN,hour/min/sec"): length linesize, thickness linewidth, center in
	middle of box positionwidth x positionheight; color fColor (or hColor/mColor/sColor), background bColor."""
	GUI_WIDGET = eCanvas

	def __init__(self):
		Renderer.__init__(self)
		self.fColor = gRGB(255, 255, 255, 0)
		self.bColor = gRGB(0, 0, 0, 255)
		self.linesize = 10
		self.linewidth = 1
		self.positionwidth = 1
		self.positionheight = 1
		self.hdsPozitie = None
		self._culoriAce = {}

	def applySkin(self, desktop, parent):
		a = _atributeProprii(self, ("bColor", "fColor", "hColor", "mColor", "sColor", "linesize", "linewidth", "positionwidth", "positionheight"))
		for n in ("fColor", "hColor", "mColor", "sColor"):
			if n in a:
				culoare = _culoare(a[n], self.fColor)
				if n == "fColor":
					self.fColor = culoare
				else:
					self._culoriAce[{"hColor": "hour", "mColor": "min", "sColor": "sec"}[n]] = culoare
		if "bColor" in a:
			self.bColor = _culoare(a["bColor"], self.bColor)
		for n in ("linesize", "linewidth", "positionwidth", "positionheight"):
			try:
				if n in a:
					setattr(self, n, max(1, min(16 if n == "linewidth" else 2048, int(a[n]))))
			except ValueError:
				pass
		self.hdsPozitie = None
		rezultat = Renderer.applySkin(self, desktop, parent)
		if self.instance is not None:
			marime = self.instance.size()
			if not (0 < marime.width() <= 2048 and 0 < marime.height() <= 2048 and marime.width() * marime.height() <= 1024 * 1024):
				self.instance.hide()
				return rezultat
			if "positionwidth" not in a:
				self.positionwidth = marime.width()
			if "positionheight" not in a:
				self.positionheight = marime.height()
			self.instance.setSize(marime)
			self.changed((self.CHANGED_DEFAULT,))
		return rezultat

	def postWidgetCreate(self, instance):
		for (n, v) in (self.skinAttributes or []):
			if n == "size":
				try:
					l, i = (int(x) for x in v.split(","))
					if 0 < l <= 2048 and 0 < i <= 2048 and l * i <= 1024 * 1024:
						instance.setSize(eSize(l, i))
				except Exception:
					pass
		instance.clear(self.bColor)

	def changed(self, what):
		if not self.instance:
			return
		if what[0] == self.CHANGED_CLEAR:
			self.hdsPozitie = None
			self.instance.clear(self.bColor)
			self.instance.hide()
			return
		try:
			parti = (getattr(self.source, "text", "") or "").split(",", 1)
			pozitie = int(parti[0])
		except ValueError:
			return
		fel = parti[1].strip() if len(parti) > 1 else ""
		if (pozitie, fel) == self.hdsPozitie:
			return
		self.hdsPozitie = pozitie, fel
		culoare = self._culoriAce.get(fel, self.fColor)
		cx, cy = self.positionwidth / 2.0, self.positionheight / 2.0
		unghi = math.radians(pozitie * 6)
		x, y = cx + self.linesize * math.sin(unghi), cy - self.linesize * math.cos(unghi)
		self.instance.clear(self.bColor)
		try:
			self.instance.drawLine(cx, cy, x, y, float(self.linewidth), culoare)
		except Exception:
			# point by point, when canvas does not have drawLine
			pasi = max(1, int(self.linesize))
			for k in range(pasi + 1):
				self.instance.fillRect(eRect(int(cx + (x - cx) * k / pasi), int(cy + (y - cy) * k / pasi), self.linewidth, self.linewidth), culoare)
		self.instance.show()


class RatingIconLabel(Renderer):
	"""Minimum age of show (source text: "12", "FSK 16" or "12;#00ff0000" with given color) on a background colored by
	colors="age:color,..."; box extends towards extendDirection (right, left, none) with sidesMargin; without age, it is hidden."""
	GUI_WIDGET = eLabel

	def __init__(self):
		Renderer.__init__(self)
		self.colors = {}
		self.extendDirection = "right"
		self.sidesMargin = 20
		self.hdsLatime = 0
		self.hdsX = 0

	def applySkin(self, desktop, parent):
		a = _atributeProprii(self, ("colors", "extendDirection", "sidesMargin"))
		for parte in (a.get("colors") or "").split(","):
			k, _s, v = parte.partition(":")
			if k.strip().isdigit() and v.strip():
				self.colors[int(k)] = _culoare(v.strip(), None)
		self.extendDirection = a.get("extendDirection", self.extendDirection)
		try:
			self.sidesMargin = int(a.get("sidesMargin", self.sidesMargin))
		except ValueError:
			pass
		rez = Renderer.applySkin(self, desktop, parent)
		if self.instance:
			self.hdsLatime = self.instance.size().width()
			self.hdsX = self.instance.position().x()
		self.changed((self.CHANGED_DEFAULT,))
		return rez

	def _ascunde(self):
		if self.instance:
			self.instance.setText("")
			self.instance.hide()

	def changed(self, what):
		if not self.instance:
			return
		text = (getattr(self.source, "text", "") or "").strip() if what[0] != self.CHANGED_CLEAR else ""
		if not text:
			return self._ascunde()
		if ";" in text:
			varsta, _s, c = text.partition(";")
			if not varsta:
				return self._ascunde()
			culoare = _culoare(c, None)
		else:
			m = re.search(r"\d+", text.replace("+", ""))
			if not m:
				return self._ascunde()
			n = int(m.group())
			# ages from guide (0-15) mean age + 3
			if n <= 15:
				n += 3
			varsta = str(n)
			culoare = self.colors.get(n)
		self.instance.setNoWrap(1)
		self.instance.setText(varsta)
		latime = max(self.hdsLatime, self.instance.calculateSize().width() + self.sidesMargin)
		self.instance.setNoWrap(0)
		marime = self.instance.size()
		if self.extendDirection == "left":
			self.instance.move(ePoint(self.hdsX + self.hdsLatime - latime, self.instance.position().y()))
		if self.extendDirection != "none":
			self.instance.resize(eSize(latime, marime.height()))
		try:
			self.instance.setBackgroundColor(culoare if culoare is not None else gRGB(0x10000000))
		except Exception:
			pass
		self.instance.show()


# ---------------------------------------------------------------- Bhclock (TM agent, 12.11.2026)

# Bhclock is the public name of the same 0..59 hand, drawn by proprietary EGclock implementation.
from Components.Renderer.EGclock import EGclock as _EGclock


class Bhclock(_EGclock):
	pass



# ---------------------------------------------------------------- broadcast pictures from local cache
class _PozaXtraEvent(Renderer):
	GUI_WIDGET = ePixmap
	FEL = "poster"
	ATRIBUTE = ("position", "size", "zPosition", "transparent", "alphatest", "backgroundColor", "scale",
		"cornerRadius", "cornerEdges", "borderWidth", "borderColor")

	def __init__(self):
		Renderer.__init__(self)
		self._fel = self.FEL
		self._index = 0
		self._delay = 0
		self._timer = None
		self._imagine_key = None
		self._hds_media_cerut = None

	def applySkin(self, desktop, parent):
		atribute = []
		for a, v in self.skinAttributes or ():
			if a == "usedImage":
				if v in ("poster", "banner", "backdrop"):
					self._fel = v
			elif a in ("nextEvent", "nexts", "delayPic"):
				try:
					n = int(v)
					if a == "delayPic":
						self._delay = max(0, min(5000, n))
					else:
						self._index = max(0, min(9, n))
				except (ValueError, TypeError):
					pass
			elif a in self.ATRIBUTE:
				atribute.append((a, v))
		self.skinAttributes = atribute
		return Renderer.applySkin(self, desktop, parent)

	def postWidgetCreate(self, instance):
		from enigma import eTimer
		self._timer = eTimer()
		self._timer.callback.append(self._incarca)
		instance.setScale(1)
		instance.hide()
		self._imagine_key = None

	def preWidgetRemove(self, instance):
		self._hds_media_cerut = None
		if self._timer is not None:
			self._timer.stop()
			if self._incarca in self._timer.callback:
				self._timer.callback.remove(self._incarca)
		self._timer = None
		self._imagine_key = None

	def onShow(self):
		Renderer.onShow(self)
		self.changed((self.CHANGED_DEFAULT,))

	def onHide(self):
		Renderer.onHide(self)
		self._hds_media_cerut = None
		if self._timer is not None:
			self._timer.stop()

	def changed(self, what):
		if self.instance is None:
			return
		if what[0] == self.CHANGED_CLEAR:
			self._imagine_key = self._hds_media_cerut = None
			self.instance.hide()
			if self._timer is not None:
				self._timer.stop()
		elif not self.suspended and self._timer is not None:
			self._timer.start(self._delay, True)

	def hdsMediaActualizata(self):
		if getattr(self, "instance", None) is not None and not self.suspended:
			self._incarca()

	def _incarca(self):
		if self.instance is None or self.suspended:
			return
		from Components import HdsMediaTema as M
		nume = M.titlu(self.source, self._index)
		date = self._date(nume)
		cale = (date or {}).get("poze", {}).get(self._fel)
		semn = (date or {}).get("semne", {}).get(self._fel)
		cheie = (cale, semn) if cale else None
		if cheie != self._imagine_key and cale:
			from Tools.LoadPixmap import LoadPixmap
			try:
				poza = LoadPixmap(cale, cached=False)
			except Exception:
				poza = None
			if poza is not None:
				self.instance.setPixmap(poza)
				self._imagine_key = cheie
			else:
				cale = None
		if cale:
			self.instance.show()
		else:
			self._imagine_key = None
			self.instance.hide()
		if self._timer is not None:
			self._timer.start(3000, True)

	def _date(self, nume):
		from Components import HdsMediaTema as M
		return M.solicita(nume, self)


class xtraPoster(_PozaXtraEvent):
	pass


class xtraLogo(_PozaXtraEvent):
	"""Show logo from local cache, with same GUI cycle as posters."""
	FEL = "logo"


class _AfisCautat(_PozaXtraEvent):
	def __init__(self):
		_PozaXtraEvent.__init__(self)
		self._hds_afis_cerut = None

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			self._hds_afis_cerut = None
		_PozaXtraEvent.changed(self, what)

	def _faraGhid(self):
		return None

	def _date(self, nume):
		from Components import HdsAfiseTema as A
		cheie = A.descriere(self.source, self._index)
		if cheie is None and not self._index:
			cheie = self._faraGhid()
		if cheie is None:
			self._hds_media_cerut = self._hds_afis_cerut = None
			return {}
		date = _PozaXtraEvent._date(self, cheie[0])
		if date is None or date.get("poze", {}).get("poster"):
			self._hds_afis_cerut = None
			return date
		return A.solicita(cheie, self)

	def onHide(self):
		self._hds_afis_cerut = None
		self._hds_media_cerut = None
		if self._timer is not None:
			self._timer.stop()
		Renderer.onHide(self)

	def preWidgetRemove(self, instance):
		self._hds_afis_cerut = None
		_PozaXtraEvent.preWidgetRemove(self, instance)


class EGPoster(_AfisCautat):
	"""Real poster from local cache or own movie info search."""


class EGPosterVod(_AfisCautat):
	"""Use the player title when the current movie has no guide entry."""

	def _faraGhid(self):
		from enigma import iServiceInformation
		try:
			info = self.source.service.info()
			try:
				titlu = (info.getInfoString(iServiceInformation.sTagTitle) or "").strip()
			except (AttributeError, TypeError, RuntimeError):
				titlu = ""
			if not titlu:
				titlu = (info.getName() or "").strip()
				titlu = re.sub(r"(?i)\.(mkv|mp4|avi|mov|m4v|webm|m2?ts|mpg|mpeg)$", "", titlu).strip()
		except (AttributeError, TypeError, RuntimeError):
			return None
		# Never use a playback address or a file path as a search query.
		if not titlu or re.search(r"[/\\]|%2[fF]|%3[aA]|[?&]\w+=", titlu):
			return None
		from Components import HdsDespreFilm
		return titlu[:512], "", "", 0, 0, HdsDespreFilm.limbaMeniului()


class PosterX(_AfisCautat):
	"""Poster of current or next program, using nexts index from XML."""
	def applySkin(self, desktop, parent):
		atribute = []
		for a, v in self.skinAttributes or ():
			if a == "nexts":
				try:
					self._index = max(0, min(24, int(v)))
				except (TypeError, ValueError):
					pass
			else:
				atribute.append((a, v))
		self.skinAttributes = atribute
		return _AfisCautat.applySkin(self, desktop, parent)


class iPosterX(PosterX):
	"""Use the selected guide event and the image's existing poster cache."""


class MetrixHDXPicon(Picon):
	"""Resolve the service reference supplied by the vertical guide."""


class AglarePosterX(PosterX):
	"""XML poster contract, based on own search and image cache."""

	def __init__(self):
		PosterX.__init__(self)
		self._afisVizibil = True
		self._afisGol = False
		self._afisSelectat = None
		self._afisIncarca = False

	def applySkin(self, desktop, parent):
		rezultat = PosterX.applySkin(self, desktop, parent)
		# Instance and XML index now exist, even if data arrived earlier.
		self.changed((self.CHANGED_DEFAULT,))
		return rezultat

	def changed(self, what):
		# Invalidate subscriptions before tick, including within delayPic interval.
		self._hds_afis_cerut = self._hds_media_cerut = None
		self._afisGol = what[0] == self.CHANGED_CLEAR
		from Components import HdsAfiseTema as A
		selectat = None if self._afisGol else A.descriere(self.source, self._index)
		if selectat != self._afisSelectat or self._afisGol:
			self._imagine_key = None
			if self.instance is not None:
				self.instance.hide()
		self._afisSelectat = selectat
		if self._afisVizibil:
			PosterX.changed(self, what)

	def onHide(self):
		self._afisVizibil = False
		PosterX.onHide(self)

	def onShow(self):
		self._afisVizibil = True
		PosterX.onShow(self)

	def preWidgetRemove(self, instance):
		self._afisVizibil = False
		self._afisSelectat = None
		PosterX.preWidgetRemove(self, instance)

	def _incarca(self):
		# Backend delivery can re-enter consumer when clearing the queue.
		if not getattr(self, "_afisVizibil", False) or self._afisGol or self._afisIncarca:
			return
		self._afisIncarca = True
		try:
			PosterX._incarca(self)
		finally:
			self._afisIncarca = False

	def destroy(self):
		self.onHide()
		Renderer.destroy(self)


class xtraNextEvents(_PozaXtraEvent):
	pass


class xtraBanner(_PozaXtraEvent):
	FEL = "banner"


class xtraBackdrop(_PozaXtraEvent):
	FEL = "backdrop"


class iBackdrop(xtraBackdrop):
	"""Reuse the event artwork cache and its asynchronous updates."""


def _poligonMedia(canvas, puncte, culoare):
	if len(puncte) < 3:
		return
	if hasattr(canvas, "fillPolygon"):
		canvas.fillPolygon(puncte, culoare)
		return
	# Old canvas only has fillRect; same shape, without a new library.
	for y in range(max(0, int(min(p[1] for p in puncte))), int(math.ceil(max(p[1] for p in puncte)))):
		sectiuni = []
		for p, q in zip(puncte, puncte[1:] + puncte[:1]):
			if (p[1] <= y + .5 < q[1]) or (q[1] <= y + .5 < p[1]):
				sectiuni.append(p[0] + (y + .5 - p[1]) * (q[0] - p[0]) / (q[1] - p[1]))
		sectiuni.sort()
		for x0, x1 in zip(sectiuni[::2], sectiuni[1::2]):
			stanga, dreapta = max(0, int(math.ceil(x0))), int(math.ceil(x1))
			if dreapta > stanga:
				canvas.fillRect(eRect(stanga, y, dreapta - stanga, 1), culoare)


def _taieMedia(puncte, x):
	rez = []
	for p, q in zip(puncte, puncte[1:] + puncte[:1]):
		inauntru, urmator = p[0] <= x, q[0] <= x
		if inauntru:
			rez.append(p)
		if inauntru != urmator:
			rez.append((x, p[1] + (x - p[0]) * (q[1] - p[1]) / (q[0] - p[0])))
	return rez


def varstaMedia(info, event=None):
	"""Classification text from metadata, otherwise DVB age. Do not translate PG/R into invented ages."""
	valoare = next((v for k, v in info.items() if str(k).lower() == "rated"), None)
	text = str(valoare or "").strip().upper()
	m = re.fullmatch(r"(?:FSK[ _-]*)?(\d{1,2})\+?", text) or re.fullmatch(r"(?:PG-|TV-|NC-)(\d{1,2})", text)
	if m and 0 <= int(m.group(1)) <= 21:
		n = int(m.group(1))
		return "%d+" % n, n
	if text in ("G", "PG", "R", "U", "TV-Y", "TV-G", "TV-MA", "NR"):
		return text, None
	try:
		d = event.getParentalData() if event is not None else None
		n = d.getRating() if d is not None else 0
		if 0 < n <= 15:
			return "%d+" % (n + 3), n + 3
	except Exception:
		pass
	return "", None


class _InsignaMedia(_PozaXtraEvent):
	GUI_WIDGET = eCanvas
	STEA = False

	def _incarca(self):
		if self.instance is None or self.suspended:
			return
		w, h = self.instance.size().width(), self.instance.size().height()
		if w <= 0 or h <= 0 or w * h > 1024 * 1024:
			self._hds_media_cerut = None
			self.instance.hide()
			if self._timer is not None:
				self._timer.stop()
			return
		from Components import HdsMediaTema as M
		from Components.Converter.HdsConvertoareStraine import xtraInfo
		date = M.solicita(M.titlu(self.source, self._index), self) or {}
		info = date.get("info", {})
		if self.STEA:
			nota = xtraInfo._nota({str(k).lower(): v for k, v in info.items()})
			cheie = ("stele", nota, w, h)
			if nota is None:
				cheie = None
			elif cheie != self._imagine_key:
				self.instance.setSize(eSize(w, h))
				self.instance.clear(gRGB(0xff000000))
				for n in range(5):
					cx, cy = (n + .5) * w / 5, h / 2
					r = min(h / 2, w / 10) * .92
					puncte = []
					for i in range(10):
						unghi = -math.pi / 2 + i * math.pi / 5
						raza = r if i % 2 == 0 else r * .43
						puncte.append((cx + raza * math.cos(unghi), cy + raza * math.sin(unghi)))
					_poligonMedia(self.instance, puncte, gRGB(0x405166))
					fractie = max(0, min(1, nota / 2 - n))
					if fractie > 0:
						stanga, dreapta = min(p[0] for p in puncte), max(p[0] for p in puncte)
						plin = puncte if fractie == 1 else _taieMedia(puncte, stanga + fractie * (dreapta - stanga))
						_poligonMedia(self.instance, plin, gRGB(0xffc83d))
		else:
			event = getattr(self.source, "event", None) if self._index == 0 else None
			text, varsta = varstaMedia(info, event)
			cheie = (text, varsta, w, h) if text else None
			if cheie is not None and cheie != self._imagine_key:
				from enigma import gFont, RT_HALIGN_CENTER, RT_VALIGN_CENTER
				bg = 0x4b6075 if varsta is None else 0xc52f3e if varsta >= 18 else 0xd97825 if varsta >= 16 else 0xe6b422 if varsta >= 12 else 0x299b68
				fg = 0x181818 if varsta is not None and 12 <= varsta < 16 else 0xffffff
				self.instance.setSize(eSize(w, h))
				self.instance.clear(gRGB(bg))
				self.instance.writeText(eRect(0, 0, w, h), gRGB(fg), gRGB(bg),
					gFont("Regular", max(10, int(min(w, h) * .48))), text, RT_HALIGN_CENTER | RT_VALIGN_CENTER)
		self._imagine_key = cheie
		if cheie is None:
			self.instance.hide()
		else:
			self.instance.show()
		if self._timer is not None:
			self._timer.start(3000, True)


class qatRunningText(RunningText):
	"""Scrolling on own engine, with pauses on return and between pages."""
	_DEFAULTS = dict(getattr(RunningText, "_DEFAULTS", {}), pause=0, oneshot=0, pagedelay=0, pagelength=0)

	def _option(self, name, value):
		name = name.strip().lower()
		if name not in ("pause", "oneshot", "pagedelay", "pagelength"):
			return RunningText._option(self, name, value)
		try:
			number = int(str(value).strip())
		except (ValueError, TypeError, OverflowError):
			return True
		if 0 <= number <= (1000000 if name == "pagelength" else 3600000):
			self._options[name] = number
		return True

	def _layout(self):
		self._qatHomePass = -1
		self._qatPage = 0
		RunningText._layout(self)

	def _tick(self):
		if not self._active or not self._shown or not self.visible or self.label is None or not self.instance.isVisible():
			return
		position, passes, turns = self._position, self._passes, self._turns
		RunningText._tick(self)
		if not self._active:
			return
		if self._passes != passes or self._turns != turns:
			self._qatPage = 0
			self._schedule(max(self._options["steptime"], self._options["pause"] or self._options["startdelay"]))
			return
		if self._options["movetype"] == "running":
			# On each return, text can stop at the reading position.
			if self._passes and self._options["oneshot"] and self._qatHomePass != self._passes:
				if (position - self._initial) * (self._position - self._initial) <= 0:
					self._position = self._initial
					self._qatHomePass = self._passes
					self._move()
					self._schedule(max(self._options["steptime"], self._options["oneshot"]))
		elif not self._horizontal and self._options["pagelength"] and self._options["pagedelay"]:
			page = abs(self._position - (self._low if self._sign > 0 else self._high)) // self._options["pagelength"]
			if page > self._qatPage:
				self._qatPage = page
				self._schedule(max(self._options["steptime"], self._options["pagedelay"]))


class xtraParental(_InsignaMedia):
	"""Actual classification from metadata or guide, natively rendered."""


class xtraStar(_InsignaMedia):
	STEA = True


class xtraStar2(xtraStar):
	"""Rating 0..10, including star fraction, without a mandatory bitmap."""
