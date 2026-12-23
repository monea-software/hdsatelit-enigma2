# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDSatelit 0.8.0 (LCN0412A, AS422/AS254, Vu+ Duo2): channel number as counted by old plugins (LCD4linux
# getNumber), from memory.
#
# Display plugins (LCD4linux 5.0.43, plugin.py getNumber) find the channel number by counting, at EVERY call, all services
# in all bouquets of the list (getBouquetList), with getNext/valid/flags/== on each, until they find it; when the open list is
# not a bouquet from the bouquet list (All, satellites, providers) or the channel is not there, they count them all and return
# None. With 224 of bouquets and 13.402 services, the interface thread stayed 3-39 s at each channel change (AS422, 04.12).
#
# numarCaInBuchete(ref) gives the SAME result as that count (same bouquet order, same mask isMarker | isDirectory, so
# without numbered signs and without alternative_number_mode, number accumulated over bouquets, None where it gives None),
# from an index built in steps on the interface thread. SWIG enumeration and stats yield control between operations:
# getContent on an entire bouquet cannot be interrupted. The key toCompareString = type + data + path remains that of
# the equality eServiceReference::operator==. The index is rebuilt only when something the count depends on has changed:
#   - bouquet version (Screens/ChannelSelection.hds_stare_numerotare_la_zi.versiune: reloadBouquets, plugin
#     bouquet calls, editable list addService/removeService/moveService), same as for list numbers;
#   - bouquet root (TV <-> Radio), multibouquet setting or other channel list;
#   - bouquet files (size and write time, checked at most once every PAUZA_FISIERE seconds): C++ scan and Fast Scan change
#     bouquets without version, but write them to disk (eBouquet::flushChanges). Plugins
# keep their function: their adaptation (Components/HdsAdaptariPluginuri.py) replaces it with this one; where the index
# cannot be made (list other than ChannelSelection, reference without toCompareString), their function is called.

import os
import time
import weakref

MASCA = 64 | 1          # eServiceReference.isMarker | eServiceReference.isDirectory, as in plugins
PAUZA_FISIERE = 2.0     # seconds between two bouquet file checks (a file stat; fast zaps do not rebuild them)
_index = None           # only the complete result can become _index
_lucru = None
_ceas = None
_esec = None
BUGET_PAS = 0.004       # cooperative: an individual SWIG/stat call cannot be interrupted
MAX_OPERATII_PAS = 128  # ceiling and when the clock does not advance between operations
PAUZA_PAS_MS = 1        # yield to the UI loop without a long pause after each bouquet


def _dosarConfig():
	try:
		from Tools.Directories import resolveFilename, SCOPE_CONFIG
		return resolveFilename(SCOPE_CONFIG)
	except Exception:
		return "/etc/enigma2/"


def _fisierBuchet(cale):
	"""The file of a bouquet from its path (FROM BOUQUET "userbouquet.x.tv" ORDER BY bouquet), or None."""
	try:
		i = cale.index('FROM BOUQUET "') + len('FROM BOUQUET "')
		j = cale.index('"', i)
	except (ValueError, AttributeError):
		return None
	nume = cale[i:j]
	return nume if nume and "/" not in nume else None


def _semnatura(fisiere):
	"""(size, write time) for each file; None for missing ones. Without reading the files."""
	semn = []
	for f in fisiere:
		try:
			st = os.stat(f)
			semn.append((st.st_size, st.st_mtime_ns))
		except OSError:
			semn.append(None)
	return tuple(semn)


def _versiuneBuchete():
	from Screens.ChannelSelection import hds_stare_numerotare_la_zi
	return getattr(hds_stare_numerotare_la_zi, "versiune", 0)


def _construieste(radacina, cheie, fisierRadacina, slab):
	"""Read bounded slices on the UI thread without retaining the channel list."""
	from enigma import eServiceCenter, eServiceReference
	inceput = time.monotonic()
	h = eServiceCenter.getInstance()
	pe_buchet, global_ = {}, {}
	dosar = _dosarConfig()
	fisiere = [os.path.join(dosar, fisierRadacina)] if fisierRadacina else []
	semne = []
	for f in fisiere:
		semne.extend(_semnatura([f]))
		yield
	# getBouquetList order and filtering, without getName for unused names.
	buchete = h.list(radacina) if cheie[1] else None
	yield
	numar = servicii = 0
	are = False
	while True:
		if cheie[1]:
			if buchete is None:
				break
			bouquet = buchete.getNext()
			yield
			if not bouquet.valid():
				break
			if not bouquet.flags & eServiceReference.isDirectory:
				continue
		else:
			bouquet = radacina
		info = h.info(bouquet)
		yield
		if info and bouquet.valid() and bouquet.flags & eServiceReference.isDirectory:
			are = True
			f = _fisierBuchet(bouquet.getPath())
			if f:
				f = os.path.join(dosar, f)
				fisiere.append(f)
				semne.extend(_semnatura([f]))
				yield
			lista = h.list(bouquet)
			yield
			if lista is not None:
				numere = {}
				citeste = getattr(lista, "hdsNumberRows", None)
				gata = False
				while not gata:
					if citeste is not None:
						lot, gata = citeste()
					else:
						# Older binaries expose only the single-row cursor.
						r = lista.getNext()
						yield
						if not r.valid():
							break
						lot = ((r.toCompareString(), r.flags),)
					for c, flags in lot:
						if not flags & MASCA:
							numar += 1
						numere.setdefault(c, numar)
						global_.setdefault(c, numar)
						servicii += 1
					yield
				pe_buchet.setdefault(bouquet.toCompareString(), []).append(numere)
				yield
		if not cheie[1]:
			break
	# Scans can write without version during construction.
	for f, semn in zip(fisiere, semne):
		if _semnatura([f])[0] != semn:
			raise RuntimeError("buchetele s-au schimbat in timpul indexarii")
		yield
	print("[HdsNumarCanalPlugin] indexul numerelor: %d buchete, %d servicii, %d ms" %
		(len(pe_buchet), servicii, int((time.monotonic() - inceput) * 1000)))
	return {"cheie": cheie, "lista": slab, "are": are, "pe_buchet": pe_buchet,
			"global": global_, "fisiere": fisiere, "semn": tuple(semne), "privit": time.monotonic()}


