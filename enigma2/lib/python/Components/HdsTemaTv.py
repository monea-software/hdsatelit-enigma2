# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# The TV theme is a variant of the HDSatelit skin, loaded on GUI startup.
# The TV menu and /theme-tv use the same identifiers, independently of the
# browser theme. Keep "simplu" in settings and URLs for existing installations.
# Cascade uses native channel selection. The separate IPTV layout preference
# is preserved for Classic and Pro and hidden while Cascade is active.
import os

TEME = ("clasic", "pro", "simplu")
IMPLICITA = "clasic"
DOSAR_SKIN = "/usr/share/enigma2/HDSatelit"
FISIER_PRO = "skin_pro.xml"
FISIER_SIMPLU = "skin_simplu.xml"
FISIERE = {"pro": FISIER_PRO, "simplu": FISIER_SIMPLU}
SYSTEMINFO = "HdsTemaSimplu"
# Previews from the skin package (emulator captures, 640x360, default palette).
POZE = {"clasic": "tema/clasic.jpg", "pro": "tema/pro.jpg", "simplu": "tema/simplu.jpg"}


def N_(text):
	return text


# Names and descriptions, translated on display (in Romanian in code, like the rest of Hds screens).
NUME = {"clasic": N_("Clasic"), "pro": N_("Pro"), "simplu": N_("Cascada")}
ETICHETA = {"clasic": N_("Aerisit"), "pro": N_("Dens"), "simplu": N_("Previzualizare")}
SCURT = {
	"clasic": N_("Aspect aerisit, ca până acum"),
	"pro": N_("Mai multe informații pe ecran"),
	"simplu": N_("Surse, canale și ghid TV"),
}
DESCRIERE = {
	"clasic": N_("Rânduri mari și puține lucruri pe ecran; meniurile lasă imaginea televizorului să se vadă în dreapta."),
	"pro": N_("Panouri cu informații tehnice (semnal, emisiune, receptor), litere mai mici, bara de sus cu ceasul și data, legenda tastelor jos."),
	"simplu": N_("Surse, canale și ghid TV"),
}
# Message when a theme file is missing from the installed skin.
TEXT_LIPSA = {
	"pro": N_("Tema Pro lipsește din skinul instalat. Actualizează skinul HDSatelit."),
	"simplu": N_("Tema Cascada lipsește din skinul instalat. Actualizează skinul HDSatelit."),
}


# Texts written in HDSatelit/skin_pro.xml (text="..."), translated by skin.py via _(): marked here to reach po/ (xgettext
# does not read the skin). The list is provided by the skin tool (fa_skin_pro.py --texts);
# test_skin_pro_tv.py test requires that every text from skin_pro.xml be here.
TEXTE_SKIN_PRO = (
	N_("Înregistrează"),
	N_("Sunet"),
	N_("Extensii"),
	N_("Ghid TV"),
	N_("Închide"),
	N_("Volum"),
	N_("Despre această setare"),
)


VARIANTE = {"standard": N_("Standard"), "aurora": N_("Auroră"), "dune": N_("Dune"), "iris": N_("Iris")}


def varianta(config=None):
	try:
		v = _config(config).skin.varianta_tv.value
	except (AttributeError, ImportError):
		return "standard"
	return v if v in VARIANTE else "standard"


def variantaActiva():
	try:
		import skin
		return skin.variantaPornita
	except (AttributeError, ImportError):
		return "standard"


def culoriVarianta(cheie):
	"""Override the named roles shared by all layouts without rewriting skin_user.xml."""
	if cheie == "standard":
		return {}
	panel, brand, light, track, cell, now = {
		"aurora": ("081F24", "08645D", "70E4C5", "21404A", "143137", "275059"),
		"dune": ("261811", "884026", "FFBB82", "483329", "38251D", "563B2E"),
		"iris": ("1D1530", "633C96", "D6ADFF", "3B3152", "302546", "4C3968"),
	}[cheie]
	return {"hdsPanel": "#26" + panel, "hdsPanelSolid": "#00" + panel, "hdsPanelDialog": "#0D" + panel,
		"hdsPanelSoft": "#66" + panel, "hdsBrand": "#00" + brand, "hdsBrandLight": "#00" + light,
		"hdsTrack": "#00" + track, "hdsCell": "#00" + cell, "hdsCellNow": "#00" + now,
		"hdsText": "#00F2F4F8", "hdsText2": "#00D6DEEB", "hdsLabel": "#00BAC6DA", "hdsSelText": "#00FFFFFF"}


def _t(traducere, text):
	if traducere is None:
		return text
	try:
		return traducere(text)
	except Exception:
		return text


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config as c
	return c


SKIN_IMAGINE = "HDSatelit/skin.xml"


def skinAles(config=None):
	"""Value of the chosen skin (config.skin.primary_skin), "HDSatelit/skin.xml" when it cannot be read."""
	try:
		return _config(config).skin.primary_skin.value or SKIN_IMAGINE
	except Exception:
		return SKIN_IMAGINE


def optiuneAdaugiri(config=None):
	"""Only external skins need a switch for the extra TV overlays."""
	if skinAles(config).startswith("HDSatelit/"):
		return None
	return getattr(_config(config).usage, "hds_adaugiri_alte_teme", None)


def skinImaginii(config=None):
	"""True when the chosen skin is HDSatelit (the only one with themes)."""
	v = skinAles(config)
	return v in (SKIN_IMAGINE, "skin.xml") or not v.endswith("/skin.xml")


