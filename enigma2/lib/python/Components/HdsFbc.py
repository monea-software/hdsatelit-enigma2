# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only

"""FBC topology and physical input routing already requested via tuner settings."""

import re


OBISNUIT, RADACINA, LEGAT, ROL_NECUNOSCUT = range(4)


def _citeste(frontend, cheie):
	try:
		with open("/proc/stb/frontend/%d/%s" % (frontend, cheie), "r") as fisier:
			return fisier.read(256).strip()
	except (IOError, OSError, UnicodeError):
		return None


def _numar(text):
	try:
		valoare = int(text)
		return valoare if valoare >= 0 else None
	except (TypeError, ValueError):
		return None


def _radacini(text):
	"""Physical inputs from fbc_connect_choices. Two forms: "0 1" and, for Vu+ 4K drivers (Duo4K with 45308X
	FBC), "0=A, 1=B"; without the second form no demodulator was a root, routing stopped and all remained on input A
	(sety, Vu+ Duo4K, 10.11.2026: cable in A worked only with tuner B configured)."""
	if not text:
		return None
	text = text.strip()
	if re.match(r"^[0-9]+(?:\s+[0-9]+)*$", text):
		valori = frozenset(int(x) for x in text.split())
	elif re.match(r"^[0-9]+\s*=\s*[A-Za-z]+(?:\s*,?\s*[0-9]+\s*=\s*[A-Za-z]+)*$", text):
		valori = frozenset(int(x) for x in re.findall(r"([0-9]+)\s*=", text))
	else:
		return None
	return valori if valori and max(valori) < 8 else None


def descopera(tunere):
	"""Returns {frontend: (role, set_id)}. The name alone does not prove a link between tuners."""
	rezultat, grupe, fara_proc = {}, {}, {}
	for tuner in tunere:
		frontend = tuner.frontend_id
		if frontend is None or frontend < 0 or tuner.type not in ("DVB-S", "DVB-S2"):
			continue
		text_set = _citeste(frontend, "fbc_set_id")
		set_id = _numar(text_set)
		nume = (tuner.description or "").strip().lower()
		fbc_in_nume = re.search(r"\bfbc\b", nume) is not None
		rezultat[frontend] = (ROL_NECUNOSCUT if set_id is not None or fbc_in_nume else OBISNUIT, set_id)
		if set_id is not None:
			grupe.setdefault(set_id, []).append(frontend)
		elif text_set is None and fbc_in_nume:
			fara_proc.setdefault(nume, []).append(frontend)

	for set_id, frontends in grupe.items():
		frontends.sort()
		# For this API the set has eight demodulators. With an incomplete group we do not guess the local index.
		if len(frontends) != 8 or frontends[-1] - frontends[0] != 7:
			continue
		alegeri = []
		for frontend in frontends:
			text = _citeste(frontend, "fbc_connect_choices")
			if text is not None:
				alegeri.append(_radacini(text))
		if not alegeri or None in alegeri or any(x != alegeri[0] for x in alegeri):
			continue
		for index, frontend in enumerate(frontends):
			rezultat[frontend] = (RADACINA if index in alegeri[0] else LEGAT, set_id)

	for frontends in fara_proc.values():
		frontends.sort()
		# Reserve for old Vu+ drivers: only eight consecutive inputs, with the same explicit FBC name.
		# set_id remains unknown; this recognition does not authorize SEC command optimizations.
		if len(frontends) == 8 and frontends[-1] - frontends[0] == 7:
			for index, frontend in enumerate(frontends):
				rezultat[frontend] = (RADACINA if index < 2 else LEGAT, None)
	return rezultat


def _scrie(frontend, cheie, valoare):
	text = str(valoare)
	with open("/proc/stb/frontend/%d/%s" % (frontend, cheie), "w") as fisier:
		if fisier.write(text) != len(text):
			raise IOError("scriere proc incompleta")


CHEI = ("fbc_connect", "fbc_link")


def _grupa(tunere, set_id):
	"""The eight demodulators of the `set_id` set, in frontend order, or None when the set is not confirmed."""
	grupa = sorted((t for t in tunere if t.fbc_set_id == set_id), key=lambda t: t.frontend_id)
	if len(grupa) != 8 or any(
			t.fbc_role not in (RADACINA, LEGAT) or t.type not in ("DVB-S", "DVB-S2") for t in grupa):
		return None
	frontends = [t.frontend_id for t in grupa]
	if frontends != list(range(frontends[0], frontends[0] + 8)):
		return None
	return grupa


