# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsListaSetari.py (0.7.5, LCS): channel list layout settings, gathered in a single screen, Channel list settings
# (date/setup.xml, key hds_lista_canale), opened from the list menu (MENU in channel list > Settings), from
# Menu > Settings > Interface and layout, and from the web (/settings?id=hds_lista_canale). Requests: Ozgur (Vu+
# Solo SE, e-mail 6323: everything about list layout visibility, logo size, access system, service type, separate fonts,
# bar, columns), tfrc (LinuxSat 164126: hidden numbers, percentage instead of bar, logo for channels without one),
# orion_bilo (wall LinuxSat 7480: startup channel).
#
# Previous settings (logos, signs, rows per page, text size, progress bar and its position, list layout) remain
# in config.usage and the OSD Preferences screen; the new screen shows them as well (same elements). Here
# are only the new ones, added to config.usage upon module import (Components/ServiceList.py imports it,
# so it exists before any settings screen or web page):
#   hds_lista_numere channel numbers (Yes by default); No: the number column disappears and the name starts at the
#   edge hds_lista_marime_nume channel name size, separate (Like list text = Text size in channel list)
#   hds_lista_marime_info description size (program and signs)
#   hds_lista_marime_bara progress bar size (width and height)
#   hds_lista_progres_forma program bar or percentage (core: setProgressPercent; without it, it remains
#   a bar) hds_lista_sigla_implicita logo for channels without one, so the name aligns with others
#   hds_lista_marime_sigle logo size in list (core: setPiconScale) hds_lista_criptare
#   $ or access system of the encrypted channel (Viaccess, Nagravision...; core: markCaSystem) hds_lista_tip service
#   type on the right of the row: SD, HD, UHD, Radio, Data (core: markServiceType) hds_lista_coloane program on
#   its own column, at the same distance on all rows (core: setInfoColumn) hds_pornire_canal channel chosen for
#   startup (config.usage.hds_pornire = "channel"; InfoBarGenerics) What the new core
# (lib/service/listboxservice.cpp) requires is checked with hasattr: on an old core, the setting does nothing, it does not crash.
# The file can also be loaded on a PC (tests): enigma is imported only in functions.

import re
import sys
import time
import weakref

from Components.config import config, ConfigSelection, ConfigYesNo, ConfigText


def N_(text):
	"""Marker for xgettext; ConfigSelection translates choices for display."""
	return text


_listeSigle = weakref.WeakSet()
_ecraneSigle = {}


def setariSigle():
	"""Missing values inherit the old command. No disk write on import."""
	u = config.usage
	veche = getattr(u, "hds_piconuri", None)
	implicit = bool(veche.value) if veche is not None else True
	if veche is not None and not getattr(veche, "_hdsZoneLegate", False):
		veche.addNotifier(_sigleListaSchimbate, initial_call=False)
		veche._hdsZoneLegate = True
	rez = []
	for nume in ("hds_piconuri_bara", "hds_piconuri_lista"):
		if not hasattr(u, nume):
			setattr(u, nume, ConfigYesNo(default=implicit))
			el = getattr(u, nume)
			# Even a value equal to the default must survive migration.
			el.save_forced = True
			el.addNotifier(_sigleListaSchimbate, initial_call=False)
		rez.append(getattr(u, nume))
	return tuple(rez)


def sigleContext(context):
	veche = getattr(config.usage, "hds_piconuri", None)
	if veche is not None and not veche.value:
		return False
	if context in ("bara", "lista"):
		return bool(setariSigle()[context == "lista"].value)
	return True


def salveazaSigle(context, da):
	"""TV and web save the same elements. Stopping a zone keeps the resolver."""
	from Components.config import configfile
	if context not in ("bara", "lista", "general"):
		raise ValueError("context sigle")
	bara, lista = setariSigle()
	u = config.usage
	el = u.hds_piconuri if context == "general" else (lista if context == "lista" else bara)
	if el.value != bool(da):
		el.value = bool(da)
	if da and not u.hds_piconuri.value:
		u.hds_piconuri.value = True
	for e in (u.hds_piconuri, bara, lista):
		e.save()
	configfile.save()
	return sigleContext(context)


def inregistreazaListaSigle(lista):
	setariSigle()
	_listeSigle.add(lista)