TEXT_ALT_SKIN = N_("Tema se alege numai cu skinul HD Satelit; acum e ales skinul %s. Alege mai întâi skinul "
	"HDSatelit.")


def textAltSkin(config=None, traducere=None):
	v = skinAles(config)
	return _t(traducere, TEXT_ALT_SKIN) % v[:-len("/skin.xml")]


def caleFisierPro(dosar=None):
	return os.path.join(dosar or DOSAR_SKIN, FISIER_PRO)


def caleFisier(tema, dosar=None):
	"""File of a theme's screens (None for Classic: skin.xml itself)."""
	if tema not in FISIERE:
		return None
	return os.path.join(dosar or DOSAR_SKIN, FISIERE[tema])


def disponibila(tema, dosar=None, exista=None):
	"""True when the theme can be chosen: Classic always, Pro and Simple only with their file in the skin package."""
	if tema not in TEME:
		return False
	if tema not in FISIERE:
		return True
	exista = exista or os.path.isfile
	try:
		return bool(exista(caleFisier(tema, dosar)))
	except Exception:
		return False


def proDisponibil(dosar=None, exista=None):
	"""True when the skin package has Pro screens (skin_pro.xml)."""
	return disponibila("pro", dosar, exista)


def simpluDisponibil(dosar=None, exista=None):
	"""True when the skin package has Simple screens (skin_simplu.xml)."""
	return disponibila("simplu", dosar, exista)


def aleasa(config=None):
	"""Chosen theme (the one for the next interface startup)."""
	try:
		v = _config(config).skin.tema_tv.value
	except Exception:
		return IMPLICITA
	return v if v in TEME else IMPLICITA


def activa(dom_skins=None):
	"""Theme with which the interface started now: "pro" / "simple" if skin.py loaded skin_pro.xml / skin_simplu.xml
	(their root has hds-tema="pro" / "simple"; paths do not reach, files stay in the same folder), otherwise "classic"."""
	if dom_skins is None:
		try:
			import skin
			dom_skins = skin.dom_skins
		except Exception:
			return IMPLICITA
	for _cale, radacina in dom_skins:
		try:
			t = radacina.get("hds-tema")
		except Exception:
			continue
		if t in ("pro", "simplu"):
			return t
	return "clasic"


def esteSimplu(dom_skins=None):
	"""True when the Cascade skin was loaded at startup."""
	return activa(dom_skins) == "simplu"


def actualizeazaSystemInfo(dom_skins=None):
	"""SystemInfo["HdsTemaSimplu"]: rows in setup.xml with requires="!HdsTemaSimplu" (channel list appearance, on
	TV and web) are hidden when the interface started with Simple. Set by skin.py (loadSkinData)."""
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo[SYSTEMINFO] = esteSimplu(dom_skins)
	except Exception:
		pass


def seteaza(tema, config=None, configfile=None, dosar=None, exista=None, traducere=None, dom_skins=None, varianta=None):
	"""Choose theme. (good, message, changed): changed = chosen theme now differs from the one the interface started with."""
	if tema not in TEME or (varianta is not None and varianta not in VARIANTE):
		return False, _t(traducere, "Tema necunoscută."), False
	if not skinImaginii(config):
		return False, textAltSkin(config, traducere), False
	if not disponibila(tema, dosar, exista):
		return False, _t(traducere, TEXT_LIPSA[tema]), False
	c = _config(config)
	try:
		if varianta is not None:
			c.skin.varianta_tv.value = varianta
			c.skin.varianta_tv.save()
		c.skin.tema_tv.value = tema
		c.skin.tema_tv.save()
		if configfile is None:
			from Components.config import configfile as cf
			configfile = cf
		configfile.save()
	except Exception as eroare:
		return False, _t(traducere, "Setarea nu se poate salva acum.") + " (%s)" % eroare, False
	schimbata = tema != activa(dom_skins) or (varianta is not None and varianta != variantaActiva())
	return True, _t(traducere, "Tema interfeței de pe televizor: %s.") % _t(traducere, NUME[tema]), schimbata


def stare(config=None, dosar=None, exista=None, traducere=None, dom_skins=None):
	"""What the screen and web page show: themes, choice, current theme, if interface needs restart."""
	ales = aleasa(config)
	acum = activa(dom_skins)
	pro = proDisponibil(dosar, exista)
	lipsa = [t for t in TEME if not disponibila(t, dosar, exista)]
	teme = []
	for t in TEME:
		teme.append({
			"id": t,
			"nume": _t(traducere, NUME[t]),
			"eticheta": _t(traducere, ETICHETA[t]),
			"scurt": _t(traducere, SCURT[t]),
			"descriere": _t(traducere, DESCRIERE[t]),
			"aleasa": t == ales,
			"activa": t == acum,
			"disponibila": t not in lipsa,
		})
	imaginii = skinImaginii(config)
	alegere, aplicata = varianta(config), variantaActiva()
	return {"aleasa": ales, "activa": acum, "pro_disponibil": pro, "simplu_disponibil": "simplu" not in lipsa,
		"lipsa": lipsa, "nota_lipsa": _t(traducere, TEXT_LIPSA[lipsa[0]]) if lipsa else "",
		"varianta": alegere, "varianta_activa": aplicata,
		"variante": [{"id": k, "nume": _t(traducere, v)} for k, v in VARIANTE.items()],
		"repornire": imaginii and (ales != acum or alegere != aplicata), "teme": teme,
		"skin_imaginii": imaginii, "nota_skin": "" if imaginii else textAltSkin(config, traducere)}


