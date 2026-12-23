# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# setari.py: web browser settings (config.plugins.hdsnavigator), favorites, and profile folders.
#
# Single logic for TV (screens.HdsNavigatorSetari) and for web interface (navigator_web.py): setting
# choices, reading and writing favorites, clearing browsing data.
#
# Disk: favorites are written only upon a change (a small JSON file, moved over the old one); the browser profile
# (cookies, site data, remembered zooms) stays in DOSAR_DATE, and cache in memory (DOSAR_CACHE, on /tmp), so
# that browsing does not write often to eMMC. In "cam interface" mode the browser writes nothing to disk.
#
# hbbtv_semn: red HbbTV sign in the info bar (Components/HdsHbbtv.semn_rosu_pornit), here because HbbTV applications
# run in the same browser; factory enabled. border: the
# border that pulses on the chosen element in the page, drawn by the launcher over the page (--border); factory enabled.
# hbbtv_semn is also on the /browser web page, with "Clear HbbTV data" (stergeDateleHbbtv:
# cookies and HbbTV application data, separate from regular browser ones). Border style
# (from 0.2.7: color and shape chosen by the user from browser settings): chenar_culoare,
# chenar_forma, chenar_grosime, chenar_puls (Yes/No) and chenar_viteza, on TV under "Border on selection" (hidden
# when border is off; speed only with pulse on), on the /browser web page and in Search settings. Values are
# the launcher's own words (launcher.stilChenar); factory ones give the previous border. Border and its style are now
# also on the /browser web page; changed while the browser is open, they are seen immediately. hbbtv (0.2.8;
# factory enabled again from 0.7.3): main setting "HbbTV"; off, nothing HbbTV starts anymore and the kernel
# no longer reads the AIT (Components/HdsHbbtv.hbbtv_pornit); on TV the first line of the HbbTV part (with it
# off the red sign and automatic startup are no longer seen), in /browser and in Search settings. hbbtv_autostart
# (0.2.8 of the HbbTV plan): "Automatic startup of HbbTV applications", factory disabled; with it the channel's
# AUTOSTART application starts by itself, hidden, and RED shows it (Components/HdsHbbtvPornire.py); on TV
# under "Red HbbTV sign in bar", on the /browser web page (HbbTV card) and in Search settings.
# hbbtv_clar: "Clear HbbTV", factory disabled. Disabled, the HbbTV application draws at 1280x720 and
# the launcher zooms it on copy (--zoom-on-copy, launcher.HBBTV_MARIRE_LA_COPIERE), so that keys respond
# quickly; enabled, WebKit draws at full screen size (clearer, keys 30-50 % slower, measured). Used at
# the next application startup (Components/HdsHbbtvPornire._starts). On TV under automatic startup (only
# with HbbTV enabled), on the /browser web page (HbbTV card) and in Search settings.
#
# The module does not import enigma2 at loading: PC tests provide their own settings.

import json
import os
import re
import shutil

# factory home page (and the one used when the saved address is invalid); the /browser web takes the same constant. 0.7.7
# (TVR, Eduard 16.11.2026 13:09): HD Satelit news made for the TV by our server, in the menu language, not www.hdsatelit.com
# (heavy page, with ads, hosting protection). Those who haven't changed the page receive the new address automatically (enigma2
# does not save the value if it equals the factory default); those who chose another page
# keep it. 0.7.8 (CR3, Eduard 18.11.2026 17:13 and 17:15): the browser from Applications and Media starts on Google; HD Satelit
# news remains its own card in Applications (HdsAplicatii, stb.hdsatelit.com/tv/). Same rule: those who chose another page keep it.
PAGINA_IMPLICITA = "https://www.google.com/"
DOSAR_DATE = "/home/root/.local/share/hds-navigator"
DOSAR_CACHE = "/tmp/hds-navigator-cache"
# application data HbbTV (Components/HdsHbbtvPornire.DOSAR_DATE and DOSAR_CACHE), of the hdsnav user
DOSARE_HBBTV = ("/var/lib/hds-navigator/hbbtv", "/tmp/hds-hbbtv-cache")
FISIER_FAVORITE = "/etc/enigma2/hdsnavigator-favorite.json"
FAVORITE_MAXIM = 100
ADRESA_MAXIMA = 2048
# search for what the user types in the address bar that is not an address (a word without a dot, words with spaces): Google
CAUTARE = "https://www.google.com/search?q="
TITLU_MAXIM = 200

