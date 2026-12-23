# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistenta.py: "Remote assistance", version 1, for anyone. Disabled by default; it runs nothing, no keys, no links
# until the user starts it: Menu > Settings > Remote assistance (Screens/HdsAsistenta.py screen: choose duration
# and press Start; INFO shows the terms) or from the /assistance web page (same page). A single
# logic for the receiver and for the web. The model comes from Tools.HardwareInfo,
# the version from the tester program, without requiring enrollment in the
# program. From 0.6.21, the receiver fingerprint is also sent,
# and for a registered beta tester, the enrollment (8 digits) and the name (_who, stated in the info: TEXT_CINE)
# are sent, so the team knows who is requesting help.
#
# How it works (no tunnel, no shell): after consent, the receiver registers via HTTPS to the HD Satelit server, receives a 6-digit
# code, and asks every few seconds if there is a request. The code remains internal, between the receiver, the server, and
# the team (the server sends the team a notification with it and "How can we help you?"); it is not shown to the user anywhere.
# A request is only one from the fixed catalog (Components/HdsAsistentaCatalog.py), SIGNED with our key; the public key
# stays in the package (CHEI_ASISTENTA), it does not come from the server, so a compromised server cannot request
# anything. Each request and response appears on the user's screen (session log) and on the web. Only the temporary session
# folder (log) and its status file (STARE_FISIER) are written to the receiver, both deleted at shutdown, and (from 0.6.21)
# the copy of the settings made when the team enters (DOSAR_COPIE, "Restore as it was", remains after shutdown). Duration: chosen
# by the user on the home page and on the web (DURATE_MIN: 2 hours, default, 24 hours, a week, a month, permanent) and
# changed anytime while it is on (schimbaDurata, counted from then; the server finds out the new time via POST duration); the
# team enters anytime while it is on and the server keeps the request pending. It stops anytime (a key, web page, web
# banner) and automatically at the end of the chosen duration (never at "permanent").
#
# Signed request: the EXACT bytes of the JSON {"args":[...],"id":...,"n":...,"op":...,"seq":N} (sorted keys, no spaces), signed
# on PC with the operator key, stored verbatim on the server, verified here with Components/HdsSemnatura.verify
# (scope "assistance-request"), then parsed. The receiver refuses: id != session id, seq <= last seen, op outside the
# catalog, arguments that fail the pattern. No timestamp on the receiver clock (session id + seq are enough against
# replaying an old request).
#
# Thread: registration, server polling, and operation execution run on a separate thread so as not to block the interface; the server
# is polled frequently (PAS_INTREBARE_S) when there is something to do and rarely (PAS_RAR_S) after ACTIV_S without anything,
# so that assistance turned on for a month or permanently does not load the network. The session state (id, secret from the server,
# end time) stays in STARE_FISIER, on disk: after a restart of the interface OR the entire receiver, mytest.py resumes the thread
# with the same duration and same end time, and the sign reappears (nothing started by default: the file exists only as long as the
# user has turned it on). The top part imports nothing from enigma2: the tests on the PC provide their HTTP layer (_NETWORK) and
# clock (_now, _wallClock).

import base64
import gzip
import hashlib
import json
import os
import re
import shutil
import errno
import sys
import threading
import time

from Components import HdsAsistentaCatalog as Catalog
from Components import HdsAsistentaBroker as Broker
from Components import HdsTransportRezerva as TransportRezerva

try:
	from Components import HdsSemnatura
except Exception:
	HdsSemnatura = None


# ---------------------------------------------------------------- our keys and server

# public keys HD Satelit (Ed25519) used to sign Assistance requests; they come in the package, change via update
# (a new key or a revocation = one line here). The private part of the operator key stays only on the team's
# computer (tools/assistance/fa_chei_operator.py), never in the repository, in the image, or on the server.
CHEI_ASISTENTA = (
	("2b7f1de656d7370f", "1725406d53f66fbc6a78f2d461e42786d4da33b698cd467f7afd4318c1664291", "principala"),
)
REVOCATE_ASISTENTA = ()
SCOP_CERERE = "asistenta-cerere"

SERVER = "https://stb.hdsatelit.com/asistenta/v1/"
# session log (in memory and here; cleared on shutdown)
DOSAR_SESIUNE = "/tmp/hds-asistenta"
# state of the started session (id, secret from server, duration, end time), 0600, so that assistance started
# for a long time or permanently remains on after receiver reboot; cleared on shutdown
DOSAR_STARE = "/home/root/hds-asistenta"
STARE_FISIER = os.path.join(DOSAR_STARE, "stare.json")
REZERVA_STARE_OCTETI = 256 * 1024
CIORNA_INCEPUT_FISIER = os.path.join(DOSAR_STARE, "cerere-inceput.json")
# team conclusions (op "conclusions"): the latest received, with time and session; they remain after shutdown so
# the user can reread them (assistance screen and web page); each new conclusion replaces the previous one
CONCLUZII_FISIER = os.path.join(DOSAR_STARE, "concluzii.json")
CONCLUZII_MAX = 2000
# “Restore previous settings” (0.6.21): copy of settings (Components/HdsCopieSetari.fa_copia) made once per session, when the
# team enters ("connected" state), before the first request, here in the receiver memory (outside DOSAR_STARE). Only one
# assistance copy per receiver: the entire folder is deleted before a new one. It remains after shutdown so the user can restore
# settings anytime (assistance screen and web page); restoration is performed by enigma2.sh
# (HdsCopieSetari.startup, which verifies the entire copy) upon interface reboot. Packages installed or removed during the session
# are NOT included in v1: the team removes them using op "uninstall".
DOSAR_COPIE = "/home/root/hds-asistenta-copie"
# 0.7.7 (assistance 594572: user pressed Blue 3 minutes after Start, before the team changed anything; interface rebooted
# and restored the copy made right then, to no avail). The copy from the team's entry is accompanied by this mark (in
# DOSAR_COPIE, written before the copy), and the first control request of the session (keys, text, zap, a setting, an
# installation, an uninstallation, a reboot) deletes it before running (_removeMark). As long as the mark exists, "Restore
# previous settings" does not appear and cannot be requested: Blue on the assistance screen and home page, the card on the
# web page (all via stareCopie) and cerePunereaInapoi. A copy without a mark (made before 0.7.7) remains as before. The
# mark stays next to the copy, so it remains after shutdown, and the next session's copy puts it back.
SEMN_FARA_SCHIMBARI = "fara-schimbari"
IMAGE_VERSION = "/etc/image-version"

PROTOCOL = 1
# version of the information text shown to the user (written in the first line of the session log); changes along with it.
# Current rule: all menus are visible; account values do not go to the team. v8 (0.6.21): the
# information also says what _who (TEXT_CINE) sends. v10 (0.7.8):
# TEXT_DURATE says the user chooses the duration (from 2 hours to permanent) and can change it while it is running
VERSIUNE_TEXT = 10
# durations chosen by the user (minutes), the only ones shown on the home page, assistance screen, and web: 2 hours (default),
# 24 hours, one week, one month, permanent (DURATA_PERMANENTA: endless, until the user stops it)
DURATA_PERMANENTA = 0
DURATE_MIN = (120, 1440, 10080, 43200, DURATA_PERMANENTA)
DURATA_IMPLICITA_MIN = 120
# received even from the past (a session resumed from an old state file, an old web page): both 12 hours (0.6.12-0.7.7)
# and those up to 0.6.11 (30 minutes, one hour, 4 hours); the server receives them all
DURATE_PRIMITE = DURATE_MIN + (30, 60, 240, 720)
# B: full assistance (readings, tests, and control: remote control keys, text in fields, settings, channels,
# feed installations, reboot), the only one started from 0.6.16 (reading without control is for the Beta tester
# program); A ("readings only") remains only for a session resumed from an old state file
NIVELE = ("A", "B")
NIVEL_PORNIRE = "B"
PAS_INTREBARE_S = 3                    # how often the server asks if there is anything to do
PAS_RAR_S = 30                         # how often, after ACTIV_S without any request (assistance running for a long time)
ACTIV_S = 10 * 60
TIMP_CERERE_S = 20
# How long the session loop waits for a team request (AS53, assistance 594572, TODO 16.11 17:30: receiver went silent immediately
# after a request, and the team could not know if it hung on it or lost the network). The request runs on its own thread; after
# the timeout, the team receives "(timeout ...)" and the loop continues, and the late response of the request is no longer
# sent. Readings have their own 10-50 s timeouts in the broker; opkg has TERMEN_OPKG_S; command, question, and live image
# state their own duration (their argument), so their timeout is that plus TERMEN_CERERE_MARJA_S.
TERMEN_CERERE_S = 180
TERMEN_CERERE_MARJA_S = 60
OPERATII_OPKG = ("instaleaza", "dezinstaleaza", "repara-actualizarea", "repara-buchetele")
# op -> (position of the argument with seconds, its value when missing)
ARGUMENT_DURATA = {"comanda": (1, Broker.TERMEN_COMANDA_S), "intrebare": (2, 180), "imagine-vie": (0, 5)}
RASPUNS_SERVER_MAX = 512 * 1024
BUCATA = 832  # Also accept slices from the first relay with resume support.
BUCATA_SCURTA = 300
TIMP_SONDAJ_S = 5
PAUZA_BUCATI_S = 60
TIMP_DNS_PORNIRE_S = 2
TIMP_HTTPS_PORNIRE_S = 3
# a jump of the wall clock relative to the monotonic one greater than this between two readings also moves the session end time
# (Session._followClock)
SALT_CEAS_S = 2
# mytest.py calls laIesire on normal exit. A missing exit record alone cannot distinguish a crash from a reboot.
# Use the kernel boot ID and launcher exit record when available. The directory is a legacy fallback.
# POST inchide carries the ordered history in "reluari" and a short ASCII summary in "motiv".
CAUZE_IESIRE = {1: "oprirea receptorului", 2: "repornirea receptorului", 3: "repornirea interfetei",
	5: "eroare la pornire", 42: "actualizare"}
CAUZA_CADERE = "cadere a interfetei"
CAUZA_FARA_IESIRE = "receptor repornit fara iesire"
CAUZA_NECUNOSCUTA = "necunoscut"
RELUARI_MAX = 10
MOTIV_MAX = 60
# when the state file remained after the deadline (interface or receiver stopped until after the chosen end): POST closes on a
# separate thread, with retries while the network is not yet up (seconds between retries)
PAUZE_INCHIDE_S = (10, 20, 30)

# session states
OPRIT, VERIFICARE, INREGISTRARE, ASTEAPTA, CONECTAT, SE_OPRESTE = (
	"oprit", "verificare", "inregistrare", "asteapta", "conectat", "se-opreste")


def _jurnal(text):
	print("[HdsAsistenta] %s" % text)


def _t(text):
	# empty text remains empty: gettext gives the catalog header (Project-Id-Version ...) for "", which ended up as a startup
	# error on the stopped assistance screen and web page (stare(), ERORI_PORNIRE.get(..., ""))
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def N_(text):
	"""Marker for xgettext (--keyword=N_): texts are translated upon use."""
	return text


TIMP_ASTEAPTA_INTERNET_S = 300
PAS_ASTEAPTA_INTERNET_S = 10
TEXT_ASTEAPTA_INTERNET = N_("Waiting for internet. I will retry automatically...")
TEXT_OPTIUNE_INTERNET = N_("Wait up to five minutes for internet when starting assistance")
# PZR0512A (05.12.2026, assistance server blocked 16:43-17:45): when our server does not respond at startup (after DNS worked), the
# session no longer stops with "check internet", so the user doesn't press again and leave another session on the server (one
# receiver left 22), but remains the same and retries on its own, rarely and increasingly rarely, at most TIMP_ASTEAPTA_SERVER_S,
# with the same random number; a new press on Start finds assistance running ("Assistance is already running.").
TIMP_ASTEAPTA_SERVER_S = 600
PAS_ASTEAPTA_SERVER_S = 10
PAS_ASTEAPTA_SERVER_MAX_S = 120
TEXT_ASTEAPTA_SERVER = N_("Serverul HD Satelit nu răspunde încă. Reîncerc singur, nu trebuie să faci nimic...")
NONCE_REFOLOSIT_S = 900
_nonceRatat = [None, 0]     # [nonce, monotonic clock] of the last record left without response
_lacatNonce = threading.Lock()


def _noteazaNonce(ses, nonce, numai_daca=None):
	"""_nonceMissed: missed nonce (reused by the next startup) or None (succeeded / refused). A session stopped in the meantime (its
	thread finishes the request after Stop) no longer changes anything over the new startup. numai_daca: deletes only this number."""
	if ses._stop.is_set():
		return
	with _lacatNonce:
		if numai_daca is not None and _nonceRatat[0] != numai_daca:
			return
		_nonceRatat[:] = [nonce, _acum()] if nonce else [None, 0]


def setareAsteaptaInternet():
	from Components.config import config, ConfigYesNo
	if not hasattr(config.misc, "hds_asistenta_asteapta_internet"):
		config.misc.hds_asistenta_asteapta_internet = ConfigYesNo(default=False)
	return config.misc.hds_asistenta_asteapta_internet


def asteaptaInternet():
	try:
		return bool(setareAsteaptaInternet().value)
	except Exception:
		return False


def salveazaAsteaptaInternet(valoare):
	from Components.config import configfile
	optiune = setareAsteaptaInternet()
	optiune.value = bool(valoare)
	optiune.save()
	configfile.save()


TEXT_VERIFICA = N_("Se verifică legătura pentru asistență...")
TEXT_SETARI_INTERNET = N_("Setările de internet")
ERORI_PORNIRE = {
	"retea": N_("Asistența nu poate porni: receptorul nu are internet. "
		"Verifică setările rețelei."),
	"cablu": N_("Asistența nu poate porni: cablul de rețea nu este conectat. "
		"Verifică și routerul."),
	"wifi": N_("Asistența nu poate porni: receptorul nu este conectat la Wi-Fi. "
		"Verifică rețeaua Wi-Fi și parola."),
	"dns": N_("Asistența nu poate porni: receptorul nu poate afla "
		"adresa stb.hdsatelit.com (DNS). "
		"Verifică setările de internet."),
	"server": N_("Asistența nu poate porni: serverul HD Satelit are o problemă temporară. "
		"Încearcă din nou mai târziu."),
	"internet": N_("Asistența nu poate porni: receptorul nu ajunge la serverul HD Satelit. "
		"Verifică internetul și încearcă din nou."),
	"https": N_("Asistența nu poate porni: legătura sigură HTTPS a fost refuzată. "
		"Verifică data și ora receptorului; dacă sunt corecte, încearcă mai târziu."),
	"refuz": N_("Asistența nu poate porni: serverul HD Satelit a refuzat cererea. "
		"Încearcă din nou mai târziu."),
}


# Information, the same on TV and web: team access, account protection, data retention, and stopping.
INFORMARE = N_(
	"Asistența de la distanță îi lasă pe oamenii de la HD Satelit să vadă, prin internet, starea tehnică a "
	"receptorului tău, ca să găsească și să repare mai repede defectele imaginii pe modelul tău.\n"
	"\n"
	"Este numai pentru cine vrea să ne ajute. Nu e nevoie de ea ca receptorul să meargă. Este oprită până o "
	"pornești tu, de fiecare dată din nou.\n"
	"\n"
	"Cum merge: receptorul tău întreabă serverul HD Satelit, printr-o legătură criptată, dacă avem o cerere "
	"pentru el. Asistența e completă: echipa HD Satelit vede ecranele, setările și imaginea canalului și poate "
	"controla receptorul prin toate meniurile, inclusiv cele ale modulelor de acces. Poți opri "
	"oricând.\n"
	"\n"
	"Cât timp e pornită vezi un semn pe ecran. O oprești oricând de aici sau din pagina web, iar după timpul ales "
	"se oprește singură.\n"
	"\n"
	"Ce date ajung la noi: modelul și versiunea receptorului, țara, ora și durata sesiunii și răspunsurile la "
	"cererile din jurnal (jurnalele pot arăta, între altele, ce canale s-au deschis și când). Nu păstrăm adresa "
	"ta de internet. Putem citi setările cartelelor de acces și fișierele tale. Datele stau pe "
	"serverul nostru (Hetzner, Germania; legătura trece prin Cloudflare) 30 de zile, apoi se șterg. Le folosim "
	"numai ca să reparăm imaginea și nu le dăm altora.\n"
	"\n"
	"Operatorul datelor: Monea Eduard (HD Satelit), contact@hdsatelit.com. Ne poți cere oricând să vezi sau să "
	"ștergem datele sesiunii tale. Folosește funcția numai dacă ai cel puțin 16 ani sau ai acordul unui părinte.")


# about duration, placed after the "How long it is running..." paragraph of the information (on web and receiver): user chooses duration
# on the home page (DURATE_MIN) and changes it while it runs (schimbaDurata)
TEXT_DURATE = N_("Tu alegi cât timp e pornită, de la 2 ore până la permanent, și poți schimba durata cât merge. O "
	"oprești oricând, de pe receptor sau din pagina web. Până atunci, echipa poate intra oricând.")

# who asks for help (from 0.6.21, _who): placed after the "What data reaches us..." paragraph of the information,
# before the data operator (on web and receiver); same words about fingerprint as the testers' note (NOTA_SCURTA)
TEXT_CINE = N_("Ca să știm ce receptor cere ajutor, trimite și o amprentă calculată din placă, aceeași ca la "
	"programul de beta testeri (din ea nu se pot afla adresa MAC sau seria). Dacă ești beta tester, trimite și "
	"numele dat la înscriere sau, fără el, numele tău public.")

# Unique rule for startup, information, and web page.
TEXT_CUM_MERGE = N_(
	"Echipa HD Satelit vede ecranele, setările și imaginea canalului și poate controla receptorul prin toate meniurile. "
	"Poți opri oricând.")


def textInformare():
	parti = _t(INFORMARE).split("\n\n")
	parti.insert(min(4, len(parti)), _t(TEXT_DURATE))
	# before the last paragraph (data operator), so after "What data reaches us..."
	parti.insert(max(len(parti) - 1, 0), _t(TEXT_CINE))
	return "\n\n".join(parti)


# Home page (on receiver and web): only short line TEXT_SCURT, pre-checked line TEXT_ACCEPT, and Start. Full
# terms and conditions (textTermeni) open on request: OK on the line (receiver) or link in the sentence (web).
TEXT_SCURT = TEXT_CUM_MERGE
# top bar (and web page) while the team works: after ANY request, not just after keys (orion_bilo, LinuxSat, 14.11.2026:
# waited 20 minutes without knowing we were working, because the team was only reading)
TEXT_LUCREAZA = N_("HD Satelit lucrează acum pe receptorul tău")
# how long the "working now" bar remains after the last request (seconds): team reads a response and sends the next request in
# a few minutes; 3 minutes covers the reading without "working" remaining long after the team has stopped
LUCREAZA_S = 180
# after team conclusions (op "conclusions"), until another request: user finds out we finished and what follows; on
# the one-line bar (centered, no break), so no longer than TEXT_BANDA_PANA / TEXT_BANDA_PERMANENT (otherwise the
# ends are cut, i.e., the path to stop); the entire sentence is in the conclusions window
TEXT_TERMINAT_PANA = N_("HD Satelit a terminat. Se oprește la %s")
TEXT_TERMINAT_PERMANENT = N_("HD Satelit a terminat. Oprește când vrei")
# in the conclusions window, while the session is still running (Red stops it right from there) and after it has stopped
TEXT_ROSU_OPRESTE = N_("Roșu: oprești asistența acum.")
TEXT_OPRITA_GATA = N_("Asistența s-a oprit. Nu mai ai nimic de făcut.")
# 0.7.8 (CR4, Eduard 18.11 17:25, assistance 605562): the user who stops assistance receives the confirmation, thanks, and
# conclusions so far in the middle of the screen (conclusions window, Screens/HdsAsistentaSemn); same message on the web
TEXT_OPRITA_DE_OM = N_("Asistența s-a oprit la cererea ta. Mulțumim!")
TEXT_FARA_CONCLUZII = N_("Echipa nu a ajuns încă la concluzii.")
# on-screen announcement when the session stops without the user (team closed it or time passed), after the team entered
TEXT_SFARSIT_ECHIPA = N_("Echipa HD Satelit a terminat și a închis asistența. Nu mai ai nimic de făcut.")
TEXT_SFARSIT_TIMP = N_("Asistența s-a oprit singură: s-a terminat timpul ales. Nu mai ai nimic de făcut.")
# on the assistance screen, under "Running until ...", while connected and the team is not working now: quick stops fell into
# the gap after the greeting, when the screen showed only the log; without a time promise (team can enter even after an hour),
# with a key that exits the screen without stopping it (Red stops it). Pair on the web: asistenta_web, "conectatNota"
TEXT_CONECTAT = N_("Echipa se uită imediat ce poate. Poți ieși cu EXIT, asistența rămâne pornită.")
TEXT_ACCEPT = N_("Accept termenii și condițiile")
TEXT_TERMENI = N_("Termenii și condițiile")
TEXT_FARA_BIFA = N_("Fără bifă, asistența nu pornește.")
TEXT_NIVEL = TEXT_CUM_MERGE
TEXT_ACORD = N_("Când apeși Start, confirmi că ești de acord cu aceste condiții și că ai cel puțin 16 ani sau "
	"acordul unui părinte.")


def textTermeni():
	"""Full text of terms and conditions (scrolling window on receiver and web): information, level, and
	what Start confirms (age)."""
	return "\n\n".join((textInformare(), _t(TEXT_ACORD)))


# "How can we help you?": optional, on the home screen and web page. The chosen key (closed list, same as on server:
# tools/assistance/asistenta_lib.NEEDS) and a line of free text are sent to the server along with the registration and reach
# the team's announcement; without choice and without text, the request is exactly the previous one. NEVOIE_NIMIC ("")
# is the default choice: user presses Green and starts, without extra steps.
NEVOIE_NIMIC = ""
NEVOI = (
	("wifi", N_("Wi-Fi și rețea")),
	("imagine", N_("Imaginea sau sunetul")),
	("canale", N_("Canale și scanare")),
	("pornire", N_("Pornirea receptorului")),
	("altceva", N_("Altceva")),
)
TEXT_NEVOIE_NIMIC = N_("Nimic anume")
DETALII_MAX = 200
# control and formatting characters (and those that reverse writing direction): do not go to the server
_FARA_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\ufff0-\ufffb"
	r"\ud800-\udfff]")


def alegeriNevoie():
	"""[(key, translated text)] for the home screen and web page; the first is "nothing specific" (default)."""
	return [(NEVOIE_NIMIC, _t(TEXT_NEVOIE_NIMIC))] + [(cheie, _t(text)) for cheie, text in NEVOI]


def curataNevoie(nevoie, detalii):
	"""(key, text) ready to send: a key outside the list becomes NEVOIE_NIMIC; text: white spaces (and new
	lines) become a space, no control or formatting characters, gathered spaces, at most DETALII_MAX signs."""
	cheie = nevoie if isinstance(nevoie, str) and nevoie in dict(NEVOI) else NEVOIE_NIMIC
	if isinstance(detalii, bytes):
		detalii = detalii.decode("utf-8", "replace")
	text = detalii if isinstance(detalii, str) else ""
	text = "".join(" " if ch.isspace() else ch for ch in text[:DETALII_MAX * 4])
	text = " ".join(_FARA_CONTROL.sub("", text).split())[:DETALII_MAX].strip()
	return cheie, text


# durations with names (the rest in hours or minutes; 1440 = "24 hours", as the user chooses it)
TEXTE_DURATE = {
	DURATA_PERMANENTA: N_("permanent"),
	10080: N_("o săptămână"),
	43200: N_("o lună"),
}
# times from 20 upwards (in Romanian "24 hours"); the "24 hours" msgid is taken from the clock format (HdsAfisajDate)
TEXT_ORE_DE = N_("%d de ore")


def textDurata(minute):
	minute = int(minute)
	if minute in TEXTE_DURATE:
		return _t(TEXTE_DURATE[minute])
	if minute < 60:
		return _t("%d minute") % minute
	ore = minute // 60
	if ore == 1:
		return _t("o oră")
	if ore % 100 >= 20 or ore % 100 == 0:
		return _t(TEXT_ORE_DE) % ore
	return _t("%d ore") % ore


def alegeriDurata():
	"""[(minutes, translated text)] for the home page, assistant screen, and web page: DURATE_MIN only, in
	order, 2 hours (default) first."""
	return [(m, textDurata(m)) for m in DURATE_MIN]


# until it is on, on the assistant screen and in web (TEXT_PORNITA_*) and in the top bars (TEXT_BANDA_*)
TEXT_PORNITA_PANA = N_("Pornită până la %s.")
TEXT_PORNITA_PERMANENT = N_("Pornită, fără sfârșit; o poți opri oricând.")
TEXT_BANDA_PANA = N_("Asistență de la distanță pornită până la %s")
TEXT_BANDA_PERMANENT = N_("Asistență de la distanță pornită, fără sfârșit")


def oraSfarsit(moment):
	"""End date and time, short ("DD.MM, HH:MM"), in receiver time."""
	return time.strftime("%d.%m, %H:%M", time.localtime(moment))


