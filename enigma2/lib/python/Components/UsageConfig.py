# Modified by moneasoftware.com and hdsatelit.com, 2026
from Components.Harddisk import harddiskmanager
from .config import ConfigSubsection, ConfigYesNo, config, ConfigSelection, ConfigText, ConfigNumber, ConfigSet, ConfigLocations, ConfigInteger
from Tools.Directories import resolveFilename, SCOPE_HDD
from enigma import Misc_Options, setTunerTypePriorityOrder, eEnv;
from .SystemInfo import SystemInfo


def InitMovieListConfig():
	"""Movie settings, available without loading any screen."""
	if hasattr(config, "movielist"):
		return
	config.movielist = ConfigSubsection()
	# MovieList persistent values: SORT_RECORDED, LISTTYPE_ORIGINAL, HIDE_DESCRIPTION.
	config.movielist.moviesort = ConfigInteger(default=2)
	config.movielist.listtype = ConfigInteger(default=1)
	config.movielist.description = ConfigInteger(default=1)
	config.movielist.last_videodir = ConfigText(default=resolveFilename(SCOPE_HDD))
	config.movielist.last_timer_videodir = ConfigText(default=resolveFilename(SCOPE_HDD))
	config.movielist.videodirs = ConfigLocations(default=[resolveFilename(SCOPE_HDD)])
	config.movielist.first_tags = ConfigText(default="")
	config.movielist.second_tags = ConfigText(default="")
	config.movielist.last_selected_tags = ConfigSet([], default=[])
	config.movielist.hds_ultimul_film = ConfigText(default="")


def hdsPreferinteGrupate():
	return bool(getattr(getattr(config.usage, "hds_preferinte_grupate", None), "value", False))


def hdsMeniuPreferinte(radacina):
	"""Own projection, only in memory; source XML and configurations are not modified."""
	if radacina is None or not hdsPreferinteGrupate():
		return radacina
	import copy
	import xml.etree.ElementTree as ET
	plan = radacina.find("hdsPreferinte")
	if plan is None:
		return radacina
	# One projection for each root read by TV, search, or web.
	from weakref import WeakKeyDictionary
	cache = getattr(hdsMeniuPreferinte, "cache", None)
	if cache is None:
		cache = hdsMeniuPreferinte.cache = WeakKeyDictionary()
	if radacina in cache:
		return cache[radacina]
	rez = copy.deepcopy(radacina)
	plan = rez.find("hdsPreferinte")
	principal = rez.find("menu")
	noduri = {n.get("entryID"): n for n in principal.iter() if n.get("entryID")}
	meniuri = {n.get("key"): n for n in principal.iter("menu")}
	parinti = {c: p for p in principal.iter() for c in p}

	def muta(entry, destinatie):
		nod = noduri.get(entry)
		if nod is None or destinatie is None:
			return
		sursa = parinti[nod]
		id_sursa = sursa.find("id")
		if id_sursa is not None:
			# Extension overrides follow the entry; others remain in their place.
			if destinatie.find("id") is None:
				ET.SubElement(destinatie, "id", val=id_sursa.get("val", ""))
			destinatie.set("hdsExtensiiDoar", (destinatie.get("hdsExtensiiDoar", "") + " " + entry).strip())
			sursa.set("hdsExtensiiFara", (sursa.get("hdsExtensiiFara", "") + " " + entry).strip())
		sursa.remove(nod)
		destinatie.append(nod)
		parinti[nod] = destinatie

	for model in plan.findall("menu"):
		atribute = dict(model.attrib)
		atribute["entryID"] = atribute.pop("idNou")
		destinatie = meniuri.get(atribute.pop("parent"))
		if destinatie is None:
			continue
		grup = ET.SubElement(destinatie, "menu", atribute)
		meniuri[grup.get("key")] = grup
		for copil in model:
			if copil.tag == "muta":
				muta(copil.get("ref"), grup)
			else:
				copie = copy.deepcopy(copil)
				if copie.get("idNou"):
					copie.set("entryID", copie.attrib.pop("idNou"))
				grup.append(copie)
	for operatie in plan:
		entry = operatie.get("ref")
		if operatie.tag == "muta":
			muta(entry, meniuri.get(operatie.get("parent")))
		elif operatie.tag == "adauga":
			p = meniuri.get(operatie.get("parent"))
			if p is not None:
				for model in operatie:
					copie = copy.deepcopy(model)
					copie.set("entryID", copie.attrib.pop("idNou"))
					p.append(copie)
		elif operatie.tag == "eticheta" and entry in noduri:
			noduri[entry].set("text", operatie.get("text", ""))
		elif operatie.tag in ("alias", "compatibil") and entry in noduri:
			if operatie.tag == "compatibil":
				inlocuitor = next((x for x in principal.iter() if x is not noduri[entry] and x.get("entryID") == entry), None)
				if inlocuitor is not None:
					parinte_nou = next((p for p in principal.iter() if inlocuitor in list(p)), None)
					sursa = parinti[noduri[entry]]
					id_sursa = sursa.find("id")
					if parinte_nou is not None and parinte_nou is not sursa and id_sursa is not None:
						if parinte_nou.find("id") is None:
							ET.SubElement(parinte_nou, "id", val=id_sursa.get("val", ""))
						parinte_nou.set("hdsExtensiiDoar", (parinte_nou.get("hdsExtensiiDoar", "") + " " + entry).strip())
						sursa.set("hdsExtensiiFara", (sursa.get("hdsExtensiiFara", "") + " " + entry).strip())
			parinti[noduri[entry]].remove(noduri[entry])
	# Grouping replaces the usage page with a submenu. Keep the clock editor linked to a visible setup.
	if "hds_ceas_pozitie" in noduri and "hds_ceas_ecran" in noduri:
		noduri["hds_ceas_pozitie"].set("web", noduri["hds_ceas_ecran"].get("web"))
	rez.remove(plan)
	cache[radacina] = rez
	return rez


def hdsExtensiiPreferinte(nod, intrari):
	"""Keep a single override, in the same group as its destination."""
	doar = set(nod.get("hdsExtensiiDoar", "").split())
	fara = set(nod.get("hdsExtensiiFara", "").split())
	return [x for x in intrari if (not doar or (len(x) > 2 and x[2] in doar)) and
		(len(x) <= 2 or x[2] not in fara)]


def hdsSursaOrdinePreferinte(cheie):
	# A new choice for the group has priority; until then, the old order is inherited.
	return {"hds_aspect_grup": "gui_menu", "hds_comenzi_grup": "system_menu",
		"hds_disc_ram_grup": "harddisk", "hds_standby_grup": "system_menu",
		"hds_osd_grup": "gui_menu"}.get(cheie, cheie)


def hdsIdPreferinte(entry):
	return "hds_montare_discuri" if hdsPreferinteGrupate() and entry == "hds_sistem_montare_discuri" else entry


class HdsArborePreferinte:
	"""Keep the object imported by menu callers, with the root chosen at use."""
	def __init__(self, arbore):
		self.arbore = arbore

	def getroot(self):
		return hdsMeniuPreferinte(self.arbore.getroot())


def hdsNodPreferinte(nod, radacina):
	entry, cheie = nod.get("entryID"), nod.get("key")
	entry = hdsIdPreferinte(entry)
	for candidat in radacina.find("menu").iter():
		if (entry and candidat.get("entryID") == entry) or (cheie and candidat.get("key") == cheie):
			return candidat
	return nod


def hdsAntenaGrupata():
	try:
		return bool(config.usage.hds_antena_grupata.value)
	except (AttributeError, KeyError):
		return False


def hdsIdAntena(entry):
	if not hdsAntenaGrupata():
		return entry
	return {"hds_tunere_scanare": "hds_antena", "hds_tunere_antena": "hds_antena",
		"hds_tunere_scanare_canale": "hds_scanare", "hds_tunere_setari_tuner": "hds_antena_tuner"}.get(entry, entry)


def hdsMeniuAntena(radacina):
	"""A single reception organization, without writes to equipment configuration."""
	if radacina is None or not hdsAntenaGrupata():
		return radacina
	from weakref import WeakKeyDictionary
	import copy
	cache = getattr(hdsMeniuAntena, "cache", None)
	if cache is None:
		cache = hdsMeniuAntena.cache = WeakKeyDictionary()
	if radacina in cache:
		return cache[radacina]
	rez = copy.deepcopy(radacina)
	principal = rez.find("menu")
	if principal is None:
		return radacina
	noduri = {n.get("entryID"): n for n in principal.iter() if n.get("entryID")}
	if not all(k in noduri for k in ("hds_antena", "hds_tunere_scanare", "hds_scanare")):
		return radacina
	antena = noduri["hds_antena"]
	tunere = noduri["hds_tunere_scanare"]
	parinti = {c: p for p in principal.iter() for c in p}
	# The group occupies the familiar place of tuners in Settings. Antenna ID and key remain.
	parinte = parinti[tunere]
	pozitie = list(parinte).index(tunere)
	parinti[antena].remove(antena)
	parinte.remove(tunere)
	parinte.insert(pozitie, antena)
	antena.set("weight", tunere.get("weight", "60"))
	antena.set("text", N_("Antenă, tunere și scanare"))
	antena.set("description", N_("Reglezi antena și tunerele, verifici semnalul și cauți canale din același meniu."))
	# The group opens in the common web engine; tools keep their URLs.
	antena.attrib.pop("web", None)
	antena.set("hdsAntenaExtensii", "hds_tunere_scanare")
	for copil in tunere:
		if copil.tag == "item" and hdsIdAntena(copil.get("entryID")) == copil.get("entryID"):
			antena.append(copil)
	parinti[noduri["hds_scanare"]].remove(noduri["hds_scanare"])
	noduri["hds_scanare"].set("weight", "70")
	antena.append(noduri["hds_scanare"])
	cache[radacina] = rez
	return rez


class HdsArboreAntena:
	def __init__(self, arbore):
		self.arbore = arbore

	def getroot(self):
		return hdsMeniuAntena(self.arbore.getroot())


def hdsNodAntena(nod, radacina):
	entry = hdsIdAntena(nod.get("entryID") or nod.get("key"))
	for candidat in radacina.iter("menu"):
		if candidat.get("entryID") == entry or candidat.get("key") == entry:
			return candidat
	return nod


def hdsExtensiiAntena(nod, intrari, furnizor):
	"""Overrides of both menus remain accessible; do not load new extensions."""
	rez = list(intrari or [])
	for cheie in nod.get("hdsAntenaExtensii", "").split():
		rez.extend(furnizor(cheie) or [])
	if not nod.get("hdsAntenaExtensii"):
		return rez
	final = []
	for x in rez:
		if len(x) < 3:
			continue
		tinta = hdsIdAntena(x[2])
		conflict = next((y for y in rez if len(y) > 2 and y[2] == tinta), None)
		if tinta != x[2] and conflict is not None:
			if conflict[1] is x[1]:
				continue
			# Two different functions do not become one just because the IDs are aliases.
			final.append(x)
		else:
			final.append(tuple(x[:2]) + (tinta,) + tuple(x[3:]))
	return final