def _verifica(index):
	"""And the warm cache checks files in chunks, not all stats in one UI call."""
	for f, semn in zip(index["fisiere"], index["semn"]):
		if _semnatura([f])[0] != semn:
			return None
		yield
	return index


def _listaCurenta():
	from Screens.InfoBar import InfoBar
	return getattr(InfoBar.instance, "servicelist", None) if InfoBar and InfoBar.instance else None


def _valabil(lucru):
	lista = lucru["lista"]()
	return (lista is not None and _listaCurenta() is lista and
			_cheie(lista)[0] == lucru["cheie"])


def _pas():
	global _index, _lucru, _esec
	lucru = _lucru
	if lucru is None:
		return
	inceput = time.monotonic()
	try:
		if not _valabil(lucru):
			uita()
			return
		for _ in range(MAX_OPERATII_PAS):
			try:
				next(lucru["generator"])
			except StopIteration as gata:
				if _lucru is not lucru:
					return
				if not _valabil(lucru):
					uita()
					return
				if gata.value is None:
					lista = lucru["lista"]()
					cheie, fisier = _cheie(lista)
					_index = _lucru = None
					_programeaza(lista, cheie, fisier)
					return
				_index = gata.value
				_index["privit"] = time.monotonic()
				_lucru = _esec = None
				return
			if _lucru is not lucru:
				return
			if time.monotonic() - inceput >= BUGET_PAS:
				break
	except Exception as e:
		if _lucru is lucru:
			_index = _lucru = None
			_esec = (lucru["lista"], lucru["cheie"], time.monotonic())
		print("[HdsNumarCanalPlugin] index amanat: %r" % (e,))
	if _lucru is lucru:
		_ceas.start(PAUZA_PAS_MS, True)


def _programeaza(lista, cheie, fisierRadacina, index=None):
	global _index, _lucru, _ceas
	if _lucru is not None and _lucru["lista"]() is lista and _lucru["cheie"] == cheie:
		return
	if _esec and _esec[0]() is lista and _esec[1] == cheie and time.monotonic() - _esec[2] < PAUZA_FISIERE:
		return
	if _ceas is None:
		from enigma import eTimer
		_ceas = eTimer()
		_ceas.callback.append(_pas)
	_ceas.stop()
	slab = _slab(lista)
	_lucru = {"lista": slab, "cheie": cheie,
			"generator": _verifica(index) if index is not None else
				_construieste(lista.bouquet_root, cheie, fisierRadacina, slab)}
	# Only the previously validated complete index remains available during
	# verification. If a stat shows a change, _pas withdraws it before reconstruction.
	_index = index
	_ceas.start(PAUZA_PAS_MS, True)


def _slab(obiect):
	"""Weak reference to the channel list (the index does not keep it alive); the object itself where not possible."""
	try:
		return weakref.ref(obiect)
	except TypeError:
		return lambda: obiect


def _cheie(servicelist):
	"""What determines the bouquet list: its root, multibouquet setting, bouquet version (the channel list itself is compared
	separately, by reference, not by id: a new object can take the address of a deleted one)."""
	from Components.config import config
	radacina = servicelist.bouquet_root
	return (radacina.toString(), bool(config.usage.multibouquet.value), _versiuneBuchete()), \
		_fisierBuchet(radacina.getPath())


def _laZi(index, servicelist, cheie):
	"""Full cache within the LCN term; after the term it is verified incrementally."""
	return (index is not None and index["cheie"] == cheie and index["lista"]() is servicelist and
			time.monotonic() - index["privit"] < PAUZA_FISIERE)


def numarCaInBuchete(actservice, original=None):
	"""LCN contract; None until index completion, without the slow plugin loop.
	Only incompatible references/lists keep the original function.
	"""
	try:
		Servicelist = _listaCurenta()
		if Servicelist is None:
			uita()
			return None
		cheie_serviciu = actservice.toCompareString()
		cheie, fisierRadacina = _cheie(Servicelist)
	except Exception as e:
		print("[HdsNumarCanalPlugin] numaratoarea pluginului: %r" % (e,))
		return original(actservice) if original is not None else None
	try:
		index = _index
		if not _laZi(index, Servicelist, cheie):
			verifica = index if index is not None and index["lista"]() is Servicelist and index["cheie"] == cheie else None
			_programeaza(Servicelist, cheie, fisierRadacina, verifica)
			if verifica is None:
				return None
		if not index["are"]:
			return None
		actbouquet = Servicelist.getRoot()
		if actbouquet:
			for numere in index["pe_buchet"].get(actbouquet.toCompareString(), ()):
				n = numere.get(cheie_serviciu)
				if n is not None:
					return n
			return None
		return index["global"].get(cheie_serviciu)
	except Exception as e:
		print("[HdsNumarCanalPlugin] index indisponibil: %r" % (e,))
	return None


def uita():
	"""Cancels the index and the generation in progress, including after EXIT."""
	global _index, _lucru, _esec
	_index = _lucru = _esec = None
	if _ceas is not None:
		_ceas.stop()
