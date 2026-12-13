# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDSatelit 0.8.0 (LCN0412A, AS422/AS254, Vu+ Duo2): numarul canalului asa cum il numara pluginurile vechi (LCD4linux
# getNumber), din memorie.
#
# Pluginurile de afisaj (LCD4linux 5.0.43, plugin.py getNumber) afla numarul canalului numarand, la FIECARE apel, toate
# serviciile din toate buchetele listei (getBouquetList), cu getNext/valid/flags/== pe fiecare, pana dau de el; cand lista
# deschisa nu e un buchet din lista buchetelor (Toate, sateliti, furnizori) sau canalul nu e acolo, le numara pe toate si dau
# None. Cu 224 de buchete si 13.402 servicii, firul interfetei statea 3-39 s la fiecare schimbare de canal (AS422, 04.12).
#
# numarCaInBuchete(ref) da ACELASI rezultat ca acea numaratoare (aceeasi ordine a buchetelor, aceeasi masca isMarker |
# isDirectory, deci fara semnele numerotate si fara alternative_number_mode, numarul cumulat peste buchete, None unde ea da
# None), dintr-un index construit in pasi pe firul interfetei. Enumerarea SWIG si stat-urile cedeaza controlul intre
# operatii: getContent pe un buchet intreg nu poate fi intrerupt. Cheia toCompareString = type + data + path ramane cea
# a egalitatii eServiceReference::operator==. Indexul se reface numai cand s-a schimbat ceva de care depinde numaratoarea:
#   - versiunea buchetelor (Screens/ChannelSelection.hds_stare_numerotare_la_zi.versiune: reloadBouquets, apelurile de
#     buchete ale pluginurilor, lista editabila addService/removeService/moveService), aceeasi ca la numerele listei;
#   - radacina buchetelor (TV <-> Radio), setarea multibouquet sau alta lista de canale;
#   - fisierele buchetelor (marimea si ora scrierii, privite cel mult o data la PAUZA_FISIERE secunde): scanarea si Fast Scan
#     din C++ schimba buchetele fara versiune, dar le scriu pe disc (eBouquet::flushChanges).
# Pluginurile isi pastreaza functia lor: adaptarea lor (Components/HdsAdaptariPluginuri.py) o inlocuieste cu aceasta; unde
# indexul nu se poate face (alta lista decat ChannelSelection, referinta fara toCompareString), se cheama functia lor.

import os
import time
import weakref

MASCA = 64 | 1          # eServiceReference.isMarker | eServiceReference.isDirectory, ca in pluginuri
PAUZA_FISIERE = 2.0     # secunde intre doua priviri ale fisierelor buchetelor (un stat pe fisier; zap-urile repezi nu le refac)
_index = None           # numai rezultatul complet poate deveni _index
_lucru = None
_ceas = None
_esec = None
BUGET_PAS = 0.004       # cooperativ: un apel SWIG/stat individual nu poate fi intrerupt
MAX_OPERATII_PAS = 128  # plafon si cand ceasul nu avanseaza intre operatii
PAUZA_PAS_MS = 1        # cedeaza buclei UI fara pauza lunga dupa fiecare buchet


def _dosarConfig():
	try:
		from Tools.Directories import resolveFilename, SCOPE_CONFIG
		return resolveFilename(SCOPE_CONFIG)
	except Exception:
		return "/etc/enigma2/"


def _fisierBuchet(cale):
	"""Fisierul unui buchet din calea lui (FROM BOUQUET "userbouquet.x.tv" ORDER BY bouquet), sau None."""
	try:
		i = cale.index('FROM BOUQUET "') + len('FROM BOUQUET "')
		j = cale.index('"', i)
	except (ValueError, AttributeError):
		return None
	nume = cale[i:j]
	return nume if nume and "/" not in nume else None


def _semnatura(fisiere):
	"""(marime, ora scrierii) pentru fiecare fisier; None pentru cele care lipsesc. Fara citirea fisierelor."""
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
	"""Operatii mici pe firul UI; generatorul nu retine lista de canale.
	getContent pe un buchet intreg nu poate fi intrerupt, de aceea enumeram.
	Cheia toCompareString pastreaza egalitatea type + data + path din LCN.
	"""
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
	# Ordinea si filtrarea getBouquetList, fara getName pentru nume nefolosite.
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
				while True:
					r = lista.getNext()
					yield
					if not r.valid():
						break
					c = r.toCompareString()
					if not r.flags & MASCA:
						numar += 1
					numere.setdefault(c, numar)
					global_.setdefault(c, numar)
					servicii += 1
					yield
				pe_buchet.setdefault(bouquet.toCompareString(), []).append(numere)
				yield
		if not cheie[1]:
			break
	# Scanarile pot scrie fara versiune in timpul construirii.
	for f, semn in zip(fisiere, semne):
		if _semnatura([f])[0] != semn:
			raise RuntimeError("buchetele s-au schimbat in timpul indexarii")
		yield
	print("[HdsNumarCanalPlugin] indexul numerelor: %d buchete, %d servicii, %d ms" %
		(len(pe_buchet), servicii, int((time.monotonic() - inceput) * 1000)))
	return {"cheie": cheie, "lista": slab, "are": are, "pe_buchet": pe_buchet,
			"global": global_, "fisiere": fisiere, "semn": tuple(semne), "privit": time.monotonic()}


def _verifica(index):
	"""Si cache-ul cald verifica fisierele pe bucati, nu toate stat-urile intr-un apel UI."""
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
	# In verificare ramane disponibil numai indexul complet validat anterior.
	# Daca un stat arata o schimbare, _pas il retrage inainte de reconstructie.
	_index = index
	_ceas.start(PAUZA_PAS_MS, True)


def _slab(obiect):
	"""Referinta slaba la lista de canale (indexul n-o tine in viata); obiectul insusi unde nu se poate."""
	try:
		return weakref.ref(obiect)
	except TypeError:
		return lambda: obiect


def _cheie(servicelist):
	"""Ce determina lista buchetelor: radacina ei, setarea multibouquet, versiunea buchetelor (lista de canale insasi se
	compara separat, prin referinta, nu prin id: un obiect nou poate lua adresa unuia sters)."""
	from Components.config import config
	radacina = servicelist.bouquet_root
	return (radacina.toString(), bool(config.usage.multibouquet.value), _versiuneBuchete()), \
		_fisierBuchet(radacina.getPath())


def _laZi(index, servicelist, cheie):
	"""Cache complet in termenul LCN; dupa termen se verifica incremental."""
	return (index is not None and index["cheie"] == cheie and index["lista"]() is servicelist and
			time.monotonic() - index["privit"] < PAUZA_FISIERE)


def numarCaInBuchete(actservice, original=None):
	"""Contract LCN; None pana la terminarea indexului, fara bucla lenta a pluginului.
	Numai referintele/listele incompatibile pastreaza functia originala.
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
	"""Anuleaza indexul si generatia in lucru, inclusiv dupa EXIT."""
	global _index, _lucru, _esec
	_index = _lucru = _esec = None
	if _ceas is not None:
		_ceas.stop()
