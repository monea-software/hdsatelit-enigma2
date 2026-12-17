# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSatelitiImagine.py: satellites.xml scurtat de o lista de canale adusa din alt panou sau de pe PC (0.7.5, 15.11.2026,
# SXP; propunerea TNB din TODO 15.11 02:45).
#
# CE SE INTAMPLA: o lista de canale straina vine cu satellites.xml-ul ei, de multe ori numai cu cativa sateliti, si il
# pune peste /etc/tuxbox/satellites.xml (sau in /etc/enigma2/satellites.xml, citit intai de nucleu: lib/dvb/db.cpp,
# eDVBDB::readSatellites). Satelitii lipsa dispar din NimManager.satList: motorul USALS nu-i mai are, Setari tuner nu-i
# mai ofera, iar canalele lor din lamedb raman gri (fara setarile satelitului nu se acordeaza nimic).
#
# CE FACEA PANA LA 0.7.6 (scos in 0.7.7, vezi SATELITII STERSI NU MAI REVIN mai jos): la fiecare citire a listei
# satelitilor (NimManager.readTransponders: la pornire si la
# /web/servicelistreload?mode=3), inainte ca nucleul sa o citeasca, pozitiile care chiar sunt folosite si lipsesc din
# fisierul citit de nucleu se pun la loc din lista imaginii: pozitiile transponderelor din lamedb (canalele) si
# pozitiile salvate la tunere in /etc/enigma2/settings (DiSEqC A-D si satelitii cu LNB din modul avansat; config.Nims nu
# exista inca la readTransponders, de aceea se citeste fisierul). E o UNIRE: satelitii si transponderele omului raman
# neatinse (octet cu octet, HdsEditorSateliti), se adauga numai satelitii lipsa, cu transponderele lor din lista
# imaginii; inainte se face copia de siguranta (HdsEditorSateliti.scrie). Fara nimic de adaugat nu se scrie nimic.
# Fara intrebare (regula 1f): nu se pierde nimic si nu e nimic de hotarat; satelitii fara canale si fara tuner NU se
# pun singuri (omul poate vrea o lista scurta): pentru ei e randul "Pune la loc satelitii din imagine" din editorul de
# canale (TV, Avansat) si butonul din pagina web /channel-editor (Mod avansat, Sateliți).
#
# LISTA IMAGINII: tuxbox-common pune numai /etc/tuxbox/satellites.xml (restul sunt legaturi), deci o lista straina scrisa
# acolo o pierdea. Din 0.7.5 reteta pune si o copie, COPIE_IMAGINE, pe care n-o atinge nicio lista de canale. Pana la
# pachetul nou (si cand lista straina e in /etc/enigma2) lista imaginii e /etc/tuxbox/satellites.xml, daca nu e chiar
# fisierul citit de nucleu.
#
# TRANSPONDERELE NOI (SXE, 15.11.2026, TODO THR 15.11 06:04): cine are lista lui (schimbata in editor sau adusa din alt
# panou) nu primea transponderele adaugate in lista imaginii de o versiune noua (tuxbox-common): nucleul citeste lista
# omului. La aceeasi citire, dupa satelitii de mai sus, transponderele NOI ale listei imaginii se adauga la satelitii pe
# care omul ii are. NOI inseamna: pe care lista imaginii nu le avea la unirea de dinainte. Identitatile transponderelor
# imaginii de la ultima unire stau in STARE (langa copiile de siguranta), cu semnul copiei imaginii (marimea si ora):
# cat timp lista imaginii nu se schimba, la pornire se citeste numai primul rand din STARE (nimic citit intreg). Un
# transponder sters de om nu revine (lista imaginii il avea deja), iar unul pe care omul il are cu alta rata sau alt
# FEC ramane al lui (regula dublurilor din HdsEditorSateliti: aceeasi polarizare, cel mult 2 MHz, acelasi flux). Prima
# data (fara STARE) toate transponderele imaginii sunt noi: listele vechi primesc ce le lipseste o data. Fara intrebare
# (regula 1f): se adauga numai, la satelitii omului, cu copie de siguranta; satelitii si transponderele lui raman.
# Pentru cine vrea lista imaginii intreaga, in locul celei a lui: "Inapoi la lista imaginii" (editorul de canale de
# pe televizor, Avansat, cu intrebare; pagina web /channel-editor, Sateliți, se scrie la "Salvează satellites.xml"),
# cu copia de siguranta a listei omului.
#
# SATELITII STERSI NU MAI REVIN (0.7.7, 16.11.2026, SAT; forum 1588 lme, cererea lui Eduard 06:32 "A sters, nu mai
# revine automat. Mai simplu, ca la alte imagini."): unirea de la pornire NU mai pune la loc niciun satelit. Punea inapoi
# orice pozitie cu canale in lamedb sau salvata la un tuner, deci un satelit sters in editor, de mana din satellites.xml
# sau printr-o lista instalata de om revenea la fiecare pornire (la lme: 28,2E si 19,2E, satelitii impliciti ai tarii
# GB scrisi fortat la prima pornire in diseqcA/diseqcB si ramasi in settings dupa trecerea tunerului pe modul avansat).
# Acum fisierul citit de nucleu e adevarul, ca in OE-Alliance (NimManager.readTransponders citeste satellites.xml si
# atat): ce lipseste ramane lipsa pana il pune omul (editorul, "Pune la loc satelitii din imagine", lista imaginii).
# Raman: transponderele noi ale listei imaginii la satelitii pe care omul ii are (SXE, mai sus) si butoanele manuale.
# Referintele tunerelor la un satelit care nu mai e in lista se scot (portul DiSEqC "nimic conectat", LNB nefolosit):
# la pornire in NimManager.hdsSatelitiSalvatiLipsa, la stergerea din editor (televizor, web) prin scoate_de_la_tunere.
# Numai cheile active ale modului tunerului conteaza (referinte_tuner), nu si cele ramase de la alt mod.
#
# STERGEREA OMULUI SE DEOSEBESTE DE O LISTA INSTALATA (0.8.0, 24.11.2026, KGW9; kegnkiwi, GigaBlue Quad 4K Pro cu
# motor, SatWorld 3925): dupa SAT, o lista de canale instalata dintr-un plugin (scrie satellites.xml-ul ei peste
# /etc/tuxbox/satellites.xml) scotea pentru totdeauna satelitii pe care omul ii folosea: 28,2E disparea de la motor,
# iar un tuner DiSEqC fix pe 28,2E trecea pe "nimic conectat". Acum stergerile facute de om in editor (televizor si
# web: toate trec prin scoate_de_la_tunere) se tin minte in STERSE. La pornire, inainte ca nucleul sa citeasca lista,
# se pun la loc din lista imaginii (aceeasi unire, cu copie de siguranta) numai pozitiile FOLOSITE care lipsesc si nu
# sunt in STERSE: porturile si LNB-urile active ale tunerelor (referinte_tuner) si, cand un tuner are motor (USALS in
# modul simplu, "toti satelitii" in modul avansat), pozitiile cu canale in lamedb. Ce a sters omul ramane sters, ca
# in 0.7.7; un satelit pus de om inapoi iese singur din STERSE. Prima data (STERSE lipsa: receptor adus de pe 0.7.7 -
# 0.7.9, unde stergerile nu se tineau minte) STERSE primeste pozitiile imaginii care lipsesc acum din lista, afara de
# cele de la tunere: o stergere veche nu revine. Fara intrebare (regula 1f): nu se pierde nimic si nu e nimic de ales.
# Ordinea citirilor, cea mai ieftina intai: settings, lamedb numai cu motor, lista imaginii numai cand lipseste ceva.
#
# SVG0412A: un satelit prezent, golit de o lista externa, primeste transponderele canonice chiar cu STARE calda.
# STARE continua sa apere stergerile individuale la satelitii partiali. Pentru golirea deliberata, editorul nu are
# marker: acceptam conservator numai replay-ul exact al stergerilor din ultima copie de siguranta. Amprentele
# elementelor goale astfel recunoscute raman in STARE.goi, inclusiv dupa rotirea copiilor. Ele expira cand elementul
# se schimba sau nu mai este gol. Octeti externi identici cu rezultatul editorului nu se pot deosebi de intentia lui.
# Nici copia, nici acest XML nu sunt dovezi de receptie sau de pozitie a antenei.
#
# Nimic de aici nu ridica exceptii spre NimManager (e chemat din NimManager.__init__, la pornirea enigma2).
# Nimic din enigma2 la incarcare: modulul se probeaza pe PC.

