# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFunctii - UNIQUE list of the receiver's main functions and HD contact Satelit.
#
# 2 page of the startup wizard: 20-30 of main functions, grouped, short and true, without error fixes; same
# list in "About image" and on the web. At About, also the contact@hdsatelit.com address for questions
# and for other receiver models.
#
# A single list, used by:
#   - Screens/HdsStartWizard.py, page 2 (titlul() in FeatureTitle, text() in FeatureText);
#   - Screens/Information.py, HdsAbout ("About image"), with randuriContact();
#   - web interface, /information/about: HdsWebControl/informatii_web.py takes the text right from HdsAbout.populate, so the
#     same list and the same contact, without separate code.
#
# Each function has proof:
#   - code= files or folders in the image repository that make it (must exist);
#   - version= and word=: the entry from "What's new" (data/jurnal-versiuni.json) of the version, in Romanian, which contains
#     the word; test tests/test_asistent_despre_028.py verifies them all.
#
# The state on the receiver stays in one place, like the menu (Components/HdsStareMeniu.py): the state= attribute of the entry in
# data/menu.xml. A function with menu= takes the worst state among its entries, at each display: "untested"
#   the function appears like any other: the sign is no longer shown (Components/HdsStareMeniu.py, STARI_ARATATE); "in-progress"
#   the function does not appear at all (nothing is promised on the page). A
# function without a menu entry has the state in tested= (True only with the test written on the receiver), used by tests and
# the list of functions on the site.
#
# Nothing from enigma2 on load: the module is also used from PC tests. Texts are translated at display (_ placed by
# Components/Language.py), so the wizard shows them in the language chosen right then.

import os as _os
import xml.etree.ElementTree as _ET


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon display."""
	return text


def _(text):
	"""Receiver translation (builtins._ added by Components/Language.py); on PC, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


CONTACT = "contact@hdsatelit.com"
SIT = "https://hdsatelit.com"

TITLU = N_("Funcțiile principale ale receptorului")


class Functie(object):
	__slots__ = ("text", "meniu", "cod", "versiune", "cuvant", "probat")

	def __init__(self, text, meniu=(), cod=(), versiune="", cuvant="", probat=False):
		self.text = text
		self.meniu = tuple(meniu)
		self.cod = tuple(cod)
		self.versiune = versiune
		self.cuvant = cuvant
		self.probat = probat


