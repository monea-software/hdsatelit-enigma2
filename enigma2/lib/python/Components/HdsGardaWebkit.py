# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsGardaWebkit.py: "GStreamer element without factory" guard placed by itself, at boot, in the already installed WebKit library, when
# the library is exactly the one known without the guard.
#
# WHY (NVR0612A, from AS536 05.12.2026 Novaler 4K PRO 7b5adcf6; before AS406 Vu+ Solo4K, AS470/AS483): YouTube from Applications (WPE
# browser with video on board) crashed at movie start, 4 from 4, in the web process (JIT-CRASH, code 3): in isBoardSink
# (the 0009 patch of the WebKit) a GStreamer element without a factory (NULL) was compared with the board's factory. The source repair
# is the 0040 patch (GNF0312A, webkit-r10 branch), which comes only with the rare WebKit series (WebKit compiles for hours on
# each model), so receivers with the current library received it only manually placed in support, and a reinstallation deleted
# it. The ARM libwpewebkit 2.54.0 (.bara1) library is the same on all ARM boards (sha256 b0da338e... on Solo4K and on Novaler),
# so the same guard can be placed by itself: the binary patch of the AS406 (46 of tests, from as406-petic.json, R/AS536)
# changes 3 places of the same length (the jump to a code cave and the header of the segment containing it).
#
# HOW: once per boot, on a separate thread (Components/HdsActualizari.start): only the few dozen bytes from the patch locations
# are read. Already placed -> nothing. Exactly the old ones -> a single pass through the file that also calculates
# the original's sum and the patched copy (new file next to the library), then, only if both sums are the expected ones, the
# copy takes the library's place with os.replace (atomic: a running browser keeps its old library until it exits). Any
# other library (another build, the one with the 0040 patch from source, a WebKit update) -> nothing. Too little free space
# (library size + REZERVA_OCTETI) -> nothing, it tries at the next boot. The browser's behavior is otherwise unchanged.
#
# The file does not import enigma: PC probes (tests/test_nvr0612a_garda_webkit_080.py) use it directly.

import hashlib
import os

BIBLIOTECA = "/usr/lib/libWPEWebKit-2.0.so.1"
REZERVA_OCTETI = 16 * 1024 * 1024
BUCATA = 1 << 20

# GNF0312A / AS406: NULL factory guard on libWPEWebKit-2.0.so.1.11.3, ARM .bara1 build (as406-petic.json manifest)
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
	"""ALREADY (all places have the new bytes), OTHER (neither old nor new everywhere) or "old" (all places have the old
	bytes: candidate; full sum is verified upon placement)."""
	sch = _schimbari(petic)
	with open(cale, "rb") as f:
		gasite = [_citesteLa(f, off, len(v)) for off, v, _n in sch]
	if all(g == n for g, (_o, _v, n) in zip(gasite, sch)):
		return DEJA
	if all(g == v for g, (_o, v, _n) in zip(gasite, sch)):
		return "vechi"
	return ALTA


def _copiePeticita(cale, tinta, petic):
	"""One pass: (original sum, copy sum) and the copy written to the target, with the changes applied."""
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
	"""Guard on the library at path (symbolic link followed). -> (ALREADY | SET | OTHER | FARA_LOC | ERROR |
	MISSING, patch name or motive). free(folder) -> free bytes (probes)."""
	try:
		reala = os.path.realpath(cale)
		# a copy left from a half-stopped startup (power cut during copy): ~68 MB in /usr/lib, deleted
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
	"""From Components/HdsActualizari.porneste (mytest.py): pune() on a separate thread, once per interface startup."""
	if _pornita:
		return
	try:
		from Components.HdsPazaModel import LucrareFundal
		_pornita.append(LucrareFundal(pune, lambda rez, eroare: _log("%r %s" % (rez, eroare or ""))))
	except Exception as e:
		_log("nu porneste: %r" % (e,))