import os
import re
import zlib
import tempfile

try:
	from Components import HdsEditorCanaleDate as D
except ImportError:  # pe PC, in probe
	import HdsEditorCanaleDate as D

COPIE_IMAGINE = "/usr/share/hdsatelit/satellites-imagine.xml"
SATBASE_IMAGINE = "/usr/share/tuxbox/satbase.xml"
LAMEDB = "/etc/enigma2/lamedb"
LAMEDB5 = "/etc/enigma2/lamedb5"
SETARI = "/etc/enigma2/settings"
STARE_NUME = "sateliti-imagine-cunoscute.txt"   # in dosarul copiilor (HdsEditorSateliti.dosar_copii)
_ANTET_STARE = "hds-sateliti-imagine 1"
ISTORIC_LISTA_PUBLICA = "/var/lib/hdsatelit/satbase/satellites.xml.unire.json"

_NIMS = re.compile(br"^config\.Nims\.(\d+)\.([A-Za-z0-9_.]+)=(.*?)\s*$")
# porturile DiSEqC folosite de fiecare fel al modului simplu (motorul nu are porturi: foloseste toata lista)
_PORTURI = {"single": "A", "toneburst_a_b": "AB", "diseqc_a_b": "AB", "diseqc_a_b_c_d": "ABCD"}
DISEQC_IMPLICIT = "diseqc_a_b"        # NimManager: nim.diseqcMode = ConfigSelection(..., "diseqc_a_b")
NIMIC_CONECTAT = "3601"
STERSE = "/etc/enigma2/hds-sateliti-sterse.txt"   # KGW9: pozitiile sterse de om in editor (vezi antetul)
_ANTET_STERSE = "hds-sateliti-sterse 1"


def _jurnal(text):
	print("[HdsSatelitiImagine] %s" % text)


def _S():
	try:
		from Components import HdsEditorSateliti
	except ImportError:  # pe PC
		import HdsEditorSateliti
	return HdsEditorSateliti


def _poz(valoare):
	try:
		p = int(valoare)
	except (TypeError, ValueError):
		return None
	if p < 0:
		p += 3600
	return p if 0 <= p < 3600 else None


def _poz_rand_s(param):
	"""Pozitia din parametrii unui transponder de satelit: "s f:sr:pol:fec:poz:..." (lamedb 4) sau "s:f:sr:pol:fec:poz:..."
	(lamedb 5). None pentru cablu, terestru sau un rand rau."""
	param = param.strip()
	if len(param) < 3 or param[:1] != b"s" or param[1:2] not in (b" ", b":"):
		return None
	parti = param[2:].split(b":")
	return _poz(parti[4]) if len(parti) > 4 else None


def pozitii_lamedb(cale=None):
	"""Pozitiile (0..3599) transponderelor de satelit din lamedb (formatul 3, 4 sau 5). Se citeste numai sectiunea
	transponders, fara servicii: la fiecare pornire, si pe liste mari, trebuie sa fie repede."""
	rez = set()
	cai = (cale,) if cale else (LAMEDB, LAMEDB5)
	for c in cai:
		try:
			f = open(c, "rb")
		except (IOError, OSError):
			continue
		with f:
			antet = f.readline()
			if antet.startswith(b"eDVB services /5/"):
				for rand in f:
					if rand.startswith(b"t:") and b"," in rand:
						p = _poz_rand_s(rand.split(b",", 2)[1])
						if p is not None:
							rez.add(p)
			elif antet.startswith(b"eDVB services /"):
				if f.readline().strip() != b"transponders":
					continue
				for rand in f:
					r = rand.strip()
					if r == b"end":
						break
					p = _poz_rand_s(r)
					if p is not None:
						rez.add(p)
			else:
				continue
		return rez
	return rez


def porturi_diseqc(fel):
	"""Literele porturilor DiSEqC folosite de felul `fel` al modului simplu ("single" -> "A"; motorul -> "")."""
	return _PORTURI.get(str(fel or DISEQC_IMPLICIT), "")


def _poz_tuner(valoare):
	"""Pozitia unei valori salvate la tuner (0..3599); 3601-3604 ("nimic conectat", "toti satelitii") si valorile rele
	-> None."""
	try:
		p = int(str(valoare).strip())
	except (TypeError, ValueError):
		return None
	return p if 0 <= p < 3600 else None


