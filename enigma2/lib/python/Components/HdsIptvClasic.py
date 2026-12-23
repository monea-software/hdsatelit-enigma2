# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Choice of IPTV presentation. Bouquets, playback, and history remain those of the common list."""


def alegere(config=None, dom_skins=None):
	# Cascade uses the native TV and radio dialogs, including their key maps.
	try:
		from Components.HdsTemaTv import esteSimplu
		if esteSimplu(dom_skins):
			return "e2"
	except ImportError:
		pass
	if config is None:
		try:
			from Components.config import config
		except ImportError:
			return "e2"
	return getattr(getattr(getattr(config, "usage", None), "hds_iptv_aspect", None), "value", "e2")


def activ(config=None, ref=None, mod=None):
	if mod is None:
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
	"""False leaves the previous path exactly. Only the active bar can open the presentation."""
	lista = getattr(bara, "servicelist", None)
	# The live dialog stays native even during a skin reload. This covers
	# both OK on live TV and the full list opened with the arrow keys.
	if getattr(lista, "hdsCascada", None) is not None or alegere() == "e2":
		return False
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


def grupe(lista, sursa_id=None, vedere="buchete", numere=None):
	"""Read identities and counts without accessing the provider or storing credentials."""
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
	surse = I.citesteSurse() if I.inLista() else ()
	grupuri = I.grupeLista(surse)
	if numere is not None:
		numere.clear()
		counts = I.numarDupaFisier(surse)
	for fisier, sid, nume_sursa, nume in grupuri:
		if sursa_id is None or sid == sursa_id:
			ref = eServiceReference(I.refBuchetOm(fisier))
			if numere is not None and fisier in counts:
				numere[ref.toString()] = counts[fisier]
			vazute.add(ref.toString())
			rez.append((nume or nume_sursa, ref, sid))
	if sursa_id is None:
		for nume, ref in lista.getBouquetList() or []:
			if ref.toString() not in vazute:
				vazute.add(ref.toString())
				rez.append((nume, ref, None))
	return rez


def _grupaLocala(ref):
	"""Read generated rows without adding every visited group to the native DB."""
	import os
	import re
	from Components import HdsIptvSurse as I
	path = getattr(ref, "getPath", lambda: "")() or ""
	match = re.search(r'FROM BOUQUET "(subbouquet\.hdsiptv_[A-Za-z0-9_-]+\.tv)"', path)
	if not match:
		return None
	rows = []
	try:
		with open(os.path.join(I.DIRECTOR, match.group(1)), encoding="utf-8", errors="replace") as f:
			for line in f:
				if line.startswith("#SERVICE "):
					service = line[9:].strip()
					description = next(f, "")
					if not description.startswith("#DESCRIPTION ") or "FROM BOUQUET" in service:
						return None
					rows.append((service, description[13:].strip()))
				elif not line.startswith("#NAME ") and line.strip():
					return None
	except OSError:
		return None
	return rows


def canale(ref, toate=False):
	"""Only live IPTV channels; same player and same order as in the bouquet."""
	from enigma import eServiceCenter, eServiceReference
	rows = _grupaLocala(ref)
	din_lamedb = False
	if rows is None:
		l = eServiceCenter.getInstance().list(ref)
		rows = (l.getContent("SN", False) or []) if l is not None else []
		din_lamedb = "FROM BOUQUET" not in (ref.getPath() or "")
	try:
		from Components.HdsIndexCanale import nume_de_umplutura
	except ImportError:
		din_lamedb = False
	rez = []
	mode = "toate" if toate else alegere()
	for text, nume in rows:
		# CSL1812A: in a satellite / provider list (not a bouquet) a service without a usable name (".", ".1.") is skipped,
		# like in the channel list
		if din_lamedb and nume_de_umplutura(nume):
			continue
		r = eServiceReference(text)
		if activ(ref=r, mod=mode):
			r.setName(nume or r.getName() or "IPTV")
			rez.append(r)
	return rez


def porneste(lista, ref, buchet=None):
	"""Goes through the common zap, including PIN, conflicts, last channel, and history."""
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
