# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDishMotor.py - ce se vede pe televizor cat timp se roteste antena.
#
# Inlocuieste chenarul mic din stanga sus (Screens/Dish.py, o singura poza care clipeste) cu un panou care
# arata: directia, de unde pleaca si unde merge (grade si numele satelitilor), pozitia curenta estimata,
# cat mai are de mers, o bara de progres si o antena desenata care se roteste odata cu motorul.
#
# Toate cifrele vin din starea adevarata a motorului (Components/HdsMotorStare.py, care le ia din
# eDVBSatelliteEquipmentControl). Pozitia din timpul mersului NU e raportata de niciun motor, deci e
# estimata intre plecare si sosire si scrie pe ecran „estimat". Nimic nu e o animatie oarba.
#
# Desenul e facut cu eCanvas (Components/Sources/CanvasSource.py + Renderer/Canvas.py) si formele netezite din nucleu
# (lib/gdi/desennetezit.cpp: linii, arce, inele, cercuri si poligoane cu margini netede, fara patratele): fara nicio
# poza noua in imagine. Skinul HDSatelit nu se atinge din acest fisier;
# ecranul isi poarta skinul propriu, inline, scalat cu Tools/ScaledSkin.py ca celelalte ecrane proprii.
#
# ecranul „Rotirea antenei" (HdsDishMotorEcran) primeste comenzile DiSEqC 1.2
# (Components/HdsMotorComenzi.py) intr-o banda sub panou; panoul de sus ramane cel de pana acum. Panoul automat sta
# ascuns cat e deschis ecranul (altfel acelasi desen ar aparea de doua ori), iar cand tinta unei miscari nu se stie
# (pas, miscare fara oprire) se deseneaza sageata directiei in loc de arcul vechi ramas pe panza.
#
# satelitii sunt puncte pe bolta, plecarea
# (violet) si tinta (aurie) mai mari si cu gradele scrise langa ele, antena lata in centru care se roteste, raza
# semnalului un con ascutit la satelit si lat la antena. Aceeasi forma are desenul SVG din pagina web /motor.
#
# 0.7.4 (forumul, subiectul 795: Vu+ Solo4K, comanda spre motor pleca pe alta mufa a tunerului, motorul nu se misca):
# panoul automat statea practic tot timpul pe ecran si se desena peste meniuri. Timpii lui de inchidere se socoteau
# numai de la o oprire, iar cat nucleul spune ca motorul merge nu avea limita; reluarea comenzii (plasa de sosire,
# Components/HdsMotorPozitie.py, la oprire + 11,5 s) si fiecare zap porneau alta mutare. Acum, numai la panoul automat:
#   - prima oprire fara semnal se arata cat o tine starea (6 s, 15 s cu indemnul de cablu), apoi panoul nu mai apare
#     la nicio mutare pana la o sosire cu semnal (_urmeazaFaraSemnal); Rotirea antenei si pagina web arata tot;
#   - EXIT il ascunde oricand, pana cand motorul sta din nou; zap-ul si motorul nu sunt atinse;
#   - cat alt ecran e deasupra barei (meniu, lista canalelor, setari) panoul e ascuns (hdsInFata, din InfoBarDish);
#   - o greseala intr-o bataie nu-l mai lasa inghetat pe ecran: ceasul porneste mereu din nou.

import math

import re

from .Screen import Screen
from .ChoiceBox import ChoiceBox
from .InputBox import InputBox
from .MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.config import config
from Components.Input import Input
from Components.Sources.CanvasSource import CanvasSource
from Components.Sources.StaticText import StaticText
from Components.Label import Label
from Components.HdsMotorStare import gradeText, secundeText, stareMotor, panou_automat_oprit, panouAutomatAscuns, satelitiPeArc, istoricTinta, desenDinSpate, boltaVizibila, unghiPeBolta, pozitiiCuCanale
try:
	from Components.HdsMotorStare import elevatieDesen
except ImportError:
	elevatieDesen = lambda: 0.0
from Components import HdsGrade
from Components import HdsMarireText as MT
from Tools.ScaledSkin import LAYOUT_WIDTH, scaledSkin

from enigma import eTimer, ePoint, eSize, getDesktop, RT_HALIGN_CENTER, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

# cat de des se redeseneaza. Motorul merge cu ~0,5 grade pe secunda, deci 4 cadre pe secunda sunt deja line;
# mai des ar incarca receptorul degeaba (masurat in emulator).
MS_IN_MISCARE = 500
# cat de des ne uitam daca a inceput vreo miscare, cat timp ecranul e ascuns
MS_IN_ASTEPTARE = 1000
# dupa sosire bara si antena ajung lin la capat in ~1,2 s (Components/HdsMotorViteza.ALUNECARE_S): atunci mai des,
# ca trecerea sa se vada lina si nu in doi pasi
MS_IN_ALUNECARE = 200
# cat timp ramane in banda un mesaj al comenzilor (erorile raman pana la urmatoarea comanda)
MESAJ_S = 8
# panoul automat dupa o mutare terminata fara semnal (_urmeazaFaraSemnal): NORMAL = ca pana acum; MESAJ = arata oprirea
# fara semnal cat o tine starea; LINISTIT = nu se mai arata la nicio mutare, pana la o sosire cu semnal
NORMAL, MESAJ, LINISTIT = "normal", "mesaj", "linistit"


def _repausSigur():
	"""HdsMotorStare.repaus() (PRF0212C); o imagine fara ea: False, deci stareMotor() la fiecare bataie, ca inainte"""
	try:
		from Components.HdsMotorStare import repaus
	except ImportError:
		return False
	return repaus()
# EXIT pe panoul automat: inaintea barei (ShowHideActions 1) si a mesajului de ecran negru (-1), numai cat se vede panoul
PRIO_IESIRE = -2

# panza (coordonate in interiorul ei, la latimea de asezare 1280). Forma:
# satelitii sunt puncte pe bolta, de alta culoare decat ea si putin mai groase; plecarea si tinta au fiecare culoarea
# lor si sunt putin mai mari, cu gradele scrise langa ele; antena lata sta in centru si se roteste; raza semnalului e un
# con ascutit la satelit si lat la antena. Centrul si raza boltii sunt alese ca talerul intors orizontal sa nu atinga
# bara de jos, iar etichetele de deasupra boltii sa incapa in panza. Aceleasi cifre are desenul SVG din pagina web
# /motor (Plugins/Extensions/HdsWebControl/antena_web.py, functia deseneaza), ca sa arate la fel.
PANZA_L, PANZA_I = 860, 250
CENTRU_X, CENTRU_Y = 430, 192
RAZA = 156
MARGINE_GRADE = 4.0          # cat spatiu lasam in stanga si in dreapta capetelor drumului
# antena: talerul e un arc gros din cercul cu raza TALER_RAZA, cu mijlocul la TALER_DEPARTE de butuc, deschis cu
# TALER_DESCHIDERE grade de o parte si de alta a axei; LNB-ul sta in focar, la jumatatea razei, in fata talerului
TALER_DEPARTE = 16
TALER_RAZA = 40
TALER_DESCHIDERE = 50.0
TALER_GROS = 8
# punctele de pe bolta (raze) si etichetele cu gradele plecarii si ale tintei
PUNCT_SATELIT = 4.5
PUNCT_PLECARE = 6.5
PUNCT_TINTA = 7.0
ETICHETA_L, ETICHETA_I = 86, 24
ETICHETA_FONT = 19
# bara de progres: o capsula sub antena
BARA_Y, BARA_GROS = 235, 12

FOND = 0x101820
ARC = 0x2d4356
ARC_FACUT = 0x38b6ff
SATELIT = 0x6f8ba3           # ceilalti sateliti de pe bolta
PLECARE = 0xb99cff
TINTA = 0xffc250
TINTA_INEL = 0x80ffc250      # octetul de sus e transparenta (0 = opac, ca in skin): inelul din jurul tintei
ANTENA = 0xf2f6fa
BRAT = 0xbfd4e6
BARA_FOND = 0x1b2836
BARA = 0x38b6ff
BARA_GATA = 0x4ad991
# raza semnalului, doua straturi cu varful in acelasi loc: cel lat, mai sters, pana la marginile talerului, si cel
# ingust, mai aprins, pana in mijlocul lui. Albastra cat merge antena, aurie cand a ajuns pe tinta.
CON_MERS = (0xc038b6ff, 0x9038b6ff)
CON_SOSIT = (0xb8ffc250, 0x80ffc250)
# bolta intreaga (locul stabilit; HdsMotorStare.boltaVizibila): satelitii din afara (sub orizont sau dincolo de o limita a
# motorului) sunt inele rosii; cei sub orizont stau sub linia orizontului, de partea lor, cel mult SUB_ORIZONT_MAX grade pe
# cerc (deasupra barei de jos); capetele boltii au gradele satelitului de la capat (orizontul sau, cu setarea "Elevatia minima
# in desenul rotirii", limita practica a antenei; HdsMotorStare.elevatieDesen), sudul si limitele cate un semn scurt
AFARA = 0xff6b6b
CAPAT = 0x8aa2b8
LIMITA = 0xffa040
SUB_ORIZONT_MAX = 8.0


def _parte(jos, sus, grade):
	"""fractia din drum: 0 = capatul din stanga (vestul), 1 = cel din dreapta (estul)"""
	parte = 0.5 if sus <= jos else (grade - jos) / (sus - jos)
	return min(1.0, max(0.0, parte))


def _unghi(parte, din_spate=False):
	"""unghiul pe ecran, in grade, ca la eCanvas si ca in SVG (0 = dreapta, pozitiv in sensul acelor de ceas cu y in
	jos): 180 = vest (stanga), 270 = sus, 360 = est (dreapta). `din_spate` (setarea "Desenul rotirii vazut din spatele
	antenei", config.usage.hds_motor_din_spate): oglinda pe orizontala, estul in stanga si vestul in dreapta, ca atunci
	cand stai in spatele antenei cu fata spre sud"""
	return 180.0 + 180.0 * ((1.0 - parte) if din_spate else parte)


def unghiEcranBolta(unghi_motor, a, din_spate=False):
	"""Bolta intreaga: unghiul pe ecran (180..360) pentru unghiul motorului `unghi_motor` (est pozitiv): 0 = sudul, sus
	(270); -a = orizontul din vest, in stanga (180); +a = orizontul din est, in dreapta (360); vazut din spate, oglinda.
	Aceeasi regula are pagina web /motor (antena_web.py, unghiBolta)."""
	parte = max(-1.0, min(1.0, unghi_motor / a)) if a else 0.0
	return 270.0 + 90.0 * (-parte if din_spate else parte)


def unghiEcranAfara(unghi_motor, a, din_spate=False):
	"""Satelitul din afara boltii: deasupra orizontului (dincolo de o limita a motorului) la locul lui; sub orizont, sub linia
	orizontului de partea lui, cu atat mai jos cu cat e mai departe (cel mult SUB_ORIZONT_MAX)"""
	if abs(unghi_motor) <= a:
		return unghiEcranBolta(unghi_motor, a, din_spate)
	jos = min(SUB_ORIZONT_MAX, 2.0 + (abs(unghi_motor) - a) * 0.5)
	spre_est = (unghi_motor > 0) != bool(din_spate)
	return 360.0 + jos if spre_est else 180.0 - jos


def capeteBolta(de_la, la, din_spate=False, sud=None):
	"""(jos, sus) in grade: capetele drumului cu MARGINE_GRADE de o parte si de alta. Vazut din spatele antenei, cu locul
	stiut (`sud` = longitudinea locului, satelitul din sud), capetele se pun simetric fata de sud, ca sudul sa fie in
	varful curbei. Aceeasi regula are desenul SVG din pagina web /motor (antena_web.py, capeteBolta)."""
	jos = min(de_la, la) - MARGINE_GRADE
	sus = max(de_la, la) + MARGINE_GRADE
	if din_spate and sud is not None:
		d = max(abs(jos - sud), abs(sus - sud))
		jos, sus = sud - d, sud + d
	return jos, sus


def _pe(unghi, raza, x, y):
	a = math.radians(unghi)
	return (x + raza * math.cos(a), y + raza * math.sin(a))