def textPana(ses, banda=False):
	"""Until the session is on: "On until DD.MM, HH:MM." or, if permanent, "On, no end; you can
	stop it anytime." (bar=True: top bar texts)."""
	if not getattr(ses, "id", True):
		return _t("Se oprește...") if ses.stare == SE_OPRESTE else _t(
			TEXT_ASTEAPTA_SERVER if getattr(ses, "_asteapta_server", False) else
			TEXT_ASTEAPTA_INTERNET if getattr(ses, "_asteapta_internet", False) else TEXT_VERIFICA)
	if ses.permanenta():
		return _t(TEXT_BANDA_PERMANENT if banda else TEXT_PORNITA_PERMANENT)
	if getattr(ses, "_pauza_server_mono", None) is not None:
		ses.ramasS()
	pana = ses.pana_la_ora if ses.pana_la_ora is not None else _oraPerete() + ses.durata_min * 60
	return _t(TEXT_BANDA_PANA if banda else TEXT_PORNITA_PANA) % oraSfarsit(pana)


def drumMeniu(scurt=False):
	"""Path on the receiver to the screen (for the on-screen sign and web page), in the receiver's language: "Remote
	assistance" row in Settings, for everyone. Short remains for whoever gives it (the path is the same)."""
	return " > ".join(_t(p) for p in ("Menu", "Settings", "Asistență de la distanță"))


# why a session stopped, in plain language (the "stopped (...)" row in the log); keys are the reasons from the code. The user stops
# it from three places on the receiver (Red on the assistant screen, Red in the conclusion window, "Stop assistance" at a password):
# the key indicates the location (the "stopped:" row in the interface log and POST close), the text remains "human-readable"
MOTIVE_OPRIRE = {
	"de om": N_("de om"),
	"de om (ecran)": N_("de om"),
	"de om (concluzii)": N_("de om"),
	"de om (avertisment)": N_("de om"),
	"de om (web)": N_("din pagina web"),
	"fara-server": N_("serverul nu răspunde"),
	"inregistrare-refuzata": N_("înregistrare refuzată"),
	"termen": N_("s-a terminat timpul ales"),
	"respins": N_("cererea a fost respinsă"),
	"inchis": N_("cererea a fost închisă"),
	"expirat": N_("s-a terminat timpul ales"),
}

# where a session started from, in user-friendly terms ("started (...)" line in the log); keys are de_la values
ORIGINI = {
	"televizor": N_("de pe receptor"),
	"web": N_("din pagina web"),
}


def textMotiv(motiv):
	"""Stop reason for the log: its translated text, otherwise (error: ...) the word "error" translated and the name."""
	if motiv in MOTIVE_OPRIRE:
		return _t(MOTIVE_OPRIRE[motiv])
	# AST8: "human (screen): finished" (why the user stopped it, for the team): the user sees "human" for everything
	if motiv.split(": ", 1)[0] in MOTIVE_OPRIRE:
		return _t(MOTIVE_OPRIRE[motiv.split(": ", 1)[0]])
	if motiv.startswith("eroare: "):
		return "%s: %s" % (_t("eroare"), motiv[len("eroare: "):])
	return motiv


def sfatVpnEsec(motiv):
	"""RUA1312A: VPN advice after a start that didn't reach the server, for a receiver in Russia or with the menu in Russian
	(Components/HdsAsistentaRusia); "" otherwise. Do not discard."""
	try:
		from Components import HdsAsistentaRusia as Rusia
		return Rusia.textVpn() if Rusia.pentruEsec(motiv) else ""
	except Exception as e:
		_jurnal("sfatul VPN: %r" % (e,))
		return ""


def textEroarePornire(motiv):
	"""Start error for screen and web (ERORI_PORNIRE), with VPN advice below when applicable."""
	text = _t(ERORI_PORNIRE.get(motiv, ""))
	vpn = sfatVpnEsec(motiv) if text else ""
	return "%s\n\n%s" % (text, vpn) if vpn else text


def _acum():
	"""Clock (monotonic), replaced in tests."""
	return time.monotonic()


def _oraPerete():
	return time.time()


def disponibil():
	"""The function works only if signature verification can be done on the receiver: python3-cryptography or, where missing
	(GI S8120, SH4, no Rust), libcrypto via ctypes (HdsSemnatura.poateVerifica, with RFC 8032 vector; SPK0512C). The
	rest of the assistant uses only urllib and ssl from the standard library."""
	if HdsSemnatura is None:
		return False
	try:
		return bool(HdsSemnatura.poateVerifica())
	except Exception:
		return False


# ---------------------------------------------------------------- signed request

# Largest signed body received (canonical bytes, after base64). Bytes are ASCII-only JSON: a Greek, Russian, or
# Arabic letter becomes \uXXXX (6 bytes), one outside the basic plane (emoji) two such groups (12 bytes). Until 0.7.4
# the limit was 4096: conclusions of ~600 non-Latin letters were rejected as "format", although the catalog
# (data/asistenta/catalog.json, concluzii op) and tool (CONCLUZII_MAX) accept 2000 signs (asistenta 289712, Vu+
# Duo 4K SE, Greece). 2000 x 12 plus the JSON header fit in 32768. The PC tool (unelte/asistenta/asistenta_lib.py,
# cerere_max) knows the limit of each version and stops a request that is too large before sending.
CERERE_MAX = 32768


def _stivaFir(fir, maxim=12):
	"""Stack of a live thread: "file:line function", deepest frame first (name only, no variables, like
	HdsAsistentaPaza); [] when the thread has finished."""
	cadru = sys._current_frames().get(getattr(fir, "ident", None))
	randuri = []
	while cadru is not None and len(randuri) < maxim:
		randuri.append("%s:%d %s" % (os.path.basename(cadru.f_code.co_filename), cadru.f_lineno or 0, cadru.f_code.co_name))
		cadru = cadru.f_back
	return randuri


def termenCerere(op, args):
	"""How many seconds the session loop waits for the `op` request (see TERMEN_CERERE_S)."""
	termen = TERMEN_CERERE_S
	if op in OPERATII_OPKG:
		termen = max(termen, getattr(Broker, "TERMEN_OPKG_S", 300) + TERMEN_CERERE_MARJA_S)
		if op == "instaleaza" and args and len(args) > 1 and args[1] == "reinstaleaza":
			# Before reinstall can run update, backup update and --noaction.
			termen += 3 * Broker.TERMEN_PAS_OPKG_S
	if op in ARGUMENT_DURATA:
		pozitie, implicit = ARGUMENT_DURATA[op]
		valoare = args[pozitie] if args and len(args) > pozitie else None
		try:
			secunde = int(valoare) if valoare not in (None, "") else implicit
		except (TypeError, ValueError):
			secunde = implicit
		termen = max(termen, secunde + TERMEN_CERERE_MARJA_S)
	if op == "intrebare":
		variante = args[1] if args and len(args) > 1 else ""
		valoare = args[2] if args and len(args) > 2 else None
		durata = INTREBARE_SCRIS_IMPLICIT_S if cereRaspunsScris(variante) and valoare in (None, "") else secundeIntrebare(valoare)
		durata += secundeCitire(args[0] if args else "")
		termen = max(termen, INTREBARE_AFISARE_S + durata + TERMEN_CERERE_MARJA_S)
	return termen


def octetiCerere(id_sesiune, seq, op, args, nonce=""):
	"""Canonical bytes being signed/verified: JSON with sorted keys, no spaces, ASCII only. The same function
	is in the PC tool (unelte/asistenta/asistenta_lib.py); a test verifies the match byte by byte. nonce (0.8.0):
	the receiver's random number from this session; empty for a session started by an older version."""
	obj = {"id": str(id_sesiune), "seq": int(seq), "op": str(op), "args": [str(a) for a in (args or [])]}
	if nonce:
		obj["n"] = str(nonce)
	return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def verificaCerere(exterior, id_sesiune, ultim_seq, chei=None, revocate=None, nonce=""):
	"""(good, data, reason): verifies a transported request ({"c": base64(bytes), "s": .sig text}). data is
	{"seq","op","args"} when good and only {"seq"} when signature and session are good, but the catalog rejects it; otherwise
	None. reason (for log) when not: format, signature:<...>, other-session, other-number, old-seq, <catalog reason>.

	nonce (0.8.0): the random number chosen by the receiver at registration and signed by the team in every request. The
	session ID is chosen by the server, so only with id + seq could a server repeating an ID give old requests again, signed
	for another session (reported by el bandido, LegitFTA 28717 post-110339). Empty = session started by an older version and
	resumed after update: the form is received without a number."""
	if HdsSemnatura is None:
		return False, None, "fara-verificare"
	if not isinstance(exterior, dict):
		return False, None, "forma"
	b64 = exterior.get("c")
	sig = exterior.get("s")
	if not isinstance(b64, str) or not isinstance(sig, str):
		return False, None, "forma"
	try:
		octeti = base64.b64decode(b64.encode("ascii"), validate=True)
	except Exception:
		return False, None, "forma"
	if len(octeti) > CERERE_MAX:
		return False, None, "forma"
	chei = CHEI_ASISTENTA if chei is None else chei
	revocate = REVOCATE_ASISTENTA if revocate is None else revocate
	bun, motiv, _id = HdsSemnatura.verifica(octeti, sig, SCOP_CERERE, chei=chei, revocate=revocate)
	if not bun:
		return False, None, "semnatura:" + motiv
	try:
		o = json.loads(octeti.decode("ascii"))
	except Exception:
		return False, None, "forma"
	if not isinstance(o, dict):
		return False, None, "forma"
	if str(o.get("id", "")) != str(id_sesiune):
		return False, None, "alta-sesiune"
	if nonce and o.get("n") != nonce:
		return False, None, "alt-numar"
	try:
		seq = int(o.get("seq"))
	except Exception:
		return False, None, "forma"
	if seq <= int(ultim_seq):
		return False, None, "seq-vechi"
	op = o.get("op")
	args = o.get("args", [])
	bun, mot = Catalog.valideaza(op, args)
	if not bun:
		return False, {"seq": seq}, mot
	return True, {"seq": seq, "op": op, "args": list(args)}, ""


# ---------------------------------------------------------------- HTTP layer (replaced in tests)

def _internetMerge():
	"""False only when network status (Components/HdsStareRetea: fresh NTP or a public DNS, without our server) says there
	is no internet; unknown = True. Reads memory only (does not start checks, not on the enigma2 thread)."""
	try:
		from Components import HdsStareRetea as R
		u = R._unic[0]
		return u is None or u.cod not in (R.FARA_ROUTER, R.FARA_INTERNET)
	except Exception:
		return True


def _motivRetea(eroare, dns_bun=False):
	"""Type of network error. dns_bun (PZR0512A, forum 790 #6173, assistance server blocked 05.12 16:43-17:45):
	stb.hdsatelit.com address was found just now, so a timeout or broken link to our server is "server"
	(problem on our side), not "internet" (user was sent to check their internet), unless the network state says
	internet is missing."""
	import socket
	import ssl
	from urllib.error import URLError
	if isinstance(eroare, URLError):
		eroare = eroare.reason
	if getattr(eroare, "errno", None) in (errno.EMFILE, errno.ENFILE):
		Broker._eroareFD(eroare, "transport")
	if isinstance(eroare, socket.gaierror):
		return "dns"
	if isinstance(eroare, ssl.SSLError):
		return "https"
	if (dns_bun or getattr(eroare, "_hds_adresa_cunoscuta", False)) and _internetMerge():
		return "server"
	return "internet"


def _inTermen(functie, secunde):
	# System DNS resolution can take a long time. Do not block startup.
	gata = threading.Event()
	rezultat = []

	def lucru():
		try:
			rezultat.append((True, functie()))
		except Exception as e:
			rezultat.append((False, e))
		finally:
			gata.set()
	fir = threading.Thread(target=lucru, name="HdsAsistentaVerifica")
	fir.daemon = True
	fir.start()
	if not gata.wait(secunde):
		raise TimeoutError("verificarea a durat prea mult")
	bun, valoare = rezultat[0]
	if not bun:
		raise valoare
	return valoare


def _httpsPornire(adrese, server=SERVER):
	import http.client
	import ssl
	from urllib.parse import urlsplit
	url = urlsplit(server)
	pana = time.monotonic() + TIMP_HTTPS_PORNIRE_S
	conexiune = http.client.HTTPSConnection(url.hostname, timeout=TIMP_HTTPS_PORNIRE_S)
	try:
		conexiune.sock = _deschideSoclu(url.hostname, 443, TIMP_HTTPS_PORNIRE_S, pana,
			None, context=ssl.create_default_context(), adrese=adrese)
		conexiune.sock.settimeout(_ramas(TIMP_HTTPS_PORNIRE_S, pana))
		conexiune.request("HEAD", url.path or "/", headers={"User-Agent": "hdsatelit-receptor/1"})
		conexiune.sock.settimeout(_ramas(TIMP_HTTPS_PORNIRE_S, pana))
		with conexiune.getresponse() as raspuns:
			return raspuns.status
	finally:
		conexiune.close()


def _verificaPornire(server=SERVER):
	"""Short reason or empty string: network, DNS and HTTPS, before registration."""
	import socket
	from urllib.parse import urlsplit
	from Components import HdsStareRetea as R
	legatura = R.legatura()
	if legatura.get("fizic") is False:
		return "wifi" if legatura.get("fel") == R.WIFI else "cablu"
	if R.fara_router_pasiv(legatura):
		return "retea"
	gazda = urlsplit(server).hostname
	try:
		# ASF0612A: via common DNS request (_adreseServer): a stuck DNS does not leave another thread stuck in getaddrinfo at
		# every check (every 10 s), and the last good address reaches here too
		adrese = _inTermen(lambda: _adreseServer(gazda, 443, TIMP_DNS_PORNIRE_S * 0.75), TIMP_DNS_PORNIRE_S)
		if not adrese:
			raise socket.gaierror(socket.EAI_NONAME, "fara adrese")
	except Exception as e:
		adrese = TransportRezerva.adrese_directe(gazda, 443)
		_jurnal("transport %s:443 dns %s" % (gazda, type(e).__name__))
		if not adrese:
			return "dns"
	try:
		cod = _inTermen(lambda: _httpsPornire(adrese) if server == SERVER else _httpsPornire(adrese, server),
			TIMP_HTTPS_PORNIRE_S)
		# A server that does not accept HEAD responds 405; HTTPS still succeeded.
		if cod in (401, 429):
			_jurnal("transport %s:443 HTTP %d" % (gazda, cod))
			return "refuz"
		return "server" if TransportRezerva.cod_cazut(cod) else ""
	except Exception as e:
		# DNS worked: the timeout to our server is on our end (PZR0512A)
		return _motivRetea(e, dns_bun=True)


def verificaPornire():
	def proba():
		# A successful small HEAD does not confirm the transfer of a large JSON or POST.
		return TransportRezerva.executa(SERVER, _verificaPornire,
			esec=lambda motiv: motiv in ('dns', 'https', 'server'), confirma=False)
	motiv = proba()
	# DNS/HTTPS can stop startup even without the internet wait option. The
	# second attempt is done automatically, before that verdict.
	if motiv in ('dns', 'https', 'server') and TransportRezerva.adresa(SERVER) == SERVER:
		motiv = proba()
	return motiv


_ultimaEroareHttp = threading.local()

# ASF0612A (AS536, 06.12.2026, Novaler 4K PRO 0.8.0): assistant was silent for 30 minutes, even though the interface and
# internet were working (user was installing plugins). hds-blocaj-asistenta.txt shows the session thread in socket.getaddrinfo
# (system DNS), called by urlopen via http.client connect <- send. The timeout given to urlopen is for the socket: it does not
# cover DNS, and the system getaddrinfo can wait indefinitely; the thread did not recover until the interface was stopped. From
# now on:
# - the request runs on its own thread (HdsAsistentaHttp); the requesting thread (session thread) waits at most the total
#   timeout (time + MARJA_HTTP_S + body sent at VITEZA_MINIMA_OCTETI_S, so a large response on a slow link doesn't drop
#   indefinitely), then closes the request sockets (shutdown) and proceeds with code 0, like a fallen network; at most
#   FIRE_HTTP_AGATATE_MAX requests left hanging, otherwise it won't start another;
# - server DNS is on a single common thread (HdsAsistentaDns), waited at most TIMP_DNS_S; found addresses are remembered
#   for DNS_PROASPAT_S, and when DNS does not respond or gives an error, the last good address is used (at AS536 the link
#   to the server was working, only DNS was stuck); a stuck DNS request does not multiply threads;
# - connection is made by the assistant (like _httpsPornire): socket with timeout on the found address, HTTPS with
#   server name (server_hostname) and urllib's default context, request and response via http.client, redirects like
#   urllib; socket timeout remains TIMP_CERERE_S on each step (stagnation), capped by the total timeout.
TIMP_DNS_S = 10
DNS_PROASPAT_S = 300
MARJA_HTTP_S = 10
VITEZA_MINIMA_OCTETI_S = 8192
FIRE_HTTP_AGATATE_MAX = 4
REDIRECTARI_MAX = 4
# ASB0712A (AS657, AS670, AS674, 07.12.2026, Novaler 0.8.0): after a request with a large output (logs, df + opkg
# list-installed, a command) the receiver sent no reply for 15-25 minutes while the polls kept working. The pending reply
# blocks the next requests (ASF1) and it never left:
# - the body left in a single sendall; over HTTPS that is one SSL write and the socket timeout (TIMP_CERERE_S) covers the
#   WHOLE write: a 1-2 MB body on a slow uplink failed every time. Now it leaves in BUCATA_CORP_OCTETI pieces, each with the
#   socket timeout set again, and the time given to the body in the total deadline is capped (CORP_TIMP_MAX_S);
# - on disk (root, fsync) only replies up to RASPUNS_PE_DISC_MAX are kept, a larger one is saved as a short note (same seq
#   and op), so the save also succeeds on an almost full root; the .nou of a failed save is removed. ASD1012A stays: a
#   reply leaves only after it is saved, except when the root is completely full (ENOSPC even after the reserve of
#   BTS1212H): then it leaves unsaved (UNR1712Z, coordinator 17.12.2026 21:58: the team gets the reply, not silence);
# - a reply refused by the server (413) or failing again and again while the polls work is replaced after
#   ESECURI_RASPUNS_MAX attempts by a short one (reason, size, last COADA_RASPUNS_SCURT bytes of the output).
BUCATA_CORP_OCTETI = 16 * 1024
CORP_TIMP_MAX_S = 120
ESECURI_RASPUNS_MAX = 3
RASPUNS_PE_DISC_MAX = 256 * 1024
COADA_RASPUNS_SCURT = 32 * 1024
_lacatDns = threading.Lock()
_dnsTinut = {}           # (host, port) -> (monotonic clock, getaddrinfo addresses)
_dnsInCurs = {}          # (host, port) -> the DNS request currently running (only one)
_lacatHttp = threading.Lock()
_httpAgatate = [0]       # requests abandoned after timeout and still alive
_httpInCurs = {}         # the thread that requested (ident) -> monotonic clock until which it surely receives the response
_contextHttps = [None]


def _rezolvaDns(cheie, cerere):
	try:
		import socket
		cerere["adrese"] = list(socket.getaddrinfo(cheie[0], cheie[1], 0, socket.SOCK_STREAM))
	except Exception as e:
		cerere["eroare"] = e
	finally:
		with _lacatDns:
			if cerere.get("adrese"):
				_dnsTinut[cheie] = (time.monotonic(), cerere["adrese"])
			if _dnsInCurs.get(cheie) is cerere:
				_dnsInCurs.pop(cheie, None)
		cerere["gata"].set()
		if cerere.get("anuntata"):
			_jurnal("DNS-ul a raspuns dupa %d s" % max(0, int(time.monotonic() - cerere["de_la"])))


def _adreseServer(gazda, port, termen):
	"""Addresses of host:port (getaddrinfo form), waited at most timeout seconds (and at most TIMP_DNS_S). Only one
	DNS request runs for a host; when it doesn't respond in time or gives an error, the last good addresses (no matter
	how old). Without good addresses: DNS error or socket.gaierror EAI_AGAIN."""
	import socket
	cheie = (gazda, int(port))
	acum = time.monotonic()
	with _lacatDns:
		tinut = _dnsTinut.get(cheie)
		if tinut is not None and 0 <= acum - tinut[0] < DNS_PROASPAT_S:
			return list(tinut[1])
		cerere = _dnsInCurs.get(cheie)
		if cerere is None:
			cerere = {"gata": threading.Event(), "de_la": acum}
			_dnsInCurs[cheie] = cerere
			try:
				fir = threading.Thread(target=_rezolvaDns, args=(cheie, cerere), name="HdsAsistentaDns")
				fir.daemon = True
				fir.start()
			except Exception as e:
				_dnsInCurs.pop(cheie, None)
				cerere["eroare"] = e
				cerere["gata"].set()
	cerere["gata"].wait(max(0.05, min(termen, TIMP_DNS_S)))
	if cerere.get("adrese"):
		return list(cerere["adrese"])
	if tinut is not None:
		if not cerere["gata"].is_set() and not cerere.get("anuntata"):
			cerere["anuntata"] = True
			_jurnal("DNS-ul nu raspunde de %d s; folosesc ultima adresa buna a serverului"
				% max(0, int(time.monotonic() - cerere["de_la"])))
		return list(tinut[1])
	if "eroare" in cerere:
		raise cerere["eroare"]
	raise socket.gaierror(socket.EAI_AGAIN, "DNS-ul nu a raspuns in %d s" % int(time.monotonic() - cerere["de_la"]))


def _uitaAdresele(cheie):
	"""Link didn't work on remembered addresses: next request asks DNS again (addresses remain as backup)."""
	with _lacatDns:
		tinut = _dnsTinut.get(cheie)
		if tinut is not None:
			_dnsTinut[cheie] = (time.monotonic() - DNS_PROASPAT_S - 1, tinut[1])


def _puneIntai(cheie, adresa):
	"""The address on which the link worked moves first in the remembered addresses (subsequent requests no longer wait for those
	that don't respond)."""
	with _lacatDns:
		tinut = _dnsTinut.get(cheie)
		if tinut is not None and adresa in tinut[1]:
			_dnsTinut[cheie] = (tinut[0], [adresa] + [a for a in tinut[1] if a != adresa])


def _ramas(timp, pana):
	import socket
	secunde = pana - time.monotonic()
	if secunde <= 0:
		raise socket.timeout("termenul cererii a trecut")
	return min(timp, secunde)


def _timpCorp(octeti):
	"""Time given to the request body in the total deadline (VITEZA_MINIMA_OCTETI_S), at most CORP_TIMP_MAX_S (ASB0712A)."""
	return min(octeti / float(VITEZA_MINIMA_OCTETI_S), CORP_TIMP_MAX_S)


def _bucatiCorp(soclu, octeti, timp, pana):
	"""The request body in pieces, each with the socket timeout set again (ASB0712A: a single SSL write keeps one timeout
	for the whole write), none after the deadline."""
	vedere = memoryview(octeti)
	for inceput in range(0, len(vedere), BUCATA_CORP_OCTETI):
		soclu.settimeout(_ramas(timp, pana))
		yield vedere[inceput:inceput + BUCATA_CORP_OCTETI]


def _inchideSoclul(soclu):
	"""Wakes the thread waiting on the socket (send, recv, connect): shutdown on descriptor, without close (its thread closes
	it). Does nothing on an already closed socket."""
	import socket
	try:
		socket.socket.shutdown(soclu, socket.SHUT_RDWR)
	except Exception:
		pass


def _gardaPune(garda, soclu):
	if garda is None:
		return
	with _lacatHttp:
		garda["socluri"].append(soclu)
		abandonata = garda["abandonata"]
	if abandonata:
		_inchideSoclul(soclu)


def _deschideSoclu(gazda, port, timp, pana, garda, context=None, adrese=None):
	import socket
	import ssl
	directe = TransportRezerva.adrese_directe(gazda, port) if context is not None else []
	if adrese is None:
		try:
			termen_dns = _ramas(timp, pana)
			if directe:
				termen_dns /= 2.0
			adrese = _adreseServer(gazda, port, termen_dns)
		except OSError as e:
			_jurnal("transport %s:%d dns %s" % (gazda, port, type(e).__name__))
			if not directe:
				raise
			adrese = []
	candidate = []
	for candidat in list(adrese)[:3] + directe[:2]:
		if candidat not in candidate:
			candidate.append(candidat)
	ultima = None
	for index, (familie, tip, protocol, _nume, adresa) in enumerate(candidate):
		brut = None
		faza = "tcp"
		try:
			# TCP and TLS share the same address timeout. No request
			# sent yet: only here can we try the next address for POST.
			ramas = _ramas(timp, pana)
			pana_adresa = time.monotonic() + ramas / (len(candidate) - index)
			brut = socket.socket(familie, tip, protocol)
			_gardaPune(garda, brut)
			brut.settimeout(_ramas(timp, pana_adresa))
			brut.connect(adresa)
			if context is not None:
				faza = "tls"
				brut.settimeout(_ramas(timp, pana_adresa))
				# We register SSLSocket BEFORE handshake, so the external guard
				# can close it even when the negotiation remains stuck.
				brut = context.wrap_socket(brut, server_hostname=gazda, do_handshake_on_connect=False)
				_gardaPune(garda, brut)
				brut.do_handshake()
			if index:
				_puneIntai((gazda, int(port)), candidate[index])
			if context is not None and (index or candidate[index] in directe):
				_jurnal("transport %s:%d TLS verificat, ruta %s %s" % (gazda, port,
					"IPv6" if familie == socket.AF_INET6 else "IPv4",
					"directa" if candidate[index] in directe else "DNS"))
			return brut
		except ssl.SSLCertVerificationError:
			_jurnal("transport %s:%d tls certificat refuzat" % (gazda, port))
			if brut is not None:
				brut.close()
			raise
		except OSError as e:
			ultima = e
			_jurnal("transport %s:%d %s %s" % (gazda, port, faza, type(e).__name__))
			if brut is not None:
				brut.close()
	_uitaAdresele((gazda, int(port)))
	if ultima is not None:
		ultima._hds_adresa_cunoscuta = True
		raise ultima
	raise OSError("fara adrese")


