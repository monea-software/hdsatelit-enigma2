# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCapLista.py: channel list header ("TV | Radio" tab, group row and "Search channel..." row) and
# keys that reach it, so that channel lists can be used only with arrows and OK.
#
# Rows, from top to bottom: TAB, GROUPS, SEARCH, then the list. UP from the first channel goes to SEARCH, then to GROUPS, then
# to TAB; DOWN goes back down into the list. On TAB, only OK switches to the other list. On GROUPS, LEFT and RIGHT
# move the cursor between group pills (GRUPE_LISTEI: all channels, satellites, providers, favorites, and list menu), and OK opens
# the group under the cursor; OK on the group where the list is already active, from one of its folders (a satellite, a provider,
# a bouquet), goes back up to the group. On SEARCH, OK opens the search. Arrow repeats (key held down) do not wrap: when
# held down, the arrow remains on the list (scrolling, moving from the first to the last channel), and it does not switch
# tabs or move the cursor multiple times when wrapping.
#
# OK held down opens the search only when the option is active. Short press works on release: it is not yet known
# if it will be short or long (flagLong comes after a few repeats, main/enigma.cpp).
#
# Also here: the type of a channel based on its reference (type(...)), for the right panel of the list.
#
# Nothing from enigma2 in the file: status and decisions are tested on PC; Screens/ChannelSelection.py links them to the screen.

LISTA = None
CAUTA = "cauta"
GRUPE = "grupe"
FILA = "fila"

# Pills of the GROUPS row, in order: list method names (Screens/ChannelSelection.py, same as red, green, yellow,
# blue keys) and, at the end, the list menu (like the MENU key).
GRUPE_LISTEI = ("showAllServices", "showSatellites", "showProviders", "showFavourites", "meniu")
MENIU = len(GRUPE_LISTEI) - 1

# What the screen has to do after a key press.
TRECE = "trece"          # Key is not for the header: the list receives it (ActionMap returns 0).
NIMIC = "nimic"          # Key is for the header, but changes nothing.
MUTAT = "mutat"          # focus has moved (header is redrawn)
COMUTA = "comuta"        # Switching to the other list (TV <-> Radio).
CAUTARE = "cautare"      # Opens channel search.
OK_LISTA = "ok_lista"    # Normal OK in the list (starting the channel, entering a folder, marking in edit mode).
GRUPA = "grupa"          # OK on a pill of the GROUPS row (Header.group says which one).

# DVB service types (eServiceReference data[0]) of TV and radio lists (Screens/ChannelSelection.py,
# service_types_tv and service_types_radio).
TIPURI_TV = frozenset((1, 17, 22, 25, 31, 32, 134, 195))
TIPURI_RADIO = frozenset((2, 10))
REF_DVB = 1
DOSAR_SAU_MARCAJ = 1 | 64  # eServiceReference.isDirectory | isMarker


# DAB+ / DVB-T2 stations from satellite: streams from local image relays (Hds/DabT2/buchete.py); DAB+ relay
# listens on 8898 (Hds/DabT2/profil.py), old references on 8888 remain DAB+ stations;
# user's internet channels (Components/HdsIptvSurse.py) have local address 8897: IPTV label also stays in mixed bouquets
CAI_FLUXURI = (("dab", "127.0.0.1:8898/dab/"), ("dab", "127.0.0.1:8888/dab/"), ("t2", "127.0.0.1:8889/t2/"),
	("iptv", "127.0.0.1:8897/tv/"))

# Addresses of channels from locations added by extensions (Components/HdsLocuriLista.py puts the list here): their type is "loc".
CAI_EXTRA = []

# Type label, same in all languages: on the right of the row in the channel list (lib/service/listboxservice.cpp,
# setPathLabel), in the info bar, and in search.
ETICHETE_FEL = {"dab": "DAB+", "t2": "DVB-T2", "iptv": "IPTV"}
# streams that cannot be redirected from an HTTP address stay in the bouquet with their address (HdsIptvSurse.adresaDirecta)
ETICHETE_CAI = tuple((marcaj, ETICHETE_FEL[fel]) for fel, marcaj in CAI_FLUXURI) + (("rtsp://", "IPTV"), ("rtmp://", "IPTV"),
	("mms://", "IPTV"), ("udp://", "IPTV"))


# DAB+ / DVB-T2 bouquets from satellite (Hds/DabT2/profil.py): their markers are overview headers ("MUX DAB+: DR
# Deutschland"), shown without the marker icon (a paperclip, skin_default/icons/marker.png); see ServiceList.setRoot
BUCHETE_CAPETE = ("userbouquet.hds_dab.radio", "userbouquet.hds_t2.tv", "userbouquet.hds_abertis.tv")


def buchet_cu_capete(cale_radacina):
	"""The root path of the list (FROM BOUQUET "userbouquet...." ORDER BY bouquet) belongs to a DAB+ / DVB-T2 bouquet from
	satellite."""
	return bool(cale_radacina) and any('"%s"' % b in cale_radacina for b in BUCHETE_CAPETE)


def caleInregistrareT2(cale):
	"""Match the local DVB URLs accepted by the recording factory, never the channel name."""
	if not cale:
		return False
	path = cale.lower().replace("%3a", ":")
	return path.startswith(("http://127.0.0.1:8889/t2/", "http://localhost:8889/t2/",
		"http://localhost:9999/", "http://127.0.0.1:9999/", "http://127.0.0.2:9999/", "http://0.0.0.0:9999/"))


