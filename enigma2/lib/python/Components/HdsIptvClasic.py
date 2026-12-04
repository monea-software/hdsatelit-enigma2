# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Alegerea prezentarii IPTV. Buchetele, redarea si istoricul raman ale listei comune."""


def alegere(config=None, dom_skins=None):
	# THM0112A (Eduard 01.12.2026): cu tema Simplu lista e in stilul aplicatiei IPTV peste tot, fara alta setare. Se
	# hotaraste la citire, dupa tema cu care a pornit interfata; valoarea aleasa de utilizator ramane neatinsa si revine
	# la intoarcerea pe Clasic sau Pro.
	try:
		from Components.HdsTemaTv import esteSimplu
		if esteSimplu(dom_skins):
			return "toate"
	except ImportError:
		pass
	if config is None:
		try:
			from Components.config import config
		except ImportError:
			return "e2"
	return getattr(getattr(getattr(config, "usage", None), "hds_iptv_aspect", None), "value", "e2")


def activ(config=None, ref=None):
	mod = alegere(config)
	if ref is None:
		return mod in ("iptv", "toate")
	if not esteCanal(ref):
		return False
	if mod == "toate":
		return True
	iptv = esteIptv(ref)
	return mod == "toate" or (mod == "iptv" and iptv) or (mod == "dvb" and not iptv)


def esteCanal(ref):
	try:
		if ref is None or not ref.valid() or ref.flags & 71:
			return False
		if ref.type == 1:
			return True
		from Components.HdsIptvSurse import fluxInDirect
		return fluxInDirect(ref.type, ref.getPath())
	except AttributeError:
		return False


def esteIptv(ref):
	if ref is None:
		return False
	from Components.HdsIptvSurse import fluxInDirect
	try:
		if not esteCanal(ref) or not fluxInDirect(ref.type, ref.getPath()):
			return False
		from Components.HdsDvbIDate import esteDvbI
		return not esteDvbI(ref.toString())
	except (AttributeError, TypeError, ValueError):
		return False


def deschide(bara, mini=False, sursa_id=None):
	"""False lasa exact drumul anterior. Numai bara activa poate deschide prezentarea."""
	if alegere() == "e2":
		return False
	lista = getattr(bara, "servicelist", None)
	if lista is None or getattr(lista, "mode", 0) == 1:
		return False
	ref = bara.session.nav.getCurrentlyPlayingServiceReference()
	if sursa_id is None and ref is not None and not activ(ref=ref):
		return False
	if getattr(bara.session, "current_dialog", None) is not bara:
		return False
	from Screens.HdsIptvClasic import HdsIptvClasic
	bara.session.open(HdsIptvClasic, lista, sursa_id=sursa_id, mini=mini)
	return True


def grupe(lista, sursa_id=None, vedere="buchete"):
	"""Identitatile buchetelor existente. Nicio cerere la furnizor, nicio copie a contului."""
	from Components import HdsIptvSurse as I
	from enigma import eServiceReference
	rez, vazute = [], set()
	if vedere != "buchete":
		from enigma import eServiceCenter
		if vedere in ("toate", "alfabet"):
			toate = [("A-Z", eServiceReference(lista.service_types + " ORDER BY name"), None)]
			return toate + grupe(lista, sursa_id, "buchete") if vedere == "alfabet" else toate
		radacina = eServiceReference(lista.service_types + (" FROM SATELLITES ORDER BY satellitePosition" if vedere == "sateliti" else " FROM PROVIDERS ORDER BY name"))
		l = eServiceCenter.getInstance().list(radacina)
		return [(n, eServiceReference(r), None) for r, n in (l.getContent("SN", False) or [])] if l is not None else []
	if sursa_id is None:
		curent = lista.getRoot()
		if curent is not None and "FROM BOUQUET" not in curent.toString():
			rez.append((_("Lista curentă"), curent, None))
			vazute.add(curent.toString())
	for fisier, sid, nume_sursa, nume in I.grupeLista():
		if sursa_id is None or sid == sursa_id:
			ref = eServiceReference(I.refBuchetOm(fisier))
			vazute.add(ref.toString())
			rez.append((nume or nume_sursa, ref, sid))
	if sursa_id is None:
		for nume, ref in lista.getBouquetList() or []:
			if ref.toString() not in vazute:
				vazute.add(ref.toString())
				rez.append((nume, ref, None))
	return rez


def canale(ref, toate=False):
	"""Doar canalele IPTV in direct; acelasi player si aceeasi ordine ca in buchet."""
	from enigma import eServiceCenter, eServiceReference
	centru = eServiceCenter.getInstance()
	l = centru.list(ref)
	rez = []
	for text, nume in (l.getContent("SN", False) or []) if l is not None else []:
		r = eServiceReference(text)
		if esteCanal(r) and (toate or activ(ref=r)):
			r.setName(nume or r.getName() or "IPTV")
			rez.append(r)
	return rez


def porneste(lista, ref, buchet=None):
	"""Trece prin zap-ul comun, inclusiv PIN, conflicte, ultimul canal si istoric."""
	if not esteCanal(ref):
		return False
	lista.setModeTv()
	if buchet is not None:
		lista.clearPath()
		if "FROM BOUQUET" in buchet.toString():
			lista.enterPath(lista.bouquet_root)
		if buchet != lista.bouquet_root or not lista.servicePath:
			lista.enterPath(buchet)
	lista.hdsSelecteazaCanalul(ref)
	lista.zap(ref=ref)
	return True