def inregistreazaEcranSigle(ecran):
	setariSigle()
	# Screen inherits dict, so it cannot enter a WeakSet.
	cheie = id(ecran)
	_ecraneSigle[cheie] = weakref.ref(ecran, lambda ref: _ecraneSigle.pop(cheie, None))


def _sigleListaSchimbate(el):
	for ref in list(_ecraneSigle.values()):
		ecran = ref()
		if ecran is not None and not getattr(ecran, "_inchis", True):
			ecran.actualizeazaAlegeriSigle()
	if el not in (getattr(config.usage, "hds_piconuri_lista", None),
			getattr(config.usage, "hds_piconuri", None)):
		return
	for lista in list(_listeSigle):
		if getattr(lista, "instance", None) is not None:
			lista.hdsSigle()
			lista.hdsColoanaCheie = None
			lista.hdsColoanaInfo()


# size relative to list text: "text" = like Text size in channel list, otherwise 10% steps (-3 = 70%, +5 = 150%) +6
# and +7 (170%) since 0.8.0 (tamiciav7, LinuxSat 232449 #501427)
_PASI = (-3, -2, -1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
PROCENT_MINIM, PROCENT_MAXIM = 70, 200
ALEGERI_MARIME = [("text", N_("Ca textul listei"))] + [(str(n), "%+d" % n) for n in _PASI]
# picon size, percentage of their current space (row height, at most 96 points wide)
MARIMI_SIGLE = (("mica", N_("Mică"), 70), ("tema", N_("După temă"), 100), ("mare", N_("Mare"), 130),
	("foarte_mare", N_("Foarte mare"), 160))
PROCENT_SIGLE = dict((k, p) for k, _t, p in MARIMI_SIGLE)
# program column: where it starts, percentage of row width after the number
COLOANA_PROCENT = 45
# LAN0112A (Lanus, sf8008 0.8.0, AS343 01.12.2026): with 'Program on separate column' = Yes and text enlarged (+2), the program
# started exactly at 45% and ~22 characters of it remained, even though channel names were short. Now the column stays
# immediately after the longest name in the open list, measured with the name font (so it moves with text size); 45% remains
# the furthest, as before: a name is not cut earlier than before. Only the longest names are measured (by number of characters),
# not the whole list, on the interface thread.
COLOANA_NUME_MASURATE = 40


def coloanaProgram(inceput_nume, maxim, nume, masoara, rezerva):
	"""Broadcast column x: inceput_nume + widest name + padding, at most maximum (column so far). name: row
	names (without folders and markers); measure(text) -> width in pixels, or None when it cannot be measured
	(then maximum)."""
	if not nume:
		return maxim
	lungi = sorted(set(n for n in nume if n), key=len, reverse=True)[:COLOANA_NUME_MASURATE]
	latime = 0
	for n in lungi:
		w = masoara(n)
		if w is None:
			return maxim
		latime = max(latime, w)
	return max(inceput_nume + 1, min(maxim, inceput_nume + latime + rezerva))

SURSA_PICTOGRAME_TITLU = N_("Pictograme pentru sursa din listă")
SURSA_PICTOGRAME_AJUTOR = N_("Înlocuiește textele Satelit, Cablu și Terestru cu pictograme mici când sursa este afișată. Sigla postului și semnele HD/UHD și CA se aleg separat.")


def pictogrameSursa():
	return bool(config.usage.hds_lista_sursa_pictograme.value)


def salveazaPictogrameSursa(da):
	from Components.config import configfile
	el = config.usage.hds_lista_sursa_pictograme
	el.value = bool(da)
	el.save()
	configfile.save()
	return pictogrameSursa()


def _sursaSchimbata(el):
	# Only markers, without clearing picon memory or rebuilding their geometry.
	for lista in list(_listeSigle):
		lista.hdsSemne()
	_sigleListaSchimbate(el)


c = config.usage
if not hasattr(c, "hds_lista_sursa_pictograme"):
	c.hds_lista_sursa_pictograme = ConfigYesNo(default=False)
	c.hds_lista_sursa_pictograme.addNotifier(_sursaSchimbata, initial_call=False)
if not hasattr(c, "hds_lista_nume_centrat"):
	c.hds_lista_nume_centrat = ConfigYesNo(default=False)
if not hasattr(c, "hds_lista_actiuni_directe"):
	c.hds_lista_actiuni_directe = ConfigYesNo(default=False)
if not hasattr(c, "hds_lista_rand_tehnic"):
	c.hds_lista_rand_tehnic = ConfigYesNo(default=True)
if not hasattr(c, "hds_lista_frecventa_pro"):
	c.hds_lista_frecventa_pro = ConfigYesNo(default=False)
if not hasattr(c, "hds_lista_panou_stanga"):
	c.hds_lista_panou_stanga = ConfigYesNo(default=False)
if not hasattr(c, "hds_lista_descriere_extinsa"):
	c.hds_lista_descriere_extinsa = ConfigYesNo(default=False)
if not hasattr(c, "hds_lista_numere"):
	c.hds_lista_numere = ConfigYesNo(default=True)
	c.hds_lista_marime_nume = ConfigSelection(default="text", choices=ALEGERI_MARIME)
	c.hds_lista_marime_info = ConfigSelection(default="text", choices=ALEGERI_MARIME)
	c.hds_lista_marime_bara = ConfigSelection(default="text", choices=ALEGERI_MARIME)
	c.hds_lista_progres_forma = ConfigSelection(default="bara", choices=[
		("bara", N_("Bară")), ("procent", N_("Procent (de pildă 45%)"))])
	c.hds_lista_sigla_implicita = ConfigYesNo(default=False)
	c.hds_lista_marime_sigle = ConfigSelection(default="tema", choices=[(k, t) for k, t, _p in MARIMI_SIGLE])
	c.hds_lista_criptare = ConfigSelection(default="semn", choices=[
		("semn", N_("Semnul „$”")), ("sistem", N_("Sistemul de acces (Viaccess, Nagravision...)"))])
	c.hds_lista_tip = ConfigYesNo(default=False)
	c.hds_lista_coloane = ConfigYesNo(default=False)
	c.hds_pornire_canal = ConfigText(default="")
# 0.7.7 (LST, tamiciav7, LinuxSat 164182 #970755): "Current Transponder" row, first in the bouquet list and in
# "Satellites" (Screens/ChannelSelection.hdsArataTransponderul); No: the row is no longer shown, "Current Transponder"
# hotkey continues to work. Separate from the block above, so it can be added even when the block already exists.
if not hasattr(c, "hds_lista_transponder"):
	c.hds_lista_transponder = ConfigYesNo(default=True)
# 0.7.7 (OBU): "Show IPTV and other lists in Bouquets". Yes (by default, as in 0.7.4): the bouquet list (FAV) also
# has the IPTV folder, folders of locations added by extensions (both are also in "Satellites") and rows All channels,
# By satellite, By provider (both on the list header tabs and on color keys). No: only bouquets, as requested by a tester
# (forum 768 #2186). Read by Screens/ChannelSelection.hdsArataDosareleInBuchete and web page /channels (canale_web).
if not hasattr(c, "hds_lista_dosare_buchete"):
	c.hds_lista_dosare_buchete = ConfigYesNo(default=True)
# 0.7.8 (NUM1, tamiciav7, LinuxSat 232449 #501006, Octagon SF8008 0.7.7): "Digits lead to channel number". No (by default,
# as before): in the channel list digits jump to the first letter of the key, like a phone keypad. Yes: digits move the
# cursor to the channel with that number (2, then 3 = 23), in its bouquet (Screens/ChannelSelection.hdsCifraCanal).
# A cable network list always leads to the operator's number. In web: /settings?id=hds_lista_canale.
if not hasattr(c, "hds_lista_cifre_numar"):
	c.hds_lista_cifre_numar = ConfigYesNo(default=False)


def _varianteSchimbate(el):
	# DVB chain only: DVB-I reserve keeps its test and return.
	m = sys.modules.get("Components.HdsDvbIRezerva")
	if m is not None:
		if not el.value:
			m.opresteVariantele()
		m.actualizeazaCeas()
	# order of variants in lists considers reserve notes only with Yes (HdsVarianteCanal._noteRezerva)
	v = sys.modules.get("Components.HdsVarianteCanal")
	if v is not None:
		v.setareSchimbata()


# DVB variants: No without saved value.
# Explicitly saved True remains Yes. Manual variants remain available.
# The same setup.xml row is used in web too.
if not hasattr(c, "hds_variante_singure"):
	c.hds_variante_singure = ConfigYesNo(default=False)
	c.hds_variante_singure.addNotifier(_varianteSchimbate, initial_call=False)

if not hasattr(c, "hds_lista_toate_variantele"):
	c.hds_lista_toate_variantele = ConfigYesNo(default=False)
	c.hds_lista_toate_variantele.addNotifier(
		lambda el: sys.modules["Components.HdsVarianteCanal"].setareSchimbata()
		if "Components.HdsVarianteCanal" in sys.modules else None, initial_call=False)


class ConfigRezervaDvbI(ConfigYesNo):
	"""Same choice as in DVB-I, without a second copy in settings."""

	def __init__(self):
		self._alegere = None
		self._initializare = True
		ConfigYesNo.__init__(self, default=True)
		self._initializare = False

	def getValue(self):
		if self._alegere is not None:
			return self._alegere
		try:
			from Components import HdsSalvareLista as S
			return S.valoareRezerva()
		except ImportError:
			return True

	def setValue(self, value):
		if self._initializare:
			return
		vechi = self.getValue()
		self._alegere = bool(value)
		if vechi != self._alegere:
			self.changed()
			self._anunta()

	value = property(getValue, setValue)

	def _anunta(self):
		m = sys.modules.get("Components.HdsDvbIRezerva")
		if m is not None:
			m.rezervaSchimbata(self.value)

	def load(self):
		self._alegere = None
		self.saved_value = None
		self._anunta()

	def cancel(self):
		self.load()
		self.changed()

	def isChanged(self):
		if self._alegere is None:
			return False
		from Components import HdsSalvareLista as S
		return self._alegere != S.valoareRezerva()

	def save(self):
		# Same as ConfigElement: preparation in memory only.
		# HdsSalvareLista confirms after writing and reading back from background.
		self.saved_value = None
		if not self.isChanged():
			self._alegere = None



if not hasattr(c, "hds_dvbi_rezerva"):
	c.hds_dvbi_rezerva = ConfigRezervaDvbI()
# 0.7.7 (SRF, tfrc LinuxSat 164118 #970941): "Signal quality in channel bar": dB (by default, as since LCF) or
# percentage (as before). Read by the bar first (Components/Converter/HdsSignal QualityDb / SnrDb) and web home page
# (HdsCommon.snr_db_serviciu), via HdsCommon.semnal_in_db, at every tick. In setup.xml in Channel list settings and in
# OSD Preferences (next to the ECM row in the channel bar), therefore also in web at /settings.
if not hasattr(c, "hds_semnal_unitate"):
	c.hds_semnal_unitate = ConfigSelection(default="db", choices=[("db", N_("dB")), ("procent", N_("Procente (%)"))])
# FCS0412A (04.12.2026, AS444): "Fast Channel Change (FCC)", No by default. The row has requires="FastChannelChange" (only
# receivers with /dev/fccN); startup, shutdown and prepared channels are in Components/HdsFcc.py (notifier is set
# by HdsFcc.porneste, from mytest.py). In web: /settings?id=hds_lista_canale.
if not hasattr(c, "hds_fcc"):
	c.hds_fcc = ConfigYesNo(default=False)
del c


def nucleu_nou():
	"""List core from 0.7.5 (setProgressPercent, setPiconScale, setInfoColumn, setServiceTypeLabels)."""
	try:
		from enigma import eListboxServiceContent
		return all(hasattr(eListboxServiceContent, n) for n in ("setProgressPercent", "setPiconScale", "setInfoColumn",
			"setServiceTypeLabels"))
	except ImportError:
		return False


# screen rows that require the new core (requires="HdsListaNucleu" in data/setup.xml) are shown only with it
try:
	from Components.SystemInfo import SystemInfo
	SystemInfo["HdsListaNucleu"] = nucleu_nou()
except ImportError:
	pass


def procent_marime(valoare, procent_text):
	"""Percentage of a separate size: "text" -> that of list text, otherwise 100 + 10 * step (70..170)."""
	if valoare in (None, "", "text"):
		return procent_text
	try:
		return min(PROCENT_MAXIM, max(PROCENT_MINIM, 100 + 10 * int(valoare)))
	except (TypeError, ValueError):
		return procent_text


def lista_deschisa():
	"""Bar channel list component (Components/ServiceList), None when not yet created."""
	try:
		from Screens.InfoBar import InfoBar
		ecran = InfoBar.instance and InfoBar.instance.servicelist
		lista = getattr(ecran, "servicelist", None)
		if lista is not None and lista.instance is not None:
			return lista
	except Exception as e:
		print("[HdsListaSetari] lista: %s" % e)
	return None


def reface(configElement=None):
	"""List opened once (screen remains in memory) fits on the spot: sizes, numbers, markers, picons."""
	lista = lista_deschisa()
	if lista is None:
		return
	try:
		lista.setMode(lista.mode)
		if hasattr(lista, "hdsSemne"):
			lista.hdsSemne()
		if hasattr(lista.l, "invalidatePicons"):
			lista.l.invalidatePicons()
		if lista.instance is not None:
			lista.instance.invalidate()
	except Exception as e:
		print("[HdsListaSetari] reface: %s" % e)


for _nume in ("hds_lista_numere", "hds_lista_marime_nume", "hds_lista_marime_info", "hds_lista_marime_bara",
		"hds_lista_progres_forma", "hds_lista_sigla_implicita", "hds_lista_marime_sigle", "hds_lista_criptare",
		"hds_lista_tip", "hds_lista_coloane", "hds_lista_nume_centrat"):
	getattr(config.usage, _nume).addNotifier(reface, initial_call=False)


def reface_transponderul(configElement=None):
	"""0.7.7 (LST): "Show Current Transponder" changed on TV or in web: row appears or disappears on the spot in the
	open list (Screens/ChannelSelection.hdsRefaRandulTransponderului), not just at the next fill."""
	try:
		from Screens.InfoBar import InfoBar
		ecran = InfoBar.instance and InfoBar.instance.servicelist
		refa = getattr(ecran, "hdsRefaRandulTransponderului", None)
		if refa is not None:
			refa()
	except Exception as e:
		print("[HdsListaSetari] randul transponderului: %s" % e)


config.usage.hds_lista_transponder.addNotifier(reface_transponderul, initial_call=False)
# 0.7.7 (OBU): same on-the-spot refresh of the open bouquet list when folders in it change
config.usage.hds_lista_dosare_buchete.addNotifier(reface_transponderul, initial_call=False)


# ---------------------------------------------------------------- logo for channels without one

TIPURI_RADIO = ("2", "a", "A")
_implicite = {}


def _fisier_sigla(fel):
	"""Missing picon for list: first the theme one (picon_lista_<type>.png), then the image one (skin_default)."""
	if fel in _implicite:
		return _implicite[fel]
	cale = ""
	try:
		from Tools.Directories import resolveFilename, fileExists, SCOPE_CURRENT_SKIN, SCOPE_SKIN_IMAGE
		for scop, nume in ((SCOPE_CURRENT_SKIN, "picon_lista_%s.png" % fel),
				(SCOPE_SKIN_IMAGE, "skin_default/picon_lista_%s.png" % fel)):
			tmp = resolveFilename(scop, nume)
			if fileExists(tmp):
				cale = tmp
				break
	except Exception as e:
		print("[HdsListaSetari] sigla implicita: %s" % e)
	_implicite[fel] = cale
	return cale


def sigla_implicita(sref):
	"""Path of the missing picon for the `sref` row (text), "" when setting is off."""
	try:
		if not config.usage.hds_lista_sigla_implicita.value:
			return ""
	except AttributeError:
		return ""
	campuri = (sref or "").split(":")
	fel = "radio" if len(campuri) > 2 and campuri[2] in TIPURI_RADIO else "tv"
	return _fisier_sigla(fel)


# ---------------------------------------------------------------- startup channel

def fara_nume(ref_text):
	"""Reference without the name appended (toString() gives :Name when the channel in the bouquet has #DESCRIPTION):
	first 11 fields, so the same channel is the same from any list, on TV and in web."""
	return ":".join((ref_text or "").split(":")[:11])


def canal_pornire():
	"""Reference (text) of the channel chosen for startup, "" when startup is not on a chosen channel."""
	try:
		if config.usage.hds_pornire.value != "canal":
			return ""
		return config.usage.hds_pornire_canal.value or ""
	except AttributeError:
		return ""


def e_canal_pornire(ref_text):
	return bool(ref_text) and fara_nume(canal_pornire()) == fara_nume(ref_text)


def alege_canal_pornire(ref_text):
	"""Receiver now starts on the `ref_text` channel; "" = back to the last watched channel. -> True when channel changed. 0.7.6
	(LPN, TODO 15.11 08:58 (MLW)): a channel with address (internet) is kept whole, with the name from the list at the end (it has
	no other name: servicemp3 gives empty for an address); a DVB channel still without name, because the core gives the name from
	the reference even for a deleted channel (eStaticServiceDVBInformation::getName), and startup and status row recognize it as gone
	only without a name. The channel is compared without name (fara_nume) as well."""
	ref_text = ref_text or ""
	if not _cale(ref_text):
		ref_text = fara_nume(ref_text)
	_NUME_BUCHETE.clear()
	try:
		u = config.usage
		if ref_text:
			if u.hds_pornire.value == "canal" and fara_nume(u.hds_pornire_canal.value) == fara_nume(ref_text):
				# same channel: only the name from the list is put, when it has one (startup channel remains the same)
				if u.hds_pornire_canal.value != ref_text and nume_din_referinta(ref_text):
					u.hds_pornire_canal.value = ref_text
					u.hds_pornire_canal.save()
				return False
			u.hds_pornire_canal.value = ref_text
			u.hds_pornire_canal.save()
			u.hds_pornire.value = "canal"
		else:
			if u.hds_pornire.value != "canal" and not u.hds_pornire_canal.value:
				return False
			u.hds_pornire_canal.value = ""
			u.hds_pornire_canal.save()
			if u.hds_pornire.value == "canal":
				u.hds_pornire.value = "last"
		u.hds_pornire.save()
		return True
	except Exception as e:
		print("[HdsListaSetari] canalul de pornire: %s" % e)
		return False


# ---------------------------------------------------------------- startup channel name (MLW) MLW (0.7.5,
# TODO 15.11 05:05 from LCS): the "What to show at startup" row also shows the name of the chosen channel when startup is set to
# "A chosen channel": the setting state (hdsStare attribute of config.usage.hds_pornire, set by Screens/InfoBarGenerics.py next
# to the setting), which Screens/Setup.py writes above the help and re-reads while the screen is open, and the web interface
# (setari_web, /settings?id=usage and ?id=hds_lista_canale) shows above the rows. The choice remains "A chosen channel"
# (translated as before); the name comes from the receiver list, so it is not stored in settings.

def _tr(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _decodeaza(text):
	"""Part of the reference written by eServiceReference::toString (encode: ':', '%' and signs below 32 as %xx), back."""
	return re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), text or "")