def gradeScurt(grade):
	"""13.0 -> „13,0°E”, -5.0 -> „5,0°V” („5.0°W” in engleza): eticheta de langa punctul de pe bolta, in limba
	meniului (Components/HdsGrade.py); pagina web primeste aceeasi eticheta (HdsMotorStare.stareJson, la_scurt)"""
	return HdsGrade.pozitie(grade)


def cutieEticheta(unghi):
	"""(stanga, sus, aliniere) pentru eticheta punctului de la `unghi`, la latimea de asezare: lipita de bolta pe
	dinafara, intinsa spre stanga in partea de vest, spre dreapta in partea de est, centrata sus; nu iese din panza"""
	x, y = _pe(unghi, RAZA + 13, CENTRU_X, CENTRU_Y)
	a = math.radians(unghi)
	stanga = x + math.cos(a) * ETICHETA_L / 2.0 - ETICHETA_L / 2.0
	sus = y + math.sin(a) * ETICHETA_I / 2.0 - ETICHETA_I / 2.0
	stanga = min(max(0.0, stanga), float(PANZA_L - ETICHETA_L))
	sus = min(max(0.0, sus), float(PANZA_I - ETICHETA_I))
	aliniere = "dreapta" if math.cos(a) < -0.3 else ("stanga" if math.cos(a) > 0.3 else "centru")
	return stanga, sus, aliniere


def seSuprapun(a, b, spatiu=4):
	return not (a[0] + ETICHETA_L + spatiu <= b[0] or b[0] + ETICHETA_L + spatiu <= a[0] or
		a[1] + ETICHETA_I + spatiu <= b[1] or b[1] + ETICHETA_I + spatiu <= a[1])


def deseneazaRotirea(panza, factor, de_la, la, acum, procent, a_ajuns, secunde_trecute, sateliti=(), antena=True,
		plecare=True, sosit=False, eticheta=None, din_spate=False, sud=None, bolta=None, repaus=False):
	"""Draw travel or idle geometry over the opaque canvas background.

	Angles in bolta take precedence over orbital longitudes. An unknown
	position keeps the dish upright without a beam or a completed path.
	Idle frames omit the progress bar. Return the number of primitives.
	"""
	g = lambda v: v * factor
	cx, cy = g(CENTRU_X), g(CENTRU_Y)
	if bolta is not None:
		a = bolta["a"]
		u_de_la, u_la, u_acum = (unghiEcranBolta(bolta["de_la"], a, din_spate), unghiEcranBolta(bolta["la"], a, din_spate),
			unghiEcranBolta(bolta["acum"], a, din_spate))
		jos = sus = None
	else:
		jos, sus = capeteBolta(de_la, la, din_spate, sud)
		u_de_la, u_la, u_acum = (_unghi(_parte(jos, sus, de_la), din_spate), _unghi(_parte(jos, sus, la), din_spate),
			_unghi(_parte(jos, sus, acum), din_spate))
	n = 0

	# raza semnalului: varful pe bolta, acolo unde e indreptata antena; baza pe gura talerului. Inaintea boltii, ca bolta
	# si punctele sa ramana curate peste ea.
	if antena:
		centru_taler = _pe(u_acum, g(TALER_DEPARTE + TALER_RAZA), cx, cy)
		varf = _pe(u_acum, g(RAZA), cx, cy)
		for culoare, deschidere in zip(CON_SOSIT if sosit else CON_MERS, (TALER_DESCHIDERE, TALER_DESCHIDERE * 0.45)):
			panza.fillPolygon([varf, _pe(u_acum + 180.0 - deschidere, g(TALER_RAZA), *centru_taler),
				_pe(u_acum + 180.0 + deschidere, g(TALER_RAZA), *centru_taler)], culoare)
			n += 1

	# bolta: tot drumul subtire, apoi bucata facuta deja, mai groasa si aprinsa
	panza.drawArc(cx, cy, g(RAZA), g(4), 180.0, 180.0, ARC, 1)
	n += 1
	mic, mare = sorted((u_de_la, u_acum))
	if antena and plecare and mare - mic > 0.05:
		panza.drawArc(cx, cy, g(RAZA), g(6), mic, mare - mic, ARC_FACUT, 1)
		n += 1

	# ceilalti sateliti din lista tunerului: puncte de alta culoare decat bolta, putin mai groase decat ea
	if bolta is not None:
		# sudul (unghiul motorului 0) si limitele motorului: semne scurte pe dinafara boltii
		semne = [(unghiEcranBolta(0.0, bolta["a"], din_spate), ARC)]
		for limita in bolta.get("limite") or ():
			if limita is not None:
				semne.append((unghiEcranBolta(limita, bolta["a"], din_spate), LIMITA))
		for u, culoare in semne:
			panza.drawLine(*(_pe(u, g(RAZA + 4), cx, cy) + _pe(u, g(RAZA + 13), cx, cy) + (g(2.5), culoare)))
			n += 1
		for unghi, afara in bolta.get("sateliti") or ():
			if afara:
				x, y = _pe(unghiEcranAfara(unghi, bolta["a"], din_spate), g(RAZA), cx, cy)
				panza.drawRing(x, y, g(PUNCT_SATELIT + 1), g(1.8), AFARA)
			else:
				x, y = _pe(unghiEcranBolta(unghi, bolta["a"], din_spate), g(RAZA), cx, cy)
				panza.fillCircle(x, y, g(PUNCT_SATELIT), SATELIT)
			n += 1
	for grade in (sateliti if bolta is None else ()):
		if jos <= grade <= sus:
			x, y = _pe(_unghi(_parte(jos, sus, grade), din_spate), g(RAZA), cx, cy)
			panza.fillCircle(x, y, g(PUNCT_SATELIT), SATELIT)
			n += 1
	# plecarea (violet) si tinta (aurie, cu un inel in jur): mai mari decat punctele obisnuite
	if plecare:
		x, y = _pe(u_de_la, g(RAZA), cx, cy)
		panza.fillCircle(x, y, g(PUNCT_PLECARE), PLECARE)
		n += 1
	if la is not None:
		x, y = _pe(u_la, g(RAZA), cx, cy)
		panza.drawRing(x, y, g(PUNCT_TINTA + 4), g(1.6), TINTA_INEL)
		panza.fillCircle(x, y, g(PUNCT_TINTA), TINTA)
		n += 2

	n += _deseneazaAntena(panza, factor, u_acum if antena else 270.0)

	# etichetele: gradele plecarii si ale tintei, pe dinafara boltii, in culoarea punctului. Cand plecarea e prea
	# aproape de tinta, ramane numai eticheta tintei.
	if eticheta is not None:
		cutie_la = cutieEticheta(u_la)
		cutii = [(cutie_la, TINTA, gradeScurt(la))] if la is not None else []
		if plecare:
			cutie_de_la = cutieEticheta(u_de_la)
			if not seSuprapun(cutie_de_la, cutie_la):
				cutii.append((cutie_de_la, PLECARE, gradeScurt(de_la)))
		if bolta is not None:
			# Prefer the current position and destination over limit and horizon labels.
			for limita, text in zip(bolta.get("limite") or (), bolta.get("etichete_limite") or ()):
				if limita is not None and text:
					cutie = cutieEticheta(unghiEcranBolta(limita, bolta["a"], din_spate))
					if not any(seSuprapun(cutie, c[0]) for c in cutii):
						cutii.append((cutie, LIMITA, text))
			text_vest, text_est = bolta.get("capete") or ("", "")
			for u, text in ((unghiEcranBolta(-bolta["a"], bolta["a"], din_spate), text_vest),
					(unghiEcranBolta(bolta["a"], bolta["a"], din_spate), text_est),
					(unghiEcranBolta(0.0, bolta["a"], din_spate), bolta.get("sud") or "")):
				cutie = cutieEticheta(u)
				if text and not any(seSuprapun(cutie, c[0]) for c in cutii):
					cutii.append((cutie, CAPAT, text))
		for (stanga, sus_e, aliniere), culoare, text in cutii:
			eticheta(g(stanga), g(sus_e), g(ETICHETA_L), g(ETICHETA_I), culoare, text, aliniere)
			n += 1

	if not repaus:
		n += deseneazaBara(panza, factor, procent, a_ajuns, secunde_trecute)
	return n


def _deseneazaAntena(panza, factor, unghi):
	"""antena rotita spre `unghi`: stalpul si talpa (fixe), bratul scurt, talerul lat (arc gros concav spre cer),
	bratul LNB-ului cu doua sarme din marginile talerului, LNB-ul si butucul"""
	g = lambda v: v * factor
	cx, cy = g(CENTRU_X), g(CENTRU_Y)
	a = math.radians(unghi)
	ux, uy = math.cos(a), math.sin(a)          # spre cer
	nx, ny = -uy, ux                            # perpendicular pe axa talerului
	# stalpul si talpa, sub butuc: nu se rotesc
	panza.drawLine(cx, cy, cx, cy + g(26), g(6), BRAT)
	panza.fillPolygon([(cx - g(20), cy + g(32)), (cx + g(20), cy + g(32)), (cx + g(9), cy + g(22)), (cx - g(9), cy + g(22))], BRAT)
	# bratul pana la mijlocul talerului, apoi talerul: arc din cercul cu centrul in fata lui, pe axa
	vx, vy = cx + g(TALER_DEPARTE) * ux, cy + g(TALER_DEPARTE) * uy
	panza.drawLine(cx, cy, vx, vy, g(6), BRAT)
	fx, fy = vx + g(TALER_RAZA) * ux, vy + g(TALER_RAZA) * uy
	panza.drawArc(fx, fy, g(TALER_RAZA), g(TALER_GROS), unghi + 180.0 - TALER_DESCHIDERE, 2 * TALER_DESCHIDERE, ANTENA, 1)
	# bratul LNB-ului pana in focar, plus doua sarme subtiri din marginile talerului
	focar_x, focar_y = vx + g(TALER_RAZA / 2.0) * ux, vy + g(TALER_RAZA / 2.0) * uy
	panza.drawLine(vx, vy, focar_x, focar_y, g(2.5), BRAT)
	for semn in (-1, 1):
		mx, my = _pe(unghi + 180.0 + semn * (TALER_DESCHIDERE - 5), g(TALER_RAZA), fx, fy)
		panza.drawLine(mx, my, focar_x, focar_y, g(1.4), BRAT)
	# LNB-ul: un dreptunghi mic cu colturile taiate, intors spre taler
	lnb = []
	for lung, lat in ((-4, -5), (3, -5), (5, -3), (5, 3), (3, 5), (-4, 5)):
		lnb.append((focar_x + g(lung) * ux + g(lat) * nx, focar_y + g(lung) * uy + g(lat) * ny))
	panza.fillPolygon(lnb, TINTA)
	# butucul si un inel subtire in jurul lui
	panza.fillCircle(cx, cy, g(8), ANTENA)
	panza.drawRing(cx, cy, g(11.5), g(2), ARC_FACUT)
	return 10


def deseneazaFaraTinta(panza, factor, directie, procent, a_ajuns, secunde_trecute, din_spate=False):
	"""Show direction only for manual steps, with a neutral dish and no invented position."""
	g = lambda v: v * factor
	cx, cy = g(CENTRU_X), g(CENTRU_Y)
	panza.drawArc(cx, cy, g(RAZA), g(4), 180.0, 180.0, ARC, 1)
	n = 1 + _deseneazaAntena(panza, factor, 270.0)
	if directie in ("est", "vest"):
		semn = 1.0 if directie == "est" else -1.0
		if din_spate:
			semn = -semn
		r = g(RAZA * 0.62)
		inceput, capat = 270.0 - semn * 32.0, 270.0 + semn * 32.0
		panza.drawArc(cx, cy, r, g(7), inceput, capat - inceput, ARC_FACUT, 1)
		# varful sagetii, in capatul dinspre directie: un triunghi cu varful mai departe pe cerc
		panza.fillPolygon([_pe(capat + semn * 9.0, r, cx, cy), _pe(capat - semn * 1.0, r - g(12), cx, cy),
			_pe(capat - semn * 1.0, r + g(12), cx, cy)], ARC_FACUT)
		n += 2
	return n + deseneazaBara(panza, factor, procent, a_ajuns, secunde_trecute)


