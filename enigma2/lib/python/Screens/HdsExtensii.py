# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Extension manager HDSatelit (main menu > Extensions; Software > Extensions). Only in HDSatelit image.

A single screen, like a TV app store:
 - tabs at top (Left/Right): Installed (everything installed; OK opens plugins, like old PluginBrowser),
   Available (what can be taken from sources, on feeds and sections), Install from
   USB (.ipk from USB, disk or network) and Sources (HD Satelit feeds and External plugins, one row
   each, and user-added sources);
 - list (Up/Down, P+/P- by pages): icon, name, short description, source, version, size, badges;
 - details of chosen row, always on the right;
 - OK = main action (Open, Install, Update), red Delete or Update, green Feed sources, yellow Search by
   name, blue Filter (in Feed sources: green Add feed, blue Download list), INFO package source; EXIT one step back (exits search, then closes
   screen). Installation, deletion,
update: HdsExtensiiActiune (confirmation with source, version and size, then progress on the spot: a
moving sign and a short log). opkg starts only through Components/Ipkg.py (list of arguments, verified
names, no shell). Data: Components/HdsPachete.py, read directly from opkg files.
Appearance: skin (screens HdsExtensii and HdsExtensiiActiune, aliases HdsExtensii*, icons
from <hdsparameters> HdsExtensiiImage); row colors from skin colors, with reservation below."""
import os
import re
import time

from enigma import eListboxPythonMultiContent, eTimer, ePoint, eSize, gRGB, getDesktop, \
	RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_HALIGN_CENTER, RT_VALIGN_CENTER, BT_SCALE
try:
	from enigma import RT_VALIGN_TOP, RT_WRAP
except ImportError:  # tests on PC with an older fake enigma
	RT_VALIGN_TOP, RT_WRAP = 0, 0

from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from Components import HdsGrilaDerulare as GD
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap, HelpableActionMap
from Components.Button import Button
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Pixmap import Pixmap
from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaBlend
from Components.PluginComponent import plugins
from Components.Ipkg import IpkgComponent, opkgArguments, opkgProgram
from Components import HdsPachete as P
try:
	# common logic with web page /extensions: rows, plans, sources, list download, opkg work
	from Components import HdsExtensiiLucru as L
except ImportError:  # tests on PC: Components folder in sys.path
	import HdsExtensiiLucru as L
# downloading plugin source (0.6.6): module taken through HdsExtensiiLucru (same for web page)
S = L.S
try:
	from Components import HdsMeniuOrdine as O
except ImportError:
	import HdsMeniuOrdine as O
# DAL0912A: Installed tab as tiles (icon grid), after config.usage.hds_extensii_aspect setting
try:
	from Components import HdsExtensiiDale as DL, HdsAplicatii as A
except ImportError:
	import HdsExtensiiDale as DL
	import HdsAplicatii as A
try:
	from Components import HdsDale
except ImportError:
	import HdsDale
from Tools.Directories import resolveFilename, SCOPE_PLUGINS, SCOPE_SKIN_IMAGE

def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated at display time using _t."""
	return text


# same name as menu row (data/menu.xml, plugin_selection: msgid "Plugins", in Romanian "Extensii")
TITLU = N_('Plugins')
JURNAL_OPKG = L.JURNAL_OPKG
DESCARCARE_AUTOMATA = 3600          # list downloads itself at most once per hour, at screen opening
PAS_CAUTARE = 100                   # ms: how often screen checks if it finished searching .ipk files (in background)
PAS_SCHIMBARI = 2000                # ms: how often screen checks if opkg files changed (web page)
PAS_SEMN_FIR = 50                   # ms: how often screen checks if thread took opkg file sign (0.7.6)
FIR_SEMN = True                     # opkg file sign on a thread (0.7.6, FRY); False only in tests: on the spot
_primaCitireCatalog = None


def _amprentaCatalog(c):
	"""FIR1512A: what is seen from catalog (shown packages, versions, texts, sources) and what plans use
	(hidden dependencies from _all, python3 pairs), so forced reread doesn't redo list for nothing; on worker."""
	try:
		return (tuple(sorted((n, p.versiune, p.versiune_instalata, getattr(p, 'versiune_plugin', ''), p.destinatie,
			p.titlu, p.subtitlu, p.descriere, bool(p.python2), tuple(p.dependinte_py2), p.din_imagine)
			for n, p in c.pachete.items())), tuple(c.surse_cu_lista), c.varsta_liste,
			tuple(c.configurare.surse), tuple(sorted(c.dupa_dosar.items())),
			tuple(sorted((n, p.versiune, p.versiune_instalata, p.destinatie, p.sursa) for n, p in c._toate.items())),
			tuple(sorted(c.python3.items())), tuple(sorted(c.python3_instalate)))
	except Exception:
		return None


def _cerePrimaCitireCatalog():
	"""At most one first read in progress, even if screen is closed and reopened."""
	global _primaCitireCatalog
	if L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
		return {'gata': True, 'generatie': -1, 'catalog': None, 'semn': None}
	if _primaCitireCatalog is not None and not _primaCitireCatalog['gata']:
		return _primaCitireCatalog
	# PLG1512A: first process request (catalog prepared at startup is taken only then, see read)
	prima = _primaCitireCatalog is None
	cerere = {'gata': False, 'generatie': P._generatie_strofe, 'catalog': None, 'semn': None}
	_primaCitireCatalog = cerere
	def citeste():
		try:
			# PLG1512A: only at FIRST process read (first opening after startup, not a reread after a job):
			# catalog read in startup stage (HdsExtensiiLucru.pregatesteCatalogul), if no opkg command started
			# since then (same generation) and opkg files have same sign (stat, here on thread): no read
			if prima and getattr(L, '_PREGATIRE', {}).get('pornit') and not L._PREGATIRE['gata']:
				# preparation still reading (slow receiver, stage stopped by timeout): we wait for it here, on thread, instead
				# of another full read in parallel with it
				L.asteaptaCatalogul(60)
			if prima and cerere['generatie'] == P._generatie_strofe == L._CATALOG.get('generatie', -1):
				gata = L.catalogLaZi()
				if gata is not None:
					cerere.update(catalog=gata, semn=L._CATALOG['semn'])
					return
			conf = P.Catalog()
			conf.configurare = P.citeste_configurarea()
			inainte = L.semnCatalog(conf)
			catalog = P.incarca()
			dupa = L.semnCatalog(catalog)
			if inainte == dupa:
				cerere.update(catalog=catalog, semn=dupa)
				# FIR1512A: both for web page and for next opening (_prepare: list on the spot)
				publica = getattr(L, 'publicaCatalog', None)
				if publica is not None:
					publica(catalog, dupa, cerere['generatie'])
		except Exception as eroare:
			cerere['eroare'] = type(eroare).__name__
		finally:
			cerere['gata'] = True
	try:
		import _thread
		_thread.start_new_thread(citeste, ())
	except Exception as eroare:
		cerere.update(gata=True, eroare=type(eroare).__name__)
	return cerere


CAUTARE_LENTA = 10                  # s: after this much, text says a USB stick, disk or network responds slowly
REPORNIRE_IMAGINE_MS = 5000         # ms: after a job that changed image program, interface restarts itself (0.7.7)
MESAJ_CAUTA_FISIERE = N_('Căutarea fișierelor rulează încă.')
MESAJ_CAUTA_RETEA = N_('Se caută deja în rețea.')
# description that doesn't fit in right panel is shown entirely on pages that change themselves (arrows are of list
# and tabs, so no buttons left for scrolling): a page that is not last ends with "...", one that is not first
# starts with "..."; a page stays on screen long enough to be read (PAGINA_SEMNE_PE_S), between the two limits,
# then follows the other; after last comes first again
CONTINUARE = '…'
# how many values have their row in tables (_putValues)
RANDURI_VALORI = 6
PAGINA_SEMNE_PE_S = 15
PAGINA_MIN_MS = 6000
PAGINA_MAX_MS = 20000

# colors from the HDSatelit skin and reserve for another skin (0xRRGGBB, opaque)
CULORI = {
	'text': ('hdsText', 0xF2F4F8),
	'text2': ('hdsText2', 0xC9D2E3),
	'eticheta': ('hdsLabel', 0xAEB9CC),
	'stins': ('hdsDisabled', 0x667085),
	'brand': ('hdsBrand', 0x374EA1),
	'focus': ('hdsBrandLight', 0x9FB4FF),
	'pista': ('hdsTrack', 0x2A3350),
	'celula': ('hdsCell', 0x282D3F),
	'bun': ('hdsGood', 0x4FD18B),
	'chihlimbar': ('hdsAmber', 0xF5B83D),
	'rau': ('hdsBad', 0xFF6B5E),
	'intunecat': ('hdsMarkedText', 0x10162A),
	'alb': ('white', 0xFFFFFF),
	'titlu': ('hdsBrandLight', 0x9FB4FF),   # title of a list section (_rowSection)
}

ICOANA_INSTALATE = 'extensii'

# list downloads (opkg update) are kept in Components/HdsExtensiiLucru.py until finished (and after screen
# closing), so web page sees them too; otherwise cycle collector could delete IpkgComponent, and eConsoleAppContainer
# destructor killed opkg halfway through the list
_pastreazaPanaLaSfarsit = L.pastreazaPanaLaSfarsit


def _textModSigur():
	"""Safe mode phrase for extensions (Components/HdsModSigur.textPentruExtensii), "" outside it."""
	try:
		from Components import HdsModSigur
		return HdsModSigur.textPentruExtensii()
	except Exception:
		return ''


def _descarcareRamasa():
	return L.descarcareInCurs()


def _jurnal(text):
	print('[HdsExtensii] %s' % text)


def spreActualizare(session, eroare):
	"""0.7.6 (EXG; EX2: both From file tab, and Applications): extension asks for a newer image version (refusal
	HdsExtensiiLucru.EroareImagine): nothing installed in pieces; a message and button that opens Software Update
	(whole set, with What's new and interface restart)"""
	def ales(da):
		if da:
			from Screens.HdsActualizari import HdsActualizari
			session.open(HdsActualizari)
	session.openWithCallback(ales, MessageBox, eroare[0], type=MessageBox.TYPE_YESNO, default=True,
		list=[(_t(eroare.imagine['buton']), True), (_t('Renunță'), False)])


def _culoare(cheie):
	nume, implicit = CULORI[cheie]
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			v = c.argb()
			# alpha FF would be read by list as "color from template"
			return v & 0xFFFFFF if (v >> 24) == 0xFF else v
	except Exception:
		pass
	return implicit


def _factor():
	try:
		return getDesktop(0).size().width() / 1920.0
	except Exception:
		return 1.0


def _font(alias, nume, marime, inaltime=None):
	"""(gFont, row height) from skin alias (<alias name="HdsExtensii..."/>), otherwise scaled reserve"""
	try:
		from skin import getListFont
		f = _factor()
		font, h = getListFont(alias, (nume, int(marime * f), inaltime and int(inaltime * f) or 0))
		return font, h or (inaltime and int(inaltime * f)) or int(marime * f * 1.5)
	except Exception:
		from enigma import gFont
		return gFont(nume, marime), inaltime or int(marime * 1.5)


_icoane = {}


def icoana(cheie, marime):
	"""category icon (lists/ext_<key>_<size>.png from skin, through <hdsparameters> HdsExtensiiImage);
	otherwise old plugin icon"""
	k = (cheie, marime)
	if k not in _icoane:
		ptr = None
		try:
			from skin import getListPixmap
			ptr = getListPixmap('HdsExtensiiImage', '%s_%d' % (cheie, marime),
				resolveFilename(SCOPE_SKIN_IMAGE, 'skin_default/icons/plugin.png'))[0]
		except Exception as e:
			_jurnal('icoana %s: %s' % (cheie, e))
		_icoane[k] = ptr
	return _icoane[k]


def _pixmapPropriu(obj):
	ptr = getattr(obj, 'icon', None)
	return ptr if ptr is not None and not isinstance(ptr, str) and all(_marime_pixmap(ptr)) else None


def _numeIcoana(obj):
	nume = getattr(obj, 'iconstr', None)
	if not nume and isinstance(getattr(obj, 'icon', None), str):
		nume = obj.icon
	return nume if isinstance(nume, str) and nume else None


def caiIcoanaPlugin(fel, obj):
	"""Own icon files, without importing or starting plugin. To a plugin: row descriptor icon, then of its
	other descriptors (twin in plugin list often holds icon: XStreamity, TV Garden), then plugin.png
	from its folder. An absolute path remains as is (os.path.join)."""
	nume = []
	if fel == 'plugin':
		dosar = getattr(obj, 'path', None)
		nume = [_numeIcoana(x) for x in [obj] + L.descriptoriiPluginului(obj, plugins)]
	elif fel == 'indisponibil':
		dosar = obj.get('path')
	elif fel == 'pachet' and getattr(obj, 'instalat', False):
		dosar = getattr(obj, 'dosar_plugin', None)
	else:
		return []
	if not isinstance(dosar, str) or not dosar:
		return []
	cai = []
	for n in nume:
		if not n:
			continue
		cale = os.path.join(dosar, n)
		if os.path.splitext(cale)[1] not in ('.png', '.jpg'):
			cale = os.path.splitext(cale)[0] + '.png'
		if cale not in cai:
			cai.append(cale)
	cale = os.path.join(dosar, 'plugin.png')
	if cale not in cai:
		cai.append(cale)
	return cai


def caiIcoanaCategorie(cheie, marime):
	"""Same reserve as icon(), for web page."""
	cai = []
	try:
		from skin import getListImage
		cale = getListImage('HdsExtensiiImage', '%s_%d' % (cheie, marime))
		if cale:
			cai.append(cale)
	except Exception:
		pass
	cai.append(resolveFilename(SCOPE_SKIN_IMAGE, 'skin_default/icons/plugin.png'))
	return cai


def _incarcaIcoana(cale, latura=None):
	if cale:
		try:
			if latura:
				import skin
				if hasattr(skin, 'incarcaPixmapScalat'):
					ptr = skin.incarcaPixmapScalat(cale, latura, latura, getDesktop(0))
					if ptr is not None:
						return ptr
			from Tools.LoadPixmap import LoadPixmap
			ptr = LoadPixmap(cale, cached=True)
			if ptr is not None and all(_marime_pixmap(ptr)):
				return ptr
		except Exception:
			pass
	return None


def icoanaRand(fel, obj, cheie, marime, latura=None):
	"""Use the launcher icon, then the plugin's own image, then the generic module."""
	proprie, rezerva = A.icoaneAplicatie(fel, obj)
	ptr = _incarcaIcoana(proprie, latura)
	if ptr is not None:
		return ptr
	if fel == 'plugin':
		ptr = _pixmapPropriu(obj)
		if ptr is None:
			# other descriptors are searched only when row has no icon of its own
			for x in L.descriptoriiPluginului(obj, plugins):
				ptr = _pixmapPropriu(x)
				if ptr is not None:
					break
		if ptr is not None:
			return ptr
	for cale in caiIcoanaPlugin(fel, obj):
		ptr = _incarcaIcoana(cale)
		if ptr is not None:
			return ptr
	return _incarcaIcoana(rezerva, latura) or icoana(cheie, marime)


def _marime_pixmap(ptr):
	try:
		s = ptr.size()
		return s.width(), s.height()
	except Exception:
		return 0, 0


# where an .ipk file is from (stick, disk, network, receiver memory), shortened texts: in Components/HdsExtensiiLucru.py
_eticheta_loc = L.etichetaLoc
_scurt = L.scurt
_de_unde = L.deUnde


def _incape(eticheta):
	"""text function -> True when text fits on a row in `eticheta` Label (with noWrap), measured with its font:
	eLabel.calculateSize without RS_WRAP gives width of entire row (lib/gui/elabel.cpp). None when it cannot be measured."""
	inst = getattr(eticheta, 'instance', None)
	try:
		latime = inst.size().width()
		inst.calculateSize()
	except Exception:
		return None
	if latime <= 0:
		return None

	def incape(text):
		inst.setText(text)
		return inst.calculateSize().width() <= latime
	return incape


def _valoriPotrivite(eticheta, valori, rezerva):
	"""Values for a Label with one line per value, each truncated with "..." to fit its width (previously cut at the
	widget edge, without a sign): a path (the "File" line, network locations) in the middle, so the filename
	remains, the rest at the end. `rezerva`: how many characters fit, when the widget cannot be measured."""
	incape = _incape(eticheta) or rezerva
	rez = []
	for v in valori:
		v = P._curat(v, 400).replace('\n', ' ')
		rez.append(P.scurt_mijloc(v, incape) if v.startswith('/') else P.scurt_sfarsit(v, incape))
	return '\n'.join(rez)


def _randuriValori(ecran, nume):
	"""Value labels, one per line (nume0, nume1...), with Label: can scroll, a multi-line Label cannot."""
	for i in range(RANDURI_VALORI):
		ecran['%s%d' % (nume, i)] = Label('')


def _puneValori(ecran, nume, valori, rezerva):
	"""Table values: each whole, on its own line, and what does not fit scrolls, as in the rest of the image. The skin has rows nume0...;
	another remains with a single Label, with truncated values. Returns how many rows were shown on the separate rows."""
	baza = ecran[nume]
	prim = ecran['%s0' % nume]
	if getattr(prim, 'skinAttributes', None) is None or len(valori) > RANDURI_VALORI:
		for i in range(RANDURI_VALORI):
			ecran['%s%d' % (nume, i)].setText('')
		baza.setText(_valoriPotrivite(baza, valori, rezerva))
		return 0
	baza.setText('')
	from enigma import fontRenderClass
	rand = int(fontRenderClass.getInstance().getLineHeight(baza.instance.getFont()) or 0) or prim.instance.size().height()
	p = baza.instance.position()
	for i in range(RANDURI_VALORI):
		w = ecran['%s%d' % (nume, i)]
		if i < len(valori):
			w.setText(P._curat(valori[i], 400).replace('\n', ' '))
			w.instance.move(ePoint(p.x(), p.y() + i * rand))
			w.instance.resize(eSize(baza.instance.size().width(), rand))
			w.show()
		else:
			w.setText('')
			w.hide()
	return len(valori)


_categorie_plugin = L.categoriePlugin


def _pastila(e, x, y, w, h, text, fundal, culoare, chenar_culoare=None, chenar=3):
	"""a pill (tab, button): the border is a solid rectangle underneath, not border_width (that moves the text up)"""
	if chenar_culoare is not None:
		e.append(MultiContentEntryText(pos=(x, y), size=(w, h), font=0, text='', backcolor=chenar_culoare,
			backcolor_sel=chenar_culoare))
		x, y, w, h = x + chenar, y + chenar, w - 2 * chenar, h - 2 * chenar
	e.append(MultiContentEntryText(pos=(x, y), size=(w, h), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
		text=text, color=culoare, color_sel=culoare, backcolor=fundal, backcolor_sel=fundal))


def _paginaDescriere(rest, incape, prima):
	"""(page, rest): the most whole words from the beginning of `rest` that fit (fits(text) -> bool). A page that is
	not the last one ends with "...", one that is not the first starts with "..."; punctuation marks remain (nothing
	from the text is lost). A single word that is too long is split between pages. Empty rest = last page."""
	inceput = '' if prima else CONTINUARE
	rest = rest if prima else rest.lstrip()
	if not rest:
		return '', ''
	if incape(inceput + rest):
		return inceput + rest, ''
	parti = re.findall(r'\S+\s*', rest)
	pagina = lambda k: inceput + ''.join(parti[:k]).rstrip() + CONTINUARE
	jos, sus = 0, len(parti) - 1
	while jos < sus:
		k = (jos + sus + 1) // 2
		if incape(pagina(k)):
			jos = k
		else:
			sus = k - 1
	if jos > 0:
		return pagina(jos), ''.join(parti[jos:])
	# not even the first word fits: it is cut at a character
	jos, sus = 0, len(rest) - 1
	while jos < sus:
		k = (jos + sus + 1) // 2
		if incape(inceput + rest[:k] + CONTINUARE):
			jos = k
		else:
			sus = k - 1
	if jos == 0:
		return inceput + rest, ''
	return inceput + rest[:jos] + CONTINUARE, rest[jos:]


