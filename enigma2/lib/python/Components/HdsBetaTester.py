# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsBetaTester.py: image beta tester program. Logic for TV screens (Screens/HdsBetaTester.py)
# and for the /beta-tester web page (Plugins/Extensions/HdsWebControl/betatester_web.py).
#
# Ce face:
# - config.hds_beta settings: enabled, checkboxes for data types (TYPES, all checked by default), optional
#   name and email, random identifier (32 hex digits, os.urandom, nothing from the receiver), accepted
#   privacy note version (note), agreement date, answer to question, server address (hidden);
# - cumulative runtime counter (excluding standby): small HOURS file, written every 15 minutes only until the
#   question, then every 60 minutes only while the program is running; also there the count of screens, channel
#   changes and recordings ("usage" type);
# - The prompt, once, after one cumulative hour, only over live TV (top bar, no movie, no recording in progress,
#   no lag, no standby); No = never appears again. Apart from it, the program only displays the new note announcement
#   on the screen (whoever accepted an older note sends nothing until the new agreement): at the first boot after
#   update, under the same conditions as the prompt, then at most once a day, until agreement (anuntNotaDatorat,
#   Screens/HdsBetaTester.HdsBetaNotaNoua; in web, at the top of any page). Submissions, errors and the full
#   queue remain in the log and in "What I sent";
# - collection by type (logs, channels, system, usage, receiver), cleaning (clean()), gzip compressed JSON
#   package, disk queue (at most COADA_MAX packages and COADA_OCTETI), HTTPS sending on a thread, last package
#   kept for "What I am sending now", "What I sent" list, tester messages, team responses, public profile and
#   account linking via codes.
#
# Anonymization: no IP address, MAC, serial, passwords, keys, tokens, personal channel lists (favorites, internet
# streams), Wi-Fi network name, file names from movies and recordings; nothing about conditional access (lines
# about it removed from logs, its screens not counted, channel list has no PIDs and no CAIDs). Model comes only
# from model detection (Components/HdsPazaModel.py, verdict "match"), not from human. FAF1612P: the
# tester may also pick the model he WANTS to test (hds_beta.model_dorit, sent only on the `profil` route as
# model_dorit); it never replaces the detected model in packets, the consent or the counts.
#
# Thread: tic() runs on thread enigma2 every minute (eTimer from start()); everything that reads large files or talks to
# the server runs on the Work thread, which receives a snapshot of settings (without config from thread).
#
# The file imports nothing from enigma2 on load: PC tests load it without a receiver. FOLDER, paths in
# /proc and /sys and the send function can be changed for tests (HDS_BETA_DOSAR, argument `radacina`,
# Send(post=...)).

import base64
import _thread
import copy
import gzip
import hashlib
import io
import json
import os
import re
import threading
import time

try:
	from Components.HdsListeText import text_lista
except ImportError:
	from HdsListeText import text_lista

# Note 4: the anonymous identifier remains local even after deleting personal data.
# Note 3: access and pause modules; NOTA_MODULE threshold remains separate.
NOTA = 5
PROTOCOL = 1
SERVER = "https://stb.hdsatelit.com/api/testeri/"
ADRESA_NOTA = "https://stb.hdsatelit.com/testeri/confidentialitate/"
ADRESA_NOTA_EN = "https://stb.hdsatelit.com/en/testeri/confidentialitate/"
ADRESA_NOTA_SCURTA = "stb.hdsatelit.com/testeri/confidentialitate"

DOSAR = os.environ.get("HDS_BETA_DOSAR") or "/home/root/hds-beta"
CALE_LOGS = "/home/root/logs"
CALE_LAMEDB = "/etc/enigma2/lamedb"
CALE_PAZNIC = "/home/root/hds-watchdog.log"
# result of the last receiver test run (written by the test module, "Receiver tests" screen)
CALE_PROBE = "/home/root/hds-beta-probe.json"
CALE_SERVER_PROBA = "/tmp/hds-beta-server"

FELURI = ("jurnale", "canale", "sistem", "utilizare", "receptor", "probe")
FELURI_MESAJ = ("greseala", "idee", "intrebare")
# message written FIRST by the team (bin/messages.php writes, TODO 15.11 10:33): comes as a response, without tester text
FEL_ECHIPA = "echipa"

ORA_S = 3600
TIC_S = 60
SCRIERE_PANA_LA_INTREBARE_S = 900
SCRIERE_DUPA_S = 3600
ESANTION_S = 600
FEREASTRA_PROCESOR_S = 3 * TIC_S      # at most this much between the two /proc/stat reads of the busy CPU
PRIMA_CULEGERE_S = 300
JURNALE_LA_S = 6 * 3600
ZI_S = 24 * 3600
SAPTAMANA_S = 7 * ZI_S
REINCERCARE_S = 3600
# STR0112A (01.12.2026): after transient consecutive refusals (network, 5xx, 429 from nginx) the wait doubles from
# REINCERCARE_S up to REINCERCARE_MAX_S, with up to 10% extra at random, and lasts even across an interface restart
# (stare.json "reia_la", "retries"). The server daily limit (429 with "prea_multe": logs, packages, messages per day
# UTC) holds only the packages of that type until after midnight UTC, plus up to LIMITA_ZI_INTAMPLARE_S (stare.json
# "full"); the others leave. Measured: on 01.12 receiver 6e9226f7 (SF8008) reached 12 log packages at 15:09Z,
# and its report from 16:12Z stayed in the queue behind the refused logs; in 30 days 174 of receiver-days at the limit.
REINCERCARE_MAX_S = 6 * 3600
LIMITA_ZI_INTAMPLARE_S = 1800
REINCERCARE_INTREBARE_S = 60

COADA_MAX = 20
COADA_OCTETI = 1024 * 1024
PACHET_MAX = 512 * 1024
TRIMISE_MAX = 100
TIMP_CERERE_S = 20
JURNAL_MAX = 64 * 1024
JURNALE_PE_ZI = 3
# interface stacks kept by the guard during a soft lock, hard lock stacks (hds-blocaj-*, written before hard
# reboot) and enigma2 crashes have their daily limit and depart BEFORE regular logs: at 0.6.24, three newer
# hds-*.log journals took their place (packet 225, SF8008, two soft locks without any stack)
CADERI_PE_ZI = 6
# rare logs that say what the update, new image from the internet and backup restoration did also have their daily
# limit, apart from regular ones: otherwise frequently written ones (hds-interfata, hds-zap, hds-tuner, hds-hdmi) took
# their place and never reached us (errors 1122 and 1123, Uclan Ustym 4K PRO, 09.11.2026)
JURNALE_RARE = ("hds-actualizari", "hds-actualizare", "hds-imagine-online", "hds-restaurare")
# even per day (rare_azi is in the state written by the Work thread); 6 = how much leaves today on the day of an update (peak
# measured on tester packages, 23-25.11.2026: 6 per day), so the limit does not cut the update logs
RARE_PE_ZI = 6
# Motor command logs (lib/dvb/hdsurmamotor.cpp) have a daily quota: without them, it is impossible to see who moved the antenna and
# when it arrived (Viper 4K V40, package 1719: a motor search with "no signal" in a burst, and hds-motor.log lost the 3 spots
# to hds-interfata, hds-zap, and hds-tuner). Separate from rare logs: on a receiver with a motor, this changes frequently.
JURNALE_MOTOR = ("hds-motor.log",)
# Daily (motor_azi is in the written state); a single file, so at most one per package: 12 = how many log packages the server
# receives per day (the peak measured on a receiver with a motor is also 12), so it goes in any package where it changed, but a
# reboot loop does not fill the day with just this.
MOTOR_PE_ZI = 12
# Video mode applied, TV connection, and HDMI switching (Components/HdsJurnalAfisaj.py) have their daily quota: without
# it, one cannot see what happened to the image upon waking from standby (SF8008, receiver 00d90fe7: black screen
# with sound after standby, and in its packages hds-hdmi.log lost the 3 spots to hds-interfata, hds-zap, and
# hds-decodor). A single file, so at most once per package: practically in every package where it changed.
JURNALE_HDMI = ("hds-hdmi.log",)
HDMI_PE_ZI = 6
# A recording since the last package (hds-inregistrari.log changed): the recording and decoder log go in their spots, next to
# the others (SF8008 0.7.9, 26.11.2026: the sound of the watched channel vanished during REC on the same encrypted channel, and
# in the user's packages there was neither hds-inregistrari.log nor hds-decodor.log, so the moment it vanished was not visible).
# Without a new recording, the two proceed as before, among the usual ones.
JURNALE_INREGISTRARE = ("hds-inregistrari.log", "hds-decodor.log")
INREGISTRARE_PE_ZI = 12
PAZNIC_RANDURI = 1000
ECRANE_MAX = 150
MESAJE_PE_ZI = 10
TEXT_MAX = 4000
ECRAN_MAX = 120
NUME_MAX = 60
EMAIL_MAX = 120
NUME_PUBLIC_MIN = 2
NUME_PUBLIC_MAX = 40
CAPTURA_MAX = 400 * 1024
PROBE_MAX = 128 * 1024
CAPTURA_LATIME = 960
CAPTURA_ASTEPTARE_S = 15
STARE_LEGARE_S = 5
LEGARE_MAX_S = 600

_ID = re.compile(r"\A[0-9a-f]{32}\Z")
_COD6 = re.compile(r"\A[0-9]{6}\Z")
_NUME_PUBLIC = re.compile(r"\A[^\W_][\w .-]*\Z", re.U)
_EMAIL = re.compile(r"\A[^@\s]{1,64}@[^@\s]{1,120}\.[^@\s.]{2,24}\Z")


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon display."""
	return text


def _t(text):
	"""Translation enigma2, or the text itself (PC tests)."""
	if not text:
		return text or ""
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsBetaTester] %s" % text)


# ------------------------------------------------------------------ common texts (TV, web, note)

ETICHETE = {
	"jurnale": (N_("Jurnalele de cădere și de erori"),
		N_("Ce s-a întâmplat când interfața s-a oprit sau un ecran a căzut, fără setările și fără rețeaua ta.")),
	"canale": (N_("Canalele scanate"),
		N_("Sateliții, frecvențele și numele canalelor găsite la scanare, pentru baza de date a tuturor receptoarelor "
			"și pentru SatBase. Fără favorite, fără cablu și terestru.")),
	"sistem": (N_("Memoria, procesorul, temperatura și pornirea"),
		N_("Cât de încărcat e receptorul în timpul zilei și cât durează pornirea.")),
	"utilizare": (N_("Ecranele și funcțiile folosite"),
		N_("Ce ecrane deschizi și de câte ori, ca să știm ce să îmbunătățim întâi.")),
	"receptor": (N_("Datele receptorului"),
		N_("Memoria, tunerele, plăcile de rețea (fără adresa MAC), ieșirea HDMI, driverele și modulele de acces "
			"instalate, ca să adaptăm imaginea și lista de receptoare.")),
	"probe": (N_("Rezultatele probelor"),
		N_("Ce au găsit probele pornite de tine din meniul testerului: ce merge și ce nu pe modelul tău.")),
}
AUTOMAT = (N_("Trimite automat în fiecare zi"),
	N_("O dată pe zi, noaptea, numai felurile bifate, și imediat după o oprire neașteptată a interfeței sau o "
		"actualizare care nu a reușit. Fără bifă pleacă numai ce trimiți tu cu „Trimite acum”."))
ANTET_ACORD = N_("Datele sunt anonime: receptorul primește un identificator întâmplător, fără adresa IP, fără parole și "
	"fără listele tale de canale. Le folosim numai ca să îmbunătățim imaginea pe modelul tău de receptor. Numele și "
	"e-mailul sunt opționale.")
BIFA_NOTA = N_("Am citit Nota de confidențialitate și sunt de acord să trimit datele bifate mai sus.")
INTREBARE = N_("Vrei să ajuți la îmbunătățirea imaginii pe care o folosești acum?")
INTREBARE_RAND = N_("Ai folosit cu interes imaginea E2 HD Satelit peste o oră. Ca beta tester ne trimiți date anonime, "
	"numai cele alese de tine.")
NOTA_SCURTA = N_("Datele le primește Eduard Monea, persoană fizică (mărcile Monea Software și HD Satelit), "
	"contact@hdsatelit.com. Pleacă numai felurile bifate de tine, cu un identificator întâmplător și o amprentă "
	"calculată din placă, ca receptorul să fie numărat o singură dată (din ea nu se pot afla adresa MAC sau "
	"seria). Jurnalele au parolele mascate, dar pot conține nume de canale, adrese tehnice și căi de fișiere. "
	"Folosim datele ca să îmbunătățim imaginea pe "
	"modelul tău de receptor. Jurnalele se păstrează 6 luni, celelalte date 12 luni. Poți debifa oricând un fel de "
	"date sau poți ieși din program cu ștergerea datelor. La o pornire ratată, receptorul trimite singur un raport "
	"tehnic anonim, fără date personale. Dacă scrii pe forumul receptorului, mesajul tău apare public, cu numele "
	"ales de tine sau cu un nume automat. Nota întreagă e la adresa de mai jos. "
	"Identificatorul anonim rămâne pe receptor pe termen nedeterminat, inclusiv după ștergerea datelor personale.")
IDENTITATE_PASTRATA = N_("Identificatorul anonim, ales întâmplător, rămâne pe receptor pe termen nedeterminat, "
	"inclusiv după ștergerea datelor. Numele, e-mailul, numele public, legarea contului, cheia profilului și "
	"pachetele personale se șterg; identificatorul păstrat nu păstrează profilul sau înscrierea de pe server.")
# New note announcement (receiver and web): title, message, what is new compared to the previous note (paragraphs
# from the image-site/data/nota-testeri.json, word for word), tester menu status, and buttons.
NOTA_ANUNT_TITLU = N_("Nota de confidențialitate s-a schimbat")
NOTA_ANUNT = N_("Nota de confidențialitate a beta testerilor s-a schimbat. Ca receptorul să trimită mai departe "
	"jurnalele, citește ce e nou și acceptă.")
# News also includes note 3, for those coming from an older note.
NOTA_NOUTATI = (
	N_("Modulele de acces instalate: pentru fiecare, numele pachetului și versiunea lui, feedul din care se poate lua "
		"aceeași versiune, dacă e modulul ales și dacă rulează. Fără fișierele lor de configurare, chei, servere, "
		"cititoare sau canalele deschise cu ele."),
	IDENTITATE_PASTRATA,
)
NOTA_ACCEPT_RAND = N_("Cu Accept ești de acord cu nota nouă și receptorul trimite din nou datele bifate de tine până acum.")
NOTA_OPRITA = N_("Trimiterea e oprită până accepți nota nouă.")
NOTA_BUTOANE = {
	"citeste": (N_("Citește nota întreagă"), N_("Pe ecran, cu săgețile. EXIT te întoarce aici.")),
	"accept": (N_("Accept"), N_("Datele bifate de tine pleacă din nou, ca până acum.")),
	"mai_tarziu": (N_("Mai târziu"), N_("Îți amintim mâine.")),
}
NOTA_ACCEPTATA = N_("Mulțumim. Receptorul trimite din nou datele bifate.")
# After first activation (TV and web, same text from acceptaAcord) and in the exit question: many frequently turned
# Beta tester on and off, thinking it was remote support.
DUPA_ACTIVARE = N_("Lasă Beta tester pornit: lucrează singur, în fundal. Dacă ieși din program cu ștergerea datelor, "
	"datele personale se șterg și pierzi statutul de beta tester de pe site. Identificatorul anonim rămâne pe receptor.")
NU_E_ASISTENTA = N_("Asistența de la distanță e altceva: o pornești numai când ai nevoie, din Meniu > Setări > "
	"Asistență de la distanță.")
LA_IESIRE = N_("Pierzi statutul de beta tester de pe site. Identificatorul anonim rămâne pe receptor pe termen "
	"nedeterminat; numele, e-mailul, legarea contului, cheia profilului și pachetele personale se șterg.")
STERGERE_DISC = N_("Ștergerea nu s-a încheiat pe receptor din cauza unei erori de scriere. "
	"Cererea salvată se reia automat; până atunci nu se trimit date personale.")
CHEIE_DISC = N_("Cheia profilului nu poate fi citită sau salvată pe receptor. Profilul nu a fost schimbat.")
# The short line below each line of the tester menu and the unregistered one (on receiver and web): exactly what the
# line does.
RANDURI_MENIU = {
	"forum": N_("Ce scriu testerii acestui receptor; scrii și tu, cu capturi."),
	"mesaj": N_("O greșeală, o idee sau o întrebare, direct echipei."),
	"raport_canal": N_("Canalul de acum nu merge: datele lui tehnice pleacă pe loc."),
	"trimite_acum": N_("Datele bifate pleacă imediat."),
	"trimise": N_("Ultimele pachete plecate și starea fiecăruia."),
	"raspunsuri": N_("Ce ți-a răspuns echipa la mesaje."),
	"cont": N_("Receptoarele, mesajele și asistențele tale din contul de pe site."),
	"date": N_("Alegi ce date pleacă, numele și e-mailul."),
	"acum": N_("Tot ce a plecat în ultimul pachet."),
	"probe": N_("Probe pe receptor: ce merge și ce nu."),
	"canal_testeri": N_("Versiunile noi ajung întâi la tine."),
	"public": N_("Numele cu care apari pe forum și pe site."),
	"nota": N_("Ce date pleacă, cine le primește, cât se păstrează."),
	"pauza": N_("Nu mai trimite nimic; pornești din nou cu aceeași înscriere."),
	"iesire": N_("Serverul șterge datele acestei înscrieri. Înscrierile din alte sloturi rămân."),
	"nota_noua": NOTA_OPRITA,
}
RANDURI_VIZITATOR = {
	"acord": N_("Alegi ce date trimiți; sunt anonime."),
	"reia": N_("Aceeași înscriere: numele public și punctele XP rămân."),
	"forum": N_("Citește ce scriu testerii acestui receptor."),
}
# advantages shown to the unregistered user (on receiver and in web): (key, icon, title, row); the first true
# AVANTAJE_ARATATE appear on his receiver (canal_testeri keys, forum only if the module exists)
AVANTAJE = (
	("canal_testeri", "actualizare", N_("Primești versiunile noi înaintea tuturor"),
		N_("Din meniul testerului alegi să primești întâi versiunile pentru testeri.")),
	("forum", "traducere", N_("Scrii pe forumul receptorului, cu capturi de ecran"),
		N_("Forumul traduce singur mesajele pentru fiecare cititor.")),
	("date", "noutati", N_("Imaginea merge mai bine pe modelul tău"),
		N_("Trimiți date anonime, numai cele bifate de tine.")),
	("raspunsuri", "informatii", N_("Echipa îți răspunde la mesaje"),
		N_("Greșeli, idei, întrebări: răspunsul vine în meniul testerului.")),
)
AVANTAJE_ARATATE = 3


def avantaje(exista):
	"""True advantages on this receiver, translated: [(key, icon, title, row)], at most AVANTAJE_ARATATE. exists
	= {key: bool} for advantages related to a module (canal_testeri, forum)."""
	rez = [(cheie, glif, _t(titlu), _t(rand)) for cheie, glif, titlu, rand in AVANTAJE if exista.get(cheie, True)]
	return rez[:AVANTAJE_ARATATE]


FELURI_MESAJ_TEXT = {
	"greseala": N_("Greșeală"),
	"idee": N_("Idee"),
	"intrebare": N_("Întrebare"),
}
STARI_TRIMISE = {
	"coada": N_("în coadă"),
	"trimis": N_("trimis"),
	"pierdut": N_("pierdut, coada era plină"),
	"refuzat": N_("refuzat de server"),
}
STARI_MESAJ = {
	"nou": N_("nou"),
	"citit": N_("citit"),
	"raspuns": N_("are răspuns"),
	"inchis": N_("închis"),
}
NUME_FEL_PACHET = {
	"acord": N_("Acordul"),
	"sterge": N_("Ștergerea datelor"),
	"iesire": N_("Pauza"),
	"mesaj": N_("Mesaj"),
}


def eticheta(fel):
	return _t(ETICHETE[fel][0])


def randScurt(fel):
	return _t(ETICHETE[fel][1])


def textIntrebare():
	return _t(INTREBARE) + "\n\n" + _t(INTREBARE_RAND)


def numeFelPachet(fel):
	if fel in ETICHETE:
		return eticheta(fel)
	return _t(NUME_FEL_PACHET.get(fel, fel))


# ------------------------------------------------------------------ files

def cale(nume, dosar=None):
	return os.path.join(dosar or DOSAR, nume)


def _asiguraDosar(dosar):
	try:
		os.makedirs(dosar, exist_ok=True)
		os.chmod(dosar, 0o700)
	except OSError:
		pass


def scrieAtomic(cale_fisier, octeti, mod=None):
	"""Temporary file next to the good one, fsync, os.replace (a crash does not leave a half-written file)."""
	_asiguraDosar(os.path.dirname(cale_fisier))
	nou = cale_fisier + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		if mod is not None:
			os.chmod(nou, mod)
		os.replace(nou, cale_fisier)
	except BaseException:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def citesteJson(cale_fisier, implicit=None):
	try:
		with open(cale_fisier, "r", encoding="utf-8") as f:
			return json.load(f)
	except (OSError, IOError, ValueError):
		return implicit


def scrieJson(cale_fisier, obiect):
	scrieAtomic(cale_fisier, json.dumps(obiect, ensure_ascii=False, sort_keys=True,
		separators=(",", ":")).encode("utf-8"))


def _syncDosar(dosar):
	"""Persist directory entries before advancing a deletion barrier."""
	if os.name == "posix":
		fd = os.open(dosar, os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)


def _sterge(cale_fisier):
	try:
		os.remove(cale_fisier)
	except OSError:
		pass


def _citesteText(cale_fisier, maxim=65536):
	try:
		with open(cale_fisier, "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (OSError, IOError):
		return None


def _cale(radacina, cale_fisier):
	if not radacina:
		return cale_fisier
	return os.path.join(radacina, cale_fisier.lstrip("/"))


def oraUtc(secunde=None):
	""""YYYY-MM-DDTHH:MMZ", to the minute, in UTC (without the user's timezone)."""
	return time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(time.time() if secunde is None else secunde))


def ziUtc(secunde=None):
	return time.strftime("%Y-%m-%d", time.gmtime(time.time() if secunde is None else secunde))


# ------------------------------------------------------------------ receiver fingerprint The
# identifier (id) is new at every tuning, so the same receiver installed in multiple slots, reinstalled or entered into the program
# again would appear as multiple testers. The fingerprint links it to the device without showing it: PBKDF2-HMAC-SHA256 from the
# MAC address of eth0 (lowercase, aa:bb:...) and the CID of the eMMC memory, separated by |, with a fixed salt; 16 bytes in hex (32
# of signs). The MAC and CID never leave the receiver; they cannot be found from the fingerprint. It is done once per process (on
# thread, without network) and kept in memory. Without MAC and without CID: the fingerprint is empty.
CALE_MAC = "/sys/class/net/eth0/address"
CALE_CID = "/sys/block/mmcblk0/device/cid"
SARE_AMPRENTA = b"hds-receptor-amprenta-v1"
ITERATII_AMPRENTA = 100000
_amprenta = None
_LACAT_AMPRENTA = threading.Lock()


def calculeazaAmprenta(mac, cid):
	"""Fingerprint from MAC and CID (texts; missing = empty): 32 hex characters, or "" when both are missing."""
	mac = (mac or "").strip().lower()
	if mac.replace(":", "").replace("0", "") == "":
		mac = ""
	cid = "".join((cid or "").split()).lower()
	if not mac and not cid:
		return ""
	return hashlib.pbkdf2_hmac("sha256", ("%s|%s" % (mac, cid)).encode("utf-8"), SARE_AMPRENTA, ITERATII_AMPRENTA,
		16).hex()


def amprenta(radacina=""):
	"""Fingerprint of this receiver, created once per process."""
	global _amprenta
	with _LACAT_AMPRENTA:
		if _amprenta is None:
			from Tools.BlockDevices import internalMmcDisk
			disc = internalMmcDisk(radacina)
			cale_cid = "/sys/block/%s/device/cid" % disc if disc else ""
			_amprenta = calculeazaAmprenta(_citesteText(_cale(radacina, CALE_MAC), 64),
				_citesteText(_cale(radacina, cale_cid), 128) if cale_cid else "")
		return _amprenta


def _notaAcceptata():
	if threading.current_thread() is threading.main_thread():
		try:
			return int(_b(None).nota.value)
		except Exception:
			return 0
	return _NOTA_LOCALA


def cuAmprenta(corp):
	"""Body of a package with fingerprint next to id (a copy). The fingerprint only leaves with note 2 (the one describing it): note from
	the body or, for bodies without a note (deletion, profile), the note accepted on the receiver. Bodies without an id remain as they are."""
	if not isinstance(corp, dict) or "id" not in corp or "amprenta" in corp:
		return corp
	try:
		nota = int(corp["nota"]) if "nota" in corp else _notaAcceptata()
	except (TypeError, ValueError):
		nota = 0
	if nota < 2:
		return corp
	c = dict(corp)
	c["amprenta"] = amprenta()
	return c


def identificatorNou():
	"""32 random hex digits: nothing from the receiver (MAC, serial, board header)."""
	return os.urandom(16).hex()


def idValid(text):
	return bool(text) and bool(_ID.match(text))


# ------------------------------------------------------------------ settings

def initConfig(config=None):
	"""config.hds_beta, created at first use."""
	global _NOTA_LOCALA
	if config is None:
		from Components.config import config
	if "hds_beta" in config.content.items:
		_NOTA_LOCALA = int(config.hds_beta.nota.value)
		_reiaStergerea(config.hds_beta)
		return config.hds_beta
	from Components.config import ConfigSubsection, ConfigYesNo, ConfigText, ConfigInteger
	b = ConfigSubsection()
	b.activ = ConfigYesNo(default=False)
	for fel in FELURI:
		setattr(b, fel, ConfigYesNo(default=True))
	b.nume = ConfigText(default="", fixed_size=False)
	b.email = ConfigText(default="", fixed_size=False)
	# "" = question not yet asked, "yes", "no" (never appears again), "settings" (registered manually from Settings).
	b.intrebare = ConfigText(default="", fixed_size=False)
	b.id = ConfigText(default="", fixed_size=False)
	b.nota = ConfigInteger(default=0, limits=(0, 9999))
	b.acord = ConfigText(default="", fixed_size=False)
	b.acord_ora = ConfigYesNo(default=False)
	b.server = ConfigText(default=SERVER, fixed_size=False)
	b.public = ConfigText(default="", fixed_size=False)
	b.automat = ConfigYesNo(default=True)
	# FAF1612P: the model the tester wants to test ("" = the detected one); display only, packets keep the detected model
	b.model_dorit = ConfigText(default="", fixed_size=False)
	config.hds_beta = b
	# 0.7.8 set Beta tester on by default and wrote it to disk; without an identifier, it is not a user choice (the agreement
	# always creates the identifier), so it remains off, like on any unregistered receiver.
	if b.activ.value and not idValid(b.id.value):
		b.activ.value = False
		b.activ.save()
	_NOTA_LOCALA = int(b.nota.value)
	_reiaStergerea(b)
	return b


