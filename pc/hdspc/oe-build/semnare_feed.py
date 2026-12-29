# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# semnare_feed.py: semnatura feedului de actualizari prin pachete (lotul semnare-actualizari, 13.10.2026), partea de pe
# PC si din WSL. Receptorul verifica numai cu Components/HdsSemnatura.py (hdsatelit-image), unde sunt cheile publice in
# care are incredere; aici sunt semnarea, cheile din dosarul privat si citirea inelului de chei al unei imagini.
# Il folosesc feed_actualizare.py (semneaza, semnatura, cheie), construieste-pachete.sh (prin el), publica_feed.py si
# cheie_semnare.py (unelte/stb). Cere biblioteca cryptography (Ed25519): pe PC 50.0.1, in WSL 46.0.5.
#
# Ce se semneaza: octetii lui stare.json, cu prefixul de scop al receptorului (HdsSemnatura.mesaj). stare.json tine
# sha256 pentru fiecare <arh>/Packages ("indexuri") si pentru fiecare .ipk ("pachete"), deci o singura semnatura acopera
# tot feedul, ca fisierul Release la apt. Semnatura sta langa el, in stare.json.sig:
#     hdsatelit-semnatura 1 stare.json
#     ed25519 <id cheie: primele 16 semne hex din sha256(cheia publica)> <semnatura de 64 de octeti, base64>
# cate un rand pentru fiecare cheie care semneaza (la rotire semneaza doua: cheia noua si cea veche).
#
# Cheile (le face si le roteste cheie_semnare.py): <dosarul privat>/semnare/, cu drepturi numai pentru utilizatorul
# Windows (dosarul privat e cel al cheii de proba, in afara git-ului; HDS_FEED_PRIVAT il muta):
#     chei-semnare.json   cheile publice si rolul lor; nimic secret
#     cheie-<id>.pem      cheia privata Ed25519 (PKCS#8); niciodata in git, in imagine, in linia de comanda sau in
#                         iesirea vreunui program
# Rolurile: principala (semneaza; exact una), veche (semneaza si ea, cat dureaza o rotire), rezerva (nu semneaza; pentru
# cand principala se pierde sau e furata), retrasa (nu mai semneaza), revocata (nu mai semneaza niciodata; id-ul ei sta
# in REVOCATE la receptor). Semneaza deci principala si cele vechi care au fisierul privat.

import base64
import binascii
import datetime
import hashlib
import importlib.machinery
import importlib.util
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile

AICI = os.path.dirname(os.path.abspath(__file__))
if os.name == "nt":
	_PRIVAT_IMPLICIT = "$HDS_RADACINA/copii-receptor-161/feed-privat"
	_IMAGINE_IMPLICITA = "$HDS_RADACINA/hdsatelit-image"
	_TMP_IMPLICIT = "$HDS_RADACINA/tools/tmp"
else:
	_PRIVAT_IMPLICIT = "$HDS_RADACINA/copii-receptor-161/feed-privat"
	_IMAGINE_IMPLICITA = "$HDS_RADACINA/hdsatelit-image"
	_TMP_IMPLICIT = None


def privat_implicit():
	return os.environ.get("HDS_FEED_PRIVAT") or _PRIVAT_IMPLICIT


def imagine_implicita():
	return os.environ.get("HDS_IMAGINE") or _IMAGINE_IMPLICITA


DOSAR = "semnare"
METADATE = "chei-semnare.json"
NUME_STARE = "stare.json"
NUME_SEMNATURA = "stare.json.sig"
SCOP_STARE = "stare.json"
# aceleasi ca in Components/HdsSemnatura.py (receptorul); probele verifica potrivirea
ANTET = "hdsatelit-semnatura 1"
PREFIX = b"HDSATELIT-SEMNATURA-1\x00"
ALGORITM = "ed25519"
ROLURI = ("principala", "veche", "rezerva", "retrasa", "revocata")
SEMNEAZA = ("principala", "veche")
CALE_INEL = "lib/python/Components/HdsSemnatura.py"
_ID = re.compile(r"^[0-9a-f]{16}\Z")
_SCOP = re.compile(r"^[A-Za-z0-9._\-]{1,64}\Z")
_contor = itertools.count(1)


def _ed():
	from cryptography.hazmat.primitives.asymmetric import ed25519
	from cryptography.hazmat.primitives import serialization
	return ed25519, serialization