def adaugaRezolutieBara(children, skin_path):
	"""Supply the optional label for shipped layouts without it. Leave the XML templates intact."""
	import xml.etree.ElementTree as ET
	codec = None
	for widget, path in children:
		if path != skin_path or widget.tag != "widget":
			continue
		arg = widget.findtext("convert[@type='HdsInfo']")
		if arg == "ResolutionBar":
			return
		if arg == "VideoCodecBar":
			codec = widget
	if codec is None:
		return
	# Anchor to the codec. The compact system icons take the space after it in Simplu.
	layout = {
		"670,63": ("770,63", "240,19", "HdsCond;18"),
		"910,63": ("920,6", "240,26", "HdsCond;21"),
		"388,932": ("970,974", "260,48", "HdsCond;26"),
	}.get(codec.get("position"))
	if layout:
		position, size, font = layout
		label = ET.Element("widget", dict(codec.attrib, position=position, size=size, font=font, halign="center"))
		ET.SubElement(label, "convert", type="HdsInfo").text = "ResolutionBar"
		children.append((label, skin_path))


def cale_poza(tema, dosar=None):
	"""Preview path for a skin (None for an unknown skin)."""
	if tema not in POZE:
		return None
	return os.path.join(dosar or DOSAR_SKIN, POZE[tema])


def rezolutieBaraPro(nod):
	"""Share the right-aligned Pro footer without changing the saved skin or the upper system row."""
	import copy
	import xml.etree.ElementTree as ET
	for index, widget in enumerate(nod):
		if widget.tag != "widget" or widget.get("position") != "704,940":
			continue
		if widget.get("source") != "session.CurrentService" or widget.get("render") != "Label":
			continue
		if len(widget) != 1 or widget[0].get("type") != "HdsSignal" or widget[0].text != "SysBar":
			continue
		result = copy.copy(nod)
		row = copy.deepcopy(widget)
		row[0].text = "SysBarVideo"
		row.insert(0, ET.Element("convert", type="HdsInfo"))
		row[0].text = "Resolution,Short"
		result[index] = row
		return result
	return nod


def _veciniReteaJos(text, updated):
	"""Keep the logo offset relative to each label's new rectangle."""
	neighbors = []
	for item in text.split("|"):
		key, _, target = item.partition("=")
		if key in updated:
			left, width = map(int, target.split(","))
			x, y, w, h = map(int, key.split(","))
			nx, ny, nw, nh = map(int, updated[key].split(","))
			item = "%s=%d,%d" % (updated[key], left + nx - x, width + nw - w)
		neighbors.append(item)
	return "|".join(neighbors)


def reteaJosBara(children, config=None):
	"""Move the network icon on the expanded TV bar, before scaling its layout rules."""
	if not getattr(getattr(_config(config).usage, "hds_bara_retea_jos", None), "value", False):
		return children
	try:
		return _aseazaReteaJos(children)
	except ValueError:
		# An incomplete or older layout must not prevent the TV bar from opening.
		return children


def _aseazaReteaJos(children):
	import copy
	import re

	# The Pro badges live outside the base panel. Leave custom layouts alone.
	def converter(w, kind, prefix):
		return next((c for c in w.findall("convert") if c.get("type") == kind and
			(c.text or "").startswith(prefix)), None)

	index = next((i for i, (w, _) in enumerate(children) if converter(w, "HdsReteaPictograma", "Pictograma|") is not None), None)
	if index is None:
		return children
	icon = children[index][0]
	if icon.get("size") != "48,36":
		return children
	pro = icon.get("position") == "1300,78"
	if pro:
		if not any(w.get("position") == "112,890" and converter(w, "HdsInfo", "Flag,hd") is not None for w, _ in children):
			return children
	elif icon.get("position") != "1458,86" or not any(w.get("position") == "1130,190" and w.get("size") == "262,32"
			and converter(w, "HdsInfo", "TechRight,") is not None for w, _ in children):
		return children

	# First reclaim the old slot using the theme's own hidden-icon geometry.
	# Each new rule restores the full width when the network icon is disabled.
	result = copy.deepcopy(children)
	icon = result[index][0]
	network = converter(icon, "HdsReteaPictograma", "Pictograma|")
	changes = {}
	for item in network.text.split("|")[1:]:
		key, _, target = item.partition("=")
		if target:
			changes[key] = target
	if pro:
		icon.set("position", "112,890")
		# Keep the six-pixel gutters and the right edge clear of the VPN badge.
		row = [("%d,890,%d,36" % (112 + i * 76, 70 if i < 6 else 84),
			"%d,%d" % (166 + i * 68, 62 if i < 6 else 78)) for i in range(7)]
	else:
		icon.set("position", "1130,188")
		row = [("1130,190,262,32", "1182,210")]
	changes.update(row)
	rules = ["Pictograma"]
	for key, target in row:
		x, y, width, height = key.split(",")
		left, size = target.split(",")
		rules.append("%s,%s,%s,%s=%s,%s" % (left, y, size, height, x, width))
	network.text = "|".join(rules)

	# Picon rules identify a label by its original rectangle. Track the new
	# rectangle and retain the same horizontal offset when the logo appears.
	updated = {}
	for w, _ in result:
		key = w.get("position", "") + "," + w.get("size", "")
		if key in changes:
			x, y, width, height = key.split(",")
			left, size = changes[key].split(",")
			w.set("position", left + "," + y)
			w.set("size", size + "," + height)
			tech = converter(w, "HdsInfo", "TechRight,")
			if tech is not None:
				tech.text = re.sub(r"(Fit=[^,:]+:\d+:)\d+", lambda m: m[1] + size, tech.text)
		elif w.get("render") == "Label" and (converter(w, "HdsInfo", "Name,If") is not None or
				converter(w, "HdsInfo", "ChannelNumber,Infobar") is not None):
			x, y, width, height = key.split(",")
			if (y, height) == ("18", "56"):
				w.set("position", x + ",26")
			elif (y, height) == ("792", "84"):
				# Lower the text centre by eight pixels inside the existing Pro card.
				w.set("position", x + ",808")
				w.set("size", width + ",68")
		else:
			continue
		updated[key] = w.get("position") + "," + w.get("size")
	if not changes.keys() <= updated.keys():
		return children
	for w, _ in result:
		if w.get("vecini"):
			w.set("vecini", _veciniReteaJos(w.get("vecini"), updated))
	return result