def deseneazaBara(panza, factor, procent, a_ajuns, secunde_trecute):
	"""bara de progres: o capsula (linie groasa cu capete rotunde), fondul plus bucata facuta"""
	g = lambda v: v * factor
	gros = g(BARA_GROS)
	y = g(BARA_Y)
	x0, x1 = gros / 2 + g(1), g(PANZA_L) - gros / 2 - g(1)
	panza.drawLine(x0, y, x1, y, gros, BARA_FOND)
	n = 1
	if procent < 0:
		# nu stim cat s-a facut: o bucata scurta care pluteste, nu un procent inventat
		pas = (secunde_trecute * 140) % (PANZA_L + 160) - 160
		inceput, sfarsit = max(x0, g(max(0.0, pas))), min(x1, g(min(float(PANZA_L), pas + 160)))
		if sfarsit - inceput > 0.5:
			panza.drawLine(inceput, y, sfarsit, y, gros, BARA)
			n += 1
	else:
		lung = (x1 - x0) * min(100.0, procent) / 100.0
		if lung > 0.5:
			panza.drawLine(x0, y, x0 + lung, y, gros, BARA_GATA if a_ajuns else BARA)
			n += 1
	return n


# MTC0312A (LinuxSat 164248, Azzurra, SF8008): etichetele de sub desen au trei randuri cand se stie satelitul („Fino a”,
# gradele, numele satelitului), iar caseta temei (skin.xml, 420x96 la 1080) tine doua: numele satelitului se taia jos;
# la Marimea textului 130 % se taiau si randurile de dedesubt (si casetele marite simetric se calcau cu 1-2 px). Panoul
# creste in jos cat cere textul (numai creste, din geometria temei, oricare ar fi tema), ce e sub o eticheta crescuta
# coboara cu ea, iar un rand care ar incepe peste cel de deasupra coboara pana sub el.
ETICHETE_CARE_CRESC = ("plecare", "curent", "tinta", "ramas", "detaliu", "viteza")
MARGINE_ECRAN = 8


def asezareCrescuta(panou, cutii, cerute):
	"""panou = (x, y, l, h); cutii = {cheie: (x, y, l, h)}, toate elementele panoului (coordonate in panou); cerute =
	{cheie: inaltimea ceruta de text} pentru etichetele care pot creste. Etichetele cu acelasi y fac un rand si cresc
	impreuna, cu cat cere cea mai inalta; un rand care ar incepe peste fundul celui de deasupra coboara pana sub el; un
	element care incepe mai jos decat un rand coboara cat a coborat si a crescut randul; fundalul intreg (de la 0, cat
	panoul) creste cu tot. -> (panou nou, {cheie: (x, y, l, h)}, cresterea totala)"""
	crestere, inalt = {}, {}
	for k, cerut in cerute.items():
		x, y, l, h = cutii[k]
		crestere[y] = max(crestere.get(y, 0), max(0, int(cerut) - h))
		inalt[y] = max(inalt.get(y, 0), h)
	coborat, dupa, total, fund = {}, [], 0, None
	for ry in sorted(crestere):
		y_nou = ry + total
		if fund is not None and y_nou < fund:
			total += fund - y_nou
			y_nou = fund
		coborat[ry] = total
		total += crestere[ry]
		fund = y_nou + inalt[ry] + crestere[ry]
		dupa.append((ry, total))

	def coborare(y):
		rez = 0
		for ry, t in dupa:
			if ry < y:
				rez = t
		return rez
	px, py, pl, ph = panou
	nou = {}
	for k, (x, y, l, h) in cutii.items():
		if k in cerute:
			nou[k] = (x, y + coborat[y], l, h + crestere[y])
		elif y <= 0 and h >= ph:
			nou[k] = (x, y, l, h + total)
		else:
			nou[k] = (x, y + coborare(y), l, h)
	return (px, py, pl, ph + total), nou, total