def hdsOrdineAntena(cheie, toate):
	"""Inherit old preferences in memory, without migration or saving."""
	if hdsAntenaGrupata() and cheie == "hds_antena" and "hds_antena_unita" in toate:
		return list(toate["hds_antena_unita"])
	rez = list(toate.get(cheie or "", []))
	if hdsAntenaGrupata() and cheie == "hds_antena":
		for entry in toate.get("hds_tunere_scanare", []):
			entry = hdsIdAntena(entry)
			if entry not in rez and entry != "hds_antena":
				rez.append(entry)
	return rez


def hdsPregatesteOrdineAntena(cheie, toate, fabrica=False):
	"""The new arrangement has its own space; returning to No keeps the old preferences exactly."""
	if hdsAntenaGrupata() and cheie == "hds_antena":
		valori = [] if fabrica else hdsOrdineAntena(cheie, toate)
		cheie = "hds_antena_unita"
		toate[cheie] = valori
	return cheie

import os

config.usage = ConfigSubsection()
config.usage.hds_antena_grupata = ConfigYesNo(default=False)
config.usage.hds_standby_dupa_curent = ConfigYesNo(default=False)
config.usage.hds_standby_dupa_curent_secunde = ConfigSelection(default='60', choices=[
	('30', '30 s'), ('60', '60 s'), ('120', '120 s'), ('300', '300 s')])
config.usage.alternative_number_mode = ConfigYesNo(default=False)


def _hdsNumberingChanged(element):
	try:
		from Screens.InfoBar import InfoBar
		selector = InfoBar.instance and InfoBar.instance.servicelist
		if selector is not None:
			root = selector.getRoot()
			if root is not None:
				selector.servicelist.setNumberOffset(selector.getBouquetNumOffset(root))
	except Exception as e:
		print("[UsageConfig] channel numbering: %r" % (e,))


config.usage.alternative_number_mode.addNotifier(_hdsNumberingChanged, initial_call=False)
config.usage.hds_nume_local_model = ConfigYesNo(default=False)
config.usage.alternative_number_mode = ConfigYesNo(default=False)


def _hdsNumberingChanged(element):
	try:
		from Screens.InfoBar import InfoBar
		selector = InfoBar.instance and InfoBar.instance.servicelist
		if selector is not None:
			root = selector.getRoot()
			if root is not None:
				selector.servicelist.setNumberOffset(selector.getBouquetNumOffset(root))
	except Exception as e:
		print("[UsageConfig] channel numbering: %r" % (e,))


config.usage.alternative_number_mode.addNotifier(_hdsNumberingChanged, initial_call=False)
config.usage.hds_epg_multiple_countries = ConfigYesNo(default=False)
config.usage.hds_epg_vpn = ConfigYesNo(default=False)
config.usage.hds_backup_english_name = ConfigYesNo(default=False)
config.usage.hds_epg_countries = ConfigText(default="", fixed_size=False)
config.usage.keymap = ConfigText(default = eEnv.resolve("${datadir}/enigma2/keymap.xml"))
# LCD themes read the value via ConfigEntryTest and show the flashing REC sign.
config.usage.blinking_rec_symbol_during_recording = ConfigYesNo(default=True)
# HDSatelit: stream relay of the access module, with neutral names; values saved under the previous name pass here at
# first startup (Components/HdsMutareSetari.py, called after defining keys in config.misc, below).
config.usage.acces_streamrelay_url = ConfigText(default = "http://127.0.0.1:17999")
config.usage.acces_streamrelay_port = ConfigNumber(default = 17999)
config.usage.acces_streamrelay_delay = ConfigNumber(default = 50)
# HDSatelit: hasattr(config, ...) is NOT safe -- ConfigSubsection.__getattr__ raises
# KeyError (not AttributeError) for a missing key, and hasattr() in Python 3 catches only
# AttributeError. This module is imported very early at startup; if the import order ever
# changes and config.misc is actually missing here, hasattr() would have crashed the entire startup.
if "misc" not in config.content.items:
	config.misc = ConfigSubsection()
config.misc.acces_streamrelay_url = ConfigText(default = "http://127.0.0.1:17999")
config.misc.acces_streamrelay_port = ConfigNumber(default = 17999)
config.misc.acces_streamrelay_delay = ConfigNumber(default = 50)


def _mutaSetarileVechi():
	"""HDSatelit: relay values saved under the previous name pass to the keys above (only once: the old key is
	removed); any error here does not stop startup."""
	try:
		from .HdsMutareSetari import muta_releul_peste_tot
		muta_releul_peste_tot(config, lambda t: print("[UsageConfig] setare mutata: %s" % t))
	except Exception as e:
		print("[UsageConfig] mutarea setarilor vechi: %s" % e)


_mutaSetarileVechi()


def _stareStreamRelay():
	"""HDSatelit 0.7.1: Stream Relay status rows for the settings screen (hdsStare attribute, Screens/Setup.py)."""
	try:
		from Components import HdsStreamRelay
		return HdsStreamRelay.liniiStare()
	except Exception as e:
		print("[UsageConfig] starea Stream Relay: %s" % e)
		return []

def N_(text):
	"""Mark a text for translation without translating it now (xgettext -kN_): ConfigSelection translates descriptions upon
	display, and the chosen language activates after InitUsageConfig."""
	return text


def ngettext(unu, multe, n):
	"""Plural form from the active translation ("%d secundă" / "%d secunde"; in Romanian, singular with letters, "o secundă",
	and plural without "de", "20 secunde"), or None when the active language lacks the text (languages without new
	texts and startup, before language activation). enigma2 installs only _ (Components/Language.py), but _ is the
	translation object's method, so its catalog and ngettext are taken from there."""
	try:
		import builtins
		traducere = getattr(builtins.__dict__.get("_"), "__self__", None)
		catalog = getattr(traducere, "_catalog", None)
		if catalog is not None and (unu, 0) in catalog:
			# Form: % also works when the form for 1 does not have the number ("o secundă", "un minut" in ro.po).
			try:
				from Components.HdsPlural import Forma
			except ImportError:
				return traducere.ngettext(unu, multe, n)
			return Forma(traducere.ngettext(unu, multe, n), multe)
	except Exception as eroare:
		print("[UsageConfig] pluralul „%s”: %s" % (unu, eroare))
	return None


def _cuNumar(n, forma, unitate):
	"""20 seconds (or one second) from the translated plural form; without it, the number and unit are translated separately
	(20 seconds)."""
	return forma % n if forma else "%d %s" % (n, unitate)


def _alegeriCuNumere():
	"""Number choices for info bar duration and disk stop, in the currently active language. The text is composed of
	a number and unit, so ConfigSelection cannot translate it as a whole string (getMulti would search the entire text
	in the .po file); therefore, it is recomposed each time a language is activated. Seconds and minutes come from
	the translated plural (ngettext), so Romanian has "o secundă", "un minut", "o oră" (singular with letters) and "20
	secunde" (without "de")."""
	secunda, secunde = _("second"), _("seconds")
	minut, minute = _("minute"), _("minutes")
	ora, ore = _("hour"), _("hours")

	def sec(n):
		return _cuNumar(n, ngettext("%d secundă", "%d secunde", n), secunda if n == 1 else secunde)

	def mn(n):
		return _cuNumar(n, ngettext("%d minut", "%d minute", n), minut if n == 1 else minute)

	def hr(n):
		return _cuNumar(n, ngettext("%d oră", "%d ore", n), ora if n == 1 else ore)

	# Info bar: also longer durations (12..30 s); InfoBarGenerics uses the value, not the list position.
	infobar = [("0", _("no timeout"))] + [(str(n), sec(n)) for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 30)]
	disc = [("0", _("no standby")), ("10", sec(10)), ("30", sec(30)),
		("60", mn(1)), ("120", mn(2)), ("300", mn(5)), ("600", mn(10)),
		("1200", mn(20)), ("1800", mn(30)), ("3600", hr(1)), ("7200", hr(2)),
		("14400", hr(4))]
	return infobar, disc


def _traduAlegerileCuNumere():
	"""Called by Language.activateLanguage. The chosen value remains; the text remembered by getText/getMulti (_descr) is from
	the previous language, so it is ignored. An error is written here: activateLanguage catches any call exception
	and would report it as a non-existent language."""
	try:
		infobar, disc = _alegeriCuNumere()
		for element, alegeri in ((config.usage.infobar_timeout, infobar), (config.usage.hdd_standby, disc)):
			element.setChoices(alegeri, default = element.default)
			element._descr = None
	except Exception as eroare:
		print("[UsageConfig] alegerile cu numere nu s-au tradus: %s" % eroare)