def spatiereBaraPro(nod, font, translate):
	"""Lay out translated Pro labels on the design grid before screen scaling."""
	if nod.get("size") != "1920,1080":
		return nod
	from copy import deepcopy

	def measure(widget, text):
		from enigma import eLabel, eSize
		width = eLabel.calculateTextSize(font(widget.get("font")), text, eSize(4096, 128), True).width()
		if width <= 0:
			raise ValueError("No glyph metrics")
		return width

	def place(widget, x, width=None):
		widget.set("position", "%d,%s" % (x, widget.get("position").split(",")[1]))
		if width is not None:
			widget.set("size", "%d,%s" % (width, widget.get("size").split(",")[1]))

	try:
		result = deepcopy(nod)
		if nod.get("name") == "InfoBar":
			from Components.Converter import HdsCommon
			HdsCommon.refresh_lang()
			tag = result.find("widget[convert='Label,next,Upper']")
			event = "widget[@source='session.Event_Next']"
			clock = result.find(event + "[convert='StartTime']")
			title = result.find(event + "[convert='Name']")
			# Preserve the title's right edge and leave room for the duration.
			end = int(title.get("position").split(",")[0]) + int(title.get("size").split(",")[0])
			left = int(tag.get("position").split(",")[0])
			tagWidth = max(96, measure(tag, HdsCommon.upper(HdsCommon.tr("next"))) + 6)
			clockWidth = max(84, measure(clock, "00:00") + 6)
			clockX = left + tagWidth + 8
			titleX = clockX + clockWidth + 18
			if titleX >= end:
				return nod
			place(tag, left, tagWidth)
			place(clock, clockX, clockWidth)
			place(title, titleX, end - titleX)
		else:
			# Keep 10 px between marker and text, then 40 px to the next marker.
			x = int(result.find("eLabel[@backgroundColor='key_red']").get("position").split(",")[0])
			limit = int(result.find("eLabel[@text='INFO']").get("position").split(",")[0])
			for color, key in (("red", "Înregistrează"), ("yellow", "Sunet"), ("blue", "Extensii")):
				mark = result.find("eLabel[@backgroundColor='key_%s']" % color)
				label = result.find("eLabel[@text='%s']" % key)
				width = measure(label, translate(key))
				place(mark, x)
				x += int(mark.get("size").split(",")[0]) + 10
				if x + width + 6 > limit:
					return nod
				place(label, x, width + 6)
				x += width + 40
		return result
	except (ImportError, AttributeError, IndexError, TypeError, ValueError, RuntimeError):
		# Older skin packages or missing font metrics: keep the complete original row.
		return nod


def actualizeazaLocEcm():
	"""Rebuild just the live channel bar when its layout changes from TV or web."""
	if not skinImaginii():
		return
	from Screens.InfoBar import InfoBar
	if InfoBar.instance is not None:
		from skin import refaEcranActiv
		# hdsAseazaBara must read the new window origin on the next show.
		InfoBar.instance.hdsPozitieBara = None
		refaEcranActiv(InfoBar.instance)


def _subCeas(nod, cfg):
	"""Move the Pro top rows together, including the optional background panel."""
	if nod.get("size") != "1920,1080" or not skinImaginii(cfg):
		return nod
	try:
		if not (cfg.usage.hds_bara_ecm_dreapta.value and cfg.usage.hds_bara_ecm.value
				and cfg.usage.hds_bara_ecm_loc.value != "jos"):
			return nod
	except (AttributeError, KeyError):
		return nod
	import copy
	rez = copy.copy(nod)
	for i, w in enumerate(nod):
		if w.tag != "widget":
			continue
		key = w.findtext("convert[@type='HdsSignal']")
		if key in ("EcmLine", "EcmLineOn"):
			attrs = dict(w.attrib, position="1000,146", size="808,44")
			if key == "EcmLine":
				attrs["halign"] = "center"
		elif key == "SysBar" and nod.get("name") == "HdsInfoBarBase":
			# Leave the separate bottom status label in InfoBar untouched.
			position = "96,146" if w.get("render") == "FixedLabel" else "112,146"
			attrs = dict(w.attrib, position=position)
		else:
			continue
		rez[i] = copy.copy(w)
		rez[i].attrib = attrs
	return rez


