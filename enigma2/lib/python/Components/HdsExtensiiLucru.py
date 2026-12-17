# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Logica gestionarului de extensii, comuna ecranului de pe televizor (Screens/HdsExtensii.py) si paginii web
/extensions (Plugins/Extensions/HdsWebControl/extensii_web.py). Doar in imaginea HDSatelit.

Datele (catalogul din fisierele opkg, sursele, fisierele .ipk, iesirea opkg pe romaneste) sunt in
Components/HdsPachete.py. Aici sunt cele care stateau in ecran si de care are nevoie si pagina:
 - randurile filelor (Pe receptor, Actualizari, categoriile, Surse, cautarea) si textele fiecarui rand: titlul,
   insigna, detaliile, tastele (actiunile) lui; randul cautarii in retea si fila Din fisier tin de starea cautarii
   fiecarui capat;
 - planurile confirmarilor: intrebarea, randurile, argumentele opkg (instalare, actualizare, stergere, fisier .ipk);
   nota despre sursele externe o scrie fiecare capat din surseExterne();
 - sursele adaugate si sterse de utilizator; fila Surse arata feedurile, nu sursele opkg una cate una (0.6.6): un
   rand "HD Satelit" pentru toate sursele HD Satelit (arhitecturile si canalul de proba
   sunt numai in detalii), un rand "Pluginuri externe" pentru feedul de pe moneasoftware.com
   (Components/HdsPluginuriExterne.py), apoi sursele adaugate de om (si alte surse), fiecare pe randul ei;
 - descarcarea listei (opkg update) si lucrarea opkg (Lucrare: progres, jurnal scurt, raspunsul N la fisierele de
   configurare schimbate, reincarcarea pluginurilor, textele de la sfarsit, oprirea dupa un minut fara raspuns). Cate
   una odata in tot procesul: ce porneste pagina vede si televizorul, si invers. Iesirea opkg intreaga merge in
   /home/root/logs/hds-extensii.log (memoria interna: ramane dupa repornire, o vad Jurnalele sistemului; rotit). O
   lucrare e reusita cand codul opkg e 0 SAU cand toate tintele ei s-au facut (versiunea ceruta instalata, pachetul
   sters): opkg iese cu 255 si cand cade numai configurarea altui pachet din receptor, ramas neconfigurat;
 - catalogul tinut minte pentru pagina (citit din nou numai dupa o schimbare).
