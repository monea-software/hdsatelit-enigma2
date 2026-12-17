# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# lansator.py: pornirea, predarea ecranului si a telecomenzii, si oprirea navigatorului web (/usr/bin/hds-navigator,
# pachetul separat hds-navigator, WPE WebKit). Nimic de aici nu ruleaza la pornirea receptorului: modulul se importa
# abia la prima chemare, iar procesul navigatorului traieste numai cat e deschis.
#
# Protocolul cu lansatorul (hds-navigator.c): comenzi pe intrarea standard, cate una pe rand; randuri „HDS-NAV ...” pe
# iesire. Textele din pagina si cele scrise de om trec numai in base64 si nu se scriu in jurnal (nici adresele).
#
# Predarea ecranului:
#   1. lansatorul porneste --ascuns: deseneaza in memorie, enigma2 arata ecranul de progres;
#   2. la „PRIMA-PAGINA”: eRCInput.lock(), fbClass.lock(), apoi „arata” (lansatorul apuca /dev/input/event* si scrie
#      pe /dev/fb0);
#   3. o fereastra a enigma2 peste navigator (tastatura, intrebari, meniul navigatorului): „ascunde”, se asteapta
#      „ASCUNS” (lansatorul a eliberat telecomanda), apoi unlock pe amandoua si redesenarea; la sfarsit iar lock si
#      „arata”;
#   4. la inchidere: „iesire”, apoi SIGTERM si SIGKILL pe grupul de procese daca nu iese; lacatele se ridica la
#      sfarsitul procesului (sau imediat, daca a cazut). Cat un film al paginii tine decodorul placii (NAV11,
#      ascultatorul.laDecodorTinut), semnalele asteapta intai eliberarea lui (OPRIRE_FILM_S, decodorEliberat).
# Cu marginile ecranului puse de om, odata cu lacatul pe fb0 stratul grafic trece pe tot ecranul, iar la ridicarea
# lacatului marginile se pun la loc (Navigator._osdPlin, 0.7.8).
# Tastele care ajung la enigma2 cat navigatorul e pe ecran (telecomanda din interfata web, tastatura emulatorului)
# se prind cu o legatura pe toate tastele si se trimit lansatorului („tasta <cod> <1|0|2>”).
#
# Stratul lansatorului: peste pagina lansatorul deseneaza singur chenarul pe selectie (--chenar, setarea „Chenarul pe
# selecție”) si textele de ajutor de jos (TEXTE_STRAT, traduse aici si date cu --text cheie=base64), fiindca enigma2 nu
# poate desena cat navigatorul are ecranul. Scrisul: OK pe un camp de text sau TEXT deschid tastatura enigma2.
# Indicatorul (mouse din sageti): ALBASTRU sau meniul navigatorului il pornesc si il opresc (randul „INDICATOR 1|0”).
# Stilul chenarului (0.2.7): culoarea, forma, grosimea si pulsul alese de om pleaca la pornire ca
# --chenar-culoare/-forma/-grosime/-puls, numai cele care difera de fabrica (cu setarile din fabrica linia de comanda e
# cea de dinainte), iar cat navigatorul e deschis cu comanda "chenar <0|1> <culoare> <forma> <grosime> <puls>"
# (schimbaChenar: dupa Setari navigator din meniul navigatorului si dupa pagina web /browser); raspunsul "CHENAR ...".
#
# Fara ecran de tip framebuffer (emulatorul SDL: fbClass.getInstance() e None) nu se pune niciun lacat; lansatorul
# deseneaza in memorie, iar toate tastele trec prin legatura de mai sus.
#
# MOD_HBBTV (aplicatia HbbTV a canalului, pornita la ROSU de Components/HdsHbbtvPornire.py): lansatorul porneste cu
# --hbbtv (fundal transparent, User-Agent-ul cu partea HbbTV, tastele ca la HbbTV) si fara --intrare, deci fara
# EVIOCGRAB; enigma2 nu pune eRCInput.lock, numai lacatul pe fb0, iar tastele le imparte ascultatorul (HdsHbbtvPornire),
# nu legatura de aici. Ferestrele cerute de pagina (alert, confirm, <select>, autentificare) se refuza: peste aplicatie
# nu se deschide nimic. Setarile marirea si literele nu se aplica (aplicatiile sunt facute pe 1280x720). Cu
# hbbtv["utilizator"] lansatorul coboara pe acel utilizator fara root dupa deschiderea lui /dev/fb0 (--utilizator).
# Stratul HbbTV: lansatorul pune in pagina obiectele OIPF (hds-hbbtv.js) si spune "HBBTV strat 1"; atunci
# prima pagina ramane ascunsa (aplicatia porneste ascunsa, ETSI TS 102 796 cap. 6.2.2.4) pana cand ascultatorul cere
# reia() la Application.show(). Randurile "HBBTV <comanda> ..." (cererile paginii) merg la ascultator (laHbbtv); starea
# spre pagina pleaca prin hbbtvParte (tinuta de lansator pentru documentele urmatoare) si hbbtvEv (un eveniment);
# starea de pornire (partile mici) vine cu stare_hbbtv si pleaca pe linia de comanda (--hbbtv-parte). Scriptul stratului
# e cel din acest pachet (CALE_HBBTV_JS, --hbbtv-js), cand exista; altfel cel al navigatorului.
# Din hds-navigator 0.6.0: vizibil(da) ascunde pagina fata de WebKit (aplicatia pornita automat si inca nevazuta
# nu deseneaza); cedeaza() opreste pe loc (opresteAcum) o asemenea aplicatie cand alt navigator vrea locul. Fereastra
# video o muta ascultatorul (HdsHbbtvPornire), nu lansatorul.
#
# MOD_CAM (0.2.8): cand interfata camului cere utilizator si parola inainte de prima pagina si
# ecranul raspunde singur cu datele de pe receptor (intrare_cam.py), continuaIncarcarea() lasa navigatorul ascuns pana la
# prima pagina (ecranul de progres ramane), in loc de reia(), care i-ar da ecranul inainte sa aiba ce arata.
#
# JURNALUL ERORILOR (JURNAL_ERORI, /home/root/logs/hds-navigator.log): la o oprire cu eroare, ultimele randuri ale
# iesirii de erori si ultimele stari HDS-NAV, curatate (curata_rand, stare_scurta), cu codul de iesire si motivul;
# rotit in .1 peste JURNAL_OCTETI_MAX. Se vede in Jurnalele sistemului (televizor si web).
#
# MOD_APLICATIE (0.7.5, meniul „Aplicații”, Components/HdsAplicatii.py): o scurtatura pe tot ecranul (YouTube pentru
# televizor si altele). Pagina vede LATIME_CSS (1280) de puncte pe tot ecranul, fara margini, fara chenar, fara mariri si
# fara litere minime (siturile de televizor sunt facute pe 1280x720). Lansatorul NU primeste --intrare, deci nu apuca
# telecomanda, iar enigma2 nu pune eRCInput.lock (numai lacatul pe fb0): toate tastele trec prin legatura de mai sus si
# prin harta aplicatiei (HdsAplicatii.tastaPentruNavigator): Inapoi ajunge ca Escape, culorile si MENU nu ajung la
# navigator, volumul ramane la enigma2, EXIT revine un pas. Agentul (--agent intreg sau --agent-adaugat) si scriptul tastelor
# (--script) vin din scurtatura (aplicatie["argumente"]); programul poate fi alt motor (aplicatie["program"], de pilda
# /usr/bin/hds-chromium, cu acelasi protocol). Profilul e al aplicatiei (dosar_date), separat de al navigatorului.
#
# MOUSE-UL (0.7.7): un mouse pus in receptor ramane al enigma2 si cat navigatorul are ecranul (faraMouse: lansatorul nu
# apuca mouse-urile simple; eRCInput lasa evenimentele mouse-ului sa treaca si cu lacatul pus, lib/driver/rc.cpp), iar
# Components/HdsMouseUsb.py le da ecranului (HdsNavigatorEcran.hdsMouseMiscare / hdsGestMouse), care le trimite aici
# (Navigator.mouse): miscarea porneste indicatorul lansatorului (sageata desenata de el, ca la ALBASTRU) si il muta
# ("indicator-la"), clicul stanga = apasare si eliberare acolo ("tasta 352 1/0", clic in pagina), rotita = sagetile
# SUS/JOS (navigarea paginii, indicatorul oprit), clicul dreapta = Inapoi. Indicatorul pornit de mouse se opreste singur
# dupa MOUSE_ASCUNDE_MS fara mouse si la prima sageata a telecomenzii, ca sagetile sa mearga iar pe selectie. Clicurile
# din panoul web (/api/mouse) trec pe acelasi drum. Comenzile exista in lansator din 0.4.0, deci merge si cu binarul de
# acum. In modul HbbTV mouse-ul nu se trimite (aplicatiile HbbTV se folosesc cu tastele).
#
# Modulul nu importa enigma2 la incarcare: tot ce tine de enigma2 trece prin Mediu, inlocuit la probele de pe PC.

import base64
import codecs
import collections
import json
import os
from Components.HdsResursePC import pePC
import re
import signal
import threading
import time

CALE_LANSATOR = "/usr/bin/hds-navigator"


def decodorChromium(program):
	# The package writes this marker only after installing the native decoder renderer.
	return program == "/usr/bin/hds-chromium" and os.path.isfile("/usr/lib/hdsatelit-browser/DECODOR-PLACA")
# libjpeg-turbo, pe care e construit WebKit; ldconfig (rulat de scripturile de instalare ale pachetelor, de pilda la o
# actualizare prin opkg) poate lega libjpeg.so.62 de libjpeg9b.so a producatorului (acelasi SONAME, alta versiune), iar
# navigatorul cade la prima poza JPEG (HbbTV pe SAT.1 Gold). enigma2.sh pune legatura la loc la fiecare
# pornire a interfetei; aici se pune si inaintea fiecarui navigator, pentru timpul dintre o actualizare si repornire.
DOSAR_BIBLIOTECI = "/usr/lib"
LEGATURA_JPEG = "libjpeg.so.62"


def jpegBun(dosar=DOSAR_BIBLIOTECI):
	"""Pune legatura libjpeg.so.62 pe libjpeg-turbo (libjpeg.so.62.<x>, fisier adevarat), daca arata in alta parte.
	True cand a schimbat ceva; nu arunca."""
	try:
		legatura = os.path.join(dosar, LEGATURA_JPEG)
		if not os.path.islink(legatura):
			return False
		bun = None
		for nume in sorted(os.listdir(dosar)):
			cale = os.path.join(dosar, nume)
			if nume.startswith(LEGATURA_JPEG + ".") and os.path.isfile(cale) and not os.path.islink(cale):
				bun = nume
		if bun is None or os.readlink(legatura) == bun:
			return False
		nou = legatura + ".hds-nou"
		if os.path.lexists(nou):
			os.unlink(nou)
		os.symlink(bun, nou)
		os.replace(nou, legatura)
		_jurnal("libjpeg.so.62 pus inapoi pe %s" % bun)
		return True
	except Exception as e:
		_jurnal("libjpeg.so.62: %s" % e.__class__.__name__)
		return False


# YTV0412A (AS435, Vu+ Solo4K 0.8.0, YouTube pentru televizor ramas la "Chargement"): pagina alegea VP9 fiindca WebKit il
# stie prin decodorul din procesor, dar placa n-are VP9 si decodarea in procesor cadea. Codecurile pe care decodorul placii
# nu le ia se afla din sablonul caps al sink-ului dvbvideosink (sirul construit cu #ifdef pentru fiecare placa, acelasi la
# care quirk-ul hdsdvb al WebKit-ului opreste decodebin3), nu dintr-o lista de modele: pe pachetele construite (04.12.2026)
# VP9 lipseste pe Vu+ Solo4K, Vu+ Duo2 si ZGEMMA H8.2H Plus (si pe Vu+ Solo SE, dupa OE-Alliance), AV1 pe toate. Lista
# ajunge in pagina ca window.hdsCodecuriFaraPlaca, prin scriptul --script (pus de hds-navigator inaintea lui
# hds-video-fallback.js), iar hds-video-fallback.js le refuza pe paginile YouTube. Sink lipsa sau sablon negasit: None,
# nimic schimbat.
CALE_SINK_VIDEO = "/usr/lib/gstreamer-1.0/libgstdvbvideosink.so"
SABLON_SINK = b"video/mpeg, mpegversion"        # inceputul sablonului caps al dvbvideosink
CODECURI_PAGINA = (("vp9", b"video/x-vp9"), ("av1", b"video/x-av1"))
CALE_SCRIPT_PAGINA = "/tmp/hds-navigator-script.js"
_codecuri_placa = {}


def codecuriFaraPlaca(cale=None):
	"""Numele din CODECURI_PAGINA pe care sablonul dvbvideosink nu le are (["vp9", "av1"] pe Vu+ Solo4K, ["av1"] pe
	SF8008), sau None fara sink ori fara sablon. Fisierul se citeste o data (cheia: calea, marimea si data lui)."""
	cale = cale or CALE_SINK_VIDEO
	try:
		st = os.stat(cale)
		cheie = (cale, st.st_size, int(st.st_mtime))
		if cheie not in _codecuri_placa:
			with open(cale, "rb") as f:
				date = f.read()
			sabloane = []
			i = date.find(SABLON_SINK)
			while i >= 0:
				j = date.find(b"\0", i)
				j = len(date) if j < 0 else j
				sabloane.append(date[i:j])
				i = date.find(SABLON_SINK, j)
			fara = [nume for nume, caps in CODECURI_PAGINA if not any(caps in s for s in sabloane)] if sabloane else None
			_codecuri_placa.clear()
			_codecuri_placa[cheie] = fara
		return _codecuri_placa[cheie]
	except (IOError, OSError) as e:
		if os.path.exists(cale):
			_jurnal("codecurile placii: %s" % e.__class__.__name__)
		return None


def scriptCodecuri(fara, script_aplicatie=""):
	"""Textul scriptului --script: randul cu codecurile refuzate pe YouTube, apoi scriptul aplicatiei (harta tastelor)."""
	return "window.hdsCodecuriFaraPlaca = %s;\n%s" % (json.dumps(list(fara)), script_aplicatie or "")


PREFIX = "HDS-NAV "
PARTI_LINIE = ("app", "canal", "config", "programe", "taste")   # partile starii HbbTV puse pe linia de comanda