def asezareEcm(nod, config=None):
	"""Add the optional lower row to a copy of the built-in TV bar only."""
	cfg = _config(config)
	if nod.get("name") != "InfoBar" or not skinImaginii(cfg):
		return nod
	nod = _subCeas(nod, cfg)
	try:
		loc = cfg.usage.hds_bara_ecm_loc.value
		if loc not in ("jos", "ambele") or not cfg.usage.hds_bara_ecm.value:
			return nod
	except (AttributeError, KeyError):
		return nod
	import copy
	import xml.etree.ElementTree as ET
	rez = copy.copy(nod)
	rez.attrib = nod.attrib.copy()
	if loc == "jos":
		for w in nod.findall("widget"):
			if w.findtext("convert[@type='HdsSignal']") in ("EcmLine", "EcmLineOn"):
				rez.remove(w)
	if nod.get("size") == "1920,1080":
		# The translated Extensions label ends at 806 and INFO starts at 1396.
		position, size = "810,978", "580,40"
	elif nod.get("size") == "1776,232":
		# Keep the lower safe margin and leave all technical fields in place.
		rez.set("position", "72,762")
		rez.set("size", "1776,272")
		position, size = "188,228", "1400,40"
	else:
		return nod
	w = ET.SubElement(rez, "widget", source="session.CurrentService", render="Label",
		position=position, size=size, font="HdsCond;26", foregroundColor="hdsGood",
		transparent="1", halign="center", valign="center", noWrap="1", zPosition="8")
	ET.SubElement(w, "convert", type="HdsSignal").text = "EcmLine,Full"
	return rez


def ipBara(children, config=None):
	"""Lay out the local address after merging the TV and shared radio panels."""
	try:
		if not _config(config).usage.hds_bara_ip.value:
			return children
	except (AttributeError, KeyError):
		return children

	import copy
	import xml.etree.ElementTree as ET
	flag = None
	template = None
	for w, path in children:
		if w.findtext("convert[@type='HdsInfo']") == "IsFHD":
			flag, flag_path = w.get("position"), path
		if w.get("conditional") == "hdsBaraIp":
			template = w
		elif w.findtext("convert[@type='HdsSignal']", "").split(",")[0] == "NetIp":
			return children  # Keep a user's existing box.
	if flag not in ("112,890", "166,890", "680,33", "920,33"):
		return children
	pro = flag.endswith(",890")
	if pro:
		# Keep the codec below the next title and to the left of the system readings.
		moves = {"112,932": "360,932", "280,932": "528,932", "388,932": "636,938",
			"704,940": "912,940"}
		position, size, font = "112,932", "240,32", "HdsCond;22"
	else:
		position, size, font = flag.split(",")[0] + ",63", "184,19", "HdsCond;17"
		moves = {"670,63": "872,63", "910,63": "1112,63"}
		if flag == "920,33":
			moves["1154,63"] = "1210,63"
			for x in (1020, 1044, 1150, 1174, 1280, 1304):
				moves["%d,63" % x] = "%d,63" % (x + 190)

	result = []
	for w, path in children:
		pos = w.get("position")
		if w is template:
			w = copy.deepcopy(w)
			del w.attrib["conditional"]
		elif pos in moves:
			w = copy.deepcopy(w)
			w.set("position", moves[pos])
			if pos in ("704,940", "1154,63"):
				w.set("size", "892,25" if pro else "380,19")
		result.append((w, path))
	if template is None:
		# Classic, Simple and earlier versions of the Pro package.
		w = ET.Element("widget", source="session.CurrentService", render="Label",
			position=position, size=size, font=font, foregroundColor="hdsBrandLight",
			backgroundColor="hdsCell", transparent="0", halign="center", valign="center",
			noWrap="1", zPosition="6")
		ET.SubElement(w, "convert", type="HdsSignal").text = "NetIp,Local"
		result.append((w, flag_path))
	return result