def referinte_tuner(salvate, mod_implicit="nothing"):
	"""[(cheie, pozitie)] ale satelitilor folositi cu adevarat de un tuner, din valorile lui salvate (dict, ca
	config.Nims[N].content.stored_values): in modul simplu numai porturile DiSEqC ale felului ales (porturi_diseqc), in
	modul avansat satelitii cu LNB ales (cheia "advanced.sat.<cheia din settings>"). Cheile celuilalt mod (raman in
	settings de la prima pornire, cand diseqcA/diseqcB se scriu fortat, sau de la o schimbare de mod) nu conteaza.
	`mod_implicit`: configMode cand lipseste ("simple" la primul tuner de satelit, "nothing" la celelalte)."""
	if not isinstance(salvate, dict):
		return []
	mod = str(salvate.get("configMode") or mod_implicit)
	rez = []
	if mod == "simple":
		for litera in porturi_diseqc(salvate.get("diseqcMode")):
			p = _poz_tuner(salvate.get("diseqc" + litera))
			if p is not None:
				rez.append(("diseqc" + litera, p))
	elif mod == "advanced":
		avansat = salvate.get("advanced")
		sateliti = avansat.get("sat") if isinstance(avansat, dict) else None
		if isinstance(sateliti, dict):
			for cheie in sorted(sateliti, key=lambda k: str(k)):
				valori = sateliti[cheie]
				p = _poz_tuner(cheie)
				if p is None or not isinstance(valori, dict):
					continue
				if str(valori.get("lnb", "0")).strip() not in ("", "0"):
					rez.append(("advanced.sat.%s" % cheie, p))
	return rez


def setari_tunere(cale=SETARI):
	"""{N: valorile salvate ale tunerului N, ca dict imbricat (config.Nims.N.advanced.sat.282.lnb -> ["advanced"]["sat"]
	["282"]["lnb"])} din fisierul settings. Valorile raman text."""
	rez = {}
	try:
		f = open(cale, "rb")
	except (IOError, OSError):
		return rez
	with f:
		for rand in f:
			if not rand.startswith(b"config.Nims."):
				continue
			m = _NIMS.match(rand)
			if not m:
				continue
			try:
				n, cale_cheie, valoare = int(m.group(1)), m.group(2).decode("ascii"), m.group(3).decode("utf-8", "replace")
			except (ValueError, UnicodeDecodeError):
				continue
			d = rez.setdefault(n, {})
			parti = cale_cheie.split(".")
			for p in parti[:-1]:
				urm = d.get(p)
				if not isinstance(urm, dict):
					urm = d[p] = {}
				d = urm
			d[parti[-1]] = valoare
	return rez


def pozitii_setari(cale=SETARI):
	"""Pozitiile folosite de tunere dupa settings (referinte_tuner: numai cheile active ale modului fiecarui tuner;
	configMode lipsa = "nothing", fiindca primul tuner de satelit il are mereu scris). 3601 nu conteaza."""
	rez = set()
	for _n, salvate in setari_tunere(cale).items():
		for _cheie, p in referinte_tuner(salvate):
			rez.add(p)
	return rez


def text_scoase(scoase):
	"""Textul scurt pentru om: [(slot, cheie, pozitie)] -> "Tuner A: 28,2°E (DiSEqC B); Tuner B: 19,2°E (LNB)"."""
	parti = []
	for slot, cheie, p in scoase:
		unde = "DiSEqC %s" % cheie[-1] if cheie.startswith("diseqc") else "LNB"
		parti.append("%s %s: %s (%s)" % (_t("Tuner"), chr(65 + int(slot)) if 0 <= int(slot) < 26 else slot,
			D.text_pozitie(p), unde))
	return "; ".join(parti)


def _t(text):
	try:
		return _(text)  # noqa: F821  (builtins pe receptor)
	except NameError:
		return text


def tuner_cu_motor(salvate, mod_implicit="nothing"):
	"""True cand tunerul (valorile salvate, ca la referinte_tuner) foloseste un motor pentru toata lista: modul simplu cu
	felul "positioner" (USALS sau de mana) sau modul avansat cu un LNB ales la "toti satelitii" (3601-3604)."""
	if not isinstance(salvate, dict):
		return False
	mod = str(salvate.get("configMode") or mod_implicit)
	if mod == "simple":
		return str(salvate.get("diseqcMode") or "") == "positioner"
	if mod == "advanced":
		avansat = salvate.get("advanced")
		sateliti = avansat.get("sat") if isinstance(avansat, dict) else None
		if isinstance(sateliti, dict):
			for cheie in ("3601", "3602", "3603", "3604"):
				valori = sateliti.get(cheie)
				if isinstance(valori, dict) and str(valori.get("lnb", "0")).strip() not in ("", "0"):
					return True
	return False


def folosite_de_tunere(cale=SETARI):
	"""(pozitiile de la porturile si LNB-urile active ale tunerelor, True cand un tuner are motor) dupa settings."""
	refs, motor = set(), False
	for _n, salvate in setari_tunere(cale).items():
		for _cheie, p in referinte_tuner(salvate):
			refs.add(p)
		motor = motor or tuner_cu_motor(salvate)
	return refs, motor


def citeste_sterse(cale=None):
	"""Pozitiile sterse de om (STERSE) -> set; None cand fisierul lipseste sau nu e al nostru (prima pornire cu KGW9)."""
	try:
		f = open(cale or STERSE, "r")
	except (IOError, OSError):
		return None
	with f:
		if f.readline().strip() != _ANTET_STERSE:
			return None
		rez = set()
		for rand in f:
			p = _poz_tuner(rand)
			if p is not None:
				rez.add(p)
	return rez


def scrie_sterse(pozitii, cale=None):
	"""STERSE scris sigur (.nou, fsync, rename), numai daca dosarul exista (pe PC /etc/enigma2 nu e). Nu ridica."""
	cale = cale or STERSE
	try:
		if not os.path.isdir(os.path.dirname(os.path.abspath(cale))):
			return False
		randuri = [_ANTET_STERSE + "\n"] + ["%d\n" % p for p in sorted(pozitii)]
		_S()._scrie_sigur(cale, "".join(randuri).encode("ascii"))
		return True
	except Exception as e:
		_jurnal("lista satelitilor stersi de om nu s-a scris (%s): %r" % (cale, e))
		return False


def noteaza_sterse(pozitii, cale=None):
	"""Pozitiile sterse de om in editor adaugate in STERSE (nu mai revin singure la pornire). Nu ridica."""
	try:
		noi = set(p for p in (_poz_tuner(x) for x in (pozitii or ())) if p is not None)
		if not noi:
			return
		vechi = citeste_sterse(cale) or set()
		if noi - vechi and scrie_sterse(vechi | noi, cale):
			_jurnal("sterse de om, tinute minte: %s" % ", ".join("%d" % p for p in sorted(noi - vechi)))
	except Exception as e:
		_jurnal("lista satelitilor stersi de om: %r" % (e,))


