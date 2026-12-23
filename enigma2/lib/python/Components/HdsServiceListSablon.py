# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsServiceListSablon.py (0.7.4): channel list row drawn according to the theme template, OE-Alliance standard format
# (developer documentation: advanced/channel-templates, channel-styles, template-reference): <template
#   component="serviceList" name="..." fonts="Regular;28,Regular;23"> <mode
#     name="services|bouquets|other" itemHeight="..."> <rectangle/> <panel layout="horizontal"> <pixmap index="Picon"/> <text
#       index="Number"/> <text index="ServiceName"/> <text index="Title1"/> <progress index="Progress"/> ... Used
# ONLY with a third-party theme and only when config.channelSelection.screenStyle and widgetStyle choose a template (factory
# default is the classic list; the choice is made by the theme's settings plugin). The list remains the one from
# C++ (lib/service/listboxservice.cpp: navigation, markers, moving, numbering with numbered signs and operator numbers);
# here only the content of each drawn row is done: setTemplateBuildFunc(function(service, flags, number)).
# The template parser is that of XML template lists (Components/Converter/XmlMultiContent.py).
from time import time

from enigma import eServiceCenter, eServiceReference, eEPGCache, iServiceInformation

from Components.Converter.XmlMultiContent import XmlMultiContent, umpleRand

# columns of a channel's virtual row (names from template-reference); template requests them by name
CAMPURI = ("ServiceName", "EntryName", "MarkerName", "FolderName", "Number", "Picon", "ServiceTypeImage", "CryptoImage",
	"RecordingIndicator", "FolderImage", "MarkerImage", "IsInBouquetImage", "ServiceResolutionImage", "Progress",
	"ProgressText", "Remain", "RemainDuration", "Elapsed", "ElapsedDuration", "ElapsedRemainDuration", "ServiceTypeName",
	"ProviderName", "ServiceMarks")
EVENIMENT = ("Title", "ShortDescription", "ExtendedDescription", "Description", "StartTime", "EndTime", "StartEndTime",
	"Duration", "StartTimeDuration", "StartTimeEndTimeDuration", "Image", "ImageOrPicon")
SUFIXE = ("1", "2", "3", "P")
INDEX = {}
for _c in CAMPURI:
	INDEX[_c] = len(INDEX)
for _s in SUFIXE:
	for _c in EVENIMENT:
		INDEX[_c + _s] = len(INDEX)
COLOANE = len(INDEX)

# row flags, as in lib/service/listboxservice.h (row*)
SELECTAT, MARCAT, SEMN, SEMN_NUMEROTAT, CANAL, DOSAR, INREGISTRAT, TRANSMIS, INDISPONIBIL = 1, 2, 4, 8, 16, 32, 64, 128, 256

TTL_EPG = 30


def semneLista(ref):
	"""Large row details, from native DVB database, without file reads."""
	try:
		from enigma import eDVBDB
		from Components.config import config
		if ref.type != eServiceReference.idDVB or ref.getPath():
			return ""
		c = config.usage
		mod = getattr(getattr(c, "hds_semne_lista", None), "value", "ambele")
		rez = []
		if mod in ("ambele", "codat") and eDVBDB.getInstance().isCrypted(ref):
			rez.append("$")
		if getattr(getattr(c, "hds_lista_tip", None), "value", False):
			tip = ref.getData(0)
			rez.append("UHD" if tip in (31, 32) else "HD" if tip in (17, 22, 25, 27) else _("Radio") if tip in (2, 10) else "SD")
		if mod in ("ambele", "sursa"):
			poz = ref.getUnsignedData(4) >> 16
			rez.append(_("Cablu") if poz == 0xffff else _("Terestru") if poz == 0xeeee else _("Satelit"))
		return "  ".join(rez)
	except Exception:
		return ""


def _ora(t):
	try:
		from time import localtime, strftime
		return strftime("%H:%M", localtime(t))
	except Exception:
		return ""


def _minute(sec):
	return "%d min" % max(0, int(round(sec / 60.0)))