def _b(b=None):
	return b if b is not None else initConfig()


def salveaza(b=None):
	"""Settings written to disk immediately (a crash does not make the question appear again)."""
	global _NOTA_LOCALA, _REVIZIE_ACORD
	b = _b(b)
	_NOTA_LOCALA = int(b.nota.value)
	_REVIZIE_ACORD += 1
	try:
		b.save()
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("salvarea setarilor: %s" % e)


def bife(b=None):
	b = _b(b)
	return dict((fel, bool(getattr(b, fel).value)) for fel in FELURI)


def inscris(b=None):
	"""Program started, with identifier and currently accepted note (tester menu)."""
	b = _b(b)
	return (_STERGERE_DOSAR == DOSAR and _STERGERE is not None and _STERGERE.gata and _STERGERE.ok and
		bool(b.activ.value) and idValid(b.id.value) and int(b.nota.value) >= NOTA)


def notaVeche(b=None):
	"""Registered with an older note: nothing leaves until a new agreement (except deletion)."""
	b = _b(b)
	return bool(b.activ.value) and idValid(b.id.value) and int(b.nota.value) < NOTA


def serverValid(adresa):
	"""https:// anywhere; http:// only to 127.0.0.1 or an address on the local network (tests)."""
	adresa = (adresa or "").strip()
	if adresa.startswith("https://") and len(adresa) > 12:
		return True
	m = re.match(r"\Ahttp://([0-9.]+)(?::\d{1,5})?/", adresa)
	if not m:
		return False
	ip = m.group(1)
	return ip == "127.0.0.1" or ip.startswith("10.") or ip.startswith("192.168.") or \
		bool(re.match(r"\A172\.(1[6-9]|2\d|3[01])\.", ip))


def adresaServer(b=None):
	"""Server address from the hidden setting. For tests, a file in RAM (CALE_SERVER_PROBA, lost on reboot) can
	provide a test server, only http:// to 127.0.0.1 or the local network."""
	b = _b(b)
	return _adresaServer(b.server.value)


def _adresaServer(valoare):
	"""Resolve a captured setting; also usable without config objects on a worker."""
	proba = (_citesteText(CALE_SERVER_PROBA, 256) or "").strip()
	if proba.startswith("http://") and serverValid(proba):
		return proba if proba.endswith("/") else proba + "/"
	adresa = (valoare or "").strip()
	if not serverValid(adresa):
		return SERVER
	return adresa if adresa.endswith("/") else adresa + "/"


def textNume(text, maxim):
	"""A text written by the user: no control characters, no leading/trailing spaces, trimmed."""
	text = "".join(c for c in (text or "") if c >= " " and c != "\x7f").strip()
	return text[:maxim]


def emailValid(text):
	return not text or bool(_EMAIL.match(text))


def numePublicValid(text):
	text = textNume(text, NUME_PUBLIC_MAX + 1)
	return NUME_PUBLIC_MIN <= len(text) <= NUME_PUBLIC_MAX and bool(_NUME_PUBLIC.match(text))


def acceptaAcord(feluri, nume="", email="", b=None, de_unde="setari", acum=None, automat=True):
	""""I agree" (TV or web): checkboxes, name and e-mail, identifier (new if missing), current note. Settings are written
	immediately; the agreement leaves to the server via the queue. -> (success, message)"""
	b = _b(b)
	if not _reiaStergerea(b):
		if _STERGERE is not None and not _STERGERE.gata:
			return False, _t("Se verifică datele programului în fundal. Așteaptă puțin.")
		return False, _t(STERGERE_DISC)
	email = textNume(email, EMAIL_MAX)
	if not emailValid(email):
		return False, _t("Adresa de e-mail nu pare bună.")
	for fel in FELURI:
		getattr(b, fel).value = bool(feluri.get(fel, False))
	b.nume.value = textNume(nume, NUME_MAX)
	b.email.value = email
	b.automat.value = bool(automat)
	if not idValid(b.id.value):
		b.id.value = identificatorNou()
	prima_activare = not b.activ.value
	b.activ.value = True
	b.nota.value = NOTA
	b.acord.value = oraUtc(acum)
	if b.intrebare.value not in ("da", "nu"):
		b.intrebare.value = de_unde
	# The current agreement already has the operating time: it is not resent at the first hour.
	c = _starea.get("contor")
	if c is not None and c.secunde >= ORA_S:
		b.acord_ora.value = True
	salveaza(b)

	def dupaAcord(s):
		s["nota_veche"] = False
		s["fara_acord"] = False
		# The current collection replaces today's daily submission (not a second time in a few minutes).
		s["ultim_auto"] = int(time.time())
	schimbaStare(dupaAcord)
	_ceruteAcum["acord"] = True
	_ceruteAcum["culegere"] = True
	# The number of testers for the model is requested again (now it counts them too).
	_starea["numar_cand"] = None
	text = _t("Felicitări, ești beta tester. Datele bifate pleacă de acum.")
	if prima_activare:
		_canalDupaPauza()
		text += "\n\n" + _t(DUPA_ACTIVARE) + "\n\n" + _t(NU_E_ASISTENTA)
	return True, text


def schimbaBife(feluri, nume=None, email=None, b=None, automat=None):
	"""Checkboxes changed from the tester menu: a new agreement leaves (the server then refuses the unchecked types)."""
	b = _b(b)
	if not inscris(b):
		return False, _t("Nu ești înscris în programul de beta testeri.")
	if email is not None:
		email = textNume(email, EMAIL_MAX)
		if not emailValid(email):
			return False, _t("Adresa de e-mail nu pare bună.")
		b.email.value = email
	if nume is not None:
		b.nume.value = textNume(nume, NUME_MAX)
	if automat is not None:
		b.automat.value = bool(automat)
	for fel in FELURI:
		if fel in feluri:
			getattr(b, fel).value = bool(feluri[fel])
	b.acord.value = oraUtc()
	salveaza(b)
	_ceruteAcum["acord"] = True
	return True, _t("Salvat. Serverul primește alegerile noi cu următoarea trimitere.")


def raspundeIntrebarii(da, b=None):
	"""Answer to the question, written immediately. No: never appears again."""
	b = _b(b)
	b.intrebare.value = "da" if da else "nu"
	salveaza(b)


def modulCanalTesteri():
	"""Components.HdsActualizari with the tester channel checkbox (Receive tester versions first), or None: the line in the
	tester menu (TV and web) does not appear. The module also exists in 0.6.7, without the checkbox, so the name is checked,
	not just the import; the import is here, not above (HdsActualizari also asks this module)."""
	try:
		from Components import HdsActualizari as A
		if hasattr(A, "testeri_pornit") and hasattr(A, "TEXT_BIFA_TESTERI") and hasattr(getattr(A, "actualizari", None),
				"testeri"):
			return A
	except Exception as e:
		_jurnal("canalul testerilor: %s" % e)
	return None


def canalTesteriPornit(A=None):
	"""Is the tester channel checkbox checked? (False without module)."""
	A = A or modulCanalTesteri()
	try:
		return bool(A is not None and A.testeri_pornit())
	except Exception:
		return False


def opresteCanalTesteri():
	"""Those who exit the program no longer receive tester versions: the tester channel checkbox stops. Without that
	module or without the checkbox turned on, it does nothing."""
	A = modulCanalTesteri()
	if A is None or not canalTesteriPornit(A):
		return
	try:
		if A.actualizari.testeri(False):
			_jurnal("canalul testerilor oprit la iesire")
		else:
			_jurnal("canalul testerilor la iesire: %s" % (getattr(A.actualizari, "mesaj", "") or "nu s-a putut"))
	except Exception as e:
		_jurnal("canalul testerilor la iesire: %s" % e)


def iesire(b=None, gata=None):
	"""Start local deletion; completion and config access stay on main."""
	global _STERGERE, _STERGERE_DOSAR, _GENERATIE
	b = _b(b)
	corp = {"v": PROTOCOL, "id": b.id.value if idValid(b.id.value) else "", "nota": int(b.nota.value)}
	if _STERGERE is not None and not _STERGERE.gata:
		if gata is not None:
			_STERGERE.dupa.append(gata)
		if _STERGERE.corp is None:
			_STERGERE.cerere_noua = corp
		return _STERGERE
	_GENERATIE += 1
	_STERGERE_DOSAR = DOSAR
	_STERGERE = StergereLocala(b, corp, gata)
	return _STERGERE


def _reiaStergerea(b):
	"""Only schedule IO here, never read the disk in initConfig or tic."""
	global _STERGERE, _STERGERE_DOSAR
	if _STERGERE_DOSAR != DOSAR or _STERGERE is None or (_STERGERE.gata and not _STERGERE.ok):
		_STERGERE_DOSAR = DOSAR
		_STERGERE = StergereLocala(b)
	return _STERGERE.gata and _STERGERE.ok


class StergereLocala:
	"""Durable intent, main-thread reset, verified byte write, then private-file cleanup."""
	def __init__(self, b, corp=None, gata=None):
		self.b = b
		self.gata = self.ok = False
		self.mesaj = ""
		self.dupa = [gata] if gata is not None else []
		self.rezervare = None
		self.corp = corp
		self.cerere_noua = None
		self.durabila = False
		self._lucru(self._pregateste, self._pregatita)

	def _lucru(self, functie, dupa):
		from Components.HdsPazaModel import LucrareFundal
		self.lucrare = LucrareFundal(functie, dupa)

	def _pregateste(self):
		with _LACAT:
			if self.corp is None:
				try:
					with open(cale("stergere.json"), "r", encoding="utf-8") as f:
						corp = json.load(f)
				except FileNotFoundError:
					try:
						_syncDosar(DOSAR)
					except FileNotFoundError:
						pass
					citesteStare()
					return None
			else:
				corp = cuAmprenta(self.corp)
				corp.pop("nota", None)
				scrieJson(cale("stergere.json"), corp)
				_syncDosar(DOSAR)
			self.durabila = True
			if not isinstance(corp, dict) or not isinstance(corp.get("id"), str) or \
					(corp["id"] and not idValid(corp["id"])):
				raise OSError("Invalid local deletion intent")
			if not re.fullmatch(r"[0-9a-f]{16}", str(corp.get("cerere_locala", ""))):
				corp["cerere_locala"] = os.urandom(8).hex()
				scrieJson(cale("stergere.json"), corp)
				_syncDosar(DOSAR)
			return corp

	def _pregatita(self, corp, eroare):
		global _GENERATIE, _NOTA_LOCALA
		if eroare:
			self._termina(False)
			return
		if corp is None:
			if self.cerere_noua is not None:
				self.corp, self.cerere_noua = self.cerere_noua, None
				self._lucru(self._pregateste, self._pregatita)
				return
			self._termina(True)
			return
		self.corp = corp
		_GENERATIE += 1
		b = self.b
		# Stop personal work immediately, including when the disk must be retried.
		b.activ.value = False
		_ceruteAcum.clear()
		_ceruteAcum["trimite"] = True
		_starea.update({"activ": False, "numar_cand": None, "cerere_raspunsuri": None,
			"raspunsuri_datorat": False, "de_anuntat": False})
		opresteCanalTesteri()
		import sys
		forum = sys.modules.get("Components.HdsForumReceptor")
		if forum is not None:
			with forum._lacat_jeton:
				forum._jeton.update({"jeton": "", "id": "", "expira": 0.0, "nume": "", "cont": None})
		try:
			from Components.config import config, configfile, TranzactieSetari, _octetiSetari
			self.rezervare = TranzactieSetari()
			b.id.value = corp["id"]
			b.nota.value = 0
			_NOTA_LOCALA = 0
			b.acord.value = ""
			b.acord_ora.value = False
			b.nume.value = b.email.value = b.public.value = ""
			b.model_dorit.value = ""
			b.automat.value = True
			for fel in FELURI:
				getattr(b, fel).value = True
			if b.intrebare.value == "":
				b.intrebare.value = "nu"
			b.save()
			self.fisier = configfile.CONFIG_FILE
			self.octeti = _octetiSetari(config.pickle())
			self._lucru(self._scrie, self._scrisa)
		except Exception:
			self._termina(False)

	def _scrie(self):
		from Components.config import _scrieSigur
		if not self.rezervare.ruleaza(_scrieSigur, self.fisier, self.octeti):
			raise OSError("Settings write failed")
		with open(self.fisier, "rb") as f:
			if f.read() != self.octeti:
				raise OSError("Settings verification failed")

	def _scrisa(self, rezultat, eroare):
		if eroare:
			self._termina(False)
			return
		try:
			# Drain unrelated saves using fresh main-thread snapshots before releasing the reservation.
			cereri = self.rezervare.preia()
			if cereri:
				self._lucru(lambda: self.rezervare.termina(cereri), self._scrisa)
				return
			self.rezervare.inchide()
			self.rezervare = None
			self._lucru(self._curata, self._curatata)
		except Exception:
			self._termina(False)

	def _curata(self):
		with _LACAT:
			golesteCoada(pastreaza_stergerea=True, strict=True)
			for nume in ("ultimul.json", "trimise.json", "raspunsuri.json", "raspunsuri-pastrate.json", "stare.json", "cheie", "forum-vazut.json"):
				try:
					if nume == "raspunsuri-pastrate.json":
						with _LACAT_ARHIVA_RASPUNSURI:
							os.remove(cale(nume))
					else:
						os.remove(cale(nume))
				except FileNotFoundError:
					pass
			if idValid(self.corp["id"]):
				marcaj = self.corp["cerere_locala"]
				gasita = False
				for f in _fisiereCoada(strict=True):
					if "-sterge-" in f and f.split("-", 1)[0].endswith(marcaj):
						with gzip.open(os.path.join(dosarCoada(), f), "rt", encoding="utf-8") as fi:
							gasita = json.load(fi).get("id") == self.corp["id"] or gasita
				if not gasita:
					corp = {k: v for k, v in self.corp.items() if k != "cerere_locala"}
					puneInCoada("sterge", "sterge", corp, marcaj=marcaj)
				_syncDosar(dosarCoada())
			os.remove(cale("stergere.json"))
			_syncDosar(DOSAR)

	def _curatata(self, rezultat, eroare):
		self._termina(not eroare)

	def _termina(self, ok):
		if self.rezervare is not None:
			self.rezervare.inchide(fortat=True)
			self.rezervare = None
		self.ok = ok
		if ok:
			self.mesaj = _t("Ai ieșit din program. Cererea de ștergere pleacă la server când ai internet. "
				"Datele personale au fost șterse de pe receptor; identificatorul anonim rămâne pe termen nedeterminat.")
		elif self.durabila:
			self.mesaj = _t(STERGERE_DISC)
		else:
			self.mesaj = _t("Cererea de ștergere nu a putut fi salvată pe receptor. Încearcă din nou.")
		self.gata = True
		for dupa in self.dupa:
			try:
				dupa(self.ok, self.mesaj)
			except Exception as e:
				_jurnal("stergere, dupa: %s" % e.__class__.__name__)
		self.dupa = []



def _canalDupaPauza():
	"""Restarting after pause (TODO 1391 b): tester channel set back to how it was before the pause."""
	try:
		if not citesteStare().get("canal_testeri_pauza"):
			return
		schimbaStare(lambda st: st.pop("canal_testeri_pauza", None))
		A = modulCanalTesteri()
		if A is not None and not canalTesteriPornit(A):
			A.actualizari.testeri(True)
			_jurnal("canalul testerilor pus la loc dupa pauza")
	except Exception as e:
		_jurnal("canalul testerilor dupa pauza: %s" % e)


def inPauza(b=None):
	"""Beta tester paused (TODO 1391 b): off, but with identifier and note kept."""
	b = _b(b)
	return not b.activ.value and idValid(b.id.value) and int(b.nota.value or 0) > 0


def pauza(b=None):
	""""Pause (keep registration)" (TODO 1391 b; Eduard 30.10.2026 11:10-11:13: people frequently turn Beta tester on
	and off). The receiver no longer sends anything and exits the count via the server's "exit" route (Api::exit:
	without deletion, data remains until its deadlines), but keeps the identifier, note, checkboxes, name, e-mail,
	public name, and profile key. Restarting (acceptaAcord) uses the same identifier, and the server returns the
	same registration (exited = NULL). The queue of other packages is cleared. -> (success, message)"""
	b = _b(b)
	if _STERGERE_DOSAR == DOSAR and _STERGERE is not None and not _STERGERE.gata:
		return False, _t("Se verifică datele programului în fundal. Așteaptă puțin.")
	if not b.activ.value or not idValid(b.id.value):
		return False, _t("Nu ești înscris în programul de beta testeri.")
	golesteCoada(pastreaza_stergerea=True)
	puneInCoada("iesire", "iesire", {"v": PROTOCOL, "id": b.id.value})
	b.activ.value = False
	salveaza(b)
	_jurnal("pauza (inscrierea pastrata)")
	# Tester channel stops on pause and is restored upon restart (acceptaAcord), if it was on.
	canal = canalTesteriPornit()
	schimbaStare(lambda st: st.__setitem__("canal_testeri_pauza", canal))
	opresteCanalTesteri()
	_ceruteAcum["trimite"] = True
	_starea["numar_cand"] = None
	_starea["activ"] = False
	return True, _t("Beta tester e pe pauză: receptorul nu mai trimite nimic. Îl pornești din nou din meniul Beta "
		"tester, cu aceeași înscriere.")


# ------------------------------------------------------------------ new note: announcement and agreement in one click
# Whoever accepted an older note (notaVeche) sends nothing anymore. The announcement tells them: on the receiver at the first
# boot after update (when the channel bar is free, as at a prompt, and at least NOTA_ANUNT_DUPA_S from boot), then at most
# once a day (local day in stare.json: nota_anunt_zi on the receiver, nota_web_zi for "Later" from web); in web at the top
# of any page, until agreement. "Accept" = the new agreement with the checkboxes, name, e-mail and the automatic sending
# from before. The full text of the note is in the image (CALE_NOTA, the copy of image-site/data/nota-testeri.json without the
# "about" field), so the user can read it on the receiver without a navigator.

NOTA_ANUNT_DUPA_S = 120
CEAS_BUN_DUPA = 1700000000      # Receiver clock is set (after 2023); before the network time, the day is unknown.
CALE_NOTA = os.environ.get("HDS_BETA_NOTA") or "/usr/share/enigma2/nota-testeri.json"
NOTA_TEXT_MAX = 256 * 1024


def ziLocala(secunde=None):
	"""Day according to receiver time, "YYYY-MM-DD"; "" while the clock is not set."""
	secunde = time.time() if secunde is None else secunde
	if secunde < CEAS_BUN_DUPA:
		return ""
	return time.strftime("%Y-%m-%d", time.localtime(secunde))


def anuntNotaDatorat(b=None, stare=None, acum=None, cheie="nota_anunt_zi"):
	"""Is the new note announcement to be shown today? Only with the old note, with the clock set and if it hasn't been shown (or postponed)
	today. `cheie`: nota_anunt_zi (the receiver) or nota_web_zi (the web banner)."""
	if not notaVeche(b):
		return False
	zi = ziLocala(acum)
	if not zi:
		return False
	stare = citesteStare() if stare is None else stare
	return stare.get(cheie) != zi


def amanaAnuntNota(acum=None, cheie="nota_anunt_zi"):
	"""Announcement shown today or "Later": returns the next day."""
	zi = ziLocala(acum)
	if zi:
		schimbaStare(lambda s: s.__setitem__(cheie, zi))
	return True, _t("Îți amintim mâine.")


def acceptaNotaNoua(b=None):
	""""Accept" from announcement (receiver or web): agreement on the current note, with previous choices. -> (success, message)"""
	b = _b(b)
	if not notaVeche(b):
		return False, _t("Nu ești înscris în programul de beta testeri.")
	ok, mesaj_ = acceptaAcord(bife(b), b.nume.value, b.email.value, b, de_unde="setari", automat=bool(b.automat.value))
	if not ok:
		return False, mesaj_
	_jurnal("nota %d acceptata din anunt" % NOTA)
	return True, _t(NOTA_ACCEPTATA)


def noutatiNota():
	"""What is new in the current note, translated: [text]."""
	d = _documentNota(CALE_NOTA)
	if d:
		n = d.get(limbaNotei()) or {}
		texte = n.get("noutati")
		if isinstance(texte, list) and texte and all(isinstance(t, str) for t in texte):
			return list(texte)
	return [_t(t) for t in NOTA_NOUTATI]


def limbaNotei(limba_=None):
	"""Language of the delivered copy; English for languages without full translation."""
	limba_ = limba() if limba_ is None else limba_
	cod = (limba_ or "").lower().replace("-", "_").split("_")[0]
	return cod if cod in ("ar", "bg", "ca", "cs", "da", "de", "el", "en", "es", "et", "fi", "fr", "fy", "hr", "hu", "is", "it", "lt", "lv", "nl", "no", "pl", "pt", "ro", "ru", "sk", "sl", "sq", "sr", "sv", "tr", "uk", "uz", "ka", "zh") else "en"


def adresaNotei(limba_=None):
	return ADRESA_NOTA if limbaNotei(limba_) == "ro" else ADRESA_NOTA_EN


def _randuriNota(valoare):
	"""Text of a section field: paragraphs, table rows (label: text), lists. Links no: their text
	is already in paragraphs."""
	rez = []
	for x in valoare if isinstance(valoare, list) else []:
		if isinstance(x, str):
			rez.append(x)
		elif isinstance(x, list) and x and all(isinstance(y, str) for y in x):
			rez.append(": ".join(x))
	return rez


def _documentNota(cale_nota, limba_=None):
	cod = limbaNotei(limba_)
	local = os.path.join(os.path.dirname(cale_nota), "nota-testeri", cod + ".json")
	for candidat in (local, cale_nota):
		try:
			if os.path.getsize(candidat) > NOTA_TEXT_MAX:
				continue
			with open(candidat, "rb") as f:
				d = json.loads(f.read().decode("utf-8"))
		except (OSError, IOError, ValueError):
			continue
		if not isinstance(d, dict) or d.get("versiune") != NOTA:
			continue
		if candidat == local and not isinstance(d.get(cod), dict):
			continue
		return d
	return None


def textNota(limba_=None, cale_nota=None):
	"""Note delivered in the menu language; None when missing or the version does not match."""
	d = _documentNota(cale_nota or CALE_NOTA, limba_)
	if d is None:
		return None
	n = d.get(limbaNotei(limba_)) or d.get("en") or d.get("ro") or {}
	if not isinstance(n, dict) or not isinstance(n.get("sectiuni"), list):
		return None
	parti = [n.get("versiune_text") or "", n.get("rezumat") or ""]
	for s in n["sectiuni"]:
		if not isinstance(s, dict):
			continue
		parti.append((s.get("titlu") or "").upper())
		for camp in ("paragrafe", "tabel", "lista", "pasi", "paragrafe_dupa"):
			lista = _randuriNota(s.get(camp))
			if camp in ("tabel", "lista"):
				lista = ["•  " + x for x in lista]
			elif camp == "pasi":
				lista = ["%d. %s" % (k + 1, x) for k, x in enumerate(lista)]
			parti.extend(lista)
	text = "\n\n".join(p for p in parti if p)
	return (n.get("titlu") or _t("Nota de confidențialitate")), text


# Requests made from the screen or web, collected by tic() on the enigma2 thread.
_ceruteAcum = {}


# ------------------------------------------------------------------ hour counter and count

class Contor(object):
	"""Cumulative operating hours (excluding standby) and usage count, in the ORE file (a small JSON)."""

	def __init__(self, cale_fisier=None, ceas=None, citire=True):
		self.cale = cale_fisier or cale("ore.json")
		self.ceas = ceas or time.monotonic
		self.secunde = 0.0
		self.ecrane = {}
		self.zapuri = 0
		self.inregistrari = 0
		self._ultim = None
		self._scris = None
		self._discLacat = threading.Lock()
		self._coadaLacat = threading.Lock()
		self._serieScriere = self._serieSalvata = 0
		self._scriereInCurs = False
		self._scriereCeruta = None
		if citire:
			self.citeste()

	def citeste(self):
		d = citesteJson(self.cale, {}) or {}
		try:
			self.secunde = max(0.0, float(d.get("secunde", 0)))
		except (TypeError, ValueError):
			self.secunde = 0.0
		ecrane = d.get("ecrane") or {}
		self.ecrane = dict((str(k)[:60], int(v)) for k, v in list(ecrane.items())[:ECRANE_MAX]
			if isinstance(v, int) and v > 0)
		self.zapuri = int(d.get("zapuri", 0) or 0)
		self.inregistrari = int(d.get("inregistrari", 0) or 0)

	def tic(self, standby, acum=None):
		acum = self.ceas() if acum is None else acum
		if self._ultim is not None and not standby:
			pas = acum - self._ultim
			if 0 < pas < 10 * TIC_S:
				self.secunde += pas
		self._ultim = acum
		if self._scris is None:
			self._scris = acum

	def ore(self):
		return round(self.secunde / 3600.0, 1)

	def trebuieScris(self, interval, acum=None):
		acum = self.ceas() if acum is None else acum
		return self._scris is not None and acum - self._scris >= interval

	def scrie(self, acum=None):
		"""Explicit save, including at shutdown: barrier against periodic writes."""
		self._scrieDate(self._fotografieScriere(acum))

	def _fotografieScriere(self, acum):
		self._scris = self.ceas() if acum is None else acum
		self._serieScriere += 1
		return (self._serieScriere, _GENERATIE, {"secunde": int(self.secunde),
			"ecrane": dict(self.ecrane), "zapuri": self.zapuri, "inregistrari": self.inregistrari})

	def _scrieDate(self, cerere):
		serie, generatie, date = cerere
		try:
			with self._discLacat:
				if generatie != _GENERATIE or serie <= self._serieSalvata:
					return
				scrieJson(self.cale, date)
				self._serieSalvata = serie
		except (OSError, IOError) as e:
			_jurnal("contorul orei: %s" % e)

	def scrieInFundal(self, acum=None):
		"""A single active write and at most the newest snapshot pending."""
		cerere = self._fotografieScriere(acum)
		with self._coadaLacat:
			self._scriereCeruta = cerere
			if self._scriereInCurs:
				return
			self._scriereInCurs = True
			try:
				_thread.start_new_thread(self._scrieCoada, ())
			except Exception:
				self._scriereInCurs = False
				self._scris = (self.ceas() if acum is None else acum) - SCRIERE_PANA_LA_INTREBARE_S
				_jurnal("contorul orei: scrierea pe fir se reia la urmatorul tic")

	def _scrieCoada(self):
		while True:
			with self._coadaLacat:
				cerere, self._scriereCeruta = self._scriereCeruta, None
				if cerere is None:
					self._scriereInCurs = False
					return
			self._scrieDate(cerere)

	def numaraEcran(self, nume):
		if not nume or esteEcranDeAcces(nume):
			return
		nume = nume[:60]
		if nume in self.ecrane or len(self.ecrane) < ECRANE_MAX:
			self.ecrane[nume] = self.ecrane.get(nume, 0) + 1

	def utilizare(self):
		"""Data of the "usage" type so far; after sending, it is reset to zero (zeroUtilizare)."""
		return {"ecrane": dict(self.ecrane), "zapuri": self.zapuri, "inregistrari": self.inregistrari}

	def zeroUtilizare(self):
		self.ecrane = {}
		self.zapuri = 0
		self.inregistrari = 0