def _setariCerutePluginuri():
	"""Settings not used by the image, read by plugins (config.usage.date...). They do not appear in any of our screens; a
	plugin can read and save them. Existing ones are not touched."""
	from Components.config import ConfigInteger, ConfigSelection, ConfigSubsection, ConfigText, ConfigYesNo, config

	def pune(sectiune, nume, element):
		if not hasattr(sectiune, nume):
			setattr(sectiune, nume, element)

	for sectiune in ("autolanguage", "timeshift", "epg", "recording", "subtitles", "misc"):
		if not hasattr(config, sectiune):
			setattr(config, sectiune, ConfigSubsection())
	pune(config.usage, "date", ConfigSubsection())
	for nume, implicit in (("dayfull", "%a %d.%m.%Y"), ("shortdayfull", "%a %d.%m.%Y"), ("daylong", "%A %d %B %Y"), ("dayshort", "%a %d.%m.%Y"), ("daysmall", "%a %d.%m"), ("full", "%d.%m.%Y"), ("long", "%d %B %Y"), ("short", "%d.%m.%Y"), ("compact", "%d.%m"), ("compressed", "%d%m%y"), ("display", "%d.%m.%Y")):
		pune(config.usage.date, nume, ConfigText(default=implicit))
	pune(config.usage, "time", ConfigSubsection())
	for nume, implicit in (("long", "%T"), ("short", "%R"), ("mins", "%R"), ("wide", False), ("display", "%R")):
		pune(config.usage.time, nume, ConfigYesNo(default=False) if implicit is False else ConfigText(default=implicit))
	for nume in ("subnetwork", "subnetwork_terrestrial", "subnetwork_cable", "movielist_trashcan", "check_timeshift"):
		pune(config.usage, nume, ConfigYesNo(default=True))
	for nume in ("alternative_number_mode", "sort_settings", "timeshift_skipreturntolive"):
		pune(config.usage, nume, ConfigYesNo(default=False))
	# Spinner: plugins that start a full-screen program (RetroGaming) read it and stop it with setSpinnerOnOff
	# (no effect for us, the kernel handles the spinner); without it, they wrote a warning to the log for every game.
	pune(config.usage, "show_spinner", ConfigYesNo(default=True))
	pune(config.usage, "servicelist_cursor_behavior", ConfigText(default="keep"))
	pune(config.usage, "show_menupath", ConfigText(default="small"))
	# Access module row in the theme bar made for OE-Alliance (MercPliExtraInfo converter: int(value) > 0); as in OE-Alliance:
	# 0 off, 1 one row, 2 two rows; without texts: it does not appear in any of our screens. Values are
	# numbers, as in OE-Alliance: current PliExtraInfo does `config.usage.show_cryptoinfo.value > 0`, which failed with
	# text "2" (TypeError) and left the theme's encoding bar empty (darog69, forum 1455, TCN 15.11.2026); the saved
	# text ("1") is read back as a number (ConfigSelection.fromstring).
	pune(config.usage, "show_cryptoinfo", ConfigSelection(default=2, choices=[(0, "0"), (1, "1"), (2, "2")]))
	# Where OE-Alliance themes get transponder data for the bar (feinfo.getAll(value == "settings")): as in OE-Alliance,
	# default "tuner"; BlueAccents-HD theme crashed on every channel without it (support 821342, 14.11.2026). No menu row.
	pune(config.usage, "infobar_frontend_source", ConfigSelection(default="tuner", choices=["settings", "tuner"]))
	pune(config.usage, "pic_resolution", ConfigText(default=""))
	pune(config.usage, "sleep_timer", ConfigText(default="0"))
	pune(config.usage, "sleepTimer", ConfigInteger(default=0, limits=(0, 86400)))
	pune(config.usage, "sleepTimerAction", ConfigText(default="deepstandby"))
	pune(config.epg, "histminutes", ConfigInteger(default=0, limits=(0, 999)))
	pune(config.misc, "epgcachepath", ConfigText(default="/etc/enigma2/"))
	# Hours for the initial EPG export value; our kernel does not keep additional history.
	pune(config.misc, "epgcache_outdated_timespan", ConfigInteger(default=0, limits=(0, 168)))
	pune(config.misc, "prev_wakeup_time", ConfigInteger(default=0, limits=(0, 2147483647)))
	pune(config.misc, "prev_wakeup_time_type", ConfigInteger(default=0, limits=(0, 9)))
	pune(config.misc, "lastrotorposition", ConfigInteger(default=9999, limits=(0, 9999)))
	for i in (1, 2, 3, 4):
		pune(config.autolanguage, "audio_autoselect%d" % i, ConfigText(default=""))
	for nume in ("check", "showinfobar", "showInfoBar"):
		pune(config.timeshift, nume, ConfigYesNo(default=True))
	for nume in ("skipReturnToLive", "stopWhileRecording", "stopwhilerecording"):
		pune(config.timeshift, nume, ConfigYesNo(default=False))
	pune(config.timeshift, "favoriteSaveAction", ConfigText(default="askuser"))
	pune(config.timeshift, "startDelay", ConfigInteger(default=0, limits=(0, 9999)))
	pune(config.timeshift, "startdelay", ConfigText(default="0"))
	pune(config.recording, "zap_margin_after", ConfigInteger(default=0, limits=(0, 999)))
	pune(config.recording, "zap_margin_before", ConfigInteger(default=0, limits=(0, 999)))
	pune(config.subtitles, "show", ConfigYesNo(default=True))
	# config.crash.*: names of logs and crashes from OE-Alliance, read by plugins at opening (player E2Kodi, 0.8.0:
	# SetareLipsa: crash and the screen would not open). For us, config.crash was only done in the Log Manager
	# (HdsJurnale.initConfigDetaliat), so it was missing at boot. enabledebug remains our "Detailed log" (same element,
	# initConfigDetaliat finds it); the rest changes nothing for us (logs and crashes are kept by enigma2.sh and HdsJurnale). The
	# values are those from there, with our behavior: a Python error in a plugin does not stop the interface (bsodpython stopped).
	from Components.config import NoSave
	pune(config, "crash", ConfigSubsection())
	pune(config.crash, "enabledebug", ConfigYesNo(default=False))
	pune(config.crash, "debug_path", ConfigText(default="/home/root/logs/", fixed_size=False))
	pune(config.crash, "debugLevel", ConfigInteger(default=0, limits=(0, 6)))
	pune(config.crash, "debugloglimit", ConfigInteger(default=4, limits=(1, 10)))
	pune(config.crash, "daysloglimit", ConfigInteger(default=8, limits=(1, 30)))
	pune(config.crash, "sizeloglimit", ConfigInteger(default=10, limits=(1, 250)))
	pune(config.crash, "lastfulljobtrashtime", ConfigInteger(default=-1, limits=(-1, 2147483647)))
	for nume, implicit in (("coredump", False), ("bsodpython", False), ("gstdebug", False), ("gstdot", False),
		("pystackonspinner", True), ("skin_error_crash", True)):
		pune(config.crash, nume, ConfigYesNo(default=implicit))
	pune(config.crash, "bsodpython_ready", NoSave(ConfigYesNo(default=False)))
	for nume, implicit in (("bsodhide", "1"), ("bsodmax", "3"), ("logtimeformat", "1"), ("debugTimeFormat", "2"),
		("gstdebugcategory", "*"), ("gstdebuglevel", "INFO")):
		pune(config.crash, nume, ConfigText(default=implicit, fixed_size=False))
	# config.streaming.*: streaming server settings from OE-Alliance, read by plugins written for those images (IPaudioPlus
	# 5.0 crashed at opening with SetareLipsa: streaming, assistants 544669 and 873451, 07.12.2026). Same names and
	# same default values as in OE-Alliance (stream_ecm, descramble, stream_eit, stream_ait, authentication) and plugin
	# API compatibility (descramble_client, stream_sdtbat); stream_sdt is the older name for stream_sdtbat. Our streaming server (Hds/DabT2/server8001.py)
	# does not read them: they remain settings that exist and have the default value; a plugin can read and save them.
	pune(config, "streaming", ConfigSubsection())
	for nume, implicit in (("stream_ecm", False), ("descramble", True), ("descramble_client", False), ("stream_eit", True),
		("stream_ait", True), ("stream_sdt", False), ("stream_sdtbat", False), ("authentication", False)):
		pune(config.streaming, nume, ConfigYesNo(default=implicit))


class NivelMereuExpert(ConfigSelection):
	"""config.usage.setup_level from 0.7.5 (LVL, Eduard 14.11.2026): all settings are always visible, without
	Simple / Intermediate / Expert. The value remains "expert" regardless of what is given: from /etc/enigma2/settings
	left over from 0.7.4 (simple, intermediate), from a settings copy restored without reboot, or from a plugin. All
	three choices remain, so .index is 2: level filters (Setup, Menu, ChannelSelection, settings search, web pages)
	and feed plugins that compare .index or .value continue to work and no longer hide anything. The value
	equal to the default is no longer written to settings, so the old row disappears at the first save."""

	def setValue(self, value):
		ConfigSelection.setValue(self, "expert")

	value = property(ConfigSelection.getValue, setValue)


class ScanBouquetName(ConfigText):
	def getValue(self):
		return _("Last Scanned")

	value = property(getValue, ConfigText.setValue)

	def save(self):
		pass


def _preiaAspectPostere(usage, cale):
	"""Only the installed two-card view identifies an old opt-in. Backups survive removal."""
	option = usage.hds_aspect_postere
	# Keep an explicit return to Standard across updates, even if the old file remains.
	option.save_forced = True
	if option.saved_value is not None or not usage.hds_postere.value:
		return
	try:
		with open(cale, "rb") as source:
			header = source.read(4096)
	except OSError:
		return
	if (b"class BaraPostere(Screen):" in header and b"self.latime = desktop.width() - 2 * self.margine" in header
			and b"self['eticheta0'].setText(_('Now'))" in header
			and b"self['eticheta1'].setText(_('Next'))" in header):
		option.value = "acum_urmeaza"
		option.save()