def _cale(ref_text):
	"""Address (11th field) from reference, "" for a DVB channel."""
	return ((ref_text or "").split(":") + [""] * 11)[10]


def nume_din_referinta(ref_text):
	"""Name appended to the reference (field after address: list puts it from #DESCRIPTION), "" when it has none."""
	parti = (ref_text or "").split(":")
	return _decodeaza(":".join(parti[11:])).strip() if len(parti) > 11 else ""


# LPN (0.7.6, TODO 15.11 08:58 from MLW): an internet channel (4097, 5001, 5002: address in reference) has no name outside
# the bouquet: eStaticServiceMP3Info::getName gives empty for a "://" address (or path end). Name is searched in user bouquets
# by reference without name, as the list shows it. Remembered for NUME_BUCHETE_S seconds: Screens/Setup.py reads state at
# 3s, and an internet bouquet has tens of thousands of rows. Key: reference without name -> (time, name).
_NUME_BUCHETE = {}
NUME_BUCHETE_S = 60
RADACINI_BUCHETE = ('1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.tv" ORDER BY bouquet',
	'1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.radio" ORDER BY bouquet')
BUCHETE_MAX = 2000
DOSAR_BUCHETE = "/etc/enigma2"
_FISIER_BUCHET = re.compile(r'FROM BOUQUET "([^"/]+)"')