def asezareBara(nod, config=None):
	"""Apply the chosen layout without changing the shared template."""
	cfg = _config(config)
	if nod.get("name") != "HdsInfoBarBase":
		return nod
	nod = _subCeas(nod, cfg)
	try:
		pornit = cfg.usage.hds_bara_canal_sus.value
	except (AttributeError, KeyError):
		pornit = False
	try:
		mare = cfg.usage.hds_bara_marime_sigla.value == "mare"
	except (AttributeError, KeyError):
		mare = False
	# Cascada shares the compact panel size with Classic, which already
	# has a rate label. Pro supplies its own in the full-screen layout.
	add_rate = (nod.get("size") == "1776,232"
		and hasattr(getattr(cfg, "usage", None), "hds_bara_bitrate")
		and not any(c.text == "Bitrate,Mbps,FirstBar" for c in nod.iter("convert")))
	if not (pornit or mare or add_rate):
		return nod
	import copy
	import xml.etree.ElementTree as ET
	rez = copy.deepcopy(nod) if pornit or mare else copy.copy(nod)
	if add_rate:
		# Keep the space above the badges transparent. FirstBar handles
		# live settings changes and polls only while enabled and visible.
		w = ET.SubElement(rez, "widget", source="session.CurrentService", render="Label",
			position="1356,2", size="232,30", font="HdsCond;22", foregroundColor="hdsBrandLight",
			backgroundColor="hdsPanel", transparent="1", halign="center", valign="center", noWrap="1", zPosition="3")
		ET.SubElement(w, "convert", type="HdsInfo").text = "Bitrate,Mbps,FirstBar"
	if not pornit:
		if mare:
			from Components.HdsPiconBare import maresteSigla
			maresteSigla(rez)
		return rez
	pro = int(nod.get("size", "0,0").split(",")[1]) > 500
	numeSus = {}
	for w in rez.findall("widget"):
		converters = [(c.get("type"), c.text or "") for c in w.findall("convert")]
		if pro and w.get("render") == "Label" and any(t == "HdsInfo" and v.startswith("Name,") for t, v in converters):
			if mare:
				# Keep distinct boxes for the labels with and without a channel number.
				vechi = w.get("position"), w.get("size")
				x = int(vechi[0].split(",")[0])
				numeSus[vechi] = x, 768, 1524 - x, 48
				w.set("position", "%d,768" % x)
				w.set("size", "%d,48" % (1524 - x))
			else:
				w.set("position", "264,768")
				w.set("size", "1260,48")
			w.set("backgroundColor", "hdsPanelSolid")
			w.set("zPosition", "8")
			for c in w.findall("convert"):
				if c.get("type") == "HdsInfo":
					c.text = (c.text or "").split(",Fit=")[0]
		elif pro and w.get("source") == "global.CurrentTime" and any(v == "Format:%H:%M" for t, v in converters):
			w.set("position", "1620,768")
			w.set("size", "188,48")
			w.set("font", "HdsBold;34")
		elif pro and w.get("source") == "session.Event_Now" and w.get("render") == "Label":
			x, _y = w.get("position").split(",")
			width, _h = w.get("size").split(",")
			w.set("position", x + ",818")
			w.set("size", width + ",34")
			w.set("font", "HdsCond;28")
	if mare:
		from Components.HdsPiconBare import maresteSigla
		maresteSigla(rez, numeSus)
	# Active tuner, empty for files and IPTV.
	w = ET.SubElement(rez, "widget", source="session.CurrentService", render="Label",
		position="1220,980" if pro else "1590,190", size="150,34", font="HdsCond;26",
		foregroundColor="hdsBrandLight", backgroundColor="hdsPanelSolid", transparent="1", halign="right",
		valign="center", noWrap="1", zPosition="8")
	ET.SubElement(w, "convert", type="HdsSignal").text = "Tuner"
	return rez


def cadruBara(nod):
	"""Return the original channel panel in the theme's 1920x1080 coordinates."""
	try:
		x, y = map(int, nod.get("position", "").split(","))
		w, h = map(int, nod.get("size", "").split(","))
	except (ValueError, AttributeError):
		return None
	if (x, y, w, h) == (0, 0, 1920, 1080):
		# Pro uses one transparent window for the header and the lower panel.
		return (96, 772, 1728, 254)
	if 0 < w <= 1920 and 0 < h <= 540:
		return x, y, w, h
	return None


def geometrieBara(nod, copii, config=None):
	"""Transform expanded panels on private copies, before desktop scaling."""
	cfg = _config(config)
	if not getattr(getattr(cfg.usage, "hds_bara_reglaj", None), "value", False):
		return nod, copii
	cadru = cadruBara(nod)
	if not cadru:
		return nod, copii
	import copy
	import re
	x, y, latime, inaltime = cadru
	pro = nod.get("size") == "1920,1080"
	margine = int(cfg.usage.hds_bara_margini.value)
	jos = int(cfg.usage.hds_bara_jos.value)
	noua = 1920 - 2 * margine
	sus = 1080 - jos - inaltime
	rez = copy.copy(nod)
	rez.attrib = dict(nod.attrib)
	if not pro:
		rez.set("position", "%d,%d" % (margine, sus))
		rez.set("size", "%d,%d" % (noua, inaltime))
	if latime == noua and not pro:
		return rez, copii

	def stanga(v):
		return margine + round((v - x) * noua / latime) if pro else round(v * noua / latime)

	def lungime(a, w):
		# Keep adjacent Pro borders aligned, and never shrink the hidden
		# Simple logo card below its original width around a fixed-size logo.
		if not w:
			return 0
		if pro:
			return max(1, stanga(a + w) - stanga(a))
		return w if a < 0 else max(1, round(w * noua / latime))

	dy = sus - y if pro else 0

	def regula(match, logo=None):
		a, b, w, h, c, l = map(int, match.groups())
		left, target = stanga(c), lungime(c, l)
		if a < 0 and logo is not None:
			# Preserve the original padding on both sides of the logo.
			left, target = stanga(logo) - (logo - c), l
		return "%d,%d,%d,%d=%d,%d" % (stanga(a), b + dy, lungime(a, w), h, left, target)

	model = re.compile(r"(-?\d+),(-?\d+),(\d+),(\d+)=(-?\d+),(\d+)")

	def transforma(widget):
		try:
			a, b = map(int, widget.get("position", "").split(","))
			w, h = map(int, widget.get("size", "").split(","))
		except ValueError:
			return widget
		if pro and b < 540:
			return widget
		r = copy.deepcopy(widget)
		if pro and r.get("render") == "Label":
			# The optional channel name and clock start above the panel.
			# Keep their bottom edge aligned with the programme row.
			if b < y < b + h:
				h, b = b + h - y, y
			# The extra tuner label would run past the right edge and
			# cover the access badge. Use the gap before the INFO key.
			if a + w > x + latime and any(c.text == "Tuner" for c in r.findall("convert[@type='HdsSignal']")):
				a, b = 1226, 981
		fixed = r.get("render") == "Picon" or (
			r.get("render") == "Pixmap" and r.find("convert[@type='HdsReteaPictograma']") is not None)
		l = w if fixed else lungime(a, w)
		left = stanga(a)
		r.set("size", "%d,%d" % (l, h))
		if pro and r.get("pixmap", "").endswith("/bara_jos.png"):
			r.set("scale", "1")
		if r.get("vecini"):
			r.set("vecini", model.sub(lambda m: regula(m, a), r.get("vecini")))
			if pro and r.get("render") == "Picon":
				# At minimum width the first column can overlap the fixed logo.
				for rule in model.finditer(r.get("vecini")):
					if int(rule[5]) > left:
						left = max(margine, min(left, int(rule[5]) - w - 2))
		r.set("position", "%d,%d" % (left, b + dy))
		for c in r.findall("convert"):
			if c.get("type") == "HdsReteaPictograma" and c.text:
				c.text = model.sub(regula, c.text)
			elif c.get("type") == "HdsInfo" and c.text and "Fit=" in c.text:
				c.text = re.sub(r"(Fit=[^,:]+:\d+:)(\d+)", lambda m: m[1] + str(lungime(a, int(m[2]))), c.text)
		return r

	return rez, [(transforma(w), path) for w, path in copii]


