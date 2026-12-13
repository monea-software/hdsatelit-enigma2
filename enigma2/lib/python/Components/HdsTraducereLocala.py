# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTraducereLocala - traducerea subtitrarilor TEXT pe receptor, fara internet (serviciul „Pe receptor” din
# Components/HdsTraducereSubtitrari.py, SUB0512A, 05.12.2026). Clientul procesului hds-traducator (pachetul cu acelasi
# nume, legat de CTranslate2 si sentencepiece; enigma2 vorbeste cu el numai prin socketul unix SOCKET, un rand JSON pe
# cerere): il porneste cand socketul lipseste, iar el iese singur dupa IESIRE_S fara cereri (un model tine ~130 MB).
#
# UNDE SE ARATA: numai pe receptoarele unde masuratoarea arata ca tine pasul: procesor ARM cu NEON (sau AArch64), cel
# putin NUCLEE_MINIM nuclee si MEMORIE_MINIMA_MB de memorie (masurat pe 05.12.2026: SF8008 / HiSilicon 3798MV200, 4 x
# Cortex-A53, ~2,2 s pe un rand englezesc tradus in romana; ZGEMMA H8.2H Plus, 2 x Cortex-A7 fara NEON, 60-200 s, deci
# acolo nu apare). potrivit() se citeste o data (/proc/cpuinfo, /proc/meminfo). Dupa instalarea modelului, o proba
# tacuta (proba()) traduce PROBA_RANDURI randuri; peste PRAG_PROBA_S pe rand serviciul spune ca merge prea incet pe
# acest receptor si nu mai e folosit (rezultatul tinut minte in config.hds_traducere.local_proba, refacut cand se
# schimba modelul sau programul).
#
# LIMBILE: modelele OPUS-MT (Helsinki-NLP, CC-BY 4.0) pentru subtitrari in ENGLEZA, catre limbile din PERECHI, fiecare
# pachet separat in feed (hds-traducere-model-en-<limba>), instalat la cerere (Components/HdsLimbaRestaurare: feedul
# semnat, pe stick cand nu incape). O pista in alta limba sau fara limba trece la urmatorul serviciu din lant (eroarea
# „limba”, fara pauza pentru acest serviciu): OPUS-MT nu-si afla singur limba sursa.
#
# TIMPUL: o cerere are cel mult MAX_RANDURI randuri (randurile unei pagini de subtitrare), ca termenul obisnuit al
# lantului sa ajunga; traducerea pleaca din timp cand nucleul da pagina inainte (teletextul, OCR-ul).
#
# API: potrivit(), PERECHI, perecheInstalata(sursa, tinta), ceLipseste(tinta), textCeLipseste(cod), traduce(texte,
# sursa, tinta, termen_s), proba(tinta), cereModel(tinta), stareModel(tinta), pachetModel(tinta)

from __future__ import absolute_import

import json
import os
import socket
import subprocess
import threading
import time

PROGRAM = "/usr/bin/hds-traducator"
SOCKET = "/tmp/hds-traducator.sock"
IESIRE_S = 300                # procesul iese singur dupa atatea secunde fara cereri (elibereaza memoria modelului)
FIRE = 2                      # firele procesului (masurat: 2 fire = 1,7 s mediana pe rand pe SF8008, 1 fir = 3,0 s)
DOSAR_MODELE = "/usr/share/hds-traducere"
PREFIX_PACHET = "hds-traducere-model-"
# limba subtitrarii -> limba omului: (dosarul modelului, prefixul de limba cerut de modelele cu mai multe tinte)
PERECHI = {
	("en", "ro"): ("en-ro", ""),
	("en", "fr"): ("en-fr", ""),
	("en", "it"): ("en-it", ""),
	("en", "ar"): ("en-ar", ">>ara<<"),
}
NUCLEE_MINIM = 4
MEMORIE_MINIMA_MB = 700
MAX_RANDURI = 4
PRAG_PROBA_S = 3.0
INTARZIERE_LENTA_MS = 5000    # o pagina tradusa la atat dupa afisare e „prea tarziu” aici (~2 s sunt pretul stiut; criteriul de primire: 95% <= 5 s)
PROBA_RANDURI = (
	"Good evening, and welcome to the program.",
	"The weather will stay cold for the rest of the week.",
	"I didn't think you would come back so soon.",
)
PORNIRE_S = 8.0               # cat se asteapta socketul dupa pornirea procesului
INCARCARE_S = 8.0             # timp in plus la cererea care porneste procesul sau schimba modelul: incarcarea lui de pe
                              # flash (SF8008: 4,7-5,6 s cu memoria rece, 1,7-2,5 s cand e deja in memorie)