opkg porneste numai prin Components/Ipkg.py (lista de argumente, nume verificate, fara shell). Pluginurile
(PluginComponent) si caile se cer numai in functii, ca probele de pe PC sa incarce modulul singur."""
import os
import posixpath       # caile pluginurilor sunt ale receptorului (si in probele de pe PC)
import re
import time
import hashlib
import json
import shlex
import shutil
import stat
import tempfile

try:
	from Components import HdsPachete as P
except ImportError:  # probe pe PC: modulul incarcat singur, din dosarul Components
	import HdsPachete as P
try:
	from Components import HdsPluginuriImagine as I
except ImportError:  # probe pe PC
	import HdsPluginuriImagine as I
try:
	from Components.Ipkg import IpkgComponent, opkgArguments, opkgProgram
except ImportError:  # probe pe PC
	from Ipkg import IpkgComponent, opkgArguments, opkgProgram
try:
	from Components import HdsTemeSuprascrise as TS
except ImportError:  # probe pe PC
	import HdsTemeSuprascrise as TS

JURNAL_OPKG = P.DOSAR_JURNALE + '/hds-extensii.log'
FARA_RASPUNS_S = 60              # dupa atata timp fara niciun rand de la opkg se poate opri lucrarea
ASTEPTARE_JURNAL_S = 2           # EJL0412A: cat asteapta (pe un fir, nu pe interfata) randul de sfarsit pe disc

# starea comuna a procesului: ultima descarcare a listei (automata sau ceruta), rezultatul ei, lucrarea curenta
STARE = {'ultima_descarcare': 0, 'descarcare': None, 'lucrare': None}
# descarcarile listei care ruleaza (pornite de ecran sau de pagina, si cele ramase dupa inchiderea ecranului): tinute
# aici pana se termina, altfel colectorul de cicluri putea sterge IpkgComponent, iar destructorul lui
# eConsoleAppContainer omora opkg la jumatatea listei
_descarcari = []
# catalogul paginii web: tinut minte, citit din nou dupa o schimbare (lucrare, lista, sursa) sau cand fisierele opkg
# s-au schimbat de altundeva
_CATALOG = {'catalog': None, 'semn': None, 'vechi': True, 'generatie': None}


def _jurnal(text):
	print('[HdsExtensii] %s' % text)


def N_(text):
	"""Marcaj pentru xgettext (--keyword=N_), fara efect: textul se traduce la folosire."""
	return text


def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi pe PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _vecin(nume):
	"""un modul Hds din acelasi dosar (Components): pe receptor din pachet; pe PC din sys.path sau, cand o proba incarca
	acest fisier singur, chiar din dosarul lui"""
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
	"""Components/HdsPluginuriExterne (feedul pluginurilor externe), incarcat la prima folosire"""
	if 'X' not in _VECINI:
		_VECINI['X'] = _vecin('HdsPluginuriExterne')
	return _VECINI['X']


def _S():
	"""Components/HdsSursaPachet (descarcarea sursei unui plugin), incarcat la prima folosire"""
	if 'S' not in _VECINI:
		_VECINI['S'] = _vecin('HdsSursaPachet')
	return _VECINI['S']


def __getattr__(nume):
	# L.X si L.S pentru ecranul de pe televizor si pagina web (aceleasi module)
	if nume == 'X':
		return _X()
	if nume == 'S':
		return _S()
	raise AttributeError(nume)


# eticheta filei Surse, aceeasi pe televizor si in pagina web (tradusa la folosire)
ETICHETA_SURSE = N_('Extension sources')
ETICHETA_FISIERE = N_('Instalează de pe stick')
TEXT_FARA_FISIERE = N_('Pune fișierul .ipk pe stick sau în /tmp prin FTP. '
	'Lista se reface singură când introduci stickul.')
# pluginul din feedul Monea Software care adauga singur mai multe surse; randul despre el apare in Surse feeduri numai
# cand pachetul chiar se poate lua (Eduard, 04.11.2026)
PACHET_FEEDURI = 'enigma2-plugin-extensions-hdsfeeduri'
PACHET_YOUTUBE = 'enigma2-hdsatelit-youtube'
DESCRIERE_YOUTUBE = N_('YouTube fără cont, pe ecranul HD Satelit: recomandate, căutare, în direct.')
# feedurile din fila Surse (0.6.6): toate sursele HD Satelit intr-un rand, feedul pluginurilor externe in altul
FEED_HDS = 'hds'
FEED_EXTERN = 'externe'
ETICHETA_EXTERNE = N_('Monea Software (pluginuri externe)')
# textul feedului extern, in detaliile randului lui, pe televizor si in pagina web
TEXT_EXTERNE = N_('Feed întreținut și oferit de Monea Software (moneasoftware.com), care se ocupă de pluginuri și de tot '
	'ce e nevoie pentru ele. Vrei și alte pluginuri aici? Scrie la contact@moneasoftware.com.')
# nota confirmarii si a detaliilor unui pachet din feedul extern (in locul frazei "nu este verificat de HD Satelit", care
# ramane pentru sursele adaugate de om si pentru celelalte surse)
NOTA_EXTERNE = N_('Vine din feedul pluginurilor externe, întreținut de Monea Software (moneasoftware.com).')
# categoriile care nu cer repornirea interfetei dupa instalare (0.6.6: si modulele de acces conditionat, pornite si
# alese din ecranul lor, fara interfata)
FARA_REPORNIRE_INSTALARE = ('extensions', 'picons', 'settings', 'acces')
FARA_REPORNIRE_SCHIMBARE = ('acces',)


# ---------------------------------------------------------------- texte mici

def scurt(text, maxim):
	text = text or ''
	return text if len(text) <= maxim else text[:maxim - 1].rstrip('-_. ') + '…'


def etichetaLoc(cale, retea=False):
	"""de unde e un fisier .ipk: stick, disc, retea sau memoria receptorului (`retea`: gasit la cautarea in retea)"""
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
	# etichetaLoc da cheia (romaneasca, N_); textul se traduce aici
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
	"""de cand e lista descarcata a sursei (azi, 14:32), '' daca nu e"""
	try:
		cale = os.path.join(catalog.configurare.lists_dir, nume)
		if os.path.isfile(cale):
			return P.text_varsta(os.path.getmtime(cale))
	except Exception:
		pass
	return ''


# ---------------------------------------------------------------- sursele

def felFeed(catalog, nume, adresa):
	"""FEED_HDS, FEED_EXTERN sau None (o sursa adaugata de om sau alta sursa: rand separat in fila Surse). O sursa
	adaugata de om ramane a lui, chiar cu adresa unui feed cunoscut (asa o poate sterge)."""
	if catalog.configurare.e_a_utilizatorului(nume):
		return None
	# intai feedul extern: rezerva lui sta pe stb.hdsatelit.com (0.7.4), dar ramane feedul extern, nu cel HD Satelit
	if _X().e_feed_extern(adresa):
		return FEED_EXTERN
	if P.sursa_hdsatelit(adresa):
		return FEED_HDS
	return None


class Feed(object):
	"""un rand din fila Surse care tine mai multe surse opkg (cate una pe arhitectura si canal)"""
	__slots__ = ('id', 'surse')

	def __init__(self, id_, surse):
		self.id = id_
		self.surse = surse              # [(nume, adresa)] in ordinea din configurare

	def nume(self):
		return [n for n, _a in self.surse]


def feeduri(catalog):
	"""[Feed] ale filei Surse, in ordine: HD Satelit, Pluginuri externe (numai cele care au macar o sursa)"""
	grupe = {FEED_HDS: [], FEED_EXTERN: []}
	for nume, adresa in catalog.configurare.surse:
		f = felFeed(catalog, nume, adresa)
		if f is not None:
			grupe[f].append((nume, adresa))
	return [Feed(i, grupe[i]) for i in (FEED_HDS, FEED_EXTERN) if grupe[i]]


def surseSingure(catalog):
	"""sursele care au rand propriu in fila Surse: cele adaugate de om si cele care nu tin de un feed cunoscut"""
	return [(n, a) for n, a in catalog.configurare.surse if felFeed(catalog, n, a) is None]


def numeFeed(f):
	return 'HD Satelit' if f.id == FEED_HDS else _t(ETICHETA_EXTERNE)


def sursa(catalog, nume):
	"""(eticheta scurta, adresa, e HD Satelit) a unei surse din configurare"""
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
	"""randul de sub numele unui pachet: de unde vine, apoi descrierea scurta"""
	if sursa_ and text:
		return '%s · %s' % (sursa_, text)
	return sursa_ or text or ''


def dinFeedulExtern(catalog, p):
	return p is not None and bool(p.sursa) and felFeed(catalog, p.sursa, catalog.configurare.adresa(p.sursa)) == FEED_EXTERN


def sursaPachet(catalog, p, calePlugin=''):
	"""Fara pachet opkg, numai inventarul imaginii poate dovedi provenienta."""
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
	"""[(numele sursei, adresa scurtata sau '')] pentru pachetele din surse externe, fara repetari; fiecare capat isi
	scrie nota din ele. Adresa e scurtata: nota are doua randuri pe televizor."""
	rez = []
	for p in pachete:
		_s, adresa, hds = sursaPachet(catalog, p)
		if not hds and p is not None and p.sursa and not dinFeedulExtern(catalog, p):
			x = (p.sursa, P._curat(adresa, 70) if adresa else '')
			if x not in rez:
				rez.append(x)
	return rez


def notaFeedExtern(catalog, pachete):
	"""nota pentru pachetele din feedul pluginurilor externe (cand nu e niciunul din alte surse externe), altfel ''"""
	if any(dinFeedulExtern(catalog, p) for p in pachete) and not surseExterne(catalog, pachete):
		return _t(NOTA_EXTERNE)
	return ''


def culoareNota(catalog, pachete):
	"""verde cand totul vine din sursa HD Satelit sau din feedul pluginurilor externe, altfel chihlimbar"""
	if pachete and all(p.sursa and (sursaPachet(catalog, p)[2] or dinFeedulExtern(catalog, p)) for p in pachete):
		return 'bun'
	return 'chihlimbar'


def adaugaSursa(catalog, nume, adresa):
	"""Scrie sursa noua in fisierul utilizatorului (dupa intrebare). None sau textul erorii."""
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
	"""Scoate sursa din fisierul utilizatorului si sterge lista ei descarcata. None sau textul erorii."""
	surse = [s for s in P.citeste_surse_utilizator() if s[0] != nume]
	eroare = P.scrie_surse_utilizator(surse)
	if eroare:
		return eroare
	# lista veche a sursei nu mai foloseste la nimic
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


# ---------------------------------------------------------------- filele si randurile lor

# randurile care numara si se filtreaza ca extensii; 'indisponibil' = ('indisponibil', randul din indisponibile(), pachetul sau None)
RANDURI_CU_PACHET = ('plugin', 'pachet', 'indisponibil')


def pachetPlugin(catalog, plugin):
	cale = getattr(plugin, 'path', None)
	if not cale:
		return None
	return catalog.pachet_pentru_dosar(posixpath.normpath(cale))


def pluginPentru(pluginuri, p, plugins=None):
	"""Pluginul de deschis pentru un pachet instalat: randul lui din Extensii (unulPePlugin), nu o unealta interna a lui din
	meniul extensiilor (AJPanel: „Deschide” pornea File Manager, prima lui intrare din lista comuna)."""
	if not p.dosar_plugin:
		return None
	dosar = posixpath.normpath(p.dosar_plugin)
	ale_lui = [x for x in pluginuri if posixpath.normpath(getattr(x, 'path', '') or '') == dosar]
	return unulPePlugin(ale_lui, plugins)[0] if ale_lui else None


def pluginuriDeDeschis(plugins):
	"""Pluginurile omului cu ecran (tot inventarul), aceleasi in Extensii si aplicatii (VERDE) si in web. Extensii arata
	din ele cate un rand pe plugin (unulPePlugin); lista ALBASTRA numai o parte (pluginuriAlbastru)."""
	f = getattr(plugins, 'pluginuriDeDeschis', None)
	return [p for p in f() if not I.pluginImagine(getattr(p, 'path', ''))] if f is not None else []


# PluginDescriptor.WHERE_EXTENSIONSMENU (Plugins/Plugin.py), fara import, ca _LISTA_PLUGINURI
_LISTA_EXTENSII = 0


def pluginuriAlbastru(plugins):
	"""Pluginurile din lista tastei ALBASTRE (Lista extensiilor): numai cele care se inscriu singure acolo
	(WHERE_EXTENSIONSMENU), ca in imaginile OE-Alliance; restul inventarului (WHERE_PLUGINMENU) si pluginurile care nu
	s-au incarcat, cu motivul, sunt in Extensii si aplicatii, pe VERDE."""
	return [p for p in pluginuriDeDeschis(plugins) if _are(p, _LISTA_EXTENSII)]


# PluginDescriptor.WHERE_PLUGINMENU (Plugins/Plugin.py), fara import: probele de pe PC incarca modulul singur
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
	"""componenta pluginurilor data, altfel cea a imaginii (None cand nu se poate lua)"""
	if plugins is not None:
		return plugins
	try:
		from Components.PluginComponent import plugins as componenta
		return componenta
	except Exception:
		return None


def unulPePlugin(pluginuri, plugins=None):
	"""Randurile pluginurilor in Extensii (televizor si web), luate din lista comuna (pluginuriDeDeschis): fiecare plugin o
	data, cu intrarile lui din lista pluginurilor (WHERE_PLUGINMENU); pluginul fara asemenea intrare, cu prima lui intrare.
	Pluginurile scrise pentru alte imagini pun in meniul extensiilor si unelte interne (AJPanel: File Manager, Terminal,
	Player Bar si inca cinci, pornite implicit; Pluto TV: „Pluto TV Update”), care din 0.7.1 apareau in Extensii cate un
	rand, ca niste pluginuri separate (JAKITAKI, 08.11 si 10.11.2026). Ele raman la tasta albastra si in pluginul lor.
	Intrarea din meniul extensiilor cu aceeasi functie ca una din lista pluginurilor (geamanul pastrat de lista comuna, de
	pilda la XStreamity) tine locul aceleia. Un plugin cu mai multe intrari in lista pluginurilor (SubsSupport: setarile,
	descarcarea, playerul DVB) le pastreaza pe toate, ca in lista pluginurilor din orice imagine. Ordinea ramane a listei
	comune; un descriptor fara dosar ramane cum e."""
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


# ---------------------------------------------------------------- pachetul instalat fara rand in lista pluginurilor
# (tamiciav7, LinuxSat 164122, 14.11.2026): OK pe EPGImport cu "Show in plugins" = Nu spunea "este instalat si la zi", desi
# pluginul are intrarea lui in meniu (WHERE_MENU). Acum OK deschide intrarea din meniu (si randul spune unde e), pe un modul de
# acces deschide ecranul modulelor (pornire, oprire, repornire), iar la un pachet fara ecran spune la ce foloseste.

# PluginDescriptor.WHERE_MENU (Plugins/Plugin.py), fara import, ca _LISTA_PLUGINURI
_MENIU = 4
MENIU_XML = '/usr/share/enigma2/menu.xml'
_meniuri = {}
# randul ecranului modulelor de acces din menu.xml (entryID cam_setup, in meniul cu id cam_menu)
MENIU_ACCES = 'cam_menu'
RAND_ACCES = N_('Module de acces condiționat')


def meniurile(cale=None):
	"""[(id, drum)] din menu.xml, in ordinea din fisier: id-ul fiecarui meniu (<id val=...>) si titlurile netraduse de la
	"Menu" pana la el. Citit o data; [] cand fisierul lipseste sau e stricat."""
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
		# <menuxml><menu key="mainmenu">...: meniul principal e "Menu", ca in textele noastre (HdsAsistenta.drumMeniu)
		for principal in ([radacina] if radacina.tag == 'menu' else radacina.findall('menu')):
			mergi(principal, (N_('Menu'),))
	except Exception as e:
		_jurnal('meniurile din %s: %s' % (cale, e))
	_meniuri[cale] = rez
	return rez


def drumText(drum):
	""""Meniu > Setări > EPG-Importer", in limba receptorului"""
	return ' > '.join(_t(x) for x in drum if x)


def intrareMeniu(dosar, plugins=None, meniuri=None):
	"""Prima intrare de meniu pusa de pluginul din `dosar` (WHERE_MENU), cautata in meniurile imaginii in ordinea din menu.xml
	si pe id-urile de referinta ale fiecaruia (HdsPluginuriImagine.ID_MENIU_REFERINTA, ca Screens/Menu.py): {'titlu',
	'functie', 'drum'} (drumul pana la intrare, cu ea), sau None. Un plugin care cade pe un id nu strica cautarea.
	Intrarea de pe meniul principal ramane prima cautata (e intrarea principala a pluginului), dar acolo nu se vede
	(HdsPluginuriImagine.MENIU_PRINCIPAL): se deschide numai de aici, deci drumul ei e gol."""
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
	"""drumul ecranului modulelor de acces (CamSetup), din menu.xml"""
	for ident, drum in (meniurile() if meniuri is None else meniuri):
		if ident == MENIU_ACCES:
			return tuple(drum) + (RAND_ACCES,)
	return (N_('Menu'), RAND_ACCES)


def folositDe(catalog, p):
	"""titlurile pachetelor instalate care depind de p (cel mult 5, dupa nume)"""
	toate = getattr(catalog, '_toate', None) or {}
	return sorted(set(x.titlu for x in toate.values()
		if x is not p and x.instalat and p.nume in (x.depinde or ())), key=lambda t: t.lower())[:5]


def _deschideYouTube(session):
	# Acelasi ecran ca intrarea YouTube din meniul imaginii; import numai la OK.
	from Screens.HdsYouTube import HdsYouTube
	session.open(HdsYouTube)


def descrierePachet(p, scurta=False):
	"""Textul aplicatiei proprii, tradus la afisare, fara a schimba catalogul opkg."""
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


def extensieVizibila(p):
	return p is None or (not P.esteLimba(p.nume) and not P.pachetTehnic(p.nume))


def deschidereFaraPlugin(catalog, p, plugins=None, meniuri=None, texte=True):
	"""Ce face OK pe un pachet instalat care nu are rand in lista pluginurilor (pluginPentru da None), aceeasi pe televizor si
	in web: {'fel': 'meniu', 'titlu', 'functie', 'drum'} (intrarea lui din meniu), {'fel': 'acces', 'drum'} (un modul de
	acces: ecranul modulelor), {'fel': 'fara_ecran', 'text', 'rand'} (la ce foloseste), sau None (pachet neinstalat).
	texte=False (tastele si butoanele fiecarui rand): fara textul pachetului fara ecran, care cauta prin toate pachetele."""
	if p is None or not p.instalat:
		return None
	if P.esteLimba(p.nume):
		return {'fel': 'limba', 'text': descrierePachet(p), 'rand': ''}
	if p.nume == PACHET_YOUTUBE:
		return {'fel': 'meniu', 'titlu': 'YouTube', 'functie': _deschideYouTube, 'drum': ()}
	if p.dosar_plugin:
		m = intrareMeniu(p.dosar_plugin, plugins, meniuri)
		if m is not None:
			m['fel'] = 'meniu'
			return m
	if p.categorie == 'acces':
		return {'fel': 'acces', 'drum': drumAcces(meniuri)}
	if not texte:
		return {'fel': 'fara_ecran'}
	rand = primulRandFaraEcran(catalog, p)
	return {'fel': 'fara_ecran', 'text': textFaraEcran(catalog, p, rand), 'rand': rand}


def textFaraEcran(catalog, p, rand=None):
	"""textul ferestrei de la OK pe un pachet fara ecran (o biblioteca a altor pluginuri, ca MPHelp): ce e, cine il foloseste,
	apoi descrierea din feed"""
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
	"""randul din detalii (televizor si web) pentru deschidereFaraPlugin: unde se deschide"""
	if d is None:
		return ''
	if d['fel'] == 'meniu':
		# intrarea de pe meniul principal (drum gol) se deschide numai din Extensii: OK pe rand, fara alt drum de spus
		if not d.get('drum'):
			return ''
		return _t('Nu are rând în lista pluginurilor; se deschide din %s.') % drumText(d['drum'])
	if d['fel'] == 'acces':
		return _t('Modul de acces: se pornește, se oprește și se repornește din %s.') % drumText(d['drum'])
	return d.get('rand') or ''


def descriptoriiPluginului(plugin, plugins=None):
	"""Ceilalti descriptori ai aceluiasi plugin (acelasi dosar), intai geamanii (aceeasi functie), pentru icoana randului:
	XStreamity, XKlass, EStalker, BouquetMakerXtream si TV Garden pun icoana numai pe intrarea din lista pluginurilor, iar
	randul din Extensii poate fi geamanul ei din meniul extensiilor, fara icoana."""
	d = _dosar(plugin)
	if not d:
		return []
	toti = [x for x in (getattr(_componenta(plugins), 'pluginList', None) or ()) if x is not plugin and _dosar(x) == d]
	return [x for x in toti if x == plugin] + [x for x in toti if not x == plugin]


def indisponibile(plugins):
	"""ce e pe receptor si nu se poate deschide acum, cu motivul (PluginComponent.indisponibile)"""
	f = getattr(plugins, 'indisponibile', None)
	return [e for e in f() if not I.pluginImagine(e.get('path', ''))] if f is not None else []


def pachetIndisponibil(catalog, e):
	return catalog.pachet_pentru_dosar(posixpath.normpath(e['path']))


def indisponibilPachet(catalog, plugins, p):
	"""randul din indisponibile() al unui pachet instalat, sau None"""
	for e in indisponibile(plugins):
		if pachetIndisponibil(catalog, e) is p:
			return e
	return None


def listaCanale():
	"""lista de canale a barei, pentru pluginurile care o cer; None cand bara nu exista inca"""
	try:
		from Screens.InfoBar import InfoBar
		return getattr(InfoBar.instance, 'servicelist', None)
	except Exception:
		return None


def motivDeschidere(plugin):
	f = getattr(plugin, 'motivDeschidere', None)
	return f() if f is not None else ''


def dupaRepornire(catalog, plugins):
	"""Pachetele instalate cu un plugin amanat efectiv pana la repornirea interfetei (PluginComponent.amanate). Un plugin
	cazut la import sau oprit in modul sigur nu e aici: repornirea nu il repara, iar randul lui are motivul adevarat."""
	rez = {}
	cai = list(getattr(plugins, 'amanate', None) or ())
	# 0.7.8 (CM3): si pluginurile neimportate fiindca programul imaginii s-a schimbat pe disc (PluginComponent, fel repornire)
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
	"""Fila Instalate: tot ce e pe receptor, o singura data: pluginurile care se deschid, cele care nu se pot deschide (cu
	motivul), pachetele care asteapta repornirea si restul pachetelor instalate, fara plugin in lista (module de acces,
	teme). Numarul de pe fila e numarul acestor randuri. Un plugin are un singur rand (unulPePlugin), nu cate unul pentru
	fiecare unealta pusa de el in meniul extensiilor."""
	rez = [('plugin', pl, pachetPlugin(catalog, pl)) for pl in unulPePlugin(pluginuri, plugins)
		if not I.pluginImagine(getattr(pl, 'path', ''))]
	vazute = set(x[2].nume for x in rez if x[2] is not None)
	for e in indisponibile(plugins):
		p = pachetIndisponibil(catalog, e)
		# amanat cu pachet: randul pachetului de mai jos
		if e['fel'] != 'repornire' or p is None:
			rez.append(('indisponibil', e, p))
			if p is not None:
				vazute.add(p.nume)
	for p in dupaRepornire(catalog, plugins):
		rez.append(('pachet', p, 'repornire'))
		vazute.add(p.nume)
	restul = [p for p in catalog.pachete.values() if (p.instalat or getattr(p, 'incomplet', False)) and p.nume not in vazute and extensieVizibila(p)]
	restul.sort(key=lambda p: (titluPachet(p).lower(), p.nume))
	# in fila asta „Instalat” pe rand nu spune nimic (Eduard, 04.11.2026), deci randul nu poarta insigna
	rez += [('pachet', p, 'in-instalate') for p in restul]
	# ordinea omului si pluginurile ascunse de el (MENU, 0.7.5)
	ordine, ascunse = ordineExtensii()
	rez = aplicaOrdinea(rez, ordine, ascunse)
	rez = [r for r in rez if extensieVizibila(_pachetRand(*r))]
	# ce are versiune noua sta sus, intr-o sectiune a ei: fila Actualizari nu mai exista
	noi = [r for r in rez if _areActualizare(r)]
	if not noi:
		return rez
	return [('sectiune', _t('Actualizări'), len(noi)), ('actualizeaza', None, len(noi))] + noi + \
		[('sectiune', _t('Instalate'), len(rez) - len(noi))] + [r for r in rez if not _areActualizare(r)]


# ------------------------------------------------------------ ordinea si ascunderea pluginurilor in Instalate (0.7.5)
# Cerute de hoolman (LinuxSat 164121, 14.11.2026 04:16): pluginurile se pot muta si ascunde, ca in alte imagini. Acelasi fel
# ca in meniul Aplicatii (Screens/HdsAplicatii.py): MENU pe randul pluginului, "Mută mai sus", "Mută mai jos", "Mută la
# început", "Ascunde extensia", iar "Arată toate extensiile (N ascunse)" le aduce inapoi; in pagina web /extensions aceleasi
# butoane. Cheia unui plugin e dosarul lui sub Plugins (Extensions/XStreamity): toate randurile aceluiasi plugin se muta si
# se ascund impreuna. Ordinea si cele ascunse stau in config.plugins.hdsextensii (doua siruri de chei, cu "|" intre ele).
# Numai fila Instalate se schimba: lista comuna a pluginurilor (tasta albastra, celelalte meniuri) ramane cum e, iar
# Cautarea gaseste si pluginurile ascunse.
SEP_ORDINE = '|'
_CONFIG_EXTENSII = [None]


def idPlugin(cale):
	"""cheia unui plugin: ultimele doua dosare ale caii lui (Extensions/XStreamity), '' fara cale"""
	cale = posixpath.normpath(cale.replace('\\', '/')) if isinstance(cale, str) and cale else ''
	parti = [x for x in cale.split('/') if x and x != '.']
	if not parti:
		return ''
	return '/'.join(parti[-2:]).replace(SEP_ORDINE, '_')


def idRand(rand):
	"""cheia pluginului unui rand din Instalate ('plugin' sau 'indisponibil'), altfel ''"""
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
	"""config.plugins.hdsextensii (ordine, ascunse), creata o singura data; None cand setarile nu se pot lua (probele)"""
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
	"""(ordinea, cele ascunse): sirurile din setari, ('', '') fara setari"""
	c = configExtensii()
	if c is None:
		return '', ''
	return c.ordine.value or '', c.ascunse.value or ''


def aplicaOrdinea(randuri_, ordine, ascunse):
	"""Randurile din Instalate fara pluginurile ascunse si cu randurile pluginurilor in ordinea omului: intai cele din
	`ordine`, apoi cele noi, in ordinea de fabrica (randurile unui plugin raman impreuna, in ordinea lor). Celelalte randuri
	(pachetele fara plugin) raman pe locul lor, dupa pluginuri."""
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
	"""cheile pluginurilor din Instalate, o data fiecare, in ordinea din lista"""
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
	"""cate pluginuri instalate sunt ascunse acum (si cele care nu pornesc, dupa dosar), plus randul .ipk ascuns"""
	toate = iduriPluginuri(pluginuri) | set(idPlugin(e.get('path', '')) for e in indisponibile(plugins))
	toate.add(ID_RAND_IPK)
	return len(toate & set(listaIduri(ordineExtensii()[1])))


# 0.8.0 FX3: the row "Instalează fișiere .ipk" at the top of Installed repeats the "From file"
# tab; MENU on it hides it (kept with the hidden extensions, so "Arată toate extensiile" brings it back, on TV and web).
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
	"""ce se poate face cu pluginul `id_` din Instalate: pasii din PASI_ORDINE, in ordinea lor"""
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
	"""Muta sau ascunde pluginul `id_` (pas din PASI_ORDINE) fata de randurile din Instalate de acum. True daca s-a schimbat
	ceva. Ordinea noua pastreaza locul celor ascunse (dupa cele vazute)."""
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


def nrInstalate(catalog, pluginuri, plugins):
	"""numarul de pe fila Instalate: numai randurile cu ceva instalat"""
	return sum(1 for r in randuriInstalate(catalog, pluginuri, plugins) if r[0] in RANDURI_CU_PACHET)


def deDescarcat(catalog):
	"""Fila Disponibile: ce se poate lua din surse si nu e pe receptor, de orice fel; felul se alege din filtru"""
	rez = [p for p in catalog.pachete.values() if p.disponibil and not p.instalat and extensieVizibila(p)]
	rez.sort(key=lambda p: (titluPachet(p).lower(), p.nume))
	return rez


# sectiunile din feed: pluginurile, media, apoi celelalte feluri in ordinea din P.CATEGORII (Eduard, 04.11.2026: „secțiuni în
# interiorul feedurilor, unde se poate”). Media se recunoaste dupa Section din lista feedului.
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
	"""(ordinea, eticheta) sectiunii unui pachet in feedul lui"""
	if p.categorie == 'extensions':
		if p.sectiune in SECTIUNI_MEDIA or any(c in p.sectiune.split('/') for c in SECTIUNI_MEDIA):
			return (1, _t('Media'))
		return (0, _t('Pluginuri'))
	return (2 + P.ORDINE.get(p.categorie, len(P.CATEGORII)), _t(P.ETICHETE.get(p.categorie, 'Altele')))


# ------------------------------------------------------------ dosarele din Disponibile (0.7.5)
# Cerute de oameni (monuser, LinuxSat 164173, 14.11.2026 02:21; JAKITAKI, Satedu 32518, 14.11.2026 10:36): Disponibile pe
# dosare care se deschid si se inchid cu OK (Pluginuri, Media, Drivere, Skinuri, Acces conditionat, Sigle...), ca in alte
# imagini; pachetele noastre (HD Satelit si feedul pluginurilor externe) in dosarele dupa fel, iar cele din sursele
# adaugate de alte programe sau de om (de pilda feedul adaugat de un manager de pluginuri) intr-un dosar al lor, ultimul,
# "Din alte surse", cu o sectiune pe sursa. Nimic de setat: dosarele vin inchise; un singur dosar, sau filtrul activ,
# le deschide singur. Randul ('dosar', Dosar, None) se alege cu cursorul; L.randuri da mereu toate randurile (numaratorile
# filtrului raman bune), iar fiecare capat le strange dupa dosarele deschise (strangeDosare, pe televizor; in pagina web,
# scriptul).
DOSAR_ALTE = 'alte'
ETICHETA_ALTE = N_('Din alte surse')
TEXT_DOSAR_ALTE = N_('Pachetele din feedurile adăugate de alte programe sau de tine: %s. Nu sunt verificate de HD Satelit.')


class Dosar(object):
	"""un dosar din Disponibile: cheia (felul pachetelor sau DOSAR_ALTE), cate pachete are si daca e deschis acum"""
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
	"""pachetul vine dintr-o sursa care nu e a noastra (nici HD Satelit, nici feedul pluginurilor externe). O sursa adaugata
	de om ramane a lui, chiar cu adresa unui feed al nostru (felFeed), deci sta tot aici."""
	feed = feedRand(catalog, 'pachet', p, None)
	return feed == FEED_ALTA or feed.startswith(PREFIX_SURSA)


def dosarPachet(catalog, p):
	"""(ordinea, cheia) dosarului unui pachet din Disponibile"""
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
	"""numele surselor din dosarul "Din alte surse" (cele care au pachete de luat), in ordinea filtrului"""
	chei = set(feedRand(catalog, 'pachet', p, None) for p in deDescarcat(catalog) if dinAlteSurse(catalog, p))
	return [numeFeedFiltru(k) for k in sorted(chei, key=_ordineFeed)]


def randuriDeDescarcat(catalog):
	"""Fila Disponibile, pe dosare (0.7.5): un rand ('dosar', Dosar, None) inaintea pachetelor lui. In dosarul "Din alte
	surse", un rand ('sectiune', numele sursei, numarul) inaintea pachetelor fiecarei surse; pe randul de sectiune nu se
	ajunge cu cursorul. Randul fiecarui pachet spune si de unde vine (cuSursa)."""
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
	"""Dosarele vin inchise; un singur dosar, sau filtrul activ (lista e deja ingustata de om), le deschide pe toate."""
	return sum(1 for r in randuri_ if r[0] == 'dosar') <= 1 or filtruActiv(filtru, fila)


def strangeDosare(randuri_, alese=None, implicit=False):
	"""Randurile aratate: sub un dosar inchis nu se vede nimic. `alese`: {cheie: deschis} schimbate de om cu OK in sesiunea
	ecranului; celelalte dosare sunt `implicit` (dosareDeschiseImplicit). Fiecare rand de dosar spune daca e deschis."""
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
	"""subtitlul randului unui dosar: cate pachete are si ce face OK"""
	numar = _t('un pachet') if d.numar == 1 else _t('%d pachete') % d.numar
	return '%s · %s' % (numar, _t('OK închide dosarul') if d.deschis else _t('OK deschide dosarul'))


def descriereDosar(catalog, d):
	"""descrierea din detaliile unui dosar: sursele lui (Din alte surse) sau primele pachete"""
	if d.cheie == DOSAR_ALTE:
		return _t(TEXT_DOSAR_ALTE) % ', '.join(surseAlte(catalog))
	titluri = [titluPachet(p) for p in deDescarcat(catalog) if dosarPachet(catalog, p)[1] == d.cheie]
	text = ', '.join(titluri[:12])
	if len(titluri) > 12:
		text += ' ' + _t('și încă %d') % (len(titluri) - 12)
	return text


def textGolDisponibile(catalog):
	"""Fila Disponibile fara nimic: de ce, pentru fiecare feed (Eduard, 04.11.2026: „deocamdată ai instalat toate extensiile
	disponibile” sau „această sursă nu are nicio extensie deocamdată”). '' cand lista nu e descarcata sau nu sunt surse: atunci
	spune altceva fiecare capat."""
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
	"""Cele trei file permanente, in aceeasi ordine pe televizor si in web. Numarul fisierelor vine din cautarea
	in fundal; None inseamna ca prima cautare nu s-a terminat. Surse feeduri se deschide cu tasta verde."""
	return [('instalate', _t('Installed plugins'), nrInstalate), ('disponibile', _t('Disponibile'), len(deDescarcat(catalog))),
		('fisiere', _t(ETICHETA_FISIERE), nrFisiere), ('limbi', _t('Limbi'), len(pacheteLimbi(catalog)))]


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
	"""Montarile si fisierele .ipk puse direct in /tmp (nume, marime, data), fara acces la stick, disc sau retea. O
	schimbare cere o noua cautare.
	Nu data dosarului /tmp (12.11.2026, Eduard pe Octagon SF8008 0.7.4): modulul de acces conditionat rescrie fisiere in
	/tmp la cateva secunde, data dosarului se schimba mereu, iar Extensii (si pagina web) porneau o cautare noua la fiecare
	verificare (2 s), fara sfarsit: semnul se misca sus tot timpul, fiecare cautare citea 10 s pachetele (verificarea
	Python 2), iar decodarea Sky se oprea (46 de opriri in 14 minute). Un .ipk incarcat din web sau copiat in /tmp, sau
	sters dupa instalare, schimba tot semnul."""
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
	"""(id, eticheta, numar) al filei Surse, ultima pe televizor si in pagina web; eticheta tradusa; numarul = randurile
	aratate (feedurile si sursele singure), nu sursele opkg"""
	return ('surse', _t(ETICHETA_SURSE), numarSurse(catalog))


def numarSurse(catalog):
	return len(feeduri(catalog)) + len(surseSingure(catalog))


def randuriCautare(catalog, pluginuri, text, plugins=None):
	t = (text or '').strip().lower()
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
			rez.append(('pachet', p, None))
	return rez


def randuri(catalog, fila, pluginuri, plugins, cautare=''):
	"""[(fel, obiect, extra)] ale unei file, afara de Din fisier"""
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
		# „Adaugă feed” e pe tasta verde, nu mai are rand (Eduard, 04.11.2026)
		p = catalog.pachete.get(PACHET_FEEDURI)
		if p is not None:
			rez.append(('pluginsurse', p, None))
		return rez
	return [('pachet', p, None) for p in catalog.din_categoria(fila)]


# ------------------------------------------------------------ filtrul listelor (dupa feed si dupa fel)
# Primul rand al filelor cu pachete e filtrul ('filtru'): OK (sau clic) deschide alegerile, Rosu arata tot. Feedul se
# alege in orice fila cu pachete; felul (categoria) numai in filele amestecate, unde stau pachete de mai multe feluri
# (in celelalte fila insasi e felul). Pagina web are aceleasi alegeri, ca liste (feed=, fel=).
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
	"""feedul unui rand cu pachet: FEED_HDS, FEED_EXTERN, FEED_IMAGINE (vine cu imaginea), PREFIX_SURSA + numele sursei
	omului sau al altei surse, FEED_ALTA (pachet instalat de nicaieri, de pilda din fisier); '' la celelalte randuri"""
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
	"""categoria unui rand cu pachet (P.CATEGORII), '' la celelalte randuri"""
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
	"""randurile filei care trec de filtru (randurile fara pachet raman, afara de sectiunile ramase goale)"""
	if not areFiltru(fila) or not filtruActiv(filtru, fila):
		return list(randuri_)
	bune = [r for r in randuri_ if potrivesteFiltru(catalog, r, filtru, fila)]
	if not any(r[0] == 'dosar' for r in bune):
		return [r for i, r in enumerate(bune) if r[0] != 'sectiune' or (i + 1 < len(bune) and bune[i + 1][0] in RANDURI_CU_PACHET)]
	# Disponibile pe dosare (0.7.5): dosarele si sectiunile fara pachete raman pe dinafara; cele ramase isi numara din nou
	# pachetele (altfel "Drivere (14)" ar sta deasupra a doua pachete)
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
	"""(feeduri, feluri): [(cheie, text cu numarul pachetelor)] din randurile filei (nefiltrate), prima fiind ('', toate);
	felurile numai in filele amestecate, altfel []"""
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
	"""randurile ferestrei de alegere de pe televizor: [(text, (dimensiune, cheie))], cu titlurile grupelor (cheia None)"""
	feeduri_, feluri_ = alegeriFiltru(catalog, randuri_, fila)
	rez = [(_t('Arată tot'), ('tot', '')), (_t('Feedul') + ':', None)]
	rez += [('   ' + t, ('feed', k)) for k, t in feeduri_]
	if feluri_:
		rez.append((_t('Felul') + ':', None))
		rez += [('   ' + t, ('fel', k)) for k, t in feluri_]
	return rez


def aplicaAlegere(filtru, alegere):
	"""filtrul nou dupa un rand ales din alegeriEcran ((dimensiune, cheie))"""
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
	"""'HD Satelit · Skinuri' (ce e ales), '' cand filtrul nu e activ in fila"""
	f = filtru or {}
	parti = []
	if f.get('feed'):
		parti.append(numeFeedFiltru(f['feed']))
	if f.get('fel') and fila in FILE_AMESTECATE:
		parti.append(numeFelFiltru(f['fel']))
	return ' · '.join(parti)


def cuRandFiltru(catalog, randuri_, filtru, fila):
	"""randurile filei pentru televizor: cele care trec de filtru. Filtrul nu mai are rand in lista (Eduard, 04.11.2026): se
	deschide cu tasta albastra, iar starea lui se scrie in randul de sus (textStareFiltru)."""
	if not areFiltru(fila):
		return list(randuri_)
	return filtreaza(catalog, randuri_, filtru, fila)


def textStareFiltru(catalog, randuri_, filtru, fila):
	"""„Filtru: X, 3 din 8”, pentru randul de stare, cand filtrul e activ; altfel ''"""
	if not areFiltru(fila) or not filtruActiv(filtru, fila):
		return ''
	cu_pachet = [r for r in randuri_ if r[0] in RANDURI_CU_PACHET]
	aratate = sum(1 for r in filtreaza(catalog, randuri_, filtru, fila) if r[0] in RANDURI_CU_PACHET)
	return '%s, %s' % (_t('Filtru: %s') % textFiltru(filtru, fila), _t('%d din %d') % (aratate, len(cu_pachet)))


def _insignaIndisponibil(e):
	"""(insigna, culoarea ei) pentru un plugin care nu se poate deschide acum; motivul intreg sta sub nume"""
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
	"""(icoana, titlu, subtitlu, insigna, culoarea insignei, textul mic din dreapta) al unui rand din lista. Culoarea e
	o cheie ('bun', 'chihlimbar', 'rau') sau None. Randul cautarii in retea il face fiecare capat. Textele sunt
	intregi: un rand care nu incape deruleaza (lib/gui/elabel.h)."""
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
		# ultima deschidere a cazut: motivul sta sub nume pana la o deschidere reusita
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
	"""Detaliile randului ales: {'icoana', 'titlu', 'insigna', 'culoare', 'etichete', 'valori', 'descriere', 'indiciu'}
	(indiciul spune tastele telecomenzii). Randul cautarii in retea il face fiecare capat."""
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
		# ce nu merge se vede intai: ultima deschidere cazuta, un keymap stricat (pluginul se deschide mai departe)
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
			# versiunea din sursa e numai pentru Python 2: nu e o actualizare (0.6.8)
			text = (text + '\n' if text else '') + _t('Versiunea %s din feedul %s e făcută pentru Python 2 și nu se '
				'instalează.') % (p.versiune, s)
		d.update(icoana=P.ICOANE.get(p.categorie, 'altele'), titlu=titluPachet(p), descriere=text)
		if extra == 'repornire':
			d.update(insigna=_t('Pornește după repornire'), culoare='chihlimbar',
				indiciu=_t('OK repornește interfața acum'))
		elif getattr(p, 'incomplet', False):
			d['indiciu'] = ' · '.join(([_t('OK instalează')] if p.se_poate_instala else []) +
				([_t('Roșu șterge')] if p.se_poate_sterge else []))
		elif p.actualizare:
			d['indiciu'] = _t('OK actualizează · Roșu șterge')
		elif p.instalat:
			# fara rand in lista pluginurilor: unde se deschide (intrarea din meniu, ecranul modulelor de acces)
			fara = deschidereFaraPlugin(catalog, p) if pluginPentru(pluginuriDeDeschis(_componenta(None)), p) is None else None
			nota = notaFaraPlugin(fara)
			if nota:
				d['descriere'] = (d['descriere'] + '\n' if d['descriere'] else '') + nota
			if fara is not None and fara['fel'] in ('meniu', 'acces'):
				ok = _t('OK deschide')
				if fara['fel'] == 'meniu' and not fara.get('drum'):
					# intrarea de pe meniul principal se deschide numai de aici: randul spune ce deschide OK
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
			# si un .ipk vechi (tar.gz) cu date mari inaintea lui control ajunge aici (citirea se opreste la 16 MB)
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
		d['descriere'] = cuFunctieInclusa(extra if fel == 'plugin' else obj, d['descriere'])
	return d


def stareFeed(catalog, f):
	"""starea unui feed pe intelesul omului, pentru randul lui: cate pluginuri are, "Niciun plugin deocamdată" cand
	lista lui e descarcata dar goala (sau nu are ce arata pe acest receptor), "Lista nedescărcată" numai cand nicio
	lista a lui nu exista si nici nu s-a descarcat nimic in aceasta sesiune"""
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
	"""detaliile unui rand de feed: adresa (fara arhitectura), arhitecturile alese de receptor, canalul de proba (numai
	o mentiune), pluginurile, lista, fisierele"""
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
	"""pachetul are arhiva sursei langa el in feed (butonul "Descarcă sursa", tasta albastra)"""
	return _S().adresa_arhivei(catalog, p) is not None


def pachetCuSursa(catalog, fel, obj, extra):
	"""pachetul randului, cand are arhiva sursei (randurile pachet si plugin), altfel None"""
	p = obj if fel == 'pachet' else extra if fel == 'plugin' else None
	return p if p is not None and areSursa(catalog, p) else None


def taste(catalog, fel, obj, extra, pluginuri):
	"""(rosu, verde): actiunile randului, cu numele tastelor de pe televizor ('' = nimic). Pagina web are aceleasi
	actiuni, ca butoane. Randul cautarii in retea si fila Actualizari (verde: Actualizeaza tot) le pune fiecare capat."""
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
			# TEH0212A: copia fara pachet pusa de un panou peste un plugin care e al unui pachet (Components/HdsPluginDublu)
			rosu = N_('Delete the copy')
	elif fel == 'pachet':
		if extra == 'repornire':
			verde = N_('Repornește interfața')
		elif obj.actualizare:
			verde = N_('Actualizează')
		elif not obj.instalat and obj.se_poate_instala:
			verde = N_('Instalează')
		elif obj.instalat and pluginPentru(pluginuri, obj) is not None:
			verde = N_('Deschide')
		elif obj.instalat and (deschidereFaraPlugin(catalog, obj, texte=False) or {}).get('fel') in ('meniu', 'acces'):
			# intrarea pluginului din meniu sau ecranul modulelor de acces (tamiciav7, 14.11.2026)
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
	"""numele tastei albastre pe rand: "Descarcă sursa" la un pachet cu arhiva sursei, altfel '' (fiecare capat pune
	actiunea lui obisnuita: Descarcă lista, Caută fișiere)"""
	return N_('Descarcă sursa') if pachetCuSursa(catalog, fel, obj, extra) is not None else ''


def descarcareSursa(catalog, fel, obj, extra, **kw):
	"""(Descarcare, None) pornita pentru pachetul randului, sau (None, motiv)"""
	p = pachetCuSursa(catalog, fel, obj, extra)
	if p is None:
		return None, _t(_S().TEXT_NEGASIT)
	titlu = obj.name if fel == 'plugin' and getattr(obj, 'name', '') else titluPachet(p)
	return _S().noua(catalog, p, titlu, sursaPachet(catalog, p)[0], **kw)


# ---------------------------------------------------------------- pachetele numai pentru Python 2 (0.6.8)
# Recunoasterea e in Components/HdsPython2.py (prin HdsPachete: Pachet.python2 dupa lista, FisierIpk.python2 dupa
# fisier). Aici: textele (aceleasi pe televizor si in pagina web), inlocuitorul din feedurile noastre si planul ferestrei.
# Un pachet dintr-o sursa straina se descarca intai (opkg --download-only) si se citeste inainte de instalare (Lucrare).
INSIGNA_PYTHON2 = N_('Făcut pentru Python 2')
TITLU_PYTHON2 = N_('%s este făcut pentru Python 2')
# 0.7.5 (MA9, TODO 06.11 05:30, raportul 919342): un pachet cu module .so facute numai pentru alt Python 3 nu se instaleaza.
# Incarcarea lor e oprita deja (Components/HdsAltPython.py, a06e48570, 693c5e6bf), dar pluginul instalat nu mergea si
# lasa fisiere straine; acum omul afla inainte, din fila Din fisier si la pachetele surselor straine (dupa descarcare).
TITLU_ALT_PYTHON = N_('%s este făcut pentru alt Python')
TEXT_ALT_PYTHON = N_('%(nume)s nu se instalează: e făcut pentru Python %(alt)s, iar imaginea are Python %(acum)s. '
	'Cere autorului varianta pentru Python %(acum)s.')


def pythonAcum():
	import sys
	return '%d.%d' % tuple(sys.version_info[:2])


# 0.7.5 (CTU, TODO 15.11 07:08, Ustym 4K PRO raportul 340957): un pachet care ar inlocui pachetele Python de care porneste
# interfata (python3-attrs, twisted si dependintele lor, Components/HdsPachetePornire.py) nu se instaleaza: un attrs strain
# a oprit interfata la fiecare pornire, chiar si in modul sigur.
TITLU_PORNIRE = N_('%s ar opri pornirea interfeței')
TEXT_PORNIRE = N_('%(nume)s nu se instalează: ar înlocui %(pachet)s al imaginii (%(motiv)s), iar fără el interfața nu mai '
	'pornește. Pachetele Python ale imaginii vin numai din actualizările HD Satelit.')
MOTIVE_PORNIRE = {
	'nume': N_('versiunea %(versiune)s în locul celei din imagine, %(instalata)s'),
	'inlocuieste': N_('pachetul spune că îl înlocuiește'),
	'fisiere': N_('are fișierul lui %(fisier)s'),
}


def refuzPornire(cale, radacina='/'):
	"""None, sau ce ar inlocui pachetul din pachetele pornirii (HdsPachetePornire.verifica); o eroare nu opreste nimic"""
	try:
		try:
			from Components import HdsPachetePornire
		except ImportError:  # probe pe PC
			import HdsPachetePornire
		return HdsPachetePornire.verifica(cale, radacina)
	except Exception as e:
		_jurnal('pachetele pornirii: %s' % e)
		return None


def textPornire(nume, r):
	"""mesajul refuzului unui pachet care ar inlocui pachetele pornirii (acelasi pe televizor si in pagina web)"""
	motiv = _t(MOTIVE_PORNIRE.get(r.get('fel'), MOTIVE_PORNIRE['inlocuieste'])) % {
		'versiune': r.get('versiune') or '?', 'instalata': r.get('instalata') or '?', 'fisier': r.get('fisier') or ''}
	return _t(TEXT_PORNIRE) % {'nume': nume or r.get('pachet') or _t('Extensia'), 'pachet': r.get('inlocuit') or '?',
		'motiv': motiv}


def textAltPython(nume, alt):
	"""mesajul refuzului unui pachet facut pentru alt Python 3 (acelasi pe televizor si in pagina web)"""
	return _t(TEXT_ALT_PYTHON) % {'nume': nume or _t('Extensia'), 'alt': alt, 'acum': pythonAcum()}


# 0.7.6 (MI3, TODO 15.11 01:12, FDS: Satelliweb ..._py3.13.ipk): modulele Cython nu poarta eticheta .cpython-3X in nume si
# nu cer libpython, deci HdsPython2.alt_python nu le vede, iar mesajul venea abia la deschidere (HdsAltPython). Numele
# fisierului spune insa pentru ce Python e facut (_py3.13.ipk, -py3.12): cu un modul .so in pachet si niciunul pentru
# Python-ul imaginii, acelasi refuz ca la alt_python, inainte sa se puna vreun fisier. Un pachet numai Python (fara .so)
# trece: merge si pe alt Python 3. Din 0.7.6 (MI5) modulul fara eticheta se cauta in toata arhiva (HdsPython2,
# Verdict.so_fara), nu numai cand e primul ELF; un .abi3.so trece (merge pe orice Python 3); ce nu s-a citit pana la capat
# (taiat) nu opreste nimic.
_PY3_IN_NUME = re.compile(r'(?<![a-z0-9])py(?:thon)?-?3\.([0-9]{1,2})(?![0-9])', re.I)


def altPythonNume(cale):
	""""3.13" cand numele fisierului spune alt Python 3 decat al imaginii, altfel ''"""
	m = _PY3_IN_NUME.search(posixpath.basename(cale or ''))
	if not m:
		return ''
	alt = '3.%d' % int(m.group(1))
	return alt if alt != pythonAcum() else ''


def altPythonPachet(cale, v):
	"""alt_python dupa continut (HdsPython2) si, pentru modulele fara eticheta, dupa numele fisierului"""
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
	"""mesajul scurt, in limba receptorului: facut pentru imaginile vechi, cu Python 2; aici e Python 3"""
	return ' '.join(_t(x) for x in TEXT_PYTHON2)


def textMotiv(motiv):
	"""motivul (cod, detaliu) din Components/HdsPython2.py, pe intelesul omului; '' cand nu e"""
	cod, detaliu = motiv or (None, '')
	t = MOTIVE_PYTHON2.get(cod)
	if not t:
		return ''
	t = _t(t)
	return t % P._curat(detaliu or '', 60) if '%s' in t else t


def dinFeedurileNoastre(catalog, p):
	"""pachetul vine din feedul HD Satelit sau din feedul pluginurilor externe (Monea Software)"""
	return p is not None and bool(p.sursa) and \
		felFeed(catalog, p.sursa, catalog.configurare.adresa(p.sursa)) in (FEED_HDS, FEED_EXTERN)


def dinSursaStraina(catalog, p):
	"""pachetul vine din alta sursa decat feedurile noastre (adaugata de om sau alta): se verifica inainte de instalare"""
	return p is not None and bool(p.sursa) and not dinFeedurileNoastre(catalog, p)


def _feedScurt(catalog, p):
	return 'HD Satelit' if felFeed(catalog, p.sursa, catalog.configurare.adresa(p.sursa)) == FEED_HDS else 'Monea Software'


def inlocuitor(catalog, nume, dosare=()):
	"""(pachet, 'instalabil' | 'instalat') al inlocuitorului pentru Python 3 din feedurile noastre, sau (None, None).
	Candidatii: Components/HdsPython2.candidati (acelasi nume, fara sufixul vechi, tabelele facute din date). Numai
	cand pachetul ales de opkg pentru acel nume (cel din catalog, versiunea cea mai noua) e chiar cel din feedurile
	noastre si nu e pentru Python 2: asa butonul nu poate instala niciodata pachetul vechi."""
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
	"""Fereastra unui pachet numai pentru Python 2 (in locul confirmarii instalarii): de ce nu se instaleaza si, cand
	exista, inlocuitorul pentru Python 3 cu butonul lui. Nu porneste niciun opkg (argumente None)."""
	inl, stare = inlocuitor(catalog, nume, dosare)
	rand = [(_t('Extensie'), nume or ''), (_t('Versiune'), versiune or ''), (_t('Motivul'), textMotiv(motiv))]
	return {'fel': 'python2', 'titlu': _t(TITLU_PYTHON2) % titlu, 'nume': titlu, 'subtitlu': textPython2(),
		'icoana': icoana, 'randuri': [r for r in rand if r[1]], 'nota': notaInlocuitor(catalog, inl, stare),
		'notaCuloare': 'bun', 'externe': [], 'buton': BUTON_INLOCUITOR if stare == 'instalabil' else None,
		'inlocuitor': inl.nume if stare == 'instalabil' else None, 'argumente': None, 'repornire': False,
		'pachete': [], 'tinte': []}


def python2Rand(fel, obj, extra=None):
	"""motivul (cod, detaliu) cand randul e un pachet neinstalat sau un fisier numai pentru Python 2, altfel None"""
	if fel == 'pachet' and extra != 'repornire' and not obj.instalat:
		return obj.python2
	if fel == 'fisier':
		return getattr(obj, 'python2', None)
	return None


def inlocuitorRand(catalog, fel, obj, extra=None):
	"""(pachet, stare) al inlocuitorului pentru randul unui pachet sau fisier numai pentru Python 2, altfel (None, None)"""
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
	"""textul detaliilor unui rand numai pentru Python 2: mesajul, motivul, inlocuitorul"""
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


# 0.7.4 (decizia 5 a lotului traducatorului): pachetul vechi care cere pachete Python 2 (python-core, python-twisted-web ...) se
# instaleaza cu perechile lor din Python 3, intr-o singura comanda: opkg install --force-depends <perechile> <pachetul>; pluginul
# se traduce apoi singur la prima incarcare (Components/HdsPython2Traducere.py). Perechile se iau numai daca sunt instalate sau
# daca versiunea lor cea mai noua vine din feedurile noastre (ca la Components/HdsModuleLipsa.py: o sursa straina nu poate da un
# "python3-x"). Ce nu are pereche nu opreste instalarea: se spune pe randul "Python 2" al ferestrei (televizor si pagina web, din
# acelasi plan); un modul care chiar lipseste il aduce la incarcare HdsModuleLipsa. Fara dependinte Python 2: nimic schimbat.
TEXT_PERECHI = N_('se mai instalează %s, apoi se traduce singură')
TEXT_FARA_PERECHI = N_('se traduce singură la prima pornire')
TEXT_FARA_PERECHE = N_('fără pereche pentru Python 3: %s')
OPKG_INFO = '/var/lib/opkg/info'


def dependinteNeinstalate(nume, radacina='/'):
	"""PKG1412A: din numele `nume` (Depends ale unui .ipk), cele pe care nu le are niciun pachet instalat, nici prin Provides
	(enigma2, python3 si altele virtuale), din statusul opkg; [] la orice eroare de citire"""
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
	"""PKG1412A: versiunea pachetului `nume` instalat (campul Version din OPKG_INFO/<nume>.control), '' cand nu e instalat
	sau nu se poate citi"""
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
	"""(de instalat, fara pereche) pentru pachetele Python 2 `dependinte`: perechile python3 care nu sunt inca instalate (din
	feedurile noastre) si numele Python 2 fara pereche. Fara catalog se socotesc numai pachetele instalate."""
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
	"""randul "Python 2" al ferestrei: ce se mai instaleaza (si ca pluginul se traduce), ce nu are pereche"""
	parti = [_t(TEXT_PERECHI) % ', '.join(perechi) if perechi else _t(TEXT_FARA_PERECHI)]
	if fara:
		# intai: o tema straina, fara randurile care deruleaza, scurteaza valoarea la sfarsit
		parti.insert(0, _t(TEXT_FARA_PERECHE) % ', '.join(fara))
	return ('Python 2', '; '.join(parti))


def dependintePython2(pachete):
	"""pachetele Python 2 cerute de pachetele date (Pachet.dependinte_py2 / FisierIpk.dependinte_py2), fara repetari"""
	rez = []
	for x in pachete:
		for d in getattr(x, 'dependinte_py2', None) or ():
			if d not in rez:
				rez.append(d)
	return rez


# ---------------------------------------------------------------- planurile confirmarilor

def motivOcupat(descarcare=None, program=None):
	"""None cand opkg poate porni acum, altfel (mesaj, culoare): o descarcare a listei sau o alta lucrare in curs (de
	pe televizor sau din pagina), ori o imagine fara opkg. `descarcare`: a ecranului care intreaba."""
	if descarcare is not None or descarcareInCurs():
		return _t('Așteaptă să se termine descărcarea listei.'), 'chihlimbar'
	if lucrareInCurs():
		return _t('Altă instalare rulează acum. Așteaptă să se termine.'), 'chihlimbar'
	if not (program or opkgProgram)():
		return _t('Instalarea extensiilor nu este disponibilă în această imagine.'), 'chihlimbar'
	return None


def titluri(catalog):
	"""numele pachetelor -> titlurile din lista, ca jurnalul instalarii sa spuna DAB+ din satelit, nu numele pachetului"""
	return dict((n, titluPachet(p)) for n, p in catalog._toate.items())


def _nota(catalog, pachete, nota):
	return nota(pachete) if nota is not None else ''


# ---------------------------------------------------------------- pachetele imaginii trase de o extensie (0.7.6, EXG)
# De ce (NVK, 15.11.2026, Vu+ Solo 4K): ServiceApp cere "enigma2-hdsatelit (>= 0.7.5)". Actualizat din Extensii (sau cu
# "Actualizează toate"), opkg aducea singur programul imaginii 0.7.5, fara tema, fara restul setului si fara repornirea
# interfetei; interfata 0.7.4 ramasa pornita peste fisierele noi a cazut (Setari navigator, KeyError 'agent_tv').
# Acum, inainte de opkg, Extensii (televizor si pagina web) citesc Depends cu versiuni din listele opkg: daca extensia (sau o
# dependinta pe care opkg ar aduce-o odata cu ea) cere o versiune mai noua a unui pachet al imaginii instalat acum
# (enigma2-hdsatelit, hdsatelit-*, orice pachet pus la constructie) si listele o au, nu se instaleaza nimic pe bucati:
# un singur mesaj si butonul care deschide Actualizare software (tot setul, cu Ce e nou si repornirea interfetei).
# Cand versiunea instalata e destul de noua (cazul obisnuit), instalarea merge ca inainte. Ajuta de la 0.7.6 incolo (pe
# 0.7.5 ruleaza Extensiile vechi; acolo apara blocul din postinst-ul lui enigma2-hdsatelit).
TEXT_IMAGINE = N_('%s cere o versiune mai nouă a imaginii; o primești din Actualizare software.')
TEXT_IMAGINE_TOATE = N_('Celelalte extensii le actualizezi aici după aceea.')
BUTON_IMAGINE = N_('Actualizare software')
LEGATURA_IMAGINE = '/updates'
# indexul listelor opkg (nume -> (versiune, Depends)), tinut minte cat timp listele si starea nu se schimba
_INDEX_LISTE = {'semn': None, 'index': None}


def _A():
	"""Components/HdsActualizari (Depends cu versiuni, pachetele instalate), incarcat la prima folosire"""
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
	"""{nume: (versiune, depends, versiunea din feedul HD Satelit sau '')} cu versiunea cea mai noua a fiecarui pachet din
	listele opkg, pe arhitecturile receptorului (ca opkg: o instalare sau o actualizare ia versiunea cea mai noua). `hds`:
	numele surselor feedului HD Satelit (de acolo ia Actualizare software setul imaginii)."""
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
	"""[{'cine': titlul extensiei, 'pachet': pachetul imaginii, 'de': versiunea instalata, 'la': cea din liste}]: pachetele
	imaginii, instalate acum, pe care opkg le-ar actualiza ca dependinte ale extensiilor `pachete` (Pachet din catalog).
	`fisiere`: FisierIpk din fila Din fisier (0.7.6, EX2); Depends lor vine din fisierul control, nu din liste.
	Lista goala cand nu trage nimic sau cand nu se poate citi (instalarea merge atunci ca inainte, nu se opreste)."""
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
			# o dependinta pe care versiunea instalata o satisface nu schimba nimic (cazul obisnuit)
			if any(n in inst and (not op or A._satisface(inst[n], op, v)) for n, op, v in alternative):
				continue
			for n, op, v in alternative:
				x = index.get(n)
				if x is None or (op and not A._satisface(x[0], op, v)):
					continue
				# numai cand feedul HD Satelit are versiunea ceruta: atunci o aduce Actualizare software, cu tot setul
				if n in inst and alImaginii(n) and x[2] and (not op or A._satisface(x[2], op, v)) and 						not any(r['pachet'] == n for r in rez):
					rez.append({'cine': cine, 'pachet': n, 'de': inst[n], 'la': x[2]})
				# ce aduce opkg odata cu extensia (nou sau actualizat) poate trage si el pachete ale imaginii
				if n not in vazute:
					vazute.add(n)
					coada.append((x[1], cine))
				break
	return rez


def imagineTrasaFisier(catalog, f):
	"""0.7.6 (EX2, TODO NOU EXG 15.11 10:33): ca imagineTrasa, pentru un .ipk din fila Din fisier (televizor si web): un
	fisier care cere enigma2-hdsatelit (sau alt pachet al imaginii) mai nou decat cel instalat duce la Actualizare
	software, nu aduce pe bucati programul imaginii"""
	return imagineTrasa(catalog, (), fisiere=(f,))


class EroareImagine(tuple):
	"""Refuzul planului cand extensia trage pachete ale imaginii: (mesaj, culoare), ca orice refuz al planurilor (ceilalti
	apelanti, de pilda Radio online sau cautarea oarba, arata numai mesajul, fara opkg), plus `imagine`: {'trase',
	'buton', 'legatura'}, dupa care Extensii (televizor si pagina web) pun butonul spre Actualizare software."""

	def __new__(cls, text, trase):
		e = tuple.__new__(cls, (text, 'chihlimbar'))
		e.imagine = {'trase': trase, 'buton': BUTON_IMAGINE, 'legatura': LEGATURA_IMAGINE}
		return e


def eroareImagine(trase, toate=False):
	"""Mesajul (acelasi pe televizor si in pagina) si datele butonului spre Actualizare software; nimic de instalat"""
	text = _t(TEXT_IMAGINE) % trase[0]['cine']
	if toate:
		text += ' ' + _t(TEXT_IMAGINE_TOATE)
	_jurnal('trage pachetele imaginii: %s' % ', '.join('%s cere %s %s (acum %s)' % (x['cine'], x['pachet'], x['la'],
		x['de']) for x in trase))
	return EroareImagine(text, trase)


def dependinteCompat(catalog, pachete):
	"""Biblioteci necesare chiar cand pachetul extern nu declara Depends; numai planificare, fara instalare."""
	if not any(p.nume == 'enigma2-plugin-subscription-tvhub' for p in pachete):
		return [], None
	# Bibliotecile nu intra in Catalog._toate. Citim listele locale si statusul opkg, fara descarcare.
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
			# Este deja prezenta: nu cerem o versiune mai noua doar pentru instalarea TVHub.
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
			# Ce lipseste si din liste va fi raportat de opkg; biblioteca nu poate fi declarata instalata.
	return rez, None


def _tinteCompat(plan, pachete):
	"""Si biblioteca existenta se verifica, la versiunea instalata, fara actualizare nesolicitata."""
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
	"""Identitate exacta, inclusiv pachetul instalat care nu mai are o sursa in liste."""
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
	if p.instalat:
		plan['titlu'] = _t('Reinstalezi %s?') % 'IPAudioPro'
	return plan, None


def planInstalare(catalog, p, argumente=None, nota=None):
	"""(plan, None) sau (None, (mesaj, culoare)). `argumente`: opkgArguments (ecranul da functia lui); `nota`:
	functia capatului care scrie nota din surseExterne()."""
	ipaudio = _planIPAudio(catalog, p)
	if ipaudio is not None:
		return ipaudio
	dep = catalog.dependente_de_instalat(p)
	compat, eroare = dependinteCompat(catalog, [p])
	if eroare:
		return None, eroare
	noi = [d for d in compat if (not d.instalat or d.actualizare) and d.nume != p.nume]
	vazute = {p.nume} | {d.nume for d in dep}
	dep += [d for d in noi if d.nume not in vazute]
	# un pachet numai pentru Python 2 (sau care cere unul): fereastra cu motivul si inlocuitorul, fara opkg (0.6.8)
	if p.python2:
		return planPython2Pachet(catalog, p), None
	for d in dep:
		if d.python2:
			return planPython2Pachet(catalog, p, (P.H.DEPENDINTA, d.nume)), None
	# 0.7.6 (EXG): o extensie care cere o versiune mai noua a imaginii duce la Actualizare software (TODO 15.11 07:35)
	trase = imagineTrasa(catalog, [p] + noi)
	if trase:
		return None, eroareImagine(trase)
	py2 = dependintePython2([p] + dep)
	perechi, fara = perechiPython3(catalog, py2)
	optiuni = optiuniTema(p.nume, ('--force-depends',) if py2 else (), instalat=_temaInregistrata(catalog, p.nume))
	if getattr(p, 'incomplet', False) and '--force-reinstall' not in optiuni:
		optiuni += ('--force-reinstall',)
	# LMB1312A: traducerea extensiei in limba meniului vine singura, fara rand in Limbi si fara pas pentru om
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
		# ASF0312A: planul facut din catalog se poate reface din lista noua (Lucrare._planNou); planurile scrise de mana nu
		'din_catalog': True, 'inventar': True}
	_tinteCompat(plan, compat)
	_cuVerificare(catalog, plan, [p] + dep, 'install', nume, argumente, optiuni)
	if p.nume == 'hds-calibration-assets':
		from Components import HdsCalibrareMedia
		return HdsCalibrareMedia.placePlan(catalog, plan, [p] + dep)
	return cuLocStick(catalog, plan, [p] + dep)


def traduceriNoi(catalog, nume):
	"""LMB1312A (Eduard 13.12.2026 04:51): [(nume, octeti)] traducerile neinstalate ale pachetelor `nume` (extensia si
	dependintele ei), in limba meniului, din listele feedului. Nu apar ca limbi in fila Limbi; se pun odata cu extensia."""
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
		# extensia si tot ce cere ea din feed (si bibliotecile deja instalate: libfontconfig1 -> libfontconfig-locale-de)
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
	"""Components/HdsAplicatiiStick (stickul cu aplicatii si pachete, NAV8 / STK0512A)"""
	return _vecin('HdsAplicatiiStick')


# STK0512A: peste atatia MiB liberi dupa pachet si rezerva (eMMC, radacina pe stick) locul nu se mai socoteste deloc:
# pachetele cele mai mari din feed (E2iPlayer 47 MiB desfacut, cu dependintele) incap oricum
LOC_FARA_SOCOTEALA_MIB = 512


def _numeDependinta(text):
	"""'python3-core (>= 3.14)' -> 'python3-core'"""
	return text.strip().split(' ', 1)[0].split('(', 1)[0].strip()


def dependinteNoi(catalog, nume):
	"""(octetii .ipk, numele) ai pachetelor `nume` si ai TUTUROR dependintelor lor neinstalate, din listele feedului (nu
	numai cele din catalog: python3-*, bibliotecile, driverele). Instalate = baza opkg a radacinii si a stickului pus.
	Dintre alternative (a | b) se ia prima instalata, altfel prima din liste. Pentru locul instalarii (STK0512A)."""
	rad = getattr(catalog, 'radacina', None) or '/'
	conf = catalog.configurare
	index, ofera = {}, {}
	dosar = P._cale(rad, conf.lists_dir)
	for sursa, _adresa in conf.surse:
		for s in P.citeste_strofe(os.path.join(dosar, sursa)):
			n = s.get('package', '')
			if not n or (conf.arhitecturi and s.get('architecture', '') not in conf.arhitecturi) or n in index:
				continue
			index[n] = (P._int(s.get('size')), [x for x in s.get('depends', '').split(',') if x.strip()])
			for o in s.get('provides', '').split(','):
				if o.strip():
					ofera.setdefault(_numeDependinta(o), n)
	instalate = set()
	for s in P.citeste_strofe(P._cale(rad, conf.status_file)):
		st = s.get('status', '').split()
		if 'installed' in st and 'not-installed' not in st:
			instalate.add(s.get('package', ''))
			instalate.update(_numeDependinta(o) for o in s.get('provides', '').split(',') if o.strip())
	try:
		S = _stickAplicatii()
		if S.gasesteStick(rad):
			instalate.update(S.instalate(rad))
	except Exception:
		pass
	total, noi, vazute, coada = 0, [], set(), list(nume)
	while coada:
		n = coada.pop(0)
		if not n or n in vazute or n in instalate:
			continue
		vazute.add(n)
		if n not in index:
			# un nume virtual (Provides) sau ceva ce nu e in liste (opkg spune singur ce lipseste)
			n = ofera.get(n, '')
			if not n or n in instalate or n in noi:
				continue
		if n in noi:
			continue
		marime, dep = index[n]
		noi.append(n)
		total += marime
		for d in dep:
			alt = [_numeDependinta(x) for x in d.split('|') if x.strip()]
			if any(a in instalate for a in alt):
				continue
			coada.append(next((a for a in alt if a in index or a in ofera), alt[0] if alt else ''))
	return total, noi


def memorieOpkg(radacina='/'):
	"""Memoria vazuta inainte de instalare pe H7, fara prag sau refuz nou."""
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
	"""STK0512A (Eduard 05.12.2026 08:47): locul pachetului si al dependentelor lui noi (HdsAplicatiiStick.planPachet).
	In memoria interna cand incape, ca pana acum (planul ramane neatins); altfel pe stickul ext4 legat sau pe primul stick
	bun: --dest=hdsstick, tintele cu destinatia lor si randul „Locul instalării” in fereastra de confirmare; fara loc
	nicaieri: (None, (mesaj, 'rau')), fara opkg. Stickul se leaga abia dupa confirmare (Lucrare._instaleaza)."""
	rad = getattr(catalog, 'radacina', None) or '/'
	memorie = memorieOpkg(rad)
	if memorie is not None:
		plan.setdefault('randuri', []).append(memorie)
	try:
		S = _stickAplicatii()
		if any(S.pachetPeStickLipsa(x.nume, rad) for x in pachete[:1]):
			# e deja pe stickul legat, care nu e pus: a doua copie in memoria interna ar ramane langa cea de pe stick
			return None, (S.textPeStickLipsa(), 'rau')
		nevoie = S.nevoiePachete(pachete)
		liber = S.liberMib(P._cale(rad, '/'))
		if liber < 0 or liber >= nevoie // 1048576 + 1 + S.REZERVA_INTERN_MIB + LOC_FARA_SOCOTEALA_MIB:
			# loc mult (eMMC, radacina pe stick): fara socoteala dependintelor, nimic schimbat
			return plan, None
		marime, noi = dependinteNoi(catalog, [x.nume for x in pachete])
		nevoie = max(nevoie, marime * S.FACTOR_DESFACUT)
		# drivere/firmware (fisiere in /lib), modulele de acces (pornesc la inceput si copia setarilor nu urmeaza
		# legaturile) si limbile (HdsLimbaRestaurare le cauta in memoria interna) raman interne cat incap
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
		# INS2: o greseala la citirea locului nu opreste instalarea in memoria interna (purtarea de pana acum)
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
	"""Catalogul nu numeste instalata o strofa half-installed; opkg o vede totusi."""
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
	"""Optiunile opkg ale unei teme (enigma2-plugin-skins-*), ca in imaginile OE-Alliance: --force-overwrite (tema poate
	aduce un fisier pe care imaginea il are; HdsTemeSuprascrise il copiaza inainte si il pune la loc dupa stergerea temei)
	si, la reinstalarea unei teme existente, --force-reinstall. Numai la
	teme; optiunea se aplica intregii comenzi, deci si dependintelor aduse odata cu tema (de pilda OAWeather)."""
	if not TS.eTema(nume):
		return tuple(optiuni)
	return tuple(optiuni) + (TS.OPTIUNI_ACTUALIZARE if actualizare else
		TS.OPTIUNI_INSTALARE + (TS.OPTIUNI_REINSTALARE if instalat else ()))


def deVerificat(catalog, p):
	"""pachetul se descarca si se citeste inainte de instalare: vine dintr-o sursa straina, e o extensie sau un plugin
	de sistem (cod Python) si lista nu spune pentru ce Python e (nici Depends, nici feedul unei imagini cu Python 2)"""
	return dinSursaStraina(catalog, p) and p.categorie in P.H.FELURI_VERIFICATE and p.python2 is None


def _cuVerificare(catalog, plan, pachete, comanda, nume, argumente=None, optiuni=()):
	"""Un pachet dintr-o sursa straina se descarca intai (opkg --download-only) si se citeste din cache-ul opkg, inainte
	de instalare (Lucrare): dupa Depends se vede numai o parte din pachetele pentru Python 2 (masurat: 34 din 69).
	`optiuni`: --force-depends pentru un pachet cu dependinte Python 2 (fara ea opkg nu descarca nimic: nimeni nu da
	python-core). Cu --force-overwrite (o tema) pachetul se descarca intai si din feedurile noastre: din el se afla ce
	fisiere ale imaginii suprascrie, ca sa fie copiate inainte (HdsTemeSuprascrise)."""
	teme = '--force-overwrite' in optiuni
	if not teme and not any(deVerificat(catalog, x) for x in pachete):
		return
	v = (argumente or opkgArguments)(comanda, nume, ('--download-only',) + tuple(optiuni))
	if v is not None:
		plan['verifica'] = v
		if teme:
			plan['teme'] = True
		plan['catalog'] = catalog
		# numele fisierelor din liste: opkg 0.8.0 pastreaza in cache data serverului, nu pe cea a descarcarii, si nu
		# scrie mereu randul "Downloading" (masurat pe receptorul de proba): asa se recunoaste si un pachet
		# ramas in cache
		plan['fisiere'] = [os.path.basename(x.fisier) for x in pachete if x.fisier]


def planActualizare(catalog, pachete, argumente=None, nota=None):
	"""(plan, None), (None, (mesaj, culoare)) sau (None, None) cand nu e nimic de actualizat"""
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
	# 0.7.6 (EXG): una dintre extensii cere o versiune mai noua a imaginii: tot planul duce la Actualizare software (un
	# mesaj, un buton); celelalte se actualizeaza aici dupa aceea, cand imaginea e la zi (TODO 15.11 07:35)
	trase = imagineTrasa(catalog, toate)
	if trase:
		return None, eroareImagine(trase, toate=len(pachete) > 1)
	# numai teme: --force-overwrite, ca la instalare (o versiune noua poate aduce alt fisier al imaginii); amestecate cu
	# alte extensii („Actualizează toate”): fara, ca optiunea sa nu ajunga la ele (o tema instalata tine deja fisierele ei)
	optiuni = optiuniTema(pachete[0].nume, actualizare=True) if all(TS.eTema(p.nume) for p in pachete) else ()
	# STK0512A: numai pachete de pe stick: --dest=hdsstick, ca si dependintele noi ale versiunii noi sa mearga pe stick
	# (opkg 0.10.0 libsolv pune versiunea noua in destinatia celei vechi, dar o dependinta noua in destinatia implicita,
	# adica memoria interna). Amestecate cu pachete din memoria interna: fara, fiecare ramane unde e.
	if all(getattr(p, 'destinatie', '') == 'hdsstick' for p in pachete):
		optiuni = tuple(optiuni) + ('--dest=hdsstick',)
	# upgrade nu instaleaza un pachet nou. install actualizeaza si pachetele cerute deja instalate.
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
		# "Actualizeaza toate": lista lor, fiecare cu versiunea noua (cel mult trei randuri, apoi "si inca N")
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
		'pachete': [p.nume for p in pachete], 'tinte': [_tinta(p) for p in pachete], 'din_catalog': True}
	# o versiune noua dintr-o sursa straina se citeste inainte (o actualizare numai pentru Python 2 ar strica pluginul)
	_tinteCompat(plan, compat)
	_cuVerificare(catalog, plan, toate, comanda, nume_opkg, argumente, optiuni)
	if compat:
		# opkg pastreaza destinatia pachetelor actualizate; locul nou priveste dependintele adaugate acum.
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
	# pachetele fara Installed-Size in starea opkg: marimea din fisierele lor; fara ea randul lipseste
	marime = P.marime_text(p.marime_instalat or P.marime_din_fisiere(p.nume))
	if marime:
		rand.append((_t('Eliberează'), marime))
	rand.append((_t('Feed'), s))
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
	"""un pachet al planului: numele, titlul, versiunea de dupa (la) si de dinainte (de), daca e modul de acces"""
	r = {'nume': p.nume, 'titlu': titluPachet(p), 'la': p.versiune or '', 'de': p.versiune_instalata or '',
		'acces': p.categorie == 'acces'}
	if getattr(p, 'destinatie', '') == 'hdsstick':
		r['destinatie'] = 'hdsstick'
	return r


def versiuneScurta(versiune):
	"""Versiunea fara partea de git a constructiei, pentru titlul de la sfarsitul lucrarii, care are un rand
	(2.4.1-git376+006598e-r1 -> 2.4.1); versiunea intreaga sta in randul de sub titlu si in jurnal."""
	return re.split(r'[-+~]git|\+', versiune or '', maxsplit=1)[0]


def numeCuVersiune(titlu, versiune):
	"""numele pachetului cu versiunea, pentru mesaje: "DAB+ din satelit 0.1.6"; cand versiunea e deja in nume
	("Alfa 2.26.09-11968"), numai numele"""
	v = (versiune or '').split(':')[-1]
	baza = v.rsplit('-', 1)[0] if re.search(r'-r[0-9]', v) else v
	cifre = re.findall(r'[0-9]+', baza)
	titlu = titlu or ''
	if not cifre:
		return titlu
	if '.'.join(cifre[:2]) in titlu:
		return titlu
	return ('%s %s' % (titlu, baza)).strip()


def rezultatePachete(plan, radacina='/'):
	"""([tintele facute], [tintele nefacute]) dupa opkg, din starea pachetelor: instalat sau actualizat = versiunea din
	plan e instalata; sters = nu mai e instalat"""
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
			if len(st) == 3 and st[0] in ('install', 'hold') and st[1:] == ['ok', 'installed']:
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
		else:
			stare_tinta = pe_stick if t.get('destinatie') == 'hdsstick' else inst
			facut = stare_tinta.get(t['nume']) == t['la'] if t['la'] else t['nume'] in stare_tinta
			if not facut and t.get('destinatie') != 'hdsstick':
				# STK0612A (AS543, 0.8.0: „cod -1 (opkg: 0; lucrare neverificata)” la modulele puse din Extensii): opkg a pus
				# tinta in alta destinatie decat radacina (stickul, cand fisierul lui era destinatia implicita); e instalata,
				# iar Lucrare o leaga si o muta in memoria interna (tinta['ajunsa_pe_stick'])
				if not alta:
					try:
						Sx = _stickAplicatii()
						alta.append(Sx.instalate(radacina) if Sx.gasesteStick(radacina) else {})
					except Exception:
						alta.append({})
				facut = alta[0].get(t['nume']) == t['la'] if t['la'] else t['nume'] in alta[0]
				if facut:
					t['ajunsa_pe_stick'] = True
		if facut and plan.get('inventar') and plan.get('fel') != 'sterge' and not t.get('ajunsa_pe_stick') and t.get('destinatie') != 'hdsstick':
			facut = _inventarPachet(radacina, conf, t['nume'])
		(bune if facut else rele).append(t)
	if S is not None and plan.get('fel') == 'sterge' and bune:
		try:
			S.reconciliaza(radacina)
		except OSError as e:
			_jurnal('application links after remove: %s' % e)
			return [], plan.get('tinte') or []
	return bune, rele


# ---------------------------------------------------------------- rezumatul listei descarcate

def instantaneu(catalog):
	"""{nume: versiune} ale pachetelor din liste, inainte de descarcare (pentru "nou" in rezumat)"""
	if catalog is None:
		return None
	return dict((n, p.versiune) for n, p in catalog.pachete.items() if p.versiune)


def rezumatListe(catalog, inainte=None, maxim=5):
	"""Ce contine lista dupa descarcare, pe randuri, pentru fiecare feed si sursa singura: cate pluginuri si care (cu
	versiunea; cel mult `maxim`, apoi "si inca N"), cele noi (care nu erau in lista de dinainte) si cele cu actualizare.
	Acelasi text pe televizor si in pagina web."""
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
	"""mesajul de la sfarsitul descarcarii listei (cerute de om): rezumatul, sau motivul pe intelesul omului si, daca
	s-a putut descarca macar o lista, rezumatul a ce este"""
	stare = stare or {}
	if stare.get('cod') == 0:
		return rezumatListe(catalog, inainte)
	motiv = stare.get('motiv') or _t('Lista extensiilor nu s-a putut descărca.')
	if catalog.surse_cu_lista:
		return motiv + '\n' + rezumatListe(catalog, inainte).split('\n', 1)[-1]
	return motiv


_PLAN_FISIER = []


def planFisierPeFir(f, gata, argumente=None, catalog=None):
	"""Pregateste un singur fisier; rezultatul si confirmarea raman pe firul interfetei."""
	if _PLAN_FISIER:
		return None
	from copy import copy
	from Components.HdsImportSurse import Lucrare as Citire
	# Verificarea modifica memoria de lucru a fisierului, nu randul inca afisat.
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
	"""(plan, None) sau (None, (mesaj, culoare)). `catalog`: pentru inlocuitorul unui fisier numai pentru Python 2."""
	if not f.utf8:
		return None, (_t('Numele fișierului nu se poate citi pe receptor. Redenumește-l fără diacritice.'), 'rau')
	# fisierul numai pentru Python 2 (0.6.8): de obicei aflat deja pe firul cautarii; altfel citit acum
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
	# 0.7.5: module .so facute numai pentru alt Python 3 (de pilda 3.7): nu se instaleaza (TODO 06.11 05:30)
	alt = altPythonPachet(f.cale, getattr(f, 'verdict', None))
	if alt:
		return None, (textAltPython(f.titlu, alt), 'rau')
	# 0.7.5 (CTU): pachetele Python de care porneste interfata nu se inlocuiesc (TODO 15.11 07:08)
	r = refuzPornire(getattr(f, '_citire', None) or f.cale, getattr(catalog, 'radacina', None) or '/')
	if r:
		return None, (textPornire(f.titlu, r), 'rau')
	# 0.7.6 (EX2): un fisier care cere o versiune mai noua a imaginii duce la Actualizare software, ca pachetele din feed
	trase = imagineTrasaFisier(catalog, f)
	if trase:
		return None, eroareImagine(trase)
	if noi:
		trase = imagineTrasa(catalog, noi)
		if trase:
			return None, eroareImagine(trase)
	cale = P.fisier_ipk_permis(f.cale)
	# 0.7.4: un fisier vechi care cere pachete Python 2: cu perechile python3 si --force-depends (vezi perechiPython3)
	py2 = dependintePython2([f])
	perechi, fara = perechiPython3(catalog, py2)
	if TS.eTema(getattr(f, 'nume', '')) and catalog is None:
		catalog = incarcaCatalog()
	optiuni = optiuniTema(getattr(f, 'nume', '') or '', ('--force-depends',) if py2 else (),
		instalat=_temaInregistrata(catalog, getattr(f, 'nume', '')))
	# PKG1412A (FEX1412E, jamp): cu aceeasi versiune deja instalata opkg 0.10 refuza fisierul („Refusing to load file ... as it
	# matches the installed version”, apoi „No candidates to install <cale>”), iar ecranul spunea „nu se mai află în feed”.
	# Omul care pune din nou fisierul vrea sa-l reinstaleze: --force-reinstall (probat pe opkg-ul imaginii, cod 0).
	radacina = getattr(catalog, 'radacina', None) or '/'
	reinstalare = bool(f.nume and f.versiune) and versiuneInstalata(f.nume, radacina) == f.versiune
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
		# intai fraza despre verificare: o cale lunga (pana la 255 de semne) o impingea sub marginea notei; calea
		# scurtata la mijloc, ca sa ramana numele fisierului
		'nota': _t('Nu este verificată de HD Satelit. Extensie dintr-un fișier %s: %s') % (deUnde(f.cale, f.retea),
			P.scurt_mijloc(f.cale_text, 70)),
		'externe': [], 'buton': N_('Instalează'), 'argumente': a, 'repornire': True, 'pachete': [f.nume or f.cale],
		'cale_fisier': cale, 'teme': '--force-overwrite' in optiuni, 'inventar': True,
		# PKG1412A: dependintele fisierului neinstalate: listele opkg se descarca din nou daca au peste o ora (Lucrare)
		'dependinte_fisier': dependinteNeinstalate(getattr(f, 'depinde', None) or (), radacina),
		'tinte': [{'nume': f.nume, 'titlu': f.titlu, 'la': f.versiune or '', 'de': '', 'acces': False}]
			if P.nume_valid(f.nume or '') else []}
	_tinteCompat(plan, compat)
	if compat:
		return cuLocStick(catalog, plan, [f] + noi)
	return plan, None


LISTE_VECHI_S = 3 * 24 * 3600


def listeLipsesc(radacina='/', acum=None, secunde=None):
	"""True cand dosarul listelor opkg exista, dar nicio lista a surselor nu e descarcata sau cea mai noua are peste 3 zile
	(`secunde`, daca e dat: PKG1412A, un fisier cu dependinte neinstalate le cauta in liste de cel mult LISTE_PROASPETE_S);
	fara dosar (probe, imagini fara opkg) sau la orice eroare False, ca pana acum."""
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


# ASF0312A (03.12.2026, Aplicatii pe SF8008, cod 255): opkg a cerut pachetul din lista veche (2026.12.01.4), iar serverul avea
# deja 2026.12.02.1 („wget returned 8”, 404, „Perhaps you need to run 'opkg update'?”). La instalarea si actualizarea din
# feed, Lucrare descarca lista din nou cand e mai veche de LISTE_PROASPETE_S, si o data dupa un 404 la un .ipk, apoi
# reface planul din lista noua (tintele cu versiunea noua) si incearca o singura data din nou.
LISTE_PROASPETE_S = 3600
TEXT_LISTE_VECHI = N_('Lista extensiilor e mai veche de o oră: o descarc din nou înainte de instalare...')
TEXT_LISTE_404 = N_('Pachetul nu mai era pe server, fiindcă lista extensiilor era veche. Am descărcat-o din nou și încerc încă o dată...')
TEXT_LISTE_A_DOUA = N_('Am descărcat din nou lista extensiilor și am încercat a doua oară, tot fără succes.')
TEXT_LISTE_NEDESCARCATE = N_('Lista extensiilor nu s-a putut descărca din nou.')
TEXT_LISTE_TOT_VECHE = N_('Am descărcat din nou lista extensiilor, dar ea cere tot versiunea care lipsește pe server.')
TEXT_LISTE_FARA_PACHET = N_('Extensia nu mai este în lista nouă a extensiilor.')


def listeVechiDe(radacina='/', secunde=LISTE_PROASPETE_S, acum=None):
	"""True cand listele surselor opkg sunt descarcate, dar cea mai noua are peste `secunde`; fara dosar, fara nicio lista
	(acolo e listeLipsesc) sau la orice eroare False."""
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
	"""True cand opkg n-a gasit pe server un .ipk din lista lui (404: „wget returned 8” la un .ipk, fara erori de retea, sau
	„Perhaps you need to run 'opkg update'”)."""
	t = '\n'.join(linii or ()).lower()
	try:
		if P._server_a_raspuns(t) == 'pachet':
			return True
	except Exception:
		pass
	return "perhaps you need to run 'opkg update'" in t and 'wget returned 8' in t


def biblioteciPentruFisier(cale):
	"""0.7.8: ce se pune din feedul nostru inaintea fisierului .ipk `cale` (Components/HdsBibliotecaLipsa.pachetePentruIpk: bibliotecile
	din harta cerute de programele lui, pentru procesorul receptorului, care lipsesc), {} la orice eroare. Pe firul lucrarii."""
	try:
		return _vecin('HdsBibliotecaLipsa').pachetePentruIpk(cale) or {}
	except Exception as e:
		_jurnal('bibliotecile fisierului: %s' % e)
		return {}


# 0.7.4: un .ipk pus direct in /tmp (incarcat din pagina web sau copiat de om) sta in RAM pana la repornirea intreaga
# (/tmp e tmpfs: repornirea interfetei nu-l sterge). Dupa instalarea lui reusita din fila Din fisier se sterge. De pe
# stick, disc, retea sau din alte dosare nu se sterge nimic: sunt fisierele omului.
DOSARE_TMP = ('/tmp', '/var/volatile/tmp')


def stergeIpkDinTmp(cale, radacina='/'):
	"""Sterge fisierul .ipk `cale` (calea reala din P.fisier_ipk_permis) numai cand sta direct in /tmp, e un fisier
	obisnuit si nu e o legatura. True daca l-a sters."""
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


# 0.7.4 (randul 816, jurnalele testerilor din 31.10): extensiile din afara au uneori scripturile (preinst, postinst,
# prerm, postrm) scrise pe Windows: cu BOM in fata lui #!/bin/sh sau cu randuri CRLF. Shell-ul nu le poate porni
# („﻿#!/bin/sh: No such file or directory”), deci configurarea sau stergerea extensiei cade. Inainte de fiecare
# lucrare opkg, scripturile din dosarul info al lui opkg care au BOM sau CRLF se scriu din nou fara ele (acelasi mod de
# fisier, prin .nou si rename); celelalte nu se ating. Cel mult SCRIPT_MAXIM octeti pe script.
SCRIPTURI_PACHET = ('.preinst', '.postinst', '.prerm', '.postrm')
SCRIPT_MAXIM = 256 * 1024
BOM = b'\xef\xbb\xbf'
# randuri din iesirea unei lucrari incheiate cu codul 0 care arata ca scriptul extensiei n-a facut tot (o pagina HTML
# descarcata in locul arhivei, o arhiva taiata, o comanda care nu exista pe aceasta imagine): extensia e pusa, dar poate
# nu merge, deci rezultatul nu mai spune „Terminat fără erori.”
SEMNE_SCRIPT_RAU = ('invalid tar magic', 'truncated input file', 'not in gzip format', 'unexpected end of file',
	': command not found', 'syntax error')


# FRZ 0.7.7 (pachetul de testeri 2445, Vu+ Uno 4K SE 0.7.6: firul interfetei 3,9 s in f.read <- reparaScripturiPachete <-
# _instaleaza, inainte de fiecare opkg din Extensii): toate scripturile pachetelor (sute) se citeau de fiecare data. Stampila de
# langa dosarul info tine ora dosarului (mtime, o schimba numai adaugarea, stergerea sau inlocuirea unui fisier) si clipa
# verificarii: cu dosarul neschimbat nu se citeste nimic; altfel numai scripturile cu ctime de la verificarea trecuta incoace
# (ctime o pune nucleul la orice scriere sau mutare, nu se poate pastra din arhiva pachetului ca mtime). Fara stampila (prima
# lucrare dupa actualizare) se citesc toate, ca inainte.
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
	"""Scoate BOM-ul si CR-urile din scripturile pachetelor din dosarul info al lui opkg. Intoarce numele reparate."""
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
		# ora dosarului de dupa reparatii (os.replace o schimba) si clipa de dinaintea citirii: ce s-a scris intre timp se
		# vede data viitoare
		# sisteme de fisiere cu ora pe secunda (jffs2): o ora a dosarului din ultimele 2 s nu se crede, iar pragul ctime
		# coboara cu 2 s
		dupa = os.stat(dosar).st_mtime_ns
		if time.time_ns() - dupa < 2 * 10 ** 9:
			dupa = 0
		with open(stampila + '.nou', 'w') as f:
			f.write('%d %d\n' % (dupa, inceput - 2 * 10 ** 9))
		os.replace(stampila + '.nou', stampila)
	except OSError as e:
		_jurnal('stampila scripturilor: %s' % e)
	return reparate


def eroareScriptPachet(linii):
	"""Primul rand din iesire care arata o eroare a scriptului extensiei (SEMNE_SCRIPT_RAU), scurtat; '' daca nu e."""
	for linie in linii or ():
		text = linie if isinstance(linie, str) else str(linie)
		mic = text.lower()
		if any(s in mic for s in SEMNE_SCRIPT_RAU) or mic.lstrip().startswith('﻿#!'):
			return P._curat(text.strip(), 160)
	return ''


# ---------------------------------------------------------------- jurnalul opkg si pluginurile

def scrieJurnal(linie, sincron=False):
	"""iesirea opkg, intreaga, pentru service si pentru testeri: JURNAL_OPKG, in dosarul jurnalelor de pe memoria
	interna (ramane dupa repornire), cel mult P.MARIME_JURNAL plus o copie veche (.1); fara a urma o legatura simbolica
	pusa in locul fisierului; numele si parola din adresele surselor nu se scriu (P.fara_parola). sincron (fsync):
	numai randurile de rezumat (inceputul si sfarsitul lucrarii, avertismentele), ca sa ramana si dupa o repornire dura"""
	# Dupa actualizare, apelantul nou poate intalni modulul vechi deja incarcat.
	# Foloseste atunci scriitorul lui, fara reimport si fara pierderea randului.
	scriitor = getattr(P, 'scrie_jurnal_fundal', None) or P.scrie_jurnal_rotit
	scriitor(JURNAL_OPKG, '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'),
		P._curat(P.fara_parola(linie), 400)), P.MARIME_JURNAL, sincron)


def ceFaceOpkg(pid, proc='/proc'):
	"""JRZ0112C a0c56b53/b6911aec (Vu+ Duo 4K SE, 0.8.0): o instalare a stat 94 s fara niciun rand de la opkg si s-a
	incheiat cu cod -1, iar jurnalul nu spunea nici cine a oprit-o, nici la ce astepta opkg. Textul scurt pentru jurnal:
	starea si wchan ale lui opkg si copiii lui (numele programului si, pentru o adresa, numai gazda). Numai /proc (RAM),
	cel mult 8 copii; "" cand nu se poate afla. Nu arunca."""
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
	"""Programul enigma2 de pe disc nu mai e cel care ruleaza (Components/HdsPluginExtern.imagineSchimbataPeDisc); False
	cand nu se poate afla"""
	try:
		try:
			from Components.HdsPluginExtern import imagineSchimbataPeDisc
		except ImportError:  # probe pe PC
			from HdsPluginExtern import imagineSchimbataPeDisc
		return bool(imagineSchimbataPeDisc())
	except Exception as e:
		_jurnal('programul imaginii schimbat: %s' % e)
		return False


# 0.7.7 (UPD, asistenta 683170, TODO 16.11 00:10): dupa un opkg care a schimbat enigma2-hdsatelit, pluginurile nu se mai
# recitesc in procesul vechi; interfata se reporneste (pe televizor singura, dupa cateva secunde; in pagina, butonul)
TEXT_IMAGINE_SCHIMBATA = N_('Programul imaginii s-a schimbat. Interfața trebuie repornită ca să-l folosească.')


def reincarcaPluginuri(plugins=None):
	"""dupa opkg: pluginurile sterse dispar imediat; cele noi apar imediat doar daca nu cer repornire (in imaginea
	aceasta, un plugin nou fara needsRestart=False apare dupa repornirea interfetei: plugins.restartRequired).
	0.7.7 (UPD): cand opkg a schimbat programul imaginii (enigma2-hdsatelit) sub interfata care ruleaza, lista nu se mai
	citeste: pluginurile C++ si modulele noi ar cadea in procesul vechi; intoarce True (repornirea e ceruta)."""
	if imagineSchimbata():
		scrieJurnal('programul imaginii (enigma2-hdsatelit) s-a schimbat pe disc sub interfata care ruleaza: pluginurile nu '
			'se recitesc, interfata trebuie repornita', True)
		# 0.7.8 (CM3): si cand omul inchide ecranul inainte de repornire sau lucreaza din pagina web: repornirea ceruta ca
		# dupa o actualizare (ecranul si pagina o ofera, singura in standby, Components/HdsActualizari.py)
		try:
			try:
				from Components import HdsActualizari
			except ImportError:  # probe pe PC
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


# ---------------------------------------------------------------- descarcarea listei (opkg update)

def pastreazaPanaLaSfarsit(ipkg):
	"""tine IpkgComponent-ul unei descarcari pana se termina (o singura data)"""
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
	"""dupa opkg update, listele surselor HD Satelit care nu sunt cele din ultima stare.json
	semnata se sterg (Components/HdsActualizari.pazeste_listele), ca un pachet pus pe serverul nostru de altcineva sa
	nu se vada si sa nu se instaleze din Extensii. 0.7.5 (FED): cand feedul se republica in timpul descarcarii, in locul
	listei noi se pune copia semnata de dinainte (pastreazaListeleHds). Intoarce numele listelor nepotrivite (sterse si
	puse la loc), pentru reincercare."""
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
	"""PLG1512A (15.12.2026, Eduard 11:29: lista de pluginuri in minute): pe firul de lucru de la sfarsitul lui opkg
	update, dupa paza listelor: sha256 al fiecarei liste (HdsPachete.amprente_liste), semnul stat al fisierelor opkg (_semn)
	si ora celei mai noi liste. None la orice eroare: atunci catalogul se citeste din nou, ca inainte."""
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
	"""PLG1512A: dupa un opkg update, starea listelor (stareListe) cand catalogul `catalog` (citit cu semnul `semnVechi`)
	a fost citit chiar din aceleasi liste, octet cu octet, iar configurarea (/etc/opkg) si starea pachetelor (status) nu
	s-au schimbat; atunci catalogul ramane bun si nu se mai citeste a doua oara (pe Zgemma H8.2H: 8-20 s). None in orice
	alt caz (o lista noua sau stearsa de paza, alta sursa, o instalare, starea necunoscuta): catalogul se citeste din nou."""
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
	"""chiar inainte de opkg update: copia listelor HD Satelit (Components/HdsActualizari.pastreaza_listele)"""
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
	"""opkg update. `ipkg`: IpkgComponent-ul ecranului, cu ascultatorul lui pus deja; altfel unul nou (pagina).
	Descarcarea se tine aici pana la sfarsit, deci se vede si de pe televizor, si din pagina. La sfarsit:
	STARE['descarcare'] = {'cod', 'motiv', 'cand', 'rezerva'} si catalogul paginii se citeste din nou. `rezerva`: a doua
	descarcare, de pe serverul de rezerva al feedului extern (treciPeRezerva). `reincercare`: descarcarea pornita de
	reincearcaListele (listele HD Satelit nepotrivite cat se republica feedul), care nu se mai reincearca."""
	d = ipkg if ipkg is not None else IpkgComponent()
	linii = []
	STARE['ultima_descarcare'] = time.time()
	# pagina web: descarcarea de acum e cea de pe serverul de rezerva al feedului extern
	STARE['rezerva_acum'] = rezerva
	if inainte is None:
		inainte = instantaneu(_CATALOG['catalog'])
	# OPK1: notes of the image during this download (a dead foreign source skipped, waiting for another opkg),
	# for the web page while it runs and with the result
	note = STARE['note_descarcare'] = []
	# PLG1512A: starea listelor dupa descarcare (stareListe, pe firul de lucru de la sfarsit), pentru listeNeschimbate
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
			# PLG1512A: listele au iesit octet cu octet aceleasi (feedul nu s-a schimbat): catalogul paginii ramane, numai
			# ora listei si semnul fisierelor se iau din nou; altfel se citeste din nou, ca inainte
			try:
				c = _CATALOG.get('catalog')
				dupa = listeNeschimbate(c, _CATALOG.get('semn'))
				if dupa is not None and not _CATALOG.get('vechi', True):
					_CATALOG['semn'] = dupa['semn']
					c.varsta_liste = dupa['varsta']
					# catalogul tinut minte (FIR1512A: catalogPublicat, pentru urmatoarea deschidere a ecranului) e bun si
					# pentru generatia citirilor de dupa acest opkg update: nimic nu s-a schimbat
					if 'generatie' in _CATALOG:
						_CATALOG['generatie'] = P._generatie_strofe
				else:
					dupa = None
			except Exception as eroare:  # orice neprevazut: ca inainte, catalogul se citeste din nou
				print('[HdsExtensii] listele de dupa descarcare: %r' % (eroare,))
				dupa = None
			if dupa is None:
				catalogVechi()
	d.addCallback(eveniment)
	pazite = {'gata': False, 'liste': []}
	def verificaListele():
		pazite['liste'] = pazesteListeleHds()
		pazite['gata'] = True
		# PLG1512A: dupa paza (care poate sterge sau pune la loc liste), pe acelasi fir de lucru; o greseala aici nu strica
		# descarcarea (fara stare, catalogul se citeste din nou, ca inainte)
		try:
			STARE['dupa_descarcare'] = stareListe()
		except Exception as eroare:
			print('[HdsExtensii] starea listelor dupa descarcare: %r' % (eroare,))
	# Ipkg tine descarcarea ocupata si amana toate callbackurile pana se termina paza.
	# Implementarile de proba care nu au aceasta poarta pastreaza ordinea sincrona.
	pregateste = getattr(d, 'pregatesteFinalulInFundal', None)
	if pregateste is not None:
		pregateste(verificaListele)

	def paza(e, parametru):
		if e == IpkgComponent.EVENT_DONE:
			d.removeCallback(paza)
			liste = pazite['liste'] if pazite['gata'] else pazesteListeleHds()
			# PLG1512A: reincercarea dupa 45 s e pentru feedul republicat in timpul unei descarcari reusite; dupa o
			# descarcare cazuta (fara retea: wget 4) ar mai tine opkg ocupat inca un lant de incercari, degeaba
			if liste and not reincercare and parametru == 0:
				reincearcaListele()
			if parametru != 0:
				treciPeRezerva(linii)
	# paza listelor HD Satelit inaintea ascultatorului ecranului (pus deja), care citeste
	# catalogul chiar la EVENT_DONE: o lista nesemnata nu se vede nici o data
	ascultatori = getattr(d, 'callbackList', None)
	if isinstance(ascultatori, list):
		ascultatori.insert(0, paza)
	else:
		d.addCallback(paza)
	pastreazaPanaLaSfarsit(d)
	pastreazaListeleHds()
	d.startCmd(IpkgComponent.CMD_UPDATE)
	return d


# 0.7.5 (FED, TODO 14.11 02:12): listele HD Satelit nepotrivite dupa opkg update (feedul se republica chiar atunci; s-au pus
# la loc cele semnate de dinainte sau s-au sters): inca un opkg update, o singura data, dupa atatea ms, numai daca nu
# lucreaza deja opkg. Serverul trece publicarea deodata; peste cateva secunde listele si stare.json sunt iar din aceeasi.
INTARZIERE_REINCERCARE_LISTE_MS = 45000
FABRICA_CEAS = None     # eTimer; probele de pe PC dau altul
_reincercareListe = {'ceas': None}


def reincearcaListele():
	"""programeaza descarcarea reincercata (pornesteDescarcarea(reincercare=True)); False cand e deja programata sau nu
	se poate (pe PC fara ceas)"""
	if _reincercareListe['ceas'] is not None:
		return False
	fabrica = FABRICA_CEAS
	if fabrica is None:
		try:
			from enigma import eTimer as fabrica
		except ImportError:  # probe pe PC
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


# rezerva feedului extern (0.7.4): dupa trecere, inca un opkg update, pornit putin mai tarziu (ascultatorii descarcarii
# cazute pot porni ei ceva chiar acum) si numai daca nu lucreaza deja opkg
INTARZIERE_REZERVA_MS = 2000
_rezerva = {'ceas': None, 'ascultatori': []}


def rezervaAsteapta():
	"""True cat timp descarcarea de pe serverul de rezerva e programata (treciPeRezerva), dar nu a pornit inca"""
	return _rezerva['ceas'] is not None


def laRezerva(cb):
	"""Ecranul Extensii, deschis cand a cazut moneasoftware.com: cb(d) primeste descarcarea de pe serverul de rezerva
	(IpkgComponent-ul ei, ca sa o urmareasca pana la sfarsit, cu mesajul si catalogul ca la o descarcare a lui), sau
	cb(None) daca nu a mai pornit (alta lucrare opkg ruleaza). O singura data."""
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
	"""opkg update cu cod de eroare: daca a cazut lista feedului extern de pe moneasoftware.com, sursa trece pe rezerva
	(Components/HdsPluginuriExterne.dupa_update) si lista se descarca inca o data, de acolo. Omul nu face nimic: Extensii
	reciteste catalogul la sfarsitul descarcarii, iar ModuleLipsa si DriverLipsa reincearca singure."""
	try:
		if not _X().dupa_update(list(linii)):
			return False
	except Exception as e:
		_jurnal('rezerva feedului extern: %s' % e)
		return False
	scrieJurnal('moneasoftware.com nu raspunde: feedul pluginurilor externe trece pe serverul de rezerva')
	try:
		from enigma import eTimer
	except ImportError:  # probe pe PC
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


# ---------------------------------------------------------------- lucrarea opkg (instalare, actualizare, stergere)

def dosarPluginPachet(nume, radacina='/'):
	"""INS2 (0.8.0): dosarul pluginului unui pachet instalat, din info/<nume>.list (un singur fisier, nu catalogul), pentru
	plugin.png din fereastra instalarii si a stergerii; '' cand pachetul nu e instalat sau nu are plugin"""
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
		self.posedateInainte = set()
		self.pachete = [t['nume'] for t in plan.get('tinte', ()) if P.nume_valid(t.get('nume', ''))]
		self.conf = P.citeste_configurarea(radacina)

	def cale(self, nume):
		if not isinstance(nume, str) or not nume.startswith('/') or '\\' in nume or '\x00' in nume or (
				posixpath.normpath(nume) != nume or nume == '/'):
			raise ValueError('invalid package path')
		cale = P._cale(self.radacina, nume)
		rac = self._real(self.radacina)
		# pe receptor radacina e "/": orice cale absoluta e inauntru, fara realpath pe fiecare fisier (TMS1)
		if rac != '/' and os.path.commonpath((rac, self._real(os.path.dirname(cale)))) != rac:
			raise ValueError('path outside root')
		return cale

	def _real(self, cale):
		"""os.path.realpath, tinut minte cat dureaza o trecere prin listele pachetelor (_liste). TMS1 (24.11.2026,
		tamiciav7, SF8008 0.7.9: instalarea unui plugin mic din Extensii 53 s, opkg singur 1-2 s): _liste chema realpath pe
		dosarul fiecaruia din cele ~21.000 de fisiere ale pachetelor instalate, ~20 s pe un Octagon, o data la pregatire si
		inca o data la sfarsit (la stergere de trei ori). Dosarele se repeta, iar in timpul unei treceri nu se schimba."""
		tinute = getattr(self, '_realeTinute', None)
		if tinute is None:
			return os.path.realpath(cale)
		r = tinute.get(cale)
		if r is None:
			r = tinute[cale] = os.path.realpath(cale)
		return r

	# OPK0: tinte de legaturi care nu sunt fisiere de pastrat (nucleul le schimba singur)
	PSEUDO = ('/proc', '/sys', '/dev', '/run', '/tmp', '/var/volatile')
	# OPK0: copiile arhivate dupa o verificare cu fisiere schimbate (pastrate/config-*): cel mult atatea si atatia octeti,
	# cele mai vechi se sterg (cele de ~65 MB din 0.7.7-0.7.9 ies primele)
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
		"""Sterge arhivele vechi din pastrate/: raman cel mult PASTRATE_MAXIM si cel mult PASTRATE_OCTETI (cele mai noi).
		pastreaza: numele copiei arhivate chiar acum, care ramane oricat de mare ar fi. -> lista celor sterse."""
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
			# copia de acum ramane; granita (numar si octeti) se socoteste numai pe cele pastrate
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
				# OPK0: o legatura fara tinta ramane un nume simplu (se pastreaza ca legatura), nu opreste copia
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
		"""functie(...) cu realpath tinut minte (_real) pe toata durata ei; o chemare din interiorul alteia foloseste acelasi."""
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
		# OPK1 (25.11.2026, Octagon SF8008, stergerea din Extensii 70-85 s, opkg singur 1-2 s): aproape tot timpul era aici,
		# _cheie pe fiecare din cele ~22.000 de randuri ale listelor, de doua ori la pregatire si o data la sfarsit, pe un fir
		# care isi imparte lacatul Python cu interfata. Cheia se socoteste acum o data pe dosar (realpath-ul tine numai de
		# dosar, numele fisierului se pune la coada, acelasi rezultat), iar listele citite se tin cat dureaza trecerea
		# (_cuReale): a doua chemare din pregatire nu le mai citeste.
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
		"""{cheie: {pachete}} din /var/lib/opkg/info/*.list (fara scripturi)."""
		proprietari = {}
		dosar = self.cale(self.conf.info_dir)
		if not os.path.isdir(dosar):
			return proprietari
		dosare = {}      # dosarul din lista -> inceputul cheii (None: caile din el nu sunt bune)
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
			# acelasi rezultat ca relpath fata de "/", fara el (TMS1)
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
		# proprietari None (INS2): listele celorlalte pachete nu se mai citesc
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
				# TMS1: fara fsync pe fiecare din cele ~1.800 de fisiere (11 s pe SF8008); o singura golire (os.sync)
				# inaintea lui index.json pastreaza aceeasi garantie: indexul nu exista inainte ca toate copiile sa fie pe disc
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
		# OPK0: tinta se tine minte numai pentru o legatura care are tinta reala (nu una lipsa sau din /proc)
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
		# TMS1: la stergere, _cheie si cale se cheama si in afara lui _liste, pe fiecare executabil si configurare
		return self._cuReale(self._pregatesteAcum)

	# INS2 (26.11.2026, ZGEMMA H8.2H Plus 0.7.8, Eduard: „inainte se instala in cateva secunde”): Radio online se instala in
	# ~2 minute si se stergea in ~4, opkg singur 3 s. Timpul era aici: listele tuturor pachetelor (~13.000 de randuri, cu
	# realpath si cheie pe fiecare), inventarul tuturor executabilelor si, la stergere, copia lor si a tot /etc. Acum se
	# citesc numai fisierele pachetelor atinse (info/<pachet>.list, .conffiles, .postinst) si numele din DIRECTOARE (listdir,
	# fara cheie). Ramane: configurarile pachetului scos (conffiles si fisierele lui din /etc) se pun la loc dupa stergere,
	# iar executabilele copiate de postinst-ul lui se tin minte la instalare si se sterg cu el. _liste ramane pentru probe.

	def _infoPachet(self, pachet, ext):
		"""randurile (caile absolute, normalizate) din info/<pachet>.<ext>; [] cand lipseste"""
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
		"""numele din DIRECTOARE, un singur nivel (listdir, fara walk si fara realpath)"""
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
		# OPK0: arhivele vechi (si cele mari, de dinainte) se curata la fiecare lucrare, nu numai cand apare una noua
		self.curataPastrate()
		# A copy without its committed index predates any package command.
		if os.path.isdir(self.copie):
			shutil.rmtree(self.copie)
		self.date = self._json(self.registru, {})
		# configurarile pachetelor atinse: din status (strofa lor) si din info/<pachet>.conffiles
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
			# fisierele copiate de postinst-ul unei versiuni de dinainte a aceluiasi pachet, inca neschimbate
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
				configurari.add(n)       # o legatura fara tinta se pastreaza ca legatura
		# fisierele pachetului din /etc (din lista lui), afara de scripturile de servicii
		for p in self.pachete:
			for n in self._infoPachet(p, '.list'):
				if n.startswith('/etc/') and not n.startswith(self.SCRIPTURI_SERVICII) and (
						os.path.lexists(self.cale(n)) and not os.path.isdir(self.cale(n))):
					configurari.add(n)
		for n in tuple(configurari):
			if os.path.islink(self.cale(n)) and os.path.exists(self.cale(n)) and not self._pseudo(n):
				configurari.update(self._fisiere(n, True))
		# pseudo-sistemele de fisiere (tinta unei legaturi ca /etc/mtab) nu sunt configurari: se schimba singure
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
		# executabilele tinute minte la instalare: cele neschimbate se sterg odata cu pachetul, celelalte raman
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

	def incheie(self, oprit=False, configurate=()):
		return self._cuReale(self._incheieAcum, oprit, configurate)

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
					# un fisier care era inainte (al altui pachet sau al omului) nu e al pluginului; nici unul din lista lui
					# (il sterge opkg) si nici o configurare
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
	"""AS540 (asistentele 069577 si 482374, SF8008 0.8.0): dupa o stergere din Extensii (televizor sau pagina web),
	semnul navigatorului scos de om (/etc/enigma2/hds-navigator-scos), pe care il citeste NAV10 (navigatorAutomat).
	Postrm-ul lui hds-navigator 0.7.0-r50..r52 se oprea la "install -d" (comanda lipseste pe receptor; set -e) inainte de
	semn, iar navigatorul revenea singur la pornirea interfetei sau la primul zap. [numele semnate acum]"""
	pol = _politicaPluginuri()
	rez = []
	for t in bune or []:
		if t.get('nume') == pol.NAVIGATOR and pol.rememberNavigatorRemoved(radacina):
			rez.append(t['nume'])
	return rez


def numaiPostrmAcoperit(linii, nume):
	"""AS540: opkg a iesit cu eroare numai din postrm-ul pachetelor `nume`, sterse deja (opkg scoate fisierele si starea
	inainte de postrm), al caror rost il face imaginea (semneazaScoase). Orice alt rand de eroare: False."""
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
			r'returned status [0-9]+\.?', s)
		if m:
			if m.group(1) not in nume:
				return False
			vazut = True
			continue
		# mesajul shell-ului din scriptul cazut: "//var/lib/opkg/info/hds-navigator.postrm: line 3: install: command not found"
		m = re.match(r'\S*/var/lib/opkg/info/([a-z0-9+.-]+)\.postrm: ', s)
		if m:
			if m.group(1) not in nume:
				return False
			continue
		if colectate or re.search(r"error|failed|cannot|can't|returned|fatal|not found", s, re.I):
			return False
	return vazut


