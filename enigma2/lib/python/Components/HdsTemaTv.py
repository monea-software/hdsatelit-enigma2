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
# previzualizarile din pachetul skinului (capturi din emulator, 640x360, paleta implicita)
POZE = {"clasic": "tema/clasic.jpg", "pro": "tema/pro.jpg", "simplu": "tema/simplu.jpg"}


def N_(text):
	return text


# numele si descrierile, traduse la afisare (in romana in cod, ca restul ecranelor Hds)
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
# mesajul cand fisierul unei teme lipseste din skinul instalat
TEXT_LIPSA = {
	"pro": N_("Tema Pro lipsește din skinul instalat. Actualizează skinul HDSatelit."),
	"simplu": N_("Tema Cascada lipsește din skinul instalat. Actualizează skinul HDSatelit."),
}


# textele scrise in HDSatelit/skin_pro.xml (text="..."), traduse de skin.py prin _(): marcate aici ca sa ajunga in po/
# (xgettext nu citeste skinul). Lista o da unealta skinului (fa_skin_pro.py --texte); proba
# test_skin_pro_tv.py cere ca fiecare text din skin_pro.xml sa fie aici.
TEXTE_SKIN_PRO = (
	N_("Înregistrează"),
	N_("Sunet"),
	N_("Extensii"),
	N_("Ghid TV"),
	N_("Închide"),
	N_("Volum"),
	N_("Despre această setare"),
)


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
	"""Valoarea skinului ales (config.skin.primary_skin), "HDSatelit/skin.xml" cand nu se poate citi."""
	try:
		return _config(config).skin.primary_skin.value or SKIN_IMAGINE
	except Exception:
		return SKIN_IMAGINE


def skinImaginii(config=None):
	"""True cand skinul ales e HDSatelit (singurul cu teme)."""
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
	"""Fisierul ecranelor unei teme (None pentru Clasic: skin.xml insusi)."""
	if tema not in FISIERE:
		return None
	return os.path.join(dosar or DOSAR_SKIN, FISIERE[tema])


def disponibila(tema, dosar=None, exista=None):
	"""True cand tema se poate alege: Clasic mereu, Pro si Simplu numai cu fisierul lor in pachetul skinului."""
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
	"""True cand pachetul skinului are ecranele Pro (skin_pro.xml)."""
	return disponibila("pro", dosar, exista)


def simpluDisponibil(dosar=None, exista=None):
	"""True cand pachetul skinului are ecranele Simplu (skin_simplu.xml)."""
	return disponibila("simplu", dosar, exista)


def aleasa(config=None):
	"""Tema aleasa (cea de la urmatoarea pornire a interfetei)."""
	try:
		v = _config(config).skin.tema_tv.value
	except Exception:
		return IMPLICITA
	return v if v in TEME else IMPLICITA


def activa(dom_skins=None):
	"""Tema cu care a pornit interfata acum: "pro" / "simplu" daca skin.py a incarcat skin_pro.xml / skin_simplu.xml
	(radacina lor are hds-tema="pro" / "simplu"; caile nu ajung, fisierele stau in acelasi dosar), altfel "clasic"."""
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
	"""SystemInfo["HdsTemaSimplu"]: randurile din setup.xml cu requires="!HdsTemaSimplu" (aspectul listei de canale,
	pe televizor si in web) se ascund cand interfata a pornit cu Simplu. Pus de skin.py (loadSkinData)."""
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo[SYSTEMINFO] = esteSimplu(dom_skins)
	except Exception:
		pass


def seteaza(tema, config=None, configfile=None, dosar=None, exista=None, traducere=None, dom_skins=None):
	"""Alege tema. (bun, mesaj, schimbata): schimbata = tema aleasa difera acum de cea cu care a pornit interfata."""
	if tema not in TEME:
		return False, _t(traducere, "Tema necunoscută."), False
	if not skinImaginii(config):
		return False, textAltSkin(config, traducere), False
	if not disponibila(tema, dosar, exista):
		return False, _t(traducere, TEXT_LIPSA[tema]), False
	c = _config(config)
	try:
		c.skin.tema_tv.value = tema
		c.skin.tema_tv.save()
		if configfile is None:
			from Components.config import configfile as cf
			configfile = cf
		configfile.save()
	except Exception as eroare:
		return False, _t(traducere, "Setarea nu se poate salva acum.") + " (%s)" % eroare, False
	return True, _t(traducere, "Tema interfeței de pe televizor: %s.") % _t(traducere, NUME[tema]), tema != activa(dom_skins)


def stare(config=None, dosar=None, exista=None, traducere=None, dom_skins=None):
	"""Ce arata ecranul si pagina web: temele, alegerea, tema de acum, daca trebuie repornita interfata."""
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
	return {"aleasa": ales, "activa": acum, "pro_disponibil": pro, "simplu_disponibil": "simplu" not in lipsa,
		"lipsa": lipsa, "nota_lipsa": _t(traducere, TEXT_LIPSA[lipsa[0]]) if lipsa else "",
		"repornire": imaginii and ales != acum, "teme": teme,
		"skin_imaginii": imaginii, "nota_skin": "" if imaginii else textAltSkin(config, traducere)}


def cale_poza(tema, dosar=None):
	"""Calea previzualizarii unei teme (None pentru o tema necunoscuta)."""
	if tema not in POZE:
		return None
	return os.path.join(dosar or DOSAR_SKIN, POZE[tema])


def asezareBara(nod, config=None):
	"""Varianta ceruta a barei proprii, fara modificarea sablonului sau a temelor instalate."""
	cfg = _config(config)
	try:
		pornit = cfg.usage.hds_bara_canal_sus.value
	except (AttributeError, KeyError):
		pornit = False
	if not pornit or nod.get("name") != "HdsInfoBarBase":
		return nod
	import copy
	import xml.etree.ElementTree as ET
	rez = copy.deepcopy(nod)
	pro = int(nod.get("size", "0,0").split(",")[1]) > 500
	for w in rez.findall("widget"):
		converters = [(c.get("type"), c.text or "") for c in w.findall("convert")]
		if pro and w.get("render") == "Label" and any(t == "HdsInfo" and v.startswith("Name,") for t, v in converters):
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
	# Tunerul activ, gol la fisiere/IPTV, aceeasi sursa folosita de informatiile tehnice.
	w = ET.SubElement(rez, "widget", source="session.CurrentService", render="Label",
		position="1690,900" if pro else "1590,190", size="150,34", font="HdsCond;26",
		foregroundColor="hdsBrandLight", backgroundColor="hdsPanelSolid", transparent="1", halign="right",
		valign="center", noWrap="1", zPosition="8")
	ET.SubElement(w, "convert", type="HdsSignal").text = "Tuner"
	return rez