# Jurnalul erorilor navigatorului: la o oprire cu eroare (caderea, termenele, blocarea, memoria, pagina neincarcata)
# se scriu ultimele randuri ale iesirii de erori (stderr: WebKit, GLib, randurile HDS-NAV de eroare) si ultimele stari
# HDS-NAV, cu codul de iesire si motivul. Inainte, iesirea de erori se arunca si codul ajungea numai pe /dev/console
# (diagnoza SAT.1 Gold a cerut reluari de mana). Fiecare rand trece prin curata_rand (fara adrese, chei, e-mailuri,
# siruri lungi, IP-uri); adresa paginii nu se scrie niciodata. Fisierul sta in dosarul jurnalelor, deci il arata
# Jurnalele sistemului pe televizor si in interfata web; cel mult JURNAL_OCTETI_MAX, apoi trece in <nume>.1 (unul
# singur vechi), cel mult JURNAL_PE_PORNIRE blocuri de la o pornire a enigma2 (memoria interna).
JURNAL_ERORI = "/home/root/logs/hds-navigator.log"
JURNAL_OCTETI_MAX = 32 * 1024
JURNAL_RANDURI_ERORI = 40
JURNAL_RANDURI_STARI = 20
JURNAL_PE_PORNIRE = 30
_jurnal_scrise = [0]
# Erorile paginii in modul HbbTV (0.7.5; HbbTV TVP „Trwa wczytywanie”, forum 1148, asistenta 937119): randurile
# „hds-navigator: pagina: ...” (exceptiile JavaScript, promisiunile respinse, console.error, scripturile care nu s-au
# incarcat) se scriu in jurnalul erorilor si cand aplicatia merge mai departe sau se inchide normal (EXIT), nu numai la o
# oprire cu eroare: la ERORI_PAGINA_DUPA_MS dupa prima eroare nescrisa (randurile venite deodata intra in acelasi bloc),
# fara plafon de blocuri cat merge aplicatia, plus cele ramase la inchidere. Asa asistenta le vede cat
# aplicatia e inca pe ecran. Blocul spune si aplicatia (schema, gazda si calea adresei de pornire, fara parametri).
PREFIX_EROARE_PAGINA = "hds-navigator: pagina: "
ERORI_PAGINA_DUPA_MS = 3000
# Rafalele se scriu in loturi de JURNAL_RANDURI_ERORI, inclusiv mijlocul lor.
# Blocurile cu erorile paginii au numaratoarea lor, separata de JURNAL_PE_PORNIRE (bugetul caderilor ramane neatins).
# HBT2 (0.8.0): numaratoarea nu mai opreste scrierea (pana in 0.7.9: cel mult 12 blocuri de la pornirea enigma2, dupa care
# jurnalul paginii tacea pana la repornirea interfetei, chiar in mijlocul unei asistente); marimea jurnalului e tinuta
# de rotire (JURNAL_OCTETI_MAX), cu scriere la interval fix cat timp vin mesaje.
_jurnal_pagina_scrise = [0]

_RE_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_RE_ADRESA = re.compile(r"(?i)\b[a-z][a-z0-9+.-]{1,15}://\S*")
_RE_ADRESA_FARA_BARE = re.compile(r"(?i)\b(?:data|blob|javascript|about):\S+")
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RE_CHEIE = re.compile(r"(?i)\b(token|apikey|api_key|key|pass\w*|parola|secret\w*|auth\w*|cookie\w*|session\w*|sid|jwt)"
	r"(\s*[=:]\s*)\S+")
_RE_PAROLA = re.compile(r"(?i)\b(pass\w*|parola)(\s*[=:]\s*)\S+")
_RE_PURTATOR = re.compile(r"(?i)\bbearer\s+\S+")
_RE_SIR = re.compile(r"[A-Za-z0-9+/_=-]{24,}")
_RE_IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_RE_FEL = re.compile(r"^[A-Z][A-Z0-9-]{0,23}$")
_RE_ARG = re.compile(r"^(?:-?[0-9]{1,7}|[a-z][a-z0-9-]{0,23})$")


def curata_rand(rand, maxim=None):
	"""PRL1 inaintea jurnalizarii si a trunchierii: parole, PIN-uri, chei si jetoane ascunse;
	gazda, portul, codul HTTP, utilizatorul, MAC-ul si e-mailul raman pentru diagnostic."""
	from Components.HdsAsistentaControl import mascheazaParole
	r = mascheazaParole(rand if isinstance(rand, str) else str(rand))
	r = _RE_CONTROL.sub(" ", r).strip()
	return r if maxim is None else r[:maxim]


def aplicatie_scurta(adresa, maxim=120):
	"""Schema, gazda si calea adresei aplicatiei, fara utilizator, parola, port, parametri si ancora (pentru jurnal):
	adresa din AIT e publica (vine in emisie), dar parametrii pot purta jetoane. "-" pentru orice altceva."""
	try:
		from urllib.parse import urlsplit
		u = urlsplit(str(adresa or ""))
		if u.scheme not in ("http", "https", "dvb") or not u.hostname:
			return "-"
		return _RE_CONTROL.sub(" ", "%s://%s%s" % (u.scheme, u.hostname, u.path or "/"))[:maxim]
	except Exception:
		return "-"


def textAsistenta(n=None, acum=None):
	"""Randul pentru textul ecranului din asistenta (op "ecran"): navigatorul e un proces separat, peste enigma2, deci
	stiva ecranelor arata numai ce e sub el (InfoBar). Gol cand niciun navigator nu e deschis."""
	n = activ() if n is None else n
	if n is None or n.stare == OPRIT:
		return ""
	durata = int((acum if acum is not None else time.time()) - n._pornit_la) if n._pornit_la else 0
	jurnale = "/home/root/logs/hds-interfata.log"
	if os.path.isfile(JURNAL_ERORI):
		jurnale += "; erorile paginii: " + JURNAL_ERORI
	return ("Navigator deschis peste ecran: mod=%s, stare=%s, de %d s, aplicatia=%s, desen=%s, pid=%s; jurnal: %s"
		% (n.mod, n.stare, max(0, durata), aplicatie_scurta(n.adresa) if n.mod == MOD_HBBTV else "-", n.desen or "-",
		n._pid or "-", jurnale))


def stare_scurta(rand):
	"""Un rand HDS-NAV (fara prefix) pentru jurnal: felul si numai argumentele care sunt numere sau cuvinte mici
	(proces-web, procesor, strat ...); base64 (texte din pagina, adrese) si orice altceva devin "*"."""
	cuv = rand.split(" ")
	fel = cuv[0] if _RE_FEL.match(cuv[0]) else "?"
	return " ".join([fel] + [a if _RE_ARG.match(a) else "*" for a in cuv[1:9]])


def scrie_jurnal_rotit(cale, bloc, maxim=JURNAL_OCTETI_MAX):
	"""Adauga bloc la sfarsitul jurnalului cale; cand ar trece de maxim octeti, jurnalul de pana acum trece in
	<cale>.1 (cel vechi se pierde). Fara legaturi simbolice (O_NOFOLLOW), fisier nou cu drepturile 0600, dosarul trebuie
	sa existe. False la orice eroare (nu arunca)."""
	date = bloc.encode("utf-8", "replace")[:maxim]
	try:
		if not os.path.isdir(os.path.dirname(cale)) or os.path.islink(cale):
			return False
		if os.path.isfile(cale) and os.path.getsize(cale) + len(date) > maxim:
			os.replace(cale, cale + ".1")
		fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
		try:
			os.write(fd, date)
		finally:
			os.close(fd)
		return True
	except (IOError, OSError):
		return False


TERMEN_PORNIRE_S = 20      # de la pornirea procesului pana la „PORNIT”
TERMEN_INCARCARE_S = 30     # fara niciun pas inainte al progresului atata timp (de la "PORNIT" sau de la ultimul
                            # "PROGRES" mai mare) pana la prima pagina desenata (0.7.7, HB4: pe Solo SE paginile grele
                            # treceau de 30 s de la pornire cu progresul inca urcand)
TERMEN_VIU_S = 10           # fara niciun rand atata timp: navigatorul e blocat
# Pe receptorul lent (JavaScript pe interpretor: ARM fara NEON, ZGEMMA H8.2H Plus; 2 nuclee, incarcarea ~10) navigatorul,
# pornit cu prioritate mica, tacea mai mult de 10 s cat ZDF isi desena bara dupa ROSU si era oprit ca „blocat” (27.11.2026,
# .129: „fara semn de viata 10 s” la 18 s dupa VK_RED, bara ZDF nu a mai aparut). Acolo termenul e mai lung.
TERMEN_VIU_LENT_S = 30
_viu_s = []


def termen_viu_s(cpuinfo="/proc/cpuinfo"):
	"""TERMEN_VIU_S, sau TERMEN_VIU_LENT_S pe un ARM fara NEON (Features cu vfp si fara neon/asimd); citit o data."""
	if not _viu_s:
		lent = False
		try:
			with open(cpuinfo) as f:
				for rand in f:
					if rand.lower().startswith("features"):
						s = rand.split(":", 1)[-1].split()
						lent = "vfp" in s and "neon" not in s and "asimd" not in s
						break
		except (IOError, OSError, ValueError):
			lent = False
		_viu_s.append(TERMEN_VIU_LENT_S if lent else TERMEN_VIU_S)
	return _viu_s[0]
TERMEN_ASCUNS_MS = 2000     # asteptarea lui „ASCUNS” inainte de a lua ecranul inapoi oricum
OPRIRE_SIGTERM_S = 3
OPRIRE_SIGKILL_S = 2
# NAV11 (0.8.0, AS262, Vu+ Solo SE cu YouTube TV): cat un film al paginii tine decodorul placii (ascultatorul.laDecodorTinut),
# oprirea nu trimite niciun semnal pana nu vine confirmarea ca filmul a dat decodorul inapoi ("gata" sau legatura inchisa,
# decodorEliberat), cel mult OPRIRE_FILM_S dupa "iesire"; apoi SIGTERM, iar SIGKILL abia dupa OPRIRE_SIGKILL_FILM_S. Un
# proces web omorat cu filmul pe decodor nu mai face VIDEO_STOP: pe Broadcom MIPS a dus la un Oops in driver si la
# repornirea receptorului (pe receptorul ocupat 100 %, iesirea curata n-a apucat in 3 + 2 s). Fara film: 3 s si 2 s.
OPRIRE_FILM_S = 10
OPRIRE_SIGKILL_FILM_S = 8
# NAV10 (0.8.0, swap-ul si navigatorul pe receptoarele slabe): pragul se socoteste cu
# swap-ul (MemAvailable + SwapFree, Mediu.memorie_cu_swap_kb; HdsSwap il face singur pe stick la receptoarele sub 768 MB).
# Sub prag navigatorul porneste oricum; omul primeste o data anuntul pentru stick (HdsSwap.textStick). Limita procesului
# web (--memorie-mb) ramane socotita numai din memoria reala, ca WebKit sa-si goleasca singur memoria inainte de swap.
MEMORIE_MINIMA_KB = 150 * 1024
# Modul HbbTV pe un ecran de 1920: pagina desenata la 1280x720 si marita de lansator la copiere (--marire-la-copiere,
# hds-navigator 0.6.0), ca tastele sa raspunda repede. Desenul WebKit direct la scara 1,5 e mai clar si se vede
# corect pe receptor, dar raspunde la taste cu 30-50 % mai incet (masurat pe SUPER RTL si ARD): il porneste numai
# setarea "HbbTV clar" (hbbtv["marire_copiere"] = False, din Components/HdsHbbtvPornire), oprita din fabrica.
HBBTV_MARIRE_LA_COPIERE = True
# Stratul HbbTV (obiectele OIPF, hds-hbbtv.js) din acest pachet, dat navigatorului cu --hbbtv-js (optiunea e in
# hds-navigator, ca si --hbbtv-parte): o reparatie a stratului ajunge astfel si printr-o actualizare a
# pachetului enigma2, fara navigator nou. Fara fisier, navigatorul il ia pe al lui (/usr/share/hds-navigator).
CALE_HBBTV_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hds-hbbtv.js")
CALE_YOUTUBE_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "youtube-tv.js")
LATIME_CSS = 1280           # modul HbbTV: pagina vede 1280 de puncte CSS pe latime (scara 1,5 pe un ecran de 1920)
# Paginile obisnuite si interfata web a modulului (0.7.4, NB; Eduard 12.11.2026: "nu are padding deloc la margini... nu
# e ca pe PC"): pagina sta in interiorul marginilor temei HD Satelit (ecranele ei incep la 72,40 si au 1776x1000 la
# 1920x1080; lansatorul nu scrie nimic in margini, unde ramane fereastra noastra intunecata) si vede latimea unui PC:
# 1,25 puncte de ecran pe punct CSS la 1920, deci ~1421 de puncte CSS in margini (pe tot ecranul ar fi 1536, cat un
# laptop cu 1920x1080 si marirea de 125 % din Windows). Inainte: 1280 pe tot ecranul (scara 1,5), deci literele mai
# mari, dar paginile late (tabelele modulelor) se micsorau sau se rupeau altfel decat pe PC.
MARGINE_X_1080, MARGINE_Y_1080 = 72, 40
SCARA_PAGINA_1080 = 1.25
# Desenul GL (0.7.4, NB): pe Mali-450 (SF8008, V20, Ustym) procesul web cade cu GL in WebKit 2.54, iar lansatorul se
# reporneste singur pe procesor ("REZERVA procesor proces-web-cazut"): o pornire in plus, cu procesorul plin, cat se
# descifreaza canalul. Dupa prima cadere, pana la repornirea interfetei, navigatoarele (si HbbTV) pornesc direct cu --cpu.
_gl_cazut = [False]
# 0.7.6 (HB3): caderea GL de dinaintea primei pagini (Mali-450: procesul web cade pe loc, inainte de orice cadru) sau
# GL fara niciun cadru ramane tinuta minte si dupa repornirea interfetei, in fisierul de mai jos, cu amprenta
# navigatorului (marimea si data lui /usr/bin/hds-navigator): pana acum, dupa fiecare repornire prima aplicatie (de
# pilda HbbTV la ROSU) pornea iar pe GL, cadea si pornea a doua oara, pe procesor. Un navigator nou (alta amprenta)
# incearca GL din nou, o data. O cadere dupa prima pagina (o pagina anume) ramane numai pana la repornire, ca inainte.
FISIER_GL_CAZUT = "/etc/enigma2/hds-navigator-gl-cazut"


def amprenta_navigator(cale=None):
	"""Amprenta navigatorului ("marimea data"), sau "" cand lipseste."""
	try:
		st = os.stat(cale or CALE_LANSATOR)
	except OSError:
		return ""
	return "%d %d" % (st.st_size, int(st.st_mtime))


def gl_cazut_pe_disc(fisier=None, cale=None):
	"""Adevarat cand GL a cazut inainte de prima pagina cu acest navigator (aceeasi amprenta), la o pornire de dinainte."""
	a = amprenta_navigator(cale)
	if not a:
		return False
	try:
		with open(fisier or FISIER_GL_CAZUT) as f:
			return f.read().strip() == a
	except (IOError, OSError):
		return False


def noteaza_gl_cazut(fisier=None, cale=None):
	"""Scrie amprenta navigatorului in FISIER_GL_CAZUT (prin fisier temporar, ca o oprire sa nu lase jumatate)."""
	a = amprenta_navigator(cale)
	if not a:
		return False
	fisier = fisier or FISIER_GL_CAZUT
	try:
		with open(fisier + ".tmp", "w") as f:
			f.write(a + "\n")
		os.rename(fisier + ".tmp", fisier)
		return True
	except (IOError, OSError) as e:
		_jurnal("caderea GL nu s-a putut tine minte: %s" % e)
		return False


TEXT_MAXIM = 4096
PRIORITATE_TASTE = -0x7FFFFFFF

MOD_CAM = "cam"
MOD_OBISNUIT = "obisnuit"
MOD_HBBTV = "hbbtv"
MOD_APLICATIE = "aplicatie"
# randurile de volum ale motoarelor care apuca telecomanda (HDS-NAV TASTA ...): volumul il schimba enigma2
TASTE_VOLUM = ("volum-sus", "volum-jos", "mut")