def id_cheie(publica):
	return hashlib.sha256(publica).hexdigest()[:16]


def mesaj(scop, date):
	return PREFIX + scop.encode("ascii") + b"\x00" + date


def publica_bruta(cheie_privata):
	_e, ser = _ed()
	return cheie_privata.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)


# ---------------------------------------------------------------- formatul fisierului .sig

def text_semnatura(scop, semnaturi):
	"""Textul fisierului .sig pentru [(id, semnatura de 64 de octeti)]"""
	if not _SCOP.match(scop or ""):
		raise ValueError("scop %r" % scop)
	randuri = ["%s %s" % (ANTET, scop)]
	for ident, s in semnaturi:
		if not _ID.match(ident) or len(s) != 64:
			raise ValueError("semnatura rea pentru %r" % ident)
		randuri.append("%s %s %s" % (ALGORITM, ident, base64.b64encode(s).decode("ascii")))
	return "\n".join(randuri) + "\n"


def citeste_semnatura(text):
	"""(scop, [(id, semnatura)]); ValueError cand nu are forma (aceleasi reguli ca HdsSemnatura.citeste)"""
	if isinstance(text, bytes):
		text = text.decode("ascii")
	randuri = [r.strip() for r in text.split("\n")]
	randuri = [r for r in randuri if r and not r.startswith("#")]
	if not randuri:
		raise ValueError("fisier gol")
	parti = randuri[0].split(" ")
	if len(parti) != 3 or " ".join(parti[:2]) != ANTET or not _SCOP.match(parti[2]):
		raise ValueError("antet")
	semnaturi = []
	for r in randuri[1:]:
		p = r.split(" ")
		if len(p) != 3 or p[0] != ALGORITM or not _ID.match(p[1]):
			raise ValueError("rand")
		s = base64.b64decode(p[2].encode("ascii"), validate=True)
		if len(s) != 64:
			raise ValueError("lungime")
		semnaturi.append((p[1], s))
	if not semnaturi:
		raise ValueError("fara semnaturi")
	return parti[2], semnaturi


def semneaza(date, scop, chei):
	"""Textul .sig pentru `date`, semnat cu fiecare cheie din [(id, rol, cheie_privata)]"""
	semnaturi = []
	for ident, _rol, k in chei:
		if id_cheie(publica_bruta(k)) != ident:
			raise ValueError("cheia %s nu are id-ul ei" % ident)
		semnaturi.append((ident, k.sign(mesaj(scop, date))))
	return text_semnatura(scop, semnaturi)


def verifica_simplu(date, text, scop, publice):
	"""(bun, motiv) cu cheile publice date ({id: 32 de octeti}); pentru cand inelul imaginii nu se gaseste"""
	ed, _s = _ed()
	from cryptography.exceptions import InvalidSignature
	try:
		scop_f, semnaturi = citeste_semnatura(text)
	except (ValueError, UnicodeError, binascii.Error) as e:
		return False, "semnatura nu se poate citi (%s)" % e
	if scop_f != scop:
		return False, "semnatura e pentru %s, nu %s" % (scop_f, scop)
	for ident, s in semnaturi:
		if ident in publice:
			try:
				ed.Ed25519PublicKey.from_public_bytes(publice[ident]).verify(s, mesaj(scop, date))
				return True, ident
			except InvalidSignature:
				return False, "semnatura cheii %s nu se potriveste" % ident
	return False, "nicio cheie cunoscuta (%s)" % ", ".join(i for i, _s in semnaturi)


# ---------------------------------------------------------------- cheile din dosarul privat

def dosar_chei(privat=None):
	return os.path.join(privat or privat_implicit(), DOSAR)


def citeste_metadate(privat=None):
	"""{'chei': [{'id', 'publica', 'rol', 'creata', 'nota'}]} din chei-semnare.json; gol cand lipseste"""
	cale = os.path.join(dosar_chei(privat), METADATE)
	try:
		with open(cale, "r", encoding="utf-8") as f:
			d = json.load(f)
	except (OSError, ValueError):
		return {"chei": []}
	if not isinstance(d, dict) or not isinstance(d.get("chei"), list):
		raise ValueError("%s nu are forma buna" % cale)
	for x in d["chei"]:
		if not _ID.match(str(x.get("id", ""))) or x.get("rol") not in ROLURI:
			raise ValueError("%s: intrare rea %r" % (cale, x.get("id")))
		if id_cheie(binascii.unhexlify(x.get("publica", ""))) != x["id"]:
			raise ValueError("%s: cheia publica nu are id-ul %s" % (cale, x["id"]))
	if [x["rol"] for x in d["chei"]].count("principala") > 1:
		raise ValueError("%s: mai multe chei principale" % cale)
	return d


