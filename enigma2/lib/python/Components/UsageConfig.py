# Modificat de moneasoftware.com si hdsatelit.com, 2026
from Components.Harddisk import harddiskmanager
from .config import ConfigSubsection, ConfigYesNo, config, ConfigSelection, ConfigText, ConfigNumber, ConfigSet, ConfigLocations, ConfigInteger
from Tools.Directories import resolveFilename, SCOPE_HDD
from enigma import Misc_Options, setTunerTypePriorityOrder, eEnv;
from .SystemInfo import SystemInfo


def InitMovieListConfig():
	"""Setarile filmelor, disponibile fara incarcarea vreunui ecran."""
	if hasattr(config, "movielist"):
		return
	config.movielist = ConfigSubsection()
	# Valorile persistente ale MovieList: SORT_RECORDED, LISTTYPE_ORIGINAL, HIDE_DESCRIPTION.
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
	"""Proiectie proprie, numai in memorie; XML-ul sursa si configurarile nu se modifica."""
	if radacina is None or not hdsPreferinteGrupate():
		return radacina
	import copy
	import xml.etree.ElementTree as ET
	plan = radacina.find("hdsPreferinte")
	if plan is None:
		return radacina
	# Cate o proiectie pentru fiecare radacina citita de TV, cautare sau web.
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
			# Suprascrierile extensiilor urmeaza intrarea; celelalte raman la locul lor.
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
	rez.remove(plan)
	cache[radacina] = rez
	return rez


def hdsExtensiiPreferinte(nod, intrari):
	"""Pastreaza o singura suprascriere, in acelasi grup cu destinatia sa."""
	doar = set(nod.get("hdsExtensiiDoar", "").split())
	fara = set(nod.get("hdsExtensiiFara", "").split())
	return [x for x in intrari if (not doar or (len(x) > 2 and x[2] in doar)) and
		(len(x) <= 2 or x[2] not in fara)]


def hdsSursaOrdinePreferinte(cheie):
	# O alegere noua pentru grup are prioritate; pana atunci se mosteneste ordinea veche.
	return {"hds_aspect_grup": "gui_menu", "hds_comenzi_grup": "system_menu",
		"hds_disc_ram_grup": "harddisk", "hds_standby_grup": "system_menu",
		"hds_osd_grup": "gui_menu"}.get(cheie, cheie)


def hdsIdPreferinte(entry):
	return "hds_montare_discuri" if hdsPreferinteGrupate() and entry == "hds_sistem_montare_discuri" else entry


class HdsArborePreferinte:
	"""Pastreaza obiectul importat de apelantii meniului, cu radacina aleasa la folosire."""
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
	"""O singura organizare a receptiei, fara scrieri in configurarea echipamentului."""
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
	# Grupul ocupa locul familiar al tunerelor din Setari. ID-ul si cheia antenei raman.
	parinte = parinti[tunere]
	pozitie = list(parinte).index(tunere)
	parinti[antena].remove(antena)
	parinte.remove(tunere)
	parinte.insert(pozitie, antena)
	antena.set("weight", tunere.get("weight", "60"))
	antena.set("text", N_("Antenă, tunere și scanare"))
	antena.set("description", N_("Reglezi antena și tunerele, verifici semnalul și cauți canale din același meniu."))
	# Grupa se deschide in motorul comun web; instrumentele isi pastreaza URL-urile.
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
	"""Suprascrierile ambelor meniuri raman accesibile; nu incarca extensii noi."""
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
			# Doua functii diferite nu devin una doar fiindca ID-urile sunt aliasuri.
			final.append(x)
		else:
			final.append(tuple(x[:2]) + (tinta,) + tuple(x[3:]))
	return final


def hdsOrdineAntena(cheie, toate):
	"""Mosteneste preferintele vechi in memorie, fara migrare sau salvare."""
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
	"""Noul aranjament are spatiul lui; intoarcerea la Nu pastreaza exact preferintele vechi."""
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
# Temele LCD citesc valoarea prin ConfigEntryTest si arata semnul REC intermitent.
config.usage.blinking_rec_symbol_during_recording = ConfigYesNo(default=True)
# HDSatelit: releul de flux al modulului de acces, cu nume neutre; valorile salvate sub numele de dinainte trec aici la
# prima pornire (Components/HdsMutareSetari.py, chemat dupa definirea cheilor din config.misc, mai jos)
config.usage.acces_streamrelay_url = ConfigText(default = "http://127.0.0.1:17999")
config.usage.acces_streamrelay_port = ConfigNumber(default = 17999)
config.usage.acces_streamrelay_delay = ConfigNumber(default = 50)
# HDSatelit: hasattr(config, ...) NU e sigur -- ConfigSubsection.__getattr__ arunca
# KeyError (nu AttributeError) pentru o cheie lipsa, iar hasattr() din Python 3 prinde doar
# AttributeError. Modulul asta se importa foarte devreme la pornire; daca ordinea de import
# se schimba vreodata si config.misc chiar lipseste aici, hasattr() ar fi picat toata pornirea.
if "misc" not in config.content.items:
	config.misc = ConfigSubsection()
config.misc.acces_streamrelay_url = ConfigText(default = "http://127.0.0.1:17999")
config.misc.acces_streamrelay_port = ConfigNumber(default = 17999)
config.misc.acces_streamrelay_delay = ConfigNumber(default = 50)


def _mutaSetarileVechi():
	"""HDSatelit: valorile releului salvate sub numele de dinainte trec la cheile de mai sus (o singura data: cheia veche
	se scoate); orice eroare de aici nu opreste pornirea."""
	try:
		from .HdsMutareSetari import muta_releul_peste_tot
		muta_releul_peste_tot(config, lambda t: print("[UsageConfig] setare mutata: %s" % t))
	except Exception as e:
		print("[UsageConfig] mutarea setarilor vechi: %s" % e)


_mutaSetarileVechi()


def _stareStreamRelay():
	"""HDSatelit 0.7.1: randurile starii Stream Relay pentru ecranul setarilor (atributul hdsStare, Screens/Setup.py)."""
	try:
		from Components import HdsStreamRelay
		return HdsStreamRelay.liniiStare()
	except Exception as e:
		print("[UsageConfig] starea Stream Relay: %s" % e)
		return []

def N_(text):
	"""Marcheaza un text pentru traducere fara sa-l traduca acum (xgettext -kN_): ConfigSelection traduce descrierile
	la afisare, iar limba aleasa se activeaza dupa InitUsageConfig."""
	return text


def ngettext(unu, multe, n):
	"""Forma de plural din traducerea activa ("%d secundă" / "%d secunde"; in romana singularul cu litere, "o secundă",
	si pluralul fara "de", "20 secunde"), sau None cand limba activa nu are textul (limbile fara textele noi si
	pornirea, inainte de activarea limbii). enigma2 instaleaza numai _ (Components/Language.py), dar _ e metoda
	obiectului de traducere, deci catalogul si ngettext-ul lui se iau de acolo."""
	try:
		import builtins
		traducere = getattr(builtins.__dict__.get("_"), "__self__", None)
		catalog = getattr(traducere, "_catalog", None)
		if catalog is not None and (unu, 0) in catalog:
			# Forma: % merge si cand forma pentru 1 n-are numarul ("o secundă", "un minut" in ro.po)
			try:
				from Components.HdsPlural import Forma
			except ImportError:
				return traducere.ngettext(unu, multe, n)
			return Forma(traducere.ngettext(unu, multe, n), multe)
	except Exception as eroare:
		print("[UsageConfig] pluralul „%s”: %s" % (unu, eroare))
	return None


