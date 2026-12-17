# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTemaExterna.py: ce ii trebuie unei teme scrise de altii, numai cat e aleasa una. Tema ramane a omului; daca nu merge,
# omul afla de ce pe ecran si revine singur tema HD Satelit, fara bucle de repornire. Modulul se incarca numai la alegerea
# unei teme externe sau cu una aleasa: cu tema HD Satelit (Clasic, Pro) nu se incarca deloc. Nu importa nimic din enigma2 la
# incarcare (probele de pe PC).
#
# INCLUDERILE (puneIncluderile): <include filename="..." conditional="..."/> de la radacina se inlocuieste, pe locul lui, cu
# copiii radacinii fisierului inclus. Fisierul se cauta langa cel care il include, apoi langa tema, apoi in dosarul temelor.
# O conditie falsa lasa includerea deoparte; conditia stie BoxInfo/SystemInfo si, ca eval-ul din OE-Alliance, isfile(...) si
# open(...).read() (numai citire). Un fisier stricat, inclus in cerc sau lipsa fara conditie e o tema stricata (EroareTema);
# lipsa cu conditie adevarata se sare, ca in OE-Alliance.
# Un nume de ecran scris in mai multe fisiere ale temei ramane o singura data, cel pe care il foloseste OE-Alliance
# (ecraneCaInOeAlliance: al fisierului temei, apoi includerea de mai jos); in acelasi fisier castiga primul, iar intre tema si
# rezerva HD Satelit castiga tema, ca pana acum.
#
# POZITIILE (rezolvaRelative): position="fill", "e-10", "c-624", "50%", "20*f" si orice expresie cu + - * / si paranteze,
# fata de parinte (televizorul pentru un <screen>, ecranul pentru elementele lui). Se socoteste pe arborele expresiei, fara
# eval; o forma necunoscuta ramane cum e si merge mai departe ca pana acum (un rand in jurnal).
#
# FONTURILE (fontBun, fontRezerva): un fisier care nu e font opreste enigma2 din cod nativ, deci se verifica antetul si tabela
# inainte de addFont. Un font lipsa sau stricat ia locul numelui lui cu un font al imaginii cu acelasi rol.
#
# VERIFICAREA (verifica): inainte de activare, fara sa ruleze nimic din tema: tot XML-ul, includerile, rezolutia, fonturile,
# componentele cerute. Ce nu tine de ecranele esentiale nu opreste tema, ci se spune.
#
# JURNALUL ACTIVARII (ACTIVARE): supravietuieste repornirii receptorului. Se scrie inainte de alegere si la fiecare pornire
# cu tema in proba; fara el scris, tema nu se activeaza. Peste MAX_INCERCARI porniri fara sfarsitul probei, tema se retrage.
#
# CADERILE ECRANELOR (stivaDinTema): trei erori de ecran in 30 de secunde retrag tema numai daca macar una trece prin fisierele
# temei (dosarul ei sau fisierele pachetului opkg care a pus-o: convertoare, randatoare, pluginul ei). Un plugin care cade singur
# (constructorul lui, oricare ar fi tema) reporneste interfata ca pana acum, dar tema omului ramane (Obsidian-FHD retrasa de
# OAWeatherOverview, 12.11.2026).
#
# NUMELE CERUTE (ImportComponente, puneNumeLipsa): convertoarele si randatoarele din HdsConvertoareStraine si HdsRandatoareStraine se vad la
# import cu numele din XML numai cand nu exista fisierul (un pachet de tema care il aduce ramane al lui si se instaleaza fara conflict).
#
# PANOURILE CU ASEZARE (panouFaraNume): <panel position=... size=...> fara nume e un cadru: copiii se muta fata de el; "left", "right", "top",
# "bottom", "fill" si marimile cu "*" impart locul ramas.
#
# RAPORTUL (trimiteRaport): pe canalul rapoartelor pluginurilor (Components/HdsPluginExtern.py), cu fisierele temei, numai pe
# fir. Fraza despre echipa se spune numai dupa raspunsul serverului.

import copy
import hashlib
import json
import os
import posixpath
import re
import time
import sys
import xml.etree.ElementTree as ET

ACTIVARE = "/etc/enigma2/hds-tema-activare.json"
MAX_INCERCARI = 3
MAX_ADANCIME = 8
# bara, lista canalelor, meniul, setarile, ferestrele: fara ele tema nu se poate folosi
ESENTIALE = ("InfoBar", "SecondInfoBar", "ChannelSelection", "Menu", "Setup", "MessageBox", "ChoiceBox", "EPGSelection",
	"EventView", "Volume", "VirtualKeyBoard")
DOSAR_FONTURI = "/usr/share/fonts"
DOSAR_PYTHON = "/usr/lib/enigma2/python"
FONTURI_REZERVA = ("HdsRegular.ttf", "HdsBold.ttf", "HdsCond.ttf")
# rezerva unui ecran: cate componente lipsa fata de elementele cu sursa inseamna ca ecranul temei nu se poate folosi
FRACTIE_LIPSA = 2
MAX_ANUNTATE = 40


# ce dau modulele noastre, cu numele din XML
CONVERTOARE_NOASTRE = frozenset(("eCryptoInfo", "qatAccess", "qatEcmInfo", "qatServiceInfoEX", "MMTemp", "qatServiceName2", "qatReceiverInfo", "qatRouteInfo", "ExtraInfo", "E2MDBEventInfo", "RaedQuickServName2", "PinguServiceInfo", "FhromaExtra", "ClientsStreaming", "CpuUsage", "CryptoInfo", "EventInfo", "ExtendedServiceInfo", "HddState", "LayoutInfo", "MovieReference",
	"PliExtraInfo", "RotorPosition", "ServiceName2", "ServiceOrbitalPosition", "StreamInfo", "TransponderInfo", "VAudioInfo", "VNetSpeedInfo", "VServiceInfo",
	"SCServicePosition", "AnalogClock", "ConfigEntryTestVisible", "ConverterRotator", "TextCase", "ReceiverInfo", "YWeather", "PumServiceInfos", "AglareServiceInfoEX", "OAWeather", "XWeather", "MSNWeather", "RouteInfo", "MXRouteInfo", "MetrixHDChannelCryptoInfo", "pliCaidDisplay", "MetrixHDRefString", "EMCClockToText", "xtraInfo", "AXBlueRefString", "AXBluePrimeTime",
	"AXBlueServiceName", "AXBlueServiceNameEventNobile", "AXBlueServiceInfo", "AXBlueCryptInfo", "AXBlueEmuInfo", "AXBlueCPUInfo", "AXBlueSTBinfo", "AXBlueBlinkingClock", "AXBlueReceiverInfo",
	"NitroAccess", "NitroBase", "NitroCPU", "NitroSpace", "NitroFHDReceiverInfo", "NitroExtra", "NitroTemp", "NitroMSNWeather", "EventName2", "MaggyEventName", "ServiceInfoEX", "PaxRefString", "PaxCaidDisplay", "pCaidInfo2", "HddSleepingState"))
# RunningText nu e aici: imaginea il are ca fisier (Components/Renderer/RunningText.py), cu optiunile lui
RANDATOARE_NOASTRE = frozenset(("qatRunningText", "qatNxtEvnt", "ChannelNumber", "CiModuleControl", "NextEpgInfo", "NextEvents", "PiconBg", "Rectangle", "RegularLabel",
	"VRunningText", "VVolumeText", "VideoSize", "VolumeText", "Volume2Text", "Cover", "AudioIcon", "SingleEpgList", "AnalogClockLCD", "RatingIconLabel", "Bhclock",
	"xtraPoster", "xtraNextEvents", "xtraNxtEvnt", "xtraBanner", "xtraBackdrop", "xtraParental", "xtraStar", "xtraStar2", "xtraLogo", "OAWeatherPixmap", "XWeatherPixmap", "MSNWeatherPixmap", "AXBlueEmptyEpg", "AXBlueNextEvents", "AXBluePrimeTime", "AXBlueRunningText", "AXBlueVolume", "NitroFHDRun", "NitroCI", "NitroRoll", "NitroPiconUni", "MaggyRunningText", "EGPoster", "PosterX", "AglarePosterX"))
MODULE_NOASTRE = {"Converter": ("HdsConvertoareStraine", CONVERTOARE_NOASTRE), "Renderer": ("HdsRandatoareStraine", RANDATOARE_NOASTRE)}
# importuri scrise pentru Python 2 in fisierele aduse de teme ("from Poll import Poll")
IMPORTURI_VECHI = {"Poll": "Components.Converter.Poll", "Converter": "Components.Converter.Converter", "Renderer": "Components.Renderer.Renderer"}


def N_(text):
	return text


class EroareTema(Exception):
	"""O tema care nu se poate folosi; motiv = cuvantul din HdsSkinuri (TEXT_MOTIV)."""

	def __init__(self, motiv, detaliu=""):
		Exception.__init__(self, "%s: %s" % (motiv, detaliu))
		self.motiv = motiv
		self.detaliu = detaliu


MOTIV_XML = "xml"
MOTIV_INCLUDE = "include"
MOTIV_REZOLUTIE = "rezolutie"
# placa nu primeste rezolutia temei (hi_fb pe HiSilicon: cel mult 1920x1080; Fury-FHD pe 2K = 2560x1440, forum 948);
# detaliul: "<ce a ramas pe placa>|<ce cere tema>", de pilda "1920x1080|2560x1440"
MOTIV_REZOLUTIE_PLACA = "rezolutie_placa"
MOTIV_SCRIERE = "scriere"
MOTIV_CADERE = "cadere"
MOTIV_ECRANE = "ecrane"
MOTIV_NU_E_SKIN = "nu_e_skin"


def _jurnal(text):
	print("[HdsTemaExterna] %s" % text)


def _t(text, traducere=None):
	if traducere is not None:
		try:
			return traducere(text)
		except Exception:
			return text
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# ------------------------------------------------------------------ includerile

# OE-Alliance face eval(conditional) in skin.py, unde isfile si pathExists sunt la indemana, iar open e al lui Python; temele
# scrise pentru el isi aleg asa fisierele (Obsidian-FHD: bara vremii numai cu convertorul OAWeather pe receptor, fonturile
# sistemului sau ale temei, stilurile alese in setarile ei). Aici se stiu numai aceste intrebari despre fisiere, cu calea
# data ca text, si citirea unui fisier (open(cale).read(), cel mult CITIRE_CONDITIE caractere); nimic nu se scrie si nu se ruleaza.
FUNCTII_FISIERE = {"isfile": os.path.isfile, "isdir": os.path.isdir, "exists": os.path.exists, "pathExists": os.path.exists,
	"fileExists": os.path.exists}
CITIRE_CONDITIE = 65536
# o tema intreaba de fisierul unui convertor sau randator ca sa stie daca il are receptorul (Obsidian-FHD: linia rotorului numai
# cu RotorPosition); cele date de modulele noastre (MODULE_NOASTRE) nu au fisier, dar sunt pe receptor
_CALE_COMPONENTA = re.compile(r"/usr/lib/enigma2/python/Components/(Converter|Renderer)/(\w+)\.pyc?$")


def _fisierCeruta(functie, cale):
	"""Raspunsul la isfile(cale) & co.; True si pentru fisierul unei componente date de modulele noastre."""
	if functie(cale):
		return True
	m = _CALE_COMPONENTA.search(cale) if functie is not os.path.isdir else None
	return bool(m and m.group(1) in MODULE_NOASTRE and m.group(2) in MODULE_NOASTRE[m.group(1)][1])


def _functieFisier(func):
	"""Functia de fisiere ceruta (isfile, os.path.isfile, pathExists...) sau None."""
	import ast
	if isinstance(func, ast.Name):
		return FUNCTII_FISIERE.get(func.id)
	if isinstance(func, ast.Attribute) and func.attr in ("isfile", "isdir", "exists") and isinstance(func.value, ast.Attribute) \
			and func.value.attr == "path" and isinstance(func.value.value, ast.Name) and func.value.value.id == "os":
		return FUNCTII_FISIERE[func.attr]
	return None


def _citireFisier(nod, cutie):
	"""Textul fisierului pentru open(cale).read() sau open(cale, "r").read(); None cand nodul nu e asa."""
	import ast
	if not (isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute) and nod.func.attr == "read" and not nod.args
			and not nod.keywords):
		return None
	d = nod.func.value
	if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "open" and not d.keywords and 1 <= len(d.args) <= 2):
		return None
	cale = _valoareConditie(d.args[0], cutie)
	mod = _valoareConditie(d.args[1], cutie) if len(d.args) == 2 else "r"
	if not isinstance(cale, str) or mod not in ("r", "rt"):
		raise ValueError("citire nepermisa")
	# un fisier lipsa ridica eroarea, ca in Python: conditia e atunci falsa (conditieIncludere)
	with open(cale, encoding="utf-8", errors="replace") as f:
		return f.read(CITIRE_CONDITIE)


