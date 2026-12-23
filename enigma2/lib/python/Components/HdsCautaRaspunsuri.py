# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCautaRaspunsuri.py: answers to frequent problems, in "Search in menu" (CAU0512A, Eduard 05.12.2026 14:40: "a more
# primitive local intelligence system on the receiver to automatically help the user when they cannot find settings, functions").
#
# When the user writes a problem ("no sound ac3", "clock on screen", "youtube mouse"), the search first shows the appropriate
# answer: a short text, the current status read on the receiver (e.g., "The clock on the screen is currently off.") and buttons:
# - "Repair", ONLY where the image already has the fix (a Yes/No setting set to Yes, restoring missing bouquets,
#   time synchronization); no new repair is invented here, nothing touches startup and does not restart;
# - "Open", the screen or row where it is resolved (first target that is in the current menu: requires= and level matter);
# - "Help page" (HdsAjutor), when the help package is installed. Problems
# are the most frequent ones from remote assistants (216 sessions read on 05.12.2026, R/CAU0512A/probleme-dese.md).
#
# Search words: `cuvinte` (Romanian and English) here, and in other languages from the search dictionary (key
# "a:<id>", package hdsatelit-search-dictionary). Answers enter the index as "answer" type entries (see
# HdsCautaSetari.build); the TV opens them with open(), the web page with status() and repair().
# The file does not import anything from enigma2 on load (PC tests read it).


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