def scoate_de_la_tunere(pozitii, aplica=True, nimmgr=None, cfg=None, salveaza=None):
	"""Pe receptor, pe firul enigma2, dupa stergerea din editor (televizor, web): pozitiile date scoase din configurarea
	tunerelor de satelit, pe obiectele config.Nims (settings scris direct s-ar pierde la oprire): portul DiSEqC al felului
	ales care arata spre ele devine "nimic conectat" (3601), LNB-ul lor din modul avansat devine nefolosit ("0"); restul
	tunerului ramane. Cu aplica=False numai spune ce s-ar scoate (textul intrebarii). Nu ridica.
	-> [(slot, cheie, pozitie)]"""
	pozitii = set(p for p in (_poz_tuner(x) for x in (pozitii or ())) if p is not None)
	scoase = []
	if not pozitii:
		return scoase
	if aplica:
		noteaza_sterse(pozitii)       # KGW9: inaintea tunerelor (pe PC, fara tunere, functia se intoarce mai jos)
	try:
		if nimmgr is None:
			from Components.NimManager import nimmanager as nimmgr
		if cfg is None:
			from Components.config import config as cfg
		sloturi = list(nimmgr.nim_slots)
	except Exception as e:
		_jurnal("tunerele nu se pot citi: %r" % (e,))
		return scoase
	schimbat = False
	for slot in sloturi:
		try:
			if not slot.isCompatible("DVB-S"):
				continue
			nim = cfg.Nims[slot.slot]
			mod = nim.configMode.value
			if mod == "simple":
				for litera in porturi_diseqc(nim.diseqcMode.value):
					el = getattr(nim, "diseqc" + litera)
					p = _poz_tuner(el.value)
					if p in pozitii:
						scoase.append((slot.slot, "diseqc" + litera, p))
						if aplica:
							el.value = NIMIC_CONECTAT
							el.save()
							schimbat = True
			elif mod == "advanced":
				for p in sorted(pozitii):
					if p not in nim.advanced.sat:
						continue
					lnb = nim.advanced.sat[p].lnb
					if lnb.value != "0":
						scoase.append((slot.slot, "advanced.sat.%d" % p, p))
						if aplica:
							lnb.value = "0"
							lnb.save()
							schimbat = True
		except Exception as e:
			_jurnal("tunerul %s: %r" % (getattr(slot, "slot", "?"), e))
	if schimbat:
		try:
			if salveaza is None:
				from Components.config import configfile
				salveaza = configfile.save
			salveaza()
		except Exception as e:
			_jurnal("setarile tunerelor nu s-au salvat: %r" % (e,))
		_jurnal("scoase de la tunere: %s" % ", ".join("%s/%s" % (s, c) for s, c, _p in scoase))
	return scoase


def sterge_din_lista(poz, cale=None):
	"""Pentru televizor si pentru pagina web fara modul avansat: satelitul de pe `poz` scos din fisierul citit de nucleu
	(copie de siguranta inainte) si din configurarea tunerelor. Nu revine singur la pornire (unirea nu mai pune la loc
	sateliti). -> (numele satelitului, [(slot, cheie, pozitie)] scoase de la tunere); Eroare (HdsEditorSateliti) cand nu
	merge (atunci nici tunerele nu se ating)."""
	S = _S()
	sateliti = S.citeste(cale)
	s = sateliti.sterge_satelit(poz)
	S.scrie(sateliti, cale)
	p = s.poz
	_jurnal("%s: satelitul %s (%s) sters la cererea omului" % (sateliti.cale, p, s.name))
	return s.name, scoate_de_la_tunere([p])


def _acelasi(a, b):
	try:
		return os.path.samefile(a, b)
	except OSError:
		return os.path.realpath(a) == os.path.realpath(b)


def cale_imagine(activ=None, copie=None):
	"""Lista satelitilor imaginii: COPIE_IMAGINE, altfel /etc/tuxbox/satellites.xml cand nucleul citeste alt fisier
	(lista straina pusa in /etc/enigma2). None cand nu e niciuna (lista straina a scris chiar peste /etc/tuxbox, pe o
	imagine fara copie)."""
	activ = activ or D.cale_sateliti()
	for c in ((copie,) if copie else (SATBASE_IMAGINE, COPIE_IMAGINE, D.SATELITI)):
		if c and os.access(c, os.R_OK) and not _acelasi(c, activ):
			return c
	return None


def _citeste_imagine(activ, copie):
	c = cale_imagine(activ, copie)
	if c is None:
		return None
	S = _S()
	try:
		return S.citeste(c)
	except S.Eroare as e:
		_jurnal("lista imaginii %s nu se poate citi: %s" % (c, e.mesaj() if hasattr(e, "mesaj") else e))
		return None


def adauga_din(sateliti, imagine, pozitii):
	"""Satelitii de pe `pozitii` din lista `imagine` pusi in `sateliti` (numai cei care lipsesc). -> pozitiile puse"""
	puse = []
	for p in sorted(pozitii, key=lambda x: x - 3600 if x > 1800 else x):
		if sateliti.gaseste(p) is not None:
			continue
		s = imagine.gaseste(p)
		if s is None:
			continue
		sateliti.adauga_satelit_din(s)
		puse.append(p)
	return puse


def cale_stare(cale=None):
	"""STARE pentru fisierul citit de nucleu (`cale`): in dosarul copiilor lui de siguranta."""
	return os.path.join(_S().dosar_copii(cale or D.cale_sateliti()), STARE_NUME)


def _semn(cale):
	"""Marimea si ora copiei imaginii, ca text ("" cand nu se poate afla)."""
	try:
		st = os.stat(cale)
	except OSError:
		return ""
	return "%d %d" % (st.st_size, int(st.st_mtime))


def _citeste_stare(cale, intreaga=True):
	"""-> {"semn": text, "crc": int, "ids": set de identitati (None cand intreaga=False)}; None cand lipseste sau e
	stricata (atunci toate transponderele imaginii sunt noi)."""
	try:
		f = open(cale, "r")
	except (IOError, OSError):
		return None
	with f:
		cap = f.readline().split()
		if len(cap) != 6 or " ".join(cap[:2]) != _ANTET_STARE:
			return None
		try:
			rez = {"semn": "%s %s" % (int(cap[2]), int(cap[3])), "crc": int(cap[4], 16), "ids": None}
			if intreaga:
				ids = set()
				for rand in f:
					parti = rand.split()
					if len(parti) == 5:
						ids.add(tuple(int(x) for x in parti))
				if len(ids) != int(cap[5]):
					return None               # scrisa pe jumatate: o luam de la capat
				rez["ids"] = ids
		except ValueError:
			return None
	return rez


def _scrie_stare(cale, semn, crc, ids):
	"""Scrierea sigura (.nou, fsync, rename) a STARE. Nu ridica (la urmatoarea pornire se reface)."""
	try:
		try:
			os.makedirs(os.path.dirname(cale))
		except OSError:
			pass
		randuri = ["%s %s %08x %d\n" % (_ANTET_STARE, semn or "0 0", crc & 0xFFFFFFFF, len(ids))]
		randuri.extend("%d %d %d %d %d\n" % i for i in sorted(ids))
		_S()._scrie_sigur(cale, "".join(randuri).encode("ascii"))
	except Exception as e:
		_jurnal("starea listei imaginii nu s-a scris (%s): %r" % (cale, e))


