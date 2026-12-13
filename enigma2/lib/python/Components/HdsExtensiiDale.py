# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsExtensiiDale: Extensiile (fila Instalate din Screens/HdsExtensii.py si pagina web /extensions) ca dale, o grila de
# pictograme cu numele sub ele, ca dalele meniului principal (Components/HdsDale.py). Cerute de doi utilizatori (asistentele
# AS681 si AS829, decembrie 2026); Eduard 09.12.2026: meniul principal si Extensiile se aleg SEPARAT (lista sau dale),
# Extensiile fara alegere urmeaza meniul, iar pe ecranul Extensii un buton direct comuta si tine minte.
#
# Setarea config.usage.hds_extensii_aspect (Components/UsageConfig.py; Setari generale si /settings?id=usage):
#   "meniu" (din fabrica) = ca meniul principal (config.skin.layout_meniu): lista cat meniul e lista, dale cat e pe dale;
#   "lista" = lista, ca pana acum; "dale" = grila.
# Cine n-a schimbat nimic vede deci Extensiile ca pana acum (meniul e lista din fabrica).
#
# Aici stau partile fara ecran, ca televizorul si pagina web sa le foloseasca la fel si probele de pe PC sa le ia direct:
# aspectul efectiv, comutarea, randurile care devin dale si asezarea dalelor in lista. Modulul nu importa nimic din
# enigma2 la incarcare.

ASPECTE = ("meniu", "lista", "dale")
IMPLICIT = "meniu"
# filele care pot fi grila: Instalate (pluginurile de deschis). Disponibile are dosare care se deschid si se inchid, Din
# fisier si Surse sunt liste de lucru: raman liste.
FILE_GRILA = ("instalate",)
# randurile care nu devin dale: titlurile de sectiune ("Actualizări", "Instalate"); in grila starea sta pe insigna dalei
FARA_DALA = ("sectiune",)

# asezarea la 1920x1080 si 100 %: dale de cel putin LATIME_MINIMA px, cu SPATIU intre ele; in dala, de sus in jos:
# MARGINE_SUS, pictograma de INALTIME_ICOANA, SPATIU_NUME, numele pe cel mult doua randuri, MARGINE_JOS. Fondul dalei e
# imaginea dalelor meniului (576x256 = dala de 544x224 si STRALUCIRE px de jur imprejur), scalata la celula.
LATIME_MINIMA = 330
COLOANE_MAXIM = 4
RANDURI_MAXIM = 4
SPATIU = 8
MARGINE_SUS = 12
INALTIME_ICOANA = 72
SPATIU_NUME = 8
MARGINE_JOS = 10
MARGINE_LATERALA = 12
FOND_LATIME, FOND_INALTIME, STRALUCIRE = 576, 256, 16
# randul de text: 1,36 x marimea fontului (lib/gdi/font.cpp), ca in Components/HdsDale.py
RAND_TEXT = 1.36
FONT_NUME = 26
FONT_INSIGNA = 20
INALTIME_INSIGNA = 30


def _valoare(el, implicit=None):
	try:
		return el.value
	except Exception:
		return implicit


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config as c
	return c


def setarea(config=None):
	"""config.usage.hds_extensii_aspect, sau None cand nu exista (alta imagine, probele)."""
	try:
		return _config(config).usage.hds_extensii_aspect
	except Exception:
		return None


def aspectMeniu(config=None):
	"""Aspectul meniului principal: "dale" sau "lista"."""
	try:
		return "dale" if _config(config).skin.layout_meniu.value == "dale" else "lista"
	except Exception:
		return "lista"


def aspectEfectiv(valoare, meniu):
	"""Ce se vede: "lista" sau "dale". `valoare` = setarea Extensiilor, `meniu` = aspectul meniului principal."""
	if valoare in ("lista", "dale"):
		return valoare
	return "dale" if meniu == "dale" else "lista"


def aspect(config=None, meniu=None):
	"""Aspectul efectiv al Extensiilor din setari. `meniu` (optional) = aspectul meniului asa cum se vede (de pilda lista
	cand skinul ales nu are dale); altfel cel din setari."""
	return aspectEfectiv(_valoare(setarea(config), IMPLICIT), meniu if meniu is not None else aspectMeniu(config))


def seteaza(valoare, config=None, configfile=None):
	"""Scrie alegerea ("meniu", "lista" sau "dale") si o salveaza pe loc (ca tasta galbena a meniului: el.save si fisierul
	setarilor, in fundal unde se poate); False cand valoarea nu e buna."""
	el = setarea(config)
	if el is None or valoare not in ASPECTE:
		return False
	el.value = valoare
	el.save()
	try:
		if configfile is None:
			from Components.config import configfile
		getattr(configfile, "saveInBackground", configfile.save)()
	except Exception as e:
		print("[HdsExtensiiDale] setarile nu s-au scris in fisier: %s" % e)
	return True