def _e_lenes(fisier):
	"""Internet groups of our sources that the core reads only at opening (lib/dvb/db.cpp isLazyBouquet): a list requested
	here would keep them all in memory; they are searched directly in the file."""
	return fisier.startswith("subbouquet.hdsiptv_") or fisier == "userbouquet.hdsiptv.tv"


def _cheie_text(ref_text):
	"""Reference without name, to match a file written by another tool (large hex, %3A instead of %3a)."""
	parti = (ref_text or "").split(":")[:11]
	if len(parti) < 11:
		return ""
	return ":".join([p.lower() for p in parti[:10]] + [_decodeaza(parti[10])])


def _nume_din_fisier(fisier, cheie):
	"""Channel name `key` (_cheie_text) from a bouquet file: #DESCRIPTION after #SERVICE, otherwise name from
	reference. -> (name, sub-bouquet references from file, to search by it)."""
	try:
		with open("%s/%s" % (DOSAR_BUCHETE, fisier), "rb") as f:
			continut = f.read().decode("utf-8", "replace")
	except (IOError, OSError):
		return "", []
	gasit, nume, sub = False, "", []
	for rand in continut.splitlines():
		if gasit:
			if rand.startswith("#DESCRIPTION"):
				nume = rand[14:] if rand[12:13] == ":" else rand[13:]
			break
		if not rand.startswith("#SERVICE"):
			continue
		ref = (rand[10:] if rand[8:9] == ":" else rand[9:]).strip()
		parti = ref.split(":")
		try:
			steaguri = int(parti[1])
		except (IndexError, ValueError):
			steaguri = 0
		if steaguri & 1:
			sub.append(ref)
		elif _cheie_text(ref) == cheie:
			gasit = True
			nume = nume_din_referinta(ref)
	return (nume.strip() if gasit else ""), sub