# Contract pasiv al distributiei originale 6.5.0. IPK-ul etichetat 6.5.0
# nu contine aceste resurse; arhiva sursa fixata contine instalatorul complet.
# Citim numai datele lui literale, fara shell, import sau executarea pluginului.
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
	return plan.get('fel') != 'sterge' and (MIZOU_PACHET in (plan.get('pachete') or []) or
		any(t.get('nume') == MIZOU_PACHET for t in plan.get('tinte') or []))


def _mizouSuma(date):
	return hashlib.sha256(date).hexdigest()


def _mizouCiteste(cale, maxim=4*1024*1024):
	with os.fdopen(os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)), 'rb') as f:
		s = os.fstat(f.fileno())
		if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > maxim:
			raise ValueError('fisier Mizou nevalid')
		date = f.read(maxim+1)
		# Windows 3.12 expune ctime diferit prin handle si cale dupa chmod.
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
		# Bancul PC cere FILE_SHARE_DELETE pentru aceeasi semantica de
		# unlink a unui fisier deschis ca pe sistemul tinta POSIX.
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
	# Fisierul gol este creat explicit de originalul autentificat, nu dedus din .py2.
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
	"""Copie durabila unica si recuperare exclusiva a resurselor aceleiasi versiuni."""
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

	def _scrie(self, relativa, date, mod=0o600, exclusiv=False, valideaza=None):
		cale = self.cale(relativa, True)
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
				# Descriptorul retinut impiedica reutilizarea inode-ului dupa o
				# inlocuire concurenta, chiar daca noul fisier are aceiasi octeti.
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
		# STARE este numai citita; traducerea autentica PYR ramane octet-identica.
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

	def pregateste(self):
		if self._versiune() == MIZOU_VERSIUNE:
			self._sursa()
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
		# Recuperarea unei incercari intrerupte precede orice alta comanda opkg.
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
				elif (_mizouCiteste(self.cale(rel)), stat.S_IMODE(os.stat(self.cale(rel)).st_mode)) != (dateConfig, meta['mod']):
					raise ValueError('configuratie concurenta; copia Mizou pastrata')
		self.config = self._configuratia()
		for rel, (dateConfig, mod) in self.config.items():
			self._scrie(MIZOU_STOC+'/config/'+rel, dateConfig)
		self._jurnalConfig(False)
		self.pregatita = True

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

	def incheie(self):
		try:
			if not self.pregatita or self.resurse is None or self.config is None:
				raise ValueError('Mizou nu a fost pregatit')
			# Nu suprascriem o configuratie salvata concurent. Copia veche ramane pentru reluare.
			for rel, (date, mod) in self.config.items():
				cale = self.cale(rel)
				if not os.path.lexists(cale):
					self._scrie(rel, date, mod, exclusiv=True)
			if self._configuratia() != self.config:
				raise ValueError('configuratia Mizou s-a schimbat; copia pastrata')
			self._valideaza()
			for nume in MIZOU_FISIERE:
				rel = MIZOU_BAZA+'/'+nume
				cale = self.cale(rel)
				if not os.path.lexists(cale):
					self._scrie(rel, self.resurse[nume], MIZOU_FISIERE[nume][2], True, self._valideaza)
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
			if self._configuratia() != self.config:
				raise ValueError('configuratie Mizou schimbata la publicare')
			# Punct de commit durabil: nu stergem jurnalul inainte de fsync.
			# La urmatoarea lucrare, setarile salvate intre instalari sunt legitime.
			self._jurnalConfig(True)
			return True
		except Exception:
			# Retragem numai fisierele publicate de incercarea noastra, niciun inode concurent.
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