# (group title, its functions). Texts: simple Romanian, "you", each a short line; "receiver", not "image". probat=
# matters only without menu=; each function has a test written on the receiver.
GRUPE = (
	(N_("Canale și recepție"), (
		Functie(N_("Radiourile DAB+ din satelit: le cauți și le asculți ca pe orice post de radio."),
			meniu=("hds_satelit_dab",), cod=("lib/python/Screens/ScanerSatelit.py", "lib/python/Hds/DabT2/dab"),
			versiune="0.2.1", cuvant="DAB+ din satelit se aud"),
		Functie(N_("Canalele DVB-T2 din satelit: le cauți și le vezi ca pe orice canal."),
			meniu=("hds_satelit_dvbt2",), cod=("lib/python/Screens/ScanerSatelit.py", "lib/python/Hds/DabT2/t2"),
			versiune="0.2.2", cuvant="DVB-T2 prin satelit"),
		Functie(N_("Scanare detaliată: fiecare canal pornit pe rând, cu rezoluția, codarea și pistele."),
			meniu=("hds_culegere_canale",), cod=("lib/python/Screens/HdsCulegereTotala.py",
			"lib/python/Components/HdsCulegereTotala.py"), versiune="0.2.2", cuvant="Scanare detaliată"),
		Functie(N_("Căutare de canale după nume, limba sunetului sau a subtitrării, teletext sau HbbTV."),
			cod=("lib/python/Screens/HdsCautareCanale.py", "lib/python/Components/HdsPisteCanale.py"),
			versiune="0.1.4", cuvant="după limbile pistelor", probat=True),
		Functie(N_("Favorite dintr-o apăsare: tasta FAV pune canalul în Favorite sau îl scoate."),
			cod=("lib/python/Components/HdsFavorite.py",), versiune="0.2.7", cuvant="Favorite dintr-o apăsare"),
		Functie(N_("Configurare LNB cu probă de semnal: setările noi rămân numai după ce confirmi."),
			meniu=("hds_antena_lnb",), cod=("lib/python/Screens/ConfigLNB.py", "lib/python/Components/HdsLnbAplicare.py"),
			versiune="0.1.2", cuvant="Configurare LNB"),
		Functie(N_("Rotirea antenei desenată pe ecran: sateliții pe arc, plecarea, ținta și raza."),
			meniu=("hds_antena_rotire",), cod=("lib/python/Screens/HdsDishMotor.py",), versiune="0.1.3",
			cuvant="Rotirea antenei e desenată"),
	)),
	(N_("Subtitrări și traducere"), (
		Functie(N_("Traducerea automată a subtitrărilor în limba ta: teletext, DVB și fișiere."),
			meniu=("hds_traducere_subtitrari",), cod=("lib/python/Components/HdsTraducereSubtitrari.py",
			"lib/python/Screens/HdsTraducereSubtitrari.py"), versiune="0.1.8", cuvant="se pot traduce automat"),
		Functie(N_("Ghidul de programe și bara de jos, traduse automat în limba ta."),
			meniu=("hds_traducere_subtitrari",), cod=("lib/python/Components/HdsTraducereEpg.py",),
			versiune="0.1.9", cuvant="Tradu EPG"),
		Functie(N_("Subtitrările DVB mărite la mărimea ecranului, cu margini clare."),
			cod=("lib/gui/esubtitle.cpp", "lib/gdi/gpixmap.cpp"), versiune="0.1.3", cuvant="Subtitrările DVB se măresc",
			probat=True),
		Functie(N_("Subtitrările DVB citite ca text, ca să poată fi traduse și scrise cu literele tale."),
			meniu=("hds_subtitrari_aspect",), cod=("lib/python/Components/HdsOcrSubtitrari.py",), versiune="0.1.6",
			cuvant="Subtitrările DVB citite ca text"),
		Functie(N_("Aspectul subtitrărilor: mărimea, culoarea, conturul, umbra și fundalul."),
			meniu=("hds_subtitrari_aspect",), cod=("lib/python/Screens/HdsSubtitrariAspect.py",), versiune="0.1.3",
			cuvant="Aspectul subtitrărilor"),
	)),
	(N_("Navigator web și HbbTV"), (
		# HbbTV enabled by default again from 09.11.2026 (Eduard; between 08.10 and 09.11 it was disabled): row says
		# it opens with RED and where it is disabled ("HbbTV (channel apps)" row in Web browser settings)
		Functie(N_("HbbTV, aplicațiile canalelor la tasta ROȘIE. Îl poți opri din Setări navigator web."),
			cod=("lib/python/Components/HdsHbbtv.py", "lib/python/Components/HdsHbbtvPornire.py",
			"lib/python/Plugins/Extensions/HdsNavigator/setari.py"), versiune="0.2.6",
			cuvant="tasta ROȘIE pornește aplicația", probat=True),
		Functie(N_("Navigator web pe televizor, cu telecomanda: indicator ca un mouse și tastatură pe ecran."),
			meniu=("hds_navigator_web",), cod=("lib/python/Screens/HdsNavigatorWeb.py",
			"lib/python/Plugins/Extensions/HdsNavigator"), versiune="0.2.6", cuvant="Navigatorul web e acum în receptor"),
	)),
	(N_("Telefon și interfața web"), (
		Functie(N_("Interfață web proprie: fiecare ecran al receptorului are pereche în browser."),
			meniu=("hds_webcontrol_setup",), cod=("lib/python/Plugins/Extensions/HdsWebControl/plugin.py",
			"lib/python/Plugins/Extensions/HdsWebControl/meniu_web.py"), versiune="0.1.4", cuvant="pereche în interfața web"),
		Functie(N_("În rețeaua de acasă intri fără cod și fără parolă; o singură parolă numai dacă o pui tu."),
			meniu=("hds_webcontrol_setup",), cod=("lib/python/Components/HdsParolaLocala.py",
			"lib/python/Plugins/Extensions/HdsWebControl/asociere.py"), versiune="0.6.0",
			cuvant="Interfața web se deschide cu adresa receptorului"),
		Functie(N_("Aplicațiile de telefon pentru receptoare: telecomandă, canale, ghid și înregistrări."),
			cod=("lib/python/Plugins/Extensions/HdsWebControl/aplicatii_web.py",), versiune="0.2.4",
			cuvant="Aplicațiile de telefon pentru receptoare", probat=True),
		Functie(N_("Înregistrările se văd și pe telefon, chiar și cât se înregistrează."),
			cod=("lib/python/Plugins/Extensions/HdsWebControl/aplicatii_web.py",), versiune="0.2.5",
			cuvant="Înregistrările se văd și pe telefon"),
	)),
	(N_("Radio și afișaj"), (
		Functie(N_("Ecranul radio pe tot ecranul: piesa, textul radio, bare de sunet și egalizator."),
			meniu=("hds_ecran_radio", "hds_egalizator"), cod=("lib/python/Screens/HdsEcranRadio.py",
			"lib/python/Screens/HdsEgalizator.py"), versiune="0.1.5", cuvant="Ecranul radio pe tot ecranul"),
		Functie(N_("Afișajul din față arată pe rând ora, canalul, semnalul și peste o sută de alte date."),
			meniu=("hds_afisaj",), cod=("lib/python/Screens/HdsAfisaj.py", "lib/python/Components/HdsAfisajDate.py"),
			versiune="0.1.6", cuvant="peste o sută de alte date"),
	)),
	(N_("Setări și siguranță"), (
		Functie(N_("Caută în meniu: câteva litere scrise cu telecomanda te duc la setare sau la meniu."),
			meniu=("hds_cauta_setari",), cod=("lib/python/Screens/HdsCautaSetari.py",
			"lib/python/Components/HdsCautaSetari.py"), versiune="0.2.4", cuvant="Caută setări"),
		Functie(N_("Copia setărilor pe stick, pusă singură la loc după o actualizare."),
			meniu=("hds_copie_setari",), cod=("lib/python/Components/HdsCopieSetari.py",
			"lib/python/Screens/HdsCopieSetari.py"), versiune="0.2.2", cuvant="pune singură copia la loc"),
		Functie(N_("Mod sigur: după opriri neașteptate repetate, poți vedea ce s-a întâmplat și alege cum continui."),
			meniu=("hds_mod_sigur",), cod=("lib/python/Screens/HdsModSigur.py", "lib/python/Components/HdsModSigur.py"),
			versiune="0.1.6", cuvant="pornește în mod sigur"),
		Functie(N_("Telecomenzi: proba tastelor pe telecomanda desenată și o telecomandă USB asociată."),
			meniu=("hds_telecomenzi",), cod=("lib/python/Screens/HdsTelecomenzi.py",), versiune="0.1.2",
			cuvant="Utilitar pentru telecomenzi"),
		Functie(N_("Meniurile traduse complet în 28 de limbi."),
			meniu=("language_setup",), cod=("po/ro.po", "po/de.po", "po/tr.po"), versiune="0.1.0",
			cuvant="tradusă în treisprezece limbi"),
	)),
)

