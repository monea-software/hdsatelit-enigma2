# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Gestionarul de extensii HDSatelit (meniul principal > Extensii; Software > Extensii). Doar in imaginea HDSatelit.

Un singur ecran, ca magazinul de aplicatii al unui televizor:
 - file sus (Stanga/Dreapta): Instalate (tot ce e instalat; OK deschide pluginurile, ca vechiul PluginBrowser),
   Disponibile (ce se poate lua din surse, pe feeduri si sectiuni), Instaleaza de pe stick
   (.ipk de pe stick, disc sau retea) si Surse (feedurile HD Satelit si Pluginuri externe, cate un rand fiecare, si
   sursele adaugate de utilizator);
 - lista (Sus/Jos, P+/P- pe pagini): icoana, nume, descriere scurta, sursa, versiune, marime, insigne;
 - detaliile randului ales, mereu in dreapta;
 - OK = actiunea principala (Deschide, Instaleaza, Actualizeaza), rosu Sterge sau Actualizeaza, verde Surse feeduri,
   galben Cauta dupa nume, albastru Filtreaza (in Surse feeduri: verde Adauga feed, albastru Descarca lista), INFO sursa pachetului; EXIT un pas inapoi (iese din
   cautare, apoi inchide ecranul).
Instalarea, stergerea, actualizarea: HdsExtensiiActiune (confirmare cu sursa, versiunea si marimea, apoi progres pe
loc: un semn care se misca si un jurnal scurt). opkg porneste doar prin Components/Ipkg.py (lista de argumente, nume
verificate, fara shell). Datele: Components/HdsPachete.py, citite direct din fisierele opkg.
Aspectul: skinul (ecranele HdsExtensii si HdsExtensiiActiune, aliasurile HdsExtensii*, icoanele din
<hdsparameters> HdsExtensiiImage); culorile randurilor din culorile skinului, cu rezerva de mai jos."""
import os
import re
import time

from enigma import eListboxPythonMultiContent, eTimer, ePoint, eSize, gRGB, getDesktop, \
	RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_HALIGN_CENTER, RT_VALIGN_CENTER, BT_SCALE
try:
	from enigma import RT_VALIGN_TOP, RT_WRAP
except ImportError:  # probe pe PC cu un enigma fals mai vechi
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
	# logica comuna cu pagina web /extensions: randurile, planurile, sursele, descarcarea listei, lucrarea opkg
	from Components import HdsExtensiiLucru as L
except ImportError:  # probe pe PC: dosarul Components in sys.path
	import HdsExtensiiLucru as L
# descarcarea sursei unui plugin (0.6.6): modulul luat prin HdsExtensiiLucru (acelasi si pentru pagina web)
S = L.S
try:
	from Components import HdsMeniuOrdine as O
except ImportError:
	import HdsMeniuOrdine as O
# DAL0912A: fila Instalate ca dale (grila de pictograme), dupa setarea config.usage.hds_extensii_aspect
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
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi daca nu exista (probele de pe PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textul se traduce la afisare, cu _t."""
	return text


# acelasi nume ca randul din meniu (data/menu.xml, plugin_selection: msgid "Plugins", in romana "Extensii")
TITLU = N_('Plugins')
JURNAL_OPKG = L.JURNAL_OPKG
DESCARCARE_AUTOMATA = 3600          # lista se descarca singura cel mult o data pe ora, la deschiderea ecranului
PAS_CAUTARE = 100                   # ms: cat de des se uita ecranul daca a terminat cautarea fisierelor .ipk (in fundal)
PAS_SCHIMBARI = 2000                # ms: cat de des se uita ecranul daca fisierele opkg s-au schimbat (pagina web)
PAS_SEMN_FIR = 50                   # ms: cat de des se uita ecranul daca firul a luat semnul fisierelor opkg (0.7.6)
FIR_SEMN = True                     # semnul fisierelor opkg pe un fir (0.7.6, FRY); False numai in probe: pe loc
_primaCitireCatalog = None


def _amprentaCatalog(c):
	"""FIR1512A: ce se vede din catalog (pachetele aratate, versiunile, textele, sursele) si ce folosesc planurile
	(dependentele ascunse din _toate, perechile python3), ca recitirea fortata sa nu refaca lista degeaba; pe lucrator."""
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
	"""Cel mult o prima citire in curs, chiar daca ecranul este inchis si redeschis."""
	global _primaCitireCatalog
	if L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
		return {'gata': True, 'generatie': -1, 'catalog': None, 'semn': None}
	if _primaCitireCatalog is not None and not _primaCitireCatalog['gata']:
		return _primaCitireCatalog
	# PLG1512A: prima cerere a procesului (catalogul pregatit la pornire se ia numai atunci, vezi citeste)
	prima = _primaCitireCatalog is None
	cerere = {'gata': False, 'generatie': P._generatie_strofe, 'catalog': None, 'semn': None}
	_primaCitireCatalog = cerere
	def citeste():
		try:
			# PLG1512A: numai la PRIMA citire a procesului (prima deschidere dupa pornire, nu o recitire dupa o lucrare):
			# catalogul citit in etapa pornirii (HdsExtensiiLucru.pregatesteCatalogul), daca nicio comanda opkg n-a
			# pornit de atunci (aceeasi generatie) si fisierele opkg au acelasi semn (stat, aici pe fir): fara citire
			if prima and getattr(L, '_PREGATIRE', {}).get('pornit') and not L._PREGATIRE['gata']:
				# pregatirea inca citeste (receptor incet, etapa oprita de termen): o asteptam aici, pe fir, in loc de
				# inca o citire intreaga in paralel cu ea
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
				# FIR1512A: si pentru pagina web si pentru urmatoarea deschidere (_pregateste: lista pe loc)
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


CAUTARE_LENTA = 10                  # s: dupa atat, textul spune ca un stick, un disc sau o retea raspunde greu
REPORNIRE_IMAGINE_MS = 5000         # ms: dupa o lucrare care a schimbat programul imaginii, interfata reporneste singura (0.7.7)
MESAJ_CAUTA_FISIERE = N_('Căutarea fișierelor rulează încă.')
MESAJ_CAUTA_RETEA = N_('Se caută deja în rețea.')
# descrierea care nu incape in panoul din dreapta se arata intreaga pe pagini care se schimba singure (sagetile sunt
# ale listei si ale filelor, deci nu raman taste pentru derulare): o pagina care nu e ultima se termina cu „…”, una
# care nu e prima incepe cu „…”; o pagina sta pe ecran cat sa se poata citi (PAGINA_SEMNE_PE_S), intre cele doua
# limite, apoi urmeaza cealalta; dupa ultima vine iar prima
CONTINUARE = '…'
# cate valori au randul lor in tabele (_puneValori)
RANDURI_VALORI = 6
PAGINA_SEMNE_PE_S = 15
PAGINA_MIN_MS = 6000
PAGINA_MAX_MS = 20000

# culorile din skinul HDSatelit si rezerva pentru un alt skin (0xRRGGBB, opac)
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
	'titlu': ('hdsBrandLight', 0x9FB4FF),   # titlul unei sectiuni din lista (_randSectiune)
}

ICOANA_INSTALATE = 'extensii'

# descarcarile listei (opkg update) se tin in Components/HdsExtensiiLucru.py pana se termina (si dupa inchiderea
# ecranului), ca sa le vada si pagina web; altfel colectorul de cicluri putea sterge IpkgComponent, iar destructorul
# lui eConsoleAppContainer omora opkg la jumatatea listei
_pastreazaPanaLaSfarsit = L.pastreazaPanaLaSfarsit