# starile
OPRIT = "oprit"
PORNIRE = "pornire"          # procesul porneste
INCARCARE = "incarcare"      # a pornit, se incarca prima pagina
ARATAT = "aratat"            # navigatorul are ecranul si telecomanda
ASCUNS = "ascuns"            # o fereastra a enigma2 e peste navigator
OPRIRE = "oprire"

# ferestrele pe care le cere pagina (nu tastele navigatorului)
FERESTRE_PAGINA = ("tastatura", "adresa", "autentificare", "dialog", "alegere", "asistenta", "video")

# flagurile enigma2 pentru taste (eActionMap): apasare, ridicare, repetare, lunga, ASCII
_VALOARE_TASTA = {0: 1, 1: 0, 2: 2}

# mouse-ul (vezi antetul): codurile tastelor trimise lansatorului si cat ramane indicatorul pornit fara mouse
# cat ramane sageata mouse-ului fara mouse, ca sa nu acopere filmul in timpul unei pauze de citit
MOUSE_ASCUNDE_MS = 8000
MOUSE_ROTITA_MAXIM = 3      # cel mult atatea sageti la o rotire (ca in Components/HdsMouseEcran, TASTE_ROTITA)
_KEY_OK, _KEY_UP, _KEY_DOWN, _KEY_LEFT, _KEY_RIGHT, _KEY_BACK = 352, 103, 108, 105, 106, 158
_KEY_CHANNELUP, _KEY_CHANNELDOWN = 402, 403
_SAGETI = (_KEY_UP, _KEY_DOWN, _KEY_LEFT, _KEY_RIGHT)


def faraMouse(cai, fel=None):
	"""Dispozitivele de intrare date lansatorului (--intrare), fara mouse-urile simple (REL_X, REL_Y si BTN_LEFT, fara
	tastatura: Components/InputDevice.felDupaTaste): lansatorul nu le apuca (EVIOCGRAB), deci mouse-ul ramane al enigma2,
	care il trimite navigatorului (antetul, MOUSE-UL). Un dispozitiv care nu se poate citi ramane in lista, ca inainte;
	o tastatura cu touchpad ramane a lansatorului (tastele ei merg in pagina)."""
	if fel is None:
		fel = _felDispozitiv
	return [c for c in cai if fel(c) != "mouse"]


def _felDispozitiv(cale):
	try:
		from Components.InputDevice import felDupaTaste
	except ImportError:
		return None
	try:
		fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK)
	except OSError:
		return None
	try:
		return felDupaTaste(fd)
	except Exception:
		return None
	finally:
		os.close(fd)

_activ = [None]
_evacuare_pagina = [None]


def activ():
	"""Navigatorul deschis acum (unul singur), sau None."""
	n = _activ[0]
	return n if n is not None and n.stare != OPRIT else None


def cedeaza():
	"""Locul pentru alt navigator (navigatorul obisnuit, interfata camului, stergerea datelor): o aplicatie HbbTV pornita
	automat si inca nevazuta (Components/HdsHbbtvPornire.Controlor.cedeaza) se opreste pe loc. -> navigatorul
	deschis dupa (None: locul e liber)."""
	n = activ()
	if n is not None and n.mod == MOD_HBBTV:
		f = getattr(n.a, "cedeaza", None)
		if f is not None:
			try:
				f()
			except Exception as e:
				_jurnal("cedarea locului: %s" % e)
	return activ()


def _text(valoare):
	"""Numai text (ferestrele enigma2 intorc text sau None; orice altceva inseamna gol)."""
	return valoare if isinstance(valoare, str) else ""


def b64(text):
	if not text:
		return "-"
	return base64.b64encode(text.encode("utf-8")).decode("ascii")


def jsonB64(valoare):
	"""JSON (numai ASCII) in base64: starea HbbTV spre lansator; nu se rupe un rand si nu se scrie in jurnal."""
	return base64.b64encode(json.dumps(valoare, ensure_ascii=True, separators=(",", ":")).encode("ascii")).decode("ascii")


def din_b64(text):
	if not text or text == "-":
		return ""
	try:
		return base64.b64decode(text.encode("ascii"), validate=True).decode("utf-8", "replace")
	except (ValueError, TypeError, UnicodeError):
		return ""


def _jurnal(text):
	print("[HdsNavigator] %s" % text)


def tastaAplicatie(harta, cod):
	"""Modul aplicatie: ce face legatura cu tasta `cod` (Components/HdsAplicatii.tastaPentruNavigator)."""
	try:
		from Components.HdsAplicatii import tastaPentruNavigator
	except ImportError:
		return "navigator", cod
	return tastaPentruNavigator(harta, cod)


def _campMeminfo(nume, cale="/proc/meminfo"):
	"""Un camp din /proc/meminfo in kB (de pilda "SwapFree"), 0 cand lipseste sau nu se citeste."""
	try:
		with open(cale) as f:
			for rand in f:
				if rand.startswith(nume + ":"):
					return int(rand.split()[1])
	except (IOError, OSError, ValueError, IndexError):
		pass
	return 0


_meminfoLacat = threading.Lock()
_meminfoCitit = {}
_meminfoOcupat = False


def meminfoFundal(cale="/proc/meminfo"):
	"""O singura citire comuna pentru RAM si swap; ultima fotografie, None la inceput."""
	global _meminfoOcupat
	acum = time.monotonic()
	with _meminfoLacat:
		vechi = _meminfoCitit.get(cale)
		if vechi is not None and 0 <= acum - vechi[0] < 1.0:
			return vechi[1]
		if _meminfoOcupat:
			return vechi[1] if vechi is not None else None
		_meminfoOcupat = True
	def lucru():
		global _meminfoOcupat
		date = {}
		try:
			with open(cale) as f:
				for rand in f.read(65536).splitlines():
					cheie, sep, valoare = rand.partition(":")
					if sep and cheie in ("MemAvailable", "SwapFree", "SwapTotal", "MemTotal", "CmaTotal"):
						try:
							date[cheie] = int(valoare.split()[0])
						except (ValueError, IndexError):
							pass
		except (IOError, OSError):
			pass
		with _meminfoLacat:
			if cale not in _meminfoCitit and len(_meminfoCitit) >= 4:
				_meminfoCitit.pop(next(iter(_meminfoCitit)))
			_meminfoCitit[cale] = (time.monotonic(), date)
			_meminfoOcupat = False
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		with _meminfoLacat:
			_meminfoOcupat = False
	return vechi[1] if vechi is not None else None


def swapLiberKb(cale="/proc/meminfo"):
	"""NAV10: SwapFree in kB (0 fara swap)."""
	return _campMeminfo("SwapFree", cale)


def swapTotalKb(cale="/proc/meminfo"):
	"""NAV10: SwapTotal in kB (0 fara swap)."""
	return _campMeminfo("SwapTotal", cale)


_anunt_memorie = [False]


def anuntaMemoriePutina():
	"""NAV10: memoria (cu swap) sub prag la pornirea navigatorului sau a HbbTV: navigatorul porneste oricum, iar omul afla
	o data pe pornirea interfetei ca un stick ii da receptorului memoria de schimb (Components.HdsSwap.anuntaStick)."""
	if pePC():
		return
	if _anunt_memorie[0]:
		return
	mem = meminfoFundal()
	if mem is None:
		return
	if mem.get("SwapTotal", 0) > 0:
		# swap-ul e deja pornit: un stick in plus n-ar schimba nimic, deci fara anunt
		_jurnal("memorie putina, dar swap-ul e pornit: fara anunt")
		return
	_anunt_memorie[0] = True
	try:
		from Components import HdsSwap
		HdsSwap.anuntaStick()
	except Exception as e:
		_jurnal("anuntul pentru stick: %s" % e)


def memoriePentruPornire(mediu):
	"""Memoria pe care o vad pragurile de pornire: cu swap cand Mediul stie (memorie_cu_swap_kb), altfel ca inainte."""
	f = getattr(mediu, "memorie_cu_swap_kb", None) or getattr(mediu, "memorie_libera_kb", None)
	try:
		return f() if f is not None else None
	except Exception:
		return None


def cereInstalareaNavigatorului():
	"""NAV10: hds-navigator lipseste (Vu+ Solo SE pe NAND, unde nu incape in imagine): instalarea din feed porneste acum,
	fara alta intrebare, in memoria interna sau pe un stick ext4 (HdsLimbaRestaurare.navigatorAutomat, aceeasi cale ca la
	pornire). Un refuz final de mai devreme (fara loc, lipsa din feed) nu se reia la fiecare canal: pornirea automata HbbTV
	trece pe aici la fiecare zap. True cand instalarea merge (pornita acum sau mai devreme)."""
	try:
		from Components import HdsLimbaRestaurare
	except ImportError:
		return False
	try:
		return bool(HdsLimbaRestaurare.navigatorInLucru() or HdsLimbaRestaurare.navigatorAutomat(grabeste=True))
	except Exception as e:
		_jurnal("instalarea navigatorului: %s" % e)
		return False


class Mediu(object):
	"""Legatura cu enigma2 si cu sistemul; la probele de pe PC se inlocuieste."""

	def youtube_mips(self):
		"""Profilul nou numai pe MIPS si cu un lansator care il recunoaste."""
		import platform
		if not platform.machine().lower().startswith("mips"):
			return False
		from Components.HdsAplicatii import optiuniProgram
		return "youtube-mips" in optiuniProgram(CALE_LANSATOR)

	def container(self):
		from enigma import eConsoleAppContainer
		return eConsoleAppContainer()

	def ceas_nou(self, functie):
		from enigma import eTimer
		t = eTimer()
		t.callback.append(functie)
		return t

	def fb(self):
		try:
			from enigma import fbClass
			return fbClass.getInstance()
		except Exception:
			return None

	def rc(self):
		try:
			from enigma import eRCInput
			return eRCInput.getInstance()
		except Exception:
			return None

	def volum(self, fel):
		"""Volumul enigma2 (Components/VolumeControl): volum-sus, volum-jos, mut. Fereastra de volum a enigma2 nu se vede
		cat lacatul pe fb0 e pus; bara o deseneaza navigatorul (Navigator.laVolum, VLY0)."""
		try:
			from Components.VolumeControl import VolumeControl
			v = VolumeControl.instance
			if v is None:
				return
			{"volum-sus": v.volUp, "volum-jos": v.volDown, "mut": v.volMute}[fel]()
		except Exception as e:
			_jurnal("volum: %s" % e.__class__.__name__)

	def asculta_volum(self, functie, da):
		"""VLY0: functie(nivel, mut, ms) chemata dupa fiecare VOL+/VOL-/MUTE (Components/VolumeControl.ascultatori)."""
		try:
			from Components.VolumeControl import VolumeControl
			lista = VolumeControl.ascultatori
		except Exception as e:
			_jurnal("volum: %s" % e.__class__.__name__)
			return
		if da and functie not in lista:
			lista.append(functie)
		elif not da and functie in lista:
			lista.remove(functie)

	def harta_taste(self):
		from enigma import eActionMap
		return eActionMap.getInstance()

	def marime_ecran(self):
		from enigma import getDesktop
		s = getDesktop(0).size()
		return s.width(), s.height()

	# dosarul driverului pentru marginile ecranului; None = cel din Components/HdsMargini (probele de pe PC dau altul)
	CALE_FB = None

	def margini_ecran(self):
		"""Marginile ecranului alese de om (Components/HdsMargini: sus, dreapta, jos, stanga, in pixelii ecranului);
		{} fara modul sau la o eroare."""
		try:
			from Components import HdsMargini
			latime, inaltime = self.marime_ecran()
			return HdsMargini.citeste(latime, inaltime)
		except Exception as e:
			_jurnal("marginile ecranului: %s" % e)
			return {}

	def osd_pe_tot_ecranul(self, da):
		"""da=True: stratul grafic pe tot ecranul (/proc/stb/fb/dst_* = 0 0 720 576); da=False: marginile omului puse la
		loc. True daca s-a scris in driver (Components/HdsMargini.aplica)."""
		try:
			from Components import HdsMargini
			latime, inaltime = self.marime_ecran()
			margini = HdsMargini.implicite() if da else self.margini_ecran()
			return HdsMargini.aplica(margini, latime, inaltime, cale=self.CALE_FB or HdsMargini.CALE_FB)
		except Exception as e:
			_jurnal("marginile ecranului: %s" % e)
			return False

	def intrari(self):
		try:
			cai = sorted(os.path.join("/dev/input", n) for n in os.listdir("/dev/input") if n.startswith("event"))
		except OSError:
			return []
		return faraMouse(cai)

	def memorie_libera_kb(self):
		mem = meminfoFundal()
		return mem.get("MemAvailable") if mem is not None else None

	def memorie_normala_kb(self):
		mem = meminfoFundal() or {}
		total = mem.get("MemTotal")
		return max(0, total - mem.get("CmaTotal", 0)) if total is not None else None

	def memorie_cu_swap_kb(self):
		"""MemAvailable si SwapFree din aceeasi fotografie; None pana la prima citire."""
		ram = self.memorie_libera_kb()
		return None if ram is None else ram + self.swap_liber_kb()

	def swap_liber_kb(self):
		return (meminfoFundal() or {}).get("SwapFree", 0)

	def anunta_memorie_putina(self):
		anuntaMemoriePutina()

	def asistenta_activa(self):
		# fara modulul asistentei (alta imagine, probele de pe PC) nu are cine sa vada ecranul
		try:
			from Components.HdsAsistentaControl import asistentaActiva
		except ImportError:
			return False
		return asistentaActiva()

	def interfata_locala(self, adresa):
		from Components.HdsAsistentaControl import interfataLocalaBlocata
		return interfataLocalaBlocata(adresa, verifica_chiar_oprita=True)

	def refuza_secret(self, session):
		try:
			from Components.HdsAsistentaControl import cereOprirePentruSecret
		except ImportError:
			return False
		return cereOprirePentruSecret(session)

	def exista(self, cale):
		return os.path.exists(cale)

	def script_pagina(self, script_aplicatie=None, youtube=False, youtube_auto=True):
		"""Scriptul codecurilor, al aplicatiei si ciclul YouTube, cu reluare temporizata optionala.
		Fara codecuri de refuzat si fara adaos YouTube, ramane scriptul aplicatiei."""
		fara = codecuriFaraPlaca()
		if not fara and not youtube:
			return None
		text = ""
		try:
			if script_aplicatie:
				with open(script_aplicatie, encoding="utf-8") as f:
					text = f.read()
			if youtube:
				text += "\nwindow.__hdsYouTubeAutoReluare = %s;" % ("true" if youtube_auto else "false")
				with open(CALE_YOUTUBE_JS, encoding="utf-8") as f:
					text += "\n" + f.read()
			with open(CALE_SCRIPT_PAGINA, "w", encoding="utf-8") as f:
				f.write(scriptCodecuri(fara or [], text))
		except (IOError, OSError, ValueError) as e:
			_jurnal("scriptul paginii: %s" % e.__class__.__name__)
			return None
		return CALE_SCRIPT_PAGINA

	def semnal(self, pid, sig):
		try:
			os.kill(pid, sig)
		except OSError:
			pass

	def culege(self, pid):
		"""waitpid scurt dupa SIGKILL, ca procesul sa nu ramana zombi."""
		for _i in range(20):
			try:
				if os.waitpid(pid, os.WNOHANG)[0]:
					return
			except OSError:
				return
			time.sleep(0.01)

	def limba(self):
		try:
			from Components.Language import language
			return (language.getLanguage() or "ro")[:2]
		except Exception:
			return "ro"

	def jurnal_erori(self, bloc):
		"""Un bloc in jurnalul erorilor (JURNAL_ERORI, rotit), cel mult JURNAL_PE_PORNIRE de la pornirea enigma2."""
		if _jurnal_scrise[0] >= JURNAL_PE_PORNIRE:
			return False
		_jurnal_scrise[0] += 1
		return scrie_jurnal_rotit(JURNAL_ERORI, bloc)

	def jurnal_erori_pagina(self, bloc):
		"""Un bloc cu erorile paginii (modul HbbTV) in acelasi jurnal, cu numaratoarea lui, fara sa ia din bugetul
		caderilor (JURNAL_PE_PORNIRE) si fara plafon de la pornirea enigma2 (HBT2)."""
		_jurnal_pagina_scrise[0] += 1
		return scrie_jurnal_rotit(JURNAL_ERORI, bloc)

	def prefix_retea(self, mod):
		"""Prefixul pornirii cand omul a pornit VPN-ul numai pentru navigator si HbbTV (Components/HdsVpn.py:
		ip netns exec <namespace-ul VPN-ului>); [] cand VPN-ul e oprit, in alt mod sau lipseste din imagine (fara
		programele VPN, SystemInfo["HdsVpn"], modulul nici nu se incarca): pornirea de pana acum. Interfata camului
		(MOD_CAM) e pe receptor (127.0.0.1), deci ramane mereu in afara."""
		if mod == MOD_CAM:
			return []
		try:
			from Components.SystemInfo import SystemInfo
			if not SystemInfo.get("HdsVpn"):
				return []
			from Components import HdsVpn
			return list(HdsVpn.prefixNavigator())
		except Exception as e:
			_jurnal("VPN: %s" % e.__class__.__name__)
			return []