# id, title (as the user says it), text (the answer), words (Romanian and English), targets (index keys, the first one that
# exists in the current menu), repair (optional: {"type": "setting", "setting", "value", "button"} / {"type":
# "bouquets"} / {"type": "time"}), help (help page key), verify (optional: a local check that changes the text)
RASPUNSURI = (
	{"id": "ceas_ecran", "titlu": N_("Ceasul nu se vede pe ecran"),
		"text": N_("Arată ora cât urmărești un canal. Ceasul se ascunde în meniuri și în standby."),
		"cuvinte": N_("ceas ora pe ecran colt afisare clock time on screen corner"),
		"tinte": ("s:usage_setup:config.usage.hds_ceas_permanent", "s:hds_ceas_ecran:config.usage.hds_ceas_permanent", "m:usage_setup"),
		"repara": {"fel": "setare", "setare": "config.usage.hds_ceas_permanent", "valoare": True,
			"buton": N_("Pornește ceasul pe ecran")},
		"ajutor": "09-setarile-pe-rand/setari-generale"},
	{"id": "youtube_indicator", "titlu": N_("Indicatorul (mouse-ul) în YouTube TV"),
		"text": N_("În aplicațiile TV, tasta ALBASTRU pornește sau oprește indicatorul, dacă setarea e pornită."),
		"cuvinte": N_("mouse indicator cursor sageata youtube tv aplicatii albastru pointer arrow"),
		"tinte": ("s:usage_setup:config.usage.hds_aplicatii_indicator_tv", "m:usage_setup"),
		"repara": {"fel": "setare", "setare": "config.usage.hds_aplicatii_indicator_tv", "valoare": True,
			"buton": N_("Pornește indicatorul cu ALBASTRU")},
		"ajutor": "09-setarile-pe-rand/setari-generale"},
	{"id": "youtube_exit", "titlu": N_("EXIT închide tot YouTube-ul"),
		"text": N_("Înapoi închide întâi bara de derulare și iese din YouTube doar de pe primul ecran. Când setarea e pornită, EXIT face la fel."),
		"cuvinte": N_("exit inapoi inchide youtube aplicatie back closes app"),
		"tinte": ("s:usage_setup:config.usage.hds_aplicatii_exit_inapoi", "m:usage_setup"),
		"repara": {"fel": "setare", "setare": "config.usage.hds_aplicatii_exit_inapoi", "valoare": True,
			"buton": N_("EXIT revine un pas în aplicații")},
		"ajutor": "09-setarile-pe-rand/setari-generale"},
	{"id": "bara_ecm", "titlu": N_("Informația de decriptare nu apare în bară"),
		"text": N_("Bara canalului poate arăta și un rând cu sistemul de acces, CAID-ul și timpul ECM."),
		"cuvinte": N_("ecm caid decriptare criptare bara informatie encryption info bar"),
		"tinte": ("s:usage_setup:config.usage.hds_bara_ecm", "m:usage_setup"),
		"repara": {"fel": "setare", "setare": "config.usage.hds_bara_ecm", "valoare": True,
			"buton": N_("Arată informația ECM în bară")},
		"ajutor": "02-televizorul-in-direct-si-barele-de-informatii/prima-bara-de-informatii"},
	{"id": "buchete_lipsa", "titlu": N_("Lipsesc canale sau buchete din listă"),
		"text": N_("Receptorul caută buchetele care există pe disc, dar lipsesc din listă, și le pune la loc. Nu șterge nimic."),
		"cuvinte": N_("canale lipsa buchet disparut lista favorite missing channels bouquet lost"),
		"tinte": ("m:default_lists", "m:hds_scanare"),
		"repara": {"fel": "buchete", "buton": N_("Pune la loc buchetele care lipsesc")},
		"ajutor": "08-antena-si-cautarea-canalelor/liste-implicite-de-canale"},
	{"id": "ora_gresita", "titlu": N_("Ora receptorului e greșită"),
		"text": N_("Ora se ia de pe internet (NTP) sau de pe satelit. Poți cere acum o sincronizare."),
		"cuvinte": N_("ora gresita ceas gresit data fus orar wrong time clock date ntp"),
		"tinte": ("m:time_setup",),
		"repara": {"fel": "ora", "buton": N_("Sincronizează ora acum")},
		"ajutor": "09-setarile-pe-rand/data-si-ora"},
	{"id": "sunet_ac3", "titlu": N_("Nu am sunet AC3 / Dolby"),
		"text": N_("Ieșirea sunetului alege dacă AC3 ajunge la televizor ca atare sau transformat în stereo (Downmix)."),
		"cuvinte": N_("sunet ac3 dolby downmix fara sunet canale hd no sound audio"),
		"tinte": ("m:audio_setup",),
		"verifica": "dolby",
		"ajutor": "09-setarile-pe-rand/iesirea-sunetului"},
	{"id": "actualizare", "titlu": N_("Actualizarea nu merge sau cere imagine nouă"),
		"text": N_("Actualizare software caută versiunea nouă și repară singură legătura cu feedul la căutare."),
		"cuvinte": N_("actualizare update upgrade versiune noua imagine noua feed"),
		"tinte": ("m:hds_actualizari",),
		"ajutor": "11-actualizari-siguranta-informatii-si-alimentare/actualizare-software"},
	{"id": "store_gol", "titlu": N_("Magazinul de pluginuri e gol"),
		"text": N_("Pe unele receptoare magazinul apărea gol după Actualizarea 5; actualizarea imaginii aduce reparația."),
		"cuvinte": N_("store magazin gol novaler store gol empty plugins blank"),
		"tinte": ("m:hds_actualizari",),
		"ajutor": "11-actualizari-siguranta-informatii-si-alimentare/actualizare-software"},
	{"id": "extensii", "titlu": N_("O extensie nu se instalează sau nu pornește"),
		"text": N_("Extensiile se instalează din Extensii; cele ale imaginii se repară din Actualizare software."),
		"cuvinte": N_("extensie plugin instalare nu porneste eroare extension install error"),
		"tinte": ("m:plugin_selection", "m:hds_aplicatii"),
		"ajutor": "11-actualizari-siguranta-informatii-si-alimentare/extensii-si-aplicatii"},
	{"id": "youtube", "titlu": N_("YouTube nu merge"),
		"text": N_("YouTube pornește din Aplicații; setările navigatorului aleg felul televizorului folosit."),
		"cuvinte": N_("youtube nu merge video navigator not working"),
		"tinte": ("m:hds_youtube", "m:hds_aplicatii", "m:hds_navigator_setari"),
		"ajutor": "05-hbbtv-navigatorul-web-si-dvb-i/aplicatii"},
	{"id": "iptv", "titlu": N_("Canalele IPTV nu merg"),
		"text": N_("Listele m3u, portalurile și conturile se pun în IPTV; funcțiile IPTV au reconectarea automată."),
		"cuvinte": N_("iptv m3u portal stalker xtream lista canale internet playlist"),
		"tinte": ("m:hds_iptv_setup", "m:hds_iptv_principal", "m:hds_iptv_functii"),
		"ajutor": "05-hbbtv-navigatorul-web-si-dvb-i/iptv-m3u-stalker-xtream"},
	{"id": "piconuri", "titlu": N_("Siglele canalelor (piconurile) lipsesc"),
		"text": N_("Siglele se pun în memorie sau pe stick, de la o adresă sau de pe stick, din ecranul lor."),
		"cuvinte": N_("piconuri sigle logo stick lipsa picons logos missing usb"),
		"tinte": ("m:hds_piconuri",),
		"ajutor": "09-setarile-pe-rand/sigle-canale-piconuri"},
	{"id": "acces", "titlu": N_("Canalele codate rămân negre"),
		"text": N_("Modulul de acces (OSCam, NCam) se alege și se pornește din Acces condiționat."),
		"cuvinte": N_("oscam ncam cam card codate negru softcam emulator encrypted black"),
		"tinte": ("m:cam_setup", "m:hds_acces_ordine", "m:cam_info"),
		"ajutor": "09-setarile-pe-rand/module-de-acces-conditionat"},
	{"id": "wifi", "titlu": N_("Wi-Fi sau internetul nu merge"),
		"text": N_("Rețeaua arată plăcile; pe Wi-Fi, OK deschide direct lista rețelelor."),
		"cuvinte": N_("wifi wireless retea internet lan conexiune network connection"),
		"tinte": ("m:network_setup", "m:hds_internet", "m:hds_wifi_canale"),
		"ajutor": "10-reteaua-si-internetul/conexiunea-la-retea"},
	{"id": "vpn", "titlu": N_("VPN-ul nu se conectează"),
		"text": N_("VPN-ul (WireGuard, OpenVPN) se pune și se pornește din ecranul lui."),
		"cuvinte": N_("vpn wireguard openvpn conectare"),
		"tinte": ("m:hds_vpn",),
		"ajutor": "10-reteaua-si-internetul/vpn"},
	{"id": "motor", "titlu": N_("Motorul antenei, DiSEqC, coordonatele"),
		"text": N_("Rotirea antenei și locul tău (orașul sau coordonatele) se pun în Antenă."),
		"cuvinte": N_("motor diseqc usals coordonate rotire antena satelit dish positioner"),
		"tinte": ("m:hds_antena_rotire", "m:hds_antena_locul", "m:hds_antena_tuner"),
		"ajutor": "08-antena-si-cautarea-canalelor/rotirea-antenei"},
	{"id": "scanare", "titlu": N_("Caut canale noi"),
		"text": N_("Scanarea caută canalele pe satelit, cablu sau terestru; listele gata făcute se pun din Liste implicite."),
		"cuvinte": N_("scanare cautare canale noi satelit transponder scan channels"),
		"tinte": ("m:hds_scanare", "m:default_lists"),
		"ajutor": "08-antena-si-cautarea-canalelor/scanare"},
	{"id": "canal_negru", "titlu": N_("Un canal rămâne negru, fără imagine"),
		"text": N_("Pe ecranul negru receptorul explică de ce (fără semnal, criptat, canal mutat)."),
		"cuvinte": N_("canal negru fara imagine ecran negru no picture black screen"),
		"tinte": ("s:usage_setup:config.usage.hds_ecran_negru", "m:service_info_screen"),
		"ajutor": "02-televizorul-in-direct-si-barele-de-informatii/ecranul-negru-cu-explicatii"},
	{"id": "subtitrari_traduse", "titlu": N_("Subtitrări traduse în limba mea"),
		"text": N_("Traducerea subtitrărilor alege serviciul și limba; limba preferată a subtitrărilor se pune separat."),
		"cuvinte": N_("traducere subtitrari limba translate subtitles"),
		"tinte": ("m:hds_traducere_subtitrari", "m:hds_piste_limbi"),
		"ajutor": "04-teletext-si-subtitrari/traducerea-subtitrarilor"},
	{"id": "limba", "titlu": N_("Schimb limba meniului sau a sunetului"),
		"text": N_("Limba meniului se alege în Limba interfeței; limbile sunetului și subtitrărilor, în ecranul lor."),
		"cuvinte": N_("limba meniului limba sunetului limba engleza language menu audio"),
		"tinte": ("m:language_setup", "m:hds_piste_limbi"),
		"ajutor": "09-setarile-pe-rand/limba-interfetei"},
	{"id": "lent", "titlu": N_("Receptorul merge greu sau se blochează"),
		"text": N_("Paznicul repornește interfața blocată; modul procesorului și curățenia pot ajuta."),
		"cuvinte": N_("lent greu blocat se blocheaza lentoare slow freeze hang"),
		"tinte": ("m:hds_paznic", "m:hds_procesor", "m:hds_cleanup_wizard"),
		"ajutor": "11-actualizari-siguranta-informatii-si-alimentare/paznicul-receptorului"},
	{"id": "ftp_parola", "titlu": N_("Parola pentru FTP sau SSH"),
		"text": N_("Parola receptorului (root) se pune în Acces SSH; aceeași merge la FTP."),
		"cuvinte": N_("parola ftp ssh root telnet password"),
		"tinte": ("m:hds_acces_ssh",),
		"ajutor": "10-reteaua-si-internetul/acces-ssh"},
	{"id": "cec", "titlu": N_("Televizorul să pornească odată cu receptorul (HDMI-CEC)"),
		"text": N_("HDMI-CEC face ca televizorul să pornească și să se oprească odată cu receptorul; se pornește din ecranul lui."),
		"cuvinte": N_("hdmi cec televizor porneste anynet simplink tv on"),
		"tinte": ("m:hds_standby_tv",),
		"ajutor": "09-setarile-pe-rand/standby-si-televizorul"},
	{"id": "afisaj", "titlu": N_("Afișajul din față"),
		"text": N_("Lumina și ce arată afișajul din față se aleg în ecranul lui."),
		"cuvinte": N_("afisaj lcd display front luminozitate brightness"),
		"tinte": ("m:hds_afisaj", "m:video_lcd_setup", "m:lcd_setup"),
		"ajutor": "09-setarile-pe-rand/afisajul-din-fata"},
)

