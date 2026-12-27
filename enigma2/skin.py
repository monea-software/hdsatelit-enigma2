# Modificat de moneasoftware.com si hdsatelit.com, 2026
from Tools.Profile import profile
profile("LOAD:ElementTree")
import xml.etree.ElementTree
import re
from os import path
from sys import modules
from glob import glob
from traceback import print_exc
from weakref import WeakKeyDictionary

profile("LOAD:enigma_skin")
from enigma import eSize, ePoint, gFont, eWindow, eLabel, ePixmap, eWindowStyleManager, \
	addFont, gRGB, eWindowStyleSkinned, getDesktop
from Components.config import ConfigSubsection, ConfigText, ConfigSelection, ConfigYesNo, config
from Components.Converter.Converter import Converter
from Components.Sources.Source import Source, ObsoleteSource
from Tools.Directories import resolveFilename, SCOPE_SKIN, SCOPE_SKIN_IMAGE, SCOPE_FONTS, SCOPE_CURRENT_SKIN, SCOPE_CONFIG, fileExists
from Tools.Import import my_import
from Tools.LoadPixmap import LoadPixmap

# Rule of this module: a mistake in a skin never stops the receiver. Every problem is written to
# the log as "[Skin] ..." and collected in `warnings` (shown once after start); the faulty
# widget, color or font is skipped and everything else is still drawn.

colorNames = dict()
# HDSatelit 0.7.4: culorile din <colors> al caror value e un degrade ("a,b[,c],directie[,alphablend]", skin-urile straine:
# <color name="ListSelection" value="selection,selectionShade,vertical"/>): nume -> textul degradeului. colorNames are
# atunci prima culoare (ce desena si inainte), iar degradeul se ia oriunde se cere unul.
gradients = dict()
# HDSatelit 0.7.4: latimea unui caracter din <alias width="..."/> (skin-urile straine; "w" si "h" in coordonate). fonts ramane cu
# trei campuri (ecranele noastre il despacheteaza asa).
latimiFont = dict()

class _Fonturi(dict):
	"""fonts: aliasul -> (font, size, height). 0.7.5 (MOH): temele scrise pentru OE-Alliance pun aici si patru valori
	(font, size, height, width; MohammedSkin la pornire); se pastreaza primele trei, iar latimea merge in latimiFont, ca la
	<alias width="..."/>. Altfel parseFont si ecranele noastre, care despacheteaza trei, cadeau pe acel alias."""
	def __setitem__(self, nume, valoare):
		if isinstance(valoare, (tuple, list)) and len(valoare) > 3:
			try:
				latimiFont[nume] = int(valoare[3])
			except (TypeError, ValueError):
				pass
			valoare = tuple(valoare[:3])
		dict.__setitem__(self, nume, valoare)

	def update(self, *a, **k):
		for nume, valoare in dict(*a, **k).items():
			self[nume] = valoare

	def setdefault(self, nume, valoare=None):
		if nume not in self:
			self[nume] = valoare
		return self[nume]

fonts = _Fonturi()   # <alias name="Body" font="Regular" size="30" height="40"/> -> (font, size, height)
parameters = dict()  # <parameter name="X" value="1,2,3"/> -> (1, 2, 3); from <hdsparameters> also image paths
warnings = [ ]
MAX_WARNINGS = 50
_reportedAttributes = set()

def skinWarning(message):
	print("[Skin] %s" % message)
	if len(warnings) < MAX_WARNINGS and message not in warnings:
		warnings.append(message)

def skinNotice(message):
	# expected differences with skins written for other images: log only, no popup
	print("[Skin] %s" % message)

def dump(x, i=0):
	print(" " * i + str(x))
	try:
		for n in x.childNodes:
			dump(n, i + 1)
	except:
		None

class SkinError(Exception):
	def __init__(self, message):
		self.msg = message

	def __str__(self):
		return "{%s}: %s" % (config.skin.primary_skin.value, self.msg)

dom_skins = [ ]
_surseSkin = {}
_xmlAfisaj = set()
_afisajeSkin = WeakKeyDictionary()
# HDSatelit 0.7.7 (CPP, 16.11.2026): _caiPoze si _uitaCaiPoze definite inaintea lui loadSkin. TSR (fb7a51fda) le cheama in
# loadSkin, care ruleaza la importul modulului (randurile cu loadSkin(...) de mai jos); definite mai jos, dadeau NameError si
# interfata nu pornea (nicio tema). Ce tin minte: vezi comentariul de langa resolveSkinImage.
_caiPoze = {}

def _uitaCaiPoze():
	_caiPoze.clear()
	pregatite = modules.get("Tools.HdsResurseTema")
	if pregatite is not None:
		pregatite.invalideaza()
	memorie = modules.get("Tools.HdsCautareTema")
	if memorie is not None:
		memorie.invalideaza()
	_afisajeSkin.clear()
	incarcator = modules.get("Tools.LoadPixmap")
	if incarcator is not None and hasattr(incarcator, "uitaPixmapActuale"):
		incarcator.uitaPixmapActuale()
	# Aceleasi puncte de incarcare/reincarcare invalideaza si XML-ul incorporat.
	_uitaCaiPoze._xmlEcrane = {}

def _citesteXml(filename):
	# HDSatelit: si fisierele temelor cu randuri salvate in codarea veche a limbii, nu in UTF-8 (MERCUS-FHD, forum 1342):
	# Components/HdsSkinuri.citesteXml, numai dupa refuzul lui expat; un fisier bun se citeste ca pana acum
	try:
		from Components.HdsSkinuri import citesteXml
	except ImportError:
		return xml.etree.ElementTree.parse(filename).getroot()
	return citesteXml(filename)

def loadSkin(name = None, scope = SCOPE_SKIN, desktop = None, screenID = None, filename = None):
	# read the skin. HDSatelit: si cu numele argumentelor OE-Alliance (filename=, desktop=, screenID=), ca la pluginurile
	# scrise pentru acele imagini; desktop/screenID nu schimba nimic aici (datele se incarca in loadSkinData)
	if name is None:
		name = filename
	_uitaCaiPoze()
	filename = resolveFilename(scope, name)
	mpath = path.dirname(filename) + "/"
	radacina = _citesteXml(filename)
	dom_skins.append((mpath, radacina))
	_surseSkin[id(radacina)] = name
	return radacina

# HDSatelit: tema externa aleasa de om. Tot ce s-a adaugat pentru temele scrise de altii (includerile, pozitiile relative,
# convertoarele cu tipuri in plus, rezerva unui ecran care nu se poate folosi: Components/HdsTemaExterna.py) se aplica numai
# ecranelor din dosarele de aici. Cu tema HD Satelit (Clasic, Pro) multimea e goala si nimic din ele nu ruleaza.
dosareSkinStraine = set()
# ce nu s-a putut din tema: numele ecranului -> {"rezerva": motivul sau None, "lipsa": [componentele lipsa]}
raportTema = dict()
_modulTema = [ ]

def _Tema():
	if not _modulTema:
		from Components import HdsTemaExterna
		_modulTema.append(HdsTemaExterna)
	return _modulTema[0]

def rezolutiaPrimitaDePlaca(xres, yres):
	"""R2K 0.7.5: cere placii interfata de xres x yres si intoarce ce a primit (latime, inaltime). Driverul poate refuza
	(hi_fb.ko pe HiSilicon nu trece de 1920x1080): atunci gFBDC ramane pe modul vechi si intoarce marimea aceea. Cand
	placa a primit-o, setResolution din loadSingleSkinData nu mai schimba nimic. None cand nu se poate intreba."""
	from enigma import gMainDC
	dc = gMainDC.getInstance()
	dc.setResolution(xres, yres)
	return dc.resolutionX(), dc.resolutionY()

def pregatesteTemaExterna(name):
	"""Dupa loadSkin pe tema aleasa de om: includerile puse la loc, rezolutia verificata, dosarul tinut minte. O tema stricata iese din
	lista si arunca exceptie, iar skin.py revine la HDSatelit."""
	mpath, radacina = dom_skins[-1]
	try:
		if radacina.find("include") is not None:
			_Tema().puneIncluderile(radacina, mpath, resolveFilename(SCOPE_SKIN, name), resolveFilename(SCOPE_SKIN, ""))
		_Tema().verificaRezolutia(radacina)
		# R2K: placa primeste rezolutia temei? (hi_fb pe HiSilicon refuza peste 1920x1080; Fury-FHD pe 2K)
		_Tema().verificaRezolutiaPlacii(radacina, rezolutiaPrimitaDePlaca)
	except Exception:
		dom_skins.pop()
		raise
	_Tema().pornesteImportul()
	dosareSkinStraine.add(mpath)

# HDSatelit 0.7.4 (TL): sabloanele listei de canale, ca in standardul OE-Alliance (advanced/channel-styles,
# template-reference): <template component="serviceList" name="..." fonts="..."><mode name="services|bouquets|other">...
# in skinTemplates.xml langa tema aleasa (si skinUserTemplates.xml), altfel in widgeturile ecranelor temei. Numele cerute de
# pluginurile temelor (UmbraSettings: componentTemplates, domScreens, reloadSkinTemplates; config.channelSelection.screenStyle
# si widgetStyle). Se citesc numai pentru o tema straina; cu tema HD Satelit registrul ramane gol si setarile au numai
# „lista clasica”. Ca acolo, din fabrica lista ramane cea clasica (screenStyle gol). Lista de canale nu se deseneaza inca
# dupa sablon: registrul si setarile sunt pentru pluginurile temelor (vezi STADIU-TL-SABLOANE-RETEA.md).
class ComponentTemplates(object):
	"""sabloanele cu component= din tema: (componenta, nume) -> elementul <template>; ultimul cu acelasi nume castiga"""
	def __init__(self):
		self.changedTimes = {}
		self.templates = {}

	def add(self, template, fileName=None):
		if fileName and fileName not in self.changedTimes:
			try:
				self.changedTimes[fileName] = path.getmtime(fileName)
			except OSError:
				self.changedTimes[fileName] = None
		component = template.get("component")
		name = template.get("name")
		if component and name:
			self.templates.setdefault(component, {})[name] = template

	def clear(self):
		self.templates = {}
		self.changedTimes = {}

	def get(self, component, name):
		return self.templates.get(component, {}).get(name)

	def names(self, component):
		if component in self.templates:
			return list(self.templates[component].keys())
		return None

	def isChanged(self):
		for fileName, timp in self.changedTimes.items():
			try:
				if path.getmtime(fileName) != timp:
					return True
			except OSError:
				if timp is not None:
					return True
		return False

componentTemplates = ComponentTemplates()
# fisierul skin.xml al temei alese (cale relativa la SCOPE_SKIN), cum il stiu pluginurile temelor
currentPrimarySkin = "HDSatelit/skin.xml"
COMPONENTE_SABLOANE = ("serviceList",)

class _EcraneDom(object):
	"""domScreens: numele ecranului -> (elementul <screen>, dosarul fisierului), primul gasit in ordinea cautarii
	(ca lookupScreen); citit din dom_skins la fiecare folosire, deci mereu la zi.
	0.7.5 (MOH): se si scrie, ca dictionarul OE-Alliance. Temele care isi fac ferestre la pornire (MohammedSkin:
	domScreens["MohammedAuto_1"] = (element, dosar), apoi readSkin cu acel nume) le pun in _ecraneScrise; ce e scris trece
	inaintea fisierelor si il gasesc lookupScreen, lookupScreenTema si readSkin. Stergerea scoate numai ce a fost scris.
	Dosarul se scrie ca in dom_skins (cu / la sfarsit), altfel ecranul nu e socotit al temei straine."""
	def _toate(self):
		rez = dict(_ecraneScrise)
		for (mpath, radacina) in dom_skins:
			for x in radacina.findall("screen"):
				nume = x.attrib.get("name")
				if nume and nume not in rez:
					rez[nume] = (x, mpath)
		return rez

	def items(self):
		return self._toate().items()

	def keys(self):
		return self._toate().keys()

	def values(self):
		return self._toate().values()

	def get(self, nume, implicit=None):
		return self._toate().get(nume, implicit)

	def __getitem__(self, nume):
		return self._toate()[nume]

	def __contains__(self, nume):
		if nume in _ecraneScrise:
			return True
		for _cale, radacina in dom_skins:
			for element in radacina:
				if element.tag == 'screen' and element.get('name') and element.get('name') == nume:
					return True
		return False

	def __iter__(self):
		return iter(self._toate())

	def __len__(self):
		return len(self._toate())

	def __setitem__(self, nume, valoare):
		element, dosar = valoare[0], (valoare[1] if len(valoare) > 1 else "")
		_ecraneScrise[nume] = (element, dosar)

	def __delitem__(self, nume):
		del _ecraneScrise[nume]

	def setdefault(self, nume, valoare=None):
		gasit = self.get(nume)
		if gasit is None:
			self[nume] = valoare
			gasit = _ecraneScrise[nume]
		return gasit

	def pop(self, nume, *implicit):
		return _ecraneScrise.pop(nume, *implicit)

	def update(self, *a, **k):
		for nume, valoare in dict(*a, **k).items():
			self[nume] = valoare

	def clear(self):
		_ecraneScrise.clear()

# ecranele puse de teme in domScreens: nume -> (element, dosar)
_ecraneScrise = {}
domScreens = _EcraneDom()

def _ecranScris(name, style_id):
	"""(element, dosar) scris in domScreens pentru numele dat si stilul cerut (televizor / afisaj), sau None"""
	gasit = _ecraneScrise.get(name)
	if gasit is None:
		return None
	try:
		screen_style_id = int(gasit[0].attrib.get('id', '-1'))
	except (ValueError, AttributeError):
		screen_style_id = -1
	if screen_style_id == -1 and name.find('ummary') > 0:
		screen_style_id = 1
	if (style_id != 2 and screen_style_id == -1) or screen_style_id == style_id:
		return gasit
	return None

def loadSkinTemplates(skinTemplatesFileNames):
	"""sabloanele cu component= cunoscut: din fisierele date (<skin><template .../></skin>), altfel din ecranele temei"""
	def adauga(template, fileName):
		if template.get("component", "") in COMPONENTE_SABLOANE:
			componentTemplates.add(template, fileName)
	if skinTemplatesFileNames:
		for fileName in skinTemplatesFileNames:
			try:
				radacina = _citesteXml(fileName)
			except Exception as err:
				skinWarning("sabloanele din %s nu s-au citit: %s" % (fileName, err))
				continue
			for template in radacina.findall("template"):
				adauga(template, fileName)
	else:
		for (mpath, radacina) in dom_skins:
			if mpath not in dosareSkinStraine:
				continue
			for template in radacina.findall(".//widget/templates/template"):
				adauga(template, None)

def reloadSkinTemplates(clear=False):
	"""sabloanele temei alese: skinTemplates.xml langa skin.xml si skinUserTemplates.xml (din dosarul temei); fara ele, din
	ecrane. Cu tema HD Satelit nu se citeste nimic. Dupa citire se refac alegerile setarilor listei de canale."""
	if clear:
		componentTemplates.clear()
	fisiere = []
	if dosareSkinStraine:
		for nume in (path.join(path.dirname(currentPrimarySkin), "skinTemplates.xml"), path.join(path.dirname(currentPrimarySkin), "skinUserTemplates.xml")):
			cale = resolveFilename(SCOPE_SKIN, nume)
			if path.isfile(cale):
				fisiere.append(cale)
		loadSkinTemplates(fisiere)
	refreshChannelSelectionStyleChoices()

def getcomponentTemplateNames(component):
	return componentTemplates.names(component)

def refreshChannelSelectionStyleChoices():
	"""config.channelSelection.screenStyle (ecranele temei cu base="ChannelSelection"; "" = lista clasica, din fabrica) si
	widgetStyle (sabloanele serviceList; primul din fabrica), ca in standard; nu sunt in meniurile noastre"""
	if getattr(config, "channelSelection", None) is None:
		config.channelSelection = ConfigSubsection()
	ecrane = [("", "Lista clasică")]
	stiluri = componentTemplates.names("serviceList") or []
	if stiluri:
		for nume, (element, _p) in domScreens.items():
			if element.get("base") == "ChannelSelection":
				ecrane.append((nume, element.get("label", nume)))
	sabloane = [(stil, stil) for stil in stiluri]
	for nume, alegeri, implicit in (("screenStyle", ecrane, ""), ("widgetStyle", sabloane or [("", "")], stiluri[0] if stiluri else "")):
		setare = getattr(config.channelSelection, nume, None)
		if setare is None:
			setattr(config.channelSelection, nume, ConfigSelection(default=implicit, choices=alegeri))
		else:
			setare.setChoices(alegeri, default=implicit)
	# cerute de sabloane (conditional="config.channelSelection.piconRatio.value == 167", 42 de randuri in corpusul de teme)
	# si de pluginul de setari al temei Umbra (showNumber, showPicon...); ca in standard, numai daca lipsesc, fara meniu
	if getattr(config.channelSelection, "piconRatio", None) is None:
		config.channelSelection.piconRatio = ConfigSelection(default=167, choices=[(167, "16:10"), (235, "1:2.35"), (250, "1:2.5")])
	for nume in ("showNumber", "showPicon", "showProgress", "showCryptoIcon", "showServiceTypeIcon", "showTimers"):
		if getattr(config.channelSelection, nume, None) is None:
			setattr(config.channelSelection, nume, ConfigYesNo(default=True))

# skins are loaded in order of priority: the skin with the highest priority is loaded last
# (usually the user-provided skin). loadSingleSkinData (colors, fonts, window style) is applied
# in ascending priority; dom_skins keeps the screens in descending priority, so the first screen
# found is used.
config.skin = ConfigSubsection()


def _progresColoratSchimbat(element):
	# Bara pastreaza culorile temei; alegerea se vede la redesenare.
	from enigma import eSlider
	eSlider.setForegroundGradientEnabled(element.value)


config.skin.progres_colorat = ConfigYesNo(default=True)
config.skin.progres_colorat.addNotifier(_progresColoratSchimbat)

AFISAJ_HDS = "HDSatelit/display/skin_display.xml"
AFISAJ_MONO_HDS = "HDSatelit/display/skin_display128.xml"
AFISAJ_DM7080_HDS = "HDSatelit/display/skin_display_dm7080.xml"
config.skin.hds_mono = ConfigYesNo(default=False)


def afisajMonocromDisponibil():
	try:
		size = getDesktop(1).size()
		from enigma import eDBoxLCD
		return (size.width(), size.height()) in ((128, 64), (132, 64)) and eDBoxLCD.getInstance().detected()
	except Exception:
		return False


def afisajImplicit():
	# Geometria vine din driver, inclusiv cand imaginea porneste prin NeoBoot.
	try:
		s = getDesktop(1).size()
		try:
			from boxbranding import getMachineBuild
			model = getMachineBuild()
		except ImportError:
			model = ""
		if model == "dm7080" and afisajMonocromDisponibil():
			return AFISAJ_DM7080_HDS
		if (s.width(), s.height()) in ((480, 320), (400, 240), (800, 480)):
			return AFISAJ_HDS
	except Exception:
		pass
	return ""


config.skin.display_skin = ConfigText(default=afisajImplicit())
# Alegerea explicita a temei proprii se pastreaza si cand coincide cu implicitul.
config.skin.display_skin.save_forced = True


def fisierAfisaj(nume):
	filename = resolveFilename(SCOPE_SKIN, nume)
	if not fileExists(filename) and not path.isabs(nume):
		filename = resolveFilename(SCOPE_SKIN, path.join("display", nume))
	return filename


def citesteAfisaj(nume):
	"""Citeste un XML LCD fara sa schimbe setarea salvata sau numele ecranelor."""
	filename = fisierAfisaj(nume)
	radacina = _citesteXml(filename)
	if radacina.tag != "skin" or not radacina.findall("screen"):
		raise ValueError("fisierul nu contine ecrane de afisaj")
	for tip in ("output", "windowstyle"):
		if any(c.get("id") not in ("1", "2") for c in radacina.findall(tip)):
			raise ValueError("fisierul contine un desktop care nu este LCD")
	if any(c.get("id") not in (None, "1", "2") for c in radacina.findall("screen")):
		raise ValueError("fisierul contine ecrane care nu sunt LCD")
	# Un XML LCD separat poate omite id. El nu trebuie sa intre pe televizor.
	try:
		stil = str(getDesktop(1).getStyleID())
	except Exception:
		stil = "1"
	if stil not in ("1", "2"):
		stil = "1"
	for ecran in radacina.findall("screen"):
		if ecran.get("id") is None:
			ecran.set("id", stil)
	return filename, radacina


def incarcaAfisaj(skin_tv=None, rezerva=False):
	"""Tema LCD explicita, apoi tema TV; rezerva proprie se incarca dupa ele."""
	if rezerva:
		alegeri = [afisajImplicit()]
	elif _mediu.get("HDS_MOD_SIGUR") == "1":
		return
	else:
		ales = config.skin.display_skin.value
		explicit = getattr(config.skin.display_skin, "saved_value", None) is not None
		alegeri = [ales] if ales and (ales != AFISAJ_HDS or explicit) else []
		if not alegeri and skin_tv and not explicit:
			alegeri = [path.join(path.dirname(skin_tv), "skin_display.xml").replace("\\", "/")]
	if _mediu.get("HDS_MOD_SIGUR") != "1" and config.skin.hds_mono.value and afisajMonocromDisponibil():
		alegeri = [AFISAJ_MONO_HDS] + alegeri
	for nume in alegeri:
		if nume == AFISAJ_HDS and not afisajImplicit():
			continue
		if not nume or not fileExists(fisierAfisaj(nume)):
			continue
		if any(_surseSkin.get(id(r)) == nume for _p, r in dom_skins):
			continue
		try:
			filename, radacina = citesteAfisaj(nume)
			dom_skins.append((path.dirname(filename) + "/", radacina))
			_surseSkin[id(radacina)] = nume
			_xmlAfisaj.add(id(radacina))
			return
		except Exception as err:
			skinNotice("afisajul %s nu s-a incarcat: %s" % (nume, err))


def afisajExternActiv():
	"""Sursa LCD externa incarcata; un Summary TV generic nu ocupa afisajul."""
	for _dosar, radacina in dom_skins:
		nume = _surseSkin.get(id(radacina), "")
		if id(radacina) in _xmlAfisaj:
			return "" if nume == AFISAJ_HDS else nume
		if not nume or nume in ("HDSatelit/skin.xml", "HDSatelit/skin_pro.xml", TEMA_FUNDAL_FISIER, "skin_default.xml"):
			continue
		# Metadatele XML se cauta o data; radacinile scoase nu raman in cache.
		extern = _afisajeSkin.get(radacina)
		if extern is None:
			extern = (radacina.find("screen[@id='1']") is not None or
				radacina.find("screen[@id='2']") is not None)
			_afisajeSkin[radacina] = extern
		if extern:
			return nume
	return ""


def listaAfisaje(pastreaza_ales=True):
	"""(cale, eticheta) pentru XML-urile LCD instalate; alegerea lipsa ramane vizibila."""
	radacina = resolveFilename(SCOPE_SKIN, "")
	alegeri = [(AFISAJ_HDS, "HD Satelit")]
	fisiere = set(glob(path.join(radacina, "**", "skin_display*.xml"), recursive=True))
	fisiere.update(glob(path.join(radacina, "display", "**", "*.xml"), recursive=True))
	for filename in sorted(fisiere):
		nume = path.relpath(filename, radacina).replace(path.sep, "/")
		if nume == AFISAJ_MONO_HDS:
			# Tema monocroma are comutatorul ei; nu intra intre temele color.
			continue
		if nume != AFISAJ_HDS:
			alegeri.append((nume, nume))
	ales = config.skin.display_skin.value
	if pastreaza_ales and ales and ales not in [n for n, _e in alegeri]:
		alegeri.append((ales, ales))
	return alegeri


def alegeAfisaj(nume, salveaza=True):
	"""Valideaza alegerea explicita. Ecranele se aplica la repornirea interfetei."""
	if nume not in [n for n, _e in listaAfisaje(False)]:
		return False, "Tema de afisaj nu este instalata."
	try:
		citesteAfisaj(nume)
	except Exception:
		return False, "Tema de afisaj nu poate fi citita."
	config.skin.display_skin.value = nume
	config.skin.display_skin.save()
	if salveaza:
		from Components.config import configfile
		configfile.save()
	return True, "Tema de afisaj se aplica la repornirea interfetei."
# HDSatelit: skinul ales in Skin Selection (televizor) si in /skin (web), cu pornirea sigura din
# Components/HdsSkinuri.py: daca skinul ales lipseste, nu e un skin, are XML stricat sau interfata s-a oprit neasteptat la
# pornirea cu el, se incarca numai HDSatelit/skin.xml si omul afla de ce. HDSatelit/skin.xml se incarca mereu, dupa
# skinul ales, ca rezerva pentru ecranele pe care acela nu le are (ecranele Hds* ale imaginii).
config.skin.primary_skin = ConfigText(default = "HDSatelit/skin.xml")
# HDSatelit: aspect meniu -- lista clasica (o coloana) sau dale (grila cu carduri,
# ca pe console/smart TV-uri). Citit din Menu.py (MainMenu si sub-meniurile Settings); comutat
# din ecranul de Setari Skin (Screens/SkinSelector.py -> Plugins/SystemPlugins/SkinSelector).
# Valorile ("lista"/"dale") raman netraduse -- identificatori interni, nu text aratat; skin.py
# se incarca prea devreme la pornire ca sa foloseasca _() in siguranta (nimic altceva din acest
# fisier n-o foloseste). Eticheta tradusa se pune la afisare, in SkinSelector.py.
# DAL0912A (09.12.2026): descrierile sunt msgid-urile "Listă" si "Dale" (cele ale tastei galbene din Screens/Menu.py), nu
# _("..."): ConfigSelection.getText le traduce la afisare, deci randul „Aspectul meniului” din Setari generale
# (data/setup.xml, usage) si /settings?id=usage le arata traduse; valorile raman "lista" si "dale".
# MCL1312A (13.12.2026, Abu Omar pe Messenger): a treia valoare, "coloane" = meniurile alaturate pe coloane, ca o cascada
# (Components/HdsMeniuColoane.py); implicitul ramane lista.
config.skin.layout_meniu = ConfigSelection(default="lista", choices=[("lista", "Listă"), ("dale", "Dale"), ("coloane", "Coloane")])
# HDSatelit: tema interfetei de pe televizor, Clasic (skin.xml asa cum e), Pro (ecranele din HDSatelit/skin_pro.xml peste
# cele cu acelasi nume din skin.xml) sau Simplu (THM0112A, Eduard 01.12.2026: aspectul de aplicatie IPTV, toate ecranele din
# HDSatelit/skin_simplu.xml, scris de receptor/skin/tools/fa_skin_simplu.py). Se alege din Meniu > Interfata si aspect >
# Tema interfetei (Screens/HdsTemaInterfata.py) si din web (/theme-tv); se aplica la repornirea interfetei. E separata de
# tema interfetei web (config.plugins.hdswebcontrol.tema_web). Valorile raman identificatori, ca layout_meniu.
config.skin.varianta_tv = ConfigSelection(default="standard", choices=["standard", "aurora", "dune", "iris"])
variantaPornita = "standard"
_culoriVarianta = {}
config.skin.tema_tv = ConfigSelection(default="clasic", choices=[("clasic", "clasic"), ("pro", "pro"), ("simplu", "simplu")])
config.skin.intreaba_restart_plugin = ConfigYesNo(default=False)
TEMA_PRO_FISIER = "HDSatelit/skin_pro.xml"
TEMA_SIMPLU_FISIER = "HDSatelit/skin_simplu.xml"
# HDSatelit 0.7.6 (TPR, Eduard 04.11 si 08.11): fundalul tematic pus peste tema Pro ("" = Pro, cum e acum, fara fundal).
# Se alege din Meniu > Interfata si aspect > Fundalul temei Pro (Screens/HdsFundalPro.py) si din web (/theme-tv); logica si
# dosarele: Components/HdsFundalPro.py. HDSatelit/skin_pro_fundal.xml (scris de receptor/skin/tools/fa_skin_pro_fundal.py din
# skin_pro.xml) are panourile Pro cu pozele temei; se incarca inaintea lui skin_pro.xml numai cand toate pozele exista.
config.skin.fundal_pro = ConfigText(default="")
TEMA_FUNDAL_FISIER = "HDSatelit/skin_pro_fundal.xml"
# HDSatelit 0.7.5: rezolutia interfetei temei HD Satelit, 1080p sau 2K (2560x1440, numai unde placa poate). Tema ramane
# scrisa pe 1920x1080; la 2K loadSkinData face ecranul final 2560x1440 si ScaraEcran o scaleaza. Logica, ecranul si
# pagina: Components/HdsRezolutieTv.py. Valorile raman identificatori, ca layout_meniu. 0.7.7 (SK2): si "auto" (Automată:
# 2K numai pe televizoarele 4K, unde placa poate); implicitul sta intr-un singur loc, HdsRezolutieTv.IMPLICITA.
try:
	from Components.HdsRezolutieTv import IMPLICITA as _rezImplicita, VALORI as _rezValori