class Ascultator(object):
	"""Ce afla ecranul de la navigator. Metodele sunt chemate pe firul enigma2."""

	def laPas(self, pas, procent):
		"""pas: 'pornire' sau 'incarcare'; procent: al incarcarii paginii (-1 fara)."""

	def poateArata(self):
		"""Chemat la prima pagina, inainte de lacat: False opreste navigatorul (ecranul nu mai e liber)."""
		return True

	def laAratat(self):
		"""Navigatorul are ecranul."""

	def laEcranInapoi(self):
		"""Enigma2 are din nou ecranul (dupa unlock): ecranul se redeseneaza."""

	def laCerere(self, fel, date):
		"""O fereastra de deschis peste navigator (navigatorul e deja ascuns): tastatura, adresa, autentificare,
		dialog, alegere, meniu, iesire, favorite, inchide. Dupa ea ecranul cheama reia()."""

	def laFavorit(self, adresa, titlu):
		"""Raspunsul la ceresFavorit()."""

	def laOprit(self, motiv):
		"""Procesul s-a terminat. motiv: None (inchis de noi), sau un cod de eroare (vezi TEXTE_EROARE)."""

	def laDecodorTinut(self):
		"""NAV11, optional (cautat cu getattr): True cat un film al paginii tine decodorul placii (imprumutul
		HdsDecodorWeb). Atunci oprirea asteapta eliberarea (Navigator.decodorEliberat) inainte de orice semnal."""
		return False

	def laPrimaPaginaAscunsa(self):
		"""Modul HbbTV cu stratul JS: prima pagina e gata, dar ramane ascunsa (fara lacat) pana la reia()."""

	def laHbbtv(self, comanda, argumente):
		"""Modul HbbTV: un rand "HBBTV <comanda> <argumente>" (stratul JS sau cererile paginii, vezi hds-hbbtv.js)."""

	def laIncarcare(self):
		"""O pagina noua incepe sa se incarce dupa prima pagina (randul "INCARCARE"), cat navigatorul e pe ecran sau
		ascuns: de pilda aplicatia HbbTV merge mai departe dupa o tasta (HdsHbbtvPornire, ROSU-ul urmarit)."""


def N_(text):
	return text


# textele erorilor, pe cod (le arata ecranul, traduse cu textEroare)
TEXTE_EROARE = {
	"lipsa": N_("Navigatorul lipsește din această imagine."),
	# NAV10: acelasi text ca in Aplicatii (HdsAplicatii.TEXT_NAVIGATOR_PORNIT), deja tradus
	"se-instaleaza": N_("Se instalează navigatorul web. Durează câteva minute; un mesaj îți spune când e gata."),
	"memorie": N_("Memoria liberă a receptorului nu ajunge pentru navigator."),
	"pornire": N_("Navigatorul nu a pornit."),
	"termen-pornire": N_("Navigatorul nu a pornit în %d de secunde."),
	"termen-incarcare": N_("Pagina nu s-a încărcat în %d de secunde."),
	"blocat": N_("Navigatorul nu mai răspunde și a fost oprit."),
	"cazut": N_("Navigatorul s-a oprit singur."),
	"memorie-pagina": N_("Pagina a folosit prea multă memorie și navigatorul a fost oprit."),
	"retea": N_("Pagina nu s-a deschis: legătura în rețea nu merge."),
	"dns": N_("Pagina nu s-a deschis: adresa nu mai există pe internet."),
	"politica": N_("Pagina nu s-a deschis."),
	"certificat": N_("Certificatul interfeței nu a fost primit."),
	"alta": N_("Pagina nu s-a deschis."),
}


# textele stratului lansatorului (desenate de el jos pe ecran)
TEXTE_STRAT = {
	"ajutor-pagina": N_("ALBASTRU: pointer. Săgeți: mișcare. OK: clic. TEXT: tastatură. EXIT: închide."),
	"scrie": N_("OK sau TEXT: scrie"),
	"fara-camp": N_("Niciun câmp de scris pe ecran"),
	"indicator": N_("Indicator: săgețile îl mișcă, OK face clic, ALBASTRU revine la selecție"),
	"scrie-indicator": N_("TEXT: scrie"),
}