def cere_nume_din_buchete(ref_text, dupa):
	"""Local files only on worker; name and result are delivered to UI."""
	cheie = _cheie_text(fara_nume(ref_text))
	def cauta():
		de_vazut = list(RADACINI_BUCHETE)
		vazute = set()
		while de_vazut and len(vazute) < BUCHETE_MAX:
			text = de_vazut.pop(0)
			m = _FISIER_BUCHET.search(text)
			if m is None or m.group(1) in vazute:
				continue
			vazute.add(m.group(1))
			nume, sub = _nume_din_fisier(m.group(1), cheie)
			if nume:
				return nume
			de_vazut.extend(sub)
		return ''
	from Components.HdsPazaModel import LucrareFundal
	return LucrareFundal(cauta, lambda rezultat, eroare: dupa(rezultat or ''))


def cere_cale_din_buchete(ref_text, radio, dupa):
	"""First bouquet of the channel, in list order; local files only on worker."""
	import os
	cheie = _cheie_text(ref_text)
	def cauta():
		de_vazut = [(RADACINI_BUCHETE[1 if radio else 0], [])]
		vazute = set()
		while de_vazut and len(vazute) < BUCHETE_MAX:
			text, parinti = de_vazut.pop(0)
			m = _FISIER_BUCHET.search(text)
			if m is None or m.group(1) in vazute:
				continue
			vazute.add(m.group(1))
			cale = parinti + [text]
			try:
				with open(os.path.join(DOSAR_BUCHETE, m.group(1)), encoding="utf-8", errors="replace") as f:
					randuri = f.readlines()
			except OSError:
				continue
			sub = []
			for rand in randuri:
				if not rand.startswith("#SERVICE"):
					continue
				ref = (rand[10:] if rand[8:9] == ":" else rand[9:]).strip()
				try:
					steaguri = int(ref.split(":")[1])
				except (ValueError, IndexError):
					continue
				if steaguri & 1:
					sub.append((ref, cale))
				elif not steaguri & (64 | 128 | 256) and _cheie_text(ref) == cheie and parinti:
					return cale
			de_vazut[0:0] = sub
		return []
	from Components.HdsPazaModel import LucrareFundal
	return LucrareFundal(cauta, lambda rezultat, eroare: dupa(rezultat or []))