def identitati(sateliti):
	"""{(pozitie 0..3599, polarizare, frecventa kHz, is_id, t2mi_plp_id)} ale transponderelor din `sateliti`."""
	rez = set()
	for s in sateliti.lista:
		p = s.poz
		for tp in s.transpondere:
			i = tp._identitate()
			if i is not None:
				rez.add((p,) + i)
	return rez


def adauga_transpondere_noi(sateliti, imagine, cunoscute, goi=()):
	"""Transponderele din `imagine` care nu sunt in `cunoscute` (identitati), puse la satelitii pe care `sateliti` ii
	are deja (numai cele care lipsesc dupa regula dublurilor). -> [(pozitie, frecventa kHz, polarizare)] puse"""
	puse = []
	for si in imagine.lista:
		p = si.poz
		if p is None or sateliti.gaseste(p) is None:
			continue
		for tp in si.transpondere:
			i = tp._identitate()
			if i is None or ((p,) + i in cunoscute and p not in goi):
				continue
			if sateliti.adauga_transponder_din(p, tp) is not None:
				puse.append((p, i[1], i[0]))
	return puse


def _pozitii_goale(cale):
	"""Citire fara arbore de obiecte, cu validarea XML inclusiv pe calea SXE calda."""
	from xml.parsers import expat
	parser = expat.ParserCreate()
	adancime, sat, goi = [0], [None, None, False], set()
	def inceput(tag, atr):
		adancime[0] += 1
		if tag == "sat" and adancime[0] == 2:
			sat[:] = [_poz(atr.get("position")), adancime[0], False]
		elif tag == "transponder" and sat[1] is not None and adancime[0] == sat[1] + 1:
			sat[2] = True
	def sfarsit(tag):
		if tag == "sat" and adancime[0] == sat[1]:
			if sat[0] is not None and not sat[2]:
				goi.add(sat[0])
			sat[:] = [None, None, False]
		adancime[0] -= 1
	def refuza_dtd(*args):
		raise ValueError("DTD in lista satelitilor")
	parser.StartElementHandler, parser.EndElementHandler = inceput, sfarsit
	parser.StartDoctypeDeclHandler = refuza_dtd
	with open(cale, "rb") as stream:
		parser.ParseFile(stream)
	return goi


def _goi_de_completat(cale, stare, goi):
	"""Exceptia conservatoare pentru golirea din editor, fara a intercepta scrierile lui.
	O copie oarecare nu ajunge: stergerea prin API-ul real trebuie sa reproduca elementul gol octet cu octet.
	Retinem numai elementele goale recunoscute astfel; alte schimbari independente nu le anuleaza preferinta.
	"""
	import hashlib
	import json
	S = _S()
	marker = stare + ".goi"
	try:
		with open(marker, "rb") as stream:
			saved = json.loads(stream.read(512 * 1024))
		vechi = saved.get("goi", {}) if saved.get("versiune") == 1 else {}
		if not isinstance(vechi, dict):
			vechi = {}
	except (OSError, ValueError, AttributeError):
		vechi = {}
	if not goi and not vechi:
		return set(), None
	sateliti = S.citeste(cale)
	# Lista poate fi rescrisa intre parsarea rapida si aceasta citire.
	goi = {s.poz for s in sateliti.lista if s.poz in goi and not s.transpondere}
	def semn(sat, lista):
		parti = []
		sat._text(parti, lista.codare)
		return hashlib.sha256("".join(parti).encode(lista.codare, lista._erori)).hexdigest()
	amprente = {str(p): semn(sateliti.gaseste(p), sateliti) for p in goi}
	pastrate = {p: amprente[p] for p in amprente if vechi.get(p) == amprente[p]}
	if goi - set(int(p) for p in pastrate):
		copii = S.lista_copii(S.dosar_copii(cale))
		if copii:
			try:
				inainte = S.citeste(copii[0][1])
				for p in goi:
					s = inainte.gaseste(p)
					if s is not None and s.transpondere:
						for cheie, _tp in list(s.chei()):
							inainte.sterge_transponder(p, cheie)
						if semn(s, inainte) == amprente[str(p)]:
							pastrate[str(p)] = amprente[str(p)]
			except (S.Eroare, OSError):
				pass
	if pastrate != vechi:
		# Daca dovada nu poate fi pastrata, nu riscam sa anulam preferinta la pornirea urmatoare.
		S._scrie_sigur(marker, json.dumps({"versiune": 1, "goi": pastrate}, sort_keys=True).encode("ascii"))
	return goi - set(int(p) for p in pastrate), sateliti._original


def _fec1_cheie(position, values):
	"""Only the three old image rows; never infer a correction from frequency alone."""
	try:
		if int(position) % 3600 != 3550:
			return None
		expected = {"frequency": 12564000, "symbol_rate": 35300000, "polarization": 1,
			"system": 1, "modulation": 2, "pls_mode": 1, "pls_code": 131070}
		if any(int(values.get(k, -999)) != v for k, v in expected.items()):
			return None
		isi = int(values.get("is_id", -1))
		if isi in (1, 3, 5) and int(values.get("t2mi_plp_id", -1)) == -1:
			return str(isi)
	except (TypeError, ValueError):
		pass
	return None


def _fec1_lamedb(data, streams):
	"""Change just the FEC field, preserving every other byte of lamedb 3/4/5."""
	version = re.match(br"eDVB services /([345])/", data)
	if not version:
		return data
	v = int(version.group(1))
	pattern = (br"(?m)^(t:[^,\r\n]+,s:)([-0-9:]+)" if v == 5 else
		br"(?m)^([ \t]+s )([-0-9:]+)")
	def replace(match):
		parts = match.group(2).split(b":")
		offset = 0 if v == 3 else 1
		try:
			if len(parts) < 13 + offset or int(parts[3]) != 3:
				return match.group(0)
			values = dict(zip(("frequency", "symbol_rate", "polarization"), parts[:3]))
			for key, index in (("system", 6), ("modulation", 7), ("is_id", 10), ("pls_code", 11), ("pls_mode", 12)):
				values[key] = parts[index + offset]
			if len(parts) > 13 + offset:
				values["t2mi_plp_id"] = parts[13 + offset]
			if _fec1_cheie(parts[4], values) not in streams:
				return match.group(0)
		except (ValueError, IndexError):
			return match.group(0)
		parts[3] = b"2"
		return match.group(1) + b":".join(parts)
	if v in (3, 4):
		body, separator, tail = data.partition(b"\nend")
		return re.sub(pattern, replace, body) + separator + tail
	return re.sub(pattern, replace, data)