def _traducere(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# Stilul chenarului: cuvintele lansatorului (hds-navigator.c, CULORI_NUME ...), care sunt si valorile setarilor
# (setari.CULORI_CHENAR ...); primul e cel din fabrica. Pulsul oprit pleaca drept "oprit", altfel viteza.
CHENAR_CULORI = ("galben", "alb", "verde", "albastru", "portocaliu", "rosu", "auto")
CHENAR_FORME = ("dreptunghi", "rotunjit", "subliniere", "fundal")
CHENAR_GROSIMI = ("normal", "subtire", "gros")
CHENAR_VITEZE = ("normal", "lent", "rapid")


def stilChenar(setari):
	"""(pornit, culoare, forma, grosime, puls) din setarile navigatorului; o valoare lipsa sau necunoscuta e cea din
	fabrica (chenarul pornit, galben, dreptunghi, normal, pulsul normal)."""
	s = setari or {}

	def ales(cheie, voie):
		v = str(s.get(cheie, voie[0]))
		return v if v in voie else voie[0]
	puls = "oprit" if s.get("chenar_puls", True) is False else ales("chenar_viteza", CHENAR_VITEZE)
	return (s.get("chenar", True) is not False, ales("chenar_culoare", CHENAR_CULORI), ales("chenar_forma", CHENAR_FORME),
		ales("chenar_grosime", CHENAR_GROSIMI), puls)


def argumenteChenar(setari):
	"""Optiunile stilului pentru lansator, numai cele care difera de fabrica."""
	_pornit, culoare, forma, grosime, puls = stilChenar(setari)
	a = []
	for optiune, valoare, fabrica in (("--chenar-culoare", culoare, CHENAR_CULORI[0]), ("--chenar-forma", forma, CHENAR_FORME[0]),
			("--chenar-grosime", grosime, CHENAR_GROSIMI[0]), ("--chenar-puls", puls, CHENAR_VITEZE[0])):
		if valoare != fabrica:
			a += [optiune, valoare]
	return a


def rezumatTimpi(timpi, desen=""):
	"""Un rand pentru jurnal: pentru fiecare fel de TIMP, cate, mediana si cel mai mult (ms)."""
	parti = []
	for fel in sorted(timpi):
		v = sorted(timpi[fel])
		if v:
			if fel == "tasta-fara-cadru":
				parti.append("%s: %d" % (fel, len(v)))
			else:
				parti.append("%s: %d, mediana %d ms, cel mai mult %d ms" % (fel, len(v), v[len(v) // 2], v[-1]))
	return "raspunsul la taste (desen %s): %s" % (desen or "?", "; ".join(parti) if parti else "nicio tasta masurata")


def textEroare(motiv, traducere=None):
	"""Textul erorii, tradus (traducere = functia _ a enigma2; fara ea, textul romanesc)."""
	t = traducere or (lambda s: s)
	sablon = TEXTE_EROARE.get(motiv) or TEXTE_EROARE["alta"]
	if motiv == "termen-pornire":
		return t(sablon) % TERMEN_PORNIRE_S
	if motiv == "termen-incarcare":
		return t(sablon) % TERMEN_INCARCARE_S
	return t(sablon)


class Navigator(object):
	"""Un navigator deschis: mod MOD_CAM (o singura gazda, nimic pe disc), MOD_OBISNUIT (orice adresa, profil) sau
	MOD_HBBTV (aplicatia HbbTV a canalului; hbbtv = {"agent": partea HbbTV a User-Agent-ului, "utilizator": numele
	utilizatorului fara root, sau gol})."""

	def __init__(self, ascultator, mod, adresa, mediu=None, setari=None, cam=None, dosar_date=None, dosar_cache=None,
			hbbtv=None, stare_hbbtv=None, aplicatie=None):
		self.a = ascultator
		self.mod = mod
		self.adresa = adresa
		self.m = mediu or Mediu()
		self.setari = setari            # {"marire", "font_minim", "desen", "chenar", "chenar_culoare" ...}; None = implicite
		self.cam = cam or {}            # modul cam: {"gazda", "port", "schema"}
		self.hbbtv = hbbtv or {}        # modul HbbTV: {"agent", "utilizator", "marire_copiere" (numai cand e oprita)}
		self.stare_hbbtv = stare_hbbtv or {}   # modul HbbTV: partile starii de pornire (app, canal, config, ...)
		# modul aplicatie: {"program": calea motorului, "argumente": [agentul, scriptul], "taste": harta tastelor}
		self.aplicatie = aplicatie or {}
		self.strat_hbbtv = None         # stratul JS in pagina: None (nu se stie inca), True, False
		self.dosar_date = dosar_date
		self.dosar_cache = dosar_cache
		self.stare = OPRIT
		self._volum_stiut = None    # VLY0: programul stie comanda "volum" (None: nu se stie inca, False: navigator vechi)
		self._volum_trimis = False  # "volum" trimis si fara raspuns inca
		self.desen = ""
		self.rezerva = ""
		self._prima_venita = False      # PRIMA-PAGINA venita (o cadere GL dupa ea nu se tine minte pe disc)
		self.camp = "niciunul"
		self.cu_indicator = False
		self._zona = None           # pagina pe ecranul enigma2 (x, y, latime, inaltime), din argumente(); pentru mouse
		self._mouse_indicator = False   # indicatorul pornit de mouse (se opreste singur); False cand l-a pornit omul
		self.marire = 0
		self.progres = -1
		self.timpi = {}             # randurile „TIMP fel ms”: raspunsul la taste, rezumat in jurnal la inchidere
		self._erori = collections.deque(maxlen=JURNAL_RANDURI_ERORI)   # iesirea de erori, curatata (jurnalul erorilor)
		self._erori_pagina = []     # modul HbbTV: erorile paginii venite si nescrise inca (ERORI_PAGINA_DUPA_MS)
		self._blocuri_pagina = 0    # cate blocuri cu erorile paginii s-au scris cat merge aplicatia
		self._erori_pagina_programat = False   # a fixed flush deadline is active for queued messages
		self._stari = collections.deque(maxlen=JURNAL_RANDURI_STARI)   # ultimele randuri HDS-NAV, scurtate
		self.eroare_incarcare = None
		self.acces_site = None
		self._c = None
		self._pid = None
		self._video_pagina = None
		self._limita_memorie_mb = 0
		self._paza_memorie = None
		self._tampon = ""
		self._tampon_err = ""
		self._decodoare = {}        # un decodor UTF-8 pe teava (iesirea si erorile vin ca octeti, vezi _text)
		self._masca_erori = None
		self._fb_blocat = False
		self._rc_blocat = False
		self._osd_plin = False      # stratul grafic pus pe tot ecranul peste marginile omului (_osdPlin)
		self._taste_legate = False
		self._oprit_de_noi = False
		self._dupa_ascuns = None
		self._coada = []            # ferestrele cerute de pagina cat era deschisa alta fereastra a enigma2
		self._asteptat = None       # raspunsul cerut de noi cat navigatorul e ascuns (adresa de acum)
		self._aratat_anuntat = False
		self._motiv = None
		self._capabilitati = set()
		self._pornit_la = None
		self._ceas_pornire = self.m.ceas_nou(self._termenPornire)
		self._ceas_incarcare = self.m.ceas_nou(self._termenIncarcare)
		self._ceas_viu = self.m.ceas_nou(self._termenViu)
		self._ceas_memorie = self.m.ceas_nou(self._verificaMemorie)
		self._ceas_ascuns = self.m.ceas_nou(self._termenAscuns)
		self._ceas_oprire = self.m.ceas_nou(self._treaptaOprire)
		self._ceas_erori_pagina = self.m.ceas_nou(self._scrieEroriPagina)
		self._ceas_mouse = self.m.ceas_nou(self._mouseGata)
		self._treapta = 0
		self._astept_film = False   # NAV11: oprirea asteapta ca filmul sa dea inapoi decodorul (decodorEliberat)
		self._iesire_dupa_film = False
		self.fortat_cu_film = False  # NAV11: SIGKILL cat filmul tinea decodorul (citit de ecran in laOprit)
		self._paze = set()
		self._paza_pornire = False
		self._peInterfataLocala = self.mod == MOD_CAM

	# ------------------------------------------------------------ pornirea

	def argumente(self):
		"""Argumentele lansatorului (fara program)."""
		latime, inaltime = self.m.marime_ecran()
		hbbtv = self.mod == MOD_HBBTV
		aplicatie = self.mod == MOD_APLICATIE
		youtube_mips = False
		if aplicatie and self.aplicatie.get("id") == "youtube" and self.program() == CALE_LANSATOR:
			from urllib.parse import urlsplit
			u = urlsplit(self.adresa)
			pagina_tv = u.scheme == "https" and u.hostname in ("youtube.com", "www.youtube.com") and u.path.rstrip("/") == "/tv"
			verifica = getattr(self.m, "youtube_mips", None)
			youtube_mips = pagina_tv and (latime, inaltime) in ((1920, 1080), (1280, 720)) and bool(verifica and verifica())
		margini = []
		self._zona = (0, 0, latime, inaltime)
		if hbbtv or aplicatie:
			latime_css = latime // 2 if youtube_mips else LATIME_CSS
			scara = latime / float(latime_css)
		else:
			# in interiorul marginilor temei, cu latimea unui PC (vezi MARGINE_X_1080, SCARA_PAGINA_1080)
			k = latime / 1920.0
			mx = int(round(MARGINE_X_1080 * k))
			my = int(round(MARGINE_Y_1080 * inaltime / 1080.0))
			# 0.7.8 (CRM): cat navigatorul tine ecranul, stratul grafic e pe tot ecranul (_osdPlin); pagina ramane in
			# marginile ecranului alese de om cand ele sunt mai mari decat ale temei
			mo = self._marginiOm()
			mx = max(mx, int(mo.get("stanga", 0)), int(mo.get("dreapta", 0)))
			my = max(my, int(mo.get("sus", 0)), int(mo.get("jos", 0)))
			latime, inaltime = latime - 2 * mx, inaltime - 2 * my
			latime_css = int(round(latime / (SCARA_PAGINA_1080 * k)))
			scara = latime / float(latime_css)
			margini = ["--margine-x", str(mx), "--margine-y", str(my)]
			self._zona = (mx, my, latime, inaltime)
		inaltime_css = int(round(inaltime / scara))
		a = ["--latime", str(latime_css), "--inaltime", str(inaltime_css), "--scara", "%.4f" % scara,
			"--ascuns", "--limba", self.m.limba()] + margini
		if not pePC():
			a += ["--oom", "1000"]
		if youtube_mips:
			a += ["--youtube-mips", "--marire-la-copiere"]
		if self.m.fb() is not None and self.m.exista("/dev/fb0"):
			a += ["--fb", "/dev/fb0"]
			# in modurile HbbTV si aplicatie telecomanda ramane a enigma2: fara dispozitive de intrare, deci fara EVIOCGRAB
			for i in [] if (hbbtv or aplicatie) else self.m.intrari():
				a += ["--intrare", i]
		s = self.setari or {}
		if hbbtv and s.get("hbbtv_cadre_reduse", False) and self.program() == CALE_LANSATOR:
			a.append("--hbbtv-cadre-reduse")
		if s.get("bara_fara_animatie", True) and self.program() == CALE_LANSATOR:
			a.append("--bara-fara-animatie")
		if s.get("spatial_ecran", False) and not hbbtv and not aplicatie and self.program() == CALE_LANSATOR:
			a.append("--spatial-ecran")
		if not _gl_cazut[0] and gl_cazut_pe_disc():
			_gl_cazut[0] = True             # cazut inainte de prima pagina la o pornire de dinainte (FISIER_GL_CAZUT)
			_jurnal("desenul pe procesor: GL a cazut la o pornire de dinainte (%s)" % FISIER_GL_CAZUT)
		if s.get("desen") == "procesor" or _gl_cazut[0]:
			a.append("--cpu")
		if not hbbtv and not aplicatie and s.get("chenar", True) is not False:
			a.append("--chenar")  # chenarul pe selectie, desenat de lansator (in modul HbbTV il deseneaza aplicatia)
			a += argumenteChenar(s)
		if not hbbtv:
			for cheie in sorted(TEXTE_STRAT):
				if cheie == "ajutor-pagina" and not (aplicatie and self.aplicatie.get("taste") == "pagina"):
					continue
				a += ["--text", "%s=%s" % (cheie, b64(_traducere(TEXTE_STRAT[cheie])))]
		font = str(s.get("font_minim", "14"))
		if font.isdigit() and int(font) > 0 and not hbbtv and not aplicatie:
			a += ["--font-minim", font]
		marire = str(s.get("marire", "auto"))
		if hbbtv or aplicatie:
			pass
		elif marire == "auto":
			a.append("--marire-auto")
		elif marire.isdigit():
			a += ["--marire", "%.2f" % (int(marire) / 100.0)]
		mem = self.m.memorie_libera_kb()
		if mem and not pePC():
			normala = getattr(self.m, "memorie_normala_kb", lambda: None)()
			minim = min(150, max(1, int(normala / 1024 * 0.25))) if normala else 150
			self._limita_memorie_mb = max(minim, min(400, int(mem / 1024 * 0.6)))
			if normala:
				self._limita_memorie_mb = min(self._limita_memorie_mb, max(1, int(normala / 1024 * 0.6)))
			a += ["--memorie-mb", str(self._limita_memorie_mb)]
		if self.mod == MOD_CAM:
			gazda = self.cam.get("gazda") or "127.0.0.1"
			port = int(self.cam.get("port") or 0)
			a += ["--efemer", "--numai-gazda", "%s:%d" % (gazda, port)]
			if self.cam.get("schema") == "https":
				a += ["--certificat-local", str(port), "--gazda-certificat", gazda]
		else:
			if hbbtv:
				a.append("--hbbtv")
				# marirea la copiere: HBBTV_MARIRE_LA_COPIERE, afara de cand setarea "HbbTV clar" o opreste.
				# Lansatorul o face numai la scara 1,5; altfel o ignora cu un AVERTISMENT.
				if self.hbbtv.get("marire_copiere", HBBTV_MARIRE_LA_COPIERE) and abs(scara - 1.5) < 0.001:
					a.append("--marire-la-copiere")
				agent = _text(self.hbbtv.get("agent"))
				if agent and not any(ch in agent for ch in "\r\n"):
					a += ["--agent-adaugat", agent]
				utilizator = _text(self.hbbtv.get("utilizator"))
				if utilizator and utilizator.isalnum():
					a += ["--utilizator", utilizator]
				if self.m.exista(CALE_HBBTV_JS):
					a += ["--hbbtv-js", CALE_HBBTV_JS]
				for cheie in PARTI_LINIE:
					if cheie in self.stare_hbbtv:
						a += ["--hbbtv-parte", "%s=%s" % (cheie, jsonB64(self.stare_hbbtv[cheie]))]
			if aplicatie:
				for x in self.aplicatie.get("argumente") or []:
					x = _text(x)
					if x and not any(ch in x for ch in "\r\n"):
						a.append(x)
				# YTS0 (0.8.0, ozgurc67, Vu+ Solo SE): pe placile cu desenul pe procesor (fara EGL folosibil) pagina se
				# deseneaza la 1280x720 si o mareste lansatorul la copiere, ca la HbbTV (YouTube tinea un nucleu plin la
				# 1920x1080); hds-navigator o face numai cu desenul pe procesor, cu GL nu schimba nimic. Nu la hds-chromium.
				if abs(scara - 1.5) < 0.001 and self.program() == CALE_LANSATOR:
					a.append("--marire-la-copiere")
			if self.dosar_date:
				a += ["--date", self.dosar_date]
			if self.dosar_cache:
				a += ["--cache", self.dosar_cache]
			if s.get("cache_disc", False) and self.program() == CALE_LANSATOR:
				a.append("--cache-sur-disc")
			if not hbbtv and self.program() == CALE_LANSATOR:
				self._scriptPagina(a)
		a.append(self.adresa)
		return a

	def _scriptPagina(self, a):
		"""Un singur --script: codecurile placii, scriptul aplicatiei si optiunea YouTube.
		HbbTV si celelalte motoare nu trec pe aici."""
		f = getattr(self.m, "script_pagina", None)
		youtube = False
		if self.mod == MOD_APLICATIE and self.aplicatie.get("id") == "youtube":
			# Scriptul este al imaginii si intra si pe placile fara codecuri de refuzat.
			youtube = True
		if f is None:
			return
		i = a.index("--script") if "--script" in a[:-1] else -1
		script = a[i + 1] if i >= 0 else None
		if youtube:
			auto = bool((self.setari or {}).get("youtube_reluare_derulare", True))
			cale = f(script, youtube=True, youtube_auto=auto)
		else:
			cale = f(script)
		if not cale:
			return
		if i >= 0:
			a[i + 1] = cale
		else:
			a += ["--script", cale]

	def porneste(self, _verificat=False):
		"""Porneste procesul. False (si laOprit cu motivul) daca nu se poate. O aplicatie HbbTV pornita automat si inca
		nevazuta lasa locul altui navigator (cedeaza). Asistenta nu opreste pornirea (nici modul modulului de acces):
		echipa nu vede ecranul cat navigatorul e deschis."""
		if _evacuare_pagina[0] is not None:
			_evacuare_pagina[0]()
		if activ() is not None and activ() is not self and self.mod != MOD_HBBTV:
			cedeaza()
		if activ() is not None and activ() is not self:
			_jurnal("un navigator e deja deschis")
			return False
		if not self.m.exista(self.program()):
			# NAV10: navigatorul imaginii lipseste (Solo SE pe NAND): se instaleaza acum, iar omul afla asta
			if self.program() == CALE_LANSATOR and cereInstalareaNavigatorului():
				return self._nuAPornit("se-instaleaza")
			return self._nuAPornit("lipsa")
		jpegBun()
		mem = memoriePentruPornire(self.m)
		if not pePC() and mem is not None and mem < MEMORIE_MINIMA_KB:
			# NAV10: nu se mai refuza; porneste oricum, cu anuntul pentru stick
			_jurnal("memorie %d kB (cu swap), sub prag: porneste oricum" % mem)
			getattr(self.m, "anunta_memorie_putina", anuntaMemoriePutina)()
		argv = self.argumente()
		c = self.m.container()
		c.stdoutAvail.append(self._date)
		c.stderrAvail.append(self._dateErr)
		c.appClosed.append(self._inchis)
		self._c = c
		self.stare = PORNIRE
		_activ[0] = self
		self._pornit_la = time.time()
		# programul, apoi argv[0] si argumentele: fara interpretor de comenzi. Cu VPN-ul pornit numai pentru navigator
		# si HbbTV, in fata vine ip netns exec (acelasi proces, deci oprirea pe grup ramane la fel); altfel nimic.
		prefix = self.m.prefix_retea(self.mod) if hasattr(self.m, "prefix_retea") else []
		# <video> pe placa (HVA-075): mediul quirk-ului hdsdvb si calea serverului imprumutului, prin /usr/bin/env, in fata
		# prefixului VPN (exec dupa exec: acelasi proces, mediul trece mai departe)
		comanda = self._prefixDecodor() + list(prefix) + [self.program()] + list(argv)
		if prefix:
			_jurnal("prin VPN (namespace de retea)")
		if c.execute(comanda[0], *comanda) != 0:
			self._desprinde()
			self.stare = OPRIT
			_activ[0] = None
			return self._nuAPornit("pornire")
		try:
			self._pid = c.getPID()
		except Exception:
			self._pid = None
		_jurnal("pornit (mod %s, pid %s)" % (self.mod, self._pid))
		self._pornestePazaMemorie()
		self._ascultaVolum(True)
		self._ceas_pornire.start(TERMEN_PORNIRE_S * 1000, True)
		self._ceas_viu.start(termen_viu_s() * 1000, True)
		self.a.laPas("pornire", -1)
		return True

	def program(self):
		"""Programul pornit: hds-navigator, afara de modul aplicatie cu alt motor (aplicatie["program"])."""
		if self.mod == MOD_APLICATIE and self.aplicatie.get("program"):
			return self.aplicatie["program"]
		return CALE_LANSATOR

	def _prefixDecodor(self):
		"""Cu serverul imprumutului (modul HbbTV: hbbtv["decodor"]; modul aplicatie pe navigatorul imaginii, de pilda
		YouTube pentru televizor: aplicatie["decodor"]): ["/usr/bin/env", "HDS_DECODOR=...", ...]. Fara el, cu WebKit-ul
		cu video SAU cand raspunsul nu e stiut inca (None: cautarea de la pornirea enigma2 inca merge): sink-urile placii
		scoase din registrul procesului (HdsDecodorWeb.mediu_fara_placa; pe un WebKit fara video nu schimba nimic).
		Altfel []."""
		cale = ""
		if self.mod != MOD_HBBTV:
			aplicatie = getattr(self, "aplicatie", None) or {}
			program = aplicatie.get("program", CALE_LANSATOR)
			if self.mod == MOD_APLICATIE and program != CALE_LANSATOR:
				if not decodorChromium(program):
					return []
				from Components import HdsDecodorWeb
				# Share only the validated socket, without WebKit-specific environment switches.
				return HdsDecodorWeb.mediu_navigator(_text(aplicatie.get("decodor")))[:2]
			if self.mod in (MOD_APLICATIE, MOD_OBISNUIT):
				cale = _text(aplicatie.get("decodor"))
		else:
			cale = _text(self.hbbtv.get("decodor"))
		try:
			from Components import HdsDecodorWeb
		except ImportError:
			return []
		if cale:
			# HbbTV: si filmele DASH date direct in <video src> (HdsDecodorWeb.MEDIU_HBBTV_FLUXURI)
			return HdsDecodorWeb.mediu_navigator(cale, hbbtv=self.mod == MOD_HBBTV)
		if HdsDecodorWeb.webkit_cu_video(numai_stiut=True) is not False:
			return HdsDecodorWeb.mediu_fara_placa()
		return []

	def _nuAPornit(self, motiv):
		self._motiv = motiv
		self.a.laOprit(motiv)
		return False

	# ------------------------------------------------------------ comenzi

	def _scrie(self, rand):
		if self._c is not None and self.stare != OPRIT:
			self._c.write(rand + "\n")

	def anuntAsistenta(self, text):
		if self.stare != ARATAT or self._c is None or "anunt-asistenta" not in self._capabilitati:
			return False
		try:
			self._scrie("anunt-asistenta " + b64(text))
		except (IOError, RuntimeError):
			_jurnal("mesajul asistentei asteapta: procesul paginii nu mai primeste comenzi")
			return False
		return True

	def url(self, adresa):
		adresa = _text(adresa)
		if adresa and not any(ch in adresa for ch in "\r\n"):
			def verificat(blocat):
				if blocat:
					self._anuntaPaza()
				else:
					self._scrie("url " + adresa)
			self._pazaAdresa(adresa, verificat)

	def _pazaAdresa(self, adresa, gata, verifica_chiar_oprita=False):
		"""Nicio adresa nu e oprita cat merge asistenta, nici interfata web a modulelor de acces: echipa nu vede ecranul cat
		navigatorul e deschis (captura e refuzata), iar textul paginii nu pleaca."""
		gata(False)

	def _asistentaActiva(self):
		functie = getattr(self.m, "asistenta_activa", None)
		return bool(functie is not None and functie())

	def refuzaSecret(self, session=None):
		functie = getattr(self.m, "refuza_secret", None)
		return bool(functie is not None and functie(session))

	def _anuntaPaza(self):
		if not self._aratat_anuntat:
			self._motiv = "asistenta"
			self.opreste()
			return
		self._cere("asistenta", {})

	def inapoi(self):
		self._scrie("inapoi")

	def inainte(self):
		self._scrie("inainte")

	def reincarca(self):
		self._scrie("reincarca")

	def marirePas(self, pas):
		self._scrie("marire-pas %d" % pas)

	def enter(self):
		self._scrie("enter")

	def textInCamp(self, text):
		"""Textul (din interfata web) intra in campul activ al paginii, la cursor. False daca navigatorul nu e pe
		ecran."""
		if self.stare not in (ARATAT, ASCUNS) or not text:
			return False
		if self.camp == "parola":
			if self.refuzaSecret(getattr(self.a, "session", None)):
				return False
		self._scrie("text64 " + b64(text[:TEXT_MAXIM]))
		return True

	def valoareCamp(self, text):
		self._scrie("valoare64 " + b64(_text(text)[:TEXT_MAXIM]))

	def autentificare(self, utilizator, parola):
		if not isinstance(utilizator, str):
			self._scrie("autentificare-anulata")
		else:
			self._scrie("autentificare %s %s" % (b64(utilizator), b64(_text(parola))))

	def dialog(self, da, text=None):
		if isinstance(text, str) and da:
			self._scrie("dialog 1 " + b64(text))
		else:
			self._scrie("dialog %d" % (1 if da else 0))

	def alegere(self, index):
		self._scrie("alegere %d" % (index if index is not None else -1))

	def ceresFavorit(self):
		self._scrie("favorit?")

	def ceresAdresa(self):
		"""Adresa de acum, pentru bara de adresa: vine ca cerere „adresa” (si cat navigatorul e ascuns)."""
		self._asteptat = "adresa"
		self._scrie("adresa?")

	def tasta(self, cod, valoare):
		self._scrie("tasta %d %d" % (cod, valoare))

	def hbbtvParte(self, cheie, valoare):
		"""O parte a starii HbbTV spre pagina (si tinuta de lansator pentru documentele urmatoare)."""
		if self.mod == MOD_HBBTV:
			self._scrie("hbbtv-parte %s %s" % (cheie, jsonB64(valoare)))

	def hbbtvEv(self, valoare):
		"""Un eveniment HbbTV spre pagina de acum."""
		if self.mod == MOD_HBBTV:
			self._scrie("hbbtv-ev %s" % jsonB64(valoare))

	def vizibil(self, da):
		"""Modul HbbTV: pagina vizibila sau nu pentru WebKit (aplicatia pornita automat si inca nevazuta nu
		deseneaza); lansatorul raspunde "VIZIBIL 0|1"."""
		if self.mod == MOD_HBBTV:
			self._scrie("vizibil %d" % (1 if da else 0))

	def indicator(self, activ=None):
		"""Indicatorul (mouse din sageti): pornit, oprit, sau comutat (None)."""
		self._scrie("indicator" if activ is None else "indicator %d" % (1 if activ else 0))

	# ------------------------------------------------------------ mouse-ul (antetul, MOUSE-UL)

	def peEcran(self):
		"""Pagina se vede si mouse-ul ii merge (nu in modul HbbTV)."""
		return self.stare == ARATAT and self.mod != MOD_HBBTV

	def _punctPagina(self, x, y):
		"""Pixelii ecranului enigma2 -> pixelii paginii lansatorului (fara margini), in pagina."""
		zx, zy, zl, zi = self._zona or ((0, 0) + tuple(self.m.marime_ecran()))
		return (min(max(int(x) - zx, 0), max(zl - 1, 0)), min(max(int(y) - zy, 0), max(zi - 1, 0)))

	def _mouseIndicator(self, x, y):
		if not self._mouse_indicator and not self.cu_indicator:
			self._scrie("indicator 1 mouse")
			self._mouse_indicator = True
		self._scrie("indicator-la %d %d" % self._punctPagina(x, y))
		if self._mouse_indicator:
			self._ceas_mouse.start(MOUSE_ASCUNDE_MS, True)

	def _mouseOpreste(self):
		self._ceas_mouse.stop()
		if self._mouse_indicator:
			self._mouse_indicator = False
			if self.stare in (ARATAT, ASCUNS):
				self._scrie("indicator 0")
				self.cu_indicator = False   # starea "INDICATOR 0" vine mai tarziu; o miscare de pana atunci il reporneste

	def _mouseGata(self):
		self._mouseOpreste()

	def _tastaScurta(self, cod):
		self._scrie("tasta %d 1" % cod)
		self._scrie("tasta %d 0" % cod)

	def mouse(self, fel, x=None, y=None, pasi=0):
		"""Mouse-ul in pagina; x, y in pixelii ecranului enigma2. fel: "misca" (sageata acolo), "clic" (sageata acolo,
		apoi clic in pagina), "rotita" (pasi > 0 = in jos: sageti JOS, < 0 = SUS; cu indicatorul pornit de om, o pagina cu
		CH-/CH+), "inapoi" (Inapoi: in aplicatii prin harta aplicatiei, in navigator pagina de dinainte). True daca
		navigatorul l-a luat; False cand nu are ecranul (atunci mouse-ul ramane al enigma2)."""
		if not self.peEcran():
			return False
		if fel in ("misca", "clic"):
			if x is None or y is None:
				return False
			self._mouseIndicator(x, y)
			if fel == "clic":
				self._tastaScurta(_KEY_OK)
			return True
		if fel == "rotita":
			pasi = int(pasi or 0)
			if not pasi:
				return True
			if self.cu_indicator and not self._mouse_indicator:
				self._tastaScurta(_KEY_CHANNELDOWN if pasi > 0 else _KEY_CHANNELUP)
				return True
			self._mouseOpreste()
			for _i in range(min(abs(pasi), MOUSE_ROTITA_MAXIM)):
				self._tastaScurta(_KEY_DOWN if pasi > 0 else _KEY_UP)
			return True
		if fel == "inapoi":
			cod = _KEY_BACK
			if self.mod == MOD_APLICATIE:
				cale, cod = tastaAplicatie(self.aplicatie.get("taste"), cod)
				if cale != "navigator":
					return True
			self._tastaScurta(cod)
			return True
		return False

	def scrie(self):
		"""Ca tasta TEXT: tastatura pentru campul cu focalizare sau pentru primul camp de pe ecran."""
		self._scrie("scrie")

	def schimbaChenar(self, setari):
		"""Chenarul si stilul lui, schimbate de om cat navigatorul e deschis: lansatorul il deseneaza din nou pe loc (cat e
		ascuns, la 'arata'). setari: ca la pornire ({"chenar", "chenar_culoare", ...}). In modul HbbTV nu exista chenar.
		False daca nu s-a trimis nimic."""
		self.setari = dict(self.setari or {})
		self.setari.update(setari or {})
		if self.mod == MOD_HBBTV or self.stare in (OPRIT, OPRIRE):
			return False
		pornit, culoare, forma, grosime, puls = stilChenar(self.setari)
		self._scrie("chenar %d %s %s %s %s" % (1 if pornit else 0, culoare, forma, grosime, puls))
		return True

	# ------------------------------------------------------------ iesirea procesului

	def _text(self, date, teava):
		"""Octetii de pe o teava ("iesire" sau "erori") ca text UTF-8. eConsoleAppContainer da octeti; cu un decodor pe
		teava un caracter taiat intre doua citiri iese intreg, iar jumatatea lui nu se lipeste de cealalta teava."""
		if not isinstance(date, (bytes, bytearray)):
			return date
		d = self._decodoare.get(teava)
		if d is None:
			d = self._decodoare[teava] = codecs.getincrementaldecoder("utf-8")("replace")
		return d.decode(date)

	def _date(self, text):
		self._tampon = self._randuri(self._tampon + self._text(text, "iesire"))

	def _dateErr(self, text):
		# iesirea de erori (WebKit, GLib, randurile HDS-NAV de eroare): randurile intregi, curatate, raman in _erori
		# pentru jurnalul erorilor (scris numai la o oprire cu eroare); randurile HDS-NAV se trateaza ca pe iesire
		tampon = self._tampon_err + self._text(text, "erori")
		for rand in tampon.split("\n")[:-1]:
			if rand.strip():
				curat = self._curataEroare(rand + "\n").rstrip("\r\n")
				self._erori.append(curat)
				if self.mod == MOD_HBBTV and rand.startswith(PREFIX_EROARE_PAGINA):
					self._erori_pagina.append(curat[len(PREFIX_EROARE_PAGINA):])
					# Scriem rafala in loturi, fara a pierde randurile dintre prima si ultima eroare.
					if len(self._erori_pagina) >= JURNAL_RANDURI_ERORI:
						self._ceas_erori_pagina.stop()
						self._scrieEroriPagina()
					if self._erori_pagina and not self._erori_pagina_programat:
						# Fixed deadline from the first queued message: continuous logs cannot postpone the flush.
						self._erori_pagina_programat = True
						self._ceas_erori_pagina.start(ERORI_PAGINA_DUPA_MS, True)
		self._tampon_err = self._randuri(tampon)

	def _curataEroare(self, rand):
		if self._masca_erori is None:
			from Components.HdsAsistentaControl import MascaValoriCitate
			self._masca_erori = MascaValoriCitate()
		return curata_rand(self._masca_erori.aplica(rand))

	def _randuri(self, tampon):
		if isinstance(tampon, bytes):
			tampon = tampon.decode("utf-8", "replace")
		*gata, rest = tampon.split("\n")
		for rand in gata:
			rand = rand.rstrip("\r")
			if rand.startswith(PREFIX):
				try:
					self._rand(rand[len(PREFIX):])
				except Exception as e:
					_jurnal("rand netratat (%s)" % e.__class__.__name__)
		return rest[-65536:]

	def _rand(self, rand):
		if self.stare in (PORNIRE, INCARCARE, ARATAT, ASCUNS):
			self._ceas_viu.start(termen_viu_s() * 1000, True)
		cuv = rand.split(" ")
		fel = cuv[0]
		# Si lansatoarele deja instalate au numit JIT orice cadere. Pastram faptul observat.
		if fel == "JIT-CADERE" and len(cuv) == 2 and cuv[1] in ("procesor", "gl"):
			rand = "PROCES-WEB-OPRIT 0 " + cuv[1]
			cuv, fel = rand.split(" "), "PROCES-WEB-OPRIT"
		elif fel == "JIT-REZERVA" and len(cuv) == 3 and cuv[1] in ("caderi", "caderi-rapida"):
			rand = "PROCES-WEB-CADERI %s %s" % ("rapida" if cuv[1] == "caderi-rapida" else "baza", cuv[2])
			cuv, fel = rand.split(" "), "PROCES-WEB-CADERI"
		if fel == "ACCES-SITE":
			if len(cuv) == 4 and cuv[1].isdigit() and 100 <= int(cuv[1]) <= 599 and \
					cuv[2] in ("site", "cloudflare", "bitninja") and cuv[3] in ("0", "1"):
				self.acces_site = {"http": int(cuv[1]), "serviciu": cuv[2], "verificare": cuv[3] == "1"}
				_jurnal("acces site: HTTP %s, %s, verificare=%s" % tuple(cuv[1:]))
			return
		if fel == "ASISTENTA" and len(cuv) == 3 and cuv[1].isdigit():
			identificator = cuv[1]
			adresa = din_b64(cuv[2])

			def verificat(blocat):
				self._scrie("asistenta %s %d" % (identificator, 0 if blocat else 1))
				if blocat:
					self._anuntaPaza()

			self._pazaAdresa(adresa, verificat, verifica_chiar_oprita=True)
			return  # adresa nu intra nici in istoria starilor
		if fel not in ("VIU", "TIMP", "INDICATOR-LA") and not rand.startswith("HBBTV tradu "):
			self._stari.append(stare_scurta(rand))      # cererile de traducere nu umplu istoria starilor
		if fel == "VIU":
			return
		if fel == "PROCES-WEB-OPRIT" and len(cuv) == 3 and cuv[1].isdigit() and cuv[2] in ("procesor", "gl"):
			# web-process-terminated nu expune semnalul procesului WPE. Codul 3 al navigatorului nu il inlocuieste.
			_jurnal("procesul web oprit: motiv=%s, desen=%s, semnal=necunoscut" % (cuv[1], cuv[2]))
			return
		if fel == "PORNIT":
			self._ceas_pornire.stop()
			if self.stare == PORNIRE:
				self.stare = INCARCARE
				self._ceas_incarcare.start(TERMEN_INCARCARE_S * 1000, True)
				_jurnal("porneste in %.1f s" % (time.time() - (self._pornit_la or time.time())))
				self.a.laPas("incarcare", -1)
			return
		if fel == "DESEN":
			self.desen = " ".join(cuv[1:])[:40]
			_jurnal("desen: %s" % self.desen)
			return
		if fel == "REZERVA":
			self.rezerva = " ".join(cuv[1:])[:60]
			_jurnal("rezerva: %s" % self.rezerva)
			if "proces-web-cazut" in cuv or "fara-cadre" in cuv:
				_gl_cazut[0] = True
				# inainte de prima pagina (sau fara niciun cadru): GL nu merge pe aceasta placa, tinut minte pe disc
				if ("fara-cadre" in cuv or not self._prima_venita) and self.program() == CALE_LANSATOR:
					noteaza_gl_cazut()
			return
		if fel == "REPORNIRE":
			_jurnal("repornire pe procesor")
			return
		if fel == "CAPABILITATI":
			self._capabilitati.update(cuv[1:])
			if "inapoi-pas" in cuv and self.mod != MOD_HBBTV:
				from Components.HdsAplicatii import exitInapoi
				self._scrie("exit-inapoi %d" % bool(exitInapoi()))
			return
		if fel in ("COMPUNERE", "MARGINI", "PRIORITATE"):
			# 0.7.4: compunerea pe placa grafica (texturemapper), marginile paginii, prioritatea mai mica pe procesor
			_jurnal("%s: %s" % (fel.lower(), " ".join(cuv[1:3])[:30]))
			return
		if fel == "PAN":
			# NOV0212A (0.8.0): "PAN da <motiv>" la pornire si "PAN gata <cereri> <erori>" la iesire (sau "PAN oprit N"),
			# numai pe driverul ecranului care arata pagina abia dupa FBIOPAN_DISPLAY (Novaler Multibox)
			_jurnal("pan: %s" % " ".join(cuv[1:4])[:40])
			return
		if fel == "PROGRES" and len(cuv) > 1 and cuv[1].isdigit():
			p = int(cuv[1])
			if self.stare == INCARCARE:
				if p > self.progres:
					self._ceas_incarcare.start(TERMEN_INCARCARE_S * 1000, True)   # termenul curge de la ultimul pas inainte
				self.a.laPas("incarcare", p)
			self.progres = p
			return
		if fel in ("PRIMUL-CADRU", "PRIMA-PAGINA-DEVREME") and len(cuv) > 2:
			# hds-navigator r12: primul cadru dupa angajarea paginii / pagina aratata inainte de sfarsitul incarcarii
			_jurnal("%s dupa %s ms, progres %s%%" % ("primul cadru" if fel == "PRIMUL-CADRU" else "prima pagina devreme",
				cuv[1][:8], cuv[2][:4]))
			return
		if fel == "PRIMA-PAGINA":
			self._primaPagina()
			return
		if fel == "INCARCARE":
			if self._video_pagina is not None:
				self._video_pagina.close()
			self.acces_site = None
			if self.stare in (ARATAT, ASCUNS):
				f = getattr(self.a, "laIncarcare", None)
				if f is not None:
					f()
			return
		if fel == "EROARE-INCARCARE":
			self.eroare_incarcare = cuv[1] if len(cuv) > 1 else "alta"
			_jurnal("pagina nu s-a incarcat (%s)" % self.eroare_incarcare)
			if self.stare == INCARCARE and self.mod in (MOD_CAM, MOD_HBBTV):
				self._motiv = self.eroare_incarcare if self.eroare_incarcare in TEXTE_EROARE else "alta"
				self.opreste()
			elif self.mod == MOD_HBBTV and self.stare in (ARATAT, ASCUNS):
				# o aplicatie pornita din alta (createApplication) nu s-a incarcat
				self.a.laHbbtv("eroare-incarcare", [self.eroare_incarcare])
			return
		if fel == "RESURSA-EROARE" and len(cuv) == 5:
			if cuv[1] in ("http", "dns", "retea", "politica", "alta") and cuv[2].isdigit():
				# The native process sends no URL, path, query or server error text.
				_jurnal("resursa HbbTV refuzata: %s cod=%s gazda=%s tip=%s" % tuple(cuv[1:5]))
			return
		if fel == "HBBTV" and len(cuv) > 1:
			if cuv[1] == "strat":
				self.strat_hbbtv = len(cuv) > 2 and cuv[2] == "1"
				_jurnal("stratul HbbTV: %s" % ("da" if self.strat_hbbtv else "lipseste"))
			if self.mod == MOD_HBBTV:
				self.a.laHbbtv(cuv[1][:20], cuv[2:10])
			return
		if fel == "EROARE" and len(cuv) > 1 and cuv[1] == "certificat":
			_jurnal("certificatul nu a fost primit")
			if self.stare == INCARCARE and self.mod == MOD_CAM:
				self._motiv = "certificat"
				self.opreste()
			return
		if fel == "VOLUM":
			self._volum_stiut = True
			self._volum_trimis = False
			return
		if fel == "EROARE" and len(cuv) > 1 and cuv[1] == "comanda" and self._volum_trimis:
			# navigatorul vechi (sau alt motor) nu stie "volum": nu se mai trimite pana la inchidere
			self._volum_stiut = False
			self._volum_trimis = False
			_jurnal("bara de volum: navigatorul nu o stie")
			return
		if fel == "EROARE":
			self._motiv = "memorie-pagina" if len(cuv) > 1 and cuv[1] == "memorie" else self._motiv
			_jurnal("eroare: %s" % " ".join(cuv[1:3]))
			return
		if fel == "REPAUS":
			self._repaus = len(cuv) == 2 and cuv[1] == "1"
			return
		if fel == "ARATAT":
			return
		if fel == "ASCUNS":
			self._ceas_ascuns.stop()
			self._dupaAscundere()
			return
		if fel == "CAMP" and len(cuv) > 1:
			self.camp = cuv[1][:16]
			return
		if fel == "INDICATOR" and len(cuv) > 1:
			self.cu_indicator = cuv[1] == "1"
			if not self.cu_indicator:
				self._mouse_indicator = False
				self._ceas_mouse.stop()
			return
		if fel == "INDICATOR-LA":
			return
		if fel == "CHENAR":
			_jurnal("chenar: %s" % " ".join(cuv[1:6])[:60])
			return
		if fel == "TIMP" and len(cuv) > 2 and cuv[2].isdigit():
			lista = self.timpi.setdefault(cuv[1][:20], [])
			if len(lista) < 5000:
				lista.append(int(cuv[2]))
			return
		if fel == "TIMP":
			if cuv[1:] == ["tasta-fara-cadru"]:
				lista = self.timpi.setdefault("tasta-fara-cadru", [])
				if len(lista) < 5000:
					lista.append(0)
			return
		if fel == "MARIRE-LA-COPIERE":
			_jurnal("MARIRE-LA-COPIERE %s" % " ".join(cuv[1:3])[:30])
			return
		if fel == "MARIRE" and len(cuv) > 1 and cuv[1].isdigit():
			self.marire = int(cuv[1])
			return
		if fel == "BLOCAT":
			_jurnal("adresa spre alta gazda oprita")
			return
		if fel == "AVERTISMENT":
			# de exemplu „apucare 16”: telecomanda nu a putut fi apucata (EVIOCGRAB), tastele nu ajung in pagina
			_jurnal("avertisment: %s" % " ".join(cuv[1:3])[:60])
			return
		if fel == "SCRIS":
			_jurnal("TEXT: niciun camp de scris pe ecran")
			return
		if fel == "TASTA" and len(cuv) > 1 and cuv[1] in TASTE_VOLUM:
			self.m.volum(cuv[1])
			return
		if fel == "TASTA" and len(cuv) > 1:
			if cuv[1] in ("iesire", "inchide"):
				_jurnal("cerere iesire: tasta %s" % cuv[1])
			self._cere(cuv[1], {})
			return
		if fel == "IESIRE":
			for sursa in ("comanda-stdin", "stdin-inchis", "semnal", "timp", "proces-web", "memorie"):
				if "sursa=" + sursa in cuv[1:]:
					_jurnal("iesire proces: %s" % sursa)
					break
			return
		if fel == "CERERE" and len(cuv) > 1:
			self._cerere(cuv[1], cuv[2:])
			return
		if fel == "FAVORIT":
			self.a.laFavorit(din_b64(cuv[1] if len(cuv) > 1 else ""), din_b64(cuv[2] if len(cuv) > 2 else ""))
			return

	def _cerere(self, fel, arg):
		if fel == "tastatura":
			_jurnal("cerere tastatura (%s)" % (arg[0] if arg else "text")[:16])
			self._cere("tastatura", {"fel": arg[0] if arg else "text", "valoare": din_b64(arg[1] if len(arg) > 1 else "")})
		elif fel == "adresa":
			self._cere("adresa", {"adresa": din_b64(arg[0] if arg else "")})
		elif fel == "video-pagina" and len(arg) == 2 and arg[0].isdigit():
			try:
				request = json.loads(din_b64(arg[1]))
				if not isinstance(request, dict):
					self._scrie("video-releu %s %s" % (arg[0], jsonB64({})))
					return
				if self._video_pagina is None:
					from Components.HdsWebVideoRelay import BrowserRelay
					from twisted.internet import reactor
					self._video_pagina = BrowserRelay(reactor.callFromThread)
				def answer(data):
					if data.get('url') and data.get('height') == 576:
						data['message'] = _('Memoria disponibilă este redusă. Redarea prin procesor a fost aleasă automat la %dp.') % 576
					self._scrie("video-releu %s %s" % (arg[0], jsonB64(data)))
				action = request.get('action')
				if action == 'prepare':
					self._video_pagina.prepare(request.get('url'), answer)
				elif action == 'status':
					data = self._video_pagina.status()
					if data.get('code'):
						text = _('Imaginea acestui canal este prea mare pentru memoria receptorului și nu poate fi decodată de procesor.') if data.get('memory') else _('Decodarea imaginii prin procesor s-a oprit pe acest canal.')
						data['message'] = text
					answer(data)
				elif action == 'close':
					self._video_pagina.close()
					answer({})
				else:
					answer({})
			except (ValueError, TypeError, ImportError):
				self._scrie("video-releu %s %s" % (arg[0], jsonB64({})))
		elif fel == "video":
			url = din_b64(arg[0] if arg else "")
			if isinstance(url, str) and len(url) <= 16384 and url.startswith(("https://", "http://")) and not any(c in url for c in "\r\n"):
				self._cere("video", {"adresa": url})
		elif fel == "autentificare":
			self._cere("autentificare", {"gazda": din_b64(arg[0] if arg else ""), "din_nou": len(arg) > 1 and arg[1] == "1"})
		elif fel == "dialog":
			self._cere("dialog", {"fel": arg[0] if arg else "alerta", "mesaj": din_b64(arg[1] if len(arg) > 1 else ""),
				"implicit": din_b64(arg[2] if len(arg) > 2 else "")})
		elif fel == "alegere":
			try:
				date = json.loads(din_b64(arg[0] if arg else ""))
				optiuni = [(str(o[0]), bool(o[1]), bool(o[2])) for o in date.get("optiuni", [])]
				ales = int(date.get("ales", -1))
			except (ValueError, TypeError, IndexError, AttributeError):
				optiuni, ales = [], -1
			self._cere("alegere", {"optiuni": optiuni, "ales": ales})

	# ------------------------------------------------------------ ecranul si telecomanda

	def _primaPagina(self):
		self._prima_venita = True
		self._ceas_incarcare.stop()
		if self.stare == INCARCARE and self.mod == MOD_HBBTV and self.strat_hbbtv:
			# aplicatia HbbTV porneste ascunsa: ecranul il ia abia la Application.show() (ascultatorul cheama reia())
			self.stare = ASCUNS
			_jurnal("prima pagina dupa %.1f s (ascunsa)" % (time.time() - (self._pornit_la or time.time())))
			self.a.laPrimaPaginaAscunsa()
			return
		if self.stare == INCARCARE:
			if not self.a.poateArata():
				_jurnal("ecranul nu e liber; navigatorul se opreste")
				self.opreste()
				return
			self._blocheaza()
			self.stare = ARATAT
			self._scrie("arata")
			self._legaTaste(True)
			self._aratat_anuntat = True
			self.a.laAratat()
			_jurnal("prima pagina dupa %.1f s" % (time.time() - (self._pornit_la or time.time())))
		elif self.stare == ARATAT:
			# lansatorul s-a repornit singur pe procesor (--ascuns din nou): ecranul e tot al lui
			self._scrie("arata")

	def _blocheaza(self):
		rc = self.m.rc()
		fb = self.m.fb()
		if fb is None:
			return  # emulatorul (SDL): fara lacate, tastele trec prin legatura
		if rc is not None and not self._rc_blocat and self.mod not in (MOD_HBBTV, MOD_APLICATIE):
			rc.lock()
			self._rc_blocat = True
		if not self._fb_blocat:
			fb.lock()
			self._fb_blocat = True
		self._osdPlin(True)

	def _osdPlin(self, da):
		"""0.7.8 (CRM, forum 1304): cu marginile ecranului puse (Interfata si aspect > Marginile ecranului) stratul
		grafic e micsorat in driver (/proc/stb/fb/dst_*), iar canalul, care merge mai departe sub navigator, se vedea pe
		margini in jurul paginii si al aplicatiilor; in HbbTV fereastra filmului (socotita pe tot ecranul) nu se mai potrivea
		cu gaura din pagina. Cat navigatorul tine ecranul, stratul e pe tot ecranul; la orice dare inapoi (o fereastra
		enigma2 peste navigator, EXIT, oprire, cadere: _deblocheaza) marginile omului se pun la loc, inainte ca enigma2 sa
		deseneze din nou. Fara margini (din fabrica) nu se scrie nimic, ca pana acum."""
		if da == self._osd_plin:
			return
		if da and not any(self._marginiOm().values()):
			return
		scris = getattr(self.m, "osd_pe_tot_ecranul", lambda da: False)(da)
		self._osd_plin = bool(da and scris)
		_jurnal("stratul grafic %s" % ("pe tot ecranul" if self._osd_plin else "in marginile ecranului"))

	def _marginiOm(self):
		"""Marginile ecranului alese de om ({} fara ecran de tip framebuffer, ca in emulator, sau fara ele in mediu)."""
		citeste = getattr(self.m, "margini_ecran", None)
		if citeste is None or self.m.fb() is None:
			return {}
		return citeste() or {}

	def _deblocheaza(self):
		if self._rc_blocat:
			rc = self.m.rc()
			if rc is not None:
				rc.unlock()
			self._rc_blocat = False
		self._osdPlin(False)
		if self._fb_blocat:
			fb = self.m.fb()
			if fb is not None:
				fb.unlock()
			self._fb_blocat = False
			self.a.laEcranInapoi()

	def _legaTaste(self, da):
		if da == self._taste_legate or self.mod == MOD_HBBTV:
			return  # in modul HbbTV tastele le imparte ascultatorul (Components/HdsHbbtvPornire.py)
		try:
			h = self.m.harta_taste()
			if da:
				h.bindAction("", PRIORITATE_TASTE, self._tastaEnigma)
			else:
				h.unbindAction("", self._tastaEnigma)
			self._taste_legate = da
		except Exception as e:
			_jurnal("legarea tastelor: %s" % e)

	def _ascultaVolum(self, da):
		"""VLY0: cat procesul traieste, volumul nou ajunge la navigator (laVolum); nu in modul HbbTV (stratul lansatorului
		nu se deseneaza acolo)."""
		if self.mod == MOD_HBBTV:
			return
		f = getattr(self.m, "asculta_volum", None)
		if f is not None:
			f(self.laVolum, da)

	def laVolum(self, nivel, mut, ms):
		"""VLY0: dupa VOL+/VOL-/MUTE cat navigatorul are ecranul (stare ARATAT, lacatul pe fb0 ascunde fereastra de volum a
		enigma2), navigatorul deseneaza el bara: "volum <0-100> <0|1> <ms>"."""
		if self.stare != ARATAT or self._volum_stiut is False:
			return
		try:
			nivel = max(0, min(100, int(nivel)))
			ms = int(ms)
		except (TypeError, ValueError):
			return
		self._volum_trimis = self._volum_stiut is None
		self._scrie("volum %d %d %d" % (nivel, 1 if mut else 0, ms))

	def _tastaEnigma(self, cod, flag):
		"""Orice tasta ajunsa la enigma2 cat navigatorul e pe ecran merge la navigator (nu si la ecranele de sub el)."""
		if self.stare != ARATAT:
			return 0
		if self._mouse_indicator and cod in _SAGETI and flag == 0:
			self._mouseOpreste()      # sagetile telecomenzii merg iar pe selectie, nu pe sageata mouse-ului
		if cod in (174, 158, 405, 412):
			from Components.HdsAplicatii import exitInapoi
			if cod == 174 and not exitInapoi():
				if flag == 0:
					self._cere("iesire", {})
				return 1
			# Aceeasi pereche apasare/eliberare pentru EXIT si Inapoi, la fiecare pas.
			# Aplicatia TV primeste Escape; pagina obisnuita foloseste istoricul WPE.
			cod = 158
			if flag not in (0, 1):
				return 1
		if self.mod == MOD_APLICATIE:
			if cod == 401 and self.aplicatie.get("taste") == "tv":
				from Components.HdsAplicatii import indicatorTv
				if indicatorTv() and self.program() == CALE_LANSATOR:
					if flag == 0:
						self.indicator()
					return 1
			fel, cod_nou = tastaAplicatie(self.aplicatie.get("taste"), cod)
			if fel == "enigma2":
				return 0      # volumul si sunetul oprit raman la enigma2
			if fel == "oprita":
				return 1
			cod = cod_nou
		valoare = _VALOARE_TASTA.get(flag)
		if valoare is not None:
			self.tasta(cod, valoare)
		return 1

	def _cere(self, fel, date):
		if self.mod == MOD_HBBTV:
			self._refuzaHbbtv(fel)
			return
		if self.stare == ARATAT:
			self.ascunde(lambda: self.a.laCerere(fel, date))
		elif self.stare == INCARCARE and fel in FERESTRE_PAGINA:
			# pagina cere ceva inainte de prima pagina (de exemplu parola interfetei camului): navigatorul e inca
			# ascuns si fara lacate, deci fereastra se deschide direct; dupa ea, reia() ii da ecranul
			self._ceas_incarcare.stop()
			self.stare = ASCUNS
			self.a.laCerere(fel, date)
		elif self.stare == ASCUNS:
			if fel == self._asteptat:
				self._asteptat = None
				self.a.laCerere(fel, date)
			elif fel in FERESTRE_PAGINA:
				# o fereastra ceruta de pagina cat e deschisa alta: vine dupa ea, nu peste ea
				self._coada.append((fel, date))
			else:
				_jurnal("cererea %s nu se deschide: e deschisa alta fereastra" % fel[:16])
		else:
			_jurnal("cererea %s nu se deschide in starea %s" % (fel[:16], self.stare))

	def _refuzaHbbtv(self, fel):
		"""Modul HbbTV: nicio fereastra a enigma2 peste aplicatie. alert/confirm/prompt se inchid ca refuzate, lista
		unui <select> fara alegere, autentificarea se anuleaza; restul (tastatura, meniul) nu se cere in acest mod."""
		_jurnal("modul HbbTV: fereastra %s refuzata" % fel)
		if fel == "dialog":
			self._scrie("dialog 0")
		elif fel == "alegere":
			self._scrie("alegere -1")
		elif fel == "autentificare":
			self._scrie("autentificare-anulata")

	def ascunde(self, apoi=None):
		"""Enigma2 ia ecranul inapoi (pentru o fereastra peste navigator); `apoi` dupa ce il are."""
		if self.stare != ARATAT:
			if apoi is not None and self.stare == ASCUNS:
				apoi()
			return
		self.stare = ASCUNS
		self._legaTaste(False)
		self._dupa_ascuns = apoi
		self._scrie("ascunde")
		self._ceas_ascuns.start(TERMEN_ASCUNS_MS, True)

	def _termenAscuns(self):
		_jurnal("ASCUNS nu a venit la timp")
		self._dupaAscundere()

	def _dupaAscundere(self):
		apoi, self._dupa_ascuns = self._dupa_ascuns, None
		if self.stare != ASCUNS:
			return
		self._deblocheaza()
		if apoi is not None:
			apoi()

	def continuaIncarcarea(self):
		"""Dupa o cerere a paginii venita inainte de prima pagina, la care s-a raspuns fara nicio fereastra pe ecran
		(intrarea in interfata camului cu datele de pe receptor): navigatorul ramane ascuns, fara
		lacate, si asteapta prima pagina, cu termenul de incarcare pornit din nou; ecranul de progres ramane. In orice
		alta stare (pagina era deja pe ecran, alta fereastra asteapta la rand), ca reia()."""
		if self.stare == ASCUNS and not self._aratat_anuntat and not self._coada and self.mod == MOD_CAM:
			self.stare = INCARCARE
			self._ceas_incarcare.start(TERMEN_INCARCARE_S * 1000, True)
			return
		self.reia()

	def reia(self):
		"""Navigatorul primeste iar ecranul si telecomanda (dupa fereastra enigma2); daca pagina a cerut intre timp
		alta fereastra, vine intai ea."""
		if self.stare != ASCUNS:
			return
		if self._coada:
			fel, date = self._coada.pop(0)
			self.a.laCerere(fel, date)
			return
		self._blocheaza()
		self.stare = ARATAT
		self._scrie("arata")
		self._legaTaste(True)
		if not self._aratat_anuntat:
			self._aratat_anuntat = True
			self.a.laAratat()

	# ------------------------------------------------------------ termene

	def _termenPornire(self):
		if self.stare == PORNIRE:
			_jurnal("termenul de pornire a trecut")
			self._motiv = "termen-pornire"
			self.opreste()

	def _termenIncarcare(self):
		if self.stare == INCARCARE:
			_jurnal("termenul de incarcare a trecut")
			self._motiv = self.eroare_incarcare if self.eroare_incarcare in TEXTE_EROARE else "termen-incarcare"
			self.opreste()

	def _termenViu(self):
		if self.stare in (PORNIRE, INCARCARE, ARATAT, ASCUNS):
			_jurnal("fara semn de viata %d s" % termen_viu_s())
			self._motiv = "blocat"
			if self._filmTinut():
				# NAV11: nici navigatorul blocat nu se omoara pe loc cu filmul pe decodor: oprirea in trepte, cu asteptarea
				# eliberarii (OPRIRE_FILM_S), apoi SIGTERM si SIGKILL
				self.opreste()
				return
			self._omoara()

	def _pornestePazaMemorie(self):
		if pePC():
			return
		self._oprestePazaMemorie()
		if self.program() != CALE_LANSATOR or not self._pid or not self._limita_memorie_mb:
			return
		try:
			from .memorie import Paza
			paza = Paza(self._pid, self._limita_memorie_mb)
			if paza.porneste():
				self._paza_memorie = paza
				self._ceas_memorie.start(1000, False)
		except Exception as e:
			_jurnal("paza memoriei paginii: %s" % type(e).__name__)

	def _oprestePazaMemorie(self):
		self._ceas_memorie.stop()
		paza, self._paza_memorie = self._paza_memorie, None
		if paza is not None:
			paza.opreste()

	def _verificaMemorie(self):
		paza = self._paza_memorie
		if self.stare in (OPRIT, OPRIRE) or paza is None or paza.depasire is None:
			return
		pid, kib, limita = paza.depasire
		_jurnal("pagina depaseste memoria: pid=%d rss+swap=%d KiB limita=%d KiB (3 citiri)" % (pid, kib, limita))
		self._motiv = "memorie-pagina"
		self.opreste()

	# ------------------------------------------------------------ oprirea

	def opreste(self):
		"""Oprirea ceruta de noi: „iesire”, apoi SIGTERM, apoi SIGKILL pe grup."""
		self._oprestePazaMemorie()
		self._paza_pornire = False
		for ceas in self._paze:
			ceas.stop()
		self._paze.clear()
		if self.stare in (OPRIT, OPRIRE):
			return
		from sys import _getframe
		apelant = _getframe(1)
		_jurnal("cerere iesire: imagine %s:%d %s" % (os.path.basename(apelant.f_code.co_filename),
			apelant.f_lineno, apelant.f_code.co_name))
		del apelant
		if self._motiv is None:
			self._oprit_de_noi = True
		self._legaTaste(False)
		self._ceas_pornire.stop()
		self._ceas_incarcare.stop()
		self._ceas_ascuns.stop()
		self.stare = OPRIRE
		if self.mod == MOD_HBBTV:
			# stratul golit pe loc ("ascunde" goleste ce a desenat navigatorul), nu abia dupa oprirea WebKit: imaginea
			# canalului, pusa inainte pe tot ecranul de ascultator (HdsHbbtvPornire.inchide), se vede imediat
			self._scrie_mereu("ascunde")
		self._treapta = 1
		self._astept_film = False
		self._iesire_dupa_film = False
		if self._filmTinut():
			# NAV11: filmul paginii e pe decodorul placii: niciun semnal pana nu-l da inapoi (decodorEliberat)
			self._astept_film = True
			f = getattr(self.a, "laDecodorOpreste", None)
			if f is not None:
				try:
					self._iesire_dupa_film = bool(f())
				except Exception as e:
					_jurnal("cererea opririi filmului: %s" % e)
			if not self._iesire_dupa_film:
				self._scrie_mereu("iesire")
			_jurnal("filmul tine decodorul: astept sa-l elibereze (cel mult %d s)" % OPRIRE_FILM_S)
			self._ceas_oprire.start(OPRIRE_FILM_S * 1000, True)
			return
		self._scrie_mereu("iesire")
		self._ceas_oprire.start(OPRIRE_SIGTERM_S * 1000, True)

	def _filmTinut(self):
		"""NAV11: ascultatorul.laDecodorTinut() (optional; HbbTV si interfata camului nu-l au) -> bool."""
		f = getattr(self.a, "laDecodorTinut", None)
		if f is None:
			return False
		try:
			return bool(f())
		except Exception as e:
			_jurnal("decodorul tinut: %s" % e)
			return False

	def decodorEliberat(self):
		"""NAV11: ecranul anunta ca filmul a dat inapoi decodorul (laDecodorGata). Daca oprirea astepta dupa el, de aici
		treptele obisnuite (3 s pana la SIGTERM): procesul iese de obicei singur, iar un semnal nu mai atinge placa."""
		if self.stare != OPRIRE or not self._astept_film:
			return
		self._astept_film = False
		if self._iesire_dupa_film:
			self._iesire_dupa_film = False
			self._scrie_mereu("iesire")
		_jurnal("decodorul eliberat de film; iesirea continua")
		self._ceas_oprire.start(OPRIRE_SIGTERM_S * 1000, True)

	def opresteAcum(self):
		"""Oprirea pe loc (SIGKILL pe grup, fara asteptare): aplicatia HbbTV pornita automat si nevazuta, cand altcineva
		vrea locul (cedeaza). laOprit vine inainte ca functia sa se intoarca."""
		if self.stare == OPRIT:
			return
		if self._motiv is None:
			self._oprit_de_noi = True
		if self._c is not None:
			self._omoara()
		else:
			self._inchis(-9)

	def _scrie_mereu(self, rand):
		if self._c is not None:
			try:
				self._c.write(rand + "\n")
			except Exception:
				pass

	def _treaptaOprire(self):
		if self.stare != OPRIRE:
			return
		if self._iesire_dupa_film:
			self._iesire_dupa_film = False
			self._scrie_mereu("iesire")
			_jurnal("oprirea filmului fara confirmare; cer iesirea navigatorului inaintea semnalelor")
			self._ceas_oprire.start(OPRIRE_FILM_S * 1000, True)
			return
		if self._treapta == 1 and self._pid:
			self._astept_film = False
			film = self._filmTinut()
			if film:
				_jurnal("nu a iesit si filmul tine inca decodorul dupa %d s; SIGTERM, SIGKILL abia peste %d s" %
					(OPRIRE_FILM_S, OPRIRE_SIGKILL_FILM_S))
			else:
				_jurnal("nu a iesit la comanda; SIGTERM")
			self.m.semnal(self._pid, signal.SIGTERM)
			self._treapta = 2
			self._ceas_oprire.start((OPRIRE_SIGKILL_FILM_S if film else OPRIRE_SIGKILL_S) * 1000, True)
		else:
			self._omoara()

	def _omoara(self):
		"""SIGKILL pe tot grupul (eConsoleAppContainer.kill); dupa kill() appClosed nu mai vine, deci sfarsitul se
		face aici."""
		if self._c is None:
			return
		# NAV11: SIGKILL cu filmul pe decodor (procesul web nu mai face VIDEO_STOP): ecranul porneste canalul abia dupa
		# eliberarea dispozitivelor (fortat_cu_film, citit in laOprit)
		self._astept_film = False
		self.fortat_cu_film = self._filmTinut()
		_jurnal("oprit fortat" + (" cu filmul pe decodor" if self.fortat_cu_film else ""))
		pid = self._pid
		try:
			self._c.kill()
		except Exception:
			pass
		if pid:
			self.m.culege(pid)
		self._inchis(-9)

	def _desprinde(self):
		if self._video_pagina is not None:
			self._video_pagina.close()
		c = self._c
		if c is None:
			return
		for lista, f in ((c.stdoutAvail, self._date), (c.stderrAvail, self._dateErr), (c.appClosed, self._inchis)):
			try:
				lista.remove(f)
			except ValueError:
				pass

	def _inchis(self, cod):
		if self.stare == OPRIT:
			return
		self._oprestePazaMemorie()
		for ceas in self._paze:
			ceas.stop()
		self._paze.clear()
		for t in (self._ceas_pornire, self._ceas_incarcare, self._ceas_viu, self._ceas_ascuns, self._ceas_oprire,
				self._ceas_erori_pagina, self._ceas_mouse):
			t.stop()
		self._mouse_indicator = False
		self._legaTaste(False)
		self._ascultaVolum(False)
		self._desprinde()
		self._c = None
		self.stare = OPRIT
		if _activ[0] is self:
			_activ[0] = None
		self._deblocheaza()
		motiv = None if self._oprit_de_noi and self._motiv is None else (self._motiv or "cazut")
		semnal = -cod if isinstance(cod, int) and cod < 0 else (cod - 128 if isinstance(cod, int) and 128 < cod < 193 else None)
		diagnostic = ", semnal_navigator=%d" % semnal if semnal is not None else ""
		_jurnal("s-a terminat (cod %s%s%s)" % (cod, ", " + motiv if motiv else "", diagnostic))
		_jurnal(rezumatTimpi(self.timpi, self.desen))
		if motiv is not None:
			self._scrieJurnalErori(cod, motiv)
		else:
			# inchiderea obisnuita (EXIT, alta aplicatie, zap): erorile paginii ramase nescrise
			self._scrieEroriPagina(cod=cod)
		self.a.laOprit(motiv)

	def _scrieEroriPagina(self, cod=None):
		"""Modul HbbTV: erorile paginii venite si nescrise inca, un bloc in jurnalul erorilor (ora, aplicatia, starea sau
		codul de iesire, randurile). Chemata de ceas (cat merge aplicatia) si la inchiderea obisnuita. Nu arunca."""
		try:
			self._erori_pagina_programat = False
			if not self._erori_pagina:
				return
			randuri, self._erori_pagina = self._erori_pagina, []
			if cod is None:
				self._blocuri_pagina += 1
			f = getattr(self.m, "jurnal_erori_pagina", None) or getattr(self.m, "jurnal_erori", None)
			if f is None:
				return
			cand = "inchisa cod=%s" % cod if cod is not None else "deschisa stare=%s" % self.stare
			cap = "%s navigator mod=%s erori-pagina aplicatia=%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), self.mod,
				aplicatie_scurta(self.adresa), cand)
			f("\n".join([cap] + ["  pagina: " + r for r in randuri]) + "\n")
		except Exception as e:
			_jurnal("erorile paginii: %s" % e.__class__.__name__)

	def _scrieJurnalErori(self, cod, motiv):
		"""Oprirea cu eroare: un bloc in jurnalul erorilor (Mediu.jurnal_erori): ora, modul, motivul, codul de iesire,
		desenul, cat a trait, memoria libera, ultimele stari HDS-NAV si ultimele randuri de pe iesirea de erori. Fara
		adresa paginii. Nu arunca."""
		try:
			rest = self._tampon_err.strip()
			if rest:
				self._erori.append(self._curataEroare(rest))
				self._tampon_err = ""
			f = getattr(self.m, "jurnal_erori", None)
			if f is None:
				return
			memorie = getattr(self.m, "memorie_libera_kb", lambda: None)()
			durata = time.time() - self._pornit_la if self._pornit_la else 0.0
			randuri = ["%s navigator mod=%s motiv=%s cod=%s desen=%s rezerva=%s durata=%.1f s memorie_libera=%s kB" % (
				time.strftime("%Y-%m-%d %H:%M:%S"), self.mod, motiv, cod, curata_rand(self.desen or "-", 40),
				curata_rand(self.rezerva or "-", 60), durata, memorie if memorie is not None else "?")]
			randuri += ["  stare: " + s for s in self._stari]
			randuri += ["  erori: " + e for e in self._erori] or ["  erori: (nimic pe iesirea de erori)"]
			self._erori_pagina = []
			f("\n".join(randuri) + "\n")
		except Exception as e:
			_jurnal("jurnalul erorilor: %s" % e.__class__.__name__)

	def stareWeb(self):
		"""Pentru interfata web: fara adrese si fara texte."""
		return {"stare": self.stare, "mod": self.mod, "desen": self.desen, "rezerva": self.rezerva,
			"camp": self.camp, "marire": self.marire, "indicator": self.cu_indicator, "acces_site": self.acces_site}


def textAccesSite(acces):
	if not acces:
		return ""
	code = acces.get("http", 0)
	if acces.get("verificare"):
		return _traducere("Site-ul cere o verificare în pagina deschisă (HTTP %d).") % code
	if code in (403, 429):
		return _traducere("Serverul site-ului refuză sau limitează accesul (HTTP %d). Rezultatul este păstrat pentru Asistență.") % code
	return _traducere("Răspunsul serverului: HTTP %d.") % code