def _primul_internet_tv():
	"""First TV stream in bouquet order, without loading lists into core."""
	vazute = set()
	def citeste(fisier):
		if fisier in vazute or len(vazute) >= BUCHETE_MAX:
			return ''
		vazute.add(fisier)
		try:
			with open("%s/%s" % (DOSAR_BUCHETE, fisier), encoding="utf-8", errors="replace") as f:
				for rand in f:
					if not rand.startswith(("#SERVICE ", "#SERVICE: ")):
						continue
					ref = rand.partition(' ')[2].strip()
					p = ref.split(':')
					try:
						steaguri, fel = int(p[1]), int(p[2], 16)
					except (ValueError, IndexError):
						continue
					if steaguri & 512:
						continue
					if steaguri & 1:
						m = _FISIER_BUCHET.search(ref)
						if m is not None:
							gasit = citeste(m.group(1))
							if gasit:
								return gasit
					elif not steaguri & 64 and fel != 2 and len(p) > 10 and p[10]:
						adresa = re.sub(r'%3a', ':', p[10], flags=re.I)
						if adresa.lower().startswith(('http://', 'https://', 'rtsp://', 'rtmp://', 'udp://', 'rtp://', 'srt://')):
							return ref
		except OSError:
			pass
		return ''
	return citeste('bouquets.tv')