# contact at About: questions and other receiver models, with conditions; no name
CONTACT_TITLU = N_("Contact")
CONTACT_INTREBARI = N_("Pentru întrebări: %s")
CONTACT_SIT = N_("Site-ul: %s")
CONTACT_ALTE_RECEPTOARE = N_("Vrei HD Satelit și pe alt model de receptor? Scrie-ne la %s. Avem nevoie de receptor, "
	"dat gratuit și definitiv, și de driverele și tot ce mai trebuie de la producător.")


# ------------------------------------------------------------------ status from menu.xml

CALE_MENIU = None          # probes put a menu.xml here; on receiver resolveFilename(SCOPE_SKIN, "menu.xml")
_CACHE = {}
_GRAD = {None: 0, "netestat": 1, "in-lucru": 2}


def caleMeniu():
	if CALE_MENIU:
		return CALE_MENIU
	try:
		from Tools.Directories import resolveFilename, SCOPE_SKIN
		return resolveFilename(SCOPE_SKIN, "menu.xml")
	except Exception:
		return "/usr/share/enigma2/menu.xml"


def stariMeniu(cale=None):
	"""{entryID: status} for all entries in menu.xml (status None = no mark), or None if file cannot
	be read. Read once and again only when file changes."""
	from Components import HdsStareMeniu
	cale = cale or caleMeniu()
	try:
		semn = _os.path.getmtime(cale)
	except OSError:
		return None
	vechi = _CACHE.get(cale)
	if vechi is not None and vechi[0] == semn:
		return vechi[1]
	try:
		radacina = _ET.parse(cale).getroot()
	except Exception as eroare:
		print("[HdsFunctii] nu pot citi %s: %s" % (cale, eroare))
		_CACHE[cale] = (semn, None)
		return None
	stari = {}
	for nod in radacina.iter():
		if nod.tag in ("item", "menu") and nod.get("entryID"):
			stari[nod.get("entryID")] = HdsStareMeniu.stare(nod)
	_CACHE[cale] = (semn, stari)
	return stari