except Exception:
	# numai pe bancurile de proba de pe PC, cu Components inlocuit; pe receptor modulul exista mereu
	_rezImplicita, _rezValori = "1080", ("auto", "1080", "1440")
config.skin.rezolutie_tv = ConfigSelection(default=_rezImplicita, choices=[(_v, _v) for _v in _rezValori])
# PCX1112B: "2160" (4K nativ) se accepta ca valoare salvata pe orice imagine; il alege numai PC-ul (HdsRezolutieTv.pePC)
config.skin.rezolutie_tv.setChoices([(_v, _v) for _v in tuple(_rezValori) + ("2160",)], _rezImplicita)
# valoarea salvata "2160" a fost respinsa la crearea elementului (nu era in lista): se citeste din nou acum, cu lista completa
config.skin.rezolutie_tv.load()

profile("LoadSkin")
# HDSatelit: in the safe mode started by enigma2.sh (HDS_MOD_SIGUR=1, Components/HdsModSigur.py) the user additions in
# skin_user.xml are not read (the file stays in place). The skin is HDSatelit/skin.xml as it is on disk, so with the
# colours and the info bar layout chosen in the skin settings (HdsSkinSetari, part of the image, writes them into it).
from os import environ as _mediu
from Components import HdsSkinuri as _HdsSkinuri
# SKU: elementul <skin> citit din fisierul omului, ca sa poata fi scos mai jos daca e scris pentru alta tema
_radacinaSkinUser = None
if _mediu.get("HDS_MOD_SIGUR") == "1":
	skinNotice("safe mode: skin_user.xml not loaded")
elif fileExists(resolveFilename(SCOPE_CONFIG, 'skin_user.xml')):
	try:
		_radacinaSkinUser = loadSkin('skin_user.xml', SCOPE_CONFIG)
	except Exception as err:
		skinWarning("user skin not loaded: %s" % err)

def temaProDeIncarcat(mediu=None, exista=None, tema=None):
	"""True cand ecranele temei Pro se incarca peste skin.xml: tema aleasa e "pro", interfata nu e in modul sigur
	(acolo ramane mereu Clasic, ca o greseala in fisierul Pro sa nu blocheze pornirea) si fisierul exista (lipseste pe
	un skin mai vechi decat imaginea)."""
	mediu = _mediu if mediu is None else mediu
	exista = fileExists if exista is None else exista
	tema = config.skin.tema_tv.value if tema is None else tema
	if tema != "pro" or mediu.get("HDS_MOD_SIGUR") == "1":
		return False
	return bool(exista(resolveFilename(SCOPE_SKIN, TEMA_PRO_FISIER)))

def temaSimpluDeIncarcat(mediu=None, exista=None, tema=None):
	"""True cand ecranele temei Simplu se incarca peste skin.xml: tema aleasa e "simplu", interfata nu e in modul sigur
	(acolo ramane Clasic) si fisierul exista (lipseste pe un skin mai vechi decat imaginea; atunci ramane Clasic)."""
	mediu = _mediu if mediu is None else mediu
	exista = fileExists if exista is None else exista
	tema = config.skin.tema_tv.value if tema is None else tema
	if tema != "simplu" or mediu.get("HDS_MOD_SIGUR") == "1":
		return False
	return bool(exista(resolveFilename(SCOPE_SKIN, TEMA_SIMPLU_FISIER)))

# Skinul ales: altul decat HDSatelit numai daca Components/HdsSkinuri.skinDePornit il lasa (nu e modul sigur, fisierul e
# un skin, pornirea de dinainte cu el nu s-a oprit neasteptat). Altfel setarea se pune inapoi pe HDSatelit (salvata la
# pornirea sesiunii de extensia SkinSelector, care spune si motivul pe televizor).
skinPornit = _HdsSkinuri.SKIN_IMAGINE
try:
	skinAles, _skinRefuz = _HdsSkinuri.skinDePornit(config.skin.primary_skin.value, _mediu,
		resolveFilename(SCOPE_SKIN, ""))
except Exception as err:
	skinAles, _skinRefuz = None, None
	skinWarning("alegerea skinului nu s-a putut citi, ramane HDSatelit: %s" % err)
if _skinRefuz and not _HdsSkinuri.pastreazaAlegerea(_skinRefuz):
	config.skin.primary_skin.value = _HdsSkinuri.SKIN_IMAGINE
	config.skin.primary_skin.save()

# Ecranele utilizatorului raman primele. Tema LCD aleasa precede tema TV.
incarcaAfisaj(skinAles)

# Tema Pro: fisierul are numai <screen> (ecrane si panouri); se incarca inaintea lui skin.xml, deci lookupScreen ia
# ecranul Pro cand exista si pe cel din skin.xml cand nu. Culorile, fonturile si restul raman ale lui skin.xml (cu
# paleta aleasa). Dupa skin_user.xml, ca adaugirile omului sa ramana deasupra. Tema e o varianta a skinului HDSatelit:
# cu alt skin ales nu se incarca.
_fundalProIncarcat = [False]  # loadSkinData recoloreaza mastile fundalului dupa paleta citita (HdsFundalPro.recoloreaza)
try:
	if skinAles is None and temaSimpluDeIncarcat():
		# Simplu: fisierul are toate ecranele si panourile skinului, deci nimic nu ramane in aspectul Clasic
		loadSkin(TEMA_SIMPLU_FISIER)
		skinNotice("tema Simplu: %s" % TEMA_SIMPLU_FISIER)
	elif skinAles is None and temaProDeIncarcat():
		# fundalul temei Pro (TPR): panourile cu poze inaintea celor curate; orice greseala lasa Pro curat
		try:
			from Components import HdsFundalPro as _HdsFundalPro
			_HdsFundalPro.curataActiv(config.skin.fundal_pro.value)
			# dupa o actualizare a skinului: pozele cerute acum de skin_pro_fundal.xml, refacute din tema cand lipsesc (TDN0112S)
			if _HdsFundalPro.pregatesteActiv(config.skin.fundal_pro.value, resolveFilename(SCOPE_SKIN, TEMA_FUNDAL_FISIER), _mediu):
				skinNotice("fundalul temei Pro: dosarul activ refacut din tema")
			_fundalBun = _HdsFundalPro.fundalDeIncarcat(config.skin.fundal_pro.value, _mediu)
			if _fundalBun and fileExists(resolveFilename(SCOPE_SKIN, TEMA_FUNDAL_FISIER)) and 					_HdsFundalPro.pozeleFisierului(resolveFilename(SCOPE_SKIN, TEMA_FUNDAL_FISIER)):
				loadSkin(TEMA_FUNDAL_FISIER)
				_fundalProIncarcat[0] = True
				skinNotice("fundalul temei Pro: %s" % config.skin.fundal_pro.value)
		except Exception as err:
			skinWarning("fundalul temei Pro nu s-a incarcat, ramane Pro curat: %s" % err)
		loadSkin(TEMA_PRO_FISIER)
		skinNotice("tema Pro: %s" % TEMA_PRO_FISIER)
except Exception as err:
	skinWarning("tema Pro sau Simplu nu s-a incarcat, ramane Clasic: %s" % err)

def partiTema(nume, dosar_skin=None):
	"""Partile unei teme straine, ca in imaginile pentru care e scrisa (nota OEA8): <dosarul temei>/mySkin/skin_*.xml, in
	ordine alfabetica (pluginurile de setari ale temelor scriu acolo alegerile omului: culori, vreme, postere). Cai
	intregi; [] fara dosar."""
	dosar_skin = dosar_skin if dosar_skin is not None else resolveFilename(SCOPE_SKIN, "")
	dosar = path.join(path.dirname(path.join(dosar_skin, nume)), "mySkin")
	if not path.isdir(dosar):
		return [ ]
	return sorted(glob(path.join(dosar, "skin_*.xml")))

def incarcaPartiTema(nume):
	"""partile temei inaintea temei (dom_skins: primul gasit castiga, deci partile trec peste ecranele si culorile ei);
	o parte stricata se sare cu un rand in jurnal. Intoarce cate s-au incarcat."""
	n = 0
	for cale in partiTema(nume):
		try:
			loadSkin(cale)
			dosareSkinStraine.add(dom_skins[-1][0])
			n += 1
		except Exception as err:
			skinWarning("partea temei %s nu s-a incarcat: %s" % (cale, err))
	return n

if skinAles is not None:
	_inaintePartilor = len(dom_skins)
	try:
		incarcaPartiTema(skinAles)
		loadSkin(skinAles)
		pregatesteTemaExterna(skinAles)
		skinPornit = skinAles
		currentPrimarySkin = skinAles
		skinNotice("skinul ales: %s, cu HDSatelit/skin.xml ca rezerva" % skinAles)
	except Exception as err:
		# numai in jurnal: mesajul pentru om, tradus, il da extensia SkinSelector la pornirea sesiunii (HdsSkinuri)
		skinNotice("skinul ales %s nu s-a incarcat, ramane HDSatelit: %s" % (skinAles, err))
		# partile temei pleaca odata cu ea
		for _mpath, _r in dom_skins[_inaintePartilor:]:
			dosareSkinStraine.discard(_mpath)
		del dom_skins[_inaintePartilor:]
		_refuzTema = _HdsSkinuri.incarcareCazuta(skinAles, err)
		# R2K: la rezolutia pe care placa n-o primeste tema ramane aleasa (revine singura cand isi schimba fisierul)
		if not _HdsSkinuri.pastreazaAlegerea(_refuzTema):
			config.skin.primary_skin.value = _HdsSkinuri.SKIN_IMAGINE
			config.skin.primary_skin.save()
		# omul revine la tema HD Satelit cu varianta aleasa de el (Clasic sau Pro), chiar de la pornirea asta
		try:
			if temaSimpluDeIncarcat():
				loadSkin(TEMA_SIMPLU_FISIER)
			elif temaProDeIncarcat():
				loadSkin(TEMA_PRO_FISIER)
		except Exception as err2:
			skinWarning("tema Pro sau Simplu nu s-a incarcat, ramane Clasic: %s" % err2)

# TEM (16.11.2026): fisierul pe tema, ca in imaginile OE-Alliance: skin_user_<dosarul temei>.xml (in /etc/enigma2/<dosar>/,
# /etc/enigma2/ sau in dosarul temei) se aplica primul, in locul lui skin_user.xml, cand exista pentru tema care porneste de
# fapt; skin_user.xml ramane pe disc, neatins. Nu in modul sigur. Orice greseala: skin_user.xml ca pana acum.
_skinUserTema = None
_proprietarSkinUser = None
if _mediu.get("HDS_MOD_SIGUR") != "1":
	try:
		for _nume, _unde in _HdsSkinuri.caiSkinUserTema(skinPornit):
			_scope = SCOPE_CONFIG if _unde == "config" else SCOPE_SKIN
			if fileExists(resolveFilename(_scope, _nume)):
				loadSkin(_nume, _scope)
				dom_skins.insert(0, dom_skins.pop())
				_skinUserTema = _nume
				break
		if _skinUserTema is not None:
			if _radacinaSkinUser is not None:
				dom_skins[:] = [_x for _x in dom_skins if _x[1] is not _radacinaSkinUser]
				_surseSkin.pop(id(_radacinaSkinUser), None)
			# SK2 (rezolutiaTemeiHds): adaugirile omului aplicate sunt acum cele din fisierul pe tema
			_radacinaSkinUser = dom_skins[0][1]
			# TDN0212C (AS336, UserSkin pe BlackHarmony): fisierul pe tema unei teme externe e scris pentru ea, deci
			# ecranele lui sunt ale temei si in alegerea cu mai multe nume (ecranulTemei -> lookupScreenTema: lista de
			# canale, bara), nu numai cand sta in dosarul temei. Altfel /etc/enigma2/skin_user_<tema>.xml era sarit si
			# ramaneau ecranele implicite ale temei. Sub tema HD Satelit nu se schimba nimic.
			if skinPornit != _HdsSkinuri.SKIN_IMAGINE:
				dosareSkinStraine.add(dom_skins[0][0])
			skinNotice("fisierul pe tema %s se aplica in locul lui skin_user.xml" % _skinUserTema)
	except Exception as err:
		skinWarning("fisierul pe tema skin_user_<tema>.xml nu s-a incarcat: %s" % err)
	# a cui e skin_user.xml dupa sesiunea in care s-a schimbat (HdsSkinuri.amintireSkinUser), si cand lipseste
	try:
		_proprietarSkinUser = _HdsSkinuri.amintireSkinUser(resolveFilename(SCOPE_CONFIG, 'skin_user.xml'), skinPornit)
	except Exception as err:
		skinWarning("amintirea lui skin_user.xml n-a mers: %s" % err)

# SKU (15.11.2026, asistenta 452351): un skin_user.xml scris de unealta altei teme (fonturile si barele ei, MERCUS-FHD) nu
# se aplica peste tema care porneste de fapt (skinPornit: HD Satelit si cand tema aleasa a fost refuzata sau a cazut mai
# sus). Fisierul ramane pe disc, neatins, si se aplica iar la intoarcerea pe tema lui; unul fara cai de tema (scris de mana)
# ramane la orice tema. Orice greseala aici il lasa aplicat, ca pana acum (Components/HdsSkinuri.skinUserPentruAltaTema).
# TEM: cand caile nu arata nicio tema instalata, hotaraste tema straina in a carei sesiune s-a schimbat fisierul (amintirea);
# fisierul pe tema, cand exista, a luat deja locul lui skin_user.xml.
if _radacinaSkinUser is not None and _skinUserTema is None:
	try:
		_radacinaTema = None
		for _p, _r in dom_skins:
			if _surseSkin.get(id(_r)) == skinPornit:
				_radacinaTema = _r
				break
		_temaUser = _HdsSkinuri.skinUserPentruAltaTema(_radacinaSkinUser, skinPornit, resolveFilename(SCOPE_SKIN, ""),
			radacina_tema=_radacinaTema, proprietar=_proprietarSkinUser)
		if _temaUser:
			dom_skins[:] = [_x for _x in dom_skins if _x[1] is not _radacinaSkinUser]
			_surseSkin.pop(id(_radacinaSkinUser), None)
			skinNotice("skin_user.xml e scris pentru tema %s, nu se aplica peste %s (fisierul ramane pe loc)"
				% (_temaUser, skinPornit))
	except Exception as err:
		skinWarning("verificarea temei lui skin_user.xml n-a mers, ramane aplicat: %s" % err)

# Keep assistance overrides below hand-written user files and above the matching built-in variant.
if skinPornit == _HdsSkinuri.SKIN_IMAGINE and _mediu.get("HDS_MOD_SIGUR") != "1":
	try:
		_stilLocal = "pro" if temaProDeIncarcat() else "simplu" if temaSimpluDeIncarcat() else "clasic"
		_fisierLocal = "skin_user_HDSatelit_%s.xml" % _stilLocal
		if fileExists(resolveFilename(SCOPE_CONFIG, _fisierLocal)):
			_local = loadSkin(_fisierLocal, SCOPE_CONFIG)
			dom_skins.insert(1 if _radacinaSkinUser is not None else 0, dom_skins.pop())
			if _radacinaSkinUser is None:
				_radacinaSkinUser = _local
	except Exception as error:
		skinWarning("local skin overlay: %s" % error)

# sabloanele listei de canale ale temei alese (registrul componentTemplates; cu tema HD Satelit nu se citeste nimic)
try:
	reloadSkinTemplates()
except Exception as err:
	skinWarning("sabloanele listei de canale nu s-au citit: %s" % err)

# Rezerva LCD nu acopera ecranele explicite ale temei TV externe.
incarcaAfisaj(rezerva=True)

try:
	loadSkin("HDSatelit/skin.xml")
except Exception as err:
	skinWarning("skinul HDSatelit nu s-a incarcat: %s" % err)
	# RPT2212A: without it there was no font, no colour and no window style, and the interface ended at every start
	try:
		from Components import HdsTemaRezerva
		HdsTemaRezerva.pune(loadSkin, dom_skins, _surseSkin, resolveFilename(SCOPE_SKIN, "HDSatelit/skin.xml"), resolveFilename(SCOPE_FONTS),
			err, skinNotice)
	except Exception as err2:
		skinWarning("tema de rezerva nu s-a pus: %s" % err2)


profile("LoadSkinDefault")
try:
	loadSkin('skin_default.xml')
except Exception as err:
	skinWarning("fallback skin not loaded: %s" % err)
profile("LoadSkinDefaultDone")