def InitUsageConfig():
	global config
	config.usage.hds_last_scanned_name = ScanBouquetName(default="Last Scanned")
	config.usage.hds_vreme_loc = ConfigYesNo(default=False)
	config.usage.hds_ipk_dosare = ConfigYesNo(default=False)
	config.usage.hds_extensii_imagine = ConfigYesNo(default=False)
	def _hdsCatalogChoice(element):
		try:
			from Components.HdsExtensiiLucru import catalogVechi
			catalogVechi()
		except ImportError:
			pass
	config.usage.hds_extensii_imagine.addNotifier(_hdsCatalogChoice, initial_call=False)
	config.usage.hds_pluginuri_pastreaza = ConfigYesNo(default=False)
	config.usage.hds_pluginuri_exacte = ConfigYesNo(default=False)
	config.usage.hds_copie_alte_locuri = ConfigYesNo(default=False)
	config.usage.showdish = ConfigYesNo(default = True)
	config.usage.hds_import_copii = ConfigYesNo(default=False)
	# HDSatelit: antenna rotation drawing (motor screens and /motor web page) seen from behind the antenna: east on the left,
	# west on the right, south at the top of the curve (Silviu, forum 683, 14.11.2026); No = west on the left. Yes
	# from factory since 0.7.7 (dorinelu, forum 795 #2676, and Silviu; coordinator decision 16.11.2026 03:20): those who chose
	# Yes keep it; No chosen manually has no row in settings (it was the default), so it also switches to Yes.
	config.usage.hds_motor_din_spate = ConfigYesNo(default = True)
	config.usage.hds_motor_unghi_manual = ConfigYesNo(default = False)
	config.usage.hds_aplicatii_exit_inapoi = ConfigYesNo(default = True)
	config.usage.hds_aplicatii_indicator_tv = ConfigYesNo(default = False)
	config.usage.hds_semnal_ton = ConfigYesNo(default = False)
	config.usage.hds_semnal_referinta = ConfigYesNo(default = False)
	config.usage.hds_semnal_istoric = ConfigYesNo(default = False)
	config.usage.hds_motor_bare_semnal = ConfigYesNo(default = False)
	config.usage.hds_motor_pas_program_viu = ConfigYesNo(default=False)
	config.usage.hds_motor_confirma_reglaj = ConfigYesNo(default=False)
	config.usage.hds_motor_pastreaza_antena = ConfigYesNo(default=False)
	config.usage.hds_tastatura_aspect_nou = ConfigYesNo(default=False)
	config.usage.hds_standby_scurt = ConfigYesNo(default=False)
	config.usage.hds_preferinte_grupate = ConfigYesNo(default=False)
	def _standbyScurt(element):
		from Components.SystemInfo import SystemInfo
		SystemInfo['HdsStandbyTvScurt'] = bool(element.value)
	config.usage.hds_standby_scurt.addNotifier(_standbyScurt)
	config.usage.hds_semnal_retea = ConfigYesNo(default = False)
	config.usage.hds_scan_confirm = ConfigYesNo(default = False)
	config.usage.hds_scan_signal = ConfigYesNo(default = False)
	# SCN1312A (0.8.2): with the channel on another tuner, EXIT lets the search run in the background (RED stops it); at the end, a message.
	config.usage.hds_scan_fundal = ConfigYesNo(default = False)
	# HDSatelit 0.7.7: rotation drawing ends at the antenna's practical limits (dorinelu, forum 795 #2676): minimum elevation
	# in degrees (Components/HdsMotorStare.elevatieDesen); 0 = horizon, as before; drawing only, not rotation.
	config.usage.hds_motor_elevatie_min = ConfigSelection(default = "0", choices = [(str(x), u"%d°" % x) for x in range(31)])
	# HDSatelit: blue button opens the bouquet list (Favorites first), not just Favorites.
	config.usage.multibouquet = ConfigYesNo(default = True)
	# OE-Alliance: numbered signs ("-" rows placed by Fast Scan instead of unused operator numbers) are not visible in the channel
	# list, but are counted (lib/service/listboxservice.cpp); they are only visible when moving. No menu row: nothing to choose,
	# the setting is here for plugins that read it.
	config.usage.hide_number_markers = ConfigYesNo(default = True)
	config.usage.multiepg_ask_bouquet = ConfigYesNo(default = False)
	# Graphic TV guide (Screens/HdsGhidGrafic.py, RW2 26.11.2026): Yes = EPG button (and other paths to the bouquet guide) opens
	# the grid; factory default No, guide in the list as before. The grid can be chosen anytime from 'Choose guide type'.
	config.usage.hds_ghid_grafic = ConfigYesNo(default = False)
	config.usage.hds_ghid_ok_inchide = ConfigYesNo(default = False)

	config.usage.quickzap_bouquet_change = ConfigYesNo(default = False)
	config.usage.e1like_radio_mode = ConfigYesNo(default = False)
	# Arrows open the current mode list. Saved values keep their previous meaning.
	config.usage.hds_sageata_sus = ConfigSelection(default = "current", choices = [
		("current", N_("Lista modului curent (TV sau radio)")),
		("radio", N_("Sus lista radio, jos lista TV")), ("tv_radio", N_("Sus lista TV, jos lista radio")),
		("tv", N_("Ambele deschid lista TV")), ("radio_radio", N_("Ambele deschid lista radio")),
		("zap", N_("Schimbă canalul (sus: următorul)")),
		("zap_invers", N_("Schimbă canalul (sus: anteriorul)"))])
	# HDSatelit CUR6 (tamiciav7, LinuxSat 164122 #971593): list opened with UP/DOWN (Screens/InfoBarGenerics.py,
	# _hdsSageata; Components/HdsSageti.cursor_pe_canal) has the cursor on the active channel. Not factory default: one
	# row above or below, as before. data/setup.xml (usage), in web /settings?id=usage.
	config.usage.hds_sageata_cursor = ConfigYesNo(default = False)
	config.usage.hds_ok_privire = ConfigSelection(default = "bara", choices = [
		("bara", N_("Arată bara de informații")), ("lista", N_("Deschide lista de canale"))])
	from Components.HdsTasteRapide import initConfigProfil
	initConfigProfil(config)
	config.usage.hds_stanga_dreapta_privire = ConfigSelection(default = "actual", choices = [
		("actual", N_("Comportamentul obișnuit")),
		("volum", N_("Volumul (stânga mai încet, dreapta mai tare)"))])
	# Circular list navigation; tiles keep their navigation.
	config.usage.hds_meniu_circular = ConfigYesNo(default=False)
	config.usage.hds_meniu_submeniuri = ConfigYesNo(default=False)
	config.usage.hds_meniu_unic = ConfigYesNo(default=False)
	# KMN0912A (AS774): digits in front of rows can be hidden; numeric keys still select the same rows.
	config.usage.hds_cifre_meniu = ConfigYesNo(default=True)
	config.usage.hds_pluginuri_meniu_principal = ConfigYesNo(default=True)
	config.usage.hds_sortare_rapida = ConfigYesNo(default=False)
	config.usage.hds_capturi_dosar_ales = ConfigYesNo(default=False)
	config.usage.hds_capturi_dosar = ConfigText(default="/media/hdd/screenshots", fixed_size=False)
	# HDSatelit: how menus, selection lists, and settings screens move at the screen edge (Components/Renderer/Listbox.py,
	# margineDerulare -> eListbox.setScrollMargin): row by row, with two rows visible under the cursor (default),
	# or page by page, as before; channel list and guide remain on pages. Applies to menus opened after the change.
	config.usage.hds_derulare_liste = ConfigSelection(default = "rand", choices = [
		("rand", N_("Rând cu rând")), ("pagina", N_("Pagină cu pagină"))])
	# HDSatelit: signs on the right of the row in the channel list (lib/service/listboxservice.cpp, serviceMarks; applied in
	# Components/ServiceList.py, hdsSemne): $ for encrypted channels and channel source (satellite, cable, terrestrial).
	config.usage.hds_semne_lista = ConfigSelection(default = "ambele", choices = [
		("ambele", N_("„$” la canalele codate și sursa")), ("codat", N_("Numai „$” la canalele codate")),
		("sursa", N_("Numai sursa (satelit, cablu, terestru)")), ("niciunul", N_("Fără semne"))])
	# 0.7.7 (BQT, Ozgur e-mail 6509): changed setting (on TV, at EXIT without saving back, or from web) is seen immediately
	# in the opened list once (Components/HdsListaSetari.reface -> ServiceList.hdsSemne), not only at the next opening.
	def _hdsSemneSchimbate(configElement):
		try:
			from Components.HdsListaSetari import reface
			reface()
		except Exception as e:
			print("[UsageConfig] semnele listei: %s" % e)
	config.usage.hds_semne_lista.addNotifier(_hdsSemneSchimbate, initial_call=False)
	alegeri_infobar, alegeri_disc = _alegeriCuNumere()
	config.usage.infobar_timeout = ConfigSelection(default = "8", choices = alegeri_infobar)
	config.usage.show_infobar_on_zap = ConfigYesNo(default = True)
	config.usage.show_infobar_on_skip = ConfigYesNo(default = True)
	config.usage.show_infobar_on_event_change = ConfigYesNo(default = True)
	# ECM row in the channel bar (HdsSignal EcmLine: CAID, ECM time, protocol, how much the access module decrypts the
	# channel) and DVB bitrate on the first page of the second bar (HdsSignal Debit); theme converters read them via
	# HdsCommon.optiune_usage, at each tick; in web: /settings?id=usage.
	config.usage.hds_bara_ecm = ConfigYesNo(default = False)
	config.usage.hds_bara_ecm_loc = ConfigSelection(default="sus", choices=[
		("sus", _("Sus")), ("jos", _("Jos la mijloc")), ("ambele", _("Ambele"))])
	config.usage.hds_bara_ecm_dreapta = ConfigYesNo(default=False)

	def _hdsLocEcm(element):
		if element is config.usage.hds_bara_ecm:
			if config.usage.hds_bara_ecm_loc.value == "sus" and not config.usage.hds_bara_ecm_dreapta.value:
				return
		elif not config.usage.hds_bara_ecm.value:
			return
		from Components.HdsTemaTv import actualizeazaLocEcm
		actualizeazaLocEcm()
	config.usage.hds_bara_ecm_dreapta.addNotifier(_hdsLocEcm, initial_call=False)
	config.usage.hds_bara_ecm_loc.addNotifier(_hdsLocEcm, initial_call=False)
	config.usage.hds_bara_ecm.addNotifier(_hdsLocEcm, initial_call=False)
	config.usage.hds_bara_bitrate = ConfigYesNo(default = False)
	config.usage.hds_bara_numar = ConfigYesNo(default = True)
	config.usage.hds_bara_ip_local = ConfigYesNo(default=False)
	config.usage.hds_bara_marime_sigla = ConfigSelection(default="tema", choices=[
		("tema", N_("După temă")), ("mare", N_("Mare"))])
	config.usage.hds_bara_ip = ConfigYesNo(default=False)
	config.usage.hds_bara_canal_sus = ConfigYesNo(default=False)
	config.usage.hds_bara_insigne_sub_fta = ConfigYesNo(default=False)
	config.usage.hds_bara_ci = ConfigYesNo(default = False)
	config.usage.hds_bara_retea_jos = ConfigYesNo(default=False)
	# 0.8.0 DBB0: SNR in dB and BER at the beginning of the ECM row in the channel bar (Converter/HdsSignal._semnal_bara).
	config.usage.hds_db_ber_bara = ConfigYesNo(default = False)
	# 0.8.0 (FX1, Lanus Digital-Forum 224632): the video codec (MPEG-2 / H.264 / HEVC) under the SD/HD/FHD/UHD label of
	# the channel bar (Converter/HdsInfo VideoCodecBar); off by default
	config.usage.hds_codec_bara = ConfigYesNo(default = False)
	config.usage.hds_rezolutie_bara = ConfigYesNo(default = False)
	# OPT1412A (forum 531 #8859, sarica1976, DM920), all No from factory = bar as before; in web: /settings?id=usage
	# full resolution 1920x1080i 50 instead of short form 1080i 50 (Converter/HdsInfo._resolution).
	config.usage.hds_rezolutie_intreaga = ConfigYesNo(default = False)
	# Ident (provider) of the ECM response after CAID in the bar's ECM row (HdsCommon.ecm_line).
	config.usage.hds_bara_ecm_ident = ConfigYesNo(default = False)
	# Video and audio separately in the first bar's bitrate box, instead of the sum (Converter/HdsInfo._bitrate_mbps).
	config.usage.hds_bara_bitrate_separat = ConfigYesNo(default = False)
	# 0.8.0 (FX1, tamiciav7 LinuxSat 232449 #501374): processor load, used memory and temperature in the channel bar
	# (Converter/HdsSignal SysBar, read every 2 s only while the bar is shown); off by default
	config.usage.hds_bara_sistem = ConfigYesNo(default = False)
	config.usage.hds_bara_epg_ok_descriere = ConfigYesNo(default = False)
	config.usage.hds_finder_ac = ConfigYesNo(default = False)
	config.usage.hds_finder_led = ConfigYesNo(default = False)
	config.usage.hds_finder_bip = ConfigYesNo(default = False)
	config.usage.hds_meniu_epg = ConfigYesNo(default = False)
	def _hdsMeniuEpg(element):
		SystemInfo["HdsEpgMeniu"] = bool(element.value)
	config.usage.hds_meniu_epg.addNotifier(_hdsMeniuEpg)
	config.usage.hds_bara_sistem_compact = ConfigYesNo(default = False)
	config.usage.hds_bara_stanga_personalizata = ConfigYesNo(default = False)
	config.usage.hds_bara_stanga = ConfigSelection(default="full", choices=[
		("full", _("Technical row")), ("type", _("Tuner letter and reception type")),
		("access", _("Access module status"))])
	config.usage.hds_ceas_permanent = ConfigYesNo(default = False)
	config.usage.hds_ceas_x = ConfigInteger(default=10000, limits=(0, 10000))
	config.usage.hds_ceas_y = ConfigInteger(default=0, limits=(0, 10000))
	# CAU0512A: "Looking for something?" when the user enters and exits menus without choosing anything (Components/HdsCautiCeva.py);
	# on from factory (second opinion: those who need it don't find the option), it can also be turned off from the window.
	config.usage.hds_cauti_ceva = ConfigYesNo(default = True)
	# 0.8.0 (FX1, Maumixio Digital-Forum 224632): "Sport azi" also in the main menu, after Media (data/menu.xml
	# hds_sport_azi_principal, requires HdsSportPrincipal); off by default, Media > Sport azi stays
	config.usage.hds_sport_principal = ConfigYesNo(default = False)

	def _hdsSportPrincipal(configElement):
		SystemInfo["HdsSportPrincipal"] = bool(configElement.value)
	config.usage.hds_sport_principal.addNotifier(_hdsSportPrincipal)
	# 0.8.1 (TDN0212F, Maumixio Digital-Forum 224632 post-8529055, coordinator decision 02.12.2026): "Movies and series"
	# under Media instead of the main menu. data/menu.xml: hds_filme_seriale_principal requires HdsFilmePrincipal,
	# hds_filme_seriale_media (last in Media) requires !HdsFilmePrincipal. Off by default: the main menu stays as it is.
	# The key is True by default, so a menu read where it is unknown keeps the factory layout.
	config.usage.hds_filme_in_media = ConfigYesNo(default = False)

	def _hdsFilmePrincipal(configElement):
		SystemInfo["HdsFilmePrincipal"] = not configElement.value
	config.usage.hds_filme_in_media.addNotifier(_hdsFilmePrincipal)
	config.usage.hds_arata_cautare = ConfigYesNo(default = True)
	config.usage.hds_cautare_principal = ConfigYesNo(default = True)

	def _hdsCautarePrincipal(configElement):
		visible = config.usage.hds_arata_cautare.value
		SystemInfo["HdsAscundeCautare"] = not visible
		SystemInfo["HdsCautarePrincipal"] = visible and config.usage.hds_cautare_principal.value
	config.usage.hds_arata_cautare.addNotifier(_hdsCautarePrincipal)
	config.usage.hds_cautare_principal.addNotifier(_hdsCautarePrincipal)
	# Hops and reader label on the module page and in the ECM row (Components/HdsEcm.sursa: never addresses, nothing
	# while support or a capture for a report is running); off from factory.
	config.usage.hds_ecm_hopuri_cititor = ConfigYesNo(default = False)
	config.usage.hds_ecm_server = ConfigYesNo(default = False)
	# TDN0112S (Rule 0): reader and host remain on screen even while support or a capture is running
	# (Components/HdsEcm._poatePleca); No = hidden then, as before. Yes from factory since 02.12.2026 (coordinator decision,
	# Rule 0, round-0013/TDN0112S/HOTARARI-LUATE.md). Ports and login data are never shown.
	config.usage.hds_ecm_si_in_asistenta = ConfigYesNo(default = True)
	config.usage.hds_ocupare_locuri = ConfigYesNo(default=False)
	from Components import HdsCacheMemorie
	config.usage.hds_cache_auto = ConfigSelection(default="0", choices=[
		("0", _("Oprită")), ("15", _("15 minute")), ("30", _("30 de minute")),
		("60", _("O oră")), ("120", _("2 ore")), ("360", _("6 ore")), ("720", _("12 ore"))])
	config.usage.hds_cache_auto.addNotifier(HdsCacheMemorie.programeaza)
	config.usage.hds_cache_manual = ConfigYesNo(default=False)
	config.usage.hds_spatiu_automat = ConfigYesNo(default=False)
	# TDN0112S (TODO 15.11 10:05 MI2, Rule 0): complete shutdown and reboot of the receiver requested by applications on port
	# 80 (/web/powerstate?newstate=1 or 2, like on 8081; HdsWebControl/aplicatii_web.py); No = refused, as before. Yes
	# from factory since 02.12.2026 (coordinator decision, Rule 0, round-0013/TDN0112S/HOTARARI-LUATE.md).
	config.usage.hds_powerstate_aplicatii = ConfigYesNo(default=True)
	config.usage.hds_postere_tmdb = ConfigYesNo(default=False)
	config.usage.hds_panou_grafic = ConfigYesNo(default=False)
	config.usage.hds_postere_disc = ConfigYesNo(default=False)
	config.usage.hds_albastru_extensii = ConfigYesNo(default=False)
	config.usage.hds_postere = ConfigYesNo(default=False)
	config.usage.hds_lista_postere = ConfigSelection(default="0", choices=[("0", _("Nu")), ("3", "3"), ("4", "4"),
		("4_dreapta", _("4 în dreapta jos"))])
	# FAE1612R: title logo beside the poster (the "sticker" of Luka-FHD); off keeps the poster alone
	config.usage.hds_postere_sigla = ConfigYesNo(default=False)
	config.usage.hds_bara_externa_sus = ConfigYesNo(default=False)
	config.usage.hds_aspect_postere = ConfigSelection(default="standard", choices=[
		("standard", N_("Standard")), ("acum_urmeaza", N_("Acum și Urmează")), ("lateral", N_("Afișe laterale"))])
	_preiaAspectPostere(config.usage, os.path.join(os.path.dirname(__file__), "..", "Screens", "HdsBaraPostere.py"))
	config.usage.hds_adaugiri_alte_teme = ConfigYesNo(default=True)
	config.usage.hds_bara_sus = ConfigYesNo(default=False)
	config.usage.hds_bara_reglaj = ConfigYesNo(default=False)
	config.usage.hds_bara_margini = ConfigSelection(default="72", choices=[(str(i), "%d px" % i) for i in range(0, 145, 6)])
	config.usage.hds_bara_jos = ConfigSelection(default="12", choices=[(str(i), "%d px" % i) for i in sorted([46] + list(range(0, 145, 6)))])
	def deschideBara(session):
		from Components.HdsTemaTv import previzualizareBara
		return previzualizareBara(session)
	for reglaj in (config.usage.hds_bara_reglaj, config.usage.hds_bara_margini, config.usage.hds_bara_jos):
		reglaj.hdsDeschide = deschideBara
	config.usage.hds_extensii_incluse = ConfigYesNo(default=False)
	# DAL0912A (AS681, AS829; Eduard 09.12.2026 21:47-21:48): Extensions (Installed tab) as list or as tiles, separate from the
	# main menu; "Like main menu" from factory = as before for those who have the list menu. Key 0 in Extensions and the button
	# in /extensions write List or Tiles (Components/HdsExtensiiDale.py); in web: /settings?id=usage. Descriptions with N_ (translated
	# at display by ConfigSelection.getText): with _() here "Listă" became "List" in Romanian (language was not chosen).
	config.usage.hds_extensii_aspect = ConfigSelection(default="meniu", choices=[
		("meniu", N_("Ca meniul principal")), ("lista", N_("Listă")), ("dale", N_("Dale"))])
	config.usage.hds_ci_alocari_meniu = ConfigYesNo(default=True)
	config.usage.hds_debit_bara = ConfigSelection(default = "da", choices = [
		("nu", _("Nu")), ("da", _("Da")), ("statistici", _("Da, cu minim, maxim și medie"))])
	config.usage.hide_zap_errors = ConfigYesNo(default = False)
	config.usage.hdd_standby = ConfigSelection(default = "600", choices = alegeri_disc)
	# 0.8.0: on-screen announcement when inserting and removing a stick, hard disk, or card (Components/HdsAnuntStocare.py).
	config.usage.hds_anunt_stocare = ConfigYesNo(default = True)
	# HOT0212A (TDN0112S nr 217, lme forum 1582 #2792): flag of the chosen language on the boot screen, above the
	# version row; No from factory = screen as before. Read from the settings file at boot (Components/HdsSemnaturaPornire).
	config.usage.hds_steag_pornire = ConfigYesNo(default = False)
	# Chosen language activates after InitUsageConfig (SetupDevices), so the texts composed above appear in English.
	from Components.Language import language
	language.addCallback(_traduAlegerileCuNumere)
	config.usage.output_12V = ConfigSelection(default = "do not change", choices = [
		("do not change", _("do not change")), ("off", _("off")), ("on", _("on")) ])

	# HDSatelit 0.7.5 (tester request, forum 795, tested on Vu+ Solo4K): 0 with PiP on swaps images by default
	# (large screen and PiP); "standard" (previous channel) remains to be chosen in Settings, under Key 0 behavior.
	config.usage.pip_zero_button = ConfigSelection(default = "swap", choices = [
		("standard", _("standard")), ("swap", _("swap PiP and main picture")),
		("swapstop", _("move PiP to main picture")), ("stop", _("stop PiP")) ])

	config.usage.default_path = ConfigText(default = resolveFilename(SCOPE_HDD))
	config.usage.timer_path = ConfigText(default = "<default>")
	config.usage.instantrec_path = ConfigText(default = "<default>")
	config.usage.timeshift_path = ConfigText(default = "/media/hdd/")
	config.usage.allowed_timeshift_paths = ConfigLocations(default = ["/media/hdd/"])

	config.usage.on_movie_start = ConfigSelection(default = "ask", choices = [
		("ask", _("Ask user")), ("resume", _("Resume from last position")), ("beginning", _("Start from the beginning")) ])
	config.usage.on_movie_stop = ConfigSelection(default = "movielist", choices = [
		("ask", _("Ask user")), ("movielist", _("Return to movie list")), ("quit", _("Return to previous service")) ])
	config.usage.on_movie_eof = ConfigSelection(default = "ask", choices = [
		("ask", _("Ask user")), ("movielist", _("Return to movie list")), ("quit", _("Return to previous service")), ("pause", _("Pause movie at end")) ])

	# 0.7.5 (LVL): all settings visible, always (see NivelMereuExpert); "Setup Mode" row is no longer in setup.xml.
	config.usage.setup_level = NivelMereuExpert(default = "expert", choices = [
		("simple", _("Simple")),
		("intermediate", _("Intermediate")),
		("expert", _("Expert")) ])
	config.usage.hds_teme_mesaje = ConfigYesNo(default = True)

	config.usage.on_long_powerpress = ConfigSelection(default = "show_menu", choices = [
		("show_menu", _("show shutdown menu")),
		("shutdown", _("immediate shutdown")),
		("standby", _("Standby")) ] )
	
	# HD Satelit OS (OSL2812A): the power button of a computer turns it off, as people expect; on a receiver it stays standby
	config.usage.on_short_powerpress = ConfigSelection(default = "shutdown" if os.path.exists("/etc/hdsatelit-os") else "standby", choices = [
		("show_menu", _("show shutdown menu")),
		("shutdown", _("immediate shutdown")),
		("standby", _("Standby")) ] )


	config.usage.alternatives_priority = ConfigSelection(default = "0", choices = [
		("0", "DVB-S/-C/-T"),
		("1", "DVB-S/-T/-C"),
		("2", "DVB-C/-S/-T"),
		("3", "DVB-C/-T/-S"),
		("4", "DVB-T/-C/-S"),
		("5", "DVB-T/-S/-C") ])

	config.usage.show_event_progress_in_servicelist = ConfigYesNo(default = False)
	config.usage.hds_progres_lista_pozitie = ConfigSelection(default = "stanga", choices = [
		("stanga", N_("Stânga (înainte de nume)")), ("dreapta", N_("Dreapta (după nume)"))])
	culori_lista = [
		("tema", N_("După temă")), ("fca311", "#FCA311"), ("ffffff", N_("Alb")),
		("4fd18b", N_("Verde")), ("9fb4ff", N_("Albastru")), ("ff6b5e", N_("Roșu")),
		("f1c40f", N_("Galben"))]
	config.usage.hds_lista_culoare_progres = ConfigSelection(default="tema", choices=culori_lista)
	config.usage.hds_lista_culoare_epg = ConfigSelection(default="tema", choices=culori_lista[:])
	config.usage.hds_dab_dupa_terestru = ConfigYesNo(default=False)
	config.usage.hds_randuri_lista = ConfigSelection(default = "tema", choices = [
		("tema", N_("După temă"))] + [(str(n), str(n)) for n in range(1, 41)])
	# HDSatelit (0.7.5, tamiciav7, LinuxSat 164126): text size in the channel list, separate from rows per page. Each step
	# = 10% of theme size (-3 = 70%, +5 = 150%) for name, description, number, and progress bar; with "Rows per
	# page" By theme, the row grows or shrinks with the text, so the logo does too. Components/ServiceList.py (setMode).
	config.usage.hds_marime_text_lista = ConfigSelection(default = "tema", choices = [
		("tema", N_("După temă"))] + [(str(n), "%+d" % n) for n in (-3, -2, -1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)])

	def _hdsListaCanaleReface(configElement):
		# Channel list opened once (screen remains in memory) adjusts immediately, without reboot.
		try:
			from Screens.InfoBar import InfoBar
			ecran = InfoBar.instance and InfoBar.instance.servicelist
			lista = getattr(ecran, "servicelist", None)
			if lista is not None and lista.instance is not None:
				lista.setMode(lista.mode)
		except Exception as e:
			print("[UsageConfig] lista de canale: %s" % e)
	# HDSatelit (0.7.5, tamiciav7, LinuxSat; Eduard 13.11 22:27: option, not factory default): channel list appearance.
	# "Ordinary" = theme's screens as before; "Large list" = full screen, list on ~2/3 on the left, channel image and guide on
	# the right, colored buttons bottom right (HdsListaCanaleMare* screens in the theme). 'Medium list, two rows' (LAN0112A,
	# Lanus 01.12.2026: 'Medio due righe' next to 'Grande due righe'): same large screen, row 1.5 times the theme row
	# instead of 2, so more channels per page. Seen immediately, without
	# reboot (Components/HdsAspectLista.py); text size and rows per page also apply over the large list.
	config.usage.hds_aspect_lista = ConfigSelection(default = "obisnuit", choices = [
		("obisnuit", N_("Obișnuit")), ("mare", N_("Lista mare")),
		("doua_randuri", N_("Două rânduri")), ("mediu_doua_randuri", N_("Lista medie, două rânduri")),
		("mare_doua_randuri", N_("Lista mare, două rânduri"))])
	from Components.HdsAspectLista import initCompatLista
	initCompatLista(config.usage)
	config.usage.hds_marime_text_lista.addNotifier(_hdsListaCanaleReface, initial_call=False)
	config.usage.hds_randuri_lista.addNotifier(_hdsListaCanaleReface, initial_call=False)
	config.usage.hds_lista_culoare_progres.addNotifier(_hdsListaCanaleReface, initial_call=False)
	config.usage.hds_lista_culoare_epg.addNotifier(_hdsListaCanaleReface, initial_call=False)
	config.usage.hds_aspect_lista.addNotifier(_hdsListaCanaleReface, initial_call=False)

	def _hdsAspectLista(configElement):
		try:
			from Components.HdsAspectLista import laSchimbare
			laSchimbare(configElement)
		except Exception as e:
			print("[UsageConfig] aspectul listei de canale: %s" % e)
	config.usage.hds_aspect_lista.addNotifier(_hdsAspectLista, initial_call=False)
	# HDSatelit: in 'Satellites' list (Screens/ChannelSelection.py, hdsUmpleSateliti) and 'Providers' and 'New' rows of
	# each satellite, under its header; off from factory: single row per satellite (providers on yellow button).
	config.usage.hds_lista_furnizori_nou = ConfigYesNo(default = False)
	# HDSatelit OKP6 (yazoo, forum 1936): OK in channel list previews the channel (Screens/ChannelSelection.py,
	# hdsPrevizualizeaza); No from factory = OK starts the channel and closes the list, as before. In web
	# /settings?id=hds_lista_canale (data/setup.xml).
	config.usage.hds_ok_previzualizare = ConfigYesNo(default = False)
	config.usage.hds_cursor_previzualizare = ConfigYesNo(default = False)
	# HDSatelit (0.7.4): 'Update channel list while watching' (data/setup.xml, usage section; in web /settings?id=usage). On
	# from factory, as before: on the watched channel, lib/dvb/pmt.cpp (SDTScanEvent) puts into the list what the
	# transponder scan finds (new channels, updated names, thus also channels deleted by the user). Off: list remains
	# as the user left it. C++ reads it at each scan end (getResolvedKey: "True" / "False"), so it applies immediately.
	config.usage.hds_actualizare_lista = ConfigYesNo(default = True)
	# HDSatelit (0.7.5, sosozah, forum 588 #2055): "Last Scanned" bouquet with channels found by the last scan
	# (lib/dvb/scan.cpp, hdsBuchetUltimaScanare), rewritten at each scan, as in OE-Alliance; on from factory. Off: it
	# is no longer written and exits the bouquet list. C++ reads it at each scan end ("True" / "False").
	config.usage.hds_ultima_scanare = ConfigYesNo(default = True)
	# HDSatelit (0.8.0, PMT0412A, our forum 800): 'Channel starts even when missing from PAT table' (data/setup.xml, usage
	# section; in web /settings?id=usage). On from factory: when transponder PAT does not have the channel SID (or comes
	# empty), lib/dvb/pmt.cpp (PATready, pidPmtRezerva) reads the PMT from the PID remembered in the list (c:19, learned at a
	# good PAT or scan). Off: channel remains with "service missing from PAT", as before. C++ reads it only when PAT does
	# not have the SID ("True" / "False"), so it applies immediately.
	config.usage.hds_pmt_din_memorie = ConfigYesNo(default = True)
	# HDSatelit: channel picons (Components/Renderer/Picon.py): off, no picon is shown (box remains empty,
	# transparent), while text on bars remains in place (Components/HdsPiconBare.py); changes on the fly.
	config.usage.hds_piconuri = ConfigYesNo(default = True)
	# No picon: "No picons yet" is visible in Settings and OK opens the installation (Components/HdsPiconInstalare.py).
	try:
		from Components.HdsPiconInstalare import leaga_setarea
		leaga_setarea(config.usage.hds_piconuri)
	except Exception as e:
		print("[UsageConfig] instalarea siglelor: %s" % e)
	# HDSatelit (0.7.5): internet TV functions, each with Yes/No (setup.xml hds_iptv_functii, web /settings pair). Off, the function
	# does nothing in the background: no request to the provider, no writing. TV guide
	# requested automatically ~90s after interface startup (Components/HdsIptvLucru._zilnic).
	config.usage.hds_iptv_ghid_pornire = ConfigYesNo(default = True)
	config.usage.hds_iptv_aspect = ConfigSelection(default="e2", choices=[
		("e2", _("Enigma2")), ("iptv", _("Stil aplicație IPTV numai la IPTV")),
		("dvb", _("Stil aplicație IPTV la satelit, cablu, terestru și DVB-I")), ("toate", _("Stil aplicație IPTV peste tot"))])
	config.usage.hds_iptv_fereastra = ConfigYesNo(default = True)
	# EXL6 (22.11.2026): holding EXIT closes the steps window until the next channel startup
	# (Components/HdsIptvRedare.Legatura._tastaExit, HdsIptvFereastraActions context in keymap.xml); not factory default, so
	# EXIT remains as it was.
	config.usage.hds_iptv_fereastra_exit = ConfigYesNo(default = False)
	# Indicator for channels that failed to start last time, with the reason (Components/HdsIptvSurse.noteazaNefunctional).
	config.usage.hds_iptv_semn = ConfigYesNo(default = True)
	# Average startup time for the last 5 starts (Components/HdsIptvSurse.notaPornire), kept in memory and written rarely.
	config.usage.hds_iptv_timp_pornire = ConfigYesNo(default = True)
	# real 4K channel search, in the background, once a week (Components/HdsIptv4K.py). Not factory default (coordinator,
	# 14.11.2026): a full search opens thousands of channels on the user's account, one after another, for hours (2.654 of channels, ~5 h
	# on the test receiver), and some providers block the account for such things. The user starts it from the menu or web when they want.
	config.usage.hds_iptv_4k = ConfigYesNo(default = False)
	# “Movies and series” (Screens/HdsFilmeSeriale.py, Components/HdsVod*.py; VOD 0.7.5): posters fetched from the internet,
	# position remembered for the movie (written to flash at most once every 5 minutes) and “Recently added” (full list, once a day).
	config.usage.hds_vod_poze = ConfigYesNo(default = True)
	config.usage.hds_vod_postere_mari = ConfigYesNo(default = False)
	config.usage.hds_iptv_live_intai = ConfigYesNo(default = False)
	config.usage.hds_media_coperti_mari = ConfigYesNo(default = False)
	config.usage.hds_tastatura_aspect_nou = ConfigYesNo(default = False)
	config.usage.hds_vod_continua = ConfigYesNo(default = True)
	config.usage.hds_vod_recente = ConfigYesNo(default = True)
	# Country categories (based on interface language: German -> DE, AT, CH) first in “Movies and series”.
	config.usage.hds_vod_tara = ConfigYesNo(default = True)
	# HDSatelit (0.7.5, IPI): internet channel that stopped restarts automatically (Components/HdsIptvReconectare.py);
	# internet channel picons fetched from the provider list (Components/HdsIptvSigle.py); Xtream account status (expiry,
	# connections) read only when the user opens IPTV on the TV or web (HdsIptvClient.stareContXtream).
	config.usage.hds_video_software_intreaba = ConfigYesNo(default = True)
	config.usage.hds_iptv_reconectare = ConfigYesNo(default = True)
	config.usage.hds_iptv_recuperare_rapida = ConfigYesNo(default = False)
	config.usage.hds_iptv_linie_lenta = ConfigYesNo(default = False)
	# VOD0112A (AS346 support, 01.12.2026): Stalker portal channels remaining on 4097 move to 5002 bouquets (exteplayer3) while
	# ServiceApp is loaded (Components/HdsIptvSurse.playerBuchet); the change rewrites the portal bouquets.
	config.usage.hds_iptv_stalker_5002 = ConfigYesNo(default = True)
	def stalker5002Schimbat(element):
		try:
			from Components import HdsIptvLucru
			HdsIptvLucru.playerePortaluriSchimbate()
		except Exception as e:
			print("[UsageConfig] playerul portalurilor Stalker:", e)
	config.usage.hds_iptv_stalker_5002.addNotifier(stalker5002Schimbat, initial_call=False)
	config.usage.hds_iptv_surse_oficiale = ConfigYesNo(default = False)
	config.usage.hds_hbbtv_hls_public = ConfigYesNo(default = False)
	config.usage.hds_proba_porturi = ConfigYesNo(default = False)
	def probaPorturiSchimbata(element):
		from Components import HdsProbaPorturi
		HdsProbaPorturi.setareSchimbata(element)
	config.usage.hds_proba_porturi.addNotifier(probaPorturiSchimbata, initial_call=False)
	config.usage.hds_iptv_sigle = ConfigYesNo(default = True)
	config.usage.hds_iptv_cont = ConfigYesNo(default = True)
	# Past programs (Xtream provider archive), from MENU on the channel (Screens/HdsIptvArhiva.py); list requested only upon opening.
	config.usage.hds_iptv_arhiva = ConfigYesNo(default = True)
	# Broad EPG matching by channel name, for channels without tvg-id (Components/HdsIptvEpg._numeLarg).
	config.usage.hds_iptv_epg_larg = ConfigYesNo(default = True)
	# Time offset for internet TV guide (Components/HdsIptvEpg.decalaj), for providers with incorrect time; 0 = none.
	config.usage.hds_iptv_decalaj_epg = ConfigSelection(default = "0", choices = [("0", _("Fără decalaj"))] +
		[(str(h), ("+%g h" % h if h > 0 else "%g h" % h).replace(".", ",")) for h in
		(-12, -11, -10, -9, -8, -7, -6, -5, -4, -3, -2, -1.5, -1, -0.5, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)])

	config.usage.blinking_display_clock_during_recording = ConfigYesNo(default = False)

	config.usage.show_message_when_recording_starts = ConfigYesNo(default = True)

	config.usage.load_length_of_movies_in_moviellist = ConfigYesNo(default = True)
	
	def TunerTypePriorityOrderChanged(configElement):
		setTunerTypePriorityOrder(int(configElement.value))
	config.usage.alternatives_priority.addNotifier(TunerTypePriorityOrderChanged, immediate_feedback=False)

	def setHDDStandby(configElement):
		for hdd in harddiskmanager.HDDList():
			hdd[1].setIdleTime(int(configElement.value))
	config.usage.hdd_standby.addNotifier(setHDDStandby, immediate_feedback=False)

	def set12VOutput(configElement):
		if configElement.value == "on":
			Misc_Options.getInstance().set_12V_output(1)
		elif configElement.value == "off":
			Misc_Options.getInstance().set_12V_output(0)
	config.usage.output_12V.addNotifier(set12VOutput, immediate_feedback=False)

	SystemInfo["12V_Output"] = Misc_Options.getInstance().detected_12V_output()

	config.usage.keymap = ConfigText(default = eEnv.resolve("${datadir}/enigma2/keymap.xml"))
	config.usage.acces_streamrelay_url = ConfigText(default = "http://127.0.0.1:17999")
	config.usage.acces_streamrelay_port = ConfigNumber(default = 17999)
	config.usage.acces_streamrelay_delay = ConfigNumber(default = 50)
	config.misc.acces_streamrelay_url = ConfigText(default = "http://127.0.0.1:17999")
	config.misc.acces_streamrelay_port = ConfigNumber(default = 17999)
	config.misc.acces_streamrelay_delay = ConfigNumber(default = 50)
	# 0.7.0 (Stream Relay, Components/HdsStreamRelay.py): relay address is also written from web (/settings?id=hds_stream_relay;
	# setari_web.py receives it only with web_text_max).
	config.misc.acces_streamrelay_url.web_text_max = 64
	# 0.7.0: channel streams (server 8001, Hds/DabT2/server8001.py) also for
	# other devices on the home network (a Stream Relay from another receiver); off: only 127.0.0.1, as before.
	# On: only private addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x, 169.254.x.x), never from the
	# internet. ON by default, as nothing stops programs in the house (not even the stream
	# on 8001); phone app m3u lists (aplicatii_web.PORT_FLUX) point directly to 8001.
	config.misc.hds_fluxuri_retea_acasa = ConfigYesNo(default=True)
	# 0.7.4 (OE-Alliance): standard name read by plugins written for other images (PlutoTV chooses its keys based on
	# it). Yes = in lists LEFT/RIGHT page up/down, i.e., our list style; without screen, it changes nothing for us.
	config.misc.actionLeftRightToPageUpPageDown = ConfigYesNo(default=True)
	# 0.7.4 (forum request, topic 1025): automatic passage through Stream Relay for channels with ICAM (Sky
	# Deutschland, 098C / 098D), without a manual list (Components/HdsStreamRelay.py, AUTOMATIC PASSAGE). OFF by default
	# since 12.11.2026: the receiver decrypts ICAM channels itself (SoftCSA), on TV and in the stream to the browser, while
	# the relay stopped their stream in the browser. Whoever wants it turns it on from Stream Relay settings. Systems: a text
	# (expert, also from web); empty or incorrect = factory defaults (also used by HdsSoftCsa for ICAM channel recognition).
	# Upon change, the zap link is applied or removed on the fly.
	config.misc.hds_streamrelay_icam = ConfigYesNo(default=False)
	config.misc.hds_streamrelay_necunoscute = ConfigYesNo(default=False)
	config.misc.hds_streamrelay_icam_caid = ConfigText(default="098C,098D", fixed_size=False)
	config.misc.hds_streamrelay_icam_caid.web_text_max = 64

	def _trecereaSingura(_el):
		try:
			from Components import HdsStreamRelay
			HdsStreamRelay.setareSchimbata()
		except Exception as e:
			print("[UsageConfig] trecerea singura Stream Relay: %s" % e)
	config.misc.hds_streamrelay_icam.addNotifier(_trecereaSingura, initial_call=False)
	config.misc.hds_streamrelay_icam_caid.addNotifier(_trecereaSingura, initial_call=False, immediate_feedback=False)
	# 0.7.1: in the Stream Relay screen (Screens/Setup.py) and its web page (setari_web.py), above the help for each row, the
	# current status: how many channels the list has, where it is added from, if the relay responds and
	# why not (HdsStreamRelay.liniiStare; module loads only when opening the screen).
	for _el in (config.misc.acces_streamrelay_url, config.misc.acces_streamrelay_port, config.misc.acces_streamrelay_delay,
			config.misc.hds_fluxuri_retea_acasa, config.misc.hds_streamrelay_icam, config.misc.hds_streamrelay_icam_caid,
			config.misc.hds_streamrelay_necunoscute):
		_el.hdsStare = _stareStreamRelay
	_mutaSetarileVechi()
	# 0.8.0 (CAS1, Eduard 28.11.2026, after AS270): access system order learned on the channel (Components/HdsOrdineAcces.py).
	# Yes by default: when a “P:” rule in the user's <x>.dvbapi file puts a non-responding system first on a channel,
	# the receiver writes “I: CAID:000000:SID” at the top of the file, in its own block (system bypassed only on that
	# channel; user rows remain). No: block is removed, module uses only user rules. Screen: Conditional Access > Access system order; in
	# web /settings?id=hds_acces_ordine.
	config.misc.hds_acces_ordine = ConfigYesNo(default=True)

	def _ordineAcces(el):
		try:
			from Components import HdsOrdineAcces
			HdsOrdineAcces.setareSchimbata(el)
		except Exception as e:
			print("[UsageConfig] ordinea sistemelor de acces: %s" % e)
	config.misc.hds_acces_ordine.addNotifier(_ordineAcces, initial_call=False)

	def _stareOrdineAcces():
		try:
			from Components import HdsOrdineAcces
			return HdsOrdineAcces.liniiStare(_)
		except Exception as e:
			print("[UsageConfig] starea ordinii sistemelor de acces: %s" % e)
			return []
	config.misc.hds_acces_ordine.hdsStare = _stareOrdineAcces
	config.misc.hds_servere_direct = ConfigYesNo(default=False)
	# 0.8.0 (CAS2, Eduard 28.11.2026; CAS1 proposal): SoftCSA also in user-written configuration. Yes by default: when the
	# module starts (softcam.init script of oscam, oscam-emu and ncam packages from the feed), [dvbapi] from the user's <x>.conf
	# switches once to pmt_mode = 6 and extended_cw_api = 1 when the image has SoftCSA, [dvbapi] is on and listen_port is not
	# set; the previous copy remains next to the file (<x>.conf.hds-inainte). The script reads the row from /etc/enigma2/settings
	# (missing = Yes), so the setting is saved on the fly. No: user configuration remains as written. Screen: Conditional
	# Access > Access system order (same section); in web /setari?id=hds_acces_ordine.
	# CAS3: same options in screen and web page generated from setup.xml.
	config.misc.hds_acces_pornire_rapida = ConfigYesNo(default=True)
	config.misc.hds_acces_evenimente = ConfigYesNo(default=True)
	config.misc.hds_fluxuri_paza_browser = ConfigYesNo(default=False)
	config.misc.hds_acces_paza_fara_pid = ConfigYesNo(default=False)
	config.misc.hds_acces_releu_serviciu = ConfigYesNo(default=True)
	# SCB0112A (01.12.2026, Vu+ Duo 4K Lite, AS345 support): SoftCSA loop guard (Components/HdsStreamRelay.py, PazaBuclei).
	# Yes: a channel decrypted by the receiver whose loop writes nothing to the decoder (black screen, keys arrive) switches
	# automatically to the local 8001 stream, which works. No: channel remains on the loop, as before. Screen: Conditional
	# Access > Access system order; in web /settings?id=hds_acces_ordine.
	config.misc.hds_softcsa_flux_local = ConfigYesNo(default=True)
	config.misc.hds_acces_softcsa_om = ConfigYesNo(default=True)
	import enigma
	from Components import config as cfgCsa, HdsSoftCsa
	HdsSoftCsa.initDescifrare(config.misc, cfgCsa, enigma)
	config.misc.hds_acces_local_automat = ConfigYesNo(default=True)
	# OSP0412A (AS425, 04.12.2026, Amiko Viper 4K): at OSCam/NCam startup (Components/HdsAccesLocal.py). Web panel on
	# a free port: httpport from a receiver port or a started extension (OpenWebif brought from settings copy on 8888)
	# switches to the first free port from 8888. Internal reader: /dev/sciN without reader in <x>.server receives
	# one [reader] protocol = internal. Yes by default (repair); No: files remain as they are. Like the others,
	# it is saved on the fly (startup script reads settings). Screen: Conditional Access > Access system order; in
	# web /settings?id=hds_acces_ordine.
	config.misc.hds_acces_panou_port_liber = ConfigYesNo(default=True)
	config.misc.hds_acces_cititor_intern = ConfigYesNo(default=True)
	# CIT0912A (Eduard 09.12.2026 20:42, AS801, AS811, AS814, AS830 support): readers from all locations. Yes by default:
	# at OSCam, OSCam-emu, OSCam Retuned, OSCam-SMOD or NCam startup, the softcam.init script of the package from the
	# feed puts the read <x>.server and readers from other locations (oscam.server and ncam.server from
	# /etc/tuxbox/config and module folders, C: lines from /etc/CCcam.cfg), without duplicates; those removed from
	# lists exit automatically. No: at next startup, image-added readers exit, module reads only its folder. Like
	# the others, it is saved on the fly (script reads settings; missing = Yes). Screen: Conditional Access >
	# Access system order; in web /settings?id=hds_acces_ordine.
	config.misc.hds_acces_cititoare_toate = ConfigYesNo(default=True)
	config.misc.hds_acces_paza_cititoare = ConfigYesNo(default=False)

	def _softCsaOm(el):
		try:
			el.save()
			from Components.config import configfile
			configfile.save()
		except Exception as e:
			print("[UsageConfig] SoftCSA in configurarea omului: %s" % e)
	config.misc.hds_acces_softcsa_om.addNotifier(_softCsaOm, initial_call=False)
	def _softCsaActiv(el):
		_softCsaOm(el)
		try:
			from Components import HdsDiagnosticAcces
			HdsDiagnosticAcces.ciclu_schimbat()
		except Exception as e:
			print("[UsageConfig] SoftCSA: %s" % e)
	if isinstance(config.misc.hds_softcsa, ConfigYesNo):
		config.misc.hds_softcsa.addNotifier(_softCsaActiv, initial_call=False)
	else:
		# On interface restart, the local module may still be running with the old profile.
		from Components import HdsDiagnosticAcces
		HdsDiagnosticAcces.ciclu_schimbat()
	config.misc.hds_acces_local_automat.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_panou_port_liber.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_cititor_intern.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_cititoare_toate.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_paza_cititoare.addNotifier(_softCsaOm, initial_call=False)
	# CWC0112B (Eduard 01.12.2026, after CWC0112A): key cycle check in [cache] from <x>.conf (cwcycle_check_enable,
	# cwcycle_check_caid, cwcycle_onbad; Components/HdsAccesLocal.py). No by default: file remains untouched. Yes: at
	# module startup, only missing keys are added for systems in the text (empty or incorrect = 183E, the only one
	# measured); on No, only what the image added exits. Like the others, it is saved on the fly (startup script reads
	# settings), and the started module restarts when free (Components/HdsDiagnosticAcces.ciclu_schimbat). Screen: Conditional
	# Access > Access system order; in web /settings?id=hds_acces_ordine.
	config.misc.hds_acces_ciclu_0b00 = ConfigYesNo(default=False)
	config.misc.hds_acces_ciclu_cheii = ConfigYesNo(default=False)
	config.misc.hds_acces_ciclu_caid = ConfigText(default="183E", fixed_size=False)
	config.misc.hds_acces_ciclu_caid.web_text_max = 64

	def _cicluCheii(el):
		_softCsaOm(el)
		try:
			from Components import HdsDiagnosticAcces
			HdsDiagnosticAcces.ciclu_schimbat()
		except Exception as e:
			print("[UsageConfig] verificarea ciclului cheii: %s" % e)
	config.misc.hds_acces_ciclu_0b00.addNotifier(_cicluCheii, initial_call=False)
	config.misc.hds_acces_ciclu_cheii.addNotifier(_cicluCheii, initial_call=False)
	config.misc.hds_acces_ciclu_caid.addNotifier(_cicluCheii, initial_call=False, immediate_feedback=False)

	config.seek = ConfigSubsection()
	config.seek.selfdefined_13 = ConfigNumber(default=15)
	config.seek.selfdefined_46 = ConfigNumber(default=60)
	config.seek.selfdefined_79 = ConfigNumber(default=300)

	config.seek.speeds_forward = ConfigSet(default=[2, 4, 8, 16, 32, 64, 128], choices=[2, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128])
	config.seek.speeds_backward = ConfigSet(default=[2, 4, 8, 16, 32, 64, 128], choices=[1, 2, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128])
	config.seek.speeds_slowmotion = ConfigSet(default=[2, 4, 8], choices=[2, 4, 6, 8, 12, 16, 25])

	config.seek.enter_forward = ConfigSelection(default = "2", choices = ["2", "4", "6", "8", "12", "16", "24", "32", "48", "64", "96", "128"])
	config.seek.enter_backward = ConfigSelection(default = "1", choices = ["1", "2", "4", "6", "8", "12", "16", "24", "32", "48", "64", "96", "128"])

	config.seek.on_pause = ConfigSelection(default = "play", choices = [
		("play", _("Play")),
		("step", _("Singlestep (GOP)")),
		("last", _("Last speed")) ])

	config.usage.timerlist_finished_timer_position = ConfigSelection(default = "beginning", choices = [("beginning", _("at beginning")), ("end", _("at end"))])

	def updateEnterForward(configElement):
		if not configElement.value:
			configElement.value = [2]
		updateChoices(config.seek.enter_forward, configElement.value)

	config.seek.speeds_forward.addNotifier(updateEnterForward, immediate_feedback = False)

	def updateEnterBackward(configElement):
		if not configElement.value:
			configElement.value = [2]
		updateChoices(config.seek.enter_backward, configElement.value)

	config.seek.speeds_backward.addNotifier(updateEnterBackward, immediate_feedback = False)

	# HDSatelit: 2D acceleration on video card (TDE HiSilicon, lib/gdi/accel.cpp), enabled by default; setting adds or
	# removes the stop file /etc/enigma2/hds-fara-accel, read by C++ at the next interface startup; on a receiver
	# without TDE, the row is not shown (Components/HdsAccel2D.py).
	try:
		from Components import HdsAccel2D
		HdsAccel2D.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsAccel2D: %s" % eroare)

	# HDSatelit (ION1): Dreambox DM7080/DM820/DM900/DM920/DM520, screen memory and acceleration via ION, disabled by
	# default; setting adds or removes /etc/enigma2/hds-dreambox-ion, read by lib/gdi/fb.cpp at the next interface
	# startup; on other receivers, the row is not shown (Components/HdsDreamboxIon.py).
	try:
		from Components import HdsDreamboxIon
		HdsDreamboxIon.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsDreamboxIon: %s" % eroare)

	# HDSatelit: IPv6, disabled by default; setting adds or removes the /etc/hds-ipv6-pornit flag and applies on
	# the fly (disable_ipv6, odhcp6c client); here the flag status is applied once, at interface startup
	# (Components/HdsIpv6.py).
	try:
		from Components import HdsIpv6
		HdsIpv6.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsIpv6: %s" % eroare)

	# HDSatelit 0.7.5/0.7.6: network sharing (Samba), disabled by default; enabled, it installs from the feed if missing
	# and applies itself; at startup, the saved choice is updated (Components/HdsSamba.py).
	try:
		from Components import HdsSamba
		HdsSamba.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsSamba: %s" % eroare)

	# HD Satelit Windows (0.8.1): accesul din retea la programul de pe calculator, oprit din fabrica (Components/HdsAccesReteaPC.py)
	try:
		from Components import HdsAccesReteaPC
		HdsAccesReteaPC.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsAccesReteaPC: %s" % eroare)

	# HDSatelit: track collection during viewing (off / only watched channel /
	# entire transponder, untested), row in setup.xml and web page /search (Components/HdsPisteCanale.py).
	try:
		from Components import HdsPisteCanale
		HdsPisteCanale.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsPisteCanale: %s" % eroare)

	# HDSatelit: "Get channel database from stb.hdsatelit.com" (disabled by default), row in setup.xml next to track
	# reading; daily download and merge in Components/HdsBazaPornire.py.
	try:
		from Components import HdsBazaPornire
		HdsBazaPornire.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsBazaPornire: %s" % eroare)

	# HDSatelit: how often to check the internet (30s, 1, 2 or 5 minutes; factory default 1 minute),
	# setup.xml hds_internet; check and network icon in Components/HdsStareRetea.py.
	try:
		from Components import HdsStareRetea
		HdsStareRetea.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsStareRetea: %s" % eroare)

	# HDSatelit: automatic switch to another network when internet is lost (enabled by default) and network order,
	# setup.xml hds_retea_comutare (Components/HdsComutareRetea.py).
	try:
		from Components import HdsComutareRetea
		HdsComutareRetea.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsComutareRetea: %s" % eroare)

	# HDSatelit: "Repair network automatically" (Yes by default): network watchdog and Wi-Fi chip restart, setup.xml
	# hds_retea_comutare, row 2 (Components/HdsPazaWifi.py).
	try:
		from Components import HdsPazaWifi
		HdsPazaWifi.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsPazaWifi: %s" % eroare)

	# HDSatelit: movie subtitles from files next to the movie (default encoding, also for tracks in MKV that are not
	# UTF-8; s t with cedilla -> ș ț; file before the track in the movie; Subs subfolders), setup.xml hds_subtitrari_filme
	# (Components/HdsSubtitrariFilm.py).
	try:
		from Components import HdsSubtitrariFilm
		HdsSubtitrariFilm.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsSubtitrariFilm: %s" % eroare)

	# HDSatelit: message in the middle of the screen while the channel remains black (encrypted, no signal, moved...),
	# setup.xml hds_ecran_negru (Components/HdsEcranNegru.py); off = previous error windows, with new texts.
	try:
		from Components import HdsEcranNegru
		HdsEcranNegru.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsEcranNegru: %s" % eroare)

	# Both OSD menus and web settings need config.hds_radio before InfoBar starts.
	try:
		from Components import HdsRadioSetari
		HdsRadioSetari.initProtectie()
		HdsRadioSetari.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsRadioSetari: %s" % eroare)

	# HDSatelit 0.7.7: network fallback tuner (in OE-Alliance "fallback tuner": config.usage.remote_fallback_enabled and
	# remote_fallback), a row with receivers found in the house, setup.xml hds_tuner_rezerva; zap link and stream server
	# announcement (_e2stream._tcp) in Components/HdsTunerRezerva.py.
	try:
		from Components import HdsTunerRezerva
		HdsTunerRezerva.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsTunerRezerva: %s" % eroare)
	from Components import HdsTunerAspect
	HdsTunerAspect.initConfig()