def _context():
	if _contextHttps[0] is None:
		import ssl
		# same context as urlopen (no given context): the verification it had until now
		_contextHttps[0] = ssl._create_default_https_context()
	return _contextHttps[0]


def _proxy(schema):
	try:
		from urllib.request import getproxies
		return bool(getproxies().get(schema))
	except Exception:
		return False


def _prinUrllib(url, metoda, corp_octeti, h, timp):
	"""Old path (urlopen), only when the environment has a proxy for the address scheme."""
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	try:
		r = TransportRezerva.deschide(Request(url, data=corp_octeti, method=metoda, headers=h),
			timeout=timp, opener=urlopen)
		try:
			corp = r.read(RASPUNS_SERVER_MAX)
			TransportRezerva.verifica_lungime(r, len(corp), RASPUNS_SERVER_MAX)
			return r.getcode(), corp
		finally:
			r.close()
	except HTTPError as e:
		try:
			corp = e.read(65536)
		except Exception:
			corp = b""
		finally:
			e.close()
		return e.code, corp


def _posteazaHttpDirect(url, metoda, corp_octeti, h, timp, pana, garda=None):
	"""An HTTP(S) request, with socket timeout time on each step and no step after until (monotonic clock). -> (code, body);
	HTTP error codes are returned as is (like HTTPError at urlopen); network, DNS, HTTPS: the exception."""
	import http.client
	from urllib.parse import urljoin, urlsplit
	h = dict(h)
	for _ in range(REDIRECTARI_MAX + 1):
		parti = urlsplit(url)
		https = parti.scheme == "https"
		if _proxy(parti.scheme):
			return _prinUrllib(url, metoda, corp_octeti, h, timp)
		gazda = parti.hostname
		port = parti.port or (443 if https else 80)
		soclu = (_deschideSoclu(gazda, port, timp, pana, garda, context=_context()) if https
			else _deschideSoclu(gazda, port, timp, pana, garda))
		conexiune = r = None
		try:
			if https:
				conexiune = http.client.HTTPSConnection(gazda, port, timeout=timp, context=_context())
			else:
				conexiune = http.client.HTTPConnection(gazda, port, timeout=timp)
			conexiune.sock = soclu
			cale = parti.path or "/"
			if parti.query:
				cale += "?" + parti.query
			antete = dict((k, v) for k, v in h.items() if k.lower() != "content-length")
			antete["Connection"] = "close"
			corp = None
			if corp_octeti is not None:
				# ASB0712A: explicit length, otherwise http.client sends a generator body "chunked" and the server reads
				# only Content-Length
				antete["Content-Length"] = str(len(corp_octeti))
				corp = _bucatiCorp(soclu, corp_octeti, timp, pana)
			soclu.settimeout(_ramas(timp, pana))
			conexiune.request(metoda, cale, body=corp, headers=antete)
			soclu.settimeout(_ramas(timp, pana))
			r = conexiune.getresponse()
			locatie = r.getheader("Location")
			if locatie and (r.status in (301, 302, 303, 307, 308) and metoda in ("GET", "HEAD")
					or r.status in (301, 302, 303) and metoda == "POST"):
				# like urllib: POST redirected with 301/302/303 becomes GET without body
				tinta = urljoin(url, locatie)
				if not TransportRezerva.redirect_permis(url, tinta):
					raise ValueError('redirectionare in afara serviciului')
				url = tinta
				if metoda == "POST":
					metoda, corp_octeti = "GET", None
					h = dict((k, v) for k, v in h.items() if k.lower() not in ("content-type", "content-length"))
				continue
			soclu.settimeout(_ramas(timp, pana))
			corp = r.read(RASPUNS_SERVER_MAX)
			TransportRezerva.verifica_lungime(r, len(corp), RASPUNS_SERVER_MAX)
			return r.status, corp
		except (OSError, http.client.HTTPException) as e:
			e._hds_adresa_cunoscuta = True
			raise
		finally:
			# Connection: close can detach the response from HTTPConnection.
			# A traceback must not keep the socket file open after a failed read.
			for resursa in (r, conexiune, soclu):
				if resursa is not None:
					try:
						resursa.close()
					except Exception:
						pass
	raise OSError("prea multe redirectari")


def _posteazaHttp(url, metoda, corp_octeti, antete, timp=None):
	"""-> (HTTP code, body) or (0, b"") without network; reason in _ultimaEroareHttp.motiv, on the requesting thread. The requesting
	thread waits at most the total timeout (ASF0612A, above), no matter how long DNS or server takes."""
	timp = TIMP_CERERE_S if timp is None else timp
	h = {"User-Agent": "hdsatelit-receptor/1", "Accept": "application/json"}
	h.update(antete or {})
	_ultimaEroareHttp.motiv = ""
	total = timp + MARJA_HTTP_S + _timpCorp(len(corp_octeti or b""))
	# Polls return immediately at the relay. Bound both a stalled socket and
	# a trickle of bytes, including the proxy path, without shortening uploads.
	sondaj = metoda == "GET" and url.partition("?")[0].endswith("/cereri")
	if sondaj:
		timp = min(timp, TIMP_SONDAJ_S)
		total = min(total, TIMP_SONDAJ_S)
	with _lacatHttp:
		agatate = _httpAgatate[0]
	if agatate >= FIRE_HTTP_AGATATE_MAX:
		_ultimaEroareHttp.motiv = "internet"
		_jurnal("retea: %d cereri inca agatate, nu pornesc alta" % agatate)
		return 0, b""
	pana = time.monotonic() + total
	garda = {"socluri": [], "abandonata": False, "gata": threading.Event()}

	def lucru():
		try:
			garda["rez"] = _posteazaHttpDirect(url, metoda, corp_octeti, h, timp, pana, garda) + ("", "")
		except Exception as e:
			garda["rez"] = (0, b"", _motivRetea(e), type(e).__name__)
		except BaseException as e:
			garda["rez"] = (0, b"", "internet", type(e).__name__)
		finally:
			with _lacatHttp:
				garda["gata"].set()
				if garda["abandonata"]:
					_httpAgatate[0] -= 1
			if garda["abandonata"]:
				_jurnal("retea: cererea abandonata s-a terminat (%s)" % (garda["rez"][3] or "cod %d" % garda["rez"][0]))

	fir = threading.Thread(target=lucru, name="HdsAsistentaHttp")
	fir.daemon = True
	eu = threading.get_ident()
	_httpInCurs[eu] = pana + 2
	try:
		try:
			fir.start()
		except Exception:
			# no new thread (memory): request on this thread, with socket timeouts, as before
			lucru()
		terminat = garda["gata"].wait(total if sondaj else total + 2)
		if not terminat:
			with _lacatHttp:
				terminat = garda["gata"].is_set()
				if not terminat:
					garda["abandonata"] = True
					_httpAgatate[0] += 1
				socluri = list(garda["socluri"])
		if not terminat:
			for soclu in socluri:
				_inchideSoclul(soclu)
			stiva = _stivaFir(fir, 8)
			_jurnal("retea: %s %s nu a terminat in %d s; legatura inchisa, firul sesiunii merge mai departe; %s" % (
				metoda, url.split("?")[0].rstrip("/").rsplit("/", 1)[-1], int(total), " <- ".join(stiva[:6])))
			_ultimaEroareHttp.motiv = "server" if _internetMerge() else "internet"
			return 0, b""
	finally:
		_httpInCurs.pop(eu, None)
	cod, corp, motiv, eroare = garda["rez"]
	if cod == 0:
		_ultimaEroareHttp.motiv = motiv
		_jurnal("retea: %s" % eroare)
	return cod, corp


# PC tests put their function here
_RETEA = _posteazaHttp


def _ceruta(url, metoda, corp, antete):
	octeti = None
	if corp is not None:
		octeti = json.dumps(corp, ensure_ascii=False).encode("utf-8")
		antete = dict(antete or {})
		antete["Content-Type"] = "application/json"
	cod, raspuns = TransportRezerva.executa(url,
		lambda tinta: _RETEA(tinta, metoda, octeti, antete),
		esec=_transportCazut, repetabil=metoda in ('GET', 'HEAD'),
		confirma=not (metoda in ('GET', 'HEAD') and getattr(_sesiune, 'raspuns_netrimis', None)))
	if cod >= 400 and TransportRezerva.serviciu(TransportRezerva.canonica(url)):
		_jurnal("transport asistenta HTTP %d" % cod)
	try:
		o = json.loads((raspuns or b"").decode("utf-8")) if raspuns else {}
		if not isinstance(o, dict):
			o = {}
	except Exception:
		o = {}
	return cod, o


def _transportCazut(rez):
	cod, corp = rez
	if cod == 403:
		try:
			o = json.loads((corp or b'').decode('utf-8'))
			if isinstance(o, dict) and o.get('eroare'):
				return False  # Protocol refusal, including session secret.
		except (ValueError, UnicodeError):
			pass
	return TransportRezerva.cod_cazut(cod)


def _raspunsScurt(corp, motiv, coada=COADA_RASPUNS_SCURT):
	"""Short reply put in place of a reply that does not leave or does not fit on disk (ASB0712A): same seq and op (the
	server takes it as the reply to the same request), text, exit code 1, with the reason, the size and exit code of the
	whole output and, for text, the last `coada` bytes of the output (already masked), so the team sees what came out and
	can ask for the rest in smaller pieces."""
	marime = int(corp.get("marime") or 0)
	text = "(raspunsul de %d octeti, cod %s, %s; cere-l pe bucati mai mici: jurnal sau citeste cu de la octetul, grep, " \
		"tail)" % (marime, corp.get("cod_iesire"), motiv)
	if coada and corp.get("tip", "text") == "text":
		try:
			date = gzip.decompress(base64.b64decode(corp.get("raspuns_gz") or ""))
			if date:
				text += "\n(ultimii %d octeti:)\n%s" % (min(coada, len(date)), date[-coada:].decode("utf-8", "replace"))
		except Exception:
			pass
	date = text.encode("utf-8", "replace")
	return {"v": corp.get("v", PROTOCOL), "seq": corp.get("seq"), "op": corp.get("op"), "cod_iesire": 1, "tip": "text",
		"marime": len(date), "raspuns_gz": base64.b64encode(gzip.compress(date)).decode("ascii")}


# ---------------------------------------------------------------- model and version

def _beta():
	"""Components.HdsBetaTester (model and version, same as tester program), or None without it."""
	try:
		from Components import HdsBetaTester
		return HdsBetaTester
	except Exception:
		return None


def _model():
	"""Same model as in plugin reports, without the old name from the driver."""
	from Tools.HardwareInfo import getModelName
	model = getModelName()
	if model != "unknown":
		return model
	# Backup for a session that already knows the model but doesn't have the files.
	B = _beta()
	if B is not None:
		try:
			model = (B._modelTinut() or ("",))[0] or B.modelSiPaza()[0]
			if model:
				return str(model)[:40]
		except Exception as e:
			_jurnal("modelul: %s" % e)
	return "necunoscut"


def _versiuneImagine():
	"""Image version (e.g., 0.6.10), same as for the tester program; otherwise the version= row from
	/etc/image-version."""
	B = _beta()
	if B is not None:
		try:
			v = B.versiuneImagine()
			if v:
				return str(v)[:40]
		except Exception as e:
			_jurnal("versiunea: %s" % e)
	try:
		with open(IMAGE_VERSION) as f:
			for rand in f:
				if rand.startswith("version="):
					return rand.split("=", 1)[1].strip()[:40]
	except Exception:
		pass
	return "necunoscut"


NUME_TESTER_MAX = 60


def _numePublic(b):
	"""Public name of the tester: the one given by the forum, otherwise the one kept in settings (like betatester_web.numeForum)."""
	try:
		from Components import HdsForumReceptor
		nume = HdsForumReceptor.numePublic()
	except Exception:
		nume = ""
	return nume or b.public.value or ""


def _cine():
	"""Who asks for help, with tester program data (Components/HdsBetaTester.py), stated in information (TEXT_CINE):
	"fingerprint" = receiver fingerprint (PBKDF2 from MAC and CID, from which these cannot be found; same as in tester
	packages, where the first 8 digits are "Receiver"); for a registered beta tester (program started, with agreement on the
	note now) and "tester" = first 8 digits of the registration identifier ("Registration"; the full identifier is their key to
	the tester server and does not leave) and "name" = name given at registration or, without it, the public name. What
	cannot be found is missing; without anything, the body is the previous one. On the session thread (fingerprint is calculated
	once per process)."""
	rez = {}
	B = _beta()
	if B is None:
		return rez
	try:
		amprenta = B.amprenta()
		if amprenta:
			rez["amprenta"] = str(amprenta)[:32]
	except Exception as e:
		_jurnal("amprenta: %s" % e)
	try:
		b = B.initConfig()
		if B.inscris(b):
			rez["tester"] = str(b.id.value)[:8]
			nume = B.textNume(b.nume.value, NUME_TESTER_MAX) or B.textNume(_numePublic(b), NUME_TESTER_MAX)
			if nume:
				rez["nume"] = nume
	except Exception as e:
		_jurnal("beta tester: %s" % e)
	return rez


# ---------------------------------------------------------------- session log (in memory + temporary folder)

class Jurnal(object):
	"""Session rows, with local time, in memory (seen on TV and web) and mirrored in a file in the session's temporary
	folder; everything is deleted upon stopping."""

	MAX_RANDURI = 500

	def __init__(self, dosar):
		self.randuri = []
		self.cale = os.path.join(dosar, "jurnal.log") if dosar else None
		self._lacat = threading.Lock()

	def adauga(self, text):
		rand = "%s  %s" % (time.strftime("%H:%M:%S"), text)
		with self._lacat:
			self.randuri.append(rand)
			if len(self.randuri) > self.MAX_RANDURI:
				self.randuri = self.randuri[-self.MAX_RANDURI:]
			if self.cale:
				try:
					with open(self.cale, "a", encoding="utf-8") as f:
						f.write(rand + "\n")
				except Exception:
					pass
		return rand

	def ultimele(self, n=40):
		with self._lacat:
			return list(self.randuri[-n:])


# ---------------------------------------------------------------- session and thread

class _StopComanda:
	"""Cancel this command without stopping the session or subsequent requests."""

	def __init__(self, stop, seconds):
		self.stop = stop
		self.deadline = _acum() + seconds

	def is_set(self):
		return self.stop.is_set() or _acum() >= self.deadline