def felulListei(root):
	"""template mode for a root: "other" (a list of folders: bouquets, satellites, providers), "bouquets" (a user
	bouquet) or "services" (all channels, channels of a satellite / provider)"""
	cale = root.getPath() if root is not None else ""
	if "FROM BOUQUET \"bouquets." in cale or "FROM BOUQUET 'bouquets." in cale:
		return "other"
	if ("FROM SATELLITES" in cale or "FROM PROVIDERS" in cale) and "satellitePosition ==" not in cale and "provider ==" not in cale:
		return "other"
	if "userbouquet." in cale or "FROM BOUQUET" in cale:
		return "bouquets"
	return "services"


def sablonAles():
	"""(the <template component="serviceList"> element, chosen screen name) when foreign theme chosen and settings request
	list by template; otherwise (None, None)"""
	try:
		import skin
		from Components.config import config
		if not getattr(skin, "dosareSkinStraine", None):
			return None, None
		cs = getattr(config, "channelSelection", None)
		if cs is None or not cs.screenStyle.value or not cs.widgetStyle.value:
			return None, None
		return skin.componentTemplates.get("serviceList", cs.widgetStyle.value), cs.screenStyle.value
	except Exception as e:
		print("[HdsServiceListSablon] alegerea sablonului: %s" % e)
		return None, None