def migreaza_fec1(cale, copie, lamedb=None, stare=None):
	"""One-shot old image FEC migration, independent of the v1 identity-only merge state.
	Persist the old/new image FECs, including on receivers upgraded from .hds3.
	A later user change is never applied again. Backup or write failure leaves no marker.
	"""
	import json
	import stat
	S = _S()
	marker = (stare or cale_stare(cale)) + ".fec1"
	try:
		with open(marker, "r") as stream:
			saved = json.load(stream)
		if saved.get("version") == 1 and saved.get("image_fec") == 2 and saved.get("streams") == ["1", "3", "5"]:
			return False
	except (OSError, ValueError, AttributeError):
		pass
	image = S.citeste(copie)
	sat = image.gaseste(3550)
	streams = set()
	if sat is not None:
		for tp in sat.transpondere:
			key = _fec1_cheie(3550, dict(tp.atribute))
			if key is not None and tp.get("fec_inner") == "2":
				streams.add(key)
	if streams != set(("1", "3", "5")):
		return False  # The installed image must first contain the confirmed correction.
	user = S.citeste(cale)
	sat = user.gaseste(3550)
	changed = False
	if sat is not None:
		for tp in sat.transpondere:
			if _fec1_cheie(3550, dict(tp.atribute)) in streams and tp.get("fec_inner") == "3":
				tp._pune("fec_inner", "2")
				changed = True
	if changed:
		S.scrie(user, cale)
	db_changed = False
	db = lamedb or LAMEDB
	for path in (db, os.path.join(os.path.dirname(db), "lamedb5")):
		data = _citeste_octeti(path)
		if data is None:
			continue
		updated = _fec1_lamedb(data, streams)
		if updated == data:
			continue
		backup = path + ".hds-fec1.bak"
		if not os.path.exists(backup):
			S._scrie_sigur(backup, data, stat.S_IMODE(os.stat(path).st_mode))
		if _citeste_octeti(path) != data:
			raise IOError("channel database changed during FEC migration")
		S._scrie_sigur(path, updated, stat.S_IMODE(os.stat(path).st_mode))
		db_changed = True
	os.makedirs(os.path.dirname(marker), exist_ok=True)
	S._scrie_sigur(marker, json.dumps({"version": 1, "position": 3550, "frequency": 12564000,
		"symbol_rate": 35300000, "old_fec": 3, "image_fec": 2, "streams": sorted(streams)}).encode("ascii"))
	if changed or db_changed:
		_jurnal("FEC 5W: old image rows migrated once; XML/database backups preserved")
	return db_changed


def uneste_la_pornire(cale=None, copie=None, lamedb=None, setari=SETARI, stare=None, detalii=False, la_baza_schimbata=None):
	"""Din NimManager.readTransponders, inainte de eDVBDB.readSatellites: satelitii omului primesc transponderele noi ale
	listei imaginii (unire, o singura scriere, cu copie de siguranta). Din 0.8.0 (KGW9) se pun la loc din lista imaginii
	si satelitii folositi (porturile/LNB-urile active din `setari`; cu un tuner pe motor si pozitiile cu canale din
	`lamedb`) care lipsesc si nu sunt sterse de om (STERSE); un satelit sters de om ramane lipsa (vezi antetul). Nu ridica
	niciodata. -> pozitiile satelitilor pusi; cu detalii=True (pozitiile, transpondere puse: [(poz, kHz, pol)])"""
	try:
		puse, tp = _uneste(cale, copie, lamedb, setari, stare, la_baza_schimbata)
	except Exception as e:
		_jurnal("unirea cu lista imaginii nu a mers: %r" % (e,))
		puse, tp = [], []
	return (puse, tp) if detalii else puse


def _citeste_octeti(cale):
	try:
		with open(cale, "rb") as f:
			return f.read()
	except (IOError, OSError):
		return None


def _folosite_lipsa(are, cale_im, setari, lamedb):
	"""KGW9: pozitiile folosite (tunere; cu motor si canalele din lamedb) care lipsesc din `are` si nu sunt sterse de
	om. Tine STERSE la zi: prima data il face (vezi antetul), apoi scoate din el ce a pus omul inapoi."""
	refs, motor = folosite_de_tunere(setari)
	folosite = set(refs)
	if motor:
		folosite |= pozitii_lamedb(lamedb)
	# STERSE sta langa settings (pe receptor /etc/enigma2; pe PC, in probe, langa settings-ul probei)
	cale_st = STERSE if setari == SETARI else \
		os.path.join(os.path.dirname(os.path.abspath(setari)), os.path.basename(STERSE))
	sterse = citeste_sterse(cale_st)
	if sterse is None:
		# prima pornire cu KGW9: ce lipseste acum din lista (afara de tunere) a fost sters inainte, poate de om
		sterse = set(D.citeste_sateliti(cale_im)) - are - refs
		scrie_sterse(sterse, cale_st)
		if sterse:
			_jurnal("prima data: %d sateliti ai imaginii lipsa din lista, tinuti ca stersi" % len(sterse))
	else:
		inapoi = sterse & are
		if inapoi:
			sterse -= inapoi
			scrie_sterse(sterse, cale_st)
			_jurnal("pusi inapoi de om, scosi din cei stersi: %s" % ", ".join("%d" % p for p in sorted(inapoi)))
	return folosite - are - sterse


