# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCanalTinut.py: canalul la care se uita omul, tinut minte ca dupa orice repornire a interfetei receptorul sa
# porneasca pe el (InfoBarGenerics.startupService, alegerea "last": config.tv.lastservice).
#
# Lista de pe televizor (ChannelSelection.zap -> saveChannel) il tine minte singura. Canalele pornite pentru om pe alta
# cale il tin minte prin tine_minte(ref): zap-ul din web si din aplicatiile de telefon (HdsWebControl
# plugin.zapReferinta), temporizatorul de comutare si comutarea pentru o inregistrare (RecordTimer). Ca in lista:
#   - un canal TV: config.tv.lastservice;
#   - un post de radio: config.radio.lastservice (ultimul canal TV ramane; cu lista radio separata ca in lista,
#     postul nu devine "ultimul canal TV").
# Zap-urile facute de imagine pentru ea insasi (readucerea antenei, verificarea pe alte transpondere, scanarea,
# culegerea, cautarea semnalului, probele LNB) NU trec pe aici: canalul tinut minte ramane al omului.
#
# Pe disc: element.save() schimba numai memoria; /etc/enigma2/settings il scrie enigma2 la iesirea curata (mytest.py)
# si meniurile (bataia paznicului scrie la 10 s celelalte setari schimbate, dar lasa canalul cum e pe disc:
# Components/config.py, CHEI_CANAL). Ca canalul sa ramana si dupa o oprire fara iesire curata (paznicul care reporneste o interfata blocata,
# repornirea receptorului, curentul), NU se rescrie tot settings, ci numai canalul, intr-un fisier mic al lui
# (CALE_CANAL), scris sigur (fisier .nou, fsync, rename):
#   - numai dupa ce canalul tinut minte a ramas SCRIERE_DUPA_S secunde (60) pe ecran: ceasul o ia de la capat la
#     fiecare schimbare (si din lista), deci un sir de zap-uri rapide da o singura scriere, si numai cand canalul e altul
#     decat cel scris deja; o oprire fara iesire curata mai devreme porneste pe canalul de dinainte;
#   - inainte de orice repornire ceruta (Screens/Standby.TryQuitMainloop: actualizarea, /api/acceleration-restart, meniul,
#     repornirea pentru memorie), pe loc, oricat a stat canalul pe ecran.
# Fisierul are canalul si calea lui in lista (buchetul), TV si radio, plus "baza": canalul din settings in clipa
# scrierii. La pornirea interfetei (la_pornire, din InfoBarGenerics, inainte ca lista de canale sa fie facuta si
# inainte de primul zap) fisierul mic castiga numai cand e mai nou decat settings: canalul lui e altul, iar settings
# are inca baza lui (deci n-a mai fost scris dupa el). Fara ceas: la pornire ora receptorului poate fi gresita.
# Fisierul nu importa nimic din enigma2 la incarcare, ca probele de pe PC sa-l foloseasca cu falsi.

import os
import sys
import threading

SCRIERE_DUPA_S = 60
# Scrierea din ceas (dupa 60 s pe canal) merge pe un fir (TJB, 15.11.2026): pe flash-ul ocupat (o actualizare care scrie
# pachete) fsync a tinut firul interfetei 21,1 s (paznicul, SF8008 0.7.5, pachetul 2059). scrie_acum ramane pe loc
# (repornirea ceruta asteapta fisierul pe disc). False = tot pe firul apelantului (probele vechi).
FUNDAL = True
TIPURI_RADIO = (2, 10)      # tipul serviciului DVB: radio, radio AAC
CALE_CANAL = "/etc/enigma2/hds-ultimul-canal"
CALE_SETARI = "/etc/enigma2/settings"
# cheia din fisierul mic -> elementul din config (sectiunea, numele) si randul din settings
CHEI = (
	("tv", ("tv", "lastservice")),
	("tv_cale", ("tv", "lastroot")),
	("radio", ("radio", "lastservice")),
	("radio_cale", ("radio", "lastroot")),
)
# perechile canal / cale si baza lor (canalul din settings la scriere)
PARTI = (("tv", "tv_cale", "baza_tv"), ("radio", "radio_cale", "baza_radio"))