def _inventarPachet(radacina, conf, nume):
	"""Lista reala si toate caile sale, fara importarea sau executarea extensiei."""
	try:
		cale = P._cale(radacina, conf.info_dir) + '/' + nume + '.list'
		with open(cale, 'rb') as f:
			randuri = f.read(4 * 1024 * 1024 + 1)
		if len(randuri) > 4 * 1024 * 1024:
			return False
		cai = [r.split('\t', 1)[0].strip() for r in randuri.decode('utf-8', 'surrogateescape').splitlines() if r.strip()]
		return bool(cai) and all(c.startswith('/') and '..' not in c.split('/') and
			os.path.exists(P._cale(radacina, c)) for c in cai)
	except (OSError, ValueError):
		return False


class RecuperareRegistru(object):
	"""Detaseaza exclusiv strofa half-installed fara niciun fisier info.

	Jurnalul durabil permite revenirea tintita, inclusiv dupa intreruperea procesului.
	Nu restaureaza niciodata intreaga baza peste modificarile altor pachete.
	"""
	def __init__(self, radacina, plan):
		self.radacina, self.plan = radacina, plan
		self.conf = P.citeste_configurarea(radacina)
		self.status = P._cale(radacina, self.conf.status_file)
		self.info = P._cale(radacina, self.conf.info_dir)
		self.dosar = P._cale(radacina, '/var/lib/hdsatelit/registru-incomplet')
		self.jurnale = {}

	def _cuZavor(self, functie):
		# Acelasi lacat POSIX folosit de opkg si de HdsPachete, eliberat
		# inainte de pornirea procesului opkg. Nu asteptam un gestionar extern.
		if os.name != 'posix':
			if self.radacina in ('', '/'):
				raise ValueError('lacatul opkg indisponibil')
			return functie()  # bancul PC Windows, exclusiv radacini sintetice
		import fcntl
		cale = P._cale(self.radacina, self.conf.lock_file)
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		fd = os.open(cale, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
		try:
			if not stat.S_ISREG(os.fstat(fd).st_mode):
				raise ValueError('lacat opkg invalid')
			fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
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
		return bool(re.search(rb'(?m)^Status:[^\r\n]*[ \t]half-installed[ \t]*\r?$', strofa))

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
				self._revino(nume, date)
				# Copia precedenta este inchisa numai dupa revenirea verificata.
				os.unlink(cale)
				self.jurnale.pop(nume)
			raw = self._citeste(self.status)
			strofa, rest = self._strofe(raw, nume)
			if not self._incomplet(strofa) or not self._faraInfo(nume):
				continue
			settings = P._cale(self.radacina, '/etc/enigma2/settings')
			date = {'nume': nume, 'strofa': strofa.hex(), 'setari': self._citeste(settings).hex() if os.path.exists(settings) else None,
				'setari_mod': stat.S_IMODE(os.stat(settings).st_mode) if os.path.exists(settings) else 0o600}
			self._salveaza(nume, date)  # copia atomica precede orice schimbare a statusului
			if not self._faraInfo(nume):
				raise ValueError('inventar aparut concurent')
			self._atomic(self.status, rest, raw)
			self.plan['inventar'] = True
			# Dupa detasare este prima instalare, inclusiv pentru tema.
			for k in ('argumente', 'verifica'):
				if self.plan.get(k):
					self.plan[k] = [a for a in self.plan[k] if a != '--force-reinstall']

	def _setari(self, date):
		if date['setari'] is None:
			return
		cale = P._cale(self.radacina, '/etc/enigma2/settings')
		original = bytes.fromhex(date['setari'])
		if not os.path.lexists(cale):
			# Publicare exclusiva: o preferinta salvata concurent nu se suprascrie.
			fd, tmp = tempfile.mkstemp(prefix='.hds-setari-', dir=os.path.dirname(cale))
			try:
				with os.fdopen(fd, 'wb') as f:
					f.write(original); f.flush(); os.fsync(f.fileno())
				os.chmod(tmp, date.get('setari_mod', 0o600))
				os.link(tmp, cale)
			finally:
				os.unlink(tmp)
		if self._citeste(cale) != original:
			raise ValueError('setari schimbate, copia pastrata')

	def _revino(self, nume, date):
		self._setari(date)
		raw = self._citeste(self.status)
		strofa, rest = self._strofe(raw, nume)
		if strofa and not self._incomplet(strofa):
			# O instalare completa ulterioara nu se retrogradeaza.
			if not _inventarPachet(self.radacina, self.conf, nume):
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
		for nume, date in list(self.jurnale.items()):
			self._setari(date)
			plan = dict(self.plan, inventar=True, tinte=[t for t in self.plan.get('tinte') or [] if t['nume'] == nume])
			rez, rele = rezultatePachete(plan, self.radacina)
			if cod == 0 and not oprit and rez and not rele:
				bune.add(nume)
			else:
				self._revino(nume, date)
			os.unlink(os.path.join(self.dosar, nume + '.json'))
			self.jurnale.pop(nume)
		return bune


class ManifesteInstalate(RecuperareRegistru):
	"""Migrarea listelor vechi sub lacatul opkg, cu copie durabila si revenire.

	Un lacat al copiei ramane luat intre pregatire si sfarsitul procesului opkg;
	alt lucrator HDS nu poate interpreta operatia activa drept una intrerupta.
	Lacatul nativ opkg se elibereaza inainte de lansarea procesului fiu.
	"""
	def __init__(self, radacina):
		self.radacina = radacina
		self.conf = P.citeste_configurarea(radacina)
		# Valorile implicite sunt aceleasi cu ale cititorului opkg.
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
		# O_NOFOLLOW si fstat verifica si schimbarea finala intre lstat/open.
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

	def _revinoListe(self, terminat=False):
		# Nu suprascriem un inventar nou produs de opkg sau de alta operatie.
		for n, date in self.liste.items():
			cale = self._lista(n)
			vechi, nou = bytes.fromhex(date['vechi']), bytes.fromhex(date['nou'])
			if hashlib.sha256(vechi).hexdigest() != date['suma'] or hashlib.sha256(nou).hexdigest() != date['suma_noua']:
				raise ValueError('copie inventar corupta')
			if not os.path.lexists(cale):
				if terminat:
					continue  # opkg a sters pachetul
				raise ValueError('lista lipsa la reluare; copia pastrata')
			acum = self._citeste(cale)
			if acum == nou:
				self._atomic(cale, vechi, nou)
			elif acum != vechi and not terminat:
				raise ValueError('lista schimbata; copia pastrata')

	def pregateste(self):
		self._ia()
		try:
			return self._cuZavor(self._pregatesteListe)
		except BaseException:
			self._lasa()
			raise

	def _pregatesteListe(self):
		if os.path.lexists(self.copie):
			self.liste = json.loads(self._citeste(self.copie).decode('utf-8'))
			if not isinstance(self.liste, dict):
				raise ValueError('copie inventar invalida')
			self._revinoListe()
			self._stergeCopia()
		self.liste = P.pregatire_manifeste(self.radacina, self.conf)
		if not self.liste:
			self._lasa()  # nu exista inventare modificate de protejat intre etape
			return True
		# Copia precede TOATE scrierile. Revalidarea precede prima schimbare.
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
			for n, date in self.liste.items():
				cale = self._lista(n)
				self._atomic(cale, bytes.fromhex(date['nou']), bytes.fromhex(date['vechi']))
			return True
		except BaseException:
			self._revinoListe()
			self._stergeCopia()
			raise

	def incheie(self, cod, oprit=False):
		try:
			def termina():
				self._sigur()
				if not self.liste:
					return
				if cod != 0 or oprit:
					self._revinoListe(terminat=True)
				self._stergeCopia()
				self.liste = {}
			self._cuZavor(termina)
		finally:
			self._lasa()


class Lucrare(object):
	"""Un plan (planInstalare, planActualizare, planStergere, planFisier) de la pornirea opkg pana la rezultat.
	Ascultatorii primesc ('jurnal', fel, text) la fiecare rand nou din jurnalul scurt si ('gata', cod) la sfarsit."""

	TITLURI_LUCRU = {'instaleaza': N_('Se instalează %s'), 'actualizeaza': N_('Se actualizează %s'),
		'sterge': N_('Se șterge %s'), 'fisier': N_('Se instalează %s')}

	def __init__(self, plan, ipkg=None, program=None, plugins=None, din_web=False):
		self.plan = plan
		self.program = program or opkgProgram
		self.plugins = plugins
		self.din_web = din_web
		self.faza = 'confirmare'         # 'lucru', apoi 'gata'
		self.linii = []
		self.jurnal = []                 # [(fel, text)], cel mult 40
		self.pas = ''
		self.schimbat = False
		self.oprit = False
		self.intrebatOprire = False
		self.ultimaLinie = time.time()
		self.pornita = 0
		self.cod = None
		self.rezultat = None
		self._ascultatori = []
		self.ipkg = ipkg if ipkg is not None else IpkgComponent()
		self.ipkg.addCallback(self._eveniment)
		self.radacina = '/'              # pentru starea pachetelor de la sfarsit (probele de pe PC dau alta)
		self.etapa = None                # 'verificare' (numai descarcarea, 0.6.8), 'liste' (opkg update inaintea unui fisier) sau 'biblioteci' (0.7.8), apoi 'instalare'
		self._inainte = {}
		self._ceas = None
		# pachetele ramase neconfigurate dinainte de lucrare (None = nu se stie): numai ele pot fi motivul unui cod opkg
		# nenul la o lucrare cu toate tintele facute
		self.neconfigurateInainte = None
		self._provenienta = None
		self._opkgPornit = None
		self._pregatire = False
		self._finalizare = False
		self._publicare = False         # EJL0412A: rezultatul final asteapta randul de sfarsit pe disc
		self._eroareSiguranta = False
		# CAL/CLB: fisierele calibrarii puse pe stick si acoperite de alt pachet (steag propriu; regula INS2 ramane)
		self._eroareCalibrare = False
		# STK0512A: postinst-urile pachetelor de pe stick, cazute inaintea legaturilor, terminate dupa ele (opkg configure)
		self._stickReparat = False
		self._stickInainte = None        # pachetele de pe stick inainte de opkg (None = nu se stie)
		self._stickInAfara = []          # (pachet, cale) aduse acum pe stick, cu fisiere in afara /usr si /etc
		self._configurate = set()
		self._listeReluate = False      # ASF0312A: lista descarcata din nou dupa un 404 (o singura data)
		self._listeMotiv = None         # 'vechi' (inainte de lucru) sau '404' (dupa un .ipk lipsa)
		self._listeInainte = None       # (cod, linii) ale incercarii cazute, pentru mesajul de la sfarsit
		self._notaListe = None         # nota de la sfarsit; '' = fara nota
		self._listeProaspete = False    # lista abia descarcata inainte de lucru: un 404 nu se mai reia
		self._ipaudioAsteapta = False
		self._ipaudioPredat = False
		self._ipaudioTranzactie = None
		self._ipaudioEroare = ''
		self._ipaudioVerificata = False
		self._surseExtensii = None
		self._surseEroare = ''
		self._mizouIntegritate = None
		self._mizouEroare = ''
		self._mizouVerificata = False
		self._registru = None
		self._registruPregatit = False
		self._registruAsteapta = False
		self._registruEroare = ''
		self._registruIncheiat = False
		self._manifeste = None
		self._manifesteAsteapta = False
		self._manifesteIncheiere = False
		self._manifesteEroare = ''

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
		self.plan.setdefault('titluri', {})
		if self.plan.get('ipaudio'):
			from Components import HdsIPAudio
			self._ipaudioAsteapta = True
			self._scrie('pas', _t('Descarc pachetul oficial IPAudioPro...'))
			self._peFir(lambda: HdsIPAudio.descarca(self.plan['ipaudio'], oprit=lambda: self.oprit),
				self._ipaudioPregatit)
			return
		if self._dinFeed() and listeVechiDe(self.radacina):
			self._improspateazaListele('vechi')
			return
		self._pornesteLucrul()

	def _pornesteLucrul(self):
		"""Pasii de dupa pornire (si de dupa lista descarcata din nou): verificarea, bibliotecile fisierului, instalarea."""
		if not self._registruPregatit:
			self._registruAsteapta = True
			def pregateste():
				self._registru = RecuperareRegistru(self.radacina, self.plan)
				self._registru.pregateste()
				return True
			def pregatit(rez):
				self._registruAsteapta = False
				self._registruPregatit = True
				if rez is not True or self.oprit:
					self._registruEroare = _t('Registrul extensiei nu a putut fi recuperat. Copia și setările tale sunt păstrate.')
					self._gata(-1)
				else:
					self._pornesteLucrul()
			self._peFir(pregateste, pregatit)
			return
		if self.plan.get('verifica'):
			# 0.6.8: intai numai descarcarea (opkg --download-only), apoi pachetele din cache se citesc pentru Python 2
			self.etapa = 'verificare'
			self._inainte = self._dinCache()
			self._scrie('pas', _t(TEXT_VERIFICARE))
			scrieJurnal('---- verificare %s' % ' '.join(self.plan.get('verifica')))
			self.ipkg.runCmd(self.plan.get('verifica'))
			return
		if self.plan.get('fel') == 'fisier' and self.plan.get('cale_fisier'):
			# 0.7.8: bibliotecile din feedul nostru cerute de programele din fisier (citite pe fir) se pun intai, intr-o rulare
			# opkg separata (biblioteciPentruFisier); un preinst care cauta OpenSSL 1.x nu mai cade
			self._scrie('pas', _t(TEXT_VERIFICARE))
			cale = self.plan.get('cale_fisier')
			if listeLipsesc(self.radacina, secunde=LISTE_PROASPETE_S if self.plan.get('dependinte_fisier') else None):
				# TDN2011 (TODO 20.11 18:20, tfrc, tema Aglare 7.3): cu listele opkg goale sau vechi dependintele fisierului nu se
				# gasesc si opkg cere --force-depends; intai se pun la zi listele, apoi se pleaca mai departe ca pana acum
				self.etapa = 'liste'
				pastreazaListeleHds()
				scrieJurnal('---- opkg update (listele de pachete lipsesc sau sunt vechi, dependintele fisierului se cauta in ele)', True)
				self.ipkg.startCmd(IpkgComponent.CMD_UPDATE)
				return
			self._peFir(lambda: biblioteciPentruFisier(cale), self._biblioteciCitite)
			return
		self._temaSiInstalarea()

	# ------------------------------------------------------------ lista extensiilor descarcata din nou (ASF0312A)

	def _dinFeed(self):
		# numai planurile facute de planInstalare / planActualizare din catalog (nu driverele, modulele, ghidul TV sau
		# IPAudio, scrise de mana, cu alte argumente)
		return self.plan.get('din_catalog') is True and self.plan.get('fel') in ('instaleaza', 'actualizeaza') and \
			bool(self.plan.get('pachete')) and not self.plan.get('ipaudio') and not self.plan.get('cale_fisier')

	def _improspateazaListele(self, motiv, cod=None):
		"""opkg update (listele HD Satelit pazite ca la orice descarcare), apoi planul refacut din lista noua"""
		self._listeMotiv = motiv
		if motiv == '404':
			self._listeReluate = True
			self._listeInainte = (cod, list(self.linii))
		self._scrie('pas', _t(TEXT_LISTE_VECHI if motiv == 'vechi' else TEXT_LISTE_404))
		self.etapa = 'liste_feed'
		self.linii = []
		pastreazaListeleHds()
		scrieJurnal('---- opkg update (%s)' % ('lista mai veche de %d s' % LISTE_PROASPETE_S if motiv == 'vechi' else
			'pachetul din lista nu era pe server; o singura reluare'), True)
		self.ipkg.startCmd(IpkgComponent.CMD_UPDATE)

	def _reiaDupaListe(self, cod):
		"""True cand incercarea cazuta are un .ipk lipsa pe server si inca n-am reluat: lista se descarca din nou"""
		if cod == 0 or self.oprit or self._listeReluate or self._listeProaspete or not self._dinFeed() or \
				not pachetLipsaPeServer(self.linii):
			return False
		scrieJurnal('---- cod %s: pachetul din lista nu e pe server' % cod, True)
		self._improspateazaListele('404', cod)
		return True

	def _planNou(self, catalog):
		"""(plan, eroare) refacut din listele de pe disc (aceleasi pachete, tintele cu versiunile de acum): eroarea e a
		planurilor (de pilda extensia cere acum o imagine mai noua, EroareImagine); (None, None) cand un pachet lipseste
		din liste sau nu mai e nimic de facut"""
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
			# si cand opkg update iese cu cod nenul (o singura sursa cazuta): planul se reface din listele de pe disc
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
			# oprita de om cat se citea catalogul pe fir (stop() nu mai are ce opri)
			self._gata(-1)
			return
		if self._listeMotiv == 'vechi' and cod == 0:
			self._listeProaspete = True
		if eroare is not None:
			# lista noua schimba planul intr-unul care nu se face aici (extensia cere o imagine mai noua): nimic prin opkg,
			# nici planul vechi (ar trage pachetele imaginii pe bucati)
			self._oprireFaraOpkg(eroare[0])
			return
		if plan is not None and self.plan.get('calibrare_loc'):
			vechi, nou = self.plan['calibrare_loc'], plan.get('calibrare_loc', {})
			if any(vechi.get(k) != nou.get(k) for k in ('unde', 'punct', 'identitate')):
				self._oprireFaraOpkg(_t('Locul instalării s-a schimbat. Apasă din nou pe instalarea semnalelor de calibrare.'))
				return
		if plan is not None and (self.plan.get('loc_stick') or plan.get('loc_stick')):
			# STK0512A: lista noua a ales alt loc (stick in loc de memoria interna, alt stick): nu ce a confirmat omul
			if not _stickAplicatii().locLaFel(self.plan.get('loc_stick'), plan.get('loc_stick')):
				self._oprireFaraOpkg(_t('Locul instalării s-a schimbat. Instalează din nou.'))
				return
		alte_argumente = plan is not None and plan.get('argumente') != self.plan.get('argumente')
		if alte_argumente:
			# alta comanda decat cea confirmata de om (alta destinatie, alte optiuni): planul vechi ramane
			scrieJurnal('planul din lista noua are alte argumente (%s), ramane cel confirmat' % ' '.join(plan.get('argumente') or ()),
				True)
			plan = None
		la_fel = plan is not None and self._versiuniTinte(plan) == self._versiuniTinte(self.plan)
		if self._listeMotiv == '404' and (plan is None or la_fel):
			# lista nu s-a descarcat, pachetul nu mai e in ea sau are aceeasi versiune (ar cadea iar): rezultatul incercarii
			# cazute, cu motivul ei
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
		"""lucrarea se incheie fara opkg, cu `text` ca motiv (ca refuzurile verificarii)"""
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
				self._temaSiInstalarea()
		self._peFir(pregateste, pregatit)

	def _temaSiInstalarea(self):
		if self.plan.get('teme') and self.plan.get('cale_fisier'):
			# o tema dintr-un fisier: fisierele imaginii pe care le suprascrie se copiaza intai (pe un fir: un .ipk de
			# tema are zeci de MB dezarhivati), apoi instalarea
			self._scrie('pas', _t(TEXT_VERIFICARE))
			cale, radacina = self.plan.get('cale_fisier'), self.radacina
			self._peFir(lambda: TS.pastreazaDinIpk(cale, radacina), lambda _r: self._instaleaza())
			return
		self._instaleaza()

	def _dupaJurnal(self, linie, publica, sincron=True):
		"""EJL0412A: randul de sfarsit (---- cod ...) intai pe disc, apoi starea 'gata', rezultatul si ascultatorii
		(televizorul, pagina web). Inainte, ascultatorii aflau ca s-a terminat cand randul era numai pus in coada
		scriitorului de fundal, deci hds-extensii.log citit atunci (Jurnalele sistemului, raportul, proba web) nu-l avea.
		Asteptarea scriitorului ruleaza pe un fir (_peFir), nu pe firul enigma2, cel mult ASTEPTARE_JURNAL_S: un disc
		blocat nu tine lucrarea, rezultatul se publica oricum."""
		if self._registru is not None and not self._registruIncheiat:
			# Si refuzurile Python/ABI de dupa download-only ocolesc _gata.
			# Revenirea precede publicarea rezultatului lor.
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
			return scriitor.asteapta(ASTEPTARE_JURNAL_S) if scriitor is not None else True

		def dupa(_scris):
			if self.faza != 'gata':       # o singura publicare, si daca ceasul mai bate o data
				publica()
		self._peFir(asteapta, dupa)

	def _peFir(self, lucru, apoi):
		"""lucru() pe un fir separat, apoi apoi(rezultat) pe firul enigma2 (un eTimer culege rezultatul, ca la
		verificare); pe PC, pe loc"""
		stare = {'gata': False, 'rez': None}

		def fir():
			try:
				stare['rez'] = lucru()
			except Exception as e:
				_jurnal('lucrul pe fir: %s' % e)
			stare['gata'] = True
		try:
			from enigma import eTimer
		except ImportError:          # probele de pe PC: pe loc
			fir()
			apoi(stare['rez'])
			return
		self._ceas = eTimer()

		def uitaTe():
			if stare['gata']:
				self._ceas.stop()
				apoi(stare['rez'])
		self._ceas.callback.append(uitaTe)
		P._fire.start_new_thread(fir, ())
		self._ceas.start(150, False)

	# ------------------------------------------------------------ bibliotecile unui fisier .ipk, puse intai (0.7.8)

	def _biblioteciCitite(self, rez):
		"""rezultatul lui biblioteciPentruFisier, pe firul enigma2: pachetele din feed intr-o rulare opkg separata, apoi fisierul;
		fara nimic de pus, fisierul ca pana acum"""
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
		"""sfarsitul lui opkg update de dinaintea unui fisier: listele HD Satelit nesemnate se pazesc ca la orice descarcare, apoi
		se continua cu bibliotecile fisierului (si cand descarcarea a cazut: fisierul se instaleaza ca pana acum)"""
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
		"""sfarsitul rularii cu bibliotecile: fisierul se instaleaza si cand ea a cazut (ca pana acum); randurile ei si semnul
		schimbarii nu se socotesc la rezultatul fisierului"""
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
		inceputPregatire = time.monotonic()
		scrieJurnal('---- %s %s' % (self.plan.get('fel'), ' '.join(self.plan.get('argumente') or ())), True)
		self._pregatire = True

		def pregateste():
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
				# STK0512A: acelasi stick ca la confirmare, inca bun si cu loc; abia acum se leaga (destinatia opkg)
				try:
					eroare = _stickAplicatii().pregatestePachete(self.plan['loc_stick'], self.radacina)
				except Exception as e:
					scrieJurnal('stickul inainte de opkg: %s' % type(e).__name__, True)
					eroare = _t('Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.')
				if eroare:
					return eroare
				scrieJurnal('instalare pe stick: %s' % self.plan['loc_stick'].get('punct'), True)
			if any(t.get('destinatie') == 'hdsstick' for t in self.plan.get('tinte') or []):
				# STK0612A: orice opkg spre stick (instalare, actualizare, stergere, calibrare) numai cu stickul montat,
				# legatura stabila legatura si destinatia opkg pe calea reala a stickului; altfel opkg ar scrie in memoria
				# interna (garda de loc)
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
			except Exception:
				_jurnal('scripturile pachetelor nu au putut fi pregatite')
			self._provenienta = None
			if self.plan.get('fel') == 'sterge':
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
				# STK0612A: si actualizarea / stergerea de pe stick se opresc fara opkg cand garda stickului nu trece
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
		"""Aceeasi pregatire pentru feed, IPK local, biblioteci si stergere/autoremove."""
		self._manifesteAsteapta = True
		def pregateste():
			self._manifeste = ManifesteInstalate(self.radacina)
			return self._manifeste.pregateste()
		def porneste(bun):
			self._manifesteAsteapta = False
			if bun is not True or self.oprit:
				if bun is not True:
					self._manifeste = None  # pregateste a eliberat lacatul; copia ramane la conflict
				self._manifesteEroare = _t('Listele instalate nu au putut fi pregătite. Operația a fost oprită. Copiile existente sunt păstrate pentru reluare.')
				self._gata(-1)
				return
			try:
				self.ipkg.runCmd(argumente)
			except Exception:
				self._gata(-1)
		self._peFir(pregateste, porneste)

	# ------------------------------------------------------------ verificarea pentru Python 2 (0.6.8)

	def _dinCache(self):
		"""{cale: mtime} ale fisierelor .ipk din cache-ul opkg (acolo le lasa --download-only, in RAM pe receptor;
		numele lor: <semn>_<fisierul din feed>)"""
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
		"""pachetele planului din cache: cele numite in randurile "Downloading ..." ale lui opkg, cele cu numele din
		listele surselor (Filename, si cand erau deja in cache) si cele noi sau schimbate de la pornire (dependintele;
		un pachet ramas de altadata, care nu e al planului, nu se socoteste)"""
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
			# descarcarea n-a mers (retea, sursa): nimic instalat, motivul din randurile opkg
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
			# 0.7.5 (CTU): si dependintele descarcate (un python3-attrs strain cerut de plugin), tot pe firul acesta
			stare['pornire'] = [(c, refuzPornire(c, radacina)) for c in noi]
			if teme:
				# o tema: fisierele imaginii pe care le suprascrie, copiate inainte de instalare (HdsTemeSuprascrise)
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
		except ImportError:          # probele de pe PC: pe loc
			lucru()
			self._verificate(stare['rez'], stare.get('pornire'))
			return
		# citirea pe un fir separat; rezultatul il culege un eTimer pe firul enigma2 (tragere, ca in HdsLocInregistrari)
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
		"""un pachet descarcat ar inlocui pachetele Python de care porneste interfata: nu se instaleaza nimic, cache-ul golit"""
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
		"""un pachet descarcat are module .so numai pentru alt Python 3: nu se instaleaza nimic, cache-ul golit"""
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
		"""un pachet descarcat e numai pentru Python 2: nu se instaleaza nimic; textele, inlocuitorul, cache-ul golit"""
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
			if eveniment == IpkgComponent.EVENT_CONFIGURING and P.nume_valid(parametru or ''):
				self._configurate.add(parametru)
		elif eveniment == IpkgComponent.EVENT_MODIFIED:
			# un fisier de configurare schimbat de utilizator: il pastram pe al lui (raspunsul N al opkg)
			self._scrie('pas', _t('Se păstrează setările tale din %s') % P._curat(str(parametru), 80))
			self.ipkg.write('N')
		elif eveniment == IpkgComponent.EVENT_DONE:
			if self._manifesteAsteapta:
				return
			if self._manifeste is not None:
				self._manifesteAsteapta = True
				self._manifesteIncheiere = True
				def termina():
					self._manifeste.incheie(parametru, self.oprit)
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
			if self.etapa == 'verificare':
				self._dupaDescarcare(parametru)
			elif self.etapa == 'biblioteci':
				self._dupaBiblioteci(parametru)
			elif self.etapa == 'liste':
				self._dupaListe(parametru)
			elif self.etapa == 'liste_feed':
				self._dupaListeFeed(parametru)
			elif not self._reiaDupaListe(parametru):
				self._gata(parametru)

	def secundeFaraRaspuns(self):
		return max(0, int(time.time() - self.ultimaLinie)) if self.faza == 'lucru' else 0

	def poateOpri(self):
		"""opkg nu se opreste la jumatatea unei instalari (starea pachetelor ar ramane amestecata); doar daca nu mai
		scrie nimic de un minut (retea blocata)"""
		return self.faza == 'lucru' and not self._manifesteIncheiere and (not self._pregatire or self.plan.get('ipaudio') or _mizouCerut(self.plan)) and not self._finalizare and (
			time.time() - self.ultimaLinie > FARA_RASPUNS_S)

	def opreste(self):
		"""Opreste opkg (numai dupa un minut fara raspuns). Intai randul din jurnal, apoi oprirea: stop() anunta acum
		sfarsitul (EVENT_DONE), deci lucrarea trece in 'gata'."""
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
			# Leaga revenirea de predarea lucratorului; stop() fara proces ar finaliza inaintea copiei.
			return True
		self.ipkg.stop()
		return True

	def cerereOprire(self):
		"""EXIT pe televizor in timpul lucrului: 'asteapta' (inca raspunde), 'intreaba' (prima apasare dupa un minut
		fara raspuns) sau 'oprit' (a doua)"""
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
			if self._manifeste is not None:
				try:
					self._manifeste.incheie(-1, True)
				except Exception:
					self._manifesteEroare = _t('Listele instalate nu au putut fi pregătite. Operația a fost oprită. Copiile existente sunt păstrate pentru reluare.')
				finally:
					self._manifeste = None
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
					# INS2: rezultatul il da opkg; greseala verificarii stickului ramane numai in jurnal
					scrieJurnal('Calibrare: verificarea stickului: %s' % type(e).__name__, True)
			pe_stick = self.plan.get('fel') != 'sterge' and not self.plan.get('calibrare_loc') and (
				self.plan.get('loc_stick') or any(t.get('destinatie') == 'hdsstick' for t in self.plan.get('tinte') or []))
			if pe_stick:
				# STK0512A: legaturile din /usr si /etc spre stick, ldconfig, apoi postinst-urile cazute fiindca au rulat
				# inaintea legaturilor (opkg configure); si cand opkg a iesit cu eroare (postinst-ul cazut da cod 1)
				try:
					S = _stickAplicatii()
					if S.gasesteStick(self.radacina):
						r = S.dupaPachete(self.radacina)
						self._stickReparat = bool(r['configurate']) and not r['nereusite']
						if self._stickInainte is not None:
							# fisierele unui pachet adus acum in afara /usr si /etc nu se leaga (/lib, /sbin: pornesc
							# inainte de stick): pachetul nu merge de pe stick, iar lucrarea nu se raporteaza reusita
							noi = set(S.instalate(self.radacina)) - self._stickInainte
							self._stickInAfara = [x for x in r['in_afara'] if x[0] in noi]
						scrieJurnal('stick: %d legaturi noi, configurate %s, nereusite %s, conflicte %s, fara legatura %s' % (
							len(r['puse']), ','.join(r['configurate']) or '-', ','.join(r['nereusite']) or '-',
							','.join(r['conflicte'][:5]) or '-', ','.join('%s:%s' % x for x in r['in_afara'][:5]) or '-'), True)
				except Exception as e:
					scrieJurnal('stick dupa opkg: %s' % type(e).__name__, True)
			# IPAudioPro (plan['ipaudio']): pachetul autorului ramane neschimbat dupa opkg, fara nicio corectura pe fisierele lui
			# (QPP0512A 05.12.2026; licenta lui si regula: pluginurile altora nu le modificam)
			if self.schimbat or cod == 0:
				if self.plan.get('fel') != 'sterge' and not self.plan.get('ipaudio') and not _mizouCerut(self.plan):
					try:
						_vecin('HdsPregatireExtensii').dupaInstalare(self.radacina, self.plan.get('pachete') or [])
					except Exception as eroare:
						scrieJurnal('pregatire extensii: %s' % type(eroare).__name__)
				# Restaurarea precede reincarcarea pluginurilor si nu citeste listele opkg pe UI.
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
				# INS2 (Regula 0): numai in jurnal; rezultatul il dau opkg si starea pachetelor
				scrieJurnal('configurarile dupa opkg: %s' % e, True)
			# Si dupa opkg esuat/oprit, originalul pregatit poate lipsi de pe disc.
			# Numai manifestul exact permite restaurarea, fara schimbarea codului opkg.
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
			bune, rele = rezultatePachete(self.plan, self.radacina)
			scrieJurnal('rezultate pachete %.1f s' % (time.monotonic() - pas))
			if self.plan.get('fel') == 'sterge' and bune:
				# AS540: semnul navigatorului scos, si cand postrm-ul lui a cazut (receptoarele cu 0.7.0-r50..r52)
				try:
					semnate = semneazaScoase(bune, self.radacina)
					if semnate:
						scrieJurnal('scos de om, nu se mai pune singur la loc: %s' % ', '.join(semnate), True)
				except Exception as e:
					scrieJurnal('semnul pachetului scos: %s' % e, True)
			try:
				acum = P.pachete_neconfigurate(self.radacina)
			except Exception:
				acum = None
			ajunse = [t['nume'] for t in bune if t.get('ajunsa_pe_stick')]
			if ajunse:
				# STK0612A: cerute in memoria interna, puse de opkg pe stick: legaturile, opkg configure, apoi cele care nu
				# merg de pe stick (modulele de acces, limbile, driverele) trec in memoria interna, cand incap
				try:
					S = _stickAplicatii()
					r = S.dupaPachete(self.radacina)
					m = S.mutaInterne(self.radacina)
					scrieJurnal('opkg a pus pe stick, nu in memoria interna: %s; legaturi noi %d; mutate in memoria interna: %s; '
						'ramase pe stick: %s' % (', '.join(ajunse), len(r['puse']), ', '.join(m.get('mutate') or []) or '-',
						', '.join('%s (%s)' % x for x in sorted((m.get('ramase') or {}).items())) or m.get('oprit') or '-'), True)
				except Exception as e:
					scrieJurnal('tinte ajunse pe stick: %s' % type(e).__name__, True)
			scrieJurnal('verificare dupa opkg %.1f s' % (time.monotonic() - inceput))
			return bune, rele, acum

		self._peFir(verifica, lambda rez: self._gataVerificata(cod, rez))

	def _gataVerificata(self, cod, verificare):
		if self._publicare or self.faza == 'gata':
			return                       # EJL0412A: o chemare tarzie nu reface rezultatul publicat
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
		ales = 0
		trebuieRepornire = False
		if self.schimbat or cod == 0:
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
			# Copia restaurata poate avea aceeasi versiune in status; nu este instalarea ceruta acum.
			bune, rele = [], tinte
		if _mizouCerut(self.plan) and (not self._mizouVerificata or self._mizouEroare or self.oprit):
			bune = [t for t in bune if t.get('nume') != MIZOU_PACHET]
			rele = [t for t in rele if t.get('nume') != MIZOU_PACHET] + [t for t in tinte if t.get('nume') == MIZOU_PACHET]
		# reusita: codul 0, sau toate tintele facute si numai pachete neconfigurate de dinainte (opkg iese cu 255 si cand
		# cade numai configurarea altui pachet din receptor, ramas asa de la o instalare de dinainte: atunci lucrarea
		# ceruta s-a facut). Un pachet ramas neconfigurat acum, care nu era asa inainte (o dependinta adusa de lucrare),
		# e o greseala a lucrarii.
		tinteFacute = bool(bune) and len(bune) == len(tinte) and not rele
		reusit = cod == 0 and (not tinte or tinteFacute) and not self.oprit
		if cod == 255 and tinteFacute and self.schimbat and not self.oprit and self.neconfigurateInainte is not None and (
				numaiEroriVechi(self.linii, self.neconfigurateInainte)):
			if acum is not None:
				noi = [n for n in acum if n not in self.neconfigurateInainte]
				reusit = bool(self.neconfigurateInainte) and not noi
				scrieJurnal(('opkg a iesit cu %s, dar toate pachetele cerute s-au facut: lucrarea e reusita; pachete '
					'neconfigurate in receptor (de dinainte): %s' % (cod, ', '.join(acum) or 'niciunul')) if reusit else
					'pachete ramase neconfigurate dupa lucrare (nu erau inainte): %s' % ', '.join(noi), True)
		if not reusit and self._stickReparat and tinteFacute and not self.oprit:
			# STK0512A: opkg a iesit cu eroare numai din postinst-urile rulate inaintea legaturilor de pe stick; dupa
			# legaturi, opkg configure le-a terminat si toate pachetele cerute sunt instalate (baza opkg a stickului)
			reusit = True
			scrieJurnal('opkg a iesit cu %s din scripturile rulate inaintea legaturilor de pe stick; dupa opkg configure '
				'toate pachetele cerute sunt instalate: lucrarea e reusita' % cod, True)
		postrmAcoperit = False
		if not reusit and fel == 'sterge' and cod != 0 and tinteFacute and self.schimbat and not self.oprit:
			# AS540: hds-navigator 0.7.0-r50..r52 iese cu 255 numai din postrm (install lipsa pe receptor), dupa ce opkg l-a
			# sters; semnul pe care il scria postrm-ul l-a pus semneazaScoase, deci stergerea ceruta s-a facut
			acoperite = [t['nume'] for t in bune if t['nume'] == _politicaPluginuri().NAVIGATOR]
			if numaiPostrmAcoperit(self.linii, acoperite):
				reusit = postrmAcoperit = True
				scrieJurnal('opkg a iesit cu %s numai din postrm-ul pachetului sters (%s); semnul l-a pus imaginea: lucrarea '
					'e reusita' % (cod, ', '.join(acoperite)), True)
		reusit = reusit and not self._eroareSiguranta and not self._eroareCalibrare
		reusit = reusit and not self._surseEroare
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
		if tinte and (cod == 0 or self.schimbat):
			# ce s-a facut si ce nu, pachet cu pachet, cu versiunea (0.6.6)
			facut = {'instaleaza': N_('Instalat: %s'), 'actualizeaza': N_('Actualizat: %s'), 'sterge': N_('Șters: %s')}
			nefacut = {'instaleaza': N_('Nu s-a instalat: %s'), 'actualizeaza': N_('Nu s-a actualizat: %s'),
				'sterge': N_('Nu s-a șters: %s')}
			for t in bune:
				self._scrie('bun', _t(facut.get(fel, '%s')) % numeCuVersiune(t['titlu'], t['de'] if fel == 'sterge' else t['la']))
			for t in rele:
				self._scrie('eroare', _t(nefacut.get(fel, '%s')) % numeCuVersiune(t['titlu'], t['de'] if fel == 'sterge' else t['la']))
		if reusit:
			if fel in ('instaleaza', 'fisier'):
				try:
					from Components.HdsPluginPolicy import clear
					clear([t['nume'] for t in bune], self.radacina)
				except Exception as error:
					scrieJurnal('optional plugin choices: %s' % error)
			if len(tinte) == 1 and bune:
				# cu numele si versiunea: "Gata. Alfa 2.26.09-11968 a fost instalat."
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
				# randul 816: codul 0, dar scriptul extensiei a scris o eroare (de pilda o pagina HTML in locul arhivei)
				self._scrie('eroare', _t('Scriptul extensiei a scris o eroare: %s') % eroareScript)
				scrieJurnal('codul %s, dar scriptul extensiei a scris o eroare: %s' % (cod, eroareScript), True)
			elif cod == 0:
				self._scrie('bun', _t('Terminat fără erori.'))
			elif cod == 255 and not postrmAcoperit:
				self._scrie('bun', _t('Lucrarea cerută a fost verificată. opkg a raportat 255; existau deja pachete neconfigurate.'))
			butoane = [N_('Închide')]
			if trebuieRepornire and fel != 'sterge':
				# extensia noua apare in lista (si porneste) abia dupa repornirea interfetei; ales Mai tarziu: un OK
				# apasat in timpul instalarii (ca sa vezi daca s-a terminat) nu reporneste interfata
				butoane = [N_('Repornește interfața'), N_('Mai târziu')]
				ales = 1
				stare = _t('Schimbările se văd după repornirea interfeței.') if fel == 'actualizeaza' else \
					_t('Extensia apare în listă după repornirea interfeței.')
				culoare = 'chihlimbar'
			elif self.plan.get('repornire'):
				butoane = [N_('Închide'), N_('Repornește interfața')]
				stare = _t('Unele schimbări se văd după repornirea interfeței.')
			elif fel == 'instaleaza' and any(t['acces'] for t in bune):
				# un modul de acces nou: nu porneste singur, se alege din ecranul modulelor
				stare = _t('Îl pornești din ecranul modulelor.')
			if eroareScript:
				stare = _t('Extensia e pusă, dar scriptul ei a scris o eroare: poate nu merge.')
				culoare = 'chihlimbar'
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
			stare, culoare = motiv, 'rau'
			butoane = [N_('Închide')]
		# 0.7.7 (UPD, TODO 16.11 00:10): programul imaginii s-a schimbat pe disc sub interfata (lucrarea a tras
		# enigma2-hdsatelit, sau l-a schimbat altcineva inainte): numai repornirea interfetei, pe televizor singura
		# (Screens/HdsExtensii.HdsExtensiiActiune), si dupa o lucrare cazuta (la pornire enigma2.sh termina ce a ramas)
		self.imagineSchimbata = (self.schimbat or cod == 0) and imagineSchimbata()
		if self.imagineSchimbata:
			butoane, ales = [N_('Repornește interfața')], 0
			stare, culoare = _t(TEXT_IMAGINE_SCHIMBATA), 'chihlimbar'
		rezultat = {'reusit': reusit, 'titlu': titlu, 'stare': stare, 'culoare': culoare, 'butoane': butoane,
			'ales': ales, 'repornire': 'Repornește interfața' in butoane, 'imagine_schimbata': self.imagineSchimbata,
			'cod_opkg': cod, 'cod_efectiv': 0 if reusit else (cod or -1)}
		if self.imagineSchimbata:
			# 0.7.8 (RIA): ca dupa Actualizare software, si cand lucrarea e pornita din pagina web sau fereastra s-a inchis:
			# repornirea singura cu numaratoarea pe televizor (sau intrebarea, pe Nu), in standby fara mesaj
			# (Components/HdsActualizari.reporneste_dupa_extensii); fereastra de pe televizor nu-si mai porneste ceasul ei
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
			# 0.7.4: fisierul instalat din /tmp nu mai tine RAM (de pe stick sau disc ramane)
			if reusit and fel == 'fisier' and stergeIpkDinTmp(self.plan.get('cale_fisier'), self.radacina):
				scrieJurnal('fisierul instalat sters din /tmp: %s' % posixpath.basename(self.plan.get('cale_fisier')))
			# pachetele descarcate de opkg nu mai trebuie (cache-ul e in RAM): sterse acum, nu la repornire (0.6.6)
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
				# 0.7.4: ce s-a instalat poate cere un port pe care il are alt serviciu (Components/HdsPorturi.py)
				try:
					from Components import HdsPorturi
					HdsPorturi.dupa_schimbare()
				except Exception:
					pass
		self._dupaJurnal(linie, publica)


def pornesteLucrarea(plan, plugins=None, din_web=True):
	"""Lucrarea unui plan, pornita acum (pagina web; ecranul porneste lucrarea lui dupa confirmarea de pe televizor)"""
	l = Lucrare(plan, plugins=plugins, din_web=din_web)
	l.porneste()
	return l


# ---------------------------------------------------------------- catalogul paginii web

def catalogVechi():
	_CATALOG['vechi'] = True


def _semn(catalog):
	"""ce s-a schimbat in fisierele opkg (configurarea, listele, starea pachetelor): numai stat, fara citire"""
	conf = catalog.configurare if catalog is not None else P.Configurare()
	parti = []
	for cale in ('/etc/opkg', conf.status_file, conf.lists_dir):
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
	"""Semnul fisierelor opkg ale catalogului (numai stat): se schimba dupa o instalare, o stergere, o sursa sau o lista
	noua, facute de pe televizor, din pagina web sau de alt program. Ecranul de pe televizor il tine minte la citire si
	se uita la el din cand in cand (Screens/HdsExtensii.py, _verificaSchimbari)."""
	return _semn(catalog)


# PLG1512A (15.12.2026; Eduard 11:29: lista de pluginuri in minute; Eduard 14.12 20:32: pornirea pregateste tot inainte de
# interfata): pe Zgemma H8.2H Plus prima deschidere a Extensiilor dupa pornire astepta ~27 s prima citire a catalogului
# („Se incarca lista de extensii...”), din 58 s cat a tinut pana la lista. Acum citirea porneste in etapa pornirii
# (Components/HdsEtapaPornire: „extensii_pornire”, apoi „extensii” la capat, care o asteapta), pe un fir, si catalogul
# se tine minte pentru ecran si pagina (publicaCatalog al lui FIR1512A, cand exista; altfel _CATALOG, ca pagina web).
# Prima deschidere il arata pe loc (HdsExtensii: catalogPublicat), apoi il verifica pe un fir, ca la a doua deschidere.
_PREGATIRE = {'pornit': False, 'gata': False, 'inceput': 0.0, 'durata': None, 'publicat': False}


def pregatesteCatalogul(incarca=None):
	"""PLG1512A: porneste o singura data citirea catalogului pe un fir (HdsPachete.incarca, numai fisiere) si il tine minte
	la sfarsit, numai daca fisierele opkg nu s-au schimbat cat a citit (acelasi semn inainte si dupa) si nicio comanda
	opkg n-a pornit intre timp (aceeasi generatie). Intoarce imediat; False cand era deja pornita."""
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
					# generatia citirii, ca la publicaCatalog: prima deschidere il ia numai daca n-a pornit nicio comanda opkg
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
	"""PLG1512A: etapa pornirii (firul principal, cand nimeni nu apasa taste) asteapta citirea pornita de
	pregatesteCatalogul cel mult `termen` secunde, dormind (firul de citire are tot procesorul); True cand e gata. Ce nu se
	termina pana atunci continua pe fir si se tine minte cand e gata."""
	sfarsit = time.time() + max(0.0, termen)
	while _PREGATIRE['pornit'] and not _PREGATIRE['gata'] and time.time() < sfarsit:
		time.sleep(0.02)
	return _PREGATIRE['gata']


def catalogLaZi():
	"""catalogul tinut minte daca e inca la zi, altfel None (pagina il citeste din nou cu incarcaCatalog, pe un fir)"""
	c = _CATALOG['catalog']
	if c is None or _CATALOG['vechi']:
		return None
	if _semn(c) != _CATALOG['semn']:
		return None
	return c


def incarcaCatalog(incarca=None):
	"""citeste catalogul (HdsPachete.incarca: numai fisiere, se poate pe un fir separat) si il tine minte"""
	_CATALOG['vechi'] = False
	generatie = P._generatie_strofe
	# catalogPublicat nu da catalogul vechi cat se citeste cel nou (generatia lui se pune odata cu el)
	_CATALOG['generatie'] = None
	c = (incarca or P.incarca)()
	_CATALOG['semn'] = _semn(c)
	_CATALOG['catalog'] = c
	_CATALOG['generatie'] = generatie
	return c


def publicaCatalog(catalog, semn, generatie):
	"""FIR1512A (15.12.2026): catalogul citit de ecranul Extensii pe un lucrator (semnul fisierelor neschimbat in timpul
	citirii) ramane tinut minte pentru pagina web (catalogLaZi) si pentru urmatoarea deschidere a ecranului
	(catalogPublicat). Nu, daca intre timp a pornit o comanda opkg (alta generatie). Se cheama de pe lucrator: numai
	atribuiri, fara disc."""
	if catalog is None or semn is None or generatie != P._generatie_strofe:
		return False
	_CATALOG.update(catalog=catalog, semn=semn, generatie=generatie, vechi=False)
	return True


def catalogPublicat():
	"""FIR1512A: (catalog, semn) tinute minte, fara nicio citire de disc (pentru firul interfetei), sau None cand nu e
	niciunul sau cand o lucrare opkg l-a facut vechi. Cine il arata ii verifica semnul pe un fir (HdsExtensii
	_pornesteSemnFir), iar cand fisierele s-au schimbat il citeste din nou tot pe fir."""
	c = _CATALOG['catalog']
	if c is None or _CATALOG['vechi'] or _CATALOG['semn'] is None:
		return None
	if _CATALOG.get('generatie') != P._generatie_strofe:
		return None
	return c, _CATALOG['semn']


def _pluginuri(n):
	"""un plugin, 2 pluginuri, 20 de pluginuri (starea unui feed din fila Surse), cu formele de plural ale limbii"""
	try:
		from Components.HdsImportSurse import ngettext
		return ngettext("%d plugin", "%d pluginuri", n) % n
	except ImportError:
		pass
	if n == 1:
		return _t("un plugin")
	return _t("%d pluginuri") % n


def _pachete_sursa(n):
	"""un pachet, 2 pachete, 20 pachete (lista surselor de extensii); in alta limba, formele ei de plural (ngettext
	din Components/HdsImportSurse.py, care fara traducere tine regula romaneasca)"""
	try:
		from Components.HdsImportSurse import ngettext
		return ngettext("%d pachet", "%d pachete", n) % n
	except ImportError:
		pass
	if n == 1:
		return _t("un pachet")
	return _t("%d pachete") % n