MARIRI = ("auto", "100", "125", "150", "175", "200")
FONTURI = ("0", "12", "14", "16", "18", "20")
DESENE = ("auto", "procesor")


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated upon use."""
	return text


ETICHETE = {
	"youtube_reluare_derulare": N_("Pornește singur după derulare"),
	"hbbtv_cadre_reduse": N_("Mai puține cadre HbbTV pe procesor"),
	"bara_fara_animatie": N_("Bara de derulare fără animație"),
	"spatial_ecran": N_("Caută legăturile din apropierea ecranului"),
	"cache_disc": N_("Keep browser cache on disk"),
	"pastreaza_youtube": N_("Păstrează pagina YouTube între deschideri"),
	"pagina_pornire": N_("Pagina de pornire"),
	"marire": N_("Mărirea paginii"),
	"font_minim": N_("Mărimea minimă a literelor"),
	"desen": N_("Desenul paginii"),
	"agent_tv": N_("Televizorul pentru YouTube"),
	"opreste_iptv": N_("Stop IPTV while an application is open"),
	"hbbtv": N_("HbbTV (aplicațiile canalelor)"),
	"hbbtv_semn": N_("Semnul roșu HbbTV în bară"),
	"hbbtv_autostart": N_("Pornirea automată a aplicațiilor HbbTV"),
	"hbbtv_virtual": N_("Start virtual HbbTV channels automatically"),
	"hbbtv_clar": N_("HbbTV clar"),
	"chenar": N_("Chenarul pe selecție"),
	"chenar_culoare": N_("Culoarea chenarului"),
	"chenar_forma": N_("Forma chenarului"),
	"chenar_grosime": N_("Grosimea chenarului"),
	"chenar_puls": N_("Chenarul pulsează"),
	"chenar_viteza": N_("Viteza pulsului"),
	"sterge_hbbtv": N_("Șterge datele HbbTV"),
}

DESCRIERI = {
	"youtube_reluare_derulare": N_("Da: filmul pornește după 1,5 secunde fără săgeți. Nu: confirmi cu OK. În ambele cazuri, după treapta de 60 de secunde, încă o apăsare reia redarea. Se aplică la redeschiderea YouTube."),
	"pastreaza_youtube": N_("Da: după EXIT, pagina YouTube rămâne ascunsă cel mult 5 minute, cu filmul oprit, dacă sunt liberi cel puțin 128 MB de memorie. Se închide la standby, la deschiderea altui navigator sau când memoria scade. Nu: pagina se închide la fiecare ieșire."),
	"hbbtv_cadre_reduse": N_("Da: aplicațiile HbbTV desenate pe procesor au cel mult 25 de cadre pe secundă. Reduce lucrul procesorului, dar animațiile pot fi mai puțin line. Nu: păstrează 60 de cadre. Se aplică la următoarea pornire a aplicației."),
	"bara_fara_animatie": N_("Da: pe procesor, bara apare și se stinge fără cadre intermediare. Poate ajuta paginile lungi. Nu: păstrează animația barei. Se aplică la redeschiderea navigatorului și a aplicațiilor HbbTV."),
	"spatial_ecran": N_("Da: săgețile caută legături pe ecran și încă un ecran în jurul lui. Ajută paginile cu multe legături. Nu: căutarea rămâne în tot documentul. Se aplică la următoarea deschidere a navigatorului."),
	"opreste_iptv": N_("Stop the IPTV channel when opening an application and restore it on exit, even if no film was played. No keeps the channel playing until the application needs the decoder."),
	"cache_disc": N_("Reuse downloaded browser resources after closing the application. Uses the profile disk only with at least 128 MB free; otherwise the cache stays in memory. Applies at the next launch."),
	"pagina_pornire": N_("Pagina care se deschide când pornești navigatorul din meniu. Un cuvânt fără punct deschide căutarea Google."),
	"marire": N_("Automată: pagina mai lată decât ecranul se micșorează până încape. Galben, în navigator, mărește pagina și ține minte mărirea pe fiecare site."),
	"font_minim": N_("Literele mai mici decât atât se măresc, ca textul să se citească de la distanță (puncte CSS)."),
	"desen": N_("Automat: placa video, apoi procesorul, dacă placa video nu merge. Numai procesorul: mai încet, dar merge pe orice receptor."),
	"agent_tv": N_("Cum se prezintă navigatorul la YouTube și la celelalte aplicații pentru televizor din meniul Aplicații. Schimbă numai dacă aplicația nu merge bine cu telecomanda."),
	"hbbtv": N_("Nu: HbbTV se oprește de tot. Fără semnul roșu, ROȘU și Portal nu mai pornesc aplicațiile canalelor, iar receptorul nu mai citește tabela lor. Navigatorul web rămâne."),
	"hbbtv_semn": N_("Pe canalele cu aplicație HbbTV, bara de informații arată semnul HbbTV pe roșu. Apasă ROȘU ca să pornești aplicația."),
	"hbbtv_autostart": N_("Da: pe canalele cu HbbTV, aplicația canalului pornește singură, ascunsă, iar ROȘU o arată pe loc. Ține memorie ocupată cât privești canalul și nu pornește în timpul unei înregistrări, în timeshift sau cu memorie puțină. Nu: aplicația pornește numai la ROȘU."),
	"hbbtv_clar": N_("Da: aplicațiile HbbTV se desenează la mărimea întreagă a ecranului, deci textul și pozele sunt mai clare, dar tastele răspund mai încet. Nu: aplicația se desenează mai mic și se mărește, iar tastele răspund repede. Se folosește de la următoarea pornire a aplicației."),
	"hbbtv_virtual": N_("Yes: TVP ABC 2, TVP Historia 2 and TVP Kultura 2 open their AUTOSTART application on screen when selected. No keeps RED to start. Other channels keep their current behaviour."),
	"chenar": N_("Un chenar arată elementul ales în pagină, chiar dacă site-ul îl ascunde. Culoarea, forma, grosimea și pulsul lui se aleg mai jos."),
	"chenar_culoare": N_("Contrast automat: galben pe paginile închise și albastru închis pe cele deschise, după cum arată pagina sub chenar."),
	"chenar_forma": N_("Dreptunghi: chenarul obișnuit. Colțuri rotunjite: același chenar, cu colțurile rotunde. Subliniere: o linie sub element. Fundal colorat: elementul se colorează ușor."),
	"chenar_grosime": N_("Cât de gros este chenarul. La fundalul colorat: cât de tare se vede culoarea."),
	"chenar_puls": N_("Da: chenarul se luminează și se întunecă mereu, ca să se vadă ușor. Nu: chenarul are mereu aceeași culoare."),
	"chenar_viteza": N_("Lentă: un puls la două secunde. Normală: unul pe secundă. Rapidă: două pe secundă."),
	"sterge_hbbtv": N_("OK: șterge cookie-urile și datele salvate de aplicațiile HbbTV ale canalelor (de exemplu alegerea din fereastra de consimțământ)."),
}


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def alegeriMarire():
	return [("auto", _t("Automată"))] + [(v, "%s %%" % v) for v in MARIRI[1:]]


def alegeriFont():
	return [("0", _t("Fără"))] + [(v, v) for v in FONTURI[1:]]


def alegeriAgentTv():
	""""default" and TVs from the list (Components/HdsAplicatii.alegeriAgentTv; without mode, only "default")."""
	try:
		from Components.HdsAplicatii import alegeriAgentTv as alegeri
	except ImportError:
		return [("implicit", _t("Navigatorul imaginii (recomandat)"))]
	return alegeri(_t)


def alegeriDesen():
	return [("auto", _t("Automat")), ("procesor", _t("Numai procesorul"))]


# Border style: (value = launcher word, on-screen text), in the order shown on screen.
CULORI_CHENAR = (
	("galben", N_("Galben")),
	("alb", N_("Alb")),
	("verde", N_("Verde")),
	("albastru", N_("Albastru deschis")),
	("portocaliu", N_("Portocaliu")),
	("rosu", N_("Roșu")),
	("auto", N_("Contrast automat")),
)
FORME_CHENAR = (
	("dreptunghi", N_("Dreptunghi")),
	("rotunjit", N_("Colțuri rotunjite")),
	("subliniere", N_("Subliniere")),
	("fundal", N_("Fundal colorat")),
)
GROSIMI_CHENAR = (("subtire", N_("Subțire")), ("normal", N_("Normală")), ("gros", N_("Groasă")))
VITEZE_PULS = (("lent", N_("Lentă")), ("normal", N_("Normală")), ("rapid", N_("Rapidă")))
# style rows, in the order shown on screen (under "Border on selection"), and factory values (previous border)
CHEI_STIL = ("chenar_culoare", "chenar_forma", "chenar_grosime", "chenar_puls", "chenar_viteza")
STIL_FABRICA = {"chenar_culoare": "galben", "chenar_forma": "dreptunghi", "chenar_grosime": "normal", "chenar_puls": True,
	"chenar_viteza": "normal"}


def alegeriDin(tabel):
	"""Choices of a setting from its table, translated."""
	return [(v, _t(t)) for v, t in tabel]


def randuriHbbtv(c):
	"""HbbTV rows currently visible: red sign, autostart, and clear HbbTV only with HbbTV enabled."""
	return ["hbbtv_semn", "hbbtv_autostart", "hbbtv_virtual", "hbbtv_clar", "hbbtv_cadre_reduse"] if c.hbbtv.value else []


def randuriChenar(c):
	"""Keys of the style rows currently visible: none with border disabled, speed only with pulse enabled."""
	if not c.chenar.value:
		return []
	return [k for k in CHEI_STIL if k != "chenar_viteza" or c.chenar_puls.value]


def setariChenar(c):
	"""Border and its style for launcher (launcher.stilChenar)."""
	return {"chenar": bool(c.chenar.value), "chenar_culoare": c.chenar_culoare.value, "chenar_forma": c.chenar_forma.value,
		"chenar_grosime": c.chenar_grosime.value, "chenar_puls": bool(c.chenar_puls.value),
		"chenar_viteza": c.chenar_viteza.value}


_config = [None]


def initConfig(config=None):
	"""config.plugins.hdsnavigator, created only once (and during tests, with their config)."""
	if _config[0] is not None:
		return _config[0]
	from Components.config import ConfigSelection, ConfigSubsection, ConfigText, ConfigYesNo
	if config is None:
		from Components.config import config
	c = ConfigSubsection()
	c.pagina_pornire = ConfigText(default=PAGINA_IMPLICITA, fixed_size=False)
	c.marire = ConfigSelection(choices=alegeriMarire(), default="auto")
	c.font_minim = ConfigSelection(choices=alegeriFont(), default="14")
	c.desen = ConfigSelection(choices=alegeriDesen(), default="auto")
	c.cache_disc = ConfigYesNo(default=False)
	c.pastreaza_youtube = ConfigYesNo(default=False)
	c.youtube_reluare_derulare = ConfigYesNo(default=True)
	c.spatial_ecran = ConfigYesNo(default=False)
	c.bara_fara_animatie = ConfigYesNo(default=True)
	# 0.7.5 (APL): TV agent for applications in the "Applications" menu (Components/HdsAplicatii)
	c.agent_tv = ConfigSelection(choices=alegeriAgentTv(), default="implicit")
	c.opreste_iptv = ConfigYesNo(default=False)
	c.hbbtv = ConfigYesNo(default=True)
	c.hbbtv_semn = ConfigYesNo(default=True)
	c.hbbtv_autostart = ConfigYesNo(default=False)
	c.hbbtv_virtual = ConfigYesNo(default=False)
	c.hbbtv_clar = ConfigYesNo(default=False)
	c.hbbtv_cadre_reduse = ConfigYesNo(default=False)
	c.chenar = ConfigYesNo(default=True)
	f = STIL_FABRICA
	c.chenar_culoare = ConfigSelection(choices=alegeriDin(CULORI_CHENAR), default=f["chenar_culoare"])
	c.chenar_forma = ConfigSelection(choices=alegeriDin(FORME_CHENAR), default=f["chenar_forma"])
	c.chenar_grosime = ConfigSelection(choices=alegeriDin(GROSIMI_CHENAR), default=f["chenar_grosime"])
	c.chenar_puls = ConfigYesNo(default=f["chenar_puls"])
	c.chenar_viteza = ConfigSelection(choices=alegeriDin(VITEZE_PULS), default=f["chenar_viteza"])
	config.plugins.hdsnavigator = c
	_config[0] = c
	return c


def adresaBuna(text):
	"""Address typed by the user, with http(s):// added if missing; a word without a dot or words with spaces go to
	Google search (SEARCH); '' for what cannot be opened (other schemes, control characters, too long)."""
	text = (text or "").strip()
	if not text or len(text) > ADRESA_MAXIMA or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text):
		return ""
	low = text.lower()
	if low.startswith("http://") or low.startswith("https://"):
		return text if len(text) > len("https://") else ""
	if "://" in low or low.startswith(("javascript:", "data:", "file:", "about:")):
		return ""
	# an IPv4 address or a host with port: home device, usually without https
	if re.match(r"^\d{1,3}(\.\d{1,3}){3}(:\d{1,5})?(/.*)?$", text) or re.match(r"^[^/\s]+:\d{1,5}(/.*)?$", text):
		return "http://" + text
	if " " in text or ("." not in text and not low.startswith("localhost")):
		# a word without a dot: Google search
		try:
			from urllib.parse import quote_plus
		except ImportError:  # Python 2 (old tests)
			from urllib import quote_plus
		return CAUTARE + quote_plus(text)
	return "https://" + text


# ---------------------------------------------------------------- favorite

def citesteFavorite(cale=None):
	"""[{"address", "title"}], without broken entries; [] if the file is missing or unreadable."""
	cale = cale or FISIER_FAVORITE
	try:
		with open(cale, "rb") as f:
			date = json.loads(f.read(512 * 1024).decode("utf-8", "replace"))
	except (IOError, OSError, ValueError):
		return []
	rez = []
	for x in date if isinstance(date, list) else []:
		if isinstance(x, dict) and adresaBuna(x.get("adresa")) == x.get("adresa"):
			rez.append({"adresa": x["adresa"], "titlu": str(x.get("titlu") or "")[:TITLU_MAXIM]})
	return rez[:FAVORITE_MAXIM]


def scrieFavorite(lista, cale=None):
	cale = cale or FISIER_FAVORITE
	nou = cale + ".nou"
	with open(nou, "wb") as f:
		f.write(json.dumps(lista[:FAVORITE_MAXIM], ensure_ascii=False, indent=0).encode("utf-8"))
	os.replace(nou, cale)


def adaugaFavorit(adresa, titlu="", cale=None):
	"""(True, message) or (False, reason). An address already in the list is not added a second time."""
	a = adresaBuna(adresa)
	if not a:
		return False, _t("Adresa nu se poate adăuga la favorite.")
	lista = citesteFavorite(cale)
	if any(x["adresa"] == a for x in lista):
		return False, _t("Pagina este deja la favorite.")
	if len(lista) >= FAVORITE_MAXIM:
		return False, _t("Lista de favorite este plină (%d de pagini).") % FAVORITE_MAXIM
	lista.append({"adresa": a, "titlu": (titlu or "").strip()[:TITLU_MAXIM]})
	scrieFavorite(lista, cale)
	return True, _t("Pagina a fost adăugată la favorite.")


def stergeFavorit(index, cale=None):
	lista = citesteFavorite(cale)
	if not 0 <= index < len(lista):
		return False, _t("Pagina nu mai este în favorite.")
	del lista[index]
	scrieFavorite(lista, cale)
	return True, _t("Pagina a fost scoasă din favorite.")


# ---------------------------------------------------------------- navigation data

def stergeDatele(dosare=(DOSAR_DATE, DOSAR_CACHE)):
	"""Clear with browser stopped: cookies, site data, remembered zoom, cache. Returns how many bytes were
	cleared (approximate)."""
	from . import pagina_pastrata
	pagina_pastrata.opreste()
	octeti = 0
	for d in dosare:
		if not os.path.isdir(d):
			continue
		for radacina, _dosare, fisiere in os.walk(d):
			for f in fisiere:
				try:
					octeti += os.path.getsize(os.path.join(radacina, f))
				except OSError:
					pass
		shutil.rmtree(d, ignore_errors=True)
	return octeti


def stergeDateleHbbtv():
	"""Cookies and HbbTV application data (with HbbTV application closed); folders are recreated at the next start.
	Returns how many bytes were cleared (approximate)."""
	return stergeDatele(DOSARE_HBBTV)