def _valoareConditie(nod, cutie):
	import ast
	if isinstance(nod, ast.Expression):
		return _valoareConditie(nod.body, cutie)
	if isinstance(nod, ast.BoolOp):
		# ca in Python: and se opreste la primul fals, or la primul adevarat (un open() dupa un isfile fals nu se mai citeste)
		sau = isinstance(nod.op, ast.Or)
		for v in nod.values:
			if bool(_valoareConditie(v, cutie)) == sau:
				return sau
		return not sau
	if isinstance(nod, ast.Call) and not nod.keywords and len(nod.args) == 1 and _functieFisier(nod.func) is not None:
		cale = _valoareConditie(nod.args[0], cutie)
		if not isinstance(cale, str):
			raise ValueError("cale nepermisa")
		return _fisierCeruta(_functieFisier(nod.func), cale)
	text = _citireFisier(nod, cutie)
	if text is not None:
		return text
	if isinstance(nod, ast.UnaryOp) and isinstance(nod.op, ast.Not):
		return not _valoareConditie(nod.operand, cutie)
	if isinstance(nod, ast.Compare) and len(nod.ops) == 1:
		a, b = _valoareConditie(nod.left, cutie), _valoareConditie(nod.comparators[0], cutie)
		op = nod.ops[0]
		if isinstance(op, ast.Eq):
			return a == b
		if isinstance(op, ast.NotEq):
			return a != b
		if isinstance(op, (ast.In, ast.NotIn)) and isinstance(b, (tuple, list, str)):
			return (a in b) if isinstance(op, ast.In) else (a not in b)
		raise ValueError("comparatie nepermisa")
	if isinstance(nod, ast.Constant) and isinstance(nod.value, (str, int, float, bool, type(None))):
		return nod.value
	if isinstance(nod, (ast.Tuple, ast.List)):
		return tuple(_valoareConditie(e, cutie) for e in nod.elts)
	if isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute) and isinstance(nod.func.value, ast.Name) \
			and (nod.func.value.id, nod.func.attr) in (("BoxInfo", "getItem"), ("SystemInfo", "get"), ("BoxInfo", "get")) \
			and not nod.keywords and 1 <= len(nod.args) <= 2:
		return cutie.getItem(*[_valoareConditie(x, cutie) for x in nod.args])
	# str(...), (...).startswith("7."): numai atat din apeluri; altceva nu se ruleaza
	if isinstance(nod, ast.Call) and isinstance(nod.func, ast.Name) and nod.func.id == "str" and len(nod.args) == 1 and not nod.keywords:
		return str(_valoareConditie(nod.args[0], cutie))
	if isinstance(nod, ast.Call) and isinstance(nod.func, ast.Attribute) and nod.func.attr in ("startswith", "endswith", "lower", "upper", "strip") and not nod.keywords:
		v = _valoareConditie(nod.func.value, cutie)
		if isinstance(v, str):
			return getattr(v, nod.func.attr)(*[_valoareConditie(x, cutie) for x in nod.args])
	raise ValueError("expresie nepermisa")


def conditieIncludere(expresie, cutie=None):
	"""True daca includerea se ia (expresia peste BoxInfo/SystemInfo si fisierele receptorului e adevarata); False pentru o
	expresie falsa sau pe care nu o stim: fisierele facute anume pentru alte imagini raman deoparte."""
	try:
		import ast
		if cutie is None:
			from Components.SystemInfo import BoxInfo as cutie
		return bool(_valoareConditie(ast.parse(expresie.strip(), mode="eval"), cutie))
	except Exception as e:
		_jurnal("conditional=%r nu se evalueaza, includerea ramane deoparte (%s)" % (expresie, e))
		return False


def verificaRezolutia(radacina):
	"""EroareTema cand tema cere o rezolutie care nu se poate pune (zero sau negativa): ar opri afisarea."""
	for c in radacina.findall("output"):
		if str(c.attrib.get("id") or "0") != "0":
			continue
		for r in c.findall("resolution"):
			try:
				bun = int(r.attrib.get("xres") or 720) > 0 and int(r.attrib.get("yres") or 576) > 0
			except ValueError:
				bun = False
			if not bun:
				raise EroareTema(MOTIV_REZOLUTIE, "%s x %s" % (r.attrib.get("xres"), r.attrib.get("yres")))


# REZOLUTIA PE PLACA (R2K, 0.7.5): o tema poate cere o interfata mai mare decat primeste driverul placii (Fury-FHD cu
# „Skin Resolution” 2K cere 2560x1440; hi_fb.ko al receptoarelor HiSilicon refuza orice latime peste 1920, masurat pe
# Viper 4K V20 pe 13.11.2026). La pornire, inainte sa se incarce tema, skin.py cere placii rezolutia temei
# (verificaRezolutiaPlacii, prin gMainDC); daca driverul o refuza, tema nu se incarca (ar fi desenata pe o suprafata mai
# mica: ecran stricat), interfata ramane pe tema HD Satelit si omul afla de ce. Alegerea temei ramane: cand tema isi
# schimba fisierul (omul pune FHD in setarile ei), porneste singura la repornirea urmatoare. Ce a ramas pe placa se tine
# minte in REZOLUTIE_PLACA, ca selectorul si pagina web sa spuna inainte de repornire (verifica, textAvertisment).
REZOLUTIE_PLACA = "/etc/enigma2/hds-rezolutie-placa.json"
LATIME_HDS, INALTIME_HDS = 1920, 1080


def rezolutieCeruta(radacina):
	"""(latime, inaltime) din <output id="0"><resolution> al temei, sau None."""
	for c in radacina.findall("output"):
		if str(c.attrib.get("id") or "0") != "0":
			continue
		for r in c.findall("resolution"):
			try:
				return int(r.attrib.get("xres") or 720), int(r.attrib.get("yres") or 576)
			except ValueError:
				return None
	return None


def _rez(t):
	return "%dx%d" % (t[0], t[1])


def citesteRezolutiaPlacii(cale=None):
	"""(latime, inaltime) cea mai mare pe care a tinut-o placa la un refuz, sau None (niciun refuz pana acum)."""
	try:
		with open(cale or REZOLUTIE_PLACA, encoding="utf-8") as f:
			d = json.load(f)
		m = d.get("maxim")
		return int(m[0]), int(m[1])
	except Exception:
		return None


def verificaRezolutiaPlacii(radacina, puneRezolutia, cale=None):
	"""skin.py, inainte sa incarce tema aleasa: puneRezolutia(latime, inaltime) cere placii rezolutia temei si intoarce ce
	a primit (gMainDC.resolutionX/Y). EroareTema(MOTIV_REZOLUTIE_PLACA) cand driverul a refuzat-o. Fara <output> sau cand
	placa nu se poate intreba (puneRezolutia cade, intoarce None sau 0), tema merge mai departe ca pana acum."""
	cerut = rezolutieCeruta(radacina)
	if cerut is None:
		return
	try:
		primit = puneRezolutia(cerut[0], cerut[1])
	except Exception as e:
		_jurnal("rezolutia %s nu s-a putut cere placii: %s" % (_rez(cerut), e))
		return
	if not primit or not primit[0] or not primit[1]:
		return
	primit = (int(primit[0]), int(primit[1]))
	cale = cale or REZOLUTIE_PLACA
	if primit == cerut:
		# placa a primit-o: o limita tinuta minte mai mica nu mai e adevarata (driver nou)
		m = citesteRezolutiaPlacii(cale)
		if m and (cerut[0] > m[0] or cerut[1] > m[1]):
			try:
				os.remove(cale)
			except OSError:
				pass
		return
	# la pornire placa sta inca pe modul de inceput al lui gFBDC (720x576), nu pe cel mai mare pe care il poate: se
	# intreaba si de 1920x1080 (interfata HD Satelit, pusa oricum imediat dupa, de loadSkinData), ca omul sa afle cat poate
	if primit[0] < LATIME_HDS or primit[1] < INALTIME_HDS:
		try:
			p = puneRezolutia(LATIME_HDS, INALTIME_HDS)
			if p and p[0] and p[1]:
				primit = (int(p[0]), int(p[1]))
		except Exception:
			pass
	_jurnal("placa a refuzat %s (driverul interfetei), poate %s: tema nu se incarca" % (_rez(cerut), _rez(primit)))
	if _areUndeScrie(cale):
		try:
			with open(cale, "w", encoding="utf-8") as f:
				json.dump({"maxim": list(primit), "refuzat": list(cerut), "ora": int(time.time())}, f)
		except (IOError, OSError):
			pass
	raise EroareTema(MOTIV_REZOLUTIE_PLACA, "%s|%s" % (_rez(primit), _rez(cerut)))


def depasestePlaca(latime, inaltime, cale=None):
	"""Detaliul refuzului ("1920x1080|2560x1440") cand o tema de latime x inaltime trece de ce a tinut placa la un refuz
	de dinainte, altfel "". Numai un avertisment: la pornire decide placa (verificaRezolutiaPlacii)."""
	m = citesteRezolutiaPlacii(cale)
	if not m or not latime or not inaltime or (latime <= m[0] and inaltime <= m[1]):
		return ""
	return "%s|%s" % (_rez(m), _rez((latime, inaltime)))


def caleInclus(fisier, dosare, dosar_teme=None):
	"""Calea fisierului inclus sau None. `dosare`: langa cel care il include, apoi langa tema; apoi dosarul temelor."""
	if fisier.startswith("/"):
		return fisier if os.path.isfile(fisier) else None
	for d in list(dosare) + ([dosar_teme] if dosar_teme else []):
		if d:
			cale = os.path.join(d, fisier)
			if os.path.isfile(cale):
				return cale
	return None


def _citesteXml(cale):
	"""ET.parse; un fisier al temei cu randuri in codarea veche a limbii (nu UTF-8) se citeste si el, ca in skin.py
	(HdsSkinuri.citesteXml); fara modul (probe cu fisierul singur), ET.parse ca pana acum."""
	try:
		from Components.HdsSkinuri import citesteXml
	except ImportError:
		return ET.parse(cale).getroot()
	return citesteXml(cale)


def puneIncluderile(radacina, dosar_tema, fisier_tema, dosar_teme=None, cutie=None, _lant=None, _vazute=None, _dosar=None, _ordine=None):
	"""Inlocuieste <include> cu copiii fisierelor incluse (si ale includerilor lor). EroareTema la un fisier lipsa, stricat,
	inclus in cerc sau prea adanc. Un ecran cu acelasi nume in mai multe fisiere ramane o singura data, cel pe care il
	foloseste OE-Alliance (ecraneCaInOeAlliance); in acelasi fisier ramane primul, ca pana acum."""
	lant = _lant if _lant is not None else (os.path.realpath(fisier_tema),)
	vazute = _vazute if _vazute is not None else set(lant)
	ordine = [] if _ordine is None else _ordine
	proprii = _primeleDinFisier(radacina)
	for el in list(radacina.findall("include")):
		poz = list(radacina).index(el)
		radacina.remove(el)
		fisier = (el.get("filename") or "").strip()
		conditie = el.get("conditional")
		if not fisier or (conditie and not conditieIncludere(conditie, cutie)):
			continue
		cale = caleInclus(fisier, [_dosar, dosar_tema], dosar_teme)
		if cale is None:
			if conditie:
				# cu conditie adevarata si fara fisier: se sare, ca in OE-Alliance (un rand in jurnal, tema merge mai departe)
				_jurnal("include %s: conditia e adevarata, dar fisierul lipseste; se sare" % fisier)
				continue
			raise EroareTema(MOTIV_INCLUDE, fisier)
		real = os.path.realpath(cale)
		if real in lant:
			raise EroareTema(MOTIV_INCLUDE, "%s (se include pe sine)" % fisier)
		if real in vazute:
			continue
		if len(lant) > MAX_ADANCIME:
			raise EroareTema(MOTIV_INCLUDE, "%s (prea adanc)" % fisier)
		try:
			inclus = _citesteXml(cale)
		except Exception as e:
			raise EroareTema(MOTIV_INCLUDE, "%s: %s" % (fisier, str(e)[:160]))
		vazute.add(real)
		if inclus.find("include") is not None:
			puneIncluderile(inclus, dosar_tema, fisier_tema, dosar_teme, cutie, lant + (real,), vazute, os.path.dirname(cale), ordine)
		else:
			ordine.extend(_primeleDinFisier(inclus))
		for i, copil in enumerate(list(inclus)):
			radacina.insert(poz + i, copil)
	ordine.extend(proprii)
	if _ordine is None:
		ecraneCaInOeAlliance(radacina, ordine)


def _primeleDinFisier(radacina):
	"""Ecranele unui fisier al temei, fiecare nume (cu id-ul lui) o singura data: primul, ca pana acum la noi."""
	vazute, rez = set(), []
	for x in radacina:
		if x.tag != "screen":
			continue
		k = (x.attrib.get("name"), x.attrib.get("id"))
		if k not in vazute:
			vazute.add(k)
			rez.append(x)
	return rez


def ecraneCaInOeAlliance(radacina, ordine):
	"""Intre fisierele temei, ca in OE-Alliance (skin.py, loadSkin: intai ecranele fisierelor incluse, in ordinea lor, apoi ale
	fisierului insusi, iar acelasi nume il inlocuieste pe cel de dinainte): castiga ecranul fisierului temei, apoi cel din
	includerea de mai jos. Temele se bizuie pe asta (Obsidian-FHD: skin_weather.xml pune bara vremii peste locul gol din
	skin_templates.xml, stilul Floating inlocuieste lista canalelor; o alta tema: meniul principal al ei, nu ecranul
	cu acelasi nume al unui plugin dintr-un fisier inclus). In acelasi fisier ramane primul, ca pana acum. Aici, unde castiga primul
	ecran gasit, cele care pierd se scot. `ordine`: ecranele in ordinea inregistrarii; acelasi nume cu alt id (alt afisaj)
	ramane separat."""
	castig = {}
	for x in ordine:
		if x.attrib.get("name"):
			castig[(x.attrib.get("name"), x.attrib.get("id"))] = x
	for x in list(radacina):
		if x.tag != "screen":
			continue
		ales = castig.get((x.attrib.get("name"), x.attrib.get("id")))
		if ales is not None and ales is not x:
			radacina.remove(x)