def _uneste(cale, copie, lamedb, setari, stare=None, la_baza_schimbata=None):
	cale = cale or D.cale_sateliti()
	pregateste_lista(cale, copie)
	if reface_lista_editor(cale, copie) and la_baza_schimbata is not None:
		la_baza_schimbata()
	if not os.access(cale, os.R_OK):
		return [], []                     # fara fisier nucleul nu are sateliti oricum; nu e cazul unei liste scurtate
	are = D.citeste_sateliti(cale)       # repede: numai etichetele <sat>
	if not are:
		return [], []                     # lista goala sau stricata nu e treaba unirii (nucleul nu o poate citi)
	cale_im = cale_imagine(cale, copie)
	if cale_im is None:
		return [], []
	stare = stare or cale_stare(cale)
	goi, vazut_goi = _goi_de_completat(cale, stare, _pozitii_goale(cale))
	try:
		if migreaza_fec1(cale, cale_im, lamedb, stare) and la_baza_schimbata is not None:
			la_baza_schimbata()
	except Exception as error:
		_jurnal("FEC migration postponed: %s" % type(error).__name__)
	# KGW9 (0.8.0): satelitii folositi care lipsesc si nu sunt stersi de om se pun la loc (vezi antetul)
	sat_lipsa = _folosite_lipsa(set(are), cale_im, setari, lamedb)
	if sat_lipsa:
		# numai ce are lista imaginii (citirea ieftina, etichetele <sat>): altfel nimic de pus si nicio citire intreaga
		sat_lipsa &= set(D.citeste_sateliti(cale_im))
	# transponderele noi: numai cand copia imaginii s-a schimbat de la unirea de dinainte (primul rand din STARE)
	semn = _semn(cale_im)
	cap = _citeste_stare(stare, intreaga=False)
	tp_de_vazut = cap is None or not semn or cap["semn"] != semn
	if not sat_lipsa and not tp_de_vazut and not goi:
		return [], []
	vechi = None
	date_im = crc = None
	if tp_de_vazut:
		date_im = _citeste_octeti(cale_im)
		if date_im is None:
			return [], []
		crc = zlib.crc32(date_im) & 0xFFFFFFFF
		vechi = _citeste_stare(stare) if cap is not None else None
		if vechi is not None and vechi["crc"] == crc:
			_scrie_stare(stare, semn, crc, vechi["ids"])   # acelasi cuprins, alta ora (pachetul pus din nou)
			tp_de_vazut = False
			if not sat_lipsa and not goi:
				return [], []
	S = _S()
	if tp_de_vazut:
		try:
			imagine = S.Sateliti(date_im, cale_im)
		except S.Eroare as e:
			_jurnal("lista imaginii %s nu se poate citi: %s" % (cale_im, e.mesaj() if hasattr(e, "mesaj") else e))
			return [], []
	else:
		imagine = _citeste_imagine(cale, cale_im)
		if imagine is None:
			return [], []
	if not sat_lipsa and _citeste_octeti(cale) == date_im:
		# lista omului e chiar lista imaginii: nimic de adaugat, numai identitatile tinute minte
		_scrie_stare(stare, semn, crc, identitati(imagine))
		return [], []
	try:
		sateliti = S.citeste(cale)
	except S.Eroare:
		return [], []
	if S._bine_format(sateliti._original) is False or S._bine_format(imagine._original) is False:
		return [], []
	# Clasificarea intentiei apartine exact fotografiei citite, nu altei liste instalate/salvate intre timp.
	if vazut_goi != sateliti._original:
		goi = set()
	else:
		goi &= {s.poz for s in sateliti.lista if not s.transpondere}
	puse = adauga_din(sateliti, imagine, sat_lipsa) if sat_lipsa else []
	# Calea calda repara numai satelitii goi; lista partiala isi pastreaza identitatile sterse.
	cunoscute = ((vechi or {}).get("ids") or set()) if tp_de_vazut else identitati(imagine)
	if tp_de_vazut:
		# Un pachet ulterior nu readuce transponderele publice sterse intre timp.
		import json
		try:
			with open(ISTORIC_LISTA_PUBLICA, "rb") as stream:
				public_state = json.load(stream)
			if public_state.get("v") != 1:
				raise ValueError("istoric public")
			cunoscute |= set(tuple(int(v) for v in x) for x in public_state["ids"])
		except FileNotFoundError:
			pass
	tp = adauga_transpondere_noi(sateliti, imagine, cunoscute, goi) if tp_de_vazut or goi else []
	copia = None
	if puse or tp:
		copia = S.scrie(sateliti, cale)  # Eroare: STARE ramane veche, se incearca din nou la urmatoarea pornire
	if tp_de_vazut:
		_scrie_stare(stare, semn, crc, identitati(imagine))
	if puse:
		_jurnal("%s: pusi la loc din lista imaginii %d sateliti cu canale sau la tunere (%s); copia: %s" %
			(cale, len(puse), ", ".join("%d" % p for p in puse), copia))
	if tp:
		_jurnal("%s: %d transpondere noi din lista imaginii (%s); copia: %s" %
			(cale, len(tp), ", ".join("%d:%d:%d" % x for x in tp[:20]) + (" ..." if len(tp) > 20 else ""), copia))
	return puse, tp


def reface_lista_editor(cale, copie=None):
	"""Lista regenerata de editor fara identitatea SatBase revine din copia imaginii."""
	date = _citeste_octeti(cale)
	if not date or b'<!--Created by E-Channelizer ' not in date[:4096] or b'SatBase' in date[:4096]:
		return False
	# Stergerile explicite din editorul imaginii raman ale utilizatorului.
	if citeste_sterse():
		return False
	cale_im = cale_imagine(cale, copie)
	publica = _citeste_octeti(cale_im) if cale_im else None
	if not publica or b'SatBase' not in publica[:4096]:
		return False
	S = _S()
	if not S.Sateliti(date, cale).lista:
		return False
	nou = S.Sateliti(publica, cale)
	if not nou.lista:
		return False
	# Scriitorul comun verifica fotografia si pastreaza copia inaintea inlocuirii.
	nou._original = date
	S.scrie(nou, cale)
	_jurnal('lista satelitilor regenerata de editor a revenit din copia SatBase')
	return True


def pregateste_lista(cale=None, copie=None):
	"""First boot after the package stopped owning /etc: never replace an existing user list."""
	cale = cale or D.cale_sateliti()
	if os.path.lexists(cale):
		return False
	source = copie or SATBASE_IMAGINE
	temporary = None
	try:
		data = _citeste_octeti(source)
		if not data or not _S().Sateliti(data, source).lista:
			return False
		folder = os.path.dirname(os.path.abspath(cale))
		os.makedirs(folder, exist_ok=True)
		fd, temporary = tempfile.mkstemp(prefix=".hds-satbase-", dir=folder)
		with os.fdopen(fd, "wb") as stream:
			stream.write(data)
			stream.flush()
			os.fsync(stream.fileno())
		os.chmod(temporary, 0o644)
		# Atomic publication without replacing a list created meanwhile.
		os.link(temporary, cale)
		_jurnal("lista SatBase initiala pregatita; listele existente raman ale utilizatorului")
		return True
	except FileExistsError:
		return False
	except Exception as error:
		_jurnal("lista initiala nu s-a putut pregati: %s" % type(error).__name__)
		return False
	finally:
		if temporary:
			try:
				os.unlink(temporary)
			except OSError:
				pass


def diferita_de_imagine(cale=None, copie=None, sateliti=None):
	"""True cand fisierul citit de nucleu (sau `sateliti`, lista tinuta de pagina web) nu e la fel cu lista imaginii
	(randul si butonul "Inapoi la lista imaginii"); False si cand nu e lista imaginii. Repede: marimile intai."""
	try:
		cale = cale or (sateliti.cale if sateliti is not None else None) or D.cale_sateliti()
		cale_im = cale_imagine(cale, copie)
		if cale_im is None:
			return False
		if sateliti is not None:
			date = sateliti._original if not sateliti.schimbari else sateliti.octeti()   # neschimbata: fara refacere
			return date != _citeste_octeti(cale_im)
		if os.path.getsize(cale) != os.path.getsize(cale_im):
			return True
		return _citeste_octeti(cale) != _citeste_octeti(cale_im)
	except Exception as e:
		_jurnal("comparatia cu lista imaginii: %r" % (e,))
		return False