def _scriePereche(frontend, dorit):
	"""Writes fbc_connect and fbc_link, in that order, ALWAYS, even when /proc already shows the desired value:
	this is how OE-Alliance enigma2 does it (fbc.cpp SetProcFBCID, GPL-2.0; new code). Until 0.7.5 only what was
	different from the read value was written, and the GigaBlue driver (Quad 4K Pro, 45308X FBC) seems not to
	apply a value that was not written to it: /proc shows tuner A on 0 and B on 1, but B lost signal the same second A
	changed voltage or sent a motor command, and the motor jack remained without power
	(support 457322, 15.11.2026). Returns (success, old values); on error restores old values."""
	vechi = tuple(_numar(_citeste(frontend, cheie)) for cheie in CHEI)
	if vechi[0] is None or vechi[0] >= 8 or vechi[1] not in (0, 1):
		print("[HdsFbc] rutare refuzata pentru frontend %d: proc lipsa sau nevalid" % frontend)
		return False, vechi
	incercate = []
	try:
		for cheie, anterior, valoare in zip(CHEI, vechi, dorit):
			# Even the write that throws the exception may have partially reached the driver.
			incercate.append((cheie, anterior))
			_scrie(frontend, cheie, valoare)
		if tuple(_numar(_citeste(frontend, cheie)) for cheie in CHEI) != tuple(dorit):
			raise IOError("driverul nu a pastrat rutarea ceruta")
	except (IOError, OSError, ValueError) as eroare:
		print("[HdsFbc] rutarea frontend %d a esuat: %s" % (frontend, eroare))
		for cheie, anterior in reversed(incercate):
			try:
				_scrie(frontend, cheie, anterior)
				if _numar(_citeste(frontend, cheie)) != anterior:
					raise IOError("driverul nu a pastrat valoarea veche")
			except (IOError, OSError, ValueError) as revenire:
				print("[HdsFbc] revenire esuata frontend %d, %s: %s" % (frontend, cheie, revenire))
		return False, vechi
	return True, vechi


def ruteaza(tunere, sursa_slot, radacina_slot, legat=True):
	"""Put demodulator `sursa_slot` on root jack `radacina_slot`, in the same confirmed FBC set: fbc_connect = root
	location in set, fbc_link 1. Source can be a root (B linked to A) or a linked demodulator (C..H), like setTunerLinked
	-> UpdateFBCID and AddLink in OE-Alliance enigma2 (fbc.cpp, GPL-2.0; new code). Until 0.7.7, linked demodulators
	were skipped: C set to "loopthrough to B" received commands via B, but remained on jack A, so no signal with the
	cable in B. A linked demodulator has no jack of its own, so only linked. Writing also starts when the read value is
	already the desired one (_scriePereche)."""
	pe_slot = dict((t.slot, t) for t in tunere)
	sursa, radacina = pe_slot.get(sursa_slot), pe_slot.get(radacina_slot)
	if sursa is None or radacina is None:
		return False
	set_id = sursa.fbc_set_id
	if set_id is None or set_id < 0 or radacina.fbc_set_id != set_id:
		return False
	if radacina.fbc_role != RADACINA or sursa.fbc_role not in (RADACINA, LEGAT):
		return False
	if sursa.fbc_role == LEGAT and not legat:
		return False
	if (sursa_slot == radacina_slot) == bool(legat):
		return False
	grupa = _grupa(tunere, set_id)
	if grupa is None:
		return False
	index = [t.frontend_id for t in grupa].index(radacina.frontend_id)
	dorit = (index, int(bool(legat)))
	reusit, vechi = _scriePereche(sursa.frontend_id, dorit)
	if reusit:
		print("[HdsFbc] frontend %d: fbc_connect %d, fbc_link %d scrise (erau %s/%s)" % (
			sursa.frontend_id, dorit[0], dorit[1], vechi[0], vechi[1]))
	return reusit


LEGATURI_FARA_CABLU = ("equal", "satposdepends")