VERSIUNE_PROBA = "1"          # schimbata cand se schimba proba (rezultatele vechi se refac)

# codurile cererilor de lipsa (ceLipseste), cu textele lor (textCeLipseste)
NEPOTRIVIT, PROGRAM_LIPSA, MODEL_LIPSA, LENT, PROBA_IN_LUCRU, TINTA = (
	"receptor_nepotrivit", "receptor_program", "receptor_model", "receptor_lent", "receptor_proba", "receptor_tinta")


def N_(text):
	return text


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


TEXTE = {
	NEPOTRIVIT: N_("Traducerea pe receptor nu merge încă pe acest model; o aducem când măsurăm receptoare mai puternice."),
	PROGRAM_LIPSA: N_("Se instalează traducerea pe receptor (câteva minute); până atunci lucrează celelalte servicii."),
	MODEL_LIPSA: N_("Se instalează modelul de traducere pentru limba ta (~80 MB); până atunci lucrează celelalte servicii."),
	LENT: N_("Pe acest receptor traducerea locală merge prea încet pentru subtitrări; lucrează celelalte servicii."),
	PROBA_IN_LUCRU: N_("Se măsoară o dată cât de repede traduce receptorul (câteva secunde)."),
	TINTA: N_("Traducerea pe receptor are acum subtitrări în engleză traduse în română, franceză, italiană și arabă; pentru limba ta lucrează celelalte servicii."),
}


def _jurnal(text):
	print("[HdsTraducereLocala] %s" % text)


# ------------------------------------------------------------------ receptorul poate?

_POTRIVIT = []


def potrivit(cpuinfo="/proc/cpuinfo", meminfo="/proc/meminfo", reciteste=False):
	"""procesor ARM cu NEON (sau AArch64, „asimd”), cel putin NUCLEE_MINIM nuclee si MEMORIE_MINIMA_MB; citit o data"""
	if _POTRIVIT and not reciteste:
		return _POTRIVIT[0]
	rez = False
	try:
		with open(cpuinfo) as f:
			c = f.read()
		nuclee = sum(1 for r in c.splitlines() if r.startswith("processor"))
		trasaturi = set()
		for r in c.splitlines():
			if r.startswith("Features"):
				trasaturi.update(r.split(":", 1)[1].split())
		with open(meminfo) as f:
			m = f.read()
		total_mb = 0
		for r in m.splitlines():
			if r.startswith("MemTotal:"):
				total_mb = int(r.split()[1]) // 1024
		rez = bool(trasaturi & {"neon", "asimd"}) and nuclee >= NUCLEE_MINIM and total_mb >= MEMORIE_MINIMA_MB
	except Exception as e:
		_jurnal("potrivit: %s" % e.__class__.__name__)
	if not reciteste:
		_POTRIVIT[:] = [rez]
	return rez


def cod2(limba):
	"""ISO 639-1 al unei piste (doua sau trei litere); "" daca nu se stie"""
	try:
		from Components.HdsTraducereSubtitrari import cod2 as c2
		return c2(limba or "")
	except Exception:
		l = (limba or "").strip().lower()[:3]
		return {"eng": "en", "ron": "ro", "rum": "ro", "fra": "fr", "fre": "fr", "ita": "it", "ara": "ar"}.get(l, l[:2] if len(l) == 2 else "")


def pachetModel(tinta):
	p = PERECHI.get(("en", tinta))
	return PREFIX_PACHET + p[0] if p else ""


def dosarModel(pereche, rad="/"):
	return os.path.join(rad, DOSAR_MODELE.lstrip("/"), pereche)


def _modelBun(dosar):
	return all(os.path.isfile(os.path.join(dosar, f)) for f in
		("model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm"))


def perecheInstalata(sursa, tinta, rad="/"):
	"""(dosarul modelului, prefixul) pentru subtitrarea in `sursa` tradusa in `tinta`, sau None (pereche fara model sau
	modelul neinstalat)"""
	p = PERECHI.get((cod2(sursa), tinta))
	if not p:
		return None
	d = dosarModel(p[0], rad)
	return (d, p[1]) if _modelBun(d) else None


def stareModel(tinta, rad="/"):
	""""instalat", "lipsa" sau "fara_pereche" (limba omului fara model local)"""
	p = PERECHI.get(("en", tinta))
	if not p:
		return "fara_pereche"
	return "instalat" if _modelBun(dosarModel(p[0], rad)) else "lipsa"