class Sesiune(object):
	"""An assistance session. Holds state, code, timeout, log, and the thread asking the server."""

	def __init__(self, nivel, durata_min, limba, server, de_la="televizor", versiune_text=VERSIUNE_TEXT, ctx=None,
			nevoie=NEVOIE_NIMIC, detalii=""):
		self.nivel = nivel if nivel in NIVELE else NIVEL_PORNIRE
		self.durata_min = int(durata_min) if int(durata_min) in DURATE_PRIMITE else DURATA_IMPLICITA_MIN
		# duration changed while running (schimbaDurata) and not yet reached the server: the thread sends it at the beginning of each
		# pass (_trimiteDurata) until the server responds; remains in the state file, so also after a reboot
		self.durata_netrimisa = False
		self._durata_schimbari = 0         # how many changes: one arriving while another was leaving is not lost (_trimiteDurata)
		self.limba = (limba or "ro")[:8]
		self.server = server if server.endswith("/") else server + "/"
		self.de_la = de_la
		self.versiune_text = int(versiune_text)
		self.ctx = ctx or {}
		# "How can we help you?": leaves only once, at registration (not kept in state file)
		self.nevoie, self.detalii = curataNevoie(nevoie, detalii)
		self.cerere_inceput = None
		self.inceput_neterminat = None
		self._reincearca_pornire = False
		self._asteapta_internet = False
		self._asteapta_server = False        # PZR0512A: startup waits for our server (TEXT_ASTEAPTA_SERVER)
		self._motiv_pornire = ""
		self.id = None
		self.secret = None
		self.cod = None
		self.stare = OPRIT
		self.motiv_oprire = ""
		self.ultim_seq = 0
		self._bucati_pana = 0
		self._cerere_partiala = None
		self._raspuns_partial = None
		self._raspuns_esuat = None
		self.cerere_inceputa = None       # seq and op, saved before any execution
		self.raspuns_netrimis = None      # response remains on disk until the server confirms it
		self._raspuns_salvat = None       # same object, only after complete save or read at resume
		self._eroare_stare = None         # only operation/stage/errno/seq, not the exception content
		self._esecuri_raspuns = 0          # ASB0712A: failed attempts of the pending reply while the server answers
		self._esecuri_la_intrebare = 0     # how many there were at the last good poll (_urmeazaServerul)
		self._raspuns_scurt = None         # the short reply put in place of the one that does not leave (_raspunsCazut)
		self._cod_raspuns = 0              # HTTP code of the last POST of a reply (0: no network)
		self._nesalvat_anuntat = None      # the reply already logged as leaving unsaved on a full root
		self._disc_vechi = False           # an acknowledged reply may still be in stare.json (full root)
		self.nonce = ""                    # session random number (_inregistreaza), signed in every request
		self._refuzate = []                # fingerprints of requests rejected without good signature (_face_cerere)
		self.pana_la_ora = None            # wall clock time when it stops itself (None if permanent)
		self._ancora_ceas = None           # (wall clock time, monotonic clock) at last read: _urmeazaCeasul
		# only for anchor calculation (ramasS is requested by the interface thread, every second): does not wait for disk write
		self._lacat_ceas = threading.Lock()
		self.copie_pentru = None           # session ID for which settings copy was attempted (_copia_inainte)
		self._fir_copie = None             # settings copy thread (_porneste_copia), waited before the first change
		self._activ = _acum()              # last time something happened (start, connect, request)
		self._pornita_mono = _acum()       # start (or resume) of this session, for the stop row (_scrieOprirea) 0.7.8
		# (ASL): resumes after an exit, a crash, or a reboot ([{"cause", "tacere_s"}], kept in the state
		# file), interface exit sign (laIesire) and time without server (_urmeazaServerul), for the stop row
		self.reluari = []
		self.iesire = None
		self.pornire = _contextPornire()
		self._fara_server_din = None
		self._pauza_server_mono = None     # Last compensated instant during a server outage.
		self._salveaza_pana = False
		self.fara_server_s = 0
		self.pierderi_retea = 0
		self.dosar = None
		self.jurnal = None
		self._fir = None
		self._firCerere = None            # request thread currently running (Sesiune._ruleazaCuTermen)
		# ASF0612A: session threads replaced by guard (_inlocuiesteFirul); when they wake up they exit without doing anything else
		self._fire_inlocuite = set()
		self._stop = threading.Event()
		self._lacat = threading.RLock()
		from Components.HdsAsistentaPaza import Paza
		self.paza = Paza(self)

	# -------- status helpers

	def permanenta(self):
		return self.durata_min == DURATA_PERMANENTA

	def ramasS(self):
		"""Seconds remaining until the end of the chosen duration; None if permanent."""
		if self.permanenta():
			return None
		if self.pana_la_ora is None:
			return self.durata_min * 60
		self._urmeazaCeasul()
		self._compenseazaLipsaServerului()
		return max(0, int(self.pana_la_ora - _oraPerete()))

	def _compenseazaLipsaServerului(self):
		"""Chosen duration flows only while the server responds. No I/O on the UI thread."""
		if (self._stop.is_set() or not self.activa() or not self._firulMeu() or
				(_sesiune is not None and _sesiune is not self)):
			return
		with self._lacat_ceas:
			ancora = getattr(self, "_pauza_server_mono", None)
			if ancora is None or self.pana_la_ora is None:
				return
			acum = _acum()
			pas = max(0, acum - ancora)
			self._pauza_server_mono = acum
			if pas:
				self.pana_la_ora += pas
				self.durata_netrimisa = True
				self._durata_schimbari += 1

	def _ancoreazaCeasul(self):
		self._ancora_ceas = (_oraPerete(), _acum())

	def _urmeazaCeasul(self):
		"""End time (pana_la_ora, on wall clock) moves with the wall clock when it jumps (NTP, transponder time, server
		HTTPS time; receivers without hardware clock start with times in the past): the session keeps what the user chose
		in elapsed time (monotonic clock), does not stop with "timeout" at a clock correction and does not lengthen at
		a backward one. Display ("On until ..."), state file, and resume after reboot use pana_la_ora further, so they
		remain consistent with the corrected clock; state file is written on the spot, so a reboot coming before the
		next request doesn't find the old time, passed according to the corrected clock. Normal clock movement (under
		SALT_CEAS_S between two reads) moves nothing."""
		with self._lacat_ceas:
			perete, monoton = _oraPerete(), _acum()
			ancora = self._ancora_ceas
			self._ancora_ceas = (perete, monoton)
			if ancora is None or self.pana_la_ora is None:
				return
			salt = (perete - ancora[0]) - (monoton - ancora[1])
			if abs(salt) < SALT_CEAS_S:
				return
			self.pana_la_ora += salt
		_jurnal("ceasul s-a mutat cu %+d s; sfarsitul sesiunii se muta la fel (raman %d s)"
			% (int(salt), max(0, int(self.pana_la_ora - perete))))
		if self.id:
			self._scrie_stare()

	def expirata(self):
		"""Has the chosen duration passed? (never if permanent)"""
		return not self.permanenta() and self.ramasS() <= 0

	def activa(self):
		return self.stare in (VERIFICARE, INREGISTRARE, ASTEAPTA, CONECTAT)

	def _pas(self):
		"""How long it waits until it asks the server again: often when there is something to do, rarely after ACTIV_S without anything."""
		if _acum() - self._activ < ACTIV_S:
			return PAS_INTREBARE_S
		return max(PAS_INTREBARE_S, PAS_RAR_S)

	def _pune_stare(self, stare):
		self.stare = stare
		_anunta()

	# -------- duration changed while running (Green "Change duration" on assistant screen, list on web page)

	def schimbaDurata(self, durata_min, de_la="televizor"):
		"""New duration, calculated from now: end time (None if permanent) and clock anchor, then state file and log
		row (new "On until ..."); the server finds out from the thread (_trimiteDurata). Called from the interface
		thread (assistant screen, web page)."""
		with self._lacat_ceas:
			self.durata_min = durata_min
			self.pana_la_ora = None if self.permanenta() else _oraPerete() + durata_min * 60
			self._ancora_ceas = (_oraPerete(), _acum())
			# A finite selection during an outage starts paused, even after permanent mode.
			self._pauza_server_mono = _acum() if self._fara_server_din is not None and not self.permanenta() else None
			self.durata_netrimisa = True
			self._durata_schimbari += 1
		# only while the file exists and the session is active: a stop coming in the meantime (_curata) is not revived at startup
		if self.id:
			self._scrie_stare(numai_daca_exista=True)
		if self.jurnal is not None:
			self.jurnal.adauga(textPana(self))
		_jurnal("durata schimbata (%s): %d minute%s" % (de_la, durata_min, "" if self.permanenta() else
			", raman %d s" % max(0, int(self.pana_la_ora - _oraPerete()))))
		_anunta()

	def _trimiteDurata(self):
		"""Duration change reaches the server (POST duration, with seconds remaining on the receiver clock), so it doesn't
		close the session at the start-time end. It retries at every thread pass until the server responds; if no
		network (code 0, 5xx), it retries. A server without this request (404 "route") or a refusal: one log line and no
		further retries."""
		if not self.durata_netrimisa or not self.id or not self.secret:
			return
		ramas = self.ramasS()
		versiune = self._durata_schimbari
		cod, o = _ceruta(self.server + "durata?id=" + self.id, "POST",
			{"durata_min": self.durata_min, "ramas_s": ramas}, {"X-Secret": self.secret})
		if cod == 0 or cod >= 500:
			return
		# Another change arriving while this one was leaving remains to be sent on the next pass.
		if versiune == self._durata_schimbari:
			self.durata_netrimisa = False
		if not (200 <= cod < 300):
			_jurnal("durata noua refuzata de serverul asistentei: %d %s" % (cod, o.get("eroare", "")))
		self._scrie_stare()

	# -------- start / stop

	def porneste(self):
		profil = getattr(sys.modules.get("Components.HdsPaznic"), "memoriePutina", lambda: False)
		if profil():
			self._pune_stare(VERIFICARE)
			self._fir = threading.Thread(target=self._pregatesteSiRuleaza, name="HdsAsistenta", daemon=True)
			self._fir.start()
			return
		self._pregatestePornirea()
		self._fir = threading.Thread(target=self._ruleaza, name="HdsAsistenta", daemon=True)
		self._fir.start()

	def _pregatesteSiRuleaza(self):
		intrat = False
		try:
			if not self._stop.is_set():
				self._pregatestePornirea()
			if not self._stop.is_set():
				intrat = True
				self._ruleaza()
		finally:
			if not intrat:
				# Not yet registered: only the folder itself, never the state of a new session.
				self._pune_stare(OPRIT)
				if self.dosar:
					shutil.rmtree(self.dosar, ignore_errors=True)
				_uita(self)

	def _pregatestePornirea(self):
		try:
			import tempfile
			os.makedirs(DOSAR_SESIUNE, mode=0o700, exist_ok=True)
			self.dosar = tempfile.mkdtemp(prefix="s-", dir=DOSAR_SESIUNE)
		except Exception:
			self.dosar = None
		self.jurnal = Jurnal(self.dosar)
		self.jurnal.adauga(_t(TEXT_VERIFICA))
		if not self._stop.is_set():
			self._pune_stare(VERIFICARE)

	def opreste(self, motiv="de om"):
		self.motiv_oprire = motiv
		# Before the state leaves the active ones: the thread (on the enigma2 thread) sees the stop and reads immediately how it was.
		_ultimaOprire[0] = {"id": self.id, "motiv": motiv, "cu_echipa": self.ultim_seq > 0}
		self._stop.set()
		self._pune_stare(SE_OPRESTE)

	def _scrieOprirea(self):
		"""The stop line in the interface log (hds-interfata.log) and its POST body closes: reason (by human (screen), by human
		(web), timeout, closed, error: X ...), how many seconds the session ran (from start or resume), and the last request.
		The session log is deleted at stop, and the server didn't know who set "closed": five sessions from 15.11.2026 closed
		1-3 minutes after greeting, and it couldn't be determined if it was stopped by the human or the thread."""
		# Nothing here is allowed to stop the cleanup (_curata deletes stare.json): on any error, empty body.
		try:
			# 0.7.8 (ASL): after a resume, its cause is also in the reason ("by human (screen) (resumed: interface crash)"); the server
			# prior to 0.7.8 keeps only reason, seconds, and seq from the body.
			oprire = {"motiv": motivCuReluari(self.motiv_oprire, self.reluari),
				"secunde": max(0, int(_acum() - self._pornita_mono)), "seq": int(self.ultim_seq or 0)}
			if textInceputNeterminat(self):
				# Separate field: the stop reason has a short ASCII contract on the server.
				oprire["inceput_neterminat"] = dict(self.inceput_neterminat)
			rest = ""
			if self.reluari:
				oprire["reluari"] = [dict(r) for r in self.reluari[-RELUARI_MAX:]]
				rest += ", reluata: %s" % textReluari(self.reluari)
			fara = self.fara_server_s
			if self._fara_server_din is not None:
				fara += max(0, int(_acum() - self._fara_server_din))
				rest += ", serverul nu raspunde de %d s" % max(0, int(_acum() - self._fara_server_din))
			if self.pierderi_retea:
				oprire["fara_server_s"] = int(fara)
				oprire["pierderi_retea"] = int(self.pierderi_retea)
				rest += ", fara server %d s in total (%d pierderi)" % (fara, self.pierderi_retea)
			_jurnal("oprita: %s, dupa %d s, ultima cerere %d%s" % (oprire["motiv"], oprire["secunde"], oprire["seq"], rest))
			return oprire
		except Exception:
			return {}

	def _curata(self, oprire=None):
		# Notify the server (with the stop reason, _scrieOprirea; the old server ignores the body) and delete the temporary
		# folder (key/log disappear).
		if self.id and self.secret:
			try:
				cod, _o = _ceruta(self.server + "inchide?id=" + self.id, "POST", oprire or {}, {"X-Secret": self.secret})
				# 0.7.8 (ASL): without network, the server doesn't learn of the stop (it only sees it as silent); at least the log says so.
				if cod == 0 or cod >= 500:
					_jurnal("oprirea n-a ajuns la serverul asistentei (%s)"
						% ((getattr(_ultimaEroareHttp, "motiv", "") or "internet") if cod == 0 else "server %d" % cod))
			except Exception:
				pass
		if self.dosar:
			try:
				shutil.rmtree(self.dosar, ignore_errors=True)
			except Exception:
				pass
		try:
			# Under lock: the exit sign (laIesire) does not write the file back after deletion (_scrie_stare with numai_daca_exista).
			with self._lacat:
				for cale in (STARE_FISIER, STARE_FISIER + ".nou", STARE_FISIER + ".rezerva"):
					if os.path.exists(cale):
						os.remove(cale)
		except Exception:
			pass

	# -------- status file (resume after interface reboot)

	def _scrie_stare(self, numai_daca_exista=False):
		with self._lacat:
			# Early returns (stop, replaced thread) must not inherit a previous ENOSPC.
			self._eroare_stare = None
			bun = self._scrie_stare_direct(numai_daca_exista)
			if not bun and (self._eroare_stare or {}).get('errno') == errno.ENOSPC:
				self._rezerva_dupa = _acum() + 60
				try:
					os.unlink(STARE_FISIER + '.rezerva')
				except OSError:
					return False
				# Same durable transaction, verified again before the broker.
				return self._scrie_stare_direct(numai_daca_exista)
			# FAO1612V: a used reserve comes back between two requests, a minute after the root was full
			dupa = getattr(self, "_rezerva_dupa", 0)
			if bun and dupa is not None and not self.cerere_inceputa and not self.raspuns_netrimis and _acum() >= dupa:
				self._rezerva_dupa = None
				if not self._pregateste_rezerva_stare():
					self._rezerva_dupa = _acum() + 60
			return bun

	def _pregateste_rezerva_stare(self):
		"""Real blocks for the next save when the root fills up between requests. True when they are there."""
		cale = STARE_FISIER + '.rezerva'
		creat = False
		fd = None
		try:
			# Leave room for the next atomic replacement and the filesystem metadata.
			if shutil.disk_usage(os.path.dirname(cale)).free < 4 * REZERVA_STARE_OCTETI:
				return False
			fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
			creat = True
			f = os.fdopen(fd, 'wb')
			fd = None
			with f:
				f.write(b'\0' * REZERVA_STARE_OCTETI)
				f.flush()
				os.fsync(f.fileno())
			if os.name != 'nt':
				d = os.open(os.path.dirname(cale), os.O_RDONLY | os.O_DIRECTORY)
				try:
					os.fsync(d)
				finally:
					os.close(d)
			return True
		except FileExistsError:
			return True
		except OSError:
			if creat:
				try:
					os.unlink(cale)
				except OSError:
					pass
			return False
		finally:
			if fd is not None:
				os.close(fd)

	def _scrie_stare_direct(self, numai_daca_exista=False):
		# Under lock: it is also written by the interface thread, after a clock jump (_urmeazaCeasul, rare) and at exit
		# (laIesire), not just the session thread. numai_daca_exista (at exit): an active session that just stopped (_curata
		# deleted the file) does not revive at the next boot.
		with self._lacat:
			if self._stop.is_set() or not self.activa() or not self._firulMeu():
				return False
			self._compenseazaLipsaServerului()
			operatie, inlocuit = "verificare", False
			self._eroare_stare = None
			nou = None
			try:
				if numai_daca_exista and (not self.activa() or not os.path.exists(STARE_FISIER)):
					return False
				operatie = "mkdir"
				os.makedirs(os.path.dirname(STARE_FISIER), mode=0o700, exist_ok=True)
				netrimis = self.raspuns_netrimis
				if netrimis is not None and len(netrimis.get("raspuns_gz") or "") > RASPUNS_PE_DISC_MAX:
					# ASB0712A: on disk (root, fsync, under the lock also taken by the GUI thread) only small replies; a large
					# one filled an almost full root by itself. In its place a note (same seq and op): it leaves only if the
					# receiver restarts before the whole reply reaches the server. The seq stays durable (ASD1012A).
					netrimis = _raspunsScurt(netrimis, "nu a incaput in fisierul de stare si s-a pierdut la o repornire a "
						"receptorului", coada=0)
				nou = STARE_FISIER + ".nou"
				operatie = "open-temporar"
				fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
				operatie = "fdopen"
				try:
					f = os.fdopen(fd, "w", encoding="utf-8")
				except Exception:
					try:
						os.close(fd)
					except Exception:
						pass
					raise
				try:
					# semn_iesire (0.7.8, ASL): the writer sets the exit sign (laIesire), so the lack of "exit" at
					# resume means a crash; a file without a key (written by an older version) gives an unknown cause.
					operatie = "write"
					json.dump({"v": PROTOCOL, "id": self.id, "secret": self.secret, "server": self.server,
						"nivel": self.nivel, "durata_min": self.durata_min, "pana_la_ora": self.pana_la_ora,
						"ultim_seq": self.ultim_seq, "nonce": self.nonce, "limba": self.limba, "dosar": self.dosar,
						"cerere_inceputa": self.cerere_inceputa, "raspuns_netrimis": netrimis,
						"cod": self.cod, "cerere_inceput": self.cerere_inceput, "inceput_neterminat": self.inceput_neterminat,
						"asteapta": self.stare == ASTEAPTA, "copie": self.copie_pentru,
						"semn_iesire": 1, "iesire": self.iesire, "reluari": self.reluari[-RELUARI_MAX:],
						"pornire": self.pornire,
						"pauza_server_ora": _oraPerete() if self._pauza_server_mono is not None else None,
						"durata_netrimisa": bool(self.durata_netrimisa)}, f)
					operatie = "flush"
					f.flush()
					operatie = "fsync-fisier"
					os.fsync(f.fileno())
				except BaseException:
					# Closing can also fail; the diagnostic keeps the initial error.
					try:
						f.close()
					except Exception:
						pass
					raise
				else:
					operatie = "close-fisier"
					f.close()
				# Stop does not wait for I/O under lock. We verify again after writing and before execution.
				if self._stop.is_set() or not self.activa() or not self._firulMeu():
					return False
				operatie = "replace"
				os.replace(nou, STARE_FISIER)
				inlocuit = True
				self._raspuns_salvat = None
				# The name change must remain on the receiver after a full reboot.
				if os.name != "nt":
					operatie = "open-director"
					dosar_fd = os.open(os.path.dirname(STARE_FISIER), os.O_RDONLY | os.O_DIRECTORY)
					try:
						operatie = "fsync-director"
						os.fsync(dosar_fd)
					finally:
						# We do not hide the fsync error with a potential secondary error at close.
						if sys.exc_info()[0] is None:
							operatie = "close-director"
							os.close(dosar_fd)
						else:
							try:
								os.close(dosar_fd)
							except Exception:
								pass
				self._raspuns_salvat = self.raspuns_netrimis
				self._disc_vechi = False
				return True
			except Exception as e:
				# str(e), paths, session ID, and state may contain secret data. Only finite, safe values.
				err = getattr(e, "errno", None)
				err = err if type(err) is int and 0 <= err <= 65535 else 0
				seq = self.ultim_seq if type(self.ultim_seq) is int and 0 <= self.ultim_seq < 2 ** 63 else 0
				stadiu = "dupa-inlocuire" if inlocuit else "inainte-inlocuire"
				self._eroare_stare = {"operatie": operatie, "stadiu": stadiu, "errno": err, "seq": seq}
				_jurnal("persistenta: operatie=%s stadiu=%s errno=%d seq=%d" % (operatie, stadiu, err, seq))
				if nou is not None and not inlocuit:
					# ASB0712A: the written part of a failed save (full root) does not keep the last free space
					try:
						os.remove(nou)
					except Exception:
						pass
				return False

	def _radacinaPlina(self):
		"""UNR1712Z (ASB0712A over ASD1012A): the last state save failed with ENOSPC, after _scrie_stare also used the
		reserve (BTS1212H). Only then a reply may leave unsaved and an acknowledged reply leaves memory without the save;
		any other error (EIO, EACCES...) keeps ASD1012A unchanged."""
		return (not self._stop.is_set() and self.activa() and
			(getattr(self, "_eroare_stare", None) or {}).get("errno") == errno.ENOSPC)

	# -------- thread

	def _firulMeu(self):
		"""False on a session thread replaced by the guard (_inlocuiesteFirul): it no longer asks, runs requests, stops,
		or cleans the session; the new thread does these."""
		return threading.current_thread() not in getattr(self, "_fire_inlocuite", ())

	def _ocupatRetea(self):
		"""The session thread is in an HTTP request that still has a timeout (_posteazaHttp returns it safely until then)."""
		pana = _httpInCurs.get(getattr(self._fir, "ident", None))
		return pana is not None and time.monotonic() < pana

	def _inlocuiesteFirul(self, secunde):
		"""ASF0612A (AS536): watchdog (HdsAsistentaPaza.replace) sees the session thread motionless for `secunde` outside a team
		request and an HTTP request with timeout. Starts another thread on the same session (same id, secret, ultim_seq,
		state file: nothing is lost, server learns nothing), and the old one, when it wakes up, exits without effect
		(_myThread). Only one line in the interface log, for the team. -> True if it started the new thread."""
		vechi = self._fir
		if self._stop.is_set() or vechi is None or not vechi.is_alive() or vechi is threading.current_thread():
			return False
		stiva = _stivaFir(vechi, 8)
		nou = threading.Thread(target=self._bucla_inlocuita, name="HdsAsistenta")
		nou.daemon = True
		self._fire_inlocuite.add(vechi)
		self._fir = nou
		try:
			nou.start()
		except Exception as e:
			self._fir = vechi
			self._fire_inlocuite.discard(vechi)
			_jurnal("firul sesiunii sta de %d s; firul nou nu a pornit: %s" % (int(secunde), type(e).__name__))
			return False
		_jurnal("firul sesiunii sta de %d s (%s); am pornit altul pe aceeasi sesiune, ultima cerere %d" % (
			int(secunde), " <- ".join(stiva[:6]) or "fara stiva", self.ultim_seq))
		return True

	def _bucla_inlocuita(self):
		"""Thread started by _inlocuiesteFirul: request loop and, at the end, stop as in _ruleaza."""
		try:
			self._bucla_cereri()
		except Exception as e:
			if self._firulMeu():
				_jurnal("firul inlocuitor: %s" % e)
				self.opreste("eroare: %s" % type(e).__name__)
		finally:
			if self._firulMeu():
				self.jurnal.adauga(_t("oprită (%s)") % textMotiv(self.motiv_oprire) if self.motiv_oprire else _t("oprită"))
				_ultimaOprire[0] = {"id": self.id, "motiv": self.motiv_oprire, "cu_echipa": self.ultim_seq > 0}
				self._pune_stare(OPRIT)
				self._curata(self._scrieOprirea())
				_uita(self)

	def _ruleaza(self):
		try:
			if not self._pornesteCuInternet():
				return
			if not self._asteapta_aprobare():
				return
			self._bucla_cereri()
		except Exception as e:
			_jurnal("firul: %s" % e)
			if not self._firulMeu():
				pass
			elif not self.id:
				self._esecPornire(_motivRetea(e))
			else:
				self.opreste("eroare: %s" % type(e).__name__)
		finally:
			# ASF0612A: a thread replaced by the guard does not clean the session, which continues on the new thread.
			if self._firulMeu():
				self.jurnal.adauga(_t("oprită (%s)") % textMotiv(self.motiv_oprire) if self.motiv_oprire else _t("oprită"))
				# For the end announcement (textSfarsit): how it stopped and if the team entered (sent at least one request).
				_ultimaOprire[0] = {"id": self.id, "motiv": self.motiv_oprire, "cu_echipa": self.ultim_seq > 0}
				self._pune_stare(OPRIT)
				self._curata(self._scrieOprirea())
				_uita(self)

	def _pornesteCuInternet(self):
		termen = _acum() + (TIMP_ASTEAPTA_INTERNET_S if asteaptaInternet() else 0)
		# PZR0512A: our server that doesn't respond has its own wait, even without the internet option.
		termen_server = _acum() + TIMP_ASTEAPTA_SERVER_S
		pas_server = PAS_ASTEAPTA_SERVER_S
		self._reincearca_pornire = True
		try:
			while not self._stop.is_set():
				self._motiv_pornire = verificaPornire()
				if self._stop.is_set():
					return False
				if not self._motiv_pornire:
					self._pune_stare(INREGISTRARE)
					if self._inregistreaza():
						self._asteapta_internet = False
						self._asteapta_server = False
						return True
				motiv = self._motiv_pornire or "internet"
				if motiv == "server":
					ramas = termen_server - _acum()
					if ramas <= 0:
						self._reincearca_pornire = False
						self._esecPornire(motiv)
						return False
					if not self._asteapta_server:
						self.jurnal.adauga(_t(TEXT_ASTEAPTA_SERVER))
						self._spuneVpn(motiv)
					self._asteapta_server = True
					self._asteapta_internet = False
					self._pune_stare(VERIFICARE)
					pas = min(pas_server, ramas)
					pas_server = min(pas_server * 2, PAS_ASTEAPTA_SERVER_MAX_S)
					if self._stop.wait(pas):
						return False
					continue
				if self._asteapta_server:
					# The server responded, but now the internet is missing: the internet wait is counted from now.
					self._asteapta_server = False
					termen = _acum() + (TIMP_ASTEAPTA_INTERNET_S if asteaptaInternet() else 0)
				ramas = termen - _acum()
				if motiv in ("refuz", "https") or ramas <= 0:
					self._reincearca_pornire = False
					self._esecPornire(motiv)
					return False
				if not self._asteapta_internet:
					self.jurnal.adauga(_t(TEXT_ASTEAPTA_INTERNET))
					self._spuneVpn(motiv)
				self._asteapta_internet = True
				self._pune_stare(VERIFICARE)
				if self._stop.wait(min(PAS_ASTEAPTA_INTERNET_S, ramas)):
					return False
			return False
		finally:
			self._reincearca_pornire = False
			self._asteapta_internet = False
			self._asteapta_server = False

	def _esecPornire(self, motiv):
		if self._reincearca_pornire:
			self._motiv_pornire = motiv
			return
		global _eroare_pornire
		_eroare_pornire = motiv
		self.jurnal.adauga(_t(ERORI_PORNIRE.get(motiv, ERORI_PORNIRE["internet"])))
		self._spuneVpn(motiv)
		self.opreste("fara-server")

	def _spuneVpn(self, motiv):
		"""RUA1312A: in Russia, some providers limit the connection to our server: VPN advice in the log, once per
		session (at the first wait or at a failed start)."""
		if getattr(self, "_vpn_spus", False):
			return
		vpn = sfatVpnEsec(motiv)
		if vpn:
			self._vpn_spus = True
			self.jurnal.adauga(vpn)

	def _inregistreaza(self):
		# Random number of this session: every team request has it in the signed bytes (verificaCerere). PZR0512A:
		# same for retries and a new press after a failed recording (NONCE_REFOLOSIT_S), so the server can provide the
		# same session instead of a new one: while the server was blocked (05.12 16:43-17:45), a receiver left 22
		# sessions on the server, each with a different number.
		if not self.nonce:
			with _lacatNonce:
				vechi, cand = _nonceRatat
			self.nonce = vechi if vechi and 0 <= _acum() - cand <= NONCE_REFOLOSIT_S else os.urandom(16).hex()
		corp = {"v": PROTOCOL, "model": _model(), "imagine": _versiuneImagine(), "nivel": self.nivel,
			"durata_min": self.durata_min, "limba": self.limba, "nonce": self.nonce}
		# Who requests help (fingerprint; for a beta tester, both registration and name), so the team knows whose receiver it is.
		corp.update(_cine())
		# Optional fields only when the human said something: otherwise the body is the previous one.
		if self.nevoie:
			corp["nevoie"] = self.nevoie
		if self.detalii:
			corp["detalii"] = self.detalii
		cod, o = _ceruta(self.server + "inregistreaza", "POST", corp, {})
		if cod == 0 or cod >= 500 or cod == 404 or (cod == 403 and not o.get('eroare')):
			motiv = getattr(_ultimaEroareHttp, "motiv", "") if cod == 0 else "server"
			if motiv in ("", "internet") and _internetMerge():
				# Start verification (DNS and HTTPS) passed just now: the timeout is at our server (PZR0512A).
				motiv = "server"
			_noteazaNonce(self, self.nonce)
			self._esecPornire(motiv or "internet")
			return False
		if not (200 <= cod < 300) or not o.get("id") or not o.get("secret") or not o.get("cod"):
			# Refused: the number is no longer reused.
			_noteazaNonce(self, None, numai_daca=self.nonce)
			self._esecPornire("refuz")
			return False
		_noteazaNonce(self, None)
		self.id = str(o["id"])[:64]
		self.secret = str(o["secret"])[:128]
		self.cod = re.sub(r"\D", "", str(o["cod"]))[:6]
		self.pana_la_ora = None if self.permanenta() else _oraPerete() + self.durata_min * 60
		self._ancoreazaCeasul()
		self.stare = ASTEAPTA
		self._scrie_stare()
		self._pune_stare(ASTEAPTA)
		self.jurnal.adauga(_t("pornită (%s, nivel %s, %d minute, text v%d)")
			% (_t(ORIGINI[self.de_la]) if self.de_la in ORIGINI else self.de_la,
			self.nivel, self.durata_min, self.versiune_text))
		self.jurnal.adauga(_t("cerere trimisă, aștept echipa"))
		return True

	def _asteapta_aprobare(self):
		# The server limits the wait; a deleted session cannot be resumed.
		while not self._stop.is_set():
			if self.expirata():
				self.jurnal.adauga(_t("s-a terminat timpul ales"))
				self.opreste("termen")
				return False
			self._trimiteDurata()
			inceput = _acum()
			cod, o = _ceruta(self.server + "stare?id=" + self.id, "GET", None, {"X-Secret": self.secret})
			self._urmeazaServerul(cod, inceput)
			stare = self._stareServer(cod, o)
			if stare == "conectat":
				self._activ = _acum()
				self._pune_stare(CONECTAT)
				self._scrie_stare()
				self.jurnal.adauga(_t("conectat"))
				return True
			if stare in ("respins", "inchis", "expirat"):
				self.jurnal.adauga(textMotiv(stare))
				self.opreste(stare)
				return False
			self._asteapta_pas(self._pas())
		return False

	def _copia_inainte(self):
		"""Once per session, when the team has entered, before the first request: settings copy (faCopieAsistenta), for "Put
		back as it was". Only at level B (A changes nothing) and only with the receiver's ctx
		(Screens/HdsAsistentaSemn.ctxReceptor), which gives ctx["setari_acum"]: current settings (config.pickle() on the
		enigma2 thread); if it doesn't respond in time (None), fa_copia takes the file from disk. A session resumed with the
		same ID (state file, "copy") doesn't do it again; copie_pentru is written after the attempt, successful or not,
		before the first request: after the team changed something, a new copy would no longer be "as it was". A failed copy
		is just a log line; the session continues."""
		if not self.id or self.copie_pentru == self.id or self._stop.is_set():
			return
		setari_acum = self.ctx.get("setari_acum")
		if setari_acum is None:
			return
		try:
			text = setari_acum()
			if text is not None and not isinstance(text, str):
				text = None
		except Exception as e:
			_jurnal("setarile de acum: %s" % type(e).__name__)
			text = None
		try:
			# Blue "Put back as it was" only after the first team change (SEMN_FARA_SCHIMBARI).
			ok, motiv = faCopieAsistenta(text, fara_schimbari=True)
		except Exception as e:
			ok, motiv = False, type(e).__name__
		self.copie_pentru = self.id
		if getattr(self, "_copie_depasita", False):
			# A control request ran before the copy finished (_asteapta_copia): the sign written by faCopieAsistenta would hide
			# Blue, even though the team already changed something.
			_scoateSemnul()
		if self._stop.is_set():
			# ASI7: the copy runs on its own thread and can finish after Stop; the state file deleted by _curata is not
			# written again (the session would resume at the next boot), nor is the stopped session log.
			return
		self._scrie_stare(numai_daca_exista=True)
		if ok:
			self.jurnal.adauga(_t(TEXT_COPIE_FACUTA))
			if os.path.islink(DOSAR_COPIE):
				self.jurnal.adauga(_t("Copia este pe un mediu extern. Păstrează-l conectat pentru restaurare."))
		else:
			self.jurnal.adauga(_t(TEXT_COPIE_RATATA) % motiv)

	def _porneste_copia(self):
		"""Settings copy on its own thread (ASI7, 22.11.2026, support 190608: on the request thread it held for 4-5 minutes without
		any request, stick with 25 mounted slots). Team reads leave immediately; the first request that changes something waits for
		it (_asteapta_copia), so the copy remains "as it was". Once per session, like _copia_inainte."""
		if getattr(self, "_fir_copie", None) is not None:
			return
		if not self.id or self.copie_pentru == self.id or self._stop.is_set():
			return

		def lucru():
			try:
				self._copia_inainte()
			except Exception as e:
				_jurnal("copia setarilor: %s" % type(e).__name__)
		fir = threading.Thread(target=lucru, name="HdsAsistentaCopie")
		fir.daemon = True
		self._fir_copie = fir
		fir.start()

	def _asteapta_copia(self):
		"""Before the first control request (those that change something on the receiver): the settings copy must be ready. -> False
		after Stop (the request is no longer made), otherwise True."""
		fir = getattr(self, "_fir_copie", None)
		if fir is not None and fir.is_alive():
			self.jurnal.adauga(_t(TEXT_ASTEAPTA_COPIA))
			# At most TERMEN_COPIE_S: on a receiver with many plugins and / almost full, the first control request waited
			# 9 minutes for the copy, without any response to the team (support 533827, 25.11.2026); after the timeout,
			# the request proceeds, and the copy finishes on its own thread (files read after may catch the first change).
			sfarsit = time.time() + TERMEN_COPIE_S
			while fir.is_alive() and not self._stop.is_set() and time.time() < sfarsit:
				fir.join(1)
			if fir.is_alive() and not self._stop.is_set():
				self._copie_depasita = True
				_jurnal("copia setarilor nu e gata dupa %d s: prima schimbare a echipei merge inainte" % TERMEN_COPIE_S)
		return not self._stop.is_set()

	def _citeste_cereri(self, url):
		"""Resume a truncated poll without moving the signed request cursor."""
		antete = {"X-Secret": self.secret}
		while not self._stop.is_set() and self._firulMeu() and not self.expirata():
			semn, text, limita = self._cerere_partiala or (None, "", 0)
			if text and _acum() >= limita:
				_jurnal("cereri: prefix expirat (%d B), reiau de la zero" % len(text))
				self._cerere_partiala = None
				semn, text = None, ""
			mic = bool(text) or _acum() < self._bucati_pana
			cod, o = _ceruta(url + ("&bucata=%d" % len(text) if mic else ""), "GET", None, antete)
			if not self._firulMeu():
				return 0, {}
			if cod == 0 or cod >= 500 or (cod == 200 and not o):
				if not mic or cod == 200:
					_jurnal("cereri: raspuns incomplet sau indisponibil (HTTP %d, poz %d)" % (cod, len(text)))
				self._bucati_pana = _acum() + 300
				self._activ = _acum()
				return (0 if cod == 200 else cod), {}
			if cod != 200:
				return cod, o
			if not mic or "bucata" not in o:
				self._cerere_partiala = None
				return cod, o
			self._activ = _acum()
			parte, total = o.get("bucata"), o.get("total")
			if not (isinstance(parte, str) and 0 < len(parte) <= BUCATA
					and type(total) is int and len(text) + len(parte) <= total <= 65536
					and o.get("poz") == len(text) and isinstance(o.get("s"), str)
					and (not text or semn == o["s"])):
				_jurnal("cereri: fragment invalid la poz %d, reiau de la zero" % len(text))
				self._cerere_partiala = None
				return 0, {}
			text += parte
			self._bucati_pana = _acum() + 300
			if len(text) == total:
				self._cerere_partiala = None
				o["cereri"] = [{"c": text, "s": o["s"]}]
				return cod, o
			self._cerere_partiala = (o["s"], text, _acum() + PAUZA_BUCATI_S)
			self.paza.poll(cod)
			self._asteapta_pas(1)  # The relay allows one request per second plus a short burst.
		return 0, {}

	def _bucla_cereri(self):
		self.paza.start()
		# Settings copy on its own thread (and on a session resumed after reboot, if it wasn't attempted); reads don't wait
		# for it, the first change does (_face_cerere).
		try:
			self._porneste_copia()
		except Exception as e:
			_jurnal("copia setarilor: %s" % type(e).__name__)
		# ASF0612A: after every step that can wait, a thread replaced by the guard (_inlocuiesteFirul) exits without effect, and the good
		# thread beats (paza.bataie), so the guard sees it's not stuck.
		while not self._stop.is_set() and self._firulMeu():
			self.paza.bataie()
			if self.expirata():
				self.jurnal.adauga(_t("s-a terminat timpul ales"))
				self.opreste("termen")
				return
			self._trimiteDurata()
			url = "%scereri?id=%s&dupa=%d" % (self.server, self.id, self.ultim_seq)
			self._livreaza_raspuns()
			if not self._firulMeu():
				return
			inceput = _acum()
			cod, o = self._citeste_cereri(url)
			if not self._firulMeu():
				return
			self.paza.poll(cod)
			self._urmeazaServerul(cod, inceput)
			stare = self._stareServer(cod, o)
			if stare in ("inchis", "expirat", "respins"):
				self.opreste(stare)
				return
			for exterior in (o.get("cereri") or [])[:20]:
				# Retry a pending reply once per poll, not once per queued request.
				if self.raspuns_netrimis is not None or self._stop.is_set() or not self._firulMeu():
					break
				self._face_cerere(exterior)
				self._activ = _acum()
				self.paza.bataie()
			self._asteapta_pas(self._pas())

	def _face_cerere(self, exterior):
		if self._stop.is_set():
			return
		# The result of the previous request reaches the team before another execution.
		if getattr(self, "raspuns_netrimis", None) is not None and not self._livreaza_raspuns():
			return
		if not self._firulMeu():
			return
		bun, date, motiv = verificaCerere(exterior, self.id, self.ultim_seq, nonce=self.nonce)
		if not bun:
			amprenta = _amprentaCerere(exterior)
			if amprenta in self._refuzate:
				# Already refused, without a good signature: the server gives it at every query (seq > ultim_seq),
				# but has only one log line and one response.
				return
			self.jurnal.adauga(_t("cerere refuzată: %s") % motiv)
			# ultim_seq moves only when the signature and session are good (data = {"seq"}: the catalog refused it). Until
			# 0.7.9 it also moved after an UNVERIFIED seq: a server could send a fake request with a very high seq, and
			# all true requests after it were refused "old-seq" (el bandido, LegitFTA 28717 post-110339).
			seq = _seq_din(exterior)
			if seq is not None and seq > self.ultim_seq:
				# And the team learns it was refused (otherwise it would wait for a response that never comes): a short response
				# with the reason, only for a new seq (a resumed request receives nothing).
				try:
					self._trimite_raspuns(seq, _op_din(exterior), Broker.Rezultat(1,
						text="(cerere refuzata de receptor: %s)" % motiv))
				except Exception as e:
					_jurnal("raspunsul la cererea refuzata: %s" % type(e).__name__)
			if date:
				self.ultim_seq = date["seq"]
				self._scrie_stare()
			else:
				self._refuzate = (self._refuzate + [amprenta])[-REFUZATE_MAX:]
			return
		seq, op, args = date["seq"], date["op"], date["args"]
		intrare = Catalog.gaseste(op)
		fel_cat = intrare["fel"] if intrare else ""
		fel = {"citire": _t("citire"), "control": _t("control")}.get(fel_cat, _t("probă"))
		eticheta = _t(intrare["text"]) if intrare else op
		if op == "taste" and args:
			# the user sees which keys the team presses
			eticheta = "%s: %s" % (eticheta, args[0])
		elif op == "text" and args:
			eticheta = "%s: %s" % (eticheta, _t("%d semne") % len(args[0]))
		elif op == "citeste" and args:
			# The human sees which file or folder the team is reading.
			eticheta = "%s: %s" % (eticheta, args[0])
		if op in ("citeste", "jurnal") and len(args) > (1 if op == "citeste" else 2) and args[-1]:
			# "from byte": and the human sees from where.
			eticheta = "%s %s" % (eticheta, _t("(de la octetul %s)") % args[-1])
		if op == "mesaj" and args and isinstance(args[0], str) and args[0].strip():
			# entire message, as on TV: user rereads it here and on the web (stays on screen until their first
			# key); web page bar also shows it (ultimulMesaj)
			text = " ".join(args[0].split())
			# MSG1412A: since 0.8.2 the message also has lines (up to 2000 characters); the web banner keeps them, the log remains on one
			# line.
			_ultimulMesaj[0] = {"id": self.id, "text": curataConcluzii(args[0]) or text, "ora": _oraPerete()}
			self.jurnal.adauga("%s %s" % (_t("Mesaj de la HD Satelit:"), text))
		else:
			self.jurnal.adauga("%s: %s" % (fel, eticheta))
		if fel_cat not in ("citire", "proba") and not self._asteapta_copia():
			# Settings copy (on its own thread) ready before the first change: "Put back as it was" remains as it was (ASI7);
			# reads and probes (message, question, capture, conclusions: change nothing) don't wait for it. After Stop, the
			# request is no longer made.
			return
		if not self._firulMeu():
			# ASF0612A: the thread was replaced while waiting for the copy; the new thread makes the request (same seq), not twice.
			return
		if fel_cat == "control":
			# First team change: from now on "Put back as it was" makes sense; before running, because an interface
			# restart (restarts, keys, a setting) can come before the response.
			_scoateSemnul()
		# Any request (and reads): the banner says the team is working.
		_ultimControl[0] = _acum()
		# Any operation can be interrupted. The execution number and sign are written together,
		# before the broker, including for reads and probes. We do not keep request arguments.
		with self._lacat:
			# ASF0612A: taking the request under lock. Two threads (one replaced by the guard while waiting in fsync and the new one,
			# or two replacements) can pass the checks above with the same seq; only the first one to take the lock does it.
			if not self._firulMeu() or seq <= self.ultim_seq:
				return
			self.cerere_inceputa = {"seq": seq, "op": op}
			self.ultim_seq = seq
			salvata = self._scrie_stare()
			# Another writer may reset the diagnostic as soon as the lock is released.
			eroare = self._eroare_stare
		if salvata is False:
			text = _t("Cererea %d nu a fost executată: starea nu s-a putut salva. Trimite o cerere nouă pentru reîncercare.") % seq
			if eroare is not None:
				text += " (operatie=%s stadiu=%s errno=%d)" % (eroare["operatie"], eroare["stadiu"], eroare["errno"])
			self._trimite_raspuns(seq, op, Broker.Rezultat(1,
				text=text))
			return
		if self._stop.is_set() or not self.activa() or not self._firulMeu():
			return
		_anunta()
		# Stop: op "question" waits for the human's response and exits as soon as support stops (asteaptaRaspuns).
		self.paza.operation = op
		try:
			rez = self._ruleazaCuTermen(seq, op, args)
		finally:
			self.paza.operation = ""
			# After a long request (up to its timeout), the guard does not count the request time as a stuck thread.
			self.paza.bataie()
		_ultimControl[0] = _acum()
		if op == "concluzii":
			# The team sent the conclusions: it finished, until another request.
			if rez.cod_iesire == 0:
				_terminat[0] = self.id
		elif op != "mesaj":
			_terminat[0] = None
		self.jurnal.adauga(_t("    răspuns: cod %d, %d octeți") % (rez.cod_iesire, rez.marime()))
		self._trimite_raspuns(seq, op, rez)

	def _ruleazaCuTermen(self, seq, op, args):
		"""Return one result per sequence. A confirmed answer can outlive the GUI wait."""
		ctx = dict(self.ctx, nivel=self.nivel, stop=self._stop)
		gata = threading.Event()
		stare = {}
		termen = termenCerere(op, args)
		if op == "comanda":
			ctx["stop"] = _StopComanda(self._stop, termen)
			self.paza.command_http = None
		cerere = ({"sesiune": self, "seq": seq, "q": None, "pana": _acum() + termen,
			"inchisa": False, "anulata": False} if op == "intrebare" else None)

		def lucru():
			_cerereIntrebare.context = cerere
			try:
				stare["rez"] = Broker.ruleaza(op, args, ctx)
			except BaseException as e:
				stare["eroare"] = e
			finally:
				del _cerereIntrebare.context
				gata.set()
				if stare.get("abandonata") and not (cerere and cerere.get("confirmata")):
					_jurnal("cererea %s (%s) a terminat dupa termen; raspunsul ei nu mai pleaca" % (seq, op))

		fir = threading.Thread(target=lucru, name="HdsAsistentaCerere")
		fir.daemon = True
		# The block diagnostic (HdsAsistentaPaza) also shows the stack of this thread, not just the session thread that is waiting.
		self._firCerere = fir
		fir.start()
		try:
			if not (_asteaptaCerereaIntrebare(gata, cerere) if cerere is not None else gata.wait(termen)):
				stare["abandonata"] = True
				if not gata.is_set():
					if cerere is not None and cerere.get("confirmata"):
						return Broker.rezultatIntrebareConfirmata(textRaspunsIntrebare(cerere["q"]))
					stiva = _stivaFir(fir)
					if op == "comanda":
						self._jurnalTermenComanda(seq, "broker")
					_jurnal("cererea %s (%s) tine peste %d s: raspuns de timp depasit, bucla merge mai departe; %s" % (
						seq, op, termen, " <- ".join(stiva[:6])))
					self.jurnal.adauga(_t("The request did not finish in %d s; the next requests continue.") % termen)
					text = ("(timp depasit: %s nu a terminat in %d s; cererea ramane pe firul ei, bucla sesiunii merge mai "
						"departe)" % (op, termen))
					if stiva:
						text += "\nunde a ramas (fisier:rand functie, cel mai adanc intai):\n" + "\n".join("  " + r for r in stiva)
					return Broker.Rezultat(1, text=text)
		finally:
			if cerere is not None:
				with _lacatIntrebare:
					cerere["inchisa"] = True
					q = cerere["q"]
					if q is not None and not q.gata.is_set():
						q.fara = "oprita"
						q.gata.set()
			self._firCerere = None
		if "eroare" in stare:
			raise stare["eroare"]
		rez = stare.get("rez")
		if op == "comanda" and getattr(rez, "cod_iesire", None) == 124:
			self._jurnalTermenComanda(seq, "shell-124")
		return rez

	def _jurnalTermenComanda(self, seq, phase):
		# Correlate with the watchdog even if the command ends before the full stall report.
		_jurnal("comanda seq=%d phase=%s %s UI=%s" % (seq, phase, self.paza.timeline(),
			" <- ".join(_stivaFir(threading.main_thread(), 8))))

	def _contactInAsteptare(self, cerere=None, comanda=None):
		"""Report the current question phase (cerere) or a running command (comanda) without polling for more work.
		A late reply is ignored when the command or the session has changed."""
		def vie():
			return _sesiune is self and not self._stop.is_set() and self.activa() \
				and not self.expirata() and self._firulMeu() and (comanda is None or
					(self._firCerere is comanda and self.paza.operation == "comanda" and comanda.is_alive()))
		if not vie():
			return
		antete = {"X-Secret": self.secret}
		if cerere is not None:
			# Snapshot only this request. Never send titles, answers or drafts.
			with _lacatIntrebare:
				q = cerere["q"]
				if q is not None and _intrebare[0] is q and q.sesiune is self and not q.gata.is_set() and q.ramasS() > 0:
					faza = q.motiv_afisare if q.asteapta_afisarea else "raspuns"
					if faza:
						antete["X-HDS-Intrebare"] = "%d:%s" % (cerere["seq"], faza)
		inceput = _acum()
		try:
			cod, raspuns = _ceruta(self.server + "stare?id=" + self.id, "GET", None, antete)
		except Exception:
			# A failed heartbeat must not replace the final answer.
			cod, raspuns = 0, {}
		# Account for the timeout before testing the local deadline again.
		self._urmeazaServerul(cod, inceput)
		if not vie():
			return
		if comanda is None:
			self.paza.poll(cod)
		else:
			self.paza.command_http = cod
		stare = self._stareServer(cod, raspuns)
		if stare in ("inchis", "expirat", "respins"):
			self.opreste(stare)

	def _trimite_raspuns(self, seq, op, rez):
		if self._stop.is_set():
			return
		corp = self._corp_raspuns(seq, op, rez)
		if self.cerere_inceputa is not None and self.cerere_inceputa["seq"] == seq:
			self._pastreaza_raspuns(corp)
			self._livreaza_raspuns()
		else:
			# Protocol refusals are not started executions and do not stop good requests.
			self._ceruta_raspuns(corp)

	def _corp_raspuns(self, seq, op, rez):
		if rez.octeti is not None:
			date = rez.octeti
			tip = rez.tip
		else:
			date = (rez.text or "").encode("utf-8", "replace")
			tip = "text"
		gz = base64.b64encode(gzip.compress(date)).decode("ascii")
		corp = {"v": PROTOCOL, "seq": seq, "op": op, "cod_iesire": rez.cod_iesire, "tip": tip,
			"marime": len(date), "raspuns_gz": gz}
		if op == "captura" and tip in ("png", "jpg") and hasattr(date, "cadru"):
			corp["cadru"] = date.cadru
		return corp

	def _pastreaza_raspuns(self, corp):
		with self._lacat:
			self.raspuns_netrimis = corp
			self.cerere_inceputa = None
			self._esecuri_raspuns = self._esecuri_la_intrebare = 0
			return self._scrie_stare()

	def _livreaza_raspuns(self):
		corp = self.raspuns_netrimis
		if corp is None:
			if (getattr(self, "_disc_vechi", False) and time.monotonic() >= getattr(self, "_disc_vechi_dupa", 0)
					and not self._stop.is_set() and self._firulMeu()):
				# UNR1712Z: the copy of the acknowledged reply leaves stare.json once the root has room; on a root that
				# stays full, one try a minute (not a failed save and a log line on every poll)
				if self._scrie_stare():
					self._disc_vechi = False
				else:
					self._disc_vechi_dupa = time.monotonic() + 60
			return True
		# A result already durable can leave even when an identical rewrite would fail (e.g., ENOSPC).
		# If it wasn't saved, it remains in RAM and doesn't leave until the full save, as before.
		if self._stop.is_set() or not self._firulMeu():
			return False
		with self._lacat:
			# the save and its errno under one lock (the GUI thread saves too)
			nesalvat = self._raspuns_salvat is not corp and not self._scrie_stare()
			plina = nesalvat and self._radacinaPlina()
		if nesalvat:
			if not plina:
				return False
			# UNR1712Z (ASB0712A, coordinator 17.12.2026 21:58): the root is completely full, not even the short note fits.
			# The team gets the reply (unsaved) instead of silence; any other write error keeps ASD1012A.
			if getattr(self, "_nesalvat_anuntat", None) is not corp:
				self._nesalvat_anuntat = corp
				_jurnal("persistenta: radacina plina, raspunsul la cererea %s pleaca nesalvat" % corp.get("seq"))
		trimis = self._ceruta_raspuns(corp)
		paza = getattr(self, "paza", None)
		if paza is not None and self._firulMeu():
			# ASB0712A: a large body may take up to its total deadline; the guard does not count that as a stuck thread
			paza.bataie()
		if not trimis:
			self._raspunsCazut(corp)
			return False
		with self._lacat:
			if self._stop.is_set() or not self._firulMeu():
				return False
			# A delayed ACK of the same result does not delete the next request's result.
			if self.raspuns_netrimis is not corp:
				return self.raspuns_netrimis is None
			self.raspuns_netrimis = None
			self._esecuri_raspuns = self._esecuri_la_intrebare = 0
			if not self._scrie_stare():
				if self._radacinaPlina():
					# UNR1712Z: the server has it; the old copy may stay on disk (after a restart it is sent again and gets
					# "deja", nothing runs twice), but it no longer blocks the next requests on a full root. The next
					# successful save (any request or poll) clears it.
					_jurnal("persistenta: radacina plina, raspunsul la cererea %s a ajuns la server; merg mai departe"
						% corp.get("seq"))
					self._disc_vechi, self._disc_vechi_dupa = True, 0
					return True
				self.raspuns_netrimis = corp
				return False
		return True

	def _raspunsCazut(self, corp):
		"""ASB0712A: the pending reply does not keep the session mute. While the server answers the polls (or refuses the
		body with 413 and the pieces cannot help), after ESECURI_RASPUNS_MAX failed attempts a short one leaves in its place
		(same seq and op, with the reason, the size and the tail of the output, _raspunsScurt); if not even that one leaves,
		a log line stays and the requests go on. Without a server (no internet, _fara_server_din) the reply waits whole,
		however many attempts fail. A transfer in pieces (FAG1612F) that moves forward resets the count (_trimite_bucati)."""
		cod = getattr(self, "_cod_raspuns", 0)
		if cod == 429 or (cod != 413 and getattr(self, "_fara_server_din", None) is not None):
			# too many requests (429) passes by itself; without a server the reply waits
			return
		self._esecuri_raspuns = getattr(self, "_esecuri_raspuns", 0) + 1
		if cod != 413 and self._esecuri_raspuns < ESECURI_RASPUNS_MAX:
			return
		motiv = ("server %d" % cod) if cod else (getattr(_ultimaEroareHttp, "motiv", "") or "internet")
		n = self._esecuri_raspuns
		scurt = corp is getattr(self, "_raspuns_scurt", None)
		# outside the lock (the GUI thread takes it too): unpacking the large output for the tail
		nou = None if scurt else _raspunsScurt(corp, "nu a ajuns la server dupa %d incercari (%s)" % (n, motiv))
		with self._lacat:
			if self.raspuns_netrimis is not corp:
				return
			self._esecuri_raspuns = self._esecuri_la_intrebare = 0
			if getattr(self, "_raspuns_partial", None) is not None and self._raspuns_partial[0] is corp:
				self._raspuns_partial = None
			if getattr(self, "_raspuns_esuat", None) is corp:
				self._raspuns_esuat = None
			if scurt:
				self.raspuns_netrimis = None
				text = "nici raspunsul scurt la cererea %s nu a ajuns la server (%s); merg mai departe" % (corp.get("seq"), motiv)
			else:
				self.raspuns_netrimis = self._raspuns_scurt = nou
				text = "raspunsul la cererea %s (%d octeti) nu a ajuns la server dupa %d incercari (%s); pleaca unul scurt" % (
					corp.get("seq"), int(corp.get("marime") or 0), n, motiv)
			self._scrie_stare()
		_jurnal(text)

	def _ceruta_raspuns(self, corp):
		if self._stop.is_set():
			return False
		self._cod_raspuns = 0
		inceput = _acum()
		try:
			if self._raspuns_partial and self._raspuns_partial[0] is corp:
				return self._trimite_bucati(corp)
			cod, o = _ceruta(self.server + "raspuns?id=" + self.id, "POST", corp, {"X-Secret": self.secret})
		except Exception as e:
			_jurnal("raspuns: %s" % type(e).__name__)
			cod, o = 0, {}
		# The first timeout can occur while sending a large reply, before the next poll.
		if cod == 0 or cod >= 500:
			self._urmeazaServerul(cod, inceput)
		self._cod_raspuns = cod
		if (cod == 200 and o.get("ok") is True) or (cod == 409 and o.get("eroare") == "deja"):
			self._raspuns_esuat = None
			return True
		if len(corp.get("raspuns_gz", "")) > BUCATA_SCURTA and (cod in (0, 413) or cod >= 500 or (cod == 200 and not o)):
			# Allow one ordinary retry after a transient outage, independently of GET.
			if cod != 413 and self._raspuns_esuat is not corp:
				self._raspuns_esuat = corp
				return False
			return self._trimite_bucati(corp)
		return False

	def _trimite_bucati(self, corp):
		"""Keep the full durable result until the relay confirms the final commit."""
		date = corp["raspuns_gz"]
		if self._raspuns_partial is None or self._raspuns_partial[0] is not corp:
			self._raspuns_partial = (corp, hashlib.sha256(date.encode("ascii")).hexdigest(), 0)
		_, sha, poz = self._raspuns_partial
		meta = dict(corp)
		del meta["raspuns_gz"]
		url = self.server + "raspuns-bucata?id=" + self.id
		while not self._stop.is_set() and self._firulMeu() and not self.expirata():
			sfarsit = min(poz + BUCATA_SCURTA, len(date))
			p = dict(meta, poz=poz, total=len(date), sha256=sha, bucata=date[poz:sfarsit])
			cod, o = _ceruta(url, "POST", p, {"X-Secret": self.secret})
			if not self._firulMeu():
				return False
			if cod != 404:
				# UNR1712Z: _raspunsCazut sees the code of the piece; a relay without pieces (404) keeps the code of the
				# ordinary POST (a 413 there then means the reply cannot leave whole)
				self._cod_raspuns = cod
			if (cod == 200 and sfarsit == len(date) and o.get("ok") is True) or (cod == 409 and o.get("eroare") == "deja"):
				# A broken upload can be the first indication of a short link.
				self._bucati_pana = _acum() + 300
				self._raspuns_partial = None
				self._raspuns_esuat = None
				return True
			if cod == 409 and o.get("eroare") == "pozitie":
				# Either the previous ACK was lost or the relay restarted.
				nou = o.get("poz")
				if type(nou) is int and 0 <= nou < len(date):
					if nou > poz:
						# UNR1712Z: the relay already has more (a lost ACK): that is progress, not a stuck reply (ASB0712A)
						self._esecuri_raspuns = self._esecuri_la_intrebare = 0
					self._raspuns_partial = (corp, sha, nou)
				return False
			if cod == 413:
				# Even a single fragment was explicitly rejected. Report failure
				# instead of blocking the queue or treating a partial result as success.
				text = "HTTP 413 (%d B)" % corp["marime"]
				if corp["tip"] == "text":
					text += "\n" + gzip.decompress(base64.b64decode(date))[-1024:].decode("utf-8", "replace")
				scurt = self._corp_raspuns(corp["seq"], corp["op"], Broker.Rezultat(1, text=text))
				cod, o = _ceruta(self.server + "raspuns?id=" + self.id, "POST", scurt, {"X-Secret": self.secret})
				if (cod == 200 and o.get("ok") is True) or (cod == 409 and o.get("eroare") == "deja"):
					self._raspuns_esuat = self._raspuns_partial = None
					return True
				return False
			if cod != 202 or o.get("poz") != sfarsit or sfarsit == len(date):
				if cod == 404:
					# An older relay can only accept an ordinary POST.
					self._raspuns_partial = None
				return False
			poz = sfarsit
			self._raspuns_partial = (corp, sha, poz)
			# UNR1712Z: a transfer that moves forward is not stuck: ASB0712A counts only attempts without progress
			self._esecuri_raspuns = self._esecuri_la_intrebare = 0
			self.paza.poll(cod)
			self._asteapta_pas(1)
		return False

	def _asteapta_pas(self, s):
		self._stop.wait(s)

	def _stareServer(self, cod, raspuns):
		# Only explicit protocol errors close the disappeared session.
		if (cod == 403 and raspuns.get("eroare") == "secret") or \
			(cod == 404 and raspuns.get("eroare") == "necunoscut"):
			return "expirat"
		stare = raspuns.get("stare") if 200 <= cod < 300 else None
		# A GET can succeed just after a failed duration POST. The server still sees
		# the old deadline until the next retry. Explicit closure always wins.
		if stare == "expirat" and self.durata_netrimisa and not self.expirata():
			return None
		return stare

	def _urmeazaServerul(self, cod, inceput=None):
		"""0.7.8 (ASL): while the server doesn't respond (no network, DNS, HTTPS, or server down: code 0 or 5xx), the session
		remains started and keeps asking, but the team sees it as silent. One line in the interface log at the start of the loss (with
		its type) and one at the return (with duration), not at every query; the total leaves at stop (_scrieOprirea). Does not
		discard (it's on the query path)."""
		if (self._stop.is_set() or not self.activa() or not self._firulMeu() or
				(_sesiune is not None and _sesiune is not self)):
			return
		try:
			avea_pana = self._fara_server_din is not None
			self._compenseazaLipsaServerului()
			if cod == 0 or cod >= 500:
				if self._fara_server_din is None:
					self._fara_server_din = _acum() if inceput is None else inceput
					self._pauza_server_mono = self._fara_server_din if not self.permanenta() else None
					self._compenseazaLipsaServerului()
					self.pierderi_retea += 1
					# ASB0712A: the failed attempts of the pending reply since the last good poll most likely failed from
					# this same loss: they do not count (_raspunsCazut), so the reply waits whole
					self._esecuri_raspuns = min(getattr(self, "_esecuri_raspuns", 0),
						getattr(self, "_esecuri_la_intrebare", 0))
					fel = (getattr(_ultimaEroareHttp, "motiv", "") or "internet") if cod == 0 else "server %d" % cod
					_jurnal("reteaua: serverul asistentei nu raspunde (%s); sesiunea ramane pornita si incearca mai departe"
						% fel)
			else:
				self._esecuri_la_intrebare = getattr(self, "_esecuri_raspuns", 0)
				if self._fara_server_din is not None:
					durata = max(0, int(_acum() - self._fara_server_din))
					self._fara_server_din = None
					self._pauza_server_mono = None
					self.fara_server_s += durata
					_jurnal("reteaua: serverul asistentei raspunde din nou, dupa %d s" % durata)
			# The saved wall clock anchor already covers the entire outage on restart.
			# Keep updating the live deadline, but only sync transitions and failed saves.
			if avea_pana != (self._fara_server_din is not None):
				self._salveaza_pana = True
			if self.id and self._salveaza_pana:
				self._salveaza_pana = not self._scrie_stare(numai_daca_exista=True)
		except Exception:
			pass