# ------------------------------------------------------------------ pozitiile

_FACTOR = [None]


def factorSkin():
	"""Scara ecranului fata de 720 de randuri (1 la 720p, 1.5 la 1080p), f din temele scrise cu ea."""
	if _FACTOR[0] is None:
		try:
			from enigma import getDesktop
			inaltime = getDesktop(0).size().height()
			_FACTOR[0] = inaltime / 720.0 if inaltime > 0 else 1.0
		except Exception:
			return 1.0
	return _FACTOR[0]


def _socoteste(nod):
	import ast
	if isinstance(nod, ast.Expression):
		return _socoteste(nod.body)
	if isinstance(nod, ast.Constant) and type(nod.value) in (int, float):
		return nod.value
	if isinstance(nod, ast.UnaryOp) and isinstance(nod.op, (ast.USub, ast.UAdd)):
		v = _socoteste(nod.operand)
		return -v if isinstance(nod.op, ast.USub) else v
	if isinstance(nod, ast.BinOp):
		a, b = _socoteste(nod.left), _socoteste(nod.right)
		if isinstance(nod.op, ast.Add):
			return a + b
		if isinstance(nod.op, ast.Sub):
			return a - b
		if isinstance(nod.op, ast.Mult):
			return a * b
		if isinstance(nod.op, ast.Div):
			return a / b
		if isinstance(nod.op, ast.FloorDiv):
			return a // b
	raise ValueError("expresie nepermisa")


def calculeaza(text):
	"""O expresie numai cu numere, + - * / si paranteze -> numarul ei (intreg, trunchiat), sau None."""
	if not text or any(c not in "0123456789.+-*/() " for c in text) or "**" in text or len(text) > 80:
		return None
	import ast
	try:
		return int(_socoteste(ast.parse(text, mode="eval")))
	except (SyntaxError, ValueError, ArithmeticError, RecursionError):
		return None


def _cuvant(text, litera):
	"""True cand `litera` e in text ca nume de sine statator (nu in alt cuvant)."""
	i = text.find(litera)
	while i != -1:
		inainte = text[i - 1] if i else " "
		dupa = text[i + 1] if i + 1 < len(text) else " "
		if not (inainte.isalnum() or inainte == "_") and not (dupa.isalnum() or dupa == "_"):
			return True
		i = text.find(litera, i + 1)
	return False


def _inlocuieste(text, litera, valoare):
	rez = []
	i = 0
	while i < len(text):
		c = text[i]
		if c == litera and not (i and (text[i - 1].isalnum() or text[i - 1] == "_")) and \
				not (i + 1 < len(text) and (text[i + 1].isalnum() or text[i + 1] == "_")):
			rez.append(valoare)
		else:
			rez.append(c)
		i += 1
	return "".join(rez)


def _componentaRelativa(s):
	s = s.strip()
	if not s or s == "center":
		return False
	return s.endswith("%") or _cuvant(s, "e") or _cuvant(s, "c") or _areFactor(s)


def _areFactor(s):
	return _cuvant(s, "f") and any(o in s for o in "*/")


def coordonata(s, parinte, pozitiva=True):
	"""O componenta ("c-624", "e-10", "50%", "20*f", "e-130*f") -> numarul ei, ca text; altceva ramane cum e."""
	t = s.strip()
	if not _componentaRelativa(t):
		return s
	t = _inlocuieste(t, "e", "(%d)" % parinte)
	t = _inlocuieste(t, "c", "(%r)" % (parinte / 2.0))
	t = t.replace("%", "*%r" % (parinte / 100.0))
	t = _inlocuieste(t, "f", "(%r)" % float(factorSkin()))
	v = calculeaza(t)
	if v is None:
		return s
	return str(max(v, 0) if pozitiva else v)


def valoareCuFactor(v):
	"""Un atribut oarecare cu f ("45*f", "Regular;20*f", "30*f,20*f", "poza.png:3*f,0") -> cu numere."""
	if ";" in v:
		nume, sep, rest = v.partition(";")
		return nume + sep + valoareCuFactor(rest)
	if ":" in v:
		inainte, sep, rest = v.rpartition(":")
		return inainte + sep + valoareCuFactor(rest)
	return ",".join(coordonata(p, 0, False) if _areFactor(p) else p for p in v.split(","))


_CUVINTE_POZITIE = ("left", "right", "top", "bottom")


def _pozitieCuCuvinte(v, latime, inaltime, marime):
	"""position="right,9", "left,1", "10,bottom": lipit de marginea parintelui, cu marimea elementului. Altfel valoarea asa cum e."""
	parti = [p.strip() for p in v.split(",")]
	if len(parti) != 2 or not any(p in _CUVINTE_POZITIE for p in parti):
		return v
	w, h = marime
	x = {"left": "0", "right": str(max(0, latime - w))}.get(parti[0], parti[0])
	y = {"top": "0", "bottom": str(max(0, inaltime - h))}.get(parti[1], parti[1])
	return "%s,%s" % (x, y)


def _lipitDeMargine(atribute, latime, inaltime):
	"""position="bottom" size="*,246": lipit de o margine a parintelui, "*" = toata latura. Altfel lista primita."""
	p = next((v.strip() for a, v in atribute if a == "position" and isinstance(v, str)), "")
	if p not in _CUVINTE_POZITIE:
		return atribute
	marime = next((v for a, v in atribute if a == "size" and isinstance(v, str)), "")
	cadru = (0, 0, latime, inaltime)
	(x, y, w, h), _ramas = _pozitieCopil(ET.Element("widget", {"position": p, "size": marime}), cadru, cadru)
	rez = [(a, "%d,%d" % (x, y) if a == "position" else "%d,%d" % (w, h) if a == "size" else v) for a, v in atribute]
	if not marime:
		rez.append(("size", "%d,%d" % (w, h)))
	return rez


def rezolvaRelative(atribute, latime, inaltime):
	"""Lista (atribut, valoare) cu expresii -> aceeasi lista cu numere (pozitiile si marimile fata de un parinte latime x
	inaltime); fara nimic de calculat, chiar lista primita."""
	atribute = _lipitDeMargine(atribute, latime, inaltime)
	if any(a == "position" and isinstance(v, str) and any(c in v for c in _CUVINTE_POZITIE) for a, v in atribute):
		marime = marimeDinAtribute(rezolvaRelative([x for x in atribute if x[0] == "size"], latime, inaltime), (0, 0))
		atribute = [(a, _pozitieCuCuvinte(v, latime, inaltime, marime) if a == "position" and isinstance(v, str) else v) for a, v in atribute]

	def relativ(a, v):
		return a in ("position", "size") and isinstance(v, str) and (v.strip() == "fill" or
			any(_componentaRelativa(p) for p in v.split(",")))

	def cuFactor(a, v):
		return a not in ("text", "title") and isinstance(v, str) and "f" in v and _areFactor(v)
	if not any(relativ(a, v) or cuFactor(a, v) for a, v in atribute):
		return atribute
	umple = any(a == "position" and isinstance(v, str) and v.strip() == "fill" for a, v in atribute)
	rez = []
	for a, v in atribute:
		if umple and a == "size":
			continue
		if a == "position" and umple:
			rez.append(("position", "0,0"))
			rez.append(("size", "%d,%d" % (latime, inaltime)))
			continue
		if relativ(a, v):
			parti = v.split(",")
			if len(parti) == 2:
				v = ",".join(coordonata(p, m) for p, m in zip(parti, (latime, inaltime)))
		elif cuFactor(a, v):
			v = valoareCuFactor(v)
		rez.append((a, v))
	return rez


def marimeDinAtribute(atribute, implicit):
	"""Marimea (latime, inaltime) din atributul size, daca e numerica; altfel `implicit`."""
	for a, v in atribute:
		if a == "size" and isinstance(v, str):
			try:
				x, y = v.split(",")
				return int(x), int(y)
			except ValueError:
				pass
	return implicit


def primaCuloare(s):
	"""Un gradient ("#00718096,#00ffffff,horizontal", numele culorilor la fel) -> prima culoare; fara virgula, None."""
	if s and "," in s:
		return s.split(",")[0].strip()
	return None


# ------------------------------------------------------------------ panourile cu asezare

CUVINTE_ASEZARE = ("left", "right", "top", "bottom", "fill")


def _masura(s, parinte):
	"""O componenta de marime: "*" sau lipsa = None (tot ce a ramas), altfel numarul ei."""
	s = (s or "").strip()
	if not s or s == "*":
		return None
	v = coordonata(s, parinte, False)
	try:
		return int(v)
	except ValueError:
		return None


def cadruEcran(element, latime, inaltime):
	"""Locul in care se aseaza copiii unui ecran: (0, 0, latimea, inaltimea) ferestrei."""
	marime = (element.attrib.get("size") or "").split(",")
	if len(marime) == 2:
		w = _masura(marime[0], latime)
		h = _masura(marime[1], inaltime)
		return 0, 0, latime if w is None else w, inaltime if h is None else h
	return 0, 0, latime, inaltime


def panouFaraNume(panou, cale, cadru, cauta):
	"""Copiii unui panou fara nume, ca lista (element, cale), cu pozitiile si marimile in coordonatele ferestrei. Elementele sunt copii,
	originalele raman neatinse. `cauta(nume)`: (<screen>, cale) sau (None, None)."""
	loc = _pozitieCopil(panou, cadru, cadru)[0]
	return _aseaza(list(panou), cale, loc, cauta, panou.attrib.get("layout") == "stack", 0)


