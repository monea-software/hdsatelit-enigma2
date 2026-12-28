# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Extensions manager logic, common to the TV screen (Screens/HdsExtensii.py) and web page /extensions
(Plugins/Extensions/HdsWebControl/extensii_web.py). Only in the HDSatelit image.

Data (catalog from opkg files, sources, .ipk files, Romanian opkg output) is in
Components/HdsPachete.py. Here are those that were in the screen and which the page also needs:
 - tab rows (On receiver, Updates, categories, Sources, search) and texts for each row: title,
   badge, details, its keys (actions); network search row and From file tab depend on each end's
   search state;
 - confirmation plans: question, rows, opkg arguments (install, update, remove, .ipk file); note about
   external sources is written by each end from surseExterne();
 - sources added and removed by the user; Sources tab shows feeds, not opkg sources one by one (0.6.6): one "HD
   Satelit" row for all HD Satelit sources (architectures and test channel are only
   in details), one "External plugins" row for the feed from moneasoftware.com
   (Components/HdsPluginuriExterne.py), then sources added by the user (and other sources), each on its own row;
 - list download (opkg update) and opkg work (Work: progress, short log, N response to changed config files,
   plugin reloading, end texts, stop after one minute without response). One at a time in the whole process: what
   the page starts, the TV sees, and vice versa. The entire opkg output goes to /home/root/logs/hds-extensii.log
   (internal memory: remains after reboot, System Logs see it; rotated). A job is successful when the opkg code
   is 0 OR when all its targets are done (requested version installed, package removed): opkg exits with 255
   even when only the configuration of another package in the receiver fails, remaining unconfigured;
 - catalog remembered for the page (read again only after a change). opkg
starts only through Components/Ipkg.py (list of arguments, verified names, no shell). Plugins
(PluginComponent) and paths are requested only in functions, so PC tests can load the module alone."""
import os
import posixpath       # plugin paths are the receiver's (and in PC tests)
import re
import time
import hashlib
import json
import shlex
import shutil
import stat
import tempfile
from functools import lru_cache

try:
	from Components import HdsPachete as P
except ImportError:  # probes on PC: module loaded alone, from the Components folder
	import HdsPachete as P
try:
	from Components import HdsPluginuriImagine as I
except ImportError:  # probes on PC
	import HdsPluginuriImagine as I
try:
	from Components.Ipkg import IpkgComponent, opkgArguments, opkgProgram
except ImportError:  # probes on PC
	from Ipkg import IpkgComponent, opkgArguments, opkgProgram
try:
	from Components import HdsTemeSuprascrise as TS
except ImportError:  # probes on PC
	import HdsTemeSuprascrise as TS

JURNAL_OPKG = P.DOSAR_JURNALE + '/hds-extensii.log'
FARA_RASPUNS_S = 60              # after so much time without any row from opkg, the job can be stopped
ASTEPTARE_JURNAL_S = 2           # EJL0412A: how long it waits (on a thread, not on the interface) for the end row on disk

# common process state: last list download (automatic or requested), its result, current job
STARE = {'ultima_descarcare': 0, 'descarcare': None, 'lucrare': None}
# running list downloads (started by screen or page, and those remaining after screen closure): kept here until
# finished, otherwise the cycle collector could delete IpkgComponent, and its eConsoleAppContainer
# destructor would kill opkg halfway through the list
_descarcari = []
# web page catalog: remembered, read again after a change (job, list, source) or when opkg files
# changed elsewhere
_CATALOG = {'catalog': None, 'semn': None, 'vechi': True, 'generatie': None}


def _jurnal(text):
	print('[HdsExtensii] %s' % text)


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _vecin(nume):
	"""an Hds module from the same folder (Components): on receiver from package; on PC from sys.path or, when a test
	loads this file alone, from its own folder"""
	import importlib
	for complet in ('Components.' + nume, nume):
		try:
			return importlib.import_module(complet)
		except ImportError:
			pass
	import importlib.util
	spec = importlib.util.spec_from_file_location(nume, os.path.join(os.path.dirname(os.path.abspath(__file__)), nume + '.py'))
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	return m


_VECINI = {}


def _X():
	"""Components/HdsPluginuriExterne (external plugin feed), loaded on first use"""
	if 'X' not in _VECINI:
		_VECINI['X'] = _vecin('HdsPluginuriExterne')
	return _VECINI['X']


def _S():
	"""Components/HdsSursaPachet (downloading a plugin source), loaded at first use"""
	if 'S' not in _VECINI:
		_VECINI['S'] = _vecin('HdsSursaPachet')
	return _VECINI['S']


def __getattr__(nume):
	# L.X and L.S for the TV screen and web page (same modules)
	if nume == 'X':
		return _X()
	if nume == 'S':
		return _S()
	raise AttributeError(nume)


# Sources tab label, same on TV and web page (translated at use)
ETICHETA_SURSE = N_('Extension sources')
ETICHETA_FISIERE = N_('Instalează de pe stick')
TEXT_FARA_FISIERE = N_('Pune fișierul .ipk pe stick sau în /tmp prin FTP. '
	'Lista se reface singură când introduci stickul.')
# plugin from the Monea Software feed that adds multiple sources itself; the row about it appears in Feed sources only when
# the package can actually be taken (Eduard, 04.11.2026)
PACHET_FEEDURI = 'enigma2-plugin-extensions-hdsfeeduri'
PACHET_YOUTUBE = 'enigma2-hdsatelit-youtube'
DESCRIERE_YOUTUBE = N_('YouTube fără cont, pe ecranul HD Satelit: recomandate, căutare, în direct.')
# feeds in the Sources tab (0.6.6): all HD Satelit sources in one row, external plugin feed in another
FEED_HDS = 'hds'
FEED_EXTERN = 'externe'
ETICHETA_EXTERNE = N_('Monea Software (pluginuri externe)')
# external feed text, in its row details, on TV and web page
TEXT_EXTERNE = N_('Feed întreținut și oferit de Monea Software (moneasoftware.com), care se ocupă de pluginuri și de tot '
	'ce e nevoie pentru ele. Vrei și alte pluginuri aici? Scrie la contact@moneasoftware.com.')
# confirmation and package detail note from the external feed (instead of the phrase "not verified by HD Satelit",
# which remains for user-added sources and other sources)
NOTA_EXTERNE = N_('Vine din feedul pluginurilor externe, întreținut de Monea Software (moneasoftware.com).')
# categories that do not require interface restart after installation (0.6.6: and conditional access modules, started and chosen
# from their screen, without interface)
FARA_REPORNIRE_INSTALARE = ('extensions', 'picons', 'settings', 'acces')
FARA_REPORNIRE_SCHIMBARE = ('acces',)


# ---------------------------------------------------------------- small texts

def scurt(text, maxim):
	text = text or ''
	return text if len(text) <= maxim else text[:maxim - 1].rstrip('-_. ') + '…'


def etichetaLoc(cale, retea=False):
	"""where a .ipk file is from: stick, disk, network, or receiver memory (`retea`: found during network search)"""
	c = cale.lower()
	if retea or c.startswith('/media/net') or c.startswith('/media/autofs') or c.startswith('/autofs'):
		return N_('Rețea')
	if c.startswith('/media/usb') or '/usb' in c:
		return N_('Stick USB')
	if c.startswith('/media/hdd') or c.startswith('/hdd'):
		return N_('Disc')
	if c.startswith('/mnt'):
		return N_('Rețea')
	if c.startswith('/tmp'):
		return N_('Memoria receptorului')
	return N_('Stick sau disc')


def deUnde(cale, retea=False):
	# etichetaLoc gives the key (Romanian, N_); text is translated here
	return _t({'Stick USB': N_('de pe stick-ul USB'), 'Disc': N_('de pe disc'), 'Rețea': N_('din rețea'),
		'Memoria receptorului': N_('din memoria receptorului')}.get(etichetaLoc(cale, retea), N_('de pe stick sau disc')))


def categoriePlugin(cale):
	c = (cale or '').replace('\\', '/')
	if '/SystemPlugins/' in c:
		return 'systemplugins'
	return 'extensions'


def versiuneLocala(p, dosar=None):
	return getattr(p, 'versiune_plugin', '') if p is not None and p.versiune_instalata else ''


def textVersiuni(p):
	locala = versiuneLocala(p)
	if locala:
		return _t('Plugin: %s; pachet: %s') % (locala, p.versiune_instalata)
	return p.versiune or p.versiune_instalata or ''



def varstaLista(catalog, nume):
	"""since when the source list is downloaded (today, 14:32), '' if not"""
	try:
		cale = os.path.join(catalog.configurare.lists_dir, nume)
		if os.path.isfile(cale):
			return P.text_varsta(os.path.getmtime(cale))
	except Exception:
		pass
	return ''


# ---------------------------------------------------------------- sources

@lru_cache(maxsize=256)
def _felAdresa(adresa):
	"""TAS2412A: asked for every package of the Available tab, thousands of times for a few addresses"""
	# first the external feed: its reserve is on stb.hdsatelit.com (0.7.4), but it remains the external feed, not the HD Satelit one
	if _X().e_feed_extern(adresa):
		return FEED_EXTERN
	if P.sursa_hdsatelit(adresa):
		return FEED_HDS
	return None


def felFeed(catalog, nume, adresa):
	"""FEED_HDS, FEED_EXTERN or None (a user-added source or other source: separate row in Sources tab). A user-added source
	remains theirs, even with the address of a known feed (that's how they can delete it)."""
	if catalog.configurare.e_a_utilizatorului(nume):
		return None
	return _felAdresa(adresa)


class Feed(object):
	"""a row in the Sources tab that holds multiple opkg sources (one per architecture and channel)"""
	__slots__ = ('id', 'surse')

	def __init__(self, id_, surse):
		self.id = id_
		self.surse = surse              # [(name, address)] in configuration order

	def nume(self):
		return [n for n, _a in self.surse]


def feeduri(catalog):
	"""[Feed] of the Sources tab, in order: HD Satelit, External plugins (only those that have at least one source)"""
	grupe = {FEED_HDS: [], FEED_EXTERN: []}
	for nume, adresa in catalog.configurare.surse:
		f = felFeed(catalog, nume, adresa)
		if f is not None:
			grupe[f].append((nume, adresa))
	return [Feed(i, grupe[i]) for i in (FEED_HDS, FEED_EXTERN) if grupe[i]]


def surseSingure(catalog):
	"""sources that have their own row in the Sources tab: those added by the user and those not belonging to a known feed"""
	return [(n, a) for n, a in catalog.configurare.surse if felFeed(catalog, n, a) is None]


def numeFeed(f):
	return 'HD Satelit' if f.id == FEED_HDS else _t(ETICHETA_EXTERNE)


def sursa(catalog, nume):
	"""(short label, address, is HD Satelit) of a source from configuration"""
	if not nume:
		return '', '', False
	adresa = catalog.configurare.adresa(nume)
	fel = felFeed(catalog, nume, adresa)
	if fel == FEED_HDS:
		return 'HD Satelit', adresa, True
	if fel == FEED_EXTERN:
		return _t(ETICHETA_EXTERNE), adresa, False
	return nume, adresa, False


def cuSursa(sursa_, text):
	"""row below a package name: where it comes from, then short description"""
	if sursa_ and text:
		return '%s · %s' % (sursa_, text)
	return sursa_ or text or ''


def dinFeedulExtern(catalog, p):
	return p is not None and bool(p.sursa) and felFeed(catalog, p.sursa, catalog.configurare.adresa(p.sursa)) == FEED_EXTERN


def sursaPachet(catalog, p, calePlugin=''):
	"""No opkg package, only the image inventory can prove provenance."""
	if p is None:
		if calePlugin and I.pluginImagine(calePlugin, getattr(catalog, 'radacina', '')):
			return _t('Imaginea HD Satelit'), '', True
		return _t('Pus manual, proveniență necunoscută'), '', False
	if p.nume == 'enigma2-plugin-extensions-ipaudiopro' and p.sursa == 'IPAudioPro (autor)':
		return p.sursa, 'https://github.com/zKhadiri/IPAudioPro-Releases-', False
	if p.sursa:
		return sursa(catalog, p.sursa)
	if p.din_imagine:
		return _t('Imaginea HD Satelit'), '', True
	if p.instalat:
		return _t('Pus manual, proveniență necunoscută'), '', False
	return _t('Alt feed'), '', False


def randSursa(catalog, p):
	s, adresa, hds = sursaPachet(catalog, p)
	if adresa:
		return s + ' (%s)' % P.gazda(adresa), hds
	return s, hds


def surseExterne(catalog, pachete):
	"""[(source name, shortened address or '')] for packages from external sources, without repetitions; each end
	writes its note from them. Address is shortened: note has two rows on TV."""
	rez = []
	for p in pachete:
		_s, adresa, hds = sursaPachet(catalog, p)
		if not hds and p is not None and p.sursa and not dinFeedulExtern(catalog, p):
			x = (p.sursa, P._curat(adresa, 70) if adresa else '')
			if x not in rez:
				rez.append(x)
	return rez


def notaFeedExtern(catalog, pachete):
	"""note for packages from the external plugin feed (when none are from other external sources), otherwise ''"""
	if any(dinFeedulExtern(catalog, p) for p in pachete) and not surseExterne(catalog, pachete):
		return _t(NOTA_EXTERNE)
	return ''


def culoareNota(catalog, pachete):
	"""green when everything comes from the HD Satelit source or external plugin feed, otherwise amber"""
	if pachete and all(p.sursa and (sursaPachet(catalog, p)[2] or dinFeedulExtern(catalog, p)) for p in pachete):
		return 'bun'
	return 'chihlimbar'


def adaugaSursa(catalog, nume, adresa):
	"""Writes the new source to the user file (after question). None or error text."""
	motiv = P.verifica_sursa(nume, adresa, catalog.configurare.nume_surse(), noua=True)
	if motiv:
		return motiv
	eroare = P.scrie_surse_utilizator(P.citeste_surse_utilizator() + [(nume, adresa)])
	if eroare:
		return eroare
	_jurnal('sursa adaugata: %s %s' % (nume, adresa))
	catalogVechi()
	return None


def stergeSursa(catalog, nume):
	"""Removes the source from the user file and deletes its downloaded list. None or error text."""
	surse = [s for s in P.citeste_surse_utilizator() if s[0] != nume]
	eroare = P.scrie_surse_utilizator(surse)
	if eroare:
		return eroare
	# old source list is no longer useful
	try:
		if P.verifica_sursa(nume, 'http://x') is None:
			cale = os.path.join(catalog.configurare.lists_dir, nume)
			if os.path.isfile(cale):
				os.remove(cale)
	except OSError:
		pass
	_jurnal('sursa stearsa: %s' % nume)
	catalogVechi()
	return None


# ---------------------------------------------------------------- tabs and their rows

# rows that count and filter as extensions; 'unavailable' = ('unavailable', row from indisponibile(), package or None)
RANDURI_CU_PACHET = ('plugin', 'pachet', 'indisponibil')


def pachetPlugin(catalog, plugin):
	cale = getattr(plugin, 'path', None)
	if not cale:
		return None
	return catalog.pachet_pentru_dosar(posixpath.normpath(cale))


def pluginPentru(pluginuri, p, plugins=None):
	"""Plugin to open for an installed package: its row from Extensions (unulPePlugin), not an internal tool of its from the
	extensions menu (AJPanel: "Open" started File Manager, its first entry from the common list)."""
	if not p.dosar_plugin:
		return None
	dosar = posixpath.normpath(p.dosar_plugin)
	ale_lui = [x for x in pluginuri if posixpath.normpath(getattr(x, 'path', '') or '') == dosar]
	return unulPePlugin(ale_lui, plugins)[0] if ale_lui else None


def pluginuriDeDeschis(plugins):
	"""User plugins with screen (entire inventory), same in Extensions and applications (GREEN) and on web. Extensions
	shows one row per plugin (unulPePlugin) from them; BLUE list only a part (pluginuriAlbastru)."""
	f = getattr(plugins, 'pluginuriDeDeschis', None)
	return [p for p in f() if not I.pluginImagine(getattr(p, 'path', ''))] if f is not None else []


# PluginDescriptor.WHERE_EXTENSIONSMENU (Plugins/Plugin.py), without import, as _LISTA_PLUGINURI
_LISTA_EXTENSII = 0


def pluginuriAlbastru(plugins):
	"""Plugins from the BLUE key list (Extensions list): only those that register themselves there
	(WHERE_EXTENSIONSMENU), as in OE-Alliance images; the rest of the inventory (WHERE_PLUGINMENU) and plugins that didn't
	load, with the reason, are in Extensions and applications, on GREEN."""
	return [p for p in pluginuriDeDeschis(plugins) if _are(p, _LISTA_EXTENSII)]


# PluginDescriptor.WHERE_PLUGINMENU (Plugins/Plugin.py), without import: PC tests load the module alone
_LISTA_PLUGINURI = 2


def _dosar(plugin):
	cale = getattr(plugin, 'path', None) or ''
	return posixpath.normpath(cale) if isinstance(cale, str) and cale else ''


def _are(plugin, loc):
	try:
		return loc in (getattr(plugin, 'where', None) or ())
	except TypeError:
		return False


def _componenta(plugins):
	"""plugin component given, otherwise the image's (None when it cannot be taken)"""
	if plugins is not None:
		return plugins
	try:
		from Components.PluginComponent import plugins as componenta
		return componenta
	except Exception:
		return None


def unulPePlugin(pluginuri, plugins=None):
	"""Plugin rows in Extensions (TV and web), taken from the common list (pluginuriDeDeschis): each plugin once, with its
	entries from the plugin list (WHERE_PLUGINMENU); plugin without such entry, with its first entry. Plugins written for
	other images put internal tools in the extensions menu (AJPanel: File Manager, Terminal, Player Bar and five others,
	started by default; Pluto TV: "Pluto TV Update"), which from 0.7.1 appeared in Extensions as one row each, like
	separate plugins (JAKITAKI, 08.11 and 10.11.2026). They remain at the blue key and in their plugin. The entry in
	the extensions menu with the same function as one in the plugin list (the twin kept by the common list, e.g., at
	XStreamity) takes the place of that one. A plugin with multiple entries in the plugin list (SubsSupport: settings,
	download, DVB player) keeps them all, as in the plugin list of any image. The order remains that of the common list;
	a descriptor without a folder remains as is."""
	f = getattr(_componenta(plugins), 'getPlugins', None)
	try:
		din_lista = list(f(_LISTA_PLUGINURI)) if f is not None else []
	except Exception as e:
		_jurnal('lista pluginurilor: %s' % e)
		din_lista = []

	def inLista(p):
		if _are(p, _LISTA_PLUGINURI):
			return True
		d = _dosar(p)
		return any(x == p and _dosar(x) == d for x in din_lista)
	grupe = {}
	for p in pluginuri:
		grupe.setdefault(_dosar(p), []).append(p)
	rez, vazute = [], set()
	for p in pluginuri:
		d = _dosar(p)
		if not d:
			rez.append(p)
		elif d not in vazute:
			vazute.add(d)
			grupa = grupe[d]
			rez.extend([x for x in grupa if inLista(x)] or grupa[:1])
	return rez


# ---------------------------------------------------------------- package installed without row in plugin list (tamiciav7,
# LinuxSat 164122, 14.11.2026): OK on EPGImport with "Show in plugins" = It didn't say "is installed and up to date", although
# the plugin has its entry in the menu (WHERE_MENU). Now OK opens the menu entry (and the row says where it is), on an access module
# it opens the module screen (start, stop, restart), and for a package without a screen, it says what it is used for.

# PluginDescriptor.WHERE_MENU (Plugins/Plugin.py), without import, as _LISTA_PLUGINURI
_MENIU = 4
MENIU_XML = '/usr/share/enigma2/menu.xml'
_meniuri = {}
# access module screen row from menu.xml (entryID cam_setup, in the menu with id cam_menu)
MENIU_ACCES = 'cam_menu'
RAND_ACCES = N_('Module de acces condiționat')


def meniurile(cale=None):
	"""[(id, path)] from menu.xml, in file order: the id of each menu (<id val=...>) and the untranslated titles
	from "Menu" to it. Read once; [] when file is missing or broken."""
	if cale is None:
		try:
			from Tools.Directories import resolveFilename, SCOPE_SKIN
			cale = resolveFilename(SCOPE_SKIN, 'menu.xml')
		except Exception:
			cale = MENIU_XML
	if cale in _meniuri:
		return _meniuri[cale]
	rez = []
	try:
		import xml.etree.ElementTree as ET

		def mergi(nod, drum):
			for i in nod.findall('id'):
				if i.get('val'):
					rez.append((i.get('val'), drum))
			for m in nod.findall('menu'):
				mergi(m, drum + (m.get('text') or '',))
		radacina = ET.parse(cale).getroot()
		# <menuxml><menu key="mainmenu">...: main menu is "Menu", as in our texts (HdsAsistenta.drumMeniu)
		for principal in ([radacina] if radacina.tag == 'menu' else radacina.findall('menu')):
			mergi(principal, (N_('Menu'),))
	except Exception as e:
		_jurnal('meniurile din %s: %s' % (cale, e))
	_meniuri[cale] = rez
	return rez


def drumText(drum):
	""""Menu > Settings > EPG-Importer", in the receiver's language"""
	return ' > '.join(_t(x) for x in drum if x)


def intrareMeniu(dosar, plugins=None, meniuri=None):
	"""First menu entry placed by the plugin from `dosar` (WHERE_MENU), searched in the image menus in the order from menu.xml
	and on the reference IDs of each (HdsPluginuriImagine.ID_MENIU_REFERINTA, as Screens/Menu.py): {'title', 'function',
	'path'} (path to the entry, with it), or None. A plugin that falls on an ID does not break the search. The entry
	from the main menu remains the first searched (it is the main entry of the plugin), but it is not seen there
	(HdsPluginuriImagine.MENIU_PRINCIPAL): it opens only from here, so its path is empty."""
	f = getattr(_componenta(plugins), 'getPlugins', None)
	if f is None or not dosar:
		return None
	dosar = posixpath.normpath(dosar)
	try:
		ale_lui = [x for x in f(_MENIU) if _dosar(x) == dosar]
	except Exception as e:
		_jurnal('intrarile de meniu: %s' % e)
		return None
	if not ale_lui:
		return None
	referinte = getattr(I, 'ID_MENIU_REFERINTA', {})
	principal = getattr(I, 'MENIU_PRINCIPAL', 'mainmenu')
	for ident, drum in (meniurile() if meniuri is None else meniuri):
		for cerut in (ident,) + tuple(referinte.get(ident, ())):
			for x in ale_lui:
				try:
					intrari = x(cerut) or []
				except Exception:
					continue
				for e in intrari:
					try:
						titlu, functie = e[0], e[1]
					except (TypeError, IndexError, KeyError):
						continue
					if callable(functie):
						return {'titlu': str(titlu), 'functie': functie,
							'drum': () if ident == principal else tuple(drum) + (str(titlu),)}
	return None


def drumAcces(meniuri=None):
	"""Path to the access modules screen (CamSetup), from menu.xml"""
	for ident, drum in (meniurile() if meniuri is None else meniuri):
		if ident == MENIU_ACCES:
			return tuple(drum) + (RAND_ACCES,)
	return (N_('Menu'), RAND_ACCES)


def folositDe(catalog, p):
	"""Titles of installed packages that depend on p (at most 5, by name)"""
	toate = getattr(catalog, '_toate', None) or {}
	return sorted(set(x.titlu for x in toate.values()
		if x is not p and x.instalat and p.nume in (x.depinde or ())), key=lambda t: t.lower())[:5]


def _deschideYouTube(session):
	# Same screen as the YouTube entry in the image menu; import only on OK.
	from Screens.HdsYouTube import HdsYouTube
	session.open(HdsYouTube)


def descrierePachet(p, scurta=False):
	"""Own application text, translated on display, without changing the opkg catalog."""
	if getattr(p, 'incomplet', False):
		return _t('Instalare incompletă')
	if P.esteLimba(p.nume):
		return P.descriereLimba(p.nume)
	if p.nume == PACHET_YOUTUBE:
		return _t(DESCRIERE_YOUTUBE)
	return (p.subtitlu if scurta else p.descriere) or ''


def titluPachet(p):
	return P.numeLimba(p.nume) if P.esteLimba(p.nume) else p.titlu


def pacheteLimbi(catalog):
	return sorted((p for p in catalog.pachete.values() if P.esteLimba(p.nume)),
		key=lambda p: (titluPachet(p).casefold(), p.nume))


@lru_cache(maxsize=4096)
def _ascunsa(nume):
	"""TAS2412A: a few regular expressions on the name, for every package of the catalog, several times at each opening of Extensions"""
	return P.esteLimba(nume) or P.pachetTehnic(nume)


def extensieVizibila(p):
	return p is None or not _ascunsa(p.nume)


def pluginNeincarcat(p, plugins=None):
	"""Detect plugins installed outside Extensions since the last scan."""
	if not p or not p.instalat or not p.dosar_plugin or p.categorie == 'acces' or p.nume == PACHET_YOUTUBE:
		return False
	componenta = _componenta(plugins)
	lista = getattr(componenta, 'pluginList', None)
	dosar = posixpath.normpath(p.dosar_plugin)
	if lista is None or I.pluginImagine(dosar):
		return False
	# Preserve the actual diagnosis for failed imports and safe mode.
	for e in (getattr(componenta, 'erori', None) or {}).values():
		if posixpath.normpath(e.get('path') or '') == dosar:
			return e.get('fel') == 'repornire'
	if dosar in (getattr(componenta, 'amanate', None) or {}):
		return True
	# A scan can legitimately return no descriptors. Importing the module
	# as a dependency alone does not count as a scan.
	registru = getattr(componenta, '_codIncarcat', None)
	if '/'.join(dosar.split('/')[-2:]) in getattr(registru, 'incarcate', {}):
		return False
	return not any(_dosar(x) == dosar for x in lista) and os.path.isfile(posixpath.join(dosar, 'plugin.py'))


def deschidereFaraPlugin(catalog, p, plugins=None, meniuri=None, texte=True):
	"""Resolve the TV and web action when pluginPentru finds no launchable descriptor.
	Offer a restart for a pending plugin. Skip the dependency description when building buttons."""
	if p is None or not p.instalat:
		return None
	if P.esteLimba(p.nume):
		return {'fel': 'limba', 'text': descrierePachet(p), 'rand': ''}
	if p.nume == PACHET_YOUTUBE:
		return {'fel': 'meniu', 'titlu': 'YouTube', 'functie': _deschideYouTube,
			'nativ': True, 'drum': (N_('Menu'), N_('Media'), N_('YouTube'))}
	if p.dosar_plugin:
		m = intrareMeniu(p.dosar_plugin, plugins, meniuri)
		if m is not None:
			m['fel'] = 'meniu'
			return m
		if pluginNeincarcat(p, plugins):
			return {'fel': 'repornire'}
	if p.categorie == 'acces':
		return {'fel': 'acces', 'drum': drumAcces(meniuri)}
	if not texte:
		return {'fel': 'fara_ecran'}
	rand = primulRandFaraEcran(catalog, p)
	return {'fel': 'fara_ecran', 'text': textFaraEcran(catalog, p, rand), 'rand': rand}


def textFaraEcran(catalog, p, rand=None):
	"""Text of the window on OK for a package without a screen (a library for other plugins, like MPHelp): what it is, who uses it, then the
	description from the feed"""
	if P.esteLimba(p.nume):
		return descrierePachet(p)
	text = rand or primulRandFaraEcran(catalog, p)
	descriere = (descrierePachet(p) or descrierePachet(p, scurta=True)).strip()
	return (text + '\n\n' + descriere) if descriere else text


def primulRandFaraEcran(catalog, p):
	lor = folositDe(catalog, p)
	if lor:
		return _t('%s nu are ecran propriu; îl folosesc alte extensii: %s.') % (titluPachet(p), ', '.join(lor))
	return _t('%s nu are ecran propriu.') % titluPachet(p)


def notaFaraPlugin(d):
	"""Row from details (TV and web) for deschidereFaraPlugin: where it opens"""
	if d is None:
		return ''
	if d['fel'] == 'meniu':
		# Entry from the main menu (empty path) opens only from Extensions: OK on row, no other path to state
		if not d.get('drum'):
			return ''
		if d.get('nativ'):
			return drumText(d['drum'])
		return _t('Nu are rând în lista pluginurilor; se deschide din %s.') % drumText(d['drum'])
	if d['fel'] == 'acces':
		return _t('Modul de acces: se pornește, se oprește și se repornește din %s.') % drumText(d['drum'])
	return d.get('rand') or ''


def descriptoriiPluginului(plugin, plugins=None):
	"""Other descriptors of the same plugin (same folder), first the twins (same function), for the row icon: XStreamity,
	XKlass, EStalker, BouquetMakerXtream and TV Garden put the icon only on the entry in the plugin list, and the row
	in Extensions can be its twin from the extensions menu, without an icon."""
	d = _dosar(plugin)
	if not d:
		return []
	toti = [x for x in (getattr(_componenta(plugins), 'pluginList', None) or ()) if x is not plugin and _dosar(x) == d]
	return [x for x in toti if x == plugin] + [x for x in toti if not x == plugin]


def variantaE2iPlayer(catalog, e):
	# The plugin directory is IPTVPlayer. The reported owner can be a helper
	# such as python3-e2icjson, which cannot restore the application itself.
	kind = e.get('fel')
	message = e.get('mesaj') or ''
	module = e.get('modul') or ''
	if not (kind in ('alt_python', 'fara_plugins') or
			kind == 'incompatibil' and 'Python' in message or
			kind == 'import' and (module == 'Plugins.Extensions.IPTVPlayer.components' or
				module.startswith('Plugins.Extensions.IPTVPlayer.components.') or
				"Missing parentheses in call to 'print'" in message)):
		return None
	p = catalog.pachete.get('enigma2-plugin-extensions-e2iplayer')
	if p is None or not p.disponibil or p.python2 or not dinFeedulExtern(catalog, p):
		return None
	from copy import copy
	v = copy(p)
	if v.versiune_instalata:
		v.stare_instalare = 'missing-files'
	return v


def variantaDinFeed(catalog, e, p=None):
	if (e or {}).get('nume') == 'IPTVPlayer' and posixpath.normpath(e.get('path') or '').endswith('/Extensions/IPTVPlayer'):
		return variantaE2iPlayer(catalog, e)
	return None


def indisponibile(plugins):
	"""What is on the receiver and cannot be opened now, with the reason (PluginComponent.indisponibile)"""
	f = getattr(plugins, 'indisponibile', None)
	return [e for e in f() if not I.pluginImagine(e.get('path', ''))] if f is not None else []


def pachetIndisponibil(catalog, e):
	return catalog.pachet_pentru_dosar(posixpath.normpath(e['path']))


def indisponibilPachet(catalog, plugins, p):
	"""Row from indisponibile() of an installed package, or None"""
	for e in indisponibile(plugins):
		if pachetIndisponibil(catalog, e) is p:
			return e
	return None


def listaCanale():
	"""Channel list of the bar, for plugins that request it; None when the bar does not exist yet"""
	try:
		from Screens.InfoBar import InfoBar
		return getattr(InfoBar.instance, 'servicelist', None)
	except Exception:
		return None


def motivDeschidere(plugin):
	f = getattr(plugin, 'motivDeschidere', None)
	return f() if f is not None else ''


def dupaRepornire(catalog, plugins):
	"""Packages installed with a plugin effectively deferred until interface restart (PluginComponent.amanate). A plugin that
	failed at import or stopped in safe mode is not here: restarting does not fix it, and its row has the true reason."""
	rez = {}
	cai = list(getattr(plugins, 'amanate', None) or ())
	# 0.7.8 (CM3): and plugins not imported because the image program changed on disk (PluginComponent, restart type)
	cai += [e.get('path') for e in (getattr(plugins, 'erori', None) or {}).values()
		if e.get('fel') == 'repornire' and e.get('path')]
	for cale in cai:
		if I.pluginImagine(cale):
			continue
		p = catalog.pachet_pentru_dosar(posixpath.normpath(cale))
		if p is not None and p.instalat:
			rez[p.nume] = p
	return sorted(rez.values(), key=lambda p: titluPachet(p).lower())


def randuriInstalate(catalog, pluginuri, plugins):
	"""Installed tab: everything on the receiver, once: plugins that open, those that cannot be opened (with reason),
	packages waiting for restart and the rest of the installed packages, without a plugin in the list (access modules,
	skins). The number on the tab is the number of these rows. A plugin has a single row (unulPePlugin), not one for
	each tool placed by it in the extensions menu."""
	rez = [('plugin', pl, pachetPlugin(catalog, pl)) for pl in unulPePlugin(pluginuri, plugins)
		if not I.pluginImagine(getattr(pl, 'path', ''))]
	rez = [r for r in rez if not getattr(r[2], 'plugin_lipsa', False)]
	vazute = set(x[2].nume for x in rez if x[2] is not None)
	for e in indisponibile(plugins):
		p = pachetIndisponibil(catalog, e)
		if getattr(p, 'plugin_lipsa', False):
			continue
		# Deferred packages have a separate row below.
		if e['fel'] != 'repornire' or p is None:
			rez.append(('indisponibil', e, p))
			if p is not None:
				vazute.add(p.nume)
	for p in dupaRepornire(catalog, plugins):
		rez.append(('pachet', p, 'repornire'))
		vazute.add(p.nume)
	restul = [p for p in catalog.pachete.values() if (p.instalat or getattr(p, 'incomplet', False)) and p.nume not in vazute and extensieVizibila(p)]
	# Keep support packages last without probing plugin menus while building the list.
	restul.sort(key=lambda p: (not (p.dosar_plugin or p.categorie == 'acces' or p.nume in P.PACHETE_APLICATII or
		p.incomplet), titluPachet(p).lower(), p.nume))
	# Omit the redundant installed badge, but keep the restart action for unscanned plugins.
	rez += [('pachet', p, 'repornire' if pluginNeincarcat(p, plugins) else 'in-instalate') for p in restul]
	# user order and plugins hidden by the user (MENU, 0.7.5)
	ordine, ascunse = ordineExtensii()
	rez = aplicaOrdinea(rez, ordine, ascunse)
	rez = [r for r in rez if extensieVizibila(_pachetRand(*r))]
	# what has a new version stays at the top, in its own section: Updates tab no longer exists
	noi = [r for r in rez if _areActualizare(r)]
	if not noi:
		return rez
	return [('sectiune', _t('Actualizări'), len(noi)), ('actualizeaza', None, len(noi))] + noi + \
		[('sectiune', _t('Instalate'), len(rez) - len(noi))] + [r for r in rez if not _areActualizare(r)]


# ------------------------------------------------------------ plugin order and hiding in Installed (0.7.5) Requested
# by hoolman (LinuxSat 164121, 14.11.2026 04:16): plugins can be moved and hidden, like in other images. Same way as
# in the Applications menu (Screens/HdsAplicatii.py): MENU on the plugin row, "Move up", "Move down", "Move to
# top", "Hide extension", and "Show all extensions (N hidden)" brings them back; in the web page /extensions, the same
# buttons. A plugin's key is its folder under Plugins (Extensions/XStreamity): all rows of the same plugin move and
# hide together. Order and hidden items are stored in config.plugins.hdsextensions (two strings of keys, with "|"
# between them). Only the Installed tab changes: the common plugin list (blue key, other menus) remains as is,
# and Search also finds hidden plugins.
SEP_ORDINE = '|'
_CONFIG_EXTENSII = [None]


def idPlugin(cale):
	"""plugin key: the last two folders of its path (Extensions/XStreamity), '' if no path"""
	cale = posixpath.normpath(cale.replace('\\', '/')) if isinstance(cale, str) and cale else ''
	parti = [x for x in cale.split('/') if x and x != '.']
	if not parti:
		return ''
	return '/'.join(parti[-2:]).replace(SEP_ORDINE, '_')


def idRand(rand):
	"""plugin key of a row in Installed ('plugin' or 'indisponibil'), otherwise ''"""
	fel, obj, _extra = rand
	if fel == 'plugin':
		return idPlugin(getattr(obj, 'path', ''))
	if fel == 'indisponibil':
		return idPlugin(obj.get('path', ''))
	return ''


def listaIduri(text):
	vazute = []
	for x in (text or '').split(SEP_ORDINE):
		x = x.strip()
		if x and len(x) <= 160 and x.isprintable() and x not in vazute:
			vazute.append(x)
	return vazute


def configExtensii(config=None):
	"""config.plugins.hdsextensii (order, hidden), created once; None when settings cannot be retrieved (probes)"""
	if _CONFIG_EXTENSII[0] is not None:
		return _CONFIG_EXTENSII[0]
	try:
		from Components.HdsPluginPolicy import extensionConfig
		c = extensionConfig(config)
	except Exception as e:
		_jurnal('setarile ordinii: %s' % e)
		return None
	_CONFIG_EXTENSII[0] = c
	return c


def ordineExtensii():
	"""(order, hidden ones): strings from settings, ('', '') without settings"""
	c = configExtensii()
	if c is None:
		return '', ''
	return c.ordine.value or '', c.ascunse.value or ''


def aplicaOrdinea(randuri_, ordine, ascunse):
	"""Rows in Installed without hidden plugins and with plugin rows in the user's order: first those from `ordine`,
	then the new ones, in factory order (a plugin's rows stay together, in their order). Other rows (packages without
	plugins) remain in their place, after the plugins."""
	ascunse = set(listaIduri(ascunse))
	vazute = [r for r in randuri_ if idRand(r) not in ascunse or not idRand(r)]
	ordine = listaIduri(ordine)
	if not ordine:
		return vazute
	loc = dict((k, i) for i, k in enumerate(ordine))
	pluginuri = [(i, r) for i, r in enumerate(vazute) if r[0] == 'plugin']
	if not pluginuri:
		return vazute
	primul = {}
	for i, r in pluginuri:
		primul.setdefault(idRand(r), i)
	ordonate = sorted(pluginuri, key=lambda x: (loc.get(idRand(x[1]), len(ordine)), primul[idRand(x[1])], x[0]))
	locuri = [i for i, _r in pluginuri]
	rez = list(vazute)
	for i, (_j, r) in zip(locuri, ordonate):
		rez[i] = r
	return rez


def iduriVazute(randuri_):
	"""plugin keys from Installed, once each, in the order of the list"""
	rez = []
	for r in randuri_:
		if r[0] == 'plugin':
			k = idRand(r)
			if k and k not in rez:
				rez.append(k)
	return rez


def iduriPluginuri(pluginuri):
	return set(k for k in (idPlugin(getattr(x, 'path', '')) for x in pluginuri or ()) if k)


def nrAscunse(pluginuri, plugins=None):
	"""how many installed plugins are hidden now (and those that don't start, by folder), plus the hidden .ipk row"""
	toate = iduriPluginuri(pluginuri) | set(idPlugin(e.get('path', '')) for e in indisponibile(plugins))
	toate.add(ID_RAND_IPK)
	return len(toate & set(listaIduri(ordineExtensii()[1])))


# 0.8.0 FX3: the row "Install .ipk files" at the top of Installed repeats the "From file"
# tab; MENU on it hides it (kept with the hidden extensions, so "Show all extensions" brings it back, on TV and web).
ID_RAND_IPK = 'rand:dinfisier'


def randIpkAscuns():
	return ID_RAND_IPK in listaIduri(ordineExtensii()[1])


def ascundeRandIpk(salveaza=True):
	"""Hides the .ipk row of Installed. True if something changed."""
	c = configExtensii()
	if c is None or randIpkAscuns():
		return False
	c.ascunse.value = SEP_ORDINE.join(listaIduri(c.ascunse.value) + [ID_RAND_IPK])
	if salveaza:
		c.ascunse.save()
	_jurnal('randul .ipk ascuns')
	return True


PASI_ORDINE = ('sus', 'jos', 'inceput', 'ascunde')


def pasiPosibili(randuri_, id_):
	"""what can be done with plugin `id_` in Installed: steps from PASI_ORDINE, in their order"""
	vazute = iduriVazute(randuri_)
	if id_ not in vazute:
		return []
	i = vazute.index(id_)
	rez = []
	if i > 0:
		rez += ['sus', 'inceput']
	if i < len(vazute) - 1:
		rez.append('jos')
	return rez + ['ascunde']


TEXTE_ORDINE = {'sus': N_('Mută mai sus'), 'jos': N_('Mută mai jos'), 'inceput': N_('Mută la început'),
	'ascunde': N_('Ascunde extensia')}


def schimbaOrdinea(randuri_, id_, pas, salveaza=True):
	"""Move or hide plugin `id_` (step from PASI_ORDINE) relative to current Installed rows. True if something changed.
	New order keeps the place of hidden ones (after visible ones)."""
	c = configExtensii()
	if c is None or pas not in pasiPosibili(randuri_, id_):
		return False
	if pas == 'ascunde':
		ascunse = [x for x in listaIduri(c.ascunse.value) if x != id_] + [id_]
		c.ascunse.value = SEP_ORDINE.join(ascunse)
		if salveaza:
			c.ascunse.save()
		_jurnal('extensie ascunsa: %s' % id_)
		return True
	vazute = iduriVazute(randuri_)
	i = vazute.index(id_)
	j = {'sus': i - 1, 'jos': i + 1, 'inceput': 0}[pas]
	vazute.insert(j, vazute.pop(i))
	ascunse = set(listaIduri(c.ascunse.value))
	c.ordine.value = SEP_ORDINE.join(vazute + [x for x in listaIduri(c.ordine.value) if x in ascunse and x not in vazute])
	if salveaza:
		c.ordine.save()
	_jurnal('ordinea extensiilor: %s %s' % (id_, pas))
	return True


def arataToateExtensiile(salveaza=True):
	c = configExtensii()
	if c is None or not c.ascunse.value:
		return False
	c.ascunse.value = ''
	if salveaza:
		c.ascunse.save()
	return True


def textArataToate(n):
	return _t('Arată toate extensiile (%d ascunse)') % n


def _areActualizare(rand):
	p = _pachetRand(*rand)
	return p is not None and bool(p.actualizare)


def nrInstalate(catalog, pluginuri, plugins, randuri_=None):
	"""number on the Installed tab: only rows with something installed; randuri_ = the rows of the tab, when they are already made"""
	return sum(1 for r in (randuriInstalate(catalog, pluginuri, plugins) if randuri_ is None else randuri_) if r[0] in RANDURI_CU_PACHET)


def _nedescarcate(catalog):
	return (p for p in catalog.pachete.values() if p.disponibil and not p.instalat and extensieVizibila(p))


def deDescarcat(catalog):
	"""Available tab: what can be taken from sources and is not on the receiver, of any type; type is chosen from filter"""
	rez = list(_nedescarcate(catalog))
	rez.sort(key=lambda p: (titluPachet(p).lower(), p.nume))
	return rez


# feed sections: plugins, media, then other types in the order from P.CATEGORII (Eduard, 04.11.2026: "sections
# inside feeds, where possible"). Media is recognized by Section from the feed list.
SECTIUNI_MEDIA = ('multimedia', 'media', 'video', 'audio', 'radio')


def _ordineFeed(cheie):
	if cheie == FEED_EXTERN:
		return (0, '')
	if cheie == FEED_HDS:
		return (1, '')
	if cheie.startswith(PREFIX_SURSA):
		return (2, cheie.lower())
	return (3, cheie)


def sectiunePachet(p):
	"""(order, label) of a package's section in its feed"""
	if p.categorie == 'extensions':
		if p.sectiune in SECTIUNI_MEDIA or any(c in p.sectiune.split('/') for c in SECTIUNI_MEDIA):
			return (1, _t('Media'))
		return (0, _t('Pluginuri'))
	return (2 + P.ORDINE.get(p.categorie, len(P.CATEGORII)), _t(P.ETICHETE.get(p.categorie, 'Altele')))


# ------------------------------------------------------------ folders in Available (0.7.5)
# Requested by users (monuser, LinuxSat 164173, 14.11.2026 02:21; JAKITAKI, Satedu 32518, 14.11.2026 10:36): Available
# on folders that open and close with OK (Plugins, Media, Drivers, Skins, Conditional Access, Logos...), like in other
# images; our packages (HD Satelit and external plugin feed) in folders by type, and those from sources added by
# other programs or the user (e.g., feed added by a plugin manager) in their own folder, the last one, "From other sources",
# with a section per source. Nothing to set: folders come closed; a single folder, or the active filter, opens them
# automatically. The row ('folder', Folder, None) is selected with the cursor; L.rows always gives all rows (filter
# counts remain correct), and each end collapses them according to open folders (strangeDosare, on TV; in web page, the
# script).
DOSAR_ALTE = 'alte'
ETICHETA_ALTE = N_('Din alte surse')
TEXT_DOSAR_ALTE = N_('Pachetele din feedurile adăugate de alte programe sau de tine: %s. Nu sunt verificate de HD Satelit.')


class Dosar(object):
	"""a folder in Available: key (package type or DOSAR_ALTE), how many packages it has and if it is open now"""
	__slots__ = ('cheie', 'numar', 'deschis')

	def __init__(self, cheie, numar, deschis=True):
		self.cheie = cheie
		self.numar = numar
		self.deschis = deschis

	def cu(self, **schimbari):
		d = Dosar(self.cheie, self.numar, self.deschis)
		for k, v in schimbari.items():
			setattr(d, k, v)
		return d

	def __eq__(self, alt):
		return isinstance(alt, Dosar) and (self.cheie, self.numar, self.deschis) == (alt.cheie, alt.numar, alt.deschis)

	def __ne__(self, alt):
		return not self.__eq__(alt)

	__hash__ = None

	def __repr__(self):
		return 'Dosar(%r, %r, %r)' % (self.cheie, self.numar, self.deschis)


def dinAlteSurse(catalog, p):
	"""package comes from a source that is not ours (neither HD Satelit nor external plugin feed). A source added by the user
	remains theirs, even with the address of one of our feeds (felFeed), so it stays here."""
	feed = feedRand(catalog, 'pachet', p, None)
	return feed == FEED_ALTA or feed.startswith(PREFIX_SURSA)


def dosarPachet(catalog, p):
	"""(order, key) of a package's folder in Available"""
	if dinAlteSurse(catalog, p):
		return (1000, DOSAR_ALTE)
	ordine, _eticheta = sectiunePachet(p)
	if ordine == 0:
		return (0, 'pluginuri')
	if ordine == 1:
		return (1, 'media')
	return (ordine, p.categorie if p.categorie in P.ETICHETE else 'altele')


def numeDosar(cheie):
	if cheie == DOSAR_ALTE:
		return _t(ETICHETA_ALTE)
	if cheie == 'pluginuri':
		return _t('Pluginuri')
	if cheie == 'media':
		return _t('Media')
	return _t(P.ETICHETE.get(cheie, 'Altele'))


def icoanaDosar(cheie):
	if cheie in ('pluginuri', 'media'):
		return 'extensii'
	return P.ICOANE.get(cheie, 'altele')


def surseAlte(catalog):
	"""names of sources in the "From other sources" folder (those that have packages to take), in filter order"""
	chei = set(feedRand(catalog, 'pachet', p, None) for p in deDescarcat(catalog) if dinAlteSurse(catalog, p))
	return [numeFeedFiltru(k) for k in sorted(chei, key=_ordineFeed)]


def randuriDeDescarcat(catalog):
	"""Available tab, by folders (0.7.5): a row ('folder', Folder, None) before its packages. In the "From other sources"
	folder, a row ('section', source name, number) before each source's packages; the section row cannot be reached
	with the cursor. Each package row also says where it comes from (cuSursa)."""
	grupe = {}
	for p in deDescarcat(catalog):
		grupe.setdefault(dosarPachet(catalog, p), []).append(p)
	rez = []
	for cheie in sorted(grupe):
		lista = grupe[cheie]
		rez.append(('dosar', Dosar(cheie[1], len(lista)), None))
		if cheie[1] != DOSAR_ALTE:
			rez += [('pachet', p, None) for p in lista]
			continue
		pe_sursa = {}
		for p in lista:
			pe_sursa.setdefault(feedRand(catalog, 'pachet', p, None), []).append(p)
		for feed in sorted(pe_sursa, key=_ordineFeed):
			rez.append(('sectiune', numeFeedFiltru(feed), len(pe_sursa[feed])))
			rez += [('pachet', p, None) for p in pe_sursa[feed]]
	return rez


def dosareDeschiseImplicit(randuri_, filtru=None, fila=''):
	"""Folders come closed; a single folder, or the active filter (list is already narrowed by user), opens them all."""
	return sum(1 for r in randuri_ if r[0] == 'dosar') <= 1 or filtruActiv(filtru, fila)


def strangeDosare(randuri_, alese=None, implicit=False):
	"""Rows shown: nothing is visible under a closed folder. `alese`: {key: open} changed by the user with OK in the
	screen session; other folders are `implicit` (dosareDeschiseImplicit). Each folder row states if it is open."""
	alese = alese or {}
	rez = []
	inchis = False
	for r in randuri_:
		if r[0] == 'dosar':
			deschis = alese.get(r[1].cheie, implicit)
			inchis = not deschis
			rez.append(('dosar', r[1].cu(deschis=deschis), r[2]))
		elif not inchis:
			rez.append(r)
	return rez


def textDosar(d):
	"""subtitle of a folder row: how many packages it has and what OK does"""
	numar = _t('un pachet') if d.numar == 1 else _t('%d pachete') % d.numar
	return '%s · %s' % (numar, _t('OK închide dosarul') if d.deschis else _t('OK deschide dosarul'))


def descriereDosar(catalog, d):
	"""description from a folder's details: its sources (From other sources) or first packages"""
	if d.cheie == DOSAR_ALTE:
		return _t(TEXT_DOSAR_ALTE) % ', '.join(surseAlte(catalog))
	titluri = [titluPachet(p) for p in deDescarcat(catalog) if dosarPachet(catalog, p)[1] == d.cheie]
	text = ', '.join(titluri[:12])
	if len(titluri) > 12:
		text += ' ' + _t('și încă %d') % (len(titluri) - 12)
	return text


def textGolDisponibile(catalog):
	"""Available tab with nothing: why, for each feed (Eduard, 04.11.2026: "for now you have installed all available
	extensions" or "this source has no extension for now"). '' when the list is not downloaded or there are no sources: then
	each end says something else."""
	if not catalog.configurare.surse or not catalog.surse_cu_lista:
		return ''
	din_surse = {}
	for p in catalog.pachete.values():
		if p.disponibil:
			k = feedRand(catalog, 'pachet', p, None)
			din_surse[k] = din_surse.get(k, 0) + 1
	randuri_ = [_t('Deocamdată nu e nimic nou de descărcat.')]
	chei = [f.id for f in feeduri(catalog)] + [PREFIX_SURSA + s[0] for s in surseSingure(catalog)]
	for k in sorted(chei, key=_ordineFeed):
		n = din_surse.get(k, 0)
		nume = numeFeedFiltru(k)
		if n:
			randuri_.append(_t('%s: ai instalat toate extensiile lui (%d).') % (nume, n))
		else:
			randuri_.append(_t('%s: nu are deocamdată nicio extensie.') % nume)
	return '\n'.join(randuri_)


def file(catalog, nrInstalate, nrFisiere=None):
	"""The three permanent tabs, in the same order on TV and web. The number of files comes from background
	search; None means the first search has not finished. Feed sources opens with the green key."""
	return [('instalate', _t('Installed plugins'), nrInstalate), ('disponibile', _t('Disponibile'), sum(1 for _p in _nedescarcate(catalog))),
		('fisiere', _t(ETICHETA_FISIERE), nrFisiere), ('limbi', _t('Limbi'), sum(1 for p in catalog.pachete.values() if P.esteLimba(p.nume)))]


_SEMN_LOCURI = {'rezultat': None, 'lucru': None, 'la': -1000.0}


def semnLocuriFisiere(tmp='/tmp'):
	if tmp != '/tmp':
		return _semnLocuriFisiereDirect(tmp)
	stare = _SEMN_LOCURI
	lucru = stare['lucru']
	if lucru is not None and lucru['gata']:
		stare['rezultat'] = lucru['rezultat']
		stare['lucru'], stare['la'] = None, time.monotonic()
	if stare['lucru'] is None and time.monotonic() - stare['la'] >= 1.0:
		lucru = {'gata': False, 'rezultat': stare['rezultat']}
		stare['lucru'] = lucru
		def citeste():
			try:
				lucru['rezultat'] = _semnLocuriFisiereDirect(tmp)
			except Exception as e:
				_jurnal('semnul locurilor: %s' % type(e).__name__)
			finally:
				lucru['gata'] = True
		try:
			P._fire.start_new_thread(citeste, ())
		except Exception:
			stare['lucru'] = None
	return stare['rezultat']


def _semnLocuriFisiereDirect(tmp='/tmp'):
	"""Mounts and .ipk files put directly in /tmp (name, size, date), without access to stick, disk or network. A
	change requires a new search.
	Not the date of the /tmp folder (12.11.2026, Eduard on Octagon SF8008 0.7.4): the conditional access module rewrites
	files in /tmp every few seconds, the folder date changes constantly, and Extensions (and web page) started a new search at
	every check (2 s), without end: the sign moved at the top all the time, each search read packages for 10 s (Python
	2 check), and Sky decoding stopped (46 stops in 14 minutes). An .ipk loaded from web or copied to /tmp, or deleted
	after installation, changes the whole sign."""
	ipk = []
	try:
		for e in os.scandir(tmp):
			try:
				if e.name.lower().endswith('.ipk') and e.is_file(follow_symlinks=False):
					st = e.stat(follow_symlinks=False)
					ipk.append((e.name, st.st_size, getattr(st, 'st_mtime_ns', st.st_mtime)))
			except OSError:
				continue
	except OSError:
		ipk = None
	return tuple(sorted(P.readMountTable().items())), tuple(sorted(ipk)) if ipk is not None else None


def filaSurse(catalog):
	"""(id, label, number) of the Sources tab, last on TV and web page; translated label; number = shown
	rows (feeds and single sources), not opkg sources"""
	return ('surse', _t(ETICHETA_SURSE), numarSurse(catalog))


def numarSurse(catalog):
	return len(feeduri(catalog)) + len(surseSingure(catalog))


_ESTALKER = 'enigma2-plugin-extensions-estalker'


def _rezultateMultiStalker(randuri, cautat):
	"""Keep the original rows and actions, including any load errors."""
	directe = []
	alternativa = []
	dosare = set()
	for rand in randuri:
		fel, obj, _extra = rand
		p = _pachetRand(*rand)
		campuri = [p.nume, p.titlu, p.subtitlu] if p is not None else []
		if fel == 'plugin':
			campuri.extend((obj.name, obj.description))
		elif fel == 'indisponibil':
			campuri.append(str(obj['nume']))
		if any(cautat in re.sub(r'[-_ ]', '', (x or '').lower()) for x in campuri):
			# Installed rows preced packages. A missing reverse index must not duplicate a failed plugin.
			if fel == 'plugin':
				dosare.add(_dosar(obj))
			elif fel == 'indisponibil':
				dosare.add(posixpath.normpath(obj['path']))
			elif p.instalat and p.dosar_plugin and posixpath.normpath(p.dosar_plugin) in dosare:
				continue
			directe.append(rand)
		elif p is not None and p.nume == _ESTALKER and cautat == 'multistalker':
			alternativa.append(rand)
	return directe or alternativa


def randuriCautare(catalog, pluginuri, text, plugins=None):
	t = (text or '').strip().lower()
	# The package uses "multi-stalkerpro", while the plugin uses "MultiStalkerPro".
	compact = re.sub(r'[-_ ]', '', t)
	multi = compact in ('multistalker', 'multistalkerpro')
	if multi:
		t = 'stalker'
	rez = []
	vazute = set()
	for plugin in unulPePlugin(pluginuri, plugins):
		if I.pluginImagine(getattr(plugin, 'path', '')):
			continue
		nume = (plugin.name or '').lower()
		if t in nume or t in (plugin.description or '').lower():
			p = pachetPlugin(catalog, plugin)
			rez.append(('plugin', plugin, p))
			if p is not None:
				vazute.add(p.nume)
	gasite = list(catalog.cauta(t))
	for p in pacheteLimbi(catalog):
		if p not in gasite and t in (titluPachet(p) + ' ' + descrierePachet(p)).casefold():
			gasite.append(p)
	for e in indisponibile(plugins):
		p = pachetIndisponibil(catalog, e)
		if t in str(e['nume']).lower() or p in gasite:
			rez.append(('indisponibil', e, p))
			if p is not None:
				vazute.add(p.nume)
	for p in gasite:
		if p.nume not in vazute:
			rez.append(('pachet', p, 'repornire' if pluginNeincarcat(p, plugins) else None))
	if multi:
		return _rezultateMultiStalker(rez, compact)
	return rez


def randuri(catalog, fila, pluginuri, plugins, cautare=''):
	"""[(type, object, extra)] of a tab, except From file"""
	if fila == 'cautare':
		return randuriCautare(catalog, pluginuri, cautare, plugins)
	if fila == 'instalate':
		return randuriInstalate(catalog, pluginuri, plugins)
	if fila == 'disponibile':
		return randuriDeDescarcat(catalog)
	if fila == 'limbi':
		return [('pachet', p, None) for p in pacheteLimbi(catalog)]
	if fila == 'actualizari':
		return [('pachet', p, None) for p in catalog.actualizari()]
	if fila == 'surse':
		rez = [('feed', f, None) for f in feeduri(catalog)]
		rez += [('sursa', s, None) for s in surseSingure(catalog)]
		# "Add feed" is on the green key, no longer has a row (Eduard, 04.11.2026)
		p = catalog.pachete.get(PACHET_FEEDURI)
		if p is not None:
			rez.append(('pluginsurse', p, None))
		return rez
	return [('pachet', p, None) for p in catalog.din_categoria(fila)]


# ------------------------------------------------------------ list filter (by feed and by type) The
# first row of package tabs is the filter ('filter'): OK (or click) opens choices, Red shows all. The feed is chosen
# in any package tab; the type (category) only in mixed tabs, where packages of multiple types reside (in others,
# the tab itself is the type). The web page has the same choices, as lists (feed=, type=).
FILE_AMESTECATE = ('instalate', 'actualizari', 'disponibile', 'cautare')
FILE_FARA_FILTRU = ('fisiere', 'surse')
FEED_IMAGINE = 'imagine'
FEED_ALTA = 'alta'
PREFIX_SURSA = 'sursa:'


def filtruGol():
	return {'feed': '', 'fel': ''}


def areFiltru(fila):
	return fila not in FILE_FARA_FILTRU


def filtruActiv(filtru, fila):
	f = filtru or {}
	return bool(f.get('feed')) or bool(f.get('fel') and fila in FILE_AMESTECATE)


def _pachetRand(fel, obj, extra):
	if fel in ('plugin', 'indisponibil'):
		return extra
	if fel == 'pachet':
		return obj
	return None


def feedRand(catalog, fel, obj, extra):
	"""feed of a row with package: FEED_HDS, FEED_EXTERN, FEED_IMAGINE (comes with image), PREFIX_SURSA + name of
	user source or other source, FEED_ALTA (package installed from nowhere, e.g., from file); '' for other rows"""
	if fel not in RANDURI_CU_PACHET:
		return ''
	p = _pachetRand(fel, obj, extra)
	if p is None:
		cale = getattr(obj, 'path', '') if fel == 'plugin' else obj.get('path', '')
		return FEED_IMAGINE if sursaPachet(catalog, p, cale)[2] else FEED_ALTA
	if p.sursa:
		f = felFeed(catalog, p.sursa, catalog.configurare.adresa(p.sursa))
		return f if f is not None else PREFIX_SURSA + p.sursa
	return FEED_IMAGINE if p.din_imagine else FEED_ALTA


def felRand(catalog, fel, obj, extra):
	"""category of a row with package (P.CATEGORII), '' for other rows"""
	if fel == 'plugin':
		return extra.categorie if extra is not None else categoriePlugin(getattr(obj, 'path', ''))
	if fel == 'indisponibil':
		return extra.categorie if extra is not None else categoriePlugin(obj['path'])
	if fel == 'pachet':
		return obj.categorie
	return ''


def numeFeedFiltru(cheie):
	if cheie == FEED_HDS:
		return 'HD Satelit'
	if cheie == FEED_EXTERN:
		return _t(ETICHETA_EXTERNE)
	if cheie == FEED_IMAGINE:
		return _t('Imaginea HD Satelit')
	if cheie == FEED_ALTA:
		return _t('Pus manual, proveniență necunoscută')
	if cheie.startswith(PREFIX_SURSA):
		return cheie[len(PREFIX_SURSA):]
	return _t('Toate feedurile')


def numeFelFiltru(cheie):
	return _t(P.ETICHETE[cheie]) if cheie in P.ETICHETE else _t('Toate felurile')


def potrivesteFiltru(catalog, rand, filtru, fila):
	fel, obj, extra = rand
	if fel not in RANDURI_CU_PACHET:
		return True
	f = filtru or {}
	if f.get('feed') and feedRand(catalog, fel, obj, extra) != f['feed']:
		return False
	if f.get('fel') and fila in FILE_AMESTECATE and felRand(catalog, fel, obj, extra) != f['fel']:
		return False
	return True


def filtreaza(catalog, randuri_, filtru, fila):
	"""rows of the tab that pass the filter (rows without package remain, except sections left empty)"""
	if not areFiltru(fila) or not filtruActiv(filtru, fila):
		return list(randuri_)
	bune = [r for r in randuri_ if potrivesteFiltru(catalog, r, filtru, fila)]
	if not any(r[0] == 'dosar' for r in bune):
		return [r for i, r in enumerate(bune) if r[0] != 'sectiune' or (i + 1 < len(bune) and bune[i + 1][0] in RANDURI_CU_PACHET)]
	# Available by folders (0.7.5): folders and sections without packages are left out; remaining ones recount their
	# packages (otherwise "Drivers (14)" would sit above two packages)
	rez = []
	n_sectiune = n_dosar = 0
	for r in reversed(bune):
		if r[0] in RANDURI_CU_PACHET:
			n_sectiune += 1
			n_dosar += 1
			rez.append(r)
		elif r[0] == 'sectiune':
			if n_sectiune:
				rez.append((r[0], r[1], n_sectiune))
			n_sectiune = 0
		elif r[0] == 'dosar':
			if n_dosar:
				rez.append((r[0], r[1].cu(numar=n_dosar), r[2]))
			n_sectiune = n_dosar = 0
		else:
			rez.append(r)
	rez.reverse()
	return rez


def _ordineFeed(cheie):
	return ({FEED_HDS: 0, FEED_EXTERN: 1, FEED_IMAGINE: 2}.get(cheie, 4 if cheie == FEED_ALTA else 3), cheie)


def alegeriFiltru(catalog, randuri_, fila):
	"""(feeds, types): [(key, text with package count)] from tab rows (unfiltered), first being ('', all);
	types only in mixed tabs, otherwise []"""
	feeds = {}
	kinds = {}
	for fel, obj, extra in randuri_:
		if fel not in RANDURI_CU_PACHET:
			continue
		k = feedRand(catalog, fel, obj, extra)
		feeds[k] = feeds.get(k, 0) + 1
		c = felRand(catalog, fel, obj, extra)
		kinds[c] = kinds.get(c, 0) + 1
	total = sum(feeds.values())
	feeduri_ = [('', '%s (%d)' % (_t('Toate feedurile'), total))]
	feeduri_ += [(k, '%s (%d)' % (numeFeedFiltru(k), feeds[k])) for k in sorted(feeds, key=_ordineFeed)]
	feluri_ = []
	if fila in FILE_AMESTECATE:
		feluri_ = [('', '%s (%d)' % (_t('Toate felurile'), total))]
		feluri_ += [(c, '%s (%d)' % (numeFelFiltru(c), kinds[c])) for c, _e, _i in P.CATEGORII if c in kinds]
	return feeduri_, feluri_


def alegeriEcran(catalog, randuri_, fila):
	"""rows of the choice window on TV: [(text, (size, key))], with group titles (key None)"""
	feeduri_, feluri_ = alegeriFiltru(catalog, randuri_, fila)
	rez = [(_t('Arată tot'), ('tot', '')), (_t('Feedul') + ':', None)]
	rez += [('   ' + t, ('feed', k)) for k, t in feeduri_]
	if feluri_:
		rez.append((_t('Felul') + ':', None))
		rez += [('   ' + t, ('fel', k)) for k, t in feluri_]
	return rez


def aplicaAlegere(filtru, alegere):
	"""new filter after a row chosen from alegeriEcran ((size, key))"""
	if not alegere:
		return dict(filtru or filtruGol())
	dim, cheie = alegere
	if dim == 'tot':
		return filtruGol()
	nou = dict(filtru or filtruGol())
	if dim in ('feed', 'fel'):
		nou[dim] = cheie or ''
	return nou


def textFiltru(filtru, fila):
	"""'HD Satelit · Skins' (what is chosen), '' when filter is not active in tab"""
	f = filtru or {}
	parti = []
	if f.get('feed'):
		parti.append(numeFeedFiltru(f['feed']))
	if f.get('fel') and fila in FILE_AMESTECATE:
		parti.append(numeFelFiltru(f['fel']))
	return ' · '.join(parti)


def cuRandFiltru(catalog, randuri_, filtru, fila):
	"""tab rows for TV: those that pass the filter. Filter no longer has a row in the list (Eduard, 04.11.2026): it
	opens with the blue key, and its state is written in the top row (textStareFiltru)."""
	if not areFiltru(fila):
		return list(randuri_)
	return filtreaza(catalog, randuri_, filtru, fila)


def textStareFiltru(catalog, randuri_, filtru, fila):
	""""Filter: X, 3 of 8", for the status row, when filter is active; otherwise ''"""
	if not areFiltru(fila) or not filtruActiv(filtru, fila):
		return ''
	cu_pachet = [r for r in randuri_ if r[0] in RANDURI_CU_PACHET]
	aratate = sum(1 for r in filtreaza(catalog, randuri_, filtru, fila) if r[0] in RANDURI_CU_PACHET)
	return '%s, %s' % (_t('Filtru: %s') % textFiltru(filtru, fila), _t('%d din %d') % (aratate, len(cu_pachet)))


def _insignaIndisponibil(e):
	"""(badge, its color) for a plugin that cannot be opened now; the full reason is under the name"""
	if e['fel'] == 'repornire':
		return _t('După repornire'), 'chihlimbar'
	if e['fel'] == 'mod_sigur':
		return _t('Oprit'), 'chihlimbar'
	return _t('Nu pornește'), 'rau'


FUNCTII_INCLUSE = {
	'enigma2-plugin-extensions-epgtranslator': N_('TV guide translation is already available in the image.'),
}


def notaFunctieInclusa(p):
	if p is None or p.nume not in FUNCTII_INCLUSE:
		return ''
	try:
		from Components.config import config
		el = getattr(config.usage, 'hds_extensii_incluse', None)
		if el is not None and el.value:
			return _t(FUNCTII_INCLUSE[p.nume])
	except (ImportError, AttributeError):
		pass
	return ''


def cuFunctieInclusa(p, text):
	nota = notaFunctieInclusa(p)
	return (nota + ('\n' + text if text else '')) if nota else text


def descrierePlugin(text):
	"""Own catalogue wording for descriptions reported in the screen review."""
	text = (text or '').strip()
	if '\n' in text:
		return '\n'.join(descrierePlugin(line) for line in text.splitlines())
	known = {
		'Translate your EPG': N_('Translates programme guide descriptions.'),
		'EPG Translator: Translate your EPG': N_('Translates programme guide descriptions.'),
		'ZDF Mediathek Plugin fur Enigma2': N_('Watch programmes from the ZDF video library.'),
		'ZDF Mediathek Plugin für Enigma2': N_('Watch programmes from the ZDF video library.'),
		'ARD Mediathek Plugin fur Enigma2': N_('Watch programmes from the ARD video library.'),
		'ARD Mediathek Plugin für Enigma2': N_('Watch programmes from the ARD video library.'),
	}
	if text in known:
		return _t(known[text])
	version = re.fullmatch(r'Panel All-In-One v([0-9]+(?:\.[0-9]+){1,3})', text)
	if version:
		return _t('Tools and settings panel (version %s).') % version.group(1)
	return text


def descriereRand(catalog, fel, obj, extra):
	"""(icon, title, subtitle, badge, badge color, small text on the right) of a row in the list. Color is
	a key ('good', 'amber', 'bad') or None. Network search row is made by each end. Texts are full:
	a row that does not fit scrolls (lib/gui/elabel.h)."""
	if fel == 'dosar':
		alte = obj.cheie == DOSAR_ALTE
		sub = cuSursa(', '.join(surseAlte(catalog)), textDosar(obj)) if alte else textDosar(obj)
		return (icoanaDosar(obj.cheie), numeDosar(obj.cheie), sub, str(obj.numar), 'chihlimbar' if alte else 'eticheta', '')
	if fel == 'plugin':
		p = extra
		cat = p.categorie if p is not None else categoriePlugin(getattr(obj, 'path', ''))
		insigna = culoare = None
		if p is not None and p.actualizare:
			insigna, culoare = _t('De actualizat'), 'chihlimbar'
		mic = []
		sub = descrierePlugin(obj.description)
		s = sursaPachet(catalog, p, getattr(obj, 'path', ''))[0]
		sub = cuSursa(s, sub)
		if p is not None:
			if p.versiune_instalata:
				locala = versiuneLocala(p, getattr(obj, 'path', None))
				mic.append((_t('Plugin: %s; pachet: %s') % (locala, p.versiune_instalata)) if locala else p.versiune_instalata)
		# last opening failed: reason stays under the name until a successful opening
		motiv = motivDeschidere(obj)
		if motiv:
			sub = cuSursa(s, motiv)
			if not insigna:
				insigna, culoare = _t('Nu pornește'), 'rau'
		return (P.ICOANE.get(cat, 'extensii'), obj.name or '', cuFunctieInclusa(p, sub), insigna, culoare, ' · '.join(mic))
	if fel == 'indisponibil':
		p = extra
		cat = p.categorie if p is not None else categoriePlugin(obj['path'])
		insigna, culoare = _insignaIndisponibil(obj)
		sub = cuSursa(sursaPachet(catalog, p, obj['path'])[0], obj['motiv'])
		return (P.ICOANE.get(cat, 'extensii'), titluPachet(p) if p is not None else obj['nume'], sub, insigna, culoare,
			p.versiune_instalata if p is not None and p.versiune_instalata else '')
	if fel == 'pachet':
		p = obj
		if P.esteLimba(p.nume):
			insigna = _t('limba meniului') if P.limbaMeniului(p.nume) else (
				_t('De actualizat') if p.actualizare else (_t('Instalat') if p.instalat else ''))
			return ('altele', titluPachet(p), descrierePachet(p), insigna,
				'bun' if p.instalat else 'eticheta', P.marime_text(p.marime or p.marime_instalat))
		if extra == 'repornire':
			insigna, culoare = _t('După repornire'), 'chihlimbar'
		elif getattr(p, 'incomplet', False):
			insigna, culoare = _t('Instalare incompletă'), 'rau'
		elif p.actualizare:
			insigna, culoare = _t('De actualizat'), 'chihlimbar'
		elif p.instalat and extra != 'in-instalate':
			insigna, culoare = _t('Instalat'), 'bun'
		elif p.python2:
			insigna, culoare = _t(INSIGNA_PYTHON2), 'rau'
		else:
			insigna = culoare = None
		mic = [x for x in (textVersiuni(p), P.marime_text(p.marime or p.marime_instalat)) if x]
		return (P.ICOANE.get(p.categorie, 'altele'), titluPachet(p), cuFunctieInclusa(p, cuSursa(sursaPachet(catalog, p)[0], descrierePachet(p, scurta=True))), insigna,
			culoare, ' · '.join(mic))
	if fel == 'fisier':
		f = obj
		pInstalat = catalog._toate.get(f.nume) if f.nume else None
		if not f.citit:
			insigna, culoare = _t('Nu se poate citi'), 'rau'
		elif getattr(f, 'python2', None):
			insigna, culoare = _t(INSIGNA_PYTHON2), 'rau'
		elif pInstalat is not None and pInstalat.instalat:
			insigna, culoare = _t('Instalat'), 'bun'
		else:
			insigna = culoare = None
		limba = P.esteLimba(f.nume)
		mic = [x for x in (_t(etichetaLoc(f.cale, f.retea)), '' if limba else f.versiune, P.marime_text(f.marime)) if x]
		return ('fisier', f.titlu, P.descriereLimba(f.nume) if limba else (f.rezumat or f.nume_fisier), insigna, culoare, ' · '.join(mic))
	if fel == 'sursa':
		nume, adresa = obj
		eticheta, _a, hds = sursa(catalog, nume)
		n = sum(1 for p in catalog._toate.values() if p.sursa == nume)
		if hds:
			insigna, culoare = _t('Oficială'), 'bun'
		elif catalog.configurare.e_a_utilizatorului(nume):
			insigna, culoare = _t('Adăugată de tine'), 'chihlimbar'
		else:
			insigna, culoare = _t('Externă'), 'chihlimbar'
		mic = _pachete_sursa(n) if nume in catalog.surse_cu_lista else _t('lista nedescărcată')
		return ('surse', eticheta if hds else nume, adresa, insigna, culoare, mic)
	if fel == 'feed':
		f = obj
		if f.id == FEED_HDS:
			insigna, culoare = _t('Oficială'), 'bun'
		else:
			insigna, culoare = _t('Externă'), 'bun'
		gazde = []
		for _n, a in f.surse:
			g = P.gazda(a)
			if g and g not in gazde:
				gazde.append(g)
		return ('surse', numeFeed(f), ', '.join(gazde), insigna, culoare, stareFeed(catalog, f))
	if fel == 'filtru':
		fila, aratate, total = extra
		text = textFiltru(obj, fila)
		if text:
			titlu, insigna, culoare = _t('Filtru: %s') % text, _t('Activ'), 'chihlimbar'
		else:
			titlu, insigna, culoare = _t('Filtru: toate extensiile'), None, None
		if fila in FILE_AMESTECATE:
			sub = _t('OK alege feedul sau felul extensiilor arătate.')
		else:
			sub = _t('OK alege feedul extensiilor arătate.')
		return ('liste', titlu, sub, insigna, culoare, _t('%d din %d') % (aratate, total))
	if fel == 'actualizeaza':
		return ('actualizari', _t('Actualizează tot'), _t('Toate extensiile cu o versiune nouă: %d') % extra, None, None, '')
	if fel == 'dinfisier':
		return ('fisier', _t(N_('Instalează fișiere .ipk')),
			_t('Fișiere .ipk de pe stick, disc, din /tmp sau din rețea'), None, None, '')
	if fel == 'pluginsurse':
		return ('surse', _t('Mai multe feeduri, automat'), _t('Un plugin din Monea Software le adaugă singur'), None, None, '')
	# adauga
	return ('surse', _t('Adaugă un feed'), _t('Adresa unui feed de pe internet'), None, None, '')


def detalii(catalog, fel, obj, extra):
	"""Details of the chosen row: {'icon', 'title', 'badge', 'color', 'labels', 'values', 'description', 'hint'}
	(hint states remote control keys). Network search row is made by each end."""
	if fel == 'pachet' and P.esteLimba(obj.nume):
		p = obj
		s, _adresa, _hds = sursaPachet(catalog, p)
		rand = [(_t('Versiune'), textVersiuni(p)), (_t('Mărime'), P.marime_text(p.marime or p.marime_instalat)),
			(_t('Feed'), s), (_t('Categoria'), _t('Limbi'))]
		if not p.nume.startswith('enigma2-hdsatelit-po-'):
			baza = re.split(r'-po(?:-|$)|-locale(?:-|$)|-meta-', p.nume, maxsplit=1)[0]
			rand.append((_t('Extensie'), P.nume_scurt(baza).replace('-', ' ')))
		rosu, verde = taste(catalog, fel, p, extra, [])
		ind = ([_t('OK actualizează')] if verde == 'Actualizează' else [_t('OK instalează')] if verde == 'Instalează' else [])
		if rosu:
			ind.append(_t('Roșu șterge'))
		return {'icoana': 'altele', 'titlu': titluPachet(p), 'insigna': descriereRand(catalog, fel, p, extra)[3],
			'culoare': 'bun' if p.instalat else 'eticheta', 'etichete': [a for a, b in rand if b],
			'valori': [b for a, b in rand if b], 'descriere': descrierePachet(p), 'indiciu': ' · '.join(ind)}
	d = {'icoana': None, 'titlu': '', 'insigna': '', 'culoare': 'eticheta', 'etichete': [], 'valori': [],
		'descriere': '', 'indiciu': ''}
	if fel == 'dosar':
		numar = _t('un pachet') if obj.numar == 1 else _t('%d pachete') % obj.numar
		d.update(icoana=icoanaDosar(obj.cheie), titlu=numeDosar(obj.cheie), insigna=numar,
			culoare='chihlimbar' if obj.cheie == DOSAR_ALTE else 'eticheta', descriere=descriereDosar(catalog, obj),
			indiciu=_t('OK închide dosarul') if obj.deschis else _t('OK deschide dosarul'))
		return d
	if fel == 'plugin':
		p = extra
		cat = p.categorie if p is not None else categoriePlugin(getattr(obj, 'path', ''))
		s, adresa, _hds = sursaPachet(catalog, p, getattr(obj, 'path', ''))
		d.update(icoana=P.ICOANE.get(cat, 'extensii'), titlu=obj.name or '', insigna=_t('Pe receptor'), culoare='bun')
		if p is not None and p.actualizare:
			d.update(insigna=_t('Actualizare disponibilă: %s') % p.versiune, culoare='chihlimbar')
		rand = [(_t('Versiune'), p.versiune_instalata if p is not None else ''),
			(_t('Ocupă'), P.marime_text(p.marime_instalat) if p is not None else ''),
			(_t('Feed'), s),
			(_t('Adresa'), P.gazda(adresa) if adresa and not _hds else ''),
			(_t('Locul'), _t(P.ETICHETE.get(cat, N_('Extensii'))))]
		locala = versiuneLocala(p, getattr(obj, 'path', None)) if fel == 'plugin' else versiuneLocala(p)
		if locala:
			rand.insert(1, (_t('Versiunea pluginului'), locala))
		d['etichete'] = [a for a, b in rand if b]
		d['valori'] = [b for a, b in rand if b]
		text = descrierePlugin(obj.description)
		package_text = descrierePlugin(p.descriere) if p is not None else ''
		if package_text and package_text != text:
			text = (text + '\n' + package_text).strip()
		# what does not work is seen first: last failed opening, a broken keymap (plugin opens further)
		motiv = motivDeschidere(obj)
		if motiv:
			d.update(insigna=motiv, culoare='rau')
		motivTaste = getattr(obj, 'motivTaste', None)
		if motivTaste is not None and motivTaste():
			text = (motivTaste() + '\n' + text).strip()
		d['descriere'] = text
		ind = [_t('OK deschide')]
		if p is not None and p.actualizare:
			ind.append(_t('Roșu actualizează'))
		elif p is not None and p.se_poate_sterge:
			ind.append(_t('Roșu șterge'))
		if areSursa(catalog, p):
			ind.append(_t('INFO descarcă sursa'))
		d['indiciu'] = ' · '.join(ind)
	elif fel == 'indisponibil':
		p = extra
		cat = p.categorie if p is not None else categoriePlugin(obj['path'])
		s = sursaPachet(catalog, p, obj['path'])[0]
		culoare = _insignaIndisponibil(obj)[1]
		d.update(icoana=P.ICOANE.get(cat, 'extensii'), titlu=titluPachet(p) if p is not None else obj['nume'], insigna=obj['motiv'], culoare=culoare)
		rand = [(_t('Versiune'), p.versiune_instalata if p is not None else ''),
			(_t('Feed'), s),
			(_t('Locul'), _t(P.ETICHETE.get(cat, N_('Extensii'))))]
		d['etichete'] = [a for a, b in rand if b]
		d['valori'] = [b for a, b in rand if b]
		d['descriere'] = chr(10).join(x for x in (obj['mesaj'], obj.get('sugestie')) if x)
		v = variantaDinFeed(catalog, obj, p)
		if v is not None:
			ind = [_t('OK reinstalează') if v.incomplet else _t('OK instalează')]
		else:
			ind = [_t('OK repornește interfața acum') if obj['fel'] == 'repornire' else _t('OK arată motivul')]
		if p is not None and p.se_poate_sterge:
			ind.append(_t('Roșu șterge'))
		d['indiciu'] = ' · '.join(ind)
	elif fel == 'pachet':
		p = obj
		s, adresa, hds = sursaPachet(catalog, p)
		if getattr(p, 'incomplet', False):
			d.update(insigna=_t('Instalare incompletă'), culoare='rau')
		elif p.actualizare:
			d.update(insigna=_t('Actualizare de la %s la %s') % (p.versiune_instalata, p.versiune), culoare='chihlimbar')
		elif p.instalat:
			d.update(insigna=_t('Instalat, versiunea %s') % p.versiune_instalata, culoare='bun')
		else:
			d.update(insigna=_t('Neinstalat'), culoare='eticheta')
		marime = P.marime_text(p.marime)
		ocupa = P.marime_text(p.marime_instalat)
		rand = [(_t('Versiune'), p.versiune or p.versiune_instalata),
			(_t('Mărime'), ', '.join(x for x in (marime, ocupa and _t('ocupă %s') % ocupa) if x)),
			(_t('Feed'), s),
			(_t('Adresa'), P.gazda(adresa) if adresa and not hds else ''),
			(_t('Categoria'), _t(P.ETICHETE.get(p.categorie, N_('Altele'))))]
		locala = versiuneLocala(p, getattr(obj, 'path', None)) if fel == 'plugin' else versiuneLocala(p)
		if locala:
			rand.insert(1, (_t('Versiunea pluginului'), locala))
		d['etichete'] = [a for a, b in rand if b]
		d['valori'] = [b for a, b in rand if b]
		text = descrierePachet(p)
		if dinFeedulExtern(catalog, p):
			text = (text + '\n' if text else '') + _t(NOTA_EXTERNE)
		elif not hds and p.sursa:
			text = (text + '\n' if text else '') + _t('Extensia vine dintr-un feed extern și nu este verificată de HD Satelit.')
		if p.python2 and p.instalat:
			# version from source is only for Python 2: not an update (0.6.8)
			text = (text + '\n' if text else '') + _t('Versiunea %s din feedul %s e făcută pentru Python 2 și nu se '
				'instalează.') % (p.versiune, s)
		d.update(icoana=P.ICOANE.get(p.categorie, 'altele'), titlu=titluPachet(p), descriere=text)
		if extra == 'repornire' or (not p.actualizare and pluginNeincarcat(p)):
			d.update(insigna=_t('Pornește după repornire'), culoare='chihlimbar',
				indiciu=_t('OK repornește interfața acum'))
		elif getattr(p, 'plugin_lipsa', False):
			d['indiciu'] = _t('OK reinstalează') if p.se_poate_instala else _t('OK alege fișierul .ipk')
		elif getattr(p, 'incomplet', False):
			d['indiciu'] = ' · '.join(([_t('OK instalează')] if p.se_poate_instala else []) +
				([_t('Roșu șterge')] if p.se_poate_sterge else []))
		elif p.actualizare:
			d['indiciu'] = _t('OK actualizează · Roșu șterge')
		elif p.instalat:
			# no row in plugin list: where it opens (menu entry, access modules screen)
			fara = deschidereFaraPlugin(catalog, p) if pluginPentru(pluginuriDeDeschis(_componenta(None)), p) is None else None
			nota = notaFaraPlugin(fara)
			if nota:
				d['descriere'] = (d['descriere'] + '\n' if d['descriere'] else '') + nota
			if fara is not None and fara['fel'] in ('meniu', 'acces'):
				ok = _t('OK deschide')
				if fara['fel'] == 'meniu' and not fara.get('drum'):
					# entry from main menu opens only from here: the row says what OK opens
					ok = '%s: %s' % (ok, fara['titlu'])
				d['indiciu'] = ' · '.join([ok] + ([_t('Roșu șterge')] if p.se_poate_sterge else []))
			else:
				d['indiciu'] = _t('Instalat și la zi · Roșu șterge') if p.se_poate_sterge else _t('Instalat și la zi')
		elif p.python2:
			d.update(insigna=_t(INSIGNA_PYTHON2), culoare='rau', descriere=descrierePython2(catalog, fel, obj, extra),
				indiciu=_indiciuPython2(catalog, fel, obj, extra))
		elif p.se_poate_instala:
			d['indiciu'] = _t('OK instalează')
		if areSursa(catalog, p):
			d['indiciu'] = ' · '.join(x for x in (d['indiciu'], _t('INFO descarcă sursa')) if x)
	elif fel == 'fisier':
		f = obj
		rand = [(_t('Extensie'), f.nume or _t('necunoscut')), (_t('Versiune'), f.versiune),
			(_t('Mărime'), P.marime_text(f.marime)),
			(_t('Fișierul'), f.cale_text)]
		d['etichete'] = [a for a, b in rand if b]
		d['valori'] = [b for a, b in rand if b]
		d.update(icoana='fisier', titlu=f.titlu, insigna=_t('%s, neverificat de HD Satelit') % _t(etichetaLoc(f.cale, f.retea)),
			culoare='chihlimbar', descriere=(f.rezumat + ('\n' + f.descriere if f.descriere else '')).strip())
		if not f.citit:
			# and an old .ipk (tar.gz) with large data before its control reaches here (reading stops at 16 MB)
			d.update(insigna=_t('Detaliile extensiei nu s-au putut citi'), culoare='rau',
				descriere=_t('Se poate încerca instalarea. Dacă fișierul este stricat, opkg îl refuză și nu se schimbă nimic.'))
		d['indiciu'] = _t('OK instalează fișierul')
		if getattr(f, 'python2', None):
			d.update(insigna=_t(INSIGNA_PYTHON2), culoare='rau', descriere=descrierePython2(catalog, fel, obj, extra),
				indiciu=_indiciuPython2(catalog, fel, obj, extra))
		if not f.utf8:
			d.update(insigna=_t('Numele fișierului nu se poate citi'), culoare='rau',
				indiciu=_t('Redenumește fișierul fără diacritice'),
				descriere=_t('Stick-ul a fost scris pe un sistem care păstrează literele altfel. Redenumește fișierul '
				'pe calculator, fără diacritice, apoi apasă albastru ca să cauți din nou.'))
	elif fel == 'sursa':
		nume, adresa = obj
		eticheta, _a, hds = sursa(catalog, nume)
		n = sum(1 for p in catalog._toate.values() if p.sursa == nume)
		fisier = catalog.configurare.fisier_sursa.get(nume, '')
		lista = varstaLista(catalog, nume)
		rand = [(_t('Nume'), nume), (_t('Adresa'), adresa), (_t('Extensii'), str(n) if lista else ''), (_t('Lista'), lista or _t('nedescărcată')),
			(_t('Fișierul'), fisier)]
		d['etichete'] = [a for a, b in rand if b]
		d['valori'] = [b for a, b in rand if b]
		if hds:
			d.update(insigna=_t('Feedul oficial HD Satelit'), culoare='bun',
				descriere=_t('Extensiile făcute și verificate de HD Satelit pentru acest receptor.'))
		else:
			d.update(insigna=_t('Feed extern, neverificat de HD Satelit'), culoare='chihlimbar',
				descriere=_t('Extensiile din acest feed nu sunt verificate de HD Satelit. Instalează doar ce cunoști.'))
		d.update(icoana='surse', titlu=eticheta if hds else nume)
		if catalog.configurare.e_a_utilizatorului(nume):
			d['indiciu'] = _t('Roșu șterge feedul · Albastru descarcă lista')
		else:
			d['indiciu'] = _t('Albastru descarcă lista')
	elif fel == 'feed':
		d.update(detaliiFeed(catalog, obj))
	elif fel == 'actualizeaza':
		d.update(icoana='actualizari', titlu=_t('Actualizează tot'), descriere=_t('Se instalează versiunea nouă pentru toate '
			'extensiile de mai jos.'), indiciu=_t('OK actualizează'))
	elif fel == 'dinfisier':
		d.update(icoana='fisier', titlu=_t(N_('Instalează fișiere .ipk')),
			descriere=_t('Instalezi un fișier .ipk de pe stick, de pe disc sau din memoria receptorului (/tmp). '
				'Pentru dosarele de rețea, alege Caută și în rețea.'), indiciu=_t('OK deschide'))
	elif fel == 'pluginsurse':
		d.update(icoana='surse', titlu=_t('Mai multe feeduri, automat'), descriere=_t('În feedul Monea Software există un plugin '
			'care adaugă singur mai multe feeduri. Îl găsești la Disponibile.'), indiciu=_t('OK îl arată'))
	elif fel == 'adauga':
		d.update(icoana='surse', titlu=_t('Adaugă un feed'), insigna=_t('Feed de pe internet'), culoare='eticheta',
			descriere=_t('Scrii un nume scurt și adresa feedului (începe cu http:// sau https://). Extensiile din el apar '
			'apoi la Disponibile, cu numele feedului. Nu sunt verificate de HD Satelit.'), indiciu=_t('OK adaugă'))
	elif fel == 'filtru':
		fila, aratate, total = extra
		activ = filtruActiv(obj, fila)
		rand = [(_t('Feedul'), numeFeedFiltru(obj.get('feed') or ''))]
		if fila in FILE_AMESTECATE:
			rand.append((_t('Felul'), numeFelFiltru(obj.get('fel') or '')))
		rand.append((_t('Arătate'), _t('%d din %d') % (aratate, total)))
		d['etichete'] = [a for a, b in rand]
		d['valori'] = [b for a, b in rand]
		d.update(icoana='liste', titlu=_t('Filtrul listei'), insigna=_t('Activ') if activ else _t('Toate extensiile'),
			culoare='chihlimbar' if activ else 'eticheta',
			descriere=_t('Arată numai extensiile dintr-un feed (HD Satelit, Monea Software, feedurile tale) sau de un anumit '
			'fel. Filtrul rămâne cât stai în Extensii și se aplică în toate filele cu extensii.'),
			indiciu=_t('OK alege · Roșu arată tot') if activ else _t('OK alege'))
	if fel in ('plugin', 'pachet'):
		p = _pachetRand(fel, obj, extra)
		d['descriere'] = cuFunctieInclusa(p, d['descriere'])
		if p is not None and p.nume == _ESTALKER:
			nota = _t('EStalker este o alternativă pentru portaluri IPTV Stalker cu adresă MAC.')
			d['descriere'] = (nota + '\n' + d['descriere']).strip()
	return d


def stareFeed(catalog, f):
	"""state of a feed in human terms, for its row: how many plugins it has, "No plugin yet" when its list
	is downloaded but empty (or has nothing to show on this receiver), "List not downloaded" only when
	no list of it exists and nothing was downloaded in this session"""
	nume = set(f.nume())
	n = sum(1 for p in catalog.pachete.values() if p.sursa in nume)
	if n:
		return _pluginuri(n)
	if any(x in catalog.surse_cu_lista for x in nume) or (STARE.get('descarcare') or {}).get('cand'):
		return _t('Niciun plugin deocamdată')
	return _t('Lista nedescărcată')


def _baza_si_arhitectura(adresa):
	a = (adresa or '').rstrip('/')
	if '/' not in a.split('://', 1)[-1]:
		return a, ''
	return a.rsplit('/', 1)


def detaliiFeed(catalog, f):
	"""details of a feed row: address (without architecture), architectures chosen by receiver, test channel
	(only a mention), plugins, list, files"""
	baze, arh, proba = [], [], []
	for _n, a in f.surse:
		b, x = _baza_si_arhitectura(a)
		tinta = proba if ('/proba/' in b + '/' or b.endswith('-proba')) else baze
		if b not in tinta:
			tinta.append(b)
		if x and x not in arh:
			arh.append(x)
	nume = set(f.nume())
	n = sum(1 for p in catalog.pachete.values() if p.sursa in nume)
	vechime = 0
	for x in nume:
		try:
			vechime = max(vechime, os.path.getmtime(os.path.join(catalog.configurare.lists_dir, x)))
		except (OSError, TypeError):
			pass
	fisiere = []
	for x in f.nume():
		b = os.path.basename(catalog.configurare.fisier_sursa.get(x, ''))
		if b and b not in fisiere:
			fisiere.append(b)
	rand = [(_t('Adresa'), b) for b in baze[:2]]
	rand += [(_t('Probă'), b) for b in proba[:1]]
	rand += [(_t('Arhitecturi'), ', '.join(arh)), (_t('Pluginuri'), str(n) if n else stareFeed(catalog, f)),
		(_t('Lista'), P.text_varsta(vechime) if vechime else _t('nedescărcată')), (_t('Fișierele'), ', '.join(fisiere))]
	d = {'icoana': 'surse', 'titlu': numeFeed(f), 'etichete': [a for a, b in rand if b], 'valori': [b for a, b in rand if b],
		'indiciu': _t('OK sau Albastru descarcă lista')}
	if f.id == FEED_HDS:
		d.update(insigna=_t('Feedul oficial HD Satelit'), culoare='bun',
			descriere=_t('Extensiile făcute și verificate de HD Satelit pentru acest receptor.') + ' ' +
			_t('Receptorul alege singur adresele potrivite pentru procesorul și modelul lui.'))
	else:
		d.update(insigna=_t('Feed întreținut de Monea Software'), culoare='bun', descriere=_t(TEXT_EXTERNE))
	return d


def areSursa(catalog, p):
	"""package has source archive next to it in feed ("Download source" button, blue key)"""
	return _S().adresa_arhivei(catalog, p) is not None


def pachetCuSursa(catalog, fel, obj, extra):
	"""row's package, when it has source archive (package and plugin rows), otherwise None"""
	p = obj if fel == 'pachet' else extra if fel == 'plugin' else None
	return p if p is not None and areSursa(catalog, p) else None


def taste(catalog, fel, obj, extra, pluginuri):
	"""(red, green): row actions, with TV key names ('' = nothing). Web page has same actions,
	as buttons. Network search row and Updates tab (green: Update all) are set by each end."""
	if fel == 'pachet' and P.esteLimba(obj.nume):
		return (N_('Șterge') if obj.se_poate_sterge else '', N_('Actualizează') if obj.actualizare else (
			N_('Instalează') if not obj.instalat and obj.se_poate_instala else ''))
	rosu = verde = ''
	if fel == 'plugin':
		verde = N_('Actualizează') if extra is not None and extra.actualizare else N_('Deschide')
		if extra is not None and extra.se_poate_sterge:
			rosu = N_('Șterge')
	elif fel == 'indisponibil':
		if obj['fel'] == 'repornire':
			verde = N_('Repornește interfața')
		elif extra is not None and extra.actualizare:
			verde = N_('Actualizează')
		if extra is not None and extra.se_poate_sterge:
			rosu = N_('Șterge')
		elif obj['fel'] == 'copie_dubla':
			# TEH0212A: copy without package put by a panel over a plugin that belongs to a package (Components/HdsPluginDublu)
			rosu = N_('Delete the copy')
	elif fel == 'pachet':
		if extra == 'repornire' or (not obj.actualizare and pluginNeincarcat(obj)):
			verde = N_('Repornește interfața')
		elif obj.actualizare:
			verde = N_('Actualizează')
		elif getattr(obj, 'plugin_lipsa', False) and not obj.se_poate_instala:
			verde = N_('Alege fișierul .ipk')
		elif not obj.instalat and obj.se_poate_instala:
			verde = N_('Instalează')
		elif obj.instalat and pluginPentru(pluginuri, obj) is not None:
			verde = N_('Deschide')
		elif obj.instalat and (deschidereFaraPlugin(catalog, obj, texte=False) or {}).get('fel') in ('meniu', 'acces'):
			# plugin entry from menu or access modules screen (tamiciav7, 14.11.2026)
			verde = N_('Deschide')
		elif python2Rand(fel, obj, extra) and inlocuitorRand(catalog, fel, obj, extra)[1] == 'instalabil':
			verde = BUTON_INLOCUITOR
		if obj.se_poate_sterge:
			rosu = N_('Șterge')
	elif fel == 'fisier':
		if python2Rand(fel, obj, extra):
			verde = BUTON_INLOCUITOR if inlocuitorRand(catalog, fel, obj, extra)[1] == 'instalabil' else ''
		else:
			verde = N_('Instalează') if obj.utf8 else ''
	elif fel == 'sursa':
		if catalog.configurare.e_a_utilizatorului(obj[0]):
			rosu = N_('Șterge feedul')
	elif fel == 'adauga':
		verde = N_('Adaugă')
	elif fel == 'actualizeaza':
		verde = N_('Actualizează tot')
	elif fel in ('dinfisier', 'pluginsurse'):
		verde = N_('Deschide')
	elif fel == 'filtru':
		verde = N_('Filtrează')
		if filtruActiv(obj, extra[0]):
			rosu = N_('Arată tot')
	return rosu, verde


def tastaAlbastra(catalog, fel, obj, extra):
	"""blue key name on row: "Download source" for a package with source archive, otherwise '' (each end puts
	its usual action: Download list, Search files)"""
	return N_('Descarcă sursa') if pachetCuSursa(catalog, fel, obj, extra) is not None else ''


def descarcareSursa(catalog, fel, obj, extra, **kw):
	"""(Download, None) started for the row package, or (None, reason)"""
	p = pachetCuSursa(catalog, fel, obj, extra)
	if p is None:
		return None, _t(_S().TEXT_NEGASIT)
	titlu = obj.name if fel == 'plugin' and getattr(obj, 'name', '') else titluPachet(p)
	return _S().noua(catalog, p, titlu, sursaPachet(catalog, p)[0], **kw)


# ---------------------------------------------------------------- packages only for Python 2 (0.6.8)
# Recognition is in Components/HdsPython2.py (via HdsPachete: Package.python2 by list, FisierIpk.python2
# by file). Here: texts (same on TV and web page), replacement from our feeds, and window layout. A package
# from a foreign source is downloaded first (opkg --download-only) and read before installation (Task).
INSIGNA_PYTHON2 = N_('Făcut pentru Python 2')
TITLU_PYTHON2 = N_('%s este făcut pentru Python 2')
# 0.7.5 (MA9, TODO 06.11 05:30, report 919342): a package with .so modules made only for another Python 3 does not install. Their
# loading is already stopped (Components/HdsAltPython.py, a06e48570, 693c5e6bf), but the installed plugin did not work and left
# foreign files; now the user finds out beforehand, from the From file tab and for foreign source packages (after download).
TITLU_ALT_PYTHON = N_('%s este făcut pentru alt Python')
TEXT_ALT_PYTHON = N_('%(nume)s nu se instalează: e făcut pentru Python %(alt)s, iar imaginea are Python %(acum)s. '
	'Cere autorului varianta pentru Python %(acum)s.')


def pythonAcum():
	import sys
	return '%d.%d' % tuple(sys.version_info[:2])


# 0.7.5 (CTU, TODO 15.11 07:08, Ustym 4K PRO report 340957): a package that would replace the Python packages the interface
# starts with (python3-attrs, twisted and their dependencies, Components/HdsPachetePornire.py) does not install: a foreign
# attrs stopped the interface at every boot, even in safe mode.
TITLU_PORNIRE = N_('%s ar opri pornirea interfeței')
TEXT_PORNIRE = N_('%(nume)s nu se instalează: ar înlocui %(pachet)s al imaginii (%(motiv)s), iar fără el interfața nu mai '
	'pornește. Pachetele Python ale imaginii vin numai din actualizările HD Satelit.')
MOTIVE_PORNIRE = {
	'nume': N_('versiunea %(versiune)s în locul celei din imagine, %(instalata)s'),
	'inlocuieste': N_('pachetul spune că îl înlocuiește'),
	'fisiere': N_('are fișierul lui %(fisier)s'),
}


def refuzPornire(cale, radacina='/'):
	"""None, or what would replace the package from the boot packages (HdsPachetePornire.verifica); an error stops nothing"""
	try:
		try:
			from Components import HdsPachetePornire
		except ImportError:  # probes on PC
			import HdsPachetePornire
		return HdsPachetePornire.verifica(cale, radacina)
	except Exception as e:
		_jurnal('pachetele pornirii: %s' % e)
		return None


def textPornire(nume, r):
	"""the refusal message for a package that would replace boot packages (same on TV and web page)"""
	motiv = _t(MOTIVE_PORNIRE.get(r.get('fel'), MOTIVE_PORNIRE['inlocuieste'])) % {
		'versiune': r.get('versiune') or '?', 'instalata': r.get('instalata') or '?', 'fisier': r.get('fisier') or ''}
	return _t(TEXT_PORNIRE) % {'nume': nume or r.get('pachet') or _t('Extensia'), 'pachet': r.get('inlocuit') or '?',
		'motiv': motiv}


def textAltPython(nume, alt):
	"""the refusal message for a package made for another Python 3 (same on TV and web page)"""
	return _t(TEXT_ALT_PYTHON) % {'nume': nume or _t('Extensia'), 'alt': alt, 'acum': pythonAcum()}


# 0.7.6 (MI3, TODO 15.11 01:12, FDS: Satelliweb ..._py3.13.ipk): Cython modules do not carry the .cpython-3X tag in the name and do
# not require libpython, so HdsPython2.alt_python does not see them, and the message came only at opening (HdsAltPython). However,
# the filename says which Python it is made for (_py3.13.ipk, -py3.12): with a .so module in the package and none for the
# image's Python, the same refusal as for alt_python, before any file is placed. A Python-only package (no .so) passes: it also
# works on another Python 3. Since 0.7.6 (MI5) the module without a tag is searched in the entire archive (HdsPython2,
# Verdict.so_fara), not just when it is the first ELF; a .abi3.so passes (works on any Python 3); what was not read to the end
# (truncated) stops nothing.
_PY3_IN_NUME = re.compile(r'(?<![a-z0-9])py(?:thon)?-?3\.([0-9]{1,2})(?![0-9])', re.I)


def altPythonNume(cale):
	""""3.13" when the filename says a different Python 3 than the image's, otherwise ''"""
	m = _PY3_IN_NUME.search(posixpath.basename(cale or ''))
	if not m:
		return ''
	alt = '3.%d' % int(m.group(1))
	return alt if alt != pythonAcum() else ''


def altPythonPachet(cale, v):
	"""alt_python by content (HdsPython2) and, for modules without a tag, by filename"""
	alt = P.H.alt_python(v)
	if alt or v is None or v.python2 or v.taiat or v.py_acum:
		return alt
	if not getattr(v, 'so_fara', ''):
		return ''
	return altPythonNume(cale)


TEXT_PYTHON2 = (N_('Extensia e făcută pentru imaginile vechi, cu Python 2.'),
	N_('Imaginea aceasta are Python 3, deci nu se instalează.'))
BUTON_INLOCUITOR = N_('Instalează înlocuitorul')
TEXT_VERIFICARE = N_('Se verifică extensia înainte de instalare.')
MOTIVE_PYTHON2 = {
	'dependinta': N_('cere %s'),
	'biblioteca': N_('e o bibliotecă Python 2'),
	'dosar': N_('are fișiere în dosarul Python 2'),
	'compilat': N_('are fișiere compilate pentru Python 2 (%s)'),
	'legat': N_('e legat de biblioteca Python 2 (%s)'),
	'sursa': N_('codul nu se compilează în Python 3 (%s)'),
	'module': N_('folosește module scoase din Python 3 (%s)'),
	'feed': N_('vine dintr-un feed al imaginilor cu Python 2 (%s)'),
}


def textPython2():
	"""short message, in the receiver's language: made for old images, with Python 2; here it is Python 3"""
	return ' '.join(_t(x) for x in TEXT_PYTHON2)


def textMotiv(motiv):
	"""the reason (code, detail) from Components/HdsPython2.py, in plain language; '' when there is none"""
	cod, detaliu = motiv or (None, '')
	t = MOTIVE_PYTHON2.get(cod)
	if not t:
		return ''
	t = _t(t)
	return t % P._curat(detaliu or '', 60) if '%s' in t else t


def dinFeedurileNoastre(catalog, p):
	"""the package comes from the HD Satelit feed or from the external plugin feed (Monea Software)"""
	return p is not None and bool(p.sursa) and \
		felFeed(catalog, p.sursa, catalog.configurare.adresa(p.sursa)) in (FEED_HDS, FEED_EXTERN)


def dinSursaStraina(catalog, p):
	"""the package comes from a source other than our feeds (added by the user or another): verified before installation"""
	return p is not None and bool(p.sursa) and not dinFeedurileNoastre(catalog, p)


def _feedScurt(catalog, p):
	return 'HD Satelit' if felFeed(catalog, p.sursa, catalog.configurare.adresa(p.sursa)) == FEED_HDS else 'Monea Software'


def inlocuitor(catalog, nume, dosare=()):
	"""(package, 'installable' | 'installed') of the substitute for Python 3 from our feeds, or (None, None). Candidates:
	Components/HdsPython2.candidati (same name, without the old suffix, tables made from data). Only when the
	package chosen by opkg for that name (the one in the catalog, the newest version) is indeed the one from our
	feeds and is not for Python 2: this way the button can never install the old package."""
	if catalog is None:
		return None, None
	for c in P.H.candidati(nume, dosare):
		p = catalog._toate.get(c)
		if p is None or p.python2 or not dinFeedurileNoastre(catalog, p) or not P.se_arata(p.nume):
			continue
		if p.instalat and not p.actualizare:
			return p, 'instalat'
		if p.se_poate_instala:
			return p, 'instalabil'
	return None, None


def notaInlocuitor(catalog, p, stare):
	if stare == 'instalabil':
		return _t('Pentru Python 3 există %s, în feedul %s.') % (numeCuVersiune(titluPachet(p), p.versiune), _feedScurt(catalog, p))
	if stare == 'instalat':
		return _t('%s, făcut pentru Python 3, este deja instalat.') % titluPachet(p)
	return ''


def planPython2(catalog, titlu, subtitlu, versiune, motiv, nume, dosare=(), icoana='altele'):
	"""Window for a Python 2-only package (instead of installation confirmation): why it does not install and, when
	it exists, the substitute for Python 3 with its button. No opkg starts (None arguments)."""
	inl, stare = inlocuitor(catalog, nume, dosare)
	rand = [(_t('Extensie'), nume or ''), (_t('Versiune'), versiune or ''), (_t('Motivul'), textMotiv(motiv))]
	return {'fel': 'python2', 'titlu': _t(TITLU_PYTHON2) % titlu, 'nume': titlu, 'subtitlu': textPython2(),
		'icoana': icoana, 'randuri': [r for r in rand if r[1]], 'nota': notaInlocuitor(catalog, inl, stare),
		'notaCuloare': 'bun', 'externe': [], 'buton': BUTON_INLOCUITOR if stare == 'instalabil' else None,
		'inlocuitor': inl.nume if stare == 'instalabil' else None, 'argumente': None, 'repornire': False,
		'pachete': [], 'tinte': []}


def python2Rand(fel, obj, extra=None):
	"""the reason (code, detail) when the row is an uninstalled package or a Python 2-only file, otherwise None"""
	if fel == 'pachet' and extra != 'repornire' and not obj.instalat:
		return obj.python2
	if fel == 'fisier':
		return getattr(obj, 'python2', None)
	return None


def inlocuitorRand(catalog, fel, obj, extra=None):
	"""(package, status) of the substitute for the row of a Python 2-only package or file, otherwise (None, None)"""
	if not python2Rand(fel, obj, extra):
		return None, None
	if fel == 'fisier':
		v = obj.verdict
		return inlocuitor(catalog, obj.nume, v.dosare if v is not None else ())
	return inlocuitor(catalog, obj.nume)


def _indiciuPython2(catalog, fel, obj, extra=None):
	if inlocuitorRand(catalog, fel, obj, extra)[1] == 'instalabil':
		return _t('OK arată de ce · Verde instalează înlocuitorul')
	return _t('OK arată de ce')


def descrierePython2(catalog, fel, obj, extra=None):
	"""the text of the details for a Python 2-only row: the message, the reason, the substitute"""
	parti = [textPython2()]
	m = textMotiv(python2Rand(fel, obj, extra))
	if m:
		parti.append('%s: %s' % (_t('Motivul'), m))
	inl, stare = inlocuitorRand(catalog, fel, obj, extra)
	nota = notaInlocuitor(catalog, inl, stare)
	if nota:
		parti.append(nota)
	return '\n'.join(parti)


def planPython2Pachet(catalog, p, motiv=None):
	return planPython2(catalog, titluPachet(p), descrierePachet(p, scurta=True), p.versiune, motiv or p.python2, p.nume, (),
		P.ICOANE.get(p.categorie, 'altele'))


def planPython2Fisier(catalog, f):
	v = f.verdict
	return planPython2(catalog, f.titlu, f.rezumat, f.versiune, f.python2, f.nume, v.dosare if v is not None else (),
		'fisier')


# 0.7.4 (decision 5 of the translator's batch): the old package requiring Python 2 packages (python-core, python-twisted-web ...)
# is installed with their Python 3 pairs, in a single command: opkg install --force-depends <pairs> <package>; the plugin then
# translates itself at the first load (Components/HdsPython2Traducere.py). Pairs are taken only if they are installed or if their
# newest version comes from our feeds (like in Components/HdsModuleLipsa.py: a foreign source cannot provide a "python3-x"). What
# has no pair does not stop the installation: it is stated on the "Python 2" row of the window (TV and web page, from the same plan);
# a module that is actually missing is brought at load time by HdsModuleLipsa. Without Python 2 dependencies: nothing changed.
TEXT_PERECHI = N_('se mai instalează %s, apoi se traduce singură')
TEXT_FARA_PERECHI = N_('se traduce singură la prima pornire')
TEXT_FARA_PERECHE = N_('fără pereche pentru Python 3: %s')
OPKG_INFO = '/var/lib/opkg/info'


def dependinteNeinstalate(nume, radacina='/'):
	"""PKG1412A: from the `nume` name (Depends of an .ipk), those not held by any installed package, not even via Provides
	(enigma2, python3 and other virtual ones), from the opkg status; [] on any read error"""
	try:
		conf = P.citeste_configurarea(radacina)
		are = set()
		for s in P.citeste_strofe(P._cale(radacina, conf.status_file)):
			if 'installed' not in s.get('status', '').split():
				continue
			are.add(s.get('package', ''))
			for parte in (s.get('provides') or '').split(','):
				n = parte.strip().split(' ', 1)[0].split('(', 1)[0].strip()
				if n:
					are.add(n)
	except Exception:
		return []
	return [n for n in nume if P.nume_valid(n) and n not in are]


def versiuneInstalata(nume, radacina='/'):
	"""PKG1412A: version of the installed `nume` package (Version field from OPKG_INFO/<name>.control), '' when not
	installed or unreadable"""
	if not P.nume_valid(nume or ''):
		return ''
	try:
		with open(P._cale(radacina, '%s/%s.control' % (OPKG_INFO, nume)), 'rb') as fis:
			for rand in fis.read(64 * 1024).decode('utf-8', 'replace').splitlines():
				if rand.lower().startswith('version:'):
					return rand.split(':', 1)[1].strip()
	except (OSError, IOError):
		pass
	return ''


def perechiPython3(catalog, dependinte, radacina='/'):
	"""(to install, unpaired) for Python 2 `dependinte` packages: python3 pairs not yet installed (from our
	feeds) and unpaired Python 2 names. Without a catalog, only installed packages are counted."""
	if not dependinte:
		return [], []
	instalate = getattr(catalog, 'python3_instalate', None) if catalog is not None else None
	lista = (getattr(catalog, 'python3', None) or {}) if catalog is not None else {}

	def eInstalat(n):
		if instalate is not None:
			return n in instalate
		return os.path.exists(P._cale(radacina, '%s/%s.control' % (OPKG_INFO, n)))

	def bune(n):
		if not P.nume_valid(n):
			return False
		if eInstalat(n):
			return True
		x = lista.get(n)
		return x is not None and felFeed(catalog, x[1], catalog.configurare.adresa(x[1])) in (FEED_HDS, FEED_EXTERN)
	alese, fara = P.H.perechi(dependinte, bune)
	return [n for n in alese if not eInstalat(n)], fara


def randPython2(perechi, fara):
	""""Python 2" row of the window: what else is being installed (and that the plugin is translating), what has no pair"""
	parti = [_t(TEXT_PERECHI) % ', '.join(perechi) if perechi else _t(TEXT_FARA_PERECHI)]
	if fara:
		# first: a foreign skin, without scrolling rows, shortens the value at the end
		parti.insert(0, _t(TEXT_FARA_PERECHE) % ', '.join(fara))
	return ('Python 2', '; '.join(parti))


def dependintePython2(pachete):
	"""Python 2 packages required by the given packages (Pachet.dependinte_py2 / FisierIpk.dependinte_py2), without repetitions"""
	rez = []
	for x in pachete:
		for d in getattr(x, 'dependinte_py2', None) or ():
			if d not in rez:
				rez.append(d)
	return rez


# ---------------------------------------------------------------- confirmation layouts

def motivOcupat(descarcare=None, program=None):
	"""None when opkg can start now, otherwise (message, color): a list download or another task in progress
	(from the TV or the page), or an image without opkg. `descarcare`: of the asking screen."""
	if descarcare is not None or descarcareInCurs():
		return _t('Așteaptă să se termine descărcarea listei.'), 'chihlimbar'
	if lucrareInCurs():
		return _t('Altă instalare rulează acum. Așteaptă să se termine.'), 'chihlimbar'
	if not (program or opkgProgram)():
		return _t('Instalarea extensiilor nu este disponibilă în această imagine.'), 'chihlimbar'
	return None


def titluri(catalog):
	"""package names -> titles in the list, so the installation log says DAB+ from satellite, not the package name"""
	return dict((n, titluPachet(p)) for n, p in catalog._toate.items())


def _nota(catalog, pachete, nota):
	return nota(pachete) if nota is not None else ''


# ---------------------------------------------------------------- image packages pulled by an extension (0.7.6, EXG)
# Why (NVK, 15.11.2026, Vu+ Solo 4K): ServiceApp requires "enigma2-hdsatelit (>= 0.7.5)". Updated from Extensions (or with
# "Update all"), opkg brought the 0.7.5 image program alone, without the theme, without the rest of the set, and without
# restarting the interface; the 0.7.4 interface left running over new files crashed (Navigator settings, KeyError
# 'agent_tv'). Now, before opkg, Extensions (TV and web page) read Depends with versions from opkg lists: if the extension (or
# a dependency that opkg would bring with it) requires a newer version of an image package currently installed
# (enigma2-hdsatelit, hdsatelit-*, any package put at build time) and the lists have it, nothing is installed in pieces:
# a single message and the button that opens Software Update (the whole set, with What's new and interface restart).
# When the installed version is new enough (the usual case), installation proceeds as before. Helps from 0.7.6 onwards (on
# 0.7.5 run old Extensions; there the block from the postinst of enigma2-hdsatelit defends).
TEXT_IMAGINE = N_('%s cere o versiune mai nouă a imaginii; o primești din Actualizare software.')
TEXT_IMAGINE_TOATE = N_('Celelalte extensii le actualizezi aici după aceea.')
BUTON_IMAGINE = N_('Actualizare software')
LEGATURA_IMAGINE = '/updates'
# index of opkg lists (name -> (version, Depends)), remembered as long as lists and status do not change
_INDEX_LISTE = {'semn': None, 'index': None}


def _A():
	"""Components/HdsActualizari (Depends with versions, installed packages), loaded at first use"""
	if 'A' not in _VECINI:
		_VECINI['A'] = _vecin('HdsActualizari')
	return _VECINI['A']


def _semnListe(radacina, conf):
	semn = []
	for cale in [P._cale(radacina, conf.status_file)] + [os.path.join(P._cale(radacina, conf.lists_dir), n)
			for n, _a in conf.surse]:
		try:
			s = os.stat(cale)
			semn.append((cale, s.st_mtime, s.st_size))
		except OSError:
			semn.append((cale, 0, 0))
	return (radacina, tuple(semn))


def indexListe(radacina, conf, hds=()):
	"""{name: (version, depends, version from HD Satelit feed or '')} with the newest version of each package from
	opkg lists, on receiver architectures (like opkg: an installation or update takes the newest version). `hds`:
	names of HD Satelit feed sources (from there Software Update takes the image set)."""
	semn = (_semnListe(radacina, conf), tuple(sorted(hds)))
	if _INDEX_LISTE['semn'] == semn and _INDEX_LISTE['index'] is not None:
		return _INDEX_LISTE['index']
	rez = {}
	dosar = P._cale(radacina, conf.lists_dir)
	for nume_sursa, _adresa in conf.surse:
		f = os.path.join(dosar, nume_sursa)
		if not os.path.isfile(f):
			continue
		din_hds = nume_sursa in hds
		for s in P.citeste_strofe(f):
			n = s.get('package', '')
			if not n or (conf.arhitecturi and s.get('architecture', '') not in conf.arhitecturi):
				continue
			v = s.get('version', '')
			vechi = rez.get(n) or ('', '', '')
			ver, dep, ver_hds = vechi
			if not ver or P.compara_versiuni(v, ver) > 0:
				ver, dep = v, s.get('depends', '')
			if din_hds and (not ver_hds or P.compara_versiuni(v, ver_hds) > 0):
				ver_hds = v
			rez[n] = (ver, dep, ver_hds)
	_INDEX_LISTE['semn'], _INDEX_LISTE['index'] = semn, rez
	return rez


def imagineTrasa(catalog, pachete, radacina=None, fisiere=()):
	"""[{'who': extension title, 'package': image package, 'from': installed version, 'to': the one in lists}]: image packages,
	currently installed, that opkg would update as dependencies of `pachete` extensions (Package from catalog). `fisiere`:
	FisierIpk from the From file tab (0.7.6, EX2); their Depends comes from the control file, not from lists.
	Empty list when it pulls nothing or cannot be read (installation proceeds as before, it does not stop)."""
	try:
		A = _A()
		rad = radacina or getattr(catalog, 'radacina', None) or '/'
		conf = getattr(catalog, 'configurare', None) or P.citeste_configurarea(rad)
		inst = A.instalate(rad, conf)
		din = I.pacheteImagine(rad)
		hds = set(x[0] for canal in A.surse_feed(rad, conf).values() for x in canal)
		index = indexListe(rad, conf, hds)
	except Exception as e:
		_jurnal('pachetele imaginii trase: %s' % e)
		return []

	def alImaginii(n):
		return n == A.PACHET_PRINCIPAL or n.startswith(A.PREFIX_IMAGINE) or n in din

	rez, vazute, coada = [], set(), []
	for p in pachete:
		vazute.add(p.nume)
		x = index.get(p.nume)
		if x is not None:
			coada.append((x[1], titluPachet(p)))
	for f in fisiere:
		if getattr(f, 'nume', ''):
			vazute.add(f.nume)
		coada.append((getattr(f, 'depinde_text', '') or '', f.titlu))
	while coada:
		depends, cine = coada.pop(0)
		for alternative in A._dependinte(depends):
			# a dependency that the installed version satisfies changes nothing (usual case)
			if any(n in inst and (not op or A._satisface(inst[n], op, v)) for n, op, v in alternative):
				continue
			for n, op, v in alternative:
				x = index.get(n)
				if x is None or (op and not A._satisface(x[0], op, v)):
					continue
				# only when the HD Satelit feed has the required version: then Software Update brings it, with the whole set
				if n in inst and alImaginii(n) and x[2] and (not op or A._satisface(x[2], op, v)) and 						not any(r['pachet'] == n for r in rez):
					rez.append({'cine': cine, 'pachet': n, 'de': inst[n], 'la': x[2]})
				# what opkg brings with the extension (new or updated) can also pull image packages
				if n not in vazute:
					vazute.add(n)
					coada.append((x[1], cine))
				break
	return rez


def imagineTrasaFisier(catalog, f):
	"""0.7.6 (EX2, TODO NEW EXG 15.11 10:33): like imagineTrasa, for an .ipk from the From file tab (TV and web): a file
	requesting a enigma2-hdsatelit (or other image package) newer than the installed one leads to Software update,
	it does not fetch the image program in pieces"""
	return imagineTrasa(catalog, (), fisiere=(f,))


class EroareImagine(tuple):
	"""Refusal of the plan when the extension pulls image packages: (message, color), like any plan refusal (other
	callers, e.g., Online radio or blind scan, show only the message, without opkg), plus `imagine`: {'pulled',
	'button', 'link'}, after which Extensions (TV and web page) place the button to Software update."""

	def __new__(cls, text, trase):
		e = tuple.__new__(cls, (text, 'chihlimbar'))
		e.imagine = {'trase': trase, 'buton': BUTON_IMAGINE, 'legatura': LEGATURA_IMAGINE}
		return e


def eroareImagine(trase, toate=False):
	"""The message (same on TV and web) and the button data towards Software Update; nothing to install"""
	text = _t(TEXT_IMAGINE) % trase[0]['cine']
	if toate:
		text += ' ' + _t(TEXT_IMAGINE_TOATE)
	_jurnal('trage pachetele imaginii: %s' % ', '.join('%s cere %s %s (acum %s)' % (x['cine'], x['pachet'], x['la'],
		x['de']) for x in trase))
	return EroareImagine(text, trase)


def dependinteCompat(catalog, pachete):
	"""Libraries needed even when the external package does not declare Depends; planning only, no installation."""
	if not any(p.nume == 'enigma2-plugin-subscription-tvhub' for p in pachete):
		return [], None
	# Libraries do not enter Catalog._all. We read local lists and opkg status, without download.
	rad = getattr(catalog, 'radacina', None) or '/'
	conf = catalog.configurare
	index, instalate, pe_stick = {}, {}, {}
	for sursa, _adresa in conf.surse:
		for s in P.citeste_strofe(os.path.join(P._cale(rad, conf.lists_dir), sursa)):
			n, v = s.get('package', ''), s.get('version', '')
			if not P.nume_valid(n) or not v or (conf.arhitecturi and s.get('architecture', '') not in conf.arhitecturi):
				continue
			if n not in index or P.compara_versiuni(v, index[n][0]['version']) > 0:
				index[n] = (s, sursa)
	for s in P.citeste_strofe(P._cale(rad, conf.status_file)):
		if 'installed' in s.get('status', '').split() and s.get('version'):
			instalate[s.get('package', '')] = s['version']
	try:
		S = _stickAplicatii()
		if S.gasesteStick(rad):
			pe_stick = S.instalate(rad)
			instalate.update(pe_stick)
	except Exception:
		pass
	if 'libcurl4' not in instalate and 'libcurl4' not in index:
		return [], (_t('TVHub are nevoie de libcurl4, dar biblioteca nu este instalată și lipsește din lista feedurilor. '
			'Descarcă din nou lista extensiilor și încearcă din nou.'), 'rau')
	A = _A()
	rez, vazute, coada = [], set(), ['libcurl4']
	while coada:
		n = coada.pop(0)
		if n in vazute:
			continue
		vazute.add(n)
		s, sursa = index.get(n, ({}, ''))
		p = P.Pachet(n)
		p.versiune_instalata = instalate.get(n, '')
		p.versiune = s.get('version', '')
		p.sursa, p.fisier = sursa, s.get('filename', '')
		p.marime, p.marime_instalat = P._int(s.get('size')), P._int(s.get('installed-size'))
		p.depinde = P._dependente(s.get('depends', ''))
		if n in pe_stick:
			p.destinatie = 'hdsstick'
		if n == 'libcurl4' and p.instalat:
			# Already present: we do not request a newer version just for TVHub installation.
			p.versiune = p.versiune_instalata
			rez.append(p)
			continue
		rez.append(p)
		for alternative in A._dependinte(s.get('depends', '')):
			if any(n in instalate and (not op or A._satisface(instalate[n], op, v)) for n, op, v in alternative):
				continue
			for dep, op, v in alternative:
				if dep in index and (not op or A._satisface(index[dep][0]['version'], op, v)):
					coada.append(dep)
					break
			# What is missing and in the lists will be reported by opkg; the library cannot be declared installed.
	return rez, None


def _tinteCompat(plan, pachete):
	"""The existing library is also verified, at the installed version, without unsolicited update."""
	vazute = {t['nume'] for t in plan['tinte']}
	for p in pachete:
		if p.nume not in vazute:
			t = _tinta(p)
			if p.instalat and not p.actualizare:
				t['la'] = p.versiune_instalata
				t['loc_pastrat'] = True
			plan['tinte'].append(t)
			vazute.add(p.nume)


def _planIPAudio(catalog, p):
	"""Exact identity, including the installed package that no longer has a source in the lists."""
	if p.nume != 'enigma2-plugin-extensions-ipaudiopro' or not (p.instalat or p.sursa == 'IPAudioPro (autor)'):
		return None
	from Components import HdsIPAudio
	arhitecturi = catalog.configurare.arhitecturi
	arh = [a for a in arhitecturi if a in HdsIPAudio.PACHETE]
	if not arh:
		return None, (_t('Pachetul IPAudioPro nu corespunde arhitecturii receptorului.'), 'rau')
	from copy import copy
	oficial = copy(p)
	oficial.arhitectura = max(arh, key=lambda a: arhitecturi[a])
	plan = HdsIPAudio.plan(oficial, _t)
	if p.instalat or getattr(p, 'plugin_lipsa', False):
		plan['buton'] = N_('Reinstalează')
		plan['titlu'] = _t('Reinstalezi %s?') % 'IPAudioPro'
	return plan, None


_VPN_DEP = frozenset(('iptables', 'iptables-modules', 'wgcf', 'wireguard-tools'))


def _cereFeedVpn(pachete):
	return any(_VPN_DEP.intersection(getattr(p, 'depinde', ()) or ()) for p in pachete)


def _pregatesteFeedVpn():
	try:
		from Components import HdsVpn
	except ImportError:
		import HdsVpn
	canal, baza, arh = HdsVpn.canalSiArhitecturi()
	if not baza:
		return False
	HdsVpn.pregatesteFeedExtensii(canal, baza, arh)
	return True


def planInstalare(catalog, p, argumente=None, nota=None):
	"""(plan, None) or (None, (message, color)). `argumente`: opkgArguments (the screen provides its function); `nota`:
	function of the end that writes the note from surseExterne()."""
	ipaudio = _planIPAudio(catalog, p)
	if ipaudio is not None:
		return ipaudio
	dep = catalog.dependente_de_instalat(p)
	compat, eroare = dependinteCompat(catalog, [p])
	if eroare:
		return None, eroare
	if p.nume == 'enigma2-plugin-extensions-ajpanel' and dinFeedulExtern(catalog, p):
		# The original IPK only recommends individual utilities. Use our native
		# bundle when available and leave installed or unavailable extras alone.
		tools = catalog._toate.get(p.nume + '-unelte')
		if tools and tools.se_poate_instala and not tools.instalat and dinFeedulExtern(catalog, tools):
			compat.append(tools)
		crypto = 'python3-cryptography'
		if crypto in catalog.python3 and crypto not in catalog.python3_instalate:
			lib = P.Pachet(crypto)
			lib.versiune, lib.sursa = catalog.python3[crypto]
			if dinFeedulExtern(catalog, lib) or sursaPachet(catalog, lib)[2]:
				compat.append(lib)
	noi = [d for d in compat if (not d.instalat or d.actualizare) and d.nume != p.nume]
	vazute = {p.nume} | {d.nume for d in dep}
	dep += [d for d in noi if d.nume not in vazute]
	# a Python 2-only package (or one that requires one): window with the reason and the substitute, without opkg (0.6.8)
	if p.python2:
		return planPython2Pachet(catalog, p), None
	for d in dep:
		if d.python2:
			return planPython2Pachet(catalog, p, (P.H.DEPENDINTA, d.nume)), None
	# 0.7.6 (EXG): an extension requiring a newer image version leads to Software Update (TODO 15.11 07:35)
	trase = imagineTrasa(catalog, [p] + noi)
	if trase:
		return None, eroareImagine(trase)
	py2 = dependintePython2([p] + dep)
	perechi, fara = perechiPython3(catalog, py2)
	optiuni = optiuniTema(p.nume, ('--force-depends',) if py2 else (), instalat=_temaInregistrata(catalog, p.nume))
	# A stale catalog can still mark a removed theme as incomplete. Only opkg status counts for themes.
	if getattr(p, 'incomplet', False) and not TS.eTema(p.nume):
		optiuni += ('--force-reinstall',)
	# LMB1312A: extension translation into the menu language comes by itself, without a row in Languages and without a step for the user
	trad = traduceriNoi(catalog, [p.nume] + [d.nume for d in dep])
	nume = list(dict.fromkeys((perechi if py2 else []) + [p.nume] + [d.nume for d in noi] + [n for n, _m in trad]))
	a = (argumente or opkgArguments)('install', nume, optiuni)
	if a is None:
		return None, (_t('Numele extensiei nu este valid. Nu se instalează.'), 'rau')
	total = p.marime + sum(d.marime for d in dep) + sum(m for _n, m in trad)
	s, _hds = randSursa(catalog, p)
	rand = [(_t('Versiune'), p.versiune), (_t('Mărime'), P.marime_text(total) or _t('necunoscută')), (_t('Feed'), s)]
	if dep:
		rand.append((_t('Se mai instalează'), ', '.join(d.titlu for d in dep[:3]) + (' ' + _t('și încă %d') % (len(dep) - 3) if len(dep) > 3 else '')))
	if py2:
		rand.append(randPython2(perechi, fara))
	plan = {'fel': 'instaleaza', 'titlu': _t('Instalezi %s?') % titluPachet(p), 'nume': titluPachet(p), 'subtitlu': descrierePachet(p, scurta=True),
		'icoana': P.ICOANE.get(p.categorie, 'altele'), 'randuri': rand, 'nota': _nota(catalog, [p] + dep, nota),
		'externe': surseExterne(catalog, [p] + dep), 'notaCuloare': culoareNota(catalog, [p] + dep),
		'buton': N_('Instalează'), 'argumente': a,
		'repornire': any(x.categorie not in FARA_REPORNIRE_INSTALARE for x in [p] + dep),
		'pachete': [p.nume], 'tinte': [_tinta(p)],
		# ASF0312A: the plan made from the catalog can be remade from the new list (Lucrare._planNou); hand-written plans cannot
		'din_catalog': True, 'feed_vpn': _cereFeedVpn([p] + dep)}
	if getattr(p, 'plugin_lipsa', False):
		plan.update(titlu=_t('Reinstalezi %s?') % titluPachet(p), buton=N_('Reinstalează'))
	_tinteCompat(plan, compat)
	_cuVerificare(catalog, plan, [p] + dep, 'install', nume, argumente, optiuni)
	if p.nume == 'hds-calibration-assets':
		from Components import HdsCalibrareMedia
		return HdsCalibrareMedia.placePlan(catalog, plan, [p] + dep)
	return cuLocStick(catalog, plan, [p] + dep)


def traduceriNoi(catalog, nume):
	"""LMB1312A (Eduard 13.12.2026 04:51): [(name, bytes)] uninstalled translations of `nume` packages (the extension and its dependencies),
	in the menu language, from the feed lists. They do not appear as languages in the Languages tab; they are installed with the extension."""
	try:
		rad = getattr(catalog, 'radacina', None) or '/'
		conf = catalog.configurare
		try:
			from Components import HdsLimbiFeed as LF
		except ImportError:
			import HdsLimbiFeed as LF
		cod = LF.cod(LF.activa() or LF.aleasa(rad))
		strofe = []
		dosar = P._cale(rad, conf.lists_dir)
		for sursa, _adresa in conf.surse:
			strofe += [s for s in P.citeste_strofe(os.path.join(dosar, sursa))
				if not conf.arhitecturi or s.get('architecture', '') in conf.arhitecturi]
		if not strofe:
			return []
		instalate = set()
		for s in P.citeste_strofe(P._cale(rad, conf.status_file)):
			st = s.get('status', '').split()
			if 'installed' in st and 'not-installed' not in st:
				instalate.add(s.get('package', ''))
		marimi, depinde = {}, {}
		for s in strofe:
			n = s.get('package', '')
			if n not in marimi:
				marimi[n] = P._int(s.get('size'))
				depinde[n] = [_numeDependinta(a) for d in s.get('depends', '').split(',') for a in d.split('|') if a.strip()]
		# the extension and everything it requires from the feed (and already installed libraries: libfontconfig1 -> libfontconfig-locale-de)
		toate, coada = [], list(nume)
		while coada:
			n = coada.pop(0)
			if n and n not in toate:
				toate.append(n)
				coada += depinde.get(n, [])
		return [(n, marimi.get(n, 0)) for n in P.traduceriPentru(strofe, toate, cod) if n not in instalate]
	except Exception as error:
		scrieJurnal('traducerile extensiei: %s' % type(error).__name__)
		return []


def _stickAplicatii():
	"""Load the storage policy lazily, including standalone PC tools."""
	try:
		from Components import HdsAplicatiiStick
	except ImportError:
		try:
			import HdsAplicatiiStick
		except ImportError:
			return _vecin('HdsAplicatiiStick')
	return HdsAplicatiiStick


# STK0512A: above so many MiB free after package and reserve (eMMC, root on stick) the space is not counted at all: the
# largest packages from the feed (E2iPlayer 47 MiB unpacked, with dependencies) fit anyway
LOC_FARA_SOCOTEALA_MIB = 512


def _numeDependinta(text):
	"""'python3-core (>= 3.14)' -> 'python3-core'"""
	return text.strip().split(' ', 1)[0].split('(', 1)[0].strip()


def dependinteNoi(catalog, nume, dimensiuni=None, locale=None):
	"""Return download bytes and new packages. For a transaction also size explicit
	upgrades/reinstalls, using local IPK metadata in preference to feed records."""
	rad = getattr(catalog, 'radacina', None) or '/'
	conf = catalog.configurare
	index, ofera = {}, {}
	dosar = P._cale(rad, conf.lists_dir)
	for sursa, _adresa in conf.surse:
		for s in P.citeste_strofe(os.path.join(dosar, sursa)):
			n = s.get('package', '')
			if not n or (conf.arhitecturi and s.get('architecture', '') not in conf.arhitecturi) or n in index:
				continue
			index[n] = (P._int(s.get('size')), P._int(s.get('installed-size')), s.get('depends', ''))
			for o in s.get('provides', '').split(','):
				if o.strip():
					ofera.setdefault(_numeDependinta(o), n)
	instalate = set()
	for s in P.citeste_strofe(P._cale(rad, conf.status_file)):
		st = s.get('status', '').split()
		if 'installed' in st and 'not-installed' not in st:
			instalate.add(s.get('package', ''))
			instalate.update(_numeDependinta(o) for o in s.get('provides', '').split(',') if o.strip())
	S = _stickAplicatii()
	try:
		if S.gasesteStick(rad):
			instalate.update(S.instalate(rad))
	except Exception:
		pass
	if locale:
		index.update(locale)
	if dimensiuni is not None:
		instalate.difference_update(nume)
	total, noi, vazute, coada = 0, [], set(), list(nume)
	while coada:
		n = coada.pop(0)
		if not n or n in vazute or n in instalate:
			continue
		vazute.add(n)
		if n not in index:
			# a virtual name (Provides) or something not in the lists (opkg says by itself what is missing)
			n = ofera.get(n, '')
			if not n or n in instalate or n in noi:
				continue
		if n in noi:
			continue
		marime, instalat, dep = index[n]
		if dimensiuni is not None:
			dimensiuni[n] = max(instalat, marime * S.FACTOR_DESFACUT, S.BLOC_MIN)
		noi.append(n)
		total += marime
		for d in dep.split(','):
			if not d.strip():
				continue
			alt = [_numeDependinta(x) for x in d.split('|') if x.strip()]
			if any(a in instalate for a in alt):
				continue
			coada.append(next((a for a in alt if a in index or a in ofera), alt[0] if alt else ''))
	return total, noi


def _locInstalare(radacina, plan, argumente=None):
	"""Check the internal reserve before refresh, then size the actual command
	on the worker, after refresh and before touching the installed manifests."""
	if plan.get('fel') not in ('instaleaza', 'actualizeaza', 'fisier'):
		return ''
	S = _stickAplicatii()
	rad = P._cale(radacina, '/')
	liber = S.liberMib(rad)
	if liber < 0:
		try:
			liber = shutil.disk_usage(rad).free // 1048576
		except OSError:
			return _t('Nu am putut verifica spațiul liber. Încearcă din nou.')
	if liber < S.REZERVA_MINIMA_MIB:
		return _t('Nu mai este loc în memoria receptorului.')
	if not argumente:
		return ''
	catalog = P.Catalog()
	catalog.radacina = radacina
	catalog.configurare = P.citeste_configurarea(radacina)
	nume, locale, dimensiuni = [], {}, {}
	for arg in argumente[1:]:
		if arg.startswith('/'):
			cale = P._cale(radacina, arg)
			s = P.citeste_control_ipk(cale)
			try:
				marime = os.path.getsize(cale)
			except OSError:
				marime = 0  # opkg reports an inaccessible file
			n = s.get('package') or arg
			locale[n] = (marime, P._int(s.get('installed-size')), s.get('depends', ''))
			nume.append(n)
		elif P.nume_valid(arg) and not arg.startswith('-'):
			nume.append(arg)
	dependinteNoi(catalog, nume, dimensiuni, locale)
	# opkg upgrades in place. Only new packages follow the command destination.
	stick = '--dest=hdsstick' in argumente
	destinatii = {t['nume']: t.get('destinatie') == 'hdsstick' for t in plan.get('tinte') or []}
	intern = extern = 0
	for n, marime in dimensiuni.items():
		if destinatii.get(n, stick):
			extern += marime
		else:
			intern += marime
	nevoie = (intern + 1048575) // 1048576 + S.REZERVA_MINIMA_MIB
	if liber < nevoie:
		return _t('Nu este suficient loc în memoria internă. Ai nevoie de %d MiB și ai %d MiB liberi.') % (nevoie, liber)
	if extern:
		punct = S.gasesteStick(radacina)
		nevoie = (extern + 1048575) // 1048576 + S.REZERVA_STICK_MIB
		if not punct or S.liberMib(P._cale(radacina, punct)) < nevoie:
			return _t('Nu este suficient loc pe stick. Eliberează spațiu și încearcă din nou.')
	return ''


def memorieOpkg(radacina='/'):
	"""Memory seen before installation on H7, without threshold or new refusal."""
	try:
		with open(P._cale(radacina, '/etc/hdsatelit-model')) as f:
			model = dict(r.strip().split('=', 1) for r in f.read(4096).splitlines() if '=' in r)
		if model.get('machinebuild', model.get('machine')) != 'zgemmah7':
			return None
		with open(P._cale(radacina, '/proc/meminfo')) as f:
			date = {}
			for rand in f.read(8192).splitlines():
				c = rand.split()
				if len(c) == 3 and c[0] in ('MemTotal:', 'MemAvailable:', 'MemFree:') and c[1].isdigit() and c[2] == 'kB':
					date[c[0][:-1]] = int(c[1])
		cheie = 'MemAvailable' if 'MemAvailable' in date else 'MemFree'
		if cheie not in date or not date.get('MemTotal'):
			return None
		eticheta = _t('RAM disponibilă') if cheie == 'MemAvailable' else _t('RAM liberă')
		return eticheta, '%d / %d MiB' % (date[cheie] // 1024, date['MemTotal'] // 1024)
	except (OSError, ValueError):
		return None


def cuLocStick(catalog, plan, pachete):
	"""STK0512A (Eduard 05.12.2026 08:47): location of the package and its new dependencies (HdsAplicatiiStick.planPachet). In internal
	memory when it fits, as before (the plan remains untouched); otherwise on the linked ext4 stick or on the first good stick:
	--dest=hdsstick, targets with their destination and the "Installation location" row in the confirmation window; with no location
	anywhere: (None, (message, 'bad')), without opkg. The stick is linked only after confirmation (Lucrare._instaleaza)."""
	rad = getattr(catalog, 'radacina', None) or '/'
	memorie = memorieOpkg(rad)
	if memorie is not None:
		plan.setdefault('randuri', []).append(memorie)
	try:
		S = _stickAplicatii()
		if any(S.pachetPeStickLipsa(x.nume, rad) for x in pachete[:1]):
			# it is already on the linked stick, which is not inserted: a second copy in internal memory would remain next to the one on the stick
			return None, (S.textPeStickLipsa(), 'rau')
		nevoie = S.nevoiePachete(pachete)
		liber = S.liberMib(P._cale(rad, '/'))
		if liber < 0 or liber >= nevoie // 1048576 + 1 + S.REZERVA_INTERN_MIB + LOC_FARA_SOCOTEALA_MIB:
			# plenty of space (eMMC, root on stick): without dependency counting, nothing changed
			return plan, None
		dimensiuni = {}
		_, noi = dependinteNoi(catalog, [x.nume for x in pachete], dimensiuni)
		nevoie = max(nevoie, sum(dimensiuni.values()))
		# drivers/firmware (files in /lib), access modules (start at the beginning and settings copy does not follow links)
		# and languages (HdsLimbaRestaurare searches for them in internal memory) remain internal as long as they fit
		loc = S.planPachet(nevoie, rad, liber_intern=liber,
			numai_intern=any(S.numaiIntern(n) or P.esteLimba(n) or P.esteTraducere(n) for n in noi + [x.nume for x in pachete]) or
				any(getattr(x, 'categorie', '') == 'acces' for x in pachete))
		if loc['unde'] == S.INTERN:
			return plan, None
		if loc['unde'] != S.STICK:
			_jurnal('locul instalarii: %s, trebuie %d MiB, intern %d MiB, stick %s' % (loc['unde'], loc['trebuie_mib'],
				loc['liber_intern_mib'], loc['punct'] or '-'))
			return None, (S.textNuIncapePachet(loc), 'rau')
		confirmat = S.locConfirmat(loc, nevoie, rad)
	except Exception as e:
		# INS2: an error reading the location does not stop installation in internal memory (previous behavior)
		_jurnal('locul instalarii nu s-a putut citi: %s' % type(e).__name__)
		return plan, None
	a = list(plan['argumente'])
	if '--dest=hdsstick' not in a:
		plan['argumente'] = a[:1] + ['--dest=hdsstick'] + a[1:]
	for t in plan.get('tinte') or []:
		if not t.get('loc_pastrat'):
			t['destinatie'] = S.DEST
	plan['loc_stick'] = confirmat
	plan['randuri'].append((_t('Locul instalării'), S.textLocPachet(loc)))
	return plan, None


def _temaInregistrata(catalog, nume):
	"""The catalog does not name a half-installed stanza as installed; opkg sees it though."""
	if not TS.eTema(nume):
		return False
	try:
		radacina = getattr(catalog, 'radacina', None) or '/'
		conf = getattr(catalog, 'configurare', None) or P.citeste_configurarea(radacina)
		stari = [s.get('status', '').split() for s in P.citeste_strofe(P._cale(radacina, conf.status_file))
			if s.get('package') == nume]
		return len(stari) == 1 and len(stari[0]) == 3 and stari[0][0] in ('install', 'hold') and \
			stari[0][-1] in ('installed', 'half-installed', 'half-configured', 'unpacked')
	except (OSError, ValueError):
		return False


def optiuniTema(nume, optiuni=(), actualizare=False, instalat=False):
	"""Opkg options of a skin (enigma2-plugin-skins-*), as in OE-Alliance images: --force-overwrite (the skin may bring
	a file the image has; HdsTemeSuprascrise copies it before and puts it back after skin deletion) and, when reinstalling
	an existing skin, --force-reinstall. Only for skins; the option
	applies to the entire command, so also to dependencies brought with the skin (e.g., OAWeather)."""
	if not TS.eTema(nume):
		return tuple(optiuni)
	return tuple(optiuni) + (TS.OPTIUNI_ACTUALIZARE if actualizare else
		TS.OPTIUNI_INSTALARE + (TS.OPTIUNI_REINSTALARE if instalat else ()))


def deVerificat(catalog, p):
	"""the package is downloaded and read before installation: it comes from a foreign source, it is an extension or a system plugin
	(Python code) and the list does not say what Python it is for (neither Depends, nor the feed of an image with Python 2)"""
	return dinSursaStraina(catalog, p) and p.categorie in P.H.FELURI_VERIFICATE and p.python2 is None


def _cuVerificare(catalog, plan, pachete, comanda, nume, argumente=None, optiuni=()):
	"""A package from a foreign source is downloaded first (opkg --download-only) and read from the opkg cache before installation
	(Task): after Depends, only a part of the packages for Python 2 is visible (measured: 34 from 69). `optiuni`:
	--force-depends for a package with Python 2 dependencies (without it, opkg downloads nothing: no one provides
	python-core). With --force-overwrite (a theme), the package is downloaded first from our feeds too: from it, we find which
	image files it overwrites, so they can be copied beforehand (HdsTemeSuprascrise)."""
	teme = '--force-overwrite' in optiuni
	if not teme and not any(deVerificat(catalog, x) for x in pachete):
		return
	v = (argumente or opkgArguments)(comanda, nume, ('--download-only',) + tuple(optiuni))
	if v is not None:
		plan['verifica'] = v
		if teme:
			plan['teme'] = True
		plan['catalog'] = catalog
		# filenames in lists: opkg 0.8.0 keeps the server date in cache, not the download one, and does not always
		# write the "Downloading" row (measured on the test receiver): this is how a package left in cache
		# is recognized
		plan['fisiere'] = [os.path.basename(x.fisier) for x in pachete if x.fisier]


def planActualizare(catalog, pachete, argumente=None, nota=None):
	"""(plan, None), (None, (message, color)) or (None, None) when there is nothing to update"""
	if len(pachete) == 1:
		ipaudio = _planIPAudio(catalog, pachete[0])
		if ipaudio is not None:
			return ipaudio
	elif any(p.nume == 'enigma2-plugin-extensions-ipaudiopro' and p.actualizare for p in pachete):
		return None, (_t('Instalează IPAudioPro separat, pentru verificarea componentelor și păstrarea setărilor.'), 'chihlimbar')
	pachete = [p for p in pachete if p.actualizare and P.nume_valid(p.nume)]
	if not pachete:
		return None, None
	compat, eroare = dependinteCompat(catalog, pachete)
	if eroare:
		return None, eroare
	cerute = {p.nume for p in pachete}
	noi = [d for d in compat if (not d.instalat or d.actualizare) and d.nume not in cerute]
	toate = pachete + noi
	# 0.7.6 (EXG): one of the extensions requires a newer image version: the whole plan leads to Software Update (a
	# message, a button); the others update here afterwards, when the image is up to date (TODO 15.11 07:35)
	trase = imagineTrasa(catalog, toate)
	if trase:
		return None, eroareImagine(trase, toate=len(pachete) > 1)
	# skins only: --force-overwrite, like during installation (a new version may bring a different image file); mixed with
	# other extensions ("Update all"): none, so the option doesn't reach them (an installed skin already keeps its files)
	optiuni = optiuniTema(pachete[0].nume, actualizare=True) if all(TS.eTema(p.nume) for p in pachete) else ()
	# STK0512A: packages from stick only: --dest=hdsstick, so that new dependencies of the new version also go to the stick
	# (opkg 0.10.0 libsolv puts the new version in the old destination, but a new dependency in the default destination,
	# i.e., internal memory). Mixed with packages from internal memory: none, each remains where it is.
	if all(getattr(p, 'destinatie', '') == 'hdsstick' for p in pachete):
		optiuni = tuple(optiuni) + ('--dest=hdsstick',)
	# upgrade does not install a new package. install also updates already installed required packages.
	comanda = 'install' if noi else 'upgrade'
	nume_opkg = [p.nume for p in toate]
	a = (argumente or opkgArguments)(comanda, nume_opkg, optiuni)
	if a is None:
		return None, (_t('Un nume de extensie nu este valid. Nu se actualizează.'), 'rau')
	total = sum(p.marime for p in toate)
	surse = []
	for p in pachete:
		s = sursaPachet(catalog, p)[0] if len(pachete) > 1 else randSursa(catalog, p)[0]
		if s not in surse:
			surse.append(s)
	if len(pachete) == 1:
		p = pachete[0]
		titlu, nume, sub, ic = (_t('Actualizezi %s?') % titluPachet(p), titluPachet(p), descrierePachet(p, scurta=True),
			P.ICOANE.get(p.categorie, 'altele'))
		rand = [(_t('Versiune'), _t('%s (acum %s)') % (p.versiune, p.versiune_instalata))]
	else:
		# "Update all": their list, each with the new version (at most three lines, then "and N more")
		titlu, nume, sub, ic = (_t('Actualizezi %d extensii?') % len(pachete),
			_t('%d extensii') % len(pachete), '', 'actualizari')
		lista = [numeCuVersiune(titluPachet(p), p.versiune) for p in pachete]
		if len(lista) > 3:
			lista = lista[:2] + [_t('și încă %d') % (len(lista) - 2)]
		rand = [(_t('Extensii') if k == 0 else '', x) for k, x in enumerate(lista)]
	rand += [(_t('Mărime'), P.marime_text(total) or _t('necunoscută')), (_t('Feed'), ', '.join(surse))]
	if noi:
		rand.append((_t('Se mai instalează'), ', '.join(p.titlu for p in noi)))
	plan = {'fel': 'actualizeaza', 'titlu': titlu, 'nume': nume, 'subtitlu': sub, 'icoana': ic, 'randuri': rand,
		'nota': _nota(catalog, toate, nota), 'externe': surseExterne(catalog, toate),
		'notaCuloare': culoareNota(catalog, toate), 'buton': N_('Actualizează'), 'argumente': a,
		'repornire': any(p.categorie not in FARA_REPORNIRE_SCHIMBARE for p in pachete),
		'textGata': _t('Gata. Extensiile sunt la zi.') if len(pachete) > 1 else None,
		'pachete': [p.nume for p in pachete], 'tinte': [_tinta(p) for p in pachete], 'din_catalog': True,
		'feed_vpn': _cereFeedVpn(toate)}
	# a new version from a foreign source is read beforehand (an update only for Python 2 would break the plugin)
	_tinteCompat(plan, compat)
	_cuVerificare(catalog, plan, toate, comanda, nume_opkg, argumente, optiuni)
	if compat:
		# opkg keeps the destination of updated packages; the new location concerns dependencies added now.
		for t in plan['tinte']:
			if t['nume'] in cerute:
				t['loc_pastrat'] = True
			elif '--dest=hdsstick' in optiuni and not t.get('loc_pastrat'):
				t['destinatie'] = 'hdsstick'
		return cuLocStick(catalog, plan, toate)
	return plan, None


def planStergere(catalog, p, argumente=None):
	try:
		from Components.HdsPluginPolicy import PROTECTED
	except ImportError:
		from HdsPluginPolicy import PROTECTED
	if p.nume in PROTECTED:
		return None, (_t('This component is required by the image and cannot be removed.'), 'rau')
	if P.limbaProtejata(p.nume):
		return None, (_t('Limba meniului nu se poate șterge.'), 'rau')
	optiuni = ('--autoremove',)
	if getattr(p, 'destinatie', '') == 'hdsstick':
		optiuni += ('--dest=hdsstick',)
	a = (argumente or opkgArguments)('remove', [p.nume], optiuni)
	if a is None:
		return None, (_t('Numele extensiei nu este valid. Nu se șterge.'), 'rau')
	s, _hds = randSursa(catalog, p)
	rand = [(_t('Versiune'), p.versiune_instalata)]
	# packages without Installed-Size in the opkg status: size from their files; without it, the line is missing
	marime = P.marime_text(p.marime_instalat or P.marime_din_fisiere(p.nume))
	if marime:
		rand.append((_t('Eliberează'), marime))
	rand.append((_t('Feed'), s))
	if _vecin('HdsExtensiiSetari').affected(getattr(catalog, 'radacina', None) or '/', p.nume):
		rand.append((_t('Buchete'), _t('Nu vor funcționa fără extensie.')))
		rand.append((_t('Setări'), _t('Se salvează automat pentru reinstalare.')))
	note = []
	if p.din_imagine:
		note.append(_t('Face parte din imagine.'))
	if p.disponibil:
		note.append(_t('O poți instala din nou oricând, din același feed.'))
	else:
		note.append(_t('Nu se află în niciun feed, deci nu se va mai putea instala din nou de aici.'))
	return {'fel': 'sterge', 'titlu': _t('Ștergi %s?') % titluPachet(p), 'nume': titluPachet(p), 'subtitlu': descrierePachet(p, scurta=True),
		'icoana': P.ICOANE.get(p.categorie, 'altele'), 'randuri': rand, 'nota': ' '.join(note), 'externe': [],
		'buton': N_('Șterge'), 'argumente': a, 'repornire': p.categorie not in FARA_REPORNIRE_SCHIMBARE,
		'implicitRenunta': True, 'pachete': [p.nume], 'tinte': [_tinta(p)]}, None


def _tinta(p):
	"""a plan package: name, title, version after (to) and before (from), if it is the access mode"""
	r = {'nume': p.nume, 'titlu': titluPachet(p), 'la': p.versiune or '', 'de': p.versiune_instalata or '',
		'acces': p.categorie == 'acces'}
	if getattr(p, 'destinatie', '') == 'hdsstick':
		r['destinatie'] = 'hdsstick'
	return r


def versiuneScurta(versiune):
	"""Version without the git part of the build, for the title at the end of the task, which has one line
	(2.4.1-git376+006598e-r1 -> 2.4.1); the full version stays in the line below the title and in the log."""
	return re.split(r'[-+~]git|\+', versiune or '', maxsplit=1)[0]


def numeCuVersiune(titlu, versiune):
	"""package name with version, for messages: "DAB+ from satellite 0.1.6"; when the version is already in the name
	("Alfa 2.26.09-11968"), only the name"""
	v = (versiune or '').split(':')[-1]
	baza = v.rsplit('-', 1)[0] if re.search(r'-r[0-9]', v) else v
	cifre = re.findall(r'[0-9]+', baza)
	titlu = titlu or ''
	if not cifre:
		return titlu
	if '.'.join(cifre[:2]) in titlu:
		return titlu
	return ('%s %s' % (titlu, baza)).strip()


def _verificaComponente(tinta, conf, radacina):
	"""An omitted renderer is invisible to opkg's file inventory check."""
	nume = tinta['nume']
	if not P.nume_valid(nume) or not nume.startswith('enigma2-plugin-'):
		return
	stick = tinta.get('destinatie') == 'hdsstick' or tinta.get('ajunsa_pe_stick')
	if stick:
		S = _stickAplicatii()
		dosar = os.path.join(S._dosarOpkg(radacina), 'info')
	else:
		dosar = P._cale(radacina, conf.info_dir)
	lista = P.randuri_lista(os.path.join(dosar, nume + '.list'))
	cai = []
	for rand in lista:
		if '.xml' in rand and '/Plugins/' in rand:
			cai.append('/' + (S.relDinLista(rand) or '') if stick else rand.split('\t', 1)[0].strip())
	if cai:
		lipsa = list(_vecin('HdsComponenteTema').lipsaDinExtensie(cai, radacina))
		if lipsa:
			scrieJurnal('%s: missing skin components: %s' % (nume, ', '.join(lipsa[:8])))


def _pluginFolders(target, root):
	"""Read only this package's inventory, before remove or after install."""
	name = target['nume']
	if not P.nume_valid(name) or not P.se_arata(name) or I.pachetProtejat(name):
		return {}
	stick = target.get('destinatie') == 'hdsstick' or target.get('ajunsa_pe_stick')
	if stick:
		S = _stickAplicatii()
		info = os.path.join(S._dosarOpkg(root), 'info')
		root = os.path.join(root, S.RADACINA)
	else:
		info = P._cale(root, P.citeste_configurarea(root).info_dir)
	folders = {}
	short = re.sub('[^a-z0-9]', '', P.nume_scurt(name).lower())
	for line in P._randuri(os.path.join(info, name + '.list')):
		path = '/' + (S.relDinLista(line) or '') if stick else line.split('\t', 1)[0].strip()
		match = re.fullmatch(r'(/usr/lib(?:64)?/enigma2/python/Plugins/((?:Extensions|SystemPlugins)/([^/]+)))/(.+)', path)
		if not match or '..' in path.split('/') or match[3] == '.' or '\\' in path or not path.isprintable():
			continue
		# A package may just add translations, web handlers or data to another plugin.
		key = re.sub('[^a-z0-9]', '', match[3].lower())
		if (key and key == short) or match[4] == 'plugin.xml' or P._FISIER_PLUGIN.match(path):
			folders[match[2]] = P._cale(root, match[1])
	return folders


def _pluginEntry(folder):
	# Match the package catalog and the cached bytecode accepted by PluginComponent.
	with os.scandir(folder) as entries:
		for entry in entries:
			if P._FISIER_PLUGIN.match(entry.path.replace(os.sep, '/')) and entry.is_file():
				return True
			if entry.name == '__pycache__' and entry.is_dir():
				with os.scandir(entry.path) as cache:
					if any(re.fullmatch(r'plugin\.cpython-3(?:11|12)(?:\.opt-[12])?\.pyc', f.name)
							and f.is_file() for f in cache):
						return True
	return False


def _pluginWarnings(targets, root, before=None):
	"""Check actual entries without importing plugins or removing user data."""
	warnings = []
	for target in targets:
		name = target['nume']
		try:
			folders = before.get(name, {}) if before is not None else _pluginFolders(target, root)
		except (OSError, ValueError):
			continue
		for label, folder in folders.items():
			try:
				if before is not None:
					with os.scandir(folder) as entries:
						if next(entries, None) is not None:
							warnings.append((name, label))
				elif not _pluginEntry(folder):
					warnings.append((name, label))
			except OSError:
				continue
	return warnings


def rezultatePachete(plan, radacina='/', goale=None, incomplete=None, semnNavigatorNou=False):
	"""Return completed and failed targets from the installed versions after opkg.
	Undo a provisional browser removal marker only if the package is still installed."""
	inst = {}
	try:
		conf = P.citeste_configurarea(radacina)
		cale = P._cale(radacina, conf.status_file)
		with open(cale, 'rb') as f:
			f.read(1)
		for s in P.citeste_strofe(cale):
			if not s.get('package') or not s.get('status'):
				return [], plan.get('tinte') or []
			st = s.get('status', '').split()
			# A package marked "install user installed" is still present after a failed removal.
			if (plan.get('fel') == 'sterge' and 'installed' in st) or (
					len(st) == 3 and st[0] in ('install', 'hold') and st[1:] == ['ok', 'installed']):
				inst[s.get('package', '')] = s.get('version', '')
	except Exception as e:
		_jurnal('starea pachetelor: %s' % e)
		return [], plan.get('tinte') or []
	pe_stick = {}
	S = None
	if any(t.get('destinatie') == 'hdsstick' for t in plan.get('tinte') or []):
		from Components import HdsAplicatiiStick as S
		if not S.gasesteStick(radacina):
			return [], plan.get('tinte') or []
		pe_stick = S.instalate(radacina)
	bune, rele = [], []
	alta = []
	for t in plan.get('tinte') or []:
		if plan.get('fel') == 'sterge':
			facut = t['nume'] not in (pe_stick if t.get('destinatie') == 'hdsstick' else inst)
			# Roll back only our own marker on confirmed refusal. An unreadable
			# status file or a missing stick is not proof the browser is installed.
			if semnNavigatorNou and not facut and t['nume'] == _politicaPluginuri().NAVIGATOR:
				pol = _politicaPluginuri()
				try:
					os.unlink(pol.path(radacina, pol.NAVIGATOR_REMOVED))
				except FileNotFoundError:
					pass
				except OSError as e:
					scrieJurnal('navigator marker rollback: %s' % e, True)
		else:
			stare_tinta = pe_stick if t.get('destinatie') == 'hdsstick' else inst
			facut = stare_tinta.get(t['nume']) == t['la'] if t['la'] else t['nume'] in stare_tinta
			if not facut and t.get('destinatie') != 'hdsstick':
				# STK0612A (AS543, 0.8.0: "code -1 (opkg: 0; unverified task)" for modules added from Extensions): opkg set the
				# target in a destination other than the root (the stick, when its file was the default destination); it is installed,
				# and Task links and moves it to internal memory (target['ajunsa_pe_stick'])
				if not alta:
					try:
						Sx = _stickAplicatii()
						alta.append(Sx.instalate(radacina) if Sx.gasesteStick(radacina) else {})
					except Exception:
						alta.append({})
				facut = alta[0].get(t['nume']) == t['la'] if t['la'] else t['nume'] in alta[0]
				if facut:
					t['ajunsa_pe_stick'] = True
		if facut and plan.get('fel') != 'sterge':
			try:
				_verificaComponente(t, conf, radacina)
			except Exception as e:
				_jurnal('skin component inventory: %s' % type(e).__name__)
			stick = bool(t.get('ajunsa_pe_stick') or t.get('destinatie') == 'hdsstick')
			if plan.get('inventar') and not stick:
				facut = _inventarPachet(radacina, conf, t['nume'], goale)
			elif goale is not None:
				facut = _inventarPachet(radacina, conf, t['nume'], goale, strict=False, stick=stick)
			if not facut and incomplete is not None:
				# Registered by opkg, but at least one declared file is missing.
				incomplete.append(t)
		(bune if facut else rele).append(t)
	if S is not None and plan.get('fel') == 'sterge' and bune:
		try:
			S.reconciliaza(radacina)
		except OSError as e:
			_jurnal('application links after remove: %s' % e)
			return [], plan.get('tinte') or []
	return bune, rele


# ---------------------------------------------------------------- summary of downloaded list

def instantaneu(catalog):
	"""{name: version} of packages in lists, before download (for "new" in summary)"""
	if catalog is None:
		return None
	return dict((n, p.versiune) for n, p in catalog.pachete.items() if p.versiune)


def rezumatListe(catalog, inainte=None, maxim=5):
	"""What the list contains after download, by lines, for each feed and single source: how many plugins and which ones
	(with version; at most `maximum`, then "and N more"), the new ones (which were not in the previous list) and those with
	an update. Same text on TV and web page."""
	randuri = [_t('Lista extensiilor s-a descărcat.')]
	grupe = [(numeFeed(f), set(f.nume())) for f in feeduri(catalog)] + [(n, {n}) for n, _a in surseSingure(catalog)]
	for nume_g, surse in grupe:
		pachete = sorted((p for p in catalog.pachete.values() if p.sursa in surse), key=lambda p: (titluPachet(p).lower(), p.nume))
		if not pachete:
			stare = _t('Niciun plugin deocamdată') if any(x in catalog.surse_cu_lista for x in surse) else \
				_t('lista nu s-a putut descărca')
			randuri.append('%s: %s' % (nume_g, stare))
			continue
		randuri.append('%s: %s' % (nume_g, _pluginuri(len(pachete))))
		for p in pachete[:maxim]:
			if p.actualizare:
				semn = _t('actualizare de la %s') % p.versiune_instalata
			elif inainte is not None and p.nume not in inainte:
				semn = _t('nou')
			elif p.instalat:
				semn = _t('instalat')
			else:
				semn = ''
			randuri.append('   %s%s' % (numeCuVersiune(titluPachet(p), p.versiune), ' (%s)' % semn if semn else ''))
		if len(pachete) > maxim:
			randuri.append('   ' + _t('și încă %d') % (len(pachete) - maxim))
	return '\n'.join(randuri)


def textDescarcare(catalog, stare, inainte=None):
	"""message at the end of the list download (requested by user): summary, or reason in plain language and, if at least
	one list could be downloaded, a summary of what is there"""
	stare = stare or {}
	if stare.get('cod') == 0:
		return rezumatListe(catalog, inainte)
	motiv = stare.get('motiv') or _t('Lista extensiilor nu s-a putut descărca.')
	if catalog.surse_cu_lista:
		return motiv + '\n' + rezumatListe(catalog, inainte).split('\n', 1)[-1]
	return motiv


_PLAN_FISIER = []


def planFisierPeFir(f, gata, argumente=None, catalog=None):
	"""Prepares a single file; the result and confirmation remain on the interface thread."""
	if _PLAN_FISIER:
		return None
	from copy import copy
	from Components.HdsImportSurse import Lucrare as Citire
	# Verification modifies the file's working memory, not the line still displayed.
	copie = copy(f)
	def terminat(rezultat, eroare):
		del _PLAN_FISIER[:]
		if eroare:
			rezultat = (None, (_t('Fișierul nu a putut fi verificat acum. Încearcă din nou după încheierea operațiilor în curs.'), 'rau'))
		gata(rezultat)
	lucrare = Citire(lambda: planFisier(copie, argumente, catalog), terminat)
	_PLAN_FISIER.append(lucrare)
	return lucrare


def planFisier(f, argumente=None, catalog=None):
	"""(plan, None) or (None, (message, color)). `catalog`: for the replacement of a Python 2-only file."""
	if not f.utf8:
		return None, (_t('Numele fișierului nu se poate citi pe receptor. Redenumește-l fără diacritice.'), 'rau')
	# Python 2-only file (0.6.8): usually already found on the search thread; otherwise read now
	verifica = getattr(f, 'verificaPython2', None)
	if verifica is not None:
		verifica(refa=True)
	if getattr(f, 'python2', None):
		return planPython2Fisier(catalog, f), None
	if f.nume == 'enigma2-plugin-subscription-tvhub' and catalog is None:
		catalog = incarcaCatalog()
	compat, eroare = dependinteCompat(catalog, [f])
	if eroare:
		return None, eroare
	noi = [p for p in compat if not p.instalat or p.actualizare]
	# 0.7.5: .so modules made only for another Python 3 (e.g., 3.7): not installed (TODO 06.11 05:30)
	alt = altPythonPachet(f.cale, getattr(f, 'verdict', None))
	if alt:
		return None, (textAltPython(f.titlu, alt), 'rau')
	# 0.7.5 (CTU): Python packages that the interface starts with are not replaced (TODO 15.11 07:08)
	r = refuzPornire(getattr(f, '_citire', None) or f.cale, getattr(catalog, 'radacina', None) or '/')
	if r:
		return None, (textPornire(f.titlu, r), 'rau')
	# 0.7.6 (EX2): a file that requires a newer image version leads to Software Update, like packages from the feed
	trase = imagineTrasaFisier(catalog, f)
	if trase:
		return None, eroareImagine(trase)
	if noi:
		trase = imagineTrasa(catalog, noi)
		if trase:
			return None, eroareImagine(trase)
	cale = P.fisier_ipk_permis(f.cale)
	# 0.7.4: an old file requesting Python 2 packages: with python3 pairs and --force-depends (see perechiPython3)
	py2 = dependintePython2([f])
	perechi, fara = perechiPython3(catalog, py2)
	tema = TS.eTema(f.nume)
	if tema and catalog is None:
		catalog = incarcaCatalog()
	temaInregistrata = _temaInregistrata(catalog, f.nume)
	optiuni = optiuniTema(f.nume, ('--force-depends',) if py2 else (), instalat=temaInregistrata)
	# opkg rejects a local IPK matching the installed version. A leftover .control
	# alone must not turn a first theme installation into a reinstall.
	radacina = getattr(catalog, 'radacina', None) or '/'
	reinstalare = (not tema or temaInregistrata) and bool(f.nume and f.versiune) and versiuneInstalata(f.nume, radacina) == f.versiune
	if reinstalare and '--force-reinstall' not in optiuni:
		optiuni = tuple(optiuni) + ('--force-reinstall',)
	if not cale:
		a = None
	else:
		nume = list(dict.fromkeys((perechi if py2 else []) + [cale] + [p.nume for p in noi]))
		a = (argumente or opkgArguments)('install', nume, optiuni)
	if a is None:
		return None, (_t('Fișierul nu se poate instala de aici (nu mai există sau nu e pe stick, disc sau rețea).'), 'rau')
	rand = [(_t('Extensie'), f.nume or _t('necunoscut')), (_t('Versiune'), f.versiune or _t('necunoscută')),
		(_t('Mărime'), P.marime_text(f.marime + sum(p.marime for p in noi))), (_t('Fișierul'), f.cale_text)]
	if noi:
		rand.append((_t('Se mai instalează'), ', '.join(p.titlu for p in noi)))
	if reinstalare:
		rand.append((_t('Instalat'), _t('Aceeași versiune; se instalează din nou.')))
	if py2:
		rand.append(randPython2(perechi, fara))
	plan = {'fel': 'fisier', 'titlu': _t('Instalezi %s?') % f.titlu, 'nume': f.titlu, 'subtitlu': f.rezumat,
		'icoana': 'fisier', 'randuri': [r for r in rand if r[1]],
		# first the phrase about verification: a long path (up to 255 characters) pushed it below the note margin;
		# path shortened in the middle, so the filename remains
		'nota': _t('Nu este verificată de HD Satelit. Extensie dintr-un fișier %s: %s') % (deUnde(f.cale, f.retea),
			P.scurt_mijloc(f.cale_text, 70)),
		'externe': [], 'buton': N_('Instalează'), 'argumente': a, 'repornire': True, 'pachete': [f.nume or f.cale],
		'cale_fisier': cale, 'teme': '--force-overwrite' in optiuni,
		'versiune_fisier': getattr(f, 'versiune_control', f.versiune),
		# PKG1412A: uninstalled file dependencies: opkg lists are downloaded again if they are over an hour old (Task)
		'dependinte_fisier': dependinteNeinstalate(getattr(f, 'depinde', None) or (), radacina),
		'tinte': [{'nume': f.nume, 'titlu': f.titlu, 'la': f.versiune or '', 'de': '', 'acces': False}]
			if P.nume_valid(f.nume or '') else []}
	# Keep all six detail rows available for package information.
	v = getattr(f, 'verdict', None)
	maxim = getattr(v, 'plugin_maxim', None)
	if maxim and not v.taiat and not v.py_acum:
		plan['avertisment_python'] = 'plugin.so: ' + _t('făcut pentru Python %s sau mai vechi, imaginea are Python %s') % (
			'%d.%d' % maxim, pythonAcum())
		plan['subtitlu'] = plan['avertisment_python']
	_tinteCompat(plan, compat)
	if compat:
		return cuLocStick(catalog, plan, [f] + noi)
	return plan, None


LISTE_VECHI_S = 3 * 24 * 3600


def listeLipsesc(radacina='/', acum=None, secunde=None):
	"""True when the opkg list folder exists, but no source list is downloaded or the newest one is over 3 days old (`secunde`,
	if given: PKG1412A, a file with uninstalled dependencies searches for them in lists at most LISTE_PROASPETE_S old); without
	the folder (probes, images without opkg) or on any error False, as before."""
	if secunde is None:
		secunde = LISTE_VECHI_S
	try:
		conf = P.citeste_configurarea(radacina)
		dosar = P._cale(radacina, conf.lists_dir)
		if not conf.surse or not os.path.isdir(dosar):
			return False
		timpuri = []
		for nume_sursa, _adresa in conf.surse:
			f = os.path.join(dosar, nume_sursa)
			if os.path.isfile(f):
				timpuri.append(os.path.getmtime(f))
		if not timpuri:
			return True
		return (time.time() if acum is None else acum) - max(timpuri) > secunde
	except Exception:
		return False


# ASF0312A (03.12.2026, Apps on SF8008, code 255): opkg requested the package from the old list (2026.12.01.4), and the server
# already had 2026.12.02.1 ("wget returned 8", 404, "Perhaps you need to run 'opkg update'?"). During installation and update
# from the feed, Task downloads the list again when it is older than LISTE_PROASPETE_S, and once after a 404 on an .ipk,
# then rebuilds the plan from the new list (targets with the new version) and tries once more.
LISTE_PROASPETE_S = 3600
TEXT_LISTE_VECHI = N_('Lista extensiilor e mai veche de o oră: o descarc din nou înainte de instalare...')
TEXT_LISTE_404 = N_('Pachetul nu mai era pe server, fiindcă lista extensiilor era veche. Am descărcat-o din nou și încerc încă o dată...')
TEXT_LISTE_A_DOUA = N_('Am descărcat din nou lista extensiilor și am încercat a doua oară, tot fără succes.')
TEXT_LISTE_NEDESCARCATE = N_('Lista extensiilor nu s-a putut descărca din nou.')
TEXT_LISTE_TOT_VECHE = N_('Am descărcat din nou lista extensiilor, dar ea cere tot versiunea care lipsește pe server.')
TEXT_LISTE_FARA_PACHET = N_('Extensia nu mai este în lista nouă a extensiilor.')


def listeVechiDe(radacina='/', secunde=LISTE_PROASPETE_S, acum=None):
	"""True when opkg source lists are downloaded, but the newest one is over `secunde`; without the folder, without any list
	(there it is listeLipsesc) or on any error False."""
	try:
		conf = P.citeste_configurarea(radacina)
		dosar = P._cale(radacina, conf.lists_dir)
		if not conf.surse or not os.path.isdir(dosar):
			return False
		timpuri = [os.path.getmtime(os.path.join(dosar, n)) for n, _a in conf.surse if os.path.isfile(os.path.join(dosar, n))]
		if not timpuri:
			return False
		return (time.time() if acum is None else acum) - max(timpuri) > secunde
	except Exception:
		return False


def pachetLipsaPeServer(linii):
	"""True when opkg did not find an .ipk from its list on the server (404: "wget returned 8" on an .ipk, no network errors, or
	"Perhaps you need to run 'opkg update'")."""
	t = '\n'.join(linii or ()).lower()
	try:
		if P._server_a_raspuns(t) == 'pachet':
			return True
	except Exception:
		pass
	return "perhaps you need to run 'opkg update'" in t and 'wget returned 8' in t


def biblioteciPentruFisier(cale):
	"""0.7.8: what is added from our feed before the .ipk `cale` file (Components/HdsBibliotecaLipsa.pachetePentruIpk: libraries in
	the map required by its programs, for the receiver processor, which are missing), {} on any error. On the task thread."""
	try:
		return _vecin('HdsBibliotecaLipsa').pachetePentruIpk(cale) or {}
	except Exception as e:
		_jurnal('bibliotecile fisierului: %s' % e)
		return {}


# 0.7.4: an .ipk put directly in /tmp (loaded from web page or copied by user) stays in RAM until full reboot (/tmp is tmpfs:
# interface restart does not delete it). After its successful installation from the From file tab, it is deleted. From
# stick, disk, network or other folders nothing is deleted: they are the user's files.
DOSARE_TMP = ('/tmp', '/var/volatile/tmp')


def stergeIpkDinTmp(cale, radacina='/'):
	"""Deletes the .ipk `cale` file (real path from P.fisier_ipk_permis) only when it sits directly in /tmp, is a
	regular file and not a link. True if it deleted it."""
	if not isinstance(cale, str) or not cale.lower().endswith('.ipk') or posixpath.dirname(cale) not in DOSARE_TMP:
		return False
	p = P._cale(radacina, cale)
	try:
		import stat
		s = os.lstat(p)
		if not stat.S_ISREG(s.st_mode):
			return False
		os.remove(p)
		return True
	except OSError:
		return False


# 0.7.4 (816 row, tester logs from 31.10): external extensions sometimes have scripts (preinst, postinst,
# prerm, postrm) written on Windows: with BOM before #!/bin/sh or with CRLF lines. The shell cannot start
# them ("#!/bin/sh: No such file or directory"), so extension configuration or removal fails. Before each
# opkg task, scripts in the opkg info folder that have BOM or CRLF are rewritten without them (same file mode,
# via .nou and rename); others are not touched. At most SCRIPT_MAXIM bytes per script.
SCRIPTURI_PACHET = ('.preinst', '.postinst', '.prerm', '.postrm')
SCRIPT_MAXIM = 256 * 1024
BOM = b'\xef\xbb\xbf'
# lines from the output of a task finished with code 0 that show the extension script did not do everything (an HTML page downloaded
# instead of the archive, a truncated archive, a command that does not exist on this image): the extension is put, but maybe it does
# not work, so the result no longer says "Finished without errors."
SEMNE_SCRIPT_RAU = ('invalid tar magic', 'truncated input file', 'not in gzip format', 'unexpected end of file',
	': command not found', 'syntax error')


# FRZ 0.7.7 (tester package 2445, Vu+ Uno 4K SE 0.7.6: interface thread 3,9 s in f.read <- reparaScripturiPachete <-
# _installs, before each opkg from Extensions): all package scripts (hundreds) were read every time. The stamp next to the info
# folder holds the folder time (mtime, changed only by adding, deleting or replacing a file) and the verification moment:
# with the folder unchanged, nothing is read; otherwise only scripts with ctime from the last verification onwards (ctime
# is set by the kernel on any write or move, it cannot be preserved from the package archive like mtime). Without a stamp
# (first task after update), all are read, as before.
STAMPILA_SCRIPTURI = '.hds-scripturi-verificate'


def _stampilaScripturi(dosar):
	return os.path.join(os.path.dirname(os.path.normpath(dosar)), STAMPILA_SCRIPTURI)


def _citesteStampila(cale):
	try:
		with open(cale) as f:
			parti = f.read().split()
		return int(parti[0]), int(parti[1])
	except (OSError, ValueError, IndexError):
		return None


def reparaScripturiPachete(radacina='/', dosar=None):
	"""Removes BOM and CRs from package scripts in the opkg info folder. Returns the repaired names."""
	if dosar is None:
		try:
			dosar = P._cale(radacina, P.citeste_configurarea(radacina).info_dir)
		except Exception:
			dosar = P._cale(radacina, P.DOSAR_INFO)
	stampila = _stampilaScripturi(dosar)
	try:
		mtime_dosar = os.stat(dosar).st_mtime_ns
	except OSError:
		return []
	vechi = _citesteStampila(stampila)
	if vechi is not None and vechi[0] == mtime_dosar:
		return []
	prag = vechi[1] if vechi is not None else None
	inceput = time.time_ns()
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return []
	reparate = []
	for n in nume:
		if not n.endswith(SCRIPTURI_PACHET):
			continue
		cale = os.path.join(dosar, n)
		try:
			st = os.lstat(cale)
			if prag is not None and st.st_ctime_ns < prag:
				continue
			if os.path.islink(cale) or st.st_size > SCRIPT_MAXIM:
				continue
			with open(cale, 'rb') as f:
				date = f.read()
			if not (date.startswith(BOM) or b'\r' in date):
				continue
			nou = date[len(BOM):] if date.startswith(BOM) else date
			nou = nou.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
			mod = os.stat(cale).st_mode & 0o7777
			with open(cale + '.nou', 'wb') as f:
				f.write(nou)
			os.chmod(cale + '.nou', mod)
			os.replace(cale + '.nou', cale)
			reparate.append(n)
		except OSError as e:
			_jurnal('scriptul %s: %s' % (n, e))
	try:
		# folder time after repairs (os.replace changes it) and moment before reading: what was written in the meantime is seen
		# next time on file
		# systems with second-based time (jffs2): a folder time from the last 2 s is not trusted, and the ctime threshold
		# drops by 2 s
		dupa = os.stat(dosar).st_mtime_ns
		if time.time_ns() - dupa < 2 * 10 ** 9:
			dupa = 0
		with open(stampila + '.nou', 'w') as f:
			f.write('%d %d\n' % (dupa, inceput - 2 * 10 ** 9))
		os.replace(stampila + '.nou', stampila)
	except OSError as e:
		_jurnal('stampila scripturilor: %s' % e)
	return reparate


def _reparaPrermDab(plan, radacina):
	"""opkg runs the installed prerm before it can replace it with the fixed one."""
	pachet = 'enigma2-plugin-extensions-dabterestru'
	if pachet not in (plan.get('pachete') or ()):
		return
	if any(t.get('nume') == pachet and t.get('destinatie') == 'hdsstick' for t in plan.get('tinte') or ()):
		dosar = os.path.join(_stickAplicatii()._dosarOpkg(radacina), 'info')
	else:
		dosar = P._cale(radacina, P.citeste_configurarea(radacina).info_dir)
	cale = os.path.join(dosar, pachet + '.prerm')
	try:
		st = os.lstat(cale)
	except FileNotFoundError:
		return
	if not stat.S_ISREG(st.st_mode) or st.st_size > SCRIPT_MAXIM:
		return
	with open(cale, 'rb') as f:
		date = f.read()
	# OE adds set -e. If the DAB process has already stopped, killall returns 1.
	stop = b'killall hds-dab-sdr 2>/dev/null'
	if [r.strip() for r in date.splitlines() if r.strip()] != [
			b'#!/bin/sh', b'set -e', b'[ -n "$D" ] && exit 0', stop, b'exit 0']:
		return
	fd, tmp = tempfile.mkstemp(dir=dosar, prefix='.dab-prerm-')
	try:
		with os.fdopen(fd, 'wb') as f:
			f.write(date.replace(stop, stop + b' || :'))
		os.chmod(tmp, st.st_mode & 0o777)
		os.replace(tmp, cale)
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


def eroareScriptPachet(linii):
	"""First line of output showing an extension script error (SEMNE_SCRIPT_RAU), shortened; '' if none."""
	for linie in linii or ():
		text = linie if isinstance(linie, str) else str(linie)
		mic = text.lower()
		if any(s in mic for s in SEMNE_SCRIPT_RAU) or mic.lstrip().startswith('﻿#!'):
			return P._curat(text.strip(), 160)
	return ''


# ---------------------------------------------------------------- opkg log and plugins

def scrieJurnal(linie, sincron=False):
	"""opkg output, full, for service and testers: JURNAL_OPKG, in the log folder on internal memory
	(remains after reboot), at most P.MARIME_JURNAL plus an old copy (.1); without following a symbolic link
	placed in the file's spot; the username and password from source addresses are not written (P.fara_parola).
	sync (fsync): only summary lines (start and end of task, warnings), so they remain after a hard reboot"""
	# After update, the new caller may encounter the old module already loaded.
	# It then uses its writer, without reimport and without losing the line.
	scriitor = getattr(P, 'scrie_jurnal_fundal', None) or P.scrie_jurnal_rotit
	scriitor(JURNAL_OPKG, '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'),
		P._curat(P.fara_parola(linie), 400)), P.MARIME_JURNAL, sincron)


def ceFaceOpkg(pid, proc='/proc'):
	"""JRZ0112C a0c56b53/b6911aec (Vu+ Duo 4K SE, 0.8.0): an installation stayed 94 s without any line from opkg and
	ended with code -1, and the log did not say who stopped it or what opkg was waiting for. Short text for log: status
	and wchan of opkg and its children (program name and, for an address, only host). Only /proc (RAM), at most 8
	children; "" when it cannot be found. Do not discard."""
	try:
		pid = int(pid)
	except (TypeError, ValueError):
		return ''
	if pid <= 0:
		return ''

	def citeste(cale, maxim=512):
		try:
			with open(cale, 'rb') as f:
				return f.read(maxim)
		except (IOError, OSError):
			return b''

	baza = os.path.join(proc, str(pid))
	stare = citeste(os.path.join(baza, 'stat')).decode('utf-8', 'replace')
	litera = stare.rsplit(')', 1)[-1].split()[:1]
	wchan = citeste(os.path.join(baza, 'wchan'), 64).decode('utf-8', 'replace').strip()
	parti = ['opkg stare=%s wchan=%s' % (litera[0] if litera else '?', re.sub(r'[^A-Za-z0-9_.]', '', wchan)[:40] or '?')]
	copii = citeste(os.path.join(baza, 'task', str(pid), 'children'), 256).decode('ascii', 'replace').split()
	for copil in copii[:8]:
		argv = [a.decode('utf-8', 'replace') for a in citeste(os.path.join(proc, copil, 'cmdline'), 2048).split(b'\0') if a]
		if not argv:
			continue
		nume = posixpath.basename(argv[0])[:24]
		gazde = []
		for a in argv[1:]:
			m = re.match(r'^[a-z][a-z0-9+.-]*://(?:[^@/]*@)?([^/:?#]+)', a, re.I)
			if m and m.group(1) not in gazde:
				gazde.append(m.group(1)[:64])
		parti.append('copil %s%s' % (nume, (' -> ' + ','.join(gazde[:2])) if gazde else ''))
	return '; '.join(parti)


def imagineSchimbata():
	"""The enigma2 program on disk is no longer the one running (Components/HdsPluginExtern.imagineSchimbataPeDisc); False when
	it cannot be determined"""
	try:
		try:
			from Components.HdsPluginExtern import imagineSchimbataPeDisc
		except ImportError:  # probes on PC
			from HdsPluginExtern import imagineSchimbataPeDisc
		return bool(imagineSchimbataPeDisc())
	except Exception as e:
		_jurnal('programul imaginii schimbat: %s' % e)
		return False


# 0.7.7 (UPD, support 683170, TODO 16.11 00:10): after an opkg that changed enigma2-hdsatelit, plugins are no longer
# re-read in the old process; interface restarts (on TV alone, after a few seconds; in the page, the button)
TEXT_IMAGINE_SCHIMBATA = N_('Programul imaginii s-a schimbat. Interfața trebuie repornită ca să-l folosească.')


def reincarcaPluginuri(plugins=None):
	"""after opkg: deleted plugins disappear immediately; new ones appear immediately only if they do not require restart
	(in this image, a new plugin without needsRestart=False appears after interface restart: plugins.restartRequired).
	0.7.7 (UPD): when opkg changed the image program (enigma2-hdsatelit) under the running interface, the list is no longer
	read: C++ plugins and new modules would crash in the old process; returns True (restart is required)."""
	if imagineSchimbata():
		scrieJurnal('programul imaginii (enigma2-hdsatelit) s-a schimbat pe disc sub interfata care ruleaza: pluginurile nu '
			'se recitesc, interfata trebuie repornita', True)
		# 0.7.8 (CM3): and when the user closes the screen before restart or works from the web page: restart required
		# as after an update (screen and page offer it, alone in standby, Components/HdsActualizari.py)
		try:
			try:
				from Components import HdsActualizari
			except ImportError:  # probes on PC
				import HdsActualizari
			HdsActualizari.cere_repornirea_imaginii('extensii')
		except Exception as e:
			_jurnal('repornirea ceruta: %s' % e)
		return True
	try:
		if plugins is None:
			from Components.PluginComponent import plugins
		from Tools.Directories import resolveFilename, SCOPE_PLUGINS
		import importlib
		importlib.invalidate_caches()
		plugins.readPluginList(resolveFilename(SCOPE_PLUGINS))
		try:
			from Components import HdsLocuriLista
			HdsLocuriLista.curataOrfane()
		except Exception as e:
			print("[HdsExtensiiLucru] locurile extensiilor: %s" % e)
	except Exception as e:
		_jurnal('reincarcarea pluginurilor: %s' % e)
	return bool(getattr(plugins, 'restartRequired', False))


# ---------------------------------------------------------------- list download (opkg update)

def pastreazaPanaLaSfarsit(ipkg):
	"""keeps the IpkgComponent of a download until it finishes (once)"""
	if ipkg in _descarcari:
		return

	def cand(eveniment, _parametru):
		if eveniment == IpkgComponent.EVENT_DONE:
			ipkg.removeCallback(cand)
			if ipkg in _descarcari:
				_descarcari.remove(ipkg)
	_descarcari.append(ipkg)
	ipkg.addCallback(cand)


def descarcareInCurs():
	return any(d.isRunning() for d in _descarcari)


def pazesteListeleHds():
	"""after opkg update, HD Satelit source lists that are not those from the last signed
	stare.json are deleted (Components/HdsActualizari.pazeste_listele), so that a package placed on our server by someone
	else is not seen and not installed from Extensions. 0.7.5 (FED): when the feed is republished during download, the
	previously signed copy is put in place of the new list (pastreazaListeleHds). Returns the names of the unsuitable lists
	(deleted and put back), for retry."""
	try:
		try:
			from Components.HdsActualizari import pazeste_listele, ULTIMA_PAZA
		except ImportError:
			from HdsActualizari import pazeste_listele, ULTIMA_PAZA
		sterse = pazeste_listele()
		puse = list(ULTIMA_PAZA.get('puse_la_loc') or [])
	except Exception as e:
		_jurnal('paza listelor HD Satelit: %s' % e)
		return []
	for nume in puse:
		scrieJurnal('lista %s pusa la loc (cea semnata de dinainte): lista noua nu e inca cea semnata de HD Satelit' % nume)
	for nume in sterse:
		scrieJurnal('lista %s stearsa: nu e cea semnata de HD Satelit' % nume)
	return list(sterse) + puse


def stareListe(radacina='/'):
	"""PLG1512A (15.12.2026, Eduard 11:29: plugin list in minutes): on the work thread at the end of opkg
	update, after list guarding: sha256 of each list (HdsPachete.amprente_liste), opkg file status sign (_sign) and
	the time of the newest list. None on any error: then the catalog is read again, as before."""
	try:
		c = P.Catalog()
		c.configurare = P.citeste_configurarea(radacina)
		dosar = P._cale(radacina, c.configurare.lists_dir)
		varsta = 0
		for sursa, _adresa in c.configurare.surse:
			try:
				varsta = max(varsta, int(os.path.getmtime(os.path.join(dosar, sursa))))
			except OSError:
				pass
		return {'amprente': P.amprente_liste(radacina, c.configurare), 'semn': _semn(c), 'varsta': varsta}
	except Exception as e:
		_jurnal('starea listelor dupa descarcare: %s' % e)
		return None


def _numeListe(semn):
	return [x[0] for x in (semn or ())[3:] if isinstance(x, tuple)]


def listeNeschimbate(catalog, semnVechi, dupa=None):
	"""PLG1512A: after an opkg update, list status (stareListe) when the catalog `catalog` (read with sign `semnVechi`)
	was read from the exact same lists, byte by byte, and the configuration (/etc/opkg) and package status (status) have
	not changed; then the catalog remains good and is not read a second time (on Zgemma H8.2H: 8-20 s). None in any
	other case (a new or guard-deleted list, another source, an installation, unknown status): the catalog is read again."""
	dupa = dupa if dupa is not None else STARE.get('dupa_descarcare')
	if catalog is None or not dupa or not semnVechi:
		return None
	vechi = getattr(catalog, 'amprente_liste', None)
	noi = dupa.get('amprente')
	if not vechi or not noi or vechi != noi or any(v is None for v in noi.values()):
		return None
	if set(noi) != set(getattr(catalog, 'surse_cu_lista', ()) or ()):
		return None
	semnNou = dupa.get('semn')
	if not semnNou or len(semnNou) < 3 or len(semnVechi) < 3 or tuple(semnNou[:2]) != tuple(semnVechi[:2]):
		return None
	if _numeListe(semnNou) != _numeListe(semnVechi):
		return None
	return dupa


def pastreazaListeleHds():
	"""right before opkg update: copy of HD Satelit lists (Components/HdsActualizari.pastreaza_listele)"""
	try:
		try:
			from Components import HdsActualizari as A
		except ImportError:
			import HdsActualizari as A
		return A.pastreaza_listele()
	except Exception as e:
		_jurnal('copia listelor HD Satelit: %s' % e)
		return []


def _textAsteptare():
	"""OPK1: the note shown while another opkg holds the lock (not kept with the result)"""
	try:
		try:
			from Components import HdsSurseOpkg as S
		except ImportError:
			import HdsSurseOpkg as S
		return S.text_nota(S.text_asteptare())
	except Exception:
		return None


def notaImagine(linie):
	"""OPK1: the text of a line the image added to the opkg output (HdsSurseOpkg.PREFIX_NOTA), else None"""
	if isinstance(linie, str) and linie.startswith(P.PREFIX_NOTA):
		return P._curat(linie[len(P.PREFIX_NOTA):], 300)
	return None


def noteSarite():
	"""OPK1: the dead foreign sources skipped by the last (or current) list download, as notes for the screen"""
	return [n for n in (STARE.get('note_descarcare') or []) if n != _textAsteptare()]


def pornesteDescarcarea(ipkg=None, inainte=None, rezerva=False, reincercare=False):
	"""opkg update. `ipkg`: screen's IpkgComponent, with its listener already set; otherwise a new one (page).
	The download is kept here until the end, so it is visible from both the TV and the page. At the end:
	STATE['download'] = {'code', 'reason', 'when', 'reserve'} and the page catalog is read again. `rezerva`: second
	download, from the external feed's reserve server (treciPeRezerva). `reincercare`: download started by
	reincearcaListele (unsuitable HD Satelit lists while the feed is republishing), which is not retried."""
	d = ipkg if ipkg is not None else IpkgComponent()
	linii = []
	STARE['ultima_descarcare'] = time.time()
	# web page: current download is from the external feed's reserve server
	STARE['rezerva_acum'] = rezerva
	if inainte is None:
		inainte = instantaneu(_CATALOG['catalog'])
	# OPK1: notes of the image during this download (a dead foreign source skipped, waiting for another opkg),
	# for the web page while it runs and with the result
	note = STARE['note_descarcare'] = []
	# PLG1512A: list status after download (stareListe, on the work thread at the end), for listeNeschimbate
	STARE['dupa_descarcare'] = None

	def eveniment(e, parametru):
		if e == IpkgComponent.EVENT_LINE:
			text = notaImagine(parametru)
			if text is not None:
				note.append(text)
			else:
				linii.append(parametru)
			scrieJurnal(parametru)
		elif e == IpkgComponent.EVENT_DONE:
			d.removeCallback(eveniment)
			STARE['descarcare'] = {'cod': parametru, 'motiv': '' if parametru == 0 else P.motiv_eroare(linii),
				'cand': time.time(), 'inainte': inainte, 'note': [n for n in note if n != _textAsteptare()],
				'rezerva': rezerva}
			# PLG1512A: lists came out byte by byte the same (feed did not change): page catalog remains, only
			# list time and file sign are taken again; otherwise it is read again, as before
			try:
				c = _CATALOG.get('catalog')
				dupa = listeNeschimbate(c, _CATALOG.get('semn'))
				if dupa is not None and not _CATALOG.get('vechi', True):
					_CATALOG['semn'] = dupa['semn']
					c.varsta_liste = dupa['varsta']
					# the remembered catalog (FIR1512A: catalogPublicat, for the next screen opening) is also good
					# for the generation of reads after this opkg update: nothing has changed
					if 'generatie' in _CATALOG:
						_CATALOG['generatie'] = P._generatie_strofe
				else:
					dupa = None
			except Exception as eroare:  # any unforeseen: as before, catalog is read again
				print('[HdsExtensii] listele de dupa descarcare: %r' % (eroare,))
				dupa = None
			if dupa is None:
				catalogVechi()
	d.addCallback(eveniment)
	pazite = {'gata': False, 'liste': []}
	def verificaListele():
		pazite['liste'] = pazesteListeleHds()
		pazite['gata'] = True
		# PLG1512A: after protection (which can delete or put back lists), on the same task thread; a mistake here does not
		# break the download (without status, catalog is read again, as before)
		try:
			STARE['dupa_descarcare'] = stareListe()
		except Exception as eroare:
			print('[HdsExtensii] starea listelor dupa descarcare: %r' % (eroare,))
	# Ipkg keeps the download busy and postpones all callbacks until protection finishes.
	# Test implementations that do not have this gate keep the synchronous order.
	pregateste = getattr(d, 'pregatesteFinalulInFundal', None)
	if pregateste is not None:
		pregateste(verificaListele)

	def paza(e, parametru):
		if e == IpkgComponent.EVENT_DONE:
			d.removeCallback(paza)
			liste = pazite['liste'] if pazite['gata'] else pazesteListeleHds()
			# PLG1512A: retry after 45 s is for the feed republished during a successful download; after a failed
			# download (no network: wget 4) it would keep opkg busy for another chain of attempts, in vain
			if liste and not reincercare and parametru == 0:
				reincearcaListele()
			if parametru != 0:
				treciPeRezerva(linii)
	# HD Satelit list protection before the screen listener (already set), which reads
	# the catalog right at EVENT_DONE: an unsigned list is never seen
	ascultatori = getattr(d, 'callbackList', None)
	if isinstance(ascultatori, list):
		ascultatori.insert(0, paza)
	else:
		d.addCallback(paza)
	pastreazaPanaLaSfarsit(d)
	pastreazaListeleHds()
	d.startCmd(IpkgComponent.CMD_UPDATE)
	return d


# 0.7.5 (FED, TODO 14.11 02:12): HD Satelit lists unsuitable after opkg update (the feed is republishing right then; the previously
# signed ones were put back or deleted): one more opkg update, only once, after so many ms, only if opkg is not already
# working. The server switches publication at once; after a few seconds the lists and stare.json are the same again.
INTARZIERE_REINCERCARE_LISTE_MS = 45000
FABRICA_CEAS = None     # eTimer; PC tests yield different results
_reincercareListe = {'ceas': None}


def reincearcaListele():
	"""schedules the retried download (pornesteDescarcarea(retry=True)); False when already scheduled or impossible
	(on PC without clock)"""
	if _reincercareListe['ceas'] is not None:
		return False
	fabrica = FABRICA_CEAS
	if fabrica is None:
		try:
			from enigma import eTimer as fabrica
		except ImportError:  # probes on PC
			return False

	def acum():
		_reincercareListe['ceas'] = None
		if descarcareInCurs() or lucrareInCurs() or rezervaAsteapta():
			return
		scrieJurnal('reincerc descarcarea listei pachetelor (feedul HD Satelit se republica)')
		pornesteDescarcarea(reincercare=True)
	ceas = fabrica()
	ceas.callback.append(acum)
	ceas.start(INTARZIERE_REINCERCARE_LISTE_MS, True)
	_reincercareListe['ceas'] = ceas
	return True


# external feed fallback (0.7.4): after switch, one more opkg update, started slightly later (listeners of failed download
# might start something right now) and only if opkg is not already running
INTARZIERE_REZERVA_MS = 2000
_rezerva = {'ceas': None, 'ascultatori': []}


def rezervaAsteapta():
	"""True while the download from the reserve server is scheduled (treciPeRezerva), but has not started yet"""
	return _rezerva['ceas'] is not None


def laRezerva(cb):
	"""Extensions screen, opened when moneasoftware.com went down: cb(d) receives download from fallback
	server (its IpkgComponent, to track it to the end, with message and catalog like its own download), or
	cb(None) if it did not start (another opkg job running). Only once."""
	if cb not in _rezerva['ascultatori']:
		_rezerva['ascultatori'].append(cb)


def scoateAscultatorRezerva(cb):
	if cb in _rezerva['ascultatori']:
		_rezerva['ascultatori'].remove(cb)


def _anuntaRezerva(d):
	ascultatori, _rezerva['ascultatori'] = _rezerva['ascultatori'], []
	for cb in ascultatori:
		try:
			cb(d)
		except Exception as e:
			_jurnal('ascultatorul rezervei: %s' % e)


def treciPeRezerva(linii):
	"""opkg update with error code: if the external feed list from moneasoftware.com has fallen, the source switches to reserve
	(Components/HdsPluginuriExterne.dupa_update) and the list is downloaded once more, from there. The user does nothing: Extensions
	rereads the catalog at the end of the download, and ModuleLipsa and DriverLipsa retry on their own."""
	try:
		if not _X().dupa_update(list(linii)):
			return False
	except Exception as e:
		_jurnal('rezerva feedului extern: %s' % e)
		return False
	scrieJurnal('moneasoftware.com nu raspunde: feedul pluginurilor externe trece pe serverul de rezerva')
	try:
		from enigma import eTimer
	except ImportError:  # probes on PC
		return True

	def acum():
		_rezerva['ceas'] = None
		if descarcareInCurs() or lucrareInCurs():
			_anuntaRezerva(None)
			return
		_anuntaRezerva(pornesteDescarcarea(rezerva=True))
	ceas = eTimer()
	ceas.callback.append(acum)
	ceas.start(INTARZIERE_REZERVA_MS, True)
	_rezerva['ceas'] = ceas
	return True


# ---------------------------------------------------------------- opkg task (install, update, delete)

def dosarPluginPachet(nume, radacina='/'):
	"""INS2 (0.8.0): plugin folder of an installed package, from info/<name>.list (single file, not catalog), for
	plugin.png in install and remove window; '' when package is not installed or has no plugin"""
	if not P.nume_valid(nume or ''):
		return ''
	try:
		dosar = P._cale(radacina, P.citeste_configurarea(radacina).info_dir)
		with open(os.path.join(dosar, nume + '.list'), 'r', encoding='utf-8', errors='replace') as f:
			for r in f:
				m = P._FISIER_PLUGIN.match(r.split('\t', 1)[0].strip().rstrip('/'))
				if m:
					return P._cale(radacina, m.group(1))
	except (OSError, ValueError):
		pass
	return ''


def lucrareInCurs():
	l = STARE['lucrare']
	return l is not None and l.faza == 'lucru'


class ProvenientaExtensii(object):
	"""Conservative evidence for extra executables and a durable removal safety copy."""
	DIRECTOARE = ('/usr/softcams', '/usr/bin', '/usr/sbin', '/bin', '/sbin', '/usr/local/bin', '/usr/local/sbin')
	SCRIPTURI_SERVICII = ('/etc/init.d/', '/etc/rc.d/', '/etc/rcS.d/', '/etc/rc0.d/', '/etc/rc1.d/',
		'/etc/rc2.d/', '/etc/rc3.d/', '/etc/rc4.d/', '/etc/rc5.d/', '/etc/rc6.d/', '/etc/network/if-up.d/',
		'/etc/network/if-down.d/', '/etc/network/if-pre-up.d/', '/etc/network/if-post-down.d/')

	def __init__(self, radacina, plan):
		self.radacina, self.plan = radacina, plan
		self.dosar = self.cale('/var/lib/hdsatelit/extensii')
		self.registru = os.path.join(self.dosar, 'executabile.json')
		self.copie = os.path.join(self.dosar, 'stergere')
		self.inainte = set()
		self.configurari = set()
		self.stergerePermisa = set()
		self._resurseModule = []
		self.posedateInainte = set()
		self.pachete = [t['nume'] for t in plan.get('tinte', ()) if P.nume_valid(t.get('nume', ''))]
		self.conf = P.citeste_configurarea(radacina)

	def cale(self, nume):
		if not isinstance(nume, str) or not nume.startswith('/') or '\\' in nume or '\x00' in nume or (
				posixpath.normpath(nume) != nume or nume == '/'):
			raise ValueError('invalid package path')
		cale = P._cale(self.radacina, nume)
		rac = self._real(self.radacina)
		# on receiver root is "/": any absolute path is inside, without realpath on every file (TMS1)
		if rac != '/' and os.path.commonpath((rac, self._real(os.path.dirname(cale)))) != rac:
			raise ValueError('path outside root')
		return cale

	def _real(self, cale):
		"""os.path.realpath, remembered while a pass through the package lists (_lists) lasts. TMS1 (24.11.2026,
		tamiciav7, SF8008 0.7.9: installing a small plugin from Extensions 53 s, opkg alone 1-2 s): _lists called realpath
		on the folder of each of the ~21.000 files of installed packages, ~20 s on a Octagon, once at preparation and
		once again at the end (three times at deletion). Folders repeat, and during a pass they do not change."""
		tinute = getattr(self, '_realeTinute', None)
		if tinute is None:
			return os.path.realpath(cale)
		r = tinute.get(cale)
		if r is None:
			r = tinute[cale] = os.path.realpath(cale)
		return r

	# OPK0: link targets that are not files to keep (kernel changes them itself)
	PSEUDO = ('/proc', '/sys', '/dev', '/run', '/tmp', '/var/volatile')
	# OPK0: archived copies after a check with changed files (kept/config-*): at most this many and this many bytes,
	# oldest are deleted (~65 MB ones from 0.7.7-0.7.9 go first)
	PASTRATE_MAXIM = 3
	PASTRATE_OCTETI = 20 * 1024 * 1024

	def _pseudo(self, nume):
		cale = self.cale(nume)
		rac = os.path.realpath(self.radacina)
		real = os.path.realpath(cale)
		if os.path.commonpath((rac, real)) == rac:
			real = '/' + os.path.relpath(real, rac).replace(os.sep, '/')
		return any(x == p or x.startswith(p + '/') for x in (nume, real) for p in self.PSEUDO)

	def curataPastrate(self, pastreaza=None):
		"""Deletes old archives from kept/: at most PASTRATE_MAXIM and at most PASTRATE_OCTETI (the newest ones) remain. keep:
		the name of the copy archived just now, which remains no matter how large it is. -> list of deleted ones."""
		pastrate = os.path.join(self.dosar, 'pastrate')
		try:
			nume = [n for n in os.listdir(pastrate) if n.startswith('config-')]
		except OSError:
			return []
		def marime(d):
			t = 0
			for baza, _dosare, fisiere in os.walk(d):
				for f in fisiere:
					try:
						t += os.lstat(os.path.join(baza, f)).st_size
					except OSError:
						pass
			return t
		arhive = []
		for n in nume:
			d = os.path.join(pastrate, n)
			try:
				arhive.append((os.lstat(d).st_mtime, n, marime(d)))
			except OSError:
				pass
		arhive.sort(reverse=True)
		sterse, total, pastrate_n = [], 0, 0
		for _t, n, m in arhive:
			# current copy remains; limit (number and bytes) is calculated only on kept ones
			if n != pastreaza and (pastrate_n >= self.PASTRATE_MAXIM or total + m > self.PASTRATE_OCTETI):
				shutil.rmtree(os.path.join(pastrate, n), ignore_errors=True)
				sterse.append(n)
			else:
				total += m
				pastrate_n += 1
		return sterse

	def _json(self, cale, implicit):
		try:
			with open(cale, 'r', encoding='utf-8') as f:
				return json.load(f)
		except FileNotFoundError:
			return implicit

	def _sincronizeaza(self, dosar):
		if hasattr(os, 'O_DIRECTORY'):
			d = os.open(dosar, os.O_RDONLY | os.O_DIRECTORY)
			try:
				os.fsync(d)
			finally:
				os.close(d)

	def _scrieJson(self, cale, date):
		os.makedirs(os.path.dirname(cale), mode=0o700, exist_ok=True)
		fd, tmp = tempfile.mkstemp(prefix='.extensii-', dir=os.path.dirname(cale))
		try:
			with os.fdopen(fd, 'w', encoding='utf-8') as f:
				json.dump(date, f, ensure_ascii=True)
				f.flush()
				os.fsync(f.fileno())
			os.replace(tmp, cale)
			self._sincronizeaza(os.path.dirname(cale))
		finally:
			if os.path.exists(tmp):
				os.unlink(tmp)

	def _fisiere(self, nume, configurari=False, vizitate=()):
		"""Include configuration link targets inside the root, rejecting unsafe links."""
		cale = self.cale(nume)
		real = os.path.realpath(cale)
		if configurari and os.path.islink(cale):
			if cale in vizitate or not (os.path.isfile(cale) or os.path.isdir(cale)):
				raise ValueError('configuration link missing or cyclic')
			if os.path.commonpath((os.path.realpath(self.radacina), real)) != os.path.realpath(self.radacina):
				raise ValueError('configuration link outside root')
			yield nume
			tinta = self._tintaLegatura(cale)
			if os.path.isdir(self.cale(tinta)) and not os.path.islink(self.cale(tinta)):
				yield tinta
			yield from self._fisiere(tinta, True, vizitate + (cale,))
			return
		if configurari and os.path.isdir(cale):
			if os.path.commonpath((os.path.realpath(self.radacina), real)) != os.path.realpath(self.radacina):
				raise ValueError('configuration link outside root')
			if real in vizitate:
				raise ValueError('configuration directory link cycle')
			vizitate = vizitate + (real,)
		if os.path.islink(cale) or not os.path.isdir(cale):
			if os.path.lexists(cale):
				yield nume
			return
		def eroare(e):
			raise e
		for baza, dosare, fisiere in os.walk(cale, followlinks=False, onerror=eroare):
			for n in dosare[:]:
				if os.path.islink(os.path.join(baza, n)):
					dosare.remove(n)
					fisiere.append(n)
			for n in fisiere:
				candidat = nume + '/' + os.path.relpath(os.path.join(baza, n), cale).replace(os.sep, '/')
				# OPK0: a broken link remains a simple name (kept as a link), does not stop copy
				if configurari and os.path.islink(self.cale(candidat)) and os.path.exists(self.cale(candidat)):
					yield from self._fisiere(candidat, True, vizitate)
				else:
					yield candidat

	def _tintaLegatura(self, cale):
		"""Return the direct target, keeping intermediate links in the safety inventory."""
		tinta = os.path.abspath(os.path.join(os.path.dirname(cale), os.readlink(cale)))
		if os.name == 'nt' and tinta.startswith('\\\\?\\'):
			tinta = tinta[4:]
		rac = os.path.realpath(self.radacina)
		if os.path.commonpath((rac, tinta)) != rac:
			raise ValueError('configuration link outside root')
		nume = '/' + os.path.relpath(tinta, rac).replace(os.sep, '/')
		if os.path.realpath(self.cale(nume)) != os.path.realpath(cale):
			raise ValueError('ambiguous configuration link target')
		return nume

	def _cuReale(self, functie, *arg, **kw):
		"""function(...) with realpath cached (_real) for its entire duration; a call inside another uses the same one."""
		vechi = getattr(self, '_realeTinute', None)
		self._realeTinute = {} if vechi is None else vechi
		if vechi is None:
			self._listeTinute = None
		try:
			return functie(*arg, **kw)
		finally:
			self._realeTinute = vechi
			if vechi is None:
				self._listeTinute = None

	def _liste(self, scripturi=True):
		return self._cuReale(self._listeCitite, scripturi)

	def _listeCitite(self, scripturi):
		# OPK1 (25.11.2026, Octagon SF8008, deletion from Extensions 70-85 s, opkg alone 1-2 s): almost all the time was here,
		# _key on each of the ~22.000 rows of the lists, twice at preparation and once at the end, on a thread that shares its
		# Python lock with the interface. The key is now counted once per folder (the realpath depends only on the folder, the
		# filename is added at the end, same result), and the read lists are kept as long as the pass lasts (_withReals):
		# the second call from preparation does not read them again.
		baza = getattr(self, '_listeTinute', None) if getattr(self, '_realeTinute', None) is not None else None
		if baza is None:
			baza = self._listeDeclarate()
			if getattr(self, '_realeTinute', None) is not None:
				self._listeTinute = baza
		if not scripturi:
			return baza
		proprietari = dict((k, set(v)) for k, v in baza.items())
		dosar = self.cale(self.conf.info_dir)
		for n in os.listdir(dosar) if os.path.isdir(dosar) else ():
			if n.endswith('.postinst') and P.nume_valid(n[:-9]):
				for _sursa, tinta in self._copieri(n[:-9]):
					proprietari.setdefault(self._cheie(tinta), set()).add(n[:-9])
		return proprietari

	def _listeDeclarate(self):
		"""{key: {packages}} from /var/lib/opkg/info/*.list (without scripts)."""
		proprietari = {}
		dosar = self.cale(self.conf.info_dir)
		if not os.path.isdir(dosar):
			return proprietari
		dosare = {}      # folder from list -> beginning of key (None: paths in it are not valid)
		for n in os.listdir(dosar):
			if not n.endswith('.list') or not P.nume_valid(n[:-5]):
				continue
			pachet = n[:-5]
			with open(os.path.join(dosar, n), 'r', encoding='utf-8', errors='replace') as f:
				for linie in f:
					cale = linie.strip()
					if not cale.startswith('/'):
						continue
					cale = posixpath.normpath(cale)
					d, _s, b = cale.rpartition('/')
					if not d or not b or '\\' in b or '\x00' in b:
						try:
							cheie = self._cheie(cale)
						except ValueError:
							continue
					else:
						if d not in dosare:
							try:
								k = self._cheie(cale)
								dosare[d] = k[:len(k) - len(b)]
							except ValueError:
								dosare[d] = None
						if dosare[d] is None:
							continue
						cheie = dosare[d] + b
					proprietari.setdefault(cheie, set()).add(pachet)
		return proprietari

	def _cheie(self, nume):
		cale = self.cale(nume)
		cale = os.path.join(self._real(os.path.dirname(cale)), os.path.basename(cale))
		rac = self._real(self.radacina)
		if rac == '/' and os.sep == '/':
			# same result as relpath relative to "/", without it (TMS1)
			return '/' + cale.lstrip('/')
		return '/' + os.path.relpath(cale, rac).replace(os.sep, '/')

	def _copieri(self, pachet):
		"""Only literal copy/install commands from package-owned payload are evidence.
		Downloads, archives, shell variables and arbitrary generated programs remain unknown.
		"""
		cale = self.cale(posixpath.join(self.conf.info_dir, pachet + '.postinst'))
		try:
			with open(cale, 'r', encoding='utf-8', errors='replace') as f:
				text = f.read(262145)
		except FileNotFoundError:
			return []
		if len(text) > 262144:
			return []
		rez = []
		strict, ultima = False, None
		for linie in text.splitlines():
			try:
				c = shlex.split(linie, comments=True)
			except ValueError:
				return []
			if not c:
				continue
			if c == ['set', '-e']:
				strict = True
				continue
			if c == ['exit', '0']:
				if not strict:
					return []
				break
			if any(re.search(r'[$`;&|<>*?{}\[\]\\\n]', x) for x in c):
				return []
			if len(c) >= 3 and c[:2] == ['mkdir', '-p'] and all(n.startswith('/') for n in c[2:]):
				ultima = 'mkdir'
				continue
			if len(c) < 3 or c[0] not in ('cp', '/bin/cp', 'install', '/usr/bin/install'):
				return []
			optiuni, sursa, tinta = c[1:-2], c[-2], c[-1]
			if optiuni not in ([], ['-f'], ['-m', '755'], ['-m', '0755']):
				return []
			if not any(tinta.startswith(d + '/') for d in self.DIRECTOARE):
				continue
			try:
				self.cale(sursa)
				self.cale(tinta)
				# Directory aliases cannot establish unique path ownership.
				if any(os.path.islink(self.cale('/' + '/'.join(tinta.split('/')[1:i])))
						for i in range(2, len(tinta.split('/')))):
					continue
			except ValueError:
				continue
			rez.append((sursa, tinta))
			ultima = 'copie'
		return rez if strict or (len(rez) == 1 and ultima == 'copie') else []

	def _semn(self, nume):
		cale = self.cale(nume)
		s = os.lstat(cale)
		if not stat.S_ISREG(s.st_mode) or not s.st_mode & 0o111 or s.st_nlink != 1:
			return None
		h = hashlib.sha256()
		def identitate(v):
			return (v.st_dev, v.st_ino, v.st_size, v.st_mtime_ns)
		flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
		with os.fdopen(os.open(cale, flags), 'rb') as f:
			if identitate(os.fstat(f.fileno())) != identitate(s):
				return None
			for b in iter(lambda: f.read(131072), b''):
				h.update(b)
			dupa = os.lstat(cale)
			if identitate(os.fstat(f.fileno())) != identitate(s) or identitate(dupa) != identitate(s) or (
					dupa.st_ctime_ns != s.st_ctime_ns or dupa.st_mode != s.st_mode):
				return None
		return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_mode, h.hexdigest()]

	def _instalate(self):
		cale = self.cale(self.conf.status_file)
		with open(cale, 'rb') as f:
			f.read(1)
		strofe = P.citeste_strofe(cale)
		if any(not s.get('package') or not s.get('status') for s in strofe):
			raise ValueError('unverifiable package status')
		return {s['package']: s.get('version', '') for s in strofe if s['status'].split()[-1:] == ['installed']}

	def _eligibil(self, pachet, nume, date, proprietari, registru):
		if nume in self.configurari:
			return False
		# owners None (INS2): lists of other packages are no longer read
		if proprietari is not None and proprietari.get(self._cheie(nume), set()) - {pachet}:
			return False
		if any(nume in r.get('fisiere', {}) for p, r in registru.items() if p != pachet):
			return False
		try:
			return self._semn(nume) == date and date is not None
		except (OSError, ValueError):
			return False

	def _stergeDovedit(self, nume, dovada):
		"""Check the atomically detached file, not a path another writer can replace."""
		cale = self.cale(nume)
		fd, tmp = tempfile.mkstemp(prefix='.extensii-', suffix='.exe', dir=os.path.dirname(cale))
		os.close(fd)
		mutat = False
		try:
			os.replace(cale, tmp)
			mutat = True
			n = '/' + os.path.relpath(tmp, os.path.realpath(self.radacina)).replace(os.sep, '/')
			semn = self._semn(n)
			# rename can change ctime; all other identity fields must still match.
			if semn and semn[:4] == dovada[:4] and semn[5:] == dovada[5:]:
				os.unlink(tmp)
				return
			# A raced replacement belongs to somebody else. Never unlink it.
			os.link(tmp, cale, follow_symlinks=False)
			os.unlink(tmp)
		except FileNotFoundError:
			if mutat:
				raise
		finally:
			if not mutat and os.path.exists(tmp):
				os.unlink(tmp)

	def _salveaza(self, nume, index):
		if nume in index:
			return
		cale = self.cale(nume)
		s = os.lstat(cale)
		if stat.S_ISDIR(s.st_mode):
			index[nume] = {'dosar': True, 'mod': stat.S_IMODE(s.st_mode), 'uid': s.st_uid, 'gid': s.st_gid,
				'parinte': self._real(os.path.dirname(cale))}
			return
		if not (stat.S_ISREG(s.st_mode) or stat.S_ISLNK(s.st_mode)):
			raise ValueError('unsupported configuration file')
		n = str(len(index))
		dest = os.path.join(self.copie, n)
		if stat.S_ISLNK(s.st_mode):
			os.symlink(os.readlink(cale), dest)
		else:
			flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
			with os.fdopen(os.open(cale, flags), 'rb') as src, open(dest, 'wb') as f:
				if os.fstat(src.fileno()).st_ino != s.st_ino:
					raise ValueError('configuration replaced during safety copy')
				shutil.copyfileobj(src, f, 131072)
				f.flush()
				# TMS1: no fsync on each of the ~1.800 files (11 s on SF8008); a single flush (os.sync) before
				# index.json maintains the same guarantee: the index does not exist before all copies are on disk.
				if not hasattr(os, 'sync'):
					os.fsync(f.fileno())
		if hasattr(os, 'chown'):
			os.chown(dest, s.st_uid, s.st_gid, follow_symlinks=False)
		if not stat.S_ISLNK(s.st_mode):
			# Owner first: on Linux chown clears setuid/setgid, so the mode is copied after it.
			shutil.copystat(cale, dest, follow_symlinks=False)
		dupa = os.lstat(cale)
		if (dupa.st_dev, dupa.st_ino, dupa.st_size, dupa.st_mtime_ns, dupa.st_ctime_ns, dupa.st_mode) != (
				s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_mode):
			raise ValueError('configuration changed during safety copy')
		index[nume] = {'copie': n, 'parinte': self._real(os.path.dirname(cale))}
		# OPK0: target is cached only for a link that has a real target (not a missing one or from /proc)
		if stat.S_ISLNK(s.st_mode) and nume in self.configurari and os.path.exists(cale) and not self._pseudo(nume):
			index[nume]['tinta'] = self._tintaLegatura(cale)
			index[nume]['real'] = os.path.realpath(cale)
			index[nume]['director'] = os.path.isdir(cale)

	def _verificaLegaturi(self, index, conflicte=()):
		"""Require both the original link and its inventoried target before disposal."""
		for nume, date in index.items():
			if 'tinta' not in date or nume in conflicte:
				continue
			cale = self.cale(nume)
			tinta = self.cale(date['tinta'])
			sursa = os.path.join(self.copie, date['copie'])
			if (date['tinta'] not in index or not os.path.islink(cale) or
					os.readlink(cale) != os.readlink(sursa) or self._tintaLegatura(cale) != date['tinta'] or
					os.path.realpath(cale) != date['real'] or not (
					os.path.isdir(tinta) if date['director'] else os.path.isfile(tinta))):
				raise ValueError('configuration link target not recovered; safety copy retained')

	def _refa(self):
		index = self._json(os.path.join(self.copie, 'index.json'), None)
		if index is None:
			return True
		conflicte = {}
		for nume, date in index.items():
			if date.get('dosar'):
				cale = self.cale(nume)
				if os.path.islink(cale) or os.path.realpath(os.path.dirname(cale)) != date['parinte']:
					raise ValueError('configuration directory replaced by a link')
				try:
					os.mkdir(cale, date['mod'])
				except FileExistsError:
					if os.path.islink(cale) or not os.path.isdir(cale):
						raise ValueError('configuration directory replaced')
				else:
					if hasattr(os, 'O_DIRECTORY'):
						fd = os.open(cale, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
						try:
							os.fchown(fd, date['uid'], date['gid'])
							os.fchmod(fd, date['mod'])
						finally:
							os.close(fd)
				continue
			n = date['copie']
			if not isinstance(n, str) or not n.isdigit():
				raise ValueError('invalid safety copy')
			cale, sursa = self.cale(nume), os.path.join(self.copie, n)
			if os.path.realpath(os.path.dirname(cale)) != date['parinte']:
				raise ValueError('configuration parent replaced by a link')
			os.makedirs(os.path.dirname(cale), exist_ok=True)
			# Revalidate parents after mkdir; never write through a changed directory link.
			cale = self.cale(nume)
			if os.path.islink(sursa):
				identic = os.path.islink(cale) and os.readlink(cale) == os.readlink(sursa)
			else:
				identic = os.path.isfile(cale) and not os.path.islink(cale)
				if identic:
					flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
					with os.fdopen(os.open(cale, flags), 'rb') as a, open(sursa, 'rb') as b:
						while True:
							x, y = a.read(131072), b.read(131072)
							if x != y:
								identic = False
								break
							if not x:
								break
				if identic:
					a, b = os.stat(cale), os.stat(sursa)
					identic = (a.st_mode, a.st_uid, a.st_gid, a.st_mtime_ns) == (b.st_mode, b.st_uid, b.st_gid, b.st_mtime_ns)
			if identic:
				continue
			if os.path.lexists(cale):
				# The live version wins. The old safety copy is archived below.
				conflicte[nume] = date
				continue
			fd, tmp = tempfile.mkstemp(prefix='.extensii-', dir=os.path.dirname(cale))
			os.close(fd)
			try:
				if os.path.islink(sursa):
					os.unlink(tmp)
					os.symlink(os.readlink(sursa), tmp)
				else:
					with open(sursa, 'rb') as src, open(tmp, 'wb') as dst:
						shutil.copyfileobj(src, dst, 131072)
						dst.flush()
						os.fsync(dst.fileno())
				if hasattr(os, 'chown'):
					s = os.lstat(sursa)
					os.chown(tmp, s.st_uid, s.st_gid, follow_symlinks=False)
				if not os.path.islink(sursa):
					# Owner first: on Linux chown clears setuid/setgid, so the mode is copied after it.
					shutil.copystat(sursa, tmp, follow_symlinks=False)
				# Exclusive publication: a save after the check above must win too.
				try:
					os.link(tmp, cale, follow_symlinks=False)
				except FileExistsError:
					conflicte[nume] = date
				self._sincronizeaza(os.path.dirname(cale))
			finally:
				if os.path.lexists(tmp):
					os.unlink(tmp)
		# Check linked targets again before discarding any safety data. A link
		# alone is not a recovered configuration, even if its text is unchanged.
		self._verificaLegaturi(index, conflicte)
		# Do not roll back permissions on directories that survived the operation.
		if conflicte:
			pastrate = os.path.join(self.dosar, 'pastrate')
			os.makedirs(pastrate, mode=0o700, exist_ok=True)
			dest = tempfile.mkdtemp(prefix='config-', dir=pastrate)
			os.rmdir(dest)
			os.rename(self.copie, dest)
			self._sincronizeaza(pastrate)
			self.curataPastrate(os.path.basename(dest))
		else:
			shutil.rmtree(self.copie)
		return not conflicte

	def pregateste(self):
		# TMS1: at removal, _key and path are called outside _lists too, on every executable and configuration
		return self._cuReale(self._pregatesteAcum)

	# INS2 (26.11.2026, ZGEMMA H8.2H Plus 0.7.8, Eduard: "it used to install in a few seconds"): Online Radio installed in ~2
	# minutes and was removed in ~4, opkg alone 3 s. The time was here: lists of all packages (~13.000 lines, with realpath and
	# key for each), inventory of all executables and, upon removal, their copy and everything in /etc. Now only the files of
	# the affected packages are read (info/<package>.list, .conffiles, .postinst) and the names in DIRECTORIES (listdir, without
	# key). Remaining: the settings of the removed package (conffiles and its files from /etc) are put back after removal, and
	# the executables copied by its postinst are remembered at installation and removed with it. _liste remains for testing.

	def _infoPachet(self, pachet, ext):
		"""rows (absolute, normalized paths) from info/<package>.<ext>; [] when missing"""
		rez = []
		try:
			with open(self.cale(posixpath.join(self.conf.info_dir, pachet + ext)), 'r', encoding='utf-8',
					errors='replace') as f:
				for linie in f:
					c = linie.split('\t', 1)[0].strip()
					if c.startswith('/'):
						rez.append(posixpath.normpath(c))
		except (OSError, ValueError):
			pass
		return rez

	def _numeDirectoare(self):
		"""names from DIRECTORIES, single level (listdir, without walk and without realpath)"""
		rez = set()
		for d in self.DIRECTOARE:
			try:
				for n in os.listdir(self.cale(d)):
					rez.add(d + '/' + n)
			except (OSError, ValueError):
				pass
		return rez

	def _pregatesteAcum(self):
		if not self._refa():
			raise ValueError('configuration recovery conflict; safety copy archived')
		# OPK0: old archives (and large ones from before) are cleaned at every job, not only when a new one appears
		self.curataPastrate()
		# A copy without its committed index predates any package command.
		if os.path.isdir(self.copie):
			shutil.rmtree(self.copie)
		self.date = self._json(self.registru, {})
		# configurations of affected packages: from status (their stanza) and from info/<package>.conffiles
		aleCelorScoase = set()
		self.instalateInainte = {}
		for s in P.citeste_strofe(self.cale(self.conf.status_file)):
			if s.get('package') not in self.pachete:
				continue
			if s.get('status', '').split()[-1:] == ['installed']:
				self.instalateInainte[s['package']] = s.get('version', '')
			for linie in s.get('conffiles', '').splitlines():
				c = linie.split()
				if c and c[0].startswith('/'):
					aleCelorScoase.add(c[0])
		for p in self.pachete:
			aleCelorScoase.update(self._infoPachet(p, '.conffiles'))
		self.configurari.update(aleCelorScoase)
		if self.plan.get('fel') != 'sterge':
			# files copied by postinst of a previous version of the same package, still unchanged
			for p in self.pachete:
				r = self.date.get(p, {})
				if r.get('versiune') == self.instalateInainte.get(p):
					for n, dovada in r.get('fisiere', {}).items():
						if self._eligibil(p, n, dovada, None, self.date):
							self.posedateInainte.add((p, n))
			self.inainte = self._numeDirectoare()
			return
		os.makedirs(self.copie, mode=0o700, exist_ok=True)
		index = {}
		configurari = set()
		for n in aleCelorScoase:
			if os.path.exists(self.cale(n)) and not self._pseudo(n):
				configurari.update(self._fisiere(n, True))
			elif os.path.lexists(self.cale(n)):
				configurari.add(n)       # a broken link is kept as a link
		# Keep the package manifest for identifying which module is being removed.
		scoase = set() if any(t.get('acces') for t in self.plan.get('tinte', ())) else None
		for p in self.pachete:
			for n in self._infoPachet(p, '.list'):
				if scoase is not None:
					scoase.add(n)
				if n.startswith('/etc/') and not n.startswith(self.SCRIPTURI_SERVICII) and (
						os.path.lexists(self.cale(n)) and not os.path.isdir(self.cale(n))):
					configurari.add(n)
		for n in tuple(configurari):
			if os.path.islink(self.cale(n)) and os.path.exists(self.cale(n)) and not self._pseudo(n):
				configurari.update(self._fisiere(n, True))
		# pseudo-filesystems (target of a link like /etc/mtab) are not configurations: they change themselves
		configurari = {n for n in configurari if not self._pseudo(n)}
		self.configurari.update(configurari)
		for nume in sorted(configurari):
			parinti = []
			parinte = posixpath.dirname(nume)
			while parinte != '/':
				if os.path.isdir(self.cale(parinte)) and not os.path.islink(self.cale(parinte)):
					parinti.append(parinte)
				parinte = posixpath.dirname(parinte)
			for parinte in reversed(parinti):
				self._salveaza(parinte, index)
			self._salveaza(nume, index)
		# executables remembered at install: unchanged ones are removed with the package, others remain
		for p in self.pachete:
			r = self.date.get(p, {})
			candidati = set(t for _s, t in self._copieri(p)) | set(r.get('fisiere', {}))
			for n in candidati:
				dovada = r.get('versiune') == self.instalateInainte.get(p) and self._eligibil(p, n,
					r.get('fisiere', {}).get(n), None, self.date)
				if not dovada and os.path.lexists(self.cale(n)):
					self._salveaza(n, index)
				elif dovada:
					self.stergerePermisa.add((p, n))
		self._verificaLegaturi(index)
		if hasattr(os, 'sync'):
			os.sync()
		self._scrieJson(os.path.join(self.copie, 'index.json'), index)
		if scoase is not None:
			try:
				self._pastreazaModule(scoase)
			except Exception as e:
				scrieJurnal('module inainte de opkg: %s' % type(e).__name__, True)

	def _pastreazaModule(self, scoase):
		"""Pin the inode across postrm so the original writer keeps logging without a restart."""
		M = _vecin('HdsModuleAcces')
		sistem = M.SistemAcces(radacina=self.radacina)
		for script, identitati, cai in M.resurse_la_stergere(sistem, scoase):
			legaturi = []
			self._resurseModule.append((sistem, script, identitati, legaturi))
			for cale in cai:
				rad = next((d for d in ('/tmp', '/run', '/var/run') if cale.startswith(d + '/')), None)
				if not rad:
					continue
				try:
					p = self.cale(cale)
					inainte = os.lstat(p)
					if not stat.S_ISREG(inainte.st_mode):
						continue
					baza = os.path.realpath(self.cale(rad))
					parinte = os.path.dirname(p)
					if os.path.commonpath((baza, os.path.realpath(parinte))) != baza:
						continue
					loc = os.stat(parinte)
					dosar = tempfile.TemporaryDirectory(prefix='.hds-modul-', dir=baza)
					copie = os.path.join(dosar.name, 'live')
					try:
						os.link(p, copie, follow_symlinks=False)
						if not os.path.samestat(inainte, os.lstat(copie)):
							dosar.cleanup()
							continue
					except OSError:
						dosar.cleanup()
						raise
					legaturi.append((p, loc, copie, dosar))
				except FileNotFoundError:
					pass
				except (OSError, ValueError) as e:
					scrieJurnal('resursa modul inainte de opkg: %s' % type(e).__name__, True)

	def _refaModule(self):
		while self._resurseModule:
			sistem, script, identitati, legaturi = self._resurseModule.pop()
			try:
				activ = _vecin('HdsModuleAcces').modul_inca_ales(sistem, script, identitati)
			except Exception as e:
				activ = False
				scrieJurnal('resursa modul dupa opkg: %s' % type(e).__name__, True)
			for p, loc, copie, dosar in legaturi:
				try:
					with dosar:
						if activ and not os.path.lexists(p) and os.path.samestat(loc, os.stat(os.path.dirname(p))):
							# A concurrent log rotation or PID update must win.
							os.link(copie, p, follow_symlinks=False)
				except FileExistsError:
					pass
				except OSError as e:
					scrieJurnal('resursa modul dupa opkg: %s' % type(e).__name__, True)

	def incheie(self, oprit=False, configurate=()):
		try:
			return self._cuReale(self._incheieAcum, oprit, configurate)
		finally:
			self._refaModule()

	def _incheieAcum(self, oprit=False, configurate=()):
		if not self._refa():
			raise ValueError('configuration changed; live version kept and safety copy archived')
		instalate = self._instalate()
		date = getattr(self, 'date', {})
		if self.plan.get('fel') == 'sterge':
			for p in self.pachete:
				if p in instalate or oprit:
					continue
				for n, dovada in date.get(p, {}).get('fisiere', {}).items():
					if (p, n) in self.stergerePermisa and self._eligibil(p, n, dovada, None, date):
						self._stergeDovedit(n, dovada)
				date.pop(p, None)
		elif not oprit:
			for p in self.pachete:
				if p not in instalate or p not in configurate:
					continue
				aleLui = set(self._infoPachet(p, '.list'))
				candidati = {}
				for s, n in self._copieri(p):
					candidati.setdefault(n, []).append(s)
				r = {'versiune': instalate[p], 'fisiere': {}}
				for n, surse in candidati.items():
					# a file that was there before (of another package or user) is not the plugin's; neither is any from its list
					# (opkg deletes it) nor any configuration
					if len(surse) != 1 or (n in self.inainte and (p, n) not in self.posedateInainte) or (
							n in self.configurari or n in aleLui or posixpath.dirname(n) not in self.DIRECTOARE):
						continue
					if posixpath.normpath(surse[0]) not in aleLui:
						continue
					try:
						s, d = self._semn(surse[0]), self._semn(n)
						if s and d and s[-1] == d[-1]:
							r['fisiere'][n] = d
					except (OSError, ValueError):
						pass
				date[p] = r
		if date or os.path.exists(self.registru):
			self._scrieJson(self.registru, date)


def numaiEroriVechi(linii, vechi):
	"""A verified target cannot hide an unrelated download or package error."""
	colectate = False
	for linie in linii:
		if linie.strip().lower() == 'collected errors:':
			colectate = True
			continue
		if not linie.strip():
			continue
		if not colectate and not re.search(r"error|failed|cannot|can't|returned|fatal", linie, re.I):
			continue
		m = re.fullmatch(r'\s*(?:\*\s*|error:\s*)?(?:pkg_run_script: package [\"\x27]?([a-z0-9+.-]+)[\"\x27]? postinst script '
			 r'returned status [0-9]+\.?|opkg_configure: ([a-z0-9+.-]+)\.postinst returned [0-9]+\.?)\s*', linie)
		if not m or (m.group(1) or m.group(2)) not in vechi:
			return False
	return True


def _politicaPluginuri():
	try:
		from Components import HdsPluginPolicy
	except ImportError:
		import HdsPluginPolicy
	return HdsPluginPolicy


def semneazaScoase(bune, radacina='/'):
	"""Mark browser removal before opkg and retry after removal for legacy postrm scripts.
	Return only the names newly marked by this call."""
	pol = _politicaPluginuri()
	rez = []
	for t in bune or []:
		if t.get('nume') == pol.NAVIGATOR and pol.rememberNavigatorRemoved(radacina):
			rez.append(t['nume'])
	return rez


def numaiPostrmAcoperit(linii, nume):
	"""Accept only the missing install command in the legacy browser postrm (exit 127)."""
	nume = set(nume or ())
	if not nume:
		return False
	vazut = colectate = False
	for linie in linii:
		s = linie.strip()
		if s.lower() == 'collected errors:':
			colectate = True
			continue
		if not s:
			continue
		m = re.fullmatch(r'(?:\*\s*|error:\s*)?pkg_run_script: package [\"\x27]?([a-z0-9+.-]+)[\"\x27]? postrm script '
			r'returned status 127\.?', s)
		if m:
			if m.group(1) not in nume:
				return False
			vazut = True
			continue
		# Some versions only report the status. If the shell names a command, check it too.
		m = re.match(r'\S*/var/lib/opkg/info/([a-z0-9+.-]+)\.postrm: ', s)
		if m:
			if m.group(1) not in nume or not re.search(r': install: (?:command )?not found$', s):
				return False
			continue
		if colectate or re.search(r"error|failed|cannot|can't|returned|fatal|not found", s, re.I):
			return False
	return vazut


# Passive contract of original 6.5.0 distribution. IPK labeled 6.5.0 does
# not contain these resources; fixed source archive contains full installer.
# We read only its literal data, without shell, import or plugin execution.
MIZOU_PACHET = 'enigma2-plugin-extensions-mizou1984store'
MIZOU_VERSIUNE = '6.5.0'
MIZOU_BAZA = 'usr/lib/enigma2/python/Plugins/Extensions/Mizou1984Store'
MIZOU_STOC = 'var/lib/hdsatelit/mizou-integritate'
MIZOU_REV = '9871374f1257f8c2bf9fb53b82379ad5c0e3756e'
MIZOU_ARHIVA = 'ec989e0f6a1a469ae929ffccd1e3abe8e84968183e68c2db1c8479c4535592a6'
MIZOU_INSTALATOR = 'e15ccfddf9917b80d345d6112bd5aa2432dcd468694265ac31a467e5bc793b95'
MIZOU_FISIERE = {
	'__init__.py': ('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 0, 0o644),
	'plugin.py': ('794a1c7ab0b1af0fea91694b3a359858dee9872d179f305b13a6510d2a19dc62', 820339, 0o644),
	'plugin.png': ('e94e4954cdfc5d01c5dbbd6dd56a8b6f75b9570bbeea6bcfb01222e2837fe975', 14184, 0o644),
	'auto_updater.sh': ('34663bd9816d54a1a3df315c8bcaa1c3345d70236770fd02daffad504ec73c0b', 182798, 0o755),
}


def _mizouCerut(plan):
	# CNF2312B: only the version whose missing files are known; any other one of the author installs like every package
	return plan.get('fel') != 'sterge' and any(t.get('nume') == MIZOU_PACHET and t.get('la') == MIZOU_VERSIUNE
		for t in plan.get('tinte') or [])


def _mizouSuma(date):
	return hashlib.sha256(date).hexdigest()


def _mizouCiteste(cale, maxim=4*1024*1024):
	with os.fdopen(os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)), 'rb') as f:
		s = os.fstat(f.fileno())
		if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > maxim:
			raise ValueError('fisier Mizou nevalid')
		date = f.read(maxim+1)
		# Windows 3.12 exposes ctime differently via handle and path after chmod.
		semn = lambda x: (x.st_dev, x.st_ino, x.st_size, x.st_mtime_ns,
				x.st_ctime_ns if os.name != 'nt' else None, x.st_mode, x.st_nlink)
		if len(date) > maxim or semn(os.fstat(f.fileno())) != semn(s) or semn(os.stat(cale, follow_symlinks=False)) != semn(s):
			raise ValueError('fisier Mizou schimbat')
		return date


def _mizouSincron(dosar):
	if hasattr(os, 'O_DIRECTORY'):
		fd = os.open(dosar, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
		try:
			os.fsync(fd)
		finally:
			os.close(fd)


def _mizouRetine(cale):
	if os.name == 'nt':
		# PC bench requires FILE_SHARE_DELETE for same unlink
		# semantics of a file opened as on POSIX target system.
		import ctypes
		from ctypes import wintypes
		import msvcrt
		kernel = ctypes.WinDLL('kernel32', use_last_error=True)
		create = kernel.CreateFileW
		create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
			wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
		create.restype = wintypes.HANDLE
		handle = create(cale, 0x80000000, 7, None, 3, 0x00200000, None)
		if handle == ctypes.c_void_p(-1).value:
			raise ctypes.WinError(ctypes.get_last_error())
		try:
			return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
		except Exception:
			kernel.CloseHandle.argtypes = [wintypes.HANDLE]
			kernel.CloseHandle(handle)
			raise
	return os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))


def _mizouResurse(date):
	import base64
	import io
	import tarfile
	if _mizouSuma(date) != MIZOU_ARHIVA:
		raise ValueError('arhiva Mizou diferita')
	prefix = 'E2Store-' + MIZOU_REV
	with tarfile.open(fileobj=io.BytesIO(date), mode='r:gz') as t:
		vazute, installer = set(), None
		for i, m in enumerate(t):
			parti = m.name.split('/')
			if i >= 64 or parti[0] != prefix or any(p in ('.', '..') or '\\' in p or ':' in p for p in parti) or \
					m.name in vazute or not (m.isfile() or m.isdir()) or m.size > 4*1024*1024:
				raise ValueError('inventar Mizou nevalid')
			vazute.add(m.name)
			if m.name == prefix+'/installer.sh':
				installer = t.extractfile(m).read(4*1024*1024+1)
	if installer is None or _mizouSuma(installer) != MIZOU_INSTALATOR:
		raise ValueError('instalator Mizou diferit')
	# Empty file is created explicitly by authenticated original, not deduced from .py2.
	if b'touch "$PLUGIN_DIR/__init__.py" "$STATE_DIR/installed.list" "$STATE_DIR/upstream_sha.db"\n' not in installer:
		raise ValueError('initializare Mizou necunoscuta')
	rez = {'__init__.py': b''}
	for nume, tag in (('plugin.py', b'PY'), ('plugin.png', b'ICON'), ('auto_updater.sh', b'UPDATER')):
		bucati = re.findall(rb"^cat << 'EOF_MIZOU1984_"+tag+rb"'[^\n]*\n(.*?)^EOF_MIZOU1984_"+tag+rb"\n", installer, re.M | re.S)
		if len(bucati) != 1:
			raise ValueError('resursa Mizou ambigua')
		rez[nume] = base64.b64decode(b''.join(bucati[0].split()), validate=True) if tag == b'ICON' else bucati[0]
	for nume, date in rez.items():
		suma, marime, _mod = MIZOU_FISIERE[nume]
		if len(date) != marime or _mizouSuma(date) != suma:
			raise ValueError('resursa Mizou diferita')
	return rez


def _mizouDescarca(oprit):
	from urllib.request import urlopen
	url = 'https://codeload.github.com/mizouh1984/E2Store/tar.gz/' + MIZOU_REV
	parti, marime = [], 0
	limita = time.monotonic()+30
	with urlopen(url, timeout=15) as raspuns:
		while not oprit():
			if time.monotonic() > limita:
				raise ValueError('descarcarea Mizou a depasit timpul')
			date = raspuns.read(65536)
			if not date:
				return b''.join(parti)
			marime += len(date)
			if marime > 4*1024*1024:
				raise ValueError('arhiva Mizou prea mare')
			parti.append(date)
	raise ValueError('recuperare Mizou oprita')


class IntegritateMizou(object):
	"""Unique durable copy and exclusive recovery of resources of the same version."""
	def __init__(self, radacina, plan, oprit=lambda: False):
		self.radacina = os.path.abspath(radacina)
		self.plan, self.oprit = plan, oprit
		self.resurse = None
		self.creat = []
		self.config = None
		self.pregatita = False

	def cale(self, relativa, creare=False):
		parti = relativa.split('/')
		if any(p in ('', '.', '..') or '\\' in p or ':' in p for p in parti):
			raise ValueError('cale Mizou nevalida')
		cale = self.radacina
		for i, p in enumerate(parti):
			cale = os.path.join(cale, p)
			try:
				s = os.lstat(cale)
			except FileNotFoundError:
				if creare and i < len(parti)-1:
					os.mkdir(cale, 0o700)
					_mizouSincron(os.path.dirname(cale))
				continue
			if stat.S_ISLNK(s.st_mode) or (i < len(parti)-1 and not stat.S_ISDIR(s.st_mode)):
				raise ValueError('legatura in calea Mizou')
		return cale

	def _scrie(self, relativa, date, mod=0o600, exclusiv=False, valideaza=None, creare=True):
		cale = self.cale(relativa, creare)
		parinte = os.path.dirname(cale)
		semn = os.stat(parinte)
		fd, tmp = tempfile.mkstemp(prefix='.mizou-', dir=parinte)
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write(date)
				os.chmod(tmp, mod)
				f.flush()
				os.fsync(f.fileno())
			acum = os.stat(parinte)
			if self.cale(relativa) != cale or (acum.st_dev, acum.st_ino) != (semn.st_dev, semn.st_ino):
				raise ValueError('director Mizou schimbat')
			if valideaza:
				valideaza()
			if exclusiv:
				# Retained descriptor prevents inode reuse after
				# concurrent replacement, even if new file has same bytes.
				retinut = _mizouRetine(tmp)
				try:
					os.link(tmp, cale)
				except Exception:
					os.close(retinut)
					raise
				self.creat.append((relativa, os.fstat(retinut), _mizouSuma(date), retinut))
			else:
				os.replace(tmp, cale)
			_mizouSincron(parinte)
		finally:
			if os.path.lexists(tmp):
				os.unlink(tmp)

	def _versiune(self, instalat=False):
		tinte = [t for t in self.plan.get('tinte') or [] if t.get('nume') == MIZOU_PACHET]
		if len(tinte) != 1 or tinte[0].get('la') != MIZOU_VERSIUNE or tinte[0].get('destinatie', 'root') != 'root':
			raise ValueError('versiunea sau destinatia Mizou s-a schimbat')
		conf = P.citeste_configurarea(self.radacina)
		strofe = [s for s in P.citeste_strofe(self.cale(conf.status_file.lstrip('/'))) if s.get('package') == MIZOU_PACHET]
		if len(strofe) > 1 or (instalat and not strofe):
			raise ValueError('stare Mizou ambigua sau absenta')
		acceptate = {MIZOU_VERSIUNE} if instalat else {MIZOU_VERSIUNE, tinte[0].get('de')}
		if strofe and (strofe[0].get('version') not in acceptate or (instalat and
				strofe[0].get('status', '').split()[-1:] != ['installed'])):
			raise ValueError('versiunea instalata Mizou s-a schimbat')
		return strofe[0].get('version') if strofe else None

	def _sursa(self, obligatoriu=False):
		original = MIZOU_FISIERE['plugin.py'][0]
		backup = self.cale(MIZOU_BAZA+'/plugin.py2')
		if os.path.lexists(backup) and _mizouSuma(_mizouCiteste(backup)) != original:
			raise ValueError('original Mizou diferit')
		cale = self.cale(MIZOU_BAZA+'/plugin.py')
		if not os.path.lexists(cale):
			if obligatoriu:
				raise ValueError('sursa Mizou lipseste')
			return
		suma = _mizouSuma(_mizouCiteste(cale))
		if suma == original:
			return
		# STATUS is only read; authentic PYR translation remains byte-identical.
		stare = json.loads(_mizouCiteste(self.cale('var/lib/hds-python2/traduse.json')))
		cheie = os.path.normpath(self.cale(MIZOU_BAZA)).replace('\\', '/')
		e = stare.get('pluginuri', {}).get(cheie, {})
		h = e.get('fisiere', {}).get('plugin.py', {})
		if e.get('stare') != 'tradus' or not isinstance(e.get('versiune'), int) or e['versiune'] < 1 or \
				h.get('original') != original or h.get('tradus') != suma or not os.path.isfile(backup):
			raise ValueError('sursa Mizou neautentificata')

	def _configuratia(self):
		baza = self.cale('etc/mizou1984_store')
		rez = {}
		if not os.path.exists(baza):
			return rez
		if not os.path.isdir(baza):
			raise ValueError('director configuratie Mizou nevalid')
		def eroare(e):
			raise e
		for i, (dosar, sub, fisiere) in enumerate(os.walk(baza, onerror=eroare)):
			if i >= 512:
				raise ValueError('prea multe directoare de configuratie Mizou')
			for nume in sorted(sub+fisiere):
				rel = os.path.relpath(os.path.join(dosar, nume), self.radacina).replace(os.sep, '/')
				cale = self.cale(rel)
				if os.path.isdir(cale):
					continue
				date = _mizouCiteste(cale, 2*1024*1024)
				if len(rez) >= 512 or sum(len(v[0]) for v in rez.values())+len(date) > 4*1024*1024:
					raise ValueError('configuratie Mizou prea mare')
				rez[rel] = (date, stat.S_IMODE(os.stat(cale).st_mode))
		return rez

	def _pregatesteArhiva(self):
		arhiva = MIZOU_STOC+'/original-6.5.0.tar.gz'
		cale = self.cale(arhiva)
		if os.path.lexists(cale):
			date = _mizouCiteste(cale)
		else:
			cache = self.cale('tmp/hds-mizou-6.5.0.tar.gz')
			date = _mizouCiteste(cache) if os.path.lexists(cache) else _mizouDescarca(self.oprit)
		self.resurse = _mizouResurse(date)
		if self.oprit():
			raise ValueError('recuperare Mizou oprita')
		if not os.path.lexists(cale):
			self._scrie(arhiva, date)

	def pregateste(self):
		if self._versiune() == MIZOU_VERSIUNE:
			self._sursa()
		self._pregatesteArhiva()
		try:
			self._refaIntrerupta()
		except (ValueError, KeyError, TypeError) as e:
			# CNF2312B: a cut copy says nothing any more; refused here, the extension could never be installed again
			scrieJurnal('copia setarilor Mizou de la instalarea intrerupta: %s' % e, True)
		self.config = self._configuratia()
		for rel, (dateConfig, mod) in self.config.items():
			self._scrie(MIZOU_STOC+'/config/'+rel, dateConfig)
		self._jurnalConfig(False)
		self.pregatita = True

	def _refaIntrerupta(self):
		"""The settings an interrupted attempt lost go back; one changed since then stays as it is."""
		jurnal = self.cale(MIZOU_STOC+'/config.json')
		if os.path.lexists(jurnal):
			salvate = json.loads(_mizouCiteste(jurnal))
			if not isinstance(salvate, dict) or set(salvate) != {'incheiat', 'fisiere'} or \
					not isinstance(salvate['incheiat'], bool) or not isinstance(salvate['fisiere'], dict):
				raise ValueError('copie Mizou nevalida')
			for rel, meta in (salvate['fisiere'] if not salvate['incheiat'] else {}).items():
				if not rel.startswith('etc/mizou1984_store/') or set(meta) != {'suma', 'mod'}:
					raise ValueError('configuratie Mizou nevalida')
				dateConfig = _mizouCiteste(self.cale(MIZOU_STOC+'/config/'+rel))
				if _mizouSuma(dateConfig) != meta['suma']:
					raise ValueError('copie Mizou alterata')
				if not os.path.lexists(self.cale(rel)):
					self._scrie(rel, dateConfig, meta['mod'], exclusiv=True)

	def _jurnalConfig(self, incheiat):
		date = {'incheiat': incheiat, 'fisiere': {rel: {'suma': _mizouSuma(v[0]), 'mod': v[1]}
			for rel, v in self.config.items()}}
		self._scrie(MIZOU_STOC+'/config.json', json.dumps(date, sort_keys=True).encode('utf-8'))

	def _valideaza(self):
		if self.oprit():
			raise ValueError('recuperare Mizou oprita')
		self._versiune(True)
		self._sursa()
		if _mizouSuma(_mizouCiteste(self.cale(MIZOU_STOC+'/original-6.5.0.tar.gz'))) != MIZOU_ARHIVA:
			raise ValueError('copia arhivei Mizou s-a schimbat')

	def _refaConfiguratia(self):
		if not self.pregatita or self.resurse is None or self.config is None:
			raise ValueError('Mizou nu a fost pregatit')
		# Never replace settings saved concurrently. Keep the snapshot for a retry.
		for rel, (date, mod) in self.config.items():
			cale = self.cale(rel)
			if not os.path.lexists(cale):
				self._scrie(rel, date, mod, exclusiv=True)
		if self._configuratia() != self.config:
			raise ValueError('configuratia Mizou s-a schimbat; copia pastrata')

	def incheie(self):
		return self._completeaza(dupaOpkg=True)

	def _completeaza(self, dupaOpkg):
		try:
			if dupaOpkg:
				self._refaConfiguratia()
			self._valideaza()
			# During live discovery publish the entry point last. Preserve opkg ordering.
			ordine = MIZOU_FISIERE if dupaOpkg else sorted(MIZOU_FISIERE, key=lambda n: n == 'plugin.py')
			for nume in ordine:
				rel = MIZOU_BAZA+'/'+nume
				cale = self.cale(rel)
				if not os.path.lexists(cale):
					self._scrie(rel, self.resurse[nume], MIZOU_FISIERE[nume][2], True, self._valideaza, creare=dupaOpkg)
				elif nume != 'plugin.py' and _mizouCiteste(cale) != self.resurse[nume]:
					raise ValueError('auxiliar Mizou diferit; fisierul existent pastrat')
				if os.name != 'nt' and stat.S_IMODE(os.stat(cale).st_mode) != MIZOU_FISIERE[nume][2]:
					raise ValueError('permisiuni Mizou diferite')
			self._valideaza()
			self._sursa(True)
			for nume in MIZOU_FISIERE:
				cale = self.cale(MIZOU_BAZA+'/'+nume)
				if nume != 'plugin.py' and _mizouCiteste(cale) != self.resurse[nume]:
					raise ValueError('auxiliar Mizou schimbat la publicare')
				if os.name != 'nt' and stat.S_IMODE(os.stat(cale).st_mode) != MIZOU_FISIERE[nume][2]:
					raise ValueError('permisiuni Mizou schimbate la publicare')
			if dupaOpkg:
				if self._configuratia() != self.config:
					raise ValueError('configuratie Mizou schimbata la publicare')
				self._jurnalConfig(True)
			return True
		except Exception:
			# We withdraw only files published by our attempt, no concurrent inode.
			for rel, semn, suma, _retinut in reversed(self.creat):
				if not rel.startswith(MIZOU_BAZA+'/'):
					continue
				cale = self.cale(rel)
				try:
					acum = os.lstat(cale)
					if (acum.st_dev, acum.st_ino) == (semn.st_dev, semn.st_ino) and _mizouSuma(_mizouCiteste(cale)) == suma:
						os.unlink(cale)
						_mizouSincron(os.path.dirname(cale))
				except FileNotFoundError:
					pass
			raise
		finally:
			for _rel, _semn, _suma, fd in self.creat:
				os.close(fd)
			self.creat = []


def recupereazaMizouInstalat(radacina, oprit):
	"""Return None for unrelated originals. Only restore an authenticated installation."""
	plan = {'tinte': [{'nume': MIZOU_PACHET, 'la': MIZOU_VERSIUNE}]}
	control = IntegritateMizou(radacina, plan, oprit)
	backup = control.cale(MIZOU_BAZA+'/plugin.py2')
	semn = os.lstat(backup)
	suma, marime, _mod = MIZOU_FISIERE['plugin.py']
	if not stat.S_ISREG(semn.st_mode) or semn.st_size != marime or _mizouSuma(_mizouCiteste(backup)) != suma:
		return None
	if all(os.path.lexists(control.cale(MIZOU_BAZA+'/'+n)) for n in MIZOU_FISIERE):
		return False
	# Removal or replacement while fetching the archive invalidates this attempt.
	control.oprit = lambda: oprit() or not os.path.samestat(semn, os.lstat(backup))
	if control.oprit():
		return False
	control._versiune(True)
	control._sursa()
	control._pregatesteArhiva()
	return control._completeaza(dupaOpkg=False)


def _inventarPachet(radacina, conf, nume, goale=None, strict=True, stick=False, continut=True):
	"""Inspect only the package manifest. Empty markers and __init__.py are valid.
	A failed write may leave a program empty even before its mode is set."""
	try:
		if stick:
			S = _stickAplicatii()
			radacina = P._cale(radacina, '/' + S.RADACINA)
		cale = P._cale(radacina, conf.info_dir) + '/' + nume + '.list'
		with open(cale, 'rb') as f:
			randuri = f.read(4 * 1024 * 1024 + 1)
		if len(randuri) > 4 * 1024 * 1024:
			return False
		if nume == NCAM_PACHET and not NcamExtern.inventarValid(radacina, randuri):
			return False
		cai = [r.split('\t', 1)[0].strip() for r in randuri.decode('utf-8', 'surrogateescape').splitlines() if r.strip()]
		complet = bool(cai)
		for c in cai:
			if not c.startswith('/') or '..' in c.split('/'):
				complet = False
				continue
			if stick:
				c = '/' + (S.relDinLista(c) or c.lstrip('/'))
			program = c.startswith(('/bin/', '/sbin/', '/usr/bin/', '/usr/sbin/', '/usr/local/bin/', '/usr/local/sbin/'))
			if not strict and not program:
				continue
			try:
				st = os.stat(P._cale(radacina, c))
			except OSError:
				complet = False
				continue
			executabil = program or (st.st_mode & 0o111 and not c.endswith('/__init__.py'))
			if continut and stat.S_ISREG(st.st_mode) and not st.st_size and executabil:
				if goale is not None:
					goale.append(c)
				return False
		return complet or not strict
	except (OSError, ValueError):
		return not strict


class AsteptareZavor(object):
	"""EXD2212A: how a job waits for another opkg (completions in the background, another manager) on its own thread,
	with the limit, the step and the text of Ipkg (HdsSurseOpkg). One limit for all the steps of the job."""
	def __init__(self, oprit):
		self.oprit = oprit
		self.pana = None
		self.de_spus = False  # read by the job on the interface thread

	def inca(self):
		S = _vecin('HdsSurseOpkg')
		acum = time.monotonic()
		if self.pana is None:
			self.pana = acum + S.ZAVOR_ASTEPTARE_S
			self.de_spus = True
		if self.oprit() or acum >= self.pana:
			return False
		time.sleep(S.ZAVOR_PAS_S)
		return True


class RecuperareRegistru(object):
	"""Detach a half-installed or unpacked target only when all opkg metadata is absent.

	The durable journal restores just this record after failure or interruption.
	Changes to other packages must survive recovery.
	"""
	asteptare = None  # AsteptareZavor of the job; without it, a single try

	def __init__(self, radacina, plan):
		self.radacina, self.plan = radacina, plan
		self.conf = P.citeste_configurarea(radacina)
		self.status = P._cale(radacina, self.conf.status_file)
		self.info = P._cale(radacina, self.conf.info_dir)
		self.dosar = P._cale(radacina, '/var/lib/hdsatelit/registru-incomplet')
		self.jurnale = {}

	def _cuZavor(self, functie):
		# The same POSIX lock used by opkg and HdsPachete, released before
		# starting the opkg process.
		if os.name != 'posix':
			if self.radacina in ('', '/'):
				raise ValueError('lacatul opkg indisponibil')
			return functie()  # Windows PC bench, synthetic roots only
		import fcntl
		cale = P._cale(self.radacina, self.conf.lock_file)
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		while True:
			# Opened again at every try: opkg removes the file when it ends.
			fd = os.open(cale, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
			try:
				if not stat.S_ISREG(os.fstat(fd).st_mode):
					raise ValueError('lacat opkg invalid')
				try:
					fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
				except (BlockingIOError, PermissionError):
					if self.asteptare is None or not self.asteptare.inca():
						raise
					continue
				return functie()
			finally:
				os.close(fd)

	def _atomic(self, cale, date, anterior=None):
		os.makedirs(os.path.dirname(cale), mode=0o700, exist_ok=True)
		fd, tmp = tempfile.mkstemp(prefix='.hds-registru-', dir=os.path.dirname(cale))
		try:
			with os.fdopen(fd, 'wb') as f:
				f.write(date)
				f.flush()
				os.fsync(f.fileno())
			if anterior is not None and self._citeste(cale) != anterior:
				raise ValueError('registru schimbat concurent')
			if os.path.exists(cale):
				os.chmod(tmp, stat.S_IMODE(os.stat(cale).st_mode))
			os.replace(tmp, cale)
			if os.name == 'posix':
				d = os.open(os.path.dirname(cale), os.O_RDONLY | os.O_DIRECTORY)
				try:
					os.fsync(d)
				finally:
					os.close(d)
		finally:
			if os.path.exists(tmp):
				os.unlink(tmp)

	def _citeste(self, cale):
		if os.path.islink(cale):
			raise ValueError('registru legatura')
		with open(cale, 'rb') as f:
			date = f.read(16 * 1024 * 1024 + 1)
		if len(date) > 16 * 1024 * 1024:
			raise ValueError('registru prea mare')
		return date

	def _strofe(self, date, nume):
		parti = re.split(rb'(\r?\n[ \t]*\r?\n)', date)
		strofe = [b''.join(parti[k:k+2]) for k in range(0, len(parti), 2)]
		gasite = [s for s in strofe if re.search(rb'(?m)^Package:[ \t]*' + re.escape(nume.encode()) + rb'[ \t]*\r?$', s)]
		if len(gasite) > 1:
			raise ValueError('pachet duplicat in registru')
		return gasite[0] if gasite else b'', b''.join(s for s in strofe if s not in gasite)

	def _faraInfo(self, nume):
		try:
			return not any(n.startswith(nume + '.') for n in os.listdir(self.info))
		except FileNotFoundError:
			return True

	def _incomplet(self, strofa):
		status = re.findall(rb'(?m)^Status:([^\n]*)', strofa)
		if len(status) != 1:
			return False
		fields = status[0].split()
		return fields[-1:] == [b'half-installed'] or (len(fields) == 3 and fields[0] == b'install' and
			fields[1] in (b'ok', b'reinstreq') and fields[2] == b'unpacked')

	def _salveaza(self, nume, date):
		cale = os.path.join(self.dosar, nume + '.json')
		self._atomic(cale, json.dumps(date, sort_keys=True).encode('utf-8'))
		self.jurnale[nume] = date

	def pregateste(self):
		if self.plan.get('fel') not in ('instaleaza', 'fisier', 'actualizeaza') or self.plan.get('ipaudio'):
			return
		if not os.path.isfile(self.status):
			return
		return self._cuZavor(self._pregateste)

	def _pregateste(self):
		for t in self.plan.get('tinte') or []:
			nume = t.get('nume', '')
			if not P.nume_valid(nume) or t.get('destinatie') == 'hdsstick':
				continue
			cale = os.path.join(self.dosar, nume + '.json')
			if os.path.exists(cale):
				date = json.loads(self._citeste(cale).decode('utf-8'))
				original = bytes.fromhex(date['strofa'])
				copie, restCopie = self._strofe(original, nume)
				if date.get('nume') != nume or copie != original or restCopie or not self._incomplet(original):
					raise ValueError('copie registru invalida')
				self.jurnale[nume] = date
				self._inchideJurnal(nume, date, revenire=True)
			raw = self._citeste(self.status)
			strofa, rest = self._strofe(raw, nume)
			if not self._incomplet(strofa) or not self._faraInfo(nume):
				continue
			settings = P._cale(self.radacina, '/etc/enigma2/settings')
			date = {'nume': nume, 'strofa': strofa.hex(), 'setari': self._citeste(settings).hex() if os.path.exists(settings) else None,
				'setari_mod': stat.S_IMODE(os.stat(settings).st_mode) if os.path.exists(settings) else 0o600}
			self._salveaza(nume, date)  # atomic copy precedes any status change
			if not self._faraInfo(nume):
				raise ValueError('inventar aparut concurent')
			self._atomic(self.status, rest, raw)
			self.plan['inventar'] = True
			# After detach it is the first install, including for theme.
			for k in ('argumente', 'verifica'):
				if self.plan.get(k):
					self.plan[k] = [a for a in self.plan[k] if a != '--force-reinstall']

	def _setari(self, date):
		if date['setari'] is None:
			return True
		cale = P._cale(self.radacina, '/etc/enigma2/settings')
		original = bytes.fromhex(date['setari'])
		if not os.path.lexists(cale):
			# Publish exclusively so a concurrent settings save wins.
			fd, tmp = tempfile.mkstemp(prefix='.hds-setari-', dir=os.path.dirname(cale))
			try:
				with os.fdopen(fd, 'wb') as f:
					f.write(original); f.flush(); os.fsync(f.fileno())
				os.chmod(tmp, date.get('setari_mod', 0o600))
				try:
					os.link(tmp, cale)
				except FileExistsError:
					pass  # Compare the concurrent file below.
			finally:
				os.unlink(tmp)
		return self._citeste(cale) == original

	def _inchideJurnal(self, nume, date, revenire):
		identice = self._setari(date)
		if revenire:
			self._revino(nume, date)
		cale = os.path.join(self.dosar, nume + '.json')
		if identice:
			os.unlink(cale)
		else:
			# Keep the latest conflicting snapshot outside the active journal.
			# A retry must start from the user's current settings.
			os.replace(cale, cale + '.bak')
		self.jurnale.pop(nume)
		return identice

	def _revino(self, nume, date):
		raw = self._citeste(self.status)
		strofa, rest = self._strofe(raw, nume)
		# A failed postinst can leave a new unpacked version with real files.
		# Never put the old version back over that inventory.
		if strofa and (not self._incomplet(strofa) or not self._faraInfo(nume)):
			# Keep a newer registration with a complete path list even if a program
			# needs reinstalling. Leaving the recovery journal would block that retry.
			if not _inventarPachet(self.radacina, self.conf, nume, continut=False):
				raise ValueError('registru nou fara inventar')
			return
		original = bytes.fromhex(date['strofa'])
		if strofa != original:
			self._atomic(self.status, rest + (b'\n\n' if rest and not rest.endswith(b'\n\n') else b'') + original, raw)

	def incheie(self, cod, oprit=False):
		if not self.jurnale:
			return set()
		return self._cuZavor(lambda: self._incheie(cod, oprit))

	def _incheie(self, cod, oprit):
		bune = set()
		conflict = False
		for nume, date in list(self.jurnale.items()):
			plan = dict(self.plan, inventar=True, tinte=[t for t in self.plan.get('tinte') or [] if t['nume'] == nume])
			rez, rele = rezultatePachete(plan, self.radacina)
			reusit = cod == 0 and not oprit and bool(rez) and not rele
			if not self._inchideJurnal(nume, date, revenire=not reusit):
				conflict = True
			elif reusit:
				bune.add(nume)
		if conflict:
			raise ValueError('settings changed, backup retained')
		return bune


NCAM_PACHET = 'enigma2-plugin-softcams-ncam'
NCAM_SHA256 = '2b329b82b8bf672a5ef30ac112bf93a05ea458520e63366b61f10577d6324fc2'
# Exact pair installed manually before the image had an adapter for this package.
NCAM_PROGRAM_SHA256 = 'a91565f841f616e3f82397e800f1a8cd1baa995a2207d8a30ec2b71014f069d8'
NCAM_SCRIPT_SHA256 = '0896a7996ed08ccd209343e48d32506b20dae8f5c33af56e9050152760e13183'


class NcamExtern(RecuperareRegistru):
	"""Keep the native ELF before postinst removes its staging tree. Never run the vendor installer again."""
	PROGRAM = '/usr/softcams/ncam'
	SCRIPT = '/etc/init.d/softcam.ncam'
	STAGING = '/tmp/RAED/'
	binar = script = None

	@classmethod
	def inventarValid(cls, radacina, randuri):
		"""Check the staged package and the local adapter. Other layouts use the usual inventory checks."""
		cai = {r.split(b'\t', 1)[0].strip() for r in randuri.splitlines() if r.strip()}
		if (cls.STAGING + 'installNcam.sh').encode() in cai and all(c.startswith(b'/tmp/') or c == b'/tmp' for c in cai):
			return False
		if cai == {cls.PROGRAM.encode(), cls.SCRIPT.encode()}:
			return all(cls.executabil(P._cale(radacina, c)) for c in (cls.PROGRAM, cls.SCRIPT))
		return True

	@staticmethod
	def executabil(cale):
		st = os.lstat(cale)
		return (stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size > 0
			and (os.name != 'posix' or bool(st.st_mode & 0o111)))

	def citeste(self, fisier, versiune):
		import tarfile
		try:
			from Components import HdsBibliotecaLipsa as B, HdsModulPropriu as M
		except ImportError:
			import HdsBibliotecaLipsa as B, HdsModulPropriu as M
		# The kernel can be 64-bit while the receiver's userspace is ARM32.
		masina = M.masinaElf(P._cale(self.radacina, '/usr/bin/enigma2')) or M.masinaNoastra()
		arh = {40: 'ARM', 183: 'AARCH64', 8: 'MIPS', 42: 'SH4'}.get(masina)
		if not arh:
			return None
		self.sursa = self.STAGING + arh + '/ncam'
		self.versiune = versiune
		total = 0
		with tarfile.open(fileobj=B._dateIpk(fisier), mode='r|*') as tar:
			for i, m in enumerate(tar):
				total += m.size
				if i >= B.MEMBRI_MAXIM or total > B.DATE_MAXIM:
					break
				if '/' + m.name.removeprefix('./') != self.sursa or not m.isfile():
					continue
				if not M.MARIME_MIN <= m.size <= B.PROGRAM_MAXIM:
					break
				date = tar.extractfile(m).read()
				if (len(date) == m.size and date[:4] == b'\x7fELF' and date[4] == (2 if masina == 183 else 1)
						and date[5] == 1 and int.from_bytes(date[18:20], 'little') == masina):
					self.binar = date
					self.script = M.scriptPornire('softcam', 'ncam', 'ncam', 'NCam', self.radacina).encode()
					return self
				break
		return None

	def pregateste(self, cai):
		versiune = next((t.get('la') for t in self.plan.get('tinte', ()) if t.get('nume') == NCAM_PACHET), None)
		for cale in cai:
			if not os.path.isfile(cale):
				continue
			st = os.stat(cale)
			control = P.citeste_control_ipk(cale)
			if control.get('package') == NCAM_PACHET and control.get('version') == versiune and versiune:
				with open(cale, 'rb') as f:
					self.arhiva = (cale, st)
					return self.citeste(f, versiune)

	def incheie(self):
		return self._cuZavor(self._integreaza)

	def _altProprietar(self):
		destinatii = {self.PROGRAM.encode(), self.SCRIPT.encode()}
		for nume in os.listdir(self.info):
			if nume.endswith('.list') and nume != NCAM_PACHET + '.list':
				cale = os.path.join(self.info, nume)
				if not stat.S_ISREG(os.lstat(cale).st_mode):
					raise ValueError('invalid package manifest')
				date = self._citeste(cale)
				if b'ncam' in date and any(posixpath.normpath(r.split(b'\t', 1)[0].strip()) in destinatii
						for r in date.splitlines()):
					return True
		return False

	def _perecheIdentica(self, program, script):
		if not self.executabil(script) or not self.executabil(program):
			return False
		text = self._citeste(script)
		if text == self.script:
			return self._citeste(program) == self.binar
		return (self.versiune == 'V15.8-r0' and self.sursa == self.STAGING + 'ARM/ncam'
			and hashlib.sha256(text).hexdigest() == NCAM_SCRIPT_SHA256
			and hashlib.sha256(self._citeste(program)).hexdigest() == NCAM_PROGRAM_SHA256)

	def _integreaza(self):
		if hasattr(self, 'arhiva'):
			cale, st = self.arhiva
			try:
				acum = os.stat(cale)
			except FileNotFoundError:
				pass  # Some postinst scripts also remove the original archive.
			else:
				if not os.path.samestat(st, acum) or st.st_size != acum.st_size or st.st_mtime_ns != acum.st_mtime_ns:
					return
		lista = os.path.join(self.info, NCAM_PACHET + '.list')
		vechi = self._citeste(lista)
		cai = {r.split(b'\t', 1)[0].decode('utf-8', 'surrogateescape').rstrip('/') for r in vechi.splitlines()}
		if self.STAGING + 'installNcam.sh' not in cai or self.sursa not in cai:
			return
		if any(c not in ('/tmp', self.STAGING.rstrip('/')) and not c.startswith(self.STAGING) for c in cai):
			return
		if not any(s.get('package') == NCAM_PACHET and s.get('version') == self.versiune
				and s.get('status') in ('install ok installed', 'hold ok installed') for s in P.citeste_strofe(self.status)):
			return
		# Never replace a custom installation or claim a missing file owned by another package.
		program, script = (P._cale(self.radacina, c) for c in (self.PROGRAM, self.SCRIPT))
		if os.path.lexists(P._cale(self.radacina, '/usr/bin/ncam')):
			return
		nou = ''.join(c + '\t0100755\n' for c in (self.PROGRAM, self.SCRIPT)).encode()
		exista = os.path.lexists(program) or os.path.lexists(script)
		if exista and not (os.path.isfile(program) and os.path.isfile(script) and self._perecheIdentica(program, script)):
			return
		if self._altProprietar():
			return
		if exista:
			return self._atomic(lista, nou, vechi)
		if self.binar is None:
			return
		create = []
		try:
			for cale, date in ((self.PROGRAM, self.binar), (self.SCRIPT, self.script)):
				dest = P._cale(self.radacina, cale)
				os.makedirs(os.path.dirname(dest), exist_ok=True)
				with open(dest, 'xb') as f:
					create.append(dest)
					f.write(date)
				os.chmod(dest, 0o755)
			self._atomic(lista, nou, vechi)
		except Exception:
			# Directory fsync may fail after replace. Keep the files if ownership was committed.
			if self._citeste(lista) == nou:
				raise
			for dest in reversed(create):
				os.unlink(dest)
			raise


def recupereazaNcam(radacina, cale):
	"""Recover a known local installation or the original archive left after a direct opkg install."""
	import io
	pachet = NcamExtern(radacina, {})
	if not os.path.isfile(os.path.join(pachet.info, NCAM_PACHET + '.list')):
		return
	if cale is None:
		pachet.sursa = pachet.STAGING + 'ARM/ncam'
		pachet.versiune = 'V15.8-r0'
		return pachet.incheie()
	with open(cale, 'rb') as f:
		date = f.read(5070764 + 1)
	if hashlib.sha256(date).hexdigest() == NCAM_SHA256:
		if pachet.citeste(io.BytesIO(date), 'V15.8-r0'):
			pachet.incheie()


class ManifesteInstalate(RecuperareRegistru):
	"""Migration of old lists under opkg lock, with durable copy and rollback.

	A copy lock remains held between preparation and end of opkg process;
	another HDS worker cannot interpret active operation as an interrupted
	one. Native opkg lock is released before launching child process.
	"""
	def __init__(self, radacina):
		self.radacina = radacina
		self.conf = P.citeste_configurarea(radacina)
		# Defaults are same as opkg reader.
		implicit = P.Configurare()
		for cheie in ('info_dir', 'status_file', 'cache_dir', 'lock_file', 'tmp_dir'):
			if not hasattr(self.conf, cheie):
				setattr(self.conf, cheie, getattr(implicit, cheie))
		self.dosar = P._cale(radacina, '/var/lib/hdsatelit/manifeste-opkg')
		self.copie = os.path.join(self.dosar, 'copie.json')
		self.liste = {}
		self._lease = None

	def _sigur(self):
		for p in (self.conf.info_dir, self.conf.lock_file, '/var/lib/hdsatelit/manifeste-opkg'):
			P.cale_manifest(self.radacina, p, False)

	def _ia(self):
		self._sigur()
		os.makedirs(self.dosar, mode=0o700, exist_ok=True)
		fd = os.open(os.path.join(self.dosar, 'operatie.lock'),
			os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
		try:
			if not stat.S_ISREG(os.fstat(fd).st_mode) or os.fstat(fd).st_nlink != 1:
				raise ValueError('lacat copie invalid')
			if os.name == 'posix':
				import fcntl
				fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
			else:
				if self.radacina in ('', '/'):
					raise ValueError('lacat opkg indisponibil')
				import msvcrt
				if os.fstat(fd).st_size == 0:
					os.write(fd, b'0')
				os.lseek(fd, 0, os.SEEK_SET)
				msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
			self._lease = fd
		except BaseException:
			os.close(fd)
			raise

	def _lasa(self):
		if self._lease is not None:
			os.close(self._lease)
			self._lease = None

	def _lista(self, nume):
		if not nume.endswith('.list') or not P.nume_valid(nume[:-5]):
			raise ValueError('copie inventar invalida')
		return P.cale_manifest(self.radacina, self.conf.info_dir.rstrip('/') + '/' + nume, False)[0]

	def _citeste(self, cale):
		# O_NOFOLLOW and fstat verify final change between lstat/open.
		fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
		with os.fdopen(fd, 'rb') as f:
			st = os.fstat(f.fileno())
			if os.path.islink(cale) or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
				raise ValueError('copie sau lista nesigura')
			date = f.read(64 * 1024 * 1024 + 1)
		if len(date) > 64 * 1024 * 1024:
			raise ValueError('copie prea mare')
		return date

	def _stergeCopia(self):
		os.unlink(self.copie)
		if os.name == 'posix':
			fd = os.open(self.dosar, os.O_RDONLY | os.O_DIRECTORY)
			try:
				os.fsync(fd)
			finally:
				os.close(fd)

	def _scrieListe(self, schimbari):
		"""_atomic for every (path, new, old). CNF2312B: the first operation on a new image changes almost all the ~1.000 lists, and each
		waited twice for the disk (TMS1: 1.800 such waits, 11 s on SF8008). All the new ones reach the disk at once, before any rename."""
		if not schimbari:
			return
		tmp = []
		try:
			for cale, date, _anterior in schimbari:
				fd, t = tempfile.mkstemp(prefix='.hds-registru-', dir=os.path.dirname(cale))
				tmp.append(t)
				with os.fdopen(fd, 'wb') as f:
					f.write(date)
				os.chmod(t, stat.S_IMODE(os.stat(cale).st_mode))
			if hasattr(os, 'sync'):
				os.sync()
			for t, (cale, _date, anterior) in zip(tmp, schimbari):
				if self._citeste(cale) != anterior:
					raise ValueError('registru schimbat concurent')
				os.replace(t, cale)
			if os.name == 'posix':
				d = os.open(os.path.dirname(cale), os.O_RDONLY | os.O_DIRECTORY)
				try:
					os.fsync(d)
				finally:
					os.close(d)
		finally:
			for t in tmp:
				if os.path.exists(t):
					os.unlink(t)

	def _revinoListe(self):
		# A list that opkg changed or removed meanwhile is the good one: it stays as it is.
		schimbari = []
		for n, date in self.liste.items():
			cale = self._lista(n)
			vechi, nou = bytes.fromhex(date['vechi']), bytes.fromhex(date['nou'])
			if hashlib.sha256(vechi).hexdigest() != date['suma'] or hashlib.sha256(nou).hexdigest() != date['suma_noua']:
				raise ValueError('copie inventar corupta')
			if not os.path.lexists(cale):
				continue  # opkg removed the package
			if self._citeste(cale) == nou:
				schimbari.append((cale, vechi, nou))
		self._scrieListe(schimbari)

	def pregateste(self):
		self._ia()
		try:
			return self._cuZavor(self._pregatesteListe)
		except BaseException:
			self._lasa()
			raise

	def _pregatesteListe(self):
		if os.path.lexists(self.copie):
			# EXD2212A: left by an operation cut short (power, enigma2 killed by a package script). A list changed or
			# removed by opkg since then is the good one; a copy that cannot be read or put back is dropped (the prepared
			# lists only lack shared directories). It never blocks the next operation.
			try:
				self.liste = json.loads(self._citeste(self.copie).decode('utf-8'))
				self._revinoListe()
				# what _scrieListe had not renamed yet
				info = P.cale_manifest(self.radacina, self.conf.info_dir, False)[0]
				for n in os.listdir(info):
					if n.startswith('.hds-registru-'):
						os.unlink(os.path.join(info, n))
			except Exception as e:
				scrieJurnal('copia listelor ramasa de la operatia intrerupta: %s' % type(e).__name__, True)
			self._stergeCopia()
		self.liste = P.pregatire_manifeste(self.radacina, self.conf)
		if not self.liste:
			self._lasa()  # no modified inventories to protect between stages
			return True
		# Copy precedes ALL writes. Revalidation precedes first change.
		copie = json.dumps(self.liste, sort_keys=True).encode('utf-8')
		if len(copie) > 64 * 1024 * 1024:
			raise ValueError('copie inventar prea mare')
		self._atomic(self.copie, copie)
		try:
			if self._citeste(self.copie) != copie:
				raise ValueError('copia inventarului nu a fost verificata')
			for n, date in self.liste.items():
				if self._citeste(self._lista(n)) != bytes.fromhex(date['vechi']):
					raise ValueError('inventar schimbat concurent')
			self._scrieListe([(self._lista(n), bytes.fromhex(date['nou']), bytes.fromhex(date['vechi'])) for n, date in self.liste.items()])
			return True
		except BaseException:
			try:
				self._revinoListe()
			finally:
				# On a full flash the copy (several times the size of the lists) must not stay.
				self._stergeCopia()
			raise

	def incheie(self, cod, oprit=False):
		try:
			def termina():
				self._sigur()
				if not self.liste:
					return
				if cod != 0 or oprit:
					self._revinoListe()
				self._stergeCopia()
				self.liste = {}
			if cod == 0 and not oprit:
				termina()  # only our copy goes away: no need of the opkg lock, which another opkg may hold again
			else:
				# Not a reason to keep the user waiting: a copy left behind is put back by the next operation.
				self.asteptare = None
				self._cuZavor(termina)
		finally:
			self._lasa()


class Lucrare(object):
	"""A plan (planInstalare, planActualizare, planStergere, planFisier) from opkg startup to result.
	Listeners receive ('log', type, text) at each new line from the short log and ('done', code) at the end."""

	TITLURI_LUCRU = {'instaleaza': N_('Se instalează %s'), 'actualizeaza': N_('Se actualizează %s'),
		'sterge': N_('Se șterge %s'), 'fisier': N_('Se instalează %s')}

	def __init__(self, plan, ipkg=None, program=None, plugins=None, din_web=False):
		self.plan = plan
		self.program = program or opkgProgram
		self.plugins = plugins
		self.din_web = din_web
		self.faza = 'confirmare'         # 'working', then 'done'
		self.linii = []
		self._reluatCerereVeche = False
		self.jurnal = []                 # [(type, text)], at most 40
		self.pas = ''
		self.schimbat = False
		self.oprit = False
		self.intrebatOprire = False
		self.ultimaLinie = time.time()
		self.pornita = 0
		self.cod = None
		self.rezultat = None
		self._beforeRemove = {}
		self._pluginWarnings = []
		self._ascultatori = []
		self.ipkg = ipkg if ipkg is not None else IpkgComponent()
		self.ipkg.addCallback(self._eveniment)
		self.radacina = '/'              # for package status at the end (PC tests give different)
		self.etapa = None                # 'verify' (download only, 0.6.8), 'lists' (opkg update before a file) or 'libraries' (0.7.8), then 'install'
		self._inainte = {}
		self._ceas = None
		# packages left unconfigured from before the job (None = unknown): only they can be the reason for non-zero
		# opkg code at a job with all targets done
		self.neconfigurateInainte = None
		self._semnNavigatorNou = False
		self._navigatorScos = False
		self._provenienta = None
		self._opkgPornit = None
		self._temaDeSters = None
		self._pregatire = False
		self._finalizare = False
		self._publicare = False         # EJL0412A: final result waits for end line on disk
		self._eroareSiguranta = False
		# CAL/CLB: calibration files put on stick and covered by another package (own flag; INS2 rule remains)
		self._eroareCalibrare = False
		# STK0512A: postinsts of packages on stick, failed before links, finished after them (opkg configure)
		self._stickReparat = False
		self._configurareModul = None  # None unless this job attempted a targeted configure
		self._stickInainte = None        # packages on stick before opkg (None = unknown)
		self._stickInAfara = []          # (package, path) brought now on stick, with files outside /usr and /etc
		self._configurate = set()
		self._listeReluate = False      # ASF0312A: list downloaded again after a 404 (only once)
		self._listeMotiv = None         # 'old' (before work) or '404' (after a missing .ipk)
		self._listeInainte = None       # (code, lines) of failed attempt, for end message
		self._notaListe = None         # end note; '' = no note
		self._listeProaspete = False    # list just downloaded before work: a 404 is not retried
		self._ipaudioAsteapta = False
		self._ipaudioPredat = False
		self._ipaudioTranzactie = None
		self._ipaudioEroare = ''
		self._ipaudioVerificata = False
		self._surseExtensii = None
		self._setariDeRestaurat = {}
		self._setariAdaugate = {}
		self._eroareSetari = ''
		self._surseEroare = ''
		self._mizouIntegritate = None
		self._mizouEroare = ''
		self._mizouVerificata = False
		self._zavor = AsteptareZavor(lambda: self.oprit)
		self._registru = None
		self._registruPregatit = False
		self._registruAsteapta = False
		self._registruEroare = ''
		self._registruIncheiat = False
		self._ncamExtern = None
		self._manifeste = None
		self._manifesteAsteapta = False
		self._manifesteIncheiere = False
		self._manifesteEroare = ''
		self._eroareInstalare = ''
		self._pacheteScrise = set()

	def asculta(self, functie):
		if functie not in self._ascultatori:
			self._ascultatori.append(functie)

	def lasa(self, functie):
		if functie in self._ascultatori:
			self._ascultatori.remove(functie)

	def _anunta(self, *date):
		for f in list(self._ascultatori):
			try:
				f(*date)
			except Exception as e:
				_jurnal('ascultatorul lucrarii: %s' % e)

	def titluLucru(self):
		return (_t(self.TITLURI_LUCRU.get(self.plan.get('fel'))) or '%s') % self.plan.get('nume', '')

	def porneste(self):
		if self.faza != 'confirmare':
			return
		self.faza = 'lucru'
		self.ultimaLinie = self.pornita = time.time()
		STARE['lucrare'] = self
		P._INTRERUPTA['text'] = ''       # COR2412A: the web page no longer speaks of the job a power cut stopped
		self.plan.setdefault('titluri', {})
		eroare = _locInstalare(self.radacina, self.plan)
		if eroare:
			self._oprireFaraOpkg(eroare)
			return
		if self.plan.get('ipaudio'):
			from Components import HdsIPAudio
			self._ipaudioAsteapta = True
			self._scrie('pas', _t('Descarc pachetul oficial IPAudioPro...'))
			self._peFir(lambda: HdsIPAudio.descarca(self.plan['ipaudio'], oprit=lambda: self.oprit),
				self._ipaudioPregatit)
			return
		# A fresh plugin index says nothing about the separate VPN indexes.
		# Prepare them once, before opkg resolves even a download-only request.
		if self.plan.get('feed_vpn') or _VPN_DEP.intersection(self.plan.get('dependinte_fisier') or ()):
			self._peFir(_pregatesteFeedVpn, self._dupaFeedVpn)
			return
		self._dupaFeedVpn(False)

	def _dupaFeedVpn(self, activ):
		if self.oprit:
			self._gata(-1)
			return
		if activ and self._dinFeed():
			self._improspateazaListele('vpn')
			return
		if activ and self.plan.get('fel') == 'fisier':
			self.plan['feed_vpn'] = True
		if self._dinFeed() and listeVechiDe(self.radacina):
			self._improspateazaListele('vechi')
			return
		self._pornesteLucrul()

	def _pornesteLucrul(self):
		"""Steps after startup (and after list downloaded again): verify, file libraries, install."""
		if not self._registruPregatit:
			self._registruAsteapta = True
			def pregateste():
				self._registru = RecuperareRegistru(self.radacina, self.plan)
				self._registru.asteptare = self._zavor
				self._registru.pregateste()
				return True
			def pregatit(rez):
				self._registruAsteapta = False
				self._registruPregatit = True
				if rez is not True or self.oprit:
					if not self.oprit:
						self._registruEroare = _t('Registrul extensiei nu a putut fi recuperat. Copia și setările tale sunt păstrate.')
					self._gata(-1)
				else:
					self._pornesteLucrul()
			self._peFir(pregateste, pregatit)
			return
		if self.plan.get('verifica'):
			# 0.6.8: first only download (opkg --download-only), then packages from cache are read for Python 2
			self.etapa = 'verificare'
			self._inainte = self._dinCache()
			self._scrie('pas', _t(TEXT_VERIFICARE))
			scrieJurnal('---- verificare %s' % ' '.join(self.plan.get('verifica')))
			self.ipkg.runCmd(self.plan.get('verifica'))
			return
		if self.plan.get('fel') == 'fisier' and self.plan.get('cale_fisier'):
			# 0.7.8: libraries from our feed required by programs in the file (read over the wire) are placed first, in a separate opkg
			# run (biblioteciPentruFisier); a preinst that searches for OpenSSL 1.x no longer crashes.
			self._scrie('pas', _t(TEXT_VERIFICARE))
			cale = self.plan.get('cale_fisier')
			if self.plan.get('feed_vpn') or listeLipsesc(self.radacina, secunde=LISTE_PROASPETE_S if self.plan.get('dependinte_fisier') else None):
				# TDN2011 (TODO 20.11 18:20, tfrc, Aglare 7.3 theme): with empty or old opkg lists file dependencies are
				# not found and opkg asks for --force-depends; first lists are updated, then proceed as before
				self.etapa = 'liste'
				pastreazaListeleHds()
				scrieJurnal('---- opkg update (listele de pachete lipsesc sau sunt vechi, dependintele fisierului se cauta in ele)', True)
				self.ipkg.startCmd(IpkgComponent.CMD_UPDATE)
				return
			self._peFir(lambda: biblioteciPentruFisier(cale), self._biblioteciCitite)
			return
		self._temaSiInstalarea()

	# ------------------------------------------------------------ extension list downloaded again (ASF0312A)

	def _dinFeed(self):
		# only plans made by planInstalare / planActualizare from the catalog (not drivers, modules, TV guide or IPAudio,
		# written by hand, with other arguments)
		return self.plan.get('din_catalog') is True and self.plan.get('fel') in ('instaleaza', 'actualizeaza') and \
			bool(self.plan.get('pachete')) and not self.plan.get('ipaudio') and not self.plan.get('cale_fisier')

	def _improspateazaListele(self, motiv, cod=None):
		"""opkg update (HD Satelit lists guarded as with any download), then the plan remade from the new list"""
		self._listeMotiv = motiv
		if motiv == '404':
			self._listeReluate = True
			self._listeInainte = (cod, list(self.linii))
		self._scrie('pas', _t(TEXT_VERIFICARE if motiv == 'vpn' else TEXT_LISTE_VECHI if motiv == 'vechi' else TEXT_LISTE_404))
		self.etapa = 'liste_feed'
		self.linii = []
		pastreazaListeleHds()
		scrieJurnal('---- opkg update (%s)' % ('lista mai veche de %d s' % LISTE_PROASPETE_S if motiv == 'vechi' else
			'VPN' if motiv == 'vpn' else 'pachetul din lista nu era pe server; o singura reluare'), True)
		self.ipkg.startCmd(IpkgComponent.CMD_UPDATE)

	def _reiaDupaCerereVeche(self, cod):
		"""Retry once when a stale local request blocks an unrelated installation."""
		if not cod or self.oprit or self._reluatCerereVeche or self.etapa != 'instalare' or \
				self.plan.get('fel') not in ('instaleaza', 'actualizeaza', 'fisier') or P.extragere_esuata(self.linii):
			return False
		O = _vecin('HdsOpkgOrfane')
		cerute = set(self.plan.get('pachete') or ())
		cerute.update(t.get('nume') for t in self.plan.get('tinte') or ())
		cereri = O.fara_sursa(self.linii, cerute)
		blocaje = None
		# A path alone cannot identify the package requested by a local installation.
		if cod in (1, 255) and not self.schimbat and cerute and all(P.nume_valid(n) for n in cerute):
			blocaje = O.cereri_blocate(self.linii)
		if not cereri and not blocaje:
			return False
		self._reluatCerereVeche = True
		self._manifesteAsteapta = True

		def continua(scoase):
			self._manifesteAsteapta = False
			if not scoase or self.oprit:
				self._gata(cod)
				return
			self.linii = []
			self._opkgCuManifeste(self.plan['argumente'])
		self._peFir(lambda: O.curata_cereri(self.radacina, cereri, scrieJurnal, blocaje, cerute), continua)
		return True

	def _reiaDupaListe(self, cod):
		"""True when failed attempt has a missing .ipk on server and we haven't resumed: list is downloaded again"""
		if cod == 0 or self.oprit or self._listeReluate or self._listeProaspete or not self._dinFeed() or \
				not pachetLipsaPeServer(self.linii):
			return False
		scrieJurnal('---- cod %s: pachetul din lista nu e pe server' % cod, True)
		self._improspateazaListele('404', cod)
		return True

	def _planNou(self, catalog):
		"""(plan, error) remade from lists on disk (same packages, targets with current versions): the error belongs to the
		plans (e.g., the extension now requires a newer image, EroareImagine); (None, None) when a package is missing from
		lists or there is nothing left to do"""
		if catalog is None:
			return None, None
		fel, nume = self.plan.get('fel'), self.plan.get('pachete') or []
		if fel == 'instaleaza' and len(nume) != 1:
			return None, None
		pachete = [catalog.pachete.get(n) for n in nume]
		if not pachete or any(p is None for p in pachete):
			return None, None
		if fel == 'instaleaza':
			plan, eroare = planInstalare(catalog, pachete[0])
		else:
			plan, eroare = planActualizare(catalog, pachete)
		if eroare is not None:
			return None, eroare
		if not plan or not plan.get('argumente') or plan.get('fel') != fel:
			return None, None
		return plan, None

	def _dupaListeFeed(self, cod):
		scrieJurnal('---- cod liste %s' % cod, True)
		self.etapa = None
		catalogVechi()
		if self.oprit:
			self._gata(cod)
			return
		radacina = self.radacina

		def citeste():
			# and when opkg update exits with non-zero code (one failed source): plan is remade from lists on disk
			pazesteListeleHds()
			try:
				return self._planNou(P.incarca(radacina))
			except Exception as e:
				_jurnal('lista noua: %s' % e)
				return None, None
		self._peFir(citeste, lambda rez: self._planRefacut(cod, *(rez or (None, None))))

	def _versiuniTinte(self, plan):
		return [(t.get('nume'), t.get('la')) for t in (plan or {}).get('tinte') or []]

	def _planRefacut(self, cod, plan, eroare=None):
		if self.oprit:
			# stopped by user while catalog was being read on thread (stop() has nothing to stop)
			self._gata(-1)
			return
		if self._listeMotiv in ('vechi', 'vpn') and cod == 0:
			self._listeProaspete = True
		if eroare is not None:
			# new list changes plan into one not done here (extension asks for newer image): nothing via opkg, nor
			# old plan (would pull image packages piece by piece)
			self._oprireFaraOpkg(eroare[0])
			return
		if plan is not None and self.plan.get('calibrare_loc'):
			vechi, nou = self.plan['calibrare_loc'], plan.get('calibrare_loc', {})
			if any(vechi.get(k) != nou.get(k) for k in ('unde', 'punct', 'identitate')):
				self._oprireFaraOpkg(_t('Locul instalării s-a schimbat. Apasă din nou pe instalarea semnalelor de calibrare.'))
				return
		if plan is not None and (self.plan.get('loc_stick') or plan.get('loc_stick')):
			# STK0512A: new list chose another location (stick instead of internal memory, another stick): not what user confirmed
			if not _stickAplicatii().locLaFel(self.plan.get('loc_stick'), plan.get('loc_stick')):
				self._oprireFaraOpkg(_t('Locul instalării s-a schimbat. Instalează din nou.'))
				return
		alte_argumente = plan is not None and plan.get('argumente') != self.plan.get('argumente')
		if alte_argumente:
			# command other than the one confirmed by user (other destination, other options): old plan remains
			scrieJurnal('planul din lista noua are alte argumente (%s), ramane cel confirmat' % ' '.join(plan.get('argumente') or ()),
				True)
			plan = None
		la_fel = plan is not None and self._versiuniTinte(plan) == self._versiuniTinte(self.plan)
		if self._listeMotiv == '404' and (plan is None or la_fel):
			# list did not download, package no longer in it or has same version (would fail again): result of failed
			# attempt, with its reason
			codInainte, liniiInainte = self._listeInainte
			self.linii = liniiInainte
			self._notaListe = '' if alte_argumente else _t(TEXT_LISTE_NEDESCARCATE if cod != 0 else TEXT_LISTE_TOT_VECHE
				if la_fel else TEXT_LISTE_FARA_PACHET)
			self._gata(codInainte)
			return
		if plan is not None:
			for k in ('argumente', 'tinte', 'pachete', 'verifica', 'fisiere', 'catalog', 'teme', 'repornire', 'calibrare_loc',
					'loc_stick'):
				if k in plan:
					self.plan[k] = plan[k]
				elif k in ('verifica', 'fisiere', 'catalog', 'teme'):
					self.plan.pop(k, None)
			scrieJurnal('planul refacut din lista noua: %s' % ', '.join('%s %s' % x for x in self._versiuniTinte(self.plan)), True)
		self.linii = []
		self._pornesteLucrul()

	def _oprireFaraOpkg(self, text):
		"""job ends without opkg, with `text` as reason (like verify refusals)"""
		if self._publicare or self.faza == 'gata':
			return
		fel, nume = self.plan.get('fel'), self.plan.get('nume', '')
		scrieJurnal('planul refacut din lista noua nu se face aici: %s' % text, True)
		self.etapa = None
		self._finalizare = True
		self.cod = 'liste'
		self._scrie('eroare', text)
		texte = {'instaleaza': _t('%s nu a fost instalat.'), 'actualizeaza': _t('%s nu a fost actualizat.')}
		rezultat = {'reusit': False, 'titlu': (texte.get(fel) or _t('%s: nu a reușit.')) % nume,
			'stare': text + '\n' + _t('Nu s-a instalat nimic.'), 'culoare': 'rau', 'butoane': [N_('Închide')], 'ales': 0,
			'repornire': False, 'python2': False, 'inlocuitor': None, 'textInlocuitor': '', 'imagine_schimbata': False,
			'cod_opkg': None, 'cod_efectiv': -1}

		def publica():
			self.faza = 'gata'
			self.rezultat = rezultat
			self._anunta('gata', self.cod)
		self._dupaJurnal('---- cod liste', publica, False)

	def _ipaudioPregatit(self, cale):
		from Components import HdsIPAudio
		if self._ipaudioPredat:
			return
		self._ipaudioPredat = True
		self._ipaudioAsteapta = False
		if cale:
			self.plan['ipaudio_cale'] = cale
		if not cale or self.oprit:
			self._scrie('eroare', _t('Pachetul IPAudioPro nu a fost descărcat sau verificat. Încearcă din nou.'))
			self._gata(-1)
			return
		self.plan['argumente'] = opkgArguments('install', [HdsIPAudio.DEPENDINTE, cale], ('--force-reinstall',))
		if not self.plan['argumente']:
			self._gata(-1)
			return
		self._ipaudioAsteapta = True

		def pregateste():
			tranzactie = None
			try:
				if self.oprit:
					return False
				conf = P.citeste_configurarea(self.radacina)
				tranzactie = HdsIPAudio.Tranzactie(self.radacina, conf.status_file, conf.info_dir)
				tranzactie.pregateste(cale, self.plan['ipaudio'], conf.arhitecturi)
				self._ipaudioTranzactie = tranzactie
				return True
			except Exception as e:
				self._ipaudioEroare = str(e)
				if tranzactie is not None:
					try:
						tranzactie.recupereaza()
					except Exception as revenire:
						self._ipaudioEroare += '\n' + str(revenire)
				return False

		def pregatit(bun):
			self._ipaudioAsteapta = False
			if not bun or self.oprit:
				self._ipaudioEroare = self._ipaudioEroare or _t('Instalarea IPAudioPro a fost oprită.')
				self._scrie('eroare', self._ipaudioEroare)
				self._gata(-1)
			else:
				# --force-reinstall applies to every argument, including a helper
				# that may no longer be downloadable from the configured feeds.
				if self._ipaudioTranzactie.dependinteInstalate:
					self.plan['argumente'].remove(HdsIPAudio.DEPENDINTE)
				self._temaSiInstalarea()
		self._peFir(pregateste, pregatit)

	def _temaSiInstalarea(self):
		if self.plan.get('teme') and self.plan.get('cale_fisier'):
			# a theme from a file: image files it overwrites are copied first (on a thread: a theme .ipk
			# has tens of MB unarchived), then install
			self._scrie('pas', _t(TEXT_VERIFICARE))
			cale, radacina = self.plan.get('cale_fisier'), self.radacina
			def pastreaza():
				sursa = P._cale(radacina, cale)
				if not self.plan.get('hds_tema_restaurare') and any(TS.eTema(n) for n in self.plan.get('pachete', ())):
					self._ipkTemaPastrat = False
					try:
						from Components import HdsSkinuri
						self._ipkTema = HdsSkinuri.conservaIpkLocalTema(sursa, radacina, in_asteptare=True)
					except Exception as e:
						scrieJurnal('IPK tema: %s' % type(e).__name__)
				TS.pastreazaDinIpk(sursa, radacina)
			self._peFir(pastreaza, lambda _r: self._instaleaza())
			return
		self._instaleaza()

	def _dupaJurnal(self, linie, publica, sincron=True):
		"""EJL0412A: end line (---- code ...) first on disk, then 'done' state, result and listeners (TV, web
		page). Before, listeners found out it finished when the line was only queued in the background
		writer, so hds-extensii.log read then (System logs, report, web test) did not have it. The writer wait
		runs on a thread (_peFir), not on the enigma2 thread, at most ASTEPTARE_JURNAL_S: a blocked disk does
		not hold the job, the result is published anyway."""
		if self._registru is not None and not self._registruIncheiat:
			# And Python/ABI refusals after download-only bypass _done.
			# Rollback precedes publication of their result.
			self._registruIncheiat = True
			def revino():
				try:
					self._registru.incheie(-1, True)
				except Exception as e:
					scrieJurnal('revenire registru la refuz: %s' % type(e).__name__, True)
			self._peFir(revino, lambda _r: self._dupaJurnal(linie, publica, sincron))
			return
		self._publicare = True
		try:
			scrieJurnal(linie, sincron)
		except Exception as e:
			_jurnal('randul de sfarsit: %s' % type(e).__name__)

		def asteapta():
			scriitor = getattr(P, '_scriitorJurnale', None)
			scris = scriitor.asteapta(ASTEPTARE_JURNAL_S) if scriitor is not None else True
			if self.schimbat:
				# COR2412A: the last thing before the result, after the plugin list was read again: that writes .pyc files, and a
				# power cut 3 s after "done" left them empty
				P.pe_disc(self.radacina)
			return scris

		def dupa(_scris):
			if self.faza != 'gata':       # a single publication, even if clock ticks again
				publica()
		self._peFir(asteapta, dupa)

	def _peFir(self, lucru, apoi):
		"""work() on a separate thread, then after(result) on enigma2 thread (an eTimer collects result, like
		verify); on PC, immediately"""
		stare = {'gata': False, 'rez': None}

		def fir():
			try:
				stare['rez'] = lucru()
			except Exception as e:
				_jurnal('lucrul pe fir: %s' % e)
			stare['gata'] = True
		try:
			from enigma import eTimer
		except ImportError:          # PC tests: immediately
			fir()
			apoi(stare['rez'])
			return
		self._ceas = eTimer()

		def uitaTe():
			if stare['gata']:
				self._ceas.stop()
				apoi(stare['rez'])
			elif self._zavor.de_spus:
				# The same line Ipkg writes while it waits.
				self._zavor.de_spus = False
				self._eveniment(IpkgComponent.EVENT_LINE, _vecin('HdsSurseOpkg').text_asteptare())
		self._ceas.callback.append(uitaTe)
		P._fire.start_new_thread(fir, ())
		self._ceas.start(150, False)

	# ------------------------------------------------------------ libraries of an .ipk file, put first (0.7.8)

	def _biblioteciCitite(self, rez):
		"""biblioteciPentruFisier result on the enigma2 thread: feed packages in a separate opkg run, then the
		file; nothing to add, file as before"""
		rez = rez or {}
		if rez.get('biblioteci'):
			scrieJurnal('biblioteci lipsa cerute de programele din fisier: %s' % ', '.join('%s (%s)' % b for b in rez['biblioteci']),
				True)
		if rez.get('negasite'):
			scrieJurnal('nu sunt in listele opkg descarcate: %s' % ', '.join(rez['negasite']), True)
		a = opkgArguments('install', rez.get('pachete') or ())
		if not rez.get('pachete') or a is None or self.oprit:
			self._temaSiInstalarea()
			return
		self.etapa = 'biblioteci'
		scrieJurnal('---- biblioteci %s' % ' '.join(a), True)
		self._opkgCuManifeste(a)

	def _dupaListe(self, cod):
		"""End of opkg update before a file: unsigned HD Satelit lists are protected like any download,
		then continue with file libraries (and if download failed: file installs as before)"""
		scrieJurnal('---- cod liste %s' % cod, True)
		self.etapa = None
		self.linii = []
		self.schimbat = False
		if self.oprit:
			self._gata(cod)
			return
		cale = self.plan.get('cale_fisier')

		def citeste():
			pazesteListeleHds()
			return biblioteciPentruFisier(cale)
		self._peFir(citeste, self._biblioteciCitite)

	def _dupaBiblioteci(self, cod):
		"""End of library run: file installs even if it failed (as before); its rows and change flag
		do not count towards the file result"""
		scrieJurnal('---- cod biblioteci %s' % cod, True)
		self.etapa = None
		self.linii = []
		self.schimbat = False
		if self.oprit:
			self._gata(cod)
			return
		self._temaSiInstalarea()

	def _instaleaza(self):
		self.etapa = 'instalare'
		# SkinSelector has its own removal flow. Extensions (TV and web) must also remember the selected skin.
		tema = None
		if self.plan.get('fel') == 'sterge' and not self.plan.get('tema'):
			try:
				S = _vecin('HdsSkinuri')
				aleasa = S.curent()
				if aleasa and aleasa != S.DOSAR_IMAGINE:
					tema = aleasa
			except (AttributeError, ImportError):
				pass
		inceputPregatire = time.monotonic()
		scrieJurnal('---- %s %s' % (self.plan.get('fel'), ' '.join(self.plan.get('argumente') or ())), True)
		self._pregatire = True

		def pregateste():
			if self.plan.get('fel') != 'sterge' and NCAM_PACHET in (self.plan.get('pachete') or ()):
				try:
					cale = self.plan.get('cale_fisier')
					cai = [cale] if cale else self._descarcate() if self.plan.get('verifica') else []
					self._ncamExtern = NcamExtern(self.radacina, self.plan).pregateste(cai)
					if self._ncamExtern:
						self._ncamExtern.asteptare = self._zavor
				except Exception as e:
					scrieJurnal('NCam IPK: %s' % type(e).__name__, True)
			if _mizouCerut(self.plan):
				try:
					self._mizouIntegritate = IntegritateMizou(self.radacina, self.plan, lambda: self.oprit)
					self._mizouIntegritate.pregateste()
					if self.oprit:
						raise ValueError('pregatire Mizou oprita')
				except Exception as e:
					self._mizouEroare = _t('Fișierele originale Mizou 6.5.0 nu au putut fi verificate. Instalarea a fost oprită.')
					scrieJurnal('integritate Mizou inainte de opkg: %s' % type(e).__name__, True)
					return self._mizouEroare
			if self.plan.get('fel') != 'sterge' and not self.plan.get('ipaudio') and \
					'enigma2-plugin-extensions-es-iptvplayer' in (self.plan.get('pachete') or []):
				try:
					try:
						from Components import HdsSurseExtensii
					except ImportError:
						import HdsSurseExtensii
					self._surseExtensii = HdsSurseExtensii.Conservare(self.radacina)
					self._surseExtensii.pregateste()
				except Exception as e:
					self._surseEroare = _t('Sursa originală a extensiei nu a putut fi păstrată. Instalarea a fost oprită.')
					scrieJurnal('conservare sursa: %s' % type(e).__name__, True)
					return self._surseEroare
			if self.plan.get('calibrare_loc'):
				from Components import HdsCalibrareMedia
				error = HdsCalibrareMedia.prepareInstall(self.plan, self.radacina)
				if error:return error
			if self.plan.get('loc_stick'):
				# STK0512A: same stick as at confirmation, still good and with space; only now it links (opkg destination)
				try:
					eroare = _stickAplicatii().pregatestePachete(self.plan['loc_stick'], self.radacina)
				except Exception as e:
					scrieJurnal('stickul inainte de opkg: %s' % type(e).__name__, True)
					eroare = _t('Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.')
				if eroare:
					return eroare
				scrieJurnal('instalare pe stick: %s' % self.plan['loc_stick'].get('punct'), True)
			if any(t.get('destinatie') == 'hdsstick' for t in self.plan.get('tinte') or []):
				# STK0612A: any opkg to stick (install, update, delete, calibrate) only with stick mounted, stable
				# link and opkg destination on the stick's real path; otherwise opkg would write to internal
				# memory (space guard)
				eroare = _stickAplicatii().destinatieGata(self.radacina)
				if eroare:
					scrieJurnal('stickul inainte de opkg: destinatia nu e gata', True)
					return eroare
			if self.plan.get('loc_stick') or any(t.get('destinatie') == 'hdsstick' for t in self.plan.get('tinte') or []):
				try:
					self._stickInainte = set(_stickAplicatii().instalate(self.radacina))
				except Exception:
					self._stickInainte = None
			try:
				self.neconfigurateInainte = P.pachete_neconfigurate(self.radacina)
			except Exception:
				self.neconfigurateInainte = None
			if self.neconfigurateInainte:
				scrieJurnal('pachete neconfigurate in receptor (opkg le configureaza din nou la sfarsit): %s' %
					', '.join(self.neconfigurateInainte), True)
			try:
				reparate = reparaScripturiPachete(self.radacina)
				if reparate:
					scrieJurnal('scripturi de pachet fara BOM/CRLF acum: %s' % ', '.join(reparate), True)
				# Older images may already have cached this directory as free of BOM/CRLF.
				_reparaPrermDab(self.plan, self.radacina)
			except Exception:
				_jurnal('scripturile pachetelor nu au putut fi pregatite')
			self._provenienta = None
			if self.plan.get('fel') in ('sterge', 'instaleaza', 'fisier'):
				for target in self.plan.get('tinte') or ():
					try:
						name = target['nume']
						copy = _vecin('HdsExtensiiSetari').Snapshot(self.radacina, name)
						if self.plan['fel'] == 'sterge':
							copy.save()
						elif not target.get('de') and copy.pending() and not versiuneInstalata(name, self.radacina):
							self._setariDeRestaurat[name] = copy
					except Exception as exc:
						scrieJurnal('extension settings: %s' % type(exc).__name__, True)
						# EXD2212A: a removal does not depend on this copy (full flash, a file that cannot be read), as in 0.8.0.
						if self.plan['fel'] != 'sterge':
							self._eroareSetari = _t('Nu am putut restaura setările extensiei. Copia a fost păstrată.')
			if self.plan.get('fel') == 'sterge':
				if tema:
					try:
						pachet = _vecin('HdsTemaExterna').pachetTemaDeSters(tema, self.plan['tinte'], self.radacina)
						if pachet:
							self._temaDeSters = (tema, pachet)
					except Exception as e:
						scrieJurnal('theme manifest: %s' % type(e).__name__, True)
				for target in self.plan.get('tinte') or ():
					try:
						self._beforeRemove[target['nume']] = _pluginFolders(target, self.radacina)
					except (OSError, ValueError):
						pass
				try:
					self._provenienta = ProvenientaExtensii(self.radacina, self.plan)
					self._provenienta.pregateste()
				except Exception as e:
					self._provenienta = None
					scrieJurnal('copia configurarilor inainte de opkg: %s' % e, True)
			scrieJurnal('pregatire %.1f s' % (time.monotonic() - inceputPregatire))
			return True

		def porneste(_gata):
			self._pregatire = False
			if self.plan.get('fel') == 'sterge' and _gata is not True:
				self._eroareSetari = _gata or _t('Nu am putut salva setările. Ștergerea a fost oprită.')
				self._gata(-1)
				return
			if _mizouCerut(self.plan) and (_gata is not True or self._mizouEroare):
				self._mizouEroare = self._mizouEroare or _t('Fișierele originale Mizou 6.5.0 nu au putut fi verificate. Instalarea a fost oprită.')
				self._gata(-1)
				return
			if self._surseEroare:
				self._oprireFaraOpkg(self._surseEroare)
				return
			if self.plan.get('ipaudio') and _gata is not True:
				self._ipaudioEroare = _t('Instalarea IPAudioPro a fost oprită.')
				self._gata(-1)
				return
			if self.plan.get('calibrare_loc') and _gata is not True:
				self._oprireFaraOpkg(_gata or _t('Nu s-a putut verifica locul pentru semnalele de calibrare. Încearcă din nou.'))
				return
			if (self.plan.get('loc_stick') or any(t.get('destinatie') == 'hdsstick' for t in self.plan.get('tinte') or [])) \
					and _gata is not True:
				# STK0612A: updating/deleting from stick also stops without opkg when the stick guard fails
				self._oprireFaraOpkg(_gata or _t('Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.'))
				return
			if self.oprit:
				self._gata(-1)
			else:
				self._opkgPornit = time.monotonic()
				try:
					self._opkgCuManifeste(self.plan.get('argumente'))
				except Exception as e:
					if _mizouCerut(self.plan):
						self._mizouEroare = _t('Fișierele originale Mizou 6.5.0 nu au putut fi verificate. Instalarea a fost oprită.')
						self._gata(-1)
						return
					if not self.plan.get('ipaudio'):
						raise
					self._ipaudioEroare = str(e)
					self._gata(-1)
		self._peFir(pregateste, porneste)

	def _opkgCuManifeste(self, argumente):
		"""Same preparation for feed, local IPK, libraries and delete/autoremove."""
		self._manifesteAsteapta = True
		def pregateste():
			# The separate library step must leave room for the local IPK as well.
			comanda = argumente
			if self.etapa == 'biblioteci':
				comanda = list(argumente) + self.plan['argumente'][1:]
			self._eroareInstalare = _locInstalare(self.radacina, self.plan, comanda)
			if self._eroareInstalare:
				return False
			try:
				self._manifeste = ManifesteInstalate(self.radacina)
				self._manifeste.asteptare = self._zavor
				bun = self._manifeste.pregateste()
			except Exception as e:
				# EXD2212A: opkg does not need the prepared lists. Full flash, an odd row in any installed list: it
				# works as in 0.8.0, so the user can still remove something to make room.
				scrieJurnal('listele instalate raman nepregatite: %s: %s' % (type(e).__name__, e), True)
				self._manifeste, bun = None, True
			if bun is True and not self.oprit and self.plan.get('fel') == 'sterge':
				# A zap or USB event can queue a reinstall as soon as opkg
				# unlinks the executable, before even a working postrm runs.
				try:
					self._semnNavigatorNou = bool(semneazaScoase(self.plan.get('tinte'), self.radacina))
				except Exception as e:
					scrieJurnal('navigator marker before removal: %s' % e, True)
			return bun
		def porneste(bun):
			self._manifesteAsteapta = False
			if self._eroareInstalare:
				self._gata(-1)
				return
			if bun is not True or self.oprit:
				if bun is not True:
					self._manifeste = None  # prepare released the lock; copy remains at conflict
				if not self.oprit:
					self._manifesteEroare = _t('Listele instalate nu au putut fi pregătite. Operația a fost oprită. Copiile existente sunt păstrate pentru reluare.')
				self._gata(-1)
				return
			try:
				self.ipkg.runCmd(argumente)
			except Exception:
				self._gata(-1)
		self._peFir(pregateste, porneste)

	# ------------------------------------------------------------ check for Python 2 (0.6.8)

	def _dinCache(self):
		"""{path: mtime} of .ipk files in opkg cache (where --download-only leaves them, in RAM on the receiver;
		their names: <flag>_<file from feed>)"""
		rez = {}
		try:
			dosar = P._cale(self.radacina, P.citeste_configurarea(self.radacina).cache_dir)
			for n in os.listdir(dosar):
				if n.endswith('.ipk'):
					c = os.path.join(dosar, n)
					try:
						rez[c] = os.path.getmtime(c)
					except OSError:
						pass
		except OSError:
			pass
		return rez

	def _descarcate(self):
		"""plan packages in cache: those named in opkg "Downloading ..." rows, those with names from source
		lists (Filename, even if already in cache) and those new or changed since boot (dependencies; a package
		left over from before, not part of the plan, is not counted)"""
		numite = set(n for n in self.plan.get('fisiere') or () if n)
		for linie in self.linii:
			m = re.match(r'^Downloading (\S+?)\.?$', linie.strip())
			if m:
				numite.add(m.group(1).rsplit('/', 1)[-1])
		rez = []
		for c, t in self._dinCache().items():
			b = os.path.basename(c)
			if any(b == n or b.endswith('_' + n) for n in numite) or self._inainte.get(c) != t:
				rez.append(c)
		return sorted(rez)

	def _dupaDescarcare(self, cod):
		if cod != 0:
			if self._reiaDupaListe(cod):
				return
			# download failed (network, source): nothing installed, reason from opkg rows
			self.etapa = None
			self._gata(cod)
			return
		noi = self._descarcate()
		scrieJurnal('verificare: %d pachete descarcate' % len(noi))
		stare = {'gata': False, 'rez': []}

		teme = self.plan.get('teme')
		radacina = self.radacina

		def lucru():
			try:
				stare['rez'] = [(c, P.H.din_ipk(c)) for c in noi]
			except Exception as e:
				_jurnal('verificarea pachetelor: %s' % e)
			# 0.7.5 (CTU): and downloaded dependencies (an external python3-attrs requested by plugin), also on this thread
			stare['pornire'] = [(c, refuzPornire(c, radacina)) for c in noi]
			if teme:
				# a skin: image files it overwrites, copied before installation (HdsTemeSuprascrise)
				for c in noi:
					try:
						copiate = TS.pastreazaDinIpk(c, radacina)
						if copiate:
							scrieJurnal('tema %s: fisiere ale imaginii copiate inainte: %s' % (os.path.basename(c),
								', '.join(copiate)))
					except Exception as e:
						_jurnal('copia fisierelor temei: %s' % e)
			stare['gata'] = True
		try:
			from enigma import eTimer
		except ImportError:          # PC tests: immediately
			lucru()
			self._verificate(stare['rez'], stare.get('pornire'))
			return
		# reading on a separate thread; result collected by an eTimer on the enigma2 thread (pull, as in HdsLocInregistrari)
		self._ceas = eTimer()

		def uitaTe():
			if stare['gata']:
				self._ceas.stop()
				self._verificate(stare['rez'], stare.get('pornire'))
		self._ceas.callback.append(uitaTe)
		P._fire.start_new_thread(lucru, ())
		self._ceas.start(150, False)

	def _verificate(self, rezultate, pornire=None):
		for cale, v in rezultate:
			if v.python2:
				self._refuzPython2(cale, v)
				return
		for cale, v in rezultate:
			alt = altPythonPachet(cale, v)
			if alt:
				self._refuzAltPython(cale, v, alt)
				return
		for cale, r in pornire or ():
			if r:
				self._refuzPornire(cale, r)
				return
		self._instaleaza()

	def _refuzPornire(self, cale, r):
		"""a downloaded package would replace Python packages the interface starts with: nothing installed, cache cleared"""
		if self._publicare or self.faza == 'gata':
			return
		nume = r.get('pachet') if P.nume_valid(r.get('pachet') or '') else ''
		titlu = (self.plan.get('titluri') or {}).get(nume) or (P.nume_scurt(nume) if nume else self.plan.get('nume', ''))
		scrieJurnal('verificare: %s ar inlocui %s (%s %s, instalat %s, %s)' % (nume, r.get('inlocuit'), r.get('fel'),
			r.get('fisier') or r.get('versiune') or '', r.get('instalata') or '', os.path.basename(cale)))
		self.etapa = None
		self._finalizare = True
		self.cod = 'pornire'
		self._scrie('eroare', textPornire(titlu, r))
		rezultat = {'reusit': False, 'titlu': _t(TITLU_PORNIRE) % titlu, 'stare': _t('Nu s-a instalat nimic.'),
			'culoare': 'rau', 'butoane': [N_('Închide')], 'ales': 0, 'repornire': False, 'python2': False,
			'inlocuitor': None, 'textInlocuitor': ''}

		def publica():
			self.faza = 'gata'
			self.rezultat = rezultat
			try:
				P.curata_cache(self.radacina)
			except Exception as e:
				_jurnal('cache opkg: %s' % e)
			catalogVechi()
			self._anunta('gata', self.cod)
		self._dupaJurnal('---- cod pornire', publica, False)

	def _refuzAltPython(self, cale, v, alt):
		"""a downloaded package has .so modules only for a different Python 3: nothing installed, cache cleared"""
		if self._publicare or self.faza == 'gata':
			return
		control = P.citeste_control_ipk(cale)
		nume = control.get('package', '') if P.nume_valid(control.get('package', '')) else ''
		titlu = (self.plan.get('titluri') or {}).get(nume) or (P.nume_scurt(nume) if nume else self.plan.get('nume', ''))
		scrieJurnal('verificare: %s facut pentru Python %s (%s, %s)' % (nume, alt, v.altpy[0] if v.altpy else '',
			os.path.basename(cale)))
		self.etapa = None
		self._finalizare = True
		self.cod = 'altpython'
		self._scrie('eroare', textAltPython(titlu, alt))
		rezultat = {'reusit': False, 'titlu': _t(TITLU_ALT_PYTHON) % titlu, 'stare': _t('Nu s-a instalat nimic.'),
			'culoare': 'rau', 'butoane': [N_('Închide')], 'ales': 0, 'repornire': False, 'python2': False,
			'inlocuitor': None, 'textInlocuitor': ''}

		def publica():
			self.faza = 'gata'
			self.rezultat = rezultat
			try:
				P.curata_cache(self.radacina)
			except Exception as e:
				_jurnal('cache opkg: %s' % e)
			catalogVechi()
			self._anunta('gata', self.cod)
		self._dupaJurnal('---- cod altpython', publica, False)

	def _refuzPython2(self, cale, v):
		"""a downloaded package is only for Python 2: nothing installed; texts, replacement, cache cleared"""
		if self._publicare or self.faza == 'gata':
			return
		control = P.citeste_control_ipk(cale)
		nume = control.get('package', '') if P.nume_valid(control.get('package', '')) else ''
		titlu = (self.plan.get('titluri') or {}).get(nume) or (P.nume_scurt(nume) if nume else self.plan.get('nume', ''))
		inl, stare = inlocuitor(self.plan.get('catalog'), nume, v.dosare)
		scrieJurnal('verificare: %s %s %s (%s)' % (nume, v.motiv[0], v.motiv[1], os.path.basename(cale)))
		self.etapa = None
		self._finalizare = True
		self.cod = 'python2'
		for t in TEXT_PYTHON2:
			self._scrie('eroare', _t(t))
		m = textMotiv(v.motiv)
		if m:
			self._scrie('eroare', '%s: %s' % (_t('Motivul'), m))
		nota = notaInlocuitor(self.plan.get('catalog'), inl, stare)
		if nota:
			self._scrie('bun', nota)
		instalabil = stare == 'instalabil'
		rezultat = {'reusit': False, 'titlu': _t(TITLU_PYTHON2) % titlu, 'stare': _t('Nu s-a instalat nimic.'),
			'culoare': 'rau', 'butoane': [BUTON_INLOCUITOR, N_('Închide')] if instalabil else [N_('Închide')], 'ales': 0,
			'repornire': False, 'python2': True, 'inlocuitor': inl.nume if instalabil else None,
			'textInlocuitor': _t(BUTON_INLOCUITOR) if instalabil else ''}

		def publica():
			self.faza = 'gata'
			self.rezultat = rezultat
			try:
				P.curata_cache(self.radacina)
			except Exception as e:
				_jurnal('cache opkg: %s' % e)
			catalogVechi()
			self._anunta('gata', self.cod)
		self._dupaJurnal('---- cod python2', publica, False)

	def _scrie(self, fel, text):
		if not text or (self.jurnal and self.jurnal[-1] == (fel, text)):
			return
		self.jurnal.append((fel, text))
		self.jurnal = self.jurnal[-40:]
		if fel == 'pas' and self.faza == 'lucru':
			self.pas = text
		self._anunta('jurnal', fel, text)

	def _eveniment(self, eveniment, parametru):
		if eveniment == IpkgComponent.EVENT_LINE:
			if self.plan.get('fel') != 'sterge' and 'no space left' in parametru.lower():
				self._eroareInstalare = _t('Nu mai este loc pentru instalare. Eliberează spațiu și încearcă din nou.')
			self.ultimaLinie = time.time()
			self.intrebatOprire = False
			self.linii.append(parametru)
			scrieJurnal(parametru)
			fel, text = P.linie_jurnal(parametru, self.plan.get('titluri'), fisier=bool(self.plan.get('cale_fisier')))
			if fel:
				self._scrie(fel, text)
		elif eveniment in (IpkgComponent.EVENT_INSTALL, IpkgComponent.EVENT_UPGRADE, IpkgComponent.EVENT_REMOVE,
				IpkgComponent.EVENT_CONFIGURING):
			self.schimbat = True
			if eveniment in (IpkgComponent.EVENT_INSTALL, IpkgComponent.EVENT_UPGRADE) and P.nume_valid(parametru or ''):
				self._pacheteScrise.add(parametru)
			if eveniment == IpkgComponent.EVENT_CONFIGURING and P.nume_valid(parametru or ''):
				self._configurate.add(parametru)
		elif eveniment == IpkgComponent.EVENT_MODIFIED:
			# a configuration file changed by user: keep theirs (opkg's N answer)
			self._scrie('pas', _t('Se păstrează setările tale din %s') % P._curat(str(parametru), 80))
			self.ipkg.write('N')
		elif eveniment == IpkgComponent.EVENT_DONE:
			if self._manifesteAsteapta or self._finalizare or self.etapa == 'verifica_modul':
				return
			if self._manifeste is not None:
				self._manifesteAsteapta = True
				self._manifesteIncheiere = True
				def termina():
					try:
						self._manifeste.incheie(parametru, self.oprit)
					except Exception as e:
						# EXD2212A: the result is the one of opkg; the copy left behind is put back by the next operation.
						scrieJurnal('listele instalate dupa opkg: %s: %s' % (type(e).__name__, e), True)
					return True
				def terminat(bun):
					self._manifesteAsteapta = False
					self._manifesteIncheiere = False
					self._manifeste = None
					if bun is not True:
						self._manifesteEroare = _t('Listele instalate nu au putut fi pregătite. Operația a fost oprită. Copiile existente sunt păstrate pentru reluare.')
						self._gata(-1)
					else:
						self._eveniment(eveniment, parametru)
				self._peFir(termina, terminat)
				return
			if self._eroareInstalare:
				self._gata(parametru)
			elif self.etapa == 'verificare':
				self._dupaDescarcare(parametru)
			elif self.etapa == 'biblioteci':
				self._dupaBiblioteci(parametru)
			elif self.etapa == 'liste':
				self._dupaListe(parametru)
			elif self.etapa == 'liste_feed':
				self._dupaListeFeed(parametru)
			elif self.etapa == 'configurare_modul':
				self._verificaSocluCA()
				self._configurareModul = parametru == 0
				scrieJurnal('opkg configure: %s' % parametru, True)
				self._gata(self._codInstalareModul)
			elif self.etapa == 'instalare' and self.plan.get('fel') in ('instaleaza', 'actualizeaza', 'fisier'):
				self._dupaInstalare(parametru)
			elif not self._reiaDupaCerereVeche(parametru) and not self._reiaDupaListe(parametru):
				self._gata(parametru)

	def _verificaSocluCA(self):
		# The native listener and its notifier belong to the main loop.
		try:
			from enigma import hdsCheckCAPMTListener
			if not hdsCheckCAPMTListener():
				scrieJurnal('CA PMT listener unavailable after opkg', True)
		except Exception as e:
			scrieJurnal('CA PMT listener check: %s' % type(e).__name__, True)

	def _dupaInstalare(self, cod):
		# Local IPKs have no catalogue category. Check their package name as well.
		module = [t for t in self.plan.get('tinte') or [] if P.nume_valid(t.get('nume')) and
			(t.get('acces') or P.categorie_din_nume(t['nume']) == 'acces')]
		if module:
			self._verificaSocluCA()
		# A request left by an external install is cleared first, then the lists are refreshed.
		if self._reiaDupaCerereVeche(cod) or self._reiaDupaListe(cod):
			return
		tinte = [t for t in module if t.get('la') and t.get('destinatie') != 'hdsstick']
		if not tinte or self.oprit or cod is None or cod < 0:
			self._gata(cod)
			return

		self.etapa = 'verifica_modul'

		def continua(nume):
			if self._finalizare or self.faza != 'lucru':
				return
			if not nume or self.oprit:
				self._gata(cod)
				return
			# One retry, through the same asynchronous opkg and its normal callbacks.
			self._codInstalareModul = cod
			# Only the missing opkg work directory and known old failures can
			# be discounted. Do not mask an unrelated error in a mixed upgrade.
			linii = [s for s in self.linii if not ('No such file or directory' in s and
				re.search(r'/(?:var/volatile/)?tmp/opkg[-.]\S+', s))]
			self._modulRecuperabil = cod == 0 or (cod == 255 and numaiEroriVechi(linii, self.neconfigurateInainte or ()))
			self.etapa = 'configurare_modul'
			self.ultimaLinie = time.time()
			scrieJurnal('opkg configure after %s: %s' % (cod, ', '.join(nume)), True)
			try:
				self.ipkg.runCmd(['configure'] + nume)
			except Exception as e:
				scrieJurnal('opkg configure: %s' % type(e).__name__, True)
				self._configurareModul = False
				self._gata(cod)

		self._peFir(lambda: _A().de_configurat_dupa_255(tinte, self.radacina), continua)

	def secundeFaraRaspuns(self):
		return max(0, int(time.time() - self.ultimaLinie)) if self.faza == 'lucru' else 0

	def poateOpri(self):
		"""opkg does not stop in the middle of an installation (package state would remain mixed); only if it writes
		nothing for a minute (network blocked)"""
		return self.faza == 'lucru' and not self._manifesteIncheiere and (not self._pregatire or self.plan.get('ipaudio') or _mizouCerut(self.plan)) and not self._finalizare and (
			time.time() - self.ultimaLinie > FARA_RASPUNS_S)

	def opreste(self):
		"""Stop opkg (only after one minute without response). First the log row, then the stop: stop() now announces
		the end (EVENT_DONE), so the job moves to 'done'."""
		if not self.poateOpri():
			return False
		self._scrie('eroare', _t('Oprit de tine, după un minut fără răspuns.'))
		try:
			cmd = getattr(self.ipkg, 'cmd', None)
			pid = cmd.getPID() if cmd is not None and cmd.running() else None
			scrieJurnal('oprit de utilizator dupa %d s fara niciun rand de la opkg%s' % (self.secundeFaraRaspuns(),
				('; ' + ceFaceOpkg(pid)) if pid else ''), True)
		except Exception as e:
			_jurnal('starea opkg la oprire: %s' % type(e).__name__)
		self.oprit = True
		if self._manifesteAsteapta or self._registruAsteapta or (self._registru is not None and self._registru.jurnale and self._pregatire):
			return True
		if (self.plan.get('ipaudio') and (self._ipaudioAsteapta or self._pregatire)) or (_mizouCerut(self.plan) and self._pregatire):
			# Link the return to the worker handover; stop() without process would finish before the copy.
			return True
		self.ipkg.stop()
		return True

	def cerereOprire(self):
		"""EXIT on TV during work: 'wait' (still responding), 'ask' (first press after a minute without
		response) or 'stopped' (second)"""
		if self.poateOpri():
			if self.intrebatOprire:
				self.opreste()
				return 'oprit'
			self.intrebatOprire = True
			return 'intreaba'
		return 'asteapta'

	def _gata(self, cod):
		if self._finalizare or self.faza == 'gata':
			return
		if self._manifesteAsteapta:
			self.oprit = True
			return
		if self._registruAsteapta or (self._registru is not None and self._registru.jurnale and self._pregatire):
			self.oprit = True
			return
		if (self.plan.get('ipaudio') and (self._ipaudioAsteapta or self._pregatire)) or (_mizouCerut(self.plan) and self._pregatire):
			self.oprit = True
			return
		self._finalizare = True
		if self._opkgPornit is not None:
			scrieJurnal('opkg incheiat: cod %s, %.1f s' % (cod, time.monotonic() - self._opkgPornit))
			self._opkgPornit = None

		def verifica():
			inceput = time.monotonic()
			cale = self.plan.get('cale_fisier')
			if cod and cale and not self.oprit and P.extragere_esuata(self.linii, cale):
				# The name from control, not the filename (may be renamed).
				pachete = self.plan.get('pachete') or []
				if pachete and P.nume_valid(pachete[0]):
					versiune = self.plan.get('versiune_fisier')
					_vecin('HdsOpkgOrfane').curata_cereri(self.radacina,
						{pachete[0]: versiune}, scrieJurnal)
			if self._manifeste is not None:
				try:
					self._manifeste.incheie(-1, True)
				except Exception:
					self._manifesteEroare = _t('Listele instalate nu au putut fi pregătite. Operația a fost oprită. Copiile existente sunt păstrate pentru reluare.')
				finally:
					self._manifeste = None
			if getattr(self, '_ipkTema', None):
				try:
					from Components import HdsSkinuri
					self._ipkTemaPastrat = HdsSkinuri.confirmaIpkTema(self._ipkTema, self.radacina, cod == 0 and not self.oprit)
				except Exception as e:
					scrieJurnal('IPK tema: %s' % type(e).__name__)
				finally:
					self._ipkTema = None
			if self._registru is not None:
				try:
					self._registru.incheie(cod, self.oprit)
				except Exception as e:
					self._registruEroare = _t('Registrul extensiei nu a putut fi recuperat. Copia și setările tale sunt păstrate.')
					scrieJurnal('recuperare registru: %s' % type(e).__name__, True)
				finally:
					self._registruIncheiat = True
			if self.plan.get('ipaudio'):
				tranzactie = self._ipaudioTranzactie
				try:
					if tranzactie is None:
						self._ipaudioEroare = self._ipaudioEroare or _t('Instalarea IPAudioPro a fost oprită.')
					else:
						self._ipaudioVerificata = tranzactie.incheie(cod if not self.oprit else -1) is True
				except Exception as e:
					self._ipaudioEroare = str(e)
				finally:
					self._ipaudioTranzactie = None
			if self.plan.get('calibrare_loc', {}).get('unde') == 'stick':
				try:
					from Components import HdsAplicatiiStick
					conflicte = HdsAplicatiiStick.reconciliaza(self.radacina)['conflicte']
					assets = 'usr/share/enigma2/hds-calibration'
					acoperite = [p for p in conflicte if p == assets or p.startswith(assets + '/') or assets.startswith(p + '/')]
					if acoperite:
						self._eroareCalibrare = True
						scrieJurnal('Calibrare: fisierele de pe stick sunt acoperite de alt pachet: %s' % ', '.join(acoperite[:5]), True)
				except Exception as e:
					# INS2: result given by opkg; stick check error remains only in log
					scrieJurnal('Calibrare: verificarea stickului: %s' % type(e).__name__, True)
			pe_stick = self.plan.get('fel') != 'sterge' and not self.plan.get('calibrare_loc') and (
				self.plan.get('loc_stick') or any(t.get('destinatie') == 'hdsstick' for t in self.plan.get('tinte') or []))
			if pe_stick and not self._eroareInstalare:
				# STK0512A: links from /usr and /etc to stick, ldconfig, then failed postinsts because they ran before
				# the links (opkg configure); even when opkg exited with error (failed postinst gives code 1)
				try:
					S = _stickAplicatii()
					if S.gasesteStick(self.radacina):
						r = S.dupaPachete(self.radacina)
						self._stickReparat = bool(r['configurate']) and not r['nereusite']
						if self._stickInainte is not None:
							# files of a package brought now outside /usr and /etc do not link (/lib, /sbin: start
							# before stick): package does not work from stick, and job is not reported successful
							noi = set(S.instalate(self.radacina)) - self._stickInainte
							self._stickInAfara = [x for x in r['in_afara'] if x[0] in noi]
						scrieJurnal('stick: %d legaturi noi, configurate %s, nereusite %s, conflicte %s, fara legatura %s' % (
							len(r['puse']), ','.join(r['configurate']) or '-', ','.join(r['nereusite']) or '-',
							','.join(r['conflicte'][:5]) or '-', ','.join('%s:%s' % x for x in r['in_afara'][:5]) or '-'), True)
				except Exception as e:
					scrieJurnal('stick dupa opkg: %s' % type(e).__name__, True)
			# Even a failed postinst can overwrite ALSA. Here only the
			# local copy, before plugin reload. The clock handles the feed.
			try:
				_vecin('HdsAlsa').verifica(self.radacina)
			except Exception as e:
				scrieJurnal('ALSA dupa opkg: %s' % type(e).__name__, True)
			# IPAudioPro (plan['ipaudio']): author's package remains unchanged after opkg, without any correction to its files
			# (QPP0512A 05.12.2026; their license and rule: we do not modify others' plugins)
			ncam, self._ncamExtern = self._ncamExtern, None
			if ncam and cod == 0 and not self.oprit:
				try:
					ncam.incheie()
				except Exception as e:
					scrieJurnal('NCam: %s' % type(e).__name__, True)
			if self.schimbat or cod == 0:
				if self.plan.get('fel') != 'sterge' and not self.plan.get('ipaudio') and not _mizouCerut(self.plan):
					try:
						_vecin('HdsPregatireExtensii').dupaInstalare(self.radacina, self.plan.get('pachete') or [])
					except Exception as eroare:
						scrieJurnal('pregatire extensii: %s' % type(eroare).__name__)
				# Restoration precedes plugin reloading and does not read opkg lists on UI.
				try:
					puse = TS.refa(self.radacina)
					if puse:
						scrieJurnal('fisierele imaginii puse la loc dupa stergerea temei: %s' % ', '.join(puse), True)
				except Exception as e:
					_jurnal('fisierele imaginii: %s' % type(e).__name__)
			try:
				if self._provenienta is not None:
					pas = time.monotonic()
					self._provenienta.incheie(self.oprit, self._configurate)
					scrieJurnal('configurari dupa opkg %.1f s' % (time.monotonic() - pas))
			except Exception as e:
				# INS2 (Rule 0): only in log; result given by opkg and package state
				scrieJurnal('configurarile dupa opkg: %s' % e, True)
			# Even after failed/stopped opkg, the prepared original may be missing from
			# disk. Only the exact manifest allows restoration, without changing opkg code.
			if self._surseExtensii is not None:
				try:
					self._surseEroare = self._surseExtensii.incheie(self.oprit)
				except Exception as e:
					self._surseEroare = _t('Sursa originală a extensiei nu a putut fi restaurată. Copia verificată este păstrată pentru reluare.')
					scrieJurnal('restaurare sursa: %s' % type(e).__name__, True)
			if _mizouCerut(self.plan):
				try:
					if self._mizouIntegritate is None:
						raise ValueError('Mizou nepregatit')
					self._mizouVerificata = self._mizouIntegritate.incheie() is True
				except Exception as e:
					self._mizouEroare = self._mizouEroare or _t('Fișierele Mizou sunt incomplete sau diferite. Copia originală este păstrată pentru reluare.')
					scrieJurnal('integritate Mizou dupa opkg: %s' % type(e).__name__, True)
			pas = time.monotonic()
			goale, incomplete = [], []
			bune, rele = rezultatePachete(self.plan, self.radacina, goale, incomplete, self._semnNavigatorNou)
			if self.plan.get('fel') != 'sterge' and not self._eroareInstalare:
				dep = self._pacheteScrise.difference(t['nume'] for t in (self.plan.get('tinte') or []))
				if dep:
					conf = P.citeste_configurarea(self.radacina)
					for n in dep:
						_inventarPachet(self.radacina, conf, n, goale, strict=False,
							stick='--dest=hdsstick' in (self.plan.get('argumente') or ()))
				if goale:
					self._eroareInstalare = _t('Instalarea este incompletă. Fișierul %s este gol. Verifică spațiul liber și reinstalează extensia.') % goale[0]
			scrieJurnal('rezultate pachete %.1f s' % (time.monotonic() - pas))
			if self.plan.get('fel') == 'sterge' and bune:
				# Retry a failed write and verify the marker before accepting a legacy postrm failure.
				try:
					semnate = semneazaScoase(bune, self.radacina)
					pol = _politicaPluginuri()
					if any(t['nume'] == pol.NAVIGATOR for t in bune):
						self._navigatorScos = pol.navigatorRemoved(self.radacina)
						if self._navigatorScos and (semnate or self._semnNavigatorNou):
							scrieJurnal('scos de om, nu se mai pune singur la loc: %s' % pol.NAVIGATOR, True)
				except Exception as e:
					scrieJurnal('semnul pachetului scos: %s' % e, True)
			try:
				acum = P.pachete_neconfigurate(self.radacina)
			except Exception:
				acum = None
			ajunse = [t['nume'] for t in bune if t.get('ajunsa_pe_stick')]
			if ajunse and not self._eroareInstalare:
				# STK0612A: requested in internal memory, put by opkg on stick: links, opkg configure, then those that do not
				# work from stick (access modules, languages, drivers) move to internal memory, when they fit
				try:
					S = _stickAplicatii()
					r = S.dupaPachete(self.radacina)
					m = S.mutaInterne(self.radacina)
					scrieJurnal('opkg a pus pe stick, nu in memoria interna: %s; legaturi noi %d; mutate in memoria interna: %s; '
						'ramase pe stick: %s' % (', '.join(ajunse), len(r['puse']), ', '.join(m.get('mutate') or []) or '-',
						', '.join('%s (%s)' % x for x in sorted((m.get('ramase') or {}).items())) or m.get('oprit') or '-'), True)
				except Exception as e:
					scrieJurnal('tinte ajunse pe stick: %s' % type(e).__name__, True)
			if self._setariDeRestaurat and not (self.oprit or rele or self._registruEroare or self._manifesteEroare):
				# Use the same verified exceptions as the final result, before loading plugin code.
				old = self.neconfigurateInainte
				if cod == 0 or self._stickReparat or (cod == 255 and self.schimbat and old and acum is not None
						and not set(acum).difference(old) and numaiEroriVechi(self.linii, old)):
					for target in bune:
						copy = self._setariDeRestaurat.get(target['nume'])
						if copy:
							try:
								self._setariAdaugate.update(copy.restore())
							except Exception as exc:
								scrieJurnal('extension settings restore: %s' % type(exc).__name__, True)
								self._eroareSetari = _t('Nu am putut restaura setările extensiei. Copia a fost păstrată.')
			self._pluginWarnings = _pluginWarnings(bune + incomplete, self.radacina,
				self._beforeRemove if self.plan.get('fel') == 'sterge' else None)
			scrieJurnal('verificare dupa opkg %.1f s' % (time.monotonic() - inceput))
			return bune, rele, acum

		self._peFir(verifica, lambda rez: self._gataVerificata(cod, rez))

	def _gataVerificata(self, cod, verificare):
		if self._publicare or self.faza == 'gata':
			return                       # EJL0412A: a late call does not redo the published result
		if self.plan.get('calibrare_loc'):
			from Components import HdsCalibrareMedia
			HdsCalibrareMedia.invalidateMedia()
		self.cod = cod
		fel = self.plan.get('fel')
		nume = self.plan.get('nume', '')
		if self._ipaudioEroare:
			self._scrie('eroare', self._ipaudioEroare)
		if self._surseEroare:
			self._scrie('eroare', self._surseEroare)
		if self._mizouEroare:
			self._scrie('eroare', self._mizouEroare)
		if self._manifesteEroare:
			self._scrie('eroare', self._manifesteEroare)
		if self._eroareInstalare:
			self._scrie('eroare', self._eroareInstalare)
		ales = 0
		trebuieRepornire = False
		if self._setariAdaugate:
			try:
				if self.radacina == '/':
					_vecin('HdsExtensiiSetari').remember(self._setariAdaugate)
			except Exception as exc:
				scrieJurnal('extension settings reload: %s' % type(exc).__name__, True)
				self._eroareSetari = _t('Nu am putut restaura setările extensiei. Copia a fost păstrată.')
			self._setariAdaugate.clear()
		if (self.schimbat or cod == 0) and not self._eroareInstalare:
			self.schimbat = True
			inceput = time.monotonic()
			trebuieRepornire = True if self.plan.get('ipaudio') or _mizouCerut(self.plan) else reincarcaPluginuri(self.plugins)
			if fel != 'sterge' and not self.plan.get('ipaudio') and not _mizouCerut(self.plan):
				try:
					_vecin('HdsPregatireExtensii').pregateste(nou=True)
					_vecin('HdsPregatireExtensii').porneste()
				except Exception:
					pass
			scrieJurnal('reincarcare pluginuri %.1f s' % (time.monotonic() - inceput))
		tinte = self.plan.get('tinte') or []
		bune, rele, acum = verificare if verificare is not None else ([], tinte, None)
		if self._registruEroare or self._manifesteEroare:
			bune, rele = [], tinte
		if self.plan.get('ipaudio') and (not self._ipaudioVerificata or self._ipaudioEroare or self.oprit):
			# Restored copy may have the same version in status; it is not the installation requested now.
			bune, rele = [], tinte
		if _mizouCerut(self.plan) and (not self._mizouVerificata or self._mizouEroare or self.oprit):
			bune = [t for t in bune if t.get('nume') != MIZOU_PACHET]
			rele = [t for t in rele if t.get('nume') != MIZOU_PACHET] + [t for t in tinte if t.get('nume') == MIZOU_PACHET]
		# success: code 0, or all targets done and only previously unconfigured packages (opkg exits with 255 even when only
		# another package's configuration on the receiver fails, left that way from a previous installation: then the
		# requested job was done). A package left unconfigured now, which was not so before (a dependency brought by the
		# job), is a job error.
		tinteFacute = bool(bune) and len(bune) == len(tinte) and not rele
		reusit = cod == 0 and (not tinte or tinteFacute) and not self.oprit
		if self._configurareModul is None and cod == 255 and tinteFacute and self.schimbat and not self.oprit and self.neconfigurateInainte is not None and (
				numaiEroriVechi(self.linii, self.neconfigurateInainte)):
			if acum is not None:
				noi = [n for n in acum if n not in self.neconfigurateInainte]
				reusit = bool(self.neconfigurateInainte) and not noi
				scrieJurnal(('opkg a iesit cu %s, dar toate pachetele cerute s-au facut: lucrarea e reusita; pachete '
					'neconfigurate in receptor (de dinainte): %s' % (cod, ', '.join(acum) or 'niciunul')) if reusit else
					'pachete ramase neconfigurate dupa lucrare (nu erau inainte): %s' % ', '.join(noi), True)
		if not reusit and self._stickReparat and tinteFacute and not self.oprit:
			# STK0512A: opkg exited with error only from postinsts run before stick links; after links,
			# opkg configure finished them and all requested packages are installed (stick opkg base)
			reusit = True
			scrieJurnal('opkg a iesit cu %s din scripturile rulate inaintea legaturilor de pe stick; dupa opkg configure '
				'toate pachetele cerute sunt instalate: lucrarea e reusita' % cod, True)
		if self._configurareModul is not None:
			# Keep the original exit code. Re-read all targets and dependencies before
			# accepting a recovered transaction, including a mixed upgrade.
			reusit = (self._configurareModul and self._modulRecuperabil and tinteFacute and not self.oprit and acum is not None
				and self.neconfigurateInainte is not None and not set(acum).difference(self.neconfigurateInainte))
		postrmAcoperit = False
		if not reusit and fel == 'sterge' and cod != 0 and tinteFacute and self.schimbat and not self.oprit:
			# AS540: hds-navigator 0.7.0-r50..r52 exits with 255 only from postrm (install missing on receiver), after opkg
			# deleted it; the flag postrm was writing was set by semneazaScoase, so the requested deletion was done
			acoperite = [t['nume'] for t in bune if t['nume'] == _politicaPluginuri().NAVIGATOR]
			if self._navigatorScos and numaiPostrmAcoperit(self.linii, acoperite):
				reusit = postrmAcoperit = True
				scrieJurnal('opkg a iesit cu %s numai din postrm-ul pachetului sters (%s); semnul l-a pus imaginea: lucrarea '
					'e reusita' % (cod, ', '.join(acoperite)), True)
		reusit = reusit and not self._eroareSiguranta and not self._eroareCalibrare
		reusit = reusit and not self._surseEroare and not self._eroareInstalare
		if _mizouCerut(self.plan):
			reusit = reusit and self._mizouVerificata and not self._mizouEroare
		if self.plan.get('ipaudio'):
			reusit = reusit and self._ipaudioVerificata and not self._ipaudioEroare
		if self._stickInAfara:
			reusit = False
			pachet, cale = self._stickInAfara[0]
			self._notaListe = _t('%s are fișiere de sistem (%s) care nu merg de pe stick: șterge-l din Extensii și pune-l când '
				'are loc în memoria internă.') % (pachet, cale)
			scrieJurnal('pe stick, cu fisiere fara legatura: %s' % ', '.join('%s:%s' % x for x in self._stickInAfara[:5]), True)
		if tinte and (cod == 0 or self.schimbat) and not self._eroareInstalare:
			# what was done and what was not, package by package, with version (0.6.6)
			facut = {'instaleaza': N_('Instalat: %s'), 'actualizeaza': N_('Actualizat: %s'), 'sterge': N_('Șters: %s')}
			nefacut = {'instaleaza': N_('Nu s-a instalat: %s'), 'actualizeaza': N_('Nu s-a actualizat: %s'),
				'sterge': N_('Nu s-a șters: %s')}
			for t in bune:
				self._scrie('bun', _t(facut.get(fel, '%s')) % numeCuVersiune(t['titlu'], t['de'] if fel == 'sterge' else t['la']))
			for t in rele:
				self._scrie('eroare', _t(nefacut.get(fel, '%s')) % numeCuVersiune(t['titlu'], t['de'] if fel == 'sterge' else t['la']))
		warnings = []
		for package, folder in self._pluginWarnings:
			message = (_t('A rămas dosarul %s.') if fel == 'sterge' else
				_t('%s: lipsește plugin.py sau plugin.pyc.')) % folder
			warnings.append(message)
			self._scrie('eroare', message)
			scrieJurnal('%s: %s' % (package, message), True)
		if reusit:
			if fel in ('instaleaza', 'fisier'):
				try:
					from Components.HdsPluginPolicy import clear
					clear([t['nume'] for t in bune], self.radacina)
				except Exception as error:
					scrieJurnal('optional plugin choices: %s' % error)
			if len(tinte) == 1 and bune:
				# with name and version: "Done. Alfa 2.26.09-11968 was installed."
				t = tinte[0]
				texte = {'instaleaza': _t('Gata. %s a fost instalat.'), 'actualizeaza': _t('Gata. %s a fost actualizat.'),
					'sterge': _t('Gata. %s a fost șters.')}
				titlu = texte.get(fel, _t('Gata. %s')) % numeCuVersiune(t['titlu'],
					versiuneScurta(t['de'] if fel == 'sterge' else t['la']))
			else:
				texte = {'instaleaza': _t('Gata. %s este instalat.'), 'fisier': _t('Gata. %s este instalat.'),
					'actualizeaza': _t('Gata. %s este la zi.'), 'sterge': _t('Gata. %s a fost șters.')}
				titlu = self.plan.get('textGata') or (texte.get(fel) or _t('Gata. %s')) % nume
			stare, culoare = _t('Gata'), 'bun'
			eroareScript = eroareScriptPachet(self.linii) if cod == 0 and fel != 'sterge' else ''
			if eroareScript:
				# row 816: code 0, but extension script wrote an error (e.g., an HTML page instead of the archive)
				self._scrie('eroare', _t('Scriptul extensiei a scris o eroare: %s') % eroareScript)
				scrieJurnal('codul %s, dar scriptul extensiei a scris o eroare: %s' % (cod, eroareScript), True)
			elif self._eroareSetari:
				self._scrie('eroare', self._eroareSetari)
			elif cod == 0 and not warnings:
				self._scrie('bun', _t('Terminat fără erori.'))
			elif cod == 255 and not postrmAcoperit and not self._configurareModul:
				self._scrie('bun', _t('Lucrarea cerută a fost verificată. opkg a raportat 255; existau deja pachete neconfigurate.'))
			butoane = [N_('Închide')]
			if trebuieRepornire and fel != 'sterge':
				# new extension appears in list (and starts) only after interface restart; chose Later: an OK
				# pressed during installation (to see if it finished) does not restart the interface
				butoane = [N_('Repornește interfața'), N_('Mai târziu')]
				ales = 1
				stare = _t('Schimbările se văd după repornirea interfeței.') if fel == 'actualizeaza' else \
					_t('Extensia apare în listă după repornirea interfeței.')
				culoare = 'chihlimbar'
			elif self.plan.get('repornire'):
				butoane = [N_('Închide'), N_('Repornește interfața')]
				stare = _t('Unele schimbări se văd după repornirea interfeței.')
			elif fel == 'instaleaza' and any(t['acces'] for t in bune):
				# a new access module: does not start by itself, choose from modules screen
				stare = _t('Îl pornești din ecranul modulelor.')
			if eroareScript:
				stare = _t('Extensia e pusă, dar scriptul ei a scris o eroare: poate nu merge.')
				culoare = 'chihlimbar'
			if self._eroareSetari:
				stare, culoare = self._eroareSetari, 'chihlimbar'
		else:
			motiv = P.motiv_eroare(self.linii, fisier=bool(self.plan.get('cale_fisier')))
			detaliu = P.detaliu_descarcare(self.linii, getattr(self.plan.get('catalog'), 'configurare', None))
			if detaliu:
				motiv += '\n' + detaliu
			if self._notaListe:
				motiv += '\n' + self._notaListe
			elif self._notaListe is None and self._listeMotiv == '404':
				motiv += '\n' + _t(TEXT_LISTE_A_DOUA)
			if self.oprit:
				motiv = _t('Oprit după un minut fără răspuns. Verifică legătura la internet.')
			elif cod == -1 and not self.linii and not self.program():
				motiv = _t('Instalarea extensiilor nu este disponibilă în această imagine.')
			texte = {'instaleaza': _t('%s nu a fost instalat.'), 'fisier': _t('%s nu a fost instalat.'),
				'actualizeaza': _t('%s nu a fost actualizat.'), 'sterge': _t('%s nu a fost șters.')}
			titlu = (texte.get(fel) or _t('%s: nu a reușit.')) % nume
			if cod == 255 and tinteFacute:
				titlu = _t('Lucrarea pentru %s s-a încheiat cu erori.') % nume
			motiv = self._registruEroare or self._ipaudioEroare or self._surseEroare or self._mizouEroare or motiv
			stare, culoare = self._eroareInstalare or self._eroareSetari or motiv, 'rau'
			butoane = [N_('Închide')]
		if warnings and (reusit or (cod == 0 and not self.oprit and len(tinte) == 1 and rele)):
			stare, culoare = warnings[0], 'chihlimbar' if reusit else 'rau'
			if fel != 'sterge':
				affected = {name for name, folder in self._pluginWarnings}
				if len(affected) == 1:
					target = next(t for t in tinte if t['nume'] in affected)
					titlu = _t('Extensie incompletă: %s') % target['titlu']
					butoane, ales = [N_('Închide'), N_('Șterge')], 0
					if trebuieRepornire and len(tinte) > 1:
						butoane.append(N_('Repornește interfața'))
				else:
					titlu = _t('Poți șterge extensiile incomplete din Instalate.')
		# 0.7.7 (UPD, TODO 16.11 00:10): image program changed on disk under the interface (job pulled
		# enigma2-hdsatelit, or someone else changed it before): only interface restart, on TV the only one
		# (Screens/HdsExtensii.HdsExtensiiActiune), and after a failed job (at boot enigma2.sh finishes what remained)
		self.imagineSchimbata = (self.schimbat or cod == 0) and imagineSchimbata()
		if self.imagineSchimbata:
			butoane, ales = [N_('Repornește interfața')], 0
			stare, culoare = _t(TEXT_IMAGINE_SCHIMBATA), 'chihlimbar'
		if fel == 'sterge' and self._temaDeSters and self.schimbat:
			tema, pachet = self._temaDeSters
			if any(t['nume'] == pachet for t in bune):
				try:
					# Recheck selection on the UI thread, after opkg verification and any concurrent web change.
					T = _vecin('HdsTemaStergere')
					if _vecin('HdsSkinuri').curent() == tema and T.dupaPachet(tema):
						mesaj = _t('Tema %s a fost ștearsă. La repornirea interfeței se activează HD Satelit.') % tema
						self._scrie('bun', mesaj)
						if reusit and not self.imagineSchimbata:
							stare = mesaj
							butoane = [N_('Închide'), N_('Repornește interfața')]
						if self.din_web:
							T.anuntaPeTv(mesaj)
				except Exception as e:
					scrieJurnal('theme after removal: %s' % type(e).__name__, True)
		rezultat = {'reusit': reusit, 'titlu': titlu, 'stare': stare, 'culoare': culoare, 'butoane': butoane,
			'ales': ales, 'repornire': 'Repornește interfața' in butoane, 'imagine_schimbata': self.imagineSchimbata,
			'cod_opkg': cod, 'cod_efectiv': 0 if reusit else (cod or -1)}
		if 'Șterge' in butoane:
			rezultat['propune_stergere'] = self._pluginWarnings[0][0]
			rezultat['text_stergere'] = _t('Șterge')
		if self.imagineSchimbata:
			# 0.7.8 (RIA): like after Software Update, even when job is started from web page or window closed:
			# restart alone with countdown on TV (or question, on No), in standby without message
			# (Components/HdsActualizari.reporneste_dupa_extensii); TV window no longer starts its clock
			try:
				f = getattr(_A(), 'reporneste_dupa_extensii', None)
				rezultat['repornire_singura'] = bool(f is not None and f())
			except Exception as e:
				_jurnal('repornirea dupa programul imaginii schimbat: %s' % e)
		if reusit and cod != 0:
			linie = '---- cod 0 (opkg: %s; tintele cerute verificate)' % cod
		elif not reusit and cod == 0:
			linie = '---- cod -1 (opkg: 0; lucrare neverificata)'
		else:
			linie = '---- cod %s' % cod

		def publica():
			self.faza = 'gata'
			self.rezultat = rezultat
			if reusit and not self._eroareSetari:
				for copy in self._setariDeRestaurat.values():
					if not copy.restored:
						continue
					try:
						os.unlink(copy.path)
					except OSError as exc:
						scrieJurnal('extension settings cleanup: %s' % type(exc).__name__)
			self._setariDeRestaurat.clear()
			# Only clean up a local theme in /tmp after its recovery copy is available.
			if reusit and fel == 'fisier' and getattr(self, '_ipkTemaPastrat', True) and stergeIpkDinTmp(self.plan.get('cale_fisier'), self.radacina):
				scrieJurnal('fisierul instalat sters din /tmp: %s' % posixpath.basename(self.plan.get('cale_fisier')))
			# packages downloaded by opkg no longer needed (cache is in RAM): deleted now, not at restart (0.6.6)
			if self.plan.get('ipaudio_cale'):
				try:
					os.unlink(self.plan.pop('ipaudio_cale'))
				except OSError:
					pass
			try:
				n = P.curata_cache()
				if n:
					scrieJurnal('cache opkg: %s pachete sterse' % n)
			except Exception as e:
				_jurnal('cache opkg: %s' % e)
			catalogVechi()
			self._anunta('gata', cod)
			if self.schimbat and fel != 'sterge':
				# 0.7.4: what was installed may request a port that another service has (Components/HdsPorturi.py)
				try:
					from Components import HdsPorturi
					HdsPorturi.dupa_schimbare()
				except Exception:
					pass
		self._dupaJurnal(linie, publica)


def pornesteLucrarea(plan, plugins=None, din_web=True):
	"""Plan job, started now (web page; screen starts its job after confirmation on TV)"""
	l = Lucrare(plan, plugins=plugins, din_web=din_web)
	l.porneste()
	return l


# ---------------------------------------------------------------- web page catalog

def catalogVechi():
	_CATALOG['vechi'] = True


def _semn(catalog):
	"""what changed in opkg files (configuration, lists, package state): stat only, no reading"""
	conf = catalog.configurare if catalog is not None else P.Configurare()
	parti = []
	for cale in ('/etc/opkg', conf.status_file, conf.lists_dir,
			P.DOSAR_PLUGINURI + 'Extensions', P.DOSAR_PLUGINURI + 'SystemPlugins'):
		try:
			parti.append(os.stat(cale).st_mtime)
		except OSError:
			parti.append(None)
	try:
		for nume in sorted(os.listdir(conf.lists_dir))[:64]:
			try:
				parti.append((nume, os.stat(os.path.join(conf.lists_dir, nume)).st_mtime))
			except OSError:
				pass
	except OSError:
		pass
	return tuple(parti)


def semnCatalog(catalog):
	"""Catalog opkg file flag (stat only): changes after an install, delete, new source or list,
	done from TV, web page or another program. TV screen remembers it on read and checks it from
	time to time (Screens/HdsExtensii.py, _verificaSchimbari)."""
	return _semn(catalog)


# PLG1512A (15.12.2026; Eduard 11:29: plugin list in minutes; Eduard 14.12 20:32: boot prepares everything before
# interface): on Zgemma H8.2H Plus first opening of Extensions after boot waited ~27 s for first catalog read ("Loading
# extension list..."), out of 58 s it took until the list. Now read starts in boot stage (Components/HdsEtapaPornire:
# "extensii_pornire", then "extensii" at the end, which waits for it), on a thread, and catalog is remembered
# for screen and page (FIR1512A's publicaCatalog, when it exists; otherwise _CATALOG, as web page). First
# opening shows it instantly (HdsExtensii: catalogPublicat), then checks it on a thread, like at second opening.
_PREGATIRE = {'pornit': False, 'gata': False, 'inceput': 0.0, 'durata': None, 'publicat': False}


def pregatesteCatalogul(incarca=None):
	"""PLG1512A: starts catalog read on a thread only once (HdsPachete.incarca, files only) and remembers it at the
	end, only if opkg files did not change while reading (same flag before and after) and no opkg command started
	in the meantime (same generation). Returns immediately; False when already started."""
	if _PREGATIRE['pornit']:
		return False
	_PREGATIRE['pornit'] = True
	_PREGATIRE['inceput'] = time.time()
	generatie = P._generatie_strofe

	def fa():
		try:
			c0 = P.Catalog()
			c0.configurare = P.citeste_configurarea()
			inainte = _semn(c0)
			c = (incarca or P.incarca)()
			dupa = _semn(c)
			if inainte == dupa and generatie == P._generatie_strofe:
				publica = globals().get('publicaCatalog')
				if publica is not None:
					_PREGATIRE['publicat'] = bool(publica(c, dupa, generatie))
				else:
					# read generation, as in publicaCatalog: first opening takes it only if no opkg command started
					_CATALOG.update(catalog=c, semn=dupa, vechi=False, generatie=generatie)
					_PREGATIRE['publicat'] = True
		except Exception as eroare:
			_jurnal('catalogul pregatit la pornire: %r' % (eroare,))
		finally:
			_PREGATIRE['durata'] = time.time() - _PREGATIRE['inceput']
			_PREGATIRE['gata'] = True
			_jurnal('catalogul pregatit la pornire: %s in %.1f s' % ('tinut minte' if _PREGATIRE['publicat'] else 'netinut',
				_PREGATIRE['durata']))
	try:
		P._fire.start_new_thread(fa, ())
	except Exception as eroare:
		_jurnal('catalogul pregatit la pornire: firul nu a pornit: %r' % (eroare,))
		_PREGATIRE['gata'] = True
	return True


def asteaptaCatalogul(termen):
	"""PLG1512A: boot stage (main thread, when no one presses keys) waits for read started by
	pregatesteCatalogul at most `termen` seconds, sleeping (read thread has all CPU); True when ready. What doesn't
	finish by then continues on thread and is remembered when ready."""
	sfarsit = time.time() + max(0.0, termen)
	while _PREGATIRE['pornit'] and not _PREGATIRE['gata'] and time.time() < sfarsit:
		time.sleep(0.02)
	return _PREGATIRE['gata']


def catalogLaZi():
	"""catalog remembered if still up to date, otherwise None (page reads it again with incarcaCatalog, on a thread)"""
	c = _CATALOG['catalog']
	if c is None or _CATALOG['vechi']:
		return None
	if _semn(c) != _CATALOG['semn']:
		return None
	return c


def incarcaCatalog(incarca=None):
	"""reads catalog (HdsPachete.incarca: files only, can be on a separate thread) and remembers it"""
	_CATALOG['vechi'] = False
	generatie = P._generatie_strofe
	# catalogPublicat does not give old catalog while new one is being read (its generation is set with it)
	_CATALOG['generatie'] = None
	c = (incarca or P.incarca)()
	_CATALOG['semn'] = _semn(c)
	_CATALOG['catalog'] = c
	_CATALOG['generatie'] = generatie
	return c


def publicaCatalog(catalog, semn, generatie):
	"""FIR1512A (15.12.2026): catalog read by Extensions screen on a worker (file flag unchanged during read)
	remains remembered for web page (catalogLaZi) and for next screen opening (catalogPublicat).
	No, if an opkg command started in the meantime (different generation). Called from worker: assignments
	only, no disk."""
	if catalog is None or semn is None or generatie != P._generatie_strofe:
		return False
	_CATALOG.update(catalog=catalog, semn=semn, generatie=generatie, vechi=False)
	return True


def catalogPublicat():
	"""FIR1512A: (catalog, flag) remembered, without any disk read (for interface thread), or None when there
	is none or when an opkg job made it old. Whoever shows it checks its flag on a thread (HdsExtensii
	_pornesteSemnFir), and when files changed reads it again on the thread."""
	c = _CATALOG['catalog']
	if c is None or _CATALOG['vechi'] or _CATALOG['semn'] is None:
		return None
	if _CATALOG.get('generatie') != P._generatie_strofe:
		return None
	return c, _CATALOG['semn']


def _pluginuri(n):
	"""one plugin, 2 plugins, 20 plugins (state of a feed in Sources file), with language plural forms"""
	try:
		from Components.HdsImportSurse import ngettext
		return ngettext("%d plugin", "%d pluginuri", n) % n
	except ImportError:
		pass
	if n == 1:
		return _t("un plugin")
	return _t("%d pluginuri") % n


def _pachete_sursa(n):
	"""one package, 2 packages, 20 packages (extension source list); in another language, its plural forms (ngettext from
	Components/HdsImportSurse.py, which without translation keeps the Romanian rule)"""
	try:
		from Components.HdsImportSurse import ngettext
		return ngettext("%d pachet", "%d pachete", n) % n
	except ImportError:
		pass
	if n == 1:
		return _t("un pachet")
	return _t("%d pachete") % n