def centruCuDeplasare(pos, wsize, ssize, scale = (1, 1)):
	""""center", "center+20", "center-8" (ghidul coordonatelor din skin-urile straine): elementul centrat plus deplasarea
	(scalata), cel putin 0; None pentru orice alta forma"""
	pos = pos.strip()
	if not pos.startswith("center"):
		return None
	rest = pos[6:].replace(" ", "")
	deplasare = 0
	if rest:
		if rest[0] not in "+-" or not rest[1:].isdigit():
			return None
		deplasare = int(rest) * scale[0] // scale[1]
	return max((ssize - wsize) // 2 + deplasare, 0)

def evalPos(pos, wsize, ssize, scale):
	if pos == "center":
		pos = (ssize - wsize) // 2
	elif pos.startswith("center"):
		v = centruCuDeplasare(pos, wsize, ssize, scale)
		if v is None:
			raise ValueError("pozitia \"%s\" nu e inteleasa" % pos)
		pos = v
	else:
		pos = int(pos) * scale[0] // scale[1]
	return int(pos)

def _esteDesktop(o):
	return o is None or hasattr(o, "getStyleID")

def parsePosition(s, scale, desktop = None, size = None, *oea):
	"""ale noastre: (s, scale, desktop, size). Pluginurile scrise pentru imaginile OE-Alliance cheama si
	(value, scale, object, desktop, size): al treilea e atunci elementul, nu desktopul; se recunoaste dupa tip."""
	if oea or not _esteDesktop(desktop):
		obiect, desktop, size = desktop, size, (oea[0] if oea else None)
		if not _esteDesktop(desktop):
			desktop = None
		s = _relativFataDeParinte(s, obiect, desktop, size)
	if not s:
		return ePoint(0, 0)
	wsize = 1, 1
	ssize = 1, 1
	# Coordonatele numerice nu depind de caseta sau de desktop.
	# Obiectele native se intreaba numai pentru centrarea ceruta de tema.
	if "center" in s:
		if desktop is not None:
			marime = desktop.size()
			ssize = marime.width(), marime.height()
		if size is not None:
			wsize = size.width(), size.height()

	cheie = (s, scale[0][0], scale[0][1], scale[1][0], scale[1][1], wsize, ssize)
	pozitie = _pozitiiCalculate.get(cheie)
	if pozitie is None:
		x, y = s.split(',')
		x = evalPos(x.strip(), wsize[0], ssize[0], scale[0])
		y = evalPos(y.strip(), wsize[1], ssize[1], scale[1])
		pozitie = (x, y)
		if len(_pozitiiCalculate) >= 512:
			_pozitiiCalculate.pop(next(iter(_pozitiiCalculate)))
		_pozitiiCalculate[cheie] = pozitie
	x, y = pozitie

	return ePoint(x, y)


_pozitiiCalculate = {}

def parseSize(s, scale, obiect = None, desktop = None):
	"""(value, scale) la noi; pluginurile OE-Alliance dau si (object, desktop), ca "e", "c" si "%" sa fie fata de parinte"""
	if obiect is not None or desktop is not None:
		s = _relativFataDeParinte(s, obiect, desktop, None)
	if not s:
		return eSize(0, 0)
	x, y = s.split(',')
	return eSize(int(x) * scale[0][0] // scale[0][1], int(y) * scale[1][0] // scale[1][1])

def _relativFataDeParinte(s, obiect, desktop, size):
	"""o pereche cu e, c, % (forma pluginurilor scrise pentru imaginile OE-Alliance) -> numere, fata de parintele
	elementului (sau fata de desktop); fara asa ceva, valoarea asa cum e"""
	if not s or not isinstance(s, str) or not _valoareRelativa(s):
		return s
	parinte = None
	try:
		p = obiect.getParent() if obiect is not None and hasattr(obiect, "getParent") else None
		if p is not None and p.size().width() <= 0 and hasattr(p, "getParent") and p.getParent() is not None:
			p = p.getParent()
		if p is not None:
			parinte = (p.size().width(), p.size().height())
	except Exception:
		parinte = None
	if parinte is None and desktop is not None:
		parinte = (desktop.size().width(), desktop.size().height())
	if parinte is None:
		return s
	atribute = [("position", s)]
	if size is not None:
		atribute.append(("size", "%d,%d" % (size.width(), size.height())))
	return dict(_Tema().rezolvaRelative(atribute, parinte[0], parinte[1])).get("position", s)

# ------------------------------------------------------------------ ecranele scrise pentru alta rezolutie
# HDSatelit: un skin ales care nu e 1920x1080 (1280x720, 1024x576, 720x576, 3840x2160) arata ecranele lui; ecranele pe
# care nu le are (toate ecranele HD Satelit) vin din HDSatelit/skin.xml, scris pentru 1920x1080, sau din skinurile scrise
# in cod. Ca sa incapa si sa se citeasca, valorile lor se inmultesc cu marimea ecranului impartita la rezolutia de baza.
#
# BAZA unui ecran, in ordine: atributul resolution="latime,inaltime" al lui <screen> (ca in alte imagini; il au
# skinurile din cod scrise cu numere fixe pe 1920); un ecran (sau un panou) dintr-un fisier din dosarul HDSatelit
# (skin.xml, skin_pro.xml): rezolutia din <output> a lui HDSatelit/skin.xml; altfel ecranul nu se schimba (skinul ales,
# skin_default.xml, skin_user.xml, skinurile din cod fara atribut, ecranele afisajului din fata: getStyleID() != 0).
#
# CUM (readSkin, ScaraEcran.atribute): valorile se schimba cand se citesc, inainte sa ajunga la applySingleAttribute, la
# componentele care isi citesc singure atributele (ServiceList: serviceItemHeight...) si la convertorul
# TemplatedMultiContent; GUISkin.applySkin ramane cu scara 1:1. sx = latimea ecranului / latimea bazei, sy = la fel pe
# inaltime, sf = cea mai mica dintre ele (fonturile si grosimile, ca textul sa incapa si la 720x576, unde sx < sy):
#   position, size, textOffset, shadowOffset si pozitia din pointer/seek_pointer: x cu sx, y cu sy ("center" ramane);
#   font si orice atribut cu "font" in nume, de forma Nume;marime: marimea cu sf;
#   itemHeight si orice *Height: sy;  orice *Width (borderWidth...) si *Padding: sf;  colposition: sx;
#   o marime sau o grosime mai mare ca 0 nu ajunge 0; rotunjirea e la cel mai apropiat intreg;
#   pixmap, backgroundPixmap, selectionPixmap: imaginea se incarca la marimea ei inmultita ("#size=LxI" citit de
#     loadPixmap, prin ePicLoad), deci si iconitele mai mici decat cutia lor raman proportionale; o poza marita care
#     are pereche in HDSatelit/2k/ (pictogramele desenate din vectori, la 4/3) se ia de acolo (imagine2k);
#   TemplatedMultiContent: pos=(x, y), size=(l, i), gFont("Nume", marime), "itemHeight": n, "itemWidth": n,
#     border_width=n si inaltimea sabloanelor cu nume ("nume": (n, [...])); font=, text=, png=, culorile si steagurile
#     raman.
# La incarcare (loadSkinData), cand rezolutia finala nu e cea a lui HDSatelit: parametrii (<parameters>,
# <hdsparameters>), aliasurile de font (marimea cu sf, inaltimea randului cu sy), stilurile subtitrarilor si titlul si
# rama ferestrei din fisierele HDSatelit se scaleaza la fel; imaginile listelor desenate in Python (getListPixmap) se
# incarca la marimea noua. Skinul ales se incarca dupa HDSatelit, deci valorile lui (scrise pentru ecranul lui) raman
# deasupra.
#
# CULORI SI FONTURI: cu alt skin ales, ecranele noastre (din dosarul HDSatelit, cele din cod cu resolution= si cele din
# cod ale imaginii, modulImagine: Screens.*, Components.*, Hds.*, extensiile Hds*, care nu se scaleaza daca nu au
# resolution=, fiindca isi socotesc singure marimea din ecran) iau culorile cu nume din paleta HDSatelit (un nume pe
# care il are HDSatelit/skin.xml se inlocuieste cu valoarea lui de acolo, deci un "white" sau "key_red" al skinului ales
# nu le schimba), iar fonturile Regular, Bold, Fixed si RegularHD devin HdsRegular, HdsBold, HdsCond (aceleasi fisiere
# ca la HDSatelit; skinul ales poate da alte fisiere numelor Regular...). Lista de setari "config" fara font sau
# secondfont primeste "Regular;20" si "Regular;16" (ce ar folosi C++-ul), trecute prin aceeasi scara. Fereastra lor ia
# stilul ferestrelor HDSatelit (STIL_HDS: fundalul, culorile listelor, titlul, rama; GUISkin.applySkin -> puneStilHds),
# iar codul care deseneaza din Python cu gFont("Regular", ...) poate cere fontul nostru cu fontHds(). Cu HDSatelit ales
# nu se schimba nimic.

DOSAR_HDS = path.normpath(path.dirname(resolveFilename(SCOPE_SKIN, "HDSatelit/skin.xml")))
BAZA_HDS_IMPLICITA = (1920, 1080)
FONTURI_HDS = {"Regular": "HdsRegular", "Bold": "HdsBold", "Fixed": "HdsCond", "RegularHD": "HdsRegular"}
culoriHds = dict()   # culorile din fisierele HDSatelit: nume -> "#aarrggbb" (loadSingleSkinData)
_bazaHds = [ ]
_scaraHds = [ None ]   # ScaraEcran a fisierelor HDSatelit fata de ecranul final (loadSkinData), None la 1:1
_ecraneScalate = set()

def esteDinHds(skin_path):
	"""True cand dosarul (ca in dom_skins, cu / la sfarsit) e dosarul skinului HDSatelit"""
	try:
		return bool(skin_path) and path.normpath(skin_path) == DOSAR_HDS
	except Exception:
		return False

def _imagineDinHds(cale):
	try:
		return bool(cale) and path.normpath(cale).startswith(DOSAR_HDS + path.sep)
	except Exception:
		return False

def rezolutieOutput(radacina):
	"""(xres, yres) din <output id="0"><resolution> al unui skin, sau None"""
	try:
		for c in radacina.findall("output"):
			if int(c.attrib.get("id") or 0) != 0:
				continue
			for res in c.findall("resolution"):
				return int(res.attrib.get("xres") or 720), int(res.attrib.get("yres") or 576)
	except (ValueError, AttributeError):
		pass
	return None

def rezolutieAtribut(valoare):
	"""resolution="1920,1080" -> (1920, 1080); None cand nu sunt doua numere mai mari ca 0"""
	try:
		w, h = [int(v) for v in valoare.split(",")]
	except (ValueError, AttributeError):
		return None
	return (w, h) if w > 0 and h > 0 else None

def bazaHds():
	"""rezolutia skinului HDSatelit (<output> al fisierului din dosarul HDSatelit care il are), altfel 1920x1080"""
	if not _bazaHds:
		for (p, radacina) in dom_skins:
			if esteDinHds(p):
				r = rezolutieOutput(radacina)
				if r:
					_bazaHds.append(r)
					break
		else:
			return BAZA_HDS_IMPLICITA
	return _bazaHds[0]

def _ori(v, f):
	"""v inmultit cu fractia f = (numarator, numitor), rotunjit la cel mai apropiat intreg"""
	n, d = f
	q = (2 * abs(v) * n + d) // (2 * d)
	return q if v >= 0 else -q

def _marime(v, f):
	"""o marime sau o grosime: una mai mare ca 0 ramane cel putin 1"""
	r = _ori(v, f)
	return max(1, r) if v > 0 else r

_RX_POZ = re.compile(r'\b(pos|size)(\s*=\s*\(\s*)(-?\d+)(\s*,\s*)(-?\d+)(\s*\))')
_RX_GFONT = re.compile(r'\bgFont(\(\s*)("[^"]*"|\'[^\']*\')(\s*,\s*)(\d+)(\s*\))')
_RX_ITEM = re.compile(r'(["\']item(Height|Width)["\']\s*:\s*)(\d+)')
_RX_SABLON = re.compile(r'(["\'][^"\']*["\']\s*:\s*\(\s*)(\d+)(\s*,\s*\[)')
_RX_GROSIME = re.compile(r'\b(border_width|borderWidth)(\s*=\s*)(\d+)')

class ScaraEcran(object):
	"""cum se schimba valorile unui ecran scris pentru `baza` cand se arata pe `ecran` (amandoua (latime, inaltime));
	`culori` (nume -> valoare) si `fonturi` (nume -> nume) se pun in locul celor din skin, cand nu sunt None"""
	def __init__(self, baza, ecran, culori = None, fonturi = None, pozePregatite = False):
		self.baza = (int(baza[0]), int(baza[1]))
		self.ecran = (int(ecran[0]), int(ecran[1]))
		self.sx = (self.ecran[0], self.baza[0])
		self.sy = (self.ecran[1], self.baza[1])
		# cea mai mica dintre sx si sy: sx <= sy cand ecran_x * baza_y <= ecran_y * baza_x
		self.sf = self.sx if self.ecran[0] * self.baza[1] <= self.ecran[1] * self.baza[0] else self.sy
		self.scaleaza = self.baza != self.ecran
		self.culori = culori or None
		self.fonturi = fonturi or None
		self.pozePregatite = pozePregatite

	def __repr__(self):
		return "ScaraEcran(%dx%d -> %dx%d%s%s)" % (self.baza + self.ecran + (self.culori and ", culori" or "",
			self.fonturi and ", fonturi" or ""))

	def pereche(self, s, marime = False):
		"""'x,y' -> x cu sx, y cu sy; "center" si orice nu e numar raman"""
		parti = s.split(',')
		if len(parti) != 2:
			return s
		rez = [ ]
		for p, f in zip(parti, (self.sx, self.sy)):
			try:
				v = int(p.strip())
			except ValueError:
				rez.append(scaleazaExpresie(p, f))
				continue
			rez.append(str(_marime(v, f) if marime else _ori(v, f)))
		return ','.join(rez)

	def font(self, s):
		"""'Nume;marime' -> numele de pus (fonturi) si marimea cu sf; un alias sau un nume fara marime ramane"""
		nume, sep, marime = s.partition(';')
		if not sep:
			return s
		if self.fonturi:
			nume = self.fonturi.get(nume.strip(), nume)
		try:
			m = int(marime)
		except ValueError:
			return nume + sep + marime
		if self.scaleaza:
			m = _marime(m, self.sf)
		return "%s;%d" % (nume, m)

	def imagine(self, valoare):
		"""calea unei imagini (cu optiunile de dupa #) -> aceeasi, cu size=LxI: marimea fisierului inmultita"""
		baza, sep, optiuni = valoare.partition('#')
		m = marimeImagine(baza)
		if m is None:
			return valoare
		opt = [ o for o in optiuni.split(',') if o and not o.startswith("size=") ]
		opt.append("size=%dx%d" % (_marime(m[0], self.sx), _marime(m[1], self.sy)))
		return baza + '#' + ','.join(opt)

	def valoare(self, atribut, v):
		# Numai geometrie numerica, fara fisiere, fonturi sau palete schimbabile.
		if isinstance(v, str) and atribut in ("position", "size", "textOffset", "shadowOffset", "vecini", "itemWidth",
				"itemHeight", "borderWidth", "scrollbarWidth", "itemSpacing", "scrollbarRadius", "scrollbarOffset"):
			cheie = (atribut, v, self.scaleaza, self.sx, self.sy, self.sf)
			cache = getattr(self, "_geometrieMemorata", None)
			if cache is None:
				cache = self._geometrieMemorata = {}
			if cheie in cache:
				return cache[cheie]
			rezultat = self._valoareCalculata(atribut, v)
			if len(cache) >= 256:
				cache.clear()
			cache[cheie] = rezultat
			return rezultat
		return self._valoareCalculata(atribut, v)

	def _valoareCalculata(self, atribut, v):
		a = atribut.lower()
		if self.scaleaza:
			if atribut == "vecini":
				return self.vecini(v)
			if atribut in ("position", "textOffset", "shadowOffset"):
				return self.pereche(v)
			if atribut == "size":
				return self.pereche(v, True)
			if atribut in ("pointer", "seek_pointer", "seekPointer"):
				nume, sep, poz = v.rpartition(':')
				return nume + sep + self.pereche(poz) if sep else v
			if atribut in ("pixmap", "backgroundPixmap", "selectionPixmap") or atribut in POZE_BARA or atribut in POZE_PISTA:
				return self.imagine(v)
			if atribut == "itemWidth":
				return str(_marime(int(v), self.sx))
			if a.endswith("height"):
				return str(_marime(int(v), self.sy))
			if a.endswith("padding") and "," in v:
				# padding="stanga,sus[,dreapta,jos]" (skin-urile straine)
				return ",".join(str(_marime(int(x), self.sf)) for x in v.split(","))
			if a.endswith("width") or a.endswith("padding"):
				return str(_marime(int(v), self.sf))
			if atribut in ("cornerRadius", "itemCornerRadius", "itemCornerRadiusSelected"):
				raza, sep, colturi = v.partition(';')
				return str(_marime(int(raza), self.sf)) + sep + colturi
			if atribut == "itemBorderWidthSelected":
				# chenarul randului ales (THM0212A): o grosime, ca *Width (numele se termina cu Selected)
				return str(_marime(int(v), self.sf))
			if atribut == "itemSpacing":
				return self.pereche(v if "," in v else "%s,%s" % (v, v))
			if atribut in ("scrollbarRadius", "scrollbarOffset"):
				return str(_marime(int(v), self.sf))
			if atribut == "colposition":
				return str(_ori(int(v), self.sx))
		if "font" in a:
			return self.font(v)
		if self.culori and (atribut in ("foregroundGradient", "backgroundGradient") or
				(atribut in ("backgroundColor", "foregroundColor") and ',' in v)):
			# culorile cu nume ale unui degrade; directia si alphablend nu sunt nume de culori si raman
			return ','.join([self.culori.get(p.strip(), p.strip()) for p in v.split(',')])
		if self.culori and "color" in a and v in self.culori:
			return self.culori[v]
		return v

	def vecini(self, v):
		"""INF6 (skier, LinuxSat 164191 #971157): regulile de loc "x,y,l,i=x2,l2|..." ale barelor (atributul vecini al
		siglei, Components/HdsPiconBare; argumentul pictogramei internetului dupa "|", Components/HdsPictogramaBare). Ele
		numesc elementele dupa position si size din skin, iar acestea se scaleaza la citire (GUISkin ramane 1:1), deci la
		2K regulile nescalate nu mai gaseau nimic: numarul si numele canalului ramaneau peste sigla. Se scaleaza exact ca
		position (x, y, x2) si size (l, i, l2); o parte care nu e regula (numele pictogramei) ramane."""
		rez = [ ]
		for parte in v.split("|"):
			try:
				stanga, dreapta = parte.split("=")
				x, y, l, i = [int(n) for n in stanga.split(",")]
				x2, l2 = [int(n) for n in dreapta.split(",")]
			except ValueError:
				rez.append(parte)
				continue
			rez.append("%d,%d,%d,%d=%d,%d" % (_ori(x, self.sx), _ori(y, self.sy), _marime(l, self.sx), _marime(i, self.sy),
				_ori(x2, self.sx), _marime(l2, self.sx)))
		return "|".join(rez)

	def atribute(self, lista):
		"""lista (atribut, valoare) a unui element -> lista noua, cu valorile schimbate; o valoare care nu se poate
		schimba ramane cum e (un rand in jurnal)"""
		rez = [ ]
		# Unele pluginuri aleg deja pozele pentru rezolutia reala, dar declara geometria pe alta grila.
		# Nu le mai marim o data: poza ar fi taiata de widget. Un pixel acopera rotunjirea dintre trepte.
		tinta = None
		if self.pozePregatite and self.sx[0] > self.sx[1] and self.sy[0] > self.sy[1]:
			marime = rezolutieAtribut(dict(lista).get("size"))
			if marime:
				tinta = tuple(_marime(v, f) for v, f in zip(marime, (self.sx, self.sy)))
		for (atribut, v) in lista:
			try:
				poza = marimeImagine(v.partition('#')[0]) if tinta and atribut in ("pixmap", "backgroundPixmap", "selectionPixmap") else None
				if not (poza and all(abs(m - t) <= 1 for m, t in zip(poza, tinta))):
					v = self.valoare(atribut, v)
			except Exception as e:
				skinNotice("%s=\"%s\" nu s-a scalat (%s)" % (atribut, v, e))
			rez.append((atribut, v))
		date = dict(rez)
		if "itemHeight" in date and "size" in date:
			try:
				latime, inaltime = [int(n) for n in date["size"].split(",")]
				rand = int(date["itemHeight"])
				if rand > 0 and inaltime >= rand and not date.get("itemSpacing"):
					marime = "%d,%d" % (latime, inaltime // rand * rand)
					rez = [(k, marime if k == "size" else v) for k, v in rez]
			except (ValueError, TypeError):
				pass
		return rez

	def sablon(self, text):
		"""textul unui TemplatedMultiContent, cu pozitiile, marimile, fonturile si inaltimile randurilor schimbate"""
		sx, sy, sf = self.sx, self.sy, self.sf
		if self.scaleaza:
			def poz(m):
				marime = m.group(1) == "size"
				x, y = int(m.group(3)), int(m.group(5))
				x, y = (_marime(x, sx), _marime(y, sy)) if marime else (_ori(x, sx), _ori(y, sy))
				return "%s%s%d%s%d%s" % (m.group(1), m.group(2), x, m.group(4), y, m.group(6))
			text = _RX_POZ.sub(poz, text)
			text = _RX_ITEM.sub(lambda m: "%s%d" % (m.group(1), _marime(int(m.group(3)), sy if m.group(2) == "Height" else sx)), text)
			text = _RX_SABLON.sub(lambda m: "%s%d%s" % (m.group(1), _marime(int(m.group(2)), sy), m.group(3)), text)
			text = _RX_GROSIME.sub(lambda m: "%s%s%d" % (m.group(1), m.group(2), _marime(int(m.group(3)), sf)), text)
		def font(m):
			nume = m.group(2)
			if self.fonturi and nume[1:-1] in self.fonturi:
				nume = nume[0] + self.fonturi[nume[1:-1]] + nume[-1]
			marime = int(m.group(4))
			if self.scaleaza:
				marime = _marime(marime, sf)
			return "gFont%s%s%s%d%s" % (m.group(1), nume, m.group(3), marime, m.group(5))
		if self.scaleaza or self.fonturi:
			text = _RX_GFONT.sub(font, text)
		return text

_TERMENI = re.compile(r'([+-])')

def scaleazaExpresie(p, f):
	"""o coordonata cu expresie a unui ecran scalat ("e-48", "center+20", "c-10"): numai termenii facuti doar din cifre
	se scaleaza (sunt pixeli ai grilei de proiectare); e, c, %, w, h, f si termenii care le contin (e/4, 3*e, 25%) raman,
	fiindca se socotesc din marimea deja scalata a parintelui. "center", "fill", cuvintele raman cum sunt."""
	bucati = _TERMENI.split(p)
	if len(bucati) == 1:
		return p
	rez = [ ]
	for b in bucati:
		t = b.strip()
		rez.append(str(_ori(int(t), f)) if t.isdigit() else b)
	return ''.join(rez)

def altSkinActiv():
	"""True cand interfata a pornit cu alt skin decat HDSatelit"""
	try:
		return skinPornit != _HdsSkinuri.SKIN_IMAGINE
	except NameError:
		return False

# STIL_HDS[0]: stilul ferestrelor HDSatelit (eWindowStyleSkinned facut de loadSingleSkinData din windowstyle id 0 al
# fisierului HDSatelit), tinut aici cand e ales alt skin, al carui stil il inlocuieste pe id 0 in eWindowStyleManager.
# Obiectul insusi (nu getStyle al managerului: SWIG nu da inapoi un eWindowStyle * folosibil, iar un id nepus e ASSERT).
STIL_HDS = [ None ]
_rameFerestre = {}

# FUR (16.11.2026): <windowstyle id="N"><configList entryFont="..." valueFont="..." headerFont="..."/>, conventia OE-Alliance:
# o lista de setari fara font propriu ia fontul randurilor, al valorilor si al titlurilor din stilul ferestrei, iar eticheta si
# valoarea stau la mijlocul randului. Temele scrise pentru OE-Alliance (Fury-FHD: 168 din 169 de liste fara font de valori) dau
# fonturile NUMAI aici; fara ele valorile ieseau in Regular 16, sus in rand (Wlad, forum 948 #2869/#2874, capturile 300 si 301).
# stilListaSetari[id] = {"font": ..., "valueFont": ..., "headerFont": ...}, in coordonatele ecranului (ca titlul ferestrei).
# Se folosesc numai la listele de setari din ecranele temei si ale pluginurilor (readSkin, completareListaSetari); ecranele
# imaginii raman cu fonturile lor.
stilListaSetari = {}
_ATRIBUTE_LISTA_SETARI = (("entryFont", "font"), ("valueFont", "valueFont"), ("headerFont", "headerFont"))
# atributele din XML care dau acelasi font al listei de setari (applySingleAttribute)
_ECHIVALENTE_FONT = {"font": ("font", "entryFont"), "valueFont": ("secondfont", "secondFont", "valueFont"), "headerFont": ("headerFont",)}
_ATRIBUTE_VALIGN = ("valign", "verticalAlignment", "vAlign")

def esteListaSetari(componenta):
	"""True pentru o componenta care deseneaza cu eListboxPythonConfigContent (ConfigList si clasele derivate din ea, si cele
	ale pluginurilor)"""
	try:
		from enigma import eListboxPythonConfigContent
		return isinstance(getattr(componenta, "l", None), eListboxPythonConfigContent)
	except Exception:
		return False

def completareListaSetari(componenta, style_id, puse):
	"""FUR: atributele (nume, valoare) de pus unei liste de setari dintr-un ecran al temei sau al unui plugin, pentru ce nu da
	XML-ul ei (`puse`, numele atributelor din XML): fonturile din <windowstyle><configList> (stilListaSetari) si alinierea
	la mijloc pe verticala, ca eListboxPythonConfigContent din OE-Alliance. Lista goala pentru alte componente."""
	if not esteListaSetari(componenta):
		return []
	stil = stilListaSetari.get(style_id) or {}
	rez = []
	for _xml, atribut in _ATRIBUTE_LISTA_SETARI:
		if stil.get(atribut) and not puse.intersection(_ECHIVALENTE_FONT[atribut]):
			rez.append((atribut, stil[atribut]))
	if not puse.intersection(_ATRIBUTE_VALIGN):
		rez.append(("valign", "center"))
	return rez

def puneStilHds(fereastra):
	"""GUISkin.applySkin, pentru ecranele noastre sub alt skin ales (screen.stilHds, pus de readSkin): fereastra (si
	elementele facute dupa ea, care iau stilul ei) primeste stilul ferestrelor HDSatelit: fundalul, culorile listelor,
	titlul si rama raman ale noastre. Fara stil tinut (HDSatelit ales, sau skinul HDSatelit fara windowstyle): nimic."""
	stil = STIL_HDS[0]
	if stil is None:
		return
	try:
		fereastra.setStyle(stil)
		# elementele ecranului au ca parinte copilul ferestrei (eWindow.child(), facut odata cu ea, cu stilul de
		# atunci) si iau stilul lui; tot el deseneaza fundalul
		fereastra.child().setStyle(stil)
	except Exception as e:
		skinNotice("stilul ferestrelor HDSatelit nu s-a pus: %s" % e)

def fontHds(nume):
	"""numele de font de folosit in codul ecranelor noastre (gFont("Regular", ...) desenat din Python): cu alt skin ales,
	fontul HDSatelit cu acelasi rol (Regular -> HdsRegular...), altfel numele asa cum e"""
	if altSkinActiv():
		return FONTURI_HDS.get(nume, nume)
	return nume

def modulImagine(modul):
	"""True pentru modulele ecranelor imaginii (Screens.*, Components.*, Hds.*, extensiile Hds*): skinul lor scris in
	cod e al nostru, deci isi pastreaza culorile si fonturile sub alt skin; extensiile instalate din alta parte nu"""
	modul = modul or ""
	return modul.startswith(("Screens.", "Components.", "Hds.")) or (modul.startswith("Plugins.") and ".Hds" in modul)

def scaraEcran(element, skin_path, desktop, modul = None):
	"""ScaraEcran pentru un <screen> citit din skin_path (None = scris in cod, in modulul `modul`) si aratat pe desktop,
	sau None cand nu se schimba nimic (vezi mai sus: baza ecranului, culorile si fonturile)"""
	try:
		if desktop.getStyleID() != 0:
			lcd_path = path.dirname(resolveFilename(SCOPE_SKIN, AFISAJ_HDS))
			if skin_path and path.normpath(skin_path) == path.normpath(lcd_path):
				s = desktop.size()
				if s.width() > 0 and s.height() > 0:
					return ScaraEcran((480, 320), (s.width(), s.height()))
			return None
		s = desktop.size()
		ecran = (s.width(), s.height())
	except Exception:
		return None
	if ecran[0] <= 0 or ecran[1] <= 0:
		return None
	# ecranele HDSatelit nu au resolution= (sunt pe baza skinului); unul pus de o tema pe elementul viu din domScreens
	# (MohammedSkin: resolution="1280,720" pe ecranele mici) nu le schimba scara (MOH)
	baza = rezolutieAtribut(element.attrib.get("resolution")) if element is not None and not esteDinHds(skin_path) else None
	alNostru = esteDinHds(skin_path) or (not skin_path and (baza is not None or modulImagine(modul)))
	if baza is None and not esteDinHds(skin_path):
		# un skin din cod fara resolution= e deja pe marimea ecranului: numai culorile si fonturile, sub alt skin
		baza = ecran if alNostru else None
	if baza is None and esteDinHds(skin_path):
		baza = bazaHds()
	if baza is None:
		return None
	culori = fonturi = None
	if alNostru and altSkinActiv():
		culori = culoriHds or None
		fonturi = FONTURI_HDS
	if baza == ecran and culori is None and fonturi is None:
		return None
	return ScaraEcran(baza, ecran, culori, fonturi)


class _PozitieFereastra(str):
	"""Pozitia unei ferestre de plugin se calculeaza dupa rama ei reala."""
	pass


def fereastraPlugin(element, skin_path, desktop, modul):
	"""Baza ferestrei din codul unui plugin, fata de desktop si rama temei."""
	if skin_path is not None or not (modul or "").startswith("Plugins.") or modulImagine(modul):
		return None
	if desktop.getStyleID() != 0:
		return None
	marime = rezolutieAtribut(element.get("size"))
	if marime is None:
		return None
	baza = rezolutieAtribut(element.get("resolution"))
	s = desktop.size()
	ecran = (s.width(), s.height())
	pozitie = element.get("position", "0,0").split(",")
	if len(pozitie) != 2:
		return None
	try:
		p = [None if v.strip() == "center" else int(v) for v in pozitie]
	except ValueError:
		return None
	if baza is None:
		# Nu deducem baza din tema: un plugin FHD poate rula sub o tema HD pe desktop FHD.
		baza = ecran
		if ecran == (1280, 720) and all(0 < m <= b for m, b in zip(marime, BAZA_HDS_IMPLICITA)):
			limite = [m if v is None else v + m for v, m in zip(p, marime)]
			if any(l > d for l, d in zip(limite, ecran)) and all(l <= b for l, b in zip(limite, BAZA_HDS_IMPLICITA)):
				baza = BAZA_HDS_IMPLICITA
	# Rama ramane a temei. Rezervam loc pentru ea inainte sa scalam si elementele pluginului.
	rama = (0, 0, 0, 0) if "wfNoBorder" in [v.strip() for v in element.get("flags", "").split(",")] else _rameFerestre.get(0, (0, 0, 0, 0))
	disponibil = (max(1, ecran[0] - rama[0] - rama[2]), max(1, ecran[1] - rama[1] - rama[3]))
	marime_scalata = tuple(_marime(m, (d, b)) for m, d, b in zip(marime, ecran, baza))
	factor = min([1.0] + [float(d) / m for d, m in zip(disponibil, marime_scalata)])
	tinta = tuple(max(1, int(d * factor)) for d in ecran)
	# Coordonatele numerice care centreaza continutul cer aceeasi centrare si cu rama.
	pozitie = ["center" if v is None or v == (b - m) // 2 else str(v)
		for v, b, m in zip(p, baza, marime)]
	if "position" not in element.attrib and (baza != ecran or tinta != ecran):
		pozitie = ["center", "center"]
	if baza != tinta:
		scara = ScaraEcran(baza, tinta, pozePregatite=True)
		pozitie = scara.pereche(",".join(pozitie))
	else:
		scara, pozitie = None, ",".join(pozitie)
	return scara, _PozitieFereastra(pozitie)


def pozitieFereastra(guiObject, desktop, valoare, scale):
	"""Centrarea foloseste exteriorul; move primeste pozitia continutului."""
	poz = parsePosition(valoare, scale, desktop, guiObject.csize())
	marime, ecran = guiObject.size(), desktop.size()
	offset = guiObject.child().position()
	valori = []
	for text, v, m, d, o in zip(valoare.split(","), (poz.x(), poz.y()),
		(marime.width(), marime.height()), (ecran.width(), ecran.height()), (offset.x(), offset.y())):
		if text.strip() == "center":
			v = (d - m) // 2 + o
		elif m <= d:
			v = max(o, min(v, d - m + o))
		valori.append(v)
	return ePoint(*valori)

def factorHds():
	"""(sx, sy, sf) ca numere reale: marimea ecranului fata de skinul HDSatelit, (1.0, 1.0, 1.0) pe 1920x1080. Pentru
	codul care deseneaza cu numere scrise pe 1920 (randuri de liste, fonturi puse din Python)."""
	try:
		from enigma import getDesktop
		s = getDesktop(0).size()
		w, h = s.width(), s.height()
	except Exception:
		return 1.0, 1.0, 1.0
	b = bazaHds()
	if w <= 0 or h <= 0:
		return 1.0, 1.0, 1.0
	sx, sy = float(w) / b[0], float(h) / b[1]
	return sx, sy, min(sx, sy)

_AXE_PARAMETRI = {
	"EPGListSingleColumns": "xxxx",   # marginea, coloana zilei, coloana orei, spatiul dintre ele (Components/EpgList.py)
	"EPGListMultiColumns": "xxxx",
	"EPGListProgress": "y",           # inaltimea barei
	"MessageBoxDupaText": "y",        # marginea de jos (Screens/MessageBox.py)
}

def scaleazaParametru(nume, valoare, scara):
	"""un parametru numeric al unui fisier HDSatelit, la ecranul final: 4 numere = x, y, latime, inaltime; 3 numere =
	x, y, inaltime (PluginBrowserName...); 2 = x, y; unul: *Width cu sx, *Height cu sy, altfel sf. Caile (imaginile)
	raman."""
	if scara is None or not scara.scaleaza or isinstance(valoare, str):
		return valoare
	f = {"x": scara.sx, "y": scara.sy}
	if isinstance(valoare, int):
		axa = _AXE_PARAMETRI.get(nume)
		if axa is None:
			n = nume.lower()
			axa = "x" if n.endswith("width") else "y" if n.endswith("height") else "f"
		return _marime(valoare, f.get(axa, scara.sf))
	axe = _AXE_PARAMETRI.get(nume) or {2: "xy", 3: "xyy", 4: "xyxy"}.get(len(valoare), "f" * len(valoare))
	return tuple(_marime(v, f.get(a, scara.sf)) for v, a in zip(valoare, axe))

_marimiImagini = { }

def _markerJpeg(f):
	# Cautarea pe blocuri evita cate un apel Python pentru fiecare octet necunoscut.
	while True:
		bloc = f.read(4096)
		if not bloc:
			return None
		poz = bloc.find(b'\xff')
		if poz >= 0:
			bloc = bloc[poz + 1:]
			break
	while True:
		rest = bloc.lstrip(b'\xff')
		if rest:
			f.seek(1 - len(rest), 1)
			return rest[0]
		bloc = f.read(4096)
		if not bloc:
			return None


def marimeImagine(cale):
	"""(latime, inaltime) din antetul unui .png sau .jpg, None cand nu se poate citi"""
	if cale in _marimiImagini:
		return _marimiImagini[cale]
	m = None
	try:
		with open(cale, "rb") as f:
			cap = f.read(24)
			if cap[:8] == b"\x89PNG\r\n\x1a\n" and cap[12:16] == b"IHDR":
				m = (int.from_bytes(cap[16:20], "big"), int.from_bytes(cap[20:24], "big"))
			elif cap[:2] == b"\xff\xd8":
				f.seek(2)
				while True:
					marker = _markerJpeg(f)
					if marker is None:
						break
					if marker == 0x01 or 0xd0 <= marker <= 0xd8:
						continue
					lung = int.from_bytes(f.read(2), "big")
					if 0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc):
						d = f.read(5)
						m = (int.from_bytes(d[3:5], "big"), int.from_bytes(d[1:3], "big"))
						break
					if lung < 2:
						break
					f.seek(lung - 2, 1)
	except (IOError, OSError, ValueError, IndexError):
		m = None
	if m is not None and (m[0] <= 0 or m[1] <= 0):
		m = None
	_marimiImagini[cale] = m
	return m

_pixmapuriScalate = { }
_incarcator = [ ]

DOSAR_2K = "2k"

def imagine2k(cale):
	from sys import modules
	memorie = modules.get("Tools.HdsCautareTema")
	if memorie is None:
		return _imagine2kDirect(cale)
	return memorie.retine("imagine2k", (DOSAR_HDS, cale), _imagine2kDirect, cale)

def _imagine2kDirect(cale):
	"""0.7.5: perechea 2K a unei poze din dosarul HDSatelit (HDSatelit/2k/<aceeasi cale>), sau None. Uneltele care
	deseneaza pozele temei din vectori (receptor/skin/tools: pictogramele meniului si ale retelei, volumul, sigla Pro)
	scriu si setul 2K, la 4/3 (marimea lui ScaraEcran la 2560x1440); celelalte poze nu au pereche si se maresc."""
	if not _imagineDinHds(cale):
		return None
	try:
		rel = path.relpath(path.normpath(cale), DOSAR_HDS)
	except ValueError:
		return None
	if rel.split(path.sep, 1)[0] == DOSAR_2K:
		return None
	c = path.join(DOSAR_HDS, DOSAR_2K, rel)
	return c if path.isfile(c) else None

def caleLaEcran(cale):
	"""calea unei poze HDSatelit de dat unui cod care o scaleaza singur la cutia lui (Picon: picon_default.png): cand
	ecranele HDSatelit se maresc (tema la 2K), perechea din HDSatelit/2k/ daca exista, altfel `cale`"""
	scara = _scaraHds[0]
	if scara is not None and scara.scaleaza and scara.sx[0] > scara.sx[1]:
		return imagine2k(cale) or cale
	return cale

def pozaHds(cale, desktop = None):
	"""pixmapul unei poze HDSatelit incarcate din cod (fara skin, deci fara ScaraEcran.imagine), la marimea ecranelor
	HDSatelit de acum: la 2K marita de 4/3 (din perechea 2K cand exista), la 1920x1080 asa cum e. None daca lipseste."""
	scara = _scaraHds[0]
	if scara is not None and scara.scaleaza and _imagineDinHds(cale):
		m = marimeImagine(cale)
		ptr = m and incarcaPixmapScalat(cale, _marime(m[0], scara.sx), _marime(m[1], scara.sy), desktop)
		if ptr is not None:
			return ptr
	return LoadPixmap(cale, desktop, True) if fileExists(cale) else None

def incarcaPixmapScalat(cale, w, h, desktop = None):
	"""imaginea `cale` la marimea w x h (ePicLoad, pe loc), tinuta minte; None la orice eroare (atunci se ia imaginea
	asa cum e). Aspectul dat lui setPara, (h * latime) / (inaltime * w), face ca resizePic sa umple exact w x h si cand
	latimea si inaltimea se schimba diferit (720x576); ce ramane din rotunjiri e transparent."""
	cheie = (cale, w, h)
	if cheie in _pixmapuriScalate:
		return _pixmapuriScalate[cheie]
	ptr = None
	m = marimeImagine(cale)
	# o poza a temei HDSatelit marita (tema la 2K): perechea desenata din vectori in HDSatelit/2k/, cand exista
	if m is not None and (w > m[0] or h > m[1]):
		c2k = imagine2k(cale)
		m2k = c2k and marimeImagine(c2k)
		if m2k and m2k[0] > m[0]:
			cale, m = c2k, m2k
	if m is not None and w > 0 and h > 0:
		try:
			if m == (w, h):
				ptr = LoadPixmap(cale, desktop, True)
			else:
				from enigma import ePicLoad
				if not _incarcator:
					_incarcator.append(ePicLoad())
				incarcator = _incarcator[0]
				incarcator.setPara((w, h, h * m[0], m[1] * w, False, 1, "#00000000"))
				if incarcator.startDecode(cale, w, h, False) == 0:
					ptr = incarcator.getData()
				if ptr is not None and desktop is not None:
					desktop.makeCompatiblePixmap(ptr)
		except Exception as e:
			skinNotice("imaginea %s nu s-a incarcat la %dx%d: %s" % (cale, w, h, e))
			ptr = None
	_pixmapuriScalate[cheie] = ptr
	return ptr

# HDSatelit: procent global de marire/micsorare a fonturilor OSD (80-130), setat din
# Screens/FontSetup.py si salvat in config.osd.fontscale. 100 = fara nicio schimbare.
# Cod propriu, foloseste doar mecanismul de scalare deja existent al lui parseFont().
_hds_fontscale_procent = 100


def setFontScalePercent(procent):
	global _hds_fontscale_procent
	_hds_fontscale_procent = max(80, min(130, int(procent)))


def getFontScalePercent():
	return _hds_fontscale_procent


def _hds_scaleaza(marime):
	if _hds_fontscale_procent == 100:
		return marime
	return max(1, (marime * _hds_fontscale_procent) // 100)


def parseFont(s, scale=((1, 1), (1, 1))):
	if not s:
		return gFont("Regular", _hds_scaleaza(20))
	if ';' in s:
		memorie = getattr(parseFont, '_explicate', None)
		if memorie is None:
			memorie = parseFont._explicate = {}
		date = memorie.get(s)
		if date is None:
			name, size = s.split(';')
			date = (name, int(size))
			if len(s) <= 128:
				if len(memorie) >= 256:
					memorie.clear()
				memorie[s] = date
		name, size = date
		return gFont(name, _hds_scaleaza(size * scale[0][0] // scale[0][1]))
	# a font alias from <fonts>, or a bare font name
	if s in fonts:
		name, size, height = fonts[s]
		return gFont(name, _hds_scaleaza(size * scale[0][0] // scale[0][1]))
	return gFont(s, _hds_scaleaza(20 * scale[0][0] // scale[0][1]))

def parseColor(s, default=None, _themeFallback=True):
	"""Resolve hex and palette colors, giving an explicit default priority over theme fallbacks."""
	if default is not None:
		try:
			return parseColor(s, _themeFallback=False)
		except Exception:
			return gRGB(default) if isinstance(default, int) else default
	if not s:
		raise SkinError("missing color value")
	if s[0] != '#':
		try:
			return colorNames[s]
		except KeyError:
			name = s.lower()
			if name in CULORI_DE_BAZA:
				return gRGB(CULORI_DE_BAZA[name])
			external = globals().get("dosareSkinStraine")
			if external and "," in s:
				return parseColor(s.split(",")[0].strip(), _themeFallback=_themeFallback)
			# Missing palette entries must not discard the entire widget attribute.
			if external and _themeFallback:
				if name in ("red4", "gl"):
					return gRGB(0xff4d4d if name == "red4" else 0x66ccff)
				return gRGB(0 if name.startswith(("bg", "background")) else 0xffffff)
			raise SkinError("color '%s' must be #aarrggbb or valid named color" % (s))
	try:
		memorie = getattr(parseColor, '_hex', None)
		if memorie is None:
			memorie = parseColor._hex = {}
		valoare = memorie.get(s)
		if valoare is None:
			valoare = int(s[1:], 0x10)
			if len(s) <= 9:
				if len(memorie) >= 512:
					memorie.clear()
				memorie[s] = valoare
		return gRGB(valoare)
	except ValueError:
		# Use the first gradient stop as the solid background.
		if dosareSkinStraine and "," in s:
			return parseColor(s.split(",")[0].strip(), _themeFallback=_themeFallback)
		raise

# HDSatelit: culorile de baza dupa nume, #aarrggbb (aa = 00 opac, ff transparent), cand skinul nu le defineste
CULORI_DE_BAZA = {"black": 0x00000000, "white": 0x00ffffff, "red": 0x00ff0000, "green": 0x0000ff00, "blue": 0x000000ff,
	"yellow": 0x00ffff00, "grey": 0x00808080, "gray": 0x00808080, "darkgrey": 0x00404040, "darkgray": 0x00404040,
	"lightgrey": 0x00c0c0c0, "lightgray": 0x00c0c0c0, "orange": 0x00ffa500, "transparent": 0xff000000,
	# numele de rol din skinurile altor imagini: textul alb pe fundal negru
	"foreground": 0x00ffffff, "background": 0x00000000}

# HDSatelit: degradeurile din teme (backgroundGradient, foregroundGradient, backgroundColor/foregroundColor cu virgula ale
# skin-urilor straine): "start[,mijloc],sfarsit,directie[,alphablend]", culori #aarrggbb sau nume din <colors>; directia
# vertical (de sus in jos) sau horizontal; alphablend 1/true/on/yes. Directiile ca eWidget.GRADIENT_* (lib/gui/ewidget.h).
GRADIENT_VERTICAL = 1
GRADIENT_HORIZONTAL = 2

def _esteCuloare(s):
	if s[:1] == '#':
		return len(s) in (7, 9)
	return s in colorNames or s.lower() in CULORI_DE_BAZA

def citesteDegrade(value):
	"""'a,b[,c],directie[,alphablend]' -> ([2 sau 3 culori gRGB], vertical (bool), alphablend (0 sau 1)). SkinError fara
	cel putin doua culori si o directie. O directie necunoscuta (alt cuvant) e verticala, ca in skin-urile straine."""
	value = gradients.get(value.strip(), value)
	parti = [p.strip() for p in value.split(',')]
	culori = [ ]
	for p in parti:
		if len(culori) == 3 or not _esteCuloare(p):
			break
		culori.append(parseColor(p))
	rest = parti[len(culori):]
	if len(culori) < 2 or not rest or len(rest) > 2 or not rest[0]:
		raise SkinError("degradeul \"%s\" trebuie sa fie start[,mijloc],sfarsit,horizontal|vertical[,alphablend]" % value)
	directie = rest[0].lower()
	if directie not in ("horizontal", "vertical"):
		skinNotice("degradeul \"%s\": directia \"%s\" necunoscuta, se ia vertical" % (value, rest[0]))
	alpha = len(rest) == 2 and rest[1].lower() in ("1", "alphablend", "enabled", "on", "true", "yes")
	return culori, directie != "horizontal", int(alpha)

def parseGradient(value):
	"""ca in skin-urile straine: (start, mijloc, sfarsit, directie, alphablend) pentru setBackgroundGradient; la doua
	culori mijlocul e chiar sfarsitul (asa le deosebeste eWidget)"""
	culori, vertical, alpha = citesteDegrade(value)
	if len(culori) == 2:
		culori.append(culori[1])
	return culori[0], culori[1], culori[2], GRADIENT_VERTICAL if vertical else GRADIENT_HORIZONTAL, alpha

def parseForegroundGradient(value):
	"""pentru eSlider.setForegroundGradient: ([2 sau 3 culori], 1 = vertical)"""
	culori, vertical, alpha = citesteDegrade(value)
	return culori, int(vertical)

def parseRadius(value):
	"""cornerRadius: '20' -> (20, 15); '20;top' sau '20;topLeft,bottomRight' -> raza si colturile rotunjite (bitii
	RADIUS_* din lib/gui/ewidget.h: 1 stanga sus, 2 dreapta sus, 4 stanga jos, 8 dreapta jos); un nume necunoscut nu adauga nimic"""
	raza, sep, colturi = value.partition(';')
	raza = int(raza.strip())
	if not sep:
		return raza, 15
	biti = {"topleft": 1, "topright": 2, "top": 3, "bottomleft": 4, "bottomright": 8, "bottom": 12, "left": 5, "right": 10, "all": 15}
	rez = 0
	for c in colturi.split(','):
		rez |= biti.get(c.strip().lower(), 0)
	return raza, rez


def parseParameter(s):
	"""'1, 2, -3' -> (1, 2, -3); '7' -> 7. ValueError when a part is not a whole number."""
	values = tuple(int(p.strip()) for p in s.split(','))
	return values[0] if len(values) == 1 else values

def parseImageParameter(s, path_prefix):
	"""an image for the lists drawn in Python (only in <hdsparameters>): a .png path relative to the folder of the
	skin, '%s' stands for the key (file type, remote key...). ValueError for anything else: no absolute paths,
	no '..', so a skin cannot point the receiver at files outside its folder."""
	s = s.strip()
	parts = s.split('/')
	if not s.lower().endswith('.png') or s[0] == '/' or '\\' in s or '\0' in s or '..' in parts or '' in parts:
		raise ValueError("not a .png file inside the skin folder")
	return path.join(path_prefix or "", s)

# HDSatelit 0.7.4 (OEA15): parametrii pictogramelor listelor, ca in OE-Alliance (ChoiceListNative, ChoiceListIcon_red,
# FileListNativeIcons, FileListIcon_movie, MovieListIcon_play, VirtualKeyboardNative, VirtualKeyboardNativeColors...).
# Valorile au si coduri 0x.., culori #.. si nume de culori din tema; numai aceste nume primesc forma lor, ca o valoare
# straina gresita pentru alt parametru sa nu treaca drept numere. Numele culorilor se citesc la desen (SkinIcon.culoare).
_PARAMETRU_PICTOGRAMA = re.compile(r"^(ChoiceList|FileList|MovieList|VirtualKeyboard)(Native\w*|Icon_\w+)$")

def parametruPictograma(s):
	"""'59922,red,red' -> (59922, 'red', 'red'); '0xea86,live' -> (0xEA86, 'live'); '#00ff0000' -> 0xff0000.
	ValueError pentru o parte goala."""
	parti = []
	for p in s.split(','):
		p = p.strip()
		if not p:
			raise ValueError("empty part")
		if p[:2].lower() == "0x":
			p = int(p, 16)
		elif p[0] == "#":
			p = int(p[1:], 16)
		elif p.lstrip("-").isdigit():
			p = int(p)
		elif p[0] == "*":
			p = p[1:]
		parti.append(p)
	return parti[0] if len(parti) == 1 else tuple(parti)

def readParameter(parameter, path_prefix, images = False, scara = None):
	"""<parameter name="..." value="..."/> into `parameters`; a bad value is skipped with one log line. `scara`
	(ScaraEcran, fisierele HDSatelit pe alt ecran): numerele se scaleaza (scaleazaParametru)."""
	name = parameter.attrib.get("name")
	value = parameter.attrib.get("value")
	if not name or value is None:
		skinWarning("%s: parameter without name or value skipped" % path_prefix)
		return
	if _PARAMETRU_PICTOGRAMA.match(name):
		# pictogramele din listele desenate in Python, forma OE-Alliance (Components/SkinIcon.py): cod, culoare, culoare
		# aleasa; inaintea numerelor obisnuite, ca un cod sa nu fie scalat niciodata
		try:
			parameters[name] = parametruPictograma(value)
			return
		except ValueError:
			pass
	try:
		parameters[name] = scaleazaParametru(name, parseParameter(value), scara)
		return
	except ValueError:
		pass
	if images:
		try:
			parameters[name] = parseImageParameter(value, path_prefix)
			return
		except ValueError:
			pass
	if path_prefix in dosareSkinStraine:
		# parametrii temelor externe pe care imaginea nu ii foloseste (culori, texte) nu sunt erori
		skinNotice("parameter %s=\"%s\" of the theme not used here" % (name, value))
		return
	skinWarning("parameter %s=\"%s\" skipped (expected whole numbers separated by commas%s)" % (name, value, images and ", or a .png file in the skin folder" or ""))

# --- the lists drawn in Python (FileList, ChoiceList, PluginList...) read their look from the skin ---------
# Every value has a default equal to what the 2011 code drew, so a skin without these entries looks as before.

_reportedParameters = set()

def getParameterFromSkin(name, default):
	"""(value, True) when the skin sets `name` with the shape of `default` (one number or a tuple of as many
	numbers), else (default, False). Another shape (a skin written for another image) is noted once in the log."""
	value = parameters.get(name)
	if value is None:
		return default, False
	if isinstance(default, tuple):
		good = isinstance(value, tuple) and len(value) == len(default)
	else:
		good = isinstance(value, int)
	if good:
		return value, True
	if name not in _reportedParameters:
		_reportedParameters.add(name)
		skinNotice("parameter %s=%r not used here (this image expects %s), default kept" % (name, value, isinstance(default, tuple) and "%d numbers" % len(default) or "one number"))
	return default, False

def getParameter(name, default):
	return getParameterFromSkin(name, default)[0]

def getListFont(name, default):
	"""(gFont, row height) for a list drawn in Python: <alias name=`name`> of the skin, else `default`
	= (font, size[, height]). A missing or zero height keeps the default one (None when there is none).
	The OSD font scale (FontSetup) applies to the size and to the row height."""
	family, size = default[0], default[1]
	height = len(default) > 2 and default[2] or None
	alias = fonts.get(name)
	if alias:
		try:
			a_family, a_size, a_height = alias
			if a_family and int(a_size) > 0:
				family, size = a_family, int(a_size)
			if a_height and int(a_height) > 0:
				height = int(a_height)
		except (TypeError, ValueError):
			if name not in _reportedParameters:
				_reportedParameters.add(name)
				skinNotice("font alias %s=%r not used here, default kept" % (name, alias))
	return gFont(family, _hds_scaleaza(size)), height and _hds_scaleaza(height)

def hasListFont(name):
	return name in fonts

def getListImage(name, key = None):
	"""the file of a list image set in <hdsparameters> (value="liste/fisier_%s.png"), for `key`; None when the
	skin does not set it or the file is missing. Keys are plain words (letters, digits, '_')."""
	value = parameters.get(name)
	if not isinstance(value, str):
		return None
	if key is not None:
		key = str(key)
		if not key or not all(c.isalnum() or c == '_' for c in key) or not key.isascii():
			return None
		value = value.replace('%s', key)
	elif '%s' in value:
		return None
	return fileExists(value) and value or None

def getListPixmap(name, key = None, default = None):
	"""(pixmap, True) for the skin image of `name`/`key`; else (pixmap of the file `default`, False); else (None, False).
	The skin images are drawn smooth (alpha blend), the old ones as before (alpha test)."""
	for filename, from_skin in ((getListImage(name, key), True), (default, False)):
		if filename and fileExists(filename):
			# o imagine a skinului HDSatelit pe alt ecran: la marimea ei inmultita (ca randurile, scalate la incarcare)
			scara = _scaraHds[0]
			if from_skin and scara is not None and _imagineDinHds(filename):
				m = marimeImagine(filename)
				ptr = m and incarcaPixmapScalat(filename, _marime(m[0], scara.sx), _marime(m[1], scara.sy))
				if ptr is not None:
					return ptr, from_skin
			try:
				ptr = LoadPixmap(filename, cached = True)
			except Exception as e:
				ptr = None
				print("[Skin] list image %s: %s" % (filename, e))
			if ptr is not None:
				return ptr, from_skin
	return None, False

def listRect(rect, width):
	"""(x, y, w, h) of an element in a list row `width` pixels wide: x below 0 counts from the right edge of
	the row, w of 0 or below reaches the right edge minus |w|"""
	x, y, w, h = rect
	if x < 0:
		x += width
	if w <= 0:
		w += width - x
	return x, y, max(0, w), h

def centerPixmap(rect, pixmap):
	"""(x, y, w, h) of `pixmap` centered in `rect`: this image draws a pixmap at its own size from the
	top left corner of its box (no scaling), so a smaller icon is moved to the middle of the box"""
	x, y, w, h = rect
	try:
		size = pixmap.size()
		pw, ph = size.width(), size.height()
	except Exception:
		return rect
	if pw <= 0 or ph <= 0:
		return rect
	return x + max(0, (w - pw) // 2), y + max(0, (h - ph) // 2), min(w, pw), min(h, ph)

# HDSatelit 0.7.6 (TSR, raportul 2152: firul interfetei ocupat 11,8 s in isfile sub readSkin, la pornire, cu o tema straina): fiecare
# poza a unui ecran (pixmap=, pointer=, pozele barelor) trecea la fiecare ecran construit prin aceleasi verificari pe disc
# (langa tema, suprascrierile din /etc/enigma2, HDSatelit/, skin_default/: pana la vreo 10 stat-uri pentru o poza care nu e langa
# tema), iar temele folosesc aceleasi poze pe zeci de ecrane. Rezultatul se tine minte o data pe pornire, cu tot cu cele negasite;
# se uita la fiecare loadSkin si dupa loadSkinData (dosarele temelor si rezolutia sunt atunci hotarate), iar cheia are si tema
# aleasa. Pozele din dosarul unui plugin nu se tin minte: un plugin se poate instala sau actualiza fara repornire.
# _caiPoze si _uitaCaiPoze stau sus, langa _xmlAfisaj: loadSkin le cheama la import (CPP, 16.11.2026)

def resolveSkinImage(filename, path_prefix):
	"""a skin image: next to the skin first (how skins for other images are written),
	then in the current skin, then the classic image path"""
	from sys import modules
	if not filename:
		return filename
	if filename[0] == '/':
		return _siglaTemaLipsa(filename, path_prefix) or filename
	pregatite = modules.get("Tools.HdsResurseTema")
	if pregatite is not None and pregatite.activa():
		return _resolveSkinImage(filename, path_prefix)
	if path_prefix and "/Plugins/" in path_prefix:
		from sys import modules
		memorie = modules.get('Tools.HdsCautareTema')
		if memorie is not None:
			return memorie.retine('poza-plugin', (path_prefix, filename), _resolveSkinImage, filename, path_prefix)
		return _resolveSkinImage(filename, path_prefix)
	try:
		ales = config.skin.primary_skin.value
	except Exception:
		ales = None
	cheie = (ales, path_prefix, filename)
	gasit = _caiPoze.get(cheie)
	if gasit is None:
		gasit = _caiPoze[cheie] = _resolveSkinImage(filename, path_prefix)
	return gasit

def _resolveSkinImage(filename, path_prefix):
	"""cautarea de pe disc din resolveSkinImage, neschimbata (fara memorie)"""
	base, sep, options = filename.partition('#')
	for candidate in (path.join(path_prefix, base) if path_prefix else None, resolveFilename(SCOPE_CURRENT_SKIN, base)):
		if candidate and fileExists(candidate):
			return candidate + sep + options
	gasit = resolveFilename(SCOPE_SKIN_IMAGE, filename, path_prefix=path_prefix)
	return _siglaTemaLipsa(gasit, path_prefix) or gasit

def _siglaTemaLipsa(filename, path_prefix):
	"""Recover an external theme asset only after normal resolution failed."""
	if not path_prefix or path_prefix not in dosareSkinStraine:
		return None
	base, sep, options = filename.partition('#')
	name = path.basename(base)
	if not name or fileExists(base):
		return None
	# A stale theme prefix can survive in an icon path or in a pixmaps list.
	if path.basename(path.dirname(base)) == "icons":
		for folder in (path_prefix, resolveFilename(SCOPE_SKIN, "skin_default")):
			icon = path.join(folder, "icons", name)
			if fileExists(icon):
				return icon + sep + options
	local = path.join(path_prefix, name)
	if fileExists(local):
		return local + sep + options
	if name not in ("imagelogo.png", "top_logo.png", "fury_logo.png"):
		return None
	sigla = resolveFilename(SCOPE_SKIN, 'hds-protectie-sigla.png')
	if fileExists(sigla):
		return sigla + sep + options
	return None

def collectAttributes(skinAttributes, node, skin_path_prefix=None, ignore=()):
	# walk all attributes
	for attrib, value in list(node.items()):
		if attrib in ignore:
			continue
		if attrib in ("pixmap", "backgroundPixmap", "selectionPixmap") or attrib in POZE_BARA or attrib in POZE_PISTA:
			value = resolveSkinImage(value, skin_path_prefix)
		elif attrib == "pixmaps" and "/icons/" in value and skin_path_prefix in dosareSkinStraine:
			# Keep valid entries and bare siblings in MultiPixmap's original search order.
			items = value.split(",")
			for i, item in enumerate(items):
				if "/icons/" in item:
					image = resolveFilename(SCOPE_SKIN_IMAGE, item.strip(), path_prefix=skin_path_prefix)
					items[i] = _siglaTemaLipsa(image, skin_path_prefix) or item
			value = ",".join(items)
		elif attrib in ("pointer", "seek_pointer", "seekPointer"):
			# "file.png:x,y": only the file part is a path
			name, sep, pos = value.partition(':')
			value = resolveSkinImage(name, skin_path_prefix) + sep + pos
		skinAttributes.append((attrib, value))

def loadPixmap(path, desktop):
	cached = False
	marime = None
	option = path.find("#")
	if option != -1:
		options = path[option+1:].split(',')
		path = path[:option]
		cached = "cached" in options
		# size=LxI: imaginea la alta marime (ecranele scalate, ScaraEcran.imagine); la o eroare, asa cum e
		for o in options:
			if o.startswith("size="):
				try:
					w, h = [int(v) for v in o[5:].split('x')]
					marime = (w, h)
				except ValueError:
					pass
	if marime is not None:
		ptr = incarcaPixmapScalat(path, marime[0], marime[1], desktop)
		if ptr is not None:
			return ptr
	ptr = LoadPixmap(path, desktop, cached)
	if ptr is None:
		raise SkinError("pixmap file %s not found!" % (path))
	return ptr

ALPHATEST = { "on": 1, "off": 0, "blend": 2 }
# <windowstyle><color name="...">: numele din skin-urile straine -> numele culorilor eWindowStyleSkinned de la noi
CULORI_STIL_NUME = {"Foreground": "LabelForeground", "ListboxBackgroundSelected": "ListboxSelectedBackground",
	"ListboxForegroundSelected": "ListboxSelectedForeground", "ListboxBackgroundMarked": "ListboxMarkedBackground",
	"ListboxForegroundMarked": "ListboxMarkedForeground", "ListboxBackgroundMarkedSelected": "ListboxMarkedAndSelectedBackground",
	"ListboxForegroundMarkedSelected": "ListboxMarkedAndSelectedForeground"}
# poza partii care se misca a barei de derulare din liste, cu numele din skin-urile straine
POZE_BARA = ("scrollbarSliderPicture", "scrollbarForegroundPixmap", "scrollbarSliderPixmap", "sliderPixmap")
# poza de sub bara (pista), cu numele din skin-urile straine
POZE_PISTA = ("scrollbarBackgroundPicture", "scrollbarBackgroundPixmap", "scrollbarbackgroundPixmap")
# scale/scaleFlags din skin-urile straine -> bitii lui ePixmap.setScale (lib/gui/epixmap.h): 1 intinsa, 2 proportiile
# pastrate (incape), 4 umple, 8 nescalata; aliniere 16 centru / 32 dreapta pe orizontala, 64 centru / 128 jos pe verticala
_SC_ASPECT, _SC_UMPLE, _SC_MUTA = 2, 4, 8
_SC_ORIZ = {"left": 0, "center": 16, "middle": 16, "right": 32}
_SC_VERT = {"top": 0, "center": 64, "middle": 64, "bottom": 128}

def parseScaleImagine(value):
	"""valoarea lui scale/scaleFlags -> bitii pentru ePixmap.setScale; ValueError pentru un nume necunoscut"""
	v = value.strip()
	if v.isdigit():
		# un numar (skin-urile vechi si ale noastre: scale="1", "2"...): 0 = cum e, orice alt numar = intinsa, ca inainte
		return 1 if int(v) else 0
	fix = {"0": 0, "none": 0, "off": 0, "1": 1, "scale": 1, "stretch": 1, "keepAspect": _SC_ASPECT, "scaleKeepAspect": _SC_ASPECT,
		"on": _SC_ASPECT, "aspect": _SC_ASPECT, "center": _SC_MUTA | 16 | 64, "width": _SC_ASPECT | 16 | 64,
		"height": _SC_ASPECT | 16 | 64, "fill": _SC_UMPLE | 16 | 64}
	if v in fix:
		return fix[v]
	for prefix, baza in (("scale", _SC_ASPECT), ("move", _SC_MUTA), ("", _SC_ASPECT)):
		if not v.startswith(prefix):
			continue
		rest = v[len(prefix):]
		if rest in ("Center", "Middle", "Scaled"):
			return baza | 16 | 64
		# leftTop, centerScaled, scaleRightBottom, moveMiddleTop...: orizontala apoi verticala
		m = re.match(r'^(left|center|middle|right)(Top|Center|Middle|Bottom|Scaled)$', rest[:1].lower() + rest[1:])
		if m:
			oriz, vert = m.group(1), m.group(2).lower()
			return baza | _SC_ORIZ[oriz] | (64 if vert == "scaled" else _SC_VERT[vert])
	raise ValueError("scale \"%s\" necunoscut" % value)
ADEVARAT = frozenset(("1", "true", "yes", "on", "enabled"))

def parsePadding(value):
	"""padding/textPadding din skin-urile straine: "a" (toate), "a,b" (stanga/dreapta, sus/jos) sau "a,b,c,d" (stanga,
	sus, dreapta, jos) -> 4 numere ca text; ValueError pentru alta forma"""
	parti = [str(int(p.strip())) for p in value.split(",")]
	if len(parti) in (1, 2):
		parti = (parti * 4)[:4]
	if len(parti) != 4:
		raise ValueError("padding \"%s\" trebuie sa aiba 1, 2 sau 4 numere" % value)
	return parti
ORIENTATION = {
	"orVertical": ("orVertical", False),
	"orTopToBottom": ("orVertical", False),
	"orBottomToTop": ("orVertical", True),
	"orHorizontal": ("orHorizontal", False),
	"orLeftToRight": ("orHorizontal", False),
	"orRightToLeft": ("orHorizontal", True),
}

def applySingleAttribute(guiObject, desktop, attrib, value, scale = ((1,1),(1,1))):
	try:
		if attrib == 'position':
			guiObject.move(pozitieFereastra(guiObject, desktop, value, scale) if isinstance(value, _PozitieFereastra)
				else parsePosition(value, scale, desktop, guiObject.csize() if value and "center" in value else None))
		elif attrib == 'size':
			guiObject.resize(parseSize(value, scale))
		elif attrib == 'title':
			guiObject.setTitle(_(value) if value else "")          # gettext gives the header of the catalogue for an empty text
		elif attrib == 'text':
			guiObject.setText(_(value) if value else "")
		elif attrib == 'font':
			guiObject.setFont(parseFont(value, scale))
		elif attrib == 'headerFont' and hasattr(guiObject, "setHeaderFont"):
			# lista de setari in skin-urile straine: fontul randurilor de titlu (fara valoare)
			guiObject.setHeaderFont(parseFont(value, scale))
		elif attrib == 'entryFont' and hasattr(guiObject, "setSecondFont"):
			# lista de setari in skin-urile straine: fontul randurilor (stanga); valueFont e al valorilor
			guiObject.setFont(parseFont(value, scale))
		elif attrib == 'zPosition':
			guiObject.setZPosition(int(value))
		elif attrib == 'itemHeight':
			guiObject.setItemHeight(int(value))
		elif attrib in ("pixmap", "backgroundPixmap", "selectionPixmap"):
			ptr = loadPixmap(value, desktop) # this should already have been filename-resolved.
			if attrib == "pixmap":
				guiObject.setPixmap(ptr)
			elif attrib == "backgroundPixmap":
				guiObject.setBackgroundPicture(ptr)
			else:
				guiObject.setSelectionPicture(ptr)
		elif attrib in ("alphatest", "alphaTest"): # used by ePixmap; alphaTest = numele din skin-urile straine
			guiObject.setAlphatest(ALPHATEST[value])
		elif attrib in ("scale", "scaleFlags"):
			# skin-urile straine: "0"/"none"/"off" = imaginea cum e; "1"/"scale"/"stretch" = intinsa pe tot elementul;
			# keepAspect, centerScaled, leftTop... = cu proportiile pastrate si aliniata; "center"/"move..." = nescalata,
			# aliniata; "fill" = umple elementul (ce iese se taie). Inainte orice valoare, chiar si "0", o intindea.
			guiObject.setScale(parseScaleImagine(value))
		elif attrib == "orientation": # used by eSlider
			name, swapped = ORIENTATION[value]
			guiObject.setOrientation(getattr(guiObject, name), swapped)
		elif attrib in ("valign", "verticalAlignment", "vAlign"):
			# verticalAlignment/vAlign: numele noi din skin-urile straine; "middle" = center
			guiObject.setVAlign({ "top": guiObject.alignTop, "center": guiObject.alignCenter, "middle": guiObject.alignCenter, "bottom": guiObject.alignBottom }[value.strip()])
		elif attrib in ("halign", "horizontalAlignment", "hAlign"):
			guiObject.setHAlign({ "left": guiObject.alignLeft, "center": guiObject.alignCenter, "right": guiObject.alignRight, "block": guiObject.alignBlock }[value.strip()])
		elif attrib == "flags":
			for f in value.split(','):
				f = f.strip()
				if hasattr(eWindow, f):
					guiObject.setFlag(getattr(eWindow, f))
				elif f == "wfBorder":
					# skin-urile straine: fereastra cu rama, adica ce face si fara steag
					pass
				else:
					skinWarning("unknown window flag %s" % f)
		elif attrib == "backgroundColor":
			value = gradients.get(value.strip(), value)
			if ',' in value and hasattr(guiObject, "setBackgroundGradient"):
				# skin-urile straine: o culoare cu virgula e un degrade. Prima culoare ramane fundalul simplu (listele si
				# ferestrele nu deseneaza degradeul), degradeul se deseneaza peste ea pe etichete si pe celelalte elemente.
				guiObject.setBackgroundColor(parseColor(value.split(',')[0].strip()))
				guiObject.setBackgroundGradient(*parseGradient(value))
			else:
				guiObject.setBackgroundColor(parseColor(value))
		elif attrib == "backgroundGradient" and hasattr(guiObject, "setBackgroundGradient"):
			guiObject.setBackgroundGradient(*parseGradient(value))
		elif attrib == "backgroundColorSelected":
			guiObject.setBackgroundColorSelected(parseColor(value))
		elif attrib == "selectionBackgroundColor" and hasattr(guiObject, "setBackgroundColorSelected"):
			# HDSatelit 0.7.5: numele din temele unor pluginuri pentru culorile randului ales (AS17)
			guiObject.setBackgroundColorSelected(parseColor(value))
		elif attrib == "selectionForegroundColor" and hasattr(guiObject, "setForegroundColorSelected"):
			guiObject.setForegroundColorSelected(parseColor(value))
		elif attrib == "foregroundColor" and not hasattr(guiObject, "setForegroundColor"):
			# HDSatelit 0.7.5: foregroundColor pe fereastra (eWindow) nu are ce colora; primit fara avertisment (AS17)
			pass
		elif attrib == "foregroundColor":
			value = gradients.get(value.strip(), value)
			if ',' in value and hasattr(guiObject, "setForegroundGradient"):
				# bara de progres din skin-urile straine: degradeul in foregroundColor; prima culoare cand degradeurile sunt oprite
				culori, vertical = parseForegroundGradient(value)
				guiObject.setForegroundColor(culori[0])
				guiObject.setForegroundGradient(*(culori + [vertical]))
			else:
				guiObject.setForegroundColor(parseColor(value))
		elif attrib == "foregroundGradient" and hasattr(guiObject, "setForegroundGradient"):
			culori, vertical = parseForegroundGradient(value)
			guiObject.setForegroundGradient(*(culori + [vertical]))
		elif attrib == "foregroundGradient" and hasattr(guiObject, "setForegroundColor"):
			# Widgeturile vechi pot folosi prima culoare.
			guiObject.setForegroundColor(parseForegroundGradient(value)[0][0])
		elif attrib in ("itemCornerRadius", "itemCornerRadiusSelected") and hasattr(guiObject, "setItemCornerRadius"):
			# randurile listelor in skin-urile straine: colturile rotunjite ale randului (Selected = al celui ales)
			factor = min(scale[0][0] / float(scale[0][1]), scale[1][0] / float(scale[1][1]))
			raza, colturi = parseRadius(value)
			getattr(guiObject, "set" + attrib[0].upper() + attrib[1:])(max(0, int(round(raza * factor))), colturi)
		elif attrib in ("itemGradient", "itemGradientSelected") and hasattr(guiObject, "setItemGradient"):
			# degradeul din spatele randului (Selected = al celui ales); forma ca la backgroundColor cu virgula
			getattr(guiObject, "set" + attrib[0].upper() + attrib[1:])(*parseGradient(value))
		elif attrib == "itemBorderWidthSelected":
			# HDSatelit (THM0212A): chenarul randului ales (tema Simplu: 2 px), pe colturile lui rotunjite; grosimea vine
			# deja cu scara ecranului (ScaraEcran._valoareCalculata); o imagine fara chenar lasa randul ca pana acum
			if hasattr(guiObject, "setItemBorderWidthSelected"):
				guiObject.setItemBorderWidthSelected(int(value))
		elif attrib == "itemBorderColorSelected":
			if hasattr(guiObject, "setItemBorderColorSelected"):
				guiObject.setItemBorderColorSelected(parseColor(value))
		elif attrib == "itemSpacing" and hasattr(guiObject, "setItemSpacing"):
			# spatiul dintre elementele listei (x, y; un singur numar = amandoua); "0,0" = lista ca pana acum
			parti = [int(v) for v in value.split(",")]
			x, y = (parti * 2)[:2]
			guiObject.setItemSpacing(ePoint(x * scale[0][0] // scale[0][1], y * scale[1][0] // scale[1][1]))
		elif attrib == "itemSpacing" and all(int(p) == 0 for p in value.split(",")):
			# o imagine fara setItemSpacing: "0,0" e chiar ce face lista
			pass
		elif attrib == "listOrientation" and hasattr(guiObject, "setOrientation") and hasattr(guiObject, "orGrid"):
			# listele orizontale si in grila ale skin-urilor straine (vertical = ca pana acum)
			guiObject.setOrientation({"vertical": guiObject.orVertical, "horizontal": guiObject.orHorizontal,
				"grid": guiObject.orGrid}[value.strip()])
		elif attrib == "animationMode":
			# animatia ferestrei la deschidere/inchidere, cu valorile din OE-Alliance (Components/HdsAnimatiiFerestre.py);
			# pe elementele care nu sunt ferestre nu inseamna nimic
			if hasattr(guiObject, "setAnimationMode"):
				guiObject.setAnimationMode(parseAnimationMode(value))
		elif attrib == "scrollbarScroll" and hasattr(guiObject, "setScrollMargin"):
			# "byLine": lista se muta rand cu rand (la noi: cu un rand vazut dincolo de cel ales); "byPage": pe pagini, ca acum
			guiObject.setScrollMargin(1 if value.strip() == "byLine" else 0)
		elif attrib == "separatorLineColor" and hasattr(guiObject, "setSeparatorColor"):
			# linia dintre randurile listei (skin-urile straine)
			guiObject.setSeparatorColor(parseColor(value))
		elif attrib == "separatorLineSize" and hasattr(guiObject, "setSeparatorSize"):
			guiObject.setSeparatorSize(int(value) * scale[1][0] // scale[1][1])
		elif attrib == "spacingColor" and hasattr(guiObject, "setSpacingColor"):
			# culoarea spatiilor dintre elementele listei (cu itemSpacing)
			guiObject.setSpacingColor(parseColor(value))
		elif attrib == "itemWidth" and hasattr(guiObject, "setItemWidth"):
			guiObject.setItemWidth(int(value) * scale[0][0] // scale[0][1])
		elif attrib == "itemAlignment" and hasattr(guiObject, "setItemAlignment"):
			# unde sta blocul elementelor cand e mai mic decat lista; justify = spatiile cresc pana o umplu
			v = value.strip()
			v = {"default": "leftTop", "center": "centerMiddle", "justify": "justifyFull"}.get(v, v)
			guiObject.setItemAlignment(getattr(guiObject, "itemAlign" + v[0].upper() + v[1:]))
		elif attrib == "cornerRadius" and hasattr(guiObject, "setCornerRadius"):
			factor = min(scale[0][0] / float(scale[0][1]), scale[1][0] / float(scale[1][1]))
			raza, colturi = parseRadius(value)
			guiObject.setCornerRadius(max(0, int(round(raza * factor))))
			# "20;top": numai colturile alese; toate (15) e chiar ce face setCornerRadius singur
			if colturi != 15 and hasattr(guiObject, "setCornerEdges"):
				guiObject.setCornerEdges(colturi)
		elif attrib == "foregroundColorSelected":
			guiObject.setForegroundColorSelected(parseColor(value))
		elif attrib == "valueColor":
			# HDSatelit (THM0112B): culoarea valorilor unei liste de setari pe randurile nealese (tema Simplu: accentul);
			# o imagine fara setValueColor lasa valorile in culoarea textului, ca pana acum
			if hasattr(guiObject, "setValueColor"):
				guiObject.setValueColor(parseColor(value))
		elif attrib == "shadowColor":
			guiObject.setShadowColor(parseColor(value))
		elif attrib == "selectionDisabled":
			guiObject.setSelectionEnable(0)
		elif attrib == "selection":
			# skin-urile straine: selection="0"/"false" = fara bara de alegere
			guiObject.setSelectionEnable(int(value.strip().lower() in ADEVARAT))
		elif attrib == "transparent":
			# skin-urile straine scriu si "yes"/"true"/"on"
			v = value.strip().lower()
			guiObject.setTransparent(int(v) if v.isdigit() else int(v in ADEVARAT))
		elif attrib == "borderColor" and (hasattr(guiObject, "setBorderColor") or not hasattr(guiObject, "setWidgetBorderColor")):
			guiObject.setBorderColor(parseColor(value))
		elif attrib == "borderWidth" and (hasattr(guiObject, "setBorderWidth") or not hasattr(guiObject, "setWidgetBorderWidth")):
			guiObject.setBorderWidth(int(value))
		elif attrib in ("borderColor", "widgetBorderColor") and hasattr(guiObject, "setWidgetBorderColor"):
			# chenarul elementului (skin-urile straine: widgetBorder*; pe liste si alte elemente fara chenar propriu si
			# borderColor/borderWidth, ca acolo); pe etichete borderColor ramane conturul textului
			guiObject.setWidgetBorderColor(parseColor(value))
		elif attrib in ("borderWidth", "widgetBorderWidth") and hasattr(guiObject, "setWidgetBorderWidth"):
			guiObject.setWidgetBorderWidth(int(value))
		elif attrib == "underline" and hasattr(guiObject, "setUnderline"):
			# ghidul recipes/underline: 1/yes/true/on/enabled/underline = subliniat
			guiObject.setUnderline(int(value.strip().lower() in ADEVARAT or value.strip().lower() == "underline"))
		elif attrib == "fontScale" and hasattr(guiObject, "setFontScale"):
			# skin-urile straine: "size[;limita]" sau "width[;limita]" (limita implicita -4: cel mult 4 puncte mai mic):
			# textul prea lat pentru eticheta se scrie cu litere mai mici, numai unde tema cere asta
			fel, sep, limita = value.partition(";")
			limita = int(limita) if sep and limita.strip() else -4
			guiObject.setFontScale({"size": 1, "width": 2}[fel.strip()], limita * scale[1][0] // scale[1][1])
		elif attrib == "alphaBlend" and hasattr(guiObject, "setWidgetAlphaBlend"):
			# alphaBlend="1": culoarea de fundal cu transparenta se amesteca cu fundalul de dedesubt
			guiObject.setWidgetAlphaBlend(int(value.strip().lower() in ADEVARAT))
		elif attrib == "textBorderColor" and hasattr(guiObject, "setTextBorderColor"):
			# conturul textului cu numele nou al skin-urilor straine (pe etichete, borderColor e acelasi lucru)
			guiObject.setTextBorderColor(parseColor(value))
		elif attrib == "textBorderWidth" and hasattr(guiObject, "setTextBorderWidth"):
			guiObject.setTextBorderWidth(int(value))
		elif attrib == "scrollbarMode":
			# skin-urile straine: showOnDemandShrink (la noi lista isi strange singura coloana din dreapta) si barele din
			# stanga/sus (showLeftOnDemand, showLeftAlways, showLeft, showTopOnDemand, showTopAlways): la noi bara e in dreapta
			v = value.strip()
			mod = { "showOnDemand": "showOnDemand", "showOnDemandShrink": "showOnDemand", "showLeftOnDemand": "showOnDemand",
				"showLeft": "showOnDemand", "showTopOnDemand": "showOnDemand", "showAlways": "showAlways",
				"showLeftAlways": "showAlways", "showTopAlways": "showAlways", "showNever": "showNever",
				# HDSatelit 0.7.5: formele scurte din temele unor pluginuri (AS17: scrollbarMode="never")
				"never": "showNever", "always": "showAlways", "onDemand": "showOnDemand" }[v]
			guiObject.setScrollbarMode(getattr(guiObject, mod))
		elif attrib in ("scrollbarForegroundColor", "scrollbarSliderForegroundColor") and hasattr(guiObject, "setScrollbarForegroundColor"):
			# bara de derulare a listelor, numele din skin-urile straine (cele vechi scrollbarSlider* si cele noi)
			guiObject.setScrollbarForegroundColor(parseColor(value))
		elif attrib in POZE_BARA and hasattr(guiObject, "setScrollbarForegroundPixmap"):
			guiObject.setScrollbarForegroundPixmap(loadPixmap(value, desktop))
		elif attrib in POZE_PISTA and hasattr(guiObject, "setScrollbarBackgroundPixmap"):
			guiObject.setScrollbarBackgroundPixmap(loadPixmap(value, desktop))
		elif attrib == "scrollbarBackgroundColor" and hasattr(guiObject, "setScrollbarBackgroundColor"):
			guiObject.setScrollbarBackgroundColor(parseColor(value))
		elif attrib in ("scrollbarBorderColor", "scrollbarSliderBorderColor") and hasattr(guiObject, "setScrollbarBorderColor"):
			guiObject.setScrollbarBorderColor(parseColor(value))
		elif attrib == "scrollbarBorderWidth" and hasattr(guiObject, "setScrollbarSliderBorderWidth"):
			guiObject.setScrollbarSliderBorderWidth(int(value))
		elif attrib == "scrollbarRadius" and hasattr(guiObject, "setScrollbarRadius"):
			guiObject.setScrollbarRadius(parseRadius(value)[0])
		elif attrib == "scrollbarOffset" and hasattr(guiObject, "setScrollbarOffset"):
			guiObject.setScrollbarOffset(int(value))
		elif attrib == "scrollbarWidth":
			# HDSatelit 0.7.4: latimea barei de derulare din tema (inainte primita si ignorata)
			guiObject.setScrollbarWidth(parseScale(value) * scale[0][0] // scale[0][1])
		elif attrib == "scrollbarSliderBorderWidth":
			guiObject.setScrollbarSliderBorderWidth(int(value))
		elif attrib == "enableWrapAround":
			guiObject.setWrapAround(value.strip().lower() not in ("0", "false", "off", "no"))
		elif attrib in ("pointer", "seek_pointer", "seekPointer"):
			(name, pos) = value.split(':')
			pos = parsePosition(pos, scale)
			ptr = loadPixmap(name, desktop)
			guiObject.setPointer(0 if attrib == "pointer" else 1, ptr, pos)
		elif attrib == 'shadowOffset':
			guiObject.setShadowOffset(parsePosition(value, scale))
		elif attrib == 'noWrap':
			guiObject.setNoWrap(int(value) if value.isdigit() else 1)
		elif attrib == 'wrap':
			# skin-urile straine: wrap="1"/"wrap" = randuri multe; "0"/"noWrap"/"ellipsis" = un singur rand (la noi textul
			# prea lung pe un rand se deruleaza, in loc sa fie taiat cu "...")
			v = value.strip()
			guiObject.setNoWrap(0 if v == "wrap" or v.lower() in ADEVARAT else 1)
		elif attrib == 'textOffset' and not hasattr(guiObject, "setTextOffset") and hasattr(guiObject, "setPadding"):
			# skin-urile straine: textOffset pe etichete e acelasi lucru cu padding (x stanga si dreapta, y sus si jos)
			x, y = [int(v) for v in parsePadding(value)[:2]]
			sx, sy = scale
			guiObject.setPadding(x * sx[0] // sx[1], y * sy[0] // sy[1], x * sx[0] // sx[1], y * sy[0] // sy[1])
		elif attrib == 'textOffset':
			guiObject.setTextOffset(parsePosition(value, scale))
		elif attrib in ('padding', 'textPadding') and hasattr(guiObject, "setTextOffset"):
			# skin-urile straine, la liste: "stanga,sus[,dreapta,jos]" (sau un numar pentru toate); la noi lista stie
			# numai departarea textului de stanga si de sus
			guiObject.setTextOffset(parsePosition(",".join(parsePadding(value)[:2]), scale))
		elif attrib in ('padding', 'textPadding') and hasattr(guiObject, "setPadding"):
			# etichetele: textul la departarea data de margini (stanga, sus, dreapta, jos), fundalul pe tot elementul
			l, t, r, b = [int(v) for v in parsePadding(value)]
			sx, sy = scale
			guiObject.setPadding(l * sx[0] // sx[1], t * sy[0] // sy[1], r * sx[0] // sx[1], b * sy[0] // sy[1])
		elif attrib in ('secondfont', 'secondFont', 'valueFont'):
			# valueFont/secondFont: numele noi ale fontului valorilor din lista de setari
			guiObject.setSecondFont(parseFont(value, scale))
		elif attrib == 'scrollText':
			# skin-urile straine: derularea textului prea lung; la noi eticheta il deruleaza singura (eDerulare)
			pass
		elif attrib == 'id':
			pass
		elif attrib not in _reportedAttributes:
			# attributes of newer skins that this image does not draw yet: reported once, never fatal
			_reportedAttributes.add(attrib)
			print("[Skin] attribute %s is not supported yet (first seen on %s)" % (attrib, guiObject.__class__.__name__))
	except Exception as e:
		skinWarning("%s: attribute %s=\"%s\" not applied (%s)" % (guiObject.__class__.__name__, attrib, value, e))

def applyAllAttributes(guiObject, desktop, attributes, scale):
	# position dupa size, ca la ecran (GUISkin.applySkin): "center" se socoteste cu marimea elementului, iar pluginurile
	# scriu des position inaintea lui size; inainte de resize marimea e (-1,-1) si elementul pleca de la mijlocul ecranului.
	# Ordinea celorlalte atribute ramane (sortare stabila); o pozitie cu numere iese la fel in orice ordine.
	for (attrib, value) in _ordoneazaAtribute(attributes):
		applySingleAttribute(guiObject, desktop, attrib, value, scale)


_atributeOrdonate = {}


def _ordoneazaAtribute(attributes):
	cheie = tuple(attributes)
	try:
		rez = _atributeOrdonate.get(cheie)
		if rez is None:
			# O singura parcurgere, fara doua generatoare pentru fiecare widget.
			altele, pozitii = [], []
			for atribut in cheie:
				(pozitii if atribut[0] == 'position' else altele).append(atribut)
			rez = tuple(altele + pozitii)
			if len(_atributeOrdonate) >= 256:
				_atributeOrdonate.pop(next(iter(_atributeOrdonate)))
			_atributeOrdonate[cheie] = rez
		return rez
	except TypeError:
		# Unele extensii trimit liste sau obiecte in valoarea atributului.
		return sorted(cheie, key=lambda a: a[0] == 'position')

def resolveFontFile(filename, path_prefix):
	for candidate in (path.join(path_prefix or "", filename), resolveFilename(SCOPE_FONTS, filename, path_prefix=path_prefix), resolveFilename(SCOPE_CURRENT_SKIN, filename)):
		if candidate and fileExists(candidate):
			return candidate
	return None

def _fontTema(resolved_font, filename, name):
	"""tema externa: un fisier care nu e font ar opri enigma2 din cod nativ, deci nu ajunge la addFont; un font lipsa sau
	stricat al carui nume nu l-a dat deja HDSatelit ia un font al imaginii cu acelasi rol. Calea de folosit sau None."""
	T = _Tema()
	if resolved_font is not None and T.fontBun(resolved_font):
		return resolved_font
	skinNotice("font %s (%s) of the theme is missing or not a font" % (filename, name))
	if T.fontDinImagine(name, [x for x in dom_skins if x[0] not in dosareSkinStraine]):
		return None
	return T.fontRezerva(name, resolveFilename(SCOPE_FONTS, ""))

def _cuFactor(atribute):
	"""get pentru atributele unui element din tema, cu expresiile cu f ("Regular;20*f") socotite"""
	valori = _Tema().valoareCuFactor
	def citeste(nume, implicit = None):
		v = atribute.get(nume)
		return valori(v) if v else (implicit if v is None else v)
	return citeste


_rezervaAraba = None
_limbaRezervaAraba = False


def _inregistreazaFont(cale, nume, scala, replacement):
	global _limbaRezervaAraba, _rezervaAraba
	# -1 este Fallback, nu Replacement. Restul valorilor XML isi pastreaza contractul.
	rol = -1 if str(replacement).strip() == "-1" else bool(replacement)
	try:
		from enigma import eTextPara
	except ImportError:
		addFont(cale, nume, scala, rol)
		return
	if _rezervaAraba is None:
		_rezervaAraba = _HdsSkinuri.RezervaAraba()
	_rezervaAraba.inregistreaza(cale, nume, scala, rol, addFont,
		eTextPara.setReplacementFont, resolveFilename(SCOPE_FONTS, ""), getattr(eTextPara, "setArabicFont", None))
	if not _limbaRezervaAraba:
		from Components.Language import language
		language.addCallback(_rezervaAraba.invalideaza)
		_limbaRezervaAraba = True

def loadSingleSkinData(desktop, skin, path_prefix, scara = None):
	"""loads skin data like colors, fonts, window style; each entry on its own, a bad one is skipped. `scara`
	(ScaraEcran): un fisier HDSatelit cand ecranul final are alta rezolutie (loadSkinData)."""
	if skin.tag != "skin":
		skinWarning("%s: root element must be 'skin'" % path_prefix)
		return
	if scara is not None and not scara.scaleaza:
		scara = None
	# fonturile (parseFont ia primul factor) cu sf, pozitiile si marimile cu sx si sy
	scara_font = scara and (scara.sf, scara.sf) or ((1,1),(1,1))
	scara_xy = scara and (scara.sx, scara.sy) or ((1,1),(1,1))
	dinHds = esteDinHds(path_prefix)
	dinTema = path_prefix in dosareSkinStraine

	for c in skin.findall("output"):
		try:
			id = int(c.attrib.get('id') or 0)
			if id == 0: # framebuffer
				for res in c.findall("resolution"):
					get_attr = res.attrib.get
					xres = int(get_attr("xres") or 720)
					yres = int(get_attr("yres") or 576)
					# un fisier HDSatelit scalat (tema straina, sau 2K ales: rezolutiaTemeiHds) pune ecranul final, nu
					# grila lui de 1920x1080; altfel l-ar strica pe cel cerut deja de loadSkinData
					if scara is not None and dinHds:
						xres, yres = scara.ecran
					from enigma import gMainDC
					dc = gMainDC.getInstance()
					dc.setResolution(xres, yres)
					# R2K: desktopul ia marimea primita de placa (driverul poate refuza una mai mare: hi_fb pe HiSilicon)
					try:
						px, py = dc.resolutionX(), dc.resolutionY()
						if px > 0 and py > 0 and (px, py) != (xres, yres):
							skinWarning("%s: placa a refuzat %dx%d, interfata ramane %dx%d" % (path_prefix, xres, yres, px, py))
							xres, yres = px, py
					except AttributeError:
						pass
					desktop.resize(eSize(xres, yres))
		except Exception as e:
			skinWarning("%s: output: %s" % (path_prefix, e))

	for c in skin.findall("colors"):
		for color in c.findall("color"):
			name = color.attrib.get("name")
			value = color.attrib.get("value")
			# Keep saved user palettes intact when switching back to Standard.
			if _culoriVarianta and (dinHds or skin is _radacinaSkinUser):
				value = _culoriVarianta.get(name, value)
			try:
				if value and "," in value:
					gradients[name] = value
					colorNames[name] = parseColor(value.split(",")[0].strip())
				else:
					gradients.pop(name, None)
					colorNames[name] = parseColor(value)
				# paleta HDSatelit, pentru ecranele noastre cand e ales alt skin (ScaraEcran.culori)
				if dinHds and name and value:
					if value[0] == '#':
						culoriHds[name] = value
					elif value in culoriHds:
						culoriHds[name] = culoriHds[value]
			except Exception as e:
				skinWarning("color %s=%s: %s" % (name, value, e))

	for c in skin.findall("fonts"):
		for font in c.findall("font"):
			get_attr = font.attrib.get
			filename = get_attr("filename", "<NONAME>")
			name = get_attr("name", "Regular")
			try:
				scale = int(get_attr("scale") or 100)
				resolved_font = resolveFontFile(filename, path_prefix)
				if dinTema:
					resolved_font = _fontTema(resolved_font, filename, name)
					if resolved_font is None:
						continue
				if resolved_font is None:
					skinWarning("font file %s (%s) not found" % (filename, name))
					continue
				_inregistreazaFont(resolved_font, name, scale, get_attr("replacement"))
			except Exception as e:
				skinWarning("font %s: %s" % (name, e))
		for alias in c.findall("alias"):
			get_attr = alias.attrib.get
			if dinTema:
				get_attr = _cuFactor(alias.attrib)
			try:
				size, height = int(get_attr("size")), int(get_attr("height") or 0)
				if scara is not None:
					size, height = _marime(size, scara.sf), _marime(height, scara.sy)
				fonts[get_attr("name")] = (get_attr("font"), size, height)
				latime = int(get_attr("width") or 0)
				if scara is not None and latime:
					latime = _marime(latime, scara.sx)
				latimiFont[get_attr("name")] = latime
			except Exception as e:
				skinWarning("font alias %s: %s" % (get_attr("name"), e))

	for c in skin.findall("parameters"):
		for parameter in c.findall("parameter"):
			readParameter(parameter, path_prefix, scara = scara)
	# only this image reads <hdsparameters> (the others skip unknown elements): numbers that replace the ones
	# above for this image, and the images of the lists drawn in Python
	for c in skin.findall("hdsparameters"):
		for parameter in c.findall("parameter"):
			readParameter(parameter, path_prefix, images = True, scara = scara)

	for c in skin.findall("subtitles"):
		from enigma import eSubtitleWidget
		scale = scara_font
		for substyle in c.findall("sub"):
			get_attr = substyle.attrib.get
			try:
				face = getattr(eSubtitleWidget, get_attr("name") or "", None)
				# Subtitle_MAX is the number of styles, not a style: newer skins list it anyway
				if not isinstance(face, int) or face < 0 or face >= eSubtitleWidget.Subtitle_MAX:
					skinNotice("subtitle style %s ignored (not used by this image)" % get_attr("name"))
					continue
				font = parseFont(get_attr("font"), scale)
				col = get_attr("foregroundColor")
				foregroundColor = parseColor(col) if col else gRGB(0xFFFFFF)
				haveColor = col and 1 or 0
				# newer skins describe an outline (borderColor/borderWidth); here it becomes a shadow
				col = get_attr("shadowColor") or get_attr("borderColor")
				shadowColor = parseColor(col) if col else gRGB(0)
				offset = get_attr("shadowOffset")
				if not offset and get_attr("borderWidth"):
					offset = "%s,%s" % (get_attr("borderWidth"), get_attr("borderWidth"))
				shadowOffset = parsePosition(offset, scale)
				eSubtitleWidget.setFontStyle(face, font, haveColor, foregroundColor, shadowColor, shadowOffset)
			except Exception as e:
				skinWarning("subtitle style %s: %s" % (get_attr("name"), e))

	for windowstyle in skin.findall("windowstyle"):
		try:
			style = eWindowStyleSkinned()
			id = int(windowstyle.attrib.get("id") or 0)
			rama = {}

			# defaults
			font = gFont("Regular", 20)
			offset = eSize(20, 5)
			for title in windowstyle.findall("title"):
				get_attr = title.attrib.get
				if dinTema:
					get_attr = _cuFactor(title.attrib)
				if get_attr("offset"):
					offset = parseSize(get_attr("offset"), scara_xy)
				if get_attr("font"):
					font = parseFont(get_attr("font"), scara_font)
			style.setTitleFont(font)
			style.setTitleOffset(offset)

			# FUR: fonturile listelor de setari din stilul ferestrei (stilListaSetari); cu o tema straina aleasa raman ale ei,
			# chiar daca dupa ea se incarca fisierele HDSatelit
			if dinTema or not dosareSkinStraine:
				lista = {}
				for configList in windowstyle.findall("configList"):
					get_attr = configList.attrib.get
					if dinTema:
						get_attr = _cuFactor(configList.attrib)
					for xml_nume, atribut in _ATRIBUTE_LISTA_SETARI:
						v = (get_attr(xml_nume) or "").strip()
						if v:
							try:
								parseFont(v, scara_font)  # numai verificarea; se tine textul, ca atributul din XML
								if scara is not None and ";" in v:
									nume_font, marime = v.split(";")
									v = "%s;%d" % (nume_font, int(marime) * scara_font[0][0] // scara_font[0][1])
								lista[atribut] = v
							except Exception as e:
								skinWarning("%s: configList %s=%s: %s" % (path_prefix, xml_nume, v, e))
				if lista:
					stilListaSetari[id] = lista
				else:
					stilListaSetari.pop(id, None)

			for borderset in windowstyle.findall("borderset"):
				bsName = str(borderset.attrib.get("name"))
				for pixmap in borderset.findall("pixmap"):
					get_attr = pixmap.attrib.get
					bpName = get_attr("pos")
					filename = get_attr("filename")
					if not (filename and bpName):
						continue
					try:
						imagine = resolveSkinImage(filename, path_prefix)
						png = loadPixmap(scara.imagine(imagine) if scara is not None else imagine, desktop)
						style.setPixmap(getattr(eWindowStyleSkinned, bsName), getattr(eWindowStyleSkinned, bpName), png)
						if bsName == "bsWindow":
							try:
								m = png.size()
								w, h = int(m.width()), int(m.height())
								for parte in ("bpTopLeft", "bpTop", "bpTopRight", "bpLeft", "bpRight", "bpBottomLeft", "bpBottom", "bpBottomRight"):
									if bpName in (parte, "bpAll"):
										rama[parte] = (w, h)
							except (AttributeError, TypeError, ValueError):
								pass
					except Exception as e:
						skinWarning("borderset %s/%s: %s" % (bsName, bpName, e))

			for color in windowstyle.findall("color"):
				get_attr = color.attrib.get
				colorType = get_attr("name")
				# skin-urile straine: numele noi ale culorilor ferestrei (ListboxBackgroundSelected...), puse pe ale noastre
				colorType = CULORI_STIL_NUME.get(colorType, colorType)
				try:
					style.setColor(getattr(eWindowStyleSkinned, "col" + colorType), parseColor(get_attr("color")))
				except Exception as e:
					skinWarning("window style color %s: %s" % (colorType, e))

			eWindowStyleManager.getInstance().setStyle(id, style)
			_rameFerestre[id] = (rama.get("bpLeft", (0, 0))[0],
				max(rama.get(p, (0, 0))[1] for p in ("bpTopLeft", "bpTop", "bpTopRight")),
				rama.get("bpRight", (0, 0))[0],
				max(rama.get(p, (0, 0))[1] for p in ("bpBottomLeft", "bpBottom", "bpBottomRight")))
			# cu alt skin ales, stilul ferestrelor HDSatelit (culorile listelor, fundalul, titlul, rama) se tine si in
			# STIL_HDS, pentru ecranele noastre (GUISkin.applySkin, puneStilHds); skinul ales il inlocuieste pe id 0
			if dinHds and id == 0 and altSkinActiv():
				STIL_HDS[0] = style
		except Exception as e:
			skinWarning("%s: window style: %s" % (path_prefix, e))

def rezolutiaTemeiHds(final, poate=None):
	"""Ecranul final al interfetei cu tema HD Satelit aleasa: 2560x1440 cand omul a ales 2K si placa l-a primit
	(Components/HdsRezolutieTv.py), altfel `final` (rezolutia din <output>). Cu o tema straina aleasa nu se schimba
	nimic: ea isi spune rezolutia. La refuz alegerea revine singura pe 1080p. Pune si SystemInfo["HdsRezolutie2K"].
	Automată (SK2): 2K numai pe iesirea 2160p si fara skin_user.xml aplicat (adaugirile omului nu se scaleaza)."""
	from Components import HdsRezolutieTv as R
	try:
		if skinPornit == _HdsSkinuri.SKIN_IMAGINE and (final is None or final == bazaHds()):
			# skin_user.xml aplicat peste tema (SKU il scoate cand e scris pentru alta tema)
			user = globals().get("_radacinaSkinUser")
			skinUserAplicat = user is not None and any(r is user for _p, r in dom_skins)
			cerut = R.deCerutLaPornire(True, config, skinUser=skinUserAplicat)
			if cerut:
				primit = (poate or rezolutiaPrimitaDePlaca)(cerut[0], cerut[1])
				if R.dupaRaspunsPlaca(cerut, primit, config, intreaba=poate or rezolutiaPrimitaDePlaca):
					skinNotice("tema HD Satelit la %dx%d (%s)" % (cerut + ("Automată, iesirea 2160p" if R.aleasa(config) == R.RAUTO
						else "2K ales",)))
					final = cerut
		else:
			R.deCerutLaPornire(False, config)
	except Exception as e:
		skinWarning("rezolutia 2K a temei HD Satelit: %s" % e)
	R.actualizeazaSystemInfo(config)
	return final

def loadSkinData(desktop):
	global variantaPornita, _culoriVarianta
	skins = dom_skins[:]
	skins.reverse()
	# rezolutia finala: a ultimului fisier cu <output> (skinul cu prioritatea cea mai mare care o spune); fisierele
	# HDSatelit se scaleaza la ea cand e alta (ScaraEcran, vezi mai sus)
	final = None
	for (p, dom_skin) in skins:
		final = rezolutieOutput(dom_skin) or final
	final = rezolutiaTemeiHds(final)
	# THM0112A: SystemInfo["HdsTemaSimplu"] (randurile din setup.xml cu requires="!HdsTemaSimplu" se ascund in tema Simplu)
	try:
		from Components import HdsTemaTv as _HdsTemaTv
		_HdsTemaTv.actualizeazaSystemInfo(dom_skins)
		if skinPornit == _HdsSkinuri.SKIN_IMAGINE and _mediu.get("HDS_MOD_SIGUR") != "1":
			variantaPornita = _HdsTemaTv.varianta(config)
		else:
			variantaPornita = "standard"
		_culoriVarianta = _HdsTemaTv.culoriVarianta(variantaPornita)
	except Exception as e:
		skinWarning("tema Simplu in SystemInfo: %s" % e)
	scara = None
	if final is not None and final != bazaHds():
		scara = ScaraEcran(bazaHds(), final)
		skinNotice("ecranele HDSatelit (%dx%d) se arata pe %dx%d" % (bazaHds() + final))
	_scaraHds[0] = scara
	for (path, dom_skin) in skins:
		try:
			loadSingleSkinData(desktop, dom_skin, path, scara if esteDinHds(path) else None)
		except Exception as e:
			skinWarning("%s: %s" % (path, e))
			print_exc()
	# tema externa: numele pe care le importa fisierele aduse de teme si de extensiile lor, inainte sa se incarce extensiile
	if dosareSkinStraine:
		_Tema().puneNumeLipsa(globals())
	# fundalul temei Pro: paleta e citita abia acum, iar pozele se citesc la construirea primului ecran; mastile colorate
	# cu alta culoare (paleta schimbata dupa alegerea fundalului, pe receptor sau din web) se refac aici (TDN0112S)
	if _fundalProIncarcat[0]:
		try:
			from Components import HdsFundalPro as _HdsFundalPro
			if _HdsFundalPro.recoloreaza(config.skin.fundal_pro.value):
				skinNotice("fundalul temei Pro: mastile recolorate dupa paleta")
		except Exception as e:
			skinWarning("fundalul temei Pro nu s-a recolorat: %s" % e)
	# rezolutia (skin_fallback_<inaltime>) si dosarele sunt hotarate abia acum: pozele cautate pana aici se cauta din nou
	_uitaCaiPoze()

def _ecraneNumite(radacina, nume, stabil=False):
	from sys import modules
	memorie = modules.get("Tools.HdsCautareTema")
	if memorie is not None:
		return memorie.ecraneNumite(radacina, nume, stabil)
	return radacina.findall("screen")


def lookupScreen(name, style_id, numaiHds=False):
	# ce a scris o tema in domScreens trece inaintea fisierelor (MOH; numai dosarul HDSatelit nu se ia de acolo)
	scris = None if numaiHds else _ecranScris(name, style_id)
	if scris is not None:
		return scris
	for (path, skin) in dom_skins:
		if numaiHds and not esteDinHds(path):
			continue
		# first, find the corresponding screen element
		for x in _ecraneNumite(skin, name, esteDinHds(path)):
			if x.attrib.get('name', '') == name:
				try:
					screen_style_id = int(x.attrib.get('id', '-1'))
				except ValueError:
					screen_style_id = -1
				if screen_style_id == -1 and name.find('ummary') > 0:
					screen_style_id = 1
				if (style_id != 2 and screen_style_id == -1) or screen_style_id == style_id:
					if name in ("InfoBar", "HdsInfoBarBase") and style_id == 0 and esteDinHds(path):
						# All of them for the first bar, one after the other. The merge of 21.12 (FAK1612L, FAB1612L) had left the last two
						# in "elif" branches never reached: no resolution in the Pro footer, and the place of the ECM row did nothing.
						from Components.HdsTemaTv import asezareBara, asezareEcm, rezolutieBaraPro, spatiereBaraPro
						x = asezareBara(x) if name == "HdsInfoBarBase" else asezareEcm(rezolutieBaraPro(x))
						x = spatiereBaraPro(x, parseFont, _)
					elif name in ("SecondInfoBar", "HdsSecondInfoBarFereastra") and style_id == 0 and esteDinHds(path):
						if getattr(getattr(config.usage, "hds_bara_ip_local", None), "value", False):
							from Components.HdsTemaTv import antetCuIp
							x = antetCuIp(x, getFontScalePercent())
					elif name == "HdsCadruListaCanale" and style_id == 0 and esteDinHds(path):
						from Components.HdsTemaTv import cadruListaCanale
						x = cadruListaCanale(x)
					return x, path
	# Panoul propriu completeaza numai o tema activa care nu il furnizeaza.
	if name == "p700_DateMid" and style_id == 0 and not numaiHds:
		for path, _skin in dom_skins:
			if path in dosareSkinStraine:
				return _Tema().panouStandard(name, getDesktop(0).size().width()), path
	return None, None

def lookupScreenTema(name, style_id):
	"""Ca lookupScreen, numai in tema externa"""
	scris = _ecranScris(name, style_id)
	if scris is not None and scris[1] in dosareSkinStraine:
		return scris
	for (p, radacina) in dom_skins:
		if p not in dosareSkinStraine:
			continue
		for x in _ecraneNumite(radacina, name):
			if x.attrib.get('name', '') == name:
				try:
					screen_style_id = int(x.attrib.get('id', '-1'))
				except ValueError:
					screen_style_id = -1
				if screen_style_id == -1 and name.find('ummary') > 0:
					screen_style_id = 1
				if (style_id != 2 and screen_style_id == -1) or screen_style_id == style_id:
					return x, p
	return None, None

def ecranulTemei(screen, names, style_id):
	"""(nume, <screen>, cale) din tema externa pentru un ecran obisnuit al imaginii cu mai multe nume, dintre care pe primul
	il are numai rezerva (ChannelSelection: HdsListaCanale, ChannelSelection; meniul: menu_mainmenu, Menu). Altfel
	HDSatelit/skin.xml, incarcat dupa tema, ar da de fiecare data ecranul nostru. Ecranele Hds* raman ale noastre."""
	if len(names) > 1 and not screen.__class__.__name__.startswith("Hds"):
		for n in names:
			if not n.startswith("Hds"):
				x, p = lookupScreenTema(n, style_id)
				if x is not None:
					return n, x, p
	return None, None, None

def motivRezervaTema(screen, element, style_id, detaliu=None):
	"""De ce nu se poate folosi ecranul temei ((fel, detaliu)), inainte sa se construiasca ceva, sau None. `detaliu` (lista)
	primeste ce nu are tema, pentru raport (HdsTemaExterna.motivEcran)."""
	try:
		return _Tema().motivEcran(screen, element, lambda n: lookupScreen(n, style_id)[0], detaliu=detaliu)
	except Exception as e:
		skinNotice("verificarea ecranului temei: %s" % e)
		return None

# clasele ecranelor care au cazut la deschidere cu ecranul temei: raman pe rezerva pana la repornirea interfetei (mytest.py)
_ecraneFaraTema = set()

def ecranFaraTema(screen):
	_ecraneFaraTema.add(screen.__class__.__name__)

def notaTema(name, cheie, valoare, detaliu=""):
	"""raportTema: ce nu s-a putut din tema pentru ecranul `name`; la rezerva, `detaliu` = ce nu are tema (pentru raport,
	HdsTemaExterna.detaliuRezerva)"""
	e = raportTema.setdefault(name, {"rezerva": None, "lipsa": []})
	if cheie == "rezerva":
		e["rezerva"] = valoare
		if detaliu:
			e["detaliu"] = detaliu
	elif valoare not in e["lipsa"] and len(e["lipsa"]) < 20:
		e["lipsa"].append(valoare)

def panouLipsa(element, style_id, visited = None):
	"""Numele primului <panel name="X"/> din element (sau din panourile lui) pe care niciun skin nu-l are; None daca
	toate se gasesc. Fara avertismente: le da expandPanels."""
	if visited is None:
		visited = set()
	for child in element:
		if child.tag != "panel":
			continue
		panel_name = child.attrib.get("name")
		if not panel_name or panel_name in visited:
			continue
		panel, panel_path = lookupScreen(panel_name, style_id)
		if panel is None:
			return panel_name
		lipsa = panouLipsa(panel, style_id, visited | {panel_name})
		if lipsa:
			return lipsa
	return None

def expandPanels(element, skin_path, style_id, screen_name, visited = None, cadru = None):
	"""children of a screen, with every <panel name="X"/> replaced by the children of screen X
	(recursively). Returns (child, skin path of the file the child comes from). `cadru`: numai la ecranele din tema externa, locul
	in care se aseaza panourile fara nume, cu pozitie si marime."""
	if visited is None:
		visited = set()
	children = [ ]
	for child in element:
		if child.tag != "panel":
			children.append((child, skin_path))
			continue
		panel_name = child.attrib.get("name")
		if not panel_name and cadru is not None:
			children += _Tema().panouFaraNume(child, skin_path, cadru, lambda n: lookupScreen(n, style_id))
			continue
		if panel_name and cadru is not None and child.attrib.get("position") and child.attrib.get("size") and panel_name not in visited:
			# panoul cu nume si cu locul lui (skin-urile straine): copiii ecranului numit se aseaza in originea panoului,
			# urmati de copiii scrisi chiar in <panel>
			panel, panel_path = lookupScreen(panel_name, style_id)
			if panel is None:
				skinWarning("%s: panel %s not found" % (screen_name, panel_name))
				continue
			if panel.get("hdsPanouStandard") == "data":
				panel = _Tema().panouStandard(panel_name, _Tema().cadruEcran(child, cadru[2], cadru[3])[2])
			loc = xml.etree.ElementTree.Element("panel", dict((k, v) for k, v in child.attrib.items() if k != "name"))
			loc.extend(list(panel) + list(child))
			children += _Tema().panouFaraNume(loc, panel_path, cadru, lambda n: lookupScreen(n, style_id))
			continue
		if not panel_name or panel_name in visited:
			skinWarning("%s: panel %s skipped (missing name or used in a loop)" % (screen_name, panel_name))
			continue
		panel = None
		# sub o tema externa, ecranele noastre iau panourile noastre, chiar daca tema are unul cu acelasi nume
		if dosareSkinStraine and esteDinHds(skin_path):
			panel, panel_path = lookupScreen(panel_name, style_id, numaiHds=True)
		if panel is None:
			panel, panel_path = lookupScreen(panel_name, style_id)
		if panel is None:
			skinWarning("%s: panel %s not found" % (screen_name, panel_name))
			continue
		if panel.get("hdsPanouStandard") == "data" and cadru is not None:
			panel = _Tema().panouStandard(panel_name, cadru[2])
		children += expandPanels(panel, panel_path, style_id, screen_name, visited | {panel_name}, cadru)
	if style_id == 0 and element.get("name") == "InfoBar" and esteDinHds(skin_path):
		from Components.HdsTemaTv import adaugaRezolutieBara
		adaugaRezolutieBara(children, skin_path)
	return children

def widgetIsWanted(screen, get_attr):
	# conditional="a,b": the widget is used only when the screen has all these components
	conditional = get_attr('conditional')
	if conditional and [c for c in conditional.split(',') if c.strip() not in screen]:
		return False
	# excludes="a,b" (OE-Alliance): the widget is NOT used when the screen has any of these components; a skin draws one
	# variant with conditional="x" and the other with excludes="x" (Obsidian-FHD, the menu list with and without menuimage)
	excludes = get_attr('excludes')
	if excludes and [c for c in excludes.split(',') if c.strip() and c.strip() in screen]:
		return False
	# objectTypes="name,Class1,Class2": only when that component is one of these classes
	objectTypes = get_attr('objectTypes')
	if objectTypes:
		parts = [ p.strip() for p in objectTypes.split(',') ]
		if len(parts) > 1 and (parts[0] not in screen or screen[parts[0]].__class__.__name__ not in parts[1:]):
			return False
	return True

class additionalWidget:
	pass

# convertoarele imaginii pe care temele externe le folosesc cu tipuri in plus: ecranele din tema primesc clasa cu acelasi nume
# din Components/Converter/HdsConvertoareStraine.py, derivata din cea a imaginii; ecranele imaginii, clasa imaginii neschimbata
# INF6: convertoarele cu reguli de loc in argument ("Pictograma|x,y,l,i=x2,l2"), scalate ca atributul vecini
CONVERTOARE_VECINI = frozenset(("HdsReteaPictograma",))
CONVERTOARE_STRAINE = frozenset(("ServiceInfo", "EventName", "EventTime", "ClockToText", "ServiceName", "ConditionalShowHide", "TemplatedMultiContent", "FrontendInfo",
	"RdsInfo", "MovieInfo", "TunerInfo"))

def convertorStrain(ctype, clasa):
	try:
		from Components.Converter import HdsConvertoareStraine
		return getattr(HdsConvertoareStraine, ctype, None) or clasa
	except Exception as e:
		skinNotice("convertorul %s pentru temele externe: %s" % (ctype, e))
		return clasa

# HDSatelit 0.7.4: listele desenate dintr-un sablon XML (forma standardului OE-Alliance, folosita de temele scrise pentru el:
# NetworkOverview, NetworkMountsOverview, QuickMenu, PlayerSelectorGrid... si de pluginuri ca FileCommander):
#   <widget source="list" render="Listbox" ...><template name="Default" fonts="Regular;24" itemHeight="50">
#     <mode name="default"><text index="Name" position="0,0" size="400,50" font="0" /></mode></template></widget>
# (sau aceleasi <template> intr-un <templates>). Sursa e o lista (Sources/List) cu numele coloanelor in indexNames.
# Convertorul (Components/Converter/XmlMultiContent.py) se leaga aici, fara <convert>; scara temei (resolution=) e a
# ecranului. Sabloanele listei de canale (component="serviceList") nu sunt pentru o sursa: le citeste registrul de mai jos.
def sabloaneXml(widget):
	"""elementul care tine <template>-urile unui widget (<templates> sau widgetul insusi), sau None"""
	sabloane = widget.find("templates")
	if sabloane is None and widget.find("template") is not None:
		sabloane = widget
	if sabloane is None:
		return None
	if all(t.get("component") for t in sabloane.findall("template")):
		return None
	return sabloane

def _numarAtribut(widget, nume, axa):
	"""itemWidth/itemHeight ale widgetului, apoi latimea/inaltimea din size= cand e un numar; 0 altfel"""
	try:
		return int(widget.get(nume) or 0) or int((widget.get("size") or "").split(",")[axa])
	except (ValueError, IndexError):
		return 0

def convertorSablonXml(widget, source, scara = None):
	"""convertorul XmlMultiContent pentru <template> din widget, legat de sursa (acelasi, daca sursa il are deja), sau None"""
	sabloane = sabloaneXml(widget)
	if sabloane is None:
		return None
	# un sablon care nu poate citi nicio coloana din lista (numai coloane cu nume, pe care lista nu le stie: ecranul nostru nu
	# are contractul ecranului pentru care e scris sablonul, de pilda meniul sub o tema care cere NumberText/Text): ramane
	# forma de dinainte, nu randuri goale. Un singur index numar sau un nume cunoscut ajunge ca sablonul sa se foloseasca.
	indexuri = [x.get("index") for x in sabloane.iter() if x.get("index")]
	nume = set(i for i in indexuri if not i.lstrip("+-").isdigit())
	if indexuri and len(nume) == len(set(indexuri)) and not nume & set(getattr(source, "indexNames", None) or {}):
		skinNotice("lista %s: sablonul cere coloanele %s, lista nu le are; ramane desenul de dinainte" % (widget.get("source"), ", ".join(sorted(nume))))
		return None
	from Components.Converter.XmlMultiContent import XmlMultiContent
	for c in source.downstream_elements:
		if isinstance(c, XmlMultiContent) and c.dom is sabloane:
			return c
	c = XmlMultiContent({"dom": sabloane, "scara": scara, "itemWidth": _numarAtribut(widget, "itemWidth", 0),
		"itemHeight": _numarAtribut(widget, "itemHeight", 1),
		"selectionEnabled": (widget.get("selection") or "1").lower() not in ("0", "false", "no", "off")})
	c.connect(source)
	return c

def readSourceWidget(screen, widget, name, skin_path_prefix, scara = None, strain = False):
	get_attr = widget.attrib.get
	wsource = get_attr('source')

	while True: # until we found a non-obsolete source
		# "wsource" might specify a related screen before the dot, for example to reference a
		# parent, global or session-global screen.
		scr = screen
		source_path = wsource.split('.')
		while len(source_path) > 1:
			scr = screen.getRelatedScreen(source_path[0])
			if scr is None:
				raise SkinError("related screen of source '%s' not found" % wsource)
			source_path = source_path[1:]

		source = scr.get(source_path[0])
		if isinstance(source, ObsoleteSource):
			print("[Skin] %s uses obsolete source %s, use %s instead" % (name, wsource, source.new_source))
			wsource = source.new_source
		else:
			break

	if source is None:
		raise SkinError("source '%s' not found" % wsource)
	wrender = get_attr('render')
	if not wrender:
		if strain:
			# A skipped external widget is not a missing theme component.
			skinNotice("%s: no render= for source '%s'" % (name, wsource))
			return
		raise SkinError("no render= for source '%s'" % wsource)

	if not hasattr(source, "connectDownstream") and hasattr(source, "onTextChanged"):
		from Components.Sources.HdsComponentText import HdsComponentText
		key = "_hds_text_source_" + source_path[0]
		adapter = scr.get(key)
		if adapter is None:
			adapter = scr[key] = HdsComponentText(source)
		source = adapter

	# VideoPicture is a passive placeholder. A direct Pig needs decoder
	# events even when the stream starts after the channel list is shown.
	if wrender == "Pig" and wsource == "session.VideoPicture" and widget.find("convert") is None:
		source = scr.get("CurrentService", source)

	converters = widget.findall("convert")
	for converter in converters:
		ctype = converter.get('type')
		if not ctype:
			raise SkinError("convert without type")
		parms = (converter.text or "").strip()
		if scara is not None and ctype in ("TemplatedMultiContent", "HdsLanguageGrid"):
			parms = scara.sablon(parms)
		elif scara is not None and scara.scaleaza and ctype in CONVERTOARE_VECINI:
			parms = scara.vecini(parms)
		converter_class = None
		if strain and ctype == "FhromaExtra":
			propriu = convertorStrain(ctype, None)
			if propriu is not None and propriu.mod(parms) is not None:
				converter_class = propriu
		if converter_class is None:
			converter_class = my_import('.'.join(("Components", "Converter", ctype))).__dict__.get(ctype)
		if converter_class is None:
			raise SkinError("converter %s not found" % ctype)
		if strain and ctype in CONVERTOARE_STRAINE:
			converter_class = convertorStrain(ctype, converter_class)

		c = None
		# Ultima legatura potrivita era cea pastrata de bucla completa.
		# Cautarea din coada se opreste la ea, fara sa verifice toti vecinii.
		for i in reversed(source.downstream_elements):
			if isinstance(i, converter_class) and i.converter_arguments == parms:
				c = i
				break
		if c is None:
			c = converter_class(parms)
			c.connect(source)
		source = c

	# Translate the final description, preserving the theme's choice of text.
	# Inspect the event property on the class to avoid a service lookup here.
	if strain and converters and parms.lower() in ("description", "shortdescription", "extendeddescription", "fulldescription"):
		if ctype.lower().endswith("epg") or hasattr(type(getattr(source, "source", None)), "event"):
			from Components.Converter.EventName import ThemeEventDescription
			source = ThemeEventDescription.attach(source, parms)

	module = "Components.Renderer." + wrender
	try:
		renderer_class = my_import(module).__dict__.get(wrender)
	except ModuleNotFoundError as error:
		# A packaged list skin can outlive its custom renderer. Keep the existing
		# converter, template and selection chain. Never hide a missing dependency.
		if error.name != module or not wrender.lower().endswith("listbox"):
			raise
		from Components.Converter.TemplatedMultiContent import TemplatedMultiContent
		if not isinstance(source, TemplatedMultiContent) or source.content is None:
			raise
		from Components.Renderer.Listbox import Listbox
		renderer_class = Listbox
		skinNotice("%s/%s: missing %s, using Components.Renderer.Listbox" % (name, wsource, module))
	if renderer_class is None:
		raise SkinError("renderer %s not found" % wrender)
	# lista desenata dintr-un sablon XML (<template> sau <templates> in widget; vezi convertorSablonXml)
	if wrender == "Listbox" and not hasattr(source, "content"):
		c = convertorSablonXml(widget, source, scara)
		if c is not None:
			source = c
	# tema externa: o lista desenata fara convertor (o lista de texte) trece prin StringList, cum cere randatorul imaginii; o bara legata direct
	# de o emisiune arata cat a trecut din ea
	if strain and wrender == "Listbox" and not hasattr(source, "content"):
		from Components.Converter.StringList import StringList
		c = StringList("")
		c.connect(source)
		source = c
	elif strain and wrender == "Progress" and not hasattr(source, "range") and hasattr(source, "event"):
		c = convertorStrain("EventTime", None)("Progress")
		c.connect(source)
		source = c

	renderer = renderer_class() # instantiate renderer
	if wrender == "Canvas" and (esteDinHds(skin_path_prefix) or (not skin_path_prefix and modulImagine(screen.__class__.__module__))):
		# Empty canvases must not erase the OSD before the first drawing arrives.
		renderer.hdsCanvas = True
	renderer.connect(source) # connect to source
	attributes = renderer.skinAttributes = [ ]
	collectAttributes(attributes, widget, skin_path_prefix, ignore=('render', 'source', 'conditional', 'excludes', 'objectTypes'))
	if scara is not None:
		renderer.skinAttributes = scara.atribute(attributes)
	screen.renderer.append(renderer)

def _xmlEcranIncorporat(text, style_id):
	"""Cel mult 32 XML-uri statice, de pana la 32768 caractere si 512 noduri.
	Arborele retinut nu iese din cache: fiecare ecran primeste o copie profunda.
	Panourile, scara si toate obiectele ecranului se construiesc apoi ca inainte.
	"""
	if not isinstance(text, (str, bytes)) or len(text) > 32768:
		return xml.etree.ElementTree.fromstring(text)
	from copy import deepcopy
	memorie = getattr(_uitaCaiPoze, '_xmlEcrane', None)
	if memorie is None:
		memorie = _uitaCaiPoze._xmlEcrane = {}
	cheie = (text, style_id, config.skin.primary_skin.value, skinPornit)
	radacina = memorie.get(cheie)
	if radacina is None:
		radacina = xml.etree.ElementTree.fromstring(text)
		for i, _nod in enumerate(radacina.iter()):
			if i >= 512:
				return radacina
		if len(memorie) >= 32:
			memorie.pop(next(iter(memorie)))
		memorie[cheie] = radacina
	return deepcopy(radacina)
def _surseEpgHds(screen, desktop, element, cale):
	"""Numai selectorul de surse cunoscut, sub tema imaginii, pe iesirea TV."""
	if (screen.__class__.__module__ != "Plugins.Extensions.EPGImport.plugin" or
		screen.__class__.__name__ != "EPGImportSources" or
		desktop.getStyleID() != 0 or altSkinActiv() or
		(element is not None and not esteDinHds(cale)) or
		not all(n in screen for n in ("list", "key_red", "key_green", "key_yellow", "key_blue"))):
		return None
	if screen["list"].__class__.__module__ != "Plugins.Extensions.EPGImport.ExpandableSelectionList":
		return None
	# Grila proprie; readSkin o trece o singura data prin ScaraEcran.
	rad = xml.etree.ElementTree.fromstring('''<screen position="center,center" size="1728,900" resolution="1920,1080" flags="wfNoBorder" backgroundColor="#10172a">
		<widget source="Title" render="Label" position="32,16" size="1664,160" font="Regular;38" foregroundColor="#ffffff" transparent="1" valign="center" wrap="1" />
		<widget name="list" position="32,184" size="1664,552" scrollbarMode="showOnDemand" foregroundColor="#ffffff" backgroundColor="#10172a" foregroundColorSelected="#ffffff" backgroundColorSelected="#344fa0" />
	</screen>''')
	for i, (nume, culoare) in enumerate((("key_red", "#f05b64"), ("key_green", "#50ca8a"),
		("key_yellow", "#f6cf55"), ("key_blue", "#61a9ff"))):
		# Marcajul urmeaza textul sursei: Import dispare cand pluginul nu are surse.
		marcaj = xml.etree.ElementTree.SubElement(rad, "widget", source=nume, render="Label",
			position="%d,786" % (32 + i * 416), size="12,48", font="Regular;1",
			backgroundColor=culoare, foregroundColor=culoare)
		xml.etree.ElementTree.SubElement(marcaj, "convert", type="ConditionalShowHide")
		xml.etree.ElementTree.SubElement(rad, "widget", source=nume, render="Label",
			position="%d,762" % (64 + i * 416), size="364,100", font="Regular;28",
			foregroundColor="#ffffff", transparent="1", valign="center", wrap="1")
	if not getattr(screen, "_hdsSurseEpg", False):
		screen._hdsSurseEpg = True
		screen.onLayoutFinish.append(lambda: _aseazaSurseEpgHds(screen, desktop))
	return rad


def _aseazaSurseEpgHds(screen, desktop):
	"""Asezarea randurilor deja produse de plugin; datele si actiunile raman ale lui."""
	lista = screen["list"]
	inst = lista.instance
	if inst is None:
		return
	s = desktop.size()
	factor = ((s.width(), 1920), (s.height(), 1080))
	font = parseFont("Regular;30", factor)
	inaltime = max(1, _hds_scaleaza(54 * s.height() // 1080))
	latime = inst.size().width()
	pas = max(1, 48 * s.width() // 1920)
	lista.l.setFont(0, font)
	lista.l.setItemHeight(inaltime)
	inst.resize(eSize(latime, max(inaltime, inst.size().height() // inaltime * inaltime)))
	lista._hdsCadruSurse = (latime, pas, inaltime)
	# Pastram chiar obiectele categorie din tree: expandarea schimba aceleasi liste.
	# Interceptia este numai pe aceasta instanta, inclusiv dupa OK/actualizarea surselor.
	if not hasattr(lista, "_hdsAseazaSurse"):
		original = lista.setList
		def aseaza(randuri):
			latime, pas, inaltime = lista._hdsCadruSurse
			for rand in randuri:
				categorie = hasattr(rand[0][2], "append")
				x = pas if categorie else 2 * pas
				rand[1] = rand[1][:1] + (x, 0, max(1, latime - x - pas // 2), inaltime) + rand[1][5:]
				if len(rand) > 2:
					latura = min(pas * 3 // 4, inaltime - 4)
					rand[2] = rand[2][:1] + (0 if categorie else pas, (inaltime - latura) // 2,
						latura, latura) + rand[2][5:]
			original(randuri)
		lista._hdsAseazaSurse = aseaza
		lista.setList = aseaza
	lista.setList(lista.list)


def readSkin(screen, skin, names, desktop):
	for _pas in _citesteTemaInEtape(screen, skin, names, desktop):
		pass


def _citesteTemaInEtape(screen, skin, names, desktop):
	if not isinstance(names, list):
		names = [names]

	name = "<embedded-in-'%s'>" % screen.__class__.__name__

	style_id = desktop.getStyleID()

	# try all skins, first existing one have priority
	myscreen, path = None, None
	# FUR: un ecran al imaginii care e alt ecran decat cel cu acelasi nume din OE-Alliance (SwapManager: lista discurilor, nu
	# etichetele lab1..lab4) isi ia ecranul lui sub orice tema straina (hdsEcranPropriu = True pe clasa), fara rezerva si fara
	# mesaj catre om: ecranul temei, facut pentru celalalt, nu are ce ii trebuie
	if dosareSkinStraine and getattr(screen, "hdsEcranPropriu", False):
		for n in names:
			myscreen, path = lookupScreen(n, style_id, numaiHds=True)
			if myscreen is not None:
				name = n
				break
		if myscreen is None:
			# fara ecran HDSatelit: cel scris in codul ecranului, nu al temei
			path = None
	elif dosareSkinStraine and not screen.__class__.__name__ in _ecraneFaraTema:
		# tema externa: un nume pe care il are tema trece inaintea unuia pe care il are numai rezerva
		n, myscreen, path = ecranulTemei(screen, names, style_id)
		if myscreen is not None:
			name = n
	if myscreen is None and not (dosareSkinStraine and getattr(screen, "hdsEcranPropriu", False)):
		for n in names:
			myscreen, path = lookupScreen(n, style_id)
			if myscreen is not None:
				# use this name for debug output
				name = n
				break

	# HDSatelit, numai temele externe: un ecran al temei care cere un panou pe care tema nu-l are ramane fara elementele
	# panoului (o tema reala: menu_mainmenu -> panel menulist: meniul fara lista, iar OK cadea in Sources/List). Atunci
	# se ia ecranul HDSatelit pentru unul din nume (Menu), daca il avem; altfel ramane al temei, ca pana acum.
	if myscreen is not None and path is not None and not esteDinHds(path):
		if path in dosareSkinStraine:
			# si cand lipseste lista ecranului sau cea mai mare parte din componente; se hotaraste inainte sa se construiasca
			# ceva, deci nu e nimic de desfacut. Ecranul care a cazut o data cu tema ramane pe rezerva (mytest.py).
			detaliu = []
			motiv = ("cadere", "") if screen.__class__.__name__ in _ecraneFaraTema else motivRezervaTema(screen, myscreen, style_id, detaliu)
			if motiv:
				gasit = False
				for n in names:
					alNostru, caleNoastra = lookupScreen(n, style_id, numaiHds=True)
					if alNostru is not None:
						skinWarning("%s: panel %s not found, HDSatelit screen %s used" % (name, motiv[1], n) if motiv[0] == "panou" else
							"%s: %s %s, HDSatelit screen %s used" % (name, motiv[0], motiv[1], n))
						myscreen, path = alNostru, caleNoastra
						gasit = True
						break
				if not gasit and (getattr(screen, "parsedSkin", None) is not None or getattr(screen, "skin", None)):
					# fara ecran al nostru: cel scris in codul ecranului
					skinWarning("%s: %s %s, screen written in the code used" % (name, motiv[0], motiv[1]))
					myscreen, path = None, None
					gasit = True
				if gasit:
					notaTema(name, "rezerva", motiv, "; ".join(detaliu))
					_Tema().rezervaFolosita(_HdsSkinuri.numeDinValoare(skinPornit) or skinPornit, name, motiv)
		else:
			lipsa = panouLipsa(myscreen, style_id)
			if lipsa:
				for n in names:
					alNostru, caleNoastra = lookupScreen(n, style_id, numaiHds=True)
					if alNostru is not None:
						skinWarning("%s: panel %s not found, HDSatelit screen %s used" % (name, lipsa, n))
						myscreen, path, name = alNostru, caleNoastra, n
						break

	adaptat = _surseEpgHds(screen, desktop, myscreen, path)
	if adaptat is not None:
		myscreen, path = adaptat, None

	# otherwise try embedded skin
	if myscreen is None:
		myscreen = getattr(screen, "parsedSkin", None)

	# try uncompiled embedded skin
	if myscreen is None and getattr(screen, "skin", None):
		skin_tuple = screen.skin
		if not isinstance(skin_tuple, tuple):
			skin_tuple = (skin_tuple,)
		for sskin in skin_tuple:
			try:
				parsedSkin = _xmlEcranIncorporat(sskin, style_id)
			except Exception as e:
				skinWarning("%s: embedded skin is not valid XML (%s)" % (name, e))
				continue
			try:
				screen_style_id = int(parsedSkin.attrib.get('id', '-1'))
			except ValueError:
				screen_style_id = -1
			if (style_id != 2 and screen_style_id == -1) or screen_style_id == style_id:
				myscreen = screen.parsedSkin = parsedSkin
				break

	if myscreen is None:
		print("[Skin] no skin for", names)
		myscreen = screen.parsedSkin = xml.etree.ElementTree.fromstring("<screen></screen>")

	screen.skinAttributes = [ ]

	skin_path_prefix = getattr(screen, "skin_path", path)

	# ecranele scrise pentru alta rezolutie (si culorile, fonturile noastre sub alt skin): ScaraEcran, vezi mai sus
	scara = scaraEcran(myscreen, path, desktop, screen.__class__.__module__ if path is None else None)
	if screen.__class__.__module__ == "Plugins.Extensions.IPTVPlayer.components.iptvplayerwidget" and style_id == 0:
		from Components.HdsAdaptariPluginuri import cadruE2iPlayer
		myscreen = cadruE2iPlayer(myscreen)
	fereastra = fereastraPlugin(myscreen, path, desktop, screen.__class__.__module__)
	if fereastra is not None:
		scara = fereastra[0]
	scari = {path: scara}
	# scara ecranului, pentru sabloanele listei de canale (Components/HdsServiceListSablon: aceeasi grila de proiectare)
	screen.hdsScara = scara
	# ecranul nostru sub alt skin ales: si stilul ferestrei HDSatelit (GUISkin.applySkin -> puneStilHds)
	screen.stilHds = scara is not None and scara.fonturi is not None
	strain = path in dosareSkinStraine
	# ecranul unui plugin instalat din alta parte, cu skinul scris in cod: modulul Plugins.* (fara extensiile Hds*) sau o clasa
	# compilata cu Cython, ale carei metode sunt functii Cython; modulul ei poarta numele din compilare ("plugin" la AIFury /
	# FuryEPG, TODO 16.11 FUR), deci inainte nu primea listele de setari completate din stilul ferestrei si tipurile
	# OE-Alliance ale convertoarelor, ca celelalte pluginuri straine. Ecranele imaginii nu sunt niciodata Cython.
	modulEcran = screen.__class__.__module__ or ""
	pluginStrain = path is None and not modulImagine(modulEcran) and (modulEcran.startswith("Plugins.") or any(
		type(v).__name__ in ("cython_function_or_method", "fused_cython_function", "cyfunction")
		for v in vars(screen.__class__).values()))
	# This player anchors its panel to the desktop after layout. It reads and moves
	# pixmaps in screen pixels, like its labels and sliders. XML is still scaled once.
	grilaPixmap = pluginStrain and not (modulEcran == "Plugins.Extensions.IPTVPlayer.components.iptvextmovieplayer"
		and getattr(screen, "skinUsesRefCanvas", False))
	if dosareSkinStraine:
		screen.hdsSursaTema = path

	def scaraCopil(widget_path):
		# un panou din alt fisier se scaleaza dupa fisierul lui
		if widget_path not in scari:
			scari[widget_path] = scaraEcran(None, widget_path, desktop)
		return scari[widget_path]

	if strain:
		s = desktop.size()
		children = expandPanels(myscreen, path, style_id, name, None, _Tema().cadruEcran(myscreen, s.width(), s.height()))
	else:
		# ecranele pluginurilor cu <panel> fara nume sau cu locul lui (position/size): copiii se aseaza in originea
		# panoului, ca in ghidul skin-urilor straine (inainte se pierdeau: "panel None skipped"). Ecranele imaginii nu au.
		children = expandPanels(myscreen, path, style_id, name, None, cadruPanouri(myscreen, desktop))
		if name == "InfoBar" and style_id == 0 and esteDinHds(path):
			from Components.HdsTemaTv import reteaJosBara
			children = reteaJosBara(children)
		if name in ("InfoBar", "InfoBarLite") and style_id == 0 and esteDinHds(path) and all(esteDinHds(p) for _, p in children):
			from Components.HdsTemaTv import insigneSubFta
			children = insigneSubFta(children)

	if name == "InfoBar" and style_id == 0:
		from Components.HdsTemaTv import cadruBara, geometrieBara
		from Components.SystemInfo import SystemInfo
		original = myscreen
		fixed = strain or cadruBara(original) is None
		if screen.__class__.__name__ == "InfoBar":
			SystemInfo["HdsBaraFixa"] = fixed
		if not fixed:
			myscreen, children = geometrieBara(original, children)
		screen.hdsBaraReglata = myscreen is not original
		# A live rebuild replaces the window and all renderer references.
		screen.hdsPozitieBara = screen._hdsPiconVecini = screen._hdsPictogramaVecini = None
	if not strain and name in ("InfoBar", "InfoBarLite") and style_id == 0 and esteDinHds(path) and all(esteDinHds(p) for _, p in children):
		from Components.HdsTemaTv import ipBara
		children = ipBara(children)

	if getattr(screen, "_hdsPregatesteResurse", False):
		from Tools.HdsResurseTema import pregateste
		noduri = [(myscreen, skin_path_prefix)] + [(w, getattr(screen, "skin_path", p)) for w, p in children]
		yield from pregateste(screen, noduri, {"pixmap", "backgroundPixmap", "selectionPixmap"} | set(POZE_BARA) | set(POZE_PISTA))

	collectAttributes(screen.skinAttributes, myscreen, skin_path_prefix, ignore=("name", "resolution"))
	# The editor already has a dedicated video widget. Keep its surrounding controls
	# backed even on installed themes that still declare a transparent window.
	if myscreen.get("name") == "CutListEditor" and esteDinHds(skin_path_prefix):
		screen.skinAttributes = [(a, "hdsPanelSolid" if a == "backgroundColor" and v == "transparent" else v)
			for a, v in screen.skinAttributes]
	if scara is not None:
		screen.skinAttributes = scara.atribute(screen.skinAttributes)
		if scara.scaleaza and name not in _ecraneScalate:
			_ecraneScalate.add(name)
			skinNotice("%s: %dx%d -> %dx%d" % ((name,) + scara.baza + scara.ecran))
	if fereastra is not None:
		screen.skinAttributes = [(a, fereastra[1] if a == "position" else v) for a, v in screen.skinAttributes]
		if not any(a == "position" for a, _v in screen.skinAttributes):
			screen.skinAttributes.append(("position", fereastra[1]))

	screen.additionalWidgets = [ ]
	screen.renderer = [ ]


	if strain:
		children = _Tema().potrivesteListe(screen, children, myscreen)
	if strain or hasattr(screen, "_hdsCampuriMeteo"):
		_Tema().pregatesteDateTema(screen, children if strain else [])
	fabrica_tema = getattr(screen, "hdsPregatesteComponenteTema", None)
	if fabrica_tema is not None:
		fabrica_tema({w.get("name") for w, _p in children if w.tag == "widget" and w.get("name")} if strain else set())

	# now walk all widgets: 1:1-mapped widgets (name=) or source->renderer widgets (source=)
	for (widget, widget_path) in children:
		yield "citire-widget"
		if widget.tag != "widget":
			continue
		get_attr = widget.attrib.get
		wname = get_attr('name')
		wsource = get_attr('source')
		prefix = getattr(screen, "skin_path", widget_path)
		try:
			if not widgetIsWanted(screen, get_attr):
				continue
			sc = scaraCopil(widget_path)
			if wname:
				if wname not in screen:
					raise SkinError("component '%s' not found" % wname)
				attributes = screen[wname].skinAttributes = [ ]
				collectAttributes(attributes, widget, prefix, ignore=('name', 'conditional', 'excludes', 'objectTypes'))
				# Other plugins move pixmaps in the widget's XML grid.
				if getattr(screen[wname], "GUI_WIDGET", None) is ePixmap:
					screen[wname].hdsScaraPixmap = sc if grilaPixmap and sc is not None and sc.scaleaza else None
					screen[wname].hdsMarimePixmap = widget.get("size")
					# alphatest=off disables background painting even before a picture exists.
					# Keep the parent visible until setPixmap checks the actual image size.
					if (esteDinHds(prefix) or (not prefix and modulImagine(modulEcran))) and not get_attr("pixmap") and get_attr("alphatest") in ("off", "0"):
						attributes.append(("transparent", "1"))
				# FUR: lista de setari din ecranul temei sau al unui plugin (sub o tema straina) ia ce nu are din stilul
				# ferestrei, ca in OE-Alliance: fonturile din <configList> si randul centrat pe verticala
				completare = []
				if strain or pluginStrain:
					completare = completareListaSetari(screen[wname], style_id, set(a for a, v in attributes))
				if sc is not None:
					if wname == "config":
						# lista de setari (eListboxPythonConfigContent) scrie cu "Regular;20" si "Regular;16" cand skinul
						# nu da font si secondfont (nici din stilul ferestrei): numele si marimile acelea trec si ele prin scara
						puse = set(a for a, v in attributes)
						date = set(a for a, v in completare)
						for a, v, grup in (("font", "Regular;20", "font"), ("secondfont", "Regular;16", "valueFont")):
							if not puse.intersection(_ECHIVALENTE_FONT[grup]) and grup not in date:
								attributes.append((a, v))
					# fonturile stilului sunt in coordonatele ecranului: dupa scara, nu prin ea
					screen[wname].skinAttributes = sc.atribute(attributes) + completare
				else:
					attributes.extend(completare)
			elif wsource and strain and wsource in screen and hasattr(screen[wsource], "GUIcreate") and not hasattr(screen[wsource], "connectDownstream") and not hasattr(screen[wsource], "onTextChanged"):
				# tema externa: source= pentru ce la noi e un element al ecranului (o tasta Button in loc de StaticText): atributele merg la el
				attributes = screen[wsource].skinAttributes = [ ]
				collectAttributes(attributes, widget, prefix, ignore=('source', 'render', 'conditional', 'excludes', 'objectTypes'))
			elif wsource:
				# tipurile OE-Alliance in plus ale convertoarelor (ServiceInfo IsHD, EventName Genre...) si pentru pluginurile
				# straine cu skin in cod sub tema HD Satelit, nu numai sub tema externa (propunerea lui OEA3)
				readSourceWidget(screen, widget, name, prefix, sc, strain or pluginStrain)
			elif get_attr('addon'):
				# addon-urile de tema OE-Alliance (Components/Addons: Pager, ScreenHeader...; lotul TOT): vezi widgetAddon()
				widgetAddon(screen, widget, name, prefix, sc)
			else:
				raise SkinError("widget has no name and no source")
		except Exception as e:
			skinWarning("%s/%s: %s" % (name, wname or wsource, e))
			if strain:
				from Components.HdsContextComponente import dinWidget
				context = "; ".join(dinWidget(widget))
				notaTema(name, "lipsa", ((context + ": ") if context else "") + str(e)[:120])

	# now walk additional objects
	for (widget, widget_path) in children:
		yield "citire-decor"
		w_tag = widget.tag
		if w_tag == "widget":
			continue
		try:
			if not widgetIsWanted(screen, widget.attrib.get):
				continue
			if w_tag == "applet":
				codeText = (widget.text or "").strip()
				widgetType = widget.attrib.get('type')
				code = compile(codeText, "skin applet", "exec")
				if widgetType == "onLayoutFinish":
					screen.onLayoutFinish.append(code)
				else:
					raise SkinError("applet type '%s' unknown" % widgetType)
				continue

			w = additionalWidget()
			if w_tag == "eLabel":
				w.widget = eLabel
			elif w_tag == "ePixmap":
				w.widget = ePixmap
			elif w_tag in ("eRectangle", "rectangle"):
				# skin-urile straine: un dreptunghi plin (culoare, degrade, colturi rotunjite); la noi o eticheta fara text
				w.widget = getattr(modules.get("enigma"), "eRectangle", eLabel)
			else:
				raise SkinError("unsupported element <%s>" % w_tag)

			w.skinAttributes = [ ]
			collectAttributes(w.skinAttributes, widget, getattr(screen, "skin_path", widget_path),
				ignore=('name', 'conditional', 'excludes', 'objectTypes'))
			sc = scaraCopil(widget_path)
			if sc is not None:
				w.skinAttributes = sc.atribute(w.skinAttributes)
			screen.additionalWidgets.append(w)
		except Exception as e:
			skinWarning("%s/<%s>: %s" % (name, w_tag, e))

	if strain or areRelative(screen):
		# tema externa aleasa, sau ecranul unui plugin scris pentru imaginile din care vin pluginurile straine
		# (position="fill", "e-10,c-50", "50%,10", "left"/"top" cu size="*,40"...): numerele, fata de ecran
		metriciFont(screen, name)
		rezolvaEcranTema(screen, desktop, name)
	centreazaElemente(screen, desktop, name)

def _guiInEtape(self, desktop):
	"""Construieste obiectele pe GUI, cate unul, apoi ruleaza asezarea o singura data."""
	from Components.GUIComponent import GUIComponent
	from Components import GUISkin as modulGui
	initial = self.__dict__.get("createGUIScreen")
	self.createGUIScreen = lambda *a, **k: None
	try:
		self.setDesktop(desktop)
		self.applySkin()
	finally:
		if initial is None:
			del self.createGUIScreen
		else:
			self.createGUIScreen = initial
	yield "fereastra"
	vazute = set()
	for val in self.renderer:
		if isinstance(val, GUIComponent) and id(val) not in vazute:
			vazute.add(id(val))
			try:
				val.GUIcreate(self.instance)
				val.applySkin(desktop, self)
			except Exception as eroare:
				if not self._elementTema(val, eroare):
					raise
			yield type(val).__name__
	for val in self.values():
		if isinstance(val, GUIComponent) and id(val) not in vazute:
			vazute.add(id(val))
			val.GUIcreate(self.instance)
			val.applySkin(desktop, self)
			yield type(val).__name__
	for widget in self.additionalWidgets:
		widget.instance = widget.widget(self.instance)
		applyAllAttributes(widget.instance, desktop, widget.skinAttributes, self.scale)
		yield "decor"
	# Aceleasi completari ale GUISkin, dupa toate obiectele, inclusiv appleturile.
	from Components.HdsPictogramaBare import aseaza
	from Components.HdsPiconBare import aseaza as aseazaSigla
	from Components.HdsMarireText import potrivesteInaltimile, potrivesteEticheteleFixe
	from Components.HdsRepornireModul import instaleaza
	for functie in (aseaza, aseazaSigla, potrivesteInaltimile, potrivesteEticheteleFixe, instaleaza):
		try:
			functie(self)
		except Exception:
			from traceback import print_exc
			print_exc()
		yield functie.__name__
	for functie in self.onLayoutFinish:
		try:
			if type(functie) is type(self.close):
				functie()
			else:
				modulGui._execApplet(functie, vars(modulGui), dict(self=self, parent=self.instance, desktop=desktop, updateonly=False))
		except Exception:
			from traceback import print_exc
			print_exc()
		yield "asezare"
	self.hide()


def pregatesteEcranInEtape(screen, desktop, gata, esec, fundal=None):
	"""Build a hidden screen on the GUI thread. Background work yields after
	one step and respects the post-key quiet period. A requested screen may
	opt into short batches. Individual native calls cannot be interrupted.
	"""
	from time import monotonic
	from enigma import eTimer
	from Tools.HdsCautareTema import peEtape
	from Tools.HdsResurseTema import peEtape as cuResurse
	def lucrare():
		yield from _citesteTemaInEtape(screen, None, screen.skinName, desktop)
		yield from _guiInEtape(screen, desktop)
	iteratie = peEtape(cuResurse(screen, lucrare()))
	ceas = eTimer()
	stare = {"ceas": ceas, "iteratie": iteratie, "gata": False, "max_ms": 0.0, "ticuri": 0, "pas_max": ""}
	def anuleaza():
		ceas.stop()
		if not stare["gata"]:
			stare["gata"] = True
			iteratie.close()
		return screen
	stare["anuleaza"] = anuleaza
	def tic():
		if stare["gata"]:
			return
		from Tools.HdsRaspunsTaste import cedeaza_interfata
		inFundal = bool(fundal is not None and fundal())
		if cedeaza_interfata(ceas, fundal=inFundal):
			return
		inceput = monotonic()
		terminat = False
		try:
			grupeaza = not inFundal and stare.get("grupeazaLaCerere", False)
			for _i in range(32 if grupeaza else 1):
				try:
					pas = next(iteratie)
				except StopIteration:
					terminat = True
					break
				# Never wait or spin for the resource worker in a GUI callback.
				if grupeaza and (pas == "resurse-asteptare" or monotonic() - inceput >= .002):
					break
		except Exception as eroare:
			iteratie.close()
			stare["gata"] = True
			esec(screen, eroare)
			return
		durata = (monotonic() - inceput) * 1000
		if durata > stare["max_ms"]:
			stare["max_ms"], stare["pas_max"] = durata, pas if not terminat else "final"
		stare["ticuri"] += 1
		if terminat:
			stare["gata"] = True
			print("[HdsTemaFelii] ecran=%s ticuri=%d max_ms=%.1f pas=%s" % (type(screen).__name__, stare["ticuri"], stare["max_ms"], stare["pas_max"]))
			gata(screen)
		else:
			ceas.start(1, True)
	def termina():
		"""VDU1412A 18:25: omul a cerut ecranul (MENU, OK) inainte ca feliile sa se termine: restul pasilor merg pe loc,
		fara cedare, ca pe a35 (unde ecranul se construia sincron), in loc de un cadru gol umplut tic cu tic.
		Asteptarea resurselor citite pe alt fir nu se invarte in gol. Fara plafon: pe .133 incarcat (19:00) un plafon de
		10 s arunca pasii facuti si oprea pregatirea, iar meniul direct mai lua 12 s (22 s in loc de ~12 s); terminarea nu
		poate fi mai lunga decat construirea de la capat. True = gata(screen) chemat; False = esec (exceptie)."""
		if stare["gata"]:
			return False
		ceas.stop()
		inceput = monotonic()
		pasi = 0
		try:
			for pas in iteratie:
				pasi += 1
				if pas == "resurse-asteptare":
					cerere = getattr(screen, "_hdsCerereResurse", None)
					gata_ev = getattr(cerere, "gata", None)
					if gata_ev is not None:
						gata_ev.wait(0.05)
		except Exception as eroare:
			iteratie.close()
			stare["gata"] = True
			stare["termina_ms"] = (monotonic() - inceput) * 1000
			esec(screen, eroare)
			return False
		stare["gata"] = True
		stare["termina_ms"] = (monotonic() - inceput) * 1000
		stare["termina_pasi"] = pasi
		print("[HdsTemaFelii] ecran=%s termina pe tasta: ticuri=%d pasi_ramasi=%d ms=%.0f" % (type(screen).__name__, stare["ticuri"], pasi, stare["termina_ms"]))
		gata(screen)
		return True
	stare["termina"] = termina
	ceas.callback.append(tic)
	ceas.start(1, True)
	return stare


def cadruPanouri(element, desktop):
	"""locul copiilor (0, 0, latime, inaltime) cand ecranul are un <panel> fara nume sau cu position/size; altfel None.
	Latimea si inaltimea sunt in grila ecranului (resolution=, daca o are; altfel ecranul televizorului)."""
	if not any(c.tag == "panel" and (not c.attrib.get("name") or c.attrib.get("position") or c.attrib.get("size")) for c in element):
		return None
	s = desktop.size()
	grila = rezolutieAtribut(element.attrib.get("resolution")) or (s.width(), s.height())
	return _Tema().cadruEcran(element, grila[0], grila[1])

_RX_WH = re.compile(r'(?<![A-Za-z_])(\d*)\s*\*?\s*([wh])(?![A-Za-z_])')

def _cuMetrici(v, alias):
	"""'10w,2h' (skin-urile straine): w = latimea unui caracter, h = inaltimea randului aliasului de font (implicit Body),
	ca numere; fara w/h, valoarea cum e"""
	if not isinstance(v, str) or not _RX_WH.search(v):
		return v
	nume = alias if alias in fonts else "Body"
	if nume not in fonts:
		return v
	marimi = {"w": latimiFont.get(nume, 0), "h": fonts[nume][2]}
	return _RX_WH.sub(lambda m: "(%s*%d)" % (m.group(1) or "1", marimi[m.group(2)]), v)

def metriciFont(screen, name):
	"""w si h din position/size (cu fontul elementului, cand e un alias), inainte de rezolvarea pozitiilor relative"""
	try:
		for x in [screen] + list(screen.renderer) + list(screen.additionalWidgets) + list(screen.values()):
			atribute = getattr(x, "skinAttributes", None)
			if not atribute or not any(a in ("position", "size") and isinstance(v, str) and _RX_WH.search(v) for a, v in atribute):
				continue
			alias = dict(atribute).get("font")
			rez = []
			for a, v in atribute:
				if a in ("position", "size") and isinstance(v, str):
					parti = [_cuMetrici(p, alias) for p in v.split(",")]
					parti = [str(_Tema().calculeaza(p) if _Tema().calculeaza(p) is not None else p) for p in parti]
					v = ",".join(parti)
				rez.append((a, v))
			x.skinAttributes = rez
	except Exception as e:
		skinWarning("%s: w/h in pozitii: %s" % (name, e))

def _valoareRelativa(v):
	"""True pentru o pozitie/marime care nu e facuta numai din numere si "center" (fill, e, c, %, *, f, left...)"""
	return isinstance(v, str) and v.replace("center", "").strip(" ,0123456789-") != ""

def areRelative(screen):
	"""True cand ecranul sau un element al lui are pozitii/marimi relative; ecranele imaginii nu au (numai numere si
	"center"), deci la ele nu se schimba nimic si nu se incarca nimic in plus."""
	for x in [screen] + list(screen.renderer) + list(screen.additionalWidgets) + list(screen.values()):
		for a, v in getattr(x, "skinAttributes", None) or ():
			if a in ("position", "size") and _valoareRelativa(v):
				return True
	return False

def centreazaElemente(screen, desktop, name):
	"""Pozitia "center" a unui element (widget, ePixmap, eLabel) e fata de ecranul lui: (marimea ecranului - marimea
	elementului) // 2, cel putin 0, cum il asteapta temele si pluginurile facute pentru alte imagini (acolo position si
	size se citesc impreuna, fata de ecran); parsePosition ar centra fata de televizor. Se scrie ca numar, dupa scara si dupa
	pozitiile relative ale temei. Un element fara marime numerica ramane cum e. Elementele imaginii nu folosesc "center",
	deci la ele nu se schimba nimic."""
	try:
		s = desktop.size()
		parinte = rezolutieAtribut(dict(screen.skinAttributes).get("size")) or (s.width(), s.height())
		for x in list(screen.renderer) + list(screen.additionalWidgets) + list(screen.values()):
			atribute = getattr(x, "skinAttributes", None)
			if not atribute or not any(a == "position" and "center" in str(v) for a, v in atribute):
				continue
			marime = rezolutieAtribut(dict(atribute).get("size"))
			if marime is None:
				continue
			def centrat(v):
				parti = v.split(",")
				if len(parti) != 2:
					return v
				# "center" si "center+N"/"center-N" (deplasarea e deja scalata, ca restul valorilor)
				return ",".join(str(centruCuDeplasare(c, m, p)) if centruCuDeplasare(c, m, p) is not None else c
					for c, p, m in zip(parti, parinte, marime))
			x.skinAttributes = [(a, centrat(v) if a == "position" and isinstance(v, str) else v) for a, v in atribute]
	except Exception as e:
		skinWarning("%s: centrarea elementelor: %s" % (name, e))

def rezolvaEcranTema(screen, desktop, name):
	"""Numai ecranele din tema externa: pozitiile si marimile relative (fill, c+N, e-N, N%) si factorul f, intai ale ecranului
	(fata de televizor), apoi ale elementelor lui (fata de ecran)"""
	try:
		T = _Tema()
		s = desktop.size()
		ecran = (s.width(), s.height())
		screen.skinAttributes = T.rezolvaRelative(screen.skinAttributes, ecran[0], ecran[1])
		w, h = T.marimeDinAtribute(screen.skinAttributes, ecran)
		for x in list(screen.renderer) + list(screen.additionalWidgets) + list(screen.values()):
			if getattr(x, "skinAttributes", None):
				x.skinAttributes = T.rezolvaRelative(x.skinAttributes, w, h)
	except Exception as e:
		skinWarning("%s: pozitiile relative: %s" % (name, e))


# ---------------------------------------------------------------- numele cerute de pluginuri
colors = colorNames
GUI_SKIN_ID = 0


class AttributeParser:
	"""Pluginurile intreaba numai hasattr(AttributeParser, "..."); atributele temelor se aplica mai sus, in applySingleAttribute."""
	pass


def getSkinFactor(screen=GUI_SKIN_ID):
	from enigma import getDesktop
	return getDesktop(screen).size().height() / 720.0


def applySkinFactor(*valori):
	factor = getSkinFactor()
	rez = tuple(int(x * factor) if isinstance(x, (int, float)) else x for x in valori)
	return rez[0] if len(rez) == 1 else rez


# HDSatelit: doua nume din skin.py al altor imagini, cerute de pluginurile lor (GraphMultiEPG,
# RemoteControlSelection, PiconCockpit). parseScale: un numar din tema, intreg sau o formula cu f, factorul temei fata de 720.
def parseScale(s):
	try:
		return int(s)
	except (TypeError, ValueError):
		pass
	try:
		return int(eval(str(s), {"__builtins__": {}}, {"f": getSkinFactor()}))
	except Exception as e:
		print("[Skin] parseScale: %r nu se poate calcula: %s" % (s, e))
		return 0


def findSkinScreen(names):
	"""Primul nume din lista pentru care tema are ecran, sau None (atunci pluginul isi da singur skinul)."""
	if not isinstance(names, (list, tuple)):
		names = [names]
	for nume in names:
		if lookupScreen(nume, GUI_SKIN_ID)[0] is not None:
			return nume
	return None


def parseAnimationMode(value):
	# HDSatelit 0.7.4: valorile atributului animationMode din OE-Alliance (0x01 la aratare, 0x10 la ascundere); un numar
	# (zecimal sau 0x..) trece asa cum e; o valoare necunoscuta = oprita
	valoare = value.strip()
	optiuni = {"disable": 0x00, "off": 0x00, "offshow": 0x10, "offhide": 0x01, "onshow": 0x01, "onhide": 0x10,
		"disable_onshow": 0x10, "disable_onhide": 0x01, "on": 0x11, "enable": 0x11}
	if valoare in optiuni:
		return optiuni[valoare]
	try:
		return int(valoare, 0) & 0x11
	except ValueError:
		return 0x00


def parseBoolean(attribute, value):
	return value.lower() in ("1", attribute, "enabled", "on", "true", "yes")


# ------------------------------------------------------- culorile si fonturile listelor din pluginuri
# HDSatelit: pluginurile scrise pentru alt fel de Enigma2 cer skin.TemplatedColors, skin.TemplatedListFonts si skin.componentSizes.
# Culorile vin din culorile cu nume ale skinului curent (rolurile ferestrei nu se copiaza aici: blocul windowstyle ramane neatins);
# pluginurile intreaba daca o cheie exista si au valoarea lor cand lipseste.


class TemplatedColors:
	@property
	def colors(self):
		"""Culorile skinului curent ca intregi ARGB; o cheie lipsa ramane in grija pluginului."""
		rez = { }
		for nume, culoare in colorNames.items():
			try:
				rez[nume] = int(culoare.argb())
			except (AttributeError, TypeError, ValueError):
				pass
		return rez


class TemplatedListFonts:
	SMALLER = "Smaller"
	SMALL = "Small"
	MEDIUM = "Medium"
	BIG = "Big"
	_MARIMI = {SMALLER: 16, SMALL: 18, MEDIUM: 20, BIG: 22}

	def _font(self, rol):
		# Body da fata skinului; randurile fixe ale pluginurilor au nevoie de marimi mai mici.
		fata = "Regular"
		body = fonts.get("Body")
		if isinstance(body, (tuple, list)) and len(body) == 3 and isinstance(body[0], str) and body[0]:
			fata = body[0]
		alias = fonts.get(rol)
		if alias:
			try:
				nume, marime, inaltime = alias
				marime = int(marime)
				if isinstance(nume, str) and nume and marime > 0:
					return nume, marime
			except (TypeError, ValueError, OverflowError):
				pass
		return fata, self._MARIMI.get(rol, self._MARIMI[self.MEDIUM])

	def face(self, rol):
		return self._font(rol)[0]

	def size(self, rol):
		return _hds_scaleaza(self._font(rol)[1])


class _DimensiuniComponente(dict):
	# Nu reinterpretam parameters: pluginurile au valori implicite pentru fiecare dimensiune.
	ITEM_WIDTH = "itemWidth"
	ITEM_HEIGHT = "itemHeight"

	def __missing__(self, nume):
		valori = { }
		self[nume] = valori
		return valori

	def itemHeight(self, nume, implicit):
		try:
			inaltime = int(self[nume].get(self.ITEM_HEIGHT, implicit))
			if inaltime > 0:
				return inaltime
		except (TypeError, ValueError, OverflowError):
			pass
		return implicit


componentSizes = _DimensiuniComponente()

# Numele clasei cerut de pluginuri foloseste aceleasi chei si acelasi registru.
ComponentSizes = _DimensiuniComponente


# Numele OE-Alliance cerute de teme si de pluginurile lor (lotul TOT, 12.11.2026; temele si pluginurile lor de setari le importa).
# Imaginea nu reincarca temele din mers: o tema schimbata se vede dupa repornirea interfetei, iar functiile spun asta in jurnal.
windowStyles = {}  # stilurile de fereastra pe ecran (screenID: argumentele lui loadSingleSkinData), ca in OE-Alliance


def reloadWindowStyles():
	"""Reincarca stilurile de fereastra inregistrate in windowStyles (in imagine, de obicei niciunul)."""
	if not windowStyles:
		print("[Skin] reloadWindowStyles: culorile temei se schimba dupa repornirea interfetei")
	for screenID in list(windowStyles):
		try:
			loadSingleSkinData(*windowStyles[screenID])
		except Exception as e:
			print("[Skin] reloadWindowStyles %s: %s" % (screenID, e))


# RLS6 (tfrc, LinuxSat 164126 #972017 si #972226): "Reincarca tema" fara repornirea interfetei, pentru cine isi face
# fisierul skin_user*.xml si vrea sa vada repede fiecare schimbare. Se citesc din nou de pe disc toate fisierele temei
# incarcate la pornire, in aceeasi ordine (skin_user_<tema>.xml / skin_user.xml, tema aleasa si partile ei, Pro,
# HDSatelit, skin_default); daca unul nu se poate citi (XML stricat), nu se schimba nimic: tema veche ramane, iar motivul
# se da inapoi. Apoi culorile, fonturile, aliasurile, parametrii si stilul ferestrelor din fisierele noi (fara <output>:
# rezolutia placii nu se atinge). Ecranele se fac din tema noua la urmatoarea deschidere; lista de canale TV (facuta o
# data la pornire) se reface pe loc cand nu se vede (refaEcran). RLD9: si bara canalului (InfoBar) si a doua bara
# (SecondInfoBar), facute o data la pornire, se refac pe loc (refaEcranActiv), cu aceleasi surse: canalul, PiP-ul si
# inregistrarile raman; o bara care cade la refacere ramane fara fereastra pana la repornirea interfetei, iar mesajul o spune.
# Numele public reloadSkins() (chemat de pluginurile temelor straine) ramane cum era (False); reincarcarea merge numai
# prin reincarcaTema() (tasta si web), cu _reincarcaFisiereleTemei.
_ultimaReincarcare = [ "" ]

def ultimaEroareReincarcare():
	"""motivul ultimei reincarcari nereusite ("" dupa una reusita)"""
	return _ultimaReincarcare[0]

def _faraOutput(radacina):
	"""copia radacinii fara <output> (aceleasi noduri copil, nimic copiat adanc)"""
	nou = xml.etree.ElementTree.Element(radacina.tag, radacina.attrib)
	for c in radacina:
		if c.tag != "output":
			nou.append(c)
	return nou

def reloadSkins():
	"""Imaginea nu reincarca temele din mers (False): schimbarile se vad dupa repornirea interfetei."""
	print("[Skin] reloadSkins: tema se reincarca dupa repornirea interfetei")
	if config.skin.intreaba_restart_plugin.value:
		from Components.HdsPartiTema import intreabaRestart
		intreabaRestart()
	return False

def _reincarcaFisiereleTemei(desktop = None, citeste = None):
	"""True cand fisierele temei s-au citit din nou si datele lor s-au aplicat; False (cu ultimaEroareReincarcare())
	cand unul nu se poate citi: atunci dom_skins ramane exact cum era. Un fisier care nu mai e pe disc (skin_user scos
	de om, un plugin dezinstalat) iese din lista, restul merge mai departe. `citeste` (cale -> radacina) e pentru probe."""
	citeste = citeste or _citesteXml
	noi = [ ]
	for (mpath, radacina) in dom_skins:
		nume = _surseSkin.get(id(radacina))
		# fara nume si ecranele afisajului din fata (numele lor nu e un fisier; afisajul are alegerea lui) raman cum sunt
		if not nume or id(radacina) in _xmlAfisaj:
			noi.append(None)
			continue
		cale = path.join(mpath, path.basename(nume))
		if not path.exists(cale):
			noi.append(False)
			continue
		try:
			nou = citeste(cale)
			# tema straina cu <include>: includerile puse la loc ca la pornire (pregatesteTemaExterna)
			if mpath in dosareSkinStraine and nou.find("include") is not None:
				_Tema().puneIncluderile(nou, mpath, cale, resolveFilename(SCOPE_SKIN, ""))
			noi.append((nou, nume))
		except Exception as e:
			_ultimaReincarcare[0] = "%s: %s" % (cale, e)
			skinWarning("reincarcarea temei oprita, ramane tema de dinainte: %s" % _ultimaReincarcare[0])
			return False
	scoase = [ ]
	for i, nou in enumerate(noi):
		if nou is None:
			continue
		mpath, vechi = dom_skins[i]
		if nou is False:
			scoase.append(vechi)
			continue
		radacina, nume = nou
		_surseSkin.pop(id(vechi), None)
		dom_skins[i] = (mpath, radacina)
		_surseSkin[id(radacina)] = nume
		# skin_user aplicat (SK2, rezolutiaTemeiHds se uita la el): radacina noua in locul celei vechi
		if vechi is globals().get("_radacinaSkinUser"):
			globals()["_radacinaSkinUser"] = radacina
	for vechi in scoase:
		skinNotice("reincarcarea temei: %s nu mai e pe disc, iese din tema" % _surseSkin.get(id(vechi)))
		dom_skins[:] = [x for x in dom_skins if x[1] is not vechi]
		_surseSkin.pop(id(vechi), None)
		if vechi is globals().get("_radacinaSkinUser"):
			globals()["_radacinaSkinUser"] = None
	_uitaCaiPoze()
	if desktop is None:
		desktop = getDesktop(GUI_SKIN_ID)
	scara = _scaraHds[0]
	for (p, r) in reversed(dom_skins):
		try:
			loadSingleSkinData(desktop, _faraOutput(r), p, scara if esteDinHds(p) else None)
		except Exception as e:
			skinWarning("reincarcarea temei, %s: %s" % (p, e))
	try:
		reloadSkinTemplates(clear=True)
	except Exception as e:
		skinWarning("reincarcarea temei, sabloanele: %s" % e)
	_uitaCaiPoze()
	_ultimaReincarcare[0] = ""
	skinNotice("tema reincarcata din %d fisiere, fara repornire" % len([n for n in noi if n]))
	return True

def refaEcran(ecran):
	"""Un ecran deja facut (si ascuns) primeste asezarea din tema citita acum, cu aceleasi componente si surse (acelasi
	drum ca Components/HdsAspectLista.reface). True daca s-a refacut; un ecran care se vede ramane cum e (False)."""
	if ecran is None or getattr(ecran, "instance", None) is None or getattr(ecran, "shown", False):
		return False
	desktop = ecran.desktop
	lista = getattr(ecran, "servicelist", None)
	curent = None
	try:
		curent = lista.getCurrent() if lista is not None and lista.instance is not None else None
	except Exception:
		curent = None
	for r in list(getattr(ecran, "renderer", [])):
		try:
			r.disconnectAll()
		except Exception as e:
			skinWarning("refaEcran disconnectAll: %s" % e)
		try:
			if getattr(r, "instance", None) is not None:
				r.GUIdelete()
		except Exception as e:
			skinWarning("refaEcran GUIdelete: %s" % e)
	ecran.deleteGUIScreen()
	ecran.instance = None
	# ca HdsAspectLista.reface: appleturile onLayoutFinish ale temei (text) nu se aduna la fiecare refacere
	ecran.onLayoutFinish[:] = [f for f in ecran.onLayoutFinish if callable(f)]
	readSkin(ecran, None, ecran.skinName, desktop)
	ecran.setDesktop(desktop)
	ecran.applySkin()
	try:
		if curent is not None and curent.valid() and lista is not None and lista.instance is not None:
			lista.setCurrent(curent)
	except Exception as e:
		skinWarning("refaEcran cursorul: %s" % e)
	return True

def refaEcranActiv(ecran):
	"""RLD9: ca refaEcran, si pentru un ecran care se vede sau ruleaza (bara canalului, facuta o data la pornire): se
	ascunde, se reface din tema citita acum, randatoarele noi primesc execBegin (si iau locul celor vechi in
	active_components) daca ecranul ruleaza, apoi se arata iar daca se vedea. Sursele (canalul, PiP, inregistrarile) sunt
	aceleasi obiecte, deci starea barei ramane. True daca s-a refacut."""
	if ecran is None or getattr(ecran, "instance", None) is None:
		return False
	seVedea = bool(getattr(ecran, "shown", False))
	vechi = set(id(r) for r in getattr(ecran, "renderer", []))
	# ascunderea si aratarea simple ale ecranului (Screen.hide/show), nu cele ale barei: InfoBarShowHide.hide ar ascunde si a
	# doua bara, care apoi nu s-ar mai arata
	try:
		from Screens.Screen import Screen as _Ecran
	except Exception:
		_Ecran = None
	simplu = _Ecran is not None and isinstance(ecran, _Ecran)
	if seVedea:
		_Ecran.hide(ecran) if simplu else ecran.hide()
	try:
		refacut = refaEcran(ecran)
	finally:
		if seVedea and getattr(ecran, "instance", None) is not None:
			_Ecran.show(ecran) if simplu else ecran.show()
	if refacut and getattr(ecran, "execing", False):
		activ = getattr(ecran, "active_components", None)
		if activ is not None:
			activ[:] = [c for c in activ if id(c) not in vechi]
		for r in list(getattr(ecran, "renderer", [])):
			try:
				r.execBegin()
			except Exception as e:
				skinWarning("refaEcranActiv execBegin: %s" % e)
			if activ is not None:
				activ.append(r)
	return refacut

def reincarcaTema():
	"""Actiunea "Reincarca tema" (tasta din Configurarea butoanelor si butonul din /theme-tv): (bun, mesajul pentru om)."""
	if not _reincarcaFisiereleTemei():
		return False, _("Tema nu s-a reîncărcat, rămâne cea de dinainte. Motivul: %s") % ultimaEroareReincarcare()
	refacuta = False
	bara = None
	try:
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is not None:
			refacuta = refaEcran(getattr(InfoBar.instance, "servicelist", None))
			# RLD9: bara canalului si a doua bara, pe loc (o greseala o lasa nevazuta pana la repornire; mesajul o spune)
			bara = True
			for ecran in (InfoBar.instance, getattr(InfoBar.instance, "secondInfoBarScreen", None)):
				if ecran is None:
					continue
				try:
					if not refaEcranActiv(ecran):
						bara = False
				except Exception as e:
					bara = False
					skinWarning("reincarcarea temei, %s: %s" % (type(ecran).__name__, e))
	except Exception as e:
		skinWarning("reincarcarea temei, lista de canale: %s" % e)
	if bara is False:
		return True, _("Tema s-a reîncărcat, dar bara canalului nu s-a putut reface: apare din nou după repornirea interfeței.")
	if bara:
		if refacuta:
			return True, _("Tema s-a reîncărcat, cu bara canalului și lista de canale. Ecranele se deschid cu ea de acum.")
		return True, _("Tema s-a reîncărcat, cu bara canalului. Ecranele se deschid cu ea de acum.")
	mesaj = _("Tema s-a reîncărcat. Ecranele se deschid cu ea de acum; bara canalului se schimbă după repornirea interfeței.")
	if refacuta:
		mesaj = _("Tema s-a reîncărcat, și lista de canale. Ecranele se deschid cu ea de acum; bara canalului se schimbă după repornirea interfeței.")
	return True, mesaj


def widgetAddon(screen, widget, name, prefix, sc=None):
	"""<widget addon="Pager" connection="list" .../>: addon-ul de tema OE-Alliance din Components/Addons, legat de elementul
	ecranului numit in connection (lotul TOT, 12.11.2026). Un addon pe care imaginea nu-l are ridica SkinError (elementul
	lipseste si se scrie in jurnal, ca orice componenta lipsa a unei teme)."""
	get_attr = widget.attrib.get
	fel = get_attr('addon')
	legatura = get_attr('connection')
	if not legatura:
		raise SkinError("addon %s fara connection" % fel)
	try:
		clasa = getattr(__import__("Components.Addons." + fel, fromlist=[fel]), fel)
	except (ImportError, AttributeError):
		raise SkinError("addon '%s' not found" % fel)
	baza = "%s_%s_%s_" % (name, fel, legatura)
	i = 0
	while ("%s%d" % (baza, i)) in screen:
		i += 1
	cheie = "%s%d" % (baza, i)
	addon = clasa()
	addon.connectRelatedElement(legatura, screen)
	screen[cheie] = addon
	attributes = addon.skinAttributes = []
	collectAttributes(attributes, widget, prefix, ignore=('addon', 'connection', 'conditional', 'excludes', 'objectTypes'))
	if sc is not None:
		addon.skinAttributes = sc.atribute(attributes)


# Faze masurate separat la pornire: asteptarea totala nu este timpul CPU al firului.
try:
	from Components.HdsMasuraTema import masoaraTema as _masoaraTema
except ImportError:
	pass
else:
	readSkin = _masoaraTema(readSkin)
	readSourceWidget = _masoaraTema(readSourceWidget)
	applyAllAttributes = _masoaraTema(applyAllAttributes)

try:
	from Tools.HdsCautareTema import peEcran as _peEcran
except ImportError:
	pass
else:
	readSkin = _peEcran(readSkin)

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['applySingleAttribute', 'parsePosition', 'parseSize', 'lookupScreen', 'collectAttributes', 'convertorStrain', 'parseFont', 'imagine2k', 'ScaraEcran.valoare', 'ScaraEcran.vecini'])
