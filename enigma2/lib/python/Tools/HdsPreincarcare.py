# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Fisierele citite la pornirea interfetei, aduse in memoria nucleului inainte sa le ceara firul interfetei.

PRN0712A (07.12.2026): in jurnalele receptoarelor din 06-07.12 (2050 de randuri "firul principal ocupat" in primele 240 s,
172 de receptoare, 31 de modele) cadrul de sus era citirea si cautarea fisierelor de import (get_data, _path_stat, isfile,
isdir, exists) in ~4000 din cele 19000 de secunde: dupa curent sau dupa o repornire a receptorului firul interfetei citea pe
rand, de pe flash, ~1100 de module. Pe SF8008, cu memoria de fisiere golita, API-ul raspundea la 33,7 s de la pornirea
procesului, fata de 16-21 s cu ea plina; procesorul folosit de firul interfetei era acelasi, deci diferenta e asteptarea
discului.

Interfata scrie o data, dupa poarta pornirii, lista fisierelor modulelor importate, in ordinea importului (scrieLista). La
pornirea urmatoare enigma2.sh porneste acest fisier ca proces separat, in fundal si cu prioritate mica (deci fara lacatul
Python al interfetei), cat timp shell-ul si partea C++ inca lucreaza: el citeste fisierele din lista, ca nucleul sa le aiba
in memorie cand le cere importul. Fara lista, cu lista stricata sau cu fisiere disparute nu se intampla nimic altceva;
lista nu schimba ce se importa si nici ordinea.
"""
import os
import sys

LISTA = "/etc/enigma2/hds-pornire-fisiere.txt"
MAX_FISIERE = 4000
MAX_OCTETI = 48 * 1024 * 1024
BUCATA = 256 * 1024
FEREASTRA = 128 * 1024          # read_ahead_kb implicit: cat aduce un posix_fadvise(WILLNEED) pe nucleele 4.4
SCHIMBARI_MINIME = 20          # lista se rescrie numai cand difera prin atatea fisiere (flash-ul nu se scrie la fiecare pornire)
EXTENSII = (".pyc", ".py", ".so")


def caiModule(module=None):
	"""Numai din memorie (fara apeluri de sistem, deci scurt pe firul interfetei): (cached, origin) ale modulelor, in ordinea
	in care au intrat in sys.modules."""
	rez = []
	for modul in list((sys.modules if module is None else module).values()):
		spec = getattr(modul, "__spec__", None)
		if spec is not None:
			rez.append((getattr(spec, "cached", None), getattr(spec, "origin", None)))
	return rez


def _fisierulCitit(cai):
	"""Fisierul pe care importul l-a citit: bytecode-ul cand exista, altfel sursa sau extensia nativa."""
	for cale in cai:
		if isinstance(cale, str) and cale.startswith("/") and cale.endswith(EXTENSII) and "\n" not in cale \
				and os.path.isfile(cale):
			return cale
	return None


def fisiereModule(module=None, cai=None):
	"""Fisierele modulelor importate, in ordinea importului, fara dubluri (cu apeluri de sistem: nu pe firul interfetei)."""
	rez, vazute = [], set()
	for pereche in (caiModule(module) if cai is None else cai):
		try:
			cale = _fisierulCitit(pereche)
		except Exception:
			cale = None
		if cale and cale not in vazute:
			vazute.add(cale)
			rez.append(cale)
			if len(rez) >= MAX_FISIERE:
				break
	return rez


def citesteLista(cale=LISTA):
	try:
		with open(cale, encoding="utf-8") as f:
			return [r for r in f.read().split("\n") if r.startswith("/")][:MAX_FISIERE]
	except (OSError, UnicodeError):
		return []


def scrieLista(cale=LISTA, module=None, fir=True):
	"""Din coada portii (pe firul interfetei): ia din memorie caile modulelor importate pana acum, iar verificarea fisierelor
	si scrierea le face un fir scurt. Pe SF8008 .134 cele ~1600 de stat-uri facute pe firul interfetei, cu firele pornite de
	coada luand lacatul intre ele, il tineau 1,6 s. fir=False: totul aici (probele). Intoarce True cand s-a scris (fir=False)
	sau cand firul a pornit."""
	cai = caiModule(module)
	if not fir:
		return _scrie(cale, cai)
	try:
		import threading
		t = threading.Thread(target=_scrie, args=(cale, cai), name="HdsPreincarcare")
		t.daemon = True
		t.start()
		return True
	except Exception as e:
		print("[HdsPreincarcare] lista pornirii nescrisa: %s" % e)
		return False


def _scrie(cale, cai):
	try:
		fisiere = fisiereModule(cai=cai)
		if not fisiere:
			return False
		vechi = citesteLista(cale)
		if vechi and len(set(vechi) ^ set(fisiere)) < SCHIMBARI_MINIME:
			return False
		nou = cale + ".nou"
		with open(nou, "w", encoding="utf-8") as f:
			f.write("\n".join(fisiere) + "\n")
		os.replace(nou, cale)
		print("[HdsPreincarcare] lista pornirii scrisa: %d fisiere" % len(fisiere))
		return True
	except Exception as e:
		print("[HdsPreincarcare] lista pornirii nescrisa: %s" % e)
		return False


def plafon(meminfo="/proc/meminfo"):
	"""Cat se citeste: MAX_OCTETI, dar cel mult o saisprezecime din memorie (pe receptoarele cu 256-512 MB coada listei,
	importata tarziu, nu impinge din memorie fisierele de care e nevoie acum)."""
	try:
		with open(meminfo) as f:
			for rand in f:
				if rand.startswith("MemTotal:"):
					return min(MAX_OCTETI, int(rand.split()[1]) * 1024 // 16)
	except (OSError, ValueError, IndexError):
		pass
	return MAX_OCTETI


def preincarca(cale=LISTA, maxim=None, sfat=None):
	"""Aduce fisierele din lista in memoria nucleului (numai citire, pana la plafon). Intoarce (fisiere, octeti).
	Cu posix_fadvise(WILLNEED) nucleul le citeste singur, fara copiere in proces: pe SF8008 .134, cu fisierele deja in memorie,
	1501 fisiere in 0,03 s (citirea lor: 0,10-0,27 s), iar de pe flash 1,6 s (citirea: 2,8 s). Fara el, citirea obisnuita."""
	maxim = plafon() if maxim is None else maxim
	if sfat is None:
		sfat = getattr(os, "posix_fadvise", None) is not None and hasattr(os, "POSIX_FADV_WILLNEED")
	n = octeti = 0
	for fisier in citesteLista(cale):
		if octeti >= maxim:
			break
		try:
			fd = os.open(fisier, os.O_RDONLY)
		except (OSError, ValueError):
			# ValueError: o cale cu octet NUL dintr-o lista taiata de curent (REV-PRN0712A G3)
			continue
		try:
			if sfat:
				# REV-PRN0712A G1: pe nucleele 4.4 un apel WILLNEED aduce cel mult read_ahead_kb (de obicei 128 KB), deci
				# fisierele mai mari se cer pe ferestre
				marime = min(os.fstat(fd).st_size, maxim - octeti)
				for inceput in range(0, marime, FEREASTRA):
					os.posix_fadvise(fd, inceput, min(FEREASTRA, marime - inceput), os.POSIX_FADV_WILLNEED)
				octeti += marime
				n += 1
				continue
			while octeti < maxim:
				bucata = os.read(fd, BUCATA)
				if not bucata:
					break
				octeti += len(bucata)
			n += 1
		except OSError:
			pass
		finally:
			os.close(fd)
	return n, octeti


if __name__ == "__main__":
	# pornit de enigma2.sh cu python3 -I -S -B, in fundal: nimic pe ecran, niciun cod de iesire care sa conteze
	try:
		preincarca(sys.argv[1] if len(sys.argv) > 1 else LISTA)
	except Exception:
		pass