def _timpPagina(pagina):
	"""how long a description page stays on the screen (ms), based on its length"""
	return max(PAGINA_MIN_MS, min(PAGINA_MAX_MS, len(pagina) * 1000 // PAGINA_SEMNE_PE_S))


_text_versiuni = L.textVersiuni


def aspectMeniuVazut():
	"""Main menu layout as seen: tiles only when the skin has them (Screens/Menu.py), otherwise a list."""
	try:
		from Screens.Menu import aspectDale, skinulAreDale
		return 'dale' if aspectDale() and skinulAreDale() else 'lista'
	except Exception:
		return DL.aspectMeniu()


# DAL0912A: list attributes from the skin also taken by the grid (position, size, colors, bar); row attributes (gradient, corners,
# spacing, and border of the selected row from the Simple theme) are not, because the tile draws its own background
ATRIBUTE_GRILA = ('position', 'size', 'zPosition', 'transparent', 'backgroundColor', 'foregroundColor', 'scrollbarMode')
# elements placed from code, without a row in the skin (tile grid and hidden label that measures the name)
WIDGETURI_DIN_COD = ('grila', 'dalaMasura')
_fonduriDala = {}


def _fondDala(stare, procent, latime, inaltime):
	"""Background of a tile (menu tile image, HDSatelit/menu/tile/<state>-<percent>.png) at cell size; None if no
	image (other skin): then the tile is a solid rectangle with a border."""
	cheie = (stare, procent, latime, inaltime)
	if cheie not in _fonduriDala:
		ptr = None
		try:
			import skin
			cale = os.path.join(skin.DOSAR_HDS, 'meniu', 'dala', '%s-%d.png' % (stare, procent))
			if os.path.isfile(cale):
				ptr = skin.incarcaPixmapScalat(cale, latime, inaltime, getDesktop(0))
		except Exception as e:
			_jurnal('fondul dalei %s: %s' % (stare, e))
		_fonduriDala[cheie] = ptr
	return _fonduriDala[cheie]


class HdsExtensii(Screen, HelpableScreen):
	# made only from code: a theme of its own (HDS-Laguna, HDS-Onix) has no row for it, and the screen was taken for a broken one at every opening
	hdsListeOptionale = ("grila",)
	# reserve for a skin without the HdsExtensii screen (the HDSatelit skin has a complete one)
	skin = """
	<screen name="HdsExtensii" position="center,center" size="1200,660" title="Extensii">
		<widget name="file" position="10,10" size="1180,44" itemHeight="44" selectionDisabled="1" scrollbarMode="showNever" transparent="1" zPosition="2" />
		<widget name="stare" position="10,58" size="700,28" font="Regular;18" foregroundColor="#00AEB9CC" valign="center" noWrap="1" transparent="1" zPosition="2" />
		<widget name="pista" position="720,70" size="200,4" backgroundColor="#002A3350" zPosition="2" />
		<widget name="semn" position="720,70" size="50,4" backgroundColor="#00F5B83D" zPosition="3" />
		<widget name="lista" position="10,92" size="760,520" itemHeight="64" backgroundColorSelected="#00374EA1" foregroundColorSelected="#00FFFFFF" scrollbarMode="showOnDemand" transparent="1" zPosition="2" />
		<widget name="gol" position="10,200" size="760,120" font="Regular;22" halign="center" valign="center" transparent="1" zPosition="3" />
		<widget name="dIcoana" position="790,96" size="160,160" alphatest="blend" zPosition="2" />
		<widget name="dTitlu" position="790,264" size="400,36" font="Regular;26" noWrap="1" transparent="1" zPosition="2" />
		<widget name="dInsigna" position="790,302" size="400,28" font="Regular;20" noWrap="1" transparent="1" zPosition="2" />
		<widget name="dEtichete" position="790,336" size="120,120" font="Regular;18" foregroundColor="#00AEB9CC" noWrap="1" transparent="1" zPosition="2" />
		<widget name="dValori" position="910,336" size="280,120" font="Regular;18" noWrap="1" transparent="1" zPosition="2" />
		<widget name="dDescriere" position="790,460" size="400,120" font="Regular;18" transparent="1" zPosition="2" />
		<widget name="dIndiciu" position="790,584" size="400,28" font="Regular;18" foregroundColor="#00F5B83D" noWrap="1" transparent="1" zPosition="2" />
		<widget name="key_red" position="10,624" size="290,30" font="Regular;19" backgroundColor="#00E5484D" halign="center" valign="center" zPosition="2" />
		<widget name="key_green" position="306,624" size="290,30" font="Regular;19" backgroundColor="#0046B06A" halign="center" valign="center" zPosition="2" />
		<widget name="key_yellow" position="602,624" size="290,30" font="Regular;19" backgroundColor="#00E8B93A" halign="center" valign="center" zPosition="2" />
		<widget name="key_blue" position="898,624" size="292,30" font="Regular;19" backgroundColor="#003D7BE0" halign="center" valign="center" zPosition="2" />
	</screen>"""

	# last list download (automatic, blue, or from the web page), for the entire session:
	# HdsExtensiiLucru.STATE['ultima_descarcare']

	fisiereMai = ''                # why the list of files may be incomplete ('' = everything was read): the row that goes on with the search
	locuriRamase = ()              # the places not read to the end

	def __init__(self, session, fila='instalate', cautare='', fel=''):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		# and PluginBrowser / PluginDownloadBrowser (subclasses) use the same skin screen
		self.skinName = 'HdsExtensii'
		self.setTitle(_t(TITLU))

		self.cautare = P._curat(cautare or '', 40).replace('\n', ' ').strip()
		self.filaInitiala = 'cautare' if self.cautare else fila
		self.surseDeschise = fila == 'surse'
		self.catalog = P.Catalog()
		self.pluginuri = []
		self.fisiere = None            # [FisierIpk] from stick, disk, memory: searched in the background when opening the screen
		self.semnLocuriFisiere = None  # mounts and /tmp at the start of the search
		self.fisiereTaiate = False     # more were found than are shown (the newest 300)
		self.fisiereRetea = None       # [FisierIpk] from network locations, only after the user requests the search there
		self.locuriRetea = []          # network locations skipped by the regular search (/media/net, cifs/nfs mounts...)
		self.cautareFisiere = None     # HdsPachete.CautareIpk expected (no network), while running
		self.cautareRetea = None       # likewise, on the network
		self.anuntatLent = False
		self.file = []                 # [(id, label, number)]
		self.fila = 0
		self.decalajFile = 0
		self.pozitii = {}              # tab id -> last selected row
		self._selectieInstalate = None
		self._instalateGata = None
		self.randuri = []
		self._tinute = (None, None, {})
		self.filaDinaintea = fila if self.cautare else None
		self.descarca = None           # IpkgComponent of the list download, while running
		self.liniiDescarcare = []
		self.mesajStare = ''
		self.culoareStare = 'eticheta'
		# list filter (0.6.7): feed and type shown, kept while the screen is open (HdsExtensiiLucru, filter row)
		self.filtru = L.filtruGol()
		if fel:
			self.filtru['fel'] = fel
		# folders in Available (0.7.5) opened or closed with OK in the screen session: {key: open}; others are as they
		# come from the factory (L.dosareDeschiseImplicit)
		self.dosare = {}

		self['file'] = MenuList([], content=eListboxPythonMultiContent)
		self['lista'] = MenuList([], content=eListboxPythonMultiContent)
		# DAL0912A: Installed tab as tiles. The grid is a second MenuList, without a row in the skin (the screen makes it anyway, and
		# an empty skinAttributes saves it from "skin is missing"), placed from code over the list (_prepareGrid); the list remains
		# as the theme provides for the other tabs and for those who want it. dalaMasura: hidden label that measures the name.
		self['grila'] = MenuList([], enableWrapAround=True, content=eListboxPythonMultiContent)
		self['grila'].skinAttributes = []
		self['dalaMasura'] = Label('')
		self['dalaMasura'].skinAttributes = []
		self.aspect = DL.aspect(meniu=aspectMeniuVazut())
		self.grilaGata = False
		self.grilaActiva = False
		self.dalaAleasa = None
		self.latimiDala = {}
		self['stare'] = Label('')
		self['pista'] = Label('')
		self['semn'] = Label('')
		self['gol'] = Label('')
		self['dIcoana'] = Pixmap()
		self['dTitlu'] = Label('')
		self['dInsigna'] = Label('')
		self['dEtichete'] = Label('')
		self['dValori'] = Label('')
		_randuriValori(self, 'dValori')
		self.nValori = 0
		self['dDescriere'] = Label('')
		self['dIndiciu'] = Label('')
		self['key_red'] = Button('')
		self['key_green'] = Button('')
		self['key_yellow'] = Button(_t('Caută'))
		self['key_blue'] = Button(_t('Descarcă lista'))

		self['actiuni'] = HelpableActionMap(self, 'OkCancelActions', {
			'ok': (self.keyOk, _t('Deschide, instalează sau actualizează')),
			'cancel': (self.keyCancel, _t('Înapoi')),
		}, -1)
		self['directii'] = HelpableActionMap(self, 'DirectionActions', {
			'up': (self.keyUp, _t('Rândul de sus')),
			'down': (self.keyDown, _t('Rândul de jos')),
			'left': (self.keyLeft, lambda: self._ajutorOrizontal(-1)),
			'right': (self.keyRight, lambda: self._ajutorOrizontal(1)),
			'upRepeated': self.keyUp,
			'downRepeated': self.keyDown,
			'leftRepeated': self.keyLeft,
			'rightRepeated': self.keyRight,
			'upUp': self._nimic,
			'downUp': self._nimic,
			'leftUp': self._nimic,
			'rightUp': self._nimic,
		}, -1)
		self['culori'] = HelpableActionMap(self, 'ColorActions', {
			'red': (self.keyRosu, _t('Șterge extensia sau sursa')),
			'green': (self.keyVerde, _t('Acțiunea principală')),
			'yellow': (self.keyGalben, _t('Caută după nume')),
			'blue': (self.keyAlbastru, _t('Descarcă lista de pachete')),
		}, -1)
		# P+/P- (and |<< >>|) on pages: channel list context; colored keys in it go to the same functions MENU:
		# Update all, from any tab, when there are updates DAL0912A: in
		# the grid (Installed tab as tiles) CH+/CH- changes the tab, because the arrows move the selected tile; pages
		# remain on |<< >>|; in lists CH+/CH- are pages, as before
		self['pagini'] = ActionMap(['ChannelSelectBaseActions', 'MenuActions', 'EPGSelectActions'], {
			'menu': self.keyMeniu,
			'info': self.keySursa,
			'nextBouquet': self.keyCanalPlus,
			'prevBouquet': self.keyCanalMinus,
			'nextMarker': self.keyPaginaJos,
			'prevMarker': self.keyPaginaSus,
			'showAllServices': self.keyRosu,
			'showSatellites': self.keyVerde,
			'showProviders': self.keyGalben,
			'showFavourites': self.keyAlbastru,
		}, -1)
		# DAL0912A: key 0 toggles Extensions between list and tiles and remembers the choice (colored keys are occupied;
		# Extension tiles do not have numbers)
		self['aspectExtensii'] = HelpableActionMap(self, 'NumberActions', {
			'0': (self.keyComutaAspect, _t('Extensiile ca listă sau ca dale')),
		}, -1)

		self.timerSemn = eTimer()
		self.timerSemn.callback.append(self._miscaSemn)
		self.pasSemn = 0
		# the result of the .ipk file search (separate thread) is taken from here, in the main thread
		self.timerCautare = eTimer()
		self.timerCautare.callback.append(self._verificaCautari)
		# an installation, a deletion, a source, or a list made from the web page (or another program) changes the opkg files:
		# the screen checks their sign from time to time and, upon returning to it, immediately (_checkChanges)
		self.semnCatalog = None
		self.timerSchimbari = eTimer()
		self.timerSchimbari.callback.append(self._verificaSchimbari)
		self.timerIntoarcere = eTimer()
		self.timerIntoarcere.callback.append(self._verificaSchimbari)
		# opkg file sign is taken on a thread (0.7.6, FRY); the result is taken by this clock (_signThreadDone)
		self.semnFir = None
		self.timerSemnFir = eTimer()
		self.timerSemnFir.callback.append(self._semnFirGata)
		self.catalogPrimaCitire = None
		self._catalogRecitire = False
		self._dupaRecitireCatalog = None
		self.timerCatalogPrimaCitire = eTimer()
		self.timerCatalogPrimaCitire.callback.append(self._preiaPrimaCitireCatalog)

		self["derulare"] = GD.componenta()
		self.onLayoutFinish.append(self._pregateste)
		# at entry no window over the list: the reason for each plugin is on its row. What was left to announce was seen at startup
		# (mytest.py); the window remains only after an installation (_afterAction)
		self.onFirstExecBegin.append(plugins.resetWarnings)
		self.onShow.append(self._laAratare)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------------------ preparation

	def _pregateste(self):
		self.c = dict((k, _culoare(k)) for k in CULORI)
		fontTitlu, self.inaltime = _font('HdsExtensiiTitlu', 'Regular', 32, 96)
		fontText = _font('HdsExtensiiText', 'Regular', 26)[0]
		fontInsigna = _font('HdsExtensiiInsigna', 'Regular', 22)[0]
		fontMic = _font('HdsExtensiiMic', 'Regular', 24)[0]
		fontFila, self.inaltimeFile = _font('HdsExtensiiFila', 'Regular', 28, 64)
		self.marimeFila = int(28 * _factor())
		try:
			import skin
			if 'HdsExtensiiFila' in skin.fonts:
				self.marimeFila = skin.fonts['HdsExtensiiFila'][1]
		except Exception:
			pass
		l = self['lista']
		l.l.setFont(0, fontTitlu)
		l.l.setFont(1, fontText)
		l.l.setFont(2, fontInsigna)
		l.l.setFont(3, fontMic)
		l.l.setItemHeight(self.inaltime)
		l.l.setBuildFunc(self._rand)
		l.onSelectionChanged.append(self._laSchimbare)
		f = self['file']
		f.l.setFont(0, fontFila)
		f.l.setItemHeight(self.inaltimeFile)
		f.selectionEnabled(False)
		try:
			self.latime = l.instance.size().width()
			self.latimeFile = f.instance.size().width()
		except Exception:
			self.latime, self.latimeFile = int(1100 * _factor()), int(1712 * _factor())
		try:
			self.pozSemn = self['semn'].instance.position()
			self.latimePista = self['pista'].instance.size().width()
			self.latimeSemn = self['semn'].instance.size().width()
		except Exception:
			self.pozSemn = None
		# description on the right: its place in the skin (the lowest) and the beginning of the detail rows above it, so
		# it moves under the last shown row (_placeDescription)
		try:
			d, e = self['dDescriere'].instance, self['dEtichete'].instance
			self.locDescriere = (d.position().x(), d.position().y(), d.size().width(), d.size().height(), e.position().y())
		except Exception:
			self.locDescriere = None
		self._pregatesteGrila()
		self['semn'].hide()
		self['pista'].hide()
		# FIR1512A (15.12.2026): at the second opening (and after the web page) the list is shown on the spot, from the remembered
		# catalog (L.catalogPublicat: without any disk reading on the interface), given to the clock of the first reading as a reading
		# already finished: it is shown on the first pass through the loop, after opening the screen, on the same path as before.
		# Then the whole catalog is re-read on a thread (_startSignThread(force=True)): inserting or removing a stick, menu language,
		# and self-updating plugins do not change the opkg file sign; the list is rebuilt only if something has changed.
		# Previously, each opening showed "Loading" and read the entire catalog (on H8 0,8 Python work thread that held the GIL).
		publicat = None
		if not (L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta()):
			citeste = getattr(L, 'catalogPublicat', None)
			publicat = citeste() if citeste is not None else None
		if publicat is not None:
			self.catalogPrimaCitire = {'gata': True, 'generatie': P._generatie_strofe, 'catalog': publicat[0],
				'semn': publicat[1], 'publicat': True}
			self.timerCatalogPrimaCitire.start(0, False)
			return
		self.catalogPrimaCitire = _cerePrimaCitireCatalog()
		self._mesaj(_t('Se încarcă lista de extensii...'), 'eticheta')
		self.timerCatalogPrimaCitire.start(PAS_SEMN_FIR, False)
		self._semn()

	# ------------------------------------------------------------ tiles (DAL0912A)

	def _pregatesteGrila(self):
		"""Grid over the list: list attributes from the skin (ATRIBUTE_GRILA), then orientation in the grid (lib/gui/elistbox.cpp,
		orGrid: Left/Right one tile, Up/Down one row), cell size (HdsExtensiiDale.layout), fonts, and backgrounds. Native
		selection fills the cell with the list background color, so it is not visible (like menu tiles): the selected tile
		takes its background in _tile. Any error leaves Extensions as a list."""
		g, lista, masura = self['grila'], self['lista'], self['dalaMasura']
		self.grilaGata = False
		try:
			g.hide()
			masura.hide()
		except Exception:
			pass
		try:
			import skin
			from enigma import eListbox, gFont
			inst = g.instance
			atribute = [(a, v) for (a, v) in (getattr(lista, 'skinAttributes', None) or []) if a in ATRIBUTE_GRILA or
				str(a).startswith('scrollbar') and a != 'scrollbarScroll']
			skin.applyAllAttributes(inst, getDesktop(0), atribute, self.scale)
			inst.move(lista.instance.position())
			inst.resize(eSize(max(1, lista.instance.size().width() - int(32 * _factor())), lista.instance.size().height()))
			inst.setScrollbarMode(eListbox.showNever)
			fundal = dict(atribute).get('backgroundColor') or 'hdsPanelDialog'
			try:
				inst.setBackgroundColorSelected(skin.parseColor(fundal))
			except Exception:
				inst.setBackgroundColorSelected(gRGB(_culoare('celula')))
			inst.setOrientation(eListbox.orGrid)
			w, h = inst.size().width(), inst.size().height()
			try:
				procent = skin.getFontScalePercent()
			except Exception:
				procent = 100
			self.asezareDala = a = DL.asezare(w, h, _factor(), procent)
			l, hc = a['celula']
			sp = a['spatiu']
			g.l.setFont(0, gFont(HdsDale.FONT_DALA, a['nume'][4]))
			g.l.setFont(1, gFont(HdsDale.FONT_DALA, a['insigna'][2]))
			g.l.setItemHeight(hc)
			inst.setItemWidth(l)
			inst.setItemSpacing(ePoint(sp, sp))
			g.l.setBuildFunc(self._dala)
			g.onSelectionChanged.append(self._laSchimbareGrila)
			pf = HdsDale.procentFond(procent)
			self.fonduriDala = (_fondDala('normala', pf, l, hc), _fondDala('aleasa', pf, l, hc))
			# measurement label on one line, wide enough (with size 0 calculateSize it broke the text by words and gave
			# the width of the longest word: long names seemed to fit)
			masura.instance.setFont(gFont(HdsDale.FONT_DALA, a['nume'][4]))
			masura.instance.setNoWrap(1)
			masura.instance.resize(eSize(4 * w, 2 * a['nume'][5]))
			self.grilaGata = True
		except Exception as e:
			_jurnal('dalele nu se pot aseza, Extensiile raman lista: %s' % e)

	def _lista(self):
		"""List currently visible: grid (Installed tab as tiles) or list."""
		return self['grila'] if self.grilaActiva else self['lista']

	def _grilaPentru(self, fila):
		return self.grilaGata and DL.esteGrila(fila, self.aspect)

	def _puneGrila(self, da):
		if da == self.grilaActiva:
			return
		self.grilaActiva = da
		try:
			if da:
				self['lista'].hide()
				self['grila'].show()
			else:
				self['grila'].hide()
				self['lista'].show()
		except Exception:
			pass

	def _cheieDala(self, fel, obj):
		return (fel, id(obj))

	def _derulareGrila(self):
		if not self.grilaActiva:
			self["derulare"].hide()
			return
		inst = self["grila"].instance
		if inst is None:
			return
		a = self.asezareDala
		cols = a["coloane"]
		self["derulare"].actualizeaza((len(self.randuri) + cols - 1) // cols, a["randuri"],
			inst.getTopIndex() // cols, GD.zonaLanga(inst, max(16, int(32 * _factor()))))

	def _laSchimbareGrila(self):
		# comes before the redrawing of the two tiles (the list redraws the old and new tile after the announcement)
		fel, obj, _x = self._selectat()
		self.dalaAleasa = self._cheieDala(fel, obj) if fel else None
		self._laSchimbare()

	def _latimeNume(self, text):
		if text not in self.latimiDala:
			w = 0
			try:
				inst = self['dalaMasura'].instance
				inst.setText(text)
				w = int(inst.calculateSize().width())
			except Exception:
				w = 0
			if w <= 0:
				w = int(len(text) * self.asezareDala['nume'][4] * 0.6)
			self.latimiDala[text] = w
		return self.latimiDala[text]

	def _dala(self, fel, obj, extra):
		"""A grid tile: background (normal or selected), extension icon, name on at most two lines, and list row badge
		(Update, Won't start...). The name that does not fit is seen in full on the selected tile, on a row that scrolls
		(scrolling the selected row from lib/gui/elistbox.cpp also works in the grid)."""
		a = self.asezareDala
		c = self.c
		aleasa = self.dalaAleasa == self._cheieDala(fel, obj)
		l, h = a['celula']
		dx, dy, dl, dh = a['dala']
		e = [None]
		fond = self.fonduriDala[1 if aleasa else 0]
		if fond is not None:
			e.append(MultiContentEntryPixmapAlphaBlend(pos=(0, 0), size=(l, h), png=fond))
		else:
			chenar = max(2, int(3 * _factor()))
			culoare = c['brand'] if aleasa else c['celula']
			e.append(MultiContentEntryText(pos=(dx, dy), size=(dl, dh), font=0, text='', backcolor=culoare,
				backcolor_sel=culoare, border_width=chenar, border_color=c['focus'] if aleasa else c['pista']))
		if fel == 'retea':
			ic, titlu, insigna, culori = 'fisier', _t('Caută și în rețea'), None, None
		else:
			ic, titlu, _sub, insigna, culori, _mic = self._descriereRand(fel, obj, extra)
		ix, iy, il, ih = a['icoana']
		png = self._icoanaRand(fel, obj, ic, 88, ih)
		if png is not None:
			pw, ph = _marime_pixmap(png)
			scara = min(1.0, float(il) / pw, float(ih) / ph) if pw and ph else 0
			pw, ph = int(pw * scara), int(ph * scara)
			if pw and ph:
				e.append(MultiContentEntryPixmapAlphaBlend(pos=(ix + (il - pw) // 2, iy + (ih - ph) // 2), size=(pw, ph),
					png=png, flags=BT_SCALE))
		nx, ny, nl, nh, _font_nume, rand = a['nume']
		randuri, incape = HdsDale.rupeNume(titlu or '', self._latimeNume, nl - HdsDale.REZERVA_NUME)
		doua, unul = DL.numeDala(randuri, incape)
		culoare = c['alb'] if aleasa else c['text2']
		if aleasa and unul:
			e.append(MultiContentEntryText(pos=(nx, ny), size=(nl, rand), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_TOP,
				text=unul, color=culoare, color_sel=culoare))
		else:
			e.append(MultiContentEntryText(pos=(nx, ny), size=(nl, nh), font=0,
				flags=RT_HALIGN_CENTER | RT_VALIGN_TOP | RT_WRAP, text=doua, color=culoare, color_sel=culoare))
		if insigna and culori:
			iy2, ih2, ifont, dreapta = a['insigna']
			li = min(dl - int(16 * _factor()), DL.latimeInsigna(insigna, ifont))
			fundal, text = culori
			e.append(MultiContentEntryText(pos=(dreapta - li, iy2), size=(li, ih2), font=1,
				flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text=insigna, color=text, color_sel=text, backcolor=fundal,
				backcolor_sel=fundal))
		return e

	def _alegeRand(self, fel, obj):
		"""Cursor on the row (type, obj), if it is in the shown tab (after switching list / tiles)."""
		if not fel:
			return
		i = next((k for k, r in enumerate(self.randuri) if r[0] == fel and r[1] is obj), None)
		if i is not None:
			self._lista().moveToIndex(i)

	def _preiaPrimaCitireCatalog(self):
		if getattr(self, '_inchisSortare', False):
			self.timerCatalogPrimaCitire.stop()
			return
		cerere = self.catalogPrimaCitire
		if cerere is None or not cerere['gata']:
			return
		if self.descarca is not None or L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
			self._catalogPrimaAsteapta = True
			return
		if getattr(self, '_catalogPrimaAsteapta', False):
			self._catalogPrimaAsteapta = False
			self.catalogPrimaCitire = _cerePrimaCitireCatalog()
			return
		if cerere['generatie'] != P._generatie_strofe or cerere['catalog'] is None:
			if cerere.get('eroare') and cerere['eroare'] != getattr(self, '_eroareCatalogPrima', None):
				_jurnal('prima citire a catalogului: %s; se reincearca' % cerere['eroare'])
				self._eroareCatalogPrima = cerere['eroare']
			self.catalogPrimaCitire = _cerePrimaCitireCatalog()
			self.timerCatalogPrimaCitire.start(1000, False)
			return
		self.timerCatalogPrimaCitire.stop()
		self.catalogPrimaCitire = None
		if self._catalogRecitire:
			self.mesajStare = ''
			self._incarca(cerere['catalog'], cerere['semn'])
			self._semn()
			self._catalogRecitire = False
			gata, self._dupaRecitireCatalog = self._dupaRecitireCatalog, None
			self._arataFila()
			if gata is not None:
				gata()
			return
		self._primulCatalog(cerere['catalog'], cerere['semn'])
		if cerere.get('publicat'):
			self._pornesteSemnFir(forteaza=True)

	def _primulCatalog(self, catalog, semn):
		"""First showing of the list: after the first reading or, from FIR1512A, on the spot from the remembered catalog."""
		self.mesajStare = ''
		self._incarca(catalog, semn)
		self._semn()
		ids = [i for i, _e, _n in self.file]
		if self.filaInitiala in ids:
			self.fila = ids.index(self.filaInitiala)
		self._arataFila()
		self._verificaLocuriFisiere()
		self._descarcaAutomat()
		self.timerSchimbari.start(PAS_SCHIMBARI, False)
		text = P.text_intrerupta(catalog, tv=True)      # COR2412A: once, what a power cut stopped
		if text:
			self.session.open(MessageBox, text, type=MessageBox.TYPE_INFO)

	def _recitesteCatalog(self, gata=None):
		"""The same safe inventory even after an action, without disk reads in the callback."""
		if getattr(self, '_inchisSortare', False):
			return
		self._catalogRecitire = True
		self._dupaRecitireCatalog = gata
		self.catalogPrimaCitire = _cerePrimaCitireCatalog()
		self.timerCatalogPrimaCitire.start(PAS_SEMN_FIR, False)
		self._mesaj(_t('Se încarcă lista de extensii...'), 'eticheta')
		self._semn()

	def _avertismente(self):
		avertismente = L.I.avertismentePluginuri(plugins)
		if avertismente:
			text = _t('Unele extensii nu au putut porni:') + '\n'
			for (nume, eroare) in avertismente[:6]:
				text += '%s (%s)\n' % (nume, P._curat(str(eroare), 80))
			plugins.resetWarnings()
			self.session.open(MessageBox, text=text.strip(), type=MessageBox.TYPE_WARNING)

	def _laInchidere(self):
		self._inchisSortare = True
		plan = getattr(self, '_planFisierLucrare', None)
		if plan is not None:
			plan.opreste()
			self._planFisierLucrare = None
		self.timerSemn.stop()
		self.timerSchimbari.stop()
		self.timerIntoarcere.stop()
		# a sign still being worked on in a thread finishes its thread alone; its result is no longer expected
		self.timerSemnFir.stop()
		self.semnFir = None
		self.timerCatalogPrimaCitire.stop()
		self.catalogPrimaCitire = None
		self._dupaRecitireCatalog = None
		self._opresteDescrierea()
		# an unfinished file search finishes its thread alone (HdsPachete._searches); its result is no longer expected
		self.timerCautare.stop()
		self.cautareFisiere = self.cautareRetea = None
		L.scoateAscultatorRezerva(self._preiaRezerva)
		d, self.descarca = self.descarca, None
		if d is not None:
			d.removeCallback(self._evenimentDescarcare)
			if d.isRunning():
				_pastreazaPanaLaSfarsit(d)

	# ------------------------------------------------------------ date

	def _incarca(self, catalog=None, semn=None):
		t = time.time()
		if catalog is None:
			try:
				catalog = P.incarca()
			except Exception as e:
				_jurnal('catalogul nu s-a putut citi: %s' % e)
				catalog = P.Catalog()
		self.catalog = catalog
		self.generatieVersiuni = getattr(catalog, 'generatie_versiuni', 0)
		self.pluginuri = L.pluginuriDeDeschis(plugins)
		_jurnal('catalog: %d pachete, %d surse (%d cu lista), %d pluginuri, %.0f ms' % (len(self.catalog.pachete),
			len(self.catalog.configurare.surse), len(self.catalog.surse_cu_lista), len(self.pluginuri), (time.time() - t) * 1000))
		self.semnCatalog = semn if semn is not None else self._semnCatalog()
		self.semnOrdine = (L.ordineExtensii(), O.sortareExtensii(L))
		self._construiesteFile()

	def _semnCatalog(self):
		try:
			return L.semnCatalog(self.catalog)
		except Exception as e:
			_jurnal('semnul fisierelor opkg: %s' % e)
			return None

	def _laAratare(self):
		"""Upon returning to the screen (after an open extension, a keyboard, a question): what changed in the meantime is seen
		on the spot. Via clock (0 ms): when the installation screen closes, its response (_afterAction) comes after showing and
		it re-reads the catalog, so the clock does not read it a second time."""
		if self.semnCatalog is not None:
			self.timerIntoarcere.start(0, True)

	def _verificaSchimbari(self):
		"""From the main thread (eTimer): if the opkg files have changed since the catalog was read (an installation,
		a deletion, a source, or a list made from the web page or another program), the catalog is read again; the tab
		and row remain. Not while an opkg job or list download is running (files are half-written, and their end
		changes the sign once more) and not while another screen is on top (then upon return, _onShow)."""
		if self.semnCatalog is None or getattr(self.session, 'current_dialog', self) is not self:
			return
		generatie = getattr(self.catalog, 'generatie_versiuni', 0)
		if generatie != getattr(self, 'generatieVersiuni', generatie):
			self.generatieVersiuni = generatie
			self._arataFila()
		self._verificaLocuriFisiere()
		# DAL0912A: list / tiles changed from the web page or settings: tab is shown again, row remains
		aspect_ = DL.aspect(meniu=aspectMeniuVazut())
		if aspect_ != self.aspect:
			fel, obj, _x = self._selectat()
			self.aspect = aspect_
			self._aplicaAspect(fel, obj)
		# order or hidden plugins changed from the web page (0.7.5): list is rebuilt, tab and row remain
		ordine = (L.ordineExtensii(), O.sortareExtensii(L))
		if ordine != getattr(self, 'semnOrdine', ordine):
			self.semnOrdine = ordine
			self._construiesteFile()
			self._arataFila()
		if self.descarca is not None or L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
			return
		if self.catalogPrimaCitire is not None:
			return
		self._pornesteSemnFir()

	def _pornesteSemnFir(self, forteaza=False):
		"""0.7.6 (FRY): opkg file sign (HdsExtensiiLucru.semnCatalog: stat on /etc/opkg, on package status and each list) is
		taken on a thread, not on the main thread: the clock requests it at 2 s, and on a SF8008 with a busy disk (2216 log
		from testers) three stats kept the image and remote control frozen 3,2 s. One thread at a time; _signThreadDone
		compares it from the main thread. FIR_SEMN False (only tests): on the spot, as before. FIR1512A:
		force=True (after showing the remembered catalog) re-reads the catalog even when the sign is the same; the new catalog
		is given to the screen only if what is seen differs (_catalogFingerprint)."""
		if self.semnFir is not None:
			return
		lucrare = {'baza': self.semnCatalog, 'catalog': self.catalog, 'semn': None, 'gata': False,
			'generatie': P._generatie_strofe, 'forteaza': forteaza}

		def fa():
			try:
				lucrare['semn'] = L.semnCatalog(lucrare['catalog'])
				if forteaza or lucrare['semn'] != lucrare['baza']:
					# Python state only; we do not call any graphic object from here.
					if self.semnFir is not lucrare or self.semnCatalog is not lucrare['baza']:
						return
					if getattr(self.session, 'current_dialog', self) is not self:
						return
					if self.descarca is not None or L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
						return
					# The sign alone is not enough: the re-reading after it can also take seconds.
					conf = P.Catalog()
					conf.configurare = P.citeste_configurarea()
					inainte = L.semnCatalog(conf)
					catalog = P.incarca()
					dupa = L.semnCatalog(catalog)
					if inainte == dupa:
						publica = getattr(L, 'publicaCatalog', None)
						if publica is not None:
							publica(catalog, dupa, lucrare['generatie'])
						if not forteaza or dupa != lucrare['baza'] or \
								_amprentaCatalog(catalog) != _amprentaCatalog(lucrare['catalog']):
							lucrare['catalog_nou'] = catalog
							lucrare['semn_nou'] = dupa
			except Exception as e:
				_jurnal('semnul fisierelor opkg: %s' % e)
			finally:
				lucrare['gata'] = True

		self.semnFir = lucrare
		if not FIR_SEMN:
			fa()
			return self._semnFirGata()
		try:
			import _thread
			_thread.start_new_thread(fa, ())
		except Exception as e:
			self.semnFir = None
			_jurnal('semnul fisierelor opkg: firul nu porneste: %s' % e)
			return
		self.timerSemnFir.start(PAS_SEMN_FIR, False)

	def _semnFirGata(self):
		"""From the main thread (clock timerSemnFir): sign taken on thread, compared with that of the read catalog. Conditions in
		_checkChanges are requested again: while the thread was working, another screen could have been opened, an opkg job started, or the
		catalog re-read (then the sign is that of the old one and no longer matters)."""
		lucrare = self.semnFir
		if lucrare is None:
			self.timerSemnFir.stop()
			return
		if not lucrare['gata']:
			return
		self.timerSemnFir.stop()
		self.semnFir = None
		semn = lucrare['semn']
		if lucrare['baza'] is not self.semnCatalog or self.semnCatalog is None:
			return
		if getattr(self.session, 'current_dialog', self) is not self:
			return
		if self.descarca is not None or L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
			return
		if semn is None or (semn == self.semnCatalog and not lucrare.get('forteaza')):
			return
		if getattr(self, 'catalogPrimaCitire', None) is not None:
			return
		if lucrare['generatie'] != P._generatie_strofe or 'catalog_nou' not in lucrare:
			return
		_jurnal('fisierele opkg s-au schimbat (pagina web sau alt program): catalogul se citeste din nou')
		# a waiting message ("Another installation is running now") is no longer true
		self.mesajStare = ''
		self._incarca(lucrare['catalog_nou'], lucrare['semn_nou'])
		self._arataFila()

	def _construiesteFile(self):
		idCurent = self.file[self.fila][0] if self.file and self.fila < len(self.file) else None
		file = []
		if self.cautare:
			file.append(('cautare', '„%s”' % self.cautare, len(self._randuriCautare())))
		# TAS2412A: the same rows are shown next by _arataFila; made here once, not once for their number and once more for the list
		self._instalateGata = L.randuriInstalate(self.catalog, self.pluginuri, plugins)
		numar = len(self.fisiere or ()) + len(self.fisiereRetea or ()) if self.fisiere is not None else None
		file += L.file(self.catalog, L.nrInstalate(self.catalog, self.pluginuri, plugins, self._instalateGata), numar)
		# Feed sources opens with the green key and disappears on exit.
		if self.surseDeschise or idCurent == 'surse':
			file.append(L.filaSurse(self.catalog))
		self.file = file
		ids = [i for i, _e, _n in file]
		if idCurent in ids:
			self.fila = ids.index(idCurent)
		else:
			self.fila = min(self.fila, len(file) - 1)

	def _idFila(self):
		return self.file[self.fila][0] if self.file and self.fila < len(self.file) else 'instalate'

	def _pachetPlugin(self, plugin):
		return L.pachetPlugin(self.catalog, plugin)

	def _randuriCautare(self):
		return L.randuriCautare(self.catalog, self.pluginuri, self.cautare, plugins)

	def _randuriFila(self, fila):
		if fila == 'fisiere':
			if self.fisiere is None and self.cautareFisiere is None:
				self._cautaFisiere()
			# those on the stick and disk, then those on the network, then the row that starts the network search
			rez = [('fisier', f, None) for f in (self.fisiere or []) + (self.fisiereRetea or [])]
			if self.fisiereMai:
				rez.append(('mai', None, None))
			if self.locuriRetea:
				rez.append(('retea', None, None))
			return rez
		# rows that pass the filter (0.6.7), then, in Available, only those from open folders (0.7.5)
		randuri, self._instalateGata = self._instalateGata if fila == 'instalate' else None, None
		if randuri is None:
			randuri = L.randuri(self.catalog, fila, self.pluginuri, plugins, self.cautare)
		randuri = O.aplicaSortareExtensii(L, randuri, fila)
		rez = L.cuRandFiltru(self.catalog, randuri,
			self.filtru, fila)
		if fila == 'instalate' and not self.cautare and not getattr(L, 'randIpkAscuns', lambda: False)():
			rez.insert(0, ('dinfisier', None, None))
		if fila == 'disponibile':
			rez = L.strangeDosare(rez, self.dosare, L.dosareDeschiseImplicit(rez, self.filtru, fila))
		# DAL0912A: on tiles without section titles (status is on the tile badge)
		if self._grilaPentru(fila):
			rez = DL.randuriGrila(rez)
		return rez

	def _dupaRepornire(self):
		"""packages installed with a plugin postponed until the interface restarts"""
		return L.dupaRepornire(self.catalog, plugins)

	# ------------------------------------------------------------ .ipk files, searched in the background

	def _verificaLocuriFisiere(self):
		# The sign is retained only when the search begins. A stick inserted during it requests another search after it.
		if self.cautareFisiere is None and L.semnLocuriFisiere() != self.semnLocuriFisiere:
			self._cautaFisiere()
		# And a search started from the web must be seen here, including after loading a file into /tmp.
		noi = False
		for retea, rezultat, cautare in ((False, 'fisiere', 'cautareFisiere'), (True, 'fisiereRetea', 'cautareRetea')):
			c = P.ultima_cautare(retea)
			if c is not None and c.gata and getattr(self, cautare) is None and getattr(self, rezultat) is not c.fisiere:
				setattr(self, cautare, c)
				noi = True
		if noi:
			self._verificaCautari()

	def _cautaFisiere(self, retea=False, mai=None):
		"""starts the .ipk file search in a separate thread (or links to the one already running); previously it ran in the
		interface thread, which stayed frozen while reading the stick, disk, and network folders. The result is taken by
		_checkSearches. Without network, network locations are skipped; `retea`: only in them, requested by the user.
		`mai`: True goes on with a search that did not get to the end, False starts from the beginning (BLUE); None (a stick, a file in
		/tmp, after an installation): a list that is not complete keeps what it has."""
		if retea:
			if self.cautareRetea is None:
				self.cautareRetea = P.cautare_ipk(list(self.locuriRetea))
		elif self.cautareFisiere is None:
			self.semnLocuriFisiere = L.semnLocuriFisiere()
			if mai:
				self.cautareFisiere = P.mai_cauta_ipk()
			elif mai is None and self.fisiereMai:
				self.cautareFisiere = P.mai_cauta_ipk(P.TIMP_CAUTARE_IPK)
			else:
				self.cautareFisiere = P.cautare_ipk()
		self.anuntatLent = False
		if not self.timerCautare.isActive():
			self.timerCautare.start(PAS_CAUTARE, False)
		self._semn()

	def _verificaCautari(self):
		"""from the main thread (eTimer), while waiting for a search: takes the result when the thread has finished"""
		gata = False
		noi = set()
		c = self.cautareFisiere
		if c is not None and c.gata:
			self.cautareFisiere = None
			noi = {f.cale for f in c.fisiere} - {f.cale for f in self.fisiere or ()}
			self.fisiere, self.fisiereTaiate, self.locuriRetea = c.fisiere, c.taiat, c.locuri_retea
			self.fisiereMai, self.locuriRamase = c.text_oprita(), c.locuri_ramase
			_jurnal('fisiere .ipk: %d%s in %.0f ms (fir separat); neterminate: %s; ascunse sarite: %d; locuri de retea sarite: %s%s' % (len(c.fisiere),
				' (taiate)' if c.taiat else '', c.durata * 1000, ', '.join(c.locuri_ramase) or 'niciunul', c.ascunse, ', '.join(c.locuri_retea) or 'niciunul',
				'; eroare: %s' % c.eroare if c.eroare else ''))
			gata = True
		c = self.cautareRetea
		if c is not None and c.gata:
			self.cautareRetea = None
			self.fisiereRetea = c.fisiere
			_jurnal('fisiere .ipk in retea (%s): %d in %.0f ms%s' % (', '.join(c.retea or ()), len(c.fisiere),
				c.durata * 1000, '; eroare: %s' % c.eroare if c.eroare else ''))
			gata = True
		asteptate = [c for c in (self.cautareFisiere, self.cautareRetea) if c is not None]
		if not asteptate:
			self.timerCautare.stop()
		elif not self.anuntatLent and any(P._ceas() - c.pornit > CAUTARE_LENTA for c in asteptate):
			# texts now say that a location is responding slowly
			self.anuntatLent = True
			gata = True
		if gata:
			if self.mesajStare == _t(MESAJ_CAUTA_FISIERE) and self.cautareFisiere is None or \
					self.mesajStare == _t(MESAJ_CAUTA_RETEA) and self.cautareRetea is None:
				self.mesajStare = ''          # the search it was talking about has finished
			self._arataFisiereGasite(noi)

	def _arataFisiereGasite(self, noi=()):
		self._semn()
		fel, obj, _x = self._selectat() if self._idFila() == 'fisiere' else (None, None, None)
		self._construiesteFile()
		if self._idFila() != 'fisiere':
			# only the number on the tab; the selected row in the open tab does not move
			self._deseneazaFile()
			return
		randuri = self._randuriFila('fisiere')
		i = None
		if fel == 'retea' and self.fisiereRetea and self.cautareRetea is None:
			# network search finished with its row selected: the first file found there
			i = next((k for k, r in enumerate(randuri) if r[0] == 'fisier' and r[1].retea), None)
		elif fel == 'mai' and any(r[0] == 'fisier' and r[1].cale in noi for r in randuri):
			i = next(k for k, r in enumerate(randuri) if r[0] == 'fisier' and r[1].cale in noi)
		elif fel in ('retea', 'mai'):
			i = next((k for k, r in enumerate(randuri) if r[0] == fel), None)
		elif fel == 'fisier':
			# the same file, after a search again (blue, after an installation)
			i = next((k for k, r in enumerate(randuri) if r[0] == 'fisier' and r[1].cale == obj.cale), None)
		if i is not None:
			self.pozitii['fisiere'] = i
		self._arataFila()

	def _sursa(self, nume):
		"""(short label, address, is HD Satelit) of a source from configuration"""
		return L.sursa(self.catalog, nume)

	def _sursaPachet(self, p):
		return L.sursaPachet(self.catalog, p)

	# ------------------------------------------------------------ drawing: tabs

	def _latimeFila(self, text):
		m = self.marimeFila
		return max(int(m * 4), int(len(text) * m * 0.56) + int(m * 1.6))

	def _deseneazaFile(self):
		self._instalateGata = None      # only for the list shown together with these tabs
		self._zoneMouseFile = []
		c = self.c
		h = self.inaltimeFile
		w = self.latimeFile
		margine = max(4, h // 8)
		hp = h - 2 * margine
		chenar = max(2, int(3 * _factor()))
		spatiu = max(8, int(self.marimeFila * 0.45))
		sageata = int(self.marimeFila * 1.2)
		texte = []
		for fid, eticheta, numar in self.file:
			texte.append(eticheta if numar is None or fid == 'cautare' else '%s  %d' % (eticheta, numar))
		# offset: the selected tab must be seen in full
		start = min(self.decalajFile, self.fila)
		while True:
			x = sageata if start > 0 else 0
			ultima = start - 1
			for k in range(start, len(texte)):
				lat = self._latimeFila(texte[k])
				rezerva = sageata if k < len(texte) - 1 else 0
				if x + lat + rezerva > w and k > start:
					break
				x += lat + spatiu
				ultima = k
			if self.fila <= ultima or start >= self.fila:
				break
			start += 1
		self.decalajFile = start
		e = [None]
		x = 0
		if start > 0:
			self._zoneMouseFile.append((0, sageata, max(0, self.fila - 1)))
			e.append(MultiContentEntryText(pos=(0, 0), size=(sageata, h), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
				text='<', color=c['eticheta'], color_sel=c['eticheta']))
			x = sageata
		for k in range(start, ultima + 1):
			lat = self._latimeFila(texte[k])
			activa = k == self.fila
			cautare = self.file[k][0] == 'cautare'
			fundal = c['brand'] if activa else (c['celula'] if cautare else c['pista'])
			culoare = c['alb'] if activa else (c['chihlimbar'] if cautare else c['text2'])
			_pastila(e, x, margine, lat, hp, texte[k], fundal, culoare, c['alb'] if activa else None, chenar)
			self._zoneMouseFile.append((x, min(w, x + lat), k))
			x += lat + spatiu
		if ultima < len(texte) - 1:
			self._zoneMouseFile.append((w - sageata, w, min(len(self.file) - 1, self.fila + 1)))
			e.append(MultiContentEntryText(pos=(w - sageata, 0), size=(sageata, h), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
				text='>', color=c['eticheta'], color_sel=c['eticheta']))
		self['file'].setList([e])

	def hdsGestMouse(self, fel, x=None, y=None, pasi=0, **optiuni):
		from Components.HdsMouseEcran import punctInWidget
		p = punctInWidget(self['file'], x, y)
		if p is None or fel not in ('clic', 'dublu', 'rotita'):
			return None
		rez = {'facut': 'nimic', 'ecran': type(self).__name__}
		if fel == 'rotita':
			for _i in range(min(abs(int(pasi)), 12)):
				self._mutaFila(1 if pasi > 0 else -1)
			rez.update(facut='derulare', rand=self.fila)
			return rez
		for stanga, dreapta, index in getattr(self, '_zoneMouseFile', ()):
			if stanga <= p[0] < dreapta:
				self.fila = index
				self.mesajStare = ''
				self._arataFila()
				rez.update(facut='ok', rand=index, nume=self._idFila())
				break
		return rez

	# ------------------------------------------------------------ drawing: list

	def _oDataPeRanduri(self, cheie, f):
		"""TAS2412A: what is worked out from the whole catalog (hundreds or thousands of packages) is worked out once for the rows shown, not at
		every step of the cursor and every row drawn. Any change of the catalog, filter, order or tab makes other rows (_arataFila)."""
		if self._tinute[0] is not self.randuri or self._tinute[1] is not self.catalog:
			self._tinute = (self.randuri, self.catalog, {})
		tinute = self._tinute[2]
		if cheie not in tinute:
			tinute[cheie] = f()
		return tinute[cheie]

	def _icoanaRand(self, fel, obj, cheie, marime, latura=None):
		"""TAS2412A: for an extension without an icon every drawing of its row went through all the plugins twice and tried its picture files again"""
		if fel in ('plugin', 'indisponibil') or fel == 'pachet' and getattr(obj, 'instalat', False):
			return self._oDataPeRanduri(('icoana', fel, id(obj), cheie, marime, latura), lambda: icoanaRand(fel, obj, cheie, marime, latura))
		return icoanaRand(fel, obj, cheie, marime, latura)

	def _descriereRand(self, fel, obj, extra):
		"""(icon, title, subtitle, badge, (background, text) of the badge, small text on the right); the network row belongs to
		the search of this screen, the others come from Components/HdsExtensiiLucru.py (the same in the web page)"""
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # PC tests with Components in sys.path.
			import HdsVarianteExtensii as V
		c = self.c
		if fel == 'mai':
			if self.cautareFisiere is not None:
				return ('fisier', _t('Se caută fișiere .ipk pe stick, pe disc și în /tmp'), _t('Lista se poate folosi între timp.'), _t('Se caută'),
					(c['chihlimbar'], c['intunecat']), '')
			return ('fisier', P.text_mai_cauta(), self.fisiereMai, None, None, '')
		if fel == 'retea':
			if self.cautareRetea is not None:
				sub = _t('Un dosar de rețea răspunde greu.') + ' ' if self.anuntatLent else ''
				return ('fisier', _t('Se caută în rețea'), sub + _t('Lista se poate folosi între timp.'), _t('Se caută'),
					(c['chihlimbar'], c['intunecat']), '')
			if self.fisiereRetea is not None:
				n = len(self.fisiereRetea)
				if not n:
					sub = _t('Niciun fișier .ipk în rețea')
				elif n == 1:
					sub = _t('Un fișier găsit în rețea')
				else:
					sub = _t('%d fișiere găsite în rețea') % n
				return ('fisier', _t('Caută din nou în rețea'), sub, None, None, '')
			return ('fisier', _t('Caută și în rețea'), _t('Dosarele de rețea nu se caută singure: pot răspunde greu.'), None, None, '')
		if fel == 'dosar':
			d = self._oDataPeRanduri(('rand', obj.cheie, obj.deschis, obj.numar), lambda: V.descriereRand(L, self.catalog, fel, obj, extra))
		else:
			d = V.descriereRand(L, self.catalog, fel, obj, extra)
		ic, titlu, subtitlu, insigna, culoare, mic = d
		return (ic, titlu, subtitlu, insigna, (c[culoare], c['intunecat']) if culoare else None, mic)

	def _randSectiune(self, titlu, numar):
		"""Title of a section from the feed: colored bar, text, and number; cannot be selected."""
		c = self.c
		W = self.latime
		H = self.inaltime
		f = W / 1100.0
		bara = max(4, int(8 * f))
		return [None, MultiContentEntryText(pos=(0, int(H * 0.28)), size=(bara, int(H * 0.44)), font=0, text='',
				backcolor=c['titlu'], backcolor_sel=c['titlu']),
			MultiContentEntryText(pos=(bara + int(14 * f), 0), size=(max(40, W - bara - int(70 * f)), H), font=0,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text='%s  (%d)' % (titlu, numar), color=c['titlu'], color_sel=c['titlu'])]

	def _rand(self, fel, obj, extra):
		if fel == 'sectiune':
			return self._randSectiune(obj, extra)
		c = self.c
		W = self.latime
		H = self.inaltime
		f = W / 1100.0
		cutie = min(int(88 * _factor()), H - 8)
		xIc = int(12 * f)
		xT = xIc + cutie + int(20 * f)
		dreapta = int(40 * f)          # scroll bar is drawn over the right edge of the row
		latDreapta = int(330 * f)
		latT = max(40, W - xT - latDreapta - dreapta - int(12 * f))
		ic, titlu, subtitlu, insigna, culori, mic = self._descriereRand(fel, obj, extra)
		e = [None]
		png = self._icoanaRand(fel, obj, ic, 88)
		if png is not None:
			pw, ph = _marime_pixmap(png)
			scara = min(1.0, float(cutie) / pw, float(H) / ph) if pw and ph else 0
			pw, ph = int(pw * scara), int(ph * scara)
			e.append(MultiContentEntryPixmapAlphaBlend(pos=(xIc + max(0, (cutie - pw) // 2), max(0, (H - ph) // 2)),
				size=(pw, ph), png=png, flags=BT_SCALE))
		v = RT_VALIGN_CENTER
		e.append(MultiContentEntryText(pos=(xT, int(H * 0.08)), size=(latT + (latDreapta if not insigna else 0), int(H * 0.46)), font=0,
			flags=RT_HALIGN_LEFT | v, text=titlu, color=c['text'], color_sel=c['alb']))
		e.append(MultiContentEntryText(pos=(xT, int(H * 0.54)), size=(latT + (latDreapta if not mic else 0), int(H * 0.38)), font=1,
			flags=RT_HALIGN_LEFT | v, text=subtitlu, color=c['text2'], color_sel=c['alb']))
		xD = W - dreapta - latDreapta
		if insigna:
			latI = min(latDreapta, int(len(insigna) * 13 * f) + int(36 * f))
			fundal, text = culori
			e.append(MultiContentEntryText(pos=(W - dreapta - latI, int(H * 0.14)), size=(latI, int(H * 0.36)), font=2,
				flags=RT_HALIGN_CENTER | v, text=insigna, color=text, color_sel=text, backcolor=fundal, backcolor_sel=fundal))
		if mic:
			e.append(MultiContentEntryText(pos=(xD, int(H * 0.56)), size=(latDreapta, int(H * 0.34)), font=3,
				flags=RT_HALIGN_RIGHT | v, text=mic, color=c['eticheta'], color_sel=c['alb']))
		return e

	# ------------------------------------------------------------ current tab

	def _cheieInstalata(self, rand):
		fel, obj, _extra = rand
		# Descriptors can share a directory or have no path. Reuse the tile
		# identity within this inventory; package and warning rows can be rebuilt.
		if fel == 'pachet':
			return fel, obj.nume
		if fel == 'indisponibil':
			return fel, obj.get('path')
		return self._cheieDala(fel, obj)

	def _arataFila(self, pastreaza=True):
		fid = self._idFila()
		# A web layout change while another tab is open shifts the indices:
		# section headers are present in the list but absent from the grid.
		if getattr(self, '_filaAratata', None) == 'instalate' and fid != 'instalate':
			self._selectieInstalate = self.grilaActiva, self._cheieInstalata(self._selectat())
		az = O.sortareExtensii(L) if fid == 'instalate' else False
		dupaPlugin = fid == 'instalate' and (az or getattr(self, '_sortareAratata', False))
		id_ = O.identitateExtensie(L, self._selectat(), self.pluginuri) if pastreaza and dupaPlugin and getattr(self, '_filaAratata', None) == fid else ''
		# the remembered row is read before setList: setList announces a selection change (_onChange), which wrote in
		# positions[new tab] the row selected in the previous tab (the first entry into a tab did not start at the top)
		i = self.pozitii.get(fid, 0) if pastreaza else 0
		# DAL0912A: Installed tab as tiles (grid) or list; the selected row is remembered before the change
		self._puneGrila(self._grilaPentru(fid))
		self.randuri = self._randuriFila(fid)
		if fid == 'instalate' and self._selectieInstalate is not None:
			grila, cheie = self._selectieInstalate
			self._selectieInstalate = None
			if pastreaza and grila != self.grilaActiva:
				i = next((k for k, r in enumerate(self.randuri) if self._cheieInstalata(r) == cheie), i)
		if id_:
			i = next((k for k, r in enumerate(self.randuri) if O.identitateExtensie(L, r, self.pluginuri) == id_), i)
		self._filaAratata = fid
		self._sortareAratata = az
		if self.grilaActiva and self.randuri:
			r = self.randuri[max(0, min(i, len(self.randuri) - 1))]
			self.dalaAleasa = self._cheieDala(r[0], r[1])
		self._lista().setList(list(self.randuri))
		self._deseneazaFile()
		if self.randuri:
			i = max(0, min(i, len(self.randuri) - 1))
			# the cursor does not stay on a section title: its text has the color of the selected row, so the row would appear empty
			while i < len(self.randuri) - 1 and self.randuri[i][0] == 'sectiune':
				i += 1
			self._lista().moveToIndex(i)
		if not self.randuri or (fid == 'fisiere' and not any(r[0] == 'fisier' for r in self.randuri)):
			self['gol'].setText(self._textGol(fid))
			self['gol'].show()
		else:
			self['gol'].hide()
		self._laSchimbare()

	def _textGol(self, fid):
		if fid == 'limbi':
			return _t('Nu sunt pachete de limbă în lista receptorului.')
		surse = self.catalog.configurare.surse
		if fid == 'disponibile':
			text = L.textGolDisponibile(self.catalog)
			if text:
				return text
		if fid == 'instalate':
			# 0.2.6: here are only the extensions put by the user; image functions are in the menu
			return _('Nu ai extensii instalate. Funcțiile imaginii sunt în meniu; extensii noi adaugi din celelalte file, cu '
				'Stânga și Dreapta.')
		if fid == 'cautare':
			return _t('Nimic nu se potrivește cu „%s”. Galben: altă căutare. EXIT: înapoi.') % self.cautare
		if fid == 'fisiere':
			if self.cautareFisiere is not None:
				return _t('Se caută fișiere .ipk pe stick, pe disc și în /tmp.') + ('\n' + _t('Un stick sau un disc răspunde greu.') if self.anuntatLent else '')
			return self.fisiereMai or _t(L.TEXT_FARA_FISIERE)
		if not surse:
			return _t('No extension source is configured. Add one with the green key.')
		return _t('Nimic aici.')

	def _selectat(self):
		cur = self._lista().getCurrent()
		if not cur:
			return None, None, None
		return cur[0], cur[1], cur[2]

	def _laSchimbare(self):
		self._derulareGrila()
		fid = self._idFila()
		if self.randuri:
			self.pozitii[fid] = self._lista().getSelectionIndex()
		fel, obj, extra = self._selectat()
		if fel == 'plugin':
			try:
				from Components.HdsCodPregatit import pregatestePlugin
				pregatestePlugin(obj)
			except Exception:
				pass
		self._detalii(fel, obj, extra)
		self._taste(fel, obj, extra)
		self._stare()

	def _setCuloare(self, nume, cheie):
		try:
			self[nume].instance.setForegroundColor(gRGB(self.c[cheie]))
		except Exception:
			pass

	def _poateAscundeExtensia(self, rand):
		return (rand[0] == 'plugin' and self._idFila() == 'instalate' and not self.cautare
			and bool(L.idRand(rand)))

	def _detalii(self, fel, obj, extra):
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # PC tests with Components in sys.path.
			import HdsVarianteExtensii as V
		if fel == 'retea':
			# the network row belongs to the search of this screen; the others come from Components/HdsExtensiiLucru.py
			d = {'icoana': None, 'titlu': '', 'insigna': '', 'culoare': 'eticheta', 'etichete': [], 'valori': [],
				'descriere': '', 'indiciu': ''}
			locuri = self.locuriRetea[:4]
			d['etichete'] = [_t('Locul')] + [''] * (len(locuri) - 1)
			d['valori'] = locuri
			titlu, sub = self._descriereRand(fel, obj, extra)[1:3]
			if self.cautareRetea is not None:
				d.update(insigna=_t('Se caută acum'), culoare='chihlimbar', indiciu=_t('Stânga și Dreapta schimbă fila'))
			else:
				d.update(insigna=sub if self.fisiereRetea is not None else _t('Dosare de rețea'), culoare='eticheta',
					indiciu=_t('OK caută în rețea'))
			d.update(icoana='fisier', titlu=titlu, descriere=_t('Dosarele de rețea (un calculator sau un NAS) nu se caută '
				'singure: unul care nu răspunde ar ține lista pe loc. Cu OK se caută și în ele, iar lista se poate '
				'folosi între timp.'))
		elif fel == 'mai':
			locuri = list(self.locuriRamase[:4])
			ic, titlu, sub, insigna = self._descriereRand(fel, obj, extra)[:4]
			d = {'icoana': ic, 'titlu': titlu, 'insigna': insigna or '', 'culoare': 'chihlimbar', 'etichete': [_t('Locul')] + [''] * (len(locuri) - 1),
				'valori': locuri, 'descriere': sub, 'indiciu': _t('Stânga și Dreapta schimbă fila') if insigna else _t('OK caută')}
		else:
			if fel == 'dosar':
				d = dict(self._oDataPeRanduri(('detalii', obj.cheie, obj.deschis, obj.numar), lambda: V.detalii(L, self.catalog, fel, obj, extra)))
			else:
				d = V.detalii(L, self.catalog, fel, obj, extra)
			if self._poateAscundeExtensia((fel, obj, extra)) and not self._sortareAratata:
				d['indiciu'] = ' · '.join(x for x in (d['indiciu'], _t('MENU mută sau ascunde')) if x)
			if self._idFila() == 'instalate' and self.grilaGata:
				# DAL0912A: key 0 (list / tiles) and, on tiles, tab keys
				parti = [d['indiciu']] + ([_t('CH+/CH- schimbă fila'), _t('0 listă')] if self.grilaActiva else [_t('0 dale')])
				d['indiciu'] = ' · '.join(x for x in parti if x)
		ptr = self._icoanaRand(fel, obj, d['icoana'], 160) if d['icoana'] else None
		try:
			if ptr is not None:
				inst = self['dIcoana'].instance
				if not hasattr(self, 'chenarIcoana'):
					self.chenarIcoana = (inst.position(), inst.size())
				poz, cutie = self.chenarIcoana
				pw, ph = _marime_pixmap(ptr)
				scara = min(float(cutie.width()) / pw, float(cutie.height()) / ph) if pw and ph else 1
				pw, ph = max(1, int(pw * scara)), max(1, int(ph * scara))
				inst.move(ePoint(poz.x() + (cutie.width() - pw) // 2, poz.y() + (cutie.height() - ph) // 2))
				inst.resize(eSize(pw, ph))
				inst.setScale(1)
				inst.setPixmap(ptr)
				self['dIcoana'].show()
			else:
				self['dIcoana'].hide()
		except Exception:
			pass
		self['dTitlu'].setText(d['titlu'])
		# badge has a single row (noWrap): full, scrolls when it does not fit (lib/gui/elabel.h)
		self['dInsigna'].setText(P._curat(d['insigna'], 400).replace('\n', ' '))
		self._setCuloare('dInsigna', d['culoare'])
		self['dEtichete'].setText('\n'.join(d['etichete']))
		self.nValori = _puneValori(self, 'dValori', d['valori'], 30)
		self._asazaDescrierea(P._curat(d['descriere'], 1500))
		self['dIndiciu'].setText(d['indiciu'])

	def _asazaDescrierea(self, text):
		"""The description on the right moves under the last shown detail row (with fewer rows, more text rows fit). If
		it still does not fit, the full description is seen on pages that change themselves (_pageDescription,
		_nextPage): the first is placed now, the next only when its turn comes, so moving the cursor costs as much
		as a single page. Height is measured with the widget font (eLabel.calculateSize, with rows broken as on the
		screen)."""
		w = self['dDescriere']
		inst = getattr(w, 'instance', None)
		loc = getattr(self, 'locDescriere', None)
		self._opresteDescrierea()
		if inst is None or loc is None:
			w.setText(text)
			return
		x, y, latime, inaltime, yEtichete = loc
		jos = y + inaltime
		sus = y
		try:
			sus = self._josDetalii(yEtichete)
			inst.move(ePoint(x, sus))
			inst.resize(eSize(latime, max(1, jos - sus)))
		except Exception as eroare:
			print('[HdsExtensii] locul descrierii: %s' % eroare)
			sus = y

		# calculateSize gives the size of the placed letters, without the gap above the first row: a small margin, so the letters
		# with tails of the last row are not cut
		marja = max(4, int(8 * _factor()))

		def incape(t):
			inst.setText(t)
			return inst.calculateSize().height() <= jos - sus - marja
		try:
			pagina, rest = _paginaDescriere(text, incape, True)
		except Exception as eroare:
			print('[HdsExtensii] descrierea: %s' % eroare)
			pagina, rest = text, ''
		w.setText(pagina)
		if rest:
			self.paginiDescriere = [pagina]
			self.restDescriere = rest
			self.paginaDescriere = 0
			self.incapeDescriere = incape
			self._timerDescriere().start(_timpPagina(pagina), True)

	def _josDetalii(self, yEtichete):
		"""the y under the detail rows (labels and their values), with the space before the description; without rows, their
		beginning. calculateSize gives only the letter box, so an empty row from the tail is not counted: the
		label column can have fewer rows with letters than the values (network locations: "Location" and then
		empty labels), that is why both are measured and the largest bottom margin is taken."""
		if not self['dEtichete'].getText():
			return yEtichete
		jos = yEtichete + self['dEtichete'].instance.calculateSize().height()
		try:
			v = self['dValori']
			if getattr(self, 'nValori', 0):
				rand = self['dValori0'].instance.size().height()
				jos = max(jos, v.instance.position().y() + self.nValori * rand)
			elif v.getText() and v.instance is not None:
				jos = max(jos, v.instance.position().y() + v.instance.calculateSize().height())
		except (KeyError, AttributeError) as eroare:
			print('[HdsExtensii] valorile detaliilor: %s' % eroare)
		return jos + max(8, int(18 * _factor()))

	def _timerDescriere(self):
		t = getattr(self, 'timerPagini', None)
		if t is None:
			t = eTimer()
			t.callback.append(self._paginaUrmatoare)
			self.timerPagini = t
		return t

	def _opresteDescrierea(self):
		t = getattr(self, 'timerPagini', None)
		if t is not None:
			t.stop()
		self.paginiDescriere = []
		self.restDescriere = ''
		self.paginaDescriere = 0
		self.incapeDescriere = None

	def _paginaUrmatoare(self):
		"""next page of the description (from clock): one already placed or, the first time, placed now; after the last, the first"""
		pagini = getattr(self, 'paginiDescriere', None)
		if not pagini:
			return
		k = self.paginaDescriere + 1
		if k >= len(pagini):
			if self.restDescriere and self.incapeDescriere is not None:
				try:
					pagina, self.restDescriere = _paginaDescriere(self.restDescriere, self.incapeDescriere, False)
				except Exception as eroare:
					print('[HdsExtensii] pagina descrierii: %s' % eroare)
					pagina, self.restDescriere = '', ''
				if pagina:
					pagini.append(pagina)
				else:
					k = 0
			else:
				k = 0
		if k >= len(pagini):
			k = 0
		self.paginaDescriere = k
		self['dDescriere'].setText(pagini[k])
		self._timerDescriere().start(_timpPagina(pagini[k]), True)

	def _varstaLista(self, nume):
		return L.varstaLista(self.catalog, nume)

	def _taste(self, fel, obj, extra):
		if fel == 'retea':
			rosu, verde = '', N_('Caută în rețea') if self.cautareRetea is None else ''
		elif fel == 'mai':
			rosu, verde = '', N_('Continuă') if self.cautareFisiere is None else ''
		else:
			rosu, verde = L.taste(self.catalog, fel, obj, extra, self.pluginuri)
		if self._idFila() == 'actualizari' and self.randuri:
			verde = N_('Actualizează toate')
		# key names remain keys (L.keys); they are translated on display
		# green: Feed sources, wherever the row opens with OK (Eduard, 04.11.2026)
		if self._idFila() == 'surse':
			verde = N_('Adaugă feed')
		elif self._idFila() != 'fisiere':
			verde = L.ETICHETA_SURSE
		# red does not sit idle (Eduard, 04.11.2026): updates what has a new version; where the row cannot be deleted, in Installed
		# it updates everything, if there is anything
		if fel in ('plugin', 'indisponibil') and extra is not None and extra.actualizare:
			rosu = N_('Actualizează')
		elif not rosu and L.filtruActiv(self.filtru, self._idFila()):
			rosu = N_('Arată tot')
		elif not rosu and self._idFila() == 'instalate' and self._oDataPeRanduri('actualizari', lambda: bool(self.catalog.actualizari())):
			rosu = N_('Actualizează tot')
		self['key_red'].setText(_t(rosu))
		self['key_green'].setText(_t(verde))
		fid = self._idFila()
		if fid == 'fisiere':
			self['key_blue'].setText(_t('Caută fișiere'))
		elif fid == 'surse':
			self['key_blue'].setText(_t('Descarcă lista'))
		else:
			self['key_blue'].setText(_t('Filtrează'))
		try:
			from Components.HdsMarireText import semneTaste
			semneTaste(self)
		except ImportError:  # PC tests
			pass

	def _stare(self):
		if self.descarca is not None:
			return
		if self.mesajStare:
			self['stare'].setText(self.mesajStare)
			self._setCuloare('stare', self.culoareStare)
			return
		conf = self.catalog.configurare
		fid = self._idFila()
		# safe mode (Components/HdsModSigur): on the extension tab on the receiver, the phrase about those stopped, alone,
		# so it is not cut (the row has noWrap)
		if fid == 'instalate':
			mod_sigur = _textModSigur()
			if mod_sigur:
				self['stare'].setText(mod_sigur)
				self._setCuloare('stare', 'chihlimbar')
				return
		parti = []
		culoare = 'eticheta'
		filtru = ''
		if fid not in ('fisiere', 'surse') and L.areFiltru(fid) and L.filtruActiv(self.filtru, fid):
			filtru = self._oDataPeRanduri(('filtru', fid), lambda: L.textStareFiltru(self.catalog, L.randuri(self.catalog, fid, self.pluginuri, plugins,
				self.cautare), self.filtru, fid))
		if filtru:
			parti.append(filtru)
			culoare = 'chihlimbar'
		if fid == 'fisiere':
			if self.cautareFisiere is not None:
				parti.append(_t('Se caută fișiere .ipk pe stick, pe disc și în /tmp'))
				culoare = 'chihlimbar'
			elif self.cautareRetea is not None:
				parti.append(_t('Se caută fișiere .ipk în rețea'))
				culoare = 'chihlimbar'
			elif self.fisiereMai:
				parti.append(self.fisiereMai)
				culoare = 'chihlimbar'
			else:
				parti.append(_t('Fișiere .ipk de pe stick, de pe disc și din /tmp') + (' ' + _t('și din rețea') if self.fisiereRetea is not None else ''))
			if self.anuntatLent and (self.cautareFisiere is not None or self.cautareRetea is not None):
				parti.append(_t('un loc răspunde greu'))
			elif self.fisiereTaiate and not self.fisiereMai:
				parti.append(_t('cele mai noi %d') % len(self.fisiere or ()))
		elif fid == 'surse':
			n = L.numarSurse(self.catalog)
			parti.append(_t('%d feeduri') % n if n != 1 else _t('un feed'))
		elif fid == 'cautare':
			parti.append(_t('Rezultatele căutării'))
		elif fid == 'instalate':
			# The narrow details hint can scroll off screen. Show the actual menu path above the list or grid.
			if self._poateAscundeExtensia(self._selectat()):
				parti.insert(0, 'MENU > ' + _t(L.TEXTE_ORDINE['ascunde']))
			# plugins hidden with MENU (0.7.5): how many there are and how to bring them back
			ascunse = L.nrAscunse(self.pluginuri, plugins)
			if ascunse:
				parti.append(_t('%d ascunse, MENU le arată') % ascunse if ascunse != 1 else _t('una ascunsă, MENU o arată'))
		if fid not in ('fisiere',):
			if not conf.surse:
				parti.append(_t('niciun feed'))
			elif not self.catalog.surse_cu_lista:
				parti.append(_t('lista nu a fost descărcată încă'))
			else:
				parti.append(_t('lista din %s') % P.text_varsta(self.catalog.varsta_liste))
		if not opkgProgram():
			parti.append(_t('instalarea nu este disponibilă în această imagine'))
		elif getattr(plugins, 'restartRequired', False):
			self['stare'].setText(' · '.join([_t('Extensiile noi apar după repornirea interfeței')] + parti))
			self._setCuloare('stare', 'chihlimbar')
			return
		text = ' · '.join(parti)
		self['stare'].setText(text[:1].upper() + text[1:])
		self._setCuloare('stare', culoare)

	# ------------------------------------------------------------ list download (opkg update), in the background

	def _descarcaAutomat(self):
		if not self.catalog.configurare.surse or not opkgProgram():
			return
		acum = time.time()
		# at most once an hour, and when there is no list yet: without network, otherwise each opening started opkg
		# update again and the installation from the stick waited every time for its end (blue starts it anytime)
		ultima = L.STARE['ultima_descarcare']
		if ultima and 0 <= acum - ultima < DESCARCARE_AUTOMATA:
			return
		# Time from the catalog survives interface restart. A list brought recently by
		# another page or before the restart does not yet request an opkg update.
		# A new source must, however, be downloaded, even if another list is fresh.
		lista = self.catalog.varsta_liste
		surse = {n for n, _adresa in self.catalog.configurare.surse}
		if lista and 0 <= acum - lista < DESCARCARE_AUTOMATA and surse.issubset(self.catalog.surse_cu_lista):
			return
		self._descarcaLista(cerut=False)

	def _descarcaLista(self, cerut=True):
		if self.descarca is not None:
			return
		# requested by the user (OK or blue): at the end, what the list contains (0.6.6); the automatic one at opening, no
		self.descarcareCeruta = cerut
		self.inainteDescarcare = L.instantaneu(self.catalog)
		if _descarcareRamasa():
			self._mesaj(_t('Lista se descarcă deja. Încearcă din nou peste un minut.'), 'chihlimbar')
			return
		if not self.catalog.configurare.surse:
			self._mesaj(_t('No extension source is configured. Add one with the green key.'), 'chihlimbar')
			return
		if not opkgProgram():
			self._mesaj(_t('Instalarea extensiilor nu este disponibilă în această imagine.'), 'chihlimbar')
			return
		self.mesajStare = ''
		self.liniiDescarcare = []
		self.descarca = IpkgComponent()
		self.descarca.addCallback(self._evenimentDescarcare)
		self['stare'].setText(_t('Se descarcă lista de extensii'))
		self._setCuloare('stare', 'chihlimbar')
		self._semn()
		# started and kept in Components/HdsExtensiiLucru.py (time of last download, log, web page sees it)
		L.pornesteDescarcarea(self.descarca, inainte=self.inainteDescarcare)

	def _evenimentDescarcare(self, eveniment, parametru):
		if eveniment == IpkgComponent.EVENT_LINE:
			nota = L.notaImagine(parametru)
			if nota is not None:
				# OPK1: a dead foreign source skipped, or waiting for another opkg: on the status line while it runs
				self['stare'].setText(nota)
				return
			self.liniiDescarcare.append(parametru)
		elif eveniment == IpkgComponent.EVENT_DONE:
			d, self.descarca = self.descarca, None
			if d is not None:
				d.removeCallback(self._evenimentDescarcare)
			self._semn()
			if parametru != 0 and L.rezervaAsteapta():
				# moneasoftware.com did not respond, and the external plugin source switched to the backup server (the guard
				# in HdsExtensiiLucru.pornesteDescarcarea, before this listener): the list is downloaded again from there. The screen
				# shows what is happening and tracks the second download as its own (_preiaRezerva); the result window,
				# if the user requested the list, appears after it.
				self.liniiCazute = list(self.liniiDescarcare)
				self._mesaj(_t('Serverul principal nu răspunde. Lista se descarcă de pe serverul de rezervă.'), 'chihlimbar')
				self._arataFila()
				L.laRezerva(self._preiaRezerva)
				return
			# PLG1512A (15.12.2026, Eduard 11:29: plugin list in minutes): the lists came out byte-for-byte identical to the
			# displayed catalog (the feed has not changed since the last download, the usual case): the catalog remains,
			# only the list time changes; on Zgemma H8.2H the second read took 8 s (warm) and 20 s (first opening).
			dupa = L.listeNeschimbate(self.catalog, self.semnCatalog)
			if dupa is not None:
				self.catalog.varsta_liste = dupa['varsta']
				self.semnCatalog = dupa['semn']
				_jurnal('lista descarcata e aceeasi: catalogul nu se mai citeste inca o data')
				self._dupaListaDescarcata(parametru)
				return
			self._recitesteCatalog(lambda: self._dupaListaDescarcata(parametru))

	def _dupaListaDescarcata(self, parametru):
		# OPK1: the dead foreign sources skipped by this download stay named on the status line
		sarite = L.noteSarite()
		if parametru == 0 and sarite:
			self._mesaj(' '.join(sarite), 'chihlimbar')
		elif parametru == 0:
			self.mesajStare = ''
		else:
			motiv = P.motiv_eroare(self.liniiDescarcare)
			if sarite:
				motiv = ' '.join(sarite) + ' ' + motiv
			if self.catalog.surse_cu_lista:
				motiv += ' ' + _t('Se folosește lista din %s.') % P.text_varsta(self.catalog.varsta_liste)
			self._mesaj(motiv, 'chihlimbar')
		self._arataFila()
		if getattr(self, 'descarcareCeruta', False):
			self.descarcareCeruta = False
			stare = {'cod': parametru, 'motiv': '' if parametru == 0 else P.motiv_eroare(self.liniiDescarcare)}
			self.session.open(MessageBox, L.textDescarcare(self.catalog, stare, self.inainteDescarcare),
				type=MessageBox.TYPE_INFO if parametru == 0 else MessageBox.TYPE_WARNING)

	def _preiaRezerva(self, d):
		"""Second download, from the external feed backup server (HdsExtensiiLucru.treciPeRezerva), tracked as a screen
		download: the spinner moves, and at the end the catalog, message, and requested window appear as usual. d=None: it did
		not start (another opkg job is running), so the reason for the first download remains."""
		if d is None or self.descarca is not None:
			if self.descarca is None:
				motiv = P.motiv_eroare(getattr(self, 'liniiCazute', []))
				if self.catalog.surse_cu_lista:
					motiv += ' ' + _t('Se folosește lista din %s.') % P.text_varsta(self.catalog.varsta_liste)
				self._mesaj(motiv, 'chihlimbar')
				self.descarcareCeruta = False
			return
		self.liniiDescarcare = []
		self.descarca = d
		d.addCallback(self._evenimentDescarcare)
		self._mesaj(_t('Se descarcă lista de extensii de pe serverul de rezervă'), 'chihlimbar')
		self._semn()

	def _mesaj(self, text, culoare='eticheta'):
		self.mesajStare = text
		self.culoareStare = culoare
		self['stare'].setText(text)
		self._setCuloare('stare', culoare)

	def _semn(self):
		"""the spinner moving below the status line: while the list is downloading or .ipk files are being searched."""
		if self.catalogPrimaCitire is not None or self.descarca is not None or self.cautareFisiere is not None or self.cautareRetea is not None:
			if not self.timerSemn.isActive():
				self._pornesteSemn()
		else:
			self._opresteSemn()

	def _pornesteSemn(self):
		if self.pozSemn is None:
			return
		self.pasSemn = 0
		self['pista'].show()
		self['semn'].show()
		self.timerSemn.start(40, False)

	def _opresteSemn(self):
		self.timerSemn.stop()
		self['semn'].hide()
		self['pista'].hide()

	def _miscaSemn(self):
		self.pasSemn += 1
		import math
		t = (1 - math.cos(self.pasSemn * math.pi / 30.0)) / 2.0     # du-te vino lin, 2,4 s
		cale = max(0, self.latimePista - self.latimeSemn)
		try:
			self['semn'].instance.move(ePoint(self.pozSemn.x() + int(cale * t), self.pozSemn.y()))
		except Exception:
			self.timerSemn.stop()

	# ------------------------------------------------------------ keys

	def _nimic(self):
		pass

	def _muta(self, miscare):
		if not self.file:
			return
		# the message in the status line (a refusal, a reason) is tied to the row it appeared on: it clears when you select
		# a different row (previously it remained until the tab changed). Only with navigation keys: setList also announces
		# a selection change (row 0, then the remembered one), and a message placed right then (end of download) must remain.
		inainte = self._lista().getSelectionIndex()
		miscare()
		self._treciPesteSectiune(inainte)
		if self.mesajStare and self._lista().getSelectionIndex() != inainte:
			self.mesajStare = ''
			self._stare()

	def _treciPesteSectiune(self, inainte):
		"""The cursor does not stay on a section title: it moves further in the same direction; at the end of the list, it stays where it was."""
		lista = self._lista()
		acum = lista.getSelectionIndex()
		if self._selectat()[0] != 'sectiune':
			return
		pas = 1 if acum >= inainte else -1
		i = acum + pas
		while 0 <= i < len(self.randuri):
			if self.randuri[i][0] != 'sectiune':
				lista.moveToIndex(i)
				return
			i += pas
		lista.moveToIndex(inainte)

	def keyUp(self):
		self._muta(self._lista().up)

	def keyDown(self):
		self._muta(self._lista().down)

	def keyPaginaSus(self):
		self._muta(self._lista().pageUp)

	def keyPaginaJos(self):
		self._muta(self._lista().pageDown)

	def keyCanalPlus(self):
		# DAL0912A: in the grid (Installed tab on tiles) the next tab, because there Left/Right moves the tile; in tabs that remain
		# lists, it is still page-based, as before (on Viper CH/PAGE is the only page key), and tabs are still navigated
		# with Left/Right.
		if self.grilaActiva:
			self._mutaFila(1)
		else:
			self.keyPaginaSus()

	def keyCanalMinus(self):
		if self.grilaActiva:
			self._mutaFila(-1)
		else:
			self.keyPaginaJos()

	def _mutaInGrila(self, pas):
		from enigma import eListbox
		inst = self['grila'].instance
		self._muta(lambda: inst.moveSelection(eListbox.moveLeft if pas < 0 else eListbox.moveRight))

	def keyComutaAspect(self):
		"""0 key (and MENU in Installed): Extensions from list to tiles and vice versa, remembered in settings
		(Components/HdsExtensiiDale.comuta). The selected row remains selected."""
		if not self.grilaGata:
			self._mesaj(_t('Dalele nu se pot arăta cu tema aleasă.'), 'chihlimbar')
			return
		fel, obj, _x = self._selectat()
		self.aspect = DL.comuta(meniu=aspectMeniuVazut())
		self._aplicaAspect(fel, obj)
		self._mesaj(_t('Extensiile se văd acum ca dale. Tasta 0: listă.') if self.aspect == 'dale' else
			_t('Extensiile se văd acum ca listă. Tasta 0: dale.'), 'eticheta')

	def _aplicaAspect(self, fel=None, obj=None):
		self.dalaAleasa = None
		self._arataFila()
		self._alegeRand(fel, obj)

	def _mutaFila(self, pas):
		n = len(self.file)
		if not n:
			return
		self.fila = (self.fila + pas) % n
		self.mesajStare = ''
		self._arataFila()

	def _ajutorOrizontal(self, pas):
		if self.grilaActiva and self.randuri:
			return [_t('Dala din stânga') if pas < 0 else _t('Dala din dreapta'), _t('CH+/CH- schimbă fila')]
		return _t('Fila din stânga') if pas < 0 else _t('Fila din dreapta')

	def keyLeft(self):
		# DAL0912A: on tiles Left/Right moves the selected tile (tabs: CH+/CH-); an empty grid changes the tab, like a list.
		if self.grilaActiva and self.randuri:
			self._mutaInGrila(-1)
			return
		self._mutaFila(-1)

	def keyRight(self):
		if self.grilaActiva and self.randuri:
			self._mutaInGrila(1)
			return
		self._mutaFila(1)

	def keyCancel(self):
		if self._idFila() == 'cautare' or self.cautare:
			self._iesiDinCautare()
			return
		if self._idFila() == 'surse' and self.filaInitiala != 'surse':
			self._inchideSurse()
			return
		self.close()

	def keyOk(self):
		if not self.file:
			return
		fel, obj, extra = self._selectat()
		if fel == 'dinfisier':
			from Components.HdsIpkDosare import enabled
			if enabled():
				from Screens.HdsIpkDosare import HdsIpkDosare
				self.session.openWithCallback(self._ipkAles, HdsIpkDosare)
			else:
				self._deschideFila('fisiere')
			return
		if fel == 'plugin':
			self._pornestePlugin(obj)
		elif fel == 'indisponibil':
			v = L.variantaDinFeed(self.catalog, obj, extra)
			if v is not None:
				self._planInstalare(v)
			else:
				self._arataMotiv(obj)
		elif fel == 'pachet':
			if getattr(obj, 'plugin_lipsa', False) and not obj.se_poate_instala:
				self._deschideFila('fisiere')
			elif extra == 'repornire':
				self._reporneste()
			elif obj.actualizare:
				self._planActualizare([obj])
			elif not obj.instalat and (obj.se_poate_instala or obj.python2):
				# a package only for Python 2: window with the reason and the replacement (0.6.8).
				self._planInstalare(obj)
			elif obj.instalat:
				plugin = self._pluginPentru(obj)
				motiv = L.indisponibilPachet(self.catalog, plugins, obj) if plugin is None else None
				if plugin is not None:
					self._pornestePlugin(plugin)
				elif motiv is not None:
					self._arataMotiv(motiv)
				else:
					self._deschideFaraPlugin(obj)
		elif fel == 'fisier':
			self._planFisier(obj)
		elif fel == 'retea':
			self._cautaInRetea()
		elif fel == 'mai':
			self._cautaMai()
		elif fel == 'adauga':
			self._adaugaSursa()
		elif fel == 'actualizeaza':
			self._actualizeazaTot()
		elif fel == 'pluginsurse':
			self.surseDeschise = False
			self.cautare = obj.titlu
			self.filaDinaintea = 'instalate'
			self._construiesteFile()
			self.fila = 0
			self._arataFila()
		elif fel in ('sursa', 'feed'):
			self._descarcaLista()
		elif fel == 'filtru':
			self._alegeFiltru()
		elif fel == 'dosar':
			self._comutaDosar(obj)

	def _comutaDosar(self, d):
		"""OK on a folder in Available: opens or closes it; the cursor remains on the folder row."""
		fid = self._idFila()
		self.dosare[d.cheie] = not d.deschis
		randuri = self._randuriFila(fid)
		i = next((k for k, r in enumerate(randuri) if r[0] == 'dosar' and r[1].cheie == d.cheie), 0)
		self.pozitii[fid] = i
		self._arataFila()

	def _alegeFiltru(self):
		"""The filter selection window (feeds and, in mixed tabs, types, with the number of packages), the same as
		the scanners (group titles cannot be selected)."""
		fid = self._idFila()
		toate = L.randuri(self.catalog, fid, self.pluginuri, plugins, self.cautare)
		alegeri = L.alegeriEcran(self.catalog, toate, fid)
		ales = [i for i, (_t_, a) in enumerate(alegeri) if a == ('feed', self.filtru.get('feed') or '')]
		from Screens.ScanerCablu import AlegereDinLista
		self.session.openWithCallback(self._dupaFiltru, AlegereDinLista, title=_t('Filtrul listei'), list=alegeri,
			selection=ales[0] if ales else 0)

	def _dupaFiltru(self, rand=None):
		if not rand or rand[1] is None:
			return
		self.filtru = L.aplicaAlegere(self.filtru, rand[1])
		self.dosare = {}
		self.pozitii[self._idFila()] = 0
		self._arataFila(pastreaza=False)

	def keyVerde(self):
		if not self.file:
			return
		if self._idFila() == 'surse':
			self._alegeAdaugare()
			return
		if self._idFila() != 'fisiere':
			self._deschideFila('surse')
			return
		fel, obj, extra = self._selectat()
		inl, stare = L.inlocuitorRand(self.catalog, fel, obj, extra)
		if stare == 'instalabil':
			# package or file only for Python 2: green installs the replacement for Python 3 (0.6.8) directly.
			self._planInstalare(inl)
			return
		if self._idFila() == 'actualizari' and self.randuri:
			# all updates (like MENU and as on the web page), even when the filter shows only a part.
			self._planActualizare(self.catalog.actualizari())
		elif fel == 'plugin' and extra is not None and extra.actualizare:
			self._planActualizare([extra])
		else:
			self.keyOk()

	def _alegeAdaugare(self):
		"""Add feed: manual (name and address) or automatic (the feed plugin from Monea Software); Eduard, 04.11.2026."""
		self.session.openWithCallback(self._dupaAlegereAdaugare, MessageBox, '', type=MessageBox.TYPE_YESNO, titlu=_t('Adaugă feed'),
			list=[(_t('Adaugă manual'), 'manual'), (_t('Adaugă automat'), 'automat')])

	def _dupaAlegereAdaugare(self, alegere=None):
		if alegere not in ('manual', 'automat'):
			return
		if alegere == 'manual':
			self._adaugaSursa()
			return
		p = self.catalog.pachete.get(L.PACHET_FEEDURI)
		if p is None:
			self._mesaj(_t('Pluginul de feeduri din Monea Software nu e încă disponibil.'), 'chihlimbar')
		elif p.instalat:
			self._mesaj(_t('Pluginul de feeduri e deja instalat.'), 'bun')
		else:
			self._planInstalare(p)

	def _reporneste(self):
		# from the list (OK or green on a "After reboot" row) it asks first: TryQuitMainloop only asks when something is
		# being recorded, otherwise a press on OK would stop the TV immediately.
		self.session.openWithCallback(self._reporneste2, MessageBox,
			_t('Repornești interfața acum?\nExtensiile noi apar după repornire. Imaginea revine în mai puțin de un minut.'),
			type=MessageBox.TYPE_YESNO, default=False)

	def _reporneste2(self, da):
		if da:
			from Screens.Standby import TryQuitMainloop
			self.session.open(TryQuitMainloop, 3)

	def keyRosu(self):
		if not self.file:
			return
		fel, obj, extra = self._selectat()
		if fel in ('plugin', 'indisponibil') and extra is not None and extra.actualizare:
			self._planActualizare([extra])
		elif fel in ('plugin', 'indisponibil') and extra is not None and extra.se_poate_sterge:
			self._planStergere(extra)
		elif fel == 'indisponibil' and obj.get('fel') == 'copie_dubla':
			self._stergeCopia(obj)
		elif fel == 'pachet' and obj.se_poate_sterge:
			self._planStergere(obj)
		elif fel == 'sursa' and self.catalog.configurare.e_a_utilizatorului(obj[0]):
			self._stergeSursa(obj[0])
		elif L.filtruActiv(self.filtru, self._idFila()):
			self.filtru = L.filtruGol()
			self.dosare = {}
			self._arataFila()
		elif self._idFila() == 'instalate' and self.catalog.actualizari():
			self._actualizeazaTot()

	def keyMeniu(self):
		if not self.file:
			return
		"""MENU (0.7.5): in Instalate, pe randul unui plugin, mutarea si ascunderea lui, ca in meniul Aplicatii; "Arată toate
		extensiile" cand sunt ascunse; din orice fila, Actualizează toate, cand sunt actualizari. Cand ramane numai
		actualizarea, porneste direct, ca inainte."""
		fel, obj, extra = self._selectat()
		lista = [(_t('Repară imaginea'), ('repara-imaginea', None))]
		titlu = _t(TITLU)
		if self._pachetReinstalare() is not None:
			lista.append((_t('Reinstalează IPAudioPro'), ('reinstaleaza', L.idRand((fel, obj, extra)))))
		if self._idFila() == 'instalate' and not self.cautare:
			az = O.sortareExtensii(L)
			if fel == 'plugin':
				titlu = obj.name or titlu
				id_ = L.idPlugin(getattr(obj, 'path', ''))
				lista += [(_t(L.TEXTE_ORDINE[pas]), (pas, id_)) for pas in L.pasiPosibili(self._toateInstalate(), id_)
					if not az or pas == 'ascunde']
			elif fel == 'dinfisier':
				lista.append((_t('Ascunde „%s”') % _t('Instalează fișiere .ipk'), ('ascunde-rand-ipk', None)))
			lista.append((_t('Sortare automată A-Z: %s') % (_t('Da') if az else _t('Nu')),
				('sortare-nu' if az else 'sortare-da', L.idRand(self._selectat()))))
			# DAL0912A: list/tile switching also from MENU (everything the 0 key does).
			if self.grilaGata:
				lista.append((_t('Arată ca listă (tasta 0)') if self.aspect == 'dale' else _t('Arată ca dale (tasta 0)'),
					('aspect', None)))
			n = L.nrAscunse(self.pluginuri, plugins)
			if n:
				lista.append((L.textArataToate(n), ('arata', None)))
		actualizari = self.catalog.actualizari()
		if actualizari:
			lista.append(('%s (%d)' % (_t(N_('Actualizează toate')), len(actualizari)), ('tot', None)))
		if not lista or [a[1][0] for a in lista] == ['tot']:
			self._actualizeazaTot()
			return
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._dupaMeniu, ChoiceBox, title=titlu, list=lista)

	def _toateInstalate(self):
		# all rows in Installed, not just those left by the filter: moving is between all plugins.
		return L.randuri(self.catalog, 'instalate', self.pluginuri, plugins)

	def _dupaMeniu(self, ales=None):
		if not ales or not ales[1]:
			return
		pas, id_ = ales[1]
		if pas == 'repara-imaginea':
			from Screens.HdsActualizari import HdsActualizari
			self.session.open(HdsActualizari, repara=True)
			return
		if pas == 'reinstaleaza':
			if getattr(self, '_inchisSortare', False):
				return
			p = self._pachetReinstalare()
			if p is None or L.idRand(self._selectat()) != id_:
				self._mesaj(_t('Alegerea s-a schimbat. Alege din nou extensia.'), 'chihlimbar')
				return
			self._planInstalare(p)
			return
		if pas == 'tot':
			self._actualizeazaTot()
			return
		if pas == 'aspect':
			self.keyComutaAspect()
			return
		fid = self._idFila()
		if pas in ('sortare-da', 'sortare-nu'):
			def gata(ok):
				if getattr(self, '_inchisSortare', False):
					return
				if ok:
					self._refaceOrdinea('sortare', None)
				else:
					self._mesaj(_t('Sortarea nu s-a putut confirma. Încearcă din nou.'), 'rau')
			O.salveazaSortareExtensii(L, pas == 'sortare-da').addCallback(gata)
			return
		elif O.sortareExtensii(L) and pas in L.PASI_ORDINE and pas != 'ascunde':
			return
		elif pas == 'arata':
			schimbat = L.arataToateExtensiile()
		elif pas == 'ascunde-rand-ipk':
			schimbat = L.ascundeRandIpk()
			pas = 'ascunde'
		else:
			schimbat = L.schimbaOrdinea(self._toateInstalate(), id_, pas)
		if not schimbat:
			return
		self._refaceOrdinea(pas, id_)

	def _refaceOrdinea(self, pas, id_):
		fid = self._idFila()
		self.semnOrdine = (L.ordineExtensii(), O.sortareExtensii(L))
		self._construiesteFile()
		randuri = self._randuriFila(fid)
		if pas != 'ascunde':
			# the cursor follows the moved plugin.
			i = next((k for k, r in enumerate(randuri) if L.idRand(r) == id_), None) if id_ else None
			if i is not None:
				self.pozitii[fid] = i
		self.mesajStare = _t('Extensia e ascunsă. MENU: arată-le din nou.') if pas == 'ascunde' else ''
		self._arataFila()

	def _deschideFila(self, fid):
		if self._idFila() != 'surse':
			self.filaDinainteaSurse = self._idFila()
		if fid == 'surse':
			self.surseDeschise = True
		self._construiesteFile()
		self.fila = [i for i, _e, _n in self.file].index(fid)
		self.mesajStare = ''
		self._arataFila()

	def _inchideSurse(self):
		"""From Feed sources back to the previous tab."""
		self.surseDeschise = False
		tinta = self.filaDinainteaSurse or 'instalate'
		self.fila = 0
		self.file = []
		self._construiesteFile()
		ids = [i for i, _e, _n in self.file]
		self.fila = ids.index(tinta) if tinta in ids else 0
		self.mesajStare = ''
		self._arataFila()

	def _actualizeazaTot(self):
		"""Update all: all installed packages with a new version, from any feed; for a single one, its update
		(as from its row)."""
		pachete = self.catalog.actualizari()
		if not pachete:
			self._mesaj(_t('Nicio actualizare de instalat.'), 'bun')
			return
		self._planActualizare(pachete)

	def keySursa(self):
		if not self.file:
			return
		"""INFO: sursa deschisa a pachetului ales, cand are arhiva ei in feed"""
		fel, obj, extra = self._selectat()
		if L.pachetCuSursa(self.catalog, fel, obj, extra) is not None:
			self._descarcaSursa(fel, obj, extra)

	def keyGalben(self):
		if not self.file:
			return
		self.session.openWithCallback(self._dupaCautare, VirtualKeyBoard, title=_t('Caută o extensie după nume'), text=self.cautare)

	def keyAlbastru(self):
		if not self.file:
			return
		if self._idFila() == 'fisiere':
			# again, in the background; the current list remains on the screen until the new one arrives. The network is searched again
			# only if it was opened here.
			if self.cautareFisiere is not None:
				self._mesaj(_t(MESAJ_CAUTA_FISIERE), 'chihlimbar')
				return
			self._cautaFisiere(mai=False)
			if self.fisiereRetea is not None and self.cautareRetea is None and self.locuriRetea:
				self._cautaFisiere(retea=True)
			self._arataFila()
			return
		if self._idFila() != 'surse':
			self._alegeFiltru()
			return
		fel, obj, extra = self._selectat()
		if L.pachetCuSursa(self.catalog, fel, obj, extra) is not None:
			self._descarcaSursa(fel, obj, extra)
			return
		self._descarcaLista()

	def _descarcaSursa(self, fel, obj, extra):
		"""blue key on a package with source archive (0.6.6): download window (size and location, prompt, progress);
		an already started download (also from the web page) is shown instead of a new one."""
		d = S.curenta()
		if d is not None and S.in_lucru():
			self.session.open(HdsSursaDescarcare, d)
			return
		d, motiv = L.descarcareSursa(self.catalog, fel, obj, extra)
		if d is None:
			self._mesaj(motiv.replace('\n', ' '), 'chihlimbar')
			return
		p = L.pachetCuSursa(self.catalog, fel, obj, extra)
		self.session.open(HdsSursaDescarcare, d, P.ICOANE.get(p.categorie, 'altele') if p is not None else 'altele')

	def _cautaInRetea(self):
		if self.cautareRetea is not None:
			self._mesaj(_t(MESAJ_CAUTA_RETEA), 'chihlimbar')
			return
		self._cautaFisiere(retea=True)
		self._arataFila()

	def _cautaMai(self):
		if self.cautareFisiere is not None:
			self._mesaj(_t(MESAJ_CAUTA_FISIERE), 'chihlimbar')
			return
		self._cautaFisiere(mai=True)
		self._arataFila()

	# ------------------------------------------------------------ search

	def _dupaCautare(self, text):
		if text is None:
			return
		text = P._curat(text, 40).replace('\n', ' ').strip()
		if not text:
			self._iesiDinCautare()
			return
		if not self.cautare:
			self.filaDinaintea = self._idFila()
		self.cautare = text
		self.pozitii['cautare'] = 0
		self._construiesteFile()
		self.fila = 0
		self._arataFila()

	def _iesiDinCautare(self):
		self.cautare = ''
		self._construiesteFile()
		ids = [i for i, _e, _n in self.file]
		self.fila = ids.index(self.filaDinaintea) if self.filaDinaintea in ids else 0
		self.filaDinaintea = None
		self._arataFila()

	# ------------------------------------------------------------ pluginuri

	def _pluginPentru(self, p):
		return L.pluginPentru(self.pluginuri, p)

	def _pornestePlugin(self, plugin):
		try:
			plugin.deschide(self.session, L.listaCanale())
		except Exception as e:
			import traceback
			traceback.print_exc()
			self.session.open(MessageBox,
				_t('Extensia %s nu a putut porni.\n%s') % (plugin.name, P._curat(str(e), 200)),
				type=MessageBox.TYPE_ERROR)
		# the row shows the reason for a failed opening, and a successful one clears it.
		self._arataFila()

	def _deschideFaraPlugin(self, p):
		"""OK on an installed package without a row in the plugin list (tamiciav7, 14.11.2026): its menu entry (EPGImport with "Show
		in plugins" = No), the access modules screen or, for a package without a screen, what it is used for."""
		d = L.deschidereFaraPlugin(self.catalog, p, plugins)
		if d is not None and d['fel'] == 'repornire':
			self._reporneste()
			return
		if d is None:
			self._mesaj(_t('%s este instalat și la zi.') % p.titlu, 'bun')
			return
		try:
			if d['fel'] == 'meniu':
				d['functie'](self.session)
			elif d['fel'] == 'acces':
				from Screens.CamSetup import CamSetup
				self.session.open(CamSetup)
			else:
				self.session.open(MessageBox, d['text'], type=MessageBox.TYPE_INFO)
		except Exception as e:
			import traceback
			traceback.print_exc()
			# the entry did not start: at least where it is.
			nota = L.notaFaraPlugin(d)
			self.session.open(MessageBox, '\n'.join(x for x in (
				_t('Extensia %s nu a putut porni.\n%s') % (p.titlu, P._curat(str(e), 200)), nota) if x),
				type=MessageBox.TYPE_ERROR)

	def _stergeCopia(self, e):
		"""Red on a duplicate of a plugin (TEH0212A): the copy folder is deleted with one press, the row removed from the list."""
		from Components import HdsPluginDublu
		ok, text = HdsPluginDublu.sterge(e.get('path'), plugins)
		self._mesaj(text, 'bun' if ok else 'rau')
		if ok:
			self._arataFila()

	def _arataMotiv(self, e):
		"""OK on a plugin that cannot be opened: the reboot, when it only waits for that, otherwise the full reason."""
		if e['fel'] == 'repornire':
			self._reporneste()
		else:
			text = plugins.textMotiv(e)
			if e['fel'] == 'alt_python':
				try:
					from Components import HdsVarianteExtensii as V
				except ImportError:
					import HdsVarianteExtensii as V
				indiciu = V.indiciuPython(L.pachetIndisponibil(self.catalog, e), e)
				if indiciu:
					text = indiciu + '\n' + text
			self.session.open(MessageBox, text, type=MessageBox.TYPE_INFO)

	# ------------------------------------------------------------ plans for HdsExtensiiActiune
	# (Components/HdsExtensiiLucru.py: the same plans for the web page; the screen gives the functions of opkgArguments
	# and opkgProgram, which the tests replace).

	def _poateLucra(self):
		if self.catalogPrimaCitire is not None:
			return False
		motiv = L.motivOcupat(self.descarca, opkgProgram)
		if motiv is not None:
			self._mesaj(*motiv)
			return False
		return True

	def _randSursa(self, p):
		return L.randSursa(self.catalog, p)

	def _notaExterne(self, pachete):
		# shortened address: the note has two rows, and a long address (up to 300 characters) pushed out the phrase
		# "Not verified by HD Satelit", which is now also the first.
		externe = ['„%s” (%s)' % (n, a) if a else '„%s”' % n for n, a in L.surseExterne(self.catalog, pachete)]
		if not externe:
			nota = L.notaFeedExtern(self.catalog, pachete)
			if nota:
				return nota
			return _t('Verificat de HD Satelit.') if self._culoareNota(pachete) == 'bun' else ''
		if len(externe) == 1:
			return _t('Nu este verificată de HD Satelit. Vine din feedul %s.') % externe[0]
		return _t('Nu sunt verificate de HD Satelit. Vin din feedurile %s.') % ', '.join(externe)

	def _culoareNota(self, pachete):
		"""green when everything comes from the HD Satelit source, otherwise amber."""
		return L.culoareNota(self.catalog, pachete)

	def _deschide(self, plan):
		_jurnal('plan %s: %s' % (plan['fel'], plan['argumente']))
		# titles in the list, so the installation log says "DAB+ from satellite", not the package name.
		plan.setdefault('titluri', L.titluri(self.catalog))
		plan['din_extensii'] = True
		self.session.openWithCallback(self._dupaActiune, HdsExtensiiActiune, plan)

	def _dinPlan(self, rezultat):
		plan, eroare = rezultat
		if plan is not None:
			self._deschide(plan)
		elif getattr(eroare, 'imagine', None):
			self._spreActualizare(eroare)
		elif eroare is not None:
			self._mesaj(*eroare)

	def _spreActualizare(self, eroare):
		"""0.7.6 (EXG): the extension requires a newer version of the image (window from spreActualizare)."""
		spreActualizare(self.session, eroare)

	def _planInstalare(self, p):
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # PC tests with Components in sys.path.
			import HdsVarianteExtensii as V
		if not self._poateLucra():
			return
		self._dinPlan(V.planInstalare(L, self.catalog, p, opkgArguments, self._notaExterne))

	def _pachetReinstalare(self):
		"""Identity installed from the current catalog, including unavailable or non-started plugins."""
		fel, obj, extra = self._selectat()
		p = obj if fel == 'pachet' else extra if fel in ('plugin', 'indisponibil') else None
		if p is None or p.nume != 'enigma2-plugin-extensions-ipaudiopro':
			return None
		p = self.catalog.pachete.get(p.nume)
		return p if p is not None and p.instalat else None

	def _planActualizare(self, pachete):
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # PC tests with Components in sys.path.
			import HdsVarianteExtensii as V
		pachete = [p for p in pachete if p.actualizare and P.nume_valid(p.nume)]
		if not pachete or not self._poateLucra():
			return
		self._dinPlan(V.planActualizare(L, self.catalog, pachete, opkgArguments, self._notaExterne))

	def _planStergere(self, p):
		if not self._poateLucra():
			return
		self._dinPlan(L.planStergere(self.catalog, p, opkgArguments))

	def _ipkAles(self, f=None):
		if f is not None:
			self._planFisier(f)

	def _planFisier(self, f):
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # PC tests with Components in sys.path.
			import HdsVarianteExtensii as V
		if getattr(self, '_inchisSortare', False):
			return
		if not f.utf8:
			self._mesaj(_t('Numele fișierului nu se poate citi pe receptor. Redenumește-l fără diacritice.'), 'rau')
			return
		if not self._poateLucra():
			return
		if getattr(self, '_planFisierLucrare', None) is not None:
			return
		from Components.HdsPazaModel import LucrareFundal
		from copy import copy
		fisier = copy(f)
		catalog, generatie = self.catalog, P._generatie_strofe

		def gata(rezultat, eroare):
			if getattr(self, '_inchisSortare', False):
				self._planFisierLucrare = None
				return
			def arata():
				if arata in getattr(self, 'onExecBegin', ()):
					self.onExecBegin.remove(arata)
				self._planFisierLucrare = None
				if getattr(self, '_inchisSortare', False) or not self._poateLucra():
					return
				if catalog is not self.catalog or generatie != P._generatie_strofe:
					self._planFisier(f)
					return
				if eroare is not None:
					_jurnal('verificarea fisierului: %s' % eroare)
					self._mesaj(_t('Fișierul nu a putut fi verificat.'), 'rau')
					return
				self._dinPlan(rezultat)
			if getattr(self, 'execing', True):
				arata()
			else:
				self.onExecBegin.append(arata)

		try:
			self._planFisierLucrare = LucrareFundal(lambda: V.planFisier(L, fisier, opkgArguments, catalog), gata)
		except Exception as eroare:
			_jurnal('pornirea verificarii fisierului: %s' % type(eroare).__name__)
			self._mesaj(_t('Fișierul nu a putut fi verificat.'), 'rau')

	def _dupaActiune(self, schimbat=False):
		if isinstance(schimbat, tuple) and schimbat[:1] == ('sterge',):
			def confirmRemoval():
				p = self.catalog.pachete.get(schimbat[1])
				if p is not None and p.se_poate_sterge:
					self._planStergere(p)
			if self.fisiere is not None:
				self._cautaFisiere()
			self._recitesteCatalog(confirmRemoval)
			return
		if isinstance(schimbat, tuple) and schimbat[:1] == ('inlocuitor',):
			# the "Install replacement" button in the window of a package only for Python 2 (0.6.8): the usual
			# confirmation of installing the package for Python 3; after a check from a foreign source, the catalog is re-read.
			if schimbat[2]:
				self._recitesteCatalog(lambda: self._dupaActiune(('inlocuitor', schimbat[1], False)))
				return
			p = self.catalog.pachete.get(schimbat[1])
			if p is not None and p.se_poate_instala:
				self._planInstalare(p)
			return
		if not schimbat:
			return
		# plugins were already re-read by HdsExtensiiActiune (reincarcaPluginuri), when opkg finished; files on the stick and
		# disk are searched again, in the background (network ones remain: the network is opened only on request).
		if self.fisiere is not None:
			self._cautaFisiere()
		self.mesajStare = ''
		self._recitesteCatalog(self._avertismente)

	# ------------------------------------------------------------ sources

	def _adaugaSursa(self):
		# the "Add feed" window: name, address, and note in one place (Screens/HdsAdaugaFeed.py).
		from Screens.HdsAdaugaFeed import HdsAdaugaFeed
		self.session.openWithCallback(self._dupaFeed, HdsAdaugaFeed, self.catalog.configurare.nume_surse())

	def _dupaFeed(self, rez):
		if not rez:
			return
		self.numeSursaNoua, self.adresaSursaNoua = rez
		self._confirmaSursa(True)

	def _confirmaSursa(self, da):
		if not da:
			return
		eroare = L.adaugaSursa(self.catalog, self.numeSursaNoua, self.adresaSursaNoua)
		if eroare:
			self.session.open(MessageBox, eroare, type=MessageBox.TYPE_ERROR)
			return
		self._recitesteCatalog(self._descarcaLista)

	def _stergeSursa(self, nume):
		self.sursaDeSters = nume
		self.session.openWithCallback(self._confirmaStergereSursa, MessageBox,
			_t('Ștergi feedul „%s”?\nExtensiile instalate din el rămân pe receptor.') % nume, type=MessageBox.TYPE_YESNO, default=False)

	def _confirmaStergereSursa(self, da):
		if not da:
			return
		# removed from the user file, with its downloaded list (Components/HdsExtensiiLucru.py, as on the web page).
		eroare = L.stergeSursa(self.catalog, self.sursaDeSters)
		if eroare:
			self.session.open(MessageBox, eroare, type=MessageBox.TYPE_ERROR)
			return
		self._recitesteCatalog()


def reincarcaPluginuri():
	"""after opkg: deleted plugins disappear immediately; new ones appear immediately only if they do not require a reboot
	(in this image, a new plugin without needsRestart=False appears after the interface reboots: plugins.restartRequired).
	Components/HdsExtensiiLucru.reincarcaPluginuri, with the screen's plugin list."""
	return L.reincarcaPluginuri(plugins)


# opkg output, full, for service: /tmp/hds-extensii.log (Components/HdsExtensiiLucru.scrieJurnal).
_scrieJurnal = L.scrieJurnal


class HdsExtensiiActiune(Screen):
	"""Confirmation (source, version, size, what else is being installed) and then progress on the spot: a moving
	sign, current step, and a short log; at the end the result, stated simply. Closing returns True if something
	changed on the receiver. The opkg job (log, N response, reloading plugins, end texts, stopping after one minute
	without response) is Components/HdsExtensiiLucru.Lucrare, the same for the web page; here is only its
	drawing."""
	skin = """
	<screen name="HdsExtensiiActiune" position="center,center" size="900,560" title="Extensii">
		<widget name="icoana" position="20,20" size="160,160" alphatest="blend" zPosition="2" />
		<widget name="titlu" position="200,24" size="680,40" font="Regular;28" noWrap="1" transparent="1" zPosition="2" />
		<widget name="subtitlu" position="200,68" size="680,60" font="Regular;20" transparent="1" zPosition="2" />
		<widget name="etichete" position="20,190" size="220,140" font="Regular;20" foregroundColor="#00AEB9CC" noWrap="1" transparent="1" zPosition="2" />
		<widget name="valori" position="250,190" size="630,140" font="Regular;20" noWrap="1" transparent="1" zPosition="2" />
		<widget name="nota" position="20,336" size="860,56" font="Regular;20" foregroundColor="#00F5B83D" transparent="1" zPosition="2" />
		<widget name="stare" position="20,336" size="860,32" font="Regular;22" noWrap="1" transparent="1" zPosition="3" />
		<widget name="pista" position="20,374" size="860,6" backgroundColor="#002A3350" zPosition="2" />
		<widget name="semn" position="20,374" size="160,6" backgroundColor="#00F5B83D" zPosition="3" />
		<widget name="jurnal" position="20,388" size="860,100" itemHeight="25" selectionDisabled="1" scrollbarMode="showNever" transparent="1" zPosition="2" />
		<widget name="butoane" position="20,496" size="860,56" itemHeight="56" selectionDisabled="1" scrollbarMode="showNever" transparent="1" zPosition="2" />
	</screen>"""

	def __init__(self, session, plan):
		Screen.__init__(self, session)
		self.plan = plan
		self.setTitle(plan.get('nume') or _t(TITLU))
		self.faza = 'confirmare'
		self.butoane = []
		self.buton = 0
		self.randuriJurnal = 5

		self['icoana'] = Pixmap()
		self['titlu'] = Label(plan.get('titlu', ''))
		self['subtitlu'] = Label(P._curat(plan.get('subtitlu', ''), 130))       # two rows.
		self['etichete'] = Label('\n'.join(a for a, _b in plan.get('randuri', ())))
		self['valori'] = Label('\n'.join(P._curat(b, 80) for _a, b in plan.get('randuri', ())))
		_randuriValori(self, 'valori')
		self['nota'] = Label(plan.get('nota', ''))
		self['stare'] = Label('')
		self['pista'] = Label('')
		self['semn'] = Label('')
		self['jurnal'] = MenuList([], content=eListboxPythonMultiContent)
		self['butoane'] = MenuList([], content=eListboxPythonMultiContent)

		self['actiuni'] = ActionMap(['OkCancelActions', 'ColorActions', 'DirectionActions'], {
			'ok': self.keyOk,
			'cancel': self.keyCancel,
			'green': self.keyVerde,
			'red': self.keyCancel,
			'left': self.keyLeft,
			'right': self.keyRight,
			'leftRepeated': self._nimic,
			'rightRepeated': self._nimic,
			'upRepeated': self._nimic,
			'downRepeated': self._nimic,
			'leftUp': self._nimic,
			'rightUp': self._nimic,
			'upUp': self._nimic,
			'downUp': self._nimic,
			'up': self._nimic,
			'down': self._nimic,
		}, -1)

		# the window of a package only for Python 2 (0.6.8) does not start opkg: only the reason and the replacement.
		self.python2 = plan.get('fel') == 'python2'
		self.lucrare = None
		if not self.python2:
			self.lucrare = L.Lucrare(plan, program=opkgProgram, plugins=plugins, din_web=False)
			self.lucrare.asculta(self._dinLucrare)
		self.timer = eTimer()
		self.timer.callback.append(self._misca)
		self.pas = 0

		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self._laInchidere)

	def _pregateste(self):
		self.c = dict((k, _culoare(k)) for k in CULORI)
		fontButon, self.inaltimeButoane = _font('HdsExtensiiButon', 'Regular', 30, 72)
		fontJurnal, self.inaltimeJurnal = _font('HdsExtensiiJurnal', 'Regular', 24, 34)
		self.marimeButon = int(30 * _factor())
		try:
			import skin
			if 'HdsExtensiiButon' in skin.fonts:
				self.marimeButon = skin.fonts['HdsExtensiiButon'][1]
		except Exception:
			pass
		b = self['butoane']
		b.l.setFont(0, fontButon)
		b.l.setItemHeight(self.inaltimeButoane)
		b.selectionEnabled(False)
		j = self['jurnal']
		j.l.setFont(0, fontJurnal)
		j.l.setItemHeight(self.inaltimeJurnal)
		j.selectionEnabled(False)
		try:
			self.latimeButoane = b.instance.size().width()
			self.latimeJurnal = j.instance.size().width()
			self.randuriJurnal = max(1, j.instance.size().height() // max(1, self.inaltimeJurnal))
			self.pozSemn = self['semn'].instance.position()
			self.latimePista = self['pista'].instance.size().width()
			self.latimeSemn = self['semn'].instance.size().width()
		except Exception:
			self.latimeButoane, self.latimeJurnal, self.pozSemn = 1160, 1160, None
		try:
			inst = self['icoana'].instance
			self.chenarIcoana = (inst.position(), inst.size())
		except Exception:
			self.chenarIcoana = None
		# INS2: package's plugin.png when it is on the receiver (delete, update), otherwise the category icon; at an installation
		# the plugin icon appears at the end (_gata).
		if not self._icoanaPachet():
			ptr = icoana(self.plan.get('icoana') or 'altele', 160)
			if ptr is not None:
				try:
					self['icoana'].instance.setPixmap(ptr)
				except Exception:
					pass
		if self.plan.get('nota'):
			self._setCuloare('nota', self.plan.get('notaCuloare') or 'chihlimbar')
		# the values, now that the widgets have the size (in __init__ they don't have it yet); what doesn't fit scrolls.
		_puneValori(self, 'valori', [b for _a, b in self.plan.get('randuri', ())], 60)
		for w in ('stare', 'pista', 'semn', 'jurnal'):
			self[w].hide()
		if self.python2:
			self._butoane([self.plan['buton'], N_('Închide')] if self.plan.get('buton') else [N_('Închide')], 0)
			return
		self._butoane([self.plan.get('buton', N_('Da')), N_('Renunță')], 1 if self.plan.get('implicitRenunta') else 0)

	def _setCuloare(self, nume, cheie):
		try:
			self[nume].instance.setForegroundColor(gRGB(self.c[cheie]))
		except Exception:
			pass

	def _icoanaPachet(self):
		"""plugin.png of the only package in the plan (folder from info/<package>.list), scaled in the icon frame, centered; False
		when it is not (uninstalled package, no plugin, multiple packages)."""
		tinte = self.plan.get('tinte') or []
		if len(tinte) != 1 or getattr(self, 'chenarIcoana', None) is None:
			return False
		dosar = L.dosarPluginPachet(tinte[0].get('nume'))
		if not dosar:
			return False
		try:
			from Tools.LoadPixmap import LoadPixmap
			ptr = LoadPixmap(os.path.join(dosar, 'plugin.png'), panaLaSchimbare=True)
			pw, ph = _marime_pixmap(ptr) if ptr is not None else (0, 0)
			if not (pw and ph):
				return False
			poz, cutie = self.chenarIcoana
			scara = min(float(cutie.width()) / pw, float(cutie.height()) / ph)
			pw, ph = max(1, int(pw * scara)), max(1, int(ph * scara))
			inst = self['icoana'].instance
			inst.move(ePoint(poz.x() + (cutie.width() - pw) // 2, poz.y() + (cutie.height() - ph) // 2))
			inst.resize(eSize(pw, ph))
			inst.setScale(1)
			inst.setPixmap(ptr)
			return True
		except Exception as e:
			_jurnal('icoana pachetului: %s' % e)
			return False

	def _butoane(self, texte, ales=0):
		self.butoane = texte
		self.buton = ales
		c = self.c
		h = self.inaltimeButoane
		m = self.marimeButon
		spatiu = int(m * 0.8)
		margine = max(4, h // 10)
		chenar = max(2, int(3 * _factor()))
		e = [None]
		x = 0
		self._zoneButoane = []      # (left, right, k) for mouse (hdsGestMouse)
		for k, text in enumerate(texte):
			# buttons are Romanian keys (compared in keyOk / keyVerde), translated only at drawing.
			text = _t(text)
			lat = max(int(m * 7), int(len(text) * m * 0.58) + int(m * 2.4))
			ales_ = k == self.buton
			principal = k == 0 and self.faza == 'confirmare' and not self.plan.get('implicitRenunta')
			fundal = c['brand'] if ales_ else c['pista']
			culoare = c['alb'] if ales_ else (c['text'] if principal else c['text2'])
			_pastila(e, x, margine, lat, h - 2 * margine, text, fundal, culoare, c['alb'] if ales_ else None, chenar)
			self._zoneButoane.append((x, x + lat, k))
			x += lat + spatiu
		self['butoane'].setList([e])
		self['butoane'].show()

	def hdsGestMouse(self, fel, x=None, y=None, **optiuni):
		"""MOU1512A: button bar is a single list row, so common engine triggered OK on HIGHLIGHTED button: clicking "Cancel"
		started install or delete. Here click picks button under mouse and does what OK does on it; click between
		buttons does nothing. Other gestures (right click = Back, scroll wheel) stay with engine."""
		if fel not in ('clic', 'dublu'):
			return None
		from Components.HdsMouseEcran import punctInWidget
		p = punctInWidget(self['butoane'], x, y)
		if p is None:
			return None
		rez = {'facut': 'nimic', 'ecran': type(self).__name__, 'lista': 'butoane'}
		for stanga, dreapta, k in getattr(self, '_zoneButoane', ()):
			if stanga <= p[0] < dreapta and k < len(self.butoane or ()):
				rez.update(facut='ok', rand=k, nume=self.butoane[k])
				if k != self.buton:
					self._butoane(self.butoane, k)
				self.keyOk()
				break
		return rez

	# ------------------------------------------------------------ keys

	def _nimic(self):
		pass

	def keyLeft(self):
		if self.butoane and self.faza != 'lucru':
			self._butoane(self.butoane, max(0, self.buton - 1))

	def keyRight(self):
		if self.butoane and self.faza != 'lucru':
			self._butoane(self.butoane, min(len(self.butoane) - 1, self.buton + 1))

	def _inlocuitor(self):
		"""name of the replacement for Python 3 to be installed (Python 2 window or the refusal after verification), or None."""
		if self.python2:
			return self.plan.get('inlocuitor')
		if self.faza == 'gata' and self.lucrare is not None:
			return (self.lucrare.rezultat or {}).get('inlocuitor')
		return None

	def _laInlocuitor(self):
		# closed with ('replacement', name, changed): the Extensions screen opens its installation confirmation.
		self.close(('inlocuitor', self._inlocuitor(), bool(self.lucrare is not None and self.lucrare.schimbat)))

	def keyOk(self):
		ales = self.butoane[self.buton] if self.butoane else ''
		if ales == L.BUTON_INLOCUITOR and self._inlocuitor():
			self._laInlocuitor()
		elif self.python2:
			self.close(False)
		elif self.faza == 'confirmare':
			if self.buton == 0:
				self._porneste()
			else:
				self.close(False)
		elif self.faza == 'gata':
			if ales == 'Repornește interfața':
				self._reporneste()
			elif ales == 'Șterge' and self.lucrare.rezultat.get('propune_stergere'):
				self.close(('sterge', self.lucrare.rezultat['propune_stergere']))
			else:
				self.close(self.lucrare.schimbat)
		else:
			self._inLucru()

	def keyVerde(self):
		if L.BUTON_INLOCUITOR in self.butoane and self._inlocuitor():
			self._laInlocuitor()
		elif self.python2:
			self.close(False)
		elif self.faza == 'confirmare':
			self._porneste()
		elif self.faza == 'gata' and 'Repornește interfața' in self.butoane:
			self._reporneste()
		elif self.faza == 'gata':
			self.close(self.lucrare.schimbat)

	def keyCancel(self):
		if self.python2 or self.faza == 'confirmare':
			self.close(False)
		elif self.faza == 'gata':
			self.close(self.lucrare.schimbat)
		else:
			self._inLucru()

	def _inLucru(self):
		# opkg does not stop in the middle of an installation (package state would remain mixed); only if it doesn't
		# write anything for a minute (network blocked), a second press on EXIT stops it. Stopping first writes the log
		# row, then stop() announces the end (EVENT_DONE), so the window switches to 'ready' and EXIT or OK close it.
		raspuns = self.lucrare.cerereOprire()
		if raspuns == 'oprit':
			return
		if raspuns == 'intreaba':
			self['stare'].setText(_t('Nu mai răspunde de un minut. Apasă EXIT încă o dată ca să oprești.'))
			self._setCuloare('stare', 'chihlimbar')
			return
		self['stare'].setText(_t('Așteaptă să se termine. Nu opri receptorul.'))
		self._setCuloare('stare', 'chihlimbar')

	def _reporneste(self):
		# 0.7.7 (UPD): the reboot requested by the user stops the auto-reboot clock (a single TryQuitMainloop window).
		t = getattr(self, 'repornireImagine', None)
		if t is not None:
			t.stop()
			self.repornireImagine = None
		from Screens.Standby import TryQuitMainloop
		self.session.open(TryQuitMainloop, 3)

	def _repornireImagineAcum(self):
		"""the auto-reboot clock (0.7.7, UPD): only when the window is still on top (otherwise the user has already chosen something)."""
		self.repornireImagine = None
		if self.execing:
			self._reporneste()

	# ------------------------------------------------------------ the work.

	def _porneste(self):
		if L.lucrareInCurs():
			# a job started from the web page: opkg runs only once (it would refuse anyway, with its lock).
			self['nota'].setText(_t('Altă instalare rulează acum. Așteaptă să se termine, apoi încearcă din nou.'))
			self._setCuloare('nota', 'chihlimbar')
			return
		self.faza = 'lucru'
		self['titlu'].setText(self.lucrare.titluLucru())
		self['nota'].hide()
		self['butoane'].hide()
		for w in ('stare', 'pista', 'semn', 'jurnal'):
			self[w].show()
		self['stare'].setText(_t('Pornește'))
		self._setCuloare('stare', 'chihlimbar')
		if self.pozSemn is not None:
			self.timer.start(40, False)
		self.lucrare.porneste()

	def _misca(self):
		self.pas += 1
		import math
		t = (1 - math.cos(self.pas * math.pi / 30.0)) / 2.0
		cale = max(0, self.latimePista - self.latimeSemn)
		try:
			self['semn'].instance.move(ePoint(self.pozSemn.x() + int(cale * t), self.pozSemn.y()))
		except Exception:
			self.timer.stop()

	def _dinLucrare(self, ce, *date):
		"""job news: ('log', type, text) and ('ready', code)."""
		if ce == 'jurnal':
			self._adaugaJurnal(*date)
		elif ce == 'gata':
			self._gata(*date)

	def _adaugaJurnal(self, fel, text):
		"""new row in the job's short log (no repetitions, at most 40)."""
		c = self.c
		h = self.inaltimeJurnal
		randuri = []
		# the list does not scroll by itself (no selection): only the last rows that fit are shown.
		for f, t in self.lucrare.jurnal[-self.randuriJurnal:]:
			culoare = c['rau'] if f == 'eroare' else (c['bun'] if f == 'bun' else c['text2'])
			randuri.append([None, MultiContentEntryText(pos=(0, 0), size=(self.latimeJurnal, h), font=0,
				flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text=t, color=culoare, color_sel=culoare)])
		self['jurnal'].setList(randuri)
		if fel == 'pas' and self.faza == 'lucru':
			self['stare'].setText(text)
			self._setCuloare('stare', 'chihlimbar')

	def _gata(self, cod):
		self.timer.stop()
		self['semn'].hide()
		self['pista'].hide()
		self.faza = 'gata'
		# end texts (the same on the web page): Components/HdsExtensiiLucru.Lucrare._gata.
		r = self.lucrare.rezultat
		if r.get('reusit') and self.plan.get('fel') in ('instaleaza', 'fisier'):
			self._icoanaPachet()       # INS2: the newly added plugin now has plugin.png on disk.
		self['titlu'].setText(r['titlu'])
		self['stare'].setText(r['stare'])
		self._setCuloare('stare', r['culoare'])
		# after an installation that requires a reboot, Later is chosen: an OK pressed during installation (to see if
		# it finished) does not reboot the interface; the reboot remains on Left + OK or green.
		# Other callers of this dialog have no package manager callback.
		if r.get('propune_stergere') and not self.plan.get('din_extensii'):
			self._butoane([N_('Închide')])
		else:
			self._butoane(r['butoane'], r['ales'])
		if r.get('imagine_schimbata') and not r.get('repornire_singura'):
			# 0.7.7 (UPD, TODO 16.11 00:10): the image program has changed on disk; the old process can no longer load new
			# plugins, so the interface reboots itself after the user has had a chance to read (TryQuitMainloop asks only when
			# a recording is in progress). From 0.7.8 (RIA) it is done by Components/HdsActualizari (repornire_singura in
			# result), with the countdown on the TV; the clock here remains only with an older module in memory.
			self.repornireImagine = eTimer()
			self.repornireImagine.callback.append(self._repornireImagineAcum)
			self.repornireImagine.start(REPORNIRE_IMAGINE_MS, True)

	def _laInchidere(self):
		self.timer.stop()
		t = getattr(self, 'repornireImagine', None)
		if t is not None:
			t.stop()
		if self.lucrare is not None:
			self.lucrare.lasa(self._dinLucrare)


class HdsSursaDescarcare(Screen):
	"""Downloading the open source of a plugin (blue "Download source" key, 0.6.6): first size
	and location (on a thread), then the prompt with size and location (stick has priority), then progress (bar on
	the window track), at the end the file path. The drawing is of the HdsExtensiiActiune window (same skin,
	same widgets); the work is Components/HdsSursaPachet.Descarcare, the same for the web page. EXIT during download
	asks, then stops it (partial file is deleted); EXIT before or after closes it."""
	skin = HdsExtensiiActiune.skin.replace('name="HdsExtensiiActiune"', 'name="HdsSursaDescarcare"')

	def __init__(self, session, descarcare, icoana_='altele'):
		Screen.__init__(self, session)
		self.skinName = ['HdsSursaDescarcare', 'HdsExtensiiActiune']
		self.d = descarcare
		self.icoana = icoana_
		self.setTitle(_t('Sursa pluginului %s') % descarcare.titlu)
		self.faza = None
		self.butoane = []
		self.buton = 0
		self.intrebatOprire = False

		self['icoana'] = Pixmap()
		self['titlu'] = Label('')
		self['subtitlu'] = Label('')
		self['etichete'] = Label('')
		self['valori'] = Label('')
		_randuriValori(self, 'valori')
		self['nota'] = Label('')
		self['stare'] = Label('')
		self['pista'] = Label('')
		self['semn'] = Label('')
		self['jurnal'] = MenuList([], content=eListboxPythonMultiContent)
		self['butoane'] = MenuList([], content=eListboxPythonMultiContent)

		self['actiuni'] = ActionMap(['OkCancelActions', 'ColorActions', 'DirectionActions'], {
			'ok': self.keyOk,
			'cancel': self.keyCancel,
			'green': self.keyVerde,
			'red': self.keyCancel,
			'left': self.keyLeft,
			'right': self.keyRight,
			'leftRepeated': self._nimic,
			'rightRepeated': self._nimic,
			'upRepeated': self._nimic,
			'downRepeated': self._nimic,
			'leftUp': self._nimic,
			'rightUp': self._nimic,
			'upUp': self._nimic,
			'downUp': self._nimic,
			'up': self._nimic,
			'down': self._nimic,
		}, -1)
		self.timer = eTimer()
		self.timer.callback.append(self._verifica)
		self.onLayoutFinish.append(self._pregateste)
		self.onClose.append(self.timer.stop)
		# closed before start (Cancel, EXIT): the download is no longer the current one.
		self.onClose.append(lambda: S.uita(self.d))

	def _pregateste(self):
		self.c = dict((k, _culoare(k)) for k in CULORI)
		fontButon, self.inaltimeButoane = _font('HdsExtensiiButon', 'Regular', 30, 72)
		self.marimeButon = int(30 * _factor())
		try:
			import skin
			if 'HdsExtensiiButon' in skin.fonts:
				self.marimeButon = skin.fonts['HdsExtensiiButon'][1]
		except Exception:
			pass
		b = self['butoane']
		b.l.setFont(0, fontButon)
		b.l.setItemHeight(self.inaltimeButoane)
		b.selectionEnabled(False)
		try:
			self.pozSemn = self['pista'].instance.position()
			self.marimePista = self['pista'].instance.size()
		except Exception:
			self.pozSemn = self.marimePista = None
		ptr = icoana(self.icoana or 'altele', 160)
		if ptr is not None:
			try:
				self['icoana'].instance.setPixmap(ptr)
			except Exception:
				pass
		self['subtitlu'].setText(_t('Feedul: %s') % self.d.feed)
		# note (long messages, on multiple rows) grows up to the buttons: the log is not used here.
		try:
			n, b = self['nota'].instance, self['butoane'].instance
			inaltime = b.position().y() - n.position().y() - max(4, int(8 * _factor()))
			if inaltime > n.size().height():
				n.resize(eSize(n.size().width(), inaltime))
		except Exception as eroare:
			print('[HdsExtensii] nota sursei: %s' % eroare)
		for w in ('jurnal', 'pista', 'semn', 'nota'):
			self[w].hide()
		self._verifica()
		self.timer.start(250, False)

	def _setCuloare(self, nume, cheie):
		try:
			self[nume].instance.setForegroundColor(gRGB(self.c[cheie]))
		except Exception:
			pass

	_butoane = HdsExtensiiActiune.__dict__['_butoane']
	hdsGestMouse = HdsExtensiiActiune.__dict__['hdsGestMouse']

	@property
	def plan(self):
		# _buttons (taken from HdsExtensiiActiune) reads plan.get('implicitRenunta').
		return {}

	def _randuri(self, randuri):
		self['etichete'].setText('\n'.join(a for a, _b in randuri))
		_puneValori(self, 'valori', [b for _a, b in randuri], 60)

	def _verifica(self):
		d = self.d
		f = d.faza
		if f != self.faza:
			self._arata(f)
		if f == 'lucru':
			if not self.intrebatOprire:
				self['stare'].setText(_t('Se descarcă: %s') % d.text_progres())
			self._bara(d.procent())

	def _bara(self, procent):
		if self.pozSemn is None or self.marimePista is None:
			return
		try:
			w = max(1, int(self.marimePista.width() * procent / 100))
			self['semn'].instance.move(ePoint(self.pozSemn.x(), self.pozSemn.y()))
			self['semn'].instance.resize(eSize(w, self.marimePista.height()))
		except Exception:
			pass

	def _nota(self, text, culoare):
		"""a long message (the prompt, the end): in the note, on multiple rows; the status row is hidden."""
		self['stare'].hide()
		self['nota'].setText(text)
		self._setCuloare('nota', culoare)
		self['nota'].show()

	def _arata(self, f):
		d = self.d
		self.faza = f
		if f == 'marime':
			self['titlu'].setText(_t('Sursa pluginului %s') % d.titlu)
			self._randuri([(_t('Arhiva'), d.fisier)])
			self['stare'].setText(_t('Se află mărimea sursei și locul unde se salvează...'))
			self._setCuloare('stare', 'chihlimbar')
			self['butoane'].hide()
		elif f == 'intrebare':
			# the full prompt (with size and stick) in the note, on multiple rows; warning only for a
			# large file (from 100 MB).
			self['titlu'].setText(_t('Sursa pluginului %s') % d.titlu)
			self._randuri(d.randuri())
			a = d.avertisment()
			self._nota(d.intrebare() + (('\n' + a) if a else ''), 'chihlimbar' if a else 'text')
			self._butoane([N_('Descarcă'), N_('Renunță')], 0)
		elif f == 'lucru':
			self['titlu'].setText(_t('Se descarcă sursa pluginului %s') % d.titlu)
			self['butoane'].hide()
			self['nota'].hide()
			self['stare'].show()
			self['pista'].show()
			self['semn'].show()
			self._setCuloare('stare', 'chihlimbar')
			self._bara(0)
		else:
			# not found, no-location, ready, stopped, error.
			self['pista'].hide()
			self['semn'].hide()
			if f == 'gata':
				self['titlu'].setText(_t('Sursa pluginului %s s-a descărcat') % d.titlu)
				self._randuri([(_t('Arhiva'), d.fisier), (_t('Mărimea'), P.marime_text(d.citit)), (_t('Locul'), d.cale)])
			text = d.text_fara_loc() if f == 'fara-loc' else d.text_sfarsit()
			self._nota(text, 'bun' if f == 'gata' else 'chihlimbar')
			self.timer.stop()
			self._butoane([N_('Închide')], 0)

	# ------------------------------------------------------------ keys

	def _nimic(self):
		pass

	def keyLeft(self):
		if self.butoane and self.faza == 'intrebare':
			self._butoane(self.butoane, max(0, self.buton - 1))

	def keyRight(self):
		if self.butoane and self.faza == 'intrebare':
			self._butoane(self.butoane, min(len(self.butoane) - 1, self.buton + 1))

	def keyOk(self):
		if self.faza == 'intrebare':
			if self.buton == 0:
				self.d.porneste()
				self._verifica()
			else:
				self.close()
		elif self.faza == 'lucru':
			self.keyCancel()
		elif self.faza != 'marime':
			self.close()

	def keyVerde(self):
		if self.faza == 'intrebare':
			self.d.porneste()
			self._verifica()
		elif self.faza not in ('marime', 'lucru'):
			self.close()

	def keyCancel(self):
		if self.faza == 'lucru':
			if self.intrebatOprire:
				self.d.opreste()
				return
			self.intrebatOprire = True
			self['stare'].setText(_t('Apasă EXIT încă o dată ca să oprești descărcarea.'))
			self._setCuloare('stare', 'chihlimbar')
			return
		self.close()