def _textModSigur():
	"""Fraza modului sigur pentru extensii (Components/HdsModSigur.textPentruExtensii), "" in afara lui."""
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
	"""0.7.6 (EXG; EX2: si fila Din fisier, si Aplicații): extensia cere o versiune mai noua a imaginii (refuzul
	HdsExtensiiLucru.EroareImagine): nimic instalat pe bucati; un mesaj si butonul care deschide Actualizare software
	(tot setul, cu Ce e nou si repornirea interfetei)"""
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
			# alfa FF ar fi citit de lista ca „culoare din sablon"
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
	"""(gFont, inaltimea randului) din aliasul skinului (<alias name="HdsExtensii..."/>), altfel rezerva scalata"""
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
	"""icoana unei categorii (liste/ext_<cheie>_<marime>.png din skin, prin <hdsparameters> HdsExtensiiImage);
	altfel icoana veche a pluginurilor"""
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
	"""Fisierele icoanei proprii, fara a importa sau porni pluginul. La un plugin: icoana descriptorului randului, apoi a
	celorlalti descriptori ai lui (geamanul din lista pluginurilor tine adesea icoana: XStreamity, TV Garden), apoi
	plugin.png din dosarul lui. O cale absoluta ramane cum e (os.path.join)."""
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
	"""Aceeasi rezerva ca icoana(), pentru pagina web."""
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
			# ceilalti descriptori se cauta numai cand randul n-are icoana lui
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


# de unde e un fisier .ipk (stick, disc, retea, memoria receptorului), textele scurtate: in Components/HdsExtensiiLucru.py
_eticheta_loc = L.etichetaLoc
_scurt = L.scurt
_de_unde = L.deUnde


def _incape(eticheta):
	"""functia text -> True cand textul incape pe un rand in Label-ul `eticheta` (cu noWrap), masurat cu fontul lui:
	eLabel.calculateSize fara RS_WRAP da latimea intregului rand (lib/gui/elabel.cpp). None cand nu se poate masura."""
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
	"""valorile pentru un Label cu cate un rand pe valoare, fiecare scurtata cu „…” cat sa incapa in latimea lui (inainte
	erau taiate la marginea widget-ului, fara semn): o cale (randul „Fișierul”, locurile de retea) la mijloc, ca sa
	ramana numele fisierului, restul la sfarsit. `rezerva`: cate semne incap, cand widget-ul nu se poate masura."""
	incape = _incape(eticheta) or rezerva
	rez = []
	for v in valori:
		v = P._curat(v, 400).replace('\n', ' ')
		rez.append(P.scurt_mijloc(v, incape) if v.startswith('/') else P.scurt_sfarsit(v, incape))
	return '\n'.join(rez)


def _randuriValori(ecran, nume):
	"""Etichetele valorilor, cate una pe rand (nume0, nume1...), cu Label: pot derula, un Label cu mai multe randuri nu."""
	for i in range(RANDURI_VALORI):
		ecran['%s%d' % (nume, i)] = Label('')


def _puneValori(ecran, nume, valori, rezerva):
	"""Valorile unui tabel: fiecare intreaga, pe randul ei, iar ce nu incape deruleaza, ca in restul imaginii. Skinul are randurile nume0...;
	altul, ramane cu un singur Label, cu valorile scurtate. Intoarce cate randuri s-au aratat pe randurile separate."""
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
	"""o pastila (fila, buton): chenarul e un dreptunghi plin dedesubt, nu border_width (acela muta textul in sus)"""
	if chenar_culoare is not None:
		e.append(MultiContentEntryText(pos=(x, y), size=(w, h), font=0, text='', backcolor=chenar_culoare,
			backcolor_sel=chenar_culoare))
		x, y, w, h = x + chenar, y + chenar, w - 2 * chenar, h - 2 * chenar
	e.append(MultiContentEntryText(pos=(x, y), size=(w, h), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
		text=text, color=culoare, color_sel=culoare, backcolor=fundal, backcolor_sel=fundal))