# When the last request ran (monotonic clock; any op, since 0.7.5, not just control ones): the top banner shows
# TEXT_LUCREAZA as long as it's fresh.
_ultimControl = [None]
# The session ID in which the team sent the conclusions and didn't request anything else after them (None: it hasn't finished).
_terminat = [None]
# how the last session stopped: {"id", "reason", "cu_echipa"} (textSfarsit)
_ultimaOprire = [None]


def terminatAcum(ses=None):
	"""True when the team sent the conclusions in the active session and didn't request anything after them."""
	ses = ses if ses is not None else _sesiune
	return ses is not None and ses.activa() and bool(getattr(ses, "id", None)) and _terminat[0] == ses.id


def lucreazaAcum():
	"""True while the team is working on the receiver (a request in the last LUCREAZA_S seconds), but not after conclusions."""
	t = _ultimControl[0]
	return t is not None and _acum() - t < LUCREAZA_S and not terminatAcum()


def textActivitate(ses=None):
	"""What the team is doing now, for the top banner and web page: "HD Satelit finished..." after conclusions, "HD Satelit
	is working now..." while requests are fresh, otherwise "" (the banner then shows until it is turned on)."""
	ses = ses if ses is not None else _sesiune
	if ses is None or not ses.activa():
		return ""
	q = intrebareDeschisa()
	if q is not None and _sesiune is ses:
		return q["motiv_asteptare"] if q["asteapta_afisarea"] else _t(N_("Întrebarea așteaptă răspunsul tău."))
	if terminatAcum(ses):
		if ses.permanenta():
			return _t(TEXT_TERMINAT_PERMANENT)
		pana = ses.pana_la_ora if ses.pana_la_ora is not None else _oraPerete() + ses.durata_min * 60
		return _t(TEXT_TERMINAT_PANA) % oraSfarsit(pana)
	if lucreazaAcum():
		return _t(TEXT_LUCREAZA)
	return ""