def _cuNumar(n, forma, unitate):
	"""20 secunde (sau o secundă) din forma de plural tradusa; fara ea numarul si unitatea tradusa separat
	(20 seconds)."""
	return forma % n if forma else "%d %s" % (n, unitate)


def _alegeriCuNumere():
	"""Alegerile cu numere ale duratei barei de informatii si ale opririi discului, in limba activa acum. Textul e
	compus din numar si unitate, deci ConfigSelection nu il poate traduce la afisare ca pe un text intreg (getMulti
	ar cauta in po tot textul); de aceea se compune din nou la fiecare activare a unei limbi. Secundele si minutele
	vin din pluralul tradus (ngettext), ca romana sa aiba "o secundă", "un minut", "o oră" (singularul cu litere) si
	"20 secunde" (fara "de")."""
	secunda, secunde = _("second"), _("seconds")
	minut, minute = _("minute"), _("minutes")
	ora, ore = _("hour"), _("hours")

	def sec(n):
		return _cuNumar(n, ngettext("%d secundă", "%d secunde", n), secunda if n == 1 else secunde)

	def mn(n):
		return _cuNumar(n, ngettext("%d minut", "%d minute", n), minut if n == 1 else minute)

	def hr(n):
		return _cuNumar(n, ngettext("%d oră", "%d ore", n), ora if n == 1 else ore)

	# bara de informatii: si durate mai lungi (12..30 s); InfoBarGenerics foloseste valoarea, nu pozitia din lista
	infobar = [("0", _("no timeout"))] + [(str(n), sec(n)) for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 30)]
	disc = [("0", _("no standby")), ("10", sec(10)), ("30", sec(30)),
		("60", mn(1)), ("120", mn(2)), ("300", mn(5)), ("600", mn(10)),
		("1200", mn(20)), ("1800", mn(30)), ("3600", hr(1)), ("7200", hr(2)),
		("14400", hr(4))]
	return infobar, disc


def _traduAlegerileCuNumere():
	"""Chemata de Language.activateLanguage. Valoarea aleasa ramane; textul tinut minte de getText/getMulti (_descr)
	e al limbii de dinainte, deci se uita. O eroare se scrie aici: activateLanguage prinde orice exceptie a
	chemarilor si ar raporta-o ca limba inexistenta."""
	try:
		infobar, disc = _alegeriCuNumere()
		for element, alegeri in ((config.usage.infobar_timeout, infobar), (config.usage.hdd_standby, disc)):
			element.setChoices(alegeri, default = element.default)
			element._descr = None
	except Exception as eroare:
		print("[UsageConfig] alegerile cu numere nu s-au tradus: %s" % eroare)


def _setariCerutePluginuri():
	"""Setari pe care imaginea nu le foloseste, citite de pluginuri (config.usage.date...). Nu apar in niciun ecran al nostru;
	un plugin le poate citi si salva. Ce exista deja nu se atinge."""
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
	# rotita de asteptare: pluginurile care pornesc un program pe tot ecranul (RetroGaming) o citesc si o opresc cu
	# setSpinnerOnOff (la noi fara efect, rotita o tine nucleul); fara ea scriau un avertisment in jurnal la fiecare joc
	pune(config.usage, "show_spinner", ConfigYesNo(default=True))
	pune(config.usage, "servicelist_cursor_behavior", ConfigText(default="keep"))
	pune(config.usage, "show_menupath", ConfigText(default="small"))
	# randul cu modulul de acces din bara temelor facute pentru OE-Alliance (convertorul MercPliExtraInfo: int(valoare) > 0);
	# ca in OE-Alliance: 0 oprit, 1 un rand, 2 doua randuri; fara texte: nu apare in niciun ecran al nostru.
	# Valorile sunt numere, ca in OE-Alliance: PliExtraInfo de acum face `config.usage.show_cryptoinfo.value > 0`, care cu
	# textul "2" cadea (TypeError) si lasa goala bara de codare a temei (darog69, forum 1455, TCN 15.11.2026); textul
	# salvat ("1") se citeste inapoi ca numar (ConfigSelection.fromstring).
	pune(config.usage, "show_cryptoinfo", ConfigSelection(default=2, choices=[(0, "0"), (1, "1"), (2, "2")]))
	# de unde iau temele OE-Alliance datele transponderului din bara (feinfo.getAll(valoare == "settings")): ca in OE-Alliance,
	# implicit "tuner"; tema BlueAccents-HD cadea la fiecare canal fara ea (asistenta 821342, 14.11.2026). Fara rand in meniu.
	pune(config.usage, "infobar_frontend_source", ConfigSelection(default="tuner", choices=["settings", "tuner"]))
	pune(config.usage, "pic_resolution", ConfigText(default=""))
	pune(config.usage, "sleep_timer", ConfigText(default="0"))
	pune(config.usage, "sleepTimer", ConfigInteger(default=0, limits=(0, 86400)))
	pune(config.usage, "sleepTimerAction", ConfigText(default="deepstandby"))
	pune(config.epg, "histminutes", ConfigInteger(default=0, limits=(0, 999)))
	pune(config.misc, "epgcachepath", ConfigText(default="/etc/enigma2/"))
	# Ore pentru valoarea initiala a exportului EPG; nucleul nostru nu pastreaza istoric suplimentar.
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
	# config.crash.*: numele jurnalelor si caderilor din OE-Alliance, citite de pluginuri la deschidere (playerul E2Kodi,
	# 0.8.0: SetareLipsa: crash si ecranul nu se deschidea). La noi config.crash se facea numai in Managerul de jurnale
	# (HdsJurnale.initConfigDetaliat), deci la pornire lipsea. enabledebug ramane „Jurnal detaliat” al nostru (acelasi element,
	# il gaseste initConfigDetaliat); restul nu schimba nimic la noi (jurnalele si caderile le tin enigma2.sh si HdsJurnale).
	# Valorile sunt cele de acolo, cu purtarea noastra: o eroare Python intr-un plugin nu opreste interfata (bsodpython oprit).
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
	# config.streaming.*: setarile serverului de flux din OE-Alliance, citite de pluginurile scrise pentru acele imagini
	# (IPaudioPlus 5.0 cadea la deschidere cu SetareLipsa: streaming, asistentele 544669 si 873451, 07.12.2026). Aceleasi
	# nume si aceleasi valori implicite ca in OE-Alliance (stream_ecm, descramble, stream_eit, stream_ait, authentication) si
	# compatibilitatea API a pluginurilor (descramble_client, stream_sdtbat); stream_sdt e numele mai vechi al lui stream_sdtbat. Serverul nostru de flux
	# (Hds/DabT2/server8001.py) nu le citeste: raman setari care exista si au valoarea implicita; un plugin le poate citi si salva.
	pune(config, "streaming", ConfigSubsection())
	for nume, implicit in (("stream_ecm", False), ("descramble", True), ("descramble_client", False), ("stream_eit", True),
		("stream_ait", True), ("stream_sdt", False), ("stream_sdtbat", False), ("authentication", False)):
		pune(config.streaming, nume, ConfigYesNo(default=implicit))