def lista_imaginii(cale=None, copie=None):
	"""Lista imaginii ca obiect nescris, fara cale (scrie() o pune in fisierul citit de nucleu, cu copia de siguranta
	a listei omului; pagina web o tine pana la "Salvează satellites.xml"). -> Sateliti; Eroare (HdsEditorSateliti)
	cand lista imaginii lipseste sau nu se poate citi"""
	S = _S()
	cale_im = cale_imagine(cale or D.cale_sateliti(), copie)
	date = _citeste_octeti(cale_im) if cale_im else None
	if date is None:
		raise S.Eroare(S._t("Lista sateliților imaginii nu se găsește pe receptor."))
	return S.Sateliti(date, None)


def inapoi_la_imagine(cale=None, copie=None):
	"""Pentru editorul de pe televizor: fisierul citit de nucleu primeste lista imaginii intreaga (copia de siguranta a
	listei omului inainte; satelitii si transponderele puse de om se pierd, raman in copie). -> calea copiei (None:
	era deja lista imaginii); Eroare (HdsEditorSateliti) cand nu merge"""
	cale = cale or D.cale_sateliti()
	sat = lista_imaginii(cale, copie)
	copia = _S().scrie(sat, cale)
	_jurnal("%s: inapoi la lista imaginii, la cerere; copia: %s" % (cale, copia))
	return copia


def lipsa_din_imagine(sateliti=None, copie=None):
	"""Pozitiile satelitilor din lista imaginii care lipsesc din `sateliti` (implicit fisierul citit de nucleu), de la
	vest la est. Lista goala cand nu e lista imaginii. Repede (numai etichetele <sat>), ca editorul sa arate randul numai
	cand are rost."""
	try:
		activ = (sateliti.cale if sateliti is not None else None) or D.cale_sateliti()
		cale_im = cale_imagine(activ, copie)
		if cale_im is None:
			return []
		if sateliti is None:
			are = set(D.citeste_sateliti(activ))
		else:
			are = set(s.poz for s in sateliti.lista)
		return sorted((p for p in D.citeste_sateliti(cale_im) if p not in are), key=lambda x: x - 3600 if x > 1800 else x)
	except Exception as e:
		_jurnal("lipsa din imagine: %r" % (e,))
		return []


def pune_la_loc_toti(sateliti, copie=None):
	"""Toti satelitii listei imaginii care lipsesc pusi in `sateliti` (obiectul HdsEditorSateliti.Sateliti, nescris).
	-> pozitiile puse"""
	imagine = _citeste_imagine(sateliti.cale or D.cale_sateliti(), copie)
	if imagine is None:
		return []
	return adauga_din(sateliti, imagine, [s.poz for s in imagine.lista])


def pune_la_loc_si_scrie(copie=None):
	"""Pentru editorul de pe televizor: toti satelitii lipsa ai imaginii scrisi in fisierul citit de nucleu (copie de
	siguranta inainte). -> numarul satelitilor pusi; Eroare (HdsEditorSateliti) cand scrierea nu merge"""
	S = _S()
	sateliti = S.citeste()
	puse = pune_la_loc_toti(sateliti, copie)
	if puse:
		S.scrie(sateliti)
		_jurnal("pusi la loc din lista imaginii, la cerere: %d sateliti" % len(puse))
	return len(puse)


def uneste_lista_publica(imagine, istoric, cale=None, baza=None, sterse=None, publica=None, anulat=None):
	"""Lista publica descarcata: numai noutati, fara tunere, lamedb sau migrari.
	Istoricul cumulativ apara si stergerile cand un TP dispare/reapare la sursa.
	O tranzactie intrerupta se reia numai peste exact aceeasi lista a utilizatorului.
	"""
	import hashlib
	import json
	S = _S()
	cale = cale or D.cale_sateliti()
	user = S.citeste(cale)
	def sigiliu(date):
		return hashlib.sha256(date).hexdigest()
	def salveaza(stare):
		if anulat is not None and anulat():
			raise RuntimeError("actualizare oprita")
		os.makedirs(os.path.dirname(os.path.abspath(istoric)), exist_ok=True)
		S._scrie_sigur(istoric, json.dumps(stare, separators=(",", ":")).encode("ascii"))
	try:
		with open(istoric, "rb") as stream:
			state = json.load(stream)
		if state.get("v") != 1:
			raise ValueError("istoric")
		known = set(tuple(int(v) for v in x) for x in state["ids"])
		positions = set(int(p) for p in state["pozitii"])
	except FileNotFoundError:
		# Prima descarcare: lista instalata si STARE cunosc deja stergerile vechi.
		initial = _citeste_imagine(cale, baza)
		if initial is None:
			raise ValueError("lista de referinta lipseste")
		known = identitati(initial)
		known |= (_citeste_stare(cale_stare(cale)) or {}).get("ids") or set()
		positions = set(s.poz for s in initial.lista)
		state = {"v": 1}
	# Un istoric stricat nu se reseteaza: altfel ar readuce stergerile utilizatorului.
	current = sigiliu(user._original)
	st = os.stat(cale)
	file_sign = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]
	public = sigiliu(imagine._original)
	pending = state.get("in_curs") or {}
	new_ids = identitati(imagine) - known
	new_positions = set(s.poz for s in imagine.lista) - positions
	if pending.get("inainte") == current and pending.get("inainte_semn") == file_sign:
		new_ids |= set(tuple(x) for x in pending["ids"]) & identitati(imagine)
		new_positions |= set(pending["pozitii"]) & set(s.poz for s in imagine.lista)
	deleted = citeste_sterse(sterse or STERSE) or set()
	new_positions -= deleted
	added = adauga_din(user, imagine, new_positions)
	# API-ul existent pastreaza dublurile/rata/FEC ale utilizatorului.
	tps = adauga_transpondere_noi(user, imagine, identitati(imagine) - new_ids)
	state.update(ids=[list(x) for x in sorted(known | identitati(imagine))],
		pozitii=sorted(positions | set(s.poz for s in imagine.lista)))
	state["in_curs"] = {"sursa": public, "inainte": current, "inainte_semn": file_sign,
		"ids": [list(x) for x in sorted(new_ids)], "pozitii": sorted(new_positions)}
	# Intentia se scrie inaintea listei: o stergere facuta dupa intrerupere ramane.
	salveaza(state)
	if anulat is not None and anulat():
		raise RuntimeError("actualizare oprita")
	backup = (publica or S.scrie)(user, cale) if added or tps else None
	state.pop("in_curs", None)
	salveaza(state)
	return {"sateliti": len(added), "transpondere": len(tps), "copie": backup}