def textConectat(ses=None):
	"""The line under "Started until ..." on the support screen, while the session is connected: what the team is
	doing (textActivitate: "is working now" / "finished...") or, when not working now, TEXT_CONECTAT; "" in other states."""
	ses = ses if ses is not None else _sesiune
	if ses is None or ses.stare != CONECTAT:
		return ""
	return textActivitate(ses) or _t(TEXT_CONECTAT)


def textSfarsit(id_sesiune):
	"""The on-screen announcement at the end of session id_sesiune, when it stopped without a human (the team closed it, time passed) and the
	team had entered; otherwise "" (the human who stops it knows, and a session without a team has nothing to announce)."""
	o = _ultimaOprire[0]
	if not o or not id_sesiune or o.get("id") != id_sesiune or not o.get("cu_echipa"):
		return ""
	if o.get("motiv") == "inchis":
		return _t(TEXT_SFARSIT_ECHIPA)
	if o.get("motiv") in ("termen", "expirat"):
		return _t(TEXT_SFARSIT_TIMP)
	return ""


# ---------------------------------------------------------------- team question (op "question") 0.7.7
# (assistant 755708, Vu+ Solo SE, TODO 16.11 01:10): op "message" is only one-way, and a person gave consent for an
# installation indirectly, via Beta tester > Send message. Op "question" opens on the TV (Screens/HdsAsistentaSemn, a
# MessageBox window) and on the assistant's web page the same question, with No / Yes or with 2-4 short team variants. The
# session thread waits for the user's answer (asteaptaRaspuns, at most INTREBARE_MAX_S) and sends it to the team as a
# response to that request: the server remains the current one (one response per request). Only one question at a time;
# the first response, from TV or web, closes it everywhere. Elapsed time, EXIT, stopping the assistant, or a window that
# could not open are never a response: the text for the team says what it was (textRaspunsIntrebare).
INTREBARE_IMPLICIT_S = 180
INTREBARE_MIN_S = 30
INTREBARE_MAX_S = 300
# Technical budget separate from human time; includes queue, opening, and handing over to the browser.
INTREBARE_AFISARE_S = 300
INTREBARE_CONTACT_S = 20
INTREBARE_VARIANTE_MAX = 4
INTREBARE_VARIANTA_SEMNE = 40
# Without variants: No (chosen, first) and Yes, like the image's Yes/No windows with "No" chosen; the team receives "No" / "Yes".
INTREBARE_DA_NU = (("Nu", N_("No")), ("Da", N_("Yes")))
TEXT_INTREBARE_TITLU = N_("Întrebare de la HD Satelit")
TEXT_INTREBARE_INCHISA = N_("Întrebarea s-a închis între timp.")
# 0.7.8 (RSP): The user can also reply with a short text written by them. The team requests it with
# "*" in variants: "*" alone = only written reply; "Yes|No|*" = variants and the "Write reply" row (last; with "*", 0-3 variants).
# The question window remains on the TV (the question is fully visible, at "*" the row is already selected), and the row opens
# the on-screen keyboard; on the web page, a field and "Send". While the user is typing, the timer
# stays paused until a break of INTREBARE_SCRIS_PAUZA_S without keys. After cancellation, at least INTREBARE_SCRIS_S
# remain. The reply: one row, at most INTREBARE_SCRIS_SEMNE
# characters, sent to the team as "written reply: ..." (passes through the broker's secret filter).
INTREBARE_SCRIS = "*"
INTREBARE_SCRIS_S = 120
INTREBARE_SCRIS_PAUZA_S = 120
INTREBARE_SCRIS_IMPLICIT_S = 300
INTREBARE_SCRIS_SEMNE = 200
TEXT_INTREBARE_SCRIE = N_("Scrie răspunsul")
# MSG1412A (14.12.2026, support AS1031): from 0.8.2 the question (and message) text has up to 2000 characters,
# with rows, in a scrolling window (Screens/HdsAsistentaSemn.HdsIntrebareEchipa). A question longer than
# INTREBARE_TEXT_SCURT receives extra reading time (secundeCitire): 2000 characters = 120 s.
INTREBARE_TEXT_SCURT = 200
INTREBARE_CITIRE_SEMNE = 15
INTREBARE_CITIRE_MAX_S = 120


class Intrebare(object):
	"""A team question: text, variants (keys: what the team receives; labels: what the user sees), deadline and
	reply (variant index or, if written, the user's text: raspunsScris), or why it didn't arrive (none: deadline, exit,
	stopped, replaced, standby, not shown)."""

	def __init__(self, nr, text, chei, etichete, secunde, scris=False, asteapta_afisarea=False):
		self.id = nr
		self.text = text
		self.chei = list(chei)
		self.etichete = list(etichete)
		self.secunde = secunde
		self.scris = bool(scris)
		self.pornita = _acum()
		self.sesiune = _sesiune
		self.pana_afisare = self.pornita + INTREBARE_AFISARE_S
		self.asteapta_afisarea = bool(asteapta_afisarea)
		self.afisata_la = None
		self.pana = self.pornita + secunde
		self.raspuns = None
		self.raspunsScris = None
		self.ciorna = ""
		self.ciorna_ordine = -1
		self.raspunsPartial = False
		self.de_la = ""
		self.dupa_s = 0
		self.fara = ""
		self.aratata = False
		self.motiv_afisare = "interfata" if asteapta_afisarea else ""
		self.dialog_asteptat = ""
		# Reply keyboard now open on TV (incepeScrisul / gataScrisul) and the deadline moved for it.
		self.scria = False
		self.tastatura_deschisa = False
		self.ramas_scris = None
		self.ultima_tasta_scris = None
		self.prelungita = False
		self.gata = threading.Event()

	def pauzaNelimitata(self):
		# Only follow-up questions wait indefinitely for the TV keyboard.
		# The opening prompt uses the same idle timeout on TV and web.
		return self.tastatura_deschisa and not getattr(self, "inceput", False)

	def ramasS(self):
		if self.asteapta_afisarea:
			return self.secunde if _acum() < self.pana_afisare else 0
		ramas, ultima = self.ramas_scris, self.ultima_tasta_scris
		if self.scria and ramas is not None and ultima is not None:
			if self.pauzaNelimitata():
				return max(0, int(round(ramas)))
			pauza = max(0, _acum() - ultima - INTREBARE_SCRIS_PAUZA_S)
			return max(0, int(round(ramas - pauza)))
		ramas = self.pana - _acum()
		if self.afisata_la is not None:
			# After display, we do not cut the last fraction of the response time.
			import math
			return max(0, int(math.ceil(ramas)))
		return max(0, int(round(ramas)))

	def public(self):
		# eticheta_scris (AST8): the written row of the initial question ("Something else, I'll write"); "" = the usual one.
		return {"id": self.id, "text": self.text, "variante": list(self.etichete), "ramas_s": self.ramasS(),
			"scris": self.scris, "eticheta_scris": getattr(self, "eticheta_scris", "") or "",
			"text_initial": getattr(self, "ciorna_inceput", ""),
			"asteapta_afisarea": self.asteapta_afisarea,
			"motiv_asteptare": textAsteptareIntrebare(self) if self.asteapta_afisarea else "",
			"dialog_asteptat": self.dialog_asteptat if self.asteapta_afisarea else "",
			"asteptare_s": max(0, int(_acum() - self.pornita)) if self.asteapta_afisarea else 0,
			"termen_afisare_s": max(0, int(self.pana_afisare - _acum())) if self.asteapta_afisarea else 0}


_intrebare = [None]
# TV/web correlation even after interface restart: an old page does not respond to a new question with the same
# number. 48-bit integers remain exact in JavaScript.
_intrebareNr = [int.from_bytes(os.urandom(6), "big")]
_lacatIntrebare = threading.Lock()
_cerereIntrebare = threading.local()


def _asteaptaCerereaIntrebare(gata, cerere):
	"""Private budget per execution. Only asteaptaRaspuns can communicate a new, finite
	deadline; the keyboard alone does not keep a broker blocked in another operation alive."""
	contact_la = _acum()
	while not gata.is_set():
		with _lacatIntrebare:
			ses = cerere["sesiune"]
			if not cerere["anulata"] and (ses._stop.is_set() or _sesiune is not ses
					or not ses.activa() or ses.expirata()):
				cerere["anulata"] = True
				# We wake up the actual wait, but the cleanup after it remains limited.
				q = cerere["q"]
				if q is not None and not q.gata.is_set():
					q.fara = "oprita"
					q.gata.set()
				cerere["pana"] = min(cerere["pana"], _acum() + TERMEN_CERERE_MARJA_S)
			q = cerere["q"]
			if q is not None and q.gata.is_set():
				# Once editing has ended only the bounded cleanup margin is needed.
				cerere["pana"] = min(cerere["pana"], _acum() + TERMEN_CERERE_MARJA_S)
			ramas = cerere["pana"] - _acum()
			if ramas <= 0:
				# Decide under the same lock as submit. A late worker cannot accept a
				# second answer or create a new dialog after this sequence timed out.
				cerere["inchisa"] = True
				if q is not None and not q.gata.is_set():
					q.fara = "oprita"
					q.gata.set()
				elif q is not None and (_intrebare[0] is q or cerere.get("preluata")) \
						and q.sesiune is ses and not cerere["anulata"] \
						and not q.raspunsPartial and (q.raspunsScris is not None or q.raspuns is not None):
					cerere["confirmata"] = True
				if q is not None and _intrebare[0] is q:
					_intrebare[0] = None
				return gata.is_set()
		# No question lock during network duration. We do not request new operations, we do not touch
		# the user's deadline, and we do not infer a crash from the absence of request polls.
		if not cerere["anulata"] and not gata.is_set() and _acum() >= contact_la:
			ses._contactInAsteptare(cerere)
			contact_la = _acum() + INTREBARE_CONTACT_S
		gata.wait(min(0.5, ramas))
	return True


def varianteIntrebare(text):
	"""Question variants: "Yes|No|Don't know" -> (keys, labels), the same; without text, No / Yes (labels translated into the
	receiver's language). None when the format is not good (one or over INTREBARE_VARIANTE_MAX, empty, too long, identical)."""
	if not text:
		return [c for c, _e in INTREBARE_DA_NU], [_t(e) for _c, e in INTREBARE_DA_NU]
	parti = [p.strip() for p in str(text).split("|")]
	if not 2 <= len(parti) <= INTREBARE_VARIANTE_MAX or len(set(parti)) != len(parti) \
			or any(not p or len(p) > INTREBARE_VARIANTA_SEMNE for p in parti):
		return None
	return parti, parti


def formaIntrebare(text):
	"""Variants and written reply requested by the team: (keys, labels, written). Without "*": as varianteIntrebare (written
	False). "*" alone: ([], [], True); "Yes|No|*": (["Yes", "No"], ["Yes", "No"], True), "*" anywhere in the list. None
	when the format is not good: "*" twice, over INTREBARE_VARIANTE_MAX pieces including "*", empty variants, too long
	or identical; without "*" only one or none remains bad, as before."""
	parti = [p.strip() for p in str(text).split("|")] if text else []
	if INTREBARE_SCRIS not in parti:
		v = varianteIntrebare(text)
		return None if v is None else (v[0], v[1], False)
	if parti.count(INTREBARE_SCRIS) != 1 or len(parti) > INTREBARE_VARIANTE_MAX:
		return None
	rest = [p for p in parti if p != INTREBARE_SCRIS]
	if len(set(rest)) != len(rest) or any(not p or len(p) > INTREBARE_VARIANTA_SEMNE for p in rest):
		return None
	return rest, list(rest), True


def cereRaspunsScris(variante):
	"""Variants requested by the team have "*" (written reply)."""
	return INTREBARE_SCRIS in [p.strip() for p in str(variante or "").split("|")]