_ceas = [None]
_scris = [None]             # ce e acum in fisierul mic (dict), aflat o data
_lacat = threading.Lock()   # o singura scriere odata (firul din ceas si scrie_acum)
_de_scris = [None]          # (text, rand): ultima cerere a ceasului, luata de fir
_fir = [None]
_pornireCitita = None


def _jurnal(text):
	print("[HdsCanalTinut] %s" % text)


def _config():
	m = sys.modules.get("Components.config")
	if m is None:
		from Components import config as m
	return m


def _element(c, sectiune, nume):
	return getattr(getattr(c, sectiune), nume)


def e_radio(ref):
	"""Un post de radio DVB (tipul serviciului 2 sau 10); fluxurile si restul: nu."""
	try:
		return ref.type == 1 and ref.getData(0) in TIPURI_RADIO
	except Exception:
		return False


def tine_minte(ref):
	"""Canalul `ref` (eServiceReference) pornit pentru om in afara listei: ultimul canal, ca la zap-ul din lista
	(value + save(), in memorie), apoi scrierea fisierului mic programata. -> True cand s-a schimbat ceva."""
	try:
		if ref is None or not ref.valid():
			return False
		c = _config().config
		el = c.radio.lastservice if e_radio(ref) else c.tv.lastservice
		text = ref.toString()
		if el.value == text:
			return False
		el.value = text
		el.save()
		programeaza_scrierea()
		return True
	except Exception:
		_jurnal("tine minte: eroare")
		return False


# ---------------------------------------------------------------- fisierele

def _citeste_perechi(cale):
	"""Fisierul mic (cheie=valoare pe rand) -> dict; None cand lipseste sau nu se poate citi."""
	try:
		with open(cale, encoding="utf-8") as f:
			rez = {}
			for r in f:
				r = r.rstrip("\r\n")
				if "=" in r:
					k, v = r.split("=", 1)
					rez[k.strip()] = v.strip()
			return rez
	except (IOError, OSError, UnicodeDecodeError, ValueError):
		return None


def _din_setari():
	"""Canalele (si caile) din fisierul settings de pe disc; "" pentru ce lipseste (valoarea din fabrica)."""
	rez = dict((k, "") for k, _e in CHEI)
	nume = dict(("config.%s.%s=" % e, k) for k, e in CHEI)
	try:
		with open(CALE_SETARI, encoding="utf-8") as f:
			for r in f:
				for inceput, k in nume.items():
					if r.startswith(inceput):
						rez[k] = r[len(inceput):].rstrip("\r\n")
	except (IOError, OSError, UnicodeDecodeError):
		return None
	return rez


def _acum():
	"""Canalele si caile tinute minte acum (memoria)."""
	c = _config().config
	return dict((k, _element(c, *e).value or "") for k, e in CHEI)


def _scrie_sigur(cale, text):
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)   # rename atomic, peste fisierul vechi
	try:
		d = os.open(os.path.dirname(cale) or ".", os.O_RDONLY)
		try:
			os.fsync(d)
		finally:
			os.close(d)
	except (OSError, AttributeError):
		pass


def _cerere():
	"""(text, rand) pentru fisierul mic cand canalul (sau calea) tinut minte e altul decat cel scris, altfel None."""
	acum = _acum()
	if _scris[0] is None:
		_scris[0] = _citeste_perechi(CALE_CANAL) or {}
		if not _scris[0]:
			# fara fisier mic: ce e in settings e la zi pana la prima schimbare
			_scris[0] = _din_setari() or {}
	if all(_scris[0].get(k, "") == v for k, v in acum.items()):
		return None
	baza = _din_setari() or {}
	rand = dict(acum)
	rand["baza_tv"] = baza.get("tv", "")
	rand["baza_radio"] = baza.get("radio", "")
	return ("".join("%s=%s\n" % (k, rand[k]) for k in
		("tv", "tv_cale", "radio", "radio_cale", "baza_tv", "baza_radio")), rand)