def incapeCuDesen(panou, cutii, desen, inaltime):
	"""Ecranul cu comenzi pastreaza textul intreg si cedeaza din spatiul desenului."""
	px, py, pl, ph = panou
	noi = dict(cutii)
	if desen not in noi or ph <= inaltime:
		return panou, noi
	x, y, l, h = noi[desen]
	scadere = min(max(0, ph - inaltime), max(0, h - 1))
	if not scadere:
		return panou, noi
	nh = h - scadere
	nl = max(1, l * nh // h)
	for k, (cx, cy, cl, ch) in cutii.items():
		if k == desen:
			noi[k] = (x + (l - nl) // 2, y, nl, nh)
		elif cy <= 0 and ch >= ph:
			noi[k] = (cx, cy, cl, ch - scadere)
		elif cy >= y + h:
			noi[k] = (cx, cy - scadere, cl, ch)
		if noi[k][1] < 0:
			cx, _cy, cl, ch = noi[k]
			noi[k] = (cx, 0, cl, ch)
	return (px, py, pl, ph - scadere), noi


def pasRand(eticheta, text=""):
	"""pasul unui rand al etichetei (fontul ei, dupa Marimea textului): doua randuri minus unul, masurat o singura data,
	la asezare. calculateSize() da pana la marginea literelor ultimului rand, nu pasul randurilor."""
	try:
		eticheta.setText("Ag")
		unu = eticheta.calculateSize().height()
		eticheta.setText("Ag\nAg")
		return max(0, eticheta.calculateSize().height() - unu)
	except Exception:
		return 0
	finally:
		try:
			eticheta.setText(text)
		except Exception:
			pass


def inaltimeRanduri(masurat, pas):
	"""inaltimea in care incap intregi toate randurile unui text masurat `masurat` (calculateSize) cu pasul `pas`: randurile
	intregi plus o optime de rand pentru coada literelor de pe ultimul rand; fara pas, cat s-a masurat"""
	if masurat <= 0:
		return 0
	if pas <= 0:
		return masurat
	randuri = (masurat - 1) // pas + 1
	return randuri * pas + pas // 8


def _fontHds(nume):
	"""fontul HD Satelit cu rolul `nume` sub un skin strain (skin.fontHds); cu HDSatelit ales, `nume`
	"""
	try:
		import skin
		return skin.fontHds(nume)
	except Exception:
		return nume


def _treceMaiDeparte():
	"""OK pe panoul automat: tasta merge mai departe, la bara (ActionMap.action: 0 = neprinsa)"""
	return 0


class HdsDishMotor(Screen):
	skinName = ["HdsDishMotor"]
	# True = panoul pus automat peste program de bara (InfoBarDish); ecranul din meniu (HdsDishMotorEcran) il face False
	AUTOMAT = True

	SKIN = """
	<screen name="HdsDishMotor" flags="wfNoBorder" position="center,center" size="900,478" zPosition="100" backgroundColor="#101820" title="Antena se roteste">
		<eLabel position="0,0" size="900,478" backgroundColor="#0b1219" zPosition="-2" />
		<eLabel position="0,0" size="900,3" backgroundColor="#38b6ff" zPosition="-1" />
		<widget source="titlu" render="Label" position="20,14" size="860,40" font="Regular;30" foregroundColor="#ffffff" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="canvas" render="Canvas" position="20,60" size="860,250" />
		<widget source="plecare" render="Label" position="20,318" size="280,64" font="Regular;22" foregroundColor="#b99cff" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" />
		<widget source="curent" render="Label" position="310,318" size="280,64" font="Regular;22" foregroundColor="#38b6ff" backgroundColor="#0b1219" transparent="1" halign="center" valign="top" />
		<widget source="tinta" render="Label" position="600,318" size="280,64" font="Regular;22" foregroundColor="#ffc250" backgroundColor="#0b1219" transparent="1" halign="right" valign="top" />
		<widget source="ramas" render="Label" position="20,388" size="860,30" font="Regular;24" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="detaliu" render="Label" position="20,420" size="860,26" font="Regular;16" foregroundColor="#6f8ba3" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="viteza" render="Label" position="20,446" size="860,26" font="Regular;18" foregroundColor="#8fb3cc" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
	</screen>
	"""

	def __init__(self, session):
		self.skin = scaledSkin(self.SKIN)
		Screen.__init__(self, session)

		self["canvas"] = CanvasSource()
		self["titlu"] = StaticText("")
		self["plecare"] = StaticText("")
		self["curent"] = StaticText("")
		self["tinta"] = StaticText("")
		self["ramas"] = StaticText("")
		self["detaliu"] = StaticText("")
		self["viteza"] = StaticText("")
		# panoul automat prinde numai EXIT si numai cat se vede (_hartaIesire, din _arata / _ascunde): zap-ul si
		# telecomanda merg ca pana acum; OK trece mai departe la bara. Ecranul din meniu are harta lui (actiuni).
		self._in_fata = True          # bara e ecranul din fata (hdsInFata); fara legatura cu bara ramane adevarat
		self._inchis_de_om = False    # EXIT: ascuns pana cand motorul sta din nou
		self._fara_semnal = NORMAL
		if self.AUTOMAT:
			self["iesire_panou"] = ActionMap(["InfobarShowHideActions"], {"hide": self._iesireOm,
				"toggleShow": _treceMaiDeparte}, PRIO_IESIRE)

		# panza primeste din skin marimea deja scalata, deci si desenul se scaleaza cu acelasi factor
		try:
			self._factor = float(getDesktop(0).size().width()) / LAYOUT_WIDTH
		except Exception:
			self._factor = 1.0
		if self._factor <= 0:
			self._factor = 1.0

		self._vazut = False
		self._pornit = False
		# `config.usage.showdish` hotaraste numai daca panoul se arata; ceasul bate oricum, ca mutarile
		# motorului sa se invete si cand panoul e oprit (Components/HdsMotorViteza.py)
		self._panouPornit = True
		self._cheie = None
		self._texte = {}
		self._sateliti_cheie = None
		self._sateliti = []
		# etichetele cu gradele de langa plecare si tinta; fara font desenul merge si fara ele. Fontul e pus din cod,
		# deci urmeaza Marimea textului (Components/HdsMarireText), iar caseta lui creste in _eticheta
		try:
			self._font = MT.fontCod(_fontHds("Regular"), max(1, int(round(ETICHETA_FONT * self._factor))))
		except Exception:
			self._font = None

		self._ceas = eTimer()
		try:
			self._ceas.callback.append(self._bate)
		except AttributeError:
			self._ceas_conn = self._ceas.timeout.connect(self._bate)

		# pozitia antenei tinuta minte intre porniri se da inapoi nucleului o singura data, aici: panoul automat e
		# creat de InfoBar (InfoBarGenerics.py:52) inaintea primului zap (ChannelSelection.py:1241-1243)
		try:
			from Components.HdsMotorPozitie import restaureaza
			restaureaza()
		except Exception as e:
			print("[HdsMotor] pozitia motorului nu a putut fi redata: %r" % (e,))

		config.usage.showdish.addNotifier(self._setareSchimbata, initial_call=False)
		self.onClose.append(self._laInchidere)
		self._asezare_baza = None
		self._asezare_pusa = None
		self.onLayoutFinish.append(self._bazaAsezarii)
		self._setareSchimbata(config.usage.showdish)

	# ------------------------------------------------------------------ pornire / oprire

	def _setareSchimbata(self, element):
		"""setarea veche `config.usage.showdish` ramane respectata: oprita = nu apare nimic. Ceasul bate insa si atunci,
		o data pe secunda, numai ca motorul sa-si invete viteza din fiecare mutare (altfel mutarile facute
		cu panoul oprit s-ar pierde); nimic nu se arata si nimic nu se deseneaza.
		Nu ne uitam si daca vreun tuner are motor: vechiul Dish.py se uita si el necontenit la `isRotorMoving`,
		iar o conditie citita o singura data la pornire ar lasa fara panou pe cine tocmai si-a configurat
		motorul si a schimbat canalul, pana la urmatoarea repornire. Costul in repaus e o intrebare pe secunda."""
		self._panouPornit = bool(element.value)
		if not self._panouPornit:
			self._ascunde()
		self._porneste()

	def _porneste(self):
		if not self._pornit:
			self._pornit = True
			self._ceas.start(MS_IN_ASTEPTARE, True)

	def _laInchidere(self):
		self._ceas.stop()
		self._hartaIesire(False)
		try:
			config.usage.showdish.notifiers.remove(self._setareSchimbata)
		except Exception:
			pass

	# ------------------------------------------------------------------ aratat / ascuns (panoul automat)

	def _arata(self):
		if not self._vazut:
			self._vazut = True
			self._cheie = None
			self._texte = {}
			self.show()
		self._hartaIesire(True)

	def _ascunde(self):
		"""singurul drum spre ascuns al panoului automat: scoate si harta EXIT, altfel EXIT ar ramane prins de un panou
		nevazut si n-ar mai ajunge la bara"""
		if self._vazut:
			self._vazut = False
			self.hide()
		self._hartaIesire(False)

	def _hartaIesire(self, activa):
		"""EXIT e al panoului numai cat se vede (ActionMap.execBegin / execEnd leaga si dezleaga, fara dubluri)"""
		harta = self.get("iesire_panou") if self.AUTOMAT else None
		if harta is None:
			return
		if activa:
			harta.execBegin()
		else:
			harta.execEnd()

	def _iesireOm(self):
		"""EXIT pe panoul automat: panoul se ascunde si nu mai apare pana cand motorul sta din nou (sfarsitul mutarii si al
		reluarii ei, un zap din mers); zap-ul, motorul si bara nu sunt atinse"""
		self._inchis_de_om = True
		self._ascunde()

	def hdsInFata(self, da):
		"""InfoBarDish: bara canalelor e ecranul din fata (execBegin) sau alt ecran a venit peste ea (execEnd: meniul, lista
		canalelor, setarile). Panoul are zPosition 150 in skin, deasupra meniurilor: cat alt ecran e in fata sta ascuns,
		ca sa nu se deseneze peste el. Ascunderea e pe loc, aratarea la bataia urmatoare."""
		self._in_fata = bool(da)
		if not self._in_fata:
			self._ascunde()

	def _urmeazaFaraSemnal(self, stare):
		"""Motorul care nu raspunde (cablul, comanda pe alta mufa) nu mai tine panoul pe ecran la fiecare mutare:
		- MESAJ: prima oprire fara semnal se arata cat o tine starea (HdsMotorStare: 6 s, 15 s cu indemnul de cablu);
		- LINISTIT: din clipa in care starea nu mai e acea oprire (reluarea comenzii de la oprire + 11,5 s, un zap, motorul
		  in repaus), panoul automat nu se mai arata la nicio mutare;
		- NORMAL din nou la o oprire cu semnal: sosirea notata de nucleu (hdsRotorArrived = 2) sau programul blocat dupa
		  oprire. A doua conteaza: pe tunerele care masoara curentul motorului (sec.cpp, oprirea dupa curent) orice
		  mutare buna se opreste cu semnul 1 si semnalul vine o clipa mai tarziu; la fel cand semnalul vine dupa timpul
		  maxim. Altfel un motor bun ar fi ramas linistit pana la repornire.
		Starea se urmeaza si cand panoul nu se vede (alt ecran in fata, EXIT). Rotirea antenei si pagina web arata tot."""
		oprire_fara_semnal = bool(stare.get("a_ajuns") and stare.get("fara_semnal_la_sosire"))
		cu_semnal = stare.get("sosire") == "semnal" or bool(stare.get("semnal_stiut") and stare.get("semnal_prins"))
		if stare.get("a_ajuns") and cu_semnal:
			self._fara_semnal = NORMAL
		elif self._fara_semnal == NORMAL and oprire_fara_semnal:
			self._fara_semnal = MESAJ
		elif self._fara_semnal == MESAJ and not oprire_fara_semnal:
			self._fara_semnal = LINISTIT

	# ------------------------------------------------------------------ bataia ceasului

	def _bate(self):
		if not self._pornit:
			return
		urmatoarea = MS_IN_ASTEPTARE
		try:
			urmatoarea = self._bataie()
		except Exception as e:
			# o greseala aici lasa inainte panoul inghetat pe ecran pentru totdeauna (ceasul nu mai pornea)
			print("[HdsDishMotor] panoul automat: %r" % (e,))
			try:
				self._ascunde()
			except Exception as e2:
				print("[HdsDishMotor] panoul automat nu s-a ascuns: %r" % (e2,))
		self._ceas.start(urmatoarea, True)

	def _bataie(self):
		"""o bataie a panoului automat; intoarce peste cate milisecunde vine urmatoarea"""
		if panouAutomatAscuns():
			# Rotirea antenei sau Gasire semnal e deschis si arata el miscarea (si citeste starea, deci si invata):
			# panoul automat sta ascuns
			self._ascunde()
			return MS_IN_ASTEPTARE
		if _repausSigur():
			# PRF0212C: motorul in repaus de mult, comenzile libere: stareMotor() ar da starea de repaus (activ False,
			# fara sosire, fara semnal stiut). Aceleasi urmari ca ea, fara textele si restul starii la fiecare secunda:
			# mesajul dupa o oprire fara semnal trece in LINISTIT, EXIT-ul omului se uita, panoul sta ascuns.
			if self._fara_semnal == MESAJ:
				self._fara_semnal = LINISTIT
			self._inchis_de_om = False
			self._ascunde()
			return MS_IN_ASTEPTARE
		stare = stareMotor()
		# intai starile (si cu panoul nevazut), abia apoi portile vizibilitatii
		self._urmeazaFaraSemnal(stare)
		if not stare["activ"]:
			# motorul sta: EXIT-ul omului s-a terminat odata cu mutarea
			self._inchis_de_om = False
		# `showdish` oprit: starea s-a citit numai ca sa se invete viteza; nimic pe ecran
		# `tacut` (MOT1): tinta e ultima pozitie prinsa cu semnal, deci o mutare de siguranta; panoul nu apare (nici peste
		# ecranul de pornire); o mutare terminata fara semnal arata mesajul obisnuit
		if not (self._panouPornit and stare["activ"] and self._in_fata) or self._inchis_de_om or \
				self._fara_semnal == LINISTIT or (self.AUTOMAT and stare.get("tacut")):
			self._ascunde()
			return MS_IN_ASTEPTARE
		self._arata()
		self._scrie(stare)
		self._deseneaza(stare)
		return MS_IN_ALUNECARE if stare.get("alunecare") else MS_IN_MISCARE

	# ------------------------------------------------------------------ textele

	def _pune(self, nume, text):
		"""scrie in eticheta numai daca s-a schimbat ceva: altfel enigma2 reaseaza degeaba textul"""
		if self._texte.get(nume) != text:
			self._texte[nume] = text
			self[nume].setText(text)
			# bara temei arata titlul ferestrei, nu randul ei de stare
			if nume == "titlu" and text:
				self.setTitle(text)

	def _scrie(self, stare):
		self._pune("titlu", stare["stare_text"])

		if stare.get("plecare_nestiuta"):
			# MOT1: fara "De la / necunoscut"; plecarea estimata (ultima pozitie prinsa cu semnal), cand e
			if stare.get("plecare_estimata_grade") is not None:
				self._pune("plecare", "%s\n%s" % (_("De la (estimat)"), gradeText(stare["plecare_estimata_grade"])))
			else:
				self._pune("plecare", "")
		else:
			plecare = gradeText(stare["de_la_grade"])
			if stare["de_la_nume"]:
				plecare = "%s\n%s" % (plecare, stare["de_la_nume"])
			self._pune("plecare", "%s\n%s" % (_("De la"), plecare))

		tinta = gradeText(stare["la_grade"])
		if stare["la_nume"]:
			tinta = "%s\n%s" % (tinta, stare["la_nume"])
		self._pune("tinta", "%s\n%s" % (_("Pana la"), tinta))

		if stare.get("curent_text"):
			# dupa o miscare manuala nici plecarea, nici tinta nu mai spun unde e antena (revizia m2)
			self._pune("curent", stare["curent_text"])
		elif stare["pozitie_grade"] is None and stare.get("pozitie_estimata_grade") is not None:
			self._pune("curent", "%s\n%s" % (_("Acum (estimat)"), gradeText(stare["pozitie_estimata_grade"])))
		elif stare["pozitie_grade"] is None and stare.get("plecare_nestiuta"):
			# randul de jos spune deja ca pozitia de dinainte nu e cunoscuta
			self._pune("curent", "")
		elif stare["pozitie_grade"] is None:
			self._pune("curent", _("Pozitia de plecare nu e cunoscuta"))
		else:
			self._pune("curent", "%s\n%s" % (_("Acum (estimat)"), gradeText(stare["pozitie_grade"])))

		if stare.get("ramas_text") and not stare.get("manual"):
			# plecarea nestiuta sau timpul maxim trecut fara semnal (Components/HdsMotorStare._faptele):
			# numai ce se stie, acelasi rand ca in pagina web
			self._pune("ramas", stare["ramas_text"])
		elif stare["a_ajuns"]:
			# `manual` = miscarea a terminat-o o comanda (pas, oprire, plafon), nu sosirea vazuta de nucleu: tinta nu e
			# locul unde a ramas antena
			if stare["la_grade"] is not None and not stare.get("manual"):
				self._pune("ramas", _("Drumul s-a terminat la %s") % gradeText(stare["la_grade"]))
			else:
				self._pune("ramas", _("Motorul s-a oprit"))
		elif stare.get("oprire_automata_s") is not None and stare.get("manual"):
			self._pune("ramas", _("Oprire singură în %s") % secundeText(stare["oprire_automata_s"]))
		elif stare["grade_ramase"] is None:
			self._pune("ramas", _("Motorul merge, timpul nu se poate estima"))
		elif stare.get("intarziat") or stare["secunde_ramase"] is None:
			# timpul prezis a trecut: antena e aproape, nucleul asteapta semnalul pe tinta; nici „0 s”, nici un timp inventat
			self._pune("ramas", _("Aproape gata, se așteaptă semnalul pe satelitul nou"))
		else:
			self._pune("ramas", _("Mai are de mers %s grade, aproximativ %s") % (
				HdsGrade.numar(stare["grade_ramase"], 1), secundeText(stare["secunde_ramase"])))

		bucati = []
		# octetii DiSEqC (E0 31 6E ...) numai in ecranul "Rotirea antenei" si in pagina web, nu pe panoul pus automat
		# peste program (MOT1)
		if stare["comanda_text"] and not self.AUTOMAT:
			bucati.append(_("comanda %s") % stare["comanda_text"])
		if stare["unghi_motor"] is not None:
			# unghiul motorului explicat: 0 = sudul locului, cu semn spre est sau spre vest
			unghi = HdsGrade.numar(abs(stare["unghi_motor"]), 1)
			if stare["unghi_motor"] >= 0:
				bucati.append(_("antena la %s° spre est de sud") % unghi)
			else:
				bucati.append(_("antena la %s° spre vest de sud") % unghi)
		if stare["grade_total"] is not None:
			if stare.get("unghi_real"):
				# gradele de motor (unghiul orar USALS), nu diferenta pozitiilor orbitale
				bucati.append(_("rotire %s grade") % HdsGrade.numar(stare["grade_total"], 1))
			else:
				bucati.append(_("drum total %s grade") % HdsGrade.numar(stare["grade_total"], 1))
		bucati.append(_("tuner %d") % (stare["slot"] + 1))
		self._pune("detaliu", "   |   ".join(bucati))
		# randul de jos: viteza si, cand incape, ultimul semnal prins pe pozitia tinta (Components/HdsIstoricSemnal.py)
		viteza = stare.get("viteza_text") or ""
		istoric = istoricTinta(stare)
		if istoric and len(viteza) + len(istoric) <= 90:
			viteza = "%s   |   %s" % (viteza, istoric) if viteza else istoric
		self._pune("viteza", viteza)
		self._reaseaza()

	# ------------------------------------------------------------------ asezarea (MTC0312A)

	def _bazaAsezarii(self):
		"""dupa aplicarea skinului (si a Marimii textului): geometria temei, de la care panoul numai creste"""
		self._asezare_pusa = None
		try:
			cutii, etichete = {}, {}
			elemente = [r.instance for r in self.renderer] + [w.instance for w in self.additionalWidgets]
			elemente += [v.instance for v in self.values() if getattr(v, "instance", None) is not None]
			for w in elemente:
				if w is None or id(w) in cutii:
					continue
				p, s = w.position(), w.size()
				cutii[id(w)] = (w, (p.x(), p.y(), s.width(), s.height()))
			for r in self.renderer:
				for nume in ETICHETE_CARE_CRESC + (() if self.AUTOMAT else
						("comenzi_stare", "limite", "limite_oprite", "mesaj", "semnal", "ajutor",
						 "key_red", "key_green", "key_yellow", "key_blue")):
					if self.get(nume) is not None and getattr(r, "source", None) is self[nume] and r.instance is not None:
						etichete[id(r.instance)] = (nume, pasRand(r.instance, self[nume].getText()))
			p, s = self.instance.position(), self.instance.size()
			self._asezare_baza = ((p.x(), p.y(), s.width(), s.height()), cutii, etichete,
				getDesktop(0).size().height())
		except Exception as e:
			print("[HdsDishMotor] asezarea temei nu s-a citit: %r" % (e,))
			self._asezare_baza = None
		self._reaseaza()

	def _reaseaza(self):
		"""panoul creste in jos cat cer textele etichetelor (trei randuri cu numele satelitului, Marimea textului) si
		revine la geometria temei cand textele incap; se misca numai cand se schimba ceva"""
		baza = self._asezare_baza
		if baza is None:
			return
		panou, cutii, etichete, inaltime_ecran = baza
		try:
			cerute = {}
			for k, (nume, pas) in etichete.items():
				cerute[k] = inaltimeRanduri(cutii[k][0].calculateSize().height(), pas) if self[nume].getText() else 0
			nou_panou, noi, _total = asezareCrescuta(panou, dict((k, v[1]) for k, v in cutii.items()), cerute)
			desen = None
			if not self.AUTOMAT:
				for r in self.renderer:
					if getattr(r, "source", None) is self["canvas"] and r.instance is not None:
						desen = id(r.instance)
						break
				nou_panou, noi = incapeCuDesen(nou_panou, noi, desen, inaltime_ecran - 2 * MARGINE_ECRAN)
				if desen in noi:
					self._factor = float(noi[desen][3]) / PANZA_I
			x, y, l, h = nou_panou
			if y + h > inaltime_ecran - MARGINE_ECRAN:
				y = max(MARGINE_ECRAN, inaltime_ecran - MARGINE_ECRAN - h)
			semn = ((x, y, l, h), tuple(sorted(noi.items())))
			if semn == self._asezare_pusa:
				return
			self._asezare_pusa = semn
			for k, (cx, cy, cl, ch) in noi.items():
				w = cutii[k][0]
				w.move(ePoint(cx, cy))
				w.resize(eSize(cl, ch))
				if k == desen and getattr(self, "_panza_size", None) != (cl, ch):
					# setSize replaces the backing pixmap. Paint only after the final layout.
					w.setSize(eSize(cl, ch))
					self._panza_size = (cl, ch)
					self._cheie = None
			self.instance.resize(eSize(l, h))
			self.instance.move(ePoint(x, y))
		except Exception as e:
			print("[HdsDishMotor] asezarea panoului: %r" % (e,))

	# ------------------------------------------------------------------ desenul

	def _s(self, valoare):
		"""coordonata de asezare (latime 1280) -> coordonata reala pe panza scalata de skin"""
		return int(round(valoare * self._factor))

	def _deseneaza(self, stare):
		"""Panza se redeseneaza intreaga la fiecare cadru: `CanvasSource.clear()` porneste o secventa noua, iar
		randarea (Renderer/Canvas.py) reia lista de la capat. Formele sunt netezite (deseneazaRotirea de mai sus), vreo
		25 pe cadru, desenate in C++ pe firul gRC; timpii au fost masurati in emulator.
		O stergere partiala nu se poate: zona maturata de antena si de raza e un sector de cerc."""
		panza = self["canvas"]
		de_la, la = stare["de_la_grade"], stare["la_grade"]
		acum = stare["pozitie_grade"]
		if la is None:
			# tinta nu se stie (pas, miscare fara oprire, pozitie memorata fara satelit legat): pana acum panza ramanea
			# cu arcul miscarii de dinainte; acum arata numai directia, daca se stie
			self._deseneazaFaraTinta(panza, stare)
			return
		procent = stare["procent"]
		if de_la is None and acum is None and stare.get("plecare_estimata_grade") is not None and \
				stare.get("pozitie_estimata_grade") is not None:
			# plecarea nestiuta, dar estimata din ultima pozitie prinsa cu semnal (MOT1): antena se misca pe arc dupa
			# viteza motorului, ca la o mutare stiuta
			de_la, acum = stare["plecare_estimata_grade"], stare["pozitie_estimata_grade"]
		if procent < 0 and stare.get("procent_estimat", -1) >= 0:
			# bara estimata (din drumul estimat sau, fara plecare, din timp)
			procent = stare["procent_estimat"]
		plecare = de_la is not None
		if de_la is None:
			de_la = la
		# A target alone does not establish a current direction.
		fara_antena = acum is None
		if acum is None:
			acum = de_la

		din_spate, sud = desenDinSpate()
		bolta = self._bolta(stare, de_la, la, acum)
		panza.clear()
		panza.fill(0, 0, self._s(PANZA_L), self._s(PANZA_I), FOND)
		deseneazaRotirea(panza, self._factor, de_la, la, acum, procent, stare["a_ajuns"],
			stare["secunde_trecute"], sateliti=self._satelitiPeArc(stare), antena=not fara_antena, plecare=plecare,
			sosit=bool(stare["a_ajuns"]) and not stare.get("manual") and not stare.get("fara_semnal_la_sosire"),
			eticheta=self._eticheta if self._font is not None else None, din_spate=din_spate, sud=sud, bolta=bolta)
		panza.flush()

	def _deseneazaFaraTinta(self, panza, stare):
		panza.clear()
		panza.fill(0, 0, self._s(PANZA_L), self._s(PANZA_I), FOND)
		deseneazaFaraTinta(panza, self._factor, stare.get("directie"), stare["procent"], stare["a_ajuns"],
			stare["secunde_trecute"], din_spate=desenDinSpate()[0])
		panza.flush()

	def _eticheta(self, x, y, latime, inaltime, culoare, text, aliniere):
		"""gradele de langa un punct de pe bolta. Fondul dat textului e fondul panzei: textul se netezeste spre el si nu
		umple nimic in jur (eTextPara::blit scrie numai pixelii literelor). Cu textul marit caseta creste cat fontul: spre
		partea in care se intinde eticheta (dupa aliniere) si la fel in sus si in jos, fara sa iasa din panza."""
		orizontal = {"stanga": RT_HALIGN_LEFT, "dreapta": RT_HALIGN_RIGHT}.get(aliniere, RT_HALIGN_CENTER)
		l2, i2 = MT.inaltimeCod(int(round(latime))), MT.inaltimeCod(int(round(inaltime)))
		if (l2, i2) != (int(round(latime)), int(round(inaltime))):
			if aliniere == "dreapta":
				x -= l2 - latime
			elif aliniere != "stanga":
				x -= (l2 - latime) / 2.0
			y -= (i2 - inaltime) / 2.0
			x = min(max(0.0, x), float(max(0, self._s(PANZA_L) - l2)))
			y = min(max(0.0, y), float(max(0, self._s(PANZA_I) - i2)))
			latime, inaltime = l2, i2
		self["canvas"].writeText(int(round(x)), int(round(y)), int(round(latime)), int(round(inaltime)), culoare, FOND,
			self._font, text, orizontal | RT_VALIGN_CENTER)

	def _bolta(self, stare, de_la, la, acum):
		"""bolta intreaga pentru deseneazaRotirea (locul stabilit), sau None: geometria (HdsMotorStare.boltaVizibila) si
		satelitii cu canale se iau o data pe miscare, unghiurile plecarii, tintei si pozitiei la fiecare cadru"""
		# elevatia minima a desenului (setarea, 0.7.7) intra in cheie: schimbata, capetele se socotesc din nou.
		# Si satelitii cu canale (HdsMotorStare.pozitiiCuCanale, lamedb citit de lucratorul lui, nu pe firul interfetei):
		# cand vine lista sau se schimba, bolta se reface la cadrul urmator, fara asteptare (FSD0412A, MPC0412A).
		cu_canale = pozitiiCuCanale()
		cheie = (stare["slot"], stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1), elevatieDesen(),
			cu_canale)
		if getattr(self, "_bolta_cheie", None) != cheie:
			self._bolta_cheie = cheie
			b = boltaVizibila(stare["slot"])
			self._bolta_baza = None
			if b is not None:
				sateliti = []
				for orbital, grade in satelitiPeArc(stare["slot"]):
					if orbital in cu_canale and orbital not in (stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1)):
						unghi, afara = unghiPeBolta(grade, b)
						if unghi is not None:
							sateliti.append((unghi, afara))
				self._bolta_baza = (b, sateliti)
		if self._bolta_baza is None:
			return None
		b, sateliti = self._bolta_baza
		unghiuri = [unghiPeBolta(grade, b)[0] for grade in (de_la, la, acum)]
		if None in unghiuri:
			return None
		return {"a": b["a"], "de_la": unghiuri[0], "la": unghiuri[1], "acum": unghiuri[2], "sateliti": sateliti,
			"capete": (gradeScurt(b["grade_vest"]), gradeScurt(b["grade_est"])), "sud": gradeScurt(b["sud"]),
			"limite": (b["limita_vest"], b["limita_est"])}

	def _satelitiPeArc(self, stare):
		"""gradele celorlalti sateliti din lista tunerului (fara plecare si tinta). Lista se ia o data pe miscare, nu de
		doua ori pe secunda."""
		cheie = (stare["slot"], stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1))
		if self._sateliti_cheie != cheie:
			self._sateliti_cheie = cheie
			self._sateliti = [grade for orbital, grade in satelitiPeArc(stare["slot"])
				if orbital not in (stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1))]
		return self._sateliti