def secundeCitire(text):
	"""MSG1412A: extra reading time for a long question (from 0.8.2 up to 2000 characters, in a scrolling window):
	one second per INTREBARE_CITIRE_SEMNE characters over INTREBARE_TEXT_SCURT, at most INTREBARE_CITIRE_MAX_S. A short
	question (up to 200 characters, as before) receives nothing. Same calculation in termenCerere (session loop
	waits for the request that much longer)."""
	n = len(text) if isinstance(text, str) else 0
	if n <= INTREBARE_TEXT_SCURT:
		return 0
	return min(INTREBARE_CITIRE_MAX_S, (n - INTREBARE_TEXT_SCURT) // INTREBARE_CITIRE_SEMNE)


def secundeIntrebare(text):
	"""How long the question stays open: requested seconds, between INTREBARE_MIN_S and INTREBARE_MAX_S (session thread does not take another
	request while waiting); without them, INTREBARE_IMPLICIT_S."""
	try:
		s = int(text) if text not in (None, "") else INTREBARE_IMPLICIT_S
	except (TypeError, ValueError):
		s = INTREBARE_IMPLICIT_S
	return max(INTREBARE_MIN_S, min(INTREBARE_MAX_S, s))


def puneIntrebare(text, variante="", secunde="", asteapta_afisarea=False):
	"""New question (Intrebare), the one opened now; one left open closes without a reply ("replaced"). None when
	variants do not have the right format (formaIntrebare: and written reply, "*")."""
	v = formaIntrebare(variante)
	if v is None:
		return None
	with _lacatIntrebare:
		cerere = getattr(_cerereIntrebare, "context", None)
		if cerere is not None:
			ses = cerere["sesiune"]
			if cerere["inchisa"] or cerere["anulata"] or cerere["q"] is not None \
					or _sesiune is not ses or ses._stop.is_set() or not ses.activa() or ses.expirata():
				return None
		vechi = _intrebare[0]
		if vechi is not None and not vechi.gata.is_set():
			vechi.fara = "inlocuita"
			vechi.gata.set()
		_intrebareNr[0] += 1
		durata = INTREBARE_SCRIS_IMPLICIT_S if v[2] and secunde in (None, "") else secundeIntrebare(secunde)
		durata += secundeCitire(text)
		q = Intrebare(_intrebareNr[0], str(text), v[0], v[1], durata, scris=v[2], asteapta_afisarea=asteapta_afisarea)
		if cerere is not None:
			cerere["q"] = q
		_intrebare[0] = q
	return q


def asteaptaAfisarea(q):
	"""TV controller takes over the question; public calls without a controller remain compatible."""
	with _lacatIntrebare:
		if _intrebare[0] is not q or q.gata.is_set():
			return False
		if q.afisata_la is None and not q.aratata and not q.scria:
			q.asteapta_afisarea = True
		return True


def amanaAfisarea(q, motiv, dialog=""):
	"""Controlled reason, publishable without the title or content of the user's screen."""
	with _lacatIntrebare:
		if _intrebare[0] is not q or not _intrebareVie(q) or not q.asteapta_afisarea or q.ramasS() <= 0:
			return False
		q.motiv_afisare = motiv if motiv in ("concluzii", "mesaj", "interfata", "navigator", "deschidere", "standby") \
			else "interfata"
		q.dialog_asteptat = dialog if dialog in ("HdsAsistentaConcluzii", "MessageBox") else ""
		if q.motiv_afisare == "standby" and getattr(q, "inceput", False):
			# FAJ1612L (AS1032): the start question waits for the TV during standby and is shown meanwhile on the web
			# page; it keeps its own lifetime (INCEPUT_S) instead of the shorter technical display budget.
			q.pana_afisare = max(q.pana_afisare, q.pornita + q.secunde)
		return True


def textAsteptareIntrebare(q):
	return _t({
		"concluzii": N_("Întrebarea așteaptă închiderea concluziilor. Timpul de răspuns nu a început."),
		# MSG1412A: the team's long message (its window stays until OK) is read first.
		"mesaj": N_("Întrebarea așteaptă închiderea mesajului. Timpul de răspuns nu a început."),
		"navigator": N_("Întrebarea așteaptă predarea ecranului de către navigator. Timpul de răspuns nu a început."),
		"deschidere": N_("Întrebarea așteaptă afișarea dialogului. Timpul de răspuns nu a început."),
		# FAJ1612L: receiver in standby; the web page shows the question meanwhile
		"standby": N_("Receptorul e în standby: întrebarea se vede acum în pagina web a asistenței și apare pe televizor când aprinzi receptorul."),
	}.get(q.motiv_afisare, N_("Întrebarea așteaptă interfața. Timpul de răspuns nu a început.")))


def randStareIntrebare():
	q = intrebareDeschisa()
	if q is None:
		return ""
	if q["asteapta_afisarea"]:
		return "intrebarea %d: %s [dialog=%s, asteptare=%d s, termen tehnic ramas=%d s]" % (
			q["id"], q["motiv_asteptare"], q["dialog_asteptat"] or "-", q["asteptare_s"], q["termen_afisare_s"])
	return "intrebarea %d: asteapta raspunsul, timp ramas=%d s" % (q["id"], q["ramas_s"])


def _armeazaRaspuns(q):
	# Only under _lacatIntrebare. Does not rearm upon return from the keyboard.
	if q.asteapta_afisarea:
		q.afisata_la = _acum()
		q.pana = q.afisata_la + q.secunde
		q.asteapta_afisarea = False


def _intrebareVie(q):
	# Under lock: including web reply arrived before the wait thread woke up.
	if q is None or q.gata.is_set():
		return False
	if getattr(q, "inceput", False) or q.asteapta_afisarea or q.afisata_la is not None:
		ses = _sesiune
		if ses is None or ses is not q.sesiune or not ses.activa() or ses.expirata():
			q.fara = "oprita"
			q.gata.set()
			return False
	return True


def confirmaAfisarea(q):
	"""Only after GUI confirmation: same object, same session, and technical budget not exceeded."""
	with _lacatIntrebare:
		if _intrebare[0] is not q or q.gata.is_set():
			return False
		ses = _sesiune
		if ses is None or ses is not q.sesiune or not ses.activa() or ses.expirata():
			q.fara = "oprita"
			q.gata.set()
			return False
		if q.ramasS() <= 0:
			return False
		_armeazaRaspuns(q)
		q.aratata = True
		return True


def intrebareDeschisa():
	"""The question awaiting a reply ({"id", "text", "variants", "ramas_s"}, for the web page), or None."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.ramasS() <= 0:
			return None
		return q.public()


def raspundeIntrebare(nr, index, de_la="televizor"):
	"""User's reply (variant index) to question no, from TV or web: the first one wins, and a closed
	question, another one, or an index outside the list receives nothing. -> True when the reply was taken."""
	try:
		nr, i = int(nr), int(index)
	except (TypeError, ValueError):
		return False
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.id != nr or q.ramasS() <= 0 or not 0 <= i < len(q.chei):
			return False
		q.raspuns = i
		if getattr(q, "inceput", False):
			q.sesiune.inceput_neterminat = None
			if q.chei[i] == "ciorna-inceput":
				q.raspuns = None
				q.raspunsScris = q.ciorna_inceput
				_retineCerereaInceput(q, q.raspunsScris, True)
			else:
				_retineCerereaInceput(q, q.chei[i], False)
		q.de_la = de_la
		q.dupa_s = max(0, int(_acum() - (q.afisata_la if q.afisata_la is not None else q.pornita)))
		q.gata.set()
	return True


def curataRaspunsScris(text):
	"""Text written by the user, on a single row: control characters (new lines, tab) become spaces, spaces are collapsed, at most
	INTREBARE_SCRIS_SEMNE characters. Bytes come from UTF-8."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	text = "".join(" " if ord(c) < 0x20 or 0x7f <= ord(c) < 0xa0 else c for c in str(text or ""))
	return " ".join(text.split())[:INTREBARE_SCRIS_SEMNE].strip()


def raspundeIntrebareText(nr, text, de_la="televizor"):
	"""User's written reply to question no (only for a question with "*"), from TV or web: the first reply wins
	(even against a variant); an empty text, a closed question, or another one receives nothing. -> True when
	the reply was taken."""
	text = curataRaspunsScris(text)
	try:
		nr = int(nr)
	except (TypeError, ValueError):
		return False
	if not text:
		return False
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.id != nr or not q.scris or q.ramasS() <= 0:
			return False
		q.raspunsScris = text
		if getattr(q, "inceput", False):
			q.sesiune.inceput_neterminat = None
			_retineCerereaInceput(q, text, True)
		q.de_la = de_la
		q.dupa_s = max(0, int(_acum() - (q.afisata_la if q.afisata_la is not None else q.pornita)))
		q.gata.set()
	return True


def identitateCiornaInceput():
	"""Same full fingerprint as at registration; no model, name, or registration as a replacement."""
	try:
		b = _beta()
		return str(b.amprenta() or "") if b is not None else ""
	except Exception:
		return ""


def ciornaInceput(identitate):
	"""Local text only, proposed for confirmation; not an executable request."""
	if not identitate:
		return ""
	try:
		with open(CIORNA_INCEPUT_FISIER, encoding="utf-8") as f:
			d = json.load(f)
		if d.get("amprenta") == identitate:
			return curataRaspunsScris(d.get("text", ""))
	except (OSError, ValueError, TypeError, AttributeError):
		pass
	return ""


def _retineCerereaInceput(q, text, scris):
	"""Called under the question lock, only for the accepted reply of the current session."""
	identitate = getattr(q, "identitate_ciorna", "")
	if not identitate:
		return
	ses = q.sesiune
	cerere = {"amprenta": identitate, "text": text, "scris": bool(scris)}
	if not scris and q.ciorna_inceput:
		# Keep the previous submission as context, never as the new answer.
		cerere["anterioara"] = Broker.mascheaza(q.ciorna_inceput)
	ses.cerere_inceput = cerere
	try:
		if not scris:
			# A category consumes the saved request for the next Start.
			if q.ciorna_inceput and os.path.exists(CIORNA_INCEPUT_FISIER):
				os.remove(CIORNA_INCEPUT_FISIER)
			return
		os.makedirs(os.path.dirname(CIORNA_INCEPUT_FISIER), mode=0o700, exist_ok=True)
		nou = CIORNA_INCEPUT_FISIER + ".nou"
		with os.fdopen(os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
			json.dump({"amprenta": identitate, "text": text}, f, ensure_ascii=False)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, CIORNA_INCEPUT_FISIER)
	except OSError as e:
		_jurnal("pastrarea cererii de inceput: %s" % type(e).__name__)


def contextCerereInceput(cerere):
	"""Keep history on the dispatcher's first line and out of the answer log."""
	text = curataRaspunsScris(cerere.get("anterioara")) if cerere else ""
	return '; cerere anterioara (doar context): "%s"' % text if text else ""


def cerereInceputReluata():
	"""Confirmed reply of the resumed session, never a draft of another session."""
	ses = sesiune()
	d = getattr(ses, "cerere_inceput", None)
	if not isinstance(d, dict) or not d.get("amprenta") or d["amprenta"] != identitateCiornaInceput():
		return ""
	prefix = "raspuns scris: " if d.get("scris") else "raspuns: "
	return prefix + curataRaspunsScris(d.get("text", "")) + contextCerereInceput(d)


def _textCiorna(q, text):
	# Navigation can echo a previous session's prefill without a new request.
	text = curataRaspunsScris(text)
	return "" if text == getattr(q, "ciorna_inceput", "") else text


def retineTextInceput(nr, text, de_la="televizor"):
	"""Keep unconfirmed input for the current opening question only."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if q is None or q.id != nr or not getattr(q, "inceput", False) or not q.scris or q.gata.is_set() \
				or q.sesiune is not _sesiune or _sesiune is None or not _sesiune.activa():
			return False
		text = Broker.mascheaza(_textCiorna(q, text))
		q.sesiune.inceput_neterminat = {"id": nr, "text": text, "de_la": de_la} if text else None
	return True


def textInceputNeterminat(ses):
	d = getattr(ses, "inceput_neterminat", None)
	if not isinstance(d, dict) or not d.get("text"):
		return ""
	return 'text neterminat (neconfirmat), %s: "%s"' % (
		"din pagina web" if d.get("de_la") == "web" else "pe televizor",
		Broker.mascheaza(curataRaspunsScris(d["text"])))


def intrebareCuNr(nr):
	"""Question no, if still open (for the TV window: return from keyboard), otherwise None."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.id != nr or q.ramasS() <= 0:
			return None
		return q


def incepeScrisul(nr, de_la="televizor", text=None, ordine=None, tastatura=False):
	"""Renew the typing pause without blocking replies from the other interface."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.id != nr or not q.scris or q.ramasS() <= 0:
			return False
		if de_la == "web" and ordine is not None:
			if type(ordine) is not int or ordine <= q.ciorna_ordine:
				return False
			q.ciorna_ordine = ordine
		# A key from the web proves interaction even if the TV is still waiting for display.
		_armeazaRaspuns(q)
		acum = _acum()
		if not q.scria or acum - q.ultima_tasta_scris >= INTREBARE_SCRIS_PAUZA_S:
			q.ramas_scris = max(INTREBARE_SCRIS_S, q.ramasS())
		q.ultima_tasta_scris = acum
		q.scria_de_la = de_la
		q.scria = True
		if tastatura and de_la == "televizor":
			q.tastatura_deschisa = True
		if text is not None:
			q.ciorna = _textCiorna(q, text)
		pana = _acum() + INTREBARE_SCRIS_S
		if pana > q.pana:
			q.pana = pana
			q.prelungita = True
	return True


def gataScrisul(nr, de_la=None, ordine=None):
	"""Reply keyboard closed (reply, EXIT, empty text): user is no longer typing."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if q is None or q.id != nr or q.gata.is_set():
			return False
		if de_la == "web" and q.tastatura_deschisa:
			return False
		if de_la is not None and q.scria and q.scria_de_la != de_la:
			return False
		if de_la == "web" and ordine is not None:
			if type(ordine) is not int or ordine <= q.ciorna_ordine:
				return False
			q.ciorna_ordine = ordine
		if q.scria:
			q.pana = (_acum() if q.pauzaNelimitata() else
				min(_acum(), q.ultima_tasta_scris + INTREBARE_SCRIS_PAUZA_S)) + q.ramas_scris
			q.ramas_scris = None
			q.scria = False
		q.tastatura_deschisa = False
		q.ciorna = ""
		return True


def inchideIntrebarea(nr, motiv):
	"""Question no closes without a reply (reason: exit, standby, not shown...). -> True if it was still open."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if q is None or q.id != nr or q.gata.is_set():
			return False
		q.fara = motiv
		q.ciorna = ""
		q.gata.set()
	return True


def _inchideLaTermen(q):
	"""Check deadline under the same lock as keyboard opening."""
	with _lacatIntrebare:
		if _intrebare[0] is not q or q.gata.is_set() or q.ramasS() > 0:
			return False
		if q.scria:
			q.pana = q.ultima_tasta_scris + INTREBARE_SCRIS_PAUZA_S + q.ramas_scris
			q.scria = False
			q.ramas_scris = None
		q.fara = 'nearatata' if q.asteapta_afisarea else 'termen'
		if q.fara == 'nearatata' and q.motiv_afisare == 'standby':
			# FAJ1612L: still in standby at the deadline: the team gets the real reason (and the time on the web, fixed now)
			q.fara = 'standby'
			q.web_s = max(0, int(_acum() - q.pornita))
		if q.fara == 'termen' and q.ciorna:
			q.raspunsScris = Broker.mascheaza(q.ciorna) if getattr(q, "inceput", False) else q.ciorna
			q.raspunsPartial = True
			q.de_la = q.scria_de_la
			q.dupa_s = max(0, int(_acum() - q.pornita))
			q.ciorna = ""
		q.gata.set()
		return True


def asteaptaRaspuns(q, stop=None, pas=0.5, inchide=None):
	"""Wait for the answer and keep it available until the GUI has handled the close."""
	while not q.gata.is_set():
		ses = _sesiune
		if (stop is not None and stop.is_set()) or ses is None or ses is not q.sesiune or not ses.activa() or ses.expirata():
			inchideIntrebarea(q.id, "oprita")
			break
		if q.ramasS() <= 0:
			if _inchideLaTermen(q):
				break
		with _lacatIntrebare:
			cerere = getattr(_cerereIntrebare, "context", None)
			if cerere is not None and cerere["q"] is q and _intrebare[0] is q \
					and not cerere["inchisa"] and not cerere["anulata"] and not q.gata.is_set() \
					and q.sesiune is cerere["sesiune"]:
				# Broker startup can precede the dialog by minutes. Use the actual display
				# deadline while conclusions are open, then the full response deadline.
				pana = q.pana_afisare + q.secunde if q.asteapta_afisarea else q.pana
				if q.scria and q.ramas_scris is not None:
					if q.pauzaNelimitata():
						pana = _acum() + q.ramas_scris
					elif q.ultima_tasta_scris is not None:
						pana = q.ultima_tasta_scris + INTREBARE_SCRIS_PAUZA_S + q.ramas_scris
				cerere["pana"] = max(cerere["pana"], pana + TERMEN_CERERE_MARJA_S)
		pana = q.pana_afisare if q.asteapta_afisarea else q.pana
		q.gata.wait(max(0.05, pas if q.scria else min(pas, pana - _acum())))
	try:
		if inchide is not None:
			inchide()
	except Exception as e:
		# A GUI cleanup error must not replace the user's answer.
		_jurnal("inchidere intrebare: %s" % type(e).__name__)
	finally:
		with _lacatIntrebare:
			# Keep the GUI reply recoverable while the broker finishes formatting it.
			cerere = getattr(_cerereIntrebare, "context", None)
			if inchide is not None and cerere is not None and cerere["q"] is q:
				cerere["preluata"] = True
			if _intrebare[0] is q:
				_intrebare[0] = None
	return q


def textRaspunsIntrebare(q):
	"""Request reply, for the team (Romanian without diacritics, like the rest of the broker): (0, "reply:
	Yes ...") or (1, "(no reply ...)"); never a reply from past time or EXIT. Written reply (0.7.8):
	(0, 'written reply: "..." (on TV, after N s)')."""
	unde = "din pagina web" if q.de_la == "web" else "pe televizor"
	if getattr(q, "inceput", False) and q.raspuns is None and q.raspunsScris is None:
		d = getattr(q.sesiune, "inceput_neterminat", None)
		if isinstance(d, dict) and d.get("id") == q.id and d.get("text"):
			return 1, textInceputNeterminat(q.sesiune)
	if getattr(q, "raspunsScris", None) is not None:
		return 0, 'raspuns scris: "%s" (%s%s, dupa %d s)' % (q.raspunsScris,
			"partial la expirare, " if q.raspunsPartial else "", unde, q.dupa_s)
	if q.raspuns is not None:
		return 0, "raspuns: %s (varianta %d din %d, %s, dupa %d s)" % (q.chei[q.raspuns], q.raspuns + 1, len(q.chei),
			unde, q.dupa_s)
	pe_tv = "" if q.aratata else "; fereastra nu s-a putut deschide pe televizor"
	if getattr(q, "scria", False):
		pe_tv += "; omul scria raspunsul " + ("din pagina web" if getattr(q, "scria_de_la", "") == "web" else "pe televizor")
	inceput = q.afisata_la if q.afisata_la is not None else q.pornita
	durata = int(round(q.pana - inceput)) if getattr(q, "prelungita", False) else q.secunde
	motive = {
		"termen": "fara raspuns in %d s; intrebarea s-a inchis%s" % (durata, pe_tv),
		"exit": "omul a inchis intrebarea fara raspuns (EXIT)",
		"oprita": "fara raspuns: asistenta s-a oprit",
		"inlocuita": "fara raspuns: o intrebare noua i-a luat locul",
		"standby": ("intrebarea nu s-a aratat pe televizor: receptorul a ramas in standby; in pagina web a stat deschisa %d s, "
			"fara raspuns" % getattr(q, "web_s", max(0, int(_acum() - q.pornita))) if q.motiv_afisare == "standby"
			else "intrebarea nu s-a aratat: receptorul e in standby"),
		"nearatata": "intrebarea nu s-a aratat in timpul tehnic de asteptare; timpul de raspuns nu a inceput",
	}
	if q.fara == "nearatata" and q.motiv_afisare:
		motive["nearatata"] += "; " + textAsteptareIntrebare(q)
		if q.dialog_asteptat:
			motive["nearatata"] += " [dialog=%s]" % q.dialog_asteptat
	return 1, "(%s)" % motive.get(q.fara, "fara raspuns: %s%s" % (q.fara or "?", pe_tv))


# how many refused requests (without good signature) a session remembers, so as not to write them in the log for every question.
REFUZATE_MAX = 64


def _amprentaCerere(exterior):
	"""Fingerprint of a request as it came from the server (for _refuzate), and when it has a wrong format."""
	try:
		octeti = json.dumps(exterior, sort_keys=True, default=str).encode("utf-8", "replace")
	except Exception:
		octeti = repr(type(exterior)).encode("ascii", "replace")
	return hashlib.sha256(octeti).hexdigest()


def _seq_din(exterior):
	try:
		octeti = base64.b64decode((exterior or {}).get("c", "").encode("ascii"), validate=True)
		return int(json.loads(octeti.decode("ascii")).get("seq"))
	except Exception:
		return None


def _op_din(exterior):
	"""Op name from an UNVERIFIED request (only for the refusal reply), or "?" when it doesn't have the format of an op."""
	try:
		octeti = base64.b64decode((exterior or {}).get("c", "").encode("ascii"), validate=True)
		op = json.loads(octeti.decode("ascii")).get("op")
	except Exception:
		return "?"
	return op if isinstance(op, str) and re.match(r"^[a-z][a-z0-9-]{0,31}\Z", op) else "?"


# ---------------------------------------------------------------- global status (one session at a time) and observers

_sesiune = None
_eroare_pornire = ""
_observatori = []
_lacat = threading.Lock()


def _anunta():
	# observers touch the enigma2 interface (windows, eTimer, setText): enigma2 is NOT thread-safe, so we call observers
	# ONLY on the main thread. Changes made by the session thread are visible anyway: both the banner and the screen
	# read the state every second from their clock. The first _anunta (REGISTRATION) is still on the main thread
	# (from porneste(), before thread start), so it starts the banner clock.
	if threading.current_thread() is not threading.main_thread():
		return
	for f in list(_observatori):
		try:
			f()
		except Exception:
			pass


def adaugaObservator(f):
	if f not in _observatori:
		_observatori.append(f)


def scoateObservator(f):
	if f in _observatori:
		_observatori.remove(f)


def _uita(ses):
	global _sesiune
	with _lacat:
		if _sesiune is ses:
			_sesiune = None
	_anunta()


def sesiune():
	return _sesiune


def porneste(nivel=NIVEL_PORNIRE, durata_min=DURATA_IMPLICITA_MIN, limba="ro", de_la="televizor", versiune_text=VERSIUNE_TEXT,
		ctx=None, nevoie=NEVOIE_NIMIC, detalii=""):
	"""(success, message): starts a session if one isn't already running and if the function is available. No effect if a
	session is already active. need/details: "How can we help you?" (optional, see curataNevoie)."""
	global _sesiune, _eroare_pornire
	if not disponibil():
		return False, _t("Funcția nu e disponibilă pe această imagine.")
	# support also starts with a module page open in the browser (capture is refused while the browser is on screen, so the
	# team doesn't see it).
	with _lacat:
		if _sesiune is not None and _sesiune.activa():
			return False, _t("Asistența merge deja.")
		_eroare_pornire = ""
		# what the team was doing in the previous session does not carry over to the new one (banner said "working now" for a session
		# just started, not yet approved, with the requests of the old one).
		_ultimControl[0] = None
		_terminat[0] = None
		_ultimulMesaj[0] = None
		ses = Sesiune(nivel, durata_min, limba, SERVER, de_la=de_la, versiune_text=versiune_text, ctx=ctx,
			nevoie=nevoie, detalii=detalii)
		_sesiune = ses
	ses.porneste()
	return True, _t("Asistența a pornit.") if ses.id else _t(TEXT_VERIFICA)


def opreste(motiv="de om"):
	"""(success, message): stops the current session, if it exists."""
	ses = _sesiune
	if ses is None or not ses.activa():
		return False, _t("Asistența nu merge.")
	id_ = getattr(ses, "id", None)
	ses.opreste(motiv)
	if str(motiv).startswith("de om"):
		c = ultimeleConcluzii()
		if c and id_ and c.get("id") == id_:
			return True, _t(TEXT_OPRITA_DE_OM)
		return True, "%s %s" % (_t(TEXT_OPRITA_DE_OM), _t(TEXT_FARA_CONCLUZII))
	return True, _t("Asistența s-a oprit. Cheia a fost ștearsă.")


def schimbaDurata(durata_min, de_la="televizor"):
	"""(success, message): duration of the current session changed without stopping it, counted from now (one of DURATE_PRIMITE;
	on screen and web only DURATE_MIN are chosen); the message is the new "Started until ..." (textPana). No questions."""
	ses = _sesiune
	if ses is None or not ses.activa() or ses.stare == SE_OPRESTE:
		return False, _t("Asistența nu merge.")
	try:
		durata_min = int(durata_min)
	except (TypeError, ValueError):
		durata_min = -1
	if durata_min not in DURATE_PRIMITE:
		return False, "durata?"
	ses.schimbaDurata(durata_min, de_la)
	return True, textPana(ses)


def opritDeOm(id_sesiune):
	"""True when session id_sesiune stopped at the user's request (TV, web, conclusion window)."""
	o = _ultimaOprire[0]
	return bool(o and id_sesiune and o.get("id") == id_sesiune and str(o.get("motiv") or "").startswith("de om"))


def _textIncheiere(id_sesiune):
	"""Only explicit choice "Am terminat", not a free response or a stop without reason."""
	o = _ultimaOprire[0]
	if o and id_sesiune and o.get("id") == id_sesiune and o.get("motiv") == "de om (ecran): terminat":
		return _t(TEXT_OPRITA_GATA)
	return ""


def fereastraVeche(intrare):
	"""True when the conclusion window (or the end one, "Support stopped at your request") belongs to a session other than the one
	currently running: it no longer opens by itself, because the user would think the current support stopped (stopped and
	started again from the menu: the old one's window came over the new one). Yellow "Latest conclusions"
	shows them anytime. A new session without an id yet (just started) is also another session."""
	ses = _sesiune
	if not intrare or ses is None or not ses.activa():
		return False
	id_f = intrare.get("id")
	return bool(id_f) and id_f != getattr(ses, "id", None)


# last team message (op "message") in the current session: {"id", "text", "time"} (web page banner).
_ultimulMesaj = [None]
# how long the web banner shows it after it arrived.
MESAJ_WEB_S = 600


def ultimulMesaj():
	"""Last team message, when it belongs to the session currently running and arrived in the last MESAJ_WEB_S seconds:
	{"text", "time"}; otherwise None."""
	m = _ultimulMesaj[0]
	ses = _sesiune
	if not m or ses is None or not ses.activa() or m.get("id") != getattr(ses, "id", None):
		return None
	if _oraPerete() - m.get("ora", 0) > MESAJ_WEB_S:
		return None
	return {"text": m.get("text") or "", "ora": m.get("ora", 0)}


# ---------------------------------------------------------------- team conclusions (op "conclusions")

TEXT_CONCLUZII = N_("Ce am găsit și ce am făcut")
TEXT_MULTUMIM = N_("Mulțumim că ne-ai lăsat să te ajutăm.")
TEXT_ULTIMELE_CONCLUZII = N_("Ultimele concluzii")


def curataConcluzii(text):
	"""Conclusion text ready to show: rows kept, without control or formatting characters, spaces at the
	ends of rows removed, at most two empty rows in a row, at most CONCLUZII_MAX characters."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	if not isinstance(text, str):
		return ""
	randuri = []
	for rand in text[:CONCLUZII_MAX * 2].replace("\r\n", "\n").replace("\r", "\n").split("\n"):
		rand = " ".join(_FARA_CONTROL.sub("", rand.replace("\t", " ")).split())
		if not rand and randuri[-2:] == ["", ""]:
			continue
		randuri.append(rand)
	return "\n".join(randuri).strip()[:CONCLUZII_MAX].strip()


def salveazaConcluzii(text, id_sesiune=None):
	"""Writes conclusions (cleaned) to CONCLUZII_FISIER (0600) and returns the entry {"text", "time", "id"}, or None when
	text is empty. Called from the session thread (op "conclusions")."""
	text = curataConcluzii(text)
	if not text:
		return None
	if id_sesiune is None:
		ses = _sesiune
		id_sesiune = ses.id if ses is not None else None
	intrare = {"v": 1, "text": text, "ora": int(_oraPerete()), "id": id_sesiune}
	try:
		os.makedirs(os.path.dirname(CONCLUZII_FISIER), mode=0o700, exist_ok=True)
		nou = CONCLUZII_FISIER + ".nou"
		fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(fd, "w", encoding="utf-8") as f:
			json.dump(intrare, f, ensure_ascii=False)
		os.replace(nou, CONCLUZII_FISIER)
	except Exception as e:
		_jurnal("concluzii: %s" % e)
	return intrare


def ultimeleConcluzii():
	"""Latest conclusions received ({"text", "time", "id"}) or None."""
	try:
		with open(CONCLUZII_FISIER, encoding="utf-8") as f:
			o = json.load(f)
	except Exception:
		return None
	if not isinstance(o, dict) or not isinstance(o.get("text"), str) or not o["text"].strip():
		return None
	try:
		ora = int(o.get("ora") or 0)
	except (TypeError, ValueError):
		ora = 0
	return {"text": curataConcluzii(o["text"]), "ora": ora, "id": o.get("id")}


def textConcluzii(intrare, sfarsit=False):
	"""Window text: conclusions, then thanks; for the current session's conclusions, and how it ends: until when
	it runs and that Red stops it; at its end (end=True), that it stopped and there is nothing left to do."""
	if not intrare:
		return ""
	if intrare.get("de_om"):
		incheiere = _textIncheiere(intrare.get("id")) if sfarsit else ""
		if incheiere:
			return "\n\n".join(t for t in (incheiere, intrare.get("text"), _t(TEXT_MULTUMIM)) if t)
		# stopped by user (CR4): confirmation with thanks, then the conclusions up to that point or that they weren't reached.
		return "%s\n\n%s" % (_t(TEXT_OPRITA_DE_OM), intrare.get("text") or _t(TEXT_FARA_CONCLUZII))
	text = "%s\n\n%s" % (intrare.get("text") or "", _t(TEXT_MULTUMIM))
	if sfarsit:
		text += "\n" + _t(TEXT_OPRITA_GATA)
	elif concluziiDeAcum(intrare):
		text += "\n%s %s" % (textPana(_sesiune), _t(TEXT_ROSU_OPRESTE))
	return text


def concluziiDeAcum(intrare):
	"""True when conclusions belong to the session currently running (Red in their window stops it)."""
	ses = _sesiune
	return bool(intrare) and ses is not None and ses.activa() and bool(getattr(ses, "id", None)) and 		intrare.get("id") == ses.id


def stareConcluzii():
	"""For web page: {"text", "ora_text"} or None."""
	c = ultimeleConcluzii()
	if not c:
		return None
	return {"text": c["text"], "ora_text": oraSfarsit(c["ora"]) if c["ora"] else ""}


# ---------------------------------------------------------------- settings copy: "Put back as it was"

# Blue key on the receiver and the button on the web page.
TEXT_PUNE_INAPOI = N_("Pune înapoi cum era")
# date and time of the copy, at the top of the screen text and on the web page, as long as the copy exists (even after shutdown).
TEXT_COPIE_DIN = N_("Copia setărilor făcută când a intrat echipa: %s.")
# session log rows, after the copy attempt.
TEXT_COPIE_FACUTA = N_("copia setărilor făcută înainte de orice schimbare")
TEXT_COPIE_RATATA = N_("copia setărilor nu s-a putut face: %s")
# session log row when the first team change awaits the copy (reads have already left, ASI7).
TEXT_ASTEAPTA_COPIA = N_("aștept copia setărilor înainte de prima schimbare")
# how long the first control request waits after settings copy (Sesiune._asteapta_copia).
TERMEN_COPIE_S = 30


def _copie():
	"""Components.HdsCopieSetari (copy, list of copies, request to put back), or None without it; tests from PC put
	their module in sys.modules."""
	try:
		from Components import HdsCopieSetari
		return HdsCopieSetari
	except Exception as e:
		_jurnal("copia setarilor: %s" % e)
		return None


def mediuCopie():
	"""Support copy location, in the format of HdsCopieSetari environments (copii(), cere_punerea): medii() gives
	only mounted sticks and disks, so this is given from here."""
	return {"punct": DOSAR_COPIE, "id": DOSAR_COPIE, "fel": "disc", "eticheta": "", "dispozitiv": "",
		"actualizare": False, "nume": _t("Asistență de la distanță")}


# copy found (HdsCopieSetari.copii dict), kept as long as the copy folder doesn't change: stare() is called every
# second by the screen and every 3 seconds by the web page; "fara_schimbari": SEMN_FARA_SCHIMBARI was next to it (read
# once with the copy, updated by _scoateSemnul: only this process writes and deletes it).
_copieTinuta = {"cheie": None, "copie": None, "fara_schimbari": False}


def _caleSemn():
	return os.path.join(DOSAR_COPIE, SEMN_FARA_SCHIMBARI)


def copieAsistenta():
	"""Settings copy made by support ({"id", "data_text", "this", ...} as in HdsCopieSetari.copii), or None."""
	C = _copie()
	if C is None:
		return None
	dosar = os.path.join(DOSAR_COPIE, *C.DOSAR_PE_MEDIU.split("/"))
	try:
		cheie = (os.stat(dosar).st_mtime_ns, tuple(sorted(os.listdir(dosar))))
	except OSError:
		_copieTinuta.update(cheie=None, copie=None, fara_schimbari=False)
		return None
	if cheie != _copieTinuta["cheie"]:
		lista = C.copii([mediuCopie()])
		_copieTinuta.update(cheie=cheie, copie=lista[0] if lista else None,
			fara_schimbari=os.path.lexists(_caleSemn()))
	return _copieTinuta["copie"]


def copieDePusInapoi():
	"""Copy for "Put back as it was": support copy only after the first team change (without
	SEMN_FARA_SCHIMBARI next to it), otherwise None."""
	c = copieAsistenta()
	if c is None or _copieTinuta.get("fara_schimbari"):
		return None
	return c


def _scoateSemnul():
	"""First control request of the session (Sesiune._face_cerere): copy sign is deleted, so Blue appears. If
	deletion fails, Blue appears anyway in the current interface (an extra Blue doesn't hurt; one missing after a
	change, does). Do not throw."""
	_copieTinuta["fara_schimbari"] = False
	try:
		cale = _caleSemn()
		if os.path.lexists(cale):
			os.remove(cale)
			_jurnal("copia setarilor: prima schimbare a echipei, Pune inapoi cum era se poate cere")
	except Exception as e:
		_jurnal("copia setarilor, semnul: %s" % type(e).__name__)


_PREFIX_COPIE = ".hds-asistenta-"


def _stergeCopieVeche():
	"""Never recurse through the local link or remove a shared backup directory."""
	if os.path.islink(DOSAR_COPIE):
		old = os.readlink(DOSAR_COPIE)
		os.unlink(DOSAR_COPIE)
		if (os.path.isabs(old) and os.path.ismount(os.path.dirname(old))
				and re.fullmatch(re.escape(_PREFIX_COPIE) + r"[a-z0-9_]{8}", os.path.basename(old))):
			shutil.rmtree(old, ignore_errors=True)
	else:
		shutil.rmtree(DOSAR_COPIE, ignore_errors=True)


def _locuriCopie(C):
	"""Keep the internal destination when healthy. Try removable storage first under pressure."""
	free = C._spatiu_liber(os.path.dirname(DOSAR_COPIE))
	low = free is not None and free < C.PRAG_SPATIU
	if not low:
		yield None
	try:
		for m in C.medii():
			point = m["punct"]
			if m["fel"] in ("stick", "disc") and not m.get("radacina") and os.path.ismount(point):
				yield point
	except Exception as e:
		_jurnal("backup media: %s" % type(e).__name__)
	if low:
		yield None


def _aceeasiCopie(point, target, original):
	"""A new disk can appear at the same mount point during a long backup."""
	try:
		return (original is not None and os.path.ismount(point)
			and os.path.samestat(original, os.lstat(target)))
	except OSError:
		return False


def faCopieAsistenta(text_setari=None, fara_schimbari=False):
	"""Keep the same restore path for the screen, web, marker and startup request."""
	import tempfile
	C = _copie()
	if C is None:
		return False, "HdsCopieSetari"
	_copieTinuta.update(cheie=None, copie=None, fara_schimbari=False)
	try:
		_stergeCopieVeche()
		os.makedirs(os.path.dirname(DOSAR_COPIE), exist_ok=True)
		needed = 0
		reason = "OSError"
		for point in _locuriCopie(C):
			target = original = None
			try:
				if point:
					free = C._spatiu_liber(point)
					if free is None or free < max(needed, C.REZERVA_SPATIU):
						continue
					target = tempfile.mkdtemp(prefix=_PREFIX_COPIE, dir=point)
					original = os.lstat(target)
					if not os.path.ismount(point) or original.st_dev != os.stat(point).st_dev:
						raise OSError("backup mount changed")
				else:
					os.mkdir(DOSAR_COPIE, 0o700)
				if fara_schimbari:
					marker = os.path.join(target or DOSAR_COPIE, SEMN_FARA_SCHIMBARI)
					with open(marker, "x") as f:
						f.write("Pune inapoi cum era: dupa prima schimbare a echipei\n")
				rez = C.fa_copia(target or DOSAR_COPIE, text_setari, "automata")
				if rez.get("ok"):
					# Publish the private directory only after a complete backup.
					if target:
						if not _aceeasiCopie(point, target, original):
							raise OSError("backup mount changed")
						os.symlink(target, DOSAR_COPIE, target_is_directory=True)
						target = None
					return True, ""
				needed = rez.get("necesar", 0)
				reason = str((rez.get("mesaje") or ["?"])[0]).strip().rstrip(".")
				if not needed and not rez.get("eroare_mediu"):
					return False, reason
			except OSError as e:
				reason = type(e).__name__
				_jurnal("backup: %s" % e)
			finally:
				if target and _aceeasiCopie(point, target, original):
					shutil.rmtree(target, ignore_errors=True)
			if not point:
				_stergeCopieVeche()
		return False, reason
	except Exception as e:
		_jurnal("backup: %s" % e)
		return False, type(e).__name__
	finally:
		_copieTinuta.update(cheie=None, copie=None)


def stareCopie():
	"""For screen and web page: {"data_text", "text" (date and time of copy), "question" (same as for "Settings
	copy": HdsCopieSetari.text_intrebare_punere)} or None when there is no copy or the team hasn't changed anything yet
	(copieDePusInapoi)."""
	c = copieDePusInapoi()
	C = _copie()
	if c is None or C is None:
		return None
	return {"data_text": c.get("data_text", ""), "text": _t(TEXT_COPIE_DIN) % c.get("data_text", ""),
		"intrebare": C.text_intrebare_punere(c)}


def cerePunereaInapoi():
	""""Put back as it was": request to restore the support copy (HdsCopieSetari.cere_punerea). Interface restart is
	requested by the caller (screen or web page, as for "Settings copy"); the copy is restored by enigma2.sh
	(HdsCopieSetari.pornire), without new restoration code. The session does not stop: its log says what was requested, and
	after restart it resumes by itself (state file remains). -> (ok, message)."""
	C = _copie()
	c = copieAsistenta()
	if C is None or c is None:
		return False, _t("Copia nu mai este pe mediu.")
	if copieDePusInapoi() is None:
		# team hasn't changed anything yet (a web page left open from the previous copy): nothing to put back.
		return False, _t("Nu s-a schimbat nimic.")
	ok, mesaj = C.cere_punerea(c["id"], [c])
	ses = _sesiune
	if ok and ses is not None and ses.activa() and ses.jurnal is not None:
		ses.jurnal.adauga("%s: %s" % (_t(TEXT_PUNE_INAPOI), mesaj))
	return ok, mesaj


def _stareCopie():
	try:
		return stareCopie()
	except Exception as e:
		_jurnal("copia setarilor: %s" % e)
		return None


def stare():
	"""State for screen and web page; "copy": copy for "Put back as it was" (stareCopie) or None."""
	try:
		from Components import HdsStareRetea
		# PZR0512A: no video route guard (user has nothing to do with it; team has it in op info).
		diagnostic = HdsStareRetea.diagnostic(asistenta=True)
	except ImportError:
		diagnostic = ""
	ses = _sesiune
	if ses is None:
		return {"stare": OPRIT, "disponibil": disponibil(), "durate": list(DURATE_MIN),
			"incheiere": _textIncheiere((_ultimaOprire[0] or {}).get("id")) if not _eroare_pornire else "",
			"text_actualizari": Broker.textActualizari(),
			"diagnostic_retea": diagnostic,
			"eroare_pornire": textEroarePornire(_eroare_pornire),
			"durata_implicita": DURATA_IMPLICITA_MIN, "are_concluzii": ultimeleConcluzii() is not None,
			"copie": _stareCopie(), "durata": None, "alegeri_durata": alegeriDurata()}
	return {
		"diagnostic_retea": diagnostic,
		"text_actualizari": Broker.textActualizari(),
		"copie": _stareCopie(),
		"are_concluzii": ultimeleConcluzii() is not None,
		"stare": ses.stare,
		"incheiere": _textIncheiere(getattr(ses, "id", None)) if ses.stare == OPRIT else "",
		"disponibil": True,
		"nivel": ses.nivel,
		"cod": ses.cod if ses.stare == ASTEAPTA else None,
		"ramas_s": ses.ramasS(),
		"permanent": ses.permanenta(),
		"pana_la": ses.pana_la_ora,
		"pana_text": textPana(ses),
		# what the team is doing now ("working now" / "finished..." / ""), as on the top banner.
		"activitate": textActivitate(ses),
		# row below "Started until ..." on the support screen, while connected (textConectat), otherwise "".
		"rand_conectat": textConectat(ses),
		"jurnal": ses.jurnal.ultimele(40) if ses.jurnal else [],
		"durate": list(DURATE_MIN),
		"durata_implicita": DURATA_IMPLICITA_MIN,
		# session duration (minutes; 0 = permanent) and choices with their texts, for "Change duration" (screen and web).
		"durata": ses.durata_min,
		"alegeri_durata": alegeriDurata(),
		# team question awaiting reply (op "question"), for the web page, or None.
		"intrebare": intrebareDeschisa() if ses.activa() else None,
	}


# ---------------------------------------------------------------- resume after interface reboot

def reia(ctx=None, *, salvare_in_fundal=False):
	"""Called by mytest.py at interface boot: if a state file exists with a future end time (or a permanent
	session), resume the session with the same duration and end time, even after an interface or
	receiver reboot. No call is made unless the user started support and hasn't stopped it (the
	file exists only then)."""
	global _sesiune
	if _sesiune is not None:
		return
	try:
		with open(STARE_FISIER, encoding="utf-8") as f:
			s = json.load(f)
	except Exception:
		return
	if not s.get("id") or not s.get("secret"):
		return
	# 0.7.8 (ASL): why the session went silent (requested quit, crash, receiver reboot), from the exit flag or its absence
	cauza, tacere = _cauzaReluarii(s)
	reluari = _reluariDin(s) + [dict({"cauza": cauza}, **({"tacere_s": tacere} if tacere is not None else {}))]
	pana = s.get("pana_la_ora")
	pauza = s.get("pauza_server_ora")
	pauza = pauza if type(pauza) in (int, float) and 0 <= _oraPerete() - pauza < float("inf") else None
	if pana is not None and pauza is not None:
		pana += _oraPerete() - pauza
	if pana is not None and pana - _oraPerete() <= 0:
		with _lacat:
			if _sesiune is not None:
				return
			try:
				os.remove(STARE_FISIER)
			except Exception:
				pass
		# The chosen time passed while the interface (or receiver) was off: until 0.7.7 the file was deleted without a trace, and
		# the server saw it only as "expired"; now a line and POST close it, on a thread (the network might still be down)
		_inchideDupaTermen(s, cauza, reluari)
		return
	try:
		durata = int(s.get("durata_min", DURATA_IMPLICITA_MIN))
	except (TypeError, ValueError):
		durata = DURATA_IMPLICITA_MIN
	if durata == DURATA_PERMANENTA and pana is not None:
		durata = DURATA_IMPLICITA_MIN          # A corrupted state does not make a permanent session
	ses = Sesiune(s.get("nivel", "A"), durata, s.get("limba", "ro"), s.get("server", SERVER),
		de_la="reluare", ctx=ctx)
	if pana is None and not ses.permanenta():
		pana = _oraPerete() + ses.durata_min * 60
	ses.id = s["id"]
	ses.cerere_inceput = s.get("cerere_inceput") if isinstance(s.get("cerere_inceput"), dict) else None
	ses.inceput_neterminat = s.get("inceput_neterminat") if isinstance(s.get("inceput_neterminat"), dict) else None
	ses.secret = s["secret"]
	ses.ultim_seq = int(s.get("ultim_seq", 0))
	ses.cerere_inceputa = s.get("cerere_inceputa")
	ses.raspuns_netrimis = s.get("raspuns_netrimis")
	ses._raspuns_salvat = ses.raspuns_netrimis
	if ses.cerere_inceputa is not None:
		cerere = ses.cerere_inceputa
		ses.ultim_seq = max(ses.ultim_seq, cerere["seq"])
		# We know execution started, but not if it requested a reboot or was interrupted by another cause.
		text = ("%s %d: intrerupta la repornire; interfata a repornit inainte de raspuns; "
			"rezultatul executiei este necunoscut; nu se reia") % (cerere["op"], cerere["seq"])
		ses.raspuns_netrimis = ses._corp_raspuns(cerere["seq"], cerere["op"], Broker.Rezultat(1, text=text))
		ses.cerere_inceputa = None
	# No number in file: session started by a version before 0.8.0 (the server doesn't have its number), it resumes without it
	ses.nonce = s.get("nonce") if isinstance(s.get("nonce"), str) and re.match(r"^[0-9a-f]{32}\Z", s["nonce"]) else ""
	ses.pana_la_ora = pana
	# Duration changed before reboot and not reached the server: the thread sends it again (_trimiteDurata)
	ses.durata_netrimisa = bool(s.get("durata_netrimisa")) or pauza is not None
	if pauza is not None and not ses.permanenta():
		ses._pauza_server_mono = _acum()
		ses._fara_server_din = _acum()
	ses._ancoreazaCeasul()
	# Settings copy already attempted for this session: it is not done again (Sesiune._copia_inainte)
	ses.copie_pentru = s.get("copie") if isinstance(s.get("copie"), str) else None
	# After a full receiver reboot the temporary log folder no longer exists: a new one
	ses.dosar = s.get("dosar")
	if not ses.dosar or not os.path.isdir(ses.dosar):
		ses.dosar = os.path.join(DOSAR_SESIUNE, "s-%d" % int(_oraPerete()))
		try:
			os.makedirs(ses.dosar, mode=0o700, exist_ok=True)
		except Exception:
			ses.dosar = None
	ses.jurnal = Jurnal(ses.dosar)
	ses.jurnal.adauga(_t("reluată după repornire"))
	asteapta = bool(s.get("asteapta")) and bool(s.get("cod"))
	if asteapta:
		# Reboot came before approval: the code remains the same, the receiver continues to wait
		ses.cod = re.sub(r"\D", "", str(s.get("cod")))[:6]
	ses.reluari = reluari[-RELUARI_MAX:]
	with _lacat:
		# A foreground session may have started while reading the saved state.
		if _sesiune is not None:
			return
		ses.stare = ASTEAPTA if asteapta else CONECTAT
		_sesiune = ses
	_anunta()
	try:
		_jurnal("reluata dupa %s%s, ultima cerere %d" % (cauza,
			(", %d s fara interfata" % tacere) if tacere is not None else "", ses.ultim_seq))
	except Exception:
		pass
	# Keep UI notification synchronous, but never wait for flash sync on the event loop.
	if not salvare_in_fundal:
		ses._scrie_stare()
	ses._fir = threading.Thread(target=ses._bucla_dupa_reluare, args=(salvare_in_fundal,), name="HdsAsistenta")
	ses._fir.daemon = True
	ses._fir.start()


def _bucla_dupa_reluare(self, salveaza=False):
	try:
		if salveaza:
			self._scrie_stare()
		if self._stop.is_set():
			return
		# A stop during the restart sync must precede any approval or request.
		if self._stop.is_set():
			return
		if self.stare == ASTEAPTA and not self._asteapta_aprobare():
			return
		self._bucla_cereri()
	except Exception as e:
		_jurnal("reluare: %s" % e)
		if self._firulMeu():
			self.opreste("eroare: %s" % type(e).__name__)
	finally:
		# ASF0612A: a thread replaced by the guard does not clean the session, which continues on the new thread.
		if self._firulMeu():
			self._pune_stare(OPRIT)
			self._curata(self._scrieOprirea())
			_uita(self)


Sesiune._bucla_dupa_reluare = _bucla_dupa_reluare


# ---------------------------------------------------------------- why the session went silent (0.7.8, ASL)

def _cauzaIesire(cod):
	"""Cause of a requested exit, by its code (Screens/Standby.QUIT_*): "interface reboot", "receiver
	shutdown"...; "exit code N" for others, "exit without code" when unknown (quitMainloop called directly)."""
	try:
		cod = int(cod)
	except (TypeError, ValueError):
		return "iesire fara cod"
	return CAUZE_IESIRE.get(cod, "iesire cod %d" % cod)


def _codIesire():
	"""The exit code that starts (the same one HdsPaznic gives to hds-watchdog.py) or None."""
	try:
		from Components import HdsPaznic
		return HdsPaznic._codIesireCeruta()
	except Exception:
		return None


def laIesire(cod="implicit"):
	"""From mytest.py, when the interface loop stopped (after HdsPaznic.iesireInceputa): with an active session, the exit
	flag (requested code and monotonic clock) enters its state file, so reia() at the next boot can tell why the session went
	silent. Without an active session it writes nothing, and a session stopped in the meantime is not revived (_scrie_stare with
	numai_daca_exista). No network, no waiting; it doesn't throw."""
	try:
		ses = _sesiune
		if ses is None or not ses.activa() or not ses.id:
			return False
		if cod == "implicit":
			cod = _codIesire()
		ses.iesire = {"cod": cod, "mono": _acum()}
		if not ses._scrie_stare(numai_daca_exista=True):
			return False
		_jurnal("interfata iese (%s); sesiunea se reia la pornire" % _cauzaIesire(cod))
		return True
	except Exception as e:
		_jurnal("semnul iesirii: %s" % type(e).__name__)
		return False


def _pornireReceptor():
	try:
		with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
			return f.read(64).strip()
	except (OSError, UnicodeError):
		return ""


def _contextPornire():
	# Local state only. Use the same clock as enigma2.sh, including time spent suspended.
	context = {"boot_id": _pornireReceptor()}
	try:
		from Components import HdsPaznic
		context.update(parinte=os.getppid(), uptime=HdsPaznic._uptime())
	except (ImportError, AttributeError, OSError):
		pass
	return context


def _semnalInterfata(vechi):
	"""Only attribute a signal to the watchdog when the launcher confirmed its own marker."""
	try:
		from Components import HdsPaznic
		semn = HdsPaznic._citesteSemn(os.environ.get("HDS_IESIRE", HdsPaznic.CALE_IESIRE_SH))
		if vechi["parinte"] <= 1 or str(vechi["parinte"]) != semn["parinte"]:
			return None
		sfarsit = float(semn.get("sfarsit") or semn["uptime"])
		inceput = vechi["uptime"] if semn.get("sfarsit") else int(vechi["uptime"])
		if not 0 <= inceput <= sfarsit <= HdsPaznic._uptime():
			return None
		semnal = {"137": "SIGKILL", "143": "SIGTERM"}.get(semn["cod"])
		cauza = semn.get("cauza", "")
		if semnal and (cauza == "paznic" or (cauza.startswith("oprire: enigma2 ") and cauza.endswith("oprit de paznic"))):
			return semnal + " de la paznic"
		if semnal == "SIGKILL" and cauza == "memorie":
			return "SIGKILL (memorie)"
		return semnal
	except (ImportError, AttributeError, OSError, KeyError, TypeError, ValueError, OverflowError):
		return None


def _cauzaReluarii(s):
	"""Return a reason and a pause measured only within one kernel boot."""
	dosar = s.get("dosar")
	vechi = s.get("pornire")
	boot = vechi.get("boot_id") if isinstance(vechi, dict) else None
	acum = _pornireReceptor() if isinstance(boot, str) and boot else None
	if acum:
		aceeasi_pornire = boot == acum
		if aceeasi_pornire:
			semnal = _semnalInterfata(vechi)
			if semnal:
				return semnal, None
	else:
		aceeasi_pornire = bool(dosar) and isinstance(dosar, str) and os.path.isdir(dosar)
	iesire = s.get("iesire")
	if isinstance(iesire, dict):
		if acum and not aceeasi_pornire and iesire.get("cod") == 3:
			return "receptor repornit dupa iesire", None
		tacere = None
		if aceeasi_pornire:
			try:
				tacere = max(0, int(_acum() - float(iesire.get("mono"))))
			except (TypeError, ValueError):
				tacere = None
		return _cauzaIesire(iesire.get("cod")), tacere
	if not s.get("semn_iesire") or not (acum or dosar):
		return CAUZA_NECUNOSCUTA, None
	return (CAUZA_CADERE if aceeasi_pornire else CAUZA_FARA_IESIRE), None


def _reluariDin(s):
	"""Previous resumptions, from the state file, cleaned up (a bad format does not stop the resumption)."""
	rez = []
	lista = s.get("reluari")
	if not isinstance(lista, list):
		return rez
	for r in lista[-RELUARI_MAX:]:
		if not isinstance(r, dict) or not isinstance(r.get("cauza"), str):
			continue
		x = {"cauza": r["cauza"][:MOTIV_MAX]}
		if type(r.get("tacere_s")) is int and r["tacere_s"] >= 0:
			x["tacere_s"] = r["tacere_s"]
		rez.append(x)
	return rez


def textReluari(reluari):
	"""Resumptions for the log: "interface reboot (12 s), interface crash"."""
	return ", ".join("%s (%d s)" % (r["cauza"], r["tacere_s"]) if "tacere_s" in r else r["cauza"]
		for r in reluari[-RELUARI_MAX:])


def motivCuReluari(motiv, reluari):
	"""Keep the server's short ASCII reason and the detailed history separate."""
	motiv = str(motiv or "necunoscut")
	stiute = [r for r in (reluari or []) if r.get("cauza") and r.get("cauza") != CAUZA_NECUNOSCUTA]
	if stiute:
		n = len(reluari)
		cauza = stiute[-1]["cauza"]
		# Keep the legacy generic crash alert. Do not describe a mixed sequence as repeated clean restarts.
		if cauza != CAUZA_CADERE and any(r.get("cauza") != cauza for r in reluari):
			cauza = "cauze diferite"
		motiv += " (reluata%s: %s)" % (" %dx" % n if n > 1 else "", cauza)
	return motiv[:MOTIV_MAX]


def _inchideDupaTermen(s, cauza, reluari):
	"""The session from the state file passed the end time while the interface (or receiver) was off: a line in the interface
	log and POST close with reason "deadline (off: <cause>)", on a thread (the network may start after the interface:
	PAUZE_INCHIDE_S). Does not throw."""
	try:
		seq = int(s.get("ultim_seq") or 0)
	except (TypeError, ValueError):
		seq = 0
	motiv = ("termen (oprita: %s)" % cauza)[:MOTIV_MAX]
	corp = {"motiv": motiv, "seq": seq, "reluari": [dict(r) for r in reluari[-RELUARI_MAX:]]}
	try:
		_jurnal("oprita: %s, timpul ales s-a terminat cat interfata era oprita, ultima cerere %d" % (motiv, seq))
	except Exception:
		pass
	server = s.get("server") if isinstance(s.get("server"), str) else SERVER
	server = server if server.endswith("/") else server + "/"
	url = server + "inchide?id=" + str(s.get("id"))
	antete = {"X-Secret": str(s.get("secret"))}

	def trimite():
		cod = 0
		for pauza in (0,) + tuple(PAUZE_INCHIDE_S):
			if pauza:
				time.sleep(pauza)
			try:
				cod, _o = _ceruta(url, "POST", corp, antete)
			except Exception:
				cod = 0
			if 0 < cod < 500:
				return
		_jurnal("oprirea n-a ajuns la serverul asistentei (%s)"
			% ((getattr(_ultimaEroareHttp, "motiv", "") or "internet") if cod == 0 else "server %d" % cod))
	try:
		fir = threading.Thread(target=trimite, name="HdsAsistentaInchide")
		fir.daemon = True
		fir.start()
	except Exception:
		pass