def _scrie_cererile():
	"""Pe fir: scrie ultima cerere a ceasului, cat timp mai vin (o cerere noua in timpul scrierii ia locul celei vechi)."""
	while True:
		with _lacat:
			cerere, _de_scris[0] = _de_scris[0], None
			if cerere is None:
				_fir[0] = None
				return
			try:
				_scrie_sigur(CALE_CANAL, cerere[0])
				_scris[0] = cerere[1]
			except Exception:
				_jurnal("scrierea: eroare")


def scrie_daca_s_a_schimbat(fundal=False):
	"""Fisierul mic scris cand canalul (sau calea) tinut minte e altul decat cel din el. -> True la scriere (cu fundal si
	FUNDAL: scrierea pornita pe fir). Fara fundal (scrie_acum) asteapta intai firul, apoi scrie pe loc."""
	try:
		if fundal and FUNDAL:
			cerere = _cerere()
			if cerere is None:
				return False
			with _lacat:
				_de_scris[0] = cerere
				if _fir[0] is None:
					t = threading.Thread(target=_scrie_cererile, name="HdsCanalTinut")
					t.daemon = True
					_fir[0] = t
					t.start()
			return True
		with _lacat:
			_de_scris[0] = None
			cerere = _cerere()
			if cerere is None:
				return False
			_scrie_sigur(CALE_CANAL, cerere[0])
			_scris[0] = cerere[1]
			return True
	except Exception:
		_jurnal("scrierea: eroare")
		return False


def _scrie_din_ceas():
	scrie_daca_s_a_schimbat(fundal=True)


def programeaza_scrierea():
	"""Scrierea fisierului mic peste SCRIERE_DUPA_S secunde de la ultima schimbare (ceasul o ia de la capat la fiecare
	zap, deci canalul a ramas cel putin atat pe ecran)."""
	try:
		if _ceas[0] is None:
			from enigma import eTimer
			t = eTimer()
			t.callback.append(_scrie_din_ceas)
			_ceas[0] = t
		_ceas[0].start(SCRIERE_DUPA_S * 1000, True)
	except Exception:
		_jurnal("scrierea programata: eroare")


def scrie_acum():
	"""Inainte de o repornire ceruta (TryQuitMainloop): fisierul mic la zi, pe loc (settings il scrie enigma2 la iesire)."""
	try:
		if _ceas[0] is not None:
			_ceas[0].stop()
	except Exception:
		pass
	return scrie_daca_s_a_schimbat()


def la_pornire():
	"""La pornirea interfetei, inainte ca lista de canale sa fie facuta si inainte de primul zap: canalul (si calea lui)
	din fisierul mic, cand e mai nou decat cel din settings. -> lista partilor luate din fisierul mic ("tv", "radio")."""
	global _pornireCitita
	try:
		c = _config().config
	except Exception:
		_jurnal("pornire: eroare")
		return []
	if (_pornireCitita is not None and _pornireCitita[0] is c and
			_pornireCitita[1] == CALE_CANAL):
		return list(_pornireCitita[2])
	luate = []
	try:
		mic = _citeste_perechi(CALE_CANAL)
		if not mic:
			_pornireCitita = (c, CALE_CANAL, ())
			return luate
		for canal, cale, baza in PARTI:
			el = _element(c, *dict(CHEI)[canal])
			din_setari = el.value or ""
			nou = mic.get(canal, "")
			if not nou or nou == din_setari or mic.get(baza, "") != din_setari:
				continue
			el.value = nou
			el.save()
			if mic.get(cale):
				ec = _element(c, *dict(CHEI)[cale])
				ec.value = mic[cale]
				ec.save()
			luate.append(canal)
			_jurnal("pornire: %s din copia ultimului canal" % canal)
		_scris[0] = mic
		_pornireCitita = (c, CALE_CANAL, tuple(luate))
	except Exception:
		_jurnal("pornire: eroare")
	return luate