def _paginaDescriere(rest, incape, prima):
	"""(pagina, restul): cele mai multe cuvinte intregi de la inceputul lui `rest` care incap (incape(text) -> bool).
	O pagina care nu e ultima se termina cu „…”, una care nu e prima incepe cu „…”; semnele de punctuatie raman (nimic
	din text nu se pierde). Un cuvant singur prea lung se imparte intre pagini. Restul gol = ultima pagina."""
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
	# nici primul cuvant nu incape: se taie la un semn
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
	"""cat sta o pagina a descrierii pe ecran (ms), dupa lungimea ei"""
	return max(PAGINA_MIN_MS, min(PAGINA_MAX_MS, len(pagina) * 1000 // PAGINA_SEMNE_PE_S))


_text_versiuni = L.textVersiuni


def aspectMeniuVazut():
	"""Aspectul meniului principal asa cum se vede: dale numai cand skinul le are (Screens/Menu.py), altfel lista."""
	try:
		from Screens.Menu import aspectDale, skinulAreDale
		return 'dale' if aspectDale() and skinulAreDale() else 'lista'
	except Exception:
		return DL.aspectMeniu()


# DAL0912A: atributele listei din skin luate si de grila (locul, marimea, culorile, bara); cele de rand (degradeul,
# colturile, spatiile si chenarul randului ales din tema Simplu) nu, fiindca dala isi deseneaza singura fondul
ATRIBUTE_GRILA = ('position', 'size', 'zPosition', 'transparent', 'backgroundColor', 'foregroundColor', 'scrollbarMode')
# elementele asezate din cod, fara rand in skin (grila dalelor si eticheta ascunsa care masoara numele)
WIDGETURI_DIN_COD = ('grila', 'dalaMasura')
_fonduriDala = {}


def _fondDala(stare, procent, latime, inaltime):
	"""Fondul unei dale (imaginea dalelor meniului, HDSatelit/meniu/dala/<stare>-<procent>.png) la marimea celulei;
	None fara imagine (alt skin): atunci dala e un dreptunghi plin cu chenar."""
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
	# rezerva pentru un skin fara ecranul HdsExtensii (skinul HDSatelit are unul complet)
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

	# ultima descarcare a listei (automata, cu albastru sau din pagina web), pentru toata sesiunea:
	# HdsExtensiiLucru.STARE['ultima_descarcare']

	def __init__(self, session, fila='instalate', cautare=''):
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		# si PluginBrowser / PluginDownloadBrowser (subclase) folosesc acelasi ecran din skin
		self.skinName = 'HdsExtensii'
		self.setTitle(_t(TITLU))

		self.cautare = P._curat(cautare or '', 40).replace('\n', ' ').strip()
		self.filaInitiala = 'cautare' if self.cautare else fila
		self.surseDeschise = fila == 'surse'
		self.catalog = P.Catalog()
		self.pluginuri = []
		self.fisiere = None            # [FisierIpk] de pe stick, disc, memorie: cautate in fundal la deschiderea ecranului
		self.semnLocuriFisiere = None  # montarile si /tmp de la inceputul cautarii
		self.fisiereTaiate = False     # s-au gasit mai multe decat se arata (cele mai noi 300)
		self.fisiereRetea = None       # [FisierIpk] din locurile de retea, numai dupa ce utilizatorul cere cautarea acolo
		self.locuriRetea = []          # locurile de retea sarite de cautarea obisnuita (/media/net, montarile cifs/nfs...)
		self.cautareFisiere = None     # HdsPachete.CautareIpk asteptata (fara retea), cat ruleaza
		self.cautareRetea = None       # la fel, in retea
		self.anuntatLent = False
		self.file = []                 # [(id, eticheta, numar)]
		self.fila = 0
		self.decalajFile = 0
		self.pozitii = {}              # id fila -> randul ales ultima oara
		self.randuri = []
		self.filaDinaintea = fila if self.cautare else None
		self.descarca = None           # IpkgComponent al descarcarii listei, cat ruleaza
		self.liniiDescarcare = []
		self.mesajStare = ''
		self.culoareStare = 'eticheta'
		# filtrul listelor (0.6.7): feedul si felul aratate, tinut cat sta ecranul deschis (HdsExtensiiLucru, randul filtru)
		self.filtru = L.filtruGol()
		# dosarele din Disponibile (0.7.5) deschise sau inchise cu OK in sesiunea ecranului: {cheie: deschis}; celelalte
		# sunt cum vin din fabrica (L.dosareDeschiseImplicit)
		self.dosare = {}

		self['file'] = MenuList([], content=eListboxPythonMultiContent)
		self['lista'] = MenuList([], content=eListboxPythonMultiContent)
		# DAL0912A: fila Instalate ca dale. Grila e un al doilea MenuList, fara rand in skin (ecranul il face oricum, iar
		# skinAttributes gol il scuteste de „skin is missing”), asezat din cod peste lista (_pregatesteGrila); lista ramane
		# cum o da tema pentru celelalte file si pentru cine o vrea. dalaMasura: eticheta ascunsa care masoara numele.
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
			'left': (self.keyLeft, _t('Fila din stânga')),
			'right': (self.keyRight, _t('Fila din dreapta')),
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
		# P+/P- (si |<< >>|) pe pagini: contextul listei de canale; tastele colorate din el merg la aceleasi functii
		# MENU: Actualizeaza tot, din orice fila, cand sunt actualizari
		# DAL0912A: in grila (fila Instalate pe dale) CH+/CH- schimba fila, fiindca sagetile misca dala aleasa; paginile
		# raman pe |<< >>|; in liste CH+/CH- sunt pagini, ca pana acum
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
		# DAL0912A: tasta 0 comuta Extensiile intre lista si dale si tine minte alegerea (tastele colorate sunt ocupate;
		# dalele Extensiilor nu au cifre)
		self['aspectExtensii'] = HelpableActionMap(self, 'NumberActions', {
			'0': (self.keyComutaAspect, _t('Extensiile ca listă sau ca dale')),
		}, -1)

		self.timerSemn = eTimer()
		self.timerSemn.callback.append(self._miscaSemn)
		self.pasSemn = 0
		# rezultatul cautarii fisierelor .ipk (fir separat) se ia de aici, din firul principal
		self.timerCautare = eTimer()
		self.timerCautare.callback.append(self._verificaCautari)
		# o instalare, o stergere, o sursa sau o lista facute din pagina web (sau de alt program) schimba fisierele opkg:
		# ecranul se uita din cand in cand la semnul lor si, la intoarcerea in el, imediat (_verificaSchimbari)
		self.semnCatalog = None
		self.timerSchimbari = eTimer()
		self.timerSchimbari.callback.append(self._verificaSchimbari)
		self.timerIntoarcere = eTimer()
		self.timerIntoarcere.callback.append(self._verificaSchimbari)
		# semnul fisierelor opkg se ia pe un fir (0.7.6, FRY); rezultatul il ia ceasul acesta (_semnFirGata)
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
		# la intrare nicio fereastra peste lista: motivul fiecarui plugin sta pe randul lui. Ce a mai ramas de anuntat s-a vazut
		# la pornire (mytest.py); fereastra ramane numai dupa o instalare (_dupaActiune)
		self.onFirstExecBegin.append(plugins.resetWarnings)
		self.onShow.append(self._laAratare)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------------------ pregatire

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
		# descrierea din dreapta: locul ei din skin (cel mai de jos) si inceputul randurilor de detalii de deasupra ei,
		# ca sa urce sub ultimul rand aratat (_asazaDescrierea)
		try:
			d, e = self['dDescriere'].instance, self['dEtichete'].instance
			self.locDescriere = (d.position().x(), d.position().y(), d.size().width(), d.size().height(), e.position().y())
		except Exception:
			self.locDescriere = None
		self._pregatesteGrila()
		self['semn'].hide()
		self['pista'].hide()
		# FIR1512A (15.12.2026): la a doua deschidere (si dupa pagina web) lista se arata pe loc, din catalogul tinut minte
		# (L.catalogPublicat: fara nicio citire de disc pe interfata), dat ceasului primei citiri ca o citire deja terminata:
		# se arata la prima trecere prin bucla, dupa deschiderea ecranului, pe acelasi drum ca inainte. Apoi tot catalogul se
		# reciteste pe un fir (_pornesteSemnFir(forteaza=True)): stick-ul pus sau scos, limba meniului si pluginurile care se
		# actualizeaza singure nu schimba semnul fisierelor opkg; lista se reface numai daca s-a schimbat ceva. Inainte,
		# fiecare deschidere arata „Se incarca” si citea tot catalogul (pe H8 0,8 s de lucru Python care tinea GIL-ul).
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

	# ------------------------------------------------------------ dalele (DAL0912A)

	def _pregatesteGrila(self):
		"""Grila peste lista: atributele listei din skin (ATRIBUTE_GRILA), apoi orientarea in grila (lib/gui/elistbox.cpp,
		orGrid: Stanga/Dreapta o dala, Sus/Jos un rand), marimea celulei (HdsExtensiiDale.asezare), fonturile si fondurile.
		Selectia nativa umple celula cu culoarea fundalului listei, deci nu se vede (ca la dalele meniului): dala aleasa
		isi ia fondul ei in _dala. Orice eroare lasa Extensiile ca lista."""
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
			# eticheta de masura pe un rand, destul de lata (cu marimea 0 calculateSize rupea textul pe cuvinte si dadea
			# latimea celui mai lung cuvant: numele lungi pareau ca incap)
			masura.instance.setFont(gFont(HdsDale.FONT_DALA, a['nume'][4]))
			masura.instance.setNoWrap(1)
			masura.instance.resize(eSize(4 * w, 2 * a['nume'][5]))
			self.grilaGata = True
		except Exception as e:
			_jurnal('dalele nu se pot aseza, Extensiile raman lista: %s' % e)

	def _lista(self):
		"""Lista care se vede acum: grila (fila Instalate pe dale) sau lista."""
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
		# vine inaintea redesenarii celor doua dale (lista redeseneaza dala veche si cea noua dupa anunt)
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
		"""O dala a grilei: fondul (normala sau aleasa), pictograma extensiei, numele pe cel mult doua randuri si insigna
		randului din lista (Actualizare, Nu pornește...). Numele care nu incape se vede intreg pe dala aleasa, pe un rand
		care deruleaza (derularea randului ales din lib/gui/elistbox.cpp merge si in grila)."""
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
		png = icoanaRand(fel, obj, ic, 88, ih)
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
		"""Cursorul pe randul (fel, obj), daca e in fila aratata (dupa comutarea lista / dale)."""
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
		"""Prima aratare a listei: dupa prima citire sau, din FIR1512A, pe loc din catalogul tinut minte."""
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

	def _recitesteCatalog(self, gata=None):
		"""Acelasi inventar sigur si dupa o actiune, fara citiri de disc in callback."""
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
		# un semn inca in lucru pe fir isi termina firul singur; rezultatul lui nu mai e asteptat
		self.timerSemnFir.stop()
		self.semnFir = None
		self.timerCatalogPrimaCitire.stop()
		self.catalogPrimaCitire = None
		self._dupaRecitireCatalog = None
		self._opresteDescrierea()
		# o cautare de fisiere neterminata isi termina firul singura (HdsPachete._cautari); rezultatul ei nu mai e asteptat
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
		"""La intoarcerea in ecran (dupa o extensie deschisa, o tastatura, o intrebare): ce s-a schimbat intre timp se
		vede pe loc. Prin ceas (0 ms): cand se inchide ecranul instalarii, raspunsul lui (_dupaActiune) vine dupa aratare
		si reciteste el catalogul, deci ceasul nu-l mai citeste a doua oara."""
		if self.semnCatalog is not None:
			self.timerIntoarcere.start(0, True)

	def _verificaSchimbari(self):
		"""Din firul principal (eTimer): daca fisierele opkg s-au schimbat de cand s-a citit catalogul (o instalare, o
		stergere, o sursa sau o lista facute din pagina web sau de alt program), catalogul se citeste din nou; fila si randul
		raman. Nu cat ruleaza o lucrare opkg sau o descarcare a listei (fisierele sunt pe jumatate scrise, iar sfarsitul
		lor schimba semnul inca o data) si nici cat alt ecran e deasupra (atunci la intoarcere, _laAratare)."""
		if self.semnCatalog is None or getattr(self.session, 'current_dialog', self) is not self:
			return
		generatie = getattr(self.catalog, 'generatie_versiuni', 0)
		if generatie != getattr(self, 'generatieVersiuni', generatie):
			self.generatieVersiuni = generatie
			self._arataFila()
		self._verificaLocuriFisiere()
		# DAL0912A: lista / dale schimbat din pagina web sau din setari: fila se arata din nou, randul ramane
		aspect_ = DL.aspect(meniu=aspectMeniuVazut())
		if aspect_ != self.aspect:
			fel, obj, _x = self._selectat()
			self.aspect = aspect_
			self._aplicaAspect(fel, obj)
		# ordinea sau pluginurile ascunse schimbate din pagina web (0.7.5): lista se reface, fila si randul raman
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
		"""0.7.6 (FRY): semnul fisierelor opkg (HdsExtensiiLucru.semnCatalog: stat pe /etc/opkg, pe starea pachetelor si
		pe fiecare lista) se ia pe un fir, nu pe firul principal: il cere ceasul la 2 s, iar pe un SF8008 cu discul ocupat
		(jurnalul 2216 de la testeri) trei stat-uri au tinut imaginea si telecomanda pe loc 3,2 s. Un singur fir odata;
		_semnFirGata il compara din firul principal. FIR_SEMN False (numai probele): pe loc, ca inainte.
		FIR1512A: forteaza=True (dupa aratarea catalogului tinut minte) reciteste catalogul si cand semnul e acelasi; noul
		catalog se da ecranului numai daca difera ce se vede (_amprentaCatalog)."""
		if self.semnFir is not None:
			return
		lucrare = {'baza': self.semnCatalog, 'catalog': self.catalog, 'semn': None, 'gata': False,
			'generatie': P._generatie_strofe, 'forteaza': forteaza}

		def fa():
			try:
				lucrare['semn'] = L.semnCatalog(lucrare['catalog'])
				if forteaza or lucrare['semn'] != lucrare['baza']:
					# Numai starea Python; nu chemam niciun obiect grafic de aici.
					if self.semnFir is not lucrare or self.semnCatalog is not lucrare['baza']:
						return
					if getattr(self.session, 'current_dialog', self) is not self:
						return
					if self.descarca is not None or L.lucrareInCurs() or L.descarcareInCurs() or L.rezervaAsteapta():
						return
					# Semnul singur nu ajunge: si recitirea de dupa el poate dura secunde.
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
		"""Din firul principal (ceasul timerSemnFir): semnul luat pe fir, comparat cu cel al catalogului citit. Conditiile
		din _verificaSchimbari se cer din nou: in timp ce firul lucra s-a putut deschide alt ecran, porni o lucrare opkg sau
		reciti catalogul (atunci semnul e al celui vechi si nu mai conteaza)."""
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
		# un mesaj de asteptare ("Altă instalare rulează acum") nu mai e adevarat
		self.mesajStare = ''
		self._incarca(lucrare['catalog_nou'], lucrare['semn_nou'])
		self._arataFila()

	def _construiesteFile(self):
		idCurent = self.file[self.fila][0] if self.file and self.fila < len(self.file) else None
		file = []
		if self.cautare:
			file.append(('cautare', '„%s”' % self.cautare, len(self._randuriCautare())))
		numar = len(self.fisiere or ()) + len(self.fisiereRetea or ()) if self.fisiere is not None else None
		file += L.file(self.catalog, L.nrInstalate(self.catalog, self.pluginuri, plugins), numar)
		# Surse feeduri se deschide cu tasta verde si dispare la iesire.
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
			# cele de pe stick si disc, apoi cele din retea, apoi randul care porneste cautarea in retea
			rez = [('fisier', f, None) for f in (self.fisiere or []) + (self.fisiereRetea or [])]
			if self.locuriRetea:
				rez.append(('retea', None, None))
			return rez
		# randurile care trec de filtru (0.6.7), apoi, in Disponibile, numai cele din dosarele deschise (0.7.5)
		randuri = O.aplicaSortareExtensii(L, L.randuri(self.catalog, fila, self.pluginuri, plugins, self.cautare), fila)
		rez = L.cuRandFiltru(self.catalog, randuri,
			self.filtru, fila)
		if fila == 'instalate' and not self.cautare and not getattr(L, 'randIpkAscuns', lambda: False)():
			rez.insert(0, ('dinfisier', None, None))
		if fila == 'disponibile':
			rez = L.strangeDosare(rez, self.dosare, L.dosareDeschiseImplicit(rez, self.filtru, fila))
		# DAL0912A: pe dale fara titlurile de sectiune (starea e pe insigna dalei)
		if self._grilaPentru(fila):
			rez = DL.randuriGrila(rez)
		return rez

	def _dupaRepornire(self):
		"""pachetele instalate cu un plugin amanat pana la repornirea interfetei"""
		return L.dupaRepornire(self.catalog, plugins)

	# ------------------------------------------------------------ fisierele .ipk, cautate in fundal

	def _verificaLocuriFisiere(self):
		# Semnul se retine numai cand incepe cautarea. Un stick introdus in timpul ei cere inca o cautare dupa ea.
		if self.cautareFisiere is None and L.semnLocuriFisiere() != self.semnLocuriFisiere:
			self._cautaFisiere()
		# Si o cautare pornita din web trebuie vazuta aici, inclusiv dupa incarcarea unui fisier in /tmp.
		noi = False
		for retea, rezultat, cautare in ((False, 'fisiere', 'cautareFisiere'), (True, 'fisiereRetea', 'cautareRetea')):
			c = P.ultima_cautare(retea)
			if c is not None and c.gata and getattr(self, cautare) is None and getattr(self, rezultat) is not c.fisiere:
				setattr(self, cautare, c)
				noi = True
		if noi:
			self._verificaCautari()

	def _cautaFisiere(self, retea=False):
		"""porneste cautarea fisierelor .ipk intr-un fir separat (sau se leaga de cea care ruleaza deja); inainte rula
		in firul interfetei, care statea pe loc cat citea stickul, discul si dosarele de retea. Rezultatul il ia
		_verificaCautari. Fara retea, locurile de retea sunt sarite; `retea`: numai in ele, cerut de utilizator."""
		if retea:
			if self.cautareRetea is None:
				self.cautareRetea = P.cautare_ipk(list(self.locuriRetea))
		elif self.cautareFisiere is None:
			self.semnLocuriFisiere = L.semnLocuriFisiere()
			self.cautareFisiere = P.cautare_ipk()
		self.anuntatLent = False
		if not self.timerCautare.isActive():
			self.timerCautare.start(PAS_CAUTARE, False)
		self._semn()

	def _verificaCautari(self):
		"""din firul principal (eTimer), cat timp se asteapta o cautare: ia rezultatul cand firul a terminat"""
		gata = False
		c = self.cautareFisiere
		if c is not None and c.gata:
			self.cautareFisiere = None
			self.fisiere, self.fisiereTaiate, self.locuriRetea = c.fisiere, c.taiat, c.locuri_retea
			_jurnal('fisiere .ipk: %d%s in %.0f ms (fir separat); locuri de retea sarite: %s%s' % (len(c.fisiere),
				' (taiate)' if c.taiat else '', c.durata * 1000, ', '.join(c.locuri_retea) or 'niciunul',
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
			# textele spun acum ca un loc raspunde greu
			self.anuntatLent = True
			gata = True
		if gata:
			if self.mesajStare == _t(MESAJ_CAUTA_FISIERE) and self.cautareFisiere is None or \
					self.mesajStare == _t(MESAJ_CAUTA_RETEA) and self.cautareRetea is None:
				self.mesajStare = ''          # cautarea de care vorbea s-a terminat
			self._arataFisiereGasite()

	def _arataFisiereGasite(self):
		self._semn()
		fel, obj, _x = self._selectat() if self._idFila() == 'fisiere' else (None, None, None)
		self._construiesteFile()
		if self._idFila() != 'fisiere':
			# doar numarul de pe fila; randul ales in fila deschisa nu se misca
			self._deseneazaFile()
			return
		randuri = self._randuriFila('fisiere')
		i = None
		if fel == 'retea' and self.fisiereRetea and self.cautareRetea is None:
			# cautarea in retea s-a terminat cu randul ei ales: primul fisier gasit acolo
			i = next((k for k, r in enumerate(randuri) if r[0] == 'fisier' and r[1].retea), None)
		elif fel == 'retea':
			i = next((k for k, r in enumerate(randuri) if r[0] == 'retea'), None)
		elif fel == 'fisier':
			# acelasi fisier, dupa o cautare din nou (albastru, dupa o instalare)
			i = next((k for k, r in enumerate(randuri) if r[0] == 'fisier' and r[1].cale == obj.cale), None)
		if i is not None:
			self.pozitii['fisiere'] = i
		self._arataFila()

	def _sursa(self, nume):
		"""(eticheta scurta, adresa, e HD Satelit) a unei surse din configurare"""
		return L.sursa(self.catalog, nume)

	def _sursaPachet(self, p):
		return L.sursaPachet(self.catalog, p)

	# ------------------------------------------------------------ desen: file

	def _latimeFila(self, text):
		m = self.marimeFila
		return max(int(m * 4), int(len(text) * m * 0.56) + int(m * 1.6))

	def _deseneazaFile(self):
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
		# decalajul: fila aleasa trebuie sa se vada intreaga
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
			x += lat + spatiu
		if ultima < len(texte) - 1:
			e.append(MultiContentEntryText(pos=(w - sageata, 0), size=(sageata, h), font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
				text='>', color=c['eticheta'], color_sel=c['eticheta']))
		self['file'].setList([e])

	# ------------------------------------------------------------ desen: lista

	def _descriereRand(self, fel, obj, extra):
		"""(icoana, titlu, subtitlu, insigna, (fundal, text) insignei, textul mic din dreapta); randul retelei tine de
		cautarea acestui ecran, celelalte vin din Components/HdsExtensiiLucru.py (aceleasi si in pagina web)"""
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # probe PC cu Components in sys.path
			import HdsVarianteExtensii as V
		c = self.c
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
		ic, titlu, subtitlu, insigna, culoare, mic = V.descriereRand(L, self.catalog, fel, obj, extra)
		return (ic, titlu, subtitlu, insigna, (c[culoare], c['intunecat']) if culoare else None, mic)

	def _randSectiune(self, titlu, numar):
		"""Titlul unei sectiuni din feed: bara colorata, textul si numarul; nu se poate alege."""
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
		dreapta = int(40 * f)          # bara de derulare se deseneaza peste marginea din dreapta a randului
		latDreapta = int(330 * f)
		latT = max(40, W - xT - latDreapta - dreapta - int(12 * f))
		ic, titlu, subtitlu, insigna, culori, mic = self._descriereRand(fel, obj, extra)
		e = [None]
		png = icoanaRand(fel, obj, ic, 88)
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

	# ------------------------------------------------------------ fila curenta

	def _arataFila(self, pastreaza=True):
		fid = self._idFila()
		az = O.sortareExtensii(L) if fid == 'instalate' else False
		dupaPlugin = fid == 'instalate' and (az or getattr(self, '_sortareAratata', False))
		id_ = O.identitateExtensie(L, self._selectat(), self.pluginuri) if pastreaza and dupaPlugin and getattr(self, '_filaAratata', None) == fid else ''
		# randul tinut minte se citeste inainte de setList: setList anunta o schimbare de selectie (_laSchimbare), care
		# scria in pozitii[fila noua] randul ales in fila de dinainte (prima intrare intr-o fila nu incepea sus)
		i = self.pozitii.get(fid, 0) if pastreaza else 0
		# DAL0912A: fila Instalate pe dale (grila) sau lista; randul ales se tine minte inainte de schimbare
		self._puneGrila(self._grilaPentru(fid))
		self.randuri = self._randuriFila(fid)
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
			# pe titlul unei sectiuni nu sta cursorul: textul lui are culoarea randului ales, deci randul ar parea gol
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
			# 0.2.6: aici sunt numai extensiile puse de om; functiile imaginii sunt in meniu
			return _('Nu ai extensii instalate. Funcțiile imaginii sunt în meniu; extensii noi adaugi din celelalte file, cu '
				'Stânga și Dreapta.')
		if fid == 'cautare':
			return _t('Nimic nu se potrivește cu „%s”. Galben: altă căutare. EXIT: înapoi.') % self.cautare
		if fid == 'fisiere':
			if self.cautareFisiere is not None:
				return _t('Se caută fișiere .ipk pe stick, pe disc și în /tmp.') + ('\n' + _t('Un stick sau un disc răspunde greu.') if self.anuntatLent else '')
			return _t(L.TEXT_FARA_FISIERE)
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

	def _detalii(self, fel, obj, extra):
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # probe PC cu Components in sys.path
			import HdsVarianteExtensii as V
		if fel == 'retea':
			# randul retelei tine de cautarea acestui ecran; celelalte vin din Components/HdsExtensiiLucru.py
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
		else:
			d = V.detalii(L, self.catalog, fel, obj, extra)
			if fel == 'plugin' and self._idFila() == 'instalate':
				# ordinea si ascunderea (0.7.5), numai in fila Instalate
				d['indiciu'] = ' · '.join(x for x in (d['indiciu'], _t('MENU mută sau ascunde')) if x)
			if self._idFila() == 'instalate' and self.grilaGata:
				# DAL0912A: tasta 0 (lista / dale) si, pe dale, tastele filelor
				parti = [d['indiciu']] + ([_t('CH+/CH- schimbă fila'), _t('0 listă')] if self.grilaActiva else [_t('0 dale')])
				d['indiciu'] = ' · '.join(x for x in parti if x)
		ptr = icoanaRand(fel, obj, d['icoana'], 160) if d['icoana'] else None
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
		# insigna are un singur rand (noWrap): intreaga, deruleaza cand nu incape (lib/gui/elabel.h)
		self['dInsigna'].setText(P._curat(d['insigna'], 400).replace('\n', ' '))
		self._setCuloare('dInsigna', d['culoare'])
		self['dEtichete'].setText('\n'.join(d['etichete']))
		self.nValori = _puneValori(self, 'dValori', d['valori'], 30)
		self._asazaDescrierea(P._curat(d['descriere'], 1500))
		self['dIndiciu'].setText(d['indiciu'])

	def _asazaDescrierea(self, text):
		"""Descrierea din dreapta urca sub ultimul rand de detalii aratat (cu mai putine randuri incap mai multe randuri de
		text). Daca tot nu incape, descrierea intreaga se vede pe pagini care se schimba singure (_paginaDescriere,
		_paginaUrmatoare): prima se asaza acum, urmatoarea abia cand ii vine randul, deci o mutare a cursorului costa
		cat o singura pagina. Inaltimea se masoara cu fontul widget-ului (eLabel.calculateSize, cu randurile rupte ca pe
		ecran)."""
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

		# calculateSize da marimea literelor asezate, fara golul de deasupra primului rand: o marja mica, ca literele cu
		# coada ale ultimului rand sa nu fie taiate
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
		"""y-ul de sub randurile de detalii (etichetele si valorile lor), cu spatiul de dinaintea descrierii; fara randuri,
		inceputul lor. calculateSize da numai cutia literelor, deci un rand gol de la coada nu se numara: coloana
		etichetelor poate avea mai putine randuri cu litere decat a valorilor (locurile de retea: „Locul” si apoi
		etichete goale), de aceea se masoara amandoua si se ia marginea de jos cea mai mare."""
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
		"""pagina urmatoare a descrierii (din ceas): una deja asezata sau, prima data, asezata acum; dupa ultima, prima"""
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
		else:
			rosu, verde = L.taste(self.catalog, fel, obj, extra, self.pluginuri)
		if self._idFila() == 'actualizari' and self.randuri:
			verde = N_('Actualizează toate')
		# numele tastelor raman chei (L.taste); se traduc la afisare
		# verde: Surse feeduri, oriunde randul se deschide cu OK (Eduard, 04.11.2026)
		if self._idFila() == 'surse':
			verde = N_('Adaugă feed')
		elif self._idFila() != 'fisiere':
			verde = L.ETICHETA_SURSE
		# rosu nu sta degeaba (Eduard, 04.11.2026): actualizeaza ce are versiune noua; unde randul nu se poate sterge, in
		# Instalate actualizeaza tot, daca e ceva
		if fel in ('plugin', 'indisponibil') and extra is not None and extra.actualizare:
			rosu = N_('Actualizează')
		elif not rosu and L.filtruActiv(self.filtru, self._idFila()):
			rosu = N_('Arată tot')
		elif not rosu and self._idFila() == 'instalate' and self.catalog.actualizari():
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
		except ImportError:  # probele de pe PC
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
		# modul sigur (Components/HdsModSigur): pe fila extensiilor de pe receptor, fraza despre cele oprite, singura,
		# ca sa nu fie taiata (randul are noWrap)
		if fid == 'instalate':
			mod_sigur = _textModSigur()
			if mod_sigur:
				self['stare'].setText(mod_sigur)
				self._setCuloare('stare', 'chihlimbar')
				return
		parti = []
		culoare = 'eticheta'
		filtru = L.textStareFiltru(self.catalog, L.randuri(self.catalog, fid, self.pluginuri, plugins, self.cautare), self.filtru,
			fid) if fid not in ('fisiere', 'surse') else ''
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
			else:
				parti.append(_t('Fișiere .ipk de pe stick, de pe disc și din /tmp') + (' ' + _t('și din rețea') if self.fisiereRetea is not None else ''))
			if self.anuntatLent and culoare == 'chihlimbar':
				parti.append(_t('un loc răspunde greu'))
			elif self.fisiereTaiate:
				parti.append(_t('cele mai noi %d') % len(self.fisiere or ()))
		elif fid == 'surse':
			n = L.numarSurse(self.catalog)
			parti.append(_t('%d feeduri') % n if n != 1 else _t('un feed'))
		elif fid == 'cautare':
			parti.append(_t('Rezultatele căutării'))
		elif fid == 'instalate':
			# pluginurile ascunse cu MENU (0.7.5): cate sunt si cum se aduc inapoi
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

	# ------------------------------------------------------------ descarcarea listei (opkg update), in fundal

	def _descarcaAutomat(self):
		if not self.catalog.configurare.surse or not opkgProgram():
			return
		acum = time.time()
		# cel mult o data pe ora, si cand nu exista inca nicio lista: fara retea, altfel fiecare deschidere pornea din
		# nou opkg update si instalarea de pe stick astepta de fiecare data sfarsitul lui (albastru o porneste oricand)
		ultima = L.STARE['ultima_descarcare']
		if ultima and 0 <= acum - ultima < DESCARCARE_AUTOMATA:
			return
		# Ora din catalog supravietuieste repornirii interfetei. Lista adusa recent
		# de alta pagina sau inaintea repornirii nu cere inca un opkg update.
		# O sursa noua trebuie insa descarcata, chiar daca alta lista e proaspata.
		lista = self.catalog.varsta_liste
		surse = {n for n, _adresa in self.catalog.configurare.surse}
		if lista and 0 <= acum - lista < DESCARCARE_AUTOMATA and surse.issubset(self.catalog.surse_cu_lista):
			return
		self._descarcaLista(cerut=False)

	def _descarcaLista(self, cerut=True):
		if self.descarca is not None:
			return
		# ceruta de om (OK sau albastru): la sfarsit, ce contine lista (0.6.6); cea automata de la deschidere, nu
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
		# pornita si tinuta in Components/HdsExtensiiLucru.py (ora ultimei descarcari, jurnalul, pagina web o vede)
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
				# moneasoftware.com nu a raspuns, iar sursa pluginurilor externe a trecut pe serverul de rezerva (paza din
				# HdsExtensiiLucru.pornesteDescarcarea, inaintea acestui ascultator): lista se descarca inca o data, de acolo.
				# Ecranul spune ce se intampla si urmareste a doua descarcare ca pe a lui (_preiaRezerva); fereastra cu
				# rezultatul, daca omul a cerut lista, vine dupa ea
				self.liniiCazute = list(self.liniiDescarcare)
				self._mesaj(_t('Serverul principal nu răspunde. Lista se descarcă de pe serverul de rezervă.'), 'chihlimbar')
				self._arataFila()
				L.laRezerva(self._preiaRezerva)
				return
			# PLG1512A (15.12.2026, Eduard 11:29: lista de pluginuri in minute): listele au iesit octet cu octet aceleasi ca
			# in catalogul aratat (feedul nu s-a schimbat de la ultima descarcare, cazul obisnuit): catalogul ramane, se
			# schimba numai ora listei; pe Zgemma H8.2H a doua citire tinea 8 s (cald) si 20 s (prima deschidere)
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
		"""A doua descarcare, de pe serverul de rezerva al feedului extern (HdsExtensiiLucru.treciPeRezerva), urmarita ca o
		descarcare a ecranului: semnul se misca, iar la sfarsit catalogul, mesajul si fereastra ceruta, ca de obicei. d=None:
		nu a mai pornit (alta lucrare opkg ruleaza), deci ramane motivul primei descarcari."""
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
		"""semnul care se misca sub linia de stare: cat se descarca lista sau se cauta fisiere .ipk"""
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

	# ------------------------------------------------------------ taste

	def _nimic(self):
		pass

	def _muta(self, miscare):
		if not self.file:
			return
		# mesajul din linia de stare (un refuz, un motiv) tine de randul pe care a aparut: se sterge cand alegi alt rand
		# (inainte ramanea pana la schimbarea filei). Doar la tastele de mutare: setList anunta si el o schimbare de
		# selectie (randul 0, apoi cel tinut minte), iar un mesaj pus chiar atunci (sfarsitul descarcarii) trebuie sa ramana.
		inainte = self._lista().getSelectionIndex()
		miscare()
		self._treciPesteSectiune(inainte)
		if self.mesajStare and self._lista().getSelectionIndex() != inainte:
			self.mesajStare = ''
			self._stare()

	def _treciPesteSectiune(self, inainte):
		"""Cursorul nu sta pe un titlu de sectiune: merge mai departe in acelasi sens; la capatul listei ramane unde era."""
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
		# DAL0912A: in grila (fila Instalate pe dale) fila urmatoare, fiindca acolo Stanga/Dreapta misca dala; in filele
		# care raman liste tot pagina, ca pana acum (pe Viper CH/PAGE e singura tasta de pagina), iar filele tot cu
		# Stanga/Dreapta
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
		"""Tasta 0 (si MENU in Instalate): Extensiile din lista in dale si invers, tinut minte in setari
		(Components/HdsExtensiiDale.comuta). Randul ales ramane ales."""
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

	def keyLeft(self):
		# DAL0912A: pe dale Stanga/Dreapta misca dala aleasa (filele: CH+/CH-); o grila goala schimba fila, ca lista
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
			self._arataMotiv(obj)
		elif fel == 'pachet':
			if extra == 'repornire':
				self._reporneste()
			elif obj.actualizare:
				self._planActualizare([obj])
			elif not obj.instalat and (obj.se_poate_instala or obj.python2):
				# un pachet numai pentru Python 2: fereastra cu motivul si inlocuitorul (0.6.8)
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
		"""OK pe un dosar din Disponibile: il deschide sau il inchide; cursorul ramane pe randul dosarului"""
		fid = self._idFila()
		self.dosare[d.cheie] = not d.deschis
		randuri = self._randuriFila(fid)
		i = next((k for k, r in enumerate(randuri) if r[0] == 'dosar' and r[1].cheie == d.cheie), 0)
		self.pozitii[fid] = i
		self._arataFila()

	def _alegeFiltru(self):
		"""Fereastra de alegere a filtrului (feedurile si, in filele amestecate, felurile, cu numarul pachetelor), aceeasi
		ca a scanerelor (titlurile grupelor nu se pot alege)"""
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
			# pachet sau fisier numai pentru Python 2: verde instaleaza direct inlocuitorul pentru Python 3 (0.6.8)
			self._planInstalare(inl)
			return
		if self._idFila() == 'actualizari' and self.randuri:
			# toate actualizarile (ca MENU si ca in pagina web), si cand filtrul arata numai o parte
			self._planActualizare(self.catalog.actualizari())
		elif fel == 'plugin' and extra is not None and extra.actualizare:
			self._planActualizare([extra])
		else:
			self.keyOk()

	def _alegeAdaugare(self):
		"""Adauga feed: manual (numele si adresa) sau automat (pluginul de feeduri din Monea Software); Eduard, 04.11.2026"""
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
		# din lista (OK sau verde pe un rand „După repornire”) se intreaba intai: TryQuitMainloop intreaba doar cand
		# se inregistreaza ceva, altfel o apasare pe OK oprea televizorul pe loc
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
			# DAL0912A: comutarea lista / dale si din MENU (tot ce face tasta 0)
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
		# toate randurile din Instalate, nu numai cele lasate de filtru: mutarea e intre toate pluginurile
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
			# cursorul merge dupa pluginul mutat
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
		"""Din Surse feeduri inapoi la fila de dinainte."""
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
		"""Actualizeaza tot: toate pachetele instalate cu versiune noua, din orice feed; la unul singur, actualizarea
		lui (ca din randul lui)"""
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
			# din nou, in fundal; lista de pana acum ramane pe ecran pana vine cea noua. Reteaua se cauta din nou doar
			# daca a fost deschisa aici
			if self.cautareFisiere is not None:
				self._mesaj(_t(MESAJ_CAUTA_FISIERE), 'chihlimbar')
				return
			self._cautaFisiere()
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
		"""tasta albastra pe un pachet cu arhiva sursei (0.6.6): fereastra descarcarii (marimea si locul, intrebarea,
		progresul); o descarcare pornita deja (si din pagina web) se arata in loc de una noua"""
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

	# ------------------------------------------------------------ cautare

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
		# randul arata motivul unei deschideri cazute, iar cea reusita il sterge
		self._arataFila()

	def _deschideFaraPlugin(self, p):
		"""OK pe un pachet instalat fara rand in lista pluginurilor (tamiciav7, 14.11.2026): intrarea lui din meniu (EPGImport
		cu "Show in plugins" = Nu), ecranul modulelor de acces sau, la un pachet fara ecran, la ce foloseste"""
		d = L.deschidereFaraPlugin(self.catalog, p, plugins)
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
			# intrarea n-a pornit: macar unde e
			nota = L.notaFaraPlugin(d)
			self.session.open(MessageBox, '\n'.join(x for x in (
				_t('Extensia %s nu a putut porni.\n%s') % (p.titlu, P._curat(str(e), 200)), nota) if x),
				type=MessageBox.TYPE_ERROR)

	def _stergeCopia(self, e):
		"""Rosu pe copia dubla a unui plugin (TEH0212A): dosarul copiei sters dintr-o apasare, randul scos din lista."""
		from Components import HdsPluginDublu
		ok, text = HdsPluginDublu.sterge(e.get('path'), plugins)
		self._mesaj(text, 'bun' if ok else 'rau')
		if ok:
			self._arataFila()

	def _arataMotiv(self, e):
		"""OK pe un plugin care nu se poate deschide: repornirea, cand asteapta numai atat, altfel motivul intreg"""
		if e['fel'] == 'repornire':
			self._reporneste()
		else:
			self.session.open(MessageBox, plugins.textMotiv(e), type=MessageBox.TYPE_INFO)

	# ------------------------------------------------------------ planurile pentru HdsExtensiiActiune
	# (Components/HdsExtensiiLucru.py: aceleasi planuri si pentru pagina web; ecranul da functiile lui opkgArguments
	# si opkgProgram, pe care probele le inlocuiesc)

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
		# adresa scurtata: nota are doua randuri, iar o adresa lunga (pana la 300 de semne) impingea afara fraza
		# „Nu este verificat de HD Satelit”, care acum e si prima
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
		"""verde cand totul vine din sursa HD Satelit, altfel chihlimbar"""
		return L.culoareNota(self.catalog, pachete)

	def _deschide(self, plan):
		_jurnal('plan %s: %s' % (plan['fel'], plan['argumente']))
		# titlurile din lista, ca jurnalul instalarii sa spuna „DAB+ din satelit”, nu numele pachetului
		plan.setdefault('titluri', L.titluri(self.catalog))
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
		"""0.7.6 (EXG): extensia cere o versiune mai noua a imaginii (fereastra din spreActualizare)"""
		spreActualizare(self.session, eroare)

	def _planInstalare(self, p):
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # probe PC cu Components in sys.path
			import HdsVarianteExtensii as V
		if not self._poateLucra():
			return
		self._dinPlan(V.planInstalare(L, self.catalog, p, opkgArguments, self._notaExterne))

	def _pachetReinstalare(self):
		"""Identitatea instalata din catalogul curent, inclusiv pluginul indisponibil sau nepornit."""
		fel, obj, extra = self._selectat()
		p = obj if fel == 'pachet' else extra if fel in ('plugin', 'indisponibil') else None
		if p is None or p.nume != 'enigma2-plugin-extensions-ipaudiopro':
			return None
		p = self.catalog.pachete.get(p.nume)
		return p if p is not None and p.instalat else None

	def _planActualizare(self, pachete):
		try:
			from Components import HdsVarianteExtensii as V
		except ImportError:  # probe PC cu Components in sys.path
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
		except ImportError:  # probe PC cu Components in sys.path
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
		if isinstance(schimbat, tuple) and schimbat[:1] == ('inlocuitor',):
			# butonul "Instalează înlocuitorul" din fereastra unui pachet numai pentru Python 2 (0.6.8): confirmarea
			# obisnuita a instalarii pachetului pentru Python 3; dupa o verificare din sursa straina, catalogul e recitit
			if schimbat[2]:
				self._recitesteCatalog(lambda: self._dupaActiune(('inlocuitor', schimbat[1], False)))
				return
			p = self.catalog.pachete.get(schimbat[1])
			if p is not None and p.se_poate_instala:
				self._planInstalare(p)
			return
		if not schimbat:
			return
		# pluginurile le-a recitit deja HdsExtensiiActiune (reincarcaPluginuri), cand s-a terminat opkg; fisierele de pe
		# stick si disc se cauta din nou, in fundal (cele din retea raman: reteaua se deschide doar la cerere)
		if self.fisiere is not None:
			self._cautaFisiere()
		self.mesajStare = ''
		self._recitesteCatalog(self._avertismente)

	# ------------------------------------------------------------ surse

	def _adaugaSursa(self):
		# fereastra „Adaugă feed”: numele, adresa si nota intr-un singur loc (Screens/HdsAdaugaFeed.py)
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
		# scoasa din fisierul utilizatorului, cu lista ei descarcata (Components/HdsExtensiiLucru.py, ca in pagina web)
		eroare = L.stergeSursa(self.catalog, self.sursaDeSters)
		if eroare:
			self.session.open(MessageBox, eroare, type=MessageBox.TYPE_ERROR)
			return
		self._recitesteCatalog()


def reincarcaPluginuri():
	"""dupa opkg: pluginurile sterse dispar imediat; cele noi apar imediat doar daca nu cer repornire (in imaginea
	aceasta, un plugin nou fara needsRestart=False apare dupa repornirea interfetei: plugins.restartRequired).
	Components/HdsExtensiiLucru.reincarcaPluginuri, cu lista pluginurilor a ecranului."""
	return L.reincarcaPluginuri(plugins)


# iesirea opkg, intreaga, pentru service: /tmp/hds-extensii.log (Components/HdsExtensiiLucru.scrieJurnal)
_scrieJurnal = L.scrieJurnal


class HdsExtensiiActiune(Screen):
	"""Confirmarea (sursa, versiunea, marimea, ce se mai instaleaza) si apoi progresul pe loc: un semn care se misca,
	pasul curent si un jurnal scurt; la sfarsit rezultatul, spus simplu. Inchiderea intoarce True daca s-a schimbat
	ceva pe receptor. Lucrarea opkg (jurnalul, raspunsul N, reincarcarea pluginurilor, textele de la sfarsit, oprirea
	dupa un minut fara raspuns) e Components/HdsExtensiiLucru.Lucrare, aceeasi si pentru pagina web; aici e numai
	desenul ei."""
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
		self['subtitlu'] = Label(P._curat(plan.get('subtitlu', ''), 130))       # doua randuri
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

		# fereastra unui pachet numai pentru Python 2 (0.6.8) nu porneste opkg: numai motivul si inlocuitorul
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
		# INS2: plugin.png al pachetului cand e pe receptor (stergere, actualizare), altfel icoana categoriei; la o instalare
		# icoana pluginului apare la sfarsit (_gata)
		if not self._icoanaPachet():
			ptr = icoana(self.plan.get('icoana') or 'altele', 160)
			if ptr is not None:
				try:
					self['icoana'].instance.setPixmap(ptr)
				except Exception:
					pass
		if self.plan.get('nota'):
			self._setCuloare('nota', self.plan.get('notaCuloare') or 'chihlimbar')
		# valorile, acum ca widgeturile au marimea (in __init__ nu o au inca); ce nu incape deruleaza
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
		"""plugin.png al singurului pachet din plan (dosarul din info/<pachet>.list), scalat in chenarul icoanei, centrat;
		False cand nu e (pachet neinstalat, fara plugin, mai multe pachete)"""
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
		for k, text in enumerate(texte):
			# butoanele sunt chei romanesti (comparate in keyOk / keyVerde), traduse numai la desenare
			text = _t(text)
			lat = max(int(m * 7), int(len(text) * m * 0.58) + int(m * 2.4))
			ales_ = k == self.buton
			principal = k == 0 and self.faza == 'confirmare' and not self.plan.get('implicitRenunta')
			fundal = c['brand'] if ales_ else c['pista']
			culoare = c['alb'] if ales_ else (c['text'] if principal else c['text2'])
			_pastila(e, x, margine, lat, h - 2 * margine, text, fundal, culoare, c['alb'] if ales_ else None, chenar)
			x += lat + spatiu
		self['butoane'].setList([e])
		self['butoane'].show()

	# ------------------------------------------------------------ taste

	def _nimic(self):
		pass

	def keyLeft(self):
		if self.butoane and self.faza != 'lucru':
			self._butoane(self.butoane, max(0, self.buton - 1))

	def keyRight(self):
		if self.butoane and self.faza != 'lucru':
			self._butoane(self.butoane, min(len(self.butoane) - 1, self.buton + 1))

	def _inlocuitor(self):
		"""numele inlocuitorului pentru Python 3 de instalat (fereastra Python 2 sau refuzul de dupa verificare), sau None"""
		if self.python2:
			return self.plan.get('inlocuitor')
		if self.faza == 'gata' and self.lucrare is not None:
			return (self.lucrare.rezultat or {}).get('inlocuitor')
		return None

	def _laInlocuitor(self):
		# inchisa cu ('inlocuitor', nume, schimbat): ecranul Extensii deschide confirmarea instalarii lui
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
		# opkg nu se opreste la jumatatea unei instalari (starea pachetelor ar ramane amestecata); doar daca nu mai
		# scrie nimic de un minut (retea blocata), a doua apasare pe EXIT il opreste. Oprirea scrie intai randul din
		# jurnal, apoi stop() anunta sfarsitul (EVENT_DONE), deci fereastra trece in 'gata' si EXIT sau OK o inchid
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
		# 0.7.7 (UPD): repornirea ceruta de om opreste ceasul repornirii singure (o singura fereastra TryQuitMainloop)
		t = getattr(self, 'repornireImagine', None)
		if t is not None:
			t.stop()
			self.repornireImagine = None
		from Screens.Standby import TryQuitMainloop
		self.session.open(TryQuitMainloop, 3)

	def _repornireImagineAcum(self):
		"""ceasul repornirii singure (0.7.7, UPD): numai cand fereastra e inca deasupra (altfel omul a ales deja ceva)"""
		self.repornireImagine = None
		if self.execing:
			self._reporneste()

	# ------------------------------------------------------------ lucrul

	def _porneste(self):
		if L.lucrareInCurs():
			# o lucrare pornita din pagina web: opkg ruleaza o singura data (ar refuza oricum, cu lacatul lui)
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
		"""vestile lucrarii: ('jurnal', fel, text) si ('gata', cod)"""
		if ce == 'jurnal':
			self._adaugaJurnal(*date)
		elif ce == 'gata':
			self._gata(*date)

	def _adaugaJurnal(self, fel, text):
		"""randul nou din jurnalul scurt al lucrarii (fara repetari, cel mult 40)"""
		c = self.c
		h = self.inaltimeJurnal
		randuri = []
		# lista nu se deruleaza singura (fara selectie): se arata doar ultimele randuri care incap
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
		# textele de la sfarsit (aceleasi si in pagina web): Components/HdsExtensiiLucru.Lucrare._gata
		r = self.lucrare.rezultat
		if r.get('reusit') and self.plan.get('fel') in ('instaleaza', 'fisier'):
			self._icoanaPachet()       # INS2: pluginul abia pus are acum plugin.png pe disc
		self['titlu'].setText(r['titlu'])
		self['stare'].setText(r['stare'])
		self._setCuloare('stare', r['culoare'])
		# dupa o instalare care cere repornire e ales Mai tarziu: un OK apasat in timpul instalarii (ca sa vezi daca
		# s-a terminat) nu reporneste interfata; repornirea ramane la Stanga + OK sau la verde
		self._butoane(r['butoane'], r['ales'])
		if r.get('imagine_schimbata') and not r.get('repornire_singura'):
			# 0.7.7 (UPD, TODO 16.11 00:10): programul imaginii s-a schimbat pe disc; procesul vechi nu mai poate incarca
			# pluginurile noi, deci interfata reporneste singura dupa ce omul a apucat sa citeasca (TryQuitMainloop intreaba
			# numai cand o inregistrare e in curs). Din 0.7.8 (RIA) o face Components/HdsActualizari (repornire_singura in
			# rezultat), cu numaratoarea pe televizor; ceasul de aici ramane numai cu un modul mai vechi in memorie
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
	"""Descarcarea sursei deschise a unui plugin (tasta albastra "Descarcă sursa", 0.6.6): intai
	marimea si locul (pe un fir), apoi intrebarea cu marimea si locul (stick-ul are intaietate), apoi progresul (bara pe
	pista ferestrei), la sfarsit calea fisierului. Desenul e al ferestrei HdsExtensiiActiune (acelasi skin, aceleasi
	widget-uri); lucrul e Components/HdsSursaPachet.Descarcare, acelasi si pentru pagina web. EXIT in timpul descarcarii
	intreaba, apoi o opreste (fisierul partial se sterge); EXIT inainte sau dupa inchide."""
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
		# inchisa inainte de pornire (Renunta, EXIT): descarcarea nu mai e cea curenta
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
		# nota (mesajele lungi, pe mai multe randuri) creste pana la butoane: jurnalul nu se foloseste aici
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

	@property
	def plan(self):
		# _butoane (luat din HdsExtensiiActiune) citeste plan.get('implicitRenunta')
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
		"""un mesaj lung (intrebarea, sfarsitul): in nota, pe mai multe randuri; randul de stare se ascunde"""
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
			# intrebarea intreaga (cu marimea si stick-ul) in nota, pe mai multe randuri; avertismentul numai la un
			# fisier mare (de la 100 MB)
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
			# negasit, fara-loc, gata, oprit, eroare
			self['pista'].hide()
			self['semn'].hide()
			if f == 'gata':
				self['titlu'].setText(_t('Sursa pluginului %s s-a descărcat') % d.titlu)
				self._randuri([(_t('Arhiva'), d.fisier), (_t('Mărimea'), P.marime_text(d.citit)), (_t('Locul'), d.cale)])
			text = d.text_fara_loc() if f == 'fara-loc' else d.text_sfarsit()
			self._nota(text, 'bun' if f == 'gata' else 'chihlimbar')
			self.timer.stop()
			self._butoane([N_('Închide')], 0)

	# ------------------------------------------------------------ taste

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