def fel_flux(cale):
	"""'dab' / 't2' / 'iptv' for the path (or reference as text) of a DAB+ / DVB-T2 station from satellite or a user's
	internet channel, otherwise None."""
	if not cale:
		return None
	c = cale.replace("%3a", ":").replace("%3A", ":")
	for fel, marcaj in CAI_FLUXURI:
		if marcaj in c:
			return fel
	for marcaj in CAI_EXTRA:
		if marcaj in c:
			return "loc"
	return None


def felul(tip_ref, steaguri, tip_serviciu, cale=""):
	"""Channel type by reference: "tv", "radio", "stream" (any reference that is not DVB: internet stream,
	file), "data" (a DVB service of another type), "dab" / "t2" (a DAB+ / DVB-T2 station from satellite, by path), "iptv"
	(a channel from the user's provider, by path) or None for a folder or marker."""
	if steaguri & DOSAR_SAU_MARCAJ:
		return None
	fel = fel_flux(cale)
	if fel:
		return fel
	if tip_ref != REF_DVB:
		return "flux"
	if tip_serviciu in TIPURI_RADIO:
		return "radio"
	if tip_serviciu in TIPURI_TV:
		return "tv"
	return "date"


def e_radio(tip_ref, tip_serviciu):
	return tip_ref == REF_DVB and tip_serviciu in TIPURI_RADIO


class Cap(object):
	"""Header focus and OK key press. `active` (on every key): header is visible on screen and the list is not
	moving or editing; when not active, focus returns to the list and any arrow passes to it."""

	def __init__(self):
		self.focus = LISTA
		self.okApasat = False
		self.okLung = False
		self.grupa = 0          # GROUPS row pill under cursor (index in GRUPE_LISTEI)
		self.grupe = len(GRUPE_LISTEI)   # How many pills the screen has (simple channel selection has no menu).

	def inLista(self):
		self.focus = LISTA

	def _verifica(self, activ):
		"""-> True if focus moved from header to list (header turned off in the meantime)."""
		if not activ and self.focus is not LISTA:
			self.focus = LISTA
			return True
		return False

	def _peGrupe(self, grupaCurenta):
		"""Focus enters GROUPS, with the cursor on the group where the list is now (OK then goes up from the folder)."""
		self.focus = GRUPE
		if grupaCurenta is not None and 0 <= grupaCurenta < self.grupe:
			self.grupa = grupaCurenta
		self.grupa = min(self.grupa, self.grupe - 1)

	def sus(self, activ, laInceput, grupaCurenta=None):
		"""UP pressed (not repeated). laInceput: list cursor is on the first row (or list is empty). grupaCurenta:
		index of the current list group in GRUPE_LISTEI, or None."""
		if self._verifica(activ):
			return MUTAT
		if not activ:
			return TRECE
		if self.focus is LISTA:
			if laInceput:
				self.focus = CAUTA
				return MUTAT
			return TRECE
		if self.focus == CAUTA:
			self._peGrupe(grupaCurenta)
			return MUTAT
		if self.focus == GRUPE:
			self.focus = FILA
			return MUTAT
		return NIMIC

	def jos(self, activ, grupaCurenta=None):
		if self._verifica(activ):
			return MUTAT
		if not activ or self.focus is LISTA:
			return TRECE
		if self.focus == FILA:
			self._peGrupe(grupaCurenta)
		elif self.focus == GRUPE:
			self.focus = CAUTA
		else:
			self.focus = LISTA
		return MUTAT

	def lateral(self, activ, pas=1):
		"""LEFT (step -1) or RIGHT (step 1) pressed (not repeated)."""
		if self._verifica(activ):
			return MUTAT
		if not activ or self.focus is LISTA:
			return TRECE
		if self.focus == FILA:
			return NIMIC
		if self.focus == GRUPE:
			grupa = self.grupa + (1 if pas > 0 else -1)
			if 0 <= grupa < self.grupe:
				self.grupa = grupa
				return MUTAT
		return NIMIC

	def repetat(self, activ):
		"""Any arrow held down: belongs to the list as long as focus is in it; in the header, it does nothing."""
		if self._verifica(activ):
			return MUTAT
		if not activ or self.focus is LISTA:
			return TRECE
		return NIMIC

	def okApasare(self):
		self.okApasat = True
		self.okLung = False

	def okTinut(self, poateCauta):
		"""OK held down. poateCauta: list is not moving or editing."""
		if not self.okApasat or self.okLung or not poateCauta:
			return NIMIC
		self.okLung = True
		return CAUTARE

	def okEliberare(self, activ):
		"""OK released: action of a short press, or nothing after a long press (or a release without its press)."""
		apasat, lung = self.okApasat, self.okLung
		self.okApasat = False
		self.okLung = False
		if not apasat or lung:
			return NIMIC
		return self.ok(activ)

	def ok(self, activ):
		"""Action of the OK key after focus (and for ENTER from a keyboard, which does not pass through press and release)."""
		self._verifica(activ)
		if self.focus == CAUTA:
			return CAUTARE
		if self.focus == GRUPE:
			return GRUPA
		if self.focus == FILA:
			return COMUTA
		return OK_LISTA