# ------------------------------------------------------------------ proba de viteza (o data pe model)

def _setari():
	try:
		from Components.config import config
		return getattr(config, "hds_traducere", None)
	except Exception:
		return None


def _semnProba(tinta):
	"""semnul a ce s-a probat: versiunea probei, programul si modelul (marimea si data); altul = proba din nou"""
	p = PERECHI.get(("en", tinta))
	semn = [VERSIUNE_PROBA, tinta]
	for cale in (PROGRAM, os.path.join(dosarModel(p[0]), "model.bin") if p else ""):
		try:
			st = os.stat(cale)
			semn.append("%d.%d" % (st.st_size, int(st.st_mtime)))
		except OSError:
			semn.append("-")
	return "/".join(semn)


def rezultatProba(tinta):
	"""secundele pe rand masurate pentru modelul de acum, sau None (nemasurat inca)"""
	s = _setari()
	el = getattr(s, "local_proba", None) if s is not None else None
	try:
		semn, sec = (el.value or "").rsplit("=", 1)
		return float(sec) if semn == _semnProba(tinta) else None
	except (AttributeError, ValueError):
		return None


def _punerezultat(tinta, sec):
	s = _setari()
	el = getattr(s, "local_proba", None) if s is not None else None
	if el is not None:
		el.value = "%s=%.2f" % (_semnProba(tinta), sec)
		el.save()


_PROBA = {"in_lucru": False}


