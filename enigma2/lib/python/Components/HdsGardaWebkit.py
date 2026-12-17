# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsGardaWebkit.py: garda "element GStreamer fara fabrica" pusa singura, la pornire, in biblioteca WebKit deja instalata,
# cand biblioteca e exact cea cunoscuta fara garda.
#
# DE CE (NVR0612A, din AS536 05.12.2026 Novaler 4K PRO 7b5adcf6; inainte AS406 Vu+ Solo4K, AS470/AS483): YouTube din Aplicatii
# (navigatorul WPE cu video pe placa) cadea la pornirea filmului, 4 din 4, in procesul web (JIT-CADERE, cod 3): in
# isBoardSink (peticul 0009 al WebKit-ului) un element GStreamer fara fabrica (NULL) era comparat cu fabrica placii. Reparatia
# din sursa e peticul 0040 (GNF0312A, ramura webkit-r10), care vine numai cu seria WebKit rara (WebKit se compileaza ore pe
# fiecare model), deci receptoarele cu biblioteca de acum o primeau numai pusa de mana in asistenta, iar o reinstalare o
# stergea. Biblioteca ARM libwpewebkit 2.54.0 (.bara1) e aceeasi pe toate placile ARM (sha256 b0da338e... pe Solo4K si pe
# Novaler), deci aceeasi garda se poate pune singura: peticul binar al AS406 (46 de probe, din as406-petic.json, R/AS536)
# schimba 3 locuri de aceeasi lungime (saltul spre o pestera de cod si antetul segmentului care o cuprinde).
#
# CUM: o data pe pornire, pe un fir separat (Components/HdsActualizari.porneste): se citesc numai cele cateva zeci de octeti
# de la locurile peticului. Deja puse -> nimic. Exact cele vechi -> o singura trecere prin fisier care face si suma
# originalului si copia peticita (fisier nou langa biblioteca), apoi, numai daca ambele sume sunt cele asteptate, copia ia
# locul bibliotecii cu os.replace (atomic: un navigator pornit isi pastreaza biblioteca veche pana iese). Orice alta
# biblioteca (alta constructie, cea cu peticul 0040 din sursa, o actualizare WebKit) -> nimic. Loc liber prea putin (marimea
# bibliotecii + REZERVA_OCTETI) -> nimic, se incearca la pornirea urmatoare. Purtarea navigatorului e neschimbata in rest.
#
# Fisierul nu importa enigma: probele de pe PC (teste/test_nvr0612a_garda_webkit_080.py) il folosesc direct.

import hashlib
import os

BIBLIOTECA = "/usr/lib/libWPEWebKit-2.0.so.1"
REZERVA_OCTETI = 16 * 1024 * 1024
BUCATA = 1 << 20

# GNF0312A / AS406: garda factory NULL pe libWPEWebKit-2.0.so.1.11.3, constructia ARM .bara1 (manifestul as406-petic.json)
PETICE = (
	{
		"nume": "GNF0312A factory NULL (AS406)",
		"original": "b0da338ee4ed0b14a4fecb65a5cc9bcd37437aadf62ba0e874c09da4646440bb",
		"nou": "107fd8d16289a49db54065f39dc1807db34d3dc3448d51af900add62d29e93c4",
		"schimbari": (
			(100, "e447fb03e447fb03", "3e48fb033e48fb03"),
			(49995904, "6de902be86b0cde90212b1f2", "dff804c0e74400bf5c670001"),
			(66799588, "00" * 90,
				"2de9004886b0cde90212abf678c1002815d0dde902bc4169bcfa8cf0cde904bc4fea501059b10846cde900c1a4f606c7009b00f101029a42"
				"18bf002002d006b0bde8008801990498aaf682c3b0fa80f04fea501006b0bde80088"),
		),
	},
)

DEJA, PUSA, ALTA, FARA_LOC, EROARE, LIPSA = "deja", "pusa", "alta", "fara-loc", "eroare", "lipsa"


def _log(text):
	print("[HdsGardaWebkit] %s" % text)


def _schimbari(petic):
	return [(off, bytes.fromhex(vechi), bytes.fromhex(nou)) for off, vechi, nou in petic["schimbari"]]


def _citesteLa(f, off, n):
	f.seek(off)
	return f.read(n)