def stareFunctie(f, stari):
	"""None (done, tested on receiver), "tested" or "in-progress". With menu=: worst status among entries;
	an entry missing from menu or unreadable menu gives "tested" (what is not seen is not claimed)."""
	if not f.meniu:
		return None if f.probat else "netestat"
	rea = None
	for intrare in f.meniu:
		if stari is None or intrare not in stari:
			s = "netestat"
		else:
			s = stari[intrare]
		if _GRAD.get(s, 1) > _GRAD.get(rea, 0):
			rea = s
	return rea


# ------------------------------------------------------------------ texts

def _limba():
	try:
		from Components.Language import language
		return language.getActiveLanguage() or ""
	except Exception:
		return ""


def majuscule(text, limba=None):
	"""Uppercase title; in Turkish "i" becomes "İ", not "I"."""
	if limba is None:
		limba = _limba()
	if limba.startswith("tr"):
		text = text.replace("i", "İ")
	return text.upper()


def grupe(traducere=None, stari=None, cale_meniu=None):
	"""[(translated group title, [translated function, with status mark, ...]), ...]; "in-progress" functions are missing, and
	an empty group does not appear."""
	from Components import HdsStareMeniu
	tr = traducere or _
	if stari is None:
		stari = stariMeniu(cale_meniu)
	rez = []
	for titlu, functii in GRUPE:
		randuri = []
		for f in functii:
			s = stareFunctie(f, stari)
			if s == "in-lucru":
				continue
			randuri.append(HdsStareMeniu.cuSemn(tr(f.text), s, tr))
		if randuri:
			rez.append((tr(titlu), randuri))
	return rez


def titlu(traducere=None):
	return (traducere or _)(TITLU)


def text(rand="  - ", titluri_mari=True, intre="\n", traducere=None, stari=None, cale_meniu=None, limba=None):
	"""List as text, group by group: group title (uppercase on TV), then one line per function with `rand`
	prefix; groups separated by `intre` (empty line). No braces: text does not pass through .format()."""
	bucati = []
	for t, randuri in grupe(traducere, stari, cale_meniu):
		cap = majuscule(t, limba) if titluri_mari else t
		bucati.append("\n".join([cap] + [rand + r for r in randuri]))
	return (intre + "\n").join(bucati) if intre else "\n".join(bucati)


def randuriContact(traducere=None):
	"""Contact rows, translated: questions, site, other receiver models."""
	tr = traducere or _
	return [
		tr(CONTACT_INTREBARI) % CONTACT,
		tr(CONTACT_SIT) % SIT,
		tr(CONTACT_ALTE_RECEPTOARE) % CONTACT,
	]


def toateTextele():
	"""All translatable texts of the module (for tests and translation script)."""
	texte = [TITLU]
	for t, functii in GRUPE:
		texte.append(t)
		texte.extend(f.text for f in functii)
	texte.extend([CONTACT_TITLU, CONTACT_INTREBARI, CONTACT_SIT, CONTACT_ALTE_RECEPTOARE])
	return texte
