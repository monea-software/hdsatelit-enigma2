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
	def pune(nume, x, y, w, h, text="", fund="hdsPanelSolid", culoare="hdsText", font=18):
		rez.append(dict(nume=nume, x=x, y=y, w=w, h=h, text=text, fund=fund,
			culoare=culoare, font=font, chenar=bool(rol and (rol in (fund, culoare) or
			rol == "fundal" and fund in ("hdsPanel", "hdsPanelSolid", "hdsPanelDialog")))))
	pune("fundal", 0, 0, 960, 540)
	pune("lista", 18, 18, 360, 350, "", "hdsPanel")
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
	pune("video", 394, 18, 548, 200, "16:9", "hdsCell", "hdsDisabled", 38)
	pune("meniu", 550, 36, 360, 160, "", "hdsPanelDialog")
	pune("meniu_titlu", 566, 44, 328, 32, _t("Meniu"), "hdsPanelDialog", "hdsText", 22)
	for i, text in enumerate((_t("Canale"), _t("Imagine și sunet"), _t("Culori pe roluri"))):
		pune("meniu%d" % i, 566, 80+i*33, 328, 31, text,
			"hdsBrand" if i == 2 else "hdsPanelDialog", "hdsSelText" if i == 2 else "hdsText", 18)
	pune("ghid", 394, 232, 548, 136, "", "hdsCell")
	pune("ghid_acum", 410, 240, 516, 42, "20:15  " + _t("Știrile de seară"), "hdsCellNow", "hdsText", 21)
	pune("ghid_urmeaza", 410, 294, 516, 54, "21:00  " + _t("Știrile de seară"), "hdsCell", "hdsText2", 19)
	pune("semnal_sina", 410, 354, 516, 8, "", "hdsTrack")
	pune("semnal_bun", 410, 354, 280, 8, "", "hdsGood")
	pune("semnal_slab", 690, 354, 100, 8, "", "hdsWarn")
	pune("semnal_rau", 790, 354, 50, 8, "", "hdsBad")
	pune("linie", 18, 380, 924, 2, "", "hdsLine")
	pune("bara", 18, 384, 924, 138, "", "hdsPanel")
	pune("numar", 32, 390, 60, 38, "101", "hdsPanel", "hdsBrandLight", 25)
	pune("nume", 104, 390, 510, 38, _t("Canal"), "hdsPanel", "hdsText", 26)
	pune("ora", 812, 390, 110, 38, "20:15", "hdsPanel", "hdsAmber", 25)
	pune("emisiune", 32, 434, 580, 30, _t("Știrile de seară"), "hdsPanel", "hdsText2", 20)
	pune("fta", 768, 436, 70, 28, "FTA", "hdsFtaBadge", "hdsText", 17)
	pune("criptat", 844, 436, 80, 28, "CRYPT", "hdsCryptBadge", "hdsText", 17)
	pune("tehnic", 32, 480, 480, 26, "DVB-S2 · 1080i50 · H.265", "hdsPanel", "hdsLabel", 17)
	for i, key in enumerate(("key_red", "key_green", "key_yellow", "key_blue")):
		pune("tasta%d" % i, 600+i*80, 482, 10, 22, "", key)
		pune("tasta_text%d" % i, 614+i*80, 482, 62, 22, "OK", "key_back", "key_text", 16)
	return rez


def stare(rol=None):
	return dict(latime=LATIME, inaltime=INALTIME, elemente=plan(rol))