def trebuieIntrebat(b, contor):
	"""The question: not yet asked, program off, after one cumulative hour."""
	return b.intrebare.value == "" and not bool(b.activ.value) and contor.secunde >= ORA_S


def potIntreba(stare):
	"""Only over live TV: `stare` = {standby, bara_libera, movie, recording, lag, repornire = a restart was decided}."""
	return (not stare.get("standby") and stare.get("bara_libera") and not stare.get("film")
		and not stare.get("inregistrare") and not stare.get("decalaj") and not stare.get("repornire"))


# ------------------------------------------------------------------ cleaning texts

# About conditional access, without module names: any word ending in "cam" / "camd" (with digits after), and when attached to
# the next word with a capital letter ("SoftcamSetup", "CamInfo": "camera" remains), names attached to anything ("softcammanager"),
# cards, ECM / EMM / CAID, CI interfaces, decryption, three-letter words "?box", and protocols "cs123x".
_ACCES = re.compile(r"[a-z0-9]*cams?d?[0-9]*(?!(?-i:[a-z]))|softcam|oscam|ncam|cccam|card|cartel|(?<![a-z])ecm|(?<![a-z])emm|caid|provid|"
	r"(?<![a-z])ca[_ ]?(?:pmt|info|service|handler|descr)|(?<![a-z])ci[0-9+_ ]|ci\+|ciplus|dvbapi|descifr|decript|"
	r"decrypt|descramb|scrambl|criptat|biss|(?<![a-z])cw(?![a-z])|(?<![a-z])[a-z]box(?![a-z])|(?<![a-z])cs[0-9]{3}x|"
	r"(?<![a-z])sc[0-9]|abonament|subscription|reader|keyserver", re.I)
_SECRET = re.compile(r"pass(?:word|wd)?|pwd|parol|(?<![a-z])psk|wpa|ssid|token|jeton|secret|(?<![a-z])key(?![a-z])|"
	r"apikey|api_key|(?<![a-z])pin(?![a-z])|cookie|authoriz|bearer|credential|cheie|eyJ[\w-]{8,}\.[\w-]{8,}", re.I)
_IP4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_IP6 = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{1,4}(?![0-9A-Fa-f:])")
# Shortened form, with "::" (fe80::1234, kernel messages about IPv6 from hds-blocaj-*.txt; 02.11.2026): no letters
# to the left or right, so std::string or a single "::" remains.
_IP6_SCURT = re.compile(r"(?<![0-9A-Za-z:])(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?::"
	r"(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?(?![0-9A-Za-z:])")
_MAC = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")
_EMAIL_TEXT = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"\b(?:https?|rtsp|rtmp|rtp|udp|ftp|mms|smb|nfs)://[^\s\"'<>]+", re.I)
_FILM = re.compile(r"/(?:media|run/media|mnt|hdd|autofs|home/root/movie|movie)/[^\s\"'<>:]+")
_REF_IPTV = re.compile(r"(?:4097|5001|5002|8193|8739):0:[0-9A-Fa-f:]+%3a[^\s\"']*", re.I)


def esteDeAcces(text):
	"""A line or screen name about conditional access (not sent)."""
	return bool(_ACCES.search(text or ""))


def esteEcranDeAcces(nume):
	"""Class name of a screen about conditional access (HdsInterfeteCam, CiSelection, HdsModuleAcces...): attached words
	are separated first."""
	cuvinte = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", nume or "")
	return esteDeAcces(cuvinte) or bool(re.search(r"(?<![a-z])(?:acces|access|module)(?![a-z])", cuvinte, re.I))


def curata(text):
	"""Full text for the team, only with passwords *** (0.8.0, Eduard 24.11.2026 11:39; in 0.7.8 and 0.7.9 it left in cleartext)."""
	from Components.HdsAsistentaControl import mascheazaParole
	return mascheazaParole(text or "")


# hds-zap.log (0.7.7, lib/service/hdsjurnalzap.cpp): successful zap lines also have "| channel: name=... ref=..." at the end (for
# support, where the user asked for help). In tester packages, the channel remains only on lines with failure ("the channel
# that doesn't work", from note 2); on successful ones (INFO), the tail is cut, otherwise the log would be a list of watched
# channels, and the note says "without your channel lists".
_ZAP_REUSIT_CANAL = re.compile(r"^(.*\[INFO\] \[zap\] .*?) \| canal: .*$")


def faraCanaleReusite(text):
	"""Full text for the team."""
	return text or ""


def coada(text, maxim=JURNAL_MAX):
	"""Last part of a text (the error is usually at the end)."""
	if len(text) <= maxim:
		return text
	return "[...]\n" + text[-maxim:]


_CHEI_EXCEPTIE = (r"pass(?:word|wd)?|pwd|parol(?:a|e)?|token|jeton|secret|key|cheie|api[_-]?key|access[_-]?key|"
	r"private|psk|pin|auth|authorization|authentication|bearer|user(?:name|s)?|login|utilizator|ssid|wpa|wifi|wlan[0-9]*|essid|serial|s/n|sn|cpuid|"
	r"chip_?id|die.?id|uuid|cid|cw|control.?word|biss|ecm|emm|cookie|session")
_VALOARE_EXCEPTIE = re.compile(r"(?<![a-z0-9_])[a-z0-9_.-]*(?:" + _CHEI_EXCEPTIE +
	r")(?:[_-][a-z0-9_-]+)?[\"']?\s*[=:]\s*(?:\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|[^\n]*)", re.I)
_CAMP_EXCEPTIE = re.compile(r"(?<![a-z0-9_])(?:" + _CHEI_EXCEPTIE + r")\s+[^\n]*", re.I)


def curataExceptie(text):
	"""Full text for the team, only with passwords *** (like in clean)."""
	return curata(text)


# ------------------------------------------------------------------ type "logs"

_CDATA_JURNAL = re.compile(r"<enigma2crashlog>\s*<!\[CDATA\[(.*?)\]\]>\s*</enigma2crashlog>", re.S)
_VERSIUNE_XML = re.compile(r"<version>(.*?)</version>", re.S)
_DATA_XML = re.compile(r"<crashdate>(.*?)</crashdate>", re.S)
# FXC1 (0.8.0): stack of the crashed thread, written by main/bsod.cpp after the log (native crashes and eFatal).
_CDATA_STIVA = re.compile(r"<enigma2stiva>\s*<!\[CDATA\[(.*?)\]\]>\s*</enigma2stiva>", re.S)


def felJurnal(nume, text):
	"""(type, text to send) for a log from /home/root/logs: kernel (written by bsod), plugin_extern (error in an
	external plugin, interface continued: Components/HdsPluginExtern), screen (crashed screen), update,
	extensions, error."""
	if nume.startswith("enigma2_crash_"):
		if text.startswith("HD Satelit: raport de eroare, plugin extern"):
			return "plugin_extern", text
		if text.startswith("HD Satelit: raport de eroare"):
			return "ecran", text
		m = _CDATA_JURNAL.search(text)
		versiune = _VERSIUNE_XML.search(text)
		data = _DATA_XML.search(text)
		parti = []
		if versiune:
			parti.append("versiune: %s" % versiune.group(1).strip()[:40])
		if data:
			parti.append("data: %s" % data.group(1).strip()[:40])
		if m:
			parti.append(m.group(1).replace("]]]]><![CDATA[>", "]]>"))
		else:
			parti.append(text.split("<image>")[0])
		stiva = _CDATA_STIVA.search(text)
		if stiva:
			parti.append(stiva.group(1).replace("]]]]><![CDATA[>", "]]>"))
		return "nucleu", "\n".join(parti)
	if nume.startswith("hds-actualizari") or nume.startswith("hds-actualizare"):
		return "actualizare", text
	if nume.startswith("hds-extensii"):
		return "extensii", text
	if nume.startswith("hds-blocaj-"):
		return "blocaj", text
	return "eroare", text


# Image logs that only state a good status (first boot without SSH folder on stick, services running, no copy of another image): do
# not leave and are not counted towards the daily limit (JURNALE_PE_ZI), otherwise they would take the place of real errors.
_STARE_BUNA = (
	("hds-ssh", re.compile(r"prima pornire: niciun dosar hdsatelit/ssh pe stick")),
	("hds-servicii", re.compile(r"stare ok\b")),
	("hds-restaurare", re.compile(r"se cauta o copie a altei imagini|0 copii gasite|nicio copie|setarile puse")),
)
_CUVINTE_EROARE = re.compile(r"eroare|esec|eșec|error|fail|cazut|căzut|blocat|timeout|traceback|exception", re.I)


def doarStareBuna(nume, text):
	"""The log ends with a known good status and has no error words (then it is not sent)."""
	randuri = [r for r in (text or "").splitlines() if r.strip()]
	if not randuri:
		return False
	for prefix, buna in _STARE_BUNA:
		if nume.startswith(prefix):
			return bool(buna.search(randuri[-1])) and not _CUVINTE_EROARE.search(text)
	return False


def jurnalPermis(nume):
	"""Image logs from /home/root/logs that can leave: crash logs, interface stacks kept by the watchdog during a
	freeze, and *.log; NOT the system log (it has network addresses and Wi-Fi names) and not full debug
	logs."""
	if not nume or "/" in nume or nume.startswith("."):
		return False
	# Explorer audit remains local; editor copies do not leave either.
	if nume.startswith("hds-fisiere.log") or ".hds-inainte" in nume:
		return False
	# Interface log has two rotated copies, already masked upon writing.
	if nume in ("hds-interfata.log", "hds-interfata.log.1", "hds-interfata.log.2"):
		return True
	if nume.startswith("messages") or nume.startswith("syslog") or nume.startswith("Enigma2-debug"):
		return False
	if nume.startswith("enigma2_crash_") and nume.endswith(".log"):
		return True
	if nume.startswith("enigma2-stive-") and nume.endswith(".txt"):
		return True
	# Stacks of frozen threads and kernel log queue, written by the watchdog before a hard reboot.
	if nume.startswith("hds-blocaj-") and nume.endswith(".txt"):
		return True
	return nume.startswith("hds-") and nume.endswith(".log")


def esteCadere(nume):
	"""Crashes, freezes, and hds-caderi.log (limit CADERI_PE_ZI, before usual logs)."""
	return (nume == "hds-caderi.log" or nume.startswith("enigma2_crash_") or
		nume.startswith("enigma2-stive-") or nume.startswith("hds-blocaj-"))


def esteRar(nume):
	"""Update logs, new image logs, and restore logs (limit RARE_PE_ZI, next to usual ones)."""
	return nume.startswith(JURNALE_RARE)


def esteMotor(nume):
	"""Motor command logs (limit MOTOR_PE_ZI, next to usual and rare ones)."""
	return nume in JURNALE_MOTOR


def esteHdmi(nume):
	"""HDMI log: mode applied, TV connection, switching (limit HDMI_PE_ZI, next to others)."""
	return nume in JURNALE_HDMI


def inregistrareRecenta(nume_schimbate):
	"""hds-inregistrari.log changed since the last package (a recording started, stopped or crashed;
	HdsJurnalInregistrari writes at each). `nume_schimbate`: names of new or changed package logs."""
	return JURNALE_INREGISTRARE[0] in nume_schimbate


def esteInregistrare(nume, recenta):
	"""Recording and decoder logs when a recording is from the last hour (limit INREGISTRARE_PE_ZI)."""
	return bool(recenta) and nume in JURNALE_INREGISTRARE


# Python thread stacks of enigma2 (faulthandler, written by the watchdog before stopping an unresponsive interface):
# only its format rows leave, as in the boot report (hds-raport.sh, rp_stive) Thread header: up to
# Python 3.13 "Thread 0x... (most recent call first):"; on 3.14 with the thread name in square brackets ("Thread 0x...
# [hds-procesor] (...)"); a single thread (faulthandler with all_threads=False, SIGRTMIN+7 from 0.7.7): "Stack (most recent
# call first):". The image stack thread (HdsPaznic.textStive, 0.7.7) writes the header without a name and the name on
# the "# thread: <name>" row immediately before. The watchdog copy says at the top how they were read ("== Python stacks
# (...)": from Python, so the Python lock was free, or from signal); the row leaves as "Python stacks: ...", without
# "== " in front, which in the boot report starts a section.
_STIVA_FIR = re.compile(r"^(Current thread|Thread) 0x[0-9A-Fa-f]+( \[(.*)\])? \(most recent call first\):$")
_STIVA_UN_FIR = "Stack (most recent call first):"
_STIVA_NUME = "# fir: "
_STIVA_CUM = re.compile(r"^== stivele Python \((citite din Python|din semnal, toate firele|din semnal, semnalul [0-9]+)\)$")
_STIVA_CADRU = re.compile(r'^  File "([A-Za-z0-9_./-]+)", line ([0-9]+|\?\?\?) in ([A-Za-z0-9_<>]+)$')
_STIVA_PYTHON = re.compile(r"python3(\.[0-9]+)?/")
_STIVA_NUME_SEMNE = re.compile(r"[^A-Za-z0-9 _.()-]")
_STIVA_NUME_IP = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+")
# How much is read from a stack file: in faulthandler format with all threads, the main thread ("Current thread") is LAST,
# after threads seen by the kernel and other threads; with 8 KiB, it was cut exactly at an interface with many threads (the
# largest real copy on the test receiver, with 13 threads, has 4.8 KiB).
STIVE_CITITE = 16384


def numeFirStiva(nume):
	"""Name of a thread from the stack header: letters, digits, space and _ . ( ) -, an IPv4 address as x.x.x.x, at most
	40 characters; an access module (frame rule) is only "access-module"."""
	nume = _STIVA_NUME_IP.sub("x.x.x.x", _STIVA_NUME_SEMNE.sub("", nume or ""))[:40].strip()
	if "cam" in nume.lower() or esteDeAcces(nume):
		return "modul-acces"
	return nume


# LOT2212M: what the kernel saw of the threads of enigma2 (hds-watchdog.salveaza_context_proces: state, wchan, system call, kernel
# stacks, memory). It holds no Python frame, so stiveCurate made all of these files empty (17 of 17 in the packages of 0.8.0),
# and the reason of a hang in a driver was lost; it goes through curata, like the other logs.
NUME_STIVE_NUCLEU = "-nucleu.txt"


def stiveCurate(text):
	"""Only stack lines: threads without address (with thread name, when it has one), frames as file, line and
	function, path cut to what follows enigma2/python/ or python3.N/ (other path: "(other file)"); an access module
	frame is only "(access-module)". Without clean(): its rules remove entire lines with common function names, and a
	stack with gaps says nothing."""
	rez = []
	nume_fir = ""
	for rand in (text or "")[:STIVE_CITITE].splitlines():
		if rand.startswith(_STIVA_NUME):
			nume_fir = rand[len(_STIVA_NUME):]
			continue
		inainte, nume_fir = nume_fir, ""
		m = _STIVA_FIR.match(rand)
		if m:
			nume = numeFirStiva(m.group(3) if m.group(2) else inainte)
			rez.append("%s%s (most recent call first):" % (m.group(1), (" [%s]" % nume) if nume else ""))
			continue
		if rand in (_STIVA_UN_FIR, "  <no Python frame>"):
			rez.append(rand)
			continue
		m = _STIVA_CUM.match(rand)
		if m:
			rez.append("stivele Python: %s" % m.group(1))
			continue
		m = _STIVA_CADRU.match(rand)
		if not m:
			continue
		if "cam" in rand.lower() or esteDeAcces(rand):
			rez.append("  (modul-acces)")
			continue
		cale = m.group(1)
		i = cale.find("enigma2/python/")
		if i >= 0:
			cale = cale[i:]
		else:
			p = _STIVA_PYTHON.search(cale)
			cale = cale[p.start():] if p else "(alt fisier)"
		rez.append('  File "%s", line %s in %s' % (cale, m.group(2), m.group(3)))
	return "\n".join(rez)


def culegeJurnale(stare, dosar_logs=None, cale_paznic=None, acum=None, maxim=JURNALE_PE_ZI):
	"""New logs since the last submission (name, size and time kept in state["logs"]) and new rows from the watchdog
	log. -> data (dict) or None when there is nothing new. `stare` changes (is written after the package is in
	the queue)."""
	dosar_logs = dosar_logs or CALE_LOGS
	vazute = stare.setdefault("jurnale", {})
	zi = ziUtc(acum)
	if stare.get("jurnale_zi") != zi:
		stare["jurnale_zi"] = zi
		stare["jurnale_azi"] = 0
		stare["caderi_azi"] = 0
		stare["rare_azi"] = 0
		stare["motor_azi"] = 0
		stare["hdmi_azi"] = 0
		stare["inregistrare_azi"] = 0
	ramase = max(0, maxim - int(stare.get("jurnale_azi", 0)))
	ramase_caderi = max(0, CADERI_PE_ZI - int(stare.get("caderi_azi", 0)))
	ramase_rare = max(0, RARE_PE_ZI - int(stare.get("rare_azi", 0)))
	ramase_motor = max(0, MOTOR_PE_ZI - int(stare.get("motor_azi", 0)))
	ramase_hdmi = max(0, HDMI_PE_ZI - int(stare.get("hdmi_azi", 0)))
	ramase_inregistrare = max(0, INREGISTRARE_PE_ZI - int(stare.get("inregistrare_azi", 0)))
	noi = []
	try:
		# FLH2112A: the last rows of the interface log are in RAM until someone reads it
		from Tools.HdsJurnalInterfata import pe_disc
		pe_disc()
	except Exception:
		pass
	try:
		nume_fisiere = os.listdir(dosar_logs)
	except OSError:
		nume_fisiere = []
	for nume in nume_fisiere:
		if not jurnalPermis(nume):
			continue
		cale_fisier = os.path.join(dosar_logs, nume)
		try:
			st = os.stat(cale_fisier)
		except OSError:
			continue
		if os.path.islink(cale_fisier) or not os.path.isfile(cale_fisier):
			continue
		semn = [int(st.st_size), int(st.st_mtime)]
		if vazute.get(nume) == semn:
			continue
		noi.append((st.st_mtime, nume, cale_fisier, semn))
	# First crashes and freezes (their limit), then usual logs (their limit); in each group, newest first.
	noi.sort(key=lambda x: (not esteCadere(x[1]), -x[0]))
	# A recording since the last package (its log changed), no matter how long ago that was sent: at Catalin's,
	# the next package came ~20 hours after REC.
	recenta = inregistrareRecenta([x[1] for x in noi])
	jurnale = []
	obisnuite = caderi = rare = motor = hdmi = inregistrare = 0
	for mtime, nume, cale_fisier, semn in noi:
		cadere = esteCadere(nume)
		rar = not cadere and esteRar(nume)
		de_motor = not cadere and not rar and esteMotor(nume)
		de_hdmi = not cadere and not rar and not de_motor and esteHdmi(nume)
		de_inregistrare = not cadere and not rar and not de_motor and not de_hdmi and esteInregistrare(nume, recenta)
		if ((cadere and caderi >= ramase_caderi) or (rar and rare >= ramase_rare) or
				(de_motor and motor >= ramase_motor) or (de_hdmi and hdmi >= ramase_hdmi) or
				(de_inregistrare and inregistrare >= ramase_inregistrare) or
				(not cadere and not rar and not de_motor and not de_hdmi and not de_inregistrare and obisnuite >= ramase)):
			continue
		crash = nume.startswith("enigma2_crash_")
		text = _citesteCadere(cale_fisier) if crash else _citesteCoada(cale_fisier, 4 * JURNAL_MAX)
		if text is None:
			continue
		fel, text = felJurnal(nume, text)
		if fel == "eroare" and doarStareBuna(nume, text):
			vazute[nume] = semn
			continue
		if nume.startswith("enigma2-stive-") and not nume.endswith(NUME_STIVE_NUCLEU):
			text = stiveCurate(text)
		elif crash:
			text = curataExceptie(text)
		else:
			text = curata(text)
			if nume.startswith("hds-zap.log"):
				text = faraCanaleReusite(text)
		jurnale.append({"nume": nume[:120], "fel": fel, "scris": oraUtc(mtime), "text": text if crash else coada(text)})
		vazute[nume] = semn
		if cadere:
			caderi += 1
		elif rar:
			rare += 1
		elif de_motor:
			motor += 1
		elif de_hdmi:
			hdmi += 1
		elif de_inregistrare:
			inregistrare += 1
		else:
			obisnuite += 1
	# Names that no longer exist exit the state.
	for nume in list(vazute):
		if nume not in nume_fisiere:
			del vazute[nume]
	paznic = _randuriNoiPaznic(stare, cale_paznic or CALE_PAZNIC)
	if not jurnale and not paznic:
		return None
	stare["jurnale_azi"] = int(stare.get("jurnale_azi", 0)) + obisnuite
	stare["caderi_azi"] = int(stare.get("caderi_azi", 0)) + caderi
	stare["rare_azi"] = int(stare.get("rare_azi", 0)) + rare
	stare["motor_azi"] = int(stare.get("motor_azi", 0)) + motor
	stare["hdmi_azi"] = int(stare.get("hdmi_azi", 0)) + hdmi
	stare["inregistrare_azi"] = int(stare.get("inregistrare_azi", 0)) + inregistrare
	return {"jurnale": jurnale, "paznic": paznic}


def _citesteCadere(cale_fisier):
	"""From the beginning to the end of the native stack (enigma2stiva, after enigma2crashlog), without the lists of packages and
	sums that follow. LOT2212Q: it ended with enigma2crashlog, so no package ever had the native stack that felJurnal looks for."""
	try:
		parti = []
		bloc = False
		cdata = False
		with open(cale_fisier, encoding="utf-8", errors="replace") as f:
			for rand in f:
				if not bloc and rand.lstrip().startswith(("<image>", "<software>", "<checksums>")):
					break
				if "<enigma2crashlog>" in rand:
					bloc = True
				parti.append(rand)
				# In CDATA, tags are exception text, not XML structure.
				for semn in re.findall(r"<!\[CDATA\[|\]\]>", rand):
					cdata = semn == "<![CDATA["
				if bloc and not cdata and "</enigma2crashlog>" in rand:
					bloc = False
		return "".join(parti)
	except OSError:
		return None


def _citesteCoada(cale_fisier, maxim):
	try:
		marime = os.path.getsize(cale_fisier)
		with open(cale_fisier, "rb") as f:
			if marime > maxim:
				f.seek(marime - maxim)
			return f.read(maxim).decode("utf-8", "replace")
	except (OSError, IOError):
		return None


def _randuriNoiPaznic(stare, cale_paznic):
	"""New lines from the watchdog log (from the remembered size; a smaller file = rotated, from the beginning)."""
	try:
		marime = os.path.getsize(cale_paznic)
	except OSError:
		return []
	inainte = int(stare.get("paznic", 0) or 0)
	if marime < inainte:
		inainte = 0
	if marime == inainte:
		return []
	try:
		with open(cale_paznic, "rb") as f:
			start = max(inainte, marime - 256 * 1024)
			f.seek(start)
			text = f.read(marime - start).decode("utf-8", "replace")
	except (OSError, IOError):
		return []
	stare["paznic"] = marime
	randuri = [r for r in curata(text).splitlines() if r.strip()]
	return [r[:1000] for r in randuri[-PAZNIC_RANDURI:]]


def ultimulJurnalCadere(dosar_logs=None):
	"""(name, cleaned text) of the newest crash log, for attachment to a message; or None."""
	dosar_logs = dosar_logs or CALE_LOGS
	try:
		gasite = []
		for nume in os.listdir(dosar_logs):
			if nume.startswith("enigma2_crash_") and nume.endswith(".log"):
				c = os.path.join(dosar_logs, nume)
				if os.path.isfile(c) and not os.path.islink(c):
					gasite.append((os.path.getmtime(c), nume, c))
	except OSError:
		return None
	if not gasite:
		return None
	gasite.sort(reverse=True)
	_m, nume, c = gasite[0]
	text = _citesteCadere(c)
	if text is None:
		return None
	_fel, text = felJurnal(nume, text)
	return {"nume": nume[:120], "text": curataExceptie(text)}


# ------------------------------------------------------------------ type "channels"

def semnaturaLamedb(cale_lamedb=None):
	try:
		st = os.stat(cale_lamedb or CALE_LAMEDB)
		return [int(st.st_mtime), int(st.st_size)]
	except OSError:
		return None


_POL = {0: "h", 1: "v", 2: "l", 3: "r"}
_FEC = {0: "auto", 1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10",
	10: "6/7", 15: "none"}
_MOD = {0: "auto", 1: "qpsk", 2: "8psk", 3: "qam16", 4: "16apsk", 5: "32apsk"}
_RO = {0: "0.35", 1: "0.25", 2: "0.20", 3: "auto"}
_PIL = {0: "off", 1: "on", 2: "auto"}


def _intreg16(text):
	return int(text, 16)