class NivelMereuExpert(ConfigSelection):
	"""config.usage.setup_level din 0.7.5 (LVL, Eduard 14.11.2026): toate setarile se vad mereu, fara Simplu /
	Intermediar / Expert. Valoarea ramane "expert" orice i s-ar da: din /etc/enigma2/settings ramas din 0.7.4
	(simple, intermediate), dintr-o copie de setari pusa la loc fara repornire sau dintr-un plugin. Alegerile raman
	toate trei, ca .index sa fie 2: filtrele de nivel (Setup, Menu, ChannelSelection, cautarea setarilor, paginile
	web) si pluginurile din feed care compara .index sau .value lucreaza mai departe si nu mai ascund nimic.
	Valoarea egala cu cea implicita nu se mai scrie in settings, deci randul vechi dispare la prima salvare."""

	def setValue(self, value):
		ConfigSelection.setValue(self, "expert")

	value = property(ConfigSelection.getValue, setValue)


class ScanBouquetName(ConfigText):
	def getValue(self):
		return _("Last Scanned")

	value = property(getValue, ConfigText.setValue)

	def save(self):
		pass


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
	# HDSatelit: desenul rotirii antenei (ecranele motorului si pagina web /motor) vazut din spatele antenei: estul in
	# stanga, vestul in dreapta, sudul in varful curbei (Silviu, forum 683, 14.11.2026); Nu = vestul in stanga.
	# Da din fabrica de la 0.7.7 (dorinelu, forum 795 #2676, si Silviu; hotararea coordonatorului 16.11.2026 03:20): cine
	# a ales Da il pastreaza; Nu ales de mana nu are rand in settings (era implicitul), deci trece si el pe Da
	config.usage.hds_motor_din_spate = ConfigYesNo(default = True)
	config.usage.hds_motor_unghi_manual = ConfigYesNo(default = False)
	config.usage.hds_aplicatii_exit_inapoi = ConfigYesNo(default = True)
	config.usage.hds_aplicatii_indicator_tv = ConfigYesNo(default = False)
	config.usage.hds_semnal_ton = ConfigYesNo(default = False)
	config.usage.hds_semnal_referinta = ConfigYesNo(default = False)
	config.usage.hds_semnal_istoric = ConfigYesNo(default = False)
	config.usage.hds_motor_bare_semnal = ConfigYesNo(default = False)
	config.usage.hds_motor_pas_program_viu = ConfigYesNo(default=False)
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
	# SCN1312A (0.8.2): cu canalul pe alt tuner, EXIT lasa cautarea sa mearga in fundal (ROSU o opreste); la sfarsit un mesaj
	config.usage.hds_scan_fundal = ConfigYesNo(default = False)
	# HDSatelit 0.7.7: capetele desenului rotirii la limitele practice ale antenei (dorinelu, forum 795 #2676): elevatia minima
	# in grade (Components/HdsMotorStare.elevatieDesen); 0 = orizontul, ca pana acum; numai desenul, nu rotirea
	config.usage.hds_motor_elevatie_min = ConfigSelection(default = "0", choices = [(str(x), u"%d°" % x) for x in range(31)])
	# HDSatelit: tasta albastra deschide lista buchetelor (Favorite primul), nu numai Favorite
	config.usage.multibouquet = ConfigYesNo(default = True)
	# OE-Alliance: semnele numerotate (randurile „-” puse de Fast Scan in locul numerelor nefolosite ale operatorului) nu se vad
	# in lista de canale, dar se numara (lib/service/listboxservice.cpp); se vad numai la mutare. Fara rand in meniu: nimic de ales,
	# setarea e aici pentru pluginurile care o citesc.
	config.usage.hide_number_markers = ConfigYesNo(default = True)
	config.usage.multiepg_ask_bouquet = ConfigYesNo(default = False)
	# ghidul TV grafic (Screens/HdsGhidGrafic.py, RW2 26.11.2026): Da = tasta EPG (si celelalte cai spre ghidul buchetului)
	# deschide grila; din fabrica Nu, ghidul in lista ca pana acum. Grila se poate alege oricand din 'Alege tipul de ghid'.
	config.usage.hds_ghid_grafic = ConfigYesNo(default = False)

	config.usage.quickzap_bouquet_change = ConfigYesNo(default = False)
	config.usage.e1like_radio_mode = ConfigYesNo(default = False)
	# Sagetile deschid lista modului curent. Valorile salvate isi pastreaza sensul anterior.
	config.usage.hds_sageata_sus = ConfigSelection(default = "current", choices = [
		("current", N_("Lista modului curent (TV sau radio)")),
		("radio", N_("Sus lista radio, jos lista TV")), ("tv_radio", N_("Sus lista TV, jos lista radio")),
		("tv", N_("Ambele deschid lista TV")), ("radio_radio", N_("Ambele deschid lista radio")),
		("zap", N_("Schimbă canalul (sus: următorul)")),
		("zap_invers", N_("Schimbă canalul (sus: anteriorul)"))])
	# HDSatelit CUR6 (tamiciav7, LinuxSat 164122 #971593): lista deschisa cu SUS/JOS (Screens/InfoBarGenerics.py,
	# _hdsSageata; Components/HdsSageti.cursor_pe_canal) are cursorul pe canalul care merge. Nu din fabrica: un rand mai
	# sus sau mai jos, ca pana acum. data/setup.xml (usage), in web /settings?id=usage
	config.usage.hds_sageata_cursor = ConfigYesNo(default = False)
	config.usage.hds_ok_privire = ConfigSelection(default = "bara", choices = [
		("bara", N_("Arată bara de informații")), ("lista", N_("Deschide lista de canale"))])
	from Components.HdsTasteRapide import initConfigProfil
	initConfigProfil(config)
	config.usage.hds_stanga_dreapta_privire = ConfigSelection(default = "actual", choices = [
		("actual", N_("Comportamentul obișnuit")),
		("volum", N_("Volumul (stânga mai încet, dreapta mai tare)"))])
	# Navigarea circulara a listei; dalele isi pastreaza navigarea.
	config.usage.hds_meniu_circular = ConfigYesNo(default=False)
	config.usage.hds_meniu_submeniuri = ConfigYesNo(default=False)
	config.usage.hds_meniu_unic = ConfigYesNo(default=False)
	# KMN0912A (AS774): cifrele din fata randurilor pot fi ascunse; tastele numerice aleg in continuare aceleasi randuri.
	config.usage.hds_cifre_meniu = ConfigYesNo(default=True)
	config.usage.hds_pluginuri_meniu_principal = ConfigYesNo(default=True)
	config.usage.hds_sortare_rapida = ConfigYesNo(default=False)
	config.usage.hds_capturi_dosar_ales = ConfigYesNo(default=False)
	config.usage.hds_capturi_dosar = ConfigText(default="/media/hdd/screenshots", fixed_size=False)
	# HDSatelit: cum se misca meniurile, listele de alegere si ecranele de setari la marginea ecranului (Components/Renderer/
	# Listbox.py, margineDerulare -> eListbox.setScrollMargin): rand cu rand, cu doua randuri vazute sub cursor (implicit),
	# sau pagina cu pagina, ca inainte; lista de canale si ghidul raman pe pagini. Se aplica meniurilor deschise dupa schimbare
	config.usage.hds_derulare_liste = ConfigSelection(default = "rand", choices = [
		("rand", N_("Rând cu rând")), ("pagina", N_("Pagină cu pagină"))])
	# HDSatelit: semnele din dreapta randului in lista de canale (lib/service/listboxservice.cpp, serviceMarks; aplicate in
	# Components/ServiceList.py, hdsSemne): $ la canalele codate si sursa canalului (satelit, cablu, terestru)
	config.usage.hds_semne_lista = ConfigSelection(default = "ambele", choices = [
		("ambele", N_("„$” la canalele codate și sursa")), ("codat", N_("Numai „$” la canalele codate")),
		("sursa", N_("Numai sursa (satelit, cablu, terestru)")), ("niciunul", N_("Fără semne"))])
	# 0.7.7 (BQT, Ozgur e-mailul 6509): setarea schimbata (pe televizor, la EXIT fara salvare inapoi, sau din web) se vede pe
	# loc in lista deschisa o data (Components/HdsListaSetari.reface -> ServiceList.hdsSemne), nu abia la urmatoarea deschidere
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
	# randul ECM din bara canalului (HdsSignal EcmLine: CAID, timpul ECM, protocolul, cat modulul de acces decripteaza
	# canalul) si debitul DVB pe pagina intai a celei de-a doua bare (HdsSignal Debit); le citesc convertoarele temei prin
	# HdsCommon.optiune_usage, la fiecare tic; in web: /settings?id=usage
	config.usage.hds_bara_ecm = ConfigYesNo(default = False)
	config.usage.hds_bara_bitrate = ConfigYesNo(default = False)
	config.usage.hds_bara_numar = ConfigYesNo(default = True)
	config.usage.hds_bara_canal_sus = ConfigYesNo(default=False)
	config.usage.hds_bara_ci = ConfigYesNo(default = False)
	# 0.8.0 DBB0: SNR-ul in dB si BER-ul la inceputul randului ECM din bara canalului (Converter/HdsSignal._semnal_bara)
	config.usage.hds_db_ber_bara = ConfigYesNo(default = False)
	# 0.8.0 (FX1, Lanus Digital-Forum 224632): the video codec (MPEG-2 / H.264 / HEVC) under the SD/HD/FHD/UHD label of
	# the channel bar (Converter/HdsInfo VideoCodecBar); off by default
	config.usage.hds_codec_bara = ConfigYesNo(default = False)
	# OPT1412A (forum 531 #8859, sarica1976, DM920), toate Nu din fabrica = bara ca pana acum; in web: /settings?id=usage
	# rezolutia intreaga 1920x1080i 50 in locul formei scurte 1080i 50 (Converter/HdsInfo._resolution)
	config.usage.hds_rezolutie_intreaga = ConfigYesNo(default = False)
	# identul (furnizorul) raspunsului ECM dupa CAID in randul ECM al barei (HdsCommon.ecm_line)
	config.usage.hds_bara_ecm_ident = ConfigYesNo(default = False)
	# videoul si sunetul separat in caseta de debit a primei bare, in locul sumei (Converter/HdsInfo._bitrate_mbps)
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
	# CAU0512A: „Cauti ceva?” cand omul intra si iese din meniuri fara sa aleaga nimic (Components/HdsCautiCeva.py);
	# pornit din fabrica (a doua parere: cei care au nevoie nu gasesc nici optiunea), se opreste si din fereastra
	config.usage.hds_cauti_ceva = ConfigYesNo(default = True)
	# 0.8.0 (FX1, Maumixio Digital-Forum 224632): "Sport azi" also in the main menu, after Media (data/menu.xml
	# hds_sport_azi_principal, requires HdsSportPrincipal); off by default, Media > Sport azi stays
	config.usage.hds_sport_principal = ConfigYesNo(default = False)

	def _hdsSportPrincipal(configElement):
		SystemInfo["HdsSportPrincipal"] = bool(configElement.value)
	config.usage.hds_sport_principal.addNotifier(_hdsSportPrincipal)
	# 0.8.1 (TDN0212F, Maumixio Digital-Forum 224632 post-8529055, coordinator decision 02.12.2026): "Filme și seriale"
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
	# hop-urile si eticheta cititorului pe pagina modulului si in randul ECM (Components/HdsEcm.sursa: niciodata adrese, nimic
	# cat ruleaza asistenta sau o captura pentru un raport); oprita din fabrica
	config.usage.hds_ecm_hopuri_cititor = ConfigYesNo(default = False)
	config.usage.hds_ecm_server = ConfigYesNo(default = False)
	# TDN0112S (Regula 0): cititorul si gazda raman pe ecran si cat ruleaza asistenta sau o captura (Components/HdsEcm.
	# _poatePleca); Nu = ascunse atunci, ca pana acum. Da din fabrica din 02.12.2026 (hotararea coordonatorului, Regula 0,
	# runda-0013/TDN0112S/HOTARARI-LUATE.md). Porturile si datele de logare nu se arata niciodata.
	config.usage.hds_ecm_si_in_asistenta = ConfigYesNo(default = True)
	config.usage.hds_ocupare_locuri = ConfigYesNo(default=False)
	config.usage.hds_cache_manual = ConfigYesNo(default=False)
	# TDN0112S (TODO 15.11 10:05 MI2, Regula 0): oprirea completa si repornirea receptorului cerute de aplicatii pe portul 80
	# (/web/powerstate?newstate=1 sau 2, ca pe 8081; HdsWebControl/aplicatii_web.py); Nu = refuzate, ca pana acum. Da din
	# fabrica din 02.12.2026 (hotararea coordonatorului, Regula 0, runda-0013/TDN0112S/HOTARARI-LUATE.md)
	config.usage.hds_powerstate_aplicatii = ConfigYesNo(default=True)
	config.usage.hds_panou_grafic = ConfigYesNo(default=False)
	config.usage.hds_postere = ConfigYesNo(default=False)
	config.usage.hds_bara_sus = ConfigYesNo(default=False)
	config.usage.hds_extensii_incluse = ConfigYesNo(default=False)
	# DAL0912A (AS681, AS829; Eduard 09.12.2026 21:47-21:48): Extensiile (fila Instalate) ca lista sau ca dale, separat de
	# meniul principal; „Ca meniul principal” din fabrica = ca pana acum pentru cine are meniul lista. Tasta 0 din Extensii
	# si butonul din /extensions scriu Lista sau Dale (Components/HdsExtensiiDale.py); in web: /settings?id=usage. Descrierile
	# cu N_ (traduse la afisare de ConfigSelection.getText): cu _() aici „Listă” ieșea „List” in romana (limba nu era aleasa)
	config.usage.hds_extensii_aspect = ConfigSelection(default="meniu", choices=[
		("meniu", N_("Ca meniul principal")), ("lista", N_("Listă")), ("dale", N_("Dale"))])
	config.usage.hds_ci_alocari_meniu = ConfigYesNo(default=True)
	config.usage.hds_debit_bara = ConfigSelection(default = "da", choices = [
		("nu", _("Nu")), ("da", _("Da")), ("statistici", _("Da, cu minim, maxim și medie"))])
	config.usage.hide_zap_errors = ConfigYesNo(default = False)
	config.usage.hdd_standby = ConfigSelection(default = "600", choices = alegeri_disc)
	# 0.8.0: anuntul de pe ecran la punerea si scoaterea unui stick, hard disk sau card (Components/HdsAnuntStocare.py)
	config.usage.hds_anunt_stocare = ConfigYesNo(default = True)
	# HOT0212A (TDN0112S nr 217, lme forum 1582 #2792): steagul limbii alese pe ecranul de pornire, deasupra randului cu
	# versiunea; Nu din fabrica = ecranul ca pana acum. Citit din fisierul de setari la pornire (Components/HdsSemnaturaPornire)
	config.usage.hds_steag_pornire = ConfigYesNo(default = False)
	# limba aleasa se activeaza dupa InitUsageConfig (SetupDevices), deci textele compuse de mai sus ies in engleza
	from Components.Language import language
	language.addCallback(_traduAlegerileCuNumere)
	config.usage.output_12V = ConfigSelection(default = "do not change", choices = [
		("do not change", _("do not change")), ("off", _("off")), ("on", _("on")) ])

	# HDSatelit 0.7.5 (cererea unui tester, forum 795, probat pe Vu+ Solo4K): 0 cu PiP pornit schimba din fabrica imaginile
	# intre ele (ecranul mare si PiP); "standard" (canalul de dinainte) ramane de ales in Setari, la Comportamentul tastei 0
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

	# 0.7.5 (LVL): toate setarile la vedere, mereu (vezi NivelMereuExpert); randul "Setup Mode" nu mai e in setup.xml
	config.usage.setup_level = NivelMereuExpert(default = "expert", choices = [
		("simple", _("Simple")),
		("intermediate", _("Intermediate")),
		("expert", _("Expert")) ])
	config.usage.hds_teme_mesaje = ConfigYesNo(default = True)

	config.usage.on_long_powerpress = ConfigSelection(default = "show_menu", choices = [
		("show_menu", _("show shutdown menu")),
		("shutdown", _("immediate shutdown")),
		("standby", _("Standby")) ] )
	
	config.usage.on_short_powerpress = ConfigSelection(default = "standby", choices = [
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
	config.usage.hds_lista_culoare_progres = ConfigSelection(default="tema", choices=[
		("tema", N_("După temă")), ("fca311", "#FCA311"), ("ffffff", N_("Alb")),
		("4fd18b", N_("Verde")), ("9fb4ff", N_("Albastru")), ("ff6b5e", N_("Roșu")),
		("f1c40f", N_("Galben"))])
	config.usage.hds_dab_dupa_terestru = ConfigYesNo(default=False)
	config.usage.hds_randuri_lista = ConfigSelection(default = "tema", choices = [
		("tema", N_("După temă"))] + [(str(n), str(n)) for n in range(1, 41)])
	# HDSatelit (0.7.5, tamiciav7, LinuxSat 164126): marimea textului in lista de canale, separata de randurile pe pagina.
	# Fiecare pas = 10% din marimea temei (-3 = 70%, +5 = 150%) pentru nume, descriere, numar si bara de progres; cu
	# „Rânduri pe pagină” După temă si randul creste sau scade cu textul, deci si sigla. Components/ServiceList.py (setMode)
	config.usage.hds_marime_text_lista = ConfigSelection(default = "tema", choices = [
		("tema", N_("După temă"))] + [(str(n), "%+d" % n) for n in (-3, -2, -1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)])

	def _hdsListaCanaleReface(configElement):
		# lista de canale deschisa o data (ecranul ramane in memorie) se potriveste pe loc, fara repornire
		try:
			from Screens.InfoBar import InfoBar
			ecran = InfoBar.instance and InfoBar.instance.servicelist
			lista = getattr(ecran, "servicelist", None)
			if lista is not None and lista.instance is not None:
				lista.setMode(lista.mode)
		except Exception as e:
			print("[UsageConfig] lista de canale: %s" % e)
	# HDSatelit (0.7.5, tamiciav7, LinuxSat; Eduard 13.11 22:27: optiune, nu din fabrica): aspectul listei de canale. „Obișnuit”
	# = ecranele de pana acum ale temei; „Lista mare” = pe tot ecranul, lista pe ~2/3 in stanga, imaginea canalului si ghidul in
	# dreapta, tastele colorate in dreapta jos (ecranele HdsListaCanaleMare* din tema). 'Lista medie, două rânduri' (LAN0112A,
	# Lanus 01.12.2026: 'Medio due righe' langa 'Grande due righe'): acelasi ecran mare, randul de 1,5 ori randul temei in loc
	# de 2, deci mai multe canale pe pagina. Se vede pe loc, fara repornire
	# (Components/HdsAspectLista.py); marimea textului si randurile pe pagina se aplica si peste lista mare
	config.usage.hds_aspect_lista = ConfigSelection(default = "obisnuit", choices = [
		("obisnuit", N_("Obișnuit")), ("mare", N_("Lista mare")),
		("doua_randuri", N_("Două rânduri")), ("mediu_doua_randuri", N_("Lista medie, două rânduri")),
		("mare_doua_randuri", N_("Lista mare, două rânduri"))])
	from Components.HdsAspectLista import initCompatLista
	initCompatLista(config.usage)
	config.usage.hds_marime_text_lista.addNotifier(_hdsListaCanaleReface, initial_call=False)
	config.usage.hds_randuri_lista.addNotifier(_hdsListaCanaleReface, initial_call=False)
	config.usage.hds_lista_culoare_progres.addNotifier(_hdsListaCanaleReface, initial_call=False)
	config.usage.hds_aspect_lista.addNotifier(_hdsListaCanaleReface, initial_call=False)

	def _hdsAspectLista(configElement):
		try:
			from Components.HdsAspectLista import laSchimbare
			laSchimbare(configElement)
		except Exception as e:
			print("[UsageConfig] aspectul listei de canale: %s" % e)
	config.usage.hds_aspect_lista.addNotifier(_hdsAspectLista, initial_call=False)
	# HDSatelit: in lista 'Sateliți' (Screens/ChannelSelection.py, hdsUmpleSateliti) si randurile 'Furnizori' si 'Nou' ale
	# fiecarui satelit, sub antetul lui; oprita din fabrica: un singur rand pe satelit (furnizorii pe tasta galbena)
	config.usage.hds_lista_furnizori_nou = ConfigYesNo(default = False)
	# HDSatelit OKP6 (yazoo, forum 1936): OK in lista de canale previzualizeaza canalul (Screens/ChannelSelection.py,
	# hdsPrevizualizeaza); Nu din fabrica = OK porneste canalul si inchide lista, ca pana acum. In web
	# /settings?id=hds_lista_canale (data/setup.xml)
	config.usage.hds_ok_previzualizare = ConfigYesNo(default = False)
	config.usage.hds_cursor_previzualizare = ConfigYesNo(default = False)
	# HDSatelit (0.7.4): 'Actualizează lista de canale la privit' (data/setup.xml, sectiunea usage; in web /settings?id=usage).
	# Pornita din fabrica, ca pana acum: la canalul privit, lib/dvb/pmt.cpp (SDTScanEvent) pune in lista ce gaseste
	# scanarea transponderului (canalele noi, numele la zi, deci si canalele sterse de om). Oprita: lista ramane cum a
	# lasat-o omul. C++ o citeste la fiecare sfarsit de scanare (getResolvedKey: "True" / "False"), deci se aplica pe loc
	config.usage.hds_actualizare_lista = ConfigYesNo(default = True)
	# HDSatelit (0.7.5, sosozah, forum 588 #2055): buchetul "Last Scanned" cu canalele gasite de ultima scanare (lib/dvb/
	# scan.cpp, hdsBuchetUltimaScanare), rescris la fiecare scanare, ca in OE-Alliance; pornita din fabrica. Oprita: nu se
	# mai scrie si iese din lista buchetelor. C++ o citeste la fiecare sfarsit de scanare ("True" / "False")
	config.usage.hds_ultima_scanare = ConfigYesNo(default = True)
	# HDSatelit (0.8.0, PMT0412A, forumul nostru 800): 'Canalul pornește și când lipsește din tabelul PAT' (data/setup.xml,
	# sectiunea usage; in web /settings?id=usage). Pornita din fabrica: cand PAT-ul transponderului nu are SID-ul canalului
	# (sau vine gol), lib/dvb/pmt.cpp (PATready, pidPmtRezerva) citeste PMT-ul de pe PID-ul tinut minte in lista (c:19, invatat
	# la un PAT bun sau la cautare). Oprita: canalul ramane cu "serviciul lipseste din PAT", ca inainte. C++ o citeste numai
	# cand PAT-ul nu are SID-ul ("True" / "False"), deci se aplica pe loc
	config.usage.hds_pmt_din_memorie = ConfigYesNo(default = True)
	# HDSatelit: siglele canalelor (Components/Renderer/Picon.py): oprita, nicio sigla nu se arata (caseta ramane goala,
	# transparenta), iar pe bare textele raman la locul lor (Components/HdsPiconBare.py); se schimba pe loc
	config.usage.hds_piconuri = ConfigYesNo(default = True)
	# fara nicio sigla: in Setari se vede "Nu ai inca sigle" si OK deschide instalarea (Components/HdsPiconInstalare.py)
	try:
		from Components.HdsPiconInstalare import leaga_setarea
		leaga_setarea(config.usage.hds_piconuri)
	except Exception as e:
		print("[UsageConfig] instalarea siglelor: %s" % e)
	# HDSatelit (0.7.5): functiile televiziunii prin internet, fiecare cu Da/Nu (setup.xml hds_iptv_functii, pereche web /settings).
	# Oprita, functia nu mai face nimic in fundal: nicio cerere la furnizor, nicio scriere.
	# ghidul TV cerut singur la ~90 s dupa pornirea interfetei (Components/HdsIptvLucru._zilnic)
	config.usage.hds_iptv_ghid_pornire = ConfigYesNo(default = True)
	config.usage.hds_iptv_aspect = ConfigSelection(default="e2", choices=[
		("e2", _("Enigma2")), ("iptv", _("Stil aplicație IPTV numai la IPTV")),
		("dvb", _("Stil aplicație IPTV la satelit, cablu, terestru și DVB-I")), ("toate", _("Stil aplicație IPTV peste tot"))])
	config.usage.hds_iptv_fereastra = ConfigYesNo(default = True)
	# EXL6 (22.11.2026): EXIT tinut apasat inchide fereastra pasilor pana la urmatoarea pornire a unui canal
	# (Components/HdsIptvRedare.Legatura._tastaExit, contextul HdsIptvFereastraActions din keymap.xml); Nu din fabrica,
	# deci EXIT ramane cum era
	config.usage.hds_iptv_fereastra_exit = ConfigYesNo(default = False)
	# semnul canalelor care n-au pornit ultima data, cu motivul (Components/HdsIptvSurse.noteazaNefunctional)
	config.usage.hds_iptv_semn = ConfigYesNo(default = True)
	# timpul mediu de pornire la ultimele 5 porniri (Components/HdsIptvSurse.notaPornire), tinut in memorie si scris rar
	config.usage.hds_iptv_timp_pornire = ConfigYesNo(default = True)
	# cautarea canalelor 4K reale, in fundal, o data pe saptamana (Components/HdsIptv4K.py). Nu din fabrica (coordonatorul,
	# 14.11.2026): o cautare intreaga deschide pe contul omului mii de canale, unul dupa altul, ore in sir (2.654 de canale, ~5 h
	# pe receptorul de probe), iar unii furnizori blocheaza contul pentru asa ceva. Omul o porneste din meniu sau din web cand vrea.
	config.usage.hds_iptv_4k = ConfigYesNo(default = False)
	# „Filme și seriale” (Screens/HdsFilmeSeriale.py, Components/HdsVod*.py; VOD 0.7.5): posterele aduse din internet,
	# pozitia tinuta minte pe film (scrisa pe flash cel mult o data la 5 minute) si „Adăugate recent” (lista intreaga, o data pe zi)
	config.usage.hds_vod_poze = ConfigYesNo(default = True)
	config.usage.hds_vod_postere_mari = ConfigYesNo(default = False)
	config.usage.hds_iptv_live_intai = ConfigYesNo(default = False)
	config.usage.hds_media_coperti_mari = ConfigYesNo(default = False)
	config.usage.hds_tastatura_aspect_nou = ConfigYesNo(default = False)
	config.usage.hds_vod_continua = ConfigYesNo(default = True)
	config.usage.hds_vod_recente = ConfigYesNo(default = True)
	# categoriile tarii (dupa limba interfetei: germana -> DE, AT, CH) primele in „Filme și seriale”
	config.usage.hds_vod_tara = ConfigYesNo(default = True)
	# HDSatelit (0.7.5, IPI): canalul de internet care s-a oprit porneste singur din nou (Components/HdsIptvReconectare.py);
	# siglele canalelor de internet aduse din lista furnizorului (Components/HdsIptvSigle.py); starea contului Xtream (expira,
	# conexiunile) citita numai cand omul deschide IPTV pe televizor sau in web (HdsIptvClient.stareContXtream)
	config.usage.hds_video_software_intreaba = ConfigYesNo(default = True)
	config.usage.hds_iptv_reconectare = ConfigYesNo(default = True)
	config.usage.hds_iptv_recuperare_rapida = ConfigYesNo(default = False)
	# VOD0112A (asistenta AS346, 01.12.2026): canalele portalurilor Stalker ramase pe 4097 trec in buchete pe 5002 (exteplayer3) cat
	# ServiceApp e incarcat (Components/HdsIptvSurse.playerBuchet); schimbarea rescrie buchetele portalurilor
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
	# emisiunile trecute (arhiva furnizorului Xtream), din MENU pe canal (Screens/HdsIptvArhiva.py); lista ceruta numai la deschidere
	config.usage.hds_iptv_arhiva = ConfigYesNo(default = True)
	# potrivirea larga a ghidului dupa numele canalului, pentru canalele fara tvg-id (Components/HdsIptvEpg._numeLarg)
	config.usage.hds_iptv_epg_larg = ConfigYesNo(default = True)
	# decalajul orelor din ghidul TV de internet (Components/HdsIptvEpg.decalaj), pentru furnizorii cu ora gresita; 0 = fara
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
	# 0.7.0 (Stream Relay, Components/HdsStreamRelay.py): adresa releului se scrie si din web (/settings?id=hds_stream_relay;
	# setari_web.py o primeste numai cu web_text_max)
	config.misc.acces_streamrelay_url.web_text_max = 64
	# 0.7.0: fluxurile canalelor (serverul 8001, Hds/DabT2/server8001.py) si pentru
	# alte aparate din reteaua de acasa (un releu Stream Relay de pe alt receptor); oprita: numai 127.0.0.1, ca pana acum.
	# Pornita: numai adresele private (192.168.x.x, 10.x.x.x, 172.16-31.x.x, 169.254.x.x), niciodata din internet.
	# PORNITA din fabrica, fiindca nimic nu opreste programele din casa (nici streamul pe 8001);
	# listele m3u ale aplicatiilor de telefon (aplicatii_web.PORT_FLUX) trimit chiar la 8001.
	config.misc.hds_fluxuri_retea_acasa = ConfigYesNo(default=True)
	# 0.7.4 (OE-Alliance): numele standard pe care il citesc pluginurile scrise pentru celelalte imagini (PlutoTV isi alege tastele
	# dupa el). Da = in liste STANGA/DREAPTA dau pagina sus/jos, adica felul listelor noastre; fara ecran, nu schimba nimic la noi.
	config.misc.actionLeftRightToPageUpPageDown = ConfigYesNo(default=True)
	# 0.7.4 (cererea de pe forum, subiectul 1025): trecerea singura prin Stream Relay a canalelor cu ICAM (Sky
	# Deutschland, 098C / 098D), fara lista facuta de mana (Components/HdsStreamRelay.py, TRECEREA SINGURA). OPRITA din
	# fabrica de la 12.11.2026: receptorul descifreaza singur canalele ICAM (SoftCSA), pe televizor si in fluxul catre
	# browser, iar releul le oprea fluxul in browser. Cine o vrea o porneste din setarile Stream Relay. Sistemele: un text
	# (expert, si din web); gol sau gresit = cele din fabrica (le foloseste si HdsSoftCsa, la recunoasterea canalelor ICAM).
	# La schimbare, legatura la zap se pune sau se scoate pe loc.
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
	# 0.7.1: in ecranul Stream Relay (Screens/Setup.py) si in pagina lui web (setari_web.py), deasupra ajutorului fiecarui
	# rand, starea de acum: cate canale are lista, de unde se adauga, daca releul raspunde si de ce nu
	# (HdsStreamRelay.liniiStare; modulul se incarca abia la deschiderea ecranului)
	for _el in (config.misc.acces_streamrelay_url, config.misc.acces_streamrelay_port, config.misc.acces_streamrelay_delay,
			config.misc.hds_fluxuri_retea_acasa, config.misc.hds_streamrelay_icam, config.misc.hds_streamrelay_icam_caid,
			config.misc.hds_streamrelay_necunoscute):
		_el.hdsStare = _stareStreamRelay
	_mutaSetarileVechi()
	# 0.8.0 (CAS1, Eduard 28.11.2026, dupa AS270): ordinea sistemelor de acces invatata pe canal (Components/HdsOrdineAcces.py).
	# Da din fabrica: cand o regula „P:” din fisierul <x>.dvbapi al omului pune intai pe un canal un sistem care nu raspunde,
	# receptorul scrie in capul fisierului, intr-un bloc al lui, „I: CAID:000000:SID” (sistemul ocolit numai pe canalul acela;
	# randurile omului raman). Nu: blocul iese, modulul foloseste numai regulile omului. Ecranul: Acces conditionat > Ordinea sistemelor de acces;
	# in web /settings?id=hds_acces_ordine.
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
	# 0.8.0 (CAS2, Eduard 28.11.2026; propunerea CAS1): SoftCSA si in configurarea scrisa de om. Da din fabrica: la pornirea
	# modulului (scriptul softcam.init al pachetelor oscam, oscam-emu si ncam din feed) [dvbapi] din <x>.conf-ul omului trece o
	# singura data pe pmt_mode = 6 si extended_cw_api = 1 cand imaginea are SoftCSA, [dvbapi] e pornit si nu e pus listen_port;
	# copia de dinainte ramane langa fisier (<x>.conf.hds-inainte). Scriptul citeste randul din /etc/enigma2/settings (lipsa = Da),
	# deci setarea se salveaza pe loc. Nu: configurarea omului ramane cum a scris-o. Ecranul: Acces conditionat > Ordinea
	# sistemelor de acces (aceeasi sectiune); in web /setari?id=hds_acces_ordine.
	# CAS3: aceleasi optiuni in ecran si in pagina web generata din setup.xml.
	config.misc.hds_acces_pornire_rapida = ConfigYesNo(default=True)
	config.misc.hds_acces_evenimente = ConfigYesNo(default=True)
	config.misc.hds_fluxuri_paza_browser = ConfigYesNo(default=False)
	config.misc.hds_acces_paza_fara_pid = ConfigYesNo(default=False)
	config.misc.hds_acces_releu_serviciu = ConfigYesNo(default=True)
	# SCB0112A (01.12.2026, Vu+ Duo 4K Lite, asistenta AS345): paza buclei SoftCSA (Components/HdsStreamRelay.py,
	# PazaBuclei). Da: un canal descifrat de receptor a carui bucla nu scrie nimic in decodor (ecran negru, cheile vin) trece
	# singur pe fluxul local 8001, care merge. Nu: canalul ramane pe bucla, ca inainte. Ecranul: Acces conditionat >
	# Ordinea sistemelor de acces; in web /settings?id=hds_acces_ordine.
	config.misc.hds_softcsa_flux_local = ConfigYesNo(default=True)
	config.misc.hds_acces_softcsa_om = ConfigYesNo(default=True)
	config.misc.hds_softcsa = ConfigYesNo(default=True)
	config.misc.hds_acces_local_automat = ConfigYesNo(default=True)
	# OSP0412A (AS425, 04.12.2026, Amiko Viper 4K): la pornirea OSCam/NCam (Components/HdsAccesLocal.py). Panoul web pe un
	# port liber: httpport de pe un port al receptorului sau al unei extensii pornite (OpenWebif adus din copia setarilor
	# pe 8888) trece pe primul port liber de la 8888. Cititorul intern: /dev/sciN fara cititor in <x>.server primeste o
	# data un [reader] protocol = internal. Da din fabrica (repara); Nu: fisierele raman cum sunt. Ca si celelalte, se
	# salveaza pe loc (scriptul de pornire citeste settings). Ecranul: Acces conditionat > Ordinea sistemelor de acces;
	# in web /settings?id=hds_acces_ordine.
	config.misc.hds_acces_panou_port_liber = ConfigYesNo(default=True)
	config.misc.hds_acces_cititor_intern = ConfigYesNo(default=True)
	# CIT0912A (Eduard 09.12.2026 20:42, asistentele AS801, AS811, AS814, AS830): cititoarele din toate locurile. Da din
	# fabrica: la pornirea OSCam, OSCam-emu, OSCam Retuned, OSCam-SMOD sau NCam, scriptul softcam.init al pachetului din
	# feed pune in <x>.server-ul citit si cititoarele din celelalte locuri (oscam.server si ncam.server din
	# /etc/tuxbox/config si dosarele modulelor, liniile C: din /etc/CCcam.cfg), fara dubluri; cele scoase din liste ies
	# singure. Nu: la pornirea urmatoare ies cititoarele puse de imagine, modulul citeste numai dosarul lui. Ca si
	# celelalte, se salveaza pe loc (scriptul citeste settings; lipsa = Da). Ecranul: Acces conditionat > Ordinea
	# sistemelor de acces; in web /settings?id=hds_acces_ordine.
	config.misc.hds_acces_cititoare_toate = ConfigYesNo(default=True)
	config.misc.hds_acces_paza_cititoare = ConfigYesNo(default=True)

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
	config.misc.hds_softcsa.addNotifier(_softCsaActiv, initial_call=False)
	config.misc.hds_acces_local_automat.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_panou_port_liber.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_cititor_intern.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_cititoare_toate.addNotifier(_softCsaOm, initial_call=False)
	config.misc.hds_acces_paza_cititoare.addNotifier(_softCsaOm, initial_call=False)
	# CWC0112B (Eduard 01.12.2026, dupa CWC0112A): verificarea ciclului cheii in [cache] din <x>.conf (cwcycle_check_enable,
	# cwcycle_check_caid, cwcycle_onbad; Components/HdsAccesLocal.py). Nu din fabrica: fisierul ramane neatins. Da: la
	# pornirea modulului se pun numai cheile lipsa, pentru sistemele din text (gol sau gresit = 183E, singurul masurat);
	# pe Nu iese numai ce a pus imaginea. Ca si celelalte, se salveaza pe loc (scriptul de pornire citeste settings), iar
	# modulul pornit se reporneste cand e liber (Components/HdsDiagnosticAcces.ciclu_schimbat). Ecranul: Acces conditionat >
	# Ordinea sistemelor de acces; in web /settings?id=hds_acces_ordine.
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

	# HDSatelit: accelerarea 2D pe placa video (TDE HiSilicon, lib/gdi/accel.cpp), implicit pornita; setarea pune sau
	# scoate fisierul de oprire /etc/enigma2/hds-fara-accel, citit de C++ la urmatoarea pornire a interfetei; pe un
	# receptor fara TDE randul nu se arata (Components/HdsAccel2D.py)
	try:
		from Components import HdsAccel2D
		HdsAccel2D.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsAccel2D: %s" % eroare)

	# HDSatelit (ION1): Dreambox DM7080/DM820/DM900/DM920/DM520, memoria ecranului si accelerarea prin ION, oprita din
	# fabrica; setarea pune sau scoate /etc/enigma2/hds-dreambox-ion, citit de lib/gdi/fb.cpp la urmatoarea pornire a
	# interfetei; pe alte receptoare randul nu se arata (Components/HdsDreamboxIon.py)
	try:
		from Components import HdsDreamboxIon
		HdsDreamboxIon.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsDreamboxIon: %s" % eroare)

	# HDSatelit: IPv6, oprit din fabrica; setarea pune sau scoate semnul /etc/hds-ipv6-pornit si aplica pe loc
	# (disable_ipv6, clientul odhcp6c); aici starea semnului se aplica o data, la pornirea interfetei
	# (Components/HdsIpv6.py)
	try:
		from Components import HdsIpv6
		HdsIpv6.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsIpv6: %s" % eroare)

	# HDSatelit 0.7.5/0.7.6: partajarea in retea (Samba), oprita din fabrica; pornita, se instaleaza din feed daca lipseste
	# si se aplica singura; la pornire alegerea salvata se aduce la zi (Components/HdsSamba.py)
	try:
		from Components import HdsSamba
		HdsSamba.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsSamba: %s" % eroare)

	# HDSatelit: culegerea pistelor la vizionare (oprita / numai canalul privit /
	# tot transponderul, netestat), randul din setup.xml si pagina web /search (Components/HdsPisteCanale.py)
	try:
		from Components import HdsPisteCanale
		HdsPisteCanale.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsPisteCanale: %s" % eroare)

	# HDSatelit: "Ia baza de canale de pe stb.hdsatelit.com" (oprita din fabrica), randul din setup.xml langa citirea
	# pistelor; descarcarea zilnica si unirea in Components/HdsBazaPornire.py
	try:
		from Components import HdsBazaPornire
		HdsBazaPornire.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsBazaPornire: %s" % eroare)

	# HDSatelit: cat de des se verifica internetul (30 s, 1, 2 sau 5 minute; din fabrica 1 minut), setup.xml
	# hds_internet; verificarea si pictograma retelei in Components/HdsStareRetea.py
	try:
		from Components import HdsStareRetea
		HdsStareRetea.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsStareRetea: %s" % eroare)

	# HDSatelit: trecerea singura pe alta retea cand se pierde internetul (pornita din fabrica) si ordinea retelelor,
	# setup.xml hds_retea_comutare (Components/HdsComutareRetea.py)
	try:
		from Components import HdsComutareRetea
		HdsComutareRetea.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsComutareRetea: %s" % eroare)

	# HDSatelit: "Repara singur reteaua" (Da din fabrica): paznicul retelei si repornirea cipului Wi-Fi, setup.xml
	# hds_retea_comutare, randul 2 (Components/HdsPazaWifi.py)
	try:
		from Components import HdsPazaWifi
		HdsPazaWifi.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsPazaWifi: %s" % eroare)

	# HDSatelit: subtitrarile filmelor din fisierele de langa film (codarea implicita, si pentru pistele din MKV care nu
	# sunt UTF-8; s t cu sedila -> ș ț; fisierul inaintea pistei din film; subdosarele Subs), setup.xml hds_subtitrari_filme
	# (Components/HdsSubtitrariFilm.py)
	try:
		from Components import HdsSubtitrariFilm
		HdsSubtitrariFilm.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsSubtitrariFilm: %s" % eroare)

	# HDSatelit: mesajul de pe mijlocul ecranului cat canalul ramane negru (criptat, fara semnal, mutat...), setup.xml
	# hds_ecran_negru (Components/HdsEcranNegru.py); oprit = ferestrele de eroare de pana acum, cu textele noi
	try:
		from Components import HdsEcranNegru
		HdsEcranNegru.initConfig()
	except Exception as eroare:
		print("[UsageConfig] HdsEcranNegru: %s" % eroare)

	# HDSatelit: protectia ecranului (Screens/ScreenSaver.py, numele OE-Alliance config.usage.screenSaverStartTimer,
	# screenSaverMoveTimer, screenSaverMode). config.hds_radio (cu „La canalele numai cu sunet”) il face tot ecranul radio,
	# la pornirea barei, cu limba activa (ecranul setarilor radio arata alegerile asa cum au fost facute)
	try:
		from Components import HdsRadioSetari
		HdsRadioSetari.initProtectie()
	except Exception as eroare:
		print("[UsageConfig] HdsRadioSetari: %s" % eroare)

	# HDSatelit 0.7.7: tunerul de rezerva din retea (in OE-Alliance "fallback tuner": config.usage.remote_fallback_enabled si
	# remote_fallback), un rand cu receptoarele gasite in casa, setup.xml hds_tuner_rezerva; legatura la zap si anuntul
	# serverului de flux (_e2stream._tcp) in Components/HdsTunerRezerva.py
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
	"""UUID-ul discului tinut minte pentru /media/hdd; marcajul cerut de plugin cand nu este ales."""
	return getattr(harddiskmanager, "hdd_uuid", "") or "<undefined>"


# la sfarsitul lui InitUsageConfig ramane numai ce a pus imaginea; setarile cerute de pluginuri se pun dupa
_InitUsageConfigImagine = InitUsageConfig


def _epgSatelit():
	"""ESD0312A (forum 787 #5570, graf72): EPG din satelit Da/Nu: sectiunile DVB (acum/urmeaza si programul EIT, alte
	transpondere, Viasat, EPG-ul privat), citite de eEPGCache. Din fabrica Da, purtarea de pana acum. Nu: cititoarele DVB
	nu mai pornesc si cele pornite se opresc, ghidul vine numai din importul extern (EPG-Importer, XMLTV-ul nostru), iar
	ce s-a primit deja din satelit ramane pana expira. Se aplica la salvare, fara repornire; cu un nucleu fara
	hdsEpgSatelit nu se intampla nimic."""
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