def cere_primul_internet_tv(dupa):
	from Components.HdsPazaModel import LucrareFundal
	return LucrareFundal(_primul_internet_tv, lambda rezultat, eroare: dupa(rezultat or ''))


def nume_din_buchete(ref_text, acum=None):
	"""Channel name `ref_text` from user bouquets (first bouquet that has it with a name), "" when not in any. A
	single list from C++ per bouquet (getContent "S": references as text, with name at the end), then sub-bouquets; groups
	read at opening (_e_lenes) directly from file."""
	cheie = fara_nume(ref_text)
	if not cheie:
		return ""
	acum = time.time() if acum is None else acum
	tinut = _NUME_BUCHETE.get(cheie)
	if tinut is not None and 0 <= acum - tinut[0] < NUME_BUCHETE_S:
		return tinut[1]
	nume = ""
	try:
		from enigma import eServiceCenter, eServiceReference
		centru = eServiceCenter.getInstance()
		de_vazut = [eServiceReference(r) for r in RADACINI_BUCHETE]
		vazute = set()
		cheie_t = _cheie_text(cheie)
		tip = cheie.split(":", 1)[0]
		while de_vazut and not nume and len(vazute) < BUCHETE_MAX:
			buchet = de_vazut.pop(0)
			text_b = buchet.toString()
			if text_b in vazute:
				continue
			vazute.add(text_b)
			fisier = _FISIER_BUCHET.search(text_b)
			if fisier is not None and _e_lenes(fisier.group(1)):
				nume, sub = _nume_din_fisier(fisier.group(1), cheie_t)
				de_vazut.extend(eServiceReference(r) for r in sub)
				continue
			lista = centru.list(buchet)
			texte = lista.getContent("S", False) if lista is not None else None
			for t in texte or ():
				parti = t.split(":")
				if len(parti) < 11:
					continue
				try:
					steaguri = int(parti[1])
				except ValueError:
					steaguri = 0
				if steaguri & 1:            # folder (bouquet, sub-bouquet): searched in it too, after the current one
					de_vazut.append(eServiceReference(t))
				elif ":".join(parti[:11]) == cheie or (parti[0] == tip and _cheie_text(t) == cheie_t):
					nume = nume_din_referinta(t)
					if nume:
						break
	except Exception as e:
		print("[HdsListaSetari] numele canalului de pornire din buchete: %s" % e)
		nume = ""
	_NUME_BUCHETE[cheie] = (acum, nume)
	return nume