def capulLantului(tunere, slot, mod, legatDe, legatUnicable):
	"""FBC root whose jack the `slot` tuner uses when linked to another tuner, or None.

	Moving from the tuner to which `slot` is linked on links without their own cable: "loopthrough to" and Unicable linked, to
	any FBC tuner, plus "equal to" and "second cable of motorized LNB" to linked demodulators (C..H), which have no jack of their
	own. The first tuner with its own cable is the head: a simple or advanced root, or an "equal to" / "second cable" root (the
	second cable has its own jack; getRoot from NimManager also passed through it, towards another cable's jack). None when the
	chain exits the set, reaches a self-standing linked demodulator or a tuner without settings, or closes in a circle.
	`mod(s)`, `legatDe(s)` and `legatUnicable(s)` read configMode, connectedTo and the linked Unicable tuner (None if not)."""
	pe_slot = dict((t.slot, t) for t in tunere)
	sursa = pe_slot.get(slot)
	if sursa is None or sursa.fbc_set_id is None or sursa.fbc_set_id < 0:
		return None
	vazute = set([slot])
	nod = legatUnicable(slot) if mod(slot) == "advanced" else legatDe(slot)
	while nod is not None and nod not in vazute:
		vazute.add(nod)
		t = pe_slot.get(nod)
		if t is None or t.fbc_set_id != sursa.fbc_set_id or t.fbc_role not in (RADACINA, LEGAT):
			return None
		m = mod(nod)
		unicable = legatUnicable(nod) if m == "advanced" else None
		if m == "loopthrough" or (t.fbc_role == LEGAT and m in LEGATURI_FARA_CABLU):
			nod = legatDe(nod)
		elif unicable is not None:
			nod = unicable
		elif t.fbc_role == RADACINA and m in ("simple", "advanced") + LEGATURI_FARA_CABLU:
			return nod
		else:
			return None
	return None


def legatInNucleu(tuner, mod):
	"""True for a linked FBC demodulator (C..H) set to "equal to" or "second cable of motorized LNB": in the kernel it links
	to the head of the chain like a "loopthrough", so that all commands (voltage, tone, DiSEqC, motor) originate from the root
	holding the LNB. Until 0.7.7 it was a self-standing tuner: it sent them from its own demodulator, which does not hold the
	LNB, and the motor did not move; in OE-Alliance a linked demodulator cannot be set like that (only "FBC automatic" or SCR)
	and DiSEqC 1.2 on it becomes "none". The human's setting remains as written."""
	return getattr(tuner, "fbc_role", None) == LEGAT and mod in LEGATURI_FARA_CABLU


def _mod(tuner):
	try:
		return tuner.config.configMode.value
	except AttributeError:
		return None


def _unicableLegat(tuner):
	avansat = getattr(tuner.config, "advanced", None)
	conectat = getattr(avansat, "unicableconnected", None)
	return conectat is not None and bool(conectat.value)


def ruteazaIndependente(tunere):
	"""At each SecConfigure.update (and thus at boot, from SecConfigure.__init__), before links: each FBC demodulator
	that does not receive a link below receives default values, written ALWAYS, like OE-Alliance enigma2 (GPL-2.0, new code:
	at boot eFBCTunerManager, then at each reconfiguration sec.cpp clear() -> fbc.cpp SetDefaultFBCID): a root
	on its jack (fbc_connect = its location in set, fbc_link 0), and an unused linked demodulator (nothing connected)
	on 0 and 0. This way an input that has become independent again does not remain on the neighbor's cable, and
	the driver receives the value even when /proc already shows it (_writePair, support
	457322). Without the intermediate reset from clear(): a root that links below (loopthrough, linked Unicable)
	and a used linked demodulator remain for linkNIMs -> routes, so each receives a single pair of writes, with the
	final value. Returns how many demodulators received the write."""
	seturi = sorted(set(t.fbc_set_id for t in tunere if t.fbc_set_id is not None and t.fbc_set_id >= 0))
	scrise = 0
	for set_id in seturi:
		grupa = _grupa(tunere, set_id)
		if grupa is None:
			continue
		randuri = []
		for index, tuner in enumerate(grupa):
			mod = _mod(tuner)
			if mod is None:
				continue
			if tuner.fbc_role == RADACINA:
				if mod == "loopthrough" or (mod == "advanced" and _unicableLegat(tuner)):
					continue  # linkNIMs applies the explicit link below, without an intermediate reset.
				dorit = (index, 0)
			elif mod == "nothing":
				dorit = (0, 0)
			else:
				continue  # used linked demodulator: untouched, as before
			reusit, vechi = _scriePereche(tuner.frontend_id, dorit)
			if reusit:
				scrise += 1
			randuri.append("%d=%d/%d(era %s/%s)%s" % (tuner.frontend_id, dorit[0], dorit[1], vechi[0], vechi[1],
				"" if reusit else " ESUAT"))
		if randuri:
			print("[HdsFbc] setul %d, fbc_connect/fbc_link scrise ca la pornire: %s" % (set_id, " ".join(randuri)))
	return scrise