def refaBara():
	"""Rebuild only the long-lived TV bar after a confirmed change."""
	from Screens.InfoBar import InfoBar
	from skin import refaEcranActiv
	refaEcranActiv(InfoBar.instance)


def previzualizareBara(session):
	"""Render the real template and live service sources in a disposable dialog."""
	from Screens.Screen import Screen
	from Screens.InfoBar import InfoBar
	from Components.ActionMap import ActionMap
	from enigma import eTimer

	class Previzualizare(Screen):
		hdsEcranPropriu = True

		def __init__(self, session):
			Screen.__init__(self, session)
			self.skinName = "InfoBar"
			self.hdsPozitieBara = None
			self.onLayoutFinish.append(self.aseaza)
			self["actions"] = ActionMap(["OkCancelActions"], {"ok": self.close, "cancel": self.close})
			self.ceas = eTimer()
			self.ceas.callback.append(self.close)
			self.onShown.append(lambda: self.ceas.start(8000, True))
			self.onClose.append(self.ceas.stop)

		def aseaza(self):
			InfoBar.hdsAseazaBara(self)

	session.open(Previzualizare)
	return True


def antetCuIp(nod, procent):
	"""Reserve space before the network icon without changing the cached XML or the other pages."""
	from copy import copy, deepcopy
	import xml.etree.ElementTree as ET

	# Both header layouts use the same date, network icon and 174 px logo offset.
	sigla = nod.find("widget[@render='Picon']")
	data = nod.find("widget[@position='1594,66']")
	icon = nod.find("widget[@position='1546,68']")
	if sigla is None or data is None or icon is None or icon.find("convert[@type='HdsReteaPictograma']") is None:
		return nod
	for x in (246, 140):
		titlu = nod.find("widget[@position='%d,66']" % x)
		if titlu is not None and titlu.findtext("convert[@type='EventName']") == "Name":
			break
	else:
		return nod

	# Keep both 12 px gaps even at the largest text setting.
	latime = 188 * max(100, procent) // 100
	stanga = 1546 - 12 - latime
	final = stanga - 12
	reguli = sigla.get("vecini", "").split("|")
	prefix = "%d,66,%s=" % (x, titlu.get("size"))
	for i, regula in enumerate(reguli):
		if regula.startswith(prefix):
			reguli[i] = "%d,66,%d,40=%d,%d" % (x, final - x, x + 174, final - x - 174)
			break
	else:
		return nod

	rez = copy(nod)
	for i, w in enumerate(nod):
		# A locally customized skin may already display the address.
		if w.get("position", "").endswith(",66") and w.findtext("convert") == "NetIp":
			return nod
		if w is sigla:
			rez[i] = deepcopy(w)
			rez[i].set("vecini", "|".join(reguli))
		elif w is titlu:
			rez[i] = deepcopy(w)
			rez[i].set("size", "%d,40" % (final - x))
		elif w is icon:
			rez[i] = deepcopy(w)
			rez[i].find("convert[@type='HdsReteaPictograma']").text = (
				"Pictograma|%d,66,%d,40=%d,%d" % (stanga, latime, stanga, latime + 48))
	ip = ET.SubElement(rez, "widget", dict(data.attrib, source="session.CurrentService",
		position="%d,66" % stanga, size="%d,40" % latime, foregroundColor="hdsText2", zPosition="3"))
	ET.SubElement(ip, "convert", type="HdsSignal").text = "NetIp"
	return rez


def cadruListaCanale(nod):
	"""Remove the permanent green dot and space the Pro network icon between quality and time."""
	import copy
	icon = nod.find("widget[@position='1526,26']/convert[@type='HdsReteaPictograma']")
	if icon is None or nod.get("name") != "HdsCadruListaCanale":
		return nod
	result = copy.deepcopy(nod)
	dot = result.find("eLabel[@position='1226,38'][@size='12,12'][@backgroundColor='hdsGood']")
	if dot is not None:
		result.remove(dot)
	# Keep the time and date right edges fixed, including when the icon disappears.
	for w in result.findall("widget[@source='global.CurrentTime']"):
		if w.get("position") in ("1590,8", "1590,56"):
			w.set("position", "1606," + w.get("position").split(",")[1])
			w.set("size", "138," + w.get("size").split(",")[1])
	w = result.find("widget[@position='1526,26']")
	w.set("position", "1550,26")
	w.find("convert[@type='HdsReteaPictograma']").text = "Pictograma|1606,8,138,48=1534,210|1606,56,138,28=1534,210"
	return result