def nume_canal(ref_text):
	"""Channel name with reference `ref_text` from receiver list, "" when not found. 0.7.6 (LPN): for a channel with address
	(internet) first the name kept in reference (set from list at choice), then the name from user bouquets; then (and for a
	DVB channel, only from receiver list: empty for a deleted channel) the name given by the core."""
	if not ref_text:
		return ""
	nume = ""
	if _cale(ref_text):
		nume = nume_din_referinta(ref_text) or nume_din_buchete(ref_text)
	else:
		ref_text = fara_nume(ref_text)
	if not nume:
		try:
			from enigma import eServiceCenter, eServiceReference
			ref = eServiceReference(ref_text)
			info = eServiceCenter.getInstance().info(ref)
			nume = info.getName(ref) if info is not None else ""
		except Exception as e:
			print("[HdsListaSetari] numele canalului de pornire: %s" % e)
			nume = ""
	# highlight markers in channel names (0x86 / 0x87) are not shown
	return (nume or "").replace("\x86", "").replace("\x87", "").strip()


def stare_pornire():
	"""Status rows of What to show at startup setting: chosen channel, when startup is on A chosen channel; otherwise []."""
	try:
		u = config.usage
		if u.hds_pornire.value != "canal":
			return []
		ref_text = u.hds_pornire_canal.value or ""
	except AttributeError:
		return []
	if not ref_text:
		return [_tr(N_("Niciun canal de pornire ales încă: în lista de canale, MENU pe canal > Pornește pe acest canal. Până atunci "
			"receptorul pornește pe ultimul canal urmărit."))]
	nume = nume_canal(ref_text)
	if not nume:
		return [_tr(N_("Canalul de pornire nu se mai găsește în lista de canale: receptorul pornește pe ultimul canal urmărit."))]
	return [_tr(N_("Canalul de pornire: %s")) % nume]