def updateChoices(sel, choices):
	if choices:
		defval = None
		val = int(sel.value)
		if not val in choices:
			tmp = choices[:]
			tmp.reverse()
			for x in tmp:
				if x < val:
					defval = str(x)
					break
		sel.setChoices(list(map(str, choices)), defval)

def preferredPath(path):
	if config.usage.setup_level.index < 2 or path == "<default>":
		return None  # config.usage.default_path.value, but delay lookup until usage
	elif path == "<current>":
		return config.movielist.last_videodir.value
	elif path == "<timer>":
		return config.movielist.last_timer_videodir.value
	else:
		return path

def preferredTimerPath():
	return preferredPath(config.usage.timer_path.value)

def preferredInstantRecordPath():
	return preferredPath(config.usage.instantrec_path.value)

def defaultMoviePath():
	return config.usage.default_path.value

def defaultStorageDevice():
	"""Disk UUID remembered for /media/hdd; label requested by plugin when not chosen."""
	return getattr(harddiskmanager, "hdd_uuid", "") or "<undefined>"


# At the end of InitUsageConfig, only what the image put remains; settings requested by plugins are added afterwards.
_InitUsageConfigImagine = InitUsageConfig


def _epgSatelit():
	"""ESD0312A (forum 787 #5570, graf72): Satellite EPG Yes/No: DVB sections (now/next and EIT program, other
	transponders, Viasat, private EPG), read by eEPGCache. Factory default Yes, previous behavior. No: DVB readers no longer
	start and started ones stop, guide comes only from external import (EPG-Importer, our XMLTV), and what was already
	received from satellite remains until it expires. Applies on save, without restart; with a kernel without
	hdsEpgSatelit, nothing happens."""
	from Components.config import ConfigSubsection, ConfigYesNo, config
	if not hasattr(config, "epg"):
		config.epg = ConfigSubsection()
	if hasattr(config.epg, "satelit"):
		return
	config.epg.satelit = ConfigYesNo(default=True)

	def aplica(element):
		try:
			from enigma import eEPGCache
			cache = eEPGCache.getInstance()
			if cache is not None and hasattr(cache, "hdsEpgSatelit"):
				cache.hdsEpgSatelit(bool(element.value))
		except Exception as e:
			print("[UsageConfig] EPG din satelit:", e)
	config.epg.satelit.addNotifier(aplica, initial_call=True, immediate_feedback=False)


def InitUsageConfig():
	_InitUsageConfigImagine()
	from Components import HdsMicrofon
	HdsMicrofon.initConfig()
	try:
		_epgSatelit()
	except Exception as e:
		print("[UsageConfig] EPG din satelit:", e)
	from Components.HdsAplicatii import initConfig
	initConfig()
	try:
		_setariCerutePluginuri()
	except Exception as e:
		print("[UsageConfig] setarile cerute de pluginuri:", e)