TITLU_DRUM = N_("Răspuns rapid")


def _tr(text):
	if not text:
		return text or ""
	try:
		import builtins
		f = builtins.__dict__.get("_")
		return f(text) if f else text
	except Exception:
		return text


def dupaId(ident):
	for r in RASPUNSURI:
		if r["id"] == ident:
			return r
	return None


def _element(cale, config=None):
	from Components.HdsCautaSetari import element
	return element(cale, config)


def tinta(intrare):
	"""The index entry the answer leads to (first target in the current menu, chosen when building the index), or None."""
	return (intrare.date or {}).get("tinta")


def _dolbyLipsa():
	try:
		from Components import HdsSunet
		return bool(HdsSunet.faraDolby())
	except Exception:
		return False


def stare(r, config=None):
	"""{"text": the answer with current status, "repair": button text or "" (only when the repair has something to do)}."""
	text = _tr(r["text"])
	buton = ""
	rep = r.get("repara")
	if rep and rep["fel"] == "setare":
		el = _element(rep["setare"], config)
		if el is not None:
			try:
				gata = el.value == rep["valoare"]
			except Exception:
				gata = False
			if gata:
				text += " " + _tr("Setarea e deja pornită.")
			else:
				text += " " + _tr("Setarea e oprită acum.")
				buton = _tr(rep["buton"])
	elif rep:
		buton = _tr(rep["buton"])
	if r.get("verifica") == "dolby" and _dolbyLipsa():
		text += " " + _tr("Pe acest receptor decodorul Dolby nu e încărcat: actualizarea imaginii aduce reparația.")
	return {"text": text, "repara": buton}