# eliberarea si tinerea sagetilor ajung si ele la hartile de taste (keymap.xml:616-624); dialogurile obisnuite nu le
# au, deci enigma2 scria „unknown action" in jurnal la fiecare Jos dintr-o lista. Ale noastre nu fac nimic cu ele.
TASTE_FARA_EFECT = ("leftUp", "rightUp", "upUp", "downUp", "leftRepeated", "rightRepeated", "upRepeated", "downRepeated")


def _fara_efect():
	pass


def _linisteste(ecran):
	harta = ecran.get("actions")
	if harta is not None:
		for nume in TASTE_FARA_EFECT:
			harta.actions.setdefault(nume, _fara_efect)


class HdsMotorAlegere(ChoiceBox):
	"""lista (sateliti, pozitii memorate, limite, tunere): ChoiceBox-ul imaginii, fara scurtaturi pe culori"""

	def __init__(self, session, **k):
		ChoiceBox.__init__(self, session, **k)
		self.skinName = ["ChoiceBox"]
		_linisteste(self)


class HdsMotorActiuni(HdsMotorAlegere):
	"""Fit keyless rows to the actual list height, including scaled 720p skins."""

	def __init__(self, session, **options):
		HdsMotorAlegere.__init__(self, session, **options)
		self.onLayoutFinish.append(self._fitRows)

	def _fitRows(self):
		menu = self["list"]
		height = menu.instance.getItemHeight()
		width = menu.instance.size().width()
		if height <= 0 or width <= 0:
			return
		from enigma import gFont
		menu.l.setFont(0, gFont(_fontHds("Regular"), max(1, round(height * .58))))
		for row in self.list:
			label = row[1]
			row[1] = (label[0], height // 3, 0, width - height, height) + label[5:]
		menu.setList(self.list)


class HdsMotorLimite(ChoiceBox):
	"""Fereastra „Limite”: comenzile, cu ce stie receptorul despre limite deasupra (ultima comanda trimisa) si
	dedesubt (cand s-a pus limita de est si cea de vest), in locul „description” al ChoiceBox-ului din skin."""

	def __init__(self, session, descriere="", **k):
		ChoiceBox.__init__(self, session, **k)
		self.skinName = ["ChoiceBox"]
		self["description"] = Label(descriere)
		self.setTitle(_("Limite"))
		self._titluLimite = k.get("title", "")
		self.onLayoutFinish.append(self._unRand)
		_linisteste(self)

	def _unRand(self):
		"""textul de sus pe un singur rand: cand nu incape, deruleaza (in caseta de doua randuri a skinului o stare lunga
		se rupea pe trei randuri si se taia, mai ales cu textul marit)"""
		try:
			self["text"].instance.setNoWrap(1)
			self["text"].setText("")
			self["text"].setText(self._titluLimite)
		except Exception as e:
			print("[HdsDishMotor] textul limitelor pe un rand: %r" % (e,))


class HdsMotorNumar(InputBox):
	"""numarul pozitiei memorate: InputBox-ul imaginii"""

	def __init__(self, session, **k):
		InputBox.__init__(self, session, **k)
		self.skinName = ["InputBox"]
		_linisteste(self)


class HdsMotorIntrebare(MessageBox):
	"""Pana la ANT0712A, intrebarea dinaintea comenzilor care suprascriu ceva in motor (memorare, limite). Cererea:
	"Pe receptor nu mișcă nicio antenă fără un «Da». Mișcă ce vrei": comenzile pleaca direct, iar
	ecranul nu o mai deschide. Clasa ramane pentru extensiile sau skinurile care o cer dupa nume."""

	def __init__(self, session, text):
		MessageBox.__init__(self, session, text, type=MessageBox.TYPE_YESNO, default=False)
		self.skinName = ["MessageBox"]
		_linisteste(self)

	def alwaysOK(self):
		pass


class HdsDishMotorEcran(HdsDishMotor):
	"""Acelasi panou, deschis de utilizator din meniu („Rotirea antenei"), plus comenzile motorului intr-o banda sub el.
	Ramane pe ecran si cand motorul sta. Toate comenzile trec prin Components/HdsMotorComenzi.py (acelasi loc ca pagina
	web); ecranul doar le cheama si arata ce spun. Tunerul se ia abia la prima comanda (cine deschide ecranul doar ca
	sa vada rotirea nu isi pierde programul) si se da inapoi la iesire, cu programul pus la loc."""
	skinName = ["HdsDishMotorEcran", "HdsDishMotor"]
	# ecranul cerut din meniu: fara harta EXIT a panoului automat (EXIT e cancel din harta actiuni, care il inchide)
	AUTOMAT = False
	# POWER pe telecomanda: standby-ul e primit (mytest.py cere ALLOW_SUSPEND), iar standby-ul opreste
	# motorul, porneste limitele si da tunerul inapoi (revizia m3); fara asta POWER nu facea nimic cat e deschis ecranul
	ALLOW_SUSPEND = Screen.SUSPEND_STOPS

	SKIN = """
	<screen name="HdsDishMotorEcran" flags="wfNoBorder" position="center,center" size="900,694" zPosition="100" backgroundColor="#101820" title="Rotirea antenei">
		<eLabel position="0,0" size="900,694" backgroundColor="#0b1219" zPosition="-2" />
		<eLabel position="0,0" size="900,3" backgroundColor="#38b6ff" zPosition="-1" />
		<widget source="titlu" render="Label" position="20,14" size="860,40" font="Regular;30" foregroundColor="#ffffff" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="canvas" render="Canvas" position="20,60" size="860,250" />
		<widget source="plecare" render="Label" position="20,318" size="280,64" font="Regular;22" foregroundColor="#b99cff" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" />
		<widget source="curent" render="Label" position="310,318" size="280,64" font="Regular;22" foregroundColor="#38b6ff" backgroundColor="#0b1219" transparent="1" halign="center" valign="top" />
		<widget source="tinta" render="Label" position="600,318" size="280,64" font="Regular;22" foregroundColor="#ffc250" backgroundColor="#0b1219" transparent="1" halign="right" valign="top" />
		<widget source="ramas" render="Label" position="20,388" size="860,30" font="Regular;24" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="detaliu" render="Label" position="20,420" size="860,26" font="Regular;16" foregroundColor="#6f8ba3" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="viteza" render="Label" position="20,446" size="860,26" font="Regular;18" foregroundColor="#8fb3cc" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<eLabel position="20,476" size="860,2" backgroundColor="#1b2836" />
		<widget source="comenzi_stare" render="Label" position="20,486" size="420,28" font="Regular;21" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget source="limite" render="Label" position="450,486" size="430,28" font="Regular;21" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="right" valign="center" noWrap="1" />
		<widget source="limite_oprite" render="Label" position="20,486" size="860,28" font="Regular;21" foregroundColor="#ff6b6b" backgroundColor="#0b1219" transparent="1" halign="right" valign="center" noWrap="1" />
		<widget source="mesaj" render="Label" position="20,516" size="860,52" font="Regular;21" foregroundColor="#ffc250" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" />
		<widget source="semnal" render="Label" position="20,570" size="860,28" font="Regular;21" foregroundColor="#4ad991" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget source="ajutor" render="Label" position="20,600" size="860,56" font="Regular;17" foregroundColor="#6f8ba3" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" noWrap="1" />
		<widget name="bara_rosu" position="20,664" size="6,22" backgroundColor="#e53935" />
		<widget source="key_red" render="Label" position="32,661" size="200,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget name="bara_verde" position="240,664" size="6,22" backgroundColor="#43a047" />
		<widget source="key_green" render="Label" position="252,661" size="200,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget source="key_yellow" render="Label" position="472,661" size="200,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget name="bara_galben" position="460,664" size="6,22" backgroundColor="#fdd835" />
		<widget name="bara_albastru" position="680,664" size="6,22" backgroundColor="#1e88e5" />
		<widget source="key_blue" render="Label" position="692,661" size="188,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
	</screen>
	"""

	@staticmethod
	def skinMarit(skin, procent):
		"""Skinul ecranului la marimea textului `procent` (config.osd.fontscale; skin.py mareste fontul, nu si caseta):
		mesajul (refuzul unei comenzi, "nu are niciun tuner") are loc de doua randuri intregi, iar ce e sub el si
		fereastra coboara cu diferenta. Caseta de 52 px (la 1280) tinea un rand si o bucata: de la 105 % al doilea rand se
		taia. La 100 % (si sub) skinul ramane cel de dinainte."""
		k = max(100, int(procent))
		if k <= 100:
			return skin
		e = 52 * k * k // 10000 - 52 + 8
		# ecranul (694 la latimea de asezare 1280) nu iese din cele 720 de randuri ale ecranului: cu ajutorul pe doua randuri
		# (MOT0612A) la 130 % ar fi ajuns la 737 si tastele colorate cadeau sub marginea televizorului (captura din emulator);
		# 16 ajung pentru doua randuri intregi ale mesajului la 130 %, iar 10 raman pentru literele mai inalte ale tastelor
		e = min(e, 720 - 694 - 10)

		def muta(m):
			x, y = int(m.group(1)), int(m.group(2))
			return 'position="%d,%d"' % (x, y + e if y >= 570 else y)
		skin = re.sub(r'position="(\d+),(\d+)"', muta, skin)
		skin = skin.replace('size="900,694"', 'size="900,%d"' % (694 + e))
		return skin.replace('position="20,516" size="860,52"', 'position="20,516" size="860,%d"' % (52 + e))

	def __init__(self, session):
		try:
			import skin
			self.SKIN = self.skinMarit(HdsDishMotorEcran.SKIN, skin.getFontScalePercent())
		except Exception:
			pass
		HdsDishMotor.__init__(self, session)
		for nume in ("comenzi_stare", "limite", "limite_oprite", "mesaj", "semnal", "ajutor", "key_red", "key_green",
				"key_yellow", "key_blue"):
			self[nume] = StaticText("")
		for nume in BARE:
			self[nume] = Label("")
		self._bare_vazute = None
		self.setTitle(_("Rotirea antenei"))
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions", "NumberActions"], {
			"cancel": self.iesire,
			"ok": self._okMotor,
			"red": self.oprire,
			"left": lambda: self._comanda(lambda c: c.pas(False, "ecran")),
			"right": lambda: self._comanda(lambda c: c.pas(True, "ecran")),
			"up": lambda: self._marime(+1),
			"down": lambda: self._marime(-1),
			"4": lambda: self._comanda(lambda c: c.continuu(False, "ecran")),
			"6": lambda: self._comanda(lambda c: c.continuu(True, "ecran")),
			"green": self.satelit,
			"yellow": self.pozitii,
			"blue": self.limite,
			# eliberarea si tinerea sagetilor ajung si ele la harta (keymap.xml:616-624): nu fac nimic, altfel jurnalul
			# ar scrie „unknown action" la fiecare apasare. Tinerea nu repeta pasul: fiecare pas e o apasare.
			"leftUp": self._nimic, "rightUp": self._nimic, "upUp": self._nimic, "downUp": self._nimic,
			"leftRepeated": self._nimic, "rightRepeated": self._nimic, "upRepeated": self._nimic, "downRepeated": self._nimic,
			# NumberActions trimite toate cifrele (keymap.xml:307-318); 0 = pozitia 0 a motorului, 2 = satelitul pe care se
			# masoara semnalul (antena nu se misca), 4/6 = miscarea fara oprire (cererea AS535, 06.12.2026: omul care si-a
			# pierdut satelitul il cauta de aici), 5 = reglajul fin automat (cererea de pe forum 829: receptorul cauta
			# singur, cu pasi mici, varful semnalului; a doua apasare il opreste). Celelalte nu fac nimic, ca jurnalul sa
			# nu scrie „unknown action NumberActions/N" la fiecare apasare
			"0": self.laZero,
			"2": self.masoaraPe,
			"3": self.transponder,
			"5": self.reglajFin,
			"1": self._nimic,
			"7": self._nimic, "8": self._nimic, "9": self._nimic,
		}, -1)
		panou_automat_oprit("ecran", True)
		# Paint synchronously after layout, before the first visible frame.
		self.onShown.append(self._bate)
		self._pornit = True

	# ------------------------------------------------------------------ comenzile

	def _comenzi(self):
		from Components.HdsMotorComenzi import comenzi
		return comenzi()

	def _arata(self, rezultat):
		"""Show the command result and refresh the panel immediately."""
		try:
			_ok, text = rezultat
		except (TypeError, ValueError):
			text = ""
		if text:
			self._comenzi()._spune(text)
		# A longer reply can resize the canvas. Paint in the same event.
		self._bate()

	def _comanda(self, functie):
		self._cuSlot(lambda: self._arata(functie(self._comenzi())))

	def _marime(self, delta):
		self._arata(self._comenzi().marimePas(delta))

	def _okMotor(self):
		"""Stop immediately, including while a command is being prepared."""
		c = self._comenzi()
		if c.seMisca() or c.ocupat() or c.reglajInCurs():
			self.oprire()
			return
		items = [
			(_("Mergi la satelit"), "green"),
			(_("Măsoară semnalul pe alt satelit"), "2"),
			(_("Transponder / frecvență"), "3"),
			(_("Poziții memorate"), "yellow"),
			(_("Limite"), "blue"),
			(_("Reglaj fin automat"), "5"),
			(_("Pas spre vest"), "left"), (_("Pas spre est"), "right"),
			(_("Pas mai mic"), "down"), (_("Pas mai mare"), "up"),
			(_("Mișcare spre vest"), "4"), (_("Mișcare spre est"), "6"),
			(_("Mergi la poziția 0 (referința motorului)"), "0"),
			(_("Ieșire"), "cancel")]
		self.session.openWithCallback(self._alegeComanda, HdsMotorActiuni,
			title=_("Rotirea antenei"), list=items, keys=[])

	def _alegeComanda(self, result):
		if result:
			self["actiuni"].actions[result[1]]()

	def hdsGestMouse(self, fel, x=None, y=None, **options):
		"""Use the live canvas bounds after layout. Leave the colour keys to the shared handler."""
		if fel in ("clic", "dublu") and x is not None and y is not None:
			for renderer in self.renderer:
				if getattr(renderer, "source", None) is self["canvas"] and renderer.instance is not None:
					widget = renderer.instance
					p, size = widget.getAbsolutePosition(), widget.size()
					if p.x() <= x < p.x() + size.width() and p.y() <= y < p.y() + size.height():
						self._okMotor()
						return {"facut": "buton", "nume": "key_ok"}
		return None

	def oprire(self):
		self._arata(self._comenzi().opreste("ecran"))

	def iesire(self):
		self.close()

	def _opresteInainteDeDialog(self):
		"""cat e deschis un dialog motorul sta: deschiderea lui trimite intai oprirea (proiectul B 2.2). Intoarce True
		daca a oprit ceva (atunci dialogul nu se mai deschide: tasta a fost oprirea)."""
		c = self._comenzi()
		if c.seMisca() or c.stare in ("trimite", "oprire", "eliberare") or c.reglajInCurs():
			self._arata(c.opreste("ecran"))
			return True
		return False

	def _poateComanda(self):
		c = self._comenzi()
		motiv = c.motivIndisponibil()
		if motiv:
			c._spune(motiv)
			self._bate()
			return False
		return True

	def _cuSlot(self, apoi):
		"""cand sunt mai multe tunere cu motor, primul lucru e alegerea lui (o data, cat tunerul nu e luat)"""
		from Components import HdsMotorTuner
		c = self._comenzi()
		tunere = HdsMotorTuner.tunereCuMotor()
		if len(tunere) < 2 or c.tuner is not None or getattr(self, "_slot_ales", False):
			apoi()
			return

		def ales(rezultat):
			if rezultat:
				c.alegeSlot(rezultat[1])
				self._slot_ales = True
				apoi()
		self.session.openWithCallback(ales, HdsMotorAlegere, title=_("Alege tunerul cu motor"),
			list=[(_("Tunerul %s") % nume, slot) for slot, nume in tunere], keys=[])

	def satelit(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		c = self._comenzi()
		refuz = c._refuzFaraLimite() or c._refuzLacat()
		if refuz:
			self._arata((False, refuz))
			return
		self._cuSlot(self._alegeSatelit)

	def _alegeLocul(self, mesaj, apoi):
		"""alegerea locului antenei (Screens/HdsLocul.py); `apoi()` numai daca locul s-a schimbat"""
		from Screens.HdsLocul import deschide
		deschide(self.session, lambda schimbat: apoi() if schimbat else None, mesaj=mesaj)

	def _alegeSatelit(self):
		from Components import HdsMotorTuner, HdsLocul
		c = self._comenzi()
		slot = c._slotAles()
		refuz = HdsMotorTuner.refuzFaraLoc(slot)
		if refuz:
			# fara locul antenei motorul USALS nu porneste: mesajul in banda si alegerea locului, apoi lista satelitilor
			self._arata((False, refuz))
			self._alegeLocul(refuz, self._alegeSatelit)
			return
		toti = HdsMotorTuner.sateliti(slot)
		if not toti:
			self._arata((False, _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")))
			return
		# numai satelitii pe care nucleul ii are: cei USALS sub orizont din locul antenei ar fi refuzati (d45ed988b;
		# asistenta 457322, 15.11.2026). Cand nu ramane niciunul, locul e probabil scris gresit: motivul in banda si lista
		# cu randul "Schimba locul antenei"
		sateliti = HdsMotorTuner.satelitiPrimiti(slot)
		if not sateliti:
			self._arata((False, HdsMotorTuner.refuzFaraLoc(slot, toti[0][0]) or
				_("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")))
		curent = c.orbitalCurent()
		lista, ales = [], 0
		for i, (orbital, nume) in enumerate(sateliti):
			lista.append(("%s   (%s)" % (nume, gradeText(_gradeDin(orbital))), orbital))
			if orbital == curent:
				ales = i
		titlu = _("Mergi la satelit")
		if HdsLocul.stabilit():
			# textul listei are loc pentru doua randuri in skin (ChoiceBox, 836 x 88)
			titlu = "%s\n%s" % (titlu, _("Locul antenei: %s") % HdsLocul.textLoc())
		# primul rand schimba locul antenei (acelasi pentru toate tunerele), restul sunt satelitii
		lista.insert(0, (_("Schimbă locul antenei"), "loc"))
		from Components.HdsMotorComenzi import unghiManualPermis
		if unghiManualPermis():
			lista.append((_("Manual motor angle"), "unghi"))
		self.session.openWithCallback(self._satelitAles, HdsMotorAlegere, title=titlu, list=lista, keys=[],
			selection=ales + 1 if sateliti else 0)

	def _satelitAles(self, rezultat):
		if rezultat and rezultat[1] == "unghi":
			self.session.openWithCallback(self._unghiScris, HdsMotorNumar,
				title=_("Enter a motor angle from -90 to 90 degrees (east +, west -)."), text="0.00")
			return
		if rezultat and rezultat[1] == "loc":
			self._alegeLocul(None, self._alegeSatelit)
			return
		if rezultat:
			self._arata(self._comenzi().laSatelit(rezultat[1], "ecran"))

	def _unghiScris(self, text):
		if text is not None:
			self._arata(self._comenzi().laUnghi(text, "ecran"))

	def laZero(self):
		"""tasta 0: motorul la pozitia 0 (referinta lui), ca randul din Pozitii memorate"""
		if not self._poateComanda():
			return
		self._comanda(lambda c: c.laReferinta("ecran"))

	def reglajFin(self):
		"""tasta 5: reglajul fin automat pe satelitul pe care se masoara semnalul (Components/HdsMotorReglajFin.py); cat
		merge, 5, OK, Rosu sau orice tasta de comanda il opresc"""
		c = self._comenzi()
		if not c.reglajInCurs() and not self._poateComanda():
			return
		self._comanda(lambda c: c.reglajFin("ecran"))

	def masoaraPe(self):
		"""tasta 2: satelitul pe care se masoara semnalul, fara sa se miste antena (dupa pozitia 0 sau dupa pasi omul vede
		daca a ajuns pe satelitul cautat)"""
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		self._cuSlot(self._alegeAscultat)

	def _alegeAscultat(self):
		c = self._comenzi()
		sateliti = c.satelitiAscultare()
		if not sateliti:
			self._arata((False, _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")))
			return
		curent = c.orbitalCurent()
		lista, ales = [], 0
		for i, (orbital, nume) in enumerate(sateliti):
			lista.append(("%s   (%s)" % (nume, gradeText(_gradeDin(orbital))), orbital))
			if orbital == curent:
				ales = i
		self.session.openWithCallback(self._ascultatAles, HdsMotorAlegere, title=_("Măsoară semnalul pe (antena nu se mișcă)"),
			list=lista, keys=[], selection=ales)

	def _ascultatAles(self, rezultat):
		if rezultat:
			self._arata(self._comenzi().asculta(rezultat[1], "ecran"))

	def transponder(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		self._cuSlot(self._dialogTransponder)

	def _dialogTransponder(self):
		from Components import HdsMotorTuner as T
		from Components.HdsMotorComenzi import transponderAscultare
		from Components.ConfigList import ConfigListScreen
		from Components.config import ConfigSelection, ConfigInteger, getConfigListEntry
		c = self._comenzi()
		orbital = c.orbitalCurent()
		if orbital is None:
			self._alegeAscultat()
			return
		slot = c._slotAles()
		lista = T.transpondereBune(orbital, slot)
		ref = c.referinta or (lista[0] if lista else {})
		ales = next((str(i) for i, t in enumerate(lista) if t == ref), "0" if lista else "manual")

		class HdsMotorTransponder(Screen, ConfigListScreen):
			skin = '''<screen name="HdsMotorTransponder" position="center,center" size="1100,650" title="Transponder / frecvență">
			<widget name="config" position="30,30" size="1040,480" font="Regular;28" itemHeight="48" scrollbarMode="showOnDemand" />
			<widget source="key_red" render="Label" position="30,570" size="450,45" font="Regular;28" />
			<widget source="key_green" render="Label" position="570,570" size="500,45" font="Regular;28" /></screen>'''

			def __init__(dialog, session):
				Screen.__init__(dialog, session)
				dialog.setTitle(_("Transponder / frecvență"))
				dialog.fields = {
					"tp": ConfigSelection([(str(i), T.transponderText(t)) for i, t in enumerate(lista)] + [("manual", _("Introducere manuală"))], ales),
					"frecventa": ConfigInteger(default=ref.get("frequency", 11000000) // 1000, limits=(1, 100000)),
					"sr": ConfigInteger(default=ref.get("symbol_rate", 27500000) // 1000, limits=(1, 100000)),
					"pol": ConfigSelection([(str(i), p) for i, p in enumerate("HVLR")], str(ref.get("polarisation", 0))),
					"sistem": ConfigSelection([("0", "DVB-S"), ("1", "DVB-S2")], str(ref.get("system", 0))),
					"mod": ConfigSelection([("1", "QPSK"), ("2", "8PSK")], str(ref.get("modulation", 1))),
				}
				labels = {"tp": _("Transponder / frecvență"), "frecventa": _("Frecvență (MHz)"), "sr": _("Rata de simbol (kSymb/s)"),
					"pol": _("Polarizare"), "sistem": _("Sistem"), "mod": _("Modulație")}
				ConfigListScreen.__init__(dialog, [getConfigListEntry(labels[k], v) for k, v in dialog.fields.items()], session=session)
				dialog["key_red"] = StaticText(_("Anulează"))
				dialog["key_green"] = StaticText(_("Măsoară semnalul"))
				dialog["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {"cancel": dialog.close, "red": dialog.close,
					"green": dialog.accepta}, -2)

			def accepta(dialog):
				values = {k: v.value for k, v in dialog.fields.items()}
				values.update(fec=0, rolloff=0, pilot=2)
				tp, mesaj = transponderAscultare(orbital, slot, values)
				if tp is None:
					dialog.session.open(MessageBox, mesaj, type=MessageBox.TYPE_ERROR)
				else:
					dialog.close(tp)

		self._tp_dialog = getattr(self, "_tp_dialog", 0) + 1
		generation = self._tp_dialog
		def gata(tp=None):
			if tp is not None and self._pornit and generation == self._tp_dialog and slot == c._slotAles():
				self._arata(c.asculta(orbital, "ecran", transponder=tp))
		self.session.openWithCallback(gata, HdsMotorTransponder)

	def pozitii(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		lista = [(_("Mergi la poziția memorată..."), "la"), (_("Memorează aici poziția..."), "memoreaza"),
			(_("Mergi la poziția 0 (referința motorului)"), "zero")]
		c = self._comenzi()
		if c.referinta is not None:
			# primul rand: pozitia gasita de om, memorata si legata de satelitul ascultat in Setari tuner (cererea AS535)
			from Components.HdsMotorComenzi import satelitText
			lista.insert(0, (_("Păstrează aici poziția pentru %s...") % satelitText(c.referinta["orbital_position"]), "pastreaza"))
			lista.append((_("Reperul 0, apoi %s") % satelitText(c.referinta["orbital_position"]),
				("reper", c.referinta["orbital_position"])))
		self._cuSlot(lambda: self.session.openWithCallback(self._pozitieAleasa, HdsMotorAlegere, title=_("Poziții memorate"),
			list=lista, keys=[]))

	def _pozitieAleasa(self, rezultat):
		if not rezultat:
			return
		if isinstance(rezultat[1], tuple) and rezultat[1][0] == "reper":
			self._arata(self._comenzi().reperApoiSatelit(rezultat[1][1], "ecran"))
			return
		if rezultat[1] == "zero":
			self._arata(self._comenzi().laReferinta("ecran"))
			return
		if rezultat[1] == "pastreaza":
			_orbital, propusa, motiv = self._comenzi().pastrarePropusa()
			if motiv:
				self._arata((False, motiv))
				return
			self.session.openWithCallback(self._numarPastrare, HdsMotorNumar,
				title=_("Numărul poziției (1-255)"), windowTitle=_("Poziții memorate"), text=str(propusa), type=Input.NUMBER)
			return
		self.session.openWithCallback(lambda text: self._numarPozitie(rezultat[1], text), HdsMotorNumar,
			title=_("Numărul poziției (1-255)"), windowTitle=_("Poziții memorate"), text="1", type=Input.NUMBER)

	def _numarPozitie(self, actiune, text):
		if text is None:
			return
		try:
			pozitie = int(text)
		except ValueError:
			pozitie = 0
		if not 1 <= pozitie <= 255:
			self._arata((False, _("Poziția trebuie să fie un număr între 1 și 255.")))
			return
		c = self._comenzi()
		if actiune == "la":
			self._arata(c.laPozitie(pozitie, "ecran"))
			return
		# ANT0712A (cererea): fara intrebare; numarul folosit de alt satelit se spune in mesajul de la sfarsit
		self._arata(c.memoreaza(pozitie, True, "ecran"))

	def _numarPastrare(self, text):
		if text is None:
			return
		try:
			pozitie = int(text)
		except ValueError:
			pozitie = 0
		if not 1 <= pozitie <= 255:
			self._arata((False, _("Poziția trebuie să fie un număr între 1 și 255.")))
			return
		c = self._comenzi()
		self._arata(c.pastreaza(pozitie, True, "ecran"))

	def limite(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		lista = [(_("Limita de est este aici"), "est"), (_("Limita de vest este aici"), "vest"),
			(_("Pornește limitele"), "pornite"), (_("Oprește limitele (periculos)"), "oprite")]
		# deasupra comenzilor, ce stie receptorul despre limite (motorul nu le raporteaza): ultima comanda trimisa si
		# cand s-a pus fiecare limita (Components/HdsMotorComenzi.limiteTexte, aceleasi texte ca in web)
		from Components import HdsMotorComenzi
		texte = HdsMotorComenzi.stareComenzi().get("limite_texte") or {}
		titlu = texte.get("stare") or _("Limite")
		descriere = "\n".join(t for t in (texte.get("est_scurt"), texte.get("vest_scurt")) if t)
		self._cuSlot(lambda: self.session.openWithCallback(self._limitaAleasa, HdsMotorLimite, title=titlu,
			list=lista, keys=[], descriere=descriere))

	def _limitaAleasa(self, rezultat):
		if not rezultat:
			return
		c = self._comenzi()
		actiune = rezultat[1]
		if actiune == "pornite":
			self._arata(c.limitePornite("ecran"))
		elif actiune == "est":
			self._arata(c.limitaEst(True, "ecran"))
		elif actiune == "vest":
			self._arata(c.limitaVest(True, "ecran"))
		elif actiune == "oprite":
			# avertismentul (opritorul, cablul) vine in mesajul de la sfarsit, iar banda ramane rosie cat sunt oprite
			self._arata(c.limiteOprite(True, "ecran"))

	# ------------------------------------------------------------------ banda de jos

	def _banda(self, stare=None):
		from Components import HdsMotorComenzi
		d = (stare or {}).get("comenzi") or HdsMotorComenzi.stareComenzi()
		c = self._comenzi()
		motiv = c.motivIndisponibil()
		bucati = []
		if motiv:
			# fara tuner cu motor banda spune motivul si atat; tastele de comanda nu fac nimic, EXIT inchide
			for nume in ("comenzi_stare", "limite", "limite_oprite", "semnal", "key_red", "key_green", "key_yellow", "key_blue"):
				self._pune(nume, "")
			self._arataBarele(False)
			self._pune("mesaj", motiv)
			self._pune("ajutor", _("EXIT: ieșire"))
			self._reaseaza()
			return
		self._arataBarele(True)
		# msgid propriu: „Oprire” e tradus peste tot ca oprirea receptorului („Shutdown”)
		self._pune("key_red", _("Oprește motorul"))
		self._pune("key_green", _("Mergi la satelit"))
		self._pune("key_yellow", _("Poziții memorate"))
		self._pune("key_blue", _("Limite"))
		if d.get("oprire_automata_s") is None:
			# inainte de prima comanda starea nu are tunerul: numele tunerelor cu motor, din setarile lor
			tuner = d.get("tuner") or ""
			if not tuner:
				try:
					from Components import HdsMotorTuner
					tuner = ", ".join(n for _s, n in HdsMotorTuner.tunereCuMotor())
				except Exception:
					tuner = ""
			if tuner:
				bucati.append(_("Tunerul %s are motor") % tuner)
		bucati.append(_("Pas: %d") % d["pas"])
		if d.get("oprire_automata_s") is not None:
			# cat merge motorul, locul numelui tunerului il ia oprirea automata (altfel randul se taie la „6 min 8 s")
			bucati.append(_("Oprire singură în %s") % secundeText(d["oprire_automata_s"]))
		self._pune("comenzi_stare", "   |   ".join(bucati))
		# starea limitelor: din comenzile date acum sau, pana la prima, din ultima comanda tinuta minte de receptor
		texte = d.get("limite_texte") or {}
		if d.get("limite_stare", d["limite"]) == "oprite":
			self._pune("limite", "")
			self._pune("limite_oprite", texte.get("scurt") or _("Limitele sunt oprite. Pornesc singure la ieșire."))
		else:
			self._pune("limite_oprite", "")
			self._pune("limite", texte.get("scurt") or (_("Limite: pornite") if d["limite"] == "pornite" else _("Limite: nu se știe")))
		mesaj = d.get("motiv") or ""
		vechime = d.get("motiv_de_acum_s")
		if mesaj and not d.get("eroare") and vechime is not None and vechime > MESAJ_S and d["stare"] != "misca_nucleu":
			mesaj = ""
		if d.get("reglaj_text") and not (d.get("eroare") and mesaj):
			# reglajul fin automat: progresul sau rezultatul, pana la comanda urmatoare (o eroare a motorului are intaietate)
			mesaj = d["reglaj_text"]
		if d.get("lacat_proba"):
			mesaj = _("Mod de probă: se pot trimite numai oprirea și pornirea limitelor.")
		self._pune("mesaj", mesaj)
		self._pune("semnal", self._textSemnal(d))
		# istoricul si varful dB pe acelasi rand, fara sa se acopere unul pe altul (TUR1212J, AS590)
		randuri = [t for t in ((d.get("semnal") or {}).get("istoric_text"), (d.get("semnal") or {}).get("varf_text")) if t]
		if randuri:
			self._pune("viteza", "   ".join(randuri))
		if c.seMisca() or c.ocupat() or c.reglajInCurs():
			keys = _("← Vest / Est →: un pas   Sus/Jos: mărimea pasului   4/6: mișcare fără oprire   OK: oprire   EXIT: ieșire")
		else:
			keys = _("← Vest / Est →: un pas   Sus/Jos: mărimea pasului   4/6: mișcare fără oprire   OK/clic: comenzi   EXIT: ieșire")
		self._pune("ajutor", "%s\n%s" % (keys,
			_("0: poziția 0 a motorului   2: semnalul pe alt satelit   5: reglaj fin automat")))
		self._reaseaza()

	def _arataBarele(self, da):
		if self._bare_vazute is not da:
			self._bare_vazute = da
			for nume in BARE:
				if da:
					self[nume].show()
				else:
					self[nume].hide()

	def _nimic(self):
		pass

	def _textSemnal(self, d):
		if not d.get("tuner_luat"):
			return _("La prima comandă programul se oprește; revine când ieși.")
		semnal = d.get("semnal")
		# pe scurt („7,0°V 11680 H"), ca pe acelasi rand sa incapa si SNR-ul si puterea (cererea AS535, 06.12.2026)
		loc = d.get("referinta_scurt") or ("%s  %s" % (d.get("referinta_satelit", ""), d.get("referinta", ""))).strip()
		if semnal is None:
			return ""
		if not semnal.get("citit"):
			return _("Semnalul nu se poate citi pe acest tuner.")
		if semnal.get("prins"):
			if semnal.get("calitate") is not None:
				text = _("Semnal pe %s: recepționat, calitate %d %%") % (loc, semnal["calitate"])
			else:
				text = _("Semnal pe %s: recepționat") % loc
		else:
			text = _("Semnal pe %s: fără semnal") % loc
		try:
			from Components.HdsMotorComenzi import semnalDetalii
			text += semnalDetalii(semnal)
		except ImportError:
			pass
		return text

	# ------------------------------------------------------------------ ceasul si inchiderea

	def _bate(self):
		if not self._pornit:
			return
		stare = stareMotor()
		from Components.HdsSemnalDetalii import enabled
		bare = enabled("hds_motor_bare_semnal")
		if stare["activ"]:
			self._scrie(stare)
			self._cheie = None
			self._ceas.start(MS_IN_ALUNECARE if stare.get("alunecare") else MS_IN_MISCARE, True)
		else:
			from Components.HdsMotorStare import desenRepaus
			desen = desenRepaus()
			self._pune("titlu", _("Rotirea antenei"))
			for nume in ("plecare", "curent", "tinta", "viteza"):
				self._pune(nume, "")
			self._pune("ramas", desen["sat_text"] or _("Poziția nu se știe"))
			self._pune("detaliu", _("3: alt transponder") if desen["slot"] is not None else "")
			self._ceas.start(MS_IN_ASTEPTARE, True)
		try:
			self._banda(stare)
		except Exception as e:
			print("[HdsMotor] banda ecranului: %r" % (e,))
		if bare:
			self._semnalMare((stare.get("comenzi") or {}).get("semnal"))
		elif stare["activ"]:
			self._deseneaza(stare)
		elif self._cheie is not desen:
			self._deseneazaRepaus(desen)
			self._cheie = desen

	def _deseneazaRepaus(self, desen):
		b = desen["bolta"]
		acum = b["acum"] if b["acum"] is not None else 0.0
		bolta = {"a": b["a"], "de_la": acum, "la": acum, "acum": acum,
			"sateliti": [(sat["unghi"], sat["afara"]) for sat in b["sateliti"]],
			"capete": (b.get("vest_scurt"), b.get("est_scurt")), "sud": b.get("sud_scurt"),
			"limite": (b["limita_vest"], b["limita_est"]),
			"etichete_limite": (b.get("limita_vest_scurt"), b.get("limita_est_scurt"))}
		panza = self["canvas"]
		panza.clear()
		l, h = getattr(self, "_panza_size", (self._s(PANZA_L), self._s(PANZA_I)))
		panza.fill(0, 0, l, h, FOND)
		poz = desen["pozitie_grade"]
		deseneazaRotirea(panza, self._factor, poz, poz, poz, 0, False, 0,
			antena=poz is not None, plecare=False, sosit=True, repaus=True, bolta=bolta,
			din_spate=desen["din_spate"], eticheta=self._eticheta if self._font is not None else None)
		panza.flush()

	def _semnalMare(self, semnal):
		"""Aceeasi citire ca banda motorului, fara un ioctl in plus pentru desen."""
		self._cheie = None
		panza = self["canvas"]
		panza.clear()
		panza.fill(0, 0, self._s(PANZA_L), self._s(PANZA_I), FOND)
		for y, cheie, text, culoare in ((10, "calitate", _("Calitate"), 0x4ad991),
				(130, "putere", _("Putere"), 0x38b6ff)):
			valoare = (semnal or {}).get(cheie)
			if not (semnal or {}).get("citit"):
				valoare = None
			valoare = max(0, min(100, int(valoare))) if valoare is not None else None
			sir = "%s: %s" % (text, "%d %%" % valoare if valoare is not None else "?")
			if self._font is not None:
				self._eticheta(self._s(20), self._s(y), self._s(820), self._s(45), culoare, sir, "stanga")
			panza.fill(self._s(20), self._s(y + 55), self._s(820), self._s(38), BARA_FOND)
			if valoare:
				panza.fill(self._s(20), self._s(y + 55), self._s(820 * valoare / 100.0), self._s(38), culoare)
		panza.flush()

	def _setareSchimbata(self, element):
		"""ecranul cerut din meniu nu asculta de `config.usage.showdish`: aceea priveste aparitia automata"""
		pass

	def _laInchidere(self):
		"""oprirea, limitele, uitarea pozitiei, tunerul si programul: lantul ramane in modulul comenzilor si se termina
		si dupa ce ecranul s-a inchis (nu atinge nimic din ecran)"""
		HdsDishMotor._laInchidere(self)
		panou_automat_oprit("ecran", False)
		try:
			self._comenzi().elibereaza("ecran")
		except Exception as e:
			print("[HdsMotor] iesirea din ecran: %r" % (e,))


BARE = ("bara_rosu", "bara_verde", "bara_galben", "bara_albastru")


def _gradeDin(orbital):
	from Components.DishMath import orbitalToDegrees
	return orbitalToDegrees(orbital)