def scrie_metadate(d, privat=None):
	cale = os.path.join(dosar_chei(privat), METADATE)
	with open(cale + ".nou", "w", encoding="utf-8", newline="\n") as f:
		json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
		f.write("\n")
	os.replace(cale + ".nou", cale)


def cale_privata(ident, privat=None):
	return os.path.join(dosar_chei(privat), "cheie-%s.pem" % ident)


def incarca_privata(ident, privat=None):
	"""Cheia privata `ident` din fisierul ei (verificata: cheia publica are chiar acest id); None cand fisierul lipseste"""
	_e, ser = _ed()
	cale = cale_privata(ident, privat)
	if not os.path.isfile(cale):
		return None
	with open(cale, "rb") as f:
		k = ser.load_pem_private_key(f.read(), password=None)
	if id_cheie(publica_bruta(k)) != ident:
		raise ValueError("fisierul %s nu e al cheii %s" % (os.path.basename(cale), ident))
	return k


def chei_care_semneaza(privat=None):
	"""[(id, rol, cheie_privata)]: principala intai, apoi cele vechi care au fisierul privat. ValueError cand nu exista
	cheie principala sau fisierul ei lipseste."""
	d = citeste_metadate(privat)
	rez = []
	for rol in SEMNEAZA:
		for x in d["chei"]:
			if x["rol"] != rol:
				continue
			k = incarca_privata(x["id"], privat)
			if k is None:
				if rol == "principala":
					raise ValueError("lipseste fisierul privat al cheii principale %s (restaureaza-l din copia cifrata: "
						"cheie_semnare.py restaureaza)" % x["id"])
				continue
			rez.append((x["id"], rol, k))
	if not rez or rez[0][1] != "principala":
		raise ValueError("nu exista cheie principala in %s (python cheie_semnare.py fa)" % dosar_chei(privat))
	return rez


def chei_publice(privat=None, roluri=("principala", "veche", "rezerva", "retrasa")):
	"""{id: cheia publica} din chei-semnare.json, fara cele revocate"""
	return dict((x["id"], binascii.unhexlify(x["publica"])) for x in citeste_metadate(privat)["chei"]
		if x["rol"] in roluri)


# ---------------------------------------------------------------- inelul de chei al imaginii (receptorul)

def incarca_inel(cale):
	"""Modulul Components/HdsSemnatura.py dintr-un fisier (de la o comitere a imaginii, scos cu git show); None cand
	fisierul lipseste sau e gol (o comitere de dinainte de semnare)."""
	if not cale or not os.path.isfile(cale) or os.path.getsize(cale) == 0:
		return None
	nume = "HdsSemnatura_inel_%d" % next(_contor)
	incarcator = importlib.machinery.SourceFileLoader(nume, cale)
	spec = importlib.util.spec_from_file_location(nume, cale, loader=incarcator)
	m = importlib.util.module_from_spec(spec)
	incarcator.exec_module(m)
	for x in ("verifica", "inel", "text_motiv", "mesaj", "PREFIX", "ANTET"):
		if not hasattr(m, x):
			raise ValueError("%s nu e inelul de chei al receptorului (lipseste %s)" % (cale, x))
	if m.PREFIX != PREFIX or m.ANTET != ANTET:
		raise ValueError("%s are alt format de semnatura decat uneltele" % cale)
	return m


def _tmp():
	d = os.environ.get("HDS_TMP") or _TMP_IMPLICIT
	if d:
		os.makedirs(d, exist_ok=True)
	return d