def canaleDinLamedb(text):
	"""Satellite transponder list with services from lamedb (format 4): no cable/terrestrial, no PIDs, no
	CAIDs, no favorites. Position in tenths of a degree (east positive), frequency in MHz, rate in kS/s."""
	randuri = text.split("\n")
	n = len(randuri)
	i = 0
	tp = {}
	while i < n and randuri[i].strip() != "transponders":
		i += 1
	i += 1
	while i + 1 < n and randuri[i].strip() != "end":
		cheie = randuri[i].strip()
		date = randuri[i + 1].strip()
		i += 2
		while i < n and randuri[i].strip() not in ("/", "end"):
			i += 1
		if i < n and randuri[i].strip() == "/":
			i += 1
		if not date.startswith("s "):
			continue
		try:
			ns, tsid, onid = [_intreg16(x) for x in cheie.split(":")[:3]]
			c = [int(x) for x in date[2:].split(",")[0].split(":")]
		except ValueError:
			continue
		if len(c) < 6:
			continue
		pos = c[4]
		if pos > 1800:
			pos -= 3600
		v = {"pos": pos, "f": int(round(c[0] / 1000.0)), "sr": int(c[1] // 1000), "pol": _POL.get(c[2], "h"),
			"fec": _FEC.get(c[3], "auto"), "inv": c[5], "sys": "s2" if len(c) > 7 and c[7] == 1 else "s",
			"mod": _MOD.get(c[8], "auto") if len(c) > 8 else "qpsk", "ro": _RO.get(c[9], "0.35") if len(c) > 9 else "0.35",
			"pilot": _PIL.get(c[10], "auto") if len(c) > 10 else "auto", "servicii": []}
		tp[(ns, tsid, onid)] = v
	while i < n and randuri[i].strip() != "services":
		i += 1
	i += 1
	while i + 2 < n and randuri[i].strip() != "end":
		cheie = randuri[i].strip().split(":")
		nume = randuri[i + 1].strip()
		date = randuri[i + 2].strip()
		i += 3
		if len(cheie) < 5:
			continue
		try:
			sid, ns, tsid, onid, tip = [_intreg16(x) for x in cheie[:5]]
		except ValueError:
			continue
		t = tp.get((ns, tsid, onid))
		if t is None or len(t["servicii"]) >= 400:
			continue
		furnizor = ""
		for camp in date.split(","):
			if camp.startswith("p:"):
				furnizor = camp[2:]
				break
		t["servicii"].append({"sid": sid, "tsid": tsid, "onid": onid, "tip": tip,
			"nume": textNume(nume, 80), "furnizor": textNume(furnizor, 80)})
	lista = sorted(tp.values(), key=lambda x: (x["pos"], x["f"], x["pol"]))
	return lista[:4000]


def culegeCanale(stare, cale_lamedb=None, acum=None, cerut=False):
	"""Channel list at registration and after a scan (lamedb changed), at most once a week; requested by
	user ("Send now") whenever changed."""
	semn = semnaturaLamedb(cale_lamedb)
	if semn is None:
		return None
	acum = time.time() if acum is None else acum
	ultim = float((stare.get("ultim") or {}).get("canale", 0) or 0)
	if stare.get("canale_semn") == semn and ultim:
		return None
	if ultim and acum - ultim < SAPTAMANA_S and not cerut:
		return None
	try:
		with open(cale_lamedb or CALE_LAMEDB, "rb") as f:
			text = text_lista(f.read(16 * 1024 * 1024))
	except (OSError, IOError):
		return None
	stare["canale_semn"] = semn
	return {"transpondere": canaleDinLamedb(text)}


# ------------------------------------------------------------------ type "system"

def _meminfo(radacina=""):
	rez = {}
	for rand in (_citesteText(_cale(radacina, "/proc/meminfo"), 8192) or "").splitlines():
		cheie, _s, rest = rand.partition(":")
		p = rest.split()
		if p and p[0].isdigit():
			rez[cheie.strip()] = int(p[0])
	return rez


def _nuclee(radacina=""):
	text = _citesteText(_cale(radacina, "/proc/cpuinfo"), 32768) or ""
	n = len(re.findall(r"(?m)^processor\s*:", text))
	return n or 1


def _rssInterfata(radacina="", pid=None):
	cale_status = "/proc/%d/status" % pid if pid is not None else "/proc/self/status"
	for rand in (_citesteText(_cale(radacina, cale_status), 8192) or "").splitlines():
		if rand.startswith("VmRSS:"):
			p = rand.split()
			if len(p) > 1 and p[1].isdigit():
				return int(p[1])
	return None


def _incarcare(radacina=""):
	text = _citesteText(_cale(radacina, "/proc/loadavg"), 256) or ""
	try:
		return float(text.split()[0])
	except (IndexError, ValueError):
		return None


def _sus(radacina=""):
	text = _citesteText(_cale(radacina, "/proc/uptime"), 256) or ""
	try:
		return float(text.split()[0])
	except (IndexError, ValueError):
		return None


# Processor busy with true (0.7.7). Average load (/proc/loadavg) also counts threads sleeping in D state: on HiSilicon
# boards (SF8008, Viper) driver threads keep load ~12-13 with processor ~85% free, so incarcare_medie comes out ~300% without
# anything being busy. ocupat_medie / ocupat_max: used percentage of all cores from the /proc/stat difference compared to
# the reading from the previous tick (window ~TIC_S, without any wait on the enigma2 thread).
def _statProcesor(radacina=""):
	"""First "cpu" row from /proc/stat: (total, free) in ticks, first 8 fields, free = idle + iowait (like
	HdsProcesor.parseStat); None if missing."""
	text = _citesteText(_cale(radacina, "/proc/stat"), 1024) or ""
	for rand in text.splitlines():
		if rand.startswith("cpu "):
			try:
				valori = [int(x) for x in rand.split()[1:9]]
			except ValueError:
				return None
			if len(valori) < 5:
				return None
			return sum(valori), valori[3] + valori[4]
	return None


def procentOcupat(inainte, acum):
	"""CPU usage percentage (all cores, one decimal) between two _statProcessor readings; None if
	no difference (first reading, counter reset)."""
	if inainte is None or acum is None or acum[0] <= inainte[0]:
		return None
	total = acum[0] - inainte[0]
	liber = min(total, max(0, acum[1] - inainte[1]))
	return round(100.0 * (total - liber) / total, 1)


def memorieVideo(radacina=""):
	"""Numeric MMZ occupancy only, without physical addresses or allocation names."""
	limita = 65536
	t = _citesteText(_cale(radacina, "/proc/media-mem"), limita + 1)
	if not t:
		return {}
	zone, blocuri = [], []
	intreg = len(t) <= limita
	for rand in t[:limita].splitlines():
		fel = "ZONE" if re.match(r"^\s*\+?-*ZONE\s*:", rand) else "MMB" if re.match(r"^\s*\+?-*MMB\s*:", rand) else ""
		if not fel:
			continue
		m = re.search(r"\bnBYTES\s*=\s*([0-9]{1,10})\s*KB\b", rand)
		if not m:
			intreg = False
			continue
		(zone if fel == "ZONE" else blocuri).append(int(m.group(1)))
	if not zone:
		return {"citit": False}
	total, folosit = sum(zone), sum(blocuri)
	intreg = intreg and folosit <= total
	return {"citit": True, "intreg": bool(intreg), "zone": len(zone), "blocuri": len(blocuri),
		"rezervata_kb": total, "folosita_kb": folosit if intreg else None}


class Esantioane(object):
	"""Daily samples (in memory, at ESANTION_S): available memory, load, processor busy, temperature,
	interface memory. After submission they start over."""

	def __init__(self):
		self.memorie = []
		self.incarcare = []
		self.ocupat = []
		self.temperatura = []
		self.rss_max = None
		self.video_max_kb = None

	def adauga(self, memorie_kb=None, incarcare=None, temperatura=None, rss_kb=None, ocupat=None):
		if memorie_kb is not None:
			self.memorie.append(int(memorie_kb))
		if incarcare is not None:
			self.incarcare.append(float(incarcare))
		if temperatura is not None:
			self.temperatura.append(float(temperatura))
		if rss_kb is not None:
			self.rss_max = max(self.rss_max or 0, int(rss_kb))
		if ocupat is not None:
			self.ocupat.append(float(ocupat))
		for lista in (self.memorie, self.incarcare, self.ocupat, self.temperatura):
			del lista[:-200]

	def citeste(self, radacina="", stat_inainte=None, pid=None):
		"""A sample. stat_inainte: reading _statProcessor from the previous tick (processor busy from then until now;
		None = no processor in this sample). -> current _statProcessor reading."""
		m = _meminfo(radacina)
		v = memorieVideo(radacina)
		if v.get("folosita_kb") is not None:
			self.video_max_kb = max(self.video_max_kb or 0, v["folosita_kb"])
		t = None
		try:
			from Components import HdsProcesor
			t = HdsProcesor.citesteTemperatura()[0]
		except Exception:
			t = None
		stat = _statProcesor(radacina)
		self.adauga(m.get("MemAvailable"), _incarcare(radacina), t, _rssInterfata(radacina, pid),
			procentOcupat(stat_inainte, stat))
		return stat

	def gol(self):
		return not (self.memorie or self.incarcare or self.ocupat or self.temperatura)


SONDAJ_TIMP_S = 5.0
SONDAJ_OPRIRE_S = 1.0
SONDAJ_PYTHON = "/usr/bin/python3"  # enigma2 is not a Python interpreter
_SONDAJ_COD = """import json, os, sys, time
try:
    os.nice(max(0, 19 - os.nice(0)))
except (AttributeError, OSError):
    pass
sys.path.insert(0, sys.argv[1])
from Components import HdsBetaTester as B
es = B.Esantioane()
stat = es.citeste(pid=int(sys.argv[2])) if sys.argv[3] == '1' else B._statProcesor()
print(json.dumps(dict(es=vars(es), stat=stat, la=time.monotonic())))
"""


def _sondeazaSistem(cerere):
	"""Worker only: finite waits, including after child process termination.

	A driver read in D state can survive SIGKILL. We keep the process in the request
	until reap, without another child and without indefinite wait.
	"""
	import subprocess
	proces = None
	try:
		if cerere.get('anulata'):
			return
		if not cerere['complet']:
			# CPU1412A: between complete samples (ESANTION_S) only /proc/stat is taken, which does not go through
			# any driver (cannot stay in D): read here, on the worker, instead of a new python3 every TIC_S
			# (~0,9 s CPU on Zgemma H8.2H every minute, 9 times from 10).
			cerere['date'] = dict(es=vars(Esantioane()), stat=_statProcesor(), la=time.monotonic())
			return
		proces = subprocess.Popen([SONDAJ_PYTHON, '-c', _SONDAJ_COD,
			os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
			str(os.getpid()), '1' if cerere['complet'] else '0'],
			stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
		cerere['proces'] = proces
		if cerere.get('anulata'):
			try:
				proces.kill()
			except OSError:
				pass
		try:
			date, _err = proces.communicate(timeout=SONDAJ_TIMP_S)
		except subprocess.TimeoutExpired:
			cerere['eroare'] = 'termen depasit'
			try:
				proces.kill()
			except OSError:
				pass
			try:
				proces.communicate(timeout=SONDAJ_OPRIRE_S)
			except subprocess.TimeoutExpired:
				pass
			return
		if proces.returncode == 0:
			cerere['date'] = json.loads(date)
		else:
			cerere['eroare'] = 'cod %s' % proces.returncode
	except Exception as eroare:
		cerere['eroare'] = type(eroare).__name__
	finally:
		cerere['gata'] = True


class _SondajSistem:
	"""A slot; eTimer publishes only the result of the current generation and registration."""
	def __init__(self):
		self.cerere = None
		self.ceas = None
		self.generatie = 0

	def anuleaza(self):
		self.generatie += 1
		if self.ceas is not None:
			self.ceas.stop()
		cerere = self.cerere
		if cerere is not None:
			cerere['anulata'] = True
			proces = cerere.get('proces')
			if proces is not None and proces.poll() is None:
				try:
					proces.kill()
				except OSError:
					pass
		# We do not forget the slot of an old reading: not even start() can duplicate it.

	def cere(self, acum, identificator):
		self.preia()
		if self.cerere is not None:
			return False
		if self.ceas is None:
			try:
				from enigma import eTimer
			except ImportError:  # tools without GUI loop
				return False
			self.ceas = eTimer()
			self.ceas.callback.append(self.preia)
		ultim = _starea['ultim_esantion']
		cerere = dict(gata=False, generatie=self.generatie, profil=_GENERATIE,
			identificator=identificator, complet=ultim is None or acum - ultim >= ESANTION_S)
		self.cerere = cerere
		try:
			_thread.start_new_thread(_sondeazaSistem, (cerere,))
		except Exception as eroare:
			cerere.update(gata=True, eroare=type(eroare).__name__)
		self.ceas.start(100, False)
		return True

	def preia(self):
		cerere = self.cerere
		if cerere is None or not cerere['gata']:
			return
		if self.ceas is not None:
			self.ceas.stop()
		# poll is non-blocking. A child left in D occupies the same slot.
		proces = cerere.get('proces')
		if proces is None or proces.poll() is not None:
			self.cerere = None
		if cerere.get('preluata'):
			return
		cerere['preluata'] = True
		b = initConfig()
		if (cerere['generatie'] != self.generatie or cerere['profil'] != _GENERATIE
				or not b.activ.value or b.id.value != cerere['identificator']):
			return
		if cerere.get('eroare'):
			_jurnal('sondaj sistem: %s' % cerere['eroare'])
			return
		date = cerere.get('date') or {}
		stat, acum = date.get('stat'), date.get('la')
		if not isinstance(acum, (int, float)):
			return
		inainte = _starea.get('stat_procesor')
		if inainte is not None and not (0 < acum - inainte[0] <= FEREASTRA_PROCESOR_S):
			inainte = None
		if cerere['complet']:
			es, nou = _starea['es'], date.get('es') or {}
			def primul(nume):
				lista = nou.get(nume) or []
				return lista[0] if lista else None
			es.adauga(primul('memorie'), primul('incarcare'), primul('temperatura'), nou.get('rss_max'),
				procentOcupat(inainte[1] if inainte else None, stat))
			video = nou.get('video_max_kb')
			if video is not None:
				es.video_max_kb = max(es.video_max_kb or 0, video)
			_starea['ultim_esantion'] = acum
		_starea['stat_procesor'] = (acum, stat)


_sondajSistem = _SondajSistem()


def _medie(lista, zecimale=1):
	return round(sum(lista) / float(len(lista)), zecimale) if lista else None


def dateSistem(es, pornire_s=None, reporniri=None, radacina=""):
	m = _meminfo(radacina)
	nuclee = _nuclee(radacina)
	sus = _sus(radacina)
	incarcari = [round(100.0 * x / nuclee, 1) for x in es.incarcare]
	return {
		"memorie": {"total_kb": m.get("MemTotal"), "disponibila_kb": m.get("MemAvailable"),
			"minima_kb": min(es.memorie) if es.memorie else None,
			"medie_kb": int(_medie(es.memorie, 0)) if es.memorie else None, "interfata_max_kb": es.rss_max,
			"video": dict(memorieVideo(radacina), maxima_esantionata_kb=getattr(es, "video_max_kb", None))},
		"procesor": {"incarcare_medie": _medie(incarcari), "incarcare_max": max(incarcari) if incarcari else None,
			"nuclee": nuclee, "ocupat_medie": _medie(es.ocupat), "ocupat_max": max(es.ocupat) if es.ocupat else None},
		"temperatura": {"medie": _medie(es.temperatura), "max": max(es.temperatura) if es.temperatura else None},
		"pornire_s": None if pornire_s is None else int(pornire_s),
		"reporniri": reporniri,
		"sus_ore": None if sus is None else round(sus / 3600.0, 1),
	}


# ------------------------------------------------------------------ type "receiver"

def _txt(text, maxim=80):
	return textNume((text or "").replace("\x00", " "), maxim)


def _citesteMic(cale_fisier):
	t = _citesteText(cale_fisier, 4096)
	return None if t is None else t.strip()


def _idHex(text):
	text = (text or "").strip().lower()
	if text.startswith("0x"):
		text = text[2:]
	return text[-4:].rjust(4, "0") if re.match(r"\A[0-9a-f]{1,8}\Z", text) else ""


def _dispozitiv(cale_dispozitiv):
	"""(bus, id vvvv:pppp, name, driver) for a network card device (following the link in /sys)."""
	real = os.path.realpath(cale_dispozitiv).replace(os.sep, "/")
	driver = ""
	try:
		driver = os.path.basename(os.path.realpath(os.path.join(cale_dispozitiv, "driver")))
		if not os.path.exists(os.path.join(cale_dispozitiv, "driver")):
			driver = ""
	except OSError:
		driver = ""
	if "/usb" in real:
		d = real
		for _i in range(4):
			v = _citesteMic(os.path.join(d, "idVendor"))
			if v:
				p = _citesteMic(os.path.join(d, "idProduct")) or ""
				return "usb", "%s:%s" % (_idHex(v), _idHex(p)), _txt(_citesteMic(os.path.join(d, "product"))), driver
			d = os.path.dirname(d)
		return "usb", "", "", driver
	if "/mmc" in real:
		v = _citesteMic(os.path.join(cale_dispozitiv, "vendor"))
		p = _citesteMic(os.path.join(cale_dispozitiv, "device"))
		return "sdio", ("%s:%s" % (_idHex(v), _idHex(p))) if v and p else "", "", driver
	if "/pci" in real:
		v = _citesteMic(os.path.join(cale_dispozitiv, "vendor"))
		p = _citesteMic(os.path.join(cale_dispozitiv, "device"))
		return "pci", ("%s:%s" % (_idHex(v), _idHex(p))) if v and p else "", "", driver
	return "platforma", "", "", driver


def _retea(radacina=""):
	rez = []
	baza = _cale(radacina, "/sys/class/net")
	try:
		nume_placi = sorted(os.listdir(baza))
	except OSError:
		nume_placi = []
	for nume in nume_placi:
		if nume == "lo":
			continue
		dispozitiv = os.path.join(baza, nume, "device")
		if not os.path.exists(dispozitiv):
			continue
		fel = "wifi" if (os.path.isdir(os.path.join(baza, nume, "wireless")) or
			os.path.exists(os.path.join(baza, nume, "phy80211"))) else "eth"
		magistrala, ident, produs, driver = _dispozitiv(dispozitiv)
		rez.append({"fel": fel, "magistrala": magistrala, "id": ident, "nume": produs, "driver": _txt(driver, 40)})
	baza = _cale(radacina, "/sys/class/bluetooth")
	try:
		nume_bt = sorted(os.listdir(baza))
	except OSError:
		nume_bt = []
	for nume in nume_bt:
		dispozitiv = os.path.join(baza, nume, "device")
		if ":" in nume or not os.path.exists(dispozitiv):
			continue
		magistrala, ident, produs, driver = _dispozitiv(dispozitiv)
		rez.append({"fel": "bt", "magistrala": magistrala, "id": ident, "nume": produs, "driver": _txt(driver, 40)})
	return rez[:32]


_CLASE_USB = {"08": "stocare", "e0": "bt"}


def _usb(radacina=""):
	rez = []
	baza = _cale(radacina, "/sys/bus/usb/devices")
	try:
		nume_disp = sorted(os.listdir(baza))
	except OSError:
		nume_disp = []
	for nume in nume_disp:
		if nume.startswith("usb") or ":" in nume:
			continue
		d = os.path.join(baza, nume)
		v = _citesteMic(os.path.join(d, "idVendor"))
		if not v:
			continue
		if (_citesteMic(os.path.join(d, "bDeviceClass")) or "") == "09":
			continue
		clasa = "altul"
		try:
			interfete = sorted(x for x in os.listdir(d) if x.startswith(nume + ":"))
		except OSError:
			interfete = []
		for intf in interfete:
			ci = (_citesteMic(os.path.join(d, intf, "bInterfaceClass")) or "").lower()
			pr = (_citesteMic(os.path.join(d, intf, "bInterfaceProtocol")) or "").lower()
			if os.path.isdir(os.path.join(d, intf, "net")):
				clasa = "wifi"
				break
			if ci == "03":
				clasa = "tastatura" if pr == "01" else ("mouse" if pr == "02" else "altul")
				break
			if ci in _CLASE_USB:
				clasa = _CLASE_USB[ci]
				break
		produs = _txt(_citesteMic(os.path.join(d, "product")))
		if clasa == "altul" and "dvb" in produs.lower():
			clasa = "tuner"
		rez.append({"clasa": clasa, "id": "%s:%s" % (_idHex(v), _idHex(_citesteMic(os.path.join(d, "idProduct")))),
			"nume": produs})
	return rez[:32]


def _tunere(radacina=""):
	rez = []
	slot = None
	text = _citesteText(_cale(radacina, "/proc/bus/nim_sockets"), 16384) or ""
	if not radacina:
		from Components.HdsTunerePC import nimSocketsSauPC
		text = nimSocketsSauPC(text)
	for rand in text.splitlines():
		rand = rand.strip()
		m = re.match(r"NIM Socket (\d+):", rand)
		if m:
			slot = {"slot": int(m.group(1)), "fel": "", "nume": "", "moduri": []}
			rez.append(slot)
		elif slot is not None and rand.startswith("Type:"):
			slot["fel"] = _txt(rand[5:], 40)
		elif slot is not None and rand.startswith("Name:"):
			slot["nume"] = _txt(rand[5:], 80)
		elif slot is not None and re.match(r"Mode \d+:", rand) and len(slot["moduri"]) < 8:
			# multi-standard tuners (e.g., DVB-T2/C): each mode, as reported by the driver
			slot["moduri"].append(_txt(rand.split(":", 1)[1], 40))
	for slot in rez:
		if not slot["moduri"]:
			del slot["moduri"]
	return rez[:16]


def _partitii(radacina=""):
	"""(emmc_kib, internal disk partitions) from /proc/partitions."""
	from Tools.BlockDevices import internalMmcDisk
	disc = internalMmcDisk(radacina)
	emmc = None
	lista = []
	for rand in (_citesteText(_cale(radacina, "/proc/partitions"), 16384) or "").splitlines():
		p = rand.split()
		if len(p) != 4 or not p[2].isdigit():
			continue
		nume = p[3]
		if disc and nume == disc:
			emmc = int(p[2])
		elif (disc and re.fullmatch(re.escape(disc) + r"p\d+", nume)) or re.match(r"\Amtdblock\d+\Z", nume):
			lista.append({"nume": nume, "kib": int(p[2])})
	return emmc, lista[:40]


def _nand(radacina=""):
	total = 0
	for rand in (_citesteText(_cale(radacina, "/proc/mtd"), 16384) or "").splitlines()[1:]:
		p = rand.split()
		if len(p) >= 2:
			try:
				total += int(p[1], 16)
			except ValueError:
				pass
	return total // 1024


def _procesor(radacina=""):
	text = _citesteText(_cale(radacina, "/proc/cpuinfo"), 32768) or ""
	for cheie in ("model name", "Hardware", "system type", "cpu model", "Processor"):
		m = re.search(r"(?mi)^" + re.escape(cheie) + r"\s*:\s*(.+)$", text)
		if m:
			return _txt(m.group(1))
	return ""


def _hdmi(radacina=""):
	moduri = (_citesteMic(_cale(radacina, "/proc/stb/video/videomode_choices")) or "").split()
	hdr = (_citesteMic(_cale(radacina, "/proc/stb/video/hdmi_hdrtype_choices")) or "").split()
	cec = any(os.path.exists(_cale(radacina, c)) for c in ("/dev/hdmi_cec", "/dev/cec0", "/dev/misc/hdmi_cec0"))
	if not cec:
		cec = os.path.exists(_cale(radacina, "/dev/cec")) and os.path.isdir(_cale(radacina, "/sys/class/cec"))
	return {"moduri": [_txt(x, 20) for x in moduri[:32]], "hdr": [_txt(x, 20) for x in hdr[:16]], "cec": cec}


def _afisaj(radacina=""):
	try:
		nume = sorted(os.listdir(_cale(radacina, "/dev/dbox")))
	except OSError:
		return ""
	return _txt(",".join(x for x in nume if x.startswith(("oled", "lcd", "vfd", "fp"))), 80)


def _drivere(radacina=""):
	rez = []
	baza = _cale(radacina, "/var/lib/opkg/info")
	try:
		nume = sorted(x for x in os.listdir(baza) if x.endswith(".control"))
	except OSError:
		nume = []
	for n in nume:
		pachet = n[:-len(".control")]
		if not re.search(r"-dvb-modules-|-libs-|-platform-util-|-hihalt|-showiframe|-dvb-", pachet):
			continue
		text = _citesteText(os.path.join(baza, n), 8192) or ""
		m = re.search(r"(?m)^Version:\s*(\S+)", text)
		rez.append({"pachet": _txt(pachet, 80), "versiune": _txt(m.group(1) if m else "", 80)})
		if len(rez) >= 32:
			break
	return rez


def pacheteNeconfigurate(radacina=""):
	"""Package names left "unpacked" / "half-configured" / "half-installed" in opkg state (a foreign extension
	breaking an update), excluding those about conditional access."""
	text = _citesteText(_cale(radacina, "/var/lib/opkg/status"), 4 * 1024 * 1024) or ""
	rez = []
	for bloc in re.split(r"\n\s*\n", text.replace("\r", "")):
		m = re.search(r"(?m)^Package:\s*(\S+)", bloc)
		s = re.search(r"(?m)^Status:\s*(.+)$", bloc)
		if not m or not s:
			continue
		if re.search(r"\b(?:unpacked|half-configured|half-installed)\b", s.group(1)) and not esteDeAcces(m.group(1)):
			rez.append(_txt(m.group(1), 80))
		if len(rez) >= 32:
			break
	return rez


# TODO 1389 (Eduard 30.10.2026 11:40): "let's see as a betatester both the installed modules and what works and what
# doesn't". The list of installed access modules leaves in the "receiver" type only with accepted NOTA_MODULE note (2
# note said "list of installed packages does not leave"). For each module: type and script suffix, package, version, feed
# from which the same version can be taken, if it is selected and if it is running. No configuration files, keys,
# servers or readers: only what opkg writes and what is seen in /proc (HdsModuleAcces.read). Format: a list of
# "type.suffix|package|version|feed|selected|started" strings (selected, started = 1 or 0), because the server keeps
# only simple value lists unchanged (Packages::campuriNoi; an object list would be silently lost). Module names are given
# by the receiver at runtime; none is written here.
NOTA_MODULE = 3
MODULE_MAX = 32
LISTA_FEED_MAX = 16 * 1024 * 1024
_NUME_FEED = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._+-]{0,47}\Z")


def _campModul(text, maxim=60):
	return _txt(text, maxim).replace("|", "/")


def _versiunePachet(sistem, info_dir, pachet):
	try:
		text = sistem.citeste(info_dir.rstrip("/") + "/" + pachet + ".control", 8192)
	except (OSError, IOError):
		return ""
	m = re.search(r"(?m)^Version:\s*(\S+)", text or "")
	return m.group(1) if m else ""


def _feedPachete(sistem, conf, cautate):
	"""{package: feed name} for `cautate` packages = {package: version}: first feed (in the order from opkg
	configuration) whose downloaded list has the package with the same version. A strange feed name becomes "other"."""
	rez = {}
	for nume in conf.nume_surse():
		if len(rez) >= len(cautate):
			break
		try:
			text = sistem.citeste(conf.lists_dir.rstrip("/") + "/" + nume, LISTA_FEED_MAX)
		except (OSError, IOError):
			continue
		for pachet, versiune in cautate.items():
			if pachet in rez or not versiune:
				continue
			poz = text.find("Package: %s\n" % pachet)
			while poz >= 0:
				if poz == 0 or text[poz - 1] == "\n":
					sfarsit = text.find("\n\n", poz)
					strofa = text[poz:sfarsit if sfarsit >= 0 else len(text)]
					if re.search(r"(?m)^Version:\s*%s\s*$" % re.escape(versiune), strofa):
						rez[pachet] = nume if _NUME_FEED.match(nume) else "alt"
						break
				poz = text.find("Package: %s\n" % pachet, poz + 1)
	return rez


def moduleAcces(radacina="", sistem=None):
	"""List of installed access modules (TODO 1389), as strings "type.suffix|package|version|feed|selected|running"; at
	most MODULE_MAX. First module scripts (with their package, if any), then module packages without scripts. Do
	not throw: on any error, empty list."""
	try:
		try:
			from Components import HdsInterfeteCam as C, HdsModuleAcces as M
			from Components.HdsPachete import Configurare, citeste_configurarea
		except ImportError:
			import HdsInterfeteCam as C
			import HdsModuleAcces as M
			from HdsPachete import Configurare, citeste_configurarea
		if sistem is None:
			sistem = M.SistemAcces(radacina=radacina or "/")
		try:
			conf = citeste_configurarea(sistem.radacina)
		except Exception:
			conf = Configurare()
		feluri_ = M.feluri(sistem)
		opkg = C.citeste_opkg(sistem, set(), feluri_)
		pachetScript = {}
		for pachet, scripturi in opkg.scripturi.items():
			for s in scripturi:
				pachetScript.setdefault(s, pachet)
		randuri = []
		folosite = set()
		for fel in feluri_:
			st = M.citeste(sistem, fel)
			for e in st.emulatoare:
				pachet = pachetScript.get(e.script, "")
				folosite.add(pachet)
				randuri.append([e.script, pachet, e.ales, bool(e.pids)])
		for pachet in sorted(opkg.pachete_cam):
			if pachet not in folosite:
				randuri.append(["", pachet, False, False])
		randuri = randuri[:MODULE_MAX]
		versiuni = dict((p, _versiunePachet(sistem, conf.info_dir, p)) for _s, p, _a, _r in randuri if p)
		feeduri = _feedPachete(sistem, conf, versiuni) if versiuni else {}
		return ["|".join((_campModul(script, 70), _campModul(pachet, 80), _campModul(versiuni.get(pachet, "")),
			_campModul(feeduri.get(pachet, ""), 48), "1" if ales else "0", "1" if ruleaza else "0"))
			for script, pachet, ales, ruleaza in randuri]
	except Exception as e:
		_jurnal("lista modulelor: %s" % e)
		return []


def dateReceptor(model="", paza=None, radacina="", cu_module=False):
	"""Receiver data ("receiver" type): no serials, no MAC, no network name, no IP. `cu_module`: and the access
	module list (only with accepted NOTA_MODULE note)."""
	paza = paza or {}
	emmc, partitii = _partitii(radacina)
	dt = ""
	try:
		with open(_cale(radacina, "/proc/device-tree/compatible"), "rb") as f:
			dt = _txt(",".join(x.decode("ascii", "replace") for x in f.read(512).split(b"\0") if x))
	except (OSError, IOError):
		dt = ""
	# board version provided by driver (on SF8008 "1.2V-20240104103144" for the 2024 board): first row only, no serial.
	versiune_placa = _txt((_citesteMic(_cale(radacina, "/proc/stb/info/version")) or "").strip().split("\n")[0], 60)
	d = {
		"placa": {"machinebuild": model, "cip": paza.get("cip", ""), "boxtype": paza.get("boxtype", ""), "dt": dt,
			"procesor": _procesor(radacina), "nuclee": _nuclee(radacina), "versiune_placa": versiune_placa},
		"memorie": {"ram_kb": _meminfo(radacina).get("MemTotal"), "emmc_kib": emmc, "nand_kib": _nand(radacina),
			"partitii": partitii},
		"tunere": _tunere(radacina),
		"retea": _retea(radacina),
		"hdmi": _hdmi(radacina),
		"afisaj": _afisaj(radacina),
		"telecomanda": _txt(_citesteMic(_cale(radacina, "/proc/stb/ir/rc/type")) or "", 40),
		"drivere": _drivere(radacina),
		"usb": _usb(radacina),
		"pachete_neconfigurate": pacheteNeconfigurate(radacina),
	}
	if cu_module:
		d["module"] = moduleAcces(radacina)
	return d


def sumaDate(date):
	return hashlib.sha256(json.dumps(date, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ type "probes"

def culegeProbe(stare, cale_probe=None):
	"""Result of the last test run, only when changed (file checksum)."""
	cale_probe = cale_probe or CALE_PROBE
	try:
		if os.path.islink(cale_probe) or os.path.getsize(cale_probe) > PROBE_MAX:
			return None
		with open(cale_probe, "rb") as f:
			octeti = f.read(PROBE_MAX + 1)
	except (OSError, IOError):
		return None
	suma = hashlib.sha256(octeti).hexdigest()
	if suma == stare.get("probe_suma"):
		return None
	try:
		obiect = json.loads(octeti.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None
	if not isinstance(obiect, dict):
		return None
	stare["probe_suma"] = suma
	return {"probe": obiect}


def trimiteProbe(rezultate, b=None):
	"""From the test module ("Send results"): `probe` package in queue, only for a registered tester, with the type
	checked. -> (success, message)"""
	b = _b(b)
	if not inscris(b):
		return False, _t("Nu ești înscris în programul de beta testeri.")
	if not b.probe.value:
		return False, _t("Felul „Rezultatele probelor” e debifat în „Datele pe care le trimit”.")
	if not isinstance(rezultate, dict):
		return False, _t("Rezultatele probelor nu au forma bună.")
	model, paza = _modelTinut()
	inst = instantaneu(b, contor(), model, paza, versiuneImagine(), limba())
	corp = antet(inst, "probe")
	corp["date"] = {"probe": rezultate}
	if len(json.dumps(rezultate, ensure_ascii=False).encode("utf-8")) > PROBE_MAX or \
			not puneInCoada("date", "probe", corp):
		return False, _t("Rezultatele probelor sunt prea mari.")
	_ceruteAcum["trimite"] = True
	return True, _t("Rezultatele probelor au intrat în coadă și pleacă îndată ce receptorul are internet.")


# ------------------------------------------------------------------ packet model and header

def modelSiPaza(radacina=None):
	"""(model, guard) from model guard: model only with "suitable" verdict (machinebuild from rules)."""
	try:
		from Components import HdsPazaModel as P
	except ImportError:
		try:
			import HdsPazaModel as P
		except ImportError:
			return "", {"stare": "", "treapta": 0, "cip": "", "boxtype": "", "emmc_gb": None}
	try:
		v = P.verdict(radacina)
	except Exception as e:
		_jurnal("paza modelului: %s" % e)
		return "", {"stare": "", "treapta": 0, "cip": "", "boxtype": "", "emmc_gb": None}
	a = v.get("amprenta_verdict") or v.get("amprenta") or {}
	try:
		emmc_gb = int(round(int(a.get("emmc_kib") or 0) / 1048576.0)) or None
	except (TypeError, ValueError):
		emmc_gb = None
	# WIN1112E: serverul testerilor cere pentru stare numai litere mici si _ (cel mult 20); pe Windows verdictul era „nu-se-aplica”
	# (cu liniute) si orice acord sau jurnal primea 400 „forma”
	stare = re.sub(r"[^a-z_]", "_", str(v.get("stare", "") or "").lower())[:20]
	paza = {"stare": stare, "treapta": int(v.get("treapta") or 0), "cip": a.get("cip", "") or "",
		"boxtype": a.get("boxtype", "") or "", "emmc_gb": emmc_gb}
	model = ""
	if v.get("stare") == "potrivit" and v.get("reguli"):
		model = (v["reguli"].get("machinebuild") or "").strip()
		if not re.match(r"\A[a-z0-9_]{1,40}\Z", model):
			model = ""
		else:
			_starea["nume_model"] = textNume(v["reguli"].get("model") or "", 60)
	return model, paza


def versiuneImagine(radacina=None):
	try:
		from Components import HdsPazaModel as P
		v = P.versiuneAcum(radacina)
		if not v and radacina is None and os.name == "nt":
			# HD Satelit Windows has no /etc/image-version: until 0.8.2.1 every remote help session and report of it came with an unknown version
			from Components import HdsWindowsInfo
			v = HdsWindowsInfo.metadata().get("version")
		if radacina is None:
			from Components.HdsResursePC import versiunePC
			v = versiunePC() or v
		return str(v or "")[:40]
	except Exception:
		return ""


def antet(instantaneu, fel=None):
	"""Common fields of `date` packages: {v, id, note, type, model, guard, version, language, hours, collected}."""
	a = {"v": PROTOCOL, "id": instantaneu["id"], "nota": instantaneu["nota"], "model": instantaneu["model"],
		"paza": instantaneu["paza"], "versiune": instantaneu["versiune"], "limba": instantaneu["limba"],
		"ore": instantaneu["ore"], "cules": oraUtc()}
	if fel:
		a["fel"] = fel
	return a


def corpAcord(instantaneu):
	return {"v": PROTOCOL, "id": instantaneu["id"], "nota": instantaneu["nota"], "acord": instantaneu["acord"] or None,
		"feluri": dict(instantaneu["bife"]), "model": instantaneu["model"], "paza": instantaneu["paza"],
		"versiune": instantaneu["versiune"], "limba": instantaneu["limba"], "ore": instantaneu["ore"],
		"nume": instantaneu["nume"], "email": instantaneu["email"]}


def instantaneu(b, contor, model="", paza=None, versiune="", limba=""):
	"""What the worker thread needs from settings, read on the enigma2 thread."""
	return {"id": b.id.value, "nota": int(b.nota.value), "acord": b.acord.value, "bife": bife(b),
		"nume": b.nume.value, "email": b.email.value, "model": model, "paza": paza or {}, "versiune": versiune,
		"limba": limba, "ore": contor.ore(), "server": adresaServer(b), "inscris": inscris(b)}


# ------------------------------------------------------------------ queue, "What I sent", "What I am sending now"

_LACAT = threading.RLock()
_RETEA = threading.RLock()
_GENERATIE = 0
_STERGERE = None
_STERGERE_DOSAR = None
_NOTA_LOCALA = 0
_REVIZIE_ACORD = 0
_ACORD_TRIMIS = {}
# Immutable display snapshot, replaced under the disk lock but read without it.
_ULTIMA_TRIMITERE = (None, None, None)


def cerereActuala(cerere):
	"""A result from before deletion cannot restore data, not even after re-registration with the same id."""
	return (getattr(cerere, "generatie", _GENERATIE) == _GENERATIE and
		getattr(cerere, "revizie", _REVIZIE_ACORD) == _REVIZIE_ACORD)


def _semnaturaAcord(corp):
	"""Only consent fields, so viewing a profile never renews an unchanged consent."""
	return sumaDate({k: corp.get(k) for k in ("id", "nota", "acord", "feluri", "nume", "email")})


def dosarCoada():
	return cale("coada")


def citesteStare():
	with _LACAT:
		generatie = _GENERATIE
		stare = citesteJson(cale("stare.json"), {}) or {}
		if not isinstance(stare, dict):
			stare = {}
		_tineUltimaTrimitere(stare, generatie)
		return stare


def _tineUltimaTrimitere(stare, generatie):
	"""Publish only a scalar, never the mutable state dictionary or config objects."""
	global _ULTIMA_TRIMITERE
	secunde = stare.get("ultima_trimitere")
	if not isinstance(secunde, (int, float)):
		secunde = None
	elif secunde:
		try:
			time.localtime(secunde)
		except (ValueError, OverflowError, OSError):
			secunde = None
	if cerereActuala(threading.current_thread()):
		_ULTIMA_TRIMITERE = (DOSAR, generatie, secunde)


def scrieStare(stare):
	with _LACAT:
		if not cerereActuala(threading.current_thread()):
			return
		generatie = _GENERATIE
		try:
			scrieJson(cale("stare.json"), stare)
			_tineUltimaTrimitere(stare, generatie)
		except (OSError, IOError) as e:
			_jurnal("starea: %s" % e)


def schimbaStare(functie):
	"""Reads state, changes it with `functie(stare)` and writes it, all under lock (two threads can change it)."""
	with _LACAT:
		stare = citesteStare()
		functie(stare)
		scrieStare(stare)
		return stare


def comprima(corp):
	brut = json.dumps(corp, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
	b = io.BytesIO()
	with gzip.GzipFile(fileobj=b, mode="wb", mtime=0) as g:
		g.write(brut)
	return brut, b.getvalue()


def _fisiereCoada(strict=False):
	try:
		return sorted(x for x in os.listdir(dosarCoada()) if _pachetPropriu(x))
	except FileNotFoundError:
		return []
	except OSError:
		if strict:
			raise
		return []


def _pachetPropriu(nume):
	"""Ignore unrelated files, including archives left by a person in this folder."""
	return re.fullmatch(r"[0-9]{13}(?:[0-9a-f]{16})?-(?:acord-acord|iesire-iesire|sterge-sterge|mesaj-mesaj|"
		r"date-(?:jurnale|canale|sistem|utilizare|receptor|probe))\.gz", nume) is not None


def puneInCoada(ruta, fel, corp, limita=PACHET_MAX, marcaj=None):
	"""Package in queue: `ruta` = agreement, data, message, delete. Above the package limit it does not enter (log
	row); above COADA_MAX or COADA_OCTETI the oldest ones leave first (not the deletion). -> file name or None."""
	brut, gz = comprima(cuAmprenta(corp))
	if len(gz) > limita:
		_jurnal("pachetul %s are %d octeti comprimat, peste %d: nu pleaca" % (fel, len(gz), limita))
		adaugaTrimis(fel, len(gz), "refuzat")
		return None
	with _LACAT:
		if not cerereActuala(threading.current_thread()):
			return None
		_asiguraDosar(dosarCoada())
		prefix = "%013d" % int(time.time() * 1000)
		if ruta == "sterge":
			prefix += marcaj or os.urandom(8).hex()
		nume = "%s-%s-%s.gz" % (prefix, ruta, fel)
		scrieAtomic(os.path.join(dosarCoada(), nume), gz)
		_taieCoada()
		adaugaTrimis(fel, len(gz), "coada", nume)
	return nume


def _taieCoada():
	fisiere = _fisiereCoada()
	marimi = {}
	for f in fisiere:
		try:
			marimi[f] = os.path.getsize(os.path.join(dosarCoada(), f))
		except OSError:
			marimi[f] = 0
	pastrate = list(fisiere)
	while pastrate and (len(pastrate) > COADA_MAX or sum(marimi[f] for f in pastrate) > COADA_OCTETI):
		# oldest automatic packages first (data: logs, channels, system...), only then the user message or
		# agreement (STR0112A: logs kept by day limit were filling the queue)
		vechi = next((f for f in sorted(pastrate, key=lambda x: (0 if "-date-" in x else 1, x)) if "-sterge-" not in f),
			None)
		if vechi is None:
			break
		pastrate.remove(vechi)
		_sterge(os.path.join(dosarCoada(), vechi))
		schimbaTrimis(vechi, "pierdut")
		_jurnal("coada plina: %s pierdut" % vechi)


def golesteCoada(pastreaza_stergerea=False, strict=False):
	with _LACAT:
		if strict:
			try:
				fisiere = sorted(x for x in os.listdir(dosarCoada()) if _pachetPropriu(x))
			except FileNotFoundError:
				fisiere = []
		else:
			fisiere = _fisiereCoada()
		for f in fisiere:
			if pastreaza_stergerea and "-sterge-" in f:
				continue
			if strict:
				try:
					os.remove(os.path.join(dosarCoada(), f))
				except FileNotFoundError:
					pass
			else:
				_sterge(os.path.join(dosarCoada(), f))


def coadaGoala():
	return not _fisiereCoada()


def citesteTrimise():
	lista = citesteJson(cale("trimise.json"), []) or []
	return [x for x in lista if isinstance(x, dict)][:TRIMISE_MAX]


def adaugaTrimis(fel, marime, stare, fisier=""):
	with _LACAT:
		lista = citesteTrimise()
		lista.insert(0, {"cand": oraUtc(), "fel": fel, "marime": int(marime), "stare": stare, "fisier": fisier})
		try:
			scrieJson(cale("trimise.json"), lista[:TRIMISE_MAX])
		except (OSError, IOError) as e:
			_jurnal("lista trimiterilor: %s" % e)


def schimbaTrimis(fisier, stare, extra=None):
	with _LACAT:
		lista = citesteTrimise()
		for x in lista:
			if x.get("fisier") == fisier:
				x["stare"] = stare
				x["cand"] = oraUtc()
				if extra:
					x.update(extra)
				break
		try:
			scrieJson(cale("trimise.json"), lista)
		except (OSError, IOError) as e:
			_jurnal("lista trimiterilor: %s" % e)


def oraLocala(text):
	""""YYYY-MM-DDTHH:MMZ" (UTC) -> "YYYY-MM-DD HH:MM" in receiver time; otherwise text as is."""
	try:
		import calendar
		return time.strftime("%Y-%m-%d %H:%M", time.localtime(calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%MZ"))))
	except (ValueError, OverflowError, TypeError):
		return text or ""


def ultimulPachet():
	"""Unpacked bytes of the last sent package (as pretty JSON text), or None."""
	try:
		with open(cale("ultimul.json"), "rb") as f:
			brut = f.read(8 * 1024 * 1024)
		return json.dumps(json.loads(brut.decode("utf-8")), ensure_ascii=False, indent=1, sort_keys=False)
	except (OSError, IOError, ValueError):
		return None


def randuriTrimise(lista=None):
	""""What I sent" rows: (local date, type, size, status), newest at the top."""
	rez = []
	for x in (citesteTrimise() if lista is None else lista):
		cand = oraLocala(x.get("cand", ""))
		rez.append((cand, numeFelPachet(x.get("fel", "")), "%.1f KB" % (int(x.get("marime", 0)) / 1024.0),
			_t(STARI_TRIMISE.get(x.get("stare"), x.get("stare", "")))))
	return rez


# ------------------------------------------------------------------ sending

TRANSPORT_PROBA_S = 60
TRANSPORT_RELUARE_S = 300


def _retryAfter(text):
	"""Absolute deadline from Retry-After (seconds or HTTP-date), without shortening the server request."""
	from email.utils import parsedate_to_datetime
	try:
		text = str(text or "").strip()
		if text.isascii() and text.isdigit():
			return time.time() + int(text)
		return parsedate_to_datetime(text).timestamp()
	except (ValueError, TypeError, OverflowError):
		return 0.0


class _RaspunsHttp(tuple):
	"""Existing pair (code, body), with optional server deadline."""
	def __new__(cls, cod, corp, antete=None):
		rez = tuple.__new__(cls, (cod, corp))
		rez.reia_dupa = _retryAfter(antete.get("Retry-After")) if antete else 0.0
		return rez


def _eroareTransport(eroare):
	"""Transport defects only; disk, certificate, and program errors do not prove network absence."""
	import errno
	import socket
	import ssl
	from urllib.error import URLError, HTTPError
	if isinstance(eroare, HTTPError):
		return False
	if isinstance(eroare, URLError):
		eroare = eroare.reason
	if isinstance(eroare, ssl.SSLError):
		return False
	return (isinstance(eroare, (socket.gaierror, TimeoutError, ConnectionError)) or
		isinstance(eroare, OSError) and eroare.errno in
		(errno.ENETDOWN, errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ETIMEDOUT))


def _posteazaHttp(url, gz, timp=TIMP_CERERE_S):
	"""Compressed JSON POST; certificate is verified (default context). -> (HTTP code, response bytes)."""
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	cerere = Request(url, data=gz, method="POST", headers={"Content-Type": "application/json",
		"Content-Encoding": "gzip", "User-Agent": "hdsatelit-receptor/1", "Accept": "application/json"})
	try:
		r = urlopen(cerere, timeout=timp)
		try:
			return _RaspunsHttp(r.getcode(), r.read(1024 * 1024), r.headers)
		finally:
			r.close()
	except HTTPError as e:
		try:
			corp = e.read(65536)
		except Exception:
			corp = b""
		finally:
			e.close()
		return _RaspunsHttp(e.code, corp, e.headers)


def _json(octeti):
	try:
		o = json.loads(octeti.decode("utf-8"))
		return o if isinstance(o, dict) else {}
	except (ValueError, UnicodeDecodeError, AttributeError):
		return {}


# what a response does: sent, dropped (refused, not sent again), later (remains in queue)
TRIMIS, LASAT, MAI_TARZIU = "trimis", "lasat", "mai-tarziu"
# server daily limit (application, JSON "prea_multe"): the package remains, and the queue continues
PLIN_ZI = "plin-zi"


def hotarareRaspuns(cod, raspuns):
	"""(what, reason) after HTTP code: 429 and 5xx and a still unknown route (server not set) = later; 413, 400, 415,
	403 fel_oprit = left; 409 nota_veche = left and stopped; 403 fara_acord = left, with agreement resent.
	413/429 responses given by nginx are HTML: `eroare` is not read for them. 429 in JSON with "prea_multe" is the
	application daily limit (PLIN_ZI)."""
	if 200 <= cod < 300:
		return TRIMIS, ""
	if cod == 429 and _json(raspuns).get("eroare") == "prea_multe":
		return PLIN_ZI, "prea_multe"
	if cod == 429 or cod >= 500 or cod in (404, 405, 408):
		return MAI_TARZIU, str(cod)
	if cod == 413:
		return LASAT, "mare"
	eroare = _json(raspuns).get("eroare", "") if cod in (400, 403, 409, 415) else ""
	if cod == 409:
		return LASAT, eroare or "nota_veche"
	if cod == 403:
		return LASAT, eroare or "fara_acord"
	return LASAT, eroare or str(cod)


def miezulNoptiiUtc(acum=None):
	"""Second from which the server's next day begins (its days are UTC)."""
	acum = time.time() if acum is None else acum
	return (int(acum) // ZI_S + 1) * ZI_S


def intamplare(n):
	return int.from_bytes(os.urandom(4), "big") % max(1, int(n))


def plinPanaLa(stare, acum=None):
	"""{"route-type": second} from stare.json "full", only daily limits still valid (at most two days back)."""
	acum = time.time() if acum is None else acum
	plin = stare.get("plin") if isinstance(stare, dict) else None
	if not isinstance(plin, dict):
		return {}
	return {k: float(v) for k, v in plin.items()
		if isinstance(k, str) and isinstance(v, (int, float)) and acum < v and
		(v <= acum + 2 * ZI_S or (stare.get("retry_after_fel") or {}).get(k) == v)}


def amanareDupaRefuz(reluari):
	"""Wait after the `reluari`-th consecutive transient refusal: REINCERCARE_S, then doubled, at most REINCERCARE_MAX_S,
	plus up to 10% at random (receivers refused at once do not return at once)."""
	baza = min(REINCERCARE_MAX_S, REINCERCARE_S * (2 ** max(0, min(int(reluari), 16) - 1)))
	return baza + intamplare(baza // 10 + 1)


def asteptareStare(acum=None, implicit=REINCERCARE_S):
	"""Seconds until stare.json "reia_la" (transient refusal or daily limit), or `implicit` when missing or makes
	no sense (clock moved)."""
	acum = time.time() if acum is None else acum
	stare = citesteStare()
	reia = stare.get("reia_la")
	# Explicit server deadline can exceed local backoff ceiling.
	if isinstance(stare.get("retry_after"), (int, float)) and stare["retry_after"] > acum:
		return max(stare["retry_after"], reia if isinstance(reia, (int, float)) else 0) - acum
	if isinstance(reia, (int, float)) and acum < reia <= acum + ZI_S + LIMITA_ZI_INTAMPLARE_S + REINCERCARE_MAX_S:
		return reia - acum
	return implicit


class Trimitere(object):
	"""Send queue, oldest first (deletion before all). Runs on Work thread."""

	def __init__(self, server, posteaza=None):
		self.generatie = _GENERATIE
		self.server = server
		self.posteaza = posteaza or _posteazaHttp
		self.rezultate = []
		self.refuz_trecator = False
		self.amanate_zi = 0
		self.asteptare_s = None
		self.motiv_amanare = "local"
		self.reia_dupa = 0.0

	def trimite(self):
		with _RETEA:
			stare = citesteStare()
			if stare.get("retry_after", 0) > time.time():
				self.asteptare_s = asteptareStare()
				return 0, True
			rez = self._trimite()
			self._tineReluarea()
			return rez

	def _oprit(self, plecate, motiv="local", reia_dupa=0.0):
		"""Transient stop (network, 5xx, 429 from nginx, unconfirmed deletion): wait increases."""
		self.refuz_trecator = True
		self.motiv_amanare = motiv
		self.reia_dupa = reia_dupa
		return plecate, True

	def _tineReluarea(self):
		"""reia_la and retries in stare.json, so the wait lasts even across an interface restart."""
		if not cerereActuala(self):
			return
		acum = time.time()
		trecator = self.refuz_trecator
		amanate = self.amanate_zi
		scris = {}

		def schimba(s):
			plin = plinPanaLa(s, acum)
			if plin:
				s["plin"] = plin
			else:
				s.pop("plin", None)
			s["retry_after_fel"] = {k: v for k, v in (s.get("retry_after_fel") or {}).items()
				if plin.get(k) == v}
			if not s["retry_after_fel"]:
				s.pop("retry_after_fel", None)
			if trecator:
				n = int(s.get("reluari") or 0) + 1
				s["reluari"] = n
				s["reia_la"] = max(acum + amanareDupaRefuz(n), self.reia_dupa)
				s["reia_motiv"] = self.motiv_amanare
				if self.motiv_amanare == "transport":
					s["transport_proba_la"] = acum + TRANSPORT_PROBA_S
				if self.reia_dupa > acum:
					s["retry_after"] = self.reia_dupa
				else:
					s.pop("retry_after", None)
			else:
				s.pop("reluari", None)
				s.pop("reia_motiv", None)
				s.pop("retry_after", None)
				s.pop("transport_proba_la", None)
				s.pop("transport_reia_min", None)
				if amanate and plin:
					# held packages do not request anything until after midnight; thread returns anyway at most in one
					# hour, so other types queued in the meantime (system, channels) do not wait for midnight too
					s["reia_la"] = min(min(plin.values()), acum + REINCERCARE_S)
				else:
					s.pop("reia_la", None)
			scris["reia_la"] = s.get("reia_la")
		schimbaStare(schimba)
		# how long the thread waits (tick), without a disk read on the interface
		reia = scris.get("reia_la")
		self.asteptare_s = max(0.0, reia - acum) if isinstance(reia, (int, float)) else None

	def _trimite(self):
		"""-> (how many left, oprit_pana_mai_tarziu). Packages of a type reached the server daily limit remain in the
		queue until after midnight UTC (stare.json "full"), without request; the others leave."""
		fisiere = _fisiereCoada(strict=True)
		fisiere.sort(key=lambda f: (0 if "-sterge-" in f else 1, f))
		plecate = 0
		self.refuz_trecator = False
		self.amanate_zi = 0
		plin = plinPanaLa(citesteStare())
		for f in fisiere:
			if not cerereActuala(self) or not self._cicluActual():
				return plecate, False
			parti = f[:-3].split("-", 2)
			if len(parti) != 3:
				_sterge(os.path.join(dosarCoada(), f))
				continue
			ruta, fel = parti[1], parti[2]
			cheie = "%s-%s" % (ruta, fel)
			if ruta != "sterge" and cheie in plin:
				self.amanate_zi += 1
				continue
			cale_fisier = os.path.join(dosarCoada(), f)
			try:
				with open(cale_fisier, "rb") as fi:
					gz = fi.read(PACHET_MAX + 1)
			except (OSError, IOError):
				if ruta == "sterge":
					return self._oprit(plecate)
				continue
			try:
				confirmata = False
				if ruta == "sterge":
					confirmare = {"fisier": f, "suma": hashlib.sha256(gz).hexdigest()}
					try:
						with open(cale("stergere-confirmata.json"), "r", encoding="utf-8") as fi:
							confirmata = json.load(fi) == confirmare
					except FileNotFoundError:
						pass
				if confirmata:
					rez = (200, b'{}')
				else:
					if not self._cicluActual():
						return plecate, False
					rez = self.posteaza(self.server + ruta, gz)
				cod, raspuns = rez
			except Exception as e:
				_jurnal("trimiterea %s: %s" % (f, _mesajEroare(e)))
				return self._oprit(plecate, "transport" if _eroareTransport(e) else "local")
			with _LACAT:
				if not cerereActuala(self):
					return plecate, False
				ce, motiv = hotarareRaspuns(cod, raspuns)
				if ruta == "sterge" and ce != TRIMIS:
					return self._oprit(plecate, "http", getattr(rez, "reia_dupa", 0.0))
				if ruta == "sterge":
					_ACORD_TRIMIS.clear()
				if ce == PLIN_ZI:
					# server daily limit: only this type waits; user message, agreement, and
					# other types do not wait behind it
					pana = max(miezulNoptiiUtc() + intamplare(LIMITA_ZI_INTAMPLARE_S),
						getattr(rez, "reia_dupa", 0.0))
					plin[cheie] = pana
					def tineLimita(s):
						s["plin"] = dict(plinPanaLa(s), **{cheie: pana})
						if getattr(rez, "reia_dupa", 0.0) > time.time():
							s["retry_after_fel"] = dict(s.get("retry_after_fel") or {}, **{cheie: pana})
					schimbaStare(tineLimita)
					self.amanate_zi += 1
					_jurnal("serverul a raspuns 429 (limita zilei) la %s: %s pleaca dupa %s, celelalte acum" % (
						f, cheie, oraUtc(pana)))
					continue
				if ce == MAI_TARZIU:
					_jurnal("serverul a raspuns %s la %s: incerc mai tarziu" % (cod, f))
					return self._oprit(plecate, "http", getattr(rez, "reia_dupa", 0.0))
				if ruta == "sterge":
					try:
						# A durable acknowledgement also covers a stale queue entry after a crash.
						scrieJson(cale("stergere-confirmata.json"), confirmare)
						_syncDosar(DOSAR)
						os.remove(cale_fisier)
						_syncDosar(dosarCoada())
					except OSError:
						return self._oprit(plecate)
				else:
					_sterge(cale_fisier)
				if ce == TRIMIS:
					plecate += 1
					if ruta in ("sterge", "iesire"):
						_ACORD_TRIMIS.clear()
					schimbaTrimis(f, "trimis")
					if ruta == "date":
						schimbaStare(lambda s: s.__setitem__("ultima_trimitere", int(time.time())))
					if ruta != "sterge":
						try:
							scrieAtomic(cale("ultimul.json"), gzip.decompress(gz))
						except (OSError, IOError, EOFError) as e:
							_jurnal("ultimul pachet: %s" % e)
					o = _json(raspuns)
					if ruta == "acord" and int(o.get("nota_minima") or 0) > NOTA:
						self.rezultate.append(("nota_veche", ""))
					if ruta == "acord":
						if int(o.get("nota_minima") or 0) <= NOTA:
							corp = _json(gzip.decompress(gz))
							_ACORD_TRIMIS[(self.server, corp.get("id"))] = _semnaturaAcord(corp)
						self.rezultate.append(("acord_trimis", ""))
					if ruta == "mesaj" and o.get("mesaj"):
						self.rezultate.append(("mesaj", o.get("mesaj")))
				else:
					schimbaTrimis(f, "refuzat", {"motiv": motiv})
					_jurnal("serverul a refuzat %s: %s" % (f, motiv))
					if motiv == "nota_veche":
						self.rezultate.append(("nota_veche", ""))
						golesteCoadaAfaraDe("sterge")
						return plecate, False
					if motiv == "fara_acord" and ruta != "acord":
						self.rezultate.append(("fara_acord", ""))
		# packages held for daily limit: thread returns to reia_la, not every minute
		return plecate, bool(self.amanate_zi)

	def _cicluActual(self):
		# After stop, the response of the already sent POST is accounted for, without starting another package.
		return getattr(self, "ciclu_transport", _starea.get("ciclu_transport", 0)) == _starea.get("ciclu_transport", 0)


def golesteCoadaAfaraDe(ruta_pastrata):
	with _LACAT:
		for f in _fisiereCoada():
			if "-%s-" % ruta_pastrata not in f:
				_sterge(os.path.join(dosarCoada(), f))
				schimbaTrimis(f, "refuzat", {"motiv": "nota_veche"})


def _mesajEroare(e):
	try:
		from Components import HdsCeasHttps
		text = HdsCeasHttps.mesaj(e)
		if text:
			return text
	except Exception:
		pass
	return "%s: %s" % (type(e).__name__, e)


# ------------------------------------------------------------------ gathering on thread

def culegeSiPune(inst, sarcini, stare, es=None, utilizare=None, pornire_s=None, reporniri=None, radacina="",
		dosar_logs=None, cale_lamedb=None, cale_paznic=None, acum=None, cale_probe=None, cerut=False):
	"""Due packages, put in queue. `sarcini` = types to collect now. -> types put in queue."""
	acum = time.time() if acum is None else acum
	puse = []
	ultim = stare.setdefault("ultim", {})
	bife_ = inst["bife"]
	for fel in sarcini:
		if not bife_.get(fel):
			continue
		date = None
		try:
			if fel == "jurnale":
				date = culegeJurnale(stare, dosar_logs, cale_paznic, acum)
			elif fel == "canale":
				date = culegeCanale(stare, cale_lamedb, acum, cerut)
			elif fel == "sistem":
				if es is not None and not es.gol():
					date = dateSistem(es, pornire_s, reporniri, radacina)
			elif fel == "utilizare":
				if utilizare and (utilizare.get("ecrane") or utilizare.get("zapuri") or utilizare.get("inregistrari")):
					date = utilizare
			elif fel == "receptor":
				d = dateReceptor(inst["model"], inst["paza"], radacina,
					cu_module=int(inst.get("nota") or 0) >= NOTA_MODULE)
				suma = sumaDate(d)
				if suma != stare.get("receptor_suma"):
					date = d
					stare["receptor_suma"] = suma
			elif fel == "probe":
				date = culegeProbe(stare, cale_probe)
		except Exception as e:
			try:
				import traceback
				loc = traceback.extract_tb(e.__traceback__)[-1]
				_jurnal("culegerea %s: %s (%s:%d %s)" % (fel, e, os.path.basename(loc.filename), loc.lineno, loc.name))
			except Exception:
				_jurnal("culegerea %s: %s" % (fel, e))
			date = None
		if date is None:
			continue
		corp = antet(inst, fel)
		corp["date"] = date
		if puneInCoada("date", fel, corp):
			puse.append(fel)
			ultim[fel] = int(acum)
	return puse


class Lucru(threading.Thread):
	"""Thread that collects, queues, and sends; results remain in .results, collected by tick()."""

	def __init__(self, inst, sarcini=(), trimite=True, es=None, utilizare=None, pornire_s=None, reporniri=None,
			acord=False, posteaza=None, auto_zilnic=False, verifica_transport=False):
		threading.Thread.__init__(self, name="hds-beta")
		self.generatie = _GENERATIE
		self.revizie = _REVIZIE_ACORD
		self.ciclu_transport = _starea.get("ciclu_transport", 0)
		self.verifica_transport = verifica_transport
		self.daemon = True
		self.inst = inst
		self.sarcini = tuple(sarcini)
		self.trimite_ = trimite
		self.es = es
		self.utilizare_ = utilizare
		self.pornire_s = pornire_s
		self.reporniri = reporniri
		self.acord = acord
		self.posteaza = posteaza
		self.auto_zilnic = auto_zilnic
		self.rezultate = []
		self.puse = []
		self.mai_tarziu = False
		self.plecate = 0
		self.transport_amanat = False
		self.transport_peste = TRANSPORT_PROBA_S


	def _transportActual(self):
		return (cerereActuala(self) and self.inst.get("inscris") and
			self.ciclu_transport == _starea.get("ciclu_transport", 0))

	def _verificaTransport(self):
		"""Worker only: proves server access before early retry, at most one every five minutes."""
		from urllib.error import HTTPError
		with _RETEA:
			stare = citesteStare()
			acum = time.time()
			if not self._transportActual() or stare.get("reia_motiv") != "transport":
				return False
			peste = max(stare.get("transport_proba_la", 0), stare.get("transport_reia_min", 0),
				stare.get("retry_after", 0)) - acum
			if peste > 0:
				self.transport_peste = peste
				return False
			schimbaStare(lambda s: s.__setitem__("transport_proba_la", acum + TRANSPORT_PROBA_S))
			try:
				rez = _citesteHttp(self.inst["server"] + "stare?model=" + self.inst["model"], PROBA_SERVER_TIMP_S)
			except HTTPError as e:
				rez = _RaspunsHttp(e.code, b"", e.headers)
				e.close()
			except Exception:
				return False
			if not self._transportActual():
				return False
			cod, _corp = rez
			if not 200 <= cod < 300:
				# Server responds but refuses: we do not label it as network absence.
				def refuz(s):
					s["reia_motiv"] = "http"
					pana = getattr(rez, "reia_dupa", 0.0)
					if pana > time.time():
						s["retry_after"] = pana
						s["reia_la"] = max(s.get("reia_la", 0), pana)
				schimbaStare(refuz)
				return False
			# Reservation survives restart and is under the same lock as sending.
			schimbaStare(lambda s: s.__setitem__("transport_reia_min", time.time() + TRANSPORT_RELUARE_S))
			t = Trimitere(self.inst["server"], self.posteaza)
			t.generatie, t.revizie = self.generatie, self.revizie
			t.ciclu_transport = self.ciclu_transport
			if not self._transportActual():
				return False
			self.plecate, self.mai_tarziu = t.trimite()
			self.asteptare = (time.monotonic(), t.asteptare_s)
			self.rezultate.extend(t.rezultate)
			return True

	def run(self):
		try:
			if not cerereActuala(self):
				return
			inst = self.inst
			if self.verifica_transport:
				self._verificaTransport()
				return
			if not inst.get("model") and not inst.get("paza"):
				inst["model"], inst["paza"] = modelSiPaza()
				self.rezultate.append(("model", (inst["model"], inst["paza"])))
			if self.acord and inst.get("inscris"):
				puneInCoada("acord", "acord", corpAcord(inst))
			if self.sarcini and inst.get("inscris"):
				stare = citesteStare()
				self.puse = culegeSiPune(inst, self.sarcini, stare, self.es, self.utilizare_, self.pornire_s,
					self.reporniri, cerut=not self.auto_zilnic and len(self.sarcini) > 1)
				chei = ("jurnale", "jurnale_zi", "jurnale_azi", "caderi_azi", "rare_azi", "motor_azi", "hdmi_azi",
					"inregistrare_azi", "paznic",
					"canale_semn", "receptor_suma", "probe_suma", "ultim")
				auto = self.auto_zilnic

				def uneste(s):
					for cheie in chei:
						if cheie in stare:
							s[cheie] = stare[cheie]
					if auto:
						s["ultim_auto"] = int(time.time())
				schimbaStare(uneste)
			if self.trimite_ and cerereActuala(self) and not coadaGoala():
				t = Trimitere(inst["server"], self.posteaza)
				t.generatie = self.generatie
				t.revizie = self.revizie
				self.plecate, self.mai_tarziu = t.trimite()
				self.asteptare = (time.monotonic(), t.asteptare_s)
				self.rezultate.extend(t.rezultate)
		except Exception as e:
			_jurnal("firul de lucru: %s" % e)
		finally:
			if cerereActuala(self):
				stare = citesteStare()
				self.transport_amanat = stare.get("reia_motiv") == "transport"
				self.transport_peste = max(0.0, max(stare.get("transport_proba_la", 0),
					stare.get("transport_reia_min", 0)) - time.time())
				self.transport_verifica_la = time.monotonic() + self.transport_peste
				if self.verifica_transport and not self.plecate:
					self.mai_tarziu = True
					self.asteptare = (time.monotonic(), asteptareStare(implicit=0))


class Cerere(threading.Thread):
	"""A direct request to the server (responses, profile, binding), without queue: .ready, .code, .response (dict)."""

	def __init__(self, server, ruta, corp, posteaza=None):
		threading.Thread.__init__(self, name="hds-beta-cerere")
		self.generatie = _GENERATIE
		self.daemon = True
		self.url = server + ruta
		self.ruta = ruta
		self.raspunsuri_salvate = False
		self.marcheaza_raspunsuri_vazute = False
		self.corp = corp
		self.posteaza = posteaza or _posteazaHttp
		self.gata = False
		self.cod = 0
		self.raspuns = {}
		self.eroare = ""
		self.eroare_profil = ""

	def run(self):
		try:
			with _RETEA:
				if not cerereActuala(self):
					return
				acord = getattr(self, "acord", None)
				if acord is not None:
					self.server = _adresaServer(self.server)
					self.url = self.server + self.ruta
					# Keep deletion, consent and profile on the same serialized network lane.
					t = Trimitere(self.server, self.posteaza)
					t.generatie = self.generatie
					# STR0112A: data packages and postponed messages (daily limit, network) do not stop profile or forum
					# token; only a deletion, an exit, or an unconfirmed agreement stop them
					t.trimite()
					ramase = _fisiereCoada(strict=True)
					if any("-sterge-" in f for f in ramase):
						raise OSError("Stergerea datelor asteapta confirmarea serverului")
					# exit and agreement from queue leave before the direct agreement below (their order at the server)
					if any("-iesire-" in f or "-acord-" in f for f in ramase):
						raise OSError("Acordul asteapta confirmarea serverului")
					if not cerereActuala(self):
						return
					# A cold cache is not a request to register again. Only expedite
					# consent already requested locally and not yet sent by the queue.
					semnatura = _semnaturaAcord(acord) if self.acord_cerut else None
					if semnatura and _ACORD_TRIMIS.get((self.server, acord["id"])) != semnatura:
						if not acord["model"] and not acord["paza"]:
							acord["model"], acord["paza"] = modelSiPaza()
						acord["versiune"] = versiuneImagine()
						_, gz = comprima(cuAmprenta(acord))
						cod, octeti = self.posteaza(self.server + "acord", gz)
						if not 200 <= cod < 300 or int(_json(octeti).get("nota_minima") or 0) > NOTA:
							raise OSError("Acordul asteapta confirmarea serverului")
						_ACORD_TRIMIS[(self.server, acord["id"])] = semnatura
					with _LACAT:
						if not cerereActuala(self):
							return
						try:
							cheie = cheieProfil()
						except (OSError, UnicodeError):
							self.eroare_profil = "disc"
							raise OSError("Profile key unavailable") from None
						self.corp = dict(self.corp, cheie=cheie)
						if not getattr(self, "fara_amprenta", False):
							self.corp = cuAmprenta(self.corp)
						self.corp.pop("nota", None)
				_brut, gz = comprima(self.corp)
				if not cerereActuala(self):
					return
				self.cod, octeti = self.posteaza(self.url, gz)
				self.raspuns = _json(octeti)
				if acord is not None and cerereActuala(self):
					import sys
					verifica = getattr(sys.modules.get("Components.HdsForumReceptor"), "verificaProfil", None)
					if verifica is not None:
						verifica(acord["id"], self.cod, self.raspuns)
				if self.ruta == "raspunsuri" and 200 <= self.cod < 300:
					_raspunsuriAnterioare(self)
					with _LACAT:
						if not cerereActuala(self):
							return
						if not tineRaspunsuri(self.raspuns):
							raise OSError(_t("Răspunsurile nu au putut fi salvate."))
						if self.marcheaza_raspunsuri_vazute and not marcheazaVazute():
							raise OSError(_t("Răspunsurile nu au putut fi salvate."))
						self.raspunsuri_salvate = True
		except Exception as e:
			self.eroare = _mesajEroare(e)
			_jurnal("cererea %s: %s" % (self.url.rsplit("/", 1)[-1], self.eroare))
		finally:
			self.gata = True


# ------------------------------------------------------------------ tester messages

def mesaj(fel, text, ecran="", cu_jurnal=False, captura=None, b=None, contor=None, acum=None):
	"""Tester message in queue (Mistake / Idea / Question), with last error log and capture only if the user checked
	them. -> (success, message)"""
	b = _b(b)
	if not inscris(b):
		return False, _t("Nu ești înscris în programul de beta testeri.")
	if fel not in FELURI_MESAJ:
		return False, _t("Alege felul mesajului.")
	text = (text or "").replace("\r", "").strip()
	text = "".join(c for c in text if c >= " " or c in "\n\t")[:TEXT_MAX]
	if not text:
		return False, _t("Scrie întâi mesajul.")
	stare = citesteStare()
	zi = ziUtc(acum)
	if stare.get("mesaje_zi") != zi:
		stare["mesaje_zi"] = zi
		stare["mesaje_azi"] = 0
	if int(stare.get("mesaje_azi", 0)) >= MESAJE_PE_ZI:
		return False, _t("Ai trimis deja 10 mesaje azi. Mai poți trimite mâine.")
	jurnal = ultimulJurnalCadere() if cu_jurnal else None
	if captura is not None and len(captura) > CAPTURA_MAX:
		captura = None
	model, paza = _modelTinut()
	corp = {"v": PROTOCOL, "id": b.id.value, "nota": int(b.nota.value), "model": model,
		"versiune": versiuneImagine(), "limba": limba(), "ore": contor.ore() if contor else _oreTinute(),
		"local": os.urandom(8).hex(), "fel": fel, "text": text, "ecran": textNume(ecran, ECRAN_MAX),
		"jurnal": jurnal, "captura": base64.b64encode(captura).decode("ascii") if captura else None}
	if not puneInCoada("mesaj", "mesaj", corp, limita=PACHET_MAX):
		return False, _t("Mesajul e prea mare.")
	intrare = {"local": corp["local"], "fel": fel, "cand": oraUtc(acum), "text": text[:200]}

	def adauga(s):
		if s.get("mesaje_zi") != zi:
			s["mesaje_zi"] = zi
			s["mesaje_azi"] = 0
		s["mesaje_azi"] = int(s.get("mesaje_azi", 0)) + 1
		mesaje = s.setdefault("mesaje", [])
		mesaje.insert(0, intrare)
		del mesaje[50:]
	schimbaStare(adauga)
	_ceruteAcum["trimite"] = True
	return True, _t("Mesajul a intrat în coadă și pleacă îndată ce receptorul are internet.")


# capture grab for report: at most this much, then stopped, with bounded wait (HdsCapturi.ruleazaGrab);
# a real capture takes under 2 s. The two attempts (80/960, then 60/640) fit in the web page wait (30 s).
CAPTURA_GRAB_S = 8
# LucrareFundal-s of captures in progress (capturaOsdInFundal), kept alive until the end
_capturiInLucru = []


def _grabOsd(calitate, lat):
	"""JPEG bytes of grab -o (menus only), or None. Never on enigma2 thread: on HiSilicon grab started from there,
	with loop stopped while waiting, exceeds deadline (see Screens/HdsAsistentaSemn.GRAB)."""
	from Components import HdsCapturi
	stare, cod, date = HdsCapturi.ruleazaGrab(["grab", "-q", "-s", "-o", "-j", str(calitate), "-r", str(lat)],
		CAPTURA_GRAB_S)
	if stare != "ok" or cod != 0 or date[:2] != b"\xff\xd8":
		return None
	return date


def _pentruRaport(date, ecrane, marime, calitate):
	"""Cleaned copy for the team (without account values), JPEG, or None on refusal. On enigma2 thread: cleaning
	reads open screens."""
	from Components import HdsAsistentaControl as Control
	date = Control.curataCapturaEchipa(date, ecrane, marime)
	if not date:
		return None
	if date[:2] != b"\xff\xd8":
		# Report continues to receive JPEG; PNG with covered areas remains only in RAM.
		from PIL import Image
		with Image.open(io.BytesIO(date)) as imagine:
			iesire = io.BytesIO()
			imagine.convert("RGB").save(iesire, format="JPEG", quality=calitate)
			date = iesire.getvalue()
	return date


def capturaOsd(latime=CAPTURA_LATIME, ecrane=None, marime=None):
	"""Capture for the team report, without account values; without context, None. Does not modify the human's photo.
	Waits for the grab on the spot: from the enigma2 thread (TV screen, web page) capturaOsdInFundal is called.
	`ecrane` and `marime` explicit are for PC tests."""
	try:
		if ecrane is None:
			from Screens import HdsAsistentaSemn as Semn
			if Semn._session() is None:
				return None
			ecrane = Semn._stivaAcum()
		if marime is None:
			from enigma import getDesktop
			s = getDesktop(0).size()
			marime = s.width(), s.height()
		for calitate, lat in ((80, latime), (60, 640)):
			brut = _grabOsd(calitate, lat)
			if brut is None:
				return None
			date = _pentruRaport(brut, ecrane, marime, calitate)
			if not date:
				return None
			if len(date) <= CAPTURA_MAX:
				return date
	except Exception as e:
		_jurnal("captura: %s" % e.__class__.__name__)
	return None


def capturaOsdInFundal(gata, latime=CAPTURA_LATIME):
	"""capturaOsd for the enigma2 thread (TV screen and web page; 0.7.5 THREAD, TODO 15.11 06:15 (TRI, capture in thread)):
	grab on a separate thread (LucrareFundal), and the screen stack, its comparison and copy cleaning on the enigma2 thread,
	like in support (Screens/HdsAsistentaSemn._capture). done(bytes or None) comes on the enigma2 thread, only once.
	A screen opened or closed during the grab: no capture (covered areas would belong to another screen)."""
	def raspunde(date):
		try:
			gata(date)
		except Exception as e:
			_jurnal("captura, dupa: %s" % e.__class__.__name__)
	try:
		from Screens import HdsAsistentaSemn as Semn
		if Semn._session() is None:
			raspunde(None)
			return
		inainte = [id(e) for e in Semn._stivaAcum()]
		from enigma import getDesktop
		s = getDesktop(0).size()
		marime = s.width(), s.height()
		from Components.HdsPazaModel import LucrareFundal
	except Exception as e:
		_jurnal("captura: %s" % e.__class__.__name__)
		raspunde(None)
		return
	trepte = ((80, latime), (60, 640))

	def incearca(i):
		calitate, lat = trepte[i]
		stare = {"gata": False, "lucrare": None}

		def dupa(brut, eroare):
			stare["gata"] = True
			if stare["lucrare"] in _capturiInLucru:
				_capturiInLucru.remove(stare["lucrare"])
			date = None
			try:
				if brut and not eroare:
					ecrane = Semn._stivaAcum()
					if [id(e) for e in ecrane] != inainte:
						_jurnal("captura: ecranele s-au schimbat in timpul capturii")
					else:
						date = _pentruRaport(brut, ecrane, marime, calitate)
						if date and len(date) > CAPTURA_MAX:
							date = None
							if i + 1 < len(trepte):
								incearca(i + 1)
								return
			except Exception as e:
				_jurnal("captura: %s" % e.__class__.__name__)
				date = None
			raspunde(date)
		lucrare = LucrareFundal(lambda: _grabOsd(calitate, lat), dupa)
		if not stare["gata"]:
			stare["lucrare"] = lucrare
			_capturiInLucru.append(lucrare)
	incearca(0)


_RASPUNSURI_MEMORATE = None
_LACAT_ARHIVA_RASPUNSURI = threading.RLock()


def _tineRaspunsuriMemo(date):
	global _RASPUNSURI_MEMORATE
	_RASPUNSURI_MEMORATE = (DOSAR, _GENERATIE, copy.deepcopy(date))


def _cuRaspunsuriPastrate(date):
	"""History of restored registrations remains visible after new id response."""
	pastrate = citesteJson(cale("raspunsuri-pastrate.json"), {}) or {}
	if not pastrate:
		return date
	mesaje = {str(m.get("mesaj")): m for m in date.get("mesaje", []) if isinstance(m, dict)}
	# Archive can be newer than raspunsuri.json after an interruption between the two writes.
	mesaje.update((str(m.get("mesaj")), m) for m in pastrate.get("mesaje", []) if isinstance(m, dict))
	return dict(date, mesaje=sorted(mesaje.values(), key=lambda m: _intreg(m.get("mesaj")), reverse=True))


def _raspunsuriAnterioare(cerere):
	"""Future responses to old messages continue to arrive after re-registration."""
	with _LACAT_ARHIVA_RASPUNSURI:
		if not cerereActuala(cerere):
			return
		arhiva = citesteJson(cale("raspunsuri-pastrate.json"), {}) or {}
		ids = [i for i in arhiva.get("inscrieri", []) if idValid(i) and i != cerere.corp.get("id")]
	mesaje = {}
	actual_in_arhiva = cerere.corp.get("id") in arhiva.get("inscrieri", [])
	if actual_in_arhiva:
		# Saving the id can be refused after archiving: that id is still the current one.
		mesaje.update((str(m.get("mesaj")), m) for m in cerere.raspuns.get("mesaje", []) if isinstance(m, dict))
	for identificator in ids:
		if not cerereActuala(cerere):
			return
		try:
			_, gz = comprima(cuAmprenta(corpRaspunsuri(None, identificator)))
			cod, octeti = cerere.posteaza(cerere.url, gz)
			if 200 <= cod < 300:
				for m in (_json(octeti).get("mesaje") or [])[:50]:
					if isinstance(m, dict):
						mesaje[str(m.get("mesaj"))] = m
		except Exception:
			_jurnal("raspunsurile inscrierii anterioare se reiau mai tarziu")
	if ids or actual_in_arhiva:
		with _LACAT_ARHIVA_RASPUNSURI:
			if cerereActuala(cerere):
				# Network left room for a re-registration: we keep its IDs and messages.
				acum = citesteJson(cale("raspunsuri-pastrate.json"), {}) or {}
				pastrate = {str(m.get("mesaj")): m for m in acum.get("mesaje", []) if isinstance(m, dict)}
				pastrate.update(mesaje)
				acum["mesaje"] = list(pastrate.values())
				scrieJson(cale("raspunsuri-pastrate.json"), acum)


def citesteRaspunsuri():
	vechi = _RASPUNSURI_MEMORATE
	if vechi is not None and vechi[:2] == (DOSAR, _GENERATIE):
		return copy.deepcopy(vechi[2])
	date = _cuRaspunsuriPastrate(citesteJson(cale("raspunsuri.json"), {}) or {})
	if _RASPUNSURI_MEMORATE is vechi:
		_tineRaspunsuriMemo(date)
	return date


def corpRaspunsuri(b, identificator=None):
	"""Body of the `raspunsuri` request. MSJ1912A: the running image version (and the model, when known) go with it, so
	the server leaves out the team messages written for other versions or models (mesaje.tinta_*); older servers
	ignore the extra fields."""
	corp = {"v": PROTOCOL, "id": identificator if identificator is not None else b.id.value}
	versiune = versiuneImagine()
	if versiune:
		corp["versiune"] = versiune
	model = _starea.get("model") if isinstance(_starea, dict) else ""
	if isinstance(model, str) and re.match(r"\A[a-z0-9_]{1,40}\Z", model):
		corp["model"] = model
	return corp


FISIER_IMAGINE = "/etc/image-version"


def dataImaginii(cale=None):
	"""Build time of the running image as "YYYY-MM-DDTHH:MMZ" (the `cand` format of the server), from the version= row of
	/etc/image-version (16 or 19 digits, the last 12 = YYYYMMDDHHMM, see HdsJurnalVersiuni.desparte_build); "" when
	missing or another form."""
	try:
		with open(cale or FISIER_IMAGINE, "r", encoding="utf-8", errors="replace") as f:
			text = f.read(4096)
	except (OSError, IOError):
		return ""
	for rand in text.splitlines():
		cheie, _semn, valoare = rand.partition("=")
		valoare = valoare.strip()
		if cheie.strip() == "version" and valoare.isdigit() and len(valoare) in (16, 19):
			d = valoare[-12:]
			if "2020" <= d[:4] <= "2099":
				return "%s-%s-%sT%s:%sZ" % (d[0:4], d[4:6], d[6:8], d[8:10], d[10:12])
	return ""


def _toateCitite(date, prag=""):
	"""{message: number of team replies older than `prag`} for every message in `date` (with the kept history); without
	`prag` every reply counts. Replies come in time order, so the count is the run of the old ones."""
	citite = {}
	for m in _cuRaspunsuriPastrate(date).get("mesaje") or []:
		if not isinstance(m, dict):
			continue
		rs = [x for x in m.get("raspunsuri") or [] if isinstance(x, dict)]
		n = 0
		for x in rs:
			cand = x.get("cand") if isinstance(x.get("cand"), str) else ""
			if prag and (not cand or cand >= prag):
				break
			n += 1
		if n:
			citite[str(m.get("mesaj"))] = n
	return citite


def tineRaspunsuri(raspuns):
	"""Server response to `raspunsuri`, kept on the receiver (with what the human has seen so far).
	MSJ1912A: a full image write keeps the registration id (settings copy, HdsCopieSetari) but not DOSAR
	(tools/copie-setari-exceptii.json), so the first answer on an empty state brought back every old team message as
	new (window and badge: the 0.7.x / 0.8.0 messages on a fresh 0.8.1). When raspunsuri.json does not exist yet,
	the replies older than the image (its build time, dataImaginii) count as seen and announced; the ones written after
	it (a message for this version sent before the user installed it) are still new. Without a readable image date,
	everything the server has at that first answer counts as seen. A package update keeps DOSAR, so unseen messages
	written before an online update are still announced."""
	stare_noua = not os.path.exists(cale("raspunsuri.json"))
	vechi = citesteRaspunsuri()
	mesaje = [m for m in (raspuns.get("mesaje") or []) if isinstance(m, dict)][:50]
	date = {"cand": oraUtc(), "mesaje": mesaje, "vazute": vechi.get("vazute") or {},
		"anuntate": vechi.get("anuntate") or {}}
	if stare_noua:
		prag = dataImaginii()
		citite = _toateCitite(date, prag)
		date["vazute"], date["anuntate"] = dict(citite), dict(citite)
		if citite:
			_jurnal("raspunsurile: stare noua, %d mesaje mai vechi decat imaginea (%s) socotite citite" % (len(citite), prag or "-"))
	try:
		scrieJson(cale("raspunsuri.json"), date)
		_tineRaspunsuriMemo(_cuRaspunsuriPastrate(date))
		return True
	except (OSError, IOError) as e:
		_jurnal("raspunsurile: %s" % e)
		return False


def tineRaspunsulCererii(cerere):
	"""Screen and web take the response only after save done by worker."""
	if not cerereActuala(cerere) or getattr(cerere, "eroare", ""):
		return False
	if getattr(cerere, "raspunsuri_salvate", False):
		return True
	return tineRaspunsuri(cerere.raspuns)


def raspunsuriNoi(r=None):
	r = citesteRaspunsuri() if r is None else r
	vazute = r.get("vazute") or {}
	n = 0
	for m in r.get("mesaje") or []:
		if len(m.get("raspunsuri") or []) > int(vazute.get(str(m.get("mesaj")), 0)):
			n += 1
	return n


def marcheazaVazute():
	r = citesteRaspunsuri()
	r["vazute"] = dict((str(m.get("mesaj")), len(m.get("raspunsuri") or [])) for m in r.get("mesaje") or [])
	try:
		scrieJson(cale("raspunsuri.json"), r)
		_tineRaspunsuriMemo(r)
		return True
	except (OSError, IOError) as e:
		_jurnal("raspunsurile: %s" % e)
		return False


def _intreg(v):
	try:
		return int(v)
	except (TypeError, ValueError):
		return 0


def deAnuntat(r=None):
	"""Team responses that the user has not seen in the list or window: [(message, new responses)]."""
	r = citesteRaspunsuri() if r is None else r
	vazute = r.get("vazute") or {}
	anuntate = r.get("anuntate") or {}
	noi = []
	for m in r.get("mesaje") or []:
		if not isinstance(m, dict):
			continue
		cheie = str(m.get("mesaj"))
		rs = [x for x in m.get("raspunsuri") or [] if isinstance(x, dict)]
		deja = max(_intreg(vazute.get(cheie)), _intreg(anuntate.get(cheie)))
		if len(rs) > deja:
			noi.append((m, rs[deja:]))
	return noi


def marcheazaAnuntate():
	"""What is now in raspunsuri.json has been shown in the window (not shown anymore; menu badge remains until list)."""
	r = citesteRaspunsuri()
	r["anuntate"] = dict((str(m.get("mesaj")), len(m.get("raspunsuri") or [])) for m in r.get("mesaje") or []
		if isinstance(m, dict))
	try:
		scrieJson(cale("raspunsuri.json"), r)
		_tineRaspunsuriMemo(r)
	except (OSError, IOError) as e:
		_jurnal("raspunsurile: %s" % e)


def textAnunt(noi):
	"""Window text with new responses: team message as is, response with beginning of user message."""
	parti = []
	for m, rs in noi:
		texte = "\n\n".join((x.get("text") or "") for x in rs)
		if m.get("fel") == FEL_ECHIPA:
			parti.append(texte)
		else:
			inceput = (m.get("text") or "").strip().replace("\n", " ")
			if len(inceput) > 80:
				inceput = inceput[:79].rstrip() + "..."
			parti.append(_t("La mesajul tău „%s”:") % inceput + "\n" + texte)
	parti.append(_t("Mesajele echipei rămân în meniul Beta tester, la „Răspunsurile echipei”."))
	return "\n\n".join(parti)


def textRaspunsuri(r=None):
	""""Team responses" text: each message with its status and responses, newest at the top."""
	r = citesteRaspunsuri() if r is None else r
	mesaje = r.get("mesaje") or []
	locale = dict((m.get("local"), m) for m in citesteStare().get("mesaje") or [])
	if not mesaje and not locale:
		return _t("Nu ai trimis încă niciun mesaj.")
	parti = []
	vazute = set()
	for m in mesaje:
		vazute.add(m.get("local"))
		if m.get("fel") == FEL_ECHIPA:
			rs = [x for x in m.get("raspunsuri") or [] if isinstance(x, dict)]
			primul = rs[0] if rs else {}
			parti.append("%s (%s)\n%s" % (_t("Mesaj de la echipă"), (primul.get("cand") or m.get("primit") or "")[:10],
				primul.get("text") or ""))
			for rasp in rs[1:]:
				parti.append("    %s %s: %s" % (_t("Echipa"), (rasp.get("cand") or "")[:10], rasp.get("text") or ""))
			continue
		cap = "%s (%s), %s" % (_t(FELURI_MESAJ_TEXT.get(m.get("fel"), m.get("fel", ""))), (m.get("primit") or "")[:10],
			_t(STARI_MESAJ.get(m.get("stare"), m.get("stare", ""))))
		parti.append(cap + "\n" + (m.get("text") or ""))
		for rasp in m.get("raspunsuri") or []:
			parti.append("    %s %s: %s" % (_t("Echipa"), (rasp.get("cand") or "")[:10], rasp.get("text") or ""))
	for local, m in locale.items():
		if local not in vazute:
			parti.append("%s (%s), %s\n%s" % (_t(FELURI_MESAJ_TEXT.get(m.get("fel"), "")), (m.get("cand") or "")[:10],
				_t("încă neprimit de server"), m.get("text") or ""))
	return "\n\n".join(parti)


# ------------------------------------------------------------------ public profile and linking

def citesteCheie():
	t = _citesteText(cale("cheie"), 128)
	t = (t or "").strip()
	return t if re.match(r"\A[0-9a-f]{64}\Z", t) else ""


def reinscrieProfil(b=None):
	with _LACAT:
		return _reinscrieProfil(b)


_REINSCRIERE = None


def reinscrieProfilFundal(b=None, gata=None):
	"""Start on UI; only byte photos reach disk on worker."""
	global _REINSCRIERE
	if _REINSCRIERE is not None and not _REINSCRIERE.gata:
		if gata is not None:
			_REINSCRIERE.dupa.append(gata)
		return _REINSCRIERE
	_REINSCRIERE = ReinscriereProfil(_b(b), gata)
	return _REINSCRIERE


class ReinscriereProfil:
	def __init__(self, b, gata=None):
		self.gata = self.reusit = False
		self.mesaj = self.cod = ""
		self.rezultat = None
		self.dupa = [gata] if gata is not None else []
		self.b = b
		self.rezervare = None
		self.identitate = (_GENERATIE, _REVIZIE_ACORD, b.id.value, b.acord.value, b.public.value)
		if not inscris(b) or (_STERGERE is not None and not _STERGERE.gata):
			self._termina(False)
			return
		try:
			from Components.config import configfile, config, _octetiSetari, TranzactieSetari
			self.rezervare = TranzactieSetari()
			self.fisier = configfile.CONFIG_FILE
			self.nou = (identificatorNou(), oraUtc(), "")
			# New snapshot, then memory immediately returns to the still persistent profile.
			try:
				b.id.value, b.acord.value, b.public.value = self.nou
				b.save()
				self.octeti = _octetiSetari(config.pickle())
			finally:
				b.id.value, b.acord.value, b.public.value = self.identitate[2:]
				b.save()
			self._lucru(self._scrie, self._scrisa)
		except Exception:
			self._termina(False)

	def _lucru(self, functie, dupa):
		from Components.HdsPazaModel import LucrareFundal
		self.lucrare = LucrareFundal(functie, dupa)

	def _scrie(self):
		return self.rezervare.ruleaza(self._scrieRezervat)

	def _scrieRezervat(self):
		from Components.config import _scrieSigur
		# This lock belongs only to archive workers; UI does not wait for it.
		with _LACAT_ARHIVA_RASPUNSURI:
			raspunsuri = citesteRaspunsuri()
			arhiva = citesteJson(cale("raspunsuri-pastrate.json"), {}) or {}
			ids = [i for i in arhiva.get("inscrieri", []) if idValid(i)]
			if self.identitate[2] not in ids:
				ids.append(self.identitate[2])
			scrieJson(cale("raspunsuri-pastrate.json"), dict(raspunsuri, inscrieri=ids))
			_syncDosar(DOSAR)
			try:
				with open(self.fisier, "rb") as f:
					vechi = f.read()
			except FileNotFoundError:
				vechi = None
			try:
				if not _scrieSigur(self.fisier, self.octeti):
					raise OSError("Profile settings write failed")
				with open(self.fisier, "rb") as f:
					if f.read() != self.octeti:
						raise OSError("Profile settings verification failed")
			except Exception:
				if vechi is not None:
					if not _scrieSigur(self.fisier, vechi):
						raise OSError("Profile settings rollback failed")
				else:
					try:
						os.remove(self.fisier)
						_syncDosar(os.path.dirname(self.fisier))
					except FileNotFoundError:
						pass
				raise

	def _scrisa(self, rezultat, eroare):
		global _GENERATIE, _REVIZIE_ACORD
		b = self.b
		actuala = (_GENERATIE, _REVIZIE_ACORD, b.id.value, b.acord.value, b.public.value)
		self.ok = not eroare and actuala == self.identitate and inscris(b)
		if self.ok:
			b.id.value, b.acord.value, b.public.value = self.nou
			b.save()
			_GENERATIE += 1
			_REVIZIE_ACORD += 1
		elif not eroare:
			# The agreement changed during the disk: we write the current photo.
			from Components.config import config, _octetiSetari
			octeti = _octetiSetari(config.pickle())
			def reface():
				from Components.config import _scrieSigur
				if not self.rezervare.ruleaza(_scrieSigur, self.fisier, octeti):
					raise OSError("Changed profile settings write failed")
			self._lucru(reface, self._descarca)
			return
		self._descarca(None, eroare)

	def _descarca(self, rezultat, eroare):
		if eroare:
			self.ok = False
		try:
			cereri = self.rezervare.preia()
			if cereri:
				self._lucru(lambda: self.rezervare.termina(cereri), self._descarca)
				return
			self._termina(self.ok)
		except Exception:
			self._termina(False)

	def _termina(self, ok):
		if self.rezervare is not None:
			self.rezervare.inchide(fortat=True)
			self.rezervare = None
		self.reusit = bool(ok)
		if ok:
			_ceruteAcum["acord"] = _ceruteAcum["trimite"] = True
			_starea["cerere_raspunsuri"] = _starea["numar_cand"] = None
			self.mesaj = _t("Înscrierea nouă este salvată. Mesajele tale sunt păstrate. Poți trimite din nou mesajul de pe forum.")
		else:
			self.mesaj = _t("Înscrierea nouă nu s-a putut salva. Mesajele tale sunt păstrate; încearcă din nou.")
		self.gata = True
		for dupa in self.dupa:
			dupa(self)


def _reinscrieProfil(b=None):
	"""New registration after losing old key, without deleting queue or responses.

	Local key remains: server can receive it with new id. Messages already in
	queue keep their original id and continue to be sent under that
	registration. Called on interface thread, after user confirmation.
	"""
	global _GENERATIE, _REVIZIE_ACORD
	b = _b(b)
	if not inscris(b) or (_STERGERE is not None and not _STERGERE.gata):
		return False, _t("Se verifică datele programului în fundal. Așteaptă puțin.")
	from Components.config import configfile, config, _octetiSetari, _scrieSigur
	vechi = (b.id.value, b.acord.value, b.public.value)
	b.id.value = identificatorNou()
	b.acord.value = oraUtc()
	b.public.value = ""
	try:
		# Separate from new id response, which can come with an empty list.
		raspunsuri = citesteRaspunsuri()
		arhiva = citesteJson(cale("raspunsuri-pastrate.json"), {}) or {}
		ids = [i for i in arhiva.get("inscrieri", []) if idValid(i)]
		if vechi[0] not in ids:
			ids.append(vechi[0])
		scrieJson(cale("raspunsuri-pastrate.json"), dict(raspunsuri, inscrieri=ids))
		_syncDosar(DOSAR)
		b.save()
		date = _octetiSetari(config.pickle())
		if not _scrieSigur(configfile.CONFIG_FILE, date):
			raise OSError("profile settings write")
		with open(configfile.CONFIG_FILE, "rb") as f:
			if f.read() != date:
				raise OSError("profile settings verification")
	except Exception:
		b.id.value, b.acord.value, b.public.value = vechi
		b.save()
		return False, _t("Înscrierea nouă nu s-a putut salva. Mesajele tale sunt păstrate; încearcă din nou.")
	_GENERATIE += 1
	_REVIZIE_ACORD += 1
	_ceruteAcum["acord"] = True
	_ceruteAcum["trimite"] = True
	_starea["cerere_raspunsuri"] = None
	_starea["numar_cand"] = None
	return True, _t("Înscrierea nouă este salvată. Mesajele tale sunt păstrate. Poți trimite din nou mesajul de pe forum.")


def cheieProfil():
	"""Receiver key for profile: made at first need, kept only in FOLDER/key (0600), never
	shown."""
	try:
		with open(cale("cheie"), "r", encoding="ascii") as f:
			c = f.read(129).strip()
	except FileNotFoundError:
		pass
	else:
		if not re.fullmatch(r"[0-9a-f]{64}", c):
			raise OSError("Invalid saved profile key")
		return c
	c = os.urandom(32).hex()
	try:
		scrieAtomic(cale("cheie"), c.encode("ascii"), 0o600)
		with open(cale("cheie"), "rb") as f:
			if f.read(129) != c.encode("ascii"):
				raise OSError("Profile key verification failed")
	except (OSError, IOError) as e:
		_jurnal("cheia profilului: %s" % e)
		raise
	return c


def corpProfil(ruta, b=None, **campuri):
	"""Body of a profile request (profile, profile-status, bind-code, bind, unbind)."""
	b = _b(b)
	corp = cuAmprenta({"v": PROTOCOL, "id": b.id.value, "cheie": cheieProfil()})
	corp.update(campuri)
	return corp


def contextProfil(b=None):
	"""Capture config on main, without disk access; workers receive plain data."""
	b = _b(b)
	server = b.server.value
	model, paza = _modelTinut()
	acord = {"v": PROTOCOL, "id": b.id.value, "nota": int(b.nota.value), "acord": b.acord.value or None,
		"feluri": bife(b), "model": model, "paza": paza, "ore": _oreTinute(), "limba": limba(),
		"nume": b.nume.value, "email": b.email.value}
	return {"server": server, "acord": acord, "generatie": _GENERATIE, "revizie": _REVIZIE_ACORD,
		"acord_cerut": bool(_ceruteAcum.get("acord"))}


def cerereProfilContext(ctx, ruta, posteaza=None, **campuri):
	"""Prepare an unstarted request using a main-thread snapshot, also for the forum."""
	acord = ctx["acord"]
	c = Cerere(ctx["server"], ruta, dict({"v": PROTOCOL, "id": acord["id"], "nota": acord["nota"]}, **campuri), posteaza)
	c.server = ctx["server"]
	c.acord = dict(acord)
	c.acord_cerut = ctx.get("acord_cerut", False)
	c.ruta = ruta
	c.generatie = ctx["generatie"]
	c.revizie = ctx["revizie"]
	return c


def cerereProfil(ruta, b=None, posteaza=None, **campuri):
	"""Starts request (on thread) and returns it; screen or page waits for .ready."""
	b = _b(b)
	if not inscris(b):
		return None
	c = cerereProfilContext(contextProfil(b), ruta, posteaza, **campuri)
	c.start()
	return c


def textProfil(profil, model_dorit=None):
	"""Describe the public profile and any preferred test model."""
	if not profil:
		text = _t("Nu apari public. Poți alege un nume public mai jos.")
	else:
		parti = []
		if profil.get("nume_public"):
			parti.append(_t("Apari public ca „%s”.") % profil["nume_public"])
		else:
			parti.append(_t("Nu apari public."))
		if profil.get("cont"):
			parti.append(_t("Legat de contul „%s” de pe forum.") % profil["cont"])
		text = " ".join(parti)
	if model_dorit and modelDoritValid(model_dorit):
		text += " " + _t("Modelul ales pentru test: %s.") % numeModelTest(model_dorit)
	return text


# ------------------------------------------------------------------ the model the tester wants to test (FAF1612P)
# AS971/AS1034: an anonymous Viper 4K tester asked to be listed for H9 COMBO. The wanted model is a separate, optional
# choice ("" = the detected model, as before). It goes to the server only on the `profil` route (key model_dorit), is
# kept there per receiver fingerprint (stays after a reinstall) and only changes what the public tester list shows.

_MODEL_DORIT = re.compile(r"\A[a-z0-9_]{1,40}\Z")
# keys of the catalog that are not satellite receivers
_FARA_TEST = ("hdspc",)


def modelDoritValid(text):
	return text == "" or bool(_MODEL_DORIT.match(text or ""))


def numeModelTest(cheie):
	"""Name of a machinebuild key in the list: the plain catalog key (the image has no catalog of model names; the
	public page shows the server catalog name)."""
	return cheie or ""


def modeleDeTest():
	"""[(machinebuild, name)] of the receivers in the image catalog (Components/HdsBoxInfoModele.py), sorted by name."""
	try:
		from Components import HdsBoxInfoModele as M
	except ImportError:
		try:
			import HdsBoxInfoModele as M
		except ImportError:
			return []
	chei = [k for k in M.MODELE if _MODEL_DORIT.match(k) and k not in _FARA_TEST]
	return sorted(((k, numeModelTest(k)) for k in chei), key=lambda r: r[1].lower())


def aplicaModelDorit(raspuns, b=None):
	"""Keeps hds_beta.model_dorit as the server has it (also after a reinstall: the server keeps it per fingerprint).
	An answer without the key (server older than FAF1612P) changes nothing. True when the answer had the key."""
	if not isinstance(raspuns, dict) or "model_dorit" not in raspuns:
		return False
	v = raspuns["model_dorit"]
	if v is None:
		v = ""
	if not isinstance(v, str) or not modelDoritValid(v):
		return False
	b = _b(b)
	if b.model_dorit.value != v:
		b.model_dorit.value = v
		salveaza(b)
	return True


def mesajRaspunsProfil(cerere):
	"""Message for user after a finished profile request."""
	if not cerereActuala(cerere):
		if getattr(cerere, "generatie", _GENERATIE) == _GENERATIE:
			return False, _t("Setările programului s-au schimbat între timp. Cererea nu mai este valabilă.")
		return False, _t("Cererea este de dinaintea ștergerii datelor și nu mai este valabilă.")
	if getattr(cerere, "eroare_profil", "") == "disc":
		return False, _t(CHEIE_DISC)
	if cerere.eroare or not cerere.cod:
		return False, _t("Serverul nu răspunde acum. Încearcă mai târziu.")
	if 200 <= cerere.cod < 300:
		return True, ""
	eroare = cerere.raspuns.get("eroare", "")
	if cerere.cod == 429:
		return False, _t("Prea multe încercări acum. Mai încearcă puțin mai târziu.")
	if eroare == "fara_acord":
		return False, _t("Serverul nu are încă acordul tău. Mai încearcă peste câteva minute.")
	if eroare == "cheie":
		return False, _t("Cheia profilului nu corespunde înscrierii. Deschide Forumul receptorului pentru a reface înscrierea; mesajele tale sunt păstrate.")
	# BTN1112A: any other unexpected response (and "nume_luat" of old servers): simple message, no steps for the human, and the team receives
	# a request by itself (message enters the usual queue, at most one per day for the same error)
	anuntaEchipaProfil(eroare or str(cerere.cod))
	return False, _t("Nu am putut salva acum. Am anunțat echipa și ne ocupăm noi; nu trebuie să faci nimic.")


def anuntaEchipaProfil(eroare, b=None):
	"""Automatic request to team when server responds something other than ok to a profile request. Once a day per error."""
	try:
		b = _b(b)
		zi = ziUtc(None)
		cheie = "%s|%s" % (zi, str(eroare)[:40])
		stare = citesteStare()
		if stare.get("profil_anuntat") == cheie:
			return False
		schimbaStare(lambda s: s.__setitem__("profil_anuntat", cheie))
		ok, _m = mesaj("greseala", "Profilul public nu s-a putut salva (raspuns server: %s). Cerere automata de la receptor." % str(eroare)[:40],
			"Beta tester > Aparitia publica", False, None, b)
		return ok
	except Exception as e:
		_jurnal("anuntaEchipaProfil: %s" % (e,))
		return False


# ------------------------------------------------------------------ boot on receiver

def limba():
	try:
		from Components.config import config
		return (config.osd.language.value or "")[:10]
	except Exception:
		return ""


_starea = {"contor": None, "es": None, "pornire_s": None, "model": None, "nume_model": "", "lucru": None,
	"mai_tarziu_pana": 0.0, "pornit_mono": None, "ultim_esantion": None, "intrebare_pana": 0.0, "sesiune": None,
	"timer": None, "activ": False, "abatere_s": 0, "auto_pana": 0.0, "jurnale_pornire": False, "numar": None,
	"numar_cand": None, "cerere_numar": None, "fir_model": None, "legare_forum": False, "email_forum": False,
	"cerere_raspunsuri": None, "raspunsuri_pornire": False, "raspunsuri_datorat": False, "de_anuntat": False,
	"stat_procesor": None}


def _modelTinut():
	m = _starea.get("model")
	if m:
		return m
	return "", {}


def _oreTinute():
	c = _starea.get("contor")
	return c.ore() if c else 0.0


def contor():
	if _starea["contor"] is None:
		_starea["contor"] = Contor()
	return _starea["contor"]


def numaraEcran(ecran):
	"""From Session.open (mytest.py): name of the open screen class, only while program is running."""
	if not _starea["activ"]:
		return
	try:
		nume = getattr(ecran, "__name__", None) or type(ecran).__name__
		contor().numaraEcran(str(nume))
	except Exception:
		pass


def ultimulEcranTitlu(sesiune=None):
	"""Title of the screen under the tester menu (completing "screen or function" from form)."""
	sesiune = sesiune or _starea.get("sesiune")
	try:
		for dlg, _arata in reversed(getattr(sesiune, "dialog_stack", []) or []):
			nume = type(dlg).__name__
			if nume.startswith("HdsBeta") or nume in ("Menu", "MenuDale", "InfoBar"):
				continue
			titlu = ""
			try:
				titlu = dlg.getTitle()
			except Exception:
				titlu = ""
			return textNume(titlu or nume, ECRAN_MAX)
	except Exception:
		pass
	return ""


def _stareTelevizor(sesiune):
	rez = {"standby": False, "bara_libera": False, "film": False, "inregistrare": False, "decalaj": False, "repornire": False}
	try:
		from Components.HdsRepornireHotarata import hotarata
		rez["repornire"] = hotarata()
	except Exception:
		pass
	try:
		from Screens import Standby
		rez["standby"] = Standby.inStandby is not None
	except Exception:
		pass
	try:
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		rez["bara_libera"] = bara is not None and sesiune.current_dialog is bara
		rez["decalaj"] = bool(getattr(bara, "timeshift_enabled", 0))
	except Exception:
		pass
	try:
		rez["inregistrare"] = bool(sesiune.nav.getRecordings())
	except Exception:
		pass
	try:
		ref = sesiune.nav.getCurrentlyPlayingServiceReference()
		rez["film"] = bool(ref is not None and ref.getPath())
	except Exception:
		pass
	return rez


# ------------------------------------------------------------------ how many beta testers this model has

NUMAR_PRIMA_S = 120
NUMAR_LA_S = 12 * 3600
NUMAR_VECHI_S = 6 * 3600


class CerereGet(threading.Thread):
	"""GET to server (public status: number of testers on model), on a thread: .ready, .code, .response."""

	def __init__(self, url, citeste=None):
		threading.Thread.__init__(self, name="hds-beta-stare")
		self.daemon = True
		self.url = url
		self.citeste = citeste or _citesteHttp
		self.gata = False
		self.cod = 0
		self.raspuns = {}

	def run(self):
		try:
			self.cod, octeti = self.citeste(self.url)
			self.raspuns = _json(octeti)
		except Exception as e:
			_jurnal("starea serverului: %s" % _mesajEroare(e))
		self.gata = True


def _citesteHttp(url, timp=TIMP_CERERE_S):
	from urllib.request import Request, urlopen
	r = urlopen(Request(url, headers={"User-Agent": "hdsatelit-receptor/1", "Accept": "application/json"}),
		timeout=timp)
	try:
		return r.getcode(), r.read(256 * 1024)
	finally:
		r.close()


def numarDinStare(raspuns, model):
	"""Number of model testers from the `stare` response; None when the response is not good (row does not appear)."""
	if not model or not isinstance(raspuns, dict):
		return None
	modele = raspuns.get("modele")
	if not isinstance(modele, dict):
		return None
	m = modele.get(model)
	if m is None:
		return 0
	n = m.get("testeri") if isinstance(m, dict) else None
	return n if isinstance(n, int) and 0 <= n < 1000000 else None


def textNumarModel(n, nume_model=""):
	"""Row with number of beta testers of the model, or "" (unknown number: row does not appear)."""
	if n is None:
		return ""
	if n == 0:
		return _t("Pe acest receptor nu e încă niciun beta tester. Vrei să fii primul?")
	nume = nume_model or _t("acest model")
	if n == 1:
		return _t("Pe %s este deja un beta tester.") % nume
	if n % 100 >= 20 or n % 100 == 0:
		return _t("Pe %s sunt deja %d de beta testeri.") % (nume, n)
	return _t("Pe %s sunt deja %d beta testeri.") % (nume, n)


def randNumar(b=None):
	"""Current row (from memory), or "". A registered tester does not receive "be the first" (server has not counted him yet):
	at zero, for him, the row is missing."""
	n = _starea.get("numar")
	if n == 0:
		try:
			if inscris(b):
				return ""
		except Exception:
			pass
	return textNumarModel(n, _starea.get("nume_model") or "")


def ceNumar(acum=None, vechime=NUMAR_VECHI_S, citeste=None):
	"""Starts number request if the known one is older than `vechime` (screen does not wait)."""
	acum = time.monotonic() if acum is None else acum
	model = _modelTinut()[0]
	if not model or _starea.get("cerere_numar") is not None:
		return
	cand = _starea.get("numar_cand")
	if cand is not None and acum - cand < vechime:
		return
	b = initConfig()
	c = CerereGet(adresaServer(b) + "stare?model=" + model, citeste)
	_starea["cerere_numar"] = c
	_starea["numar_cand"] = acum
	c.start()


def _culegeNumar():
	c = _starea.get("cerere_numar")
	if c is None or not c.gata:
		return
	_starea["cerere_numar"] = None
	n = numarDinStare(c.raspuns, _modelTinut()[0]) if 200 <= c.cod < 300 else None
	if n is not None or _starea.get("numar") is None:
		_starea["numar"] = n
	if 200 <= c.cod < 300 and isinstance(c.raspuns, dict):
		_starea["legare_forum"] = c.raspuns.get("legare_forum") is True
		_starea["email_forum"] = c.raspuns.get("email_forum") is True


# TODO 1860 b (Eduard 29.10.2026 16:26: "No internet? Send via QR code" should only appear if there really
# is no net): a short server test in the background with a time limit; result stored in PROBA_SERVER_S.
# The Beta tester menu row (and web card) appears only when the test fails.
PROBA_SERVER_S = 300
PROBA_SERVER_TIMP_S = 8


def probaServer(acum=None, citeste=None):
	"""Start server test if result is older than PROBA_SERVER_S (screen does not wait)."""
	acum = time.monotonic() if acum is None else acum
	c = _starea.get("cerere_proba")
	if c is not None:
		if c.gata:
			_starea["cerere_proba"] = None
			_starea["server_ok"] = 200 <= c.cod < 500
			_starea["server_ok_cand"] = acum
		return
	cand = _starea.get("server_ok_cand")
	if cand is not None and acum - cand < PROBA_SERVER_S:
		return
	model = _modelTinut()[0] or "proba"
	c = CerereGet(adresaServer(initConfig()) + "stare?model=" + model,
		citeste or (lambda url: _citesteHttp(url, PROBA_SERVER_TIMP_S)))
	_starea["cerere_proba"] = c
	_starea["server_ok_cand"] = acum
	c.start()


def serverFaraRaspuns():
	"""True only when the last server test failed (no network, no DNS, timeout, 5xx)."""
	c = _starea.get("cerere_proba")
	if c is not None and c.gata:
		probaServer()
	return _starea.get("server_ok") is False


def legareForum():
	"""BTN1112A (11.12.2026): no more QR code or 6-digit paths for account linking. The server links the same
	user's receivers automatically (same public name and e-mail from Beta tester), without any user steps."""
	return False


def emailForum():
	"""BTN1112A: no e-mail field for confirmation; the e-mail from Beta tester reaches the server and is sufficient."""
	return False


def _calculeazaModel():
	"""Model, guard, and model name, once, on a thread (guard reads small files, but not on the enigma2 thread)."""
	def lucru():
		model, paza = modelSiPaza()
		_starea["model"] = (model, paza)
	t = threading.Thread(target=lucru, name="hds-beta-model")
	t.daemon = True
	_starea["fir_model"] = t
	t.start()


def _pregatestePornirea(contor_viu):
	"""Read-only, no config or native objects on the worker."""
	rezultat = {"gata": False, "contor_viu": contor_viu, "generatie": _GENERATIE}
	_starea["citire_pornire"] = rezultat
	def lucru():
		try:
			rezultat["contor"] = Contor(contor_viu.cale)
			rezultat["pornire_s"] = _sus()
			# STR0112A: wait time written before reboot (stare.json "reia_la"), read here as well.
			rezultat["asteptare"] = (time.monotonic(), asteptareStare(implicit=0))
			rezultat["transport_amanat"] = citesteStare().get("reia_motiv") == "transport"
			rezultat["model"] = modelSiPaza()
		except Exception as e:
			rezultat["eroare"] = type(e).__name__
		finally:
			rezultat["gata"] = True
	try:
		_thread.start_new_thread(lucru, ())
	except Exception:
		_starea["citire_pornire"] = None
		_starea["reia_pornire"] = contor_viu
		_jurnal("pornirea testerilor: citirea pe fir se reia la urmatorul tic")


def _adunaContor(viu, vechi):
	viu.secunde += vechi.secunde
	viu.zapuri += vechi.zapuri
	viu.inregistrari += vechi.inregistrari
	for nume, nr in vechi.ecrane.items():
		if nume in viu.ecrane or len(viu.ecrane) < ECRANE_MAX:
			viu.ecrane[nume] = viu.ecrane.get(nume, 0) + nr


def _culegePornirea():
	"""Aggregate only on the interface the old counter with events that occurred in the meantime."""
	rezultat = _starea.get("citire_pornire")
	if rezultat is None:
		return True
	if not rezultat["gata"]:
		return False
	_starea["citire_pornire"] = None
	viu = rezultat["contor_viu"]
	if rezultat["generatie"] == _GENERATIE and viu is _starea.get("contor"):
		vechi = rezultat.get("contor")
		if vechi is not None:
			_adunaContor(viu, vechi)
		_starea["pornire_s"] = rezultat.get("pornire_s")
		if "asteptare" in rezultat:
			cand, secunde = rezultat["asteptare"]
			_starea["mai_tarziu_pana"] = max(_starea["mai_tarziu_pana"], cand + secunde)
		_starea["transport_amanat"] = rezultat.get("transport_amanat", False)
		if "model" in rezultat:
			_starea["model"] = rezultat["model"]
	if rezultat.get("eroare"):
		_jurnal("pornirea testerilor: %s" % rezultat["eroare"])
	timer = _starea.get("timer")
	if timer is not None:
		timer.start(TIC_S * 1000, False)
	return True


# ------------------------------------------------------------------ daily automatic sending

ORA_AUTO = 3
FEREASTRA_AUTO_S = 3 * 3600
ABATERE_AUTO_S = 120 * 60
AUTO_MINIM_S = 20 * 3600
AUTO_PIERDUT_S = 26 * 3600
AUTO_PORNIRE_MIN_S = 300
AUTO_PORNIRE_MAX_S = 35 * 60
AUTO_AMANARE_S = 600
BLOCURI_OPKG = ("/run/opkg.lock", "/var/lib/opkg/lock", "/tmp/opkg.lock")


def opkgLucreaza(blocuri=BLOCURI_OPKG):
	return any(os.path.exists(c) for c in blocuri)


def secundaZilei(acum_utc=None):
	t = time.localtime(time.time() if acum_utc is None else acum_utc)
	return t.tm_hour * 3600 + t.tm_min * 60 + t.tm_sec


def autoDatorat(ultim_auto, acum_utc, sus_s, abatere_s, secunda=None):
	"""Is the daily send due now? In the quiet window (ORA_AUTO + deviation, at most FEREASTRA_AUTO_S), at
	least AUTO_MINIM_S from the last one; or, over AUTO_PIERDUT_S (receiver off at night), at boot, after
	AUTO_PORNIRE_MIN_S + deviation (at most AUTO_PORNIRE_MAX_S)."""
	secunda = secundaZilei(acum_utc) if secunda is None else secunda
	trecut = acum_utc - float(ultim_auto or 0)
	if trecut < AUTO_MINIM_S:
		return False
	start = ORA_AUTO * 3600 + abatere_s % ABATERE_AUTO_S
	if start <= secunda < ORA_AUTO * 3600 + FEREASTRA_AUTO_S:
		return True
	pornire = AUTO_PORNIRE_MIN_S + abatere_s % (AUTO_PORNIRE_MAX_S - AUTO_PORNIRE_MIN_S)
	return trecut >= AUTO_PIERDUT_S and sus_s >= pornire


def textUltimaTrimitere(secunde, acum=None):
	""""Last send: today, 04:12" / "yesterday, 04:12" / date; "" if nothing has been sent."""
	if not secunde:
		return _t("Ultima trimitere: încă nimic.")
	acum = time.time() if acum is None else acum
	t = time.localtime(secunde)
	azi = time.localtime(acum)
	ora = time.strftime("%H:%M", t)
	if (t.tm_year, t.tm_yday) == (azi.tm_year, azi.tm_yday):
		return _t("Ultima trimitere: azi, %s") % ora
	ieri = time.localtime(acum - 86400)
	if (t.tm_year, t.tm_yday) == (ieri.tm_year, ieri.tm_yday):
		return _t("Ultima trimitere: ieri, %s") % ora
	return _t("Ultima trimitere: %s") % time.strftime("%Y-%m-%d %H:%M", t)


def randUltimaTrimitere():
	dosar, generatie, secunde = _ULTIMA_TRIMITERE
	return textUltimaTrimitere(secunde if dosar == DOSAR and generatie == _GENERATIE else None)


def trimiteAcum():
	""""Send now": all checked types queued immediately, then send."""
	b = initConfig()
	if not inscris(b):
		return False, _t("Nu ești înscris în programul de beta testeri.")
	_ceruteAcum["culegere"] = True
	_ceruteAcum["trimite"] = True
	_starea["mai_tarziu_pana"] = 0.0
	return True, _t("Se adună datele bifate și pleacă îndată ce receptorul are internet.")


# ------------------------------------------------------------------ start, tick, stop

def porneste(sesiune):
	"""From mytest.py, at boot: counter, question, collection, and send, on a one-minute eTimer."""
	b = initConfig()
	_sondajSistem.anuleaza()
	_starea['ultim_esantion'] = _starea['stat_procesor'] = None
	_starea["ciclu_transport"] = _starea.get("ciclu_transport", 0) + 1
	_starea["transport_amanat"] = False
	_starea["transport_verifica_la"] = 0.0
	_starea["sesiune"] = sesiune
	_starea["contor"] = Contor(citire=False)
	_starea["es"] = Esantioane()
	_starea["pornit_mono"] = time.monotonic()
	_starea["pornire_s"] = None
	_starea["activ"] = bool(b.activ.value)
	_starea["abatere_s"] = int.from_bytes(os.urandom(4), "big")
	_pregatestePornirea(_starea["contor"])
	try:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(tic)
		t.start(100, False)
		_starea["timer"] = t
	except Exception as e:
		_jurnal("pornirea: %s" % e)
		return
	try:
		from enigma import iPlayableService
		sesiune.nav.event.append(lambda ev: _laEveniment(ev, iPlayableService.evStart))
		sesiune.nav.record_event.append(_laInregistrare)
	except Exception as e:
		_jurnal("numaratoarea canalelor: %s" % e)


def _laEveniment(ev, ev_start):
	if ev == ev_start and _starea["activ"]:
		contor().zapuri += 1


def _laInregistrare(serviciu, ev):
	try:
		from enigma import iRecordableService
		if ev == iRecordableService.evStart and _starea["activ"]:
			contor().inregistrari += 1
	except Exception:
		pass


def opreste():
	"""From mytest.py, on interface exit: counter written (only if the program still writes it)."""
	_sondajSistem.anuleaza()
	_starea["ciclu_transport"] = _starea.get("ciclu_transport", 0) + 1
	_starea["transport_amanat"] = False
	try:
		b = initConfig()
		c = _starea.get("contor")
		if c is None or not (b.intrebare.value == "" or b.activ.value):
			return
		citire = _starea.get("citire_pornire")
		if citire is not None:
			if not _culegePornirea():
				# On exit, saving is a barrier: counter reading also finishes,
				# without waiting for the model or other boot data.
				if citire.get("generatie", _GENERATIE) == _GENERATIE and citire.get("contor_viu", c) is c:
					vechi = citire.get("contor")
					_adunaContor(c, vechi if vechi is not None else Contor(c.cale))
				_starea["citire_pornire"] = None
		if _starea.pop("reia_pornire", None) is c:
			_adunaContor(c, Contor(c.cale))
		c.scrie()
	except Exception as e:
		_jurnal("oprirea: %s" % e)


def _reporniri():
	try:
		from Components import HdsPaznic
		r = HdsPaznic.stare().get("reporniri")
		return int(r) if r is not None else None
	except Exception:
		return None


def tic(acum=None):
	"""At one minute, on the enigma2 thread."""
	try:
		_tic(acum)
	except Exception as e:
		_jurnal("tic: %s" % e)


def _tic(acum=None):
	if _starea.get("reia_pornire") is not None:
		contor_viu = _starea.pop("reia_pornire")
		_pregatestePornirea(contor_viu)
	if _starea.get("citire_pornire") is not None:
		_culegePornirea()
		return
	b = initConfig()
	if not _reiaStergerea(b):
		return
	acum = time.monotonic() if acum is None else acum
	sesiune = _starea.get("sesiune")
	stare_tv = _stareTelevizor(sesiune) if sesiune is not None else {"standby": True}
	c = contor()
	c.tic(stare_tv.get("standby"), acum)
	_starea["activ"] = bool(b.activ.value)
	pornit = _starea["pornit_mono"] or acum
	# counter: at 15 minutes until the question, then at 60 only while the program is running.
	if b.intrebare.value == "":
		if c.trebuieScris(SCRIERE_PANA_LA_INTREBARE_S, acum):
			c.scrieInFundal(acum)
	elif b.activ.value and c.trebuieScris(SCRIERE_DUPA_S, acum):
		c.scrieInFundal(acum)
	# number of model testers: 2 minutes after boot, then every 12 hours (in memory only).
	_culegeNumar()
	if acum - pornit >= NUMAR_PRIMA_S:
		ceNumar(acum, NUMAR_LA_S)
	# the question
	if trebuieIntrebat(b, c) and acum >= _starea["intrebare_pana"]:
		if potIntreba(stare_tv):
			_intreaba(sesiune)
		else:
			_starea["intrebare_pana"] = acum + REINCERCARE_INTREBARE_S
	_culegeRezultate(b)
	if not b.activ.value or not idValid(b.id.value):
		if not coadaGoala() and acum >= _starea["mai_tarziu_pana"] and _starea["lucru"] is None:
			_pornesteLucru(b, (), acord=False)
		return
	# samples of "system" type; CPU busy from the difference in /proc/stat compared to the previous tick (one reading
	# kept here, not in Samples, which restarts at every send; older than FEREASTRA_PROCESOR_S is not used).
	_sondajSistem.cere(acum, b.id.value)
	if notaVeche(b):
		# nothing leaves; new note announcement, when the user is watching TV (once a day).
		if acum - pornit >= NOTA_ANUNT_DUPA_S and potIntreba(stare_tv) and anuntNotaDatorat(b):
			_anuntaNota(sesiune)
		return
	if inscris(b):
		_verificaRaspunsuri(b, acum, pornit, stare_tv, sesiune)
	# agreement resent at the first hour (for those who signed up themselves before one hour).
	if not b.acord_ora.value and c.secunde >= ORA_S:
		b.acord_ora.value = True
		salveaza(b)
		_ceruteAcum["acord"] = True
	if _starea["lucru"] is not None:
		return
	sarcini = []
	auto_zilnic = False
	if _ceruteAcum.pop("culegere", False):
		sarcini = list(FELURI)
	elif b.automat.value and acum >= _starea["auto_pana"]:
		ocupat = stare_tv.get("inregistrare") or opkgLucreaza()
		sus_s = acum - pornit
		if not _starea["jurnale_pornire"] and sus_s >= PRIMA_CULEGERE_S:
			# after an interface crash or a failed update: new logs, immediately.
			if ocupat:
				_starea["auto_pana"] = acum + AUTO_AMANARE_S
			else:
				_starea["jurnale_pornire"] = True
				sarcini.append("jurnale")
		elif autoDatorat(citesteStare().get("ultim_auto"), time.time(), sus_s, _starea["abatere_s"]):
			if ocupat:
				_starea["auto_pana"] = acum + AUTO_AMANARE_S
			else:
				sarcini = list(FELURI)
				auto_zilnic = True
	acord = _ceruteAcum.pop("acord", False)
	trimite = _ceruteAcum.pop("trimite", False) or acum >= _starea["mai_tarziu_pana"]
	if (not sarcini and not acord and not trimite and inscris(b) and _starea.get("transport_amanat") and
			acum >= _starea.get("transport_verifica_la", 0.0)):
		_starea["transport_verifica_la"] = acum + TRANSPORT_PROBA_S
		_pornesteLucru(b, (), trimite=False, verifica_transport=True)
		return
	if sarcini or acord or (trimite and not coadaGoala()):
		# collection after a reboot or daily collection queues packets, but does not send while waiting.
		_pornesteLucru(b, sarcini, acord=acord, auto_zilnic=auto_zilnic, trimite=trimite or acord)


def _pornesteLucru(b, sarcini, acord=False, auto_zilnic=False, trimite=True, verifica_transport=False):
	c = contor()
	model = _starea.get("model") or ("", {})
	inst = instantaneu(b, c, model[0], model[1], versiuneImagine(), limba())
	es = utilizare = None
	if "sistem" in sarcini:
		es = _starea["es"]
		_starea["es"] = Esantioane()
	if "utilizare" in sarcini:
		utilizare = c.utilizare()
		c.zeroUtilizare()
	if _starea.get("model") is None:
		inst["model"], inst["paza"] = "", {}
	lucru = Lucru(inst, sarcini, trimite, es, utilizare, _starea["pornire_s"], _reporniri(), acord=acord,
		auto_zilnic=auto_zilnic)
	lucru.verifica_transport = verifica_transport
	_starea["lucru"] = lucru
	lucru.start()


def _culegeRezultate(b):
	lucru = _starea.get("lucru")
	if lucru is None or lucru.is_alive():
		return
	_starea["lucru"] = None
	if not cerereActuala(lucru):
		return
	if getattr(lucru, "verifica_transport", False) and lucru.ciclu_transport != _starea.get("ciclu_transport", 0):
		return
	_starea["transport_amanat"] = getattr(lucru, "transport_amanat", False)
	_starea["transport_verifica_la"] = getattr(lucru, "transport_verifica_la", time.monotonic() + TRANSPORT_PROBA_S)
	if getattr(lucru, "plecate", 0):
		_starea["raspunsuri_datorat"] = True
	if lucru.mai_tarziu:
		# wait time written by Send in stare.json (increasing or up to the day limit), brought by the thread.
		cand, secunde = getattr(lucru, "asteptare", None) or (time.monotonic(), None)
		_starea["mai_tarziu_pana"] = cand + (REINCERCARE_S if secunde is None else secunde)
	for fel, valoare in lucru.rezultate:
		if fel == "model":
			_starea["model"] = valoare
		elif fel == "nota_veche":
			b.nota.value = 0
			salveaza(b)
		elif fel == "fara_acord":
			_ceruteAcum["acord"] = True
		elif fel == "acord_trimis":
			# number of model testers requested again, now that the server has the agreement.
			_starea["numar_cand"] = None


def _verificaRaspunsuri(b, acum, pornit, stare_tv, sesiune):
	"""Team responses (and the message written first by the team) requested at contacts that occur anyway: once
	at PRIMA_CULEGERE_S after boot and after every send with packets sent, without another clock. What is new and unseen
	appears in a window only once (announced, in raspunsuri.json: not even after a reboot), only over live TV;
	otherwise, it waits for the next tick. Then it remains in the Team Responses list."""
	c = _starea.get("cerere_raspunsuri")
	if c is not None:
		if not c.gata:
			return
		_starea["cerere_raspunsuri"] = None
		if cerereActuala(c) and 200 <= c.cod < 300 and isinstance(c.raspuns, dict):
			tineRaspunsulCererii(c)
			_starea["de_anuntat"] = bool(deAnuntat())
	elif _starea["raspunsuri_datorat"] or (not _starea["raspunsuri_pornire"] and acum - pornit >= PRIMA_CULEGERE_S):
		_starea["raspunsuri_pornire"] = True
		_starea["raspunsuri_datorat"] = False
		c = Cerere(adresaServer(b), "raspunsuri", corpRaspunsuri(b))
		_starea["cerere_raspunsuri"] = c
		c.start()
		return
	if _starea["de_anuntat"] and sesiune is not None and potIntreba(stare_tv):
		_starea["de_anuntat"] = False
		_anuntaRaspunsuri(sesiune)


def _anuntaRaspunsuri(sesiune):
	"""Window with new responses; announced is written beforehand (a screen crash does not repeat it at one minute)."""
	noi = deAnuntat()
	if not noi:
		return
	marcheazaAnuntate()
	titlu = _t("Mesaj de la echipă") if any(m.get("fel") == FEL_ECHIPA for m, _rs in noi) else _t("Răspunsurile echipei")
	try:
		from Screens.HdsBetaTester import HdsBetaText
		sesiune.open(HdsBetaText, titlu, textAnunt(noi))
	except Exception as e:
		_jurnal("fereastra raspunsurilor: %s" % e)


def _intreaba(sesiune):
	"""Yes/No question, only once. Answer written immediately; Yes opens the agreement screen. With the number
	of model testers, when known (otherwise without its row)."""
	b = initConfig()
	b.intrebare.value = "pusa"
	salveaza(b)
	text = textIntrebare()
	rand = randNumar()
	if rand:
		text += " " + rand
	try:
		from Screens.MessageBox import MessageBox
		sesiune.openWithCallback(_dupaIntrebare, MessageBox, text, MessageBox.TYPE_YESNO, default=True)
	except Exception as e:
		_jurnal("intrebarea: %s" % e)


def _anuntaNota(sesiune):
	"""New note announcement on screen; day is written beforehand (a screen crash does not repeat it at one minute)."""
	amanaAnuntNota()
	try:
		from Screens.HdsBetaTester import HdsBetaNotaNoua
		sesiune.open(HdsBetaNotaNoua)
	except Exception as e:
		_jurnal("anuntul notei noi: %s" % e)


def _dupaIntrebare(raspuns):
	raspundeIntrebarii(bool(raspuns))
	if raspuns:
		try:
			from Screens.HdsBetaTester import HdsBetaAcord
			_starea["sesiune"].open(HdsBetaAcord)
		except Exception as e:
			_jurnal("ecranul acordului: %s" % e)