class SablonListaCanale(object):
	"""a <template component="serviceList"> read for a row width and scale (screen resolution=)"""

	def __init__(self, element, latime, scara=None, culoareTitlu=-1):
		self.culoareTitlu = culoareTitlu
		self.element = element
		self.latime = latime
		self.scara = scara
		self.parser = XmlMultiContent({"dom": None, "scara": scara, "itemWidth": latime})
		self.parser.indexNames = INDEX
		self.parser.dreptunghiPrimPlan = True
		self.fonturi = [self.parser._font(f) for f in (element.get("fonts") or "Regular;20").split(",") if f.strip()]
		self.moduri = {}
		self.culori = {}
		for mod in element.findall("mode"):
			self._citesteMod(mod)
		if not self.moduri:
			self._citesteMod(element, "services")
		self.epg = {}
		self.sigle = {}
		self.poze = {}

	def _citesteMod(self, mod, nume=None):
		nume = nume or mod.get("name", "services")
		try:
			ina = int(mod.get("itemHeight", self.element.get("itemHeight", "50")))
		except ValueError:
			ina = 50
		inaS = XmlMultiContent._ori(ina, self.parser._sy())
		elemente = []
		self.parser._elemente(mod, 0, 0, self.latime, inaS, elemente)
		tupluri = self.parser._tupluri(elemente)
		if self.culoareTitlu >= 0:
			# Override both text states once per template, without modifying the skin XML.
			titluri = {INDEX["Title" + suf] for suf in SUFIXE}
			for i, t in enumerate(tupluri):
				if t[0] == 0 and t[7] in titluri:
					tupluri[i] = t[:8] + (self.culoareTitlu, self.culoareTitlu) + t[10:]
		self.moduri[nume] = (inaS, tupluri)
		self.culori[nume] = dict((k, self.parser._culoare(mod.get(k))) for k in ("foregroundColor", "foregroundColorSelected",
			"recordColor", "recordColorSelected") if mod.get(k))

	def mod(self, nume):
		return self.moduri.get(nume) or self.moduri.get("services") or list(self.moduri.values())[0]

	# --- channel data ---
	def _poza(self, cale):
		p = self.poze.get(cale, False)
		if p is False:
			try:
				from Tools.LoadPixmap import LoadPixmap
				from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
				p = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, cale), cached=True)
			except Exception:
				p = None
			self.poze[cale] = p
		return p

	def _sigla(self, ref):
		try:
			from Tools.PiconResolver import generatie_sigle, revizie_fundal
			from Components import HdsIptvSigle
			stare = (generatie_sigle(), revizie_fundal(), HdsIptvSigle.generatie())
			if stare != getattr(self, "_sigleStare", None):
				self.sigle.clear()
				self._sigleStare = stare
		except ImportError:
			pass
		s = ref.toString()
		p = self.sigle.get(s, False)
		if p is False:
			p = None
			try:
				from Components.Renderer.Picon import getPiconName
				cale = getPiconName(s)
				if cale:
					from Tools.LoadPixmap import LoadPixmap
					p = LoadPixmap(cale, cached=True)
			except Exception:
				p = None
			if len(self.sigle) > 400:
				self.sigle.clear()
			self.sigle[s] = p
		return p

	def _evenimente(self, ref):
		s = ref.toString()
		acum = time()
		e = self.epg.get(s)
		if e is not None:
			valabile = [x for x in e[1] if x[0] + x[1] > acum]
			limita = TTL_EPG if valabile and valabile[0][0] <= acum else 1
			if acum - e[0] < limita:
				return valabile
		ev = []
		try:
			rez = eEPGCache.getInstance().lookupEvent(["BDTSE", (s, 0, -1, 720)]) or []
			ev = [x for x in rez if x and x[0] and x[0] + (x[1] or 0) > acum][:3]
			if not ev or ev[0][0] > acum:
				info = eServiceCenter.getInstance().info(ref)
				eit = info.getEvent(ref) if info else None
				if eit and eit.getBeginTime() <= acum < eit.getBeginTime() + eit.getDuration() and eit.getEventName():
					ev.insert(0, (eit.getBeginTime(), eit.getDuration(), eit.getEventName(), eit.getShortDescription(), eit.getExtendedDescription()))
					ev = ev[:3]
		except Exception as err:
			print("[HdsServiceListSablon] ghidul: %s" % err)
		if len(self.epg) > 400:
			self.epg.clear()
		self.epg[s] = (acum, ev)
		return ev

	@staticmethod
	def _arata(nume):
		"""config.channelSelection.show* (theme settings plugin); without setting: yes"""
		try:
			from Components.config import config
			s = getattr(config.channelSelection, nume, None)
			return True if s is None else bool(s.value)
		except Exception:
			return True

	@staticmethod
	def _numereLista():
		"""Channel numbers from Channel list settings (config.usage.hds_lista_numere, Components/HdsListaSetari): with No,
		template's Number column remains empty, like theme's showNumber. Its place in the template remains (name doesn't
		move: layout is theme's). Separate show column (hds_lista_coloane) does not apply here: theme template puts the
		show (Title1) itself where it wants. Without setting: yes."""
		try:
			from Components.config import config
			s = getattr(config.usage, "hds_lista_numere", None)
			return True if s is None else s.value is not False
		except Exception:
			return True

	def date(self, ref, steaguri, numar, nume=None, traduce=None):
		"""channel virtual row (COLUMNS values, in INDEX order)"""
		r = [None] * COLOANE
		if nume is None:
			try:
				nume = eServiceCenter.getInstance().info(ref).getName(ref) or ""
			except Exception:
				nume = ""
			# highlight markers in channel names (0x86 / 0x87) are not shown
			nume = nume.replace("\x86", "").replace("\x87", "")
		dosar = bool(steaguri & DOSAR)
		semn = bool(steaguri & SEMN)
		for c in ("ServiceName", "EntryName"):
			r[INDEX[c]] = nume
		if semn:
			r[INDEX["MarkerName"]] = nume
			r[INDEX["MarkerImage"]] = self._poza("skin_default/icons/marker.png")
		if dosar:
			r[INDEX["FolderName"]] = nume
			r[INDEX["FolderImage"]] = self._poza("skin_default/icons/folder.png")
		r[INDEX["Number"]] = (numar or "") if self._arata("showNumber") and self._numereLista() else ""
		if steaguri & CANAL:
			if self.element.get("hdsDetails") == "1":
				r[INDEX["ServiceMarks"]] = semneLista(ref)
			sigla = self._sigla(ref) if self._arata("showPicon") else None
			r[INDEX["Picon"]] = sigla
			r[INDEX["ImageOrPicon1"]] = sigla
			if steaguri & INREGISTRAT:
				r[INDEX["RecordingIndicator"]] = self._poza("skin_default/icons/icon_rec.png")
			# The Cascade guide is drawn separately for the selected service only.
			if self.element.get("hdsEvents") == "0":
				return tuple(r)
			ev = self._evenimente(ref)
			acum = int(time())
			for i, x in enumerate(ev):
				suf = SUFIXE[i]
				inceput, durata = int(x[0] or 0), int(x[1] or 0)
				titlu, scurt, lung = x[2] or "", x[3] or "", x[4] if len(x) > 4 and x[4] else ""
				if i == 0 and traduce and titlu and inceput <= acum < inceput + durata:
					titlu = traduce(titlu)
				r[INDEX["Title" + suf]] = titlu
				r[INDEX["ShortDescription" + suf]] = scurt
				r[INDEX["ExtendedDescription" + suf]] = lung
				r[INDEX["Description" + suf]] = scurt or lung
				r[INDEX["StartTime" + suf]] = _ora(inceput)
				r[INDEX["EndTime" + suf]] = _ora(inceput + durata)
				r[INDEX["StartEndTime" + suf]] = "%s - %s" % (_ora(inceput), _ora(inceput + durata))
				r[INDEX["Duration" + suf]] = _minute(durata)
				r[INDEX["StartTimeDuration" + suf]] = "%s (%s)" % (_ora(inceput), _minute(durata))
				r[INDEX["StartTimeEndTimeDuration" + suf]] = "%s - %s (%s)" % (_ora(inceput), _ora(inceput + durata), _minute(durata))
				if i == 0 and durata > 0 and inceput <= acum < inceput + durata and self._arata("showProgress"):
					trecut = acum - inceput
					pr = max(0, min(100, trecut * 100 // durata))
					r[INDEX["Progress"]] = pr
					r[INDEX["ProgressText"]] = "%d%%" % pr
					r[INDEX["Remain"]] = "+" + _minute(inceput + durata - acum)
					r[INDEX["RemainDuration"]] = "+%s / %s" % (_minute(inceput + durata - acum), _minute(durata))
					r[INDEX["Elapsed"]] = _minute(trecut)
					r[INDEX["ElapsedDuration"]] = "%s / %s" % (_minute(trecut), _minute(durata))
					r[INDEX["ElapsedRemainDuration"]] = "%s / +%s / %s" % (_minute(trecut), _minute(inceput + durata - acum), _minute(durata))
		return tuple(r)

	def rand(self, numeMod, ref, steaguri, numar, nume=None, traduce=None):
		"""list entry for a row ([None, tuple, ...]); name color by row status"""
		ina, tupluri = self.mod(numeMod)
		culori = self.culori.get(numeMod, {})
		culoare = None
		if steaguri & INDISPONIBIL:
			# Keep an unavailable service legible on the blue Cascade selection.
			culoare = 0x00d3d9eb if steaguri & SELECTAT and self.element.get("hdsEvents") == "0" else 0x00808080
		elif steaguri & INREGISTRAT and not steaguri & SELECTAT:
			culoare = culori.get("recordColor")
		if culoare is not None:
			# channel name color (texts with index="ServiceName"), before filling
			nume_i = INDEX["ServiceName"]
			tupluri = [t[:8] + (culoare, culoare) + t[10:] if t[0] == 0 and t[7] == nume_i and not isinstance(t[7], bool) else t
				for t in tupluri]
		if traduce and not any(t[0] == 0 and t[7] == INDEX["Title1"] and t[3] > 0 and t[4] > 0 for t in tupluri):
			traduce = None
		rez = umpleRand(tupluri, self.date(ref, steaguri, numar, nume, traduce))
		if steaguri & MARCAT:
			# marked row (moving): a background on the whole row, under the rest
			rez.insert(1, (0, 0, 0, self.latime, ina, 0, 0, "", None, None, MARCAT_FUNDAL, MARCAT_FUNDAL, None, None))
		return rez


MARCAT_FUNDAL = 0x00805a10