def comuta(config=None, meniu=None, configfile=None):
	"""Butonul direct (tasta 0 pe ecranul Extensii, butonul din pagina web): din lista in dale si invers. Scrie alegerea
	explicita, ca sa ramana si dupa ce se schimba meniul. Intoarce aspectul nou."""
	nou = "lista" if aspect(config, meniu) == "dale" else "dale"
	seteaza(nou, config, configfile)
	return nou


def esteGrila(fila, aspect_):
	return aspect_ == "dale" and fila in FILE_GRILA


def randuriGrila(randuri):
	"""Randurile filei care devin dale (fara titlurile de sectiune), in aceeasi ordine."""
	return [r for r in randuri if not r or r[0] not in FARA_DALA]


def _par(v):
	v = int(round(v))
	return v - (v % 2)


def asezare(latime, inaltime, factor=1.0, procent=100):
	"""Asezarea grilei intr-o lista de `latime` x `inaltime` px. `factor` = latimea ecranului / 1920; `procent` = marimea
	textului (80-130). Intoarce dict: coloane, randuri, celula (l, h), spatiu, fondul (x, y, l, h), dala (x, y, l, h),
	icoana (x, y, l, h), nume (x, y, l, h, font, rand), insigna (y, h, font, dreapta). Coordonatele sunt in celula."""
	f = max(0.3, float(factor or 1.0))
	try:
		p = max(80, min(130, int(procent)))
	except (TypeError, ValueError):
		p = 100
	sp = max(2, int(round(SPATIU * f)))
	font_nume = max(10, int(round(FONT_NUME * f * p / 100.0)))
	font_insigna = max(9, int(round(FONT_INSIGNA * f * p / 100.0)))
	rand = int(round(font_nume * RAND_TEXT))
	icoana_h = max(24, int(round(INALTIME_ICOANA * f)))
	sus, jos = int(round(MARGINE_SUS * f)), int(round(MARGINE_JOS * f))
	minim_l = max(60, int(round(LATIME_MINIMA * f)))
	coloane = max(1, min(COLOANE_MAXIM, (int(latime) + sp) // (minim_l + sp)))
	celula_l = max(1, (int(latime) - (coloane - 1) * sp) // coloane)
	# stralucirea fondului, scalata cu latimea celulei; pe verticala cu aceeasi scara (dala nu se turteste)
	scara = celula_l / float(FOND_LATIME)
	st = max(2, int(round(STRALUCIRE * scara)))
	nevoie = 2 * st + sus + icoana_h + int(round(SPATIU_NUME * f)) + 2 * rand + jos
	randuri = max(1, min(RANDURI_MAXIM, (int(inaltime) + sp) // (nevoie + sp)))
	celula_h = max(1, (int(inaltime) - (randuri - 1) * sp) // randuri)
	# dala propriu-zisa (fara stralucire) si continutul ei, centrat pe verticala in ce ramane
	dala = (st, st, celula_l - 2 * st, celula_h - 2 * st)
	continut = sus + icoana_h + int(round(SPATIU_NUME * f)) + 2 * rand + jos
	y0 = st + max(0, (dala[3] - continut) // 2)
	lat = int(round(MARGINE_LATERALA * f))
	icoana = (st + lat, y0 + sus, max(1, dala[2] - 2 * lat), icoana_h)
	nume_y = icoana[1] + icoana_h + int(round(SPATIU_NUME * f))
	nume = (st + lat, nume_y, max(1, dala[2] - 2 * lat), max(rand, min(2 * rand, celula_h - st - nume_y)))
	ins_h = max(12, int(round(INALTIME_INSIGNA * f * p / 100.0)))
	return {
		"coloane": coloane, "randuri": randuri, "celula": (celula_l, celula_h), "spatiu": sp,
		"fond": (0, 0, celula_l, celula_h), "dala": dala, "icoana": icoana,
		"nume": nume + (font_nume, rand), "insigna": (st + int(round(8 * f)), ins_h, font_insigna, st + dala[2] - int(round(8 * f))),
		"stralucire": st,
	}


def latimeInsigna(text, font):
	"""Latimea pastilei unei insigne (fara masurare: litere medii + margini), ca in lista (Screens/HdsExtensii._rand)."""
	return int(len(text or "") * font * 0.56) + int(font * 1.4)


def numeDala(randuri, incape):
	"""(textul pe doua randuri, textul pe un rand pentru dala aleasa sau None). `randuri` = numele rupt (HdsDale.rupeNume),
	`incape` = intra in doua randuri. Pe dala nealeasa raman primele doua randuri, al doilea cu „…” cand mai era; pe cea
	aleasa, numele care nu incape se arata intreg pe un rand si deruleaza."""
	randuri = [r for r in (randuri or []) if r is not None] or [""]
	if incape and len(randuri) <= 2:
		return "\n".join(randuri), None
	doua = randuri[:2]
	doua[-1] = doua[-1].rstrip(" .") + "…"
	return "\n".join(doua), " ".join(randuri)