def _locBara(w, x, y, width, height):
	w.set("position", "%d,%d" % (x, y))
	w.set("size", "%d,%d" % (width, height))


def _siglaBara(w, pro, card, top):
	"""Preserve each right edge and let the existing renderer reclaim space on channels without a logo."""
	from Components.HdsPiconBare import reguli
	_locBara(w, 104 if pro else 24, 801 if pro else 6, 236, 142)
	rules = []
	shift = 244 if pro else 260
	for x, y, width, height, _left, size in reguli(w.get("vecini")):
		if x < 0:
			continue
		if top and x in (120, 264):
			y, width, height = 776, 1524 - x, 40
		size = width if size == width else width - shift
		rules.append("%d,%d,%d,%d=%d,%d" % (x, y, width, height, x + shift, size))
	if not pro:
		rules.append("24,132,1728,6=284,1468")
		if card:
			rules.append("-2000,3,252,148=16,252")
	w.set("vecini", "|".join(rules))


def insigneSubFta(children, config=None):
	"""Reflow only the expanded first bar, before scaling and renderer creation."""
	try:
		if not _config(config).usage.hds_bara_insigne_sub_fta.value:
			return children
	except (AttributeError, KeyError):
		return children
	import copy
	import xml.etree.ElementTree as ET
	logo, logo_path = next(((w, p) for w, p in children if w.get("render") == "Picon"), (None, None))
	if logo is None or logo.get("size") not in ("140,84", "150,90", "180,108") or not logo.get("vecini"):
		return children
	pro = logo.get("position", "").startswith("104,")
	card = not pro and "-2000," in logo.get("vecini")
	top = pro and any(w.get("position", "").endswith(",768") for w, _ in children)
	start = 112 if pro else (920 if card else 680)
	result = []
	rate = None
	for original, path in children:
		w = copy.deepcopy(original)
		info = w.findtext("convert[@type='HdsInfo']", "")
		signal = w.findtext("convert[@type='HdsSignal']", "")
		pos = w.get("position", "")
		render = w.get("render")
		if original is logo:
			_siglaBara(w, pro, card, top)
		elif info == "Bitrate,Mbps,FirstBar":
			# The original rate box includes several frame edges in Pro.
			if render == "Label":
				rate = (w, path)
			continue
		elif signal in ("SysCpu", "SysMem", "SysTemp"):
			index = ("SysCpu", "SysMem", "SysTemp").index(signal)
			x = (856 if pro else 1008) + index * 116
			y = 938 if pro else 10
			if render == "HdsSysIcon":
				_locBara(w, x, y, 32, 32)
			else:
				_locBara(w, x + 36, y, 78, 32)
				w.set("font", "HdsCond;22")
		elif signal in ("SysBar", "SysBarVideo", "SysBarOn"):
			if pro and pos != "704,940":
				continue
			_locBara(w, 856 if pro else 1008, 938 if pro else 10, 344, 32)
			w.set("halign", "left")
			w.set("font", "HdsCond;22")
		elif info == "VideoCodecBar":
			if pro:
				_locBara(w, 352, 938, 300, 32)
			else:
				_locBara(w, 1360, 10, 108, 32)
		elif pro:
			if pos.endswith(",890"):
				x = int(pos.split(",")[0])
				_locBara(w, 1264 + x - start, 938, int(w.get("size").split(",")[0]), 32)
			elif pos in ("112,932", "280,932"):
				w.set("position", "352,892" if pos == "112,932" else "520,892")
			elif top and render == "Label" and info.startswith("Name,"):
				x = 264 if "IfNumber" in info else 120
				_locBara(w, x, 776, 1524 - x, 40)
			elif signal == "Tuner":
				_locBara(w, 1240, 980, 136, 34)
		else:
			if pos.startswith("-2000,") and card:
				_locBara(w, -2000, 3, 252, 148)
			elif info in ("IsFta", "IsCrypted", "Flag,crypt", "Flag,fta") or signal == "AccessBadge":
				_locBara(w, 1478, 10, 110, 30)
			elif pos.endswith(",33") and start <= int(pos.split(",")[0]) <= start + 468:
				w.set("position", "%d,46" % (1040 + int(pos.split(",")[0]) - start))
			elif pos.endswith(",144"):
				w.set("position", pos.split(",")[0] + ",152")
				w.set("size", w.get("size").split(",")[0] + ",34")
			elif info.startswith("BarLeft,"):
				_locBara(w, 184, 190, 408, 32)
				w.find("convert[@type='HdsInfo']").text = info.replace(":24:568", ":24:408")
		result.append((w, path))
	# Cascada has no rate widget of its own. Use the same opt-in converter in every theme.
	if rate is None:
		w = ET.Element("widget", source="session.CurrentService", render="Label", foregroundColor="hdsBrandLight",
			transparent="1", valign="center", noWrap="1", zPosition="3")
		ET.SubElement(w, "convert", type="HdsInfo").text = "Bitrate,Mbps,FirstBar"
		rate = (w, logo_path)
	w, path = rate
	_locBara(w, 704 if pro else 24, 938 if pro else 190, 148, 32)
	w.set("font", "HdsCond;22")
	w.set("halign", "left")
	result.append(rate)
	return result
