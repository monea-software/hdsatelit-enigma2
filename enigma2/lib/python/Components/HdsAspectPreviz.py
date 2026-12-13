# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Model comun TV/web pentru aspect. Nu aplica si nu salveaza nicio alegere."""
LATIME, INALTIME = 960, 540


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def parametri():
	"""Citeste alegerile curente, inclusiv cele inca nesalvate din formular."""
	try:
		from Components.config import config
		u = config.usage
	except ImportError:
		u = None
	def valoare(nume, implicit):
		return getattr(getattr(u, nume, None), "value", implicit)
	def procent(nume, implicit):
		try:
			return max(70, min(200, 100 + 10*int(valoare(nume, ""))))
		except (TypeError, ValueError):
			return implicit
	general = procent("hds_marime_text_lista", 100)
	try:
		randuri = max(1, min(40, int(valoare("hds_randuri_lista", "tema"))))
	except (TypeError, ValueError):
		randuri = None
	return dict(randuri=randuri, general=general, nume=procent("hds_lista_marime_nume", general),
		info=procent("hds_lista_marime_info", general),
		centrat=bool(valoare("hds_lista_nume_centrat", False)))


def plan(rol=None, profil=None):
	"""Lista, meniul, ghidul si bara in acelasi model; chenar pe rolul ales."""
	rez = []
	def pune(nume, x, y, w, h, text="", fund="hdsPanelSolid", culoare="hdsText", font=18,
			suport="fundal", eticheta=None):
		roluri = [fund] + ([culoare] if text else [])
		if fund in ("hdsPanel", "hdsPanelSolid", "hdsPanelDialog"):
			roluri.append("fundal")
		rez.append(dict(nume=nume, x=x, y=y, w=w, h=h, text=text, fund=fund,
			culoare=culoare if text else None, font=font, suport=suport, roluri=roluri,
			eticheta=eticheta or text, chenar=bool(rol and rol in roluri)))
	pune("fundal", 0, 0, 960, 540, fund=None, suport=None, eticheta=_t("Imagine video"))
	pune("margine", 12, 12, 372, 362, "", "hdsPanelSoft", eticheta=_t("Margine decorativă"))
	pune("lista", 18, 18, 360, 350, "", "hdsPanel", eticheta=_t("Panoul listei de canale"))
	pune("lista_titlu", 28, 24, 330, 30, _t("Canale"), culoare="hdsBrandLight", font=22)
	p = parametri() if profil is None else profil
	randuri = p["randuri"] or max(1, 300 // max(1, 25*max(p["nume"],p["info"],p["general"])//100))
	inaltime = max(1,300//randuri)
	for i in range(randuri):
		fund = "hdsBrand" if i == 3 else "hdsPanel"
		font_nume, font_info = 17*p["nume"]//100, 14*p["info"]//100
		if p["randuri"]:
			font_nume = min(font_nume,max(1,(inaltime-2)*7//10))
			font_info = min(font_info,max(1,(inaltime-2)*7//10))
		pune("canal%d" % i, 28, 60 + i * inaltime, 170, inaltime, "%02d   %s %d" % (i + 1, _t("Canal"), i + 1),
			fund, "hdsSelText" if i == 3 else "hdsText", font_nume)
		rez[-1]["aliniere"] = "center" if p["centrat"] else "left"
		pune("descriere%d" % i, 198, 60 + i * inaltime, 160, inaltime, _t("Știrile de seară"),fund,
			"hdsSelText" if i == 3 else "hdsText2", font_info)
	pune("video", 394, 18, 548, 200, "", "hdsCell", eticheta=_t("Imagine video"))
	pune("umbra", 394, 18, 548, 200, "", "hdsDim", suport="video",
		eticheta=_t("Video umbrit în spatele meniului"))
	pune("dezactivat", 404, 40, 136, 32, _t("Indisponibil"), "hdsDim", "hdsDisabled", 16, suport="video")
	pune("meniu", 550, 36, 360, 160, "", "hdsPanelDialog", suport="umbra", eticheta=_t("Fereastra meniului"))
	pune("meniu_titlu", 566, 44, 328, 32, _t("Meniu"), "hdsPanelDialog", "hdsText", 22, suport="umbra")
	for i, text in enumerate((_t("Canale"), _t("Imagine și sunet"), _t("Culori pe roluri"))):
		pune("meniu%d" % i, 566, 80+i*33, 328, 31, text,
			"hdsBrand" if i == 2 else "hdsPanelDialog", "hdsSelText" if i == 2 else "hdsText", 18, suport="umbra")
	pune("ghid", 394, 232, 548, 136, "", "hdsPanelSolid", eticheta=_t("Fundalul ecranului"))
	pune("ghid_acum", 410, 240, 250, 42, "20:15  " + _t("Știrile de seară"), "hdsCellNow", "hdsText", 17)
	pune("ghid_apoi", 668, 240, 258, 42, "21:00  " + _t("Știrile de seară"), "hdsCell", "hdsText", 17)
	pune("ghid_urmeaza", 410, 286, 250, 26, _t("Înregistrare"), "hdsRec", "white", 17)
	pune("ghid_rec_selectat", 668, 286, 258, 26, _t("Înregistrare selectată"), "hdsRecSel", "white", 17)
	pune("marcat", 410, 316, 250, 26, _t("Element marcat"), "hdsMarked", "hdsMarkedText", 17)
	pune("marcat_selectat", 668, 316, 258, 26, _t("Marcat și selectat"), "hdsMarkedSel", "hdsSelText", 17)
	pune("separator", 662, 286, 2, 56, "", "hdsDivider", suport="ghid", eticheta=_t("Separator între coloane"))
	pune("semnal_sina", 410, 354, 516, 8, "", "hdsTrack", eticheta=_t("Pista semnalului"))
	pune("semnal_bun", 410, 354, 280, 8, "", "hdsGood", eticheta=_t("Semnal bun"))
	pune("semnal_slab", 690, 354, 100, 8, "", "hdsWarn", eticheta=_t("Semnal slab"))
	pune("semnal_rau", 790, 354, 50, 8, "", "hdsBad", eticheta=_t("Semnal insuficient"))
	pune("linie", 18, 380, 924, 2, "", "hdsLine", eticheta=_t("Linia barei de informații"))
	pune("bara", 18, 384, 924, 138, "", "hdsPanel", eticheta=_t("Bara de informații"))
	pune("numar", 32, 390, 60, 38, "101", "hdsPanel", "hdsBrandLight", 25)
	pune("nume", 104, 390, 510, 38, _t("Canal"), "hdsPanel", "hdsText", 26)
	pune("ora", 812, 390, 110, 38, "20:15", "hdsPanel", "hdsAmber", 25)
	pune("emisiune", 32, 434, 580, 30, _t("Știrile de seară"), "hdsPanel", "hdsText2", 20)
	pune("fta", 768, 436, 70, 28, "FTA", "hdsFtaBadge", "hdsText", 17)
	pune("criptat", 844, 436, 80, 28, "CRYPT", "hdsCryptBadge", "hdsText", 17)
	pune("tehnic", 32, 480, 480, 26, "DVB-S2 · 1080i50 · H.265", "hdsPanel", "hdsLabel", 17)
	for i, key in enumerate(("key_red", "key_green", "key_yellow", "key_blue")):
		pune("tasta%d" % i, 600+i*80, 482, 10, 22, "", key, eticheta=_t("Tastă colorată"))
		pune("tasta_text%d" % i, 614+i*80, 482, 62, 22, "OK", "key_back", "key_text", 16)
	return rez


def culori(elemente, paleta, fundal=0x000C1220):
	"""Culori opace pentru TV si web, dupa aceleasi straturi si alfa Enigma2.

	Textele unui panou folosesc acelasi suport ca panoul, fara a dubla alfa.
	Nu citeste si nu scrie configuratia; paleta poate contine alegeri nesalvate.
	"""
	def peste(c, sub):
		a = (c >> 24) & 255
		return sum(((int((((c >> b) & 255) * (255-a) + ((sub >> b) & 255) * a) / 255.0 + .5)) << b)
			for b in (16, 8, 0))
	rez = {}
	for e in elemente:
		sub = rez[e["suport"]][0] if e.get("suport") else fundal
		f = peste(paleta.get(e["fund"], fundal), sub)
		rez[e["nume"]] = (f, peste(paleta.get(e["culoare"], 0x00F2F4F8), f))
	return rez


def stare(rol=None):
	return dict(latime=LATIME, inaltime=INALTIME, fond=0x000C1220, elemente=plan(rol))