def _centru(s, parinte, marime):
	""""center", "center+20", "center-8" -> elementul centrat in parinte plus deplasarea, cel putin 0; None altfel"""
	if not s.startswith("center"):
		return None
	rest = s[6:].replace(" ", "")
	deplasare = calculeaza(rest) if rest else 0
	if deplasare is None or (rest and rest[0] not in "+-"):
		return None
	return max((parinte - marime) // 2 + deplasare, 0)


def _pozitieCopil(el, cadru, ramas):
	"""(x, y, latime, inaltime) ale copilului si locul ramas dupa el."""
	x0, y0, w0, h0 = cadru
	x, y, w, h = ramas
	p = (el.attrib.get("position") or ("fill" if el.tag == "panel" else "")).strip()
	marime = (el.attrib.get("size") or "").split(",")
	mw = _masura(marime[0], w) if len(marime) == 2 else None
	mh = _masura(marime[1], h) if len(marime) == 2 else None
	if p in CUVINTE_ASEZARE:
		if p == "left":
			mw = w if mw is None else mw
			return (x, y, mw, h), (x + mw, y, max(0, w - mw), h)
		if p == "right":
			mw = w if mw is None else mw
			return (x + w - mw, y, mw, h), (x, y, max(0, w - mw), h)
		if p == "top":
			mh = h if mh is None else mh
			return (x, y, w, mh), (x, y + mh, w, max(0, h - mh))
		if p == "bottom":
			mh = h if mh is None else mh
			return (x, y + h - mh, w, mh), (x, y, w, max(0, h - mh))
		return (x, y, w, h), ramas
	mw = w0 if mw is None else mw
	mh = h0 if mh is None else mh
	parti = [q.strip() for q in p.split(",")]
	if len(parti) == 2:
		px = _centru(parti[0], w0, mw)
		py = _centru(parti[1], h0, mh)
		if px is None:
			px = w0 - mw if parti[0] == "right" else _masura(parti[0], w0) or 0
		if py is None:
			py = h0 - mh if parti[1] == "bottom" else _masura(parti[1], h0) or 0
	else:
		px = py = 0
	return (x0 + px, y0 + py, mw, mh), ramas


def _aseaza(copii, cale, cadru, cauta, stiva, adancime):
	rez = []
	ramas = cadru
	if adancime > MAX_ADANCIME * 2:
		return rez
	for c in copii:
		if c.tag == "panel" and c.attrib.get("name"):
			p, pcale = cauta(c.attrib.get("name"))
			if p is not None:
				rez += _aseaza(list(p), pcale, ramas, cauta, False, adancime + 1)
			continue
		loc, dupa = _pozitieCopil(c, cadru, ramas)
		if c.tag == "panel":
			rez += _aseaza(list(c), cale, loc, cauta, c.attrib.get("layout") == "stack", adancime + 1)
		else:
			n = copy.copy(c)
			n.attrib = dict(c.attrib)
			n.attrib["position"] = "%d,%d" % (loc[0], loc[1])
			if c.attrib.get("size") or (c.attrib.get("position") or "").strip() in CUVINTE_ASEZARE:
				n.attrib["size"] = "%d,%d" % (loc[2], loc[3])
			rez.append((n, cale))
		if not stiva:
			ramas = dupa
	return rez


# ------------------------------------------------------------------ numele cerute

class ImportComponente(object):
	"""La sfarsitul lui sys.meta_path, cu o tema externa aleasa: ce nu se gaseste ca fisier si dau modulele noastre."""

	@classmethod
	def find_spec(cls, name, path=None, target=None):
		from importlib.machinery import ModuleSpec
		if name in IMPORTURI_VECHI:
			return ModuleSpec(name, cls)
		parti = name.split(".")
		if len(parti) == 3 and parti[0] == "Components" and parti[1] in MODULE_NOASTRE and parti[2] in MODULE_NOASTRE[parti[1]][1]:
			return ModuleSpec(name, cls)
		return None

	@classmethod
	def create_module(cls, spec):
		return None

	@classmethod
	def exec_module(cls, modul):
		import importlib
		import sys
		if modul.__name__ in IMPORTURI_VECHI:
			sys.modules[modul.__name__] = importlib.import_module(IMPORTURI_VECHI[modul.__name__])
			return
		_c, fel, nume = modul.__name__.split(".")
		sursa = importlib.import_module("Components.%s.%s" % (fel, MODULE_NOASTRE[fel][0]))
		setattr(modul, nume, getattr(sursa, nume))


def pornesteImportul():
	"""skin.py, cand tema externa s-a incarcat."""
	import sys
	if ImportComponente not in sys.meta_path:
		sys.meta_path.append(ImportComponente)


class _ControlImagine(object):
	"""Ce intreaba fisierele aduse de teme despre imaginea de acum, din /proc/stb/vmpeg (fara decodor, valorile date)."""
	_unic = None

	@classmethod
	def getInstance(cls):
		if cls._unic is None:
			cls._unic = cls()
		return cls._unic

	def _citeste(self, nume, baza, implicit):
		try:
			with open("/proc/stb/vmpeg/0/" + nume) as f:
				return int(f.read().strip(), baza)
		except (IOError, OSError, ValueError):
			return implicit

	def getResolutionX(self, implicit=0, *_a):
		return self._citeste("xres", 16, implicit)

	def getResolutionY(self, implicit=0, *_a):
		return self._citeste("yres", 16, implicit)

	def getFrameRate(self, implicit=0, *_a):
		return self._citeste("framerate", 10, implicit)

	def getProgressive(self, *_a):
		return self._citeste("progressive", 10, 0)

	def getAspect(self, implicit=0, *_a):
		return self._citeste("aspect", 16, implicit)


# ce cheama fisierele aduse de teme pe elementele imaginii si imaginea nu deseneaza inca (colturi, chenare, contur): primit, fara efect
_DECOR = {
	"eWidget": ("setCornerRadius", "setWidgetBorderColor", "setWidgetBorderWidth", "setPadding", "setBorderColor", "setBorderWidth"),
	"eLabel": ("setUnderline", "setTabWidth", "setAlphatest"),
	"ePixmap": ("setScale", "setScaleFlags"),
	"eListbox": ("setCornerRadius", "setItemCornerRadius", "setItemSpacing", "setMargin", "setScrollbarWidth", "setScrollbarRadius", "setScrollbarOffset",
		"setScrollbarBorderWidth", "setScrollbarForegroundColor", "setScrollbarBackgroundColor", "setScrollbarBorderColor", "setOrientation", "setItemWidth",
		"setTopIndex", "setPadding", "setSelectionZoom"),
}


# constantele pe care le folosesc sabloanele si fisierele aduse de teme; imaginea le primeste si nu le deseneaza (MultiContent)
_CONSTANTE = {"BT_ALPHATEST": 1, "BT_ALPHABLEND": 2, "BT_SCALE": 4, "BT_KEEP_ASPECT_RATIO": 8, "BT_FIXRATIO": 8, "BT_HALIGN_LEFT": 0, "BT_HALIGN_CENTER": 16,
	"BT_HALIGN_RIGHT": 32, "BT_VALIGN_TOP": 0, "BT_VALIGN_CENTER": 64, "BT_VALIGN_BOTTOM": 128, "BT_ALIGN_CENTER": 80, "RT_ELLIPSIS": 0, "RT_BLEND": 0}


def _puneDecor(enigma):
	def nimic(self, *a, **k):
		return None
	for n, v in _CONSTANTE.items():
		if not hasattr(enigma, n):
			setattr(enigma, n, v)
	# un dreptunghi plin e o eticheta fara text
	if not hasattr(enigma, "eRectangle") and hasattr(enigma, "eLabel"):
		enigma.eRectangle = enigma.eLabel
	for clasa, nume in _DECOR.items():
		c = getattr(enigma, clasa, None)
		if c is None:
			continue
		for n in nume:
			if not hasattr(c, n):
				setattr(c, n, nimic)
	# API1 (0.8.0): eLabel.setWrap(n) din alte imagini (randatoarele Obsidian): 0 = un singur rand, altfel textul se rupe pe
	# randuri; la noi aceeasi alegere e setNoWrap
	e = getattr(enigma, "eLabel", None)
	if e is not None and not hasattr(e, "setWrap") and hasattr(e, "setNoWrap"):
		e.setWrap = lambda self, n: self.setNoWrap(0 if n else 1)
	l = getattr(enigma, "eListbox", None)
	if l is not None and not hasattr(l, "orVertical"):
		l.orVertical = 0
	if l is not None and not hasattr(l, "orHorizontal"):
		l.orHorizontal = 1
	if l is not None and not hasattr(l, "getOrientation"):
		l.getOrientation = lambda self: 0
	if l is not None and not hasattr(l, "getItemHeight"):
		l.getItemHeight = lambda self: 0


def _lipseste(sectiune, nume):
	"""config.<sectiune> da KeyError la un nume necunoscut, deci hasattr nu ajunge."""
	try:
		getattr(sectiune, nume)
		return False
	except (KeyError, AttributeError):
		return True


def puneNumeLipsa(skin_globale=None):
	"""skin.loadSkinData, inainte sa se incarce extensiile: numele pe care le importa fisierele aduse de teme si de extensiile lor, numai daca
	imaginea nu le are. Numai cu tema externa aleasa; nu schimba nimic din ce exista."""
	import sys
	import types
	if skin_globale is not None:
		skin_globale.setdefault("getSkinFactor", factorSkin)
		skin_globale.setdefault("applySkinFactor", aplicaFactor)
	try:
		import enigma
		if not hasattr(enigma, "eAVControl"):
			enigma.eAVControl = _ControlImagine
		_puneDecor(enigma)
	except Exception as e:
		_jurnal("eAVControl: %r" % (e,))
	try:
		from Tools import Directories as D
		for nou, vechi in (("SCOPE_GUISKIN", "SCOPE_CURRENT_SKIN"), ("SCOPE_ACTIVE_SKIN", "SCOPE_CURRENT_SKIN"), ("SCOPE_SKINS", "SCOPE_SKIN")):
			if not hasattr(D, nou):
				setattr(D, nou, getattr(D, vechi))
	except Exception as e:
		_jurnal("Directories: %r" % (e,))
	try:
		import ServiceReference as R
		if not hasattr(R, "resolveAlternate"):
			R.resolveAlternate = resolveAlternate
	except Exception as e:
		_jurnal("ServiceReference: %r" % (e,))
	try:
		from Tools import Transponder as P
		if not hasattr(P, "getChannelNumber"):
			P.getChannelNumber = lambda frecventa, nim: "0"
	except Exception as e:
		_jurnal("Transponder: %r" % (e,))
	try:
		from Components.Renderer import Picon as S
		if not hasattr(S, "getPiconName"):
			S.getPiconName = S.cauta_sigla
		if not hasattr(S, "searchPaths"):
			S.searchPaths = [c % "picon" for c in S.CAI_SIGLE]
		if not hasattr(S, "lastPiconPath"):
			S.lastPiconPath = None
	except Exception as e:
		_jurnal("Picon: %r" % (e,))
	try:
		from Components.config import config, ConfigYesNo, ConfigSelection
		u = config.usage
		for n, f in (("swap_snr_on_osd", lambda: ConfigYesNo(default=False)), ("swap_time_display_on_osd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("swap_media_time_display_on_osd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("swap_time_remaining_on_osd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("swap_time_display_on_vfd", lambda: ConfigSelection(default="0", choices=[("0", "0")]))):
			if _lipseste(u, n):
				setattr(u, n, f())
		# API1 (0.8.0): setarile listei de canale si ale barei pe care le citesc fisierele temelor (convertoarele, randatoarele si
		# pluginurile lor de setari), cu valorile din fabrica de acolo. Imaginea nu le foloseste (lista noastra are
		# setarile ei, HdsAspectLista); fara ele convertorul sau randatorul temei cadea la citire.
		from Components.config import ConfigSelectionNumber
		for n, f in (("show_infobar_channel_number", lambda: ConfigYesNo(default=False)),
				("swap_time_remaining_on_vfd", lambda: ConfigSelection(default="0", choices=[("0", "0")])),
				("service_icon_enable", lambda: ConfigYesNo(default=False)),
				("servicename_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("serviceinfo_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("servicenum_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("progressinfo_fontsize", lambda: ConfigSelectionNumber(-10, 10, 1, default=0)),
				("servicelist_column", lambda: ConfigSelection(default="-1", choices=[("-1", "-1")])),
				("servicelist_picon_downsize", lambda: ConfigSelectionNumber(-10, 0, 1, default=-2)),
				("servicelist_picon_ratio", lambda: ConfigSelection(default="167", choices=[("167", "167")])),
				("serviceitems_per_page_twolines", lambda: ConfigSelectionNumber(4, 20, 1, default=12)),
				("servicelist_mode", lambda: ConfigSelection(default="standard", choices=[("standard", "standard")])),
				("servicelistpreview_mode", lambda: ConfigYesNo(default=False)),
				("show_channel_numbers_in_servicelist", lambda: ConfigYesNo(default=True)),
				("use_pig", lambda: ConfigYesNo(default=False)),
				("use_extended_pig", lambda: ConfigYesNo(default=False)),
				("use_extended_pig_channelselection", lambda: ConfigYesNo(default=False)),
				("numberzap_show_picon", lambda: ConfigYesNo(default=False)),
				("numberzap_show_servicename", lambda: ConfigYesNo(default=False)),
				("movieplayer_pvrstate", lambda: ConfigYesNo(default=False))):
			if _lipseste(u, n):
				setattr(u, n, f())
		if not _lipseste(config, "autolanguage"):
			for n in ("audio_epglanguage", "audio_epglanguage_alternative"):
				if _lipseste(config.autolanguage, n):
					setattr(config.autolanguage, n, ConfigSelection(default="", choices=[("", "")]))
	except Exception as e:
		_jurnal("config: %r" % (e,))
	for nume, continut in (("Tools.GetEcmInfo", {"GetEcmInfo": GetEcmInfo}), ("Tools.TextBoundary", {"getTextBoundarySize": getTextBoundarySize}),
			("Tools.Alternatives", {"GetWithAlternative": GetWithAlternative, "ResolveCiAlternative": lambda ref, *a, **k: ref, "CompareWithAlternatives": lambda x, y: x == y})):
		try:
			__import__(nume)
		except ImportError:
			m = types.ModuleType(nume)
			m.__dict__.update(continut)
			sys.modules[nume] = m
			import Tools
			setattr(Tools, nume.split(".")[1], m)
	# API1 (0.8.0): releul sub numele vechi, cerut de teme (puneReleuNumeVechi, la coada fisierului)
	try:
		from Components.config import config
		puneReleuNumeVechi(config)
	except Exception as e:
		_jurnal("releul: %r" % (e,))


class GetEcmInfo(object):
	"""Compatibilitate amanata, fara importarea motorului la incarcarea modulului."""
	def __new__(cls, *args, **kwargs):
		from Components.HdsEcmTema import GetEcmInfo as Implementare
		return Implementare(*args, **kwargs)


def getTextBoundarySize(instance, font, targetSize, text, nowrap=False):
	"""Marimea pe care o ia un text cu fontul dat, intr-o caseta de targetSize, masurata de eLabel."""
	from enigma import eLabel
	eticheta = eLabel(instance)
	eticheta.setFont(font)
	if nowrap:
		eticheta.setNoWrap(1)
	eticheta.resize(targetSize)
	eticheta.setText(text)
	return eticheta.calculateSize()


def aplicaFactor(*valori):
	"""Valorile inmultite cu factorSkin: una -> un numar intreg, mai multe -> un tuplu; ce nu e numar ramane."""
	f = factorSkin()
	if len(valori) == 1:
		return int(valori[0] * f + 0.5) if isinstance(valori[0], (int, float)) else valori[0]
	return tuple(int(v * f + 0.5) if isinstance(v, (int, float)) else v for v in valori)


def GetWithAlternative(service):
	"""Pentru un grup de alternative (referinta "1:134:...") primul serviciu din grup, altfel referinta asa cum e."""
	if service.startswith("1:134:"):
		from enigma import eServiceCenter, eServiceReference
		lista = eServiceCenter.getInstance().list(eServiceReference(service))
		if lista:
			continut = lista.getContent("S")
			if continut:
				return continut[0]
	return service


def resolveAlternate(ref):
	from enigma import eServiceReference
	return eServiceReference(GetWithAlternative(ref.toString()))


# ------------------------------------------------------------------ fonturile

def fontBun(cale):
	"""True cand fisierul are antetul si tabela unui font TrueType/OpenType care incap in el."""
	try:
		marime = os.path.getsize(cale)
		with open(cale, "rb") as f:
			cap = f.read(12)
			if len(cap) < 12:
				return False
			if cap[:4] == b"ttcf":
				return marime > 16
			if cap[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
				return False
			tabele = int.from_bytes(cap[4:6], "big")
			if tabele < 1 or tabele > 256 or marime < 12 + 16 * tabele:
				return False
			for _i in range(tabele):
				t = f.read(16)
				if len(t) < 16:
					return False
				if int.from_bytes(t[8:12], "big") + int.from_bytes(t[12:16], "big") > marime:
					return False
		return True
	except (IOError, OSError):
		return False


def fontRezerva(nume, dosar=None):
	"""Calea fontului imaginii cu acelasi rol pentru un font al temei care lipseste sau e stricat, sau None."""
	dosar = dosar or DOSAR_FONTURI
	n = (nume or "").lower()
	fel = FONTURI_REZERVA[0]
	if "bold" in n or "semi" in n or "medium" in n or "heavy" in n:
		fel = FONTURI_REZERVA[1]
	elif "cond" in n or "narrow" in n or "fixed" in n or "lcd" in n or "console" in n or "mono" in n:
		fel = FONTURI_REZERVA[2]
	cale = os.path.join(dosar, fel)
	return cale if os.path.isfile(cale) else None


def fontDinImagine(nume, skinuri):
	"""True cand un alt fisier (HDSatelit, skin_default) a dat deja fontul cu numele acesta: ramane acela."""
	for (_p, radacina) in skinuri:
		for c in radacina.findall("fonts"):
			for font in c.findall("font"):
				if font.attrib.get("name", "Regular") == nume:
					return True
	return False


# ------------------------------------------------------------------ rezerva unui ecran

def panouStandard(nume, latime):
	"""Panoul de data cerut de Fury; desen propriu, sursa de timp a imaginii."""
	if nume != "p700_DateMid":
		return None
	from xml.etree.ElementTree import Element, SubElement
	panou = Element("screen", {"name": nume, "hdsPanouStandard": "data"})
	widget = SubElement(panou, "widget", {
		"source": "global.CurrentTime", "render": "Label",
		"position": "40%,2%", "size": "26%,9%",
		"font": "Regular;%d" % max(16, min(36, int(latime) // 50)),
		"halign": "center", "valign": "center", "noWrap": "1",
		"transparent": "1", "foregroundColor": "#f0f0f0",
		"shadowColor": "#000000", "shadowOffset": "1,1"})
	SubElement(widget, "convert", {"type": "ClockToText"}).text = "DateNoDay"
	return panou


def strangeCopii(element, cautaPanou, copii, _vazute=None):
	"""Elementele unui ecran, cu panourile puse la loc, in `copii`. Un panou care lipseste se sare, ca la expandPanels si in
	OE-Alliance, iar strangerea merge mai departe. Intoarce numele primului panou care lipseste, sau None."""
	vazute = _vazute or frozenset()
	primul = None
	for copil in element:
		if copil.tag != "panel":
			copii.append(copil)
			continue
		nume = copil.attrib.get("name")
		if not nume:
			# cadru: se uita la copiii lui
			lipsa = strangeCopii(copil, cautaPanou, copii, vazute)
			primul = primul or lipsa
			continue
		if nume in vazute:
			continue
		panou = cautaPanou(nume)
		if panou is None:
			primul = primul or nume
			continue
		lipsa = strangeCopii(panou, cautaPanou, copii, vazute | {nume})
		primul = primul or lipsa
	return primul


_moduleVazute = {}


def modulExista(fel, nume, dosar=None):
	"""True cand Components/<fel>/<nume>.py (sau .pyc) exista sau il dau modulele noastre; nu importa nimic."""
	if not nume or "/" in nume or "." in nume:
		return False
	if fel in MODULE_NOASTRE and nume in MODULE_NOASTRE[fel][1]:
		return True
	if dosar is None and sys.modules.get("Components.%s.%s" % (fel, nume)) is not None:
		return True
	# ecranele se verifica la fiecare deschidere: fisierele se cauta o singura data
	cheie = (fel, nume, dosar)
	if cheie not in _moduleVazute:
		baza = os.path.join(dosar or DOSAR_PYTHON, "Components", fel, nume)
		_moduleVazute[cheie] = os.path.isfile(baza + ".py") or os.path.isfile(baza + ".pyc")
	return _moduleVazute[cheie]


def componenteLipsa(widget, dosar=None):
	"""Numele convertoarelor si al randatoarelor cerute de un element care nu sunt pe receptor."""
	lipsa = []
	r = widget.attrib.get("render")
	if r and not modulExista("Renderer", r, dosar):
		lipsa.append(r)
	for c in widget.findall("convert"):
		t = c.get("type")
		if t and not modulExista("Converter", t, dosar):
			lipsa.append(t)
	return lipsa


def esteLista(cheie, componenta):
	"""True pentru o lista a ecranului, fara de care ecranul nu se poate folosi; elementele noastre (hds...) nu cer temei
	nimic."""
	if cheie.lower().startswith("hds"):
		return False
	try:
		from enigma import eListbox
		if getattr(componenta, "GUI_WIDGET", None) is eListbox:
			return True
	except ImportError:
		pass
	return componenta.__class__.__name__ == "List" and hasattr(componenta, "list")


def numeListaEchivalent(ecran, nume, prezente=()):
	"""Leaga numele vechi al unei liste de aceeasi lista a ecranului, fara a dubla componenta GUI.

	Perechile sunt contracte de ecran cunoscute, nu o alegere dupa prima lista gasita. Daca tema
	arata deja ambele nume sau ecranul le are separat, nu se amesteca doua liste independente.
	"""
	if nume in ecran:
		return nume
	clasa = ecran.__class__.__name__
	perechi = {
		"DreamExplorerII": (("filelist", "TEMPfl"),),
		"TagEditor": (("taglist", "tags"),),
		"LocationBox": (("bookmarklist", "booklist"),),
		"CleanupWizard": (("config", "lista"),),
		"CiSelection": (("config", "entries"),),
	}
	for grup in perechi.get(clasa, ()):
		if nume not in grup:
			continue
		for alt in grup:
			if alt != nume and alt in ecran and alt not in prezente and esteLista(alt, ecran[alt]):
				return alt
	return nume


def _completeazaListaLipsa(ecran, copii, element):
	"""Aseaza lista GUI reala omisa de sabloane cunoscute, intr-un dreptunghi liber."""
	chei = {"MSNweatherNP": "currentData_allInfoList", "AutoBouquetsMaker_Menu": "config",
		"AtileHD_Config": "config", "AltCamManager": "list"}
	cheie = chei.get(ecran.__class__.__name__)
	if element is None or not cheie or cheie not in ecran:
		return copii
	componenta = ecran[cheie]
	sursa_meteo = ecran.__class__.__name__ == "MSNweatherNP" and esteLista(cheie, componenta) \
		and not hasattr(componenta, "GUIcreate") and hasattr(componenta, "list")
	if not esteLista(cheie, componenta) or not (hasattr(componenta, "GUIcreate") or sursa_meteo):
		return copii
	if any(w.tag == "widget" and cheie in (w.get("name"), w.get("source")) for w, _cale in copii):
		return copii
	if sursa_meteo:
		prezente = {w.get("source") for w, _cale in copii if w.tag == "widget" and w.get("render") == "Listbox"}
		if {"currentData_infoList", "currentData_WeatherinfoList"}.issubset(prezente):
			return copii
	if ecran.__class__.__name__ == "AltCamManager":
		anonime = [w for w, _cale in copii if w.tag == "widget" and not any(w.get(k) for k in ("name", "source", "render", "addon"))
			and "itemHeight" in w.attrib and "scrollbarMode" in w.attrib]
		if len(anonime) == 1:
			rez = []
			for w, cale in copii:
				if w is anonime[0]:
					w = copy.copy(w)
					w.attrib = dict(w.attrib)
					w.set("name", cheie)
				rez.append((w, cale))
			return rez
	try:
		if not element.get("size") and element.get("position") == "fill":
			from enigma import getDesktop
			marime = getDesktop(0).size()
			latime, inaltime = marime.width(), marime.height()
		else:
			latime, inaltime = (int(v.strip()) for v in element.get("size", "").split(","))
	except (ValueError, TypeError, AttributeError, ImportError, RuntimeError):
		return copii
	if not (480 <= latime <= 7680 and 240 <= inaltime <= 4320):
		return copii
	# Marginile lasa loc titlului si decorului. Numai widgeturile ocupa loc pentru continut;
	# imaginile/eLabel de fundal nu elimina intreaga suprafata a ferestrei.
	margine = max(12, latime // 40)
	zone = [(margine, max(40, inaltime // 12), latime - margine, inaltime - max(40, inaltime // 12))]
	for widget, _cale in copii:
		if widget.tag != "widget":
			continue
		try:
			atribute = dict(rezolvaRelative(list(widget.attrib.items()), latime, inaltime))
			x, y = (int(v.strip()) for v in atribute["position"].split(","))
			w, h = (int(v.strip()) for v in atribute["size"].split(","))
		except (ValueError, TypeError, KeyError):
			return copii
		if w <= 0 or h <= 0:
			continue
		x1, y1, x2, y2 = x - 8, y - 8, x + w + 8, y + h + 8
		noi = []
		for a, b, c, d in zone:
			if x2 <= a or x1 >= c or y2 <= b or y1 >= d:
				noi.append((a, b, c, d))
				continue
			for zona in ((a, b, c, min(d, y1)), (a, max(b, y2), c, d),
				(a, b, min(c, x1), d), (max(a, x2), b, c, d)):
				if zona[2] > zona[0] and zona[3] > zona[1]:
					noi.append(zona)
		zone = sorted(set(noi), key=lambda z: (z[2] - z[0]) * (z[3] - z[1]), reverse=True)[:16]
	if not zone:
		return copii
	a, b, c, d = max(zone, key=lambda z: (z[2] - z[0]) * (z[3] - z[1]))
	if c - a < latime // 3 or d - b < max(100, inaltime // 5):
		return copii
	widget = ET.Element("widget", {"name": cheie, "position": "%d,%d" % (a, b),
		"size": "%d,%d" % (c - a, d - b), "scrollbarMode": "showOnDemand", "zPosition": "2"})
	if sursa_meteo:
		del widget.attrib["name"]
		widget.set("source", cheie)
		widget.set("render", "Listbox")
		latime_rand = c - a
		inaltime_rand = max(30, min(52, inaltime // 20))
		coloana = latime_rand * 45 // 100
		ET.SubElement(widget, "convert", {"type": "TemplatedMultiContent"}).text = \
			'{"template":[MultiContentEntryText(pos=(4,0),size=(%d,%d),font=0,flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER,text=0),' \
			'MultiContentEntryText(pos=(%d,0),size=(%d,%d),font=0,flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER,text=1)],' \
			'"fonts":[gFont("Regular",%d)],"itemHeight":%d}' % \
			(coloana - 8, inaltime_rand, coloana + 4, latime_rand - coloana - 8, inaltime_rand,
			inaltime_rand - 8, inaltime_rand)
	return copii + [(widget, None)]


def _completeazaAnteteFisiere(ecran, copii, element):
	"""Antetele cu surse distincte primesc cate un rand din propriul panou de fisiere."""
	if ecran.__class__.__name__ != "FileCommanderScreen" or element is None:
		return copii
	try:
		latime, inaltime = (int(v.strip()) for v in element.get("size", "").split(","))
	except (ValueError, TypeError):
		return copii
	if not (480 <= latime <= 7680 and 240 <= inaltime <= 4320):
		return copii

	def dreptunghi(widget):
		atribute = dict(rezolvaRelative(list(widget.attrib.items()), latime, inaltime))
		x, y = (int(v.strip()) for v in atribute["position"].split(","))
		w, h = (int(v.strip()) for v in atribute["size"].split(","))
		if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > latime or y + h > inaltime:
			raise ValueError("geometrie in afara ecranului")
		return x, y, w, h

	rez = list(copii)
	for parte in ("left", "right"):
		baza = "list_" + parte
		sursa = baza + "_head2"
		if sursa not in ecran or baza not in ecran or not esteLista(sursa, ecran[sursa]) \
				or not hasattr(ecran[baza], "GUIcreate"):
			continue
		if any(w.tag == "widget" and sursa in (w.get("name"), w.get("source")) for w, _ in rez):
			continue
		ancore = [(i, w, cale) for i, (w, cale) in enumerate(rez) if w.tag == "widget" and w.get("name") == baza]
		if len(ancore) != 1:
			continue
		i, corp, cale = ancore[0]
		try:
			x, y, w, h = dreptunghi(corp)
			rand = max(24, min(44, inaltime // 24))
			if w < 280 or h < rand * 5:
				continue
			ocupat = False
			for alt, _ in rez:
				if alt.tag != "widget" or alt is corp:
					continue
				a, b, c, d = dreptunghi(alt)
				if min(x + w, a + c) > max(x, a) and min(y + rand, b + d) > max(y, b):
					ocupat = True
					break
			if ocupat:
				continue
		except (ValueError, TypeError, KeyError):
			continue
		antet = ET.Element("widget", {"source": sursa, "render": "Listbox", "position": "%d,%d" % (x, y),
			"size": "%d,%d" % (w, rand), "selectionDisabled": "1", "scrollbarMode": "showNever"})
		for cheie in ("foregroundColor", "backgroundColor", "transparent", "zPosition"):
			if cheie in corp.attrib:
				antet.set(cheie, corp.get(cheie))
		coloane = (0, w * 28 // 100, w * 53 // 100, w)
		intrari = []
		for index, camp in enumerate((1, 11, 15)):
			intrari.append("MultiContentEntryText(pos=(%d,0),size=(%d,%d),font=0,flags=RT_HALIGN_LEFT|RT_VALIGN_CENTER,text=%d)" %
				(coloane[index] + 3, coloane[index + 1] - coloane[index] - 6, rand, camp))
		ET.SubElement(antet, "convert", {"type": "TemplatedMultiContent"}).text = \
			'{"template":[%s],"fonts":[gFont("Regular",%d)],"itemHeight":%d,"selectionEnabled":False}' % \
			(",".join(intrari), rand - 6, rand)
		nou = copy.copy(corp)
		nou.attrib = dict(corp.attrib)
		nou.set("position", "%d,%d" % (x, y + rand))
		nou.set("size", "%d,%d" % (w, h - rand))
		rez[i] = (nou, cale)
		rez.append((antet, None))
	return rez


def potrivesteListe(ecran, copii, element=None):
	"""Copii (widget, cale) cu listele cunoscute legate la numele real; XML-ul temei ramane neatins."""
	prezente = {w.get("name") or w.get("source") for w, _cale in copii if w.tag == "widget"}
	rez = []
	for widget, cale in copii:
		w = widget
		if widget.tag == "widget":
			# Sablonul asistentului rezerva acelasi loc pentru lista simpla si configurare.
			# Curatenia noastra are un singur pas, cu lista categoriilor in locul config.
			if ecran.__class__.__name__ == "CleanupWizard" and widget.get("source") == "list" \
					and "config" in prezente and "lista" in ecran:
				continue
			atribut = "name" if widget.get("name") else "source"
			nume = widget.get(atribut)
			nou = numeListaEchivalent(ecran, nume, prezente)
			if ecran.__class__.__name__ == "NumberZap" and atribut == "name" \
					and nume == "cnServiceName2" and nume not in ecran \
					and "servicename" in ecran and "servicename" not in prezente:
				# Acelasi nume de canal actualizat la fiecare cifra, fara o a doua componenta.
				nou = "servicename"
			if ecran.__class__.__name__ == "CleanupWizard" and nume == "text" \
					and "ghid" in ecran and "ghid" not in prezente:
				nou = "ghid"
			if atribut == "name" and nou != nume and not hasattr(ecran[nou], "GUIcreate"):
				nou = nume
			if nou != nume:
				w = copy.copy(widget)
				w.attrib = dict(widget.attrib)
				w.set(atribut, nou)
		rez.append((w, cale))
	return _completeazaListaLipsa(ecran, _completeazaAnteteFisiere(ecran, rez, element), element)


def pregatesteDateTema(ecran, copii):
	if ecran.__class__.__name__ == "InfoBarMetrixWeather1" or hasattr(ecran, "_hdsCampuriMeteo"):
		from Components.HdsCampuriMeteoTema import pregateste
		pregateste(ecran, [w.get("name") for w, _cale in copii if w.tag == "widget"])


def motivEcran(ecran, element, cautaPanou, dosar=None, detaliu=None):
	"""De ce ecranul temei nu se poate folosi: ("panou", nume), ("lista", cheie), ("componente", [nume]) sau None. Fara sa se
	construiasca nimic, deci fara nimic de desfacut. `detaliu` (o lista, optional) primeste textul pentru raport: ce nu are
	tema (panoul lipsa, elementele pe care le are ecranul ei), ca raportul sa nu ramana numai cu motivul (MI8, MERCUS-FHD,
	raportul 896135: "ecranul HdsAbout: lista 'coloana1':" fara nimic dupa).

	Un panou lipsa se sare, ca in OE-Alliance (Nacht: sigla 'ncht' si vremea de pe bara stau in partile la alegere ale temei,
	cerute de aproape toate ecranele). Ecranul trece pe rezerva din cauza lui numai cand o lista a ecranului ramane fara
	element care s-o arate (nume sau sursa pe un randator de lista): panoul lipsa era chiar lista (menu_mainmenu fara menulist,
	intr-o varianta a temei Maxy-FHD)."""
	copii = []
	panou = strangeCopii(element, cautaPanou, copii)
	copii = [w for w, _cale in potrivesteListe(ecran, [(w, None) for w in copii], element)]
	nume, surse, surseLista = set(), set(), set()
	lipsa = []
	cuSursa = 0
	for w in copii:
		if w.tag != "widget":
			continue
		n, s = w.attrib.get("name"), w.attrib.get("source")
		if n:
			nume.add(n)
		elif s:
			cuSursa += 1
			surse.add(s)
			if "list" in (w.attrib.get("render") or "").lower():
				surseLista.add(s)
			l = componenteLipsa(w, dosar)
			if l:
				lipsa += l
				if w.attrib.get("render") == "Listbox":
					return "componente", sorted(set(l))
	# API1 (0.8.0): un ecran care da aceeasi lista sub doua nume (hdsListeEchivalente, de pilda SkinSelector: SkinList si skins)
	# e bun cand tema are oricare dintre ele
	alternative = {}
	for grup in getattr(ecran, "hdsListeEchivalente", ()):
		for c in grup:
			alternative[c] = grup
	meteo_acoperite = set()
	if ecran.__class__.__name__ == "MSNweatherNP" and ("currentData_allInfoList" in surseLista or
			{"currentData_infoList", "currentData_WeatherinfoList"}.issubset(surseLista)):
		# Cele doua forme publice ale vremii curente; prognozele au propriile ferestre in plugin.
		meteo_acoperite = {"currentData_infoList", "currentData_WeatherinfoList", "currentData_allInfoList",
			"dailyData_infoList", "hourlyData_infoList"}
	for cheie in ecran:
		if cheie in nume or not esteLista(cheie, ecran[cheie]):
			continue
		if cheie in getattr(ecran, "hdsListeOptionale", ()):
			continue
		if cheie in meteo_acoperite and not hasattr(ecran[cheie], "GUIcreate"):
			continue
		if cheie in alternative and any(c != cheie and (c in nume or c in surse) for c in alternative[cheie]):
			continue
		if cheie not in surse:
			_puneDetaliu(detaliu, textDetaliuLista(cheie, panou, nume))
			return "lista", cheie
		if panou is not None and cheie not in surseLista:
			_puneDetaliu(detaliu, "lipseste panoul %s (cu lista %s)" % (panou, cheie))
			return "panou", panou
	if lipsa and cuSursa and len(lipsa) * FRACTIE_LIPSA >= cuSursa:
		_puneDetaliu(detaliu, "componente lipsa: %s" % ", ".join(sorted(set(lipsa))[:ELEMENTE_IN_MESAJ]))
		return "componente", sorted(set(lipsa))
	return None


ELEMENTE_DETALIU = 8


def _puneDetaliu(detaliu, text):
	if detaliu is not None and text:
		detaliu.append(text)


def textDetaliuLista(cheie, panou, nume):
	"""Pentru raport: lista ecranului pe care tema nu o are, panoul lipsa (de obicei lista statea in el) si primele elemente
	cu nume pe care le are ecranul temei (se vede daca tema e facuta pentru alt aspect al ecranului)."""
	bucati = ["tema nu are elementul %s (lista ecranului)" % cheie]
	if panou is not None:
		bucati.append("lipseste panoul %s" % panou)
	are = sorted(nume)
	if are:
		rest = len(are) - ELEMENTE_DETALIU
		bucati.append("ecranul temei are: %s%s" % (", ".join(are[:ELEMENTE_DETALIU]), (" si inca %d" % rest) if rest > 0 else ""))
	else:
		bucati.append("ecranul temei nu are elemente cu nume")
	return "; ".join(bucati)


def textMotivEcran(motiv, traducere=None):
	"""Motivul de mai sus, pentru om."""
	fel, ce = motiv
	if fel == "cadere":
		return _t("ecranul temei nu s-a putut construi", traducere)
	if fel == "panou":
		return _t("lipsește o parte a temei", traducere)
	if fel == "lista":
		return _t("lista ecranului lipsește din temă", traducere)
	return _t("lipsesc componentele %s", traducere) % ", ".join(ce[:4])


# ------------------------------------------------------------------ verificarea dinainte de activare

def _unFont(filename, dosar_tema, dosar_fonturi):
	for d in (dosar_tema, dosar_fonturi):
		cale = os.path.join(d, filename)
		if os.path.isfile(cale):
			return cale
	return None


def verifica(cale, root=None, dosar_fonturi=None, dosar_python=None, cutie=None):
	"""{"bun", "motiv", "detaliu", "latime", "inaltime", "fonturi": [lipsa sau stricate], "componente": [lipsa pe ecranele
	esentiale], "ecrane": n}. Nu ruleaza nimic din tema. Numai ce face tema de nefolosit o refuza."""
	rez = {"bun": False, "motiv": "", "detaliu": "", "latime": 0, "inaltime": 0, "fonturi": [], "componente": [], "ecrane": 0,
		"placa": ""}
	dosar = os.path.dirname(cale)
	try:
		radacina = _citesteXml(cale)
	except Exception as e:
		rez["motiv"], rez["detaliu"] = MOTIV_XML, str(e)[:200]
		return rez
	if radacina.tag != "skin":
		rez["motiv"] = MOTIV_NU_E_SKIN
		return rez
	try:
		puneIncluderile(radacina, dosar, cale, root, cutie)
	except EroareTema as e:
		rez["motiv"], rez["detaliu"] = e.motiv, e.detaliu
		return rez
	try:
		verificaRezolutia(radacina)
	except EroareTema as e:
		rez["motiv"], rez["detaliu"] = e.motiv, e.detaliu
		return rez
	for c in radacina.findall("output"):
		if str(c.attrib.get("id") or "0") == "0":
			for r in c.findall("resolution"):
				rez["latime"], rez["inaltime"] = int(r.attrib.get("xres") or 720), int(r.attrib.get("yres") or 576)
	# R2K: mai mare decat a tinut placa la un refuz de dinainte (numai avertisment; la pornire decide placa)
	rez["placa"] = depasestePlaca(rez["latime"], rez["inaltime"])
	fonturi = dosar_fonturi or DOSAR_FONTURI
	for c in radacina.findall("fonts"):
		for font in c.findall("font"):
			f = font.attrib.get("filename", "")
			gasit = _unFont(f, dosar, fonturi) if f else None
			if gasit is None or not fontBun(gasit):
				rez["fonturi"].append(f)
	ecrane = dict((s.attrib.get("name", ""), s) for s in reversed(radacina.findall("screen")))
	rez["ecrane"] = len(ecrane)
	lipsa = set()
	for n in ESENTIALE:
		s = ecrane.get(n)
		if s is None:
			continue
		copii = []
		strangeCopii(s, lambda p: ecrane.get(p), copii)
		for w in copii:
			if w.tag == "widget":
				lipsa.update(componenteLipsa(w, dosar_python))
	rez["componente"] = sorted(lipsa)
	rez["bun"] = True
	return rez


def textAvertisment(v, traducere=None):
	"""Ce nu opreste tema, dar omul trebuie sa stie, sau ""."""
	texte = []
	if v.get("placa"):
		texte.append(textPlaca(v["placa"], traducere))
	if v.get("componente"):
		texte.append(_t("Tema nu e completă: lipsesc componentele %s. Ecranele care au nevoie de ele vin de la HD Satelit.",
			traducere) % ", ".join(v["componente"][:6]))
	return " ".join(texte)


def textPlaca(detaliu, traducere=None):
	"""Avertismentul din selector si din pagina web pentru o tema mai mare decat primeste placa ("1920x1080|2560x1440")."""
	p = (detaliu.split("|") + ["", ""])[:2]
	return _t("Receptorul acesta arată interfața până la %s, iar tema cere %s: la repornire rămâne tema HD Satelit. "
		"Alege FHD (1920x1080) în setările temei.", traducere) % (p[0], p[1])


# ------------------------------------------------------------------ jurnalul activarii

def citesteActivare(cale=None):
	try:
		with open(cale or ACTIVARE, encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else None
	except (IOError, OSError, ValueError):
		return None


def noteazaPornire(aleasa, incarcata, refuz=None, mod_sigur=False, cale=None):
	"""Ultimele doua porniri observate, cu alegerea si motivul efectiv al rezervei."""
	cale = (cale or ACTIVARE) + '.porniri'
	if not _areUndeScrie(cale):
		return False
	vechi = citesteActivare(cale) or {}
	porniri = vechi.get('porniri', [])
	if not isinstance(porniri, list):
		porniri = []
	refuz = refuz or {}
	motiv = 'mod_sigur' if mod_sigur else refuz.get('motiv', '')
	# O alegere proprie sau o rezerva fara cauza observata nu devine o cadere atribuita temei.
	porniri = porniri[-1:] + [{'aleasa': aleasa, 'incarcata': incarcata, 'motiv': motiv,
		'detaliu': str(refuz.get('detaliu', ''))[:400], 'ora': int(time.time()), 'pid': os.getpid()}]
	return scrieActivare({'porniri': porniri}, cale)


def actualizeazaPornire(aleasa, incarcata, motiv, detaliu='', cale=None):
	cale = (cale or ACTIVARE) + '.porniri'
	date = citesteActivare(cale) or {}
	porniri = date.get('porniri', [])
	if isinstance(porniri, list) and porniri and porniri[-1].get('aleasa') == aleasa:
		porniri[-1].update({'incarcata': incarcata, 'motiv': motiv, 'detaliu': str(detaliu)[:400]})
		return scrieActivare({'porniri': porniri}, cale)
	return False


def scrieActivare(date, cale=None):
	"""Scriere atomica, cu datele ajunse pe disc inainte de inlocuire. False cand nu se poate."""
	cale = cale or ACTIVARE
	temp = cale + ".nou"
	try:
		with open(temp, "w", encoding="utf-8") as f:
			json.dump(date, f, ensure_ascii=False)
			f.flush()
			os.fsync(f.fileno())
		os.replace(temp, cale)
		return True
	except (IOError, OSError) as e:
		_jurnal("%s: %s" % (cale, e))
		try:
			os.unlink(temp)
		except OSError:
			pass
		return False


def amprentaFisier(cale):
	try:
		h = hashlib.sha256()
		with open(cale, "rb") as f:
			while True:
				b = f.read(65536)
				if not b:
					break
				h.update(b)
		return h.hexdigest()
	except (IOError, OSError):
		return ""


def _areUndeScrie(cale):
	"""Pe PC (probele) dosarul setarilor nu exista: fara jurnal, fara refuz."""
	return os.path.isdir(os.path.dirname(cale))


def pregatesteActivarea(valoare, cale_skin, cale=None):
	"""La alegere, inainte sa se schimbe setarea. False: nu se poate tine minte, deci tema nu se activeaza."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return True
	return scrieActivare({"skin": valoare, "stare": "proba", "incercari": 0, "amprenta": amprentaFisier(cale_skin),
		"ora": int(time.time())}, cale)


# 0.7.5 (MI6, 15.11.2026; raportul pluginului extern 474751, ObelixFHD 4.2, Vu+ Duo 4K SE): o tema retrasa dupa caderi
# (MOTIV_CADERE) pleca la echipa ca "refuzata: cadere " fara motiv, fiindca refuzul se hotaraste la pornirea urmatoare, cand
# exceptia nu mai e in mana. tools/enigma2.sh scrie cauza fiecarei iesiri neasteptate: in RAM (IESIRE, ultima iesire:
# uptime=, fel=, cauza= ca "python: Components/X.py:12 KeyError: 'a'" sau "c++: semnalul 11, in ...") si la coada randului
# din jurnalul mic ("; cauza: ..."). cauzaCaderii o da ca detaliu al refuzului, deci raportul, jurnalul activarii si pagina
# temei o au; textul de pe televizor ramane cel al motivului.
IESIRE = "/tmp/hds-enigma2.iesire"
CADERI_JURNAL = "/home/root/logs/hds-caderi.log"
CAUZA_MAXIM = 200
JURNAL_VECHI_S = 6 * 3600
_FARA_CADERE = ("repornire", "oprire", "receptor", "kodi")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def _cauzaCurata(text):
	text = _CONTROL.sub(" ", str(text or "")).strip()
	if not text or text == "oprire":
		return ""
	return text[:CAUZA_MAXIM]


def cauzaCaderii(pornit=None, iesire=None, jurnal=None):
	"""Cauza ultimei opriri neasteptate a interfetei, "" cand nu se stie. pornit: secunde de uptime de la inceputul probei
	temei; iesirea din RAM se ia numai cand e de la sau dupa el. Intai iesirea din RAM (o iesire ceruta nu e cadere), apoi
	ultimul rand cu cauza din jurnalul mic. Nu arunca."""
	try:
		d = {}
		with open(iesire or IESIRE, encoding="utf-8", errors="replace") as f:
			for rand in f.read(4096).splitlines():
				k, semn, v = rand.partition("=")
				if semn:
					d[k.strip()] = v.strip()
		up = d.get("uptime", "")
		if d.get("fel") not in _FARA_CADERE and (pornit is None or (up.isdigit() and int(up) >= int(pornit))):
			c = _cauzaCurata(d.get("cauza"))
			if c:
				return c
	except (IOError, OSError, ValueError, TypeError):
		pass
	try:
		with open(jurnal or CADERI_JURNAL, "rb") as f:
			f.seek(0, 2)
			f.seek(max(0, f.tell() - 16384))
			randuri = f.read().decode("utf-8", "replace").splitlines()
		for rand in reversed(randuri):
			# ASI7: si randul unei reporniri cerute (cauza oprire, deci "" mai jos, ca inainte)
			if ("s-a oprit neasteptat" in rand or "oprita la cerere" in rand) and "; cauza: " in rand:
				try:
					# un rand de acum mai bine de JURNAL_VECHI_S nu mai e al probei temei (ora mai noua: ceasul a sarit, se ia)
					if time.time() - time.mktime(time.strptime(rand[:19], "%Y-%m-%d %H:%M:%S")) > JURNAL_VECHI_S:
						break
				except (ValueError, OverflowError):
					pass
				c = _cauzaCurata(rand.rsplit("; cauza: ", 1)[1])
				if c:
					return c
				break
	except (IOError, OSError, ValueError):
		pass
	return ""


def laPornire(valoare, cale_skin, cale=None):
	"""Inainte sa se incarce tema: None = se incarca; altfel (motiv, detaliu). Fiecare pornire in proba se tine minte, ca o
	tema care opreste receptorul sa nu fie incarcata la nesfarsit."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return None
	a = citesteActivare(cale) or {}
	amprenta = amprentaFisier(cale_skin)
	acelasi = a.get("skin") == valoare and a.get("amprenta") == amprenta
	if acelasi and a.get("stare") == "bun":
		return None
	if acelasi and a.get("stare") == "refuzat":
		return a.get("motiv") or MOTIV_CADERE, a.get("detaliu") or ""
	incercari = 1
	if acelasi and a.get("stare") == "proba":
		incercari = int(a.get("incercari") or 0) + 1
		if incercari > MAX_INCERCARI:
			return MOTIV_CADERE, cauzaCaderii()
	nou = {"skin": valoare, "stare": "proba", "incercari": incercari, "amprenta": amprenta, "ora": int(time.time()),
		"anuntate": a.get("anuntate", []) if acelasi else []}
	if a.get("skin") == valoare and a.get("lipsa_spusa"):
		# TEH0212B: fisierul lipsa al acestei alegeri e spus deja; ramane spus si dupa ce tema revine (marcheazaLipsa)
		nou["lipsa_spusa"] = True
	if not scrieActivare(nou, cale):
		return MOTIV_SCRIERE, ""
	return None


def marcheazaLipsa(valoare, cale=None):
	"""TEH0212B (TODO 15.11 nr 98): skin.xml al temei alese lipseste la pornire, iar alegerea ramane (HdsSkinuri.
	pastreazaAlegerea). True cand lipsa s-a spus deja omului si echipei pentru alegerea asta (si dupa o repornire a
	receptorului); altfel o tine minte in jurnalul activarii si intoarce False. Starea, amprenta, incercarile si anunturile
	temei raman neatinse, deci tema care revine porneste ca inainte. O alegere noua (pregatesteActivarea) o sterge."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return False
	a = citesteActivare(cale) or {}
	if a.get("skin") == valoare and a.get("lipsa_spusa"):
		return True
	if a.get("skin") != valoare:
		# tema aleasa de un panou, fara jurnal: unul nou, in proba, fara amprenta (laPornire il ia drept prima pornire)
		a = {"skin": valoare, "stare": "proba", "incercari": 0, "amprenta": "", "ora": int(time.time())}
	a["lipsa_spusa"] = True
	scrieActivare(a, cale)
	return False


def probaReusita(cale=None):
	"""Interfata a mers tot timpul probei cu tema: nu se mai numara pornirile."""
	cale = cale or ACTIVARE
	a = citesteActivare(cale)
	if a and a.get("stare") == "proba":
		a["stare"] = "bun"
		a["incercari"] = 0
		scrieActivare(a, cale)


def iesireCeruta(cale=None):
	"""Interfata s-a oprit la cerere (repornirea interfetei, oprirea receptorului): pornirea asta nu se numara."""
	cale = cale or ACTIVARE
	a = citesteActivare(cale)
	if a and a.get("stare") == "proba" and int(a.get("incercari") or 0) > 0:
		a["incercari"] = int(a["incercari"]) - 1
		scrieActivare(a, cale)


def marcheazaRefuz(valoare, motiv, detaliu="", cale=None, amprenta=None):
	"""Refuzul tinut minte si dupa repornirea receptorului (fisierul din RAM se pierde). amprenta: a fisierului temei la
	refuz (HdsSkinuri.refuza; "" cand lipseste), deci laPornire ii da o noua incercare cand fisierul se schimba (TEH0212B);
	None = amprenta de la alegere, ca inainte."""
	cale = cale or ACTIVARE
	if not _areUndeScrie(cale):
		return
	a = citesteActivare(cale) or {}
	if amprenta is None:
		amprenta = a.get("amprenta", "") if a.get("skin") == valoare else ""
	scrieActivare({"skin": valoare, "stare": "refuzat", "motiv": motiv, "detaliu": detaliu, "amprenta": amprenta,
		"ora": int(time.time())}, cale)


# acelasi lucru ca HdsSkinuri.FARA_VINA_TEMEI (TEH0212B): oprirea ceruta si oprirea paznicului nu se pun pe seama temei
_FARA_VINA_TEMEI = ("oprire", "paznic")


def caderiRecente(acum, caderi, fereastra=600):
	"""Cate opriri neasteptate in ultimele `fereastra` secunde (acelasi fisier ca modul sigur, scris de enigma2.sh), fara
	opririle cerute si cele ale paznicului."""
	n = 0
	try:
		with open(caderi, encoding="utf-8", errors="replace") as f:
			for rand in f:
				p = rand.split()
				if p and p[0].isdigit() and int(p[0]) + fereastra >= acum and (p[2:3] or [""])[0] not in _FARA_VINA_TEMEI:
					n += 1
	except (IOError, OSError):
		pass
	return n


# ------------------------------------------------------------------ raportul si mesajul

def numeRaport(nume):
	"""Numele temei cum il primeste serverul (litere, cifre, _ . + -)."""
	return "".join(c if c.isalnum() and c.isascii() or c in "_.+-" else "_" for c in nume)[:80] or "tema"


def textRaport(nume, motiv, ecrane, avertismente):
	"""Sectiunea de jurnal a raportului."""
	randuri = ["Tema: %s" % nume, "Motivul: %s" % motiv]
	for e in sorted(ecrane):
		randuri.append("Ecranul %s: %r" % (e, ecrane[e]))
	randuri += avertismente
	return "\n".join(randuri)


ELEMENTE_IN_MESAJ = 5


def detaliuLipsa(ecrane, cate=ELEMENTE_IN_MESAJ):
	"""Primele `cate` elemente lipsa din ecrane, intr-un rand scurt: componenta (calea modulului, deci se vede daca e
	Converter sau Renderer) si ecranul ei, altfel inceputul randului; plus cate au mai ramas. "" cand nu lipseste nimic.
	Pentru mesajul raportului si fisierul enigma2_crash_*.log (asistenta 430032, 15.11.2026: acolo ajungea numai motivul,
	lista ramanea in jurnalul de pe server)."""
	vazute = []
	for ecran in sorted(ecrane or {}):
		for r in (ecrane[ecran] or {}).get("lipsa") or []:
			if "No module named" in r:
				ce = r.split("No module named", 1)[1].strip(" '\"")
			else:
				ce = r.split(": ", 1)[-1][:40]
			bucata = "%s (%s)" % (ce, ecran)
			if ce and bucata not in vazute and not any(v.startswith(ce + " (") for v in vazute):
				vazute.append(bucata)
	if not vazute:
		return ""
	rest = len(vazute) - cate
	return ", ".join(vazute[:cate]) + ((" si inca %d" % rest) if rest > 0 else "")


def trimiteRaport(nume, motiv, ecrane=None, avertismente=None, acum=None, mono=None, detaliu=None):
	"""Raportul temei, pe fir. Lucrul lui HdsPluginExtern (.gata, .ok), sau None cand acelasi raport a plecat deja.
	Semnatura ramane pe motiv (acelasi raport nu pleaca de doua ori); mesajul are si primele elemente lipsa, sau `detaliu`
	cand e dat (ecranul pus pe rezerva: ce nu are tema, motivEcran)."""
	from Components import HdsPluginExtern as P
	acum = time.time() if acum is None else acum
	mono = time.monotonic() if mono is None else mono
	n = numeRaport(nume)
	sem = P.semnatura(n, EroareTema, "tema:" + motiv, motiv)
	eroare = EroareTema(motiv, detaliu or detaliuLipsa(ecrane))
	avertismente = list(avertismente or []) + (["Detaliu: %s" % detaliu] if detaliu else [])
	raport = P.compuneRaport(P.FEL_TEME, n, "tema", sem, EroareTema, eroare, None, None,
		textRaport(nume, motiv, ecrane or {}, avertismente), 1, acum, mono)
	lucru = P.Lucru(raport)
	lucru.start()
	return lucru


def dejaAnuntat(semn, cale=None):
	"""True cand mesajul si raportul pentru `semn` au plecat la versiunea asta a temei; altfel il tine minte."""
	cale = cale or ACTIVARE
	a = citesteActivare(cale)
	if a is None:
		return False
	anuntate = a.get("anuntate") or []
	if semn in anuntate:
		return True
	a["anuntate"] = (anuntate + [semn])[-MAX_ANUNTATE:]
	scrieActivare(a, cale)
	return False


def textEchipa(primit, traducere=None):
	return _t("Echipa HD Satelit a primit datele erorii și va încerca să o rezolve.", traducere) if primit else \
		_t("Datele erorii ajung la echipa HD Satelit imediat ce receptorul are internet.", traducere)


def textStare(nume, ecrane, traducere=None):
	"""Pentru selector si pagina web: ce nu merge din tema de pe ecran, sau ""."""
	if not ecrane:
		return ""
	rezerve = [e for e in ecrane if ecrane[e].get("rezerva")]
	lipsa = set()
	for e in ecrane.values():
		lipsa.update(e.get("lipsa", []))
	lipsa = componenteDinRaport(lipsa)
	bucati = []
	if rezerve:
		bucati.append(_t("Un ecran folosește aspectul HD Satelit", traducere) if len(rezerve) == 1 else _t("%d ecrane folosesc aspectul HD Satelit", traducere) % len(rezerve))
	if lipsa:
		bucati.append(_t("lipsesc: %s", traducere) % ", ".join(sorted(lipsa)[:6]))
	if not bucati:
		return ""
	return _t("Tema %s: %s.", traducere) % (nume, "; ".join(bucati))


def mesajEcran(nume, ecran, motiv_text, traducere=None):
	"""Mesajul de pe televizor cand un ecran al temei a fost inlocuit."""
	return _t("Tema %s nu are tot ce îi trebuie pentru ecranul %s: %s. Ecranul folosește aspectul HD Satelit. Receptorul merge "
		"mai departe.", traducere) % (nume, ecran, motiv_text)


class _Anunt(object):
	ceas = None
	lista = []


def _sesiune():
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance.session if InfoBar.instance is not None else None
	except Exception:
		return None


def mesajeCompatibilitate():
	"""Alegerea se citeste din memorie, inclusiv pentru un mesaj care asteapta deja raspunsul raportului."""
	try:
		from Components.config import config
		return bool(config.usage.hds_teme_mesaje.value)
	except (ImportError, AttributeError):
		return True


def _ticAnunt():
	"""Mesajul se arata dupa ce vine raspunsul serverului (sau dupa cel mult cat asteapta si pluginurile)."""
	from Components import HdsPluginExtern as P
	acum = time.monotonic()
	for a in list(_Anunt.lista):
		lucru = a["lucru"]
		if lucru is None or lucru.gata or acum >= a["termen"]:
			_Anunt.lista.remove(a)
			primit = lucru is not None and lucru.gata and lucru.ok is True
			if a.get("fereastra"):
				try:
					_mesajRefuz(a["text"] + ("\n\n" + textEchipa(primit) if lucru is not None else ""))
				except Exception as e:
					_jurnal("mesajul temei retrase: %r" % (e,))
				continue
			if not mesajeCompatibilitate():
				continue
			sesiune = _sesiune()
			if sesiune is None:
				continue
			try:
				from Screens import HdsAnuntRetea
				text = a["text"] + ("\n" + textEchipa(primit) if lucru is not None else "")
				HdsAnuntRetea.arata(sesiune, text, "", P.DURATA_MESAJ_MS)
			except Exception as e:
				_jurnal("mesajul temei: %r" % (e,))
	if _Anunt.lista and _Anunt.ceas is not None:
		_Anunt.ceas.start(250, True)


def anunta(text, lucru, fereastra=False):
	"""Mesajul pe televizor (firul enigma2): dupa raspunsul serverului la raportul `lucru`. `fereastra`: o fereastra cu OK, nu mesajul mic."""
	if not fereastra and not mesajeCompatibilitate():
		return
	from enigma import eTimer
	from Components import HdsPluginExtern as P
	_Anunt.lista.append({"text": text, "lucru": lucru, "termen": time.monotonic() + P.ASTEPTARE_RASPUNS_S, "fereastra": fereastra})
	if _Anunt.ceas is None:
		_Anunt.ceas = eTimer()
		_Anunt.ceas.callback.append(_ticAnunt)
	_Anunt.ceas.start(250, True)


def rezervaFolosita(nume, ecran, motiv):
	"""skin.readSkin, pe firul enigma2: un ecran al temei a fost inlocuit. O singura data pe versiune de tema pentru fiecare
	ecran: mesajul pe televizor si raportul, dupa ce s-a terminat lucrul ecranului."""
	try:
		from enigma import eTimer
		_Ceasuri.lista.append((nume, ecran, motiv))
		if _Ceasuri.ceas is None:
			_Ceasuri.ceas = eTimer()
			_Ceasuri.ceas.callback.append(_dupaRezerva)
		_Ceasuri.ceas.start(1500, True)
	except Exception as e:
		_jurnal("rezerva ecranului %s: %r" % (ecran, e))


class _Ceasuri(object):
	ceas = None
	lista = []


def _dupaRezerva():
	lista, _Ceasuri.lista = _Ceasuri.lista, []
	for nume, ecran, motiv in lista:
		try:
			if dejaAnuntat("ecran:%s:%s" % (ecran, motiv[0])):
				continue
			text = textMotivEcran(motiv)
			lucru = trimiteRaport(nume, "ecranul %s: %s %r" % (ecran, motiv[0], motiv[1]), detaliu=detaliuRezerva(ecran))
			anunta(mesajEcran(nume, ecran, text), lucru)
		except Exception as e:
			_jurnal("rezerva ecranului %s: %r" % (ecran, e))


def detaliuRezerva(ecran):
	"""Ce nu are tema pentru ecranul pus pe rezerva (skin.py il tine in raportTema[ecran]["detaliu"], din motivEcran), sau ""."""
	try:
		import skin
		return ((getattr(skin, "raportTema", None) or {}).get(ecran) or {}).get("detaliu") or ""
	except Exception:
		return ""


def dupaRefuz(refuz, text):
	"""La pornirea sesiunii, dupa ce o tema a fost retrasa: raportul, apoi un singur mesaj cu motivul si fraza despre echipa, dupa raspunsul
	serverului. Mesajul ajunge la om si fara raport. Nu arunca."""
	lucru = None
	if refuz.get("motiv") == MOTIV_REZOLUTIE_PLACA:
		# R2K: o limita cunoscuta a placii (driverul), nu o greseala a temei: fara raport si fara fraza despre echipa
		try:
			_mesajRefuz(text)
		except Exception as e:
			_jurnal("mesajul rezolutiei: %r" % (e,))
		return
	try:
		nume = (refuz.get("skin") or "").split("/")[0] or "tema"
		lucru = trimiteRaport(nume, "refuzata: %s %s" % (refuz.get("motiv", ""), refuz.get("detaliu", "")))
	except Exception as e:
		_jurnal("raportul temei retrase: %r" % (e,))
	try:
		anunta(text, lucru, True)
	except Exception as e:
		_jurnal("mesajul temei retrase: %r" % (e,))
		_mesajRefuz(text)


def _mesajRefuz(text):
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	Notifications.AddPopup(text, MessageBox.TYPE_WARNING, 0, "hds_skin_refuz")


def dupaProba(nume, ecrane, avertismente):
	"""Dupa timpul probei, cu tema pe ecran: ce elemente nu s-au putut, o singura data pe versiune de tema. Ecranele inlocuite
	au mesajul lor (rezervaFolosita)."""
	lipsa = set()
	for e in ecrane.values():
		lipsa.update(e.get("lipsa", []))
	if not lipsa or dejaAnuntat("elemente:%d" % len(lipsa)):
		return
	lucru = trimiteRaport(nume, "elemente care nu se pot afisa", ecrane, avertismente)
	# un element pe care ecranul nostru nu il are nu se vede lipsind; omul afla numai cand lipseste o componenta a temei
	if componenteDinRaport(lipsa):
		anunta(_t("Tema %s are elemente pe care receptorul nu le poate afișa încă. Receptorul merge mai departe.") % nume, lucru)


def componenteDinRaport(lipsa):
	"""Numele componentelor care nu sunt pe receptor, din randurile raportului."""
	rez = set()
	for r in lipsa:
		if "No module named" in r:
			rez.add(r.split("No module named")[1].strip(" '\"").split(".")[-1])
	return rez


# ------------------------------------------------------------------ caderile ecranelor: din tema sau din altceva

DOSAR_OPKG_INFO = "/var/lib/opkg/info"
_FISIER_IN_STIVA = re.compile(r'File "([^"]+)"')


def _faraPyc(cale):
	"""Calea sursei pentru un .pyc (asa apare in stiva): /x/__pycache__/m.cpython-314.pyc si /x/m.pyc devin /x/m.py."""
	if not cale.endswith(".pyc"):
		return cale
	dosar, nume = posixpath.split(cale)
	if posixpath.basename(dosar) == "__pycache__":
		dosar = posixpath.dirname(dosar)
		nume = nume.split(".")[0] + ".pyc"
	return posixpath.join(dosar, nume[:-1])


def fisierePachetTema(dosar_tema, info=None):
	"""Fisierele pachetului opkg care a pus tema (cel care are <dosar_tema>/skin.xml), cu .pyc scris ca .py. Multime goala pentru
	o tema pusa de mana."""
	info = info or DOSAR_OPKG_INFO
	skin_xml = dosar_tema.rstrip("/") + "/skin.xml"
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return frozenset()
	for n in liste:
		try:
			with open(os.path.join(info, n), encoding="utf-8", errors="replace") as f:
				randuri = [r.split("\t")[0].strip() for r in f]
		except (IOError, OSError):
			continue
		if skin_xml in randuri:
			return frozenset(_faraPyc(r) for r in randuri if r)
	return frozenset()


def stivaDinTema(stiva, dosar_tema, info=None):
	"""True cand stiva unei erori de ecran trece printr-un fisier al temei: sub dosarul ei sau din pachetul ei."""
	dosar = dosar_tema.rstrip("/") + "/"
	fisiere = _FISIER_IN_STIVA.findall(stiva or "")
	if any(f.startswith(dosar) for f in fisiere):
		return True
	pachet = None
	for f in fisiere:
		if pachet is None:
			pachet = fisierePachetTema(dosar, info)
			if not pachet:
				return False
		if _faraPyc(f) in pachet:
			return True
	return False


# API1 (0.8.0, Eduard 28.11 11:53): releul de flux al modulului de acces sub numele de dinainte, NUMAI sub tema externa. Setarile
# imaginii sunt config.misc.acces_streamrelay_url / _port (Components/HdsMutareSetari.py a mutat valorile vechi la ele); temele
# scrise pentru alte imagini (convertorul Aglare ServName3, AJPanel) citesc config.misc.<numele vechi>_streamrelay_url.getHTML()
# (gazda) si _port.value si cadeau. Elementele de aici nu se salveaza niciodata si arata mereu valoarea de acum a setarii
# imaginii: url = gazda din adresa releului (ca lista de 4 numere cand e o adresa IPv4, ca acolo), port = portul.
PREFIX_RELEU_VECHI = "softcam"


def _gazdaReleu(config):
	try:
		from urllib.parse import urlparse
		text = str(config.misc.acces_streamrelay_url.value or "")
		return urlparse(text if "//" in text else "//" + text).hostname or "127.0.0.1"
	except Exception:
		return "127.0.0.1"


def puneReleuNumeVechi(config):
	from Components.config import ConfigElement

	class ReleuNumeVechi(ConfigElement):
		"""Setarea releului sub numele vechi: numai citire, nesalvata, valoarea de acum a setarii imaginii."""

		def __init__(self, citeste, text):
			ConfigElement.__init__(self)
			self.__dict__["_citeste"] = citeste
			self.__dict__["_text"] = text
			self.save_disabled = True

		value = property(lambda self: self._citeste(), lambda self, v: None)
		saved_value = property(lambda self: None, lambda self, v: None)

		def getText(self):
			return self._text()

		getHTML = getText
		getMulti = lambda self, selected: ("text", self._text())

		def tostring(self, v):
			return str(v)

		def save(self):
			pass

		def load(self):
			pass

		def cancel(self):
			pass

	try:
		m = config.misc
		if _lipseste(m, "acces_streamrelay_url") or _lipseste(m, "acces_streamrelay_port"):
			return False

		def url():
			g = _gazdaReleu(config)
			parti = g.split(".")
			return [int(x) for x in parti] if len(parti) == 4 and all(x.isdigit() for x in parti) else g

		def port():
			try:
				return int(m.acces_streamrelay_port.value)
			except (TypeError, ValueError):
				return 17999
		pus = False
		for fel, citeste, text in (("url", url, lambda: _gazdaReleu(config)), ("port", port, lambda: str(port()))):
			nume = "%s_streamrelay_%s" % (PREFIX_RELEU_VECHI, fel)
			if _lipseste(m, nume):
				setattr(m, nume, ReleuNumeVechi(citeste, text))
				pus = True
		return pus
	except Exception as e:
		_jurnal("releul sub numele vechi: %r" % (e,))
		return False

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['modulExista'])