def repara(r, config=None, laGata=None):
	"""Starts answer repair. (started, message); laGata(message) comes later for repairs running in the background
	(bundles). Only repairs that the image already has."""
	rep = r.get("repara")
	if not rep:
		return False, _tr("Aici nu e nimic de reparat automat.")
	if rep["fel"] == "setare":
		el = _element(rep["setare"], config)
		if el is None:
			return False, _tr("Setarea nu există pe acest receptor.")
		try:
			el.value = rep["valoare"]
			el.save()
			from Components.config import configfile
			configfile.save()
		except Exception as e:
			return False, _tr("Setarea nu s-a putut schimba (%s).") % e
		return True, _tr("Gata, am pornit setarea.")
	if rep["fel"] == "ora":
		try:
			from Components import HdsCeas
			return HdsCeas.sincronizeazaAcum()
		except Exception as e:
			return False, _tr("Sincronizarea nu a pornit (%s).") % e
	if rep["fel"] == "buchete":
		try:
			from Components import HdsReparaBuchete

			def gata(rez):
				if laGata is not None:
					if rez is None:
						laGata(HdsReparaBuchete.mesaj_web() or _tr("Lista nu s-a putut repara. Nu am șters niciun buchet."))
					else:
						laGata(HdsReparaBuchete.mesaj(rez) or _tr("Nu lipsește niciun buchet din listă."))
			if not HdsReparaBuchete.cerere(la_gata=gata):
				return False, _tr("Lista de canale e ocupată acum (editor, import sau altă reparație). Încearcă puțin mai târziu.")
			return True, _tr("Caut buchetele care lipsesc...")
		except Exception as e:
			return False, _tr("Reparația nu a pornit (%s).") % e
	return False, _tr("Aici nu e nimic de reparat automat.")