def proba(tinta, gata=None):
	"""masoara o data, pe un fir, cat ia un rand (PROBA_RANDURI, fiecare in cererea lui, ca la subtitrari); rezultatul in
	setari; gata(sec) pe firul probei. False daca nu porneste (alta proba in lucru, model lipsa)."""
	if _PROBA["in_lucru"] or perecheInstalata("en", tinta) is None:
		return False
	_PROBA["in_lucru"] = True

	def lucru():
		sec = None
		try:
			timpi = []
			for r in PROBA_RANDURI:
				t0 = time.time()
				traduce([r], "en", tinta, termen_s=60.0)
				timpi.append(time.time() - t0)
			timpi.sort()
			sec = timpi[len(timpi) // 2]
			_jurnal("proba %s: %.2f s pe rand" % (tinta, sec))
		except Exception as e:
			_jurnal("proba %s: %s" % (tinta, e.__class__.__name__))
			sec = 99.0
		finally:
			_PROBA["in_lucru"] = False
		_punerezultat(tinta, sec)
		if gata is not None:
			gata(sec)

	threading.Thread(target=lucru, name="HdsTraducereLocalaProba").start()
	return True



def remasoara(tinta):
	"""paginile vin de multe ori la rand prea tarziu (HdsTraducereSubtitrari._spuneDacaELent): proba de viteza se reface
	acum, cu receptorul incarcat ca in realitate. Pana la rezultat lucreaza celelalte servicii din lant; daca iese peste
	PRAG_PROBA_S, serviciul ramane deoparte (LENT), iar ce lipseste se spune ca la orice serviciu. Numai de pe firul
	enigma2 (setarea se scrie)."""
	s = _setari()
	el = getattr(s, "local_proba", None) if s is not None else None
	if el is not None:
		el.value = ""
		el.save()
	return proba(tinta)


# ------------------------------------------------------------------ ce lipseste

def ceLipseste(tinta, rad="/", porneste=True):
	"""[] daca serviciul poate traduce acum spre `tinta`, altfel [cod]; porneste=True cere singur ce lipseste
	(programul si modelul din feed, proba de viteza), fara intrebari"""
	if not potrivit():
		return [NEPOTRIVIT]
	stare = stareModel(tinta, rad)
	if stare == "fara_pereche":
		return [TINTA]
	program = os.access(os.path.join(rad, PROGRAM.lstrip("/")), os.X_OK)
	if not program or stare == "lipsa":
		if porneste:
			cereModel(tinta)
		return [PROGRAM_LIPSA if not program else MODEL_LIPSA]
	sec = rezultatProba(tinta)
	if sec is None:
		if porneste:
			proba(tinta)
		return [PROBA_IN_LUCRU]
	if sec > PRAG_PROBA_S:
		return [LENT]
	return []


def textCeLipseste(cod):
	t = TEXTE.get(cod)
	return _t(t) if t else u""


def cereModel(tinta):
	"""programul si modelul limbii `tinta` din feedul semnat (HdsLimbaRestaurare.cereTraducereLocala), o singura data
	pe pornire; True daca s-a cerut acum"""
	pachet = pachetModel(tinta)
	if not pachet:
		return False
	try:
		from Components import HdsLimbaRestaurare
		return HdsLimbaRestaurare.cereTraducereLocala(["hds-traducator", pachet])
	except Exception as e:
		_jurnal("cereModel: %s" % e.__class__.__name__)
		return False


# ------------------------------------------------------------------ cererea catre proces

class EroareLocala(Exception):
	"""fel: "limba" (pereche fara model), "program" (procesul nu porneste), "termen", "raspuns" """
	def __init__(self, fel, text=u""):
		Exception.__init__(self, text or fel)
		self.fel = fel


def _socketViu():
	return os.path.exists(SOCKET)


def _pornesteProcesul():
	if not os.access(PROGRAM, os.X_OK):
		raise EroareLocala("program")
	try:
		subprocess.Popen([PROGRAM, "--socket", SOCKET, "--idle-exit", str(IESIRE_S), "--fire", str(FIRE)],
			stdin=open(os.devnull, "rb"), stdout=open(os.devnull, "wb"), stderr=open(os.devnull, "wb"),
			close_fds=True)
	except OSError as e:
		raise EroareLocala("program", str(e))
	termen = time.time() + PORNIRE_S
	while time.time() < termen:
		if _socketViu():
			return
		time.sleep(0.05)
	raise EroareLocala("program", "socketul nu a aparut")


_LACAT = threading.Lock()
_MODEL = {"ultimul": None}     # modelul ultimei cereri reusite (procesul tine unul singur incarcat)


def _cere(obiect, termen_s):
	"""un rand JSON trimis, un rand JSON primit; porneste procesul daca lipseste sau a iesit intre timp"""
	date = (json.dumps(obiect, ensure_ascii=False) + "\n").encode("utf-8")
	with _LACAT:
		for incercare in (1, 2):
			# procesul pornit acum sau alt model decat ultimul: termenul primeste si incarcarea modelului (altfel prima
			# subtitrare dupa pornirea receptorului sau dupa iesirea procesului cadea pe termen, cu pagina netradusa)
			extra = INCARCARE_S if obiect.get("model") and obiect.get("model") != _MODEL["ultimul"] else 0.0
			if not _socketViu():
				_pornesteProcesul()
				extra = INCARCARE_S
			s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
			s.settimeout(max(0.5, termen_s + extra))
			try:
				try:
					s.connect(SOCKET)
				except (socket.error, OSError):
					# socket ramas de la un proces iesit chiar acum: o data cu pornire
					if incercare == 1:
						try:
							os.unlink(SOCKET)
						except OSError:
							pass
						continue
					raise EroareLocala("program", "legatura refuzata")
				s.sendall(date)
				buf = b""
				while b"\n" not in buf:
					b = s.recv(65536)
					if not b:
						break
					buf += b
				if b"\n" not in buf:
					raise EroareLocala("raspuns", "raspuns neterminat")
				r = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
				if r.get("ok") and obiect.get("model"):
					_MODEL["ultimul"] = obiect.get("model")
				return r
			except socket.timeout:
				raise EroareLocala("termen")
			except ValueError:
				raise EroareLocala("raspuns", "nu e JSON")
			finally:
				s.close()
	raise EroareLocala("program")


_RO = {u"ş": u"ș", u"Ş": u"Ș", u"ţ": u"ț", u"Ţ": u"Ț"}


def curata(text, tinta):
	"""romana cu virgula dedesubt (modelele OPUS-MT scriu uneori sedila)"""
	if tinta == "ro":
		for a, b in _RO.items():
			text = text.replace(a, b)
	return text


def traduce(texte, sursa, tinta, termen_s=8.0):
	"""randurile traduse, in ordine; EroareLocala la orice problema (fel "limba" = perechea nu are model)"""
	p = perecheInstalata(sursa, tinta)
	if p is None:
		raise EroareLocala("limba")
	texte = list(texte)
	rez = []
	for i in range(0, len(texte), MAX_RANDURI):
		bucata = texte[i:i + MAX_RANDURI]
		r = _cere({"cerere": "traduce", "model": p[0], "prefix": p[1], "randuri": bucata, "fascicul": 1}, termen_s)
		if not r.get("ok"):
			fel = r.get("eroare") or "raspuns"
			raise EroareLocala("limba" if fel == "model_lipsa" else "raspuns", fel)
		t = r.get("traduceri") or []
		if len(t) != len(bucata):
			raise EroareLocala("raspuns", "numar de randuri")
		rez.extend(curata(x, tinta) for x in t)
	return rez