def stare(cale, petic):
	"""DEJA (toate locurile au octetii noi), ALTA (nici vechi, nici noi peste tot) sau "vechi" (toate locurile au octetii
	vechi: candidat; suma intreaga se verifica la punere)."""
	sch = _schimbari(petic)
	with open(cale, "rb") as f:
		gasite = [_citesteLa(f, off, len(v)) for off, v, _n in sch]
	if all(g == n for g, (_o, _v, n) in zip(gasite, sch)):
		return DEJA
	if all(g == v for g, (_o, v, _n) in zip(gasite, sch)):
		return "vechi"
	return ALTA


def _copiePeticita(cale, tinta, petic):
	"""O trecere: (suma originalului, suma copiei) si copia scrisa in tinta, cu schimbarile puse."""
	sch = sorted(_schimbari(petic))
	h_vechi, h_nou = hashlib.sha256(), hashlib.sha256()
	poz = 0
	with open(cale, "rb") as f, open(tinta, "wb") as g:
		while True:
			b = f.read(BUCATA)
			if not b:
				break
			h_vechi.update(b)
			sfarsit = poz + len(b)
			if any(off < sfarsit and off + len(v) > poz for off, v, _n in sch):
				b = bytearray(b)
				for off, v, n in sch:
					for i in range(len(n)):
						j = off + i - poz
						if 0 <= j < len(b):
							b[j] = n[i]
				b = bytes(b)
			h_nou.update(b)
			g.write(b)
			poz = sfarsit
		g.flush()
		os.fsync(g.fileno())
	return h_vechi.hexdigest(), h_nou.hexdigest()


def pune(cale=BIBLIOTECA, petice=PETICE, liber=None):
	"""Garda pe biblioteca de la cale (legatura simbolica urmata). -> (DEJA | PUSA | ALTA | FARA_LOC | EROARE | LIPSA,
	numele peticului sau motivul). liber(dosar) -> octeti liberi (probele)."""
	try:
		reala = os.path.realpath(cale)
		# o copie ramasa de la o pornire oprita la jumatate (curent taiat in timpul copierii): ~68 MB in /usr/lib, stearsa
		try:
			os.remove(reala + ".hds-garda-nou")
			_log("copia ramasa %s.hds-garda-nou stearsa" % reala)
		except OSError:
			pass
		if not os.path.isfile(reala):
			return LIPSA, ""
		for petic in petice:
			s = stare(reala, petic)
			if s == DEJA:
				return DEJA, petic["nume"]
			if s != "vechi":
				continue
			dosar = os.path.dirname(reala)
			marime = os.path.getsize(reala)
			if liber is None:
				st = os.statvfs(dosar)
				disponibil = st.f_bavail * st.f_frsize
			else:
				disponibil = liber(dosar)
			if disponibil < marime + REZERVA_OCTETI:
				_log("loc liber prea putin langa %s (%d MB): garda la pornirea urmatoare" % (reala, disponibil // 1048576))
				return FARA_LOC, petic["nume"]
			tinta = reala + ".hds-garda-nou"
			try:
				vechi, nou = _copiePeticita(reala, tinta, petic)
				if vechi != petic["original"] or nou != petic["nou"]:
					os.remove(tinta)
					_log("%s: suma alta (%s), nimic schimbat" % (reala, vechi[:8]))
					return ALTA, petic["nume"]
				try:
					import shutil
					shutil.copystat(reala, tinta)
				except OSError:
					pass
				os.replace(tinta, reala)
			except BaseException:
				try:
					os.remove(tinta)
				except OSError:
					pass
				raise
			_log("garda %s pusa in %s (%s -> %s)" % (petic["nume"], reala, petic["original"][:8], petic["nou"][:8]))
			return PUSA, petic["nume"]
		return ALTA, ""
	except (IOError, OSError, ValueError) as e:
		_log("%s: %s" % (cale, e))
		return EROARE, str(e)


_pornita = []


def porneste():
	"""Din Components/HdsActualizari.porneste (mytest.py): pune() pe un fir separat, o data pe pornirea interfetei."""
	if _pornita:
		return
	try:
		from Components.HdsPazaModel import LucrareFundal
		_pornita.append(LucrareFundal(pune, lambda rez, eroare: _log("%r %s" % (rez, eroare or ""))))
	except Exception as e:
		_log("nu porneste: %r" % (e,))