def paginaAjutor(r):
	"""Help page number of the answer, when the help package is installed; otherwise None."""
	if not r.get("ajutor"):
		return None
	try:
		from Components import HdsAjutor
		return HdsAjutor.index_cheie(r["ajutor"]) if HdsAjutor.instalat() else None
	except Exception:
		return None


def deschide(sesiune, intrare, laInchidere=None, config=None):
	"""Answer window on TV: text with status and buttons (Repair, Open, Help page)."""
	from Screens.MessageBox import MessageBox
	r = intrare.date["raspuns"]
	s = stare(r, config)
	alegeri = []
	if s["repara"]:
		alegeri.append((s["repara"], "repara"))
	dinta = tinta(intrare)
	if dinta is not None:
		alegeri.append((_tr("Deschide: %s") % dinta.titlu, "deschide"))
	pagina = paginaAjutor(r)
	if pagina is not None:
		alegeri.append((_tr("Pagina de ajutor"), "ajutor"))
	alegeri.append((_tr("Închide"), None))

	def ales(raspuns=None):
		if raspuns == "repara":
			def tarziu(mesaj):
				try:
					from Tools.Notifications import AddPopup
					AddPopup(mesaj, MessageBox.TYPE_INFO, 10, "HdsCautaRaspuns")
				except Exception:
					pass
			ok, mesaj = repara(r, config, laGata=tarziu)
			sesiune.openWithCallback(lambda *a: laInchidere and laInchidere(), MessageBox, mesaj,
				MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR, timeout=8)
			return
		if raspuns == "deschide" and dinta is not None:
			from Components import HdsCautaSetari
			HdsCautaSetari.deschide(sesiune, dinta, laInchidere=laInchidere, config=config)
			return
		if raspuns == "ajutor" and pagina is not None:
			try:
				from Screens.HdsAjutor import HdsAjutorPagina
				sesiune.openWithCallback(lambda *a: laInchidere and laInchidere(), HdsAjutorPagina, pagina)
				return
			except Exception:
				pass
		if laInchidere is not None:
			laInchidere()

	return sesiune.openWithCallback(ales, MessageBox, s["text"], MessageBox.TYPE_YESNO, list=alegeri,
		titlu=_tr(r["titlu"]))