def inel_pentru(commit=None, imagine=None):
	"""(modulul inelului sau None, de unde). HDS_INEL_CHEI (un fisier) are intaietate (probele); altfel, cu `commit`,
	inelul imaginii de la acea comitere (git show), fara, cel din dosarul de lucru al imaginii."""
	env = os.environ.get("HDS_INEL_CHEI")
	if env:
		return incarca_inel(env), "HDS_INEL_CHEI (%s)" % env
	imagine = imagine or imagine_implicita()
	if commit:
		r = subprocess.run(["git", "-c", "safe.directory=*", "-C", imagine, "show", "%s:%s" % (commit, CALE_INEL)],
			stdout=subprocess.PIPE, stderr=subprocess.PIPE)
		if r.returncode or not r.stdout:
			return None, "imaginea de la %s nu are %s" % (commit[:10], CALE_INEL)
		fd, cale = tempfile.mkstemp(prefix="hds-inel-", suffix=".py", dir=_tmp())
		try:
			with os.fdopen(fd, "wb") as f:
				f.write(r.stdout)
			return incarca_inel(cale), "inelul imaginii de la %s" % commit[:10]
		finally:
			os.remove(cale)
	cale = os.path.join(imagine, CALE_INEL)
	return incarca_inel(cale), "inelul din %s" % cale


def verifica_cheile(inel=None, privat=None):
	"""(mesaje, greseli) pentru constructie: cheile care semneaza se incarca, iar cheia principala e in inelul imaginii
	construite (altfel receptoarele care o instaleaza n-ar mai primi actualizarile urmatoare, semnate cu ea)."""
	mesaje, greseli = [], []
	try:
		chei = chei_care_semneaza(privat)
	except (ValueError, OSError) as e:
		return mesaje, [str(e)]
	for ident, rol, _k in chei:
		mesaje.append("cheia %s (%s) semneaza" % (ident, rol))
	if inel is None:
		mesaje.append("ATENTIE: imaginea nu are inelul de chei (Components/HdsSemnatura.py): receptoarele cu ea nu "
			"verifica semnatura; feedul se semneaza totusi")
		return mesaje, greseli
	de_incredere = inel.inel()
	principala = chei[0][0]
	if principala not in de_incredere:
		greseli.append("cheia principala %s nu e in inelul imaginii (CHEI din HdsSemnatura.py, sau e in REVOCATE): "
			"receptoarele care instaleaza actualizarea n-ar mai primi urmatoarele" % principala)
	else:
		mesaje.append("inelul imaginii are cheia principala %s (%d chei de incredere)" % (principala, len(de_incredere)))
	return mesaje, greseli


# ---------------------------------------------------------------- dosarul feedului

def _feed():
	sys.path.insert(0, AICI)
	import feed_actualizare
	return feed_actualizare


def verifica_dosar_semnat(dosar, inel=None, privat=None):
	"""Lista greselilor (goala = bun): stare.json.sig se potriveste cu stare.json, verificat cu inelul imaginii (chiar
	codul receptorului) sau, fara el, cu cheile publice din dosarul privat."""
	try:
		with open(os.path.join(dosar, NUME_STARE), "rb") as f:
			date = f.read()
		with open(os.path.join(dosar, NUME_SEMNATURA), "rb") as f:
			text = f.read()
	except OSError as e:
		return ["%s: %s" % (os.path.basename(getattr(e, "filename", "") or NUME_SEMNATURA), e.strerror or e)]
	if inel is not None:
		bun, motiv, ident = inel.verifica(date, text, SCOP_STARE)
		return [] if bun else ["semnatura nu trece inelul imaginii: %s" % inel.text_motiv(motiv, ident)]
	bun, motiv = verifica_simplu(date, text, SCOP_STARE, chei_publice(privat))
	return [] if bun else ["semnatura: %s" % motiv]


def semneaza_dosar(dosar, privat=None, inel=None):
	"""Semneaza stare.json din `dosar` (stare.json.sig), rescrie md5-feed.txt si verifica. (id-urile cheilor, greseli)"""
	F = _feed()
	chei = chei_care_semneaza(privat)
	with open(os.path.join(dosar, NUME_STARE), "rb") as f:
		date = f.read()
	text = semneaza(date, SCOP_STARE, chei)
	cale = os.path.join(dosar, NUME_SEMNATURA)
	with open(cale + ".nou", "w", encoding="ascii", newline="\n") as f:
		f.write(text)
	os.replace(cale + ".nou", cale)
	F.scrie_md5(dosar)
	return [i for i, _r, _k in chei], verifica_dosar_semnat(dosar, inel, privat)


def acum():
	return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
